"""Задачи по расписанию с действием (как у Jarvis).

«каждый день в 9:00 пришли сводку по ютубу», «каждый вечер в 21:00 сделай шортс про историю»,
«по будням в 8 скажи погоду», «по понедельникам в 10 проверь цены», «поставь задачу через 1 минуту: скажи время»,
«какие у меня задачи», «удали задачу 2», «удали все задачи».

Задача хранит фразу-команду (и, если мозг понял, готовую команду из каталога). В нужное время демон
(core/tasks_sched.py --daemon, его держит supervisor) выполняет её через altron.handle — в фоне, без Groq
(мозг: open_brain / Ollama). Результат: уведомление macOS + запись в диалоги + очередь на голос
(listen_tasks произносит, только если Альтрон не спит и не занят).
Опасные команды (удалить, установить, отправить, выложить…) ставятся в расписание только после «да».
"""
from __future__ import annotations
import no_launch  # noqa: F401,E402 — 02.12: фон/самотест не открывает Календарь, Почту, Музыку, Контакты

import datetime as dt
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "memory" / "tasks_sched.json"
SAY = ROOT / "cache" / "tasks_say.json"        # очередь на голос: [{"at": ts, "text": "..."}]
LOG = ROOT / "logs" / "tasks_sched.log"


class _FileLock:
    """21.12 #307: замок и между процессами (чат/слух и демон правят один tasks_sched.json) — fcntl.flock на
    tasks_sched.lock, и внутри процесса повторный (RLock): due() → _warn() → push_say() берут его второй раз."""

    def __init__(self) -> None:
        self._r = threading.RLock()
        self._n = 0
        self._fh = None

    def __enter__(self):
        self._r.acquire()
        if self._n == 0:
            try:
                import fcntl
                TASKS.parent.mkdir(parents=True, exist_ok=True)
                self._fh = open(TASKS.with_suffix(".lock"), "a")  # noqa: SIM115
                fcntl.flock(self._fh, fcntl.LOCK_EX)
            except OSError:
                self._fh = None
        self._n += 1
        return self

    def __exit__(self, *a) -> None:
        self._n -= 1
        if self._n == 0 and self._fh:
            try:
                self._fh.close()   # закрытие снимает flock
            except OSError:
                pass
            self._fh = None
        self._r.release()


_lock = _FileLock()

DOW = {"понедельник": 0, "вторник": 1, "сред": 2, "четверг": 3, "пятниц": 4, "суббот": 5, "воскресень": 6}
DOW_NAME = ["понедельникам", "вторникам", "средам", "четвергам", "пятницам", "субботам", "воскресеньям"]
DANGER = re.compile(r"удал|сотри|стер|очист|установ|отправ|напиши\s+\S+\s+в\s+|выложи|выкладыв|опубликуй|публику|"
                    r"загружай|выключи\s+(комп|мак|систем)|перезагруз|усыпи|выйди из|оплат|купи|переведи деньги|"
                    r"sudo|\brm\b|терминал|ответь клиент|сообщение\s+\S+", re.I)
EVERY = re.compile(
    r"(?P<wd>по будням|в будни|каждый будний день)"
    r"|(?P<morning>каждое утро|по утрам|каждый день утром)"
    r"|(?P<evening>каждый вечер|по вечерам|каждый день вечером)"
    r"|(?P<night>каждую ночь|по ночам)"
    r"|(?P<daily>каждый день|ежедневно|каждые сутки)"
    r"|(?:по|каждый|каждую|каждое)\s+(?P<dow>понедельник\w*|вторник\w*|сред\w*|четверг\w*|пятниц\w*|суббот\w*|воскресень\w*)"
    r"|(?P<hourly>каждый час|ежечасно|раз в час)"
    r"|(?P<interval>каждые\s+(?P<iv>\d+)\s*(?P<ivu>мин\w*|час\w*))"
    r"|(?P<monthly>каждое\s+(?P<md>\d{1,2})(?:-?е|-?го)?\s+числ\w*|каждый месяц|ежемесячно)", re.I)
GRACE = 120   # 02.12: опасная задача — сначала уведомление, через 2 минуты выполнение (окно отмены)
ONCE = re.compile(r"через\s+(?P<n>\d+|одну|один|две|два|три|пять|десять|пятнадцать|двадцать|тридцать|полчаса)?\s*"
                  r"(?P<u>мин\w*|час\w*)?|(?P<day>сегодня|завтра)", re.I)
NUM = {"одну": 1, "один": 1, "две": 2, "два": 2, "три": 3, "пять": 5, "десять": 10, "пятнадцать": 15,
       "двадцать": 20, "тридцать": 30}
AT = re.compile(r"\b(?:в|к|на)\s+(\d{1,2})(?:[:.](\d{2}))?(?:\s*(?:час\w*))?(?:\s*(утра|вечера|дня|ночи))?\b", re.I)
ACT = re.compile(r"(дай|пришли|присылай|сделай|скажи|покажи|расскажи|проверь|сообщи|запусти|найди|прочитай|"
                 r"собери|смонтируй|подготовь|отчитайся|составь|посчитай|узнай|глянь|посмотри)\b", re.I)
TASK_WORD = re.compile(r"\b(поставь|создай|добавь|заведи|сделай)?\s*(задач[ауи]|задание)\b(\s+по расписанию)?", re.I)


def log(*a) -> None:
    print(dt.datetime.now().strftime("%F %T"), *a, flush=True)


# ---------- хранение ----------
def load() -> list[dict]:
    try:
        return json.loads(TASKS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save(items: list[dict]) -> None:
    TASKS.parent.mkdir(parents=True, exist_ok=True)
    tmp = TASKS.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(TASKS)


# ---------- расписание ----------
def next_run(t: dict, after: float | None = None) -> float | None:
    """Следующее время запуска после after (по умолчанию — сейчас)."""
    now = after or time.time()
    kind = t["kind"]
    if kind == "once":
        return None
    if kind == "interval":
        return now + max(60, int(t.get("every", 3600)))
    if kind == "monthly":
        h, m = map(int, t.get("hm", "10:00").split(":"))
        d = dt.datetime.fromtimestamp(now)
        for k in range(14):
            y, mo = d.year + (d.month - 1 + k) // 12, (d.month - 1 + k) % 12 + 1
            try:
                cand = dt.datetime(y, mo, int(t.get("day", 1)), h, m)
            except ValueError:
                continue
            if cand.timestamp() > now:
                return cand.timestamp()
        return None
    if kind == "hourly":
        base = dt.datetime.fromtimestamp(now).replace(second=0, microsecond=0)
        m = int(t.get("hm", "0:00").split(":")[1])
        cand = base.replace(minute=m)
        while cand.timestamp() <= now:
            cand += dt.timedelta(hours=1)
        return cand.timestamp()
    h, m = map(int, t["hm"].split(":"))
    cand = dt.datetime.fromtimestamp(now).replace(hour=h, minute=m, second=0, microsecond=0)
    for _ in range(9):
        ok = (kind == "daily" or (kind == "weekdays" and cand.weekday() < 5)
              or (kind == "weekly" and cand.weekday() == t.get("dow", 0)))
        if ok and cand.timestamp() > now:
            return cand.timestamp()
        cand += dt.timedelta(days=1)
    return None


def when_text(t: dict) -> str:
    k, hm = t["kind"], t.get("hm", "")
    if k == "once":
        at = time.localtime(t["at"])
        day = "сегодня" if at.tm_yday == time.localtime().tm_yday else time.strftime("%d.%m", at)
        return f"{day} в {time.strftime('%H:%M', at)} (разово)"
    if k == "hourly":
        return "каждый час"
    if k == "interval":
        ev = int(t.get("every", 3600))
        return f"каждые {ev // 3600} ч" if ev % 3600 == 0 else f"каждые {ev // 60} мин"
    if k == "monthly":
        return f"каждое {t.get('day', 1)}-е число в {hm}"
    return {"daily": "каждый день", "weekdays": "по будням",
            "weekly": "по " + DOW_NAME[t.get("dow", 0)]}[k] + f" в {hm}"


def parse(text: str) -> dict | None:
    """Фраза → {"kind", "hm"/"at", "dow"?, "cmd"} или None (это не задача по расписанию)."""
    low = text.lower().strip(" .!?")
    low = re.sub(r"^(альтрон|altron)[,!\s]*", "", low)
    if re.search(r"напомин|напомни", low):
        return None   # это напоминание — его ведёт skills.py
    if re.search(r"^(присылай|отправляй|делай|включи)\s+(утреннюю\s+|ежедневную\s+)?сводку\s+(каждый день\s+)?(в|к)\s+\d", low):
        return None   # ежедневная сводка стража — supervisor.py
    has_word = bool(TASK_WORD.search(low))
    m = EVERY.search(low)
    t: dict = {}
    rest = low
    if m:
        g = m.lastgroup
        rest = low[:m.start()] + " " + low[m.end():]
        if g == "hourly":
            if not has_word:   # «загружай каждый час» — это автопилот ютуба, не наша задача
                return None
            t = {"kind": "hourly", "hm": time.strftime("0:%M")}
        elif g == "interval":
            n = int(m.group("iv"))
            t = {"kind": "interval", "every": n * (3600 if m.group("ivu").lower().startswith("час") else 60)}
            if t["every"] < 300:
                return None
        elif g == "monthly":
            t = {"kind": "monthly", "day": int(m.group("md") or 1), "hm": "10:00"}
        elif g == "dow":
            word = m.group("dow")
            t = {"kind": "weekly", "dow": next(v for k, v in DOW.items() if word.startswith(k)), "hm": "10:00"}
        else:
            t = {"kind": "weekdays" if g == "wd" else "daily",
                 "hm": {"morning": "9:00", "evening": "21:00", "night": "23:00"}.get(g, "9:00")}
        a = AT.search(rest)
        if a:
            h, mi = int(a.group(1)), int(a.group(2) or 0)
            part = a.group(3) or {"evening": "вечера", "night": "ночи"}.get(g, "")
            from when import part_hour   # nb #42: «в 11 ночи» → 23:00 (было 11:00), «в 12 ночи» → 0:00
            h = part_hour(h, part)
            if h > 23 or mi > 59:
                return None
            t["hm"] = f"{h}:{mi:02d}"
            rest = rest[:a.start()] + " " + rest[a.end():]
    else:
        o = ONCE.search(low)
        a = AT.search(low)
        if o and o.group("u") or (o and o.group("n") == "полчаса"):
            n = 30 if o.group("n") == "полчаса" else (int(o.group("n")) if (o.group("n") or "").isdigit() else NUM.get(o.group("n") or "", 1))   # nb #62: «через час» без числа падал int(None)
            sec = n * (3600 if (o.group("u") or "").startswith("час") else 60)
            t = {"kind": "once", "at": time.time() + sec}
            rest = low[:o.start()] + " " + low[o.end():]
        elif a:
            # 21.12 mac-bench: «посчитай 125 умножить на 8» → «на 8» = не время (была задача на 08:00)
            if re.search(r"умнож|подел|раздел|плюс|минус|процент|[\d)]\s*[*/×÷+-]\s*\d|увелич|уменьш", low) or (
                    a.group(0).lower().startswith("на") and not (a.group(2) or a.group(3) or re.search(r"час", a.group(0)))):
                return None
            h, mi = int(a.group(1)), int(a.group(2) or 0)
            from when import part_hour   # nb #42 (+ 21.12 #327: «в 12 ночи» — полночь)
            h = part_hour(h, a.group(3))
            if h > 23 or mi > 59:
                return None
            d = dt.datetime.now().replace(hour=h, minute=mi, second=0, microsecond=0)
            if "завтра" in low or d.timestamp() <= time.time():
                d += dt.timedelta(days=1)
            t = {"kind": "once", "at": d.timestamp()}
            rest = re.sub(r"\b(сегодня|завтра)\b", " ", low[:a.start()] + " " + low[a.end():])
        else:
            return None
    rest = TASK_WORD.sub(" ", rest)
    rest = re.sub(r"\s+", " ", rest).strip(" ,.:;—-")
    rest = re.sub(r"^(чтобы|что(бы)? ты|ты)\s+", "", rest).strip(" ,.:;—-")
    if len(rest) < 3 or len(rest.split()) < 1:
        return None
    # «через 26 минут дай мне отчёт», «в 10:01 скажи погоду» — без слова «задача» берём только явное действие,
    # опасное (выключи компьютер через 5 минут и т.п.) оставляем прежним командам
    if t["kind"] == "once" and not has_word and (not ACT.match(rest) or DANGER.search(rest)):
        return None
    t["cmd"] = rest
    return t


# ---------- команды хозяина ----------
def add(t: dict, confirmed: bool = False) -> str:
    t = dict(t)
    t["created"] = time.time()
    if confirmed:
        t["confirmed"] = True
    if t["kind"] != "once":
        t["at"] = next_run(t)
    with _lock:
        items = load()
        for i, x in enumerate(items, 1):   # 21.12 nb #130: такая же задача уже стоит — второй не ставим
            if (x.get("cmd") == t.get("cmd") and x.get("kind") == t.get("kind") and x.get("hm") == t.get("hm")
                    and all(x.get(k) == t.get(k) for k in ("every", "day", "dow")) and x.get("operator") == t.get("operator") and t["kind"] != "once" and not x.get("paused")):
                return f"Такая задача уже стоит ({i}): {when_text(x)} — «{x['cmd']}»."
        items.append(t)
        save(items)
    n = len(items)
    return f"Задача {n} поставлена: {when_text(t)} — «{t['cmd']}». Результат пришлю уведомлением."


def listing() -> str:
    items = load()
    if not items:
        return "Задач по расписанию нет. Например: «каждый день в 9:00 пришли сводку по ютубу»."
    return "Задачи: " + "; ".join(f"{i}) {when_text(t)} — {t['cmd']}" + (" (на паузе)" if t.get("paused") else "")
                                  for i, t in enumerate(items, 1))


def resume(arg: str) -> str:
    """21.12: снять паузу с задачи по номеру."""
    with _lock:
        items = load()
        m = re.search(r"\d+", arg)
        paused = [i for i, t in enumerate(items) if t.get("paused")]
        i = int(m.group()) - 1 if m else (paused[0] if len(paused) == 1 else -1)
        if not 0 <= i < len(items) or not items[i].get("paused"):
            return "Скажите номер задачи на паузе. " + listing()
        items[i].pop("paused", None)
        items[i]["at"] = next_run(items[i], time.time())
        save(items)
    return f"Возобновил задачу «{items[i]['cmd']}» ({when_text(items[i])})."


def delete(arg: str, state: dict | None = None) -> str | None:
    # 21.12 nb #72: «все» — только «удали все задачи» целиком и после «да»; номер — только «удали задачу 2»;
    # по словам — одна подходящая задача и тоже после «да». «…про все отчёты», «…за 3 дня» больше не стирают
    # всё/чужую задачу; «…из списка дел» — это Apple Напоминания, не наше.
    state = {} if state is None else state
    arg = re.sub(r"\s+", " ", arg).strip(" ,.:;—-")
    with _lock:
        items = load()
        if not items:
            return "Задач нет."
        if re.fullmatch(r"все(\s+(задачи|задания))?", arg):
            def _clear() -> str:
                with _lock:
                    n = len(load())
                    save([])
                return f"Удалил все задачи ({n})."
            state["pending"] = (f"удалить все задачи ({len(items)})", _clear, time.time(), "task:clear", "low")
            return f"Удалить все задачи ({len(items)})? Скажите «да»."
        m = re.fullmatch(r"(?:номер\s+|№\s*)?(\d+)", arg)
        if m:
            i = int(m.group(1)) - 1
            if not 0 <= i < len(items):
                return f"Задачи {i + 1} нет. {listing()}"
            gone = items.pop(i)
            save(items)
            return f"Удалил задачу «{gone['cmd']}» ({when_text(gone)})."
    if re.search(r"\b(из|в)\s+(списк\w*\s+)?(дел|напоминани\w*)$", arg):
        return None
    stop = {"удали", "задачу", "задача", "отмени", "убери", "которая", "которую", "эту", "все", "всех", "про"}
    words = [w for w in re.findall(r"[а-яёa-z]{4,}", arg) if w not in stop]
    score = [(sum(w[:5] in t["cmd"].lower() for w in words), k) for k, t in enumerate(items)]
    best = max((s for s, _ in score), default=0)
    hit = [items[k] for s, k in score if s and s == best]
    if len(hit) != 1:
        return ("Не понял, какую. Скажите номер: " if hit or not words else "Такой задачи не нашёл. ") + listing()
    gone = hit[0]

    def _drop() -> str:
        with _lock:
            cur = load()
            keep = [t for t in cur if not (t.get("cmd") == gone.get("cmd") and t.get("created") == gone.get("created"))]
            if len(keep) == len(cur):
                return "Этой задачи уже нет."
            save(keep)
        return f"Удалил задачу «{gone['cmd']}» ({when_text(gone)})."
    state["pending"] = (f"удалить задачу «{gone['cmd']}»", _drop, time.time(), "task:del:" + gone["cmd"][:80], "low")
    return f"Удалить задачу «{gone['cmd']}» ({when_text(gone)})? Скажите «да»."


def command(text: str, state: dict) -> str | None:
    low = text.lower().strip(" .!?")
    low = re.sub(r"^(альтрон|altron)[,!\s]*", "", low)
    if re.search(r"^((какие|мои|список|покажи)\s+(у меня\s+|мои\s+)?(задач|задани)\w*|задачи по расписанию)$", low):
        return listing()
    m = re.match(r"^(удали|отмени|убери|сотри)\s+(все\s+)?(задач|задани)\w*\s*(.*)$", low)
    if m:
        return delete((m.group(2) or "") + (m.group(4) or ""), state)
    m = re.match(r"^(возобнови|продолжи|сними с паузы|включи)\s+(задач|задани)\w*\s*(.*)$", low)
    if m:
        return resume(m.group(3) or "")
    t = parse(text)
    if not t:
        m = REGULAR.match(low)
        if not m:
            return None
        f = suggest_freq(m.group("x"))
        prop = parse(f"задача {f} {m.group('x')}")
        if not prop:
            return None
        state["pending"] = (f"поставить задачу {f}: {m.group('x')}", lambda: add(prop), time.time(), "task:" + m.group("x")[:100], "low")
        return f"Как часто? Предлагаю {f} — «{m.group('x')}». Скажите «да» или назовите своё время."
    if re.search(r"\bпредупреди\b", low):
        t["notice"] = 900   # 03.12: обещание с окном отмены — предупредить за 15 минут
    if DANGER.search(t["cmd"]):
        state["pending"] = (f"поставить в расписание: {t['cmd']}", lambda: add(t, confirmed=True), time.time(),
                            "task:" + t["cmd"][:100], "high")
        return (f"«{t['cmd']}» — действие с последствиями. Выполнять его {when_text(dict(t, at=t.get('at') or next_run(t) or 0))} "
                f"без вопроса? Скажите «да».")
    try:   # живой запрос: один раз поймём команду мозгом (роутер), в фоне потом без Groq
        import router
        kind, c = router.decide(t["cmd"], state, timeout=4.0)
        if kind == "cmd" and c:
            t["run"] = c
    except Exception:  # noqa: BLE001
        pass
    return add(t)


# ---------- выполнение (демон) ----------
def _write(p: Path, s: str) -> None:
    """21.12 #307: через временный файл — читатель не увидит обрезанную очередь."""
    tmp = p.with_suffix(".tmp")
    tmp.write_text(s, encoding="utf-8")
    tmp.replace(p)


def push_say(text: str) -> None:
    with _lock:
        try:
            q = json.loads(SAY.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            q = []
        q.append({"at": time.time(), "text": text})
        SAY.parent.mkdir(parents=True, exist_ok=True)
        _write(SAY, json.dumps(q[-5:], ensure_ascii=False))


def take_say() -> list[str]:
    """Для listen_tasks: забрать свежие (≤10 мин) результаты задач, чтобы произнести."""
    with _lock:
        try:
            q = json.loads(SAY.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not q:
            return []
        _write(SAY, "[]")
    return [x["text"] for x in q if time.time() - x["at"] < 600]


def _lang() -> str:
    """03.12: язык ответов автоматизаций фиксируется в config.yaml → automation_lang (по умолчанию русский)."""
    try:
        import yaml
        return (yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}).get("automation_lang", "русский")
    except Exception:  # noqa: BLE001
        return "русский"


FREQ_HINT = [(r"почт|письм|сообщени", "каждые 2 часа"), (r"цен|курс|акци", "каждый день в 10:00"),
             (r"отч[её]т|итог|статистик|аналитик", "по понедельникам в 10:00"), (r"новост", "каждое утро в 9:00"),
             (r"бэкап|резервн|копи", "каждую ночь в 3:00"), (r"здоров|вод[уыа]|разминк", "каждые 2 часа")]
REGULAR = re.compile(r"^(?:регулярно|периодически|время от времени|постоянно|иногда)\s+(?P<x>.{4,})$", re.I)


def suggest_freq(cmd: str) -> str:
    """03.12: хозяин не сказал, как часто — Альтрон предлагает частоту сам."""
    return next((f for rx, f in FREQ_HINT if re.search(rx, cmd, re.I)), "каждый день в 9:00")


def run(t: dict) -> str:
    """Выполнить команду задачи через altron.handle без Groq. Возвращает ответ."""
    sys.path.insert(0, str(ROOT / "core"))
    import altron as A
    if not getattr(A, "_tasks_nogroq", False):   # любой вызов мозга из этого процесса — мимо Groq
        orig = A.llm

        def llm(*a, **k):
            A.STATE["_skip_groq"] = True
            return orig(*a, **k)
        A.llm, A._tasks_nogroq = llm, True
    A.STATE["_skip_groq"] = True
    A.STATE["_routing"] = True   # роутер спрашивает Groq — в фоне не нужен, команда уже понята при создании
    try:
        def fallback(q: str) -> str:
            msgs = A.build_messages(q)   # роль + память + свежие данные (погода, новости, поиск)
            msgs.insert(1, {"role": "system", "content": f"Сейчас {dt.datetime.now():%d.%m.%Y %H:%M}. Это задача по "
                            f"расписанию от хозяина — выполни её и ответь на языке «{_lang()}», коротко, без вопросов."})
            return A.bg_llm(msgs, max_tokens=700) or "мозг сейчас занят"
        cmd = t.get("run") or t["cmd"]
        m = re.match(r"^(агент|скрипт)\s*:\s*(.+)$", t["cmd"], flags=re.I | re.S)
        if m and m.group(1).lower() == "агент":   # 03.12: задача = ход агента
            import task_agent
            return str(task_agent.run(m.group(2).strip()) or "").strip() or "Готово."
        if m:                                       # 03.12: задача = скрипт (только безопасные по security.check_shell)
            import subprocess
            import security
            v = security.check_shell(m.group(2).strip())
            if v.get("verdict") != "safe":
                return f"скрипт не запускаю без «да»: {v.get('reason', v.get('verdict'))}"
            pr = subprocess.run(m.group(2).strip(), shell=True, capture_output=True, text=True, timeout=600)
            return (pr.stdout or pr.stderr or f"код {pr.returncode}").strip()[-1500:]
        with A.session("sched"):   # 21.12 r3 #137: свой сеанс у фоновых задач (контекст чата и его реплики не путаются)
            r = A.handle(cmd, fallback=fallback) or ""
            if t.get("confirmed") and "pending" in A.STATE:   # хозяин заранее сказал «да» при постановке задачи
                r = (A.handle("да", fallback=fallback) or r)
        A.STATE.pop("pending", None)
        return str(r).strip() or "Готово."
    finally:
        A.STATE.pop("_routing", None)


def deliver(t: dict, result: str) -> None:
    import subprocess
    head = f"Задача «{t['cmd']}»: "
    try:   # 21.12 r3-bugs: таймаут уведомления под нагрузкой обрывал доставку — результат не звучал и терялся
        subprocess.run(["osascript", "-e", "on run argv", "-e",
                        'display notification (item 1 of argv) with title "Альтрон · задача" sound name "Glass"',
                        "-e", "end run", (head + result)[:240]], check=False, timeout=10)
    except (subprocess.TimeoutExpired, OSError) as e:
        log("уведомление не показалось:", e)
    try:
        import altron as A
        A.record(A.CFG["name"], f"[задача по расписанию: {t['cmd']}] {result}")
    except Exception:  # noqa: BLE001
        pass
    push_say(result[:400])
    try:   # 03.12: таймеры как события — подписчики events.on("timer", …) получают срабатывание
        import events
        events.emit("timer", cmd=t.get("cmd", ""), kind=t.get("kind", ""), result=result[:300])
    except Exception:  # noqa: BLE001
        pass
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with (LOG.parent / "tasks_results.md").open("a", encoding="utf-8") as f:
        f.write(f"## {dt.datetime.now():%F %H:%M} — {t['cmd']}\n{result}\n\n")


def _warn(t: dict, n: int) -> None:
    import subprocess
    try:
        subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон · через 2 мин"',
                        "-e", "end run", f"Выполню «{t['cmd']}». Отменить: «удали задачу {n}»."[:240]], check=False, timeout=10)
    except Exception:  # noqa: BLE001
        pass
    push_say(f"Через {t.get('_mins', 2)} минут выполню: {t['cmd']}. Отменить — скажите «удали задачу {n}».")


def due() -> list[dict]:
    """Забрать наступившие задачи; повторяющиеся сразу переносятся (без двойного запуска), разовые удаляются.
    Пропущенные больше чем на 2 часа (Мак спал) не догоняются, а переносятся."""
    now = time.time()
    out = []
    missed, broken = [], []
    with _lock:
        items = load()
        keep = []
        changed = False          # keep и items держат одни и те же словари — сравнение списков правок не видит
        for t in items:
            if t.get("notice") and t.get("at") and 0 < t["at"] - now <= t["notice"] and t.get("noticed") != t["at"]:
                t["noticed"] = t["at"]
                changed = True
                _warn(dict(t, _mins=round((t["at"] - now) / 60)), items.index(t) + 1)
            if t.get("paused"):
                keep.append(t)
                continue
            if t.get("running"):   # 21.12 #308: разовая уже выполняется; удалит её finish() после доставки
                if t["running"] == os.getpid():
                    keep.append(t)
                    continue
                changed = True     # процесс, выполнявший её, умер (убили / Мак уснул / перезапуск)
                if t.get("retried") or t.get("confirmed"):   # опасную и уже повторённую молча не повторяем
                    broken.append(t)
                    continue
                t["retried"] = True
                t["running"] = os.getpid()
                keep.append(t)
                out.append(dict(t, late=True))
                continue
            if t.get("confirmed") and t.get("kind") != "once" and t.get("at") and now - t["at"] > 86400:
                t["paused"] = True          # 21.12: «да» давали давно — простоявшую больше суток не оживляем молча
                changed = True
                keep.append(t)
                push_say(f"Задача «{t['cmd']}» давно не выполнялась — поставил на паузу. "
                         f"Скажите «возобнови задачу {items.index(t) + 1}» или «удали задачу {items.index(t) + 1}».")
                continue
            if t.get("at") and t["at"] <= now:
                if t.get("confirmed") and not t.get("hold_until") and now - t["at"] < 7200:   # окно отмены
                    t["hold_until"] = now + GRACE
                    changed = True
                    _warn(t, items.index(t) + 1)
                    keep.append(t)
                    continue
                if t.get("hold_until") and t["hold_until"] > now:
                    keep.append(t)
                    continue
                t.pop("hold_until", None)
                changed = True
                late = now - t["at"]
                if late < 7200 or (t["kind"] == "once" and late < 86400):   # разовую догоняем в пределах суток
                    if t["kind"] == "once":   # 21.12 #308: не стираем до выполнения — помечаем «выполняется»
                        t["running"] = os.getpid()
                        keep.append(t)
                        out.append(dict(t, late=late > 600))
                        continue
                    out.append(dict(t, late=late > 600))
                else:
                    missed.append(t)          # 21.12 #310: Мак спал — пропуск больше не молчаливый
                if t["kind"] == "once":
                    continue
                t["at"] = next_run(t, now)
            keep.append(t)
        if out or changed or len(keep) != len(items):
            save(keep)
    for t in missed:
        log("пропущена (Мак спал):", t["cmd"])
        _note(f"Пропустил задачу «{t['cmd']}» — Мак спал." + ("" if t["kind"] == "once" else " Следующий раз — по расписанию."))
    for t in broken:
        log("прервана, повторно не выполняю:", t["cmd"])
        _note(f"Задача «{t['cmd']}» прервалась (Альтрон перезапускался) — повторно не выполняю. Поставьте заново, если нужно.")
    return out


def _note(text: str) -> None:
    import subprocess
    try:
        subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон · задачи"',
                        "-e", "end run", text[:240]], check=False, timeout=10)
    except Exception:  # noqa: BLE001
        pass


def finish(t: dict) -> None:
    """21.12 #308: разовая задача выполнена и доставлена — теперь убрать из списка."""
    if t.get("kind") != "once":
        return
    with _lock:
        items = load()
        keep = [x for x in items if not (x.get("created") == t.get("created") and x.get("cmd") == t.get("cmd"))]
        if len(keep) != len(items):
            save(keep)


LIMIT = 15 * 60   # 21.12 #309: предел одной задачи — зависшая не держит остальные


def run_limited(t: dict, limit: float | None = None) -> str:
    box: dict = {}

    def go() -> None:
        try:
            box["r"] = run(t)
        except Exception as e:  # noqa: BLE001
            box["r"] = f"не получилось: {e}"
    th = threading.Thread(target=go, daemon=True, name="task")
    th.start()
    th.join(limit or LIMIT)
    if th.is_alive():
        return f"не уложилась в {round((limit or LIMIT) / 60)} мин — бросил её, остальные задачи идут дальше."
    return box.get("r", "Готово.")


def daemon() -> None:
    log("задачи: старт")
    import supervisor
    busy = supervisor.ALIVE_DIR / "tasks_sched.busy"   # 21.12 #329: пока задача идёт, сторож не перезапускает ради новой версии
    while True:
        supervisor.beat("tasks_sched")   # 21.12 #305: метка «я жив»
        try:
            for t in due():
                log("выполняю:", t["cmd"])
                try:
                    busy.parent.mkdir(parents=True, exist_ok=True)
                    busy.touch()
                    r = run_limited(t)
                    log("результат:", r[:300])
                    deliver(t, ("С опозданием (Мак спал): " if t.get("late") else "") + r)
                finally:
                    finish(t)
                    busy.unlink(missing_ok=True)
                    supervisor.beat("tasks_sched")
        except Exception as e:  # noqa: BLE001
            log("error:", e)
        time.sleep(20)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "core"))
    if "--daemon" in sys.argv:
        daemon()
    else:
        print(listing())

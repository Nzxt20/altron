"""Умения Альтрона: напоминания/таймеры и управление Mac.

Идеи взяты из leon (timer_skill, todo_list_skill) и openinterpreter
(подтверждение перед опасными действиями). Всё офлайн, без облака.

Безопасные действия (открыть программу/сайт, громкость) — сразу.
Опасные (выключить, перезагрузить, усыпить, очистить корзину, выйти из
системы) — только после голосового «да» хозяина. В окне-чате они не
выполняются вообще: там нельзя убедиться, что говорит хозяин.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import shutil
import tempfile
import uuid
import re
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REMINDERS = ROOT / "memory" / "reminders.json"
if os.environ.get("ALTRON_SELFTEST") or os.environ.get("ALTRON_BENCH"):
    # 21.12 new-bugs #1: проверки и стенды не пишут в настоящие напоминания (01:28 тестовые фразы сработали у хозяина)
    REMINDERS = Path(tempfile.mkdtemp(prefix="remind-test-")) / "reminders.json"
_lock = threading.RLock()
_held = threading.local()

NUM = {"одну": 1, "одна": 1, "один": 1, "минуту": 1, "час": 1, "две": 2, "два": 2, "три": 3,
       "четыре": 4, "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10,
       "пятнадцать": 15, "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50,
       "полчаса": 30, "полчас": 30}
UNIT = {"сек": 1, "мин": 60, "час": 3600}


# ---------- напоминания ----------
# Надёжность (01.12): запись атомарная (tmp + fsync + rename) под блокировкой между процессами
# (голос, сторож, чат, selftest), прошлый файл — в .bak, битый файл не обнуляет список.
# Журнал memory/reminders_log.jsonl: поставлено / сказано / уведомлено / пропущено / удалено.
@contextlib.contextmanager
def _locked():
    with _lock:
        if getattr(_held, "n", 0):
            _held.n += 1
            try:
                yield
            finally:
                _held.n -= 1
            return
        REMINDERS.parent.mkdir(parents=True, exist_ok=True)
        with open(REMINDERS.with_suffix(".lock"), "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            _held.n = 1
            try:
                yield
            finally:
                _held.n = 0
                fcntl.flock(fh, fcntl.LOCK_UN)


def _journal_path() -> Path:
    return REMINDERS.with_name("reminders_log.jsonl")


def journal(event: str, item: dict | None = None, **kw) -> None:
    rec = {"ts": round(time.time()), "time": time.strftime("%Y-%m-%d %H:%M:%S"), "event": event}
    if item:
        rec.update(id=item.get("id"), text=item.get("text"), at=item.get("at"),
                   at_text=time.strftime("%Y-%m-%d %H:%M", time.localtime(item.get("at", 0))))
    rec.update(kw)
    try:
        p = _journal_path()
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if p.stat().st_size > 400_000:   # держим последние ~1500 записей
            lines = p.read_text(encoding="utf-8").splitlines()[-1500:]
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


def recent_journal(days: float = 3) -> list[dict]:
    out, since = [], time.time() - days * 86400
    try:
        for line in _journal_path().read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("ts", 0) >= since:
                out.append(r)
    except OSError:
        pass
    return out


def _read(p: Path) -> list[dict]:
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("не список")
    return [r for r in data if isinstance(r, dict) and "at" in r]


def _load() -> list[dict]:
    try:
        items = _read(REMINDERS)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:   # битый файл: не обнулять, а взять копию и сохранить улику
        try:
            shutil.copyfile(REMINDERS, REMINDERS.with_name(f"reminders.bad-{int(time.time())}.json"))
        except OSError:
            pass
        journal("corrupt", error=str(e)[:200])
        try:
            items = _read(REMINDERS.with_suffix(".bak"))
        except (OSError, ValueError):
            return []
    for r in items:
        r.setdefault("id", uuid.uuid4().hex[:8])
    return items


def _save(items: list[dict]) -> None:
    REMINDERS.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=REMINDERS.parent, prefix=".reminders-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        if REMINDERS.exists():
            try:
                shutil.copyfile(REMINDERS, REMINDERS.with_suffix(".bak"))
            except OSError:
                pass
        os.replace(tmp, REMINDERS)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    _write_md(items)


def _write_md(items: list[dict]) -> None:
    """Понятная копия на SSD: memory/reminders.md — что, когда и в каком состоянии (читать глазами или «какие напоминания»)."""
    try:
        now = time.time()
        rows = []
        for r in sorted(items, key=lambda r: r["at"]):
            t = time.strftime("%d.%m.%Y %H:%M", time.localtime(r["at"]))
            state = ("сказать при первой возможности (просрочено)" if r["at"] <= now else "ждёт")
            if r.get("notified"):
                state = "пришло уведомлением, голосом ещё не сказано"
            rep = f", повтор: {EVERY_NAME.get(r['every'], 'да')}" if r.get("every") else ""
            rows.append(f"| {t} | {r['text']} | {state}{rep} |")
        body = ("# Напоминания Альтрона\n\n"
                f"Обновлено {time.strftime('%d.%m.%Y %H:%M')}. Главный файл — reminders.json (рядом), журнал — reminders_log.jsonl.\n"
                "Альтрон проверяет дату каждые 5 секунд; если Мак был закрыт — после открытия говорит пропущенное.\n\n"
                "| когда | что | состояние |\n|---|---|---|\n" + ("\n".join(rows) or "| — | напоминаний нет | |") + "\n")
        md = REMINDERS.with_suffix(".md")
        tmp = md.with_name(".reminders-md.tmp")
        tmp.write_text(body, encoding="utf-8")
        os.replace(tmp, md)
    except OSError:
        pass


def _amount(word: str) -> int | None:
    if word.isdigit():
        return int(word)
    return NUM.get(word)


def parse_when(low: str) -> tuple[float, str] | None:
    """Найти срок в фразе (минуты … месяцы, даты, дни недели, транслит, узбекский) → (unix-время, остаток).
    Вся логика — в core/when.py (таблица проверки: tools/when_table.py)."""
    import when
    return when.parse(low)


EVERY_RE = [  # повтор: (регэксп, секунды, время по умолчанию, будни)
    (r"(каждый|каждое|кажд\w*)\s+утро|по утрам", 86400, "9:00", False),
    (r"(каждый|кажд\w*)\s+вечер|по вечерам", 86400, "21:00", False),
    (r"по будням|в будни|каждый будний день", 86400, "9:00", True),
    (r"каждый день|ежедневно|каждые сутки", 86400, "9:00", False),
    (r"каждую неделю|еженедельно|раз в неделю", 7 * 86400, "10:00", False),
    (r"каждый час|ежечасно|раз в час", 3600, None, False),
]
EVERY_NAME = {3600: "каждый час", 86400: "каждый день", 7 * 86400: "каждую неделю"}


_WD_PL = {"понедельник": "каждый понедельник", "вторник": "каждый вторник", "сред": "каждую среду", "четверг": "каждый четверг",
          "пятниц": "каждую пятницу", "суббот": "каждую субботу", "воскресень": "каждое воскресенье"}


def _every(low: str) -> tuple[int, bool, str] | None:
    """Найти повтор в фразе → (период, только будни, фраза без повтора)."""
    low = re.sub(r"\bпо\s+(понедельник|вторник|сред|четверг|пятниц|суббот|воскресень)ам\b", lambda m: _WD_PL[m.group(1)], low)
    m = re.search(r"\bкажд\w*\s+(?=(?:понедельник|вторник|среду|четверг|пятницу|субботу|воскресенье)\b)", low)
    if m:   # 21.12 аудит #59: «каждый понедельник в 10 отчёт» — раз в неделю, день недели остаётся в сроке
        rest = (low[:m.start()] + " " + low[m.end():]).strip()
        if not re.search(r"\b(в|к)\s+\d", rest):
            rest = "в 9:00 " + rest
        return 7 * 86400, False, rest
    m = re.search(r"\bкажд\w*\s+(\d+|два|две|три|четыре|пять|десять|пятнадцать|двадцать|тридцать|сорок)\s+(час\w*|мин\w*)", low)
    if m:   # 21.12 аудит #60: «каждые 2 часа», «каждые 30 минут»
        n = int(m.group(1)) if m.group(1).isdigit() else NUM.get(m.group(1), 0)
        sec = int(n) * (3600 if m.group(2).startswith("час") else 60)
        if sec >= 300:
            EVERY_NAME.setdefault(sec, f"каждые {m.group(1)} {m.group(2)}")
            rest = (low[:m.start()] + " " + low[m.end():]).strip()
            if not parse_when(rest):
                rest = f"через {int(n)} {'часов' if sec % 3600 == 0 and m.group(2).startswith('час') else 'минут'} " + rest
            return sec, False, rest
    for rx, sec, default, wd in EVERY_RE:
        m = re.search(rx, low)
        if m:
            rest = (low[:m.start()] + " " + low[m.end():]).strip()
            if default and not re.search(r"\b(в|к)\s+\d", rest):
                rest = f"в {default} " + rest
            elif default == "21:00":   # nb #49: «каждый вечер в 10» — 22:00, а не 10 утра (слово «вечер» вырезано выше)
                t = re.search(r"\b(?:в|к)\s+\d{1,2}(?:[:.]\d{2})?(?:\s*час\w*)?", rest)
                if t and not re.match(r"\s*(?:утра|утром|дня|днём|днем|вечера|вечером|ночи|ночью)\b", rest[t.end():]):
                    rest = rest[:t.end()] + " вечера" + rest[t.end():]
            return sec, wd, rest
    return None


def _next(at: float, every: int, weekdays: bool) -> float:
    now = time.time()
    while at <= now or (weekdays and time.localtime(at).tm_wday >= 5):
        at += every
    return at


def _what(rest: str) -> str:
    rest = re.sub(r"\s+", " ", rest).strip()
    rest = re.sub(r"^.*?\b(?=напомни|напоминай)", "", rest) if re.search(r"\S\s+(напомни|напоминай)\s+\S", rest) else rest
    what = re.sub(r"^(напомни(ть)?( мне)?|напоминай( мне)?|(поставь|заведи|установи)\s+(таймер|будильник)|таймер|будильник|разбуди\s+меня)\s*", "",
                  re.sub(r"\s+", " ", rest).strip()).strip(" ,.:")
    what = re.sub(r"\s*\bнапомни(ть)?( мне)?\s*$", "", what).strip(" ,.:")   # узбекский: «… eslat» в конце
    what = re.sub(r"^(напомни(ть)?|напоминай)( мне)?\s+", "", what).strip(" ,.:")
    # 21.12 bug-hunt: «о встрече» → «встрече» (предлог «о/об/про» срезался, фраза ломалась) — теперь срезаем только «на/что/чтобы»
    return re.sub(r"^(на|что|чтобы|о том,? что)(\s+|$)", "", what).strip(" ,.:")


def _add_item(item: dict) -> dict:
    item.setdefault("id", uuid.uuid4().hex[:8])
    item.setdefault("created", round(time.time()))
    with _locked():
        items = _load()
        items.append(item)
        _save(items)
    journal("added", item)
    return item


def add_reminder(text: str) -> str:
    import when
    low = when.latin(text.lower().strip(" .!?"))
    if re.search(r"\b(вчера|позавчера|kecha)\b", low):   # 21.12: «напомни вчера в 5» ставилось на сегодня
        return "Вчера уже прошло — в прошлое напомнить не могу. Скажите, когда напомнить: например «через час» или «завтра в 9»."
    low = re.sub(r"[,\s]*\bпожалуйста\b[,\s]*", " ", low).strip()   # 21.12: «напомни, пожалуйста, в 9…» — вежливость не в текст
    rep = _every(low)
    if rep:
        low = rep[2]
        if rep[0] == 3600 and not parse_when(low):
            low = "через 1 час " + low
    parsed = parse_when(low)
    if not parsed:
        return ("Не понял, когда напомнить. Скажите, например: «напомни через 20 дней продлить домен», "
                "«напомни 15 декабря в 10:00 оплатить интернет» или «напомни в пятницу в 18:00 футбол».")
    at, rest = parsed
    what = _what(rest)
    if not what and re.search(r"таймер|taymer|timer", low):   # 03.12 release: «поставь таймер на 3 часа» — не «текст не разобрал»
        what = "таймер"
    if not rep and not re.search(r"таймер|taymer|timer|будильник|budilnik", low):   # 21.12 аудит #62: два времени в одной фразе
        segs = re.split(r",?\s+(?:и|а)\s+(?=(?:в|во|к|через|завтра|послезавтра)\s)", rest)
        dw = re.search(r"\b(завтра|послезавтра)\b", low)   # «завтра в 5 …, а в 6 …» — день общий
        more = [parse_when(x if not dw or re.search(r"\b(завтра|послезавтра|сегодня)\b", x) else f"{dw.group(1)} {x}") for x in segs[1:]]
        if len(segs) > 1 and all(more) and at >= time.time() - 30 and all(x[0] >= time.time() - 30 for x in more):
            whats = [_what(segs[0])] + [_what(x[1]) for x in more]
            fill = next((w for w in reversed(whats) if w), "")
            said = []
            for a, w in zip([at] + [x[0] for x in more], whats):
                w = w or fill or "напоминание без текста"
                mo = re.search(re.escape(w), text, re.I)
                w = mo.group(0) if mo else w
                _add_item({"at": a, "text": w})
                said.append(f"{when_text(a)} — {w}")
            return "Поставил: " + "; ".join(said) + "."
    if not rep and at < time.time() - 30:
        return f"Это время уже прошло ({time.strftime('%d.%m %H:%M', time.localtime(at))}). Скажите, когда напомнить: например «через 10 минут» или «завтра в 9»."
    if what:   # 21.12 bug-hunt: текст брался из lower() — «позвонить акмалю»; вернуть регистр как сказано
        mo = re.search(re.escape(what), text, re.I)
        if mo:
            what = mo.group(0)
    if not what and re.search(r"будильник|разбуди|budilnik", low):
        what = "подъём"
    item = {"at": at, "text": what or "напоминание без текста"}
    if re.search(r"таймер|taymer|timer", low):   # 04.12 night: метка — «отмени таймер», «сколько осталось» находят его
        item["timer"] = 1
    if rep:
        item.update(every=rep[0], weekdays=rep[1])
        item["at"] = _next(at, rep[0], True) if rep[1] else at
    for _o in _load():   # 21.12: та же просьба второй раз — не дубль
        if (_o.get("text") or "").lower() == item["text"].lower() and abs(_o.get("at", 0) - item["at"]) < 90 \
                and _o.get("every") == item.get("every"):
            return f"Такое напоминание уже есть: {when_text(_o['at'])} — {_o['text']}."
    _add_item(item)
    tail = "" if what else " О чём именно — не расслышал; если нужно, скажите заново с текстом."
    if rep:
        how = "по будням" if rep[1] else EVERY_NAME.get(rep[0], "регулярно")
        return f"Хорошо, буду напоминать {how}, первый раз {when_text(item['at'])}: {item['text']}.{tail}"
    if re.search(r"будильник|разбуди|budilnik", low):   # 04.12 night: честно — это напоминание, не будильник в «Часах»
        return f"Поставил напоминание-будильник: {when_text(at)} — {item['text']}.{tail}"
    if item.get("timer") and item["text"] == "таймер":   # 21.12 r3-bugs: было «…в 00:59 напомню — таймер.»
        return f"Таймер поставил: сработает {when_text(at)}."
    return f"Поставил: {when_text(at)} напомню — {item['text']}.{tail}"


def _plural(n: int, one: str, few: str, many: str) -> str:
    return one if n % 10 == 1 and n % 100 != 11 else few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


def _left(sec: float) -> str:
    sec = max(0, int(sec))
    h, m, s_ = sec // 3600, sec % 3600 // 60, sec % 60
    parts = ([f"{h} {_plural(h, 'час', 'часа', 'часов')}"] if h else []) + ([f"{m} {_plural(m, 'минута', 'минуты', 'минут')}"] if m else [])
    if not h and (s_ or not m):
        parts.append(f"{s_} {_plural(s_, 'секунда', 'секунды', 'секунд')}")
    return " ".join(parts)


TIMER_CANCEL = re.compile(r"^(отмени|удали|выключи|останови|сбрось|убери|стоп|otmeni|ochir|o'chir)\w*\s+(все\s+|мой\s+|мои\s+)?(таймер|taymer|timer)\w*|"
                          r"^(таймер|taymer)\w*\s+(отмени|выключи|стоп|не нужен|ochir|o'chir)", re.I)
TIMER_LEFT = re.compile(r"сколько\s+(ещё\s+|еще\s+)?(осталось|времени)\s*(на|до|у)?\s*(таймер|taymer)\w*|"
                        r"(таймер|taymer)\w*\s*,?\s*сколько(\s+ещё|\s+еще)?\s+(осталось|времени)|skolko\s+ostalos\w*\s+(na\s+)?taymer", re.I)


def _timers() -> list[dict]:
    return sorted([r for r in _load() if r.get("timer") or r.get("text") == "таймер"], key=lambda r: r["at"])


def timer_command(low: str) -> str | None:
    """04.12 night: «отмени таймер», «сколько осталось на таймере» (раньше уходили в беседу)."""
    if TIMER_CANCEL.search(low):
        with _locked():
            items = _load()
            gone = [r for r in items if r.get("timer") or r.get("text") == "таймер"]
            if gone:
                _save([r for r in items if r not in gone])
        for r in gone:
            journal("deleted", r)
        return ("Таймер отменил." if len(gone) == 1 else f"Отменил таймеров: {len(gone)}.") if gone else "Таймеров нет."
    if TIMER_LEFT.search(low):
        t = [r for r in _timers() if r["at"] > time.time()]
        if not t:
            return "Таймеров нет."
        r = t[0]
        what = "" if r.get("text") in ("таймер", "") else f" ({r['text']})"
        return f"Осталось {_left(r['at'] - time.time())}{what}."
    return None


_DEL_STOP = {"удали", "отмени", "сотри", "напоминание", "напоминания", "напоминаний", "про", "убери", "больше", "напоминай", "так",
             "часто", "том", "что", "надо", "нужно", "мне", "это", "все", "мое", "моё", "мои", "пожалуйста", "чтобы", "который",
             "которое", "очень", "много", "раз", "уже", "свое", "своё"}


def _stem(w: str) -> str:
    return w[:max(3, len(w) - 2)]


def delete_reminder(text: str, state: dict | None = None) -> str:
    """«удали напоминание про воду» — убрать подходящие по целым словам (с учётом падежа).
    21.12 аудит #54: было «подстрока от 3 букв» — «не напоминай так часто» стирало «вызвать такси»; больше одного — спросить «да»."""
    words = [w for w in re.findall(r"[а-яёa-z0-9]{3,}", text.lower().replace("ё", "е")) if w not in _DEL_STOP]
    if not words:
        return "Какое напоминание убрать? " + list_reminders()

    def hit(r: dict) -> bool:
        tw = re.findall(r"[а-яёa-z0-9]{3,}", r["text"].lower().replace("ё", "е"))
        return any(t.startswith(_stem(w)) or w.startswith(_stem(t)) for w in words for t in tw if t not in _DEL_STOP)
    with _locked():
        items = _load()
        gone = [r for r in items if hit(r)]
        if len(gone) == 1:
            _save([r for r in items if r is not gone[0]])
    if not gone:
        return "Такого напоминания не нашёл. Скажите «какие напоминания»."
    if len(gone) == 1:
        journal("deleted", gone[0])
        return f"Удалил напоминаний: 1 («{gone[0]['text']}»)."
    names = ", ".join(f"«{r['text']}»" for r in gone[:5])
    if state is None:
        return f"Подходит несколько: {names}. Скажите точнее, какое удалить."
    keys = [(r.get("id"), r.get("at"), r.get("text")) for r in gone]

    def _drop() -> str:
        with _locked():
            cur = _load()
            out = [r for r in cur if (r.get("id"), r.get("at"), r.get("text")) in keys]
            _save([r for r in cur if r not in out])
        for r in out:
            journal("deleted", r)
        return f"Удалил напоминаний: {len(out)}."
    state["pending"] = (f"удалить напоминания: {names}", _drop, time.time(), "rem:del", "low")
    return f"Удалить {len(gone)}: {names}? Скажите «да»."


def when_text(at: float) -> str:
    import when
    return when.say(at)


def cancel_alarms() -> str:
    """21.12: «отмени будильник» — убрать напоминания-будильники (подъём / проснуться)."""
    with _locked():
        items = _load()
        gone = [r for r in items if re.search(r"^(подъём|подъем|проснуться|будильник)", (r.get("text") or "").lower())]
        if gone:
            _save([r for r in items if r not in gone])
    for r in gone:
        journal("deleted", r, how="будильник")
    if not gone:
        return "Будильников нет."
    return f"Отменил будильник: {', '.join(when_text(r['at']) for r in gone)}."


def reschedule(what: str, to: str) -> str:
    """21.12: «перенеси напоминание про хлеб на час позже / на 8 / на завтра в 9»."""
    what = re.sub(r"^(?:напоминани\w*|будильник\w*)\s*", "", (what or "").strip(" ,."))
    items = _load()
    if not items:
        return "Напоминаний нет — переносить нечего."
    if re.match(r"^(?:будильник|$)", what) and any(re.match(r"^(подъём|подъем|проснуться)", (r.get("text") or "").lower()) for r in items):
        hits = [r for r in items if re.match(r"^(подъём|подъем|проснуться)", (r.get("text") or "").lower())]
    else:
        ws = [w[:max(3, min(5, len(w) - 2))] for w in re.findall(r"[а-яёa-z0-9']{3,}", what.lower()) if w not in ("про", "мое", "моё")]
        hits = [r for r in items if ws and all(w in (r.get("text") or "").lower() for w in ws)]
    if not hits:
        return "Такого напоминания не нашёл. " + list_reminders()
    if len({(r.get("text") or "").lower() for r in hits}) > 1:
        return "Нашёл несколько — какое перенести? " + "; ".join(f"{when_text(r['at'])} — {r['text']}" for r in hits[:5]) + "."
    t = to.strip(" .!?")
    m = re.match(r"^(?:(\d+)\s*(минут\w*|час\w*)|(час|полчаса|пол\s*часа))\s+(позже|попозже|раньше|пораньше)$", t)
    new_at = None
    if m:
        sec = int(m.group(1)) * (60 if m.group(2).startswith("минут") else 3600) if m.group(1) else (1800 if "пол" in m.group(3) else 3600)
        sign = -1 if m.group(4).startswith(("раньше", "пораньше")) else 1
        new_at = hits[0]["at"] + sign * sec
    else:
        bare = re.match(r"^(\d{1,2})(?:[:.](\d{2}))?(?:\s*(утра|вечера|дня|ночи))?$", t)
        if bare:   # «на 8» — тот же день, другое время
            h, mi = int(bare.group(1)), int(bare.group(2) or 0)
            if bare.group(3) in ("вечера", "дня") and h < 12:
                h += 12
            if h > 23 or mi > 59:
                return "Не понял время. Скажите, например: «перенеси на 9:30»."
            lt = time.localtime(hits[0]["at"])
            new_at = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, h, mi, 0, 0, 0, -1))
        else:
            pw = parse_when(t if re.match(r"^(?:завтра|послезавтра|через)", t) else "в " + t)
            if pw:
                new_at = pw[0]
    if new_at is None:
        return "Не понял, на когда перенести. Скажите, например: «на час позже», «на 8» или «на завтра в 9»."
    if new_at < time.time() - 30:
        return f"Это время уже прошло ({time.strftime('%d.%m %H:%M', time.localtime(new_at))}) — скажите другое."
    ids = {r["id"] for r in hits}
    with _locked():
        cur = _load()
        for r in cur:
            if r.get("id") in ids:
                r["at"] = new_at
                r.pop("claimed", None)
        _save(cur)
    journal("moved", hits[0], to=new_at)
    return f"Перенёс: {when_text(new_at)} — {hits[0]['text']}."


def list_reminders() -> str:
    items = sorted(_load(), key=lambda r: r["at"])
    if not items:
        return "Напоминаний нет."
    def rep(r: dict) -> str:
        if not r.get("every"):
            return ""
        return " (по будням)" if r.get("weekdays") else f" ({EVERY_NAME.get(r['every'], 'повтор')})"
    if len(items) > 10:   # 21.12 стенд: длинный список — ближайшие полностью, остальные коротко по дням (раньше «ещё N в окне»)
        import datetime as _d
        _MN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
        today = _d.date.today()
        groups: dict[str, list[str]] = {}
        rest = items[6:]
        for r in rest[:12]:
            d = _d.date.fromtimestamp(r["at"])
            lab = {0: "сегодня", 1: "завтра", 2: "послезавтра"}.get((d - today).days, f"{d.day} {_MN[d.month - 1]}")
            groups.setdefault(lab, []).append(r["text"] + rep(r))
        later = "; ".join(f"{k} — {', '.join(v)}" for k, v in groups.items())
        extra = len(rest) - 12
        tail2 = f"; и ещё {__import__('ru_plural').pl(extra, 'напоминание', 'напоминания', 'напоминаний')}" if extra > 0 else ""
        return ("Напоминания: " + "; ".join(f"{when_text(r['at'])} — {r['text']}{rep(r)}" for r in items[:6])
                + f". Дальше: {later}{tail2}.")
    more = len(items) - 10   # 21.12: честно — показали не все
    tail = f". И ещё {__import__('ru_plural').pl(more, 'напоминание', 'напоминания', 'напоминаний')} позже — полный список в окне Альтрона" if more > 0 else ""
    return "Напоминания: " + "; ".join(f"{when_text(r['at'])} — {r['text']}{rep(r)}" for r in items[:10]) + tail + "."


def clear_reminders() -> str:
    with _locked():
        items = _load()
        _save([])
    for r in items:
        journal("deleted", r, how="все")
    return "Все напоминания удалены."


def due_reminders(grace: float = 0) -> list[str]:
    """Забрать наступившие напоминания (опоздавшие больше чем на grace секунд).
    Разовые удаляются, повторяющиеся переносятся на следующий раз."""
    with _locked():
        items = _load()
        now = time.time()
        due = [r for r in items if r["at"] <= now - grace]
        if due:
            keep = [r for r in items if r["at"] > now - grace]
            for r in due:
                if r.get("every"):
                    keep.append(_rescheduled(r))
            _save(keep)
    for r in due:
        journal("taken", r)
    return [r["text"] for r in due]


def _rescheduled(r: dict) -> dict:
    nr = {k: v for k, v in r.items() if k not in ("claimed", "claims", "notified")}
    nr["at"] = _next(r["at"], int(r["every"]), bool(r.get("weekdays")))
    return nr


# ---------- доставка: голос забирает, говорит и подтверждает ----------
CLAIM_TTL = 120     # голос взял, но не подтвердил за 2 мин (упал / завис) → напоминание снова в очереди
LATE = 180          # опоздание больше 3 мин (Мак спал, Альтрон был выключен) → «пока меня не было…»


def has_due() -> bool:
    now = time.time()
    return any(r["at"] <= now for r in _load())


def next_due() -> float | None:
    """Когда ближайшее напоминание (взятое голосом, но не подтверждённое, — через CLAIM_TTL)."""
    ts = [max(r["at"], r.get("claimed", 0) + CLAIM_TTL) for r in _load()]
    return min(ts) if ts else None


def claim_due() -> list[dict]:
    """Голос берёт наступившие напоминания. Из файла они уйдут только после ack() — когда сказаны."""
    now = time.time()
    with _locked():
        items = _load()
        got = [r for r in items if r["at"] <= now and now - r.get("claimed", 0) > CLAIM_TTL]
        for r in got:
            r["claimed"] = now
            r["claims"] = r.get("claims", 0) + 1
        if got:
            _save(items)
    return [dict(r, late=now - r["at"]) for r in got]


def ack(ids: list[str], how: str = "голос") -> None:
    """Сказано: разовые убрать, повторяющиеся перенести на следующий раз."""
    with _locked():
        items = _load()
        keep, done = [], []
        for r in items:
            if r.get("id") in ids:
                done.append(r)
                if r.get("every"):
                    keep.append(_rescheduled(r))
            else:
                keep.append(r)
        if done:
            _save(keep)
    for r in done:
        journal("spoken", r, how=how, late=round(time.time() - r["at"]))


def speech(items: list[dict], owner: str) -> str:
    """Что сказать вслух: вовремя — «напоминаю», с опозданием — «пока меня не было…»."""
    now_list = [r["text"] for r in items if r.get("late", 0) <= LATE]
    late = [r for r in items if r.get("late", 0) > LATE]
    parts = []
    if now_list:
        parts.append(f"{owner}, напоминаю: " + "; ".join(now_list) + ".")
    if late:
        def when_was(r: dict) -> str:
            t = time.localtime(r["at"])
            same = time.strftime("%F", t) == time.strftime("%F")
            return time.strftime("%H:%M" if same else "%d.%m в %H:%M", t)
        lst = "; ".join(f"на {when_was(r)} — {r['text']}" for r in late)
        parts.append(("Пока меня не было, пропущено напоминание: " if len(late) == 1 else
                      "Пока меня не было, пропущены напоминания: ") + lst + ".")
    return " ".join(parts)


def fallback_due(grace: float = 60) -> list[str]:
    """Сторож (core/supervisor.py): голос не сказал за grace секунд (спит, выключен, занят) →
    уведомление со звуком. Напоминание НЕ удаляется — голос скажет его, как только сможет.
    Совсем старые (разовые > 30 дней, повторы > 12 ч) — в журнал как пропущенные и убираются/переносятся."""
    now = time.time()
    out, missed = [], []
    with _locked():
        items = _load()
        keep, changed = [], False
        for r in items:
            late = now - r["at"]
            if late > (12 * 3600 if r.get("every") else 30 * 86400):   # разовое ждёт до 30 дней: Мак мог быть закрыт неделю
                missed.append(r)
                changed = True
                if r.get("every"):
                    keep.append(_rescheduled(r))
                continue
            if late > grace and not r.get("notified"):
                r["notified"] = now
                out.append(r)
                changed = True
            keep.append(r)
        if changed:
            _save(keep)
    for r in out:
        journal("notified", r, late=round(now - r["at"]))
    for r in missed:
        journal("missed", r, late=round(now - r["at"]))
    return [r["text"] for r in out]


def _was_promised(low: str) -> str | None:
    """«Я же говорил, напомни в 10.01» в 10:30 → честно: было ли такое напоминание и что с ним стало."""
    import when
    tail = re.sub(r"^.*?(напомни\w*|напоминани\w*)", "", low)
    if re.search(r"завтра|через|числа|недел|месяц|утром|вечером|" + when.WEEK_RX + "|" + when.MONTH_RX, tail):
        return None   # названа дата/срок — это новая просьба
    p = when.parse(tail)
    if not p:
        return None
    at = p[0]
    if at - time.time() < 20 * 3600:   # время ещё впереди сегодня → обычная новая просьба
        return None
    at -= 86400                         # «в 10:01» уже прошло → речь о сегодняшнем 10:01
    if time.time() - at > 12 * 3600:
        return None
    hm = time.strftime("%H:%M", time.localtime(at))
    hits = [r for r in recent_journal(1) if abs(r.get("at", 0) - at) < 90 and r.get("text")]
    if hits:
        r = hits[-1]
        ev = {e["event"] for e in recent_journal(1) if e.get("id") == r.get("id")}
        if "spoken" in ev:
            return f"Да, на {hm} было «{r['text']}» — я его сказал вслух. Повторить? Скажите «напомни через 10 минут {r['text']}»."
        if "notified" in ev:
            return f"Да, на {hm} было «{r['text']}» — пришло только уведомлением, вслух не сказал. Простите. Поставить снова?"
        return f"Да, на {hm} было «{r['text']}», но я его не сказал — это моя ошибка. Скажите «напомни через 10 минут {r['text']}», поставлю снова."
    try:   # в журнале нет — может, обещал в разговоре, а напоминание потерялось (так было 01.12 в 10:01)
        day = (ROOT / "memory" / "dialogs" / f"{time.strftime('%Y-%m-%d', time.localtime(at))}.md").read_text(encoding="utf-8")
        hit = re.findall(rf"\b{hm}\s+напомню:?\s*([^\n*]{{2,80}}?)\s*[.!\n]", day)
    except OSError:
        hit = []
    if hit:
        what = hit[-1].strip(" .:")
        return (f"Вы правы: я обещал на {hm} «{what}», но напоминание потерялось — это был сбой, он исправлен. "
                f"Простите. Скажите «напомни через 10 минут {what}» — поставлю снова.")
    return (f"Честно: напоминания на {hm} у меня не записано — значит, тогда я его не поставил. Простите. "
            f"Скажите «напомни через N минут <что>» или «напомни завтра в {hm} <что>» — поставлю.")


def notify(text: str) -> None:
    # Текст — аргументом, а не подстановкой в скрипт: кавычки и кириллица не ломают AppleScript.
    subprocess.run(["osascript", "-e", "on run argv", "-e",
                    'display notification (item 1 of argv) with title "Альтрон"', "-e", "end run", text],
                   check=False, timeout=10)


# ---------- управление Mac ----------
APPS = {"сафари": "Safari", "safari": "Safari", "хром": "Google Chrome", "chrome": "Google Chrome",
        "телеграм": "Telegram", "telegram": "Telegram", "музыку": "Music", "музыка": "Music",
        "заметки": "Notes", "календарь": "Calendar", "калькулятор": "Calculator",
        "терминал": "Terminal", "файнд": "Finder", "finder": "Finder", "фото": "Photos",
        "настройки": "System Settings", "почту": "Mail", "почта": "Mail", "ютуб": "https://youtube.com",
        "youtube": "https://youtube.com", "final cut": "Final Cut Pro", "файнал кат": "Final Cut Pro"}

# 20.12: как называть программу в ответе (по-русски, с большой буквы) и как найти её по любому написанию
APP_SAY = {"Calculator": "Калькулятор", "Notes": "Заметки", "Calendar": "Календарь", "Terminal": "Терминал",
           "Photos": "Фото", "System Settings": "Настройки", "Mail": "Почту", "Music": "Музыку",
           "Google Chrome": "Chrome", "Final Cut Pro": "Final Cut Pro"}
_APP_BY_LOW = {v.lower(): v for v in APPS.values() if not v.startswith("http")}
_APP_BY_LOW.update({"google chrome": "Google Chrome", "гугл хром": "Google Chrome", "system preferences": "System Settings"})


def _find_app(name: str) -> str | None:
    """Программа по неточному имени: /Applications, ~/Applications, системные — без учёта регистра."""
    low = name.lower().removesuffix(".app")
    hits = []
    for d in ("/Applications", os.path.expanduser("~/Applications"), "/System/Applications", "/System/Applications/Utilities"):
        try:
            for f in os.listdir(d):
                if f.endswith(".app"):
                    st = f[:-4]
                    if st.lower() == low:
                        return st
                    if low in st.lower() and len(low) >= 4:
                        hits.append(st)
        except OSError:
            continue
    return min(hits, key=len) if hits else None


def _app_running(app: str, wait: float = 2.5) -> bool:
    """Программа действительно запущена (проверка после open -a, до 2,5 с)."""
    end = time.time() + wait
    while True:
        r = subprocess.run(["osascript", "-e", f'application "{app}" is running'], capture_output=True, text=True, check=False)
        if r.stdout.strip() == "true":
            return True
        if time.time() > end:
            return False
        time.sleep(0.25)


# Опасные действия: фраза → (описание, команда). Выполняются только после «да».
DANGER = [
    (r"(?:выключи|выруби|отключи) (компьютер|комп|мак|макбук|ноутбук)\b", "выключить Mac",   # 21.12 аудит #94: граница слова, «комп»
     ["osascript", "-e", 'tell application "System Events" to shut down']),
    (r"перезагрузи (компьютер|комп|мак|макбук|ноутбук)\b", "перезагрузить Mac",
     ["osascript", "-e", 'tell application "System Events" to restart']),
    (r"(усыпи|переведи в сон|отправь в сон) (компьютер|комп|мак|макбук|ноутбук)\b", "усыпить Mac", ["pmset", "sleepnow"]),
    (r"очисти корзину", "очистить корзину",
     ["osascript", "-e", 'tell application "Finder" to empty trash']),
    (r"выйди из (системы|учётной записи|учетной записи)", "выйти из учётной записи",
     ["osascript", "-e", 'tell application "System Events" to log out']),
]
NO = re.compile(r"^(нет|не надо|не нужно|отмена|отмени|стоп|не|no|net|ne nado|otmena|otmeni|stop|yo'q|yoq)\b", re.I)
# 21.12 аудит #44: любое отрицание или «потом» внутри ответа — это НЕ «да» («давай не будем», «да не хочу», «ок подожди»)
_NEG_W = (r"нет|не|ни|нельзя|отмен\w*|стоп|стой|позже|попозже|потом|подожд\w*|погоди\w*|погодь\w*|передумал\w*|нафиг|рано|"   # 21.12 mac-bench: «погоду» — не «погоди»
          r"yo.?q|emas|keyin|kutib|to.?xta\w*|net|ne|no|not|stop|later|wait|don.?t")
NEG = re.compile(rf"(?<!\w)({_NEG_W})(?!\w)|^да[, ]+ну\b", re.I)
YES = re.compile(rf"^(?!.*(?<!\w)({_NEG_W})(?!\w))(?!да[, ]+ну\b)(?!.*\b(?:google|гугл|siri|сири|алекса|alexa)\b)(да,? давай|да|da|davay|давай|подтверждаю|выполняй|делай|ха|xa|ha|ага|угу|"
                 r"ок|окей|ok|okay|конечно|mayli|xo.?p|xop|ha mayli)(?![-\w'’ʻ])", re.I)


_STD_DIRS = {"downloads": "Downloads", "documents": "Documents", "desktop": "Desktop", "загрузк": "Downloads", "документ": "Documents", "рабочий стол": "Desktop", "рабочего стола": "Desktop",
             "изображени": "Pictures", "картинк": "Pictures", "фильм": "Movies", "видео": "Movies", "музык": "Music"}


def _human_size(n: float) -> str:
    for u in ("байт", "КБ", "МБ", "ГБ"):
        if n < 1024 or u == "ГБ":
            return f"{n:.0f} {u}" if u == "байт" else f"{n:.1f} {u}".replace(".", ",")
        n /= 1024
    return ""


def _du(paths, limit: float = 2.0) -> tuple[int, int, bool]:
    """Сколько файлов и байт; не дольше limit секунд (на Рабочем столе бывает 170 тыс. файлов) — тогда «не меньше»."""
    files = size = 0
    t0 = time.time()
    for p in paths:
        if time.time() - t0 > limit:
            return files, size, True
        try:
            if p.is_symlink() or p.is_file():
                files += 1
                size += p.lstat().st_size
            elif p.is_dir():
                for q in p.rglob("*"):
                    if time.time() - t0 > limit:
                        return files, size, True
                    if q.is_file() and not q.is_symlink():
                        files += 1
                        size += q.stat().st_size
        except OSError:
            pass
    return files, size, False


def to_trash(paths) -> str:
    """В Корзину (не rm): NSFileManager.trashItemAtURL — можно вернуть из Корзины."""
    if os.environ.get("ALTRON_SELFTEST") == "1":
        return f"Переместил в Корзину: {__import__('ru_plural').pl(len(paths), 'объект', 'объекта', 'объектов')} (тест)."
    from Foundation import NSFileManager, NSURL
    fm, ok, bad = NSFileManager.defaultManager(), 0, []
    for p in paths:
        r = fm.trashItemAtURL_resultingItemURL_error_(NSURL.fileURLWithPath_(str(p)), None, None)
        if (r[0] if isinstance(r, tuple) else r):
            ok += 1
        else:
            bad.append(p.name)
    journal("trashed", None, n=ok, failed=bad[:5])
    return f"Переместил в Корзину: {__import__('ru_plural').pl(ok, 'объект', 'объекта', 'объектов')}." + (f" Не получилось: {', '.join(bad[:3])}." if bad else "") + " Вернуть можно из Корзины."


def delete_ask(low: str, state: dict) -> str:
    """21.12 (правило хозяина: про удаление — спрашивать): показать, что и сколько удалится, после «да» — в Корзину.
    Отказ — только для пути вне домашней папки, системного или самой стандартной папки целиком."""
    home = Path.home()
    rest = re.sub(r"^(?:удали|сотри|снеси|уничтожь|очисти|o'?chir)\s+(?:мне\s+)?", "", low).strip(" .!?«»\"")
    if rest.startswith("/") or rest.startswith("~"):
        p = Path(os.path.expanduser(rest)).resolve()
        if p.parent == home and not p.name.startswith("."):
            return f"Саму папку «{p.name}» удалять не буду — она системная. Могу убрать в Корзину то, что внутри: скажите «очисти папку {p.name}»."
        if not str(p).startswith(str(home) + "/") or p.name.startswith(".") or "/Library/" in str(p) or "/." in str(p):
            return "Это вне ваших папок или системное — удалять не буду."
        if not p.exists():
            return f"Не нашёл «{rest}»."
        targets, title = [p], f"«{p.name}»"
    else:
        key = next((k for k in _STD_DIRS if k in rest), None)
        if not key:
            name = re.sub(r"^(?:папк\w*|файл\w*)\s+", "", rest).strip(" «»\"")
            hits = [q for d in ("Desktop", "Downloads", "Documents") for q in (home / d).glob("*")
                    if name and q.name.lower() == name.lower() or (name and q.stem.lower() == name.lower())] if name else []
            if not hits:
                return f"Не нашёл «{name or rest}» на Рабочем столе, в Загрузках и Документах. Скажите полный путь."
            if len(hits) > 1:
                return "Нашёл несколько: " + "; ".join(f"{h.parent.name}/{h.name}" for h in hits[:5]) + ". Скажите полный путь."
            targets, title = hits, f"«{hits[0].parent.name}/{hits[0].name}»"
        else:
            d = home / _STD_DIRS[key]
            targets = [q for q in d.iterdir() if not q.name.startswith(".")] if d.is_dir() else []
            if not targets:
                return f"Папка «{d.name}» уже пустая."
            title = f"всё содержимое папки «{d.name}» (саму папку оставлю)"
    n, size, more = _du(targets)
    pl = __import__('ru_plural').pl(n, 'файл', 'файла', 'файлов')
    what = f"переместить в Корзину {title}: " + (f"больше {pl}, больше {_human_size(size)}" if more else f"{pl}, {_human_size(size)}")
    state["pending"] = (what, lambda: to_trash(targets), time.time(), "trash:" + title[:80], "high")
    return f"{what[0].upper() + what[1:]}. Вернуть можно будет из Корзины. Удалить? Скажите «да» или «нет»."


_CH = r"телеграм\w*|telegram|imessage|аймес+едж\w*|ватсап\w*|вотсап\w*|whatsapp|смс|sms"
_KIN_RU = r"мам\w*|пап\w*|жен\w|муж\w*|брат\w*|сестр\w*|сын\w*|доч\w*|бабушк\w*|дедушк\w*|дяд\w*|тёт\w*|тет\w*"
_NOT_WHO = re.compile(r"^(мне|себе|письмо|код|текст|стих\w*|статью|пост|сценарий|сообщение|ответ|отзыв|резюме|программу|функцию|"
                      r"песню|план|список|историю|рассказ|сказку|запрос|скрипт|e?mail|в|на|про|о|об|это|его|её|ее|им|всем)$", re.I)
_SEND_RU = re.compile(rf"^(?:напиши|отправь|пошли|скинь|сообщи|передай|черкни)(?:\s+(?:сообщение|смс|sms|эсэмэску))?"
                      rf"(?:\s+(?:в|через)\s+(?P<ch1>{_CH}))?\s+(?P<who>[А-ЯЁа-яёA-Za-z-]+)(?:\s+(?:в|через)\s+(?P<ch2>{_CH}))?"
                      rf"\s*[,:—-]?\s*(?:что(?:бы)?\s+)?(?P<msg>.+)$", re.I)
_SEND_UZ = re.compile(r"^(?P<who>[a-zʻ'’]+?)(?:ga)\s+(?:(?P<ch>telegram|imessage|whatsapp)\w*\s+)?(?:(?P<m1>.+?)\s+(?:deb\s+)?)?"
                      r"(?:xabar\s+)?(?:yoz|yubor|jo'?nat)(?:ib\s+qo'?y)?(?:\s*[:,]?\s*(?P<m2>.+))?$", re.I)


def _nom_ru(w: str) -> str:
    """«Алишеру» → «Алишер», «Ахмеду» → «Ахмед», «маме» → «мама» — для показа и поиска в Telegram."""
    lw = w.lower()
    for suf, rep in (("ой", "а"), ("ей", "я"), ("е", "а"), ("у", "а"), ("ю", "я")):
        if re.fullmatch(_KIN_RU, lw) and lw.endswith(suf):
            return (lw[: -len(suf)] + rep).capitalize()
    for suf in ("ом", "у", "е", "а"):
        if lw.endswith(suf) and len(lw) - len(suf) >= 3 and not re.fullmatch(_KIN_RU, lw):
            return w[: -len(suf)]
    return w


def quick_send(text: str, low: str, state: dict) -> str | None:
    """Обёртка: Контакты/Messages не ответили (холодный старт, таймаут osascript) — честно сказать, а не отдавать
    просьбу мозгу/агенту (21.12 стенд: агент 66 с готовил osascript и показывал код)."""
    try:
        return _quick_send(text, low, state)
    except Exception as e:  # noqa: BLE001
        l = (low or "").strip()
        if re.match(r"^(напиши|отправь|пошли|скинь|сообщи|передай|черкни|позвони|набери)\b", l) \
                or re.search(r"\b(yoz|yubor|qo'?ng'?iroq\s+qil)\b", l):
            import altron
            altron.log("quick_send_error", error=str(e)[:200])
            uz = bool(re.search(r"\b(yoz|yubor|qo'?ng'?iroq)\b", l))
            return ("Kontaktlar hozir javob bermadi — bir soniyadan keyin yana ayting." if uz
                    else "Контакты сейчас не ответили — скажите ещё раз через пару секунд. Ничего не отправлял.")
        raise


def _quick_send(text: str, low: str, state: dict) -> str | None:
    """21.12 (hub): «напиши маме, что опоздаю», «onamga yoz kechikaman» — сразу вопрос «кому и что» с «да/нет»,
    без мозга и агента (они отвечали 8–77 с и показывали хозяину код osascript). Отправка — только после «да»."""
    t = text.strip().strip(".!")
    uz = False
    mc = re.match(r"^([a-zʻ'’]+?)ga\s+(?:qo'?ng'?iroq\s+qil|telefon\s+qil|zvonit)\w*$", t, re.I)
    if mc:   # «akamga qo'ng'iroq qil» — звонок с «ha/yo'q», как «позвони …»
        import mac_extra
        r = mac_extra.call(mc.group(1), state)
        if state.get("pending"):
            num = re.search(r"\(([^)]+)\)", r)
            return f"{mc.group(1).capitalize()}ga qo'ng'iroq qilaymi{f' ({num.group(1)})' if num else ''}? «ha» yoki «yo'q» deng."
        return f"Kontaktlarda «{mc.group(1)}» raqami topilmadi." if r.startswith("Не нашёл") else r
    m = _SEND_RU.match(t)
    if m:
        who, msg, ch = m.group("who"), m.group("msg").strip(" «»\"'"), (m.group("ch1") or m.group("ch2") or "").lower()
    else:
        m = _SEND_UZ.match(t)
        if not m or not (m.group("m1") or m.group("m2")):
            return None
        uz, who, ch = True, m.group("who"), (m.group("ch") or "").lower()
        msg = (m.group("m1") or m.group("m2")).strip(" «»\"'")
    m2 = re.match(r"^([А-ЯЁA-Z][а-яёa-z-]+)\s*:\s*(.+)$", msg) if not uz else None
    if m2:   # «напиши в телеграм Тестовый Контакт: привет» — имя из двух слов
        who, msg = f"{who} {m2.group(1)}", m2.group(2).strip()
    if _NOT_WHO.match(who) or not msg or re.match(r"(?i)(фото|файл|видео|документ|голосов|это|его|её|скрин)", msg):
        return None
    if not uz and not (who[0].isupper() or re.fullmatch(_KIN_RU, who.lower())):
        return None   # «напиши стихи про весну» — не человек
    if re.search(r"ватсап|вотсап|whatsapp", ch):
        return None   # у WhatsApp свой путь (ключ Cloud API / черновики)
    name = _nom_ru(who) if not uz else who
    if not re.search(r"телеграм|telegram", ch) and not re.search(r"[+@\d]", who):
        import apple_pim   # 21.12: несколько совпадений («Мама», «Мама Дильноза») — переспрос, а не первый попавшийся
        people = [p for p in apple_pim.find_people(name if not uz else who) if p["phones"] or p["emails"]]
        if len({p["name"] for p in people}) > 1:
            names = ", ".join(sorted({p["name"] for p in people})[:5])
            return (f"Kimga: {names}? To'liq ismini ayting." if uz else f"Кому именно: {names}? Скажите имя полностью.")
    if re.search(r"телеграм|telegram", ch):
        import tg
        r = tg.prepare_send(name, msg, state)
    else:
        import imessage_agent
        r = imessage_agent.send(name if not uz else who, msg, state)
    A_log = __import__("altron").log
    A_log("quick_send", ch=ch or "imessage", asked=bool(state.get("pending")))
    if uz:
        if state.get("pending"):
            to = re.search(r"(?:iMessage|«)\s*([^:«»]+?)(?:»)?:", r)
            return (f"{who.capitalize()}ga ({to.group(1).strip() if to else who}) {'Telegram' if 'telegram' in ch else 'iMessage'} yuboraymi: «{msg}»? "
                    "«ha» yoki «yo'q» deng.")
        if r.startswith("Не нашёл"):
            return f"Kontaktlarda «{who}» topilmadi. Raqamini ayting."
    return r


def computer(low: str, state: dict) -> str | None:
    """Команды управления Mac. None — если фраза не про это."""
    if re.match(r"^(?:удали|сотри|снеси|уничтожь|очисти|o'?chir)\s+(?:мне\s+)?(?:всю\s+|все\s+|всё\s+)?(?:[/~]|папк\w*|файл\w*|загрузк\w*|документ\w*|рабочий\s+стол|"
                r"фото\w*|видео\w*|всё\s+(?:с|из|в)\s+)", low):   # 21.12 стенд Мака: раньше уходило агенту без переспроса
        return delete_ask(low, state)
    for pat, what, cmd in DANGER:
        if re.search(pat, low):
            if re.search(r"\bчерез\b|\bкогда\b|\bпосле\b|\bпотом\b|\bв\s+\d", low) or parse_when(low):   # 21.12 аудит #71
                return f"«{what}» по времени я не ставлю — сейчас ничего не делаю. Скажите «{what.split()[0]} Mac», когда будет нужно."
            if not state.get("spoken"):
                return f"«{what}» — опасное действие. Скажите его мне голосом, я переспрошу."
            state["pending"] = (what, cmd, time.time(), "danger:" + what, "high")
            return f"Вы точно хотите {what}? Скажите «да» или «нет»."
    m = re.match(r"^(открой|запусти)\s+(сайт\s+)?(.+)", low)
    if m:
        name = m.group(3).strip(" .!")
        target = APPS.get(name) or _APP_BY_LOW.get(name) or name
        if m.group(2) or re.match(r"^[\w.-]+\.(com|ru|uz|org|net|io)$", name):
            target = name if name.startswith("http") else "https://" + name
        if target.startswith("http"):
            r = subprocess.run(["open", target], capture_output=True, check=False)
        else:
            try:   # 20.12: как Skydive — курсор сам едет к значку в Dock и нажимает; open -a ниже — страховка
                import mac_hands
                mac_hands.dock_click(target, f"Открываю {target}")
            except Exception:  # noqa: BLE001
                pass
            r = subprocess.run(["open", "-a", target], capture_output=True, check=False)
            if r.returncode != 0 and (found := _find_app(target)):      # «открой резолв» → DaVinci Resolve
                target = found
                r = subprocess.run(["open", "-a", target], capture_output=True, check=False)
            if r.returncode != 0:
                return f"Не нашёл программу «{name}»."
            say = APP_SAY.get(target, target if target != name else name[:1].upper() + name[1:])
            if not os.environ.get("ALTRON_SELFTEST") and not _app_running(target):
                return f"Запустил {say}, но окно пока не появилось — проверьте."   # честно, а не «открываю»
            return f"Открываю {say}."
        return f"Открываю {name}." if r.returncode == 0 else f"Не смог открыть {name}."
    import mac_control   # 01.12: громкость/звук — с проверкой результата (не «готово», если macOS отказала)
    import understand
    lowd = understand.words_to_digits(low)
    m = re.search(r"(прибавь|добавь|увеличь|повысь|подними|убавь|уменьши|понизь|снизь|опусти)\s+(?:громкость|звук)\s+на\s+(\d{1,3})\b", lowd)
    if m:   # 21.12 аудит #68: «прибавь громкость на 20» — это +20, а не 20
        n = int(m.group(2))
        return mac_control.volume(n if m.group(1) in ("прибавь", "добавь", "увеличь", "повысь", "подними") else -n)
    m = re.search(r"громкость\s+(на\s+)?(\d+)\b", lowd)
    if m:
        v = int(m.group(2))
        fix = re.search(r"\b(?:нет|точнее|вернее|лучше)[,\s]+(?:на\s+)?(\d+)\b", lowd[m.end():])
        if fix:   # 21.12 аудит #70: «громкость на сорок, нет, на пятьдесят» — берём поправку
            v = int(fix.group(1))
        if v > 100:   # 21.12 аудит #67: не ставить молча максимум
            return f"Громкость бывает от 0 до 100, а вы сказали {v}. На сколько поставить?"
        return mac_control.volume(value=v)
    if re.search(r"(выключи звук|без звука)", low):
        return mac_control.mute(True)
    if re.search(r"(включи звук)", low):
        return mac_control.mute(False)
    return None


_DECIDED = {"note:rem"}   # 21.12 nb #127: ключи, где место само смотрит guard.decision (см. confirm)


def confirm(low: str, state: dict) -> str | None:
    """Ответ на вопрос «вы точно хотите…?». None — если ничего не ждём.
    Понимает «да», «нет», «всегда да», «никогда» (см. core/guard.py: опасное «всегда да» не запоминается)."""
    import guard
    pending = state.pop("pending", None)
    if not pending:
        return None
    what, cmd, asked = pending[:3]
    key = pending[3] if len(pending) > 3 else "act:" + what.lower()[:120]
    risk = guard.risk_of(what, pending[4] if len(pending) > 4 else ("high" if not callable(cmd) else None))
    if time.time() - asked > (120 if risk == "high" else 300):
        # 21.12 nb #138: просроченный вопрос — честно сказать, а не отдать «да» мозгу (он ответит «Хорошо» без действия)
        lw = low.strip().lower()
        if YES.match(lw) or guard.ALWAYS_YES.match(lw):
            return f"Вопрос про «{what}» устарел — скажите команду ещё раз."
        if NO.match(lw) or guard.ALWAYS_NO.match(lw):
            return "Хорошо, не делаю."
        return None
    low = low.strip()
    note = ""
    # 21.12 nb #127: «всегда да/никогда» запоминаем, только если вопрос задан через guard.ask (он смотрит decision)
    # или место само смотрит guard.decision; иначе — честно, без «Запомнил»
    kept = getattr(cmd, "__qualname__", "").startswith("_counted.") or key in _DECIDED
    if not kept and guard.ALWAYS_NO.match(low):
        return "Хорошо, отменил. Насовсем это не запоминаю — в другой раз спрошу снова."
    if not kept and guard.ALWAYS_YES.match(low):
        if re.search(r"удал|забы|сотр|стер|очист", what.lower()):
            state["pending"] = pending
            return "Удаление «всегда» не разрешаю — подтвердите этот раз простым «да»."
        note = " Насовсем не запоминаю — в другой раз спрошу снова."
    elif guard.ALWAYS_NO.match(low):
        return guard.remember(key, what, risk, yes=False)
    elif guard.ALWAYS_YES.match(low):
        note = " " + guard.remember(key, what, risk, yes=True)
    elif not YES.match(low):
        if not NO.match(low) and not NEG.search(low):   # не «да» и не «нет» («конечно нет» — это нет, 04.12 night) (например «каждые 5 минут») — пусть разберут другие команды
            state["pending"] = pending
            return None
        if not NO.match(low) and len(low.split()) >= 3 and re.match(
                r"^(?:открой|найди|включи|выключи|запусти|покажи|поставь|сделай|создай|напиши|посчитай|переключись|зайди|перейди)\b", low):
            # 21.12 mac-bench: новая команда во время вопроса («открой Safari и найди …») — вопрос снят, команда не теряется
            import sys as _sys
            log_drop = getattr(_sys.modules.get("altron"), "log", None)
            if callable(log_drop):
                log_drop("pending_dropped", what=str(what)[:80], by=low[:60])
            return None
        return "Хорошо, отменил."
    try:   # 02.12 jarvis-security: если задан PIN — опасное только «да» + PIN
        import security_ops
        if risk == "high" and not security_ops.pin_ok(low):
            return ("Не выполнил: для опасного действия нужен PIN. Скажите команду заново и ответьте «да» и PIN."
                    if security_ops.pin_set() else   # 21.12 audit #260: PIN не задан — речь о чётком «да», не о PIN
                    "Не выполнил: для опасного нужно чёткое «да». Скажите команду заново и ответьте просто «да». "
                    "(Можно задать PIN: «задай пин-код 1234».)")
    except Exception:  # noqa: BLE001
        pass
    # 21.12 nb #137: «да» хозяина — его решение, не зацикливание; LoopGuard — только когда фразы гонит агент
    stop = guard.check("confirm:" + key, {}) if state.get("_agent") else None
    if stop:
        return stop
    if callable(cmd):          # например, отправка в Telegram (core/tg.py)
        return (cmd() or "Готово.") + note
    try:   # 01.12: ждём ответ macOS — «Выполняю» только если команда принята, иначе честно
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return f"Выполняю: {what}.{note}"
    if r.returncode != 0:
        import mac_control
        return f"Не получилось {what}: {mac_control.why(r.stderr or r.stdout)}."
    return f"Выполняю: {what}.{note}"


def wants_chat(low: str) -> bool:
    """«открой чат», «открою чат, хочу поговорить с тобой», «поговорить в чате», а также недослышанное «откроет»."""
    low = re.sub(r"^альтрон[,.!\s]*", "", low)
    if re.search(r"телеграм|telegram|ватсап|whatsapp|инстаграм", low):
        return False
    if re.search(r"чат\w*\s+с\s+(?!тобой)", low):   # «чат с Акмалем» — это Telegram
        return False
    if re.search(r"(?:^|\s)не\s+(?:откр|покаж|запуск|включ|нужен|надо)", low):
        return False   # 21.12 аудит #79: «не открывай чат»
    if low in ("открой", "открою", "откроет", "открой его", "чат"):
        return True
    # «окно» — это чат, только если отдельно или «окно чата/Альтрона/для переписки» (не «покажи окно Finder»)
    return bool(re.search(r"(откр\w*|покажи|запусти|включи|дай)\s+(мне\s+)?(свой |твой |наш |мой |мини[- ]?)?"
                          r"(чат(?=\s*$|\s+(альтрона|с тобой|для переписки))|окно\s+(чата|альтрона|для переписки|переписки|с тобой))"   # аудит #79
                          r"|(поговорить|поболтать|пообщаться|переписываться|писать)\s+(с тобой\s+)?(в|через)\s+(чат|окн)", low))


def handle(text: str, state: dict) -> str | None:
    low = text.lower().strip(" .!?")
    if state.get("tg_drafts"):   # «ответ 2: …», «отправь ответ 1» — правка черновиков клиентам, не отмена
        import tg_clients
        r = tg_clients.edit(text, low, state)
        if r:
            return r
    import uz_dub   # 03.12 «озвучь на узбекском <видео>» → перевод на проверку → «да, озвучивай» → видео
    r = uz_dub.command(text, state)
    if r:
        return r
    import app_control   # 04.12 mcp-apps: Blender / DaVinci Resolve / After Effects через свои MCP-серверы
    r = app_control.command(text, state)
    if r:
        return r
    import installer   # «установи из GitHub …»: поиск → план → «да» → установка (раньше общего «да/нет»)
    r = installer.command(text, state)
    if r:
        return r
    import tasks_sched   # задачи по расписанию: «каждый день в 9 пришли сводку», «какие задачи», «удали задачу 2»
    r = tasks_sched.command(text, state)
    if r:
        return r
    if "pending" in state:
        r = confirm(low, state)
        if r:
            return r
    import understand
    if understand.not_command(low):   # 21.12 аудит #50/#72: «не делай громче», «тише едешь — дальше будешь» — не исполнять
        return "Хорошо, не буду."
    import jx   # 02.12 jarvis-core круг 2: агенты/фон, цели-проекты, жизнь, навыки, модели, персона, диагностика, медиа…
    r = jx.command(text, state)
    if r:
        return r
    # Local, deterministic GitHub commands and /watch shortcut. Keep this before
    # the online intent/tool router so the basics still work in offline mode.
    import github_plugins
    r = github_plugins.command(text, state)
    if r:
        return r
    if re.fullmatch(r"(какие|мои) (разрешения|одобрения)[?]*|что ты делаешь без вопроса[?]*", low):
        import guard
        return guard.listing()
    if re.fullmatch(r"(забудь|сбрось|удали) (все )?(разрешения|одобрения)[.!]*", low):
        import guard
        return guard.forget()
    if wants_chat(low):
        subprocess.run(["open", "-a", os.path.expanduser("~/Applications/Altron Mini.app")], check=False)
        return "Открыл чат. Пишите."
    m = re.match(r"^(запиши|сохрани|создай|сделай)( это| мне)?\s+(в заметк\w*|заметку)\s*[:,—-]?\s*(.+)", low, flags=re.S)
    if m:
        import apps
        body = text.strip()[m.start(4):] if len(text.strip()) == len(low) else m.group(4)
        when = parse_when(body.lower())
        if when:   # nb #68: заметка — целиком (время не вырезаем); напоминание — только по просьбе, иначе спросить
            at, rest = when
            what = re.sub(r"\s+", " ", rest).strip(" ,.:") or body
            r = apps.note(body)
            if re.search(r"напомн|напомина", low):
                _add_item({"at": at, "text": what})
                return f"{r} И напомню {when_text(at)}: {what}."
            if state is not None and at > time.time():
                def _rem(at=at, what=what) -> str:
                    _add_item({"at": at, "text": what})
                    return f"Напомню {when_text(at)}: {what}."
                import guard   # 21.12 nb #127: «всегда да»/«никогда» на этот вопрос — действуют
                dec = guard.decision("note:rem")
                if dec == "always_approve":
                    return f"{r} {_rem()}"
                if dec == "always_deny":
                    return r
                state["pending"] = (f"напоминание {when_text(at)}: {what}", _rem, time.time(), "note:rem", "low")
                return f"{r} Поставить напоминание {when_text(at)}? Скажите «да»."
            return r
        return apps.note(body)
    if re.search(r"(удали|отмени|сотри|убери)\s+напоминани[ея]\s+\S|(не|больше не)\s+напоминай", low):
        return delete_reminder(text, state)
    # «я же говорил, напомни в 10.01» — если это время уже прошло сегодня, это упрёк, а не новая просьба
    import when as _when
    m = re.search(r"\b(я|ya)\s+((же|je|zhe)\s+)?((тебе|tebe)\s+)?(говорил|просил|сказал|govoril|prosil|skazal)", low)
    if m and re.search(r"напомни|напомина", _when.latin(low)):
        r = _was_promised(_when.latin(low))
        if r:
            return r
    # «(я же говорил,) сделай/поставь напоминание (на|в) 10.01 …» → «напомни в 10.01 …» (01.12: уходило в болтовню, а мозг врал «напомню»)
    m = re.search(r"(сделай|поставь|создай|добавь|установи|заведи)\s+(мне\s+)?напоминани\w*\s+(на\s+)?", low)
    if m:
        rest = text[m.end():].strip()
        text = "напомни " + ("в " if re.match(r"\d", rest) else "") + rest
        low = text.lower().strip(" .!?")
    import when as _when
    lat = _when.latin(low) if re.search(r"[a-z]", low) else low   # транслит / узбекский: «napomni…», «… eslat»
    r = timer_command(lat)   # 04.12 night: отмена таймера и «сколько осталось» — раньше, чем «таймер …» → новый
    if r:
        return r
    ask_back = (re.search(r"\bнапомнишь\b|\b(?:я|ya)\s+(?:же\s+)?(?:просил|говорил|сказал)\b|^(?:будильник|таймер)\w*\s+(?:не\s|сработал|"
                          r"прозвенел|звенел|работает)|^напомни(?:[,\s]+мне)?[,\s]+(?:как|кто|где|какой|какая|какое|какие|пароль|номер|"
                          r"о\s+ч[её]м|про\s+что|сколько|что\s+(?:я|ты|мы|он|она|там|было|такое))\b", lat)
                and not _every(lat) and not (re.search(r"^напомни", lat) and parse_when(lat) and "?" not in text))
    if ask_back:
        return None   # 21.12 аудит #66: вопрос/жалоба со словом «напомни/таймер» — не новая просьба
    if re.search(r"eslatmalar|eslatmalarim|eslatmalarni", low) and not parse_when(lat):   # 21.12: «eslatmalarim qanday» — список
        return list_reminders()
    if re.match(r"^(?:отмени|удали|выключи|убери|сними)\s+(?:мой\s+|все\s+)?будильник\w*", low):   # 21.12: было «скажи агенту»
        return cancel_alarms()
    m = re.match(r"^(?:перенеси|передвинь|сдвинь|перемести)\s+(?:мо[её]\s+)?(?:напоминани\w*|будильник\w*)?\s*(?:про\s+|о\s+)?"
                 r"(?P<what>.*?)\s*(?:на|в)\s+(?P<to>(?:\d|час|полчас|пол\s|минут|завтра|послезавтра|понедельник|вторник|сред|четверг|пятниц|суббот|воскрес).*)$", low)
    if m:   # 21.12: «перенеси напоминание про хлеб на час позже» — раньше создавалось новое «перенеси напоминание…»
        return reschedule(m.group("what"), m.group("to"))
    if re.search(r"^(напомни|напоминай|поставь таймер|таймер|будильник)", lat) or re.search(
            r"^(?:поставь|заведи|установи|включи|сделай)\s+(?:мне\s+)?будильник", lat) or (
            re.search(r"напомина|напомни", lat) and (_every(lat) or parse_when(lat))):
        return add_reminder(text)
    if re.search(r"(какие|мои|список)\s+напоминан", low):
        return list_reminders()
    m = re.search(r"(?P<neg>\bне\s+)?(удали|отмени|сотри|убери)\s+(?P<all>все\s+)?напоминан\w*\s*(?P<rest>.*)$", low)
    if m:   # 21.12 аудит #45: всё стираем только по «удали все напоминания» и после «да»
        if m.group("neg"):
            return "Хорошо, напоминания не трогаю."
        items = _load()
        if not items:
            return "Напоминаний нет."
        rest = m.group("rest").strip()
        ex = re.match(r"кроме\s+(.+)", rest)
        if ex:
            ws = [w[:max(3, min(5, len(w) - 2))] for w in re.findall(r"[а-яёa-z0-9]{3,}", ex.group(1)) if w != "про"]
            gone = [r for r in items if not any(w in r["text"].lower() for w in ws)]
            if not ws or len(gone) == len(items):
                return "Не понял, какое оставить. " + list_reminders()

            def _drop_except():
                with _locked():
                    cur = _load()
                    _save([r for r in cur if any(w in r["text"].lower() for w in ws)])
                for r in gone:
                    journal("deleted", r, how="кроме")
                return f"Удалил напоминаний: {len(gone)}."
            state["pending"] = (f"удалить {__import__('ru_plural').pl(len(gone), 'напоминание', 'напоминания', 'напоминаний')}, кроме «{ex.group(1)}»", _drop_except, time.time(), "rem:except", "low")
            return f"Удалить {__import__('ru_plural').pl(len(gone), 'напоминание', 'напоминания', 'напоминаний')}, кроме «{ex.group(1)}»? Скажите «да»."
        if rest:
            return delete_reminder(rest, state)
        if not m.group("all"):
            return "Какое напоминание удалить? " + list_reminders()
        state["pending"] = (f"удалить все напоминания ({len(items)})", clear_reminders, time.time(), "rem:clear", "low")
        return f"Удалить все напоминания ({len(items)})? Скажите «да»."
    import apple_pim   # Календарь/Контакты/Заметки/Почта Apple: «что у меня завтра», «какой номер у …», «есть новые письма?»
    r = apple_pim.command(text, state)
    if r:
        return r
    import yt_dash   # «покажи аналитику ютуба», «что ты выложил за ночь» → свой дашборд /dashboard
    r = yt_dash.command(text)
    if r:
        return r
    import history_channel   # канал про историю: «ролик про историю: <тема>», «разбери пример <ссылка>»
    r = history_channel.command(text)
    if r:
        return r
    import editor   # «смонтируй видео <путь>» → паузы, субтитры, музыка, громкость, превью → videos/edits
    r = editor.command(text)
    if r:
        return r
    import capcut   # «собери рилс в капкат из <папка>» → проект CapCut
    r = capcut.command(text)
    if r:
        return r
    import yt_autopost   # «загружай, я выгрузил» → видео из iCloud «Altron YouTube» → шортс+название → YouTube по расписанию (после «да»)
    r = yt_autopost.command(text, state)
    if r:
        return r
    import yt_upload   # «выложи последний шортс» → план → «да» → youtube-mcp-cli (private по умолчанию)
    r = yt_upload.command(text, state)
    if r:
        return r
    import yt_channel   # автопилот YouTube: шортсы из новых видео, отчёт, комментарии (публикует только после «да»)
    r = yt_channel.command(text, state)
    if r:
        return r
    import business   # My Shop: аналитика соцсетей, публикация видео, ответы клиентам (всё отправляет только после «да»)
    r = business.handle(text, low, state)
    if r:
        return r
    if re.search(r"телеграм|telegram|чат\w* с|переписк", low):
        import tg
        r = tg.handle(text, low, state)
        if r:
            return r
    if re.search(r"инстаграм|instagram", low) and re.search(r"анализ|разбер|проанализир|статистик", low):
        import insta
        return insta.handle(text)
    if not any(re.search(pat, low) for pat, _, _ in DANGER):
        import mac_control
        r = mac_control.handle(text, low, state)
        if r:
            return r
        import apps
        r = apps.handle(low)
        if r:
            return r
    r = computer(low, state)
    if r:
        return r
    import mac_learn   # выученные действия; новая просьба про Mac → мозг предложит, выполню после «да»
    return mac_learn.handle(text, low, state)

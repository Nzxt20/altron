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


def _every(low: str) -> tuple[int, bool, str] | None:
    """Найти повтор в фразе → (период, только будни, фраза без повтора)."""
    for rx, sec, default, wd in EVERY_RE:
        m = re.search(rx, low)
        if m:
            rest = (low[:m.start()] + " " + low[m.end():]).strip()
            if default and not re.search(r"\b(в|к)\s+\d", rest):
                rest = f"в {default} " + rest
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
    what = re.sub(r"^(напомни(ть)?( мне)?|напоминай( мне)?|поставь таймер|таймер|будильник)\s*", "",
                  re.sub(r"\s+", " ", rest).strip()).strip(" ,.:")
    what = re.sub(r"\s*\bнапомни(ть)?( мне)?\s*$", "", what).strip(" ,.:")   # узбекский: «… eslat» в конце
    what = re.sub(r"^(напомни(ть)?|напоминай)( мне)?\s+", "", what).strip(" ,.:")
    return re.sub(r"^(на|что|чтобы|о том,? что|про|о|об)(\s+|$)", "", what).strip(" ,.:")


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
    if not rep and at < time.time() - 30:
        return f"Это время уже прошло ({time.strftime('%d.%m %H:%M', time.localtime(at))}). Скажите, когда напомнить: например «через 10 минут» или «завтра в 9»."
    item = {"at": at, "text": what or "напоминание без текста"}
    if re.search(r"таймер|taymer|timer", low):   # 04.12 night: метка — «отмени таймер», «сколько осталось» находят его
        item["timer"] = 1
    if rep:
        item.update(every=rep[0], weekdays=rep[1])
        item["at"] = _next(at, rep[0], True) if rep[1] else at
    _add_item(item)
    tail = "" if what else " О чём именно — не расслышал; если нужно, скажите заново с текстом."
    if rep:
        how = "по будням" if rep[1] else EVERY_NAME.get(rep[0], "регулярно")
        return f"Хорошо, буду напоминать {how}, первый раз {when_text(item['at'])}: {item['text']}.{tail}"
    if re.search(r"будильник|budilnik", low):   # 04.12 night: честно — это напоминание, не будильник в «Часах»
        return f"Поставил напоминание-будильник: {when_text(at)} — {item['text']}.{tail}"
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


def delete_reminder(text: str) -> str:
    """«удали напоминание про воду» — убрать подходящие по словам."""
    words = [w for w in re.findall(r"[а-яёa-z0-9]{3,}", text.lower())
             if w not in ("удали", "отмени", "сотри", "напоминание", "напоминания", "про", "убери", "больше", "напоминай")]
    with _locked():
        items = _load()
        keep = [r for r in items if not words or not any(w[:5] in r["text"].lower() for w in words)]
        gone = len(items) - len(keep)
        if gone:
            _save(keep)
    for r in items:
        if r not in keep:
            journal("deleted", r)
    return f"Удалил напоминаний: {gone}." if gone else "Такого напоминания не нашёл. Скажите «какие напоминания»."


def when_text(at: float) -> str:
    import when
    return when.say(at)


def list_reminders() -> str:
    items = sorted(_load(), key=lambda r: r["at"])
    if not items:
        return "Напоминаний нет."
    def rep(r: dict) -> str:
        if not r.get("every"):
            return ""
        return " (по будням)" if r.get("weekdays") else f" ({EVERY_NAME.get(r['every'], 'повтор')})"
    return "Напоминания: " + "; ".join(f"{when_text(r['at'])} — {r['text']}{rep(r)}" for r in items[:10])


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

# Опасные действия: фраза → (описание, команда). Выполняются только после «да».
DANGER = [
    (r"выключи (компьютер|мак|макбук|ноутбук)", "выключить Mac",
     ["osascript", "-e", 'tell application "System Events" to shut down']),
    (r"перезагрузи (компьютер|мак|макбук|ноутбук)", "перезагрузить Mac",
     ["osascript", "-e", 'tell application "System Events" to restart']),
    (r"(усыпи|переведи в сон|отправь в сон) (компьютер|мак|макбук|ноутбук)", "усыпить Mac", ["pmset", "sleepnow"]),
    (r"очисти корзину", "очистить корзину",
     ["osascript", "-e", 'tell application "Finder" to empty trash']),
    (r"выйди из (системы|учётной записи|учетной записи)", "выйти из учётной записи",
     ["osascript", "-e", 'tell application "System Events" to log out']),
]
NO = re.compile(r"^(нет|не надо|не нужно|отмена|отмени|стоп|не|no|net|ne nado|otmena|otmeni|stop|yo'q|yoq)\b", re.I)
NEG = re.compile(r"(?<!\w)(нет|не надо|не нужно|не делай|отмен\w*|yo.?q|net|no|stop|стоп)(?!\w)", re.I)   # 04.12 night
YES = re.compile(r"^(?!.*(?<!\w)(нет|не надо|не нужно|не делай|отмен\w*|yo.?q|net|no|stop|стоп)(?!\w))(да|da|davay|да,? давай|давай|подтверждаю|выполняй|делай|ха|xa|ha|ага|угу|ок|окей|ok|okay|конечно|mayli|xo.?p|xop|ha mayli)\b", re.I)   # 04.12 night: ага/угу/ок


def computer(low: str, state: dict) -> str | None:
    """Команды управления Mac. None — если фраза не про это."""
    for pat, what, cmd in DANGER:
        if re.search(pat, low):
            if not state.get("spoken"):
                return f"«{what}» — опасное действие. Скажите его мне голосом, я переспрошу."
            state["pending"] = (what, cmd, time.time(), "danger:" + what, "high")
            return f"Вы точно хотите {what}? Скажите «да» или «нет»."
    m = re.match(r"^(открой|запусти)\s+(сайт\s+)?(.+)", low)
    if m:
        name = m.group(3).strip(" .!")
        target = APPS.get(name, name)
        if m.group(2) or re.match(r"^[\w.-]+\.(com|ru|uz|org|net|io)$", name):
            target = name if name.startswith("http") else "https://" + name
        if target.startswith("http"):
            r = subprocess.run(["open", target], capture_output=True, check=False)
        else:
            r = subprocess.run(["open", "-a", target], capture_output=True, check=False)
        return f"Открываю {name}." if r.returncode == 0 else f"Не нашёл программу «{name}»."
    import mac_control   # 01.12: громкость/звук — с проверкой результата (не «готово», если macOS отказала)
    m = re.search(r"громкость\s+(на\s+)?(\d{1,3})", low)
    if m:
        return mac_control.volume(value=min(100, int(m.group(2))))
    if re.search(r"(выключи звук|без звука)", low):
        return mac_control.mute(True)
    if re.search(r"(включи звук)", low):
        return mac_control.mute(False)
    return None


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
    if time.time() - asked > 60:
        return None
    low = low.strip()
    note = ""
    if guard.ALWAYS_NO.match(low):
        return guard.remember(key, what, risk, yes=False)
    if guard.ALWAYS_YES.match(low):
        note = " " + guard.remember(key, what, risk, yes=True)
    elif not YES.match(low):
        if not NO.match(low) and not NEG.search(low):   # не «да» и не «нет» («конечно нет» — это нет, 04.12 night) (например «каждые 5 минут») — пусть разберут другие команды
            state["pending"] = pending
            return None
        return "Хорошо, отменил."
    try:   # 02.12 jarvis-security: если задан PIN — опасное только «да» + PIN
        import security_ops
        if risk == "high" and not security_ops.pin_ok(low):
            return "Не выполнил: для опасного действия нужен PIN. Скажите команду заново и ответьте «да» и PIN."
    except Exception:  # noqa: BLE001
        pass
    stop = guard.check("confirm:" + key, {})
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
    if low in ("открой", "открою", "откроет", "открыть", "открой его", "чат"):
        return True
    # «окно» — это чат, только если отдельно или «окно чата/Альтрона/для переписки» (не «покажи окно Finder»)
    return bool(re.search(r"(откр\w*|покажи|запусти|включи|дай)\s+(мне\s+)?(свой |твой |наш |мой |мини[- ]?)?"
                          r"(чат|окно(?=\s*$|\s+(чата|альтрона|для переписки|переписки|с тобой)))"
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
        if when:   # «… на 18:00» — заметка + напоминание голосом в это время
            at, rest = when
            what = re.sub(r"\s+", " ", rest).strip(" ,.:") or body
            r = apps.note(what)
            _add_item({"at": at, "text": what})
            return f"{r} И напомню {when_text(at)}: {what}."
        return apps.note(body)
    if re.search(r"(удали|отмени|сотри|убери)\s+напоминани[ея]\s+\S|(не|больше не)\s+напоминай", low):
        return delete_reminder(text)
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
    if re.search(r"^(напомни|напоминай|поставь таймер|таймер|будильник)", lat) or (
            re.search(r"напомина|напомни", lat) and (_every(lat) or parse_when(lat))):
        return add_reminder(text)
    if re.search(r"(какие|мои|список)\s+напоминан", low):
        return list_reminders()
    if re.search(r"(удали|отмени|сотри)\s+(все\s+)?напоминан", low):
        return clear_reminders()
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

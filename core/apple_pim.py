"""Календарь, Контакты, Заметки и Почта Apple — как у Jarvis.

«что у меня завтра», «добавь встречу в пятницу в 15:00 с Акмалем», «какой номер у Акмаля»,
«найди в заметках …», «есть новые письма?», «прочитай последнее письмо»,
«напиши письмо Акмалю: …» (отправка только после «да»).
Всё через osascript, без пакетов. Вход: command(text, state) -> str | None.
Добавление заметки («запиши в заметки …») уже есть в skills.py → apps.note.
"""
from __future__ import annotations

import datetime as dt
import re
import subprocess
import time

WEEKDAYS = ["понедельник", "вторник", "сред", "четверг", "пятниц", "суббот", "воскресен"]
MONTHS = ["январ", "феврал", "март", "апрел", "ма", "июн", "июл", "август", "сентябр", "октябр", "ноябр", "декабр"]
PERM = {"Calendar": "Календарь", "Contacts": "Контакты", "Mail": "Почта", "Notes": "Заметки"}


# 03.12: selftest не трогает настоящие Календарь/Почту/Контакты (раньше висел 61 с на окне разрешений)
DRY = __import__("os").environ.get("ALTRON_SELFTEST") == "1"


class PimError(Exception):
    pass


def osa(script: str, *args: str, timeout: int = 40, _retry: bool = False) -> str:
    if DRY:
        return ""
    try:
        r = subprocess.run(["osascript", "-e", script, *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise PimError("timeout")
    if r.returncode and "-600" in r.stderr and not _retry:   # 02.12: «Программа не работает» — запустить тихо и повторить
        m = re.search(r'application "([^"]+)"', script)
        if m:
            subprocess.run(["open", "-g", "-a", m.group(1)], check=False)
            time.sleep(3)
            return osa(script, *args, timeout=timeout, _retry=True)
    if r.returncode:
        raise PimError(r.stderr.strip())
    return r.stdout.strip()


def _fail(app: str, e: Exception) -> str:
    s = str(e)
    if "-1743" in s or "not allowed" in s.lower() or "не разрешено" in s.lower() or "authoriz" in s.lower():
        return (f"Нет доступа к «{PERM.get(app, app)}». Нажмите «Разрешить» в окне macOS или включите: "
                f"Системные настройки → Конфиденциальность → Автоматизация → Altron → {PERM.get(app, app)}.")
    if s == "timeout":
        return f"«{PERM.get(app, app)}» не ответил вовремя. Если на экране окно с вопросом о доступе — нажмите «Разрешить»."
    return f"Не получилось с «{PERM.get(app, app)}»: {s[:150]}"


# ---------- даты ----------
def parse_day(low: str, now: dt.datetime | None = None) -> dt.date | None:
    now = now or dt.datetime.now()
    d = now.date()
    if re.search(r"\bпослезавтра\b", low):   # nb #45: целым словом — «за завтраком» не «завтра»
        return d + dt.timedelta(days=2)
    if re.search(r"\bзавтра\b", low):
        return d + dt.timedelta(days=1)
    if re.search(r"\bсегодня\b", low):
        return d
    m = re.search(r"\bчерез\s+(\d+|один|одну|два|две|три|пять|пару)?\s*(дн|день|недел)", low)
    if m:
        n = {"один": 1, "одну": 1, "два": 2, "две": 2, "пару": 2, "три": 3, "пять": 5}.get(m.group(1) or "", None)
        n = n or (int(m.group(1)) if (m.group(1) or "").isdigit() else 1)
        return d + dt.timedelta(days=n * (7 if m.group(2) == "недел" else 1))
    m = re.search(r"\b(\d{1,2})(?:-?го)?\s+(" + "|".join(MONTHS) + r")\w*", low)
    if m:
        mon = next(i for i, p in enumerate(MONTHS, 1) if m.group(2).startswith(p))
        try:
            x = dt.date(d.year, mon, int(m.group(1)))
        except ValueError:
            return None
        return x if x >= d else x.replace(year=d.year + 1)
    m = re.search(r"(?<!в )(?<!к )(?<!на )\b(\d{1,2})[./](\d{1,2})\b", low)   # «в 10.05» — время, не дата
    if m:
        try:
            x = dt.date(d.year, int(m.group(2)), int(m.group(1)))
            return x if x >= d else x.replace(year=d.year + 1)
        except ValueError:
            return None
    for i, w in enumerate(WEEKDAYS):
        if re.search(r"\b" + w, low):
            ahead = (i - d.weekday()) % 7
            if ahead == 0 and "следующ" in low:
                ahead = 7
            return d + dt.timedelta(days=ahead)
    return None


def parse_time(low: str) -> tuple[int, int] | None:
    if re.search(r"\bв\s+полдень\b", low):
        return (12, 0)
    if re.search(r"\bв\s+полночь\b", low):
        return (0, 0)
    # 21.12 bug-hunt: «25.12 в 15:00» давало None, «05.01 в 09:30» — 05:01 (дата бралась за время). Сначала «в 15:00», потом «15:00»
    from when import part_hour   # nb #42: общий «час + часть суток» (ночи 6–11 → +12)
    hour_only = re.search(r"\b(?:в|к)\s+\d{1,2}\b(?![.:]\d)", low)   # nb #43: «10.01 в 18» — 10.01 дата, время «в 18»
    m = (re.search(r"\b(?:в|к|на)\s+(\d{1,2})\s*(?:час\w*|ч)\s+(\d{1,2})\s*мин\w*", low)   # nb #48: «в 9 часов 15 минут»
         or re.search(r"\b(?:в|к|на)\s+(\d{1,2})[:.](\d{2})\b", low) or re.search(r"(?<![\d.])(\d{1,2}):(\d{2})\b", low)
         or (None if hour_only else re.search(r"\b(?:в|к|на)?\s*(\d{1,2})[:.](\d{2})\b(?![.]\d)", low)))
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        pt = re.match(r"\s*(утра|дня|вечера|ночи)\b", low[m.end():])   # nb #44: «в 9:30 вечера» → 21:30
        if pt:
            h = part_hour(h, pt.group(1))
    else:
        m = re.search(r"\b(?:в|к)\s+(\d{1,2})(?:\s*час\w*)?(?:\s+(утра|дня|вечера|ночи))?\b", low)
        if not m:
            return None
        h, mi = int(m.group(1)), 0
        if m.group(2):   # «в 12 ночи» → 0, «в 11 ночи» → 23, «в 7 вечера» → 19
            h = part_hour(h, m.group(2))
        elif 1 <= h <= 7:   # «в 3» — скорее 15:00
            h += 12
    return (h, mi) if h < 24 and mi < 60 else None


def _as_date(x: dt.datetime) -> str:
    """AppleScript-выражение даты без зависимости от языка системы."""
    return (f'(my mk({x.year}, {x.month}, {x.day}, {x.hour * 3600 + x.minute * 60}))')


MK = """
on mk(y, mo, d, s)
  set t to current date
  set day of t to 1
  set year of t to y
  set month of t to mo
  set day of t to d
  set time of t to s
  return t
end mk
"""


# ---------- календарь ----------
def events(day: dt.date) -> list[tuple]:
    a = dt.datetime.combine(day, dt.time())
    b = a + dt.timedelta(days=1)
    script = MK + f"""
set a to {_as_date(a)}
set b to {_as_date(b)}
set out to ""
tell application "Calendar"
  repeat with c in calendars
    set cn to name of c
    try
      set evs to (every event of c whose start date < b and end date > a)
      repeat with e in evs
        set s to start date of e
        set out to out & ((time of s) as string) & tab & (summary of e) & tab & cn & tab & (allday event of e) & tab & ((s - a) as string) & linefeed
      end repeat
    end try
  end repeat
end tell
return out
"""
    rows = []
    for line in osa(script, timeout=60).splitlines():
        p = line.split("\t")
        if len(p) < 5:
            continue
        sec = int(float(p[4]))
        rows.append((sec, p[1].strip(), p[2], p[3] == "true"))
    rows.sort()
    return rows


def day_word(day: dt.date) -> str:
    t = dt.date.today()
    if day == t:
        return "сегодня"
    if day == t + dt.timedelta(days=1):
        return "завтра"
    if day == t + dt.timedelta(days=2):
        return "послезавтра"
    names = ["в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу", "в воскресенье"]
    mon = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
    return f"{names[day.weekday()]}, {day.day} {mon[day.month - 1]}"


def agenda(day: dt.date) -> str:
    try:
        rows = events(day)
    except PimError as e:
        return _fail("Calendar", e)
    rows = [r for r in rows if r[2] not in ("Предложения Siri",)]
    if not rows:
        return f"{day_word(day).capitalize()} в календаре ничего нет."
    parts = []
    for sec, title, cal, allday in rows[:10]:
        if allday or sec < 0:
            parts.append(f"весь день — {title}")
        else:
            parts.append(f"{sec // 3600:02d}:{sec % 3600 // 60:02d} — {title}")
    n = len(rows)
    return f"{day_word(day).capitalize()} {n} {_plural(n, 'событие', 'события', 'событий')}: " + "; ".join(parts) + "."


def _plural(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def _title(text: str) -> str:
    low = text.lower()
    m = re.search(r"(встреч\w*|созвон\w*|звонок|событие|мероприятие|приём|прием|ужин|обед)", low)
    kind = {"созвон": "Созвон", "звонок": "Звонок"}.get(m.group(1)[:7], "Встреча") if m else "Встреча"
    if m and m.group(1).startswith(("ужин", "обед", "мероп", "приём", "прием")):
        kind = m.group(1).capitalize()
    rest = text
    rest = re.sub(r"^.*?(встреч\w*|созвон\w*|звонок|событие|мероприятие|ужин|обед|в календарь)\s*", "", rest, count=1, flags=re.I)
    rest = re.sub(r"\bна\s+(пол|\d+)\s*(час\w*|минут\w*)", " ", rest, flags=re.I)
    rest = re.sub(r"\b(сегодня|завтра|послезавтра|в\s+полдень|в\s+полночь)\b", " ", rest, flags=re.I)
    rest = re.sub(r"\bчерез\s+(\d+|один|одну|два|две|три|пять|пару)?\s*(дн\w*|день|недел\w*)", " ", rest, flags=re.I)
    rest = re.sub(r"\b(в|во|на|к)?\s*(следующ\w+\s+)?(" + "|".join(WEEKDAYS) + r")\w*", " ", rest, flags=re.I)
    rest = re.sub(r"\b\d{1,2}(-?го)?\s+(" + "|".join(MONTHS) + r")\w*", " ", rest, flags=re.I)
    rest = re.sub(r"\b(в|к|на)?\s*\d{1,2}([:.]\d{2})?(\s*час\w*)?(\s+(утра|дня|вечера|ночи))?\b", " ", rest, flags=re.I)
    rest = re.sub(r"\bна\s+(пол|\d+)\s*(час\w*|минут\w*)", " ", rest, flags=re.I)
    rest = re.sub(r"\s+", " ", rest).strip(" ,.:—-")
    rest = re.sub(r"^(в календарь|в календаре)\s*", "", rest, flags=re.I)
    if not rest:
        return kind
    if re.match(r"^(с|со|про|по|о|об)\b", rest, flags=re.I):
        return f"{kind} {rest}"
    return rest[0].upper() + rest[1:]


def _start(day: dt.date, tm: tuple[int, int], low: str, now: dt.datetime | None = None) -> dt.datetime:
    """Начало события; прошедшее время сдвигаем: без дня — на завтра, «в понедельник» в понедельник после часа — на неделю (nb #46)."""
    now = now or dt.datetime.now()
    start = dt.datetime.combine(day, dt.time(*tm))
    if start < now - dt.timedelta(minutes=5):
        if not parse_day(low, now):
            start += dt.timedelta(days=1)
        elif (day == now.date() and any(re.search(r"\b" + w, low) for w in WEEKDAYS)
              and parse_day(re.sub(r"\b(?:" + "|".join(WEEKDAYS) + r")\w*", " ", low), now) is None):
            start += dt.timedelta(days=7)
    return start


def add_event(text: str) -> str:
    low = text.lower()
    day = parse_day(low)
    tm = parse_time(low)
    if not day and not tm:
        return "Когда? Скажите, например: «добавь встречу в пятницу в 15:00 с Акмалем»."
    day = day or dt.date.today()
    if not tm:
        return f"Во сколько {day_word(day)}? Скажите время, например «в 15:00»."
    start = _start(day, tm, low)
    mins = 60
    m = re.search(r"на\s+(\d+|пол)\s*(час|минут)", low)
    if m:
        n = 0.5 if m.group(1) == "пол" else int(m.group(1))
        mins = int(n * 60) if m.group(2) == "час" else int(n)
    title = _title(text)
    end = start + dt.timedelta(minutes=mins)
    try:
        if any(r[1].lower() == title.lower() and r[0] == tm[0] * 3600 + tm[1] * 60 for r in events(start.date())):
            return f"Это уже есть в календаре: {title}, {day_word(start.date())} в {start:%H:%M}."
    except PimError:
        pass
    script = MK + f"""
on run argv
  tell application "Calendar"
    set cal to missing value
    repeat with nm in {{"Рабочий", "Домашний", "Календарь", "Calendar"}}
      try
        set c to calendar (nm as string)
        if writable of c then
          set cal to c
          exit repeat
        end if
      end try
    end repeat
    if cal is missing value then
      repeat with c in calendars
        if writable of c then
          set cal to c
          exit repeat
        end if
      end repeat
    end if
    make new event at end of events of cal with properties {{summary:(item 1 of argv), start date:{_as_date(start)}, end date:{_as_date(end)}}}
    return name of cal
  end tell
end run
"""
    try:
        cal = osa(script, title)
    except PimError as e:
        return _fail("Calendar", e)
    return f"Добавил в календарь «{cal}»: {title}, {day_word(start.date())} в {start:%H:%M}."


# ---------- контакты ----------
_UZ_KIN = {"ona": "мам", "onam": "мам", "ota": "пап", "otam": "пап", "dada": "пап", "dadam": "пап", "aka": "брат", "akam": "брат",
           "uka": "брат", "ukam": "брат", "opa": "сестр", "opam": "сестр", "singlim": "сестр", "xotin": "жен", "xotinim": "жен"}


def _stem(name: str) -> str:
    """Основа имени для поиска в Контактах: «маме/маму/мамой» → «мам», «Алишеру» → «алишер», «onamga» → «мам».
    21.12: раньше обрезалось только при длине > 4 — «маме», «папе», «жене» не находились."""
    n = name.strip(" ?.,!«»\"").lower()
    n = re.sub(r"(?<=[a-z'])(ga|ni|ning|dan|da)$", "", n) if re.fullmatch(r"[a-z'ʻ]+", n) else n
    if n in _UZ_KIN:
        return _UZ_KIN[n]
    for suf in ("ою", "ей", "ом", "ем", "ой", "ую", "ия", "ии", "ью", "ям", "а", "я", "у", "ю", "е", "ы", "и"):
        if n.endswith(suf) and len(n) - len(suf) >= 3:
            return n[: -len(suf)]
    return n


def find_people(name: str) -> list[dict]:
    q = _stem(name)
    script = """
on run argv
  set q to item 1 of argv
  set out to ""
  tell application "Contacts"
    set ps to (every person whose name contains q)
    repeat with p in ps
      set ph to ""
      repeat with x in phones of p
        set ph to ph & (value of x) & ","
      end repeat
      set em to ""
      repeat with x in emails of p
        set em to em & (value of x) & ","
      end repeat
      set out to out & (name of p) & tab & ph & tab & em & linefeed
    end repeat
  end tell
  return out
end run
"""
    out = []
    for line in osa(script, q).splitlines():
        p = line.split("\t") + ["", ""]   # 21.12: osa() обрезает хвост — у контакта без почты терялось 3-е поле,
        if p[0].strip():                   # и такой человек (например, «Мама» только с номером) не находился вовсе
            out.append({"name": p[0], "phones": [x for x in p[1].split(",") if x],
                        "emails": [x for x in p[2].split(",") if x]})
    return out


def contact(name: str, what: str) -> str:
    try:
        ps = find_people(name)
    except PimError as e:
        return _fail("Contacts", e)
    if not ps:
        try:   # 21.12 r3-memory: номер, сказанный голосом («у Ахмеда новый номер 90…»), — из памяти
            import brain
            st = name.lower()[:max(3, len(name) - 2)]
            ok = lambda f: (re.search(r"\d{2}\D?\d{2}", f["text"]) and re.search(r"номер|телефон", f["text"], re.I)  # noqa: E731
                            and st in f["text"].lower())
            cur = [f["text"] for f in brain.facts() if ok(f)]
            old = [f["text"] for f in brain.facts(all=True) if ok(f) and (f.get("expired") or f.get("valid_to"))]
            if cur and what != "email":
                return f"В Контактах нет, но ты говорил: {cur[-1]}." + (f" Прежний: {old[-1]}." if old else "")
        except Exception:  # noqa: BLE001
            pass
        return f"В Контактах нет «{name}». (Если контакты в Google — включите их: Настройки → Интернет-аккаунты → Google → Контакты.)"
    lines = []
    for p in ps[:3]:
        items = p["emails"] if what == "email" else p["phones"]
        lines.append(f"{p['name']}: {', '.join(items) if items else ('почты нет' if what == 'email' else 'номера нет')}")
    return "; ".join(lines) + "."


# ---------- заметки ----------
SECRET = re.compile(r"\b(sk-[\w-]{8,}|gsk_\w{8,}|AIza[\w-]{10,}|ghp_\w{8,}|[A-Za-z0-9_\-#]*(?=[A-Za-z0-9_\-#]*\d)(?=[A-Za-z0-9_\-#]*[A-Za-z])[A-Za-z0-9_\-#]{20,})")


def hide(s: str) -> str:
    """Ключи и пароли из заметок не читаем вслух."""
    s = SECRET.sub("[скрыто]", s)
    s = re.sub(r"(?<!\S)(?=\S*[A-Za-z])(?=\S*\d)[\w#$%@!&*.\-]{8,}(?!\S)", "[скрыто]", s)
    return re.sub(r"(?i)(парол\w*|password|pass|ключ|key)\s*[:=]\s*\S+", r"\1: [скрыто]", s)


def notes_search(q: str) -> str:
    script = """
on run argv
  set q to item 1 of argv
  set out to ""
  tell application "Notes"
    set ns to (every note whose name contains q or plaintext contains q)
    set k to 0
    repeat with n in ns
      set k to k + 1
      if k > 3 then exit repeat
      set out to out & (name of n) & tab & (plaintext of n) & linefeed & "<<END>>" & linefeed
    end repeat
  end tell
  return out
end run
"""
    try:
        raw = osa(script, q)
    except PimError as e:
        return _fail("Notes", e)
    found = [x.strip() for x in raw.split("<<END>>") if x.strip()]
    if not found:
        return f"В заметках про «{q}» ничего нет."
    res = []
    for f in found:
        name, _, body = f.partition("\t")
        body = re.sub(r"\s+", " ", body).strip()
        nm = re.sub(r"\s+", " ", name).strip()
        if re.sub(r"\W", "", body.lower()) == re.sub(r"\W", "", nm.lower()):
            body = ""
        elif body.lower().startswith(nm.lower()[:40]):
            body = body[len(nm):].strip(" .,:—-")
        res.append(f"«{hide(name)}»" + (f": {hide(body)[:300]}" if body else ""))
    return f"Нашёл {len(found)}: " + " | ".join(res)


def note_exists(text: str) -> bool:
    """Есть ли уже заметка с тем же текстом (без учёта регистра и знаков)."""
    key = re.sub(r"\W", "", text.lower())
    if not key:
        return False
    script = """
on run argv
  tell application "Notes" to return count of (every note whose name is (item 1 of argv))
end run
"""
    try:
        return int(osa(script, text.strip().split("\n")[0][:60], timeout=15) or 0) > 0 and \
            _same(re.sub(r"\W", "", notes_body(text.strip().split("\n")[0][:60]).lower()), key)
    except (PimError, ValueError):
        return False


def _same(body: str, key: str) -> bool:
    """В заметке apps.note текст = заголовок + текст; считаем совпадением body == key или key+key."""
    return body == key or body == key + key or (body.endswith(key) and len(body) <= 2 * len(key) + 2)


def notes_body(name: str) -> str:
    script = """
on run argv
  tell application "Notes" to return plaintext of (first note whose name is (item 1 of argv))
end run
"""
    return osa(script, name, timeout=15)


def notes_last(n: int = 3) -> str:
    script = f"""
set out to ""
tell application "Notes"
  set ns to notes of default account
  set k to 0
  repeat with x in ns
    set k to k + 1
    if k > {n} then exit repeat
    set out to out & (name of x) & linefeed
  end repeat
end tell
return out
"""
    try:
        names = [x for x in osa(script).splitlines() if x.strip()]
    except PimError as e:
        return _fail("Notes", e)
    names = [hide(x)[:80] for x in names]
    return ("Последние заметки: " + "; ".join(names) + ".") if names else "Заметок нет."


# ---------- почта ----------
def mail_new() -> str:
    script = """
tell application "Mail"
  set u to unread count of inbox
  set out to (u as string) & linefeed
  if u > 0 then
    set ms to (messages of inbox whose read status is false)
    set k to 0
    repeat with m in ms
      set k to k + 1
      if k > 3 then exit repeat
      set out to out & (extract name from sender of m) & tab & (subject of m) & linefeed
    end repeat
  end if
  return out
end tell
"""
    try:
        lines = osa(script, timeout=60).splitlines()
    except PimError as e:
        return _fail("Mail", e)
    u = int(lines[0]) if lines and lines[0].isdigit() else 0
    if not u:
        return "Новых писем нет."
    items = [f"от {a} — «{b}»" for a, _, b in (x.partition("\t") for x in lines[1:])]
    return f"Новых писем: {u}. " + "; ".join(items) + "."


def mail_last() -> str:
    script = """
tell application "Mail"
  set n to count of messages of inbox
  if n = 0 then return ""
  set best to message 1 of inbox
  set k to 5
  if n < k then set k to n
  repeat with i from 1 to k
    set x to message i of inbox
    if date received of x > date received of best then set best to x
  end repeat
  set read status of best to true
  return (extract name from sender of best) & tab & (subject of best) & tab & (content of best)
end tell
"""
    try:
        raw = osa(script, timeout=60)
    except PimError as e:
        return _fail("Mail", e)
    if not raw:
        return "Во входящих Почты пусто. (Если почта в Gmail — проверьте, что аккаунт Google включён в Почте.)"
    who, subj, body = (raw.split("\t", 2) + ["", ""])[:3]
    body = re.sub(r"\s+", " ", body).strip()
    return f"Последнее письмо от {who}, тема «{subj}». {body[:700]}" + ("…" if len(body) > 700 else "")


def mail_send(to: str, subject: str, body: str) -> str:
    script = """
on run argv
  tell application "Mail"
    set m to make new outgoing message with properties {subject:(item 2 of argv), content:(item 3 of argv), visible:false}
    tell m to make new to recipient at end of to recipients with properties {address:(item 1 of argv)}
    send m
  end tell
end run
"""
    try:
        osa(script, to, subject, body)
    except PimError as e:
        return _fail("Mail", e)
    return f"Отправил письмо на {to}."


def plan_mail(text: str, state: dict) -> str:
    m = re.search(r"(?:напиши|отправь|пошли)\s+(?:письмо|имейл|email|е-?мейл)\s+(?:для\s+)?(.+?)\s*[:,—-]\s*(.+)$", text, re.I | re.S)
    if not m:
        return "Скажите так: «напиши письмо Акмалю: текст письма»."
    who, body = m.group(1).strip(), m.group(2).strip()
    if "@" in who:
        addr, name = who, who
    else:
        try:
            ps = find_people(re.sub(r"^(на|для)\s+", "", who))
        except PimError as e:
            return _fail("Contacts", e)
        ps = [p for p in ps if p["emails"]]
        if not ps:
            return f"Не нашёл почту «{who}» в Контактах. Скажите адрес целиком."
        addr, name = ps[0]["emails"][0], ps[0]["name"]
    subject = body.split(".")[0][:60]
    state["pending"] = (f"отправить письмо {name} ({addr})", lambda: mail_send(addr, subject, body),
                        time.time(), "mail:" + addr, "high")
    return f"Письмо для {name} ({addr}), тема «{subject}»: «{body[:200]}». Отправить? Скажите «да» или «нет»."


# ---------- разбор фраз ----------
# 21.12 nb #69: «расписание поездов», «составь план на неделю по английскому», «что у меня на завтрак»,
# «что у меня 2 ошибки», «какие планы у тебя» — не календарь (границы слов, число — только с месяцем, «расписание/план» — вся фраза)
_CAL_DAY = (r"(сегодня|завтра|послезавтра|в (понедельник|пятницу|субботу|среду|четверг|воскресенье)|во вторник|"
            r"\d{1,2} (январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)\w*|на (сегодня|завтра|послезавтра|неделе|неделю))")
CAL_ASK = re.compile(r"(что у меня " + _CAL_DAY + r"\b|что у меня$|что (запланировано|намечено)|"
                     r"\b(какие|мои) (у меня )?(дела|планы|встречи|события)\b(?!.*\bу (тебя|вас)\b)|"
                     r"что (в|по) календар|^(какое |какой |мо[её] |мой )?(у меня )?(расписание|план)( у меня)?( " + _CAL_DAY + r")?$|"
                     r"есть ли (у меня )?встреч)")
CAL_ADD = re.compile(r"^(добавь|запиши|создай|поставь|запланируй|назначь)\b.*(встреч|созвон|звонок|событи|в календар|ужин|обед|мероприят)")
PHONE = re.compile(r"(какой|дай|скажи|найди)?\s*(номер|телефон)\w*\s+(?:телефона\s+)?(?:(?:у|для|от)\s+)?([а-яёa-z][\w-]+(?:\s+[а-яёa-z][\w-]+)?)\s*$")
EMAIL = re.compile(r"(какая|какой|дай|скажи|найди)?\s*(почта|email|имейл|e-?mail|адрес почты)\s+(?:у|для)?\s*([а-яёa-z][\w-]+(?:\s+[а-яёa-z][\w-]+)?)\s*$")


def match(text: str) -> bool:
    """Похоже на команду календаря/контактов/заметок/почты? (для router.talky — не отдавать в разговор)."""
    low = re.sub(r"^альтрон[,.!\s]*", "", text.lower().strip(" .!?"))
    import mac_extra   # 02.12: выделенный текст, камера, меню, Напоминания Apple, Obsidian, карты, iPhone, умный дом
    if mac_extra.is_command(text):
        return True
    return bool(CAL_ADD.search(low) or (CAL_ASK.search(low) and not re.search(r"ютуб|youtube|канал|шортс|выкладк|напоминан", low))
                or PHONE.search(low) or EMAIL.search(low) or re.search(r"заметк\w*|письм|почт", low)
                and re.search(r"^(найди|поищи|что|какие|мои|последние|покажи|прочитай|прочти|есть|пришл|проверь|напиши|отправь|пошли)", low))


def command(text: str, state: dict) -> str | None:
    low = text.lower().strip(" .!?")
    low = re.sub(r"^альтрон[,.!\s]*", "", low)
    if CAL_ADD.search(low):
        return add_event(re.sub(r"^альтрон[,.!\s]*", "", text.strip(" .!?"), flags=re.I))
    if CAL_ASK.search(low) and not re.search(r"ютуб|youtube|канал|шортс|выкладк|напоминан", low):
        if re.search(r"\bнедел", low) and not parse_day(low):   # 21.12: «дела на неделе» — была только «сегодня»
            start = dt.date.today() + dt.timedelta(days=7 if re.search(r"следующ|будущ", low) else 0)
            parts = [agenda(start + dt.timedelta(days=i)) for i in range(7)]
            busy = [p for p in parts if "ничего нет" not in p]
            plans = []
            try:   # 21.12 r3: дела недели часто только в памяти («должен до 27 декабря починить кондиционер»)
                import brain
                end = start + dt.timedelta(days=8)
                _far = re.compile(r"январ|феврал|март|апрел|\bма[йея]\b|июн|июл|август|сентябр|октябр|ноябр|декабр|\d{1,2}\.\d{2}|"
                                  r"через\s+\d*\s*(?:месяц|год|недел)|в\s+следующем|летом|весной|осенью|зимой", re.I)

                def _week(f):   # 21.12 r3: «поездка в Стамбул в марте» — не дело этой недели
                    u = str(f.get("until") or "")[:10]
                    if u:
                        try:
                            return start <= dt.date.fromisoformat(u) <= end
                        except ValueError:
                            return False
                    m = re.search(r"\b(\d{1,2})\s+(январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)", f["text"], re.I)
                    if m:   # «до 27 декабря» — по самой дате
                        mons = ["январ", "феврал", "март", "апрел", "ма", "июн", "июл", "август", "сентябр", "октябр", "ноябр", "декабр"]
                        mo = next(i for i, x in enumerate(mons) if m.group(2).lower().startswith(x)) + 1
                        try:
                            d = dt.date(start.year, mo, int(m.group(1)))
                            if d < start - dt.timedelta(days=180):
                                d = d.replace(year=d.year + 1)
                            return d <= end   # «до 27 декабря» — срок на этой неделе или уже горит
                        except ValueError:
                            return False
                    return not _far.search(f["text"])
                plans = [f["text"].replace("Хозяин ", "", 1).rstrip(".") for f in brain.facts()
                         if brain._PLAN_MARK.search(f["text"]) and not brain._DONE_V.search(f["text"]) and _week(f)][-5:]
            except Exception:  # noqa: BLE001
                pass
            cal = " ".join(busy) if busy else "На неделе в календаре ничего нет."
            return cal + (" Из того, что вы говорили: " + "; ".join(plans) + "." if plans else "")
        day = parse_day(low) or dt.date.today()
        return agenda(day)
    m = PHONE.search(low)
    if m and not re.search(r"телефон\w*\s+(заряд|батаре)", low):
        return contact(m.group(3), "phone")
    m = EMAIL.search(low)
    if m and m.group(3) not in ("новая", "новые", "есть"):
        return contact(m.group(3), "email")
    # 21.12 r3-bugs: «что в моих заметках» не ловилось → мозг 111 с и ложь «заметок нет»
    m = re.search(r"(?:найди|поищи|что)\s+(?:в|у меня в)\s+(?:моих\s+|мо[её]й\s+)?заметк\w*\s+(?:про|о|об|по)?\s*(.+)", low)
    if m and m.group(1).strip() and not re.fullmatch(r"(есть|сейчас|лежит|записано|у меня)", m.group(1).strip()):
        return notes_search(m.group(1).strip())
    if re.fullmatch(r"(какие|мои|последние|покажи|прочитай)( мои| последние| у меня)? заметки( у меня)?"
                    r"|(что|чего)( у меня)? (в|у меня в) (моих |мо[её]й )?заметк\w*( (есть|сейчас|лежит|записано))?"
                    r"|(покажи|прочитай|какие) (мои |последние )?заметк\w*|открой (мои |последние )заметк\w*", low):
        return notes_last()
    if re.search(r"(есть|пришл\w*|какие)\s+(ли\s+)?(новые\s+)?(письм|почт)|нов\w+ письм|непрочитанн\w* письм|проверь почту", low):
        return mail_new()
    if re.search(r"(прочитай|прочти|что в|открой)\s+(последнее|новое|свежее)\s+письмо", low):
        return mail_last()
    if re.match(r"(напиши|отправь|пошли)\s+(письмо|имейл|email|е-?мейл)\b", low):
        return plan_mail(re.sub(r"^альтрон[,.!\s]*", "", text.strip(), flags=re.I), state)
    return None


if __name__ == "__main__":
    import sys
    print(command(" ".join(sys.argv[1:]), {}))

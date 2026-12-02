"""Разбор срока напоминания из фразы хозяина.

Понимает: «через 10 минут», «через полтора часа», «через 20 дней», «через 2 недели», «через месяц»,
«завтра в 9», «послезавтра утром», «в пятницу в 18:00», «15 декабря в 10:00», «1 января в 9»,
«15.12», «25.12.2027», «20 числа», «в 7 вечера», «вечером»; транслит («cherez 20 dney», «v pyatnicu»)
и узбекский («20 kundan keyin», «ertaga soat 9 da», «15-dekabr», «juma kuni»).
parse(low) → (unix-время, остаток фразы без срока) или None.
Без указанного часа дальняя дата ставится на DEFAULT_HOUR:00.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re

DEFAULT_HOUR = 10

NUM = {"ноль": 0, "одну": 1, "одна": 1, "один": 1, "одного": 1, "две": 2, "два": 2, "двух": 2, "пару": 2, "пара": 2,
       "три": 3, "трёх": 3, "трех": 3, "четыре": 4, "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9,
       "десять": 10, "одиннадцать": 11, "двенадцать": 12, "тринадцать": 13, "четырнадцать": 14,
       "пятнадцать": 15, "шестнадцать": 16, "семнадцать": 17, "восемнадцать": 18, "девятнадцать": 19,
       "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50, "шестьдесят": 60, "сто": 100,
       "несколько": 3, "полтора": 1.5, "полторы": 1.5}
ORD = {"перв": 1, "втор": 2, "трет": 3, "четв[её]рт": 4, "пят": 5, "шест": 6, "седьм": 7, "восьм": 8, "девят": 9,
       "десят": 10, "одиннадцат": 11, "двенадцат": 12, "тринадцат": 13, "четырнадцат": 14, "пятнадцат": 15,
       "шестнадцат": 16, "семнадцат": 17, "восемнадцат": 18, "девятнадцат": 19, "двадцат": 20, "тридцат": 30}
MONTHS = [("январ", 1), ("феврал", 2), ("март", 3), ("апрел", 4), ("ма[йя]", 5), ("июн", 6), ("июл", 7),
          ("август", 8), ("сентябр", 9), ("октябр", 10), ("ноябр", 11), ("декабр", 12)]
MONTH_RX = r"(январ[ья]|феврал[ья]|марта?|апрел[ья]|ма[йя]|июн[ья]|июл[ья]|августа?|сентябр[ья]|октябр[ья]|ноябр[ья]|декабр[ья])"
MONTH_GEN = ["", "января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
             "октября", "ноября", "декабря"]
WEEK = [("понедельник", 0), ("вторник", 1), ("сред[ау]", 2), ("четверг", 3), ("пятниц[уа]", 4),
        ("суббот[уа]", 5), ("воскресень[ея]", 6)]
WEEK_RX = r"(понедельник|вторник|сред[ау]|четверг|пятниц[уа]|суббот[уа]|воскресень[ея])"
WEEK_ACC = ["в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу", "в воскресенье"]
UNITS = [(r"сек", "s", 1), (r"мин", "s", 60), (r"час", "s", 3600), (r"сут", "d", 1), (r"де?н", "d", 1),
         (r"дн", "d", 1), (r"недел", "d", 7), (r"месяц", "m", 1), (r"год|лет", "m", 12)]
UNIT_RX = r"(сек\w*|мин\w*|час\w*|сут\w*|день|дн\w*|недел\w*|месяц\w*|год\w*|лет)"
PART = {"утра": 9, "утром": 9, "дня": 14, "днём": 14, "днем": 14, "вечера": 19, "вечером": 19, "ночи": 23, "ночью": 23}

# ---------- латиница → кириллица (только слова сроков) ----------
LAT = [  # (регэксп по словам латиницей, замена)
    (r"napomn\w*|eslat\w*|eslatib\s+qo'?y\w*|eslatgin", "напомни"),
    (r"cherez|cheres|chrez", "через"), (r"spustya", "спустя"),
    (r"polchasa|pol chasa", "полчаса"), (r"poltora", "полтора"),
    (r"sekund\w*|sek", "секунд"), (r"minut\w*|min", "минут"), (r"chas(a|ov)?", "часа"),
    (r"dn(ya|ey|ej|i)|den'?|dnya", "дней"), (r"sutok|sutki", "суток"), (r"nedel\w*", "недели"),
    (r"mesyac\w*|mesyats\w*|mesiac\w*|mesyas\w*", "месяца"), (r"god(a|u)?|let", "года"),
    (r"segodnya|segodna|bugun", "сегодня"), (r"poslezavtra|indinga|indin", "послезавтра"), (r"zavtra|ertaga", "завтра"),
    (r"utra|utrom|ertalab", "утром"), (r"vechera|vecherom|kechqurun|kechki", "вечером"), (r"nochi|nochyu|kechasi", "ночью"),
    (r"dnem|dnyom|kunduzi", "днём"), (r"chisla", "числа"), (r"paru", "пару"),
    (r"ponedelnik\w*|dushanba", "понедельник"), (r"vtornik\w*|seshanba", "вторник"), (r"sred[uay]|chorshanba", "среду"),
    (r"chetverg\w*|payshanba", "четверг"), (r"pyatnic\w*|pyatnits\w*|juma", "пятницу"),
    (r"subbot\w*|shanba", "субботу"), (r"voskresen\w*|yakshanba", "воскресенье"),
    (r"sleduyush\w*|sleduyushch\w*|kelasi", "следующий"),
    (r"yanvar\w*", "января"), (r"fevral\w*", "февраля"), (r"mart\w*", "марта"), (r"aprel\w*", "апреля"),
    (r"maya|may", "мая"), (r"iyun\w*|iyunya", "июня"), (r"iyul\w*", "июля"), (r"avgust\w*", "августа"),
    (r"sent[ya]?abr\w*|sentyabr\w*", "сентября"), (r"okt[ya]?abr\w*", "октября"), (r"noyabr\w*", "ноября"),
    (r"dekabr\w*", "декабря"),
]
UZ_NUM = {"bir": 1, "ikki": 2, "uch": 3, "to'rt": 4, "tort": 4, "besh": 5, "olti": 6, "yetti": 7, "sakkiz": 8,
          "to'qqiz": 9, "toqqiz": 9, "o'n": 10, "on": 10, "yigirma": 20, "o'ttiz": 30, "ottiz": 30, "qirq": 40,
          "ellik": 50, "yarim": 0.5}
UZ_UNIT = {"soniya": "секунд", "daqiqa": "минут", "minut": "минут", "soat": "часа", "kun": "дней",
           "hafta": "недели", "oy": "месяца", "yil": "года"}


def latin(low: str) -> str:
    """Слова сроков латиницей (русский транслит, узбекский) → по-русски; остальное не трогаем."""
    if not re.search(r"[a-z]", low):
        return low
    s = low.replace("’", "'").replace("ʻ", "'")
    # узбекский: «20 kundan keyin», «yarim soatdan keyin», «bir haftadan so'ng»
    uzn = "|".join(map(re.escape, sorted(UZ_NUM, key=len, reverse=True)))

    def uz_rel(m: re.Match) -> str:
        n = m.group(1)
        unit = UZ_UNIT[m.group(2)]
        if n == "yarim" and unit == "часа":
            return "через полчаса"
        num = n if not n or n[0].isdigit() else str(UZ_NUM.get(n, 1)).rstrip("0").rstrip(".")
        return f"через {num} {unit}" if n else f"через {unit}"
    s = re.sub(rf"\b(\d+|{uzn})?\s*-?\s*(soniya|daqiqa|minut|soat|kun|hafta|oy|yil)\w*?(?:dan|tan)\s+(?:keyin|so'ng|song)\b",
               uz_rel, s)
    s = re.sub(r"\bsoat\s+(\d{1,2}(?:[:.]\d{2})?)\s*(?:-?da|-?ga|larda)?\b", r"в \1", s)   # «soat 9 da» → «в 9»
    s = re.sub(r"\b(\d{1,2})\s*-\s*(?=[a-z])", r"\1 ", s)                                  # «15-dekabr»
    s = re.sub(r"\b(\w+?)(da|ga|dan)\b", lambda m: m.group(0) if not re.match(
        r"(yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sent|okt|noyabr|dekabr)", m.group(1)) else m.group(1), s)
    s = re.sub(r"\bkuni\b", "", s)
    for rx, ru in LAT:
        s = re.sub(rf"\b(?:{rx})\b", ru, s)
    # предлоги — только перед числом или словом срока, чтобы не портить «что напомнить»
    s = re.sub(r"\b(v|vo|k|na|do)\s+(?=\d|понедельник|вторник|среду|четверг|пятницу|субботу|воскресенье|следующий|полчаса)",
               lambda m: {"v": "в ", "vo": "во ", "k": "к ", "na": "на ", "do": "до "}[m.group(1)], s)
    return s


# ---------- числа ----------
def amount(words: str) -> float | None:
    words = words.strip()
    if not words:
        return 1
    if re.fullmatch(r"\d+(?:[.,]\d+)?", words):
        return float(words.replace(",", "."))
    total = 0.0
    for w in words.split():
        if w in ("с", "и"):
            continue
        v = NUM.get(w)
        if v is None:
            return None
        total += v
    return total or None


def ordinal(word: str) -> int | None:
    word = word.strip()
    if word.isdigit():
        return int(word)
    total = 0
    for part in word.split():
        if part in NUM and NUM[part] in (20, 30):
            total += int(NUM[part])
            continue
        for stem, v in ORD.items():
            if re.match(rf"{stem}(ое|ого|ый|ье|ьего|ему)$", part):
                total += v
                break
        else:
            return None
    return total or None


ORD_RX = (r"(?:(?:двадцать|тридцать)\s+)?(?:перв|втор|трет|четв[её]рт|пят|шест|седьм|восьм|девят|десят|одиннадцат|"
          r"двенадцат|тринадцат|четырнадцат|пятнадцат|шестнадцат|семнадцат|восемнадцат|девятнадцат|двадцат|тридцат)"
          r"(?:ое|ого|ый|ье|ьего)")


def _add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    return dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def _cut(s: str, m: re.Match) -> str:
    return s[:m.start()] + " " + s[m.end():]


# ---------- время суток ----------
HOUR_WORDS = "|".join(sorted((k for k, v in NUM.items() if isinstance(v, int) and 0 < v <= 23 and k not in ("пару", "пара", "несколько")),
                             key=len, reverse=True))


def _clock(s: str) -> tuple[int, int, bool, str] | None:
    """Найти час: → (час, минута, сказано ли утро/вечер, фраза без него)."""
    m = re.search(r"\b(?:в|во|к|на)?\s*(полдень|полночь)\b", s)
    if m:
        return (12 if m.group(1) == "полдень" else 0), 0, True, _cut(s, m)
    m = (re.search(r"\b(?:в|к|на|до)\s+(\d{1,2})[:.](\d{2})\b", s)
         or re.search(r"(?<![\d.:])(\d{1,2}):(\d{2})\b", s)
         or re.search(r"\b(?:в|к)\s+(\d{1,2})\s+(\d{2})\b(?!\s*(?:мин|сек|числ|" + MONTH_RX + "))", s)
         or re.search(rf"\b(?:в|к|на)\s+(\d{{1,2}}|{HOUR_WORDS})(?:\s*час\w*)?(?=\s+(?:утра|дня|вечера|ночи)|\s*час)", s)
         or re.search(rf"\b(?:в|к)\s+(\d{{1,2}}|{HOUR_WORDS})\b(?!\s*(?:мин|сек|раз|%|процент|год|день|дн|числ|недел|месяц|"
                      + MONTH_RX + r"|[.:]\d))", s))
    if not m:
        m2 = re.search(r"\b(утром|вечером|днём|днем|ночью)\b", s)
        if m2:
            return PART[m2.group(1)], 0, True, _cut(s, m2)
        return None
    h = int(m.group(1)) if m.group(1).isdigit() else NUM.get(m.group(1))
    mi = int(m.group(2)) if m.lastindex and m.lastindex >= 2 else 0
    tail = s[m.end():]
    said = bool(m.lastindex and m.lastindex >= 2)   # «в 10:01» — точное время, не сдвигаем на вечер
    part = re.match(r"\s*(?:час\w*\s*)?(утра|утром|дня|днём|днем|вечера|вечером|ночи|ночью)\b", tail)
    if part:
        said = True
        p = part.group(1)
        if p in ("дня", "днём", "днем", "вечера", "вечером") and h < 12:
            h += 12
        elif p in ("ночи", "ночью") and h == 12:
            h = 0
        tail = tail[part.end():]
    else:
        hm = re.match(r"\s*час\w*", tail)
        if hm:
            tail = tail[hm.end():]
    if h is None or h > 23 or mi > 59:
        return None
    return int(h), mi, said, s[:m.start()] + " " + tail


# ---------- главное ----------
def parse(low: str, now: dt.datetime | None = None) -> tuple[float, str] | None:
    now = (now or dt.datetime.now()).replace(microsecond=0)
    s = " " + re.sub(r"\s+", " ", latin(low.lower()).replace("—", " ")) + " "
    s = s.replace("днем", "днём")

    # 1) относительный срок: «через 2 часа 30 минут», «через 20 дней», «на 10 минут»
    secs, days, months, hit = 0.0, 0, 0, False
    m = re.search(r"\b(?:через|спустя)\s+(полчаса|полтора\s+часа|полторы\s+минуты)", s)
    if m:
        secs += {"полчаса": 1800}.get(m.group(1), 5400 if "час" in m.group(1) else 90)
        s, hit = _cut(s, m), True
    word = r"(?:\d+(?:[.,]\d+)?|[а-я]+(?:\s+[а-я]+)?)"
    def add(n: float, unit: str) -> None:
        nonlocal secs, days, months
        for stem, kind, mult in UNITS:
            if re.match(stem, unit):
                if kind == "s":
                    secs += n * mult
                elif kind == "d":
                    days += int(round(n * mult))
                else:
                    months += int(round(n * mult))
                return
    m = re.search(rf"\b(?:через|спустя)\s+(?:({word})\s+)?{UNIT_RX}", s)
    if m and amount(m.group(1) or "") is not None:
        add(amount(m.group(1) or ""), m.group(2))
        s, hit, at0 = _cut(s, m), True, m.start()
        t = re.match(rf"\s*(?:и\s+)?({word})\s+{UNIT_RX}", s[at0:])   # «через 2 часа 30 минут»
        if t and amount(t.group(1)) is not None:
            add(amount(t.group(1)), t.group(2))
            s = s[:at0] + " " + s[at0 + t.end():]
    if not hit:   # таймер «на 10 минут» (только секунды/минуты/часы)
        m = re.search(rf"\bна\s+(?:({word})\s+)?(сек\w*|мин\w*|час\w*)\b(?!\s*(?:утра|дня|вечера|ночи))", s)
        if m and amount(m.group(1) or "") is not None:
            secs = amount(m.group(1) or "") * {"с": 1, "м": 60, "ч": 3600}[m.group(2)[0]]
            s, hit = _cut(s, m), True
    if hit and not days and not months:
        return now.timestamp() + max(secs, 1), _tidy(s)

    # 2) день: относительный (через N дней), слова, день недели, дата
    day: dt.date | None = None
    roll = None            # как сдвинуть, если вышло в прошлом: «week» / «year» / «month»
    if hit:
        day = _add_months(now.date() + dt.timedelta(days=days), months)
    if day is None:
        m = re.search(r"\b(?:на\s+)?(сегодня|завтра|послезавтра)\b", s)
        if m:
            day = now.date() + dt.timedelta(days={"сегодня": 0, "завтра": 1, "послезавтра": 2}[m.group(1)])
            s = _cut(s, m)
    if day is None:
        m = re.search(r"\b(?:в|во|на|к|до)?\s*(?:(следующ\w+|эт\w+|ближайш\w+)\s+)?" + WEEK_RX + r"\b", s)
        if m:
            wd = next(v for rx, v in WEEK if re.fullmatch(rx, m.group(2)))
            ahead = (wd - now.weekday()) % 7
            if m.group(1) and m.group(1).startswith("следующ") and ahead == 0:
                ahead = 7
            day, roll = now.date() + dt.timedelta(days=ahead), "week"
            s = _cut(s, m)
    if day is None:
        m = re.search(rf"\b(?:на|к|до|в)?\s*(\d{{1,2}}|{ORD_RX})(?:-?го|-?е)?\s+{MONTH_RX}(?:\s+(\d{{4}})(?:\s*г\w*)?)?", s)
        if m:
            d = ordinal(m.group(1))
            mon = next(v for rx, v in MONTHS if re.match(rx, m.group(2)))
            year = int(m.group(3)) if m.group(3) else now.year
            try:
                day = dt.date(year, mon, d or 0)
            except ValueError:
                return None
            roll = None if m.group(3) else "year"
            s = _cut(s, m)
    if day is None:
        m = re.search(r"(?<![\d:.])(\d{1,2})[./](\d{1,2})[./](\d{2,4})\b", s)
        if m:
            y = int(m.group(3)) + (2000 if len(m.group(3)) == 2 else 0)
            try:
                day = dt.date(y, int(m.group(2)), int(m.group(1)))
            except ValueError:
                return None
            s = _cut(s, m)
    if day is None:   # «15.12» — дата, если перед ней нет «в/к» или после неё есть время («15.12 в 10»)
        m = re.search(r"(?<![\d:.])(?:(в|к|на|до)\s+)?(\d{1,2})[./](\d{1,2})\b(?![.:]\d)", s)
        if m and 1 <= int(m.group(3)) <= 12 and 1 <= int(m.group(2)) <= 31:
            after = s[m.end():]
            is_date = (not m.group(1) or m.group(1) in ("на", "до") and int(m.group(2)) > 23
                       or re.match(r"\s*(?:в|к)\s+\d", after) or int(m.group(3)) > 59 or int(m.group(2)) > 23)
            if is_date:
                try:
                    day, roll = dt.date(now.year, int(m.group(3)), int(m.group(2))), "year"
                except ValueError:
                    return None
                s = _cut(s, m)
    if day is None:
        m = re.search(rf"\b(?:на|к|до)?\s*(\d{{1,2}}|{ORD_RX})(?:-?го|-?е)?\s+числа\b", s)
        if m:
            d = ordinal(m.group(1)) or 0
            try:
                day, roll = dt.date(now.year, now.month, d), "month"
            except ValueError:
                return None
            s = _cut(s, m)

    # 3) время суток
    c = _clock(s)
    if c:
        h, mi, said, s = c
    if day is None and not c:
        return None
    if day is None:   # только время: сегодня, а если прошло — завтра
        at = now.replace(hour=h, minute=mi, second=0)
        if at <= now and not said and h < 12 and now.replace(hour=h + 12, minute=mi, second=0) > now:
            at = now.replace(hour=h + 12, minute=mi, second=0)   # «в 7» в 15:00 → 19:00
        elif at <= now:
            at += dt.timedelta(days=1)
        return at.timestamp(), _tidy(s)
    if not c:
        h, mi = DEFAULT_HOUR, 0
    at = dt.datetime.combine(day, dt.time(h, mi))
    if at <= now:
        if roll == "week":
            at += dt.timedelta(days=7)
        elif roll == "year":
            at = at.replace(year=at.year + 1)
        elif roll == "month":
            nd = _add_months(day.replace(day=1), 1)
            try:
                at = dt.datetime.combine(nd.replace(day=day.day), dt.time(h, mi))
            except ValueError:
                return None
    return at.timestamp(), _tidy(s)   # в прошлом (сегодня в 9, а сейчас 10) — решает вызывающий


def _tidy(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip(" ,.:")
    s = re.sub(r"(^|\s)(на|в|во|к|до)\s*$", "", s).strip(" ,.:")
    return s


def say(at: float, now: dt.datetime | None = None) -> str:
    """Как сказать срок: «в 18:00», «завтра в 9:00», «в пятницу, 5 декабря, в 10:00», «15 января 2027 в 9:00»."""
    now = now or dt.datetime.now()
    t = dt.datetime.fromtimestamp(at)
    hm = f"в {t:%H:%M}"
    d = (t.date() - now.date()).days
    if d == 0:
        mins = round((at - now.timestamp()) / 60)
        return f"через {mins} мин, {hm}" if 0 < mins < 60 else f"сегодня {hm}"
    if d == 1:
        return f"завтра {hm}"
    if d == 2:
        return f"послезавтра {hm}"
    date = f"{t.day} {MONTH_GEN[t.month]}" + (f" {t.year}" if t.year != now.year else "")
    if 0 < d < 7:
        return f"{WEEK_ACC[t.weekday()]}, {date}, {hm}"
    return f"{date} {hm}"

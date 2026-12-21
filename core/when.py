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
UNITS = [(r"сек", "s", 1), (r"мин", "s", 60), (r"час", "s", 3600), (r"ч$", "s", 3600), (r"сут", "s", 86400), (r"де?н", "d", 1),
         (r"дн", "d", 1), (r"недел", "d", 7), (r"месяц", "m", 1), (r"год|лет", "m", 12)]
UNIT_RX = r"(сек\w*|мин\w*|час\w*|ч\b|сут\w*|день|дн\w*|недел\w*|месяц\w*|год\w*|лет)"   # «через 2 ч» было None
PART = {"утра": 9, "утром": 9, "дня": 14, "днём": 14, "днем": 14, "вечера": 19, "вечером": 19, "ночи": 23, "ночью": 23}


def part_hour(h: int, part: str | None) -> int:
    """Час + часть суток (общий для when / apple_pim / tasks_sched, 21.12 nb #41/#42):
    «в 7 вечера» → 19, «в 11 ночи» → 23 (было 11:00 утра), «в 12 ночи» → 0, «в 2 ночи» → 2."""
    p = (part or "").lower()
    if p in ("дня", "днём", "днем", "вечера", "вечером") and h < 12:
        return h + 12
    if p in ("ночи", "ночью"):
        if h == 12:
            return 0
        if 6 <= h <= 11:
            return h + 12
    return h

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


def _next_dom(y: int, mon: int, d: int, step: int) -> dt.date | None:
    """nb #66: ближайшая существующая дата d-го числа начиная с (y, mon): step=1 — по месяцам («31 числа»), 12 — по годам (29.02)."""
    for _ in range(12 if step == 1 else 9):
        try:
            return dt.date(y, mon, d)
        except ValueError:
            y, mon = (y + 1, mon) if step == 12 else (y + mon // 12, mon % 12 + 1)
    return None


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
    # «в половине девятого» = 8:30, «без четверти девять» / «без пятнадцати восемь» = 8:45 / 7:45 (было None)
    gen = {"первого": 1, "второго": 2, "третьего": 3, "четвертого": 4, "четвёртого": 4, "пятого": 5, "шестого": 6,
           "седьмого": 7, "восьмого": 8, "девятого": 9, "десятого": 10, "одиннадцатого": 11, "двенадцатого": 12}
    m = re.search(r"\b(?:в\s+)?(?:половин[еау]\s+|пол[\s-]?)(" + "|".join(gen) + r")\b", s)   # №145: + «полвосьмого», «в пол восьмого»
    if m:
        h = gen[m.group(1)] - 1 or 12
        return _clock_tail(h, 30, s, m)
    m = re.search(r"\b(?:в\s+)?четверть\s+(" + "|".join(gen) + r")\b", s)   # №145: «в четверть девятого» = 8:15
    if m:
        return _clock_tail(gen[m.group(1)] - 1 or 12, 15, s, m)
    m = re.search(r"\b(?:в\s+)?(\d{1,2}|" + "|".join(sorted(MIN_WORDS, key=len, reverse=True)) + r")\s+минут\w*\s+("
                  + "|".join(gen) + r")\b", s)   # nb #73: «в пять минут седьмого» = 6:05
    if m:
        k = MIN_WORDS.get(m.group(1)) or int(m.group(1))
        if 0 < k < 60:
            return _clock_tail(gen[m.group(2)] - 1 or 12, k, s, m)
    m = re.search(r"\bбез\s+(четверти|пяти|десяти|пятнадцати|двадцати|двадцати\s+пяти|\d{1,2})\s+(?:минут\s+)?(" + HOUR_WORDS + r"|час|\d{1,2})\b", s)
    if m:
        k = {"четверти": 15, "пяти": 5, "десяти": 10, "пятнадцати": 15, "двадцати": 20}.get(m.group(1))
        k = k or (25 if "пяти" in m.group(1) else int(m.group(1)))
        h = int(m.group(2)) if m.group(2).isdigit() else 1 if m.group(2) == "час" else NUM.get(m.group(2))
        if h and 0 < k < 60 and 1 <= h <= 24:
            return _clock_tail(h - 1 if h > 1 else 12, 60 - k, s, m)
    m = (re.search(rf"\b(?:в|к)\s+(\d{{1,2}}|{HOUR_WORDS})\s*(?:час\w*|ч)\s+(\d{{1,2}})\s*мин\w*", s)   # nb #48: «в 9 часов 15 минут»
         or re.search(r"\b(?:в|к|на|до)\s+(\d{1,2})[:.](\d{2})\b", s)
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
        if h is not None:
            h = part_hour(h, part.group(1))   # nb #41: «в 11 ночи» → 23:00
        tail = tail[part.end():]
    else:
        hm = re.match(r"\s*час\w*", tail)
        if hm:
            tail = tail[hm.end():]
    head = s[:m.start()]
    if not part and h is not None:   # 21.12 аудит #55: «сегодня вечером в 8», «утром в 7» — часть суток ДО часа
        pb = re.search(r"\b(утра|утром|дня|днём|днем|вечера|вечером|ночи|ночью)\s*$", head)
        if pb:
            said = True
            h = part_hour(h, pb.group(1))   # nb #41: «ночью в 11» → 23:00
            head = head[:pb.start()]
    if h is None or h > 23 or mi > 59:
        return None
    return int(h), mi, said, head + " " + tail


def _clock_tail(h: int, mi: int, s: str, m: re.Match) -> tuple[int, int, bool, str]:
    tail = s[m.end():]
    part = re.match(r"\s*(утра|утром|дня|днём|днем|вечера|вечером|ночи|ночью)\b", tail)
    said = False
    if part:
        said = True
        h = part_hour(h, part.group(1))   # nb #41: «в половине первого ночи» → 0:30 (ночь тут не учитывалась)
        tail = tail[part.end():]
    return h, mi, said, s[:m.start()] + " " + tail


# ---------- главное ----------
MIN_WORDS = {"пять": 5, "десять": 10, "пятнадцать": 15, "двадцать": 20, "двадцать пять": 25, "тридцать": 30,
             "тридцать пять": 35, "сорок": 40, "сорок пять": 45, "пятьдесят": 50, "пятьдесят пять": 55}
TALK = [  # 21.12 аудит #65: разговорные сроки → понятная форма
    (r"\bв\s+час\s+(дня|ночи)\b", r"в 1 \1"), (r"\bв\s+обед\b", "в 13:00"), (r"\bв\s+конце\s+(?:рабочего\s+)?дня\b", "в 18:00"),
    (r"\bв\s+выходные\b", "в субботу"), (r"\bпослепослезавтра\b", "через 3 дня"), (r"\bна\s+полчаса\b", "на 30 минут"),
    (r"\b(будильник\w*)\s+на\s+(\d{1,2}(?::\d{2})?)\b(?!\s*(?:сек|мин|час|утра|дня|вечера|ночи))", r"\1 в \2 утра"),   # будильник — утро
    (r"\b(\d+|[а-я]+)\s*-\s*(?:\d+|[а-я]+)\s+(?=(?:сек|мин|час|дн|недел))", r"\1 "),   # «пять-десять минут» → «пять минут»
    (r"\b(час|день|неделю|месяц)\s*-\s*(?:два|две|три)\b", r"\1"),                       # «через час-два» → «через час»
]


def parse(low: str, now: dt.datetime | None = None) -> tuple[float, str] | None:
    """Срок из фразы (см. _parse) + разговорные формы, «за 10 минут до … в 15:00» и отказ на странные сроки (аудит #63/#65/#91)."""
    now = (now or dt.datetime.now()).replace(microsecond=0)
    s = low.lower()
    if re.search(r"\b(?:через|спустя)\s+(?:минус\s*|-\s*)\d|\b(?:через|спустя)\s+0+\s+\w", s):
        return None                  # «через минус 5 минут», «через 0 минут» — не угадываем, переспросим
    for rx, out in TALK:
        s = re.sub(rx, out, s)
    hw = "|".join(sorted((k for k, v in NUM.items() if isinstance(v, int) and 0 < v <= 12 and k not in ("пару", "пара", "несколько")), key=len, reverse=True))
    s = re.sub(rf"\b(в|к)\s+({hw}|\d{{1,2}})\s+(" + "|".join(sorted(MIN_WORDS, key=len, reverse=True)) + r")\b(?!\s*(?:мин|сек))",
               lambda m: f"{m.group(1)} {m.group(2) if m.group(2).isdigit() else NUM[m.group(2)]}:{MIN_WORDS[m.group(3)]:02d}", s)   # аудит #61
    before = 0.0
    m = re.search(r"\bза\s+(\d+|[а-я]+(?:\s+[а-я]+)?)\s+(мин\w*|час\w*)\s+(?=до\b)", s)   # аудит #63: «за 10 минут до встречи в 15:00»
    if m and amount(m.group(1)) is not None:
        before = amount(m.group(1)) * (60 if m.group(2).startswith("мин") else 3600)
        s = s[:m.start()] + s[m.end():]
    r = _parse(s, now)
    if not r:
        return None
    at = r[0] - before
    if at - now.timestamp() > 5 * 366 * 86400:
        return None                  # «через 100000 дней» — не верим
    return at, r[1]


def _parse(low: str, now: dt.datetime) -> tuple[float, str] | None:
    s = " " + re.sub(r"\s+", " ", latin(low.lower()).replace("—", " ")) + " "
    s = s.replace("днем", "днём")
    s = re.sub(r"\bпол\s+часа\b", "полчаса", s)   # «через пол часа» (так пишет распознавание) было None
    s = re.sub(r"\b(\d+|[а-я]+)\s+с\s+половиной\s+(?=(?:час|мин))",   # nb #73: «через 2 с половиной часа»
               lambda m: f"{amount(m.group(1)) + 0.5:g} " if amount(m.group(1)) else m.group(0), s)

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
        elif m.group(2).startswith("час"):   # nb #73: «через час двадцать» = 1:20 (минуты без слова «минут»)
            t = re.match(r"\s*(?:и\s+)?(\d{1,2}|" + "|".join(sorted(MIN_WORDS, key=len, reverse=True))
                         + r")\b(?!\s*(?:[.,:]\d|сек|мин|час|дн|ден|недел|месяц|год|лет|числ|раз|%|процент|штук|задач|человек|" + MONTH_RX + r"))", s[at0:])
            if t and 5 <= (MIN_WORDS.get(t.group(1)) or int(t.group(1) if t.group(1).isdigit() else 0)) <= 59:
                secs += 60 * (MIN_WORDS.get(t.group(1)) or int(t.group(1)))
                s = s[:at0] + " " + s[at0 + t.end():]
    if not hit:   # таймер «на 10 минут» (только секунды/минуты/часы)
        m = re.search(rf"\bна\s+(?:({word})\s+)?(сек\w*|мин\w*|час\w*)\b(?!\s*(?:утра|дня|вечера|ночи))", s)
        if m and amount(m.group(1) or "") is not None:
            secs = amount(m.group(1) or "") * {"с": 1, "м": 60, "ч": 3600}[m.group(2)[0]]
            s, hit, at0 = _cut(s, m), True, m.start()
            t = re.match(rf"\s*(?:и\s+)?({word})\s+(сек\w*|мин\w*)", s[at0:])   # 21.12 аудит #56: «на 1 час 20 минут»
            if t and amount(t.group(1)) is not None:
                secs += amount(t.group(1)) * {"с": 1, "м": 60}[t.group(2)[0]]
                s = s[:at0] + " " + s[at0 + t.end():]
    if hit and not days and not months and secs >= 86400 and secs % 86400 == 0 and _clock(s):
        days, secs = int(secs // 86400), 0   # «через сутки в 9» — день + названный час
    if hit and not days and not months:   # nb #47: «через сутки» = ровно 24 часа (было завтра в 10:00)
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
            roll = "today" if m.group(1) == "сегодня" else None   # nb #65: «сегодня в 12 ночи», сказанное вечером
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
                day = dt.date(year, mon, d or 0) if m.group(3) else _next_dom(year, mon, d or 0, 12)   # nb #66: «29 февраля» → 2028
            except ValueError:
                return None
            if day is None:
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
                day, roll = _next_dom(now.year, int(m.group(3)), int(m.group(2)), 12), "year"   # nb #66: «29.02»
                if day is None:
                    return None
                s = _cut(s, m)
    if day is None:
        m = re.search(rf"\b(?:на|к|до)?\s*(\d{{1,2}}|{ORD_RX})(?:-?го|-?е)?\s+числа\b", s)
        if m:
            d = ordinal(m.group(1)) or 0
            day, roll = _next_dom(now.year, now.month, d, 1), "month"   # nb #66: «30 числа» в феврале → 30 марта
            if day is None:
                return None
            s = _cut(s, m)

    # 3) время суток
    night = re.search(r"\b(ночи|ночью|полночь)\b", s)   # nb #65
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
        elif roll == "year" and day < now.date():   # 21.12 аудит #64: «21 декабря в 10» в 14:00 21.12 — это прошлое, а не 2027
            nd = _next_dom(at.year + 1, day.month, day.day, 12)   # nb #66: 29.02 — следующий високосный (replace падал)
            if nd is None:
                return None
            at = dt.datetime.combine(nd, dt.time(h, mi))
        elif roll == "month":
            nd = _add_months(day.replace(day=1), 1)
            nd = _next_dom(nd.year, nd.month, day.day, 1)   # nb #66: «31 числа» 31.01 → 31 марта (было None)
            if nd is None:
                return None
            at = dt.datetime.combine(nd, dt.time(h, mi))
        elif roll == "today" and night and c and h < 6 and now.hour >= 12:   # nb #65: «сегодня в 1 ночи» в 21:00 → ближайшая ночь
            at += dt.timedelta(days=1)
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
        return f"через {__import__('ru_plural').pl(mins, 'минуту', 'минуты', 'минут')}, {hm}" if 0 < mins < 60 else f"сегодня {hm}"   # было «через 5 мин» — голос читал сокращение
    if d == 1:
        return f"завтра {hm}"
    if d == 2:
        return f"послезавтра {hm}"
    date = f"{t.day} {MONTH_GEN[t.month]}" + (f" {t.year}" if t.year != now.year else "")
    if 0 < d < 7:
        return f"{WEEK_ACC[t.weekday()]}, {date}, {hm}"
    return f"{date} {hm}"

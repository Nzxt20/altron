"""07.12 hotels: поиск и бронь отелей по голосу/тексту (русский, узбекский).

«найди отель в Самарканде на 12–14 декабря до 80 долларов» → 3–5 вариантов: цена за ночь, рейтинг, район.
«забронируй второй» → открывает страницу отеля (Booking/Agoda) с датами и гостями и ОСТАНАВЛИВАЕТСЯ:
данные гостя, вход и оплату вводит только хозяин. Альтрон ничего не покупает и ничего не вводит.

Источник цен — открытый API Xotelo (цены TripAdvisor по площадкам), без ключа и входа. Район — Nominatim (OSM).
Защиты сайтов и капчи не обходятся: Booking читать фоном нельзя — он только открывается хозяину в браузере.
Под ALTRON_SELFTEST=1 сети и браузера нет.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"
LAST = CACHE / "hotels_last.json"
GEO = CACHE / "hotels_geo.json"       # район по ключу отеля и найденные коды городов
DRY = os.environ.get("ALTRON_SELFTEST") == "1"
API = "https://data.xotelo.com/api"
UA = "Altron-hotels/1.0"
PAGE = 16                              # отелей за один заход: цены спрашиваем разом, ~3–6 с
API_CUR = {"USD", "EUR", "RUB"}
SIGN = {"USD": "$", "EUR": "€", "RUB": "₽"}

# основа слова (рус/узб, латиница и кириллица) → (код TripAdvisor, имя по-русски, имя по-английски). Коды сверены 07.12.
CITIES = [
    (("самарканд", "самарқанд", "samarqand", "samarkand"), "g298068", "Самарканд", "Samarkand"),
    (("ташкент", "тошкент", "toshkent", "tashkent"), "g293968", "Ташкент", "Tashkent"),
    (("бухар", "бухор", "buxoro", "bukhara"), "g303936", "Бухара", "Bukhara"),
    (("хив", "xiva", "khiva"), "g424965", "Хива", "Khiva"),
    (("стамбул", "истанбул", "istanbul", "stambul"), "g293974", "Стамбул", "Istanbul"),
    (("дубай", "дубае", "dubay", "dubai"), "g295424", "Дубай", "Dubai"),
    (("москв", "moskva", "moscow"), "g298484", "Москва", "Moscow"),
    (("алмат", "олмаот", "almati", "almaty", "olmaota"), "g298251", "Алматы", "Almaty"),
    (("астан", "astana"), "g293944", "Астана", "Astana"),
    (("баку", "боку", "baku", "boku"), "g293934", "Баку", "Baku"),
    (("тбилис", "tbilisi"), "g294195", "Тбилиси", "Tbilisi"),
    (("антал", "antaliya", "antalya"), "g297962", "Анталья", "Antalya"),
    (("париж", "parij", "paris"), "g187147", "Париж", "Paris"),
    (("лондон", "london"), "g186338", "Лондон", "London"),
    (("барселон", "barselona", "barcelona"), "g187497", "Барселона", "Barcelona"),
    (("бангкок", "bangkok"), "g293916", "Бангкок", "Bangkok"),
    (("пхукет", "phuket", "pxuket"), "g293920", "Пхукет", "Phuket"),
    (("куала", "kuala"), "g298570", "Куала-Лумпур", "Kuala Lumpur"),
    (("сингапур", "singapur", "singapore"), "g294265", "Сингапур", "Singapore"),
    (("сеул", "seul", "seoul"), "g294197", "Сеул", "Seoul"),
    (("токио", "tokio", "tokyo"), "g298184", "Токио", "Tokyo"),
    (("мекк", "макка", "makka", "mecca"), "g293993", "Мекка", "Mecca"),
    (("медин", "мадина", "madina", "medina"), "g298551", "Медина", "Medina"),
    (("доха", "дохе", "doha"), "g294009", "Доха", "Doha"),
    (("сочи", "sochi"), "g298536", "Сочи", "Sochi"),
    (("петербург", "питер", "peterburg"), "g298507", "Санкт-Петербург", "St Petersburg"),
    (("казан", "qozon", "kazan"), "g298520", "Казань", "Kazan"),
    (("бишкек", "bishkek"), "g293948", "Бишкек", "Bishkek"),
    (("душанбе", "dushanbe"), "g293964", "Душанбе", "Dushanbe"),
    (("абу-даби", "абу даби", "abu dabi", "abu dhabi"), "g294013", "Абу-Даби", "Abu Dhabi"),
    (("каир", "qohira", "cairo"), "g294201", "Каир", "Cairo"),
    (("берлин", "berlin"), "g187323", "Берлин", "Berlin"),
    (("праг", "praga", "prague"), "g274707", "Прага", "Prague"),
    (("вена", "вене", "вену", "vena", "vienna"), "g190454", "Вена", "Vienna"),
    (("амстердам", "amsterdam"), "g188590", "Амстердам", "Amsterdam"),
    (("батуми", "batumi"), "g297576", "Батуми", "Batumi"),
    (("минск", "minsk"), "g294448", "Минск", "Minsk"),
    (("ереван", "yerevan"), "g293932", "Ереван", "Yerevan"),
    (("джидд", "jidda", "jeddah"), "g295419", "Джидда", "Jeddah"),
    (("эр-рияд", "рияд", "riyod", "riyadh"), "g293995", "Эр-Рияд", "Riyadh"),
    (("шарм", "sharm"), "g297555", "Шарм-эль-Шейх", "Sharm El Sheikh"),
]

_MON = ["янв|yanv|jan", "фев|fev|feb", "мар|mar", "апр|apr", "ма[йяе]|may", "июн|iyun|jun", "июл|iyul|jul", "авг|avg|aug",
        "сен|sen|sep", "окт|okt|oct", "ноя|noy|nov", "дек|dek|dec"]   # 21.12 bug-hunt: англ. «25-28 december» было без дат
MON = r"(?:" + "|".join(_MON) + r")[а-яёa-z']*"
MONTHS_RU = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
HOTEL = re.compile(r"отел|гостиниц|хостел|hotel|\botel|mehmonxona|меҳмонхона|мехмонхона")
BOOK = re.compile(r"заброниру|брониру|bron\s+qil|брон\s+[қк]ил|band\s+qil|банд\s+[қк]ил")
BOOK_SOFT = re.compile(r"^(?:закажи|оформи|беру|возьми|бери)\b")
AGAIN = re.compile(r"(?:покажи|повтори|какие)\s+(?:мне\s+)?(?:отели|гостиницы|варианты отелей)|mehmonxonalarni\s+ko['ʻ’]?rsat")
ORD = [r"перв\w*|1(?:-?[йгы]\w*)?|номер\s+1|один|birinchi\w*|биринчи\w*|1-?chi\w*",
       r"втор\w*|2(?:-?[йгы]\w*)?|номер\s+2|два|ikkinchi\w*|иккинчи\w*|2-?chi\w*",
       r"трет\w*|3(?:-?[йгы]\w*)?|номер\s+3|три|uchinchi\w*|учинчи\w*|3-?chi\w*",
       r"четв[её]рт\w*|4(?:-?[йгы]\w*)?|номер\s+4|четыре|to['ʻ’]?rtinchi\w*|тўртинчи\w*|4-?chi\w*",
       r"пят\w*|5(?:-?[йгы]\w*)?|номер\s+5|пять|beshinchi\w*|бешинчи\w*|5-?chi\w*"]
NUMW = {"одн": 1, "bir": 1, "бир": 1, "дв": 2, "ikki": 2, "икки": 2, "тр": 3, "uch": 3, "уч": 3, "четыр": 4, "to'rt": 4,
        "пят": 5, "besh": 5, "шест": 6, "сем": 7, "недел": 7, "hafta": 7}


def _log(event: str, **kw) -> None:
    try:
        import altron
        altron.log(event, **kw)
    except Exception:  # noqa: BLE001
        pass


def _get(url: str, timeout: float = 12) -> dict:
    """JSON с открытого API. Под самотестом сети нет."""
    if DRY:
        return {}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ru"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:  # noqa: BLE001
        _log("hotels_net_error", url=url[:90], error=str(e)[:120])
        return {}


def _jload(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _jsave(p: Path, d: dict) -> None:
    try:
        CACHE.mkdir(exist_ok=True)
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


# ---------- разбор фразы ----------
def _date(day: int, month: int, today: dt.date, after: dt.date | None = None) -> dt.date | None:
    base = after or today
    for year in (base.year, base.year + 1):
        try:
            d = dt.date(year, month, day)
        except ValueError:
            return None
        if d >= base:
            return d
    return None


def _month(word: str) -> int:
    for i, pat in enumerate(_MON, 1):
        if re.match(pat, word):
            return i
    return 0


def _nights(low: str) -> int:
    m = re.search(r"(\d{1,2})\s*(?:ноч|сут|дн|kecha|кеча|tun|kun|кун)", low)
    if m:
        return max(1, min(30, int(m.group(1))))
    m = re.search(r"([а-яёa-z']+)\s+(?:ноч|сут|kecha|кеча)|на\s+(недел)", low)
    if m:
        w = m.group(1) or m.group(2)
        for k, v in NUMW.items():
            if w.startswith(k):
                return v
    return 1


def parse_dates(low: str, today: dt.date | None = None) -> tuple[dt.date, dt.date] | None:
    """(заезд, выезд) или None. «12–14 декабря», «с 30 декабря по 2 января», «12.12–14.12», «5 января на 3 ночи», «завтра на 2 ночи»."""
    today = today or dt.date.today()
    low = re.sub(r"[–—−]", "-", low)
    sep = r"\s*(?:-|по|до)?\s*"
    a = b = None
    if (m := re.search(r"(\d{1,2})\.(\d{1,2})(?:\.\d{2,4})?\s*(?:-|по|до)\s*(\d{1,2})\.(\d{1,2})", low)):
        a = _date(int(m.group(1)), int(m.group(2)), today)
        b = a and _date(int(m.group(3)), int(m.group(4)), today, a)
    elif (m := re.search(rf"(\d{{1,2}})[\s-]*({MON}){sep}(\d{{1,2}})[\s-]*({MON})", low)):
        a = _date(int(m.group(1)), _month(m.group(2)), today)
        b = a and _date(int(m.group(3)), _month(m.group(4)), today, a)
    elif (m := re.search(rf"(\d{{1,2}})\s*(?:-|по|до)\s*(\d{{1,2}})[\s-]*({MON})", low)):
        mon = _month(m.group(3))
        a = _date(int(m.group(1)), mon, today)
        b = a and _date(int(m.group(2)), mon, today, a)
    elif (m := re.search(rf"(\d{{1,2}})[\s-]*({MON})", low)):
        a = _date(int(m.group(1)), _month(m.group(2)), today)
        b = a and a + dt.timedelta(days=_nights(low[:m.start()] + " " + low[m.end():]))
    elif (m := re.search(r"послезавтра|завтра|сегодня|indinga|ertaga|эртага|bugun|бугун", low)):
        a = today + dt.timedelta(days={"сегодня": 0, "bugun": 0, "бугун": 0, "завтра": 1, "ertaga": 1, "эртага": 1}.get(m.group(0), 2))
        b = a + dt.timedelta(days=_nights(low))
    if not a and re.search(r"\bна\s+(?:эти\s+|ближайшие\s+)?выходны\w+|\bweekend\b|dam\s+olish", low):
        a = today + dt.timedelta(days=(5 - today.weekday()) % 7)   # 21.12 bug-hunt: «на выходные» было без дат → суббота–понедельник
        b = a + dt.timedelta(days=2)
    if not a or not b or b <= a or (b - a).days > 30:
        return None
    return a, b


def parse_guests(low: str) -> int:
    for pat, n in ((r"на\s+одного|для\s+одного|один\s+человек|bir\s+kishi|бир\s+киши|\bодин\b", 1),
                   (r"на\s+двоих|вдво[её]м|ikki\s+kishi|икки\s+киши", 2), (r"на\s+троих|втро[её]м|uch\s+kishi|уч\s+киши", 3),
                   (r"на\s+четверых|вчетвером|to['ʻ’]?rt\s+kishi|тўрт\s+киши", 4)):
        if re.search(pat, low):
            return n
    m = re.search(r"(?:на|для)\s+(тро|четвер|пятер|шестер)(?:их|ых)|(?:семь\w*|компани\w*)\s+из\s+(дв|тр|четыр|пят|шест|\d)", low)
    if m:   # «для троих», «семья из пяти» — было 2
        k = m.group(1) or m.group(2)
        return {"тро": 3, "четвер": 4, "пятер": 5, "шестер": 6, "дв": 2, "тр": 3, "четыр": 4, "пят": 5, "шест": 6}.get(k) or max(1, min(8, int(k)))
    m = re.search(r"(\d)\s*(?:-?х\s+)?(?:человек|взросл|гост|kishi|киши)", low)
    kids = re.search(r"(\d)\s*(?:-?х\s+)?(?:реб[её]н|дет)", low)
    if m and kids:   # «2 взрослых и 1 ребёнок» — 3 гостя
        return max(1, min(8, int(m.group(1)) + int(kids.group(1))))
    return max(1, min(8, int(m.group(1)))) if m else 2


def parse_budget(low: str) -> tuple[float, str] | None:
    """(сумма за ночь, валюта USD/EUR/RUB/UZS) или None."""
    cur = (r"(\$|доллар\w*|dollar\w*|бакс\w*|usd|евро|yevro|eur|€|руб\w*|rubl\w*|₽|сум\w*|сўм\w*|so['ʻ’]?m\w*)")
    m = re.search(r"(\$)\s*(\d[\d ]*)", low)
    if m:
        return float(m.group(2).replace(" ", "")), "USD"
    m = re.search(r"(\d[\d ]*(?:[.,]\d+)?)\s*(тыс\w*|ming|минг|млн|mln|миллион\w*|million\w*)?\s*" + cur, low)
    if not m:
        return None
    v = float(m.group(1).replace(" ", "").replace(",", "."))
    mult = m.group(2) or ""
    v *= 1000 if mult.startswith(("тыс", "ming", "минг")) else 1_000_000 if mult else 1
    c = m.group(3)
    code = ("USD" if re.match(r"\$|доллар|dollar|бакс|usd", c) else "EUR" if re.match(r"евро|yevro|eur|€", c)
            else "RUB" if re.match(r"руб|rubl|₽", c) else "UZS")
    return v, code


def parse_city(low: str) -> tuple[str, str, str] | None:
    """(код, имя по-русски, имя по-английски). Незнакомый город — код пустой, имя как сказано."""
    for stems, key, ru, en in CITIES:
        if any(re.search(r"(?<![а-яёa-z])" + re.escape(s), low) for s in stems):
            return key, ru, en
    m = (re.search(r"(?:^|\s)во?\s+([а-яёa-z][а-яёa-z-]{2,}(?:-[а-яё]+)?)", low)
         or re.search(r"([a-zа-яёқғўҳ'ʻ’-]{3,}?)(?:da|да)\s+(?:\S+\s+)*?(?:mehmonxona|меҳмонхона|мехмонхона)", low))
    if m and not re.match(MON + r"$|отел|гостиниц|хостел|центр|район", m.group(1)):
        return "", m.group(1).capitalize(), m.group(1)
    return None


def parse(text: str, today: dt.date | None = None) -> dict:
    low = text.lower().replace("ё", "е")
    d = parse_dates(low, today)
    return {"city": parse_city(low), "checkin": d[0].isoformat() if d else "", "checkout": d[1].isoformat() if d else "",
            "guests": parse_guests(low), "budget": parse_budget(low)}


# ---------- поиск ----------
def _city_key(name: str) -> tuple[str, str]:
    """Незнакомый город: код TripAdvisor через обычный веб-поиск (и в кэш). ('', '') — не нашёл."""
    geo = _jload(GEO)
    hit = geo.get("city:" + name.lower())
    if hit:
        return hit[0], hit[1]
    try:
        import altron
        hits = altron.web_search(f"tripadvisor.com Hotels {name}", 8, timeout=6)
    except Exception:  # noqa: BLE001
        hits = []
    ids: dict[str, int] = {}
    for h in hits:
        m = re.search(r"tripadvisor\.[a-z.]+/(?:Hotels|Tourism|Hotel_Review)-(g\d+)-", h.get("url", ""))
        if m:
            ids[m.group(1)] = ids.get(m.group(1), 0) + 1
    for key in sorted(ids, key=ids.get, reverse=True)[:3]:
        r = (_get(f"{API}/list?location_key={key}&limit=1").get("result") or {})
        if r.get("total_count"):
            tail = re.search(r"Reviews-[^-]+-(.+)\.html", (r["list"][0].get("url") or ""))
            title = (tail.group(1).split("_")[0] if tail else name).replace("_", " ")
            geo["city:" + name.lower()] = [key, title]
            _jsave(GEO, geo)
            return key, title
    return "", ""


def _rates(key: str, q: dict, cur: str) -> list[dict] | None:
    r = _get(f"{API}/rates?hotel_key={key}&chk_in={q['checkin']}&chk_out={q['checkout']}&currency={cur}"
             f"&adults={q['guests']}&rooms=1", timeout=7)
    if not r or r.get("error"):
        return None   # 21.12 nb #71: сбой сети/лимит — это не «нет мест»
    out = []
    for x in ((r.get("result") or {}).get("rates") or []):
        try:
            out.append({"code": x.get("code", ""), "name": (x.get("name") or "").replace(".com", ""),
                        "price": round(float(x["rate"]) + float(x.get("tax") or 0))})
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda x: x["price"])


def _district(h: dict, geo: dict) -> str:
    if h["key"] in geo:
        return geo[h["key"]]
    g = h.get("geo") or {}
    if not g.get("latitude"):
        return ""
    time.sleep(1.05)   # правило Nominatim: не чаще 1 запроса в секунду
    a = (_get("https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=16&accept-language=ru"
              f"&lat={g['latitude']}&lon={g['longitude']}", timeout=6).get("address") or {})
    d = a.get("suburb") or a.get("neighbourhood") or a.get("city_district") or a.get("quarter") or a.get("road") or ""
    if a:
        geo[h["key"]] = d
    return d


def _usd_uzs() -> float:
    r = _get("https://open.er-api.com/v6/latest/USD", timeout=6)
    try:
        return float(r["rates"]["UZS"])
    except (KeyError, TypeError, ValueError):
        return 0.0


def search(q: dict, top: int = 5, districts: bool = True) -> dict:
    """q: city(код, ru, en), checkin, checkout, guests, budget → {"hotels": [...], "cur": "USD", ...} или {"error": "..."}."""
    key, ru, en = q["city"]
    if not key:
        key, title = _city_key(en)
        if not key:
            return {"error": f"Не нашёл город «{ru}» в базе отелей. Назовите город иначе или ближайший крупный."}
        en = title or en
    cur, limit = "USD", None
    if q.get("budget"):
        limit, bc = q["budget"]
        if bc in API_CUR:
            cur = bc
        else:   # сумы: API их не знает — переводим бюджет в доллары по открытому курсу
            rate = _usd_uzs()
            if not rate:
                return {"error": "Не смог узнать курс сума. Назовите бюджет в долларах."}
            limit = limit / rate
    found, seen, priced = [], 0, 0
    for offset in (0, PAGE, PAGE * 2, PAGE * 3):
        lst = ((_get(f"{API}/list?location_key={key}&limit={PAGE}&offset={offset}&sort=best_value").get("result") or {}).get("list") or [])
        if not lst:
            break
        seen += len(lst)
        with ThreadPoolExecutor(max_workers=PAGE) as ex:
            rates = list(ex.map(lambda h: _rates(h["key"], q, cur), lst))
        priced += sum(rs is not None for rs in rates)
        for h, rs in zip(lst, rates):
            if rs and (limit is None or rs[0]["price"] <= limit):
                rv = h.get("review_summary") or {}
                found.append({"key": h["key"], "name": h.get("name", ""), "type": h.get("accommodation_type", ""),
                              "rating": rv.get("rating") or 0, "reviews": rv.get("count") or 0, "rates": rs[:4],
                              "price": rs[0]["price"], "geo": h.get("geo") or {},
                              "labels": h.get("merchandising_labels") or [], "ta": h.get("url", "")})
        if len(found) >= top or limit is None:
            break
    if not seen:
        return {"error": "Сервис цен на отели сейчас не отвечает. Попробуйте через пару минут."}
    if not found and not priced:
        return {"error": f"{ru}: отели нашёл, но цены узнать не смог — сервис цен не отвечает. Попробуйте через пару минут."}
    if not found:
        return {"error": f"{ru}: на эти даты ничего{' в этот бюджет' if limit else ''} не нашёл. Поднимите бюджет или сдвиньте даты."}
    found = found[:top]
    res = {"city": ru, "city_en": en, "checkin": q["checkin"], "checkout": q["checkout"], "guests": q["guests"],
           "cur": cur, "limit": round(limit) if limit else 0, "hotels": found, "at": time.time()}
    _jsave(LAST, res)
    if districts:
        fill_districts(res)
    _log("hotels_search", city=en, found=len(found), cur=cur)
    return res


def fill_districts(res: dict) -> None:
    """Районы по координатам (Nominatim, 1 запрос в секунду) — дописывает в res и в cache/hotels_last.json."""
    geo = _jload(GEO)
    for h in res["hotels"]:
        h["district"] = _district(h, geo)
    _jsave(GEO, geo)
    _jsave(LAST, res)


# ---------- текст ----------
def _span(res: dict) -> str:
    a, b = dt.date.fromisoformat(res["checkin"]), dt.date.fromisoformat(res["checkout"])
    left = f"{a.day}" if a.month == b.month else f"{a.day} {MONTHS_RU[a.month - 1]}"
    return f"{left}–{b.day} {MONTHS_RU[b.month - 1]}"


def _money(v: float, cur: str) -> str:
    return f"${v:,.0f}".replace(",", " ") if cur == "USD" else f"{v:,.0f} {SIGN.get(cur, cur)}".replace(",", " ")


def _plural(n: int, one: str, few: str, many: str) -> str:
    return one if n % 10 == 1 and n % 100 != 11 else few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


def format_list(res: dict) -> str:
    nights = (dt.date.fromisoformat(res["checkout"]) - dt.date.fromisoformat(res["checkin"])).days
    cur = res["cur"]
    head = (f"Отели: {res['city']}, {_span(res)} ({nights} {_plural(nights, 'ночь', 'ночи', 'ночей')}), "
            f"{res['guests']} {_plural(res['guests'], 'гость', 'гостя', 'гостей')}"
            + (f", до {_money(res['limit'], cur)} за ночь" if res.get("limit") else ""))
    rows = [head]
    for i, h in enumerate(res["hotels"], 1):
        other = ", ".join(f"{r['name']} {_money(r['price'], cur)}" for r in h["rates"][1:3])
        bits = [f"от {_money(h['price'], cur)}/ночь ({h['rates'][0]['name']}{'; ' + other if other else ''})",
                f"всего ≈ {_money(h['price'] * nights, cur)}"]
        if h.get("rating"):
            bits.append(f"★{h['rating']} ({h['reviews']} отз.)")
        if h.get("district"):
            bits.append(f"район: {h['district']}")
        if "Breakfast included" in h.get("labels", []):
            bits.append("завтрак включён")
        bits.append("отмена: " + ("бесплатная" if "Free cancellation" in h.get("labels", []) else "условия — на странице брони"))
        rows.append(f"{i}. {h['name']} — " + " · ".join(bits))
    rows.append("Скажите «забронируй первый» — открою страницу с вашими датами. Данные и оплату вводите вы сами. "
                "Цены — TripAdvisor (Xotelo), на сайте могут немного отличаться.")
    return "\n".join(rows)


def format_voice(res: dict) -> str:
    cur = res["cur"]
    word = {"USD": ("доллар", "доллара", "долларов"), "EUR": ("евро", "евро", "евро"), "RUB": ("рубль", "рубля", "рублей")}[cur]
    n = len(res["hotels"])
    parts = [f"{res['city']}, {_span(res)}: нашёл {n} {_plural(n, 'отель', 'отеля', 'отелей')}"
             + (f" до {res['limit']} {_plural(res['limit'], *word)}" if res.get("limit") else "") + "."]
    for name, h in zip(("Первый", "Второй", "Третий"), res["hotels"]):
        rate = f", рейтинг {str(h['rating']).replace('.', ',')}" if h.get("rating") else ""
        parts.append(f"{name} — {h['name']}, {h['price']} {_plural(h['price'], *word)} за ночь{rate}.")
    return " ".join(parts)


def _deliver(text: str) -> str:
    """Список — в окно чата (cache/visual_reply.md) и хозяину в Telegram. Возвращает, куда ушло."""
    if DRY:
        return ""
    where = []
    try:
        (CACHE / "visual_reply.md").write_text(text, encoding="utf-8")
        where.append("в окне")
    except OSError:
        pass
    try:
        import tg_bot
        if tg_bot.token() and tg_bot.allowed():
            for chat in tg_bot.allowed():
                tg_bot.api("sendMessage", {"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}, timeout=15)
            where.append("в Telegram")
    except Exception as e:  # noqa: BLE001
        _log("hotels_tg_error", error=str(e)[:120])
    return " и ".join(where)


# ---------- бронь: только открыть страницу ----------
def book_url(h: dict, res: dict) -> tuple[str, str]:
    """(ссылка, площадка): страница отеля с датами и гостями. Самая дешёвая из Booking/Agoda, иначе Booking."""
    q = urllib.parse.quote_plus(f"{h['name']} {res['city_en']}")
    a, b = res["checkin"], res["checkout"]
    best = next((r["code"] for r in h.get("rates", []) if r["code"] in ("BookingCom", "Agoda")), "BookingCom")
    if best == "Agoda":
        nights = (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days
        return (f"https://www.agoda.com/search?textToSearch={q}&checkIn={a}&los={nights}&adults={res['guests']}&rooms=1"
                f"&currency={res['cur']}"), "Agoda"
    return (f"https://www.booking.com/searchresults.html?ss={q}&checkin={a}&checkout={b}&group_adults={res['guests']}"
            f"&no_rooms=1&group_children=0&selected_currency={res['cur']}"), "Booking"


_TR = dict(zip("абвгдезийклмнопрстуфхцыэқғўҳ", "abvgdeziyklmnoprstufhciekgoh"))
_TR.update({"ж": "zh", "ч": "ch", "ш": "sh", "щ": "sh", "ю": "yu", "я": "ya", "ё": "yo", "ь": "", "ъ": ""})


def _translit(s: str) -> str:
    return "".join(_TR.get(c, c) for c in s)


def _fold(s: str) -> str:
    """Грубое сравнение на слух: «сангзор» ≈ «sangzor», «мовенпик» ≈ «mövenpick»."""
    s = s.replace("ö", "o").replace("ü", "u").replace("ck", "k").replace("x", "ks").replace("kh", "h").replace("q", "k")
    return re.sub(r"(.)\1", r"\1", s.replace("w", "v").replace("y", "i").replace("c", "k"))


def _pick(low: str, res: dict) -> dict | None:
    lat = _translit(BOOK.sub(" ", low))
    for h in res["hotels"]:   # по названию: «забронируй сангзор»
        words = [w for w in re.findall(r"[a-zа-яё]{4,}", h["name"].lower()) if w not in ("hotel", "boutique", "hostel", "guest", "house")]
        if words and any(w in low or w in lat or _fold(w) in _fold(lat) for w in words):
            return h
    rest = BOOK.sub(" ", low)
    for i, pat in enumerate(ORD):
        if re.search(rf"(?:^|[\s№#])(?:{pat})(?=$|[\s.,!])", rest):
            return res["hotels"][i] if i < len(res["hotels"]) else None
    return None


def book(low: str, res: dict | None = None) -> str:
    res = res or _jload(LAST)
    if not res.get("hotels") or time.time() - res.get("at", 0) > 48 * 3600:
        return "Сначала найдём: скажите «найди отель в Самарканде на 12–14 декабря»."
    h = _pick(low, res)
    if not h:
        return f"Какой по счёту? В списке {len(res['hotels'])}: скажите «забронируй первый» или назовите отель."
    url, site = book_url(h, res)
    if not DRY:
        try:
            import browser_agent
            r = browser_agent.open_url(url)
            if not r.startswith("Открыл"):
                return r
        except Exception as e:  # noqa: BLE001
            return f"Не смог открыть браузер: {str(e)[:80]}"
    _log("hotels_book_open", hotel=h["name"], site=site)
    there = next((r["price"] for r in h.get("rates", []) if r["code"] == {"Booking": "BookingCom"}.get(site, site)), None)
    price = f"там {_money(there, res['cur'])}" if there else f"цену смотрите на странице (в других местах от {_money(h['price'], res['cur'])})"
    return (f"Открыл «{h['name']}» на {site}: {_span(res)}, {res['guests']} {_plural(res['guests'], 'гость', 'гостя', 'гостей')}, "
            f"{price} за ночь. Выберите номер — дальше осталось ввести данные и оплатить, это делаете вы сами. "
            "Я ничего не ввожу и не покупаю.")


# ---------- вход ----------
def is_command(text: str) -> bool:
    low = text.lower().replace("ё", "е").strip(" .!?")
    if HOTEL.search(low):
        return True
    return bool(BOOK.search(low) or AGAIN.search(low)) and bool(_jload(LAST).get("hotels"))


def command(text: str, state: dict | None = None) -> str | None:
    state = state or {}
    low = text.lower().replace("ё", "е").strip(" .!?")
    last = None
    if (BOOK.search(low) or BOOK_SOFT.search(low)) and not (HOTEL.search(low) and parse_dates(low)):
        last = _jload(LAST)
        fresh = bool(last.get("hotels")) and time.time() - last.get("at", 0) < (48 * 3600 if BOOK.search(low) else 1800)
        if fresh and _pick(low, last):
            return book(low, last)
        if not HOTEL.search(low):
            return book(low, last) if BOOK.search(low) and fresh else None
    if AGAIN.search(low) and (last or _jload(LAST)).get("hotels"):
        return format_list(last or _jload(LAST))
    if not HOTEL.search(low):
        return None
    if not re.search(r"найди|найти|подбери|покажи|поищи|ищи|нужен|нужна|нужно|хочу|заброниру|брониру|сними|снять|"
                     r"top|топ|qidir|қидир|изла|kerak|керак|bron|брон|band|find|book", low) and not parse_dates(low):
        return None   # просто разговор про отели — не команда
    q = parse(low)
    if not q["city"]:
        return "В каком городе искать отель? Например: «найди отель в Самарканде на 12–14 декабря до 80 долларов»."
    if not q["checkin"]:
        return f"На какие даты? Скажите целиком: «найди отель — {q['city'][1]}, 12–14 декабря»."
    if DRY:
        return f"Ищу отели: {q['city'][1]}, {q['checkin']} — {q['checkout']}, гостей {q['guests']}."
    try:
        import altron
        altron.progress(f"Ищу отели: {q['city'][1]}.")
    except Exception:  # noqa: BLE001
        pass
    if state.get("spoken"):   # голос: отвечаем сразу, районы и список в окно/Telegram — фоном
        res = search(q, districts=False)
        if res.get("error"):
            return res["error"]
        import threading
        threading.Thread(target=lambda: (fill_districts(res), _deliver(format_list(res))), daemon=True).start()
        try:   # nb #59: «и в Telegram» — только если бот настроен (было всегда)
            import tg_bot
            tg = bool(tg_bot.token() and tg_bot.allowed())
        except Exception:  # noqa: BLE001
            tg = False
        return (format_voice(res) + " Полный список — в окне" + (" и в Telegram" if tg else "")
                + ". Скажите «забронируй первый» — открою страницу.")
    res = search(q)
    if res.get("error"):
        return res["error"]
    full = format_list(res)
    _deliver(full)
    return full


# ---------- самопроверка (без сети и браузера) ----------
def selftest() -> bool:
    global DRY
    was, DRY = DRY, True   # ни сети, ни браузера
    try:
        return _selftest()
    finally:
        DRY = was


def _selftest() -> bool:
    t = dt.date(2026, 12, 7)
    q = parse("найди отель в самарканде на 12–14 декабря до 80 долларов", t)
    u = parse("samarqandda 30-dekabrdan 2-yanvargacha mehmonxona top ikki kishi 1 mln so'mgacha", t)
    s = parse("подбери гостиницу в бухаре 5 января на 3 ночи на троих", t)
    res = {"city": "Самарканд", "city_en": "Samarkand", "checkin": "2026-12-12", "checkout": "2026-12-14", "guests": 2,
           "cur": "USD", "limit": 80, "at": time.time(), "hotels": [
               {"key": "a", "name": "Sangzor Boutique Hotel", "rating": 4.8, "reviews": 183, "price": 53, "district": "Центр",
                "labels": ["Breakfast included"], "rates": [{"code": "Agoda", "name": "Agoda", "price": 53},
                                                           {"code": "BookingCom", "name": "Booking", "price": 92}]},
               {"key": "b", "name": "Registan Plaza", "rating": 4.1, "reviews": 90, "price": 70, "district": "", "labels": [],
                "rates": [{"code": "BookingCom", "name": "Booking", "price": 70}]}]}
    url2, site2 = book_url(res["hotels"][1], res)
    said = book("забронируй второй", res)
    uz = book("ikkinchisini bron qil", res)
    lst = format_list(res)
    return bool(
        q["city"][0] == "g298068" and (q["checkin"], q["checkout"]) == ("2026-12-12", "2026-12-14") and q["budget"] == (80.0, "USD")
        and q["guests"] == 2
        and u["city"][0] == "g298068" and (u["checkin"], u["checkout"]) == ("2026-12-30", "2027-01-02")
        and u["budget"] == (1_000_000.0, "UZS") and u["guests"] == 2
        and s["city"][1] == "Бухара" and (s["checkin"], s["checkout"]) == ("2027-01-05", "2027-01-08") and s["guests"] == 3
        and site2 == "Booking" and "checkin=2026-12-12" in url2 and "checkout=2026-12-14" in url2 and "group_adults=2" in url2
        and "Registan+Plaza" in url2 and book_url(res["hotels"][0], res)[1] == "Agoda"
        and "Registan Plaza" in said and "оплатить" in said and "Registan Plaza" in uz
        and _pick("забронируй сангзор", res)["key"] == "a" and _pick("забронируй пятый", res) is None
        and "1. Sangzor" in lst and "$53" in lst and "12–14 декабря" in lst and "Первый — Sangzor" in format_voice(res)
        and command("какая погода завтра") is None and command("расскажи про отели в целом") is None
        and "город" in (command("найди отель на 12–14 декабря") or "")
        and (command("найди отель в самарканде на 12–14 декабря", {}) or "").startswith("Ищу отели: Самарканд"))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    print(command(" ".join(sys.argv[1:]) or "найди отель в Самарканде на 12–14 декабря до 80 долларов", {}))

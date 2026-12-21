"""Внешний мир: рейсы, самолёты над головой, посылки, стикеры, свечи крипты, солнечные панели (круг 3, 03.12.2026).

«найди рейсы из Ташкента в Стамбул на 20 декабря авиакомпания Turkish», «какие самолёты над головой»,
«статус рейса HY 123», «отследи посылку LP123456789CN», «найди стикер радость», «свечи биткоина 15 минут»,
«оценка солнечных панелей 5 кВт в Самарканде».
Бесплатные API идут через security.safe_get. Ключи (если нужны): config/aviationstack.key, config/17track.key, config/giphy.key.
Ничего не покупает и не бронирует: только ссылки и справки.
"""
from __future__ import annotations

import datetime as dt
import math
import os
import re
from urllib.parse import quote

import lifeutil as U
import owner as OWN  # noqa: E402

AIRLINES = {"turkish": "TK", "турецк": "TK", "uzbekistan": "HY", "узбекистан": "HY", "уzbek": "HY", "air astana": "KC", "астана": "KC",
            "аэрофлот": "SU", "aeroflot": "SU", "emirates": "EK", "эмирейтс": "EK", "flydubai": "FZ", "флайдубай": "FZ",
            "qatar": "QR", "катар": "QR", "pegasus": "PC", "пегас": "PC", "s7": "S7", "wizz": "W6", "визз": "W6",
            "azal": "J2", "азал": "J2", "lufthansa": "LH", "люфтганза": "LH", "korean": "KE", "кореан": "KE", "china southern": "CZ",
            "air arabia": "G9", "эйр арабия": "G9", "somon": "SZ", "сомон": "SZ", "qanot": "QN", "канот": "QN"}
MONTHS = {"января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6, "июля": 7, "августа": 8,
          "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12}


def parse_date(s: str, today: dt.date | None = None) -> dt.date | None:
    today = today or dt.date.today()
    s = (s or "").lower().strip()
    if s in ("сегодня",):
        return today
    if s == "завтра":
        return today + dt.timedelta(days=1)
    if s == "послезавтра":
        return today + dt.timedelta(days=2)
    m = re.match(r"^(\d{4})-(\d\d)-(\d\d)$", s)
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.match(r"^(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?$", s)
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else today.year
        y += 2000 if y < 100 else 0
    else:
        m = re.match(r"^(\d{1,2})\s+([а-я]+)(?:\s+(\d{4}))?$", s)
        if not m or m.group(2) not in MONTHS:
            return None
        d, mo, y = int(m.group(1)), MONTHS[m.group(2)], int(m.group(3) or today.year)
    try:
        r = dt.date(y, mo, d)
    except ValueError:
        return None
    if r < today and not (m.lastindex and m.lastindex >= 3 and m.group(3)):
        r = r.replace(year=r.year + 1)
    return r


# ---------- 765 рейсы со ссылками ----------
def flight_links(src: str, dst: str, date: dt.date | None, airline: str = "") -> str:
    a, b = U.city(src), U.city(dst)
    if not a or not b:
        return "Не знаю такой город. Назовите крупный город или аэропорт: Ташкент, Самарканд, Стамбул, Дубай, Москва…"
    code = next((v for k, v in AIRLINES.items() if k in airline.lower()), "") if airline else ""
    d = date.isoformat() if date else ""
    g = f"https://www.google.com/travel/flights?q={quote(f'Flights from {a[3]} to {b[3]} ' + (f'on {d} ' if d else '') + (f'airline {airline}' if airline else ''))}"
    k = f"https://www.kayak.com/flights/{a[2]}-{b[2]}" + (f"/{d}" if d else "") + (f"?fs=airlines%3D{code}" if code else "")
    av = f"https://www.aviasales.ru/search/{a[2]}{date:%d%m}{b[2]}1" if date else f"https://www.aviasales.ru/?origin={a[2]}&destination={b[2]}"
    U.open_url(g)
    U.open_url(k)
    note = (f", фильтр по авиакомпании {code}" if code else (f" (авиакомпанию «{airline}» не узнал, фильтра нет)" if airline else ""))
    return (f"Открыл поиск рейсов {a[3]} → {b[3]}" + (f" на {date:%d.%m.%Y}" if date else "") + note +
            f". Ссылки: Google Flights {g} ; Kayak {k} ; Aviasales {av}. Покупку делаете сами.")


# ---------- 730 самолёты над головой ----------
def _dist_km(lat1, lon1, lat2, lon2) -> float:
    p = math.pi / 180
    a = 0.5 - math.cos((lat2 - lat1) * p) / 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2
    return 12742 * math.asin(math.sqrt(a))


def planes_overhead(lat: float = 41.3111, lon: float = 69.2797, box: float = 0.6) -> str:
    try:
        j = U.get(f"https://opensky-network.org/api/states/all?lamin={lat - box}&lomin={lon - box}&lamax={lat + box}&lomax={lon + box}",
                  timeout=10).json()
    except Exception:  # noqa: BLE001
        return "OpenSky сейчас не отвечает (бесплатный лимит). Попробуйте через минуту."
    rows = []
    for s in j.get("states") or []:
        if s[8] or s[5] is None or s[6] is None:
            continue
        alt = s[13] if s[13] is not None else s[7]
        rows.append(((s[1] or "").strip() or s[0], s[2], alt, (s[9] or 0) * 3.6, _dist_km(lat, lon, s[6], s[5])))
    if not rows:
        return f"Рядом ({OWN.city() or 'в радиусе'} около 60 км) сейчас нет самолётов в воздухе по данным OpenSky."
    rows.sort(key=lambda r: r[4])
    lines = [f"{c} ({o}), высота {a:.0f} м, {v:.0f} км/ч, в {d:.0f} км" for c, o, a, v, d in rows[:5] if a is not None]
    return f"В небе рядом{(' — ' + OWN.city()) if OWN.city() else ''}: {len(rows)} самолётов. Ближайшие: " + "; ".join(lines) + "."


# ---------- 743 статус рейса ----------
def flight_status(num: str) -> str:
    n = re.sub(r"\s+", "", num).upper()
    links = f"FlightAware https://www.flightaware.com/live/flight/{n} ; Flightradar24 https://www.flightradar24.com/data/flights/{n.lower()}"
    key = U.key_file("aviationstack.key")
    if not key:
        U.open_url(f"https://www.flightradar24.com/data/flights/{n.lower()}")
        return f"Статус рейса {n}: нужен ключ (положите бесплатный ключ aviationstack в config/aviationstack.key). Пока открыл ссылку: {links}."
    try:
        j = U.get(f"https://api.aviationstack.com/v1/flights?access_key={key}&flight_iata={n}&limit=1").json()
        if isinstance(j.get("error"), dict):     # #283: бесплатный тариф без https — ключ по http не шлём
            return f"Статус рейса {n}: сервис ответил «{str(j['error'].get('code', 'ошибка'))[:40]}». Ссылки: {links}."
        f = (j.get("data") or [None])[0]
        if not f:
            return f"По рейсу {n} данных нет. Ссылки: {links}."
        dep, arr = f.get("departure") or {}, f.get("arrival") or {}
        return (f"Рейс {n}: {f.get('flight_status')}. Вылет {dep.get('airport')} {str(dep.get('scheduled') or '')[:16]}"
                f" (задержка {dep.get('delay') or 0} мин), прилёт {arr.get('airport')} {str(arr.get('scheduled') or '')[:16]}"
                f", терминал {arr.get('terminal') or '?'}.")
    except Exception:  # noqa: BLE001
        return f"Не получил статус рейса {n}. Ссылки: {links}."


# ---------- 741 посылки ----------
PARCEL = [(re.compile(r"^1Z[0-9A-Z]{16}$"), "UPS"), (re.compile(r"^[A-Z]{2}\d{9}UZ$"), "Узбекская почта"),
          (re.compile(r"^[A-Z]{2}\d{9}[A-Z]{2}$"), "международная почта (UPU)"), (re.compile(r"^9\d{19,21}$"), "USPS"),
          (re.compile(r"^(?:\d{12}|\d{15})$"), "FedEx"), (re.compile(r"^\d{10}$"), "DHL или СДЭК"),
          (re.compile(r"^(?:YT|SF|JD|JT|UN|AE|TBA)[0-9A-Z]{10,20}$"), "Yanwen/SF/JD/Amazon"), (re.compile(r"^\d{13,20}$"), "курьерская служба")]


def track_parcel(num: str) -> str:
    n = re.sub(r"[\s-]", "", num).upper()
    carrier = next((c for rx, c in PARCEL if rx.match(n)), None)
    if not carrier:
        return "Не похоже на трек-номер. Скажите номер целиком, например: отследи посылку LP123456789CN."
    link = f"https://t.17track.net/ru#nums={n}"
    key = U.key_file("17track.key")
    if not key:
        U.open_url(link)
        return f"Посылка {n} ({carrier}): открыл 17track {link}. Статус внутри сам не читаю: нужен ключ (config/17track.key)."
    try:
        import httpx
        import security
        ok, why = security.safe_url("https://api.17track.net/track/v2.2/gettrackinfo")
        if not ok:
            raise ValueError(why)
        j = httpx.post("https://api.17track.net/track/v2.2/gettrackinfo", json=[{"number": n}],
                       headers={"17token": key}, timeout=10).json()
        acc = ((j.get("data") or {}).get("accepted") or [None])[0]
        if not acc:
            return f"17track не нашёл {n} (возможно, ещё не зарегистрирован). Ссылка: {link}."
        ev = (((acc.get("track_info") or {}).get("latest_event")) or {})
        st = (acc.get("track_info") or {}).get("latest_status", {}).get("status", "?")
        return f"Посылка {n}: {st}. Последнее: {ev.get('description', '—')} ({str(ev.get('time_iso', ''))[:16]})."
    except Exception:  # noqa: BLE001
        return f"Не смог спросить 17track. Ссылка: {link}."


# ---------- 766 стикеры ----------
EMOJI = {"радост": "😀🎉🥳", "смех": "😂🤣", "груст": "😢😔", "любов": "❤️😍🥰", "спасибо": "🙏🤝", "привет": "👋😊", "пока": "👋",
         "ок": "👌👍", "хорошо": "👍😊", "злост": "😡😤", "удив": "😮🤯", "думаю": "🤔", "устал": "😴🥱", "праздник": "🎉🎂🥳",
         "деньги": "💰💵", "огонь": "🔥", "успех": "🏆🚀", "поздрав": "🎉🎁", "извин": "🙏😅", "ура": "🎉🙌", "сила": "💪"}


def stickers(word: str) -> str:
    key = U.key_file("giphy.key")
    em = next((v for k, v in EMOJI.items() if k in word.lower()), "🙂👍")
    if not key:
        return f"Эмодзи под «{word}»: {em}. Для настоящих стикеров и GIF нужен ключ: положите бесплатный ключ Giphy в config/giphy.key."
    try:
        j = U.get(f"https://api.giphy.com/v1/stickers/search?api_key={key}&q={quote(word)}&limit=3&lang=ru").json()
        urls = [d["images"]["original"]["url"] for d in j.get("data", [])[:3]]
        return ("Нашёл стикеры: " + " ; ".join(urls)) if urls else f"Стикеров не нашёл. Эмодзи: {em}."
    except Exception:  # noqa: BLE001
        return f"Giphy не отвечает. Эмодзи: {em}."


# ---------- 929 свечи ----------
INTERVALS = {"1м": "1m", "1 минут": "1m", "минут": "1m", "15м": "15m", "15 минут": "15m", "1ч": "1h", "час": "1h"}
COINS = {"биткоин": "BTCUSDT", "биткойн": "BTCUSDT", "btc": "BTCUSDT", "эфир": "ETHUSDT", "eth": "ETHUSDT", "солан": "SOLUSDT",
         "sol": "SOLUSDT", "тон": "TONUSDT", "ton": "TONUSDT", "bnb": "BNBUSDT", "xrp": "XRPUSDT"}


def candles(coin: str, interval: str, n: int = 8) -> str:
    sym = next((v for k, v in COINS.items() if k in coin.lower()), None)
    if not sym:
        return "Знаю BTC, ETH, SOL, TON, BNB, XRP: скажите, например, «свечи биткоина 15 минут»."
    rows = None
    for host in ("https://api.binance.com", "https://data-api.binance.vision"):
        try:
            rows = U.get(f"{host}/api/v3/klines?symbol={sym}&interval={interval}&limit={n}").json()
            break
        except Exception:  # noqa: BLE001
            continue
    if not rows or not isinstance(rows, list):
        return "Binance сейчас не отвечает. Попробуйте позже."
    cs = [(float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])) for r in rows]
    ch = (cs[-1][3] - cs[0][0]) / cs[0][0] * 100
    last = cs[-1]
    body = "; ".join(f"{'+' if c[3] >= c[0] else '−'}{abs(c[3] - c[0]) / c[0] * 100:.2f}%" for c in cs[-5:])
    return (f"{sym[:-4]} свечи {interval}, последние {len(cs)}: от {cs[0][0]:,.2f} до {last[3]:,.2f} ({ch:+.2f}%), "
            f"максимум {max(c[1] for c in cs):,.2f}, минимум {min(c[2] for c in cs):,.2f}. Последние пять: {body}. "
            "Это справка, не совет и не сделка.").replace(",", " ")


# ---------- 930 солнечные панели ----------
TARIFF = 1000.0   # сум за кВт·ч, примерно: поправьте при необходимости


def solar(kw: float, place: str) -> str:
    c = U.city(place) or U.CITIES["ташкент"]
    name = c[3]
    try:
        j = U.get(f"https://re.jrc.ec.europa.eu/api/v5_2/PVcalc?lat={c[0]}&lon={c[1]}&peakpower={kw}&loss=14&angle=35&aspect=0&outputformat=json",
                  timeout=15).json()
        t = j["outputs"]["totals"]["fixed"]
        year = float(t["E_y"])
        months = [float(m["E_m"]) for m in j["outputs"]["monthly"]["fixed"]]
    except Exception:  # noqa: BLE001
        return "Расчёт PVGIS сейчас не отвечает. Попробуйте позже."
    return (f"{kw:g} кВт панелей в {name} дадут примерно {year:,.0f} кВт·ч в год (в среднем {year / 12:,.0f} в месяц; "
            f"лето до {max(months):,.0f}, зима около {min(months):,.0f}). По тарифу около {TARIFF:,.0f} сум за кВт·ч это "
            f"{year * TARIFF:,.0f} сум в год. Угол 35°, на юг, потери 14%. Цену установки узнайте у монтажников.").replace(",", " ")


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip()
    low = U.norm(t)
    if not low:
        return None
    m = re.match(r"^(?:найди|поищи|открой)\s+рейсы\s+(?:авиакомпани\w+\s+(.+?)\s+)?из\s+(.+?)\s+(?:в|до)\s+(.+?)(?:\s+на\s+(.+?))?(?:\s+авиакомпани\w+\s+(.+))?$", low)
    if m:
        air = m.group(1) or m.group(5) or ""
        dst = m.group(3)
        date = parse_date(m.group(4) or "") if m.group(4) else None
        if m.group(4) and not date:   # «на 20 декабря» могло быть частью города — пробуем без даты
            dst, date = m.group(3) + " на " + m.group(4), None
        return flight_links(m.group(2), dst, date, air.strip())
    if re.match(r"^(?:какие\s+)?самол[её]ты\s+(?:сейчас\s+)?(?:над\s+(?:головой|нами|ташкентом|городом)|рядом)\??$|^что\s+за\s+самол[её]т\s+над\s+головой\??$", low):
        return planes_overhead()
    m = re.match(r"^(?:статус|где)\s+рейс\w*\s+([a-zа-я0-9]{2}\s?\d{1,4})$|^(?:проверь|отчет\s+по)\s+рейс\w*\s+([a-z0-9]{2}\s?\d{1,4})$", low)
    if m:
        return flight_status((m.group(1) or m.group(2)).upper())
    m = re.match(r"^(?:отследи|отслеживай|где)\s+(?:посылк\w+|трек|груз)\s+([a-z0-9][a-z0-9\s-]{8,30})$", low)
    if m:
        return track_parcel(m.group(1))
    m = re.match(r"^(?:найди|подбери|покажи)\s+(?:стикер\w*|гифк\w*|gif|эмодзи)\s+(?:про\s+|на\s+|для\s+)?(.+)$", low)
    if m:
        return stickers(m.group(1))
    m = re.match(r"^(?:покажи\s+)?свечи\s+(\w+)(?:\s+(?:на\s+)?(1\s*м\w*|1\s*минут\w*|15\s*м\w*|15\s*минут\w*|1\s*ч\w*|час\w*))?$", low)
    if m:
        iv = m.group(2) or "15 минут"
        iv = "1h" if iv.startswith(("1 ч", "1ч", "час")) else "15m" if iv.startswith("15") else "1m"
        return candles(m.group(1), iv)
    m = re.match(r"^оценк\w+\s+солнечн\w+\s+панел\w+\s+(\d+(?:[.,]\d+)?)\s*(?:квт|кв)(?:\s+(?:в|для|на)\s+(.+))?$", low)
    if m:
        return solar(float(m.group(1).replace(",", ".")), m.group(2) or "ташкент")
    return None


def selftest() -> bool:
    os.environ["ALTRON_SELFTEST"] = "1"
    import tempfile
    from pathlib import Path
    old = U.MEMDIR, U.CFGDIR, U.get
    U.MEMDIR, U.CFGDIR = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
    ok = True

    class R:
        def __init__(self, j):
            self._j = j

        def json(self):
            return self._j

    def fake(url, **kw):
        if "opensky" in url:
            return R({"states": [["a", "UZB123 ", "Uzbekistan", 0, 0, 69.3, 41.3, 9000, False, 220, 0, 0, None, 9100, "x"],
                                 ["b", "GND", "X", 0, 0, 69.3, 41.3, 0, True, 0, 0, 0, None, 0, "x"]]})
        if "binance" in url:
            return R([[0, "100", "110", "95", "105", "9"], [0, "105", "112", "100", "108", "9"]])
        if "pvgis" in url or "jrc.ec" in url:
            return R({"outputs": {"totals": {"fixed": {"E_y": 7500}}, "monthly": {"fixed": [{"E_m": 300}, {"E_m": 900}]}}})
        raise ValueError("no")
    U.get = fake

    def chk(c, why=""):
        nonlocal ok
        if not c:
            ok = False
            print("FAIL world", why)
    try:
        chk(command("привет", {}) is None, "foreign")
        chk(command("найди билеты в Стамбул", {}) is None, "web_plus not stolen")
        r = command("найди рейсы из Ташкента в Стамбул на 20 декабря авиакомпания Turkish", {})
        chk(r and "TK" in r and "20.12" in r and "kayak" in r, "flights " + str(r))
        chk("1 самолётов" in command("какие самолёты над головой", {}) or "1 самол" in command("какие самолёты над головой", {}), "planes")
        chk("нужен ключ" in command("статус рейса HY 123", {}), "status")
        chk("нужен ключ" in command("отследи посылку LP123456789CN", {}) and "UPU" in track_parcel("LP123456789CN"), "parcel")
        chk(command("отследи посылку 123", {}) is None or "Не похоже" in (command("отследи посылку 123456789012", {}) or "Не похоже"), "parcel2")
        chk("😀" in command("найди стикер радость", {}) and "giphy.key" in command("найди стикер радость", {}), "sticker")
        r = command("свечи биткоина 15 минут", {})
        chk(r and "BTC" in r and "+" in r, "candles " + str(r))
        r = command("оценка солнечных панелей 5 кВт в Самарканде", {})
        chk(r and "7 500" in r and "Самарканд" in r, "solar " + str(r))
        chk(parse_date("20 декабря", dt.date(2026, 12, 3)) == dt.date(2026, 12, 20), "date")
    finally:
        U.MEMDIR, U.CFGDIR, U.get = old
    return ok

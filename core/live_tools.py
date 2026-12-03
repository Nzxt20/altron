"""Свежие данные в обычном разговоре (как у Jarvis): погода, курсы, новости, поиск.

1) gather(text) — если вопрос явно про свежее (погода, курс, новости, «сегодня», цены…),
   сразу берём данные из интернета и подмешиваем в промпт (build_messages → чат и голос).
2) searching(make, msgs) — мозг сам решает: если ему не хватает данных, он отвечает
   «[[поиск: запрос]]», мы ищем и спрашиваем его ещё раз уже с результатами.
Хозяину больше не надо говорить «найди…».
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import re
from pathlib import Path
import time

import httpx
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

FRESH = re.compile(
    r"погод|havo|ob-?havo|weather|температур|градус|дожд|снег|ветер|"
    r"курс\w*|kurs|доллар|dollar|евро|euro|рубл|сум\b|so'?m\b|биткоин|bitcoin|"
    r"новост|yangilik|news|что нового|что случилось|"
    r"сегодня|завтра|bugun|ertaga|today|tomorrow|сейчас в мире|"
    r"сколько стоит|цен[аы]\s|narx|price|почём|"
    r"кто выиграл|сч[её]т матча|матч|"
    r"последн\w+ верси|вышел ли|вышла ли|релиз|"
    r"найди|узнай|поищи|загугли|в интернете|internetda|toping|top\b", re.I)
# голос: поиск ДО ответа только на явные темы; «сегодня/завтра/топ» без них — мозг сам попросит [[поиск]]
# (замер 01.12: «что мне сегодня сделать вечером» → поиск 10,6 с, хотя он не нужен)
STRONG = re.compile(
    r"погод|havo|ob-?havo|weather|температур|градус|дожд|снег|ветер|"
    r"курс\w*|kurs|доллар|dollar|евро|euro|рубл|сум\b|so'?m\b|биткоин|bitcoin|"
    r"новост|yangilik|news|что нового в мире|сейчас в мире|сколько стоит|цен[аы]\s|narx|price|почём|"
    r"кто выиграл|сч[её]т матча|вышел ли|вышла ли|найди|узнай|поищи|загугли|в интернете|internetda", re.I)
VOICE_CAP = 4.0     # голос: ждать свежие данные не дольше (дальше — ответ без них, данные докэшируются в фоне)
_OAI_OFF = [0.0]    # OpenAI-поиск без денег/лимита — не звать час
WEATHER = re.compile(r"погод|havo|weather|температур|градус|дожд|снег|ветр|ветер|холодно|жарко|зонт", re.I)
NEWS = re.compile(r"новост|yangilik|news|что нового|что случилось", re.I)
# вопросы, где «сегодня/завтра» — про дела, а не про интернет
LOCAL = re.compile(r"напомн|eslat|заметк|календар|выкладк|шортс|ютуб|канал|мак\b|mac\b|батаре|памят", re.I)
MARK = re.compile(r"^\s*\[\[\s*(?:поиск|search|qidir)\s*:\s*(.+?)\s*\]\]", re.I | re.S)
CITIES = {"ташкент": "Tashkent", "самарканд": "Samarkand", "бухар": "Bukhara", "наманган": "Namangan",
          "андижан": "Andijan", "фергана": "Fergana", "москв": "Moscow", "стамбул": "Istanbul",
          "дубай": "Dubai", "toshkent": "Tashkent", "samarqand": "Samarkand", "buxoro": "Bukhara"}
_cache: dict[str, tuple[float, str]] = {}
TTL = 600
RULE = ("Если для ответа нужны свежие данные из интернета (погода, курс, новости, цены, события), а их нет "
        "в разделе «Свежие данные» выше, ответь РОВНО одной строкой «[[поиск: короткий запрос]]» и больше "
        "ничего — я найду и спрошу тебя снова. Никогда не проси хозяина сказать «найди» и не говори, "
        "что не имеешь доступа к интернету. Отвечай на языке вопроса хозяина (вопрос по-узбекски — ответ по-узбекски), "
        "даже если данные выше по-русски.")   # 04.12 night: без мышления Haiku отвечал на узб. погоду по-русски


def _city(text: str) -> str:
    low = text.lower()
    for k, v in CITIES.items():
        if k in low:
            return v
    try:
        import altron as A
        return OWN.city("en")
    except Exception:  # noqa: BLE001
        return "Tashkent"


CITIES.update({"tashkent": "Tashkent", "samarkand": "Samarkand", "buxara": "Bukhara", "bukhara": "Bukhara"})
# 03.12 release: координаты своих городов — без геокодера (−1…4 с); погода по городу кэшируется на 10 мин
COORDS = {"Tashkent": (41.31, 69.28, "Ташкент"), "Samarkand": (39.65, 66.96, "Самарканд"),
          "Bukhara": (39.77, 64.42, "Бухара"), "Namangan": (41.0, 71.67, "Наманган"),
          "Andijan": (40.78, 72.34, "Андижан"), "Fergana": (40.38, 71.79, "Фергана"),
          "Moscow": (55.76, 37.62, "Москва"), "Istanbul": (41.01, 28.98, "Стамбул"), "Dubai": (25.2, 55.27, "Дубай")}
_wcache: dict[str, tuple[float, str]] = {}


def weather(text: str) -> str:
    city = _city(text)
    hit = _wcache.get(city)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:   # 03.12 release: open-meteo первым (wttr.in часто 500 и съедал 2,5 с впустую)
        out = _open_meteo(city)
    except Exception:  # noqa: BLE001
        out = _wttr(city)
    _wcache[city] = (time.time(), out)
    return out


def warm(every: float = 540) -> None:
    """03.12 release: фоновый подогрев погоды родного города и курса — ответ на показе без ожидания сети."""
    import threading

    def loop() -> None:
        while True:
            for job in (lambda: weather(""), lambda: _cache.__setitem__("_rates", (time.time(), rates()))):
                try:
                    job()
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(every)
    threading.Thread(target=loop, daemon=True).start()


def _open_meteo(city: str) -> str:
    g = []
    if city in COORDS:
        g = [{"latitude": COORDS[city][0], "longitude": COORDS[city][1], "name": COORDS[city][2]}]
    for nm in dict.fromkeys([city, city[:-1], city[:-2]]):   # «Самарканде» → «Самарканд»
        if g:
            break
        if len(nm) >= 3:
            g = httpx.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": nm, "count": 1, "language": "ru"},
                          timeout=4).json().get("results") or []
    if not g:
        raise RuntimeError("город не найден")
    lat, lon, name = g[0]["latitude"], g[0]["longitude"], g[0].get("name", city)
    j = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=5, params={
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 3,
        "current": "temperature_2m,apparent_temperature,wind_speed_10m,relative_humidity_2m",
        "daily": "temperature_2m_min,temperature_2m_max,precipitation_probability_max"}).json()
    c, d = j.get("current", {}), j.get("daily", {})
    out = [f"Погода {name} сейчас: {c.get('temperature_2m')}°C (ощущается {c.get('apparent_temperature')}°C), "
           f"ветер {c.get('wind_speed_10m')} км/ч, влажность {c.get('relative_humidity_2m')}%."]
    for i, day in enumerate(d.get("time", [])[:3]):
        out.append(f"{day}: {d['temperature_2m_min'][i]}…{d['temperature_2m_max'][i]}°C, "
                   f"дождь до {d['precipitation_probability_max'][i]}%.")
    return "\n".join(out)


def _wttr(city: str) -> str:
    r = httpx.get(f"https://wttr.in/{city}", params={"format": "j1", "lang": "ru"}, timeout=2.5,
                  headers={"User-Agent": "curl/8"})
    r.raise_for_status()
    j = r.json()
    c = (j.get("current_condition") or [{}])[0]
    desc = ((c.get("lang_ru") or c.get("weatherDesc") or [{}])[0]).get("value", "")
    out = [f"Погода {city} сейчас: {c.get('temp_C')}°C (ощущается {c.get('FeelsLikeC')}°C), {desc}, "
           f"ветер {c.get('windspeedKmph')} км/ч, влажность {c.get('humidity')}%."]
    for d in (j.get("weather") or [])[:3]:
        hours = d.get("hourly") or []
        mid = hours[len(hours) // 2] if hours else {}
        dd = ((mid.get("lang_ru") or mid.get("weatherDesc") or [{}])[0]).get("value", "")
        rain = max((int(h.get("chanceofrain", 0) or 0) for h in hours), default=0)
        out.append(f"{d.get('date')}: {d.get('mintempC')}…{d.get('maxtempC')}°C, {dd}, дождь до {rain}%.")
    return "\n".join(out)


RATES = re.compile(r"курс\w*|kurs|доллар|dollar|евро|euro|рубл|rubl|валют|valyuta|обмен", re.I)
SEARCH_CAP = 25.0   # общий потолок поиска, с
FAST = 3.0          # быстрый круг: RSS + поиск + Википедия параллельно


def rates() -> str:
    hit = _cache.get("_rates")   # 03.12 release: подогрев warm() — курс без ожидания сети
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    j = httpx.get("https://open.er-api.com/v6/latest/USD", timeout=6).json()
    r = j["rates"]
    uzs = r["UZS"]
    return (f"Курсы (open.er-api.com, обновлено {j.get('time_last_update_utc', '')[:16]}): "
            f"1 USD = {uzs:,.0f} сум; 1 EUR = {uzs / r['EUR']:,.0f} сум; 1 RUB = {uzs / r['RUB']:,.1f} сум; "
            f"1 USD = {r['RUB']:.2f} RUB; 1 EUR = {1 / r['EUR']:.3f} USD.").replace(",", " ")


def ddg(query: str, timeout: float = 6) -> str:
    import altron as A
    lines = [f"- {r['title']}: {r['snippet'][:300]} [{r['url']}]" for r in A.web_search(query, 5, timeout)]
    return "\n".join(lines)


UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 Safari/605.1.15"}
NEWSY = re.compile(r"новост|yangilik|news|что нового|что случилось|кто выиграл|сч[её]т|матч|вчера|сегодня|"
                   r"последн|вышел|вышла|релиз|анонс|презентац", re.I)
FILLER = re.compile(r"\b(альтрон|altron|найди|поищи|узнай|загугли|покажи|расскажи|скажи|мне|пожалуйста|"
                    r"последние|свежие|главные|какие|есть|в интернете|internetda|новост\w*|yangilik\w*|news|"
                    r"про|о|об|по|что нового|что случилось|в мире|сегодня|bugun|today|кто выиграл|вчера|сч[её]т)\b", re.I)


def news_rss(query: str, n: int = 6) -> str:
    """Google News RSS по-русски (~1 с): заголовки с датой и источником."""
    import email.utils
    import html
    topic = re.sub(r"\s+", " ", FILLER.sub(" ", query)).strip(" ,.?!")
    if NEWS.search(query) and len(topic) < 3:   # «что нового в мире» — главные новости
        url, params = "https://news.google.com/rss", {}
    else:
        url, params = "https://news.google.com/rss/search", {"q": (topic or query) + " when:7d"}
    params.update(hl="ru", gl="RU", ceid="RU:ru")
    r = httpx.get(url, params=params, timeout=3, follow_redirects=True, headers=UA)
    r.raise_for_status()
    out = []
    for it in re.findall(r"<item>(.*?)</item>", r.text, re.S)[:n * 2]:
        title = html.unescape(re.sub(r"<.*?>", "", (re.search(r"<title>(.*?)</title>", it, re.S) or [""," "])[1]))
        date = (re.search(r"<pubDate>(.*?)</pubDate>", it) or [""," "])[1]
        try:
            d = email.utils.parsedate_to_datetime(date).astimezone()
        except Exception:  # noqa: BLE001
            d = dt.datetime(2000, 1, 1).astimezone()
        out.append((d, f"- {d:%d.%m %H:%M} {title.strip()}"))
    out = [x for _, x in sorted(out, key=lambda z: z[0], reverse=True)[:n]]   # свежие сверху
    return ("Новости (Google News):\n" + "\n".join(out)) if out else ""


def wiki(query: str) -> str:
    """Википедия по-русски (~0,5 с): начало самой подходящей статьи."""
    topic = re.sub(r"\s+", " ", FILLER.sub(" ", query)).strip(" ,.?!") or query
    topic = re.sub(r"^(кто такой|кто такая|что такое)\s+", "", topic, flags=re.I)
    r = httpx.get("https://ru.wikipedia.org/w/api.php", timeout=3, headers=UA,
                  params={"action": "query", "generator": "search", "gsrsearch": topic, "gsrlimit": 1,
                          "prop": "extracts", "exintro": 1, "explaintext": 1, "exchars": 900, "format": "json"})
    if r.status_code != 200 or "application/json" not in r.headers.get("content-type", "") or not r.text.strip():
        return ""
    try:
        data = r.json()
    except Exception:
        return ""
    pages = (data.get("query") or {}).get("pages") or {}
    return "\n".join(f"Википедия «{p.get('title')}»: {p.get('extract', '')}" for p in pages.values() if p.get("extract"))


def openai_search(query: str) -> str:
    """Запасной поиск: OpenAI web_search (платно, копейки; ~10–20 с)."""
    if time.time() < _OAI_OFF[0]:
        return ""
    from pathlib import Path
    key = (Path(str(OWN.api_file('OpenAI', 'api_key.txt')))).read_text().strip()
    r = httpx.post("https://api.openai.com/v1/responses", headers={"Authorization": "Bearer " + key}, timeout=SEARCH_CAP,
                   json={"model": "gpt-5-mini", "tools": [{"type": "web_search"}], "reasoning": {"effort": "low"},
                         "input": f"Найди в интернете актуальные данные и дай 3–6 кратких фактов с датами и цифрами "
                                  f"(без вступления), сегодня {dt.date.today():%d.%m.%Y}: {query}"})
    if r.status_code in (401, 402, 429):
        _OAI_OFF[0] = time.time() + 3600
    r.raise_for_status()
    for o in r.json().get("output", []):
        if o.get("type") == "message":
            return "".join(c.get("text", "") for c in o.get("content", []))[:2500]
    return ""


def claude_search(query: str) -> str:
    """02.12: быстрый запасной поиск (~5 с) — Claude Haiku с web_search; бесплатные поисковики режут повторы."""
    return claude_search_full(query)[0]


def claude_search_full(query: str) -> tuple[str, list[str]]:
    """03.12 release: то же + ссылки найденных страниц (для «найди …», когда ddgs молчит)."""
    import glob
    try:
        key = Path(glob.glob(f"{OWN.api_dir()}/Anthropic/*")[0]).read_text().strip()
        r = httpx.post("https://api.anthropic.com/v1/messages", timeout=15,
                       headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                       json={"model": "claude-haiku-5-5", "max_tokens": 1500,
                             "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 1}],
                             "messages": [{"role": "user", "content": f"Найди в интернете свежие факты: {query}. "
                                           "Ответ 3–6 строк фактов с источниками, без воды."}]})
        if r.status_code != 200:
            _log("live_error", source="claude_search", error=f"HTTP {r.status_code}")
            return "", []
        blocks = r.json().get("content", [])
        urls: list[str] = []
        for b in blocks:
            if b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list):
                urls += [x.get("url", "") for x in b["content"] if x.get("url")]
            for c in b.get("citations") or []:
                if c.get("url"):
                    urls.append(c["url"])
        urls = list(dict.fromkeys(urls))
        return "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip(), urls
    except Exception as e:  # noqa: BLE001
        _log("live_error", source="claude_search", error=(str(e) or repr(e))[:150])
        return "", []


def lookup(query: str, timeout: float = SEARCH_CAP, cap: float | None = None) -> str:
    """Погода/курсы/поиск с кэшем на 10 минут и потолком по времени.
    cap — сколько ждать здесь (голос); поиск при этом доходит в фоне и кладёт ответ в кэш."""
    key = query.lower().strip()
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]

    def work() -> str:
        if WEATHER.search(query):
            try:
                return weather(query)
            except Exception:  # noqa: BLE001 — wttr лежит: обычный поиск
                pass
        if RATES.search(query):
            try:
                return rates()
            except Exception:  # noqa: BLE001
                pass
        # параллельно: новости (RSS) + поиск + Википедия; ждём не дольше FAST с (цель — ответ ≤3 с)
        ex2 = cf.ThreadPoolExecutor(3)
        jobs = {"news": ex2.submit(news_rss, query)} if NEWSY.search(query) else {}
        jobs["web"] = ex2.submit(ddg, query, FAST)
        jobs["wiki"] = ex2.submit(wiki, query)
        got: dict[str, str] = {}
        end, left = time.time() + FAST, set(jobs.values())
        while left and time.time() < end:
            done, left = cf.wait(left, timeout=end - time.time(), return_when=cf.FIRST_COMPLETED)
            for f in done:
                name = next(k for k, v in jobs.items() if v is f)
                try:
                    got[name] = f.result() or ""
                except Exception as e:  # noqa: BLE001
                    _log("live_error", source=name, error=(str(e) or repr(e))[:150])
            if got.get("news") or got.get("web"):   # главное есть — остальное ждём не дольше 0,3 с
                end = min(end, time.time() + 0.3)
        ex2.shutdown(wait=False)
        wk = got.get("wiki", "")
        if got.get("news") or got.get("web"):   # Википедия — только к вопросам «кто/что такое», иначе шум
            wk = wk if re.search(r"кто так|что так|кто он|кто она|биограф|история", query, re.I) else ""
        txt = "\n".join(x for x in (got.get("news"), got.get("web"), wk) if x)
        if not txt:   # всё молчит — обычный поиск ещё раз подольше, потом платный OpenAI (если есть баланс)
            # 02.12: первый поиск ещё идёт — ждём его И параллельно платный OpenAI-поиск; берём первый непустой
            ex3 = cf.ThreadPoolExecutor(2)
            race = [jobs["web"], ex3.submit(claude_search, query), ex3.submit(openai_search, query)]
            txt, left = "", set(race)
            while left and not txt:
                done, left = cf.wait(left, timeout=SEARCH_CAP, return_when=cf.FIRST_COMPLETED)
                if not done:
                    break
                for f in done:
                    try:
                        txt = txt or (f.result() or "")
                    except Exception:  # noqa: BLE001
                        pass
            ex3.shutdown(wait=False)
        if txt:
            _cache[key] = (time.time(), txt)
        return txt
    ex = cf.ThreadPoolExecutor(1)
    try:
        txt = ex.submit(work).result(timeout=cap if cap else timeout + 8)
    except Exception as e:  # noqa: BLE001
        _log("live_error", query=query[:100], error=(str(e) or repr(e))[:200])   # 04.12 night: пустой текст ошибки
        txt = ""
    finally:
        ex.shutdown(wait=False)
    if txt:
        _cache[key] = (time.time(), txt)
    return txt


def needs(text: str) -> bool:
    t = text.strip()
    if re.match(r"^\W*(альтрон\W*)?(переведи|перевод\w*|как\s+по-?\s?(узбекски|русски|английски)|tarjima|tarjimа)", t, re.I):
        return False   # 03.12 release: «переведи: men bugun juda charchadim» — «bugun» запускал поиск в интернете (13 с)
    if CLOCK.search(t):   # 03.12 release: «какое сегодня число / который час» — дата есть в системной строке, поиск 3+ с не нужен
        return False
    if not STRONG.search(t) and PERSONAL.search(t):   # 03.12 brain: «мне сегодня грустно» — не новости и не Википедия (+0,8 с)
        return False
    return bool(t) and len(t) < 300 and bool(FRESH.search(t)) and not LOCAL.search(t)


PERSONAL = re.compile(r"(^|\s)(мне|меня|я|мой|моя|мои|у меня|men|meni|menga|i|i'm|me|my)(\s|$|[,.!?])", re.I)


CLOCK = re.compile(r"^\W*(альтрон\W*)?(а\s+)?(какое\s+(сегодня\s+)?число|какой\s+(сегодня\s+)?день(\s+недели)?|"
                   r"какая\s+(сегодня\s+)?дата|который\s+час|сколько\s+(сейчас\s+)?времени|bugun\s+necha|soat\s+necha)"
                   r"(\s+сегодня|\s+сейчас)?\W*$", re.I)


def block(query: str, data: str) -> str:
    return (f"Свежие данные из интернета ({dt.datetime.now():%d.%m.%Y %H:%M}, запрос «{query}»). "
            f"Отвечай по ним коротко, своими словами, без списка ссылок:\n{_wrap(data)}")


def _wrap(data: str) -> str:
    """02.12 jarvis-security: чужой текст — в границы со случайным id + метка хода (действия только после «да»)."""
    try:
        import security
        return security.wrap_external(data, "web")
    except Exception:  # noqa: BLE001
        return data


def gather(text: str, voice: bool = False) -> str:
    """Для build_messages: системная вставка со свежими данными или ''.
    voice=True: только явные темы (STRONG) и не дольше VOICE_CAP секунд."""
    if not needs(text) or (voice and not STRONG.search(text)):
        return ""
    q = re.sub(r"^(альтрон|altron)[,\s]*", "", text.strip(), flags=re.I)
    data = lookup(q, cap=VOICE_CAP if voice else None)
    if data:
        _log("live_lookup", query=q[:100], chars=len(data))
    return block(q, data) if data else ""


def searching(make, msgs: list[dict]):
    """Обёртка потока ответа: если мозг попросил «[[поиск: …]]» — ищем и задаём вопрос ещё раз.
    make(msgs) → генератор кусочков текста."""
    head, it = "", make(msgs)
    for d in it:
        head += d
        s = head.lstrip()
        if not s:
            continue
        if not s.startswith("[") or (len(s) >= 2 and not s.startswith("[[")):   # обычный ответ — сразу дальше
            yield head
            yield from it
            return
        if "]]" in s or len(s) > 200:
            break
    m = MARK.match(head)
    if not m:
        if head.strip():
            yield head
        return
    q = m.group(1).strip()[:150]
    data = lookup(q, cap=12)   # 02.12: голос не молчит >12 с (было до 33 с); поиск дойдёт в фоне в кэш
    _log("live_self_search", query=q, chars=len(data))
    note = block(q, data) if data else f"Поиск «{q}» ничего не дал — честно скажи, что не нашёл свежих данных."
    again = msgs[:-1] + [{"role": "system", "content": note + " Больше не проси поиск."}] + msgs[-1:]
    tail = ""
    for d in make(again):
        tail += d
        if MARK.match(tail):   # второй раз поиск не даём
            continue
        yield d


def _log(ev: str, **kw) -> None:
    try:
        import altron as A
        A.log(ev, **kw)
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    import sys
    q = " ".join(sys.argv[1:]) or "погода в Ташкенте"
    t0 = time.time()
    print(gather(q) or "(не нужно)", f"\n[{time.time() - t0:.1f} с]")

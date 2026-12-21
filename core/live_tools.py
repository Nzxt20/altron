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
import os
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
        "даже если данные выше по-русски. Цифры погоды, курсов и цен называй ТОЛЬКО из раздела «Свежие данные»; нет их — "
        "попроси поиск, а не угадывай. Имя или название из речи бывает искажено распознаванием (Beeswark — Бисмарк, "
        "Тирпитс — Тирпиц, Мир Тимур — Амир Темур): если оно похоже на известное по звучанию и по смыслу вопроса — ответь "
        "про известное, начав «Если ты про …, то …»; если похожего известного нет — ответь «[[поиск: слово как услышал + "
        "о чём вопрос]]», а не «не знаю». Отказ «не нашёл» — только после поиска. Не придумывай рассказ, биографию или перевод. "
        "Про малоизвестного человека, место или событие, о которых нет данных выше и ты не уверен на 100%, — "
        "не придумывай должности, даты и факты: ответь «[[поиск: имя]]».")   # 21.12 r3 #110: qwen3:8b — выдумка имён 3/10 → 0/10   # 21.12 audit #110; 04.12 night: без мышления Haiku отвечал на узб. погоду по-русски


def _city(text: str) -> str:
    low = text.lower()
    for k, v in CITIES.items():
        if re.search(r"\b" + k + r"\w{0,3}\b", low):   # 21.12 audit #125: «бухаресте» — не Бухара
            return v
    # 21.12: незнакомый город («погода в Лондоне») — берём его имя для геокодера, а не свой город
    # (раньше мозгу уходила погода Ташкента, и он выдавал её за лондонскую)
    m = re.search(r"(?:погод\w*|градус\w*|температур\w*)\s+(?:сейчас\s+|сегодня\s+|завтра\s+)?(?:в|во)\s+(?:город[еа]?\s+)?([а-яёa-z][а-яёa-z-]{2,})", low)
    if m and not re.match(r"(том\b|тот\b|той\b|город|ближайш|течени|улиц|данн|этот|это|наш|мо[её]м|цельси|сегодня|завтра|послезавтра|сейчас|выходн|"
                          r"суббот|воскресень|понедельник|вторник|сред|четверг|пятниц|январ|феврал|март|апрел|ма[йе]|июн|июл|август|"
                          r"сентябр|октябр|ноябр|декабр)", m.group(1)):
        return m.group(1).capitalize()
    # 21.12 nb5: узбекское «Londonda / Xivada ob-havo» — город в падеже -da/-dagi → геокодер, а не свой город
    m = re.search(r"\b([a-z][a-z'ʻ‘’]{2,})(?:dagi|da)\b", low)
    if m and re.search(r"havo|ҳаво|хаво", low) and not re.match(
            r"(hozir|bugun|ertaga|indin|kech|ertalab|kunduz|tong|tun|kun|hafta|yil|shahar|qayer|mana|bu\b)", m.group(1)):
        return m.group(1).capitalize()
    try:
        import altron as A
        return OWN.city("en")
    except Exception:  # noqa: BLE001
        return "Tashkent"


CITIES.update({"tashkent": "Tashkent", "samarkand": "Samarkand", "buxara": "Bukhara", "bukhara": "Bukhara"})
# 21.12 nb5: падежи («в Фергане», «в Дубае») и узбекская латиница («Namanganda», «Farg'onada», «Moskvada»)
CITIES.update({"ферган": "Fergana", "дубае": "Dubai", "namangan": "Namangan", "andijon": "Andijan", "farg'on": "Fergana",
               "fargʻon": "Fergana", "farg‘on": "Fergana", "farg’on": "Fergana", "fargon": "Fergana", "fergana": "Fergana",
               "moskva": "Moscow", "istanbul": "Istanbul", "dubay": "Dubai", "dubai": "Dubai"})
# 03.12 release: координаты своих городов — без геокодера (−1…4 с); погода по городу кэшируется на 10 мин
COORDS = {"Tashkent": (41.31, 69.28, "Ташкент"), "Samarkand": (39.65, 66.96, "Самарканд"),
          "Bukhara": (39.77, 64.42, "Бухара"), "Namangan": (41.0, 71.67, "Наманган"),
          "Andijan": (40.78, 72.34, "Андижан"), "Fergana": (40.38, 71.79, "Фергана"),
          "Moscow": (55.76, 37.62, "Москва"), "Istanbul": (41.01, 28.98, "Стамбул"), "Dubai": (25.2, 55.27, "Дубай")}
_wcache: dict[str, tuple[float, str]] = {}
_asked: dict[str, float] = {}


def weather(text: str) -> str:
    city = _city(text)
    _asked[city] = time.time()   # 21.12 r3-bugs: города, о которых спрашивали, warm() держит тёплыми сутки
    hit = _wcache.get(city)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:   # 03.12 release: open-meteo первым (wttr.in часто 500 и съедал 2,5 с впустую)
        out = _open_meteo(city)
    except Exception:  # noqa: BLE001
        out = _wttr(city)
    _wcache[city] = (time.time(), out)
    return out


WX_Q = re.compile(r"(погод\w*|(?:будет|пойд[её]т)\s+(?:ли\s+)?(сегодня\s+|завтра\s+)?(дожд|снег)\w*|(ид[её]т|пойд[её]т)\s+ли\s+(дожд|снег)\w*"
                  r"|(нужен|брать|взять)\s+ли\s+зонт\w*|какая\s+(сейчас\s+)?влажност\w*|как\w*\s+(сейчас\s+)?ветер\b|ветрено"   # 21.12 r3-bugs
                  r"|сколько\s+градус\w*|температур\w*|холодно|жарко|тепло\s+ли|ob[\s-]?havo|havo\s+qanday|об[\s-]?ҳаво|об[\s-]?хаво)", re.I)
WX_FAR = re.compile(r"(на\s+\d+\s+дн|недел|выходн|суббот|воскресень|понедельник|вторник|\bсред[ауы]\b|четверг|пятниц|через\s+\w+\s+д|месяц|вчера|прошл|"
                    r"hafta|oy\b)", re.I)
WX_LOC = {"Ташкент": "В Ташкенте", "Самарканд": "В Самарканде", "Бухара": "В Бухаре", "Наманган": "В Намангане",
          "Андижан": "В Андижане", "Фергана": "В Фергане", "Москва": "В Москве", "Стамбул": "В Стамбуле", "Дубай": "В Дубае"}


def _deg(x: float) -> str:
    n = round(float(x))
    return "ноль" if n == 0 else (f"минус {abs(n)}" if n < 0 else f"плюс {n}")


WX_UZ = {"Ташкент": "Toshkentda", "Самарканд": "Samarqandda", "Бухара": "Buxoroda", "Наманган": "Namanganda",
         "Андижан": "Andijonda", "Фергана": "Farg'onada", "Москва": "Moskvada", "Стамбул": "Istanbulda", "Дубай": "Dubayda"}


def _wx_uz(name: str, m, days: list, low: str) -> str:
    """Тот же ответ о погоде по-узбекски (латиница)."""
    def deg(x) -> str:
        n = round(float(x))
        return "nol" if n == 0 else (f"minus {abs(n)}" if n < 0 else f"{n}")

    def rain(pct: str) -> str:
        n = int(pct)
        return "yog'ingarchilik kutilmaydi" if n < 20 else ("yog'ingarchilik bo'lishi mumkin" if n < 60 else "yog'ingarchilik ehtimoli katta")
    where = WX_UZ.get(name, name + ":")
    for i, pat, word in ((2, r"indinga|послезавтра", "indinga"), (1, r"ertaga|завтра", "ertaga")):
        if re.search(pat, low) and len(days) > i:
            lo, hi, pr = days[i]
            return f"{where} {word} {deg(lo)} dan {deg(hi)} darajagacha, {rain(pr)}."
    now, feel = float(m.group(1)), float(m.group(2))
    out = f"{where} hozir {deg(now)} daraja"
    if abs(round(now) - round(feel)) >= 2:
        out += f", {deg(feel)} darajadek seziladi"
    lo, hi, pr = days[0]
    return f"{out}. Bugun {deg(lo)} dan {deg(hi)} darajagacha, {rain(pr)}."


def weather_say(text: str, uz: bool = False) -> str | None:
    """21.12: прямой ответ о погоде из данных open-meteo, без мозга — он иногда игнорировал точные цифры
    («в Бухаре плюс два», а было −5,5) или вместо ответа просил поиск. Только известные города (COORDS) и свой город,
    только сейчас / сегодня / завтра / послезавтра. Иначе None — пусть отвечает мозг."""
    low = (text or "").lower()
    if os.environ.get("ALTRON_SELFTEST") or not WX_Q.search(low) or len(low.split()) > 10:
        return None
    if WX_FAR.search(low) and re.search(r"вчера|прошл|позавчера|kecha|o'?tgan", low):
        return "Прошедшую погоду не смотрю — только сейчас и прогноз на 7 дней вперёд."
    if re.search(r"процессор|\bcpu\b|видеокарт|\bgpu\b|\bмак\w*|компьютер|ноутбук|батаре|аккумулятор|диск\w*|двигател|у\s+(меня|него|не[её]|ребёнк|ребенк|сына|дочк|мамы|папы)\b|тела\b|воды\b|в\s+комнате|в\s+доме|дома\b|духовк|холодильник|морозилк|чайник", low):
        return None   # 21.12: «температура процессора / у меня температура / в комнате» — не погода
    # 21.12 N132: «температура/градусы/холодно/жарко» — погода, только если есть признак погоды (улица, когда, город)
    # или фраза голая («какая температура», «холодно?»). «Температура кипения молока», «градусов у водки» — к мозгу.
    if not re.search(r"погод|дожд|снег|зонт|ветер|ветрен|влажност|ob[\s-]?havo|havo|об[\s-]?[хҳ]аво", low):
        if re.search(r"плавлени|кипени|замерзани|горени|\bу\s+(?!нас\b)\w+|при\s+как\w+|печь|запека|жар[иь]|вар[иь]|стира|глад|нормальн\w*\s+температур|градус\w*\s+(у|в)\s+(водк|вин|пив|коньяк|спирт|чай|коф)|солнц|звезд|планет|космос|ядр|лав|что\s+делать|как\s+согреть|если\b", low):
            return None
        ctx = re.search(r"на\s+улиц|за\s+окн|сегодня|завтра|послезавтра|сейчас|утром|днём|днем|вечером|ночью|на\s+дворе|bugun|ertaga|hozir", low) \
            or any(k in low for k in CITIES) or re.search(r"\b(?:в|во)\s+[а-яё-]{4,}", low)
        bare = len(re.findall(r"[а-яёa-z]+", low)) <= 3
        if not ctx and not bare:
            return None
    if re.search(r"фаренгейт|кельвин|\d\s*(градус\w*\s+)?цельси|цельси\w*\s+(в|это)\b|перевед|конверт", low):
        return None   # 21.12 r3-bugs: «сколько градусов фаренгейта 30 цельсия» — пересчёт, а не погода
    city = _city(low)
    if city not in COORDS:   # 21.12 стенд: незнакомый город — геокодер; нет такого — честно (было: мозг, 8–138 с)
        if uz:
            return None   # узбекский ответ знает только свои города (WX_UZ) — чужой город к мозгу, как раньше
        try:
            hit = _wcache.get(city)
            if hit and time.time() - hit[0] < TTL:
                raw = hit[1]
            else:
                raw = _open_meteo(city)
                _wcache[city] = (time.time(), raw)
        except RuntimeError:
            return f"Не нашёл город «{city}». Скажите, где это, или другой город."
        except httpx.TransportError:   # нет связи ≠ нет города
            return "Не могу проверить погоду: нет связи. Спросите чуть позже."
        except Exception:  # noqa: BLE001
            return None
    else:
        raw = None
    warm()
    try:
        raw = raw or weather(low)
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"сейчас:\s*(-?[\d.]+)°C\s*\(ощущается\s*(-?[\d.]+)°C\)(?:.*?ветер\s*([\d.]+))?", raw)
    dated = re.findall(r"^(\d{4}-\d\d-\d\d):\s*(-?[\d.]+)…(-?[\d.]+)°C, дождь до (\d+)%(?:, код (\d+))?", raw, re.M)
    days = [x[1:4] for x in dated]
    codes = [int(x[4]) if x[4] else None for x in dated]   # 21.12: снег — по коду open-meteo (71–77, 85–86)
    if not m or not days:
        return None
    if uz:
        try:
            import humanize
            return humanize.ready(_wx_uz(COORDS[city][2], m, days, low))
        except Exception:  # noqa: BLE001
            return _wx_uz(COORDS[city][2], m, days, low)
    _nm = COORDS[city][2] if city in COORDS else (re.search(r"Погода (.+?) сейчас", raw) or [None, city])[1]
    where = WX_LOC.get(_nm, _nm + ":")

    _SNOW = set(range(71, 78)) | {85, 86}

    def snowy(code, hi) -> bool:   # 21.12: код open-meteo первым; без кода (wttr) — по максимуму ниже +1
        return code in _SNOW if code is not None else (hi is not None and float(hi) < 1)

    def rain(pct: str, hi=None, code=None) -> str:
        n = int(pct)
        if n >= 20 and snowy(code, hi):   # снег, а не «дождь/зонт»
            return "возможен снег" if n < 60 else f"скорее всего снег, вероятность {n} процентов"
        w = "процент" if n % 10 == 1 and n % 100 != 11 else "процента" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "процентов"
        return "без осадков" if n < 20 else ("возможны осадки" if n < 60 else f"скорее всего осадки, вероятность {n} {w}")

    def day(i: int, word: str) -> str:
        lo, hi, pr = days[i]
        sn = snowy(codes[i], hi)
        import humanize
        um = ""
        if re.search(r"зонт", low):   # 21.12 стенд: «нужен ли зонт завтра» — сначала ответ на сам вопрос
            um = "Зонт можно не брать. " if int(pr) < 20 else "Скорее снег, чем дождь — зонт не нужен, лучше тёплая одежда. " if sn else \
                 "Зонт лучше взять. " if int(pr) >= 50 else "Зонт на всякий случай возьми. "
        return humanize.ready(f"{um}{where} {word} от {_deg(lo)} до {_deg(hi)}, {rain(pr, hi, codes[i])}.".replace("до ноль", "до нуля").replace("от ноль", "от нуля"))
    if WX_FAR.search(low):   # 21.12 стенд: выходные / день недели / «через N дней» — из 7-дневного прогноза, дальше — честно
        import datetime as _dt
        ds = [_dt.date.fromisoformat(x[0]) for x in dated]
        _WD = ["понедельник", "вторник", "сред", "четверг", "пятниц", "суббот", "воскресень"]
        _WN = ["в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу", "в воскресенье"]
        mn = re.search(r"через\s+(\d+)\s+дн", low)
        if re.search(r"выходн|dam\s+olish", low):
            idx = [i for i, d in enumerate(ds) if d.weekday() >= 5][:2]
            if idx:
                lo_, hi_ = min(float(days[i][0]) for i in idx), max(float(days[i][1]) for i in idx)
                pr_ = max(int(days[i][2]) for i in idx)
                import humanize
                return humanize.ready(f"{where} на выходных от {_deg(lo_)} до {_deg(hi_)}, {rain(str(pr_), hi_, next((codes[i] for i in idx if codes[i] in _SNOW), codes[idx[0]]))}."
                                      .replace("до ноль", "до нуля").replace("от ноль", "от нуля"))
        wd = next((k for k, w in enumerate(_WD) if w in low), None)
        if wd is not None:
            i = next((i for i, d in enumerate(ds) if d.weekday() == wd and i > 0), None)
            if i is not None:
                return day(i, _WN[wd])
        if mn and int(mn.group(1)) < len(days):
            return day(int(mn.group(1)), f"через {mn.group(1)} дн.")
        rng = f"от {_deg(min(float(x[0]) for x in days))} до {_deg(max(float(x[1]) for x in days))}"
        return (f"Подробный прогноз у меня только на {len(days)} дней вперёд. {where} за эти дни {rng}.").replace("до ноль", "до нуля").replace("от ноль", "от нуля")
    if re.search(r"послезавтра|indinga", low) and len(days) > 2:
        return day(2, "послезавтра")
    if re.search(r"завтра|ertaga", low) and len(days) > 1:
        return day(1, "завтра")
    now, feel = float(m.group(1)), float(m.group(2))
    out = f"{where} сейчас {_deg(now)}"
    if abs(round(now) - round(feel)) >= 2:
        out += f", ощущается как {_deg(feel)}"
    lo, hi, pr = days[0]
    # 21.12 r3-bugs: «какая влажность», «какой ветер», «нужен ли зонт» — сначала ответ на сам вопрос
    hum = re.search(r"влажность\s*([\d.]+)", raw)
    wind = m.group(3)
    if re.search(r"влажн", low) and hum:
        n = round(float(hum.group(1)))
        out = f"Влажность {n} {'процент' if n % 10 == 1 and n % 100 != 11 else 'процента' if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else 'процентов'}. " + out
    elif re.search(r"ветер|ветрен", low) and wind:
        ms = round(float(wind) / 3.6)
        out = (f"Ветер {ms} {'метр' if ms % 10 == 1 and ms % 100 != 11 else 'метра' if ms % 10 in (2, 3, 4) and ms % 100 not in (12, 13, 14) else 'метров'} "
               f"в секунду{', слабый' if ms <= 3 else ', сильный' if ms >= 10 else ''}. ") + out
    elif re.search(r"дожд", low) and not re.search(r"завтра|послезавтра", low):   # 21.12: «будет дождь вечером?» — прямо
        out = ("Дождя не будет, скорее снег. " if int(pr) >= 20 and snowy(codes[0], hi) else "Дождь возможен. " if int(pr) >= 20
               else "Дождя не ожидается. ") + out
    elif re.search(r"зонт", low):
        out = ("Зонт лучше взять. " if int(pr) >= 50 else "Зонт можно не брать. " if int(pr) < 20 else "Зонт на всякий случай возьми. ") + out
    import humanize   # 21.12 r3-bugs: фраза уже живая — без пересказа мозгом (было +1,1 с)
    return humanize.ready(f"{out}. Сегодня от {_deg(lo)} до {_deg(hi)}, {rain(pr, hi, codes[0])}.".replace("до ноль", "до нуля").replace("от ноль", "от нуля"))


IP_Q = re.compile(r"(?:какой|мой|у\s+меня|внешн\w*|узнай|скажи|покажи)\b.{0,20}\b(?:айпи|ай\s*пи|ip)\b"
                  r"|\b(?:айпи|ай\s*пи|ip)(?:[\s-]*адрес\w*)?\s+(?:у\s+меня|мой|какой)\b", re.I)


SUN_Q = re.compile(r"(во\s+сколько|когда|в\s+котором\s+часу|время)\s+(сегодня\s+|завтра\s+)?(будет\s+)?"
                   r"(восход|закат|рассвет|стемнеет|темнеет|светает|рассветает)|^(восход|закат|рассвет)\w*(\s+(сегодня|завтра))?$", re.I)
_SUN: dict[str, dict] = {}


_SUN_TAIL = {"сегодня", "завтра", "послезавтра", "солнца", "будет", "наступит", "здесь", "тут", "у", "нас", "по", "местному",
             "времени", "примерно", "точно"}


def _sun_about_sky(low: str) -> bool:
    """21.12 nb #142: «когда закат римской империи / рассвет русской литературы» — не про солнце (хвост — не время/город)."""
    m = SUN_Q.search(low)
    if not m:
        return False
    tail = re.sub(r"^\w*", "", low[m.end():]).split()
    i = 0
    while i < len(tail):
        if tail[i] in _SUN_TAIL:
            i += 1
        elif tail[i] in ("в", "во") and i + 1 < len(tail):   # «в самарканде» — город
            i += 2
        else:
            return False
    return True


def sun_say(text: str) -> str | None:
    """21.12 r3-bugs: «во сколько закат» уходил в беседу (мозг без данных). Восход/закат из open-meteo, кэш на день."""
    low = (text or "").lower().strip(" ?!.")
    if os.environ.get("ALTRON_SELFTEST") or not SUN_Q.search(low) or len(low.split()) > 9 or re.search(r"фильм|песн|книг|игр", low):
        return None
    if not _sun_about_sky(low):
        return None
    city = _city(low)
    if city not in COORDS:
        return None
    lat, lon, name = COORDS[city]
    key = f"{city}_{time.strftime('%Y-%m-%d')}"
    d = _SUN.get(key)
    if not d:
        try:
            d = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=4, params={
                "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 2,
                "daily": "sunrise,sunset"}).json()["daily"]
        except Exception:  # noqa: BLE001
            return None
        _SUN[key] = d
    i = 1 if "завтра" in low else 0
    rise, sset = d["sunrise"][i][-5:], d["sunset"][i][-5:]
    when = "Завтра" if i else "Сегодня"
    if re.search(r"восход|рассвет|светает", low) and not re.search(r"закат|темнеет", low):
        return f"{when} рассвет в {rise} ({name})."
    return f"{when} закат в {sset}, рассвет в {rise} ({name})."


def my_ip(fresh: bool = False) -> str | None:
    """21.12 r3-bugs: «какой у меня айпи» — было 4,6–8,3 с (два сайта по очереди, по 6 с) и раз отказ мозга.
    Теперь: кэш 10 мин, оба сайта сразу, ждём ≤2 с. Нет ответа — None (пусть идёт обычным путём)."""
    hit = _cache.get("_ip")
    if hit and not fresh and time.time() - hit[0] < 600:
        return hit[1]
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def get(u: str) -> str:
        t = httpx.get(u, timeout=httpx.Timeout(2.0, connect=1.5)).text.strip()
        if not re.fullmatch(r"[0-9a-fA-F:.]{7,45}", t):
            raise ValueError("не IP")
        return t
    ex = ThreadPoolExecutor(2)
    try:
        for f in as_completed([ex.submit(get, u) for u in ("https://api.ipify.org", "https://ifconfig.me/ip")], timeout=2.2):
            try:
                ip = f.result()
                _cache["_ip"] = (time.time(), ip)
                return ip
            except Exception:  # noqa: BLE001
                continue
    except Exception:  # noqa: BLE001 — таймаут обоих
        pass
    finally:
        ex.shutdown(wait=False)
    return hit[1] if hit and time.time() - hit[0] < 3600 else None


def _ip_mine(text: str) -> bool:
    """21.12 nb #142: внешний IP — только про свой («мой/у меня/внешний/наш» или просто «какой ip»), не «ip у принтера»,
    не «что такое ip»."""
    low = (text or "").lower().strip(" ?!.")
    low = re.sub(r"^альтрон[,!.\s]*", "", low)
    if re.search(r"что\s+(такое|значит|означает)|зачем|почему|как\s+(узнать|найти|поменять|сменить|скрыть)", low):
        return False
    if re.search(r"\bу\s+(?!меня\b|нас\b)\w+", low):
        return False
    if re.search(r"\bмой\b|\bу\s+меня\b|внешн|\bнаш\w*", low):
        return True
    return bool(re.fullmatch(r"(?:какой|узнай|скажи|покажи)(?:\s+мне)?\s+(?:айпи|ай\s*пи|ip)(?:[\s-]*адрес\w*)?(?:\s+сейчас)?", low))


def ip_say(text: str) -> str | None:
    if os.environ.get("ALTRON_SELFTEST") or not IP_Q.search(text or "") or len((text or "").split()) > 8:
        return None
    if re.search(r"локальн|внутренн|роутер|сервер|сайт|домен", text, re.I) or not _ip_mine(text):
        return None
    warm()   # окно чата — свой процесс: подогрев стартует при первом таком вопросе
    ip = my_ip()
    return f"Твой внешний IP: {ip}." if ip else None


def warm(every: float = 540) -> None:
    """03.12 release: фоновый подогрев погоды родного города и курса — ответ на показе без ожидания сети.
    21.12 r3-bugs: один раз на процесс (слух, окно чата) — повторный вызов ничего не делает."""
    import threading
    if _cache.get("_warm_on") or os.environ.get("ALTRON_SELFTEST") or os.environ.get("ALTRON_BENCH"):
        return
    _cache["_warm_on"] = (time.time(), True)

    def loop() -> None:
        while True:
            def usd() -> None:   # 21.12 r3-bugs: «курс доллара» отвечает life._fetch_ccy — его кэш тоже держим тёплым
                import life
                life._CCY_CACHE.pop("USD", None)
                life._fetch_ccy("USD")
            def cities() -> None:   # 21.12 r3-bugs: «погода в Самарканде» — 1,3 с, если город не родной; теперь из кэша
                for c, t in list(_asked.items()):
                    if time.time() - t < 86400:
                        _wcache.pop(c, None)
                        weather(f"погода в {c}")   # так _city узнаёт и незнакомый город
                        _asked[c] = t      # подогрев не продлевает «спрашивали»
            for job in (lambda: weather(""), lambda: _cache.__setitem__("_rates", (time.time(), rates(fresh=True))), usd,
                        lambda: my_ip(fresh=True), cities):
                try:
                    job()
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(every)
    threading.Thread(target=loop, daemon=True).start()


_GEO: dict[str, list] = {}   # город → координаты (геокодер спрашиваем один раз)


def _open_meteo(city: str) -> str:
    g = []
    if city in COORDS:
        g = [{"latitude": COORDS[city][0], "longitude": COORDS[city][1], "name": COORDS[city][2]}]
    if not g and city in _GEO:
        g = _GEO[city]
    # 21.12 r3-bugs: «Лондоне» — сначала «Лондон» (падеж), а не лишний запрос с «Лондоне»: было 2,0 с и таймаут голоса
    forms = [city[:-1], city[:-1] + "а", city, city[:-2]] if re.search(r"[еи]$", city) else [city, city[:-1], city[:-2]]
    for nm in dict.fromkeys(forms):   # «Самарканде» → «Самарканд»; 21.12 audit #125: «Уфе» → «Уфа», «Ош» (2 буквы)
        if g:
            break
        if len(nm) >= 2:
            g = httpx.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": nm, "count": 1, "language": "ru"},
                          timeout=3).json().get("results") or []
    if g:
        _GEO[city] = g
    if not g:
        raise RuntimeError("город не найден")
    lat, lon, name = g[0]["latitude"], g[0]["longitude"], g[0].get("name", city)
    j = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=5, params={
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 7,
        "current": "temperature_2m,apparent_temperature,wind_speed_10m,relative_humidity_2m",
        "daily": "temperature_2m_min,temperature_2m_max,precipitation_probability_max,weather_code"}).json()
    c, d = j.get("current", {}), j.get("daily", {})
    out = [f"Погода {name} сейчас: {c.get('temperature_2m')}°C (ощущается {c.get('apparent_temperature')}°C), "
           f"ветер {c.get('wind_speed_10m')} км/ч, влажность {c.get('relative_humidity_2m')}%."]
    for i, day in enumerate(d.get("time", [])[:7]):   # 21.12: 7 дней — выходные и дни недели
        out.append(f"{day}: {d['temperature_2m_min'][i]}…{d['temperature_2m_max'][i]}°C, "
                   f"дождь до {d['precipitation_probability_max'][i]}%"
                   + (f", код {d['weather_code'][i]}." if d.get("weather_code") and d["weather_code"][i] is not None else "."))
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


def rates(fresh: bool = False) -> str:
    hit = _cache.get("_rates")   # 03.12 release: подогрев warm() — курс без ожидания сети
    if hit and time.time() - hit[0] < TTL and not fresh:   # 21.12 audit #101: подогрев берёт свежий курс, а не кэш
        return hit[1]
    try:   # 21.12 хозяин «ошибки курсом доллара»: open.er-api давал 12 324 сум при официальном ЦБ 12 118,67 — сум только по ЦБ
        cbu = {d["Ccy"]: d for d in httpx.get("https://cbu.uz/ru/arkhiv-kursov-valyut/json/", timeout=6).json()}
        cr = {k: float(cbu[k]["Rate"]) / float(cbu[k].get("Nominal") or 1) for k in ("USD", "EUR", "RUB")}
        n = lambda x, d=2: f"{x:,.{d}f}".replace(",", " ").replace(".", ",")   # noqa: E731 — 12 118,67
        return (f"Курс ЦБ Узбекистана (cbu.uz, на {cbu['USD'].get('Date', '')}): "
                f"1 USD = {n(cr['USD'])} сум; 1 EUR = {n(cr['EUR'])} сум; 1 RUB = {n(cr['RUB'])} сум; "
                f"1 USD = {n(cr['USD'] / cr['RUB'])} RUB; 1 EUR = {n(cr['EUR'] / cr['USD'], 3)} USD. "
                "В обменниках банков курс чуть другой.")
    except Exception:  # noqa: BLE001 — ЦБ не ответил: запасной источник, с пометкой
        pass
    j = httpx.get("https://open.er-api.com/v6/latest/USD", timeout=6).json()
    r = j["rates"]
    uzs = r["UZS"]
    return (f"Курсы (open.er-api.com, обновлено {j.get('time_last_update_utc', '')[:16]}; не официальный курс ЦБ, может отличаться): "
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
                   json={"model": "gpt-5.4-mini", "tools": [{"type": "web_search"}], "reasoning": {"effort": "low"},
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
        _t0 = time.time()
        _post = lambda t=15: httpx.post("https://api.anthropic.com/v1/messages", timeout=t,  # noqa: E731
                       headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                       json=_body)
        _body = {"model": "claude-haiku-5-5", "max_tokens": 1500,
                             "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 1}],
                             "messages": [{"role": "user", "content": f"Найди в интернете свежие факты: {query}. "
                                           "Ответ 3–6 строк фактов с источниками, без воды."}]}
        try:
            r = _post()
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:   # 21.12: ночью рвётся соединение/TLS — один повтор,
            _left = 14 - (time.time() - _t0)                          # только при ошибке соединения и в общий потолок 14 с
            if _left < 4:                                             # (find ждёт поток не дольше 16 с); ReadTimeout — без повтора
                raise
            _log("live_error", source="claude_search", error=f"повтор: {(str(e) or repr(e))[:100]}")
            r = _post(_left)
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
            race = [jobs["web"], ex3.submit(claude_search, query)]   # 21.12 audit #145: второй платный — только если первый пуст
            txt, left, paid2 = "", set(race), False
            while left and not txt:
                done, left = cf.wait(left, timeout=SEARCH_CAP, return_when=cf.FIRST_COMPLETED)
                if not done:
                    break
                for f in done:
                    try:
                        txt = txt or (f.result() or "")
                    except Exception:  # noqa: BLE001
                        pass
                if not txt and not paid2 and race[1].done():
                    paid2 = True
                    left.add(ex3.submit(openai_search, query))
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
    if RIDDLE.search(t) and not re.search(r"погод|новост|в интернете|найди|загугли|поищи", t, re.I):
        return False   # 21.12 r3-bugs: загадка «бита и мяч … доллар», «какой день, если послезавтра среда» — это логика, не интернет
    if CLOCK.search(t):   # 03.12 release: «какое сегодня число / который час» — дата есть в системной строке, поиск 3+ с не нужен
        return False
    if NOT_FRESH.search(t) and not re.search(r"погод|на улице|за окном|валют|доллар|евро|рубл|новост|в интернете|загугли", t, re.I):
        return False   # 21.12 audit #126: «курсы по питону», «курсор», «90 градусов», «ошибку в коде» — не интернет
    if not STRONG.search(t) and PERSONAL.search(t):   # 03.12 brain: «мне сегодня грустно» — не новости и не Википедия (+0,8 с)
        return False
    return bool(t) and len(t) < 300 and bool(FRESH.search(t)) and not LOCAL.search(t)


RIDDLE = re.compile(r"загадк|задачк|задач[ауе]\b|головоломк|логическ\w+\s+(?:вопрос|задач)|вместе\s+стоят|"
                    r"дороже\s+\w+\s+на\s|дешевле\s+\w+\s+на\s|\bесли\b.{0,40}\b(?:послезавтра|позавчера|вчера|завтра)\b.{0,20}\b(?:был|будет)|"
                    r"какой\s+(?:сегодня\s+)?день(?:\s+недели)?.{0,30}\bесли\b", re.I)
PERSONAL = re.compile(r"(^|\s)(мне|меня|я|мой|моя|мои|у меня|men|meni|menga|i|i'm|me|my)(\s|$|[,.!?])", re.I)


NOT_FRESH = re.compile(r"курсор|курс\w*\s+(?:по|англ|програм|обучен|онлайн|лекц)|градус\w*\s+(?:в|у)\s+(?:прям|остр|туп|угл|круг|треуг)|"
                       r"\bна\s+\d+\s+градус|поверн|поверт|разверн|\bугл[еауом]|\bугол\b|"
                       r"ошибк\w*\s+в\s+(?:мо\w+\s+|этом\s+)?(?:код|скрипт|функци|программ)|\bв\s+(?:мо\w+\s+)?коде\b", re.I)
CLOCK = re.compile(r"^\W*(альтрон\W*)?(а\s+)?(какое\s+(сегодня\s+)?число|какой\s+(сегодня\s+)?день(\s+недели)?|"
                   r"какая\s+(сегодня\s+)?дата|который\s+час|сколько\s+(сейчас\s+)?времени|bugun\s+necha|soat\s+necha)"
                   r"(\s+сегодня|\s+сейчас)?\W*$", re.I)


_NUM = re.compile(r"(?<![\w])\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?(?:\s*(?:°|%|градус|daraja))?", re.I)
_SEEN: dict = {}   # 21.12 r3 #110: данные, найденные самим потоком («[[поиск: …]]»): id(msgs) → текст


def _nums(text: str) -> set[str]:
    out = set()
    for m in _NUM.finditer(text or ""):
        raw = re.sub(r"\s*(°|%|градус\w*|daraja)$", "", m.group(0), flags=re.I)
        v = re.sub(r"[ \u00a0\u202f]", "", raw).replace(",", ".")
        if len(re.sub(r"\D", "", v)) >= 2 or m.group(0) != raw:   # «5°» и «12 080» считаем, «1.» в списке — нет
            out.add(v.rstrip(".").lstrip("0") or "0")
    return out


def unsupported_numbers(answer: str, question: str, data: str) -> list[str]:
    """21.12 r3 #110: числа ответа, которых нет ни в вопросе, ни в подложенных данных (годы 2020–2030 и дата — не считаем)."""
    have = _nums(question) | _nums(data)
    flat = re.sub(r"[ \u00a0\u202f]", "", (question or "") + " " + (data or ""))
    return sorted(x for x in _nums(answer) if x not in have and x not in flat and not re.fullmatch(r"20[23]\d", x))


def honest_note(answer: str, question: str, data: str) -> str:
    """21.12 r3 #110: дешёвая постпроверка — цифры «из воздуха» в ответе про свежие данные → честная оговорка."""
    bad = unsupported_numbers(answer, question, data)
    if not bad:
        return ""
    return ("_Оговорка: цифр " + ", ".join(bad[:4]) + " нет в найденных данных — это может быть неточно. "
            "Скажите «найди», проверю._")


def seen(msgs) -> str:
    return _SEEN.pop(id(msgs), "")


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
            q_mid = yield from _mid(head, it)   # 21.12 audit #124: метка «[[поиск: …]]» и в середине ответа
            if not q_mid:
                return
            head = f"[[поиск: {q_mid}]]"
            break
        if "]]" in s or len(s) > 200:
            break
    # 21.12: мозг оборвал метку без «]]» («[[поиск: погода Самарканд сейчас») — её читали вслух вместо поиска
    m = MARK.match(head) or re.match(r"^\s*\[\[\s*(?:поиск|search|qidir)\s*:\s*([^\[\]\n]{2,150})\s*\]?\s*$", head, re.I)
    if not m:
        if head.strip():
            yield head
        yield from it   # 21.12 audit #123: ответ «[[1, 2], [3, 4]] — матрица…» терял всё после первого куска
        return
    q = m.group(1).strip()[:150]
    data = lookup(q, cap=12)   # 02.12: голос не молчит >12 с (было до 33 с); поиск дойдёт в фоне в кэш
    _log("live_self_search", query=q, chars=len(data))
    note = block(q, data) if data else f"Поиск «{q}» ничего не дал — честно скажи, что не нашёл свежих данных."
    if len(_SEEN) > 50:
        _SEEN.clear()
    _SEEN[id(msgs)] = data or ""   # 21.12 r3 #110: для постпроверки цифр в ответе
    again = msgs[:-1] + [{"role": "system", "content": note + " Больше не проси поиск."}] + msgs[-1:]
    tail, held = "", True      # 21.12: начало второго ответа придерживаем — мозг мог опять начать «[[поиск: …»,
    for d in make(again):      # а метка без «]]» раньше уходила в речь по кусочкам («[[поиск: погода Самарканд сей»)
        tail += d
        if held:
            st = tail.lstrip()
            if not st or st.startswith("[[") or st == "[":
                continue
            held = False
            yield tail
            continue
        yield d
    if held:                   # второй раз поиск не даём — честный ответ вместо метки вслух
        _log("live_self_search_loop", query=q)
        yield "Свежих данных сейчас получить не смог. Спросите ещё раз чуть позже."


def _mid(head: str, it):
    """21.12 audit #123/#124: пропускает ответ дальше, но придерживает «[[…» до «]]» или конца:
    если это «[[поиск: …]]» в середине — возвращает запрос (поиск запустит searching), обломок метки не озвучиваем."""
    import itertools
    buf = ""
    for d in itertools.chain([head], it):
        buf += d
        while buf:
            i = buf.find("[[")
            if i < 0:
                cut = len(buf) - 1 if buf.endswith("[") else len(buf)
                if cut:
                    yield buf[:cut]
                buf = buf[cut:]
                break
            if i:
                yield buf[:i]
                buf = buf[i:]
            j = buf.find("]]")
            if j < 0:
                if len(buf) > 200:
                    yield buf
                    buf = ""
                break
            m = MARK.match(buf[:j + 2])
            if m:
                return m.group(1).strip()[:150]
            yield buf[:j + 2]
            buf = buf[j + 2:]
    if buf:
        m = re.match(r"^\s*\[\[\s*(?:поиск|search|qidir)\s*:\s*([^\[\]\n]{2,150})\s*\]?\s*$", buf, re.I)
        if m:
            return m.group(1).strip()
        if not re.match(r"^\s*\[{1,2}\s*(?:(?:поиск|search|qidir)\b.*)?$", buf, re.I | re.S):   # обломок метки — не вслух
            yield buf
    return ""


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

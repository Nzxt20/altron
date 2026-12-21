"""Альтрон учится понимать команды, а не только заученные фразы.

1. Понимание по смыслу: если фраза не подошла ни под одно правило и похожа на просьбу,
   быстрая модель (Groq gpt-oss-20b, не модель голоса) выбирает команду из каталога.
2. Память: удачное сопоставление «фраза → команда» сохраняется в memory/intents.jsonl,
   в следующий раз срабатывает мгновенно, без модели (и похожие фразы тоже).
3. Обучение хозяином:
   «запомни: когда я говорю X — делай Y» / «X значит Y»
   «нет, я имел в виду Y» — исправить последнее понимание и сразу выполнить.
   «забудь команду X», «какие команды ты выучил».
"""
from __future__ import annotations

import difflib
import json
import re
import threading
import time
from pathlib import Path

import httpx
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "memory" / "intents.jsonl"
KEY = ROOT / "config" / "groq.key"
MODEL = "openai/gpt-oss-20b"
_lock = threading.Lock()
LAST: dict = {}          # последняя понятая фраза: {"phrase", "command", "at"}

# Каталог команд, которые понимает Альтрон (их текст разбирают skills.py / altron.py)
CATALOG = [
    ("напечатай {текст}", "напечатать текст в активном окне"),
    ("нажми {Enter/Escape/Tab/пробел}", "нажать клавишу"),
    ("скопируй", "скопировать выделенное"),
    ("вставь", "вставить из буфера"),
    ("отмени", "отменить последнее действие"),
    ("выдели всё", "выделить всё"),
    ("сохрани", "сохранить документ"),
    ("новая вкладка", "открыть новую вкладку в браузере"),
    ("закрой вкладку", "закрыть вкладку браузера"),
    ("следующая вкладка", "перейти на следующую вкладку"),
    ("предыдущая вкладка", "перейти на предыдущую вкладку"),
    ("назад", "назад в браузере"),
    ("вперёд", "вперёд в браузере"),
    ("обнови", "обновить страницу"),
    ("открой {сайт} в новой вкладке", "открыть сайт в новой вкладке"),
    ("прокрути вниз", "прокрутить страницу вниз"),
    ("прокрути вверх", "прокрутить страницу вверх"),
    ("какая сейчас страница", "сказать название и адрес открытой страницы"),
    ("разверни окно", "развернуть окно на весь экран"),
    ("сделай на весь экран", "полноэкранный режим"),
    ("окно влево", "поставить окно в левую половину экрана"),
    ("окно вправо", "поставить окно в правую половину экрана"),
    ("закрой окно", "закрыть текущее окно"),
    ("покажи рабочий стол", "спрятать все окна"),
    ("спрячь всё кроме {приложение}", "спрятать все окна, кроме одного приложения"),
    ("переключи рабочий стол вправо", "следующий рабочий стол"),
    ("переключи рабочий стол влево", "предыдущий рабочий стол"),
    ("переключись на {приложение}", "переключиться на приложение"),
    ("открой последнюю загрузку", "открыть последний скачанный файл"),
    ("покажи последний скриншот", "открыть последний снимок экрана"),
    ("перемести последнюю загрузку на рабочий стол", "переместить последний скачанный файл (после «да»)"),
    ("какие навыки", "список выученных действий на Mac"),
    ("запомни это", "запомнить последнее выполненное действие как навык"),
    ("открой чат", "открыть маленькое окно чата Альтрона, чтобы писать текстом"),
    ("открой локальный хост", "открыть большое окно Альтрона в браузере (localhost, свой сайт, веб-интерфейс)"),
    ("открой дашборд", "открыть дашборд Альтрона (панель, Dashboard) в браузере"),
    ("как там мак", "состояние MacBook: батарея, процессор, память, диск"),
    ("отчёт по маку", "подробный отчёт о Mac"),
    ("что пришло", "пересказать свежие уведомления"),
    ("посмотри на экран", "посмотреть, что на экране, и описать"),
    ("прочитай это", "прочитать текст с экрана"),
    ("что за ошибка на экране", "найти ошибку на экране и объяснить"),
    ("нажми на кнопку сохранить", "нажать надпись или кнопку на экране"),
    ("сделай скриншот", "снимок экрана"),
    ("громче", "увеличить громкость"),
    ("тише", "уменьшить громкость"),
    ("громкость {N}", "поставить громкость N процентов"),
    ("выключи звук", "выключить звук"),
    ("включи звук", "включить звук"),
    ("ярче", "увеличить яркость экрана"),
    ("темнее", "уменьшить яркость экрана"),
    ("яркость {N}", "поставить яркость N процентов"),
    ("заблокируй экран", "заблокировать экран"),
    ("включи музыку", "включить музыку"),
    ("пауза", "поставить музыку на паузу"),
    ("следующий трек", "следующая песня"),
    ("открой {приложение}", "открыть программу или сайт"),
    ("закрой {приложение}", "закрыть программу"),
    ("сверни {приложение}", "свернуть программу"),
    ("найди на ютубе {что}", "поиск на YouTube"),
    ("найди {что}", "поиск в интернете"),
    ("найди файл {имя}", "найти файл на Mac"),
    ("открой загрузки", "открыть папку Загрузки"),
    ("запиши в заметки {текст}", "создать заметку"),
    ("напомни {когда} {что}", "поставить напоминание"),
    ("что у меня {сегодня/завтра/в пятницу}", "события из календаря Apple на день"),
    ("добавь встречу {когда} в {время} с {кем}", "создать событие в календаре Apple"),
    ("какой номер у {имя}", "телефон из Контактов Apple"),
    ("найди в заметках {что}", "поиск по Apple Notes"),
    ("есть новые письма", "непрочитанные письма в Почте Apple"),
    ("прочитай последнее письмо", "прочитать последнее письмо из Почты"),
    ("напиши письмо {кому}: {текст}", "отправить письмо через Почту (после «да»)"),
    ("какие напоминания", "список напоминаний"),
    ("очистка", "показать, что можно удалить на Mac"),
    ("открой чат с {имя}", "открыть переписку в Telegram"),
    ("что выучил сегодня", "что Альтрон выучил"),
    ("проверь характеристики {модель}", "сверить характеристики телефона по нескольким источникам"),
    ("что с ценами", "цены на смартфоны в магазинах Узбекистана, что подешевело"),
    ("что у конкурентов", "отчёт о YouTube-конкурентах и идеи видео"),
    ("сделай шортсы из {путь к видео}", "нарезать вертикальные Shorts/Reels из видео"),
    ("загружай, я выгрузил каждые {N} минут", "выкладывать на свой YouTube-канал видео, которые хозяин положил в папку iCloud «Altron YouTube» (монтаж в шортс, название, теги — сам); N — интервал, если назван"),
    ("загружай, я выгрузил", "выкладывать на свой YouTube-канал видео из папки iCloud «Altron YouTube», интервал не назван"),
    ("статус выкладки", "что уже выложено/в очереди на свой YouTube-канал"),
    ("стоп выкладка", "остановить автовыкладку видео на YouTube"),
    ("интервал {N} минут", "поменять интервал автовыкладки на YouTube"),
    ("выложи последний шортс", "выложить на свой YouTube-канал последний готовый шортс (приватно)"),
    ("выложи шортс {номер} по ссылке", "выложить готовый шортс номер N, доступ по ссылке"),
    ("что выложено", "список уже выложенных шортсов"),
    ("перелогинь ютуб", "заново войти в YouTube (Google)"),
    ("напиши скрипт {что}", "написать код или скрипт"),
    ("объясни код {код}", "объяснить код"),
    ("сколько видео в папке", "сколько видео лежит в папке iCloud «Altron YouTube» и в очереди выкладки"),
    ("что важного", "проверить систему: диски, батарея, выкладка, ошибки"),
    ("статус демонов", "какие фоновые процессы Альтрона работают"),
    ("перезапусти {демон}", "перезапустить фоновый процесс Альтрона (ютуб, страж, цены, новости)"),
    ("каждый день в {время} {команда}", "задача по расписанию: в это время самому выполнить команду (также «по будням», «каждый вечер», «какие у меня задачи», «удали задачу N»)"),
    ("наведи порядок в памяти", "слить дубли и противоречия в фактах о хозяине"),
    ("отчёт по каналу", "статистика своего YouTube-канала"),
    ("каждый день в {время} напоминай {что}", "повторяющееся напоминание"),
    ("стоп", "замолчать"),
    ("помощь", "список возможностей"),
]

ASK_RE = re.compile(
    r"^(открой|откро\w*|закрой|включи|выключи|запусти|покажи|сделай|поставь|убери|сверни|найди|включи|"
    r"переключи|прибав|убав|громч|тиш|ярч|темн|заблокир|напомни|запиши|давай|можешь|хочу|мне нужно|"
    r"скач|загруз|установ|поставь|подключи|install|download|skach|ustanov|podklyuch|"
    r"нужно|надо|почисти|очисти|проверь)", re.I)


def _load() -> list[dict]:
    if not FILE.exists():
        return []
    out = []
    for line in FILE.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def _save(items: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
    tmp.replace(FILE)


def norm(s: str) -> str:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"^(привет,?\s*)?(альтрон|altron)[,!.\s]*", "", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def learn(phrase: str, command: str, source: str = "auto") -> None:
    # 01.12: авто-обучение не должно связывать «тёмную тему» с яркостью (каждый тест гасил экран)
    if source == "auto" and re.search(r"т[её]мн\w*\s+тем|светл\w*\s+тем", phrase.lower()):
        return
    p, c = norm(phrase), command.strip()
    if not p or not c or p == norm(c):
        return
    with _lock:
        items = [i for i in _load() if i["phrase"] != p]
        items.append({"phrase": p, "command": c, "source": source, "at": int(time.time())})
        _save(items[-2000:])


def forget(phrase: str) -> bool:
    p = norm(phrase)
    with _lock:
        items = _load()
        keep = [i for i in items if i["phrase"] != p and norm(i["command"]) != p]
        _save(keep)
        return len(keep) != len(items)


def recall(text: str) -> str | None:
    """Выученная команда для фразы (точно или очень похоже)."""
    p = norm(text)
    if not p:
        return None
    items = _load()
    for i in reversed(items):
        if i["phrase"] == p:
            return i["command"]
    best, score = None, 0.0
    for i in items:
        r = difflib.SequenceMatcher(None, p, i["phrase"]).ratio()
        if r > score and _close_words(p, i["phrase"]):
            best, score = i, r
    return best["command"] if best and score >= 0.88 else None


# nb #140: нечёткое совпадение — только опечатки в окончаниях. «не …» к фразе без «не», «включи»↔«выключи»,
# «ютуб»↔«рутуб» (другое начало слова), лишнее/пропавшее значимое слово — не та же команда.
_NEG = {"не", "ни", "нет", "никогда", "хватит", "перестань", "прекрати", "отмени", "стоп", "больше"}
_FILLER = {"пожалуйста", "ну", "а", "давай", "же", "ка", "мне", "это", "ты", "плиз"}


def _close_words(p: str, q: str) -> bool:
    a, b = p.split(), q.split()
    if (_NEG & set(a)) != (_NEG & set(b)):
        return False
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        if op in ("insert", "delete"):
            if not set(a[i1:i2] + b[j1:j2]) <= _FILLER:
                return False
            continue
        if i2 - i1 != j2 - j1:                      # замена разным числом слов
            return False
        for x, y in zip(a[i1:i2], b[j1:j2]):
            if x[:2] != y[:2] or difflib.SequenceMatcher(None, x, y).ratio() < 0.75:
                return False
    return True


def listing() -> str:
    items = _load()
    if not items:
        return "Пока я не выучил своих команд. Скажите: «запомни: когда я говорю … — делай …»."
    last = items[-12:]
    return "Выученные команды: " + "; ".join(f"«{i['phrase']}» → {i['command']}" for i in last) + "."


def teach(text: str) -> tuple[str, str | None] | None:
    """Обучение хозяином. Возвращает (ответ, команда_для_выполнения|None) или None."""
    low = text.strip()
    m = re.match(r"^(?:альтрон[,\s]*)?запомни[:,]?\s+(?:что\s+)?(?:когда|если)\s+я\s+(?:говорю|скажу)\s+[«\"']?(.+?)[»\"']?"
                 r"\s*(?:[,—–-]+|\s)\s*(?:то\s+)?(?:это\s+значит|делай|делать|значит|выполняй|ты\s+должен)\s+[«\"']?(.+?)[»\"']?[.!]?$",
                 low, flags=re.I)
    if m:
        phrase, cmd = m.group(1).strip(), m.group(2).strip()
        learn(phrase, cmd, "owner")
        return f"Запомнил: «{norm(phrase)}» значит «{cmd}».", None
    m = re.match(r"^(?:альтрон[,\s]*)?(?:нет[,.!\s]*)?(?:я\s+)?(?:имел|имела)\s+в\s+виду\s+[«\"']?(.+?)[»\"']?[.!]?$", low, flags=re.I)
    if m and LAST and time.time() - LAST.get("at", 0) < 300:
        cmd = m.group(1).strip()
        learn(LAST["phrase"], cmd, "correction")
        return f"Понял, «{norm(LAST['phrase'])}» значит «{cmd}». Запомнил.", cmd
    m = re.match(r"^(?:альтрон[,\s]*)?забудь\s+команду\s+[«\"']?(.+?)[»\"']?[.!]?$", low, flags=re.I)
    if m:
        return ("Забыл." if forget(m.group(1)) else "Такой команды я не учил."), None
    if re.search(r"(какие|что за)\s+команды\s+(ты\s+)?(выучил|запомнил)|выученные команды", low, flags=re.I):
        return listing(), None
    return None


# Разговор и вопросы («можешь рассказать про…», «хочу узнать, почему…») — сразу в чат, без проверки команд.
TALK_RE = re.compile(
    r"^(?:(?:а|ну|пожалуйста|давай|можешь|можете|хочу|мне нужно|нужно|надо|ты|мне|нам|ли|бы|еще|просто|кратко|"
    r"коротко|подробно|подробнее)\s+)*"
    r"(?:расскаж\w*|рассказ\w*|объясн\w*|поясн\w*|поговор\w*|поболта\w*|обсуд\w*|узнать|понять|спросить|"
    r"посовет\w*|подскаж\w*|подсказать|перевед\w*|перевести|ответь\w*|ответить|сказать|скажи\w*|"
    r"что такое|что значит|что это|что ты|что будет|кто так\w*|кто это|почему|зачем|сколько|когда|"
    r"как\b|какой|какая|какие|какое|где|чем|откуда|правда ли|знаешь)", re.I)


def looks_like_request(text: str) -> bool:
    p = norm(text)
    if not p or len(p.split()) > 14 or TALK_RE.match(p):
        return False
    return bool(ASK_RE.match(p) or YT_RE.search(p))


YT_RE = re.compile(r"ютуб|youtube|yutub|канал|kanal|шортс|shorts?\b|выклад|выкла[дт]|vklad|vyklad|vikla|залив|zaliv|"
                   r"icloud|айклауд|aykloud|ayklaud|опублику|opubliku", re.I)
API = Path(str(OWN.api_dir()))
FALLBACK = [   # если у Groq кончился лимит — Claude Haiku (умный, ~0,7 с), Gemini (~1 с, бесплатно), потом OpenAI
    ("https://api.anthropic.com/v1/chat/completions", API / "Anthropic" / "api_key.txt", "claude-haiku-5-5", {"max_tokens": 400}),
    ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", API / "Gemini" / "api_key.txt",
     "gemini-3.5-flash-lite", {}),
    ("https://api.openai.com/v1/chat/completions", API / "OpenAI" / "api_key.txt", "gpt-5.4-mini", {"reasoning_effort": "none"}),   # 21.12: gpt-5-mini снят (404)
]


_GROQ_OFF = [0.0]   # до какого времени не трогать Groq (кончился лимит)
_OFF: dict[str, float] = {}   # url → до какого времени не трогать (429 / нет денег / нет ключа)


def _ask_json(sys_: str, user: str, timeout: float) -> dict | None:
    """timeout — ОБЩИЙ потолок на все попытки (раньше на каждую: Groq 429 → OpenAI без денег → Gemini = 3–12 с).
    Поставщик с 429/401/402 пропускается 15 мин (без денег — час), чтобы не тратить на него время каждый раз."""
    end = time.time() + timeout
    tries = [] if time.time() < _GROQ_OFF[0] else [
        ("https://api.groq.com/openai/v1/chat/completions", KEY, MODEL,
         {"temperature": 0, "max_tokens": 300, "reasoning_effort": "low"})]
    for url, key, model, extra in tries + FALLBACK:
        left = end - time.time()
        if left < 0.4:
            break
        if _OFF.get(url, 0) > time.time():
            continue
        try:
            if not key.exists():
                continue
            r = httpx.post(url, timeout=httpx.Timeout(left, connect=min(left, 2.0)),
                           headers={"Authorization": "Bearer " + key.read_text().strip()},
                           json={"model": model, **({} if "anthropic" in url else {"response_format": {"type": "json_object"}}), **extra,
                                 "messages": [{"role": "system", "content": sys_}, {"role": "user", "content": user}]})
            if r.status_code in (401, 402, 403, 429):
                quota = "insufficient_quota" in r.text or "credit" in r.text
                _OFF[url] = time.time() + (3600 if quota else 900)
                if "groq" in url:
                    _GROQ_OFF[0] = _OFF[url]
            r.raise_for_status()
            txt = r.json()["choices"][0]["message"]["content"] or ""
            a, b = txt.find("{"), txt.rfind("}")   # Claude иногда оборачивает в ```json
            return json.loads(txt[a:b + 1] if a >= 0 and b > a else txt)
        except Exception:   # лимит / сеть / мусор — следующий мозг
            continue
    return None


_RU_CACHE: dict[str, str] = {}


def latin(text: str) -> bool:
    """Фраза в основном латиницей (русский транслитом, узбекский, английский)."""
    lat = len(re.findall(r"[A-Za-z]", text))
    cyr = len(re.findall(r"[А-Яа-яЁё]", text))
    if re.search(r"[А-Яа-яЁё]{4,}", text):   # «Открой Google Chrome» — русская фраза с названием, не транслит
        return False
    return lat >= 3 and lat > cyr


def to_russian(text: str) -> str | None:
    """«vyloji posledniy shorts» / «oxirgi shortsni joyla» → обычный русский кириллицей, чтобы поняли все команды."""
    key = text.strip().lower()
    if key in _RU_CACHE:
        return _RU_CACHE[key]
    import netwatch
    if netwatch.is_offline():
        return None
    data = _ask_json("Перепиши фразу хозяина голосового помощника обычным русским языком кириллицей. Если это русский "
                     "латиницей (транслит, с опечатками: vyloji/viloji = выложи, kajdiy = каждый, aykloud = iCloud) — "
                     "перепиши кириллицей почти дословно, исправив опечатки. Если это узбекский или английский — "
                     "переведи на русский. Имена, пути, ссылки, названия программ и моделей не меняй. Ничего не "
                     "добавляй и не отвечай на вопрос. JSON: {\"ru\": \"…\"}", text.strip(), 8.0)
    ru = str((data or {}).get("ru") or "").strip()
    if not ru:
        return None
    if len(_RU_CACHE) > 500:
        _RU_CACHE.clear()
    _RU_CACHE[key] = ru
    return ru


def route(text: str, timeout: float = 3.0) -> str | None:
    """Понять просьбу по смыслу: вернуть команду из каталога или None (тогда — обычный разговор)."""
    import netwatch
    if netwatch.is_offline():   # без сети облачный разбор не ждём
        return None
    if not KEY.exists():
        return None
    catalog = "\n".join(f"- {c}  — {d}" for c, d in CATALOG)
    sys = ("Ты — модуль понимания команд голосового помощника Альтрон на Mac. Фраза могла быть недослышана "
           "распознаванием речи. Если это просьба что-то сделать, выбери ОДНУ команду из каталога и подставь "
           "параметры вместо {…}. Если это вопрос, разговор или подходящей команды нет — command = \"none\". "
           "Отвечай только JSON: {\"command\": \"…\", \"confidence\": 0..1}.\nКаталог:\n" + catalog)
    sys += ("\nХозяин часто пишет русские слова латиницей (vyloji = выложи, kajdiy = каждый, aykloud = iCloud). "
            "«Свой канал» = его YouTube-канал.")
    data = _ask_json(sys, norm(text), max(timeout, 6.0))
    if not isinstance(data, dict):
        return None
    cmd = str(data.get("command", "")).strip()
    try:
        conf = float(data.get("confidence", 0))
    except (TypeError, ValueError):
        conf = 0.0
    if not cmd or cmd.lower() == "none" or "{" in cmd or conf < 0.6:
        return None
    import agent_kit   # 02.12: уверенность × вред — опасная команда по неуверенной догадке не выполняется
    if agent_kit.policy(conf, agent_kit.harm_of(cmd)) != "do":
        return None
    return cmd


def tool_route(text: str, state: dict, timeout: float = 4.0) -> str | None:
    """Просьба про Mac, которой нет в командах: мозг выбирает инструменты (tools.py) и они выполняются.
    Опасные инструменты возвращают вопрос «да/нет» — его отдаём хозяину. None — не про действия."""
    import netwatch
    if netwatch.is_offline():   # без сети облачный разбор не ждём
        return None
    import tools
    if not KEY.exists():
        return None
    sys_msg = ("Ты — модуль действий помощника Альтрон на Mac. Если фраза — просьба что-то сделать на Mac, "
               "вызови подходящие инструменты (можно несколько, по порядку). Если это вопрос или разговор — "
               "не вызывай ничего и ответь одним словом NONE. Фраза могла быть недослышана.")
    import agent_kit
    sys_msg = agent_kit.prompt("tool_route", sys_msg)
    offer = tools.schemas_for(norm(text))   # 02.12 (isair): 3–6 подходящих + tool_search вместо всех сразу
    calls = []
    for attempt in range(2):
        for model in ("qwen/qwen3.8-27b", "openai/gpt-oss-20b"):
            try:
                r = httpx.post("https://api.groq.com/openai/v1/chat/completions", timeout=timeout,
                               headers={"Authorization": "Bearer " + KEY.read_text().strip()},
                               json={"model": model, "temperature": 0, "max_tokens": 300, "tool_choice": "auto",
                                     "tools": offer,
                                     "messages": [{"role": "system", "content": sys_msg},
                                                  {"role": "user", "content": norm(text)}]})
                if r.status_code == 429:
                    continue
                r.raise_for_status()
                calls = r.json()["choices"][0]["message"].get("tool_calls") or []
                break
            except Exception:  # noqa: BLE001 — нет сети/лимит: пусть дальше решает разговор
                calls = []
                continue
        else:
            return None
        ts = [c for c in calls if c.get("function", {}).get("name") == "tool_search"]
        if not ts or attempt:
            calls = [c for c in calls if c.get("function", {}).get("name") != "tool_search"]
            break
        try:   # мозг попросил другие инструменты — второй заход с найденными
            q = json.loads(ts[0]["function"].get("arguments") or "{}").get("query", "")
        except (ValueError, AttributeError):
            q = ""
        more = tools.search(q or norm(text))
        if not more:
            return None
        offer = more
    if not calls:
        return None
    done = []
    for c in calls[:3]:
        fn = c.get("function", {})
        res = tools.run_tool(fn.get("name", ""), fn.get("arguments") or "{}", state)
        if res.get("needs_confirmation"):
            return " ".join(done + [res["question"]])
        if not res.get("ok"):
            done.append(res.get("error", "Не получилось."))
            break
        done.append(str(res.get("result", "Готово.")))
    LAST.update(phrase=text, command=" + ".join(c["function"]["name"] for c in calls[:3]), at=time.time())
    return " ".join(done) or None

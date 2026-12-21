"""Переводилка смысла: любая фраза → нормальная русская команда + маршрут (01.12).

Раньше: ~55 регулярок ловили слова где попало («otkroy eto» → «Об этом Mac», «открой рот» → «Не нашёл
приложение», «ywe lute sdelay moy portfolio» → отказ чата), транслит/узбекский/кривой голос шли отдельными
кусками (router, to_russian, is_task) — до трёх вызовов мозга подряд.

Теперь один шаг перед цепочкой:
  • точная короткая команда кириллицей («громче», «открой телеграм», «статус выкладки», «напомни через…»)
    → сразу старая цепочка, без LLM (0 мс);
  • чистый разговор кириллицей без слов-команд → сразу беседа (0 мс);
  • всё остальное (транслит, опечатки, узбекский, длинные/составные фразы, «открой <непонятно что>»)
    → ОДИН вызов мозга (кэш + 4 последние реплики), ответ: {ru, kind: skill|agent|chat, command}:
      skill — регулярки навыков применяются к нормализованной короткой команде;
      agent — действие на Mac, которого нет среди навыков (код, сайт, папки проекта, установка, «это/его»);
      chat  — вопрос, мнение, шутка, жалоба, шум распознавания.
  • нет сети/мозг молчит → старая цепочка (как было).
Голос ждёт мозг до 2,5 с (транслит — до 4,5 с), чат — до 5 с (altron._handle; аудит #96). Кэш — memory/meaning_cache.json (неделя).

Проверка без сети: core/meaning_cases.py (реальные фразы хозяина) + запись ответов мозга в
core/meaning_fixture.json:  venv/bin/python core/meaning.py --live   (живой прогон, пишет фикстуру)
                             venv/bin/python core/meaning.py          (по фикстуре, без сети)
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "memory" / "meaning_cache.json"
FIXTURE = Path(__file__).resolve().parent / "meaning_fixture.json"
_lock = threading.Lock()
_mem: dict[str, list] = {}
_TEST = [False]   # проверка: не писать боевой кэш
ASK = None   # заглушка мозга для тестов: fn(sys, user, timeout) -> dict | None

KINDS = ("skill", "agent", "chat")
DEICTIC = re.compile(r"\b(это|его|её|ее|их|эту|этот|то|eto|ego|yego|etu|etot|teto|ещё|еще|ywe|awe|yesho|eshe)\b", re.I)
# Слова дел, которых нет в router.TRIGGERS: фраза с ними — не «чистый разговор», её решает мозг.
ACT = re.compile(r"в этом репо|в этой папке|посчитай файл|анализ|аналитик|отч[её]т|доложи|статус|проверь|исправ|почин|запуст|устан|скач|сайт|портфол|локал|хост|репоз|гитхаб|github|проект|шрифт|дизайн|"
                 r"переделай|улучш|доложи|реши\b|создай|добавь|поменяй|измени|перейди|зайди|подними|опусти|поставь", re.I)
# слова-дела латиницей: русский транслит, узбекский, английский. Нет ни одного — это не команда (стенд 02.12).
LATCMD = re.compile(r"\b(otk|okr|okra|zakr|vkl|vikl|vykl|otkl|sdel|zdel|sdelay|zapus|ostan|napom|grom|tish|potish|yark|svet|tem|"
                    r"postav|nayd|naid|poish|pokaj|pokaz|ustan|skach|skac|sozd|udal|otprav|napi|ochist|pochist|vilo|vklad|"
                    r"zagruz|viklad|sverni|svern|pereklu|perekl|perei|zaidi|zayd|day\b|dai\b|daj\b|skaj|skoly?ko|chto u|cto u|chto na|"
                    r"cto na|pogod|status|analiz|kurs|isprav|pochin|uluch|pereday|proveri|prover|zapis|sohran|kopir|vstav|nazhm|najm|"
                    r"napech|vay|blut|zvuk|muz|ekran|skrin|sekund|taymer|budil|lokal|local|host|sayt|sait|"
                    r"papk|fayl|fail|kod\b|terminal|github|gith|repo|portfol|eto\b|ego\b|teto|ywe|awe|"
                    r"och\b|ochib|yop|qil|ber\b|ko'?rsat|qo'?y|top\b|yoz|eslat|o'?chir|yoq\b|baland|past\b|"
                    r"open|close|turn (on|off)|find|search|install|remind|volume|"
                    r"brightness|screenshot|mac\b|mak\b|macbook|makbuk|"
                    r"pasayt|kamayt|oshir|ovoz|zaryad|batar|pamyat|"
                    r"kerak|yukla|yubor|xabar|to'?xta|toxta|keyingi|oldingi|qayta|stop\b|youtube|yutub|safari|telegram|"
                    r"chatgpt|chrome|xrom|kalkulyator|instagram|musiqa|video)", re.I)   # 21.12 аудит #73: узбекские дела и программы — мозгу   # 04.12 night (стенд): «ovozni pasaytir», «zaryad batarei»
# 20.12: начало фразы — чистый вопрос/просьба словами; TALK_NOT — слово-дело или «моё/это/экран/Мак» (там нужны навыки и данные)
# 21.12 opt: вопрос-задача — «сколько/какой/во сколько/за сколько/кто…» или «?» в конце (речь без «?» тоже)
WORD_PROBLEM = re.compile(r"\?\s*$|\b(?:сколько|какой|какая|какое|каков|во сколько|за сколько|на сколько|на какой|кого|кто|что купил|чему равн)\b", re.I)
TALK = re.compile(r"^(а |ну |слушай,? |скажи,? |скажи мне,? )?(почему|зачем|отчего|что такое|что значит|что означает|кто так\w+|"
                  r"как работа\w+|как устроен\w*|как (ты )?дума\w+|как счита\w+|объясни|расскажи|"
                  r"(по)?дай (мне )?(\d+ |пару |несколько |три |пять )?(иде\w+|совет\w*)|подскажи (иде\w+|совет\w*)|придумай|посоветуй|сочини|"
                  r"в ч[её]м разница|чем отлича\w+|правда ли|что лучше|что (ты )?дума\w+|"
                  r"можешь (объяснить|рассказать|посоветовать|придумать))\b", re.I)
TALK_NOT = re.compile(r"\b(открой|запусти|включи|выключи|найди|поищи|скачай|установи|создай|сделай|поставь|напомни|отправь|удали|"
                      r"закрой|выложи|покажи|проверь|запиши|запомни|исправь|смонтируй|загугли|мо[йяеёи]|моего|моей|мо[её]м|моих|мою|"
                      r"у меня|наш\w*|экран\w*|мак\w*|macbook|новост\w*|погод\w*|курс\w*|цен\w+|стоит|почт\w*|календар\w*|"
                      r"напоминан\w*|вылож\w*|выклад\w*|это|его|е[ёе]|этот|эту|файл\w*|папк\w*|процесс\w*|памят\w*)\b", re.I)
HOWTO = re.compile(r"^(?:а |ну |скажи,? |подскажи,? )?как (?:мне )?(?:можно )?(?:включить|выключить|открыть|закрыть|сделать|поставить|"
                   r"настроить|убрать|поменять|сменить|отключить|установить|удалить)\b(?!.*\b(?:сейчас|тут|здесь|у меня на маке)\b)", re.I)
# 21.12 fast: «как <до 4 слов> <инфинитив>» — вопрос-объяснение. Не про «здесь и сейчас» (там нужны навыки и данные Мака)
# и не «как можно скорее / как только / как обычно + команда».
HOWQ = re.compile(r"^(?:а |ну |скажи,? |подскажи,? )?как (?!можно (?:скорее|быстрее|больше|меньше|лучше|тише|громче)\b|только\b|"
                  r"обычно\b|всегда\b|раньше\b|будет\b|закончишь\b|сможешь\b|там\b)(?:[\w-]+ ){0,4}?[а-яё]{3,}(?:ть|ться|тись|чь|чься)\b", re.I)
HOWQ_NOT = re.compile(r"\b(сейчас|тут|здесь|у меня|у нас|мо[йяеёию]|моего|моей|мо[её]м|моих|наш\w*|это|этот|эту|этого|его|е[ёе]|их|"
                      r"на маке|на макбуке|на компьютере|на экране)\b", re.I)
ACT_FILE = re.compile(r"посчитай|найди|покажи|перечисли|скажи|исправь|запусти|проверь|прочитай|файл", re.I)
SKILLQ = re.compile(r"(?:доллар|бакс|евро|рубл)\w*.{0,25}\bсколько\s+(?:в\s+)?сум|"   # 21.12 аудит #78
                    r"\b(?:мой|какой у меня)\s+(?:внешний\s+|публичный\s+)?ip\b|\bкурс\s+(?:доллар|евро|рубл|сум)|\bсум\w*\s+в\s+(?:доллар|евро|рубл)|(?:доллар|евро|рубл|юан|тенге|фунт)\w*\s+(?:в|на)\s+(?:сум|доллар|евро|рубл|юан|тенге|фунт)", re.I)
OPEN = re.compile(r"^(открой|зайди в|зайди на)\s+(.+?)[.!]*$", re.I)


def _key(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", text.lower(), flags=re.U)).strip()


def _load() -> dict:
    if not _mem:
        try:
            _mem.update(json.loads(CACHE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return _mem


def _save() -> None:
    if _TEST[0]:
        return
    try:
        items = dict(list(_mem.items())[-1000:])
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CACHE)
    except OSError:
        pass


def _ver() -> str:
    """Версия правил (подсказка + каталог): поменяли — старые решения кэша не верим (01.12: «как там MacBook?» → беседа из кэша)."""
    import hashlib
    import intents
    return hashlib.sha1((SYS + "|".join(c for c, _ in intents.CATALOG)).encode()).hexdigest()[:8]


def _known_open(name: str) -> bool:
    """«открой <name>» — это известное приложение/сайт? Тогда регулярка не ошибётся."""
    import apps
    n = name.lower().strip(" .!?")
    if n in apps.SITES or n in apps.APPS or re.search(r"\.(com|ru|uz|org|net|io|ai|app|me)\b", n) or n.startswith("http"):
        return True
    if len(n.split()) > 2:
        return False
    name = apps.APPS.get(n, n)   # без mdfind (он бывает 10 с): только папки программ
    return any((Path(b) / f"{name}.app").exists() for b in ("/Applications", "/System/Applications",
                                                            "/System/Applications/Utilities", "/System/Library/CoreServices",
                                                            str(Path.home() / "Applications")))


_EX: set = set()


def _exact() -> set:
    if not _EX:
        import intents
        _EX.update(intents.norm(c) for c, _ in intents.CATALOG if "{" not in c)
    return _EX


# 20.12 вечер (живой голос хозяина): «открой сообщение» ушло в мозг и агенту на 26 с; «от Кройсафари» не понято вовсе.
# Быстрый путь теперь знает падежи/ослышки (нечёткое сравнение со словарём) и узбекский порядок слов («Safari ni och»).
_OPEN_V = r"(?:открой(?:те)?(?:-ка)?|открыть|открои|аткрой|запусти(?:те)?|запустить|open|otkroy|otkroi|zapusti|och|oching)"
OPEN_APP = re.compile(r"^" + _OPEN_V + r"[\s,]+(?:пожалуйста[\s,]+)?(?:мне\s+)?(?:приложение\s+|программу\s+)?"
                      r"([\w .+-]{2,30}?)(?:[\s,]+пожалуйста)?[.!?]*$", re.I)
OPEN_APP_UZ = re.compile(r"^([\w .+-]{2,30}?)\s*(?:ni|ни)?\s+(?:och|oching|ochib\s+ber|оч|очиб\s+бер)[.!?]*$", re.I)
OPEN_GLUE = re.compile(r"^\s*от\s*кро[йи](?!-ка)\s*", re.I)   # «от Кройсафари» = «открой Сафари»
_APP_RU = {"терминал": "Terminal", "terminal": "Terminal", "спотифай": "Spotify", "спотифи": "Spotify", "хром": "Google Chrome",
           "сафари": "Safari", "телеграм": "Telegram", "калькулятор": "Calculator", "заметки": "Notes", "финдер": "Finder",
           "файндер": "Finder", "сообщения": "Messages", "сообщение": "Messages", "настройки": "System Settings",
           "календарь": "Calendar", "почту": "Mail", "почта": "Mail", "напоминания": "Reminders", "карты": "Maps",
           "фейстайм": "FaceTime", "фото": "Photos", "монитор активности": "Activity Monitor", "эпстор": "App Store",
           "safari": "Safari", "kalkulyator": "Calculator", "kalkulator": "Calculator", "xabarlar": "Messages",
           "sozlamalar": "System Settings", "telegram": "Telegram", "chrome": "Google Chrome", "xrom": "Google Chrome"}


def _app_name(name: str) -> str | None:
    """Имя из фразы → имя программы: словарь, затем падеж/ослышка (сходство ≥ 0,8, слово от 6 букв)."""
    n = name.lower().strip(" .,!?")
    if n in _APP_RU:
        return _APP_RU[n]
    for suf in ("ni", "ни"):
        if n.endswith(suf) and n[:-len(suf)] in _APP_RU:
            return _APP_RU[n[:-len(suf)]]
    if len(n) >= 6:
        import difflib
        hit = difflib.get_close_matches(n, list(_APP_RU), 1, 0.8)
        # 21.12 аудит #84: «телеграф» ≠ Telegram, «календарик» ≠ Calendar — допускаем только ослышку в окончании (≤2 буквы)
        if hit and n[:len(hit[0]) - 2] == hit[0][:len(hit[0]) - 2] and abs(len(n) - len(hit[0])) <= 2 \
                and not re.search(r"(?:ик|чик|щик|ник|граф|ок)$", n):
            return _APP_RU[hit[0]]
        # 21.12 r3: одна ослышанная буква в начале/середине длинного имени («кулькулятор») — тоже оно; конец слова (#84) не трогаем
        for k in _APP_RU:
            if len(k) == len(n) >= 8 and sum(a != b for a, b in zip(k, n)) == 1 and n[-3:] == k[-3:]:
                return _APP_RU[k]
    if 4 <= len(n) <= 8 and " " not in n:   # 21.12 r3: обрыв «открой каль» — мозг открывал Календарь; начало одного имени → оно
        got = {v for k, v in _APP_RU.items() if k.startswith(n)}
        if len(got) == 1:
            return got.pop()
    return None


def open_app(text: str) -> str | None:
    """04.12 night (стенд): «открой Spotify», «запусти терминал», «otkroy spotify» уходили тяжёлому агенту.
    Если такая программа установлена — готовая команда «открой <Имя>» (навык делает open -a), без мозга."""
    t = OPEN_GLUE.sub("открой ", text.strip())
    m = OPEN_APP.match(t) or OPEN_APP_UZ.match(t)
    if not m:
        return None
    name = m.group(1).strip()
    app = _app_name(name) or name
    if app == name and not re.fullmatch(r"[A-Za-z][\w .+-]*", name):
        return None   # кириллица без словаря — пусть решают обычные правила
    import os
    for d in ("/Applications", "/System/Applications", "/System/Applications/Utilities", "/System/Library/CoreServices",
              os.path.expanduser("~/Applications")):
        try:
            for f in os.listdir(d):
                if f.lower() == app.lower() + ".app":
                    return f"открой {f[:-4]}"
        except OSError:
            pass
    return None


# 21.12 r3: «открой гугл и найди погоду в Ташкенте», «открой хром и сделай громкость 40» — составную фразу понимал
# только мозг (2,5 с; без него — «Не нашёл программу «гугл и найди…»»). Если каждая часть — знакомая простая команда,
# режем сами: «X ;; Y». Части с «там/это/его» (зависят от первой) — по-прежнему мозгу.
_SPLIT = re.compile(r"\s*[,;]\s*(?:(?:а|и)\s+)?(?:потом\s+|затем\s+|после этого\s+)?|\s+(?:и потом|а потом|потом|затем|после этого|и)\s+", re.I)


def split_cmds(text: str) -> list[str] | None:
    import router
    t = text.strip(" .!?")
    m = re.fullmatch(r"(открой|закрой|запусти)\s+(\S+)\s*(?:,|\sи)\s+(\S+)", t, re.I)   # 21.12 аудит #83: «открой сафари и телеграм»
    if m and all(_known_open(x) for x in (m.group(2), m.group(3))):
        v = m.group(1).lower()
        return [open_app(f"открой {x}") or f"открой {x}" if v != "закрой" else f"закрой {x}" for x in (m.group(2), m.group(3))]
    if not router.compound(t) or len(t) > 160:
        return None
    pieces = [x.strip(" .,!?") for x in _SPLIT.split(t) if x and x.strip(" .,!?")]
    parts: list[str] = []
    for x in pieces:   # «найди плов и манты»: кусок без глагола — продолжение прошлой части
        if parts and not re.match(router.VERB, x, re.I):
            parts[-1] += " и " + x
        else:
            parts.append(x)
    if not 2 <= len(parts) <= 4 or re.search(r"\bсеб[еяй]\b", t, re.I):
        return None   # «найди в себе силы и расскажи анекдот» — оборот, не две команды
    if any(re.match(r"(?:рас)?скажи|объясни|ответь|придумай|напиши", x, re.I) for x in parts):
        return None   # рассказ/текст в одной из частей — мозгу целиком
    if not any(re.match(r"(?:открой|закрой|зайди|запусти|сделай\s+(?:громкость|звук|яркость|потише|погромче|тише|громче|ярче|темнее)|"
                        r"потише|погромче|громкость|яркость|включи\s+(?:т[её]мн|светл|музык))", x, re.I) for x in parts):
        return None   # режем сами, только если есть управление Маком
    out = []
    for x in parts:
        if DEICTIC.search(x) or re.search(r"\bтам\b|\bтуда\b", x, re.I) or len(x.split()) > 7:
            return None
        if out and re.search(r"ютуб|youtube", out[-1], re.I) and re.match(r"(найди|поищи|включи)\s+(?!на\s|в\s)", x, re.I):
            x = re.sub(r"^(найди|поищи|включи)\s+", r"\1 на ютубе ", x, flags=re.I)   # «открой ютуб и найди музыку» — там же
        cmd = open_app(x)
        if not cmd:
            f = fast(x)
            if f != "chain" or router.compound(x):
                return None
            cmd = x
        out.append(cmd)
    return out


def fast(text: str, state: dict | None = None) -> str | None:
    """Решение без мозга: 'chain' (точная команда → регулярки), 'chat' (чистый разговор) или None (спросить мозг)."""
    import intents
    import router
    t = text.strip()
    if not t:
        return "chain"
    try:   # 21.12 r3: подписи-галлюцинации распознавания («Субтитры сделал DimaTorzok») — не дело для агента
        import voice_asr
        if voice_asr.HALLU.match(t):
            return "chat"
    except Exception:  # noqa: BLE001
        pass
    if re.match(r"^(?:альтрон[,\s]+)?запомни(?:те)?\s*:?\s*(?:эти\s+|следующие\s+)?(?:слова|числа|цифры|список|последовательность|буквы)\b", t.lower()) \
            and (re.match(r"^(?:альтрон[,\s]+)?запомни(?:те)?\s*:?\s*(?:эти\s+|следующие\s+)?(?:слова|числа|цифры|последовательность|буквы)\b", t.lower()) or re.search(r"\b(?:назови|скажи|повтори|перечисли|какое|какой|какая|сколько|сумм\w*|посчитай|сложи|в обратном|с конца|"
                          r"по порядку|по алфавиту|перв\w+|втор\w+|треть\w+|четв[её]рт\w+|последн\w+)\b", t.lower())):
        return "chat"   # 21.12 opt: «запомни слова… назови третье с конца» — задача на память разговора, а не факт о хозяине («Запомнил.»)
    if state and (state.get("pending") or state.get("install_pending") or state.get("_choice") or state.get("_form")):
        return "chain"   # ждём «да/нет», номер варианта или поле формы
    if t.startswith(("$", "/Users/", "~/", "http://", "https://")):
        return "chain"
    import understand
    if understand.not_command(t):
        return "chat"    # 21.12 аудит #50/#72: «не делай громче», «тише едешь — дальше будешь» — не исполнять
    if re.fullmatch(r"(?:(?:а|и|ну)\s+)?(?:теперь\s+)?(?:ещ[её]|еще)\s+(?:(?:чуть|немного|чуть-чуть)\s+)?(?:по)?(?:громче|тише|ярче|темнее)[.!]*",
                    t.lower()):
        return "chain"   # 21.12 аудит #51: «ещё громче» — команда, а не болтовня
    import task_agent
    if re.match(r"^(переименуй|удали)\s+(это|его|её|ее)\b", t, flags=re.I):   # 03.12: «переименуй его/удали это» — на последний объект
        try:
            import dialog_tools
            if dialog_tools.has_last():
                return "chain"
        except Exception:  # noqa: BLE001
            pass
    if re.search(r"\bв (?:этом|моём|моем|текущем) (?:репо\w*|проекте)|\bв (?:этой|моей|текущей) папке", t, re.I) and ACT_FILE.search(t):
        return "agent"   # 21.12 r3 стенд: «посчитай файлы в этом репо и скажи их имена» уходило в беседу
    if task_agent.DEICTIC_CMD.search(t):
        return "agent"   # «открой это», «otkroy eto», «isprav ego» — про то, о чём говорили
    try:
        import jx   # 02.12: команды новых модулей ядра (расход моделей, цели, фон, характер…) — в цепочку, не в беседу
        if jx.claims(t):
            return "chain"
    except Exception:  # noqa: BLE001
        pass
    if intents.latin(t) and not LATCMD.search(t) and len(t) < 200:
        return "chat"    # 02.12: латиница без единого слова-дела (шум голоса, «kak ti», узбекская болтовня) — сразу беседа, без мозга 2–4 с
    if intents.latin(t):
        return None      # транслит / узбекский / английский — всегда через мозг (раньше to_russian, тоже мозг)
    if router.compound(t):
        return None      # «открой хром, зайди в ютуб» — целиком
    p = intents.norm(t)
    words = len(p.split())
    if re.match(r"^расскажи\s+(?:мне\s+)?(?:о|об|про)\s", p) and not TALK_NOT.search(t) and not re.search(r"новост|погод|канал|ютуб|youtube", p):
        return "chat"    # 21.12 r3: «расскажи о линкоре «Айова»» — рассказ, без мозга-переводчика (+2 с)
    if re.match(r"^(?:а\s+)?(?:когда|во сколько|какого числа|где)\s+у\s+меня\s+\S", p) and \
            not re.search(r"заметк|календар|встреч|созвон|событи|напоминан|будильник|завтра|сегодня|на неделе", p):
        return "chat"    # 21.12 r3 (просьба r3-memory): «когда у меня экзамен по вождению» уходило в поиск по Заметкам — факт в памяти
    if HOWTO.match(p):
        return "chat"    # 21.12 r3 стенд: «как включить тёмную тему на айфоне» включало тему на Маке — это вопрос «как»
    m = OPEN.match(p)
    if m and words <= 4:
        return "chain" if _known_open(m.group(2)) or p in _exact() else None   # «открой рот» / «открой портфолио» — мозгу
    if SKILLQ.search(p):
        return "chain"   # 21.12 r3: «какой у меня ip», «миллион сум в долларах» уходили в беседу — это навыки
    _nums = len(re.findall(r"\d+|\b(?:один|одн|два|две|три|четыр|пят|шест|сем|"
                                                                          r"восем|девят|десят|сто|тысяч|миллион)", t, re.I))   # 21.12 opt: чисел во фразе (цифры и числительные)
    if WORD_PROBLEM.search(t) and len(t.split()) >= 10 and _nums >= 2 \
            and not ACT.search(t) and not router.REMIND.search(t) \
            and (_nums >= 3 or not __import__("apple_pim").match(t)) and not re.match(r"^\s*(?:открой|запусти|сделай|создай|удали|поставь|напомни|отправь|"
                                                     r"найди|включи|выключи|покажи|скачай|выложи|позвони|запиши|добавь|переведи)\b", t, re.I):
        return "chat"    # 21.12 opt: задача словами («Ролик длится 58 с…, сколько минут…») — слова «ролик/канал/цен» давали
        # мозг-переводчик 2,5–3 с до ответа (12 из 60 вопросов hard60); без глагола-действия это вопрос, а не команда.
        # Стоит до apple_pim: «…сколько телефонов осталось?» отвечало «В Контактах нет „осталось“».
    import apple_pim
    if apple_pim.match(t) or router.REMIND.search(t) or router.HARD.search(t):
        return "chain"
    if re.search(r"(сделай|поставь|создай|добавь)\s+(мне\s+)?напоминани", t, re.I):
        return "chain"
    if re.match(r"^(?:(?:сделай|поставь|убавь|прибавь)\s+)(?:(?:чуть|немного|чуть-чуть|чуть чуть)\s+)?"
                r"(?:громкость|яркость|звук|потише|погромче|тише|громче|ярче|темнее)\b", p):
        return "chain"   # 21.12 r3: «поставь громкость на 40», «сделай чуть-чуть потише, жена спит» — мозгу 4 с
    if re.match(r"^(напечатай|набери|введи текст|нажми|громкость|яркость)\b", p):
        return "chain"   # 01.12: «напечатай привет как дела» уходило в беседу (нет слова-триггера)
    if p in _exact():
        return "chain"   # слово в слово команда из каталога («как там мак», «сколько видео в папке»)
    if words <= 3 and not DEICTIC.search(p):
        return "chain"   # «громче», «статус выкладки», «что у конкурентов»
    if HOWQ.match(p) and not HOWQ_NOT.search(p):
        return "chat"    # 21.12 fast: «как в питоне прочитать файл построчно» — вопрос «как», мозг-переводчик (+1,6–2 с) не нужен
    if re.search(r"сводк", p) and re.search(r"\b(не\s+)?(присылай|отправляй|делай|включи|выключи|отключи)\b", p):
        return "chain"   # 21.12 opt №139: «присылай сводку в 9:00» — команда supervisor, а не беседа (слова нет в TRIGGERS)
    if not router.TRIGGERS.search(t) and not ACT.search(t):
        # 21.12 opt №131: «переключи на следующую песню», «позвони маме по фейстайму» — повелительный глагол в начале,
        # которого нет в TRIGGERS: это может быть команда — решает мозг-переводчик (~0,8 с), а не сразу беседа
        lead = re.sub(r"^(?:(?:альтрон|а|ну|слушай|пожалуйста|давай|теперь)[,\s]+)+", "", p).split()
        w0 = lead[0].strip(",.!?") if lead else ""
        if lead and len(lead) >= 2 and task_agent.IMPERATIVE.search(w0) and not task_agent.CHATTY.match(w0) \
                and (not re.search(r"(?:ой|ый|ий|ть|ться)$", w0) or re.match(r"(?:от|за|у|по|при|пере)(?:крой|мой|строй|покой|двой|трой)$|(?:крой|строй)$", w0)) \
                and not w0.endswith("ии") \
                and not re.match(r"^(?:если|при|корень|сами|пусть|опять|теперь|вчера|очень|семь|восемь|пять|шесть|девять|десять|\w+дцать)$", w0) \
                and not TALK.search(t) and not re.match(r"^(?:расскажи|объясни|придумай|сочини|посоветуй|подскажи|опиши|представь|"
                                                        r"назови|перечисли|сравни|переведи|повтори|спой|пошути|угадай|продолжи|ответь)\b", w0):
            return None
        return "chat"    # вопрос/разговор без единого слова-команды: регулярки его не поймают
    if TALK.search(t) and not TALK_NOT.search(t):
        return "chat"    # 20.12: «дай идеи для YouTube канала», «почему…», «объясни…» — ясная беседа, мозг-переводчик (+2 с) не нужен
    return None


SYS = (
    "Ты понимаешь фразы хозяина голосового помощника Альтрон на Mac. Фраза бывает транслитом с опечатками "
    "(ywe lute sdelay = ещё лучше сделай, okra/otkroy = открой, teto/eto = это, viloji = выложи), по-узбекски, по-английски или криво распознанным голосом.\n"
    "ru — фраза обычным русским кириллицей (имена, пути, ссылки не меняй).\n"
    "kind: skill — простая команда из каталога ниже (открыть программу/сайт/чат/локальный хост, громкость, яркость, музыка, "
    "напоминание, выкладка видео на свой канал, отчёт по каналу, поиск); "
    "agent — действие на компьютере без готовой команды: создать/изменить/запустить/исправить/улучшить файлы, код, сайт, "
    "портфолио, проект, открыть папку проекта или свой сайт, установить/скачать что угодно (плагин, программу, репозиторий), терминал, «это/его» про прошлое; "
    "«придумай/сочини/напиши» название, идею, текст, стих, совет — chat (ответить словами), не agent.\n"
    "Отчёт/анализ/состояние Mac, «доложи о системе», «какие процессы идут» — skill «как там мак».\n"
    "«светлую/тёмную» (тема, режим) — это тема оформления: «включи светлую тему»/«включи тёмную тему», НЕ яркость (ярче/темнее — только про экран/яркость).\n"
    "chat — вопрос, совет, объяснение, погода, шутка, ругань, жалоба, переносный смысл («открой рот»), бессвязный шум.\n"
    "command — для skill: если фраза уже понятная русская команда — сама фраза дословно (не подменяй похожей: «закрой» ≠ «спрячь»); "
    "иначе короткая команда в форме каталога с параметрами; несколько действий — список commands; иначе \"\".\n"
    "Только JSON, kind первым: {\"kind\":\"skill|agent|chat\",\"command\":\"…\",\"commands\":[],\"ru\":\"…\"}\nКаталог: ")


def _context(n: int = 4) -> str:
    try:
        import task_agent
        h = task_agent._hist(n)
    except Exception:  # noqa: BLE001
        h = []
    return "\n".join(("Хозяин: " if m.get("role") == "user" else "Альтрон: ") + re.sub(r"\s+", " ", m.get("content", ""))[:200]
                     for m in h)


def _ask(sys_: str, user: str, timeout: float):
    if ASK is not None:
        return ASK(sys_, user, timeout)
    import netwatch
    if netwatch.is_offline() or netwatch.egress_down():   # 21.12 opt: быстрый сторож голоса — не ждать облако 2,5–4,6 с
        return None
    return _race(sys_, user, timeout)


_HTTP: dict = {}
_WARM_T = [0.0]


def warm() -> None:
    """06.12: пока хозяин говорит — открыть соединения понимания (Anthropic, Groq) заранее; не чаще раза в 30 с, фоном."""
    if time.time() - _WARM_T[0] < 30:
        return
    _WARM_T[0] = time.time()

    def go():
        import httpx
        if "c" not in _HTTP:
            _HTTP["c"] = httpx.Client(limits=httpx.Limits(keepalive_expiry=90))
        for u in ("https://api.anthropic.com/", "https://api.groq.com/"):
            try:
                _HTTP["c"].head(u, timeout=4)
            except Exception:  # noqa: BLE001
                pass
    threading.Thread(target=go, daemon=True).start()


def _one(prov, sys_: str, user: str, timeout: float):
    import httpx
    import intents
    url, key, model, extra = prov
    try:
        if "c" not in _HTTP:   # 06.12: одно тёплое соединение (keep-alive) вместо нового TLS на каждую фразу: −0,3–0,6 с
            _HTTP["c"] = httpx.Client(limits=httpx.Limits(keepalive_expiry=90))
        if "api.anthropic.com" in url:
            # 21.12 opt: родной /v1/messages вместо совместимого входа — без скрытого мышления и с кэшем подсказки на час.
            # Замер на 80 фразах, которые идут в мозг-переводчик (Sonnet): 74/80 → 77/80, медиана 1,29 → 0,76 с,
            # 90% 2,19 → 0,89 с, без ответа 2 → 0.
            import claude_fast
            body = {"model": model, "max_tokens": extra.get("max_tokens", 400),
                    "system": [{"type": "text", "text": sys_, "cache_control": {"type": "ephemeral", "ttl": claude_fast.CACHE_TTL}}],
                    "messages": [{"role": "user", "content": user}]}
            off = claude_fast.NO_THINK.get(next((k for k in claude_fast.NO_THINK if k in model), ""))
            if off and model not in claude_fast._THINK_BAD:
                body["thinking"] = off
            r = _HTTP["c"].post(claude_fast.URL, timeout=httpx.Timeout(timeout, connect=min(timeout, 1.5)), json=body,
                                headers={"x-api-key": key.read_text().strip(), "anthropic-version": "2023-06-01"})
            if r.status_code in (401, 402, 403, 404, 429, 529):
                _OFFM[model] = time.time() + (3600 if "credit" in r.text else 60)
                return None
            r.raise_for_status()
            txt = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
            a, b = txt.find("{"), txt.rfind("}")
            return json.loads(txt[a:b + 1] if a >= 0 and b > a else txt)
        r = _HTTP["c"].post(url, timeout=httpx.Timeout(timeout, connect=min(timeout, 1.5)),
                       headers={"Authorization": "Bearer " + key.read_text().strip()},
                       json={"model": model, **({} if "anthropic" in url else {"response_format": {"type": "json_object"}}),
                             **extra, "messages": [{"role": "system", "content": sys_}, {"role": "user", "content": user}]})
        if r.status_code in (401, 402, 403, 404, 429):
            _OFFM[model] = time.time() + (3600 if ("insufficient_quota" in r.text or "credit" in r.text)
                                          else 600 if "per day" in r.text or "TPD" in r.text else 60)
            return None
        r.raise_for_status()
        txt = r.json()["choices"][0]["message"]["content"] or ""
        a, b = txt.find("{"), txt.rfind("}")
        return json.loads(txt[a:b + 1] if a >= 0 and b > a else txt)
    except Exception:  # noqa: BLE001
        return None


HEDGE = 1.0   # через сколько секунд без ответа звать второй мозг параллельно (Sonnet ~1,2–1,7 с, Haiku ~1,3 с)


_OFFM: dict[str, float] = {}   # модель → до какого времени не трогать (лимит / нет ключа)


def _provs():
    import intents
    g = "https://api.groq.com/openai/v1/chat/completions"
    ex = {"temperature": 0, "max_tokens": 250, "reasoning_effort": "low"}
    gem = [p for p in intents.FALLBACK if "gemini" in p[2]]
    rest = [p for p in intents.FALLBACK if "gemini" not in p[2] and "gpt-5" not in p[2]]
    # 01.12 замер tools/meaning_models.py (188 фраз хозяина): Sonnet 5.5 86% / 1,2 с, Haiku 77%, Gemini lite — лимит бесплатного.
    # Понимание — сначала самая точная быстрая облачная (Sonnet); Groq — запасной (его лимит нужен живому голосу).
    son = (intents.API / "Anthropic" / "api_key.txt")
    first = [("https://api.anthropic.com/v1/chat/completions", son, "claude-sonnet-5-5", {"max_tokens": 400})] if son.exists() else []
    hai = [x for x in rest if "haiku" in x[2]]
    return first + hai + [(g, intents.KEY, "openai/gpt-oss-20b", ex)] + gem + [x for x in rest if x not in hai]


def _race(sys_: str, user: str, timeout: float):
    """Порядок _provs(): Sonnet → Haiku → Groq 20b → Gemini → прочие. Нет ответа за HEDGE (1,0 с) — параллельно следующий. Первый побеждает."""
    now = time.time()
    provs = [p for p in _provs() if _OFFM.get(p[2], 0) <= now and p[1].exists()][:4]
    if not provs:
        return None
    end = now + timeout
    box: list = []
    done = threading.Event()
    left = [0]

    def go(p):
        d = _one(p, sys_, user, max(0.3, end - time.time()))
        with _lock:
            left[0] -= 1
            if isinstance(d, dict) and not box:
                box.append(d)
            if box or left[0] <= 0:
                done.set()

    for i, p in enumerate(provs):
        with _lock:
            left[0] += 1
            if not box:
                done.clear()
        threading.Thread(target=go, args=(p,), daemon=True).start()
        wait = HEDGE if i == 0 else (end - time.time()) / 2
        if done.wait(max(0.0, min(wait, end - time.time()))) and box:
            return box[0]
        if time.time() >= end:
            break
    done.wait(max(0.0, end - time.time()))
    return box[0] if box else None


def _parse(data, text: str) -> dict | None:
    if not isinstance(data, dict) or data.get("kind") not in KINDS:
        return None
    ru = str(data.get("ru") or "").strip() or text.strip()
    cmd = str(data.get("command") or "").strip()
    many = [str(x).strip() for x in (data.get("commands") or []) if str(x).strip() and "{" not in str(x)]
    if len(many) > 1:
        cmd = " ;; ".join(many[:4])
    kind = data["kind"]
    if kind == "skill" and ("{" in cmd or cmd.lower() == "none"):
        cmd = ""
    if kind == "skill" and not cmd:
        cmd = ru
    return {"kind": kind, "ru": ru, "cmd": cmd if kind == "skill" else ""}


def _embed_route(t: str) -> str | None:
    """Эмбеддинг-интент (или составная команда из таких частей) с правилом «уверенность × вред». None — решит мозг."""
    try:
        import agent_kit
        import intent_embed
        if DEICTIC.search(_key(t)):
            return None   # «это/его» — зависит от разговора
        parts = agent_kit.split_compound(t)
        if len(parts) > 4:
            return None
        hits = [intent_embed.decide(p) for p in parts]
        if not all(hits):
            return None
        return " ;; ".join(h["cmd"] for h in hits)
    except Exception:  # noqa: BLE001
        return None


PAST_TALK = re.compile(r"\b(?:мы\s+же\s+(?:договорились|договаривались|решили|обсуждали|говорили)|я\s+же\s+(?:говорил|просил|рассказывал|сказал)"
                       r"|что\s+я\s+(?:просил|говорил|рассказывал)|(?:как|о\s+ч[её]м)\s+мы\s+договорились|ты\s+же\s+обещал)\b")


def _not_cmd(t: str) -> bool:
    try:
        import understand as _u
        return _u.not_command(t)
    except Exception:  # noqa: BLE001
        return False


def understand(text: str, state: dict | None = None, timeout: float = 4.0, force: bool = False) -> dict:
    """→ {"kind": chain|chat|skill|agent, "ru", "cmd", "via": fast|cache|llm|offline, "ms"}."""
    t0 = time.time()
    t = text.strip()
    res = {"kind": "chain", "ru": t, "cmd": "", "via": "fast"}
    app = None if force or (state and state.get("pending")) else open_app(t)
    if app:
        res.update(kind="skill", ru=app, cmd=app, how="app", ms=int((time.time() - t0) * 1000))
        return res
    _tl = t.lower().replace("ё", "е")
    if re.search(r"\bв\s+(?:делах|планах|списке\s+дел)\b|\b(?:я\s+)?(?:уже\s+)?(?:закончил|сделал|сдал)\b.*\?$", _tl) and not re.search(
            r"ютуб|youtube|yutub|выклад|vyklad|шортс|канал|загруз|zagruz|очеред", _tl):   # 21.12 r3: «видео про Хуфу ещё в делах?» — дела, не автовыкладка
        res.update(kind="chat", ms=int((time.time() - t0) * 1000))
        return res
    if PAST_TALK.search(t.lower().replace("ё", "е")):   # 21.12 r3-memory: «мы же договорились…» — вопрос о прошлом разговоре,
        res.update(kind="chat", ms=int((time.time() - t0) * 1000))   # не календарь/напоминание из кэша смысла
        return res
    f = None if force else fast(t, state)
    if f is None and not force and not (state and (state.get("pending") or state.get("install_pending"))):
        parts = split_cmds(t)
        if parts:
            res.update(kind="skill", cmd=" ;; ".join(parts), how="split", ms=int((time.time() - t0) * 1000))
            return res
    if f in ("chain", "chat") and not (state and (state.get("pending") or state.get("install_pending"))) \
            and not t.startswith(("$", "/", "~", "http")) and not _not_cmd(t):   # аудит #50: «не делай громче» эмбеддинг не превращает в «громче»
        import intents
        if intents.norm(t) not in _exact():
            cmd = _embed_route(t)   # «сделай погромче», «убавь звук и следующая песня» — регулярки/беседа их не поймут
            if cmd:
                res.update(kind="skill", cmd=cmd, via="fast", how="embed", ms=int((time.time() - t0) * 1000))
                return res
    if f:
        res["kind"] = f
        res["ms"] = int((time.time() - t0) * 1000)
        return res
    k = _key(t)
    short = len(k.split()) <= 2 or bool(DEICTIC.search(k))   # зависит от разговора — не кэшировать
    if not short:
        with _lock:
            hit = _load().get(k)
        if hit and time.time() - hit[3] < 7 * 86400 and (len(hit) > 4 and hit[4] == _ver()):
            res.update(kind=hit[0], ru=hit[1], cmd=hit[2], via="cache", ms=int((time.time() - t0) * 1000))
            return res
    fastpath = _embed_route(t)   # 02.12 (Priler): типовая команда другими словами — без мозга, < 0,3 с
    if fastpath:
        res.update(kind="skill", ru=t, cmd=fastpath, via="embed", ms=int((time.time() - t0) * 1000))
        return res
    import intents
    catalog = "; ".join(c for c, _ in intents.CATALOG)
    ctx = _context() if short else ""
    import agent_kit
    data = _ask(agent_kit.prompt("meaning", SYS) + catalog, (f"Разговор:\n{ctx}\n\n" if ctx else "") + f"Фраза: {t}", timeout)
    p = _parse(data, t)
    if not p:
        res.update(via="offline", ms=int((time.time() - t0) * 1000))
        return res
    if p["kind"] == "skill" and " ;; " not in p["cmd"]:
        import intents
        m = OPEN.match(intents.norm(p["cmd"]))
        if m and intents.norm(p["cmd"]) not in _exact() and not _known_open(m.group(2)) \
                and not re.search(r"папк|загрузк|рабоч|документ|ютуб|youtube|чат|хост|дашборд", m.group(2), re.I):
            p.update(kind="agent", cmd="")   # «открой портфолио-алтрон»: не программа и не сайт — это проект, агенту
    res.update(p, via="llm", ms=int((time.time() - t0) * 1000))
    if p["kind"] == "skill" and p["cmd"] and " ;; " not in p["cmd"] and not short and not _TEST[0]:
        try:   # мозг понял как команду каталога — запомнить формулировку: в следующий раз без мозга
            import intent_embed
            intent_embed.learn(t, p["cmd"])
        except Exception:  # noqa: BLE001
            pass
    if not short:
        with _lock:
            _load()[k] = [p["kind"], p["ru"], p["cmd"], int(time.time()), _ver()]
            _save()
    return res


def will_ask(text: str, state: dict | None = None) -> bool:
    """Пойдёт ли understand() к мозгу-переводчику (нет быстрого решения и нет кэша). 20.12: listen в этом случае
    заранее запускает ответ беседы — если переводчик скажет «chat», первое слово звучит на 1–2 с раньше."""
    t = text.strip()
    try:
        import intents
        # 21.12 opt: латиницу (узбекский, транслит) больше не исключаем — переводчик на ней 0,7–2,1 с (журнал: до 4,4 с),
        # замер 8 фраз: первое слово медиана 1,70 → 1,01 с, максимум 3,09 → 2,14 с; команду заготовка не озвучит (fits/STREAM)
        if not t or (state and (state.get("pending") or state.get("_routing") or state.get("_agent"))):
            return False
        if open_app(t) or fast(t, state) is not None:
            return False
        k = _key(t)
        if len(k.split()) > 2 and not DEICTIC.search(k):
            with _lock:
                hit = _load().get(k)
            if hit and time.time() - hit[3] < 7 * 86400 and len(hit) > 4 and hit[4] == _ver():
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


def forget(text: str) -> None:
    with _lock:
        if _load().pop(_key(text), None) is not None:
            _save()


# ---------- проверка на реальных фразах ----------
def check(live: bool = False, verbose: bool = True) -> tuple[int, int, list]:
    """Прогон core/meaning_cases.py. live — настоящий мозг (и запись фикстуры), иначе — по фикстуре, без сети."""
    global ASK
    from meaning_cases import CASES
    fx = {}
    try:
        fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    old_ask, old_mem = ASK, dict(_mem)
    cur = {}

    def stub(sys_, user, timeout):
        if live:
            import intents
            d = _race(sys_, user, timeout)
            if isinstance(d, dict):
                fx[cur["k"]] = d
            return d
        return fx.get(cur["k"])

    ASK = stub
    _TEST[0] = True
    _mem.clear()
    _mem["__off__"] = ["chain", "", "", 0]   # не читать боевой кэш
    ok, fails, rows = 0, [], []
    try:
        for phrase, want in CASES:
            cur["k"] = _key(phrase)
            if live and rows and rows[-1][4] == "llm":
                time.sleep(2)   # живой прогон: темп человека, а не 50 запросов в минуту (у Gemini лимит в минуту)
            import intents   # латиница приходит только текстом (ждём до 4 с), кириллица может быть голосом (1,8 с)
            r = understand(phrase, {}, timeout=(4.0 if intents.latin(phrase) else 1.8) if live else 4.0)
            got = "skill" if r["kind"] == "chain" else r["kind"]
            good = got in want.split("|")
            ok += good
            rows.append((phrase, want, got, r.get("cmd") or "", r["via"], r.get("ms", 0)))
            if not good:
                fails.append(rows[-1])
    finally:
        ASK = old_ask
        _TEST[0] = False
        _mem.clear()
        _mem.update(old_mem)
    if live:
        FIXTURE.write_text(json.dumps(fx, ensure_ascii=False, indent=1), encoding="utf-8")
    if verbose:
        for ph, want, got, cmd, via, ms in rows:
            mark = "✅" if got in want.split("|") else "❌"
            print(f"{mark} {ph[:60]:60} {want:12} → {got:5} {via:7} {ms:5} мс  {cmd[:40]}")
        llm = [r[5] for r in rows if r[4] == "llm"]
        print(f"\nИтог: {ok}/{len(CASES)} ({100 * ok // len(CASES)}%)"
              + (f"; мозг: {len(llm)} вызовов, медиана {sorted(llm)[len(llm) // 2]} мс, макс {max(llm)} мс" if llm else ""))
    return ok, len(CASES), fails


# 20.12 вечер: проверочный набор «открой <приложение>» — падежи, ослышки, узбекский, и фразы, которые НЕ приложения.
# (фраза после имени, ожидаемое приложение или None)
OPEN_CASES = [
 ("открой Safari", "Safari"), ("от Кройсафари.", "Safari"), ("от крой сафари", "Safari"), ("открой сафари.", "Safari"), ("аткрой сафари", "Safari"),
 ("открой сообщение.", "Messages"), ("открой сообщения", "Messages"), ("открой сообщении", "Messages"), ("запусти сообщения", "Messages"),
 ("открой приложение сообщения", "Messages"), ("открой калькулятор", "Calculator"), ("открой калькулятора", "Calculator"), ("открой кулькулятор", "Calculator"),
 ("открой-ка калькулятор", "Calculator"), ("открой заметки", "Notes"), ("открой заметку", "Notes"), ("открой, пожалуйста, заметки", "Notes"),
 ("открой терминал", "Terminal"), ("запусти терминал!", "Terminal"), ("открой финдер", "Finder"), ("открой файндер", "Finder"),
 ("открой настройки", "System Settings"), ("открой настройку", "System Settings"), ("открой календарь", "Calendar"), ("открой почту", "Mail"),
 ("открой мне фейстайм", "FaceTime"), ("открой напоминания", "Reminders"), ("открой карты", "Maps"),
 ("открой каль", "Calculator"), ("открой сафа", "Safari"), ("открой терми", "Terminal"),   # 21.12 r3: обрыв распознавания
 ("safari ni och", "Safari"), ("Safarini och", "Safari"), ("kalkulyatorni och", "Calculator"), ("otkroy safari", "Safari"), ("open Safari", "Safari"),
 # не приложения — быстрый путь молчит
 ("открой сообщение от мамы", None), ("открой последнее видео на канале", None), ("открой чат", None), ("открой файл отчёт", None),
 ("открой дверь", None), ("открой нас", None), ("открой кал", None), ("открой ютуб", None), ("открой сайт олх", None), ("открой", None),
]


def check_open(verbose: bool = True) -> tuple[int, int]:
    """Быстрый путь «открой X»: venv/bin/python core/meaning.py --open"""
    try:
        import voice_asr
        fix = voice_asr.fix_words
    except Exception:  # noqa: BLE001
        fix = lambda x: x  # noqa: E731
    ok = 0
    for ph, want in OPEN_CASES:
        got = open_app(fix(ph))
        got = got[7:] if got else None
        ok += got == want
        if verbose and got != want:
            print(f"❌ {ph:40} ждали {want} → {got}")
    if verbose:
        print(f"«открой X»: {ok}/{len(OPEN_CASES)}")
    return ok, len(OPEN_CASES)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if "--open" in sys.argv:
        check_open()
    else:
        check(live="--live" in sys.argv)
        check_open()

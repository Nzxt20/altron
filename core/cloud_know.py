"""21.12 own-brain r2: хорошие ответы облака → в память Альтрона для ПОИСКА (brain.add kind='cloud').

В веса (обучение altron-14b) они не идут: условия Claude/Gemini/OpenAI/Grok запрещают учить на их ответах
свои модели. tools/own_brain_data.py берёт знания только из kind='wiki'/ru.wikipedia, learn.pairs() пропускает
реплики с пометкой ·Claude/·Gemini/·OpenAI — так что kind='cloud' в обучение не просачивается.
"""
from __future__ import annotations

import re
import threading

_ASK = re.compile(r"\?\s*$|^(?:(?:альтрон|слушай|а|и|скажи)[,\s]+)*(кто|что|как|когда|где|куда|откуда|какой|какая|какое|"
                  r"какие|каков\w*|сколько|почему|зачем|чем|чей|чья|объясни|расскажи|опиши|сравни|в ч[её]м|правда ли|"
                  r"можно ли|нужно ли|стоит ли|что такое|kim|nima|qanday|qachon|qayer\w*|nega|necha)\b", re.I)
_BAD = re.compile(r"не знаю|не могу|не удалось|нет доступа|ошибк|извин|попробуй(те)? позже|```|\bоткрываю\b|\bзапускаю\b|"
                  r"запомнил|напомню|таймер|будильник", re.I)
# 21.12 r3-memory: «не знаю» в любом месте ответа, отказы и догадки — не знание
_UNSURE = re.compile(r"не знаю|не уверен|нет (?:точн\w+ |достоверн\w+ |актуальн\w+ )?(?:информаци|данных|сведений)|не наш[её]л|"
                     r"к сожалению|не располага|затрудняюсь|не могу (?:сказать|точно|ответить)|уточн(?:ю|и|ите)\b|сложно сказать|"
                     r"трудно сказать|не помню|i don'?t know|not sure|as an ai|как (?:ии|языковая модель)", re.I)
_HEDGE = re.compile(r"\b(?:возможно|вероятно|наверное|наверно|предполож\w+|может быть|скорее всего|если не ошибаюсь)\b", re.I)
# вопрос о «сейчас» (курс, погода, новости, цены): ответ быстро устаревает и часто выдуман
_FRESH = re.compile(r"\b(?:сегодня|сейчас|завтра|вчера|на днях|в этом (?:году|месяце)|новост\w*|курс\w*|погод\w*|цен(?:а|ы|у|е|ой|ам|ами|ах)|"
                    r"сколько стоит|стоимост\w*|bugun|hozir|kurs|narx\w*)\b", re.I)
# личное: вопрос о себе или о родне/знакомых; ответ с «твой…/по памяти», номерами, почтой, адресом, доходом
_MINE = re.compile(r"(?<!\w)(?:я|мне|меня|мной|мною|мой|моя|моё|мое|мои|мою|моего|моём|моем|моих|моим|моими|моей|моему|"
                   r"нам|нас|наш\w*|men|mening|menga|meni|bizning)(?!\w)", re.I)
_KIN = re.compile(r"\b(?:мам\w*|пап\w*|мат[еь]\w*|отц\w*|отец|брат\w*|сестр\w*|сын\w*|доч\w*|жен[аеуыо]\w*|муж\w*|бабушк\w*|"
                  r"дедушк\w*|т[её]т\w*|дяд\w*|друг\w*|подруг\w*|коллег\w*|начальник\w*|клиент\w*|сосед\w*|"
                  r"телефон\w*|номер\w*|почт\w*|адрес\w*|email|e-mail)\b", re.I)
_YOURS = re.compile(r"(?<!\w)(?:твой|твоя|твоё|твое|твои|твоего|твоей|твоему|твоих|твоим|у тебя|"
                    r"ты (?:жив|работа|зарабат|получа|говорил|рассказ|упомина)\w*|по памяти|в памяти|из памяти)(?!\w)", re.I)
_PII = re.compile(r"\+?\d[\d\s().-]{7,}\d|[\w.+-]+@[\w-]+\.\w+|\b(?:ул\.|улиц\w+|проспект\w*|переул\w+|кв\.|квартир\w+|"
                  r"махалл\w+|дом\s*№?\s*\d+|доход\w*|зарплат\w*|долг\w*|кредит\w*|диагноз\w*)", re.I)
CLOUD = {"anthropic", "gemini", "openai", "xai", "groq", "openrouter", "free"}
OPEN_MODEL = re.compile(r"altron-|qwen|llama|gpt-oss|mistral|gemma|deepseek|nemotron", re.I)
MAX_CLOUD = 5000      # больше записей облака не копим
_SEEN: set = set()
_SEEN_LOCK = threading.Lock()


def private(q: str, a: str) -> bool:
    """Правда — пара касается личного хозяина или людей из его жизни: в общую базу знаний не кладём."""
    if _MINE.search(q) or _KIN.search(q) or _YOURS.search(a) or _PII.search(q) or _PII.search(a):
        return True
    try:
        import owner as OWN
        me = OWN.name().lower().replace("ё", "е")[:5]
        if len(me) >= 4 and me in (q + " " + a).lower().replace("ё", "е"):
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def unsure(a: str) -> bool:
    """Правда — ответ «не знаю», отказ или догадка: выдумка не должна стать «знанием»."""
    return bool(_BAD.search(a[:300]) or _UNSURE.search(a) or len(_HEDGE.findall(a)) >= 2 or _HEDGE.match(a.strip()))


def qkey(q: str) -> str:
    """Ключ вопроса для дублей: без обращений, знаков и регистра."""
    t = re.sub(r"^(?:(?:альтрон|слушай|скажи|а|и|ну|подскажи|расскажи(?: мне)?)[,\s]+)+", "",
               (q or "").lower().replace("ё", "е").strip())
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", t)).strip()[:120]


def exists(key: str) -> bool:
    """Такой же или почти такой же вопрос (слова совпадают на 80%) уже лежит как kind='cloud', либо база полна."""
    import brain
    with brain._lock, brain._db() as con:
        if con.execute("SELECT 1 FROM docs WHERE kind='cloud' AND title=? LIMIT 1", (key,)).fetchone():
            return True
        titles = [r[0] for r in con.execute("SELECT title FROM docs WHERE kind='cloud' ORDER BY id DESC LIMIT ?", (MAX_CLOUD,))]
    if len(titles) >= MAX_CLOUD:
        return True
    kw = set(key.split())
    for t in titles:
        tw = set((t or "").split())
        if kw and tw and len(kw & tw) / len(kw | tw) >= 0.8:
            return True
    return False


def worth(q: str, a: str) -> bool:
    q, a = (q or "").strip(), (a or "").strip()
    return 8 <= len(q) <= 400 and 60 <= len(a) <= 2500 and bool(_ASK.search(q)) and not unsure(a) \
        and not _FRESH.search(q) and not private(q, a)


def store(q: str, a: str, provider: str, model: str = "") -> int:
    """Записать пару сразу (без потока). 0 — не записано: секрет, личный факт хозяина или дубль."""
    import time

    import brain
    q, a = (q or "").strip(), (a or "").strip()
    if not (brain.safe_fact(q) and brain.safe_fact(a)) or brain.private_hits(q + "\n" + a):
        return 0
    key = qkey(q)
    if not key or exists(key):
        return 0
    for i in range(4):          # база бывает занята долгой записью другого процесса — пробуем ещё
        try:
            return brain.add("cloud", f"{provider}:{model}".strip(":"), key, f"Вопрос: {q}\nОтвет: {a}", origin=f"cloud:{provider}")
        except Exception as e:  # noqa: BLE001
            if "locked" not in str(e) or i == 3:
                raise
            time.sleep(20 * (i + 1))
    return 0


def keep(q: str, a: str, provider: str, model: str = "") -> bool:
    """Сохранить пару «вопрос — ответ облака» как знание для поиска. В фоне, без ошибок наружу."""
    # 21.12 аудит: в «знания облака» — только ответы облачных моделей. Свой мозг (own/local altron-14b, qwen) и ответы
    # навыков (model="command") сюда не идут: иначе догадки своей модели и выход команд становились «знанием».
    if (provider or "").lower() not in CLOUD or OPEN_MODEL.search(model or ""):
        return False
    if not worth(q, a):
        return False
    try:
        import brain
        if brain.learning_off(q):          # стенд/selftest: проверяем здесь — признак теста живёт в этом потоке
            return False
    except Exception:  # noqa: BLE001
        return False

    key = qkey(q)
    with _SEEN_LOCK:   # сервер и голос зовут keep на один и тот же ответ — второй раз не пишем
        if key in _SEEN:
            return False
        _SEEN.add(key)

    def run() -> None:
        try:
            import altron as A
            n = store(q, a, provider, model)
            if n:
                A.log("cloud_know", provider=provider, chunks=n, q=q[:80])
        except Exception as e:  # noqa: BLE001
            try:
                import altron as A
                A.log("cloud_know_error", error=str(e)[:200])
            except Exception:  # noqa: BLE001
                pass

    threading.Thread(target=run, daemon=True).start()
    return True

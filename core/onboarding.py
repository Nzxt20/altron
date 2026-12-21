"""Знакомство (онбординг): Альтрон сам задаёт вопросы о хозяине и записывает ответы в ядро памяти.

«познакомься со мной» / «давай познакомимся» / «заполни мой профиль» → вопросы по одному.
«пропусти» — следующий вопрос; «хватит» / «стоп знакомство» — закончить. Ответы → факты (source «хозяин сказал»)
и memory/owner/profile.md (стиль, бизнес, характер ответов).
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "cache" / "onboarding.json"
PROFILE = ROOT / "memory" / "owner" / "profile.md"
START = re.compile(r"^(познакомься со мной|давай познакомимся|заполни (мой )?профиль|узнай меня (получше|лучше)|онбординг)", re.I)
STOP = re.compile(r"^(хватит|стоп|стоп знакомство|закончим|потом|отмена)\b", re.I)
SKIP = re.compile(r"^(пропусти|дальше|следующий|не скажу|не хочу)\b", re.I)
QUESTIONS = [
    ("город", "В каком городе вы живёте?", "Хозяин живёт в {a}"),
    ("работа", "Чем вы занимаетесь — работа, бизнес?", "Хозяин занимается: {a}"),
    ("проекты", "Какие у вас сейчас главные проекты?", "Главные проекты хозяина: {a}"),
    ("цели", "Какая главная цель на ближайшие месяцы?", "Цель хозяина на ближайшие месяцы: {a}"),
    ("распорядок", "Когда вы обычно встаёте и ложитесь? Когда вас лучше не беспокоить?", "Распорядок хозяина: {a}"),
    ("стиль", "Как мне отвечать — коротко или подробно, с юмором или строго?", "Хозяин хочет ответы: {a}"),
    ("языки", "На каких языках с вами говорить?", "Языки хозяина: {a}"),
    ("люди", "Кто важные люди рядом — семья, партнёры, клиенты? (имена)", "Важные люди у хозяина: {a}"),
    ("интересы", "Чем увлекаетесь в свободное время?", "Увлечения хозяина: {a}"),
    ("запреты", "Что мне никогда не делать?", "Хозяин запретил: {a}"),
]


def _load() -> dict | None:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _save(st: dict | None) -> None:
    if st is None:
        STATE.unlink(missing_ok=True)
        return
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def active() -> bool:
    st = _load()
    return bool(st) and dt.datetime.now().timestamp() - st.get("at", 0) < 3600


def _ask(i: int) -> str:
    return f"Вопрос {i + 1} из {len(QUESTIONS)}: {QUESTIONS[i][1]}"


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if START.match(t):
        _save({"i": 0, "at": dt.datetime.now().timestamp()})
        return "Давайте. Отвечайте как удобно, «пропусти» — дальше, «хватит» — закончим.\n" + _ask(0)
    if not active():
        return None
    st = _load()
    if STOP.match(t):
        _save(None)
        return "Хорошо, закончили. Всё сказанное запомнил."
    i = st["i"]
    if not SKIP.match(t):
        key, _, tpl = QUESTIONS[i]
        fact = tpl.format(a=t.strip())[:230]
        try:
            import brain
            brain.add_fact(fact, source="хозяин сказал")
            import entities
            entities.ingest(fact)
        except Exception:  # noqa: BLE001
            pass
        PROFILE.parent.mkdir(parents=True, exist_ok=True)
        with PROFILE.open("a", encoding="utf-8") as f:
            f.write(f"- {key}: {t.strip()} ({dt.date.today()})\n")
        if key == "стиль" or key == "запреты":
            try:
                import self_grow
                self_grow.add_chat_lesson(fact.replace("Хозяин хочет ответы:", "Отвечай хозяину так:"))
            except Exception:  # noqa: BLE001
                pass
    i += 1
    if i >= len(QUESTIONS):
        _save(None)
        return "Спасибо, теперь я знаю вас лучше. Профиль: memory/owner/profile.md."
    _save({"i": i, "at": dt.datetime.now().timestamp()})
    return ("Запомнил. " if not SKIP.match(t) else "") + _ask(i)


# ---------- первое знакомство (03.12, публичная версия): имя, город, язык, «ты»/«вы» ----------
INTRO = ROOT / "cache" / "intro.json"
# nb #143: «зови/называй» — только с «меня»; «обращайся ко мне …» целиком («зови маму», «называй вещи…» — не имя)
CALL_ME = re.compile(r"^(?:зови\s+меня|называй\s+меня|обращайся\s+ко\s+мне)\s+(?:по\s+имени\s+)?(.{1,40})$|"
                     r"^(?:меня зовут|моё имя|мое имя|my name is|call me|meni)\s+(.{1,40}?)(?:\s+deb\s+chaqir)?$", re.I)
LATER = re.compile(r"^(потом|позже|не сейчас|пропусти|later|skip|keyinroq)\b", re.I)
_INTRO_Q = [
    ("owner", "Как вас зовут?"),
    ("city", "В каком городе вы живёте? (для погоды и времени намаза; «пропусти» — не говорить)"),
    ("language", "На каком языке говорить: русский, узбекский или английский?"),
    ("address", "Обращаться к вам на «ты» или на «вы»?"),
]
_LANG = {"ru": r"рус|ru|rus", "uz": r"узб|o'?zb|uzb|uz", "en": r"англ|eng|en"}


# 03.12 brain: «какая погода» в ответ на «Как вас зовут?» становилась именем. Вопрос/просьба — обычная команда,
# знакомство подождёт (вопрос повторится следующей репликой-ответом).
REQUEST = re.compile(r"\?|^\W*(альтрон\W*)?(а\s+)?(как(ая|ой|ие|ое|ов)?|что|чт[оа]\b|кто|где|когда|почему|зачем|сколько|"
                     r"расскажи|поставь|открой|включи|выключи|найди|напомни|покажи|сделай|скажи|помоги|можешь|посоветуй|"
                     r"переведи|давай|запусти|what|how|who|where|when|why|tell|set|open|play|can you|nima|qanday|qachon)\b", re.I)


GREET = re.compile(r"^\W*(альтрон\W*)?(привет\w*|здравствуй\w*|здрасьте|салам\w*|ассалом\w*|добр\w+ (утро|день|вечер)|"
                   r"hi|hello|hey|salom|кто ты|ты кто|who are you|sen kim|давай познакомимся|познакомимся)\b\W*", re.I)
WHO = re.compile(r"кто ты|ты кто|who are you|sen kim", re.I)


def _off_topic(key: str, ans: str) -> bool:
    """Ответ на вопрос знакомства — на самом деле просьба/вопрос (тогда знакомство не перехватывает)."""
    if not ans or REQUEST.search(ans) is None:
        return key == "owner" and len(ans.split()) > 4
    if key == "language" and any(re.search(p, ans, re.I) for p in _LANG.values()) and len(ans.split()) <= 3:
        return False
    return True


def _clean_name(s: str) -> str:
    s = re.sub(r"^(меня зовут|я|моё имя|мое имя|зовут)\s+", "", s.strip(), flags=re.I)
    s = re.sub(r"[.!?,;:«»\"']+$", "", s).strip()
    return " ".join(w[:1].upper() + w[1:] for w in s.split()[:3])


def _intro_load() -> dict:
    try:
        return json.loads(INTRO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _intro_save(st: dict) -> None:
    INTRO.parent.mkdir(parents=True, exist_ok=True)
    INTRO.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


# nb #143: «на ты/на вы» — это обращение, не имя; предлоги/«по-узбекски»/наречия в «имени» — не имя
_NOT_NAME = {"на", "ко", "к", "в", "во", "по", "с", "со", "для", "за", "из", "от", "до", "у", "о", "об", "при", "и", "а",
             "но", "как", "когда", "потом", "позже", "сейчас", "завтра", "всегда", "иначе", "так", "тут", "здесь",
             "later", "back", "now", "tomorrow", "me", "him", "her", "on", "at", "to"}


def _addr_req(text: str) -> str | None:
    """«обращайся ко мне на вы» / «называй меня на ты» → «вы»/«ты» (иначе None)."""
    m = re.match(r"^(?:зови\s+меня|называй\s+меня|обращайся\s+(?:ко\s+мне|к\s+нам)|говори\s+(?:со\s+мной|мне))"
                 r"\s+(?:просто\s+|только\s+)?на\s+(ты|вы)$", text.strip().rstrip(".!").lower())
    return m.group(1) if m else None


def call_me(text: str) -> str | None:
    """«зови меня Тимур» / «меня зовут Тимур» → новое имя хозяина в config.yaml, сразу везде."""
    a = _addr_req(text)
    if a:
        import owner
        owner.save(address=a)
        return "Хорошо, буду обращаться к вам на «вы»." if a == "вы" else "Хорошо, буду на «ты»."
    m = CALL_ME.match(text.strip().rstrip(".!"))
    if not m:
        return None
    raw = re.sub(r"^(?:просто|только)\s+", "", (m.group(1) or m.group(2) or "").strip(), flags=re.I)
    ws = raw.split()
    if (not ws or len(ws) > 3 or (len(ws) == 3 and not all(w[:1].isupper() for w in ws))
            or any(w.lower().strip(".,!?") in _NOT_NAME or w.lower().startswith("по-") for w in ws)):
        return None
    nm = _clean_name(raw)
    if not nm or len(nm) < 2:
        return None
    import owner
    owner.save(owner=nm)
    return f"Хорошо, теперь зову вас {nm}." if owner.formal() else f"Хорошо, теперь зову тебя {nm}."


def intro(text: str) -> str | None:
    """Знакомство при первом запуске: пока имя хозяина не задано — по одному вопросу.
    Возвращает ответ Альтрона или None (знакомство не идёт — обычная команда)."""
    import os
    import owner
    if os.environ.get("ALTRON_SELFTEST") == "1" and os.environ.get("ALTRON_INTRO_TEST") != "1":
        return None                      # самопроверка гоняет команды — знакомство не перехватывает
    t = text.strip()
    r = call_me(t)
    if r:
        st = _intro_load()
        if st.get("step") == 0 and not _addr_req(t):   # «меня зовут …» — это и есть ответ на первый вопрос
            st["step"] = 1
            _intro_save(st)
            return r + " " + _INTRO_Q[1][1]
        if isinstance(st.get("step"), int) and 0 < st["step"] < len(_INTRO_Q):
            return r + " " + _INTRO_Q[st["step"]][1]   # посреди знакомства — повторить текущий вопрос
        return r
    st = _intro_load()
    if owner.known() and "step" not in st:
        return None
    if st.get("later"):
        return None
    if "step" not in st:                 # самый первый раз
        # 03.12 brain: первая реплика — настоящий вопрос/просьба («поставь таймер») — сначала ответить, знакомство потом
        # и знакомство начинаем только на приветствие / «кто ты», а не на «мне сегодня грустно»
        if not GREET.search(t) or (REQUEST.search(GREET.sub("", t, count=1)) and not WHO.search(t)):
            return None
        _intro_save({"step": 0})
        return ("Привет! Я Альтрон — личный ИИ на этом Маке: болтаю, отвечаю, слежу за делами и немного шучу. "
                "Давайте познакомимся — четыре коротких вопроса («потом» — пропустить). " + _INTRO_Q[0][1])
    if LATER.match(t) and st["step"] == 0:
        _intro_save({"later": True})
        return "Хорошо, познакомимся потом — скажите «зови меня …», когда захотите."
    step = st["step"]
    key = _INTRO_Q[step][0]
    ans = "" if LATER.match(t) else t
    if _off_topic(key, ans):   # просьба посреди знакомства: ответить на неё, знакомство продолжить при следующем «привет»
        INTRO.unlink(missing_ok=True)
        return None
    if key == "owner":
        nm = _clean_name(ans)
        if not nm:
            return _INTRO_Q[0][1]
        owner.save(owner=nm)
    elif key == "city" and ans:
        c = re.sub(r"^(в|из|город)\s+", "", ans, flags=re.I).strip(" .!")
        c = c[:1].upper() + c[1:]
        try:                             # «в Самарканде» → «Самарканд», если город знаком
            import lifeutil
            cc = lifeutil.city(c)
            c = cc[3] if cc else c
        except Exception:  # noqa: BLE001
            pass
        owner.save(city_ru=c, city=c if re.fullmatch(r"[A-Za-z .\-]+", c) else owner.cfg().get("city") or c)
    elif key == "language" and ans:
        lg = next((k for k, p in _LANG.items() if re.search(p, ans, re.I)), "ru")
        owner.save(language=lg, uzbek="true" if lg == "uz" or owner.cfg().get("uzbek") else "false")
    elif key == "address" and ans:
        owner.save(address="вы" if re.search(r"\bвы\b|на вы|siz|formal", ans, re.I) else "ты")
    step += 1
    if step >= len(_INTRO_Q):
        INTRO.unlink(missing_ok=True)
        nm = owner.name()
        return (f"Приятно познакомиться, {nm}! Всё запомнил. Скажите «помощь», чтобы узнать, что я умею, "
                "или «познакомься со мной» — задам ещё несколько вопросов о вас.")
    _intro_save({"step": step})
    pre = f"Приятно познакомиться, {owner.name()}! " if key == "owner" else "Запомнил. "
    return pre + _INTRO_Q[step][1]

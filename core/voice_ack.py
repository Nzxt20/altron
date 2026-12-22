"""Мгновенное подтверждение голосом, пока мозг думает (хозяин 21.12).

«Я дал запрос — он сразу ответил „Да, сэр, сейчас разберёмся“, а мозг в это время ищет ответ.»

- Фразы озвучены ОДИН раз (ElevenLabs, тем же голосом, что ответы) и лежат в voice/ack/ — звучат без сети за ~0,1 с.
  Озвучить недостающие: venv/bin/python core/voice_ack.py --make   (платные символы; повторно ничего не тратит).
- Выбор: язык вопроса (ru / uz), тип (ask — вопрос, do — поручение, find — поиск), без повторов подряд,
  «сэр» и «братан» не идут друг за другом, длина фразы — под ожидаемое время мозга (ответ не задерживается).
- Когда молчим: «стоп/тихо», короткие реплики («да», «спасибо», «как дела»), ответ на вопрос Альтрона,
  быстрый путь (навык ответил сам), настоящий ответ уже пошёл в синтез, перебили.
- Настройки config.yaml: voice_ack (вкл/выкл), voice_ack_style (mix|sir|name|bro|plain), voice_ack_after (порог, с),
  voice_ack_fast_wait. Голосом: «не подтверждай» / «подтверждай» (хранится в config/voice_ack.json).
Проверка: venv/bin/python core/voice_ack.py --test
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _P
_sys.path.insert(0, str(_P(__file__).resolve().parent))
import altron as A  # noqa: E402

import hashlib
import json
import random
import re
import statistics
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "voice" / "ack"            # не cache/: чистка кэша не должна стоить платной озвучки заново
MANIFEST = DIR / "manifest.json"
PREF = ROOT / "config" / "voice_ack.json"
SR = 22050

_O = str(A.CFG.get("owner") or "хозяин").split()[0]
_OU = "Usmon aka"

# (фраза, тип): ask — вопрос, do — поручение, find — поиск, any — короткая, годится везде
RU = [
    (f"Понял, {_O}, сейчас уточню.", "ask"), ("Да, сэр, сейчас разберёмся.", "ask"),
    (f"Да, {_O}, братан, сейчас всё уточню.", "ask"), ("Услышал, секунду.", "ask"),
    ("Да, сэр, сейчас уточню.", "ask"), ("Понял, сейчас отвечу.", "ask"),
    (f"Услышал, {_O}, сейчас разберёмся.", "ask"), ("Да, сэр, я вас услышал.", "ask"),
    (f"Понятно, {_O}, сейчас всё уточним.", "ask"), ("Сейчас уточню, сэр.", "ask"),
    ("Понял, братан, сейчас разберусь.", "ask"), ("Хорошо, сейчас разберёмся.", "ask"),
    ("Да, сэр, сейчас сделаю.", "do"), (f"Понял, {_O}, делаю.", "do"), ("Хорошо, сейчас сделаю.", "do"),
    ("Принял, сэр, выполняю.", "do"), ("Понял, братан, сейчас сделаю.", "do"), (f"Сейчас всё сделаю, {_O}.", "do"),
    ("Да, сэр, сейчас найду.", "find"), (f"Понял, {_O}, сейчас найду.", "find"), ("Хорошо, сейчас посмотрю.", "find"),
    ("Услышал, ищу.", "find"), ("Сейчас поищу, сэр.", "find"), ("Понял, братан, сейчас найду.", "find"),
    ("Да, сэр.", "any"), (f"Понял, {_O}.", "any"), (f"Да, {_O}.", "any"), (f"Услышал, {_O}.", "any"),
    ("Услышал.", "any"), ("Секунду.", "any"),
]
UZ = [
    (f"Tushundim, {_OU}, hozir aniqlayman.", "ask"), ("Xo'p, hozir aytaman.", "ask"),
    ("Eshitdim, bir soniya.", "ask"), ("Ha, janob, hozir aniqlayman.", "ask"),
    (f"Xo'p, {_OU}, hozir qilaman.", "do"), ("Tushundim, hozir bajaraman.", "do"), ("Ha, janob, hozir qilaman.", "do"),
    ("Xo'p, hozir topaman.", "find"), (f"Tushundim, {_OU}, hozir qidiraman.", "find"), ("Hozir qarab ko'raman.", "find"),
    ("Xo'p.", "any"), ("Tushundim.", "any"),
]
SETS = {"ru": RU, "uz": UZ}

FIND = re.compile(r"\b(найди|найти|поищи|ищи|погугли|узнай|посмотри|проверь|исследуй|изучи|что нового|новост\w*|курс\w*|погод\w*|"
                  r"сколько стоит|цен[ау]|где купить|top|topib|qidir\w*|izla\w*|narx\w*|ob-havo|yangilik\w*|қидир\w*|топ)\b", re.I)
DO = re.compile(r"\b(сделай|создай|напиши|отправь|поставь|включи|выключи|открой|закрой|запусти|запиши|напомни|добавь|удали|"
                r"скачай|смонтируй|переведи|собери|подготовь|покажи|составь|запомни|позвони|забронируй|"
                r"qil|qilib|och|yop|yoz|yubor|qo'y|yoq|o'chir|eslat|tayyorla|қил|оч|ёз|юбор)\b", re.I)
SMALL = re.compile(r"\b(привет\w*|здравствуй\w*|салом|salom|assalomu|ассалому|спасибо|рахмат|rahmat|пока|до свидания|доброе утро|"
                   r"добрый (день|вечер)|спокойной ночи|как дела|как ты|как жизнь|qalaysan|qalay|yaxshimisiz|молодец|красавчик|"
                   r"отлично|супер|класс|ясно|понятно|ладно|окей|ок|ага|угу|да|нет|не надо|xo'p|ha|yo'q|йўқ|ҳа)\b", re.I)
QUIET = re.compile(r"\b(стоп|тихо|тише|замолчи|молчи|помолчи|хватит|отключись|выключись|отбой|спи|усни|отмена|отмени|"
                   r"to'xta|jim|bas|тўхта|жим)\b", re.I)
OFF = re.compile(r"(не подтверждай|перестань подтверждать|без подтвержден\w*|не надо подтвержд\w*|"
                 r"(отключи|выключи|убери) подтвержден\w*|tasdiqlama)", re.I)
ON = re.compile(r"(подтверждай|с подтвержден\w*|(включи|верни) подтвержден\w*|tasdiqla)", re.I)
WHOLE = re.compile(r"\W*(?:(?:альтрон\w{0,2}|altron|ну|давай|пожалуйста|больше|теперь)\W+)*"
                   r"(?:не подтверждай|перестань подтверждать|без подтвержден\w*|не надо подтвержд\w*|"
                   r"(?:отключи|выключи|убери|включи|верни) подтвержден\w*|подтверждай|с подтверждением|tasdiqlama|tasdiqla)"
                   r"(?:\W+(?:пожалуйста|больше|голосом|вслух|снова|опять|janob))*\W*", re.I)   # 21.12 nb2: фраза целиком про подтверждения
# 22.12 (хозяин): «уточню — когда вопрос или задание, которому нужен облако/API; на простые слова — сразу ответ».
# Долгое: поиск, курс, погода (FIND), дела на Маке (DO), длинный ответ (LONG). Болтовня (TALK) — без фразы-ожидания.
LONG = re.compile(r"\b(расскажи\s+(?:подробно|про|об?(?!\s+себе))|объясни|почему|зачем|что так(?:ое|ая)|кто так(?:ой|ая|ие)|что значит|"
                  r"как (?:работает|устроен\w*|сделать|приготовить|настроить|починить|исправить)|придумай|сочини|сравни|посоветуй|"
                  r"план\w*|подробн\w*|списк?\w*|истори\w*|код\w*|программ\w*|скрипт\w*|посчитай|рассчитай|проанализируй|"
                  r"nima uchun|tushuntir\w*|nega|qanday qilib|batafsil)\b", re.I)
TALK = re.compile(r"\b(как (?:дела|ты|жизнь|настроение|сам|поживаешь|спал\w*|тебе)|что (?:делаешь|нового у тебя)|чем занят\w*|"
                  r"ты (?:тут|здесь|меня|слышишь|рад\w*|устал\w*|скучал\w*|любишь|счастлив\w*|доволен|живой|кто)|кто ты|"
                  r"тебе (?:нравится|хорошо|скучно|грустно|весело|понравилось)|со мной|с тобой|люблю тебя|"
                  r"как тебя зовут|пошути|шутк\w*|настроени\w*|скучаешь|qalaysan|qalay|nima qilyapsan|yaxshimisan|"
                  r"kayfiyat\w*)\b", re.I)
YOU = re.compile(r"\b(ты|тебе|тебя|тобой|твой|твоя|твоё|твои|sen|senga|seni)\b", re.I)
HINT = "\n(Короткое подтверждение «понял, сейчас уточню» уже прозвучало голосом. Не повторяй его: без «понял», " \
       "«хорошо», «сейчас», «секунду», «да, сэр» в начале — начинай сразу с сути.)"

_lock = threading.Lock()
_recent: deque = deque(maxlen=8)        # последние фразы — не повторять подряд
_addr = [""]                            # обращение в прошлой фразе: sir / bro / name / plain
EST = {"chat": deque([1.6], maxlen=7), "other": deque([2.6], maxlen=7)}   # сколько мозг думает (с от конца фразы)
LAST: dict = {}                         # что сказали в последний раз: text, dur, full, t
_man: dict | None = None
_loaded: set = set()


# ---------- настройки ----------
def on(cfg: dict | None = None) -> bool:
    cfg = cfg if cfg is not None else A.CFG
    try:
        p = json.loads(PREF.read_text(encoding="utf-8")).get("on")
        if p is not None:               # сказано голосом — важнее файла настроек
            return bool(p)
    except (OSError, ValueError):
        pass
    return bool(cfg.get("voice_ack", True))


def command(text: str) -> str:
    """«Не подтверждай» / «подтверждай» — ответ вслух или '' (это не команда про подтверждения)."""
    t = text.strip()
    if len(t.split()) > 6 or not WHOLE.fullmatch(t):   # 21.12 nb2: «отправь письмо без подтверждения» — обычная команда
        return ""
    want = False if OFF.search(t) else True if ON.search(t) else None
    if want is None:
        return ""
    PREF.write_text(json.dumps({"on": want, "t": time.strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False), encoding="utf-8")
    A.log("voice_ack_set", on=want)
    return "Хорошо, буду подтверждать." if want else "Хорошо, без подтверждений."


# ---------- что за запрос ----------
def lang_of(text: str, lang: str | None) -> str:
    if lang == "uz":
        return "uz"
    try:
        import voice
        return "uz" if voice.language(text) == "uz" else "ru"
    except Exception:  # noqa: BLE001
        return "ru"


def kind_of(text: str) -> str:
    return "find" if FIND.search(text) else "do" if DO.search(text) else "ask"


def skip(text: str, state: dict | None = None) -> str:
    """Почему подтверждение не нужно ('' — нужно)."""
    state = state or {}
    t = text.strip(" ,.!?—-")
    n = len(t.split())
    if not t:
        return "empty"
    if state.get("pending"):
        return "pending"                # хозяин отвечает на вопрос Альтрона
    if state.get("visual_mode"):
        return "visual"
    try:
        from voice_gate import is_stop
        if is_stop(t, set()):           # nb11: is_stop(heard, echo_words) — с одним аргументом падал молча
            return "stop"
    except Exception:  # noqa: BLE001
        pass
    if n <= 4 and QUIET.search(t):
        return "stop"
    if OFF.search(t) or (n <= 6 and ON.search(t)):
        return "toggle"
    cmd = bool(FIND.search(t) or DO.search(t) or LONG.search(t))   # 22.12: «объясни, как ты работаешь» — долгое
    if n <= 4 and SMALL.search(t) and not cmd:
        return "small"
    if n <= 1 and not cmd:
        return "short"
    if not cmd and not LONG.search(t) and (TALK.search(t) or (n <= 10 and (SMALL.search(t) or YOU.search(t)))):
        return "talk"                   # 22.12: болтовня и личное — мозг отвечает сам, без «сейчас уточню»
    return ""      # «который час» и т.п. решает ожидание в go(): навык ответил за 0,6 с — молчим, тянет — подтверждаем


def expected(text: str, lang: str | None = None, state: dict | None = None) -> bool:
    return on() and not skip(text, state)


# ---------- звук ----------
def _addr_of(text: str) -> str:
    low = text.lower()
    return "sir" if ("сэр" in low or "janob" in low) else "bro" if "братан" in low else \
        "name" if (_O.lower() in low or "usmon" in low) else "plain"


def _file(text: str) -> Path:
    return DIR / (hashlib.sha1(text.strip().lower().encode()).hexdigest()[:16] + ".pcm")


def _trim(a: np.ndarray) -> np.ndarray:
    """Срезать тишину по краям: ответ идёт встык, без паузы."""
    loud = np.flatnonzero(np.abs(a) > 0.012)
    if len(loud) < SR * 0.15:
        return a
    return a[max(0, loud[0] - int(SR * 0.02)): min(len(a), loud[-1] + int(SR * 0.09))]


def manifest() -> dict:
    global _man
    if _man is None:
        try:
            _man = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _man = {"tag": "", "items": {}}
    return _man


def _tag(cfg: dict) -> str:
    import voice
    return voice.cache_tag(cfg)


def ready(cfg: dict | None = None) -> dict:
    """Озвученные фразы текущим голосом: {текст: длительность}. Голос сменили — пусто (нужен --make)."""
    cfg = cfg if cfg is not None else A.CFG
    m = manifest()
    try:
        cur, old = _tag(cfg), str(m.get("tag") or "")
        # 21.12: аудит добавил к метке модель/скорость — голос тот же, фразы годны (озвучены быстрой моделью).
        # Сверяем только голос (первые три поля), иначе подтверждения молча пропадают.
        if old != cur and old.split("|")[:3] != cur.split("|")[:3]:
            if not _warned:
                _warned.append(1)
                A.log("voice_ack_tag", ok=False, have=old, need=cur)
            return {}
    except Exception:  # noqa: BLE001
        return {}
    return {t: v["dur"] for t, v in m.get("items", {}).items()}


_warned: list = []


def load(cfg: dict | None = None) -> int:
    """Положить озвученные фразы в память voice_cache — оттуда их играет voice_out.say_now. Бесплатно, без сети."""
    import voice_cache as VC
    cfg = cfg if cfg is not None else A.CFG
    n = 0
    for t in ready(cfg):
        key = VC._key(t, VC._tag(cfg)).name                 # в память, без записи на диск: источник — voice/ack/
        if t in _loaded and key in VC._mem:                 # Codex #35: проверяем сам ключ голоса, не только текст
            n += 1
            continue
        p = _file(t)
        if not p.exists():
            continue
        a = np.frombuffer(p.read_bytes(), np.int16).astype(np.float32) / 32768
        with VC._lock:
            VC._mem[key] = a
        _loaded.add(t)
        n += 1
    return n


def make(cfg: dict | None = None, dry: bool = False) -> dict:
    """Озвучить недостающие фразы (ElevenLabs, платно, один раз). Ключ не печатается и не пишется в журнал."""
    import voice
    import voice_cache as VC
    cfg = cfg if cfg is not None else A.CFG
    tag = _tag(cfg)
    m = json.loads(json.dumps(manifest())) if dry else manifest()   # Codex #31: оценка — на копии, без записей
    if m.get("tag") != tag:
        m.clear()
        m.update(tag=tag, items={})
    if not dry:
        DIR.mkdir(parents=True, exist_ok=True)
    made, chars, free, failed = 0, 0, 0, []
    for lang, phrases in SETS.items():
        for t, kind in phrases:
            if t in m["items"] and _file(t).exists():
                continue
            a = VC.get(t, cfg)                              # уже озвучена раньше (кэш откликов) — берём даром
            if a is not None:
                free += 1
                if dry:
                    continue
            elif dry:
                chars += len(t)
                continue
            else:
                pcm = b"".join(voice.eleven_stream(t, cfg, fast=True, lang=lang))
                if len(pcm) < 4000:
                    failed.append(t)
                    continue
                a = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
                made, chars = made + 1, chars + len(t)
            a = _trim(np.asarray(a, np.float32))
            _file(t).write_bytes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())
            m["items"][t] = {"dur": round(len(a) / SR, 2), "kind": kind, "lang": lang}
            MANIFEST.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    A.log("voice_ack_make", made=made, chars=chars, free=free, failed=len(failed))
    return {"made": made, "chars": chars, "free": free, "failed": failed, "total": len(m["items"])}


# ---------- выбор ----------
def pick(text: str, lang: str | None, budget: float = 9.0, cfg: dict | None = None) -> str:
    """Фраза под язык и тип запроса; не длиннее budget секунд (иначе задержит ответ); без повторов подряд."""
    cfg = cfg if cfg is not None else A.CFG
    have = ready(cfg)
    lg, kind = lang_of(text, lang), kind_of(text)
    style = str(cfg.get("voice_ack_style", "mix")).lower()
    allow = {"mix": {"sir", "bro", "name", "plain"}, "sir": {"sir", "plain"}, "name": {"name", "plain"},
             "bro": {"bro", "name", "plain"}, "plain": {"plain"}}.get(style, {"sir", "bro", "name", "plain"})
    with _lock:
        clash = {"sir": "bro", "bro": "sir"}.get(_addr[0])     # «сэр» и «братан» подряд не говорим
        pool = [(t, k) for t, k in SETS[lg] if t in have and _addr_of(t) in allow and _addr_of(t) != clash]
        if not pool:
            pool = [(t, k) for t, k in SETS[lg] if t in have]
        if not pool:
            return ""
        full = [t for t, k in pool if k == kind and have[t] <= budget]
        short = [t for t, k in pool if k == "any" and have[t] <= budget]
        # Codex #32: ничего не влезает — молчим (раньше брали самые короткие и задерживали ответ); запас 0,4 с на оценку
        cand = full or short or [t for t in sorted((t for t, _ in pool), key=lambda t: have[t])[:3] if have[t] <= budget + 0.4]
        if not cand:
            return ""
        fresh = [t for t in cand if t not in _recent] or [t for t in cand if not _recent or t != _recent[-1]] or cand
        t = random.choice(fresh)
        _recent.append(t)
        _addr[0] = _addr_of(t)
    return t


def _route(text: str, state: dict) -> str:
    """chat — сразу к мозгу; ask — к переводчику смысла (тоже мозг); chain — возможно, мгновенный навык."""
    try:
        import meaning
        return meaning.fast(text, state) or "ask"
    except Exception:  # noqa: BLE001
        return "chain"


def go(text: str, lang: str | None, t_end: float, silent, cfg: dict | None = None, state: dict | None = None,
       lat: dict | None = None, say=None) -> str | None:
    """Дождаться порога и, если ответ ещё не зазвучал, сказать подтверждение.
    Возвращает фразу; '' — не понадобилось (ответ успел / перебили); None — по правилам молчим.
    silent() — «ответ ещё не начался и нас не перебили» (из listen)."""
    cfg = cfg if cfg is not None else A.CFG
    state = state if state is not None else A.STATE
    t_cmd = time.time()
    why = skip(text, state)
    if why:
        A.log("ack_skip", why=why)
        return None
    route = _route(text, state)
    if lat is not None:
        _watch(lat, t_end, "chat" if route == "chat" else "other")
    at = max(t_end + float(cfg.get("voice_ack_after", cfg.get("ack_after", 0.4))), t_cmd + 0.1)
    time.sleep(max(0.0, at - time.time()))
    if route == "chain":      # может ответить навык за 0,1–0,5 с — ждём, пока дело не ушло к мозгу (или не затянулось)
        until = t_cmd + float(cfg.get("voice_ack_fast_wait", 0.6))
        while time.time() < until and state.get("answer_phase") == "work" and silent():
            time.sleep(0.02)
    if not silent():
        return ""
    est = min(3.0, max(1.0, statistics.median(EST["chat" if route == "chat" else "other"])))
    phrase = pick(text, lang, budget=max(0.0, t_end + est + 0.35 - time.time()), cfg=cfg)
    if not phrase:
        return ""
    if say is None:
        import voice_out
        say = voice_out.say_now
    if not silent():                     # Codex #32: ответ мог начаться, пока выбирали фразу
        return ""
    if not say(phrase, cfg):
        return ""
    dur = ready(cfg).get(phrase, 1.0)
    LAST.update(text=phrase, dur=dur, full=dur >= 1.0, t=time.time(), t_end=t_end)
    A.log("ack", phrase=phrase, after=round(time.time() - t_end, 2), cmd=round(time.time() - t_cmd, 2),
          dur=dur, type=kind_of(text), route=route)
    return phrase


def _watch(lat: dict, t_end: float, key: str) -> None:
    """Запомнить, сколько мозг думал на этот раз, — под это время подбирается длина следующей фразы."""
    def run() -> None:
        end = time.time() + 20
        while time.time() < end and lat.get("t_end") == t_end:
            b = lat.get("brain")
            if b:
                if float(b) < 6:                 # сбой связи (8–90 с) в оценку не идёт
                    EST[key].append(float(b))
                return
            time.sleep(0.05)
    threading.Thread(target=run, daemon=True).start()


def spoke(t_end: float) -> bool:
    """На эту команду уже прозвучала полная фраза («…сейчас уточню») — вторая «Сейчас отвечу» не нужна."""
    return LAST.get("t_end") == t_end and bool(LAST.get("full"))


# ---------- подсказка мозгу ----------
def install(VB) -> None:
    """Мозгу голоса: «подтверждение уже прозвучало, начинай с сути». Оборачиваем voice_brain.messages, сам файл не правим."""
    if getattr(VB.messages, "_ack", False):
        return
    orig = VB.messages

    def messages(text, lang=None, *a, **k):
        msgs = orig(text, lang, *a, **k)
        try:
            if expected(text, lang, A.STATE) and msgs and msgs[-1].get("role") == "user" \
                    and isinstance(msgs[-1].get("content"), str):
                msgs[-1] = {**msgs[-1], "content": msgs[-1]["content"] + HINT}
        except Exception:  # noqa: BLE001
            pass
        return msgs
    messages._ack = True
    VB.messages = messages
    try:
        load()
    except Exception as e:  # noqa: BLE001
        A.log("voice_ack_load", ok=False, why=str(e)[:120])


# ---------- проверка ----------
def selftest() -> bool:
    ok = []
    ok.append(len(RU) >= 20 and len(UZ) >= 8)
    ok.append(all(not ("сэр" in t.lower() and "братан" in t.lower()) for t, _ in RU))
    ok.append(kind_of("найди новости про айфон") == "find" and kind_of("отправь письмо Али") == "do"
              and kind_of("почему небо голубое") == "ask")
    for q in ("стоп", "тихо", "да", "нет", "спасибо", "как дела", "отключись", "не подтверждай", "привет", "rahmat"):
        ok.append(bool(skip(q, {})))
    for q in ("который час", "почему небо голубое и когда оно красное", "найди мне отель в Самарканде", "bugun ob-havo qanday bo'ladi Toshkentda"):
        ok.append(not skip(q, {}))
    ok.append(bool(skip("кто такой Амир Темур и когда он жил", {"pending": True})))
    ok.append(lang_of("bugun ob-havo qanday bo'ladi", None) == "uz" and lang_of("какая погода", "ru") == "ru")
    have = ready()
    ok.append(len(have) >= 30)                # фразы должны быть доступны текущему голосу, иначе подтверждений нет
    if have:                                  # звук есть: чередование, язык, тип, «сэр/братан»
        seq = [pick("почему небо голубое и когда красное", "ru") for _ in range(12)]
        ok.append(all(a != b for a, b in zip(seq, seq[1:])) and len(set(seq)) >= 6)
        ad = [_addr_of(t) for t in seq]
        ok.append(all({a, b} != {"sir", "bro"} for a, b in zip(ad, ad[1:])))
        uz = pick("bugun ob-havo qanday bo'ladi Toshkentda", "uz")
        ok.append(uz in dict(UZ))
        ok.append(dict(RU).get(pick("найди мне отель в Самарканде", "ru")) in ("find", "any"))
        ok.append(have[pick("почему небо голубое", "ru", budget=0.9)] <= 1.0)
    # порог и быстрый путь: ответ успел — молчим; мозг думает — говорим
    said: list = []
    fake = lambda p, c: said.append(p) or True   # noqa: E731
    st = {"answer_phase": "work"}
    t0 = time.time()
    r = go("почему небо голубое и когда красное", "ru", t0, lambda: True, state=st, say=fake)
    lag = float(A.CFG.get("voice_ack_after", A.CFG.get("ack_after", 0.4)))   # 22.12: порог из настроек (1,2 с)
    ok.append((bool(r) and len(said) == 1 and lag - 0.05 <= time.time() - t0 <= lag + 0.35) if have else r == "")
    for q in ("Как тебе живётся со мной?", "Ты меня слышишь?", "Как настроение?", "Тебе нравится со мной работать?",
              "Qalaysan?", "Пошути"):                  # 22.12 (хозяин): болтовня — без «сейчас уточню»
        ok.append(skip(q, {}) == "talk" or skip(q, {}) in ("small", "short"))
    for q in ("Объясни, как ты работаешь", "Найди, что ты умеешь в новостях", "Какая погода у тебя в Ташкенте?"):
        ok.append(not skip(q, {}))
    ok.append(go("почему небо голубое и когда красное", "ru", time.time(), lambda: False, state=st, say=fake) == "")
    ok.append(go("спасибо", "ru", time.time(), lambda: True, state=st, say=fake) is None)
    return all(ok)


if __name__ == "__main__":
    if "--make" in _sys.argv:
        r = make(dry="--dry" in _sys.argv)
        print(f"озвучено {r['made']} фраз ({r['chars']} символов), взято из кэша {r['free']}, всего {r['total']}"
              + (f", не вышло: {r['failed']}" if r["failed"] else ""))
    elif "--list" in _sys.argv:
        for t, d in sorted(ready().items(), key=lambda x: x[1]):
            print(f"{d:5.2f} с  {t}")
    else:
        print("voice_ack:", "ok" if selftest() else "ОШИБКА")

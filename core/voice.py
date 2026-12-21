"""Голос Альтрона. Движки (voice_engine в config.yaml):
silero — офлайн, естественный русский (aidar, eugene, baya, kseniya, xenia);
piper — офлайн; elevenlabs — облако (ключ config/elevenlabs.key, voice_id в config);
при voice_strict (по умолчанию) голос один — см. main_voice()."""
from __future__ import annotations

import re
import subprocess
import threading
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
_voice = {"v": None}
_lock = threading.Lock()


# ---------- один голос (хозяин 01.12: «хочу, чтобы статично был один и тот же голос») ----------
def has_key(cfg: dict) -> bool:
    """Есть ли ключ облачного голоса. Нет ключа — облако не трогаем вообще (без таймаутов), сразу free_voice."""
    eng = cfg.get("voice_engine", "elevenlabs")
    import os
    if os.environ.get("ALTRON_TTS_FREE") == "1":     # audit #195: стенды/проверки — без платного голоса
        return False
    if eng == "openai":
        kf = ROOT / cfg.get("tts_key_file", "config/openai.key")
        return kf.exists() and kf.stat().st_size > 5
    if eng != "elevenlabs":
        return False
    kf = ROOT / "config" / "elevenlabs.key"
    return bool(cfg.get("elevenlabs_voice_id")) and kf.exists() and kf.stat().st_size > 5


def main_voice(cfg: dict) -> dict:
    """Единственное место, где решается, каким голосом говорит Альтрон.
    Основной — ElevenLabs elevenlabs_voice_id (config.yaml). Запасной — только Silero silero_voice и только
    когда облака нет совсем (нет сети / кончились кредиты). Edge, Piper и macOS say при voice_strict не звучат."""
    if cfg.get("voice_engine", "elevenlabs") in ("elevenlabs", "openai") and not has_key(cfg):
        return {"engine": "free", "id": f"{cfg.get('free_voice', 'piper')}:{cfg.get('piper_voice', 'dmitri')}",
                "backup": "", "strict": bool(cfg.get("voice_strict", True))}
    return {"engine": cfg.get("voice_engine", "elevenlabs"), "id": cfg.get("elevenlabs_voice_id", ""),
            "backup": cfg.get("silero_voice", "aidar"), "strict": bool(cfg.get("voice_strict", True))}


def cache_tag(cfg: dict) -> str:
    """Метка голоса для кэша фраз: другой голос → другой ключ, старые звуки не всплывут."""
    v = main_voice(cfg)
    tag = f"v2|{v['engine']}|{v['id']}"
    if v["engine"] == "elevenlabs":   # audit #180: другая скорость/модель — другой звук (кэш пишется быстрой моделью)
        tag += f"|{cfg.get('elevenlabs_model_fast') or cfg.get('elevenlabs_model', 'eleven_v4')}"
    sp = float(cfg.get("tts_speed", 1.0) or 1.0)
    return tag + (f"|s{sp:g}" if sp != 1.0 else "")


def note_fallback(why: str, text: str) -> None:
    """Записать, что основной голос не ответил (logs/voice-fallback.log) — чтобы было видно, когда и почему."""
    import time
    try:
        with open(ROOT / "logs" / "voice-fallback.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {why}: {text[:60]}\n")
    except Exception:  # noqa: BLE001
        pass


EMO_KEEP = re.compile(r"\[(laughs|whispers|sighs|excited|happy|sad|sarcastic|serious)\]")


_AGREE = {"процент": ("процент", "процента", "процентов"), "гигабайт": ("гигабайт", "гигабайта", "гигабайт"),
          "мегабайт": ("мегабайт", "мегабайта", "мегабайт"), "градус": ("градус", "градуса", "градусов"),
          "час": ("час", "часа", "часов"), "доллар": ("доллар", "доллара", "долларов"), "рубл": ("рубль", "рубля", "рублей"),
          "метр": ("метр", "метра", "метров"), "километр": ("километр", "километра", "километров"),
          "файл": ("файл", "файла", "файлов"), "раз": ("раз", "раза", "раз")}
_AGREE_RE = re.compile(r"(?<![\d.,])(\b[а-яё]+\s+)?(\d{1,7})\s+(процент|гигабайт|мегабайт|градус|час|доллар|рубл|километр|метр|файл|раз)"
                       r"(а|ов|я|ей|ь|ы)?(?![а-яё])", re.I)
_AGREE_SKIP = {"до", "от", "около", "более", "менее", "больше", "меньше", "из", "после", "без", "с", "со", "свыше", "порядка", "для", "плюс", "минус"}


def agree(text: str) -> str:
    """21.12: «23 процентов» → «23 процента», «64 гигабайт» → «64 гигабайта». После предлогов родительного падежа
    («до 4 градусов», «около 5 часов») и у дробей не трогаем."""
    def fix(m: re.Match) -> str:
        prev = (m.group(1) or "").strip().lower()
        if prev in _AGREE_SKIP:
            return m.group(0)
        n = int(m.group(2))
        one, few, many = _AGREE[m.group(3).lower()]
        w = many if 11 <= n % 100 <= 14 else one if n % 10 == 1 else few if 2 <= n % 10 <= 4 else many
        return f"{m.group(1) or ''}{m.group(2)} {w}"
    return _AGREE_RE.sub(fix, text)


CODE_FENCE = re.compile(r"```[^\n]*\n.*?(?:```|$)", re.S)
CODE_LANG = re.compile(r"\s*`{0,3}\s*(bash|sh|zsh|shell|console|python3?|py|json|js|javascript|ts|typescript|yaml|yml|"
                       r"sql|html|css|swift|diff|plaintext)\s*:?\s*`{0,3}\s*")
SHELL_START = re.compile(r"\s*(?:\$\s*)?(?:sudo\s+)?(cd|ls|lsof|curl|wget|grep|rg|sed|awk|cat|echo|rm|mv|cp|mkdir|git|pip3?|"
                         r"python3?|node|npm|npx|brew|chmod|chown|kill|pkill|ps|head|tail|find|tar|ssh|scp|open|"
                         r"defaults|launchctl|osascript|export|source|venv/bin/\S+)\b(?!-)")
SHELL_MARK = re.compile(r"&&|\|\||\s\|\s|;|\s--?[A-Za-z][\w-]*|\$\(|\s[~./]\S*/\S*|=\S|\s>{1,2}\s?\S")


def codey(text: str) -> bool:
    """21.12 живой журнал: Альтрон прочитал вслух «bash» и «cd flask demo && ls -la && (lsof -nP …» —
    строка команды оболочки (начинается с команды и ≥2 признаков: &&, |, ;, -флаги, пути) или голая метка языка."""
    t = text.strip()
    if not t:
        return False
    if CODE_LANG.fullmatch(t):
        return True
    return bool(SHELL_START.match(t)) and len(SHELL_MARK.findall(t)) >= 2 and len(re.findall(r"[а-яё]{3,}", t, re.I)) <= 6


def clean(text: str, cfg: dict | None = None) -> str:
    text = re.sub(r"\s*_\d+ команд\w*, успешно \d+ · папка[^\n]*_\s*$", "", text)   # 21.12: служебный хвост агента вслух не читаем
    if "```" in text:                                 # 21.12: блок кода вслух не читаем (он на экране)
        text = CODE_FENCE.sub(" ", text)
    if codey(text) or all(codey(ln) for ln in text.splitlines() if ln.strip()) and text.strip():
        return ""                                     # фраза — только код: молчим, текст остаётся на экране
    text = agree(text)
    keep = False                                      # audit2112 #190: метки — только в ElevenLabs и при tts_emotion_tags
    if cfg is not None:
        try:
            import voice_extra
            keep = voice_extra.tags_ok(cfg)
        except Exception:  # noqa: BLE001
            keep = False
    tags = EMO_KEEP.findall(text) if keep else []     # метки эмоций — сохранить, иначе вырезаются ниже
    t = EMO_KEEP.sub(lambda m: f"\x01{m.group(1)}\x02", text) if tags else text
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)                       # audit #193: [текст](ссылка) → текст
    t = re.sub(r"\[(?:\d{1,3}|[^\]\s\d]{1,20})\]", "", t)              # сноски [1] и ремарки [серьёзно] — не читать
    t = re.sub(r"(?<=[\w)])\s+>\s+(?=[\w(-])", " больше ", t)            # «5 > 3» → «5 больше 3»
    t = re.sub(r"(?<=[\w)])\s+<\s+(?=[\w(-])", " меньше ", t)
    t = re.sub(r"[#*_`|>\[\]]", "", t).replace("\x01", "[").replace("\x02", "]")
    t = re.sub(r"https?://\S+", "ссылка", t)
    return re.sub(r"\s+", " ", t).strip()[:1500]


def to_wav(text: str, wav: Path, cfg: dict) -> bool:
    """Синтезировать речь в WAV. True, если получилось."""
    text = clean(text)
    if not text:
        return False
    engine = cfg.get("voice_engine", "piper")
    v = main_voice(cfg)
    if v["engine"] == "free":                          # нет ключа: облако не трогаем, сразу бесплатный голос
        return free_wav(text, wav, cfg)
    if v["strict"] and engine == "elevenlabs":        # только свой голос: ElevenLabs, повтор, иначе Silero
        if not offline() and _eleven(text, wav, cfg):   # audit #153: «локальный режим»/нет сети — в облако не ходим
            return True
        if not offline() and not quota_out():           # audit #154: кончились кредиты — без повторов
            import time
            time.sleep(0.4)
            if _eleven(text, wav, cfg):
                return True
        note_fallback("offline" if offline() else "quota" if quota_out() else "elevenlabs-fail", text)
        if language(text) == "uz":                      # audit #175: запасного узбекского голоса нет — сказать по-русски
            note_fallback("uz-offline", text)
            return _silero(UZ_OFFLINE, wav, v["backup"])
        return _silero(text, wav, v["backup"])
    if engine == "silero" and _silero(text, wav, cfg.get("silero_voice", "aidar")):
        return True
    if engine == "elevenlabs" and _eleven(text, wav, cfg):
        return True
    if engine == "elevenlabs" and _silero(text, wav, cfg.get("silero_voice", "aidar")):
        return True
    name = cfg.get("piper_voice", "dmitri")
    model = ROOT / "voice" / "piper" / f"ru_RU-{name}-medium.onnx"
    if engine in ("piper", "silero", "elevenlabs") and model.exists():
        try:
            from piper import PiperVoice
            with _lock:
                if _voice["v"] is None:
                    _voice["v"] = PiperVoice.load(str(model))
                with wave.open(str(wav), "wb") as w:
                    _voice["v"].synthesize_wav(text, w)
            return True
        except Exception:  # noqa: BLE001 — упал Piper: говорим голосом macOS
            pass
    aiff = wav.with_suffix(".aiff")
    subprocess.run(["say", "-v", cfg.get("voice", "Milena"), "-o", str(aiff), text], check=False)
    if not aiff.exists():
        return False
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@22050", str(aiff), str(wav)], check=False)
    aiff.unlink(missing_ok=True)
    return wav.exists()


PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/{n}/medium/ru_RU-{n}-medium.onnx"
_piper = {"name": None, "v": None, "dl": False}


def _piper_get(cfg: dict):
    """Piper (MIT, голоса dmitri/denis — датасет CC0): загрузить один раз. Нет модели — скачать в фоне (~60 МБ)."""
    name = cfg.get("piper_voice", "dmitri")
    if _piper["name"] == name and _piper["v"] is not None:
        return _piper["v"]
    model = ROOT / "voice" / "piper" / f"ru_RU-{name}-medium.onnx"
    if not model.exists() or not model.with_suffix(".onnx.json").exists():
        if not _piper["dl"]:
            _piper["dl"] = True
            threading.Thread(target=_piper_download, args=(name, model), daemon=True).start()
        return None
    from piper import PiperVoice
    _piper["v"], _piper["name"] = PiperVoice.load(str(model)), name
    return _piper["v"]


def _piper_download(name: str, model: Path) -> None:
    """Скачать с закреплённого коммита и проверить sha256 (core/voice_models.py). Обычно это уже сделал установщик."""
    try:
        import voice_models
        voice_models.fetch_piper(name)
    except Exception:  # noqa: BLE001 — нет сети: пока говорит macOS say
        pass
    finally:
        _piper["dl"] = False


def warm_free(cfg: dict) -> None:
    """Загрузить бесплатный голос заранее (в фоне), чтобы первая фраза не ждала загрузку модели."""
    def go():
        try:
            with _lock:
                _piper_get(cfg)
        except Exception:  # noqa: BLE001
            pass
        import voice_models
        if voice_models.free_engine(cfg)[0] == "qwen":
            _qwen_load(cfg)
    threading.Thread(target=go, daemon=True).start()


# ---------- Qwen3-TTS (Apache 2.0): голос Альтрона без ключа — клон voice/qwen/altron_ref.wav (хозяин 03.12: «2») ----------
QWEN_REF_TEXT = "Привет, я Альтрон, твой голосовой помощник. Чем могу помочь сегодня?"
_qwen = {"m": None, "loading": False, "bad": False}
_qwen_lock = threading.Lock()


def _qwen_load(cfg: dict) -> None:
    """Загрузить Qwen3-TTS (первый раз — скачать ~1,5 ГБ). Идёт в фоне; пока не готов, говорит Piper."""
    if _qwen["m"] is not None or _qwen["loading"] or _qwen["bad"]:
        return
    _qwen["loading"] = True
    try:
        import voice_models
        from huggingface_hub import snapshot_download
        from mlx_audio.tts.utils import load_model
        _, repo = voice_models.free_engine(cfg)      # версия закреплена (voice_models.QWEN)
        m = load_model(snapshot_download(repo, revision=voice_models.QWEN.get(repo)))
        with _qwen_lock:                       # прогрев потоком: без потока пик памяти ≈5,7 ГБ, потоком ≈3,6
            for _ in m.generate(text="Да.", stream=True, streaming_interval=0.5, **_qwen_kw()):
                pass
            try:
                import mlx.core as mx
                mx.clear_cache()
            except Exception:  # noqa: BLE001
                pass
        _qwen["m"] = m
    except Exception:  # noqa: BLE001 — нет mlx-audio / сети / памяти: остаётся Piper
        _qwen["bad"] = True
    finally:
        _qwen["loading"] = False


def _qwen_kw() -> dict:
    return {"lang_code": "russian", "ref_audio": str(ROOT / "voice" / "qwen" / "altron_ref.wav"),
            "ref_text": QWEN_REF_TEXT}


def qwen_stream(text: str, cfg: dict, stopped=lambda: False):
    """Куски float32 @24000 по мере синтеза (первый ≈0,5–1 с на M1). Модель не готова — ничего не отдаёт."""
    import voice_models
    if voice_models.free_engine(cfg)[0] != "qwen":    # Мак 8 ГБ (auto) — Qwen не грузим, говорит Piper
        return
    m = _qwen["m"]
    if m is None:
        if not _qwen["loading"]:
            threading.Thread(target=_qwen_load, args=(cfg,), daemon=True).start()
        return
    with _qwen_lock:
        for r in m.generate(text=text, stream=True, streaming_interval=0.5, **_qwen_kw()):
            if stopped():
                return
            yield np.asarray(r.audio, dtype=np.float32)


UZ_OFFLINE = "Без интернета по-узбекски сказать не могу, текст на экране."
_tl = threading.local()               # audit #171: дошёл ли последний поток синтеза до конца (в этом потоке)


def stream_ok() -> bool:
    """True — последний eleven_stream в этом потоке отдал звук целиком (не оборвался посреди фразы)."""
    return bool(getattr(_tl, "done", False))


QUOTA = {"until": 0.0, "told": 0.0}   # audit #154: кредиты ElevenLabs кончились / ключ отклонён — до until сразу запасной голос


def quota_out() -> bool:
    import time
    return QUOTA["until"] > time.time()


def _bad_status(code: int, body: str, text: str) -> None:
    """audit #154: код ответа ElevenLabs — в журнал; 401/402/quota — 5 минут не ходить в облако, один раз сказать."""
    import time
    note_fallback(f"elevenlabs {code} {re.sub(r'\s+', ' ', body)[:80]}", text)
    try:
        import altron as A
        A.log("tts_http", code=code, body=body[:200])
    except Exception:  # noqa: BLE001
        pass
    if code == 429 and not re.search(r"quota|credit", body, re.I):
        QUOTA["until"] = time.time() + 20               # перегруз/одновременные запросы — коротко
    elif code in (401, 402) or re.search(r"quota|credit", body, re.I):
        QUOTA["until"] = time.time() + 300
        if time.time() - QUOTA["told"] > 6 * 3600:
            QUOTA["told"] = time.time()
            try:
                import tasks_sched
                tasks_sched.push_say("Голос ElevenLabs недоступен: похоже, кончились кредиты. Пока говорю запасным голосом.")
            except Exception:  # noqa: BLE001
                pass


def count_chars(n: int) -> None:
    """audit #195: учёт символов ElevenLabs по дням и процессам (cache/tts_chars.json); раз в сутки — остаток."""
    import json
    import os
    import sys
    import time
    if os.environ.get("ALTRON_SELFTEST") == "1" or n <= 0:
        return
    p = ROOT / "cache" / "tts_chars.json"
    try:
        with _cnt_lock:
            d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            day, proc = time.strftime("%F"), Path(sys.argv[0]).name or "?"
            d.setdefault(day, {})[proc] = d.get(day, {}).get(proc, 0) + n
            for k in sorted(k for k in d if k[:2] == "20")[:-14]:
                d.pop(k, None)
            check = time.time() - d.get("_checked", 0) > 86400
            if check:
                d["_checked"] = time.time()
            p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        if check:
            threading.Thread(target=check_quota, daemon=True).start()
    except Exception:  # noqa: BLE001
        pass


_cnt_lock = threading.Lock()


def check_quota() -> dict:
    """audit #195: остаток символов ElevenLabs (/v1/user/subscription); меньше 10 % — один раз сказать заранее."""
    import json
    out: dict = {}
    try:
        kf = ROOT / "config" / "elevenlabs.key"
        if not kf.exists() or offline():
            return out
        r = _client().get("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": kf.read_text().strip()},
                          timeout=5)
        if r.status_code != 200:
            return out
        s = r.json()
        used, lim = int(s.get("character_count", 0)), int(s.get("character_limit", 0))
        out = {"used": used, "limit": lim, "left": max(0, lim - used)}
        p = ROOT / "cache" / "tts_chars.json"
        with _cnt_lock:
            d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            d["_quota"] = out
            p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        if lim and out["left"] < lim * 0.1:
            import tasks_sched
            tasks_sched.push_say(f"Символов голоса ElevenLabs осталось мало: {out['left']} из {lim}.")
    except Exception:  # noqa: BLE001
        pass
    return out


_RU1 = "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать " \
       "пятнадцать шестнадцать семнадцать восемнадцать девятнадцать".split()
_RU10 = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят", "девяносто"]
_RU100 = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот", "восемьсот", "девятьсот"]


def num_words(n: int) -> str:
    """Целое число словами (именительный падеж): 1211867 → «один миллион двести одиннадцать тысяч …»."""
    if n < 0:
        return "минус " + num_words(-n)
    if n == 0:
        return "ноль"

    def tri(x: int, fem: bool) -> list[str]:
        out = [_RU100[x // 100]] if x >= 100 else []
        x %= 100
        if x >= 20:
            out.append(_RU10[x // 10])
            x %= 10
        if x:
            w = _RU1[x]
            if fem and x in (1, 2):
                w = "одна" if x == 1 else "две"
            out.append(w)
        return out
    words, scales = [], [(10 ** 9, ("миллиард", "миллиарда", "миллиардов"), False),
                         (10 ** 6, ("миллион", "миллиона", "миллионов"), False), (1000, ("тысяча", "тысячи", "тысяч"), True)]
    for base, forms, fem in scales:
        k, n = divmod(n, base)
        if k:
            words += tri(k, fem)
            m = k % 100
            words.append(forms[2] if 11 <= m <= 14 else forms[0] if m % 10 == 1 else forms[1] if 2 <= m % 10 <= 4 else forms[2])
    words += tri(n, False)
    return " ".join(w for w in words if w)


_LAT_RU = [("sh", "ш"), ("ch", "ч"), ("th", "з"), ("ph", "ф"), ("oo", "у"), ("ee", "и"), ("ck", "к"), ("qu", "кв"),
           ("a", "а"), ("b", "б"), ("c", "к"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"), ("h", "х"), ("i", "и"),
           ("j", "дж"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("q", "к"), ("r", "р"),
           ("s", "с"), ("t", "т"), ("u", "у"), ("v", "в"), ("w", "в"), ("x", "кс"), ("y", "и"), ("z", "з")]


def for_silero(text: str) -> str:
    """audit #152: Silero молча пропускает цифры и латиницу — числа словами, латиница грубым транслитом."""
    t = re.sub(r"(\d+)[.,](\d+)", lambda m: f"{num_words(int(m.group(1)))} и {num_words(int(m.group(2)))}", text)
    t = re.sub(r"(\d{1,2}):(\d{2})\b", lambda m: f"{num_words(int(m.group(1)))} "
               + ("ноль-ноль" if m.group(2) == "00" else ("ноль " if m.group(2)[0] == "0" else "") + num_words(int(m.group(2)))), t)
    t = re.sub(r"\d{1,12}", lambda m: num_words(int(m.group(0))), t)

    def lat(m: re.Match) -> str:
        w = m.group(0).lower()
        for a, b in _LAT_RU:
            w = w.replace(a, b)
        return w
    return re.sub(r"[A-Za-z]+", lat, t)


def free_wav(text: str, wav: Path, cfg: dict) -> bool:
    """Бесплатный голос без ключа и без сети: Qwen3-TTS (free_voice: qwen) → Piper (piper_voice) → macOS say."""
    if cfg.get("free_voice", "piper") == "qwen" and language(text) != "uz":
        try:
            parts = list(qwen_stream(text, cfg))
            if parts:
                pcm = (np.clip(np.concatenate(parts), -1, 1) * 32767).astype(np.int16)
                with wave.open(str(wav), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(24000)
                    w.writeframes(pcm.tobytes())
                return True
        except Exception:  # noqa: BLE001
            pass
    if cfg.get("free_voice", "piper") in ("piper", "qwen"):
        try:
            with _lock:
                pv = _piper_get(cfg)
                if pv is not None:
                    with wave.open(str(wav), "wb") as w:
                        pv.synthesize_wav(text, w)
                    return True
        except Exception:  # noqa: BLE001
            pass
    aiff = wav.with_suffix(".aiff")
    subprocess.run(["say", "-v", cfg.get("voice", "Milena"), "-o", str(aiff), text], check=False)
    if not aiff.exists():
        return False
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@22050", str(aiff), str(wav)], check=False)
    aiff.unlink(missing_ok=True)
    return wav.exists()


_silero_model = {"m": None}


def silero_warm(delay: float = 15.0) -> None:
    """21.12 живой журнал: ElevenLabs завис → запасной Silero грузился холодным ~3 с (первый звук 7,55 с).
    Один раз в фоне подгрузить модель заранее (CPU, ~1 с) — запасной голос отвечает за ~0,8 с."""
    if _silero_model["m"] is not None or _silero_model.get("warming"):
        return
    _silero_model["warming"] = True

    def run() -> None:
        import time
        time.sleep(delay)
        try:
            path = ROOT / "voice" / "silero" / "v4_ru.pt"
            if not path.exists():
                return
            import torch
            with _lock:
                if _silero_model["m"] is None:
                    torch.set_num_threads(4)
                    _silero_model["m"] = torch.package.PackageImporter(str(path)).load_pickle("tts_models", "model")
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=run, daemon=True, name="silero-warm").start()


def _silero(text: str, wav: Path, speaker: str) -> bool:
    """Silero TTS v4 (офлайн, модель voice/silero/v4_ru.pt)."""
    path = ROOT / "voice" / "silero" / "v4_ru.pt"
    if not path.exists():
        return False
    text = for_silero(text)                          # audit #152: цифры и латиница — словами
    try:
        import torch
        with _lock:
            if _silero_model["m"] is None:
                torch.set_num_threads(4)
                _silero_model["m"] = torch.package.PackageImporter(str(path)).load_pickle("tts_models", "model")
            audio = None
            for part in re.split(r"(?<=[.!?])\s+", text):   # Silero не любит длинные куски
                if not part.strip():
                    continue
                a = _silero_model["m"].apply_tts(text=part[:900], speaker=speaker, sample_rate=48000,
                                                 put_accent=True, put_yo=True)
                audio = a if audio is None else torch.cat([audio, torch.zeros(7200), a])
        if audio is None:
            return False
        pcm = (audio.clamp(-1, 1).numpy() * 32767).astype(np.int16)
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(pcm.tobytes())
        return True
    except Exception:  # noqa: BLE001
        return False


UZ_WORDS = re.compile(r"\b(men|sen|siz|salom|rahmat|va|bu|nima|qanday|yaxshi|kerak|uchun|bilan|emas|bor|yo'q|"
                      r"qil\w*|bo'l\w*|ko'r\w*|aloqada|kanal\w*|obuna)\b|[og][ʻ'`’]", re.I)


UZ_SURE = re.compile(r"\b(salom|assalomu|rahmat|qanday|qanaqa|yaxshi|kerak\w*|uchun|bilan|emas|nima\w*|yo'q|ertaga|bugun|"
                     r"hozir|kecha|iltimos|aloqada|obuna\w*|qil\w*|bo'l\w*|ko'r\w*)\b", re.I)
UZ_WEAK = re.compile(r"\b(men|sen|siz|va|bu|bor|kanal\w*)\b|\b\w*q(?!u)\w*\b|\b(?!o'clock)\w*[og][ʻ'`’][a-z]\w*", re.I)


def uz_score(text: str) -> float:
    """audit #166: «сильное» узбекское слово — 2 балла, слабый признак (men, bu, q без u, o'/g') — 1."""
    return 2 * len(UZ_SURE.findall(text)) + len(UZ_WEAK.findall(text))


def language(text: str) -> str:
    """ru — кириллица; uz — латиница с узбекскими словами; иначе пусть модель решит сама."""
    cyr = len(re.findall(r"[а-яё]", text, re.I))
    lat = len(re.findall(r"[a-z]", text, re.I))
    if lat > cyr and uz_score(text) >= 2:
        return "uz"
    return "ru" if cyr >= lat else ""


_http = {"c": None}


def _client():
    """Одно соединение с ElevenLabs на все фразы. 04.12 night: keep-alive 300 с вместо 5 с по умолчанию —
    после паузы >5 с каждый ответ платил ~0,25 с за новое TLS-рукопожатие (замер: 0,49 против 0,24 с)."""
    import httpx
    if _http["c"] is None:
        _http["c"] = httpx.Client(timeout=httpx.Timeout(30, connect=4), limits=httpx.Limits(keepalive_expiry=300))
    return _http["c"]


def _rewarm() -> None:
    """21.12 «задержки»: после «стоп» посреди фразы и после сбоя соединение с ElevenLabs закрыто, а метка «свежее»
    уже стоит — следующая фраза платила за новое TLS-рукопожатие (замер: 0,22 → 0,48–0,58 с, в плохую минуту 2–3 с,
    журнал tts_slow 01:03). Сразу открыть новое в фоне, не чаще раза в 2 с."""
    import threading
    import time
    _http["cold"] = True
    if time.time() - _http.get("rw", 0) < 2:
        return
    _http["rw"] = time.time()

    def run() -> None:
        try:
            if not offline():
                _client().get("https://api.elevenlabs.io/v1/models", timeout=3)
                _http["t"], _http["cold"] = time.time(), False
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=run, daemon=True).start()


def warm_net(cfg: dict) -> None:
    """Прогреть соединение с облачным голосом, пока человек ещё говорит (в фоне, без ключа и без квоты)."""
    import time
    if main_voice(cfg)["engine"] == "free":           # нет ключа: в облако не ходим, греем бесплатный голос
        if not _piper.get("warmed"):
            _piper["warmed"] = True
            warm_free(cfg)
        return
    if cfg.get("voice_engine", "elevenlabs") != "elevenlabs" or not cfg.get("tts_prewarm", True):
        return
    if time.time() - _http.get("t", 0) < 30 and not _http.get("cold"):   # соединение и так свежее
        return
    _http["t"] = time.time()
    try:
        if not offline():
            _client().get("https://api.elevenlabs.io/v1/models", timeout=3)
            _http["cold"] = False
    except Exception:  # noqa: BLE001
        pass
NET = {"bad_until": 0.0}      # облачный голос не ответил по сети — до этого времени сразу офлайн


def offline() -> bool:
    """Интернета нет: сторож core/netwatch.py (cache/offline.flag) или облако только что не ответило."""
    import time
    if (ROOT / "cache" / "local_only.flag").exists():   # «локальный режим» — всё на Маке
        return True
    try:   # 21.12 opt: быстрый сторож процесса голоса (netwatch._egress, раз в 0,2 с) — «сети нет» за ~1 с
        import netwatch
        netwatch.egress_kick()   # после тишины сторож спит до 2 с — пусть проверит сейчас (не ждём)
        if netwatch.egress_down():
            return True
        if netwatch.EGRESS["run"] and netwatch.EGRESS["up"] and time.time() - netwatch.EGRESS["checked"] < 4 \
                and NET["bad_until"] > time.time() and time.time() - netwatch.EGRESS["changed"] < 3:
            NET["bad_until"] = 0.0   # сеть только что вернулась — старая пометка «облако не ответило» не держит офлайн
    except Exception:  # noqa: BLE001
        pass
    if NET["bad_until"] > time.time():
        # пометку ставит один неудачный запрос — проверить сеть за ~0,7 с, а не верить ей минуту
        # 21.12 «задержки»: при плохой сети проверка (3 адреса × 0,7 с) шла на КАЖДЫЙ вызов — до 2,1 с, а вызовов
        # на одну фразу несколько (синтез, повтор, распознавание). Ответ помним 3 с; флаг сторожа — без проверки.
        try:
            import netwatch
            if netwatch.is_offline() or time.time() - NET.get("probe", 0.0) < 3:
                return True
            NET["probe"] = time.time()
            if netwatch.online(timeout=0.7):
                NET["bad_until"], NET["probe"] = 0.0, 0.0
                return False
            NET["probe"] = time.time()
        except Exception:  # noqa: BLE001
            pass
        return True
    try:
        import netwatch
        return netwatch.is_offline()
    except Exception:  # noqa: BLE001 — сторожа нет: считаем, что сеть есть
        return False


def _eleven(text: str, wav: Path, cfg: dict) -> bool:
    """ElevenLabs (облако). Ключ — config/elevenlabs.key. Нет сети или ошибка API → False (офлайн-голос)."""
    key_file = ROOT / "config" / "elevenlabs.key"
    voice_id = cfg.get("elevenlabs_voice_id", "")
    if not key_file.exists() or not voice_id or offline() or quota_out():   # audit #153/#154
        return False
    try:
        import httpx
        _client()                # одно соединение на все фразы: без лишних TLS-рукопожатий
        # 21.12 audit #181: та же быстрая модель, что у потока и метки кэша — повтор не звучит другим голосом
        body = {"text": text, "model_id": cfg.get("elevenlabs_model_fast") or cfg.get("elevenlabs_model", "eleven_v4")}
        lang = language(text)
        if lang:
            body["language_code"] = lang
        r = _http["c"].post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                       params={"output_format": "pcm_22050"},
                       headers={"xi-api-key": key_file.read_text().strip()},
                       json=body)
        if r.status_code != 200:
            _bad_status(r.status_code, r.text, text)
            return False
        if len(r.content) < 1000:
            return False
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(r.content)
        count_chars(len(text))
        return True
    except Exception:  # noqa: BLE001
        return False


_fails = [0]


def _heal(e: Exception) -> None:
    """Самолечение озвучки: 2 сбоя подряд — выбросить соединение (новый TLS), записать в лог."""
    _fails[0] += 1
    if _fails[0] >= 2:
        try:
            if _http["c"] is not None:
                _http["c"].close()
        except Exception:  # noqa: BLE001
            pass
        _http["c"] = None
        _fails[0] = 0
        try:
            import altron as A
            A.log("tts_heal", error=str(e)[:120])
        except Exception:  # noqa: BLE001
            pass


def openai_stream(text: str, cfg: dict, lang: str | None = None):
    """Облачный голос по OpenAI-совместимому API (/v1/audio/speech, pcm 24 кГц → 22050).
    Включается только явно: voice_engine: openai (или tts_url/tts_key_file для любого совместимого сервера)."""
    url = cfg.get("tts_url", "https://api.openai.com/v1").rstrip("/") + "/audio/speech"
    kf = ROOT / cfg.get("tts_key_file", "config/openai.key")
    if not kf.exists() or not text.strip():
        return
    import httpx
    import numpy as np
    body = {"model": cfg.get("openai_tts_model", "gpt-4o-mini-tts"), "voice": cfg.get("openai_voice", "onyx"),
            "input": clean(text), "response_format": "pcm"}
    if cfg.get("openai_tts_instructions"):
        body["instructions"] = cfg["openai_tts_instructions"]
    try:
        with httpx.stream("POST", url, headers={"Authorization": f"Bearer {kf.read_text().strip()}"}, json=body,
                          timeout=httpx.Timeout(30, connect=3, read=5)) as r:
            if r.status_code != 200:
                return
            rest = b""
            _tl.done = False
            for b in r.iter_bytes(9600):
                b = rest + b
                cut = len(b) - len(b) % 2
                rest = b[cut:]
                if cut:
                    a = np.frombuffer(b[:cut], "<i2").astype(np.float32)
                    a = np.interp(np.arange(0, len(a), 24000 / 22050), np.arange(len(a)), a)
                    yield a.astype("<i2").tobytes()
            _tl.done = True
    except Exception as e:  # noqa: BLE001
        _heal(e)


def eleven_stream(text: str, cfg: dict, fast: bool = False, lang: str | None = None, prev: str | None = None):
    _tl.done = False
    if not has_key(cfg) or quota_out():               # нет ключа / кончились кредиты (audit #154) — ни одного запроса
        return
    if cfg.get("voice_engine") == "openai":           # «голос через openai» (voice_extra) — замена этапа TTS
        yield from openai_stream(text, cfg, lang)
        return
    yield from _eleven_stream(text, cfg, fast, lang, prev)


def _eleven_stream(text: str, cfg: dict, fast: bool = False, lang: str | None = None, prev: str | None = None):
    """ElevenLabs потоком: куски PCM 16 бит @22050 по мере синтеза (первый ≈0,25 с).
    Ошибка до первого куска — ничего не отдаёт (дальше офлайн-голос)."""
    key_file = ROOT / "config" / "elevenlabs.key"
    voice_id = cfg.get("elevenlabs_voice_id", "")
    text = clean(text, cfg)                          # audit2112 #190: метки — только при tts_emotion_tags: true
    if not key_file.exists() or not voice_id or not text:
        return
    model = cfg.get("elevenlabs_model_fast") if fast and cfg.get("elevenlabs_model_fast") else \
        cfg.get("elevenlabs_model", "eleven_v4")
    body = {"text": text, "model_id": model}
    if prev and cfg.get("voice_prev_text", True):    # 21.12 «голос рвётся»: интонация продолжает прошлую фразу ответа
        body["previous_text"] = clean(prev)[-300:]
    if float(cfg.get("tts_speed", 1.0)) != 1.0:      # «говори быстрее/медленнее» (voice_extra)
        body["voice_settings"] = {"speed": float(cfg["tts_speed"])}
    lang = lang or language(text)
    if lang and re.fullmatch(r"[a-z]{2}", lang):      # любой язык (es, hi, de…) — мультиязычная модель
        body["language_code"] = lang
    try:
        import httpx
        _client()
        _http["t"] = __import__("time").time()
        if offline():
            return                                   # интернета нет — сразу офлайн-голос
        _t0, _slow, _done = __import__("time").time(), True, False
        with _http["c"].stream("POST", f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream",
                               params={"output_format": "pcm_22050"},
                               headers={"xi-api-key": key_file.read_text().strip()}, json=body,
                               timeout=httpx.Timeout(30, connect=2.5, read=2.5)) as r:
            if r.status_code != 200:
                r.read()
                _bad_status(r.status_code, r.text, text)   # audit #154: причина — в журнал
                return
            _fails[0] = 0
            rest = b""
            _th = __import__("time").time() - _t0
            for b in r.iter_bytes(4410):
                if _slow:                            # 21.12: редкий первый звук через 8–10 с — писать, на каком шаге
                    _slow = False
                    _tf = __import__("time").time() - _t0
                    if _tf > 2.0:
                        try:
                            import altron as _A
                            _A.log("tts_slow", headers=round(_th, 2), first=round(_tf, 2), model=model, chars=len(text))
                        except Exception:  # noqa: BLE001
                            pass
                b = rest + b
                cut = len(b) - len(b) % 2
                rest = b[cut:]
                if cut:
                    yield b[:cut]
            _done = _tl.done = True
            count_chars(len(text))
    except GeneratorExit:                            # фразу оборвали («стоп», перебили): соединение закрыто — греем новое
        if not _done and cfg.get("tts_prewarm", True):
            _rewarm()
        raise
    except Exception as e:  # noqa: BLE001 — нет сети: офлайн-голос
        import httpx
        _heal(e)
        if isinstance(e, (httpx.TimeoutException, httpx.NetworkError)):
            NET["bad_until"] = __import__("time").time() + 60   # минуту не ждать облачные голоса
        elif cfg.get("tts_prewarm", True):
            _rewarm()                                # сбой не сетевой (обрыв потока): следующая фраза — по тёплому
        return


def envelope(wav: Path, step: float = 0.03) -> list[float]:
    """Громкость голоса по шагам 30 мс (0..1) — для ядра и подсветки клавиатуры."""
    with wave.open(str(wav)) as w:
        sr, n = w.getframerate(), w.getnframes()
        data = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
    hop = max(1, int(sr * step))
    lv = [float(np.sqrt(np.mean(data[i:i + hop] ** 2))) for i in range(0, len(data), hop)]
    peak = max(lv) or 1.0
    return [round(min(1.0, (v / peak) ** 0.7), 3) for v in lv]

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
    return f"v2|{v['engine']}|{v['id']}"


def note_fallback(why: str, text: str) -> None:
    """Записать, что основной голос не ответил (logs/voice-fallback.log) — чтобы было видно, когда и почему."""
    import time
    try:
        with open(ROOT / "logs" / "voice-fallback.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {why}: {text[:60]}\n")
    except Exception:  # noqa: BLE001
        pass


EMO_KEEP = re.compile(r"\[(laughs|whispers|sighs|excited|happy|sad|sarcastic|serious)\]")


def clean(text: str) -> str:
    tags = EMO_KEEP.findall(text)                     # метки эмоций ElevenLabs v3 — сохранить
    t = EMO_KEEP.sub(lambda m: f"\x01{m.group(1)}\x02", text) if tags else text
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
        if _eleven(text, wav, cfg):
            return True
        if not offline():
            import time
            time.sleep(0.4)
            if _eleven(text, wav, cfg):
                return True
        note_fallback("offline" if offline() else "elevenlabs-fail", text)
        return language(text) != "uz" and _silero(text, wav, v["backup"])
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


def _silero(text: str, wav: Path, speaker: str) -> bool:
    """Silero TTS v4 (офлайн, модель voice/silero/v4_ru.pt)."""
    path = ROOT / "voice" / "silero" / "v4_ru.pt"
    if not path.exists():
        return False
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


def language(text: str) -> str:
    """ru — кириллица; uz — латиница с узбекскими словами; иначе пусть модель решит сама."""
    cyr = len(re.findall(r"[а-яё]", text, re.I))
    lat = len(re.findall(r"[a-z]", text, re.I))
    if lat > cyr and len(UZ_WORDS.findall(text)) >= 1:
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
    if time.time() - _http.get("t", 0) < 30:          # соединение и так свежее
        return
    _http["t"] = time.time()
    try:
        if not offline():
            _client().get("https://api.elevenlabs.io/v1/models", timeout=3)
    except Exception:  # noqa: BLE001
        pass
NET = {"bad_until": 0.0}      # облачный голос не ответил по сети — до этого времени сразу офлайн


def offline() -> bool:
    """Интернета нет: сторож core/netwatch.py (cache/offline.flag) или облако только что не ответило."""
    import time
    if (ROOT / "cache" / "local_only.flag").exists():   # «локальный режим» — всё на Маке
        return True
    if NET["bad_until"] > time.time():
        # пометку ставит один неудачный запрос — проверить сеть за ~0,7 с, а не верить ей минуту
        try:
            import netwatch
            if netwatch.online(timeout=0.7):
                NET["bad_until"] = 0.0
                return False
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
    if not key_file.exists() or not voice_id:
        return False
    try:
        import httpx
        _client()                # одно соединение на все фразы: без лишних TLS-рукопожатий
        body = {"text": text, "model_id": cfg.get("elevenlabs_model", "eleven_v4")}
        lang = language(text)
        if lang:
            body["language_code"] = lang
        r = _http["c"].post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                       params={"output_format": "pcm_22050"},
                       headers={"xi-api-key": key_file.read_text().strip()},
                       json=body)
        if r.status_code != 200 or len(r.content) < 1000:
            return False
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(r.content)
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
            for b in r.iter_bytes(9600):
                b = rest + b
                cut = len(b) - len(b) % 2
                rest = b[cut:]
                if cut:
                    a = np.frombuffer(b[:cut], "<i2").astype(np.float32)
                    a = np.interp(np.arange(0, len(a), 24000 / 22050), np.arange(len(a)), a)
                    yield a.astype("<i2").tobytes()
    except Exception as e:  # noqa: BLE001
        _heal(e)


def eleven_stream(text: str, cfg: dict, fast: bool = False, lang: str | None = None):
    if not has_key(cfg):                              # нет ключа — ни одного сетевого запроса
        return
    if cfg.get("voice_engine") == "openai":           # «голос через openai» (voice_extra) — замена этапа TTS
        yield from openai_stream(text, cfg, lang)
        return
    yield from _eleven_stream(text, cfg, fast, lang)


def _eleven_stream(text: str, cfg: dict, fast: bool = False, lang: str | None = None):
    """ElevenLabs потоком: куски PCM 16 бит @22050 по мере синтеза (первый ≈0,25 с).
    Ошибка до первого куска — ничего не отдаёт (дальше офлайн-голос)."""
    key_file = ROOT / "config" / "elevenlabs.key"
    voice_id = cfg.get("elevenlabs_voice_id", "")
    text = clean(text)
    if not key_file.exists() or not voice_id or not text:
        return
    model = cfg.get("elevenlabs_model_fast") if fast and cfg.get("elevenlabs_model_fast") else \
        cfg.get("elevenlabs_model", "eleven_v4")
    body = {"text": text, "model_id": model}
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
        with _http["c"].stream("POST", f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream",
                               params={"output_format": "pcm_22050"},
                               headers={"xi-api-key": key_file.read_text().strip()}, json=body,
                               timeout=httpx.Timeout(30, connect=2.5, read=2.5)) as r:
            if r.status_code != 200:
                return
            _fails[0] = 0
            rest = b""
            for b in r.iter_bytes(4410):
                b = rest + b
                cut = len(b) - len(b) % 2
                rest = b[cut:]
                if cut:
                    yield b[:cut]
    except Exception as e:  # noqa: BLE001 — нет сети: офлайн-голос
        import httpx
        _heal(e)
        if isinstance(e, (httpx.TimeoutException, httpx.NetworkError)):
            NET["bad_until"] = __import__("time").time() + 60   # минуту не ждать облачные голоса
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

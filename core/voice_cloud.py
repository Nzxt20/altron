"""Облачные помощники голоса: распознавание Groq Whisper и голос Microsoft Edge TTS.

Groq Whisper (whisper-large-v3-turbo): только команды ПОСЛЕ слова «Альтрон» (само слово ловится на Mac).
Узбекский — 0,5–1,5 с против 7–45 с у локальной turbo (её веса вытесняются в своп); уверенный русский
остаётся на локальной small (0,2 с), облако добавило бы 0,3–0,6 с. Режим — config.yaml asr_cloud.

Edge TTS (edge-tts, MIT): узбекские голоса uz-UZ-SardorNeural / MadinaNeural и бесплатный запасной русский
(ru-RU-DmitryNeural), если ElevenLabs недоступен. Нестабилен (иногда «нет аудио»), поэтому повтор и таймаут.
"""
from __future__ import annotations

import asyncio
import io
import subprocess
import threading
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
GROQ_STT = "https://api.groq.com/openai/v1/audio/transcriptions"
LIMITS: dict = {}                     # последние x-ratelimit-* от Groq STT
_state = {"busy_until": 0.0, "c": None}


def _client():
    import httpx
    if _state["c"] is None:
        # 04.12 night: keep-alive 5 с (по умолчанию) — почти каждая фраза платила +0,25–0,5 с за новое TLS
        _state["c"] = httpx.Client(timeout=httpx.Timeout(10, connect=3), limits=httpx.Limits(keepalive_expiry=300))
    return _state["c"]


def warm() -> None:
    """Открыть TLS-соединение с Groq заранее (вызывается в начале речи, в фоне): без ключа, без лимита."""
    if time.time() - _state.get("warm_t", 0) < 30:
        return
    _state["warm_t"] = time.time()
    try:
        _client().get("https://api.groq.com/openai/v1/models", timeout=3)
    except Exception:  # noqa: BLE001
        pass


def _wav(audio: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


def stt(audio: np.ndarray, lang: str | None, prompt: str = "", timeout: float = 2.5) -> dict | None:
    """Groq Whisper. None — нет ключа, лимит, нет сети или дольше timeout (тогда распознаём на Mac)."""
    key_file = ROOT / "config" / "groq.key"
    import voice
    if not key_file.exists() or _state["busy_until"] > time.time() or voice.offline():
        return None                                  # нет интернета — распознаём только на Mac
    import httpx
    t0 = time.time()
    data = {"model": "whisper-large-v3-turbo", "response_format": "verbose_json", "temperature": "0"}
    if lang in ("ru", "uz", "en"):
        data["language"] = lang
    if prompt:
        data["prompt"] = prompt
    try:
        r = _client().post(GROQ_STT, headers={"Authorization": f"Bearer {key_file.read_text().strip()}"},
                           files={"file": ("cmd.wav", _wav(audio), "audio/wav")}, data=data,
                           timeout=httpx.Timeout(timeout, connect=min(1.5, timeout)))
    except Exception:  # noqa: BLE001 — таймаут/сеть
        _state["busy_until"] = time.time() + 20
        return None
    LIMITS.update({k[len("x-ratelimit-"):]: v for k, v in r.headers.items() if k.startswith("x-ratelimit-")})
    if r.status_code == 429:
        _state["busy_until"] = time.time() + 60
        return None
    if r.status_code != 200:
        return None
    j = r.json()
    segs = j.get("segments") or []
    lp = float(np.mean([s.get("avg_logprob", 0) for s in segs])) if segs else 0.0
    nsp = float(np.mean([s.get("no_speech_prob", 0) for s in segs])) if segs else 0.0
    return {"text": (j.get("text") or "").strip(), "lang": lang or j.get("language"), "lp": round(lp, 2),
            "nsp": round(nsp, 2), "secs": round(time.time() - t0, 2), "model": "groq-whisper"}


def gemini_stt(audio: np.ndarray, lang: str | None = None, timeout: float = 6.0) -> dict | None:
    """Распознавание через Google (Gemini, аудио на вход). Ключ — config/gemini.key. asr_provider: gemini."""
    key_file = ROOT / "config" / "gemini.key"
    import voice
    if not key_file.exists() or voice.offline():
        return None
    import base64

    import httpx
    t0 = time.time()
    names = {"ru": "русском", "uz": "узбекском", "en": "английском"}
    ask = "Дословно запиши речь из аудио" + (f" на {names[lang]} языке" if lang in names else "") + \
        ". Только текст, без пояснений. Если речи нет — пустой ответ."
    model = "gemini-2.5-flash"
    try:
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                       params={"key": key_file.read_text().strip()}, timeout=timeout,
                       json={"contents": [{"parts": [{"text": ask}, {"inline_data": {
                           "mime_type": "audio/wav", "data": base64.b64encode(_wav(audio)).decode()}}]}],
                           "generationConfig": {"temperature": 0}})
        parts = r.json()["candidates"][0]["content"]["parts"]
        text = " ".join(p.get("text", "") for p in parts).strip()
    except Exception:  # noqa: BLE001
        return None
    return {"text": text, "lang": lang or "ru", "lp": 0.0, "nsp": 0.0, "secs": round(time.time() - t0, 2),
            "model": "gemini-stt"}


# ---------- Edge TTS ----------
EDGE_VOICE = {"uz": "uz-UZ-SardorNeural", "ru": "ru-RU-DmitryNeural"}
FFMPEG = next((str(p) for p in (Path.home() / ".local/bin/ffmpeg", Path("/opt/homebrew/bin/ffmpeg"),
                                Path("/usr/local/bin/ffmpeg")) if p.exists()), "ffmpeg")


def _edge_mp3(text: str, voice: str, timeout: float) -> bytes:
    import edge_tts

    async def go() -> bytes:
        out = bytearray()
        async for c in edge_tts.Communicate(text, voice).stream():
            if c["type"] == "audio":
                out += c["data"]
        return bytes(out)

    res: list = []
    th = threading.Thread(target=lambda: res.append(_safe(go)), daemon=True)
    th.start()
    th.join(timeout)
    return res[0] if res and isinstance(res[0], bytes) else b""


def _safe(coro_fn):
    try:
        return asyncio.run(coro_fn())
    except Exception:  # noqa: BLE001 — «No audio received» и т.п.
        return b""


def edge_tts_pcm(text: str, lang: str = "ru", voice: str | None = None, sr: int = 22050,
                 timeout: float = 4.0, tries: int = 2) -> np.ndarray | None:
    """Текст → float32 моно @sr через Edge TTS. None — не получилось."""
    voice = voice or EDGE_VOICE.get(lang, EDGE_VOICE["ru"])
    mp3 = b""
    for _ in range(tries):
        mp3 = _edge_mp3(text, voice, timeout)
        if mp3:
            break
    if not mp3:
        return None
    p = subprocess.run([FFMPEG, "-nostdin", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1",
                        "-ar", str(sr), "pipe:1"], input=mp3, capture_output=True, timeout=10)
    if p.returncode != 0 or len(p.stdout) < 1000:
        return None
    return np.frombuffer(p.stdout, np.int16).astype(np.float32) / 32768

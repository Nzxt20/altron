"""Мгновенные отклики и кэш голоса — приём Jarvis из роликов.

Jarvis отвечает не быстрее (0,9–1,8 с на короткое, 16 с на работу), но СРАЗУ говорит короткое
«Yes sir» / «Consulting the record» / «Минуты, сэр», а полный ответ — потом. Здесь:
- ACKS: короткие фразы, синтезированные заранее (ElevenLabs) и лежащие в памяти — звучат за ~0,1 с;
- кэш синтеза: короткие фразы (≤80 символов) хранятся в cache/tts/ — повторный ответ без сети.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _P
_sys.path.insert(0, str(_P(__file__).resolve().parent))
import altron as A  # noqa: E402

import hashlib
import itertools
import re
import threading
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "cache" / "tts"
SR = 22050
MAX_CHARS = 80

ACKS = {
    "wake": ["Слушаю, сэр.", "Да, сэр?"],   # хозяин 30.11: «когда зову — отвечай „слушаю, сэр“»                       # на голое «Альтрон»
    "think": ["Секунду.", "Сейчас.", "Минуту."],                      # мозг думает дольше обычного (≤0,9 с звука)
    "search": ["Ищу.", "Секунду."],                                  # интернет, исследования
    "open": ["Открываю.", "Сейчас."],                                # управление Mac
    "uz": ["Bir daqiqa.", "Hozir."],                                 # узбекский разговор
    "offline": ["Секунду, думаю без интернета."],                     # мозг на Mac, без облака
    "repeat": ["Не расслышал, повтори.", "Повтори, пожалуйста."],     # распознана бессмыслица
    "repeat_uz": ["Eshitmadim, qaytaring."],
    "long": ["Ещё момент, сэр.", "Почти готово."],                    # 02.12: долгое дело — второй заполнитель
    "dictate": ["Диктуйте.", "Пишу."],                                # режим диктовки
    "bridge": ["Так вот.", "Продолжаю."],                             # после ложного перебивания
    "still": ["Вы ещё здесь?"],                                       # молчат после вопроса Альтрона
}
_mem: dict[str, np.ndarray] = {}
_rot = {k: itertools.cycle(v) for k, v in ACKS.items()}
_lock = threading.Lock()


def _key(text: str, tag: str) -> Path:
    h = hashlib.sha1(f"{tag}|{text.strip().lower()}".encode()).hexdigest()[:20]
    return DIR / f"{h}.pcm"


def _tag(cfg: dict) -> str:
    import voice
    return voice.cache_tag(cfg)   # голос + движок: кэш со старым голосом не подхватится (хозяин 01.12)


def get(text: str, cfg: dict) -> np.ndarray | None:
    """Готовый звук фразы (float32 @22050) или None."""
    if len(text) > MAX_CHARS:
        return None
    p = _key(text, _tag(cfg))
    with _lock:
        if p.name in _mem:
            return _mem[p.name]
    if p.exists():
        a = np.frombuffer(p.read_bytes(), np.int16).astype(np.float32) / 32768
        with _lock:
            _mem[p.name] = a
        return a
    return None


def put(text: str, cfg: dict, audio: np.ndarray) -> None:
    if len(text) > MAX_CHARS or len(audio) < SR * 0.2:
        return
    DIR.mkdir(parents=True, exist_ok=True)
    p = _key(text, _tag(cfg))
    p.write_bytes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    with _lock:
        _mem[p.name] = audio


def pick(kind: str) -> str:
    return next(_rot.get(kind, _rot["think"]))


def kind_of(command: str, lang: str | None = None) -> str:
    """Какой отклик подходит к команде."""
    if lang == "uz":
        return "uz"
    low = command.lower()
    if re.search(r"\b(найди|поищи|ищи|исследуй|изучи|узнай|погугли|что нового|новости|курс|погод)", low):
        return "search"
    if re.search(r"\b(открой|запусти|включи|выключи|закрой|поставь|сделай громче|громче|тише|громкость)", low):
        return "open"
    return "think"


def warm(cfg: dict) -> None:
    """Заранее синтезировать все отклики (в фоне при старте слуха)."""
    import voice
    for kind, phrases in ACKS.items():
        for t in phrases:
            if get(t, cfg) is not None:
                continue
            uz = kind.startswith("uz") or kind.endswith("_uz")
            pcm = b"".join(voice.eleven_stream(t, cfg, fast=True, lang="uz" if uz else "ru"))
            if len(pcm) > 2000:
                put(t, cfg, np.frombuffer(pcm, np.int16).astype(np.float32) / 32768)
            elif not uz and voice.offline() and not voice.main_voice(cfg)["strict"]:
                a = _offline_pcm(t, cfg)          # офлайн-голос в кэш — только без voice_strict (иначе застрянет чужой голос)
                if a is not None:
                    put(t, cfg, a)


def _offline_pcm(text: str, cfg: dict) -> np.ndarray | None:
    import tempfile
    import wave

    import voice
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / "a.wav"
        if not voice.to_wav(text, w, {**cfg, "voice_engine": "silero"}):
            return None
        with wave.open(str(w)) as f:
            sr, n = f.getframerate(), f.getnframes()
            a = np.frombuffer(f.readframes(n), np.int16).astype(np.float32) / 32768
    if sr != SR:
        from math import gcd

        from scipy.signal import resample_poly
        g = gcd(sr, SR)
        a = resample_poly(a, SR // g, sr // g).astype(np.float32)
    return a

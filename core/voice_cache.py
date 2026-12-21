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
MEM_MAX = 200                 # audit #194: звуков в памяти не больше
FILES_MAX = 400               # и файлов в cache/tts

_O = str(A.CFG.get("owner") or "сэр").split()[0]

ACKS = {
    "wake": ["Слушаю, сэр.", "Да, сэр?"],   # хозяин 30.11: «когда зову — отвечай „слушаю, сэр“»                       # на голое «Альтрон»
    # 21.12, хозяин: вместо тишины, пока думает, — сразу фраза с именем («услышал, сейчас отвечу»)
    "think": [f"Понял, {_O}.", f"Да, {_O}.", f"Услышал, {_O}."],        # короткое (~1 с): ответ подходит встык
    "think2": ["Секунду.", "Ещё миг."],   # 21.12 audit #179: ≤0,8 с (длиннее ack_second_max 0,9 с слух не играет);                # ответ всё ещё не готов — вторая фраза                      # мозг думает дольше обычного (≤0,9 с звука)
    "search": [f"Услышал, {_O}. Сейчас уточню.", f"Понял, {_O}. Ищу."],
    "found": ["Нашёл.", "Готово."],                                  # после долгого поиска, перед самим ответом                                  # интернет, исследования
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
        try:
            p.touch()                    # audit #194: свежесть для чистки старых
        except OSError:
            pass
        with _lock:
            _mem[p.name] = a
            while len(_mem) > MEM_MAX:
                _mem.pop(next(iter(_mem)))
        return a
    return None


def put(text: str, cfg: dict, audio: np.ndarray) -> None:
    # audit #194: фразы с цифрами («Сейчас 17:02.», «Громкость 56») каждый раз новые — в кэш не кладём
    if len(text) > MAX_CHARS or len(audio) < SR * 0.2 or re.search(r"\d", text):
        return
    DIR.mkdir(parents=True, exist_ok=True)
    p = _key(text, _tag(cfg))
    p.write_bytes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    with _lock:
        _mem[p.name] = audio
        while len(_mem) > MEM_MAX:
            _mem.pop(next(iter(_mem)))
    _prune()


def _prune() -> None:
    """audit #194: в cache/tts не больше FILES_MAX файлов — самые давно не звучавшие (mtime) удаляются."""
    try:
        files = list(DIR.glob("*.pcm"))
        if len(files) <= FILES_MAX:
            return
        files.sort(key=lambda f: f.stat().st_mtime)
        for f in files[: len(files) - FILES_MAX]:
            f.unlink(missing_ok=True)
    except OSError:
        pass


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
    import voice_brain as VB      # audit #176: фразы «нет связи» — заранее, чтобы звучали без сети
    net = [VB.SORRY, VB.OFFLINE_SORRY, VB.SLOW_WAIT.strip(), VB.OFFLINE_WAIT.strip(), VB.SEARCH_WAIT.strip()]
    for kind, phrases in list(ACKS.items()) + [("net", net)]:
        for t in phrases:
            if get(t, cfg) is not None:
                continue
            uz = kind.startswith("uz") or kind.endswith("_uz")
            pcm = b"".join(voice.eleven_stream(t, cfg, fast=True, lang="uz" if uz else "ru"))
            if len(pcm) > 2000 and voice.stream_ok():          # audit #172: оборванный поток в кэш не кладём
                put(t, cfg, np.frombuffer(pcm, np.int16).astype(np.float32) / 32768)
            elif not uz and voice.offline() and not voice.main_voice(cfg)["strict"]:
                a = _offline_pcm(t, cfg)          # офлайн-голос в кэш — только без voice_strict (иначе застрянет чужой голос)
                if a is not None:
                    put(t, cfg, a)
    if cfg.get("voice_cache_common", True):
        warm_common(cfg)


# 21.12 opt (hub, озвучка): частые короткие ответы — заранее. По spoken.log 21% коротких фраз звучали из кэша;
# «Секунду.», «Сделано.», «Запомнил.», «Слушаю.», «Остальное, в чате.» каждый раз шли в облако (0,2–0,5 с до звука).
COMMON = ["Готово.", "Секунду.", "Не понял, повтори.", "Сделано.", "Хорошо.", "Запомнил.", "Напомню.", "Слушаю.",
          "Остальное, в чате.", "Добрый вечер, сэр.", "Доброе утро, сэр.", "Добрый день, сэр.", "Сплю, сэр.",
          "Не понял выражение.", "Не расслышал, повтори."]
FREQ_MAX = 15        # сколько новых фраз синтезировать за СУТКИ (платные знаки — понемногу; аудит №180)


def frequent(n: int = 3000, min_count: int = 2) -> list[str]:
    """Короткие фразы, которые Альтрон уже говорил ≥ min_count раз (logs/spoken.log), без цифр и латиницы."""
    import collections
    import json
    f = ROOT / "logs" / "spoken.log"
    c: collections.Counter = collections.Counter()
    try:
        with f.open(encoding="utf-8", errors="ignore") as fh:
            lines = fh.readlines()[-n:]
    except OSError:
        return []
    for ln in lines:
        try:
            t = (json.loads(ln).get("text") or "").strip()
        except ValueError:
            continue
        if 2 <= len(t) <= 60 and not re.search(r"[\d«»\[\]a-zA-Z]", t):
            c[t] += 1
    return [t for t, k in c.most_common() if k >= min_count]


def warm_common(cfg: dict) -> int:
    """Догреть кэш частыми фразами (в фоне при старте слуха, после ACKS). Возвращает, сколько синтезировано."""
    import datetime
    import json
    import os
    import voice
    if os.environ.get("ALTRON_SELFTEST") or os.environ.get("ALTRON_NO_EGRESS"):
        return 0                              # самопроверка/набор аудита — ничего не синтезировать
    if not voice.has_key(cfg) or voice.offline() or voice.quota_out():
        return 0
    # аудит №180: не пачка платного синтеза — не больше FREQ_MAX фраз в СУТКИ (счётчик в cache/tts/warm_day.json)
    day_f, today = DIR / "warm_day.json", datetime.date.today().isoformat()
    try:
        day = json.loads(day_f.read_text())
    except (OSError, ValueError):
        day = {}
    used = int(day.get("n", 0)) if day.get("d") == today else 0
    made = 0
    for t in dict.fromkeys(COMMON + frequent()):
        if used + made >= FREQ_MAX:
            break
        if get(t, cfg) is not None:
            continue
        pcm = b"".join(voice.eleven_stream(t, cfg, fast=True, lang="ru"))
        if len(pcm) > 2000 and voice.stream_ok():
            put(t, cfg, np.frombuffer(pcm, np.int16).astype(np.float32) / 32768)
            made += 1
    if made:
        try:
            DIR.mkdir(parents=True, exist_ok=True)
            day_f.write_text(json.dumps({"d": today, "n": used + made}))
        except OSError:
            pass
    try:
        A.log("voice_cache_warm", made=made, today=used + made)
    except Exception:  # noqa: BLE001
        pass
    return made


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

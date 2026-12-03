"""Голос Альтрона: потоковое воспроизведение, короткие звуки и «эталон эха».

- Звук идёт прямо в динамики через sounddevice, пока ElevenLabs ещё присылает аудио
  (первый звук ≈0,3 с после отправки фразы, без файлов и afplay).
- ECHO помнит, что и насколько громко Альтрон сейчас говорит: слух по нему отличает
  эхо собственного голоса от «стоп» хозяина.
- Подсветка клавиатуры мигает в такт голосу (core/kbd/kbd).
"""
from __future__ import annotations

import collections
import queue
import re
import subprocess
import threading
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

import voice
from voice_aec import AEC

SR = 22050
KBD = Path(__file__).parent / "kbd" / "kbd"
VOX = Path(__file__).parent.parent / "cache" / "vox"   # громкость голоса для окна чата (свечение в такт)
_vox_t = [0.0]
SLICE = 1024                                  # ≈46 мс за одну запись в звуковую карту


# ---------- эталон эха ----------
class Echo:
    """Что и как громко звучит из динамиков (для подавления эха в слухе)."""

    def __init__(self) -> None:
        self.levels: collections.deque = collections.deque(maxlen=800)   # (время звучания, rms)
        self.words: collections.deque = collections.deque(maxlen=400)    # (время, слово)
        self.lock = threading.Lock()

    def played(self, t: float, rms: float) -> None:
        with self.lock:
            self.levels.append((t, rms))

    def said(self, text: str) -> None:
        now = time.time()
        with self.lock:
            for w in re.findall(r"\w+", text.lower()):
                self.words.append((now, w))
        try:   # 03.12: след «кто заговорил сам» — каждая сказанная вслух фраза в общий лог
            import os as _os, sys as _sys, json as _json, pathlib as _pl
            if _os.environ.get("ALTRON_SELFTEST") != "1":
                p = _pl.Path(__file__).resolve().parent.parent / "logs" / "spoken.log"
                with open(p, "a", encoding="utf-8") as f:
                    f.write(_json.dumps({"t": time.strftime("%F %T"), "proc": _pl.Path(_sys.argv[0]).name,
                                         "text": text[:200]}, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001
            pass

    def level(self, now: float | None = None, back: float = 0.35, ahead: float = 0.08) -> float:
        """Самая громкая часть своего голоса за последние ~0,35 с (эхо приходит с задержкой и хвостом)."""
        now = now or time.time()
        with self.lock:
            vals = [v for t, v in self.levels if now - back <= t <= now + ahead]
        return max(vals) if vals else 0.0

    def active(self, now: float | None = None, tail: float = 0.6) -> bool:
        now = now or time.time()
        with self.lock:
            return bool(self.levels) and self.levels[-1][0] > now - tail

    def played_until(self) -> float:
        """Когда закончился (закончится) последний звук Альтрона; 0 — ещё ничего не звучало."""
        with self.lock:
            return self.levels[-1][0] + SLICE / SR if self.levels else 0.0

    def recent_text(self, secs: float = 25) -> str:
        now = time.time()
        with self.lock:
            return " ".join(w for t, w in self.words if t > now - secs)

    def recent_words(self, secs: float = 25) -> set[str]:
        now = time.time()
        with self.lock:
            return {w for t, w in self.words if t > now - secs}


ECHO = Echo()


# ---------- подсветка клавиатуры ----------
class Lights:
    def __init__(self) -> None:
        self.level, self.on = 0.0, False
        self.orig: float | None = None

    def start(self) -> None:
        if not KBD.exists() or self.on:
            return
        self.on = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        try:
            out = subprocess.run([str(KBD), "get"], capture_output=True, text=True, timeout=2).stdout
            self.orig = float(out.split()[0])
        except Exception:  # noqa: BLE001
            self.orig = None
        last = -1.0
        while self.on:
            lv = round(0.08 + 0.92 * min(1.0, self.level * 6) ** 0.7, 2)
            if abs(lv - last) > 0.04:
                subprocess.Popen([str(KBD), "set", str(lv)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                last = lv
            time.sleep(0.09)
        if self.orig is not None:
            subprocess.Popen([str(KBD), "set", str(self.orig)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def stop(self) -> None:
        self.on = False


LIGHTS = Lights()


def _fade(a: np.ndarray, fin: bool, fout: bool, ms: float = 8) -> np.ndarray:
    """Плавные края куска (без щелчка на стыке с тишиной)."""
    n = min(len(a) // 2, int(SR * ms / 1000))
    if n < 2 or not (fin or fout):
        return a
    a = a.copy()
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    if fin:
        a[:n] *= ramp
    if fout:
        a[-n:] *= ramp[::-1]
    return a


# ---------- короткие звуки ----------
def _tone(freqs: list[float], dur: float = 0.07, vol: float = 0.18) -> np.ndarray:
    out = []
    for f in freqs:
        t = np.arange(int(SR * dur)) / SR
        env = np.minimum(1, t / 0.006) * np.exp(-t / (dur * 0.45))
        out.append(_fade((np.sin(2 * np.pi * f * t) * env * vol).astype(np.float32), True, True, 5))
    return np.concatenate(out)


EARCONS = {
    "wake": _tone([880, 1320], 0.06),          # «слушаю» — после слова «Альтрон»
    "more": _tone([660], 0.08, 0.12),          # «можно продолжать без слова Альтрон»
    "bye": _tone([990, 660], 0.06, 0.10),      # разговор закончен
    "stop": _tone([520], 0.05, 0.12),          # замолчал по «стоп»
    "think": _tone([523, 659, 784], 0.11, 0.05),   # «думаю» — тихое арпеджио, пока долгий ответ
    "notice": _tone([784, 988, 1175], 0.07, 0.09),  # предзвук перед несрочным сообщением
}


def fx(a: np.ndarray, kind: str, t0: float = 0.0) -> np.ndarray:
    """Эффект голоса (DSP): robot — кольцевая модуляция, radio — полоса 300–3400 Гц, deep — ниже на полтона+эхо."""
    if not kind or not len(a):
        return a
    if kind == "robot":
        t = t0 + np.arange(len(a)) / SR
        return (a * (0.55 + 0.45 * np.sin(2 * np.pi * 55 * t))).astype(np.float32)
    if kind == "radio":
        from scipy.signal import butter, sosfilt
        sos = butter(4, [300, 3400], "bandpass", fs=SR, output="sos")
        return np.clip(sosfilt(sos, a) * 1.6, -0.9, 0.9).astype(np.float32)
    if kind == "deep":
        d = int(SR * 0.06)
        out = np.copy(a)
        out[d:] += 0.25 * a[:-d]
        return out.astype(np.float32)
    return a


PAUSE = threading.Event()        # перебивание как пауза: хозяин заговорил поверх ответа — ждём, не обрываем
PAUSE_T = [0.0]                  # когда поставили паузу (дольше pause_max — сама снимается)
ACK_UNTIL = {"t": 0.0}            # до какого времени звучит мгновенный отклик (ответ ждёт его конца)


def say_now(text: str, cfg: dict) -> bool:
    """Мгновенно сказать короткую заранее синтезированную фразу (voice_cache). False — её нет в кэше."""
    import voice_cache
    a = voice_cache.get(text, cfg)
    if a is None:
        return False
    ECHO.said(text)
    a = _fade(a, True, True)
    _out(a)
    ACK_UNTIL["t"] = time.time() + len(a) / SR + 0.05
    return True


def earcon(name: str) -> None:
    """Короткий звук, не ждём его окончания."""
    a = EARCONS.get(name)
    if a is None:
        return
    _out(a)


def _out(a: np.ndarray) -> None:
    now = time.time()
    for i in range(0, len(a), SLICE):
        ECHO.played(now + i / SR, float(np.sqrt(np.mean(a[i:i + SLICE] ** 2))))
    if AEC.alive:                 # через эхоподавление: свой «дзинь» не попадёт в микрофон
        AEC.play(a)
        return
    try:
        sd.play(a, SR)
    except Exception:  # noqa: BLE001 — нет звуковой карты: молча
        pass


# ---------- синтез кусками ----------
def synth_chunks(text: str, cfg: dict, fast: bool, lang: str | None, stopped):
    """Фраза → куски float32 @22050.
    Русский: ElevenLabs потоком → Edge TTS (Dmitry, бесплатно) → офлайн (Silero/Piper/say).
    Узбекский: Edge TTS (Sardor; uz_tts: elevenlabs — наоборот) → ElevenLabs. Silero для uz не берём (CC-NC, только ru)."""
    import voice_cloud
    lang = lang or voice.language(text) or "ru"
    if voice.main_voice(cfg)["engine"] == "free":    # нет ключа ElevenLabs: сразу бесплатный голос, без сети
        if lang == "uz" and cfg.get("edge_tts", True) and not voice.offline():
            a = voice_cloud.edge_tts_pcm(text, "uz", cfg.get("edge_voice_uz"), SR)
            if a is not None:
                yield a
                return
        if cfg.get("free_voice") == "qwen" and lang != "uz":
            got = False
            try:
                for a in voice.qwen_stream(text, cfg, stopped):
                    got = True
                    yield _resample(a, 24000)
            except Exception:  # noqa: BLE001 — сбой Qwen: дальше Piper
                pass
            if got or stopped():
                return
        if not stopped():
            yield from _wav_chunks(text, cfg)
        return
    if voice.main_voice(cfg)["strict"] and cfg.get("voice_engine") in ("elevenlabs", "openai"):
        yield from _strict_chunks(text, cfg, fast, lang, stopped)
        return
    edge_first = lang == "uz" and cfg.get("uz_tts", "elevenlabs") == "edge"
    if edge_first and cfg.get("edge_tts", True) and not voice.offline():
        a = voice_cloud.edge_tts_pcm(text, "uz", cfg.get("edge_voice_uz"), SR)
        if a is not None:
            yield a
            return
    import voice_cache
    cached = voice_cache.get(text, cfg)
    if cached is not None:                   # уже говорил эту фразу — звук без сети
        yield cached
        return
    got, parts = False, []
    if cfg.get("voice_engine") == "elevenlabs":
        for b in voice.eleven_stream(text, cfg, fast=fast, lang=lang):
            if stopped():
                return
            got = True
            a = np.frombuffer(b, dtype=np.int16).astype(np.float32) / 32768
            parts.append(a)
            yield a
        if got:
            if len(text) <= voice_cache.MAX_CHARS and fast:   # короткие фразы — в кэш (голос «турбо»)
                voice_cache.put(text, cfg, np.concatenate(parts))
            return
    if not edge_first and cfg.get("edge_tts", True) and not stopped() and not voice.offline():   # ElevenLabs не ответил / кончились кредиты
        a = voice_cloud.edge_tts_pcm(text, lang if lang == "uz" else "ru",
                                     cfg.get("edge_voice_uz") if lang == "uz" else cfg.get("edge_voice_ru"), SR)
        if a is not None:
            yield a
            return
    if lang == "uz" or stopped():
        return
    tmp = Path(voice.ROOT) / "cache" / "audio" / f"say-{time.time_ns()}.wav"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    try:
        if not voice.to_wav(text, tmp, {**cfg, "voice_engine": "silero" if cfg.get("voice_engine") == "elevenlabs"
                                        else cfg.get("voice_engine")}):
            return
        with wave.open(str(tmp)) as w:
            sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
            a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
        if ch > 1:
            a = a.reshape(-1, ch).mean(axis=1)
        if sr != SR:
            from math import gcd

            from scipy.signal import resample_poly
            g = gcd(sr, SR)
            a = resample_poly(a, SR // g, sr // g).astype(np.float32)
        yield a
    finally:
        tmp.unlink(missing_ok=True)


def _resample(a, sr: int):
    if sr == SR:
        return a
    from math import gcd

    from scipy.signal import resample_poly
    g = gcd(sr, SR)
    return resample_poly(a, SR // g, sr // g).astype(np.float32)


def _wav_chunks(text: str, cfg: dict):
    """to_wav → один кусок float32 @SR."""
    tmp = Path(voice.ROOT) / "cache" / "audio" / f"say-{time.time_ns()}.wav"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    try:
        if not voice.to_wav(text, tmp, cfg):
            return
        with wave.open(str(tmp)) as w:
            sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
            a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
        if ch > 1:
            a = a.reshape(-1, ch).mean(axis=1)
        if sr != SR:
            from math import gcd

            from scipy.signal import resample_poly
            g = gcd(sr, SR)
            a = resample_poly(a, SR // g, sr // g).astype(np.float32)
        yield a
    finally:
        tmp.unlink(missing_ok=True)


def _strict_chunks(text: str, cfg: dict, fast: bool, lang: str, stopped):
    """Один голос (voice.main_voice): кэш → ElevenLabs потоком → повтор тем же голосом (полный запрос) →
    только если облака нет совсем — Silero (ru). Edge/Piper/say не звучат: лучше пауза, чем чужой голос."""
    import voice_cache
    cached = voice_cache.get(text, cfg)
    if cached is not None:
        yield cached
        return
    for attempt in (0, 1):
        got, parts = False, []
        for b in voice.eleven_stream(text, cfg, fast=fast, lang=lang):
            if stopped():
                return
            got = True
            a = np.frombuffer(b, dtype=np.int16).astype(np.float32) / 32768
            parts.append(a)
            yield a
        if got:
            if len(text) <= voice_cache.MAX_CHARS and fast:
                voice_cache.put(text, cfg, np.concatenate(parts))
            return
        if stopped() or voice.offline():
            break
        time.sleep(0.3)                          # сбой потока — тот же голос ещё раз
    if stopped():
        return
    tmp = Path(voice.ROOT) / "cache" / "audio" / f"say-{time.time_ns()}.wav"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    try:
        if not voice.to_wav(text, tmp, cfg):      # строгий to_wav: ElevenLabs целиком → Silero, без чужих голосов
            return
        with wave.open(str(tmp)) as w:
            sr, n = w.getframerate(), w.getnframes()
            a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
        if sr != SR:
            from math import gcd

            from scipy.signal import resample_poly
            g = gcd(sr, SR)
            a = resample_poly(a, SR // g, sr // g).astype(np.float32)
        yield a
    finally:
        tmp.unlink(missing_ok=True)


# ---------- воспроизведение ----------
class Session:
    """Один ответ: фразы → синтез (поток) → динамики. Синтез следующей фразы идёт, пока звучит текущая."""

    def __init__(self, cfg: dict, stopped, lang: str | None = None, on_sound=None) -> None:
        self.cfg, self.stopped, self.lang, self.on_sound = cfg, stopped, lang, on_sound
        self.texts: queue.Queue = queue.Queue()
        self.plays: queue.Queue = queue.Queue()
        self.n = 0
        self.spoken: list[str] = []      # фразы, которые реально начали звучать (в историю — только они)
        self.outcome = ""                # единственный исход реплики: done | stopped | failed
        self.until = 0.0
        self.stream = None
        self.opener = threading.Thread(target=self._open, daemon=True)   # открыть карту, пока думает мозг
        self.opener.start()
        self.fetcher = threading.Thread(target=self._fetch, daemon=True)
        self.player = threading.Thread(target=self._play, daemon=True)
        self.fetcher.start()
        self.player.start()

    def _open(self) -> None:
        if AEC.alive:
            return
        try:
            dev = self.cfg.get("voice_output_device") or None   # колонка/AirPlay по имени (без AEC)
            self.stream = sd.OutputStream(samplerate=SR, channels=1, dtype="float32", latency="low",
                                          blocksize=0, device=dev)
            self.stream.start()
        except Exception:  # noqa: BLE001
            self.stream = None

    def say(self, text: str) -> None:
        self.texts.put(text)

    def close(self) -> None:
        self.texts.put(None)

    def _fetch(self) -> None:
        while (t := self.texts.get()) is not None:
            if self.stopped():
                continue
            q: queue.Queue = queue.Queue()
            q.text = t                   # type: ignore[attr-defined]
            self.plays.put(q)
            ECHO.said(t)
            try:
                pos = 0.0
                for a in synth_chunks(t, self.cfg, fast=self.n < self.cfg.get("voice_fast_sentences", 1),
                                      lang=self.lang, stopped=self.stopped):
                    if self.cfg.get("voice_fx"):
                        a = fx(a, self.cfg["voice_fx"], pos)
                        pos += len(a) / SR
                    q.put(a)
            finally:
                q.put(None)
                self.n += 1
        self.plays.put(None)

    def _lead(self) -> float:
        """Сколько секунд звука уже отдано в динамики и ещё не прозвучало."""
        return (AEC.until if AEC.alive else self.until) - time.time()

    def _play(self) -> None:
        """Фразы по очереди в ОДИН открытый поток. Против щелчков и «рывков»:
        - перед фразой копим ~0,35 с звука (сеть отдаёт неровно), после недогруза — больше;
        - края каждой фразы и каждого разрыва — плавные 8 мс (никаких скачков от/к тишине);
        - если звук вот-вот кончится, а сеть ещё не прислала продолжение — мягко гасим, потом мягко входим;
        - «стоп» — затухание ~25 мс, а не обрыв посреди волны."""
        self.opener.join()
        first, preroll = True, int(SR * self.cfg.get("voice_preroll", 0.35))
        try:
            while (q := self.plays.get()) is not None:
                if first:                          # первая фраза — меньше ждём: важна скорость первого звука
                    preroll = min(preroll, int(SR * self.cfg.get("voice_preroll_first", 0.2)))
                elif preroll < int(SR * 0.35):
                    preroll = int(SR * self.cfg.get("voice_preroll", 0.35))
                buf, ended, started, fade_in = np.zeros(0, np.float32), False, False, True
                got = time.time()
                while not self.stopped():
                    try:
                        a = q.get(timeout=0.01)
                        got = time.time()
                        if a is None:
                            ended = True
                        else:
                            buf = np.concatenate([buf, a])
                    except queue.Empty:
                        pass
                    if not started and not ended and len(buf) < preroll:
                        continue                                    # предзагрузка фразы
                    started = True
                    if not getattr(q, "said", False):
                        q.said = True            # type: ignore[attr-defined]
                        self.spoken.append(getattr(q, "text", ""))
                    while PAUSE.is_set() and not self.stopped() and \
                            time.time() - PAUSE_T[0] < self.cfg.get("pause_max", 1.5):
                        time.sleep(0.02)
                    keep = 0 if ended else SLICE                   # один кусок в запасе — для плавного конца
                    while len(buf) - keep >= SLICE and not self.stopped():
                        sl, buf = buf[:SLICE], buf[SLICE:]
                        if fade_in:
                            sl, fade_in = _fade(sl, True, False), False
                        if ended and not len(buf):
                            sl = _fade(sl, False, True)
                        self._write(sl, first)
                        first = False
                    if ended:
                        if len(buf) and not self.stopped():
                            self._write(_fade(np.pad(buf, (0, SLICE - len(buf))) if len(buf) < SLICE else buf,
                                              fade_in, True), first)
                            first = False
                        break
                    # сеть не успевает — мягко замолчать (без AEC поток пишет «впритык», ждём 40 мс тишины от сети)
                    if len(buf) and self._lead() < 0.05 and (AEC.alive or time.time() - got > 0.04):
                        self._write(_fade(buf, fade_in, True), first)
                        first, buf, fade_in, started = False, np.zeros(0, np.float32), True, False
                        preroll = int(SR * 0.8)                     # дальше копить больше: без «рывков»
                if self.stopped():
                    if not AEC.alive and self.stream is not None and len(buf):   # мягкий стоп без AEC
                        try:
                            self.stream.write(_fade(buf[: int(SR * 0.025)], False, True).reshape(-1, 1))
                        except Exception:  # noqa: BLE001
                            pass
                    while q.get() is not None:   # дочитать очередь, чтобы синтез не завис
                        pass
            if self.stream is not None and not self.stopped():
                time.sleep(max(0.0, float(self.stream.latency)) + 0.05)   # дозвучать буфер
            while AEC.alive and not self.stopped() and AEC.until > time.time():
                time.sleep(0.03)
        finally:
            if AEC.alive and self.stopped():
                AEC.flush()                      # помощник сам гасит звук за ~25 мс
            LIGHTS.stop()
            if self.stream is not None:
                try:
                    self.stream.stop()           # stop, не abort: доиграть уже затухший хвост
                    self.stream.close()
                except Exception:  # noqa: BLE001
                    pass

    def _write(self, s: np.ndarray, first: bool) -> None:
        rms = float(np.sqrt(np.mean(s ** 2)))
        if first and not AEC.alive:          # мгновенный отклик ещё звучит — дождаться (через AEC очередь общая)
            while ACK_UNTIL["t"] > time.time() and not self.stopped():
                time.sleep(0.02)
        if first:
            LIGHTS.start()
            if self.on_sound:
                self.on_sound()
        LIGHTS.level = rms
        if time.time() - _vox_t[0] > 0.06:          # окно чата: «красное свечение» в такт голосу
            _vox_t[0] = time.time()
            try:
                VOX.write_text(f"{time.time():.3f} {min(1.0, rms * 6) ** 0.7:.3f}")
            except OSError:
                pass
        if AEC.alive:
            ECHO.played(AEC.play(s), rms)
            while AEC.until - time.time() > 0.25 and not self.stopped():   # не забегать вперёд: стоп мгновенный
                time.sleep(0.01)
            return
        lat = float(self.stream.latency) if self.stream is not None else 0.0
        ECHO.played(time.time() + lat, rms)
        self.until = max(self.until, time.time()) + len(s) / SR
        if self.stream is None:
            time.sleep(len(s) / SR)
            return
        try:
            self.stream.write(s.reshape(-1, 1))
        except Exception:  # noqa: BLE001 — сменилось устройство вывода: открыть заново
            self._open()

    def wait(self) -> str:
        while self.player.is_alive() and not self.stopped():
            self.player.join(0.1)
        self.player.join(1.0)
        self.outcome = "stopped" if self.stopped() else ("done" if self.spoken else "failed")
        return self.outcome

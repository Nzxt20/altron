"""Голосовые возможности второго круга (02.12, перенос из Jarvis-проектов). Всё вызывается из listen.py.

Команды (после «Альтрон, …» или в разговоре) ловит handle(cmd, ctx) — до общего мозга:
- «запиши встречу» / «конец встречи»        — запись микрофона, расшифровка (Whisper на Mac), резюме → memory/meetings;
- «расшифруй последний файл [в загрузках]»   — аудио/видео → текст рядом с файлом;
- «режим переводчика на английский» / «хватит переводить» — каждая фраза переводится и озвучивается;
- «говори быстрее/медленнее/обычно», «смени голос на …», «какие есть голоса» — ElevenLabs (скорость, голос);
- «живой режим» — Gemini Live (voice_live.py); «локальный режим» / «облачный режим» — всё на Маке без сети;
- «включи/выключи хлопки» — пробуждение двойным хлопком; «называй себя/откликайся на Джарвис» — своё слово;
- «выучи слово активации» — 5 образцов имени → шаблоны (DTW) для второй проверки wake;
- «статистика слуха» — метрики wake за день (камера — mac_extra.camera_look, звонки — connectors с «да»);
- «дом, …» / «умный дом …» — Home Assistant (нужны ha_url и config/ha.token);
- «давай практиковать английский» / «обычный режим» — персонаж/практика языка.
Плюс сервисы без команд: настроение по голосу (mood), АРУ громкости (agc), детектор хлопков (Clap),
приветствие по времени суток (greeting), метки эмоций для ElevenLabs v3 (emotion_tags).
Ничего не делает с Маком при ALTRON_SELFTEST=1.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import threading
import time
import wave
from pathlib import Path

import numpy as np
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
PREFS = ROOT / "cache" / "voice_prefs.json"
LOCAL_FLAG = ROOT / "cache" / "local_only.flag"
SELFTEST = bool(os.environ.get("ALTRON_SELFTEST"))
SR = 16000


# ---------- настройки голосом (поверх config.yaml, файл cache/voice_prefs.json) ----------
def prefs() -> dict:
    try:
        return json.loads(PREFS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def set_pref(cfg: dict, **kv) -> None:
    p = prefs()
    p.update(kv)
    PREFS.parent.mkdir(parents=True, exist_ok=True)
    PREFS.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    cfg.update(kv)


def apply_prefs(cfg: dict) -> None:
    cfg.update(prefs())


# ---------- АРУ: тихую речь подтянуть перед Whisper ----------
def agc(audio: np.ndarray, target: float = 0.08, max_gain: float = 8.0) -> np.ndarray:
    """Автоусиление: RMS речи → target (без клиппинга). Громкую не трогаем."""
    if not len(audio):
        return audio
    frames = audio[: len(audio) // 480 * 480].reshape(-1, 480) if len(audio) >= 480 else audio.reshape(1, -1)
    rms = np.sqrt((frames ** 2).mean(axis=1))
    loud = rms[rms >= np.percentile(rms, 70)]
    level = float(loud.mean()) if len(loud) else 0.0
    if level <= 1e-5 or level >= target:
        return audio
    g = min(max_gain, target / level, 0.95 / (float(np.abs(audio).max()) + 1e-6))
    return (audio * g).astype(np.float32)


# ---------- двойной хлопок ----------
class Clap:
    """Двойной хлопок: два резких коротких удара 0,15–0,8 с друг от друга → on_clap()."""

    def __init__(self, on_clap) -> None:
        self.on_clap = on_clap
        self.noise = 0.005
        self.hits: list[float] = []
        self.hot = 0           # кадров подряд громко (хлопок — 1–2 кадра, речь — дольше)
        self.peak_t = 0.0
        self.prev = 0.0

    def feed(self, t: float, f: np.ndarray) -> None:
        peak = float(np.abs(f).max())
        rms = float(np.sqrt(np.mean(f ** 2)))
        if peak > max(0.25, 12 * self.noise) and peak / (rms + 1e-6) > 3.0 and \
                (self.hot or self.prev < 4 * self.noise + 0.005):    # удар из тишины, а не посреди речи
            self.hot += 1
            if self.hot == 1:
                self.peak_t = t
            self.prev = rms
            return
        if self.hot:
            if self.hot <= 3 and rms < 4 * self.noise + 0.01:      # короткий удар и сразу тишина
                self.hits = [h for h in self.hits if self.peak_t - h < 0.8] + [self.peak_t]
                if len(self.hits) >= 2 and 0.15 <= self.hits[-1] - self.hits[-2] <= 0.8:
                    self.hits = []
                    self.on_clap()
            self.hot = 0
        self.prev = rms
        self.noise = 0.995 * self.noise + 0.005 * rms


# ---------- настроение по голосу (эвристика: темп, громкость, высота) ----------
def _pitch(f: np.ndarray, sr: int = SR) -> float:
    f = f - f.mean()
    if np.abs(f).max() < 0.01:
        return 0.0
    ac = np.correlate(f, f, "full")[len(f) - 1:]
    lo, hi = sr // 400, sr // 70
    if hi >= len(ac):
        return 0.0
    k = lo + int(np.argmax(ac[lo:hi]))
    return sr / k if ac[k] > 0.3 * ac[0] else 0.0


def mood(audio: np.ndarray, text: str) -> dict:
    """{"label": спокоен|взволнован|устал|раздражён, "rate": слов/с, "pitch_var"}. Грубо, но без сети."""
    secs = max(0.5, len(audio) / SR)
    words = len(re.findall(r"\w+", text or ""))
    rate = words / secs
    fr = [audio[i:i + 1024] for i in range(0, len(audio) - 1024, 1024)]
    pitches = [p for p in (_pitch(x) for x in fr) if p]
    pv = float(np.std(pitches) / (np.mean(pitches) + 1e-6)) if len(pitches) >= 4 else 0.0
    loud = float(np.sqrt(np.mean(audio ** 2))) if len(audio) else 0.0
    label = "спокоен"
    if rate > 3.6 and (pv > 0.22 or loud > 0.12):
        label = "взволнован"
    elif re.search(r"\b(блин|чёрт|черт|опять|сколько можно|достал\w*|бесит)\b", (text or "").lower()) or \
            (loud > 0.15 and rate > 3.0):
        label = "раздражён"
    elif rate and rate < 1.6 and pv < 0.12 and loud < 0.05:
        label = "устал"
    return {"label": label, "rate": round(rate, 2), "pitch_var": round(pv, 3), "loud": round(loud, 3)}


def mood_hint(m: dict | None) -> str:
    if not m or m.get("label") in (None, "спокоен"):
        return ""
    return {"взволнован": f"{OWN.name()} говорит быстро и взволнованно — отвечай чётко и по делу, без воды.",
            "раздражён": f"{OWN.name()}, похоже, раздражён — коротко, спокойно, сразу к решению, без шуток.",
            "устал": f"{OWN.name()} говорит устало и медленно — отвечай мягко и совсем коротко."}.get(m["label"], "")


# ---------- приветствие по времени ----------
def greeting(now: dt.datetime | None = None) -> str:
    h = (now or dt.datetime.now()).hour
    if 5 <= h < 12:
        return "Доброе утро, сэр. Слушаю."
    if 12 <= h < 18:
        return "Добрый день, сэр. Слушаю."
    if 18 <= h < 23:
        return "Добрый вечер, сэр. Слушаю."
    return "Не спится, сэр? Слушаю."


def first_today(cfg: dict) -> bool:
    """Первое обращение за день (после 5 утра) — для приветствия."""
    day = (dt.datetime.now() - dt.timedelta(hours=5)).date().isoformat()
    if prefs().get("greeted") == day:
        return False
    set_pref(cfg, greeted=day)
    return True


# ---------- эмоции в озвучке (ElevenLabs v3 понимает [laughs], [whispers] …) ----------
EMO_TAGS = {"смеётся": "laughs", "смеется": "laughs", "смех": "laughs", "шёпотом": "whispers",
            "шепотом": "whispers", "вздыхает": "sighs", "вздох": "sighs", "радостно": "excited",
            "с улыбкой": "happy", "грустно": "sad", "саркастично": "sarcastic", "серьёзно": "serious"}
TAG_RE = re.compile(r"\[(\w[\w\s]{0,20})\](?!\()")


def tags_ok(cfg: dict) -> bool:
    """audit2112 #190: метки эмоций уходят в синтез, только если поддержка подтверждена хозяином:
    config tts_emotion_tags: true (по умолчанию выкл — eleven_v4/turbo их не обещает, вслух прочёл бы «laughs»)."""
    return bool(cfg.get("tts_emotion", True)) and cfg.get("tts_emotion_tags", False) is True


def emotion_tags(text: str, cfg: dict) -> str:
    """[смеётся] → [laughs], если метки включены (tags_ok), иначе метки убрать."""
    keep = tags_ok(cfg)

    def rep(m: re.Match) -> str:
        w = m.group(1).strip().lower()
        en = EMO_TAGS.get(w) or (w if w in EMO_TAGS.values() else "")
        if not en:
            return m.group(0)                      # не метка эмоции — не трогаем
        return f"[{en}]" if keep else ""
    return re.sub(r"\s{2,}", " ", TAG_RE.sub(rep, text)).strip()


# ---------- ElevenLabs: голоса, скорость, клон, дубляж ----------
def _eleven_key() -> str:
    k = ROOT / "config" / "elevenlabs.key"
    return k.read_text().strip() if k.exists() else ""


def eleven_voices() -> list[dict]:
    """Голоса аккаунта ElevenLabs: [{"name","voice_id"}]."""
    key = _eleven_key()
    if not key:
        return []
    import httpx
    r = httpx.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key}, timeout=10)
    if r.status_code != 200:
        return []
    return [{"name": v.get("name", ""), "voice_id": v.get("voice_id", "")} for v in r.json().get("voices", [])]


def clone_voice(name: str, files: list[Path]) -> str:
    """Мгновенный клон голоса (ElevenLabs IVC). Нужен ключ и платный тариф Starter+. Вернёт voice_id или ''."""
    key = _eleven_key()
    if not key or not files:
        return ""
    import httpx
    fs = [("files", (p.name, p.read_bytes(), "audio/wav")) for p in files[:10]]
    r = httpx.post("https://api.elevenlabs.io/v1/voices/add", headers={"xi-api-key": key},
                   data={"name": name}, files=fs, timeout=120)
    return r.json().get("voice_id", "") if r.status_code == 200 else ""


def dub_file(path: Path, target: str = "en") -> str:
    """Дубляж видео/аудио на другой язык (ElevenLabs Dubbing). Вернёт путь к готовому файлу или ''."""
    key = _eleven_key()
    if not key or not path.exists():
        return ""
    import httpx
    with path.open("rb") as fh:
        r = httpx.post("https://api.elevenlabs.io/v1/dubbing", headers={"xi-api-key": key},
                       data={"target_lang": target, "source_lang": "auto"},
                       files={"file": (path.name, fh)}, timeout=300)
    if r.status_code != 200:
        return ""
    did = r.json().get("dubbing_id", "")
    for _ in range(120):                                       # до 20 минут
        time.sleep(10)
        s = httpx.get(f"https://api.elevenlabs.io/v1/dubbing/{did}", headers={"xi-api-key": key}, timeout=20)
        st = s.json().get("status") if s.status_code == 200 else ""
        if st == "dubbed":
            a = httpx.get(f"https://api.elevenlabs.io/v1/dubbing/{did}/audio/{target}",
                          headers={"xi-api-key": key}, timeout=300)
            out = path.with_name(f"{path.stem}.{target}{path.suffix}")
            out.write_bytes(a.content)
            return str(out)
        if st in ("failed", ""):
            return ""
    return ""


def tts_ogg(text: str, cfg: dict, out: Path) -> bool:
    """Голосовое для Telegram (OGG/Opus) тем же голосом Альтрона."""
    import voice
    pcm = b"".join(voice.eleven_stream(text, cfg))
    if len(pcm) < 2000:
        wav = out.with_suffix(".wav")
        if not voice.to_wav(text, wav, cfg):
            return False
        src = ["-i", str(wav)]
    else:
        src = ["-f", "s16le", "-ar", "22050", "-ac", "1", "-i", "pipe:0"]
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *src, "-c:a", "libopus", "-b:a", "32k", str(out)],
                       input=pcm if len(pcm) >= 2000 else None, capture_output=True, timeout=60)
    return r.returncode == 0 and out.exists()


# ---------- расшифровка файлов ----------
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".ogg", ".oga", ".opus", ".flac", ".aac", ".mp4", ".mov", ".mkv", ".webm"}


def load_audio(path: Path) -> np.ndarray:
    """Любой аудио/видеофайл → float32 16 кГц моно (ffmpeg)."""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "16000",
                        "pipe:1"], capture_output=True, timeout=1800)
    return np.frombuffer(r.stdout, np.float32).copy()


def transcribe(audio: np.ndarray, cfg: dict, lang: str | None = None, model: str | None = None,
               progress=None) -> str:
    """Длинная запись → текст кусками по ~25 с (режем по тишине), Whisper на Маке (без облака)."""
    import voice_asr as ASR
    repo = model or cfg.get("asr_big", ASR.BIG) or ASR.FAST
    out, i, n = [], 0, len(audio)
    while i < n:
        j = min(n, i + 25 * SR)
        if j < n:                                              # конец куска — в самую тихую точку последних 3 с
            w = audio[j - 3 * SR:j]
            fr = np.sqrt((w[: len(w) // 480 * 480].reshape(-1, 480) ** 2).mean(axis=1))
            j = j - 3 * SR + int(np.argmin(fr)) * 480 + 240
        chunk = audio[i:j]
        if np.sqrt(np.mean(chunk ** 2)) > 0.003:
            r = ASR.decode(agc(chunk), repo, lang, prompt="")
            if r["text"]:
                out.append(r["text"])
        i = j
        if progress:
            progress(i / n)
    return " ".join(out).strip()


def newest_media(folder: Path | None = None) -> Path | None:
    folders = [folder] if folder else [Path.home() / "Downloads", Path.home() / "Desktop", Path.home() / "Movies"]
    files = [p for f in folders if f and f.exists() for p in f.iterdir() if p.suffix.lower() in AUDIO_EXT]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def transcribe_file(path: Path, cfg: dict) -> Path:
    text = transcribe(load_audio(path), cfg)
    out = path.with_suffix(path.suffix + ".txt")
    out.write_text(text + "\n", encoding="utf-8")
    return out


# ---------- запись встреч ----------
class Meeting:
    """Пишет кадры микрофона в WAV, пока не скажут «конец встречи». Потом — текст и резюме."""

    def __init__(self) -> None:
        self.w: wave.Wave_write | None = None
        self.path: Path | None = None
        self.t0 = 0.0
        self.lock = threading.Lock()

    @property
    def on(self) -> bool:
        return self.w is not None

    def start(self) -> Path:
        d = ROOT / "cache" / "meetings"
        d.mkdir(parents=True, exist_ok=True)
        self.path = d / f"{dt.datetime.now():%Y-%m-%d_%H%M}.wav"
        w = wave.open(str(self.path), "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        with self.lock:
            self.w, self.t0 = w, time.time()
        self.sys_buf: list[np.ndarray] = []
        self.sys = self._system_audio()
        return self.path

    def _system_audio(self):
        """Звук собеседников из Zoom/Meet без бота: петлевое устройство BlackHole (если установлено)."""
        if SELFTEST:
            return None
        try:
            import sounddevice as sd
            dev = next((i for i, d in enumerate(sd.query_devices())
                        if "blackhole" in d["name"].lower() and d["max_input_channels"] > 0), None)
            if dev is None:
                return None
            st = sd.InputStream(device=dev, samplerate=SR, channels=1, dtype="float32", blocksize=480,
                                callback=lambda d, n, t, s: self.sys_buf.append(d[:, 0].copy()))  # noqa: ARG005
            st.start()
            return st
        except Exception:  # noqa: BLE001
            return None

    def feed(self, t: float, f: np.ndarray) -> None:  # noqa: ARG002
        if self.w is None:
            return
        if self.sys is not None and self.sys_buf:      # микрофон + системный звук
            s2 = self.sys_buf.pop(0)
            if len(s2) == len(f):
                f = np.clip(f + s2, -1, 1)
        with self.lock:
            if self.w is not None:
                self.w.writeframes((np.clip(f, -1, 1) * 32767).astype("<i2").tobytes())

    def stop(self) -> Path | None:
        if getattr(self, "sys", None) is not None:
            try:
                self.sys.stop()
                self.sys.close()
            except Exception:  # noqa: BLE001
                pass
            self.sys = None
        with self.lock:
            w, self.w = self.w, None
        if w is None:
            return None
        w.close()
        return self.path


MEETING = Meeting()


def summarize_meeting(wav: Path, cfg: dict, ask=None) -> tuple[Path, str]:
    """Расшифровать запись, сделать резюме (решения, задачи, сроки) → memory/meetings/<дата>.md."""
    with wave.open(str(wav)) as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    text = transcribe(audio, cfg)
    summary = ""
    if text and ask:
        summary = ask([{"role": "system", "content": "Сделай резюме встречи по-русски: 3–6 пунктов — о чём говорили, "
                                                    "решения, задачи (кто, что, срок). Без воды."},
                       {"role": "user", "content": text[:24000]}])
    mem = ROOT / "memory" / "meetings"
    mem.mkdir(parents=True, exist_ok=True)
    out = mem / (wav.stem + ".md")
    mins = round(len(audio) / SR / 60, 1)
    out.write_text(f"# Встреча {wav.stem} ({mins} мин)\n\n## Резюме\n{summary or '—'}\n\n## Расшифровка\n{text}\n",
                   encoding="utf-8")
    return out, summary


# ---------- своё слово активации: шаблоны имени (MFCC + DTW) ----------
WAKE_DIR = ROOT / "voice" / "wake_templates"


def _mfcc(a: np.ndarray) -> np.ndarray:
    """Простые MFCC (13) по 25 мс / шаг 10 мс, без внешних библиотек."""
    a = a.astype(np.float32)
    if len(a) < 800:
        a = np.pad(a, (0, 800 - len(a)))
    n, hop, nfft = 400, 160, 512
    frames = np.lib.stride_tricks.sliding_window_view(a, n)[::hop] * np.hamming(n)
    spec = np.abs(np.fft.rfft(frames, nfft)) ** 2
    mel = lambda f: 2595 * np.log10(1 + f / 700)            # noqa: E731
    imel = lambda m: 700 * (10 ** (m / 2595) - 1)           # noqa: E731
    pts = imel(np.linspace(mel(60), mel(7600), 28))
    bins = np.floor((nfft + 1) * pts / SR).astype(int)
    fb = np.zeros((26, nfft // 2 + 1))
    for i in range(26):
        lo, c, hi = bins[i], bins[i + 1], bins[i + 2]
        fb[i, lo:c] = (np.arange(lo, c) - lo) / max(1, c - lo)
        fb[i, c:hi] = (hi - np.arange(c, hi)) / max(1, hi - c)
    e = np.log(spec @ fb.T + 1e-8)
    k = np.arange(26)
    dct = np.cos(np.pi / 26 * (k[None, :] + 0.5) * np.arange(13)[:, None])
    m = e @ dct.T
    return (m - m.mean(0)) / (m.std(0) + 1e-6)


def _dtw(x: np.ndarray, y: np.ndarray) -> float:
    d = np.sqrt(((x[:, None, :] - y[None, :, :]) ** 2).sum(-1))
    acc = np.full((len(x) + 1, len(y) + 1), np.inf)
    acc[0, 0] = 0
    for i in range(1, len(x) + 1):
        for j in range(max(1, i - len(y)), len(y) + 1):
            acc[i, j] = d[i - 1, j - 1] + min(acc[i - 1, j], acc[i, j - 1], acc[i - 1, j - 1])
    return float(acc[-1, -1] / (len(x) + len(y)))


def wake_templates() -> list[np.ndarray]:
    if not WAKE_DIR.exists():
        return []
    out = []
    for p in sorted(WAKE_DIR.glob("*.wav"))[:10]:
        with wave.open(str(p)) as w:
            out.append(_mfcc(np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768))
    return out


_TPL: dict = {"t": None, "m": 0.0}


def wake_score(audio: np.ndarray) -> float | None:
    """Насколько начало фразы похоже на записанное имя (меньше — похожее). None — шаблонов нет."""
    if WAKE_DIR.exists() and WAKE_DIR.stat().st_mtime != _TPL["m"]:
        _TPL.update(t=wake_templates(), m=WAKE_DIR.stat().st_mtime)
    if not _TPL["t"]:
        return None
    head = _mfcc(audio[: int(1.2 * SR)])
    return min(_dtw(head, t) for t in _TPL["t"])


def save_template(audio: np.ndarray, i: int) -> None:
    WAKE_DIR.mkdir(parents=True, exist_ok=True)
    with wave.open(str(WAKE_DIR / f"wake_{i:02d}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())


# ---------- метрики слуха ----------
def wake_stats(day: str | None = None) -> dict:
    day = day or dt.date.today().isoformat()
    p = ROOT / "logs" / f"{day}.jsonl"
    c: dict = {"wake": 0, "ignored": 0, "rescued": 0, "junk": 0, "barge_in": 0, "backchannel": 0, "ptt": 0,
               "why": {}}
    if not p.exists():
        return c
    for line in p.open(encoding="utf-8", errors="ignore"):
        if '"kind"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        k = d.get("kind")
        if k == "wake":
            c["wake"] += 1
        elif k == "wake_ignored":
            c["ignored"] += 1
            w = d.get("why") or "далеко/низкая уверенность"
            c["why"][w] = c["why"].get(w, 0) + 1
        elif k == "wake_rescued":
            c["rescued"] += 1
        elif k in ("junk", "barge_in", "backchannel", "ptt"):
            c[k] += 1
    return c


def stats_text(c: dict) -> str:
    top = ", ".join(f"{k} {v}" for k, v in sorted(c["why"].items(), key=lambda x: -x[1])[:3])
    return (f"Сегодня позвали {__import__('ru_plural').pl(c['wake'], 'раз', 'раза', 'раз')}, спасено нечётких {c['rescued']}, отсеяно {c['ignored']}"
            f"{' (' + top + ')' if top else ''}. Перебиваний {c['barge_in']}, поддакиваний {c['backchannel']}, "
            f"не расслышал {c['junk']}, по кнопке {c['ptt']}.")


# ---------- камера ----------
def camera_frame(out: Path) -> bool:
    """Один кадр с камеры Мака (ffmpeg avfoundation). Первый раз macOS спросит разрешение на камеру."""
    if SELFTEST:
        return False
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "avfoundation", "-framerate", "30",
                        "-video_size", "1280x720", "-i", "0", "-frames:v", "1", str(out)],
                       capture_output=True, timeout=15)
    return r.returncode == 0 and out.exists()


def vision(image: Path, question: str) -> str:
    """Вопрос к картинке через Gemini (OpenAI-совместимый вход). Ответы Gemini не идут в обучение."""
    import base64

    import httpx
    k = ROOT / "config" / "gemini.key"
    if not k.exists():
        return ""
    b64 = base64.b64encode(image.read_bytes()).decode()
    r = httpx.post("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                   headers={"Authorization": f"Bearer {k.read_text().strip()}"}, timeout=40,
                   json={"model": "gemini-2.5-flash", "max_tokens": 300, "messages": [
                       {"role": "system", "content": "Отвечай по-русски, коротко, для голоса: 1–3 предложения."},
                       {"role": "user", "content": [{"type": "text", "text": question},
                                                    {"type": "image_url",
                                                     "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}]})
    if r.status_code != 200:
        return ""
    return r.json()["choices"][0]["message"]["content"].strip()


# ---------- Home Assistant ----------
def home_assistant(text: str, cfg: dict) -> str | None:
    """Фраза → HA Assist (/api/conversation/process). Нужны ha_url в config и config/ha.token. None — не настроено."""
    url = cfg.get("ha_url") or ""
    tok = ROOT / "config" / "ha.token"
    if not url or not tok.exists():
        return None
    import httpx
    try:
        r = httpx.post(url.rstrip("/") + "/api/conversation/process", timeout=10,
                       headers={"Authorization": f"Bearer {tok.read_text().strip()}"},
                       json={"text": text, "language": "ru"})
        sp = r.json().get("response", {}).get("speech", {}).get("plain", {}).get("speech", "")
        return sp or "Готово."
    except Exception as e:  # noqa: BLE001
        return f"Умный дом не ответил: {str(e)[:60]}"


# ---------- команды голосом ----------
R = {
    "meet_start": re.compile(r"\b(запиши|записывай|начни запись)\s+(встреч\w*|совещани\w*|разговор|созвон\w*|звонок)\b", re.I),
    "meet_stop": re.compile(r"\b(конец|закончи|останови|стоп)\s+(встреч\w*|записи|запись|совещани\w*)\b|\bвстреча окончена\b", re.I),
    "transcribe": re.compile(r"\b(расшифруй|транскрибируй|переведи в текст)\b", re.I),
    "interp_on": re.compile(r"\b(режим переводчика|переводи (всё|все|мои слова)|будь переводчиком)\b", re.I),
    "interp_off": re.compile(r"\b(хватит переводить|выключи переводчик|конец перевода)\b", re.I),
    "faster": re.compile(r"\bговори (побыстрее|быстрее)\b", re.I),
    "slower": re.compile(r"\bговори (помедленнее|медленнее)\b", re.I),
    "normal_speed": re.compile(r"\bговори (обычно|нормально)\b|\bобычная скорость\b", re.I),
    "voices": re.compile(r"\b(какие (есть|у тебя) голоса|список голосов)\b", re.I),
    "set_voice": re.compile(r"\b(смени|поменяй|поставь) голос( на)? (?P<name>[\w\s'-]{2,40})$", re.I),
    "live": re.compile(r"\b(живой режим|живой разговор|режим реального времени|realtime)\b", re.I),
    "local_on": re.compile(r"\b(локальный режим|работай без интернета|только на маке|офлайн режим)\b", re.I),
    "local_off": re.compile(r"\b(облачный режим|обычный режим работы|выключи локальный режим)\b", re.I),
    "clap_on": re.compile(r"\b(включи|разреши) (хлопки|хлопок|пробуждение хлопком)\b", re.I),
    "clap_off": re.compile(r"\b(выключи|отключи) (хлопки|хлопок|пробуждение хлопком)\b", re.I),
    "alias": re.compile(r"\b(откликайся|отзывайся|реагируй) (ещё |еще |также )?на (имя |слово )?(?P<name>[а-яёa-z-]{3,20})\b", re.I),
    "learn_wake": re.compile(r"\b(выучи|запомни|обучи) (слово активации|своё имя|свое имя|как я тебя зову)\b", re.I),
    "stats": re.compile(r"\b(статистик\w* слуха|как ты (меня )?слышишь сегодня|метрики слуха)\b", re.I),
    "home": re.compile(r"^(дом|умный дом|в доме)[,:\s]+(?P<rest>.+)$", re.I),
    "practice": re.compile(r"\b(давай (практиковать|потренируем|поговорим на)|практика) (?P<lang>английск\w*|узбекск\w*|немецк\w*|турецк\w*)", re.I),
    "persona_off": re.compile(r"\b(хватит практики|конец практики|обычный режим)\b", re.I),
    "clone": re.compile(r"\b(клонируй|скопируй|сделай клон\w*) (мой |моего )?голос\w*", re.I),
    "lang_set": re.compile(r"\b(говори|отвечай|давай|переключись|перейди|перейти|разговаривай|общайся)\s+(по-|на )(?P<lang>[а-яё-]{3,15})", re.I),
    "visual_on": re.compile(r"\b(отвечай текстом|пиши,? а не говори|текстовый режим|режим текстом|без озвучки)\b", re.I),
    "visual_off": re.compile(r"\b(отвечай голосом|говори вслух|голосовой режим)\b", re.I),
    "always_on": re.compile(r"\b(режим разговора|слушай всё|слушай все|без имени|можно без имени)\b", re.I),
    "ptt_only": re.compile(r"\b(слушай только по кнопке|только по кнопке|не слушай имя)\b", re.I),
    "wake_mode": re.compile(r"\b(обычный режим слуха|слушай по имени|откликайся по имени)\b", re.I),
    "patient": re.compile(r"\b(жди дольше|не перебивай меня|дай договорить|не торопись отвечать)\b", re.I),
    "fast_turn": re.compile(r"\b(отвечай быстрее|меньше жди|быстрее реагируй)\b", re.I),
    "normal_turn": re.compile(r"\b(обычная пауза|обычное ожидание)\b", re.I),
    "fx": re.compile(r"\b(голос|говори) (как )?(?P<fx>робот\w*|по радио|радио|глубже|ниже|обычн\w*|нормальн\w*)\b", re.I),
    "engine": re.compile(r"\b(?P<stage>голос|озвучк\w*|распознавани\w*|слух) через (?P<eng>openai|опен ?аи|elevenlabs|элевен\w*|google|гугл|groq|грок|мак\w*|локальн\w*)", re.I),
    "pipeline": re.compile(r"\b(какой у тебя конвейер|из чего ты состоишь|какие у тебя движки)\b", re.I),
    "duck_volume": re.compile(r"\b(приглушай музыку|делай музыку тише|не ставь музыку на паузу)\b", re.I),
    "duck_pause": re.compile(r"\b(ставь музыку на паузу|останавливай музыку)\b", re.I),
    "dj_on": re.compile(r"\b(будь диджеем|режим диджея|объявляй треки|веди радио)\b", re.I),
    "dj_off": re.compile(r"\b(хватит диджея|не объявляй треки|выключи диджея)\b", re.I),
    "profile_save": re.compile(r"\b(запомни|сохрани) (голосовой )?профиль (?P<name>[\w-]{2,20})", re.I),
    "profile_use": re.compile(r"\b(включи|поставь) (голосовой )?профиль (?P<name>[\w-]{2,20})", re.I),
    "overlay_on": re.compile(r"\b(покажи|включи) (субтитры|оверлей|расшифровку на экране)\b", re.I),
    "overlay_off": re.compile(r"\b(спрячь|убери|выключи) (субтитры|оверлей)\b", re.I),
    "hud_on": re.compile(r"\b(покажи|включи|верни) (индикатор|капсулу|полоску сверху)\b", re.I),
    "hud_off": re.compile(r"\b(спрячь|убери|выключи) (индикатор|капсулу|полоску сверху)\b", re.I),
    "morning": re.compile(r"^(доброе утро|good morning|xayrli tong|утро)( альтрон| altron)?[.!]*$", re.I),
    "dub": re.compile(r"\b(сделай дубляж|продублируй|озвучь (видео|файл)) (на )?(?P<lang>английск\w*|узбекск\w*|русск\w*)", re.I),
}
LANGS = {"англ": ("en", "английский"), "узбек": ("uz", "узбекский"), "немец": ("de", "немецкий"),
         "турец": ("tr", "турецкий"), "русск": ("ru", "русский")}


def _lang(word: str) -> tuple[str, str]:
    w = (word or "").lower()
    for k, v in LANGS.items():
        if w.startswith(k):
            return v
    return "en", "английский"


def handle(cmd: str, ctx: dict) -> str | None:
    """Голосовая команда второго круга → ответ для озвучки (None — не наша, пусть решает мозг).
    ctx: cfg, speak, log, ears, lang, ask(msgs)->str, listen(timeout)->audio|None."""
    cfg, c = ctx["cfg"], cmd.strip(" .!?")
    low = c.lower()
    m = None

    def bg(fn, *a) -> None:
        threading.Thread(target=fn, args=a, daemon=True).start()

    if R["meet_start"].search(low):
        if MEETING.on:
            return "Уже записываю встречу."
        MEETING.start()
        return "Записываю встречу. Скажите «Альтрон, конец встречи», когда закончите."
    if R["meet_stop"].search(low):
        wav = MEETING.stop()
        if not wav:
            return "Встречу я сейчас не записывал."

        def work() -> None:
            out, summary = summarize_meeting(wav, cfg, ctx.get("ask"))
            ctx["log"](f"встреча: {out}")
            ctx["speak_quiet"]("Встреча расшифрована. " + (summary[:400] if summary else f"Текст в файле {out.name}."))
        bg(work)
        mins = round((time.time() - MEETING.t0) / 60)
        return f"Запись остановлена, {__import__('ru_plural').pl(mins, 'минута', 'минуты', 'минут')}. Расшифровываю, скажу, когда готово."
    if R["transcribe"].search(low) and re.search(r"файл|запис|видео|аудио|голосов|загрузк", low):
        p = newest_media()
        if not p:
            return "Не нашёл аудио или видео в Загрузках, на Рабочем столе и в Фильмах."

        def work2() -> None:
            out = transcribe_file(p, cfg)
            ctx["speak_quiet"](f"Расшифровал {p.name}. Текст рядом, в файле {out.name}.")
        bg(work2)
        return f"Расшифровываю {p.name}. Это займёт немного времени."
    if R["interp_off"].search(low):
        ctx["state"].pop("interpreter", None)
        return "Перевод выключен."
    if (m := R["interp_on"].search(low)):
        mm = re.search(r"\bна (\w+)", low)
        code, name = _lang(mm.group(1) if mm else "англ")
        ctx["state"]["interpreter"] = code
        return f"Режим переводчика: говорите, перевожу на {name}. «Хватит переводить» — выход."
    if R["faster"].search(low) or R["slower"].search(low) or R["normal_speed"].search(low):
        sp = float(cfg.get("tts_speed", 1.0))
        sp = 1.0 if R["normal_speed"].search(low) else max(0.7, min(1.2, sp + (0.1 if R["faster"].search(low) else -0.1)))
        set_pref(cfg, tts_speed=round(sp, 2))
        return "Хорошо, так и буду говорить." if sp != 1.0 else "Обычная скорость."
    if R["voices"].search(low):
        vs = eleven_voices()
        return ("Голоса: " + ", ".join(v["name"].split(" - ")[0] for v in vs[:12]) + ".") if vs else \
            "Не получил список голосов ElevenLabs."
    if (m := R["set_voice"].search(c)):
        want = m.group("name").strip().lower()
        if want.startswith("клон") and prefs().get("clone_voice_id"):
            set_pref(cfg, elevenlabs_voice_id=prefs()["clone_voice_id"])
            return "Теперь говорю клоном голоса."
        for v in eleven_voices():
            if want in v["name"].lower():
                set_pref(cfg, elevenlabs_voice_id=v["voice_id"])
                return f"Теперь говорю голосом {v['name'].split(' - ')[0]}."
        return f"Голоса «{want}» в аккаунте нет. Скажите «какие есть голоса»."
    if R["live"].search(low):
        import voice_live
        return voice_live.run(ctx)
    if R["local_on"].search(low):
        LOCAL_FLAG.parent.mkdir(parents=True, exist_ok=True)
        LOCAL_FLAG.write_text(dt.datetime.now().isoformat())
        set_pref(cfg, asr_cloud="off")
        return "Локальный режим: слух, мозг и голос — только на Маке."
    if R["local_off"].search(low):
        LOCAL_FLAG.unlink(missing_ok=True)
        set_pref(cfg, asr_cloud="smart")
        return "Облачный режим включён."
    import gaze                          # 03.12: «включи/выключи камеру внимания»
    gz = gaze.voice(low, cfg, set_pref)
    if gz:
        return gz
    if R["clap_on"].search(low):
        set_pref(cfg, clap=True)
        return "Хлопни дважды — и я слушаю."
    if R["clap_off"].search(low):
        set_pref(cfg, clap=False)
        return "Хлопки выключены."
    if (m := R["alias"].search(low)):
        name = m.group("name").lower()
        bad = wake_word_ok(name)
        if bad:
            return bad
        al = sorted(set(prefs().get("wake_aliases", []) + [name]))
        set_pref(cfg, wake_aliases=al)
        if ctx.get("rewake"):
            ctx["rewake"]()
        return f"Хорошо, откликаюсь и на «{name}»."
    if R["learn_wake"].search(low):
        got = 0
        ctx["speak"]("Скажите моё имя пять раз, с паузой после каждого.")
        for i in range(5):
            a = ctx["listen"](6)
            if a is None or not len(a):
                break
            save_template(a, i)
            got += 1
        return f"Записал {got} образцов имени." if got else "Не услышал образцов."
    if R["stats"].search(low):
        return stats_text(wake_stats())
    if (m := R["home"].match(c)):
        return home_assistant(m.group("rest"), cfg) or \
            "Умный дом не подключён: нужен адрес Home Assistant (ha_url) и токен в config/ha.token."
    if (m := R["practice"].search(low)):
        code, name = _lang(m.group("lang"))
        ctx["state"]["voice_persona"] = (f"Режим практики языка: говори с хозяином на языке «{name}», простыми фразами, "
                                         f"мягко исправляй его ошибки одной строкой и задавай встречный вопрос.")
        return f"Давайте практиковать {name}. Начинайте."
    if R["persona_off"].search(low) and ctx["state"].get("voice_persona"):
        ctx["state"].pop("voice_persona", None)
        return "Обычный режим."
    if (m := R["dub"].search(low)):
        p = newest_media()
        if not p:
            return "Не нашёл видео для дубляжа."
        code, name = _lang(m.group("lang"))

        def work3() -> None:
            out = dub_file(p, code)
            ctx["speak_quiet"](f"Дубляж готов: {Path(out).name}." if out else
                               "Дубляж не вышел: нужен тариф ElevenLabs с дубляжом.")
        bg(work3)
        return f"Делаю дубляж {p.name} на {name}. Скажу, когда будет готово."
    return handle3(c, low, cfg, ctx)


# ---------- третий круг ----------
WORLD = {"англ": "en", "испан": "es", "хинди": "hi", "индийск": "hi", "немец": "de", "француз": "fr",
         "итальян": "it", "турец": "tr", "араб": "ar", "китай": "zh", "япон": "ja", "корей": "ko",
         "португаль": "pt", "казах": "kk", "таджик": "tg", "узбек": "uz", "русск": "ru", "украин": "uk",
         "польск": "pl", "персид": "fa", "фарси": "fa", "индонез": "id", "вьетнам": "vi"}
LANG_NAME = {"en": "английском", "es": "испанском", "hi": "хинди", "de": "немецком", "fr": "французском",
             "it": "итальянском", "tr": "турецком", "ar": "арабском", "zh": "китайском", "ja": "японском",
             "ko": "корейском", "pt": "португальском", "kk": "казахском", "tg": "таджикском", "uz": "узбекском",
             "ru": "русском", "uk": "украинском", "pl": "польском", "fa": "персидском", "id": "индонезийском",
             "vi": "вьетнамском"}
COMMON = {"да", "нет", "привет", "спасибо", "давай", "окей", "слушай", "вот", "это", "так", "ну", "как", "что",
          "где", "когда", "хорошо", "ладно", "мама", "папа", "ютуб", "телефон", "компьютер", "пока", "стоп",
          "алло", "друг", "брат", "сэр", "окно", "дом", "свет"}


def lang_code(word: str) -> str:
    w = word.lower().lstrip("-")
    if w.startswith(("узбет", "узбец", "узбек")):   # 07.12: Whisper слышит «узбетский»
        return "uz"
    for k, v in WORLD.items():
        if w.startswith(k):
            return v
    return ""


def wake_word_ok(name: str) -> str:
    """Проверка своего слова активации: частые слова и слишком короткие дают ложные срабатывания."""
    n = name.lower()
    if n in COMMON:
        return f"«{name}» — слишком частое слово, буду просыпаться от обычной речи."
    if len(re.sub(r"[^а-яёa-z]", "", n)) < 4:
        return f"«{name}» слишком короткое — нужно 2+ слога."
    return ""


def adversarial(name: str = "альтрон") -> list[str]:
    """«Враждебные» фразы для проверки wake: похожие слова и имя не в начале (стенд, без озвучки)."""
    near = ["патрон", "электрон", "альтернатива", "ультра", "алтарь", "атом", "андрон", "антон", "альбом",
            "альт", "трон", "нейтрон", "в альтроне", "альтроновский"]
    return [f"{w}, открой ютуб" for w in near] + [f"вчера {name} сломался", f"я сказал {name}у привет",
                                                   f"про {name}а видео смотрел"]


class DJ:
    """Режим диджея: на каждой смене трека в Music/Spotify — короткая подводка голосом."""

    def __init__(self) -> None:
        self.on = False
        self.last = ""

    def now(self) -> str:
        from voice_turn import _osa
        for app in ("Music", "Spotify"):
            r = _osa(f'if application "{app}" is running then tell application "{app}" to if player state is playing '
                     f'then return (name of current track) & " — " & (artist of current track)')
            if r:
                return r
        return ""

    def loop(self, say) -> None:
        self.on = True
        self.last = self.now()
        while self.on:
            time.sleep(3)
            cur = self.now()
            if cur and cur != self.last:
                self.last = cur
                say(f"Дальше: {cur}.")


DJ_ = DJ()


def handle3(c: str, low: str, cfg: dict, ctx: dict) -> str | None:
    st = ctx["state"]
    m = None
    if R["clone"].search(low):
        samples = []
        ctx["speak"]("Говорите обычным голосом секунд десять, три раза подряд. Начинайте после сигнала.")
        for i in range(3):
            a = ctx.get("record", ctx["listen"])(15)
            if a is None or not len(a) or len(a) < SR * 3:
                continue
            p = ROOT / "cache" / f"clone_{i}.wav"
            save_wav16(p, a)
            samples.append(p)
        if len(samples) < 2:
            return "Записал слишком мало, клон не сделать."
        vid = clone_voice(cfg.get("owner", OWN.name()) + " (клон)", samples)
        if not vid:
            return "Образцы записал, но ElevenLabs не сделал клон: нужен платный тариф Starter или выше."
        set_pref(cfg, clone_voice_id=vid)
        return "Клон голоса готов. Скажите «смени голос на клон», чтобы говорить им."
    if (m := R["lang_set"].search(low)):
        code = lang_code(m.group("lang"))
        if not code:
            return None
        if code == "ru":
            st.pop("voice_lang", None)
            return "Говорю по-русски."
        st["voice_lang"] = code
        return f"Хорошо, говорю на {LANG_NAME.get(code, code)}. «Говори по-русски» — вернуться."
    if R["visual_on"].search(low):
        st["visual_mode"] = True
        return "Отвечаю текстом в окне, вслух молчу. «Отвечай голосом» — вернуть голос."
    if R["visual_off"].search(low):
        st.pop("visual_mode", None)
        return "Снова говорю вслух."
    if R["always_on"].search(low):
        set_pref(cfg, listen_mode="always", listen_mode_until=time.time() + cfg.get("always_secs", 600))
        return "Десять минут слушаю без имени. Потом — снова по имени."
    if R["ptt_only"].search(low):
        set_pref(cfg, listen_mode="ptt")
        return "Слушаю только по кнопке: правый Option или кнопка в окне."
    if R["wake_mode"].search(low):
        set_pref(cfg, listen_mode="wake")
        return "Слушаю по имени."
    if R["patient"].search(low):
        set_pref(cfg, turn_sensitivity="patient")
        return "Буду ждать дольше, пока договорите."
    if R["fast_turn"].search(low):
        set_pref(cfg, turn_sensitivity="fast")
        return "Буду отвечать быстрее."
    if R["normal_turn"].search(low):
        set_pref(cfg, turn_sensitivity="normal")
        return "Обычная пауза."
    if re.search(r"\b(обычн\w*|нормальн\w*|свой) голос\b", low) and not R["set_voice"].search(c):
        set_pref(cfg, voice_fx="")
        return "Так звучит обычный голос."
    if (m := R["fx"].search(low)):
        f = m.group("fx")
        kind = "robot" if f.startswith("робот") else "radio" if "радио" in f else "deep" if f in ("глубже", "ниже") else ""
        set_pref(cfg, voice_fx=kind)
        return "Так звучит обычный голос." if not kind else "Готово, послушайте."
    if (m := R["engine"].search(low)):
        stage, eng = m.group("stage"), m.group("eng")
        if stage.startswith(("голос", "озвуч")):
            if eng.startswith(("openai", "опен")):
                if not (ROOT / "config" / "openai.key").exists():
                    return "Для голоса OpenAI нужен ключ config/openai.key."
                set_pref(cfg, voice_engine="openai")
                return "Голос теперь через OpenAI."
            if eng.startswith(("мак", "локальн")):      # audit #188: «голос через мак» — локальный Silero, без облака
                set_pref(cfg, voice_engine="silero", edge_tts=False)
                return "Голос теперь локальный, на Маке."
            if not eng.startswith(("eleven", "элевен")):   # audit #188: Гугл/Грок голоса нет — честно, ничего не меняем
                return "Такого голоса у меня нет: есть ElevenLabs, OpenAI и локальный на Маке."
            set_pref(cfg, voice_engine="elevenlabs", edge_tts=True)
            return "Голос снова ElevenLabs."
        if eng.startswith(("google", "гугл")):
            set_pref(cfg, asr_provider="gemini", asr_cloud="smart")
            return "Распознавание через Google Gemini."
        if eng.startswith(("мак", "локальн")):
            set_pref(cfg, asr_cloud="off")
            return "Распознавание только на Маке."
        set_pref(cfg, asr_provider="groq", asr_cloud="smart")
        return "Распознавание через Groq."
    if R["pipeline"].search(low):
        return pipeline_text(cfg)
    if R["duck_volume"].search(low):
        set_pref(cfg, duck_mode="volume")
        return "Буду приглушать музыку, а не ставить на паузу."
    if R["duck_pause"].search(low):
        set_pref(cfg, duck_mode="pause")
        return "Буду ставить музыку на паузу."
    if R["dj_on"].search(low):
        if not DJ_.on:
            threading.Thread(target=DJ_.loop, args=(ctx["speak_quiet"],), daemon=True).start()
        return "Режим диджея: объявляю каждый новый трек."
    if R["dj_off"].search(low):
        DJ_.on = False
        return "Треки больше не объявляю."
    if (m := R["profile_save"].search(low)):
        name = m.group("name").lower()
        prof = {k: cfg.get(k) for k in ("elevenlabs_voice_id", "tts_speed", "voice_fx", "voice_engine")}
        prof["instruction"] = st.get("voice_persona", "")
        ps = prefs().get("voice_profiles", {})
        ps[name] = prof
        set_pref(cfg, voice_profiles=ps)
        return f"Профиль «{name}» сохранён: голос, скорость, эффект и манера."
    if (m := R["profile_use"].search(low)):
        name = m.group("name").lower()
        prof = prefs().get("voice_profiles", {}).get(name)
        if not prof:
            return f"Профиля «{name}» нет."
        set_pref(cfg, **{k: v for k, v in prof.items() if k != "instruction" and v is not None})
        if prof.get("instruction"):
            st["voice_persona"] = prof["instruction"]
        return f"Профиль «{name}» включён."
    if R["hud_on"].search(low):          # 20.12: индикатор состояний у верхнего края (core/hud.py)
        import hud
        set_pref(cfg, hud=True)
        hud.start()
        return "Индикатор включён: сверху видно, слушаю я, думаю, говорю или делаю."
    if R["hud_off"].search(low):
        import hud
        set_pref(cfg, hud=False)
        hud.stop()
        return "Индикатор убрал."
    if R["overlay_on"].search(low):
        import voice_overlay
        set_pref(cfg, overlay=True)
        voice_overlay.start()
        return "Субтитры внизу экрана. Текст можно поправить и нажать Enter."
    if R["overlay_off"].search(low):
        import voice_overlay
        set_pref(cfg, overlay=False)
        voice_overlay.stop()
        return "Субтитры убрал."
    if R["morning"].match(c.strip()):
        try:
            import morning
            return morning.brief()
        except Exception as e:  # noqa: BLE001
            return f"Доброе утро, сэр. Сводку собрать не вышло: {str(e)[:60]}"
    return None


def pipeline_text(cfg: dict) -> str:
    asr = "только Мак" if cfg.get("asr_cloud") == "off" else (
        "Google Gemini" if cfg.get("asr_provider") == "gemini" else "Groq, запасной — Мак")
    tts = {"openai": "OpenAI", "elevenlabs": "ElevenLabs"}.get(cfg.get("voice_engine", "elevenlabs"), cfg.get("voice_engine"))
    local = (ROOT / "cache" / "local_only.flag").exists()
    return (f"Слух: детектор речи и Whisper, распознавание — {asr}. Мозг — {'на Маке' if local else 'Groq, запасные облака'}. "
            f"Голос — {'Silero на Маке' if local else tts}, скорость {cfg.get('tts_speed', 1.0)}"
            f"{', эффект ' + cfg['voice_fx'] if cfg.get('voice_fx') else ''}. Режим слуха — {cfg.get('listen_mode', 'wake')}.")


def save_wav16(p: Path, a: np.ndarray) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())


# ---------- диктовка: личный словарь, грамматика, история ----------
DICT_WORDS = ROOT / "memory" / "dictation_words.txt"
DICT_HIST = ROOT / "memory" / "dictations"


def personal_fix(text: str) -> str:
    """Личный словарь диктовки: строки «неправильно => правильно» в memory/dictation_words.txt."""
    try:
        for line in DICT_WORDS.read_text(encoding="utf-8").splitlines():
            if "=>" in line:
                a, b = (x.strip() for x in line.split("=>", 1))
                if a:
                    text = re.sub(rf"(?<!\w){re.escape(a)}(?!\w)", b, text, flags=re.I)
    except OSError:
        pass
    return text


def grammar(text: str, ask) -> str:
    """Грамматика и пунктуация (живой запрос хозяина), стиль и слова не менять."""
    if not ask or len(text.split()) < 4:
        return text
    out = ask([{"role": "system", "content": "Исправь только опечатки распознавания, грамматику и пунктуацию. "
                                             "Слова, стиль и порядок не меняй. Верни только исправленный текст."},
               {"role": "user", "content": text}]).strip()
    return out if out and 0.6 < len(out) / max(1, len(text)) < 1.5 else text


def save_dictation(text: str, audio: np.ndarray | None) -> None:
    if SELFTEST:
        return
    DICT_HIST.mkdir(parents=True, exist_ok=True)
    day = DICT_HIST / f"{dt.date.today()}.md"
    stamp = dt.datetime.now().strftime("%H%M%S")
    with day.open("a", encoding="utf-8") as f:
        f.write(f"- {stamp}: {text}\n")
    if audio is not None and len(audio):
        save_wav16(ROOT / "cache" / "dictations" / f"{dt.date.today()}_{stamp}.wav", audio)


def interpret(text: str, target: str, ask) -> str:
    """Перевод фразы для режима переводчика."""
    names = {"en": "английский", "uz": "узбекский (латиница)", "de": "немецкий", "tr": "турецкий", "ru": "русский"}
    return ask([{"role": "system", "content": f"Переведи на {names.get(target, target)}. Только перевод, без пояснений."},
                {"role": "user", "content": text}]).strip()

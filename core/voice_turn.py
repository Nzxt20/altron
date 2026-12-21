"""Ход разговора для слуха (02.12, перенос приёмов Jarvis: livekit, pipecat, HA, OpenClaw, ethanplusai).

- extra_wait(): гибкий конец фразы по тексту — «и…», «а потом,», одно слово → ждать дольше (до 2,5 с);
- backchannel(): «ага», «угу», «да-да» поверх ответа — не перебивание;
- Vad: детектор речи с гистерезисом (webrtcvad, а если есть voice/silero_vad.onnx — Silero):
  начало речи при сглаженной вероятности ≥ 0.5, речь держится, пока ≥ 0.2;
- default_input(): какой микрофон сейчас по умолчанию (CoreAudio) — для перезапуска при смене (AirPods);
- Music: на время слушания ставит Music/Spotify на паузу и потом продолжает;
- Hotkey: push-to-talk — зажать правый Option ~0,4 с (только клавиши-модификаторы, текст не читается)
  или тронуть файл cache/ptt.flag (кнопка в окне).
Ничего не делает с Маком при ALTRON_SELFTEST=1.
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SELFTEST = bool(os.environ.get("ALTRON_SELFTEST"))

# ---------- гибкий конец фразы ----------
CONJ = re.compile(r"(?:^|\s)(и|а|но|или|что|чтобы|потому|если|когда|который|которая|которое|которые|где|как|"
                  r"ну|вот|это|типа|то есть|например|then|and|or|but|va|yoki|lekin|"
                  r"в|во|на|с|со|к|ко|по|для|про|из|у|о|об|от|до|за|под|над|без|при|через|между|мой|моя|мои|"
                  r"твой|наш|этот|эта|эти|самый|очень|ещё|еще|потом|затем|также|тоже)$", re.I)
DONE_SHORT = re.compile(r"^(да|нет|ага|угу|давай|ещё|еще|подробнее|дальше|продолжай|понятно|спасибо|ладно|хорошо|"
                        r"ок|окей|стоп|хватит|тихо|всё|все|отмена|отмени|спи|ha|yo'q|xo'p|rahmat|"
                        r"привет\w*|здравствуй\w*|салом|salom|"
                        # 21.12 opt (hub, конец речи): законченные короткие команды — без лишних +0,7 с тишины
                        # «который час» не здесь: следом может идти город («который час в Лондоне») — аудит
                        r"потише|погромче|громче|тише|пауза|ovozni pasaytir|ovozni ko'tar)$", re.I)
# 21.12 nb4: «удали это», «что это», «я тоже», «ты где» — законченные фразы; ждём, только если перед словом союз («а потом»)
WEAK_END = {"это", "ещё", "еще", "тоже", "потом", "затем", "также", "где", "как"}
LEAD = re.compile(r"^(и|а|но|или|что|чтобы|потому|если|когда|ну|вот|типа|то|в|во|на|с|по|для|про|за|о|об)$")
WAKE_ONLY = re.compile(r"^(эй\s+)?(альтрон\w*|алтрон\w*|ультрон\w*|altron\w*)$", re.I)


SENS = {"fast": 0.6, "normal": 1.0, "patient": 1.6}   # «отвечай быстрее» / «жди дольше» (turn_sensitivity)


def hesitation(audio: np.ndarray | None, sr: int = 16000) -> bool:
    """Интонация конца: протяжный ровный звук в последние ~0,4 с речи («э-э-э», «ну-у») — мысль не закончена."""
    if audio is None or len(audio) < sr:
        return False
    fr = audio[: len(audio) // 480 * 480].reshape(-1, 480)
    rms = np.sqrt((fr ** 2).mean(axis=1))
    voiced = np.where(rms > max(0.01, float(np.percentile(rms, 60)) * 0.5))[0]
    if len(voiced) < 15:
        return False
    tail = fr[voiced[-14:]]                       # последние ~0,4 с речи
    zc = np.mean(np.abs(np.diff(np.sign(tail), axis=1)) > 0, axis=1)   # частота смены знака ≈ тембр
    flat = float(np.std(zc)) < 0.012 and float(np.std(np.sqrt((tail ** 2).mean(axis=1)))) < 0.25 * float(
        np.mean(np.sqrt((tail ** 2).mean(axis=1))))
    return flat and voiced[-1] - voiced[-14] <= 15


def has_pause(audio: np.ndarray | None, min_gap: float = 0.45, within: float = 1.8, sr: int = 16000) -> bool:
    """Есть ли после первого слова пауза ≥ min_gap (в первых within с): «Альтрон… открой» против «Альтрон сделал»."""
    if audio is None or len(audio) < sr // 2:
        return True
    a = audio[: int(within * sr) + int(min_gap * sr)]
    fr = a[: len(a) // 480 * 480].reshape(-1, 480)
    rms = np.sqrt((fr ** 2).mean(axis=1))
    thr = max(0.006, float(np.percentile(rms, 90)) * 0.12)
    speech = rms > thr
    first = int(np.argmax(speech)) if speech.any() else 0
    need, run = int(min_gap / 0.03), 0
    for i in range(first + 5, len(speech)):           # после первого слова (~0,15 с)
        run = run + 1 if not speech[i] else 0
        if run >= need:
            return True
    return False


def extra_wait(text: str, cfg: dict | None = None, audio: np.ndarray | None = None) -> float:
    """Сколько ещё секунд тишины ждать после обычных 0,5 с: 0 — фраза закончена."""
    cfg = cfg or {}
    k = SENS.get(cfg.get("turn_sensitivity", "normal"), 1.0)
    w = _extra_wait(text, cfg)
    if not w and cfg.get("turn_intonation", True) and hesitation(audio):
        w = float(cfg.get("turn_wait_hesitation", 0.8))
    return round(w * k, 2)


def _extra_wait(text: str, cfg: dict) -> float:
    t = (text or "").strip()
    if not t:
        return 0.0
    core = re.sub(r"[^\w\s'-]", " ", t).strip().lower()
    words = core.split()
    if WAKE_ONLY.match(core):                       # «Альтрон…» / «Альтрон,» — может, команда идёт следом
        return float(cfg.get("turn_wait_name", 0.6))   # 03.12 (critics #10): раньше запятая давала 1,5 с
    if t.endswith(("...", "…", ",", "—", "-", ":")):
        return float(cfg.get("turn_wait_comma", 1.5))
    if not words:
        return 0.0
    if t.endswith(("?", "!")) or DONE_SHORT.match(core):
        return 0.0
    last = words[-1]
    weak = len(words) >= 2 and last in WEAK_END and (not LEAD.match(words[-2]) or len(words) == 2 and words[0] in ("что", "кто")) \
        and not (last in ("где", "как") and (len(words) > 2 or words[0] not in ("ты", "вы", "он", "она", "они", "мы", "я")))
    # ↑ «ты где» — законченная; «скажи где», «я хочу узнать как» — ждём (nb4)
    if CONJ.search(core) and not weak:              # «открой мне …», «найди и» — мысль не закончена
        return float(cfg.get("turn_wait_conj", 1.6))
    if len(words) <= 2:
        return float(cfg.get("turn_wait_short", 0.7))
    return 0.0


# ---------- «ага» не перебивает ----------
BACKCHANNEL = re.compile(r"^((ага|угу|ммм*|мм|хм+|да|ну да|ясно|понятно|понял|окей|ок|так|ха+|хаха\w*|"
                         r"верно|точно|ага-ага|да-да|ну|ну-ну|uh-huh|ok|yeah|ha|xo'p)[\s,.!-]*){1,3}$", re.I)


def backchannel(text: str) -> bool:
    return bool(BACKCHANNEL.match((text or "").strip().lower()))


def new_words(text: str, echo: set[str]) -> int:
    """Сколько слов сказано не из своего эха (для перебивания словами, а не только «стоп»)."""
    return sum(w not in echo for w in re.findall(r"\w+", (text or "").lower()))


# ---------- VAD с гистерезисом ----------
def silero_path() -> Path | None:
    """voice/silero_vad.onnx (v5), иначе Silero v6, который уже лежит в faster_whisper (04.12 night: v5 не было —
    слух всегда шёл на webrtcvad, а он тихий шум 0,002 считает речью)."""
    own = ROOT / "voice" / "silero_vad.onnx"
    if own.exists():
        return own
    try:
        import importlib.util
        spec = importlib.util.find_spec("faster_whisper")
        if spec and spec.origin:
            p = Path(spec.origin).parent / "assets" / "silero_vad_v6.onnx"
            if p.exists():
                return p
    except Exception:  # noqa: BLE001
        pass
    return None


class Vad:
    """Сглаженная вероятность речи по кадрам 30 мс @16 кГц. start/keep — пороги гистерезиса."""

    def __init__(self, start: float = 0.5, keep: float = 0.2, mode: int = 2, silero: bool = True) -> None:
        self.start, self.keep, self.p, self.kind = start, keep, 0.0, ""
        self._wv = self._ort = None
        self._v6 = False
        self._buf = np.zeros(0, np.float32)
        onnx = silero_path() if silero else None
        if onnx:
            try:
                import onnxruntime as ort
                o = ort.SessionOptions()
                o.inter_op_num_threads = o.intra_op_num_threads = 1
                o.log_severity_level = 4
                self._ort = ort.InferenceSession(str(onnx), o, providers=["CPUExecutionProvider"])
                # 04.12 night: v6 из faster_whisper — входы input/h/c (v5 — input/state/sr)
                self._v6 = "h" in {i.name for i in self._ort.get_inputs()}
                self._reset_state()
                self.kind = "silero"
            except Exception:  # noqa: BLE001
                self._ort = None
        if self._ort is None:
            try:
                import webrtcvad
                self._wv = webrtcvad.Vad(mode)
                self.kind = "webrtc"
            except Exception:  # noqa: BLE001
                self.kind = ""

    @property
    def ok(self) -> bool:
        return bool(self.kind)

    def _raw(self, f: np.ndarray) -> float:
        if self._ort is not None:
            self._buf = np.concatenate([self._buf, f.astype(np.float32)])
            p = None
            while len(self._buf) >= 512:
                x, self._buf = self._buf[:512], self._buf[512:]
                inp = np.concatenate([self._ctx, x])[None, :]
                self._ctx = x[-64:]
                if self._v6:
                    out, self._h, self._c = self._ort.run(None, {"input": inp, "h": self._h, "c": self._c})
                    p = float(np.ravel(out)[0])
                else:
                    out, self._state = self._ort.run(None, {"input": inp, "state": self._state,
                                                            "sr": np.array(16000, np.int64)})
                    p = float(out[0][0])
            return self.p if p is None else p
        if self._wv is not None and len(f) in (160, 320, 480):
            pcm = (np.clip(f, -1, 1) * 32767).astype("<i2").tobytes()
            try:
                return 1.0 if self._wv.is_speech(pcm, 16000) else 0.0
            except Exception:  # noqa: BLE001
                return 1.0
        return 1.0

    def __call__(self, f: np.ndarray) -> float:
        raw = self._raw(f)
        a = 0.5 if self._ort is not None else 0.35       # webrtc даёт 0/1 — сглаживаем сильнее
        self.p = (1 - a) * self.p + a * raw
        return self.p

    def reset(self) -> None:
        """Новая фраза — сбросить сглаживание и внутреннее состояние Silero (иначе тянется хвост прошлой)."""
        self.p = 0.0
        if self._ort is not None:
            self._reset_state()
            self._buf = np.zeros(0, np.float32)

    def _reset_state(self) -> None:
        self._state = np.zeros((2, 1, 128), np.float32)
        self._h = np.zeros((1, 1, 128), np.float32)
        self._c = np.zeros((1, 1, 128), np.float32)
        self._ctx = np.zeros(64, np.float32)


class VadMachine:
    """Автомат QUIET → STARTING → SPEAKING → STOPPING с таймерами (как в HA/wyoming). События
    VoiceStarted / VoiceStopped — подписчикам (listeners) и в cache/voice_events.jsonl для окна."""
    EVENTS = ROOT / "cache" / "voice_events.jsonl"

    def __init__(self, start_secs: float = 0.09, stop_secs: float = 0.5) -> None:
        self.state, self.n = "QUIET", 0
        self.start_n, self.stop_n = max(1, round(start_secs / 0.03)), max(1, round(stop_secs / 0.03))
        self.listeners: list = []

    def step(self, speech: bool) -> str | None:
        ev = None
        if self.state in ("QUIET", "STARTING"):
            self.n = self.n + 1 if speech else 0
            self.state = "STARTING" if speech else "QUIET"
            if self.n >= self.start_n:
                self.state, self.n, ev = "SPEAKING", 0, "VoiceStarted"
        else:
            self.n = 0 if speech else self.n + 1
            self.state = "SPEAKING" if speech else "STOPPING"
            if self.n >= self.stop_n:
                self.state, self.n, ev = "QUIET", 0, "VoiceStopped"
        if ev:
            self.emit(ev)
        return ev

    def emit(self, ev: str, **data) -> None:
        for fn in list(self.listeners):
            try:
                fn(ev, data)
            except Exception:  # noqa: BLE001
                pass
        if SELFTEST:
            return
        try:
            import json
            if self.EVENTS.exists() and self.EVENTS.stat().st_size > 200_000:
                self.EVENTS.write_text("")
            with self.EVENTS.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"t": round(time.time(), 2), "event": ev, **data}, ensure_ascii=False) + "\n")
        except OSError:
            pass


class ExternalWake:
    """Внешний детектор wake-слова (stdin/stdout, как wyoming/openWakeWord): wake_cmd в config — команда,
    которая читает PCM s16le 16 кГц из stdin и печатает строку при срабатывании."""

    def __init__(self, cmd: str, on_wake) -> None:
        self.cmd, self.on_wake, self.p = cmd, on_wake, None

    def start(self) -> bool:
        if SELFTEST or not self.cmd:
            return False
        try:
            self.p = subprocess.Popen(self.cmd, shell=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, bufsize=0)
        except OSError:
            return False
        threading.Thread(target=self._read, daemon=True).start()
        return True

    def _read(self) -> None:
        for line in iter(self.p.stdout.readline, b""):
            if line.strip():
                self.on_wake(line.decode(errors="ignore").strip())

    def feed(self, f: np.ndarray) -> None:
        if self.p is None or self.p.poll() is not None:
            return
        try:
            self.p.stdin.write((np.clip(f, -1, 1) * 32767).astype("<i2").tobytes())
        except (BrokenPipeError, OSError):
            self.p = None


# ---------- микрофон по умолчанию (CoreAudio) ----------
class _Addr(ctypes.Structure):
    _fields_ = [("sel", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("elem", ctypes.c_uint32)]


_ca = {"lib": None}


def default_input() -> int:
    """ID микрофона по умолчанию; 0 — не удалось узнать."""
    try:
        if _ca["lib"] is None:
            _ca["lib"] = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        lib = _ca["lib"]
        addr = _Addr(0x64496E20, 0x676C6F62, 0)          # 'dIn ', 'glob', main
        dev, size = ctypes.c_uint32(0), ctypes.c_uint32(4)
        err = lib.AudioObjectGetPropertyData(ctypes.c_uint32(1), ctypes.byref(addr), 0, None,
                                             ctypes.byref(size), ctypes.byref(dev))
        return int(dev.value) if err == 0 else 0
    except Exception:  # noqa: BLE001
        return 0


# ---------- музыка на паузу, пока слушаем ----------
_MUSIC_APPS = ("Music", "Spotify")


def _osa(script: str, timeout: float = 3) -> str:
    try:
        return subprocess.run(["osascript", "-e", script], capture_output=True, text=True,
                              timeout=timeout).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


class Music:
    """pause() — поставить играющую музыку на паузу (запомнить какую), resume() — вернуть.
    mode="volume" — не пауза, а приглушение громкости приложения до duck_level (как Music Assistant)."""

    def __init__(self) -> None:
        self.paused: list[str] = []
        self.ducked: dict[str, str] = {}
        self.lock = threading.Lock()
        self.mode = "pause"
        self.level = 25

    def pause(self) -> None:
        if SELFTEST:
            return
        if self.mode == "volume":
            return self.duck()
        with self.lock:
            for app in _MUSIC_APPS:
                if app in self.paused:
                    continue
                r = _osa(f'if application "{app}" is running then tell application "{app}" to '
                         f'if player state is playing then\n pause\n return "p"\n end if')
                if r == "p":
                    self.paused.append(app)

    def duck(self) -> None:
        with self.lock:
            for app in _MUSIC_APPS:
                if app in self.ducked:
                    continue
                v = _osa(f'if application "{app}" is running then tell application "{app}" to '
                         f'if player state is playing then return sound volume as text')
                if v.isdigit():
                    self.ducked[app] = v
                    _osa(f'tell application "{app}" to set sound volume to {min(int(v), self.level)}')

    def resume(self) -> None:
        if SELFTEST:
            return
        with self.lock:
            for app, v in self.ducked.items():
                _osa(f'if application "{app}" is running then tell application "{app}" to set sound volume to {v}')
            self.ducked = {}
            for app in self.paused:
                _osa(f'if application "{app}" is running then tell application "{app}" to play')
            self.paused = []


MUSIC = Music()


# ---------- push-to-talk ----------
class Hotkey:
    """Зажать правый Option ~0,4 с без других клавиш → on_press(). Нужен «Мониторинг ввода»
    для Альтрона; без разрешения тихо не работает. Плюс файл cache/ptt.flag — та же команда из окна."""
    FLAG = ROOT / "cache" / "ptt.flag"

    def __init__(self, on_press, hold: float = 0.4, keycode: int = 61, on_stop=None) -> None:
        self.on_press, self.hold, self.keycode, self.on_stop = on_press, hold, keycode, on_stop
        self.down = 0.0
        self.taps: list[float] = []       # два коротких нажатия ⌥ подряд — диктовка
        self.ok = False

    def start(self) -> None:
        if SELFTEST:
            return
        threading.Thread(target=self._flag_loop, daemon=True).start()
        threading.Thread(target=self._tap_loop, daemon=True).start()

    def _flag_loop(self) -> None:
        try:
            seen = self.FLAG.stat().st_mtime
        except FileNotFoundError:
            seen = 0.0
        while True:
            time.sleep(0.25)
            try:
                m = self.FLAG.stat().st_mtime
            except FileNotFoundError:
                continue
            if m > seen:
                seen = m
                self.on_press("button")

    def _tap_loop(self) -> None:
        try:
            import Quartz as Q
        except Exception:  # noqa: BLE001
            return
        opt_mask = Q.kCGEventFlagMaskAlternate

        def cb(proxy, etype, ev, refcon):  # noqa: ARG001
            try:
                if etype == Q.kCGEventFlagsChanged:
                    code = Q.CGEventGetIntegerValueField(ev, Q.kCGKeyboardEventKeycode)
                    flags = Q.CGEventGetFlags(ev)
                    if code == self.keycode and flags & opt_mask:
                        self.down = time.time()
                    elif code == self.keycode:
                        now = time.time()
                        if self.down and now - self.down >= self.hold:
                            threading.Thread(target=self.on_press, args=("key",), daemon=True).start()
                        elif self.down and now - self.down < 0.25:
                            self.taps = [x for x in self.taps if now - x < 0.5] + [now]
                            if len(self.taps) >= 2:
                                self.taps = []
                                threading.Thread(target=self.on_press, args=("dictate",), daemon=True).start()
                        self.down = 0.0
                    else:
                        self.down = 0.0
                elif etype == Q.kCGEventKeyDown:
                    self.down = 0.0                 # Option+буква — это не push-to-talk
                    self.taps = []
                    # Ctrl+Space — мгновенно замолчать (код клавиши сравниваем, сами нажатия не сохраняем)
                    if self.on_stop and Q.CGEventGetIntegerValueField(ev, Q.kCGKeyboardEventKeycode) == 49 and \
                            Q.CGEventGetFlags(ev) & Q.kCGEventFlagMaskControl:
                        threading.Thread(target=self.on_stop, daemon=True).start()
            except Exception:  # noqa: BLE001
                pass
            return ev
        mask = Q.CGEventMaskBit(Q.kCGEventFlagsChanged) | Q.CGEventMaskBit(Q.kCGEventKeyDown)
        tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap,
                                 Q.kCGEventTapOptionListenOnly, mask, cb, None)
        if not tap:
            return
        self.ok = True
        src = Q.CFMachPortCreateRunLoopSource(None, tap, 0)
        Q.CFRunLoopAddSource(Q.CFRunLoopGetCurrent(), src, Q.kCFRunLoopCommonModes)
        Q.CGEventTapEnable(tap, True)
        Q.CFRunLoopRun()

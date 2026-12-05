"""Альтрон слушает всегда. Скажите «Альтрон, как там MacBook?».

Микрофон → Whisper на этом Mac (core/voice_asr.py) → мозг (core/voice_brain.py: правила
для голоса) → голос потоком (core/voice_out.py) и подсветка клавиатуры в такт.
После ответа 7 с можно продолжать без слова «Альтрон» (тихий «дзинь»), «стоп» — замолчать.

Запуск вручную: venv/bin/python core/listen.py
"""
from __future__ import annotations

import fcntl
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd

sys.path.insert(0, str(Path(__file__).parent))
import no_launch  # noqa: F401,E402 — 02.12: Календарь/Почту/Контакты открыть по делу и закрыть за собой
import altron as A  # noqa: E402
import voice_asr as ASR  # noqa: E402
import voice_brain as VB  # noqa: E402
import voice_cache as VC  # noqa: E402
import voice_gate as VG  # noqa: E402
import gaze as GZ  # noqa: E402  камера внимания (03.12)
from voice_gate import STOP_WORDS, is_stop, plausible, stranger  # noqa: E402
import voice_out as VO  # noqa: E402
import voice_turn as VT  # noqa: E402
import voice_extra as VX  # noqa: E402
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

SR = 16000
FRAME = int(SR * 0.03)          # 30 мс
WAKE_BASE = (r"альтрон\w*|алтрон\w*|ультрон\w*|альтран\w*|олтрон\w*|алтырон\w*|altron\w*|altran\w*|ultron\w*|"
                  r"al'tron|oltron\w*")


def rewake() -> None:
    """Пересобрать WAKE: база + свои слова («откликайся на Джарвис», voice_extra)."""
    global WAKE
    extra = "".join("|" + re.escape(w) + r"\w*" for w in (VX.prefs().get("wake_aliases") or []))
    WAKE = re.compile(r"\b(" + WAKE_BASE + extra + r")\b", re.IGNORECASE)


rewake()
GREET = re.compile(r"^(привет\w*|здравствуй\w*|добрый (день|вечер)|доброе утро|эй|hey|hi|hello|"
                   r"privet|salom|assalomu alaykum|салом|ассалому алайкум)[,!.\s]*$|^(привет|privet|salom|салом|эй|hey)[,!\s]+", re.I)
SLEEP = re.compile(r"^((да|давай|ну|ладно|всё|все|можешь|иди|окей|ок)[,\s]+){0,2}(спи|спать|поспи|засыпай|усни|отдыхай|"
                   r"выключи\s+(микрофон|слух)|uxla|spi)\b(\s+(пока( что)?|давай|уже|сейчас))?$", re.I)
ENROLL = re.compile(r"(запомни|запиши|выучи|узнавай)\w* (мой |моего )?голос", re.I)
# 04.12 night: быстрое «Альтрон» → «А там» (стенд wake_bench) и «salom» → «Салон»
ATAM = re.compile(r"^\W*(а[,\s]+там|атам|отам)\b[,.!?…\s]*", re.I)
ATAM_CMD = re.compile(r"^(поставь|открой|включи|выключи|найди|напомни|покажи|скажи|сделай|запусти|позвони|"
                      r"напиши|расскажи|убавь|прибавь|останови|продолжи|переведи|посчитай)\b", re.I)
SALOM = re.compile(r"^[\s,.!—-]*(салон|salon|салам|salam|салям|салом|salom)[\s,.!?]*$", re.I)
TAIL = 16                       # 16 × 30 мс ≈ 0,5 с тишины = конец фразы (дольше — если фраза не закончена)
LIVE_TXT = A.ROOT / "cache" / "live_transcript.txt"
PRE_TAIL = 8                    # на 0,25 с тишины фраза уже распознаётся заранее (voice_turn, упреждение)
A.STATE["spoken"] = True        # отвечать коротко, для голоса
A.STATE["announce"] = lambda text: speak(text)   # «Исследую…» и т.п. — сразу голосом
CFG = A.CFG
VX.apply_prefs(CFG)             # настройки, заданные голосом (скорость, голос, хлопки…) — cache/voice_prefs.json


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# ---------- голос ----------
_speak_lock = threading.Lock()
STOP = threading.Event()
STOP_FLAG = A.ROOT / "cache" / "stop.flag"   # окно (/api/stop, кнопка ■, Esc) трогает этот файл
_speech = {"t": 0.0}
LAT: dict = {}                                 # замер этапов: конец фразы → … → первый звук
SPOKEN: list[str] = []     # что из последнего ответа реально прозвучало (в историю после «стоп»)
LAST_REPLY = [""]
EARS: list = [None]
STOPPED = [False]   # 03.12: ответ оборван «стоп» — разговор закрыть
GEN = [0]        # номер ответа: перебили — старый (долгая команда) уже не озвучивать


def stop_speech() -> None:
    """Мгновенно замолчать: оборвать звук, синтез и очередь предложений."""
    STOP.set()
    VO.AEC.flush()
    subprocess.run(["pkill", "-x", "afplay"], check=False)


def stopped() -> bool:
    if STOP.is_set():
        return True
    try:
        if STOP_FLAG.stat().st_mtime > _speech["t"]:
            STOP.set()
            return True
    except FileNotFoundError:
        pass
    return False


def _first_sound() -> None:
    if LAT.get("cmd") and LAT.get("t_end") and "first_sound" not in LAT:   # только ответы на команды
        LAT["first_sound"] = round(time.time() - LAT["t_end"], 2)
        A.log("latency", **{k: v for k, v in LAT.items() if k not in ("t_end", "cmd")})
        log("задержка: " + ", ".join(f"{k} {v}" for k, v in LAT.items() if k not in ("t_end", "cmd")))
        LAT.clear()


def prewarm() -> None:
    """04.12 night: пока человек говорит — открыть соединения с ElevenLabs и Groq (каждое не чаще раза в 30 с).
    Замер: запрос по «холодному» соединению 0,49–0,55 с, по тёплому 0,24 с — это прибавка к первому звуку."""
    try:
        import voice
        import voice_cloud
        voice.warm_net(CFG)
        if (A.ROOT / "config" / "groq.key").exists():   # critics Н10: без ключа на Groq не ходить
            voice_cloud.warm()
    except Exception:  # noqa: BLE001
        pass
    try:   # 06.12: понимание смысла и Claude — тёплые соединения до конца фразы (−0,3–0,6 с к ответу)
        import meaning
        import claude_fast
        meaning.warm()
        claude_fast.prewarm()
    except Exception:  # noqa: BLE001
        pass


def speak(text: str, lang: str | None = None) -> None:
    speak_stream(iter([text]), lang)


SENT_END = re.compile(r"(?<=[.!?…])\s+|\n+")


THINK_OPEN, THINK_CLOSE = re.compile(r"<think>", re.I), re.compile(r"</think>", re.I)
DIRECTIVE = re.compile(r"\[\[\s*(tts|голос|voice)\s*:\s*([^\]]{1,60})\]\]", re.I)
OUTCOME = [""]


def _directive(arg: str, cfg: dict) -> None:
    """[[tts: speed=1.15]] / [[голос: быстрее|медленнее|шёпотом|робот]] — модель сама меняет подачу ответа."""
    a = arg.lower()
    m = re.search(r"speed\s*=\s*([\d.]+)", a)
    if m:
        cfg["tts_speed"] = max(0.7, min(1.2, float(m.group(1))))
    elif "быстр" in a or "fast" in a:
        cfg["tts_speed"] = min(1.2, float(cfg.get("tts_speed", 1.0)) + 0.1)
    elif "медлен" in a or "slow" in a:
        cfg["tts_speed"] = max(0.7, float(cfg.get("tts_speed", 1.0)) - 0.1)
    if "робот" in a or "robot" in a:
        cfg["voice_fx"] = "robot"


def _no_think(chunks):
    """Рассуждения <think>…</think> вырезать прямо из потока, пока они не попали в озвучку."""
    inside, buf = False, ""
    for d in chunks:
        buf += d
        out = ""
        while buf:
            if inside:
                m = THINK_CLOSE.search(buf)
                if not m:
                    buf = buf[-8:]
                    break
                buf, inside = buf[m.end():], False
            else:
                m = THINK_OPEN.search(buf)
                if not m:
                    keep = 7 if "<" in buf[-7:] else 0
                    out, buf = out + buf[: len(buf) - keep], buf[len(buf) - keep:]
                    break
                out, buf, inside = out + buf[: m.start()], buf[m.end():], True
        if out:
            yield out
    if buf and not inside:
        yield buf


LONG_OK = re.compile(r"\b(подробн\w*|расскажи|объясни|прочитай|перечисли|список|история|подробнее|весь|целиком)\b", re.I)


def speak_stream(chunks, lang: str | None = None, limit: int = 0) -> str:
    """Говорить по предложениям, пока мозг пишет ответ. Возвращает весь текст.
    Синтез следующего предложения идёт, пока звучит текущее; звук — потоком.
    limit — не больше стольких предложений вслух (голосу — коротко; остальное в истории)."""
    full, buf, first, n_said = [], "", True, 0
    t0 = time.time()
    if A.STATE.get("visual_mode"):                        # «отвечай текстом»: не говорить, показать
        text = "".join(_no_think(chunks)).strip()
        show_text(text)
        return text
    lang = lang or A.STATE.get("voice_lang")
    scfg = {**CFG, **(A.STATE.get("voice_override") or {})}   # голос агента-специалиста и директивы модели
    chunks = _no_think(chunks)
    with _speak_lock:
        STOP.clear()
        _speech["t"] = time.time()
        ses = VO.Session(scfg, stopped, lang=lang if lang and lang != "ru" else None, on_sound=_first_sound)

        def put(s: str) -> None:
            nonlocal first, n_said
            for dm in DIRECTIVE.finditer(s):
                _directive(dm.group(2), scfg)
            s = DIRECTIVE.sub("", s)
            if limit and n_said >= limit:
                return
            s = VB.speakable(s, lang)
            if not s or not re.search(r"\w", s):
                return
            if first and LAT.get("t_end"):
                LAT["brain"] = round(time.time() - LAT["t_end"], 2)
                A.log("voice_first", secs=round(time.time() - t0, 2))
            first = False
            n_said += 1
            ses.say(s)

        for d in chunks:
            if stopped() or (limit and n_said >= limit):
                if limit and n_said >= limit and not stopped():
                    full.append(d)
                    full.extend(chunks)               # дочитать текст (в историю), но вслух — хватит
                break
            full.append(d)
            buf += d
            parts = SENT_END.split(buf)
            if first and len(parts) == 1 and len(buf) > 50:   # первая фраза длинная — режем по запятой
                m = re.search(r"^(.{20,}?[,;:—])\s", buf)
                if m:
                    parts = [m.group(1), buf[m.end():]]
            # первое предложение — сразу (даже короткое), дальше копим до ~40+ символов
            while len(parts) > 1 and (first or len(parts[0]) >= 40 or len(parts) > 2):
                s = parts.pop(0).strip()
                if s:
                    put(s)
            buf = " ".join(parts)
        if buf.strip() and not stopped():
            put(buf.strip())
        ses.close()
        OUTCOME[0] = ses.wait()
        SPOKEN[:] = ses.spoken
    return "".join(full).strip()


def show_text(text: str) -> None:
    """Режим «текстом»: ответ — в cache/visual_reply.md (окно чата) и уведомлением macOS."""
    try:
        (A.ROOT / "cache" / "visual_reply.md").write_text(text, encoding="utf-8")
    except OSError:
        pass
    if not os.environ.get("ALTRON_SELFTEST") and text:
        short = re.sub(r'["\\]', "", text)[:220]
        subprocess.run(["osascript", "-e", f'display notification "{short}" with title "Альтрон"'],
                       capture_output=True, timeout=5)


# ---------- слушаем микрофон, режем на фразы ----------
class Ears:
    def __init__(self) -> None:
        self.q: queue.Queue = queue.Queue()
        self.noise = 0.004
        self.coupling = float(CFG.get("echo_coupling", 0.6))   # громкость эха / громкость своего голоса
        self.ratios: list[float] = []
        self.stream = None
        self.last = time.time()
        self.t_end = self.t_start = 0.0
        self.vad = VT.Vad(CFG.get("vad_start", 0.3), CFG.get("vad_keep", 0.2), silero=CFG.get("vad_silero", True))  # 04.12 night: Silero v6   # стенд wake 03.12: 0.5 терял 2/48
        self.heard_t = 0.0               # когда в комнате последний раз звучала речь
        self.ptt = threading.Event()     # push-to-talk
        self.clap = VX.Clap(lambda: (A.log("ptt", src="clap"), self.ptt.set()))
        self.pre = None
        self.tail = 0.0
        import collections
        self.ring: collections.deque = collections.deque(maxlen=int(5 / 0.03))   # 5 с до фразы (отладка)
        self.t_open = time.time()
        self.lvl: list[float] = []
        self.lvl_t = time.time()
        self.silent_since = 0.0
        self.vm = VT.VadMachine(CFG.get("vad_start_secs", 0.09), CFG.get("vad_stop_secs", 0.5))
        self.ext = VT.ExternalWake(CFG.get("wake_cmd", ""), lambda w: (A.log("ptt", src="ext_wake", w=w[:40]),
                                                                       self.ptt.set()))

    def start(self) -> None:
        """Микрофон через эхоподавление macOS (core/aec), не вышло — обычный."""
        if CFG.get("aec", True) and VO.AEC.start(self._push):
            log(f"эхоподавление включено ({VO.AEC.info})")
            A.log("aec", ok=True, info=VO.AEC.info)
            return
        if CFG.get("aec", True):
            A.log("aec", ok=False, info=VO.AEC.info)
            log(f"эхоподавление не запустилось ({VO.AEC.info}) — обычный микрофон")
        self.stream = sd.InputStream(samplerate=SR, channels=1, dtype="float32",
                                     blocksize=FRAME, callback=self._cb)
        self.stream.start()

    def _push(self, t: float, f: np.ndarray) -> None:
        self.last = t
        if t - self.t_open < CFG.get("mic_mute_start", 0.3):   # щелчок открытия микрофона — обнулить
            f = np.zeros_like(f)
        self.q.put((t, f))
        self.ring.append(f)
        self._level(t, f)
        if self.ext.p is not None:
            self.ext.feed(f)
        if VX.MEETING.on:                    # «запиши встречу» — пишем всё подряд
            VX.MEETING.feed(t, f)
        if CFG.get("clap"):                  # двойной хлопок = push-to-talk
            self.clap.feed(t, f)

    def _level(self, t: float, f: np.ndarray) -> None:
        """Телеметрия уровня входа: cache/mic_level (dBFS) раз в 2 с; 20 с полной тишины — пометка."""
        self.lvl.append(float(np.sqrt(np.mean(f ** 2))))
        if t - self.lvl_t < 2:
            return
        lv = float(np.mean(self.lvl)) if self.lvl else 0.0
        self.lvl, self.lvl_t = [], t
        try:
            (A.ROOT / "cache" / "mic_level").write_text(f"{t:.0f} {20 * np.log10(lv + 1e-9):.1f}")
        except OSError:
            pass
        if lv < 1e-6:
            self.silent_since = self.silent_since or t
            if t - self.silent_since > 20 and not A.STATE.get("mic_silent"):
                A.STATE["mic_silent"] = True
                A.log("mic_silent", secs=round(t - self.silent_since))
                tell_mic_silent()   # critics #3: phrase() ждёт речь без конца — сказать сразу, не дожидаясь фразы
        else:
            self.silent_since = 0.0
            A.STATE.pop("mic_silent", None)
            A.STATE.pop("_silent_told", None)

    def _cb(self, indata, frames, t, status):  # noqa: ARG002
        self._push(time.time(), indata[:, 0].copy())

    def watchdog(self) -> None:
        """Помощник эхоподавления умер насовсем — перейти на обычный микрофон.
        Кадров нет совсем 20 с (микрофон отняли/нет доступа) — сказать человеку (critics #3)."""
        now = time.time()
        if now - getattr(self, "wd_t", now) > 5:      # critics Р3: Mac спал — старый self.last не считать тишиной
            self.last = max(self.last, now) if self.last != float("inf") else self.last
        self.wd_t = now
        if time.time() - self.last > 20 and self.last != float("inf") and not A.STATE.get("mic_silent"):
            A.STATE["mic_silent"] = True
            A.log("mic_silent", secs=round(time.time() - self.last), why="no_frames")
            tell_mic_silent()
        if self.stream is None and time.time() - self.last > 5 and not VO.AEC.alive:
            log("эхоподавление пропало — обычный микрофон")
            self.stream = sd.InputStream(samplerate=SR, channels=1, dtype="float32",
                                         blocksize=FRAME, callback=self._cb)
            self.stream.start()

    def drain(self) -> None:
        while not self.q.empty():
            self.q.get_nowait()

    def threshold(self, t: float, rms: float, loud_mult: float) -> tuple[float, bool]:
        """Порог «это речь». Пока Альтрон говорит сам — выше на ожидаемую громкость эха."""
        # 03.12 wake: нижняя граница 0.012 была под горячий микрофон хозяина (комната −36 дБ). На тихом встроенном
        # микрофоне другого Mac речь 0,005–0,01 вовсе не открывала фразу. С Silero VAD граница ниже — шум отсекает VAD.
        floor = CFG.get("speech_floor", 0.005 if self.vad.kind == "silero" and CFG.get("vad", True) else 0.012)
        thr = max(self.noise * 3.0, floor) * loud_mult
        ref = VO.ECHO.level(t)
        if ref < 0.003:
            return thr, False
        self.ratios = (self.ratios + [rms / ref])[-300:]
        if len(self.ratios) >= 30:   # учимся: обычно в микрофоне только эхо, медиана ≈ связь динамик→микрофон
            self.coupling = 0.95 * self.coupling + 0.05 * float(np.median(self.ratios))
        return max(thr, self.coupling * ref * CFG.get("echo_margin", 2.2)), True

    def phrase(self, timeout: float | None = None, loud_mult: float = 1.0,
               max_secs: float = 12, recog=None, on_speech=None) -> np.ndarray | None:
        """Ждать фразу: начало — громкость + VAD (гистерезис 0.5/0.2), конец — тишина 0,5 с.
        recog(audio)->dict — гибкий конец хода: на ~0,25 с тишины фраза распознаётся заранее (упреждение),
        незаконченная («найди и…», «Альтрон…») ждёт ещё до 2,5 с; готовый текст — в self.pre.
        on_speech() — один раз, когда речь длится ≥ 0,5 с (перебивание как пауза).
        Нажали push-to-talk — вернуть пустой массив."""
        buf, pre, speaking, loud, quiet = [], [], False, 0, 0
        start = time.time()
        self.pre = None
        job: dict = {}
        extra, told = 0.0, False
        use_vad = self.vad.ok and CFG.get("vad", True)
        lagvad, vmax = use_vad and self.vad.kind == "silero", 0.0
        self.vad.reset()
        # подбор порога под среду: шумно (кафе, вентилятор) — VAD строже, тихо — как задано
        self.vad.start = CFG.get("vad_start", 0.3) + (0.15 if self.noise > CFG.get("noisy_level", 0.015) else 0.0)
        while True:
            if not speaking and self.ptt.is_set():
                self.ptt.clear()
                return np.zeros(0, np.float32)
            if timeout and not speaking and time.time() - start > timeout:
                return None
            try:
                t, f = self.q.get(timeout=0.2)
            except queue.Empty:
                self.watchdog()
                continue
            rms = float(np.sqrt(np.mean(f ** 2)))
            thr, echo = self.threshold(t, rms, loud_mult)
            vp = self.vad(f) if use_vad else 1.0
            self.vm.step(rms > thr and vp >= self.vad.keep)
            if not speaking:
                pre = (pre + [f])[-(20 if lagvad else 10):]     # 04.12 night: Silero позже ловит начало — 0,6 с предзаписи
                need_vp = self.vad.start * (0.6 if loud else 1.0)
                # 04.12 night: Silero отстаёт на 2–3 кадра — короткое тихое «Альтрон» кончалось раньше, чем
                # вероятность дорастала (стенд: 2 пропуска). Кадр считаем при vp ≥ 0.1, а речь — если пик серии ≥ порога.
                if rms > thr and vp >= (min(need_vp, 0.1) if lagvad else need_vp):
                    loud += 1
                    vmax = max(vmax, vp) if loud > 1 else vp
                    if loud >= 3 and (not lagvad or vmax >= self.vad.start):
                        speaking, buf = True, list(pre)
                        self.heard_t = time.time()
                        GZ.begin()                    # камера внимания: включить на время фразы
                        if CFG.get("net_prewarm", True) and CFG.get("asr_cloud") != "off":
                            threading.Thread(target=prewarm, daemon=True).start()   # 04.12 night: TLS заранее
                else:
                    loud = 0
                    if not echo and rms <= thr:
                        self.noise = 0.97 * self.noise + 0.03 * rms
                if loud == 0 and len(pre) >= 10 and not echo:  # ровный шум: медленно подстраиваем порог вверх
                    self.noise = max(self.noise, 0.995 * self.noise + 0.005 * rms)
            else:
                buf.append(f)
                silent = rms < thr * 0.8 or (use_vad and vp < self.vad.keep)
                quiet = quiet + 1 if silent else 0
                if not silent:
                    self.heard_t = time.time()
                    if job:                                   # заговорил снова — черновик распознавания в мусор
                        job = {}                              # 02.12: новый dict — старый поток пишет «r» в свой (было clear → KeyError 'th', падение слуха)
                        extra = 0.0
                if on_speech and not told and len(buf) * 0.03 >= CFG.get("bargein_pause_after", 0.5) \
                        and quiet == 0:
                    told = True
                    on_speech()
                if recog and quiet == PRE_TAIL and not job and len(buf) * 0.03 >= 0.45:
                    a0 = np.concatenate(buf)
                    job = {"n": len(buf), "r": None, "a": a0}
                    j = job

                    def run(a=a0, j=j) -> None:
                        try:
                            j["r"] = recog(a)
                            try:                      # живая расшифровка для окна (cache/live_transcript.txt)
                                LIVE_TXT.write_text(j["r"].get("text", ""), encoding="utf-8")
                            except OSError:
                                pass
                        except Exception as e:  # noqa: BLE001
                            j["r"] = {"text": "", "err": str(e)}
                    j["th"] = threading.Thread(target=run, daemon=True)
                    j["th"].start()
                th = job.get("th")                    # 04.12 night: взять один раз (между get и join job мог смениться)
                if th and quiet >= TAIL and extra == 0.0:
                    th.join(timeout=CFG.get("turn_asr_wait", 3.0))
                    r = job.get("r") or {}
                    extra = VT.extra_wait(r.get("text", ""), CFG, job.get("a")) or -1.0
                    if extra > 0:
                        extra = min(extra, CFG.get("turn_max", 2.5) - TAIL * 0.03)
                        A.log("turn_wait", text=r.get("text", "")[:80], extra=round(extra, 2))
                need = TAIL + (int(extra / 0.03) if extra > 0 else 0)
                if quiet > need or len(buf) > max_secs / 0.03:
                    if len(buf) > 12 / 0.03 and loud_mult == 1.0 and not echo and not use_vad:  # 12 с без паузы — шум
                        # 03.12 (critics #21): только без VAD (по громкости). С Silero 12 с — это длинная речь,
                        # а не шум; поднятый порог потом глушил слух. И не выше 0.03.
                        self.noise = min(0.03, max(self.noise, rms / 2.5))
                    audio = np.concatenate(buf)
                    if len(audio) / SR >= 0.45:
                        self.t_end = time.time()
                        self.t_start = t - len(audio) / SR
                        self.tail = round(quiet * 0.03, 2)   # сколько ждали тишины (для замера)
                        if job and job.get("r") is not None:   # после черновика речи не было — он годится
                            self.pre = job["r"]
                        return audio
                    GZ.cancel()                       # шум, не фраза — камеру погасить
                    buf, pre, speaking, loud, quiet = [], [], False, 0, 0
                    job, extra, told = {}, 0.0, False

    def take(self, audio: np.ndarray, fn) -> dict:
        """Распознавание фразы: готовый черновик из phrase() или заново."""
        r, self.pre = self.pre, None
        if r is not None and r.get("text") is not None and "err" not in r:
            r = {**r, "steps": (r.get("steps") or "") + "+pre"}
            return r
        return fn(audio)

    def device_watch(self) -> None:
        """Сменился микрофон по умолчанию (AirPods и т.п.) — перезапустить вход, пока Альтрон молчит."""
        last = VT.default_input()
        while True:
            time.sleep(2)
            cur = VT.default_input()
            if not cur or cur == last:
                continue
            while A.STATE.get("busy"):
                time.sleep(0.5)
            log(f"сменился микрофон ({last} → {cur}) — перезапускаю слух")
            A.log("mic_device", old=last, new=cur)
            last = cur
            try:
                if VO.AEC.alive:
                    VO.AEC.stop()
                    time.sleep(0.3)
                    if VO.AEC.start(self._push):
                        continue
                if self.stream is not None:
                    self.stream.stop()
                    self.stream.close()
                sd._terminate()
                sd._initialize()
                self.stream = sd.InputStream(samplerate=SR, channels=1, dtype="float32",
                                             blocksize=FRAME, callback=self._cb)
                self.stream.start()
            except Exception as e:  # noqa: BLE001
                A.log("mic_device_err", err=str(e)[:200])


# ---------- ответ ----------
STREAM = "\x00stream"


def mark(ears: "Ears", audio: np.ndarray, asr: float | None = None) -> None:
    """Начать замер для команды: конец фразы → первый звук ответа."""
    LAT.clear()
    LAT.update(t_end=ears.t_end, audio=round(len(audio) / SR, 1), cmd=True, tail=getattr(ears, "tail", 0.0))
    if asr is not None:
        LAT["asr"] = asr


def ack_later(text: str, lang: str | None) -> None:
    """Приём Jarvis: если ответ не зазвучал за ~1 с после конца фразы — сразу короткое «Секунду.» /
    «Сейчас поищу.» из кэша, а полный ответ следом."""
    t_end = LAT.get("t_end")
    if not t_end or not CFG.get("ack", True) or not CFG.get("ack_wait", True):
        return

    def run() -> None:
        time.sleep(max(0.0, t_end + CFG.get("ack_after", 1.1) - time.time()))
        # ответ уже ушёл в синтез («brain») — он зазвучит через ~0,4 с, отклик только задержит его
        if A.STATE.get("busy") and LAT.get("t_end") == t_end and "first_sound" not in LAT and "brain" not in LAT \
                and not stopped():
            phrase = VC.pick(VC.kind_of(text, lang))
            if VO.say_now(phrase, CFG):
                A.log("ack", phrase=phrase, after=round(time.time() - t_end, 2))
        # мелодия «думаю»: тихое арпеджио каждые 2,5 с, пока ответ не зазвучал
        nxt = t_end + CFG.get("think_tone_after", 3.0)
        while CFG.get("think_tone", True) and nxt < t_end + CFG.get("ack_long_after", 7.0) - 0.5:
            time.sleep(max(0.0, nxt - time.time()))
            if not (A.STATE.get("busy") and LAT.get("t_end") == t_end and "first_sound" not in LAT
                    and "brain" not in LAT and not stopped()) or A.STATE.get("pending"):
                break
            VO.earcon("think")
            nxt += 2.5
        # долгое дело (поиск, агент): через ~7 с тишины — ещё одна короткая фраза, чтобы не казалось, что завис
        time.sleep(max(0.0, t_end + CFG.get("ack_long_after", 7.0) - time.time()))
        if A.STATE.get("busy") and LAT.get("t_end") == t_end and "first_sound" not in LAT and "brain" not in LAT \
                and not stopped() and not A.STATE.get("pending"):
            phrase = VC.pick("long")
            if VO.say_now(phrase, CFG):
                A.log("ack", phrase=phrase, after=round(time.time() - t_end, 2), kind="long")
    threading.Thread(target=run, daemon=True).start()


def answer(text: str, lang: str | None) -> None:
    gen = GEN[0]
    A.STATE["busy"] = True
    ack_later(text, lang)
    try:
        log(f"команда: {text}")
        A.record(A.CFG["owner"], text)
        t0 = time.time()
        asked: list[str] = []
        VB.LAST.update(provider="", model="")
        # 02.12: долгое дело (агент, сайт) говорит «Берусь: …» сразу, не дожидаясь конца (первое слово ≤2 с)
        A.STATE["on_progress"] = lambda p: threading.Thread(target=speak, args=(p, lang), daemon=True).start()
        A.STATE["answer_phase"] = "work"
        try:
            reply = A.handle(text, fallback=lambda t: asked.append(t) or STREAM)
        finally:
            A.STATE["answer_phase"] = "speak"
        if GEN[0] != gen:            # пока команда шла (ютуб-отчёт ~50 с), хозяин перебил — молчать
            log(f"ответ устарел, не озвучиваю: {str(reply)[:80]}")
            if reply and reply != STREAM:
                VB.record_reply(str(reply))      # 03.12: в историю чата ответ всё же попадает
            return
        if reply == STREAM and VB.voice_offline():   # без интернета ответ дольше — сразу предупредить
            ph = VC.pick("offline")
            if not VO.say_now(ph, CFG):          # фразы нет в кэше (не успели записать при интернете)
                speak(ph)
        if reply == STREAM:        # обычный разговор: говорить по мере генерации
            import live_tools   # мозг сам может попросить поиск «[[поиск: …]]» — ищем и отвечаем
            lim = 0 if LONG_OK.search(text) else CFG.get("voice_max_sentences", 3)
            reply = speak_stream(live_tools.searching(
                lambda mm: VB.stream(mm, max_tokens=CFG.get("voice_max_tokens", 450)),
                VB.messages(asked[0], lang)), lang, limit=lim)
        else:
            reply = reply or "До связи."
            speak_stream(iter([VB.voice_safe(reply)]), lang)   # 03.12: пути, файлы, трейсбеки вслух не читаем
        LAST_REPLY[0] = reply
        if stopped() and CFG.get("history_spoken_only", True):   # перебили — в историю только сказанное
            said = " ".join(SPOKEN).strip()
            A.log("spoken_only", said=len(said), full=len(reply))
            reply = (said + " …[перебили]") if said else "[перебили до ответа]"
        VB.record_reply(reply)           # ответы Gemini — с пометкой, в обучение не идут
        log(f"ответ ({time.time() - t0:.1f} с{', ' + VB.LAST['model'] if VB.LAST.get('model') else ''}): {reply[:200]}")
    finally:
        A.STATE["busy"] = False


def foreign(text: str, lang: str | None) -> bool:
    """Фраза без единой русской буквы и не узбекская — это видео/музыка/шум, а не хозяин."""
    return bool(text) and lang != "uz" and not re.search(r"[а-яё]", text, re.I)


def answer_listening(ears: Ears, text: str, lang: str | None) -> str | None:
    """Отвечать и одновременно слушать «стоп» / «Альтрон, …» (barge-in).
    Эхо своего голоса отсекается порогом громкости и сравнением с тем, что сейчас говорится.
    Возвращает новую команду, если хозяин перебил вопросом."""
    th = threading.Thread(target=answer, args=(text, lang), daemon=True)
    th.start()
    new = None

    pauses = [0]

    def on_speech() -> None:             # заговорили поверх ответа ≥0,5 с — пауза, а не обрыв (livekit)
        # 03.12: любой шум/чужая речь ≥0,5 с ставил ответ на паузу до 4 с (02.12: 11 ложных пауз за день —
        # «говорит — замолкает — продолжает»). Теперь пауз на один ответ не больше bargein_pause_budget (0 = нет):
        # «стоп» обрывает после распознавания, как было до 02.12.
        if CFG.get("bargein_pause", True) and VO.ECHO.active() and pauses[0] < CFG.get("bargein_pause_budget", 0):
            pauses[0] += 1
            VO.PAUSE_T[0] = time.time()
            VO.PAUSE.set()
            A.log("pause", n=pauses[0])
    try:
        new = _barge_loop(ears, th, lang, on_speech)
    finally:
        VO.PAUSE.clear()
    if new is not None:
        GEN[0] += 1                      # старый ответ ещё может идти (долгая команда) — не ждать его 30 с
        th.join(timeout=1.5)
    else:
        th.join(timeout=30)
    return new


def _bridge() -> None:
    """После ложного перебивания (пауза >1 с) — связка «Так вот.» и ответ дальше с того же места."""
    if VO.PAUSE.is_set() and time.time() - VO.PAUSE_T[0] > CFG.get("bridge_after", 1.0) and CFG.get("bridge", True):
        VO.say_now(VC.pick("bridge"), CFG)


def _barge_loop(ears: "Ears", th: threading.Thread, lang: str | None, on_speech) -> str | None:
    new = None
    while th.is_alive():
        VO.PAUSE.clear()                 # ложное перебивание («ага», кашель, эхо) — ответ идёт дальше
        audio = ears.phrase(timeout=0.3, loud_mult=CFG.get("bargein_mult", 1.3), max_secs=3, on_speech=on_speech)
        if audio is None or not len(audio) or not th.is_alive():
            continue
        if A.STATE.get("no_barge"):          # непрерываемая речь (срочное напоминание) — звук отбросить
            continue
        r = ASR.decode(audio, CFG.get("asr_fast", ASR.FAST), lang if lang in ("ru", "uz") else "ru",
                       ASR.PROMPT["stop"])
        heard = r["text"]
        if not heard:
            A.log("bargein_noise", secs=round(len(audio) / SR, 1), paused=VO.PAUSE.is_set())   # шум без слов — для счёта
            continue
        echo_words = VO.ECHO.recent_words()
        words = re.findall(r"\w+", heard.lower())
        own = sum(w in echo_words for w in words) / max(1, len(words))
        A.log("bargein_heard", heard=heard[:120], secs=round(len(audio) / SR, 1), echo=round(own, 2),
              paused=VO.PAUSE.is_set())
        m = WAKE.search(heard)
        if VT.backchannel(heard) and not STOP_WORDS.search(heard):
            log(f"поддакнул: {heard} — продолжаю")
            A.log("backchannel", heard=heard[:60])
            _bridge()
            continue
        # 03.12: отвернулся от экрана (камера внимания) — «стоп» без имени не обрывает
        if is_stop(heard, echo_words) and (m or not GZ.away()) and not stranger(audio, barge=True):   # 02.12: «тихо» чужим голосом не обрывает
            if A.STATE.get("answer_phase") == "work":   # 03.12: «тихо» во время долгого дела — итог потом не зачитывать
                GEN[0] += 1
            stop_speech()
            VO.earcon("stop")
            log(f"перебил: {heard}")
            A.log("barge_in", heard=heard[:100])
            STOPPED[0] = True            # 03.12: «стоп» — конец разговора, дальше только по «Альтрон»
            break
        # перебить вопросом — только «Альтрон, …» в начале фразы и не своё эхо
        if m and len(heard[:m.start()].split()) <= 1 and not any(WAKE.match(w) for w in echo_words):
            rest = GREET.sub("", heard[m.end():].strip(" ,.!?—-")).strip(" ,.!?—-")
            # голое «Альтрон» во время ответа — замолчать и слушать (раньше игнорировалось до конца ответа)
            if len(rest) < 3 and own < 0.4 and r["lp"] > -0.8 and not stranger(audio):
                stop_speech()
                log(f"перебил обращением: {heard}")
                A.log("barge_in", heard=heard[:100], wake=True)
                new = ""
                break
            if len(rest) >= 3 and own < 0.4 and r["lp"] > -0.8 and not stranger(audio):
                mark(ears, audio)
                stop_speech()
                log(f"перебил вопросом: {heard}")
                A.log("barge_in", heard=heard[:100], new=True)
                new = rest
                break
        # перебить можно и без «Альтрон» — несколькими новыми словами (не эхо, уверенно, голос хозяина)
        nw = VT.new_words(heard, echo_words)
        if CFG.get("bargein_words", 3) and nw >= CFG.get("bargein_words", 3) and own < 0.3 \
                and r["lp"] > CFG.get("bargein_words_lp", -0.6) and r.get("nsp", 0) < 0.4 \
                and not foreign(heard, lang) and not GZ.away() and not stranger(audio, barge=True):
            mark(ears, audio)
            stop_speech()
            log(f"перебил словами: {heard}")
            A.log("barge_in", heard=heard[:100], words=nw)
            new = heard.strip(" ,.!?—-")
            break
    return new


def tell_mic_silent() -> None:
    if A.STATE.get("_silent_told") or os.environ.get("ALTRON_SELFTEST"):
        return
    A.STATE["_silent_told"] = True
    threading.Thread(target=speak_quiet, args=("Микрофон молчит уже 20 секунд. Проверьте, что он не "
                                               "выключен и у Альтрона есть доступ.",), daemon=True).start()


def asr_watch() -> None:
    """critics #1: слух не готов (модель распознавания не скачалась) — сказать голосом и в чат один раз,
    потом раз в минуту пробовать снова; получилось — «Слух готов»."""
    time.sleep(20)
    told, retry = False, 0.0
    while True:                       # critics Р4: следим всё время, не один раз — поздняя ошибка тоже озвучивается
        err = ASR.WARM_ERR[0]
        if not err:
            if told:
                told = False
                A.STATE.pop("asr_error", None)
                speak_quiet("Слух готов. Скажите: «Альтрон», и я отвечу.")
            time.sleep(10)
            continue
        A.STATE["asr_error"] = err
        if not told:
            told = True
            log(f"СЛУХ НЕ ГОТОВ: {err}")
            show_text("Альтрон пока не слышит: не скачалась модель распознавания речи. Нужен интернет — "
                      "попробую снова через минуту (или перезапустите install.sh).")
            VO.earcon("wake")
            try:
                if not VO.say_now("Я пока не слышу: не скачалась модель распознавания речи. Нужен интернет.", CFG):
                    speak("Я пока не слышу: не скачалась модель распознавания речи. Нужен интернет.")
            except Exception:  # noqa: BLE001
                pass
        time.sleep(10)
        if time.time() - retry >= 60:
            retry = time.time()
            ASR.WARM_ERR[0] = ""              # проверить заново: warm() сам поставит ошибку, если модель не грузится
            ASR.warm(CFG, keep=False)


def voice_hint() -> None:
    """critics #20: voice_id auto, образца нет — после 3-го разговора один раз подсказать, как не отвечать чужим/ТВ."""
    vid = CFG.get("voice_id") or {}
    if vid.get("enabled") != "auto" or os.environ.get("ALTRON_SELFTEST"):
        return
    flag = A.ROOT / "cache" / "voice_hint_told"
    try:
        import voice_id
        if voice_id.enrolled() or flag.exists():
            return
    except Exception:  # noqa: BLE001
        return
    A.STATE["_wakes"] = A.STATE.get("_wakes", 0) + 1
    if A.STATE["_wakes"] == 3:
        try:                                   # critics Р8: в цикле слуха — без исключений
            flag.write_text(time.strftime("%F %T"))
        except OSError:
            pass
        threading.Thread(target=speak_quiet, args=("Кстати: скажите «Альтрон, запомни мой голос» — и я не буду "
                                                   "отвечать чужим голосам и телевизору.", False, 120), daemon=True).start()


def look_ok() -> bool:
    """03.12: обращение засчитывается по камере внимания. gaze.wake_need: away — молчать, только если отвернулся;
    look — только если камера видит лицо, повернутое к MacBook. Камера выключена или недоступна — всегда да."""
    need = GZ.cfg().get("wake_need", "off")
    if not GZ.enabled() or need not in ("away", "look") or GZ.misplaced():   # critics Н2: off/камера сбоку — не мешать
        return True
    v = GZ.verdict()
    if v == "away":
        return False
    return v == "looking" or need != "look"


END_TALK = re.compile(r"^(спасибо|благодарю|пока|всё,? спасибо|все,? спасибо|ладно,? пока|на этом всё|на этом все|"
                      r"rahmat|xayr)([,!.\s]+(всё|все|пока|альтрон))?[.!\s]*$", re.I)


def _ask(msgs: list[dict]) -> str:
    """Короткий ответ мозга без озвучки (перевод, резюме) — живой запрос хозяина."""
    return VB.strip_reasoning("".join(VB.stream(msgs, max_tokens=1200)))


def _ctx(ears: "Ears", lang: str | None) -> dict:
    return {"cfg": CFG, "speak": speak, "speak_quiet": speak_quiet, "log": log, "ears": ears, "lang": lang,
            "ask": _ask, "state": A.STATE, "rewake": rewake,
            "listen": lambda to: (ears.drain(), ears.phrase(timeout=to, max_secs=3))[1]}


def converse(ears: Ears, cmd: str | None, lang: str | None) -> None:
    """Разговор; музыка (Music/Spotify) на это время на паузе, потом играет дальше."""
    if CFG.get("duck_music", True):
        threading.Thread(target=VT.MUSIC.pause, daemon=True).start()
    try:
        _converse(ears, cmd, lang)
    finally:
        if CFG.get("duck_music", True):
            threading.Thread(target=VT.MUSIC.resume, daemon=True).start()


def _fast(a: np.ndarray, lang: str | None = None) -> dict:
    return ASR.recognize(a, CFG, hint=lang)


def _converse(ears: Ears, cmd: str | None, lang: str | None) -> None:
    """Разговор: после ответа 7 с можно говорить без «Альтрон». Тишина — разговор окончен.
    cmd=None — прозвучало только «Альтрон»: сразу слушать команду."""
    idle = 0
    while True:
        if cmd is None:
            wait = CFG.get("conversation_secs", 7) if idle == 0 else 4
            if idle == 0 and LAST_REPLY[0].rstrip().endswith("?"):   # Альтрон сам спросил — ждать ответа дольше
                wait = max(wait, CFG.get("conversation_secs_question", 10))
            hint = lang
            audio = ears.phrase(timeout=8 if A.STATE.get("pending") else wait, recog=lambda a: _fast(a, hint))
            if audio is not None and not len(audio):          # push-to-talk посреди разговора — слушать дальше
                VO.earcon("wake")
                continue
            if audio is None:
                if A.STATE.pop("pending", None):
                    speak("Не услышал ответа, отменил.")
                elif idle == 0 and LAST_REPLY[0].rstrip().endswith("?") and CFG.get("still_there", True) \
                        and not A.STATE.get("asked_still"):
                    A.STATE["asked_still"] = True        # переспросить один раз
                    if not VO.say_now(VC.pick("still"), CFG):
                        speak("Вы ещё здесь?")
                    ears.drain()
                    idle = 1
                    continue
                else:
                    VO.earcon("bye")
                A.STATE.pop("asked_still", None)
                return
            try:
                r = ears.take(audio, lambda a: _fast(a, lang))   # в разговоре фраза — уже команда: уточнить
            except Exception as e:  # noqa: BLE001 — critics Р5: ошибка распознавания не роняет слух
                ASR.WARM_ERR[0] = ASR.WARM_ERR[0] or str(e)[:160]
                A.log("asr_error", error=str(e)[:200], where="converse")
                continue
            if r.get("need"):
                r = ASR.refine(audio, r, CFG)
            heard = r["text"]
            m = WAKE.search(heard)
            why = "" if m else plausible(r, ears, lang)
            if not m and not why and foreign(heard, r.get("lang")):
                why = "не по-русски (видео/шум)"
            if not why and r.get("junk"):
                A.log("junk", heard=heard[:200], lp=r.get("lp"), steps=r.get("steps"))
                log(f"не расслышал: {heard}  [{r.get('lp')}, {r.get('steps')}]")
                idle += 1
                if idle >= 2:                    # второй раз мусор — это не речь к Альтрону, замолчать
                    VO.earcon("bye")
                    return
                if not VO.say_now(VC.pick("repeat_uz" if r["lang"] == "uz" else "repeat"), CFG):
                    speak("Не расслышал, повтори.")
                ears.drain()
                continue
            A.log("follow_up", heard=heard[:200], lang=r["lang"], steps=r.get("steps"), lp=r.get("lp"),
                  nsp=r.get("nsp"), skip=why)
            if why:
                if heard:
                    log(f"пропустил «{heard}»: {why}")
                heard = ""
            if not heard:
                idle += 1
                if idle >= 2:
                    VO.earcon("bye")
                    return
                continue
            if stranger(audio):
                continue
            if not m and not look_ok():    # 03.12: в разговоре без имени — только если смотрит на MacBook
                log(f"пропустил «{heard[:60]}»: взгляд не на MacBook")
                A.log("follow_skip", heard=heard[:120], why="not_looking", gaze=GZ.verdict())
                idle += 1
                if idle >= 2:
                    VO.earcon("bye")
                    return
                continue
            lang = r["lang"]
            if m and len(heard[:m.start()].split()) <= 3:
                heard = heard[:m.start()] + " " + heard[m.end():]
            if VX.R["morning"].match(heard.strip(" ,.!?—-")):
                heard = "доброе утро"                 # не срезать как приветствие — это запуск брифинга
            else:
                heard = GREET.sub("", heard.strip(" ,.!?—-")).strip(" ,.!?—-")
            if (STOP_WORDS.search(heard) and len(heard.split()) <= 3) or END_TALK.match(heard):
                log(f"стоп: {heard}")
                VO.earcon("bye")
                return
            if CFG.get("voice_mood", True):
                A.STATE["voice_mood"] = (time.time(), VX.mood(audio, heard))
            if A.STATE.get("interpreter") and not VX.R["interp_off"].search(heard):
                tr = VX.interpret(heard, A.STATE["interpreter"], _ask)
                log(f"перевод: {heard} → {tr}")
                speak(tr, A.STATE["interpreter"] if A.STATE["interpreter"] in ("uz", "ru") else None)
                ears.drain()
                idle = 0
                continue
            if len(heard) < 2:            # только «Альтрон» / «привет» — откликнуться, а не молчать
                speak("Слушаю, сэр.")
                ears.drain()
                continue
            log(f"продолжение: {heard}")
            mark(ears, audio, r["secs"])
            cmd = heard
        idle = 0
        if SLEEP.search(cmd.strip(" ,.!?")) and len(cmd.split()) <= 5:   # «спи», «давай спи», «засыпай пока»
            import mic
            log(f"сон: {cmd}")
            speak("Сплю, сэр. Разбудить — кнопкой в строке меню или в мини-чате.")
            mic.set_on(False)            # слух сам закроется (mic.watch) и станет greeter.py
            time.sleep(5)
            return
        said = VX.handle(cmd, _ctx(ears, lang))     # запись встреч, живой режим, хлопки, голоса, камера, дом…
        if said is not None:
            log(f"голосовая команда: {cmd} → {said[:80]}")
            A.record(A.CFG["owner"], cmd)
            A.record(A.CFG["name"], said)
            speak(said)
            ears.drain()
            if not CFG.get("conversation", True):   # 03.12: без «Альтрон» больше не слушаем
                return
            cmd = None
            continue
        if DICTATE.search(cmd) and len(cmd.split()) <= 4:   # «Альтрон, диктовка» — речь печатается в окно
            dictate(ears, lang)
            return
        if ENROLL.search(cmd):           # «Альтрон, запомни мой голос» — хозяин сам записывает образец
            import voice_id
            ears.drain()
            speak(voice_id.enroll_voice(speak, lambda to: (ears.drain(), ears.phrase(timeout=to))[1], log))
            return
        LAST_REPLY[0] = ""
        STOPPED[0] = False
        cmd = answer_listening(ears, cmd, lang)
        ears.drain()
        if STOPPED[0] and cmd is None and CFG.get("stop_ends_talk", True):
            # 03.12: после «стоп» слух держал окно разговора и брал чужую речь рядом за команду
            # (16:50: «Альтрон, стоп» → следующая фраза хозяина к другому человеку ушла в мозг). Теперь — тишина.
            A.STATE.pop("pending", None)
            log("стоп: разговор закрыт, жду «Альтрон»")
            return
        if cmd == "":                    # перебили голым «Альтрон» — откликнуться и слушать команду
            if not VO.say_now(VC.pick("wake"), CFG):
                speak("Слушаю, сэр.")
            ears.drain()
            cmd = None
            continue
        if cmd is None and not A.STATE.get("pending"):
            if not CFG.get("conversation", True):
                return
            VO.earcon("more")


DICTATE = re.compile(r"\b(диктовк\w*|диктуй|продиктую|под диктовку|режим диктовки|печатай за мной|пиши за мной)\b", re.I)
DICT_END = re.compile(r"^(конец диктовки|хватит|стоп|всё|все|закончи\w*|отмена|stop)[\s.!]*$", re.I)
FILLERS = re.compile(r"(?<!\w)(э+|э-э|м+|ну+|как бы|типа|короче|это самое|значит)(?!\w)[,]?\s*", re.I)
VOICE_PUNCT = [(r"\s*\bзапятая\b", ","), (r"\s*\bточка\b", "."), (r"\s*\bвопросительный знак\b", "?"),
               (r"\s*\bвосклицательный знак\b", "!"), (r"\s*\b(новая строка|с новой строки|абзац)\b\s*", "\n")]


def clean_dictation(text: str) -> str:
    """Убрать «э», «ну», «как бы»; «запятая/точка/новая строка» — знаками."""
    t = FILLERS.sub("", text).strip()
    for a, b in VOICE_PUNCT:
        t = re.sub(a, b, t, flags=re.I)
    t = re.sub(r"\s{2,}", " ", t).strip()
    return (t[:1].upper() + t[1:]) if t else t


def _paste(text: str) -> bool:
    """Вставить текст в активное окно (буфер обмена + ⌘V), старый буфер вернуть."""
    if os.environ.get("ALTRON_SELFTEST"):
        return True
    try:
        old = subprocess.run(["pbpaste"], capture_output=True, timeout=2).stdout
        subprocess.run(["pbcopy"], input=text.encode(), timeout=2)
        r = subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "v" using command down'],
                           capture_output=True, timeout=4)
        time.sleep(0.3)
        subprocess.run(["pbcopy"], input=old, timeout=2)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def dictate(ears: Ears, lang: str | None) -> None:
    """Режим диктовки: каждая фраза — точным распознаванием в активное окно. «Конец диктовки» / 20 с тишины — выход."""
    if not VO.say_now(VC.pick("dictate"), CFG):
        speak("Диктуйте.")
    ears.drain()
    log("диктовка: начало")
    n = 0
    while True:
        audio = ears.phrase(timeout=CFG.get("dictate_idle", 20), max_secs=25)
        if audio is None or not len(audio):
            break
        r = ASR.recognize(audio, CFG, hint=lang, command=True)
        if r.get("text") and not r.get("need"):
            r2, how = ASR._precise(audio, r.get("lang") if r.get("lang") in ("ru", "uz") else "ru", CFG)
            r = r2 or r
        text = (r.get("text") or "").strip()
        if not text or stranger(audio):
            continue
        if DICT_END.match(text.lower().strip()):
            break
        out = VX.personal_fix(clean_dictation(text))
        if CFG.get("dictate_grammar", True):
            out = VX.grammar(out, _ask)
        if out and _paste(out + ("" if out.endswith("\n") else " ")):
            n += 1
            A.log("dictate", chars=len(out))
            VX.save_dictation(out, audio if CFG.get("dictate_keep_audio", False) else None)
    log(f"диктовка: конец ({n} фраз)")
    VO.earcon("bye")


MISSED = A.ROOT / "cache" / "missed_speech.jsonl"


def speak_quiet(text: str, urgent: bool = False, max_wait: float | None = None, priority: str = "normal") -> None:
    """Планировщик речи. priority: urgent — сразу (и без перебивания); normal — дождаться тишины (не занят,
    ~4 с без речи, до 10 мин); low — до 30 мин и не ночью (иначе в очередь). Перед несрочным — предзвук.
    Микрофон выключен — в очередь cache/missed_speech.jsonl, при включении — «пока вас не было…»."""
    if urgent:
        priority = "urgent"
    import mic
    if priority != "urgent" and not mic.is_on() and CFG.get("missed_queue", True):
        _queue_missed(text)
        return
    if priority == "urgent" or not CFG.get("speak_priority", True):
        A.STATE["no_barge"] = priority == "urgent" and CFG.get("urgent_no_barge", True)
        try:
            speak(text)
        finally:
            A.STATE.pop("no_barge", None)
        return
    h = time.localtime().tm_hour
    if priority == "low" and (h >= 23 or h < 7):
        _queue_missed(text)
        return
    t0, quiet = time.time(), CFG.get("quiet_secs", 4.0)
    limit = max_wait if max_wait is not None else CFG.get("quiet_max_wait", 1800 if priority == "low" else 600)
    while time.time() - t0 < limit:
        e = EARS[0]
        if not A.STATE.get("busy") and not A.STATE.get("talking") and \
                (e is None or time.time() - e.heard_t > quiet):
            break
        time.sleep(0.5)
    else:
        A.log("speak_quiet_timeout", chars=len(text))
        if priority == "low":
            _queue_missed(text)
            return
    if CFG.get("notice_tone", True):
        VO.earcon("notice")
        time.sleep(0.35)
    speak(text)


def _queue_missed(text: str) -> None:
    import json
    try:
        with MISSED.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "text": text}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def missed_summary() -> str:
    """Что накопилось, пока микрофон был выключен (и забыть очередь)."""
    import json
    try:
        items = [json.loads(x) for x in MISSED.read_text(encoding="utf-8").splitlines() if x.strip()]
        MISSED.unlink()
    except (OSError, ValueError):
        return ""
    if not items:
        return ""
    if len(items) == 1:
        return "Пока вас не было: " + items[0]["text"]
    return f"Пока вас не было, {len(items)} сообщений. " + " ".join(i["text"] for i in items[-3:])[:600]


def save_debug(audio: np.ndarray, ears: "Ears", tag: str) -> None:
    """Отладочная запись команды: 5 с до фразы (кольцевой буфер) + сама фраза, не больше 60 файлов."""
    if not CFG.get("debug_audio", True) or os.environ.get("ALTRON_SELFTEST"):
        return
    try:
        d = A.ROOT / "cache" / "debug_audio"
        d.mkdir(parents=True, exist_ok=True)
        files = sorted(d.glob("*.wav"))
        for old in files[:max(0, len(files) - 59)]:
            old.unlink()
        pre = np.concatenate(list(ears.ring)[: max(0, len(ears.ring) - int(len(audio) / FRAME))] or [np.zeros(1)])
        VX.save_wav16(d / f"{time.strftime('%Y%m%d-%H%M%S')}-{tag}.wav", np.concatenate([pre[-SR * 5:], audio]))
    except (OSError, ValueError):
        pass


CORPUS = A.ROOT / "cache" / "wake_corpus"


def save_false_wake(audio: np.ndarray, why: str) -> None:
    """WAV ложных «Альтрон» — корпус для будущей модели wake-слова (не больше 300 файлов)."""
    if not CFG.get("wake_corpus", True) or os.environ.get("ALTRON_SELFTEST"):
        return
    try:
        import wave
        CORPUS.mkdir(parents=True, exist_ok=True)
        files = sorted(CORPUS.glob("*.wav"))
        for old in files[:max(0, len(files) - 299)]:
            old.unlink()
        with wave.open(str(CORPUS / f"{time.strftime('%Y%m%d-%H%M%S')}-{why}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    except OSError:
        pass


VOCAB_WORDS = {w.lower() for w in re.findall(r"[^\W\d_]+", ASR.VOCAB)} | {"salom", "salam", "privet", "hello", "hey"}


def wake_ack(only_wake: bool) -> None:
    """«я услышал» — как Jarvis: на голое «Альтрон» сразу «Да, хозяин?», с командой — короткий звук."""
    if only_wake and CFG.get("greet_daily", True) and VX.first_today(CFG):   # первое «Альтрон» за день
        speak(VX.greeting())
        return
    if not (only_wake and CFG.get("ack", True) and VO.say_now(VC.pick("wake"), CFG)):
        VO.earcon("wake")


PARTICLES = {"и", "а", "ну", "эй", "о", "ой", "так", "да", "вот", "слушай", "hey", "эх"}
INFLECTED = re.compile(r"(у|а|е|ом|ой|ым|ов\w+)$", re.I)


def addressed(src: str, m: re.Match) -> str:
    """Почему «Альтрон» во фразе — не зов ('' — зов): «про Альтрона», «Альтрону сказал» (падеж),
    «вчера Альтрон сломался» (слова перед именем без запятой и без запятой после — рассказ)."""
    word = m.group(0).lower()
    base = re.match(r"(альтрон|алтрон|ультрон|альтран|олтрон|altron|altran|ultron|oltron)", word)
    if base and INFLECTED.search(word[len(base.group(0)):] or "") and len(word) > len(base.group(0)):
        return "inflected"
    before = src[:m.start()].strip()
    after = src[m.end():m.end() + 2]
    if before and before.lower().strip(" ,.!?") not in PARTICLES and not re.search(r"[,.!?—-]$", before) and not re.match(r"\s*[,.!?—-]", after) \
            and not GREET.match(before + " ") and len(src[m.end():].split()) >= 1:
        return "narrative"
    # 03.12 wake: «А альтрон сегодня дорожает» (стенд: «Алтын…» чужим голосом) — частица без запятой, после имени
    # ни запятой, ни паузы, дальше не просьба и не вопрос — это рассказ, а не зов. «А, Альтрон, открой…» — зов.
    rest = src[m.end():].strip()
    if before and not re.search(r"[,.!?—-]$", before) and not re.match(r"[,.!?—-]", after.strip()[:1] or ",") \
            and len(rest.split()) >= 2 and not GZ.commandish(rest):
        return "narrative"
    return ""


def wake_check(audio: np.ndarray, r: dict, ack=None) -> tuple[str, str, str, dict, str]:
    """Решение «ко мне обратились?» по распознанной фразе — один путь для живого слуха и стенда
    (tools/wake_bench.py). Возвращает (verdict, text, lang, r, rest):
    verdict = "wake" | "junk" (позвали, но не расслышал) | причина отказа ("" — нет «Альтрон»)."""
    text = r["text"]
    if not text:
        return "", "", r.get("lang"), r, ""
    m, src = WAKE.search(text), text
    if not m and WAKE.search(r.get("fast_text", "")):
        src = r["fast_text"]
        m = WAKE.search(src)
    if not m and CFG.get("wake_recheck", True):
        # «Атом», «Awesome», «Altyazı» вместо быстрого «Альтрон» — перепроверить с подсказкой «Альтрон.»
        ft = r.get("fast_text") or text
        if ASR.wake_like(text) and not ASR.wake_like(ft):
            ft = text                  # small по-английски «Awesome!», по-русски «Отам!»
        # 03.12: короткая чужая фраза («I'm sorry», «¡Gran!», «開設置好») больше НЕ перепроверяется с подсказкой —
        # подсказка «Альтрон.» сама рождала «Альтрон.» из шума: 7 ложных пробуждений за 03.12, хозяин: «ответил сам».
        if ASR.wake_like(ft) or (CFG.get("wake_recheck_foreign", False)
                                 and not re.search(r"[а-яё]", ft, re.I) and len(audio) / SR <= 2.0):
            r2 = ASR.wake_recheck(audio, biased=True)
            m2 = WAKE.search(r2["text"])
            if m2 and len(r2["text"][:m2.start()].split()) <= 1 and r2["lp"] >= CFG.get("wake_recheck_lp", -0.5):
                A.log("wake_rescued", heard=r2["text"][:200], fast=ft[:120], lp=r2["lp"])
                r = {**r, **r2, "lang": "ru", "fast_text": r2["text"], "need": "", "steps": r.get("steps", "") + "+recheck"}
                text = src = r2["text"]
                m = m2
            elif len(audio) / SR <= 1.3 and len(GREET.sub("", ft.strip(" ,.!?—-")).split()) <= 1 and ASR.wake_like(ft):
                # одно короткое слово «Отам!» / «Атом!» само по себе — почти всегда зовут Альтрона:
                # откликнуться «Да, хозяин?» (команда всё равно спрашивается отдельно)
                A.log("wake_rescued", heard=ft[:120], why="short")
                text = src = "Альтрон"
                m = WAKE.search(src)
            elif CFG.get("wake_atam", True) and ATAM.match(ft) and len(audio) / SR <= 3.5:
                # 04.12 night: быстрое «Альтрон» Whisper (даже turbo с подсказкой) пишет «А там» — стенд 42/48.
                # «А там.» / «А там, привет!» коротко — зов; «А там поставь таймер…» — зов, если дальше
                # глагол-команда. «А там уже никого нет», «а там какая погода?» — обычная речь, не трогаем.
                rest0 = GREET.sub("", ATAM.sub("", ft, 1).strip(" ,.!?—-…")).strip(" ,.!?—-…")
                if (not rest0 and len(audio) / SR <= 1.7) or (rest0 and ATAM_CMD.match(rest0)):
                    A.log("wake_rescued", heard=ft[:120], why="atam")
                    text = src = ("Альтрон, " + rest0) if rest0 else "Альтрон"
                    m = WAKE.search(src)
    # Обращение — только если «Альтрон» в начале фразы (первые ~4 слова).
    if m and CFG.get("wake_addressed_check", True):
        why = addressed(src, m)
        if why:
            A.log("wake_ignored", heard=text[:200], why=why)
            return why, text, r.get("lang"), r, ""
    vocative = False
    if m and len(src[:m.start()].split()) > 3 and len(src[m.end():].strip(" ,.!?—-").split()) <= 1 \
            and len(src.split()) <= CFG.get("wake_vocative_words", 10) and re.search(r"[,—-]\s*$", src[:m.start()]):
        vocative = True                    # «открой ютуб, Альтрон» — имя в конце после запятой: это обращение
        A.log("wake_vocative", heard=text[:120])
    if not m or (len(src[:m.start()].split()) > 3 and not vocative):
        if m:
            A.log("wake_ignored", heard=text[:200])
        return ("far" if m else ""), text, r.get("lang"), r, ""
    if CFG.get("wake_pause_min", 0) and not vocative and len(src[m.end():].split()) >= 2 \
            and not VT.has_pause(audio, CFG["wake_pause_min"]):
        A.log("wake_ignored", heard=text[:200], why="no_pause")   # «Альтрон сделал…» без паузы — рассказ, а не зов
        return "no_pause", text, r.get("lang"), r, ""
    if stranger(audio):
        return "stranger", text, r.get("lang"), r, ""
    only_wake = len(GREET.sub("", src[m.end():].strip(" ,.!?—-")).strip(" ,.!?—-")) < 3
    # «хозяин, Альтрон» — начало подсказки Whisper: хозяин сам себя по имени не зовёт — это шум
    echo = (not only_wake and ASR.prompt_echo(src)) or (OWN.call() and re.search(re.escape(OWN.call()), src[:m.start()], re.I))
    low = only_wake and (r.get("lp") or 0) < CFG.get("wake_min_lp", -1.1)   # «Альтрон,» из шума?
    if (echo or low) and only_wake:
        # Голое «Альтрон» под подозрением (низкая уверенность или «хозяин, Альтрон» из подсказки):
        # переслушать БЕЗ подсказки. Слышно «альтрон/атом/альтерн…» — это человек, а не шум.
        # (01.12 10:18: «хозяин, Альтрон,» 5 раз за минуту — похоже, хозяин звал, а Альтрон молчал.)
        r0 = ASR.wake_recheck(audio, biased=False)
        if r0["text"] and (WAKE.search(r0["text"]) or ASR.wake_like(r0["text"])) and len(r0["text"].split()) <= 3:
            A.log("wake_rescued", heard=text[:200], plain=r0["text"][:80], lp=r.get("lp"), why="echo" if echo else "lp")
            echo = low = False
            text = src = src[m.start():]
            m = WAKE.search(src)
    if echo:
        A.log("wake_ignored", heard=text[:200], why="prompt_echo")
        return "prompt_echo", text, r.get("lang"), r, ""
    if low:
        A.log("wake_ignored", heard=text[:200], lp=r.get("lp"))
        return "low_lp", text, r.get("lang"), r, ""
    if only_wake and len(audio) / SR > CFG.get("wake_name_only_max_s", 4.0):
        # 03.12 23:26: из 12 с речи/шума вышло только «Альтрон, Альтрон,» — Whisper дописал имя из подсказки.
        # Настоящий зов «Альтрон» — 1–2 с. Длинный звук с одним лишь именем верим, только если без подсказки слышно имя.
        r0 = ASR.wake_recheck(audio, biased=False)
        if not (r0["text"] and (WAKE.search(r0["text"]) or ASR.wake_like(r0["text"]))):
            A.log("wake_ignored", heard=text[:200], plain=(r0["text"] or "")[:80],
                  sec=round(len(audio) / SR, 1), why="name_only_long")
            log(f"молчу: только имя в длинном звуке ({len(audio) / SR:.0f} с), без подсказки не слышно: {(r0['text'] or '')[:60]}")
            return "name_only_long", text, r.get("lang"), r, ""
    if ack:
        ack(only_wake)
    lang = r["lang"]
    if src is not text:               # большая модель «потеряла» обращение — верим быстрой
        text, lang = src, "ru" if lang not in ("ru", "uz") else lang
    if r.get("need") and len(audio) / SR >= 1.2:    # узбекский/неуверенно — точнее (облако → turbo)
        r = ASR.refine(audio, r, CFG)
        if r["text"]:
            fine = r["text"]
            if not WAKE.search(fine):          # облако пишет «Альтрон» по-своему («Altran») — заменить
                w = fine.split(None, 1)
                if len(w) > 1 and not re.match(r"^(al|ал|ол|ul|ул|ol|эл|el)", w[0], re.I) and len(w[0]) <= 3 \
                        and re.match(r"^\W*(al|ал|ол|ul|ул|ol|эл|el)", w[1], re.I):     # «Э, Альфа, …» = «Эй, Альтрон»
                    w = (w[0] + " " + w[1]).split(None, 1)[1].split(None, 1) if " " in w[1] else [w[1], ""]
                if len(w) > 1 and not re.match(r"^(al|ал|ол|ul|ул|ol|эл|el)", w[0], re.I) \
                        and WAKE.match(src.lstrip(" ,.!?—-")) \
                        and (re.fullmatch(r"\W*\d[\d\W]*", w[0]) or ASR.wake_like(w[0])):
                    # 04.12 night: облако на узбекском «Altron» пишет «610, Bugun obhava kanday?» —
                    # быстрая модель слышала «Альтрон» первым словом, а вместо имени цифры/«Атом»: верим быстрой
                    A.log("wake_rescued", heard=fine[:120], fast=src[:80], why="precise_digits")
                    w = ["Альтрон", w[1]]
                if not (len(w) > 1 and re.match(r"^(al|ал|ол|ul|ул|ol|эл|el|альтрон)", w[0], re.I)):
                    # Точная модель «Альтрон» не слышит — его выдумал маленький Whisper из подсказки
                    # (30.11 19:58–20:33: узбекская речь за едой → «Альтрон, Mahalami taşı…» → ответы сами по себе)
                    A.log("wake_ignored", heard=fine[:200], fast=src[:120], why="precise_no_wake")
                    log(f"ложный «Альтрон» (точная модель не слышит): {fine[:80]}")
                    return "precise_no_wake", fine, r["lang"], r, ""
                fine = "Альтрон, " + w[1]
            text, lang = fine, r["lang"]
        if r.get("junk"):                   # бессмыслица — коротко переспросить, без долгого ответа мозга
            A.log("junk", heard=r["text"][:200], lp=r.get("lp"), steps=r.get("steps"))
            log(f"не расслышал: {r['text']}  [{r.get('lp')}, {r.get('steps')}]")
            if foreign(r["text"], r.get("lang")):      # это не хозяин, а видео/шум — молчать
                return "junk_foreign", text, lang, r, ""
            return "junk", text, lang, r, ""
    m2 = WAKE.search(text)
    if m2 and CFG.get("wake_first", True):
        pre = GREET.sub("", text[:m2.start()].strip(" ,.!?—-")).strip(" ,.!?—-")
        if len(pre.split()) > 1:             # 03.12: имя только в начале фразы, как у Джарвиса
            A.log("wake_ignored", heard=text[:200], why="name_not_first")
            log(f"не отвечаю: имя не в начале: {text[:80]}")
            return "name_not_first", text, r.get("lang"), r, ""
    if m2 and SALOM.match(text[m2.end():]):     # 04.12 night: «Altron, salom» → «Альтрон, Салон» — это привет
        text = text[:m2.end()] + ", салом"
    rest = (text[:m2.start()] + " " + text[m2.end():]) if m2 else text
    rest = rest.strip(" ,.!?—-") if VX.R["morning"].match(rest.strip(" ,.!?—-")) else \
        GREET.sub("", rest.strip(" ,.!?—-")).strip(" ,.!?—-")
    # «Альтрон, I'm sorry…» — ни одной русской буквы: видео/шум. Но «Альтрон, YouTube!» / «Altron, salom» —
    # это хозяин: бренды из словаря и одно слово не считаем (стенд 01.12: 2 пропуска из-за этого).
    latin = [w for w in re.findall(r"[^\W\d_]+", rest) if w.lower() not in VOCAB_WORDS]
    ft = r.get("fast_text", "")
    mf = WAKE.search(ft)
    if len(rest) >= 3 and foreign(rest, lang) and len(latin) >= 2 and len(latin) <= 3 and mf \
            and mf.start() <= 4 and re.search(r"[а-яё]{3}", ft[mf.end():], re.I) and lang != "uz":
        # 04.12 night: «Эй, Альтрон, ты тут?» тихо — turbo «Альтрон, Ante, Tut.», а быстрая модель
        # слышала по-русски «Альтрон татут» — это хозяин, не видео: берём русский вариант
        A.log("wake_rescued", heard=text[:120], fast=ft[:80], why="latin_refine")
        text, lang = ft, "ru"
        rest = ft[mf.end():].strip(" ,.!?—-")
        latin = []
    if len(rest) >= 3 and foreign(rest, lang) and len(latin) >= 2:
        A.log("wake_ignored", heard=text[:200], why="foreign")
        log(f"пропустил «{text[:80]}»: после «Альтрон» не по-русски (видео/шум)")
        return "foreign", text, lang, r, ""
    return "wake", text, lang, r, rest


def name_first(r: dict) -> bool:
    """Быстрая модель слышала «Альтрон» первым словом (перед ним разве что «эй/привет»), фраза короткая, не видео."""
    ft = r.get("fast_text") or ""
    m = WAKE.search(ft)
    if not m or GREET.sub("", ft[:m.start()].strip(" ,.!?—-")).strip(" ,.!?—-"):
        return False
    return len(ft.split()) <= 8 and not foreign(ft[m.end():], "ru") or len(ft[m.end():].strip(" ,.!?—-")) < 3


def listen_mode() -> str:
    """wake (по имени) | always (без имени, на время) | ptt (только кнопка)."""
    m = CFG.get("listen_mode", "wake")
    if m == "always" and time.time() > CFG.get("listen_mode_until", 0):
        VX.set_pref(CFG, listen_mode="wake")
        return "wake"
    return m


HUD_FLAG = A.ROOT / "cache" / "hud_listening.flag"
OWNER_FILE = A.ROOT / "cache" / "listening.owner"


def hud_listening() -> bool:
    """Окно (вкладка HUD) само слушает микрофон — флаг свежее 10 с: не отвечать дважды."""
    try:
        return time.time() - HUD_FLAG.stat().st_mtime < 10
    except FileNotFoundError:
        return False


def heartbeat_owner() -> None:
    """Кто сейчас слушает микрофон: окно читает cache/listening.owner и не включает свой микрофон."""
    while True:
        try:
            OWNER_FILE.write_text(f"native {os.getpid()} {time.time():.0f}")
        except OSError:
            pass
        time.sleep(5)


OVERLAY_Q: queue.Queue = queue.Queue()


def overlay_watch(ears: "Ears") -> None:
    """Исправленная в оверлее фраза → как сказанная команда (через push-to-talk-сигнал)."""
    import voice_overlay
    while True:
        time.sleep(0.5)
        t = voice_overlay.take_command()
        if t:
            OVERLAY_Q.put(t)
            ears.ptt_mode = "overlay"
            ears.ptt.set()


def startup_probe() -> None:
    """Пробный замер при старте: распознавание 1 с тишины и первый звук голоса (кэш «Секунду.»)."""
    try:
        time.sleep(8)
        t0 = time.time()
        ASR.decode(np.zeros(SR, np.float32), CFG.get("asr_fast", ASR.FAST), "ru")
        asr = round(time.time() - t0, 2)
        import voice
        t1, first = time.time(), None
        for _b in voice.eleven_stream("Тест.", CFG, fast=True):
            first = round(time.time() - t1, 2)
            break
        A.log("startup_latency", asr=asr, tts_first=first)
        log(f"замер при старте: слух {asr} с, первый звук голоса {first} с")
    except Exception as e:  # noqa: BLE001
        A.log("startup_latency", error=str(e)[:100])


def main() -> None:
    import listen_tasks
    listen_tasks.graceful_exit(VO.AEC, log)
    GZ.install(sys.modules[__name__])        # камера внимания: после каждой фразы забрать числа и погасить камеру
    lock = open(A.ROOT / "cache" / "listen.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("Альтрон уже слушает (второй экземпляр не нужен).")
        return
    try:   # 03.12 release: погода родного города и курс — тёплые, голосом ответ без ожидания сети
        __import__("live_tools").warm()
    except Exception:  # noqa: BLE001
        pass
    import mic
    if not mic.is_on():                   # микрофон выключен кнопкой — вместо слуха приветствие без микрофона
        mic.become("greeter.py")
    log("загружаю слух…")
    VG.speak, VG.log = speak, log
    threading.Thread(target=ASR.warm, args=(CFG,), daemon=True).start()   # модели слуха — в фоне (decode ждёт lock)
    threading.Thread(target=VC.warm, args=(CFG,), daemon=True).start()   # мгновенные отклики — заранее
    threading.Thread(target=startup_probe, daemon=True).start()          # замер TTFA при старте
    threading.Thread(target=asr_watch, daemon=True).start()              # слух не готов — сказать человеку
    ears = Ears()
    EARS[0] = ears
    ears.start()
    log(f"детектор речи: {ears.vad.kind or 'нет (по громкости)'}")
    A.STATE["speak_quiet"] = speak_quiet     # heartbeat и др.: несрочное — когда в комнате тихо
    if CFG.get("mic_device_watch", True):
        threading.Thread(target=ears.device_watch, daemon=True).start()

    def ptt(src: str) -> None:            # push-to-talk: правый Option (зажать) или cache/ptt.flag
        A.log("ptt", src=src)
        if A.STATE.get("busy") and VO.ECHO.active():
            stop_speech()                 # говорит — нажатие = «стоп, слушай»
        ears.ptt_mode = "dictate" if src == "dictate" else ""
        ears.ptt.set()

    def hot_stop() -> None:               # Ctrl+Space — замолчать мгновенно
        if VO.ECHO.active() or A.STATE.get("busy"):
            A.log("hot_stop")
            stop_speech()
            VO.earcon("stop")
    if CFG.get("ptt", True):
        VT.Hotkey(ptt, hold=CFG.get("ptt_hold", 0.4), on_stop=hot_stop).start()
    if ears.ext.start():
        log(f"внешний детектор wake: {CFG.get('wake_cmd')}")
    threading.Thread(target=heartbeat_owner, daemon=True).start()
    if CFG.get("overlay"):
        import voice_overlay
        voice_overlay.start()
    threading.Thread(target=overlay_watch, args=(ears,), daemon=True).start()
    probe = np.concatenate([ears.q.get()[1] for _ in range(33)])
    level = float(np.sqrt(np.mean(probe ** 2)))
    log(f"микрофон: уровень фона {level:.5f}" + ("  (ТИШИНА: нет доступа к микрофону?)" if level < 1e-6 else ""))
    A.log("listen_start", mic_level=round(level, 6))
    import listen_tasks
    listen_tasks.start(speak, log)

    def mic_changed(on: bool) -> None:    # кнопка 🎙 / ◉ выключила микрофон — закрыть слух сразу
        if on:
            return
        stop_speech()
        log("микрофон выключен кнопкой")
        A.log("mic", on=False)
        VO.earcon("bye")
        time.sleep(0.3)
        VO.AEC.stop()
        lock.close()
        mic.become("greeter.py")
    mic.watch(mic_changed)
    if os.environ.pop("ALTRON_MIC_ON", ""):
        VO.earcon("more")                 # включили кнопкой — тихий «дзинь»: слушаю
    missed = missed_summary()
    if missed:
        threading.Thread(target=speak_quiet, args=(missed,), daemon=True).start()
    import morning
    import notify
    threading.Thread(target=morning.watch, args=(speak_quiet, lambda: A.STATE.get("busy")), daemon=True).start()
    threading.Thread(target=notify.watch, args=(speak_quiet, lambda: A.STATE.get("busy")), daemon=True).start()
    log("слушаю. Скажите: «Альтрон, …»")
    while True:
        if False and A.STATE.get("mic_silent") and not A.STATE.get("_silent_told"):   # теперь tell_mic_silent()
            A.STATE["_silent_told"] = True
            threading.Thread(target=speak_quiet, args=("Микрофон молчит уже 20 секунд. Проверьте, что он не "
                                                       "выключен и у Альтрона есть доступ.",), daemon=True).start()
        audio = ears.phrase(recog=_fast if CFG.get("turn_detect", True) else None)
        if not len(audio):                   # push-to-talk — как голое «Альтрон», без слова
            mode, ears.ptt_mode = getattr(ears, "ptt_mode", ""), ""
            ears.drain()
            if mode == "dictate":            # два коротких нажатия правого ⌥ — диктовка
                log("диктовка по клавише")
                dictate(ears, "ru")
            elif mode == "overlay" and not OVERLAY_Q.empty():   # правка в субтитрах + Enter
                t = OVERLAY_Q.get()
                log(f"из субтитров: {t}")
                converse(ears, t, "ru")
            else:
                log("push-to-talk")
                VO.earcon("wake")
                converse(ears, None, "ru")
            ears.drain()
            continue
        if hud_listening():                  # микрофон сейчас у окна (HUD) — нативный слух не отвечает
            continue
        try:
            r = ears.take(audio, lambda a: ASR.recognize(a, CFG))
        except Exception as e:  # noqa: BLE001 — critics Н1: модель не грузится — слух не падает, ждём asr_watch
            ASR.WARM_ERR[0] = ASR.WARM_ERR[0] or str(e)[:160]
            A.log("asr_error", error=str(e)[:200])
            continue
        text = r["text"]
        if not text:
            continue
        mode = listen_mode()
        if mode == "ptt":                    # «слушай только по кнопке» — имя не ловим
            continue
        if mode == "always" and not WAKE.search(text) and not plausible(r, ears, r.get("lang")) \
                and not foreign(text, r.get("lang")) and not stranger(audio):
            log(f"режим разговора: {text}")
            save_debug(audio, ears, "always")
            mark(ears, audio, r["secs"])
            converse(ears, GREET.sub("", text.strip(" ,.!?—-")).strip(" ,.!?—-") or None, r.get("lang"))
            ears.drain()
            continue
        try:
            verdict, text, lang, r, rest = wake_check(audio, r, wake_ack)
        except Exception as e:  # noqa: BLE001 — critics Н1: перепроверка упала (модель) — слух живёт дальше
            A.log("asr_error", error=str(e)[:200], where="wake_check")
            continue
        if verdict == "" and GZ.address(r, lambda: not plausible(r, ears, r.get("lang")) and not foreign(text, r.get("lang"))
                                        and not stranger(audio)):   # 03.12: смотрит на экран — обращение без «Альтрон»
            verdict, lang, rest = "wake", "ru", GREET.sub("", text.strip(" ,.!?—-")).strip(" ,.!?—-")
            VO.earcon("wake")
        if verdict in ("", "wake") and len(audio) / SR <= 3.0:   # своё слово активации: шаблоны (DTW)
            ws = VX.wake_score(audio)
            if ws is not None:
                A.log("wake_dtw", score=round(ws, 3), verdict=verdict or "none", heard=text[:60])
                thr = CFG.get("wake_dtw_rescue", 0)        # 0 — только метрика; ~0.9 — спасать по шаблону
                if verdict == "" and thr and ws < thr and not stranger(audio):
                    A.log("wake_rescued", heard=text[:120], why="dtw", score=round(ws, 3))
                    wake_ack(True)
                    verdict, rest, lang = "wake", "", "ru"
        if verdict == "junk" and CFG.get("junk_silent", True):
            # 03.12 хозяин: «как Джарвис — включается только когда зову». Невнятное «…Альтрон…» — молчать,
            # не переспрашивать (17:39: «Абисс, Санкто, Альтрон» → «Не расслышал, повтори»).
            # 03.12 wake: но если «Альтрон» ясно первым словом, а дальше неразборчиво (акцент, тихий микрофон) —
            # это зов: короткое «Да?» и ждём команду, как на голое «Альтрон».
            if CFG.get("junk_ask", True) and name_first(r):
                A.log("wake", heard=text[:200], lang=lang, why="junk_name_first", lp=r.get("lp"))
                log(f"имя услышал, дальше неразборчиво — переспрошу: {text[:60]}")
                wake_ack(True)
                converse(ears, None, lang if lang in ("ru", "uz") else "ru")
                ears.drain()
                continue
            log(f"молчу (невнятно): {text[:60]}")
            continue
        if verdict == "junk":                # бессмыслица после «Альтрон» — коротко переспросить
            if not VO.say_now(VC.pick("repeat_uz" if lang == "uz" else "repeat"), CFG):
                speak("Не расслышал, повтори.")
            converse(ears, None, lang)
            ears.drain()
            continue
        if verdict == "wake" and GZ.wake_block():
            # 03.12, просьба хозяина: имя + смотрит на MacBook — отвечать; назвал имя, глядя в сторону, — молчать
            # (16:39–16:51: фон и разговоры рядом будили Альтрона). Камера выключена/нет доступа — как раньше.
            A.log("wake_ignored", heard=text[:120], why="not_looking", gaze=GZ.verdict(), lp=r.get("lp"))
            log(f"не отвечаю: «Альтрон», но взгляд не на MacBook ({GZ.verdict()}): {text[:60]}")
            verdict = "not_looking"
        if verdict != "wake":
            if verdict in ("precise_no_wake", "foreign", "junk_foreign", "prompt_echo", "low_lp", "stranger"):
                save_false_wake(audio, verdict)
            if verdict in ("precise_no_wake", "foreign", "junk_foreign"):
                ears.drain()
            continue
        mark(ears, audio, r["secs"])
        save_debug(audio, ears, "wake")
        A.log("wake", heard=text[:200], lang=lang, asr=r["secs"], steps=r.get("steps"), lp=r.get("lp"))
        log(f"услышал: {text}  [{lang}, {r['secs']} с, {r.get('steps')}]")
        if STOP_WORDS.search(rest) and len(rest.split()) <= 3:
            stop_speech()
            log(f"стоп: {text}")
            continue
        converse(ears, rest if len(rest) >= 3 else None, lang)
        ears.drain()
        voice_hint()


if __name__ == "__main__":
    os.chdir(A.ROOT)
    # 04.12 night: 174 «exited 139» за 02.12 — SIGSEGV при ВЫХОДЕ: exit() → деструктор кэша libmlx
    # (CompileCache) лезет в уже остановленный Python (21 из 25 crash-отчётов). Выходим через os._exit —
    # без деструкторов C++; код выхода и трейсбек сохраняем (supervisor видит 0/1 как раньше).
    _code = 0
    try:
        main()
    except KeyboardInterrupt:
        pass
    except SystemExit as e:
        _code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except BaseException:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        _code = 1
    finally:
        try:
            import atexit
            atexit._run_exitfuncs()           # no_launch: закрыть открытые за собой программы — как при обычном выходе
        except Exception:  # noqa: BLE001
            pass
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:  # noqa: BLE001
            pass
        os._exit(_code)

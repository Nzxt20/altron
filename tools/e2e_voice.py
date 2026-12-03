"""Сквозной тест голосового цикла: wav «Альтрон, привет» → слух → мозг → голос → звук ответа (в файл).

Звук подаётся как живой микрофон: кадры 30 мс в реальном времени в listen.Ears (тот же путь, что у
настоящего микрофона, без правки listen.py). Ответ перехватывается: sounddevice.OutputStream/play
подменены — звук пишется в cache/e2e_voice/out/*.wav, в динамики ничего не идёт. Руки — tools/sandbox.py
(ALTRON_SELFTEST=1, Мак не меняется, memory/cache/config откатываются). Мозг и облачный голос — настоящие.

  venv/bin/python tools/e2e_voice.py                 # полный: 22 с «Альтрон» + 10 без, режимы key и nokey
  venv/bin/python tools/e2e_voice.py --quick         # 6 + 3, только key (~1,5 мин)
  venv/bin/python tools/e2e_voice.py --modes=nokey   # только «без ключа ElevenLabs» (как свежая установка)
  venv/bin/python tools/e2e_voice.py --gen           # пересобрать wav (cache/e2e_voice/wav)
  --tag=до  — имя файла результата cache/e2e_voice/result-<tag>.json (сравнить «до/после»)
  --no-groq — без облачного слуха Groq (только Whisper на Маке)

Метрики: % услышано (позвал converse), % ложных (любой звук/отклик без имени), время от конца речи
в wav до первого звука (отклик «Да?»/ответ) и до первого слова ответа: медиана и p90; шаги слух/мозг/голос.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

os.environ["ALTRON_SELFTEST"] = "1"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "tools"))
os.chdir(ROOT)

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

SET = json.loads((ROOT / "tests" / "e2e" / "phrases.json").read_text())
DIR = ROOT / "cache" / "e2e_voice"
WAV, OUT = DIR / "wav", DIR / "out"
SR = 16000
ARGS = sys.argv[1:]


def opt(name: str, default: str = "") -> str:
    return next((a.split("=", 1)[1] for a in ARGS if a.startswith(f"--{name}=")), default)


# ---------- набор wav (системный say, офлайн) ----------
def gen(force: bool = False) -> None:
    import wake_bench as WB
    rng = np.random.default_rng(5)
    WAV.mkdir(parents=True, exist_ok=True)
    for kind in ("pos", "neg"):
        for c in SET[kind]:
            p = WAV / f"{c['id']}.wav"
            if p.exists() and not force:
                continue
            mic = c["mic"]
            a = WB.say_tts(c["text"], c["voice"], c["rate"], c["pitch"], mic)
            a = WB.level(a, 0.015) if mic == "quiet" else WB.mic_level(a, mic, rng)
            sf.write(p, np.clip(a, -1, 1).astype(np.float32), SR)
    (WB.DIR / "tmp.aiff").unlink(missing_ok=True)


def speech_end(a: np.ndarray) -> float:
    """Секунда, где в wav кончилась речь (последний кадр громче 10 % пика)."""
    f = 480
    r = np.array([np.sqrt(np.mean(a[i:i + f] ** 2)) for i in range(0, len(a) - f, f)])
    idx = np.where(r > max(r.max() * 0.1, 1e-4))[0]
    return float((idx[-1] + 1) * f / SR) if len(idx) else len(a) / SR


# ---------- «микрофон»: кадры в реальном времени ----------
class Mic(threading.Thread):
    def __init__(self, ears, L) -> None:
        super().__init__(daemon=True)
        self.ears, self.L = ears, L
        self.clip: np.ndarray | None = None
        self.pos = 0
        self.t_clip = 0.0
        self.lock = threading.Lock()
        self.rng = np.random.default_rng(1)
        self.floor = 0.002

    def play(self, a: np.ndarray, floor: float) -> float:
        with self.lock:
            self.floor, self.clip, self.pos = floor, a, 0
            self.t_clip = 0.0
        while not self.t_clip:
            time.sleep(0.005)
        return self.t_clip

    def run(self) -> None:
        F = self.L.FRAME
        nxt = time.time()
        while True:
            now = time.time()
            if now < nxt:
                time.sleep(nxt - now)
            t = time.time()
            fr = self.rng.normal(0, self.floor, F).astype(np.float32)
            with self.lock:
                if self.clip is not None:
                    if self.pos == 0:
                        self.t_clip = t
                    seg = self.clip[self.pos:self.pos + F]
                    fr[:len(seg)] += seg
                    self.pos += F
                    if self.pos >= len(self.clip):
                        self.clip = None
            self.ears.q.put((t, fr))
            nxt += F / SR


# ---------- перехват звука ответа ----------
EV: list[tuple[float, str]] = []      # (время, что прозвучало)
AUD: list[np.ndarray] = []
TAG = [""]
MARK: dict = {}


class FakeOut:
    latency = 0.0

    def __init__(self, *a, **kw) -> None:
        pass

    def start(self) -> None: ...
    def stop(self) -> None: ...
    def close(self) -> None: ...

    def write(self, s) -> None:
        s = np.asarray(s, np.float32).reshape(-1)
        AUD.append(s)
        if float(np.sqrt(np.mean(s ** 2))) > 1e-4:
            EV.append((time.time(), "speech"))


def hook(L, VO, VB) -> None:
    import sounddevice as sd
    sd.OutputStream = FakeOut
    sd.play = lambda a, *x, **k: None
    assert not VO.AEC.alive                  # эхоподавление не запущено: звук идёт через OutputStream

    def out(a) -> None:
        AUD.append(np.asarray(a, np.float32).reshape(-1))
        EV.append((time.time(), TAG[0] or "out"))
    VO._out = out
    for name in ("earcon", "say_now"):
        real = getattr(VO, name)

        def wrap(*a, _real=real, _n=name, **k):
            TAG[0] = "earcon" if _n == "earcon" else "ack"
            try:
                return _real(*a, **k)
            finally:
                TAG[0] = ""
        setattr(VO, name, wrap)
    real_say = VO.Session.say

    def say(self, text):
        MARK.setdefault("text", time.time())
        MARK.setdefault("reply", "")
        MARK["reply"] += text + " "
        return real_say(self, text)
    VO.Session.say = say
    real_conv = L.converse

    def conv(ears, cmd, lang):
        MARK["heard"] = time.time()
        MARK["cmd"] = cmd
        return real_conv(ears, cmd, lang)
    L.converse = conv


def nokey(on: bool) -> None:
    """Режим «без ключа ElevenLabs»: файла ключа как будто нет и кэш готовых фраз пуст (как свежая установка)."""
    import voice_cache
    if not hasattr(nokey, "real"):
        nokey.real = (Path.exists, voice_cache.get)          # type: ignore[attr-defined]
    rex, rget = nokey.real                                   # type: ignore[attr-defined]
    if on:
        Path.exists = lambda self, *a, **k: False if self.name == "elevenlabs.key" else rex(self, *a, **k)
        voice_cache.get = lambda *a, **k: None
    else:
        Path.exists, voice_cache.get = rex, rget


# ---------- главный цикл слуха (как listen.main, без камеры/ptt/always) ----------
def handle(L, ears, audio) -> None:
    import voice_asr as ASR
    r = ears.take(audio, lambda x: ASR.recognize(x, L.CFG))
    if not r.get("text"):
        return
    MARK.setdefault("asr", []).append(r["text"][:80])
    verdict, text, lang, r, rest = L.wake_check(audio, r, L.wake_ack)
    MARK["verdict"] = verdict
    if verdict == "junk" and L.CFG.get("junk_silent", True):
        if L.CFG.get("junk_ask", True) and L.name_first(r):
            L.wake_ack(True)
            L.converse(ears, None, lang if lang in ("ru", "uz") else "ru")
        return
    if verdict == "junk":
        if not L.VO.say_now(L.VC.pick("repeat"), L.CFG):
            L.speak("Не расслышал, повтори.")
        L.converse(ears, None, lang)
        return
    if verdict != "wake":
        return
    L.mark(ears, audio, r["secs"])
    L.converse(ears, rest if len(rest) >= 3 else None, lang)


def run_case(L, ears, mic, case: dict, kind: str, mode: str) -> dict:
    import voice_out as VO
    a = sf.read(WAV / f"{case['id']}.wav", dtype="float32")[0]
    t_wait = time.time()
    while VO.ECHO.active() and time.time() - t_wait < 15:
        time.sleep(0.05)
    time.sleep(0.4)
    ears.drain()
    EV.clear(); AUD.clear(); MARK.clear()
    floor = 0.0005 if case["mic"] == "tiny" else 0.002
    t0 = mic.play(a, floor)
    t_end = t0 + speech_end(a)
    deadline = t0 + len(a) / SR + 3.0
    while time.time() < deadline and "heard" not in MARK:
        audio = ears.phrase(timeout=0.5, recog=L._fast)
        if audio is None or not len(audio):
            continue
        handle(L, ears, audio)
    ev = [e for e in EV if e[0] >= t0]
    first = next((t for t, k in ev if k in ("ack", "speech")), None)
    speech = next((t for t, k in ev if k == "speech"), None)
    rd = lambda x: round(x, 2) if x is not None else None  # noqa: E731
    row = {"id": case["id"], "kind": kind, "mode": mode, "mic": case["mic"], "voice": case["voice"],
           "heard": "heard" in MARK, "sound": bool(ev), "asr": MARK.get("asr", []), "verdict": MARK.get("verdict"),
           "cmd": MARK.get("cmd"), "reply": MARK.get("reply", "").strip()[:160],
           "first": rd(first - t_end) if first else None, "answer": rd(speech - t_end) if speech else None,
           "hear": rd(MARK["heard"] - t_end) if "heard" in MARK else None,
           "brain": rd(MARK["text"] - MARK["heard"]) if "text" in MARK and "heard" in MARK else None,
           "voice_s": rd(speech - MARK["text"]) if speech and "text" in MARK else None,
           "kinds": sorted({k for _, k in ev})}
    if AUD:
        OUT.mkdir(parents=True, exist_ok=True)
        sf.write(OUT / f"{mode}-{case['id']}.wav", np.concatenate(AUD), VO.SR)
    return row


def q(xs: list, p: float):
    xs = [x for x in xs if x is not None]
    return round(float(np.percentile(xs, p)), 2) if xs else None


def summary(rows: list[dict]) -> dict:
    pos = [r for r in rows if r["kind"] == "pos"]
    neg = [r for r in rows if r["kind"] == "neg"]
    heard = [r for r in pos if r["heard"]]
    fa = [r for r in neg if r["heard"] or r["sound"]]
    return {"heard": f"{len(heard)}/{len(pos)}", "heard_pct": round(100 * len(heard) / max(1, len(pos))),
            "false": f"{len(fa)}/{len(neg)}", "false_pct": round(100 * len(fa) / max(1, len(neg))),
            "answered": sum(r["answer"] is not None for r in heard),
            "first_med": q([r["first"] for r in heard], 50), "first_p90": q([r["first"] for r in heard], 90),
            "answer_med": q([r["answer"] for r in heard], 50), "answer_p90": q([r["answer"] for r in heard], 90),
            "hear_med": q([r["hear"] for r in heard], 50), "brain_med": q([r["brain"] for r in heard], 50),
            "voice_med": q([r["voice_s"] for r in heard], 50)}


def main() -> int:
    if "--gen" in ARGS:
        gen(force=True)
        return 0
    gen()                                    # недостающие wav — до песочницы (say/ffmpeg настоящие)
    import sandbox as S
    S.USE_GROQ = "--no-groq" not in ARGS     # как живой голос: слух через Groq разрешён
    S.snapshot()
    A = S.install()
    import listen as L
    import voice_asr as ASR
    import voice_brain as VB
    import voice_out as VO
    L.log = lambda *a, **k: None
    L.CFG = dict(L.CFG, duck_music=False, greet_daily=False)
    if "--no-groq" in ARGS:
        L.CFG["asr_cloud"] = "off"
    hook(L, VO, VB)
    ASR.warm(L.CFG)
    try:
        VB.warm()
    except Exception:  # noqa: BLE001
        pass
    ears = L.Ears()
    ears.last = float("inf")                 # не открывать настоящий микрофон
    L.EARS[0] = ears
    mic = Mic(ears, L)
    mic.start()
    quick = "--quick" in ARGS
    modes = opt("modes", "key" if quick else "key,nokey").split(",")
    cases = [(k, c) for k in ("pos", "neg") for c in SET[k] if not quick or c["id"] in SET["quick"]]
    res: dict = {"t": time.strftime("%Y-%m-%d %H:%M"), "quick": quick, "modes": {}, "rows": [],
                 "load_start": round(os.getloadavg()[0], 1), "cpus": os.cpu_count()}
    try:
        run_case(L, ears, mic, SET["pos"][0], "pos", "warm")      # прогрев (не считается)
        for mode in modes:
            nokey(mode == "nokey")
            rows = []
            for kind, c in cases:
                r = run_case(L, ears, mic, c, kind, mode)
                rows.append(r)
                ok = r["heard"] == (kind == "pos") and (kind == "pos" or not r["sound"])
                print(f"{'OK ' if ok else 'BAD'} {mode:5} {c['id']:20} слух={r['hear']} мозг={r['brain']} "
                      f"голос={r['voice_s']} первый={r['first']} ответ={r['answer']} | {(r['asr'] or [''])[-1][:40]}"
                      f" → {r['reply'][:50]}", flush=True)
            res["modes"][mode] = summary(rows)
            res["modes"][mode]["load"] = round(os.getloadavg()[0], 1)
            res["rows"] += rows
        nokey(False)
    finally:
        changed = S.restore()
        res["sandbox_restored"] = len(changed)
    tag = opt("tag", "quick" if quick else "run")
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / f"result-{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for m, s in res["modes"].items():
        print(f"[{m}] услышал {s['heard']} ({s['heard_pct']}%), ложных {s['false']} ({s['false_pct']}%), "
              f"ответил {s['answered']}; первый звук мед {s['first_med']} p90 {s['first_p90']} с; "
              f"ответ мед {s['answer_med']} p90 {s['answer_p90']} с; шаги мед: слух {s['hear_med']}, "
              f"мозг {s['brain_med']}, голос {s['voice_med']}")
    if max(s["load"] for s in res["modes"].values()) > (os.cpu_count() or 8):
        print(f"⚠️ Мак загружен (load {max(s['load'] for s in res['modes'].values())} > {os.cpu_count()} ядер): "
              "время завышено, слух/ложные — честные. Повторить, когда Мак свободен.")
    print(f"→ {DIR / f'result-{tag}.json'}, звук ответов: {OUT}")
    sys.stdout.flush()
    os._exit(0)                              # без деструкторов libmlx (как listen.py)


if __name__ == "__main__":
    sys.exit(main())

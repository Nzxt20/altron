"""Замер голосовой цепочки по этапам, N вызовов подряд — те же функции, что у живого слуха.

venv/bin/python tools/voice_bench.py [N] [--asr] [--sound] [--groq]
 • конец фразы = момент вызова listen.answer() (VAD-хвост фиксирован: TAIL 16×30 мс ≈ 0,5 с — прибавляется);
 • --asr: перед каждым вызовом распознаёт тестовый wav (синтез «Альтрон, <вопрос>») тем же ASR.recognize;
 • без --sound звук не идёт в колонки: запись в карту подменена ожиданием той же длины;
 • без --groq модели Groq помечены занятыми (правило: Groq — только для живых запросов);
 • диалог пишется во временную папку, факты в память не сохраняются (но фоновое выучивание запускается).
Итог: таблица по этапам + cache/voice_bench-<время>.json.
"""
from __future__ import annotations

import functools
import json
import os
import resource
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
os.chdir(ROOT)
ARGS = sys.argv[1:]
N = int(next((a for a in ARGS if a.isdigit()), 12))

import numpy as np  # noqa: E402

import listen as L  # noqa: E402
A, VB, VO, ASR = L.A, L.VB, L.VO, L.ASR

A.DIALOGS = Path(tempfile.mkdtemp(prefix="vbench-"))
import brain  # noqa: E402
brain.add = lambda *a, **k: None
brain.add_fact = lambda *a, **k: None
if "--groq" not in ARGS:
    for _p, m, _x in VB.VOICE_MODELS:
        if _p == "groq":
            VB._busy_until[m] = time.time() + 3600

T: dict = {}            # этап → секунды (текущий вызов)


def timed(mod, name, key=None):
    f = getattr(mod, name)

    @functools.wraps(f)
    def w(*a, **k):
        t = time.time()
        try:
            return f(*a, **k)
        finally:
            T[key or name] = round(T.get(key or name, 0) + time.time() - t, 2)
    setattr(mod, name, w)


import agents  # noqa: E402
import live_tools  # noqa: E402
import router  # noqa: E402
import intents  # noqa: E402
timed(A, "record")
timed(A, "handle")
timed(router, "decide", "router")
timed(intents, "route", "intents")
timed(VB, "messages", "messages")
timed(brain, "search", "mem_search")
timed(live_tools, "gather", "live")
timed(agents, "pick", "agent_pick")
_stream = VB.stream


def stream(msgs, **k):
    T["prompt_chars"] = sum(len(m["content"]) for m in msgs)
    T["prompt_msgs"] = len(msgs)
    t = time.time()
    first = True
    for d in _stream(msgs, **k):
        if first:
            T["llm_first"] = round(time.time() - t, 2)
            first = False
        yield d
    T["llm_all"] = round(time.time() - t, 2)
    T["model"] = VB.LAST.get("model") or VB.LAST.get("provider")


VB.stream = stream
_synth = VO.synth_chunks


def synth(text, *a, **k):
    t = time.time()
    first = True
    for c in _synth(text, *a, **k):
        if first and "tts_first" not in T:
            T["tts_first"] = round(time.time() - t, 2)
        first = False
        yield c


VO.synth_chunks = synth
if "--sound" not in ARGS:
    VO.Session._open = lambda self: None

    def _write(self, s, first):
        if first and self.on_sound:
            self.on_sound()
        time.sleep(len(s) / VO.SR)
    VO.Session._write = _write
    VO.say_now = lambda *a, **k: False
    VO.earcon = lambda *a, **k: None

QS = os.environ["BENCH_QS"].split("|") if os.environ.get("BENCH_QS") else ["расскажи шутку", "тебе нравится на меня работать", "у тебя есть свой ум",
      "как думаешь, что мне сегодня сделать вечером", "объясни коротко, что такое чёрная дыра",
      "почему небо голубое", "дай совет, как лучше спать", "что ты умеешь делать",
      "сколько будет двадцать на тридцать", "кто такой Наполеон, в двух словах",
      "придумай название для моего канала про историю", "как у тебя настроение",
      "что ты помнишь из нашего разговора", "скажи что-нибудь приятное"]


def swap_mb() -> float:
    s = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout
    return float(s.split("used = ")[1].split("M")[0])


def wav_for(q: str) -> np.ndarray | None:
    import voice
    p = Path(tempfile.gettempdir()) / f"vbench-{abs(hash(q))}.wav"
    if not p.exists() and not voice.to_wav("Альтрон, " + q, p, {**A.CFG, "voice_engine": "say"}):
        return None
    out = subprocess.run(["ffmpeg", "-v", "quiet", "-i", str(p), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True).stdout
    return np.frombuffer(out, np.float32).copy()


def main() -> None:
    if "--asr" in ARGS:
        ASR.warm(A.CFG)
    VB.warm()
    rows = []
    for i in range(N):
        q = QS[i % len(QS)]
        T.clear()
        if "--asr" in ARGS:
            a = wav_for(q)
            if a is not None:
                t = time.time()
                r = ASR.recognize(a, A.CFG)
                T["asr"] = round(time.time() - t, 2)
                T["heard"] = r["text"][:40]
        L.LAT.clear()
        t_end = time.time()
        L.LAT.update(t_end=t_end, audio=0, cmd=True)
        got: dict = {}
        orig = L._first_sound

        def fs(*a):          # 21.12 fast: listen._first_sound теперь принимает tid — без *a замер первого звука был None
            got.setdefault("first_sound", round(time.time() - t_end, 2))
            orig(*a)
        L._first_sound = fs
        L.answer(q, "ru")
        L._first_sound = orig
        T["first_sound"] = got.get("first_sound")
        T["total"] = round(time.time() - t_end, 2)
        T["threads"] = threading.active_count()
        T["rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6)
        T["swap_mb"] = round(swap_mb())
        rows.append({"i": i + 1, "q": q, **T})
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
        time.sleep(1.5)
    out = ROOT / "cache" / f"voice_bench-{time.strftime('%m%d-%H%M')}.json"
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    cols = ["asr", "router", "mem_search", "live", "messages", "llm_first", "tts_first", "first_sound",
            "prompt_chars", "threads", "swap_mb", "model"]
    print("\n#  " + " ".join(f"{c[:11]:>11}" for c in cols))
    for r in rows:
        print(f"{r['i']:<3}" + " ".join(f"{str(r.get(c, '-'))[:11]:>11}" for c in cols))
    print("→", out)


if __name__ == "__main__":
    main()

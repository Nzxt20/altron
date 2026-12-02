"""Стенд голоса: юнит-проверки voice_turn + замер «конец речи → текст готов» до/после упреждения."""
import os
import sys
import threading
import time
import wave
from pathlib import Path

os.environ["ALTRON_SELFTEST"] = "1"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
os.chdir(ROOT)
import numpy as np  # noqa: E402

import voice_turn as VT  # noqa: E402

# --- юнит
cases = {"Альтрон": 0.6, "открой мне ютуб и": 1.6, "найди,": 1.5, "открой ютуб": 0.7, "да": 0,
         "какая погода сегодня в Ташкенте?": 0, "расскажи про новый айфон": 0, "поставь будильник на": 1.6,
         "сделай отчёт по каналу за неделю": 0}
bad = [(t, VT.extra_wait(t), w) for t, w in cases.items() if abs(VT.extra_wait(t) - w) > 0.01]
print("extra_wait", "OK" if not bad else bad)
bc = {"ага": True, "угу.": True, "да-да": True, "ага, понятно": True, "стоп": False, "подожди, а сколько стоит": False}
bad = [t for t, v in bc.items() if VT.backchannel(t) != v]
print("backchannel", "OK" if not bad else bad)
print("default_input", VT.default_input())

import listen as L  # noqa: E402

print("dictation", repr(L.clean_dictation("э ну открой как бы файл запятая потом точка")))

# --- речь: самый длинный WAV из cache/audio (голос Альтрона, 16 кГц после ресемпла)
wavs = sorted((ROOT / "cache" / "audio").glob("*.wav"), key=lambda p: p.stat().st_size)
w = wave.open(str(wavs[len(wavs) // 2]))
sr = w.getframerate()
a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
if w.getnchannels() > 1:
    a = a.reshape(-1, w.getnchannels())[:, 0]
a = np.interp(np.arange(0, len(a), sr / 16000), np.arange(len(a)), a).astype(np.float32)[: 16000 * 4]
a = a / (np.abs(a).max() + 1e-6) * 0.3
print("speech secs", round(len(a) / 16000, 2), Path(wavs[len(wavs) // 2]).name)

vad = VT.Vad()
ps = [vad(a[i:i + 480]) for i in range(0, len(a) - 480, 480)]
vad.reset()
ps0 = [vad(np.random.randn(480).astype(np.float32) * 0.002) for _ in range(50)]
print("vad", vad.kind, "speech max", round(max(ps), 2), "silence max", round(max(ps0), 2))

import voice_asr as ASR  # noqa: E402

ASR.warm(L.CFG, keep=False)


def run(pre: bool) -> float:
    e = L.Ears()
    stop = threading.Event()
    t_last = [0.0]

    def feed():
        for _ in range(10):
            e.q.put((time.time(), np.random.randn(480).astype(np.float32) * 0.001)); time.sleep(0.03)
        for i in range(0, len(a) - 480, 480):
            e.q.put((time.time(), a[i:i + 480])); time.sleep(0.03)
        t_last[0] = time.time()
        while not stop.is_set():
            e.q.put((time.time(), np.random.randn(480).astype(np.float32) * 0.001)); time.sleep(0.03)
    threading.Thread(target=feed, daemon=True).start()
    audio = e.phrase(recog=L._fast if pre else None)
    r = e.take(audio, lambda x: ASR.recognize(x, L.CFG))
    dt = time.time() - t_last[0]
    stop.set()
    print(("после" if pre else "до   "), f"конец речи → текст: {dt:.2f} с", r.get("steps"), "|", r["text"][:60])
    return dt


run(False)  # прогрев
res = {k: [run(k) for _ in range(3)] for k in (False, True)}
print({("после" if k else "до"): round(float(np.median(v)), 2) for k, v in res.items()})

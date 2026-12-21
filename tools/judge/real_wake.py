"""Пробуждение и распознавание на настоящих записях: owner_voice (должен проснуться), wake_corpus (не должен), debug_audio."""
import sys, os, json, time, difflib, re
from pathlib import Path
os.environ.setdefault("ALTRON_SELFTEST", "1")
ROOT = Path("<папка Альтрона>"); sys.path.insert(0, str(ROOT / "tools")); sys.path.insert(0, str(ROOT / "core"))
import numpy as np, soundfile as sf
import wake_bench as WB
import altron as A
A.log = lambda *a, **k: None
import listen as L, voice_asr as ASR
L.log = lambda *a, **k: None
which = sys.argv[1]
GAIN = 0.08 if which == "Owner" else 0
for a in sys.argv[2:]:
    k, v = a.split("=", 1); L.CFG[k] = __import__("yaml").safe_load(v)
if which != "Owner":
    L.CFG = dict(L.CFG, asr_cloud="off")
ASR.CFG = L.CFG if hasattr(ASR, "CFG") else None
ASR.warm(L.CFG)
norm = lambda s: re.sub(r"[^\w ]", "", s.lower().replace("ё", "е")).strip()
def run(path, lvl):
    a = sf.read(path, dtype="float32")[0]
    if a.ndim > 1: a = a.mean(1)
    if GAIN:
        act = np.sort(np.abs(a))[int(len(a) * 0.95)]
        a = np.clip(a * min(GAIN / max(act, 1e-5), 60), -1, 1).astype(np.float32)
    rng = np.random.default_rng(1)
    floor = lambda n: rng.normal(0, lvl, n).astype(np.float32)
    stream = np.concatenate([floor(WB.SR), a, floor(int(WB.SR * 1.5))])
    ears = L.Ears(); ears.last = float("inf")
    for k in range(0, len(stream) - L.FRAME + 1, L.FRAME):
        ears.q.put((1000.0 + k / WB.SR, stream[k:k + L.FRAME]))
    hits = []
    while not ears.q.empty():
        seg = ears.phrase(timeout=0.3)
        if seg is None: break
        t = time.time(); r = ASR.recognize(seg, L.CFG)
        v, text, lang, r2, rest = L.wake_check(seg, r)
        hits.append({"v": v, "text": (text or r.get("text", ""))[:90], "rest": (rest or "")[:80], "lp": r.get("lp"), "steps": r2.get("steps") if isinstance(r2, dict) else None, "secs": round(time.time() - t, 2)})
    return hits, float(np.sqrt((a ** 2).mean())), float(np.abs(a).max())
if which == "Owner":
    ph = json.load(open(ROOT / "cache/owner_voice/phrases.json")); ok = wk = 0
    for f, ref in ph.items():
        hits, rms, peak = run(ROOT / "cache/owner_voice" / f, 0.0002)
        woke = any(h["v"] == "wake" for h in hits)
        heard = " ".join(h["text"] for h in hits)
        sim = difflib.SequenceMatcher(None, norm(ref), norm(heard)).ratio()
        wk += woke; ok += sim >= 0.85
        print(f, "WAKE" if woke else "----", round(sim, 2), f"rms {rms:.4f} pk {peak:.3f}", "|", ref, "→", "; ".join(f"{h['v'] or '-'}: {h['text']} [{h['lp']}, {h['steps']}, {h['secs']}с]" for h in hits) or "фраза не выделена", flush=True)
    print(f"ИТОГ Owner: проснулся {wk}/{len(ph)}, текст верный (≥0,85) {ok}/{len(ph)}")
else:
    d = ROOT / "cache" / which; n = w = 0
    for p in sorted(d.glob("*.wav")):
        hits, rms, peak = run(p, 0.0005)
        woke = any(h["v"] in ("wake", "junk") for h in hits); n += 1; w += woke
        print(p.name, "WAKE" if woke else "----", f"rms {rms:.4f}", "; ".join(f"{h['v'] or '-'}: {h['text']} [{h['lp']}]" for h in hits) or "фраза не выделена", flush=True)
    print(f"ИТОГ {which}: пробуждений {w}/{n}")

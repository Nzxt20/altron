"""A/B: обычный ответ и ответ с упреждением по черновику (фора 0,12 с = пауза 0,51 − черновик на 0,24 − ASR 0,15)."""
import sys, time, json, statistics as st
sys.argv = ["x", "0"]
sys.path.insert(0, "tools")
import voice_bench as B
L, VB = B.L, B.VB
VB.warm()
QS = ["расскажи шутку", "почему небо голубое", "как у тебя настроение", "дай совет, как лучше спать",
      "объясни коротко, что такое чёрная дыра", "кто такой Наполеон, в двух словах", "тебе нравится на меня работать",
      "почему море солёное", "что такое инфляция", "скажи что-нибудь приятное", "зачем людям сон", "как думаешь, что мне сделать вечером"]
LEAD = float(sys.argv[1]) if False else 0.12
res = {"base": [], "spec": []}
rows = []
for i, q in enumerate(QS * 2):
    mode = ("base", "spec")[(i + i // len(QS)) % 2]
    B.T.clear(); L.LAT.clear(); L.spec_drop()
    if mode == "spec":
        L.spec_offer({"text": "Альтрон, " + q, "lang": "ru"})
        time.sleep(LEAD)
    t_end = time.time()
    L.LAT.update(t_end=t_end, audio=0, cmd=True)
    got = {}
    orig = L._first_sound
    def fs():
        got.setdefault("fs", round(time.time() - t_end, 2)); orig()
    L._first_sound = fs
    L.answer(q, "ru")
    L._first_sound = orig
    if got.get("fs") is not None and B.T.get("llm_first") is not None or mode == "spec":
        res[mode].append(got.get("fs"))
    said = " ".join(L.SPOKEN) if hasattr(L, "SPOKEN") else ""
    rows.append({"mode": mode, "q": q, "fs": got.get("fs"), "speech": round(time.time() - t_end - (got.get("fs") or 0), 2), "words": len(said.split()), "llm_first": B.T.get("llm_first"), "tts_first": B.T.get("tts_first"), "total": round(time.time() - t_end, 2), "model": B.T.get("model")})
    print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
    time.sleep(1.2)
for k, v in res.items():
    v = sorted(x for x in v if x is not None)
    print(k, len(v), "med", st.median(v), "+tail", round(st.median(v) + 0.51, 2), "max", v[-1], "<=1.0:", sum(x <= 0.99 for x in v))

sp = sorted(r["speech"] for r in rows); tt = sorted(r["total"] for r in rows); w = sorted(r["words"] for r in rows)
print("речь вслух: мед", st.median(sp), "макс", sp[-1], "| весь ответ: мед", st.median(tt), "макс", tt[-1], "| слов мед", st.median(w), "макс", w[-1])
json.dump(rows, open("/private/tmp/claude-501/s/422748503156/scratchpad/spec_after.json", "w"), ensure_ascii=False, indent=1)

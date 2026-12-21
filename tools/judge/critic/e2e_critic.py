"""Сквозной замер: вопрос → listen.answer → первый звук (фраза-заполнитель и сам ответ), сколько слов сказано.
Голос и экран — заглушки, микрофон не нужен, в настоящую память и дневник не пишет. Только безобидные вопросы.
Запуск: venv/bin/python tools/judge/e2e_bench.py [метка]"""
import json, os, sys, tempfile, time
from pathlib import Path
os.environ["ALTRON_NO_LEARN"] = "1"
sys.path.insert(0, "<папка Альтрона>/core")
import altron as A, listen as L
A.DIALOGS = Path(tempfile.mkdtemp(prefix="e2e-"))
EV = []
def rec(kind, text): EV.append((time.time(), kind, str(text)))
class Ses:
    def __init__(self, *a, **k): self.spoken = []
    def say(self, t): self.spoken.append(t); rec("ответ", t)
    def wait(self): return "done"
    def __getattr__(self, n): return lambda *a, **k: None
L.VO.Session = Ses
L.VO.say_now = lambda ph, *a, **k: (rec("заполнитель", ph), True)[1]
L.VO.earcon = lambda *a, **k: None
L.HUD.show = lambda *a, **k: None
L.speak = lambda t, *a, **k: rec("ответ", t)
L.speak_quiet = lambda t, *a, **k: rec("ответ", t)
Q = ["skolko vremya", "pogoda zavtra", "soat necha bo'ldi", "ob-havo qanday", "какая погода завтра и сколько времени",
     "ты от openai", "на какой модели ты работаешь", "почему ты пишешь openai", "кто тебя создал", "сколько тебе лет",
     "сто долларов в рублях", "сколько евро в сумах", "сколько вермя", "какой курс биткоина", "кто выиграл вчера матч",
     "какой счёт в матче Реал Мадрид сегодня", "что у меня в холодильнике", "сколько у меня денег на карте", "ты меня слышишь",
     "что ты сейчас делаешь", "расскажи анекдот", "объясни теорию относительности", "сколько стоит айфон 17 в Ташкенте",
     "переведи на узбекский: спасибо большое", "bugun qaysi kun", "menga ertangi ob-havoni ayt", "как там, в Турции, в Альтрон",
     "а во сколько там темнеет", "я сказал другое", "повтори что ты сказал", "сколько будет двадцать три умножить на семнадцать",
     "кто президент Франции", "какая сегодня дата и который час"]
rows = []
for q in Q:
    EV.clear(); t0 = time.time()
    L.LAT.clear(); L.LAT["t_end"] = t0
    try:
        L.answer(q, "ru")
    except Exception as e:  # noqa: BLE001
        rec("ответ", f"ОШИБКА {type(e).__name__}: {e}")
    time.sleep(0.3)
    fill = next((t - t0 for t, k, _ in EV if k == "заполнитель"), None)
    ans = next((t - t0 for t, k, _ in EV if k == "ответ"), None)
    said = " ".join(x for _, k, x in EV if k == "ответ")
    rows.append({"q": q, "fill": fill and round(fill, 2), "first": ans and round(ans, 2), "all": round(time.time() - t0 - 0.3, 2),
                 "words": len(said.split()), "said": said[:160]})
    print(f"{q[:38]:38} заполн {rows[-1]['fill']}  ответ {rows[-1]['first']}  всего {rows[-1]['all']}  слов {rows[-1]['words']}\n    {said[:150]}", flush=True)
f = sorted(r["first"] for r in rows if r["first"]); w = sorted(r["words"] for r in rows)
print(f"\nИТОГ: до ответа медиана {f[len(f)//2]} с, макс {f[-1]} с, дольше 3 с: {sum(x > 3 for x in f)}/{len(rows)}; "
      f"без ответа {sum(not r['first'] for r in rows)}; слов медиана {w[len(w)//2]}, макс {w[-1]}")
tag = sys.argv[1] if len(sys.argv) > 1 else "run"
Path(f"<папка Альтрона>/tools/judge/critic/e2e-{tag}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))

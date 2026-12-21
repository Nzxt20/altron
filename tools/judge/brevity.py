"""Краткость голосового ответа (r3-robust): 20 обычных вопросов → слов в ответе (медиана, максимум).
Настоящий голосовой мозг (VB.messages + VB.stream), память не пишется. Запуск: venv/bin/python tools/judge/brevity.py"""
import os
import re
import statistics
import sys
import time

os.environ.setdefault("ALTRON_SELFTEST", "1")
sys.path.insert(0, "<папка Альтрона>/core")
import altron as A  # noqa: E402
import voice_brain as VB  # noqa: E402

A.log = lambda *a, **k: None
A.STATE["smart"] = True
VB.dialog_history = lambda n=24: []   # чистый замер: без настоящей истории диалога
if os.environ.get("BREV_OLD"):   # А/Б: правило голоса из копии до правки r3-robust
    import ast
    src = open("<папка Альтрона>/cache/voice_brain.py.bak-1221r3", encoding="utf-8").read()
    VB.VOICE_RU = next(ast.literal_eval(n.value) for n in ast.parse(src).body
                       if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "VOICE_RU")
QS = ["Как дела?", "Сколько будет семь умножить на восемь?", "Что такое фотосинтез?", "Кто написал «Войну и мир»?",
      "Почему небо голубое?", "Какая столица Японии?", "Что лучше пить утром, чай или кофе?", "Как быстро уснуть?",
      "Сколько планет в Солнечной системе?", "Что такое искусственный интеллект?", "Как варить гречку?",
      "Чем полезен банан?", "Что такое биткоин?", "Почему идёт дождь?", "Как сказать «спасибо» по-английски?",
      "Сколько длится футбольный матч?", "Что такое чёрная дыра?", "Как убрать усталость глаз?",
      "Чем Мак отличается от Windows?", "Кто такой Амир Темур?"]
n = []
for q in QS:
    t = time.time()
    out = VB.strip_reasoning("".join(VB.stream(VB.messages(q), max_tokens=450))).strip()
    w = len(re.findall(r"[\w'’-]+", out))
    n.append(w)
    print(f"{w:3d} сл. {time.time() - t:4.1f} с {VB.LAST.get('model', '')[:14]:14} {q} → {out[:140]}", flush=True)
print(f"ИТОГ: медиана {statistics.median(n)}, максимум {max(n)}, больше 20 слов: {sum(x > 20 for x in n)} из {len(n)}", flush=True)
os._exit(0)

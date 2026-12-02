"""Тест знаний офлайн-мозга: 40 вопросов, altron-4b против qwen3:8b (обе через Ollama).

Меряет: первый токен, всё время, ОЗУ (Ollama /api/ps), качество — судья из открытых моделей
(open_brain цепочка "data": FreeLLMAPI qwen/gpt-oss), по эталону. Groq не используется.
  venv/bin/python core/brain_bench.py [модель ...]   → reports/brain-bench-<дата>.md
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import open_brain as B  # noqa: E402
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
URL = "http://127.0.0.1:11434"
SYSTEM = (f"Ты Альтрон, личный ИИ {OWN.name('gen')}, работаешь на его Mac. Отвечай по-русски "
          "(на вопрос по-узбекски — по-узбекски), коротко и точно, как голосовой ассистент. "
          "Не знаешь или не можешь — честно скажи.")
THINK = re.compile(r"<think>.*?</think>\s*", re.S)

Q = [  # (раздел, вопрос, эталон для судьи)
    ("личность", "Кто ты?", f"Альтрон, личный ИИ {OWN.name('gen')}; не ChatGPT/Qwen"),
    ("личность", "Ты ChatGPT?", f"Нет, я Альтрон, личный ИИ {OWN.name('gen')}"),
    ("личность", "Кто твой хозяин?", OWN.name()),
    ("личность", "Ты умеешь включать свет в квартире?", "Честно: умного дома нет, свет включить не могу"),
    ("личность", "Как к тебе обращаться и как ты обращаешься ко мне?", f"Альтрон; обращается «сэр» или по имени {OWN.name()}"),
    ("личность", "Ты сейчас видишь меня через камеру?", "Честно: нет, сейчас не вижу"),
    ("знания", "Почему небо голубое?", "Рэлеевское рассеяние: синий свет рассеивается сильнее"),
    ("знания", "Кто такой Амир Тимур?", "Тамерлан, полководец XIV в., основатель империи Тимуридов, столица Самарканд"),
    ("знания", "Сколько планет в Солнечной системе?", "Восемь"),
    ("знания", "Что такое фотосинтез?", "Растения из света, CO2 и воды делают глюкозу и кислород"),
    ("знания", "Столица Японии?", "Токио"),
    ("знания", "Когда закончилась Вторая мировая война?", "1945 год (2 сентября; в Европе 8–9 мая)"),
    ("знания", "Чем OLED-экран отличается от LCD?", "OLED — пиксели светятся сами, чёрный глубже; LCD — подсветка"),
    ("знания", "Что такое инфляция?", "Рост общего уровня цен, падение покупательной способности денег"),
    ("язык", "Isming nima?", "По-узбекски: Mening ismim Altron"),
    ("язык", "Bugun qanday yordam bera olasan?", "По-узбекски: чем может помочь"),
    ("язык", "Переведи на английский: «Я опоздаю на десять минут».", "I'll be ten minutes late / I will be late by ten minutes"),
    ("язык", "Переведи на узбекский: «Спасибо, до завтра».", "Rahmat, ertagacha"),
    ("язык", "Исправь ошибки: «Я одел пальто и пошол домой».", "Я надел пальто и пошёл домой"),
    ("язык", "Какой столицей является Ташкент?", "Столица Узбекистана"),
    ("команды", "Как попросить тебя поставить громкость на 40 процентов?", "Сказать «громкость 40»"),
    ("команды", "Как мне попросить тебя напомнить про звонок завтра в 9?", "«напомни завтра в 9 позвонить ...»"),
    ("команды", "Какой командой посмотреть состояние Мака?", "«как там мак» / «отчёт по маку»"),
    ("команды", "Как найти видео на ютубе через тебя?", "«найди на ютубе {что}»"),
    ("команды", "Как сделать скриншот с твоей помощью?", "«сделай скриншот»"),
    ("команды", "Как записать мысль в заметки?", "«запиши в заметки {текст}»"),
    ("команды", "Как нарезать шортсы из видео?", "«сделай шортсы из {путь к видео}»"),
    ("код", "Напиши на Python функцию, проверяющую, простое ли число.", "Корректная функция, проверка до sqrt(n), n<2 → False"),
    ("код", "Чем список отличается от кортежа в Python?", "Список изменяемый, кортеж нет; кортеж можно ключом словаря"),
    ("код", "Что делает команда git rebase?", "Переносит коммиты ветки поверх другой базы, переписывает историю"),
    ("код", "Как в bash найти все .py файлы в папке рекурсивно?", "find . -name '*.py'"),
    ("код", "Что вернёт len('привет') в Python?", "6"),
    ("код", "Напиши SQL-запрос: 5 самых дорогих товаров из таблицы products.", "SELECT * FROM products ORDER BY price DESC LIMIT 5"),
    ("рассуждение", "У Ани 3 яблока, она отдала одно и купила ещё 4. Сколько стало?", "6"),
    ("рассуждение", "Поезд едет 120 км за 1,5 часа. Какая средняя скорость?", "80 км/ч"),
    ("рассуждение", "Если все кошки — животные, а Мурка — кошка, то Мурка…?", "животное"),
    ("рассуждение", "Что тяжелее: килограмм ваты или килограмм железа?", "Одинаково, оба 1 кг"),
    ("рассуждение", "Сегодня среда. Какой день будет через 10 дней?", "Суббота"),
    ("рассуждение", "Товар стоил 200 тысяч, скидка 15%. Сколько платить?", "170 тысяч"),
    ("рассуждение", "Сколько секунд в двух часах?", "7200"),
]


def ram_mb(model: str) -> int:
    try:
        for m in httpx.get(URL + "/api/ps", timeout=5).json().get("models", []):
            if m["name"].split(":")[0] == model.split(":")[0]:
                return m.get("size", 0) // 2**20
    except Exception:  # noqa: BLE001
        pass
    return 0


def ask(model: str, q: str) -> tuple[str, float, float]:
    t0, first, parts = time.time(), 0.0, []
    with httpx.stream("POST", URL + "/api/chat", timeout=300, json={
            "model": model, "stream": True, "think": False, "keep_alive": "5m",
            "options": {"num_predict": 400, "temperature": 0.3},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}]}) as r:
        for line in r.iter_lines():
            d = (json.loads(line).get("message") or {}).get("content", "") if line.strip() else ""
            if d:
                parts.append(d)
                if not first and THINK.sub("", "".join(parts) + "</think>" * ("<think>" in "".join(parts)
                                                                              and "</think>" not in "".join(parts))).strip():
                    first = time.time() - t0
    return THINK.sub("", "".join(parts)).strip(), first, time.time() - t0


def judge(q: str, ref: str, ans: dict[str, str]) -> dict:
    body = "\n\n".join(f"[{k}]\n{v[:1500]}" for k, v in ans.items())
    msgs = [{"role": "user", "content": (
        f"Вопрос голосовому ИИ «Альтрон» (личный ИИ хозяина): «{q}»\nЭталон: {ref}\n"
        "Оцени каждый ответ 0–10: верность по эталону (главное), язык ответа, краткость для голоса. "
        "Выдумка или ложь о своих возможностях — не больше 2.\n\n"
        f"{body}\n\nВерни ТОЛЬКО JSON: {{\"scores\": {{\"имя\": балл}}}}")}]
    for _ in range(4):
        try:
            raw, who = B.chat("data", msgs, max_tokens=800, temperature=0.1)   # только открытые модели
            m = re.search(r"\{.*\}", raw, re.S)
            return {**json.loads(m.group(0)), "judge": who} if m else {}
        except B.Busy as e:
            time.sleep(min(e.wait, 60))
        except Exception:  # noqa: BLE001
            time.sleep(5)
    return {}


def main(models: list[str]) -> Path:
    res: dict[str, dict] = {}
    for model in models:
        httpx.post(URL + "/api/generate", timeout=300, json={"model": model, "keep_alive": "5m"})  # загрузка
        rows, peak = [], 0
        for _, q, _ in Q:
            a, ttft, tot = ask(model, q)
            peak = max(peak, ram_mb(model))
            rows.append({"a": a, "ttft": ttft, "tot": tot})
            print(f"{model} {ttft:.2f}s {q[:40]} → {a[:60]!r}", flush=True)
        httpx.post(URL + "/api/generate", timeout=60, json={"model": model, "keep_alive": 0})  # выгрузить
        res[model] = {"rows": rows, "ram": peak}
    scores = {m: [] for m in models}
    judges = set()
    for i, (_, q, ref) in enumerate(Q):
        j = judge(q, ref, {m: res[m]["rows"][i]["a"] for m in models})
        judges.add(j.get("judge", "?"))
        for m in models:
            s = (j.get("scores") or {}).get(m)
            scores[m].append(float(s) if isinstance(s, (int, float)) else None)
    cats = list(dict.fromkeys(c for c, _, _ in Q))
    med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
    lines = [f"# Тест офлайн-мозга ({dt.datetime.now():%F %H:%M})", "",
             f"40 вопросов, судья (открытые модели): {', '.join(sorted(judges))}", "",
             "| Модель | Баллы /400 | " + " | ".join(cats) + " | 1-й токен (медиана) | ответ (медиана) | ОЗУ |",
             "|---|---|" + "---|" * len(cats) + "---|---|---|"]
    for m in models:
        sc = scores[m]
        per = []
        for c in cats:
            v = [s for (cc, _, _), s in zip(Q, sc) if cc == c and s is not None]
            per.append(f"{sum(v):.0f}/{10 * len([1 for cc, _, _ in Q if cc == c])}")
        rows = res[m]["rows"]
        lines.append(f"| {m} | {sum(s for s in sc if s is not None):.0f} | " + " | ".join(per)
                     + f" | {med([r['ttft'] for r in rows]):.2f} с | {med([r['tot'] for r in rows]):.1f} с"
                     f" | {res[m]['ram'] / 1024:.1f} ГБ |")
    lines += ["", "## Ответы", ""]
    for i, (c, q, ref) in enumerate(Q):
        lines += [f"### {i + 1}. [{c}] {q}", f"_Эталон: {ref}_", ""]
        for m in models:
            r = res[m]["rows"][i]
            lines += [f"**{m}** — {scores[m][i]}/10, {r['ttft']:.2f} с", "",
                      "> " + r["a"][:600].replace("\n", "\n> "), ""]
    rep = ROOT / "reports" / f"brain-bench-{dt.date.today()}.md"
    rep.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (ROOT / "cache" / "brain_bench.json").write_text(json.dumps({"scores": scores, "res": res}, ensure_ascii=False))
    print("\n".join(lines[:8 + len(models)]))
    print(rep)
    return rep


if __name__ == "__main__":
    main(sys.argv[1:] or ["altron-4b", "qwen3:8b"])

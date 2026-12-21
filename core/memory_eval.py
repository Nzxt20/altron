"""Проверка памяти (эвал) и разбор поиска — «почему ты это вспомнил».

«проверь память» — берёт до 20 случайных действующих фактов, делает из каждого вопрос (ключевые слова без «Хозяин»)
и смотрит, находит ли поиск этот факт в топ-5. Результат — процент и провалы (reports/memory-eval-<дата>.md). Без сети.
«объясни поиск <запрос>» — что нашлось и почему: слова (BM25), смысл (косинус), итоговый балл.
«отложи на 10 минут» / «напомни позже» — отложить последнее сработавшее напоминание (snooze).
"""
from __future__ import annotations

import datetime as dt
import random
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL = re.compile(r"^(проверь|протестируй|оцени)\s+(свою\s+|мою\s+)?память\??$", re.I)
EXPLAIN = re.compile(r"^(объясни|разбери)\s+поиск\s+(?P<q>.+)$", re.I)
SNOOZE = re.compile(r"^(отложи|перенеси)(\s+напоминание)?(\s+на\s+(?P<n>\d+|полчаса|час|два|три|четыре|пять|десять|пятнадцать)\s*(?P<u>мин\w*|час\w*)?)?$|^напомни (позже|попозже|ещё раз позже)$", re.I)
NUM = {"полчаса": 30, "час": 60, "два": 2, "три": 3, "четыре": 4, "пять": 5, "десять": 10, "пятнадцать": 15}


def run(n: int = 20) -> str:
    import brain
    fx = brain.facts()
    if len(fx) < 3:
        return "Фактов мало — проверять нечего."
    random.seed(int(time.time()) // 86400)
    sample = random.sample(fx, min(n, len(fx)))
    hit, miss = 0, []
    for f in sample:
        words = [w for w in re.findall(r"[\wё]{4,}", f["text"]) if w.lower() not in ("хозяин", "хозяина", "хозяину", "которые")][:5]
        q = " ".join(words)
        res = brain.search(q, k=5, count_use=False) if q else []
        if any(r["text"] == f["text"] for r in res):
            hit += 1
        else:
            miss.append(f["text"])
    pct = round(100 * hit / len(sample))
    p = ROOT / "reports" / f"memory-eval-{dt.date.today()}.md"
    p.parent.mkdir(exist_ok=True)
    p.write_text(f"# Проверка памяти {dt.datetime.now():%F %H:%M}\nНашёл {hit}/{len(sample)} ({pct}%).\n\n## Не нашёл\n" +
                 "\n".join(f"- {m}" for m in miss) + "\n", encoding="utf-8")
    return f"Память: нашёл {hit} из {len(sample)} фактов ({pct}%). Отчёт: {p.name}" + (f". Мимо, например: {miss[0][:80]}" if miss else "")


def explain(q: str) -> str:
    import brain
    import numpy as np
    res = brain.search(q, k=5, count_use=False)
    if not res:
        return "Ничего не нашлось."
    qv = brain.embed([q])
    qs = {brain.stem(w) for w in re.findall(r"\w{2,}", q.lower())}
    out = [f"Запрос «{q}» → основы: {', '.join(sorted(qs))}"]
    for i, r in enumerate(res, 1):
        ws = {brain.stem(w) for w in re.findall(r"\w{2,}", r["text"].lower())}
        common = [s for s in qs if any(w.startswith(s) for w in ws)]
        cos = ""
        if qv:
            v = brain.embed([r["text"][:1500]])
            if v:
                cos = f", смысл {float(np.dot(qv[0], v[0])):.2f}"
        out.append(f"{i}. [{r['kind']}, {r['ts'][:10]}] {r['text'][:90]}… — слова: {', '.join(common) or 'нет'}{cos}")
    return "\n".join(out)


def snooze(minutes: int) -> str:
    import skills
    since = time.time() - 15 * 60   # №147: только что прозвучавшее (15 мин), а не за сутки
    ev = [e for e in skills.recent_journal(1) if e.get("event") in ("spoken", "notified", "fired")
          and e.get("text") and e.get("ts", 0) >= since]
    if not ev:
        return "Какое напоминание отложить? Недавно ничего не звучало."
    last = ev[-1]
    skills._add_item({"at": time.time() + minutes * 60, "text": last["text"]})
    return f"Отложил «{last['text']}» на {minutes} мин — напомню в {time.strftime('%H:%M', time.localtime(time.time() + minutes * 60))}."


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if EVAL.match(t):
        return run()
    m = EXPLAIN.match(t)
    if m:
        return explain(m.group("q"))
    m = SNOOZE.match(t)
    if m:
        n = m.group("n")
        mins = 10 if not n else (NUM.get(n.lower()) or int(n)) if not n.isdigit() else int(n)
        if m.group("u") and m.group("u").lower().startswith("час") and n and n.lower() not in ("полчаса", "час"):
            mins = (int(n) if n.isdigit() else NUM[n.lower()]) * 60   # №147: «на два часа» = 120
        return snooze(mins)
    return None

"""«Сон» Альтрона: раз в день он перебирает прожитый день и учится.

1. Кладёт в долгую память всё, чего там ещё нет (конспекты, разговоры, факты).
2. Пишет дневник дня: memory/diary/ГГГГ-ММ-ДД.md — что делали, что узнал о хозяине.
3. Собирает примеры для дообучения своей модели: memory/training/ГГГГ-ММ-ДД.jsonl
   (хорошие пары «вопрос хозяина → ответ Альтрона», оценённые им самим).
   Когда наберётся 300+ примеров, на них можно дообучить модель (LoRA на MLX).

Запуск вручную:  venv/bin/python core/learn.py [ГГГГ-ММ-ДД]
Автоматически:   listen.py запускает его раз в день за вчерашний день.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import altron as A  # noqa: E402
import brain  # noqa: E402

DIARY = A.MEM / "diary"
TRAIN = A.MEM / "training"
DONE = A.MEM / "learned_days.json"
for d in (DIARY, TRAIN):
    d.mkdir(parents=True, exist_ok=True)


def done_days() -> set[str]:
    return set(json.loads(DONE.read_text())) if DONE.exists() else set()


def mark(day: str) -> None:
    DONE.write_text(json.dumps(sorted(done_days() | {day})))


def pairs(day: str) -> list[tuple[str, str]]:
    p = A.DIALOGS / f"{day}.md"
    if not p.exists():
        return []
    turns = re.findall(r"\*\*\S+ (.+?):\*\* (.*?)(?=\n\n\*\*|\Z)", p.read_text(encoding="utf-8"), flags=re.S)
    out = []
    for (w1, t1), (w2, t2) in zip(turns, turns[1:]):
        if w1 != A.CFG["name"] and w2 == A.CFG["name"] and not t2.startswith(A.BRAIN_ERRORS):
            out.append((t1.strip(), t2.strip()))
    return out


def backfill() -> None:
    """Всё старое — в долгую память (один раз; дубли пропускаются)."""
    for n in A.all_notes():
        txt = n.read_text(encoding="utf-8")
        title = re.search(r"^title: (.+)$", txt, flags=re.M)
        brain.add("note", n.name, title.group(1) if title else n.stem, txt)
    owner = A.OWNER / "owner.md"
    if owner.exists():
        for line in owner.read_text(encoding="utf-8").splitlines():
            if line.startswith("- "):
                brain.add("fact", "хозяин сказал", "факт о хозяине", line[2:])


def sleep(day: str) -> str:
    ps = pairs(day)
    if not ps:
        mark(day)
        return f"{day}: разговоров не было."
    A.log("sleep_start", day=day, pairs=len(ps))
    for u, a in ps:
        brain.add("dialog", day, "разговор", f"Хозяин: {u}\nАльтрон: {a}")
    talk = "\n".join(f"Хозяин: {u}\nАльтрон: {a}" for u, a in ps)[-12000:]
    diary = A.llm([{"role": "system", "content": "Ты Альтрон и пишешь свой личный дневник по-русски."},
                   {"role": "user", "content": (
                       f"Вот твои разговоры с хозяином за {day}. Напиши дневник дня в Markdown: "
                       "## Что делали, ## Что я узнал о хозяине, ## Что я сделал плохо и как исправлюсь, "
                       "## Что изучить дальше. Коротко и честно.\n\n" + talk + "\n/no_think")}],
                  max_tokens=900)
    if not diary.startswith(A.BRAIN_ERRORS):
        (DIARY / f"{day}.md").write_text(f"# Дневник Альтрона — {day}\n\n{diary}\n", encoding="utf-8")
        brain.add("diary", day, f"дневник {day}", diary)
    good = 0
    with (TRAIN / f"{day}.jsonl").open("w", encoding="utf-8") as f:
        for u, a in ps:
            if len(u) < 4:
                continue
            v = A.llm([{"role": "user", "content": (
                f"Оцени ответ ИИ-помощника хозяину от 0 до 10: полезность, точность, живость.\n"
                f"Хозяин: {u}\nПомощник: {a}\nОтветь одним числом.\n/no_think")}], max_tokens=5, temperature=0)
            m = re.search(r"\d+", v)
            score = int(m.group(0)) if m else 0
            if score >= 7:
                good += 1
                f.write(json.dumps({"messages": [
                    {"role": "system", "content": f"Ты {A.CFG['name']}, личный ИИ хозяина {A.CFG['owner']}."},
                    {"role": "user", "content": u}, {"role": "assistant", "content": a}],
                    "score": score, "day": day}, ensure_ascii=False) + "\n")
    for u, a in ps:
        brain.extract_facts(A.llm, u, a)
    mark(day)
    total = sum(1 for p in A.real(TRAIN.glob("*.jsonl")) for _ in p.open(encoding="utf-8"))
    A.log("sleep_done", day=day, pairs=len(ps), good=good, training_total=total)
    return f"{day}: {__import__('ru_plural').pl(len(ps), 'разговор', 'разговора', 'разговоров')}, {good} хороших примеров, всего для дообучения {total}."


def due() -> list[str]:
    """Дни до сегодняшнего, которые ещё не переварены."""
    have = done_days()
    days = sorted(p.stem for p in A.real(A.DIALOGS.glob("*.md")))
    return [d for d in days if d < str(dt.date.today()) and d not in have]


if __name__ == "__main__":
    backfill()
    targets = sys.argv[1:] or due()
    for d in targets:
        print(sleep(d))
    print("память:", brain.stats())

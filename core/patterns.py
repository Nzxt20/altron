"""Личные паттерны и предсказание привычек — по журналам и разговорам, без облака.

«мои привычки» — когда хозяин обычно активен, что просит в какие часы и дни, что повторяет.
«что я обычно делаю сейчас» — предсказание по часу и дню недели (частота типов просьб).
Ночью (memory_tidy): короткий вывод мозгом → memory/owner/patterns.md (+ во «второй мозг»).
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "memory" / "owner" / "patterns.md"
ASK = re.compile(r"^(мои привычки|мои паттерны|какие у меня привычки|что ты знаешь о моих привычках)\??$", re.I)
PREDICT = re.compile(r"^(что я обычно делаю (сейчас|в это время)|что мне обычно нужно (сейчас|в это время)|угадай,? что мне нужно)\??$", re.I)
TYPES = [("погода", r"погод|дожд|температур"), ("ютуб", r"ютуб|youtube|ролик|шортс|видео"), ("музыка", r"музык|песн|включи трек"),
         ("напоминания", r"напомни|будильник|таймер"), ("код/сайты", r"сайт|код|репо|проект|github|localhost"),
         ("новости", r"новост"), ("продажи", r"клиент|заказ|продаж|цен"), ("инстаграм", r"инстаграм|instagram|reels"),
         ("здоровье", r"сон|спал|вод[ауы]|трениров|шаг"), ("учёба", r"изучи|исследуй|объясни|что такое"),
         ("Mac", r"открой|закрой|громк|ярк|экран|приложени")]
DAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def user_lines(days: int = 30) -> list[tuple[dt.datetime, str]]:
    out = []
    d0 = dt.date.today() - dt.timedelta(days=days)
    for p in sorted((ROOT / "memory" / "dialogs").glob("*.md")):
        try:
            day = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if day < d0:
            continue
        for m in re.finditer(r"\*\*(\d\d:\d\d:\d\d) (.+?):\*\* (.*?)(?=\n\n\*\*|\Z)", p.read_text(encoding="utf-8"), flags=re.S):
            if m.group(2) not in ("Альтрон", "Система"):
                out.append((dt.datetime.combine(day, dt.time.fromisoformat(m.group(1))), m.group(3)[:300]))
    return out


def kind(text: str) -> str | None:
    return next((k for k, rx in TYPES if re.search(rx, text, re.I)), None)


def stats(days: int = 30) -> dict:
    rows = user_lines(days)
    hours = collections.Counter(t.hour for t, _ in rows)
    wd = collections.Counter(t.weekday() for t, _ in rows)
    by_slot = collections.defaultdict(collections.Counter)
    for t, x in rows:
        k = kind(x)
        if k:
            by_slot[(t.weekday() >= 5, t.hour // 3)][k] += 1
    return {"n": len(rows), "hours": hours, "wd": wd, "by_slot": by_slot,
            "active_days": len({t.date() for t, _ in rows})}


def describe(days: int = 30) -> str:
    s = stats(days)
    if s["n"] < 20:
        return "Пока мало разговоров, чтобы увидеть привычки."
    top_h = [h for h, _ in s["hours"].most_common(3)]
    top_d = [DAYS[d] for d, _ in s["wd"].most_common(2)]
    kinds = collections.Counter()
    for c in s["by_slot"].values():
        kinds.update(c)
    lines = [f"За {__import__('ru_plural').pl(days, 'день', 'дня', 'дней')}: {__import__('ru_plural').pl(s['n'], 'ваша реплика', 'ваших реплики', 'ваших реплик')}, активных дней {s['active_days']}.",
             f"Чаще всего пишете в {', '.join(f'{h}:00' for h in sorted(top_h))}; самые активные дни — {', '.join(top_d)}.",
             "Чаще всего просите: " + ", ".join(f"{k} ({n})" for k, n in kinds.most_common(5)) + "."]
    try:
        import self_grow
        rep = self_grow.repeats()
        if rep:
            lines.append("Повторяете: " + "; ".join(f"«{p}» ({__import__('ru_plural').pl(n, 'день', 'дня', 'дней')})" for p, n in rep[:3]) + ".")
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(lines)


def predict(now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    s = stats(60)
    c = s["by_slot"].get((now.weekday() >= 5, now.hour // 3))
    if not c:
        return "В это время у вас нет устойчивой привычки."
    k, n = c.most_common(1)[0]
    total = sum(c.values())
    return f"Обычно в это время ({'выходной' if now.weekday() >= 5 else 'будний'}, {now.hour // 3 * 3}–{now.hour // 3 * 3 + 3} ч) вы спрашиваете про {k} ({round(100 * n / total)}% просьб)."


def nightly() -> str:
    text = describe()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(f"# Привычки хозяина ({dt.date.today()})\n\n{text}\n", encoding="utf-8")
    return text[:80]


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if ASK.match(t):
        return describe()
    if PREDICT.match(t):
        return predict()
    return None

"""Стендап: вечером Альтрон спрашивает, что сделано и что мешает; блокеры — в дела и в цели.

Тихий страж в 19:00–21:00 (раз в день, если хозяин не отвечал на стендап) шлёт уведомление «Стендап: что сделали, что мешает?».
«стендап: сделал сайт, блокер — нет доступа к хостингу» → memory/standups.jsonl; блокеры → список «дела» с пометкой;
«мои блокеры» — открытые блокеры; «стендапы за неделю» — сводка.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "memory" / "standups.jsonl"
SAY = re.compile(r"^(?:стендап|итоги дня|отчёт за день)\s*[:—–-]\s*(?P<x>.{5,})$", re.I | re.S)
BLOCK = re.compile(r"^(мои блокеры|что мне мешает|блокеры)\??$", re.I)
WEEK = re.compile(r"^(стендапы за неделю|итоги недели)\??$", re.I)


def rows() -> list[dict]:
    try:
        return [json.loads(l) for l in FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        return []


def parse(x: str) -> dict:
    blockers = re.findall(r"(?:блокер\w*|мешает|застрял\w* на|не могу|проблема)\s*[:—–-]?\s*([^.;\n]+)", x, re.I)
    done = re.findall(r"(?:сделал\w*|готово|закончил\w*|выложил\w*)\s*[:—–-]?\s*([^.;\n]+)", x, re.I)
    return {"done": [d.strip() for d in done], "blockers": [b.strip() for b in blockers if not re.fullmatch(r"(нет|ничего|никаких|нет блокеров)[.!]?", b.strip(), re.I)]}


def add(x: str) -> str:
    r = {"date": str(dt.date.today()), "text": x.strip(), **parse(x)}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if r["blockers"]:
        try:
            import lists
            lists.command("добавь " + ", ".join(f"разблокировать: {b}" for b in r["blockers"]) + " в список дел")
        except Exception:  # noqa: BLE001
            pass
    return f"Стендап записал. Сделано: {len(r['done'])}, блокеров: {len(r['blockers'])}" + \
        (f" — добавил в дела: {'; '.join(r['blockers'])}." if r["blockers"] else ".")


def asked_today() -> bool:
    return any(r["date"] == str(dt.date.today()) for r in rows())


def evening_prompt() -> str | None:
    """Для тихого стража: в 19–21 ч один раз, если стендапа ещё не было."""
    st_f = ROOT / "cache" / "standup_asked.txt"
    h = dt.datetime.now().hour
    if not 19 <= h < 21 or asked_today():
        return None
    if st_f.exists() and st_f.read_text() == str(dt.date.today()):
        return None
    st_f.parent.mkdir(parents=True, exist_ok=True)
    st_f.write_text(str(dt.date.today()))
    return "Стендап: что сегодня сделали и что мешает? Скажите «стендап: …»."


def command(text: str) -> str | None:
    t = text.strip()
    m = SAY.match(t)
    if m:
        return add(m.group("x"))
    if BLOCK.match(t.rstrip(".!")):
        bl = [(r["date"], b) for r in rows()[-14:] for b in r.get("blockers", [])]
        return "\n".join(f"• {d}: {b}" for d, b in bl) or "Блокеров нет."
    if WEEK.match(t.rstrip(".!")):
        lim = str(dt.date.today() - dt.timedelta(days=7))
        rs = [r for r in rows() if r["date"] >= lim]
        if not rs:
            return "Стендапов за неделю нет."
        return "\n".join(f"{r['date']}: сделано {len(r['done'])}, блокеров {len(r['blockers'])} — {r['text'][:100]}" for r in rs)
    return None

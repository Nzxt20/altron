"""Подготовка к встречам и заметки встреч.

«подготовь к встрече» / «к следующей встрече» — ближайшее событие календаря сегодня/завтра +
всё, что Альтрон знает про людей и тему (карточки сущностей, долгая память, прошлые заметки встреч).
«заметка встречи: …» / «итоги встречи: …» — в memory/meetings/<дата>.md, в долгую память и в карточки людей;
фразы «я обещал …» оттуда становятся обещаниями.
Сводка — бесплатный пул open_brain «notes»; без него — просто подборка.
"""
from __future__ import annotations

import datetime as dt
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "memory" / "meetings"
PREP = re.compile(r"^(подготовь|подготовить)\s+(меня\s+)?(к\s+)?(следующей\s+|ближайшей\s+)?(встреч\w*|созвон\w*)(\s+(?P<x>.+))?$", re.I)
INSIGHT = re.compile(r"^(инсайты по встречам|что общего на встречах|выводы по встречам|итоги встреч за (неделю|месяц))\??$", re.I)
ACTION = re.compile(r"(?:^|[.;\n]\s*)(?:-\s*)?(?:надо|нужно|сделать|задача|todo|обязательно|договорились|я\s+(?:сделаю|подготовлю|отправлю|напишу))\s*[:—-]?\s*([^.;\n]{4,120})", re.I)
NOTE = re.compile(r"^(заметк\w* (со )?встречи|итоги встречи|протокол встречи)\s*[:—–-]\s*(?P<y>.{5,})$", re.I | re.S)


def next_event() -> tuple[str, str] | None:
    if os.environ.get("ALTRON_SELFTEST"):
        return None
    import apple_pim
    now = dt.datetime.now()
    for day in (now.date(), now.date() + dt.timedelta(days=1)):
        try:
            rows = apple_pim.events(day)
        except Exception:  # noqa: BLE001
            return None
        for sec, title, cal, allday in rows:
            start = dt.datetime.combine(day, dt.time()) + dt.timedelta(seconds=sec)
            if not allday and start >= now - dt.timedelta(minutes=15):
                return title, start.strftime("%d.%m %H:%M")
    return None


def prep(topic: str | None = None) -> str:
    import brain
    import entities
    ev = None if topic else next_event()
    title = topic or (ev[0] if ev else "")
    if not title:
        return "В календаре на сегодня и завтра встреч нет. Скажите «подготовь к встрече с Ахмадом про сайт»."
    parts = [f"Встреча: {title}" + (f", {ev[1]}" if ev else "")]
    for e in entities.mentioned(title) + [x for n in entities.names(title) if (x := entities.find(n))]:
        c = entities.card(e, short=True)
        if c not in parts:
            parts.append(c)
    hits = brain.search(title, k=5)
    if hits:
        parts.append("Из памяти:\n" + "\n".join(f"- [{h['ts'][:10]}] {h['text'][:300]}" for h in hits))
    body = "\n\n".join(parts)
    if os.environ.get("ALTRON_SELFTEST"):
        return body
    try:
        import open_brain
        out, _ = open_brain.chat("notes", [
            {"role": "system", "content": "Подготовь хозяина к встрече: 3–6 пунктов по-русски — кто это, о чём говорили раньше, "
                                          "что обещали друг другу, что спросить. Только по данным."},
            {"role": "user", "content": body[:8000] + "\n/no_think"}], max_tokens=400, temperature=0.2, timeout=60)
        return (out or "").strip() or body
    except Exception:  # noqa: BLE001
        return body


def note(text: str) -> str:
    import brain
    import entities
    DIR.mkdir(parents=True, exist_ok=True)
    p = DIR / f"{dt.date.today()}.md"
    with p.open("a", encoding="utf-8") as f:
        f.write(f"## {dt.datetime.now():%H:%M}\n{text.strip()}\n\n")
    brain.add("meeting", str(p.name), "заметка встречи", text)
    ns = entities.ingest(text)
    people = sorted(set(ns + re.findall(r"(?:участник\w*|были|присутствовал\w*)\s*[:—-]\s*([^.\n]+)", text, re.I)))
    acts = [a.strip() for a in ACTION.findall(text)][:10]
    if acts:   # задачи из встречи — сразу в список дел
        import lists
        lists.command("добавь " + ", ".join(a.replace(",", " ") for a in acts) + " в список дел")
    meta = DIR / "meetings.jsonl"
    with meta.open("a", encoding="utf-8") as f:
        import json
        f.write(json.dumps({"date": str(dt.date.today()), "people": people, "actions": acts, "file": p.name}, ensure_ascii=False) + "\n")
    for m in re.finditer(r"я\s+(?:обещал\w*|пообещал\w*)\s+[^.\n]+", text, flags=re.I):
        entities.command("я" + m.group(0)[1:])
    return f"Заметку встречи сохранил ({p.name})" + (f", участники: {', '.join(ns)}" if ns else "") + \
        (f"; задач в дела: {len(acts)}." if acts else ".")


def insights(days: int = 30) -> str:
    files = sorted(DIR.glob("*.md"))[-20:]
    if not files:
        return "Заметок встреч пока нет. Скажите «итоги встречи: …»."
    body = "\n\n".join(f"### {p.stem}\n{p.read_text(encoding='utf-8')[-2500:]}" for p in files)
    if os.environ.get("ALTRON_SELFTEST"):
        return body[:200]
    import open_brain
    out, _ = open_brain.chat("notes", [{"role": "system", "content": "По заметкам нескольких встреч дай 3–6 выводов по-русски: повторяющиеся темы, "
                                                                     "кто чаще всего, что обещали и не сделали, риски. Только по данным."},
                                       {"role": "user", "content": body[-14000:] + "\n/no_think"}], max_tokens=500, temperature=0.2, timeout=90)
    return (out or "").strip() or "Мозг занят."


def command(text: str) -> str | None:
    t = text.strip()
    m = NOTE.match(t)
    if m:
        return note(m.group("y"))
    if INSIGHT.match(t.rstrip("?.!")):
        return insights()
    m = PREP.match(t.rstrip("?.!"))
    if m:
        return prep(m.group("x"))
    return None

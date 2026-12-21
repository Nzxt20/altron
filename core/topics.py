"""Отдельная сессия на каждую тему (треды) + история темы как контекст.

«тема: сайт портфолио» / «переключись на тему ютуб» / «вернись к теме сайт» → дальше реплики пишутся и в
memory/topics/<тема>/<дата>.md, и мозг видит историю ИМЕННО этой темы (а не общего дня).
«выйди из темы» — обратно в общий разговор; «мои темы» — список.
Без активной темы: если реплика явно про одну из тем (2+ ключевых слова), мозг получает хвост её истории (маршрутизация по тредам).
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "memory" / "topics"
CUR = DIR / "current.json"
# 21.12 nb125: голое «тема» — только с двоеточием/тире и не вопрос («тема видео какая лучше?» — не команда)
SET = re.compile(r"^(?:(?:новая тема|переключись на тему|вернись к теме|открой тему|давай про тему)\s*[:—–-]?|"
                 r"тема\s*[:—–-](?!.*\?\s*$))\s*(?P<x>.{2,60})$", re.I)
OFF = re.compile(r"^(выйди из темы|закрой тему|общий разговор|без темы)$", re.I)
LIST = re.compile(r"^(мои темы|какие темы|список тем)\??$", re.I)


def slug(s: str) -> str:
    return re.sub(r"[^\wё-]+", "-", s.lower()).strip("-")[:40] or "тема"


def current() -> dict | None:
    try:
        c = json.loads(CUR.read_text(encoding="utf-8"))
        return c if c.get("slug") else None
    except (OSError, ValueError):
        return None


def _meta(sl: str) -> dict:
    try:
        return json.loads((DIR / sl / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def set_topic(name: str) -> str:
    sl = slug(name)
    existing = [p.name for p in DIR.glob("*") if p.is_dir()]
    best = next((x for x in existing if x == sl or x.startswith(sl[:6]) or sl.startswith(x[:6])), None)
    sl = best or sl
    d = DIR / sl
    d.mkdir(parents=True, exist_ok=True)
    meta = _meta(sl) or {"name": name.strip(), "created": dt.datetime.now().isoformat(timespec="seconds"), "keywords": []}
    meta["keywords"] = sorted(set(meta.get("keywords", [])) | {w[:6] for w in re.findall(r"\w{4,}", name.lower())})
    meta["last"] = dt.datetime.now().isoformat(timespec="seconds")
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    CUR.write_text(json.dumps({"slug": sl, "name": meta["name"]}, ensure_ascii=False), encoding="utf-8")
    n = len(lines(sl, 1000))
    return f"Тема «{meta['name']}»" + (f": продолжаем, в истории {n} реплик." if best else ": новая, отдельная история.")


def record(who: str, text: str) -> None:
    c = current()
    if not c:
        return
    d = DIR / c["slug"]
    d.mkdir(parents=True, exist_ok=True)
    with (d / f"{dt.date.today()}.md").open("a", encoding="utf-8") as f:
        f.write(f"**{dt.datetime.now():%H:%M:%S} {who}:** {text.strip()}\n\n")
    if who != "Альтрон":
        meta = _meta(c["slug"])
        kw = set(meta.get("keywords", []))
        for w in re.findall(r"\w{5,}", text.lower())[:5]:
            kw.add(w[:6])
        meta["keywords"] = sorted(kw)[-60:]
        meta["last"] = dt.datetime.now().isoformat(timespec="seconds")
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def lines(sl: str, n: int = 12, assistant_name: str = "Альтрон") -> list[dict]:
    out = []
    for p in sorted((DIR / sl).glob("*.md"))[-7:]:
        for m in re.finditer(r"\*\*\S+ (.+?):\*\* (.*?)(?=\n\n\*\*|\Z)", p.read_text(encoding="utf-8"), flags=re.S):
            out.append({"role": "assistant" if m.group(1) == assistant_name else "user", "content": m.group(2).strip()[:1500]})
    return out[-n:]


def route(text: str) -> tuple[str, list[dict]] | None:
    """Без активной темы: самая подходящая тема (2+ ключевых слова) и её хвост."""
    ws = {w[:6] for w in re.findall(r"\w{4,}", text.lower())}
    best, score = None, 1
    for p in DIR.glob("*/meta.json"):
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        s = len(ws & set(m.get("keywords", [])))
        if s > score:
            best, score = (p.parent.name, m.get("name", p.parent.name)), s
    if not best:
        return None
    return best[1], lines(best[0], 6)


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if OFF.match(t):
        CUR.unlink(missing_ok=True)
        return "Вышел из темы, общий разговор."
    if LIST.match(t):
        rows = []
        for p in sorted(DIR.glob("*/meta.json")):
            m = json.loads(p.read_text(encoding="utf-8"))
            rows.append(f"• {m.get('name')} (последний раз {m.get('last', '')[:10]})")
        c = current()
        return ("\n".join(rows) + (f"\nСейчас: {c['name']}" if c else "")) if rows else "Тем пока нет. Скажите «тема: …»."
    m = SET.match(t)
    if m:
        DIR.mkdir(parents=True, exist_ok=True)
        return set_topic(m.group("x"))
    return None

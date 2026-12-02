"""Память как файловая система (инструмент Memory(path), виртуальная ФС контекста — как Letta/Claude memory tool).

Пути:  /facts  /facts/core  /facts/expired  /pending  /entities  /entities/<Имя>  /goals  /lists  /lists/<имя>
       /skills  /skills/<имя>  /standing  /places  /dialogs  /dialogs/<дата>  /topics  /docs  /code  /meetings  /soul
Команды: «память ls /entities», «память cat /entities/Ахмад», «память grep сайт /facts».
Тот же инструмент доступен внешним агентам через memory_mcp (memory_path).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory"
CMD = re.compile(r"^(?:память|memory)\s+(?P<op>ls|cat|grep|покажи|найди)\s*(?P<a>.*)$", re.I)
ROOTS = ["facts", "pending", "entities", "goals", "lists", "skills", "standing", "places", "dialogs", "topics", "docs",
         "code", "meetings", "soul"]


def _json(p: Path, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def ls(path: str = "/") -> list[str]:
    parts = [x for x in path.strip("/").split("/") if x]
    if not parts:
        return [f"/{r}" for r in ROOTS]
    top = parts[0]
    if top == "facts":
        return ["/facts/core", "/facts/expired", "/facts/all"]
    if top == "entities":
        return [f"/entities/{e['name']}" for e in _json(MEM / "entities.json", {}).values()]
    if top == "lists":
        return [f"/lists/{k}" for k in _json(MEM / "lists.json", {})]
    if top == "skills":
        return [f"/skills/{p.parent.name}" for p in sorted((MEM / "skills").glob("*/SKILL.md"))]
    if top == "dialogs":
        return [f"/dialogs/{p.stem}" for p in sorted((MEM / "dialogs").glob("*.md"))[-30:]]
    if top == "meetings":
        return [f"/meetings/{p.stem}" for p in sorted((MEM / "meetings").glob("*.md"))]
    if top == "topics":
        return [f"/topics/{p.name}" for p in sorted((MEM / "topics").glob("*")) if p.is_dir()]
    if top in ("docs", "code"):
        import brain
        with brain._lock, brain._db() as con:
            rows = con.execute("SELECT DISTINCT source FROM docs WHERE kind=? LIMIT 200", ("doc" if top == "docs" else "code",)).fetchall()
        return [f"/{top}{r[0] if r[0].startswith('/') else '/' + r[0]}" for r in rows]
    return [f"/{top}"]


def cat(path: str, limit: int = 6000) -> str:
    parts = [x for x in path.strip("/").split("/") if x]
    if not parts:
        return "\n".join(ls("/"))
    top, rest = parts[0], "/".join(parts[1:])
    import brain
    if top == "facts":
        if rest == "core":
            fx = brain.core_facts()
        elif rest == "expired":
            fx = [f for f in brain.facts(all=True) if not brain.alive(f)]
        else:
            fx = brain.facts()
        return "\n".join(f"- {f['text']} [{f.get('source', '')}, {f.get('ts', '')[:10]}]" for f in fx)[-limit:]
    if top == "pending":
        return "\n".join(f"- {f['text']} [{f.get('source')}]" for f in brain.pending())
    if top == "entities":
        import entities
        e = entities.find(rest) if rest else None
        return entities.card(e) if e else "\n".join(ls("/entities"))
    if top == "goals":
        import goals
        return goals.command("мои цели") or ""
    if top == "lists":
        import lists
        return lists.show(rest) if rest else lists.command("мои списки") or ""
    if top == "skills":
        p = MEM / "skills" / rest / "SKILL.md"
        return p.read_text(encoding="utf-8")[:limit] if rest and p.exists() else "\n".join(ls("/skills"))
    if top == "standing":
        import standing
        return standing.command("мои намерения") or ""
    if top == "places":
        import places
        return places.command("что где лежит") or ""
    if top in ("dialogs", "meetings"):
        p = MEM / top / f"{rest}.md"
        return p.read_text(encoding="utf-8")[-limit:] if rest and p.exists() else "\n".join(ls(f"/{top}"))
    if top == "soul":
        p = MEM / "owner" / "SOUL.md"
        return p.read_text(encoding="utf-8") if p.exists() else "SOUL.md ещё не написан (ночью напишу сам)."
    if top in ("docs", "code"):
        src = "/" + rest if top == "docs" else rest
        with brain._lock, brain._db() as con:
            rows = con.execute("SELECT title, text FROM docs WHERE kind=? AND (source=? OR source=?) ORDER BY id LIMIT 30",
                               ("doc" if top == "docs" else "code", src, rest)).fetchall()
        return "\n\n".join(f"[{t}]\n{x}" for t, x in rows)[:limit] or "\n".join(ls(f"/{top}"))
    return f"Нет такого пути: {path}"


def grep(pattern: str, path: str = "/") -> str:
    rx = re.compile(re.escape(pattern), re.I)
    paths = [path] if path.strip("/") else [f"/{r}" for r in ("facts", "entities", "goals", "lists", "standing", "places")]
    out = []
    for p in paths:
        for line in cat(p, 100000).splitlines():
            if rx.search(line):
                out.append(f"{p}: {line.strip()[:200]}")
    return "\n".join(out[:40]) or "Ничего."


def command(text: str) -> str | None:
    m = CMD.match(text.strip())
    if not m:
        return None
    op, a = m.group("op").lower(), m.group("a").strip()
    if op == "ls":
        return "\n".join(ls(a or "/"))
    if op in ("cat", "покажи"):
        return cat(a or "/")[:3000]
    parts = a.split()
    path = parts[-1] if len(parts) > 1 and parts[-1].startswith("/") else "/"
    return grep(" ".join(parts[:-1]) if path != "/" else a, path)

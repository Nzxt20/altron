"""«Второй мозг» в markdown (Obsidian-совместимый, как vault в Khoj/Basic Memory).

Папка: config.yaml → vault (например, хранилище Obsidian), иначе memory/vault.
Туда пишутся с frontmatter: «Факты о хозяине.md», «Цели.md», «Намерения.md», «Уроки.md» (помечены altron: generated).
Обратно: любые свои .md в этой папке (заметки хозяина) индексируются в долгую память (kind «vault»),
и Альтрон отвечает по ним с указанием файла.
Команды: «синхронизируй второй мозг» / «обнови второй мозг» / «где второй мозг». Ночью — из memory_tidy.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "cache" / "vault_index.json"
ASK_SYNC = re.compile(r"(синхронизируй|обнови|сохрани)\s+(мой\s+|свой\s+)?(второй мозг|obsidian|обсидиан|хранилище заметок)", re.I)
ASK_WHERE = re.compile(r"^(где|покажи)\s+(мой\s+|твой\s+)?(второй мозг|obsidian|обсидиан)", re.I)


def folder() -> Path:
    try:
        p = (yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}).get("vault")
    except OSError:
        p = None
    return Path(p).expanduser() if p else ROOT / "memory" / "vault"


def _write(path: Path, title: str, body: str) -> None:
    now = dt.datetime.now().isoformat(timespec="seconds")
    path.write_text(f"---\ntitle: {title}\naltron: generated\nupdated: {now}\n---\n\n# {title}\n\n{body.strip()}\n", encoding="utf-8")


def export() -> int:
    import brain
    v = folder()
    v.mkdir(parents=True, exist_ok=True)
    n = 0
    fx = brain.facts()
    _write(v / "Факты о хозяине.md", "Факты о хозяине", "\n".join(
        f"- {f['text']} ({f.get('ts', '')[:10]}{', до ' + f['until'] if f.get('until') else ''})"
        + (" " + " ".join("#" + t.replace(" ", "_") for t in f.get("tags", [])) if f.get("tags") else "") for f in fx) or "_пусто_")
    n += 1
    try:
        import goals
        rows = [r for r in goals.load() if r.get("status") == "active"]
        _write(v / "Цели.md", "Цели", "\n\n".join(
            f"## {r['title']}\n" + "\n".join(f"- [{'x' if s['done'] else ' '}] {s['text']}" for s in r["steps"]) for r in rows) or "_нет целей_")
        n += 1
    except Exception:  # noqa: BLE001
        pass
    try:
        import standing
        _write(v / "Намерения.md", "Постоянные намерения", "\n".join(
            f"- когда «{r['trigger']}» → {r['note']}" for r in standing.active()) or "_нет_")
        n += 1
    except Exception:  # noqa: BLE001
        pass
    try:
        import lists
        db = lists.load()
        _write(v / "Списки.md", "Списки", "\n\n".join(
            f"## {k}\n" + "\n".join(f"- [{'x' if i.get('done') else ' '}] {i['text']}" for i in items) for k, items in db.items()) or "_нет_")
        n += 1
    except Exception:  # noqa: BLE001
        pass
    try:
        import entities
        n += entities.wiki(v)
    except Exception:  # noqa: BLE001
        pass
    for src, title in ((ROOT / "memory" / "owner" / "SOUL.md", "SOUL"), (ROOT / "memory" / "owner" / "profile.md", "USER"),
                       (ROOT / "memory" / "PLAYBOOK.md", "PLAYBOOK"), (ROOT / "memory" / "owner" / "patterns.md", "Привычки")):
        if src.exists():
            _write(v / f"{title}.md", title, src.read_text(encoding="utf-8"))
            n += 1
    try:   # MEMORY.md — ядро памяти, как у Claude/Letta
        _write(v / "MEMORY.md", "MEMORY (ядро)", "\n".join(f"- {f['text']}" for f in brain.core_facts()) or "_пусто_")
        n += 1
    except Exception:  # noqa: BLE001
        pass
    lessons = ROOT / "memory" / "chat_lessons.txt"
    if lessons.exists():
        _write(v / "Уроки.md", "Уроки Альтрона", lessons.read_text(encoding="utf-8"))
        n += 1
    return n


def import_notes(limit: int = 400) -> int:
    """Свои заметки хозяина (.md без altron: generated) → долгая память. Только новые и изменённые."""
    import brain
    v = folder()
    if not v.exists():
        return 0
    try:
        seen = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    n = 0
    for p in sorted(v.rglob("*.md"))[:limit]:
        if any(part.startswith(".") for part in p.relative_to(v).parts) or p.relative_to(v).parts[0] == "wiki":
            continue
        key, mt = str(p.relative_to(v)), int(p.stat().st_mtime)
        if seen.get(key) == mt:
            continue
        try:
            text = p.read_text(encoding="utf-8")[:200000]
        except (OSError, UnicodeDecodeError):
            continue
        seen[key] = mt
        if "altron: generated" in text[:300]:
            continue
        n += brain.add("vault", key, p.stem, text)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(seen, ensure_ascii=False), encoding="utf-8")
    return n


def sync() -> str:
    a = export()
    b = import_notes()
    return f"Второй мозг обновлён: {__import__('ru_plural').pl(a, 'файл', 'файла', 'файлов')} записал, {__import__('ru_plural').pl(b, 'новый кусок', 'новых куска', 'новых кусков')} из ваших заметок в памяти. Папка: {folder()}"


def command(text: str) -> str | None:
    t = text.strip()
    if ASK_SYNC.search(t):
        return sync()
    if ASK_WHERE.search(t):
        return (f"Второй мозг лежит в {folder()} (markdown, открывается в Obsidian как хранилище). "
                "Свою папку можно указать в config.yaml: vault: ~/путь.")
    return None

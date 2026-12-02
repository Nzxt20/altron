"""Библиотека всего, что создал Альтрон: отчёты, исследования, видео, сайты/проекты, навыки, фото дневника.

«библиотека» / «что ты создал» — последние 20; «найди в библиотеке X» — поиск по названию/описанию.
Индекс memory/library.json; ночью — обновление и запись в долгую память (kind «artifact»).
Фото в дневник: «добавь фото в дневник ~/Desktop/x.jpg [подпись]» → memory/diary/photos/<дата>/, текст с фото (OCR) — в память.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "memory" / "library.json"
HOME = Path.home()
SOURCES = [("отчёт", ROOT / "reports", "*.md"), ("видео", ROOT / "videos", "**/final.mp4"),
           ("навык", ROOT / "memory" / "skills", "*/SKILL.md"), ("проект", HOME / "Altron-code", "*/"),
           ("фото", ROOT / "memory" / "diary" / "photos", "**/*.jpg"), ("встреча", ROOT / "memory" / "meetings", "*.md")]
LIST = re.compile(r"^(библиотека|что ты (создал|сделал за всё время)|мои созданные файлы)\??$", re.I)
FIND = re.compile(r"^найди в библиотеке\s+(?P<q>.+)$", re.I)
PHOTO = re.compile(r"^добавь фото в дневник\s+(?P<p>[~/]\S+)(?:\s+(?P<c>.+))?$", re.I)


def scan() -> list[dict]:
    rows = []
    for kind, base, pat in SOURCES:
        if not base.exists():
            continue
        for p in base.glob(pat):
            try:
                st = p.stat()
            except OSError:
                continue
            title = p.parent.name if p.name in ("final.mp4", "SKILL.md") else p.stem if p.is_file() else p.name
            desc = ""
            if p.suffix == ".md":
                try:
                    desc = re.sub(r"\s+", " ", p.read_text(encoding="utf-8", errors="ignore")[:300])
                except OSError:
                    pass
            rows.append({"kind": kind, "title": title, "path": str(p), "mtime": int(st.st_mtime), "desc": desc[:200]})
    rows.sort(key=lambda r: -r["mtime"])
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(rows[:3000], ensure_ascii=False), encoding="utf-8")
    return rows


def index_memory(limit: int = 200) -> int:
    import brain
    n = 0
    for r in scan()[:limit]:
        n += brain.add("artifact", r["path"], f"{r['kind']}: {r['title']}", f"{r['kind']} «{r['title']}» — {r['path']}. {r['desc']}")
    return n


def load() -> list[dict]:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return scan()


def add_photo(path: str, caption: str = "") -> str:
    src = Path(path).expanduser()
    if not src.exists():
        return f"Нет файла {src}"
    d = ROOT / "memory" / "diary" / "photos" / str(dt.date.today())
    d.mkdir(parents=True, exist_ok=True)
    dst = d / src.name
    shutil.copy2(src, dst)
    text = ""
    try:
        import screen
        text = " ".join(t for t, _ in screen.ocr(dst))[:1500]
    except Exception:  # noqa: BLE001
        pass
    import brain
    brain.add("diary", str(dst), f"фото {dt.date.today()}", f"Фото в дневнике {dt.date.today()}: {caption}. {('Текст на фото: ' + text) if text else ''}")
    return f"Фото добавил в дневник ({dst.name})" + (f", подпись: {caption}" if caption else "") + "."


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    m = PHOTO.match(t)
    if m:
        return add_photo(m.group("p"), m.group("c") or "")
    if LIST.match(t):
        rows = scan()[:20]
        return "Создано мной (последнее):\n" + "\n".join(f"• {r['kind']}: {r['title']} ({dt.date.fromtimestamp(r['mtime'])})" for r in rows) if rows else "Пока пусто."
    m = FIND.match(t)
    if m:
        ws = [w.lower() for w in re.findall(r"\w{3,}", m.group("q"))]
        hit = [r for r in load() if all(w[:5] in (r["title"] + " " + r["desc"]).lower() for w in ws)][:10]
        return "\n".join(f"• {r['kind']}: {r['title']} — {r['path']}" for r in hit) or "В библиотеке такого нет."
    return None

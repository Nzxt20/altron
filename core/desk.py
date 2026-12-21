"""Рабочий стол агента: записки-задачи на экране, дашборд очереди агентов, картинка-расписание дня.

«покажи доску» / «рабочий стол» → reports/desk.html (записки: цели, дела, канбан, ночная очередь, обещания) — открывается в браузере.
«очередь агентов» / «дашборд агентов» → reports/agents.html: фоновые агенты (orchestra), задачи по расписанию, ночная очередь.
«картинка расписания» / «расписание дня картинкой» → reports/day-<дата>.png (локально, Pillow; календарь + напоминания + задачи).
  Через API картинок (OpenAI) — если в config.yaml есть openai_key и сказать «красивую картинку расписания».
Страницы обновляются при каждом вызове; автообновление каждые 60 с.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory"
REP = ROOT / "reports"
DESK = re.compile(r"^(покажи доску|рабочий стол|доска записок|мои записки)\??$", re.I)
AGENTS = re.compile(r"^(очередь агентов|дашборд агентов|что делают агенты|фоновые агенты)\??$", re.I)
IMG = re.compile(r"^(?:(красивую)\s+)?(?:картинк\w+ расписания|расписание дня картинкой|нарисуй расписание дня)\??$", re.I)
COLORS = ["#fff59d", "#ffcc80", "#a5d6a7", "#90caf9", "#f48fb1", "#ce93d8"]


def _j(p: Path, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def notes() -> list[tuple[str, list[str]]]:
    out = []
    try:
        import goals
        for r in [g for g in goals.load() if g.get("status") == "active"]:
            out.append((f"🎯 {r['title']}", [("✅ " if s["done"] else "▫️ ") + s["text"] for s in r["steps"]]))
    except Exception:  # noqa: BLE001
        pass
    for k, items in _j(MEM / "lists.json", {}).items():
        open_ = [i["text"] for i in items if not i.get("done")]
        if open_:
            out.append((f"📝 {k}", open_[:12]))
    kb = _j(MEM / "kanban.json", {}).get("items", {})
    for name, p in kb.items():
        tasks = p.get("tasks", []) if isinstance(p, dict) else []
        if tasks:
            out.append((f"📌 {name}", [f"[{t.get('col', '')}] {t.get('title') or t.get('text', '')}" for t in tasks if t.get("col") != "готово"][:12]))
    nq = [x for x in _j(MEM / "night_queue.json", []) if x.get("status") in ("ждёт", "в работе")]
    if nq:
        out.append(("🌙 ночью сделаю", [x["text"] for x in nq][:10]))
    try:
        import entities
        prom = [f"{e['name']}: {p['text']}" for e in entities.load().values() for p in e.get("promises", []) if not p.get("done")]
        if prom:
            out.append(("🤝 обещания", prom[:10]))
    except Exception:  # noqa: BLE001
        pass
    return out


def _page(title: str, body: str) -> str:
    return (f"<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=60><title>{title}</title>"
            "<style>body{font:15px -apple-system,sans-serif;background:#2b2b2b;margin:20px;color:#222}"
            ".wall{display:flex;flex-wrap:wrap;gap:18px}.n{width:260px;min-height:160px;padding:14px;box-shadow:3px 4px 10px #0006;"
            "transform:rotate(-1deg)}.n:nth-child(2n){transform:rotate(1.2deg)}h2{font-size:16px;margin:0 0 8px}ul{margin:0;padding-left:16px}"
            "table{border-collapse:collapse;background:#fff}td,th{border:1px solid #ccc;padding:6px 10px}h1{color:#eee}</style>"
            f"<h1>{title}</h1>{body}<p style=color:#aaa>обновлено {dt.datetime.now():%d.%m %H:%M}</p>")


def desk() -> Path:
    cards = "".join(f"<div class=n style=background:{COLORS[i % len(COLORS)]}><h2>{html.escape(t)}</h2><ul>" +
                    "".join(f"<li>{html.escape(x)}</li>" for x in items) + "</ul></div>" for i, (t, items) in enumerate(notes()))
    REP.mkdir(exist_ok=True)
    p = REP / "desk.html"
    p.write_text(_page("Рабочий стол Альтрона", f"<div class=wall>{cards or '<p style=color:#eee>Записок нет</p>'}</div>"), encoding="utf-8")
    return p


def agents_page() -> Path:
    rows = []
    runs = _j(MEM / "bg_runs.json", {})
    for k, r in (runs.items() if isinstance(runs, dict) else enumerate(runs)):
        if isinstance(r, dict):
            rows.append(("агент", str(r.get("role") or r.get("name") or k), str(r.get("status", "")), str(r.get("task") or r.get("goal") or "")[:120],
                         time.strftime("%d.%m %H:%M", time.localtime(r.get("started") or r.get("at") or 0))))
    for t in _j(MEM / "tasks_sched.json", []):
        rows.append(("расписание", t.get("kind", ""), "ждёт", t.get("cmd", "")[:120], time.strftime("%d.%m %H:%M", time.localtime(t.get("at") or 0))))
    for x in _j(MEM / "night_queue.json", []):
        rows.append(("ночь", "", x.get("status", ""), x.get("text", "")[:120], ""))
    body = "<table><tr><th>Вид</th><th>Кто</th><th>Статус</th><th>Задача</th><th>Время</th></tr>" + \
        "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>"
    p = REP / "agents.html"
    REP.mkdir(exist_ok=True)
    p.write_text(_page("Очередь агентов и задач", body), encoding="utf-8")
    return p


def day_items() -> list[str]:
    items = []
    if not os.environ.get("ALTRON_SELFTEST"):
        try:
            import apple_pim
            for sec, title, _, allday in apple_pim.events(dt.date.today()):
                items.append(("весь день" if allday else f"{sec // 3600:02d}:{sec % 3600 // 60:02d}") + f" {title}")
        except Exception:  # noqa: BLE001
            pass
    try:
        import skills
        today = dt.date.today()
        for r in skills._load():
            at = dt.datetime.fromtimestamp(r.get("at", 0))
            if at.date() == today:
                items.append(f"{at:%H:%M} 🔔 {r.get('text', '')}")
    except Exception:  # noqa: BLE001
        pass
    for t in _j(MEM / "tasks_sched.json", []):
        at = dt.datetime.fromtimestamp(t.get("at") or 0)
        if at.date() == dt.date.today():
            items.append(f"{at:%H:%M} ⚙️ {t.get('cmd', '')}")
    return sorted(items)


def day_image() -> Path:
    from PIL import Image, ImageDraw, ImageFont
    items = day_items() or ["Свободный день"]
    W, H = 1080, 220 + 70 * len(items)
    im = Image.new("RGB", (W, H), "#101820")
    d = ImageDraw.Draw(im)
    def font(sz):
        for f in ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/System/Library/Fonts/Helvetica.ttc"):
            try:
                return ImageFont.truetype(f, sz)
            except OSError:
                continue
        return ImageFont.load_default()
    days = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
    d.text((60, 50), f"{days[dt.date.today().weekday()]}, {dt.date.today():%d.%m.%Y}", fill="#f2aa4c", font=font(54))
    for i, x in enumerate(items):
        y = 160 + 70 * i
        d.rounded_rectangle((50, y, W - 50, y + 58), 14, fill="#1f2d3a")
        d.text((75, y + 12), x[:60], fill="#ffffff", font=font(32))
    p = REP / f"day-{dt.date.today()}.png"
    REP.mkdir(exist_ok=True)
    im.save(p)
    return p


def day_image_api() -> str:
    import yaml
    key = (yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}).get("openai_key")
    if not key:
        return "Для красивой картинки через API нужен ключ OpenAI в config.yaml (openai_key). Сделал обычную: " + str(day_image())
    import base64
    import httpx
    prompt = "Минималистичный постер-расписание дня, крупный читаемый русский текст: " + "; ".join(day_items()[:8])
    r = httpx.post("https://api.openai.com/v1/images/generations", headers={"Authorization": f"Bearer {key}"},
                   json={"model": "gpt-image-1", "prompt": prompt, "size": "1024x1536"}, timeout=120)
    r.raise_for_status()
    p = REP / f"day-{dt.date.today()}-ai.png"
    p.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))
    return str(p)


def _open(p: Path) -> None:
    if not os.environ.get("ALTRON_SELFTEST"):
        subprocess.run(["open", str(p)], check=False)


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if DESK.match(t):
        p = desk()
        _open(p)
        return f"Открыл рабочий стол с записками ({__import__('ru_plural').pl(len(notes()), 'записка', 'записки', 'записок')})."
    if AGENTS.match(t):
        p = agents_page()
        _open(p)
        return "Открыл очередь агентов и задач."
    m = IMG.match(t)
    if m:
        if m.group(1):
            return day_image_api()
        p = day_image()
        _open(p)
        return f"Расписание дня картинкой: {p.name}."
    return None

"""Открытые учебники Wikibooks в память Альтрона (21.12.2026 ночью, hub: «ищи ещё открытые источники... Wikibooks по одному потоку»).

Только настоящие тексты: страницы книг en.wikibooks.org через их API (TextExtracts, простой текст), лицензия CC BY-SA 4.0.
Один поток, пауза между запросами; сайт просит ждать (429, Retry-After) — ждём; просит слишком часто — заканчиваем, а не давим.
Одно знание = кусок до ~1100 знаков с шапкой «Wikibooks, книга: раздел». Без векторов, как остальные learn_*.py.

  venv/bin/python tools/learn_wikibooks.py            — лить (повторный запуск продолжает: cache/learn_wikibooks.json)
  venv/bin/python tools/learn_wikibooks.py --plan     — сколько страниц у каждой книги, базу не трогать
  venv/bin/python tools/learn_wikibooks.py --check    — находятся ли куски по вопросам
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "tools"))
import learn_github as G  # noqa: E402  (knowledge — нарезка, polite — пауза, INJECT)

STATE = ROOT / "cache" / "learn_wikibooks.json"
API = "https://en.wikibooks.org/w/api.php"
UA = {"User-Agent": "AltronKnowledge/1.0 (local personal assistant; polite single-thread fetch)"}
TODAY = dt.date.today().isoformat()
PAUSE = 1.5

# (книга, kind, сколько страниц максимум) — направления хозяина: программирование, графика и 3D, веб, системы, бизнес
BOOKS = [(b, "code", 400) for b in (
    "Python Programming", "Non-Programmer's Tutorial for Python 3", "Bash Shell Scripting", "Git", "Structured Query Language", "SQL Exercises",
    "JavaScript", "C Programming", "C++ Programming", "Java Programming", "Haskell", "Ruby Programming", "PHP Programming", "Lua Programming",
    "Go Programming", "Rust for the Novice Programmer", "Regular Expressions", "Algorithms", "Data Structures", "Algorithm Implementation",
    "Introduction to Software Engineering", "Computer Programming", "Cascading Style Sheets", "HyperText Markup Language", "Web Development",
    "OpenGL Programming", "GLSL Programming", "Cg Programming", "Blender 3D: Noob to Pro", "Blender 3D: HotKeys", "LaTeX", "Linux Guide",
    "Guide to Unix", "Ad Hoc Data Analysis From The Unix Command Line", "A Quick Introduction to Unix", "Communication Networks",
    "Computer Networks", "Cryptography", "Security Architecture and Design", "Operating System Design", "XML - Managing Data Exchange",
    "Programming Fundamentals", "Introduction to Computer Information Systems", "Applied Programming", "Fundamentals of Computer Programming",
    "Professionalism", "Game Creation with the Unity Game Engine", "GIMP", "Inkscape", "Movie Making Manual", "Video Production",
)] + [(b, "wiki", 200) for b in (
    "Business Strategy", "Entrepreneurship", "Marketing", "E-Commerce and E-Business", "Principles of Economics", "Project Management",
    "Management", "Basic Book Design", "Typography", "Graphic Design", "Digital Photography", "History of Islam", "Islam",
)]


def api(cl, **params) -> dict | None:
    """Один запрос. 429/5xx — ждём, сколько просит сайт; 5 отказов подряд — None (уходим, не давим)."""
    for attempt in range(5):
        try:
            r = cl.get(API, params={"format": "json", "formatversion": 2, **params})
            if r.status_code == 429 or r.status_code >= 500:
                wait = min(300, int(r.headers.get("Retry-After") or 30 * (attempt + 1)))
                print(f"    сайт просит подождать {wait} с", flush=True)
                time.sleep(wait)
                continue
            time.sleep(PAUSE)
            return r.json()
        except Exception:  # noqa: BLE001
            time.sleep(5 * (attempt + 1))
    return None


def pages(cl, book: str, most: int) -> list[str]:
    out, cont = [book], {}
    while len(out) < most:
        d = api(cl, action="query", list="allpages", apprefix=book + "/", aplimit=500, apfilterredir="nonredirects", **cont)
        if not d:
            break
        out += [p["title"] for p in d.get("query", {}).get("allpages", [])]
        cont = d.get("continue") or {}
        if not cont:
            break
    return out[:most]


def text_of(cl, title: str) -> str:
    d = api(cl, action="query", prop="extracts", explaintext=1, exsectionformat="wiki", titles=title, redirects=1)
    if not d:
        return ""
    ps = d.get("query", {}).get("pages", [])
    t = (ps[0].get("extract") or "") if ps else ""
    t = re.sub(r"^(=+)\s*(.+?)\s*\1\s*$", lambda m: "#" * len(m.group(1)) + " " + m.group(2), t, flags=re.M)   # == Раздел == → ## Раздел
    return t


def run(plan: bool) -> None:
    import httpx

    import brain
    brain.embed = lambda texts: None   # без векторов: только слова
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"done": [], "added": 0}
    done = set(st["done"])

    import learn_github as G

    def add(kind, source, title, text, origin) -> int:
        return G.BATCH.add(kind, source, title, text, origin)   # пачками, с wal_checkpoint

    def save() -> None:
        st["done"] = sorted(done)
        STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")

    print(f"из Wikibooks уже: {st['added']}", flush=True)
    with httpx.Client(timeout=40, follow_redirects=True, headers=UA) as cl:
        for book, kind, most in BOOKS:
            if f"book:{book}" in done:
                continue
            G.polite()
            titles = pages(cl, book, most)
            if plan:
                print(f"  {book}: страниц {len(titles)}", flush=True)
                continue
            if len(titles) < 3:
                print(f"  {book}: книги нет или она пустая — пропуск", flush=True)
                done.add(f"book:{book}")
                save()
                continue
            n, fails, seen = 0, 0, set()
            for t in titles:
                if t in done:
                    continue
                G.polite()
                text = text_of(cl, t)
                if not text:
                    fails += 1
                    if fails >= 5:
                        print(f"  {book}: сайт не отвечает — заканчиваю, следующий запуск продолжит", flush=True)
                        save()
                        return
                    continue
                fails = 0
                part = t[len(book) + 1:] if t.startswith(book + "/") else "Введение"
                src = "https://en.wikibooks.org/wiki/" + t.replace(" ", "_")
                for title, chunk in G.knowledge(text, f"Wikibooks, {book}", part):
                    body = chunk.split("\n", 1)[-1].strip()[:400]
                    if body in seen or G.INJECT.search(chunk):
                        continue
                    seen.add(body)
                    n += add(kind, src, f"Wikibooks {book}: {title}"[:160], chunk, f"wikibooks {TODAY} лицензия:CC-BY-SA-4.0")
                done.add(t)
            done.add(f"book:{book}")
            st["added"] += n
            save()
            print(f"  {book}: страниц {len(titles)}, знаний +{n}; из Wikibooks всего {st['added']}", flush=True)
    print(f"готово: из Wikibooks всего {st['added']}", flush=True)


def check() -> None:
    import brain
    qs = ["python list comprehension wikibooks", "bash shell scripting conditional", "git branch merge", "sql join tables", "blender noob to pro modeling",
          "opengl shader tutorial", "glsl vertex shader", "business strategy swot", "typography kerning", "regular expressions syntax"]
    ok = 0
    for q in qs:
        got = [str(g.get("text") if isinstance(g, dict) else g) for g in (brain.quick(q, k=8) or [])]
        got = [g for g in got if g.startswith("Wikibooks")]
        ok += bool(got)
        print(f"{'✅' if got else '❌'} {q[:40]:<40} {(got[0] if got else '—')[:100]!r}")
    print(f"найдено {ok}/{len(qs)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    check() if a.check else run(a.plan)

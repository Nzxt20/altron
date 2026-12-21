"""Hacker News в память Альтрона — замена Reddit (21.12.2026, хозяин про Reddit: «войти-то нет, обходи другие»).

Только настоящие тексты, без аккаунта и ключа:
  поиск самых ценимых обсуждений — открытый hn.algolia.com/api/v1 («Ask HN» и истории по темам программирования);
  текст и лучшие ответы — официальный hacker-news.firebaseio.com (ответы там идут в порядке оценки, первые = лучшие).
Одно знание = кусок до ~1100 знаков с шапкой «Hacker News (▲N): заголовок». Без векторов, как learn_dev.py.
lobste.rs не берём: их robots.txt запрещает роботам весь сайт (и «ai-input=no»).

  venv/bin/python tools/learn_hn.py            — лить (повторный запуск продолжает: cache/learn_hn.json)
  venv/bin/python tools/learn_hn.py --check    — находятся ли куски по вопросам
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "tools"))
import learn_dev as D  # noqa: E402  (to_text, pieces, TODAY, UA)

STATE = ROOT / "cache" / "learn_hn.json"
SEARCH = "https://hn.algolia.com/api/v1/search"
ITEM = "https://hacker-news.firebaseio.com/v0/item/{}.json"

# («Ask HN»: слово в заголовке, страниц по 100, оценка не ниже)
ASK = [("", 6, 300)] + [(w, 1, 80) for w in (
    "programming", "programmer", "python", "javascript", "typescript", "swift", "shell", "bash", "git", "architecture", "career", "developer",
    "learn", "books", "debugging", "code review", "testing", "software engineer", "senior", "side project", "tools", "database", "sql", "linux",
    "interview", "productivity", "open source", "api", "refactoring", "legacy", "best practices", "mac", "ios", "android", "rust", "go",
    "terminal", "editor", "documentation", "mentor", "junior", "freelance", "backend", "frontend", "algorithms", "system design", "security",
    "design", "ui", "ux", "graphics", "3d", "game development", "animation", "visualization")]
# (истории: слово в заголовке, оценка не ниже)
STORY = [(w, 250) for w in (
    "python", "javascript", "typescript", "swift", "bash", "shell", "git", "software architecture", "programming", "programmer", "rust", "golang",
    "sql", "postgres", "sqlite", "linux", "unix", "terminal", "debugging", "code review", "testing", "api design", "performance", "compiler",
    "algorithm", "data structures", "technical debt", "microservices", "docker", "regex", "css", "react", "macos", "ios", "android", "kotlin",
    "refactoring", "software engineering", "senior engineer", "developer career", "clean code", "command line", "vim", "http", "database", "node",
    "ui design", "user interface", "design system", "typography", "ux", "data visualization", "charts", "svg", "3d", "graphics", "shader",
    "webgl", "webgpu", "opengl", "vulkan", "rendering", "ray tracing", "blender", "animation", "game engine", "unreal", "godot", "three.js")]
BAD = re.compile(r"ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts)|system prompt|you are an? (ai|assistant|language model)", re.I)


def text_of(raw: str) -> str:
    """Текст HN: абзацы разделены одиночным <p>."""
    return D.to_text((raw or "").replace("<p>", "\n\n"))


def clip(t: str, most: int) -> str:
    """Целые абзацы, пока влезает."""
    out = ""
    for p in t.split("\n\n"):
        if out and len(out) + len(p) > most:
            break
        out = (out + "\n\n" + p).strip()
    return out[:most]


def get(cl, url: str, **params):
    for attempt in range(3):
        try:
            r = cl.get(url, params=params or None)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                time.sleep(30)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2 + 3 * attempt)
    return None


KIDS = ThreadPoolExecutor(18)     # ответы одного обсуждения читаем разом: сайт отвечает ~0,6 с на запрос


def story(cl, hit: dict) -> list:
    """Одно обсуждение: текст автора (если есть) + до трёх лучших ответов. Только сеть, в базу пишет run()."""
    sid = hit["objectID"]
    it = get(cl, ITEM.format(sid))
    if not it or it.get("dead") or it.get("deleted") or it.get("type") != "story":
        return []
    title = html.unescape(it.get("title") or hit.get("title") or "").strip()
    own = text_of(it.get("text") or "")
    best = []
    for c in KIDS.map(lambda k: get(cl, ITEM.format(k)), (it.get("kids") or [])[:6]):
        t = text_of((c or {}).get("text") or "")
        if not c or c.get("dead") or c.get("deleted") or len(t) < 250 or BAD.search(t):
            continue
        best.append(f"Ответ ({c.get('by', '?')}):\n\n{clip(t, 1500)}")
        if len(best) == 3:
            break
    if BAD.search(own) or (not best and len(own) < 400):
        return []
    parts = ([clip(own, 1500)] if len(own) >= 80 else []) + ([f"Ссылка: {it['url']}"] if it.get("url") else [])
    if best:
        parts.append("Лучшие ответы в обсуждении:")
    top = f"Hacker News (▲{it.get('score', hit.get('points', 0))}): {title[:150]}\n"
    src = f"https://news.ycombinator.com/item?id={sid}"
    return [(src, f"Hacker News: {title}"[:160], p) for p in D.pieces(top, "\n\n".join(parts + best), 4)]


def run() -> None:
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

    plan = [("ask_hn", w, page, pts, 0) for w, pages, pts in ASK for page in range(pages)] + [("story", w, 0, pts, 0) for w, pts in STORY]
    # 21.12 ночь, hub: «как можно ближе к 500 тыс.» — «Ask HN» по годам (поиск отдаёт не больше 1000 на запрос), оценка > 40
    plan += [("ask_hn", "", page, 40, year) for year in range(2026, 2007, -1) for page in range(10)]
    # затем самые обсуждаемые истории по годам (оценка > 300): берутся только с содержательными ответами (story() их отбирает)
    plan += [("story", "", page, 300, year) for year in range(2026, 2007, -1) for page in range(10)]
    # и «Ask HN» поскромнее (оценка > 15): только с содержательными ответами
    plan += [("ask_hn", "", page, 15, year) for year in range(2026, 2007, -1) for page in range(10)]
    plan += [("story", "", page, 100, year) for year in range(2026, 2007, -1) for page in range(10)]   # 21.12 07:20: истории > 100
    print(f"из Hacker News уже: {st['added']}", flush=True)
    with httpx.Client(timeout=30, follow_redirects=True, headers=D.UA) as cl:
        empty = set()
        for tag, word, page, pts, year in plan:
            key = f"q:{tag}:{word}:{page}" + (f":{year}:{pts}" if year else "")
            if year and (tag, pts, year) in empty:
                continue
            if key in done:
                continue
            D.polite()
            span = ""
            if year:
                a, b = (int(dt.datetime(y, 1, 1, tzinfo=dt.timezone.utc).timestamp()) for y in (year, year + 1))
                span = f",created_at_i>={a},created_at_i<{b}"
            d = get(cl, SEARCH, query=word, tags=tag, numericFilters=f"points>{pts}{span}", hitsPerPage=100, page=page,
                    restrictSearchableAttributes="title")
            if d is None:
                print(f"  {tag} [{word}]: поиск не ответил — следующий запуск продолжит", flush=True)
                continue
            if year and not d.get("hits"):
                empty.add((tag, pts, year))   # пусто только для этого плана, а не для года целиком
            new = [h for h in d.get("hits", []) if f"hn:{h['objectID']}" not in done]
            n, seen = 0, len(new)
            with ThreadPoolExecutor(6) as pool:
                for hit, got in zip(new, pool.map(lambda h: story(cl, h), new)):
                    for src, title, piece in got:
                        n += add("code", src, title, piece, f"hackernews {D.TODAY}")
                    done.add(f"hn:{hit['objectID']}")
            done.add(key)
            st["added"] += n
            save()
            print(f"  {'Ask HN' if tag == 'ask_hn' else 'истории'} [{word or 'лучшие'}{f' {year}' if year else ''}] стр. {page + 1}: обсуждений {seen}, знаний +{n}; "
                  f"из Hacker News всего {st['added']}", flush=True)
            time.sleep(1)
    print(f"готово: из Hacker News всего {st['added']}, всего знаний {sum(v['chunks'] for v in brain.stats().values())}", flush=True)


def check() -> None:
    import brain
    qs = ["Ask HN good python codebases to read", "Ask HN how to become a better programmer", "Ask HN best books for software engineers",
          "Ask HN how do you learn a new codebase", "hacker news git workflow", "hacker news sqlite", "Ask HN career advice senior engineer"]
    ok = 0
    for q in qs:
        got = [str(g.get("text") if isinstance(g, dict) else g) for g in (brain.quick(q, k=8) or [])]
        got = [g for g in got if g.startswith("Hacker News")]
        ok += bool(got)
        print(f"{'✅' if got else '❌'} {q[:44]:<44} {(got[0] if got else '—')[:100]!r}")
    print(f"найдено {ok}/{len(qs)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    check() if ap.parse_args().check else run()

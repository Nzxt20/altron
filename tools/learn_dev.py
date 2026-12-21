"""Знания с сайтов разработчиков в память Альтрона (21.12.2026, просьба хозяина: «обучай и XDA, reddit, ещё из лучших developer-сайтов»).

Только настоящие тексты и только то, что сайты отдают открыто, без аккаунта и ключа:
  1. Stack Overflow и соседи (Software Engineering, Unix, Ask Different, Android) — самые ценимые вопросы с принятым ответом, CC BY-SA;
  2. DEV.to — лучшие статьи по темам (открытый API);
  3. XDA — лента статей (rss): заголовок и то, что сайт сам отдаёт в ленту.
  4. Reddit — лучшие посты разделов о программировании и самый ценимый ответ; работает, когда есть config/reddit.key (ключ приложения хозяина).
Форум XDA и Twitter без аккаунта не пускают (403 / платный API) — здесь их нет.
Одно знание = кусок до ~1100 знаков с шапкой («Stack Overflow (python, ▲123): вопрос»). Без векторов, как learn_github.py.

  venv/bin/python tools/learn_dev.py            — лить (повторный запуск продолжает: cache/learn_dev.json)
  venv/bin/python tools/learn_dev.py --check    — находятся ли куски по вопросам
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
from pathlib import Path

try:
    from defusedxml import ElementTree as ET   # безопасный разбор чужого XML
except ImportError:
    import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "tools"))
STATE = ROOT / "cache" / "learn_dev.json"
TODAY = dt.date.today().isoformat()
LIMIT = 1100
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) learn-docs/1.0"}

# (сайт Stack Exchange, подпись, метки, страниц по 100 вопросов на метку). Без ключа — 300 запросов в сутки на всё.
SE = [
    ("stackoverflow", "Stack Overflow", ["python", "javascript", "typescript", "swift", "bash", "git", "ios", "macos", "android", "kotlin", "node.js",
                                         "reactjs", "swiftui", "sql", "regex", "html", "css", "go", "rust", "docker", "algorithm", "json"], 3),
    ("softwareengineering", "Software Engineering", [""], 4), ("unix", "Unix & Linux", [""], 3), ("apple", "Ask Different (Mac)", [""], 2),
    ("android", "Android Enthusiasts", [""], 2), ("codereview", "Code Review", [""], 2),
    # 21.12.2026, вместо Reddit («войти-то нет, обходи другие»): ещё открытые разделы
    ("superuser", "Super User", [""], 3), ("serverfault", "Server Fault", [""], 3), ("askubuntu", "Ask Ubuntu", [""], 2),
    ("dba", "Database Administrators", [""], 2), ("security", "Information Security", [""], 2),
    # 21.12.2026, хозяин: «UI график, 3D график, вот такие навыки заливай»
    ("ux", "User Experience", [""], 2), ("graphicdesign", "Graphic Design", [""], 2), ("computergraphics", "Computer Graphics", [""], 2),
    ("gamedev", "Game Development", [""], 2), ("blender", "Blender", [""], 2),
    ("stackoverflow", "Stack Overflow", ["three.js", "opengl", "webgl", "glsl", "svg", "html5-canvas", "d3.js", "css-animations", "flexbox",
                                         "matplotlib", "chart.js", "unity-game-engine"], 1),
    # 21.12.2026, хозяин: «продолжай, ищи ещё новые источники»
    ("stackoverflow", "Stack Overflow", ["unreal-engine5", "unreal-engine4", "blender", "shader", "scenekit", "realitykit", "metal", "sprite-kit",
                                         "core-animation", "uikit", "android-jetpack-compose", "tailwind-css", "framer-motion", "canvas", "pygame",
                                         "plotly"], 1),
    ("datascience", "Data Science", [""], 1), ("ai", "Artificial Intelligence", [""], 1), ("webmasters", "Webmasters", [""], 1),
    ("devops", "DevOps", [""], 1), ("sqa", "Software Quality Assurance", [""], 1), ("reverseengineering", "Reverse Engineering", [""], 1),
    # 21.12.2026, темы проектов хозяина («prodoljay obucat vsemu»), по важности; квоты на всё за день не хватает — следующий запуск продолжит
    ("stackoverflow", "Stack Overflow", ["ffmpeg"], 2), ("superuser", "Super User", ["ffmpeg"], 1), ("video", "Video Production", ["ffmpeg"], 1),
    ("stackoverflow", "Stack Overflow", ["applescript", "osascript", "appkit", "automator", "nsstatusitem"], 1),
    ("apple", "Ask Different (Mac)", ["applescript", "automator"], 1), ("blender", "Blender", ["python", "scripting"], 1),
    ("stackoverflow", "Stack Overflow", ["davinci-resolve"], 1), ("video", "Video Production", ["davinci-resolve"], 1),
    ("stackoverflow", "Stack Overflow", ["sqlite", "playwright", "pytest", "selenium", "websocket", "redis", "nginx", "jwt", "telegram-bot",
                                         "python-telegram-bot", "youtube-data-api", "ollama", "openai-whisper"], 1),
]
DEVTO = ["python", "javascript", "typescript", "swift", "bash", "git", "webdev", "programming", "go", "rust", "android", "ios", "node", "react",
         "testing", "architecture", "productivity", "security",
         "css", "design", "ui", "ux", "frontend", "animation", "svg", "tailwindcss", "threejs", "webgl", "gamedev", "3d", "dataviz", "blender",
         "swiftui", "unity3d", "unrealengine", "shaders",
         # 21.12.2026 ночь, hub: направления хозяина (IT, дизайн, бизнес)
         "career", "startup", "business", "beginners", "tutorial", "ai", "machinelearning", "opensource", "devops", "database", "linux", "macos",
         "productdesign", "uxdesign", "marketing", "freelance", "softwareengineering", "cleancode", "performance", "api", "docker", "sql",
         "postgres", "sqlite", "ffmpeg", "automation", "applescript", "blender", "llm", "ollama", "telegram", "youtube"]
XDA_FEEDS = ["https://www.xda-developers.com/feed/"] + [f"https://www.xda-developers.com/feed/category/{c}/" for c in
                                                         ("android", "phones", "apps", "software", "tutorials", "windows", "ai")]
MINE = ("Stack Overflow", "Software Engineering", "Unix", "Ask Different", "Android Enth", "Code Review", "Super User", "Server Fault", "Ask Ubuntu", "Database Admin", "Information Sec", "User Experience", "Graphic Design", "Computer Graphics", "Game Development", "Blender", "Video Production", "Data Science", "Artificial Intel", "Webmasters", "DevOps", "Software Quality", "Reverse Eng", "DEV.to", "XDA", "Reddit")


def to_text(h: str) -> str:
    """HTML → простой текст; блоки кода остаются как ```."""
    h = re.sub(r"<pre[^>]*>\s*<code[^>]*>(.*?)</code>\s*</pre>", lambda m: "\n```\n" + m.group(1).strip("\n") + "\n```\n", h, flags=re.S)
    h = re.sub(r"<code[^>]*>(.*?)</code>", r"`\1`", h, flags=re.S)
    h = re.sub(r"<li[^>]*>", "\n- ", h)
    h = re.sub(r"<(br|/p|/h\d|/li|/blockquote|/div)[^>]*>", "\n", h)
    h = re.sub(r"<[^>]+>", "", h)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(h)).strip()


def pieces(top: str, body: str, most: int) -> list[str]:
    """Тело → не больше most кусков с шапкой; резать по пустым строкам."""
    room, out, cur = LIMIT - len(top), [], ""
    for b in body.split("\n\n"):
        while len(b) > room:
            if cur:
                out.append(cur)
                cur = ""
            c = b.rfind("\n", room // 2, room)
            c = c if c > 0 else room
            out.append(b[:c])
            b = b[c:].lstrip("\n")
        if cur and len(cur) + len(b) + 2 > room:
            out.append(cur)
            cur = ""
        cur = (cur + "\n\n" + b).strip("\n")
    if cur:
        out.append(cur)
    return [top + p for p in out if len(p) >= 120][:most]


def polite() -> None:
    """Вежливая пауза, общая для загрузчиков (см. learn_github.polite)."""
    import learn_github as G
    G.polite()


def se_get(cl, path: str, **params):
    polite()
    d = cl.get("https://api.stackexchange.com/2.3/" + path, params=params).json()
    if d.get("error_id"):
        raise RuntimeError(f"{d.get('error_name')}: {d.get('error_message')}"[:120])
    time.sleep(max(1.0, float(d.get("backoff", 0)) + 0.5))
    return d


def stack(cl, add, st) -> None:
    for site, label, tags, pages in SE:
        for tag in tags:
            for page in range(1, pages + 1):
                key = f"so:{site}:{tag}:{page}"
                if key in st["done"]:
                    continue
                try:
                    q = se_get(cl, "questions", order="desc", sort="votes", site=site, pagesize=100, page=page, filter="withbody",
                               **({"tagged": tag} if tag else {}))
                    items = [i for i in q.get("items", []) if i.get("accepted_answer_id")]
                    ans = se_get(cl, "answers/" + ";".join(str(i["accepted_answer_id"]) for i in items), site=site, pagesize=100,
                                 filter="withbody") if items else {"items": []}
                except Exception as e:  # noqa: BLE001
                    print(f"  {label}: стоп на сегодня ({str(e)[:90]}) — следующий запуск продолжит", flush=True)
                    return
                by = {a["answer_id"]: a for a in ans.get("items", [])}
                n = 0
                for i in items:
                    a = by.get(i["accepted_answer_id"])
                    if not a or a.get("score", 0) < 3:
                        continue
                    title = html.unescape(i["title"])
                    ask = re.sub(r"\s+", " ", re.sub(r"```.*?```", " ", to_text(i.get("body", "")), flags=re.S))[:300]
                    top = f"{label} ({tag or ', '.join(i.get('tags', [])[:2])}, ▲{i.get('score', 0)}): {title}\n"
                    body = f"Вопрос: {ask}\n\nПринятый ответ (▲{a.get('score', 0)}):\n\n{to_text(a.get('body', ''))}"
                    for p in pieces(top, body, 3):
                        n += add("code", i["link"], f"{label}: {title}"[:160], p, f"stackexchange:{site} {TODAY} лицензия:CC-BY-SA")
                st["done"].append(key)
                save(st, n)
                print(f"  {label} [{tag or 'все'}] стр. {page}: вопросов {len(items)}, знаний +{n}; запросов осталось "
                      f"{ans.get('quota_remaining', q.get('quota_remaining'))}", flush=True)


def devto(cl, add, st) -> None:
    import learn_github as G
    for tag in DEVTO:
        key = f"devto:{tag}"
        if key in st["done"]:
            continue
        n = 0
        try:
            arts = cl.get("https://dev.to/api/articles", params={"tag": tag, "top": 3650, "per_page": 30}).json()
        except Exception as e:  # noqa: BLE001
            print("  DEV.to:", str(e)[:80], flush=True)
            continue
        for a in arts if isinstance(arts, list) else []:
            if a.get("positive_reactions_count", 0) < 100 or f"devto-art:{a['id']}" in st["done"]:
                continue
            time.sleep(1.2)
            polite()
            try:
                r = cl.get(f"https://dev.to/api/articles/{a['id']}")
                if r.status_code == 429:
                    time.sleep(30)
                    r = cl.get(f"https://dev.to/api/articles/{a['id']}")
                md = r.json().get("body_markdown") or ""
            except Exception:  # noqa: BLE001
                continue
            shap = f"DEV.to, @{(a.get('user') or {}).get('username', '?')} ({tag}, ♥{a.get('positive_reactions_count', 0)}): {a['title'][:90]}"
            got = 0
            for _title, chunk in G.knowledge(md, shap, "статья"):
                if got >= 10:
                    break
                got += add("code", a["url"], f"DEV.to: {a['title']}"[:160], chunk, f"dev.to {TODAY}")
            n += got
            st["done"].append(f"devto-art:{a['id']}")
        st["done"].append(key)
        save(st, n)
        print(f"  DEV.to [{tag}]: знаний +{n}", flush=True)


def xda(cl, add, st) -> None:
    ns = {"content": "http://purl.org/rss/1.0/modules/content/"}
    n = 0
    for feed in XDA_FEEDS:
        polite()
        try:
            r = cl.get(feed)
            if r.status_code != 200:
                continue
            root = ET.fromstring(r.content)
        except Exception as e:  # noqa: BLE001
            print("  XDA:", str(e)[:80], flush=True)
            continue
        for it in root.iter("item"):
            link, title = (it.findtext("link") or "").strip(), html.unescape(it.findtext("title") or "").strip()
            if not link or f"xda:{link}" in st["done"]:
                continue
            body = to_text(it.findtext("content:encoded", default="", namespaces=ns) or it.findtext("description") or "")
            for p in pieces(f"XDA ({(it.findtext('pubDate') or '')[5:16]}): {title}\n", body, 3):
                n += add("wiki", link, f"XDA: {title}"[:160], p, f"xda-rss {TODAY}")
            st["done"].append(f"xda:{link}")
        time.sleep(1.5)
    save(st, n)
    print(f"  XDA (лента статей): знаний +{n}", flush=True)


REDDIT_KEY = ROOT / "config" / "reddit.key"     # одна строка: client_id:secret (приложение типа script с reddit.com/prefs/apps)
REDDIT_UA = "macos:altron-learn:1.0 (personal read-only)"
SUBS = ["learnprogramming", "learnpython", "Python", "javascript", "typescript", "swift", "iOSProgramming", "SwiftUI", "androiddev", "bash",
        "commandline", "git", "golang", "rust", "webdev", "node", "ExperiencedDevs", "programming", "AskProgramming", "macapps", "Android"]


def reddit(cl, add, st) -> None:
    """Reddit, только чтение: лучшие текстовые посты разделов и самый ценимый ответ. Нужен ключ приложения хозяина."""
    if not REDDIT_KEY.exists():
        print("  Reddit: нет config/reddit.key — пропуск", flush=True)
        return
    cid, _, secret = REDDIT_KEY.read_text(encoding="utf-8").strip().partition(":")
    r = cl.post("https://www.reddit.com/api/v1/access_token", data={"grant_type": "client_credentials"}, auth=(cid, secret),
                headers={"User-Agent": REDDIT_UA})
    if r.status_code != 200 or "access_token" not in r.json():
        print(f"  Reddit: ключ не принят (код {r.status_code})", flush=True)
        return
    hd = {"Authorization": "bearer " + r.json()["access_token"], "User-Agent": REDDIT_UA}

    def get(path: str, **params):
        time.sleep(0.8)                              # не больше ~75 запросов в минуту
        x = cl.get("https://oauth.reddit.com" + path, params={"raw_json": 1, **params}, headers=hd)
        if x.status_code == 429:
            time.sleep(60)
            x = cl.get("https://oauth.reddit.com" + path, params={"raw_json": 1, **params}, headers=hd)
        x.raise_for_status()
        return x.json()

    for sub in SUBS:
        key = f"reddit:{sub}"
        if key in st["done"]:
            continue
        n = 0
        try:
            posts = [c["data"] for c in get(f"/r/{sub}/top", t="all", limit=100)["data"]["children"]]
            for d in posts:
                text = (d.get("selftext") or "").strip()
                if d.get("over_18") or d.get("score", 0) < 100 or (len(text) < 300 and d.get("num_comments", 0) < 20):
                    continue
                best = ""
                for c in get(f"/comments/{d['id']}", sort="top", limit=3, depth=1)[1]["data"]["children"]:
                    b = (c.get("data") or {}).get("body") or ""
                    if c.get("kind") == "t1" and len(b) >= 200 and not c["data"].get("stickied"):
                        best = f"Самый ценимый ответ (▲{c['data'].get('score', 0)}):\n\n{b}"
                        break
                if len(text) < 300 and not best:
                    continue
                top = f"Reddit r/{sub} (▲{d.get('score', 0)}): {d.get('title', '')[:160]}\n"
                for p in pieces(top, (text[:1800] + "\n\n" + best).strip(), 3):
                    n += add("code", "https://www.reddit.com" + d["permalink"], f"Reddit r/{sub}: {d.get('title', '')}"[:160], p, f"reddit {TODAY}")
        except Exception as e:  # noqa: BLE001
            print(f"  Reddit r/{sub}: {type(e).__name__} {str(e)[:70]}", flush=True)
            save(st, n)
            continue
        st["done"].append(key)
        save(st, n)
        print(f"  Reddit r/{sub}: знаний +{n}", flush=True)


def save(st: dict, n: int) -> None:
    st["added"] += n
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def run(only: str) -> None:
    import httpx

    import brain
    brain.embed = lambda texts: None   # без векторов: только слова
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"done": [], "added": 0}

    import learn_github as G

    def add(kind, source, title, text, origin) -> int:
        return G.BATCH.add(kind, source, title, text, origin)   # пачками, с wal_checkpoint

    print(f"с сайтов разработчиков уже: {st['added']}", flush=True)
    with httpx.Client(timeout=40, follow_redirects=True, headers=UA) as cl:
        for name, fn in (("xda", xda), ("so", stack), ("devto", devto), ("reddit", reddit)):
            if only in ("", name):
                fn(cl, add, st)
    print(f"готово: с сайтов разработчиков всего {st['added']}, всего знаний {sum(v['chunks'] for v in brain.stats().values())}", flush=True)


def check() -> None:
    import brain
    qs = ["python difference between list and tuple", "git undo last commit", "javascript closure how works", "swift optional unwrap",
          "bash check if file exists", "regex match email", "what is technical debt", "android adb install apk", "macos show hidden files"]
    ok = 0
    for q in qs:
        got = [str(g.get("text") if isinstance(g, dict) else g) for g in (brain.quick(q, k=6) or [])]
        got = [g for g in got if g.startswith(MINE)]
        ok += bool(got)
        print(f"{'✅' if got else '❌'} {q[:42]:<42} {(got[0] if got else '—')[:100]!r}")
    print(f"найдено {ok}/{len(qs)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", choices=["", "xda", "so", "devto", "reddit"])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    check() if a.check else run(a.only)

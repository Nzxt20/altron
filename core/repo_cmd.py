"""Папки и репозитории голосом/текстом (как в Claude Code), 01.12.

«склонируй репо yt-dlp в папку ~/Altron-code», «sklonируй github.com/x/y», «добавь папку ~/Projects/app как проект»,
«открой папку загрузки» (Finder), «работай в этом репо» / «работай в папке ~/x» → папка становится проектом,
текущий чат переезжает в неё, агент (task_agent) дальше работает внутри неё.
Клон: git clone с отключёнными хуками, без сабмодулей; код не запускаем. По названию — `gh search repos` (по звёздам).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

HOME = Path.home()
CODE = HOME / "Altron-code"
ROOTS = [HOME, CODE, HOME / "Desktop", HOME / "Documents", HOME / "Downloads", HOME / "Developer", HOME / "Projects",
         HOME / "Code", HOME / "GitHub"]
ALIAS = {"рабочий стол": "~/Desktop", "рабочем столе": "~/Desktop", "рабочий": "~/Desktop", "desktop": "~/Desktop",
         "загрузки": "~/Downloads", "загрузках": "~/Downloads", "zagruzki": "~/Downloads", "downloads": "~/Downloads",
         "документы": "~/Documents", "документах": "~/Documents", "dokumenty": "~/Documents", "documents": "~/Documents",
         "домашнюю": "~", "домашняя": "~", "дом": "~", "home": "~", "альтрон-код": "~/Altron-code", "altron code": "~/Altron-code"}
PATH = re.compile(r"(~/?[^\s`'\"«»,;]*|/(?:Users|Volumes)/[^\s`'\"«»,;]+)")
URL = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:[/#?][^\s]*)?(?=$|[\s,;»\"'])", re.I)
SLUG = re.compile(r"(?<![\w/~.])([A-Za-z0-9][\w.-]*)/([A-Za-z0-9][\w.-]*)(?![\w/])")
CLONE = re.compile(r"\b(с?клонир\w*|склонь\w*|клонь\w*|s?klonir\w*|s?klon[iy]\w*|git\s+clone|clone|"
                   r"скача\w*\s+(?:с\s+гитхаба|репо\w*)|skacha\w*\s+repo\w*)", re.I)
REPOWORD = r"(?:репо\w*|repo\w*|репозитор\w*|проект\w*|proekt\w*|гитхаб\w*|github|gitxab\w*|gitxub\w*)"
WORK = re.compile(r"\b(работай|работаем|работать|rabotay|rabotai|rabotaem)\s+(?:в|во|v|с|s|над)\b|"
                  r"\b(?:добав|dobav|подключ|podkly)\w*\s+(?:эту\s+|etu\s+)?(?:папк|papk|репо|repo|проект|proekt)|"
                  r"\b(?:как|kak)\s+(?:проект|proekt)|\b(?:сделай|sdelay|sdelai)\s+.*\b(?:проектом|proektom)\b|"
                  r"\b(?:открой|otkroy|otkroi)\s+(?:проект|proekt)\w*", re.I)
OPEN = re.compile(r"\b(?:открой|откройте|покажи|otkroy|otkroi|pokaji|pokazhi)\s+(?:мне\s+|mne\s+)?(?:папк\w*|papk\w*)", re.I)
FINDER = re.compile(r"finder|файндер|фаиндер|в\s+проводник", re.I)
THIS = re.compile(r"\b(?:эт\w+|ней|нём|нем|него|неё|ее|её|eto\w*|etom|etoy|etu|ney|nem)\b", re.I)
LAST: dict = {}   # последняя папка, о которой шла речь («работай в ней»)


# ---------- поиск папки ----------
def _norm(s: str) -> str:
    return re.sub(r"[\s_.-]+", "", s.lower())


def find_dir(spec: str) -> str | None:
    """«~/x», «/Users/..», «загрузки», «altron-code», «Owner portfolio» → абсолютный путь существующей папки."""
    spec = (spec or "").strip().strip("'\"«».,!?")
    if not spec:
        return None
    m = PATH.search(spec)
    if m:
        p = os.path.realpath(os.path.expanduser(m.group(1).rstrip(".):!?»")))
        return p if os.path.isdir(p) else None
    low = spec.lower()
    if low in ALIAS:
        return os.path.realpath(os.path.expanduser(ALIAS[low]))
    want = _norm(re.sub(r"^(?:папк\w*|papk\w*|проект\w*|proekt\w*|репо\w*|repo\w*)\s+", "", low))
    if len(want) < 2:
        return None
    for r in ROOTS:
        try:
            for d in r.iterdir():
                if d.is_dir() and not d.name.startswith(".") and _norm(d.name) == want:
                    return str(d.resolve())
        except OSError:
            continue
    for r in ROOTS[:2]:   # частичное совпадение: «portfolio» → Owner-portfolio
        try:
            hits = [d for d in r.iterdir() if d.is_dir() and not d.name.startswith(".") and want in _norm(d.name)]
        except OSError:
            continue
        if len(hits) == 1:
            return str(hits[0].resolve())
    return None


# ---------- проект и чат ----------
def add_project(path: str) -> dict:
    """Добавить папку в список проектов (как кнопка в UI); вернуть проект."""
    import workspace
    r = workspace.open_project(workspace.OpenReq(path=path))
    if isinstance(r, dict):
        return r["project"]
    raise ValueError(json.loads(r.body).get("error", "не вышло"))


def bind(p: dict) -> None:
    """Текущий чат переезжает в проект: сервер запишет c['project'] при сохранении; агент работает в его папке."""
    import altron as A
    ctx = A.STATE.get("chat_ctx")
    if not isinstance(ctx, dict):
        ctx = A.STATE["chat_ctx"] = {}
    ctx["project"], ctx["cwd"] = p["id"], p["path"]
    LAST["dir"] = p["path"]


def finder(path: str) -> bool:
    return subprocess.run(["open", path], capture_output=True, timeout=10).returncode == 0


# ---------- GitHub ----------
def _gh() -> str:
    for g in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh"):
        if os.path.exists(g):
            return g
    return "gh"


def search(q: str) -> dict | None:
    try:
        r = subprocess.run([_gh(), "search", "repos", q, "--sort", "stars", "--limit", "5",
                            "--json", "fullName,description,stargazersCount,url"], capture_output=True, text=True, timeout=25)
        items = json.loads(r.stdout or "[]")
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    if not items:
        return None
    qn = _norm(q.split("/")[-1])
    exact = [i for i in items if _norm(i["fullName"].split("/")[-1]) == qn]
    return (exact or items)[0]


def clone(spec: str, dest: str | None = None) -> tuple[str, str]:
    """spec: ссылка, owner/name или название. dest: папка-родитель (есть) или путь клона (нет). → (папка, owner/name)."""
    m = URL.search(spec) or SLUG.search(spec)
    if m:
        full = f"{m.group(1)}/{re.sub(r'\.git$', '', m.group(2))}"
    else:
        hit = search(spec)
        if not hit:
            raise ValueError(f"На GitHub не нашёл репозиторий «{spec}»")
        full = hit["fullName"]
    name = full.split("/")[1]
    if dest:
        d = os.path.realpath(os.path.expanduser(dest))
        target = os.path.join(d, name) if os.path.isdir(d) else d
    else:
        target = str(CODE / name)
    if os.path.isdir(os.path.join(target, ".git")):
        return target, full   # уже склонирован — просто берём
    if os.path.exists(target) and os.listdir(target):
        raise ValueError(f"Папка {target} уже есть и не пустая")
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    git = "/usr/bin/git" if os.path.exists("/usr/bin/git") else "git"
    r = subprocess.run([git, "-c", "core.hooksPath=/dev/null", "clone", "--no-recurse-submodules",
                        f"https://github.com/{full}.git", target], capture_output=True, text=True, timeout=600,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode != 0:
        raise ValueError("git clone не вышел: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200])
    return target, full


def _tilde(p: str) -> str:
    return p.replace(str(HOME), "~", 1)


# ---------- разбор фразы ----------
def _dest(t: str) -> tuple[str, str | None]:
    """Отрезать «в папку X» / «в X» с конца. → (остаток, папка-строка|None)."""
    m = re.search(r"\s+(?:в|во|v|to|into)\s+(?:папк\w*\s+|papk\w*\s+)?(.+)$", t, re.I)
    if not m:
        return t, None
    raw = m.group(1).strip().strip("'\"«».!?")
    pm = PATH.search(raw)
    if pm:
        return t[:m.start()], pm.group(1)
    d = find_dir(raw)
    return (t[:m.start()], d) if d else (t, None)


def _recent_dir(A) -> str | None:
    """«работай в этом репо» — последняя папка из разговора."""
    for m in reversed((A.STATE.get("chat_ctx") or {}).get("history") or []):
        for p in reversed(PATH.findall(m.get("content") or "")):
            d = find_dir(p)
            if d and d != str(HOME):
                return d
    return None


def command(text: str) -> str | None:
    t = re.sub(r"^(привет,?\s*)?(альтрон|altron)[,!\s]*", "", (text or "").strip(), flags=re.I).strip()
    if not t or len(t) > 300:
        return None
    import altron as A
    if CLONE.search(t):
        body = t[CLONE.search(t).end():].strip()
        body, dest = _dest(body)
        spec = re.sub(rf"^(?:мне\s+|mne\s+)?(?:с\s+гитхаба\s+|s\s+github\w*\s+)?(?:{REPOWORD}\s+)*", "", body.strip(), flags=re.I)
        spec = re.sub(rf"\s+(?:с|s|from)\s+(?:гитхаба|github\w*)\b.*$", "", spec, flags=re.I).strip(" ,.!?«»\"'")
        spec = re.sub(r"\s+(?:и|i|and)\s+(?:работай|rabotay|открой|otkroy).*$", "", spec, flags=re.I).strip()
        if not spec:
            return "Какой репозиторий склонировать? Скажите ссылку или название, например «склонируй репо yt-dlp»."
        try:
            path, full = clone(spec, dest)
            p = add_project(path)
        except (ValueError, subprocess.TimeoutExpired, OSError) as e:
            return f"Не склонировал: {e}"
        bind(p)
        A.log("repo_clone", repo=full, path=path)
        return (f"Склонировал {full} в {_tilde(path)} и добавил проектом «{p['name']}». Этот чат теперь работает в этой папке — "
                f"говорите, что сделать.")
    work, opn = WORK.search(t), OPEN.search(t)
    if not work and not opn:
        return None
    m = work or opn
    rest = t[m.end():].strip()
    rest = re.sub(r"\s+(?:как|kak)\s+(?:проект|proekt)\w*.*$|\s+(?:в|v)\s+(?:finder|файндер\w*|фаиндер\w*).*$", "", rest, flags=re.I)
    rest = re.sub(r"^(?:папк\w*|papk\w*|репо\w*|repo\w*|проект\w*|proekt\w*|с\s+|s\s+)+\s*", "", rest, flags=re.I).strip(" ,.!?")
    # 21.12 r3-bugs: «открой папку загрузки и найди там самый большой файл» → «Не нашёл папку „загрузки и найди…“»
    if re.search(r"\s(?:и|а\s+потом|потом|затем|и\s+потом)\s+\w{3,}", rest) and not find_dir(rest):
        return None
    this = not rest or bool(THIS.match(rest))
    path = None if this else find_dir(rest)
    if this:
        path = LAST.get("dir") or _recent_dir(A)
    if not path:
        if this:
            return None
        if URL.search(rest) or SLUG.search(rest):   # «работай в github.com/x/y» — сначала склонировать
            return command("склонируй " + rest)
        return f"Не нашёл папку «{rest}». Скажите путь, например «добавь папку ~/Projects/app как проект»."
    LAST["dir"] = path
    if opn and not work:
        ok = finder(path)
        return (f"Открыл {_tilde(path)} в Finder. Скажите «работай в этой папке» — сделаю её проектом чата."
                if ok else f"Не смог открыть {_tilde(path)}")
    if path.startswith(tuple(OWN.protected())):
        return "Папку кода самого Альтрона проектом не делаю — правки в ней только через отдельный запрос."
    try:
        p = add_project(path)
    except ValueError as e:
        return f"Не добавил: {e}"
    bind(p)
    if FINDER.search(t):
        finder(path)
    A.log("project_bind", path=path)
    return f"Готово: папка {_tilde(path)} — проект «{p['name']}», этот чат работает в ней. Что сделать?"


def selftest() -> bool:
    ok = URL.search("склонируй https://github.com/octocat/Hello-World.git в ~/x").groups() == ("octocat", "Hello-World")
    ok &= bool(CLONE.search("sklonir repo yt-dlp")) and bool(CLONE.search("склонируй репо x"))
    ok &= _dest("yt-dlp в папку ~/Altron-code")[1] == "~/Altron-code"
    ok &= find_dir("загрузки") == os.path.realpath(HOME / "Downloads")
    ok &= find_dir("~/") == os.path.realpath(HOME)
    ok &= bool(WORK.search("добавь папку ~/x как проект")) and bool(WORK.search("rabotay v etom repo"))
    ok &= bool(OPEN.search("открой папку загрузки")) and not WORK.search("открой телеграм") and not OPEN.search("открой телеграм")
    ok &= command("как дела") is None and command("открой телеграм") is None
    return bool(ok)

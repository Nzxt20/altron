"""21.12: «запусти / открой / покажи» для проекта код-агента — запустить самому и показать на экране.

Веб (index.html, Flask, Vite) — сервер в фоне только на 127.0.0.1, ждём 200, открываем браузер один раз.
Программа (main.py, pygame, консоль) — в фоне, вывод во вкладку «Запуски» панели терминала окна (run_feed);
окно Terminal.app — только программе, которой нужен ввод с клавиатуры (input(), curses).
Сервер живёт, пока жив процесс Альтрона (сторож в обёртке), не больше MAX_RUNS одновременно.
Только папка проекта; без sudo; пакеты не ставим — просим «да».
"""
from __future__ import annotations

import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"
RUNS = CACHE / "code_runs.json"
LAST = CACHE / "code_last_root.txt"
LOGS = CACHE / "runs"
MAX_RUNS = 3
HOME = Path.home()

LAUNCH = re.compile(r"\b(запусти|запустить|открой|zapusti|otkroy|otkroi)\b(?!\s+(тест|test|pytest|unittest|команд|скрипт\s+и\s+покажи\s+вывод))|"
                    r"покажи\s+(на\s+экране|в\s+браузере|игру|сайт|страниц|как\s+выглядит)|на\s+локальн\w*\s+хост|localhost", re.I)
LAST_RE = re.compile(r"^\s*(запусти|открой|покажи|zapusti|otkroy|pokaji)\s+(готов\w*|последн\w*|ещё\s+раз|еще\s+раз|снова|его|её|ее|это|"
                     r"проект|gotov\w*|yana)\b", re.I)
STOP_RE = re.compile(r"^\s*(останови|выключи|закрой|заверши|стоп|ostanovi|vyklyuchi|zakroy)\b\s*(.*)$", re.I)


# ---------- реестр ----------
def _alive(pid: int) -> bool:
    try:   # 21.12: наш дочерний процесс, который уже вышел, — «зомби»: kill(pid, 0) его видит; забираем и считаем мёртвым
        if os.waitpid(pid, os.WNOHANG)[0] == pid:
            return False
    except (ChildProcessError, OSError):
        pass
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def runs() -> list[dict]:
    try:
        rows = json.loads(RUNS.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        rows = []
    live = [r for r in rows if _alive(int(r.get("pid", 0)))]
    if live != rows:
        _save(live)
    return live


def _save(rows: list[dict]) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    RUNS.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


def remember(root: str) -> None:
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        LAST.write_text(str(root), encoding="utf-8")
    except OSError:
        pass


def last_root() -> str | None:
    try:
        p = LAST.read_text(encoding="utf-8").strip()
        return p if p and Path(p).is_dir() else None
    except OSError:
        return None


def _webdev_reg(name: str, pid: int, port: int, root: str) -> None:
    """Пишем и в реестр webdev — «останови сайт» / «открой последний сайт» в обычном чате тоже знают про него."""
    try:
        import webdev
        st = webdev._load()
        st[name] = {"pid": pid, "port": port, "dir": root, "at": time.strftime("%Y-%m-%d %H:%M")}
        st["_last"] = st[name] | {"name": name, "t": time.time()}
        webdev._save(st)
    except Exception:  # noqa: BLE001
        pass


# ---------- что за проект ----------
def _py(root: Path) -> str:
    for v in (".venv", "venv", "env"):
        p = root / v / "bin" / "python"
        if p.exists():
            return str(p)
    return "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable


def _has_module(py: str, mod: str, root: Path) -> bool:
    r = subprocess.run([py, "-c", f"import {mod}"], cwd=root, capture_output=True, timeout=20)
    return r.returncode == 0


def detect(root: Path) -> dict:
    """{'kind': 'vite'|'flask'|'static'|'program'|'none', ...}"""
    pkg = root / "package.json"
    if pkg.exists():
        try:
            j = json.loads(pkg.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            j = {}
        deps = {**(j.get("dependencies") or {}), **(j.get("devDependencies") or {})}
        dev = (j.get("scripts") or {}).get("dev", "")
        if "vite" in deps or "vite" in dev:
            return {"kind": "vite"}
    pys = [p for p in sorted(root.glob("*.py")) if not p.name.startswith(("test_", "t_hidden"))]
    for p in sorted(pys, key=lambda q: (q.name != "app.py", q.name)):
        src = p.read_text(encoding="utf-8", errors="replace")
        if re.search(r"\bFlask\s*\(", src):
            return {"kind": "flask", "file": p.name}
    for d in (root / "dist", root / "public", root):
        if (d / "index.html").exists():
            return {"kind": "static", "dir": str(d), "page": ""}
    htmls = sorted(root.glob("*.html"))
    if htmls:
        return {"kind": "static", "dir": str(root), "page": htmls[0].name}
    for name in ("main.py", "game.py", "tetris.py", "app.py", "run.py"):
        if (root / name).exists():
            return {"kind": "program", "file": name}
    mains = [p for p in pys if "__main__" in p.read_text(encoding="utf-8", errors="replace")]
    if len(pys) == 1 or mains:
        return {"kind": "program", "file": (mains or pys)[0].name}
    return {"kind": "none"}


# ---------- запуск ----------
def _guard(root: Path) -> str | None:
    r = str(root.resolve())
    if not r.startswith(str(HOME)) and not r.startswith(("/private/var/folders", "/var/folders", "/tmp", "/private/tmp")):
        return "папка проекта вне домашней — такое не запускаю"
    if r.startswith(str(ROOT)):
        return "это папка самого Альтрона — её не запускаю"
    return None


def _spawn(cmd: list[str], root: Path, name: str) -> subprocess.Popen:
    """Обёртка-сторож: проект живёт, пока жив процесс Альтрона (нет «вечных» серверов после перезапуска)."""
    LOGS.mkdir(parents=True, exist_ok=True)
    path = LOGS / f"{name}.log"
    log = open(path, "ab")
    off = path.stat().st_size
    me = os.getpid()
    script = (f"{shlex.join(cmd)} & c=$!; trap 'kill $c 2>/dev/null; exit 0' TERM INT; "
              f"while kill -0 {me} 2>/dev/null && kill -0 $c 2>/dev/null; do sleep 0.4; done; kill $c 2>/dev/null; wait $c")   # 21.12 аудит: wait — код выхода самой программы (без него 1 → ложное «сразу упала»; шаг 0,4 с — упавшую видно за 0,8 с)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ALTRON_", "PYTHONPATH"))}
    env["BROWSER"] = "none"   # vite/flask не открывают вкладку сами — откроем один раз мы
    env["PYTHONUNBUFFERED"] = "1"   # вывод print() сразу виден в панели
    p = subprocess.Popen(["/bin/bash", "-c", script], cwd=root, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         start_new_session=True, env=env)
    log.close()   # 21.12 аудит: у дочернего процесса своя копия; держать её в сервере — утечка по дескриптору на запуск
    try:   # 21.12: живой журнал — во вкладку «Запуски» панели терминала окна
        import run_feed
        run_feed.head(name, shlex.join(cmd).replace(sys.executable, "python3").replace(str(HOME), "~"), str(root).replace(str(HOME), "~", 1))
        run_feed.follow(name, str(path), off, p.pid)
    except Exception:  # noqa: BLE001
        pass
    return p


def _wait_200(url: str, p: subprocess.Popen, secs: float = 25) -> bool:
    import urllib.request
    t0 = time.time()
    while time.time() - t0 < secs:
        if p.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=1.5) as r:
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.3)
    return False


def _open(url: str) -> bool:
    try:
        import webdev
        if webdev.open_url(url):
            return True
    except Exception:  # noqa: BLE001
        pass
    return subprocess.run(["open", url], capture_output=True).returncode == 0


def _free_port() -> int:
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _log_tail(name: str, n: int = 6) -> str:
    try:
        rows = (LOGS / f"{name}.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()
        return "\n".join(rows[-n:])
    except OSError:
        return ""


def pick(root: str, files: list[str] | None = None) -> str:
    """21.12: агент часто кладёт проект в подпапку (work/tetris/) — берём папку изменённых файлов с точкой входа."""
    rp = Path(root).resolve()
    if not rp.is_dir() or detect(rp)["kind"] != "none":
        return str(rp)
    dirs: list[Path] = []
    for f in files or []:
        d = (rp / f).parent.resolve()
        while d != rp and str(d).startswith(str(rp)):
            if d not in dirs:
                dirs.append(d)
            d = d.parent
    dirs += sorted((d for d in rp.iterdir() if d.is_dir() and not d.name.startswith(".")),
                   key=lambda d: d.stat().st_mtime, reverse=True)[:5] if not files else []
    for d in dirs:
        if detect(d)["kind"] != "none":
            return str(d)
    return str(rp)


def launch(root: str, show: bool = True, files: list[str] | None = None) -> str:
    """Запустить проект и показать. Возвращает строку для хозяина."""
    rp = Path(pick(root, files)).resolve()
    if not rp.is_dir():
        return f"Не запустил: папки {str(rp).replace(str(HOME), '~', 1)} нет — возможно, её удалили."
    bad = _guard(rp)
    if bad:
        return f"Не запустил: {bad}."
    info = detect(rp)
    kind = info["kind"]
    name = re.sub(r"[^\w.-]+", "-", rp.name)[:40] or "project"
    remember(str(rp))
    for r in runs():   # тот же проект уже запущен — показываем его, второй не поднимаем
        if r["root"] == str(rp) and r.get("url"):
            if show:
                _open(r["url"])
            return f"Уже запущено: {r['url']}"
        if r["root"] == str(rp) and r.get("kind") == "program":
            return f"Уже запущено: {r['name']} — вывод во вкладке «Запуски» терминала. «Останови {r['name']}» — выключу."
    if kind == "none":
        return "Запускать нечего: в папке нет index.html, app.py (Flask), package.json с vite или main.py."
    if kind == "program":
        return _program(rp, info["file"], name) if show else "Это программа — запускается, вывод в панели терминала."
    port = _free_port()
    if kind == "static":
        cmd = [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", info["dir"]]
        url = f"http://127.0.0.1:{port}/" + info.get("page", "")
    elif kind == "flask":
        py = _py(rp)
        if not _has_module(py, "flask", rp):
            return (f"Это Flask-приложение, а Flask для {py} не установлен. Поставить его в .venv проекта "
                    f"(`python3 -m venv .venv && .venv/bin/pip install flask`)? Скажите «да» — поставлю и запущу.")
        cmd = [py, "-m", "flask", "--app", info["file"][:-3], "run", "--host", "127.0.0.1", "--port", str(port)]
        url = f"http://127.0.0.1:{port}/"
    else:   # vite
        vite = rp / "node_modules" / ".bin" / "vite"
        if not vite.exists():
            return "Это проект на Vite, но зависимости не установлены (нет node_modules). Поставить (`npm install`)? Скажите «да»."
        cmd = [str(vite), "--host", "127.0.0.1", "--port", str(port), "--strictPort"]
        url = f"http://127.0.0.1:{port}/"
    live = runs()
    while len(live) >= MAX_RUNS:   # не больше трёх — гасим самый старый
        stop_one(live[0])
        live = runs()
    p = _spawn(cmd, rp, name)
    if not _wait_200(url, p):
        tail = _log_tail(name)
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except OSError:
            pass
        return f"Не запустилось: сервер не ответил 200 за 25 с.\n```\n{tail[-800:]}\n```"
    _save(runs() + [{"name": name, "kind": kind, "pid": p.pid, "port": port, "url": url, "root": str(rp),
                     "at": time.strftime("%H:%M")}])
    _webdev_reg(name, p.pid, port, str(rp))
    opened = _open(url) if show else False
    return f"Запустил: {url}" + ("" if opened or not show else " — браузер сам не открылся, откройте ссылку.")


INTERACTIVE = re.compile(r"\binput\s*\(|\bsys\.stdin\b|^\s*(import|from)\s+(curses|getpass|readline|prompt_toolkit|questionary)\b", re.M)


def _program(rp: Path, file: str, name: str) -> str:
    """21.12: консольная / pygame-программа — в фоне, вывод в панель «Запуски». Нужен ввод — окно Терминала."""
    py = _py(rp)
    src = (rp / file).read_text(encoding="utf-8", errors="replace")
    if re.search(r"^\s*(import|from)\s+pygame\b", src, re.M) and not _has_module(py, "pygame", rp):
        return (f"Игра на pygame, а pygame для {py} не установлен. Поставить в .venv проекта "
                f"(`python3 -m venv .venv && .venv/bin/pip install pygame`)? Скажите «да» — поставлю и запущу.")
    if INTERACTIVE.search(src):
        return _terminal(rp, file, name)
    live = runs()
    while len(live) >= MAX_RUNS:
        stop_one(live[0])
        live = runs()
    p = _spawn([py, "-u", file], rp, name)
    for _ in range(15):   # 21.12 аудит: до 1,5 с — упавшую сразу программу видно, успешную короткую не ждём дольше
        if p.poll() is not None:
            break
        time.sleep(0.1)
    if p.poll() is not None and p.returncode not in (0, None):
        return f"Программа {file} сразу упала.\n```\n{_log_tail(name, 12)[-900:]}\n```"
    _save(runs() + [{"name": name, "kind": "program", "pid": p.pid, "url": "", "root": str(rp), "at": time.strftime("%H:%M")}])
    gui = "своё окно, " if re.search(r"pygame|tkinter|turtle|pyglet|arcade", src) else ""
    return f"Запустил {file}: {gui}вывод — во вкладке «Запуски» терминала. «Останови {name}» — выключу."


def _terminal(rp: Path, file: str, name: str) -> str:
    """Программе нужен ввод с клавиатуры — отдельное окно Terminal.app."""
    py = _py(rp)
    LOGS.mkdir(parents=True, exist_ok=True)
    sc = LOGS / f"{name}.command"
    sc.write_text(f"#!/bin/bash\ncd {shlex.quote(str(rp))} || exit 1\n{shlex.quote(py)} {shlex.quote(file)}\n"
                  "echo\nread -n 1 -s -r -p 'Готово. Нажмите любую клавишу, чтобы закрыть.'\n", encoding="utf-8")
    sc.chmod(0o755)
    r = subprocess.run(["open", "-a", "Terminal", str(sc)], capture_output=True, text=True)
    if r.returncode != 0:
        return f"Не смог открыть Терминал: {(r.stderr or '')[:200]}"
    return f"Запустил {file} в окне Терминала."


# ---------- остановка ----------
def stop_one(r: dict) -> None:
    try:
        os.killpg(int(r["pid"]), signal.SIGTERM)
    except OSError:
        try:
            os.kill(int(r["pid"]), signal.SIGTERM)
        except OSError:
            pass
    for _ in range(40):
        if not _alive(int(r["pid"])):
            break
        time.sleep(0.05)
    _save([x for x in runs() if x["pid"] != r["pid"]])
    try:
        import webdev
        st = webdev._load()
        if r["name"] in st and st[r["name"]].get("pid") == r["pid"]:
            st.pop(r["name"], None)
            webdev._save(st)
    except Exception:  # noqa: BLE001
        pass


_TR = str.maketrans({"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i",
                     "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
                     "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sh", "ы": "y", "э": "e", "ю": "yu",
                     "я": "ya", "ь": "", "ъ": ""})


def _lat(w: str) -> str:
    return w.lower().translate(_TR)


def stop(text: str) -> str | None:
    """«останови тетрис / сервер / всё». None — не про наши запуски."""
    m = STOP_RE.match(text or "")
    live = runs()
    if not m or not live:
        return None
    what = m.group(2).lower().strip()
    if re.search(r"\b(вс[её]|все|всех|vse)\b", what):
        targets = live
    else:
        words = [_lat(w) for w in re.findall(r"[\w-]{3,}", what)]
        generic = {_lat(w) for w in ("сервер", "сайт", "игру", "игра", "проект", "его", "её", "это", "server", "sayt")}
        named = [w for w in words if w not in generic]
        targets = [r for r in live if any(w[:5] in _lat(r["name"]) for w in named)]
        if not targets and not named:   # «останови сервер / сайт / его» — последний запущенный
            targets = live[-1:]
    if not targets:
        return None
    for r in targets:
        stop_one(r)
    return "Остановил: " + ", ".join(f"{r['name']} ({r.get('url') or r['kind']})" for r in targets) + "."


def command(text: str) -> str | None:
    """Без мозга: «запусти готовое», «останови тетрис»."""
    t = (text or "").strip()
    if len(t) > 120:
        return None
    r = stop(t)
    if r:
        return r
    if LAST_RE.match(t):
        root = last_root()
        return launch(root) if root else "Пока нечего запускать: я ещё не делал проект в этом окне."
    return None


def wants_launch(text: str) -> bool:
    return bool(LAUNCH.search(text or ""))

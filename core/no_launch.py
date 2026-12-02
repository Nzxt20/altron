"""02.12: Альтрон открывает Календарь/Почту/Контакты только когда это нужно для работы — и сам закрывает.

AppleScript `tell application "Mail"` запускает приложение, если оно закрыто, и оно остаётся висеть.
хозяин (02.12): «пусть обращается, когда нужно: открыл, сделал, сам закрыл».
`import no_launch` подменяет subprocess.run/check_output для osascript к ЗАКРЫТОМУ приложению из списка:
  • work (server.py, listen.py, tasks_sched.py — команды хозяина): открыть скрыто → выполнить → через 20 с закрыть;
  • bg (остальные фоновые демоны и скрипты): 03.12 — НЕ открывать вовсе, пустой ответ (было: раз в 30 мин);
  • block (самотест, ALTRON_SELFTEST=1): не открывать вовсе, пустой ответ.
Не закрываем: то, что было открыто до нас; то, что хозяин вывел на экран; скрипты с activate/play
(«открой почту», «включи музыку»). Музыку/TV/Фото ради справки («что играет») не запускаем.
Режим можно задать ALTRON_NO_LAUNCH=work|bg|block.
"""
from __future__ import annotations

import atexit
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

APPS = re.compile(r'application\s+(?:id\s+)?"(Calendar|Mail|Music|Contacts|Reminders|Notes|Messages|TV|Photos|Podcasts|'
                  r'FaceTime|Safari|Календарь|Почта|Музыка|Контакты)"', re.I)
OPEN_A = re.compile(r"^(?:/usr/bin/)?open$")   # 03.12: и `open -a Mail` из фона/теста
KEEP = re.compile(r"\b(activate|play|playpause|reopen|open location)\b|visible\s*:\s*true", re.I)
MEDIA = {"Music", "TV", "Photos", "Podcasts", "FaceTime", "Messages", "Safari"}
NAMES = {"календарь": "Calendar", "почта": "Mail", "музыка": "Music", "контакты": "Contacts"}
STAMP = Path(__file__).resolve().parent.parent / "cache" / "no_launch.json"
BG_EVERY, QUIT_AFTER = 30 * 60, 20
_run, _check_output = subprocess.run, subprocess.check_output
_timers: dict[str, threading.Timer] = {}
_lock = threading.Lock()


def mode() -> str:
    m = os.environ.get("ALTRON_NO_LAUNCH")
    if m in ("work", "bg", "block"):
        return m
    if os.environ.get("ALTRON_SELFTEST") == "1":
        return "block"
    me = Path(sys.argv[0] if sys.argv else "").name
    return "work" if me in ("server.py", "listen.py", "tasks_sched.py", "tg_bot.py") else "bg"


def _name(app: str) -> str:
    return NAMES.get(app.lower(), app[:1].upper() + app[1:])


def _running(app: str) -> bool:
    try:
        return _run(["/usr/bin/pgrep", "-xq", app], timeout=3).returncode == 0
    except Exception:  # noqa: BLE001
        return True


def closed_app(args, kw) -> tuple[str | None, str]:
    """(закрытое приложение или None, текст скрипта) — если это osascript."""
    if isinstance(args, (list, tuple)) and args and str(args[0]).rsplit("/", 1)[-1] == "osascript":
        text = " ".join(str(a) for a in args[1:]) + " " + str(kw.get("input") or "")
    elif isinstance(args, str) and "osascript" in args:
        text = args
    elif (isinstance(args, (list, tuple)) and args and OPEN_A.match(str(args[0])) and "-a" in [str(a) for a in args]
          and mode() != "work"):                   # 03.12: фон/тест не запускает эти приложения и через `open -a`
        i = [str(a) for a in args].index("-a")
        app = _name(str(args[i + 1])) if i + 1 < len(args) else ""
        if app and APPS.search(f'application "{app}"') and not _running(app):
            return app, f'application "{app}"'
        return None, ""
    else:
        return None, ""
    for m in APPS.finditer(text):
        app = _name(m.group(1))
        if not _running(app):
            return app, text
    return None, text


def _bg_allowed(app: str) -> bool:
    try:
        d = json.loads(STAMP.read_text())
    except Exception:  # noqa: BLE001
        d = {}
    if time.time() - d.get(app, 0) < BG_EVERY:
        return False
    d[app] = time.time()
    try:
        STAMP.parent.mkdir(exist_ok=True)
        STAMP.write_text(json.dumps(d))
    except OSError:
        pass
    return True


def _quit(app: str) -> None:
    """Закрыть, если хозяин не вывел приложение на экран (оно всё ещё скрыто)."""
    with _lock:
        _timers.pop(app, None)
    try:
        if not _running(app):
            return
        r = _run(["osascript", "-e", f'tell application "System Events" to get visible of process "{app}"'],
                 capture_output=True, text=True, timeout=5)
        if r.stdout.strip() == "true":
            return
        _run(["osascript", "-e", f'tell application "{app}" to quit'], capture_output=True, timeout=10)
    except Exception:  # noqa: BLE001
        pass


def _later(app: str) -> None:
    with _lock:
        t = _timers.pop(app, None)
        if t:
            t.cancel()
        t = _timers[app] = threading.Timer(QUIT_AFTER, _quit, [app])
        t.daemon = True
        t.start()


def _flush() -> None:
    for app in list(_timers):
        t = _timers.get(app)
        if t:
            t.cancel()
        _quit(app)


atexit.register(_flush)


def _open_hidden(app: str) -> None:
    try:
        _run(["/usr/bin/open", "-gj", "-a", app], capture_output=True, timeout=10)
        for _ in range(20):
            if _running(app):
                break
            time.sleep(0.25)
        time.sleep(1.0)
    except Exception:  # noqa: BLE001
        pass


def _empty(kw):
    return "" if (kw.get("text") or kw.get("universal_newlines") or kw.get("encoding")) else b""


def _plan(args, kw) -> tuple[str, str | None]:
    """('run' | 'empty' | 'open', приложение)."""
    app, text = closed_app(args, kw)
    if not app:
        if text:                                   # приложение уже открыто нами — отложить закрытие
            for m in APPS.finditer(text):
                if _name(m.group(1)) in _timers:
                    _later(_name(m.group(1)))
        return "run", None
    md, keep = mode(), bool(KEEP.search(text))
    if md == "block":
        return "empty", app
    if keep:                                       # «открой почту», «включи музыку» — открыть и оставить
        return ("run", None) if md == "work" else ("empty", app)
    if app in MEDIA:                               # ради справки медиа не запускаем
        return "empty", app
    if md == "bg":                                 # 03.12 хозяин: «чтобы не открывались» — фон не открывает никогда
        return "empty", app
    return "open", app


def run(*a, **kw):
    args = a[0] if a else kw.get("args")
    what, app = _plan(args, kw)
    if what == "empty":
        out = _empty(kw)
        cap = kw.get("capture_output")
        return subprocess.CompletedProcess(args, 0, stdout=out if cap or kw.get("stdout") else None,
                                           stderr=out if cap or kw.get("stderr") else None)
    if what == "open":
        _open_hidden(app)
        try:
            return _run(*a, **kw)
        finally:
            _later(app)
    return _run(*a, **kw)


def check_output(*a, **kw):
    args = a[0] if a else kw.get("args")
    what, app = _plan(args, kw)
    if what == "empty":
        return _empty(kw)
    if what == "open":
        _open_hidden(app)
        try:
            return _check_output(*a, **kw)
        finally:
            _later(app)
    return _check_output(*a, **kw)


subprocess.run = run
subprocess.check_output = check_output

"""Проекты-папки (как в Claude Code), настоящий терминал во вкладке браузера и кнопка слуха.

Проекты: memory/projects.json. Чат без поля "project" — в проекте «Общее».
Терминал: zsh в псевдотерминале (PTY) в папке проекта; вывод — SSE, ввод — POST.
Опасные команды ловим по нажатию Enter тем же shell_agent.danger(), что и у терминал-агента.
"""
from __future__ import annotations

import codecs
import fcntl
import json
import os
import re
import signal
import struct
import subprocess
import termios
import threading
import time
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

import altron as A

router = APIRouter()
PROJECTS = A.MEM / "projects.json"
CHATS = A.MEM / "chats"
GENERAL = {"id": "general", "name": "Общее", "path": str(Path.home() / "Altron-code" / "work")}
VENDOR = A.ROOT / "ui" / "vendor"
MIC_OFF = Path(os.environ.get("ALTRON_APP_DIR") or Path.home() / "Library/Application Support/Altron") / "mic_off"


# ---------- проекты ----------
def projects() -> list[dict]:
    try:
        items = json.loads(PROJECTS.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        items = []
    items = [p for p in items if p.get("id") != "general"]
    return [GENERAL] + items


def save_projects(items: list[dict]) -> None:
    PROJECTS.write_text(json.dumps([p for p in items if p["id"] != "general"], ensure_ascii=False, indent=1),
                        encoding="utf-8")


def project(pid: str | None) -> dict:
    return next((p for p in projects() if p["id"] == (pid or "general")), GENERAL)


def project_path(pid: str | None) -> str:
    """Папка проекта для терминал-агента и терминала (создаём «Общее», если его нет)."""
    p = project(pid)["path"]
    if p == GENERAL["path"]:
        Path(p).mkdir(parents=True, exist_ok=True)
    return p


def _chats() -> list[dict]:
    out = []
    for f in A.real(CHATS.glob("*.json")):
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
            out.append({"id": c["id"], "title": c.get("title") or "Новый чат", "updated": c.get("updated", ""),
                        "project": c.get("project") or "general", "parent": c.get("parent"),   # 04.12 code-mode
                        "pinned": bool(c.get("pinned")), "archived": bool(c.get("archived")), "mode": c.get("mode") or "chat", "folder": c.get("folder"),
                        "kids": len(c.get("children", []))})
        except (json.JSONDecodeError, KeyError, OSError):
            pass
    return sorted(out, key=lambda x: x["updated"], reverse=True)


@router.get("/api/projects")
def list_projects():
    ids = {p["id"] for p in projects()}
    chats = _chats()
    out = []
    for p in projects():
        mine = [c for c in chats if c["project"] == p["id"] or (p["id"] == "general" and c["project"] not in ids)]
        out.append({**p, "exists": Path(p["path"]).is_dir() or p["id"] == "general", "chats": mine})
    return {"projects": out}


class OpenReq(BaseModel):
    path: str


@router.post("/api/projects")
def open_project(r: OpenReq):
    import repo_cmd
    raw = r.path.strip().strip("'\"")
    if repo_cmd.URL.search(raw) or (repo_cmd.SLUG.fullmatch(raw) and not Path(os.path.expanduser(raw)).is_dir()):
        try:   # ссылка на GitHub или owner/name → клон в ~/Altron-code/<имя>
            path, full = repo_cmd.clone(raw)
        except Exception as e:  # noqa: BLE001
            return JSONResponse({"error": str(e)[:300]}, 400)
        A.log("repo_clone", repo=full, path=path, source="ui")
        r = OpenReq(path=path)
    path = os.path.realpath(os.path.expanduser(r.path.strip().strip("'\"")))
    if not r.path.strip() or not Path(path).is_dir():
        return JSONResponse({"error": f"Папки нет: {r.path}"}, 400)
    items = projects()
    for p in items:
        if p["path"] == path:
            return {"project": p}
    pid = re.sub(r"[^\w-]+", "-", Path(path).name.lower()).strip("-")[:30] or "folder"
    while any(p["id"] == pid for p in items):
        pid += "-2"
    p = {"id": pid, "name": Path(path).name or path, "path": path}
    save_projects(items + [p])
    A.log("project_open", path=path)
    return {"project": p}


@router.delete("/api/projects/{pid}")
def close_project(pid: str):
    """Убрать проект из списка. Папку не трогаем, его чаты переезжают в «Общее»."""
    if pid == "general":
        return JSONResponse({"error": "«Общее» убрать нельзя"}, 400)
    save_projects([p for p in projects() if p["id"] != pid])
    for f in A.real(CHATS.glob("*.json")):
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
            if c.get("project") == pid:
                c["project"] = "general"
                f.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        except (json.JSONDecodeError, OSError):
            pass
    t = TERMS.pop(pid, None)
    if t:
        t.close()
    return {"ok": True}


@router.post("/api/projects/pick")
def pick_folder():
    """Родное окно macOS «Выбрать папку»."""
    r = subprocess.run(["osascript", "-e", 'POSIX path of (choose folder with prompt "Папка проекта для Альтрона")'],
                       capture_output=True, text=True, timeout=300)
    path = r.stdout.strip()
    return {"path": path.rstrip("/") or ""} if r.returncode == 0 else {"path": ""}


@router.get("/api/fs/dirs")
def dirs(path: str = "~/"):
    """Подсказки для поля пути: подпапки."""
    raw = os.path.expanduser(path or "~/")
    base, pre = (raw, "") if raw.endswith("/") else (os.path.dirname(raw), os.path.basename(raw))
    try:
        names = sorted(n for n in os.listdir(base or "/") if not n.startswith(".") and n.lower().startswith(pre.lower())
                       and os.path.isdir(os.path.join(base or "/", n)))[:40]
    except OSError:
        names = []
    home = str(Path.home())
    return {"dirs": [os.path.join(base, n).replace(home, "~", 1) + "/" for n in names]}


# ---------- терминал ----------
class Term:
    def __init__(self, pid: str, cwd: str):
        self.pid, self.cwd = pid, cwd
        self.master, slave = os.openpty()
        env = {**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor", "LANG": "en_US.UTF-8",
               "PATH": "/opt/homebrew/bin:" + str(Path.home() / ".local/bin") + ":" + os.environ.get("PATH", "/usr/bin:/bin")}
        env.pop("VIRTUAL_ENV", None)
        self.p = subprocess.Popen(["/bin/zsh", "-l"], cwd=cwd, env=env, stdin=slave, stdout=slave, stderr=slave,
                                  start_new_session=True, close_fds=True,
                                  preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(slave)
        self.buf: list[bytes] = []      # кусочки вывода; seq = номер кусочка
        self.base = 0                   # seq первого кусочка в buf
        self.cond = threading.Condition()
        self.line = ""                  # что набрано в текущей строке (для проверки опасных команд)
        self.dead = False
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while True:
            try:
                data = os.read(self.master, 65536)
            except OSError:
                data = b""
            with self.cond:
                if not data:
                    self.dead = True
                    self.cond.notify_all()
                    return
                self.buf.append(data)
                if len(self.buf) > 2000:   # держим последние ~2000 кусочков для переподключения
                    drop = len(self.buf) - 2000
                    self.buf, self.base = self.buf[drop:], self.base + drop
                self.cond.notify_all()

    def write(self, data: str) -> None:
        os.write(self.master, data.encode())

    def resize(self, cols: int, rows: int) -> None:
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def alive(self) -> bool:
        return not self.dead and self.p.poll() is None

    def close(self):
        try:
            os.killpg(self.p.pid, signal.SIGHUP)
        except Exception:  # noqa: BLE001
            pass
        try:
            os.close(self.master)
        except OSError:
            pass


TERMS: dict[str, Term] = {}


def term(pid: str) -> Term:
    t = TERMS.get(pid)
    if not t or not t.alive():
        if t:
            t.close()
        t = TERMS[pid] = Term(pid, project_path(pid))
    return t


@router.post("/api/term/{pid}/open")
def term_open(pid: str):
    t = term(pid)
    return {"ok": True, "cwd": t.cwd}


@router.get("/api/term/{pid}/stream")
def term_stream(pid: str, since: int = 0):
    t = term(pid)

    def gen():
        seq, last = max(since, t.base), time.time()
        dec = codecs.getincrementaldecoder("utf-8")("replace")
        while True:
            with t.cond:
                if seq - t.base >= len(t.buf) and not t.dead:
                    t.cond.wait(timeout=15)
                chunk = b"".join(t.buf[max(0, seq - t.base):])
                seq = t.base + len(t.buf)
                dead = t.dead
            if chunk:
                yield f"data: {json.dumps({'out': dec.decode(chunk), 'seq': seq}, ensure_ascii=False)}\n\n"
            elif time.time() - last > 14:
                yield ": ping\n\n"   # браузер закрыл вкладку → запись упадёт → поток закончится
            last = time.time() if chunk else last
            if dead:
                yield f"data: {json.dumps({'exit': True})}\n\n"
                return

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


class TermIn(BaseModel):
    data: str
    force: bool = False


def _track(line: str, data: str) -> str:
    """Грубо повторяем строку ввода: буквы, Backspace, Ctrl+C/U. Стрелки/история — строку не знаем."""
    data = re.sub(r"\x1b\[[0-9;]*[A-Za-z~]|\x1bO.", "\x00", data)
    for ch in data:
        if ch in "\x7f\b":
            line = line[:-1]
        elif ch in "\x03\x15":
            line = ""
        elif ch == "\x00":
            line += "\x00"   # метка «строка могла поменяться (стрелки, история)»
        elif ch >= " " or ch == "\t":
            line += ch
    return line


@router.post("/api/term/{pid}/input")
def term_input(pid: str, r: TermIn):
    import shell_agent
    t = term(pid)
    data = r.data
    line, pos = t.line, 0
    for m in re.finditer(r"\r\n|\r|\n", data):   # #258: проверяем КАЖДУЮ строку; \n — тоже ввод
        head = data[pos:m.start()]
        cmd = _track(line, head).replace("\x00", "").strip()
        d = shell_agent.danger(cmd, t.cwd, t.cwd, strict=False) if cmd else None   # 23.12: хозяин печатает сам — белый список только для агентов
        if d and d[0] == "never":                   # «never» флагом клиента не снимается
            t.write(data[:pos] + head + "\x15")    # стереть строку, не выполняя
            t.line = ""
            return {"blocked": d[1], "cmd": cmd}
        if d and not (r.force and pos == 0):        # force подтверждает только первую строку
            t.write(data[:pos] + head)
            t.line = _track(line, head)
            return {"confirm": d[1], "cmd": cmd}
        if d:
            A.log("term_danger_yes", project=pid)
        line, pos = "", m.end()
    t.line = _track(line, data[pos:])
    t.write(data)
    return {"ok": True}


class Size(BaseModel):
    cols: int
    rows: int


@router.post("/api/term/{pid}/resize")
def term_resize(pid: str, s: Size):
    term(pid).resize(max(10, s.cols), max(3, s.rows))
    return {"ok": True}


@router.post("/api/term/{pid}/restart")
def term_restart(pid: str):
    t = TERMS.pop(pid, None)
    if t:
        t.close()
    return term_open(pid)


@router.get("/api/agent/steps")
def agent_steps(since: int = 0):
    """Шаги терминал-агента (core/shell_agent.py) для вкладки «Агент»."""
    import shell_agent
    steps = getattr(shell_agent, "STEPS", [])
    total = getattr(shell_agent, "STEPS_TOTAL", len(steps))
    first = total - len(steps)
    return {"steps": steps[max(0, since - first):], "next": total}


@router.get("/vendor/{name}")
def vendor(name: str):
    p = VENDOR / Path(name).name
    return FileResponse(p) if p.exists() else JSONResponse({"error": "нет"}, 404)


# ---------- слух Альтрона (флаг mic_off, тот же, что у меню и утренней сводки) ----------
class MicReq(BaseModel):
    on: bool


@router.get("/api/mic")
def mic_state():
    return {"on": not MIC_OFF.exists()}


@router.post("/api/mic")
def mic_set(r: MicReq):
    if r.on:
        MIC_OFF.unlink(missing_ok=True)
    else:
        MIC_OFF.parent.mkdir(parents=True, exist_ok=True)
        MIC_OFF.write_text(str(time.time()))
    A.log("mic", on=r.on, source="ui")
    return mic_state()



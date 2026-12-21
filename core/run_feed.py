"""21.12: лента «Запуски» в панели терминала большого окна (ui/index.html, вкладка «Запуски»).

Сюда пишут: код-агент (code_agent.t_run — каждая команда и её живой вывод),
code_launch (серверы, консольные и pygame-программы — хвост их журнала cache/runs/<имя>.log).
Окно читает поток /api/runs/stream (SSE) и рисует его в xterm, кнопка «Стоп» / Ctrl+C → /api/runs/stop.
Доступ — как у всех /api: только 127.0.0.1 и ключ/Origin (server.py, _origin_guard).
"""
from __future__ import annotations

import codecs
import json
import os
import signal
import threading
import time

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

router = APIRouter()
_BUF: list[str] = []
_BASE = 0                 # seq первого кусочка в _BUF
_COND = threading.Condition()
_AGENT: dict = {"p": None, "cmd": ""}
_MAX = 3000
_MAX_CHARS = 4_000_000   # ~4 МБ хвоста: окно при переподключении получает не больше этого
_SIZE = 0


def _crlf(s: str) -> str:
    return s.replace("\r\n", "\n").replace("\n", "\r\n")


def put(text: str) -> None:
    global _BUF, _BASE
    if not text:
        return
    with _COND:
        _BUF.append(_crlf(text))
        global _SIZE
        _SIZE += len(_BUF[-1])
        drop = 0
        while len(_BUF) - drop > 1 and (len(_BUF) - drop > _MAX or _SIZE > _MAX_CHARS):
            _SIZE -= len(_BUF[drop])
            drop += 1
        if drop:
            _BUF, _BASE = _BUF[drop:], _BASE + drop
        _COND.notify_all()


def head(who: str, cmd: str, where: str = "") -> None:
    t = time.strftime("%H:%M:%S")
    put(f"\n\x1b[2m{t} · {who}{(' · ' + where) if where else ''}\x1b[0m\n\x1b[36m$ {cmd}\x1b[0m\n")


def done(code, secs: float) -> None:
    if code == 0:
        put(f"\x1b[32m✓ готово\x1b[0m \x1b[2m{secs:.1f} с\x1b[0m\n")
    elif code is None:
        put(f"\x1b[33m■ остановлено по времени\x1b[0m \x1b[2m{secs:.1f} с\x1b[0m\n")
    elif code < 0:
        put("\x1b[33m■ остановлено\x1b[0m\n")
    else:
        put(f"\x1b[31m✗ код выхода {code}\x1b[0m \x1b[2m{secs:.1f} с\x1b[0m\n")


def note(text: str, color: int = 2) -> None:
    put(f"\x1b[{color}m{text}\x1b[0m\n")


# ---------- команда код-агента ----------
def agent_start(p, cmd: str) -> None:
    _AGENT.update(p=p, cmd=cmd)


def agent_end(p) -> None:
    if _AGENT.get("p") is p:
        _AGENT.update(p=None, cmd="")


def pump(p, out: list[str] | None = None) -> str:
    """Читает stdout процесса кусками (видны и строки без \\n), пишет в ленту и в out, возвращает весь вывод."""
    dec = codecs.getincrementaldecoder("utf-8")("replace")
    out = [] if out is None else out
    fd = p.stdout.fileno()
    while True:
        try:
            b = os.read(fd, 8192)
        except OSError:
            b = b""
        if not b:
            break
        s = dec.decode(b)
        out.append(s)
        put(s)
    tail = dec.decode(b"", final=True)
    if tail:
        out.append(tail)
        put(tail)
    return "".join(out)


# ---------- журнал запущенного сервера / программы ----------
def _alive(pid: int) -> bool:
    import code_launch   # там же «зомби» забираются waitpid
    return code_launch._alive(pid)


def follow(name: str, path: str, offset: int, pid: int) -> None:
    """Хвост cache/runs/<имя>.log в ленту, пока жив процесс."""
    def go():
        dec = codecs.getincrementaldecoder("utf-8")("replace")
        pos, gone = offset, 0
        while True:
            try:
                with open(path, "rb") as f:
                    f.seek(pos)
                    b = f.read(65536)
                    pos += len(b)
            except OSError:
                b = b""
            if b:
                put(dec.decode(b))
                continue
            if not _alive(pid):
                gone += 1
                if gone > 2:
                    note(f"■ {name} завершён")
                    return
            time.sleep(0.3)
    threading.Thread(target=go, daemon=True, name=f"feed-{name}").start()


# ---------- остановка ----------
def stop(name: str | None = None) -> list[str]:
    import code_launch
    stopped: list[str] = []
    p = _AGENT.get("p")
    if p is not None and name in (None, "", "agent", "last") and p.poll() is None:
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except OSError:
            pass
        stopped.append("команда агента")
    live = code_launch.runs()
    if name == "last":
        live = [] if stopped else live[-1:]
    elif name not in (None, ""):
        live = [r for r in live if r["name"] == name]
    for r in live:
        code_launch.stop_one(r)
        stopped.append(r["name"])
    if stopped:
        note("■ Стоп: " + ", ".join(stopped), 33)
    return stopped


def status() -> dict:
    import code_launch
    p = _AGENT.get("p")
    return {"agent": _AGENT.get("cmd") if p is not None and p.poll() is None else "",
            "runs": [{k: r.get(k) for k in ("name", "kind", "url", "at")} for r in code_launch.runs()]}


# ---------- API ----------
@router.get("/api/runs")
def runs_list():
    return status()


class StopReq(BaseModel):
    name: str | None = None


@router.post("/api/runs/stop")
def runs_stop(r: StopReq):
    return {"stopped": stop(r.name), **status()}


@router.get("/api/runs/stream")
def runs_stream(since: int = 0):
    def gen():
        seq, last = max(since, _BASE), time.time()
        yield f"data: {json.dumps({'seq': seq, **status()}, ensure_ascii=False)}\n\n"
        while True:
            with _COND:
                if seq - _BASE >= len(_BUF):
                    _COND.wait(timeout=10)
                seq = max(seq, _BASE)
                chunk = "".join(_BUF[seq - _BASE:])
                seq = _BASE + len(_BUF)
            if chunk:
                last = time.time()
                yield f"data: {json.dumps({'out': chunk, 'seq': seq, **status()}, ensure_ascii=False)}\n\n"
            elif time.time() - last > 9:
                last = time.time()
                yield f"data: {json.dumps({'seq': seq, **status()}, ensure_ascii=False)}\n\n"   # заодно «что запущено»

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

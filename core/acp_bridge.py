"""Минимальный ACP (Agent Client Protocol) для Альтрона: редактор/клиент открывает сессию и говорит с Альтроном (496, 03.12.2026).

JSON-RPC 2.0 по stdio, по строке на сообщение. Поддержано: initialize, session/new, session/prompt (ответ приходит
уведомлением session/update agent_message_chunk, потом результат stopReason=end_turn), session/cancel, session/list.
Сессия ACP привязана к своей истории Альтрона (A.STATE общий, опасное спрашивает guard — следующий prompt «да»/«нет»).
Привязки лежат в memory/acp_sessions.json. Запуск клиентом:  venv/bin/python core/acp_bridge.py
Не поддержано: файлы/терминал клиента (fs/*, terminal/*), загрузка старых сессий (loadSession=false) — честно сообщается в initialize.
"""
from __future__ import annotations

import json
import re
import secrets
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
BIND = ROOT / "memory" / "acp_sessions.json"
HANDLER = None     # подмена в тестах: fn(text) -> str
_sessions: dict[str, dict] = {}


def _save() -> None:
    try:
        BIND.parent.mkdir(parents=True, exist_ok=True)
        tmp = BIND.with_suffix(".tmp")
        tmp.write_text(json.dumps(_sessions, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(BIND)
    except OSError:
        pass


def _ask(text: str) -> str:
    if HANDLER:
        return HANDLER(text)
    real = sys.stdout
    sys.stdout = sys.stderr
    try:
        import altron as A
        return str(A.handle(text) or "Хорошо.")
    finally:
        sys.stdout = real


def handle(req: dict) -> list[dict]:
    """→ список исходящих сообщений (уведомления и ответ)."""
    mid, method, p = req.get("id"), req.get("method", ""), req.get("params") or {}
    out: list[dict] = []

    def ok(res):
        return {"jsonrpc": "2.0", "id": mid, "result": res}
    if method == "initialize":
        return [ok({"protocolVersion": 1, "agentCapabilities": {"loadSession": False, "promptCapabilities": {}},
                    "authMethods": [], "agentInfo": {"name": "altron", "version": "1"}})]
    if method == "session/new":
        sid = "sess_" + secrets.token_hex(6)
        _sessions[sid] = {"cwd": str(p.get("cwd") or ""), "created": int(time.time()), "turns": 0}
        _save()
        return [ok({"sessionId": sid})]
    if method == "session/list":
        return [ok({"sessions": [{"sessionId": k, "cwd": v["cwd"]} for k, v in _sessions.items()]})]
    if method == "session/cancel":
        return []
    if method == "session/prompt":
        sid = p.get("sessionId")
        if sid not in _sessions:
            return [{"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "нет такой сессии"}}]
        text = " ".join(b.get("text", "") for b in (p.get("prompt") or []) if isinstance(b, dict) and b.get("type") == "text").strip()
        reply = _ask(text) if text else "Пустой запрос."
        _sessions[sid]["turns"] += 1
        _save()
        out.append({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": sid, "update": {
            "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": reply}}}})
        out.append(ok({"stopReason": "end_turn"}))
        return out
    if mid is None:
        return []
    return [{"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"метод {method} не поддержан"}}]


def main() -> None:
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msgs = handle(json.loads(line))
        except ValueError:
            msgs = [{"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}]
        for m in msgs:
            sys.stdout.write(json.dumps(m, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def command(text: str, state: dict) -> str | None:
    if re.match(r"^как подключить альтрона по acp$|^acp для альтрона$", (text or "").strip().lower().rstrip(".!?")):
        return ("Альтрон умеет ACP (минимально: сессии и разговор). Агент в редакторе: команда "
                f"{ROOT}/venv/bin/python {ROOT}/core/acp_bridge.py. Файлы и терминал клиента пока не используются.")
    return None


def selftest() -> bool:
    global HANDLER, BIND
    import tempfile
    old = HANDLER, BIND
    with tempfile.TemporaryDirectory() as td:
        BIND, HANDLER = Path(td) / "a.json", lambda t: "эхо " + t
        try:
            a = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}})[0]["result"]
            sid = handle({"jsonrpc": "2.0", "id": 2, "method": "session/new", "params": {"cwd": "/x"}})[0]["result"]["sessionId"]
            r = handle({"jsonrpc": "2.0", "id": 3, "method": "session/prompt", "params": {"sessionId": sid,
                        "prompt": [{"type": "text", "text": "привет"}]}})
            bad = handle({"jsonrpc": "2.0", "id": 4, "method": "session/prompt", "params": {"sessionId": "zz", "prompt": []}})[0]
            return (a["protocolVersion"] == 1 and r[0]["method"] == "session/update" and r[0]["params"]["update"]["content"]["text"] == "эхо привет"
                    and r[1]["result"]["stopReason"] == "end_turn" and "error" in bad and json.loads(BIND.read_text())[sid]["turns"] == 1
                    and handle({"jsonrpc": "2.0", "id": 5, "method": "zzz"})[0]["error"]["code"] == -32601 and command("привет", {}) is None)
        finally:
            HANDLER, BIND = old
            _sessions.clear()


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        print("selftest:", selftest())
    else:
        main()

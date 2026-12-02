"""MCP-сервер безопасности, CLI и Git (stdio, JSON-RPC 2.0, без библиотек). 03.12, чат jarvis-security.

Подключение (Claude Code и другие агенты на этом Маке):
  claude mcp add altron-security -- <папка Альтрона>/venv/bin/python <папка Альтрона>/core/mcp_security.py
Инструменты ТОЛЬКО на чтение: check_shell (оценка команды, сама команда НЕ запускается), audit_code (статический аудит
папки/файла), code_map (импорты/функции/экспорты), check_url (SSRF), vuln_scan (OSV.dev), git_status/git_log/git_diff
(только в папках внутри ~ и /Volumes, без секретных). Каждый вызов пишется в журнал аудита с хеш-цепочкой.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

S_ = {"type": "string"}
TOOLS = [
    {"name": "check_shell", "description": "Оценить shell-команду: safe / ask / block и почему (не выполняет).",
     "inputSchema": {"type": "object", "properties": {"command": S_}, "required": ["command"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "audit_code", "description": "Статический аудит папки или файла: eval/exec, сеть, секреты, инъекции.",
     "inputSchema": {"type": "object", "properties": {"path": S_}, "required": ["path"]}, "annotations": {"readOnlyHint": True}},
    {"name": "code_map", "description": "Импорты, функции, классы и экспорты кода.",
     "inputSchema": {"type": "object", "properties": {"path": S_}, "required": ["path"]}, "annotations": {"readOnlyHint": True}},
    {"name": "check_url", "description": "Можно ли скачивать ссылку (защита от SSRF).",
     "inputSchema": {"type": "object", "properties": {"url": S_}, "required": ["url"]}, "annotations": {"readOnlyHint": True}},
    {"name": "vuln_scan", "description": "Уязвимые пакеты Python-окружения Альтрона (OSV.dev) и открытые порты.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "git_status", "description": "git status --short в репозитории.",
     "inputSchema": {"type": "object", "properties": {"repo": S_}, "required": ["repo"]}, "annotations": {"readOnlyHint": True}},
    {"name": "git_log", "description": "Последние 20 коммитов.",
     "inputSchema": {"type": "object", "properties": {"repo": S_}, "required": ["repo"]}, "annotations": {"readOnlyHint": True}},
    {"name": "git_diff", "description": "git diff --stat (без содержимого файлов).",
     "inputSchema": {"type": "object", "properties": {"repo": S_}, "required": ["repo"]}, "annotations": {"readOnlyHint": True}},
]


def _path(p: str) -> Path:
    import security_ops as O
    ok, why = O.safe_path(p)
    if not ok:
        raise ValueError(why)
    return Path(p).expanduser().resolve()


def _git(repo: str, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(_path(repo)), "-c", "core.hooksPath=/dev/null", *args],
                       capture_output=True, text=True, timeout=30)
    return (r.stdout or r.stderr)[-6000:]


def call(name: str, a: dict) -> str:
    import security as S
    import security_ops as O
    O.audit("mcp_security", tool=name)
    if name == "check_shell":
        return json.dumps(S.check_shell(a.get("command", "")), ensure_ascii=False)
    if name == "audit_code":
        return json.dumps(S.audit_code(_path(a.get("path", ""))), ensure_ascii=False)
    if name == "code_map":
        import security_plus as P
        return json.dumps(P.code_map(_path(a.get("path", ""))), ensure_ascii=False)
    if name == "check_url":
        ok, why = S.safe_url(a.get("url", ""))
        return "можно" if ok else f"нельзя: {why}"
    if name == "vuln_scan":
        return O.vuln_text()
    if name == "git_status":
        return _git(a.get("repo", ""), "status", "--short", "--branch")
    if name == "git_log":
        return _git(a.get("repo", ""), "log", "--oneline", "-20")
    if name == "git_diff":
        return _git(a.get("repo", ""), "diff", "--stat")
    raise ValueError(f"нет инструмента {name}")


def handle(req: dict) -> dict | None:
    mid, method = req.get("id"), req.get("method", "")
    if mid is None:
        return None
    try:
        if method == "initialize":
            res = {"protocolVersion": (req.get("params") or {}).get("protocolVersion", "2024-11-05"),
                   "capabilities": {"tools": {}}, "serverInfo": {"name": "altron-security", "version": "1.0"}}
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            p = req.get("params") or {}
            res = {"content": [{"type": "text", "text": call(p.get("name", ""), p.get("arguments") or {})}]}
        elif method == "ping":
            res = {}
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": res}
    except Exception as e:  # noqa: BLE001
        return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": f"ошибка: {e}"}], "isError": True}}


def main() -> None:
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            out = handle(json.loads(line))
        except ValueError:
            out = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        if out:
            sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def selftest() -> bool:
    a = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    b = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    c = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "check_shell", "arguments": {"command": "ls"}}})
    d = handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "audit_code", "arguments": {"path": "~/.ssh"}}})
    return (a["result"]["serverInfo"]["name"] == "altron-security" and len(b["result"]["tools"]) == 8
            and "safe" in c["result"]["content"][0]["text"] and d["result"].get("isError") is True)


if __name__ == "__main__":
    main()

"""Общая память для других агентов: MCP-сервер по stdio (без библиотек, JSON-RPC 2.0).

Подключение (Claude Code, Cursor, другие агенты на этом Маке):
  claude mcp add altron-memory -- <папка Альтрона>/venv/bin/python <папка Альтрона>/core/memory_mcp.py
Инструменты: memory_search, memory_facts, memory_remember, memory_entity, memory_goals.
Запись — только через фильтры brain.add_fact (инъекции и секреты не проходят), источник помечается «mcp»;
каждый вызов пишется в logs/memory_mcp.log (аудит). memory_remember можно выключить: config.yaml → memory_mcp_write: false.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
AUDIT = ROOT / "logs" / "memory_mcp.log"

TOOLS = [
    {"name": "memory_search", "description": "Поиск по долгой памяти Альтрона (факты, разговоры, конспекты, документы).",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "k": {"type": "integer"}}, "required": ["query"]}},
    {"name": "memory_facts", "description": "Действующие факты о хозяине (последние N).",
     "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}}}},
    {"name": "memory_remember", "description": "Записать факт о хозяине (проходит проверки на секреты и инъекции).",
     "inputSchema": {"type": "object", "properties": {"fact": {"type": "string"}}, "required": ["fact"]}},
    {"name": "memory_entity", "description": "Карточка человека/проекта из памяти.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "memory_goals", "description": "Долгие цели хозяина и прогресс по чекпойнтам.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "memory_path", "description": "Память как файлы: ls/cat/grep по путям /facts /entities /goals /lists /skills /dialogs /docs /code.",
     "inputSchema": {"type": "object", "properties": {"op": {"type": "string", "enum": ["ls", "cat", "grep"]}, "path": {"type": "string"},
                                                       "pattern": {"type": "string"}}, "required": ["op"]}},
    {"name": "task_handoff", "description": "Передать или забрать состояние задачи между агентами (Альтрон, Claude Code, Codex…).",
     "inputSchema": {"type": "object", "properties": {"task": {"type": "string"}, "state": {"type": "string"},
                                                       "op": {"type": "string", "enum": ["save", "load", "list"]}}, "required": ["op"]}},
    {"name": "memory_trips", "description": "Брони и поездки хозяина из почты.", "inputSchema": {"type": "object", "properties": {}}},
]
HANDOFF = ROOT / "memory" / "handoffs"


def _audit(name: str, args: dict) -> None:
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"t": dt.datetime.now().isoformat(timespec="seconds"), "tool": name, "args": args}, ensure_ascii=False) + "\n")


def call(name: str, a: dict) -> str:
    import brain
    _audit(name, a)
    if name == "memory_search":
        hs = brain.search(str(a.get("query", "")), k=min(int(a.get("k") or 5), 10))
        return "\n\n".join(f"[{h['kind']}: {h['title']}, {h['ts'][:10]}, {h['source']}]\n{h['text'][:1500]}" for h in hs) or "ничего"
    if name == "memory_facts":
        return "\n".join(f"- {f['text']}" for f in brain.facts(min(int(a.get("limit") or 50), 300))) or "нет фактов"
    if name == "memory_remember":
        import yaml
        cfg = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}
        if cfg.get("memory_mcp_write") is False:
            return "запись выключена хозяином"
        return "записал" if brain.add_fact(str(a.get("fact", "")), source="mcp") else "не записал (дубль, забыто или подозрительно)"
    if name == "memory_entity":
        import entities
        e = entities.find(str(a.get("name", "")))
        return entities.card(e) if e else "не знаю такого"
    if name == "memory_goals":
        import goals
        return goals.brief(10) or "нет целей"
    if name == "memory_path":
        import memfs
        op, path = a.get("op", "ls"), a.get("path", "/")
        if op == "ls":
            return "\n".join(memfs.ls(path))
        return memfs.cat(path) if op == "cat" else memfs.grep(a.get("pattern", ""), path)
    if name == "task_handoff":
        import re as _re
        op, task = a.get("op"), _re.sub(r"[^\wё-]+", "-", str(a.get("task", "")).lower())[:60]
        HANDOFF.mkdir(parents=True, exist_ok=True)
        if op == "list":
            return "\n".join(p.stem for p in HANDOFF.glob("*.json")) or "нет"
        f = HANDOFF / f"{task}.json"
        if op == "save":
            f.write_text(json.dumps({"task": a.get("task"), "state": str(a.get("state", ""))[:20000],
                                     "at": dt.datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False), encoding="utf-8")
            return "сохранено"
        return f.read_text(encoding="utf-8") if f.exists() else "нет такой задачи"
    if name == "memory_trips":
        import mail_index
        return json.dumps(mail_index.load_trips()[-20:], ensure_ascii=False)
    raise ValueError(f"нет инструмента {name}")


def handle(req: dict) -> dict | None:
    mid, method = req.get("id"), req.get("method", "")
    if mid is None:
        return None   # уведомления (initialized и т.п.)
    try:
        if method == "initialize":
            res = {"protocolVersion": (req.get("params") or {}).get("protocolVersion", "2024-11-05"),
                   "capabilities": {"tools": {}}, "serverInfo": {"name": "altron-memory", "version": "1.0"}}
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
    return a["result"]["serverInfo"]["name"] == "altron-memory" and len(b["result"]["tools"]) == 8 \
        and handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        print("selftest:", selftest())
    else:
        main()

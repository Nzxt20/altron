"""Общий MCP-клиент Альтрона со строгим списком серверов (02.12.2026, по OpenClaw/moltis mcp registry).

Работают ТОЛЬКО серверы из config/mcp_servers.yaml — команда запуска сверяется с файлом слово в слово, ничего
не ставится и не скачивается само. Инструменты видны мозгу как mcp__<сервер>__<инструмент>.
Чтение (имя из read_only или get/list/search/read…) — сразу; всё остальное — только после «да» хозяина (guard.ask).
Ответ сервера — чужой текст: оборачивается security.wrap_external (метка «чужой текст» + скан инъекций).

config/mcp_servers.yaml:
    servers:
      filesystem:
        command: ["npx", "-y", "@modelcontextprotocol/server-filesystem", "~/Altron-code"]
        read_only: [read_file, list_directory, search_files]   # без «да»
        enabled: true
"""
from __future__ import annotations

import json
import os
import re
import select
import subprocess
import threading
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "config" / "mcp_servers.yaml"
READISH = re.compile(r"^(get|list|read|search|find|show|fetch|query|describe|status)[_-]", re.I)
NAME = re.compile(r"^[a-z0-9_-]{1,40}$")
_lock = threading.RLock()
_procs: dict[str, subprocess.Popen] = {}
_tools: dict[str, list[dict]] = {}
_id = [0]


def servers() -> dict[str, dict]:
    """Строгий список: только включённые записи с безопасным именем и командой-списком."""
    try:
        data = yaml.safe_load(CONF.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    out = {}
    for name, cfg in (data.get("servers") or {}).items():
        if not isinstance(cfg, dict) or not cfg.get("enabled", True) or not NAME.match(str(name)):
            continue
        cmd = cfg.get("command")
        if isinstance(cmd, list) and cmd and all(isinstance(x, str) for x in cmd):
            out[str(name)] = cfg
        elif isinstance(cfg.get("url"), str) and re.match(r"^https?://", cfg["url"]):   # 719: streamable HTTP
            out[str(name)] = cfg
        elif cfg.get("virtual") in ("openapi", "site") and cfg.get("spec"):   # 528/438: виртуальный сервер (mcp_hub)
            out[str(name)] = cfg
    return out


def _rpc(proc: subprocess.Popen, method: str, params: dict | None = None, timeout: float = 20, notify: bool = False):
    msg = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        msg["params"] = params
    if not notify:
        _id[0] += 1
        msg["id"] = _id[0]
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    if notify:
        return None
    end = time.time() + timeout
    while time.time() < end:
        r, _, _ = select.select([proc.stdout], [], [], max(0.05, end - time.time()))
        if not r:
            continue
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("MCP-сервер закрылся")
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("method") and "id" not in d:   # 643: уведомление сервера → события MCP
            try:
                import mcp_hub
                mcp_hub.fire(next((n for n, q in _procs.items() if q is proc), "?"), str(d["method"]), d.get("params") or {})
            except Exception:  # noqa: BLE001
                pass
            continue
        if d.get("id") == msg["id"]:
            if d.get("error"):
                raise RuntimeError(str(d["error"].get("message", d["error"]))[:300])
            return d.get("result") or {}
    raise TimeoutError(f"MCP {method}: нет ответа {timeout:.0f} с")


_http_sess: dict[str, str] = {}


def _sse_json(text: str, want_id) -> dict | None:
    """Достаёт ответ с нужным id из тела text/event-stream."""
    for block in text.split("\n\n"):
        data = "".join(l[5:].strip() for l in block.splitlines() if l.startswith("data:"))
        if data:
            try:
                d = json.loads(data)
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("id") == want_id:
                return d
    return None


def http_rpc(name: str, cfg: dict, method: str, params: dict | None = None, timeout: float = 30, notify: bool = False):
    """719: MCP по streamable HTTP — POST JSON-RPC; ответ JSON или SSE; заголовок Mcp-Session-Id запоминается."""
    import httpx
    msg = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        msg["params"] = params
    if not notify:
        _id[0] += 1
        msg["id"] = _id[0]
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
         "MCP-Protocol-Version": "2025-06-18"}
    h.update({str(k): str(v) for k, v in (cfg.get("headers") or {}).items()})
    if _http_sess.get(name):
        h["Mcp-Session-Id"] = _http_sess[name]
    r = httpx.post(cfg["url"], json=msg, headers=h, timeout=timeout, follow_redirects=False)
    if r.headers.get("mcp-session-id"):
        _http_sess[name] = r.headers["mcp-session-id"]
    if notify:
        return None
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}")
    if "text/event-stream" in r.headers.get("content-type", ""):
        d = _sse_json(r.text, msg["id"])
    else:
        try:
            d = r.json()
        except ValueError:
            d = None
    if not isinstance(d, dict):
        raise RuntimeError("MCP по HTTP: пустой ответ")
    if d.get("error"):
        raise RuntimeError(str(d["error"].get("message", d["error"]))[:300])
    return d.get("result") or {}


def request(name: str, cfg: dict, method: str, params: dict | None = None, timeout: float = 30):
    """Единая точка: stdio-процесс, HTTP или виртуальный сервер."""
    if cfg.get("virtual"):
        import mcp_hub
        return mcp_hub.virtual_request(name, cfg, method, params or {})
    if cfg.get("url") and not cfg.get("command"):
        if name not in _http_sess:
            http_rpc(name, cfg, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                               "clientInfo": {"name": "altron", "version": "1"}}, timeout=timeout)
            http_rpc(name, cfg, "notifications/initialized", notify=True)
            _http_sess.setdefault(name, "")
        return http_rpc(name, cfg, method, params, timeout=timeout)
    return _rpc(_start(name, cfg), method, params, timeout=timeout)


def _start(name: str, cfg: dict) -> subprocess.Popen:
    p = _procs.get(name)
    if p and p.poll() is None:
        return p
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "USER", "LANG", "TMPDIR")}
    env.update({k: str(v) for k, v in (cfg.get("env") or {}).items()})
    p = subprocess.Popen(cfg["command"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True, env=env, cwd=cfg.get("cwd") or str(ROOT), start_new_session=True)
    _rpc(p, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "altron", "version": "1"}}, timeout=30)
    _rpc(p, "notifications/initialized", notify=True)
    _procs[name] = p
    return p


def tools_of(name: str) -> list[dict]:
    with _lock:
        if name in _tools:
            return _tools[name]
        cfg = servers().get(name)
        if not cfg:
            return []
        try:
            res = request(name, cfg, "tools/list", {}, timeout=30)
            _tools[name] = [t for t in res.get("tools", []) if isinstance(t, dict) and t.get("name")]
        except Exception:  # noqa: BLE001
            _tools[name] = []
        return _tools[name]


# 21.12 nb-mcp M1: на шум/беседу («расскажи анекдот», «сделай громкость на») tool_route звал schemas() → 4 процесса
# app_mcp.py (blender/resolve/ae/unreal), +2,5–6,6 с. Серверы приложений стартуют, только если приложение названо в тексте.
APP_HINT = {"blender": r"бл[еэ]ндер|blender|отрендер|рендер|render|3[dд]\b|bpy|моделир|сцен[аеуы]? в бл",
            "resolve": r"р[еэ]золв|давинч|davinci|resolve|таймлайн|timeline|монтаж",
            "ae": r"афт[еэ]р\s*[эе]ффект|after\s*effects|\bae\b|композици|aep\b|jsx",
            "unreal": r"анр[иеэ]л|unreal|\bue\s?5\b|метахьюман|metahuman|сцен[аеуы]? (в )?unreal"}


def wanted(name: str, text: str | None) -> bool:
    """Нужен ли сервер под этот текст. Без текста (каталог, проверка) — все; уже запущенный/в кэше — бесплатно."""
    rx = APP_HINT.get(name)
    if text is None or not rx or name in _tools:
        return True
    return bool(re.search(rx, str(text), re.I))


def schemas(text: str | None = None) -> list[dict]:
    """Схемы для мозга. Серверы не стартуют, пока их нет в списке; кэш — на время работы Альтрона."""
    out = []
    for name in [n for n in servers() if wanted(n, text)]:
        for t in tools_of(name):
            out.append({"type": "function", "function": {
                "name": f"mcp__{name}__{t['name']}"[:64],
                "description": f"[{name}] " + str(t.get("description") or t["name"])[:300],
                "parameters": t.get("inputSchema") or {"type": "object", "properties": {}}}})
    return out


def _split(full: str) -> tuple[str, str] | None:
    m = re.match(r"^mcp__([a-z0-9_-]+)__(.+)$", full or "")
    return (m.group(1), m.group(2)) if m else None


def read_only(full: str) -> bool:
    sp = _split(full)
    if not sp:
        return False
    cfg = servers().get(sp[0]) or {}
    return sp[1] in (cfg.get("read_only") or []) or bool(READISH.match(sp[1]) and not cfg.get("strict_read_only"))


def call(full: str, args: dict) -> str:
    sp = _split(full)
    if not sp or sp[0] not in servers():
        return f"MCP-сервер не в списке разрешённых: {full}"
    name, tool = sp
    if not any(t["name"] == tool for t in tools_of(name)):
        return f"У сервера {name} нет инструмента {tool}"
    with _lock:
        res = request(name, servers()[name], "tools/call", {"name": tool, "arguments": args or {}},
                      timeout=float(servers()[name].get("timeout") or 60))   # 04.12: рендер Blender/Resolve — долго
    parts = [c.get("text", "") for c in res.get("content", []) if isinstance(c, dict) and c.get("type") == "text"]
    text = "\n".join(parts) or json.dumps(res, ensure_ascii=False)[:2000]
    try:
        import mcp_hub
        mcp_hub.fire(name, "tool:" + tool, {"args": list((args or {}).keys())})
    except Exception:  # noqa: BLE001
        pass
    try:
        import agent_kit
        text = agent_kit.squeeze(text, 3000)
    except Exception:  # noqa: BLE001
        pass
    try:
        import security
        return security.wrap_external(text, "plugin")
    except Exception:  # noqa: BLE001
        return text


def run(full: str, args, state: dict | None) -> dict:
    """Для tools.run_tool: проверка аргументов по схеме, чтение — сразу, изменение — через «да»."""
    import agent_kit
    import altron as A
    import guard
    sp = _split(full)
    if not sp or sp[0] not in servers():
        return {"ok": False, "error": "MCP-сервер не в списке разрешённых"}
    schema = next((t.get("inputSchema") for t in tools_of(sp[0]) if t["name"] == sp[1]), None) or {}
    args, bad = agent_kit.coerce_args(schema, args)
    if bad:
        return {"ok": False, "error": "; ".join(bad)}
    state = A.STATE if state is None else state

    def go() -> str:
        try:
            return call(full, args)
        except Exception as e:  # noqa: BLE001
            A.log("mcp_error", tool=full, error=str(e)[:200])
            return f"MCP-инструмент не выполнился: {str(e)[:200]}"
    if read_only(full):
        return {"ok": True, "result": go()}
    q = guard.ask(state, f"вызвать MCP-инструмент {sp[1]} ({sp[0]}) с {json.dumps(args, ensure_ascii=False)[:120]}", go,
                  key=f"{full}:{json.dumps(args, sort_keys=True, ensure_ascii=False)}", risk="high")
    pending = "pending" in state
    return {"ok": True, "needs_confirmation": pending, "question" if pending else "result": q}


def close() -> None:
    with _lock:
        for p in _procs.values():
            try:
                p.terminate()
            except OSError:
                pass
        _procs.clear()
        _tools.clear()
        _http_sess.clear()


def selftest() -> bool:
    d = {"jsonrpc": "2.0", "id": 5, "result": {"ok": 1}}
    sse = "event: message\ndata: " + json.dumps(d) + "\n\n"
    return (_sse_json(sse, 5) or {}).get("result") == {"ok": 1} and _split("mcp__fs__read_file") == ("fs", "read_file") and _split("plugin__x") is None \
        and isinstance(servers(), dict) and bool(READISH.match("list_dir")) and not READISH.match("delete_file")

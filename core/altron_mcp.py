"""Собственный MCP-сервер Альтрона (stdio, JSON-RPC без библиотек): внешние клиенты (Claude Desktop, Claude Code, Cursor)
получают инструменты Альтрона. 429, 501, 2050 (03.12.2026).

Инструменты: altron_search (поиск в сети), memory_* (из memory_mcp — те же проверки и аудит), altron_reminder_add,
altron_note_add, altron_run (фраза Альтрону; опасное ждёт подтверждения: ответ «ждёт подтверждения» → altron_confirm),
altron_confirm. Каждый вызов — в logs/altron_mcp.log; лимит 60 вызовов в минуту. Результаты поиска — чужой текст (wrap_external).
Выключить запись: config/config.yaml → altron_mcp_write: false (останутся только search и чтение памяти).

Запуск клиентом:  venv/bin/python core/altron_mcp.py
Подключение (только по «да» хозяина): «подключи альтрона к клоду десктоп» / «… к клод коду» → register().
Команда показать строку без записи: «как подключить альтрона по mcp».
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
AUDIT = ROOT / "logs" / "altron_mcp.log"
PY = str(ROOT / "venv" / "bin" / "python")
SCRIPT = str(ROOT / "core" / "altron_mcp.py")
DESKTOP_CFG = Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
RATE = 60
_calls: list[float] = []

_S = {"type": "string"}
EXTRA = [
    {"name": "altron_history_growth", "description": "Отчёт агента роста YouTube-канала History Shorts: просмотры, "
     "подписчики, лучший ролик, микс тем, крючки недели (только чтение). Правила — docs/HISTORY_GROWTH.md.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "altron_search", "description": "Поиск в интернете через Альтрона; возвращает заголовки, ссылки и выдержки.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string", "description": "что искать"},
                                                       "n": {"type": "integer", "description": "сколько результатов, до 8"}},
                     "required": ["query"]}},
    {"name": "altron_reminder_add", "description": "Добавить дело в Напоминания Apple.",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string", "description": "текст напоминания"}}, "required": ["text"]}},
    {"name": "altron_note_add", "description": "Создать заметку в Apple Notes.",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string", "description": "текст заметки"}}, "required": ["text"]}},
    {"name": "altron_run", "description": "Выполнить фразу, как будто её сказали Альтрону. Опасные действия ждут подтверждения (altron_confirm).",
     "inputSchema": {"type": "object", "properties": {"phrase": {"type": "string", "description": "фраза по-русски"}}, "required": ["phrase"]}},
    {"name": "altron_confirm", "description": "Ответить «да» или «нет» на вопрос подтверждения от altron_run.",
     "inputSchema": {"type": "object", "properties": {"yes": {"type": "boolean", "description": "true = да"}}, "required": ["yes"]}},
]
WRITE_TOOLS = {"altron_reminder_add", "altron_note_add", "altron_run", "altron_confirm", "memory_remember"}


def tools() -> list[dict]:
    import memory_mcp
    return list(memory_mcp.TOOLS) + EXTRA


def _cfg() -> dict:
    try:
        import yaml
        return yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def _audit(name: str, args: dict) -> None:
    try:
        AUDIT.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": dt.datetime.now().isoformat(timespec="seconds"), "tool": name,
                                "args": {k: str(v)[:200] for k, v in args.items()}}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _rate_ok() -> bool:
    now = time.time()
    _calls[:] = [t for t in _calls if now - t < 60]
    if len(_calls) >= RATE:
        return False
    _calls.append(now)
    return True


def call(name: str, a: dict) -> str:
    if not _rate_ok():
        return "слишком часто: не больше 60 вызовов в минуту"
    if name in WRITE_TOOLS and _cfg().get("altron_mcp_write") is False:
        return "запись выключена хозяином (altron_mcp_write: false)"
    if name.startswith("memory_"):
        import memory_mcp
        return memory_mcp.call(name, a)          # свой аудит в memory_mcp.log
    _audit(name, a)
    import altron as A
    import security
    if name == "altron_history_growth":
        import yt_growth
        return yt_growth.summary()
    if name == "altron_search":
        rows = A.web_search(str(a.get("query", ""))[:300], n=min(int(a.get("n") or 5), 8))
        txt = "\n\n".join(f"{r.get('title', '')}\n{r.get('href') or r.get('url', '')}\n{str(r.get('body') or r.get('snippet', ''))[:400]}"
                          for r in rows) or "ничего не нашёл"
        return security.wrap_external(txt, "web")
    if name == "altron_reminder_add":
        import mac_extra
        return mac_extra.reminders("add", str(a.get("text", ""))[:300], A.STATE)
    if name == "altron_note_add":
        import apps
        return apps.note(str(a.get("text", ""))[:4000])
    if name == "altron_run":
        phrase = str(a.get("phrase", "")).strip()[:500]
        if not phrase:
            return "пустая фраза"
        r = A.handle(phrase) or "Хорошо."
        if A.STATE.get("pending"):
            return "ждёт подтверждения: " + str(r) + " (ответьте инструментом altron_confirm)"
        return str(r)
    if name == "altron_confirm":
        if not A.STATE.get("pending"):
            return "нечего подтверждать"
        return str(A.handle("да" if a.get("yes") else "нет") or "Хорошо.")
    raise ValueError(f"нет инструмента {name}")


def handle(req: dict) -> dict | None:
    mid, method = req.get("id"), req.get("method", "")
    if mid is None:
        return None
    try:
        if method == "initialize":
            res = {"protocolVersion": (req.get("params") or {}).get("protocolVersion", "2024-11-05"),
                   "capabilities": {"tools": {}}, "serverInfo": {"name": "altron", "version": "1.0"}}
        elif method == "tools/list":
            res = {"tools": tools()}
        elif method == "tools/call":
            p = req.get("params") or {}
            real = sys.stdout
            sys.stdout = sys.stderr          # импорт Альтрона не должен портить поток JSON-RPC
            try:
                text = call(p.get("name", ""), p.get("arguments") or {})
            finally:
                sys.stdout = real
            res = {"content": [{"type": "text", "text": text}]}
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


# ---------- регистрация во внешних приложениях ----------
def config_line(target: str = "desktop") -> str:
    if target == "code":
        return f"claude mcp add altron -- {PY} {SCRIPT}"
    return json.dumps({"mcpServers": {"altron": {"command": PY, "args": [SCRIPT]}}}, ensure_ascii=False, indent=2)


def _write_desktop(path: Path = DESKTOP_CFG) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        return "Файл настроек Claude Desktop не читается — не трогаю."
    if path.exists() and path == DESKTOP_CFG:
        bak = ROOT / "cache" / "bak-jarvis-1203" / "claude_desktop_config.json"
        bak.parent.mkdir(parents=True, exist_ok=True)
        if not bak.exists():
            bak.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    data.setdefault("mcpServers", {})["altron"] = {"command": PY, "args": [SCRIPT]}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return "Записал. Перезапустите Claude Desktop — там появятся инструменты Альтрона."


def _write_code() -> str:
    r = subprocess.run(["claude", "mcp", "add", "altron", "--", PY, SCRIPT], capture_output=True, text=True, timeout=30)
    return "Добавил в Claude Code." if r.returncode == 0 else f"Не вышло: {(r.stderr or r.stdout)[:150]}"


def register(target: str, state: dict) -> str:
    import guard
    if os.environ.get("ALTRON_SELFTEST"):
        return "тест: ничего не пишу. " + config_line(target)
    fn = _write_code if target == "code" else _write_desktop
    what = "добавить Альтрона как MCP-сервер в " + ("Claude Code" if target == "code" else "настройки Claude Desktop")
    return guard.ask(state, what, fn, key="altron_mcp_register:" + target, risk="high")


def command(text: str, state: dict) -> str | None:
    t = (text or "").strip().lower().rstrip(".!?")
    if re.match(r"^как подключить альтрона (по|через) (mcp|мцп)$|^строка (mcp|мцп) для альтрона$", t):
        return ("Альтрон как MCP-сервер: инструменты поиск, память, напоминания, заметки, фраза. Для Claude Code: "
                + config_line("code") + ". Для Claude Desktop скажите «подключи альтрона к клоду десктоп» — спрошу и допишу сам.")
    m = re.match(r"^подключи альтрона к (клод\w* ?(десктоп\w*|код\w*)|claude ?(desktop|code))$", t)
    if m:
        return register("code" if re.search(r"код|code", t) else "desktop", state)
    if re.match(r"^какие инструменты (альтрона )?(по )?(mcp|мцп)$", t):
        return "Инструменты MCP: " + ", ".join(x["name"] for x in tools()) + "."
    return None


def selftest() -> bool:
    os.environ["ALTRON_SELFTEST"] = "1"
    import tempfile
    global AUDIT, DESKTOP_CFG
    old = AUDIT
    with tempfile.TemporaryDirectory() as td:
        AUDIT = Path(td) / "a.log"
        try:
            a = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            b = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            names = {x["name"] for x in b["result"]["tools"]}
            c = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "nope", "arguments": {}}})
            p = Path(td) / "cfg.json"
            p.write_text('{"mcpServers": {"x": {"command": "y"}}}', encoding="utf-8")
            _write_desktop(p)
            d = json.loads(p.read_text(encoding="utf-8"))["mcpServers"]
            return (a["result"]["serverInfo"]["name"] == "altron" and {"altron_search", "memory_search", "altron_run",
                    "altron_reminder_add", "altron_note_add"} <= names and c["result"].get("isError") is True
                    and set(d) == {"x", "altron"} and "claude mcp add" in (command("как подключить альтрона по mcp", {}) or "")
                    and command("привет", {}) is None
                    and handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None)
        finally:
            AUDIT = old


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        print("selftest:", selftest())
    else:
        main()

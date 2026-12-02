"""Внешние модули на других языках и плагины-каналы (698, 735, 760; 03.12.2026).

1) Модули Node/Ruby/Python по простому JSON-протоколу (по строке на сообщение через stdin/stdout, без сокетов и SocketIO):
   plugins/modules/<имя>/module.json = {"name":"x","runtime":"node|ruby|python","entry":"main.js","tools":[{name,description,inputSchema}]}
   запрос:  {"id":1,"method":"call","params":{"tool":"t","args":{}}}   ответ: {"id":1,"result":"текст"} или {"id":1,"error":"..."}
   Процесс запускается на каждый вызов, живёт ≤30 с, получает только PATH, работает в папке модуля. Запуск — после «да» (guard).
   Нужен рантайм: node (brew install node), ruby (есть в macOS). Нет рантайма — ответ «нужна установка».
2) Каналы: plugins/channels/<id>/channel.json = {"id":"slack-team","kind":"slack-webhook|discord-webhook|generic-webhook","title":"…"}
   Адрес вебхука (это и есть ключ) — в config/channel-<id>.key (права 600). Нет файла → статус «нужен ключ».
   Отправка текста (в т.ч. ответа агента в командную комнату) — только после «да». Живое чтение комнат (Slack/Discord/Buzz) не делается:
   нужен бот-токен и отдельный демон — статус «нужен ключ» + «нужна установка».
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULES = ROOT / "plugins" / "modules"
CHANNELS = ROOT / "plugins" / "channels"
KEYS = ROOT / "config"
RUNTIMES = {"node": (["node"], "brew install node"), "ruby": (["ruby"], "уже есть в macOS (/usr/bin/ruby)"),
            "python": ([str(ROOT / "venv" / "bin" / "python")], "")}
KINDS = {"slack-webhook": "text", "discord-webhook": "content", "generic-webhook": "text"}
SEND = None   # подмена в тестах: fn(url, payload) -> int


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def modules() -> dict[str, dict]:
    out = {}
    if MODULES.is_dir() and not MODULES.is_symlink():
        for d in sorted(MODULES.iterdir()):
            m = _json(d / "module.json") if d.is_dir() and not d.is_symlink() else {}
            entry = d / str(m.get("entry", ""))
            if m.get("name") and m.get("runtime") in RUNTIMES and entry.is_file() and not entry.is_symlink() \
                    and re.match(r"^[\w.-]+$", str(m["entry"])) and re.match(r"^[\w-]{1,40}$", str(m["name"])):
                out[m["name"]] = {**m, "dir": d}
    return out


def schemas() -> list[dict]:
    return [{"type": "function", "function": {"name": f"ext__{n}__{t['name']}"[:64], "description": f"[{n}] {t.get('description', '')}"[:300],
                                              "parameters": t.get("inputSchema") or {"type": "object", "properties": {}}}}
            for n, m in modules().items() for t in m.get("tools", []) if isinstance(t, dict) and t.get("name")]


def call(name: str, tool: str, args: dict, timeout: float = 30) -> str:
    m = modules().get(name)
    if not m:
        return f"Модуля «{name}» нет в plugins/modules."
    if tool not in [t.get("name") for t in m.get("tools", []) if isinstance(t, dict)]:
        return f"У модуля {name} нет инструмента {tool}."
    cmd, hint = RUNTIMES[m["runtime"]]
    exe = shutil.which(cmd[0]) or (cmd[0] if os.path.isabs(cmd[0]) and os.path.exists(cmd[0]) else None)
    if not exe:
        return f"Нужна установка: {m['runtime']} не найден. {hint}"
    req = json.dumps({"id": 1, "method": "call", "params": {"tool": tool, "args": args or {}}}, ensure_ascii=False) + "\n"
    try:
        r = subprocess.run([exe, m["entry"]], input=req, capture_output=True, text=True, timeout=timeout, cwd=m["dir"],
                           env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    except subprocess.TimeoutExpired:
        return f"Модуль {name} не ответил за {timeout:.0f} с."
    for line in r.stdout.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("id") == 1:
            if d.get("error"):
                return f"Модуль вернул ошибку: {str(d['error'])[:200]}"
            res = str(d.get("result", ""))
            try:
                import security
                return security.wrap_external(res, "plugin")
            except Exception:  # noqa: BLE001
                return res
    return "Модуль не дал ответа в протоколе (одна JSON-строка с id 1)."


# ---------- каналы ----------
def channels() -> dict[str, dict]:
    out = {}
    if CHANNELS.is_dir() and not CHANNELS.is_symlink():
        for d in sorted(CHANNELS.iterdir()):
            c = _json(d / "channel.json") if d.is_dir() and not d.is_symlink() else {}
            if re.match(r"^[a-z0-9-]{2,40}$", str(c.get("id", ""))) and c.get("kind") in KINDS:
                out[c["id"]] = c
    return out


def channel_status(cid: str) -> str:
    c = channels().get(cid)
    if not c:
        return "нет такого канала"
    return "готов" if (KEYS / f"channel-{cid}.key").is_file() else f"нужен ключ: положите адрес вебхука в config/channel-{cid}.key"


def channel_send(cid: str, text: str) -> str:
    c = channels().get(cid)
    if not c:
        return f"Канала «{cid}» нет."
    kf = KEYS / f"channel-{cid}.key"
    if not kf.is_file():
        return channel_status(cid)
    url = kf.read_text(encoding="utf-8").strip()
    payload = {KINDS[c["kind"]]: text[:1900]}
    if SEND:
        code = SEND(url, payload)
    else:
        import httpx
        import security
        ok, why = security.safe_url(url)
        if not ok:
            return f"Не отправляю: {why}"
        code = httpx.post(url, json=payload, timeout=15, follow_redirects=False).status_code
    return "Отправил." if code < 300 else f"Канал ответил ошибкой {code}."


def command(text: str, state: dict) -> str | None:
    t = (text or "").strip()
    low = t.lower().rstrip(".!?")
    if re.match(r"^(внешние модули|модули на node|список каналов|каналы плагинов)$", low):
        ms, cs = modules(), channels()
        return (f"Внешних модулей: {len(ms)}" + (" (" + ", ".join(ms) + ")" if ms else "") + ". Каналов: " + str(len(cs)) +
                ("; " + ", ".join(f"{k} — {channel_status(k)}" for k in cs) if cs else ". Положите channel.json в plugins/channels/<имя>/."))
    m = re.match(r"^запусти модуль ([\w-]+) инструмент ([\w-]+)\s*(\{.*\})?$", t, re.I)
    if m:
        import guard
        try:
            args = json.loads(m.group(3)) if m.group(3) else {}
        except ValueError:
            return "Аргументы должны быть JSON."
        name, tool = m.group(1), m.group(2)
        return guard.ask(state, f"запустить внешний модуль {name} (инструмент {tool})", lambda: call(name, tool, args),
                         key=f"ext_module:{name}:{tool}", risk="high")
    m = re.match(r"^отправь в канал ([a-z0-9-]+)\s*[:,]\s*(.+)$", t, re.I | re.S)
    if m:
        import guard
        cid, msg = m.group(1).lower(), m.group(2).strip()
        if cid in channels() and not (KEYS / f"channel-{cid}.key").is_file():
            return channel_status(cid)
        return guard.ask(state, f"отправить в канал {cid}: «{msg[:80]}»", lambda: channel_send(cid, msg), key=f"chan:{cid}:{msg[:60]}", risk="high")
    return None


def selftest() -> bool:
    import tempfile
    global MODULES, CHANNELS, KEYS, SEND
    old = MODULES, CHANNELS, KEYS, SEND
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        MODULES, CHANNELS, KEYS = td / "m", td / "c", td / "k"
        (MODULES / "echo").mkdir(parents=True)
        (MODULES / "echo" / "main.py").write_text(
            "import sys,json\nr=json.loads(sys.stdin.readline())\n"
            "print(json.dumps({'id':r['id'],'result':'эхо '+r['params']['args'].get('x','')}))\n", encoding="utf-8")
        (MODULES / "echo" / "module.json").write_text(json.dumps({"name": "echo", "runtime": "python", "entry": "main.py",
                                                                  "tools": [{"name": "say", "description": "эхо"}]}), encoding="utf-8")
        (MODULES / "bad").mkdir()
        (MODULES / "bad" / "module.json").write_text(json.dumps({"name": "bad", "runtime": "perl", "entry": "x"}), encoding="utf-8")
        (CHANNELS / "slack-team").mkdir(parents=True)
        (CHANNELS / "slack-team" / "channel.json").write_text(json.dumps({"id": "slack-team", "kind": "slack-webhook"}), encoding="utf-8")
        KEYS.mkdir()
        try:
            ok = list(modules()) == ["echo"] and schemas()[0]["function"]["name"] == "ext__echo__say"
            ok = ok and "эхо привет" in call("echo", "say", {"x": "привет"}) and "нет инструмента" in call("echo", "nope", {})
            st: dict = {}
            q = command('запусти модуль echo инструмент say {"x": "a"}', st)
            ok = ok and "pending" in st and "«да»" in q
            ok = ok and "нужен ключ" in channel_status("slack-team") and "нужен ключ" in command("отправь в канал slack-team: привет", {})
            (KEYS / "channel-slack-team.key").write_text("https://hooks.example/x", encoding="utf-8")
            sent = []
            SEND = lambda u, p: sent.append((u, p)) or 200
            st = {}
            command("отправь в канал slack-team: привет всем", st)
            ok = ok and "pending" in st and not sent
            st["pending"][1]()
            ok = ok and sent[0][1] == {"text": "привет всем"} and command("привет", {}) is None
        finally:
            MODULES, CHANNELS, KEYS, SEND = old
    return bool(ok)

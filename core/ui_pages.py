"""Доп. страницы интерфейса Альтрона (hub/memory/logs/tasks/settings/agents) — отдельный мини-сервер.
Зачем: server.py на /ui/{name} отдаёт только .css/.js, а HTML-страницы отдаёт только своими маршрутами.
Этот сервер (stdlib) отдаёт ui/*.html, проксирует /api/* и /ui/*.css|js на основной сервер (7777)
и добавляет только-чтение /p/tasks, /p/agents, /p/facts, /p/logs из файлов Альтрона.
Запуск:  venv/bin/python core/ui_pages.py            -> http://127.0.0.1:7778/hub.html
         venv/bin/python core/ui_pages.py --lan      -> слушать всю сеть (телефон; только в доверенной Wi-Fi/Tailscale)
"""
from __future__ import annotations
import no_launch  # noqa: F401,E402 — 02.12: фон/самотест не открывает Календарь, Почту, Музыку, Контакты
import json, os, secrets, sys, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "ui"
MAIN = f"http://127.0.0.1:{os.environ.get('ALTRON_PORT', '7777')}"
PORT = 7778
LAN_TOKEN = ""
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}


def _json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def tasks() -> dict:
    hist = []
    try:
        for l in (ROOT / "memory" / "reminders_log.jsonl").read_text(encoding="utf-8").splitlines()[-60:]:
            try:
                hist.append(json.loads(l))
            except ValueError:
                pass
    except OSError:
        pass
    return {"reminders": _json(ROOT / "memory" / "reminders.json", []),
            "scheduled": _json(ROOT / "memory" / "tasks_sched.json", []),
            "history": hist[::-1], "now": time.time()}


def agents() -> dict:
    import os
    st = _json(ROOT / "cache" / "supervisor.json", {}).get("daemons", {})
    extra = _json(ROOT / "memory" / "daemons.json", [])
    out = []
    for n, d in st.items():
        pids = [p for p in d.get("pids", []) if _alive(p)]
        out.append({"name": n, "state": d.get("state", "?"), "alive": bool(pids), "pids": pids,
                    "last_start": d.get("last_start"), "restarts": len(d.get("restarts", [])),
                    "paused_until": d.get("paused_until")})
    return {"daemons": out, "extra": extra, "now": time.time()}


def _alive(pid: int) -> bool:
    import os
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def facts() -> dict:
    out = []
    try:
        for l in (ROOT / "memory" / "owner" / "facts.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
    except OSError:
        pass
    return {"facts": out}


def logs(n: int = 400) -> dict:
    import datetime as dt
    p = ROOT / "logs" / f"{dt.date.today()}.jsonl"
    rows = []
    try:
        for l in p.read_text(encoding="utf-8").splitlines()[-n:]:
            try:
                rows.append(json.loads(l))
            except ValueError:
                pass
    except OSError:
        pass
    return {"log": rows[::-1]}


# ---------------------------------------------------------------- 03.12 пачка native_ui: новые только-чтение маршруты
import os, re, shutil, hashlib, base64, struct, threading
from urllib.parse import parse_qs, urlparse

DRY = bool(os.environ.get("ALTRON_SELFTEST"))
CODE_DIR = Path.home() / "Altron-code"


def _jsonl(path: Path, n: int = 50000) -> list:
    out = []
    try:
        for l in path.read_text(encoding="utf-8").splitlines()[-n:]:
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def usage(q=None) -> dict:
    """Расход токенов: сегодня по моделям и 7 дней по дням (memory/llm_usage.jsonl, пишет model_router.record)."""
    import datetime as dt
    rows = _jsonl(ROOT / "memory" / "llm_usage.jsonl")
    today = dt.date.today().isoformat()
    days = {(dt.date.today() - dt.timedelta(days=i)).isoformat(): {"n": 0, "in": 0, "out": 0} for i in range(6, -1, -1)}
    models: dict = {}
    for r in rows:
        d = days.get(r.get("day"))
        if d is not None:
            d["n"] += 1; d["in"] += r.get("in", 0) or 0; d["out"] += r.get("out", 0) or 0
        if r.get("day") == today:
            m = models.setdefault(r.get("model", "?"), {"model": r.get("model", "?"), "prov": r.get("prov", ""), "n": 0, "fail": 0, "in": 0, "out": 0})
            m["n"] += 1; m["fail"] += 0 if r.get("ok") else 1; m["in"] += r.get("in", 0) or 0; m["out"] += r.get("out", 0) or 0
    return {"days": [{"day": k, **v} for k, v in days.items()], "models": sorted(models.values(), key=lambda m: -(m["in"] + m["out"]))}


def versions(q=None) -> dict:
    """Версии: ночные самоправки (cache/self_improve/<день>/), история прогонов и бэкапы cache/bak-*."""
    out = []
    base = ROOT / "cache" / "self_improve"
    if base.is_dir():
        for d in sorted((x for x in base.iterdir() if x.is_dir()), reverse=True)[:14]:
            out.append({"day": d.name, "files": sorted(f.name for f in d.iterdir() if f.is_file() and not f.name.startswith("selftest"))[:20]})
    baks = []
    for d in sorted((ROOT / "cache").glob("bak-*"), reverse=True)[:12]:
        baks.append({"name": d.name, "files": sum(1 for _ in d.rglob("*") if _.is_file())})
    return {"fixes": out, "history": _jsonl(ROOT / "memory" / "self_improve_history.jsonl", 40)[::-1], "backups": baks}


def mcp(q=None) -> dict:
    p = ROOT / "config" / "mcp_servers.yaml"
    text = p.read_text(encoding="utf-8") if p.exists() else ""
    servers, cur = [], None
    in_servers = False
    for line in text.splitlines():
        if re.match(r"^servers:\s*$", line):
            in_servers = True
            continue
        if not in_servers or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^  ([\w.-]+):\s*$", line)
        if m:
            cur = {"name": m.group(1), "enabled": False, "command": "", "read_only": []}
            servers.append(cur)
        elif cur:
            m = re.match(r"^    (\w+):\s*(.*)$", line)
            if m:
                k, v = m.groups()
                if k == "enabled":
                    cur["enabled"] = v.strip().lower() == "true"
                elif k in ("command", "url"):
                    cur["command"] = v.strip()[:200]
                elif k == "read_only":
                    cur["read_only"] = [x.strip() for x in v.strip("[] ").split(",") if x.strip()]
    return {"servers": servers}


def mcp_toggle(body: dict) -> dict:
    """Включить/выключить сервер в config/mcp_servers.yaml (только строка enabled:, бэкап рядом). Подтверждение — на странице."""
    name, on = str(body.get("name", "")), bool(body.get("enabled"))
    if not re.fullmatch(r"[\w.-]+", name) or not body.get("confirm"):
        return {"ok": False, "error": "нужно подтверждение и имя"}
    if DRY:
        return {"ok": True, "dry": True}
    p = ROOT / "config" / "mcp_servers.yaml"
    lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
    inside, done = False, False
    for i, l in enumerate(lines):
        m = re.match(r"^  ([\w.-]+):\s*$", l)
        if m:
            inside = m.group(1) == name
        elif inside and re.match(r"^    enabled:", l):
            lines[i] = f"    enabled: {'true' if on else 'false'}\n"
            done = True
            break
    if not done:
        return {"ok": False, "error": "сервер не найден"}
    shutil.copy2(p, p.with_name(p.name + ".bak-ui"))
    p.write_text("".join(lines), encoding="utf-8")
    return {"ok": True}


def calendar(q=None) -> dict:
    """Неделя из Календаря (apple_pim.events). Под ALTRON_SELFTEST Календарь не трогаем."""
    import datetime as dt
    if DRY:
        return {"days": [], "dry": True}
    sys.path.insert(0, str(ROOT / "core"))
    try:
        import apple_pim
    except Exception as e:  # noqa: BLE001
        return {"days": [], "error": str(e)[:100]}
    out = []
    for i in range(7):
        d = dt.date.today() + dt.timedelta(days=i)
        try:
            ev = apple_pim.events(d)
        except Exception as e:  # noqa: BLE001
            return {"days": out, "error": str(e)[:100]}
        out.append({"day": d.isoformat(), "events": [{"t": f"{s // 3600:02d}:{s % 3600 // 60:02d}", "title": t, "cal": c, "all": a} for s, t, c, a in ev]})
    return {"days": out}


_PF = {"t": 0, "v": None}


def portfolio(q=None) -> dict:
    f = ROOT / "memory" / "finance" / "portfolio.json"
    pf = _json(f, {})
    if _PF["v"] is not None and time.time() - _PF["t"] < 90:
        return _PF["v"]
    rows, total = [], 0.0
    for k, qty in pf.items():
        price = None
        if not DRY:
            sys.path.insert(0, str(ROOT / "core"))
            try:
                import web_plus
                if k.lower() in web_plus.CRYPTO or k.lower() in web_plus.CRYPTO.values():
                    cid = web_plus.CRYPTO.get(k.lower(), k.lower())
                    price = web_plus._json(f"https://api.coingecko.com/api/v3/simple/price?ids={cid}&vs_currencies=usd")[cid]["usd"]
                else:
                    r = web_plus._quote(k)
                    price = r[0] if r else None
            except Exception:  # noqa: BLE001
                price = None
        rows.append({"k": k, "qty": qty, "price": price, "value": price * qty if price else None})
        total += price * qty if price else 0
    _PF.update(t=time.time(), v={"rows": rows, "total": total, "dry": DRY})
    return _PF["v"]


_TL = {"t": 0, "v": None}


def toolsinfo(q=None) -> dict:
    """«Что умеет»: инструменты мозга из tools.SPECS (имя, описание, категория). Кэш на минуту."""
    if _TL["v"] is not None and time.time() - _TL["t"] < 60:
        return _TL["v"]
    if DRY:
        return {"tools": [], "dry": True}
    sys.path.insert(0, str(ROOT / "core"))
    try:
        import tools
        v = {"tools": [{"name": s.name, "desc": s.description[:200], "cat": s.category, "risk": s.risk, "confirm": s.requires_confirmation} for s in tools.SPECS]}
    except Exception as e:  # noqa: BLE001
        v = {"tools": [], "error": str(e)[:120]}
    _TL.update(t=time.time(), v=v)
    return v


def agentdefs(q=None) -> dict:
    if DRY:
        return {"agents": [], "dry": True}
    sys.path.insert(0, str(ROOT / "core"))
    try:
        import agents as ag
        return {"agents": [{"id": a["id"], "name": a["name"], "keywords": a["keywords"][:8]} for a in ag.load().values()]}
    except Exception as e:  # noqa: BLE001
        return {"agents": [], "error": str(e)[:100]}


def livelist(q=None) -> dict:
    items = []
    if CODE_DIR.is_dir():
        for d in CODE_DIR.iterdir():
            f = d / "index.html"
            if d.is_dir() and f.is_file():
                items.append({"name": d.name, "mtime": f.stat().st_mtime})
    return {"pages": sorted(items, key=lambda x: -x["mtime"])[:40]}


def live(q) -> dict:
    """Содержимое ~/Altron-code/<name>/index.html + mtime — страница live.html показывает в iframe и перечитывает при изменении."""
    name = (q.get("name") or [""])[0]
    if not re.fullmatch(r"[\w.-]+", name) or name.startswith("."):
        return {"error": "имя"}
    f = CODE_DIR / name / "index.html"
    if not f.is_file():
        return {"error": "нет страницы"}
    return {"mtime": f.stat().st_mtime, "html": f.read_text(encoding="utf-8", errors="replace")[:600000]}


def persona(q=None) -> dict:
    st = _json(ROOT / "memory" / "persona.json", {})
    try:
        soul = (ROOT / "config" / "soul.md").read_text(encoding="utf-8")[:2000]
    except OSError:
        soul = ""
    return {"state": st, "soul": soul}


def uistate(q=None) -> dict:
    """Когда появляется новая версия ui-файла — страницы перезагружаются (см. /ws)."""
    return {"rev": _ui_rev()}


def _ui_rev() -> str:
    try:
        return str(max(int(p.stat().st_mtime) for p in UI.iterdir() if p.suffix in TYPES))
    except (OSError, ValueError):
        return "0"


QROUTES = {"/p/usage": usage, "/p/versions": versions, "/p/mcp": mcp, "/p/calendar": calendar, "/p/portfolio": portfolio,
           "/p/tools": toolsinfo, "/p/agentdefs": agentdefs, "/p/livelist": livelist, "/p/live": live, "/p/persona": persona,
           "/p/uistate": uistate}
POSTS = {"/p/mcp/toggle": mcp_toggle}


def ws_serve(h) -> None:
    """Минимальный WebSocket (RFC 6455, только сервер→клиент): шлёт «reload», когда изменились файлы ui/ (живая перезагрузка страниц)."""
    key = h.headers.get("Sec-WebSocket-Key")
    if not key or "websocket" not in (h.headers.get("Upgrade") or "").lower():
        return h._send(400, b"{}")
    acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
    h.send_response(101)
    h.send_header("Upgrade", "websocket"); h.send_header("Connection", "Upgrade"); h.send_header("Sec-WebSocket-Accept", acc)
    h.end_headers()

    def frame(op: int, data: bytes = b"") -> bytes:
        return bytes([0x80 | op, len(data)]) + data if len(data) < 126 else bytes([0x80 | op, 126]) + struct.pack(">H", len(data)) + data
    rev = _ui_rev()
    try:
        h.wfile.write(frame(1, b"hello")); h.wfile.flush()
        for i in range(100000):
            time.sleep(1)
            now = _ui_rev()
            if now != rev:
                rev = now
                h.wfile.write(frame(1, b"reload"))
            elif i % 20 == 19:
                h.wfile.write(frame(9))           # ping — держит соединение
            h.wfile.flush()
    except OSError:
        pass


ROUTES = {"/p/tasks": tasks, "/p/agents": agents, "/p/facts": facts, "/p/logs": logs}


class H(BaseHTTPRequestHandler):
    def _send(self, code, body: bytes, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        if LAN_TOKEN and "t=" in self.path:   # вход по ссылке с кодом — дальше страницы ходят с cookie
            self.send_header("Set-Cookie", f"altron_token={LAN_TOKEN}; Path=/; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self) -> bool:
        """03.12 fresh: тот же сторож, что у основного окна — чужие сайты (CSRF) и DNS-rebinding не проходят;
        в режиме --lan — только с кодом ALTRON_LAN_TOKEN (заголовок x-altron-token, cookie или ?t=)."""
        import security_ops
        if LAN_TOKEN:
            tok = self.headers.get("x-altron-token") or ""
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == "altron_token":
                    tok = tok or v
            tok = tok or (parse_qs(urlparse(self.path).query).get("t") or [""])[0]
            if not secrets.compare_digest(tok, LAN_TOKEN):
                return False
            return True
        return security_ops.origin_ok(self.headers.get("Origin"), self.headers.get("Host"))

    def _proxy(self, method):
        data = None
        if method == "POST":
            data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        req = urllib.request.Request(MAIN + self.path, data=data, method=method,
                                     headers={"Content-Type": self.headers.get("Content-Type", "application/json"),
                                              "Origin": MAIN})   # проверено в _allowed()
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                self.send_response(r.status)
                self.send_header("Content-Type", r.headers.get("Content-Type", "application/octet-stream"))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                while chunk := r.read(1024):          # стрим /api/send идёт кусками
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except urllib.error.HTTPError as e:
            self._send(e.code, e.read())
        except Exception:  # noqa: BLE001
            self._send(502, json.dumps({"error": "основной Альтрон (7777) не отвечает"}, ensure_ascii=False).encode())

    def do_GET(self):
        if not self._allowed():
            return self._send(403, b'{"error":"forbidden"}')
        path = self.path.split("?")[0]
        if path == "/ws":
            return ws_serve(self)
        if path in QROUTES:
            return self._send(200, json.dumps(QROUTES[path](parse_qs(urlparse(self.path).query)), ensure_ascii=False).encode())
        if path in ROUTES:
            return self._send(200, json.dumps(ROUTES[path](), ensure_ascii=False).encode())
        if path.startswith("/api/") or path.startswith("/audio/"):
            return self._proxy("GET")
        name = "hub.html" if path in ("/", "") else Path(path).name
        p = UI / name
        if p.suffix in TYPES and p.is_file():
            return self._send(200, p.read_bytes(), TYPES[p.suffix])
        self._send(404, b'{"error":"\xd0\xbd\xd0\xb5\xd1\x82"}')

    def do_POST(self):
        if not self._allowed():
            return self._send(403, b'{"error":"forbidden"}')
        if self.path in POSTS:
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                body = {}
            return self._send(200, json.dumps(POSTS[self.path](body), ensure_ascii=False).encode())
        if self.path.startswith("/api/"):
            return self._proxy("POST")
        self._send(404, b"{}")

    def log_message(self, *a):
        pass


def main():
    global LAN_TOKEN
    host = "127.0.0.1"
    if "--lan" in sys.argv:      # 03.12 fresh: в сеть — только с кодом, иначе любой в Wi-Fi управляет Маком
        LAN_TOKEN = os.environ.get("ALTRON_LAN_TOKEN") or secrets.token_urlsafe(16)
        host = "0.0.0.0"
        print(f"Вход с другого устройства: http://<IP этого Mac>:{PORT}/hub.html?t={LAN_TOKEN}", flush=True)
    print(f"Альтрон-страницы: http://{host}:{PORT}/hub.html", flush=True)
    ThreadingHTTPServer((host, PORT), H).serve_forever()


def selftest() -> bool:
    return all(callable(f) for f in list(ROUTES.values()) + list(QROUTES.values())) and mcp()["servers"] is not None and len(usage()["days"]) == 7 \
        and isinstance(versions(), dict) and mcp_toggle({"name": "x"})["ok"] is False and all((UI / f).exists() for f in ("pages.js", "usage.html")) \
        and all(callable(f) for f in ROUTES.values()) and isinstance(tasks(), dict) and isinstance(agents(), dict) \
        and isinstance(facts(), dict) and isinstance(logs(5), dict) and all((UI / f).exists() for f in ("hub.html", "cards.js"))


if __name__ == "__main__":
    main()

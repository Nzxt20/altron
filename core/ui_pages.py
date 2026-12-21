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


def _core_path() -> None:
    if str(ROOT / "core") not in sys.path:
        sys.path.insert(0, str(ROOT / "core"))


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
    _core_path()   # 21.12 #246: без повторных вставок в sys.path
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
            _core_path()   # 21.12 #246: без повторных вставок в sys.path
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
    _core_path()   # 21.12 #246: без повторных вставок в sys.path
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
    _core_path()   # 21.12 #246: без повторных вставок в sys.path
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

# ---------- 21.12 #280: вход нового устройства по одноразовому коду (код — на Маке: /pair, вводится на устройстве: /login)
PAIR = {"code": "", "exp": 0.0, "tries": 0}
PAIR_TTL, PAIR_TRIES, SESS_DAYS = 120, 5, 30
SESS_F = ROOT / "cache" / "ui_lan_sessions.json"   # sha256 от cookie устройства → срок; самих cookie на диске нет
_PLOCK = threading.Lock()


def _sha(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()


def _sessions() -> dict:
    now = time.time()
    return {k: v for k, v in _json(SESS_F, {}).items() if isinstance(v, (int, float)) and v > now}


def pair_new() -> dict:
    """Новый код из 6 цифр: 2 минуты, один раз, 5 попыток. Только для самого Мака."""
    with _PLOCK:
        PAIR.update(code=f"{secrets.randbelow(10 ** 6):06d}", exp=time.time() + PAIR_TTL, tries=0)
        return {"code": PAIR["code"], "ttl": PAIR_TTL}


def pair_check(code: str) -> str:
    """Верный код → новая cookie устройства (на 30 дней), иначе ''. Код сгорает после входа или 5 неверных попыток."""
    code = "".join(ch for ch in str(code or "") if ch.isdigit())
    with _PLOCK:
        if not PAIR["code"] or time.time() > PAIR["exp"]:
            PAIR["code"] = ""
            return ""
        PAIR["tries"] += 1
        if not secrets.compare_digest(code, PAIR["code"]):
            if PAIR["tries"] >= PAIR_TRIES:
                PAIR["code"] = ""
            return ""
        PAIR["code"] = ""
        sid = secrets.token_urlsafe(24)
        ss = _sessions()
        ss[_sha(sid)] = time.time() + SESS_DAYS * 86400
        try:
            SESS_F.parent.mkdir(parents=True, exist_ok=True)
            tmp = SESS_F.with_name(SESS_F.name + f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(ss), encoding="utf-8")
            os.chmod(tmp, 0o600)
            os.replace(tmp, SESS_F)
        except OSError:
            return ""
        return sid


def session_ok(sid: str) -> bool:
    return bool(sid) and _sha(sid) in _sessions()


def _page(body: str) -> bytes:
    """Простая страница в стиле Apple: один системный шрифт, чёрный фон."""
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>Альтрон</title><style>body{font:17px -apple-system,system-ui,sans-serif;background:#000;color:#f5f5f7;"
            "display:grid;place-items:center;min-height:90vh;margin:0}main{text-align:center;max-width:320px;padding:20px}"
            "h1{font-size:22px;font-weight:600}p{color:#86868b}b{display:block;font-size:44px;letter-spacing:.2em;font-weight:600}"
            "input{font:inherit;font-size:28px;letter-spacing:.3em;text-align:center;width:8ch;padding:10px;border-radius:12px;"
            "border:1px solid #333;background:#111;color:inherit}button{font:inherit;display:block;margin:14px auto 0;"
            "padding:10px 26px;border:0;border-radius:980px;background:#f5f5f7;color:#000}</style>"
            f"<main>{body}</main>").encode()


def _login_page(err: str = "") -> bytes:
    return _page("<h1>Альтрон</h1><p>Введите код с Мака.<br>На Маке откройте 127.0.0.1:7778/pair</p>"
                 "<form method=post action=/login><input name=code inputmode=numeric autocomplete=one-time-code "
                 "maxlength=7 autofocus><button>Войти</button></form>" + (f"<p>{err}</p>" if err else ""))


class H(BaseHTTPRequestHandler):
    def _send(self, code, body: bytes, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        if LAN_TOKEN and getattr(self, "_url_tok_ok", False):   # 21.12 #197: cookie только если код из адреса СОВПАЛ
            self.send_header("Set-Cookie", self._cookie("altron_token", LAN_TOKEN))
        self.end_headers()
        self.wfile.write(body)

    def _https(self) -> bool:
        """Запрос пришёл по https (свой TLS или прокси вроде Tailscale serve) — cookie с Secure."""
        import ssl
        return (self.headers.get("X-Forwarded-Proto") or "").lower() == "https" or isinstance(getattr(self, "connection", None), ssl.SSLSocket)

    def _cookie(self, name: str, val: str, age: int = 0) -> str:
        """21.12 #280: HttpOnly + SameSite=Strict всегда, Secure — когда канал https."""
        return f"{name}={val}; Path=/; HttpOnly; SameSite=Strict" + (f"; Max-Age={age}" if age else "") + ("; Secure" if self._https() else "")

    def _is_local(self) -> bool:
        """Запрос с самого Мака напрямую (не через прокси) — код не нужен, как без --lan."""
        ip = (getattr(self, "client_address", None) or ("",))[0]
        fwd = any(self.headers.get(k) for k in ("X-Forwarded-For", "Forwarded", "Tailscale-User-Login", "X-Real-IP"))
        return ip in ("127.0.0.1", "::1") and not fwd

    def _allowed(self) -> bool:
        """03.12 fresh: тот же сторож, что у основного окна — чужие сайты (CSRF) и DNS-rebinding не проходят;
        в режиме --lan — только с кодом ALTRON_LAN_TOKEN (заголовок x-altron-token, cookie или ?t=)."""
        import security_ops
        if LAN_TOKEN:
            if self._is_local():   # 21.12 #280: с самого Мака вход не усложняем — тот же сторож, что без --lan
                return security_ops.origin_ok(self.headers.get("Origin"), self.headers.get("Host"), self.headers.get("Sec-Fetch-Site"))
            tok = self.headers.get("x-altron-token") or ""
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == "altron_token":
                    tok = tok or v
                elif k == "altron_dev" and session_ok(v):   # 21.12 #280: устройство вошло по одноразовому коду
                    return True
            url_tok = (parse_qs(urlparse(self.path).query).get("t") or [""])[0]
            self._url_tok_ok = bool(url_tok) and secrets.compare_digest(url_tok, LAN_TOKEN)
            tok = tok or url_tok
            if not secrets.compare_digest(tok, LAN_TOKEN):
                return False
            return True
        return security_ops.origin_ok(self.headers.get("Origin"), self.headers.get("Host"), self.headers.get("Sec-Fetch-Site"))   # #281 (передача от sec)

    def _proxy(self, method):
        data = None
        if method == "POST":
            data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        req = urllib.request.Request(MAIN + self.path, data=data, method=method,
                                     headers={"Content-Type": self.headers.get("Content-Type", "application/json"),
                                              "Origin": MAIN})   # проверено в _allowed()
        started = False
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                started = True
                self.send_response(r.status)
                self.send_header("Content-Type", r.headers.get("Content-Type", "application/octet-stream"))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                while chunk := r.read(1024):          # стрим /api/send идёт кусками
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return   # 21.12 r3-bugs: вкладку закрыли посреди ответа — второй ответ слать некому (был двойной traceback)
        except urllib.error.HTTPError as e:
            self._send(e.code, e.read())
        except Exception:  # noqa: BLE001
            if started:   # заголовки уже ушли — 502 поверх начатого ответа только ломает его
                return
            self._send(502, json.dumps({"error": "основной Альтрон (7777) не отвечает"}, ensure_ascii=False).encode())

    def do_GET(self):
        path = self.path.split("?")[0]
        if LAN_TOKEN and path == "/login":            # 21.12 #280: форма кода для нового устройства
            return self._send(200, _login_page(), TYPES[".html"])
        if not self._allowed():
            if LAN_TOKEN and not path.startswith(("/api/", "/p/", "/audio/")) and path != "/ws":
                return self._send(403, _login_page(), TYPES[".html"])
            return self._send(403, b'{"error":"forbidden"}')
        if path == "/pair" and (self._is_local() or not LAN_TOKEN):   # 21.12 #280: код показывается только на самом Маке
            body = (f"<h1>Код для нового устройства</h1><b>{pair_new()['code']}</b><p>Введите его на телефоне. "
                    f"Действует 2 минуты, один раз.</p>") if LAN_TOKEN else \
                "<h1>Вход с других устройств выключен</h1><p>Страницы запущены без --lan.</p>"
            return self._send(200, _page(body), TYPES[".html"])
        if getattr(self, "_url_tok_ok", False) and not path.startswith(("/api/", "/p/", "/audio/")) and path != "/ws":
            # 21.12 #280: код из адреса меняем на cookie и уводим на адрес без ?t= (код не остаётся в истории браузера)
            self.send_response(302)
            self.send_header("Location", path or "/")
            self.send_header("Set-Cookie", self._cookie("altron_token", LAN_TOKEN))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/ws":                             # 21.12 r3-ui: строка потерялась при прошлой правке — живая перезагрузка
            return ws_serve(self)
        if path in QROUTES:
            return self._send(200, json.dumps(QROUTES[path](parse_qs(urlparse(self.path).query)), ensure_ascii=False).encode())
        if path in ROUTES:
            return self._send(200, json.dumps(ROUTES[path](), ensure_ascii=False).encode())
        if path.startswith("/api/") or path.startswith("/audio/"):
            return self._proxy("GET")
        name = "hub.html" if path in ("/", "") else Path(path).name
        p = UI / name
        if re.search(r"\.(old|bak)|\.pre-|\.bak-|~$", name):   # 21.12 #231: старые копии окна не отдаём
            return self._send(404, b"{}")
        if p.suffix in TYPES and p.is_file():
            return self._send(200, p.read_bytes(), TYPES[p.suffix])
        self._send(404, b'{"error":"\xd0\xbd\xd0\xb5\xd1\x82"}')

    def do_POST(self):
        if LAN_TOKEN and self.path.split("?")[0] == "/login":   # 21.12 #280: одноразовый код → cookie устройства
            n = min(int(self.headers.get("Content-Length") or 0), 2000)
            raw = self.rfile.read(n).decode("utf-8", "replace")
            try:
                code = json.loads(raw).get("code", "") if raw.lstrip().startswith("{") else (parse_qs(raw).get("code") or [""])[0]
            except (ValueError, AttributeError):
                code = ""
            sid = pair_check(code)
            if not sid:
                return self._send(403, _login_page("Код не подошёл или устарел. Возьмите новый на Маке."), TYPES[".html"])
            self.send_response(302)
            self.send_header("Location", "/")
            self.send_header("Set-Cookie", self._cookie("altron_dev", sid, SESS_DAYS * 86400))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if not self._allowed():
            return self._send(403, b'{"error":"forbidden"}')
        ppath = self.path.split("?")[0]   # 21.12 #245: ?t=<код> в адресе не мешает найти маршрут
        if ppath in POSTS:
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                body = {}
            return self._send(200, json.dumps(POSTS[ppath](body), ensure_ascii=False).encode())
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
        # 21.12 #280: постоянный код в адрес больше не печатаем — новое устройство входит по одноразовому коду
        print(f"Вход с другого устройства: http://<IP этого Mac>:{PORT}/login, код — на Маке: http://127.0.0.1:{PORT}/pair", flush=True)
    print(f"Альтрон-страницы: http://{host}:{PORT}/hub.html", flush=True)
    ThreadingHTTPServer((host, PORT), H).serve_forever()


def selftest() -> bool:
    return all(callable(f) for f in list(ROUTES.values()) + list(QROUTES.values())) and mcp()["servers"] is not None and len(usage()["days"]) == 7 \
        and isinstance(versions(), dict) and mcp_toggle({"name": "x"})["ok"] is False and all((UI / f).exists() for f in ("pages.js", "usage.html")) \
        and all(callable(f) for f in ROUTES.values()) and isinstance(tasks(), dict) and isinstance(agents(), dict) \
        and isinstance(facts(), dict) and isinstance(logs(5), dict) and all((UI / f).exists() for f in ("hub.html", "cards.js"))


if __name__ == "__main__":
    main()

"""Шлюз: OpenAI-совместимый API + WebSocket к Альтрону. Сам НЕ запускается.

Запуск вручную:  venv/bin/python core/gateway.py     (127.0.0.1:8765, только этот Мак)
Ключ: config/gateway.key (создаётся при первом запуске, права 600; в лог не пишется).
  POST /v1/chat/completions  — {"messages":[...], "stream": false}; заголовок Authorization: Bearer <ключ>
  GET  /v1/models
  WS   /ws?session=<id>      — заголовок Authorization или первое сообщение {"auth":"<ключ>"}; дальше текст → ответ.
  POST /hook/<имя>           — входящий вебхук (n8n, Zapier, Make): заголовок X-Hook-Secret, тело JSON (≤64 КБ).
  GET  /v1/runs[/<id>]       — фоновые задачи (orchestra): состояние и промежуточный/итоговый результат.
Сессии: история хранится в памяти по id (заголовок X-Session-Id или поле "user"/"session").

Вебхуки: config/webhooks.yaml (пример — config/webhooks.example.yaml). Каждый хук: secret_file (или secret), action:
  enqueue (кладёт в очередь событий events.enqueue(kind, payload)) или phrase (запускает ЗАРАНЕЕ заданную фразу; тело
  запроса в фразу не подставляется; опасное по-прежнему спрашивает guard). Лимит 30 запросов в минуту на хук. Тело — чужой текст.
Демон: в memory/daemons.json (его читает supervisor) строка
  {"name": "gateway", "script": "core/gateway.py", "args": ["--daemon"]}
Без config/gateway.yaml с `enabled: true` демон ничего не слушает. Публичный режим (интернет): ТОЛЬКО за https-прокси/туннелем
(Cloudflare Tunnel, Tailscale Funnel), host: 127.0.0.1 оставить, наружу открывает туннель; прямой host: 0.0.0.0 допускается лишь
при `public: true` в config/gateway.yaml — тогда обязательны ключ и вебхук-секреты, а ключ нужно сменить (удалить gateway.key).
"""
import asyncio
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEY_FILE = ROOT / "config" / "gateway.key"
HOST, PORT = "127.0.0.1", 8765
HOOKS_CONF = ROOT / "config" / "webhooks.yaml"
GW_CONF = ROOT / "config" / "gateway.yaml"
HOOK_MAX = 65536
HOOK_RATE = 30
_hook_calls: dict[str, list[float]] = {}
MODEL_ID = "altron"
MAX_HIST = 40

_sessions: dict[str, list] = {}
MAX_SESSIONS = 200                  # #282: новые session на каждый запрос не раздувают память
HOOK_FAILS = 10                     # #282: неверных секретов с одного адреса за 10 минут — дальше 429
_hook_fails: dict[str, list[float]] = {}
WS_AUTH_SEC = 10                    # #282: WebSocket без ключа дольше 10 с — закрываем
_handle_lock = threading.Lock()     # A.handle делит общее состояние: по одному запросу


def ensure_key() -> str:
    """Возвращает ключ; если файла нет — создаёт (chmod 600). Ключ нигде не печатается."""
    if KEY_FILE.exists():
        k = KEY_FILE.read_text(encoding="utf-8").strip()
        if k:
            return k
    k = secrets.token_urlsafe(32)
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(k + "\n")
    os.chmod(KEY_FILE, 0o600)
    return k


def _ok_token(tok: str) -> bool:
    try:
        return bool(tok) and hmac.compare_digest(tok.strip(), ensure_key())
    except Exception:  # noqa: BLE001
        return False


def _bearer(h: str | None) -> str:
    m = re.match(r"^Bearer\s+(.+)$", h or "", flags=re.I)
    return m.group(1) if m else ""


def _answer(text: str, sid: str) -> str:
    import altron as A
    if sid not in _sessions and len(_sessions) >= MAX_SESSIONS:
        del _sessions[next(iter(_sessions))]          # самая старая сессия
    hist = _sessions.setdefault(sid, [])
    hist.append({"role": "user", "content": text})
    with _handle_lock:
        try:
            r = A.handle(text)
        except Exception as e:  # noqa: BLE001
            A.log("gateway_error", error=str(e)[:200])
            r = "Не получилось ответить."
    r = r if isinstance(r, str) and r else "Хорошо."
    hist.append({"role": "assistant", "content": r})
    del hist[:-MAX_HIST]
    return r


def _yaml_file(p: Path) -> dict:
    try:
        import yaml
        return yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def hook_conf(name: str) -> dict | None:
    h = (_yaml_file(HOOKS_CONF).get("hooks") or {}).get(name)
    if not isinstance(h, dict) or h.get("action") not in ("enqueue", "phrase"):
        return None
    secret = str(h.get("secret") or "")
    if h.get("secret_file"):
        sf = Path(str(h["secret_file"]))
        try:
            secret = (sf if sf.is_absolute() else ROOT / sf).read_text(encoding="utf-8").strip()
        except OSError:
            secret = ""
    return {**h, "_secret": secret} if secret else None     # без секрета хук выключен


def run_hook(name: str, secret: str, payload, ip: str = "") -> tuple[int, str]:
    """→ (HTTP-код, ответ). Секрет — в заголовке X-Hook-Secret, сравнение постоянное по времени."""
    now = time.time()
    fails = _hook_fails.setdefault(ip or "?", [])
    fails[:] = [t for t in fails if now - t < 600]
    if len(fails) >= HOOK_FAILS:                     # #282: перебор секрета с одного адреса
        return 429, "слишком много неверных попыток"
    h = hook_conf(re.sub(r"[^\w-]", "", name)[:40])
    if not h or not hmac.compare_digest(secret.strip().encode(), h["_secret"].encode()):
        fails.append(now)
        if len(_hook_fails) > 1000:
            _hook_fails.clear()
        return 401, "нет такого хука или неверный секрет"
    now = time.time()
    calls = _hook_calls.setdefault(name, [])
    calls[:] = [t for t in calls if now - t < 60]
    if len(calls) >= HOOK_RATE:
        return 429, "слишком часто"
    calls.append(now)
    try:
        import altron as A
        A.log("webhook_in", hook=name, action=h["action"])
    except Exception:  # noqa: BLE001
        pass
    if h["action"] == "enqueue":
        import events
        import security
        body = security.wrap_external(json.dumps(payload, ensure_ascii=False)[:8000], "webhook")
        return 200, "queued " + events.enqueue(str(h.get("kind") or f"webhook:{name}"), {"hook": name, "payload": body})
    phrase = str(h.get("phrase") or "").strip()
    if not phrase:
        return 400, "в хуке нет phrase"
    return 200, _answer(phrase, f"hook-{name}")


def public_host() -> str:
    """127.0.0.1 по умолчанию; другой адрес — только при public: true в config/gateway.yaml."""
    c = _yaml_file(GW_CONF)
    h = str(c.get("host") or HOST)
    return h if (h in ("127.0.0.1", "localhost", "::1") or c.get("public") is True) else HOST


def run_view(rid: str | None):
    import orchestra
    if rid is None:
        runs = orchestra._load_runs().get("runs", {})
        return [{k: r.get(k) for k in ("id", "kind", "title", "state")} for r in list(runs.values())[-20:]]
    if not rid.isdigit():
        return None
    r = orchestra._get(int(rid))
    return {k: r.get(k) for k in ("id", "kind", "title", "state", "result", "started", "finished")} if r else None


def app():
    from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
    from fastapi.responses import JSONResponse, StreamingResponse

    api = FastAPI(title="Altron gateway", docs_url=None, redoc_url=None, openapi_url=None)

    def deny():
        return JSONResponse({"error": {"message": "Нужен ключ (Authorization: Bearer ...)",
                                       "type": "auth"}}, status_code=401)

    @api.get("/v1/models")
    async def models(request: Request):
        if not _ok_token(_bearer(request.headers.get("authorization"))):
            return deny()
        return {"object": "list", "data": [{"id": MODEL_ID, "object": "model", "owned_by": "altron"}]}

    @api.post("/v1/chat/completions")
    async def completions(request: Request):
        if not _ok_token(_bearer(request.headers.get("authorization"))):
            return deny()
        try:
            body = await request.json()
            msgs = body.get("messages") or []
        except Exception:  # noqa: BLE001
            return JSONResponse({"error": {"message": "плохой JSON"}}, status_code=400)
        text = ""
        for m in reversed(msgs):
            if isinstance(m, dict) and m.get("role") == "user":
                c = m.get("content", "")
                if isinstance(c, list):      # формат с частями
                    c = " ".join(p.get("text", "") for p in c if isinstance(p, dict))
                text = str(c).strip()
                break
        if not text:
            return JSONResponse({"error": {"message": "нет сообщения user"}}, status_code=400)
        sid = request.headers.get("x-session-id") or str(body.get("user") or body.get("session") or "http")
        reply = await asyncio.to_thread(_answer, text, sid)
        cid, ts = "chatcmpl-" + secrets.token_hex(8), int(time.time())
        if body.get("stream"):
            def gen():
                words = re.findall(r"\S+\s*", reply) or [reply]
                for w in words:
                    ch = {"id": cid, "object": "chat.completion.chunk", "created": ts, "model": MODEL_ID,
                          "choices": [{"index": 0, "delta": {"content": w}, "finish_reason": None}]}
                    yield f"data: {json.dumps(ch, ensure_ascii=False)}\n\n"
                end = {"id": cid, "object": "chat.completion.chunk", "created": ts, "model": MODEL_ID,
                       "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
                yield f"data: {json.dumps(end)}\n\ndata: [DONE]\n\n"
            return StreamingResponse(gen(), media_type="text/event-stream")
        return {"id": cid, "object": "chat.completion", "created": ts, "model": MODEL_ID,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": reply},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}

    @api.post("/hook/{name}")
    async def hook(name: str, request: Request):
        raw = await request.body()
        if len(raw) > HOOK_MAX:
            return JSONResponse({"error": "слишком большое тело"}, status_code=413)
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {"text": raw.decode("utf-8", "replace")[:4000]}
        code, msg = await asyncio.to_thread(run_hook, name, request.headers.get("x-hook-secret", ""), payload,
                                            request.client.host if request.client else "")
        return JSONResponse({"ok": code == 200, "message": msg}, status_code=code)

    @api.get("/v1/runs")
    @api.get("/v1/runs/{rid}")
    async def runs(request: Request, rid: str | None = None):
        if not _ok_token(_bearer(request.headers.get("authorization"))):
            return deny()
        out = await asyncio.to_thread(run_view, rid)
        return JSONResponse({"error": "нет такой задачи"}, status_code=404) if out is None else out

    @api.websocket("/ws")
    async def ws(sock: WebSocket):
        authed = _ok_token(_bearer(sock.headers.get("authorization")))
        await sock.accept()
        sid = sock.query_params.get("session") or secrets.token_hex(4)
        try:
            while True:
                if authed:
                    raw = await sock.receive_text()
                else:
                    try:
                        raw = await asyncio.wait_for(sock.receive_text(), timeout=WS_AUTH_SEC)
                    except asyncio.TimeoutError:
                        await sock.close(code=4401)
                        return
                try:
                    msg = json.loads(raw)
                except ValueError:
                    msg = raw
                if not authed:
                    if isinstance(msg, dict) and _ok_token(str(msg.get("auth", ""))):
                        authed = True
                        await sock.send_text(json.dumps({"session": sid, "ok": True}))
                        continue
                    await sock.close(code=4401)
                    return
                text = str(msg.get("text", "") if isinstance(msg, dict) else msg).strip()
                if not text:
                    continue
                reply = await asyncio.to_thread(_answer, text, sid)
                await sock.send_text(json.dumps({"session": sid, "answer": reply}, ensure_ascii=False))
        except WebSocketDisconnect:
            return

    return api


def main() -> None:
    try:
        import uvicorn
    except ImportError:
        raise SystemExit("нет uvicorn")
    if "--daemon" in __import__("sys").argv and _yaml_file(GW_CONF).get("enabled") is not True:
        while True:          # демон выключен хозяином: ничего не слушаем, supervisor не перезапускает
            time.sleep(3600)
    ensure_key()
    uvicorn.run(app(), host=public_host(), port=int(_yaml_file(GW_CONF).get("port") or PORT), log_level="warning")


def command(text: str, state: dict) -> str | None:
    t = (text or "").strip().lower().rstrip(".!?")
    if re.match(r"^(адрес шлюза|как подключиться к шлюзу|где шлюз)$", t):
        return (f"Шлюз по адресу http://{HOST}:{PORT}/v1 (WebSocket /ws), только с этого Мака. "
                "Запуск: venv/bin/python core/gateway.py. Ключ лежит в config/gateway.key, я его не говорю.")
    if re.match(r"^(какие )?вебхуки( шлюза)?$|^входящие вебхуки$", t):
        hs = _yaml_file(HOOKS_CONF).get("hooks") or {}
        on = [n for n in hs if hook_conf(str(n))]
        return ("Вебхуки включены: " + ", ".join(f"/hook/{n}" for n in on) + ". Секрет — в заголовке X-Hook-Secret."
                if on else "Вебхуков нет. Пример: config/webhooks.example.yaml, положите свой в config/webhooks.yaml.")
    return None


def selftest() -> bool:
    global KEY_FILE
    import tempfile
    import altron as A
    from starlette.testclient import TestClient
    saved, old = KEY_FILE, A.handle
    with tempfile.TemporaryDirectory() as td:
        KEY_FILE = Path(td) / "gateway.key"
        try:
            A.handle = lambda t, fallback=None: "эхо: " + t
            key = ensure_key()
            assert oct(KEY_FILE.stat().st_mode)[-3:] == "600" and ensure_key() == key
            c = TestClient(app())
            h = {"Authorization": f"Bearer {key}"}
            assert c.get("/v1/models").status_code == 401
            assert c.get("/v1/models", headers=h).json()["data"][0]["id"] == MODEL_ID
            body = {"messages": [{"role": "user", "content": "привет"}, {"role": "assistant", "content": "x"},
                                 {"role": "user", "content": "как дела"}]}
            r = c.post("/v1/chat/completions", json=body, headers=h).json()
            assert r["choices"][0]["message"]["content"] == "эхо: как дела", r
            s = c.post("/v1/chat/completions", json={**body, "stream": True}, headers=h).text
            assert "[DONE]" in s and "эхо:" in s
            assert c.post("/v1/chat/completions", json=body).status_code == 401
            with c.websocket_connect("/ws?session=t1", headers=h) as w:
                w.send_text("раз")
                assert json.loads(w.receive_text())["answer"] == "эхо: раз"
            with c.websocket_connect("/ws?session=t2") as w:     # ключ первым сообщением
                w.send_text(json.dumps({"auth": key}))
                assert json.loads(w.receive_text())["ok"]
                w.send_text(json.dumps({"text": "два"}))
                assert json.loads(w.receive_text())["answer"] == "эхо: два"
            hd = Path(td)
            global HOOKS_CONF, GW_CONF
            old_h, old_g = HOOKS_CONF, GW_CONF
            HOOKS_CONF, GW_CONF = hd / "h.yaml", hd / "g.yaml"
            (hd / "n8n.key").write_text("s3cret\n")
            HOOKS_CONF.write_text(f"hooks:\n  ping:\n    secret_file: {hd / 'n8n.key'}\n    action: phrase\n    phrase: сколько будет два плюс два\n"
                                  f"  nosecret:\n    action: phrase\n    phrase: x\n", encoding="utf-8")
            try:
                assert c.post("/hook/ping", json={"a": 1}).status_code == 401
                assert c.post("/hook/ping", json={}, headers={"X-Hook-Secret": "bad"}).status_code == 401
                assert c.post("/hook/nosecret", json={}, headers={"X-Hook-Secret": ""}).status_code == 401
                r = c.post("/hook/ping", json={"a": 1}, headers={"X-Hook-Secret": "s3cret"})
                assert r.status_code == 200 and "эхо: сколько" in r.json()["message"], r.text
                assert c.post("/hook/ping", content=b"x" * 70000, headers={"X-Hook-Secret": "s3cret"}).status_code == 413
                assert "ping" in command("вебхуки", {}) and public_host() == "127.0.0.1"
                GW_CONF.write_text("host: 0.0.0.0\n")
                assert public_host() == "127.0.0.1"
                GW_CONF.write_text("host: 0.0.0.0\npublic: true\n")
                assert public_host() == "0.0.0.0"
                import orchestra
                so = orchestra.RUNS_FILE
                orchestra.RUNS_FILE = hd / "bg.json"
                orchestra.RUNS_FILE.write_text(json.dumps({"next": 2, "runs": {"1": {"id": 1, "state": "идёт", "title": "т", "result": "промеж"}}}))
                assert c.get("/v1/runs/1").status_code == 401
                assert c.get("/v1/runs/1", headers=h).json()["result"] == "промеж"
                assert c.get("/v1/runs/9", headers=h).status_code == 404 and c.get("/v1/runs", headers=h).json()[0]["id"] == 1
            finally:
                HOOKS_CONF, GW_CONF = old_h, old_g
                _hook_calls.clear()
                _hook_fails.clear()
                try:
                    orchestra.RUNS_FILE = so
                except NameError:
                    pass
            assert len(_sessions["t1"]) == 2 and "8765" in command("адрес шлюза", {})
            assert key not in command("адрес шлюза", {}) and command("привет", {}) is None
            return True
        finally:
            A.handle, KEY_FILE = old, saved
            _sessions.clear()


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        print(selftest())
    else:
        main()

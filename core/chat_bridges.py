"""Мосты чатов: управлять Альтроном из Slack / Discord / Matrix (опрос) и принимать webhook от Messenger / Google Chat / LINE / Feishu.

Ключи (chmod 600), только для вас: keys/<Сервис>/…
  Slack:   bot_token.txt, channel_id.txt, allowed_users.txt (id через пробел/строки)  — права бота: channels:history, chat:write
  Discord: bot_token.txt, channel_id.txt, allowed_users.txt                          — включить «Message Content Intent»
  Matrix:  homeserver.txt, token.txt, room_id.txt, allowed_users.txt (@you:server)   — только НЕшифрованные комнаты (E2EE нужен libolm)
  Messenger: page_token.txt, verify_token.txt, app_secret.txt, allowed_users.txt (PSID)
  GoogleChat: verification_token.txt, allowed_users.txt (users/…)
  LINE: channel_token.txt, channel_secret.txt, allowed_users.txt (userId)
  Feishu: app_id.txt, app_secret.txt, verification_token.txt, allowed_users.txt (open_id)
Без allowed_users.txt мост молчит: чужим людям Альтрон не отвечает никогда.
Опрос: tick() (раз в 30 с, вызывает сторож tg_bot позже). Webhook-обработчики: on_messenger / on_gchat / on_line / on_feishu — см. ROUTES.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
import uuid
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
KEYS = Path(str(OWN.api_dir()))
STATE = ROOT / "memory" / "bridges" / "state.json"
THROTTLE = 30
NEED_WEBHOOK = "Готово, нужен ключ + публичный адрес: {svc}. Ключи — " + str(OWN.api_dir()) + "/{svc}/{files}; маршрут в server.py: {route}."

# маршруты, которые нужно добавить в server.py (сам server.py не трогаем)
ROUTES = {
    "Messenger": "GET /bridge/messenger → chat_bridges.messenger_verify(params); POST /bridge/messenger → chat_bridges.on_messenger(json, headers['X-Hub-Signature-256'], raw_body)",
    "GoogleChat": "POST /bridge/gchat → chat_bridges.on_gchat(json) (вернуть результат как JSON-ответ)",
    "LINE": "POST /bridge/line → chat_bridges.on_line(json, headers['X-Line-Signature'], raw_body)",
    "Feishu": "POST /bridge/feishu → chat_bridges.on_feishu(json) (вернуть результат как JSON-ответ; для challenge вернёт {'challenge': …})",
}


# ---------- ключи / состояние ----------
def _k(svc: str, name: str) -> str:
    f = KEYS / svc / name
    try:
        return f.read_text().strip() if f.exists() else ""
    except OSError:
        return ""


def _allowed(svc: str) -> set[str]:
    return set(re.split(r"[\s,]+", _k(svc, "allowed_users.txt"))) - {""}


def _load() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def _ask(text: str, cid: str) -> str:
    """Та же цепочка, что и Telegram-чат (POST /api/send)."""
    import tg_bot
    return tg_bot.ask(text, cid)


def _http(method: str, url: str, **kw):
    """Все сетевые вызовы мостов — тут (тесты подменяют). Возвращает JSON."""
    import httpx
    kw.setdefault("timeout", 30)
    r = httpx.request(method, url, **kw)
    r.raise_for_status()
    return r.json() if r.content else {}


def _chunks(text: str, n: int) -> list[str]:
    text = text or "…"
    return [text[i:i + n] for i in range(0, len(text), n)][:5]


# ---------- Slack (157) ----------
def ready_slack() -> bool:
    return bool(_k("Slack", "bot_token.txt") and _k("Slack", "channel_id.txt") and _allowed("Slack"))


def poll_slack() -> int:
    tok, ch = _k("Slack", "bot_token.txt"), _k("Slack", "channel_id.txt")
    st = _load()
    cur = st.get("slack_ts")
    if not cur:                       # первый запуск: старую переписку не разбираем
        st["slack_ts"] = f"{time.time():.6f}"
        _save(st)
        return 0
    h = {"Authorization": f"Bearer {tok}"}
    j = _http("GET", "https://slack.com/api/conversations.history", headers=h, params={"channel": ch, "oldest": cur, "limit": 20})
    if not j.get("ok"):
        raise RuntimeError(f"slack: {j.get('error')}")
    allowed, n = _allowed("Slack"), 0
    for m in sorted(j.get("messages", []), key=lambda x: float(x["ts"])):
        st["slack_ts"] = m["ts"]
        _save(st)   # hunt-e HE10: курсор — до ответа: сбой посреди пачки не выполнит те же команды второй раз
        if m.get("bot_id") or m.get("subtype") or m.get("user") not in allowed or not (m.get("text") or "").strip():
            continue
        ans = _ask(m["text"], f"slack-{m['user']}")
        for part in _chunks(ans, 3500):
            _http("POST", "https://slack.com/api/chat.postMessage", headers=h, json={"channel": ch, "thread_ts": m["ts"], "text": part})
        n += 1
    _save(st)
    return n


# ---------- Discord (156 / 478 / 1199) ----------
def ready_discord() -> bool:
    return bool(_k("Discord", "bot_token.txt") and _k("Discord", "channel_id.txt") and _allowed("Discord"))


def poll_discord() -> int:
    tok, ch = _k("Discord", "bot_token.txt"), _k("Discord", "channel_id.txt")
    h = {"Authorization": f"Bot {tok}"}
    url = f"https://discord.com/api/v10/channels/{ch}/messages"
    st = _load()
    cur = st.get("discord_id")
    if not cur:
        last = _http("GET", url, headers=h, params={"limit": 1})
        st["discord_id"] = last[0]["id"] if last else "0"
        _save(st)
        return 0
    msgs = _http("GET", url, headers=h, params={"after": cur, "limit": 20})
    allowed, n = _allowed("Discord"), 0
    for m in sorted(msgs, key=lambda x: int(x["id"])):
        st["discord_id"] = m["id"]
        _save(st)   # hunt-e HE10
        a = m.get("author") or {}
        if a.get("bot") or a.get("id") not in allowed or not (m.get("content") or "").strip():
            continue
        ans = _ask(m["content"], f"discord-{a['id']}")
        for i, part in enumerate(_chunks(ans, 1900)):
            body = {"content": part}
            if i == 0:
                body["message_reference"] = {"message_id": m["id"]}
            _http("POST", url, headers=h, json=body)
        n += 1
    _save(st)
    return n


# ---------- Matrix (1250) ----------
def ready_matrix() -> bool:
    return bool(_k("Matrix", "homeserver.txt") and _k("Matrix", "token.txt") and _k("Matrix", "room_id.txt") and _allowed("Matrix"))


def poll_matrix(timeout_ms: int = 0) -> int:
    hs, tok, room = _k("Matrix", "homeserver.txt").rstrip("/"), _k("Matrix", "token.txt"), _k("Matrix", "room_id.txt")
    h = {"Authorization": f"Bearer {tok}"}
    st = _load()
    params = {"timeout": timeout_ms}
    if st.get("matrix_since"):
        params["since"] = st["matrix_since"]
    else:
        params["filter"] = json.dumps({"room": {"timeline": {"limit": 1}}})
    j = _http("GET", f"{hs}/_matrix/client/v3/sync", headers=h, params=params, timeout=timeout_ms / 1000 + 30)
    first = not st.get("matrix_since")
    st["matrix_since"] = j.get("next_batch", st.get("matrix_since"))
    _save(st)
    if first:
        return 0
    allowed, n = _allowed("Matrix"), 0
    for e in (((j.get("rooms") or {}).get("join") or {}).get(room, {}).get("timeline") or {}).get("events", []):
        if e.get("type") == "m.room.encrypted":
            _notice_once("matrix_e2ee", "Matrix: комната зашифрована (E2EE) — Альтрон читает только открытые комнаты.")
            continue
        body = (e.get("content") or {})
        if (e.get("unsigned") or {}).get("transaction_id"):   # hunt-e HE12: отправлено этим же токеном — это наш ответ
            continue
        if e.get("type") != "m.room.message" or body.get("msgtype") != "m.text" or e.get("sender") not in allowed:
            continue
        ans = _ask(body.get("body", ""), f"matrix-{e['sender']}")
        for part in _chunks(ans, 3500):
            _http("PUT", f"{hs}/_matrix/client/v3/rooms/{room}/send/m.room.message/{uuid.uuid4().hex}", headers=h,
                  json={"msgtype": "m.text", "body": part})
        n += 1
    return n


def _notice_once(key: str, text: str) -> None:
    st = _load()
    if not st.get(key):
        st[key] = 1
        _save(st)
        try:
            import tg_bot
            tg_bot.push(text)
        except Exception:  # noqa: BLE001
            pass


# ---------- webhook-платформы: обработчики ----------
def _run(svc: str, user: str, text: str, send) -> bool:
    """Общая часть: только свои (allowed_users.txt), ответ Альтрона → send(текст)."""
    if not user or user not in _allowed(svc) or not (text or "").strip():
        return False
    send(_ask(text, f"{svc.lower()}-{user}"))
    return True


def _hmac_ok(secret: str, raw: bytes, given: str, b64: bool = False, prefix: str = "") -> bool:
    if not secret or not given:
        return False
    d = hmac.new(secret.encode(), raw, hashlib.sha256)
    want = base64.b64encode(d.digest()).decode() if b64 else prefix + d.hexdigest()
    return hmac.compare_digest(want, given)


# Messenger (1244)
def messenger_verify(params: dict) -> str | None:
    v = _k("Messenger", "verify_token.txt")
    return params.get("hub.challenge") if v and params.get("hub.mode") == "subscribe" and params.get("hub.verify_token") == v else None


def send_messenger(psid: str, text: str) -> None:
    for part in _chunks(text, 1900):
        _http("POST", "https://graph.facebook.com/v23.0/me/messages", params={"access_token": _k("Messenger", "page_token.txt")},
              json={"recipient": {"id": psid}, "messaging_type": "RESPONSE", "message": {"text": part}})


def on_messenger(payload: dict, signature: str = "", raw: bytes = b"", sender=None) -> int:
    if not _k("Messenger", "page_token.txt") or not _k("Messenger", "app_secret.txt"):
        return 0
    if not _hmac_ok(_k("Messenger", "app_secret.txt"), raw, signature, prefix="sha256="):
        return 0
    n = 0
    for e in payload.get("entry") or []:
        for ev in e.get("messaging") or []:
            psid, text = (ev.get("sender") or {}).get("id", ""), (ev.get("message") or {}).get("text", "")
            n += _run("Messenger", psid, text, lambda a, p=psid: (sender or send_messenger)(p, a))
    return n


# Google Chat (1248): ответ синхронный — возвращаем JSON для HTTP-ответа
def on_gchat(payload: dict) -> dict:
    tok = _k("GoogleChat", "verification_token.txt")
    if not tok or payload.get("token") != tok:
        return {}
    msg = payload.get("message") or {}
    user = (payload.get("user") or msg.get("sender") or {}).get("name", "")
    out: list[str] = []
    ok = payload.get("type") == "MESSAGE" and _run("GoogleChat", user, msg.get("argumentText") or msg.get("text", ""), out.append)
    return {"text": out[0][:3900]} if ok and out else {}


# LINE (1249 / 1252): быстрые ответы и геолокация
def line_reply(token: str, text: str, quick: list[str] | None = None) -> None:
    m: dict = {"type": "text", "text": text[:4900]}
    if quick:
        m["quickReply"] = {"items": [{"type": "action", "action": {"type": "message", "label": q[:20], "text": q}} for q in quick[:13]]}
    _http("POST", "https://api.line.me/v2/bot/message/reply", headers={"Authorization": f"Bearer {_k('LINE', 'channel_token.txt')}"},
          json={"replyToken": token, "messages": [m]})


def line_quick_for(text: str) -> list[str]:
    """Быстрые кнопки под ответом: что обычно спрашивают дальше."""
    return ["Дашборд", "Что нового"] + (["Да", "Нет"] if re.search(r"\bподтверд|\bскажите «да»|\?\s*$", text) else [])


def on_line(payload: dict, signature: str = "", raw: bytes = b"", sender=None) -> int:
    if not _k("LINE", "channel_token.txt") or not _k("LINE", "channel_secret.txt"):
        return 0
    if not _hmac_ok(_k("LINE", "channel_secret.txt"), raw, signature, b64=True):
        return 0
    n = 0
    for ev in payload.get("events") or []:
        if ev.get("type") != "message":
            continue
        m, user, rt = ev.get("message") or {}, (ev.get("source") or {}).get("userId", ""), ev.get("replyToken", "")
        if m.get("type") == "location":     # 1252: геолокация → текстом в запрос
            text = f"Моё местоположение: {m.get('address', '')} ({m.get('latitude')}, {m.get('longitude')})"
        elif m.get("type") == "text":
            text = m.get("text", "")
        else:
            continue
        snd = (lambda a, r=rt: sender(r, a)) if sender else (lambda a, r=rt: line_reply(r, a, line_quick_for(a)))
        n += _run("LINE", user, text, snd)
    return n


# Feishu / Lark (1247)
def _feishu_token() -> str:
    j = _http("POST", "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
              json={"app_id": _k("Feishu", "app_id.txt"), "app_secret": _k("Feishu", "app_secret.txt")})
    return j.get("tenant_access_token", "")


def send_feishu(chat_id: str, text: str) -> None:
    _http("POST", "https://open.feishu.cn/open-apis/im/v1/messages", params={"receive_id_type": "chat_id"},
          headers={"Authorization": f"Bearer {_feishu_token()}"},
          json={"receive_id": chat_id, "msg_type": "text", "content": json.dumps({"text": text[:4000]})})


def on_feishu(payload: dict, sender=None) -> dict:
    vt = _k("Feishu", "verification_token.txt")
    if not (_k("Feishu", "app_id.txt") and _k("Feishu", "app_secret.txt") and vt):
        return {}
    if payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge", "")} if payload.get("token") == vt else {}
    if (payload.get("header") or {}).get("token") != vt:
        return {}
    ev = payload.get("event") or {}
    msg, user = ev.get("message") or {}, ((ev.get("sender") or {}).get("sender_id") or {}).get("open_id", "")
    try:
        text = json.loads(msg.get("content") or "{}").get("text", "")
    except ValueError:
        text = ""
    chat = msg.get("chat_id", "")
    _run("Feishu", user, text, lambda a: (sender or send_feishu)(chat, a))
    return {"ok": True}


# ---------- tick ----------
BRIDGES = {"Slack": (ready_slack, poll_slack), "Discord": (ready_discord, poll_discord), "Matrix": (ready_matrix, poll_matrix)}


def tick(force: bool = False) -> dict:
    """Один проход по включённым мостам (только те, у кого есть ключи). Не чаще раза в 30 с (штамп в state.json)."""
    st = _load()
    now = time.time()
    if not force and now - st.get("tick_at", 0) < THROTTLE:
        return {}
    st["tick_at"] = now
    _save(st)
    res: dict = {}
    for name, (ready, poll) in BRIDGES.items():
        try:
            if ready():
                res[name] = poll()
        except Exception as e:  # noqa: BLE001
            res[name] = f"ошибка: {type(e).__name__}: {str(e)[:80]}"
    return res


# ---------- фразы ----------
HINT = re.compile(r"слак\b|slack|дискорд|discord|матрикс|matrix\b|мессенджер\w*\s+(фейсбук|facebook)|facebook\s+messenger|гугл\s*чат|google\s*chat|"
                  r"\bline\s+бот|лайн\s+бот|feishu|фейшу|\bqq\b|кью-?кью|urbit|урбит|децентрализованн\w+\s+(мессенджер|сеть|чат)|"
                  r"шифрованн\w+\s+(связь|канал)\s+между\s+агентами|скрыт\w+\s+вход\s+по\s+qr|qr[- ]вход", re.I)
IMPOSSIBLE = [
    (r"\bqq\b|кью-?кью", "QQ не подключаю: у него закрытый протокол и вход только по китайскому номеру, официального бота для личных чатов нет."),
    (r"децентрализованн|urbit|урбит", "Децентрализованные сети (Urbit и подобные) не подключаю: ими никто из ваших клиентов не пользуется, а ключи и узел пришлось бы держать мне. Matrix уже есть."),
    (r"шифрованн\w+\s+(связь|канал)\s+между\s+агентами", "Шифрованный канал между агентами не делаю: у вас один Альтрон на одном Маке, второму агенту не с кем говорить; свои интеграции уже идут по 127.0.0.1."),
    (r"скрыт\w+\s+вход\s+по\s+qr|qr[- ]вход", "Скрытый вход по QR не делаю: это обход нормальной авторизации, небезопасно. Вход по ключам и allowed_users — единственный путь."),
]


def status() -> str:
    lines = []
    for name, (ready, _p) in BRIDGES.items():
        lines.append(f"{name}: " + ("включён" if ready() else f"нужен ключ (+ allowed_users.txt) в {OWN.api_dir()}/" + name + "/"))
    for svc, files in (("Messenger", "page_token, verify_token, app_secret"), ("GoogleChat", "verification_token"),
                       ("LINE", "channel_token, channel_secret"), ("Feishu", "app_id, app_secret, verification_token")):
        lines.append(f"{svc}: " + ("ключи есть" if (KEYS / svc).exists() else NEED_WEBHOOK.format(svc=svc, files=files + ", allowed_users.txt", route=ROUTES[svc])))
    return "Мосты чатов:\n" + "\n".join("- " + l for l in lines)


def handle(text: str, low: str, state: dict) -> str | None:
    if not HINT.search(low):
        return None
    for rx, ans in IMPOSSIBLE:
        if re.search(rx, low):
            return ans
    if re.search(r"статус|подключ|настро|включи|как\s+(управлять|писать)|мост", low):
        return status()
    return None


# ---------- самопроверка ----------
def selftest() -> bool:
    import tempfile
    import tg_bot
    global KEYS, STATE, _http, _ask
    saved = (KEYS, STATE, _http, _ask, tg_bot.push)
    tmp = Path(tempfile.mkdtemp())
    KEYS, STATE = tmp / "API", tmp / "state.json"
    for svc, files in {"Slack": {"bot_token.txt": "xoxb", "channel_id.txt": "C1", "allowed_users.txt": "U1"},
                       "Discord": {"bot_token.txt": "t", "channel_id.txt": "9", "allowed_users.txt": "100"},
                       "Matrix": {"homeserver.txt": "https://m.test", "token.txt": "tk", "room_id.txt": "!r:m.test", "allowed_users.txt": "@me:m.test"},
                       "Messenger": {"page_token.txt": "p", "verify_token.txt": "v", "app_secret.txt": "sec", "allowed_users.txt": "P1"},
                       "LINE": {"channel_token.txt": "c", "channel_secret.txt": "ls", "allowed_users.txt": "Uline"},
                       "GoogleChat": {"verification_token.txt": "gt", "allowed_users.txt": "users/1"},
                       "Feishu": {"app_id.txt": "a", "app_secret.txt": "s", "verification_token.txt": "ft", "allowed_users.txt": "ou1"}}.items():
        (KEYS / svc).mkdir(parents=True)
        for n, v in files.items():
            (KEYS / svc / n).write_text(v)
    calls: list = []
    asked: list = []
    tg_bot.push = lambda t, files=None: True
    _ask = lambda text, cid: asked.append((text, cid)) or f"ответ на {text}"      # noqa: E731
    now = time.time()

    def fake(method, url, **kw):
        calls.append((method, url, kw))
        if "conversations.history" in url:
            return {"ok": True, "messages": [{"ts": f"{now + 1:.6f}", "user": "U1", "text": "привет"},
                                             {"ts": f"{now + 2:.6f}", "user": "U9", "text": "чужой"},
                                             {"ts": f"{now + 3:.6f}", "bot_id": "B", "text": "эхо"}]}
        if "discord.com" in url and method == "GET":
            return [{"id": "11", "author": {"id": "100"}, "content": "дискорд"}, {"id": "12", "author": {"id": "5"}, "content": "чужой"}] \
                if kw["params"].get("after") else [{"id": "10", "author": {"id": "100"}, "content": "старое"}]
        if "_matrix" in url and method == "GET":
            if "since" not in kw["params"]:
                return {"next_batch": "s1"}
            return {"next_batch": "s2", "rooms": {"join": {"!r:m.test": {"timeline": {"events": [
                {"type": "m.room.message", "sender": "@me:m.test", "content": {"msgtype": "m.text", "body": "матрикс"}},
                {"type": "m.room.message", "sender": "@x:m.test", "content": {"msgtype": "m.text", "body": "чужой"}}]}}}}}
        return {"ok": True}
    _http = fake
    ok = []
    try:
        ok.append(tick(True) == {"Slack": 0, "Discord": 0, "Matrix": 0})          # первый проход только ставит курсоры
        st = _load()
        st["slack_ts"] = f"{now:.6f}"
        _save(st)
        r = tick(True)
        ok.append(r == {"Slack": 1, "Discord": 1, "Matrix": 1} and [a[0] for a in asked] == ["привет", "дискорд", "матрикс"])
        ok.append(any("chat.postMessage" in c[1] and c[2]["json"].get("thread_ts") for c in calls)
                  and any("discord.com" in c[1] and c[0] == "POST" and c[2]["json"].get("message_reference") for c in calls)
                  and any(c[0] == "PUT" and "send/m.room.message" in c[1] for c in calls))
        ok.append(tick() == {})                                                      # троттлинг 30 с
        # webhook-платформы
        got: list = []
        raw = b'{"x":1}'
        sig = "sha256=" + hmac.new(b"sec", raw, hashlib.sha256).hexdigest()
        pl = {"entry": [{"messaging": [{"sender": {"id": "P1"}, "message": {"text": "привет"}}, {"sender": {"id": "P2"}, "message": {"text": "чужой"}}]}]}
        ok.append(on_messenger(pl, sig, raw, sender=lambda p, a: got.append((p, a))) == 1 and got[0][0] == "P1"
                  and on_messenger(pl, "bad", raw, sender=lambda p, a: got.append(1)) == 0
                  and messenger_verify({"hub.mode": "subscribe", "hub.verify_token": "v", "hub.challenge": "7"}) == "7")
        ok.append(on_gchat({"type": "MESSAGE", "token": "gt", "user": {"name": "users/1"}, "message": {"text": "hi"}}).get("text", "").startswith("ответ")
                  and on_gchat({"type": "MESSAGE", "token": "no", "user": {"name": "users/1"}, "message": {"text": "hi"}}) == {})
        lraw = b'{"l":1}'
        lsig = base64.b64encode(hmac.new(b"ls", lraw, hashlib.sha256).digest()).decode()
        lpl = {"events": [{"type": "message", "replyToken": "rt", "source": {"userId": "Uline"}, "message": {"type": "location", "address": "Ташкент", "latitude": 41.3, "longitude": 69.2}}]}
        got.clear()
        ok.append(on_line(lpl, lsig, lraw, sender=lambda r, a: got.append((r, a))) == 1 and got[0][0] == "rt" and "Ташкент" in asked[-1][0])
        ok.append(on_line(lpl, "bad", lraw) == 0)
        line_reply("rt", "ok?", ["Да"])
        ok.append("quickReply" in calls[-1][2]["json"]["messages"][0])
        ok.append(on_feishu({"type": "url_verification", "token": "ft", "challenge": "c1"}) == {"challenge": "c1"})
        got.clear()
        fp = {"header": {"token": "ft"}, "event": {"sender": {"sender_id": {"open_id": "ou1"}}, "message": {"chat_id": "oc", "content": json.dumps({"text": "привет"})}}}
        ok.append(on_feishu(fp, sender=lambda c, a: got.append(c)) == {"ok": True} and got == ["oc"])
        # фразы
        ok.append("QQ" in (handle("qq", "подключи qq", {}) or "") and "Slack" in (handle("x", "статус слак", {}) or ""))
        ok.append(handle("привет", "привет", {}) is None and "Мосты" in (handle("x", "статус мостов slack", {}) or ""))
        shutil_keys = KEYS / "Slack"
        for f in shutil_keys.iterdir():
            f.unlink()
        ok.append(tick(True).get("Slack") is None)           # без ключей мост выключен
        return all(ok)
    finally:
        KEYS, STATE, _http, _ask, tg_bot.push = saved
        if not all(ok):
            print("chat_bridges selftest:", ok)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    print("OK" if selftest() else "FAIL")

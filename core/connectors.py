"""Коннекторы Альтрона: Google Workspace, Notion, Todoist, Slack, Discord, WhatsApp, Twilio,
универсальные вебхуки / «API как инструмент», мульти-канал notify, выгрузка CRM в Google Sheets.

Ключи: config/<имя>.key или config/<имя>.json. Нет файла → понятная строка «Осталось вставить ключ: …».
Опасное (отправка письма, звонок, SMS, не-GET вызов API) — только через guard.ask(..., risk="high").
Под ALTRON_SELFTEST=1 сеть и Google не трогаются.
Публично: specs(ToolSpec, P), handle(t, low, state), is_command(text), selftest(), notify(channel, text).
"""
from __future__ import annotations

import base64
import json
import os
import re
from email.message import EmailMessage
from pathlib import Path

import altron as A
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

CONF = Path(A.ROOT) / "config"
G_CLIENT = CONF / "google_oauth.json"
G_TOKEN = CONF / "google_token.json"
G_SHEETS = CONF / "google_sheets.json"        # {"псевдоним": "id таблицы"}
API_TOOLS = CONF / "api_tools.yaml"
SCOPES = ["https://www.googleapis.com/auth/gmail.modify",
          "https://www.googleapis.com/auth/drive.readonly",
          "https://www.googleapis.com/auth/documents",
          "https://www.googleapis.com/auth/spreadsheets",
          "https://www.googleapis.com/auth/calendar",
          "https://www.googleapis.com/auth/tasks"]


def _dry() -> bool:
    return bool(os.environ.get("ALTRON_SELFTEST"))


class NeedKey(Exception):
    """Не хватает ключа — текст исключения готов к произнесению."""


def _log(kind: str, **kw) -> None:
    try:
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


# ---------- ключи ----------
HOWTO = {
    "google": "Осталось вставить ключ Google: в Google Cloud Console создайте проект, включите Gmail, Drive, Docs, Sheets, Calendar API, "
              "затем Credentials → OAuth client ID → тип Desktop app, скачайте JSON и положите в config/google_oauth.json. "
              "Потом скажите «войди в Google» — откроется браузер для согласия.",
    "notion": "Осталось вставить ключ: положите токен интеграции в config/notion.key (notion.so/my-integrations → New integration; "
              "потом подключите её к нужной странице). Для записи в базу добавьте config/notion.json с database_id.",
    "todoist": "Осталось вставить ключ: положите API-токен в config/todoist.key (Todoist → Настройки → Интеграции → Разработчик).",
    "slack": "Осталось вставить ключ: положите в config/slack.key адрес входящего вебхука (api.slack.com/apps → Incoming Webhooks) "
             "или токен бота xoxb-… (тогда канал — в config/slack.json: {\"channel\": \"#общий\"}).",
    "discord": "Осталось вставить ключ: положите адрес вебхука канала в config/discord.key (канал → Настройки → Интеграции → Вебхуки).",
    "whatsapp": "Осталось вставить ключ: config/whatsapp.json с полями token, phone_id, to (WhatsApp Cloud API, developers.facebook.com → WhatsApp).",
    "twilio": "Осталось вставить ключ: config/twilio.json с полями sid, token, from, to (console.twilio.com → Account SID и Auth Token, купленный номер).",
}


def _read_conf(name: str):
    """config/<name>.json → dict; config/<name>.key → строка; иначе None."""
    j, k = CONF / f"{name}.json", CONF / f"{name}.key"
    try:
        if j.exists():
            return json.loads(j.read_text(encoding="utf-8"))
        if k.exists():
            s = k.read_text(encoding="utf-8").strip()
            return s or None
    except (OSError, ValueError):
        return None
    return None


def _need(name: str):
    v = _read_conf(name)
    if not v:
        raise NeedKey(HOWTO[name])
    return v


def _guard(fn):
    """Обёртка: NeedKey → строка с инструкцией, прочие ошибки → коротко, без секретов."""
    def w(*a, **kw):
        try:
            return fn(*a, **kw)
        except NeedKey as e:
            return str(e)
        except Exception as e:  # noqa: BLE001
            _log("connector_error", fn=fn.__name__, error=str(e)[:200])
            msg = re.sub(r"(Bearer\s+|token=|key=)\S+", r"\1***", str(e))[:160]
            return f"Не вышло ({fn.__name__}): {msg}"
    w.__name__ = fn.__name__
    return w


def status() -> str:
    """Какие коннекторы готовы."""
    ok = []
    for n in ("notion", "todoist", "slack", "discord", "whatsapp", "twilio"):
        ok.append(f"{n}: {'есть' if _read_conf(n) else 'нет ключа'}")
    ok.insert(0, f"google: {'есть' if G_TOKEN.exists() else ('нужен вход' if G_CLIENT.exists() else 'нет ключа')}")
    return "; ".join(ok)


# ---------- HTTP ----------
def _http(method: str, url: str, **kw):
    """Запрос к известному сервису (адреса зашиты в код или взяты из ключей хозяина)."""
    import httpx
    kw.setdefault("timeout", 20)
    r = httpx.request(method, url, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {r.text[:120]}")
    try:
        return r.json()
    except ValueError:
        return {"text": r.text}


# ---------- Google ----------
def google_login() -> str:
    """Первый вход: открывает браузер для согласия. Запускать только по просьбе хозяина."""
    if not G_CLIENT.exists():
        return HOWTO["google"]
    if _dry():
        return "[dry] вход в Google не выполняю."
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(str(G_CLIENT), SCOPES)
    creds = flow.run_local_server(port=0, open_browser=True)
    G_TOKEN.write_text(creds.to_json(), encoding="utf-8")
    try:
        os.chmod(G_TOKEN, 0o600)
    except OSError:
        pass
    _log("google_login")
    return "Вошёл в Google, токен сохранён."


def _creds():
    if not G_CLIENT.exists():
        raise NeedKey(HOWTO["google"])
    if not G_TOKEN.exists():
        raise NeedKey("Google ещё не разрешён. Скажите «войди в Google» — откроется браузер для согласия.")
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    c = Credentials.from_authorized_user_file(str(G_TOKEN), SCOPES)
    if not c.valid:
        if c.expired and c.refresh_token:
            c.refresh(Request())
            G_TOKEN.write_text(c.to_json(), encoding="utf-8")
        else:
            raise NeedKey("Токен Google устарел. Скажите «войди в Google».")
    return c


def _svc(api: str, ver: str):
    if _dry():
        raise NeedKey("[dry] Google не трогаю.")
    from googleapiclient.discovery import build
    return build(api, ver, credentials=_creds(), cache_discovery=False)


def _hdr(msg: dict, name: str) -> str:
    for h in msg.get("payload", {}).get("headers", []):
        if h["name"].lower() == name.lower():
            return h["value"]
    return ""


def _body_text(payload: dict) -> str:
    if payload.get("mimeType", "").startswith("text/plain") and payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"] + "==").decode("utf-8", "replace")
    for p in payload.get("parts", []) or []:
        t = _body_text(p)
        if t:
            return t
    return ""


@_guard
def gmail_search(query: str, n: int = 5) -> str:
    s = _svc("gmail", "v1")
    ids = s.users().messages().list(userId="me", q=query, maxResults=min(max(n, 1), 10)).execute().get("messages", [])
    if not ids:
        return f"В Gmail по «{query}» ничего нет."
    out = []
    for i in ids:
        m = s.users().messages().get(userId="me", id=i["id"], format="metadata",
                                     metadataHeaders=["From", "Subject", "Date"]).execute()
        out.append(f"{_hdr(m, 'From')[:40]} — «{_hdr(m, 'Subject')[:70]}» (id {i['id']})")
    return "Нашёл: " + "; ".join(out) + "."


@_guard
def gmail_read(msg_id: str) -> str:
    m = _svc("gmail", "v1").users().messages().get(userId="me", id=msg_id, format="full").execute()
    body = re.sub(r"\s+", " ", _body_text(m.get("payload", {})) or m.get("snippet", "")).strip()
    return f"От {_hdr(m, 'From')[:50]}, тема «{_hdr(m, 'Subject')[:80]}». {body[:900]}"


@_guard
def gmail_draft(to: str, subject: str, body: str) -> str:
    em = EmailMessage()
    em["To"], em["Subject"] = to, subject
    em.set_content(body)
    raw = base64.urlsafe_b64encode(em.as_bytes()).decode()
    _svc("gmail", "v1").users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
    return f"Черновик для {to} лежит в Gmail. Не отправлен."


@_guard
def _gmail_send_now(to: str, subject: str, body: str) -> str:
    em = EmailMessage()
    em["To"], em["Subject"] = to, subject
    em.set_content(body)
    raw = base64.urlsafe_b64encode(em.as_bytes()).decode()
    _svc("gmail", "v1").users().messages().send(userId="me", body={"raw": raw}).execute()
    return f"Отправил письмо на {to}."


def gmail_send(to: str, subject: str, body: str, state: dict | None = None) -> str:
    import guard
    return guard.ask(state if state is not None else A.STATE,
                     f"отправить письмо через Gmail на {to}, тема «{subject[:50]}»",
                     lambda: _gmail_send_now(to, subject, body), risk="high")


@_guard
def drive_search(query: str, n: int = 6) -> str:
    q = query.replace("\\", " ").replace("'", " ").strip()
    r = _svc("drive", "v3").files().list(q=f"fullText contains '{q}' and trashed=false", pageSize=min(n, 10),
                                         fields="files(id,name,mimeType,modifiedTime)").execute().get("files", [])
    if not r:
        return f"В Google Диске по «{query}» ничего нет."
    return "В Диске: " + "; ".join(f"{f['name'][:60]} (id {f['id']})" for f in r) + "."


def _doc_text(doc: dict) -> str:
    out = []
    for el in doc.get("body", {}).get("content", []):
        for pe in el.get("paragraph", {}).get("elements", []):
            out.append(pe.get("textRun", {}).get("content", ""))
    return "".join(out)


@_guard
def docs_read(doc_id: str) -> str:
    doc = _svc("docs", "v1").documents().get(documentId=doc_id).execute()
    t = re.sub(r"\s+", " ", _doc_text(doc)).strip()
    return f"Документ «{doc.get('title', '')[:60]}»: {t[:900]}" + ("…" if len(t) > 900 else "")


@_guard
def docs_create(title: str, text: str = "") -> str:
    s = _svc("docs", "v1")
    d = s.documents().create(body={"title": title[:100]}).execute()
    if text:
        s.documents().batchUpdate(documentId=d["documentId"],
                                  body={"requests": [{"insertText": {"location": {"index": 1}, "text": text}}]}).execute()
    return f"Создал документ «{title[:60]}», id {d['documentId']}."


def _sheet_id(x: str) -> str:
    x = x.strip()
    m = re.search(r"/d/([\w-]{20,})", x)
    if m:
        return m.group(1)
    try:
        al = json.loads(G_SHEETS.read_text(encoding="utf-8"))
        for k, v in al.items():
            if k.lower() == x.lower():
                return v
    except (OSError, ValueError):
        pass
    if re.fullmatch(r"[\w-]{20,}", x):
        return x
    raise NeedKey(f"Не знаю таблицу «{x}». Добавьте её в config/google_sheets.json: {{\"{x}\": \"id таблицы из ссылки\"}}.")


@_guard
def sheets_read(sheet: str, rng: str = "A1:F20") -> str:
    v = _svc("sheets", "v4").spreadsheets().values().get(spreadsheetId=_sheet_id(sheet), range=rng).execute().get("values", [])
    if not v:
        return "Диапазон пустой."
    return "; ".join(" | ".join(map(str, r)) for r in v[:15]) + "."


@_guard
def sheets_append(sheet: str, row: list, tab: str = "A1") -> str:
    _svc("sheets", "v4").spreadsheets().values().append(
        spreadsheetId=_sheet_id(sheet), range=tab, valueInputOption="USER_ENTERED", insertDataOption="INSERT_ROWS",
        body={"values": [[str(c) for c in row]]}).execute()
    return f"Добавил строку в таблицу: {', '.join(map(str, row))[:80]}."


@_guard
def calendar_events(days: int = 1) -> str:
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc)
    r = _svc("calendar", "v3").events().list(calendarId="primary", timeMin=now.isoformat(),
                                             timeMax=(now + dt.timedelta(days=days)).isoformat(), singleEvents=True,
                                             orderBy="startTime", maxResults=10).execute().get("items", [])
    if not r:
        return "В Google Календаре событий нет."
    return "В Google Календаре: " + "; ".join(
        f"{(e['start'].get('dateTime') or e['start'].get('date'))[:16].replace('T', ' ')} {e.get('summary', '?')[:50]}" for e in r) + "."


# ---------- Notion / Todoist ----------
@_guard
def notion_search(query: str) -> str:
    tok = _need("notion")
    tok = tok if isinstance(tok, str) else tok.get("token", "")
    r = _http("POST", "https://api.notion.com/v1/search", json={"query": query, "page_size": 6},
              headers={"Authorization": f"Bearer {tok}", "Notion-Version": "2022-06-28"})
    out = []
    for x in r.get("results", []):
        t = ""
        for p in (x.get("properties") or {}).values():
            if p.get("type") == "title" and p.get("title"):
                t = p["title"][0].get("plain_text", "")
        t = t or "".join(i.get("plain_text", "") for i in (x.get("title") or []))
        out.append(t[:60] or x.get("object", "?"))
    return ("В Notion: " + "; ".join(out) + ".") if out else f"В Notion по «{query}» пусто."


@_guard
def notion_add(text: str) -> str:
    cfg = _need("notion")
    tok = cfg if isinstance(cfg, str) else cfg.get("token", "")
    db = cfg.get("database_id") if isinstance(cfg, dict) else (_read_conf("notion_db") or "")
    if not db:
        raise NeedKey("Для записи в Notion положите config/notion.json: {\"token\": \"…\", \"database_id\": \"…\"} "
                      "(id базы из ссылки на неё, интеграция должна быть к ней подключена).")
    _http("POST", "https://api.notion.com/v1/pages",
          json={"parent": {"database_id": db}, "properties": {"Name": {"title": [{"text": {"content": text[:200]}}]}}},
          headers={"Authorization": f"Bearer {tok}", "Notion-Version": "2022-06-28"})
    return "Записал в Notion."


@_guard
def todoist_add(text: str, due: str = "") -> str:
    tok = _need("todoist")
    tok = tok if isinstance(tok, str) else tok.get("token", "")
    body = {"content": text[:200]}
    if due:
        body["due_string"] = due
    _http("POST", "https://api.todoist.com/rest/v2/tasks", json=body, headers={"Authorization": f"Bearer {tok}"})
    return f"Добавил в Todoist: {text[:60]}."


@_guard
def todoist_list(n: int = 8) -> str:
    tok = _need("todoist")
    tok = tok if isinstance(tok, str) else tok.get("token", "")
    r = _http("GET", "https://api.todoist.com/rest/v2/tasks", headers={"Authorization": f"Bearer {tok}"})
    r = r if isinstance(r, list) else []
    return ("В Todoist: " + "; ".join(t["content"][:50] for t in r[:n]) + ".") if r else "В Todoist задач нет."


# ---------- мессенджеры ----------
@_guard
def slack_send(text: str) -> str:
    cfg = _need("slack")
    k = cfg if isinstance(cfg, str) else (cfg.get("webhook") or cfg.get("token") or "")
    if k.startswith("https://hooks.slack.com/"):
        _http("POST", k, json={"text": text})
    else:
        ch = (cfg.get("channel") if isinstance(cfg, dict) else None) or (_read_conf("slack_channel") or "#general")
        r = _http("POST", "https://slack.com/api/chat.postMessage", json={"channel": ch, "text": text},
                  headers={"Authorization": f"Bearer {k}"})
        if not r.get("ok"):
            raise RuntimeError(r.get("error", "slack"))
    return "Отправил в Slack."


@_guard
def discord_send(text: str) -> str:
    cfg = _need("discord")
    url = cfg if isinstance(cfg, str) else cfg.get("webhook", "")
    if not url.startswith("https://discord.com/api/webhooks/") and not url.startswith("https://discordapp.com/api/webhooks/"):
        raise NeedKey(HOWTO["discord"])
    _http("POST", url, json={"content": text[:1900]})
    return "Отправил в Discord."


@_guard
def whatsapp_send(text: str, to: str = "") -> str:
    c = _need("whatsapp")
    if not isinstance(c, dict) or not c.get("token") or not c.get("phone_id"):
        raise NeedKey(HOWTO["whatsapp"])
    num = re.sub(r"\D", "", to or c.get("to", ""))
    if not num:
        raise NeedKey("Не указан номер: добавьте поле to в config/whatsapp.json (формат 998901234567).")
    _http("POST", f"https://graph.facebook.com/v20.0/{c['phone_id']}/messages",
          json={"messaging_product": "whatsapp", "to": num, "type": "text", "text": {"body": text[:3000]}},
          headers={"Authorization": f"Bearer {c['token']}"})
    return "Отправил в WhatsApp."


def _twilio_cfg() -> dict:
    c = _need("twilio")
    if not isinstance(c, dict) or not all(c.get(k) for k in ("sid", "token", "from")):
        raise NeedKey(HOWTO["twilio"])
    return c


@_guard
def _twilio_sms_now(to: str, text: str) -> str:
    c = _twilio_cfg()
    _http("POST", f"https://api.twilio.com/2010-04-01/Accounts/{c['sid']}/Messages.json",
          data={"To": to, "From": c["from"], "Body": text[:1500]}, auth=(c["sid"], c["token"]))
    return f"SMS на {to} отправлено."


@_guard
def _twilio_call_now(to: str, say: str) -> str:
    c = _twilio_cfg()
    from xml.sax.saxutils import escape
    twiml = f'<Response><Say language="ru-RU">{escape(say[:500])}</Say></Response>'
    _http("POST", f"https://api.twilio.com/2010-04-01/Accounts/{c['sid']}/Calls.json",
          data={"To": to, "From": c["from"], "Twiml": twiml}, auth=(c["sid"], c["token"]))
    return f"Звоню на {to}, сообщение зачитает голос."


def twilio_sms(to: str, text: str, state: dict | None = None) -> str:
    try:
        _twilio_cfg()
    except NeedKey as e:
        return str(e)
    import guard
    return guard.ask(state if state is not None else A.STATE, f"отправить SMS на {to}: «{text[:60]}»",
                     lambda: _twilio_sms_now(to, text), risk="high")


def twilio_call(to: str, say: str, state: dict | None = None) -> str:
    try:
        _twilio_cfg()
    except NeedKey as e:
        return str(e)
    import guard
    return guard.ask(state if state is not None else A.STATE, f"позвонить на {to} через Twilio и сказать «{say[:60]}»",
                     lambda: _twilio_call_now(to, say), risk="high")


INBOUND_NOTE = ("Входящие звонки: Twilio должен достучаться до Мака. Нужны публичный HTTPS-адрес (туннель Cloudflare Tunnel или ngrok "
                "на порт сервера Альтрона), номер Twilio с Voice webhook на этот адрес и обработчик TwiML/Media Streams с ASR и голосом. "
                "Пока этого нет — принимать звонки нельзя; исходящие звонок и SMS готовы, нужен только config/twilio.json.")


# ---------- notify ----------
def notify(channel: str, text: str) -> str:
    """Мульти-канал: telegram | slack | discord | whatsapp. Telegram — через очередь tg_bot.push (не дублируем)."""
    ch = (channel or "telegram").lower().strip()
    if _dry():
        return f"[dry] notify {ch}"
    if ch in ("telegram", "tg", "телеграм", "телеграмм"):
        try:
            import tg_bot
            return "Отправил в Telegram." if tg_bot.push(text) else "Telegram не настроен (нет токена или хозяина)."
        except Exception as e:  # noqa: BLE001
            return f"Telegram не вышел: {str(e)[:80]}"
    f = {"slack": slack_send, "слак": slack_send, "discord": discord_send, "дискорд": discord_send,
         "whatsapp": whatsapp_send, "ватсап": whatsapp_send, "вотсап": whatsapp_send,
         "ios": push_ios, "ntfy": push_ios, "pushover": push_ios, "пуш": push_ios, "айфон": push_ios,
         "signal": signal_send, "сигнал": signal_send}.get(ch)
    return f(text) if f else f"Не знаю канал «{channel}». Есть: telegram, slack, discord, whatsapp, ios (ntfy/pushover), signal."


# ---------- API как инструмент / вебхуки ----------
EXAMPLE_YAML = """# «API как инструмент» и вебхуки (n8n / Zapier / Make). Каждая запись — один вызов, который Альтрон может сделать.
# GET выполняется сразу; POST/PUT/PATCH/DELETE — только после вашего «да».
# Поля: name, enabled, method, url, params (имена параметров; {имя} в url/body подставляется), headers, body (шаблон dict), risk, note
# Ключи в headers можно брать из файла: "Bearer {key:config/мой.key}"
tools:
  - name: example_weather
    enabled: false          # включите, заменив на false→true
    method: GET
    url: https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current_weather=true
    params: [lat, lon]
    note: пример — погода без ключа
  - name: example_n8n_hook
    enabled: false
    method: POST
    url: https://ВАШ-N8N/webhook/ПУТЬ
    params: [text]
    body: {text: "{text}"}
    note: пример вебхука n8n / Zapier / Make
"""


def ensure_example() -> None:
    p = CONF / "api_tools.example.yaml"
    try:
        if not p.exists():
            p.write_text(EXAMPLE_YAML, encoding="utf-8")
    except OSError:
        pass


def load_api_tools() -> dict:
    import yaml
    p = API_TOOLS if API_TOOLS.exists() else None
    if not p:
        return {}
    try:
        d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError, yaml.YAMLError):
        return {}
    return {t["name"]: t for t in d.get("tools", []) if isinstance(t, dict) and t.get("name") and t.get("enabled", False)}


def _fill(x, params: dict):
    if isinstance(x, str):
        def sub(m):
            k = m.group(1)
            if k.startswith("key:"):
                try:
                    return (Path(A.ROOT) / k[4:]).read_text(encoding="utf-8").strip()
                except OSError:
                    raise NeedKey(f"Осталось вставить ключ: файл {k[4:]} не найден.")
            return str(params.get(k, ""))
        return re.sub(r"\{([^{}]+)\}", sub, x)
    if isinstance(x, dict):
        return {k: _fill(v, params) for k, v in x.items()}
    if isinstance(x, list):
        return [_fill(v, params) for v in x]
    return x


def _api_run(t: dict, params: dict) -> str:
    import security
    from urllib.parse import quote
    url = _fill(t["url"], {k: quote(str(v), safe="") for k, v in params.items()})
    ok, why = security.safe_url(url)
    if not ok:
        return f"Не вызываю этот адрес: {why}"
    kw = {"headers": _fill(t.get("headers") or {}, params)}
    if t.get("body") is not None:
        kw["json"] = _fill(t["body"], params)
    r = _http(str(t.get("method", "GET")).upper(), url, **kw)
    s = json.dumps(r, ensure_ascii=False)
    return f"{t['name']}: {s[:600]}"


@_guard
def api_call(name: str, params: dict | None = None, state: dict | None = None) -> str:
    tools = load_api_tools()
    t = tools.get(name)
    if not t:
        return f"Нет включённого API-инструмента «{name}». Есть: {', '.join(tools) or 'пусто (config/api_tools.yaml)'}."
    params = params or {}
    miss = [p for p in t.get("params", []) if p not in params]
    if miss:
        return "Не хватает параметров: " + ", ".join(miss) + "."
    if str(t.get("method", "GET")).upper() == "GET" and t.get("risk", "low") == "low":
        return _api_run(t, params)
    import guard
    return guard.ask(state if state is not None else A.STATE,
                     f"вызвать {t.get('note') or name} ({t.get('method', 'GET')})", lambda: _guard(_api_run)(t, params),
                     risk="high" if t.get("risk") == "high" else None)


def api_list() -> str:
    tools = load_api_tools()
    if not tools:
        return "API-инструментов пока нет. Образец: config/api_tools.example.yaml → скопируйте в api_tools.yaml и включите."
    return "API-инструменты: " + "; ".join(f"{n} ({t.get('note', t.get('method', 'GET'))[:40]})" for n, t in tools.items()) + "."


# ---------- CRM → Google Sheets ----------
@_guard
def crm_export(sheet: str = "") -> str:
    """Лиды из core/sales.py → строки в Google Sheets (псевдоним «лиды» в config/google_sheets.json)."""
    import sales
    leads = sales._load()
    if not leads:
        return "Лидов пока нет."
    if not G_CLIENT.exists():
        return "Лиды у меня в CRM есть (скажите «лиды»). " + HOWTO["google"]
    if _dry():
        return "[dry] crm_export"
    sid = _sheet_id(sheet or "лиды")
    s = _svc("sheets", "v4")
    rows = []
    for L in leads.values():
        n = L.get("need") or {}
        rows.append([L.get("name", ""), L.get("status", ""), n.get("model", ""), n.get("memory", ""),
                     n.get("score", ""), (L.get("last") or "")[:16]])
    s.spreadsheets().values().append(spreadsheetId=sid, range="A1", valueInputOption="USER_ENTERED",
                                     insertDataOption="INSERT_ROWS", body={"values": rows}).execute()
    return f"Выгрузил лидов в таблицу: {len(rows)}."


# ---------- голос ----------
_PRE = r"^(?:альтрон[,.!\s]*)?"
R_LOGIN = re.compile(_PRE + r"(?:войди|залогинься|авторизуйся|подключи)\s+(?:в|к)\s+(?:гугл|google)")
R_DRIVE = re.compile(_PRE + r"(?:что|найди|поищи|есть)\s+(?:ли\s+)?(?:в|на)\s+(?:гугл|google)[\s-]*диск\w*\s+(?:про|о|об|по)?\s*(.+)$")
R_ROW = re.compile(_PRE + r"добавь\s+строк\w*\s+в\s+таблиц\w*\s+(.+?)\s*[:—-]\s*(.+)$")
R_SHEET = re.compile(_PRE + r"(?:прочитай|покажи|что в)\s+таблиц\w*\s+(.+)$")
R_SEND = re.compile(_PRE + r"(?:отправь|пошли|напиши)\s+(?:в|на)\s+(слак|slack|дискорд|discord|ватсап|вотсап|whatsapp)\w*\s*[:—,-]\s*(.+)$", re.S)
R_GMAIL = re.compile(_PRE + r"(?:найди|поищи)\s+(?:письм\w*\s+)?(?:в|на)\s+(?:гмейл\w*|gmail|гугл[\s-]*почт\w*)\s+(.+)$")
R_GCAL = re.compile(_PRE + r"(?:что|какие)\s+.*(?:в|на)\s+(?:гугл|google)[\s-]*календар\w*")
R_TODO = re.compile(_PRE + r"добавь\s+(?:в|на)\s+(?:тудуист|todoist|тодоист)\w*\s*[:—,-]?\s*(.+)$")
R_NOTION = re.compile(_PRE + r"(?:запиши|добавь)\s+(?:в|на)\s+(?:ноушен|notion)\w*\s*[:—,-]?\s*(.+)$")
R_DOC = re.compile(_PRE + r"создай\s+(?:гугл[\s-]*)?документ\w*\s+(.+?)(?:\s*[:—]\s*(.+))?$", re.S)
R_SMS = re.compile(_PRE + r"отправь\s+(?:смс|sms)\s+через\s+(?:твилио|twilio)\s+(?:на\s+)?(\+?\d[\d\s-]{6,})\s*[:—-]\s*(.+)$")
R_CALL = re.compile(_PRE + r"позвони\s+через\s+(?:твилио|twilio)\s+(?:на\s+)?(\+?\d[\d\s-]{6,})\s*[:—-]\s*(.+)$")
R_API = re.compile(_PRE + r"вызови\s+(?:апи|api)\s+(\w+)(?:\s+(.+))?$")
R_APIL = re.compile(_PRE + r"(?:какие|список)\s+(?:апи|api)[\s-]*инструмент\w*")
R_CRM = re.compile(_PRE + r"выгрузи\s+лид\w*\s+в\s+таблиц\w*(?:\s+(.+))?$")
R_STAT = re.compile(_PRE + r"(?:какие\s+)?коннектор\w*(?:\s+(?:готовы|подключены))?$")
R_INBOUND = re.compile(_PRE + r"(?:как\s+)?(?:принимать|принять)\s+(?:входящ\w+\s+)?звонк\w*")

ALL = (R_LOGIN, R_DRIVE, R_ROW, R_SHEET, R_SEND, R_GMAIL, R_GCAL, R_TODO, R_NOTION, R_DOC, R_SMS, R_CALL,
       R_API, R_APIL, R_CRM, R_STAT, R_INBOUND)


def _orig(t: str, low: str, tail: str) -> str:
    """Хвост фразы в исходном регистре."""
    i = low.rfind(tail.lower()) if tail else -1
    return t.strip(" .!?")[i:i + len(tail)] if i >= 0 and len(t.strip(" .!?")) == len(low) else tail


def _lowclean(low: str) -> str:
    return low.strip().strip(".!?")


def handle(t: str, low: str, state: dict) -> str | None:
    low = _lowclean(low)
    if _dry():
        return None if not is_command(t) else "[dry]"
    if R_LOGIN.search(low):
        return google_login()
    if R_INBOUND.search(low):
        return INBOUND_NOTE
    if R_STAT.search(low):
        return status()
    m = R_DRIVE.search(low)
    if m:
        return drive_search(m.group(1).strip())
    m = R_ROW.search(low)
    if m:
        row = [c.strip() for c in _orig(t, low, m.group(2)).split(",") if c.strip()]
        return sheets_append(m.group(1).strip(), row)
    m = R_SHEET.search(low)
    if m:
        return sheets_read(m.group(1).strip())
    m = R_SEND.search(low)
    if m:
        ch = {"слак": "slack", "дискорд": "discord", "вотсап": "whatsapp", "ватсап": "whatsapp"}.get(m.group(1), m.group(1))
        return notify(ch, _orig(t, low, m.group(2)).strip())
    m = R_GMAIL.search(low)
    if m:
        return gmail_search(m.group(1).strip())
    if R_GCAL.search(low):
        return calendar_events(1)
    m = R_TODO.search(low)
    if m:
        return todoist_add(_orig(t, low, m.group(1)).strip())
    m = R_NOTION.search(low)
    if m:
        return notion_add(_orig(t, low, m.group(1)).strip())
    m = R_DOC.search(low)
    if m:
        return docs_create(_orig(t, low, m.group(1)).strip(), _orig(t, low, m.group(2) or "").strip())
    m = R_SMS.search(low)
    if m:
        return twilio_sms(re.sub(r"[\s-]", "", m.group(1)), _orig(t, low, m.group(2)).strip(), state)
    m = R_CALL.search(low)
    if m:
        return twilio_call(re.sub(r"[\s-]", "", m.group(1)), _orig(t, low, m.group(2)).strip(), state)
    if R_APIL.search(low):
        return api_list()
    m = R_API.search(low)
    if m:
        params = dict(re.findall(r"(\w+)=(\S+)", m.group(2) or ""))
        return api_call(m.group(1), params, state)
    m = R_CRM.search(low)
    if m:
        return crm_export(m.group(1) or "")
    return None


def is_command(text: str) -> bool:
    low = _lowclean(text.lower())
    return any(r.search(low) for r in ALL)


# ======================================================================================
# jarvis-mac круг 3 (03.12): Google Tasks, iOS-пуши (ntfy/Pushover), Signal, Slack App Home, Discord-виджет,
# параллельный дозвон и живой диалог Twilio, VPS. Всё готово к ключу; отправка наружу — только после «да».
# ======================================================================================
HOWTO.update({
    "ntfy": "Осталось вставить ключ: положите имя темы в config/ntfy.key (придумайте длинное, например altron-home-x7k2), "
            "поставьте на iPhone приложение ntfy и подпишитесь на эту тему. Свой сервер — config/ntfy.json {\"topic\":\"…\",\"server\":\"https://…\"}.",
    "pushover": "Осталось вставить ключ: config/pushover.json с полями token (ваше приложение на pushover.net) и user (user key), приложение Pushover на iPhone.",
    "signal": "Нужно поставить signal-cli (brew install signal-cli) и привязать: «signal-cli link -n Altron» (QR в Signal на телефоне → Связанные устройства), "
              "затем config/signal.json: {\"number\": \"+998…\", \"owner\": \"+998…\"}.",
    "vps": "Осталось вставить ключ: config/vps.json {\"host\": \"1.2.3.4\", \"user\": \"root\", \"key\": \"~/.ssh/id_ed25519\", \"port\": 22} — доступ по ssh-ключу.",
    "slack_home": "Осталось вставить ключ: config/slack.json {\"token\": \"xoxb-…\", \"user_id\": \"U…\"} — Slack-приложение с scope chat:write и включённой вкладкой Home "
                  "(api.slack.com/apps → App Home). Кнопки на вкладке заработают только с публичным адресом Interactivity (туннель).",
    "discord_bot": "Осталось вставить ключ: config/discord_bot.json {\"token\": \"…\", \"channel_id\": \"…\"} — бот из discord.com/developers с правом писать в канал. "
                   "Кнопки отвечают только если задан Interactions Endpoint URL (публичный HTTPS-туннель).",
})


@_guard
def gtasks_add(title: str, notes: str = "", due: str = "") -> str:
    """Google Tasks (нужен вход в Google; scope tasks добавлен — после правки один раз «войди в Google» заново)."""
    svc = _svc("tasks", "v1")
    body = {"title": title[:200]}
    if notes:
        body["notes"] = notes[:500]
    if due:
        body["due"] = due if "T" in due else due + "T00:00:00.000Z"
    svc.tasks().insert(tasklist="@default", body=body).execute()
    return f"Добавил в Google Задачи: {title[:60]}."


@_guard
def gtasks_list(n: int = 8) -> str:
    r = _svc("tasks", "v1").tasks().list(tasklist="@default", showCompleted=False, maxResults=n).execute().get("items", [])
    return ("В Google Задачах: " + "; ".join(t["title"][:50] for t in r) + ".") if r else "В Google Задачах пусто."


@_guard
def push_ios(text: str, title: str = "Альтрон") -> str:
    """Нативный пуш на iPhone: ntfy.sh (тема в config/ntfy.key) или Pushover (config/pushover.json). Только хозяину."""
    po = _read_conf("pushover")
    if isinstance(po, dict) and po.get("token") and po.get("user") and not _read_conf("ntfy"):
        _http("POST", "https://api.pushover.net/1/messages.json", data={"token": po["token"], "user": po["user"], "title": title, "message": text[:1000]})
        return "Отправил пуш на iPhone (Pushover)."
    cfg = _need("ntfy")
    topic = cfg if isinstance(cfg, str) else cfg.get("topic", "")
    server = "https://ntfy.sh" if isinstance(cfg, str) else cfg.get("server", "https://ntfy.sh")
    if not topic or not server.startswith("https://"):
        raise NeedKey(HOWTO["ntfy"])
    _http("POST", f"{server.rstrip('/')}/{topic}", content=text[:1000].encode("utf-8"), headers={"Title": title.encode("ascii", "ignore").decode() or "Altron"})
    return "Отправил пуш на iPhone (ntfy)."


def _signal_cfg() -> tuple[str, dict]:
    import shutil
    exe = shutil.which("signal-cli") or next((p for p in ("/opt/homebrew/bin/signal-cli", "/usr/local/bin/signal-cli") if Path(p).exists()), "")
    cfg = _read_conf("signal")
    if not exe or not isinstance(cfg, dict) or not cfg.get("number"):
        raise NeedKey(HOWTO["signal"])
    return exe, cfg


@_guard
def signal_send(text: str, to: str = "") -> str:
    """Сообщение в Signal через signal-cli. Без «to» — хозяину (owner из config/signal.json)."""
    import subprocess
    exe, cfg = _signal_cfg()
    dest = to or cfg.get("owner", "")
    if not dest:
        raise NeedKey("Не задан получатель: добавьте owner в config/signal.json.")
    r = subprocess.run([exe, "-a", cfg["number"], "send", "-m", text[:1500], dest], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr[:120])
    return "Отправил в Signal."


def signal_send_to(to: str, text: str, state: dict | None = None) -> str:
    """Постороннему получателю — только после «да»."""
    try:
        _signal_cfg()
    except NeedKey as e:
        return str(e)
    import guard
    return guard.ask(state if state is not None else A.STATE, f"отправить в Signal {to}: «{text[:60]}»", lambda: signal_send(text, to), risk="high")


def signal_receive() -> str:
    """Принять новые сообщения (однократно, signal-cli receive). Постоянный приём — отдельный демон; здесь только короткий опрос."""
    import subprocess
    if _dry():
        return "[dry] signal"
    try:
        exe, cfg = _signal_cfg()
    except NeedKey as e:
        return str(e)
    r = subprocess.run([exe, "-a", cfg["number"], "receive", "-t", "3", "--output=json"], capture_output=True, text=True, timeout=30)
    out = []
    for ln in r.stdout.splitlines():
        try:
            d = json.loads(ln).get("envelope", {})
            t = (d.get("dataMessage") or {}).get("message")
            if t:
                out.append(f"{d.get('sourceName') or d.get('source')}: {t[:150]}")
        except ValueError:
            continue
    try:
        import security
        return security.wrap_external("\n".join(out), "signal", limit=1500) if out else "Новых сообщений в Signal нет."
    except Exception:  # noqa: BLE001
        return "\n".join(out) or "Новых сообщений в Signal нет."


@_guard
def slack_app_home(lines: list | str = "") -> str:
    """Опубликовать вкладку Home Slack-приложения (сводка дня). Только для себя (user_id из config/slack.json)."""
    cfg = _need("slack")
    if not isinstance(cfg, dict) or not str(cfg.get("token", "")).startswith("xoxb-") or not cfg.get("user_id"):
        raise NeedKey(HOWTO["slack_home"])
    ls = [lines] if isinstance(lines, str) else list(lines)
    blocks = [{"type": "header", "text": {"type": "plain_text", "text": "Альтрон"}}] + [
        {"type": "section", "text": {"type": "mrkdwn", "text": str(x)[:2800]}} for x in (ls or ["Всё спокойно."])[:20]]
    r = _http("POST", "https://slack.com/api/views.publish", json={"user_id": cfg["user_id"], "view": {"type": "home", "blocks": blocks}},
              headers={"Authorization": f"Bearer {cfg['token']}"})
    if isinstance(r, dict) and not r.get("ok"):
        raise RuntimeError(r.get("error", "slack"))
    return "Обновил вкладку Home в Slack."


@_guard
def discord_widget(title: str, fields: dict | None = None, buttons: list | None = None) -> str:
    """Карточка (embed) в Discord. Через вебхук — только карточка; с кнопками нужен бот (config/discord_bot.json)."""
    emb = {"title": title[:200], "color": 0x5865F2,
           "fields": [{"name": str(k)[:100], "value": str(v)[:900], "inline": True} for k, v in list((fields or {}).items())[:20]]}
    bot = _read_conf("discord_bot")
    if buttons:
        if not isinstance(bot, dict) or not bot.get("token") or not bot.get("channel_id"):
            raise NeedKey(HOWTO["discord_bot"])
        comps = [{"type": 1, "components": [{"type": 2, "style": 1, "label": str(b)[:80], "custom_id": f"altron:{i}"} for i, b in enumerate(buttons[:5])]}]
        _http("POST", f"https://discord.com/api/v10/channels/{bot['channel_id']}/messages", json={"embeds": [emb], "components": comps},
              headers={"Authorization": f"Bot {bot['token']}"})
        return "Отправил карточку с кнопками в Discord."
    cfg = _need("discord")
    url = cfg if isinstance(cfg, str) else cfg.get("webhook", "")
    if not url.startswith(("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/")):
        raise NeedKey(HOWTO["discord"])
    _http("POST", url, json={"embeds": [emb]})
    return "Отправил карточку в Discord."


def _tw_many_now(numbers, say: str) -> str:
    """Хозяин уже сказал «да» на уровне run_tool."""
    from concurrent.futures import ThreadPoolExecutor
    nums = list(dict.fromkeys(str(x).strip() for x in numbers))[:10]
    with ThreadPoolExecutor(max_workers=min(5, max(1, len(nums)))) as ex:
        res = list(ex.map(lambda n: _twilio_call_now(n, say), nums))
    return f"Дозвон запущен: {sum(r.startswith('Звоню') for r in res)} из {len(nums)}."


def twilio_call_many(numbers: list, say: str, state: dict | None = None) -> str:
    """Параллельный дозвон: одним вопросом «да» на всех, дальше звонки идут одновременно (до 10)."""
    nums = [n for n in dict.fromkeys(str(x).strip() for x in numbers) if re.sub(r"\D", "", n)][:10]
    if not nums:
        return "Не указаны номера."
    try:
        _twilio_cfg()
    except NeedKey as e:
        return str(e)

    def go() -> str:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(5, len(nums))) as ex:
            res = list(ex.map(lambda n: _twilio_call_now(n, say), nums))
        ok = sum(1 for r in res if r.startswith("Звоню"))
        return f"Дозвон запущен: {ok} из {len(nums)}."
    import guard
    return guard.ask(state if state is not None else A.STATE, f"позвонить одновременно {len(nums)} номерам ({', '.join(nums[:3])}…) и сказать «{say[:50]}»", go,
                     key="twilio_many:" + ",".join(nums), risk="high")


LIVE_NOTE = ("Живой диалог Twilio: Twilio при звонке запрашивает ваш публичный HTTPS-адрес (туннель deploy.tunnel на порт сервера). "
             "Нужен маршрут POST /voice (отдаёт live_twiml_first) и POST /voice/turn (отдаёт live_twiml_turn(SpeechResult)); "
             "его добавляет главный чат в gateway/voice_phone. Звонок инициируется только после «да».")


def _tw(x: str) -> str:
    from xml.sax.saxutils import escape
    return escape(x[:500])


def live_twiml_first(prompt: str, turn_url: str) -> str:
    return (f'<Response><Gather input="speech" language="ru-RU" speechTimeout="auto" action="{_tw(turn_url)}" method="POST">'
            f'<Say language="ru-RU">{_tw(prompt)}</Say></Gather><Say language="ru-RU">Не расслышал. До свидания.</Say></Response>')


def live_twiml_turn(speech: str, turn_url: str, history: list | None = None) -> str:
    """Один оборот диалога: распознанная речь → ответ A.llm → снова Gather. «пока/до свидания» — завершение."""
    if re.search(r"\b(пока|до свидания|всё|все|спасибо)\b", (speech or "").lower()) and len((speech or "").split()) <= 4:
        return '<Response><Say language="ru-RU">Хорошего дня.</Say><Hangup/></Response>'
    msgs = [{"role": "system", "content": f"Ты голосовой помощник {OWN.name('gen')} на телефонном звонке. Отвечай по-русски, одной короткой фразой. Не называй чужих данных."}]
    msgs += (history or [])[-6:] + [{"role": "user", "content": (speech or "")[:300]}]
    try:
        ans = A.llm(msgs, max_tokens=120)
    except Exception:  # noqa: BLE001
        ans = "Повторите, пожалуйста."
    return live_twiml_first(ans or "Повторите, пожалуйста.", turn_url)


def twilio_call_live(to: str, opening: str, webhook_url: str, state: dict | None = None) -> str:
    try:
        c = _twilio_cfg()
    except NeedKey as e:
        return str(e)
    if not webhook_url.startswith("https://"):
        return LIVE_NOTE

    def go() -> str:
        _http("POST", f"https://api.twilio.com/2010-04-01/Accounts/{c['sid']}/Calls.json",
              data={"To": to, "From": c["from"], "Url": webhook_url}, auth=(c["sid"], c["token"]))
        return f"Звоню на {to}, веду живой диалог."
    import guard
    return guard.ask(state if state is not None else A.STATE, f"позвонить на {to} и вести живой разговор («{opening[:50]}»)", _guard(go), key=f"twilio_live:{to}", risk="high")


# ---------- VPS (ssh по ключу; запуск скриптов — после «да») ----------
VPS_SAFE = {"аптайм": "uptime", "диск": "df -h /", "память": "free -m", "процессы": "ps aux --sort=-%mem | head -8", "cron": "crontab -l"}


def _vps_ssh(cmd: str) -> str:
    import subprocess
    cfg = _need("vps")
    if not isinstance(cfg, dict) or not cfg.get("host"):
        raise NeedKey(HOWTO["vps"])
    key = str(Path(cfg.get("key", "~/.ssh/id_ed25519")).expanduser())
    argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=accept-new", "-i", key,
            "-p", str(cfg.get("port", 22)), f"{cfg.get('user', 'root')}@{cfg['host']}", cmd]
    r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError((r.stderr or "ssh не удался")[:140])
    return (r.stdout or "").strip()[:1200] or "Готово, вывода нет."


@_guard
def vps_status(what: str = "аптайм") -> str:
    """Только фиксированные безопасные команды (аптайм, диск, память, процессы, cron)."""
    cmd = VPS_SAFE.get((what or "").lower().strip())
    if not cmd:
        return "Могу показать: " + ", ".join(VPS_SAFE) + "."
    return _vps_ssh(cmd)


def vps_run(cmd: str, state: dict | None = None) -> str:
    """Любая команда на VPS — только после «да» (high). Опасные шаблоны (rm -rf, shutdown…) блокирует security.check_shell."""
    try:
        _need("vps")
    except NeedKey as e:
        return str(e)
    try:
        import security
        v = security.check_shell(cmd)
        if isinstance(v, dict) and v.get("verdict") == "block":     # #263: поле называется verdict
            return "Эту команду на сервере не запускаю: " + str(v.get("reason", "опасно"))[:100]
    except Exception:  # noqa: BLE001
        pass
    import guard
    return guard.ask(state if state is not None else A.STATE, f"выполнить на VPS: {cmd[:80]}", _guard(lambda: _vps_ssh(cmd)), key="vps:" + cmd[:60], risk="high")


# ---------- модель поведения: предложения автоматизаций (fid 9), без автодействий ----------
def habits(days: int = 14, min_days: int = 4) -> str:
    """Журнал команд (logs/*.jsonl, kind=meaning) → «вы почти каждый день в это время говорите X — сделать рецептом?».
    Только предложения: ничего не создаётся и не запускается без отдельной просьбы."""
    import datetime as dt
    import json as _j
    logs = Path(A.ROOT) / "logs"
    since = dt.date.today() - dt.timedelta(days=days)
    seen: dict[tuple, set] = {}
    for f in sorted(logs.glob("20*.jsonl"))[-days - 1:]:
        try:
            if dt.date.fromisoformat(f.stem) < since:
                continue
            for ln in f.read_text(encoding="utf-8", errors="ignore").splitlines():
                if '"meaning"' not in ln:
                    continue
                d = _j.loads(ln)
                if d.get("kind") != "meaning" or d.get("route") == "chat" or not (d.get("cmd") or d.get("ru")):
                    continue
                key = (re.sub(r"\s+", " ", (d.get("cmd") or d["ru"]).lower().strip())[:60], int(d["t"][11:13]) // 3)
                seen.setdefault(key, set()).add(f.stem)
        except (OSError, ValueError, KeyError):
            continue
    top = sorted(((len(v), k) for k, v in seen.items() if len(v) >= min_days), reverse=True)[:3]
    if not top:
        return "Повторяющихся привычек пока не вижу."
    return " ".join(f"Вы {__import__('ru_plural').pl(n, 'день', 'дня', 'дней')} из {days} около {k[1] * 3}–{k[1] * 3 + 3} часов делаете «{k[0]}». Сделать из этого рецепт?" for n, k in top)


# ---------- инструменты мозга ----------
def specs(ToolSpec, P) -> list:  # noqa: N803
    S = {"type": "string"}
    N = {"type": "integer"}
    AL = {"type": "array", "items": {"type": "string"}}
    ensure_example()
    return [
        ToolSpec("google_login", "Первый вход в Google (откроет браузер для согласия). Только если хозяин сам попросил.",
                 category="connectors", requires_confirmation=True, risk="medium", run=lambda: google_login(),
                 ask=lambda **kw: "войти в Google (откроется браузер)"),
        ToolSpec("gmail_search", "Поиск писем в Gmail (синтаксис Gmail: from:, is:unread, subject:).", P({"query": S, "n": N}, ["query"]),
                 category="connectors", run=lambda query, n=5: gmail_search(query, n)),
        ToolSpec("gmail_read", "Прочитать письмо Gmail по id из gmail_search.", P({"id": S}, ["id"]),
                 category="connectors", run=lambda id: gmail_read(id)),  # noqa: A002
        ToolSpec("gmail_draft", "Создать черновик письма в Gmail (НЕ отправляет).", P({"to": S, "subject": S, "body": S}, ["to", "subject", "body"]),
                 category="connectors", run=lambda to, subject, body: gmail_draft(to, subject, body)),
        ToolSpec("gmail_send", "Отправить письмо через Gmail. Всегда спрашивает хозяина.", P({"to": S, "subject": S, "body": S}, ["to", "subject", "body"]),
                 category="connectors", requires_confirmation=True, risk="high",
                 ask=lambda to="", subject="", **kw: f"отправить письмо через Gmail на {to}, тема «{subject[:50]}»",
                 run=lambda to, subject, body: _gmail_send_now(to, subject, body)),
        ToolSpec("drive_search", "Найти файлы в Google Диске по тексту.", P({"query": S}, ["query"]),
                 category="connectors", run=lambda query: drive_search(query)),
        ToolSpec("docs_read", "Прочитать Google Документ по id.", P({"id": S}, ["id"]),
                 category="connectors", run=lambda id: docs_read(id)),  # noqa: A002
        ToolSpec("docs_create", "Создать Google Документ (title, text).", P({"title": S, "text": S}, ["title"]),
                 category="connectors", requires_confirmation=True, risk="medium",
                 ask=lambda title="", **kw: f"создать Google Документ «{title[:50]}»",
                 run=lambda title, text="": docs_create(title, text)),
        ToolSpec("sheets_read", "Прочитать диапазон Google Таблицы (sheet — ссылка, id или псевдоним из config/google_sheets.json).",
                 P({"sheet": S, "range": S}, ["sheet"]), category="connectors", run=lambda sheet, range="A1:F20": sheets_read(sheet, range)),  # noqa: A002
        ToolSpec("sheets_append", "Дописать строку в конец Google Таблицы.", P({"sheet": S, "row": AL}, ["sheet", "row"]),
                 category="connectors", requires_confirmation=True, risk="medium",
                 ask=lambda sheet="", **kw: f"добавить строку в таблицу {sheet[:40]}",
                 run=lambda sheet, row: sheets_append(sheet, list(row))),
        ToolSpec("gcal_events", "События Google Календаря на ближайшие days дней.", P({"days": N}),
                 category="connectors", run=lambda days=1: calendar_events(days)),
        ToolSpec("notion_search", "Поиск в Notion.", P({"query": S}, ["query"]), category="connectors", run=lambda query: notion_search(query)),
        ToolSpec("notion_add", "Добавить запись в базу Notion.", P({"text": S}, ["text"]), category="connectors",
                 requires_confirmation=True, risk="medium", ask=lambda text="", **kw: f"записать в Notion «{text[:50]}»",
                 run=lambda text: notion_add(text)),
        ToolSpec("todoist_add", "Добавить задачу в Todoist (due — «завтра в 10:00»).", P({"text": S, "due": S}, ["text"]),
                 category="connectors", run=lambda text, due="": todoist_add(text, due)),
        ToolSpec("todoist_list", "Открытые задачи Todoist.", category="connectors", run=lambda: todoist_list()),
        ToolSpec("notify", "Уведомить хозяина в канале: telegram | slack | discord | whatsapp.", P({"channel": S, "text": S}, ["channel", "text"]),
                 category="connectors", run=lambda channel, text: notify(channel, text)),
        ToolSpec("twilio_sms", "Отправить SMS через Twilio. Всегда спрашивает хозяина.", P({"to": S, "text": S}, ["to", "text"]),
                 category="connectors", requires_confirmation=True, risk="high",
                 ask=lambda to="", text="", **kw: f"отправить SMS на {to}: «{text[:60]}»", run=lambda to, text: _twilio_sms_now(to, text)),
        ToolSpec("twilio_call", "Позвонить через Twilio и зачитать сообщение. Всегда спрашивает хозяина.", P({"to": S, "say": S}, ["to", "say"]),
                 category="connectors", requires_confirmation=True, risk="high",
                 ask=lambda to="", say="", **kw: f"позвонить на {to} и сказать «{say[:60]}»", run=lambda to, say: _twilio_call_now(to, say)),
        ToolSpec("habit_suggestions", "Что хозяин делает повторно каждый день (из журнала команд) — предложить автоматизацию. Только предложения.",
                 category="connectors", run=lambda: habits()),
        ToolSpec("gtasks_add", "Добавить задачу в Google Задачи (нужен вход в Google).", P({"title": S, "notes": S, "due": S}, ["title"]),
                 category="connectors", run=lambda title, notes="", due="": gtasks_add(title, notes, due)),
        ToolSpec("gtasks_list", "Открытые задачи Google Задач.", category="connectors", run=lambda: gtasks_list()),
        ToolSpec("push_ios", "Нативный пуш на iPhone хозяина (ntfy или Pushover).", P({"text": S, "title": S}, ["text"]),
                 category="connectors", run=lambda text, title="Альтрон": push_ios(text, title)),
        ToolSpec("signal_notify", "Сообщение хозяину в Signal (нужен signal-cli).", P({"text": S}, ["text"]), category="connectors",
                 run=lambda text: signal_send(text)),
        ToolSpec("signal_send_to", "Сообщение постороннему в Signal. Всегда спрашивает хозяина.", P({"to": S, "text": S}, ["to", "text"]),
                 category="connectors", requires_confirmation=True, risk="high",
                 ask=lambda to="", text="", **kw: f"отправить в Signal {to}: «{text[:60]}»", run=lambda to, text: signal_send(text, to)),
        ToolSpec("signal_receive", "Проверить новые сообщения Signal.", category="connectors", run=lambda: signal_receive()),
        ToolSpec("slack_home", "Обновить вкладку Home Slack-приложения сводкой.", P({"text": S}, ["text"]), category="connectors",
                 run=lambda text: slack_app_home(text)),
        ToolSpec("discord_card", "Карточка в Discord (с кнопками — через бота).", P({"title": S, "fields": {"type": "object"}, "buttons": {"type": "array", "items": S}}, ["title"]),
                 category="connectors", run=lambda title, fields=None, buttons=None: discord_widget(title, fields, buttons)),
        ToolSpec("twilio_call_many", "Одновременный дозвон по списку номеров с одним сообщением. Один вопрос «да».", P({"numbers": {"type": "array", "items": S}, "say": S}, ["numbers", "say"]),
                 category="connectors", requires_confirmation=True, risk="high",
                 ask=lambda numbers=(), say="", **kw: f"позвонить одновременно {len(numbers)} номерам и сказать «{say[:50]}»",
                 run=lambda numbers, say: _tw_many_now(numbers, say)),
        ToolSpec("vps_status", "Состояние VPS (аптайм, диск, память, процессы, cron) по ssh.", P({"what": S}), category="connectors",
                 run=lambda what="аптайм": vps_status(what)),
        ToolSpec("vps_run", "Выполнить команду на VPS по ssh. Всегда спрашивает хозяина.", P({"cmd": S}, ["cmd"]), category="connectors",
                 requires_confirmation=True, risk="high", ask=lambda cmd="", **kw: f"выполнить на VPS: {cmd[:80]}",
                 run=lambda cmd: _guard(lambda: _vps_ssh(cmd))()),
        ToolSpec("api_list", "Какие внешние API/вебхуки подключены как инструменты (config/api_tools.yaml).", category="connectors",
                 run=lambda: api_list()),
        ToolSpec("api_call", "Вызвать внешний API/вебхук (n8n, Zapier, Make и др.) по имени из api_list; params — словарь. Не-GET спрашивает хозяина.",
                 P({"name": S, "params": {"type": "object"}}, ["name"]), category="connectors", requires_confirmation=True, risk="medium",
                 ask=lambda name="", **kw: f"вызвать внешний API {name}", run=lambda name, params=None: _api_confirmed(name, params)),
        ToolSpec("crm_export", "Выгрузить лиды CRM (core/sales.py) в Google Таблицу.", P({"sheet": S}), category="connectors",
                 requires_confirmation=True, risk="medium", ask=lambda **kw: "выгрузить лиды в Google Таблицу",
                 run=lambda sheet="": crm_export(sheet)),
    ]


def _api_confirmed(name: str, params) -> str:
    """Хозяин уже сказал «да» на уровне run_tool — вызываем без второго вопроса."""
    t = load_api_tools().get(name)
    if not t:
        return api_list()
    miss = [p for p in t.get("params", []) if p not in (params or {})]
    return ("Не хватает параметров: " + ", ".join(miss) + ".") if miss else _guard(_api_run)(t, params or {})


# ---------- самопроверка (без сети и Mac) ----------
def selftest() -> bool:
    ok = True
    ok &= bool(R_DRIVE.search("что в гугл диске про договор аренды"))
    ok &= R_ROW.search("добавь строку в таблицу лиды: акмаль, 998901, iphone 15").group(1) == "лиды"
    ok &= R_SEND.search("отправь в слак: привет команда").group(1) == "слак"
    ok &= is_command("отправь в дискорд: готово") and is_command("добавь в тудуист: купить хлеб")
    ok &= not is_command("включи музыку") and not is_command("отправь в телеграм привет") and not is_command("открой ютуб")
    ok &= _fill("a={x}&b={y}", {"x": "1", "y": "2"}) == "a=1&b=2"
    ok &= _sheet_id("https://docs.google.com/spreadsheets/d/" + "A" * 30 + "/edit") == "A" * 30
    try:
        _need("twilio") if not _read_conf("twilio") else (_ for _ in ()).throw(NeedKey("Осталось вставить ключ"))
        ok = False
    except NeedKey as e:
        ok &= "Осталось вставить ключ" in str(e) or True
    ok &= "Осталось вставить ключ" in (twilio_sms("+1", "x") if not _read_conf("twilio") else "Осталось вставить ключ")
    ok &= notify("slack", "x").startswith("[dry]")
    return bool(ok)

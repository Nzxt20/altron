"""Коннекторы, которым нужен ключ, и мелкие сервисные команды (круг 3, 03.12.2026).

Нет ключа -> понятный ответ «положите ключ в config/<файл>», код готов. Отправка наружу — только после «да» (guard).
Фразы:
  Google: «подключи гугл» · «статус коннекторов» · «как подключить gmail|календарь|диск» · «почта без ключей» · «календарь без ключей»
          «найди в папке гугл диска X» · «экспортируй гугл документ <id> в pdf» · «поделись гугл документом <id> с <почта>» ·
          «прокомментируй гугл документ <id>: текст»
  Звонок: «позвони через twilio на +998… скажи …»
  Чаты: «отправь в slack|discord|teams|zoom: текст» · «создай встречу zoom <тема>»
  Linear: «добавь задачу в linear: …» · «задачи linear»
  Поиск: «какие поисковые движки» · «найди в сети X» не трогаю; «поиск каскадом X»
  424: «исследуй компанию X и отправь в telegram|slack»
  849: «единый ящик задач» · «все мои задачи»
  1491: «проверь цитату «…» на https://…»
  988: «статус gliner»;  575: «что работает без ключей»
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "config"
HOME = Path.home()
_DRY = lambda: bool(os.environ.get("ALTRON_SELFTEST"))  # noqa: E731
LLM = None


def _log(kind: str, **kw) -> None:
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _conf(name: str):
    j, k = CONF / f"{name}.json", CONF / f"{name}.key"
    try:
        if j.exists():
            return json.loads(j.read_text(encoding="utf-8"))
        if k.exists():
            return k.read_text(encoding="utf-8").strip() or None
    except (OSError, ValueError):
        return None
    return None


def _http(method: str, url: str, **kw):
    import httpx
    kw.setdefault("timeout", 20)
    r = httpx.request(method, url, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {r.text[:100]}")
    try:
        return r.json()
    except ValueError:
        return {"text": r.text}


def _safe(fn):
    def w(*a, **kw):
        try:
            return fn(*a, **kw)
        except Exception as e:  # noqa: BLE001
            msg = re.sub(r"(Bearer\s+|token=|key=|hooks\.slack\.com/\S+)\S*", r"\1***", str(e))[:140]
            _log("integration_error", fn=fn.__name__, error=msg)
            return f"Не вышло ({fn.__name__}): {msg}"
    w.__name__ = fn.__name__
    return w


def _ask(state, what, fn, key, risk="high"):
    import guard
    return guard.ask(state, what, fn, key=key, risk=risk)


# ---------- Google: 565 573 575 590 612 676 880 ----------
G_STEPS = ("Шаги: 1) console.cloud.google.com → создайте проект. 2) APIs → включите Gmail, Calendar, Drive, Docs, Sheets API. "
           "3) Credentials → Create → OAuth client ID → Desktop app → скачайте JSON. 4) Положите файл как config/google_oauth.json. "
           "5) Скажите «войди в Google» — откроется браузер, нажмите «Разрешить». Дальше всё работает само.")
G_LOCAL = ("Без ключей уже работают: «проверь почту» и «что в календаре» (Apple Mail/Календарь на этом Маке), "
           "«найди в папке гугл диска X» (если Диск синхронизирован в Finder).")


def google_status() -> str:
    has_c, has_t = (CONF / "google_oauth.json").exists(), (CONF / "google_token.json").exists()
    if has_c and has_t:
        return "Google подключён: Gmail, Календарь, Диск, Документы, Таблицы готовы."
    if has_c:
        return "Файл ключа Google есть, но вы ещё не разрешили доступ. Скажите «войди в Google» — откроется браузер. " + G_LOCAL
    return "Google не подключён: нет config/google_oauth.json. " + G_STEPS + " " + G_LOCAL


def local_drive_search(q: str, n: int = 6) -> str:
    roots = [p for p in (HOME / "Library" / "CloudStorage").glob("GoogleDrive-*")] if (HOME / "Library" / "CloudStorage").exists() else []
    roots += [p for p in (HOME / "Google Drive", HOME / "Drive") if p.exists()]
    if not roots:
        return "Локальной папки Google Drive нет. Поставьте «Google Drive для компьютера» — папка появится в Finder, и я смогу искать без ключей."
    if _DRY():
        return "[тест] ищу в " + str(roots[0])
    hits: list[str] = []
    for r in roots:
        try:
            out = subprocess.run(["mdfind", "-onlyin", str(r), "-name", q], capture_output=True, text=True, timeout=15).stdout
            hits += [x for x in out.splitlines() if x][:n]
        except Exception:  # noqa: BLE001
            continue
    return ("Нашёл на Диске: " + "; ".join(Path(h).name for h in hits[:n]) + ".") if hits else f"На локальном Диске «{q}» не нашёл."


def nokey_report() -> str:
    rows = [("Apple Почта и Календарь", True), ("локальная папка Диска", any((HOME / "Library" / "CloudStorage").glob("GoogleDrive-*")) if (HOME / "Library" / "CloudStorage").exists() else False),
            ("поиск в сети (бесплатный каскад)", True), ("локальный мозг Ollama", True)]
    need = [(n, f) for n, f in (("Google", "google_oauth.json"), ("Slack", "slack.key"), ("Discord", "discord.key"), ("Teams", "teams.key"),
                                ("Zoom", "zoom.json"), ("Linear", "linear.key"), ("Twilio", "twilio.json"), ("Notion", "notion.key"), ("Todoist", "todoist.key"))]
    ready = [n for n, f in need if (CONF / f).exists()]
    miss = [f"{n} (config/{f})" for n, f in need if not (CONF / f).exists()]
    return ("Без ключей работает: " + ", ".join(n for n, ok in rows if ok) + ". Ключ уже есть: " + (", ".join(ready) or "нет") +
            ". Нужен ключ: " + ", ".join(miss) + ".")


def _g_cfg_check() -> str | None:
    if not (CONF / "google_oauth.json").exists() or not (CONF / "google_token.json").exists():
        return google_status()
    return None


@_safe
def drive_export(file_id: str, fmt: str = "pdf") -> str:
    need = _g_cfg_check()
    if need:
        return need
    import connectors
    mime = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "txt": "text/plain"}.get(fmt, "application/pdf")
    data = connectors._svc("drive", "v3").files().export(fileId=file_id, mimeType=mime).execute()
    out = HOME / "Documents" / "Altron"
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"gdoc_{file_id[:8]}.{fmt if fmt in ('pdf', 'docx', 'xlsx', 'txt') else 'pdf'}"
    dest.write_bytes(data)
    return f"Выгрузил документ: {dest}"


@_safe
def _drive_share_now(file_id: str, email: str) -> str:
    import connectors
    connectors._svc("drive", "v3").permissions().create(fileId=file_id, body={"type": "user", "role": "reader", "emailAddress": email},
                                                        sendNotificationEmail=True).execute()
    return f"Открыл доступ на чтение для {email}."


@_safe
def _drive_comment_now(file_id: str, text: str) -> str:
    import connectors
    connectors._svc("drive", "v3").comments().create(fileId=file_id, body={"content": text[:1500]}, fields="id").execute()
    return "Комментарий добавил."


# ---------- 605, 664, 725: звонки и чаты ----------
HOWTO = {
    "teams": "Положите адрес входящего вебхука Teams в config/teams.key (канал → ⋯ → Workflows → «Post to a channel when a webhook request is received»).",
    "zoom": "Для чата Zoom положите в config/zoom.json {\"url\": \"адрес входящего вебхука\", \"token\": \"verification token\"} "
            "(marketplace.zoom.us → Incoming Webhook). Для встреч: добавьте account_id, client_id, client_secret (Server-to-Server OAuth app).",
    "linear": "Положите API-ключ в config/linear.key (Linear → Settings → API → Personal API keys). Команда подтянется сама.",
}


@_safe
def teams_send(text: str) -> str:
    k = _conf("teams")
    url = k if isinstance(k, str) else (k or {}).get("url", "")
    if not url.startswith("https://"):
        return HOWTO["teams"]
    _http("POST", url, json={"text": text[:3000]})
    return "Отправил в Teams."


@_safe
def zoom_send(text: str) -> str:
    c = _conf("zoom")
    if not isinstance(c, dict) or not c.get("url"):
        return HOWTO["zoom"]
    _http("POST", c["url"] + "?format=message", json={"text": text[:3000]}, headers={"Authorization": c.get("token", "")})
    return "Отправил в чат Zoom."


@_safe
def _zoom_meeting_now(topic: str) -> str:
    c = _conf("zoom")
    if not isinstance(c, dict) or not all(c.get(k) for k in ("account_id", "client_id", "client_secret")):
        return HOWTO["zoom"]
    tok = _http("POST", "https://zoom.us/oauth/token", params={"grant_type": "account_credentials", "account_id": c["account_id"]},
                auth=(c["client_id"], c["client_secret"]))["access_token"]
    r = _http("POST", "https://api.zoom.us/v2/users/me/meetings", json={"topic": topic[:120], "type": 2}, headers={"Authorization": f"Bearer {tok}"})
    return f"Встреча Zoom создана: {r.get('join_url', '')}"


def send_chat(where: str, text: str, state: dict) -> str:
    import connectors
    fns = {"slack": connectors.slack_send, "discord": connectors.discord_send, "teams": teams_send, "zoom": zoom_send}
    files = {"slack": "slack", "discord": "discord", "teams": "teams", "zoom": "zoom"}
    if not _conf(files[where]):
        return connectors.HOWTO.get(where) or HOWTO[where]
    if _DRY():
        return f"[тест] отправил бы в {where}"
    return _ask(state, f"отправить в {where}: «{text[:70]}»", lambda: fns[where](text), f"chat:{where}:{text[:40]}")


# ---------- 886: Linear ----------
@_safe
def _linear(query: str, variables: dict | None = None) -> dict:
    k = _conf("linear")
    k = k if isinstance(k, str) else (k or {}).get("key", "")
    if not k:
        raise RuntimeError(HOWTO["linear"])
    return _http("POST", "https://api.linear.app/graphql", json={"query": query, "variables": variables or {}}, headers={"Authorization": k})


def linear_add(title: str) -> str:
    if not _conf("linear"):
        return HOWTO["linear"]
    r = _linear("query{teams(first:1){nodes{id name}}}")
    if not isinstance(r, dict):
        return str(r)
    team = (((r.get("data") or {}).get("teams") or {}).get("nodes") or [{}])[0].get("id")
    if not team:
        return "В Linear не нашёл команду."
    r = _linear("mutation($t:String!,$i:String!){issueCreate(input:{title:$t,teamId:$i}){success issue{identifier}}}", {"t": title[:200], "i": team})
    if not isinstance(r, dict):   # 21.12 hunt-a HA17: _safe вернул строку ошибки — раньше падало на .get у строки
        return str(r)
    ic = ((r.get("data") or {}).get("issueCreate") or {})
    ident = ic.get("issue") or {}
    if not ic.get("success") or not ident.get("identifier"):   # 21.12 hunt-a HA17: раньше «Создал задачу» и при отказе Linear
        err = "; ".join(str(e.get("message", e))[:80] for e in (r.get("errors") or [])[:2] if isinstance(e, dict))
        return "Linear задачу не создал" + (f": {err}" if err else "") + "."
    return f"Создал задачу в Linear {ident['identifier']}."


def linear_list() -> str:
    if not _conf("linear"):
        return HOWTO["linear"]
    r = _linear("query{issues(first:8,filter:{state:{type:{nin:[\"completed\",\"canceled\"]}}}){nodes{identifier title}}}")
    if not isinstance(r, dict):
        return str(r)
    if r.get("errors") and not r.get("data"):   # 21.12 hunt-a HA17: ошибка запроса — не «задач нет»
        return "Linear ответил ошибкой: " + str((r["errors"][0] or {}).get("message", ""))[:100]
    rows = ((r.get("data") or {}).get("issues") or {}).get("nodes") or []
    return ("В Linear: " + "; ".join(f"{x['identifier']} {x['title'][:50]}" for x in rows) + ".") if rows else "В Linear открытых задач нет."


# ---------- 2006: каскад поиска ----------
ENGINES = [("firecrawl", "firecrawl.key"), ("serply", "serply.key"), ("searchapi", "searchapi.key"), ("keenable", "keenable.key")]


def search_status() -> str:
    on = [n for n, f in ENGINES if (CONF / f).exists()]
    off = [f"{n} (config/{f})" for n, f in ENGINES if not (CONF / f).exists()]
    return ("Порядок поиска: " + " → ".join(on + ["бесплатный каскад Yandex/Yahoo/DuckDuckGo/Brave/Mojeek"]) +
            ". " + (f"Можно добавить ключи: {', '.join(off)}." if off else "Все платные движки подключены."))


def _engine(name: str, q: str, n: int) -> list[dict]:
    k = _conf(name)
    k = k if isinstance(k, str) else (k or {}).get("key", "")
    if not k:
        return []
    if name == "firecrawl":
        r = _http("POST", "https://api.firecrawl.dev/v1/search", json={"query": q, "limit": n}, headers={"Authorization": f"Bearer {k}"})
        return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": x.get("description", "")} for x in r.get("data", [])]
    if name == "serply":
        r = _http("GET", "https://api.serply.io/v1/search/q=" + q.replace(" ", "+"), headers={"X-Api-Key": k})
        return [{"title": x.get("title", ""), "url": x.get("link", ""), "snippet": x.get("description", "")} for x in r.get("results", [])]
    if name == "searchapi":
        r = _http("GET", "https://www.searchapi.io/api/v1/search", params={"engine": "google", "q": q, "api_key": k})
        return [{"title": x.get("title", ""), "url": x.get("link", ""), "snippet": x.get("snippet", "")} for x in r.get("organic_results", [])]
    return []


def search_cascade(q: str, n: int = 5) -> list[dict]:
    """Платные движки, у которых есть ключ, по порядку; пусто или ошибка -> следующий; в конце бесплатный altron.web_search."""
    for name, _f in ENGINES:
        try:
            res = _engine(name, q, n)
        except Exception as e:  # noqa: BLE001
            _log("search_engine_fail", engine=name, error=str(e)[:100])
            continue
        if res:
            return res[:n]
    import altron as A
    return A.web_search(q, n)


def cmd_search(q: str) -> str:
    if _DRY():
        return "[тест] поиск"
    res = search_cascade(q)
    if not res:
        return "Ничего не нашёл ни в одном движке."
    import security
    return security.wrap_external("\n".join(f"{r['title'][:70]} — {r['url']}" for r in res), "web", limit=1800)


# ---------- 424: исследуй компанию и отправь ----------
def _done_say(text: str) -> None:
    try:
        import altron as A
        A.STATE["_progress_said"] = False
        A.progress(text)
    except Exception:  # noqa: BLE001
        pass


def company_report(company: str, where: str, state: dict) -> str:
    import connectors
    if where == "slack" and not _conf("slack"):
        return connectors.HOWTO["slack"]

    def job():
        def work():
            try:
                import research
                body = research.research(f"компания {company}: чем занимается, продукты, цены, новости, репутация", 4)
                if where == "telegram":
                    import tg_bot
                    sent = tg_bot.push(f"Отчёт о компании {company}:\n{body}"[:3900])
                    why = "" if sent else "Telegram-бот не настроен"
                else:
                    res = str(connectors.slack_send(f"Отчёт о компании {company}:\n{body}"[:3500]))
                    sent, why = res.startswith("Отправил"), res[:120]
                _log("company_report", company=company, where=where, ok=sent)
                if not sent:   # 21.12 hunt-a HA18: раньше молча — хозяин ждал отчёт, который не придёт
                    _done_say(f"Отчёт о «{company}» не отправил в {where}: {why}.")
            except Exception as e:  # noqa: BLE001
                _log("company_report_error", error=str(e)[:150])
                _done_say(f"Отчёт о «{company}» не собрал: {str(e)[:100]}.")
        threading.Thread(target=work, daemon=True).start()
        return f"Начал исследовать «{company}», отчёт придёт в {where}, это несколько минут."
    if _DRY():
        return f"[тест] исследую {company} -> {where}"
    return _ask(state, f"исследовать компанию {company} и отправить отчёт в {where}", job, f"company:{company}:{where}", "medium")


# ---------- 849: единый ящик задач ----------
def collect_inbox(limit: int = 6) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []

    def part(name, fn):
        try:
            items.extend((name, x) for x in fn()[:limit])
        except Exception:  # noqa: BLE001
            pass
    part("напоминание", lambda: [f"{r['text']}" for r in sorted(__import__("skills")._load(), key=lambda r: r["at"])])
    part("по расписанию", lambda: [t.get("cmd", "") for t in __import__("tasks_sched").load()])
    part("цель", lambda: [f"{g['title']}: {next((s['text'] for s in g['steps'] if not s['done'] and not s.get('skipped')), 'все шаги готовы')}"
                          for g in __import__("goals").load() if g.get("status") == "active"])

    def plans_goals():
        import plans
        return [plans._goal_text(g) for g in plans._goals()]
    part("план", plans_goals)

    def todoist():
        import connectors
        if not _conf("todoist"):
            return []
        r = connectors.todoist_list(limit)
        return [x.strip() for x in r.split(":", 1)[-1].strip(" .").split(";") if x.strip()]
    part("todoist", todoist)
    if not _DRY():
        def flagged():
            import apple_pim
            out = apple_pim.osa('tell application "Mail" to set n to count of (messages of inbox whose flagged status is true)\nreturn n')
            return [f"писем с флажком: {out.strip()}"] if out.strip().isdigit() and int(out.strip()) else []
        part("почта", flagged)
    return items


def inbox_text() -> str:
    items = collect_inbox()
    if not items:
        return "Единый ящик пуст: напоминаний, задач и целей нет."
    return f"В едином ящике {len(items)}: " + "; ".join(f"[{s}] {x[:60]}" for s, x in items[:14]) + "."


# ---------- 1491: проверка цитаты ----------
def _norm(s: str) -> str:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"[«»\"'“”„‘’`]", "", s)
    return re.sub(r"[^\w]+", " ", s, flags=re.U).strip()


def quote_in_text(quote: str, text: str) -> tuple[str, float]:
    """('точно'|'почти'|'нет', доля совпадения). Сверка без регистра, кавычек и знаков."""
    q, t = _norm(quote), _norm(text)
    if not q:
        return "нет", 0.0
    if q in t:
        return "точно", 1.0
    import difflib
    qw, tw = q.split(), t.split()
    best, k = 0.0, len(qw)
    if k and len(tw) >= 1:
        for i in range(0, max(1, len(tw) - k + 1), max(1, k // 4)):
            best = max(best, difflib.SequenceMatcher(None, qw, tw[i:i + k + 2]).ratio())
    return ("почти" if best >= 0.85 else "нет"), round(best, 2)


def check_quote(quote: str, url: str) -> str:
    if _DRY():
        return "[тест] проверяю цитату"
    import security
    try:
        r = security.safe_get(url, timeout=15)
    except Exception as e:  # noqa: BLE001
        return f"Страницу не открыл: {str(e)[:80]}"
    html = r.text
    html = re.sub(r"<(script|style).*?</\1>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", html)
    v, score = quote_in_text(quote, text)
    return {"точно": "Цитата есть на странице дословно (без учёта регистра и знаков).",
            "почти": f"Цитата почти совпадает (сходство {score}): есть отличия в словах, проверьте оригинал.",
            "нет": f"Такой цитаты на странице нет (лучшее сходство {score})."}[v]


# ---------- 988: GLiNER ----------
def gliner_status() -> str:
    import importlib.util
    if importlib.util.find_spec("gliner"):
        return "GLiNER стоит: можно вытаскивать слоты (имя, сумма, дата) без шаблонов. Модель скачается при первом запуске."
    return "нужна установка: venv/bin/pip install gliner (модель urchade/gliner_multi скачается при первом запуске). Пока слоты берутся по шаблонам."


# ---------- команды ----------
def _t(text: str) -> str:
    return re.sub(r"^(альтрон|altron)[,.\s]+", "", (text or "").strip(), flags=re.I).strip()


RX = {
    "gstat": re.compile(r"^(?:подключи|настрой)\s+(?:google|гугл)\w*\s*$|^статус\s+(?:коннектор\w*|гугл\w*|google)\s*$|^как\s+подключить\s+(?:gmail|гмейл|почту\s+google|календарь\s+google|google|гугл\w*|гугл\s+диск|диск)\w*\s*$", re.I),
    "nokey": re.compile(r"^что\s+работает\s+без\s+ключей\s*$|^работа\s+без\s+ключей\s*$", re.I),
    "lmail": re.compile(r"^почта\s+без\s+ключей\s*$", re.I),
    "lcal": re.compile(r"^календарь\s+без\s+ключей\s*$", re.I),
    "ldrive": re.compile(r"^найди\s+в\s+папке\s+(?:гугл|google)\s*-?\s*диска?\s+(?P<q>.+)$", re.I),
    "gexp": re.compile(r"^экспортируй\s+(?:гугл|google)\s+документ\s+(?P<id>[\w-]{10,})\s+в\s+(?P<f>pdf|docx|xlsx|txt)\s*$", re.I),
    "gshare": re.compile(r"^поделись\s+(?:гугл|google)\s+документом\s+(?P<id>[\w-]{10,})\s+с\s+(?P<e>\S+@\S+)\s*$", re.I),
    "gcomm": re.compile(r"^прокомментируй\s+(?:гугл|google)\s+документ\s+(?P<id>[\w-]{10,})\s*[:\-—]\s*(?P<t>.+)$", re.I),
    "call": re.compile(r"^позвони\s+через\s+twilio\s+на\s+(?P<n>\+?\d[\d\s()-]{6,})\s+(?:и\s+)?(?:скажи|сообщи)\s+(?P<t>.+)$", re.I),
    "chat": re.compile(r"^отправь\s+в\s+(?P<w>slack|слак|discord|дискорд|teams|тимс|zoom|зум)\s*[:,\-—]\s*(?P<t>.+)$", re.I),
    "zmeet": re.compile(r"^создай\s+встречу\s+(?:в\s+)?zoom\s*(?P<t>.*)$", re.I),
    "ladd": re.compile(r"^добавь\s+задачу\s+в\s+linear\s*[:,\-—]?\s*(?P<t>.+)$", re.I),
    "llist": re.compile(r"^(?:задачи|мои задачи в)\s+linear\s*$", re.I),
    "sstat": re.compile(r"^какие\s+поисков\w+\s+движк\w+\s*$|^порядок\s+поиска\s*$", re.I),
    "scasc": re.compile(r"^поиск\s+каскадом\s+(?P<q>.+)$", re.I),
    "comp": re.compile(r"^исследуй\s+компанию\s+(?P<c>.+?)\s+и\s+(?:отправь|пришли|перешли)\s+(?:отчёт\s+|отчет\s+)?(?:в|на)\s+(?P<w>telegram|телеграм\w*|тг|slack|слак)\s*$", re.I),
    "inbox": re.compile(r"^(?:единый\s+ящик\s+задач|все\s+мои\s+задачи|общий\s+список\s+задач)\s*$", re.I),
    "quote": re.compile(r"^проверь\s+цитату\s+[«\"](?P<q>.+?)[»\"]\s+(?:на|по)\s+(?P<u>https?://\S+)\s*$", re.I),
    "gliner": re.compile(r"^(?:статус|проверь)\s+gliner\s*$", re.I),
}


def command(text: str, state: dict) -> str | None:
    t = _t(text)
    for key, rx in RX.items():
        m = rx.match(t)
        if not m:
            continue
        g = m.groupdict()
        if key == "gstat":
            return google_status()
        if key == "nokey":
            return nokey_report()
        if key == "lmail":
            if _DRY():
                return "[тест]"
            import apple_pim
            return apple_pim.mail_new()
        if key == "lcal":
            if _DRY():
                return "[тест]"
            import apple_pim
            import datetime as dt
            return apple_pim.agenda(dt.date.today())
        if key == "ldrive":
            return local_drive_search(g["q"].strip())
        if key == "gexp":
            return "[тест]" if _DRY() else drive_export(g["id"], g["f"].lower())
        if key in ("gshare", "gcomm"):
            need = _g_cfg_check()
            if need:
                return need
            if _DRY():
                return "[тест]"
            if key == "gshare":
                return _ask(state, f"открыть доступ к документу {g['id'][:8]}… для {g['e']}", lambda: _drive_share_now(g["id"], g["e"]), f"gshare:{g['id']}:{g['e']}")
            return _ask(state, f"добавить комментарий к документу {g['id'][:8]}…: «{g['t'][:50]}»", lambda: _drive_comment_now(g["id"], g["t"]), f"gcomm:{g['id']}:{g['t'][:20]}")
        if key == "call":
            import connectors
            if _DRY():
                return "[тест]" if connectors._read_conf("twilio") else connectors.HOWTO["twilio"]
            return connectors.twilio_call(re.sub(r"[\s()-]", "", g["n"]), g["t"].strip(), state)
        if key == "chat":
            w = {"слак": "slack", "дискорд": "discord", "тимс": "teams", "зум": "zoom"}.get(g["w"].lower(), g["w"].lower())
            return send_chat(w, g["t"].strip(), state)
        if key == "zmeet":
            c = _conf("zoom")
            if not isinstance(c, dict) or not c.get("account_id"):
                return HOWTO["zoom"]
            topic = g["t"].strip() or "Встреча"
            return "[тест]" if _DRY() else _ask(state, f"создать встречу Zoom «{topic[:50]}»", lambda: _zoom_meeting_now(topic), f"zmeet:{topic[:30]}", "medium")
        if key == "ladd":
            if not _conf("linear"):
                return HOWTO["linear"]
            return "[тест]" if _DRY() else _ask(state, f"создать задачу в Linear «{g['t'][:60]}»", lambda: linear_add(g["t"]), f"linear:{g['t'][:30]}", "medium")
        if key == "llist":
            return HOWTO["linear"] if not _conf("linear") else ("[тест]" if _DRY() else linear_list())
        if key == "sstat":
            return search_status()
        if key == "scasc":
            return cmd_search(g["q"])
        if key == "comp":
            w = "telegram" if g["w"].lower().startswith(("tel", "тел", "тг")) else "slack"
            return company_report(g["c"].strip(), w, state)
        if key == "inbox":
            return inbox_text()
        if key == "quote":
            return check_quote(g["q"], g["u"])
        if key == "gliner":
            return gliner_status()
    return None


def selftest() -> bool:
    os.environ["ALTRON_SELFTEST"] = "1"
    ok = True
    ok &= command("привет как дела", {}) is None
    ok &= "google_oauth.json" in (command("подключи гугл", {}) or "") or "подключён" in (command("подключи гугл", {}) or "")
    ok &= (command("что работает без ключей", {}) or "").startswith("Без ключей")
    ok &= quote_in_text("Мы «открыли» магазин", "Вчера мы открыли магазин в Ташкенте.")[0] == "точно"
    ok &= quote_in_text("мы открыли большой магазин на улице", "Вчера мы открыли магазин в Ташкенте")[0] in ("почти", "нет")
    ok &= quote_in_text("совсем другое предложение тут", "Вчера мы открыли магазин")[0] == "нет"
    ok &= "порядок поиска" in search_status().lower()
    ok &= gliner_status().startswith(("нужна установка", "GLiNER стоит"))
    ok &= (command("добавь задачу в linear: проверить цены", {}) or "").startswith(("Положите", "[тест]"))
    ok &= (command("отправь в teams: привет", {}) or "").startswith(("Положите", "[тест]"))
    ok &= command("проверь цитату «abc def» на https://example.com", {}) == "[тест] проверяю цитату"
    ok &= command("единый ящик задач", {}) is not None
    ok &= command("исследуй компанию Samsung и отправь в telegram", {}).startswith("[тест]")
    return bool(ok)

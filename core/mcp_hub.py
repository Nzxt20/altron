"""MCP-хаб Альтрона (03.12.2026): CLI для разработки/CI, каталог известных серверов, виртуальные серверы из OpenAPI и
сайтов, единый шлюз (белый список + лог + лимит), оценка удобства сервера, события MCP.

CLI (без Альтрона и без запуска чего-либо сверх указанного сервера):
  venv/bin/python core/mcp_hub.py list
  venv/bin/python core/mcp_hub.py test <сервер> [--any] [--json]     # запуск, initialize, tools/list, оценка; код 0/1 для CI
  venv/bin/python core/mcp_hub.py tools <сервер> [--any]
  venv/bin/python core/mcp_hub.py call <сервер> <инструмент> '<json>' [--any] [--yes]   # не-чтение — только с --yes
  venv/bin/python core/mcp_hub.py catalog [категория|--lang python|--cloud local|--os macos]
  venv/bin/python core/mcp_hub.py score <сервер> [--any]
  venv/bin/python core/mcp_hub.py gateway                              # один stdio MCP-сервер со всеми разрешёнными серверами
--any — взять запись из mcp_servers.yaml даже если enabled: false (команда берётся только из файла).

Виртуальные серверы (в config/mcp_servers.yaml):  {virtual: openapi, spec: <путь|https-ссылка на openapi.json>, base_url: ...}
                                                  {virtual: site, spec: <https-страница>}   — формы и ссылки страницы как инструменты.
GET-инструменты называются get_/search_ (чтение, без «да»); остальные — post_/submit_… (всегда через guard.ask).
Шлюз: mcp_servers.yaml → gateway: {allow: [сервер, …], rate_per_min: 30, allow_write: false}. Лог: logs/mcp_gateway.log.
События: config/mcp_events.yaml → rules: [{server: x, event: "tool:имя" | "notifications/…", run: "фраза"}]; плюс events.emit("mcp.<сервер>.<вид>").
"""
from __future__ import annotations

import datetime as dt
import html.parser
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
CATALOG = ROOT / "config" / "mcp_catalog.yaml"
EVENTS_CONF = ROOT / "config" / "mcp_events.yaml"
GW_LOG = ROOT / "logs" / "mcp_gateway.log"
HTTP = None          # подмена HTTP в тестах: fn(method, url, params, body) -> text
_lock = threading.RLock()
_V: dict[str, dict] = {}      # кэш виртуальных серверов
_gw_calls: dict[str, list[float]] = {}

CATS = {"файл": "files", "баз": "databases", "бд": "databases", "данн": "databases", "веб": "web", "интернет": "web",
        "сайт": "web", "поиск": "web", "заметк": "notes", "памят": "notes", "чат": "chat", "мессенджер": "chat",
        "облак": "cloud", "разработк": "dev", "код": "dev", "автоматизац": "automation", "платеж": "payments",
        "карт": "maps", "систем": "system", "медиа": "media", "утилит": "utils", "инструмент": "utils"}


def _yaml():
    import yaml
    return yaml


def _read_yaml(p: Path) -> dict:
    try:
        return _yaml().safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def _atomic(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(p)


def _log(kind: str, **kw) -> None:
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


# ======================================================================
# Каталог (476, 669, 857)
# ======================================================================
def catalog_rows(category: str | None = None, lang: str | None = None, cloud: str | None = None,
                 os_: str | None = None, query: str | None = None) -> list[dict]:
    rows = []
    for name, c in (_read_yaml(CATALOG).get("servers") or {}).items():
        if not isinstance(c, dict):
            continue
        if category and c.get("category") != category:
            continue
        if lang and c.get("lang") != lang:
            continue
        if cloud and not ((cloud == "local" and c.get("cloud") == "local") or (cloud != "local" and c.get("cloud") == cloud)):
            continue
        if os_ and c.get("os") not in ("any", os_):
            continue
        if query and query not in (name + " " + str(c.get("description", ""))).lower():
            continue
        rows.append({"name": name, **c})
    return rows


def categories() -> dict[str, int]:
    out: dict[str, int] = {}
    for r in catalog_rows():
        out[r.get("category", "?")] = out.get(r.get("category", "?"), 0) + 1
    return out


def catalog_text(**flt) -> str:
    rows = catalog_rows(**flt)
    if not rows:
        return "В каталоге по такому фильтру пусто. Категории: " + ", ".join(f"{k} ({v})" for k, v in categories().items()) + "."
    head = "Каталог MCP (все выключены" + (f", найдено {len(rows)}" if flt else "") + "):\n"
    lines = [f"• {r['name']} [{r.get('category')}, {r.get('lang')}, {r.get('cloud')}] — {r.get('description', '')}"
             + (f" (нужен ключ {r['key']})" if r.get("key") else "") for r in rows[:25]]
    tail = "\nВключить: «включи mcp сервер <имя>»." + (f" Ещё {len(rows) - 25} — сузьте фильтр." if len(rows) > 25 else "")
    return head + "\n".join(lines) + tail


def parse_filters(rest: str) -> dict:
    flt: dict = {}
    low = rest.lower()
    for ru, en in CATS.items():
        if re.search(rf"\b{ru}\w*", low):
            flt["category"] = en
            break
    for en in set(CATS.values()):
        if re.search(rf"\b{en}\b", low):
            flt["category"] = en
    if re.search(r"\b(python|питон\w*)\b", low):
        flt["lang"] = "python"
    elif re.search(r"\b(node|нод\w*|javascript|js)\b", low):
        flt["lang"] = "node"
    if re.search(r"\b(macos|мак|маке|mac)\b", low):
        flt["os_"] = "macos"
    if re.search(r"без облака|локальн\w+|local", low):
        flt["cloud"] = "local"
    else:
        m = re.search(r"\b(aws|google|гугл\w*|github|slack|notion|cloudflare|stripe|supabase|kubernetes)\b", low)
        if m:
            flt["cloud"] = {"гугл": "google"}.get(m.group(1)[:4], m.group(1)) if m.group(1).startswith("гугл") else m.group(1)
    return flt


def _append_server(text: str, name: str, block: str) -> str:
    """Блок — внутрь раздела servers (hunt-c HC7: было в конец файла → попадал под gateway:, а «servers:  # …» давал второй
    ключ servers и прежние серверы терялись)."""
    text = re.sub(r"^servers:[ \t]*\{\s*\}[ \t]*$", "servers:", text, flags=re.M)
    m = re.search(r"^servers:[ \t]*(?:#.*)?$", text, re.M)
    if not m:
        return text.rstrip("\n") + "\nservers:\n" + block
    nxt = re.search(r"^(?=[^\s#])", text[m.end() + 1:], re.M)
    if not nxt:
        return text.rstrip("\n") + "\n" + block
    pos = m.end() + 1 + nxt.start()
    return text[:pos].rstrip("\n") + "\n" + block + text[pos:]


def enable(name: str, state: dict) -> str:
    """Записать сервер из каталога в mcp_servers.yaml — только после «да»."""
    import guard
    import mcp_client
    row = next((r for r in catalog_rows() if r["name"] == name), None)
    if not row:
        return f"В каталоге нет «{name}». Скажите «каталог mcp»."
    if name in (_read_yaml(mcp_client.CONF).get("servers") or {}):
        return f"«{name}» уже записан в config/mcp_servers.yaml."
    need_key = bool(row.get("key"))

    def go() -> str:
        J = json.dumps
        lines = [f"  {name}:", f"    enabled: {'false' if need_key else 'true'}"]
        lines.append(f"    url: {row['url']}" if row.get("url") else f"    command: {J(row['command'], ensure_ascii=False)}")
        if need_key:
            lines.append(f"    env: {{{row['key']}: \"ВСТАВЬТЕ_КЛЮЧ\"}}")
        old = mcp_client.CONF.read_text(encoding="utf-8") if mcp_client.CONF.exists() else "servers:\n"
        bak = ROOT / "cache" / "bak-jarvis-1203" / "mcp_servers.yaml"
        if not bak.exists() and mcp_client.CONF.exists() and mcp_client.CONF == ROOT / "config" / "mcp_servers.yaml":
            _atomic(bak, old)
        _atomic(mcp_client.CONF, _append_server(old, name, "\n".join(lines) + "\n"))
        return (f"Записал «{name}» в config/mcp_servers.yaml. " + (f"Нужен ключ {row['key']}: впишите в env и поставьте enabled: true."
                if need_key else "Заработает после перезапуска Альтрона.") + " Команда запустится как есть: " +
                (row.get("url") or " ".join(row["command"])))
    if os.environ.get("ALTRON_SELFTEST") and state.get("_hub_direct"):
        return go()
    return guard.ask(state, f"включить MCP-сервер {name} ({row.get('description', '')[:50]})", go, key=f"mcp_enable:{name}", risk="high")


# ======================================================================
# Оценка удобства (745)
# ======================================================================
def lint_tool(t: dict) -> tuple[int, list[str]]:
    iss, sc = [], 0
    name, desc, sch = str(t.get("name", "")), str(t.get("description") or ""), t.get("inputSchema") or {}
    if re.match(r"^[a-z][a-z0-9]*([_-][a-z0-9]+)*$", name):
        sc += 15
    else:
        iss.append("имя не в snake_case/kebab-case")
    if len(name) <= 40:
        sc += 5
    else:
        iss.append("имя длиннее 40 знаков")
    if desc:
        sc += 20
        if 30 <= len(desc) <= 400:
            sc += 15
        else:
            iss.append("описание " + ("короче 30" if len(desc) < 30 else "длиннее 400") + " знаков")
        if desc.strip().lower() == name.lower().replace("_", " "):
            sc -= 10
            iss.append("описание повторяет имя")
    else:
        iss.append("нет описания")
    props = sch.get("properties") or {}
    if sch.get("type") == "object":
        sc += 10
    else:
        iss.append("схема входа не object")
    if props:
        undesc = [k for k, v in props.items() if not (isinstance(v, dict) and v.get("description"))]
        sc += 20 if not undesc else int(20 * (1 - len(undesc) / len(props)))
        if undesc:
            iss.append("нет описания у аргументов: " + ", ".join(undesc[:4]))
        typed = all(isinstance(v, dict) and (v.get("type") or v.get("enum") or v.get("anyOf")) for v in props.values())
        sc += 10 if typed else 0
        if not typed:
            iss.append("у аргументов нет типов")
        if sch.get("required") is not None:
            sc += 5
        else:
            iss.append("не указаны required")
    else:
        sc += 20
    return max(0, min(100, sc)), iss


def score_server(tools: list[dict]) -> tuple[int, list[str]]:
    if not tools:
        return 0, ["инструментов нет"]
    rows = [(lint_tool(t), t.get("name", "?")) for t in tools]
    avg = round(sum(r[0][0] for r in rows) / len(rows))
    worst = sorted(rows, key=lambda r: r[0][0])[:3]
    msgs = [f"{n}: {r[0]} — {'; '.join(r[1]) or 'ок'}" for r, n in worst if r[0] < 90]
    if len(tools) > 40:
        msgs.append(f"инструментов {len(tools)} — модели трудно выбирать, лучше до 40")
        avg = max(0, avg - 5)
    return avg, msgs


# ======================================================================
# Виртуальные серверы: OpenAPI и сайт (528, 438)
# ======================================================================
def _san(s: str, n: int = 40) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:n] or "op"


def _ref(spec: dict, node):
    for _ in range(4):
        if isinstance(node, dict) and "$ref" in node and str(node["$ref"]).startswith("#/"):
            cur = spec
            for part in node["$ref"][2:].split("/"):
                cur = cur.get(part, {}) if isinstance(cur, dict) else {}
            node = cur
        else:
            break
    return node


def openapi_tools(spec: dict, limit: int = 60) -> tuple[list[dict], dict]:
    """→ (инструменты MCP, {имя: {method, path, query, path_params, body}})"""
    tools, ops = [], {}
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method in ("get", "post", "put", "patch", "delete"):
            op = item.get(method)
            if not isinstance(op, dict) or len(tools) >= limit:
                continue
            name = f"{method}_{_san(op.get('operationId') or path.replace('{', '').replace('}', ''), 34)}"
            if name in ops:
                name = name[:34] + f"_{len(tools)}"
            props, req, q, pp, body = {}, [], [], [], []
            for p in (item.get("parameters") or []) + (op.get("parameters") or []):
                p = _ref(spec, p)
                if not isinstance(p, dict) or not p.get("name"):
                    continue
                sch = _ref(spec, p.get("schema") or {})
                props[p["name"]] = {"type": sch.get("type", "string") if isinstance(sch, dict) else "string",
                                    "description": str(p.get("description") or f"параметр {p['name']}")[:200]}
                if isinstance(sch, dict) and sch.get("enum"):
                    props[p["name"]]["enum"] = sch["enum"][:30]
                (pp if p.get("in") == "path" else q).append(p["name"])
                if p.get("required") or p.get("in") == "path":
                    req.append(p["name"])
            rb = _ref(spec, op.get("requestBody") or {})
            js = ((rb.get("content") or {}).get("application/json") or {}).get("schema") if isinstance(rb, dict) else None
            js = _ref(spec, js or {})
            for k, v in ((js.get("properties") or {}) if isinstance(js, dict) else {}).items():
                v = _ref(spec, v)
                props[k] = {"type": v.get("type", "string") if isinstance(v, dict) else "string",
                            "description": str((v.get("description") if isinstance(v, dict) else "") or f"поле {k}")[:200]}
                body.append(k)
            if isinstance(js, dict):
                req += [r for r in js.get("required", []) if r in props]
            desc = str(op.get("summary") or op.get("description") or f"{method.upper()} {path}")[:300]
            tools.append({"name": name, "description": f"{desc} ({method.upper()} {path})",
                          "inputSchema": {"type": "object", "properties": props, "required": sorted(set(req))}})
            ops[name] = {"method": method, "path": path, "query": q, "path_params": pp, "body": body}
    return tools, ops


class _Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms: list[dict] = []
        self.links: list[dict] = []
        self.title = ""
        self._form = None
        self._a = None
        self._t = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._t = True
        elif tag == "form":
            self._form = {"action": a.get("action") or "", "method": (a.get("method") or "get").lower(), "fields": []}
            self.forms.append(self._form)
        elif tag in ("input", "textarea", "select") and self._form is not None and a.get("name"):
            if a.get("type") not in ("submit", "button", "image", "reset", "hidden", "password", "file"):
                self._form["fields"].append({"name": a["name"], "type": a.get("type") or "text",
                                             "label": a.get("placeholder") or a.get("aria-label") or a["name"]})
        elif tag == "a" and a.get("href") and not a["href"].startswith(("#", "javascript:", "mailto:")):
            self._a = {"href": a["href"], "text": ""}
            self.links.append(self._a)

    def handle_endtag(self, tag):
        if tag == "form":
            self._form = None
        elif tag == "a":
            self._a = None
        elif tag == "title":
            self._t = False

    def handle_data(self, data):
        if self._t:
            self.title += data
        if self._a is not None:
            self._a["text"] += data.strip() + " "


def site_tools(html_text: str, base: str) -> tuple[list[dict], dict]:
    p = _Page()
    p.feed(html_text)
    tools = [{"name": "get_page", "description": f"Прочитать текст страницы {base} ({p.title.strip()[:80]})",
              "inputSchema": {"type": "object", "properties": {}, "required": []}}]
    ops: dict = {"get_page": {"kind": "page", "url": base}}
    links = []
    for l in p.links:
        u = urljoin(base, l["href"])
        if urlparse(u).netloc == urlparse(base).netloc and u not in [x["url"] for x in links] and len(links) < 30:
            links.append({"url": u, "text": l["text"].strip()[:60] or u})
    if links:
        tools.append({"name": "get_link", "description": "Открыть и прочитать ссылку страницы: " + "; ".join(
            f"{i}={x['text']}" for i, x in enumerate(links[:15])),
            "inputSchema": {"type": "object", "properties": {"index": {"type": "integer", "description": "номер ссылки из описания"}},
                            "required": ["index"]}})
        ops["get_link"] = {"kind": "link", "links": links}
    for i, f in enumerate(p.forms[:10]):
        if not f["fields"]:
            continue
        get = f["method"] != "post"
        name = f"{'search' if get else 'submit'}_form_{i}"
        tools.append({"name": name, "description": f"{'Отправить поиск' if get else 'Отправить форму'} {urljoin(base, f['action'])}",
                      "inputSchema": {"type": "object", "properties": {x["name"]: {"type": "string", "description": x["label"][:80]}
                                                                          for x in f["fields"]}, "required": []}})
        ops[name] = {"kind": "form", "method": "get" if get else "post", "url": urljoin(base, f["action"]),
                     "fields": [x["name"] for x in f["fields"]]}
    return tools, ops


def _http(method: str, url: str, params: dict | None, body: dict | None, headers: dict | None = None) -> str:
    if HTTP:
        return HTTP(method, url, params, body)
    import httpx
    import security
    if method == "get":
        r = security.safe_get(url, params=params or None, headers=headers or None)
    else:
        ok, why = security.safe_url(url)
        if not ok:
            raise ValueError(f"Не открываю эту ссылку: {why}")
        r = httpx.request(method.upper(), url, params=params or None, json=body if body else None, headers=headers or None,
                          timeout=15, follow_redirects=False)
    return r.text[:20000]


def _load_virtual(name: str, cfg: dict) -> dict:
    with _lock:
        if name in _V:
            return _V[name]
        spec = str(cfg["spec"])
        if cfg.get("virtual") == "openapi":
            if re.match(r"^https?://", spec):
                txt = _http("get", spec, None, None)
            else:
                p = Path(spec).expanduser()
                if p.suffix not in (".json", ".yaml", ".yml") or not p.is_file():
                    raise ValueError("spec: нужен .json/.yaml файл или https-ссылка")
                txt = p.read_text(encoding="utf-8")
            d = json.loads(txt) if txt.lstrip().startswith("{") else _yaml().safe_load(txt)
            base = cfg.get("base_url") or ((d.get("servers") or [{}])[0].get("url") if isinstance(d, dict) else "") or ""
            tools, ops = openapi_tools(d)
            _V[name] = {"tools": tools, "ops": ops, "base": str(base).rstrip("/"), "kind": "openapi"}
        else:
            tools, ops = site_tools(_http("get", spec, None, None), spec)
            _V[name] = {"tools": tools, "ops": ops, "base": spec, "kind": "site"}
        return _V[name]


def virtual_request(name: str, cfg: dict, method: str, params: dict) -> dict:
    """Вызывается из mcp_client.request для виртуальных серверов."""
    if method in ("initialize",):
        return {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": name, "version": "1"}}
    v = _load_virtual(name, cfg)
    if method == "tools/list":
        return {"tools": v["tools"]}
    if method == "tools/call":
        return {"content": [{"type": "text", "text": _virtual_call(v, cfg, params.get("name", ""), params.get("arguments") or {})}]}
    raise RuntimeError(f"метод {method} не поддерживается")


def _virtual_call(v: dict, cfg: dict, tool: str, a: dict) -> str:
    op = v["ops"].get(tool)
    if not op:
        raise RuntimeError(f"нет инструмента {tool}")
    hdr = {str(k): str(x) for k, x in (cfg.get("headers") or {}).items()}
    if v["kind"] == "openapi":
        path = op["path"]
        for k in op["path_params"]:
            path = path.replace("{" + k + "}", str(a.get(k, "")).replace("/", "%2F"))
        q = {k: a[k] for k in op["query"] if k in a}
        body = {k: a[k] for k in op["body"] if k in a}
        return _http(op["method"], v["base"] + path, q, body, hdr)
    if op["kind"] == "page":
        import web_plus
        return web_plus.page_text(_http("get", op["url"], None, None, hdr))[:6000]
    if op["kind"] == "link":
        i = int(a.get("index", -1))
        if not 0 <= i < len(op["links"]):
            raise RuntimeError("нет такой ссылки")
        import web_plus
        return web_plus.page_text(_http("get", op["links"][i]["url"], None, None, hdr))[:6000]
    data = {k: str(a[k]) for k in op["fields"] if k in a}
    import web_plus
    return web_plus.page_text(_http(op["method"], op["url"], data if op["method"] == "get" else None,
                                    data if op["method"] == "post" else None, hdr))[:6000]


def add_virtual(kind: str, spec: str, name: str | None, state: dict) -> str:
    """«преврати api … в mcp» — запись в mcp_servers.yaml после «да»."""
    import guard
    import mcp_client
    host = urlparse(spec).netloc or Path(spec).stem
    name = re.sub(r"[^a-z0-9-]", "-", (name or host).lower()).strip("-")[:30] or "virt"
    if name in (_read_yaml(mcp_client.CONF).get("servers") or {}):
        return f"Сервер «{name}» уже есть."

    def go() -> str:
        old = mcp_client.CONF.read_text(encoding="utf-8") if mcp_client.CONF.exists() else "servers:\n"
        blk = f"  {name}:\n    enabled: true\n    virtual: {kind}\n    spec: {json.dumps(spec)}\n"
        _atomic(mcp_client.CONF, _append_server(old, name, blk))
        return (f"Готово: сервер «{name}» ({'API' if kind == 'openapi' else 'сайт'}) записан. Чтение работает сразу после "
                "перезапуска, изменяющие вызовы будут спрашивать «да».")
    return guard.ask(state, f"превратить {'API' if kind == 'openapi' else 'сайт'} {spec[:60]} в MCP-сервер «{name}»", go,
                     key=f"mcp_virtual:{name}", risk="high")


# ======================================================================
# Шлюз (629)
# ======================================================================
def gw_conf() -> dict:
    import mcp_client
    g = _read_yaml(mcp_client.CONF).get("gateway") or {}
    return g if isinstance(g, dict) else {}


def gw_allowed() -> list[str]:
    import mcp_client
    allow = gw_conf().get("allow")
    names = list(mcp_client.servers())
    return [n for n in names if not isinstance(allow, list) or n in allow]


def gw_tools() -> list[dict]:
    import mcp_client
    out = []
    for s in gw_allowed():
        for t in mcp_client.tools_of(s):
            out.append({**t, "name": f"{s}__{t['name']}"[:64], "description": f"[{s}] {t.get('description') or t['name']}"[:400]})
    return out


def _gw_log(**kw) -> None:
    try:
        GW_LOG.parent.mkdir(parents=True, exist_ok=True)
        with GW_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": dt.datetime.now().isoformat(timespec="seconds"), **kw}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def gw_call(full: str, args: dict) -> str:
    import mcp_client
    if "__" not in full:
        return "имя инструмента: <сервер>__<инструмент>"
    srv, tool = full.split("__", 1)
    if srv not in gw_allowed():
        _gw_log(server=srv, tool=tool, result="denied")
        return f"сервер {srv} не в белом списке шлюза"
    now = time.time()
    lim = int(gw_conf().get("rate_per_min") or 30)
    calls = _gw_calls.setdefault(srv, [])
    calls[:] = [t for t in calls if now - t < 60]
    if len(calls) >= lim:
        _gw_log(server=srv, tool=tool, result="rate")
        return f"лимит шлюза: {lim} вызовов в минуту на сервер"
    calls.append(now)
    full_name = f"mcp__{srv}__{tool}"
    if not mcp_client.read_only(full_name) and not gw_conf().get("allow_write"):
        _gw_log(server=srv, tool=tool, result="write-denied")
        return "через шлюз разрешено только чтение (allow_write: false)"
    try:
        out = mcp_client.call(full_name, args or {})
        _gw_log(server=srv, tool=tool, args=json.dumps(args or {}, ensure_ascii=False)[:200], result="ok")
        return out
    except Exception as e:  # noqa: BLE001
        _gw_log(server=srv, tool=tool, result="error", error=str(e)[:120])
        return f"ошибка: {str(e)[:200]}"


def gw_handle(req: dict) -> dict | None:
    mid, method = req.get("id"), req.get("method", "")
    if mid is None:
        return None
    try:
        if method == "initialize":
            res = {"protocolVersion": (req.get("params") or {}).get("protocolVersion", "2024-11-05"),
                   "capabilities": {"tools": {}}, "serverInfo": {"name": "altron-gateway", "version": "1"}}
        elif method == "tools/list":
            res = {"tools": gw_tools()}
        elif method == "tools/call":
            p = req.get("params") or {}
            res = {"content": [{"type": "text", "text": gw_call(p.get("name", ""), p.get("arguments") or {})}]}
        elif method == "ping":
            res = {}
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": res}
    except Exception as e:  # noqa: BLE001
        return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": f"ошибка: {e}"}], "isError": True}}


def serve_gateway() -> None:
    for line in sys.stdin:
        if line.strip():
            try:
                out = gw_handle(json.loads(line))
            except ValueError:
                out = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
            if out:
                sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
                sys.stdout.flush()


# ======================================================================
# События MCP (643)
# ======================================================================
def fire(server: str, kind: str, data: dict | None = None) -> int:
    """Событие сервера (уведомление или вызов инструмента) → events.emit + правила config/mcp_events.yaml."""
    n = 0
    try:
        import events
        if hasattr(events, "emit"):
            n += events.emit(f"mcp.{server}.{kind}", server=server, kind=kind, data=data or {})
    except Exception:  # noqa: BLE001
        pass
    for r in (_read_yaml(EVENTS_CONF).get("rules") or []):
        if isinstance(r, dict) and r.get("server") in (server, "*") and r.get("event") == kind and isinstance(r.get("run"), str):
            if os.environ.get("ALTRON_SELFTEST"):
                n += 1
                continue

            def go(ph=r["run"]):
                try:
                    import altron as A
                    A.handle(ph)      # опасное внутри само спросит через guard
                except Exception as e:  # noqa: BLE001
                    _log("mcp_event_error", error=str(e)[:150])
            threading.Thread(target=go, daemon=True, name="mcp-event").start()
            n += 1
    return n


# ======================================================================
# CLI (450, 835)
# ======================================================================
def _cfg_for(name: str, any_: bool) -> dict | None:
    import mcp_client
    if any_:
        c = (_read_yaml(mcp_client.CONF).get("servers") or {}).get(name)
        return c if isinstance(c, dict) and (c.get("command") or c.get("url") or c.get("virtual")) else None
    return mcp_client.servers().get(name)


def cli_tools(name: str, any_: bool = False) -> list[dict]:
    import mcp_client
    cfg = _cfg_for(name, any_)
    if not cfg:
        raise SystemExit(f"нет сервера «{name}» (или он выключен: добавьте --any)")
    mcp_client.request(name, cfg, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                                    "clientInfo": {"name": "altron-cli", "version": "1"}}, 30) \
        if cfg.get("virtual") else None
    res = mcp_client.request(name, cfg, "tools/list", {}, 30)
    return [t for t in res.get("tools", []) if isinstance(t, dict) and t.get("name")]


def cli(argv: list[str]) -> int:
    import mcp_client
    flags = {a for a in argv if a.startswith("--")}
    args = [a for a in argv if not a.startswith("--")]
    any_ = "--any" in flags
    if not args:
        print(__doc__)
        return 2
    cmd = args[0]
    if cmd == "list":
        data = (_read_yaml(mcp_client.CONF).get("servers") or {})
        for n, c in data.items():
            kind = "виртуальный" if c.get("virtual") else ("http" if c.get("url") else "stdio")
            print(f"{n}\t{'вкл' if c.get('enabled', True) else 'выкл'}\t{kind}\t{c.get('url') or c.get('spec') or ' '.join(c.get('command') or [])}")
        return 0
    if cmd == "catalog":
        flt = parse_filters(" ".join(args[1:]) + " " + " ".join(f.lstrip("-").replace("=", " ") for f in flags))
        if "--lang" in argv:
            flt["lang"] = argv[argv.index("--lang") + 1]
        if "--cloud" in argv:
            flt["cloud"] = argv[argv.index("--cloud") + 1]
        if "--os" in argv:
            flt["os_"] = argv[argv.index("--os") + 1]
        print(catalog_text(**flt))
        return 0
    if len(args) < 2:
        print("нужно имя сервера")
        return 2
    name = args[1]
    t0 = time.time()
    try:
        tl = cli_tools(name, any_)
    except SystemExit as e:
        print(e)
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"FAIL {name}: {type(e).__name__}: {str(e)[:200]}")
        return 1
    finally:
        pass
    if cmd == "tools":
        for t in tl:
            print(f"{t['name']}\t{str(t.get('description') or '')[:100]}")
        return 0
    if cmd in ("test", "score"):
        sc, msgs = score_server(tl)
        if "--json" in flags:
            print(json.dumps({"server": name, "ok": bool(tl), "tools": len(tl), "score": sc, "issues": msgs, "sec": round(time.time() - t0, 1)},
                             ensure_ascii=False))
        else:
            print(f"{'OK' if tl else 'FAIL'} {name}: инструментов {len(tl)}, удобство {sc}/100, {time.time() - t0:.1f} с")
            for m in msgs:
                print("  -", m)
        return 0 if tl else 1
    if cmd == "call":
        if len(args) < 3:
            print("нужно: call <сервер> <инструмент> '<json>'")
            return 2
        tool = args[2]
        try:
            a = json.loads(args[3]) if len(args) > 3 else {}
        except ValueError:
            print("аргументы — не JSON")
            return 2
        if not mcp_client.READISH.match(tool) and tool not in ((_cfg_for(name, any_) or {}).get("read_only") or []) and "--yes" not in flags:
            print("инструмент не из чтения: повторите с --yes (вы сами за него отвечаете)")
            return 3
        res = mcp_client.request(name, _cfg_for(name, any_), "tools/call", {"name": tool, "arguments": a}, 60)
        print("\n".join(c.get("text", "") for c in res.get("content", []) if isinstance(c, dict)) or json.dumps(res, ensure_ascii=False)[:2000])
        return 1 if res.get("isError") else 0
    print(__doc__)
    return 2


# ======================================================================
# Команды хозяина
# ======================================================================
def command(text: str, state: dict) -> str | None:
    t = (text or "").strip().lower().rstrip(".!?")
    m = re.match(r"^каталог mcp(?: серверов| серверы)?(?: по категории| для| на| по)?\s*(.*)$", t)
    if m:
        return catalog_text(**parse_filters(m.group(1)))
    m = re.match(r"^включи mcp(?: сервер)? ([\w-]+)$", t)
    if m:
        return enable(m.group(1), state)
    m = re.match(r"^оцени mcp(?: сервер)? ([\w-]+)$", t)
    if m:
        import mcp_client
        cfg = _cfg_for(m.group(1), True)
        if not cfg:
            return "Такого сервера нет в config/mcp_servers.yaml."
        try:
            sc, msgs = score_server(cli_tools(m.group(1), True))
        except BaseException as e:  # noqa: BLE001
            return f"Не смог опросить сервер: {str(e)[:120]}"
        return f"Удобство {m.group(1)}: {sc} из 100." + (" Замечания: " + "; ".join(msgs[:3]) if msgs else "")
    m = re.match(r"^преврати (api|апи|openapi|сайт) (\S+) в mcp(?: как ([\w-]+))?$", text.strip(), re.I)
    if m:
        return add_virtual("site" if m.group(1).lower() == "сайт" else "openapi", m.group(2), m.group(3), state)
    if re.match(r"^шлюз mcp( статус)?$|^какие mcp серверы включены$", t):
        a = gw_allowed()
        return ("В шлюзе: " + ", ".join(a) + f". Лимит {gw_conf().get('rate_per_min') or 30} в минуту, " + ("запись разрешена." if gw_conf().get("allow_write") else "только чтение.")
                if a else "Включённых MCP-серверов нет. Скажите «каталог mcp».") + " Запуск шлюза: venv/bin/python core/mcp_hub.py gateway."
    return None


def selftest() -> bool:
    import tempfile
    import mcp_client
    global GW_LOG, HTTP
    old = (mcp_client.CONF, GW_LOG, HTTP)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        mcp_client.CONF, GW_LOG = td / "m.yaml", td / "gw.log"
        try:
            # каталог и фильтры
            allr = catalog_rows()
            ok = len(allr) >= 30 and all(r.get("enabled") is False for r in allr)
            ok = ok and {r["name"] for r in catalog_rows(category="files")} >= {"filesystem", "git"}
            ok = ok and all(r["lang"] == "python" for r in catalog_rows(lang="python")) and catalog_rows(os_="macos")
            ok = ok and parse_filters("для файлов на python") == {"category": "files", "lang": "python"}
            ok = ok and "filesystem" in (command("каталог mcp по категории файлы", {}) or "")
            # включение пишет в файл только после «да»
            mcp_client.CONF.write_text("# c\nservers:\n  a:\n    enabled: false\n    command: [x]\n", encoding="utf-8")
            st: dict = {}
            q = command("включи mcp сервер git", st)
            ok = ok and "pending" in st and "Скажите «да»" in q and "git" not in mcp_client.CONF.read_text()
            st["pending"][1]()
            ok = ok and "mcp-server-git" in mcp_client.CONF.read_text() and "# c" in mcp_client.CONF.read_text()
            # оценка
            good = {"name": "list_files", "description": "Показать файлы в папке по пути",
                    "inputSchema": {"type": "object", "properties": {"path": {"type": "string", "description": "путь"}}, "required": ["path"]}}
            bad = {"name": "DoIt", "description": "", "inputSchema": {}}
            ok = ok and lint_tool(good)[0] >= 90 and lint_tool(bad)[0] < 40
            # OpenAPI
            spec = {"servers": [{"url": "https://api.example.com/"}], "paths": {
                "/pets/{id}": {"get": {"operationId": "getPet", "summary": "Питомец по id",
                                       "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "integer"}}]}},
                "/pets": {"post": {"summary": "Создать", "requestBody": {"content": {"application/json": {
                    "schema": {"type": "object", "required": ["name"], "properties": {"name": {"type": "string"}}}}}}}}}}
            tools, ops = openapi_tools(spec)
            names = {t["name"] for t in tools}
            ok = ok and "get_getpet" in names and any(n.startswith("post_") for n in names)
            seen = []
            HTTP = lambda m, u, p, b: seen.append((m, u, p, b)) or "{}"
            _V["api"] = {"tools": tools, "ops": ops, "base": "https://api.example.com", "kind": "openapi"}
            virtual_request("api", {"virtual": "openapi", "spec": "x"}, "tools/call", {"name": "get_getpet", "arguments": {"id": 7}})
            ok = ok and seen[0][1] == "https://api.example.com/pets/7" and mcp_client.READISH.match("get_getpet")
            # сайт
            page = ('<title>Магазин</title><a href="/cat">Каталог</a><a href="https://other.com/x">чужой</a>'
                    '<form action="/s" method="get"><input name="q" placeholder="поиск"></form>'
                    '<form action="/o" method="post"><input name="phone"></form>')
            st_, so = site_tools(page, "https://shop.test/")
            sn = {t["name"] for t in st_}
            ok = ok and sn == {"get_page", "get_link", "search_form_0", "submit_form_1"} and len(so["get_link"]["links"]) == 1
            # шлюз
            mcp_client.CONF.write_text("servers:\n  v:\n    virtual: openapi\n    spec: x\n    enabled: true\ngateway:\n  rate_per_min: 2\n", encoding="utf-8")
            _V["v"] = _V["api"]
            ok = ok and gw_tools() and gw_tools()[0]["name"].startswith("v__")
            r1, r2, r3 = (gw_call("v__get_getpet", {"id": 1}) for _ in range(3))
            ok = ok and "лимит" in r3 and "белом списке" in gw_call("zzz__x", {}) and (_gw_calls.clear() or "только чтение" in gw_call("v__post_pets", {}))
            ok = ok and gw_handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
            ok = ok and command("привет", {}) is None
        finally:
            mcp_client.CONF, GW_LOG, HTTP = old
            _V.clear()
            _gw_calls.clear()
            mcp_client._tools.pop("v", None)
    return bool(ok)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        print("selftest:", selftest())
    elif len(sys.argv) > 1 and sys.argv[1] == "gateway":
        serve_gateway()
    else:
        sys.exit(cli(sys.argv[1:]))

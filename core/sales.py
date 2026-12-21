"""Продажи My Shop: единый прайс, квалификация лида, простая CRM, передача хозяину, вечерняя сводка.

Прайс — ОДНА таблица: config/shop_prices.csv (правится в Numbers/Excel) или Google-таблица:
  положите ссылку «Файл → Поделиться → Опубликовать → CSV» в config/shop_prices_url.txt — тогда она главнее.
Колонки: model,memory,color,condition,price_usd,price_uzs,stock,nasiya,trade_in,notes
  (condition: new / b/u; stock: число или да/нет; nasiya: условия рассрочки; trade_in: сколько даём за старый).
Цены, наличие, рассрочку и trade-in продавец (tg_business / insta) берёт ТОЛЬКО отсюда.

CRM: memory/crm/leads.json (лиды), memory/crm/demand.jsonl (что спрашивали). Голосом/в чате:
  «покажи лиды», «сводка лидов», «лид Али продан / потерян», «верни бота Али» (снять передачу),
  «прайс iphone 16», «спрос за неделю».
"""
from __future__ import annotations

import csv
import io
import json
import re
import threading
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
PRICES = ROOT / "config" / "shop_prices.csv"
PRICES_URL = ROOT / "config" / "shop_prices_url.txt"
CRM = ROOT / "memory" / "crm"
LEADS = CRM / "leads.json"
DEMAND = CRM / "demand.jsonl"
TICK = ROOT / "cache" / "sales_tick.json"
COLS = ["model", "memory", "color", "condition", "price_usd", "price_uzs", "stock", "nasiya", "trade_in", "notes"]
HANDOFF_DAYS = 7          # после передачи бот молчит в этом чате, пока хозяин не вернёт (максимум неделя)
EVENING_HOUR = 21
_lock = threading.Lock()
_cache: dict = {"t": 0, "rows": []}


# ---------- прайс ----------
def _parse(text: str) -> list[dict]:
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    rows = []
    for r in csv.DictReader(io.StringIO("\n".join(lines))):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        if r.get("model"):
            rows.append({c: r.get(c, "") for c in COLS})
    return rows


def load_prices(force: bool = False) -> list[dict]:
    if not force and time.time() - _cache["t"] < 600 and _cache["rows"]:
        return _cache["rows"]
    rows: list[dict] = []
    url = PRICES_URL.read_text().strip() if PRICES_URL.exists() else ""
    if url.startswith("https://"):
        try:
            import security as S
            r = S.safe_get(url, timeout=10, follow_redirects=True)
            rows = _parse(r.text)
        except Exception:  # noqa: BLE001 — нет сети: берём локальную копию
            rows = []
        if rows:
            try:
                PRICES.write_text(r.text, encoding="utf-8")    # локальная копия = та же таблица
            except OSError:
                pass
    if not rows and PRICES.exists():
        rows = _parse(PRICES.read_text(encoding="utf-8"))
    _cache.update(t=time.time(), rows=rows)
    return rows


def ensure_template() -> None:
    if not PRICES.exists():
        PRICES.write_text(
            f"# Прайс {OWN.shop('name', 'мой магазин')} — единственный источник цен для ответов клиентам. Строки с # — комментарии.\n"
            "# condition: new или b/u; stock: число; nasiya: условия рассрочки; trade_in: сколько даём за старый.\n"
            + ",".join(COLS) + "\n", encoding="utf-8")


SITE = OWN.shop("site")


def site_rows(limit: int = 400) -> list[dict]:
    """Цены «от» с My Shopuz.com (JSON-LD Product/Offer на страницах /m/<модель>). Только чтение сайта."""
    import security as S
    sm = S.safe_get(SITE + "/sitemap.xml", timeout=20, follow_redirects=True).text
    urls = sorted({u for u in re.findall(r"<loc>\s*([^<\s?]+/m/[^<\s?]+)</loc>", sm)})[:limit]
    rows = []
    for u in urls:
        try:
            h = S.safe_get(u, timeout=20, follow_redirects=True).text
        except Exception:  # noqa: BLE001
            continue
        for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
            try:
                d = json.loads(b)
            except ValueError:
                continue
            for n in d.get("@graph", [d]) if isinstance(d, dict) else []:
                o = n.get("offers") if isinstance(n, dict) and n.get("@type") == "Product" else None
                o = o[0] if isinstance(o, list) and o else o
                if isinstance(o, dict) and o.get("price"):
                    av = str(o.get("availability", ""))
                    rows.append({"model": n.get("name", ""), "memory": "", "color": "",
                                 "condition": "b/u" if "Used" in str(o.get("itemCondition", "")) else "new",
                                 "price_usd": str(o["price"]) if o.get("priceCurrency") == "USD" else "",
                                 "price_uzs": str(o["price"]) if o.get("priceCurrency") == "UZS" else "",
                                 "stock": "0" if "OutOfStock" in av else "да" if "InStock" in av else "",
                                 "nasiya": "есть" if re.search(r"рассрочк|nasiya", n.get("description", ""), re.I) else "",
                                 "trade_in": "", "notes": f"цена ОТ (базовая память), сайт {time.strftime('%d.%m')}"})
        time.sleep(0.3)
    return rows


def import_site() -> str:
    rows = site_rows()
    if not rows:
        return "С сайта цены не прочитались — прайс не тронул."
    if PRICES.exists():
        (ROOT / "cache").mkdir(exist_ok=True)
        (ROOT / "cache" / f"shop_prices.{time.strftime('%Y%m%d-%H%M')}.bak.csv").write_text(PRICES.read_text(encoding="utf-8"), encoding="utf-8")
    keep = [r for r in load_prices(force=True) if "сайт" not in r.get("notes", "")]    # ручные строки хозяина остаются
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLS)
    w.writeheader()
    for r in keep + rows:
        w.writerow(r)
    PRICES.write_text(f"# Прайс {OWN.shop('name', 'мой магазин')} — единственный источник цен для ответов клиентам.\n" + buf.getvalue(), encoding="utf-8")
    _cache.update(t=0, rows=[])
    return f"Прайс обновлён: {len(rows)} моделей с сайта (цены «от»), ручных строк сохранено {len(keep)}."


def _norm(s: str) -> str:
    s = s.lower().replace("айфон", "iphone").replace("ayfon", "iphone").replace("самсунг", "samsung") \
        .replace("гб", "gb").replace("тб", "tb").replace("про макс", "pro max").replace("про", "pro")
    return re.sub(r"(\d+)\s*(gb|tb)", r"\1\2", s)


def find(query: str, rows: list[dict] | None = None) -> list[dict]:
    """Строки прайса под запрос клиента. Модель должна совпасть по словам; память/цвет/состояние — уточняют."""
    rows = load_prices() if rows is None else rows
    q = _norm(query)
    qw = set(re.findall(r"[a-z]+|\d+(?:gb|tb)?", q))
    hits = []
    for r in rows:
        mw = set(re.findall(r"[a-z]+|\d+", _norm(r["model"])))
        if not mw or not mw <= qw | {"apple", "galaxy"}:
            continue
        num = {w for w in mw if w.isdigit()}
        if num and not num & qw:
            continue
        score = len(mw)
        mem = _norm(r["memory"]).replace(" ", "")
        if mem and mem in qw:
            score += 3
        elif mem and any(re.fullmatch(r"\d+(gb|tb)", w) for w in qw):
            continue                                   # клиент назвал другую память
        if r["color"] and r["color"].lower() in q:
            score += 1
        cond = r["condition"].lower()
        if re.search(r"\bб/?у\b|b/?u|ishlatilgan|бу\b", q) and cond.startswith("n"):
            continue
        if re.search(r"нов|yangi|\bnew\b", q) and cond and not cond.startswith("n"):
            continue
        hits.append((score, r))
    hits.sort(key=lambda x: -x[0])
    if not hits:
        return []
    top = max(h[0] for h in hits)
    return [r for s, r in hits if s >= top][:6]


def row_text(r: dict) -> str:
    stock = r["stock"].strip().lower()
    have = "нет в наличии" if stock in ("0", "нет", "no", "yo'q") else "в наличии" if stock else "наличие уточнить"
    frm = "от " if "ОТ" in r.get("notes", "") else ""
    price = frm + " / ".join(x for x in (f"${r['price_usd']}" if r["price_usd"] else "",
                                   f"{r['price_uzs']} сум" if r["price_uzs"] else "") if x) or "цена уточнить"
    extra = "; ".join(x for x in (f"рассрочка: {r['nasiya']}" if r["nasiya"] else "",
                                  f"trade-in: {r['trade_in']}" if r["trade_in"] else "", r["notes"]) if x)
    return f"{r['model']} {r['memory']} {r['color']} ({r['condition'] or 'new'}) — {price}, {have}" + (f"; {extra}" if extra else "")


def facts_for(text: str) -> str:
    """Строки прайса для промпта и проверки черновика. Пусто — данных нет (продавец скажет «уточню»)."""
    return "\n".join(row_text(r) for r in find(text))


# ---------- квалификация ----------
MODEL_RX = re.compile(r"(iphone|айфон|ayfon|samsung|самсунг|galaxy|pixel|xiaomi|redmi|poco|honor|ipad|айпад|airpods|"
                      r"macbook|vivo|oppo|realme|tecno|infinix|nothing)(?:\s*(?:galaxy|note|pad|(?!\d+\s*(?:gb|гб|tb|тб)\b)[a-z]?\d+[a-z]*(?!\s*(?:gb|гб|tb|тб)\b)|air|mini|pro\s*max|pro|max|"
                      r"plus|ultra|fe|se|про макс|про)\b)*", re.I)
MEM_RX = re.compile(r"\b(64|128|256|512|1)\s*(gb|гб|tb|тб)\b", re.I)
COLOR_RX = re.compile(r"чёрн|черн|бел|синий|голуб|розов|зел|золот|серебр|титан|qora|oq|ko'k|pushti|tilla|black|white|blue|pink|"
                      r"gold|silver|titan|natural|desert", re.I)
COND_RX = (re.compile(r"\bб/?у\b|\bбу\b|b/?u\b|ishlatilgan|бэушн|used", re.I), re.compile(r"нов|yangi|\bnew\b|запечат|muhrlangan", re.I))
PAY_RX = re.compile(r"рассрочк|nasiya|кредит|kredit|bo'lib|частями", re.I)
TRADE_RX = re.compile(r"trade.?in|трейд|обмен[яю]?\s+(на|свой)|almashtir|eskisini|старый\s+сда|сдам\s+свой", re.I)
BUDGET_RX = re.compile(r"(\d[\d\s]{1,9})\s*(\$|usd|долл|сум|so'?m|млн|mln|тыс|ming)", re.I)
HOT_RX = re.compile(r"беру|возьму|куплю|оформ|заказ|брон|приеду|сегодня|прямо сейчас|olaman|sotib olaman|buyurtma|bron|"
                    r"bugun|hozir kelaman|адрес|qayerda|где вы|доставк|yetkaz", re.I)


def qualify(text: str, need: dict | None = None) -> dict:
    """Признаки лида из всей переписки → need + score 0..100 + stage cold/warm/hot."""
    need = dict(need or {})
    if m := MODEL_RX.search(text):
        need["model"] = m.group(0).strip()
    if m := MEM_RX.search(text):
        need["memory"] = (m.group(1) + ("TB" if m.group(2).lower() in ("tb", "тб") else "GB"))
    if m := COLOR_RX.search(text):
        need["color"] = m.group(0)
    if COND_RX[0].search(text):
        need["condition"] = "b/u"
    elif COND_RX[1].search(text):
        need["condition"] = "new"
    if PAY_RX.search(text):
        need["pay"] = "рассрочка"
    if TRADE_RX.search(text):
        need["trade_in"] = True
    if m := BUDGET_RX.search(text):
        need["budget"] = m.group(0).strip()
    if HOT_RX.search(text):
        need["intent"] = "готов купить"
    score = 20 * bool(need.get("model")) + 10 * bool(need.get("memory")) + 5 * bool(need.get("color")) + \
        5 * bool(need.get("condition")) + 10 * bool(need.get("budget")) + 10 * bool(need.get("pay") or need.get("trade_in")) + \
        40 * bool(need.get("intent"))
    need["score"] = min(score, 100)
    need["stage"] = "hot" if score >= 60 else "warm" if score >= 25 else "cold"
    return need


# ---------- CRM ----------
def _load() -> dict:
    try:
        return json.loads(LEADS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(d: dict) -> None:
    CRM.mkdir(parents=True, exist_ok=True)
    tmp = LEADS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(LEADS)


def key(channel: str, chat) -> str:
    return f"{channel}:{chat}"


def touch(channel: str, chat, name: str, text: str, who: str = "in") -> dict:
    """Записать сообщение в карточку лида (создаст, если нет). who: in/out/owner."""
    with _lock:
        d = _load()
        k = key(channel, chat)
        L = d.get(k) or {"channel": channel, "chat": chat, "name": name, "first": time.strftime("%F %T"),
                         "status": "new", "need": {}, "msgs": [], "notes": []}
        L["name"] = name or L.get("name")
        L["last"] = time.strftime("%F %T")
        L["msgs"] = (L.get("msgs") or [])[-29:] + [{"who": who, "t": time.strftime("%F %T"), "text": text[:500]}]
        if who == "in":
            L["need"] = qualify(" ".join(m["text"] for m in L["msgs"] if m["who"] == "in"), L.get("need"))
            if L["status"] == "new":
                L["status"] = "talking"
            if L["need"].get("model"):
                CRM.mkdir(parents=True, exist_ok=True)
                with DEMAND.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"t": time.strftime("%F"), "model": L["need"]["model"].lower(),
                                        "memory": L["need"].get("memory", ""), "channel": channel}, ensure_ascii=False) + "\n")
        d[k] = L
        _save(d)
        return L


def get(channel: str, chat) -> dict | None:
    return _load().get(key(channel, chat))


def summary(L: dict) -> str:
    n = L.get("need") or {}
    want = ", ".join(str(n[x]) for x in ("model", "memory", "color", "condition") if n.get(x)) or "пока не ясно"
    bits = [f"👤 {L.get('name') or 'клиент'} ({L.get('channel')})", f"Хочет: {want}"]
    if n.get("budget"):
        bits.append(f"Бюджет: {n['budget']}")
    if n.get("pay"):
        bits.append("Оплата: рассрочка")
    if n.get("trade_in"):
        bits.append("Есть trade-in (сдаёт старый)")
    if n.get("intent"):
        bits.append("Готов купить")
    f = facts_for(want) if n.get("model") else ""
    if f:
        bits.append("Из прайса: " + f.splitlines()[0])
    last = [m["text"] for m in (L.get("msgs") or []) if m["who"] == "in"][-3:]
    if last:
        bits.append("Последнее: «" + " / ".join(last)[:300] + "»")
    bits.append(f"Оценка: {n.get('score', 0)}/100 ({ {'hot': 'горячий', 'warm': 'тёплый', 'cold': 'холодный'}.get(n.get('stage'), '—') })")
    return "\n".join(bits)


def handoff(channel: str, chat, reason: str = "") -> str:
    """Передать лида хозяину: статус handoff, бот в этом чате молчит. Возвращает резюме для хозяина."""
    with _lock:
        d = _load()
        L = d.get(key(channel, chat))
        if not L:
            return ""
        L["status"] = "handoff"
        L["handoff_t"] = time.time()
        L["handoff_why"] = reason
        d[key(channel, chat)] = L
        _save(d)
    return "🤝 ПЕРЕДАЮ ВАМ КЛИЕНТА" + (f" ({reason})" if reason else "") + "\n" + summary(L) + \
        "\nДальше бот в этом чате молчит. Вернуть бота: «верни бота " + (L.get("name") or str(chat)) + "»."


def silent(channel: str, chat) -> bool:
    L = get(channel, chat)
    return bool(L and L.get("status") == "handoff" and time.time() - L.get("handoff_t", 0) < HANDOFF_DAYS * 86400)


def _by_name(name: str) -> str | None:
    d = _load()
    name = name.strip().lower()
    ks = [k for k, L in d.items() if name and (name in (L.get("name") or "").lower() or name == str(L.get("chat")))]
    ks = [k for k in ks if (d[k].get("name") or "").strip().lower() == name or str(d[k].get("chat")) == name] or ks   # 21.12 hunt-b: «ali» — сперва точный Ali, не свежий Alisher
    return max(ks, key=lambda k: d[k].get("last", "")) if ks else None


def set_status(name: str, status: str) -> str:
    with _lock:
        d = _load()
        k = _by_name(name)
        if not k:
            return f"Лида «{name}» не нашёл."
        d[k]["status"] = status
        if status == "talking":
            d[k].pop("handoff_t", None)
            d[k]["resumed"] = True          # хозяин вернул бота: «горячий» сам по себе больше не передаёт
        _save(d)
        return d[k].get("name") or k


# ---------- отчёты ----------
def demand(days: int = 1) -> list[tuple[str, int]]:
    since = time.strftime("%F", time.localtime(time.time() - days * 86400 + 1))
    cnt: dict[str, int] = {}
    if DEMAND.exists():
        for ln in DEMAND.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("t", "") >= since:
                m = (r["model"] + " " + r.get("memory", "")).strip()
                cnt[m] = cnt.get(m, 0) + 1
    return sorted(cnt.items(), key=lambda x: -x[1])


def leads_text(only_open: bool = True, day: str | None = None) -> str:
    d = _load()
    rows = [L for L in d.values() if (not only_open or L.get("status") not in ("won", "lost"))
            and (not day or (L.get("last") or "").startswith(day))]
    if not rows:
        return "Лидов пока нет." if not day else "Сегодня лидов не было."
    rows.sort(key=lambda L: (-(L.get("need") or {}).get("score", 0), L.get("last", "")))
    st = {"new": "новый", "talking": "в диалоге", "handoff": "у вас", "won": "продан", "lost": "потерян"}
    out = []
    for L in rows[:15]:
        n = L.get("need") or {}
        want = " ".join(str(n[x]) for x in ("model", "memory") if n.get(x)) or "?"
        out.append(f"• {L.get('name')}: {want} — {n.get('score', 0)}/100, {st.get(L.get('status'), L.get('status'))}")
    return "\n".join(out)


def evening_digest() -> str:
    today = time.strftime("%F")
    d = _load()
    new = [L for L in d.values() if (L.get("first") or "").startswith(today)]
    act = [L for L in d.values() if (L.get("last") or "").startswith(today)]
    hot = [L for L in act if (L.get("need") or {}).get("stage") == "hot"]
    hand = [L for L in d.values() if L.get("status") == "handoff"]
    won = [L for L in act if L.get("status") == "won"]
    dem = demand(1)
    lines = [f"🌙 Сводка продаж за {today}",
             f"Новых лидов: {len(new)}, писали сегодня: {len(act)}, горячих: {len(hot)}, продано: {len(won)}."]
    if hand:
        lines.append("Ждут вашего ответа: " + ", ".join(L.get("name") or "?" for L in hand[:8]))
    if dem:
        lines.append("Спрашивали: " + ", ".join(f"{m} ×{c}" for m, c in dem[:8]))
        rows = load_prices()
        miss = [m for m, _ in dem[:8] if not find(m, rows)]
        if miss:
            lines.append("Нет в прайсе (добавьте цены): " + ", ".join(miss[:5]))
    cold_since = time.strftime("%F %T", time.localtime(time.time() - 86400))
    push = [L for L in d.values() if L.get("status") == "talking" and (L.get("need") or {}).get("stage") in ("warm", "hot")
            and (L.get("last") or "") < cold_since and (L.get("msgs") or [{}])[-1].get("who") != "in"]
    if push:
        lines.append("Дожать (тёплые, молчат больше суток): " + ", ".join(
            f"{L.get('name')} ({(L.get('need') or {}).get('model', '?')})" for L in push[:8]))
    if act:
        lines.append(leads_text(day=today))
    try:
        import sales_ops
        x = sales_ops.digest_extra()
        if x:
            lines.append(x)
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(lines)


def dash() -> dict:
    """Для ui/dashboard.html: цифры дня, горячие лиды, спрос."""
    today = time.strftime("%F")
    d = _load()
    act = [L for L in d.values() if (L.get("last") or "").startswith(today)]
    hot = sorted((L for L in d.values() if L.get("status") in ("talking", "handoff") and (L.get("need") or {}).get("stage") == "hot"),
                 key=lambda L: L.get("last", ""), reverse=True)
    return {"today": len(act), "new": sum(1 for L in d.values() if (L.get("first") or "").startswith(today)),
            "handoff": sum(1 for L in d.values() if L.get("status") == "handoff"),
            "won": sum(1 for L in act if L.get("status") == "won"),
            "hot": [{"name": L.get("name"), "want": " ".join(str((L.get("need") or {}).get(x, "")) for x in ("model", "memory")).strip(),
                     "status": L.get("status")} for L in hot[:6]],
            "demand": demand(7)[:8],
            "inbox": sorted(({"ch": L.get("channel"), "name": L.get("name"), "t": m["t"], "text": m["text"][:140],
                              "status": L.get("status")} for L in d.values() for m in (L.get("msgs") or [])[-3:] if m["who"] == "in"),
                            key=lambda x: x["t"], reverse=True)[:12]}


def _tick_state() -> dict:
    try:
        return json.loads(TICK.read_text())
    except (OSError, ValueError):
        return {}


def due(name: str, every: float, now: float | None = None) -> bool:
    """Общий таймер фоновых дел бизнеса (зовут tg_bot и yt_channel — кто первым, тот делает)."""
    now = now or time.time()
    with _lock:
        st = _tick_state()
        if now - st.get(name, 0) < every:
            return False
        st[name] = now
        TICK.parent.mkdir(parents=True, exist_ok=True)
        TICK.write_text(json.dumps(st))
        return True


def tick() -> None:
    """Фон раз в несколько минут: вечерняя сводка, аналитика постов через сутки, комментарии Instagram, тренды."""
    lt = time.localtime()
    if lt.tm_hour >= EVENING_HOUR and due("evening-" + time.strftime("%F"), 10 ** 9):
        try:
            import tg_bot
            tg_bot.push(evening_digest())
        except Exception:  # noqa: BLE001
            pass
    for mod, fn, every in (("yt_pack", "check_posted", 3600), ("insta", "poll_comments", 600),
                           ("yt_pack", "trends_daily", 6 * 3600), ("insta", "poll_dms", 120),
                           ("sales_ops", "capture_yt_leads", 6 * 3600), ("content", "daily", 3600),
                           ("insta", "weekly_learn", 24 * 3600), ("seo", "watch_daily", 24 * 3600),
                           ("sales_plus", "auto_link", 3600), ("chat_bridges", "tick", 30)):
        if due(f"{mod}.{fn}", every):
            try:
                getattr(__import__(mod), fn)()
            except Exception:  # noqa: BLE001 — нет ключей/сети: молча
                pass


# ---------- голос / чат ----------
LEAD_W = r"\b(?:лид(?:ы|ов|а|ам|ами|ах|у|ом)?|lid(?:lar\w*)?)\b(?!-)"   # 21.12 hunt-b: не «лидер», «valid», «лид-магнит»
DEMAND_W = r"\bспрос(?:а|у|ом|е)?\b"                                     # 21.12 hunt-b: не «спроси/спросил»
HINT = re.compile(LEAD_W + r"|прайс|praйс|price\s*list|" + DEMAND_W + r"|верни\s+бота|сводк\w*\s+продаж", re.I)


def handle(text: str, low: str, state: dict) -> str | None:
    if not HINT.search(low):
        return None
    if m := re.search(r"верни\s+бота\s+(.+)", low):
        n = set_status(m.group(1), "talking")
        return n if n.startswith("Лида") else f"Ок, бот снова отвечает клиенту {n}."
    if m := re.search(r"лид\w*\s+(.+?)\s+(продан|купил|закрыт|потерян|отказ\w*|слился)", low):
        n = set_status(m.group(1), "won" if m.group(2) in ("продан", "купил", "закрыт") else "lost")
        return n if n.startswith("Лида") else f"Записал: {n} — {m.group(2)}."
    if re.search(r"сводк|итог", low):
        return evening_digest()
    if re.search(DEMAND_W, low):
        days = 7 if re.search(r"недел", low) else 30 if re.search(r"месяц", low) else 1
        dm = demand(days)
        return ("Спрос: " + ", ".join(f"{m} ×{c}" for m, c in dm[:12])) if dm else "Спроса пока не записано."
    if re.search(r"(обнови|загрузи|возьми)\w*\s+прайс\w*\s+(с|из)\s+сайт", low):
        state["pending"] = (f"обновить прайс с сайта {OWN.site_host()}", import_site, time.time(), "sales:import_site", "medium")
        return (f"Возьму цены «от» со страниц моделей {OWN.site_host()} в config/shop_prices.csv (старый — в бэкап, "
                "ваши ручные строки останутся). Делать? «да» / «нет».")
    if "прайс" in low or "price" in low:
        ensure_template()
        q = re.sub(r".*?(прайс\w*|price\s*list)\s*", "", low).strip()
        rows = load_prices(force=True)
        if not rows:
            return (f"Прайс пустой. Заполните {PRICES} (колонки: {', '.join(COLS)}) или положите ссылку на "
                    f"Google-таблицу (Опубликовать → CSV) в {PRICES_URL.name}.")
        if q:
            hits = find(q, rows)
            return "\n".join(row_text(r) for r in hits) if hits else f"«{q}» в прайсе нет."
        return f"В прайсе {len(rows)} позиций. Спросите: «прайс iphone 16 256»."
    if re.search(LEAD_W, low, re.I):
        return leads_text()
    return None


# ---------- тест ----------
def selftest() -> bool:
    import tempfile
    g = globals()
    saved = {k: g[k] for k in ("PRICES", "PRICES_URL", "CRM", "LEADS", "DEMAND", "TICK")}
    tmp = Path(tempfile.mkdtemp())
    try:
        g.update(PRICES=tmp / "p.csv", PRICES_URL=tmp / "u.txt", CRM=tmp / "crm", LEADS=tmp / "crm" / "l.json",
                 DEMAND=tmp / "crm" / "d.jsonl", TICK=tmp / "t.json")
        _cache.update(t=0, rows=[])
        PRICES.write_text("# c\n" + ",".join(COLS) + "\n"
                          "iPhone 16 Pro,256GB,чёрный,new,1100,14000000,2,6 мес 0%,до $500,\n"
                          "iPhone 16 Pro,128GB,белый,new,1000,,0,,,\n"
                          "iPhone 15,128GB,,b/u,550,,1,,,\n", encoding="utf-8")
        ok = [len(load_prices(True)) == 3]
        h = find("айфон 16 про 256 гб есть?")
        ok.append(len(h) == 1 and h[0]["price_usd"] == "1100")
        ok.append(not find("iphone 16 pro 512gb") and not find("samsung s25"))
        ok.append(find("iphone 15 б/у")[0]["condition"] == "b/u" and not find("iphone 15 новый"))
        ok.append("нет в наличии" in row_text(find("iphone 16 pro 128gb")[0]))
        L = touch("tg", 5, "Ali", "Salom, iPhone 16 Pro 256gb bormi?")
        ok.append(L["need"]["model"].lower().startswith("iphone 16 pro") and L["need"]["memory"] == "256GB"
                  and L["need"]["stage"] in ("warm", "cold"))
        L = touch("tg", 5, "Ali", "nasiyaga olaman, bugun kelaman")
        ok.append(L["need"]["stage"] == "hot" and L["need"].get("pay"))
        s = handoff("tg", 5, "готов купить")
        ok.append("ПЕРЕДАЮ" in s and "1100" in s and silent("tg", 5))
        ok.append("снова отвечает" in handle("верни бота ali", "верни бота ali", {}) and not silent("tg", 5))
        ok.append("Записал" in (handle("лид ali продан", "лид ali продан", {}) or ""))
        dg = evening_digest()
        ok.append("Спрашивали" in dg and "iphone 16 pro" in dg.lower())
        ok.append(due("x", 100) and not due("x", 100))
        ok.append("1100" in (handle("прайс iphone 16 pro 256", "прайс iphone 16 pro 256", {}) or ""))
        return all(ok)
    finally:
        g.update(saved)
        _cache.update(t=0, rows=[])


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    print("OK" if selftest() else "FAIL")

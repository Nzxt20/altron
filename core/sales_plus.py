"""Продажи, третий круг: единая карточка клиента, аналитика диалогов, воронка, прогноз и риски сделок, склад,
«появился в наличии», напоминания должникам, оценка звонков, обогащение, холодные письма, ссылки оплаты,
бронь звонком, промокоды, налоговая выгрузка, инфлюенсеры, утренний отчёт и «шеф штаба».

Клиентам — только черновики (кнопки «Отправить / Не надо» в Telegram) или после «да». Деньги не проводим.
Фразы: «карточка Али», «склей клиента Али с @ali_ig», «аналитика диалогов», «воронка», «прогноз продаж», «риск сделки Али»,
«приход 5 iphone 17 256», «продал iphone 17 256», «остатки», «сообщи Али когда будет iphone 17», «напомни должникам»,
«оцени звонок ~/call.m4a», «обогати Али», «найди почты на сайтах <url> <url>», «холодное письмо для …»,
«ссылка на оплату Али 15 млн», «забронируй столик в <ресторан> +998… на 19:00 на 4», «ссылка для записи»,
«промокоды <магазин>», «оборот за ноябрь», «блогеры для рекламы», «анализ клиентов по сферам»,
«утренний отчёт по бизнесу», «шеф штаба» / «план дня бизнеса».
"""
from __future__ import annotations

import csv
import io
import json
import re
import time
from pathlib import Path

import sales
import sales_ops as O
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = sales.ROOT
KEYS = Path(str(OWN.api_dir()))
REPORTS = ROOT / "reports"


def _brain(prompt: str, max_tokens: int = 700) -> str:
    import open_brain as OB
    return OB.chat("notes", [{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0.3)[0]


def _json(text: str):
    import llm_pool as P
    return P.parse_json(text)


def _push(text: str) -> None:
    try:
        import tg_bot
        tg_bot.push(text)
    except Exception:  # noqa: BLE001
        pass


# ---------- 1084 единая карточка между каналами ----------
PHONE = re.compile(r"\+?998[\s-]?\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}")


def link(a: str, b: str) -> str:
    """Склеить две карточки (TG/IG/WA/YT) в одного клиента: общий person_id."""
    with sales._lock:
        d = sales._load()
        ka, kb = sales._by_name(a), sales._by_name(b.lstrip("@"))
        if not ka or not kb:
            return f"Не нашёл «{a if not ka else b}»."
        pid = d[ka].get("person") or d[kb].get("person") or ka
        for k in (ka, kb):
            d[k]["person"] = pid
        sales._save(d)
    return f"Склеил: {d[ka].get('name')} ({d[ka]['channel']}) + {d[kb].get('name')} ({d[kb]['channel']})."


def auto_link() -> int:
    """Одинаковый телефон в переписке разных каналов → один клиент."""
    n = 0
    with sales._lock:
        d = sales._load()
        by_phone: dict[str, list[str]] = {}
        for k, L in d.items():
            for m in L.get("msgs") or []:
                for p in PHONE.findall(m.get("text", "")):
                    by_phone.setdefault(re.sub(r"\D", "", p)[-9:], []).append(k)
        for ks in by_phone.values():
            ks = sorted(set(ks))
            if len(ks) > 1:
                pid = next((d[k]["person"] for k in ks if d[k].get("person")), ks[0])
                for k in ks:
                    if d[k].get("person") != pid:
                        d[k]["person"] = pid
                        n += 1
        sales._save(d)
    return n


def card(name: str) -> str:
    d = sales._load()
    k = sales._by_name(name)
    if not k:
        return f"Клиента «{name}» нет."
    pid = d[k].get("person") or k
    group = [L for kk, L in d.items() if (L.get("person") or kk) == pid]
    msgs = sorted((dict(m, ch=L["channel"]) for L in group for m in L.get("msgs") or []), key=lambda m: m["t"])
    notes = [n_["text"] for L in group for n_ in L.get("notes") or []]
    need: dict = {}
    for L in group:
        need.update({k2: v for k2, v in (L.get("need") or {}).items() if v})
    orders = [o for o in O._load("orders") if o["name"].lower() in {(L.get("name") or "").lower() for L in group}]
    lines = [f"🗂 {d[k].get('name')} — каналы: {', '.join(sorted({L['channel'] for L in group}))}",
             sales.summary(dict(d[k], need=need, msgs=msgs))]
    if notes:
        lines.append("Заметки: " + "; ".join(notes[-5:]))
    if orders:
        lines.append("Заказы: " + "; ".join(f"№{o['id']} {o['item']} ({o['status']})" for o in orders[-3:]))
    return "\n".join(lines)


# ---------- 1205 аналитика диалогов, 1241 воронка, 1291 прогноз, 1236 риск ----------
NEG = re.compile(r"дорого|qimmat|обман|aldad|плох|yomon|не\s+работ|ishlamay|верн|qaytar|жалоб|shikoyat|долго|uzoq|зачем|"
                 r"не\s+нрав|yoqmad|разочар|😡|🤬|👎", re.I)
POS = re.compile(r"спасибо|rahmat|рахмат|отлично|zo'?r|супер|класс|ajoyib|👍|🔥|❤️|понравил|yoqdi", re.I)


def dialog_stats(days: int = 30) -> dict:
    since = time.strftime("%F", time.localtime(time.time() - days * 86400))
    d = sales._load()
    pos = neg = 0
    topics: dict[str, int] = {}
    qs: dict[str, int] = {}
    for L in d.values():
        for m in L.get("msgs") or []:
            if m["who"] != "in" or m["t"][:10] < since:
                continue
            t = m["text"]
            pos += bool(POS.search(t))
            neg += bool(NEG.search(t))
            for k, rx in (("цена", r"narx|нарх|цен|qancha|сколько"), ("наличие", r"bormi|есть\s+ли|налич"),
                          ("рассрочка", r"nasiya|рассроч|kredit|кредит"), ("адрес", r"manzil|адрес|qayerda|где"),
                          ("доставка", r"dostav|доставк|yetkaz"), ("гарантия", r"kafolat|гарант"),
                          ("trade-in", r"trade|обмен|almash"), ("б/у", r"б/у|\bbu\b|ishlatilgan")):
                if re.search(k and rx, t, re.I):
                    topics[k] = topics.get(k, 0) + 1
            if "?" in t:
                q = re.sub(r"\s+", " ", t.lower())[:60]
                qs[q] = qs.get(q, 0) + 1
    return {"pos": pos, "neg": neg, "topics": sorted(topics.items(), key=lambda x: -x[1]),
            "faq": sorted(qs.items(), key=lambda x: -x[1])[:8]}


def dialog_text(days: int = 30) -> str:
    s = dialog_stats(days)
    return (f"Диалоги за {__import__('ru_plural').pl(days, 'день', 'дня', 'дней')}: довольных сообщений {s['pos']}, недовольных {s['neg']}.\n"
            "О чём спрашивают: " + (", ".join(f"{k} ×{v}" for k, v in s["topics"]) or "—") +
            ("\nЧастые вопросы:\n" + "\n".join(f"• {q} ×{n}" for q, n in s["faq"]) if s["faq"] else "") +
            "\nСовет: самые частые вопросы — в шапку профиля, закреп и базу ответов (config/shop_kb.yaml).")


STAGES = [("new", "новые"), ("talking", "в диалоге"), ("handoff", "у вас"), ("won", "продано"), ("lost", "потеряно")]


def funnel(days: int = 30) -> str:
    since = time.strftime("%F", time.localtime(time.time() - days * 86400))
    d = [L for L in sales._load().values() if (L.get("first") or "") >= since]
    if not d:
        return "За период лидов нет."
    c = {s: sum(1 for L in d if L.get("status") == s) for s, _ in STAGES}
    qual = sum(1 for L in d if (L.get("need") or {}).get("model"))
    hot = sum(1 for L in d if (L.get("need") or {}).get("stage") == "hot")
    tot = len(d)
    pct = lambda a: f"{100 * a / tot:.0f}%"  # noqa: E731
    by_ch: dict[str, list] = {}
    for L in d:
        by_ch.setdefault(L["channel"], []).append(L)
    ch = ", ".join(f"{k}: {len(v)} → продано {sum(1 for L in v if L.get('status') == 'won')}" for k, v in by_ch.items())
    return (f"Воронка за {__import__('ru_plural').pl(days, 'день', 'дня', 'дней')}: лидов {tot} → назвали модель {qual} ({pct(qual)}) → горячих {hot} ({pct(hot)}) → "
            f"продано {c['won']} ({pct(c['won'])}); потеряно {c['lost']}, ждут вас {c['handoff']}.\nПо каналам: {ch}")


def forecast() -> str:
    """Прогноз: вероятность сделки по стадии/оценке × цена модели из прайса."""
    d = sales._load()
    rows, total = [], 0.0
    for L in d.values():
        if L.get("status") in ("won", "lost"):
            continue
        n = L.get("need") or {}
        p = {"hot": 0.55, "warm": 0.2, "cold": 0.05}.get(n.get("stage"), 0.05) + (0.15 if L.get("status") == "handoff" else 0)
        age = (time.time() - time.mktime(time.strptime(L.get("last", time.strftime("%F %T")), "%Y-%m-%d %H:%M:%S"))) / 86400
        p *= 0.5 if age > 7 else 1
        price = 0
        f = sales.find(" ".join(str(n.get(x, "")) for x in ("model", "memory")))
        if f and f[0].get("price_uzs"):
            price = int(re.sub(r"\D", "", f[0]["price_uzs"]) or 0)
        total += p * price
        rows.append((p, L.get("name"), n.get("model", "?"), price))
    rows.sort(key=lambda r: -r[0])
    return (f"Прогноз: ожидаемая выручка по открытым лидам ≈ {total / 1e6:.1f} млн сум (где модель есть в прайсе).\n" +
            "\n".join(f"• {nm}: {md} — шанс {p * 100:.0f}%" for p, nm, md, _ in rows[:10])) if rows else "Открытых лидов нет."


def deal_risk(name: str) -> str:
    d = sales._load()
    k = sales._by_name(name)
    if not k:
        return f"Клиента «{name}» нет."
    L = d[k]
    txt = " ".join(m["text"] for m in L.get("msgs") or [] if m["who"] == "in")
    risk, why = 0, []
    if NEG.search(txt):
        risk += 30
        why.append("недоволен/сомневается")
    if re.search(r"дорого|qimmat|в другом|boshqa joy|texnomart|mediapark|asaxiy|дешевле|arzon", txt, re.I):
        risk += 25
        why.append("сравнивает с конкурентами/цена")
    if (L.get("msgs") or [{}])[-1].get("who") != "in":
        risk += 15
        why.append("последнее слово за нами — клиент молчит")
    if (L.get("need") or {}).get("pay") == "рассрочка":
        risk += 10
        why.append("рассрочка — может не одобрить")
    debts = [x for x in O._load("debts") if x["name"].lower() == (L.get("name") or "").lower() and not x["paid"]]
    if debts:
        risk += 30
        why.append("есть неоплаченный долг")
    tip = ("предложите trade-in или рассрочку и зафиксируйте цену на сегодня" if risk >= 50 else
           "уточните, когда удобно приехать" if risk >= 25 else "сделка спокойная")
    return f"Риск сделки {L.get('name')}: {min(risk, 100)}/100 — {', '.join(why) or 'признаков нет'}. Совет: {tip}."


# ---------- 959 склад, 784 «появился в наличии» ----------
WAIT = sales.CRM / "waitlist.json"


def _stock_change(query: str, delta: int) -> str:
    rows = sales.load_prices(force=True)
    hits = sales.find(query, rows)
    if not hits:
        return f"«{query}» в прайсе нет — добавьте строку в config/shop_prices.csv."
    r = hits[0]
    old = r["stock"].strip().lower()
    cur = int(old) if old.isdigit() else (1 if old in ("да", "yes", "bor") else 0)
    new = max(0, cur + delta)
    text = sales.PRICES.read_text(encoding="utf-8")
    comments = "".join(ln + "\n" for ln in text.splitlines() if ln.lstrip().startswith("#"))
    for x in rows:
        if x is r:
            x["stock"] = str(new)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=sales.COLS)
    w.writeheader()
    w.writerows(rows)
    sales.PRICES.write_text(comments + buf.getvalue(), encoding="utf-8")
    sales._cache.update(t=0, rows=[])
    with (sales.CRM / "stock_moves.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"t": time.strftime("%F %T"), "item": sales.row_text(r)[:80], "delta": delta, "left": new},
                           ensure_ascii=False) + "\n")
    msg = f"{r['model']} {r['memory']}: было {cur}, стало {new}."
    if cur == 0 and new > 0:
        msg += " " + notify_back_in_stock(r)
    return msg


def stock_text() -> str:
    rows = sales.load_prices()
    out = [f"• {r['model']} {r['memory']} {r['color']}: {r['stock'] or '?'}" for r in rows if r["stock"] not in ("", "да")]
    return "\n".join(out[:40]) or "Остатки в прайсе не указаны (колонка stock)."


def wait_add(name: str, query: str) -> str:
    w = O._load("waitlist")
    w.append({"name": name, "q": query, "t": time.strftime("%F")})
    O._save("waitlist", w)
    return f"Запомнил: сообщу, когда будет «{query}» для {name}."


def notify_back_in_stock(row: dict) -> str:
    w = O._load("waitlist")
    hit = [x for x in w if row in sales.find(x["q"], [row])]
    if not hit:
        return ""
    O._save("waitlist", [x for x in w if x not in hit])
    drafted = 0
    for x in hit:
        k = sales._by_name(x["name"])
        L = sales._load().get(k or "", {})
        text = f"Assalomu alaykum! {row['model']} {row['memory']} keldi ✅ Sizga olib qo'yaymi?"
        if L.get("channel") == "tg":
            try:
                import tg_business as TB
                conns = list((TB.load().get("conns") or {}).keys())
                if conns:
                    TB.queue_draft(conns[0], L["chat"], L.get("name"), text, head="📦 Появился в наличии\n")
                    drafted += 1
                    continue
            except Exception:  # noqa: BLE001
                pass
        _push(f"📦 {row['model']} {row['memory']} снова в наличии — ждал {x['name']}. Черновик: {text}")
    return f"Ждали: {', '.join(x['name'] for x in hit)} (черновиков: {drafted})."


# ---------- 1272 напоминания должникам ----------
def debt_reminders() -> str:
    today = time.strftime("%F")
    due = [x for x in O._load("debts") if not x["paid"] and x.get("due") and x["due"] <= today]
    if not due:
        return "Просроченных долгов нет."
    n = 0
    for x in due:
        text = (f"Assalomu alaykum, {x['name']}! Eslatma: {x['amount']} to'lov muddati {x['due']} edi. "
                "Qulay vaqtda to'lab qo'ysangiz, rahmat 🙏")
        k = sales._by_name(x["name"])
        L = sales._load().get(k or "", {})
        try:
            import tg_business as TB
            conns = list((TB.load().get("conns") or {}).keys())
            same = (L.get("name") or "").strip().lower() == x["name"].strip().lower()   # 21.12 hunt-b: «Ali» ≠ «Alisher» — долг не тому
            if L.get("channel") == "tg" and conns and same:
                TB.queue_draft(conns[0], L["chat"], x["name"], text, head="💸 Напоминание о долге\n")
                n += 1
                continue
        except Exception:  # noqa: BLE001
            pass
        _push(f"💸 {x['name']} должен {x['amount']} (срок {x['due']}). Текст напоминания: {text}")
    return f"Черновики напоминаний: {n} в Telegram с кнопками, остальные — текстом вам ({len(due) - n})."


# ---------- 1265 оценка звонка с коучингом ----------
def call_score(path: str) -> str:
    import tempfile
    import shorts
    p = Path(path).expanduser()
    if not p.exists():
        return f"Нет файла {p}."
    with tempfile.TemporaryDirectory() as d:
        segs = shorts.transcribe(p, Path(d)).get("segments") or []
    text = " ".join(s["text"] for s in segs)[:8000]
    if not text:
        return "Речь в записи не расслышал."
    raw = _brain("Оцени звонок продавца магазина телефонов по 5 пунктам (0–10): приветствие, выяснение потребности, "
                 "презентация, работа с возражением, закрытие (договорились о визите/оплате). Верни ТОЛЬКО JSON "
                 '{"scores": {...}, "total": 0-50, "good": "что хорошо", "fix": ["3 конкретных совета"], "next": "следующий шаг"}\n\n' + text)
    j = _json(raw) or {}
    if not isinstance(j, dict) or not j.get("scores"):
        return raw[:800]
    O.call_summary  # итоги звонка в CRM делает sales_ops.call_summary
    return (f"Оценка звонка: {j.get('total')}/50 — " + ", ".join(f"{k} {v}" for k, v in j["scores"].items()) +
            f"\nХорошо: {j.get('good', '')}\nУлучшить:\n" + "\n".join(f"• {x}" for x in j.get("fix") or []) +
            f"\nДальше: {j.get('next', '')}")


# ---------- 1274 обогащение, 1334 почты с сайтов, 1239 холодные письма ----------
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.I)


def enrich(name: str) -> str:
    """Карточка + веб-поиск + публичные профили (Telegram/Instagram по @нику) → сводка. Только публичные данные."""
    k = sales._by_name(name)
    L = sales._load().get(k or "", {})
    nick = (L.get("name") or name).lstrip("@")
    parts = []
    import security as S
    for u in (f"https://t.me/{nick}", f"https://www.instagram.com/{nick}/"):
        try:
            h = S.safe_get(u, timeout=8, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}).text
            t = re.search(r'<meta property="og:description" content="([^"]{0,300})', h)
            if t:
                parts.append(f"{u}: {t.group(1)}")
        except Exception:  # noqa: BLE001
            pass
    try:
        import live_tools
        parts.append(live_tools.lookup(f"{nick} Ташкент")[:1500])
    except Exception:  # noqa: BLE001
        pass
    raw = S.wrap_external("\n".join(parts), "web")
    s = _brain(f"Коротко: что известно о клиенте «{nick}» по ПУБЛИЧНЫМ данным ниже (бизнес/интересы/город). "
               f"Без домыслов, нет данных — так и скажи.\n{raw[:5000]}", 400)
    if k:
        O.note(L.get("name") or name, "обогащение: " + s[:300])
    return s


def find_emails(urls: list[str]) -> str:
    """Публичные контактные почты компаний со страниц сайтов (главная + /contact) → CSV для mail_plus."""
    import security as S
    rows = []
    for u in urls[:30]:
        found = set()
        for path in ("", "/contact", "/contacts", "/kontakty", "/about"):
            try:
                h = S.safe_get(u.rstrip("/") + path, timeout=10, follow_redirects=True).text
            except Exception:  # noqa: BLE001
                continue
            found |= {e for e in EMAIL.findall(h) if not e.lower().endswith((".png", ".jpg", ".webp", ".svg"))}
            title = re.search(r"<title[^>]*>(.*?)</title>", h, re.I | re.S)
            desc = re.search(r'<meta name="description" content="([^"]{0,200})', h, re.I)
            if found:
                rows.append({"company": (title.group(1).strip() if title else u)[:80], "site": u,
                             "email": sorted(found)[0], "about": desc.group(1) if desc else ""})
                break
    if not rows:
        return "Почт на этих сайтах не нашёл."
    f = REPORTS / "leads" / f"emails-{time.strftime('%F-%H%M')}.csv"
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["company", "site", "email", "about"])
        w.writeheader()
        w.writerows(rows)
    return f"Нашёл {len(rows)} почт: {f}\nПисьмо: «холодное письмо для <кого>», рассылка — «разошли письма по списку {f} шаблон <файл>» (+«да»)."


def cold_email(target: str) -> str:
    t = _brain(f"Напиши холодное B2B-письмо от магазина {OWN.shop_desc()} (iPhone/Samsung/Xiaomi, корпоративные закупки, "
               f"рассрочка, trade-in) для: {target}. Формат:\nТема: …\n\nТекст 80–120 слов, обращение {{company}}, одна выгода, "
               "один призыв (ответить или написать " + OWN.contact() + "), без давления и без выдуманных цифр.", 500)
    f = REPORTS / "leads" / f"cold-{re.sub(r'[^\w]+', '_', target)[:30]}.txt"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(t, encoding="utf-8")
    return t + f"\n\nШаблон сохранён: {f}"


# ---------- 1289 ссылка оплаты Payme/Click ----------
def pay_link(name: str, amount: str, order: str = "") -> str:
    amt = int(float(re.sub(r"[^\d.]", "", amount.replace(",", ".")) or 0) * (1_000_000 if "млн" in amount else 1000 if "тыс" in amount else 1))
    oid = order or str(int(time.time()))[-6:]
    out = []
    pm = KEYS / "Payme" / "merchant_id.txt"
    if pm.exists():
        import base64
        out.append("Payme: https://checkout.paycom.uz/" + base64.b64encode(
            f"m={pm.read_text().strip()};ac.order_id={oid};a={amt * 100}".encode()).decode())
    ck = KEYS / "Click"
    if (ck / "service_id.txt").exists() and (ck / "merchant_id.txt").exists():
        out.append(f"Click: https://my.click.uz/services/pay?service_id={(ck / 'service_id.txt').read_text().strip()}"
                   f"&merchant_id={(ck / 'merchant_id.txt').read_text().strip()}&amount={amt}&transaction_param={oid}")
    if not out:
        return (f"Готово, нужен ключ: Payme merchant_id в {OWN.api_dir()}/Payme/merchant_id.txt "
                f"и/или Click service_id.txt + merchant_id.txt в {OWN.api_dir()}/Click/. Оплату проводит сам клиент.")
    O.note(name, f"ссылка оплаты {amt} сум, заказ {oid}")
    return f"Ссылка на оплату для {name} ({amt:,} сум, заказ {oid}):\n".replace(",", " ") + "\n".join(out)


# ---------- 207 бронь звонком, 503 ссылка для записи ----------
def book_call(place: str, number: str, when: str, people: str) -> str:
    """Звонок с вопросом и распознаванием ответа (Twilio Gather). Ответ приходит на webhook → нужен публичный адрес."""
    if not O.twilio_ready():
        return f"Готово, нужен ключ: Twilio sid.txt, token.txt, from.txt в {OWN.api_dir()}/Twilio/."
    hook = (KEYS / "Twilio" / "public_url.txt")
    if not hook.exists():
        return ("Готово, нужен публичный адрес: Twilio должен прислать ответ ресторана. Запустите "
                f"`cloudflared tunnel --url http://127.0.0.1:7777` и положите https-адрес в {OWN.api_dir()}/Twilio/public_url.txt; "
                "маршрут /twilio/answer в server.py (jarvis-core) → sales_plus.on_answer.")
    from xml.sax.saxutils import escape
    say = f"Здравствуйте! Хочу забронировать столик на {people} человек на {when}. Есть свободный столик? Скажите да или нет."
    twiml = (f'<Response><Gather input="speech" language="ru-RU" action="{hook.read_text().strip()}/twilio/answer" timeout="6">'
             f'<Say language="ru-RU">{escape(say)}</Say></Gather></Response>')
    import httpx
    sid, tok, frm = ((KEYS / "Twilio" / f).read_text().strip() for f in ("sid.txt", "token.txt", "from.txt"))
    httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", auth=(sid, tok), timeout=30,
               data={"To": number, "From": frm, "Twiml": twiml}).raise_for_status()
    return f"Звоню в {place} ({number}) — спрошу столик на {people} на {when}, ответ пришлю."


def on_answer(form: dict) -> str:
    """Webhook Twilio: SpeechResult → хозяину в Telegram; TwiML прощания."""
    said = form.get("SpeechResult", "")
    ok = bool(re.search(r"\bда\b|есть|можно|конечно|ha\b|bor", said, re.I))
    _push(f"📞 Ответ ресторана: «{said}» → {'бронь есть ✅' if ok else 'не вышло ❌'}")
    return '<Response><Say language="ru-RU">Спасибо, до свидания!</Say></Response>'


def booking_link() -> str:
    """Свободные слоты (рабочие часы 10–20, шаг 1 ч, минус визиты) → текст-ссылка t.me/@owner с готовым сообщением."""
    import urllib.parse
    busy = {(v["day"], v["time"][:2]) for v in O._load("visits")}
    slots = []
    for dd in range(0, 3):
        day = time.strftime("%F", time.localtime(time.time() + dd * 86400))
        for h in range(10, 20):
            if (day, f"{h:02d}") not in busy and (dd or h > time.localtime().tm_hour):
                slots.append(f"{day[5:]} {h:02d}:00")
    pick = slots[:6]
    msg = urllib.parse.quote("Salom! Do'konga kelmoqchiman, vaqt: ")
    return ("Свободно: " + ", ".join(pick) + f"\nСсылка для клиента (откроет чат с готовым текстом): https://t.me/@owner?text={msg}"
            "\nКлиент пишет время — «запиши <имя> на …» добавит визит.")


# ---------- 1293 промокоды, 686 налоги, 1242 сектора, 1269 инфлюенсеры ----------
def promo(shop: str) -> str:
    import live_tools
    raw = live_tools.lookup(f"{shop} промокод скидка {time.strftime('%Y')}")
    codes = sorted(set(re.findall(r"\b[A-Z0-9]{4,15}\b", raw)) - {"HTTP", "HTTPS", "IPHONE", "WWW", time.strftime("%Y")})
    return (f"Возможные промокоды {shop} (проверьте на кассе, многие просрочены): " + ", ".join(codes[:10])) if codes else \
        f"Рабочих промокодов {shop} не нашёл."


def turnover(month: str = "") -> str:
    """Подготовка к налогам: выручка по заказам «выдан» и ссылкам оплаты за месяц → CSV. Не декларация, а выгрузка для бухгалтера."""
    lt = time.localtime()
    mon = month or time.strftime("%Y-%m", time.localtime(time.time() - lt.tm_mday * 86400))
    rows = [o for o in O._load("orders") if o["t"].startswith(mon)]
    f = REPORTS / "tax" / f"turnover-{mon}.csv"
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["№", "дата", "клиент", "товар", "статус", "предоплата"])
        for o in rows:
            w.writerow([o["id"], o["t"][:10], o["name"], o["item"], o["status"], o["prepay"]])
    done = sum(1 for o in rows if o["status"] == "выдан")
    return (f"Оборот за {mon}: заказов {len(rows)}, выдано {done}. Таблица для бухгалтера: {f}. "
            "Суммы продаж добавьте в колонку (в заказах цена не всегда указана). Налоговую декларацию (my.soliq.uz) "
            "Альтрон не подаёт — вход и ЭЦП только у вас.")


def sectors() -> str:
    d = sales._load()
    txt = "\n".join(f"{L.get('name')}: " + " ".join(m["text"] for m in (L.get("msgs") or [])[-5:])[:200] for L in d.values())[:6000]
    if not txt:
        return "Клиентов пока нет."
    return _brain("Сгруппируй клиентов магазина телефонов по сферам/типам (частные, бизнес/опт, перекупщики, корпоративные, "
                  "студенты…) по их сообщениям. Для каждой группы: доля, что покупают, как им продавать. Коротко.\n\n" + txt, 600)


def influencers() -> str:
    """Узбекские техно-блогеры из списка конкурентов YouTube → кандидаты для рекламы + черновик предложения."""
    import yaml
    cfg = yaml.safe_load((ROOT / "config" / "competitors.yaml").read_text(encoding="utf-8"))
    snaps = sorted((ROOT / "memory" / "competitors").glob("*.json"))
    data = json.loads(snaps[-1].read_text(encoding="utf-8")) if snaps else {}
    rows = []
    for ch in cfg.get("channels", []):
        if ch.get("lang") != "uz":
            continue
        v = data.get(ch["id"], {})
        views = [x["views"] for x in v.get("videos") or [] if x.get("views")]
        med = sorted(views)[len(views) // 2] if views else 0
        rows.append((med, ch["name"], v.get("subs")))
    rows.sort(reverse=True)
    pitch = (f"Salom! {OWN.shop_desc()} — iPhone/Samsung do'koni. Sizning kanalingizda integratsiya "
             "qilmoqchimiz: 60–90 soniyali sharh + promokod. Narx va shartlaringizni yuborsangiz. " + OWN.contact("uz"))
    return ("Кандидаты (медиана просмотров):\n" + "\n".join(f"• {n}: ~{m:,} просм., подписчиков {s or '?'}".replace(",", " ")
                                                         for m, n, s in rows[:8]) +
            f"\n\nЧерновик предложения (отправьте сами):\n{pitch}")


# ---------- 870 утренний отчёт, 940 шеф штаба ----------
def morning_text() -> str:
    """Короткий утренний отчёт по бизнесу (для голоса morning.py — подключает jarvis-memory)."""
    d = sales._load()
    y = time.strftime("%F", time.localtime(time.time() - 86400))
    new = sum(1 for L in d.values() if (L.get("first") or "").startswith(y))
    hand = sum(1 for L in d.values() if L.get("status") == "handoff")
    dt = [x for x in O._load("debts") if not x["paid"] and x.get("due") and x["due"] <= time.strftime("%F")]
    vis = O.visits_text(time.strftime("%F"))
    parts = [f"Вчера новых клиентов {new}", f"ждут вашего ответа {hand}" if hand else "",
             f"просроченных долгов {len(dt)}" if dt else "",
             ("сегодня визиты: " + vis.replace("\n", "; ")) if not vis.startswith("Визитов нет") else ""]
    try:
        import content
        due = content.plan_check()
        if isinstance(due, dict) and due.get("due"):
            parts.append(f"по контент-плану сегодня {len(due['due'])}")
    except Exception:  # noqa: BLE001
        pass
    return ". ".join(p for p in parts if p) + "."


def chief() -> str:
    """Шеф штаба: один план дня из всех автопилотов (продажи, контент, канал, SEO) — что сделать хозяину, что сделает Альтрон."""
    blocks = [("Продажи", morning_text)]
    try:
        import content
        blocks.append(("Контент", lambda: content.plan_text(1)))
    except Exception:  # noqa: BLE001
        pass
    blocks += [("Риски", lambda: "\n".join(deal_risk(L.get("name")) for L in list(sales._load().values())[:0]) or ""),
               ("Склад", lambda: stock_text()[:400])]
    data = []
    for name, fn in blocks:
        try:
            data.append(f"## {name}\n{fn()}")
        except Exception as e:  # noqa: BLE001
            data.append(f"## {name}\n(нет данных: {str(e)[:60]})")
    raw = "\n\n".join(data)
    plan = _brain("Ты шеф штаба владельца магазина телефонов и YouTube-канала. По данным ниже дай план дня: "
                  f"3 дела {OWN.name('dat')} (самое важное первым), 3 дела, которые Альтрон сделает сам (черновики, монтаж, отчёты), "
                  "1 риск. Коротко, по-русски.\n\n" + raw[:6000], 600)
    return plan


# ---------- голос / чат ----------
TAX_W = r"(?:оборот\s+за|\bналог\w*\s+(?:магазин\w*|бизнес\w*|за\s+(?:месяц|\d{4}))|(?:подготов\w*|выгрузк\w*|выгрузи)\s+(?:к|для|по)\s+налог|для\s+бухгалтер)"
HINT = re.compile(r"карточк\w*\s+(?!товар|банк|игр|памят|сим|продукт|магазин|для\b|в\b|на\b|с\b|из\b)\S|склей\s+клиент|аналитик\w*\s+диалог|воронк|прогноз\s+продаж|риск\s+сделк|приход\s+\d|"
                  r"продал\s+\S|остатки|сообщи\s+\S+\s+когда|напомни\s+должник|оцени\s+звонок|обогати|найди\s+почт|"
                  r"холодн\w*\s+письм|ссылк\w*\s+(на\s+)?оплат|забронируй\s+столик|ссылк\w*\s+для\s+записи|промокод|"
                  r"(?:оборот\s+за|\bналог\w*\s+(?:магазин\w*|бизнес\w*|за\s+(?:месяц|\d{4}))|(?:подготов\w*|выгрузк\w*|выгрузи)\s+(?:к|для|по)\s+налог|для\s+бухгалтер)|блогер\w*\s+для\s+реклам|инфлюенсер|анализ\s+клиентов|утренн\w*\s+отч[её]т\s+по\s+бизнес|"
                  r"шеф\s+штаба|план\s+дня\s+бизнес", re.I)


def handle(text: str, low: str, state: dict) -> str | None:
    if not HINT.search(low):
        return None
    if m := re.search(r"склей\s+клиента?\s+(\S+)\s+с\s+(\S+)", low):
        return link(m.group(1), m.group(2))
    if m := re.search(r"карточк\w*\s+(?:клиента\s+)?(?!товар|банк|игр|памят|сим|продукт|магазин|для\b|в\b|на\b|с\b|из\b)(\S+)", low):   # 21.12 hunt-b: «карточку товара/банка» — не CRM
        auto_link()
        return card(m.group(1))
    if "диалог" in low:
        return dialog_text()
    if "воронк" in low:
        return funnel()
    if "прогноз" in low:
        return forecast()
    if m := re.search(r"риск\s+сделк\w*\s+(\S+)", low):
        return deal_risk(m.group(1))
    if m := re.search(r"приход\s+(\d+)\s+(.+)", low):
        return _stock_change(m.group(2), int(m.group(1)))
    if m := re.search(r"продал\w*\s+(?:(\d+)\s+)?(.+)", low):
        return _stock_change(m.group(2), -int(m.group(1) or 1))
    if re.search(r"(?:^|покажи\s+|какие\s+)остатки(?:\s+(?:на\s+склад\w*|товар\w*|телефон\w*|в\s+прайс\w*|в\s+магазин\w*))?\s*\??$", low.strip(" .!")):   # 21.12 hunt-b
        return stock_text()
    if m := re.search(r"сообщи\s+(\S+)\s+когда\s+(?:будет|появится|при[её]дет)\s+(.+)", low):
        return wait_add(m.group(1), m.group(2))
    if "должник" in low:
        return debt_reminders()
    if m := re.search(r"оцени\s+звонок\s+(\S+)", text, re.I):
        return call_score(m.group(1))
    if m := re.search(r"обогати\s+(\S+)", low):
        return enrich(m.group(1))
    if "почт" in low and (urls := re.findall(r"https?://\S+", text)):
        return find_emails(urls)
    if m := re.search(r"холодн\w*\s+письм\w*\s+(?:для\s+)?(.+)", text, re.I):
        return cold_email(m.group(1))
    if m := re.search(r"оплат\w*\s+(?:для\s+)?(\S+)\s+([\d\s.,]+\s*(?:млн|тыс)?)", low):
        return pay_link(m.group(1), m.group(2))
    if m := re.search(r"забронируй\s+столик\s+в\s+(.+?)\s+(\+\d[\d\s-]{8,})\s+на\s+(\S+)\s+на\s+(\d+)", text, re.I):
        place, num, when, ppl = m.group(1), re.sub(r"[\s-]", "", m.group(2)), m.group(3), m.group(4)
        if not O.twilio_ready():
            return book_call(place, num, when, ppl)
        state["pending"] = (f"позвонить в {place}", lambda: book_call(place, num, when, ppl), time.time(), "send:call", "high")
        return f"Позвонить в {place} ({num}) и забронировать столик на {ppl} на {when}? «да» / «нет»."
    if "для записи" in low:
        return booking_link()
    if m := re.search(r"промокод\w*\s+(.+)", low):
        return promo(m.group(1))
    if re.search(TAX_W, low):   # 21.12 hunt-b: «аналог», «какой налог на машину» — не выгрузка для бухгалтера
        m = re.search(r"(\d{4}-\d{2})", low)
        return turnover(m.group(1) if m else "")
    if re.search(r"блогер|инфлюенсер", low):
        return influencers()
    if "анализ клиентов" in low:
        return sectors()
    if "утренн" in low:
        return morning_text()
    if re.search(r"шеф\s+штаба|план\s+дня", low):
        return chief()
    return None


def selftest() -> bool:
    import tempfile
    keep = {k: getattr(sales, k) for k in ("CRM", "LEADS", "DEMAND", "PRICES", "PRICES_URL")}
    g = globals()
    keep_g = {k: g[k] for k in ("_brain", "REPORTS", "KEYS", "_push")}
    tmp = Path(tempfile.mkdtemp())
    pushed: list = []
    import tg_business as TB
    keep_tb = (TB.queue_draft, TB.load)
    TB.queue_draft = lambda *a, **k: pushed.append(("draft", a)) or "d1"      # реальным клиентам/хозяину ничего
    TB.load = lambda: {"conns": {"C1": 42}}
    try:
        sales.CRM, sales.LEADS, sales.DEMAND = tmp, tmp / "l.json", tmp / "d.jsonl"
        sales.PRICES, sales.PRICES_URL = tmp / "p.csv", tmp / "u.txt"
        sales._cache.update(t=0, rows=[])
        sales.PRICES.write_text("# x\n" + ",".join(sales.COLS) + "\niPhone 17,256GB,,new,,15000000,0,,,\n", encoding="utf-8")
        g.update(_brain=lambda p, max_tokens=700: "ok", REPORTS=tmp / "rep", KEYS=tmp / "keys",
                 _push=lambda t: pushed.append(t))
        st: dict = {}
        h = lambda t: handle(t, t.lower(), st) or ""  # noqa: E731
        sales.touch("tg", 1, "Ali", "iPhone 17 256gb bormi? +998 90 123 45 67")
        sales.touch("ig", "ali_ig", "ali_ig", "narxi qancha? telefonim +998901234567, qimmat emasmi")
        ok = [auto_link() == 2 and "tg" in card("ali") and "ig" in card("ali")]
        ok.append("цена" in dialog_text() and "недовольных 1" in dialog_text())
        ok.append("лидов 2" in funnel())
        ok.append("Прогноз" in forecast())
        ok.append("Риск сделки" in deal_risk("ali_ig") and "конкурент" in deal_risk("ali_ig"))
        ok.append("Запомнил" in h("сообщи Ali когда будет iphone 17 256"))
        r = h("приход 3 iphone 17 256")
        ok.append("было 0, стало 3" in r and "ali" in r.lower() and any(x[0] == "draft" for x in pushed if isinstance(x, tuple)))
        ok.append("стало 2" in h("продал iphone 17 256"))
        ok.append("нужен ключ" in h("ссылка на оплату Ali 15 млн"))
        (tmp / "keys" / "Payme").mkdir(parents=True)
        (tmp / "keys" / "Payme" / "merchant_id.txt").write_text("abc")
        ok.append("checkout.paycom.uz" in pay_link("Ali", "15 млн"))
        O.debt_add("Ali", "2 млн", "через 0 дней")
        pushed.clear()
        ok.append("Черновики" in h("напомни должникам"))
        ok.append(not OWN.shop("telegram") or "t.me/" + OWN.shop("telegram").lstrip("@") in h("ссылка для записи"))
        ok.append("нужен ключ" in h("забронируй столик в Афсона +998712000000 на 19:00 на 4"))
        ok.append("Оборот" in h("оборот за 2026-12"))
        ok.append(handle("привет", "привет", st) is None)
        return all(ok)
    finally:
        for k, v in keep.items():
            setattr(sales, k, v)
        sales._cache.update(t=0, rows=[])
        g.update(keep_g)
        TB.queue_draft, TB.load = keep_tb


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    print("OK" if selftest() else "FAIL")

"""Продажи, второй круг: заметки и заказы в CRM, долги и счета, запись на визит, дожим, ресёрч, лиды из комментариев,
итоги звонков и звонки через Twilio, дневной автопилот продаж.

Всё, что уходит клиенту, — только черновик → «да» хозяина. Деньги Альтрон не проводит (счёт — текст/ссылка мерчанта).
Данные: memory/crm/{orders,debts,visits}.json, заметки — в карточке лида (sales.py).

Фразы: «заметка к Али: хочет синий», «заказ: Али iPhone 17 256 чёрный предоплата 100$», «заказы», «заказ Али выдан»,
«Али должен 2 млн до 15 декабря», «долги», «Али вернул долг», «счёт для Али iPhone 17 15 млн»,
«запиши Али на завтра в 15:00», «визиты», «дожми лидов» (черновики), «пробей конкурента texnomart»,
«найди лиды куплю iphone», «итоги звонка ~/Downloads/call.m4a», «позвони +998… скажи: …», «автопилот продаж».
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import sales
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = sales.ROOT
CRM = sales.CRM
KEYS = Path(str(OWN.api_dir()))
INVOICES = ROOT / "reports" / "invoices"


def _f(name: str) -> Path:
    return sales.CRM / f"{name}.json"


def _load(name: str) -> list:
    try:
        return json.loads(_f(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(name: str, d: list) -> None:
    sales.CRM.mkdir(parents=True, exist_ok=True)
    _f(name).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _brain(prompt: str, max_tokens: int = 800) -> str:
    import open_brain as OB
    return OB.chat("notes", [{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0.3)[0]


def _lead_key(name: str) -> str | None:
    return sales._by_name(name)


# ---------- заметки ----------
def note(name: str, text: str) -> str:
    with sales._lock:
        d = sales._load()
        k = sales._by_name(name)
        if not k:
            k = sales.key("manual", name.strip().lower())
            d[k] = {"channel": "manual", "chat": name.strip(), "name": name.strip(), "first": time.strftime("%F %T"),
                    "status": "talking", "need": {}, "msgs": [], "notes": []}
        d[k].setdefault("notes", []).append({"t": time.strftime("%F %T"), "text": text[:500]})
        d[k]["last"] = time.strftime("%F %T")
        sales._save(d)
    return f"Записал в карточку {d[k]['name']}: {text[:80]}"


# ---------- заказы ----------
def order_add(text: str) -> str:
    m = re.match(r"\s*([A-Za-zА-Яа-яЁёʻ'’\-]+)\s+(.+)", text)
    if not m:
        return "Скажите так: «заказ: Али iPhone 17 256 чёрный предоплата 100$»."
    name, rest = m.group(1), m.group(2)
    pre = re.search(r"(предоплат\w*|аванс|oldindan)\s*[:—-]?\s*([\d\s.,]+\s*(\$|сум|млн|тыс|so'?m)?)", rest, re.I)
    o = _load("orders")
    oid = max([x["id"] for x in o] or [0]) + 1
    o.append({"id": oid, "name": name, "item": re.sub(r"(предоплат|аванс|oldindan).*", "", rest, flags=re.I).strip(),
              "prepay": pre.group(2).strip() if pre else "", "status": "новый", "t": time.strftime("%F %T")})
    _save("orders", o)
    note(name, f"заказ №{oid}: {rest}")
    return f"Заказ №{oid}: {name} — {o[-1]['item']}" + (f", предоплата {o[-1]['prepay']}" if pre else "") + "."


def orders_text(all_: bool = False) -> str:
    o = [x for x in _load("orders") if all_ or x["status"] not in ("выдан", "отменён")]
    return "\n".join(f"№{x['id']} {x['name']}: {x['item']} — {x['status']}" + (f", предоплата {x['prepay']}" if x["prepay"] else "")
                     for x in o[-20:]) or "Открытых заказов нет."


def order_status(name: str, status: str) -> str:
    o = _load("orders")
    hit = [x for x in o if x["name"].lower() == name.lower() or str(x["id"]) == name] if name else []
    if not hit:
        return f"Заказа «{name}» нет."
    hit[-1]["status"] = status
    _save("orders", o)
    if status == "выдан":
        sales.set_status(hit[-1]["name"], "won")
    return f"Заказ №{hit[-1]['id']} ({hit[-1]['name']}): {status}."


# ---------- долги и счета ----------
MONTHS = {"январ": 1, "феврал": 2, "март": 3, "апрел": 4, "ма": 5, "июн": 6, "июл": 7, "август": 8, "сентябр": 9,
          "октябр": 10, "ноябр": 11, "декабр": 12}


def _date(s: str) -> str:
    m = re.search(r"(\d{1,2})\s*(январ\w*|феврал\w*|март\w*|апрел\w*|ма[йя]\w*|июн\w*|июл\w*|август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)", s, re.I)
    if m:
        mon = next(v for k, v in MONTHS.items() if m.group(2).lower().startswith(k))
        y = time.localtime().tm_year + (1 if mon < time.localtime().tm_mon else 0)
        return f"{y}-{mon:02d}-{int(m.group(1)):02d}"
    m = re.search(r"через\s+(\d+)\s*(дн|день|недел)", s, re.I)
    if m:
        days = int(m.group(1)) * (7 if m.group(2).startswith("недел") else 1)
        return time.strftime("%F", time.localtime(time.time() + days * 86400))
    if "завтра" in s.lower():
        return time.strftime("%F", time.localtime(time.time() + 86400))
    return ""


def debt_add(name: str, amount: str, rest: str = "") -> str:
    d = _load("debts")
    d.append({"name": name, "amount": amount.strip(), "due": _date(rest), "t": time.strftime("%F"), "paid": False})
    _save("debts", d)
    note(name, f"долг {amount} до {d[-1]['due'] or '?'}")
    return f"Записал: {name} должен {amount}" + (f" до {d[-1]['due']}" if d[-1]["due"] else "") + "."


def debts_text() -> str:
    today = time.strftime("%F")
    d = [x for x in _load("debts") if not x["paid"]]
    return "\n".join(f"• {x['name']}: {x['amount']}" + (f" до {x['due']}" + (" ⚠️ просрочен" if x["due"] and x["due"] < today else "")
                                                         if x["due"] else "") for x in d) or "Долгов нет."


def debt_paid(name: str) -> str:
    d = _load("debts")
    hit = [x for x in d if x["name"].lower() == name.lower() and not x["paid"]]
    if not hit:
        return f"Открытого долга «{name}» нет."
    for x in hit:
        x["paid"] = True
        x["paid_t"] = time.strftime("%F")
    _save("debts", d)
    return f"Отметил: {name} рассчитался."


def invoice(name: str, item: str, amount: str) -> str:
    """Счёт-текст (и ссылка Payme/Click, если хозяин положит ключ мерчанта — тогда только ссылка, оплату проводит клиент)."""
    INVOICES.mkdir(parents=True, exist_ok=True)
    n = len(list(INVOICES.glob("*.txt"))) + 1
    link = ""
    mid = (KEYS / "Payme" / "merchant_id.txt")
    if mid.exists():
        import base64
        num = (re.match(r"\s*([\d\s\u00a0.,]+)", amount) or re.match("", "")).group(0).strip().replace("\u00a0", " ")
        try:   # 21.12 hunt-f HF14: «1,5 млн» было 15 млн (запятая выбрасывалась); «$» шёл в Payme как сумы
            val = float(num.replace(" ", "")) if re.fullmatch(r"\d{1,3}(?: \d{3})+", num) else float(num.replace(" ", "").replace(",", "."))
        except ValueError:
            val = 0.0
        amt = round(val * (1_000_000 if "млн" in amount else 1000 if "тыс" in amount else 1) * 100)
        if amt > 0 and "$" not in amount:
            link = "https://checkout.paycom.uz/" + base64.b64encode(
                f"m={mid.read_text().strip()};ac.order_id={n};a={amt}".encode()).decode()
    txt = (f"Счёт №{n} от {time.strftime('%d.%m.%Y')}\n{OWN.shop_line() or 'Мой магазин'}\n"
           f"Клиент: {name}\nТовар: {item}\nСумма: {amount}\n" + (f"Оплата: {link}\n" if link else "Оплата: в магазине / перевод по реквизитам у продавца\n"))
    f = INVOICES / f"{time.strftime('%F')}-{n}-{re.sub(r'[^\w]+', '_', name)}.txt"
    f.write_text(txt, encoding="utf-8")
    return txt + f"\nФайл: {f}" + ("" if link else "\n(Payme принимает только сумы — ссылку не делал.)" if mid.exists() else
                                    f"\n(Ссылка на оплату Payme — готово, нужен ключ: merchant_id в {OWN.api_dir()}/Payme/merchant_id.txt)")


# ---------- визиты ----------
def visit_add(name: str, when_text: str, real_calendar: bool = True) -> str:
    day = _date(when_text) or (time.strftime("%F") if "сегодня" in when_text.lower() else "")
    tm = re.search(r"(\d{1,2})[:.](\d{2})|в\s+(\d{1,2})\b", when_text)
    hh = f"{int(tm.group(1) or tm.group(3)):02d}:{tm.group(2) or '00'}" if tm else ""
    v = _load("visits")
    v.append({"name": name, "day": day, "time": hh, "t": time.strftime("%F %T")})
    _save("visits", v)
    note(name, f"визит {day} {hh}")
    cal = ""
    if real_calendar:
        try:
            import apple_pim
            cal = " " + apple_pim.add_event(f"встреча с клиентом {name} {when_text}")
        except Exception:  # noqa: BLE001
            cal = ""
    return f"Записал визит: {name} — {day or '?'} {hh}.{cal}"


def visits_text(day: str | None = None) -> str:
    v = [x for x in _load("visits") if x["day"] >= time.strftime("%F") and (not day or x["day"] == day)]
    v.sort(key=lambda x: (x["day"], x["time"]))
    return "\n".join(f"• {x['day']} {x['time']} — {x['name']}" for x in v[:20]) or "Визитов нет."


# ---------- дожим (follow-up) ----------
FOLLOW_PROMPT = """Ты продавец магазина телефонов «МАГАЗИН». Клиент писал, но замолчал больше суток.
Напиши ОДНО короткое (1–2 предложения) тёплое сообщение-напоминание на языке клиента ({lang}), без давления, без новых цен,
скидок и обещаний (если цены нет в прайсе ниже — не называй). Можно спросить, актуально ли ещё.
Клиент хотел: {want}
Прайс: {price}
Последние сообщения клиента: {last}
Ответ — только текст сообщения.""".replace("«МАГАЗИН»", OWN.shop_desc())


def followups(max_n: int = 10) -> list[dict]:
    """Черновики дожима тёплым молчащим лидам. Кладутся в tg_business как обычные черновики (кнопки «Отправить / Не надо»)."""
    since = time.strftime("%F %T", time.localtime(time.time() - 86400))
    old = time.strftime("%F %T", time.localtime(time.time() - 7 * 86400))
    d = sales._load()
    out = []
    for k, L in d.items():
        n = L.get("need") or {}
        if L.get("status") != "talking" or n.get("stage") not in ("warm", "hot") or not (old < (L.get("last") or "") < since):
            continue
        if L.get("followup_t", 0) > time.time() - 3 * 86400:
            continue
        last = [m["text"] for m in L.get("msgs") or [] if m["who"] == "in"][-3:]
        import tg_business as TB
        lg = TB.lang(" ".join(last) or "салом")
        want = " ".join(str(n.get(x, "")) for x in ("model", "memory", "color")).strip()
        txt = _brain(FOLLOW_PROMPT.format(lang=TB.LANG_NAME[lg], want=want or "?", price=sales.facts_for(want) or "нет",
                                          last=" / ".join(last)[:400]), 200).strip().strip("«»\"")
        txt = TB.deslop(txt)
        try:
            import security as S
            if S.check_draft(txt, " ".join(last), sales.facts_for(want)).get("escalate"):
                continue
        except Exception:  # noqa: BLE001
            pass
        out.append({"key": k, "channel": L["channel"], "chat": L["chat"], "name": L.get("name"), "text": txt})
        L["followup_t"] = time.time()
        if len(out) >= max_n:
            break
    with sales._lock:
        cur = sales._load()
        for r in out:
            if r["key"] in cur:
                cur[r["key"]]["followup_t"] = time.time()
        sales._save(cur)
    return out


def followups_to_drafts(rows: list[dict]) -> str:
    import tg_business as TB
    conns = list((TB.load().get("conns") or {}).keys())
    n = 0
    for r in rows:
        if r["channel"] == "tg" and conns:
            TB.queue_draft(conns[0], r["chat"], r["name"], r["text"], head="🔁 Дожим (молчит больше суток)\n")
            n += 1
    ig = [r for r in rows if r["channel"] == "ig"]
    msg = f"Черновиков дожима: {n} (в Telegram с кнопками «Отправить»)."
    if ig:
        msg += " Instagram: " + "; ".join(f"@{r['name']}: {r['text'][:80]}" for r in ig[:5]) + \
               " — в директ можно только в течение 24 ч после сообщения клиента (правило Meta), отправьте вручную."
    return msg


# ---------- ресёрч и поиск лидов ----------
def research(name: str) -> str:
    import live_tools
    raw = live_tools.lookup(f"{name} Ташкент магазин телефонов цены отзывы instagram telegram")
    try:
        import security as S
        raw = S.wrap_external(raw, "web")
    except Exception:  # noqa: BLE001
        pass
    s = _brain(f"Коротко (6–8 строк) по данным ниже: кто такой «{name}», где находится, чем торгует, цены/акции если есть, "
               f"соцсети, сильные/слабые стороны против My Shop. Только из данных.\n\n{raw[:6000]}", 600)
    f = sales.CRM / "research" / (re.sub(r"[^\w-]+", "_", name)[:50] + ".md")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"# {name} ({time.strftime('%F')})\n\n{s}\n", encoding="utf-8")
    return s + f"\n\nСохранил: {f}"


def find_leads(query: str = "") -> str:
    """Публичные объявления «куплю …» (OLX, открытые Telegram-каналы) — список ссылок для хозяина. Сами никому не пишем."""
    import live_tools
    raw = live_tools.lookup(f"{query} site:olx.uz OR site:t.me")
    links = re.findall(r"https?://(?:www\.)?(?:olx\.uz|t\.me)/\S+", raw)
    return ("Нашёл публичные запросы (проверьте сами, пишем только если человек сам просил предложения):\n" +
            "\n".join(f"• {u.rstrip(').,')}" for u in dict.fromkeys(links)[:15])) if links else \
        "Свежих публичных «куплю…» не нашёл. Лиды из своих комментариев YouTube/Instagram собираю сам."


LEAD_RX = re.compile(r"narx\w*|нарх|цен[аы]|сколько|qancha|канча|қанча|bormi|есть\s+ли|в\s+наличии|куплю|olaman|nasiya|рассрочк|"
                     r"manzil|адрес|где\s+(вы|магазин)|qayerda", re.I)


def capture_yt_leads(n_videos: int = 4) -> int:
    """Комментарии на своих видео YouTube с вопросом о цене/наличии → лиды в CRM (yt-dlp, без ключа)."""
    import subprocess
    import yt_pack
    r = subprocess.run([yt_pack.YTDLP, OWN.shop("youtube"), "--flat-playlist", "--playlist-end",
                        str(n_videos), "--print", "id"], capture_output=True, text=True, timeout=120)
    seen_f = sales.CRM / "yt_comments_seen.json"
    try:
        seen = set(json.loads(seen_f.read_text()))
    except (OSError, ValueError):
        seen = set()
    added = 0
    for vid in r.stdout.split():
        j = subprocess.run([yt_pack.YTDLP, f"https://youtu.be/{vid}", "--skip-download", "--write-comments", "-J",
                            "--extractor-args", "youtube:max_comments=60,all,0"], capture_output=True, text=True, timeout=180)
        try:
            cs = json.loads(j.stdout or "{}").get("comments") or []
        except ValueError:
            continue
        for c in cs:
            if c.get("id") in seen or c.get("author_is_uploader"):
                continue
            seen.add(c.get("id"))
            if LEAD_RX.search(c.get("text") or ""):
                sales.touch("yt", c.get("author_id") or c.get("author"), c.get("author", "?"), c.get("text", ""))
                added += 1
    sales.CRM.mkdir(parents=True, exist_ok=True)
    seen_f.write_text(json.dumps(sorted(seen)[-5000:]))
    return added


# ---------- звонки ----------
def call_summary(path: str) -> str:
    import tempfile
    import shorts
    p = Path(path).expanduser()
    if not p.exists():
        return f"Нет файла {p}."
    with tempfile.TemporaryDirectory() as d:
        segs = shorts.transcribe(p, Path(d)).get("segments") or []
    text = " ".join(s["text"] for s in segs)[:8000]
    if not text:
        return "В записи не расслышал речь."
    raw = _brain("Итоги звонка магазина телефонов. Верни ТОЛЬКО JSON: {\"client\": имя или \"\", \"want\": что хочет, "
                 "\"agreed\": о чём договорились, \"next\": следующий шаг и когда, \"mood\": тёплый/холодный}\n\n" + text, 400)
    import llm_pool as P
    j = P.parse_json(raw) or {}
    if not isinstance(j, dict):
        j = {}
    if j.get("client"):
        note(j["client"], f"звонок: хочет {j.get('want', '')}; договорились: {j.get('agreed', '')}; дальше: {j.get('next', '')}")
    return "\n".join(f"{k}: {v}" for k, v in j.items() if v) or text[:500]


def twilio_ready() -> bool:
    return all((KEYS / "Twilio" / f).exists() for f in ("sid.txt", "token.txt", "from.txt"))


def call(number: str, say: str) -> str:
    """Исходящий звонок с озвученным текстом (Twilio). Только после «да». Входящие и разговор ИИ — нужен публичный адрес."""
    if not twilio_ready():
        return f"Готово, нужен ключ: Twilio sid.txt, token.txt, from.txt в {OWN.api_dir()}/Twilio/."
    import httpx
    from xml.sax.saxutils import escape
    sid, tok, frm = ((KEYS / "Twilio" / f).read_text().strip() for f in ("sid.txt", "token.txt", "from.txt"))
    r = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", auth=(sid, tok), timeout=30,
                   data={"To": number, "From": frm, "Twiml": f'<Response><Say language="ru-RU">{escape(say)}</Say></Response>'})
    r.raise_for_status()
    try:
        import security as S
        S.undo.record(f"звонок {number}", None, kind="send")
    except Exception:  # noqa: BLE001
        pass
    return f"Звоню {number}."


# ---------- автопилот дня ----------
def autopilot_day() -> str:
    """Воронка за день: лиды из комментариев → квалификация (уже в CRM) → черновики дожима → сводка. Ничего не шлёт сам."""
    parts = []
    try:
        parts.append(f"Новых лидов из комментариев YouTube: {capture_yt_leads()}")
    except Exception as e:  # noqa: BLE001
        parts.append(f"Комментарии YouTube: {str(e)[:60]}")
    try:
        parts.append(followups_to_drafts(followups()))
    except Exception as e:  # noqa: BLE001
        parts.append(f"Дожим: {str(e)[:60]}")
    dt = [x for x in _load("debts") if not x["paid"] and x.get("due") and x["due"] <= time.strftime("%F")]
    if dt:
        parts.append("Сроки долгов: " + ", ".join(f"{x['name']} {x['amount']}" for x in dt))
    tv = visits_text(time.strftime("%F", time.localtime(time.time() + 86400)))
    if not tv.startswith("Визитов нет"):
        parts.append("Завтра визиты:\n" + tv)
    return "\n".join(parts)


def digest_extra() -> str:
    """Добавка к вечерней сводке sales.evening_digest."""
    out = []
    o = [x for x in _load("orders") if x["status"] not in ("выдан", "отменён")]
    if o:
        out.append(f"Открытых заказов: {len(o)}")
    d = [x for x in _load("debts") if not x["paid"]]
    if d:
        out.append("Долги: " + ", ".join(f"{x['name']} {x['amount']}" for x in d[:6]))
    tv = visits_text(time.strftime("%F", time.localtime(time.time() + 86400)))
    if not tv.startswith("Визитов нет"):
        out.append("Завтра визиты:\n" + tv)
    return "\n".join(out)


# ---------- голос / чат ----------
HINT = re.compile(r"заметк\w*\s+к|заказ|долг|должен|qarz|сч[её]т\s+для|запиши\s+\S+\s+на|визит|дожм|дожим|пробей|ресерч|ресёрч|"
                  r"найди\s+лид|итоги?\s+звонка|позвони\s+\+|автопилот\s+продаж", re.I)


_NOT_NAME = {"я", "ты", "он", "она", "оно", "мы", "вы", "они", "кто", "это", "этот", "эта", "каждый", "никто", "все", "всё", "меня", "тебя",
             "его", "её", "ее", "нас", "вас", "их", "себя", "мне", "задачу", "напоминание", "встречу", "заметку", "мысль", "идею", "в", "во",
             "текст", "видео", "звук", "голос", "экран", "файл", "сюда", "туда", "тут", "там", "что", "ничего", "всех",
             "уже", "ещё", "еще", "не", "мой", "моя", "моё", "мое", "наш", "наша", "уж", "тоже", "же", "и", "а", "но", "на", "из", "с", "вот"}


def handle(text: str, low: str, state: dict) -> str | None:
    if not HINT.search(low):
        return None
    if m := re.match(r"\s*заметк\w*\s+к\s+(\S+?)\s*[:—-]\s*(.+)", text, re.I):
        return note(m.group(1), m.group(2))
    if m := re.match(r"\s*заказ\s*[:—-]\s*(.+)", text, re.I):
        return order_add(m.group(1))
    if m := re.search(r"заказ\w*\s+(\S+)\s+(выдан|готов|приех\w*|отмен\w*|в пути)", low):
        st = {"готов": "готов", "в пути": "в пути"}.get(m.group(2), "выдан" if m.group(2) == "выдан" else
                                                       "отменён" if m.group(2).startswith("отмен") else "приехал")
        if m.group(1) not in _NOT_NAME:   # 21.12 hunt-f HF20: «мой заказ уже в пути» → было «Заказа «уже» нет.»
            return order_status(m.group(1), st)
    if re.fullmatch(r"\s*(покажи\s+)?заказы\s*", low):
        return orders_text()
    if (m := re.search(r"(\S+)\s+(вернул|отдал|закрыл|погасил)\s+долг", low)) and m.group(1) not in _NOT_NAME:
        return debt_paid(m.group(1))   # 21.12 hunt-f HF20: «я вернул долг» → было «Открытого долга «я» нет.»
    if m := re.match(r"\s*(\S+)\s+(?:должен|qarz)\s+([\d\s.,]+\s*(?:млн|тыс|\$|сум|so'?m|mln|ming|долл\w*|usd|евро|руб\w*)?)(.*)", text, re.I):
        # 21.12 hunt-f HF12: «я должен 5 минут поспать», «ты должен 2 раза проверить» записывались долгом клиента
        if not (m.group(1).lower() in _NOT_NAME or re.match(r"\s*(?:раз\w*|минут\w*|час\w*|секунд\w*|дн\w*|день|недел\w*|месяц\w*|"
                                                                  r"лет|год\w*|процент\w*|%|км|шаг\w*|штук\w*|страниц\w*|задач\w*|балл\w*)\b", m.group(3), re.I)):
            return debt_add(m.group(1), m.group(2), m.group(3))
    if re.fullmatch(r"\s*(покажи\s+)?(долги|кто\s+должен)\s*", low):
        return debts_text()
    # 21.12 hunt-f HF14: «iPhone 17 1,5 млн» — сумма была «17 1,5 млн», товар «iPhone», ссылка Payme на 1,7 млрд
    if m := re.match(r"\s*сч[её]т\s+для\s+(\S+)\s+(.+?)\s+((?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+(?:[.,]\d+)?)\s*(?:млн|тыс\w*|\$|сум)?)\s*$", text, re.I):
        return invoice(m.group(1), m.group(2), m.group(3))
    m = re.match(r"\s*запиши\s+(\S+)\s+на\s+(.+)", text, re.I)
    # 21.12 hunt-f HF13: «запиши меня на стрижку», «запиши это на диктофон» — не визит клиента (и не событие в календаре)
    if m and m.group(1).lower() not in _NOT_NAME and m.group(1)[:1].isupper():
        return visit_add(m.group(1), m.group(2))
    if re.fullmatch(r"\s*(покажи\s+)?визиты\s*", low):
        return visits_text()
    if re.search(r"дожм|дожим", low):
        return followups_to_drafts(followups())
    if m := re.search(r"(?:пробей|ресерч|ресёрч)\s+(?:конкурента\s+|компанию\s+)?(.+)", low):
        return research(m.group(1))
    if m := re.search(r"найди\s+лид\w*\s*(.*)", low):
        return find_leads(m.group(1) or "куплю iphone ташкент")
    if m := re.search(r"итоги?\s+звонка\s+(\S+)", text, re.I):
        return call_summary(m.group(1))
    if m := re.search(r"позвони\s+(\+\d[\d\s-]{8,})\s*(?:и\s+)?(?:скажи|сообщи)\s*[:—-]?\s*(.+)", text, re.I):
        num, say = re.sub(r"[\s-]", "", m.group(1)), m.group(2)
        if not twilio_ready():
            return call(num, say)
        state["pending"] = (f"позвонить {num}", lambda: call(num, say), time.time(), "send:call", "high")
        return f"Позвонить {num} и сказать «{say[:100]}»? Скажите «да» или «нет»."
    if "автопилот продаж" in low:
        return autopilot_day()
    return None


def selftest() -> bool:
    import tempfile
    saved = {k: getattr(sales, k) for k in ("CRM", "LEADS", "DEMAND", "PRICES", "PRICES_URL")}
    g = globals()
    saved_g = {k: g[k] for k in ("_brain", "INVOICES", "KEYS")}
    tmp = Path(tempfile.mkdtemp())
    try:
        sales.CRM, sales.LEADS, sales.DEMAND = tmp, tmp / "l.json", tmp / "d.jsonl"
        sales.PRICES, sales.PRICES_URL = tmp / "p.csv", tmp / "u.txt"
        sales._cache.update(t=0, rows=[])
        g.update(_brain=lambda p, max_tokens=800: "Salom! iPhone hali kerakmi?", INVOICES=tmp / "inv", KEYS=tmp / "keys")
        st: dict = {}
        h = lambda t: handle(t, t.lower(), st) or ""  # noqa: E731
        ok = ["Записал" in h("заметка к Али: хочет синий")]
        ok.append("№1" in h("заказ: Али iPhone 17 256 чёрный предоплата 100$") and "предоплата 100$" in orders_text())
        ok.append("выдан" in h("заказ Али выдан") and orders_text() == "Открытых заказов нет.")
        ok.append("должен 2 млн" in h("Вали должен 2 млн до 15 декабря") and "Вали" in debts_text())
        ok.append("рассчитался" in h("вали вернул долг") and debts_text() == "Долгов нет.")
        ok.append("Счёт №1" in h("счёт для Али iPhone 17 15 млн") and "нужен ключ" in h("счёт для Али iPhone 17 15 млн"))
        ok.append("Записал визит" in visit_add("Али", "завтра в 15:00", real_calendar=False) and "15:00" in visits_text())
        sales.touch("tg", 7, "Bek", "iPhone 16 Pro 256gb bormi?")
        with sales._lock:
            d = sales._load()
            d["tg:7"]["last"] = time.strftime("%F %T", time.localtime(time.time() - 2 * 86400))
            d["tg:7"]["need"]["stage"] = "warm"
            sales._save(d)
        f = followups()
        ok.append(len(f) == 1 and f[0]["name"] == "Bek" and followups() == [])
        ok.append("нужен ключ" in h("позвони +998901234567 скажи: заказ готов"))
        ok.append(handle("привет", "привет", st) is None)
        return all(ok)
    finally:
        for k, v in saved.items():
            setattr(sales, k, v)
        sales._cache.update(t=0, rows=[])
        g.update(saved_g)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    print("OK" if selftest() else "FAIL")

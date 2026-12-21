#!/usr/bin/env python3
"""Альтрон-фрилансер: заказы на сайты (2026-12-06).

Роли: Альтрон ищет заказы и делает сайты; Claude проверяет качество и даёт ссылку на превью;
хозяин регистрируется на бирже сам и жмёт «Да» на каждую отправку.

Поток:
  1) раз в день search(): открытые страницы без входа — Kwork (биржа, JSON на странице), FL.ru (RSS),
     публичные Telegram-каналы (t.me/s/<канал>, список в memory/freelance/config.json).
  2) топ-5 по бюджету и «подходит ли нам» → черновик отклика → Telegram с кнопками «Да»/«Нет» (fl:y/fl:n).
  3) «Да» → build(): сайт в projects/freelance/<заказ>/ (index.html одним файлом) → check() (вёрстка,
     мобильный, вес, скорость; скриншоты Chrome) → Telegram «Отправить клиенту?» (fl:ok/fl:no).
  4) второе «Да» → пакет для клиента (текст + zip) уходит хозяину; на бирже его отправляет хозяин сам
     (Альтрон не входит в чужие аккаунты и не пишет клиентам без «Да»).

CLI (главный чат): list --new | approve <id> | reject <id> | deliver <id> | queue
CLI: freelance.py search [--send] | build <id> | revise <id> <замечания> | check <id> | test | list | --daemon | selftest
"""
from __future__ import annotations

import html as H
import json
import math
import os
import re
import sys
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
MEM = ROOT / "memory" / "freelance"
ORDERS = MEM / "orders.json"
STATE = MEM / "state.json"
PROJ = ROOT / "projects" / "freelance"
LOG = ROOT / "logs" / "freelance.log"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
RUN_HOUR = 10            # раз в день после 10:00 (местное время Мака)
TOP = 5

DEFAULT_CONF = {
    "telegram": False,             # 06.12: предложения идут в главный чат Claude (offers.json); True — ещё и в Telegram
    "kwork_categories": [],        # kwork.ru: продавать могут только граждане РФ → выключено (вкл. списком категорий)
    "fl_categories": [],           # FL.ru выключен (решение хозяина 06.12: российские биржи не нужны); было [2, 3, 5, 8, 11, 35, 40]
    "freelancer_feeds": ["Website-Design", "Translation", "Logo-Design", "Graphic-Design", "Article-Writing",
                         "Transcription", "PowerPoint", "Excel", "Business-Plans", "Copywriting"],   # Freelancer.com RSS (англ.)
    "freelancehunt": True,
    "pph_categories": ["technology-programming", "design", "writing-translation", "video-photography-audio"],   # PeoplePerHour
    "guru_categories": [],         # Guru отвечает 403 автоматическим запросам (06.12) — не обходим         # Freelancehunt RSS (все проекты, отбор по словам)
    "categories": ["site", "text", "translate", "design", "transcribe", "photo", "video_ad", "html_fix"],
    "hot": True,                   # горячие заказы каждые 30 мин 9:00–23:00   # какие исполнители берут заказы
    "per_category": 2,             # в дневной пятёрке не больше N заказов одной категории
    "tg_channels": [],             # публичные каналы с заказами, имя без @ (хозяин добавляет сам)
    "min_budget": 3000,            # ₽; ниже — не берём (кроме очень подходящих)
}

WANT = re.compile(r"сайт|лендинг|landing|одностранич|визитк|интернет[- ]?магазин|магазин|tilda|тильд|"
                  r"вёрст|верст|html|frontend|фронтенд|web ?site|website|shop|портфолио|промо", re.I)
GOOD = re.compile(r"лендинг|landing|одностранич|визитк|под ключ|с нуля|создать сайт|сделать сайт|"
                  r"разработ\w* сайт|новый сайт|адаптив|html|верст|вёрст|tilda|тильд|промо|портфолио", re.I)
BAD = re.compile(r"перенес|передел|переверст|перенос|битрикс|bitrix|1с\b|1c\b|парс|бот\b|telegram[- ]бот|мобильн\w* прилож|"
                 r"android|ios\b|seo[- ]продвиж|продвижени|реклам|наполн|контент|копирайт|исправ|почин|"
                 r"доработ|ошибк|баг|взлом|вирус|хостинг|домен|сервер|wordpress|вордпресс|joomla|opencart|"
                 r"дизайн в figma|только дизайн|аудит|консультац", re.I)


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


def conf() -> dict:
    cf = MEM / "config.json"
    try:
        return {**DEFAULT_CONF, **json.loads(cf.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        MEM.mkdir(parents=True, exist_ok=True)
        cf.write_text(json.dumps(DEFAULT_CONF, ensure_ascii=False, indent=1), encoding="utf-8")
        return dict(DEFAULT_CONF)


def load(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def strip_html(s: str) -> str:
    s = re.sub(r"<br\s*/?>", "\n", s or "", flags=re.I)
    return H.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ").strip()


def money(s) -> int:
    t = re.sub(r"[\u00a0\u202f\u2009]", " ", str(s or ""))
    m = re.search(r"(\d+(?:[.,]\d+)?)[kк]\b", t, re.I)   # «1.5k» было 1
    if m:
        return int(float(m.group(1).replace(",", ".")) * 1000)
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)                 # «$1,200» было 1
    m = re.search(r"(\d[\d ]*)(?:[.,]\d+)?", t)
    return int(re.sub(r"\D", "", m.group(1))) if m else 0


# ---------- источники (только открытые страницы, без входа и обходов) ----------
def get(url: str) -> str:
    r = httpx.get(url, headers=UA, timeout=20, follow_redirects=True)
    r.raise_for_status()
    return r.text


def parse_kwork(page: str) -> list[dict]:
    i = page.find("window.stateData=")
    if i < 0:
        return []
    data, _ = json.JSONDecoder().raw_decode(page[i + len("window.stateData="):])
    wants = ((data.get("wantsListData") or {}).get("wants")) or []
    out = []
    for w in wants:
        if not w.get("isWantActive", True):
            continue
        out.append({"id": f"kw-{w['id']}", "src": "Kwork", "title": (w.get("name") or "").strip(),
                    "desc": strip_html(w.get("description") or "")[:1500],
                    "budget": money(w.get("priceLimit")), "budget_max": money(w.get("possiblePriceLimit")),
                    "url": f"https://kwork.ru/projects/{w['id']}", "date": w.get("date_create") or "",
                    "offers": int(w.get("kwork_count") or 0), "days": w.get("max_days")})
    return out


def parse_fl(xml: str) -> list[dict]:
    out = []
    root = ET.fromstring(xml.encode("utf-8") if isinstance(xml, str) else xml)
    for it in root.iter("item"):
        title = strip_html(it.findtext("title") or "")
        link = (it.findtext("link") or "").strip()
        m = re.search(r"/projects/(\d+)", link)
        if not m:
            continue
        b = re.search(r"\(Бюджет:\s*([^)]*)\)", title)
        budget = money(H.unescape(b.group(1))) if b else 0
        out.append({"id": f"fl-{m.group(1)}", "src": "FL.ru", "title": re.sub(r"\s*\(Бюджет:[^)]*\)", "", title).strip(),
                    "desc": strip_html(it.findtext("description") or "")[:1500], "budget": budget,
                    "url": link, "date": it.findtext("pubDate") or "", "offers": None})
    return out


def parse_tg(page: str, channel: str) -> list[dict]:
    out = []
    for m in re.finditer(r'data-post="([^"]+)".*?tgme_widget_message_text[^>]*>(.*?)</div>', page, re.S):
        post, text = m.group(1), strip_html(m.group(2))
        if not WANT.search(text):
            continue
        b = re.search(r"(?:бюджет|оплата|цена)[^\d]{0,15}(\d[\d\s]{2,})", text, re.I)
        out.append({"id": "tg-" + post.replace("/", "-"), "src": f"Telegram @{channel}", "title": text.split("\n")[0][:90],
                    "desc": text[:1500], "budget": money(b.group(1)) if b else 0,
                    "url": f"https://t.me/{post}", "date": "", "offers": None})
    return out


FX_USD = {"USD": 1, "AUD": 0.65, "CAD": 0.73, "EUR": 1.08, "GBP": 1.27, "INR": 0.012, "NZD": 0.6, "SGD": 0.74}
RUB_PER_USD = 90          # только для сравнения бюджетов разных бирж


def parse_rss(xml: str, src: str, prefix: str) -> list[dict]:
    """Freelancer.com / Freelancehunt: обычный RSS. Бюджет Freelancer — «(Budget: $15 - $25 AUD, Jobs: …)» → в ₽ для сравнения."""
    out = []
    root = ET.fromstring(xml.encode("utf-8"))
    for it in root.iter("item"):
        link = (it.findtext("link") or "").split("?")[0].strip()
        desc = strip_html(it.findtext("description") or "")
        m = re.search(r"\(Budget:\s*([^,)]*)", desc)
        budget, btxt = 0, ""
        if m:
            btxt = m.group(1).strip()
            nums = [float(x.replace(",", "")) for x in re.findall(r"[\d][\d,]*(?:\.\d+)?", btxt)]
            cur = (re.search(r"\b([A-Z]{3})\b", btxt) or re.search("(USD)", "USD")).group(1)
            if nums:
                budget = int(max(nums) * FX_USD.get(cur, 1) * RUB_PER_USD)
            desc = desc[:m.start()].strip()
        gid = re.sub(r"\W+", "-", link if "?" in (it.findtext("guid") or "?") else it.findtext("guid"))[-40:]
        out.append({"id": f"{prefix}-{gid}", "src": src, "title": strip_html(it.findtext("title") or "")[:150],
                    "desc": desc[:1500], "budget": budget, "budget_text": btxt, "url": link,
                    "date": it.findtext("pubDate") or "", "offers": None})
    return out


def parse_pph(page: str) -> list[dict]:
    """PeoplePerHour: открытая страница категории, проекты лежат JSON-ом внутри страницы."""
    out, key = [], '"type":"projects","attributes":'
    for m in re.finditer(re.escape(key), page):
        try:
            a, _ = json.JSONDecoder().raw_decode(page[m.end():])
        except ValueError:
            continue
        if not a.get("open", True) or a.get("item_type") != "job":
            continue
        cur = a.get("currency") or "USD"
        b = float(a.get("budget") or 0)
        out.append({"id": f"pph-{a['proj_id']}", "src": "PeoplePerHour", "title": (a.get("title") or "")[:150],
                    "desc": (a.get("proj_desc") or "")[:1500], "budget": int(b * FX_USD.get(cur, 1) * RUB_PER_USD),
                    "budget_text": f"{b:g} {cur}" + (" /час" if a.get("project_type") == "hourly" else ""),
                    "url": a.get("url") or f"https://www.peopleperhour.com/job/{a['proj_id']}", "date": a.get("posted_dt") or "",
                    "offers": int(a.get("proposalCount") or 0)})
    return out


def parse_guru(page: str) -> list[dict]:
    """Guru: открытая страница категории (HTML)."""
    out = []
    for blk in page.split('class="jobRecord__meta"')[1:]:
        t = re.search(r'jobRecord__title.*?href="(/jobs/[^"&]+)[^"]*">(.*?)</a>', blk, re.S)
        if not t:
            continue
        body = re.search(r'jobRecord__body">(.*?)</div>', blk, re.S)
        budget = strip_html(re.search(r'jobRecord__budget">(.*?)</div>', blk, re.S).group(1)) if "jobRecord__budget" in blk else ""
        q = re.search(r"<strong>(\d+)</strong>\s*Quotes", blk)
        nums = [float(x.replace(",", "")) for x in re.findall(r"\$([\d,]+(?:\.\d+)?)", budget)]
        out.append({"id": "guru-" + t.group(1).rstrip("/").split("/")[-1], "src": "Guru", "title": strip_html(t.group(2))[:150],
                    "desc": strip_html(body.group(1))[:1500] if body else "", "budget": int(max(nums) * RUB_PER_USD) if nums else 0,
                    "budget_text": re.sub(r"\s+", " ", budget)[:60], "url": "https://www.guru.com" + t.group(1),
                    "date": "", "offers": int(q.group(1)) if q else None})
    return out


def fetch_all(c: dict | None = None) -> tuple[list[dict], list[str]]:
    c = c or conf()
    found, errs = [], []
    jobs = [(f"https://kwork.ru/projects?c={k}", parse_kwork) for k in c["kwork_categories"]]
    jobs += [(f"https://www.fl.ru/rss/all.xml?category={k}", parse_fl) for k in c["fl_categories"]]
    for f in c.get("freelancer_feeds") or []:
        jobs.append((f"https://www.freelancer.com/rss/job_{f}.xml", lambda x: parse_rss(x, "Freelancer.com", "frl")))
    jobs += [(f"https://www.peopleperhour.com/freelance-jobs/{k}", parse_pph) for k in c.get("pph_categories") or []]
    jobs += [(f"https://www.guru.com/d/jobs/c/{k}/", parse_guru) for k in c.get("guru_categories") or []]
    if c.get("freelancehunt"):
        jobs.append(("https://freelancehunt.com/projects.rss", lambda x: parse_rss(x, "Freelancehunt", "fh")))
    for url, fn in jobs:
        try:
            found += fn(get(url))
        except Exception as e:  # noqa: BLE001
            errs.append(f"{url.split('/')[2]}: {str(e)[:80]}")
    for ch in c["tg_channels"]:
        try:
            found += parse_tg(get(f"https://t.me/s/{ch}"), ch)
        except Exception as e:  # noqa: BLE001
            errs.append(f"t.me/{ch}: {str(e)[:80]}")
    uniq = {}
    for o in found:
        uniq.setdefault(o["id"], o)
    return list(uniq.values()), errs


# ---------- отбор ----------
def fit(o: dict) -> int:
    """0–10: насколько заказ подходит Альтрону. Категория — лучший из исполнителей (freelance_exec.CATS)."""
    import freelance_exec as X
    cat, f = X.classify(o)
    o["cat"] = cat
    return f if cat in conf().get("categories", ["site"]) else 0


def score(o: dict, min_budget: int) -> float:
    f = o["fit"] = fit(o)
    if f < 4:
        return 0.0
    b = o.get("budget") or 0
    bp = 0.0 if b <= 0 else min(10.0, 2 * math.log10(max(b, 1)) - 4)   # 1k→2, 10k→4, 100k→6, 1M→8
    if 0 < b < min_budget and f < 8:
        return 0.0
    return round(f * 1.2 + bp, 2)


def pick(orders: list[dict], seen: set[str], n: int = TOP, min_budget: int = 3000) -> list[dict]:
    fresh = [o for o in orders if o["id"] not in seen]
    for o in fresh:
        o["score"] = score(o, min_budget)
    per = conf().get("per_category", 2)
    top, cnt = [], {}
    for o in sorted([o for o in fresh if o["score"] > 0], key=lambda o: -o["score"]):
        if cnt.get(o.get("cat"), 0) < per:
            top.append(o)
            cnt[o.get("cat")] = cnt.get(o.get("cat"), 0) + 1
    return top[:n]


# ---------- черновик отклика ----------
LAST_MODEL = {"v": ""}


def brain(messages: list[dict], chain: str = "notes", max_tokens: int = 700) -> str:
    """Фоновые модели (Groq не трогаем — он для живых запросов). Сайты: «site» — сначала сильные платные
    (Claude Sonnet → OpenAI), потом бесплатные; слабые модели делают кривую вёрстку."""
    import open_brain
    if "site" not in open_brain.CHAINS:
        strong = [("anthropic", "claude-sonnet-5-5"), ("openai", "gpt-6-luna")]
        open_brain.CHAINS["site"] = strong + [c for c in open_brain.CHAINS["coder"] if c[0] != "groq" and c not in strong]
    out, name = open_brain.chat(chain, messages, max_tokens=max_tokens, temperature=0.4, timeout=240)
    LAST_MODEL["v"] = name
    return out


def budget_str(o: dict) -> str:
    """21.12 аудит #386: бюджет в валюте заказа («15 - 25 USD»), а не пересчитанное число со знаком ₽."""
    if o.get("budget_text"):
        return str(o["budget_text"])
    return f"{o['budget']} ₽" if o.get("budget") else "не указан"


def draft(o: dict, ask=None) -> str:
    ask = ask or brain
    prompt = (f"Заказ на бирже {o['src']}.\nНазвание: {o['title']}\nБюджет: {budget_str(o)}\n"
              f"Описание: {o['desc'][:1200]}\n\n"
              "Напиши отклик фрилансера на языке заказа (английский заказ — по-английски), 4–6 коротких предложений, без воды и смайлов. "
              "1) покажи, что понял задачу (своими словами, 1 фраза); 2) как сделаешь (адаптив под телефон, быстрая загрузка); "
              "3) предложи бесплатное превью первой версии до оплаты за 1–2 дня; 4) один уточняющий вопрос. "
              "Честно: работаю с ИИ-инструментами, результат проверяю вручную. Не обещай то, чего нет в задаче, "
              "без выдуманного опыта и отзывов, без контактов вне биржи. Только текст отклика.")
    try:
        txt = ask([{"role": "user", "content": prompt}]).strip()
        if len(txt) > 60:
            return txt[:1500]
    except Exception as e:  # noqa: BLE001
        log(f"draft brain error: {str(e)[:120]}")
    return (f"Здравствуйте! Понял задачу: «{o['title']}». Сделаю адаптивный сайт, который быстро грузится и хорошо "
            "выглядит на телефоне. Могу за 1–2 дня показать бесплатное превью первой версии — оплата после того, "
            "как понравится направление. Работаю с ИИ-инструментами, каждую версию проверяю вручную. "
            "Подскажите: есть ли у вас тексты, логотип и примеры сайтов, которые нравятся?")


# ---------- Telegram ----------
def _tg():
    import tg_bot
    return tg_bot


def buttons(prefix_yes: str, prefix_no: str, oid: str) -> dict:
    return {"inline_keyboard": [[{"text": "✅ Да", "callback_data": f"{prefix_yes}:{oid}"[:64]},
                                 {"text": "❌ Нет", "callback_data": f"{prefix_no}:{oid}"[:64]}]]}


def tg_send(text: str, markup: dict | None = None, photos: list[Path] | None = None, doc: Path | None = None) -> bool:
    """Хозяину в Telegram. Без токена/привязки — False (тогда остаётся только отчёт в файле)."""
    if not conf().get("telegram"):
        return False
    t = _tg()
    if not t.token() or not t.allowed():
        return False
    for chat in t.allowed():
        for p in photos or []:
            with open(p, "rb") as f:
                t.api("sendPhoto", {"chat_id": chat}, files={"photo": (p.name, f.read())}, timeout=60)
        if doc:
            with open(doc, "rb") as f:
                t.api("sendDocument", {"chat_id": chat}, files={"document": (doc.name, f.read())}, timeout=60)
        d = {"chat_id": chat, "text": text[:3900], "disable_web_page_preview": True}
        if markup:
            d["reply_markup"] = markup
        t.api("sendMessage", d)
    return True


def order_card(i: int, o: dict) -> str:
    b = o.get("budget_text") or (f"{o['budget']:,} ₽".replace(",", " ") if o.get("budget") else "не указан")
    import freelance_exec as X
    cat = X.CATS.get(o.get("cat") or "site", {}).get("name", "Сайт")
    return (f"🧩 Заказ {i}/{TOP} · {cat} · {o['src']} · бюджет {b} · подходит {o['fit']}/10\n"
            f"{o['title']}\n{o['url']}\n\n{o['desc'][:500]}{'…' if len(o['desc']) > 500 else ''}\n\n"
            f"✍️ Черновик отклика:\n{o['draft']}\n\n«Да» — Альтрон сделает первую версию. На биржу ничего не уходит.")


def search(send: bool = True, ask=None, orders: list[dict] | None = None) -> list[dict]:
    c = conf()
    db = load(ORDERS, {})
    errs = []
    if orders is None:
        orders, errs = fetch_all(c)
    top = pick(orders, set(db), TOP, c["min_budget"])
    for o in top:
        o["draft"] = draft(o, ask)
        o["status"] = "new"
        o["found"] = datetime.now().isoformat(timespec="seconds")
        db[o["id"]] = o
    for o in orders:                       # остальные — в «видели», чтобы завтра не предлагать снова
        db.setdefault(o["id"], {"id": o["id"], "status": "skip", "title": o["title"][:80]})
    save(ORDERS, db)
    MEM.mkdir(parents=True, exist_ok=True)
    rep = MEM / f"digest-{datetime.now():%Y-%m-%d}.md"
    rep.write_text("\n\n---\n\n".join(order_card(i + 1, o) for i, o in enumerate(top)) or "Новых подходящих заказов нет.",
                   encoding="utf-8")
    queue_add(top)
    log(f"search: found {len(orders)}, top {len(top)}, errors {errs}")
    if send:
        if not top:
            tg_send(f"Фриланс: новых подходящих заказов нет (просмотрено {len(orders)}).")
        for i, o in enumerate(top):
            if tg_send(order_card(i + 1, o), buttons("fl:y", "fl:n", o["id"])):
                db[o["id"]]["status"] = "sent"
        save(ORDERS, db)
    return top


# ---------- очередь для главного чата Claude (06.12) ----------
DONE_MIN = 7       # ниже — статус остаётся approved (нужна доработка), deliver не пустит
OFFER_STATUSES = ("new", "shown", "approved", "rejected", "done", "sent", "cancelled")


def offers_path() -> Path:
    return MEM / "offers.json"


def offer_from(o: dict) -> dict:
    import freelance_exec as X
    return {"id": o["id"], "platform": o.get("src"), "url": o.get("url"),
            "category": X.CATS.get(o.get("cat") or "site", {}).get("name", o.get("cat")), "cat": o.get("cat"),
            "budget": o.get("budget_text") or (f"{o['budget']} ₽" if o.get("budget") else "не указан"),
            "deadline": f"{o['days']} дн." if o.get("days") else "не указан",
            "summary": (o.get("title", "") + " — " + o.get("desc", ""))[:400], "draft": o.get("draft", ""),
            "status": "new", "time": datetime.now().isoformat(timespec="seconds")}


def set_offer(oid: str, status: str, **extra) -> dict | None:
    q = load(offers_path(), {})
    if oid not in q:
        return None
    q[oid].update(status=status, time=datetime.now().isoformat(timespec="seconds"), **extra)
    save(offers_path(), q)
    return q[oid]


OFFER_TTL_H = 24   # 21.12 аудит #367: заказы на биржах живут часы — непросмотренные старше суток снимаем


def expire_offers(q: dict, now: datetime | None = None) -> int:
    now = now or datetime.now()
    n = 0
    for x in q.values():
        if x.get("status") in ("new", "shown"):
            try:
                age = (now - datetime.fromisoformat(str(x.get("time", "")))).total_seconds() / 3600
            except ValueError:
                continue
            if age > OFFER_TTL_H:
                x.update(status="cancelled", why="устарел: не просмотрен за сутки", time=now.isoformat(timespec="seconds"))
                n += 1
    return n


def queue_add(top: list[dict]) -> None:
    q = load(offers_path(), {})
    fresh = [o for o in top if o["id"] not in q]
    for o in top:
        q.setdefault(o["id"], offer_from(o))
    expire_offers(q)
    save(offers_path(), q)
    if fresh and TOOLS_ON["v"] and not os.environ.get("ALTRON_SELFTEST"):   # 21.12 аудит #367: раньше отобранное лежало в offers.json и никто не видел
        try:
            import alerts
            alerts.deliver(f"Фриланс: {len(fresh)} новых подходящих заказов, например «{fresh[0].get('title', '')[:60]}». "
                           "Скажите Claude «покажи предложения фриланса».", "фриланс", priority=3)
        except Exception as e:  # noqa: BLE001
            log(f"queue_add notify error: {str(e)[:120]}")


def cli_list(new_only: bool) -> None:
    q = load(offers_path(), {})
    rows = [x for x in q.values() if not new_only or x["status"] == "new"]
    if not rows:
        print("новых предложений нет" if new_only else "очередь пуста")
    for x in rows:
        print(f"[{x['id']}] {x['status']} · {x['category']} · {x['platform']} · {x['budget']} · срок {x['deadline']}\n"
              f"  {x['url']}\n  {x['summary'][:300]}\n  Отклик: {x['draft'][:600]}\n")
        if new_only:
            x["status"] = "shown"
    save(offers_path(), q)


def cli_approve(oid: str) -> None:
    q = load(offers_path(), {})
    if oid not in q or q[oid]["status"] not in ("new", "shown"):
        print(f"нельзя: {oid} — {q.get(oid, {}).get('status', 'нет в очереди')}")
        return
    set_offer(oid, "approved")
    db = load(ORDERS, {})
    db[oid]["status"] = "yes"
    save(ORDERS, db)
    d = build(oid, notify=False)
    o = load(ORDERS, {})[oid]
    rep = o.get("check") or {}
    # done только если проверка реально отработала: оценка ≥1 (0 без замечаний = проверка сломалась) и это не ожидание файла
    st = "done" if o.get("status") != "waiting_file" and (rep.get("score") or 0) >= DONE_MIN else "approved"
    extra = {}
    if rep.get("note"):                             # тему выбрал Альтрон — честно говорим это в отклике
        q = load(offers_path(), {})
        if rep["note"] not in q[oid].get("draft", ""):
            extra["draft"] = (q[oid].get("draft", "") + "\n\n" + rep["note"]).strip()
    set_offer(oid, st, dir=str(d), score=rep.get("score"), issues=rep.get("issues"), **extra)
    print(json.dumps({"id": oid, "status": st, "dir": str(d), "score": rep.get("score"), "issues": rep.get("issues"),
                      "files": rep.get("files") or [str(d / "index.html")]}, ensure_ascii=False, indent=1))


def cli_reject(oid: str) -> None:
    print("отклонено" if set_offer(oid, "rejected") else f"{oid} нет в очереди")
    db = load(ORDERS, {})
    if oid in db:
        db[oid]["status"] = "no"
        save(ORDERS, db)


def cli_deliver(oid: str) -> None:
    """Второе «да»: собрать пакет для клиента. Отправляет хозяин сам на бирже — Альтрон никуда не пишет."""
    q = load(offers_path(), {})
    if q.get(oid, {}).get("status") != "done":
        print(f"нельзя: {oid} — {q.get(oid, {}).get('status', 'нет в очереди')} (нужно done)")
        return
    msg, z = package(oid)
    set_offer(oid, "sent", zip=str(z), client_msg=msg)
    print(json.dumps({"id": oid, "zip": str(z), "client_msg": msg, "url": q[oid]["url"]}, ensure_ascii=False, indent=1))


# ---------- сборка сайта ----------
def slug(o: dict) -> str:
    tr = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", "a b v g d e e zh z i y k l m n o p r s t u f h c ch sh sch _ y _ e yu ya".split()))
    s = "".join(tr.get(ch, ch) for ch in o["title"].lower())
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "site"
    return f"{o['id']}-{s}"


SITE_PROMPT = """Ты — сильный веб-разработчик и дизайнер. Сделай ПРЕВЬЮ-ОБРАЗЕЦ ровно того, что заказал клиент.
Заказ: {title}
Описание: {desc}

Требования:
- ОДИН файл index.html: весь CSS в <style>, JS (если нужен) в <script>, без внешних библиотек и CDN, без внешних картинок.
- Картинки — только inline SVG, CSS-градиенты или эмодзи. Шрифт: system-ui стек.
- <!doctype html>, <html lang="(язык задания)">, <meta charset>, <meta name="viewport" content="width=device-width, initial-scale=1">, <title>, <meta name="description">.
- Адаптив: mobile-first, на 360 px ничего не вылезает по ширине (никаких фиксированных width больше 100%), кнопки ≥44 px.
- На телефоне меню прячется в кнопку-«бургер» (JS toggle), логотип в одну строку; заголовок первого экрана clamp(28px,7vw,56px).
- Карточки (товары/услуги/преимущества) — сетка grid repeat(auto-fit,minmax(240px,1fr)) (на компьютере 3 в ряд), не во всю ширину.
- Иконки — аккуратные inline SVG (stroke, 32–40 px) по смыслу, а не случайные символы. Первый экран с декоративной SVG-иллюстрацией.
- Сначала пойми, ЧТО заказано, и сделай именно это: интернет-магазин → каталог с фильтром + карточка товара + корзина;
  сайт компании → её разделы; лендинг → продающий одностраничник по теме; переделка/вёрстка → новая аккуратная версия описанных страниц.
  Никогда не делай сайт о себе, о веб-студии или об исполнителе.
- Название/бренд — из задания; если его нет — «[Название]». Данные клиента, которых нет в задании, — помеченные заглушки «[текст клиента]».
- ЗАПРЕЩЕНО выдумывать: отзывы, клиентов, цифры и проценты результатов, награды, статистику, годы работы, адреса, телефоны.
- Современный чистый дизайн, единая палитра 2–3 цвета, тени, скругления, плавный скролл. Язык — язык задания.
- Весь контент виден БЕЗ JavaScript и без прокрутки-анимаций: никаких opacity:0/visibility:hidden/transform-скрытий до скролла.
  Анимации появления — только как улучшение (JS ставит класс на <html>, и лишь тогда прячет), уважай prefers-reduced-motion.
- Тёмный текст никогда не на тёмном фоне: контраст текста к фону не ниже 4.5:1.
- Компактно: весь файл не больше 16 000 символов, каждая SVG-иконка ≤ 4 элементов, без лишних комментариев.
- Семантика: header/main/section/footer, alt/aria-label где нужно, контраст читаемый.
Верни ТОЛЬКО код в блоке ```html ... ```."""


def extract_html(txt: str) -> str:
    m = re.search(r"```(?:html)?\s*(<!doctype.*?</html>)\s*```", txt, re.S | re.I) or re.search(r"(<!doctype.*</html>)", txt, re.S | re.I)
    return m.group(1).strip() if m else ""


def fallback_site(o: dict) -> str:
    t = H.escape(o["title"])
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t}</title><meta name="description" content="{t}"><style>
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#1d2433;line-height:1.55}}
.w{{max-width:1080px;margin:0 auto;padding:0 20px}}header{{position:sticky;top:0;background:#fff;box-shadow:0 1px 8px #0001}}
header .w{{display:flex;justify-content:space-between;align-items:center;min-height:60px}}nav a{{margin-left:16px;color:#1d2433;text-decoration:none}}
.hero{{background:linear-gradient(135deg,#2353ff,#7a3cff);color:#fff;padding:72px 0}}h1{{font-size:clamp(28px,6vw,48px);margin:0 0 12px}}
.btn{{display:inline-block;min-height:44px;padding:12px 22px;border-radius:12px;background:#ffcc33;color:#1d2433;font-weight:700;text-decoration:none;border:0}}
.g{{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}}.c{{padding:20px;border-radius:16px;box-shadow:0 4px 18px #0001}}
section{{padding:48px 0}}form{{display:grid;gap:10px;max-width:420px}}input{{min-height:44px;padding:10px;border:1px solid #ccd;border-radius:10px}}
footer{{background:#11182a;color:#ccd;padding:24px 0}}@media(max-width:600px){{nav{{display:none}}}}</style></head><body>
<header><div class="w"><b>{t}</b><nav><a href="#s">Услуги</a><a href="#f">Заявка</a></nav></div></header>
<main><section class="hero"><div class="w"><h1>{t}</h1><p>Быстро, понятно и удобно с телефона.</p><a class="btn" href="#f">Оставить заявку</a></div></section>
<section id="s"><div class="w"><h2>Что мы предлагаем</h2><div class="g"><div class="c">⚡ Быстро</div><div class="c">📱 Удобно</div><div class="c">✅ Надёжно</div></div></div></section>
<section id="f"><div class="w"><h2>Заявка</h2><form onsubmit="alert('Спасибо! Мы свяжемся с вами.');return false"><input placeholder="Имя" aria-label="Имя"><input placeholder="Телефон" aria-label="Телефон"><button class="btn">Отправить</button></form></div></section></main>
<footer><div class="w">© {datetime.now().year}</div></footer></body></html>"""


def build(oid: str, ask=None, notify: bool = True) -> Path:
    db = load(ORDERS, {})
    o = db[oid]
    d = PROJ / slug(o)
    d.mkdir(parents=True, exist_ok=True)
    (d / "brief.md").write_text(f"# {o['title']}\n\n{o['src']} · {o.get('budget') or '—'} ₽ · {o['url']}\n\n{o['desc']}\n",
                                encoding="utf-8")
    if (o.get("cat") or "site") != "site":
        return build_other(oid, o, d, notify)
    page, via = "", "шаблон"
    ask = ask or (lambda m: brain(m, "site", 14000))
    for attempt in range(2):
        try:
            msgs = [{"role": "user", "content": SITE_PROMPT.format(title=o["title"], desc=o["desc"][:1500])}]
            raw = ask(msgs)
            for _ in range(2):             # ответ оборвался — просим продолжить с места обрыва
                if "</html>" in raw.lower():
                    break
                raw += ask(msgs + [{"role": "assistant", "content": raw},
                                   {"role": "user", "content": "Ответ оборвался. Продолжи код ровно с места обрыва, без повторов и без ```."}])
            page = extract_html(raw if raw.rstrip().endswith("```") or "```" not in raw else raw + "\n```")
            if not page:
                log(f"build {oid}: no html from {LAST_MODEL['v']} ({len(raw)} chars, tail {raw[-80:]!r})")
        except Exception as e:  # noqa: BLE001
            log(f"build brain error: {str(e)[:150]}")
        if page and "viewport" in page:
            via = LAST_MODEL["v"] or "мозг"
            break
    if not page:
        page = fallback_site(o)
    (d / "index.html").write_text(page, encoding="utf-8")
    o.update(status="built", dir=str(d), built=datetime.now().isoformat(timespec="seconds"), via=via)
    save(ORDERS, db)
    log(f"build {oid}: {via}, {len(page)} B → {d}")
    rep = check(oid)
    if notify:
        shots = [d / "shot-mobile.png", d / "shot-desktop.png"]
        tg_send(f"🛠 Превью готово: {o['title']}\nПапка: {d}\nПроверка: {rep['score']}/10"
                + ("".join(f"\n• {x}" for x in rep["issues"][:6]) if rep["issues"] else "\n• замечаний нет")
                + "\n\nClaude посмотрит и даст ссылку на превью. Отправить пакет клиенту? (уйдёт только вам — на биржу кладёте вы)",
                buttons("fl:ok", "fl:x", oid), photos=[p for p in shots if p.exists()])
    return d


REVISE_PROMPT = """Вот index.html сайта для заказа «{title}». Ревьюер (Claude) нашёл недочёты:
{notes}
Исправь ВСЕ пункты, ничего не ломая, сохрани требования: один файл, без внешних ресурсов, адаптив, viewport.
Верни ТОЛЬКО полный исправленный код в блоке ```html ... ```.

```html
{page}
```"""


def revise(oid: str, notes: str, ask=None, notify: bool = True) -> dict:
    """Раунд правок по замечаниям Claude: старая версия → vN.html, новая → index.html, снова check()."""
    db = load(ORDERS, {})
    o = db[oid]
    d = Path(o["dir"])
    old = (d / "index.html").read_text(encoding="utf-8")
    n = len(list(d.glob("v*.html"))) + 1
    (d / f"v{n}.html").write_text(old, encoding="utf-8")
    ask = ask or (lambda m: brain(m, "site", 16000))
    page = extract_html(ask([{"role": "user", "content": REVISE_PROMPT.format(title=o["title"], notes=notes, page=old)}]))
    if not page or "viewport" not in page:
        raise RuntimeError("мозг не вернул исправленный html")
    (d / "index.html").write_text(page, encoding="utf-8")
    db = load(ORDERS, {})
    db[oid].setdefault("reviews", []).append({"v": n, "notes": notes})
    save(ORDERS, db)
    log(f"revise {oid}: v{n} → index.html ({len(page)} B)")
    rep = check(oid)
    if oid in load(offers_path(), {}):
        set_offer(oid, "done" if rep["score"] >= DONE_MIN else "approved", score=rep["score"], issues=rep["issues"])
    return rep


# ---------- проверка качества ----------
def check(oid_or_dir: str) -> dict:
    db = load(ORDERS, {})
    d = Path(db[oid_or_dir]["dir"]) if oid_or_dir in db else Path(oid_or_dir)
    page = (d / "index.html").read_text(encoding="utf-8")
    issues = []
    low = page.lower()
    for need, msg in (("<!doctype html", "нет <!doctype html>"), ('name="viewport"', "нет meta viewport (мобильный)"),
                      ("<title>", "нет <title>"), ('name="description"', "нет meta description"), ("lang=", "нет lang у <html>")):
        if need not in low:
            issues.append(msg)
    if re.search(r'<script[^>]+src=["\']https?://|<link[^>]+href=["\']https?://[^"\']+\.css', page, re.I):
        issues.append("внешние скрипты/стили — медленнее и зависят от чужих серверов")
    imgs = re.findall(r"<img\b[^>]*>", page, re.I)
    if any("alt=" not in i.lower() for i in imgs):
        issues.append("картинки без alt")
    kb = len(page.encode()) / 1024
    if kb > 300:
        issues.append(f"страница тяжёлая: {kb:.0f} КБ")
    m = {"kb": round(kb, 1)}
    try:
        m.update(browser_check(d))
        if m.get("overflow_mobile"):
            issues.append(f"на телефоне (390 px) страница шире экрана: {m['overflow_mobile']} px")
        if m.get("js_errors"):
            issues.append(f"ошибки JS: {m['js_errors'][0][:80]}")
        if m.get("load_ms", 0) > 1500:
            issues.append(f"загрузка {m['load_ms']} мс (локально) — долго")
        if m.get("hidden_text"):
            issues.append(f"текст скрыт до прокрутки/JS (opacity/visibility): {m['hidden_text']} блоков")
        if m.get("small_taps"):
            issues.append(f"мелкие кнопки/ссылки на телефоне: {m['small_taps']}")
    except Exception as e:  # noqa: BLE001
        m["browser"] = f"нет проверки в браузере: {str(e)[:100]}"
    if TOOLS_ON["v"] and oid_or_dir in db:
        try:
            sm = meaning_check(db[oid_or_dir], page)
            m["meaning"] = sm
            if not sm.get("matches", True) or sm.get("score", 10) < 7:
                issues.append(f"не соответствует заданию ({sm.get('score')}/10): " + "; ".join(sm.get("issues", [])[:3]))
            if sm.get("invented"):
                issues.append("выдумано: " + "; ".join(sm["invented"][:3]))
        except Exception as e:  # noqa: BLE001
            m["meaning"] = f"смысловая проверка не отработала: {str(e)[:80]}"
    if TOOLS_ON["v"]:
        try:
            tm, ti = tools_check(d)
            m.update(tm)
            issues += ti
        except Exception as e:  # noqa: BLE001
            m["tools"] = f"html-validate/Lighthouse не отработали: {str(e)[:100]}"
    rep = {"score": max(0, 10 - 2 * len(issues)), "issues": issues, "metrics": m,
           "checked": datetime.now().isoformat(timespec="seconds")}
    (d / "check.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    if oid_or_dir in db:
        db[oid_or_dir].update(status="checked", check=rep)
        save(ORDERS, db)
    return rep


def meaning_check(o: dict, page: str) -> dict:
    """Смысл: делает ли страница то, что просил клиент, и нет ли выдуманных отзывов/цифр/клиентов (Haiku)."""
    import freelance_exec as X
    text = re.sub(r"\s+", " ", strip_html(re.sub(r"<(style|script)[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)))[:6000]
    r = X.ask_json(f"ЗАДАНИЕ КЛИЕНТА:\n{o.get('title')}\n{o.get('desc', '')[:1500]}\n\nТЕКСТ ПРЕВЬЮ-СТРАНИЦЫ:\n{text}\n\n"
                   "Это превью — образец заказанного. Ответь: соответствует ли страница тому, что заказано (тип сайта, разделы, тема)? "
                   "Есть ли выдуманные отзывы, клиенты, проценты/цифры результатов, награды, контакты (заглушки в [скобках] — норма)? "
                   "JSON: {\"matches\": true|false, \"score\": 0-10, \"issues\": [\"…\"], \"invented\": [\"…\"]}")
    return r if isinstance(r, dict) else {}


TOOLS_ON = {"v": True}                         # selftest выключает (долго)
TOOLS = ROOT / "tools" / "freelance"          # npm --ignore-scripts: lighthouse 13.7, html-validate 11.26, axe-core 4.14
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def tools_check(d: Path) -> tuple[dict, list[str]]:
    """Внешние проверки: html-validate (ошибки разметки) и Lighthouse (скорость/доступность/SEO, мобильный режим)."""
    import functools
    import http.server
    import os
    import subprocess
    m, issues = {}, []
    npx = str(Path.home() / ".local" / "bin" / "npx")
    env = {**os.environ, "CHROME_PATH": CHROME, "PATH": f"{Path(npx).parent}:/opt/homebrew/bin:/usr/bin:/bin"}
    if (TOOLS / "node_modules" / "html-validate").exists():
        r = subprocess.run([npx, "html-validate", "-c", str(TOOLS / ".htmlvalidate.json"), "-f", "json", str(d / "index.html")],
                           cwd=TOOLS, capture_output=True, text=True, timeout=60, env=env)
        try:
            msgs = [x for f in json.loads(r.stdout or "[]") for x in f.get("messages", [])]
        except ValueError:
            msgs = []
        m["html_errors"] = len(msgs)
        if len(msgs) > 5:
            issues.append(f"разметка: {len(msgs)} замечаний html-validate (напр. {msgs[0]['message'][:60]})")
    if (TOOLS / "node_modules" / "lighthouse").exists() and Path(CHROME).exists():
        h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(d))
        http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        out = d / "lighthouse.json"
        try:
            subprocess.run([npx, "lighthouse", f"http://127.0.0.1:{srv.server_address[1]}/index.html", "--quiet", "--output=json",
                            f"--output-path={out}", "--chrome-flags=--headless=new",
                            "--only-categories=performance,accessibility,best-practices,seo"],
                           cwd=TOOLS, capture_output=True, text=True, timeout=180, env=env)
            cats = json.loads(out.read_text(encoding="utf-8"))["categories"]
            m["lighthouse"] = {k: round((v.get("score") or 0) * 100) for k, v in cats.items()}
            for k, v in m["lighthouse"].items():
                if v < 90:
                    issues.append(f"Lighthouse {k}: {v}/100")
        except Exception as e:  # noqa: BLE001
            m["lighthouse_error"] = str(e)[:100]
        finally:
            srv.shutdown()
    return m, issues


def browser_check(d: Path) -> dict:
    from playwright.sync_api import sync_playwright
    url = (d / "index.html").resolve().as_uri()
    out: dict = {"js_errors": []}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        try:
            for name, vp, mob in (("desktop", {"width": 1440, "height": 900}, False), ("mobile", {"width": 390, "height": 844}, True)):
                pg = b.new_page(viewport=vp, is_mobile=mob, has_touch=mob, device_scale_factor=2 if mob else 1)
                pg.on("pageerror", lambda e: out["js_errors"].append(str(e)))
                t0 = time.time()
                pg.goto(url, wait_until="load")
                pg.wait_for_timeout(1500)        # анимации появления при загрузке успевают закончиться
                if name == "desktop":
                    out["load_ms"] = int((time.time() - t0) * 1000)
                else:
                    out["overflow_mobile"] = pg.evaluate("Math.max(0, document.documentElement.scrollWidth - window.innerWidth)")
                    out["hidden_text"] = pg.evaluate("""[...document.querySelectorAll('h1,h2,h3,p,li')].filter(e=>{
                        let n=e;while(n&&n!==document.body){const c=getComputedStyle(n);
                        if(parseFloat(c.opacity)<0.15||c.visibility==='hidden')return e.textContent.trim().length>0;n=n.parentElement}
                        return false}).length""")
                    out["small_taps"] = pg.evaluate("""[...document.querySelectorAll('a,button,input,select')]
                        .filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&r.height<24&&getComputedStyle(e).display!=='inline'}).length""")
                pg.screenshot(path=str(d / f"shot-{name}.png"), full_page=False)
                pg.close()
        finally:
            b.close()
    return out


# ---------- пакет клиенту (после второго «Да») ----------
def build_other(oid: str, o: dict, d: Path, notify: bool = True, asker=None) -> Path:
    """Не сайт: исполнитель категории (текст/перевод/дизайн/транскрипция) + его проверка → Telegram."""
    import freelance_exec as X
    rep = X.EXEC[o["cat"]](o, d, asker) if asker else X.EXEC[o["cat"]](o, d)
    db = load(ORDERS, {})
    db[oid].update(dir=str(d), check=rep, built=datetime.now().isoformat(timespec="seconds"),
                   status="waiting_file" if rep.get("status") == "waiting_file" else "checked")
    save(ORDERS, db)
    log(f"build {oid} [{o['cat']}]: score {rep.get('score')} issues {len(rep.get('issues') or [])}")
    if notify:
        if rep.get("status") == "waiting_file":
            tg_send(f"📥 {o['title']}: нужен исходник клиента.\n{rep['issues'][0]}\nКак только файл появится, Альтрон сам продолжит.")
        else:
            photos = [Path(rep["best"])] if rep.get("best") and Path(rep["best"]).suffix in (".png", ".jpg") else []
            docs = [Path(f) for f in rep.get("files") or [] if Path(f).suffix in (".docx", ".pptx", ".xlsx", ".srt")][:1]
            tg_send(f"🛠 Готово [{X.CATS[o['cat']]['name']}]: {o['title']}\nПапка: {d}\nПроверка: {rep.get('score')}/10"
                    + ("".join(f"\n• {x}" for x in rep["issues"][:6]) if rep.get("issues") else "\n• замечаний нет")
                    + (f"\n\n{rep['preview'][:500]}" if rep.get("preview") else "")
                    + "\n\nClaude посмотрит. Отправить пакет клиенту? (уйдёт только вам — на биржу кладёте вы)",
                    buttons("fl:ok", "fl:x", oid), photos=photos, doc=docs[0] if docs else None)
    return d


def package(oid: str) -> tuple[str, Path]:
    db = load(ORDERS, {})
    o = db[oid]
    d = Path(o["dir"])
    z = d / f"{d.name}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        if (d / "index.html").exists():
            f.write(d / "index.html", "index.html")
        if (o.get("cat") or "site") == "video_ad" and (o.get("check") or {}).get("video"):
            f.write(o["check"]["video"], "ad.mp4")
        elif (o.get("cat") or "site") == "design" and (o.get("check") or {}).get("best"):
            f.write(o["check"]["best"], Path(o["check"]["best"]).name)
        elif (d / "out").exists():
            for x in sorted((d / "out").iterdir()):
                f.write(x, x.name)
    if (o.get("cat") or "site") != "site":
        note = (o.get("check") or {}).get("note") or ""
        if re.search(r"[а-яё]", o.get("title", ""), re.I):
            msg = (f"Здравствуйте! Подготовил работу по заказу «{o['title']}» — файлы во вложении. {note} "
                   "Если что-то поправить — сделаю. Работаю с ИИ-инструментами, результат проверяю вручную.")
        else:
            msg = (f"Hello! I've prepared a sample for \"{o['title']}\" — files attached. {note} "
                   "Happy to adjust anything. I work with AI tools and review every result by hand.")
        o.update(status="approved", client_msg=msg, zip=str(z))
        save(ORDERS, db)
        return msg, z
    link = o.get("preview_url") or "(ссылку на превью даст Claude)"
    if re.search(r"[а-яё]", o.get("title", ""), re.I):
        msg = (f"Здравствуйте! Подготовил первую версию сайта «{o['title']}».\nПревью: {link}\n"
               "Сайт адаптирован под телефон и быстро грузится. Тексты-заглушки в [скобках] заменим на ваши. "
               "Напишите, что поправить. После согласования передам исходники и помогу с размещением.")
    else:
        msg = (f"Hello! Here is a first preview of \"{o['title']}\".\nPreview: {link}\n"
               "It is mobile-friendly and fast. Text in [brackets] is a placeholder for your real content. "
               "Tell me what to change; after approval I'll hand over the source and help with hosting.")
    o.update(status="approved", client_msg=msg, zip=str(z))
    save(ORDERS, db)
    return msg, z


def on_button(cb: dict) -> None:
    """Кнопки fl:y|n:<id> (взять заказ) и fl:ok|x:<id> (отправить клиенту). Зовёт tg_bot.handle_update."""
    t = _tg()
    data = cb.get("data") or ""
    act, _, oid = data[3:].partition(":")
    msg = cb.get("message") or {}
    chat = (msg.get("chat") or {}).get("id")
    db = load(ORDERS, {})
    o = db.get(oid)

    def ack(text: str) -> None:
        try:
            t.api("answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": text[:190]})
            t.api("editMessageReplyMarkup", {"chat_id": chat, "message_id": msg.get("message_id"),
                                             "reply_markup": {"inline_keyboard": []}})
        except Exception:  # noqa: BLE001
            pass
    if not o:
        ack("Заказ не найден")
        return
    if act == "y":
        ack("Беру, делаю превью")
        o["status"] = "yes"
        save(ORDERS, db)
        threading.Thread(target=_build_safe, args=(oid,), daemon=True).start()
        t.send_text(chat, f"⏳ Делаю превью: {o['title']}. Пришлю скриншоты и проверку.")
    elif act == "n":
        ack("Пропускаю")
        o["status"] = "no"
        save(ORDERS, db)
    elif act == "ok":
        ack("Готовлю пакет клиенту")
        text, z = package(oid)
        tg_send(f"📦 Пакет для клиента готов. Отправьте на {o['src']} сами: {o['url']}\n\nТекст:\n{text}", doc=z)
    elif act == "x":
        ack("Не отправляю")
        o["status"] = "hold"
        save(ORDERS, db)


def _build_safe(oid: str) -> None:
    try:
        build(oid)
    except Exception as e:  # noqa: BLE001
        log(f"build {oid} failed: {e}")
        tg_send(f"Не получилось собрать сайт для {oid}: {str(e)[:150]}")


# ---------- демон ----------
def due(now: datetime | None = None) -> bool:
    now = now or datetime.now()
    last = load(STATE, {}).get("last_day")
    return now.hour >= RUN_HOUR and last != now.strftime("%Y-%m-%d")


def daemon() -> None:
    log("daemon start")
    while True:
        try:
            for oid, o in load(ORDERS, {}).items():       # ждали исходник клиента — появился → делаем
                if o.get("status") == "waiting_file" and o.get("dir") and any((Path(o["dir"]) / "source").glob("*")):
                    build(oid)
            if due():
                search(send=True)
                save(STATE, {**load(STATE, {}), "last_day": datetime.now().strftime("%Y-%m-%d")})
            import freelance_hot as HOT             # горячие заказы: каждые 30 мин, 9:00–23:00, только httpx
            if HOT.due_hot():
                save(STATE, {**load(STATE, {}), "last_hot": time.time()})
                HOT.search_hot()
        except Exception as e:  # noqa: BLE001
            log(f"daemon error: {str(e)[:200]}")
        time.sleep(300)


# ---------- тест без сети и Telegram ----------
def selftest() -> bool:
    global ORDERS, STATE, MEM, PROJ, LOG
    import tempfile
    saved = (ORDERS, STATE, MEM, PROJ, LOG)
    tmp = Path(tempfile.mkdtemp())
    MEM, PROJ, LOG = tmp / "m", tmp / "p", tmp / "l.log"
    ORDERS, STATE = MEM / "orders.json", MEM / "state.json"
    sent = []
    g = globals()
    saved_send = g["tg_send"]
    TOOLS_ON["v"] = False
    g["tg_send"] = lambda text, markup=None, photos=None, doc=None: sent.append((text, markup)) or True
    try:
        kw = ('<script>window.stateData={"wantsListData":{"wants":[{"id":1,"isWantActive":true,"name":"Лендинг для кофейни",'
              '"description":"Нужен одностраничный сайт с меню и формой","priceLimit":"15000.00","possiblePriceLimit":30000,'
              '"kwork_count":5,"date_create":"2026-12-06"},{"id":2,"isWantActive":true,"name":"Перенести сайт на битрикс",'
              '"description":"перенос","priceLimit":"50000.00","kwork_count":3}]}};</script>')
        fl = ('<rss><channel><item><title><![CDATA[Сайт-визитка для юриста (Бюджет: 20 000 &#8381;)]]></title>'
              '<link>https://www.fl.ru/projects/9/x.html</link><description>Сделать сайт-визитку с нуля, адаптив</description></item></channel></rss>')
        orders = parse_kwork(kw) + parse_fl(fl)
        assert len(orders) == 3 and orders[2]["budget"] == 20000, orders
        top = search(send=True, ask=lambda m: "Здравствуйте! " + "x" * 80, orders=orders)
        assert [o["id"] for o in top] == ["fl-9", "kw-1"], [o["id"] for o in top]   # битрикс-перенос отсеян
        assert sent and sent[0][1]["inline_keyboard"][0][0]["callback_data"] == "fl:y:fl-9"
        assert not search(send=False, ask=lambda m: "x", orders=orders)               # второй раз — уже видели
        q = load(offers_path(), {})
        assert set(q) == {"fl-9", "kw-1"} and q["fl-9"]["status"] == "new" and q["fl-9"]["draft"], q
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cli_list(True)
            cli_reject("fl-9")
            cli_deliver("kw-1")                                                 # без done — нельзя
        q = load(offers_path(), {})
        assert q["fl-9"]["status"] == "rejected" and q["kw-1"]["status"] == "shown", q
        d = build("kw-1", ask=lambda m: "```html\n" + fallback_site({"title": "Кофейня"}) + "\n```", notify=False)
        rep = json.loads((d / "check.json").read_text(encoding="utf-8"))
        assert (d / "index.html").exists() and "нет meta viewport (мобильный)" not in rep["issues"], rep
        msg, z = package("kw-1")
        assert z.exists() and "Превью" in msg
        assert due(datetime(2026, 1, 1, 11)) and not due(datetime(2026, 1, 1, 8))
        return True
    except AssertionError as e:
        print("freelance selftest:", e)
        return False
    finally:
        ORDERS, STATE, MEM, PROJ, LOG = saved
        g["tg_send"] = saved_send
        TOOLS_ON["v"] = True


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else "list"
    if cmd == "--daemon":
        daemon()
    elif cmd == "search" and "--hot" in argv:
        import freelance_hot as HOT
        for o in HOT.search_hot():
            print(f"[{o['id']}] {o['age_min']} мин · {o['bids']} откл. · {o['budget_text']} · {o['cat']} — {o['title'][:70]}\n  {o['url']}")
    elif cmd == "search":
        top = search(send="--send" in argv)
        for i, o in enumerate(top, 1):
            print(f"{i}. [{o['score']}] {o['src']} {o.get('budget') or '—'} ₽ fit {o['fit']} — {o['title']}\n   {o['url']}")
        print(f"отчёт: {MEM / f'digest-{datetime.now():%Y-%m-%d}.md'}")
    elif cmd == "build":
        print(build(argv[1], notify="--send" in argv))
    elif cmd == "revise":
        print(json.dumps(revise(argv[1], " ".join(argv[2:])), ensure_ascii=False, indent=1))
    elif cmd == "check":
        print(json.dumps(check(argv[1]), ensure_ascii=False, indent=1))
    elif cmd == "list" and "--new" in argv:
        cli_list(True)
    elif cmd == "queue":
        cli_list(False)
    elif cmd == "approve":
        cli_approve(argv[1])
    elif cmd == "reject":
        cli_reject(argv[1])
    elif cmd == "deliver":
        cli_deliver(argv[1])
    elif cmd == "list":
        for o in load(ORDERS, {}).values():
            if o.get("status") != "skip":
                print(o["id"], o.get("status"), o.get("title", "")[:60])
    elif cmd == "selftest":
        print("OK" if selftest() else "FAIL")


if __name__ == "__main__":
    main(sys.argv[1:])

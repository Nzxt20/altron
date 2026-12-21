"""Маркетинг My Shop: блог, аудитории, Google Business, посты из новостей, тренды X/TikTok, пакет рекламных креативов,
стратегия квартала, лид-магнит, Reddit/HN, Google Sheets, сигналы цен.

Публикация и платное — только через state["pending"] («да»/«нет»). Нет ключа → «Готово, нужен ключ: …» с путём.
Фон — только open_brain.
"""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
import re
import sys
import time
from pathlib import Path

import studio
from studio import _brain, _jload, _jsave, _json, slug
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
KEYS = Path(str(OWN.api_dir()))
CONTENT = ROOT / "memory" / "content"
YT_MEM = ROOT / "memory" / "youtube"
LEADS = ROOT / "memory" / "crm" / "leads.json"
SITE = OWN.shop("site")
TG = OWN.shop("telegram")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) AltronMarketing/1.0"}
SHOP = OWN.shop_line() or "мой магазин"


def _key(*p: str) -> str:
    try:
        f = KEYS.joinpath(*p)
        return f.read_text().strip() if f.exists() else ""
    except OSError:
        return ""


def need(what: str, path: str) -> str:
    return f"Готово, нужен ключ: {what} в {KEYS}/{path}"


def _ask(state: dict, what: str, fn, question: str) -> str:
    state["pending"] = (what, fn, time.time(), "marketing:" + what.lower()[:90], "high")
    return f"{question}\nСкажите «да» или «нет»."


def _get(url: str, **kw):
    import security as S
    kw.setdefault("headers", UA)
    kw.setdefault("timeout", 25)
    return S.safe_get(url, **kw)


def _save(sub: str, name: str, text: str) -> Path:
    d = REPORTS / sub
    d.mkdir(parents=True, exist_ok=True)
    f = d / name
    f.write_text(text, encoding="utf-8")
    return f


def md_to_html(md: str, title: str = "") -> str:
    import html as H
    out, in_ul = [], False
    for ln in md.splitlines():
        s = H.escape(ln.rstrip())
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', s)
        m = re.match(r"(#{1,3})\s+(.*)", s)
        if re.match(r"\s*[-*]\s+", s):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append("<li>" + re.sub(r"^\s*[-*]\s+", "", s) + "</li>")
            continue
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if m:
            out.append(f"<h{len(m.group(1))}>{m.group(2)}</h{len(m.group(1))}>")
        elif s.strip() and s.strip() != "---":
            out.append(f"<p>{s}</p>")
    if in_ul:
        out.append("</ul>")
    return (f"<!doctype html><html lang=\"ru\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width\">"
            f"<title>{H.escape(title)}</title><style>body{{font:17px/1.6 system-ui;max-width:720px;margin:2em auto;padding:0 1em}}"
            "h1,h2{line-height:1.2}@media print{a{color:#000}}</style></head><body>" + "\n".join(out) + "</body></html>")


# ---------- 1299 + 842: блог ----------
def blog_post(topic: str) -> dict:
    d = _json(_brain(
        f"SEO-статья для блога магазина {SHOP} про «{topic}». Русский, честно, без штампов и выдуманных цен. Верни JSON: "
        '{"title":"до 60 символов","meta_description":"140-160 символов","intro":"2-3 предложения",'
        '"sections":[{"h2":"","body":"2-3 абзаца"}],"faq":[{"q":"","a":""}]}. 4-6 разделов, 4 вопроса FAQ.', 3500), dict) or {}
    d = d if isinstance(d, dict) else {}
    title = str(d.get("title") or topic)[:70]
    md = [f"---\ntitle: {title}\ndescription: {str(d.get('meta_description', ''))[:170]}\ndate: {time.strftime('%F')}\n---\n", f"# {title}\n",
          str(d.get("intro", "")) + "\n"]
    for s in d.get("sections") or []:
        if isinstance(s, dict):
            md.append(f"## {s.get('h2', '')}\n\n{s.get('body', '')}\n")
    md.append(f"Актуальные цены смотрите на странице [Цены на телефоны]({SITE}/prices), каталог: [{SITE}]({SITE}).\n")
    md.append("## Частые вопросы\n")
    for q in d.get("faq") or []:
        if isinstance(q, dict):
            md.append(f"**{q.get('q', '')}**\n\n{q.get('a', '')}\n")
    md.append(f"---\n{SHOP}. Telegram: {TG}\n")
    text = "\n".join(md)
    f = _save("blog", f"{time.strftime('%F')}-{slug(title)}.md", text)
    return {"title": title, "file": str(f), "md": text, "meta": d.get("meta_description", "")}


def blog_text(topic: str) -> str:
    try:
        r = blog_post(topic)
    except Exception as e:  # noqa: BLE001
        return f"Статья не вышла: {str(e)[:120]}"
    return (f"Статья готова: «{r['title']}», {len(r['md'].split())} слов.\nФайл: {r['file']}\n"
            f"{OWN.site_host()} не на WordPress, так что файл можно добавить на сайт вручную. "
            "Если есть свой WordPress, скажите «опубликуй статью <файл> в wordpress».")


def blog_wordpress(path: str, state: dict) -> str:
    base, user, pw = _key("WordPress", "url.txt"), _key("WordPress", "user.txt"), _key("WordPress", "app_password.txt")
    f = Path(path).expanduser()
    if not (base and user and pw):
        return (need("WordPress (адрес сайта, пользователь, application password)", "WordPress/{url.txt,user.txt,app_password.txt}")
                + f". Важно: My Shopuz.com не WordPress, файл статьи готов, добавьте его на сайт вручную: {f}")
    if not f.exists():
        return f"Файла нет: {f}"
    md = f.read_text(encoding="utf-8")
    title = (re.search(r"^# (.+)$", md, re.M) or [0, f.stem])[1]
    body = md_to_html(re.sub(r"^---.*?---\n", "", md, flags=re.S), title)

    def go() -> str:
        import httpx
        import security as S
        ok, why = S.limits.allow("post")
        if not ok:
            return why
        r = httpx.post(base.rstrip("/") + "/wp-json/wp/v2/posts", auth=(user, pw), timeout=60,
                       json={"title": title, "content": body, "status": "publish"})
        if r.status_code >= 400:
            return f"WordPress не принял ({r.status_code}): {r.text[:150]}"
        return f"Опубликовал: {r.json().get('link', '')}"
    return _ask(state, f"опубликовать статью «{title}» на WordPress", go, f"Опубликовать «{title}» на {base}?")


# ---------- 1302: аудитории и рассылки ----------
def _norm_phone(p: str) -> str:
    d = re.sub(r"\D", "", p or "")
    if len(d) == 9:
        d = "998" + d
    return d if len(d) >= 11 else ""


def _norm_email(e: str) -> str:
    e = (e or "").strip().lower()
    return e if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e) else ""


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def audience_csv() -> tuple[Path | None, int]:
    """Только лиды с consent=true. CRM только читается. CSV: email,phone — SHA-256 для Meta Custom Audience."""
    leads = _jload(LEADS, {})
    rows = []
    for v in (leads.values() if isinstance(leads, dict) else leads):
        if not isinstance(v, dict) or v.get("consent") is not True:
            continue
        em, ph = _norm_email(v.get("email", "")), _norm_phone(v.get("phone", ""))
        if em or ph:
            rows.append((_sha(em) if em else "", _sha(ph) if ph else ""))
    if not rows:
        return None, 0
    d = REPORTS / "audiences"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"meta-{time.strftime('%F')}.csv"
    with f.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["email", "phone"])
        w.writerows(rows)
    return f, len(rows)


def audience_text(state: dict) -> str:
    f, n = audience_csv()
    if not f:
        return ("Нет лидов с согласием (consent=true) и телефоном/почтой в CRM, выгружать нечего. "
                "Без согласия человека в аудиторию не добавляю. Поле consent нужно ставить, когда клиент сам согласился.")
    tok, acc = _key("MetaAds", "token.txt"), _key("MetaAds", "ad_account_id.txt")
    base = f"CSV с хешами (SHA-256) на {__import__('ru_plural').pl(n, 'контакт', 'контакта', 'контактов')}: {f}\nМожно загрузить вручную в Ads Manager → Аудитории."
    if not (tok and acc):
        return base + "\n" + need("MetaAds (токен и номер кабинета для загрузки аудитории)", "MetaAds/token.txt и ad_account_id.txt")
    acc = acc if acc.startswith("act_") else "act_" + acc

    def go() -> str:
        import httpx
        r = httpx.post(f"https://graph.facebook.com/v21.0/{acc}/customaudiences", timeout=60,
                       data={"name": f"Altron {time.strftime('%F')}", "subtype": "CUSTOM", "customer_file_source": "USER_PROVIDED_ONLY",
                             "access_token": tok})
        aid = r.json().get("id")
        if not aid:
            return f"Meta не создал аудиторию: {r.text[:150]}"
        rows = list(csv.reader(f.open(encoding="utf-8")))[1:]
        r2 = httpx.post(f"https://graph.facebook.com/v21.0/{aid}/users", timeout=120,
                        data={"payload": json.dumps({"schema": ["EMAIL_SHA256", "PHONE_SHA256"], "data": rows}), "access_token": tok})
        return "Аудитория загружена." if r2.status_code < 400 else f"Meta не принял контакты: {r2.text[:150]}"
    return _ask(state, f"загрузить аудиторию ({n}) в Meta", go, base + f"\nЗагрузить {__import__('ru_plural').pl(n, 'контакт', 'контакта', 'контактов')} в Meta?")


def newsletter(topic: str, state: dict) -> str:
    """Черновик рассылки в Telegram-канал. Только канал, личные сообщения клиентам не шлю."""
    import content
    return content.channel_post_prepare(topic, state)


# ---------- 1313: Google Business ----------
GBP_LOC = CONTENT / "gbp_location.txt"
GBP_TOKEN = ROOT / "config" / "gbp_token.json"
SHEETS_TOKEN = ROOT / "config" / "sheets_token.json"


def _google_token(path: Path) -> str:
    d = _jload(path, {})
    if d.get("refresh_token") and d.get("client_id"):
        import httpx
        r = httpx.post(d.get("token_uri", "https://oauth2.googleapis.com/token"), timeout=30,
                       data={"grant_type": "refresh_token", "refresh_token": d["refresh_token"], "client_id": d["client_id"],
                             "client_secret": d.get("client_secret", "")})
        return r.json().get("access_token", "") if r.status_code == 200 else ""
    return d.get("access_token", "") or d.get("token", "")


def gbp_checklist() -> str:
    return (f"Чеклист Google Business Profile ({OWN.shop('name', 'мой магазин')}):\n1. Название ровно как вывеска, категория «Магазин мобильных телефонов».\n"
            f"2. Адрес и пин на карте: {OWN.shop('address', 'ваш адрес')}; часы работы и праздничные дни.\n3. Телефон {OWN.shop('phone', 'ваш')}, сайт {OWN.shop('site', 'ваш сайт')}.\n"
            "4. 10+ реальных фото: вход, витрина, касса, команда; обложка и логотип.\n5. Услуги и товары: iPhone, Samsung, Xiaomi, обмен, рассрочка.\n"
            "6. Раз в неделю локальный пост (акция, новинка) и ответы на все отзывы.\n7. Раздел «Вопросы и ответы»: заполнить 5 частых.\n"
            "8. Просить отзыв после покупки (ссылка/QR на кассе).")


def gbp_post(text: str, state: dict | None = None) -> str:
    loc = GBP_LOC.read_text().strip() if GBP_LOC.exists() else ""
    if not (GBP_TOKEN.exists() and loc):
        return (f"Готово, нужен ключ: Google Business Profile API — OAuth-токен в {GBP_TOKEN} и "
                f"id точки (вид accounts/123/locations/456) в {GBP_LOC}. Пока вот чеклист профиля:\n" + gbp_checklist())

    def go() -> str:
        import httpx
        tok = _google_token(GBP_TOKEN)
        if not tok:
            return "Google не дал токен, обновите config/gbp_token.json."
        r = httpx.post(f"https://mybusiness.googleapis.com/v4/{loc}/localPosts", timeout=60,
                       headers={"Authorization": f"Bearer {tok}"},
                       json={"languageCode": "ru", "summary": text[:1500], "topicType": "STANDARD"})
        return "Опубликовал в Google Business." if r.status_code < 400 else f"Google не принял ({r.status_code}): {r.text[:150]}"
    if state is None:
        return go()
    return _ask(state, "пост в Google Business", go, f"Опубликовать в Google Business:\n\n{text[:500]}\n")


# ---------- 1317: посты из новостей ----------
def news_items(n: int = 8) -> list[dict]:
    """news_reader отдаёт только дайджест целиком (gather/digest через agent-reach), поэтому берём Google News RSS."""
    import xml.etree.ElementTree as ET
    from urllib.parse import quote
    q = quote("iPhone OR Samsung OR смартфон")
    r = _get(f"https://news.google.com/rss/search?q={q}&hl=ru&gl=UZ&ceid=UZ:ru")
    out = []
    for it in ET.fromstring(r.text).iter("item"):
        out.append({"title": (it.findtext("title") or "").strip(), "link": (it.findtext("link") or "").strip(),
                    "date": it.findtext("pubDate") or ""})
        if len(out) >= n:
            break
    return out


def news_posts(n: int = 3) -> str:
    import content
    items = news_items(n)
    if not items:
        return "Свежих новостей не нашёл."
    out = []
    for it in items[:n]:
        c = content.captions("Новость для магазина телефонов (свой взгляд, без перепечатки): " + it["title"])
        tg = c.get("telegram", "")
        out.append(f"### {it['title']}\n{it['link']}\n== Instagram ==\n{c.get('instagram', '')}\n== LinkedIn ==\n"
                   f"{tg.split('---')[0].strip()}\n== Telegram ==\n{tg}")
    text = "\n\n".join(out)
    f = _save("news-posts", f"{time.strftime('%F')}.md", text)
    return f"{text}\n\n(черновики, ничего не опубликовал; файл {f})"


# ---------- 1320 + 1321: тренды X / TikTok ----------
SOC_TRENDS = YT_MEM / "social_trends.json"


def _feed_ideas(source: str, items: list[str]) -> None:
    d = _jload(SOC_TRENDS, {})
    d[source] = items[:15]
    d["t"] = time.strftime("%F %T")
    _jsave(SOC_TRENDS, d)


def x_trends(query: str = "iPhone OR Samsung lang:ru") -> str:
    bearer = _key("X", "bearer.txt")
    if not bearer:
        return need("X API v2 bearer token", "X/bearer.txt")
    import httpx
    r = httpx.get("https://api.twitter.com/2/tweets/search/recent", timeout=30, headers={"Authorization": f"Bearer {bearer}"},
                  params={"query": query, "max_results": 50, "tweet.fields": "public_metrics,lang"})
    if r.status_code >= 400:
        return f"X не ответил ({r.status_code}): {r.text[:120]}"
    rows = r.json().get("data", [])
    rows.sort(key=lambda t: -(t.get("public_metrics", {}).get("like_count", 0) + 2 * t.get("public_metrics", {}).get("retweet_count", 0)))
    top = [re.sub(r"\s+", " ", t["text"])[:140] for t in rows[:10]]
    _feed_ideas("x", top)
    return "Тренды X (в идеи контента добавил):\n" + "\n".join(f"• {t}" for t in top[:8])


def tiktok_trends() -> str:
    try:
        r = _get("https://ads.tiktok.com/business/creativecenter/inspiration/popular/hashtag/pc/en")
        tags = list(dict.fromkeys(re.findall(r'"hashtag_name"\s*:\s*"([^"]+)"', r.text)))[:15]
    except Exception:  # noqa: BLE001
        tags = []
    if not tags:
        return ("У TikTok нет открытого API трендов. Публичная страница Creative Center строится через JavaScript, "
                "без браузера хештеги не достать. Откройте её вручную: ads.tiktok.com/business/creativecenter, раздел Hashtags, страна Uzbekistan.")
    _feed_ideas("tiktok", ["#" + t for t in tags])
    return "Хештеги TikTok Creative Center (в идеи добавил): " + ", ".join("#" + t for t in tags[:12])


# ---------- 1329: пакет рекламных креативов ----------
HOOKS = ["вопрос", "цифра", "боль клиента", "срочность", "соцдоказательство", "сравнение", "секрет", "гарантия"]
ANGLES = ["цена", "рассрочка", "гарантия", "новинка", "обмен trade-in", "доставка по городу"]
AUDS = ["студенты", "родители", "бизнес", "геймеры", "подарок близким"]


def ad_batch(product: str, n: int = 60) -> dict:
    n = max(10, min(int(n), 120))
    combos = list(itertools.product(HOOKS, ANGLES, AUDS))
    step = max(1, len(combos) // n)
    pick = combos[::step][:n]
    rows, seen = [], set()
    for i in range(0, len(pick), 10):
        chunk = pick[i:i + 10]
        spec = [{"i": j + 1, "hook": h, "angle": a, "audience": u} for j, (h, a, u) in enumerate(chunk)]
        txt = _brain(f"Рекламные варианты для {SHOP}: «{product}». Для каждой строки сделай объявление. Без выдуманных цен и скидок, без штампов.\n"
                     f"Строки: {json.dumps(spec, ensure_ascii=False)}\nВерни JSON-список: "
                     '[{"i":1,"headline":"до 40 символов","text_ru":"до 125","text_uz":"до 125, латиница","cta":""}]', 3500)
        got = _json(txt, list) or []
        for g in got:
            if not isinstance(g, dict) or not g.get("headline"):
                continue
            key = re.sub(r"\W+", "", str(g["headline"]).lower())
            if key in seen:
                continue
            seen.add(key)
            j = int(g.get("i", 0)) - 1 if str(g.get("i", "")).isdigit() else -1
            h, a, u = chunk[j] if 0 <= j < len(chunk) else ("", "", "")
            rows.append({"hook": h, "angle": a, "audience": u, "headline": g["headline"], "text_ru": g.get("text_ru", ""),
                         "text_uz": g.get("text_uz", ""), "cta": g.get("cta", "")})
    d = REPORTS / "ads"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{time.strftime('%F')}-{slug(product)}.csv"
    with f.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["hook", "angle", "audience", "headline", "text_ru", "text_uz", "cta"])
        w.writeheader()
        w.writerows(rows)
    return {"file": str(f), "count": len(rows), "rows": rows}


def ad_batch_text(product: str, n: int = 60) -> str:
    try:
        r = ad_batch(product, n)
    except Exception as e:  # noqa: BLE001
        return f"Креативы не вышли: {str(e)[:120]}"
    return (f"Сделал {r['count']} вариантов (хуки × углы × аудитории, без дублей): {r['file']}\nПример: "
            + (r["rows"][0]["headline"] if r["rows"] else "-") + "\nКартинки к ним делаю только по просьбе: «картинки для креативов …» (платно).")


def ad_images(product: str, count: int, state: dict) -> str:
    count = max(1, min(count, 5))

    def go() -> str:
        import yt_edit
        out = []
        for i in range(count):
            r = yt_edit.ai_image(f"Advertising photo for a shop{(' in ' + OWN.city('en')) if OWN.city('en') else ''}: {product}, variant {i + 1}, clean, no text",
                                 REPORTS / "ads" / f"{slug(product)}-{i + 1}.png")
            out.append(str(r))
        return "Готово:\n" + "\n".join(out)
    return _ask(state, f"{count} картинок для рекламы (платно)", go, f"Сгенерировать {count} картинок про «{product}» (около ${0.05 * count:.2f})?")


# ---------- 1341: стратегия квартала ----------
def strategy_quarter() -> str:
    q = f"{time.strftime('%Y')}-Q{(time.localtime().tm_mon - 1) // 3 + 1}"
    outl = [json.loads(x) for x in (YT_MEM / "outliers.jsonl").read_text(encoding="utf-8").splitlines()[-30:] if x.strip()] \
        if (YT_MEM / "outliers.jsonl").exists() else []
    learn = ""
    for p in (ROOT / "memory" / "insta" / "learn.md", ROOT / "memory" / "youtube" / "learn.md"):
        if p.exists():
            learn += p.read_text(encoding="utf-8")[:1500] + "\n"
    txt = _brain(f"Бренд-стратегия на квартал {q} для {SHOP}; каналы YouTube (My Shop), Instagram, Telegram, сайт.\n"
                 f"Залетевшие у ниши: {json.dumps([o.get('title') for o in outl][:20], ensure_ascii=False)}\n"
                 f"Выводы по постам: {learn[:2500] or 'нет данных'}\n"
                 "Markdown: 1) Позиционирование (3 предложения) 2) 3-4 столпа контента 3) KPI по каждому из 3 месяцев "
                 "(только измеримые, без выдуманных текущих цифр) 4) Микс контента в процентах 5) 5 первых шагов. Кратко, без штампов.", 2500)
    f = _save("", f"strategy-{q}.md", f"# Стратегия {q}\n\n{txt}\n")
    return f"Стратегия на {q} готова: {f}\n\n" + txt[:900]


# ---------- 1344: видео → лид-магнит ----------
def leadmagnet(src_or_topic: str) -> dict:
    ctx, title = "", src_or_topic.strip()
    if re.match(r"https?://|[~/]", title):
        import yt_pack
        title, segs, _ = yt_pack.segments(title)
        ctx = " ".join(s["text"] for s in segs)[:9000]
    md = _brain(f"Сделай PDF-гайд «{title or 'Как выбрать б/у iPhone'}» для клиентов {SHOP}. Markdown: заголовок H1, короткое вступление, "
                "5-8 шагов или проверок чек-листом, раздел «Частые ошибки», в конце призыв написать в Telegram "
                f"{TG} за консультацией. Без выдуманных цен.\n" + (f"Опора на видео (расшифровка):\n{ctx}" if ctx else ""), 3000).strip()
    if TG not in md:
        md += f"\n\nНужна помощь с выбором? Напишите в Telegram {TG} или звоните +000 00 000 00 00."
    d = REPORTS / "leadmagnets"
    d.mkdir(parents=True, exist_ok=True)
    base = f"{time.strftime('%F')}-{slug(title)}"
    (d / f"{base}.md").write_text(md, encoding="utf-8")
    (d / f"{base}.html").write_text(md_to_html(md, title), encoding="utf-8")
    return {"md": str(d / f"{base}.md"), "html": str(d / f"{base}.html"), "title": title}


# ---------- 1214 + 1259: Reddit / Hacker News ----------
def reddit_top(sub: str, n: int = 8) -> list[dict]:
    r = _get(f"https://www.reddit.com/r/{re.sub(r'[^A-Za-z0-9_]', '', sub)}/top.json?t=day&limit={n}")
    return [{"title": c["data"].get("title", ""), "score": c["data"].get("score", 0), "comments": c["data"].get("num_comments", 0),
             "url": "https://reddit.com" + c["data"].get("permalink", "")} for c in r.json()["data"]["children"]][:n]


def hn_top(n: int = 8) -> list[dict]:
    ids = _get("https://hacker-news.firebaseio.com/v0/topstories.json").json()[:n]
    out = []
    for i in ids:
        it = _get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json").json() or {}
        out.append({"title": it.get("title", ""), "score": it.get("score", 0), "comments": it.get("descendants", 0),
                    "url": it.get("url") or f"https://news.ycombinator.com/item?id={i}"})
    return out


def social_read_text(kind: str, arg: str = "") -> str:
    try:
        rows = hn_top() if kind == "hn" else reddit_top(arg or "iphone")
    except Exception as e:  # noqa: BLE001
        return f"Не прочитал: {str(e)[:120]}"
    _feed_ideas("hn" if kind == "hn" else f"reddit_{arg or 'iphone'}", [r["title"] for r in rows])
    return ("Hacker News:\n" if kind == "hn" else f"Reddit r/{arg or 'iphone'} (топ дня):\n") + "\n".join(
        f"• {r['title'][:90]} ({r['score']} очк., {r['comments']} комм.)" for r in rows)


POST_RULES = {
    "x": "до 280 символов, один хук, максимум 2 хештега, ссылка в конце",
    "linkedin": "3-5 коротких абзацев, личный опыт владельца магазина, вопрос в конце, 3 хештега",
    "reddit": "заголовок-вопрос или находка без рекламы и ссылок на магазин, тело по делу; самопиар запрещён правилами большинства сабов",
    "threads": "до 500 символов, разговорный тон, вопрос аудитории",
    "hn": "формат «Show HN: …» или факт, заголовок до 80 символов, без маркетинга",
}


def post_draft(topic: str, platform: str, state: dict | None = None) -> str:
    platform = {"твиттер": "x", "twitter": "x", "линкедин": "linkedin", "реддит": "reddit", "тредс": "threads"}.get(platform.lower(), platform.lower())
    rule = POST_RULES.get(platform)
    if not rule:
        return "Шаблоны есть для: " + ", ".join(POST_RULES)
    import content
    text = content.deslop(_brain(f"Пост для {platform} про «{topic}» от лица магазина {SHOP}. Правила: {rule}. Без штампов.", 700))
    if platform == "hn":
        return text + "\n\n(на Hacker News публикуйте сами: у него нет API для постинга)"
    if state is None:
        return text
    return content.crosspost_text(text, [platform], state)


# ---------- 1326: Google Sheets ----------
def plan_csv() -> Path:
    import content
    f = CONTENT / "plan.csv"
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "date", "platform", "title", "status", "rubric"])
        for x in content._plan():
            w.writerow([x.get("id"), x.get("date"), x.get("platform"), x.get("title"), x.get("status"), x.get("rubric", "")])
    return f


def sheets_sync(state: dict) -> str:
    local = plan_csv()
    sid_f = CONTENT / "sheet_id.txt"
    sid = sid_f.read_text().strip() if sid_f.exists() else ""
    if not (SHEETS_TOKEN.exists() and sid):
        return (f"Локальная копия готова: {local}\nГотово, нужен ключ: Google Sheets — OAuth-токен в {SHEETS_TOKEN} "
                f"и id таблицы в {sid_f}.")
    rows = list(csv.reader(local.open(encoding="utf-8")))

    def go() -> str:
        import httpx
        tok = _google_token(SHEETS_TOKEN)
        r = httpx.put(f"https://sheets.googleapis.com/v4/spreadsheets/{sid}/values/A1", timeout=60,
                      params={"valueInputOption": "RAW"}, headers={"Authorization": f"Bearer {tok}"}, json={"values": rows})
        return f"Таблица обновлена ({len(rows) - 1} строк)." if r.status_code < 400 else f"Google не принял ({r.status_code}): {r.text[:120]}"
    return _ask(state, "обновить Google Таблицу контент-плана", go, f"Записать контент-план ({len(rows) - 1} строк) в Google Таблицу? Локальная копия: {local}")


# ---------- 680: сигналы цен ----------
def uzs_rate() -> dict:
    j = _get("https://cbu.uz/uz/arkhiv-kursov-valyut/json/").json()
    u = next((x for x in j if x.get("Ccy") == "USD"), {})
    return {"rate": u.get("Rate"), "diff": u.get("Diff"), "date": u.get("Date")}


def _headlines(q: str, n: int = 4) -> list[str]:
    import xml.etree.ElementTree as ET
    from urllib.parse import quote
    r = _get(f"https://news.google.com/rss/search?q={quote(q)}&hl=ru&gl=UZ&ceid=UZ:ru")
    return [(i.findtext("title") or "").strip() for i in ET.fromstring(r.text).iter("item")][:n]


def price_signals() -> str:
    data: dict = {}
    try:
        data["usd_uzs"] = uzs_rate()
    except Exception:  # noqa: BLE001
        data["usd_uzs"] = "нет данных"
    for k, q in (("войны", "война конфликт санкции"), ("экономика", "экономика Узбекистан курс доллар импорт"),
                 ("катастрофы", "землетрясение наводнение логистика"), ("техника", "цены iPhone Samsung подорожание")):
        try:
            data[k] = _headlines(q)
        except Exception:  # noqa: BLE001
            data[k] = []
    txt = _brain("Ты аналитик магазина телефонов " + OWN.shop_desc() + ". По данным ниже коротко (до 8 строк) напиши, что может повлиять на цены телефонов "
                 "на этой неделе: курс UZS/USD, логистика, санкции, новинки. Не выдумывай цифр, отделяй факт от предположения.\n"
                 + json.dumps(data, ensure_ascii=False)[:5000], 700)
    f = _save("", f"signals-{time.strftime('%F')}.md", f"# Сигналы цен {time.strftime('%F')}\n\n{txt}\n")
    return txt + f"\n(файл {f})"


# ---------- честные ответы: нет API / не функция ----------
def honest(kind: str) -> str:
    return {
        "xhs": "Xiaohongshu (RedNote): открытого API для публикации и чтения нет, аккаунт требует китайский номер. Автоматизировать не могу, "
               "могу подготовить текст и картинки, выложите вручную.",
        "vibe": "Конкурс по вайб-кодингу это событие, а не функция: кода для него нет. Могу помочь придумать и собрать проект для участия, если скажете, какой.",
        "money": "Руководство по монетизации это не функция, а тема для статьи. Могу написать гайд (реклама, партнёрки, лид-магниты) или посчитать доход канала по вашим цифрам.",
    }[kind]


# ---------- голос ----------
HINT = re.compile(
    r"(стать[юя]\s+(?:в\s+блог|для\s+блога)|(?:напиши|сделай)\s+(?:seo\s*)?стать|блог.{0,10}про\s|опубликуй\s+стать\w*.*wordpress|"
    r"аудитори\w+\s+для\s+(?:мет|meta|facebook|инст)|выгрузи\s+аудитор|рассылк\w*\s+в\s+телеграм|"
    r"google\s*business|гугл\s*бизнес|пост\s+в\s+google\s*бизнес|"
    r"пост\w*\s+из\s+новост|новост\w+\s+в\s+пост|тренд\w*\s+(?:в\s+)?(?:x\b|твиттер|тикток|tiktok)|"
    r"\d+\s+креатив\w*\s+для|пакет\s+креатив|картинк\w*\s+для\s+креатив|стратеги\w+\s+на\s+квартал|"
    r"лид.?магнит|что\s+(?:в\s+топе|на)\s+(?:reddit|реддит|hacker\s*news|хакер)|топ\s+(?:reddit|реддит)|"
    r"пост\s+для\s+(?:reddit|реддит|linkedin|линкедин|x|твиттер|threads|hacker\s*news)\s+про|"
    r"(?:выгрузи|обнови|синхронизируй).{0,30}(?:гугл|google).{0,3}табл|что\s+повлияет\s+на\s+цены|что\s+может\s+повлиять\s+на\s+цен|"
    r"xiaohongshu|рэднот|rednote|vibe.?coding|вайб.?кодинг\w*\s+конкурс|монетизаци\w+\s+(?:гайд|руководств))", re.I)


def handle(text: str, low: str, state: dict) -> str | None:
    t = (text or "").strip()
    low = low or t.lower()
    if not HINT.search(low):
        return None
    try:
        if re.search(r"xiaohongshu|рэднот|rednote", low):
            return honest("xhs")
        if re.search(r"vibe.?coding|вайб.?кодинг", low):
            return honest("vibe")
        if re.search(r"монетизаци", low):
            return honest("money")
        if m := re.search(r"опубликуй\s+стать\w*\s+(\S+)", t, re.I):
            return blog_wordpress(m.group(1), state)
        if m := re.search(r"(?:напиши|сделай)?\s*(?:seo\s*)?стать[юя]\s+(?:в\s+блог|для\s+блога)\s+про\s+(.+)", t, re.I | re.S) or \
                re.search(r"блог.{0,10}про\s+(.+)", t, re.I | re.S):
            return blog_text(m.group(1).strip())
        if re.search(r"(?:напиши|сделай)\s+(?:seo\s*)?стать", low):
            return None   # 21.12 hunt-b: «напиши статью про таблетки/аудиторию/тренды» — не выгрузка таблиц/аудиторий, а обычная статья
        if re.search(r"что\s+такое|что\s+значит|зачем\s+нуж|как\s+работает", low):
            return None   # 21.12 hunt-b: вопрос «что такое лид-магнит?» — не создание гайда
        if re.search(r"аудитори", low):
            return audience_text(state)
        if m := re.search(r"рассылк\w*\s+в\s+телеграм\w*\s*(?:про|:)?\s*(.+)", t, re.I | re.S):
            return newsletter(m.group(1).strip(), state)
        if re.search(r"чек.?лист", low) and re.search(r"бизнес", low):
            return gbp_checklist()
        if m := re.search(r"(?:google\s*business|гугл\s*бизнес)\s*:\s*(.+)", t, re.I | re.S):
            return gbp_post(m.group(1).strip(), state)
        if re.search(r"google\s*business|гугл\s*бизнес", low):
            return gbp_checklist()
        if re.search(r"новост", low):
            return news_posts()
        if re.search(r"тикток|tiktok", low) and "тренд" in low:
            return tiktok_trends()
        if "тренд" in low:
            m = re.search(r"(?:x|твиттер\w*)\s+(.+)", t, re.I)
            return x_trends(m.group(1)) if m else x_trends()
        if m := re.search(r"картинк\w*\s+для\s+креатив\w*\s+(.+)", t, re.I):
            return ad_images(m.group(1).strip(), 3, state)
        if m := re.search(r"(\d+)\s+креатив\w*\s+для\s+(.+)", t, re.I):
            return ad_batch_text(m.group(2).strip(), int(m.group(1)))
        if m := re.search(r"пакет\s+креатив\w*\s+(?:для\s+)?(.+)", t, re.I):
            return ad_batch_text(m.group(1).strip())
        if re.search(r"стратеги\w+\s+на\s+квартал", low):
            return strategy_quarter()
        if m := re.search(r"лид.?магнит\w*\s*(?:из|про|:)?\s*(.*)", t, re.I | re.S):
            r = leadmagnet(m.group(1).strip() or "Как выбрать б/у iPhone")
            return f"Гайд «{r['title']}» готов: {r['html']} (markdown: {r['md']}). Ничего не публиковал."
        if re.search(r"hacker\s*news|хакер", low):
            return social_read_text("hn")
        if m := re.search(r"(?:reddit|реддит)\s+r/(\w+)", t, re.I):
            return social_read_text("reddit", m.group(1))
        if re.search(r"топ\s+(?:reddit|реддит)|(?:reddit|реддит)", low) and not re.search(r"пост\s+для", low):
            return social_read_text("reddit", "iphone")
        if m := re.search(r"пост\s+для\s+([\w\s]+?)\s+про\s+(.+)", t, re.I | re.S):
            return post_draft(m.group(2).strip(), m.group(1).strip().lower(), state)
        if re.search(r"табл", low):
            return sheets_sync(state)
        if re.search(r"повлия", low):
            return price_signals()
    except Exception as e:  # noqa: BLE001
        return f"Не получилось: {str(e)[:160]}"
    return None


# ---------- selftest ----------
def selftest() -> bool:
    import tempfile
    g = globals()
    saved = {k: g[k] for k in ("REPORTS", "KEYS", "CONTENT", "YT_MEM", "LEADS", "GBP_TOKEN", "SHEETS_TOKEN", "GBP_LOC", "SOC_TRENDS", "_brain", "_get")}
    tmp = Path(tempfile.mkdtemp(prefix="mkt-st-"))
    import content
    csave = {k: content.__dict__[k] for k in ("MEM", "_brain")}
    try:
        g.update(REPORTS=tmp / "r", KEYS=tmp / "keys", CONTENT=tmp / "c", YT_MEM=tmp / "y", LEADS=tmp / "leads.json",
                 GBP_TOKEN=tmp / "gbp.json", SHEETS_TOKEN=tmp / "sh.json", GBP_LOC=tmp / "c" / "loc.txt")
        g["SOC_TRENDS"] = tmp / "y" / "social_trends.json"
        content.MEM = tmp / "c"

        class R:
            def __init__(self, text="", js=None):
                self.text, self._j, self.status_code = text, js, 200

            def json(self):
                return self._j
        RSS = "<rss><channel><item><title>iPhone 18 вышел</title><link>http://x/1</link></item></channel></rss>"

        def fget(url, **kw):
            if "news.google" in url:
                return R(RSS)
            if "cbu.uz" in url:
                return R(js=[{"Ccy": "USD", "Rate": "12000", "Diff": "5", "Date": "02.12.2026"}])
            if "reddit.com" in url:
                return R(js={"data": {"children": [{"data": {"title": "T", "score": 5, "num_comments": 2, "permalink": "/r/x/1"}}]}})
            if "topstories" in url:
                return R(js=[1])
            if "item/" in url:
                return R(js={"title": "HN T", "score": 9, "descendants": 3, "url": "http://h"})
            return R("")
        g["_get"] = fget

        def fake(prompt: str, max_tokens: int = 2500) -> str:
            if "SEO-статья" in prompt:
                return json.dumps({"title": "Как выбрать iPhone", "meta_description": "m", "intro": "i",
                                   "sections": [{"h2": "Шаг", "body": "текст"}], "faq": [{"q": "Q?", "a": "A"}]})
            if "Рекламные варианты" in prompt:
                rows = json.loads(re.search(r"Строки: (\[.*?\])\n", prompt, re.S).group(1))
                return json.dumps([{"i": r["i"], "headline": f"H{r['hook']}{r['angle']}{r['audience']}", "text_ru": "r", "text_uz": "u", "cta": "c"}
                                   for r in rows] + [{"i": 1, "headline": f"H{rows[0]['hook']}{rows[0]['angle']}{rows[0]['audience']}"}])
            if "подписи под материал" in prompt:
                return json.dumps({"instagram": "ig", "tiktok": "t", "youtube_shorts": "y", "telegram": "ru\n---\nuz", "x_threads": "x"})
            return "Текст ответа. CTA"
        g["_brain"] = fake
        content._brain = fake

        b = blog_post("выбор iPhone")
        ok = Path(b["file"]).exists() and f"{OWN.site_host()}/prices" in b["md"] and "## Шаг" in b["md"] and "**Q?**" in b["md"]
        st: dict = {}
        r = blog_wordpress(b["file"], st)
        ok = ok and r.startswith("Готово, нужен ключ") and "не WordPress" in r and "pending" not in st
        for n, v in (("url.txt", "https://wp.test"), ("user.txt", "u"), ("app_password.txt", "p")):
            (tmp / "keys" / "WordPress").mkdir(parents=True, exist_ok=True)
            (tmp / "keys" / "WordPress" / n).write_text(v)
        st = {}
        ok = ok and blog_wordpress(b["file"], st).endswith("«нет».") and callable(st["pending"][1])
        # аудитория
        LEADS.write_text(json.dumps({"a": {"consent": True, "phone": "90 123 45 67", "email": " A@B.com "},
                                     "b": {"consent": False, "phone": "901234568"}, "c": {"phone": "901234569"}}))
        f, n = audience_csv()
        rows = list(csv.reader(f.open()))
        ok = ok and n == 1 and rows[1] == [_sha("a@b.com"), _sha("998901234567")] and "901234568" not in f.read_text()
        st = {}
        ok = ok and "Готово, нужен ключ" in audience_text(st) and _norm_phone("+998 90 123-45-67") == "998901234567"
        # gbp
        ok = ok and gbp_post("x").startswith("Готово, нужен ключ") and "Чеклист" in gbp_post("x")
        # новости
        ok = ok and "iPhone 18" in news_posts(1) and "== LinkedIn ==" in news_posts(1)
        # тренды
        ok = ok and x_trends().startswith("Готово, нужен ключ") and "Creative Center" in tiktok_trends()
        # креативы
        ab = ad_batch("iPhone 16", 25)
        hs = [r["headline"] for r in ab["rows"]]
        ok = ok and ab["count"] == len(set(hs)) and ab["count"] >= 20 and Path(ab["file"]).exists()
        st = {}
        ok = ok and "pending" not in st and ad_images("x", 2, st).endswith("«нет».")
        # стратегия, лид-магнит
        ok = ok and "Стратегия" in strategy_quarter() and list((tmp / "r").glob("strategy-*.md"))
        lm = leadmagnet("Как выбрать б/у iPhone")
        ok = ok and Path(lm["html"]).read_text().startswith("<!doctype") and (not TG or TG in Path(lm["md"]).read_text())
        # reddit / hn
        ok = ok and "HN T" in social_read_text("hn") and "T (5" in social_read_text("reddit", "iphone")
        st = {}
        ok = ok and "Шаблоны есть" in post_draft("x", "nope") and "Hacker" in post_draft("тест", "hn")
        # sheets
        content.plan_add("пост про Samsung")
        ok = ok and Path(plan_csv()).exists() and sheets_sync({}).count("Готово, нужен ключ") == 1
        # сигналы
        ok = ok and "Текст ответа" in price_signals()
        # handle
        ok = ok and "Xiaohongshu" in handle("xiaohongshu", "xiaohongshu", {}) and "монетизац" in handle("монетизация гайд", "монетизация гайд", {}).lower()
        ok = ok and "Статья готова" in handle("напиши статью в блог про iphone", "напиши статью в блог про iphone", {})
        ok = ok and handle("привет", "привет", {}) is None
        return bool(ok)
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("selftest error:", repr(e))
        return False
    finally:
        g.update(saved)
        content.__dict__.update(csave)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    print("OK" if selftest() else "FAIL")

"""SEO сайта My Shopuz.com: аудит (до 15 страниц) + план правок по приоритету + Search Console (если есть доступ).

«сео аудит» / «проверь сайт на seo» → reports/seo-<домен>-<дата>.md и короткий итог.
«search console» / «запросы сайта»   → топ запросов, «почти в топе» (позиции 5–20), страницы с низким CTR.
  Доступ: config/gsc_token.json (OAuth Google, scope webmasters.readonly) — «готово, нужен ключ».
Только чтение, никаких правок сайта.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
SITE = OWN.shop("site")
REPORTS = ROOT / "reports"
GSC_TOKEN = ROOT / "config" / "gsc_token.json"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) AltronSEO/1.0"}


def get(url: str):
    import security as S
    t0 = time.time()
    r = S.safe_get(url, timeout=20, headers=UA, follow_redirects=True)
    r.elapsed_s = round(time.time() - t0, 2)
    return r


def _tag(html: str, rx: str) -> list[str]:
    return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m)).strip() for m in re.findall(rx, html, re.I | re.S)]


def page(url: str) -> dict:
    try:
        r = get(url)
    except Exception as e:  # noqa: BLE001
        return {"url": url, "error": str(e)[:120]}
    h = r.text if "html" in r.headers.get("content-type", "") else ""
    meta = lambda n: (re.search(rf'<meta[^>]+(?:name|property)=["\']{n}["\'][^>]*content=["\']([^"\']*)', h, re.I) or  # noqa: E731
                      re.search(rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:name|property)=["\']{n}["\']', h, re.I))
    md = meta("description")
    imgs = re.findall(r"<img\b[^>]*>", h, re.I)
    links = {urljoin(str(r.url), x.split("#")[0]) for x in re.findall(r'<a[^>]+href=["\']([^"\']+)', h, re.I)}
    host = urlparse(str(r.url)).netloc
    return {"url": url, "final": str(r.url), "status": r.status_code, "sec": r.elapsed_s, "bytes": len(r.content),
            "title": (_tag(h, r"<title[^>]*>(.*?)</title>") or [""])[0], "desc": md.group(1).strip() if md else "",
            "h1": _tag(h, r"<h1[^>]*>(.*?)</h1>"), "h2": len(re.findall(r"<h2", h, re.I)),
            "canonical": (re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)', h, re.I) or [None, ""])[1],
            "lang": (re.search(r"<html[^>]+lang=[\"']([^\"']+)", h, re.I) or [None, ""])[1],
            "noindex": bool(re.search(r'<meta[^>]+robots[^>]+noindex', h, re.I)) or "noindex" in r.headers.get("x-robots-tag", ""),
            "og": bool(meta("og:title")), "viewport": bool(meta("viewport")),
            "schema": sorted(set(re.findall(r'"@type"\s*:\s*"([^"]+)"', h)))[:40],
            "img": len(imgs), "img_noalt": sum(1 for i in imgs if not re.search(r'alt=["\'][^"\']+', i, re.I)),
            "words": len(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", h, flags=re.S | re.I).split()),
            "links": sorted(u for u in links if urlparse(u).netloc == host and u.startswith("http"))[:200],
            "hreflang": len(re.findall(r'hreflang=', h, re.I))}


def audit(site: str = SITE, limit: int = 15) -> dict:
    site = site.rstrip("/")
    res: dict = {"site": site, "t": time.strftime("%F %T"), "pages": [], "robots": "", "sitemap": [], "llms": False}
    try:
        rb = get(site + "/robots.txt")
        res["robots"] = rb.text[:3000] if rb.status_code == 200 else ""
    except Exception:  # noqa: BLE001
        pass
    sm_urls = re.findall(r"(?im)^sitemap:\s*(\S+)", res["robots"]) or [site + "/sitemap.xml"]
    for sm in sm_urls[:3]:
        try:
            x = get(sm)
            locs = re.findall(r"<loc>\s*([^<\s]+)", x.text) if x.status_code == 200 else []
            for sub in [u for u in locs if u.endswith(".xml")][:3]:
                locs += re.findall(r"<loc>\s*([^<\s]+)", get(sub).text)
            res["sitemap"] += [u for u in locs if not u.endswith(".xml")]
        except Exception:  # noqa: BLE001
            pass
    try:
        res["llms"] = get(site + "/llms.txt").status_code == 200
    except Exception:  # noqa: BLE001
        pass
    try:
        res["http_redirect"] = str(get(site.replace("https://", "http://")).url).startswith("https://")
    except Exception:  # noqa: BLE001
        res["http_redirect"] = None
    home = page(site + "/")
    res["pages"].append(home)
    prod = [u for u in res["sitemap"] if re.search(r"/(m|p|product)/", u)][:3]   # карточки товаров обязательно
    queue = prod + [u for u in (res["sitemap"][:limit * 6] or home.get("links", [])) if u.rstrip("/") != site]
    seen = {site + "/"}
    for u in queue:
        if len(res["pages"]) >= limit:
            break
        if u in seen or re.search(r"\.(jpg|png|webp|pdf|zip)$|/cart|/checkout|/login|\?", u, re.I):
            continue
        seen.add(u)
        res["pages"].append(page(u))
        time.sleep(0.5)
    res["issues"] = issues(res)
    return res


def issues(res: dict) -> list[dict]:
    """Находки с приоритетом: 1 — критично для индекса, 2 — влияет на клики/позиции, 3 — улучшение."""
    out = []
    add = lambda pr, what, fix, urls=(): out.append({"p": pr, "what": what, "fix": fix, "urls": list(urls)[:5]})  # noqa: E731
    P = [p for p in res["pages"] if "error" not in p]
    if not res["robots"]:
        add(2, "Нет robots.txt", "Добавить robots.txt с Sitemap: …/sitemap.xml")
    elif re.search(r"(?im)^disallow:\s*/\s*$", res["robots"]):
        add(1, "robots.txt закрывает весь сайт (Disallow: /)", "Убрать Disallow: / для User-agent: *")
    if not res["sitemap"]:
        add(1, "Нет sitemap.xml (или пустой)", "Сгенерировать sitemap со всеми товарами и категориями, указать в robots.txt и Search Console")
    if res.get("http_redirect") is False:
        add(1, "http:// не перекидывает на https://", "301-редирект на https")
    bad = [p["url"] for p in res["pages"] if "error" in p or p.get("status", 200) >= 400]
    if bad:
        add(1, f"Страницы с ошибкой: {len(bad)}", "Починить или 301 на живые страницы", bad)
    ni = [p["url"] for p in P if p["noindex"]]
    if ni:
        add(1, f"noindex на {len(ni)} стр.", "Убрать noindex со страниц, которые должны быть в поиске", ni)
    t = [p["url"] for p in P if not p["title"]]
    if t:
        add(1, f"Нет <title> на {len(t)} стр.", "Уникальный title 30–60 символов: модель + «цена в <город>» + бренд", t)
    tl = [p["url"] for p in P if p["title"] and not 25 <= len(p["title"]) <= 65]
    if tl:
        add(2, f"Title слишком короткий/длинный на {len(tl)} стр.", "30–60 символов, ключ в начале", tl)
    titles = [p["title"] for p in P if p["title"]]
    dup = {x for x in titles if titles.count(x) > 1}
    if dup:
        add(2, f"Одинаковые title: {len(dup)}", "Сделать уникальными (модель/память/цвет)", [p["url"] for p in P if p["title"] in dup])
    d = [p["url"] for p in P if not p["desc"]]
    if d:
        add(2, f"Нет meta description на {len(d)} стр.", "120–160 символов: цена, наличие, рассрочка, доставка по городу", d)
    h1 = [p["url"] for p in P if len(p["h1"]) != 1]
    if h1:
        add(2, f"H1 нет или их несколько на {len(h1)} стр.", "Ровно один H1 с названием товара/категории", h1)
    c = [p["url"] for p in P if not p["canonical"]]
    if c:
        add(2, f"Нет canonical на {len(c)} стр.", "rel=canonical на основной URL (особенно у фильтров и вариантов)", c)
    if P and not P[0]["lang"]:
        add(3, "Не указан язык (<html lang>)", "lang=\"uz\" или \"ru\"; для двух языков — hreflang")
    if not any(p["hreflang"] for p in P):
        add(3, "Нет hreflang (uz/ru)", "Если есть версии на двух языках — связать hreflang")
    if not any(s in ("Product", "Offer") for p in P for s in p["schema"]):
        add(2, "Нет разметки Product/Offer (schema.org)", "JSON-LD Product с price, priceCurrency=UZS, availability — звёзды/цены в выдаче")
    if not any(s in ("LocalBusiness", "Store", "MobilePhoneStore", "ElectronicsStore", "Organization") for p in P for s in p["schema"]):
        add(2, "Нет LocalBusiness/Store разметки", "JSON-LD MobilePhoneStore: адрес, телефон, часы, карта")
    na = [p["url"] for p in P if p["img"] and p["img_noalt"] / p["img"] > 0.3]
    if na:
        add(3, f"Картинки без alt на {len(na)} стр.", "alt = модель + цвет", na)
    slow = [p["url"] for p in P if p["sec"] > 2.5]
    if slow:
        add(2, f"Медленный ответ (>2.5 с) на {len(slow)} стр.", "Кэш, сжатие картинок WebP, CDN", slow)
    thin = [p["url"] for p in P if p["words"] < 150]
    if thin:
        add(3, f"Мало текста (<150 слов) на {len(thin)} стр.", "Описание товара своими словами (не копия с сайта производителя), FAQ", thin)
    if not all(p["og"] for p in P):
        add(3, "Нет Open Graph (превью в Telegram/Instagram)", "og:title, og:image, og:description")
    if not res["llms"]:
        add(3, "Нет llms.txt (видимость в ИИ-поиске)", "Короткий /llms.txt: кто вы, адрес, категории, ссылки на прайс")
    if P and not P[0]["viewport"]:
        add(1, "Нет meta viewport — плохо на телефоне", "<meta name=viewport content=\"width=device-width, initial-scale=1\">")
    out.sort(key=lambda x: x["p"])
    return out


def report(res: dict) -> Path:
    REPORTS.mkdir(parents=True, exist_ok=True)
    host = urlparse(res["site"]).netloc
    f = REPORTS / f"seo-{host}-{time.strftime('%F')}.md"
    pr = {1: "🔴 Критично", 2: "🟠 Важно", 3: "🟡 Улучшение"}
    L = [f"# SEO-аудит {res['site']} ({res['t']})", "",
         f"Проверено страниц: {len(res['pages'])}; в sitemap: {len(res['sitemap'])}; robots.txt: {'есть' if res['robots'] else 'нет'}; "
         f"llms.txt: {'есть' if res['llms'] else 'нет'}.", "", "## План правок (по приоритету)"]
    for i, x in enumerate(res["issues"], 1):
        L.append(f"{i}. {pr[x['p']]} — {x['what']}. **Что сделать:** {x['fix']}" + (f"\n   Примеры: {', '.join(x['urls'][:3])}" if x["urls"] else ""))
    L += ["", "## Страницы", "| URL | код | сек | title | desc | H1 | schema |", "|---|---|---|---|---|---|---|"]
    for p in res["pages"]:
        if "error" in p:
            L.append(f"| {p['url']} | ошибка | | {p['error'][:40]} | | | |")
        else:
            L.append(f"| {p['url'][:60]} | {p['status']} | {p['sec']} | {p['title'][:40]} ({len(p['title'])}) | "
                     f"{len(p['desc'])} | {len(p['h1'])} | {','.join(p['schema'][:3])} |")
    L += ["", "## Search Console", gsc_text() if GSC_TOKEN.exists() else
          "Нет доступа. Готово, нужен ключ: config/gsc_token.json (OAuth, scope webmasters.readonly) — шаги в reports/seo-setup.md."]
    f.write_text("\n".join(L) + "\n", encoding="utf-8")
    return f


# ---------- Search Console ----------
def gsc_rows(days: int = 28, dims: tuple = ("query",), limit: int = 250) -> list[dict]:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_file(str(GSC_TOKEN), ["https://www.googleapis.com/auth/webmasters.readonly"])
    svc = build("searchconsole", "v1", credentials=creds, cache_discovery=False)
    end = time.strftime("%F", time.localtime(time.time() - 3 * 86400))
    start = time.strftime("%F", time.localtime(time.time() - (days + 3) * 86400))
    prop = json.loads(GSC_TOKEN.read_text()).get("property") or f"sc-domain:{OWN.site_host()}"
    r = svc.searchanalytics().query(siteUrl=prop, body={"startDate": start, "endDate": end, "dimensions": list(dims),
                                                        "rowLimit": limit}).execute()
    return r.get("rows", [])


def gsc_text() -> str:
    if not GSC_TOKEN.exists():
        return "Search Console: готово, нужен ключ — config/gsc_token.json (см. reports/seo-setup.md)."
    try:
        rows = gsc_rows()
    except Exception as e:  # noqa: BLE001
        return f"Search Console не ответил: {str(e)[:150]}"
    top = sorted(rows, key=lambda r: -r["clicks"])[:10]
    near = [r for r in rows if 5 <= r["position"] <= 20 and r["impressions"] >= 30]
    near.sort(key=lambda r: -r["impressions"])
    low = [r for r in rows if r["impressions"] >= 100 and r["ctr"] < 0.01 and r["position"] <= 10]
    f = lambda r: f"«{r['keys'][0]}» клики {r['clicks']}, показы {r['impressions']}, поз. {r['position']:.1f}"  # noqa: E731
    return ("Топ запросов:\n" + "\n".join(f"• {f(r)}" for r in top) +
            ("\nПочти в топе (5–20, добить контентом/ссылками):\n" + "\n".join(f"• {f(r)}" for r in near[:10]) if near else "") +
            ("\nМного показов, мало кликов (переписать title/description):\n" + "\n".join(f"• {f(r)}" for r in low[:8]) if low else ""))


# ---------- видимость в ИИ-поиске, позиции, отзывы ----------
WATCH = ROOT / "memory" / "seo"
AI_QUESTIONS = ["Где купить iPhone в Ташкенте недорого?", "Toshkentda iPhone qayerdan olsa bo'ladi?",
                "Лучший магазин телефонов в Ташкенте с рассрочкой", "Ташкент купить б/у iPhone с гарантией"]
KEYWORDS = ["iphone narxi toshkent", "купить iphone ташкент", "iphone 17 pro max цена ташкент", *filter(None, [OWN.shop("name").lower()]),
            "iphone rassrochka toshkent", "samsung s25 narxi"]
BRAND_RX = re.compile("|".join(re.escape(w) for w in (OWN.shop("name"), OWN.brand()) if w) or r"(?!x)x", re.I)


def ai_visibility() -> dict:
    """Спрашиваем ИИ-поиск (веб-поиск Claude/OpenAI через live_tools + свободные модели) — называют ли нас."""
    import live_tools
    res = {}
    for q in AI_QUESTIONS:
        try:
            ans = live_tools.lookup(q)
        except Exception as e:  # noqa: BLE001
            ans = f"ошибка {e}"
        res[q] = {"mentioned": bool(BRAND_RX.search(ans or "")), "sample": (ans or "")[:300]}
    WATCH.mkdir(parents=True, exist_ok=True)
    with (WATCH / "ai_visibility.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"t": time.strftime("%F"), "res": {k: v["mentioned"] for k, v in res.items()}}, ensure_ascii=False) + "\n")
    return res


def ai_visibility_text() -> str:
    r = ai_visibility()
    n = sum(v["mentioned"] for v in r.values())
    tips = ("Чтобы чаще цитировали: llms.txt уже есть; держите на сайте FAQ с прямыми ответами (цены, рассрочка, гарантия, адрес), "
            "профили в Google/Yandex картах с отзывами, упоминания на uz-сайтах и в Telegram-каналах.")
    return f"ИИ-поиск называет My Shop в {n} из {len(r)} вопросов:\n" + \
        "\n".join(f"{'✅' if v['mentioned'] else '❌'} {q}" for q, v in r.items()) + "\n" + tips


def rank(keyword: str, site: str = f"{OWN.site_host()}") -> int | None:
    """Позиция сайта по запросу: Search Console (если есть ключ) иначе открытый поиск (ddgs), топ-30."""
    if GSC_TOKEN.exists():
        try:
            rows = [r for r in gsc_rows(dims=("query",), limit=1000) if r["keys"][0] == keyword]
            return round(rows[0]["position"]) if rows else None
        except Exception:  # noqa: BLE001
            pass
    try:
        from ddgs import DDGS
        hits = DDGS().text(keyword, region="uz-ru", max_results=30) or []
    except Exception:  # noqa: BLE001
        return None
    for i, h in enumerate(hits, 1):
        if site in (h.get("href") or ""):
            return i
    return None


def reviews() -> str:
    """Отзывы из Google Maps (Places API, ключ). Yandex Карты API отзывов не даёт — только ссылка."""
    key = Path(str(OWN.api_file('GooglePlaces', 'api_key.txt')))
    if not key.exists():
        return (f"Отзывы Google: готово, нужен ключ — Places API в {OWN.api_dir()}/GooglePlaces/api_key.txt "
                "(+ place_id.txt). Яндекс: отзывы смотреть на yandex.uz/maps/org/51404429041 (API у Яндекса нет).")
    import httpx
    pid = (key.parent / "place_id.txt").read_text().strip()
    j = httpx.get(f"https://places.googleapis.com/v1/places/{pid}", timeout=20,
                  headers={"X-Goog-Api-Key": key.read_text().strip(), "X-Goog-FieldMask": "rating,userRatingCount,reviews"}).json()
    rv = j.get("reviews") or []
    return f"Google: ★{j.get('rating')} ({j.get('userRatingCount')} отзывов)\n" + \
        "\n".join(f"{r.get('rating')}★ {((r.get('text') or {}).get('text') or '')[:150]}" for r in rv[:5])


def watch_daily() -> str:
    """Раз в сутки (sales.tick): позиции по ключам → memory/seo/ranks.jsonl; заметные падения → Telegram."""
    WATCH.mkdir(parents=True, exist_ok=True)
    cur = {k: rank(k) for k in KEYWORDS}
    f = WATCH / "ranks.jsonl"
    prev = {}
    if f.exists():
        lines = f.read_text(encoding="utf-8").splitlines()
        prev = json.loads(lines[-1]).get("r", {}) if lines else {}
    with f.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": time.strftime("%F"), "r": cur}, ensure_ascii=False) + "\n")
    drops = [f"{k}: {prev[k]}→{v or '—'}" for k, v in cur.items() if prev.get(k) and (not v or v - prev[k] >= 3)]
    if drops:
        try:
            import tg_bot
            tg_bot.push("📉 SEO: позиции упали — " + "; ".join(drops))
        except Exception:  # noqa: BLE001
            pass
    return "\n".join(f"• {k}: {v or 'не в топ-30'}" for k, v in cur.items())


# ---------- llms.txt / agents.txt ----------
def _sitemap_urls(site: str) -> list[str]:
    locs: list[str] = []
    try:
        rb = get(site + "/robots.txt")
        sm = re.findall(r"(?im)^sitemap:\s*(\S+)", rb.text if rb.status_code == 200 else "") or [site + "/sitemap.xml"]
    except Exception:  # noqa: BLE001
        sm = [site + "/sitemap.xml"]
    for u in sm[:3]:
        try:
            x = get(u)
            found = re.findall(r"<loc>\s*([^<\s]+)", x.text) if x.status_code == 200 else []
            for sub in [f for f in found if f.endswith(".xml")][:3]:
                found += re.findall(r"<loc>\s*([^<\s]+)", get(sub).text)
            locs += [f for f in found if not f.endswith(".xml")]
        except Exception:  # noqa: BLE001
            pass
    return list(dict.fromkeys(locs))


def generate_llms(site: str = SITE, limit: int = 20) -> dict:
    """llms.txt, llms-full.txt и agents.txt из sitemap/страниц в reports/site-files/. Сайт — отдельный проект, НЕ выкладываю."""
    site = site.rstrip("/")
    urls = _sitemap_urls(site) or [site + "/"]
    pages = [p for p in (page(u) for u in urls[:limit]) if not p.get("error") and p.get("status") == 200 and not p.get("noindex")]
    name = pages[0]["title"].split("—")[-1].split("|")[-1].strip() if pages and pages[0].get("title") else OWN.shop('name', 'мой магазин')
    llms = [f"# {name}", "", f"> Магазин телефонов {OWN.shop_desc()}: новые и б/у iPhone, Samsung, Xiaomi, обмен, рассрочка. "
            "Цены меняются, актуальные смотрите на страницах каталога.", "", "## Страницы"]
    llms += [f"- [{p['title'] or p['url']}]({p['url']}): {p['desc'][:160]}" for p in pages]
    full = [f"# {name} — полный список страниц", ""]
    for p in pages:
        full += [f"## {p['title'] or p['url']}", f"URL: {p['url']}", f"Описание: {p['desc']}", f"Заголовки H1: {'; '.join(p['h1'])}",
                 f"Разметка: {', '.join(p['schema']) or '-'}", ""]
    agents = ["# agents.txt — правила для ИИ-агентов", f"Site: {site}", "Allow: чтение каталога, цен, контактов и страниц блога",
              "Allow: цитирование с указанием источника и ссылкой на страницу", "Disallow: оформление заказов и платежей без участия человека",
              "Disallow: массовое копирование каталога и фото", f"Contact: {OWN.contact()}", ""]
    d = REPORTS / "site-files"
    d.mkdir(parents=True, exist_ok=True)
    (d / "llms.txt").write_text("\n".join(llms) + "\n", encoding="utf-8")
    (d / "llms-full.txt").write_text("\n".join(full) + "\n", encoding="utf-8")
    (d / "agents.txt").write_text("\n".join(agents), encoding="utf-8")
    return {"dir": str(d), "pages": len(pages), "files": ["llms.txt", "llms-full.txt", "agents.txt"]}


# ---------- YouTube: что люди реально ищут ----------
def yt_keywords(topic: str, n: int = 12) -> list[str]:
    """Подсказки поиска YouTube по теме ролика (бесплатно, без ключа): реальные запросы зрителей для названия и тегов."""
    import requests
    main = re.split(r"[:—(]", topic)[0]
    main = re.sub(r"^(the|a|an)\s+", "", main.strip(), flags=re.I)
    bare = re.sub(r"\b1\d{3}\b|\b20\d{2}\b", "", main).strip()
    seeds = list(dict.fromkeys(x for x in (main, bare, bare + " history", bare + " explained", "why " + bare) if len(x) > 3))
    out: list[str] = []
    for q in seeds:
        try:
            r = requests.get("https://suggestqueries.google.com/complete/search", headers=UA, timeout=8,
                             params={"client": "firefox", "ds": "yt", "hl": "en", "gl": "US", "q": q})
            for x in r.json()[1]:
                if x not in out and x.lower() != q.lower():
                    out.append(x)
        except Exception:  # noqa: BLE001
            continue
    return out[:n]


# ---------- голос / чат ----------
HINT = re.compile(r"\bseo\b|\bсео\b|search\s*console|серч\s*консол|аудит\w*\s+сайт|запрос\w*\s+сайт|"
                  r"llms\.?txt|agents\.txt|позици\w*\s+(сайт|в\s+google|в\s+гугл)|видимост\w*\s+в\s+ии|ии.?поиск|отзыв\w*\s+(о\s+нас|магазин|в\s+гугл|google)", re.I)


def handle(text: str, low: str, state: dict) -> str | None:
    try:
        import studio
        r = studio.route(text, low, state)
        if r is not None:
            return r
    except Exception:  # noqa: BLE001
        pass
    if not HINT.search(low):
        return None
    # 21.12 hunt-f HF15: «что такое сео», «сколько стоит сео», «что такое llms.txt» — вопрос, а не «проверь наш сайт»:
    # раньше запускался аудит 15 страниц / генерация файлов по сети.
    if re.search(r"^(?:а\s+)?(?:что\s+(?:такое|значит|это)|кто\s+так\w+|зачем|почему|сколько\s+стоит|как\s+(?:работает|стать|выучить|"
                 r"научиться|учить|сделать\s+сео|правильно))\b", low):
        return None
    if re.search(r"llms|agents\.txt", low):
        m = re.search(r"https?://[^\s]+|\b[\w-]+\.(?:uz|com|ru|net|org)\b", text)
        site = (m.group(0) if m else SITE)
        r = generate_llms(site if site.startswith("http") else "https://" + site)
        return f"Сделал {', '.join(r['files'])} ({r['pages']} страниц): {r['dir']}. На сайт не выкладывал, это отдельный проект, положите файлы в корень сайта."
    if re.search(r"search\s*console|серч|запрос", low):
        return gsc_text()
    if re.search(r"ии.?поиск|ai.?поиск|chatgpt|перплекс|perplexity|цитир", low):
        if not re.search(r"нас\b|наш|магазин|phone\s*arena|видимост|цитир|называ|упомина|сайт", low):
            return None   # 21.12 hunt-f HF15: «какой лучший ии поиск» — не проверка видимости магазина (4 запроса live_tools)
        return ai_visibility_text()
    if re.search(r"позици|выдач", low):
        return watch_daily()
    if re.search(r"отзыв", low):
        return reviews()
    m = re.search(r"https?://[^\s]+|\b[\w-]+\.(?:uz|com|ru|net|org)\b", text)
    site = m.group(0) if m else SITE
    site = site if site.startswith("http") else "https://" + site
    res = audit(site)
    f = report(res)
    top = res["issues"][:5]
    return (f"SEO {urlparse(site).netloc}: {len(res['pages'])} стр., находок {len(res['issues'])}. Главное:\n" +
            "\n".join(f"{i}. {x['what']} → {x['fix']}" for i, x in enumerate(top, 1)) + f"\nПолный план: {f}")


def selftest() -> bool:
    html = ('<html lang="ru"><head><title>iPhone 16 Pro цена — Shop Uz</title>'
            '<meta name="description" content="x"><link rel="canonical" href="https://a.uz/p">'
            '<script type="application/ld+json">{"@type":"Product"}</script></head><body><h1>iPhone</h1>'
            '<img src=a.jpg><a href="/p2">p</a></body></html>')
    res = {"site": "https://a.uz", "t": "", "robots": "User-agent: *\nDisallow: /\n", "sitemap": [], "llms": False,
           "http_redirect": True,
           "pages": [{"url": "https://a.uz/", "status": 200, "sec": 0.3, "title": "", "desc": "", "h1": [], "h2": 0,
                      "canonical": "", "lang": "", "noindex": False, "og": False, "viewport": True, "schema": [], "img": 2,
                      "img_noalt": 2, "words": 50, "links": [], "hreflang": 0}]}
    iss = issues(res)
    ok = [iss[0]["p"] == 1, any("Disallow" in x["what"] for x in iss), any("Product" in x["what"] for x in iss)]
    t = _tag(html, r"<title[^>]*>(.*?)</title>")
    ok.append(t and t[0].startswith("iPhone 16 Pro"))
    ok.append(bool(HINT.search("сделай сео аудит сайта")) and not HINT.search("привет"))
    # llms.txt
    import tempfile
    g = globals()
    saved = {k: g[k] for k in ("REPORTS", "get", "page")}
    tmp = Path(tempfile.mkdtemp())

    class R:
        def __init__(self, t):
            self.text, self.status_code = t, 200
    try:
        g["REPORTS"] = tmp
        g["get"] = lambda u: R("<urlset><url><loc>https://a.uz/p1</loc></url></urlset>" if "sitemap" in u else "")
        g["page"] = lambda u: {"url": u, "status": 200, "title": f"iPhone — {OWN.shop('name', 'мой магазин')}", "desc": "описание", "h1": ["iPhone"],
                               "schema": ["Product"], "noindex": False}
        r = generate_llms("https://a.uz")
        ok.append(r["pages"] == 1 and f"[iPhone — {OWN.shop('name', 'мой магазин')}](https://a.uz/p1)" in (tmp / "site-files" / "llms.txt").read_text(encoding="utf-8")
                  and "Allow" in (tmp / "site-files" / "agents.txt").read_text(encoding="utf-8") and (tmp / "site-files" / "llms-full.txt").exists())
        ok.append("llms.txt" in (handle("сделай llms.txt для сайта a.uz", "сделай llms.txt для сайта a.uz", {}) or ""))
    finally:
        g.update(saved)
    return all(ok)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    if len(sys.argv) > 1 and sys.argv[1] == "audit":
        r = audit(sys.argv[2] if len(sys.argv) > 2 else SITE)
        print(report(r))
        for x in r["issues"]:
            print(x["p"], x["what"])
    else:
        print("OK" if selftest() else "FAIL")

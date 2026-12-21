#!/usr/bin/env python3
"""«Горячие заказы» (06.12, хозяин: «надо заработать сегодня, пусть $5–10»).

Только свежие (< 2 ч), мало откликов (≤ 10), фиксированная цена, маленькая понятная работа на час:
короткий текст, перевод, рерайт, описание товара, простой баннер, транскрипция, мелкая правка HTML.
Сортировка: свежесть и число откликов (не бюджет). До 5 лучших → memory/freelance/offers.json, status new, hot: true.

Источники — без входа, только httpx:
  • Freelancer.com: официальный открытый API /api/projects/0.1/projects/active (время, отклики, тип цены, флаги pf_only/fulltime);
  • PeoplePerHour: открытые страницы категорий (posted_dt, proposalCount, project_type).
Guru отдаёт 403 автоматическим запросам — не обходим, выключен.
Отклик/сообщение заказчику — только после «да» хозяина (главный чат → approve/deliver).
"""
from __future__ import annotations

import re
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

MAX_AGE_MIN = 120
MAX_BIDS = 10
HOT_TOP = 5
HOURS = (9, 23)            # Ташкент; Мак в +05:00
EVERY_MIN = 30
FL_API = ("https://www.freelancer.com/api/projects/0.1/projects/active/?limit=100&offset={off}&project_types%5B%5D=fixed"
          "&full_description=true&job_details=true&upgrade_details=true")
PPH = ["writing-translation", "design", "technology-programming", "video-photography-audio"]

R = lambda p: re.compile(p, re.I)  # noqa: E731
# маленькая работа на час → категория исполнителя
SMALL = [("translate", R(r"\btranslat\w*|перев[оеё]д")),
         ("transcribe", R(r"transcri\w*|subtitl\w*|captions?\b|\bsrt\b|расшифров|субтитр")),
         ("text", R(r"rewrit\w*|paraphras\w*|proofread\w*|product descriptions?|short (text|article|bio|description)|blog post|"
                    r"\bcopy ?writ\w*|ad copy|caption|slogan|tagline|email (copy|template)|cover letter|bio\b|рерайт|описани\w* товар|"
                    r"корректур|вычит|короткий текст")),
         ("design", R(r"banner|thumbnail|flyer|poster|social media (post|graphic)|instagram post|cover image|баннер|обложк|превью")),
         ("html_fix", R(r"(fix|change|update|adjust|tweak|edit)\w* [\w ]{0,30}(html|css|landing page|web ?page|button|header|footer|"
                        r"responsive|mobile view)|html/css|правк\w* (html|верстк|вёрстк)|поправить (верстк|вёрстк|сайт)"))]
BIG = R(r"full (website|app|platform)|e-?commerce (site|store) from scratch|mobile app|\bapp development|saas|mvp|crm|erp|"
        r"\bbook\b|novel|\bebook|manuscript|\d{2,}\s*(articles|pages|products|videos)|\b(50|100|200|500|1000)\+? (words )?(articles|pages)|"
        r"monthly|weekly|per week|per month|ongoing|long[- ]term|series of")
BAN = R(r"\bno ai\b|not (use )?ai|without ai|ai[- ]free|no chatgpt|human[- ](written|created|made|only)|100% human|ai detect\w*|"
        r"preferred freelancer|beginners? (are )?welcome|newbies?|no experience (needed|required)|"
        r"telegram|whatsapp|wechat|skype|discord|signal app|contact me (on|via)|"
        r"upfront|deposit|registration fee|pay (a )?fee|pay (to|for) (start|training|access)|security fee|"
        r"politic\w*|election|campaign for|candidate|propaganda|"
        r"admission essay|personal statement|college essay|scholarship essay|homework|assignment|coursework|thesis|dissertation|"
        r"exam|quiz|test answers|research paper|academic|"
        r"fake review|reviews? (for|on) (amazon|google|trustpilot)|crypto|casino|betting|gambl|adult|nsfw|onlyfans")


def fx():
    import freelance as F
    return F


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def from_freelancer(timeout: float = 20) -> list[dict]:
    out = []
    for off in (0, 100):
        r = httpx.get(FL_API.format(off=off), headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
        r.raise_for_status()
        for p in (r.json().get("result") or {}).get("projects") or []:
            up = p.get("upgrades") or {}
            cur = p.get("currency") or {}
            b = p.get("budget") or {}
            rate = float(cur.get("exchange_rate") or 1)
            out.append({"id": f"frl-Freelancer_project_{p['id']}", "src": "Freelancer.com", "title": clean(p.get("title"))[:150],
                        "desc": clean(p.get("description"))[:1500], "url": f"https://www.freelancer.com/projects/{p.get('seo_url', p['id'])}",
                        "type": p.get("type"), "age_min": int((time.time() - float(p.get("time_submitted") or 0)) / 60),
                        "bids": int((p.get("bid_stats") or {}).get("bid_count") or 0),
                        "usd_min": round(float(b.get("minimum") or 0) * rate, 1), "usd_max": round(float(b.get("maximum") or 0) * rate, 1),
                        "budget_text": f"{cur.get('sign', '')}{b.get('minimum') or 0:g}–{b.get('maximum') or 0:g} {cur.get('code', '')}",
                        "blocked": [k for k in ("pf_only", "qualified", "fulltime", "nonpublic", "NDA", "enterprise", "recruiter") if up.get(k)],
                        "skills": ", ".join(j.get("name", "") for j in p.get("jobs") or [])[:200], "lang": p.get("language")})
    return out


def from_pph(timeout: float = 20) -> list[dict]:
    import freelance as F
    out = []
    for cat in PPH:
        page = httpx.get(f"https://www.peopleperhour.com/freelance-jobs/{cat}", headers={"User-Agent": "Mozilla/5.0"},
                         timeout=timeout, follow_redirects=True).text
        key = '"type":"projects","attributes":'
        import json
        for m in re.finditer(re.escape(key), page):
            try:
                a, _ = json.JSONDecoder().raw_decode(page[m.end():])
            except ValueError:
                continue
            if a.get("item_type") != "job" or not a.get("open", True):
                continue
            try:
                age = int((time.time() - datetime.strptime(a.get("posted_dt", ""), "%Y-%m-%d %H:%M:%S").timestamp()) / 60)
            except ValueError:
                age = 10 ** 6
            cur = a.get("currency") or "USD"
            usd = float(a.get("budget") or 0) * F.FX_USD.get(cur, 1)
            out.append({"id": f"pph-{a['proj_id']}", "src": "PeoplePerHour", "title": clean(a.get("title"))[:150],
                        "desc": clean(a.get("proj_desc"))[:1500], "url": a.get("url") or "", "type": a.get("project_type"),
                        "age_min": age, "bids": int(a.get("proposalCount") or 0), "usd_min": round(usd, 1), "usd_max": round(usd, 1),
                        "budget_text": f"{float(a.get('budget') or 0):g} {cur}", "blocked": [], "skills": "", "lang": "en"})
    return out


def judge(o: dict) -> tuple[str | None, str]:
    """→ (категория исполнителя | None, почему отсеян)."""
    import freelance_exec as X
    t = f"{o['title']} {o['desc']} {o.get('skills', '')}"
    if o["age_min"] > MAX_AGE_MIN:
        return None, "старый"
    if o["bids"] > MAX_BIDS:
        return None, "много откликов"
    if o.get("type") != "fixed":
        return None, "почасовой"
    if o.get("blocked"):
        return None, "ограничен: " + ",".join(o["blocked"])
    if BAN.search(t) or X.ONGOING.search(t):
        return None, "запрет ИИ / ловушка / постоянная / учебная / политика"
    if o.get("usd_min", 0) >= 500 and re.search(r"translat|перев", t, re.I):
        return None, "дорогой перевод для новичка — похоже на ловушку"
    if BIG.search(t) or o.get("usd_max", 0) > 400:
        return None, "не на час"
    if o.get("lang") not in (None, "en", "ru"):
        return None, f"язык {o.get('lang')}"
    if re.search(r"translat", t, re.I) and re.search(r"chinese|japanese|german|french|arabic|korean|spanish|italian|portuguese|"
                                                    r"hindi|telugu|tamil|marathi|bengali|urdu|turkish|dutch|polish|vietnamese|thai", t, re.I):
        return None, "пара языков не наша"
    for cat, rx in SMALL:
        if rx.search(o["title"]) or rx.search(o["desc"][:400]):
            return cat, ""
    return None, "не маленькая понятная работа"


def hot_score(o: dict) -> float:
    return round(100 - o["age_min"] / 2 - o["bids"] * 4, 1)        # свежее и меньше откликов — выше


def search_hot(fetch=None, ask=None, now: datetime | None = None) -> list[dict]:
    F = fx()
    found, errs = [], []
    for fn in (fetch or [from_freelancer, from_pph]):
        try:
            found += fn()
        except Exception as e:  # noqa: BLE001
            errs.append(f"{getattr(fn, '__name__', 'src')}: {str(e)[:80]}")
    q = F.load(F.offers_path(), {})
    db = F.load(F.ORDERS, {})
    picked, why = [], {}
    for o in found:
        if o["id"] in q or db.get(o["id"], {}).get("status", "skip") != "skip":
            continue                                  # уже в очереди или в работе («skip» дневного поиска не мешает)
        cat, reason = judge(o)
        if not cat:
            why[reason] = why.get(reason, 0) + 1
            continue
        o.update(cat=cat, hot=True, score=hot_score(o), fit=8, budget=int(o.get("usd_max", 0) * F.RUB_PER_USD))
        picked.append(o)
    top = sorted(picked, key=lambda o: -o["score"])[:HOT_TOP]
    for o in top:
        o["draft"] = F.draft(o, ask)
        o["status"] = "new"
        o["found"] = (now or datetime.now()).isoformat(timespec="seconds")
        db[o["id"]] = o
        off = F.offer_from(o)
        off.update(hot=True, age_min=o["age_min"], bids=o["bids"], deadline="≈1 час")
        q[o["id"]] = off
    F.save(F.ORDERS, db)
    F.save(F.offers_path(), q)
    F.log(f"hot: found {len(found)}, picked {len(picked)}, queued {len(top)}, skipped {why}, errors {errs}")
    return top


def due_hot(now: datetime | None = None) -> bool:
    F = fx()
    now = now or datetime.now()
    if not HOURS[0] <= now.hour < HOURS[1] or not F.conf().get("hot", True):
        return False
    last = F.load(F.STATE, {}).get("last_hot", 0)
    return now.timestamp() - float(last) >= EVERY_MIN * 60 - 30


def selftest() -> bool:
    base = dict(src="Freelancer.com", type="fixed", age_min=30, bids=3, usd_min=10, usd_max=30, blocked=[], skills="", lang="en", desc="")
    cases = [({"title": "Translate short English text to Russian"}, "translate"),
             ({"title": "Rewrite 3 product descriptions"}, "text"),
             ({"title": "Simple banner for Facebook ad"}, "design"),
             ({"title": "Fix header css on my landing page"}, "html_fix"),
             ({"title": "Transcribe 10 min audio"}, "transcribe"),
             ({"title": "Rewrite my article", "desc": "NO AI allowed, human-written only"}, None),
             ({"title": "Translate document", "desc": "beginners welcome, 600 EUR", "usd_min": 650}, None),
             ({"title": "Write admission essay"}, None),
             ({"title": "Rewrite text", "blocked": ["pf_only"]}, None),
             ({"title": "Rewrite text", "bids": 25}, None),
             ({"title": "Rewrite text", "age_min": 300}, None),
             ({"title": "Rewrite text", "type": "hourly"}, None),
             ({"title": "Translate my text", "desc": "contact me on WhatsApp"}, None),
             ({"title": "Translate English to Spanish"}, None)]
    try:
        for extra, want in cases:
            got = judge({**base, "id": "x", **extra})[0]
            assert got == want, (extra, got)
        assert hot_score({**base, "age_min": 10, "bids": 0}) > hot_score({**base, "age_min": 100, "bids": 8})
        return True
    except AssertionError as e:
        print("freelance_hot selftest:", e)
        return False


if __name__ == "__main__":
    print("OK" if selftest() else "FAIL")

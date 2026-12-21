"""Аналитика My Shop: YouTube, Telegram-канал, Instagram.

Сколько подписчиков прибавилось за день/неделю, просмотры последних видео/постов, лучшие публикации.
Голосом — коротко, полный отчёт — reports/social-<дата>.md. Снимки по дням — memory/social/<дата>.json.

Источники (только чтение):
  YouTube  — YouTube Analytics API (точно, если хозяин подключил: core/youtube_api.py), иначе
             открытая страница канала через yt-dlp (YouTube округляет подписчиков: 93 тыс.).
  Telegram — Telethon (точно, если вход сделан: core/tg.py login), иначе открытая страница t.me/s/<канал>.
  Instagram — agent-reach (нужен вход хозяина: agent-reach login instagram).

Запуск: venv/bin/python core/social.py   (снимок + отчёт)
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import subprocess
import sys
from pathlib import Path

import httpx
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parent.parent
BRAND = (yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}).get("brand", "канал хозяина")
CFG = yaml.safe_load((ROOT / "config" / "social.yaml").read_text(encoding="utf-8"))
SNAP = ROOT / "memory" / "social"
REPORTS = ROOT / "reports"
YTDLP = next((str(p) for p in (Path.home() / ".local/bin/yt-dlp", Path("/usr/local/bin/yt-dlp")) if p.exists()), "yt-dlp")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


def fmt(n) -> str:
    if n is None:
        return "?"
    n = int(n)
    if abs(n) < 10000:
        return f"{n:,}".replace(",", " ")
    if abs(n) < 1_000_000:
        return f"{n / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " тыс."
    return f"{n / 1e6:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " млн"


def sign(n) -> str:
    return "?" if n is None else (f"+{fmt(n)}" if n >= 0 else f"−{fmt(-n)}")


def _num(s: str) -> int:
    """«6.71K», «1.2M», «741» → число."""
    s = s.strip().replace(",", ".").upper()
    mult = 1000 if s.endswith("K") else 1_000_000 if s.endswith("M") else 1
    try:
        return int(float(s.rstrip("KM")) * mult)
    except ValueError:
        return 0


# ---------- YouTube ----------
def _flat(url: str, n: int) -> dict:
    try:
        r = subprocess.run([YTDLP, url, "--flat-playlist", "--playlist-end", str(n), "-J",
                            "--extractor-args", "youtube:lang=en"], capture_output=True, text=True, timeout=180)
        return json.loads(r.stdout or "{}") or {}
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        return {}


def youtube() -> dict:
    cid, n = CFG["youtube_channel_id"], CFG.get("recent", 10)
    out: dict = {"source": "public", "subs": None, "videos": []}
    for kind in ("videos", "shorts"):
        d = _flat(f"https://www.youtube.com/channel/{cid}/{kind}", n)
        out["subs"] = out["subs"] or d.get("channel_follower_count")
        out["videos"] += [{"id": e["id"], "title": e.get("title", ""), "views": e.get("view_count") or 0,
                           "kind": "short" if kind == "shorts" else "video"}
                          for e in d.get("entries") or [] if isinstance(e, dict) and e.get("id")]
    import youtube_api as Y
    if Y.ready():
        try:
            out.update(_yt_api(Y))
            out["source"] = "api"
        except Exception as e:  # noqa: BLE001 — токен отозван/нет сети: остаёмся на открытых данных
            out["api_error"] = str(e)[:200]
    return out


def _yt_api(Y) -> dict:
    yt, an = Y.service(), Y.service("youtubeAnalytics", "v2")
    st = (yt.channels().list(part="statistics", mine=True).execute().get("items") or [{}])[0].get("statistics", {})
    end = dt.date.today()
    res: dict = {"subs": int(st.get("subscriberCount", 0)) or None, "total_views": int(st.get("viewCount", 0))}
    for key, days in (("day", 1), ("week", 7)):
        # Analytics отстаёт на 1–2 дня: берём последние доступные сутки/неделю.
        start = end - dt.timedelta(days=days + 1)
        r = an.reports().query(ids="channel==MINE", startDate=str(start), endDate=str(end - dt.timedelta(days=2) if days == 1 else end),
                               metrics="subscribersGained,subscribersLost,views").execute()
        row = (r.get("rows") or [[0, 0, 0]])[0]
        res[f"api_{key}"] = {"gained": int(row[0]), "lost": int(row[1]), "views": int(row[2])}
    r = an.reports().query(ids="channel==MINE", startDate=str(end - dt.timedelta(days=7)), endDate=str(end),
                           metrics="views", dimensions="video", sort="-views", maxResults=5).execute()
    ids = [row[0] for row in r.get("rows") or []]
    if ids:
        names = {v["id"]: v["snippet"]["title"] for v in yt.videos().list(part="snippet", id=",".join(ids)).execute().get("items", [])}
        res["top_week"] = [{"id": row[0], "title": names.get(row[0], row[0]), "views": int(row[1])} for row in r["rows"]]
    return res


# ---------- Telegram ----------
def telegram() -> dict:
    ch = CFG["telegram_channel"]
    import tg
    err = ""
    if tg.ready():
        try:
            return _tg_telethon(tg, ch)
        except Exception as e:  # noqa: BLE001 — сессия слетела: открытая страница
            err = str(e)[:200]
    out = _tg_public(ch)
    if err:
        out["telethon_error"] = err
    return out


def _tg_telethon(tg, ch: str) -> dict:
    from telethon.tl.functions.channels import GetFullChannelRequest

    async def go(cl):
        ent = await cl.get_entity(ch)
        full = await cl(GetFullChannelRequest(ent))
        posts = [{"id": m.id, "views": m.views or 0, "date": m.date.isoformat(), "title": (m.text or "").strip()[:90]}
                 async for m in cl.iter_messages(ent, limit=CFG.get("recent", 10)) if m.views is not None]
        return {"source": "telethon", "subs": full.full_chat.participants_count, "posts": posts}
    return tg.run(go)


def _tg_public(ch: str) -> dict:
    try:
        page = httpx.get(f"https://t.me/s/{ch}", headers=UA, timeout=20, follow_redirects=True).text
    except httpx.HTTPError as e:
        return {"source": "public", "subs": None, "posts": [], "error": str(e)[:200]}
    m = re.search(r'counter_value">([^<]+)</span>\s*<span class="counter_type">subscribers', page)
    posts = []
    for block in page.split('class="tgme_widget_message_wrap')[1:]:
        pid = re.search(r'data-post="[^"/]+/(\d+)"', block)
        views = re.search(r'tgme_widget_message_views">([^<]+)', block)
        if not (pid and views):
            continue
        txt = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', block, flags=re.S)
        title = html.unescape(re.sub(r"<[^>]+>", " ", txt.group(1))) if txt else "(фото/видео)"
        when = re.search(r'datetime="([^"]+)"', block)
        posts.append({"id": int(pid.group(1)), "views": _num(views.group(1)),
                      "date": when.group(1) if when else "", "title": re.sub(r"\s+", " ", title).strip()[:90]})
    posts = sorted(posts, key=lambda p: -p["id"])[:CFG.get("recent", 10)]
    return {"source": "public", "subs": _num(m.group(1)) if m else None, "posts": posts}


# ---------- Instagram ----------
def _find_key(obj, keys: tuple[str, ...]):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in keys and isinstance(v, (int, float, str)) and str(v).replace(".", "").isdigit():
                return int(float(v))
        for v in obj.values():
            r = _find_key(v, keys)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_key(v, keys)
            if r is not None:
                return r
    return None


def instagram() -> dict:
    user = CFG.get("instagram", "")

    def reach(*args) -> dict:
        try:
            r = subprocess.run(["agent-reach", "instagram", *args], capture_output=True, text=True, timeout=120)
            return json.loads(r.stdout or "{}")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return {"ok": False, "error": {"code": "NO_AGENT_REACH"}}
    prof = reach("profile", user)
    if not prof.get("ok"):
        return {"source": "none", "subs": None, "posts": [], "error": (prof.get("error") or {}).get("code", "ERROR")}
    posts = reach("posts", user, "--limit", str(CFG.get("recent", 10)))
    items = []
    for i, p in enumerate(posts.get("items") or []):
        items.append({"id": str(p.get("id") or p.get("shortcode") or p.get("code") or i),
                      "views": _find_key(p, ("play_count", "view_count", "video_view_count", "plays", "views")) or
                      _find_key(p, ("like_count", "likes")) or 0,
                      "likes": _find_key(p, ("like_count", "likes")),
                      "title": str(p.get("caption") or p.get("text") or "")[:90].replace("\n", " ")})
    return {"source": "agent-reach", "posts": items,
            "subs": _find_key(prof.get("items") or prof, ("followers", "follower_count", "followers_count", "edge_followed_by"))}


# ---------- снимки и прирост ----------
def collect() -> dict:
    snap = {"t": dt.datetime.now().isoformat(timespec="seconds")}
    for name, fn in (("yt", youtube), ("tg", telegram), ("ig", instagram)):
        try:
            snap[name] = fn()
        except Exception as e:  # noqa: BLE001 — одна сеть упала, остальные считаем
            snap[name] = {"source": "error", "subs": None, "error": str(e)[:200]}
    SNAP.mkdir(parents=True, exist_ok=True)
    (SNAP / f"{dt.date.today()}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    return snap


def _older(days: int) -> tuple[dict, int] | None:
    """Снимок как можно ближе к «days дней назад» (не новее), иначе самый старый из прошлых дней."""
    today = dt.date.today()
    past = sorted(p for p in SNAP.glob("*.json") if p.stem < str(today))
    if not past:
        return None
    target = str(today - dt.timedelta(days=days))
    pick = [p for p in past if p.stem <= target]
    p = pick[-1] if pick else past[0]
    return json.loads(p.read_text(encoding="utf-8")), (today - dt.date.fromisoformat(p.stem)).days


def growth(snap: dict, net: str, days: int) -> tuple[int | None, int]:
    old = _older(days)
    if not old or old[0].get(net, {}).get("subs") is None or snap.get(net, {}).get("subs") is None:
        return None, 0
    return snap[net]["subs"] - old[0][net]["subs"], old[1]


def gained_views(snap: dict, net: str, key: str = "videos") -> list[dict]:
    """Сколько просмотров каждое видео/пост набрал(о) с прошлого снимка."""
    old = _older(1)
    if not old:
        return []
    before = {str(v["id"]): v["views"] for v in old[0].get(net, {}).get(key, [])}
    out = [{**v, "gain": v["views"] - before[str(v["id"])]} for v in snap.get(net, {}).get(key, []) if str(v["id"]) in before]
    return sorted(out, key=lambda v: -v["gain"])


# ---------- текст для голоса и отчёт ----------
NAMES = {"yt": "YouTube", "tg": "Telegram", "ig": "Instagram"}


def _subs_line(snap: dict, net: str, week: bool) -> str:
    d = snap.get(net) or {}
    if d.get("subs") is None:
        if net == "ig":
            return "Instagram не подключён."
        return f"{NAMES[net]}: данных нет."
    approx = d.get("source") == "public"
    parts = [f"{NAMES[net]}: {fmt(d['subs'])} подписчиков"]
    api = d.get("api_week" if week else "api_day")
    if api:
        parts.append(f"за {'неделю' if week else 'сутки'} +{fmt(api['gained'])} −{fmt(api['lost'])}")
    else:
        g, days = growth(snap, net, 7 if week else 1)
        if g is not None:
            period = "сутки" if days == 1 else "неделю" if days == 7 else __import__('ru_plural').pl(days, 'день', 'дня', 'дней') + ""
            parts.append(f"за {period} {'примерно ' if approx else ''}{sign(g)}")
        else:
            parts.append("прирост покажу со следующего замера")
    return ", ".join(parts) + "."


def _best(items: list[dict], n: int = 1) -> list[dict]:
    return sorted(items, key=lambda v: -(v.get("views") or 0))[:n]


def voice_text(snap: dict, week: bool = False) -> str:
    lines = [_subs_line(snap, "yt", week)]
    yt = snap.get("yt") or {}
    top = (yt.get("top_week") if week else None) or _best(yt.get("videos", []))
    if top:
        title = re.sub(r"#\S+", "", top[0]["title"]).strip(" .")[:60]
        lines.append(f"Лучшее видео: «{title}» — {fmt(top[0]['views'])} просмотров.")
    lines.append(_subs_line(snap, "tg", week))
    posts = (snap.get("tg") or {}).get("posts") or []
    if posts:
        avg = sum(p["views"] for p in posts) // len(posts)
        lines.append(f"Посты набирают в среднем {fmt(avg)}, лучший — {fmt(_best(posts)[0]['views'])}.")
    lines.append(_subs_line(snap, "ig", week))
    return " ".join(lines)


def report(snap: dict) -> Path:
    today = dt.date.today()
    md = [f"# Соцсети {BRAND} — {today}", "", f"Замер: {snap['t']}", ""]
    for net in ("yt", "tg", "ig"):
        d = snap.get(net) or {}
        md += [f"## {NAMES[net]}", "", f"Источник: {d.get('source')}"
               + (" (числа округлены самой площадкой)" if d.get("source") == "public" else ""), ""]
        if d.get("subs") is None:
            md += [f"Нет данных ({d.get('error', 'не подключено')}).", ""]
            continue
        md.append(f"- Подписчиков: **{fmt(d['subs'])}**")
        for key, label in (("day", "сутки"), ("week", "неделю")):
            api = d.get(f"api_{key}")
            if api:
                md.append(f"- За {label} (YouTube Analytics): +{api['gained']} / −{api['lost']}, просмотров {fmt(api['views'])}")
            else:
                g, days = growth(snap, net, 1 if key == "day" else 7)
                md.append(f"- За {label}: {sign(g) + f' (сравнение с замером {days} дн. назад)' if g is not None else 'нужен прошлый замер'}")
        key = "videos" if net == "yt" else "posts"
        items = d.get(key) or []
        if d.get("top_week"):
            md += ["", "Лучшие видео за неделю (Analytics):", ""]
            md += [f"{i + 1}. [{v['title']}](https://youtu.be/{v['id']}) — {fmt(v['views'])}" for i, v in enumerate(d["top_week"])]
        if items:
            gain = {str(v["id"]): v["gain"] for v in gained_views(snap, net, key)}
            md += ["", "| Публикация | Просмотры | За сутки |", "|---|---|---|"]
            for v in items:
                link = (f"https://youtu.be/{v['id']}" if net == "yt" else
                        f"https://t.me/{CFG['telegram_channel']}/{v['id']}" if net == "tg" else "")
                title = (v["title"] or "без подписи").replace("|", "/")
                md.append(f"| {f'[{title}]({link})' if link else title} | {fmt(v['views'])} | "
                          f"{sign(gain[str(v['id'])]) if str(v['id']) in gain else '—'} |")
        md.append("")
    path = REPORTS / f"social-{today}.md"
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    return path


def stats(week: bool = False) -> str:
    snap = collect()
    path = report(snap)
    return voice_text(snap, week) + f" Подробно — reports/{path.name}."


def morning_line() -> str:
    """Одна строка для утренней сводки (core/morning.py)."""
    snap = collect()
    report(snap)
    parts = []
    for net in ("yt", "tg"):
        g, days = growth(snap, net, 1)
        api = (snap.get(net) or {}).get("api_day")
        if api:
            parts.append(f"{NAMES[net]} +{api['gained']} −{api['lost']}")
        elif g is not None and days == 1:
            parts.append(f"{NAMES[net]} {sign(g)}")
    return ("Подписчики за сутки: " + ", ".join(parts) + ".") if parts else ""


ASK = re.compile(r"(сколько|как|какой|какая|какие|покажи|дай|расскажи|что)\b.{0,40}"
                 r"(подписчик|просмотр|статистик|аналитик|прирост|охват)|"
                 r"(статистик|аналитик|отч[её]т)\w*\s+(по\s+)?(канал|соцсет|ютуб|youtube|телеграм|инстаграм|подписчик)|"
                 r"(лучш\w+)\s+(видео|пост|публикац)", re.I)


def handle(text: str, low: str) -> str | None:
    if not ASK.search(low):
        return None
    if re.search(r"конкурент", low):
        return None
    # 21.12 hunt-f HF11: «что такое охват», «как увеличить подписчиков», «сколько подписчиков у мистера биста» — вопрос-совет
    # или чужой канал, а не «наша статистика»: раньше запускался полный сбор (yt-dlp до 2×180 с) и ответ был не про то.
    if re.search(r"^(?:а\s+)?(?:как\s+(?:мне\s+)?(?:увелич|набра|наб[её]р|подня|подним|раскрут|получ|привле|собра|расти|выраст|работает|счита|посчита|узна)"
                 r"|что\s+такое|что\s+значит|зачем|почему\s+(?:ютуб|youtube|инстаграм|телеграм)|сколько\s+\w+\s+нужно)", low) \
            or re.search(r"\bу\s+(?!меня\b|нас\b|канал|моего\b|моей\b|нашего\b|нашей\b|phone\b)[а-яёa-z]{3,}", low) \
            or re.search(r"посоветуй|порекоменд|лучш\w+\s+(?:видео|пост\w*|публикац\w*)\s+(?:про|о|об|для|чтобы|посмотреть|на\s+тему)\b", low):
        return None
    return stats(week=bool(re.search(r"недел", low)))


if __name__ == "__main__":
    if "--snapshot" in sys.argv:      # тихий снимок (для расписания)
        report(collect())
    else:
        print(stats("--week" in sys.argv))

"""YouTube для My Shop: пакет упаковки, банк залетевших видео, #Shorts, аналитика через сутки, тренды.

«упакуй видео <путь или ссылка>»  → 10 заголовков, SEO-описание с таймкодами, теги, анонс для Telegram
                                     (memory/youtube/packs/<имя>.md; ничего не публикует)
«банк залетевших» / «outlier»       → видео ниши, набравшие ≥3× медианы своего канала (memory/youtube/outliers.jsonl)
«проверь шортсы в <папка>»          → dry-run: какие файлы YouTube посчитает Shorts (≤3 мин, вертикаль) и подпись с #Shorts
«тренды»                            → Google Trends (Узбекистан) + свежие видео ниши с быстрым ростом
Аналитика поста через сутки: track() пишет публикацию, check_posted() (фон sales.tick) через 24 ч шлёт цифры в Telegram.
Фон — только open_brain/llm_pool (не Groq).
"""
from __future__ import annotations

import json
import os
import re
import statistics
import subprocess
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory" / "youtube"
PACKS = MEM / "packs"
OUTLIERS = MEM / "outliers.jsonl"
POSTED = MEM / "posted.jsonl"
TRENDS = MEM / "trends.json"
BIN = Path.home() / ".local/bin"
YTDLP = str(BIN / "yt-dlp") if (BIN / "yt-dlp").exists() else "yt-dlp"
FFPROBE = next((str(p) for p in (BIN / "ffprobe", Path("/opt/homebrew/bin/ffprobe"), Path("/usr/local/bin/ffprobe"))
                if p.exists()), "ffprobe")
NICHE = ["iphone obzor", "telefon narxlari", "smartfon 2026", "обзор iphone", "samsung obzor uzbek", "qaysi telefonni olish"]
SHORTS_MAX = 180


def _brain(prompt: str, max_tokens: int = 2500) -> str:
    import open_brain as OB
    return OB.chat("notes", [{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0.6)[0]


def _json(text: str):
    import llm_pool as P
    return P.parse_json(text)


def _jl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


def _append(p: Path, rec: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ---------- расшифровка с таймкодами ----------
def ts(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def segments(src: str) -> tuple[str, list[dict], float]:
    """(название, [{start, text}], длительность). Ссылка YouTube → авто-субтитры yt-dlp; файл → shorts.transcribe."""
    if src.startswith("http"):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([YTDLP, src, "--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", "uz,ru,en",
                                "--sub-format", "json3", "-J", "--no-simulate", "-o", f"{d}/s"], capture_output=True, text=True, timeout=180)
            info = json.loads(r.stdout or "{}") if r.stdout.strip().startswith("{") else {}
            segs = []
            for f in sorted(Path(d).glob("s.*.json3")):
                for ev in json.loads(f.read_text()).get("events", []):
                    t = "".join(s.get("utf8", "") for s in ev.get("segs") or []).strip()
                    if t:
                        segs.append({"start": ev.get("tStartMs", 0) / 1000, "text": t})
                break
            return info.get("title", ""), segs, float(info.get("duration") or 0)
    p = Path(src).expanduser()
    import tempfile
    import shorts
    with tempfile.TemporaryDirectory() as d:
        raw = shorts.transcribe(p, Path(d)).get("segments") or []
    segs, cur = [], None
    for s in raw:                                   # склеиваем в куски ~20 с — модели проще делать главы
        if not cur or s["start"] - cur["start"] > 20:
            cur = {"start": s["start"], "text": ""}
            segs.append(cur)
        cur["text"] += " " + s.get("text", "")
    return p.stem, segs, duration(p)


def duration(p: Path) -> float:
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                           capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip() or 0)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0.0


def dims(p: Path) -> tuple[int, int]:
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:stream_tags=rotate",
                            "-of", "json", str(p)], capture_output=True, text=True, timeout=30)
        s = (json.loads(r.stdout).get("streams") or [{}])[0]
        w, h = int(s.get("width", 0)), int(s.get("height", 0))
        return (h, w) if str((s.get("tags") or {}).get("rotate", "0")) in ("90", "270", "-90") else (w, h)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0, 0


# ---------- пакет упаковки ----------
PACK_PROMPT = """Ты — упаковщик YouTube-канала обзоров телефонов «МАГАЗИН» (зрители — Узбекистан,
узбекский латиницей + русский). Видео: «{title}», длительность {dur}.
Расшифровка с таймкодами (секунды):
{segs}

Выдай ТОЛЬКО JSON:
{{"titles": [10 разных заголовков ≤70 символов: 5 на узбекском латиницей, 5 на русском; цепляющие, без кликбейт-лжи, с моделью телефона],
  "description": "SEO-описание 600-1200 символов: первые 2 строки — суть с ключевыми словами; затем блок таймкодов; затем контакты: «КОНТАКТЫ»",
  "chapters": [{{"t": секунды, "title": "короткое название главы"}}],   // первая глава t=0, 5-12 глав, только по расшифровке
  "tags": [15-25 тегов uz/ru/en],
  "telegram": "анонс для Telegram-канала 2-4 строки с эмодзи и призывом смотреть (без ссылки, её вставим)",
  "pinned_comment": "закреплённый комментарий-вопрос зрителям"}}""".replace("«МАГАЗИН»", OWN.shop_desc()).replace("«КОНТАКТЫ»", OWN.shop_line() or "контакты магазина")


def package(src: str, save: bool = True) -> dict:
    title, segs, dur = segments(src)
    text = "\n".join(f"[{int(s['start'])}] {s['text'].strip()}" for s in segs)[:12000] or "(расшифровки нет — опирайся на название)"
    d = _json(_brain(PACK_PROMPT.format(title=title, dur=ts(dur), segs=text))) or {}
    if not isinstance(d, dict):
        d = {}
    ch = sorted((c for c in d.get("chapters") or [] if isinstance(c, dict) and isinstance(c.get("t"), (int, float))),
                key=lambda c: c["t"])
    if ch and ch[0]["t"] != 0:
        ch.insert(0, {"t": 0, "title": "Kirish / Вступление"})
    ch = [c for i, c in enumerate(ch) if i == 0 or c["t"] - ch[i - 1]["t"] >= 10]      # YouTube: главы ≥10 с
    stamps = "\n".join(f"{ts(c['t'])} {c['title']}" for c in ch) if len(ch) >= 3 else ""
    desc = d.get("description") or ""
    if stamps and stamps.splitlines()[0] not in desc:
        desc = desc.rstrip() + "\n\n⏱ Таймкоды:\n" + stamps
    out = {"source": src, "title": title, "titles": (d.get("titles") or [])[:10], "description": desc, "chapters": ch,
           "tags": d.get("tags") or [], "telegram": d.get("telegram") or "", "pinned_comment": d.get("pinned_comment") or ""}
    if save:
        PACKS.mkdir(parents=True, exist_ok=True)
        f = PACKS / (re.sub(r"[^\w-]+", "_", title or "video")[:60] + ".md")
        f.write_text(render(out), encoding="utf-8")
        out["file"] = str(f)
    return out


def render(p: dict) -> str:
    return (f"# Упаковка: {p['title']}\n\n## 10 заголовков\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(p["titles"], 1)) +
            f"\n\n## Описание\n{p['description']}\n\n## Теги\n{', '.join(p['tags'])}\n\n## Анонс в Telegram\n{p['telegram']}\n\n"
            f"## Закреплённый комментарий\n{p['pinned_comment']}\n")


# ---------- банк залетевших (outliers) ----------
def outliers(ratio: float = 3.0, save: bool = True) -> list[dict]:
    snaps = sorted((ROOT / "memory" / "competitors").glob("*.json"))
    if not snaps:
        return []
    data = json.loads(snaps[-1].read_text(encoding="utf-8"))
    seen = {r["id"] for r in _jl(OUTLIERS)}
    rows = []
    for ch in data.values():
        for kind in ("video", "short"):
            vs = [v for v in ch.get("videos") or [] if v.get("kind") == kind and v.get("views")]
            if len(vs) < 4:
                continue
            med = statistics.median(v["views"] for v in vs) or 1
            for v in vs:
                if v["views"] / med >= ratio:
                    rows.append({"id": v["id"], "channel": ch.get("name"), "title": v.get("title"), "views": v["views"],
                                 "x": round(v["views"] / med, 1), "kind": kind, "t": time.strftime("%F")})
    rows.sort(key=lambda r: -r["x"])
    if save:
        for r in rows:
            if r["id"] not in seen:
                _append(OUTLIERS, r)
    return rows


def outliers_text(n: int = 10) -> str:
    rows = outliers()
    bank = _jl(OUTLIERS)
    if not rows and not bank:
        return "Пока нет данных конкурентов — competitors.py собирает раз в сутки."
    rows = rows or sorted(bank, key=lambda r: -r.get("x", 0))
    return (f"Залетевшие видео ниши (≥3× медианы канала), в банке {len(bank)}:\n" +
            "\n".join(f"• ×{r['x']} {r['channel']}: {r['title'][:70]} — {r['views']:,} просм. youtu.be/{r['id']}".replace(",", " ")
                      for r in rows[:n]))


# ---------- #Shorts ----------
def shorts_check(folder: str, dry: bool = True) -> str:
    """Dry-run: что пойдёт как Shorts. YouTube сам считает Shorts: ≤3 мин и квадрат/вертикаль; #Shorts в заголовке помогает."""
    d = Path(folder).expanduser()
    files = sorted([f for f in d.iterdir() if f.suffix.lower() in (".mp4", ".mov", ".m4v")] if d.is_dir() else [d])
    if not files:
        return f"В {d} видео нет."
    out = []
    for f in files[:40]:
        dur, (w, h) = duration(f), dims(f)
        short = 0 < dur <= SHORTS_MAX and h >= w > 0
        why = "" if short else ("длиннее 3 мин" if dur > SHORTS_MAX else "горизонтальное" if w > h else "не прочитал")
        title = f"{f.stem[:85]} #Shorts" if short else f.stem
        out.append(f"{'✅ Shorts' if short else '▶️ обычное'} {f.name} ({int(dur)} с, {w}×{h}) {why} → «{title}»")
    return ("Dry-run (ничего не загружаю):\n" if dry else "") + "\n".join(out)


def is_short(p: Path) -> bool:
    dur, (w, h) = duration(p), dims(p)
    return 0 < dur <= SHORTS_MAX and h >= w > 0


# ---------- аналитика поста через сутки ----------
def track(platform: str, pid: str, title: str = "") -> None:
    _append(POSTED, {"platform": platform, "id": pid, "title": title, "t": time.time(), "checked": False})


def stats(platform: str, pid: str) -> dict:
    if platform == "youtube":
        r = subprocess.run([YTDLP, f"https://youtu.be/{pid}", "--skip-download", "-J"], capture_output=True, text=True, timeout=120)
        j = json.loads(r.stdout or "{}") if r.stdout.strip().startswith("{") else {}
        return {"views": j.get("view_count"), "likes": j.get("like_count"), "comments": j.get("comment_count")}
    if platform == "instagram":
        import insta
        if insta.graph_ready():
            j = insta.g_call("GET", f"{pid}/insights", metric="views,reach,likes,comments,shares,saved")
            return {m["name"]: (m.get("values") or [{}])[0].get("value") for m in j.get("data", [])}
    return {}


def check_posted(now: float | None = None) -> list[str]:
    now = now or time.time()
    rows = _jl(POSTED)
    msgs = []
    for r in rows:
        if r.get("checked") or now - r["t"] < 86400:
            continue
        r["checked"] = True
        try:
            s = stats(r["platform"], r["id"])
        except Exception:  # noqa: BLE001
            s = {}
        if s:
            msgs.append(f"📊 Сутки после публикации ({r['platform']}) «{r.get('title', '')[:50]}»: " +
                        ", ".join(f"{k} {v}" for k, v in s.items() if v is not None))
    if msgs or any(r.get("checked") for r in rows):
        POSTED.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows[-500:]), encoding="utf-8")
    if msgs:
        try:
            import tg_bot
            tg_bot.push("\n".join(msgs))
        except Exception:  # noqa: BLE001
            pass
    return msgs


# ---------- тренды ----------
def google_trends(geo: str = "UZ") -> list[str]:
    import httpx
    r = httpx.get(f"https://trends.google.com/trending/rss?geo={geo}", timeout=20, headers={"User-Agent": "Mozilla/5.0"})
    return re.findall(r"<item>\s*<title>(.*?)</title>", r.text)[:20]


def niche_fresh(per: int = 8) -> list[dict]:
    rows = []
    for q in NICHE:
        r = subprocess.run([YTDLP, f"ytsearchdate{per}:{q}", "--flat-playlist", "-J"], capture_output=True, text=True, timeout=120)
        try:
            ents = json.loads(r.stdout or "{}").get("entries") or []
        except ValueError:
            continue
        for e in ents:
            if e.get("view_count"):
                rows.append({"id": e["id"], "title": e.get("title", ""), "views": e["view_count"], "channel": e.get("channel", ""), "q": q})
        time.sleep(2)
    rows.sort(key=lambda r: -r["views"])
    return rows[:15]


def trends_daily(push: bool = True) -> str:
    try:
        g = google_trends()
    except Exception:  # noqa: BLE001
        g = []
    try:
        n = niche_fresh()
    except Exception:  # noqa: BLE001
        n = []
    tech = [t for t in g if re.search(r"iphone|samsung|xiaomi|telefon|apple|android|galaxy|pixel|redmi|honor|ai|gpt", t, re.I)]
    TRENDS.parent.mkdir(parents=True, exist_ok=True)
    TRENDS.write_text(json.dumps({"t": time.strftime("%F %T"), "google": g, "niche": n}, ensure_ascii=False), encoding="utf-8")
    txt = ("📈 Тренды: Google (UZ): " + (", ".join((tech or g)[:8]) or "нет данных") +
           ("\nСвежие видео ниши: " + "; ".join(f"{r['title'][:50]} ({r['views']} просм.)" for r in n[:5]) if n else ""))
    return txt


# ---------- скачивание, воспроизведение, шортсы по ссылке ----------
DL = Path.home() / "Movies" / "Altron"


def download(url: str, audio: bool = False, dst: Path | None = None) -> Path:
    """yt-dlp: видео (лучшее ≤1080p, mp4) или аудио (m4a). Только чужие публичные ролики для личного/референса."""
    dst = dst or DL
    dst.mkdir(parents=True, exist_ok=True)
    fmt = ["-f", "bestaudio[ext=m4a]/bestaudio", "-x", "--audio-format", "m4a"] if audio else \
        ["-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b", "--merge-output-format", "mp4"]
    r = subprocess.run([YTDLP, url, *fmt, "-o", str(dst / "%(title).80s [%(id)s].%(ext)s"), "--print", "after_move:filepath",
                        "--no-playlist"], capture_output=True, text=True, timeout=1800)
    out = [ln for ln in r.stdout.splitlines() if ln.strip().startswith("/")]
    if not out:
        raise RuntimeError((r.stderr or "yt-dlp не скачал")[-200:])
    return Path(out[-1].strip())


def play(query: str) -> str:
    """«включи на ютубе X» → первый результат сразу (не страница поиска)."""
    try:   # 21.12 стенд: 60 с → 8 с; ничего не нашёл / завис — страница поиска, а не «не нашёл»
        r = subprocess.run([YTDLP, f"ytsearch1:{query}", "--flat-playlist", "--print", "id", "--print", "title"],
                           capture_output=True, text=True, timeout=8)
        ln = r.stdout.split("\n")
    except (subprocess.TimeoutExpired, OSError):
        ln = []
    if not ln or not ln[0].strip():
        from urllib.parse import quote
        import apps
        if os.environ.get("ALTRON_SELFTEST") != "1":
            apps.chrome("https://www.youtube.com/results?search_query=" + quote(query))
        return f"Сразу видео не нашёл — открыл поиск YouTube по «{query}»."
    if os.environ.get("ALTRON_SELFTEST") != "1":
        subprocess.Popen(["open", f"https://www.youtube.com/watch?v={ln[0].strip()}"])
    return f"Включаю: {ln[1].strip() if len(ln) > 1 else ln[0]}"


def shorts_from_link(url: str) -> str:
    import threading

    def work() -> None:
        try:
            f = download(url)
            import shorts
            msg = shorts.command(f"сделай шортсы из {f}") or ""
        except Exception as e:  # noqa: BLE001
            msg = f"Шортсы по ссылке не вышли: {str(e)[:150]}"
        try:
            import tg_bot
            tg_bot.push(msg)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=work, daemon=True).start()
    return "Скачиваю видео и начну нарезку шортсов — пришлю, когда будут готовы."


# ---------- 825/804/962/1257: сверка, вовлечённость, комментарии, CSV ----------
def _yt_info(pid: str) -> dict:
    r = subprocess.run([YTDLP, f"https://youtu.be/{pid}", "--skip-download", "-J"], capture_output=True, text=True, timeout=120)
    return json.loads(r.stdout or "{}") if r.stdout.strip().startswith("{") else {}


def _pack_parts(src: str) -> tuple[list[str], str]:
    """(заголовки, описание) из файла упаковки или обычного текста."""
    p = Path(src.strip()).expanduser() if len(src) < 400 and "\n" not in src else None
    txt = p.read_text(encoding="utf-8") if p and p.exists() else src
    m = re.search(r"## Описание\n(.*?)(?=\n## |\Z)", txt, re.S)
    ts = re.search(r"## 10 заголовков\n(.*?)(?=\n## |\Z)", txt, re.S)
    titles = [re.sub(r"^\d+\.\s*", "", x).strip() for x in (ts.group(1).splitlines() if ts else []) if x.strip()]
    return titles, (m.group(1) if m else txt).strip()


def reconcile(platform: str, pid: str, source_text: str) -> str:
    """Сверка опубликованного с исходником (упаковка/план): что в эфире не совпадает."""
    import difflib
    titles, desc = _pack_parts(source_text)
    if platform == "youtube":
        info = _yt_info(pid)
        if not info:
            return "yt-dlp не вернул данных по видео."
        live_t, live_d = info.get("title", ""), info.get("description", "")
    elif platform == "instagram":
        import insta
        if not insta.graph_ready():
            return insta.NEED_KEY
        live_t, live_d = "", insta.g_call("GET", pid, fields="caption").get("caption", "")
    else:
        return "Сверяю YouTube и Instagram."
    out = []
    if live_t and titles and live_t.strip() not in titles:
        out.append(f"Заголовок в эфире «{live_t}» не из пака (в паке: «{titles[0]}»).")
    a = [x.strip() for x in desc.splitlines() if x.strip()]
    b = [x.strip() for x in live_d.splitlines() if x.strip()]
    diff = [d for d in difflib.unified_diff(a, b, "источник", "в эфире", lineterm="", n=0) if not d.startswith(("---", "+++", "@@"))]
    out += diff[:20]
    return "Сверка " + platform + f" {pid}:\n" + ("\n".join(out) if out else "всё совпадает.")


def engagement_ranking(n: int = 8) -> list[dict]:
    """Залетевшие из банка, отсортированные по вовлечённости (лайки+комменты)/просмотры."""
    bank = sorted({r["id"]: r for r in _jl(OUTLIERS)}.values(), key=lambda r: -r.get("x", 0))[:12]
    rows = []
    for r in bank:
        try:
            i = _yt_info(r["id"])
        except Exception:  # noqa: BLE001
            continue
        v = i.get("view_count") or r.get("views") or 0
        if v:
            rows.append({**r, "views": v, "likes": i.get("like_count") or 0, "comments": i.get("comment_count") or 0,
                         "er": round(100 * ((i.get("like_count") or 0) + (i.get("comment_count") or 0)) / v, 2)})
    rows.sort(key=lambda r: -r["er"])
    return rows[:n]


def engagement_text() -> str:
    rows = engagement_ranking()
    if not rows:
        return "Банк залетевших пуст или yt-dlp не ответил."
    return "Вовлечённость (лайки+комменты к просмотрам):\n" + "\n".join(
        f"• {r['er']}% ×{r.get('x', '?')} {r['channel']}: {r['title'][:60]} youtu.be/{r['id']}" for r in rows)


_EMOJI_ONLY = re.compile(r"^[^\w]*$", re.U)
_QUESTION = re.compile(r"\?|qancha|narx|нарх|сколько|цена|почём|как\s|почему|где\s|bormi|есть\s+ли|qayerda|qanday|можно", re.I)


def clean_comments(src: str) -> list[dict]:
    """Плоский список веток комментариев: без спама, дублей и «только эмодзи»; вопросы первыми. Для черновиков ответов."""
    import insta
    p = Path(src).expanduser() if not src.startswith("http") else None
    if p and p.exists():
        j = json.loads(p.read_text(encoding="utf-8"))
    else:
        r = subprocess.run([YTDLP, src, "--skip-download", "--write-comments", "-J"], capture_output=True, text=True, timeout=300)
        j = json.loads(r.stdout or "{}") if r.stdout.strip().startswith("{") else {}
    com = j.get("comments") if isinstance(j, dict) else j
    com = com or []
    kids: dict[str, list[dict]] = {}
    for c in com:
        if c.get("parent") not in (None, "root"):
            kids.setdefault(c["parent"], []).append(c)
    seen, out = set(), []

    def ok(c: dict) -> bool:
        t = (c.get("text") or "").strip()
        k = re.sub(r"\W+", "", t.lower())
        if not t or _EMOJI_ONLY.match(t) or insta.SPAM.search(t) or k in seen:
            return False
        seen.add(k)
        return True
    for c in com:
        if c.get("parent") not in (None, "root") or not ok(c):
            continue
        reps = [{"author": x.get("author", ""), "text": x["text"].strip()} for x in kids.get(c.get("id"), []) if ok(x)]
        q = bool(_QUESTION.search(c["text"])) or any(_QUESTION.search(x["text"]) for x in reps)
        out.append({"id": c.get("id"), "author": c.get("author", ""), "text": c["text"].strip(), "replies": reps, "question": q,
                    "likes": c.get("like_count") or 0})
    out.sort(key=lambda r: (not r["question"], -r["likes"]))
    return out


def comments_text(src: str) -> str:
    rows = clean_comments(src)
    if not rows:
        return "Чистых комментариев не осталось."
    qs = [r for r in rows if r["question"]]
    return f"Осталось веток: {len(rows)}, вопросов: {len(qs)}.\n" + "\n".join(
        f"{'❓' if r['question'] else '•'} {r['author']}: {r['text'][:100]}" + (f" (+{len(r['replies'])} отв.)" if r["replies"] else "")
        for r in rows[:15])


def export_stats_csv() -> Path:
    import csv
    cols = ["source", "platform", "id", "title", "views", "likes", "comments", "reach", "saved", "shares", "x"]
    rows = [{"source": "posted", **{k: r.get(k, "") for k in ("platform", "id", "title")}} for r in _jl(POSTED)]
    rows += [{"source": "outlier", "platform": "youtube", **{k: r.get(k, "") for k in ("id", "title", "views", "x")}} for r in _jl(OUTLIERS)]
    try:
        import insta
        if insta.graph_ready():
            for m in insta.insights(25):
                rows.append({"source": "insta", "platform": "instagram", "id": m.get("id"), "title": (m.get("caption") or "")[:80],
                             "views": m.get("views", ""), "likes": m.get("like_count", ""), "comments": m.get("comments_count", ""),
                             "reach": m.get("reach", ""), "saved": m.get("saved", ""), "shares": m.get("shares", "")})
    except Exception:  # noqa: BLE001
        pass
    snaps = sorted((ROOT / "memory" / "social").glob("*.json"))
    if snaps:
        for plat, d in (json.loads(snaps[-1].read_text(encoding="utf-8")) or {}).items():
            if isinstance(d, dict):
                for v in d.get("videos") or []:
                    rows.append({"source": "snapshot", "platform": plat, "id": v.get("id"), "title": v.get("title", ""), "views": v.get("views", "")})
    out = ROOT / "reports" / "stats"
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"{time.strftime('%F')}.csv"
    with f.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return f


# ---------- голос / чат ----------
HINT = re.compile(r"скача\w*\s+(видео|аудио|музык|звук|с\s+ютуб|ролик)|скачай\s+https?|включи\s+на\s+(ютуб|youtube)|"
                  r"(шортс|shorts)\w*\s+(из|с|по)\s+(ссылк|https?)|упаку\w*|упаковк|заголовк\w*\s+для|залетевш|outlier|аутлайер|шортс\w*\s+в\s|провер\w*\s+шортс|тренд|"
                  r"аналитик\w*\s+пост|вовлечённост|вовлеченност|сверь\s+опубликован|почисти\s+комментар|выгрузи\s+статистик", re.I)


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
    if re.search(r"рейтинг\s+вовлеч|вовлечённост|вовлеченност", low):
        return engagement_text()
    if re.search(r"выгрузи\s+статистик", low):
        return f"Выгрузил: {export_stats_csv()}"
    if re.search(r"почисти\s+комментар", low):
        m = re.search(r"(https?://\S+|~?/\S+)", text)
        return comments_text(m.group(1)) if m else "Скажите: «почисти комментарии <ссылка на видео или файл .info.json>»."
    if m := re.search(r"сверь\s+опубликован\w*\s+(youtube|ютуб|instagram|инстаграм)\s+(\S+)\s+с\s+(.+)", text, re.I | re.S):
        pl = "instagram" if m.group(1).lower().startswith(("insta", "инста")) else "youtube"
        pid = re.sub(r".*(?:v=|youtu\.be/)", "", m.group(2))[:20]
        return reconcile(pl, pid, m.group(3).strip())
    src = re.search(r"(https?://\S+|~?/[^\s«»]+)", text)
    if re.search(r"включи\s+на\s+(ютуб|youtube)", low):
        return play(re.sub(r".*?включи\s+на\s+(ютубе?|youtube)\s*", "", low))
    if src and src.group(1).startswith("http") and re.search(r"шортс|shorts", low) and re.search(r"\b(из|с|по)\b", low):
        return shorts_from_link(src.group(1))
    if src and src.group(1).startswith("http") and re.search(r"скача", low):
        audio = bool(re.search(r"аудио|музык|звук|mp3|m4a", low))
        try:
            f = download(src.group(1), audio)
            return f"Скачал: {f}"
        except Exception as e:  # noqa: BLE001
            return f"Не скачалось: {str(e)[:150]}"
    if re.search(r"упаку|упаковк|заголовк", low):
        if not src:
            return "Скажите, что упаковать: «упакуй видео ~/Movies/obzor.mp4» или ссылку на YouTube."
        try:
            p = package(src.group(1))
        except Exception as e:  # noqa: BLE001
            return f"Не смог упаковать: {str(e)[:150]}"
        return "\n".join(f"{i}. {t}" for i, t in enumerate(p["titles"][:10], 1)) + \
            f"\n\nОписание, теги, таймкоды и анонс в Telegram: {p.get('file')}"
    if re.search(r"залетевш|outlier|аутлайер", low):
        return outliers_text()
    if re.search(r"шортс", low) and src:
        return shorts_check(src.group(1))
    if "тренд" in low:
        return trends_daily()
    if "аналитик" in low:
        rows = _jl(POSTED)[-5:]
        return "\n".join(f"{r['platform']} {r.get('title', '')[:50]} — {'проверено' if r.get('checked') else 'ждёт суток'}"
                         for r in rows) or "Отслеживаемых публикаций нет."
    return None


def selftest() -> bool:
    import tempfile
    g = globals()
    saved = {k: g[k] for k in ("MEM", "PACKS", "OUTLIERS", "POSTED", "TRENDS", "_brain", "segments", "stats", "ROOT", "_yt_info")}
    tmp = Path(tempfile.mkdtemp())
    try:
        (tmp / "memory" / "competitors").mkdir(parents=True)
        vids = [{"id": f"v{i}", "title": f"t{i}", "views": 1000, "kind": "video"} for i in range(5)] + \
               [{"id": "hit", "title": "iPhone hit", "views": 9000, "kind": "video"}]
        (tmp / "memory" / "competitors" / "2026-01-01.json").write_text(json.dumps({"C": {"name": "X", "videos": vids}}))
        g.update(ROOT=tmp, MEM=tmp, PACKS=tmp / "p", OUTLIERS=tmp / "o.jsonl", POSTED=tmp / "po.jsonl", TRENDS=tmp / "t.json",
                 segments=lambda s: ("iPhone 17 obzor", [{"start": 0, "text": "salom"}, {"start": 65, "text": "kamera"},
                                                         {"start": 300, "text": "narx"}], 420.0),
                 _brain=lambda p, max_tokens=2500: json.dumps({"titles": [f"T{i}" for i in range(10)], "description": "Desc",
                                                               "chapters": [{"t": 65, "title": "Kamera"}, {"t": 300, "title": "Narx"}],
                                                               "tags": ["iphone"], "telegram": "🔥 Yangi video", "pinned_comment": "?"}),
                 stats=lambda pl, pid: {"views": 1234})
        import tg_bot
        saved_push = tg_bot.push
        tg_bot.push = lambda *a, **k: True                                   # в тесте ничего не шлём хозяину
        ok = []
        p = package("x.mp4")
        ok.append(len(p["titles"]) == 10 and "0:00 Kirish" in p["description"] and "1:05 Kamera" in p["description"]
                  and Path(p["file"]).exists())
        o = outliers()
        ok.append(len(o) == 1 and o[0]["id"] == "hit" and o[0]["x"] == 9.0 and len(_jl(OUTLIERS)) == 1)
        outliers()
        ok.append(len(_jl(OUTLIERS)) == 1)                                     # без дублей
        track("youtube", "abc", "Test")
        ok.append(check_posted() == [] and len(check_posted(time.time() + 90000)) == 1 and check_posted(time.time() + 99000) == [])
        ok.append(ts(65) == "1:05" and ts(3725) == "1:02:05")
        # сверка, вовлечённость, комментарии, CSV
        g["_yt_info"] = lambda pid: {"title": "Другое", "description": "Строка 1\nстарая", "view_count": 1000, "like_count": 50, "comment_count": 10}
        rc = reconcile("youtube", "abc", "## 10 заголовков\n1. Мой заголовок\n\n## Описание\nСтрока 1\nновая\n\n## Теги\nx")
        ok.append("не из пака" in rc and "-новая" in rc and "+старая" in rc)
        ok.append("совпадает" in reconcile("youtube", "abc", "## Описание\nСтрока 1\nстарая\n"))
        eng = engagement_ranking()
        ok.append(len(eng) == 1 and eng[0]["er"] == 6.0 and "6.0%" in engagement_text())
        cj = tmp / "c.info.json"
        cj.write_text(json.dumps({"comments": [
            {"id": "1", "parent": "root", "text": "Narxi qancha?", "author": "a", "like_count": 1},
            {"id": "2", "parent": "1", "text": "500$", "author": "b"},
            {"id": "3", "parent": "root", "text": "😍😍", "author": "c"},
            {"id": "4", "parent": "root", "text": "Zo'r video", "author": "d"},
            {"id": "5", "parent": "root", "text": "zo'r  video!", "author": "e"},
            {"id": "6", "parent": "root", "text": "Подпишись t.me/spam", "author": "f"}]}))
        cc = clean_comments(str(cj))
        ok.append([c["id"] for c in cc] == ["1", "4"] and cc[0]["question"] and len(cc[0]["replies"]) == 1)
        f = export_stats_csv()
        ok.append(f.exists() and "outlier" in f.read_text(encoding="utf-8") and "posted" in f.read_text(encoding="utf-8"))
        ok.append("Выгрузил" in (handle("выгрузи статистику постов в csv", "выгрузи статистику постов в csv", {}) or ""))
        return all(ok)
    finally:
        g.update(saved)
        try:
            tg_bot.push = saved_push
        except NameError:
            pass


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    if len(sys.argv) > 2 and sys.argv[1] == "pack":
        print(render(package(sys.argv[2])))
    elif len(sys.argv) > 1 and sys.argv[1] == "trends":
        print(trends_daily())
    else:
        print("OK" if selftest() else "FAIL")

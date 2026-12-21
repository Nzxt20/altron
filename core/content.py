"""Контент-фабрика My Shop: идеи, сценарии, подписи, нарезка, контент-план, пост в канал, реклама, субтитры.

Всё, что публикует или тратит деньги, идёт через state["pending"] и ждёт «да» хозяина.
Фон — только open_brain (не Groq напрямую).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory" / "content"
STYLES = MEM / "styles"
YT_MEM = ROOT / "memory" / "youtube"
KEYS = Path(str(OWN.api_dir()))
PLAYBOOKS = ROOT / "config" / "playbooks.yaml"
SUBS_DIR = ROOT / "videos" / "subs"
BIN = Path.home() / ".local/bin"
YTDLP = str(BIN / "yt-dlp") if (BIN / "yt-dlp").exists() else "yt-dlp"
CHANNEL = OWN.shop("youtube")
TG_CHANNEL = OWN.shop("tg_channel")
SHOP = OWN.shop_line() or "мой магазин"
NEED_POSTIZ = f"Готово, нужен ключ: Postiz (X, LinkedIn, Facebook, Reddit, Threads) в {OWN.api_dir()}/Postiz/api_key.txt."
NEED_META = (f"Готово, нужен ключ: MetaAds — токен в {OWN.api_dir()}/MetaAds/token.txt "
             "и номер рекламного кабинета в ad_account_id.txt.")
FORMATS = ("long", "short", "reels", "post")


# ---------- helpers ----------
def _brain(prompt: str, max_tokens: int = 2500) -> str:
    import open_brain as OB
    return OB.chat("notes", [{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0.7)[0]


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


def _jload(p: Path, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def _jsave(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _key(*p: str) -> str:
    try:
        f = KEYS.joinpath(*p)
        return f.read_text().strip() if f.exists() else ""
    except OSError:
        return ""


def _ask(state: dict, what: str, fn, question: str) -> str:
    state["pending"] = (what, fn, time.time(), "content:" + what.lower()[:100], "high")
    return f"{question}\nСкажите «да» или «нет»."


# ---------- анти-слоп ----------
SLOP = [
    r"в\s+современном\s+мире[,\s]*", r"в\s+наше\s+время[,\s]*", r"давайте\s+разберёмся[,.!:\s]*", r"давайте\s+разберемся[,.!:\s]*",
    r"чем\s+могу\s+помочь\??", r"не\s+секрет,?\s+что\s+", r"стоит\s+отметить,?\s+что\s+", r"важно\s+понимать,?\s+что\s+",
    r"в\s+заключение[,\s]*", r"подводя\s+итог[,\s]*", r"без\s+лишних\s+слов[,.\s]*", r"let'?s\s+dive\s+in[,.!\s]*",
    r"в\s+этом\s+видео\s+мы\s+(?:поговорим|узнаем|разберём)\s+", r"zamonaviy\s+dunyoda\s*,?\s*",
]
NOT_JUST = re.compile(r"не\s+просто\s+([^,.;—]{2,40}?),?\s*(?:—\s*)?а\s+", re.I)


def deslop(text: str) -> str:
    t = str(text or "")
    for p in SLOP:
        t = re.sub(p, "", t, flags=re.I)
    t = NOT_JUST.sub(lambda m: m.group(1).strip().capitalize() + ". ", t)
    # тире-излишества: « — » → запятая/точка, оставляем не больше одного на текст
    n = [0]

    def dash(m):
        n[0] += 1
        return " — " if n[0] == 1 else ", "
    t = re.sub(r"\s+[—–]\s+", dash, t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    t = re.sub(r"(^|[.!?]\s+)([a-zа-яё])", lambda m: m.group(1) + m.group(2).upper(), t.strip())
    return t.strip()


# ---------- свои заголовки / субтитры ----------
def own_titles(force: bool = False) -> list[str]:
    f = MEM / "own_titles.json"
    d = _jload(f, {})
    if not force and d.get("titles") and time.time() - d.get("t", 0) < 86400:
        return d["titles"]
    titles: list[str] = []
    try:
        r = subprocess.run([YTDLP, "--flat-playlist", "--print", "%(title)s", CHANNEL], capture_output=True, text=True, timeout=120)
        titles = [x.strip() for x in r.stdout.splitlines() if x.strip()]
    except Exception:  # noqa: BLE001
        pass
    if titles:
        _jsave(f, {"t": time.time(), "titles": titles})
        return titles
    return d.get("titles", [])


def _subs_text(url: str, timed: bool = False) -> list[dict]:
    """Авто-субтитры YouTube → [{start, end, text}]. Пусто при ошибке."""
    import tempfile
    segs: list[dict] = []
    try:
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([YTDLP, url, "--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", "uz,ru,en",
                            "--sub-format", "json3", "-o", f"{d}/s"], capture_output=True, text=True, timeout=180)
            for f in sorted(Path(d).glob("s.*.json3")):
                for ev in json.loads(f.read_text()).get("events", []):
                    t = "".join(s.get("utf8", "") for s in ev.get("segs") or []).strip()
                    if t:
                        st = ev.get("tStartMs", 0) / 1000
                        segs.append({"start": st, "end": st + ev.get("dDurationMs", 0) / 1000, "text": t})
                if segs:
                    break
    except Exception:  # noqa: BLE001
        return []
    return segs


def style_card(force: bool = False) -> str:
    f = MEM / "style.md"
    if f.exists() and not force:
        return f.read_text(encoding="utf-8")
    try:
        r = subprocess.run([YTDLP, "--flat-playlist", "--playlist-end", "3", "--print", "%(id)s", CHANNEL],
                           capture_output=True, text=True, timeout=90)
        ids = [x.strip() for x in r.stdout.split() if x.strip()]
    except Exception:  # noqa: BLE001
        return ""
    sample = ""
    for i in ids[:3]:
        sample += " ".join(s["text"] for s in _subs_text(f"https://www.youtube.com/watch?v={i}"))[:3500] + "\n---\n"
    if len(sample) < 200:
        return ""
    try:
        card = _brain(f"Вот расшифровки видео автора ({OWN.name()}, магазин телефонов). Опиши его стиль речи для сценариста: "
                      "лексика, длина фраз, обращения к зрителю, любимые слова, юмор, как начинает и заканчивает, на каком языке. "
                      "10-15 коротких пунктов, без воды.\n\n" + sample, 900)
    except Exception:  # noqa: BLE001
        return ""
    MEM.mkdir(parents=True, exist_ok=True)
    f.write_text(card, encoding="utf-8")
    return card


# ---------- 1. идеи ----------
def ideas(n: int = 10) -> list[dict]:
    own = own_titles()
    outl = _jl(YT_MEM / "outliers.jsonl")[-25:]
    tr = _jload(YT_MEM / "trends.json", {})
    soc = _jload(YT_MEM / "social_trends.json", {})
    prompt = (f"Ты продюсер канала магазина телефонов {SHOP}. Аудитория: {(OWN.city() + ', ') if OWN.city() else ''}языки: {OWN.audience_langs()}.\n"
              f"Придумай {n} идей видео/постов. Свои уже вышедшие (не повторять): {json.dumps(own[:60], ensure_ascii=False)}\n"
              f"Залетевшие у ниши: {json.dumps([o.get('title') for o in outl], ensure_ascii=False)}\n"
              f"Тренды: {json.dumps(tr.get('google', [])[:10] + tr.get('niche', [])[:10], ensure_ascii=False)}\n"
              + (f"Тренды соцсетей (X, TikTok, Reddit, HN): {json.dumps([v for k, l in soc.items() if isinstance(l, list) for v in l[:5]], ensure_ascii=False)[:900]}\n" if soc else "") +
              'Ответ только JSON-массив: [{"title":"","hook":"первая фраза до 2 секунд","why":"почему зайдёт","format":"long|short|reels|post"}]')
    items = _json(_brain(prompt, 2500))
    if isinstance(items, dict):
        items = items.get("ideas") or []
    low = {t.lower() for t in own}
    out = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or not it.get("title") or str(it["title"]).lower() in low:
            continue
        fm = str(it.get("format", "short")).lower()
        out.append({"title": str(it["title"]), "hook": str(it.get("hook", "")), "why": str(it.get("why", "")),
                    "format": fm if fm in FORMATS else "short"})
    for it in out:
        _append(MEM / "ideas.jsonl", {**it, "t": time.strftime("%Y-%m-%d")})
    return out[:n]


def ideas_text(n: int = 10) -> str:
    try:
        its = ideas(n)
    except Exception as e:  # noqa: BLE001
        return f"Идеи не вышли: {str(e)[:120]}"
    if not its:
        return "Идей не получилось, попробуйте ещё раз."
    return "Идеи:\n" + "\n".join(f"{i}. [{x['format']}] {x['title']}\n   хук: {x['hook']}" for i, x in enumerate(its, 1))


# ---------- 2. план видео / сценарий ----------
def outline(topic: str) -> str:
    return deslop(_brain(f"План видео для {SHOP} про «{topic}»: хук, 5-7 блоков с тезисами, CTA. Кратко, по-русски, "
                         "разговорный тон, без штампов.", 1200))


def script(topic: str, kind: str = "short", style_from_own: bool = True, ref_url: str = "", persona: bool = False, author: str = "") -> str:
    style = style_card() if style_from_own else ""
    if persona:
        try:
            import studio
            style = (studio.persona_prompt() + "\n" + style).strip()
        except Exception:  # noqa: BLE001
            pass
    if author:
        af = STYLES / f"{author.strip().lower()}.md"
        if af.exists():
            style += "\nСтиль автора «" + author + "» (только структура и тон, не копировать фразы):\n" + af.read_text(encoding="utf-8")[:2500]
    ref = ""
    if ref_url:
        segs = _subs_text(ref_url)
        if segs:
            ref = ("\nСТРУКТУРА референса (только ритм и порядок блоков, текст не копировать):\n"
                   + "\n".join(f"{int(s['start'])}с: {s['text'][:90]}" for s in segs[::max(1, len(segs) // 25)][:30]))
    length = "до 45 секунд, 90-120 слов" if kind == "short" else "7-10 минут, с таймкодами блоков"
    prompt = (f"Напиши сценарий видео про «{topic}» для {SHOP}. Формат: {kind}, {length}.\n"
              "Правила: хук в первые 2 секунды (интрига или цифра), каждые 20-30 секунд новый поворот (retention beat), "
              "в конце CTA в магазин (адрес/телефон). Разговорный язык, короткие фразы. Помечай [ВИЗУАЛ: ...]. "
              "Без «в современном мире», «давайте разберёмся», «не просто, а».\n"
              + (f"Стиль автора:\n{style}\n" if style else "") + ref)
    return deslop(_brain(prompt, 3000 if kind == "long" else 1500))


# ---------- 2b. библиотека стилей авторов ----------
def style_learn(author: str, url: str) -> str:
    """Структура и тон автора по субтитрам видео/канала. Тексты не сохраняются, только выжимка."""
    ids = [url]
    if re.search(r"youtube\.com/(@|channel/|c/|user/)", url) and "watch" not in url:
        r = subprocess.run([YTDLP, "--flat-playlist", "--playlist-end", "3", "--print", "%(id)s", url.rstrip("/") + "/videos"],
                           capture_output=True, text=True, timeout=90)
        ids = [f"https://www.youtube.com/watch?v={i}" for i in r.stdout.split() if i.strip()]
    sample = ""
    for u in ids[:3]:
        sample += " ".join(f"[{int(x['start'])}с] {x['text']}" for x in _subs_text(u))[:3500] + "\n---\n"
    if len(sample) < 150:
        return "Субтитров не нашёл, стиль не записал."
    card = _brain("По расшифровкам опиши СТРУКТУРУ и ТОН автора для сценариста: как открывает видео, порядок блоков, длина фраз, обращения, юмор, "
                  "ритм, как заканчивает. 10-12 пунктов. Не цитируй фразы дословно.\n\n" + sample, 900)
    STYLES.mkdir(parents=True, exist_ok=True)
    (STYLES / f"{author.strip().lower()}.md").write_text(card, encoding="utf-8")
    return f"Записал стиль «{author}» ({__import__('ru_plural').pl(len(card), 'знак', 'знака', 'знаков')}). Скажите «сценарий про … в стиле {author}»."


def when_from(text: str) -> tuple[float | None, str]:
    """«запланируй на завтра 18:00 …» → (epoch, остаток текста). Без времени — 10:00."""
    m = re.search(r"запланируй\w*\s+на\s+((?:сегодня|послезавтра|завтра|\d{1,2}[./]\d{1,2}|20\d\d-\d\d-\d\d)(?:\s+(?:в\s+)?\d{1,2}:\d{2})?)", text, re.I)
    if not m:
        return None, text
    d, _ = _date_in(m.group(1))
    tm = re.search(r"\b(\d{1,2}):(\d{2})\b", m.group(1))
    tail = text[m.end():]
    if not tm:   # 21.12 hunt-b: «запланируй на завтра пост в 18:00» — время после слов (до «: текст»), а не 10:00
        tm = re.search(r"(?:^|\s)в\s+(\d{1,2}):(\d{2})\b", re.split(r":\s", tail, maxsplit=1)[0])
        if tm:
            tail = tail[:tm.start()] + tail[tm.end():]
    hh, mm = (int(tm.group(1)), int(tm.group(2))) if tm else (10, 0)
    try:
        ts = time.mktime(time.strptime(f"{d} {hh:02d}:{mm:02d}", "%Y-%m-%d %H:%M"))
    except ValueError:
        return None, text
    return ts, (text[:m.start()] + tail).strip(" :,-")


# ---------- 3. подписи ----------
PLATFORMS = ("instagram", "tiktok", "youtube_shorts", "telegram", "x_threads")


def captions(topic_or_text: str) -> dict:
    prompt = (f"Для {SHOP} подготовь подписи под материал: «{topic_or_text[:2500]}».\n"
              "Верни JSON-объект с ключами: instagram (первая строка = SEO-ключевые слова, затем текст и 8-12 хэштегов, CTA " + OWN.contact() + "), "
              "tiktok (коротко + 4 хэштега), youtube_shorts (title до 70 символов + description, #Shorts), "
              "telegram (два текста: uz латиницей и ru, через строку ---), x_threads (до 280 символов). "
              "Без штампов и лишних тире.")
    d = _json(_brain(prompt, 2200))
    d = d if isinstance(d, dict) else {}
    out = {}
    for k in PLATFORMS:
        v = d.get(k)
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else "\n".join(map(str, v))
        out[k] = deslop(str(v or ""))
    return out


def captions_text(topic: str) -> str:
    try:
        c = captions(topic)
    except Exception as e:  # noqa: BLE001
        return f"Подписи не вышли: {str(e)[:120]}"
    names = {"instagram": "Instagram", "tiktok": "TikTok", "youtube_shorts": "YouTube Shorts", "telegram": "Telegram (uz+ru)",
             "x_threads": "X / Threads"}
    return "\n\n".join(f"== {names[k]} ==\n{v}" for k, v in c.items())


# ---------- 4. нарезка ----------
def repurpose(src: str) -> str:
    p = Path(src.strip()) if len(src) < 300 and "\n" not in src else None
    text = p.read_text(encoding="utf-8", errors="ignore") if p and p.exists() else src
    out = _brain(f"Из длинного материала сделай набор форматов для {OWN.shop('name', 'мой магазин')}:\n"
                 "1) 3-5 хуков для Shorts (с таймкодами, если они есть в тексте: от-до и первая фраза)\n"
                 "2) карусель Instagram 5-8 слайдов (текст каждого, до 20 слов)\n3) пост в Telegram (ru + uz)\n4) подпись Instagram с хэштегами.\n"
                 "Без штампов.\n\nМАТЕРИАЛ:\n" + text[:12000], 2500)
    out = deslop(out)
    MEM.mkdir(parents=True, exist_ok=True)
    f = MEM / f"repurpose-{time.strftime('%Y%m%d-%H%M%S')}.md"
    f.write_text(out, encoding="utf-8")
    return out + f"\n\n(сохранил: {f})"


# ---------- 5. контент-план ----------
def _plan() -> list[dict]:
    return _jload(MEM / "plan.json", [])


def _save_plan(p: list[dict]) -> None:
    _jsave(MEM / "plan.json", p)


def _date_in(text: str) -> tuple[str, str]:
    """(дата ГГГГ-ММ-ДД, текст без даты). По умолчанию завтра."""
    t = text.strip()
    base = time.time()
    m = re.search(r"\b(20\d\d-\d\d-\d\d)\b", t)
    if m:
        return m.group(1), t.replace(m.group(0), "").strip(" ,:-")
    m = re.search(r"\b(\d{1,2})[./](\d{1,2})\b", t)
    if m:   # 21.12 bug-hunt: «15.01» в декабре давало прошлый январь; «31.02» — несуществующую дату
        import datetime as _dt
        today = _dt.date.today()
        try:
            d = _dt.date(today.year, int(m.group(2)), int(m.group(1)))
        except ValueError:
            d = None
        if d:
            if d < today:
                try:
                    d = d.replace(year=today.year + 1)
                except ValueError:
                    d = None
        if d:
            return d.isoformat(), t.replace(m.group(0), "").strip(" ,:-")
    for w, off in (("сегодня", 0), ("послезавтра", 2), ("завтра", 1)):
        if re.search(w, t, re.I):
            return time.strftime("%Y-%m-%d", time.localtime(base + 86400 * off)), re.sub(w, "", t, flags=re.I).strip(" ,:-")
    return time.strftime("%Y-%m-%d", time.localtime(base + 86400)), t


def plan_add(text: str, date: str = "", platform: str = "", status: str = "idea", file: str = "") -> dict:
    d, title = (date, text) if date else _date_in(text)
    if not platform:
        pm = re.search(r"\b(instagram|инста\w*|tiktok|тикток|youtube|ютуб|telegram|телеграм\w*|shorts|шортс\w*|reels)\b", title, re.I)
        platform = pm.group(1).lower() if pm else "any"
    item = {"id": uuid.uuid4().hex[:6], "date": d, "platform": platform, "title": title.strip() or text, "status": status}
    if file:
        item["file"] = file
    try:
        import studio
        c = studio.classify(item["title"])
        item["rubric"], item["tags"] = c["rubric"], c["tags"]
    except Exception:  # noqa: BLE001
        pass
    p = _plan()
    p.append(item)
    _save_plan(p)
    return item


def plan_week() -> list[dict]:
    its = ideas(10) if not _jl(MEM / "ideas.jsonl") else [x for x in _jl(MEM / "ideas.jsonl")[-14:]]
    today = time.strftime("%Y-%m-%d")
    prompt = (f"Составь контент-план на 7 дней начиная с {today} для {SHOP}. Смешай форматы (long, short, reels, post). "
              f"Бери из идей: {json.dumps([i['title'] + ' [' + i.get('format', '') + ']' for i in its], ensure_ascii=False)}. "
              'JSON-массив: [{"date":"ГГГГ-ММ-ДД","platform":"youtube|instagram|tiktok|telegram","title":""}]. Не больше 1-2 пунктов в день.')
    arr = _json(_brain(prompt, 1800))
    out = []
    for it in arr if isinstance(arr, list) else []:
        if isinstance(it, dict) and it.get("title") and re.fullmatch(r"\d{4}-\d\d-\d\d", str(it.get("date", ""))):
            out.append(plan_add(str(it["title"]), date=str(it["date"]), platform=str(it.get("platform", "any"))))
    return out


def plan_text(days: int = 7) -> str:
    today = time.strftime("%Y-%m-%d")
    end = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400 * days))
    items = sorted((x for x in _plan() if today <= x["date"] <= end or (x["date"] < today and x["status"] != "posted")),
                   key=lambda x: x["date"])
    if not items:
        return "Контент-план пуст. Скажите «контент-план на неделю» или «добавь в контент-план …»."
    return "Контент-план:\n" + "\n".join(
        f"{x['date']} · {x['platform']} · {x['title']} [{x['status']}]" + (" (просрочено)" if x["date"] < today and x["status"] != "posted" else "")
        for x in items)


def plan_check() -> dict:
    today = time.strftime("%Y-%m-%d")
    p = _plan()
    return {"due": [x for x in p if x["date"] == today and x["status"] != "posted"],
            "overdue": [x for x in p if x["date"] < today and x["status"] != "posted"]}


def daily() -> bool:
    """Фоновый тик: раз в сутки шлёт в Telegram, что по плану на сегодня. True — отправили."""
    stamp = MEM / "daily_stamp"
    today = time.strftime("%Y-%m-%d")
    try:
        if stamp.read_text().strip() == today:
            return False
    except OSError:
        pass
    c = plan_check()
    MEM.mkdir(parents=True, exist_ok=True)
    stamp.write_text(today)
    if not c["due"] and not c["overdue"]:
        return False
    lines = ["Контент на сегодня:"] + [f"- {x['platform']}: {x['title']} [{x['status']}]" for x in c["due"]]
    if c["overdue"]:
        lines += ["Просрочено:"] + [f"- {x['date']} {x['platform']}: {x['title']}" for x in c["overdue"][:8]]
    import tg_bot
    return bool(tg_bot.push("\n".join(lines)))


# ---------- 6. пост в Telegram-канал ----------
def channel_post(text: str) -> str:
    import tg_bot
    import security as S
    ok, why = S.limits.allow("post")
    if not ok:
        return why
    try:
        r = tg_bot.api("sendMessage", {"chat_id": TG_CHANNEL, "text": text})
    except Exception as e:  # noqa: BLE001
        r = {"ok": False, "description": str(e)}
    if isinstance(r, dict) and r.get("ok") is False:
        d = str(r.get("description", ""))
        if re.search(r"chat not found|forbidden|not enough rights|administrator|kicked", d, re.I):
            return f"Не вышло: добавьте бота админом канала {TG_CHANNEL} с правом публикации. ({d[:100]})"
        return f"Не опубликовалось: {d[:160]}"
    S.undo.record(f"пост в {TG_CHANNEL}: {text[:60]}", kind="send", data={"chat": TG_CHANNEL})
    return f"Опубликовал в {TG_CHANNEL}."


def channel_post_prepare(text_or_topic: str, state: dict) -> str:
    t = text_or_topic.strip()
    if len(t) < 120:   # тема, а не готовый текст
        try:
            t = deslop(_brain(f"Пост для Telegram-канала {SHOP}. Тема: «{t}». Два блока: русский и узбекский (латиница), "
                              "через строку ---. До 600 знаков на язык, один эмодзи максимум, CTA в конце. Без штампов.", 900))
        except Exception as e:  # noqa: BLE001
            return f"Пост не вышел: {str(e)[:120]}"
    return _ask(state, f"опубликовать в канал {TG_CHANNEL}", lambda: channel_post(t),
                f"Черновик:\n\n{t}\n\nОпубликовать в канал {TG_CHANNEL}?")


# ---------- 7. другие соцсети ----------
NETS = {"твиттер": "x", "твитер": "x", "twitter": "x", "x": "x", "линкедин": "linkedin", "linkedin": "linkedin",
        "фейсбук": "facebook", "facebook": "facebook", "реддит": "reddit", "reddit": "reddit", "threads": "threads", "тредс": "threads"}


def crosspost_text(text: str, nets: list[str] | tuple[str, ...], state: dict | None = None, when: float | None = None) -> str:
    import insta
    if not insta.postiz_ready():
        return NEED_POSTIZ
    nets = tuple(dict.fromkeys(NETS.get(n.lower(), n.lower()) for n in nets)) or ("x",)

    def go() -> str:
        import security as S
        ok, why = S.limits.allow("post")
        if not ok:
            return why
        try:
            integ = [i for i in insta.pz("GET", "integrations")
                     if any(n in (i.get("identifier") or i.get("providerIdentifier") or "") for n in nets)]
            if not integ:
                return "В Postiz не подключены каналы: " + ", ".join(nets) + ". Подключите в веб-панели Postiz."
            body = {"type": "schedule" if when else "now", "shortLink": False, "tags": [],
                    "date": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(when or time.time())),
                    "posts": [{"integration": {"id": i["id"]}, "settings": {"__type": i.get("identifier") or i.get("providerIdentifier")},
                               "value": [{"content": text, "image": []}]} for i in integ]}
            insta.pz("POST", "posts", json=body)
            S.undo.record(f"текст в {', '.join(nets)}: {text[:50]}", kind="send")
            if when:
                plan_add(text[:80], date=time.strftime("%Y-%m-%d", time.localtime(when)), platform=",".join(nets), status="scheduled")
                return f"Запланировал на {time.strftime('%d.%m %H:%M', time.localtime(when))}: " + ", ".join(i.get("name") or i.get("identifier", "?") for i in integ)
            return "Отправил в Postiz: " + ", ".join(i.get("name") or i.get("identifier", "?") for i in integ)
        except Exception as e:  # noqa: BLE001
            return f"Не опубликовалось: {str(e)[:200]}"
    if state is None:
        return go()
    at = f" (запланировано на {time.strftime('%d.%m %H:%M', time.localtime(when))})" if when else ""
    return _ask(state, "текст в " + ", ".join(nets) + at, go, f"{'Запланировать' if when else 'Опубликовать'} в {', '.join(nets)}{at}:\n\n{text[:500]}\n")


# ---------- 8. реклама ----------
def ad_creatives(product: str, budget: str = "") -> dict:
    prompt = (f"Реклама для {SHOP}: «{product}». Бюджет: {budget or 'не указан'}.\n"
              'Верни JSON: {"variants":[5 штук {"headline":"","text_uz":"","text_ru":"","cta":"","image_idea":"","audience":"город, 18-45, интересы..."}],'
              '"strategy":"простая стратегия: цель, бюджет по дням, что тестировать, когда выключать"}. Без штампов, честно, без выдуманных цен и скидок.')
    d = _json(_brain(prompt, 2800))
    d = d if isinstance(d, dict) else {}
    d["variants"] = [{k: deslop(str(v)) for k, v in x.items()} for x in (d.get("variants") or []) if isinstance(x, dict)][:5]
    d["strategy"] = deslop(str(d.get("strategy", "")))
    return d


def ad_text(product: str, budget: str = "") -> str:
    try:
        d = ad_creatives(product, budget)
    except Exception as e:  # noqa: BLE001
        return f"Креативы не вышли: {str(e)[:120]}"
    out = []
    for i, v in enumerate(d["variants"], 1):
        out.append(f"{i}. {v.get('headline', '')}\n   RU: {v.get('text_ru', '')}\n   UZ: {v.get('text_uz', '')}\n"
                   f"   CTA: {v.get('cta', '')} · картинка: {v.get('image_idea', '')}\n   аудитория: {v.get('audience', '')}")
    return "\n".join(out) + "\n\nСтратегия: " + d["strategy"]


def ads_launch(name: str, text: str = "", daily_budget: float = 5.0, state: dict | None = None) -> str:
    tok, acc = _key("MetaAds", "token.txt"), _key("MetaAds", "ad_account_id.txt")
    if not (tok and acc):
        return NEED_META
    acc = acc if acc.startswith("act_") else "act_" + acc

    def go() -> str:
        import httpx
        r = httpx.post(f"https://graph.facebook.com/v21.0/{acc}/campaigns", timeout=60,
                       data={"name": f"Altron: {name}"[:100], "objective": "OUTCOME_TRAFFIC", "status": "PAUSED",
                             "special_ad_categories": "[]", "access_token": tok})
        j = r.json()
        if r.status_code >= 400 or j.get("error"):
            return f"Meta не принял: {((j.get('error') or {}).get('message') or r.text)[:200]}"
        try:
            import security as S
            S.undo.record(f"реклама (на паузе): {name}", kind="send", data={"campaign": j.get("id")})
        except Exception:  # noqa: BLE001
            pass
        return (f"Создал кампанию «{name}» в Meta со статусом ПАУЗА (id {j.get('id')}). Деньги не тратятся. "
                "Включите вручную в Ads Manager после проверки аудитории и бюджета.")
    if state is None:
        return go()
    return _ask(state, "создать рекламную кампанию на паузе: " + name, go,
                f"Создать кампанию «{name}» в Meta Ads на ПАУЗЕ (без трат)?")


# ---------- 9. субтитры ----------
LANGS = {"узбекск": "uzbek (latin)", "русск": "russian", "английск": "english"}
LCODE = {"uzbek (latin)": "uz", "russian": "ru", "english": "en"}


def _srt_ts(s: float) -> str:
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def translate_subs(src: str, lang: str) -> str:
    lang_full = next((v for k, v in LANGS.items() if lang.lower().startswith(k[:4])), lang)
    code = LCODE.get(lang_full, lang_full[:2])
    if src.startswith("http"):
        segs = _subs_text(src)
        base = SUBS_DIR / ("yt-" + re.sub(r"\W+", "", src[-14:]))
    else:
        p = Path(src).expanduser()
        if not p.exists():
            return f"Файл не найден: {src}"
        import tempfile
        import shorts
        with tempfile.TemporaryDirectory() as d:
            segs = shorts.transcribe(p, Path(d)).get("segments", [])
        base = p.with_suffix("")
    if not segs:
        return "Субтитров нет: у видео нет авто-субтитров, или не вышла расшифровка."
    segs = [{"start": float(s["start"]), "end": float(s.get("end") or s["start"] + 2), "text": str(s["text"]).strip()} for s in segs]
    outs: dict[int, str] = {}
    for i in range(0, len(segs), 40):
        batch = {str(i + j): s["text"] for j, s in enumerate(segs[i:i + 40])}
        r = _json(_brain(f"Переведи реплики на {lang_full}. Сохрани номера. Ответ только JSON-объект {{номер: перевод}}.\n"
                         + json.dumps(batch, ensure_ascii=False), 3000))
        if isinstance(r, dict):
            for k, v in r.items():
                if str(k).isdigit():
                    outs[int(k)] = str(v)
    lines = []
    for i, s in enumerate(segs):
        lines.append(f"{i + 1}\n{_srt_ts(s['start'])} --> {_srt_ts(max(s['end'], s['start'] + 0.5))}\n{outs.get(i, s['text'])}\n")
    path = Path(f"{base}.{code}.srt")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines), encoding="utf-8")
    except OSError:
        SUBS_DIR.mkdir(parents=True, exist_ok=True)
        path = SUBS_DIR / path.name
        path.write_text("\n".join(lines), encoding="utf-8")
    return str(path)


# ---------- 10. шаблоны ----------
def _pb() -> dict:
    try:
        import yaml
        return (yaml.safe_load(PLAYBOOKS.read_text(encoding="utf-8")) or {}).get("templates", {})
    except Exception:  # noqa: BLE001
        return {}


def playbooks() -> str:
    t = _pb()
    return "Шаблоны: " + "; ".join(t) if t else "Шаблонов нет (config/playbooks.yaml)."


def playbook(name: str) -> str:
    n = name.strip().lower().rstrip("?.! ")
    for k, v in _pb().items():
        if n and (n in k.lower() or n in [str(a).lower() for a in (v.get("aliases") or [])]):
            return f"Шаблон «{k}»:\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(v.get("steps", []), 1))
    return "Такого шаблона нет. " + playbooks()


# ---------- 11. роутер ----------
HINT = re.compile(
    r"(иде[июя]\w*\s+(?:для|на)\s+(?:видео|пост|ролик|шорт|рилс)|идеи\s+контент|idei\s+dlya\s+video|g.oyalar|"
    r"сценари[йя]\w*\s+(?:шортс\w*|видео|ролик\w*|рилс\w*|reels|shorts)?\s*(?:про|о|об|на тему)\s|stsenari\w*\s+\w*\s*pro\s|"
    r"план\s+видео\s+про|подпис\w+\s+(?:для|к)\s+пост\w*\s+про|разбей\s+на\s+формат|нарежь\s+на\s+формат|"
    r"(?:добавь|добавить)\s+в\s+контент.?план|контент.?план|kontent.?plan|"
    r"пост\s+в\s+канал\s+про|опубликуй\s+в\s+(?:твиттер|твитер|twitter|линкедин|linkedin|фейсбук|facebook|реддит|reddit|threads|тредс|x)\b|"
    r"рекламн\w+\s+креатив\w*\s+для|креатив\w*\s+для\s+рекламы|запусти\s+рекламу|"
    r"переведи\s+субтитры|шаблоны\b|шаблон\s+\w+|стиль\s+автора|в\s+стиле\s+\w+|запланируй\w*\s+на\s)", re.I)


CONTENT_W = re.compile(r"пост|видео|ролик|рилс|reels|шортс|shorts|сторис|контент|публикац|выпуск|инст|instagram|tiktok|тикток|"
                       r"youtube|ютуб|telegram|телеграм|канал|твит|twitter|linkedin|линкедин|facebook|фейсбук|reddit|реддит|"
                       r"threads|тредс|\bx\b", re.I)


def _after(text: str, pat: str) -> str:
    m = re.search(pat, text, re.I)
    return text[m.end():].strip(" :,.-") if m else ""


def handle(text: str, low: str, state: dict) -> str | None:
    t = text.strip()
    low = low or t.lower()
    try:
        import studio
        r = studio.route(text, low, state)
        if r is not None:
            return r
    except Exception:  # noqa: BLE001
        pass
    if not HINT.search(low):
        return None
    try:
        if m := re.search(r"стиль\s+автора\s+(\S+)\s+из\s+(https?://\S+)", t, re.I):
            return style_learn(m.group(1), m.group(2))
        if re.search(r"запланируй\w*\s+на\s", low) and CONTENT_W.search(low):   # 21.12 hunt-b: «запланируй на завтра стрижку» — не контент
            ts, rest = when_from(t)
            mm = re.search(r"(?:пост\s+)?(?:в|для)\s+([\w,\sи/]+?)\s*:\s*(.+)", rest, re.I | re.S)
            if mm and not any(n in NETS for n in re.split(r"[,\s/]+|\sи\s", mm.group(1).lower())):
                mm = None   # 21.12 hunt-b: «… в 18:00» — это время, а не площадка «18» с текстом «00»
            if not ts:
                return "Не понял время. Скажите: «запланируй на завтра 18:00 пост в твиттер: текст»."
            if not mm:
                it = plan_add(rest or "пост", date=time.strftime("%Y-%m-%d", time.localtime(ts)), status="scheduled")
                return f"Записал в план на {time.strftime('%d.%m %H:%M', time.localtime(ts))}: {it['title']}"
            nets = [n for n in re.split(r"[,\s/]+|\sи\s", mm.group(1).lower()) if n in NETS]
            return crosspost_text(mm.group(2).strip(), nets or ["x"], state, when=ts)
        if re.search(r"контент.?план\s+на\s+недел|kontent.?plan\s+na\s+nedel", low):
            made = plan_week()
            return plan_text() if made or _plan() else "План не вышел, попробуйте ещё раз."
        if re.search(r"что\s+по\s+контент.?план|контент.?план\s*\??$|kontent.?plan\s*\??$", low):
            c = plan_check()
            head = f"Сегодня: {len(c['due'])}, просрочено: {len(c['overdue'])}.\n"
            return head + plan_text()
        if re.search(r"добавь\s+в\s+контент.?план|добавить\s+в\s+контент.?план", low):
            it = plan_add(_after(t, r"в\s+контент.?план"))
            return f"Добавил: {it['date']} · {it['platform']} · {it['title']}"
        if re.search(r"идеи\s+для|idei\s+dlya|идеи\s+контент", low):
            return ideas_text()
        if re.search(r"план\s+видео\s+про", low):
            return outline(_after(t, r"план\s+видео\s+про"))
        if re.search(r"(сценари|stsenari)", low):
            m = re.search(r"\s(?:про|о|об|на тему|pro)\s+(.+)", t, re.I)
            topic = m.group(1) if m else ""
            ref = ""
            um = re.search(r"(?:как\s+в|kak\s+v)\s+(https?://\S+)", topic, re.I)
            if um:
                ref = um.group(1)
                topic = topic[:um.start()].strip()
            kind = "short" if re.search(r"шорт|short|рилс|reels", low) else "long"
            pers = bool(re.search(r"от\s+лица\s+персонаж|от\s+имени\s+персонаж", low))
            topic = re.sub(r"\s+от\s+(?:лица|имени)\s+персонажа?\s*$", "", topic, flags=re.I)
            au = ""
            am = re.search(r"\s+в\s+стиле\s+(\S+)\s*$", topic, re.I)
            if am:
                au, topic = am.group(1), topic[:am.start()].strip()
            return script(topic or "магазин телефонов", kind, ref_url=ref, persona=pers, author=au)
        if re.search(r"подпис\w+\s+(?:для|к)\s+пост", low):
            return captions_text(_after(t, r"\bпро\b"))
        if re.search(r"разбей\s+на\s+формат|нарежь\s+на\s+формат", low):
            return repurpose(_after(t, r"формат\w*"))
        if re.search(r"пост\s+в\s+канал", low):
            return channel_post_prepare(_after(t, r"пост\s+в\s+канал\s+про"), state)
        m = re.search(r"опубликуй\s+в\s+([\w,\sи/]+?)\s*:\s*(.+)", t, re.I | re.S)
        if m:
            nets = [n for n in re.split(r"[,\s/]+|\sи\s", m.group(1).lower()) if n in NETS]
            return crosspost_text(m.group(2).strip(), nets or ["x"], state)
        if re.search(r"креатив", low):
            return ad_text(_after(t, r"(?:для\s+(?:рекламы\s+)?)"))
        if re.search(r"запусти\s+рекламу", low):
            return ads_launch(_after(t, r"запусти\s+рекламу") or "кампания", state=state)
        if re.search(r"переведи\s+субтитры", low):
            m = re.search(r"переведи\s+субтитры\s+(\S+)\s+на\s+(\w+)", t, re.I)
            if not m:
                return "Скажите: «переведи субтитры <ссылка или путь> на узбекский|русский|английский»."
            return translate_subs(m.group(1), m.group(2))
        if re.fullmatch(r"(?:покажи\s+|какие\s+(?:есть\s+)?|список\s+)?шаблоны(?:\s+(?:контента|видео|постов|роликов))?", low.strip(" .!?")):
            return playbooks()
        m = re.search(r"шаблон\s+(.+)", t, re.I)
        if m:   # 21.12 hunt-b: «найди шаблон резюме» — не наш шаблон контента, отдаём дальше
            r = playbook(m.group(1))
            if not r.startswith("Такого шаблона нет"):
                return r
    except Exception as e:  # noqa: BLE001
        return f"Не получилось: {str(e)[:160]}"
    return None


# ---------- 12. selftest ----------
def selftest() -> bool:
    import tempfile
    g = globals()
    t0 = time.time()
    tmp = Path(tempfile.mkdtemp(prefix="content-st-"))
    saved = {k: g[k] for k in ("MEM", "STYLES", "YT_MEM", "KEYS", "SUBS_DIR", "_brain", "own_titles", "style_card")}
    import tg_bot
    import security as S
    s_push, s_api, s_allow = tg_bot.push, tg_bot.api, S.limits.allow
    pushed: list = []
    try:
        g["MEM"], g["YT_MEM"], g["KEYS"], g["SUBS_DIR"], g["STYLES"] = tmp / "c", tmp / "y", tmp / "keys", tmp / "subs", tmp / "c" / "styles"
        g["own_titles"] = lambda force=False: ["iPhone 15 обзор"]
        g["style_card"] = lambda force=False: ""
        tg_bot.push = lambda text, files=None: pushed.append(text) or True
        tg_bot.api = lambda m, d=None, **k: {"ok": True}
        S.limits.allow = lambda a, consume=True: (True, "")

        def fake(prompt: str, max_tokens: int = 2500) -> str:
            if "Придумай" in prompt:
                return json.dumps([{"title": "iPhone 15 обзор", "hook": "x", "why": "y", "format": "short"},
                                   {"title": "Как проверить б/у iPhone", "hook": "Тебя обманут за 10 секунд", "why": "боль", "format": "reels"}])
            if "подписи под материал" in prompt:
                return json.dumps({"instagram": "iphone, narxi\nТекст #iphone", "tiktok": "т #tt", "youtube_shorts": "Заголовок #Shorts",
                                   "telegram": "ru\n---\nuz", "x_threads": "коротко. В современном мире это важно — очень — и вот — ещё"})
            if "контент-план на 7" in prompt:
                return "[]"
            return "Давайте разберёмся. Текст."
        g["_brain"] = fake

        it = ideas(5)
        ok = len(it) == 1 and it[0]["title"].startswith("Как проверить") and (tmp / "c" / "ideas.jsonl").exists()
        c = captions("iPhone 15")
        ok = ok and all(c[k] for k in PLATFORMS)
        d = deslop("В современном мире Давайте разберёмся. Это не просто телефон, а друг — да — нет — ок. Чем могу помочь?")
        ok = ok and not re.search(r"современном|разберёмся|не просто|Чем могу", d) and d.count("—") <= 1
        plan_add("сегодня: пост про Samsung")
        ck = plan_check()
        ok = ok and len(ck["due"]) == 1
        daily()
        ok = ok and len(pushed) == 1
        st: dict = {}
        r = channel_post_prepare("Новый пост про iPhone, готовый текст " + "а" * 130, st)
        ok = ok and "pending" in st and r.rstrip().endswith("«нет».") and callable(st["pending"][1])
        ok = ok and "Опубликовал" in st["pending"][1]()
        ok = ok and "Готово, нужен ключ" in ads_launch("x") and "Готово, нужен ключ" in crosspost_text("t", ["x"])
        ok = ok and "Шаблон" in playbook("обзор") and "обзор" in playbooks()
        ok = ok and "Идеи" in (handle("идеи для видео", "идеи для видео", {}) or "")
        ok = ok and handle("шаблон обзор", "шаблон обзор", {}) is not None
        ok = ok and handle("контент-план на неделю", "контент-план на неделю", {}) is not None
        ok = ok and handle("подписи для поста про iPhone", "подписи для поста про iphone", {}) is not None
        ok = ok and handle("привет", "привет", {}) is None and handle("как дела", "как дела", {}) is None
        # рубрики, расписание, стиль автора
        ok = ok and _plan()[0].get("rubric") and "tags" in _plan()[0]
        ts, rest = when_from("запланируй на завтра 18:00 пост в твиттер: привет")
        ok = ok and ts and time.strftime("%H:%M", time.localtime(ts)) == "18:00" and ts > time.time() and "привет" in rest
        import insta
        s_ready, s_pz = insta.postiz_ready, insta.pz
        sent: list = []
        insta.postiz_ready = lambda: True
        insta.pz = lambda m, path, **kw: [{"id": "1", "identifier": "x", "name": "X"}] if m == "GET" else sent.append(kw["json"]) or {}
        try:
            st2: dict = {}
            r2 = handle("запланируй на завтра 18:00 пост в твиттер: привет", "запланируй на завтра 18:00 пост в твиттер: привет", st2)
            ok = ok and "Запланировать" in r2 and "pending" in st2
            st2["pending"][1]()
            ok = ok and sent and sent[0]["type"] == "schedule" and any(x["status"] == "scheduled" for x in _plan())
        finally:
            insta.postiz_ready, insta.pz = s_ready, s_pz
        STYLES.mkdir(parents=True, exist_ok=True)
        (STYLES / "али.md").write_text("короткие фразы, хук цифрой", encoding="utf-8")
        seen: list = []
        g["_brain"] = lambda p, max_tokens=2500: seen.append(p) or "ок"
        script("зарядка", "short", style_from_own=False, author="Али")
        ok = ok and "хук цифрой" in seen[-1]
        import studio
        s_mem = studio.MEM
        studio.MEM = tmp / "st"
        try:
            studio.set_persona("Арена", traits="весёлый")
            script("зарядка", "short", style_from_own=False, persona=True)
            ok = ok and "Арена" in seen[-1]
        finally:
            studio.MEM = s_mem
        ok = ok and time.time() - t0 < 20
        return bool(ok)
    except Exception as e:  # noqa: BLE001
        print("selftest error:", repr(e))
        return False
    finally:
        g.update(saved)
        tg_bot.push, tg_bot.api, S.limits.allow = s_push, s_api, s_allow


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    print("OK" if selftest() else "FAIL")

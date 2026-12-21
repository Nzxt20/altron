"""Автопилот YouTube-канала хозяина (My Shop).

Что делает сам (ничего не публикует без «да»):
  • раз в 2 часа смотрит канал; вышло новое длинное видео → качает его (yt-dlp) → нарезает шортсы
    (core/shorts.py) → придумывает название, описание и теги → уведомляет: «Готово N шортсов. Опубликовать?»;
  • отчёт по каналу (через YouTube API — точные цифры; без API — открытые данные);
  • комментарии: читает новые, пишет черновики ответов, отправляет только после «да».

Команды (голосом или в чате):
  «включи автопилот ютуба» / «выключи автопилот ютуба» / «автопилот ютуба статус»
  «сделай шортсы из последнего видео»
  «покажи шортсы» — что готово к выкладке
  «опубликуй шортсы» — загрузить готовые шортсы (спросит «да»; по одному в день через расписание YouTube)
  «отчёт по каналу» / «последние видео на канале»
  «комментарии на канале» → черновики; «ответь на комментарии» → спросит «да»

  venv/bin/python core/yt_channel.py --daemon | --check | --report
Для публикации и комментариев нужен вход в YouTube API: venv/bin/python core/youtube_api.py login
"""
from __future__ import annotations
import no_launch  # noqa: F401,E402 — 02.12: фон/самотест не открывает Календарь, Почту, Музыку, Контакты

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory" / "youtube"
STATE = MEM / "autopilot.json"
FLAG = MEM / "autopilot_on"
PID = ROOT / "cache" / "yt_channel.pid"
SRC = ROOT / "cache" / "yt_src"
BIN = Path.home() / ".local/bin"
YTDLP = str(BIN / "yt-dlp") if (BIN / "yt-dlp").exists() else "yt-dlp"
EVERY = 2 * 3600
MIN_LONG = 180          # длиннее 3 минут — «длинное» видео, из него режем шортсы
SHORTS_PER_VIDEO = 4
TAGS_BASE = [OWN.shop("youtube").rstrip("/").split("@")[-1].split("/")[0], "обзор телефона", "smartfon", "telefon obzor", "shorts"]


def out(msg: str) -> None:
    print(time.strftime("%F %T"), msg, flush=True)   # 21.12 аудит #376: с датой — журнал за недели читаем


def cfg() -> dict:
    import yaml
    return yaml.safe_load((ROOT / "config" / "social.yaml").read_text(encoding="utf-8")) or {}


def load() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"done": [], "ready": [], "published": []}


def save(st: dict) -> None:
    MEM.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def notify(text: str) -> None:
    subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                    "-e", "end run", text], check=False, timeout=10)


def api_ready() -> bool:
    import youtube_api as Y
    return Y.ready()


# ---------- видео канала ----------
def latest(n: int = 10) -> list[dict]:
    """Последние видео канала: id, title, duration (с), date. API — если подключён, иначе yt-dlp (открытые данные)."""
    if api_ready():
        import youtube_api as Y
        yt = Y.service()
        up = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"][
            "relatedPlaylists"]["uploads"]
        ids = [i["contentDetails"]["videoId"] for i in
               yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=n).execute().get("items", [])]
        if not ids:
            return []
        res = []
        for v in yt.videos().list(part="snippet,contentDetails,statistics", id=",".join(ids)).execute().get("items", []):
            d = v["contentDetails"]["duration"]
            m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d)
            secs = sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0
            res.append({"id": v["id"], "title": v["snippet"]["title"], "duration": secs,
                        "date": v["snippet"]["publishedAt"][:10], "views": int(v["statistics"].get("viewCount", 0)),
                        "likes": int(v["statistics"].get("likeCount", 0)),
                        "comments": int(v["statistics"].get("commentCount", 0))})
        return res
    cid = cfg().get("youtube_channel_id")
    r = subprocess.run([YTDLP, "--flat-playlist", "-J", "--playlist-end", str(n),
                        f"https://www.youtube.com/channel/{cid}/videos"], capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-200:] or "yt-dlp не ответил")
    j = json.loads(r.stdout)
    return [{"id": e["id"], "title": e.get("title", ""), "duration": int(e.get("duration") or 0),
             "date": "", "views": int(e.get("view_count") or 0)} for e in j.get("entries", []) if e.get("id")]


def download(vid: str) -> Path:
    SRC.mkdir(parents=True, exist_ok=True)
    tpl = str(SRC / f"{vid}.%(ext)s")
    r = subprocess.run([YTDLP, "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/b", "--merge-output-format",
                        "mp4", "-o", tpl, "--no-playlist", f"https://www.youtube.com/watch?v={vid}"],
                       capture_output=True, text=True, timeout=3600)
    f = SRC / f"{vid}.mp4"
    if r.returncode or not f.exists():
        raise RuntimeError(r.stderr.strip()[-300:] or "не скачалось")
    return f


# ---------- название, описание, теги ----------
META_PROMPT = """Ты SEO-редактор YouTube-канала обзоров телефонов «МАГАЗИН» (зрители из Узбекистана, язык — узбекский,
частично русский). Для короткого ролика (Shorts) по его заголовку и речи придумай:
title — до 60 символов, на УЗБЕКСКОМ ЛАТИНИЦЕЙ (o', g', sh, ch; никакой кириллицы), в конце #shorts.
Заголовок должен цеплять: интрига или вопрос, цифра/цена, эмоция, 1 эмодзи (😱🔥💸🤯). Примеры стиля:
«iPhone 15 Pro atigi 599$?! 😱 #shorts», «Bu iPad PUBG'ni 60 FPS tortadimi? 🔥 #shorts», «Arzon Samsung — qimmatidan yaxshimi? #shorts».
ЯЗЫК — живой ТАШКЕНТСКИЙ СЛЕНГ (ko'cha tili), как говорят продавцы телефонов на Malika: коротко, дерзко, с русскими
вставками. НЕ литературный узбекский (не «narxi bunchalik tushib ketdimi», не «imkoniyatlari»). Слова для стиля:
brat, aka, zo'r, gap yo'q, olov, vashshe, tekinga, kopeyka, narxi o'ldiradi, uchib ketyapti, top, nomer bir,
ideal sostoyaniya, olasanmi?, ko'r, qara, shu pulga, chotki. Примеры: «iPhone 13 shu pulga?! Brat, tekinku 💸 #shorts»,
«S23 Ultra vs 14 Pro — qaysi biri olov? 🔥 #shorts», «Bu iPad PUBG'ni vashshe uchirvoryapti 🤯 #shorts».
Описание — тем же разговорным тоном. Слово «Malika» и другие места/магазины НЕ упоминай, если их нет в видео. Каждый раз ДРУГОЙ тип хука, не один шаблон: низкая цена («iPhone 13 eng arzon narxda! 💸»), вопрос, сравнение
(«X yoki Y — qaysi biri?»), тест/игра, удивление («Buni kutmagandim 🤯»), совет («Olishdan oldin ko'ring!»).
Не начинай так же, как недавние заголовки (список ниже), и не повторяй «atigi …$mi?» подряд.
Не пиши скучно («обзор», «narxlari va obzor»), без вранья;
СТРОГО: марку, модель, поколение (M1/M2/M5…) и цену пиши ТОЛЬКО если они есть в блоке «В КАДРЕ» или в имени исходного видео;
речь распознана автоматически и искажает названия — модели из речи не бери. Не знаешь модель — пиши общее (iPad, Samsung).
Тема заголовка — то, что реально делают в кадре (игра, распаковка, сравнение цен).
description — 2–3 строки на узбекском латиницей + 3–5 хэштегов; tags — 8–12 тегов (модель телефона, бренд, uz/ru поиск).
Верни ТОЛЬКО JSON: {"title": "...", "description": "...", "tags": ["...", ...]}

""".replace("«МАГАЗИН»", OWN.shop("name", "мой канал"))


_UZ = {"ў": "o'", "ғ": "g'", "қ": "q", "ҳ": "h", "ш": "sh", "ч": "ch", "ё": "yo", "ю": "yu", "я": "ya", "ц": "ts",
       "щ": "sh", "ж": "j", "х": "x", "й": "y", "ъ": "'", "ь": "", "э": "e", "ы": "i", "а": "a", "б": "b", "в": "v",
       "г": "g", "д": "d", "е": "e", "з": "z", "и": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p",
       "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f"}


def uz_lat(t: str) -> str:
    """Узбекская кириллица → латиница (страховка, если мозг всё же написал кириллицей)."""
    if not re.search(r"[а-яёўғқҳА-ЯЁЎҒҚҲ]", t):
        return t
    res = []
    for ch in t:
        lo = ch.lower()
        r = _UZ.get(lo, ch)
        res.append(r.capitalize() if ch != lo and r else r)
    return "".join(res)


_BRANDS = ("iphone", "ipad", "macbook", "airpods", "samsung", "galaxy", "redmi", "xiaomi", "poco", "honor", "huawei",
           "pixel", "oppo", "vivo", "realme", "tecno", "infinix", "oneplus", "nokia", "motorola")
_ALIAS = {"galaxy": "samsung", "redmi": "xiaomi", "poco": "xiaomi"}


def foreign_brands(title: str, allowed: str) -> list[str]:
    """Марки в названии, которых нет ни в имени исходного видео, ни в «В КАДРЕ». Пусто, если там марок нет вовсе."""
    a = allowed.lower()
    if not any(b in a for b in _BRANDS):
        return []
    found = re.findall(r"\b(" + "|".join(_BRANDS) + r")", title.lower())
    return sorted({b for b in found if b not in a and _ALIAS.get(b, "\0") not in a})


def drop_brands(title: str, bad: list[str], allowed: str) -> str:
    src = next((b for b in _BRANDS if b in allowed.lower()), "")
    src = {"iphone": "iPhone", "ipad": "iPad", "macbook": "MacBook", "airpods": "AirPods"}.get(src, src.capitalize())
    rx = r"\b(?:" + "|".join(bad) + r")\w*(?:\s+[A-Za-z]?\d+[A-Za-z+]*)?"
    t = re.sub(rx, "" if src.lower() in title.lower() else src, title, count=1, flags=re.I)
    t = re.sub(rx, "", t, flags=re.I)
    return re.sub(r"\s{2,}", " ", re.sub(r"^\s*(vs|и|va)\b\s*", "", t, flags=re.I)).strip()


def meta(short: dict, source_title: str = "") -> dict:
    import open_brain
    text = f"Исходное видео: {source_title}\nЗаголовок шортса: {short.get('title', '')}\nРечь: {short.get('text', '')[:1200]}"
    try:   # недавние заголовки — чтобы хуки не были под копирку
        import yt_autopost
        last = [x["title"] for x in yt_autopost.load().get("posted", [])[-6:]]
        if last:
            text += "\nНедавние заголовки (сделай по-другому): " + " | ".join(last)
    except Exception:  # noqa: BLE001
        pass
    try:
        for i in range(2):  # бесплатный пул иногда отдаёт пустое — вторая попытка, иначе название = имя файла
            try:
                raw, _ = open_brain.chat("notes", [{"role": "user", "content": META_PROMPT + text}], max_tokens=600)
                j = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
                break
            except Exception:  # noqa: BLE001
                if i:
                    raise
        # 21.12 аудит #389: марка из речи («Redmi 5» в ролике про iPad) — переспросить, иначе убрать
        allowed = f"{source_title} " + " ".join(re.findall(r"В КАДРЕ[^:]*:([^\n]*)", text))
        bad = foreign_brands(str(j.get("title", "")), allowed)
        if bad:
            try:
                raw, _ = open_brain.chat("notes", [{"role": "user", "content": META_PROMPT + text +
                                                    f"\nЗАПРЕЩЕНО в title: {', '.join(bad)} — этой марки нет в имени видео и в кадре."}],
                                         max_tokens=600)
                j2 = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
                if j2.get("title") and not foreign_brands(str(j2["title"]), allowed):
                    j = j2
            except Exception:  # noqa: BLE001
                pass
            bad = foreign_brands(str(j.get("title", "")), allowed)
            if bad:
                out(f"мета: чужая марка в названии {bad} — убираю")
                j["title"] = drop_brands(str(j["title"]), bad, allowed)
        tags = [str(t)[:30] for t in j.get("tags", [])][:12]
        return {"title": uz_lat(str(j.get("title", ""))[:100] or short.get("title", "Shorts")),
                "description": uz_lat(str(j.get("description", ""))[:4500]),
                "tags": list(dict.fromkeys(tags + TAGS_BASE))[:15]}
    except Exception as e:  # noqa: BLE001
        out(f"мета: {e}")
        t = (short.get("title") or source_title or "Shorts")[:90]
        return {"title": uz_lat(f"{t} #shorts"), "description": source_title, "tags": TAGS_BASE}


# ---------- один проход автопилота ----------
def process(v: dict, st: dict) -> int:
    import shorts
    out(f"новое видео: {v['title']} ({v['duration'] // 60} мин) — качаю")
    src = download(v["id"])
    r = shorts.make(src, SHORTS_PER_VIDEO, "uz")
    folder = shorts.OUT / re.sub(r"[^\w\-]+", "_", src.stem)[:60]
    n = 0
    for s in r["shorts"]:
        m = meta(s, v["title"])
        st["ready"].append({"file": str(folder / s["file"]), "source": v["id"], "source_title": v["title"], **m})
        n += 1
    (folder / "publish.md").write_text("\n\n".join(
        f"## {Path(x['file']).name}\n**{x['title']}**\n\n{x['description']}\n\nТеги: {', '.join(x['tags'])}"
        for x in st["ready"] if x["source"] == v["id"]), encoding="utf-8")
    try:
        src.unlink()   # исходник больше не нужен — место на диске
    except OSError:
        pass
    return n


def check(first_run_mark: bool = True) -> str:
    st = load()
    vids = latest(10)
    if not st["done"] and first_run_mark:   # первый запуск: старые видео не трогаем, ждём новые
        st["done"] = [v["id"] for v in vids]
        save(st)
        return f"Автопилот запомнил {len(vids)} старых видео; шортсы буду делать из новых."
    new = [v for v in vids if v["id"] not in st["done"] and v["duration"] >= MIN_LONG]
    for v in vids:
        if v["duration"] and v["duration"] < MIN_LONG and v["id"] not in st["done"]:
            st["done"].append(v["id"])   # шортсы и короткие — пропускаем
    if not new:
        save(st)
        return "Новых длинных видео нет."
    v = new[-1]   # самое старое из новых — по порядку
    # 21.12 аудит #362: «сделано» — только после удачной нарезки; сбой — повтор в следующий проход, после 3 — пропуск
    tries = st.setdefault("tries", {})
    try:
        n = process(v, st)
    except Exception as e:
        tries[v["id"]] = tries.get(v["id"], 0) + 1
        if tries[v["id"]] >= 3:
            st["done"].append(v["id"])
            notify(f"Шортсы из «{v['title'][:50]}» не получились 3 раза — пропускаю: {str(e)[:80]}")
        save(st)
        raise
    st["done"].append(v["id"])
    tries.pop(v["id"], None)
    save(st)
    msg = f"Из «{v['title'][:50]}» готово {n} шортсов с названиями и тегами. Скажите «опубликуй шортсы»."
    notify(msg)
    return msg


def from_latest() -> str:
    """«сделай шортсы из последнего видео» — в фоне."""
    log = ROOT / "logs" / "yt_channel.log"
    with log.open("a", encoding="utf-8") as fh:
        subprocess.Popen(["nice", "-n", "10", sys.executable, "-u", __file__, "--latest"], stdout=fh,
                         stderr=subprocess.STDOUT, cwd=str(ROOT), start_new_session=True)
    return "Беру последнее длинное видео с канала и режу шортсы. Минут 10–20; пришлю уведомление."


def run_latest() -> None:
    st = load()
    v = next((v for v in latest(10) if v["duration"] >= MIN_LONG), None)
    if not v:
        notify("На канале не нашёл длинного видео.")
        return
    if v["id"] not in st["done"]:
        st["done"].append(v["id"])
    n = process(v, st)
    save(st)
    notify(f"Из «{v['title'][:50]}» готово {n} шортсов. Скажите «опубликуй шортсы».")


# ---------- публикация (только после «да») ----------
def upload(item: dict, publish_at: str | None) -> str:
    import youtube_api as Y
    from googleapiclient.http import MediaFileUpload
    import publish
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    if publish_at:
        status["publishAt"] = publish_at   # YouTube сам откроет видео в это время
    body = {"snippet": {"title": item["title"][:100], "description": item["description"],
                        "tags": item["tags"], "categoryId": publish.CFG.get("youtube_category", "28")}, "status": status}
    req = Y.service().videos().insert(part="snippet,status", body=body,
                                      media_body=MediaFileUpload(item["file"], chunksize=8 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return f"https://youtu.be/{resp['id']}"


def next_start(st: dict, start: dt.datetime) -> dt.datetime:
    """Первый свободный день: на день позже последнего запланированного «at» в st["published"] (если он позже start)."""
    last = None
    for x in st.get("published", []):
        try:
            t = dt.datetime.strptime(str(x.get("at", "")), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        last = t if last is None or t > last else last
    return max(start, last + dt.timedelta(days=1)) if last else start


def publish_all() -> str:
    import threading

    def work() -> None:
        st = load()
        items = [x for x in st["ready"] if Path(x["file"]).exists()]
        start = dt.datetime.now(dt.timezone.utc).replace(hour=13, minute=0, second=0, microsecond=0)  # 18:00 Ташкент
        if start < dt.datetime.now(dt.timezone.utc):
            start += dt.timedelta(days=1)
        start = next_start(st, start)   # 21.12 аудит #379: после уже запланированных, а не поверх них
        done = []
        for k, x in enumerate(items):
            when = (start + dt.timedelta(days=k)).strftime("%Y-%m-%dT%H:%M:%SZ")
            try:
                url = upload(x, when)
                st["published"].append({**x, "url": url, "at": when})
                done.append(x)
                out(f"загружено {url} → откроется {when}")
            except Exception as e:  # noqa: BLE001
                notify(f"Шортс не загрузился: {str(e)[:120]}")
                break
        st["ready"] = [x for x in st["ready"] if x not in done]
        save(st)
        if done:
            notify(f"Загружено {len(done)} шортсов; YouTube откроет их по одному в день в 18:00.")
    threading.Thread(target=work, daemon=True).start()
    return "Начал загрузку шортсов. Пришлю уведомление, когда закончу."


# ---------- отчёт ----------
def report() -> str:
    vids = latest(10)
    if not vids:
        return "На канале не нашёл видео."
    lines = []
    if api_ready():
        import youtube_api as Y
        try:
            ya = Y.service("youtubeAnalytics", "v2")
            end = dt.date.today()
            r = ya.reports().query(ids="channel==MINE", startDate=str(end - dt.timedelta(days=7)), endDate=str(end),
                                   metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost").execute()
            v, mins, g, l_ = (r.get("rows") or [[0, 0, 0, 0]])[0]
            lines.append(f"За 7 дней: {int(v)} просмотров, {int(mins) // 60} ч просмотра, подписчики +{int(g)} −{int(l_)}.")
        except Exception as e:  # noqa: BLE001
            lines.append(f"Аналитика недоступна: {str(e)[:80]}")
    best = max(vids, key=lambda x: x.get("views", 0))
    lines.append(f"Лучшее из последних {len(vids)}: «{best['title'][:60]}» — {best.get('views', 0)} просмотров.")
    lines.append("Последние: " + "; ".join(f"«{v['title'][:35]}» {v.get('views', 0)}" for v in vids[:5]) + ".")
    st = load()
    if st["ready"]:
        lines.append(f"Готово к выкладке шортсов: {len(st['ready'])}.")
    return "\n".join(lines)


# ---------- комментарии ----------
REPLY_PROMPT = f"""Ты помощник автора YouTube-канала обзоров телефонов {OWN.shop('name', 'мой магазин')}. Напиши короткий вежливый ответ
(1–2 предложения) на комментарий зрителя, на ЕГО языке (узбекский/русский). Без обещаний цен и сроков,
без ссылок. На спам, оскорбления и ботов верни ровно: SKIP

Комментарий: """


def comments(state: dict) -> str:
    if not api_ready():
        import youtube_api as Y
        return Y.NOT_READY
    import open_brain
    import youtube_api as Y
    yt = Y.service()
    cid = cfg().get("youtube_channel_id")
    items = yt.commentThreads().list(part="snippet", allThreadsRelatedToChannelId=cid, maxResults=20,
                                     order="time").execute().get("items", [])
    me = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    drafts = []
    for it in items:
        top = it["snippet"]["topLevelComment"]
        sn = top["snippet"]
        if it["snippet"].get("totalReplyCount") or sn.get("authorChannelId", {}).get("value") == me:
            continue
        raw, _ = open_brain.chat("notes", [{"role": "user", "content": REPLY_PROMPT + sn["textOriginal"][:600]}],
                                 max_tokens=200)
        raw = raw.strip()
        if raw and raw != "SKIP":
            drafts.append({"id": top["id"], "who": sn["authorDisplayName"], "text": sn["textOriginal"][:200], "reply": raw})
        if len(drafts) >= 8:
            break
    if not drafts:
        return "Новых комментариев без ответа нет."
    state["yt_drafts"] = drafts
    body = "\n".join(f"{k}. {d['who']}: «{d['text'][:90]}»\n   → {d['reply']}" for k, d in enumerate(drafts, 1))
    return f"Черновики ответов ({len(drafts)}):\n{body}\nОтправить? Скажите «ответь на комментарии»."


def send_replies(drafts: list[dict]) -> str:
    import youtube_api as Y
    yt = Y.service()
    ok = 0
    for d in drafts:
        try:
            yt.comments().insert(part="snippet", body={"snippet": {"parentId": d["id"], "textOriginal": d["reply"]}}).execute()
            ok += 1
        except Exception as e:  # noqa: BLE001
            out(f"ответ не ушёл: {e}")
    return f"Ответил на {ok} из {len(drafts)} комментариев."


# ---------- команды Альтрона ----------
YT = r"(ютуб\w*|youtube|канал\w*)"


def command(text: str, state: dict) -> str | None:
    low = text.lower().strip(" .!?")
    if re.search(r"автопилот", low) and re.search(YT + r"|автопилот$", low):
        if re.search(r"выключ|останов|стоп", low):
            FLAG.unlink(missing_ok=True)
            return "Автопилот ютуба выключен."
        if re.search(r"включ|запуст|веди", low):
            MEM.mkdir(parents=True, exist_ok=True)
            FLAG.write_text(time.strftime("%F %T"))
            api = "" if api_ready() else " Публиковать и отвечать на комментарии смогу после входа в YouTube API."
            return ("Автопилот ютуба включён: раз в 2 часа смотрю канал, из новых видео режу шортсы с названиями "
                    f"и тегами. Публикую только после вашего «да».{api}")
        st = load()
        on = "включён" if FLAG.exists() else "выключен"
        return f"Автопилот ютуба {on}. Готово к выкладке: {len(st['ready'])}, опубликовано: {len(st['published'])}."
    if re.fullmatch(r"веди (мой )?(ютуб\w*|канал\w*)( сам\w*)?", low):
        return command("включи автопилот ютуба", state)
    if re.search(r"(шортс\w*|шорт\w*|shorts).{0,20}(из|с) последн\w+ (видео|ролик)", low):
        return from_latest()
    if re.fullmatch(r"(покажи|какие) (готовые )?шортс\w*( готовы)?", low):
        st = load()
        if not st["ready"]:
            return "Готовых шортсов нет."
        return "Готово к выкладке:\n" + "\n".join(f"{k}. {x['title']} ({Path(x['file']).name})"
                                                   for k, x in enumerate(st["ready"], 1))
    if re.fullmatch(r"(опубликуй|выложи|загрузи) (готовые )?шортс\w*", low):
        st = load()
        if not st["ready"]:
            return "Готовых шортсов нет."
        if not api_ready():
            import youtube_api as Y
            return Y.NOT_READY
        state["pending"] = (f"загрузить {len(st['ready'])} шортсов на YouTube", publish_all, time.time(),
                            "publish:yt-shorts", "high")
        return (f"Загрузить {len(st['ready'])} шортсов на YouTube? Они будут частными и откроются сами — "
                "по одному в день в 18:00. Скажите «да» или «нет».")
    if re.search(r"(отчёт|отчет|статистик\w*|аналитик\w*) (по )?(моему )?(ютуб\w*|каналу|канала)|последние видео на канале", low):
        try:
            return report()
        except Exception as e:  # noqa: BLE001
            return f"Не смог получить данные канала: {str(e)[:120]}"
    if re.search(r"комментари\w* (на|в|с) (канал\w*|ютуб\w*)|(новые|свежие) комментари", low):
        try:
            return comments(state)
        except Exception as e:  # noqa: BLE001
            return f"Не смог прочитать комментарии: {str(e)[:120]}"
    if re.fullmatch(r"ответь на комментари\w*", low):
        drafts = state.get("yt_drafts")
        if not drafts:
            return "Сначала скажите «комментарии на канале» — я подготовлю ответы."
        state["pending"] = (f"ответить на {len(drafts)} комментариев на YouTube",
                            lambda: send_replies(state.pop("yt_drafts", drafts)), time.time(), "yt:reply", "high")
        return f"Отправить {len(drafts)} ответов от имени канала? Скажите «да» или «нет»."
    return None


# ---------- фон ----------
def daemon() -> None:
    import threading
    import bg_health   # 21.12 аудит #377: PID чужого процесса после перезагрузки не мешает старту
    if bg_health.pid_alive(PID, "yt_channel.py"):
        sys.exit("yt_channel уже работает")
    PID.write_text(str(os.getpid()))
    out("yt_channel: старт")
    last = 0.0
    cut: threading.Thread | None = None
    while True:
        # 21.12 аудит #378: скачивание и нарезка (до 30 мин) — в своём потоке, канал истории не ждёт
        if FLAG.exists() and time.time() - last >= EVERY and not (cut and cut.is_alive()):
            last = time.time()
            cut = threading.Thread(target=_check_safe, daemon=True, name="yt_check")
            cut.start()
        try:
            import yt_upload   # напомнить перелогиниться в YouTube (вход живёт 7 дней)
            yt_upload.remind()
        except Exception as e:  # noqa: BLE001
            out(f"remind: {e}")
        try:
            import history_channel   # автопилот англ. канала истории: раз в день шортс → выкладка
            history_channel.tick()
        except Exception as e:  # noqa: BLE001
            out(f"history: {type(e).__name__}: {e}")
        try:
            import yt_growth   # 05.12: агент роста канала истории — раз в сутки анализ, микс тем, отчёт
            yt_growth.step()
        except Exception as e:  # noqa: BLE001
            out(f"growth: {type(e).__name__}: {e}")   # 21.12 аудит #346: пустой текст ошибки → хотя бы тип
        time.sleep(300)


def _check_safe() -> None:
    try:
        out(check())
    except Exception as e:  # noqa: BLE001
        out(f"ошибка: {type(e).__name__}: {e}")


if __name__ == "__main__":
    try:
        os.nice(10)
    except OSError:
        pass
    if "--daemon" in sys.argv:
        os.environ.setdefault("ALTRON_QUIET", "1")   # 13.12: фоновые рендеры не мешают хозяину (core/quiet_run.py)
        daemon()
    elif "--check" in sys.argv:
        print(check())
    elif "--latest" in sys.argv:
        run_latest()
    elif "--report" in sys.argv:
        print(report())
    else:
        print(__doc__)

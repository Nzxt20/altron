"""Публикация видео My Shop — ТОЛЬКО после «да» хозяина.

«опубликуй видео <имя файла или путь> [на ютуб | в телеграм] [название: …]»
  → Альтрон находит файл, переспрашивает «Опубликовать …? да/нет», и только после «да» загружает в фоне.
«статус публикации» — чем закончилась последняя загрузка.

YouTube — через YouTube Data API (core/youtube_api.py, вход делает хозяин).
  Пока Google не проверил приложение хозяина, YouTube оставляет такие видео «частными».
Telegram-канал — через Telethon (core/tg.py, аккаунт хозяина должен быть админом канала).
Instagram Reels — пока нет (нужен бизнес-аккаунт + приложение Meta).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time
from pathlib import Path

import social

ROOT = social.ROOT
CFG = social.CFG.get("publish") or {}
LOG = social.SNAP / "publish.jsonl"
EXT = (".mp4", ".mov", ".m4v")
WORDS = re.compile(r"(опубликуй|опубликовать|выложи|залей|загрузи)\s+", re.I)


def _dirs() -> list[Path]:
    out = []
    for d in CFG.get("video_dirs") or ["~/Movies", "~/Desktop", "~/Downloads", "shorts"]:
        p = Path(d).expanduser()
        out.append(p if p.is_absolute() else ROOT / p)
    return [p for p in out if p.exists()]


def find_video(q: str) -> Path | None:
    q = q.strip().strip("«»\"'").rstrip(".")
    p = Path(q).expanduser()
    if q and p.is_file() and p.suffix.lower() in EXT:
        return p
    words = [w for w in re.findall(r"\w+", q.lower()) if w not in ("последнее", "последний", "новое", "свежее", "это")]
    best = None
    for d in _dirs():
        for f in d.rglob("*"):
            if f.suffix.lower() not in EXT or len(f.relative_to(d).parts) > 4 or f.name.startswith("."):
                continue
            name = f.stem.lower()
            if all(w in name for w in words) and (best is None or f.stat().st_mtime > best.stat().st_mtime):
                best = f
    return best


def _record(rec: dict) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"t": dt.datetime.now().isoformat(timespec="seconds"), **rec}, ensure_ascii=False) + "\n")


def _notify(text: str) -> None:
    try:
        import skills
        skills.notify(text)
    except Exception:  # noqa: BLE001
        pass


def upload_youtube(path: Path, title: str, desc: str = "") -> str:
    import youtube_api as Y
    from googleapiclient.http import MediaFileUpload
    body = {"snippet": {"title": title[:100], "description": desc[:4900], "categoryId": CFG.get("youtube_category", "28")},
            "status": {"privacyStatus": CFG.get("youtube_privacy", "private"), "selfDeclaredMadeForKids": False}}
    req = Y.service().videos().insert(part="snippet,status", body=body,
                                      media_body=MediaFileUpload(str(path), chunksize=8 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return f"https://youtu.be/{resp['id']}"


def upload_telegram(path: Path, title: str, desc: str = "") -> str:
    import tg

    async def go(cl):
        msg = await cl.send_file(social.CFG["telegram_channel"], str(path), caption=(title + ("\n\n" + desc if desc else ""))[:1000],
                                 supports_streaming=True)
        return f"https://t.me/{social.CFG['telegram_channel']}/{msg.id}"
    return tg.run(go)


def _start(target: str, path: Path, title: str, desc: str) -> str:
    """Вызывается только из skills.confirm после «да»: грузим в фоне, по окончании — уведомление."""
    def work() -> None:
        try:
            url = (upload_youtube if target == "yt" else upload_telegram)(path, title, desc)
            _record({"target": target, "file": str(path), "title": title, "ok": True, "url": url})
            _notify(f"Видео опубликовано: {url}")
        except Exception as e:  # noqa: BLE001
            _record({"target": target, "file": str(path), "title": title, "ok": False, "error": str(e)[:300]})
            _notify(f"Публикация не удалась: {str(e)[:120]}")
    _record({"target": target, "file": str(path), "title": title, "started": True})
    threading.Thread(target=work, daemon=True).start()
    return (f"Начал загрузку «{path.name}» в {'YouTube' if target == 'yt' else 'Telegram'}. "
            "Когда закончится — пришлю уведомление; спросите «статус публикации».")


def status() -> str:
    if not LOG.exists():
        return "Публикаций ещё не было."
    rows = [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
    last = rows[-1]
    name = Path(last["file"]).name
    if last.get("started"):
        return f"«{name}» ещё загружается (начал в {last['t'][11:16]})."
    if last.get("ok"):
        extra = " Пока Google не проверил приложение, видео может остаться «частным» — проверьте в YouTube Studio." \
            if last["target"] == "yt" else ""
        return f"«{name}» опубликовано: {last['url']}.{extra}"
    return f"«{name}» не загрузилось: {last.get('error', 'ошибка')}."


def prepare(text: str, state: dict) -> str:
    low = text.lower()
    target = "tg" if re.search(r"телеграм|telegram", low) else "ig" if re.search(r"инстаграм|instagram|рилс|reels", low) else "yt"
    if target == "ig":
        return ("Публиковать в Instagram я пока не умею: для этого нужен бизнес-аккаунт и приложение Meta. "
                "Могу выложить в YouTube или в Telegram-канал.")
    import tg
    import youtube_api as Y
    if target == "yt" and not Y.ready():
        return Y.NOT_READY
    if target == "tg" and not tg.ready():
        return tg.NOT_READY
    m = re.search(r"(?:с\s+)?(?:названием|название|заголовком|заголовок)\s*[:—-]?\s*(.+?)(?:\s+(?:описание)\s*[:—-]?\s*(.+))?$", text, re.I | re.S)
    title, desc = (m.group(1).strip(" «»\"'."), (m.group(2) or "").strip()) if m else ("", "")
    q = text[:m.start()] if m else text
    q = WORDS.sub("", q, count=1)
    q = re.sub(r"\b(видео|ролик|шортс\w*|файл)\b|(на|в)\s+(ютуб\w*|youtube|телеграм\w*|telegram)(\s+канал\w*)?", " ", q, flags=re.I)
    path = find_video(q)
    if not path:
        return f"Не нашёл видео «{q.strip()}». Скажите точнее имя файла или пришлите полный путь."
    title = title or re.sub(r"[_]+", " ", path.stem)
    probs = check_file(path, "youtube" if target == "yt" else "telegram") + validate(
        "youtube" if target == "yt" else "telegram",
        {"title": title, "description": desc, "caption": (title + "\n\n" + desc).strip(), "privacy": CFG.get("youtube_privacy", "private")})
    if probs:
        return "Не спрашиваю «да», сначала поправьте:\n- " + "\n- ".join(probs)
    size = path.stat().st_size / 1e6
    where = "YouTube" if target == "yt" else f"Telegram-канал @{social.CFG['telegram_channel']}"
    state["pending"] = (f"опубликовать видео {path.name} в {where}", lambda: _start(target, path, title, desc),
                        time.time(), f"publish:{target}", "high")
    priv = f" (доступ: {CFG.get('youtube_privacy', 'private')})" if target == "yt" else ""
    return (f"Опубликовать в {where}{priv} файл «{path.name}» ({size:.0f} МБ) с названием «{title}»? "
            "Скажите «да» или «нет».")


# ---------- схема настроек площадок и проверка файлов ----------
SCHEMA = {
    "youtube": {"title_max": 100, "tags_chars": 500, "privacy": ("public", "unlisted", "private"), "madeForKids": bool,
                "category": "id категории строкой", "desc_max": 5000},
    "instagram": {"caption_max": 2200, "hashtags_max": 30, "aspects": ("1:1", "4:5", "9:16", "1.91:1"), "reel_max_sec": 900},
    "tiktok": {"caption_max": 2200, "duration_max_sec": 600},
    "telegram": {"caption_max": 1024},
}
LIMITS_MB = {"youtube": 262144, "instagram": 1024, "instagram_image": 8, "tiktok": 4096, "telegram": 2000}
MAGIC = {"mp4": lambda b: b[4:8] == b"ftyp", "mov": lambda b: b[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free"),
         "jpg": lambda b: b[:3] == b"\xff\xd8\xff", "png": lambda b: b[:8] == b"\x89PNG\r\n\x1a\n",
         "webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP"}
_EXT_KIND = {".mp4": "mp4", ".m4v": "mp4", ".mov": "mov", ".jpg": "jpg", ".jpeg": "jpg", ".png": "png", ".webp": "webp"}


def validate(platform: str, meta: dict) -> list[str]:
    """Список проблем (пусто — можно спрашивать «да»). meta: title, description, caption, tags, privacy, madeForKids, aspect, duration."""
    sc = SCHEMA.get(platform)
    if not sc:
        return [f"нет схемы для площадки «{platform}»"]
    bad = []
    cap = meta.get("caption") or meta.get("description") or ""
    if platform == "youtube":
        if len(meta.get("title") or "") > sc["title_max"]:
            bad.append(f"заголовок {len(meta['title'])} знаков, максимум {sc['title_max']}")
        if not (meta.get("title") or "").strip():
            bad.append("нет заголовка")
        tags = meta.get("tags") or []
        if len(",".join(tags) if isinstance(tags, list) else str(tags)) > sc["tags_chars"]:
            bad.append(f"теги длиннее {sc['tags_chars']} знаков")
        if meta.get("privacy", "private") not in sc["privacy"]:
            bad.append("privacy: public, unlisted или private")
        if "madeForKids" in meta and not isinstance(meta["madeForKids"], bool):
            bad.append("madeForKids должно быть да/нет")
        if len(meta.get("description") or "") > sc["desc_max"]:
            bad.append(f"описание длиннее {sc['desc_max']}")
    else:
        mx = sc["caption_max"]
        if len(cap) > mx:
            bad.append(f"подпись {len(cap)} знаков, максимум {mx}")
        if platform == "instagram":
            if len(re.findall(r"#\w+", cap)) > sc["hashtags_max"]:
                bad.append(f"хештегов больше {sc['hashtags_max']}")
            if meta.get("aspect") and meta["aspect"] not in sc["aspects"]:
                bad.append(f"соотношение {meta['aspect']} не подходит ({', '.join(sc['aspects'])})")
        if platform == "tiktok" and float(meta.get("duration") or 0) > sc["duration_max_sec"]:
            bad.append("TikTok: видео длиннее 10 минут")
    return bad


def check_file(path, platform: str) -> list[str]:
    """Магические байты (mp4/mov/jpg/png/webp) и размер по площадке."""
    p = Path(path).expanduser()
    if not p.is_file():
        return [f"файла нет: {p.name}"]
    kind = _EXT_KIND.get(p.suffix.lower())
    if not kind:
        return [f"формат {p.suffix} не принимаю (mp4, mov, jpg, png, webp)"]
    with p.open("rb") as fh:
        head = fh.read(16)
    bad = []
    if not MAGIC[kind](head):
        bad.append(f"«{p.name}» не похож на настоящий {kind}: расширение не совпадает с содержимым")
    mb = p.stat().st_size / 1e6
    lim = LIMITS_MB.get("instagram_image" if platform == "instagram" and kind in ("jpg", "png", "webp") else platform)
    if lim and mb > lim:
        bad.append(f"{p.name}: {mb:.0f} МБ, лимит {platform} {lim} МБ")
    return bad


def check_url(url: str) -> list[str]:
    """Публичная ссылка: security.safe_url + HEAD content-type (image/video)."""
    import security as S
    ok, why = S.safe_url(url)
    if not ok:
        return [f"ссылка не прошла проверку: {why}"]
    try:
        import httpx
        r = httpx.head(url, timeout=15, follow_redirects=False)
        ct = r.headers.get("content-type", "")
        if r.status_code >= 400:
            return [f"ссылка отвечает {r.status_code}"]
        if not re.match(r"(image|video)/|application/octet-stream", ct):
            return [f"по ссылке не медиа ({ct or 'без content-type'})"]
    except Exception as e:  # noqa: BLE001
        return [f"ссылка не открылась: {str(e)[:80]}"]
    return []


def handle(text: str, low: str, state: dict) -> str | None:
    if re.search(r"статус (публикац|загрузк)|(видео|ролик)\w* (уже )?(загрузил|опубликовал)\w*|(загрузил|опубликовал)\w*\s+ли", low):
        return status()
    if WORDS.match(low) and re.search(r"видео|ролик|шортс|\.mp4|\.mov|ютуб|youtube|телеграм|telegram|reels|рилс", low) \
            and not re.search(r"\b(с|из)\s+(ютуб\w*|youtube|интернет\w*)", low):
        return prepare(text, state)
    return None


def selftest() -> bool:
    import tempfile
    d = Path(tempfile.mkdtemp())
    mp4, fake, png = d / "a.mp4", d / "b.mp4", d / "c.png"
    mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 20)
    fake.write_bytes(b"not a video at all")
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 10)
    ok = [check_file(mp4, "youtube") == [], len(check_file(fake, "youtube")) == 1, check_file(png, "instagram") == [],
          "нет" in check_file(d / "none.mp4", "tiktok")[0]]
    ok.append(validate("youtube", {"title": "x" * 101}) and not validate("youtube", {"title": "ok", "tags": ["a"], "privacy": "private"}))
    ok.append(len(validate("instagram", {"caption": "#a " * 31})) == 1 and len(validate("telegram", {"caption": "x" * 1025})) == 1)
    ok.append(validate("tiktok", {"caption": "x", "duration": 700}) != [] and validate("nope", {}) != [])
    ok.append(validate("instagram", {"caption": "ok", "aspect": "16:9"}) != [])
    import security as S
    s_url = S.safe_url
    S.safe_url = lambda u, resolve=True: (False, "локальный адрес") if "127.0.0.1" in u else (True, "")
    try:
        ok.append(check_url("http://127.0.0.1/x.mp4")[0].startswith("ссылка не прошла"))
    finally:
        S.safe_url = s_url
    return all(ok)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    print("OK" if selftest() else "FAIL")

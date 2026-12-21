"""Автовыкладка: хозяин кладёт видео с телефона/iPad в папку → Альтрон делает шортс, обложку, название
и выкладывает на YouTube по одному с заданным интервалом.

Папки (любая):
  iCloud Drive / «Altron YouTube»                 — с iPhone/iPad: Файлы → iCloud Drive → Altron YouTube
  <папка Альтрона>/inbox/youtube    — на Mac
Готовые исходники переезжают в подпапку «Выложено», неудачные — в «Не получилось».

Команды (кириллица и латиница):
  «загружай, я выгрузил» [«каждые 30 минут» | «раз в час»]  → план → «да» → работа в фоне
  «статус выкладки» · «интервал 45 минут» · «стоп выкладка»
«Да» действует на видео в папке и на новые, что появятся в следующие 3 часа.
Каждое видео: целиком (≤3 мин) или лучший кусок (длиннее) → 9:16 1080×1920, субтитры по словам, заголовок-хук,
громкость (core/shorts.py) → обложка с крупным текстом → название/описание/теги (yt_channel.meta) →
загрузка через youtube-mcp-cli (core/yt_upload.py) с publish_at: YouTube сам откроет видео в своё время,
даже если Mac уснёт. Лимит проекта — 100 загрузок в сутки.

  venv/bin/python core/yt_autopost.py --worker | --status | --prepare <файл> (проба без загрузки)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parent.parent
ICLOUD = Path.home() / "Library/Mobile Documents/com~apple~CloudDocs/Altron YouTube"
LOCAL = ROOT / "inbox" / "youtube"
INBOXES = [ICLOUD, LOCAL]
WORK = ROOT / "shorts" / "autopost"
STATE_F = ROOT / "memory" / "youtube" / "autopost.json"
PID = ROOT / "cache" / "yt_autopost.pid"
LOG = ROOT / "logs" / "yt_autopost.log"
EXT = {".mp4", ".mov", ".m4v"}
APPROVAL_HOURS = 168  # «да» на выкладку действует 7 дней
DEFAULT_INTERVAL = 60
WHOLE_MAX = 180  # до 3 минут — Short целиком, не режем


def out(msg: str) -> None:
    print(f"{dt.datetime.now():%F %T} {msg}", flush=True)


def load() -> dict:
    try:
        return json.loads(STATE_F.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"interval_min": DEFAULT_INTERVAL, "approved_until": 0, "last_slot": "", "posted": [], "failed": []}


def save(st: dict) -> None:
    STATE_F.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_F.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE_F)


def notify(text: str) -> None:
    subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                    "-e", "end run", text[:200]], check=False, timeout=10)


def running() -> bool:
    import bg_health   # 21.12 аудит #377: номер чужого процесса после перезагрузки — не «уже работает»
    return bg_health.pid_alive(PID, "yt_autopost")


# ---------- папки ----------
def ensure_dirs() -> None:
    for d in INBOXES:
        try:
            (d / "Выложено").mkdir(parents=True, exist_ok=True)
            (d / "Не получилось").mkdir(parents=True, exist_ok=True)
        except OSError:
            pass


def scan() -> list[Path]:
    """Видео в папках (без подпапок). Файлы iCloud, ещё не скачанные на Mac, — просим скачать."""
    res = []
    for d in INBOXES:
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir(), key=lambda p: p.stat().st_mtime):
            if f.is_file() and f.suffix.lower() in EXT and not f.name.startswith((".", "._")):
                if os.stat(f).st_flags & getattr(stat, "SF_DATALESS", 0x40000000):
                    subprocess.run(["brctl", "download", str(f)], capture_output=True, timeout=60)
                    continue
                res.append(f)
    return res


def stable(f: Path, wait: float = 10) -> bool:
    """Файл докопирован (размер не меняется)."""
    a = f.stat().st_size
    time.sleep(wait)
    return f.exists() and f.stat().st_size == a and a > 100_000


def move(f: Path, sub: str) -> None:
    dst = f.parent / sub / f.name
    dst.parent.mkdir(exist_ok=True)
    if dst.exists():
        dst = dst.with_name(f"{f.stem}-{int(time.time())}{f.suffix}")
    shutil.move(str(f), dst)


# ---------- шортс, обложка, название ----------
def look(img: Path, more: list[Path] | None = None) -> str:
    """Что в кадре (марка/модель по логотипу и надписям). Днём Gemini (несколько кадров), ночью gemma3:4b."""
    import base64
    import httpx
    q = ("Это кадры из короткого видео про технику. Назови устройство(а): марка и точная модель — по логотипу, "
         "надписям на экране/коробке/ценнике и дизайну. Перепиши видимые цены. Коротко, по-русски. "
         "Если модель точно не видна — так и скажи, не выдумывай.")
    imgs = [img] + [x for x in (more or []) if x.exists()]
    if not 1 <= time.localtime().tm_hour < 7:  # днём — Gemini (облако), Mac не грузит gemma3:4b
        try:
            import llm_pool as P
            r = httpx.post(f"{P.GEMINI_URL}/chat/completions", timeout=120,
                           headers={"Authorization": f"Bearer {P._key('gemini.key')}"},
                           json={"model": P.GEMINI_MODEL, "max_tokens": 400, "messages": [{"role": "user", "content": [
                               {"type": "text", "text": q}] + [
                               {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,"
                                                                   + base64.b64encode(x.read_bytes()).decode()}}
                               for x in imgs]}]})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip()
        except Exception:  # noqa: BLE001
            pass
        try:   # Gemini в лимите — NVIDIA Nemotron VL через OpenRouter (бесплатно, облако)
            import llm_pool as P
            ans, _ = P.ask(P.OR_VISION, [{"role": "user", "content": [{"type": "text", "text": q}] + [
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,"
                                                    + base64.b64encode(x.read_bytes()).decode()}} for x in imgs]}],
                via="openrouter", max_tokens=1500, timeout=120)
            return ans.strip()
        except Exception:  # noqa: BLE001
            pass
    try:
        r = httpx.post("http://127.0.0.1:11434/api/chat", timeout=300, json={
            "model": "gemma3:4b", "stream": False, "keep_alive": 0, "messages": [{
                "role": "user", "content": q,
                "images": [base64.b64encode(img.read_bytes()).decode()]}]})
        return r.json()["message"]["content"].strip()
    except Exception:  # noqa: BLE001
        return ""


def ass_cover(text: str, path: Path) -> None:
    import shorts
    words, lines, cur = shorts.ass_clean(text).upper().split(), [], ""
    for w in words:  # 2–3 строки по ~14 символов
        if cur and len(cur) + len(w) > 14:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    body = "\\N".join(lines[:3])
    path.write_text(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        "Style: C,Arial Black,128,&H0000E5FF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,10,6,8,60,60,260,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        f"Dialogue: 0,0:00:00.00,0:00:05.00,C,,0,0,0,,{body}\n", encoding="utf-8")


def cover(video: Path, text: str, tmp: Path) -> Path:
    """Обложка 1080×1920: кадр с самым крупным лицом (или из первой трети) + крупный текст-хук."""
    import shorts
    dur = shorts.probe(video)["dur"]
    shots = []
    for k in range(6):
        t = dur * (0.1 + 0.8 * k / 5)
        img = tmp / f"c{k}.jpg"
        subprocess.run([shorts.FF, "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                        "-q:v", "2", str(img)], check=False)
        if img.exists():
            shots.append(img)
    best, area = (shots[1] if len(shots) > 1 else shots[0]), 0.0
    tool = shorts.TOOLS / "facecenter"
    if tool.exists():
        for line in subprocess.run([str(tool), *map(str, shots)], capture_output=True, text=True).stdout.splitlines():
            p = line.rsplit(" ", 2)
            if len(p) == 3 and p[1] != "-" and float(p[2]) > area:
                best, area = Path(p[0]), float(p[2])
    ass = tmp / "cover.ass"
    ass_cover(text, ass)
    dst = video.with_name("cover.jpg")
    shorts.run([shorts.FF, "-v", "error", "-y", "-i", str(best), "-vf",
                f"scale=1080:1920,eq=contrast=1.08:saturation=1.15,ass={ass.name}:fontsdir={shorts.FONT_DIR}",
                "-frames:v", "1", "-q:v", "3", str(dst)], cwd=tmp)
    return dst


def hook_text(title: str) -> str:
    t = re.sub(r"#\S+", "", title).strip(" -—|:")
    words = t.split()
    return " ".join(words[:6])[:42]


# ---------- умные субтитры (03.12): слышит Gemini, правит Claude, тайминг слов — от Whisper ----------
SUB_EDITORS = [("anthropic", "claude-opus-5-5"), ("anthropic", "claude-sonnet-5-5")]
HEAR_Q = ("Это речь продавца техники из Ташкента: узбекский разговорный с русскими словами. Запиши дословно, что он "
          "говорит, узбекской латиницей. Марки и модели пиши как принято (iPad Air, iPhone 15 Pro, Samsung). "
          "Не выдумывай: неразборчивое место помечай [?]. Верни только JSON: "
          '[{"s": секунда начала, "e": секунда конца, "t": "фраза"}].')
EDIT_Q = ("Ты редактор субтитров для Shorts магазина техники (Ташкент, узбекский разговорный, латиница). "
          "Ниже расшифровка речи по фразам, что видно в кадре и сырой текст Whisper (он часто бессмыслен — только для сверки). "
          "Исправь: марки и модели (сверяй с кадром), числа и цены цифрами, явные ошибки слуха, орфографию узбекской латиницы. "
          "Смысл и слова продавца не меняй, ничего не добавляй. Куски с [?] и бессмысленные слова убери. "
          "Времена s/e не трогай. Если связного текста нет — верни {\"ok\": false}. "
          'Верни только JSON: {"ok": true, "phrases": [{"s": 0, "e": 3, "t": "..."}]}.')


def _json_part(text: str, opener: str):
    a, b = text.find(opener), text.rfind("]" if opener == "[" else "}")
    return json.loads(text[a:b + 1]) if a >= 0 and b > a else None


def hear(src: Path, a: float, b: float, tmp: Path) -> list[dict]:
    """Gemini слушает звук клипа → фразы [{s, e, t}] (секунды от начала клипа)."""
    import base64
    import httpx
    import llm_pool as P
    import shorts
    mp3 = tmp / "hear.mp3"
    subprocess.run([shorts.FF, "-v", "error", "-y", "-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", str(src), "-vn",
                    "-ac", "1", "-ar", "16000", "-b:a", "48k", str(mp3)], check=True)
    r = httpx.post(f"{P.GEMINI_URL}/chat/completions", timeout=180,
                   headers={"Authorization": f"Bearer {P._key('gemini.key')}"},
                   json={"model": P.GEMINI_MODEL, "max_tokens": 4000, "messages": [{"role": "user", "content": [
                       {"type": "text", "text": HEAR_Q},
                       {"type": "input_audio", "input_audio": {
                           "data": base64.b64encode(mp3.read_bytes()).decode(), "format": "mp3"}}]}]})
    mp3.unlink(missing_ok=True)
    r.raise_for_status()
    ph = _json_part(r.json()["choices"][0]["message"]["content"], "[") or []
    return [{"s": float(x["s"]), "e": float(x["e"]), "t": str(x["t"]).strip()} for x in ph if str(x.get("t", "")).strip()]


def edit_subs(phrases: list[dict], seen: str, raw: str) -> list[dict] | None:
    """Claude правит текст. None — редактор недоступен (берём как услышал Gemini), [] — текст негодный."""
    import open_brain
    msg = [{"role": "user", "content": f"{EDIT_Q}\n\nВ КАДРЕ: {seen or '—'}\n\nWHISPER: {raw[:1500] or '—'}\n\n"
                                       f"ФРАЗЫ: {json.dumps(phrases, ensure_ascii=False)}"}]
    for prov, model in SUB_EDITORS:
        try:
            res = _json_part(open_brain._call(prov, model, msg, 4000, 0.2, 120), "{")
            if not res:
                continue
            if not res.get("ok"):
                return []
            return [{"s": float(x["s"]), "e": float(x["e"]), "t": str(x["t"]).strip()}
                    for x in res.get("phrases") or [] if str(x.get("t", "")).strip()]
        except Exception as e:  # noqa: BLE001
            out(f"  субтитры: {model} — {str(e)[:80]}")
    return None


def smart_subs(src: Path, c: dict, segs: list[dict], seen: str, tmp: Path) -> list[dict]:
    """Вместо сырых слов Whisper — проверенные фразы. Не получилось услышать → без субтитров (лучше, чем мусор)."""
    if os.environ.get("ALTRON_RAW_SUBS") or not segs:
        return segs
    a, b = c["start"], c["end"]
    try:
        phrases = hear(src, a, b, tmp)
    except Exception as e:  # noqa: BLE001
        out(f"  субтитры: не расслышал ({str(e)[:80]}) — ролик без субтитров")
        return []
    raw = " ".join(s["text"] for s in segs if s["end"] > a and s["start"] < b)
    fixed = edit_subs(phrases, seen, raw)
    if fixed is not None:
        phrases = fixed
    wh = [w for s in segs for w in s["words"] if a <= (w["s"] + w["e"]) / 2 < b]  # тайминг слов надёжен, текст — нет
    res, last = [], a
    for ph in phrases:
        text = re.sub(r"\[\?\]", " ", ph["t"])
        ws = [x for x in (re.sub(r"[,.;:…\"«»]+$|^[\"«»]+", "", w) for w in text.split()) if x]
        if not ws:
            continue
        s0, e0 = a + ph["s"], min(b, a + max(ph["e"], ph["s"] + 0.3))
        slot = [w for w in wh if s0 - 0.6 <= (w["s"] + w["e"]) / 2 < e0 + 0.6 and w["s"] >= last - 0.05]
        words = []
        for i, w in enumerate(ws):
            if len(slot) >= max(2, len(ws) // 2):  # ложимся на реальные слова речи
                k0, k1 = i * len(slot) // len(ws), max(i * len(slot) // len(ws), (i + 1) * len(slot) // len(ws) - 1)
                ts, te = slot[k0]["s"], slot[k1]["e"]
            else:                                    # Whisper тут пуст — делим фразу поровну
                s1 = max(s0, last)
                step = max(0.12, (e0 - s1) / len(ws))
                ts, te = s1 + i * step, s1 + (i + 1) * step
            ts = max(ts, words[-1]["s"] + 0.08 if words else last)
            words.append({"w": w, "s": round(ts, 2), "e": round(max(te, ts + 0.1), 2)})
        last = words[-1]["e"]
        res.append({"start": words[0]["s"], "end": last, "text": " ".join(ws), "words": words})
    allw = [w for s_ in res for w in s_["words"]]
    for i, w in enumerate(allw[:-1]):  # слова строго по порядку и без наложений
        nx = allw[i + 1]
        nx["s"] = round(max(nx["s"], w["s"] + 0.08), 2)
        w["e"] = round(min(max(w["e"], w["s"] + 0.05), nx["s"]), 2)
        nx["e"] = max(nx["e"], nx["s"] + 0.1)
    for s_ in res:
        s_["start"], s_["end"] = s_["words"][0]["s"], s_["words"][-1]["e"]
    if not res:
        out("  субтитры: связного текста нет — ролик без субтитров")
    return res


def prepare(src: Path) -> dict:
    """Исходник → shorts/autopost/<имя>/short.mp4 + cover.jpg + meta.json (без загрузки)."""
    import shorts
    import yt_channel
    t0 = time.time()
    name = re.sub(r"[^\w\-]+", "_", src.stem)[:60]
    dst = WORK / name
    dst.mkdir(parents=True, exist_ok=True)
    tmp = ROOT / "cache" / "autopost" / name
    tmp.mkdir(parents=True, exist_ok=True)
    info = shorts.probe(src)
    info["bars"] = shorts.black_bars(src, info)
    try:
        segs = shorts.transcribe(src, tmp, "uz")["segments"]
    except Exception as e:  # noqa: BLE001 — нет звуковой дорожки и т.п.
        out(f"  речь не распознана: {e}")
        segs = []
    dur = info["dur"]
    if dur <= WHOLE_MAX or not segs:
        c = {"id": 1, "start": 0.0, "end": min(dur, WHOLE_MAX), "text": " ".join(s["text"] for s in segs)}
        cands = [c]
    else:
        cands = shorts.candidates(segs, dur) or [{"id": 1, "start": 0.0, "end": 60.0, "text": ""}]
    if any(x["text"] for x in cands):
        shorts.score(cands)
    c = max(cands, key=lambda x: x.get("total", 0))
    # что в кадре — всегда: речь (Whisper, узбекский) путает марки («Vamil vs Okele» вместо iPad Pro)
    a, b = c["start"], c["end"]
    frames = []
    for i, f in enumerate((0.15, 0.4, 0.65, 0.9)):
        fr = tmp / f"look{i}.jpg"
        subprocess.run([shorts.FF, "-v", "error", "-y", "-ss", f"{a + (b - a) * f:.1f}", "-i", str(src), "-frames:v", "1",
                        "-vf", "scale=720:-2", str(fr)], check=False)
        frames.append(fr)
    seen = look(frames[0], frames[1:]) if frames[0].exists() else ""
    segs = smart_subs(src, c, segs, seen, tmp)  # 03.12: слышит Gemini, правит Claude
    if segs and segs[0].get("words") and not os.environ.get("ALTRON_RAW_SUBS"):
        c["text"] = " ".join(x["text"] for x in segs)  # чистая речь — и для названия
    if not c["text"]:
        c["title"] = ""
    about = (f"В КАДРЕ (надёжнее речи; марку и модель бери отсюда или из имени файла, не из речи): {seen}\n"
             f"Речь (авто-распознавание, марки часто искажены): {c['text']}")
    m = yt_channel.meta({"title": "" if seen else c.get("title", ""), "text": about}, src.stem)
    c["title"] = hook_text(m["title"]) if seen else (c.get("title") or hook_text(m["title"]))
    video = dst / "short.mp4"
    shorts.render(src, info, c, segs, video, tmp)
    cov = cover(video, hook_text(c["title"] or m["title"]), tmp)
    item = {"source": str(src), "name": src.name, "file": str(video), "cover": str(cov), **m,
            "start": c["start"], "end": c["end"], "secs": round(time.time() - t0)}
    (dst / "meta.json").write_text(json.dumps(item, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    out(f"  готово за {item['secs']} с: «{m['title']}»")
    return item


# ---------- загрузка ----------
def upload(item: dict, publish_at: str, dry: bool = False) -> str:
    import yt_upload as U
    cmd = [U.NODE, str(U.CLI), "upload-video", "--video-path", item["file"], "--title", item["title"][:100],
           "--description", re.sub(r"[<>]", "", item["description"])[:4500], "--made-for-kids=false",
           "--category-id", "28", "--publish-at", publish_at, "--account", U.MAIN_ACCOUNT, "--confirm", "--json"]
    for t in item.get("tags", [])[:15]:
        cmd += ["--tags", t]
    if Path(item["cover"]).exists() and os.path.getsize(item["cover"]) < 2_000_000:
        cmd += ["--thumbnail-path", item["cover"]]
    cmd += ["--dry-run"] if dry else ["--wait"]
    r = subprocess.run(cmd, capture_output=True, text=True, env=U.env(), timeout=1800)
    raw = r.stdout.strip()
    if dry:
        return raw[-1500:] or r.stderr[-800:]
    mm = re.search(r'"(?:videoId|video_id)"\s*:\s*"([\w-]{11})"', raw) or re.search(r"youtu\.be/([\w-]{11})", raw)
    if r.returncode != 0 or not mm:
        err = re.sub(r"(ya29\.|1//)[\w.-]+", "***", (r.stderr or raw)[-300:])
        raise RuntimeError(f"код {r.returncode}: {err.strip()}")
    vid = mm.group(1)
    up = U.done()
    up[item["file"]] = {"id": vid, "url": f"https://youtu.be/{vid}", "privacy": f"по расписанию {publish_at}",
                        "title": item["title"], "at": time.strftime("%F %T")}
    U.DONE.parent.mkdir(parents=True, exist_ok=True)
    U.DONE.write_text(json.dumps(up, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"https://youtu.be/{vid}"


MAX_PER_DAY, MIN_INTERVAL, DAY_FROM, DAY_TO = 6, 120, 10, 22   # 03.12: 57 Shorts за день = спам для YouTube


def _base(name: str) -> str:
    """Имя файла без расширения и хвостов копии: «IMG_3191 2.MOV», «IMG_3155_2», «clip (1)», «clip copy»."""
    n = Path(name).stem.lower()
    # 21.12 (замечание аудита rel): «_1» в «IMG_1» — номер, а не копия; «_N» срезаем только после цифры (IMG_3155_2)
    return re.sub(r"( \d|(?<=\d)[_-]\d|\s*\(\d+\)|[ _-]copy|[ _-]копия)$", "", n).strip()


def _norm_title(t: str) -> str:
    return re.sub(r"[^\w]+", " ", re.sub(r"#\w+", "", t.lower())).strip()


def duplicate(st: dict, name: str = "", title: str = "") -> bool:
    """Такой ролик уже выкладывали: то же имя файла (копия) или то же название."""
    for x in st.get("posted", []):
        if name and _base(x.get("name", "")) == _base(name):
            return True
        if title and _norm_title(x.get("title", "")) == _norm_title(title):
            return True
    return False


def next_slot(st: dict) -> dt.datetime:
    """Следующее время выхода: не чаще MIN_INTERVAL минут, не больше MAX_PER_DAY в день, только днём."""
    now = dt.datetime.now().astimezone()
    soon = now + dt.timedelta(minutes=3)
    cap = int(st.get("max_per_day", MAX_PER_DAY))
    step = max(int(st.get("interval_min", DEFAULT_INTERVAL)), int(st.get("min_interval", MIN_INTERVAL)))
    try:
        slot = max(soon, dt.datetime.fromisoformat(st["last_slot"]) + dt.timedelta(minutes=step))
    except (KeyError, ValueError):
        slot = soon
    per_day: dict = {}
    for x in st.get("posted", []):
        per_day[x.get("at", "")[:10]] = per_day.get(x.get("at", "")[:10], 0) + 1
    for _ in range(400):
        if slot.hour < DAY_FROM:
            slot = slot.replace(hour=DAY_FROM, minute=0, second=0, microsecond=0)
        if slot.hour >= DAY_TO or per_day.get(slot.strftime("%F"), 0) >= cap:
            slot = (slot + dt.timedelta(days=1)).replace(hour=DAY_FROM, minute=0, second=0, microsecond=0)
            continue
        break
    return slot


TEMP_TRIES = 3          # 21.12 аудит #364: столько повторов при временном сбое, потом «Не получилось»
TEMP_PAUSE = 600


def fail_kind(e: BaseException) -> str:
    """stop — квота/вход (ждать человека или сутки); temp — сеть, 429, 5xx (повторить); bad — сам файл/обработка."""
    s = f"{type(e).__name__}: {e}"
    if re.search(r"quotaExceeded|dailyLimit|quota|invalid_grant|код 4\b", s, re.I):
        return "stop"
    if isinstance(e, (TimeoutError, ConnectionError)) or re.search(
            r"\b429\b|rateLimit|userRateLimit|backendError|\b50[0234]\b|timed? ?out|timeout|Connection|"
            r"temporar|Network|SSL|reset by peer|BrokenPipe|RemoteDisconnected|ServiceUnavailable", s, re.I):
        return "temp"
    return "bad"


def worker() -> None:
    if running():
        sys.exit("уже работает")
    PID.write_text(str(os.getpid()))
    try:   # nice уже выставлен сторожем / песочница не даёт — не падаем
        os.nice(10)
    except OSError:
        pass
    ensure_dirs()
    out("автовыкладка: старт")
    try:
        while True:
            st = load()
            if time.time() > st.get("approved_until", 0) or st.get("stop"):
                out("разрешение закончилось — выхожу")
                break
            files = scan()
            if not files:
                time.sleep(60)
                continue
            f = files[0]
            size0 = f.stat().st_size
            if not stable(f):
                # 21.12 аудит #363: крошечный файл, который не растёт, — не видео; иначе он вечно стоит первым в очереди
                if f.exists() and f.stat().st_size == size0 <= 100_000:
                    out(f"слишком маленький файл: {f.name}")
                    move(f, "Не получилось")
                continue
            if duplicate(load(), name=f.name):          # 03.12: копии («IMG_3191 2.MOV») не выкладывать
                out(f"дубль по имени: {f.name}")
                move(f, "Дубли")
                continue
            try:   # 21.12 аудит #344: квота YouTube общая с каналом истории (тот же client.json) — общий счётчик за сутки
                import yt_upload as _U
                if _U.shared_uploads_24h() >= _U.SHARED_MAX_24H:
                    out("общий лимит загрузок YouTube за сутки (оба канала) — жду час")
                    time.sleep(3600)
                    continue
            except Exception:  # noqa: BLE001
                pass
            out(f"беру {f.name}")
            try:
                item = prepare(f)
                st = load()
                if duplicate(st, title=item["title"]):
                    out(f"дубль по названию: {item['title']}")
                    move(f, "Дубли")
                    continue
                slot = next_slot(st)
                url = upload(item, slot.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            except Exception as e:  # noqa: BLE001
                out(f"  ошибка: {e}")
                st = load()
                kind = fail_kind(e)
                retry = st.setdefault("retry", {})
                n = retry[f.name] = retry.get(f.name, 0) + 1
                # 21.12 аудит #364: временный сбой (сеть, 429, 5xx) и квота/вход — файл остаётся в папке, повтор позже
                keep = kind == "stop" or (kind == "temp" and n <= TEMP_TRIES)
                if not keep:
                    st["failed"].append({"name": f.name, "error": str(e)[:300], "at": time.strftime("%F %T")})
                    retry.pop(f.name, None)
                save(st)
                if not keep:
                    move(f, "Не получилось")
                if kind == "stop":
                    notify(f"Выкладка остановлена: {str(e)[:120]}. Скажите «перелогинь ютуб» или подождите сутки.")
                    break
                if keep:
                    out(f"  временный сбой — повтор через {TEMP_PAUSE // 60} мин ({n}/{TEMP_TRIES})")
                    time.sleep(TEMP_PAUSE)
                    continue
                notify(f"Не получилось: {f.name} — {str(e)[:100]}")
                continue
            st = load()
            st["last_slot"] = slot.isoformat()
            st.get("retry", {}).pop(f.name, None)
            st["posted"].append({"name": f.name, "title": item["title"], "url": url, "at": slot.strftime("%F %H:%M"),
                                 "cover": item["cover"]})
            save(st)
            move(f, "Выложено")
            out(f"  загружено {url}, откроется {slot:%H:%M}")
            notify(f"{slot:%H:%M} выйдет: «{item['title'][:60]}»")
    finally:
        PID.unlink(missing_ok=True)


def start_worker() -> None:
    with LOG.open("a", encoding="utf-8") as fh:
        subprocess.Popen([sys.executable, "-u", str(Path(__file__)), "--worker"], stdout=fh, stderr=subprocess.STDOUT,
                         cwd=str(ROOT), start_new_session=True)


# ---------- команды ----------
TRIGGER = re.compile(r"(загружай|выкладывай|выкладыват\w*|публикуй|zagru[zj]h?a[iy]|v[iy]?kla[dt][iy]?v\w*|vykladyv\w*|joyla"
                     r"|(провер\w*|prover\w*|посмотри|posmotri)\s+(в\s+|v\s+)?(icloud|айклауд|папк\w*|papk\w*))"
                     r"|\b(я\s+|ya\s+)?(выгрузил|загрузил|скинул|закинул|выложил|вложил|v[iy]gruzil|zagruzil|skinul|zakinul|v[iy]lo[zj]h?il|vlo[zj]h?il)\b", re.I)
INTERVAL = re.compile(r"(?:кажд\w*|через|раз\s+в|интервал\w*|har|ka[zj]h?d\w*|kajd\w*|cherez|raz\s+v|interval\w*)\s*(\d+)?\s*"
                      r"(мин\w*|minut\w*|daqiqa\w*|час\w*|chas\w*|soat\w*)", re.I)


def interval_of(low: str) -> int | None:
    """Интервал в минутах из любой фразы: «каждые 5 минут», «между ними 5 минут», «5 min», «раз в час»,
    «полчаса», «har 10 daqiqada», «1,5 часа». None — если время не названо."""
    low = low.lower()
    if re.search(r"полтора\s+час|poltora\s+chas|bir yarim soat|an hour and a half", low):
        return 90
    if re.search(r"пол\s*часа|polchas|polchaso|yarim soat|half an hour", low):
        return 30
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*-?\s*(мин\w*|м\b|min\w*|daqiqa\w*|час\w*|ч\b|chas\w*|soat\w*|hour\w*|h\b)", low)
    if m:
        n = float(m.group(1).replace(",", "."))
        hours = re.match(r"(час|ч|chas|soat|hour|h)", m.group(2))
        return max(1, round(n * 60 if hours else n))
    if re.search(r"(раз\s+в|каждый|кажд\w*|raz\s+v|ka[zj]h?d\w*|every|har)\s+(час|chas|soat|hour)", low):
        return 60
    return None


def status() -> str:
    st = load()
    files = scan()
    lines = [f"Автовыкладка: {'работает' if running() else 'остановлена'}, интервал {__import__('ru_plural').pl(st.get('interval_min') or 0, 'минута', 'минуты', 'минут')}."]
    if files:
        lines.append(f"В папке ждут: {len(files)} видео.")
    for p in st["posted"][-5:]:
        lines.append(f"• {p['at']} — {p['title'][:60]} {p['url']}")
    if st["failed"][-3:]:
        lines.append("Не получилось: " + "; ".join(f"{x['name']} ({x['error'][:60]})" for x in st["failed"][-3:]))
    return "\n".join(lines)


TOPIC = re.compile(r"ютуб|youtube|yutub|icloud|айклауд|облак|папк|papk|видео|video|ролик|rolik|шортс|short|выклад|vyklad|"
                   r"загруз|zagruz|выложен|канал|kanal|очеред|ochered|сколько|skolko|nechta|qancha", re.I)


def brief() -> str:
    """Для мозга: что сейчас в папке и с выкладкой (без скачивания из iCloud)."""
    st = load()
    lines = [f"Папка iCloud Drive «Altron YouTube» на этом Mac (ты её видишь сам). Автовыкладка: "
             f"{'работает' if running() else 'остановлена'}, интервал {st.get('interval_min')} мин."]
    for d in INBOXES:
        if not d.is_dir():
            continue
        vids = [f for f in d.iterdir() if f.is_file() and f.suffix.lower() in EXT and not f.name.startswith(".")]
        cloud = [f for f in vids if os.stat(f).st_flags & getattr(stat, "SF_DATALESS", 0x40000000)]
        done = [f for f in (d / "Выложено").glob("*") if f.suffix.lower() in EXT] if (d / "Выложено").is_dir() else []
        bad = [f for f in (d / "Не получилось").glob("*") if f.suffix.lower() in EXT] if (d / "Не получилось").is_dir() else []
        if vids or done or bad:
            lines.append(f"{d.name}: ждут выкладки {len(vids)} видео" + (f" (ещё качаются из iCloud: {len(cloud)})" if cloud else "")
                         + f", уже выложено {len(done)}, не получилось {len(bad)}.")
            if vids:
                lines.append("Ждут: " + ", ".join(f.name for f in sorted(vids, key=lambda f: f.stat().st_mtime)[:15]))
    for x in st.get("posted", [])[-3:]:
        lines.append(f"Выложено {x['at']}: {x['title'][:60]} {x['url']}")
    for x in st.get("failed", [])[-2:]:
        lines.append(f"Ошибка: {x['name']} — {x['error'][:80]}")
    return "\n".join(lines)


def command(text: str, state: dict) -> str | None:
    import yt_upload as U
    low = text.lower().strip(" .!?")
    low = re.sub(r"^(альтрон|altron)[,.!\s]*", "", low)
    if re.fullmatch(r"(статус|status)\s+(выкладки|автовыкладки|vykladki|zagruzki)|что\s+в\s+очереди\s+на\s+ютуб|"
                    r"(сколько|skolko|nechta|qancha)\s+(видео|video|роликов|rolikov|шортс\w*)(\s+(в\s+папке|v\s+papke|в\s+icloud|v\s+icloud|ждут|осталось|ostalos))?|"
                    r"что\s+в\s+папке|chto\s+v\s+papke", low):
        return status()
    if re.fullmatch(r"(стоп|останови|stop|ostanovi)\s+(выкладк\w*|автовыкладк\w*|vykladk\w*|zagruzk\w*)", low):
        st = load()
        st["stop"], st["approved_until"] = True, 0
        save(st)
        return ("Останавливаю выкладку. Уже загруженные видео YouTube выпустит по расписанию — "
                "их можно отменить в YouTube Studio → Контент.")
    m = re.fullmatch(r"(интервал|interval)\s+(\d+)\s*(мин\w*|minut\w*|час\w*|chas\w*)", low)
    if m:
        st = load()
        st["interval_min"] = int(m.group(2)) * (60 if m.group(3).startswith(("час", "chas")) else 1)
        save(st)
        return f"Интервал: {__import__('ru_plural').pl(st['interval_min'], 'минута', 'минуты', 'минут')}. Для следующих видео."
    pend = state.get("pending")
    retime = bool(pend and len(pend) > 3 and pend[3] == "publish:yt-autopost" and interval_of(low))
    if not retime and (not TRIGGER.search(low) or re.search(r"шортс|short|файл|модел|приложени|программ", low)):
        return None
    ensure_dirs()
    if not U.ready():
        return U.NOT_READY
    st = load()
    iv = interval_of(low) or int(st.get("interval_min", DEFAULT_INTERVAL))
    files = scan()
    first = next_slot({**st, "interval_min": iv})
    plan = (f"Выложу на YouTube видео из папки «Altron YouTube» (iCloud) — сейчас там {len(files)} шт."
            f" — и новые, что появятся в ближайшие {APPROVAL_HOURS // 24} дн.\n"
            f"• каждое: шортс 9:16 с субтитрами, обложка, название и теги — сам;\n"
            f"• публично, по одному каждые {iv} мин, первое ~в {first:%H:%M};\n• не для детей.\n"
            "Выкладываю? Скажите «да» или «нет».")
    if not files:
        plan = (f"В папке «Altron YouTube» (iCloud Drive) пока нет видео. Положите их туда с телефона "
                f"(Файлы → iCloud Drive → Altron YouTube) — и скажите «да», я начну, как только они появятся.\n" + plan)

    def go() -> str:
        s = load()
        s.update(interval_min=iv, approved_until=time.time() + APPROVAL_HOURS * 3600, stop=False)
        save(s)
        if not running():
            start_worker()
        return f"Начал. Буду выкладывать каждые {iv} мин; про каждое видео пришлю уведомление. «Статус выкладки» — что сделано."
    state["pending"] = (f"выкладывать видео из папки на YouTube каждые {iv} мин", go, time.time(),
                        "publish:yt-autopost", "high")
    return plan


if __name__ == "__main__":
    if "--worker" in sys.argv:
        try:   # nice уже выставлен сторожем / песочница не даёт — не падаем
            os.nice(10)  # монтаж и ffmpeg уступают голосу и остальному Mac
        except OSError:
            pass
        worker()
    elif "--prepare" in sys.argv:
        it = prepare(Path(sys.argv[sys.argv.index("--prepare") + 1]).expanduser())
        print(json.dumps(it, ensure_ascii=False, indent=1))
        if "--dry" in sys.argv:
            print(upload(it, (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         dry=True))
    else:
        ensure_dirs()
        print(status())

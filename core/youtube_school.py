"""YouTube-школа Альтрона: сам находит и изучает видео, готовит данные для дообучения.

Темы: история, наука, техника, программирование + интересы хозяина (config.yaml → interests).
Для каждого видео: конспект (altron.study → memory/notes + долгая память) и 5–10 учебных пар
«вопрос → подробный ответ» в memory/training/youtube-<дата>.jsonl.

Запуск:
  venv/bin/python core/youtube_school.py --once история,наука,программирование   # по видео на тему
  venv/bin/python core/youtube_school.py --daemon                               # работать всегда
  nohup venv/bin/python -u core/youtube_school.py --daemon >> logs/youtube_school.log 2>&1 &
  venv/bin/python core/youtube_school.py --status                               # прогресс
Настройки: config/youtube_school.yaml. Видео не хранятся — только текст.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import altron as A  # noqa: E402
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = A.ROOT
SCFG = yaml.safe_load((ROOT / "config" / "youtube_school.yaml").read_text(encoding="utf-8"))
LIM, BR, WATCH, QA = SCFG["limits"], SCFG["brain"], SCFG["watch"], SCFG["qa"]
STATE_F = A.KNOW / "youtube_school.json"
REPORT = A.REPORTS / "youtube_school.md"
TRAIN = A.MEM / "training"
PID = ROOT / "cache" / "youtube_school.pid"
SYSTEM = f"Ты Альтрон, личный ИИ {OWN.name('gen')}."
LANGS = ("ru", "uz", "en")


def out(msg: str) -> None:
    print(f"{dt.datetime.now():%F %T} {msg}", flush=True)


def is_night() -> bool:
    a, b = LIM["night"]
    return a <= dt.datetime.now().hour < b


def allowed(mode: str) -> bool:
    return mode == "always" or (mode == "night" and is_night())


# ---------- состояние ----------
def load() -> dict:
    if STATE_F.exists():
        return json.loads(STATE_F.read_text(encoding="utf-8"))
    return {"days": {}, "topic_i": 0, "query_i": {}, "skipped": [], "videos": []}


def save(st: dict) -> None:
    tmp = STATE_F.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE_F)


def today_count(st: dict, part: str = "all") -> int:
    d = st["days"].get(str(dt.date.today()), {})
    return d.get(part, 0)


def topics() -> dict[str, list[str]]:
    t = {k: list(v) for k, v in SCFG["topics"].items()}
    interests = A.CFG.get("interests") or []
    if interests:
        t["интересы хозяина"] = [f"{i} разбор" for i in interests]
    return t


# ---------- мозг под присмотром: лимиты, офлайн, метка в журнале ----------
class BrainBusy(Exception):
    """Облачный мозг упёрся в лимит, а офлайн-мозг мучить нельзя — ждём."""


_EVENTS: list[dict] = []
_ORIG_LOG, _ORIG_LLM, _ORIG_READ = A.log, A.llm, A.read_source
_LAST = {"title": "", "text": ""}


def _log(kind: str, **data) -> None:
    _EVENTS.append({"kind": kind, **data})
    _ORIG_LOG(kind, src="youtube_school", **data)


def _llm(messages, max_tokens: int = 1200, temperature: float = 0.4) -> str:
    """Конспекты: без Groq (он только для живых запросов хозяина) — FreeLLMAPI → Gemini → OpenRouter → ночью Ollama."""
    import open_brain
    try:
        res, model = open_brain.chat("notes", messages, max_tokens=max_tokens, temperature=temperature, log=out)
    except open_brain.Busy as e:
        raise BrainBusy(f"облачный мозг занят: {e}") from e
    _ORIG_LOG("llm", src="youtube_school", smart=True, model=model, prompt=messages[-1]["content"][:120])
    return res


def _read_source(src: str):
    title, text = _ORIG_READ(src)
    text = text[:LIM["max_chars"]]
    _LAST.update(title=title, text=text)
    return title, text


def _frames(url: str, n: int = 6) -> str:
    return _ORIG_FRAMES(url, n) if allowed(WATCH.get("frames", "never")) else ""


_ORIG_FRAMES = A.video_frames
A.log, A.llm, A.read_source, A.video_frames = _log, _llm, _read_source, _frames
A.say = lambda text: out(f"Альтрон: {text}")


def owner_busy() -> bool:
    """Хозяин говорил с Альтроном в последние минуты (по общему журналу)."""
    f = A.LOGS / f"{dt.date.today()}.jsonl"
    if not f.exists():
        return False
    with f.open("rb") as fh:
        fh.seek(max(0, f.stat().st_size - 20000))
        lines = fh.read().decode("utf-8", "ignore").splitlines()[1:]
    now = dt.datetime.now()
    for line in reversed(lines):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("src") == "youtube_school" or r.get("kind") not in ("llm", "latency", "voice_first", "chat"):
            continue
        return (now - dt.datetime.fromisoformat(r["t"])).total_seconds() < 180
    return False


# ---------- поиск видео ----------
def ytdlp_json(args: list[str], timeout: int = 180) -> dict:
    r = subprocess.run([str(A.YTDLP), *args, "-J"], capture_output=True, text=True, timeout=timeout)
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {}


def candidates(query: str, seen: set[str], n: int = 12) -> list[dict]:
    entries = ytdlp_json([f"ytsearch{n}:{query}", "--flat-playlist"]).get("entries") or []
    res = []
    for e in entries:
        url = f"https://www.youtube.com/watch?v={e.get('id')}"
        dur = e.get("duration") or 0
        if not e.get("id") or url in seen or e.get("live_status") in ("is_live", "is_upcoming"):
            continue
        if not LIM["min_minutes"] * 60 <= dur <= LIM["max_minutes"] * 60:
            continue
        res.append({"url": url, "title": e.get("title", ""), "dur": dur, "views": e.get("view_count") or 0})
    return res


def check(c: dict) -> dict | None:
    """Полные данные видео: язык, субтитры. Возвращает оценку или None (не подходит)."""
    info = ytdlp_json(["--no-playlist", "--skip-download", c["url"]], timeout=120)
    if not info:
        return None
    lang = (info.get("language") or "")[:2]
    subs = {k[:2] for k in (info.get("subtitles") or {}) if k[:2] in LANGS}
    auto = {k.split("-")[0][:2] for k in (info.get("automatic_captions") or {}) if k.endswith("-orig")}
    has_text = bool(subs) or (lang in LANGS and (lang in auto or info.get("automatic_captions")))
    if not has_text and not allowed(WATCH.get("whisper", "night")):
        return None
    score = (3 if subs else 0) + (2 if lang in LANGS else 0) + (1 if has_text else 0) \
        + min(3, len(str(c["views"])) - 3) / 3
    return {**c, "lang": lang or "?", "subs": bool(has_text), "channel": info.get("channel", ""), "score": score}


def pick(topic: str, st: dict, seen: set[str]) -> dict | None:
    qs = topics()[topic]
    for _ in range(len(qs)):
        i = st["query_i"].get(topic, 0) % len(qs)
        st["query_i"][topic] = i + 1
        cands = [c for c in candidates(qs[i], seen) if c["url"] not in st["skipped"]]
        good = [g for g in (check(c) for c in cands[:4]) if g]
        if good:
            best = max(good, key=lambda g: g["score"])
            best["query"] = qs[i]
            return best
        out(f"  «{qs[i]}»: подходящих видео нет")
    return None


# ---------- учебные пары ----------
def make_pairs(title: str, text: str, note: str) -> list[dict]:
    prompt = (
        f"Видео: «{title}».\n\nКонспект:\n{note[:3500]}\n\nТекст видео (фрагмент):\n{text[:4000]}\n\n"
        f"Составь {QA['min_pairs']}–{QA['max_pairs']} учебных пар «вопрос → ответ» по-русски для обучения ИИ "
        "общим знаниям по этой теме. Правила:\n"
        "- вопрос — как его задал бы живой человек, самостоятельный (без «в видео», «автор»);\n"
        "- ответ — подробный и правильный, 3–7 предложений, объясняет «почему» и «как»;\n"
        "- только проверенные факты; рекламу пропускай; гипотезу называй гипотезой; можешь дополнить общеизвестным;\n"
        "- без Markdown-заголовков.\n"
        'Верни ТОЛЬКО JSON-массив: [{"q": "...", "a": "..."}, ...]')
    import open_brain  # обучающие данные — только открытые модели (FreeLLMAPI qwen/gpt-oss/llama/mistral, Ollama)
    try:
        raw, teacher = open_brain.chat("data", [
            {"role": "system", "content": "Ты опытный преподаватель. Пишешь по-русски, точно."},
            {"role": "user", "content": prompt}], max_tokens=3000, temperature=0.3, timeout=240, log=out)
    except open_brain.Busy as e:
        raise BrainBusy(f"открытые модели заняты: {e}") from e
    m = re.search(r"\[.*\]", raw, re.S)
    try:
        items = json.loads(m.group(0)) if m else []
    except json.JSONDecodeError:
        items = []
    if not isinstance(items, list) or not items:  # без скобок или оборвался — берём целые пары по одной
        items = []
        for one in re.findall(r"\{[^{}]*\}", raw):
            try:
                items.append(json.loads(one))
            except json.JSONDecodeError:
                pass
    items = [it for it in items if isinstance(it, dict)]
    pairs = []
    for it in items:
        q, a = str(it.get("q", "")).strip(), str(it.get("a", "")).strip()
        if len(q) < 10 or len(a) < 80 or re.search(r"\b(в (этом )?видео|автор(а|у)? (видео|канала))\b", q, re.I):
            continue
        pairs.append({"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q},
                                   {"role": "assistant", "content": a}], "score": 9, "day": "youtube",
                      "teacher": teacher})
    return pairs[:QA["max_pairs"]]


def clean_tmp() -> None:
    for d in ("yt", "frames"):
        p = ROOT / "cache" / d
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)


# ---------- одно видео ----------
def learn(topic: str, st: dict) -> dict | None:
    t0 = time.time()
    if st.get("pending"):  # видео изучено, а пары не успели (мозг был занят) — доделать
        v = st["pending"][0]
        out(f"[{v['topic']}] доделываю учебные пары: {v['title']}")
        # hunt-e HE1: текст конспекта — в «note_text», имя файла остаётся в «note» (раньше pop убирал «note» → KeyError в report)
        nt = v.pop("note_text") if "note_text" in v else v.pop("note", "")
        v.setdefault("note", "")
        return finish(st, v, v.pop("text", ""), nt, t0, pending=True)
    seen = A.studied_sources() | {v["url"] for v in st["videos"]}
    v = pick(topic, st, seen)
    save(st)
    if not v:
        return None
    out(f"[{topic}] {v['title']} ({v['dur'] // 60} мин, {v['channel']}, язык {v['lang']})")
    _LAST.update(title="", text="")
    try:
        res = A.study(v["url"])
    finally:
        clean_tmp()
    out(f"  {res.splitlines()[0][:200]}")
    if not res.startswith("Изучил"):
        st["skipped"].append(v["url"])
        save(st)
        return None
    m = re.search(r"memory/notes/(\S+?\.md)", res)
    note_path = A.NOTES / m.group(1) if m else None
    note = note_path.read_text(encoding="utf-8") if note_path and note_path.exists() else ""
    rec = {"date": "", "topic": topic, "title": _LAST["title"] or v["title"], "url": v["url"],
           "channel": v["channel"], "minutes": v["dur"] // 60, "lang": v["lang"],
           "note": note_path.name if note_path else "", "pairs": 0, "secs": 0}
    return finish(st, rec, _LAST["text"][:4000], note[:3500], t0)


def finish(st: dict, rec: dict, text: str, note: str, t0: float, pending: bool = False) -> dict:
    try:
        pairs = make_pairs(rec["title"], text, note)
    except BrainBusy:
        if not pending:
            st.setdefault("pending", []).append({**rec, "text": text, "note_text": note})
            save(st)
        else:
            rec.update(text=text, note_text=note)
        raise
    if pending:
        st["pending"].pop(0)
    tf = TRAIN / f"youtube-{dt.date.today()}.jsonl"
    with tf.open("a", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    rec.update(date=str(dt.datetime.now().replace(microsecond=0)), pairs=len(pairs),
               secs=rec["secs"] + round(time.time() - t0))
    st["videos"].append(rec)
    day = st["days"].setdefault(str(dt.date.today()), {"all": 0, "day": 0, "night": 0})
    day["all"] += 1
    day["night" if is_night() else "day"] += 1
    save(st)
    out(f"  учебных пар: {len(pairs)} → {tf.name}; заняло {rec['secs'] // 60} мин {rec['secs'] % 60} с")
    report(st)
    return rec


# ---------- отчёт ----------
def report(st: dict, status: str = "") -> None:
    vids = st["videos"]
    pairs = sum(v["pairs"] for v in vids)
    by_topic: dict[str, int] = {}
    for v in vids:
        by_topic[v["topic"]] = by_topic.get(v["topic"], 0) + 1
    files = sorted(TRAIN.glob("youtube-*.jsonl"))
    lines = [
        "# YouTube-школа Альтрона", "",
        f"Обновлено: {dt.datetime.now():%F %H:%M}" + (f" · {status}" if status else ""), "",
        f"- Изучено видео: **{len(vids)}** (сегодня {today_count(st)} из {LIM['videos_per_day']})",
        f"- Тем: **{len(by_topic)}** — " + ", ".join(f"{k}: {n}" for k, n in sorted(by_topic.items())),
        f"- Учебных пар для дообучения: **{pairs}** (файлов: {len(files)}, memory/training/youtube-*.jsonl)",
        f"- Среднее время на видео: {round(sum(v['secs'] for v in vids) / max(1, len(vids)) / 60, 1)} мин",
        "", "## Последние видео", "",
        "| Когда | Тема | Видео | Мин | Пар | Конспект |", "|---|---|---|---|---|---|"]
    for v in reversed(vids[-15:]):
        lines.append(f"| {v['date'][5:16]} | {v['topic']} | [{v['title'][:60].replace('|', '/')}]({v['url']}) | "
                     f"{v['minutes']} | {v['pairs']} | {v.get('note', '')} |")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------- работа ----------
def sleep_min(m: float, why: str, st: dict) -> None:
    out(f"жду {m:g} мин: {why}")
    report(st, why)
    time.sleep(m * 60)


def next_topic(st: dict) -> str:
    names = list(topics())
    t = names[st["topic_i"] % len(names)]
    st["topic_i"] += 1
    return t


def daemon() -> None:
    if PID.exists():
        try:
            os.kill(int(PID.read_text()), 0)
            sys.exit("YouTube-школа уже работает")
        except (ProcessLookupError, ValueError):
            pass
    PID.write_text(str(os.getpid()))
    try:   # nice уже выставлен сторожем / песочница не даёт — не падаем
        os.nice(10)
    except OSError:
        pass
    out("YouTube-школа запущена")
    st = load()
    try:
        while True:
            st = load()
            if OWN.ext_disk() and not Path(OWN.ext_disk()).is_dir():
                time.sleep(300)
                continue
            if (ROOT / "cache" / "training.lock").exists():  # ночью идёт дообучение — не мешаем
                sleep_min(10, "идёт дообучение модели", st)
                continue
            if today_count(st) >= LIM["videos_per_day"]:
                sleep_min(30, "дневной лимит видео выполнен", st)
                continue
            if not is_night() and today_count(st, "day") >= LIM["day_max_videos"]:
                sleep_min(30, "дневная норма выполнена, остальное ночью", st)
                continue
            if owner_busy():
                sleep_min(LIM["owner_busy_wait_min"], "хозяин говорит с Альтроном", st)
                continue
            topic = next_topic(st)
            save(st)
            try:
                rec = learn(topic, st)
            except BrainBusy as e:
                clean_tmp()
                sleep_min(LIM["brain_wait_min"], str(e), st)
                continue
            except Exception as e:  # noqa: BLE001 — одно видео не должно ронять школу
                clean_tmp()
                out(f"ошибка: {e}")
                time.sleep(120)
                continue
            if rec:
                sleep_min(LIM["pause_night_min"] if is_night() else LIM["pause_day_min"], "пауза между видео", st)
    finally:
        PID.unlink(missing_ok=True)


def redo_pairs() -> None:
    """Видео изучены, а пар 0 (сбой разбора) — сделать пары из памяти Альтрона."""
    import sqlite3
    st = load()
    con = sqlite3.connect(A.MEM / "brain.db", timeout=30)
    for v in st["videos"]:
        if v["pairs"]:
            continue
        text = " ".join(r[0] for r in con.execute(
            "SELECT text FROM docs WHERE kind='source' AND source=? ORDER BY id", (v["url"],)))
        note_f = A.NOTES / (v.get("note") or "-")
        note = note_f.read_text(encoding="utf-8") if v.get("note") and note_f.exists() else ""
        pairs = make_pairs(v["title"], text[:4000], note[:3500])
        with (TRAIN / f"youtube-{v['date'][:10]}.jsonl").open("a", encoding="utf-8") as f:
            for p in pairs:
                f.write(json.dumps(p, ensure_ascii=False) + "\n")
        v["pairs"] = len(pairs)
        out(f"{v['title'][:60]}: учебных пар {len(pairs)}")
        save(st)
    report(st)


def once(names: list[str]) -> None:
    st = load()
    t_all = time.time()
    for n in names:
        t = next((k for k in topics() if k.startswith(n.strip())), None)
        if not t:
            out(f"нет темы «{n}». Есть: {', '.join(topics())}")
            continue
        try:
            learn(t, st)
        except BrainBusy as e:
            clean_tmp()
            out(f"стоп: {e}")
            break
    out(f"всего: {round((time.time() - t_all) / 60, 1)} мин")
    report(load())


if __name__ == "__main__":
    if "--daemon" in sys.argv:
        daemon()
    elif "--redo-pairs" in sys.argv:
        redo_pairs()
    elif "--once" in sys.argv:
        once(sys.argv[sys.argv.index("--once") + 1].split(","))
    else:
        report(load())
        print(REPORT.read_text(encoding="utf-8"))

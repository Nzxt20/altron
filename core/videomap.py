"""Видеокарта канала истории (History Shorts): план на 30 дней по 5 роликов в день.

хозяин 03.12: «Альтрон сам делает план — 4 декабря выкладываю это, 5-го это… Я не хочу каждый день говорить,
буду просто заходить и проверять».
  plan(start, days, per_day) → memory/history/videomap.json: дата → 5 тем → время публикации каждой (UTC, без совпадений)
  tick()  (зовёт history_channel.tick каждые 5 минут) → делает ролики своего дня заранее (на день вперёд) и выкладывает
          приватными с расписанием на время из карты; лимит YouTube → «отложено», повтор позже.
  Статусы: plan (план) → making (делаю) → ready (готово) → uploaded (выложено, ждёт времени) → published; error (ошибка).
  Окно: дашборд /dashboard?view=videomap (данные — ui/videomap.js, пишется при каждом изменении).
  Голос: «что сегодня по видеокарте», «покажи видеокарту», «замени тему на 5 декабря на <тема>».
Руками: venv/bin/python core/videomap.py plan [2026-12-04] [30] [5] | show [дата] | tick | make <id>
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import history_channel as H  # noqa: E402

ROOT = H.ROOT
MAP_F = H.MEM / "videomap.json"
UI_JS = ROOT / "ui" / "videomap.js"
TZ = dt.timezone(dt.timedelta(hours=5))   # Ташкент
SLOTS_UTC = ["13:00", "15:00", "17:00", "19:00", "21:00"]   # 18/20/22/00/02 Ташкента — утро-вечер США
KINDS = ["photo", "motion", "photo", "motion", "photo"]       # хозяин 02.12: 2 моушн-3D (техника) + 3 фото в день
RU = {"plan": "план", "making": "делаю", "ready": "готово", "uploaded": "выложено", "published": "опубликовано",
      "error": "ошибка", "postponed": "отложено"}
MAX_UPLOADS_24H = 5   # YouTube API: 10 000 ед./сутки, загрузка = 1600 → не больше 6; держим 5 с запасом
log = H.log


# ---------- файл ----------
def load() -> dict:
    try:
        return json.loads(MAP_F.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(m: dict) -> None:
    m["updated"] = time.strftime("%F %T")
    tmp = MAP_F.with_suffix(".tmp")
    tmp.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(MAP_F)
    export_ui(m)


def active() -> bool:
    m = load()
    return bool(m.get("days")) and m.get("on", True)


def items(m: dict) -> list[dict]:
    return [it for d in sorted(m.get("days", {})) for it in m["days"][d]]


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _utc(iso: str) -> dt.datetime:
    return dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def local(iso: str) -> str:
    return _utc(iso).astimezone(TZ).strftime("%d.%m %H:%M")


def export_ui(m: dict | None = None) -> None:
    """Данные для окна Альтрона (дашборд читает /ui/videomap.js — без перезапуска сервера)."""
    m = m if m is not None else load()
    view = {"updated": m.get("updated"), "start": m.get("start"), "per_day": m.get("per_day"), "note": m.get("note", ""),
            "capacity": m.get("capacity", ""), "days": []}
    for d in sorted(m.get("days", {})):
        view["days"].append({"date": d, "items": [{k: it.get(k) for k in ("n", "topic", "kind", "time", "status", "url", "note", "title", "cat")}
                                                  | {"local": local(it["time"])} for it in m["days"][d]]})
    try:
        UI_JS.write_text("window.VIDEOMAP=" + json.dumps(view, ensure_ascii=False) + ";\n", encoding="utf-8")
    except OSError:
        pass


# ---------- план ----------
CATS = ["танк", "самолёт/вертолёт", "корабль/подлодка", "загадка истории", "необычное событие", "шпионы/побег/ограбление",
        "катастрофа и выживание", "древний мир", "изобретение с поворотом", "забытая битва с курьёзом"]


def _done_titles() -> list[str]:
    out = []
    q = json.loads(H.QUEUE_F.read_text(encoding="utf-8")) if H.QUEUE_F.exists() else {}
    out += q.get("done", [])
    for f in H.OUT.glob("*/script.json"):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")).get("title", ""))
        except (OSError, ValueError):
            pass
        out.append(f.parent.name.replace("_", " "))
    return [x for x in dict.fromkeys(out) if x]


def _analytics() -> str:
    """Что набирает просмотры на канале (данные дашборда) — подсказка для выбора тем."""
    try:
        import yt_dash
        d = yt_dash.served()
        h = next(c for c in d["channels"] if c.get("key") == "hist" and not c.get("error"))
        vids = sorted([v for v in h["videos"] if v.get("privacy") == "public"], key=lambda v: -(v.get("views") or 0))
        return "; ".join(f"{v['title']} — {v.get('views', 0)} views" for v in vids[:12])
    except Exception:  # noqa: BLE001
        return ""


def _head_keys(t: str) -> set[str]:
    head = re.split(r"[:—–(]", t)[0]
    return {w.lower() for w in re.findall(r"[A-Za-z0-9][\w\-]{2,}", head)} - H._STOP - {"battle", "war", "great", "first", "last"}


def _dup(t: str, seen: list[set]) -> bool:
    k = _head_keys(t)
    return not k or any(len(k & s) >= max(1, min(2, len(k), len(s))) for s in seen)


def _ask(n: int, kind: str, avoid: list[str], hint: str) -> list[dict]:
    what = ("ONE specific military machine each (tank, fighter jet, bomber, helicopter, battleship, submarine, artillery) "
            "with a surprising story, flaw or secret. The machine name comes first, e.g. 'M1 Abrams: ...'."
            if kind == "motion" else
            "strong history stories, NOT about a single machine: unsolved mysteries, bizarre true events, spies, escapes and "
            "heists, disasters and survival, ancient world secrets, inventions with a twist, forgotten battles with a twist. "
            "Mix the categories evenly. Concrete names, places and years.")
    raw = H.brain(f"Plan {n} topics for viral English YouTube Shorts (60-100 s) on the channel 'History Shorts': {what}\n"
                  + (f"What already gets views on the channel (do more of what works): {hint}\n" if hint else "")
                  + "Every topic must be distinct, well documented (Wikipedia article exists), with a hook. Do NOT repeat or "
                    "overlap these done topics: " + "; ".join(avoid[-150:])
                  + '\nReturn ONLY a JSON array of objects {"t": "Topic: short hook (with year)", "cat": "category in Russian, 1-2 words"}.',
                  max_tokens=6000, chain="story_check")
    try:
        got = H.parse_json(raw)
    except Exception:  # noqa: BLE001
        got = [{"t": json.loads(f'"{x}"')} for x in re.findall(r'"t"\s*:\s*"((?:[^"\\\n]|\\.){10,})"', raw or "")]
    return [g for g in got if isinstance(g, dict) and isinstance(g.get("t"), str) and len(g["t"]) > 8]


def plan(start: str = "", days: int = 30, per_day: int = 5, keep_done: bool = True) -> dict:
    """Составить видеокарту: темы без повторов (учёт уже сделанного и того, что набирает просмотры) + время без совпадений."""
    H.cost_reset()
    start = start or (dt.date.today() + dt.timedelta(days=1)).isoformat()
    d0 = dt.date.fromisoformat(start)
    per_day = max(1, min(len(SLOTS_UTC), per_day))
    kinds = (KINDS * 3)[:per_day]
    need = {"motion": kinds.count("motion") * days, "photo": kinds.count("photo") * days}
    old = load()
    avoid = _done_titles() + [it["topic"] for it in items(old) if it["status"] in ("uploaded", "published", "ready")]
    seen = [_head_keys(t) for t in avoid]
    hint = _analytics()
    pools: dict[str, list[dict]] = {"motion": [], "photo": []}
    for kind in ("motion", "photo"):
        for attempt in range(6):
            if len(pools[kind]) >= need[kind] + 3:
                break
            ask = min(40, need[kind] + 3 - len(pools[kind]) + 5)
            for g in _ask(ask, kind, avoid + [p["t"] for p in pools[kind]], hint):
                if not _dup(g["t"], seen):
                    seen.append(_head_keys(g["t"]))
                    pools[kind].append(g)
            log(f"видеокарта: {kind} {len(pools[kind])}/{need[kind]}")
    # готовые, но не выложенные ролики (лимит YouTube) — в первый день карты, без повторной сборки
    ready = []
    pend = H._pend_load().get("dirs", [])
    for p in pend:
        pp = Path(p)
        if (pp / "script.json").exists() and not (pp / "uploaded.txt").exists():
            ready.append(pp)
    m = {"on": True, "created": time.strftime("%F %T"), "start": start, "days_n": days, "per_day": per_day, "days": {},
         "reserve": {"motion": [], "photo": []}}
    for k in range(days):
        day = (d0 + dt.timedelta(days=k)).isoformat()
        row = []
        for n, kind in enumerate(kinds):
            it = {"id": f"{day}-{n + 1}", "date": day, "n": n + 1, "kind": kind, "time": f"{day}T{SLOTS_UTC[n]}:00Z",
                  "status": "plan", "topic": "", "cat": "", "folder": None, "url": None, "note": "", "tries": 0}
            if kind == "motion" and ready:
                f = ready.pop(0)
                sc = json.loads((f / "script.json").read_text(encoding="utf-8"))
                it.update(topic=sc.get("title", f.name), title=sc.get("title"), folder=str(f), status="ready", cat="техника",
                          note="готов заранее")
            elif pools[kind]:
                g = pools[kind].pop(0)
                it.update(topic=g["t"], cat=str(g.get("cat", ""))[:30])
            elif pools["photo" if kind == "motion" else "motion"]:   # тем одного вида не хватило — берём другой
                g = pools["photo" if kind == "motion" else "motion"].pop(0)
                it.update(topic=g["t"], cat=str(g.get("cat", ""))[:30], kind="photo" if kind == "motion" else "motion")
            row.append(it)
        m["days"][day] = [r for r in row if r["topic"]]
    m["reserve"] = pools   # запасные темы — на замену упавшим
    if ready:   # готовых больше, чем моушн-мест в первый день, — не теряем их
        m["leftover_ready"] = [str(x) for x in ready]
    if pend:    # отложенные теперь ведёт карта — старый повтор выкладки их не трогает
        H.PENDING_F.write_text(json.dumps({"dirs": [str(x) for x in ready], "next_try": time.time() + 86400}, ensure_ascii=False))
    m["plan_cost"] = dict(H.COST)
    m["capacity"] = capacity(per_day)
    save(m)
    n = sum(len(v) for v in m["days"].values())
    log(f"видеокарта готова: {len(m['days'])} дней, {n} роликов с {start}; расход на план ≈ ${H.COST.get('paid_usd', 0)}")
    return m


def capacity(per_day: int = 5) -> str:
    """Честная оценка: выдержат ли Мак и бюджет столько роликов в день (по реальным замерам cost.jsonl и result.json)."""
    st = H.style()
    rows = []
    try:
        rows = [r for r in (json.loads(x) for x in (H.MEM / "cost.jsonl").read_text(encoding="utf-8").splitlines() if x.strip())
                if r.get("brain_calls", 0) >= 2][-20:]   # только полные сборки (пересборка без сценария — не показатель)
    except OSError:
        pass
    usd = (sum(r.get("paid_usd", 0) for r in rows) / len(rows)) if rows else 0.06
    builds = []
    for f in H.OUT.glob("*/result.json"):
        try:
            b = json.loads(f.read_text(encoding="utf-8")).get("build_min")
            if b and f.stat().st_mtime > time.time() - 5 * 86400:
                builds.append(float(b))
        except (OSError, ValueError):
            pass
    bm = sorted(builds)[len(builds) // 2] if builds else 9
    month = usd * per_day * 30
    budget = float(st.get("budget_usd_month", 10))
    fit = int(budget / (usd * 30)) if usd > 0 else per_day
    s = (f"Мак: ~{bm:.0f} мин на ролик → {per_day * bm / 60:.1f} ч сборки в день — выдержит. "
         f"Деньги: ≈ ${usd:.3f} на ролик → ≈ ${month:.1f} в месяц при {per_day} в день; бюджет ${budget:.0f}. ")
    s += ("Укладываемся." if month <= budget else f"Бюджета хватит примерно на {max(1, min(per_day, fit))} в день.")
    return s


# ---------- работа ----------
def _busy() -> bool:
    return subprocess.run(["pgrep", "-f", r"python -u \S*(history_channel|videomap)\.py (make|auto|retry|batch|vm)"],
                          capture_output=True).returncode == 0


def _taken(m: dict, except_id: str = "") -> set[str]:
    t = {it["time"] for it in items(m) if it["id"] != except_id}
    for f in H.OUT.glob("*/uploaded.txt"):   # и всё, что уже стоит на канале по расписанию
        try:
            x = f.read_text().split()
            if len(x) > 1 and x[1].endswith("Z"):
                t.add(x[1])
        except OSError:
            pass
    return t


def free_time(m: dict, after: dt.datetime, except_id: str = "") -> str:
    """Ближайшее свободное время публикации (слоты карты и получасовые промежутки между ними) — без двух роликов в одну минуту."""
    taken = _taken(m, except_id)
    for day in range(0, 40):
        base = (after + dt.timedelta(days=day)).date()
        for hm in SLOTS_UTC + ["14:00", "16:00", "18:00", "20:00", "22:00"]:
            iso = f"{base.isoformat()}T{hm}:00Z"
            if _utc(iso) > after and iso not in taken:
                return iso
    return (after + dt.timedelta(days=1)).strftime("%Y-%m-%dT15:30:00Z")


def uploads_24h() -> int:
    return H.uploads_24h()


def _upload(m: dict, it: dict) -> None:
    folder = Path(it["folder"])
    if (folder / "uploaded.txt").exists():
        x = (folder / "uploaded.txt").read_text().split()
        it.update(status="uploaded", url=x[0] if x else it.get("url"))
        return
    if _utc(it["time"]) - _now() < dt.timedelta(minutes=30):   # время уже прошло — переносим на ближайшее свободное
        new = free_time(m, _now() + dt.timedelta(hours=1), it["id"])
        it["note"] = f"перенесено с {local(it['time'])}"
        it["time"] = new
    if uploads_24h() >= MAX_UPLOADS_24H:
        it.update(status="postponed", note="лимит загрузок за сутки — выложу позже", retry=time.time() + 3600)
        return
    url = H.upload(folder, publish_at=it["time"])
    if url.startswith("http"):
        it.update(status="uploaded", url=url, note=it.get("note", "") if "перенесено" in it.get("note", "") else "")
        log(f"видеокарта: «{it.get('title') or it['topic']}» загружен {url}, публикация {it['time']}")
    elif H._limited(url):
        it.update(status="postponed", note="лимит YouTube — повторю позже", retry=time.time() + 3 * 3600)
        log(f"видеокарта: лимит YouTube, «{it['topic']}» отложен")
    else:
        it.update(status="ready", note=f"выкладка не удалась: {url[:120]}", retry=time.time() + 6 * 3600)
        log(f"видеокарта: выкладка не удалась: {url[:200]}")


def make_item(item_id: str) -> str:
    """Собрать один ролик карты (запускается в фоне) и сразу поставить на расписание."""
    m = load()
    it = next((x for x in items(m) if x["id"] == item_id), None)
    if not it:
        return f"видеокарта: нет пункта {item_id}"
    it.update(status="making", note="", tries=it.get("tries", 0) + 1, started=time.strftime("%F %T"))
    save(m)
    try:
        r = H.make(it["topic"], it["kind"])
        m = load()
        it = next(x for x in items(m) if x["id"] == item_id)
        it.update(folder=str(Path(r["video"]).parent), title=r.get("title"), cost=(r.get("cost") or {}).get("paid_usd"))
        if not r["qc"]["ok"]:
            it.update(status="error", note=f"проверка качества: {', '.join(r['qc']['problems'])[:120]}")
        else:
            it.update(status="ready")
            _upload(m, it)
    except Exception as e:  # noqa: BLE001
        m = load()
        it = next(x for x in items(m) if x["id"] == item_id)
        it.update(status="error", note=str(e)[:150])
        if it.get("tries", 0) >= 2:   # две неудачи — меняем тему на запасную того же вида
            res = m.get("reserve", {}).get(it["kind"], [])
            if res:
                g = res.pop(0)
                it.update(topic=g["t"], cat=str(g.get("cat", ""))[:30], status="plan", tries=0,
                          note=f"тема заменена после ошибки: {str(e)[:60]}")
    save(m)
    return f"видеокарта: {it['id']} — {RU.get(it['status'], it['status'])}: {it.get('title') or it['topic']}"


def tick() -> bool:
    """Шаг автопилота по карте. True — карта ведёт канал (старый автопилот не нужен)."""
    m = load()
    if not m.get("days") or not m.get("on", True):
        return False
    now = _now()
    changed = False
    for it in items(m):   # опубликованные по времени
        if it["status"] == "uploaded" and _utc(it["time"]) <= now:
            it["status"] = "published"
            changed = True
    if changed:
        save(m)
    if _busy():
        return True
    # 1) готовые/отложенные — выложить (по одному за шаг)
    for it in items(m):
        if it["status"] in ("ready", "postponed") and it.get("folder") and time.time() >= it.get("retry", 0):
            _upload(m, it)
            save(m)
            return True
    # 2) собрать следующий ролик: за сутки до публикации (не раньше), строго по порядку времени
    if not 7 <= dt.datetime.now(TZ).hour < 24:
        return True
    horizon = now + dt.timedelta(hours=30)
    todo = sorted((it for it in items(m) if it["status"] == "plan" or (it["status"] == "error" and it.get("tries", 0) < 2
                                                                            and time.time() - _ts(it.get("started")) > 3600)),
                  key=lambda x: x["time"])
    nxt = next((it for it in todo if _utc(it["time"]) <= horizon), None)
    if nxt:
        _bg("make", nxt["id"])
    return True


def _ts(s: str | None) -> float:
    try:
        return time.mktime(time.strptime(s or "", "%Y-%m-%d %H:%M:%S"))
    except ValueError:
        return 0


def _bg(*args: str) -> None:
    lg = ROOT / "logs" / "history.log"
    with lg.open("a", encoding="utf-8") as fh:
        subprocess.Popen(["nice", "-n", "10", sys.executable, "-u", str(Path(__file__)), "vm", *args],
                         stdout=fh, stderr=subprocess.STDOUT, cwd=str(ROOT), start_new_session=True)


# ---------- голос ----------
MONTHS = {"январ": 1, "феврал": 2, "март": 3, "апрел": 4, "ма": 5, "июн": 6, "июл": 7, "август": 8, "сентябр": 9,
          "октябр": 10, "ноябр": 11, "декабр": 12}
ORD = {"перв": 1, "втор": 2, "трет": 3, "четв": 4, "пят": 5, "1": 1, "2": 2, "3": 3, "4": 4, "5": 5}


def parse_date(low: str) -> str | None:
    today = dt.date.today()
    if re.search(r"послезавтра", low):
        return (today + dt.timedelta(days=2)).isoformat()
    if re.search(r"завтра", low):
        return (today + dt.timedelta(days=1)).isoformat()
    if re.search(r"сегодня", low):
        return today.isoformat()
    m = re.search(r"\b(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?\b", low)
    if m:
        y = int(m.group(3)) if m.group(3) else today.year
        y = y + 2000 if y < 100 else y
        dd = dt.date(y, int(m.group(2)), int(m.group(1)))
    else:
        m = re.search(r"\b(\d{1,2})(?:-?го|-е)?\s+(январ|феврал|март|апрел|мая|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)", low)
        if m:
            mon = next(v for k, v in MONTHS.items() if m.group(2).startswith(k))
            dd = dt.date(today.year, mon, int(m.group(1)))
        else:
            m = re.search(r"\bна\s+(\d{1,2})(?:-?го|-е)?\b", low)
            if not m:
                return None
            day = int(m.group(1))
            mon, y = today.month, today.year
            if day < today.day:
                mon, y = (1, y + 1) if mon == 12 else (mon + 1, y)
            dd = dt.date(y, mon, day)
    if dd < today - dt.timedelta(days=60):
        dd = dd.replace(year=dd.year + 1)
    return dd.isoformat()


def day_text(date: str) -> str:
    m = load()
    row = m.get("days", {}).get(date)
    dd = dt.date.fromisoformat(date)
    when = {0: "Сегодня", 1: "Завтра"}.get((dd - dt.date.today()).days, dd.strftime("%d.%m"))
    if not row:
        first = min(m.get("days") or [""])
        return (f"{when} по видеокарте ничего нет." + (" Видеокарты ещё нет — скажите «составь видеокарту»." if not first else
                f" Карта начинается {dt.date.fromisoformat(first):%d.%m}, первые ролики уже готовы — скажите «что завтра по видеокарте»."
                if first > date else ""))
    parts = [f"{it['n']}) {local(it['time'])[-5:]} — {it.get('title') or it['topic']} ({RU.get(it['status'], it['status'])})"
             for it in row]
    return f"{when} по видеокарте {len(row)} роликов (время Ташкента): " + "; ".join(parts) + "."


def replace(date: str, new_topic: str, n: int | None = None) -> str:
    m = load()
    row = m.get("days", {}).get(date)
    if not row:
        return f"На {date} в видеокарте ничего нет."
    cand = [it for it in row if (n is None or it["n"] == n)]
    it = next((x for x in cand if x["status"] in ("plan", "error")), None)
    if not it:
        return (f"Ролик {n} на {dt.date.fromisoformat(date):%d.%m} уже {RU.get(cand[0]['status'])} — заменить нельзя." if cand
                else f"На {date} нет ролика номер {n}.")
    old = it["topic"]
    kind = "motion" if H.TECH.search(new_topic) and not H.EVENT.search(new_topic) else "photo"
    it.update(topic=new_topic.strip(), kind=kind, status="plan", note=f"заменено (было: {old[:60]})", tries=0, cat="")
    save(m)
    return f"Заменил ролик {it['n']} на {dt.date.fromisoformat(date):%d.%m}: «{new_topic}» вместо «{old}». Выйдет в {local(it['time'])[-5:]} по Ташкенту."


def command(text: str) -> str | None:
    low = (text or "").lower().replace("ё", "е").strip()
    if "видеокарт" not in low and "видео карт" not in low:
        return None
    low = low.replace("видео карт", "видеокарт")
    if re.search(r"(сострой|состав|сделай|создай|пересостав|обнови|перестрой)\w*\s+(нов\w+\s+)?(план\w*\s+)?видеокарт", low):
        _bg("plan")
        return ("Составляю видеокарту на 30 дней по 5 роликов: темы без повторов, с учётом того, что набирает просмотры, "
                "время без совпадений. Минуты две-три — потом скажите «покажи видеокарту».")
    m = re.search(r"(замени|поменяй|смени)\w*\s+(?:(\S+)\s+)?(?:тему|ролик)\s*(?:№?\s*(\d))?\s*(.*?)\s+на\s+(.{3,})$", text.strip(), re.I)
    if m and re.search(r"видеокарт", low):
        rest = text.strip()
        mm = re.search(r"(?:тему|ролик)\s*(?:№?\s*\d)?\s*(?:в\s+видеокарте\s+)?на\s+(.+?)\s+на\s+(.{3,})$", rest, re.I) or \
            re.search(r"на\s+(.+?)\s+на\s+(.{3,})$", rest, re.I)
        if mm:
            date = parse_date("на " + mm.group(1).lower())
            n = None
            nm = re.search(r"(перв|втор|трет|четв|пят)\w*\s+(?:тему|ролик)|(?:тему|ролик)\s*№?\s*(\d)", low)
            if nm:
                n = ORD.get(nm.group(1) or nm.group(2))
            if date:
                return replace(date, mm.group(2).strip(" .«»\""), n)
        return "Не понял дату. Скажите так: «замени тему на 5 декабря в видеокарте на <тема>»."
    if re.search(r"(покажи|открой|выведи)\w*\s+(мне\s+)?видеокарт", low):
        try:
            import yt_dash
            yt_dash.open_page("?view=videomap#videomap")
        except Exception:  # noqa: BLE001
            pass
        mp = load()
        if not mp.get("days"):
            return "Видеокарты ещё нет. Скажите «составь видеокарту»."
        st = [it["status"] for it in items(mp)]
        return (f"Открыл видеокарту: {len(mp['days'])} дней с {dt.date.fromisoformat(mp['start']):%d.%m}, {len(st)} роликов — "
                f"выложено {st.count('uploaded') + st.count('published')}, готово {st.count('ready')}, в плане {st.count('plan')}"
                + (f", ошибок {st.count('error')}" if st.count("error") else "") + ".")
    if re.search(r"(выключи|останови|пауза)\w*\s+видеокарт", low):
        mp = load()
        mp["on"] = False
        save(mp)
        return "Видеокарта на паузе: новые ролики по ней не делаю. Включить: «включи видеокарту»."
    if re.search(r"(включи|запусти|продолжи)\w*\s+видеокарт", low):
        mp = load()
        mp["on"] = True
        save(mp)
        return "Видеокарта включена: делаю и выкладываю ролики по плану сам."
    date = parse_date(low) or dt.date.today().isoformat()
    return day_text(date)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if a and a[0] == "vm":
        a = a[1:]
    cmd = a[0] if a else "show"
    try:
        if cmd == "plan":
            mp = plan(a[1] if len(a) > 1 else "", int(a[2]) if len(a) > 2 else 30, int(a[3]) if len(a) > 3 else 5)
            msg = f"Видеокарта готова: {len(mp['days'])} дней с {mp['start']}. {mp['capacity']}"
        elif cmd == "make":
            msg = make_item(a[1])
        elif cmd == "tick":
            msg = f"tick: {tick()}"
        elif cmd == "ui":
            export_ui()
            msg = "ui/videomap.js обновлён"
        elif cmd == "capacity":
            msg = capacity(int(a[1]) if len(a) > 1 else 5)
        else:
            msg = day_text(a[1] if len(a) > 1 else dt.date.today().isoformat())
        log(msg)
        print(msg)
    except Exception as e:  # noqa: BLE001
        log(f"видеокарта: ошибка {e}")
        raise

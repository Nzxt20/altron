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
      "error": "ошибка", "postponed": "отложено",
      "hold": "ждёт «да» хозяина"}   # hold: готов, но выкладка только после его «да» (tick не трогает)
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
# 05.12 анализ канала: техника (2 моушн в день) берёт ~790 просмотров в среднем, истории ~360, но лучшие истории —
# курьёзы/парадоксы (Pig War 1370, Mary Celeste 593). Общие «Explained / History of» (Civil War 56, Stalingrad 392) — провал.
# Поэтому 3 фото-слота в день делим по рубрикам с весами; веса раз в неделю правит mix_review() по реальным просмотрам.
STORY = {   # ключ: (по-русски для карты, что просить у мозга)
    "bizarre": ("курьёз", "bizarre true events and absurd accidents of history (like the Pig War 1859, the Great Emu War, "
                          "the Dancing Plague 1518, a war started over a bucket)"),
    "mystery": ("загадка", "unsolved mysteries, vanishings and unexplained finds (like Mary Celeste, Flight 19, the Dyatlov Pass)"),
    "survival": ("выживание", "disasters and impossible survival stories (one person survives against all odds)"),
    "spies": ("шпионы/побег", "spies, double agents, daring escapes and heists (like Operation Mincemeat, the Alcatraz escape)"),
    "ancient": ("древний мир", "strange secrets of the ancient world (Rome, Egypt, Greece, China, Maya): weird laws, "
                               "lost technology, shocking customs"),
}
STORY_W0 = {"bizarre": 0.28, "mystery": 0.24, "survival": 0.18, "spies": 0.16, "ancient": 0.14}
MIX_F = H.MEM / "videomap_mix.json"
CATS = [v[0] for v in STORY.values()] + ["техника"]


def mix() -> dict:
    try:   # 05.12: суточный агент роста (core/yt_growth.py) — микс, крючки недели, шаблон названия
        g = json.loads((H.MEM / "growth.json").read_text(encoding="utf-8"))
        if set(g.get("w", {})) == set(STORY) and time.time() - g.get("ts", 0) < 3 * 86400:
            return g
    except (OSError, ValueError):
        pass
    try:
        w = json.loads(MIX_F.read_text(encoding="utf-8"))
        if set(w.get("w", {})) == set(STORY):
            return w
    except (OSError, ValueError):
        pass
    return {"w": dict(STORY_W0), "updated": 0}


def _cat_key(label: str) -> str:
    """Старые метки карты («Нерешенные тайны», «Побеги и кражи», «Танк»…) → ключ рубрики."""
    low = (label or "").lower()
    for k, rx in (("mystery", r"загад|тайн|нерешен"), ("bizarre", r"курь|стран|событ|забыт|битв"),
                  ("survival", r"выжив|катастроф"), ("spies", r"шпион|побег|ограб|краж"), ("ancient", r"древн")):
        if re.search(rx, low):
            return k
    if low in STORY:
        return low
    return "other"


def _counts(n: int, w: dict) -> dict:
    """Сколько тем каждой рубрики из n — по весам, минимум 1 на рубрику, если n позволяет."""
    keys = sorted(w, key=lambda k: -w[k])
    c = {k: (1 if n >= len(keys) else 0) for k in keys}
    left = n - sum(c.values())
    tot = sum(w.values()) or 1
    raw = {k: left * w[k] / tot for k in keys}
    for k in keys:
        c[k] += int(raw[k])
    for k in sorted(keys, key=lambda k: -(raw[k] - int(raw[k])))[:n - sum(c.values())]:
        c[k] += 1
    return c


def mix_review(force: bool = False) -> str:
    """Раз в неделю: средние просмотры по рубрикам (ролики старше суток) → новые веса для фото-тем.
    Половина — базовые веса (чтобы рубрика не умерла от 1–2 неудачных роликов), половина — по данным; минимум 8 %."""
    st = mix()
    if not force and time.time() - st.get("updated", 0) < 7 * 86400:
        return ""
    try:
        import yt_dash
        d = yt_dash.served()
        h = next(c for c in d["channels"] if c.get("key") == "hist" and not c.get("error"))
        views = {v["id"]: v.get("views") or 0 for v in h["videos"] if v.get("privacy") == "public"}
    except Exception as e:  # noqa: BLE001
        return f"разбор рубрик: нет данных ({str(e)[:80]})"
    old = (_now() - dt.timedelta(days=1)).date().isoformat()
    agg: dict[str, list] = {}
    for it in items(load()):
        vid = re.search(r"(?:youtu\.be/|v=|shorts/)([\w-]{11})", it.get("url") or "")
        if it["status"] == "published" and vid and vid.group(1) in views and it["date"] <= old:
            k = "tech" if it["kind"] == "motion" else _cat_key(it.get("cat", ""))
            agg.setdefault(k, []).append(views[vid.group(1)])
    avg = {k: sum(v) / len(v) for k, v in agg.items()}
    known = {k: avg[k] for k in STORY if len(agg.get(k, [])) >= 2}
    w = dict(STORY_W0)
    if known:
        top = max(known.values()) or 1
        for k in STORY:
            data = known.get(k, top * 0.5) / top          # рубрики без данных — середнячок
            w[k] = round(max(0.08, 0.5 * STORY_W0[k] / max(STORY_W0.values()) + 0.5 * data), 3)
        tot = sum(w.values())
        w = {k: round(v / tot, 3) for k, v in w.items()}
    st = {"w": w, "updated": time.time(), "date": time.strftime("%F"),
          "avg": {k: round(v) for k, v in avg.items()}, "n": {k: len(v) for k, v in agg.items()}}
    MIX_F.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    msg = ("разбор рубрик: " + ", ".join(f"{STORY.get(k, ('техника' if k == 'tech' else 'прочее',))[0]} {round(v)} ({len(agg[k])})" for k, v in
                                          sorted(avg.items(), key=lambda x: -x[1]))
           + " → веса " + ", ".join(f"{STORY[k][0]} {int(v * 100)}%" for k, v in w.items()))
    log(msg)
    return msg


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
        best = "; ".join(f"{v['title']} — {v.get('views', 0)} views" for v in vids[:10])
        old = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        flop = [v for v in vids if (v.get("date") or "9") <= old][-5:]
        return best + (" || FLOPS (avoid this style): " + "; ".join(f"{v['title']} — {v.get('views', 0)}" for v in flop)
                       if flop else "")
    except Exception:  # noqa: BLE001
        return ""


def _head_keys(t: str) -> set[str]:
    head = re.split(r"[:—–(]", t)[0]
    return {w.lower() for w in re.findall(r"[A-Za-z0-9][\w\-]{2,}", head)} - H._STOP - {"battle", "war", "great", "first", "last"}


def _dup(t: str, seen: list[set]) -> bool:
    k = _head_keys(t)
    return not k or any(len(k & s) >= max(1, min(2, len(k), len(s))) for s in seen)


def _ask(n: int, kind: str, avoid: list[str], hint: str) -> list[dict]:
    if kind == "motion":
        what = ("ONE specific military machine each (tank, fighter jet, bomber, helicopter, battleship, submarine, artillery) "
                "with a surprising paradox, flaw, accident or secret mechanism (like 'This tank hit itself. Why?', "
                "'They knocked on a dead tank. And it answered.'). The machine name comes first, e.g. 'M1 Abrams: ...'. "
                'Use "cat": "техника".')
    else:
        cnt = _counts(n, mix()["w"])
        what = ("strong history stories, NOT about a single machine or a whole war. Exactly this mix: "
                + "; ".join(f"{c} x {STORY[k][1]} (\"cat\": \"{k}\")" for k, c in cnt.items() if c)
                + ". One person, one object or one strange moment, with concrete names, places and years. "
                  "No broad overviews ('the history of X', 'X explained').")
    g = mix()
    if g.get("hooks"):
        what += " Hook formulas of the week (from channel + competitor data): " + " | ".join(g["hooks"])
    if g.get("comp"):
        what += " Fresh competitor hits: " + "; ".join(f"{c['t']} ({c['v']})" for c in g["comp"][:6])
    try:   # 05.12: проверенные идеи из аудита ниши (поисковые подсказки YouTube) — брать первыми, если подходят
        seeds = json.loads((H.MEM / "seed_topics.json").read_text(encoding="utf-8")).get("seeds", [])
        seeds = [x for x in seeds if not _dup(re.split(r"\s[—–-]\s", x, maxsplit=1)[-1], [_head_keys(t) for t in avoid])]
        if seeds:
            what += " Researched ideas that match real YouTube searches — use the ones that fit this request first: " + " | ".join(seeds[:20])
    except (OSError, ValueError):
        pass
    raw = H.brain(f"Plan {n} topics for viral English YouTube Shorts (30-45 s, one paradox, no long context) on the channel 'History Shorts': {what}\n"
                  + (f"Channel data — what gets views (do more like this) and what flops: {hint}\n" if hint else "")
                  + "Every topic must be distinct, well documented (Wikipedia article exists), with a hook. Do NOT repeat or "
                    "overlap these done topics: " + "; ".join(avoid[-150:])
                  # 05.12 хозяин: «бомбезные» идеи — крючок-загадка, как «This jet shot itself down. How?»
                  + "\nMake them BOMBASTIC: each hook is a short shocking paradox or mystery the viewer must stay to resolve "
                    "(e.g. 'This jet shot itself down. How?', 'Pig War 1859: One dead pig nearly started a war', "
                    "'The pope they put on trial after death'). Niche hits 05.12 (yt-dlp): 'This tank used to hit itself. Why?' 2.9M, "
                    "'Why England Banned Peasants from Wearing Pointy Shoes' 423K, 'Maus Tank: Outrun by a Jogging Soldier' 379K, "
                    "'Why Did Rome Station 30,000 Troops on One Island' 1.1M. Hook = 4-9 words with a concrete number or detail. "
                    "Real, verifiable, little-known facts; no clickbait lies."
                  + '\nReturn ONLY a JSON array of objects {"t": "Topic: short hook (with year)", "cat": "<key>"}.',
                  max_tokens=6000, chain="story")   # идеи — сильной моделью Anthropic (Sonnet), проверки остаются дешёвыми
    try:
        got = H.parse_json(raw)
    except Exception:  # noqa: BLE001
        got = [{"t": json.loads(f'"{x}"')} for x in re.findall(r'"t"\s*:\s*"((?:[^"\\\n]|\\.){10,})"', raw or "")]
    out = []
    for g in got:
        if isinstance(g, dict) and isinstance(g.get("t"), str) and len(g["t"]) > 8:
            k = _cat_key(str(g.get("cat", "")))
            g["cat"] = "техника" if kind == "motion" else STORY.get(k, (str(g.get("cat", ""))[:30],))[0]
            out.append(g)
    return out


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
    for it in items(old):   # «hold» (ждут «да» хозяина) переживают перепланировку
        if it.get("status") == "hold":
            m["days"].setdefault(it["date"], []).append(it)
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
    horizon = now + dt.timedelta(hours=72)   # 05.12: делать заранее (~3 дня запаса), чтобы каждый день было 5 готовых
    todo = sorted((it for it in items(m) if it["status"] == "plan" or (it["status"] == "error" and it.get("tries", 0) < 2
                                                                            and time.time() - _ts(it.get("started")) > 3600)),
                  key=lambda x: x["time"])
    nxt = next((it for it in todo if _utc(it["time"]) <= horizon), None)
    if nxt:
        _bg("make", nxt["id"])
    return True


def relayout(from_date: str = "") -> str:
    """05.12 хозяин: «каждый день по 5». Ровно 5 роликов в сутки (UTC-дата), по слотам SLOTS_UTC, без дыр:
    сначала готовые/отложенные, потом упавшие (пересборка), потом план. Выложенное и hold не двигает."""
    from_date = from_date or (_now() + dt.timedelta(hours=2)).date().isoformat()
    m = load()
    per = m.get("per_day", 5)
    busy: dict[str, set] = {}
    for t in _taken(m):
        busy.setdefault(t[:10], set()).add(t)
    for it in items(m):
        if it["status"] not in ("uploaded", "published"):
            busy.get(it["time"][:10], set()).discard(it["time"])
    order = {"ready": 0, "postponed": 0, "error": 1, "plan": 2}
    q = sorted((it for it in items(m) if it["status"] in order and not (it["status"] == "error" and it.get("tries", 0) >= 2)),
               key=lambda x: (order[x["status"]], x["time"]))
    d = dt.date.fromisoformat(from_date)
    moved = 0
    while q:
        day = d.isoformat()
        taken = busy.get(day, set())
        free = [f"{day}T{s}:00Z" for s in SLOTS_UTC if f"{day}T{s}:00Z" not in taken]
        for t in free[:max(0, per - len(taken))]:
            if not q:
                break
            it = q.pop(0)
            if it["time"] != t:
                it["time"], moved = t, moved + 1
            it["date"] = day
        d += dt.timedelta(days=1)
    days: dict[str, list] = {}
    for it in items(m):
        days.setdefault(it.get("date") or it["time"][:10], []).append(it)
    m["days"] = {k: sorted(v, key=lambda x: x["time"]) for k, v in sorted(days.items())}
    save(m)
    return f"Расписание: по {per} в день с {from_date}, перенесено {moved}."


def refresh_ideas(from_date: str = "", to_date: str = "9999") -> str:
    """05.12 хозяин: новые «бомбезные» темы для ещё не начатых роликов (status=plan) с from_date. Готовое не трогает."""
    from_date = from_date or (dt.date.today() + dt.timedelta(days=1)).isoformat()
    m = load()
    todo = [it for it in items(m) if it["status"] == "plan" and from_date <= it["date"] <= to_date]
    if not todo:
        return "Нет запланированных тем для обновления."
    avoid = _done_titles() + [it["topic"] for it in items(m) if it not in todo]
    seen = [_head_keys(t) for t in avoid]
    hint = _analytics()
    n = 0
    for kind in ("motion", "photo"):
        need = [it for it in todo if it["kind"] == kind]
        pool: list[dict] = []
        for _ in range(4):
            if len(pool) >= len(need):
                break
            for g in _ask(min(40, len(need) - len(pool) + 5), kind, avoid + [p["t"] for p in pool], hint):
                if not _dup(g["t"], seen):
                    seen.append(_head_keys(g["t"]))
                    pool.append(g)
        for it, g in zip(need, pool):
            it.update(topic=g["t"], cat=str(g.get("cat", ""))[:30], note=f"новая идея {time.strftime('%d.%m')}")
            n += 1
    save(m)
    return f"Обновил {n} тем с {from_date}."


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
        elif cmd == "relayout":
            msg = relayout(a[1] if len(a) > 1 else "")
        elif cmd == "mix":
            msg = mix_review(force=True)
        elif cmd == "ideas":
            msg = refresh_ideas(a[1] if len(a) > 1 else "")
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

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
import os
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


class _Lock:
    """21.12 аудит #337: карту пишут демон, сборки и команды чата — общий замок (flock) на время «прочитал-поправил-записал»."""
    depth = 0
    fh = None

    def __enter__(self):
        import fcntl
        if _Lock.depth == 0:
            _Lock.fh = open(MAP_F.with_suffix(".lock"), "a+")
            fcntl.flock(_Lock.fh, fcntl.LOCK_EX)
        _Lock.depth += 1
        return self

    def __exit__(self, *_a):
        import fcntl
        _Lock.depth -= 1
        if _Lock.depth == 0 and _Lock.fh is not None:
            fcntl.flock(_Lock.fh, fcntl.LOCK_UN)
            _Lock.fh.close()
            _Lock.fh = None


def _uniq_ids(m: dict) -> int:
    """21.12 аудит #357: два пункта с одним id (relayout/rebalance) — второй никогда не собирался под своим номером.
    Повтор получает новый id по своему времени; пункт, который сейчас делается, id не меняет."""
    its = sorted(items(m), key=lambda it: it.get("status") != "making")
    every, seen, n = {it.get("id") for it in its}, set(), 0
    for it in its:
        if it.get("id") in seen:
            base = f"{it['time'][:10]}-{it['time'][11:13]}"
            new, k = base, 2
            while new in seen or new in every:
                new, k = f"{base}-{k}", k + 1
            it["id"], n = new, n + 1
            every.add(new)
        seen.add(it.get("id"))
    return n


def save(m: dict) -> None:
    m["updated"] = time.strftime("%F %T")
    _uniq_ids(m)
    with _Lock():
        tmp = MAP_F.with_suffix(f".{os.getpid()}.tmp")   # у каждого процесса свой временный файл
        tmp.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(MAP_F)
    export_ui(m)


def save_item(it: dict, reserve: dict | None = None) -> dict:
    """21.12 #337: записать ОДИН пункт в свежую карту. Сборка держала копию карты час и затирала всё, что за это время
    сделали демон и команды чата; теперь после долгой работы в файл уходит только свой пункт."""
    with _Lock():
        m = load()
        for day, row in m.get("days", {}).items():
            for i, x in enumerate(row):
                if x["id"] == it["id"] and x.get("date") == it.get("date"):   # id бывают двойные (#357) — сверяем и день
                    row[i] = it
                    break
            else:
                continue
            break
        if reserve is not None:
            m["reserve"] = reserve
        save(m)
    return m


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
        view["days"].append({"date": d, "items": [{k: it.get(k) for k in ("n", "topic", "kind", "time", "status", "url", "note", "title", "cat", "trick", "viral")}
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
    if "техник" in low:   # #355: фото-ролик про технику — к технике, а не в «прочее»
        return "tech"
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
            k = "tech" if it["kind"] == "motion" else (it.get("cat_key") or _cat_key(it.get("cat", "")))   # #355
            agg.setdefault(k, []).append(views[vid.group(1)])
    avg = {k: sum(v) / len(v) for k, v in agg.items()}
    known = {k: avg[k] for k in STORY if len(agg.get(k, [])) >= 2}
    if sum(len(agg.get(k, [])) for k in STORY) < 10:   # 21.12 аудит #355: по 1–2 роликам на рубрику веса не меняем
        known = {}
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


_GENERIC = {"uss", "hms", "ss", "the", "why", "how", "what", "this", "that", "who", "when", "battle", "war", "great", "first",
            "last", "world", "island", "king", "queen", "empire", "roman", "ancient", "operation", "lost", "secret", "mystery",
            "disaster", "ship", "tank", "jet", "plane", "bomb", "army", "navy", "city", "man", "woman", "one", "two", "only",
            "american", "british", "german", "soviet", "french", "japanese", "russian", "real", "true", "history", "story",
            "inside", "fighter", "bomber", "submarine", "missile", "rifle", "gun", "they", "his", "her", "its", "did", "was",
            "were", "after", "before", "nazi", "hitler", "ww2", "wwii", "ww1", "cold", "survivor", "explained"}


def _names(t: str) -> set[str]:
    """Имена по всей строке (#354): слова с большой буквы и марки с цифрами (P-38, F-117) — без общих слов и годов."""
    out = set()
    for w in re.findall(r"[A-Za-z][\w\-]*\d[\w\-]*|[A-Z][a-z][\w\-]{2,}|[A-Z]{3,}", t or ""):
        lw = w.lower()
        if lw not in _GENERIC and lw not in H._STOP:
            out.add(lw)
    return out


def _dup(t: str, seen: list[set], series: bool = False, names: list[set] | None = None) -> bool:
    k = _head_keys(t)
    if series:   # 07.12: серия по своему хиту — тот же предмет можно, если в заголовке темы есть новый угол (≥2 новых слова)
        return not k or any(k & s and len(k - s) < 2 for s in seen)
    if not k or any(len(k & s) >= max(1, min(2, len(k), len(s))) for s in seen):
        return True
    # 21.12 аудит #354: главное имя может стоять не в начале («What Happened to the USS Thresher?» ↔ «Thresher submarine
    # disaster 1963»). Повтор, если имя из заголовка новой темы есть среди имён готовой (или общих имён ≥ 2).
    nk = _names(t)
    hn = nk & k
    for s in (names or seen):
        sh = hn & s
        if len(nk & s) >= 2 or (sh and (len(sh) >= min(2, len(hn)) or any(c.isdigit() for w in sh for c in w))):
            return True
    return False


# 07.12 (хозяин: «вирусные ролики, как у нишевых каналов с 60–108 роликами и 20 тыс. подписчиков»): тема = ОДИН предмет
# или человек + ОДИН парадокс, по приёму из yt_growth.tricks(); широкие обзоры (целая война/эпоха, списки) отсекаем кодом.
BROAD_RE = re.compile(r"\b(history of|story of|explained|everything (about|you)|documentary|overview|timeline|facts about|"
                      r"top \d+|\d+ (facts|things|reasons|times|secrets)|rise and fall|evolution of|origins of|guide to|"
                      r"what (really )?happened (in|during)|life in (ancient|medieval))\b", re.I)
WAR_RE = re.compile(r"^(the )?((first|second|american|english|spanish|russian|french|korean|vietnam|cold|gulf|napoleonic|punic|"
                    r"crimean|boer|opium|hundred years'?|thirty years'?|great|roman|byzantine|ottoman|mongol|british|ancient|medieval) )*"
                    r"(world war( i{1,2}| one| two| [12])?|civil war|wars?|wwii|ww2|ww1|revolution|empire|crusades?|middle ages|"
                    r"renaissance|rome|egypt|greece|china|history)\s*(\(?\d{4}(\s*[-–]\s*\d{2,4})?\)?)?$", re.I)


def _broad(t: str) -> bool:
    """Широкая обзорная тема («History of…», «…Explained», целая война или эпоха, список фактов) — такие у нас проваливаются."""
    head = re.split(r"[:—–(]", t)[0].strip()
    return bool(BROAD_RE.search(t) or WAR_RE.match(head))


def _idea(g: dict) -> dict:
    """Поля пункта карты из идеи мозга: тема, рубрика, приём роста и черновик названия."""
    return {"topic": g["t"], "cat": str(g.get("cat", ""))[:30], "trick": str(g.get("trick", ""))[:30],
            "title_idea": str(g.get("title", ""))[:90], "cat_key": str(g.get("ck", ""))[:12]}   # #355: ключ рубрики


def _ask(n: int, kind: str, avoid: list[str], hint: str) -> list[dict]:
    if kind == "motion":
        what = ("ONE specific machine or weapon each. Mix two kinds: (a) a military machine (tank, fighter jet, bomber, "
                "helicopter, battleship, submarine, artillery) with a surprising paradox, flaw, accident or secret mechanism "
                "(like 'This tank hit itself. Why?'); (b) ~40% HOW IT WORKS explainers of real weapons and tech, shown in 3D "
                "step by step: missile launch and guidance, GBU-57 bunker buster going through 60 m of rock, cluster bombs "
                "opening, FPV drones, torpedoes, ejection seats, radar stealth, AI targeting (like 'This bomb goes through "
                "a mountain. How?'). The machine name comes first, e.g. 'GBU-57: ...'. "
                'Use "cat": "техника".')
    else:
        cnt = _counts(n, mix()["w"])
        what = ("strong history stories, NOT about a single machine or a whole war. Exactly this mix: "
                + "; ".join(f"{c} x {STORY[k][1]} (\"cat\": \"{k}\")" for k, c in cnt.items() if c)
                + ". One person, one object or one strange moment, with concrete names, places and years. "
                  "No broad overviews ('the history of X', 'X explained').")
    import yt_growth
    tr = [t for t in yt_growth.tricks() if t.get("for", "any") in ("any", kind)]
    what += (" PROVEN FORMATS (from small Shorts channels that reached 10k+ subscribers with only dozens of videos). Every topic "
             "must use exactly ONE of them and name it in \"trick\": "
             + " | ".join(f"{t['id']} = {t['rule']} (title like: {t['title']})" for t in tr)
             + ". A topic is ONE thing or ONE person plus ONE paradox the viewer can retell in one sentence. "
               "Reject broad overviews: whole wars or eras, 'history of', 'explained', lists of facts.")
    g = mix()
    ts = {k: v for k, v in (g.get("trick_stats") or {}).items() if v.get("n", 0) >= 2}
    if ts:
        what += " Our own average views by format (use the winners more often): " + ", ".join(f"{k} {v['avg']}" for k, v in ts.items()) + "."
    if "series" in {t["id"] for t in tr} and g.get("vids"):   # свои выбросы (≥1,5 медианы) — кандидаты на продолжение
        vv = sorted(g["vids"].values(), key=lambda v: -v.get("v", 0))
        medv = vv[len(vv) // 2].get("v", 0) if vv else 0
        hits = [v["t"] for v in vv[:8] if v.get("v", 0) >= 1.5 * max(medv, 1)]
        if hits:
            what += " Our own hits that may get a 'series' follow-up: " + "; ".join(hits) + "."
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
                  + '\nReturn ONLY a JSON array of objects {"t": "Topic: short hook (with year)", "cat": "<key>", '
                    '"trick": "<format id>", "title": "YouTube title by that format, 25-55 characters, searchable noun in the first 3 words"}.',
                  max_tokens=14000, chain="story")   # идеи — сильной моделью Anthropic (Sonnet), проверки остаются дешёвыми
    # 07.12: 6000 не хватало — на фото-темы Sonnet тратит ~9 тыс. токенов размышления и возвращал пустой ответ (уходило к слабой модели)
    try:
        got = H.parse_json(raw)
    except Exception:  # noqa: BLE001
        got = []
        for x in re.findall(r"\{[^{}]*\}", raw or ""):   # ответ оборвался — берём целые объекты по одному
            try:
                got.append(json.loads(x))
            except ValueError:
                pass
    out = []
    ids = {t["id"] for t in tr}
    strict = sum(1 for g in got if isinstance(g, dict) and g.get("trick") in ids) * 2 >= max(1, len(got))   # мозг соблюдал формат
    for g in got:
        if isinstance(g, dict) and isinstance(g.get("t"), str) and len(g["t"]) > 8:
            if _broad(g["t"]):
                log(f"видеокарта: широкая тема отсеяна — {g['t'][:70]}")
                continue
            if g.get("trick") not in ids:
                if strict:
                    log(f"видеокарта: тема без приёма отсеяна — {g['t'][:70]}")
                    continue
                g["trick"] = ""
            k = _cat_key(str(g.get("cat", "")))
            g["cat"] = "техника" if kind == "motion" else STORY.get(k, (str(g.get("cat", ""))[:30],))[0]
            g["ck"] = "tech" if kind == "motion" else (k if k in STORY else "other")   # 21.12 аудит #355
            out.append(g)
    return out


KEEP = ("hold", "ready", "postponed", "uploaded", "published", "making")   # это пересоставление карты не трогает
PLAN_ASK = H.MEM / "plan_confirm.txt"


def _day_kinds(m: dict, per: int) -> list[str]:
    """Виды роликов на день. 21.12: пока 3D на паузе (есть флаг memory/history/motion_hold.txt) — только фото-истории,
    иначе продление карты само вернуло бы 3D-слоты (~17.01). Флаг убрали — прежняя смесь 3 фото + 2 3D."""
    kinds = (KINDS * 3)[:per]
    return ["photo"] * per if (H.MEM / "motion_hold.txt").exists() else kinds


def _keep_ahead(m: dict) -> None:
    """21.12 аудит #341: план кончался (07.01) без автопродления. Раз в 6 ч: осталось меньше 14 дней карты → добавить слоты
    на 3 недели вперёд; есть близкие слоты без темы → запросить темы (в фоне)."""
    if time.time() - m.get("ahead_at", 0) < 6 * 3600:
        return
    today = dt.date.today()
    last = max((it["time"][:10] for it in items(m)), default=today.isoformat())
    with _Lock():
        mm = load()
        mm["ahead_at"] = time.time()
        if time.strftime("%F") != str(mm.get("capacity_at", "")):   # 21.12 аудит #371: оценка Мака/бюджета — раз в день заново
            mm["capacity"], mm["capacity_at"] = capacity(mm.get("per_day", 5)), time.strftime("%F")
        save(mm)
    _verify_published(load())   # #351: «опубликовано» сверяем с каналом
    if last < (today + dt.timedelta(days=14)).isoformat():
        log("видеокарта: " + extend((today + dt.timedelta(days=21)).isoformat()))
    soon = (today + dt.timedelta(days=10)).isoformat()
    empty = sorted(it["date"] for it in items(load()) if it["status"] == "plan" and not it.get("topic") and it["time"][:10] <= soon)
    if empty and subprocess.run(["pgrep", "-f", r"videomap\.py vm ideas"], capture_output=True).returncode != 0:
        _bg("ideas", empty[0])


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
                if not _dup(g["t"], seen, g.get("trick") == "series"):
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
                it.update(**_idea(g))
            elif pools["photo" if kind == "motion" else "motion"]:   # тем одного вида не хватило — берём другой
                g = pools["photo" if kind == "motion" else "motion"].pop(0)
                it.update(**_idea(g), kind="photo" if kind == "motion" else "motion")
            row.append(it)
        m["days"][day] = [r for r in row if r["topic"]]
    m["reserve"] = pools   # запасные темы — на замену упавшим
    # 21.12 аудит #334: пересоставление стирало ВСЮ карту (keep_done не работал) — пропадали 60+ готовых роликов.
    # Теперь всё, что уже сделано, выложено или делается, переходит в новую карту; новые темы занимают только свободные времена.
    kept = [it for it in items(old) if it.get("status") in KEEP] if keep_done else \
        [it for it in items(old) if it.get("status") == "hold"]
    busy_t = {it["time"] for it in kept}
    kept_ids = {it["id"] for it in kept}
    for day in list(m["days"]):
        m["days"][day] = [x for x in m["days"][day] if x["time"] not in busy_t and x["id"] not in kept_ids]
    for it in kept:
        m["days"].setdefault(it["date"], []).append(it)
    for day in list(m["days"]):
        m["days"][day].sort(key=lambda x: x["time"])
        if not m["days"][day]:
            del m["days"][day]
    if old.get("days"):   # и копия старой карты на всякий случай
        try:
            MAP_F.with_name(f"videomap.before-plan-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(
                json.dumps(old, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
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
    hrs = per_day * bm / 60   # 21.12 аудит #371: «выдержит» было вшито в строку при любых часах
    s = (f"Мак: ~{bm:.0f} мин на ролик → {hrs:.1f} ч сборки в день — "
         + ("выдержит. " if hrs <= 6 else "тяжело (больше 6 ч в день). " if hrs <= 12 else "не выдержит (больше 12 ч в день). ")
         +
         f"Деньги: ≈ ${usd:.3f} на ролик → ≈ ${month:.1f} в месяц при {per_day} в день; бюджет ${budget:.0f}. ")
    s += ("Укладываемся." if month <= budget else f"Бюджета хватит примерно на {max(1, min(per_day, fit))} в день.")
    spent = month_spend()
    s += f" Потрачено в этом месяце ≈ ${spent:.2f}" + (" — бюджет исчерпан, сборка стоит." if spent >= budget else ".")
    return s


def month_spend(month: str = "") -> float:
    """21.12 аудит #349: настоящий расход за месяц — сумма paid_usd из cost.jsonl (сборки, судья, платные голоса)."""
    month = month or time.strftime("%Y-%m")
    tot = 0.0
    try:
        for x in (H.MEM / "cost.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(x)
            except ValueError:
                continue
            if str(r.get("t", "")).startswith(month):
                tot += float(r.get("paid_usd") or 0)
    except OSError:
        pass
    return round(tot, 2)


def over_budget() -> bool:
    """Месячный бюджет (style.json budget_usd_month, $10) исчерпан — новые сборки не начинаем."""
    return month_spend() >= float(H.style().get("budget_usd_month", 10))


# ---------- работа ----------
def _busy() -> bool:
    # 21.12 аудит #335: pgrep не знает \S — проверка не срабатывала никогда. Сборки по карте (vm make/rejudge) сюда НЕ входят:
    # их по одной на вид считает tick() через _running(), иначе на время сборки встала бы и выкладка.
    return subprocess.run(["pgrep", "-f", r"python -u [^ ]*(history_channel\.py (make|auto|retry|batch)|videomap\.py vm plan)"],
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
    try:   # 21.12 аудит #333: нет источника — на канал не идёт без «да» хозяина
        has_src = bool(json.loads((folder / "script.json").read_text(encoding="utf-8")).get("source"))
    except (OSError, ValueError):
        has_src = False
    if not has_src and not (folder / "approved_by_user.txt").exists():
        it.update(status="hold", note="нет источника — текст не проверен, выкладка только после «да» хозяина")
        return
    if (folder / "upload_unknown.txt").exists():   # #338
        it.update(status="hold", note="загрузка оборвалась по таймауту — ролик мог уйти на канал, проверить вручную (дубль!)")
        return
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
    elif "UPLOAD_UNKNOWN" in url:
        it.update(status="hold", note="загрузка оборвалась по таймауту — ролик мог уйти на канал, проверить вручную (дубль!)")
        _alert("загрузка ролика оборвалась по таймауту — проверьте канал, нет ли дубля: " + str(it.get("title") or it["topic"])[:60])
    else:
        it.update(status="ready", note=f"выкладка не удалась: {url[:120]}", retry=time.time() + 6 * 3600)
        log(f"видеокарта: выкладка не удалась: {url[:200]}")
        _alert("выкладка на канал истории не удаётся: " + url[:120])   # 21.12 аудит #339: канал стоял днями молча


def _alert(text: str, every_h: float = 12, name: str = "") -> None:
    """Уведомление хозяину о сбое канала — не чаще раза в every_h часов (и строка в журнале всегда).
    name — свой счётчик (напоминание о придержанных не глушит уведомление о сбое выкладки)."""
    f = H.MEM / (f"channel_alert_{name}.txt" if name else "channel_alert.txt")
    try:
        if f.exists() and time.time() - f.stat().st_mtime < every_h * 3600:
            return
        f.write_text(time.strftime("%F %T ") + text + "\n", encoding="utf-8")
        import editor
        editor.notify("Канал истории: " + text[:180])
    except Exception as e:  # noqa: BLE001
        log(f"видеокарта: уведомление не ушло ({str(e)[:60]})")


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
        try:   # 07.12: «вирусная» оценка названия и первой фразы по приёмам роста — пока только считаем и записываем
            import yt_growth
            vs = yt_growth.score_folder(it["folder"], it.get("trick", ""), it["id"])
            rw = yt_growth.rework_title(it["folder"], vs, it.get("trick", ""), it["id"]) if vs else None   # 21.12 аудит #352
            if rw:   # один круг доработки названия; снова низко — не блокируем, пометка и выкладка с лучшим вариантом
                vs = dict(vs, score=rw["score"], why=rw["why"] or vs["why"])
                it.update(title=rw["title"], viral_low=rw["low"], viral_first=rw["old_score"])
            if vs:
                it.update(viral=vs["score"], viral_why=vs["why"][:160])
        except Exception as e:  # noqa: BLE001
            log(f"видеокарта: вирусная оценка не посчитана ({str(e)[:80]})")
        if not r["qc"]["ok"]:
            it.update(status="error", note=f"проверка качества: {', '.join(r['qc']['problems'])[:120]}")
            if "[JUDGE]" not in it["note"]:   # #343: немой судья (сеть) — не брак ролика, в предохранитель не идёт
                _streak(it["kind"], it["note"])
        else:
            it.update(status="ready")
            _streak(it["kind"], None)
            # 21.12 аудит #340: свежий ролик не лезет без очереди — если раньше него ждут готовые, его выложит tick() по порядку
            if not any(x["status"] in ("ready", "postponed") and x.get("folder") and x["time"] < it["time"] for x in items(m)):
                _upload(m, it)
    except Exception as e:  # noqa: BLE001
        m = load()
        it = next(x for x in items(m) if x["id"] == item_id)
        if "нет надёжного источника" in str(e):   # 21.12 src-wiki: статьи про тему нет — не брак и не повтор, ждёт решения хозяина
            it.update(status="hold", note=("нет надёжного источника — ролик не собран: " + str(e))[:200])
            save_item(it, m.get("reserve"))
            return f"видеокарта: {it['id']} — {RU.get('hold', 'hold')}: {it['topic']}"
        it.update(status="error", note=str(e)[:150])
        _streak(it["kind"], str(e))   # #343
        # #354: замена из запаса шла без проверки повторов — так в карте оказался второй P-38
        _seen = [_head_keys(x["topic"]) for x in items(m) if x.get("topic") and x["id"] != it["id"]]
        for _k in ("motion", "photo"):
            m.setdefault("reserve", {})[_k] = [g for g in m["reserve"].get(_k, [])
                                               if isinstance(g, dict) and g.get("t") and not _dup(g["t"], _seen)]
        if "нет 3D-модели" in str(e) and it["kind"] == "motion":
            # 07.12 хозяин: техника — только 3D (2 в день). Нет модели → другая техника из запаса, вид остаётся motion
            res = m.setdefault("reserve", {}).setdefault("motion", [])
            if len(res) < 3:
                try:
                    res += [g for g in _ask(10, "motion", _done_titles() + [x["topic"] for x in items(m)], "")]
                except Exception:  # noqa: BLE001
                    pass
            if res:
                g = res.pop(0)
                it.update(**_idea(g), status="plan", tries=0,
                          note=f"нет 3D-модели для «{it['topic'][:40]}» → другая техника")
        elif it.get("tries", 0) >= 2:   # две неудачи — меняем тему на запасную того же вида
            res = m.get("reserve", {}).get(it["kind"], [])
            if res:
                g = res.pop(0)
                it.update(**_idea(g), status="plan", tries=0,
                          note=f"тема заменена после ошибки: {str(e)[:60]}")
    save_item(it, m.get("reserve"))   # #337: только свой пункт — в свежую карту
    return f"видеокарта: {it['id']} — {RU.get(it['status'], it['status'])}: {it.get('title') or it['topic']}"


def _streak(kind: str, note: str | None) -> bool:
    """21.12 аудит #343: предохранитель. note=None — удачная сборка (счёт с нуля). 3 одинаковых отказа подряд у вида →
    файл memory/history/<вид>_autostop.txt (tick этот вид не собирает) + уведомление. Снять: «включи видеокарту»."""
    f = H.MEM / "fail_streak.json"
    try:
        st = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    st[kind] = [] if note is None else (st.get(kind, []) + [re.sub(r"\d+", "#", note).strip()[:40]])[-3:]
    try:
        f.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    if note is None or len(st[kind]) < 3 or len(set(st[kind])) != 1:
        return False
    (H.MEM / f"{kind}_autostop.txt").write_text(time.strftime("%F %T ") + note[:300] + "\n", encoding="utf-8")
    what = "3D-ролики" if kind == "motion" else "фото-истории"
    log(f"видеокарта: 3 одинаковых отказа подряд — {what} остановлены: {note[:120]}")
    _alert(f"3 одинаковых отказа подряд — {what} остановлены ({note[:90]}). Включить снова: «включи видеокарту».", name="autostop")
    return True


def _make_until() -> bool:
    """#372: «сделай всё до даты» действует, пока дата в make_until.txt не прошла."""
    try:
        d = (H.MEM / "make_until.txt").read_text().strip()[:10]
        return dt.date.fromisoformat(d) >= dt.date.today()
    except (OSError, ValueError):
        return False


def _hold_remind(m: dict) -> None:
    """21.12 аудит #388: придержанные (hold) ролики — напоминание раз в сутки, пока хозяин не решит."""
    hold = [it for it in items(m) if it.get("status") == "hold"]
    if hold:
        names = "; ".join(f"«{str(it.get('title') or it['topic'])[:40]}»" for it in hold[:3])
        _alert(f"{len(hold)} ролик(ов) придержано и ждут вашего решения: {names}" + (" …" if len(hold) > 3 else "")
               + ". Скажите «покажи видеокарту».", every_h=24, name="hold")


def _verify_published(m: dict) -> int:
    """21.12 аудит #351: «опубликовано» ставилось по часам. Раз в 6 ч сверяем со списком роликов канала (yt_dash):
    ролика нет на канале или он так и не стал публичным → hold с пометкой + уведомление. Нет данных — ничего не меняем."""
    try:
        import yt_dash
        d = yt_dash.served()
        h = next(c for c in d.get("channels", []) if c.get("key") == "hist" and not c.get("error"))
        vids = {v["id"]: v.get("privacy", "") for v in h.get("videos", []) if v.get("id")}
        oldest = min((str(v["date"])[:10] for v in h.get("videos", []) if v.get("date")), default="")
    except Exception:  # noqa: BLE001
        return 0
    if not vids:
        return 0
    now, bad = _now(), []
    for it in items(m):
        vid = re.search(r"(?:youtu\.be/|v=|shorts/)([\w-]{11})", it.get("url") or "")
        if it.get("status") != "published" or not vid or not (now - dt.timedelta(days=7) < _utc(it["time"]) < now - dt.timedelta(hours=3)):
            continue   # проверяем свежие (последние 7 дней — они точно в списке из 50 последних роликов)
        p = vids.get(vid.group(1))
        if p is None and not (oldest and oldest < it["time"][:10]):
            continue   # список (50 последних) может не доставать до этого ролика — «не найден» только если достаёт
        if p is None or p != "public":
            it.update(status="hold", note=("YouTube: ролик не найден на канале (удалён или отклонён?)" if p is None
                                           else f"YouTube: ролик так и не стал публичным ({p})") + " — проверить")
            save_item(it)
            bad.append(str(it.get("title") or it["topic"])[:50])
    if bad:
        _alert("на канале нет или не открылись ролики: " + "; ".join(bad[:3]), name="verify")
    return len(bad)


STALE_S = 3 * 3600   # 21.12: «делается» дольше 3 ч без живого процесса — сборка умерла


def _running() -> set[str]:
    """id пунктов, у которых сейчас жив процесс `videomap.py vm make|rejudge <id>`."""
    try:
        ps = subprocess.run(["pgrep", "-fl", r"videomap\.py vm (make|rejudge)"], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        return set()
    return {ln.split()[-1] for ln in ps.splitlines() if ln.strip()}


def unstick(m: dict, running: set[str] | None = None) -> int:
    """21.12: 10 роликов висели в «делается» по 2 недели — процесс сборки убит (пауза, перезагрузка), а статус остался.
    Нет живого процесса и прошло > 3 ч → обратно в очередь (после 3 зависаний — в ошибки, чтобы не крутить вечно)."""
    running = _running() if running is None else running
    n = 0
    for it in items(m):
        if it["status"] == "making" and it["id"] not in running and time.time() - _ts(it.get("started")) > STALE_S:
            if it.get("tries", 0) >= 3:
                it.update(status="error", note="сборка зависала 3 раза подряд")
            else:
                it.update(status="plan", note="сборка зависла — возвращён в очередь")
            n += 1
    return n


def _judge_only(it: dict) -> bool:
    """Ошибка только из-за того, что судья не ответил (сеть), а не из-за брака ролика."""
    return it["status"] == "error" and "[JUDGE]" in (it.get("note") or "") and bool(it.get("folder")) \
        and (Path(it["folder"]) / "final.mp4").exists()


def rejudge(item_id: str) -> str:
    """21.12: судья не смог проверить кадры (таймаут сети) — это не брак. Тот же ролик без пересборки ещё раз идёт
    к судье (в creative_plus._vision три зрения по очереди: Claude → Gemini → OpenRouter)."""
    m = load()
    it = next((x for x in items(m) if x["id"] == item_id), None)
    if not it or not it.get("folder"):
        return f"видеокарта: нечего перепроверять ({item_id})"
    d = Path(it["folder"])
    it.update(judge_tries=it.get("judge_tries", 0) + 1, judge_at=time.time())
    save(m)
    import video_judge
    try:
        sc = json.loads((d / "script.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        sc = {}
    jp = video_judge.check(d / "final.mp4", d, sc.get("title", it["topic"]))
    try:   # остальные замечания сборки (звук, длина, чёрные кадры) остаются в силе
        res = json.loads((d / "result.json").read_text(encoding="utf-8"))
        old = [p for p in res.get("qc", {}).get("problems", []) if not re.match(r"\[[A-Z]+\]", p)]
        res.setdefault("qc", {}).update(problems=old + jp, ok=not (old + jp))
        (d / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    except (OSError, ValueError):
        old = []
    m = load()
    it = next(x for x in items(m) if x["id"] == item_id)
    probs = old + jp
    if not probs:
        it.update(status="ready", note="судья перепроверил: принято")
        _upload(m, it)
    elif any(p.startswith("[JUDGE]") for p in jp):
        it.update(status="error", note=f"проверка качества: {jp[0][:110]}")   # сеть всё ещё лежит — попробуем позже
    else:
        it.update(status="error", note=f"проверка качества: {', '.join(probs)[:120]}")
    save(m)
    return f"видеокарта: {it['id']} — перепроверка судьи: {RU.get(it['status'], it['status'])} ({(it.get('note') or '')[:80]})"


def tick() -> bool:
    """Шаг автопилота по карте. True — карта ведёт канал (старый автопилот не нужен)."""
    m = load()
    if not m.get("days"):
        return False
    if not m.get("on", True):   # 21.12 аудит #336: «пауза видеокарты» включала старый автопилот с выкладкой. Пауза = тишина.
        return True
    now = _now()
    changed = False
    for it in items(m):   # опубликованные по времени
        if it["status"] == "uploaded" and _utc(it["time"]) <= now:
            it["status"] = "published"
            changed = True
    running = _running()
    if unstick(m, running):   # 21.12: зависшие «делается» — обратно в очередь
        changed = True
    if changed:
        save(m)
    if _busy():
        return True
    # 0) судья не ответил (сеть) — перепроверить тот же ролик, без пересборки: до 6 раз, не чаще раза в 30 мин
    for it in items(m):   # 21.12 аудит #361: после 6 неудач не зависаем навсегда — через 12 ч новый круг и уведомление
        if _judge_only(it) and it.get("judge_tries", 0) >= 6 and time.time() - it.get("judge_at", 0) > 12 * 3600:
            it["judge_tries"] = 0
            save_item(it)
            _alert("судья роликов не отвечает больше 12 часов — готовые ролики ждут проверки")
    jq = next((it for it in items(m) if _judge_only(it) and it.get("judge_tries", 0) < 6
               and time.time() - it.get("judge_at", 0) > 1800 and it["id"] not in running), None)
    if jq:
        _bg("rejudge", jq["id"])
        return True
    # 1) готовые/отложенные — выложить (по одному за шаг)
    for it in sorted(items(m), key=lambda x: x["time"]):   # #340: строго по времени публикации — старые готовые первыми
        if it["status"] in ("ready", "postponed") and it.get("folder") and time.time() >= it.get("retry", 0):
            _upload(m, it)
            m = save_item(it)   # #337: загрузка шла минуты — пишем только этот пункт в свежую карту
            if it["status"] in ("uploaded", "hold"):
                return True
            # 06.12: лимит YouTube — отложенные ждут, но сборка НЕ должна стоять (раньше шаг заканчивался тут и ролики не делались)
            with _Lock():
                m = load()
                for x in items(m):
                    if x["status"] == "postponed":
                        x["retry"] = max(x.get("retry", 0), it.get("retry", 0))
                save(m)
            break
    _keep_ahead(m)   # #341: план не должен кончаться молча
    _hold_remind(m)   # 21.12 аудит #388: придержанные ролики ждут неделями без напоминания
    # 2) собрать следующий ролик: за сутки до публикации (не раньше), строго по порядку времени
    # 21.12 аудит #372: ночная тишина отключается только пока дата в make_until.txt не прошла (раньше — навсегда, по наличию файла)
    if not 7 <= dt.datetime.now(TZ).hour < 24 and not _make_until():   # 06.12: «сделай все сейчас» — и ночью
        return True
    if over_budget():   # 21.12 аудит #349: бюджет $/месяц теперь останавливает новые сборки
        _alert(f"месячный бюджет канала исчерпан (≈ ${month_spend():.2f}) — новые ролики не собираю до 1-го числа", name="budget")
        return True
    horizon = now + dt.timedelta(hours=72)   # 05.12: делать заранее (~3 дня запаса), чтобы каждый день было 5 готовых
    try:   # 06.12 хозяин: «до 15 декабря сделай все видео» — memory/history/make_until.txt (YYYY-MM-DD) расширяет запас
        until = dt.datetime.fromisoformat((H.MEM / "make_until.txt").read_text().strip() + "T23:59:00+00:00")
        horizon = max(horizon, until)
    except (OSError, ValueError):
        pass
    todo = sorted((it for it in items(m) if (it["status"] == "plan" and it.get("topic")) or (it["status"] == "error" and it.get("tries", 0) < 2
                                                                            and not _judge_only(it)
                                                                            and time.time() - _ts(it.get("started")) > 3600)),
                  key=lambda x: x["time"])
    # 06.12: одновременно шло 11 сборок (ждали Unreal в очереди) — Mac перегружен, Wikimedia отвечала 429.
    # Теперь не больше одной сборки каждого вида сразу: одна фото-история и один 3D-ролик.
    busy = {it["kind"] for it in items(m) if it["id"] in running}
    if (H.MEM / "motion_hold.txt").exists():   # 21.12: рецепт 3D чинится — не жечь часы рендера на заведомый брак
        busy.add("motion")
    for k in ("motion", "photo"):   # 21.12 аудит #343: предохранитель — 3 одинаковых отказа подряд остановили этот вид
        if (H.MEM / f"{k}_autostop.txt").exists():
            busy.add(k)
    nxt = next((it for it in todo if _utc(it["time"]) <= horizon and it["kind"] not in busy), None)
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
    order = {"ready": 0, "postponed": 0, "error": 1, "plan": 2}
    q = sorted((it for it in items(m) if it["status"] in order and not (it["status"] == "error" and it.get("tries", 0) >= 2)),
               key=lambda x: (order[x["status"]], x["time"]))
    # 21.12 канал: слот держат только те, что реально выйдут в это время — в сборке, в расписании YouTube, выложенные
    # (и всё, что стоит на канале по uploaded.txt). hold и мёртвые ошибки слот НЕ держат — иначе дни по 1–3 ролика.
    _keep = {"making", "scheduled", "uploaded", "published"}
    _all = {it["time"] for it in items(m)}
    busy = {}
    for t in _taken(m):
        if t not in _all:
            busy.setdefault(t[:10], set()).add(t)
    for it in items(m):
        if it["status"] in _keep:
            busy.setdefault(it["time"][:10], set()).add(it["time"])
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


def rebalance(from_date: str, until: str) -> str:
    """07.12 хозяин: каждый день 3 истории (photo) + 2 техники (motion, 3D). Не начатые темы перекладываются по дням,
    не хватает техники — новые темы техники от мозга. Готовое, выложенное и hold не трогает."""
    m = load()
    per = m.get("per_day", 5)
    _k = _day_kinds(m, per)
    want = {"motion": _k.count("motion"), "photo": _k.count("photo")}
    plan_its = [it for it in items(m) if it["status"] in ("plan", "ready", "postponed") and from_date <= it["time"][:10] <= until]   # готовые, но не выложенные тоже двигаем
    pools = {k: sorted([it for it in plan_its if it["kind"] == k], key=lambda x: (x["status"] == "plan", "закреп" not in x.get("note", ""), x["time"]))
             for k in ("motion", "photo")}
    fixed: dict[str, dict] = {}
    for it in items(m):
        day = it["time"][:10]
        if from_date <= day <= until and it["status"] not in ("plan", "ready", "postponed", "hold"):
            fixed.setdefault(day, {"motion": 0, "photo": 0})[it["kind"]] += 1
    days = sorted({it["time"][:10] for it in plan_its} | set(fixed))
    need_motion = sum(max(0, want["motion"] - fixed.get(d, {}).get("motion", 0)) for d in days) - len(pools["motion"])
    if need_motion > 0:
        avoid = _done_titles() + [it["topic"] for it in items(m)]
        seen = [_head_keys(t) for t in avoid]
        for _ in range(4):
            if need_motion <= 0:
                break
            for g in _ask(min(40, need_motion + 5), "motion", avoid, _analytics()):
                if need_motion > 0 and not _dup(g["t"], seen, g.get("trick") == "series"):
                    seen.append(_head_keys(g["t"]))
                    pools["motion"].append({"id": "", "kind": "motion", **_idea(g),
                                            "status": "plan", "note": "техника 07.12", "tries": 0, "folder": None, "url": None})
                    need_motion -= 1
    slots: list[tuple[str, str]] = []   # (time, kind) свободные слоты по дням
    for d in days:
        taken = {it["time"] for it in items(m) if it["time"][:10] == d and it["status"] not in ("plan", "ready", "postponed")}
        free = [f"{d}T{s}:00Z" for s in SLOTS_UTC if f"{d}T{s}:00Z" not in taken]
        f = fixed.get(d, {"motion": 0, "photo": 0})
        nm = max(0, want["motion"] - f["motion"])
        free_n = free[:max(0, per - sum(f.values()))]
        mot = set(sorted(range(len(free_n)), key=lambda k: (k % 2 == 0, k))[:nm])   # техника — в «чётные» слоты (15:00, 19:00)
        for k, t in enumerate(free_n):
            slots.append((t, "motion" if k in mot else "photo"))
    for it in plan_its:   # снимаем все не начатые с карты и раскладываем заново
        for dd in m["days"]:
            m["days"][dd] = [x for x in m["days"][dd] if x is not it]
    placed = 0
    for t, k in slots:
        src = pools[k] or pools["photo" if k == "motion" else "motion"]
        if not src:
            break
        it = src.pop(0)
        day = t[:10]
        it.update(time=t, date=day, id=it.get("id") or f"{day}-{t[11:13]}")
        m["days"].setdefault(day, []).append(it)
        placed += 1
    left = pools["motion"] + pools["photo"]
    if left:
        for k in ("motion", "photo"):
            m.setdefault("reserve", {}).setdefault(k, [])[:0] = [{"t": x["topic"], "cat": x.get("cat", "")} for x in pools[k]]
    for d in m["days"]:
        m["days"][d].sort(key=lambda x: x["time"])
    save(m)
    return f"Баланс 3+2: разложено {placed}, в запас {len(left)}."


def extend(until: str) -> str:
    """06.12 хозяин: план на 30 дней — добавить пустые слоты (по per_day в день) до даты until; темы потом даёт refresh_ideas."""
    m = load()
    per = m.get("per_day", 5)
    kinds = _day_kinds(m, per)
    have = {it["time"] for it in items(m)}
    last = max(it["time"][:10] for it in items(m))
    d = dt.date.fromisoformat(last)
    n = 0
    while d.isoformat() <= until:
        day = d.isoformat()
        for k in range(per):
            t = f"{day}T{SLOTS_UTC[k]}:00Z"
            if t in have or sum(1 for it in m["days"].get(day, []) if it["status"] != "hold") >= per:
                continue
            m["days"].setdefault(day, []).append({"id": f"{day}-{k + 1}", "date": day, "n": k + 1, "kind": kinds[k], "time": t,
                                                  "status": "plan", "topic": "", "cat": "", "folder": None, "url": None,
                                                  "note": "", "tries": 0})
            n += 1
        d += dt.timedelta(days=1)
    m["days_n"] = max(m.get("days_n", 30), (dt.date.fromisoformat(until) - dt.date.fromisoformat(m["start"])).days + 1)
    save(m)
    return f"Добавил {n} слотов до {until}."


def refresh_ideas(from_date: str = "", to_date: str = "9999", limit: int = 0) -> str:
    """05.12 хозяин: новые «бомбезные» темы для ещё не начатых роликов (status=plan) с from_date. Готовое не трогает.
    07.12: темы идут по приёмам роста (trick, title_idea); карту перечитываем перед записью — сборка её тоже пишет."""
    from_date = from_date or (dt.date.today() + dt.timedelta(days=1)).isoformat()

    def pick(mm: dict) -> list[dict]:
        got = [it for it in items(mm) if it["status"] == "plan" and from_date <= it["date"] <= to_date
               and "закреп" not in it.get("note", "") and "хозяин" not in it.get("note", "")]   # темы, выбранные хозяином, не трогаем
        if limit:   # 21.12 аудит #360: ближайшие по времени выхода, ещё не обновлённые (раньше — один день по ключу, всегда пусто)
            got = sorted((it for it in got if not it.get("note", "").startswith("новая идея")),
                         key=lambda x: x["time"])[:limit]
        return got

    m = load()
    todo = pick(m)
    if not todo:
        return "Нет запланированных тем для обновления."
    avoid = _done_titles() + [it["topic"] for it in items(m) if it not in todo]
    seen = [_head_keys(t) for t in avoid]
    hint = _analytics()
    pools: dict[str, list[dict]] = {}
    for kind in ("motion", "photo"):
        need = sum(1 for it in todo if it["kind"] == kind)
        pool = pools.setdefault(kind, [])
        for _ in range(4):
            if len(pool) >= need:
                break
            for g in _ask(min(40, need - len(pool) + 5), kind, avoid + [p["t"] for p in pool], hint):
                if not _dup(g["t"], seen, g.get("trick") == "series"):
                    seen.append(_head_keys(g["t"]))
                    pool.append(g)
    m = load()   # свежая карта: пока мозг думал, сборка могла сменить статусы
    n = 0
    for kind, pool in pools.items():
        for it, g in zip([x for x in pick(m) if x["kind"] == kind], pool):
            it.update(**_idea(g), note=f"новая идея {time.strftime('%d.%m')}")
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
    # 21.12 аудит #356: ключ дня не обновлялся при переносе времени — группируем по дате выхода (Ташкент), номера заново
    row = sorted((it for it in items(m) if _utc(it["time"]).astimezone(TZ).date().isoformat() == date), key=lambda x: x["time"])
    row = [dict(it, n=k + 1) for k, it in enumerate(row)]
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
    # #356: тот же день и те же номера, что называет day_text (по дате выхода, а не по ключу дня)
    row = sorted((it for it in items(m) if _utc(it["time"]).astimezone(TZ).date().isoformat() == date), key=lambda x: x["time"])
    if not row:
        return f"На {date} в видеокарте ничего нет."
    cand = [it for k, it in enumerate(row) if (n is None or k + 1 == n)]
    it = next((x for x in cand if x["status"] in ("plan", "error")), None)
    if not it:
        return (f"Ролик {n} на {dt.date.fromisoformat(date):%d.%m} уже {RU.get(cand[0]['status'])} — заменить нельзя." if cand
                else f"На {date} нет ролика номер {n}.")
    old = it["topic"]
    kind = "motion" if H.TECH.search(new_topic) and not H.EVENT.search(new_topic) else "photo"
    it.update(topic=new_topic.strip(), kind=kind, status="plan", note=f"заменено (было: {old[:60]})", tries=0, cat="", trick="", title_idea="")
    save(m)
    return f"Заменил ролик {row.index(it) + 1} на {dt.date.fromisoformat(date):%d.%m}: «{new_topic}» вместо «{old}». Выйдет в {local(it['time'])[-5:]} по Ташкенту."


# ---------- уборка папки роликов (21.12 аудит #387) ----------
CLEAN_ASK = H.MEM / "cleanup_confirm.json"
_KEEP_SUFFIX = (".json", ".txt", ".md")


def _heavy(d: Path) -> list[Path]:
    """Что занимает место: видео, звук, картинки, папки кадров. Сценарий, ссылки и превью остаются (по ним ищутся повторы тем)."""
    try:
        return [p for p in d.iterdir() if p.is_dir() or (p.suffix.lower() not in _KEEP_SUFFIX and p.name != "thumb.jpg")]
    except OSError:
        return []


def _size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    tot = 0
    for r, _ds, fs in os.walk(p):
        for f in fs:
            try:
                tot += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return tot


def clean_candidates(days: int = 14, root: Path | None = None, m: dict | None = None) -> list[dict]:
    """Кандидаты на уборку: (1) выложенные и опубликованные больше days дней назад; (2) брак и черновики — папка не нужна
    карте (не план/готово/ждёт/выложено), не ждёт выкладки и не менялась days дней. Ничего не удаляет."""
    root = root or H.OUT
    m = load() if m is None else m
    act = ("plan", "making", "ready", "postponed", "hold", "uploaded")
    by_folder: dict[str, dict] = {}
    for it in items(m):
        if it.get("folder"):
            by_folder.setdefault(str(Path(it["folder"])), it)
    try:
        keep = {str(Path(x)) for x in H._pend_load().get("dirs", [])} | {str(Path(x)) for x in m.get("leftover_ready", [])}
    except Exception:  # noqa: BLE001
        keep = set()
    try:
        keep |= {str(Path(x)) for x in H._review()}
    except Exception:  # noqa: BLE001
        pass
    cut, out = time.time() - days * 86400, []
    for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        heavy = _heavy(d)
        if not heavy or str(d) in keep or (d / "approved_by_user.txt").exists():
            continue
        it = by_folder.get(str(d))
        up = d / "uploaded.txt"
        if up.exists():
            if up.stat().st_mtime > cut or (it and (it.get("status") != "published" or _utc(it["time"]).timestamp() > cut)):
                continue
            why = "выложен"
        else:
            if it and (it.get("status") in act + ("published",) or _judge_only(it)):
                continue
            try:
                newest = max(p.stat().st_mtime for p in d.iterdir())
            except (OSError, ValueError):
                continue
            if newest > cut:
                continue
            why = "брак/черновик"
        out.append({"dir": str(d), "why": why, "bytes": sum(_size(p) for p in heavy), "files": [str(p) for p in heavy]})
    return sorted(out, key=lambda x: -x["bytes"])


def _trash(paths: list[str]) -> int:
    """В Корзину macOS через Finder (можно вернуть «Вернуть»), не rm."""
    n = 0
    for k in range(0, len(paths), 40):
        chunk = [p for p in paths[k:k + 40] if os.path.exists(p)]
        if not chunk:
            continue
        r = subprocess.run(["osascript", "-e", "on run argv", "-e", "repeat with p in argv",
                            "-e", "set f to (POSIX file (contents of p)) as alias",
                            "-e", 'tell application "Finder" to delete f', "-e", "end repeat", "-e", "end run", *chunk],
                           capture_output=True, text=True, timeout=900)
        n += sum(1 for p in chunk if not os.path.exists(p)) if r.returncode == 0 else 0
    return n


def _gb(b: int) -> str:
    return f"{b / 1e9:.1f} ГБ" if b >= 1e8 else f"{b / 1e6:.0f} МБ"


def cleanup_command(text: str, days: int = 14) -> str | None:
    """«что можно удалить в роликах» → список с размером и вопрос; «да, убери ролики в корзину» (10 мин) → в Корзину."""
    low = (text or "").lower().replace("ё", "е").strip(" .!?")
    if re.match(r"(да|подтверждаю)\b.*(убери|удали|перемести|почисти)\w*.*(ролик|видео|корзин)", low):
        try:
            ask = json.loads(CLEAN_ASK.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if time.time() - ask.get("at", 0) > 600:
            CLEAN_ASK.unlink(missing_ok=True)
            return "Список для уборки устарел — скажите ещё раз «что можно удалить в роликах»."
        now_ok = {f for c in clean_candidates(ask.get("days", days)) for f in c["files"]}   # всё ещё кандидаты (могли выложить)
        files = [f for f in ask.get("files", []) if f in now_ok]
        size = sum(_size(Path(f)) for f in files if os.path.exists(f))
        n = _trash(files)
        CLEAN_ASK.unlink(missing_ok=True)
        log(f"уборка роликов: в Корзину {n} из {len(files)} ({_gb(size)})")
        return (f"Переместил в Корзину {n} файлов и папок ≈ {_gb(size)}. Сценарии и ссылки остались. Вернуть можно из Корзины."
                if n else "Ничего не переместил — Finder не ответил или файлов уже нет.")
    if not (re.search(r"(что|покажи)\W.{0,25}(можно|стоит|надо)\s+(удалить|убрать|почистить).{0,30}(ролик|видео)", low)
            or re.search(r"(почисти|уборк\w*|очисти)\w*\s.{0,20}(ролик|видео)\w*", low)
            or re.fullmatch(r"покажи,?\s+что\s+можно\s+удалить", low)):
        return None
    cand = clean_candidates(days)
    if not cand:
        return f"В роликах нечего убирать: выложенных старше {days} дней и брака нет."
    tot = sum(c["bytes"] for c in cand)
    up = [c for c in cand if c["why"] == "выложен"]
    bad = [c for c in cand if c["why"] != "выложен"]
    CLEAN_ASK.write_text(json.dumps({"at": time.time(), "days": days, "files": [f for c in cand for f in c["files"]]},
                                    ensure_ascii=False), encoding="utf-8")
    top = "; ".join(f"{Path(c['dir']).name[:40]} — {_gb(c['bytes'])} ({c['why']})" for c in cand[:6])
    return (f"Можно убрать {len(cand)} папок ≈ {_gb(tot)}: выложенных старше {days} дней — {len(up)} ({_gb(sum(c['bytes'] for c in up))}), "
            f"брак и черновики — {len(bad)} ({_gb(sum(c['bytes'] for c in bad))}). Крупные: {top}. "
            "Убираю только видео, звук и кадры — сценарии и ссылки остаются; всё уходит в Корзину, не насовсем. "
            "Скажите «да, убери ролики в корзину» (в течение 10 минут).")


def command(text: str) -> str | None:
    low = (text or "").lower().replace("ё", "е").strip()
    rc = cleanup_command(text)   # 21.12 аудит #387: уборка папки роликов — только по «да», только в Корзину
    if rc:
        return rc
    if "видеокарт" not in low and "видео карт" not in low:
        return None
    low = low.replace("видео карт", "видеокарт")
    if re.search(r"(сострой|состав|сделай|создай|пересостав|обнови|перестрой)\w*\s+(нов\w+\s+)?(план\w*\s+)?видеокарт", low):
        mp = load()
        st = [it["status"] for it in items(mp)]
        yes = re.match(r"\s*(да|подтверждаю|точно)\b", low) and PLAN_ASK.exists() and time.time() - PLAN_ASK.stat().st_mtime < 600
        if st and not yes:   # 21.12 аудит #334: карта уже есть — сначала вопрос, пересоставление только после «да»
            PLAN_ASK.write_text(time.strftime("%F %T"), encoding="utf-8")
            return (f"Видеокарта уже есть: готово и ждёт выкладки {st.count('ready') + st.count('postponed')}, выложено "
                    f"{st.count('uploaded') + st.count('published')}, в плане {st.count('plan')}. Пересоставить темы в плане? Готовые и "
                    "выложенные ролики останутся. Скажите: «да, пересоставь видеокарту».")
        PLAN_ASK.unlink(missing_ok=True)
        _bg("plan")
        return ("Составляю видеокарту на 30 дней по 5 роликов: темы без повторов, с учётом того, что набирает просмотры, "
                "время без совпадений. Минуты две-три — потом скажите «покажи видеокарту».")
    m = re.search(r"(замени|поменяй|смени)\w*\s+(?:(\S+)\s+)?(?:тему|ролик)\s*(?:№?\s*(\d))?\s*(.*?)\s+на\s+(.{3,})$", text.strip(), re.I)
    if m and re.search(r"видеокарт", low):
        rest = text.strip()
        mm = re.search(r"(?:тему|ролик)\s*(?:№?\s*\d)?\s*(?:в\s+видеокарте\s+)?на\s+(.+?)\s+на\s+(.{3,})$", rest, re.I) or \
            re.search(r"на\s+(.+?)\s+на\s+(.{3,})$", rest, re.I)
        if mm:
            try:   # #370
                date = parse_date("на " + mm.group(1).lower())
            except ValueError:
                date = None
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
        return (f"Открыл видеокарту: {__import__('ru_plural').pl(len(mp['days']), 'день', 'дня', 'дней')} с {dt.date.fromisoformat(mp['start']):%d.%m}, {__import__('ru_plural').pl(len(st), 'ролик', 'ролика', 'роликов')} — "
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
        stopped = [k for k in ("motion", "photo") if (H.MEM / f"{k}_autostop.txt").exists()]
        for k in stopped:   # #343: снять предохранитель «3 одинаковых отказа»
            (H.MEM / f"{k}_autostop.txt").unlink(missing_ok=True)
            _streak(k, None)
        return "Видеокарта включена: делаю и выкладываю ролики по плану сам." + (
            " Снял остановку после одинаковых отказов: " + ", ".join("3D" if k == "motion" else "фото" for k in stopped) + "." if stopped else "")
    try:   # 21.12 аудит #370: «на 31.02» / «на 32» роняли команду (ValueError)
        date = parse_date(low) or dt.date.today().isoformat()
    except ValueError:
        return "Не понял дату — такого дня нет. Скажите, например: «что по видеокарте на 25 декабря»."
    return day_text(date)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if a and a[0] == "vm":
        a = a[1:]
    cmd = a[0] if a else "show"
    try:
        if cmd == "plan":
            mp = plan(a[1] if len(a) > 1 else "", int(a[2]) if len(a) > 2 else 30, int(a[3]) if len(a) > 3 else 5)
            msg = f"Видеокарта готова: {__import__('ru_plural').pl(len(mp['days']), 'день', 'дня', 'дней')} с {mp['start']}. {mp['capacity']}"
        elif cmd == "make":
            msg = make_item(a[1])
        elif cmd == "rejudge":
            msg = rejudge(a[1])
        elif cmd == "unstick":
            mm = load(); n = unstick(mm); save(mm)
            msg = f"видеокарта: зависших возвращено в очередь — {n}"
        elif cmd == "tick":
            msg = f"tick: {tick()}"
        elif cmd == "relayout":
            msg = relayout(a[1] if len(a) > 1 else "")
        elif cmd == "mix":
            msg = mix_review(force=True)
        elif cmd == "rebalance":
            msg = rebalance(a[1], a[2])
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

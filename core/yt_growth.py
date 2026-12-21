#!/usr/bin/env python3
"""YouTube-агент роста канала History Shorts (05.12, просьба хозяина: «самый лучший YouTube агент»).

Раз в сутки (из демона yt_channel):
1. Свои цифры (yt_dash, без квоты): просмотры по роликам, прирост за сутки, рубрики-хиты и провалы.
2. Конкуренты (yt-dlp, без квоты Data API): хиты последних Shorts 6 исторических каналов.
3. Мозг (chain "story") → микс рубрик, 3 формулы крючков недели, шаблон названия → memory/history/growth.json.
   videomap._ask() берёт микс/крючки отсюда.
4. Обновляет темы ещё не начатых роликов дня +3 (входит в окно сборки) (готовое, выложенное и hold не трогает).
5. Короткий отчёт: лог + уведомление Мака + growth.json["report"] (Телеграм — только по «да» хозяина).
Запуск вручную: venv/bin/python core/yt_growth.py [run|show]

07.12 (хозяин: «используй YouTube-агента и при создании видео — вирусные ролики, как у нишевых каналов с 60–108 роликами
и ~20 тыс. подписчиков»):
6. Образцы — маленькие быстрорастущие каналы (мало роликов, много подписчиков): growth.json["small_wins"], раз в неделю
   small_refresh() перепроверяет их цифры и свежие хиты; новые образцы ищет `yt_growth.py discover` (вручную, ~10 минут).
7. Приёмы хитов (tricks()) → videomap._ask: каждая тема = один предмет/человек + парадокс, с пометкой приёма.
8. brief(topic) — формулы первой фразы, названия и текста первого кадра для подсказки сценария (history_channel.script).
9. viral_score() — оценка 1–10 названия и первой фразы готового сценария (дешёвая модель, один вызов): лог,
   пункт видеокарты, memory/history/viral.jsonl. Ничего не блокирует; ниже VIRAL_MIN — rework_title(): один круг
   доработки названия (21.12 аудит #352), снова низко — пометка viral_low и выкладка с лучшим вариантом.
CLI: yt_growth.py [run|show|small|discover|tricks|score "<название>" "<первая фраза>"]
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import history_channel as H  # noqa: E402

GROWTH_F = H.MEM / "growth.json"
EVERY = 24 * 3600
RETRY = 3600            # 21.12 аудит #346: после сбоя — повтор через час
COMP = ["ChatarraHeroica1", "SimpleHistory", "KingsandGenerals", "TheHistoryGuyChannel", "HistoryMatters", "zackdfilms"]
log = H.log
SMALL_EVERY = 7 * 86400
VIRAL_F = H.MEM / "viral.jsonl"
VIRAL_MIN = 6        # 21.12 аудит #352: «вирусная» оценка ниже — один круг доработки названия (rework_title)
VIRAL_REWORKS = 1    # кругов доработки на ролик = дополнительных вызовов модели; потом — выкладка с лучшим вариантом
KEEP = ("small_wins", "tricks", "script")   # поля образцов и приёмов переживают суточный пересчёт
#TRICKS0-BEGIN
# Приёмы хитов (разбор 07.12: 9 маленьких каналов, 39 роликов-выбросов; перекрываются growth.json["tricks"]).
# for: any | photo | motion; src: small = из каналов-образцов, own = наши данные и аудит 05.12.
TRICKS0 = [
    {"id": "hidden_part", "for": "motion", "src": "small", "ru": "странная деталь знаменитой машины",
     "rule": "ONE famous machine + ONE odd part, feature or crew action that can be SEEN on a 3D model from outside",
     "title": "The [Machine]'s Hidden [Part] / How Did the [Machine] Crew [Do X] With [odd means]?",
     "first": "The [machine] had a [part] you could easily miss.",
     "frame": "the machine close-up, the part glowing red; label = machine name or the part (2-3 words)",
     "ex": "The Tiger II's Hidden Grenade Launcher 8.8M; How Did the Tiger I Gunner Turn the Turret With His Feet? 8.1M (3D ARTA, median 410K)"},
    {"id": "why_design", "for": "any", "src": "small", "ru": "почему так сделано",
     "rule": "a visible strange design or decision that turns out to have a logical reason",
     "title": "Why Did [X] [strange thing]? / Why [X] Were Built to [odd verb]",
     "first": "[X] [did the strange thing] on purpose, because [teaser of the reason].",
     "frame": "the strange feature itself + a 2-4 word question: WHY NO TURRET?",
     "ex": "Why Did the Tiger II Get a New Turret? 3.5M; Why Did Germany Put Tiger Turrets on Concrete Blocks? 2.3M; Why Roman Spears Were Built to Bend 499K (13x median)"},
    {"id": "how_works", "for": "motion", "src": "small", "ru": "как это работает",
     "rule": "a weapon or machine does something that looks impossible; show the mechanism step by step",
     "title": "How [X] Works / This [weapon] [impossible ability]. How?",
     "first": "start with the action itself, no setup: This [weapon] [goes through 60 metres of rock].",
     "frame": "the mechanism in motion, cutaway; label = the ability + HOW?",
     "ex": "How Electrical Outlets Work 23M (GlitchNova3D); How The Molotov Cocktail Works 723K (16x); How Artillery Triggers Controlled Avalanches 144K (9x)"},
    {"id": "odd_object", "for": "photo", "src": "small", "ru": "странный предмет с тёмной историей",
     "rule": "ONE small object that looks harmless, funny or ordinary + its real dark or clever purpose (gadgets, spy tools, wartime items)",
     "title": "The [Odd Adjective] [Object] (3-6 words, no colon, no year)",
     "first": "The [object] looked [playful], but it had a [terrifying] backstory.",
     "frame": "the object alone on a plain background from the first frame; label = its name in 2-4 words",
     "ex": "The Mickey Mouse Gas Mask 9.9M (215x median); The Nazi Belt Buckle Gun 9.3M; The Genius Jerry Can Design 1.8M (The Interesting Past)"},
    {"id": "almost", "for": "any", "src": "small", "ru": "мелочь, которая чуть не…",
     "rule": "one tiny thing (a tree, a pig, a typo, a bear) that almost caused a huge disaster or war",
     "title": "The [Thing] That Almost [Started WW3]",
     "first": "This [thing] almost [started World War III], and yes, it's a true story.",
     "frame": "the tiny thing with a red arrow on it; label: THIS [THING] -> [WORLD WAR III]",
     "ex": "The Tree That Almost Started WW3 2.2M (59x, Blipstory); our Pig War 1859 — best story on our channel"},
    {"id": "daily_life", "for": "photo", "src": "small", "ru": "быт прошлого глазами зрителя",
     "rule": "how people of one famous culture solved a relatable everyday problem (money, hair, marriage, food, army training); may address the viewer as 'you'",
     "title": "How [Romans] Solved [relatable problem] / Your First [Week] in [the Roman Army]",
     "first": "start in the middle of the problem: The city had no women, because it was full of runaway slaves and bandits.",
     "frame": "one person of that era close-up; label = 1-2 words: WOMEN / BLOND HAIR",
     "ex": "How Romans Solved The Women Problem 2.9M (78x); Romans' Obsession with Blond Hair 1.5M; How Some Romans Made Their Millions 1.3M (Blipstory)"},
    {"id": "second_life", "for": "photo", "src": "small", "ru": "военная вещь в обычной жизни",
     "rule": "a wartime object or invention that became an everyday item the viewer may own or use",
     "title": "[WW2 thing] Became [everyday item] / The Genius [Object] Design",
     "first": "Some [WW2 things] were turned into [everyday items], and you might even own one yourself.",
     "frame": "the object then and now side by side; label = the object name",
     "ex": "World War 2 Ammo Boxes Became Everyday Items 2.2M (48x); WW2 Helmets Became Cooking Pots 1.3M; The Genius P-38 Tool 1.2M"},
    {"id": "series", "for": "any", "src": "small", "ru": "серия по своему хиту",
     "rule": "a NEW angle on a machine, object or people that already was a hit on OUR channel (another part, another paradox); "
             "put the new angle in the topic head (e.g. 'Tirpitz smoke screen: ...'); at most 1 topic in 5",
     "title": "same subject name first + the new angle",
     "first": "name the already-known subject in the first 3 words, then the new paradox",
     "frame": "the same hero object, a different part highlighted",
     "ex": "3D ARTA: 6 of its 7 top hits are Tiger I/II; Curiously Coded: 'Top 3 ... flights' x7, 'Part 4: flights YOU mentioned in the comments' 2.3M; Mimy Aviation: 'Aircraft Then vs Now' x6"},
    {"id": "self_own", "for": "any", "src": "own", "ru": "сам себе враг",
     "rule": "a machine, army or person defeats itself in an absurd way",
     "title": "This [object] [did the impossible to itself]. Why?", "first": "This [object] [shot itself down / sank itself].",
     "frame": "the object + 2-4 words of the paradox: SHOT ITSELF DOWN",
     "ex": "This tank used to hit itself. Why? 5.0M (Chatarra Heroica, 7 videos); our 'This Jet Shot Itself Down. How?'"},
    {"id": "one_who", "for": "photo", "src": "own", "ru": "человек против невозможного",
     "rule": "one person with an impossible record or survival (for survival, spies and mystery rubrics)",
     "title": "The [person] Who [paradox]", "first": "He [did the impossible thing], and [twist].",
     "frame": "the person's face or silhouette; label = the record in numbers: 29 YEARS",
     "ex": "The Soldier Who Fought WW2 Until 1974 (YouTube autocomplete: 'the soldier who...')"},
]
SCRIPT0 = {
    "first_line": [
        "Первая фраза = название, сказанное как факт: предмет назван в первых 3–5 словах.",
        "В той же фразе поворот через but / because / and yes («…looked playful, but it had a terrifying backstory»; «This tree almost started World War III, and yes, it's a true story»).",
        "До 14 слов. Не с даты («In 1944…»), не с приветствия, не с «Did you know».",
        "Можно задеть зрителя: «…and you might even own one yourself».",
    ],
    "title": [
        "20–50 символов, 4–9 слов, без двоеточия и без года: «The Mickey Mouse Gas Mask», «The Tree That Almost Started WW3», «Why Roman Spears Were Built to Bend».",
        "Предмет назван прямо (Tiger II, Romans, gas mask) + одно странное слово (Hidden, Almost, Genius, Obsession) или вопрос How/Why.",
        "В конце можно один эмодзи по эмоции (🤯 😱).",
    ],
    "frame": [
        "thumb = 1–3 слова крупно: имя предмета или сам парадокс («THIS TREE», «Mickey Mouse Gas Mask», «WHY NO TURRET?»), не повтор названия целиком.",
        "С первой секунды в кадре сам предмет крупно: без заставки, логотипа и общего плана.",
        "В запросах картинок и prompt первой сцены — предмет крупным планом; главная деталь выделена (красная стрелка или свечение).",
    ],
    "ban": ["Explained, Story of, History of, Documentary; целые войны и эпохи; списки «10 facts»; двоеточие и год в начале названия."],
    "cta": ["Последняя сцена: вопрос «Which [machine/object] next? Comment» — у канала-образца с серией по комментариям 6 подписчиков на 1000 просмотров против 0,2–1 у остальных."],
    "len": "Хиты образцов: 17–30 с (предмет или деталь), 45–65 с (сюжетная история).",
}
#TRICKS0-END


def load() -> dict:
    try:
        return json.loads(GROWTH_F.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(g: dict) -> None:
    GROWTH_F.parent.mkdir(parents=True, exist_ok=True)
    GROWTH_F.write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")


def own(prev: dict) -> dict:
    import yt_dash
    d = yt_dash.served()
    h = next((c for c in d.get("channels", []) if c.get("key") == "hist" and not c.get("error")), None)
    if h is None:   # 21.12 аудит #346: было пустое StopIteration → «growth: » без текста
        err = next((c.get("error") for c in d.get("channels", []) if c.get("key") == "hist"), "") or "нет в ответе"
        raise RuntimeError(f"нет данных канала истории от yt_dash: {str(err)[:120]}")
    vids = {v["id"]: {"t": v["title"], "v": v.get("views") or 0, "date": v.get("date")}
            for v in h["videos"] if v.get("privacy") == "public"}
    pv = prev.get("vids", {})
    for k, v in vids.items():
        v["d24"] = v["v"] - pv.get(k, {}).get("v", 0) if k in pv else None
    ch = h.get("channel", {})
    return {"subs": ch.get("subs"), "views": ch.get("views"), "vids": vids,
            "d_views": (ch.get("views") or 0) - (prev.get("views") or 0) if prev.get("views") else None,
            "d_subs": (ch.get("subs") or 0) - (prev.get("subs") or 0) if prev.get("subs") is not None else None}


def competitors(n: int = 30) -> list[dict]:
    """Хиты среди последних n Shorts каждого канала (yt-dlp --flat-playlist, без квоты)."""
    y = shutil.which("yt-dlp") or str(Path.home() / ".local/bin/yt-dlp")
    out = []
    for c in COMP:
        try:
            r = subprocess.run([y, "--flat-playlist", "-J", "--playlist-end", str(n), f"https://www.youtube.com/@{c}/shorts"],
                               capture_output=True, text=True, timeout=90)
            e = [x for x in (json.loads(r.stdout or "{}") or {}).get("entries") or [] if x.get("view_count")]
        except Exception as ex:  # noqa: BLE001
            log(f"рост: {c} — {str(ex)[:60]}")
            continue
        if not e:
            continue
        med = statistics.median(x["view_count"] for x in e)
        for x in sorted(e, key=lambda x: -x["view_count"])[:4]:
            if x["view_count"] >= 2 * med:
                out.append({"ch": c, "t": x["title"].split("#")[0].strip()[:90], "v": x["view_count"], "x": round(x["view_count"] / med, 1)})
    return sorted(out, key=lambda x: -x["x"])[:20]


# ---------- 07.12: образцы — маленькие быстрорастущие каналы ----------
def _flat(url: str, end: int) -> dict:
    y = shutil.which("yt-dlp") or str(Path.home() / ".local/bin/yt-dlp")
    r = subprocess.run([y, "--flat-playlist", "-J", "--playlist-end", str(end), url], capture_output=True, text=True, timeout=180)
    try:
        return json.loads(r.stdout or "{}") or {}
    except ValueError:
        return {}


def _num(s: str) -> int | None:
    m = re.match(r"([\d.,]+)\s*(thousand|million|billion|K|M|B)?", (s or "").strip(), re.I)
    if not m:
        return None
    return int(float(m.group(1).replace(",", "")) * {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "billion": 1e9,
                                                      "b": 1e9}.get((m.group(2) or "").lower(), 1))


def _page(url: str) -> tuple[int | None, int | None]:
    """Страница канала (одна загрузка, без входа): подписчики и общее число видео из подписи «N subscribers, M videos»."""
    import urllib.request
    try:
        rq = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                                                                "(KHTML, like Gecko) Chrome/126.0 Safari/537.36", "Accept-Language": "en-US,en;q=0.9"})
        with urllib.request.urlopen(rq, timeout=30) as f:
            h = f.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return None, None
    m = re.search(r'"accessibilityLabel":"([\d.,]+ ?(?:thousand|million|billion)? subscribers?), ([\d.,]+ ?(?:thousand|million)?) videos?"', h)
    return (_num(m.group(1)), _num(m.group(2))) if m else (None, None)


def _channel(url: str) -> dict | None:
    """Проверенные цифры канала: страница канала (подписчики, всего видео) + вкладка /shorts через yt-dlp (число Shorts,
    медиана просмотров, выбросы). Без квоты и без входа. Цифры не получены — None (в образцы такой канал не берём)."""
    j = _flat(url.rstrip("/") + "/shorts", 200)
    e = [x for x in j.get("entries") or [] if x.get("id") and x.get("view_count")]
    subs, total = _page(url)
    j["channel_follower_count"] = subs or j.get("channel_follower_count")
    if not e or not j.get("channel_follower_count"):
        return None
    med = statistics.median(x["view_count"] for x in e)
    top = [{"t": (x.get("title") or "").split("#")[0].strip()[:90], "v": x["view_count"], "x": round(x["view_count"] / max(med, 1), 1)}
           for x in sorted(e, key=lambda x: -x["view_count"])[:5] if x["view_count"] >= 2 * med]
    return {"name": j.get("channel") or j.get("uploader") or "", "url": url, "subs": j["channel_follower_count"],
            "videos": total or len(e), "shorts": len(e), "med": int(med), "top": top}


def small_refresh(g: dict) -> dict:
    """Раз в неделю: перепроверить цифры каналов-образцов и их свежие хиты (≤12 запросов yt-dlp с паузами)."""
    sw = dict(g.get("small_wins") or {})
    if not sw.get("channels") or time.time() - sw.get("ts", 0) < SMALL_EVERY:
        return sw
    out = []
    for c in sw["channels"][:12]:
        try:
            n = _channel(c["url"])
        except Exception as e:  # noqa: BLE001
            log(f"рост: образец {c.get('name')} — {str(e)[:60]}")
            n = None
        out.append({**c, **n, "name": c.get("name") or n["name"], "d_subs": n["subs"] - (c.get("subs") or 0)} if n else c)
        time.sleep(3)
    sw.update(channels=out, ts=time.time(), date=time.strftime("%F"))
    log("рост: образцы обновлены — " + ", ".join(f"{c['name']} {c.get('subs')}" for c in out[:6]))
    return sw


def discover(tags: list[str] | None = None, per_tag: int = 12, max_ch: int = 80) -> list[dict]:
    """Поиск новых образцов (вручную): хиты хэштегов → канал через oEmbed → вкладка /shorts. Берём каналы, где
    Shorts ≤ 130 и подписчиков ≥ 10 000. Вежливо: паузы 1–3 с, без входа в аккаунт. Ничего не записывает — только список."""
    import urllib.parse
    import urllib.request
    tags = tags or ["weirdhistory", "historyfacts", "darkhistory", "historymystery", "survivalstory", "spyhistory",
                    "militaryhistory", "ww2history", "militarytechnology", "howitworks", "navalhistory", "aviationhistory"]
    urls: dict[str, int] = {}
    for t in tags:
        e = _flat(f"https://www.youtube.com/hashtag/{t}/shorts", 80).get("entries") or []
        for x in sorted([x for x in e if (x.get("view_count") or 0) >= 40000], key=lambda x: -x["view_count"])[:per_tag]:
            try:
                u = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(f"https://www.youtube.com/shorts/{x['id']}", safe="")
                with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as f:
                    a = json.loads(f.read().decode("utf-8", "replace")).get("author_url") or ""
                if a:
                    urls[a] = max(urls.get(a, 0), x["view_count"])
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.8)
        time.sleep(2.5)
    have = {c.get("url") for c in (load().get("small_wins") or {}).get("channels", [])}
    out = []
    for u in sorted(urls, key=lambda u: -urls[u])[:max_ch]:
        if u in have:
            continue
        subs, total = _page(u)          # дешёвая проверка: одна страница; /shorts качаем только у подходящих
        time.sleep(1.5)
        if not (subs and total and subs >= 10000 and total <= 130):
            continue
        try:
            c = _channel(u)
        except Exception:  # noqa: BLE001
            c = None
        if c and c["videos"] <= 130 and c["subs"] >= 10000:
            out.append(c)
            log(f"рост: кандидат {c['name']} — {c['subs']} подп., {c['videos']} видео, медиана {c['med']}")
        time.sleep(3)
    return sorted(out, key=lambda c: -c["subs"] / max(c["videos"], 1))


def tricks() -> list[dict]:
    """Приёмы хитов (growth.json["tricks"], иначе разбор 07.12): id, rule, title, first, frame, ex, for=any|photo|motion."""
    t = load().get("tricks")
    return t if isinstance(t, list) and t and all(isinstance(x, dict) and x.get("id") and x.get("rule") and x.get("title") for x in t) else TRICKS0


def _plan_item(topic: str) -> dict:
    try:
        import videomap as V
        return next((it for it in V.items(V.load()) if it.get("topic") == topic), None) or {}
    except Exception:  # noqa: BLE001
        return {}


def brief(topic: str = "", motion: bool = False) -> str:
    """Кусок подсказки сценария (history_channel.script): приём этой темы + формулы первой фразы, названия, первого кадра."""
    sc = {**SCRIPT0, **(load().get("script") or {})}
    tr = [t for t in tricks() if t.get("for", "any") in ("any", "motion" if motion else "photo")]
    it = _plan_item(topic)
    t = next((x for x in tr if x["id"] == it.get("trick")), None)
    out = ("ПРИЁМЫ РОСТА (агент роста: разбор маленьких каналов Shorts, набравших 10–300 тыс. подписчиков на десятках роликов). "
           "Эти правила важнее общих правил названия выше.\n")
    if t:
        out += (f"Тема выбрана под приём «{t['id']}»: {t['rule']}. Название по формуле: {t['title']}. "
                f"Первая фраза по формуле: {t.get('first', '')}. Текст первого кадра (thumb): {t.get('frame', '')}.\n")
        if it.get("title_idea"):
            out += f"Черновик названия от планировщика (можно улучшить, приём сохрани): {it['title_idea']}\n"
    else:
        out += "Выбери ОДИН приём и держись его в названии и первой фразе: " + " | ".join(
            f"{x['id']} — {x['rule']} (название: {x['title']}; первая фраза: {x.get('first', '')})" for x in tr) + "\n"
    out += ("Первая фраза озвучки: " + " ".join(sc["first_line"]) + "\nНазвание: " + " ".join(sc["title"])
            + "\nТекст первого кадра (thumb): " + " ".join(sc["frame"]) + "\nНельзя: " + " ".join(sc["ban"])
            + ("\nКонцовка: " + " ".join(sc["cta"]) if sc.get("cta") else ""))
    return out


def _rule_score(title: str, first: str) -> dict:
    """Запасная оценка без мозга (и для selftest): 5 признаков по 2 балла."""
    import videomap as V
    t, f = title or "", first or ""
    fw = len(f.split())
    pts = [not V._broad(t) and not re.search(r"\b(explained|story of|history of|documentary|discover)\b", t, re.I),
           0 < fw <= 16 and not re.match(r"\s*(in \d{4}\b|welcome|today|did you know|hello|hi\b|this is the story)", f, re.I),
           20 <= len(t) <= 55 and bool(re.search(r"\?|\b(why|how|this|who|that)\b|\d", t, re.I)),
           bool(re.search(r"\d", t + " " + f)),
           bool(re.search(r"\b(but|never|without|itself|himself|herself|own|only|still|yet|wrong|accident\w*|nearly|almost|"
                          r"instead|refused|impossible|by mistake|no one|nobody|secret\w*|banned|vanished|survived)\b", t + " " + f, re.I))]
    names = ["широкая тема или скучные слова", "первая фраза длинная или со вступлением", "название не той длины или без вопроса/числа",
             "нет конкретного числа", "нет противоречия"]
    bad = [n for ok, n in zip(pts, names) if not ok]
    return {"score": max(1, 2 * sum(pts)), "trick": "", "why": "; ".join(bad) or "все признаки на месте", "by": "rules"}


def viral_score(title: str, first: str, thumb: str = "", trick: str = "") -> dict:
    """«Вирусная» оценка 1–10 названия и первой фразы по приёмам образцов. Один вызов дешёвой модели (story_check = Haiku);
    мозг недоступен или selftest — оценка по правилам. Только считает: ничего не блокирует и не меняет."""
    import os
    base = _rule_score(title, first)
    if os.environ.get("ALTRON_SELFTEST"):
        return base
    tr = tricks()
    try:
        raw = H.brain(
            "You rate the packaging of a YouTube Short for the channel 'History Shorts' BEFORE upload. Score 1-10 how likely "
            "the title + first spoken line stop the swipe and hold the viewer, judged ONLY against these proven formats of small "
            "channels that grew fast:\n"
            + "\n".join(f"- {t['id']}: {t['rule']}. Title like: {t['title']}. First line like: {t.get('first', '')}" for t in tr)
            + "\nChecklist, 2 points each: (1) ONE thing or person + ONE paradox, not an overview; (2) the first line states the "
              "paradox as a fact in 12 words or fewer, no intro, not starting with a date; (3) title 25-55 characters, the searchable "
              "noun in the first 3 words, a curiosity gap (question, contradiction or number), no 'Explained/Story of/History of'; "
              "(4) one concrete number, name or detail; (5) an open loop: the payoff is promised but not given away.\n"
            f"Title: {title}\nFirst spoken line: {first}\nFirst-frame text: {thumb or '-'}\nPlanned format: {trick or '-'}\n"
            'Return ONLY JSON: {"score": 7, "trick": "<format id it really uses, or none>", "why_ru": "одна короткая фраза по-русски: что усилить"}',
            max_tokens=250, chain="story_check")
        j = H.parse_json(raw)
        return {"score": max(1, min(10, int(round(float(j["score"]))))), "trick": str(j.get("trick", ""))[:30],
                "why": str(j.get("why_ru", ""))[:200], "by": "brain", "rules": base["score"]}
    except Exception as e:  # noqa: BLE001
        log(f"вирусность: мозг не ответил ({str(e)[:60]}) — оценка по правилам")
        return base


def score_folder(folder: str, trick: str = "", item_id: str = "") -> dict | None:
    """Оценить готовый сценарий (script.json в папке ролика): лог + строка в memory/history/viral.jsonl."""
    try:
        sc = json.loads((Path(folder) / "script.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    first = next((s.get("text", "") for s in sc.get("scenes", []) if s.get("text", "").strip()), "")
    first = re.split(r"(?<=[.!?])\s+", first.strip())[0][:200]
    vs = viral_score(sc.get("title", ""), first, sc.get("thumb", ""), trick)
    log(f"вирусность: {vs['score']}/10 [{vs.get('trick') or trick or '—'}] «{sc.get('title', '')[:60]}» / «{first[:70]}» — {vs['why']}")
    try:
        with VIRAL_F.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"date": time.strftime("%F %T"), "id": item_id, "title": sc.get("title", ""), "first": first,
                                "plan_trick": trick, **vs}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return vs


def rework_title(folder: str, vs: dict | None, trick: str = "", item_id: str = "") -> dict | None:
    """21.12 аудит #352: оценка названия ниже VIRAL_MIN → один круг доработки: модель переписывает название с учётом
    замечаний и в том же ответе заново оценивает его (один дополнительный вызов). Берётся лучший вариант (новый — только если
    его оценка выше и признаки по правилам не хуже). Снова ниже порога — ролик не блокируется: пометка viral_low, журнал.
    Счётчик кругов title_rework в script.json — не больше VIRAL_REWORKS на ролик. Ответ: {title, score, old_title,
    old_score, low, changed, why} или None (доработка не нужна / круги исчерпаны / нет сценария)."""
    if not vs or int(vs.get("score") or 0) >= VIRAL_MIN:
        return None
    p = Path(folder) / "script.json"
    try:
        sc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if int(sc.get("title_rework") or 0) >= VIRAL_REWORKS:
        return None
    sc["title_rework"] = int(sc.get("title_rework") or 0) + 1   # отметка ДО вызова: сбой посередине не даст второго круга
    p.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    old, old_s = sc.get("title", ""), int(vs.get("score") or 0)
    first = next((x.get("text", "") for x in sc.get("scenes", []) if x.get("text", "").strip()), "")
    first = re.split(r"(?<=[.!?])\s+", first.strip())[0][:200]
    body = json.dumps(sc.get("scenes", ""), ensure_ascii=False) + " " + str(sc.get("description", ""))
    best = {"title": old, "score": old_s, "why": vs.get("why", "")}
    paid0 = H.COST.get("paid_usd", 0.0) if H.COST else 0.0
    try:
        raw = H.brain(
            "Rewrite the TITLE of a YouTube Short for the channel 'History Shorts'. The current title scored "
            f"{old_s}/10 for stopping the swipe. Reviewer notes: {vs.get('why', '')}\n"
            f"Current title: {old}\nFirst spoken line (cannot change): {first}\nPlanned format: {trick or '-'}\n"
            "Rules: keep the SAME true facts, names and year (never invent or exaggerate); 25-55 characters; the searchable "
            "noun in the first 3 words; ONE thing + ONE paradox; a curiosity gap (question, contradiction or number); at most one "
            "year; no 'Explained/Story of/History of'. Then score YOUR new title + the first line 1-10 by the same standard, honestly.\n"
            'Return ONLY JSON: {"title": "...", "score": 7, "why_ru": "одна короткая фраза по-русски"}',
            max_tokens=250, chain="story_check")
        j = H.parse_json(raw)
        new = H.clean_title(str(j.get("title", "")), body)
        ns = max(1, min(10, int(round(float(j.get("score") or 0)))))
        same_subject = bool(H._keys(new) & H._keys(old)) or not H._keys(old)
        if (new and new != old and 20 <= len(new) <= H.TITLE_MAX and same_subject and ns > old_s
                and _rule_score(new, first)["score"] >= _rule_score(old, first)["score"]):
            best = {"title": new, "score": ns, "why": str(j.get("why_ru", ""))[:200]}
    except Exception as e:  # noqa: BLE001
        log(f"вирусность: доработка названия не удалась ({str(e)[:60]}) — оставляю «{old[:60]}»")
    try:   # расход этого вызова — в общий журнал канала (#350)
        d = (H.COST.get("paid_usd", 0.0) if H.COST else 0.0) - paid0
        if d > 0:
            H.cost_add("title_rework", d, id=item_id)
    except Exception:  # noqa: BLE001
        pass
    low = best["score"] < VIRAL_MIN
    changed = best["title"] != old
    try:
        sc = json.loads(p.read_text(encoding="utf-8"))
        if changed:
            sc["title_old"], sc["title"] = old, best["title"]
            if isinstance(sc.get("upload"), dict):
                sc["upload"]["title"] = best["title"][:90]
        sc["viral_low"] = low
        p.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    except (OSError, ValueError) as e:
        log(f"вирусность: не записал доработку ({str(e)[:60]})")
        changed = False
        best = {"title": old, "score": old_s, "why": vs.get("why", "")}
        low = old_s < VIRAL_MIN
    log(f"вирусность: доработка названия {old_s}/10 «{old[:60]}» → {best['score']}/10 «{best['title'][:60]}»"
        + (" — всё ещё ниже порога, выкладываю с лучшим вариантом" if low else ""))
    try:
        with VIRAL_F.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"date": time.strftime("%F %T"), "id": item_id, "rework": True, "old_title": old, "old_score": old_s,
                                "title": best["title"], "score": best["score"], "low": low, "why": best["why"]},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass
    return {"title": best["title"], "score": best["score"], "old_title": old, "old_score": old_s, "low": low,
            "changed": changed, "why": best["why"]}


def trick_stats(vids: dict) -> dict:
    """Наши средние просмотры по приёмам (пункты карты с пометкой trick) — чтобы планировщик чаще брал то, что работает у нас."""
    import videomap as V
    agg: dict[str, list] = {}
    for it in V.items(V.load()):
        vid = re.search(r"(?:youtu\.be/|v=|shorts/)([\w-]{11})", it.get("url") or "")
        if it.get("trick") and vid and vid.group(1) in vids:
            agg.setdefault(it["trick"], []).append(vids[vid.group(1)]["v"])
    return {k: {"n": len(v), "avg": round(sum(v) / len(v))} for k, v in agg.items()}


def decide(o: dict, comp: list[dict], data_w: dict, avg: dict, small: list[dict] | None = None) -> dict:
    import videomap as V
    vids = sorted(o["vids"].values(), key=lambda v: -v["v"])
    raw = H.brain(
        "You are a growth strategist for the English YouTube Shorts channel 'History Shorts' "
        "(2 military-vehicle videos + 3 history stories per day). Goal: 10-20k subscribers in a month.\n"
        f"Our top videos: {'; '.join(f'{v['t']} — {v['v']}' for v in vids[:8])}\n"
        f"Our flops: {'; '.join(f'{v['t']} — {v['v']}' for v in vids[-5:])}\n"
        f"Average views by story category (our data): {json.dumps(avg)}\n"
        f"Competitor hits (views, x = times their median): {'; '.join(f'{c['t']} — {c['v']} ({c['x']}x)' for c in comp)}\n"
        + (f"Hits of SMALL channels that grew fast (few videos, many subscribers — the model to copy in method, not in content): "
           f"{'; '.join(f'{c['t']} — {c['v']} ({c['x']}x, {c['ch']})' for c in small[:14])}\n" if small else "")
        + f"Proven formats we already use: {'; '.join(f'{t['id']} = {t['rule']}' for t in tricks())}\n"
        +
        f"Story categories: {', '.join(f'{k} = {v[1]}' for k, v in V.STORY.items())}\n"
        f"Current data-based weights: {json.dumps(data_w)}\n"
        "Decide the story mix for the next days (weights sum 1, each 0.08-0.4), 3 hook formulas of the week "
        "(short patterns with an example), one title template, and a 1-sentence reason in Russian.\n"
        'Return ONLY JSON: {"w": {"bizarre": 0.2, ...}, "hooks": ["..."], "title_tpl": "...", "why_ru": "..."}',
        max_tokens=5000, chain="story")   # 07.12: с запасом на размышление Sonnet (при 6000 на темах он возвращал пустой ответ)
    j = H.parse_json(raw)
    w = {k: float(j.get("w", {}).get(k, data_w.get(k, 0.2))) for k in V.STORY}
    w = {k: min(0.4, max(0.08, 0.5 * v + 0.5 * data_w.get(k, v))) for k, v in w.items()}   # мозг + данные пополам
    tot = sum(w.values())
    return {"w": {k: round(v / tot, 3) for k, v in w.items()}, "hooks": [str(x)[:160] for x in j.get("hooks", [])][:3],
            "title_tpl": str(j.get("title_tpl", ""))[:160], "why_ru": _sentences(str(j.get("why_ru", "")), 300)}


def _sentences(s: str, n: int) -> str:
    """21.12 аудит #390: резать по концу предложения, а не по первому «. » (обрывалось на полуслове)."""
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > n:
        cut = s[:n]
        k = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        s = cut[:k + 1] if k >= 40 else cut.rsplit(" ", 1)[0] + "…"
    return re.sub(r"\s+([.,!?])", r"\1", s).rstrip(" .")


def _period(prev: dict) -> str:
    """21.12 аудит #345: прирост считается от прошлого отчёта — «за сутки», только если он был вчера."""
    try:
        days = (time.time() - time.mktime(time.strptime(prev["date"], "%Y-%m-%d %H:%M:%S"))) / 86400
    except (KeyError, TypeError, ValueError, OverflowError):
        return "с прошлого отчёта"
    return "за сутки" if days < 1.5 else f"с прошлого отчёта ({__import__('ru_plural').pl(round(days), 'день', 'дня', 'дней')})"


def run() -> str:
    import videomap as V
    prev = load()
    o = own(prev)
    V.mix_review(force=True)                       # средние просмотры по рубрикам → базовые веса по данным
    mx = json.loads(V.MIX_F.read_text(encoding="utf-8")) if V.MIX_F.exists() else {"w": dict(V.STORY_W0), "avg": {}}
    comp = competitors()
    keep = {k: prev[k] for k in KEEP if k in prev}
    try:
        keep["small_wins"] = small_refresh(prev) or keep.get("small_wins", {})
    except Exception as e:  # noqa: BLE001
        log(f"рост: образцы не обновлены ({str(e)[:80]})")
    small = sorted([{**t, "ch": c.get("name", "")} for c in (keep.get("small_wins") or {}).get("channels", []) for t in c.get("top", [])[:2]],
                   key=lambda x: -x["x"])
    try:
        keep["trick_stats"] = trick_stats(o["vids"])
    except Exception:  # noqa: BLE001
        pass
    try:
        dec = decide(o, comp, mx["w"], mx.get("avg", {}), small)
    except Exception as e:  # noqa: BLE001
        log(f"рост: мозг не ответил ({str(e)[:80]}) — веса по данным")
        dec = {"w": mx["w"], "hooks": prev.get("hooks", []), "title_tpl": prev.get("title_tpl", ""), "why_ru": ""}
    d0 = dt.date.today()
    try:
        day = (d0 + dt.timedelta(days=3)).isoformat()   # день, который завтра войдёт в 72-часовое окно сборки:
        ideas = V.refresh_ideas(day, "9999", limit=5)   # 21.12 аудит #360: 5 ближайших не начатых, каждая один раз
    except Exception as e:  # noqa: BLE001
        ideas = f"темы не обновлены: {str(e)[:80]}"
    vids = sorted(o["vids"].values(), key=lambda v: -(v["d24"] if v["d24"] is not None else v["v"]))
    best = vids[0] if vids else None
    rep = (f"Канал истории: {o['views']} просмотров, {o['subs']} подписчиков"
           + (f" ({_period(prev)} +{o['d_views']} просм., +{o['d_subs']} подп.)" if o["d_views"] is not None else "")
           + (f". Лучший: «{best['t']}» {best['v']}" if best else "")
           + ". Микс: " + ", ".join(f"{V.STORY[k][0]} {int(v * 100)}%" for k, v in dec["w"].items())
           + (f". {dec['why_ru']}" if dec.get("why_ru") else "")
           + (f". {ideas}" if ideas and not ideas.startswith("Нет запланированных") else ""))   # #360: пустое — не в отчёт
    g = {"ts": time.time(), "date": time.strftime("%F %T"), "views": o["views"], "subs": o["subs"],
         "vids": {k: {"v": v["v"], "t": v["t"]} for k, v in o["vids"].items()}, "comp": comp, **keep, **dec, "report": rep}
    save(g)
    log("рост: " + rep)
    try:
        subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                        "-e", "end run", rep[:220]], check=False, timeout=10)
    except Exception:  # noqa: BLE001
        pass
    return rep


def step() -> None:
    """Из демона yt_channel: раз в сутки, днём (8–23 Ташкента), не во время сборки ролика."""
    import videomap as V
    g = load()
    if time.time() - g.get("ts", 0) < EVERY or not 8 <= dt.datetime.now(V.TZ).hour < 23 or V._busy():
        return
    # отметка заранее: упадёт — повтор через час, а не каждые 5 минут и не через сутки (21.12 аудит #346);
    # удачный run() сам ставит ts = сейчас
    save({**g, "ts": time.time() - EVERY + RETRY})
    run()


def summary() -> str:
    """Короткий отчёт для чата/голоса/MCP: последний анализ, микс, крючки недели."""
    g = load()
    if not g.get("report"):
        return "Агент роста канала истории ещё не запускался. Скажи «проанализируй канал истории»."
    return (f"{g['report']}\nКрючки недели: " + " | ".join(g.get("hooks", [])) + f"\nШаблон названия: {g.get('title_tpl', '')}"
            + f"\n(анализ от {g.get('date', '?')}; правила — docs/HISTORY_GROWTH.md)")


def command(text: str) -> str | None:
    """«отчёт по каналу истории», «как растёт канал истории» → отчёт; «проанализируй канал истории» → анализ в фоне."""
    low = (text or "").lower()
    if not re.search(r"канал\w* истори|history shorts|untold|агент\w* роста|рост\w* канала", low) \
            or re.search(r"видеокарт|видео карт|ролик|шортс|сделай|сними|выложи", low):
        return None
    if re.search(r"анализ|пересчита\w* микс|обнови\w* (микс|анализ)", low):
        subprocess.Popen(["nice", "-n", "10", sys.executable, "-u", str(Path(__file__)), "run"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return "Запустил анализ канала истории: статистика, конкуренты, новый микс тем. Минуты через 2 скажи «отчёт по каналу истории»."
    if re.search(r"отч[её]т|как раст|рост|статистик|сколько|микс|что залет", low):
        return summary()
    return None


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd == "score":      # yt_growth.py score "<название>" "<первая фраза>"  |  yt_growth.py score <папка ролика>
        a = sys.argv[2:]
        print(json.dumps(score_folder(a[0]) if len(a) == 1 else viral_score(a[0], a[1], a[2] if len(a) > 2 else ""), ensure_ascii=False))
    elif cmd == "small":    # перепроверить образцы сейчас
        g = load()
        g["small_wins"] = small_refresh({**g, "small_wins": {**(g.get("small_wins") or {}), "ts": 0}})
        save(g)
        print("\n".join(f"{c['name']}: {c.get('subs')} подп., {c.get('shorts')} Shorts, медиана {c.get('med')}" for c in g["small_wins"].get("channels", [])))
    elif cmd == "discover":  # найти новые образцы (только показать)
        print("\n".join(f"{c['name']}: {c['subs']} подп., {c['videos']} видео, медиана {c['med']} — {c['url']}" for c in discover()) or "ничего нового")
    elif cmd == "tricks":
        print("\n".join(f"{t['id']}: {t['rule']} | {t['title']}" for t in tricks()))
    else:
        print(run() if cmd == "run" else summary())

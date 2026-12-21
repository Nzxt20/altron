"""Моушн-графика для шортсов: мозг пишет только JSON (тип сцены + данные), а рисует готовый движок
core/motion/engine.html (three.js + canvas) в headless Chrome — 1080×1920, 30 к/с, одна непрерывная сцена:
3D-модель техники с плавным облётом камеры, типографика «подпись + крупный заголовок/цифра», выноски, плашка-паспорт,
инфографика (график, сетка иконок, карта с дугой, шкала времени). Звук, субтитры, превью и проверка — из editor.py.

Типы сцен (viz.type): number, model, chart, grid, map, timeline.
3D-модели: свои параметрические (ship / plane / tank / submarine) — лицензия не нужна; или .glb из
memory/history/models/ (models.json: {"keys": [...], "file": "x.glb", "credit": "Автор, CC BY 4.0", "rot": 0}) —
автор попадает в описание ролика.
Руками: venv/bin/python core/motion.py demo  → videos/history/_motion_demo/ (кадры-пробы и короткий ролик)
"""
from __future__ import annotations

import base64
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import editor  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ENGINE = Path(__file__).parent / "motion" / "engine.html"
MODELS_DIR = ROOT / "memory" / "history" / "models"
FPS = 30
W, H = 1080, 1920
log = editor.log

KINDS = ("ship", "plane", "tank", "submarine", "none")
PARTS = {
    "ship": ["bow", "stern", "bridge", "funnel", "mast", "turret_1", "turret_2", "turret_3", "turret_4", "turrets_fore",
             "turrets_aft", "main_guns", "secondary", "belt", "deck", "hull", "propellers", "rudder"],
    "plane": ["nose", "cockpit", "wing", "engines", "engine_1", "engine_2", "propellers", "tail", "fin", "intake", "fuselage",
              "landing_gear"],
    "tank": ["gun", "muzzle", "turret", "hull", "front_armor", "tracks", "engine", "cupola"],
    "submarine": ["bow", "torpedo_tubes", "sail", "periscope", "deck_gun", "stern", "propeller", "hull"],
}
VIEWS = ("hero", "side", "bow", "stern", "top", "low", "front", "rear", "quarter")
TYPES = {"number": "number", "big_number": "number", "title_number": "number", "stat": "number",
         "model": "model", "callouts": "model", "model_callouts": "model", "title": "model",
         "chart": "chart", "bar": "chart", "bars": "chart", "comparison": "chart", "compare": "chart",
         "grid": "grid", "icons": "grid", "icon_grid": "grid", "map": "map", "map_arc": "map", "route": "map",
         "timeline": "timeline", "scale": "timeline",
         "armor": "armor", "armour": "armor", "cutaway": "armor", "section": "armor", "armor_section": "armor",
         "hit": "hit", "ricochet": "hit", "impact": "hit", "shot": "hit", "xray": "hit", "x-ray": "hit",
         "inside": "inside", "compartments": "inside", "interior": "inside", "inside_cutaway": "inside",
         "story": "story", "scene3d": "story", "3d": "story", "action": "story"}
# 3D-история: места, камеры, действия (см. engine.js STORY)
SETTINGS = ("field", "night", "sea", "underwater", "sky", "ruins")
CAMS = ("follow", "wide", "low", "aerial")
ACTS = ("idle", "walk", "march", "run", "drive", "fly", "swim", "carry", "inflate", "deflate", "explode", "sink", "rows",
        "aim", "fire", "crawl", "throw", "crouch", "burn")
ASSET_KINDS = ("person", "animal", "tank", "vehicle", "plane", "ship", "prop")
# образ ролика по виду техники (style.json "motion_looks" может переопределить): студия с HUD / под водой
LOOKS = {"plane": "studio", "submarine": "deep"}
FXS = {"plane": ("missile", "afterburner", "pair"), "submarine": ("blast", "flood", "sink", "implode")}
FX_AUTO = {"implode": r"implod|crush depth|hull (collapsed|gave way)", "blast": r"explo|detonat|blast",
           "sink": r"\bsank\b|sinking|went down|plunged|to the (sea ?)?(bottom|floor)", "missile": r"missile|sparrow|sidewinder|aim-\d|rocket"}
PLATES = ("turret_front", "hull_front", "lower_front", "hull_side", "turret_side")
# окраска моделей без текстур: страна + год → историческая схема (цвета по стандартам, см. CAMO в engine.js)
COUNTRY = [("de", r"german|germany|wehrmacht|panzer|leopard|maus|tiger|panther|jagd|kampfwagen|bundeswehr"),
           ("ru", r"russia|t-90|t-72|t-80|t-14|armata|t-62|t-64"), ("su", r"soviet|ussr|t-34|kv-\d|is-\d|red army"),
           ("us", r"\bus\b|usa|american|abrams|sherman|patton|pershing|\bm\d+a?\d*\b"),
           ("uk", r"british|britain|\buk\b|challenger|churchill|centurion|chieftain|cromwell|matilda"),
           ("fr", r"france|french|leclerc|amx|char b1|somua"), ("il", r"israel|merkava|idf")]
ICONS = ("person", "ship", "plane", "tank", "shell", "torpedo", "bomb", "dot")

PROMPT = """
ВИЗУАЛ — МОУШН-ГРАФИКА (как у каналов-инфографики про технику): тёмный фон, 3D-модель главного объекта с плавным
облётом камеры, крупная типографика, выноски, инфографика. Картинки не нужны: "queries" и "prompt" НЕ пиши.
Добавь в корень JSON:
"subject": {"kind": "ship|plane|tank|submarine|none", "name": "имя объекта (напр. Bismarck)", "category": "класс 1–2 слова (battleship)",
  "params": параметры 3D-модели с РЕАЛЬНЫМИ цифрами из источника:
    ship: {"length_m": 251, "beam_m": 36, "turrets_fore": 2, "turrets_aft": 2, "guns_per_turret": 2, "funnels": 1, "secondary_per_side": 3}
    plane: {"length_m": 46, "span_m": 50, "engines": 4, "engine_type": "prop|jet", "sweep_deg": 35, "wing": "low|mid|high"}
    tank: {"length_m": 7, "gun_len": 5, "wheels": 7}
    submarine: {"length_m": 67, "deck_gun": true}
  "country": "страна-производитель по-английски (germany, ussr, russia, usa, uk, france…)", "year": год появления (числом),
  kind "none" — если темы нет главной машины (люди, события): тогда сцены без 3D, только графика.},
  "model_search": ["запасные запросы для поиска 3D-модели на английском, 2–4 штуки: тот же класс или однотипный корабль/машина
     (напр. для Tirpitz: "Bismarck class battleship", "Bismarck battleship"; для Dreadnought: "Iowa class battleship")"],
"header": "короткая строка-паспорт сверху капсом, 3–5 частей через · (напр. KMS BISMARCK · BATTLESHIP · 1940)".
"stats": итоговая таблица в конце, 3–4 строки с РЕАЛЬНЫМИ цифрами из источника: [{"k": "Length", "v": "251 m"}, {"k": "Top speed", "v": "30 knots"}],
"question": финальный вопрос зрителю для комментариев, 5–10 слов (напр. "Speed or armour: what matters more?"). Последняя сцена текста — вывод и этот вопрос.
В КАЖДОЙ сцене — "viz" (тексты на английском, коротко; цифры — только из источника):
  {"type": "number", "kicker": "подпись 2–6 слов", "value": "251 m", "label": "что это за цифра, 1–4 слова", "view": "hero"}
  {"type": "model", "kicker": "подпись", "title": "заголовок 1–3 слова, можно выделить *слово*", "view": "bow",
     "callouts": [{"part": "turret_1", "label": "1–3 слова"}]}   (0–2 выноски; part — из списка ниже)
  {"type": "chart", "kicker": "...", "title": "...", "unit": "m", "items": [{"label": "Bismarck", "value": 251, "hl": true}, {"label": "HMS Hood", "value": 262}]}  (2–4 строки)
  {"type": "grid", "kicker": "...", "title": "...", "icon": "person|ship|plane|tank|shell|torpedo|bomb", "count": 2200, "highlight": 114, "caption": "survived"}
  {"type": "map", "kicker": "...", "title": "...", "points": [{"name": "Bergen", "lat": 60.4, "lon": 5.3}, {"name": "Denmark Strait", "lat": 66.0, "lon": -27.0, "label": "24 May 1941"}]}  (2–4 точки маршрута, реальные координаты)
  {"type": "timeline", "kicker": "...", "title": "...", "from": 1936, "to": 1941, "at": 1941, "marks": [{"year": 1939, "label": "launched"}]}
  {"type": "armor", "kicker": "...", "title": "...", "plates": [{"part": "turret_front", "mm": 240}, {"part": "hull_front", "mm": 200, "angle": 55}, {"part": "hull_side", "mm": 190}]}
     — ТОЛЬКО для tank: продольный разрез танка с бронёй в масштабе; part: turret_front | hull_front (верхний лобовой) | lower_front | hull_side | turret_side;
       mm и angle (наклон от вертикали, градусы) — только из источника; угла нет — не пиши.
  {"type": "hit", "kicker": "...", "title": "...", "plate": "hull_front", "mm": 200, "angle": 55, "shell": "Soviet 122 mm AP shell"}
     — ТОЛЬКО для tank: X-ray, снаряд летит в лоб и рикошетит; цифры (mm, angle) — из источника.
  + в каждой viz: "tag": "тема сцены 1–2 слова для плашки (armament, the chase)", "note": "строка для плашки внизу, 3–7 слов".
view: hero | side | bow | stern | top | low | front | rear | quarter. part: {parts}
Правила визуала: чередуй типы; «number» — в 3–4 сценах, и это ФИЗИЧЕСКИЕ величины (длина, тонны, скорость, калибр, экипаж,
дальность, снаряды), а не годы (годы → timeline); chart/grid/map/timeline — вместе 3–5 сцен; если есть 3D-модель — «model»
не меньше чем в 4 сценах, с выносками на конкретные части. kicker — фраза строчными из 2–6 слов (не одно слово капсом). Соседние сцены про одно и то же могут повторять kicker/title — это
нормально (текст не мигает). Первая сцена — "number" или "model" с view "hero".
САМОЛЁТ (kind plane) — образ «студия с HUD». В subject добавь "label": короткое обозначение крупно (F-4, Bf 109, SR-71).
  В любой viz можно: "variant": модификация, о которой эта сцена (F-4E) — смена крупной надписи анимируется (держится до следующей смены);
  "spec": строка для тонкой рамки внизу, только реальные цифры из источника (2 × J79 ENGINES · MACH 2.2);
  "fx": "missile" — сцена про ракеты/вооружение (пуск ракеты из-под крыла), "afterburner" — про скорость/тягу,
        "pair" — две машины рядом для сравнения модификаций, тогда "pair": [{"label": "F-4B", "spec": "..."}, {"label": "F-4E", "spec": "..."}].
  Каждый fx — не больше одного раза за ролик.
ПОДЛОДКА (kind submarine) — образ «под водой». В subject добавь "date": дата главного события ("10 APR 1963").
  В viz можно: "date": дата/время сцены ("10 APR 1963 · 09:13"); "depth": глубина с единицами как в источнике ("1,300 ft"),
   "crush": глубина разрушения корпуса, если есть в источнике — тогда стрелки давления и шкала глубины;
  "gauge": {"label": "OXYGEN", "from": 100, "to": 20, "unit": "%"} — тающая полоса (кислород, воздух) — только если источник даёт основание;
  "fx": "blast" (взрыв торпеды/ракеты), "flood" (вода в отсеке), "sink" (лодка тонет), "implode" (корпус схлопнулся на глубине);
  {"type": "inside", "kicker": "...", "title": "...", "compartments": ["torpedo room", "control room", "reactor", "engine room"], "hit": "engine room", "fx": "flood"}
   — разрез лодки: отсеки от носа к корме (3–7, реальные названия), "hit" — отсек, где случилась беда. Одна такая сцена за ролик.
  "map" — место гибели последней точкой.
Танк: если в источнике есть толщина брони — одна сцена "armor" и сразу за ней (или рядом) одна "hit" там, где текст про броню
(озвучка этих сцен — про броню: толщина, наклон, рикошет). Нет цифр брони в источнике — эти сцены НЕ ставь.
"""


STORY_PROMPT = """
ВИЗУАЛ — «3D-ИСТОРИЯ» (как мультфильм-реконструкция): короткие 3D-сцены с простыми моделями — люди, техника, животные;
камера следует за действием; большие значки ✓/✗ «правда/фейк». Картинки не нужны: "queries" и "prompt" НЕ пиши.
Добавь в корень JSON:
"look": "story",
"assets": модели-участники, 2–5 штук: {"soldier": {"search": "ww2 american soldier", "size_m": 1.8, "kind": "person"},
   "tank": {"search": "M4 Sherman", "size_m": 5.9, "kind": "tank"}} — ключ латиницей; search — запрос для поиска 3D-модели на английском
   (2–3 слова, конкретно: "emu bird", "german shepherd dog", "pigeon", "fieseler storch"); size_m — реальный размер
   (длина техники/животного или рост человека); kind: person | animal | tank | vehicle | plane | ship | prop.
   Готовые ключи (уже есть): soldier (солдат США WWII, есть анимации ходьбы, бега, прицеливания, ползком), tank (M4 Sherman),
   is2 (советский ИС-2), tiger (немецкий Tiger I), recon_plane (Fieseler Storch), halftrack (M16 полугусеничный).
"header": "строка-паспорт сверху капсом, 3–5 частей через · ", "question": финальный вопрос зрителю (5–10 слов),
"stats": итоговая таблица (3–4 строки, реальные цифры) — можно [].
В КАЖДОЙ сцене — "viz" (тексты на английском, коротко):
  {"type": "story", "kicker": "подпись 2–6 слов строчными", "title": "1–4 слова, можно *выделить*", "setting": "field|night|sea|underwater|sky|ruins",
   "cam": "follow|wide|low|aerial", "cast": [{"asset": "tank", "act": "carry", "by": "soldier", "crew": 4, "mark": "cross", "label": "30 tons?"},
                                              {"asset": "soldier", "n": 3, "act": "walk"}],
   "tag": "тема сцены 1–2 слова", "note": "строка для плашки внизу, 3–7 слов"}
   cast: 1–3 группы, первая — герой сцены (на неё смотрит камера); n — сколько копий (1–12);
   act: idle | walk | march | run | drive | fly | swim | carry (герой поднят и его несут: "by" — кто, "crew" — сколько) |
        inflate (надувается) | deflate (сдувается) | explode | sink | rows (много копий рядами, вид сверху) | aim | fire | crawl | throw | crouch |
        fire (техника стреляет) + во второй группе burn (цель подбита и горит) или explode — дуэль: цель ставится напротив;
   ruins — улица разрушенного города (Берлин 1945), дым пожаров.
   mark: "check" (правда) | "cross" (фейк/ошибка) — у героя, не в каждой сцене; label: 1–3 слова капсом над героем.
   cam: follow — рядом с героем; wide — общий план; low — низко, драматично; aerial — сверху (как с самолёта-разведчика).
  Можно вставлять 2–4 сцены инфографики: {"type": "number", "kicker": "...", "value": "1,100", "label": "1–4 слова"},
   {"type": "map", ...}, {"type": "timeline", ...}, {"type": "chart", ...} (форматы как обычно, цифры — только из источника).
ПОСТАНОВКА: каждая сцена показывает то, о чём говорит её текст (где это было, что происходило, кто участвовал): бой — дуэль с выстрелом,
город — ruins, ночь — night, марш — колонна; карта (type map) — где это случилось.
Правила: первая сцена — самый странный момент истории (крючок за 2 секунды), со значком ✗ или ✓.
Сцены «story» — не меньше 5. Каждая сцена — новое действие (не повторяй одно и то же). Только правда из источника.
"""


def prompt_addon(story: bool = False) -> str:
    if story:
        return STORY_PROMPT
    parts = "; ".join(f"{k}: {', '.join(v)}" for k, v in PARTS.items())
    return PROMPT.replace("{parts}", parts)


def story_assets(sc: dict, fetch: bool) -> dict:
    """Модели-участники 3D-истории: из библиотеки (asset:ключ или запрос), иначе Sketchfab (CC0/BY/BY-SA)."""
    out = {}
    raw = sc.get("assets") if isinstance(sc.get("assets"), dict) else {}
    for key, a in list(raw.items())[:6]:
        a = a if isinstance(a, dict) else {}
        key = re.sub(r"[^a-z0-9_]", "_", str(key).lower())[:20]
        kind = a.get("kind") if a.get("kind") in ASSET_KINDS else "prop"
        search = _s(a.get("search") or key, 40)
        m = library_model({"name": f"asset:{key} {search}"})
        for part in reversed(key.split("_")):   # dummy_tank → asset:tank (надувной танк — тот же танк)
            if m:
                break
            m = library_model({"name": f"asset:{part}"})
            if m:
                kind = {"tank": "tank", "plane": "plane", "ship": "ship", "truck": "vehicle", "halftrack": "vehicle",
                        "soldier": "person", "man": "person", "men": "person"}.get(part, kind)
        if not m and fetch:
            m = sketchfab_model({"name": search, "category": "", "kind": kind, "model_search": [f"{search} low poly", key]})
        if not m:
            log(f"  3D-история: нет модели для «{key}» ({search})")
            continue
        size = _num(a.get("size_m")) or {"person": 1.8, "animal": 1.0, "tank": 6.5, "vehicle": 6, "plane": 10, "ship": 120}.get(kind, 2)
        out[key] = {"glb": m["glb"], "size": round(min(max(size, 0.05), 400), 2), "kind": kind, "credit": m.get("credit", ""), "rot": m.get("glb_rot", 0)}
        if kind == "plane" and re.search(r"german|luftwaffe|messerschmitt|storch|fieseler|focke|junkers|heinkel|dornier|arado|\bbf\b|\bme\b|\bju\b|\bfw\b",
                                         f"{key} {search}", re.I):
            out[key]["nazi"] = True   # эмблему на киле закрасит движок
    return out


def _s(x, n: int) -> str:
    return re.sub(r"\s+", " ", str(x or "")).strip()[:n]


def _num(x):
    try:
        return float(str(x).replace(",", "").replace(" ", ""))
    except (TypeError, ValueError):
        return None


def _ms(subject: dict) -> list[str]:
    """model_search от мозга бывает null или строкой — всегда список строк (hunt-d HD2)."""
    v = subject.get("model_search")
    v = [v] if isinstance(v, str) else v if isinstance(v, (list, tuple)) else []
    return [str(x) for x in v if x and str(x).strip()]


def library_model(subject: dict) -> dict:
    """Своя .glb модель из memory/history/models/, если имя подходит (с автором и лицензией)."""
    f = MODELS_DIR / "models.json"
    if not f.exists():
        return {}
    name = " ".join([str(subject.get("name") or ""), str(subject.get("category") or "")] + _ms(subject)).lower()
    try:
        for m in json.loads(f.read_text(encoding="utf-8")):
            # hunt-d HD3: ключ — целым словом («tiger i» не подходит к «tiger ii», «mark i» к «mark iv»)
            if any(re.search(r"(?<!\w)" + re.escape(str(k).lower().strip()) + r"(?!\w)", name)
                   for k in m.get("keys", []) if str(k).strip()) and (MODELS_DIR / m["file"]).exists():
                return {"glb": (MODELS_DIR / m["file"]).as_uri(), "glb_rot": m.get("rot", 0), "glb_clay": m.get("clay", False),
                        "credit": m.get("credit", "")}
    except Exception as e:  # noqa: BLE001
        log(f"  models.json: {e}")
    return {}


SKETCHFAB_KEY = ROOT / "config" / "sketchfab.key"   # бесплатный токен sketchfab.com → Settings → Password & API
OK_LICENSES = ("cc0", "by", "by-sa")                 # можно в монетизируемый канал; NC/ND — нельзя


def sketchfab_model(subject: dict) -> dict:
    """Настоящая 3D-модель с Sketchfab (CC0 / CC BY / CC BY-SA, скачиваемая) → memory/history/models/ + models.json.
    Нужен токен в config/sketchfab.key. Возвращает то же, что library_model, или {}."""
    if subject.get("kind") == "none" or not SKETCHFAB_KEY.exists():
        return {}
    import httpx
    import io
    import zipfile
    key = SKETCHFAB_KEY.read_text().strip()
    name, cat = subject.get("name", ""), subject.get("category", "")
    GENERIC = {"battleship", "class", "the", "hms", "uss", "kms", "ship", "warship", "ww2", "wwii", "model", "tank",
               "aircraft", "plane", "bomber", "fighter", "submarine", "cruiser", "destroyer", "carrier", "german", "soviet"}
    try:
        best = None
        for cand in [name] + _ms(subject)[:4]:
            words = [w.lower() for w in re.findall(r"[A-Za-z0-9\-]{3,}", cand) if w.lower() not in GENERIC]
            for q in (f"{cand} {cat}".strip(), cand):
                r = httpx.get("https://api.sketchfab.com/v3/search", timeout=30, params={
                    "type": "models", "q": q, "downloadable": "true", "count": 24, "sort_by": "-likeCount"})
                for m in r.json().get("results", []):
                    lab = (m.get("license") or {}).get("label", "") or ""
                    lic = ("cc0" if re.search(r"CC0|Public Domain", lab, re.I) else
                           "" if re.search(r"NonCommercial|NoDeriv|Editorial|Standard", lab, re.I) else
                           "by-sa" if "ShareAlike" in lab else "by" if "Attribution" in lab else "")
                    title = (m.get("name") or "").lower()
                    if lic not in OK_LICENSES or not (2000 < (m.get("faceCount") or 0) < 1_700_000):
                        continue
                    nt = re.sub(r"[\s\-]", "", title)   # IS-2 ≈ IS2
                    if words and not all(re.sub(r"-", "", (w[:5] if len(w) > 6 else w)) in nt for w in words[:2]):   # Bismark ≈ Bismarck
                        continue
                    if re.search(r"lego|toy|minecraft|cartoon|chibi|wreck|sunk|print|stl|sci-?fi|anime|girl|refit|new year|\bmode\b|space|uchuu|kancolle|azur|fantasy|futuristic|mech", title):
                        continue
                    score = (m.get("likeCount") or 0) + (m.get("viewCount") or 0) / 200 + (30 if cat and cat.lower() in title else 0)
                    if not best or score > best[0]:
                        best = (score, m)
                if best:
                    break
            if best:
                if cand != name:
                    log(f"  sketchfab: «{name}» нет, беру похожую модель по запросу «{cand}»")
                break
        if not best:
            log("  sketchfab: подходящей модели нет")
            return {}
        m = best[1]
        uid, d = m["uid"], MODELS_DIR / m["uid"]
        if not (d / "model.glb").exists():
            r = httpx.get(f"https://api.sketchfab.com/v3/models/{uid}/download", timeout=30,
                          headers={"Authorization": f"Token {key}"})
            if r.status_code != 200:
                log(f"  sketchfab: скачивание {r.status_code} {r.text[:120]}")
                return {}
            info = r.json()
            g = info.get("glb") or {}
            if not g.get("url") or (g.get("size") or 0) > 150_000_000:
                log("  sketchfab: нет glb или слишком большой")
                return {}
            data = httpx.get(g["url"], timeout=300, follow_redirects=True).content
            d.mkdir(parents=True, exist_ok=True)
            if data[:2] == b"PK":   # иногда приходит архив
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    glb = next(n for n in z.namelist() if n.endswith(".glb"))
                    data = z.read(glb)
            if data[:4] != b"glTF":   # hunt-d HD4: страница ошибки/обрыв не кладём как модель (иначе битый кэш навсегда)
                log(f"  sketchfab: скачанный файл не GLB ({len(data)} байт) — модель не беру")
                return {}
            (d / "model.glb").write_bytes(data)
        lic = (m.get("license") or {}).get("label", "CC BY")
        credit = f'"{m["name"]}" by {m["user"]["displayName"] or m["user"]["username"]} (https://sketchfab.com/3d-models/{uid}), {lic}'
        f = MODELS_DIR / "models.json"
        lst = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
        lst = [x for x in lst if x.get("file") != f"{uid}/model.glb"]
        lst.append({"keys": [cand.lower()], "file": f"{uid}/model.glb", "credit": credit, "rot": 0, "clay": False,
                    "kind": subject.get("kind")})
        f.write_text(json.dumps(lst, ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"  3D-модель: {credit}")
        return {"glb": (d / "model.glb").as_uri(), "glb_rot": 0, "glb_clay": False, "credit": credit}
    except Exception as e:  # noqa: BLE001
        log(f"  sketchfab: {str(e)[:150]}")
        return {}


def sketchfab_uid(uid: str, keys: list[str], kind: str = "asset") -> dict:
    """Скачать конкретную модель Sketchfab по uid (только CC0/BY/BY-SA) и записать в models.json под ключами."""
    import httpx
    key = SKETCHFAB_KEY.read_text().strip()
    info = httpx.get(f"https://api.sketchfab.com/v3/models/{uid}", timeout=30).json()
    lab = (info.get("license") or {}).get("label", "") or ""
    if re.search(r"NonCommercial|NoDeriv|Editorial|Standard", lab) or not re.search(r"CC0|Public Domain|Attribution", lab):
        raise ValueError(f"лицензия не подходит: {lab}")
    d = MODELS_DIR / uid
    if not (d / "model.glb").exists():
        r = httpx.get(f"https://api.sketchfab.com/v3/models/{uid}/download", timeout=30, headers={"Authorization": f"Token {key}"})
        g = r.json().get("glb") or {}
        data = httpx.get(g["url"], timeout=300, follow_redirects=True).content
        d.mkdir(parents=True, exist_ok=True)
        if data[:2] == b"PK":
            import io
            import zipfile
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                data = z.read(next(n for n in z.namelist() if n.endswith(".glb")))
        if data[:4] != b"glTF":   # hunt-d HD4
            raise ValueError(f"скачанный файл не GLB ({len(data)} байт)")
        (d / "model.glb").write_bytes(data)
    credit = f'"{info["name"]}" by {info["user"]["displayName"] or info["user"]["username"]} (https://sketchfab.com/3d-models/{uid}), {lab}'
    f = MODELS_DIR / "models.json"
    lst = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    lst = [x for x in lst if x.get("file") != f"{uid}/model.glb"]
    lst.append({"keys": [k.lower() for k in keys], "file": f"{uid}/model.glb", "credit": credit, "rot": 0, "clay": False, "kind": kind})
    f.write_text(json.dumps(lst, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"glb": (d / "model.glb").as_uri(), "credit": credit}


def _mm(x):
    v = _num(re.sub(r"[^\d.,]", "", str(x or "")))
    return int(round(v)) if v and 5 <= v <= 1500 else None


def camo_scheme(sj: dict, text: str) -> str:
    """Историческая окраска для модели без текстур: по стране и году (из сценария или из названия)."""
    c = str(sj.get("country") or "").lower()
    code = next((k for k, rx in COUNTRY if re.search(rx, c)), "") if c else ""
    code = code or next((k for k, rx in COUNTRY if re.search(rx, text.lower())), "")
    y = _num(sj.get("year"))
    if not y:
        ys = [int(x) for x in re.findall(r"\b(19[1-9]\d|20[0-4]\d)\b", text)]
        y = min(ys) if ys else None
    y = y or 1990
    if code == "de":
        return "de_grey" if y <= 1942 else "de_late" if y <= 1946 else "nato"
    if code == "su":
        return "su_green"
    if code == "ru":
        return "ru_3tone" if y >= 2000 else "su_green"
    if code == "us":
        return "us_od" if y <= 1955 else "nato"
    if code == "uk":
        return "uk_khaki" if y <= 1955 else "nato"
    if code == "il":
        return "sinai"
    return "nato" if y > 1955 else "us_od"


def normalize(sc: dict, durs: list[float], total: float, fetch: bool = False) -> dict:
    """Сценарий + длительности сцен → данные для движка (с проверкой и починкой того, что написал мозг)."""
    sj = dict(sc["subject"]) if isinstance(sc.get("subject"), dict) else {}   # HD2: мозг иногда пишет subject строкой
    kind = sj.get("kind") if sj.get("kind") in KINDS else "none"
    sj["kind"] = kind
    sj["name"] = _s(sj.get("name") or sc.get("title", ""), 28)
    sj["category"] = _s(sj.get("category"), 24)
    pr = sj.get("params") if isinstance(sj.get("params"), dict) else {}
    sj["params"] = {k: v for k, v in pr.items() if isinstance(v, (int, float, str, bool))}
    story = sc.get("look") == "story"
    assets = {}
    if story:   # 3D-история: без главной модели, участники — свои модели
        kind = sj["kind"] = "none"
        assets = story_assets(sc, fetch)
        if any(_s((s.get("viz") or {}).get("setting"), 12) == "ruins" for s in sc["scenes"] if isinstance(s.get("viz"), dict)):
            for rk in ("ruins", "ruin_building", "rubble"):   # руины города — дома и завалы вдоль улицы
                rm = library_model({"name": f"asset:{rk}"})
                if rm:
                    assets[rk] = {"glb": rm["glb"], "size": {"ruins": 16, "ruin_building": 14, "rubble": 3}[rk], "kind": "prop", "credit": rm.get("credit", "")}
        if any(_s((s.get("viz") or {}).get("setting"), 12) in ("field", "night", "") for s in sc["scenes"] if isinstance(s.get("viz"), dict)):
            tr = library_model({"name": "asset:trees"})
            if tr:
                assets["trees"] = {"glb": tr["glb"], "size": 9, "kind": "prop", "credit": tr.get("credit", "")}
    else:
        sj.update(library_model(sj) or (sketchfab_model(sj) if fetch else {}))
    if fetch and kind != "none" and not sj.get("glb"):   # правило хозяина: «набросок» вместо настоящей модели не показываем
        log("  настоящей 3D-модели нет — ролик без 3D (только графика)")
        kind = sj["kind"] = "none"
    sj["camo"] = camo_scheme(sj, " ".join(str(sc.get(k, "")) for k in ("header", "title")) + " " + sj["name"])
    sj["label"], sj["date"] = _s(sj.get("label"), 12), _s(sj.get("date"), 28)
    try:
        looks = {**LOOKS, **json.loads((ROOT / "memory" / "history" / "style.json").read_text(encoding="utf-8")).get("motion_looks", {})}
    except Exception:  # noqa: BLE001
        looks = LOOKS
    look = "story" if story else looks.get(kind, "") if sj.get("glb") or not fetch else ""
    if not story and sc.get("look") in ("outdoor", "studio", "deep") and (sj.get("glb") or not fetch):
        look = sc["look"]   # сценарий сам выбрал образ (например, «на местности» для танка)
    if look == "outdoor":   # поле: деревья вокруг
        tr = library_model({"name": "asset:trees"})
        if tr:
            assets["trees"] = {"glb": tr["glb"], "size": 9, "kind": "prop", "credit": tr.get("credit", "")}
    used_fx = set()
    parts = set(PARTS.get(kind, []))
    known = {}   # толщины из сцены «броня» — запас для сцены «попадание»
    for s in sc["scenes"]:
        v = s.get("viz") if isinstance(s.get("viz"), dict) else {}
        for x in v.get("plates") or []:
            if isinstance(x, dict) and x.get("part") in PLATES and _mm(x.get("mm")):
                known.setdefault(x["part"], (_mm(x.get("mm")), _num(x.get("angle"))))
    scenes, t = [], 0.0
    for i, s in enumerate(sc["scenes"]):
        v = s.get("viz") if isinstance(s.get("viz"), dict) else {}
        typ = TYPES.get(str(v.get("type", "")).lower(), "model")
        o = {"s": round(t, 3), "e": round(t + durs[i], 3), "type": typ,
             "kicker": _s(v.get("kicker"), 48), "title": _s(v.get("title"), 34),
             "tag": _s(v.get("tag"), 24), "note": _s(v.get("note"), 52),
             "view": v.get("view") if v.get("view") in VIEWS else ("hero" if i == 0 else VIEWS[(i * 3) % len(VIEWS)])}
        if o["kicker"].isupper():
            o["kicker"] = o["kicker"].lower()
        for k in ("note", "kicker", "title", "tag"):   # мозг иногда пишет служебное («нет в источнике») — на экран не пускаем
            if re.search(r"not (mentioned|given|stated|in (the )?(source|text))|\bn/?a\b|unknown|tbd", o[k], re.I):
                o[k] = ""
        for k, n in (("variant", 12), ("spec", 52), ("date", 28), ("depth", 14), ("crush", 14), ("at", 20)):
            if v.get(k):
                o[k] = _s(v.get(k), n)
        fx = str(v.get("fx") or "").lower()
        if not fx and look:   # мозг забыл эффект — по тексту озвучки
            fx = next((f for f, rx in FX_AUTO.items() if f in FXS.get(kind, ()) and f not in used_fx
                       and re.search(rx, str(s.get("text", "")), re.I)), "")
        if fx in FXS.get(kind, ()) and fx not in used_fx and look:
            used_fx.add(fx)
            o["fx"] = fx
            if fx == "pair":
                pr = [{"label": _s(x.get("label"), 12), "spec": _s(x.get("spec"), 30)} for x in (v.get("pair") or []) if isinstance(x, dict)]
                if len(pr) == 2 and all(x["label"] for x in pr):
                    o["pair"] = pr
                else:
                    o.pop("fx")
        g = v.get("gauge")
        if look == "deep" and isinstance(g, dict) and _num(g.get("from")) is not None and _num(g.get("to")) is not None:
            o["gauge"] = {"label": _s(g.get("label") or "oxygen", 14), "from": _num(g.get("from")), "to": _num(g.get("to")),
                          "unit": _s(g.get("unit") or "%", 4)}
        if look == "deep" and o.get("depth") and not re.search(r"\d", o["depth"]):
            o.pop("depth")
        if typ == "number":
            o["value"], o["label"] = _s(v.get("value"), 14), _s(v.get("label"), 40)
            nums = sum(1 for x in scenes if x["type"] == "number")
            if not re.search(r"\d", o["value"]) or re.search(r"\bn/?a\b|unknown", o["value"] + " " + o["label"], re.I) or \
                    (nums >= 4 and re.fullmatch(r"\d{4}", o["value"]) and kind != "none"):
                o["title"] = o["title"] or o["value"]   # лишние «годы» → сцена с моделью, год — заголовком
                o["type"] = "model"
        elif typ == "chart":
            items = [{"label": _s(x.get("label"), 26), "value": _num(x.get("value")), "hl": bool(x.get("hl"))}
                     for x in (v.get("items") or []) if isinstance(x, dict)]
            items = [x for x in items if x["value"] is not None and x["value"] >= 0][:4]
            o["items"], o["unit"] = items, _s(v.get("unit"), 12)
            if len(items) < 2:
                o["type"] = "model"
        elif typ == "grid":
            c = _num(v.get("count"))
            o["count"], o["highlight"] = c, _num(v.get("highlight"))
            o["icon"] = v.get("icon") if v.get("icon") in ICONS else "person"
            o["caption"] = _s(v.get("caption"), 30)
            if not c or c < 1:
                o["type"] = "model"
            elif o["highlight"] and not 0 < o["highlight"] <= c:
                o["highlight"] = None
        elif typ == "map":
            pts = []
            for x in v.get("points") or []:
                la, lo = _num((x or {}).get("lat")), _num((x or {}).get("lon"))
                if la is not None and lo is not None and -85 < la < 85 and -180 <= lo <= 180:
                    pts.append({"name": _s(x.get("name"), 22), "lat": la, "lon": lo, "label": _s(x.get("label"), 24)})
            o["points"] = pts[:4]
            if len(pts) < 2:
                o["type"] = "model"
        elif typ == "timeline":
            a, b = _num(v.get("from")), _num(v.get("to"))
            o["from"], o["to"], o["at"] = a, b, _num(v.get("at"))
            o["marks"] = [{"year": _num(m.get("year")), "label": _s(m.get("label"), 20)} for m in v.get("marks") or []
                          if isinstance(m, dict) and _num(m.get("year")) is not None][:4]
            if a is None or b is None or not b > a:
                o["type"] = "model"
            else:
                o["marks"] = [m for m in o["marks"] if a <= m["year"] <= b]
                if o["at"] is not None and not a <= o["at"] <= b:
                    o["at"] = None
        elif typ == "armor":
            pl, seen = [], set()
            for x in v.get("plates") or []:
                if not isinstance(x, dict) or x.get("part") not in PLATES or x["part"] in seen or not _mm(x.get("mm")):
                    continue
                a = _num(x.get("angle"))
                seen.add(x["part"])
                pl.append({"part": x["part"], "mm": _mm(x.get("mm")), "angle": a if a is not None and 0 <= a <= 85 else None,
                           "label": _s(x.get("label"), 22)})
            o["plates"] = pl[:3]
            if kind != "tank" or not pl or any(x["type"] == "armor" for x in scenes):
                o["type"] = "model"
                o["callouts"] = [{"part": {"turret_front": "turret", "hull_side": "hull"}.get(x["part"], "front_armor"),
                                  "label": f'{x["mm"]} mm'} for x in pl[:2]]
        elif typ == "hit":
            part = v.get("plate") if v.get("plate") in PLATES[:3] else "hull_front"
            mm, a = _mm(v.get("mm")), _num(v.get("angle"))
            if not mm and part in known:
                mm, a = known[part][0], a if a is not None else known[part][1]
            if not mm and known:
                part, (mm, a) = next(iter(known.items()))
            o.update(plate=part, mm=mm, angle=a if a is not None and 0 <= a <= 85 else None, shell=_s(v.get("shell"), 34))
            if kind != "tank" or not mm or any(x["type"] == "hit" for x in scenes):
                o["type"] = "model"
                o["callouts"] = [{"part": "front_armor", "label": f"{mm} mm"}] if mm else []
        if typ in ("inside", "armor") and kind == "submarine":
            comp = [_s(x, 18) for x in (v.get("compartments") or []) if isinstance(x, str) and x.strip()][:7]
            if len(comp) >= 2 and look == "deep" and not any(x["type"] == "inside" for x in scenes):
                o.update(type="inside", compartments=comp, hit=_s(v.get("hit"), 18))
                if o.get("fx") not in (None, "flood", "blast"):
                    used_fx.discard(o.pop("fx"))
                if o["hit"] and o["hit"].lower() not in [c.lower() for c in comp]:
                    o["hit"] = ""
            else:
                o["type"] = "model"
        elif typ == "inside":
            o["type"] = "model"
        if typ == "story" or (story and o["type"] == "model"):
            cast = []
            for c in (v.get("cast") or []):
                if not isinstance(c, dict) or c.get("asset") not in assets or c.get("asset") == "trees":
                    continue
                x = {"asset": c["asset"], "n": int(min(16, max(1, _num(c.get("n")) or 1))), "act": c.get("act") if c.get("act") in ACTS else "idle"}
                if x["act"] == "carry":
                    if c.get("by") in assets:
                        x.update(by=c["by"], crew=int(min(8, max(2, _num(c.get("crew")) or 4))))
                    else:
                        x["act"] = "idle"
                if c.get("mark") in ("check", "cross"):
                    x["mark"] = c["mark"]
                if c.get("label"):
                    x["label"] = _s(c.get("label"), 18)
                if c.get("fx") == "sound":
                    x["fx"] = "sound"
                cast.append(x)
            if not cast and assets:   # мозг не дал участников — герой прошлой сцены
                prev = next((x for x in reversed(scenes) if x["type"] == "story"), None)
                cast = [dict(prev["cast"][0], mark=None, label=None)] if prev else [{"asset": next(k for k in assets if k != "trees"), "n": 1, "act": "idle"}]
                cast = [{k: v for k, v in c.items() if v} for c in cast]
            if cast:
                setting = v.get("setting") if v.get("setting") in SETTINGS else "field"
                if setting == "sky" and any(c["act"] != "fly" for c in cast):   # в небе стоят только самолёты, остальное — на земле
                    setting = "field"
                if setting in ("sea", "underwater") and any(assets[c["asset"]]["kind"] in ("person", "tank", "vehicle") and c["act"] != "sink"
                                                            for c in cast):   # люди и танки по воде не ходят
                    setting = "field"
                o.update(type="story", cast=cast[:3], setting=setting,
                         cam=v.get("cam") if v.get("cam") in CAMS else "follow")
                o.pop("callouts", None)
                scenes.append(o)
                t += durs[i]
                continue
        if o["type"] == "model" and "callouts" not in o:
            o["callouts"] = [{"part": c["part"], "label": _s(c.get("label"), 26)} for c in (v.get("callouts") or [])
                             if isinstance(c, dict) and c.get("part") in parts and c.get("label")][:2]
            if not o["title"] and not o["kicker"]:
                o["title"] = _s(v.get("value") or sj["name"], 34)
        scenes.append(o)
        t += durs[i]
    if scenes:
        scenes[-1]["e"] = round(max(total, scenes[-1]["e"]), 3)
    stats = [{"k": _s(x.get("k"), 18), "v": _s(x.get("v"), 16)} for x in (sc.get("stats") or [])
             if isinstance(x, dict) and x.get("k") and x.get("v")][:4]
    hdr = _s(sc.get("header") or " · ".join(x for x in (sj["name"], sj["category"]) if x), 70)
    if story:
        sj["credit"] = "; ".join(sorted({a["credit"] for a in assets.values() if a.get("credit")}))
    elif assets:   # на местности: деревья тоже в авторах
        sj["credit"] = "; ".join([x for x in [sj.get("credit", "")] + [a["credit"] for a in assets.values() if a.get("credit")] if x])
    return {"T": round(total, 3), "fps": FPS, "palette": sc.get("palette", "graphite"), "subject": sj, "header": hdr, "look": look,
            "assets": {k: {kk: vv for kk, vv in a.items() if kk != "credit"} for k, a in assets.items()},
            "header2": _s(sc.get("header2", ""), 70), "scenes": scenes,
            "stats": stats, "question": _s(sc.get("question"), 80)}


LAST: dict = {}   # что движок сказал про модель в последнем рендере (для проверки кадров)


def visual_qc(frames: list[str], types: list[str] | None = None) -> list[str]:
    """Проверка картинки перед выкладкой (хозяин 03.12: «ты проверь их»): модель не белая болванка,
    не стоит на боку/носу, кадр не чёрный; в сцене брони видны оранжевые листы, в X-ray — голубой контур.
    types — тип сцены для каждого кадра. Возвращает список замечаний."""
    bad = []
    if LAST.get("shader_error"):
        bad.append("ошибка шейдера в движке (часть модели не видна)")
    try:
        from PIL import Image
        for f, typ in zip(frames, types or []):
            if typ not in ("armor", "hit"):
                continue
            px = list(Image.open(f).convert("HSV").resize((108, 192)).crop((0, 50, 108, 135)).getdata())
            acc = sum(1 for h, s, v in px if 20 <= h <= 40 and s > 120 and v > 150) / len(px)
            blue = sum(1 for h, s, v in px if 130 <= h <= 160 and s > 70 and v > 70) / len(px)
            if acc < 0.004:
                bad.append(f"сцена {'брони' if typ == 'armor' else 'попадания'}: не видно листов брони")
            if typ == "hit" and blue < 0.01:
                bad.append("сцена попадания: не видно X-ray контура модели")
    except Exception as e:  # noqa: BLE001
        log(f"  проверка кадров брони: {e}")
    d, kind = LAST.get("dims"), LAST.get("kind")
    if d:
        L, Hh, Wd = d
        if Hh > L * 0.9 or (kind in ("tank", "plane") and Hh > Wd * 1.6):
            bad.append("3D-модель стоит неровно (на носу или на боку)")
    try:
        from PIL import Image
        white = dark = n = 0
        for f in frames:
            im = Image.open(f).convert("HSV").resize((108, 192))
            px = list(im.crop((0, 60, 108, 125)).getdata())   # полоса, где стоит модель
            n += 1
            white += sum(1 for h, s, v in px if v > 225 and s < 22) / len(px) > 0.2
            dark += sum(v for h, s, v in px) / len(px) < 26
        if n and white >= max(2, n // 2):
            bad.append("3D-модель белая, без текстур")
        if n and dark >= max(2, n // 2):
            bad.append("кадры слишком тёмные")
    except Exception as e:  # noqa: BLE001
        log(f"  проверка кадров: {e}")
    return bad


class Engine:
    """Headless Chrome с движком. with Engine(data) as e: e.png(t) / e.jpeg(t)."""

    def __init__(self, data: dict):
        self.data = data

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        args = ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--allow-file-access-from-files",
                "--disable-background-timer-throttling", "--force-color-profile=srgb"]
        try:
            self.b = self.pw.chromium.launch(channel="chrome", headless=True, args=args)
        except Exception:  # noqa: BLE001  — нет Google Chrome → встроенный Chromium Playwright
            self.b = self.pw.chromium.launch(headless=True, args=args)
        self.page = self.b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        errs = []
        self.page.on("pageerror", lambda e: errs.append(str(e)))
        self.console = []   # ошибки WebGL (шейдер не собрался — деталь модели пропадает молча)
        self.page.on("console", lambda m: self.console.append(m.text[:600]) if m.type in ("error", "warning") else None)
        self.page.goto(ENGINE.as_uri())
        self.page.wait_for_function("window.engineReady === true", timeout=30000)
        info = self.page.evaluate("d => window.init(d)", self.data)
        if errs:
            raise RuntimeError("движок: " + errs[0][:300])
        self.anchors = info.get("anchors", [])
        self.note = info.get("note", "")
        self.info = info.get("info") or {}
        LAST.clear()
        LAST.update(note=self.note, dims=info.get("dims"), kind=(self.data.get("subject") or {}).get("kind"), info=self.info)
        LAST["fire"] = info.get("fire") or []
        if self.note:
            log(f"  3D-модель: {self.note}")
        if any("Shader Error" in m or "VALIDATE_STATUS" in m for m in self.console):
            LAST["shader_error"] = next(m for m in self.console if "Shader Error" in m or "VALIDATE_STATUS" in m)[:300]
            log("  движок: ошибка шейдера — " + LAST["shader_error"][:160])
        self.cdp = self.page.context.new_cdp_session(self.page)
        return self

    def shot(self, t: float, fmt: str = "jpeg") -> bytes:
        self.page.evaluate(f"window.frame({t:.4f})")
        r = self.cdp.send("Page.captureScreenshot", {"format": fmt, "quality": 93, "optimizeForSpeed": True}
                          if fmt == "jpeg" else {"format": "png"})
        return base64.b64decode(r["data"])

    def __exit__(self, *a):
        try:
            self.b.close()
        finally:
            self.pw.stop()


def render_video(data: dict, out: Path, start: float = 0.0, end: float | None = None) -> Path:
    """Все кадры → mp4 без звука (ffmpeg читает JPEG из трубы)."""
    end = data["T"] if end is None else end
    n = int(math.ceil((end - start) * FPS))
    cmd = [editor.FF, "-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), str(out)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    t0 = time.time()
    try:
        with Engine(data) as e:
            for k in range(n):
                ff.stdin.write(e.shot(start + k / FPS))
                if k and k % (FPS * 15) == 0:
                    log(f"  моушн: кадр {k}/{n} ({(time.time() - t0) / k * 1000:.0f} мс/кадр)")
    except BaseException:   # hunt-d HD5: движок упал — ffmpeg не оставляем висеть на открытой трубе
        ff.kill()
        ff.wait()
        raise
    ff.stdin.close()
    err = ff.stderr.read().decode(errors="ignore")
    if ff.wait():
        raise RuntimeError("ffmpeg: " + err[-500:])
    log(f"  моушн: {n} кадров за {(time.time() - t0) / 60:.1f} мин")
    return out


def stills(data: dict, times: list[float], out_dir: Path, prefix: str = "frame") -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    res = []
    with Engine(data) as e:
        for k, t in enumerate(times):
            p = out_dir / f"{prefix}_{k:02d}.jpg"
            p.write_bytes(e.shot(t))
            res.append(p)
    return res


def build(sc: dict, durs: list[float], voice: Path, words: list[dict], out_dir: Path, mood: str = "epic",
          subs: bool = True, title: str = "") -> dict:
    """Полный ролик: кадры движка + голос + музыка/эффекты (-14 LUFS) + субтитры 1–2 слова → final.mp4, thumb.jpg."""
    total = editor.duration(voice)
    data = normalize(sc, durs, total, fetch=True)
    tmp = out_dir / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    (out_dir / "motion.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    types = [s["type"] for s in data["scenes"]]
    log(f"моушн: {len(types)} сцен ({', '.join(f'{t}×{types.count(t)}' for t in dict.fromkeys(types))}), "
        f"модель: {data['subject']['kind']}{' (glb)' if data['subject'].get('glb') else ''}")
    vid = render_video(data, tmp / "motion.mp4")
    log("  звук: голос + музыка + эффекты, -14 LUFS…")
    bounds = [s["s"] for s in data["scenes"][1:]]
    hits = [s["s"] + 0.1 for s in data["scenes"] if s["type"] == "number"]
    hits += [round(f, 2) for f in LAST.get("fire", [])]                            # выстрел пушки
    hits += [s["s"] + 1.35 for s in data["scenes"] if s["type"] == "hit"]          # удар снаряда о броню
    hits = sorted(hits)
    sfx = editor.sfx_track(total, bounds, hits, tmp / "sfx.wav")
    aud = editor.mix_audio(voice, total, tmp / "audio.m4a", editor.pick_music(mood, total), mood, sfx=sfx)
    final = out_dir / "final.mp4"
    vf = []
    if subs and words:
        ass = editor.make_ass(words, tmp / "subs.ass", (W, H), per=2 if data.get("look") != "studio" else 3,
                              look="studio" if data.get("look") == "studio" else "motion")
        vf = ["-vf", f"ass={ass}:fontsdir={editor.SUB_FONTS}"]
    log("  финальный рендер…")
    editor.run([editor.FF, "-v", "error", "-y", "-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a", *vf,
                *editor.enc(19), "-c:a", "copy", "-t", f"{total:.2f}", "-movflags", "+faststart", str(final)])
    # превью: кадр самого ролика (крупная цифра с моделью) — в том же стиле, без субтитров
    pick = next((s for s in data["scenes"] if s["type"] == "number" and not _year(s.get("value", ""))),
                next((s for s in data["scenes"] if s["type"] == "number"), data["scenes"][0]))
    tt = min(pick["e"] - 0.2, pick["s"] + 1.8)
    thumb = out_dir / "thumb.jpg"
    editor.run([editor.FF, "-v", "error", "-y", "-ss", f"{tt:.2f}", "-i", str(vid), "-frames:v", "1", "-q:v", "2", str(thumb)])
    # 4 кадра для отчёта
    frames = []
    for k, s in enumerate(_report_scenes(data["scenes"])):
        p = out_dir / f"frame_{k + 1}.jpg"
        at = s["s"] + (2.3 if s["type"] in ("armor", "hit") else 2.0) + (0.6 if s["type"] == "armor" else 0)
        editor.run([editor.FF, "-v", "error", "-y", "-ss", f"{min(s['e'] - 0.3, at):.2f}", "-i", str(final),
                    "-frames:v", "1", "-q:v", "3", str(p)])
        frames.append(str(p))
    rep = editor.qc(final, total)
    vis = visual_qc(frames, [s["type"] for s in _report_scenes(data["scenes"])])
    if vis:
        rep["ok"] = False
        rep.setdefault("problems", []).extend(vis)
        log("  проверка кадров: " + "; ".join(vis))
    if rep["ok"]:
        for p in tmp.glob("*"):
            p.unlink(missing_ok=True)
        tmp.rmdir()
    credit = data["subject"].get("credit", "")
    return {"video": str(final), "thumb": str(thumb), "qc": rep, "frames": frames,
            "credits": [f"3D model{'s' if '; ' in credit else ''}: {credit}"] if credit else []}


def _year(v: str) -> bool:
    return bool(re.fullmatch(r"\s*\d{4}\s*", str(v)))


def _report_scenes(scenes: list[dict]) -> list[dict]:
    """По одной сцене каждого вида (до 4) — для отчёта."""
    seen, out = set(), []
    for typ in ("armor", "hit", "story", "number", "model", "map", "grid", "chart", "timeline"):
        for s in scenes:
            if s["type"] == typ and typ not in seen and (typ != "model" or s.get("callouts")) and not _year(s.get("value", "")):
                seen.add(typ)
                out.append(s)
                break
    return out[:5] or scenes[:4]


DEMO = {
    "title": "Bismarck", "header": "KMS BISMARCK · BATTLESHIP · 1940",
    "subject": {"kind": "ship", "name": "Bismarck", "category": "battleship",
                "params": {"length_m": 251, "beam_m": 36, "turrets_fore": 2, "turrets_aft": 2, "guns_per_turret": 2,
                           "funnels": 1, "secondary_per_side": 3}},
    "scenes": [
        {"viz": {"type": "number", "kicker": "the pride of the Kriegsmarine", "value": "251 m", "label": "length",
                 "view": "hero", "tag": "battleship", "note": "commissioned August 1940"}},
        {"viz": {"type": "model", "kicker": "main battery", "title": "Eight *38 cm* guns", "view": "bow",
                 "callouts": [{"part": "turret_1", "label": "Anton"}, {"part": "turret_2", "label": "Bruno"}],
                 "tag": "armament", "note": "four twin turrets"}},
        {"viz": {"type": "chart", "kicker": "length, metres", "title": "Bigger than Hood?", "unit": "m",
                 "items": [{"label": "HMS Hood", "value": 262}, {"label": "Bismarck", "value": 251, "hl": True},
                           {"label": "KGV class", "value": 227}], "tag": "comparison", "note": "Hood was longer, not stronger"}},
        {"viz": {"type": "map", "kicker": "Operation Rheinübung", "title": "Into the Atlantic",
                 "points": [{"name": "Gotenhafen", "lat": 54.5, "lon": 18.5}, {"name": "Bergen", "lat": 60.4, "lon": 5.3},
                            {"name": "Denmark Strait", "lat": 66.0, "lon": -27.0, "label": "24 May 1941"}],
                 "tag": "the breakout", "note": "May 1941"}},
        {"viz": {"type": "grid", "kicker": "crew of 2,200", "title": "Only *114* survived", "icon": "person",
                 "count": 2200, "highlight": 114, "caption": "survivors", "tag": "the cost", "note": "27 May 1941"}},
        {"viz": {"type": "timeline", "kicker": "from launch to the seabed", "title": "Under 3 years", "from": 1939, "to": 1942,
                 "at": 1941.4, "marks": [{"year": 1939.2, "label": "launched"}, {"year": 1940.6, "label": "commissioned"}],
                 "tag": "service", "note": "eight days at sea in combat"}},
    ],
}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "demo"
    d = ROOT / "videos" / "history" / "_motion_demo"
    durs = [5.0] * len(DEMO["scenes"])
    data = normalize(DEMO, durs, sum(durs))
    if cmd == "demo":
        ps = stills(data, [s["s"] + 2.6 for s in data["scenes"]], d)
        print("\n".join(map(str, ps)))
    elif cmd == "video":
        t0 = time.time()
        render_video(data, d / "demo.mp4")
        print(d / "demo.mp4", round(time.time() - t0, 1), "с")

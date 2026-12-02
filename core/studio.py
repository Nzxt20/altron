"""Студия контента My Shop: раскадровка с версиями и замками, герои/серии/персона, промпты для видео-моделей,
режиссёры (писатель → режиссёр → критик), рубрики контент-плана, видео из Reddit-поста.

Хранилище: memory/studio/<slug>/board.json (версии v1, v2…), memory/studio/characters.json, memory/studio/persona.json.
Фон — только open_brain. Ничего не публикует и не тратит деньги.
Голос: «зафиксируй сцену 3», «перегенерируй раскадровку», «покажи версии», «верни версию 2», «новый герой: Али — …»,
«серия Али: эпизод про зарядку», «промпты для veo по раскадровке X», «режиссёры: тема», «рубрики контент-плана»,
«сделай видео из https://reddit.com/…».
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory" / "studio"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) AltronStudio/1.0"}
SHOP = OWN.shop_desc()
MODELS = ("veo", "sora", "kling", "runway")


# ---------- helpers ----------
def _brain(prompt: str, max_tokens: int = 2500) -> str:
    import open_brain as OB
    return OB.chat("notes", [{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0.7)[0]


def _json(text: str, want: type | None = None):
    import llm_pool as P
    return P.parse_json(text, want) if want else P.parse_json(text)


def _jload(p: Path, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def _jsave(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def slug(s: str) -> str:
    t = re.sub(r"[^\w]+", "-", (s or "").lower(), flags=re.U).strip("-")[:48]
    return t or "board"


def _spawn(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


def _push(text: str) -> None:
    try:
        import tg_bot
        tg_bot.push(text)
    except Exception:  # noqa: BLE001
        pass


# ---------- герои, локации, серии, персона ----------
def _chars() -> dict:
    d = _jload(MEM / "characters.json", {})
    for k in ("characters", "locations", "series"):
        d.setdefault(k, {})
    return d


def _save_chars(d: dict) -> None:
    _jsave(MEM / "characters.json", d)


def add_character(name: str, look: str = "", voice: str = "", traits: str = "") -> dict:
    name = name.strip(" «»\"'.")
    if not look:
        look = _brain(f"Опиши внешность персонажа «{name}» одной строкой по-английски для промпта генератора картинок "
                      "(возраст, лицо, волосы, одежда, цвета). Без имён брендов.", 200).strip()
    d = _chars()
    d["characters"][name.lower()] = {"name": name, "look": look.strip(), "voice": voice, "traits": traits,
                                     "t": time.strftime("%F")}
    _save_chars(d)
    return d["characters"][name.lower()]


def get_character(name: str) -> dict | None:
    n = (name or "").strip(" «»\"'.").lower()
    d = _chars()["characters"]
    if n in d:
        return d[n]
    return next((v for k, v in d.items() if n and (n in k or k in n)), None)


def add_location(name: str, look: str) -> dict:
    d = _chars()
    d["locations"][name.lower().strip()] = {"name": name.strip(), "look": look.strip(), "t": time.strftime("%F")}
    _save_chars(d)
    return d["locations"][name.lower().strip()]


def persona() -> dict:
    return _jload(MEM / "persona.json", {})


def set_persona(name: str, look: str = "", voice: str = "", traits: str = "", tone: str = "") -> dict:
    p = {"name": name.strip(), "look": look.strip(), "voice": voice, "traits": traits, "tone": tone, "t": time.strftime("%F")}
    _jsave(MEM / "persona.json", p)
    return p


def persona_prompt() -> str:
    """Текст для сценариста: говорить от лица постоянного персонажа бренда. Пусто — персоны нет."""
    p = persona()
    if not p.get("name"):
        return ""
    return (f"Говори от лица персонажа бренда «{p['name']}». Характер: {p.get('traits') or 'дружелюбный эксперт'}. "
            f"Манера: {p.get('tone') or p.get('voice') or 'разговорная'}. "
            + (f"Внешность для визуалов (дословно): {p['look']}." if p.get("look") else ""))


def new_series(name: str, hero: str = "") -> dict:
    d = _chars()
    h = get_character(hero) if hero else None
    d["series"][name.lower().strip()] = {"name": name.strip(), "hero": (h or {}).get("name", hero.strip()), "episodes": [],
                                         "t": time.strftime("%F")}
    _save_chars(d)
    return d["series"][name.lower().strip()]


def _hero_look(series_name: str) -> tuple[str, str]:
    s = _chars()["series"].get(series_name.lower().strip())
    if not s:
        return "", ""
    h = get_character(s.get("hero", ""))
    return s.get("hero", ""), (h or {}).get("look", "")


def series_episode(name: str, topic: str) -> str:
    """Эпизод серии: сценарий + раскадровка, в каждом visual_prompt одно и то же описание героя."""
    d = _chars()
    key = name.lower().strip()
    if key not in d["series"]:
        h = get_character(name)
        if not h:
            return f"Серии «{name}» нет. Скажите «новая серия {name} герой <имя героя>» или заведите героя: «новый герой: Имя — описание»."
        new_series(name, h["name"])
        d = _chars()
    hero, look = _hero_look(key)
    extra = persona_prompt() if not look else ""
    txt = _brain(f"Сценарий серии «{d['series'][key]['name']}», эпизод про «{topic}» для {SHOP}. Герой: {hero or 'ведущий'}"
                 f"{' (' + look + ')' if look else ''}. До 45 секунд, 90-120 слов, хук в первые 2 секунды, CTA в магазин. "
                 "Помечай [ВИЗУАЛ: ...] по-английски и вставляй в каждый визуал описание героя дословно. " + extra, 1500)
    if look:
        txt = re.sub(r"\[ВИЗУАЛ:\s*", lambda m: m.group(0) + (look + ". " if look.lower() not in txt.lower() else ""), txt) \
            if "[ВИЗУАЛ" in txt else txt
    b = make_board(f"{name}: {topic}\n\n{txt}", hero=hero, hero_look=look)
    d = _chars()
    d["series"][key]["episodes"].append({"n": len(d["series"][key]["episodes"]) + 1, "title": topic, "board": b["slug"],
                                         "t": time.strftime("%F")})
    _save_chars(d)
    return f"{txt}\n\nРаскадровка: {b['slug']} (v{b['current']}, {len(cur(b)['shots'])} кадров). Герой во всех кадрах: {hero or '-'}."


# ---------- раскадровка: версии и замки ----------
def board_path(sl: str) -> Path:
    return MEM / sl / "board.json"


def load_board(name: str = "") -> dict | None:
    """Раскадровка по части имени; без имени — самая свежая."""
    if not MEM.exists():
        return None
    boards = [p for p in MEM.glob("*/board.json")]
    if not boards:
        return None
    n = slug(name) if name else ""
    pick = [p for p in boards if n and (n == p.parent.name or n in p.parent.name)] if n else []
    p = pick[0] if pick else (None if n else max(boards, key=lambda x: x.stat().st_mtime))
    return _jload(p, None) if p else None


def save_board(b: dict) -> Path:
    p = board_path(b["slug"])
    _jsave(p, b)
    return p


def cur(b: dict) -> dict:
    return next(v for v in b["versions"] if v["v"] == b["current"])


def _enforce(shots: list[dict], look: str) -> list[dict]:
    out = []
    for i, s in enumerate(shots, 1):
        s = dict(s)
        s["n"] = i
        vp = str(s.get("visual_prompt", ""))
        if look and look.lower() not in vp.lower():
            vp = f"{look}. {vp}"
        s["visual_prompt"] = vp
        out.append(s)
    return out


SHOT_FMT = ('{"duration": секунды, "voice": текст диктора, "visual_prompt": описание кадра по-английски, '
            '"camera": план и движение камеры по-английски, "motion": что движется в кадре, "broll_query": 2-3 слова по-английски}')


def make_shots(source: str, hero: str = "", hero_look: str = "", n: str = "6-12") -> list[dict]:
    persona_line = ""
    if hero_look:
        persona_line = (f"Единственный герой: {hero or 'ведущий'}. Его описание ({hero_look}) вставляй ДОСЛОВНО в каждый visual_prompt. ")
    txt = _brain(f"Сделай раскадровку видео ({n} кадров) по теме/сценарию ниже. {persona_line}"
                 f"Верни ТОЛЬКО JSON-список объектов: {SHOT_FMT}.\n\n" + source[:6000], 3500)
    shots = _json(txt, list)
    if not isinstance(shots, list):
        raise RuntimeError("мозг вернул не список кадров")
    shots = [s for s in shots if isinstance(s, dict)]
    t = 0.0
    for s in shots:
        try:
            s["duration"] = float(s.get("duration") or 5)
        except (TypeError, ValueError):
            s["duration"] = 5.0
        s["t"] = round(t, 1)
        t += s["duration"]
    return _enforce(shots, hero_look)


def create_board(topic: str, shots: list[dict], aspect: str = "16:9", hero: str = "", hero_look: str = "", note: str = "создано") -> dict:
    sl = slug(topic.splitlines()[0] if topic else "board")
    old = _jload(board_path(sl), None)
    if old:   # то же название — новая версия
        v = max(x["v"] for x in old["versions"]) + 1
        old["versions"].append({"v": v, "t": time.strftime("%F %T"), "note": note, "shots": shots, "locked": []})
        old["current"] = v
        save_board(old)
        return old
    b = {"slug": sl, "topic": topic, "aspect": aspect, "hero": hero, "hero_look": hero_look, "current": 1,
         "versions": [{"v": 1, "t": time.strftime("%F %T"), "note": note, "shots": shots, "locked": []}]}
    save_board(b)
    return b


def make_board(topic: str, hero: str = "", hero_look: str = "", aspect: str = "") -> dict:
    shots = make_shots(topic, hero, hero_look)
    asp = aspect or ("9:16" if re.search(r"шорт|short|рилс|reels|вертикал", topic, re.I) else "16:9")
    return create_board(topic, shots, asp, hero, hero_look)


def _new_version(b: dict, shots: list[dict], locked: list[int], note: str) -> dict:
    v = max(x["v"] for x in b["versions"]) + 1
    b["versions"].append({"v": v, "t": time.strftime("%F %T"), "note": note, "shots": shots, "locked": sorted(set(locked))})
    b["current"] = v
    save_board(b)
    return b


def lock_scene(name: str, n: int, flag: bool = True) -> str:
    b = load_board(name)
    if not b:
        return "Раскадровки нет. Скажите «раскадровка <тема>»."
    v = cur(b)
    if not 1 <= n <= len(v["shots"]):
        return f"В раскадровке {len(v['shots'])} кадров, сцены {n} нет."
    s = set(v["locked"])
    (s.add if flag else s.discard)(n)
    v["locked"] = sorted(s)
    save_board(b)
    return (f"Сцена {n} зафиксирована" if flag else f"Сцена {n} разблокирована") + f" ({b['slug']}, v{b['current']}). Замки: {v['locked'] or 'нет'}."


def regenerate(name: str = "") -> str:
    """Новая версия: перегенерируются только незафиксированные сцены."""
    b = load_board(name)
    if not b:
        return "Раскадровки нет. Скажите «раскадровка <тема>»."
    v = cur(b)
    free = [s["n"] for s in v["shots"] if s["n"] not in v["locked"]]
    if not free:
        return "Все сцены зафиксированы, перегенерировать нечего."
    look = b.get("hero_look", "")
    txt = _brain(f"Тема: {b['topic'][:1500]}\nТекущая раскадровка: {json.dumps(v['shots'], ensure_ascii=False)[:5000]}\n"
                 f"Зафиксированные сцены (не менять): {v['locked']}. Перепиши ТОЛЬКО сцены {free}, лучше по удержанию внимания "
                 f"и без повторов. {('Герой дословно в каждом visual_prompt: ' + look + '. ') if look else ''}"
                 f"Верни JSON-список только для этих сцен, у каждой поле n и {SHOT_FMT}.", 3500)
    new = _json(txt, list)
    if not isinstance(new, list):
        return "Мозг не вернул новые сцены, оставил как было."
    by_n = {int(x.get("n", 0)): x for x in new if isinstance(x, dict) and str(x.get("n", "")).isdigit()}
    shots = []
    for s in v["shots"]:
        r = by_n.get(s["n"]) if s["n"] in free else None
        shots.append({**s, **{k: x for k, x in r.items() if k != "n"}} if r else s)
    shots = _enforce(shots, look)
    for s, o in zip(shots, v["shots"]):          # замки неприкосновенны
        if o["n"] in v["locked"]:
            s.update(o)
    _new_version(b, shots, v["locked"], f"перегенерированы {free}")
    return f"Готово: версия {b['current']}, заменил сцены {[n for n in free if n in by_n] or free}, зафиксированные не тронул ({v['locked'] or 'замков нет'})."


def versions_text(name: str = "") -> str:
    b = load_board(name)
    if not b:
        return "Раскадровок нет."
    return f"Раскадровка «{b['slug']}», текущая v{b['current']}:\n" + "\n".join(
        f"v{x['v']} · {x['t']} · {len(x['shots'])} кадров · {x.get('note', '')}" + (f" · замки {x['locked']}" if x["locked"] else "")
        for x in b["versions"])


def restore(name: str, v: int) -> str:
    b = load_board(name)
    if not b:
        return "Раскадровок нет."
    src = next((x for x in b["versions"] if x["v"] == v), None)
    if not src:
        return f"Версии {v} нет. " + versions_text(name)
    _new_version(b, [dict(s) for s in src["shots"]], list(src["locked"]), f"возврат к v{v}")
    return f"Вернул версию {v}: теперь она текущая как v{b['current']} (история сохранена)."


def board_text(b: dict) -> str:
    v = cur(b)
    return f"{b['slug']} v{b['current']}:\n" + "\n".join(
        f"{'🔒' if s['n'] in v['locked'] else '  '}{s['n']}. [{s.get('duration', '')}с] {s.get('voice', '')[:80]}" for s in v["shots"])


# ---------- промпты для видео-моделей ----------
NEG = "text overlays, watermark, logo, distorted hands, extra fingers, flicker, morphing faces, low quality, blurry"


def _near(x: float, opts: tuple) -> int:
    return min(opts, key=lambda o: abs(o - x))


def _shot_text(s: dict) -> str:
    cam = s.get("camera") or "medium shot, slow push-in"
    mot = s.get("motion") or "subtle natural movement"
    return f"{s.get('visual_prompt', '')}. Camera: {cam}. Motion: {mot}."


def video_prompts(board, model: str = "veo", save: bool = True) -> list[dict]:
    """Покадровые промпты в формате модели: veo | sora | kling | runway. board — dict или имя."""
    b = board if isinstance(board, dict) and "versions" in board else load_board(str(board))
    if isinstance(board, dict) and "versions" not in board:   # просто список кадров
        b = {"slug": "adhoc", "aspect": "16:9", "versions": [{"v": 1, "shots": board.get("shots", []), "locked": []}], "current": 1}
    if not b:
        raise RuntimeError("раскадровки нет")
    model = model.lower()
    if model not in MODELS:
        raise RuntimeError("модели: " + ", ".join(MODELS))
    asp = b.get("aspect") or "16:9"
    vert = asp == "9:16"
    out = []
    for s in cur(b)["shots"]:
        d = float(s.get("duration") or 5)
        text = _shot_text(s)
        if model == "veo":
            p = {"model": "veo-3", "prompt": text + (f' Dialogue: "{s["voice"][:140]}"' if s.get("voice") else ""),
                 "aspect_ratio": asp, "duration_seconds": _near(d, (4, 6, 8)), "negative_prompt": NEG, "generate_audio": True}
        elif model == "sora":
            p = {"model": "sora-2", "prompt": text, "size": "720x1280" if vert else "1280x720", "seconds": str(_near(d, (4, 8, 12))),
                 "negative": NEG}
        elif model == "kling":
            p = {"model_name": "kling-v2-master", "prompt": text, "negative_prompt": NEG, "duration": str(_near(d, (5, 10))),
                 "aspect_ratio": asp, "cfg_scale": 0.5, "mode": "pro"}
        else:
            p = {"model": "gen4_turbo", "promptText": text[:1000], "duration": _near(d, (5, 10)), "ratio": "720:1280" if vert else "1280:720"}
        out.append({"n": s["n"], "model": model, "request": p})
    if save and b["slug"] != "adhoc":
        d = board_path(b["slug"]).parent
        _jsave(d / f"prompts-{model}.json", out)
        (d / f"prompts-{model}.txt").write_text("\n\n".join(f"# Кадр {o['n']} ({model})\n" + json.dumps(o["request"], ensure_ascii=False, indent=1)
                                                           for o in out), encoding="utf-8")
    return out


def video_prompts_text(name: str, model: str) -> str:
    try:
        r = video_prompts(name, model)
    except Exception as e:  # noqa: BLE001
        return f"Промпты не вышли: {str(e)[:120]}"
    b = load_board(name)
    return (f"Промпты для {model}: {len(r)} кадров, сохранил в {board_path(b['slug']).parent}/prompts-{model}.json и .txt\n"
            f"Кадр 1: {json.dumps(r[0]['request'], ensure_ascii=False)[:400]}")


# ---------- режиссёры ----------
def direct(topic: str, rounds: int = 2) -> dict:
    """писатель → режиссёр (кадры) → критик (удержание/единство, правки) → переписанная раскадровка. До 2 кругов."""
    rounds = max(1, min(2, rounds))
    p = persona()
    script = _brain(f"Ты сценарист канала {SHOP}. Напиши сценарий до 45 секунд (90-120 слов) про «{topic}»: хук за 2 секунды, "
                    "поворот каждые 20 секунд, CTA в магазин. " + persona_prompt(), 1200)
    look = p.get("look", "")
    shots = make_shots(script, p.get("name", ""), look)
    b = create_board(topic, shots, "9:16" if re.search(r"шорт|short|рилс|reels", topic, re.I) else "16:9", p.get("name", ""), look,
                     note="режиссёр: черновик")
    critic: dict = {}
    for r in range(rounds):
        txt = _brain("Ты критик видео. Оцени раскадровку по удержанию внимания и единству героя/стиля. Верни JSON "
                     '{"retention": 0-10, "consistency": 0-10, "fixes": ["конкретная правка со ссылкой на номер сцены"]}.\n'
                     + json.dumps(cur(b)["shots"], ensure_ascii=False)[:6000], 700)
        critic = _json(txt, dict) or {}
        sc = min(float(critic.get("retention") or 0), float(critic.get("consistency") or 0))
        if sc >= 8 or not critic.get("fixes"):
            break
        txt = _brain("Ты режиссёр. Перепиши раскадровку с учётом правок критика. " + (f"Герой дословно в каждом visual_prompt: {look}. " if look else "")
                     + f"Правки: {json.dumps(critic['fixes'], ensure_ascii=False)}\nВерни ТОЛЬКО JSON-список кадров: {SHOT_FMT}.\n"
                     + json.dumps(cur(b)["shots"], ensure_ascii=False)[:6000], 3500)
        new = _json(txt, list)
        if isinstance(new, list) and new:
            _new_version(b, _enforce([s for s in new if isinstance(s, dict)], look), [], f"режиссёр: круг {r + 1}, правки критика")
    b["critic"] = critic
    save_board(b)
    return b


def direct_text(topic: str) -> str:
    try:
        b = direct(topic)
    except Exception as e:  # noqa: BLE001
        return f"Режиссёры не справились: {str(e)[:120]}"
    c = b.get("critic") or {}
    return (f"Готово: «{b['slug']}», версия {b['current']}, {len(cur(b)['shots'])} кадров. Критик: удержание {c.get('retention', '?')}/10, "
            f"единство {c.get('consistency', '?')}/10.\n" + board_text(b))


# ---------- рубрики ----------
RUBRICS = ("обзор", "сравнение", "распаковка", "новости", "советы", "история", "акция")
_RUB_RX = (("распаковка", r"распаков|unbox|qutini|ochamiz"),
           ("сравнение", r"\bvs\b|сравнен|против|taqqos|что лучше|qaysi yaxshi|или\s+\w+\s*\?"),
           ("акция", r"акци[яиюй]|скидк|распродаж|chegirma|aksiya|\bsale\b|подарок|бонус"),
           ("новости", r"новост|анонс|презентац|yangilik|утечк|слух|news|вышел|представил"),
           ("история", r"истори|эволюц|как появил|tarix|легенд|untold|\d{4}\s*год"),
           ("советы", r"как\s|совет|лайфхак|ошибк|проверить|выбрать|на что смотреть|чек.?лист|qanday|maslahat|топ.?\d|\bтоп\b"),
           ("обзор", r"обзор|review|obzor|тест|стоит ли|опыт|впечатлен"))
_MODEL_RX = re.compile(r"\b(iphone\s*\d+\s*(?:pro\s*max|pro|plus|mini)?|samsung\s*\w+|galaxy\s*\w+|xiaomi\s*\w+|redmi\s*\w+|"
                       r"pixel\s*\d+|ipad\s*\w*|macbook\s*\w*|airpods\s*\w*|apple watch)", re.I)


def classify(text: str) -> dict:
    t = (text or "").lower()
    rub = next((r for r, rx in _RUB_RX if re.search(rx, t)), "прочее")
    tags = [rub] + sorted({re.sub(r"\s+", " ", m.group(1).strip()).lower() for m in _MODEL_RX.finditer(t)})[:4]
    return {"rubric": rub, "tags": tags}


def rubrics_report(save: bool = True) -> str:
    import content
    plan = content._plan()
    if not plan:
        return "Контент-план пуст, рубрик нет."
    cnt: dict[str, int] = {}
    changed = False
    for it in plan:
        if not it.get("rubric"):
            c = classify(it.get("title", ""))
            it["rubric"], it["tags"] = c["rubric"], c["tags"]
            changed = True
        cnt[it["rubric"]] = cnt.get(it["rubric"], 0) + 1
    if changed and save:
        content._save_plan(plan)
    tot = sum(cnt.values())
    lines = [f"{r}: {cnt.get(r, 0)} ({round(100 * cnt.get(r, 0) / tot)}%)" for r in RUBRICS if cnt.get(r)]
    if cnt.get("прочее"):
        lines.append(f"прочее: {cnt['прочее']}")
    miss = [r for r in RUBRICS if not cnt.get(r)]
    top = max(cnt, key=cnt.get)
    tip = (f"\nНет рубрик: {', '.join(miss)}." if miss else "") + (f"\nПерекос: «{top}» {round(100 * cnt[top] / tot)}%." if cnt[top] / tot > 0.5 else "")
    return "Рубрики контент-плана:\n" + "\n".join(lines) + tip


# ---------- видео из Reddit-поста ----------
def reddit_post(url: str) -> dict:
    import security as S
    u = url.split("?")[0].split("#")[0].rstrip("/") + ".json"
    j = S.safe_get(u, headers=UA, timeout=25).json()
    post = j[0]["data"]["children"][0]["data"]
    coms = [c["data"].get("body", "") for c in (j[1]["data"]["children"] if len(j) > 1 else []) if c.get("kind") == "t1"][:5]
    return {"title": post.get("title", ""), "text": post.get("selftext", ""), "sub": post.get("subreddit", ""), "comments": coms}


def video_from_reddit(url: str) -> str:
    """Скрипт + озвучка + раскадровка в папке проекта. Тяжёлое — в фоне, итог в Telegram."""
    if not re.match(r"https?://(?:\w+\.)?reddit\.com/", url):
        return "Нужна ссылка на пост reddit.com."

    def job():
        try:
            import content
            import yt_edit
            post = reddit_post(url)
            topic = post["title"]
            sl = slug(topic)
            folder = MEM / sl
            folder.mkdir(parents=True, exist_ok=True)
            src = f"{post['title']}\n{post['text'][:2500]}\nКомментарии: " + " | ".join(c[:200] for c in post["comments"][:3])
            script = content.script(src, "short")
            (folder / "script.md").write_text(f"# {topic}\nИсточник: {url}\n\n{script}\n", encoding="utf-8")
            spoken = re.sub(r"\[ВИЗУАЛ:.*?\]", "", script, flags=re.S).strip()
            v = yt_edit.voiceover(spoken, folder / "voice.mp3", "ru")
            b = make_board(script + "\nшортс", aspect="9:16")
            _push(f"🎬 Видео из Reddit готово: {folder}\nСценарий, озвучка ({'есть' if isinstance(v, Path) else 'нет: ' + str(v)[:60]}), "
                  f"раскадровка {b['slug']} v{b['current']}.")
        except Exception as e:  # noqa: BLE001
            _push(f"🎬 Видео из Reddit не вышло: {str(e)[:150]}")
    _spawn(job)
    return "Начал: сценарий, озвучка и раскадровка из поста. Пришлю в Telegram, когда проект будет готов."


# ---------- голос ----------
HINT = re.compile(r"(зафикс\w+\s+сцен|разблокир\w+\s+сцен|перегенерир\w+\s+раскадр|покажи\s+верси|верни\s+верси|"
                  r"нов(?:ый|ого)\s+(?:герой|героя|персонаж\w*)\s*:|нов(?:ая|ую)\s+локаци\w*\s*:|нов(?:ая|ую)\s+серию?\s|"
                  r"сери[яию]\s+[^:]{1,40}:\s*эпизод|покажи\s+(?:героев|персонажей|серии)|персона\w*\s+(?:бренда|phone\s*arena|магазина)|"
                  r"промпты?\s+для\s+(?:veo|sora|kling|runway)|режисс[её]ры?\s*:|прогони\s+через\s+режисс|"
                  r"рубрик\w+\s+контент.?план|сделай\s+видео\s+из\s+https?://\S*reddit)", re.I)


def handle(text: str, low: str, state: dict) -> str | None:
    t = (text or "").strip()
    low = low or t.lower()
    if not HINT.search(low):
        return None
    try:
        if m := re.search(r"(зафикс\w+|разблокир\w+)\s+сцен\w*\s+(\d+)", low):
            return lock_scene("", int(m.group(2)), m.group(1).startswith("зафикс"))
        if re.search(r"перегенерир\w+\s+раскадр", low):
            m = re.search(r"раскадров\w*\s+(.+)", t, re.I)
            return regenerate(m.group(1) if m else "")
        if re.search(r"покажи\s+верси", low):
            return versions_text()
        if m := re.search(r"верни\s+верси\w*\s+(\d+)", low):
            return restore("", int(m.group(1)))
        if m := re.search(r"промпты?\s+для\s+(veo|sora|kling|runway)(?:.*?раскадровк\w*\s+(.+))?", t, re.I):
            return video_prompts_text((m.group(2) or "").strip(), m.group(1).lower())
        if m := re.search(r"нов(?:ый|ого)\s+(?:герой|героя|персонаж\w*)\s*:\s*(.+)", t, re.I | re.S):
            parts = re.split(r"\s+[—–-]\s+|\s*,\s*|\s*:\s*", m.group(1).strip(), maxsplit=1)
            c = add_character(parts[0], parts[1] if len(parts) > 1 else "")
            return f"Герой «{c['name']}» сохранён. Внешность для визуалов: {c['look'][:200]}"
        if m := re.search(r"нов(?:ая|ую)\s+локаци\w*\s*:\s*(.+)", t, re.I | re.S):
            parts = re.split(r"\s+[—–-]\s+|\s*,\s*", m.group(1).strip(), maxsplit=1)
            if len(parts) < 2:
                return "Скажите: «новая локация: название — описание»."
            return f"Локация «{add_location(parts[0], parts[1])['name']}» сохранена."
        if m := re.search(r"нов(?:ая|ую)\s+серию?\s+(.+?)\s+(?:герой|героя)\s+(.+)", t, re.I):
            s = new_series(m.group(1), m.group(2))
            return f"Серия «{s['name']}» создана, герой: {s['hero']}."
        if m := re.search(r"сери[яию]\s+([^:]{1,40}):\s*эпизод\w*\s+про\s+(.+)", t, re.I | re.S):
            return series_episode(m.group(1), m.group(2).strip())
        if re.search(r"покажи\s+(?:героев|персонажей|серии)", low):
            d = _chars()
            return ("Герои: " + (", ".join(v["name"] for v in d["characters"].values()) or "нет") + "\nЛокации: "
                    + (", ".join(v["name"] for v in d["locations"].values()) or "нет") + "\nСерии: "
                    + (", ".join(f"{v['name']} ({len(v['episodes'])} эп.)" for v in d["series"].values()) or "нет"))
        if m := re.search(r"персона\w*\s+(?:бренда|phone\s*arena|магазина)\s*:\s*(.+)", t, re.I | re.S):
            parts = re.split(r"\s+[—–-]\s+|\s*,\s*", m.group(1).strip(), maxsplit=1)
            look = parts[1] if len(parts) > 1 else ""
            p = set_persona(parts[0], look, traits=look)
            return f"Персона бренда «{p['name']}» сохранена. Скажите «сценарий … от лица персонажа», и она заговорит."
        if m := re.search(r"(?:режисс[её]ры?\s*:|прогони\s+через\s+режисс[её]ров)\s*(.+)", t, re.I | re.S):
            return direct_text(m.group(1).strip())
        if re.search(r"рубрик\w+\s+контент.?план", low):
            return rubrics_report()
        if m := re.search(r"сделай\s+видео\s+из\s+(https?://\S+)", t, re.I):
            return video_from_reddit(m.group(1))
    except Exception as e:  # noqa: BLE001
        return f"Не получилось: {str(e)[:160]}"
    return None


def route(text: str, low: str, state: dict) -> str | None:
    """Общая точка входа: студия, потом маркетинг. Вызывается из seo/yt_pack/yt_edit/content.handle."""
    r = handle(text, low, state)
    if r is not None:
        return r
    try:
        import marketing
        return marketing.handle(text, low, state)
    except ImportError:
        return None


# ---------- selftest ----------
def selftest() -> bool:
    import tempfile
    g = globals()
    saved = {k: g[k] for k in ("MEM", "_brain", "_spawn", "_push")}
    tmp = Path(tempfile.mkdtemp(prefix="studio-st-"))
    calls: list = []
    try:
        g["MEM"] = tmp
        g["_spawn"] = lambda fn: calls.append("spawn")
        g["_push"] = lambda t: calls.append(t)

        def fake(prompt: str, max_tokens: int = 2500) -> str:
            if "Ты критик видео" in prompt:
                return json.dumps({"retention": 6, "consistency": 9, "fixes": ["сцена 2 длинная"]}) if not calls.count("crit") and not calls.append("crit") else \
                    json.dumps({"retention": 9, "consistency": 9, "fixes": []})
            if "Перепиши ТОЛЬКО" in prompt:
                return json.dumps([{"n": 2, "duration": 4, "voice": "новая", "visual_prompt": "new shot"},
                                   {"n": 1, "duration": 4, "voice": "ЛОМАЕТ ЗАМОК", "visual_prompt": "bad"}])
            if "Сделай раскадровку" in prompt or "Ты режиссёр" in prompt:
                return json.dumps([{"duration": 5, "voice": f"в{i}", "visual_prompt": f"shot {i}", "camera": "wide", "motion": "walk"}
                                   for i in range(1, 5)])
            if "Опиши внешность" in prompt:
                return "young man, 25, short black hair, red hoodie"
            if "Сценарий серии" in prompt or "Ты сценарист" in prompt:
                return "Хук. [ВИЗУАЛ: shop interior] Текст. CTA"
            return "[]"
        g["_brain"] = fake

        c = add_character("Али", "")
        ok = "red hoodie" in c["look"] and get_character("али")["name"] == "Али"
        b = make_board("Обзор iPhone 17", hero="Али", hero_look=c["look"])
        ok = ok and b["current"] == 1 and all(c["look"] in s["visual_prompt"] for s in cur(b)["shots"]) and board_path(b["slug"]).exists()
        ok = ok and "зафиксирована" in lock_scene("", 1) and cur(load_board(""))["locked"] == [1]
        before = cur(load_board(""))["shots"][0]["voice"]
        r = regenerate("")
        b2 = load_board("")
        sh = cur(b2)["shots"]
        ok = ok and b2["current"] == 2 and sh[0]["voice"] == before and sh[1]["voice"] == "новая" and c["look"] in sh[1]["visual_prompt"]
        ok = ok and "v1" in versions_text("") and "v2" in versions_text("")
        ok = ok and "Вернул версию 1" in restore("", 1) and load_board("")["current"] == 3
        ok = ok and "разблокирована" in lock_scene("", 1, False)
        for m in MODELS:
            vp = video_prompts("", m)
            ok = ok and len(vp) == 4 and (board_path(b["slug"]).parent / f"prompts-{m}.json").exists()
        v = video_prompts("", "veo")[0]["request"]
        ok = ok and v["duration_seconds"] in (4, 6, 8) and v["aspect_ratio"] == "16:9" and "negative_prompt" in v
        ok = ok and video_prompts("", "sora")[0]["request"]["size"] == "1280x720"
        ok = ok and video_prompts("", "runway")[0]["request"]["ratio"] == "1280:720"
        # серия
        new_series("Магазин Али", "Али")
        r = series_episode("магазин али", "зарядка")
        ok = ok and "Раскадровка" in r and len(_chars()["series"]["магазин али"]["episodes"]) == 1
        ok = ok and "Серии «xyz» нет" in series_episode("xyz", "тема")
        # персона
        set_persona("Арена", look="friendly robot", traits="дружелюбный")
        ok = ok and "Арена" in persona_prompt()
        # режиссёры
        calls.clear()
        d = direct("шортс про зарядку")
        ok = ok and d["current"] >= 2 and d["critic"].get("retention") == 9
        # рубрики
        ok = ok and classify("Распаковка iPhone 17 Pro Max")["rubric"] == "распаковка" and classify("iPhone 16 vs Galaxy S25")["rubric"] == "сравнение"
        ok = ok and classify("Как выбрать б/у iPhone")["rubric"] == "советы" and "iphone 17 pro max" in classify("Распаковка iPhone 17 Pro Max")["tags"]
        import content
        sm = {k: content.__dict__[k] for k in ("MEM",)}
        content.MEM = tmp / "c"
        try:
            content.plan_add("Распаковка iPhone 17")
            content.plan_add("Акция на AirPods")
            rr = rubrics_report()
            ok = ok and "распаковка: 1" in rr and "акция: 1" in rr and content._plan()[0].get("rubric") == "распаковка"
        finally:
            content.MEM = sm["MEM"]
        # handle
        ok = ok and "Сцена 2 зафиксирована" in (handle("зафиксируй сцену 2", "зафиксируй сцену 2", {}) or "")
        ok = ok and "veo" in (handle("промпты для veo по раскадровке обзор", "промпты для veo по раскадровке обзор", {}) or "")
        ok = ok and "Герой «Бек»" in (handle("новый герой: Бек — tall guy, blue jacket", "новый герой: бек — tall guy", {}) or "")
        ok = ok and handle("привет", "привет", {}) is None
        calls.clear()
        ok = ok and "Начал" in video_from_reddit("https://www.reddit.com/r/iphone/comments/abc/x/") and calls == ["spawn"]
        ok = ok and "reddit.com" in video_from_reddit("https://evil.com/x")
        return bool(ok)
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("selftest error:", repr(e))
        return False
    finally:
        g.update(saved)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    print("OK" if selftest() else "FAIL")

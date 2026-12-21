"""Память о местах вещей: «я положил ключи в ящик стола» → «где мои ключи?».

Файл memory/places.json: вещь → место, когда; история последних 5 мест. Без мозга и сети.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "memory" / "places.json"
PUT = re.compile(r"^(?:я\s+)?(?:положил\w*|оставил\w*|убрал\w*|спрятал\w*|повесил\w*|поставил\w*|засунул\w*)\s+(?:свои\s+|мои\s+)?"
                 r"(?P<x>.{2,40}?)\s+(?P<y>(?:в|во|на|под|за|у|около|возле|рядом с)\s+.{2,60})$", re.I)
# «паспорт лежит в сейфе», «машина стоит на парковке» — тоже запоминаем (было None)
PUT2 = re.compile(r"^(?!(?:что|кто|где|какой|какая|какие|сколько|чего|почему|зачем|ещё|еще|тут|там|это)\b)(?:мо[йияё]\s+|мои\s+)?(?P<x>[\wё -]{2,40}?)\s+(?:лежит|лежат|стоит|стоят|висит|висят)\s+(?P<y>(?:в|во|на|под|за|у|около|возле|рядом с)\s+.{2,60})$", re.I)
WHERE = re.compile(r"^(?:где|куда я (?:положил|дел|убрал)\w*)\s+(?:мои\s+|мой\s+|моя\s+|моё\s+|мое\s+)?(?P<x>.{2,40}?)\??$", re.I)
ALL = re.compile(r"^(?:где мои вещи|что где лежит|места вещей)\??$", re.I)
# №146: жалобы и действия — не место вещи («ноутбук висит на загрузке», «поставил лайк на видео», «убрал звук на маке»)
NOT_THING = re.compile(r"^(?:звук|громкост|яркост|лайк|дизлайк|коммент|напоминани|будильник|таймер|приложени|программ|реклам|цен[аыуе]?\b|курс|сайт|страниц|задач|встреч|видео|ролик|музык|песн|отзыв|оценк|подписк|галочк|пароль|обновлени|игр[аыуе]?\b|сообщени|пост\b|статус|фильтр|ставк|акци)", re.I)
NOT_PLACE = re.compile(r"\b(?:загрузк|перезагрузк|обновлени|сервер|сайт|уровн|видео|ролик|ютуб|youtube|завтра|сегодня|послезавтра|вечер|утр[оау]\b|ночь|недел|час(?:а|ов)?\b|минут|мак(?:е|у|а)?\b|макбук|паузе?\b|паузу|карт[уеы]\b|счёт|счет\b|репит|беззвуч|тишин|зависан)", re.I)


def _is_place(m) -> bool:
    return not NOT_THING.match(m.group("x").strip()) and not NOT_PLACE.search(m.group("y"))


def _key(s: str) -> str:
    w = re.sub(r"[^\wё ]", "", s.lower()).strip()
    return " ".join(x[:-1] if len(x) > 4 and x[-1] in "иыаяуюе" else x for x in w.split())


def load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    m = PUT.match(t) or PUT2.match(t)
    if m and not _is_place(m):
        return None  # №146: не вещь/не место — отдаём дальше (навыкам и мозгу), не «Запомнил»
    if m:
        db = load()
        k = _key(m.group("x"))
        old = db.get(k, {})
        hist = ([{"place": old["place"], "ts": old["ts"]}] if old else []) + old.get("history", [])
        db[k] = {"thing": m.group("x").strip(), "place": m.group("y").strip(), "ts": dt.datetime.now().isoformat(timespec="minutes"),
                 "history": hist[:5]}
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding="utf-8")
        return f"Запомнил: {m.group('x').strip()} — {m.group('y').strip()}."
    if ALL.match(t):
        db = load()
        return "\n".join(f"• {v['thing']} — {v['place']} ({v['ts'][:10]})" for v in db.values()) or "Пока ничего не знаю о вещах."
    m = WHERE.match(t)
    if m:
        k = _key(m.group("x"))
        db = load()
        v = db.get(k) or next((x for kk, x in db.items() if k in kk or kk in k), None)
        if not v:
            return None
        prev = f" До этого: {v['history'][0]['place']}." if v.get("history") else ""
        return f"{v['thing'].capitalize()} — {v['place']} (сказали {v['ts'].replace('T', ' ')}).{prev}"
    return None


def selftest() -> bool:
    global FILE
    import tempfile
    old, FILE = FILE, Path(tempfile.mkdtemp()) / "p.json"
    try:
        ok = "Запомнил" in (command("я положил ключи в ящик стола") or "")
        ok &= "ящик" in (command("где мои ключи?") or "")
        ok &= command("где ты живёшь") is None
        return bool(ok)
    finally:
        FILE = old

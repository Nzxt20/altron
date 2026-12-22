"""Списки дел и покупок с памятью (как lists в Jarvis/Mark-LVII).

«добавь молоко и хлеб в список покупок», «что в списке покупок», «купил молоко» / «вычеркни молоко»,
«очисти список покупок», «мои списки», «добавь в дела позвонить маме», «что в делах».
Любое имя списка: «добавь X в список фильмов». Файл memory/lists.json; попадает во «второй мозг».
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "memory" / "lists.json"
ALIAS = {"покуп": "покупки", "магазин": "покупки", "продукт": "покупки", "дел": "дела", "задач": "дела", "todo": "дела"}

ADD = re.compile(r"^(?:добавь|запиши|внеси|закинь)\s+(?P<items>.+?)\s+(?:в|во)\s+(?:мой\s+)?(?:список\s+)?(?P<name>[\wё-]+)$", re.I)
# 21.12 bug-hunt: «добавь в дела позвонить маме», «добавь в список покупок сыр» — было None (обещано в описании)
ADD2 = re.compile(r"^(?:добавь|запиши|внеси|закинь)\s+(?:в|во)\s+(?:мой\s+)?(?:список\s+)?(?P<name>[\wё-]+)\s+(?P<items>.+)$", re.I)
SHOW = re.compile(r"^(?:что|покажи|какие)\s+(?:у меня\s+)?(?:в|во)?\s*(?:списке\s+|список\s+)?(?P<name>[\wё-]+)\??$", re.I)
DONE = re.compile(r"^(?:купил\w*|вычеркни|убери|удали|сделал\w*|готово)\s+(?P<items>.+?)(?:\s+из\s+(?:списка\s+)?(?P<name>[\wё-]+))?$", re.I)
CLEAR = re.compile(r"^(?:очисти|удали|сотри)\s+(?:весь\s+)?список\s+(?P<name>[\wё-]+)$", re.I)
ALL = re.compile(r"^(?:мои|какие|все)\s+(?:у меня\s+)?(?:есть\s+)?списки(?:\s+у меня)?(?:\s+есть)?\??$", re.I)   # 21.12 r3: «какие у меня есть списки»


def _name(w: str) -> str | None:
    w = w.lower()
    for k, v in ALIAS.items():
        if w.startswith(k):
            return v
    return re.sub(r"(ов|ей|ы|и|а)$", "", w) if len(w) >= 4 else None


def load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(db: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding="utf-8")


def _split(s: str) -> list[str]:
    return [x.strip(" .,") for x in re.split(r",|\s+и\s+|;", s) if x.strip(" .,")]


def show(name: str) -> str:
    items = [i for i in load().get(name, []) if not i.get("done")]
    return (f"Список «{name}»:\n" + "\n".join(f"• {i['text']}" for i in items)) if items else f"Список «{name}» пуст."


URGENT = re.compile(r"срочн|сегодня|asap|горит|до вечера|дедлайн|оплат|налог|штраф", re.I)
SOON = re.compile(r"завтра|на неделе|клиент|позвон|ответ", re.I)
PRIO = re.compile(r"^(?:расставь|расставить|отсортируй) приоритет\w*(?:\s+(?:в|для)\s+(?:списке\s+)?(?P<name>[\wё-]+))?$", re.I)
TRELLO = re.compile(r"^(?:синхронизируй|отправь)\s+(?:список\s+)?(?P<name>[\wё-]+)\s+в\s+trello$", re.I)


def prioritize(name: str = "дела") -> str:
    """Автоприоритеты: P1 — срочное/с деньгами/дедлайн, P2 — скоро/люди, P3 — остальное; старое без движения поднимается."""
    db = load()
    items = [i for i in db.get(name, []) if not i.get("done")]
    if not items:
        return f"Список «{name}» пуст."
    now = dt.datetime.now()
    for i in items:
        age = (now - dt.datetime.fromisoformat(i["ts"])).days if i.get("ts") else 0
        i["p"] = 1 if URGENT.search(i["text"]) else 2 if SOON.search(i["text"]) or age >= 7 else 3
    db[name] = sorted(items, key=lambda i: (i["p"], i.get("ts", ""))) + [i for i in db.get(name, []) if i.get("done")]
    save(db)
    return f"Приоритеты «{name}»:\n" + "\n".join(f"P{i['p']} {i['text']}" for i in sorted(items, key=lambda i: i["p"]))


def trello(name: str) -> str:
    """Синхронизация в Trello: config.yaml → trello_key, trello_token, trello_list_id (осталось вставить ключи)."""
    import httpx
    import yaml
    cfg = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}
    key, tok, lst = cfg.get("trello_key"), cfg.get("trello_token"), cfg.get("trello_list_id")
    if not (key and tok and lst):
        return "Для Trello нужны trello_key, trello_token и trello_list_id в config.yaml (trello.com/app-key)."
    db = load()
    n = 0
    for i in db.get(name, []):
        if i.get("done") or i.get("trello"):
            continue
        r = httpx.post("https://api.trello.com/1/cards", params={"key": key, "token": tok, "idList": lst, "name": i["text"]}, timeout=20)
        if r.status_code == 200:
            i["trello"] = r.json().get("id")
            n += 1
    save(db)
    return f"В Trello отправил {n} карточек из «{name}»."


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    m = PRIO.match(t)
    if m:
        return prioritize(_name(m.group("name")) if m.group("name") else "дела")
    m = TRELLO.match(t)
    if m:
        return trello(_name(m.group("name")) or m.group("name"))
    if ALL.match(t):
        db = load()
        rows = [f"{k}: {sum(1 for i in v if not i.get('done'))}" for k, v in db.items()]
        return ("Списки: " + "; ".join(rows)) if rows else "Списков нет. Скажите «добавь молоко в список покупок»."
    m = ADD.match(t)
    if not (m and (_name(m.group("name")) in ALIAS.values() or "список" in t.lower())):
        m = ADD2.match(t) or m
    if m and (_name(m.group("name")) in ALIAS.values() or "список" in t.lower()):
        name = _name(m.group("name"))
        if not name:
            return None
        db = load()
        lst = db.setdefault(name, [])
        new = [x for x in _split(m.group("items")) if x.lower() not in {i["text"].lower() for i in lst if not i.get("done")}]
        lst += [{"text": x, "ts": dt.datetime.now().isoformat(timespec="seconds"), "done": None} for x in new]
        save(db)
        return f"Добавил в «{name}»: {', '.join(new) or 'уже было'}."
    m = CLEAR.match(t)
    if m:
        name = _name(m.group("name"))
        db = load()
        if name not in db:
            return f"Списка «{m.group('name')}» нет."
        db[name] = []
        save(db)
        return f"Список «{name}» очищен."
    m = SHOW.match(t)
    # 22.12 ночь: «Что делаешь?» → «Список „дела“ пуст» (префикс «дел»). Без слова «список» — только настоящие слова
    # списка и явный вопрос о списке («покажи дела», «что у меня в делах»), не «что делаешь» / «какие дела?»
    w = (m.group("name") if m else "").lower()
    if m and "спис" not in t.lower() and not (
            re.fullmatch(r"покупк\w*|дела|делах|задачи|задачах|todo", w)
            and re.search(r"^покажи|у\s+меня|\bв\s+|\bво\s+", t.lower())):
        m = None
    if m and ("спис" in t.lower() or _name(m.group("name")) in ("покупки", "дела")):
        name = _name(m.group("name"))
        if name in load():
            return show(name)
        return f"Список «{name}» пуст." if name in ALIAS.values() else None
    m = DONE.match(t)
    if m:
        db = load()
        names = [_name(m.group("name"))] if m.group("name") else list(db)
        # 21.12 nb #126: без «из списка …» «удали/убери» — не про списки (напоминания, звук, файлы),
        # а остальное («купил/вычеркни/сделал») — только почти целый пункт, не 5 букв
        loose = bool(m.group("name"))
        if not loose and re.match(r"^(?:удали|убери)\b", t.strip(), re.I):
            return None
        st = lambda s: {w[:5] for w in re.findall(r"[\wё]{3,}", s.lower())}  # noqa: E731
        hit = []
        for x in _split(m.group("items")):
            for n in names:
                for i in db.get(n, []):
                    xs, its = st(x), st(i["text"])
                    ok = (x.lower()[:5] in i["text"].lower()) if loose else (
                        bool(xs) and xs <= its and len(xs) >= 0.7 * len(its))
                    if not i.get("done") and ok:
                        i["done"] = dt.datetime.now().isoformat(timespec="seconds")
                        hit.append(i["text"])
                        break
        if not hit:
            return None
        save(db)
        return f"Вычеркнул: {', '.join(hit)}."
    return None


def selftest() -> bool:
    global FILE
    import tempfile
    old, FILE = FILE, Path(tempfile.mkdtemp()) / "l.json"
    try:
        ok = "молоко" in (command("добавь молоко и хлеб в список покупок") or "")
        ok &= "хлеб" in (command("что в списке покупок") or "")
        ok &= "молоко" in (command("купил молоко") or "")
        ok &= "молоко" not in show("покупки") and "покупки" in (command("мои списки") or "")
        ok &= command("купил машину") is None and command("что в мире") is None and command("добавь соль в суп") is None
        return bool(ok)
    finally:
        FILE = old


if __name__ == "__main__":
    print("selftest:", selftest())

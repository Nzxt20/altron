"""Сюжеты и персонажи (для историй, сценариев роликов, книг): трекинг, сцены и матрица отношений.

«история Крепость: персонаж Айдар — молодой лучник» / «история Крепость: сцена 3 — Айдар спасает Лейлу у ворот»
«история Крепость: Айдар и Лейла — друзья» (отношение)  → memory/stories/<история>.json
«персонажи истории Крепость», «сцены истории Крепость», «матрица отношений Крепость», «что знаем про Айдара в истории Крепость».
Имена в сценах связываются с персонажами автоматически (кто в каких сценах).
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "memory" / "stories"
ADD = re.compile(r"^(?:история|сюжет)\s+(?P<s>[^:]{2,40}):\s*(?P<rest>.+)$", re.I | re.S)
CHARS = re.compile(r"^персонажи (?:истории|сюжета)\s+(?P<s>.+?)\??$", re.I)
SCENES = re.compile(r"^сцены (?:истории|сюжета)\s+(?P<s>.+?)\??$", re.I)
MATRIX = re.compile(r"^матрица отношений\s+(?P<s>.+?)\??$", re.I)
WHO = re.compile(r"^что знаем про\s+(?P<c>\S+?)\s+в (?:истории|сюжете)\s+(?P<s>.+?)\??$", re.I)


def _p(s: str) -> Path:
    return DIR / (re.sub(r"[^\wё-]+", "-", s.lower()).strip("-")[:40] + ".json")


def load(s: str) -> dict:
    try:
        return json.loads(_p(s).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"name": s.strip(), "chars": {}, "scenes": [], "rel": {}}


def save(st: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    _p(st["name"]).write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _k(name: str) -> str:
    w = name.lower()
    return w[:-1] if len(w) > 4 and w[-1] in "уюаяеыи" else w


def _find(st: dict, name: str) -> str | None:
    k = _k(name)
    return next((c for c in st["chars"] if _k(c) == k or c.lower().startswith(k)), None)


def add(s: str, rest: str) -> str:
    st = load(s)
    m = re.match(r"персонаж\s+(?P<n>[\wё-]+)\s*[—–-]\s*(?P<d>.+)", rest, re.I)
    if m:
        st["chars"].setdefault(m.group("n"), {"desc": [], "scenes": []})["desc"].append(m.group("d").strip())
        save(st)
        return f"Персонаж {m.group('n')} записан в «{st['name']}»."
    m = re.match(r"сцена\s*(?P<i>\d+)?\s*[—–:-]\s*(?P<d>.+)", rest, re.I | re.S)
    if m:
        i = int(m.group("i") or len(st["scenes"]) + 1)
        names = [c for c in st["chars"] if re.search(re.escape(_k(c)), m.group("d").lower())]
        st["scenes"] = [x for x in st["scenes"] if x["i"] != i] + [{"i": i, "text": m.group("d").strip(), "who": names}]
        st["scenes"].sort(key=lambda x: x["i"])
        for c in names:
            if i not in st["chars"][c]["scenes"]:
                st["chars"][c]["scenes"].append(i)
        for a in names:   # кто вместе в сцене — связь «встречались»
            for b in names:
                if a < b:
                    st["rel"].setdefault(f"{a}|{b}", "в одной сцене")
        save(st)
        return f"Сцена {i} записана" + (f", в ней: {', '.join(names)}." if names else ".")
    m = re.match(r"(?P<a>[\wё-]+)\s+и\s+(?P<b>[\wё-]+)\s*[—–-]\s*(?P<r>.+)", rest, re.I)
    if m:
        a = _find(st, m.group("a")) or m.group("a")
        b = _find(st, m.group("b")) or m.group("b")
        for x in (a, b):
            st["chars"].setdefault(x, {"desc": [], "scenes": []})
        st["rel"]["|".join(sorted([a, b]))] = m.group("r").strip()
        save(st)
        return f"Отношение {a} — {b}: {m.group('r').strip()}."
    st.setdefault("notes", []).append({"text": rest.strip(), "ts": dt.datetime.now().isoformat(timespec="seconds")})
    save(st)
    return f"Заметку к «{st['name']}» записал."


def matrix(s: str) -> str:
    st = load(s)
    cs = list(st["chars"])
    if len(cs) < 2:
        return "Мало персонажей для матрицы."
    rows = ["| | " + " | ".join(cs) + " |", "|" + "---|" * (len(cs) + 1)]
    for a in cs:
        rows.append(f"| {a} | " + " | ".join("—" if a == b else st["rel"].get("|".join(sorted([a, b])), "") for b in cs) + " |")
    return "\n".join(rows)


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    m = CHARS.match(t)
    if m:
        st = load(m.group("s"))
        return "\n".join(f"• {c}: {'; '.join(v['desc'])} (сцены {v['scenes']})" for c, v in st["chars"].items()) or "Персонажей нет."
    m = SCENES.match(t)
    if m:
        st = load(m.group("s"))
        return "\n".join(f"{x['i']}. {x['text']}" for x in st["scenes"]) or "Сцен нет."
    m = MATRIX.match(t)
    if m:
        return matrix(m.group("s"))
    m = WHO.match(t)
    if m:
        st = load(m.group("s"))
        c = _find(st, m.group("c"))
        if not c:
            return "Такого персонажа нет."
        rel = [f"{k.replace('|', ' — ')}: {v}" for k, v in st["rel"].items() if c in k.split("|")]
        sc = [x["text"][:100] for x in st["scenes"] if c in x["who"]]
        return f"{c}: {'; '.join(st['chars'][c]['desc'])}\nОтношения: {'; '.join(rel) or '—'}\nСцены: {' | '.join(sc) or '—'}"
    m = ADD.match(t)
    if m:
        return add(m.group("s"), m.group("rest"))
    return None


def selftest() -> bool:
    global DIR
    import tempfile
    old, DIR = DIR, Path(tempfile.mkdtemp())
    try:
        command("история Крепость: персонаж Айдар — молодой лучник")
        command("история Крепость: персонаж Лейла — дочь хана")
        ok = "Айдар" in (command("история Крепость: сцена 1 — Айдар спасает Лейлу у ворот") or "")
        command("история Крепость: Айдар и Лейла — друзья")
        ok &= "друзья" in matrix("Крепость") and "лучник" in (command("что знаем про Айдара в истории Крепость") or "")
        return bool(ok)
    finally:
        DIR = old

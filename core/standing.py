"""Постоянные намерения (проспективная память, как standing-intents в OpenClaw).

«Напомни, когда я упомяну Ахмада: вернуть ему 100$» → запись в memory/standing.json.
Когда хозяин потом скажет фразу со словом «Ахмад», мозг получает подсказку и сам напоминает в ответе.
По умолчанию срабатывает один раз; «каждый раз» / «всегда» — постоянно.
Команды: «мои намерения» — список; «убери намерение 2» / «убери намерение про Ахмада».
Без мозга и без сети — только слова.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "memory" / "standing.json"

_WHEN = (r"(?:когда|если|как только)\s+(?:я\s+|мы\s+|кто-?то\s+|ты\s+)?(?:снова\s+)?"
         r"(?:упомян\w*|скаж\w*|заговор\w*|вспомн\w*|напиш\w*|спрош\w*|будем говорить|речь зайд\w*|зайд\w* речь)"
         r"\s+(?:о|об|обо|про|насч[её]т|слово|имя)?\s*")
NEW_A = re.compile(r"^(?:напомни|напоминай|скажи|подскажи)(?:\s+мне)?,?\s+" + _WHEN +
                   r"(?P<x>[^,:—–-]{2,60}?)\s*[,:—–-]+\s*(?:напомни\s+|скажи\s+)?(?:мне\s+)?(?:что\s+|чтобы\s+|про\s+|о\s+)?(?P<y>.{2,300})$", re.I)
NEW_B = re.compile(r"^" + _WHEN + r"(?P<x>[^,:—–-]{2,60}?)\s*[,:—–-]+\s*(?:то\s+)?(?:напомни|напоминай|скажи|подскажи)"
                   r"(?:\s+мне)?\s+(?:что\s+|чтобы\s+|про\s+|о\s+)?(?P<y>.{2,300})$", re.I)
LIST = re.compile(r"^(мои|какие|покажи|список)\s+(у меня\s+)?(постоянн\w+\s+)?(намерени\w*|напоминани\w* по слов\w*)\??$", re.I)
DROP = re.compile(r"^(убери|удали|отмени|забудь)\s+намерение\s+(?:про\s+|о\s+|№\s*)?(?P<x>.+)$", re.I)
ALWAYS = re.compile(r"\b(каждый раз|всегда|постоянно)\b", re.I)


def _stem(w: str) -> str:
    w = w.lower().replace("ё", "е")
    for suf in ("ами", "ями", "ого", "его", "ому", "ему", "ой", "ей", "ом", "ем", "ам", "ям", "ах", "ях",
                "ов", "ев", "ы", "и", "а", "я", "у", "ю", "е", "о"):
        if len(w) - len(suf) >= 3 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def stems(text: str) -> list[str]:
    stop = {"мне", "меня", "его", "она", "они", "про", "что", "это", "мой", "моя", "мои"}
    return [_stem(w) for w in re.findall(r"[\w-]{3,}", text.lower(), flags=re.U) if w not in stop][:4]


def load() -> list[dict]:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save(rows: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


def add(trigger: str, note: str, always: bool = False) -> dict:
    rows = load()
    row = {"id": max([r.get("id", 0) for r in rows] + [0]) + 1, "trigger": trigger.strip(), "stems": stems(trigger),
           "note": note.strip(), "always": always, "created": dt.datetime.now().isoformat(timespec="seconds"),
           "fired": [], "active": True}
    rows.append(row)
    save(rows)
    return row


def active() -> list[dict]:
    return [r for r in load() if r.get("active")]


def match(text: str, fire: bool = True) -> list[dict]:
    """Какие намерения сработали на эту реплику хозяина. Однократные после срабатывания выключаются."""
    words = [_stem(w) for w in re.findall(r"[\w-]{3,}", text.lower(), flags=re.U)]
    if not words:
        return []
    rows, hit = load(), []
    for r in rows:
        if not r.get("active") or not r.get("stems"):
            continue
        if all(any(w.startswith(s) or s.startswith(w) and len(w) >= 4 for w in words) for s in r["stems"]):
            hit.append(r)
            if fire:
                r["fired"] = (r.get("fired", []) + [int(time.time())])[-20:]
                if not r.get("always"):
                    r["active"] = False
    if hit and fire:
        save(rows)
    return hit


def prompt_note(text: str) -> str:
    hit = match(text)
    if not hit:
        return ""
    return ("Хозяин раньше просил напомнить, когда речь зайдёт об этом. Обязательно напомни в начале ответа:\n" +
            "\n".join(f"- когда упомянет «{r['trigger']}»: {r['note']}" for r in hit))


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    m = NEW_A.match(t) or NEW_B.match(t)
    if m:
        x, y = m.group("x").strip(" «»\"'"), m.group("y").strip()
        if not stems(x):
            return None
        r = add(x, ALWAYS.sub("", y).strip(" ,.") or y, bool(ALWAYS.search(t)))
        return (f"Понял. Когда упомянете «{r['trigger']}», напомню: {r['note']}." +
                (" Буду напоминать каждый раз." if r["always"] else " Один раз."))
    if LIST.match(t):
        rows = active()
        if not rows:
            return "Постоянных намерений нет. Пример: «напомни, когда я упомяну Ахмада: вернуть ему долг»."
        return "Постоянные намерения:\n" + "\n".join(
            f"{r['id']}. когда «{r['trigger']}» → {r['note']}{' (каждый раз)' if r.get('always') else ''}" for r in rows)
    m = DROP.match(t)
    if m:
        x = m.group("x").strip()
        rows = load()
        hit = [r for r in rows if r.get("active") and (x.isdigit() and r["id"] == int(x) or
                                                        not x.isdigit() and set(stems(x)) & set(r.get("stems", [])))]
        for r in hit:
            r["active"] = False
        save(rows)
        return f"Убрал: {', '.join(r['trigger'] for r in hit)}." if hit else "Такого намерения нет."
    return None


def selftest() -> bool:
    global FILE
    import tempfile
    old = FILE
    FILE = Path(tempfile.mkdtemp()) / "s.json"
    try:
        ok = bool(command("напомни, когда я упомяну Ахмада: вернуть ему 100 долларов"))
        ok &= bool(command("когда скажу про налоги, напомни что срок 15 декабря"))
        ok &= "Ахмад" in (command("мои намерения") or "")
        ok &= bool(prompt_note("вчера видел Ахмада в городе")) and not prompt_note("вчера видел Ахмада")
        ok &= bool(match("какие налоги платить", fire=False)) and not match("как погода", fire=False)
        ok &= command("как дела") is None and command("напомни завтра в 10 позвонить") is None
        return ok
    finally:
        FILE = old


if __name__ == "__main__":
    print("selftest:", selftest())

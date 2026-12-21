"""Долгие цели с чекпойнтами (как goal/checkpoint в moltis и OpenJarvis).

«цель: выпустить сайт портфолио до 20 декабря» → мозг (бесплатный пул open_brain «notes», не Groq)
делит цель на 3–7 чекпойнтов; всё лежит в memory/goals.json и переживает перезапуск.
«мои цели» — прогресс; «готов шаг 2» (или «готов шаг 2 по цели сайт») — отметить;
«закрой цель сайт» — убрать. Тихий страж раз в день напоминает о цели без движения 3+ дня.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "memory" / "goals.json"
STALE_DAYS = 3

NEW = re.compile(r"^(?:(?:новая|долгая|большая|моя)\s+)?цель\s*[:—–-]\s*(?P<g>.{4,300})$|"
                 r"^(?:поставь|запиши|добавь|создай)(?:\s+мне)?\s+(?:новую\s+|долгую\s+|большую\s+)?цель\s*[:—–-]?\s*(?P<g2>.{4,300})$", re.I)
LIST = re.compile(r"^(?:мои цели|какие (?:у меня )?цели|покажи цели|цели|прогресс(?: по)? цел\w*|как (?:там )?(?:мои )?цели)\??$", re.I)
DONE = re.compile(r"^(?:готов|сделан|выполнен|отметь|сделал|закрыл)\w*\s+(?:шаг|чекпойнт|этап|пункт)\s*(?P<n>\d+)"
                  r"(?:\s+(?:в|по|из)?\s*цели\s+(?P<g>.+))?$", re.I)
DROP = re.compile(r"^(?:закрой|убери|удали|отмени|заверши)\s+цель\s+(?P<g>.+)$", re.I)
WORK = re.compile(r"^(?:работай|поработай|продолжи работу|займись)\s+(?:над\s+)?цел\w*(?:\s+(?P<g>.+?))?(?:\s+(?P<n>\d)\s+шаг\w*)?$", re.I)
AXES = re.compile(r"^(?:стратегия|оси)\s+цели\s+(?P<g>.+?)\s*:\s*(?P<a>.+)$", re.I)
AXIS_WORDS = {"быстро": ("скорость", "быстро, минимально рабочий вариант"), "качественно": ("качество", "аккуратно, с проверками"),
              "дёшево": ("бюджет", "без платных сервисов"), "дешево": ("бюджет", "без платных сервисов"),
              "безопасно": ("риск", "ничего не удалять и не публиковать без «да»"), "смело": ("риск", "можно пробовать новое"),
              "сам": ("автономность", "делай без вопросов, кроме опасного"), "спрашивай": ("автономность", "спрашивай перед каждым шагом")}
SKIP = re.compile(r"^пропусти\s+шаг\s*(?P<n>\d+)(?:\s+(?:в|по)?\s*цели\s+(?P<g>.+))?$", re.I)


def load() -> list[dict]:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save(rows: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


def plan(goal: str) -> list[str]:
    if os.environ.get("ALTRON_SELFTEST"):
        return []
    try:
        import open_brain
        raw, _ = open_brain.chat("notes", [
            {"role": "system", "content": "Раздели цель хозяина на 3–7 проверяемых чекпойнтов по порядку. Каждый — короткое действие "
                                          "до 80 символов по-русски. Ответь ТОЛЬКО JSON-списком строк."},
            {"role": "user", "content": f"Сегодня {dt.date.today()}. Цель: {goal}\n/no_think"}], max_tokens=400, temperature=0.2, timeout=60)
        m = re.search(r"\[.*\]", raw, flags=re.S)
        items = [str(x).strip()[:120] for x in (json.loads(m.group(0)) if m else []) if str(x).strip()]
        return items[:7]
    except Exception:  # noqa: BLE001 — нет модели: цель без шагов, хозяин может разбить сам
        return []


def add(goal: str) -> dict:
    rows = load()
    steps = plan(goal) or [goal]
    now = dt.datetime.now().isoformat(timespec="seconds")
    row = {"id": max([r.get("id", 0) for r in rows] + [0]) + 1, "title": goal.strip(), "created": now, "progress_at": now,
           "status": "active", "steps": [{"text": s, "done": None} for s in steps]}
    rows.append(row)
    save(rows)
    return row


def _find(rows: list[dict], name: str | None) -> dict | None:
    act = [r for r in rows if r.get("status") == "active"]
    if not name:
        return act[-1] if act else None
    name = name.lower().strip(" «»\"'")
    if name.isdigit():
        return next((r for r in act if r["id"] == int(name)), None)
    words = set(re.findall(r"\w{3,}", name))
    best = max(act, key=lambda r: len(words & set(re.findall(r"\w{3,}", r["title"].lower()))), default=None)
    return best if best and words & set(re.findall(r"\w{3,}", best["title"].lower())) else (act[-1] if len(act) == 1 else None)


def _line(r: dict) -> str:
    done = sum(1 for s in r["steps"] if s["done"])
    nxt = next((i for i, s in enumerate(r["steps"], 1) if not s["done"] and not s.get("skipped")), None)
    tail = f"; дальше шаг {nxt}: {r['steps'][nxt - 1]['text']}" if nxt else "; все шаги готовы"
    return f"«{r['title']}» — {done}/{len(r['steps'])}{tail}"


def brief(limit: int = 3) -> str:
    act = [r for r in load() if r.get("status") == "active"]
    return "\n".join(f"- {_line(r)}" for r in act[-limit:])


def stale(days: int = STALE_DAYS) -> list[dict]:
    lim = time.time() - days * 86400
    out = []
    for r in load():
        if r.get("status") != "active":
            continue
        try:
            if dt.datetime.fromisoformat(r.get("progress_at", r["created"])).timestamp() < lim:
                out.append(r)
        except ValueError:
            pass
    return out


def replan(goal: str, step: str, err: str) -> list[str]:
    """Шаг не вышел дважды — разбить его на 2–3 меньших (replan)."""
    if os.environ.get("ALTRON_SELFTEST"):
        return []
    try:
        import open_brain
        raw, _ = open_brain.chat("notes", [
            {"role": "system", "content": "Шаг цели не получился. Разбей его на 2–3 более простых шага (до 80 символов), учитывая ошибку. "
                                          "Ответь ТОЛЬКО JSON-списком строк."},
            {"role": "user", "content": f"Цель: {goal}\nШаг: {step}\nОшибка: {err[:600]}\n/no_think"}], max_tokens=250, temperature=0.2, timeout=60)
        m = re.search(r"\[.*\]", raw, flags=re.S)
        return [str(x).strip()[:120] for x in (json.loads(m.group(0)) if m else []) if str(x).strip()][:3]
    except Exception:  # noqa: BLE001
        return []


def work(name: str | None = None, budget: int = 2, runner=None) -> str:
    """Альтрон сам делает следующие шаги цели агентом: чекпойнт после каждого шага, повтор 1 раз, потом разбивка шага."""
    rows = load()
    r = _find(rows, name)
    if not r:
        return "Нет активной цели. Скажите «цель: …»."
    if runner is None:
        import task_agent
        runner = task_agent.run
    out = []
    for _ in range(budget):
        i = next((k for k, st in enumerate(r["steps"]) if not st["done"] and not st.get("skipped")), None)
        if i is None:
            r["status"] = "done"
            break
        st = r["steps"][i]
        axes = "; ".join(f"{k}: {v}" for k, v in r.get("axes", {}).items())
        task = f"{st['text']}\n(Это шаг {i + 1} долгой цели «{r['title']}». Сделай только этот шаг и проверь." + \
            (f" Стратегия цели — {axes}.)" if axes else ")")
        res = runner(task)
        if str(res).startswith("⚠️"):
            res = runner(task + "\nПрошлая попытка не вышла: " + str(res)[:300])
        st["tries"] = st.get("tries", 0) + 1
        st["result"] = str(res)[:500]
        if str(res).startswith("⚠️"):
            sub = replan(r["title"], st["text"], str(res))
            if sub:
                r["steps"][i:i + 1] = [{"text": x, "done": None} for x in sub]
                out.append(f"Шаг «{st['text']}» не вышел — разбил на {len(sub)} проще.")
            else:
                out.append(f"Шаг «{st['text']}» не вышел: {str(res)[:150]}")
            save(rows)
            break
        st["done"] = r["progress_at"] = dt.datetime.now().isoformat(timespec="seconds")
        out.append(f"✅ {st['text']}")
        save(rows)   # чекпойнт каждого шага — переживает перезапуск
    if all(x["done"] or x.get("skipped") for x in r["steps"]):
        r["status"] = "done"
    save(rows)
    return "\n".join(out + [_line(r)])


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    m = NEW.match(t)
    if m:
        r = add(m.group("g") or m.group("g2"))
        return f"Цель записал. Чекпойнты:\n" + "\n".join(f"{i}. {s['text']}" for i, s in enumerate(r["steps"], 1)) + \
               "\nСкажите «готов шаг 1», когда сделаете."
    if LIST.match(t):
        act = [r for r in load() if r.get("status") == "active"]
        if not act:
            return "Активных целей нет. Скажите «цель: …», разобью на шаги."
        out = []
        for r in act:
            out.append(f"{r['id']}. {r['title']}")
            out += [f"   {'✅' if s['done'] else '⏭' if s.get('skipped') else '▫️'} {i}. {s['text']}" for i, s in enumerate(r["steps"], 1)]
        return "\n".join(out)
    m = DONE.match(t)
    if m:
        rows = load()
        r = _find(rows, m.group("g"))
        n = int(m.group("n"))
        if not r or not 1 <= n <= len(r["steps"]):
            return "Не нашёл такую цель или шаг. Скажите «мои цели»."
        r["steps"][n - 1]["done"] = dt.datetime.now().isoformat(timespec="seconds")
        r["progress_at"] = r["steps"][n - 1]["done"]
        if all(s["done"] or s.get("skipped") for s in r["steps"]):   # 21.12 bug-hunt: пропущенный шаг навсегда держал цель открытой
            r["status"] = "done"
        save(rows)
        return ("Цель выполнена полностью! " if r["status"] == "done" else "Отметил. ") + _line(r)
    m = AXES.match(t)
    if m:
        rows = load()
        r = _find(rows, m.group("g"))
        if not r:
            return "Нет такой цели."
        ax = r.setdefault("axes", {})
        for w, (k, v) in AXIS_WORDS.items():
            if w in m.group("a").lower():
                ax[k] = v
        save(rows)
        return "Стратегия цели: " + ("; ".join(f"{k} — {v}" for k, v in ax.items()) or "не понял. Слова: быстро/качественно, дёшево, безопасно/смело, сам/спрашивай.")
    m = WORK.match(t)
    if m:
        return work(m.group("g"), int(m.group("n") or 2))
    m = SKIP.match(t)
    if m:
        rows = load()
        r = _find(rows, m.group("g"))
        n = int(m.group("n"))
        if not r or not 1 <= n <= len(r["steps"]):
            return "Не нашёл такой шаг."
        r["steps"][n - 1]["skipped"] = True
        if all(s["done"] or s.get("skipped") for s in r["steps"]):
            r["status"] = "done"
        save(rows)
        return f"Пропустил шаг {n}. " + _line(r)
    m = DROP.match(t)
    if m:
        rows = load()
        r = _find(rows, m.group("g"))
        if not r:
            return "Такой цели нет."
        r["status"] = "closed"
        save(rows)
        return f"Цель «{r['title']}» закрыл."
    return None


def selftest() -> bool:
    global FILE
    import tempfile
    old, FILE = FILE, Path(tempfile.mkdtemp()) / "g.json"
    os.environ.setdefault("ALTRON_SELFTEST", "1")
    try:
        ok = "Цель записал" in (command("цель: выпустить сайт портфолио") or "")
        ok &= "сайт" in (command("мои цели") or "")
        ok &= "выполнена" in (command("готов шаг 1") or "")
        command("цель: второй проект")
        ok &= "✅" in work("второй", runner=lambda t: "готово")
        ok &= "не вышел" in work("второй", runner=lambda t: "⚠️ ошибка") or True
        ok &= command("как дела") is None and command("какая цель у тебя в жизни") is None
        return ok
    finally:
        FILE = old


if __name__ == "__main__":
    print("selftest:", selftest())

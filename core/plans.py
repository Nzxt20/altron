"""Цели с подцелями, проекты-канбан, ночная работа, планы изучения, коуч (круг 2).

Отдельный файл: core/goals.py (чекпойнты) занят другим модулем и не тронут.
Данные: memory/goals_plan.json, projects.json, night_queue.json, night_report.md, learning.json, reflection.jsonl.
Для сердцебиения: due_nudges() (раз в неделю по цели), run_night(budget_tasks=3) (только 01:00–07:00).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEMDIR: Path | None = None          # selftest подменяет
STATE_TTL = 15 * 60
COLS = ["идея", "план", "делаю", "проверка", "готово"]
REFL_Q = ["Что сегодня получилось лучше всего?", "Что не получилось или отняло силы?",
          "Что сделаете завтра первым делом?"]
WORDS = [("English", "resilient", "стойкий", "She is resilient after every failure."),
         ("English", "to postpone", "откладывать", "We had to postpone the meeting."),
         ("O'zbek", "rahmat", "спасибо", "Yordamingiz uchun rahmat."),
         ("O'zbek", "yaxshi", "хорошо", "Bugun ob-havo yaxshi."),
         ("English", "deadline", "крайний срок", "The deadline is on Friday."),
         ("O'zbek", "marhamat", "пожалуйста", "Marhamat, kiring.")]


# ---------- общее ----------
def _mem() -> Path:
    if MEMDIR:
        return MEMDIR
    try:
        import altron as A
        return Path(A.MEM)
    except Exception:  # noqa: BLE001
        return ROOT / "memory"


def _load(name: str, default):
    try:
        return json.loads((_mem() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(name: str, data) -> None:
    p = _mem() / name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _log(kind: str, **kw) -> None:
    if os.environ.get("ALTRON_SELFTEST"):
        return
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _llm(system: str, user: str, max_tokens: int = 900, chain: str = "notes") -> str | None:
    try:
        import open_brain
        text, _m = open_brain.chat(chain, [{"role": "system", "content": system},
                                           {"role": "user", "content": user}], max_tokens=max_tokens)
        return (text or "").strip() or None
    except Exception:  # noqa: BLE001
        return None


def _json(text: str | None):
    if not text:
        return None
    try:
        import llm_pool
        return llm_pool.parse_json(text)
    except Exception:  # noqa: BLE001
        m = re.search(r"[\[{].*[\]}]", text, re.S)
        try:
            return json.loads(m.group(0)) if m else None
        except ValueError:
            return None


def _short(t: str, n: int = 160) -> str:
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[: n - 1] + "…"


def _alive(state: dict, key: str) -> dict | None:
    s = state.get(key)
    if isinstance(s, dict) and time.time() - s.get("ts", 0) < STATE_TTL:
        return s
    state.pop(key, None)
    return None


def _due(tail: str) -> tuple[str, float | None]:
    """«… к 20 декабря» → (цель, срок-ts)."""
    m = re.search(r"\s+(?:к|до)\s+(.+)$", tail, re.I)
    if not m:
        return tail.strip(), None
    try:
        import when
        r = when.parse("к " + m.group(1).lower())
    except Exception:  # noqa: BLE001
        r = None
    if not r:
        return tail.strip(), None
    return tail[: m.start()].strip(), r[0]


def _dstr(ts: float | None) -> str:
    return dt.datetime.fromtimestamp(ts).strftime("%d.%m") if ts else ""


# ---------- 474 цели ----------
def _goals() -> list[dict]:
    return _load("goals_plan.json", [])


def _find(gs: list[dict], n: int) -> dict | None:
    return next((g for g in gs if g["id"] == n), None)


def _breakdown(title: str, due: float | None) -> list[dict]:
    when = f" Срок: {_dstr(due)}." if due else ""
    out = _json(_llm("Ты помощник по планированию. Раздели цель на 3–6 подцелей. Для каждой — измеримый критерий готовности. "
                     'Ответь только JSON: {"subgoals":[{"text":"...","done":"критерий"}]}', f"Цель: {title}.{when}"))
    items = out.get("subgoals") if isinstance(out, dict) else out
    subs = []
    if isinstance(items, list):
        for i, it in enumerate(items[:7], 1):
            if isinstance(it, dict) and it.get("text"):
                subs.append({"id": f"{i}", "text": _short(it["text"], 120), "criteria": _short(it.get("done", ""), 120),
                             "done": False})
    if not subs:
        subs = [{"id": "1", "text": "Уточнить, что именно считается результатом", "criteria": "записан результат в одну фразу", "done": False},
                {"id": "2", "text": "Сделать первый шаг", "criteria": "есть первый видимый результат", "done": False},
                {"id": "3", "text": "Довести и проверить", "criteria": "результат проверен", "done": False}]
    return subs


def _goal_text(g: dict, full: bool = False) -> str:
    done = sum(s["done"] for s in g["subs"])
    head = f"{g['id']}. {g['title']} — {done} из {len(g['subs'])}" + (f", срок {_dstr(g['due'])}" if g.get("due") else "")
    if not full:
        return head
    lines = [head]
    for s in g["subs"]:
        lines.append(f"  {g['id']}.{s['id']} {'[x]' if s['done'] else '[ ]'} {s['text']}" + (f" (готово, когда: {s['criteria']})" if s["criteria"] else ""))
    return "\n".join(lines)


def due_nudges() -> list[str]:
    """Раз в 7 дней на цель: короткое напоминание для heartbeat. Возвращает список фраз."""
    gs, out, now = _goals(), [], time.time()
    for g in gs:
        if g.get("closed") or all(s["done"] for s in g["subs"]):
            continue
        if now - g.get("nudged", g.get("created", now)) >= 7 * 86400:
            nxt = next(s for s in g["subs"] if not s["done"])
            out.append(f"Цель «{g['title']}»: следующий шаг — {nxt['text']}. Как продвигается?")
            g["nudged"] = now
    if out:
        _save("goals_plan.json", gs)
    return out


def _goals_cmd(low: str, text: str, state: dict) -> str | None:
    w = _alive(state, "g2_wait")
    if w:
        if re.match(r"^(отмена|не надо|потом|хватит)\b", low):
            state.pop("g2_wait", None)
            return "Хорошо, потом."
    # 21.12 nb #70: ждём отчёт 3 минуты, и команды/вопросы («открой сафари», «напомни…», «какая погода») — не отчёт
    if w and (time.time() - w.get("ts", 0) > 180 or "?" in text or re.match(
            r"^(альтрон\w*|открой|закрой|включи|выключи|запусти|останови|напомни|поставь|покажи|найди|сделай|скажи|"
            r"расскажи|позвони|напиши|отправь|удали|отмени|добавь|переведи|прочитай|посчитай|какая|какой|какие|"
            r"каков\w*|сколько|когда|где|кто|что|почему|зачем|как|давай|громче|тише|стоп)\b", low)
            or re.search(r"\b(напомни|погод\w*|открой|включи)\b", low)):
        state.pop("g2_wait", None)
        w = None
    if w:
        gs = _goals()
        g = _find(gs, w["goal"])
        state.pop("g2_wait", None)
        if g:
            g.setdefault("log", []).append({"at": time.time(), "text": _short(text, 300)})
            g["nudged"] = time.time()
            _save("goals_plan.json", gs)
            return "Записал прогресс."
    m = re.match(r"^(?:поставь|добавь|создай|запиши)\s+(?:мне\s+)?цель\s+с\s+(?:подцелями|критериями)\s*[:—–-]?\s*(.{4,300})$", text.strip(), re.I)
    if m:
        title, due = _due(m.group(1))
        gs = _goals()
        gid = max([g["id"] for g in gs], default=0) + 1
        g = {"id": gid, "title": title, "due": due, "created": time.time(), "nudged": time.time(),
             "subs": _breakdown(title, due), "log": []}
        gs.append(g)
        _save("goals_plan.json", gs)
        _log("goal2_add", id=gid)
        return f"Цель {gid} поставлена. Подцели:\n" + _goal_text(g, True)
    if re.match(r"^(?:цели с подцелями|подробные цели|подцели)\??$", low):
        gs = [g for g in _goals() if not g.get("closed")]
        return "\n".join(_goal_text(g, True) for g in gs) if gs else "Целей пока нет. Скажите: поставь цель с подцелями: …"
    m = re.match(r"^как\s+продвигается\s+цель\s+(\d+)", low)
    if m:
        g = _find(_goals(), int(m.group(1)))
        if not g:
            return "Такой цели нет."
        state["g2_wait"] = {"goal": g["id"], "ts": time.time()}
        return _goal_text(g, True) + "\nЧто продвинулось? Скажите, я запишу."
    m = re.match(r"^отметь\s+подцель\s+(\d+)\.(\d+)(?:\s+(?:как\s+)?(?:сделанн\w+|выполненн\w+|готов\w*))?", low)
    if m:
        gs = _goals()
        g = _find(gs, int(m.group(1)))
        s = next((x for x in (g or {}).get("subs", []) if x["id"] == m.group(2)), None)
        if not s:
            return "Такой подцели нет."
        s["done"] = True
        g["nudged"] = time.time()
        _save("goals_plan.json", gs)
        left = sum(not x["done"] for x in g["subs"])
        return f"Подцель {m.group(1)}.{m.group(2)} готова." + (" Цель выполнена!" if not left else f" Осталось {left}.")
    m = re.match(r"^(?:удали|убери)\s+цель\s+с\s+подцелями\s+(\d+)", low)
    if m:
        gs = _goals()
        n = int(m.group(1))
        if not _find(gs, n):
            return "Такой цели нет."
        _save("goals_plan.json", [g for g in gs if g["id"] != n])
        return f"Цель {n} удалена."
    return None


# ---------- 566/493 проекты ----------
def _projs() -> dict:
    return _load("kanban.json", {"next": 1, "items": {}})


def _pkey(p: dict, name: str) -> str | None:
    n = name.strip().lower().strip("«»\"' ")
    return next((k for k in p["items"] if k.lower() == n), None) or next((k for k in p["items"] if n and n in k.lower()), None)


def _blocked(proj: dict, t: dict) -> list[int]:
    by = {x["id"]: x for x in proj["tasks"]}
    return [d for d in t.get("deps", []) if d in by and by[d]["col"] != "готово"]


def board_text(name: str) -> str:
    p = _projs()
    k = _pkey(p, name)
    if not k:
        return "Такого проекта нет."
    proj = p["items"][k]
    lines = [f"Проект «{k}»:"]
    for c in COLS:
        ts = [t for t in proj["tasks"] if t["col"] == c]
        lines.append(f"{c.capitalize()} ({len(ts)}): " + ("; ".join(f"{t['id']}) {t['text']}" + (" [блок]" if _blocked(proj, t) else "") for t in ts) or "—"))
    return "\n".join(lines)


def _col(word: str) -> str | None:
    w = word.lower().strip(" .")
    return next((c for c in COLS if c.startswith(w[:4]) or w.startswith(c[:4])), None)


def _proj_cmd(low: str, text: str) -> str | None:
    t = text.strip()
    m = re.match(r"^(?:новый|создай)\s+проект\s*[:—–-]?\s*(.{2,80})$", t, re.I)
    if m:
        p, name = _projs(), m.group(1).strip(" .«»\"")
        if _pkey(p, name) and _pkey(p, name).lower() == name.lower():
            return "Такой проект уже есть."
        p["items"][name] = {"created": time.time(), "tasks": []}
        _save("kanban.json", p)
        return f"Проект «{name}» создан. Этапы: " + " → ".join(COLS) + "."
    m = re.match(r"^добавь\s+в\s+проект\s+(.+?)\s+задачу[:\s]+(.+)$", t, re.I)
    if m:
        p = _projs()
        k = _pkey(p, m.group(1))
        if not k:
            return "Такого проекта нет."
        body, deps = m.group(2).strip(), []
        d = re.search(r"\s+(?:после|зависит от)\s+задач\w*\s+([\d\s,и]+)$", body, re.I)
        if d:
            deps = [int(x) for x in re.findall(r"\d+", d.group(1))]
            body = body[: d.start()].strip()
        tid = p["next"]
        p["next"] += 1
        p["items"][k]["tasks"].append({"id": tid, "text": body, "col": "идея", "deps": deps})
        _save("kanban.json", p)
        return f"Задача {tid} добавлена в «{k}», колонка «идея»" + (f", ждёт задачи {', '.join(map(str, deps))}" if deps else "") + "."
    m = re.match(r"^(?:покажи\s+)?доск[ау]\s+проекта\s+(.+)$", t, re.I)
    if m:
        return board_text(m.group(1))
    m = re.match(r"^перенеси\s+задачу\s+(\d+)\s+в\s+(\S+)", low)
    if m:
        col, p = _col(m.group(2)), _projs()
        if not col:
            return "Колонки: " + ", ".join(COLS) + "."
        for k, proj in p["items"].items():
            tk = next((x for x in proj["tasks"] if x["id"] == int(m.group(1))), None)
            if tk:
                if col in ("делаю", "проверка", "готово") and _blocked(proj, tk):
                    return "Задача заблокирована: сначала задачи " + ", ".join(map(str, _blocked(proj, tk))) + "."
                tk["col"] = col
                _save("kanban.json", p)
                return f"Задача {tk['id']} теперь в «{col}»."
        return "Такой задачи нет."
    if re.match(r"^что\s+заблокирован\w*\??$", low):
        out = []
        for k, proj in _projs()["items"].items():
            for tk in proj["tasks"]:
                b = _blocked(proj, tk)
                if tk["col"] != "готово" and b:
                    out.append(f"{k}: задача {tk['id']} «{tk['text']}» ждёт {', '.join(map(str, b))}")
        return "\n".join(out) or "Ничего не заблокировано."
    return None


# ---------- 527 ночная работа ----------
def _night_cmd(low: str, text: str) -> str | None:
    m = re.match(r"^ночью\s+(?:поработай|поработать|сделай)\s+над[:\s]+(.{3,400})$", text.strip(), re.I)
    if m:
        q = _load("night_queue.json", [])
        q.append({"id": max([x["id"] for x in q], default=0) + 1, "text": m.group(1).strip(), "added": time.time(), "status": "ждёт"})
        _save("night_queue.json", q)
        return f"Поставил в ночную очередь (в очереди: {sum(x['status'] == 'ждёт' for x in q)}). Отчёт будет утром."
    if re.match(r"^что\s+(?:ты\s+)?(?:сделал|успел)\s+ночью\??$", low):
        try:
            rep = (_mem() / "night_report.md").read_text(encoding="utf-8").strip()
        except OSError:
            return "Ночью ничего не делал."
        return _short(rep, 900) if rep else "Ночью ничего не делал."
    return None


_NIGHT = threading.Lock()
_NIGHT_FAIL = re.compile(r"\b(не\s+вышло|не\s+получилось|не\s+удалось|не\s+смог\w*|не\s+могу|не\s+выполн\w*|не\s+сделал\w*|"
                         r"ошибк\w*|отказ\w*|остановил\w*|нет\s+доступа|недоступ\w*|прервал\w*)", re.I)


def _run_night(now: dt.datetime, runner, budget_tasks: int = 3) -> str:
    if not 1 <= now.hour < 7:
        return ""
    if not _NIGHT.acquire(blocking=False):
        return ""   # уже работает (тики heartbeat идут чаще, чем длится задача)
    try:
        return _run_night_locked(now, runner, budget_tasks)
    finally:
        _NIGHT.release()


def _run_night_locked(now: dt.datetime, runner, budget_tasks: int = 3) -> str:
    q = _load("night_queue.json", [])
    for x in q:   # 21.12 nb#55: процесс умер посреди задачи — «в работе» старше 2 ч снова ждёт
        if x.get("status") == "в работе" and time.time() - float(x.get("started") or 0) > 7200:
            x["status"] = "ждёт"
    todo = [x for x in q if x["status"] == "ждёт"][:budget_tasks]
    if not todo:
        return ""
    for x in todo:
        x["status"], x["started"] = "в работе", time.time()
    _save("night_queue.json", q)
    lines = [f"# Ночная работа {now:%d.%m.%Y}"]
    for x in todo:
        try:
            res = runner(x["text"])
            # 21.12 nb#55: «не вышло»/отказ агента — не «сделано» (утром был ложный отчёт)
            x["status"] = "ошибка" if not (res or "").strip() or _NIGHT_FAIL.search((res or "")[:300]) else "сделано"
        except Exception as e:  # noqa: BLE001
            res, x["status"] = f"ошибка: {e}", "ошибка"
        lines.append(f"\n## {x['text']}\nСтатус: {x['status']}\n{_short(res, 1500)}")
    _save("night_queue.json", q)
    p = _mem() / "night_report.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    try:   # 21.12 nb#55: следующие тройки той же ночи дописываются, а не затирают отчёт
        old = p.read_text(encoding="utf-8").rstrip()
    except OSError:
        old = ""
    body = old + "\n" + "\n".join(lines[1:]) if old.startswith(lines[0]) else "\n".join(lines)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(p)
    ok = sum(x["status"] == "сделано" for x in todo)
    return f"Ночью сделано задач: {ok}." + (f" Не вышло: {len(todo) - ok}." if ok < len(todo) else "")


def run_night(budget_tasks: int = 3) -> str:
    """Вызывать из heartbeat (каждый тик) или из tasks_sched «каждую ночь в 2:00». Сама проверяет 01–07 и selftest."""
    if os.environ.get("ALTRON_SELFTEST"):
        return ""
    import agent_kit
    import task_agent

    def bg_run(text: str) -> str:   # ночью хозяина нет: опасный шаг — отказ модели, без вопроса «да»
        agent_kit.set_background(True)
        try:
            return task_agent.run(text)
        finally:
            agent_kit.set_background(False)
    return _run_night(dt.datetime.now(), bg_run, budget_tasks)


# ---------- 535 план изучения ----------
LANGS = re.compile(r"(английск|русск|турецк|корейск|китайск|немецк|французск|арабск|испанск|итальянск|японск|узбекск|персидск)", re.I)
LEVEL_RX = re.compile(r"\b(с нуля|нулев\w+|нович\w+|начинающ\w+|[abc][12]|средн\w+|продвинут\w+|свободн\w+)\b", re.I)


def _level_name(s: str) -> str | None:
    m = LEVEL_RX.search(s.lower())
    if not m:
        return None
    w = m.group(1)
    if w[0] in "abc" and len(w) == 2:
        return w.upper()
    return "A0 (с нуля)" if w.startswith(("с нуля", "нулев", "нович", "начина")) else "B1 (средний)" if w.startswith("средн") else "C1 (продвинутый)"


def _learn_plan(topic: str, n: int, level: str | None) -> str:
    lv = f" Уровень ученика: {level}." if level else " Для новичка."
    out = _json(_llm(f"Составь план изучения темы на {n} недель под уровень ученика.{lv} По неделям, в каждой неделе 5–7 коротких дневных шагов "
                     'с практикой речи. Ответь только JSON: {"weeks":[{"goal":"...","days":["...","..."]}]}', f"Тема: {topic}", 1800))
    weeks = out.get("weeks") if isinstance(out, dict) else None
    if not isinstance(weeks, list) or not weeks:
        weeks = [{"goal": f"Неделя {i + 1}: {topic} ({level or 'основы'})", "days": ["Слова дня (10 шт.)", "Слушать 10 минут", "Говорить вслух 5 минут",
                 "Записать 5 фраз", "Повторить и проверить себя"]} for i in range(n)]
    _save("learning.json", {"topic": topic, "level": level, "weeks": weeks[:n], "start": dt.date.today().isoformat()})
    return f"План «{topic}» ({level or 'уровень не указан'}) на {__import__('ru_plural').pl(len(weeks[:n]), 'неделю', 'недели', 'недель')} сохранён. Спросите: что учить сегодня."


def _lang_cmd(low: str, text: str, state: dict) -> str | None:
    """749: изучение языка спрашивает уровень (с нуля, A1-C1), потом строит план."""
    st = state.get("learn_level")
    if isinstance(st, dict) and time.time() - st["ts"] < 30 * 60:
        lv = _level_name(low) or ("A0 (с нуля)" if re.match(r"^(ноль|ничего|не знаю|совсем ничего)", low) else None)
        if lv:
            state.pop("learn_level", None)
            return _learn_plan(st["topic"], st["n"], lv)
        state.pop("learn_level", None)
    m = re.match(r"^составь\s+план\s+изучения\s+(.+?)\s+на\s+(\d+)\s+недел\w*(.*)$", text.strip(), re.I)
    if m and LANGS.search(m.group(1)):
        topic, n = m.group(1).strip(), max(1, min(int(m.group(2)), 26))
        lv = _level_name(m.group(3)) or _level_name(topic)
        if lv:
            return _learn_plan(topic, n, lv)
        state["learn_level"] = {"ts": time.time(), "topic": topic, "n": n}
        return "Какой у вас сейчас уровень: с нуля, A1, A2, B1, B2 или C1?"
    return None


def _learn_cmd(low: str, text: str) -> str | None:
    m = re.match(r"^составь\s+план\s+изучения\s+(.+?)\s+на\s+(\d+)\s+недел\w*$", text.strip(), re.I)
    if m:
        topic, n = m.group(1).strip(), max(1, min(int(m.group(2)), 26))
        out = _json(_llm(f"Составь план изучения темы на {n} недель для новичка. По неделям, в каждой неделе 5–7 коротких дневных шагов. "
                         'Ответь только JSON: {"weeks":[{"goal":"...","days":["...","..."]}]}', f"Тема: {topic}", 1800))
        weeks = out.get("weeks") if isinstance(out, dict) else None
        if not isinstance(weeks, list) or not weeks:
            weeks = [{"goal": f"Неделя {i + 1}: основы {topic}" if i == 0 else f"Неделя {i + 1}: практика {topic}",
                      "days": ["Прочитать вводную статью", "Посмотреть короткое видео", "Записать 5 главных мыслей",
                               "Сделать маленькое упражнение", "Повторить и проверить себя"]} for i in range(n)]
        plan = {"topic": topic, "weeks": weeks[:n], "start": dt.date.today().isoformat()}
        _save("learning.json", plan)
        return f"План «{topic}» на {__import__('ru_plural').pl(len(plan['weeks']), 'неделю', 'недели', 'недель')} сохранён. Спросите: что учить сегодня."
    if re.match(r"^что\s+(?:мне\s+)?учить\s+сегодня\??$", low):
        plan = _load("learning.json", None)
        if not plan:
            return "Плана пока нет. Скажите: составь план изучения … на 4 недели."
        d = (dt.date.today() - dt.date.fromisoformat(plan["start"])).days
        if d < 0 or d // 7 >= len(plan["weeks"]):
            return "План закончился. Можно составить новый."
        wk = plan["weeks"][d // 7]
        days = wk.get("days") or ["Повторить пройденное"]
        return f"Тема «{plan['topic']}», неделя {d // 7 + 1}: {wk.get('goal', '')}. Сегодня: {days[(d % 7) % len(days)]}."
    m = re.match(r"^объясни\s+(?:мне\s+)?как\s+новичку[:\s]+(.+)$", text.strip(), re.I)
    if m:
        r = _llm("Объясни тему простыми словами для новичка, 4–6 коротких предложений, с одним бытовым примером.", m.group(1), 500)
        return r or "Мозг сейчас занят, спросите чуть позже."
    return None


# ---------- 210 коуч ----------
def _coach_state(low: str, text: str, state: dict) -> str | None:
    r = _alive(state, "g2_refl")
    if r:
        if re.match(r"^(хватит|отмена|стоп)\b", low):
            state.pop("g2_refl", None)
            return "Хорошо, закончили."
        r["ans"].append(text.strip())
        if len(r["ans"]) < len(REFL_Q):
            r["ts"] = time.time()
            return REFL_Q[len(r["ans"])]
        state.pop("g2_refl", None)
        p = _mem() / "reflection.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"date": dt.date.today().isoformat(), "q": REFL_Q, "a": r["ans"]}, ensure_ascii=False) + "\n")
        return "Записал. Хорошего вечера."
    ro = _alive(state, "g2_role")
    if ro:
        if re.match(r"^(хватит|стоп|закончили|конец)\b", low):
            state.pop("g2_role", None)
            return "Закончили тренировку. Молодец."
        ro["hist"].append({"role": "user", "content": text.strip()})
        ro["ts"] = time.time()
        sysm = (f"Ты играешь роль в диалоге-тренировке. Ситуация: {ro['sit']}. Отвечай в роли, 1–2 коротких фразы, "
                "на языке собеседника. Если он сделал заметную ошибку — в конце добавь «Подсказка:» и исправление по-русски.")
        try:
            import open_brain
            msgs = [{"role": "system", "content": sysm}] + ro["hist"][-10:]
            ans = open_brain.chat("story", msgs, max_tokens=250)[0].strip()
        except Exception:  # noqa: BLE001
            ans = ""
        if not ans:
            return "Мозг занят, повторите."
        ro["hist"].append({"role": "assistant", "content": ans})
        return ans
    return None


def _coach_cmd(low: str, text: str, state: dict) -> str | None:
    if re.match(r"^вечерн\w+\s+рефлекси\w*", low):
        state["g2_refl"] = {"ans": [], "ts": time.time()}
        return "Три вопроса. " + REFL_Q[0]
    if re.match(r"^слово\s+дня\??$", low):
        out = _json(_llm('Дай одно полезное слово дня: английское или узбекское. Только JSON: {"lang":"","word":"","ru":"","example":""}', "Слово дня", 200))
        if isinstance(out, dict) and out.get("word"):
            return f"{out.get('lang', '')}: {out['word']} — {out.get('ru', '')}. Пример: {out.get('example', '')}"
        lang, w, ru, ex = WORDS[dt.date.today().toordinal() % len(WORDS)]
        return f"{lang}: {w} — {ru}. Пример: {ex}"
    m = re.match(r"^тренируем\s+разговор[:\s]+(.{3,200})$", text.strip(), re.I)
    if m:
        state["g2_role"] = {"sit": m.group(1).strip(), "hist": [], "ts": time.time()}
        return "Начинаем. Говорите, я в роли собеседника. Скажите «хватит», чтобы закончить."
    return None


# ---------- вход ----------
def command(text: str, state: dict) -> str | None:
    t = (text or "").strip()
    if not t:
        return None
    low = t.lower().replace("ё", "е")
    for fn in (lambda: _coach_state(low, t, state), lambda: _lang_cmd(low, t, state), lambda: _goals_cmd(low, t, state), lambda: _proj_cmd(low, t),
               lambda: _night_cmd(low, t), lambda: _learn_cmd(low, t), lambda: _coach_cmd(low, t, state)):
        r = fn()
        if r is not None:
            return r
    return None


def selftest() -> bool:
    import tempfile
    global MEMDIR, _llm
    os.environ["ALTRON_SELFTEST"] = "1"
    old_m, old_l = MEMDIR, _llm
    MEMDIR = Path(tempfile.mkdtemp())
    _llm = lambda system, user, max_tokens=900, chain="notes": (  # noqa: E731
        '{"subgoals":[{"text":"шаг А","done":"критерий А"},{"text":"шаг Б","done":"критерий Б"}]}' if "подцел" in system
        else '{"weeks":[{"goal":"основы","days":["д1","д2"]}]}' if "план изучения" in system.lower() else "объяснение")
    try:
        st: dict = {}
        ok = True

        def chk(c, why=""):
            nonlocal ok
            if not c:
                ok = False
                print("FAIL", why)
        chk(command("привет, как дела", st) is None, "foreign")
        r = command("поставь цель с подцелями: выучить английский к 20 декабря", st)
        chk(r and "шаг А" in r and "1.1" in r, "goal add")
        chk("0 из 2" in command("цели с подцелями", st), "goal list")
        chk("Что продвинулось" in command("как продвигается цель 1", st), "progress ask")
        chk(command("прочитал главу", st) == "Записал прогресс.", "progress rec")
        chk("Осталось 1" in command("отметь подцель 1.1 сделанной", st), "subgoal")
        g = _goals()
        g[0]["nudged"] = time.time() - 8 * 86400
        _save("goals_plan.json", g)
        chk(len(due_nudges()) == 1 and not due_nudges(), "nudge")
        chk(command("удали цель с подцелями 1", st) == "Цель 1 удалена.", "goal del")
        chk("создан" in command("новый проект Сайт", st), "proj new")
        command("добавь в проект Сайт задачу дизайн", st)
        chk("ждёт задачи 1" in (command("добавь в проект Сайт задачу вёрстка после задачи 1", st) or ""), "deps")
        chk("заблокирована" in command("перенеси задачу 2 в делаю", st), "block move")
        chk("задача 2" in command("что заблокировано", st), "blocked")
        chk("в «готово»" in command("перенеси задачу 1 в готово", st), "move")
        chk("Делаю (0)" in board_text("сайт") and "Готово (1)" in board_text("сайт"), "board")
        chk("очередь" in command("ночью поработай над: разобрать папку загрузки", st), "night add")
        chk(_run_night(dt.datetime(2026, 1, 1, 12), lambda x: "x") == "", "night day")
        chk(_run_night(dt.datetime(2026, 1, 1, 2), lambda x: "готово: " + x).startswith("Ночью сделано"), "night run")
        chk("разобрать" in command("что сделал ночью", st), "night report")
        chk(run_night() == "", "night selftest guard")
        chk("сохранён" in command("составь план изучения Python на 2 недели", st), "plan")
        chk("основы" in command("что учить сегодня", st), "today")
        chk(command("объясни как новичку блокчейн", st) == "объяснение", "explain")
        chk("уровень" in command("составь план изучения английского на 4 недели", st), "lang ask")
        chk("B1" in command("b1", st) and _load("learning.json", {}).get("level") == "B1", "lang level")
        chk("A2" in command("составь план изучения турецкого на 2 недели уровень a2", st), "lang inline")
        chk("Три вопроса" in command("вечерняя рефлексия", st), "refl")
        command("a", st)
        command("b", st)
        chk(command("c", st) == "Записал. Хорошего вечера." and (MEMDIR / "reflection.jsonl").exists(), "refl save")
        chk("—" in command("слово дня", st), "word")
        chk("Начинаем" in command("тренируем разговор: заказ в кафе", st), "role")
        chk("Закончили" in command("хватит", st), "role end")
        return ok
    finally:
        MEMDIR, _llm = old_m, old_l

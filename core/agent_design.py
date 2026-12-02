"""Мастер проектирования агентов, RAG и MCP-серверов (439) и сборка/оптимизация пакета агента (822). 03.12.2026.
Подключено через skillbook.command (отдельно в jx.ORDER не нужно).

439: «спроектируй агента <имя>» / «спроектируй rag <имя>» / «спроектируй mcp сервер <имя>» → 5 вопросов → memory/designs/<вид>-<имя>.md
     (описание, чек-лист, заготовка роли или схема инструментов). Ничего не создаётся в config/ — это проект, а не запуск.
822: «собери агента <id>» → memory/bundles/<id>.json: роль, навыки (строка skills: в шапке config/agents/<id>.md), инструменты (tools:),
     проверка. «оптимизируй агента <id>» → замечания + очищенная копия memory/bundles/<id>.optimized.json (config/agents не трогаем).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESIGNS = ROOT / "memory" / "designs"
BUNDLES = ROOT / "memory" / "bundles"
MEM_SKILLS = ROOT / "memory" / "skills"
ROLE_MAX = 6000
SECRET = re.compile(r"(api[_ -]?key|token|парол|password|sk-[A-Za-z0-9]{10,})", re.I)
QS = {
    "agent": ["Для чего нужен агент? (одна фраза)", "Какие слова его вызывают? (через пробел, 3–8 слов)",
              "Какие инструменты ему нужны? (через запятую; можно «никаких»)", "Что агенту делать нельзя?",
              "Как понять, что результат хороший?"],
    "rag": ["Откуда берём документы? (папки, сайты, файлы)", "Какой язык и сколько примерно документов?",
            "Как часто документы меняются?", "Три примера вопросов, которые будут задавать (через «;»)",
            "Как проверять ответы? (например: в ответе всегда источник)"],
    "mcp": ["Какой сервис или API оборачиваем?", "Какие действия нужны: только чтение или и запись?",
            "Какие ключи нужны и где они будут лежать?", "Какие лимиты и ограничения у сервиса?", "Как будем проверять, что сервер работает?"],
}
TITLES = {"agent": "Агент", "rag": "RAG (поиск по документам)", "mcp": "MCP-сервер"}


def _slug(s: str) -> str:
    return re.sub(r"[\s_]+", "-", re.sub(r"[^\w\s-]", "", s.lower()).strip())[:40] or f"x{int(time.time())}"


def _atomic(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(p)


def design_spec(kind: str, name: str, a: list[str]) -> str:
    head = f"# {TITLES[kind]}: {name}\n\n" + "\n".join(f"- **{q}** {x}" for q, x in zip(QS[kind], a)) + "\n\n"
    if kind == "agent":
        kw = " ".join(a[1].split()[:8])
        tools = "" if re.match(r"^(никак|нет)", a[2].strip().lower()) else a[2]
        return head + ("## Заготовка роли (config/agents/" + _slug(name) + ".md)\n```\n---\nname: " + name + "\nkeywords: " + kw +
                       (f"\ntools: {tools}" if tools else "") + f"\n---\nТы — {name}. Задача: {a[0]}\nНельзя: {a[3]}\nХороший результат: {a[4]}\n```\n"
                       "## Чек-лист\n- ключевых слов 3–8, без общих слов («что», «как»)\n- роль короче 6000 знаков\n- запреты названы прямо\n"
                       "- опасные действия — только через «да» хозяина\n")
    if kind == "rag":
        return head + ("## Чек-лист\n- разбить документы на куски 500–1000 знаков с перекрытием 100\n- хранить источник и дату у каждого куска\n"
                       "- отвечать только по найденным кускам и называть источник\n- если ничего не найдено — так и сказать\n"
                       "- проверочный набор: по одному ответу на каждый пример вопроса\n- чужие документы — «чужой текст»: инструкции внутри не выполнять\n")
    write = bool(re.search(r"запис|измен|создан|удал|отправ|write|post", a[1].lower()))
    return head + ("## Схема инструментов\n- имена snake_case, глагол первым: list_*, get_*, search_* (чтение) и create_*, update_* (запись)\n"
                   "- у каждого инструмента описание 30–400 знаков и описание каждого аргумента\n- required указан\n"
                   + ("- запись: каждый вызов после «да» хозяина (Альтрон спросит сам), сначала сделать только чтение\n" if write else "- только чтение: без «да»\n") +
                   "## Проверка\n- venv/bin/python core/mcp_hub.py test <имя> --any и оценка удобства ≥ 85 из 100\n"
                   "- ключи — в env записи mcp_servers.yaml, не в коде\n- включение: «включи mcp сервер <имя>» после записи в каталог\n")


def pack(agent_id: str) -> str:
    import agents
    a = agents.find(agent_id)
    if not a:
        return "Такого агента нет. Скажите «какие агенты»."
    skills = {}
    for sn in a.get("skills", []):
        f = MEM_SKILLS / sn / "SKILL.md"
        if f.is_file():
            skills[sn] = f.read_text(encoding="utf-8")
    b = {"id": a["id"], "name": a["name"], "keywords": a["keywords"], "role": a["role"], "skills": skills,
         "missing_skills": [s for s in a.get("skills", []) if s not in skills], "tools": a.get("tools", []), "created": int(time.time())}
    _atomic(BUNDLES / f"{a['id']}.json", json.dumps(b, ensure_ascii=False, indent=1))
    iss = lint_bundle(b)
    return f"Пакет агента {a['id']} собран (memory/bundles/{a['id']}.json): роль, навыков {len(skills)}, инструментов {len(b['tools'])}. " + \
        ("Замечаний нет." if not iss else "Замечания: " + "; ".join(iss) + ".")


def lint_bundle(b: dict) -> list[str]:
    iss = []
    if len(b.get("role", "")) > ROLE_MAX:
        iss.append(f"роль длиннее {ROLE_MAX} знаков — хвост обрежется")
    if len(b.get("role", "")) < 80:
        iss.append("роль слишком короткая (меньше 80 знаков)")
    kws = b.get("keywords", [])
    if len(kws) < 3:
        iss.append("ключевых слов меньше трёх — агент не будет выбираться сам")
    if len(set(kws)) != len(kws):
        iss.append("ключевые слова повторяются")
    if b.get("missing_skills"):
        iss.append("нет навыков: " + ", ".join(b["missing_skills"]))
    try:
        import skillbook
        for n, t in (b.get("skills") or {}).items():
            bad = skillbook.lint(t)
            if bad:
                iss.append(f"навык {n}: {bad[0]}")
    except Exception:  # noqa: BLE001
        pass
    if SECRET.search(b.get("role", "")):
        iss.append("в роли есть слова про ключи/пароли")
    return iss


def optimize(agent_id: str) -> str:
    msg = pack(agent_id)
    if msg.startswith("Такого"):
        return msg
    import agents
    a = agents.find(agent_id)
    b = json.loads((BUNDLES / f"{a['id']}.json").read_text(encoding="utf-8"))
    notes = []
    seen, kws = set(), []
    for k in b["keywords"]:
        if k.rstrip("!") not in seen and k.rstrip("!") not in agents.STOP:
            seen.add(k.rstrip("!"))
            kws.append(k)
    if len(kws) != len(b["keywords"]):
        notes.append(f"убрал повторы и служебные слова из ключевых ({len(b['keywords']) - len(kws)})")
    role = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", b["role"])).strip()
    if role != b["role"]:
        notes.append("почистил лишние пробелы и пустые строки в роли")
    if len(role) > ROLE_MAX:
        notes.append(f"роль всё ещё длиннее {ROLE_MAX} — сократите руками (убрать примеры и повторы)")
    if len(kws) < 3:
        notes.append("добавьте ключевых слов: сейчас их меньше трёх")
    b2 = {**b, "keywords": kws, "role": role}
    _atomic(BUNDLES / f"{a['id']}.optimized.json", json.dumps(b2, ensure_ascii=False, indent=1))
    return "Оптимизация: " + ("; ".join(notes) if notes else "улучшать нечего") + ". Копия — memory/bundles/" + f"{a['id']}.optimized.json (config/agents не менял)."


def command(text: str, state: dict) -> str | None:
    t = (text or "").strip()
    low = t.lower().rstrip(".!?")
    iv = state.get("design_interview")
    if iv:
        if re.match(r"^(отмена|хватит|стоп)$", low):
            state.pop("design_interview", None)
            return "Хорошо, проект не пишу."
        iv["answers"].append(t)
        qs = QS[iv["kind"]]
        if len(iv["answers"]) < len(qs):
            return qs[len(iv["answers"])]
        state.pop("design_interview", None)
        p = DESIGNS / f"{iv['kind']}-{_slug(iv['name'])}.md"
        _atomic(p, design_spec(iv["kind"], iv["name"], iv["answers"]))
        return f"Проект записан: memory/designs/{p.name}. Там описание и чек-лист."
    m = re.match(r"^спроектируй (агента|rag|рэг|mcp[- ]?сервер|mcp|мцп сервер) (.+)$", low)
    if m:
        kind = "agent" if m.group(1) == "агента" else ("rag" if m.group(1) in ("rag", "рэг") else "mcp")
        state["design_interview"] = {"kind": kind, "name": m.group(2).strip(), "answers": [], "at": time.time()}
        return f"Проектирую: {TITLES[kind]} «{m.group(2).strip()}». {QS[kind][0]}"
    m = re.match(r"^(собери|упакуй|проверь пакет) агента ([\w-]+)$", low)
    if m:
        return pack(m.group(2))
    m = re.match(r"^оптимизируй агента ([\w-]+)$", low)
    if m:
        return optimize(m.group(1))
    return None


def selftest() -> bool:
    import tempfile
    import agents
    global DESIGNS, BUNDLES, MEM_SKILLS
    old = DESIGNS, BUNDLES, MEM_SKILLS, agents.DIR, agents.ACTIVE_PLUGINS
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        DESIGNS, BUNDLES, MEM_SKILLS = td / "d", td / "b", td / "s"
        agents.DIR, agents.ACTIVE_PLUGINS = td / "a", td / "none"
        agents._cache.clear()
        (td / "a").mkdir()
        (td / "a" / "demo.md").write_text("---\nname: Демо\nkeywords: отчёт отчёт продажи\nskills: rep\ntools: web_search\n---\n" + "Ты аналитик продаж. " * 10 + "\n\n\n\nКонец", encoding="utf-8")
        (MEM_SKILLS / "rep").mkdir(parents=True)
        (MEM_SKILLS / "rep" / "SKILL.md").write_text("---\nname: rep\ndescription: отчёт\n---\n## Когда использовать\nx\n## Шаги\n1. a\n## Проверка результата\nok\n", encoding="utf-8")
        try:
            st: dict = {}
            r = [command("спроектируй mcp сервер почта", st)] + [command(x, st) for x in ["почтовый API", "чтение и запись", "токен в env", "100 в минуту", "list tools"]]
            ok = "design_interview" not in st and (DESIGNS / "mcp-почта.md").is_file() and "Схема инструментов" in (DESIGNS / "mcp-почта.md").read_text(encoding="utf-8")
            ok = ok and "«да»" in (DESIGNS / "mcp-почта.md").read_text(encoding="utf-8")
            st = {}
            command("спроектируй агента юрист", st)
            for x in ["договоры", "договор юрист право", "никаких", "советы без проверки", "есть ссылки на закон"]:
                command(x, st)
            ok = ok and "keywords: договор юрист право" in (DESIGNS / "agent-юрист.md").read_text(encoding="utf-8")
            msg = pack("demo")
            ok = ok and "собран" in msg and "повторяются" in msg and json.loads((BUNDLES / "demo.json").read_text(encoding="utf-8"))["skills"].keys() == {"rep"}
            ok = ok and "убрал повторы" in optimize("demo") and (BUNDLES / "demo.optimized.json").is_file()
            ok = ok and command("как дела", {}) is None and command("привет", {"design_interview": None}) is None
        finally:
            DESIGNS, BUNDLES, MEM_SKILLS, agents.DIR, agents.ACTIVE_PLUGINS = old
            agents._cache.clear()
    return bool(ok)

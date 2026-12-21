"""Уборка памяти о хозяине (как mem0 «update/delete» и уровни доверия в OpenJarvis memory/store.py).

Раз в сутки ночью (supervisor, 04:40) или по команде «наведи порядок в памяти»:
  • сливает дубли, при противоречии оставляет более новое, выкидывает разовое;
  • убирает факты с инъекциями и секретами (brain.safe_fact);
  • копия до уборки — cache/facts-backup-<дата>.jsonl; подозрительный ответ модели — ничего не меняем.
Мозг — бесплатный пул open_brain «notes», не Groq.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

ASK = re.compile(r"(наведи|навести|сделай)\s+порядок\s+в\s+памят|почисти\s+(свою\s+)?память|убери\s+дубли\s+в\s+памят", re.I)
PROMPT = ("Ниже пронумерованные факты о хозяине (дата в скобках). Найди только проблемные: "
          "дубли и почти одинаковые → слей в один факт; противоречия (числа, планы, предпочтения поменялись) → оставь более новый; "
          "разовое и временное (одна просьба, настроение на минуту, тест) → удали. Всё остальное НЕ упоминай — оно останется как есть. "
          "Ответь ТОЛЬКО JSON: {\"drop\": [номера на удаление], \"merge\": [{\"ids\": [номера], \"text\": \"слитый факт до 200 символов\"}]}. "
          "Не выдумывай ничего сверх фактов. Если проблем нет — {\"drop\": [], \"merge\": []}.")


def tidy(dry: bool = False, jobs: bool = True) -> str:
    import brain
    import open_brain
    if jobs and not dry:
        nightly()
    items = brain.facts()   # только действующие; истёкшие (история) сохраняются ниже как есть
    dead = [f for f in brain.facts(all=True) if not brain.alive(f)]
    if len(items) < 10:
        return f"В памяти {len(items)} фактов — убирать нечего."
    clean = [f for f in items if brain.safe_fact(f["text"])]
    body = "\n".join(f"{i}. {f['text']} ({f.get('ts', '')[:10]})" for i, f in enumerate(clean))
    try:
        raw, model = open_brain.chat("notes", [{"role": "system", "content": PROMPT},
                                               {"role": "user", "content": body[:30000] + "\n/no_think"}],
                                     max_tokens=3000, temperature=0.1, timeout=180)
    except Exception as e:  # noqa: BLE001
        return f"Мозг занят, уборку памяти отложил: {str(e)[:120]}"
    m = re.search(r"\{.*\}", raw, flags=re.S)
    try:
        plan = json.loads(m.group(0)) if m else {}
    except ValueError:
        plan = {}
    if not isinstance(plan, dict):
        plan = {}
    n = len(clean)
    drop = {int(i) for i in plan.get("drop", []) if str(i).isdigit() and int(i) < n}
    merges = [(sorted({int(i) for i in g.get("ids", []) if str(i).isdigit() and int(i) < n}), str(g.get("text", "")).strip())
              for g in plan.get("merge", []) if isinstance(g, dict)]
    merges = [(ids, t) for ids, t in merges if len(ids) >= 2 and 6 <= len(t) <= 240 and brain.safe_fact(t)]
    gone = drop | {i for ids, _ in merges for i in ids}
    if len(gone) > n * 0.5:
        return f"Модель ({model}) хотела убрать {len(gone)} из {n} фактов — слишком много, ничего не менял."
    now = dt.datetime.now().isoformat(timespec="seconds")

    def merged(ids: list[int], t: str) -> dict:
        # 21.12 nb#7: слитый факт наследует источник (pin > «хозяин сказал»), срок годности и теги — не выпадает из ядра
        grp = [clean[i] for i in ids]
        src = next((s for s in ("pin", "хозяин сказал") if any(g.get("source") == s for g in grp)), "tidy")
        r = {"text": t, "source": src, "ts": now, "by": "tidy"}
        if all(g.get("until") for g in grp):
            r["until"] = max(str(g["until"]) for g in grp)
        tags = [x for g in grp for x in (g.get("tags") or [])]
        if tags:
            r["tags"] = list(dict.fromkeys(tags))[:3]
        return r
    new = [clean[i]["text"] for i in range(n) if i not in gone] + [t for _, t in merges]
    if dry:
        return (f"Было {len(items)}, станет {len(new)} ({model}). Удалить: "
                + "; ".join(clean[i]["text"][:60] for i in sorted(drop)[:8])
                + " | Слить: " + "; ".join(t[:60] for _, t in merges[:8]))
    # 21.12 nb#6: мозг думал до 3 мин — применяем план к СВЕЖЕМУ файлу под замком (факты, записанные за это время, остаются)
    unsafe = {f["text"] for f in items if not brain.safe_fact(f["text"])}
    gone_t = {clean[i]["text"] for i in gone} | unsafe
    first = {clean[ids[0]]["text"]: merged(ids, t) for ids, t in merges}
    in_grp = {clean[i]["text"]: clean[ids[0]]["text"] for ids, _ in merges for i in ids}
    stamp = dt.datetime.now().strftime("%F-%H%M")
    with brain.facts_lock():
        cur = brain._load_all()
        rows, done = [], set()
        for f in cur:
            t = f.get("text")
            if t not in gone_t:
                rows.append(f)
                continue
            k = in_grp.get(t)
            if k is not None and k not in done:   # слитый факт — на место первого живого из группы
                done.add(k)
                rows.append(first[k])
        if brain.FACTS.exists():
            shutil.copy2(brain.FACTS, ROOT / "cache" / f"facts-backup-{stamp}.jsonl")
        tmp = brain.FACTS.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        tmp.replace(brain.FACTS)
    # поисковая память (docs kind='fact'): убрать ушедшие, добавить новые
    keep = {r["text"] for r in rows}
    con = brain._db()
    with con:
        for i, t in con.execute("SELECT id, text FROM docs WHERE kind='fact'").fetchall():
            if t not in keep and not any(t in k or k in t for k in keep):
                con.execute("DELETE FROM docs WHERE id=?", (i,))
    con.close()
    for r in rows:
        if r.get("by") == "tidy":
            brain.add("fact", "tidy", "факт о хозяине", r["text"])
    return f"Навёл порядок в памяти: было {len(items)} фактов, стало {len(rows)}. Копия: cache/facts-backup-{stamp}.jsonl"


DAYS = ROOT / "cache" / "day_summaries"


def day_summary(day: str) -> str:
    """Итог одного дня разговоров (эпизодическая память, структура Letta). Кэш в cache/day_summaries."""
    f = DAYS / f"{day}.txt"
    if f.exists():
        return f.read_text(encoding="utf-8")
    p = ROOT / "memory" / "dialogs" / f"{day}.md"
    if not p.exists():
        return ""
    import open_brain
    txt = p.read_text(encoding="utf-8")
    if len(txt) < 300:
        return ""
    raw, _ = open_brain.chat("notes", [
        {"role": "system", "content": "Итог дня разговоров хозяина с помощником, по-русски, коротко по разделам:\n"
                                      "Темы: …\nРешили/сделали: …\nДословно важное (имена, файлы, числа): …\nНе доделано / следующий шаг: …"},
        {"role": "user", "content": txt[-14000:] + "\n/no_think"}], max_tokens=500, temperature=0.1, timeout=120)
    raw = (raw or "").strip()
    if raw:
        DAYS.mkdir(parents=True, exist_ok=True)
        f.write_text(raw, encoding="utf-8")
        import brain
        brain.add("episode", day, f"итог дня {day}", raw)
    return raw


def nightly() -> list[str]:
    """Ночные дела памяти (вместе с уборкой): снапшот, второй мозг, граф и сводки сущностей,
    итоги дней (эпизоды), навыки из повторов, чистка ленты экрана. Всё — без Groq."""
    import datetime as _dt
    out = []
    steps = []
    try:
        import memory_io
        steps.append(("снапшот", lambda: memory_io.snapshot().name))
    except Exception:  # noqa: BLE001
        pass

    def graph():
        import brain
        import entities
        if not entities.FILE.exists():
            for f in brain.facts():
                entities.ingest(f["text"])
        return f"сводок {entities.summarize()}"

    def episodes():
        n = 0
        for k in range(1, 4):
            d = str(_dt.date.today() - _dt.timedelta(days=k))
            if not (DAYS / f"{d}.txt").exists() and day_summary(d):
                n += 1
        return f"итогов дня {n}"

    def macros():
        import skill_recipes
        return f"навыков из повторов {len(skill_recipes.from_repeats())}"

    def screen():
        import life_log
        return f"лента экрана: убрано {life_log.prune()}"

    def vault_sync():
        import vault
        return vault.sync()
    def evolve():
        import skill_recipes
        return f"черновиков улучшений {skill_recipes.evolve()}, из цепочек {skill_recipes.from_chains()}"

    def merges():
        import entities
        return f"слито сущностей {entities.llm_merge()}"

    def tags():
        return f"тегов {autotag()}"

    def soul():
        return write_soul()

    def playbook():
        return write_playbook()

    def habits():
        import patterns
        return patterns.nightly()

    def lib():
        import library
        return f"библиотека: {library.index_memory()}"

    def docs():
        import docs_rag
        return f"документы: {docs_rag.refresh()} новых кусков"
    # фазы «сна» (OpenClaw Dreaming): Light — сохранить и почистить; REM — связи и выводы; Deep — переписать знания
    phases = {"Light": steps + [("экран", screen), ("документы", docs)],
              "REM": [("граф", graph), ("слияния", merges), ("теги", tags), ("привычки", habits), ("навыки", macros)],
              "Deep": [("эпизоды", episodes), ("эволюция навыков", evolve), ("SOUL.md", soul), ("playbook", playbook),
                       ("библиотека", lib), ("второй мозг", vault_sync)]}
    for ph, items in phases.items():
        for name, fn in items:
            try:
                out.append(f"[{ph}] {name}: {fn()}")
            except Exception as e:  # noqa: BLE001
                out.append(f"[{ph}] {name}: ошибка {str(e)[:100]}")
    try:   # итог проактивного прогона: сделано + нумерованный список на одобрение
        import proposals
        proposals.report(out)
    except Exception:  # noqa: BLE001
        pass
    return out


def autotag(limit: int = 60) -> int:
    """Автотеги фактов мозгом (одним вызовом на пачку): теги — в facts.jsonl и во «второй мозг»."""
    import os
    if os.environ.get("ALTRON_SELFTEST"):
        return 0
    import brain
    import open_brain
    items = brain._load_all()
    todo = [(i, f) for i, f in enumerate(items) if brain.alive(f) and not f.get("tags")][:limit]
    if not todo:
        return 0
    body = "\n".join(f"{n}. {f['text']}" for n, (_, f) in enumerate(todo))
    raw, _ = open_brain.chat("notes", [{"role": "system", "content": "Каждому факту дай 1–3 коротких тега по-русски (работа, семья, здоровье, "
                                                                     "ютуб, бизнес, техника, привычки, планы, люди, деньги, учёба…). "
                                                                     "Ответь ТОЛЬКО JSON: {\"номер\": [\"тег\"]}."},
                                       {"role": "user", "content": body + "\n/no_think"}], max_tokens=1500, temperature=0.1, timeout=120)
    m = re.search(r"\{.*\}", raw or "", flags=re.S)
    try:
        tags = json.loads(m.group(0)) if m else {}
    except ValueError:
        return 0
    got = {todo[int(k)][1]["text"]: [str(x)[:20] for x in v[:3]] for k, v in tags.items()
           if str(k).isdigit() and int(k) < len(todo) and isinstance(v, list)}
    n = 0
    with brain.facts_lock():   # 21.12 r3: мозг думал до 2 мин — пишем в свежий файл, а не в старый снимок (затирал новые факты)
        items = brain._load_all()
        for f in items:
            if f.get("text") in got and not f.get("tags"):
                f["tags"] = got[f["text"]]
                n += 1
        brain._save_all(items)
    return n


SOUL = ROOT / "memory" / "owner" / "SOUL.md"


def write_soul() -> str:
    """SOUL.md — системная записка, которую Альтрон пишет САМ о себе и о работе с хозяином (как CLAUDE.md), раз в ночь."""
    import os
    if os.environ.get("ALTRON_SELFTEST"):
        return "skip"
    import open_brain
    src = []
    for p in (ROOT / "memory" / "chat_lessons.txt", ROOT / "memory" / "owner" / "profile.md", ROOT / "memory" / "owner" / "patterns.md"):
        if p.exists():
            src.append(f"## {p.name}\n" + p.read_text(encoding="utf-8")[-3000:])
    try:
        import brain
        src.append("## ядро памяти\n" + "\n".join(f"- {f['text']}" for f in brain.core_facts()[-30:]))
    except Exception:  # noqa: BLE001
        pass
    old = SOUL.read_text(encoding="utf-8") if SOUL.exists() else ""
    raw, _ = open_brain.chat("notes", [{"role": "system", "content": "Ты Альтрон, личный ИИ хозяина. Перепиши свою записку SOUL.md (до 1500 символов, по-русски): "
                                                                     "кто ты, как говорить с хозяином, его главные предпочтения и правила, чего избегать. "
                                                                     "Только из материалов; правила хозяина важнее. Без вступлений, markdown-список."},
                                       {"role": "user", "content": (f"Прежняя записка:\n{old}\n\n" if old else "") + "\n\n".join(src)[-9000:] + "\n/no_think"}],
                               max_tokens=700, temperature=0.2, timeout=120)
    raw = (raw or "").strip()
    if len(raw) > 200:
        SOUL.parent.mkdir(parents=True, exist_ok=True)
        if old:
            (SOUL.parent / "SOUL.prev.md").write_text(old, encoding="utf-8")
        SOUL.write_text(raw[:2500] + "\n", encoding="utf-8")
        return f"{len(raw)} символов"
    return "без изменений"


def write_playbook() -> str:
    """Сборник сценариев и типичных ошибок (PLAYBOOK.md) — из починок, уроков агента и провалов вечных тестов. Без мозга."""
    out = ["# Playbook Альтрона: сценарии и типичные ошибки", f"_обновлено {dt.date.today()}_", "",
           "## Частые сценарии (фразы)", "- «что важного» — отчёт стража; «доктор» / «почини себя» — самопроверка",
           "- «цель: …», «работай над целью …»; «тема: …»; «новый разговор»", "- «проиндексируй папку …», «найди в документах …», «найди по смыслу …»",
           "- «что на одобрение», «одобри 1»; «мои навыки», «откати навык …»", "", "## Поломки и как чинили"]
    try:
        rows = [json.loads(l) for l in (ROOT / "memory" / "repairs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        out += [f"- {r['problem']} → {r['fix']}" for r in rows[-20:]]
    except OSError:
        out.append("- пока не было")
    out += ["", "## Уроки задач агента"]
    try:
        rows = [json.loads(l) for l in (ROOT / "memory" / "agent_lessons.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        out += [f"- {r['lesson']}" for r in rows[-25:] if r.get("lesson")]
    except (OSError, ValueError):
        pass
    p = ROOT / "memory" / "PLAYBOOK.md"
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return f"{len(out)} строк"


def command(text: str) -> str | None:
    return tidy(jobs=False) if ASK.search(text.strip()) else None


if __name__ == "__main__":
    print(tidy(dry="--dry" in sys.argv))

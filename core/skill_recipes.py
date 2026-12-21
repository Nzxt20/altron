"""Рецепты навыков SKILL.md — только после чистого успеха (EricTechPro + Skill Workshop из OpenClaw).

После задачи агента (task_agent): 5+ шагов, ни одной ошибки, итог без «⚠️» → мозг (пул open_brain «notes», не Groq)
пишет короткий рецепт. Это черновик: если следующая реплика хозяина — жалоба («не то», «не работает»), черновик
выкидывается; иначе (или через 10 минут тишины) становится навыком memory/skills/<имя>/SKILL.md.
Повтор того же навыка — новая версия (одна правка за раз), старые лежат в versions/, «откати навык X» возвращает прошлую.
Агент перед похожей задачей видит подходящий рецепт.
Команды: «мои навыки», «откати навык X», «удали навык X».
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "memory" / "skills"
PENDING = ROOT / "cache" / "skill_pending.json"
MIN_STEPS = 5
WAIT = 600
COMPLAINT = re.compile(r"не\s*работа|не\s+то\b|не\s+так|опять\s+не|ерунд|бред|неправильн|ошиб|не\s+вышло|переделай|"
                       r"ne\s*rabota|ne\s+to\b|oshib", re.I)
LIST = re.compile(r"^(мои|какие|покажи)\s+(у тебя\s+)?(навыки|рецепты)(\s+навыков)?\??$", re.I)
ROLLBACK = re.compile(r"^(откати|верни прошл\w+ верси\w+)\s+(навык\w*|рецепт\w*)\s+(?P<x>.+)$", re.I)
DROP = re.compile(r"^(удали|убери)\s+(навык|рецепт)\s+(?P<x>.+)$", re.I)
TEACH = re.compile(r"^(?:запомни|запиши)\s+(?:как\s+)?навык\s+(?P<name>[^:]{3,60}):\s*(?P<steps>.{10,})$", re.I | re.S)
OBSERVE = re.compile(r"^(?:запиши|сделай|собери)\s+навык\s+(?:из\s+)?(?:моих\s+)?(?:последних\s+)?(?:(?P<n>\d+)\s+)?команд\w*(?:\s+терминала)?(?:\s*[:—-]\s*(?P<name>.+))?$", re.I)
LESSONS = ROOT / "memory" / "agent_lessons.jsonl"
_REAL_PENDING = ROOT / "cache" / "skill_pending.json"


def _slug(s: str) -> str:
    s = re.sub(r"[^\w]+", "-", s.lower(), flags=re.U).strip("-")
    return s[:48] or "skill"


def _words(s: str) -> set[str]:
    return {w[:5] for w in re.findall(r"\w{4,}", s.lower(), flags=re.U)}


def skills() -> list[dict]:
    out = []
    for d in sorted(DIR.glob("*/SKILL.md")):
        try:
            meta = json.loads((d.parent / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
        txt = d.read_text(encoding="utf-8")
        m = re.search(r"^description:\s*(.+)$", txt, flags=re.M)
        out.append({"slug": d.parent.name, "desc": m.group(1).strip() if m else "", "text": txt,
                    "version": meta.get("version", 1), "uses": meta.get("uses", 0), "meta": meta})
    return out


def _clean(sess: dict, out: str) -> bool:
    fails = sum(1 for _, c in sess.get("log", []) if c not in (0,))
    return not out.startswith("⚠️") and not fails and sess.get("step", 0) >= MIN_STEPS


def _draft(text: str, ru: str, out: str, sess: dict) -> None:
    try:
        import open_brain
        cmds = "\n".join(f"- {str(k)[:200]}" for k, _ in sess.get("log", [])[-20:])
        raw, _ = open_brain.chat("notes", [
            {"role": "system", "content": "По журналу удачной задачи напиши рецепт навыка в формате:\n"
                                          "name: короткое-имя-латиницей\ndescription: когда применять (одна строка по-русски)\n"
                                          "---\n1. шаг (конкретная команда/путь)\n2. ...\nПроверка: как убедиться, что готово.\n"
                                          "Не больше 12 шагов. Без секретов, паролей и токенов. Без вступлений."},
            {"role": "user", "content": f"Задача: {ru or text}\nКоманды:\n{cmds}\nИтог: {out[:600]}\n/no_think"}],
            max_tokens=600, temperature=0.2, timeout=90)
    except Exception:  # noqa: BLE001
        return
    m = re.search(r"^name:\s*(.+)$", raw or "", flags=re.M)
    d = re.search(r"^description:\s*(.+)$", raw or "", flags=re.M)
    if not (m and d) or re.search(r"парол|token|sk-|gsk_|api[_ ]?key", raw, re.I):
        return
    PENDING.parent.mkdir(parents=True, exist_ok=True)
    PENDING.write_text(json.dumps({"slug": _slug(m.group(1)), "desc": d.group(1).strip()[:200], "body": raw.strip()[:4000],
                                   "task": text[:200], "at": time.time()}, ensure_ascii=False), encoding="utf-8")


USED = ROOT / "cache" / "skill_used.json"
CHAINS = ROOT / "cache" / "tool_chains.jsonl"


def _outcome(text: str, out: str, sess: dict) -> None:
    """Учёт: какой навык подсказали и чем кончилось (для эволюции) + цепочка инструментов (для макро-навыков)."""
    ok = _clean(sess, out) or (not out.startswith("⚠️") and not any(c not in (0,) for _, c in sess.get("log", [])))
    try:
        u = json.loads(USED.read_text(encoding="utf-8"))
        if time.time() - u["at"] < 3600:
            mp = DIR / u["slug"] / "meta.json"
            meta = json.loads(mp.read_text(encoding="utf-8"))
            meta["ok" if ok else "fail"] = meta.get("ok" if ok else "fail", 0) + 1
            if not ok:
                meta.setdefault("fails", []).append({"task": text[:150], "out": out[:300], "at": int(time.time())})
                meta["fails"] = meta["fails"][-10:]
            mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        USED.unlink(missing_ok=True)
    except (OSError, ValueError, KeyError):
        pass
    chain = [re.split(r"\s+", str(k).strip())[0][:20] for k, c in sess.get("log", []) if str(k).strip()]
    if ok and len(chain) >= 3:
        CHAINS.parent.mkdir(parents=True, exist_ok=True)
        with CHAINS.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"task": text[:150], "chain": chain[:30], "cmds": [str(k)[:160] for k, _ in sess.get("log", [])][:30]},
                               ensure_ascii=False) + "\n")


def after_task(text: str, ru: str, out: str, sess: dict) -> None:
    """Хук из task_agent.run: учёт исхода; чистый успех → черновик рецепта в фоне."""
    try:
        _outcome(text, out, sess)
    except Exception:  # noqa: BLE001
        pass
    if os.environ.get("ALTRON_SELFTEST") or not _clean(sess, out):
        return
    threading.Thread(target=_draft, args=(text, ru, out, sess), daemon=True).start()


LINT_SECRET = re.compile(r"парол|password|token|sk-[A-Za-z0-9]|gsk_|api[_ ]?key", re.I)


def lint(body: str) -> list[str]:
    """Линт навыка при записи: советы, не блокирует."""
    tips = []
    steps = re.findall(r"^\s*\d+[.)]\s+", body, flags=re.M)
    if not steps:
        tips.append("нет нумерованных шагов")
    if len(steps) > 15:
        tips.append(f"слишком много шагов ({len(steps)}) — разбей")
    if "Проверка" not in body:
        tips.append("нет строки «Проверка: …»")
    if LINT_SECRET.search(body):
        tips.append("похоже на секрет — убери")
    if re.search(r"/Users/\w+/", body):
        tips.append("жёсткий путь /Users/… — лучше ~")
    if re.search(r"\brm\s+-rf|sudo\b", body):
        tips.append("опасная команда (rm -rf/sudo) — только с «да»")
    if len(body) > 3000:
        tips.append("раздут (>3000 символов) — детали вынесены в references/")
    return tips


def _split(d: Path, body: str) -> str:
    """Раздутый навык: ядро (шаги + проверка) в SKILL.md, подробности — в references/details.md."""
    if len(body) <= 3000:
        return body
    lines = body.splitlines()
    core = [l for l in lines if re.match(r"\s*\d+[.)]\s+", l) or l.startswith("Проверка")]
    core = [l[:200] + ("…" if len(l) > 200 else "") for l in core][:15]
    (d / "references").mkdir(exist_ok=True)
    (d / "references" / "details.md").write_text(body, encoding="utf-8")
    return "\n".join(core) + "\n\nПодробности: references/details.md"


def commit(p: dict) -> str:
    d = DIR / p["slug"]
    (d / "versions").mkdir(parents=True, exist_ok=True)
    try:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = {"version": 0, "uses": 0, "created": dt.datetime.now().isoformat(timespec="seconds")}
    if (d / "SKILL.md").exists():
        shutil.copy2(d / "SKILL.md", d / "versions" / f"v{meta['version']}.md")
    meta["version"] += 1
    meta["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    meta["from_task"] = p.get("task", "")
    body = re.sub(r"^(name|description):.*\n?", "", p["body"], flags=re.M).lstrip("-\n ")
    meta["lint"] = lint(body)
    body = _split(d, body)
    (d / "SKILL.md").write_text(f"---\nname: {p['slug']}\ndescription: {p['desc']}\nversion: {meta['version']}\n---\n\n{body}\n",
                                encoding="utf-8")
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    try:   # единое хранилище: навык ищется общим поиском памяти
        if os.environ.get("ALTRON_SELFTEST"):
            raise RuntimeError("selftest")
        import brain
        brain.add("skill", p["slug"], f"навык {p['slug']} v{meta['version']}", f"{p['desc']}\n{body}", origin="skill_recipes")
    except Exception:  # noqa: BLE001
        pass
    return p["slug"]


# ---------- эволюция: оценить → улучшить (черновиком на «одобри») ----------
def drafts() -> list[dict]:
    out = []
    for f in sorted(DIR.glob("*/draft.md")):
        try:
            meta = json.loads((f.parent / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            meta = {}
        out.append({"slug": f.parent.name, "why": meta.get("draft_why", "улучшение"), "body": f.read_text(encoding="utf-8")})
    return out


def apply_draft(slug: str) -> str:
    f = DIR / slug / "draft.md"
    if not f.exists():
        return "черновика нет"
    meta = json.loads((DIR / slug / "meta.json").read_text(encoding="utf-8")) if (DIR / slug / "meta.json").exists() else {}
    desc = (re.search(r"^description:\s*(.+)$", f.read_text(encoding="utf-8"), flags=re.M) or [None, meta.get("desc", slug)])[1]
    commit({"slug": slug, "desc": desc or slug, "body": f.read_text(encoding="utf-8"), "task": meta.get("from_task", "")})
    f.unlink()
    return f"навык {slug} обновлён (старая версия сохранена, «откати навык {slug}» вернёт)"


def reject_draft(slug: str) -> str:
    (DIR / slug / "draft.md").unlink(missing_ok=True)
    return "черновик отклонён"


def _save_draft(slug: str, body: str, why: str, desc: str = "") -> None:
    d = DIR / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "draft.md").write_text((f"description: {desc}\n" if desc else "") + body, encoding="utf-8")
    mp = d / "meta.json"
    meta = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {"version": 0, "uses": 0}
    meta["draft_why"] = why
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def evolve(limit: int = 3) -> int:
    """Ночью: навыки с провалами → мозг предлагает ОДНУ правку рецепта → черновик (применяется по «одобри»)."""
    if os.environ.get("ALTRON_SELFTEST"):
        return 0
    n = 0
    for s_ in skills():
        m = s_["meta"]
        fail, ok = m.get("fail", 0), m.get("ok", 0)
        if (DIR / s_["slug"] / "draft.md").exists() or fail < 2 and not (fail and fail / max(1, fail + ok) >= 0.3):
            continue
        mat = "Провалы:\n" + "\n".join(f"- {x['task']}: {x['out']}" for x in m.get("fails", [])[-5:])
        p = _llm_recipe(s_["desc"], f"Текущий рецепт:\n{s_['text']}\n\n{mat}\nИсправь ОДНО главное место, остальное не трогай.")
        if p:
            _save_draft(s_["slug"], p["body"], f"после {fail} провалов из {fail + ok}", s_["desc"])
            n += 1
        if n >= limit:
            break
    return n


def from_chains(min_tasks: int = 3, limit: int = 2) -> int:
    """Навыки из повторяющихся цепочек инструментов: одна и та же подпоследовательность команд в 3+ задачах → черновик."""
    if os.environ.get("ALTRON_SELFTEST"):
        return 0
    try:
        rows = [json.loads(l) for l in CHAINS.read_text(encoding="utf-8").splitlines() if l.strip()][-300:]
    except OSError:
        return 0
    from collections import defaultdict
    seen = defaultdict(set)
    for i, r in enumerate(rows):
        ch = r["chain"]
        for L in (4, 3):
            for j in range(len(ch) - L + 1):
                seen[tuple(ch[j:j + L])].add(i)
    have = {tuple(json.loads((DIR / s_["slug"] / "meta.json").read_text(encoding="utf-8")).get("chain", [])) for s_ in skills()
            if (DIR / s_["slug"] / "meta.json").exists()}
    n = 0
    for gram, idx in sorted(seen.items(), key=lambda x: (-len(x[1]), -len(x[0]))):
        if len(idx) < min_tasks or gram in have or n >= limit:
            continue
        ex = [rows[i] for i in sorted(idx)[-4:]]
        p = _llm_recipe(f"цепочка {' → '.join(gram)}", "Задачи, где встречалась цепочка:\n" +
                        "\n".join(f"- {r['task']}: " + " ; ".join(r["cmds"][:12]) for r in ex))
        if p:
            _save_draft(p["slug"], p["body"], f"цепочка {' → '.join(gram)} в {len(idx)} задачах", p["desc"])
            mp = DIR / p["slug"] / "meta.json"
            meta = json.loads(mp.read_text(encoding="utf-8"))
            meta["chain"] = list(gram)
            mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
            n += 1
        have.add(gram)
    return n


def on_user(text: str) -> str | None:
    """Следующая реплика хозяина после задачи: жалоба → черновик в мусор, иначе — в навыки."""
    try:
        p = json.loads(PENDING.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    PENDING.unlink(missing_ok=True)
    if time.time() - p.get("at", 0) < WAIT and COMPLAINT.search(text or ""):
        return None
    try:   # 04.12 night (fix-memory): проверки не создают навыков
        import brain
        if PENDING == _REAL_PENDING and brain.learning_off(p.get("task", "")):
            return None
    except Exception:  # noqa: BLE001
        pass
    if not _repeated(p.get("task", ""), p.get("at", time.time())):   # разовая задача — только черновик на «одобри»
        _save_draft(p["slug"], p["body"], "разовая задача: навык — только если одобрите", p.get("desc", ""))
        return None
    return commit(p)


def _repeated(task: str, at: float) -> bool:
    """04.12 night: навык — только из повторяющейся задачи: такая же удачная задача уже была раньше (≥1 раз до этой)."""
    w = _words(task)
    if len(w) < 2:
        return False
    try:
        rows = [json.loads(x) for x in LESSONS.read_text(encoding="utf-8").splitlines() if x.strip()][-400:]
    except (OSError, ValueError):
        return False
    n = 0
    for r in rows:
        if not r.get("ok") or r.get("t", 0) > at - 120:
            continue
        o = _words(r.get("ru") or r.get("phrase", ""))
        if o and len(w & o) / len(w | o) >= 0.6:
            n += 1
    return n >= 1


def _llm_recipe(task: str, material: str) -> dict | None:
    try:
        import open_brain
        raw, _ = open_brain.chat("notes", [
            {"role": "system", "content": "Составь рецепт навыка в формате:\nname: короткое-имя-латиницей\ndescription: когда применять (одна строка по-русски)\n"
                                          "---\n1. шаг (конкретная команда/путь)\n...\nПроверка: как убедиться, что готово.\nНе больше 12 шагов. Без секретов."},
            {"role": "user", "content": f"Задача: {task}\n{material[:6000]}\n/no_think"}], max_tokens=600, temperature=0.2, timeout=90)
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"^name:\s*(.+)$", raw or "", flags=re.M)
    d = re.search(r"^description:\s*(.+)$", raw or "", flags=re.M)
    if not (m and d) or re.search(r"парол|token|sk-|gsk_|api[_ ]?key", raw, re.I):
        return None
    return {"slug": _slug(m.group(1)), "desc": d.group(1).strip()[:200], "body": raw.strip()[:4000], "task": task[:200]}


def from_repeats(min_runs: int = 3, limit: int = 3) -> list[str]:
    """Процедурная память: задача, удачно сделанная агентом 3+ раза, сворачивается в навык (ночью)."""
    if os.environ.get("ALTRON_SELFTEST"):
        return []
    try:
        rows = [json.loads(x) for x in LESSONS.read_text(encoding="utf-8").splitlines() if x.strip()][-400:]
    except (OSError, ValueError):
        return []
    groups: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("ok") and not r.get("fails"):
            key = " ".join(sorted(_words(r.get("ru") or r.get("phrase", ""))))[:80]
            if key:
                groups.setdefault(key, []).append(r)
    have = " ".join(s["desc"] + " " + s["meta"].get("from_task", "") for s in skills())
    made = []
    for key, rs in sorted(groups.items(), key=lambda x: -len(x[1])):
        if len(rs) < min_runs or len(made) >= limit or len(_words(rs[-1].get("phrase", "")) & _words(have)) >= 2:
            continue
        mat = "Удачные запуски:\n" + "\n".join(f"- {r.get('phrase', '')} ({r.get('steps')} шагов) урок: {r.get('lesson', '')}" for r in rs[-6:])
        p = _llm_recipe(rs[-1].get("ru") or rs[-1]["phrase"], mat)
        if p:
            made.append(commit(p))
    return made


def from_shell(n: int = 30, name: str = "") -> str:
    """Запись навыка по наблюдению: последние команды терминала хозяина (~/.zsh_history) → рецепт."""
    hist = Path.home() / ".zsh_history"
    try:
        raw = hist.read_bytes().decode("utf-8", "ignore").splitlines()
    except OSError:
        return "Не вижу историю терминала (~/.zsh_history)."
    cmds = [re.sub(r"^: \d+:\d+;", "", l).strip() for l in raw if l.strip()][-n:]
    cmds = [c for c in cmds if c and not re.search(r"парол|password|token|secret|export\s+\w*KEY|sk-|gsk_"
                                                   r"|\b(?:mysql\w*|mariadb)\b.*\s-p\S|sshpass|Bearer\s|ghp_|AIza|xox[abp]-", c, re.I)]   # hunt-d HD11
    if not cmds:
        return "Команд для навыка нет."
    p = _llm_recipe(name or "повторить то, что хозяин сделал в терминале", "Команды хозяина по порядку:\n" + "\n".join(cmds))
    if not p:
        return "Мозг сейчас занят — навык не собрал."
    if name:
        p["slug"] = _slug(name)
    return f"Навык «{commit(p)}» записан из {len(cmds)} ваших команд. «мои навыки» — список."


def teach(name: str, steps: str) -> str:
    body = "\n".join(f"{i}. {x.strip(' .')}" for i, x in enumerate(re.split(r"\n|;|\s*\d+[.)]\s+", steps), 1) if x.strip(" ."))
    slug = commit({"slug": _slug(name), "desc": name.strip(), "body": body, "task": name})
    return f"Навык «{slug}» записан с ваших слов."


def hint(task: str) -> str:
    """Подходящий проверенный рецепт для похожей задачи (для промпта агента)."""
    try:
        p = json.loads(PENDING.read_text(encoding="utf-8"))
        if time.time() - p.get("at", 0) > WAIT:
            on_user("")
    except (OSError, ValueError):
        pass
    w = _words(task)
    best, score = None, 0
    for s in skills():
        sc = len(w & _words(s["desc"] + " " + s["slug"].replace("-", " ") + " " + s["meta"].get("from_task", "")))
        if sc > score:
            best, score = s, sc
    if not best or score < 2:
        return ""
    USED.parent.mkdir(parents=True, exist_ok=True)
    USED.write_text(json.dumps({"slug": best["slug"], "at": time.time()}), encoding="utf-8")
    meta = best["meta"]
    meta["uses"] = meta.get("uses", 0) + 1
    try:
        (DIR / best["slug"] / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return f"\nПроверенный рецепт для похожей задачи (навык {best['slug']}, v{best['version']}; следуй, если подходит):\n{best['text'][:2500]}"


def _pick(x: str) -> dict | None:
    w = _words(x)
    rows = skills()
    sc = lambda s: len(w & _words(s["slug"].replace("-", " ") + " " + s["desc"]))  # noqa: E731
    best = next((s for s in rows if s["slug"] == _slug(x)), None) or max(rows, key=sc, default=None)
    # hunt-d HD1: без общего слова — не «похожий», а чужой навык (раньше «удали рецепт борща» убирал первый попавшийся)
    return best if best and (best["slug"] == _slug(x) or sc(best) > 0) else None


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if LIST.match(t):
        rows = skills()
        return ("Мои навыки (рецепты после удачных задач):\n" + "\n".join(
            f"• {s['slug']} v{s['version']} — {s['desc']} (использован {__import__('ru_plural').pl(s['uses'], 'раз', 'раза', 'раз')})" for s in rows)) if rows else \
            "Навыков пока нет: они появляются после удачной задачи из 5+ шагов без ошибок."
    if re.match(r"^черновики навыков\??$", t, re.I):
        ds = drafts()
        return "\n".join(f"• {d['slug']}: {d['why']}" for d in ds) + "\n«примени черновик X» / «отклони черновик X»" if ds else "Черновиков навыков нет."
    m = re.match(r"^(примени|прими|отклони)\s+черновик\s+(?:навыка\s+)?(?P<x>.+)$", t, re.I)
    if m:
        s_ = _pick(m.group("x"))
        if not s_:
            return "Такого навыка нет."
        return apply_draft(s_["slug"]) if m.group(1).lower().startswith("прим") else reject_draft(s_["slug"])
    m = re.match(r"^(?:линт|проверь)\s+навык\w*\s+(?P<x>.+)$", t, re.I)
    if m:
        s_ = _pick(m.group("x"))
        return ("Советы: " + "; ".join(lint(s_["text"])) if lint(s_["text"]) else "Навык чистый.") if s_ else "Такого навыка нет."
    m = TEACH.match(t)
    if m:
        return teach(m.group("name"), m.group("steps"))
    m = OBSERVE.match(t)
    if m:
        return from_shell(int(m.group("n") or 30), (m.group("name") or "").strip())
    m = ROLLBACK.match(t)
    if m:
        s = _pick(m.group("x"))
        if not s or s["version"] < 2:
            return "Откатывать некуда: у навыка одна версия." if s else "Такого навыка нет."
        d = DIR / s["slug"]
        prev = d / "versions" / f"v{s['version'] - 1}.md"
        if not prev.exists():
            return "Прошлой версии нет."
        shutil.copy2(d / "SKILL.md", d / "versions" / f"v{s['version']}-rolled-back.md")
        shutil.copy2(prev, d / "SKILL.md")
        s["meta"]["version"] = s["version"] - 1
        (d / "meta.json").write_text(json.dumps(s["meta"], ensure_ascii=False, indent=1), encoding="utf-8")
        return f"Откатил навык {s['slug']} на v{s['version'] - 1}."
    m = DROP.match(t)
    if m:
        s = _pick(m.group("x"))
        if not s:   # «удали рецепт борща» — не про навыки: пусть разберут заметки/списки
            return None if m.group(2).lower().startswith("рецепт") else "Такого навыка нет."
        trash =ROOT / "cache" / "skills-trash"
        trash.mkdir(parents=True, exist_ok=True)
        shutil.move(str(DIR / s["slug"]), str(trash / f"{s['slug']}-{int(time.time())}"))
        return f"Навык {s['slug']} убрал (копия в cache/skills-trash)."
    return None


def selftest() -> bool:
    global DIR, PENDING, LESSONS
    import tempfile
    old = DIR, PENDING, LESSONS
    tmp = Path(tempfile.mkdtemp())
    DIR, PENDING, LESSONS = tmp / "skills", tmp / "p.json", tmp / "l.jsonl"
    try:
        p = {"slug": "deploy-site", "desc": "выложить сайт портфолио на github pages", "body": "1. git push\nПроверка: открыть", "task": "выложи сайт"}
        PENDING.write_text(json.dumps({**p, "at": time.time()}), encoding="utf-8")
        ok = on_user("не то, переделай") is None and not skills()
        PENDING.write_text(json.dumps({**p, "at": time.time()}), encoding="utf-8")   # 04.12 night: разовая → черновик
        ok &= on_user("спасибо") is None and not skills() and (DIR / "deploy-site" / "draft.md").exists()
        LESSONS.write_text(json.dumps({"t": time.time() - 86400, "phrase": "выложи сайт", "ok": True}) + "\n", encoding="utf-8")
        PENDING.write_text(json.dumps({**p, "at": time.time()}), encoding="utf-8")   # повтор → навык
        ok &= on_user("спасибо") == "deploy-site"
        commit({**p, "body": "1. git push origin main\nПроверка: curl"})
        ok &= skills()[0]["version"] == 2 and "deploy-site" in hint("выложи сайт портфолио на pages")
        ok &= "v1" in (command("откати навык deploy-site") or "")
        ok &= not _clean({"step": 6, "log": [("ls", 0), ("x", 1)]}, "ok") and _clean({"step": 5, "log": [("ls", 0)]}, "ok")
        return ok
    finally:
        DIR, PENDING, LESSONS = old


if __name__ == "__main__":
    print("selftest:", selftest())

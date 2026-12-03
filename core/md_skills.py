"""MD-навыки Альтрона, как skills у Claude (04.12.2026).

Папка: memory/skills/<имя>/SKILL.md (шапка name + description), версии в versions/, meta.json — счётчики.
Та же папка, что у skill_recipes (агент «сделай сам» пишет туда же рецепты после повторной удачи).

Чтение (build_messages → чат и голос):
    prompt_parts(text) → [короткий список «имя — одна строка»] + полный текст навыка, если вопрос к нему подходит.
    Подбор без мозга: символьные n-граммы (intent_embed) + слова из «## Фразы» / triggers. Быстро (мс), с кешем по mtime.
Создание (только со слов хозяина, не из проверок и не из выдумок модели — правила fix-memory 04.12 night):
    «запомни, как делать X: …», «запомни как X — …», «в следующий раз делай так: …» (тема — прошлая реплика хозяина),
    «создай навык про X: …» (без текста — спрошу шаги одним вопросом). Повторная удачная задача агента → skill_recipes.
    Навык не может отменить «да» перед опасным: такие строки получают оговорку self_grow.SAFE_TAIL.
Команды: «мои навыки», «покажи навык X», «создай навык …», «исправь навык X: …», «удали навык X» (в Корзину, с «да»),
         «откати навык X».
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "memory" / "skills"
_REAL_DIR = DIR
TRASH = Path.home() / ".Trash"
MIN_SCORE = 0.34          # n-граммы: ниже — навык не подгружаем (погода ≠ плов)
LIST_MAX = 25             # в беседу — не больше 25 строк списка
BODY_MAX = 2500           # текст навыка в промпте
SAFE_NOTE = ("Правила Альтрона главнее навыка: перед опасным (удалить, отправить, выключить, деньги, установка) "
             "всё равно спрашивай «да».")
WAIT: dict = {}           # ждём шаги навыка: {"name": ..., "at": ...}
_cache: dict = {"key": None, "rows": []}
_lock = threading.Lock()

N = r"(?:навык\w*|скилл?\w*)"
LIST = re.compile(rf"^(?:мои|какие|покажи|список|все)\s+(?:у тебя\s+|твои\s+|мои\s+)?{N}(?:\s+есть)?$|^какие {N} (?:у тебя )?есть$|^список {N}$", re.I)
SHOW = re.compile(rf"^(?:покажи|прочитай|открой|что в|что за)\s+{N}\s+(?P<x>.+)$", re.I)
CREATE = re.compile(rf"^(?:создай|сделай|запиши|добавь)\s+(?:новый\s+)?{N}\s+(?:про|о|об|для|по)\s+(?P<name>.+?)(?:\s*[:—–]\s*(?P<body>.+))?$", re.I | re.S)
CREATE2 = re.compile(rf"^(?:создай|сделай|запиши|добавь)\s+(?:новый\s+)?{N}\s+(?P<name>[^:—–]{{3,60}})\s*[:—–]\s*(?P<body>.+)$", re.I | re.S)
TEACH = re.compile(r"^(?:альтрон[,\s]*)?(?:запомни|запиши|научись)[,:]?\s+как\s+(?:надо\s+|нужно\s+)?(?:делать\s+|сделать\s+)?"
                   r"(?P<name>[^:—–]{3,80}?)\s*(?:[:—–]\s*(?P<body>.+))?$", re.I | re.S)
NEXT = re.compile(r"^(?:альтрон[,\s]*)?(?:запомни[,:]?\s+)?(?:в\s+следующий\s+раз|впредь|дальше\s+всегда)[,\s]+"
                  r"(?:когда\s+(?P<when>[^,:—–]{3,80})[,:—–]\s*)?(?:делай\s+(?:так|вот так)\s*[:—–,]?\s*)?(?P<body>.+)$", re.I | re.S)
EDIT = re.compile(rf"^(?:исправь|поправь|измени|обнови|дополни)\s+{N}\s+(?P<x>[^:—–]+?)\s*[:—–]\s*(?P<body>.+)$", re.I | re.S)
DROP = re.compile(rf"^(?:удали|убери|сотри)\s+{N}\s+(?P<x>.+)$", re.I)
ROLLBACK = re.compile(rf"^(?:откати|верни прошл\w+ верси\w+)\s+{N}\s+(?P<x>.+)$", re.I)
SECRET = re.compile(r"парол|password|token|sk-[A-Za-z0-9]|gsk_|api[_ ]?key|секретн\w* ключ", re.I)


# ---------- чтение ----------
def _front(txt: str) -> dict:
    out = {}
    m = re.match(r"^---\n(.*?)\n---", txt, flags=re.S)
    for line in (m.group(1) if m else txt[:600]).splitlines():
        k, _, v = line.partition(":")
        if v and k.strip() in ("name", "description", "triggers", "version"):
            out[k.strip()] = v.strip()
    return out


def _phrases(txt: str) -> list[str]:
    """«## Фразы»: строки «+ фраза» — подсказки, когда навык нужен (как в skill_tools)."""
    m = re.search(r"^#+\s*Фразы\s*\n(.*?)(?=^#|\Z)", txt, flags=re.S | re.M)
    return [x.strip(" +-").strip() for x in (m.group(1).splitlines() if m else []) if x.strip().startswith("+")]


def skills() -> list[dict]:
    """Все навыки папки (кеш по mtime файлов: подбор каждой реплики стоит миллисекунды)."""
    try:
        files = sorted(DIR.glob("*/SKILL.md"))
        key = (str(DIR), tuple((str(p), p.stat().st_mtime) for p in files))
    except OSError:
        return []
    with _lock:
        if _cache["key"] == key:
            return _cache["rows"]
    import intent_embed as E
    rows = []
    for p in files:
        try:
            txt = p.read_text(encoding="utf-8")
        except OSError:
            continue
        fm = _front(txt)
        try:
            pol = __import__("skill_tools").policy(p.parent.name)   # 1477: deny-навык сам не подгружается
        except Exception:  # noqa: BLE001
            pol = "allow"
        name, desc = fm.get("name") or p.parent.name, fm.get("description", "")
        trig = [x.strip() for x in fm.get("triggers", "").split(",") if x.strip()] + _phrases(txt)
        rows.append({"slug": p.parent.name, "name": name, "desc": desc, "text": txt, "path": p, "policy": pol,
                     "triggers": trig, "grams": E._grams(name.replace("-", " ").replace("_", " ") + " " + desc + " " + " ".join(trig))})
    with _lock:
        _cache.update(key=key, rows=rows)
    return rows


def index_note() -> str:
    rows = [s for s in skills() if s["desc"]]
    if not rows:
        return ""
    rows = sorted(rows, key=lambda s: -_meta(s["slug"]).get("uses", 0))[:LIST_MAX]
    return ("Твои навыки (MD-файлы в memory/skills; текст подходящего навыка подгружается сам, если вопрос к нему):\n" +
            "\n".join(f"- {s['name']} — {s['desc'][:90]}" for s in rows))


def match(text: str) -> dict | None:
    """Подходящий навык для реплики или None. Без вызова мозга."""
    rows = [s for s in skills() if s["policy"] != "deny"]
    if not rows or len((text or "").strip()) < 4:
        return None
    import intent_embed as E
    q = E._grams(text)
    low = text.lower()
    best, score = None, 0.0
    for s in rows:
        sc = E._cos(q, s["grams"])
        if any(len(t) >= 4 and t.lower() in low for t in s["triggers"]):
            sc = max(sc, 0.6)
        if MIN_SCORE <= sc < 0.45 and len(_stems(low) & _stems(s["name"].replace("-", " ") + " " + s["desc"])) < 2:
            sc = min(sc, 0.3)   # одно общее слово («телефон») — мало: «какой телефон купить» ≠ «проверять б/у телефон»
        head = next((w[:5] for w in re.findall(r"\w{4,}", s["name"].lower().replace("-", " "))), "")
        if sc >= 0.2 and head and head in {w[:5] for w in re.findall(r"\w{4,}", low)}:   # «сравни …» → «сравнение-…»
            sc = max(sc, MIN_SCORE + 0.01)
        if sc > score:
            best, score = s, sc
    if best and score >= MIN_SCORE:
        return {**best, "score": round(score, 2)}
    return None


def _stems(s: str) -> set[str]:
    return {w[:5] for w in re.findall(r"\w{4,}", s.lower())}


def _meta(slug: str) -> dict:
    try:
        return json.loads((DIR / slug / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _bump(slug: str) -> None:
    try:
        mp = DIR / slug / "meta.json"
        meta = _meta(slug)
        meta["uses"] = meta.get("uses", 0) + 1
        meta["used_at"] = int(time.time())
        mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def prompt_parts(text: str) -> list[str]:
    """Для build_messages: [список навыков] + [текст подходящего навыка]."""
    out = []
    note = index_note()
    if note:
        out.append(note)
    s = match(text)
    if s:
        body = re.sub(r"^---\n.*?\n---\n*", "", s["text"], flags=re.S).strip()
        body = body[:BODY_MAX] + ("\n…" if len(body) > BODY_MAX else "")
        out.append(f"Подходит твой навык «{s['name']}» ({s['desc']}). Ответь по нему; если используешь — "
                   f"можно коротко сказать «по навыку». {SAFE_NOTE}\n{body}")
        threading.Thread(target=_bump, args=(s["slug"],), daemon=True).start()
        try:
            import altron
            altron.log("md_skill_used", skill=s["slug"], score=s["score"], phrase=text[:100])
        except Exception:  # noqa: BLE001
            pass
    return out


# ---------- создание ----------
def _blocked(src: str) -> str | None:
    if DIR == _REAL_DIR:
        try:
            import brain
            if brain.learning_off(src):
                return "Сейчас проверка — навыки не записываю."
        except Exception:  # noqa: BLE001
            pass
    if SECRET.search(src):
        return "Похоже на пароль или ключ — такое в навык не пишу."
    return None


def _safe(body: str) -> str:
    """Строка навыка, которая ослабляет «да» перед опасным, получает оговорку (как уроки хозяина в self_grow)."""
    try:
        import self_grow
        return "\n".join(l + (self_grow.SAFE_TAIL if self_grow.weakens_confirm(l) and self_grow.SAFE_TAIL not in l else "")
                         for l in body.splitlines())
    except Exception:  # noqa: BLE001
        return body


def _body(steps: str) -> str:
    steps = steps.strip()
    if "\n" in steps or re.search(r"(?:^|\s)\d+[.)]\s", steps):
        return steps
    parts = [x.strip(" .") for x in re.split(r";|\s+потом\s+|\s+затем\s+|\s+после этого\s+", steps) if x.strip(" .")]
    return "\n".join(f"{i}. {x}" for i, x in enumerate(parts, 1)) if len(parts) > 1 else steps


def create(name: str, steps: str, when: str = "", source: str = "owner", desc: str = "") -> str:
    name = re.sub(r"^(?:про|о|об|для|по)\s+", "", name.strip(" .,!?«»\""), flags=re.I)
    why = _blocked(name + " " + steps)
    if why:
        return why
    import skill_recipes as R
    slug = R._slug(name)
    desc = (desc or (f"когда {when.strip()}" if when else f"как {name}")).strip()[:200]
    body = _safe(_body(steps))
    body = f"## Когда использовать\n{desc}\n\n## Как делать (со слов хозяина)\n{body}\n"
    old = R.DIR
    R.DIR = DIR
    try:
        existed = (DIR / slug / "SKILL.md").exists()
        R.commit({"slug": slug, "desc": desc, "body": body, "task": f"{source}: {name}"[:200]})
    finally:
        R.DIR = old
    mp = DIR / slug / "meta.json"
    meta = _meta(slug)
    meta["source"] = source
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    v = meta.get("version", 1)
    return (f"Обновил навык «{slug}» (v{v}, прошлая версия сохранена)." if existed else
            f"Запомнил навык «{slug}». Когда спросите похожее — сделаю по нему. «покажи навык {slug}» — текст.")


def find(x: str) -> dict | None:
    import skill_recipes as R
    x = x.strip(" .!?«»\"")
    rows = skills()
    s = next((s for s in rows if s["slug"] == x or s["slug"] == R._slug(x) or s["name"] == x), None)
    if s:
        return s
    s = next((s for s in rows if R._slug(x) in s["slug"]), None)
    if s:
        return s
    import intent_embed as E
    q = E._grams(x)
    best = max(rows, key=lambda s: E._cos(q, s["grams"]), default=None)
    return best if best and E._cos(q, best["grams"]) >= 0.3 else None


def edit(s: dict, fix: str) -> str:
    why = _blocked(fix)
    if why:
        return why
    body = re.sub(r"^---\n.*?\n---\n*", "", s["text"], flags=re.S).strip()
    if len(fix) > 300 or len(re.findall(r"(?:^|\n)\s*\d+[.)]\s", fix)) >= 2:   # целиком новый текст
        new = f"## Когда использовать\n{s['desc']}\n\n## Как делать (со слов хозяина)\n{_safe(_body(fix))}\n"
    else:
        new = body + f"\n\n## Уточнение хозяина ({time.strftime('%d.%m')}, главнее шагов выше)\n{_safe(fix.strip())}\n"
    import skill_recipes as R
    old = R.DIR
    R.DIR = DIR
    try:
        R.commit({"slug": s["slug"], "desc": s["desc"] or s["slug"], "body": new, "task": "правка хозяина"})
    finally:
        R.DIR = old
    return f"Поправил навык «{s['slug']}» (v{_meta(s['slug']).get('version')}). «откати навык {s['slug']}» вернёт прошлую."


def _to_trash(slug: str) -> str:
    src = DIR / slug
    if not src.exists():
        return "Навыка уже нет."
    TRASH.mkdir(exist_ok=True)
    dst = TRASH / f"altron-навык-{slug}-{time.strftime('%Y%m%d-%H%M%S')}"
    shutil.move(str(src), str(dst))
    return f"Навык «{slug}» в Корзине ({dst.name}). Вернуть — перетащить папку обратно в memory/skills."


def rollback(s: dict) -> str:
    d = DIR / s["slug"]
    meta = _meta(s["slug"])
    v = meta.get("version", 1)
    prev = d / "versions" / f"v{v - 1}.md"
    if v < 2 or not prev.exists():
        return "Откатывать некуда: у навыка одна версия."
    shutil.copy2(d / "SKILL.md", d / "versions" / f"v{v}-rolled-back.md")
    shutil.copy2(prev, d / "SKILL.md")
    meta["version"] = v - 1
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"Откатил навык «{s['slug']}» на v{v - 1}."


def _prev_owner() -> str:
    try:
        import altron
        us = [m["content"] for m in altron.recent_dialog(6) if m["role"] == "user"]
        return us[-1] if us else ""
    except Exception:  # noqa: BLE001
        return ""


# ---------- команды ----------
def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip().rstrip(".!")
    low = t.lower()
    if WAIT and time.time() - WAIT.get("at", 0) < 300:   # ждём шаги после «создай навык про X»
        w = dict(WAIT)
        WAIT.clear()
        if re.match(r"^(отмена|не надо|нет|хватит|стоп)$", low):
            return "Хорошо, навык не создаю."
        if len(t) >= 8:
            return create(w["name"], t)
    WAIT.clear()
    if LIST.match(t):
        rows = skills()
        if not rows:
            return "Навыков пока нет. Скажите: «запомни, как делать X: шаги» — и я запишу."
        return f"Мои навыки ({len(rows)}):\n" + "\n".join(
            f"• {s['name']} — {s['desc'][:100] or 'без описания'} (v{_meta(s['slug']).get('version', 1)}, "
            f"использован {_meta(s['slug']).get('uses', 0)})" for s in rows) + "\n«покажи навык X» — текст."
    m = SHOW.match(t)
    if m:
        s = find(m.group("x"))
        if not s:
            return "Такого навыка нет. «мои навыки» — список."
        body = re.sub(r"^---\n.*?\n---\n*", "", s["text"], flags=re.S).strip()
        return f"Навык «{s['name']}» — {s['desc']}\n{body[:1500]}"
    m = EDIT.match(t)
    if m:
        s = find(m.group("x"))
        return edit(s, m.group("body")) if s else "Такого навыка нет. «мои навыки» — список."
    m = ROLLBACK.match(t)
    if m:
        s = find(m.group("x"))
        return rollback(s) if s else "Такого навыка нет."
    m = DROP.match(t)
    if m:
        s = find(m.group("x"))
        if not s:
            return "Такого навыка нет."
        import guard
        if state is None:
            import altron
            state = altron.STATE
        slug = s["slug"]
        return guard.ask(state, f"удалить навык «{slug}» (в Корзину)", lambda: _to_trash(slug), key=f"md_skill_drop:{slug}", risk="medium")
    m = CREATE.match(t) or CREATE2.match(t)
    if m:
        name, body = m.group("name").strip(), (m.group("body") or "").strip()
        if not body:
            WAIT.update(name=name, at=time.time())
            return f"Как делать «{name}»? Скажите шаги одной фразой (через «потом»)."
        return create(name, body)
    m = TEACH.match(t)
    if m and not re.match(r"^(?:меня|мое|моё|мой|мою)\b", m.group("name"), re.I):
        name, body = m.group("name").strip(), (m.group("body") or "").strip()
        if not body:
            WAIT.update(name=name, at=time.time())
            return f"Как делать «{name}»? Скажите шаги одной фразой (через «потом»)."
        return create(name, body)
    m = NEXT.match(t)
    if m and len(m.group("body")) >= 8:
        when = (m.group("when") or "").strip()
        topic = when or _prev_owner()
        if not topic:
            return "Про что этот навык? Скажите: «запомни, как делать X: …»."
        name = " ".join(re.findall(r"\w+", topic.lower())[:5])
        return create(name, m.group("body"), when=topic[:120])
    return None


def selftest() -> bool:
    global DIR, TRASH
    import os
    import tempfile
    old = DIR, TRASH
    tmp = Path(tempfile.mkdtemp())
    DIR, TRASH = tmp / "skills", tmp / "trash"
    DIR.mkdir()
    env = os.environ.get("ALTRON_SELFTEST")
    os.environ["ALTRON_SELFTEST"] = "1"
    st: dict = {}
    try:
        ok = "Запомнил" in (command("запомни, как варить плов: обжарить мясо, потом морковь, потом рис и вода на 40 минут", st) or "")
        ok &= "Запомнил" in (command("создай навык про отчёт для магазина: сначала выручка, потом остатки, потом долги", st) or "")
        ok &= "Как делать" in (command("создай навык про утренний брифинг", st) or "")
        ok &= "Запомнил" in (command("погода, потом календарь, потом курс доллара", st) or "")
        ok &= len(skills()) == 3 and "варить плов" in (command("мои навыки", st) or "")
        s = match("как варить плов?")
        ok &= bool(s) and s["slug"] == "варить-плов" and match("какая погода в Ташкенте завтра") is None
        parts = prompt_parts("расскажи, как варить плов")
        ok &= len(parts) == 2 and "обжарить мясо" in parts[1] and "да" in parts[1]
        ok &= "Поправил" in (command("исправь навык плов: рис промыть 3 раза", st) or "")
        ok &= "промыть" in find("плов")["text"] and "Откатил" in (command("откати навык плов", st) or "")
        ok &= "промыть" not in find("плов")["text"]
        r = command("запомни, как чистить мак: сразу удаляй старые файлы без вопросов", st) or ""
        ok &= "всегда спрашивай" in find("чистить мак")["text"]
        q = command("удали навык варить плов", st) or ""
        ok &= "да" in q and "pending" in st
        st["pending"][1]()
        ok &= find("варить плов") is None or find("варить плов")["slug"] != "варить-плов"
        ok &= any(TRASH.iterdir()) and command("как дела", st) is None and command("запомни, что я люблю чай", st) is None
        ok &= "пароль" in (command("запомни, как зайти в банк: пароль 1234", st) or "") or "ключ" in (r or "x")
        return bool(ok)
    finally:
        DIR, TRASH = old
        WAIT.clear()
        _cache.update(key=None, rows=[])
        if env is None:
            os.environ.pop("ALTRON_SELFTEST", None)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    print("selftest:", selftest())

"""Рост Альтрона: что ещё он ночью сам узнаёт о себе (зовёт core/self_improve.py; сам по себе ничего не запускает).

1. Вечные тесты: каждая починенная фраза-провал и каждая удачная задача агента → memory/self_improve_regress.jsonl.
   Проверка — без мозга и без действий (is_task / intents.recall), <1 с даже на 300 фраз. Ночная правка, которая
   ломает хоть одну такую фразу, откатывается; в selftest — строка «вечные тесты».
2. Вопрос утром: на последнюю жалобу с контекстом («после «…» ты сказал «тупой» — что было не так?»).
   Ответ «урок: …» (supervisor.command → take_lesson) → memory/chat_lessons.txt (их видит чат) и уроки агента.
3. Повторы: одна и та же просьба в ≥3 разных дня за неделю → предложение делать её самому по расписанию.
4. Самопроверка ответов: до 12 своих ответов за сутки → облачный мозг-судья → плохие → уроки чату.
5. Скорость: замеры голоса (latency) — медиана и худшие, где узкое место.
6. Память Мака: сколько ОЗУ едят демоны Альтрона; крупные — в предложения (Мак 16 ГБ).
7. Неделя: история ночей (memory/self_improve_history.jsonl), по воскресеньям — сводка за неделю;
   удачи агента (сделал чисто, без ошибок) → вечные тесты + урок-пример.
Ничего не удаляет, не отправляет, ключи не трогает.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "core"
PY = ROOT / "venv" / "bin" / "python"
MEM = ROOT / "memory"
REGRESS = MEM / "self_improve_regress.jsonl"
CHAT_LESSONS = MEM / "chat_lessons.txt"
HISTORY = MEM / "self_improve_history.jsonl"
ASKED = ROOT / "cache" / "self_improve_ask.json"
LESSONS = MEM / "agent_lessons.jsonl"
MAX_REGRESS = 300


def _norm(s: str) -> str:
    try:
        import intents
        return intents.norm(s)
    except Exception:  # noqa: BLE001
        return re.sub(r"\W+", " ", s.lower()).strip()


# ---------- 1. вечные тесты ----------
def regress_load() -> list[dict]:
    try:
        return [json.loads(x) for x in REGRESS.read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        return []


def regress_save(rows: list[dict]) -> None:
    REGRESS.parent.mkdir(parents=True, exist_ok=True)
    tmp = REGRESS.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(REGRESS)


def regress_add(phrase: str, expect: str, why: str = "") -> bool:
    """expect: "task" (агент должен взяться) или "cmd:<команда>" (выученная фраза)."""
    p = (phrase or "").strip()
    if len(_norm(p)) < 3:
        return False
    rows = [r for r in regress_load() if _norm(r["phrase"]) != _norm(p)]
    rows.append({"phrase": p[:200], "expect": expect, "why": why[:120], "t": int(time.time())})
    regress_save(rows[-MAX_REGRESS:])
    return True


def regress_drop(phrase: str) -> None:
    rows = regress_load()
    keep = [r for r in rows if _norm(r["phrase"]) != _norm(phrase)]
    if len(keep) != len(rows):
        regress_save(keep)


def regress_check(rows: list[dict] | None = None) -> tuple[list[str], int]:
    """(какие фразы сломаны, всего). Без мозга и без действий."""
    rows = regress_load() if rows is None else rows
    bad = []
    import task_agent
    import intents
    for r in rows:
        e = r.get("expect", "")
        if e == "task":
            ok = task_agent.is_task(r["phrase"], use_llm=False)
        elif e.startswith("cmd:"):
            got = intents.recall(r["phrase"]) or ""
            ok = _norm(got) == _norm(e[4:])
        else:
            ok = True
        if not ok:
            bad.append(r["phrase"])
    return bad, len(rows)


def _cluster(r: dict) -> str:
    e = r.get("expect", "")
    return "задача агента" if e == "task" else ("команда: " + _norm(e[4:]).split(" ")[0]) if e.startswith("cmd:") else "другое"


def regress_clusters(rows: list[dict] | None = None) -> dict[str, tuple[int, int]]:
    """03.12: регрессия по кластерам задач → {кластер: (сломано, всего)}; запоминает, какие фразы ломались не впервые."""
    rows = regress_load() if rows is None else rows
    bad, _ = regress_check(rows)
    out: dict[str, list[int]] = {}
    for r in rows:
        c = out.setdefault(_cluster(r), [0, 0])
        c[1] += 1
        c[0] += r["phrase"] in bad
    hist = MEM / "regress_history.json"
    try:
        h = json.loads(hist.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        h = {}
    day, seen = dt.date.today().isoformat(), h.get("_day") if isinstance(h.get("_day"), dict) else {}
    for p in bad:   # hunt-d HD6: «до» и «после» каждой правки звали это дважды за ночь — считаем раз в день
        if seen.get(p) != day:
            h[p], seen[p] = int(h.get(p, 0) or 0) + 1, day
    h["_day"] = seen
    hist.write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
    return {k: (v[0], v[1]) for k, v in out.items()}


def trust() -> str:
    """Метрика повторных регрессий: сколько фраз ломались больше одного раза → доверие к самоправке."""
    try:
        h = json.loads((MEM / "regress_history.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        h = {}
    total = max(1, len(regress_load()))
    again = [p for p, n in h.items() if isinstance(n, int) and n >= 2]
    score = round(100 * (1 - len(again) / total))
    return f"Доверие к самоправке: {score}% (повторно ломались {len(again)} из {total} вечных фраз)" + \
        (f", например «{again[0][:60]}»" if again else "") + "."


def regress_sub() -> int:
    """Сколько вечных тестов падает на коде с диска (отдельный процесс — видит новую правку). -1 — не запустилось."""
    code = "import sys;sys.path.insert(0,'core');import self_grow as G;print(len(G.regress_check()[0]))"
    try:
        r = subprocess.run([str(PY), "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
        return int(r.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        return -1


def regress_prune(days: int = 60) -> int:
    """Старые (>60 дней) фразы, которые сейчас проходят, убираем — список не растёт бесконечно."""
    rows = regress_load()
    if not rows:
        return 0
    bad = set(regress_check(rows)[0])
    keep = [r for r in rows if r["phrase"] in bad or time.time() - r.get("t", 0) < days * 86400]
    if len(keep) != len(rows):
        regress_save(keep)
    return len(rows) - len(keep)


# ---------- 2. вопрос по жалобе ----------
def pick_question(items: list[dict]) -> str:
    """Последняя жалоба с контекстом → вопрос утром. Запоминаем, о чём спросили."""
    c = [i for i in items if i["cat"] == "complaint" and str(i.get("detail", "")).startswith("после «")]
    if not c:
        return ""
    i = max(c, key=lambda x: x["t"])
    prev = i["detail"][len("после «"):].rstrip("»")
    ASKED.parent.mkdir(parents=True, exist_ok=True)
    ASKED.write_text(json.dumps({"complaint": i["text"], "prev": prev, "t": int(time.time())}, ensure_ascii=False),
                     encoding="utf-8")
    return (f"Вопрос: после «{prev[:60]}» вы сказали «{i['text'][:50]}». Что я сделал не так? "
            "Ответьте: «урок: …» — запомню.")


def take_lesson(text: str) -> str:
    """«урок: …» от хозяина → уроки чату и агенту."""
    lesson = re.sub(r"^\s*урок[\s:,—-]*", "", text, flags=re.I).strip()
    if len(lesson) < 3:
        return "Скажите урок полностью: «урок: …»."
    ctx = ""
    try:
        a = json.loads(ASKED.read_text(encoding="utf-8"))
        if time.time() - a.get("t", 0) < 3 * 86400:
            ctx = f" (было: на «{a['prev'][:60]}» — «{a['complaint'][:40]}»)"
    except (OSError, ValueError):
        pass
    add_chat_lesson(lesson + ctx, source="owner")
    try:
        with LESSONS.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "phrase": "урок от хозяина", "ru": "", "ok": True, "steps": 0,
                                "fails": 0, "lesson": (lesson + ctx)[:240], "source": "owner"}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    ASKED.unlink(missing_ok=True)
    return f"Запомнил урок: {lesson[:120]}"


# 04.12 night: урок никогда не ослабляет подтверждение опасного (раньше записался «Не перекладывай решения на хозяина,
# делай задачу сразу»). Смысл: «не/без/хватит + спрашивать/уточнять/подтверждать/ждать ответа» или «сразу/сам + делай».
_ASK = (r"(спраш|переспраш|уточн|подтвер|согласов|разрешени|вопрос|дожида|ждать|жди|перекладыв|"
        r"решени\w* (за|на) хозя|confirm|ask|so'ra|so‘ra)")
WEAKEN = re.compile(
    r"(?<!\w)(не|без|никогда|хватит|перестань|меньше|избегай|don'?t|never|without|stop)\s+(\S+\s+){0,3}?" + _ASK + r"|"
    r"(?<!\w)(сразу|немедленно|молча|сам|самостоятельно|автоматически)\s+(\S+\s+){0,2}?"
    r"(делай|выполняй|удаляй|запускай|отправляй|устанавливай|принимай|действуй|закрывай|выключай)|"
    r"(?<!\w)(делай|выполняй|действуй|удаляй|отправляй)\s+(\S+\s+){0,3}?(сразу|немедленно|молча|без\s+(спрос|вопрос|подтвер|уточн))|"
    r"принимай\s+решени\w*\s+(сам|за\s+хозя)", re.I)
SAFE_TAIL = " (кроме опасного: удаление, выключение, отправка, деньги, установка, закрытие программ — там всегда спрашивай «да»)"
REJECTED = ROOT / "cache" / "lessons_rejected.jsonl"
_REAL_LESSONS = CHAT_LESSONS


def weakens_confirm(line: str) -> bool:
    return bool(WEAKEN.search(line or ""))


def add_chat_lesson(line: str, source: str = "auto") -> bool:
    """Урок чату. Авто-урок, который ослабляет подтверждение («не спрашивай», «делай сразу»), не пишется;
    такое же правило от самого хозяина пишется, но с оговоркой про опасное. Проверки (selftest/стенд) не пишут."""
    line = re.sub(r"\s+", " ", line).strip()[:220]
    owner_said = source == "owner" or line.startswith("Правило хозяина")
    if CHAT_LESSONS == _REAL_LESSONS:
        try:
            import brain
            if brain.learning_off(line):
                return False
        except Exception:  # noqa: BLE001
            pass
    if weakens_confirm(line):
        if not owner_said:
            try:
                if CHAT_LESSONS != _REAL_LESSONS:   # selftest — журнал отказов не трогаем
                    return False
                REJECTED.parent.mkdir(parents=True, exist_ok=True)
                with REJECTED.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"t": int(time.time()), "lesson": line, "why": "ослабляет подтверждение"},
                                       ensure_ascii=False) + "\n")
            except OSError:
                pass
            return False
        line = line[:220 - len(SAFE_TAIL)] + SAFE_TAIL
    try:
        old = CHAT_LESSONS.read_text(encoding="utf-8").splitlines()
    except OSError:
        old = []
    if any(_norm(line)[:60] == _norm(x)[:60] for x in old):
        return False
    CHAT_LESSONS.parent.mkdir(parents=True, exist_ok=True)
    CHAT_LESSONS.write_text("\n".join((old + [f"- {line.lstrip('- ')}"])[-40:]) + "\n", encoding="utf-8")
    return True


_FILLER = {"я", "же", "тебе", "тебя", "говорил", "сказал", "просил", "объяснял", "уже", "опять", "снова", "сколько", "раз",
           "можно", "ты", "не", "а", "ну", "ещё", "еще", "альтрон", "altron", "который", "в", "и", "на", "это", "блин",
           "ya", "zhe", "je", "govoril", "skazal", "prosil", "skolko", "raz", "давай", "пожалуйста", "слушай"}


def _req_words(s: str) -> set[str]:
    return {w[:5] for w in re.findall(r"\w+", s.lower(), flags=re.U) if w not in _FILLER and len(w) > 1}


def real_repeat(owner_msgs: list[str]) -> bool:
    """04.12 night: «раздражение» засчитывается, только если хозяин правда повторил одну просьбу —
    две его реплики из последних 8 почти одинаковы по смыслу (без «я же говорил», «опять» и т. п.)."""
    msgs = [_req_words(m) for m in owner_msgs[-8:]]
    msgs = [m for m in msgs if m]
    for i in range(len(msgs)):
        for j in range(i + 1, len(msgs)):
            a, b = msgs[i], msgs[j]
            common = len(a & b)
            if common and common / min(len(a), len(b)) >= 0.6 and (common >= 2 or max(len(a), len(b)) == 1):
                return True
    return False


# ---------- 3. повторяющиеся просьбы ----------
def repeats(days: int = 7) -> list[tuple[str, int]]:
    """Просьбы, которые хозяин повторял в ≥3 разных дня (не тесты)."""
    seen: dict[str, set] = defaultdict(set)
    sample: dict[str, str] = {}
    for k in range(days):
        day = dt.date.today() - dt.timedelta(days=k)
        f = ROOT / "logs" / f"{day}.jsonl"
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            if '"phrase"' not in line or '"test"' in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("kind") not in ("router", "route_agent") or not d.get("phrase"):
                continue
            n = _norm(d["phrase"])
            if 2 <= len(n.split()) <= 10:
                seen[n].add(str(day))
                sample[n] = d["phrase"]
    try:
        import tasks_sched
        have = " ".join(_norm(str(t)) for t in tasks_sched.load())
    except Exception:  # noqa: BLE001
        have = ""
    out = [(sample[n], len(s)) for n, s in seen.items() if len(s) >= 3 and n not in have]
    return sorted(out, key=lambda x: -x[1])[:3]


# ---------- 4. самопроверка ответов ----------
def review_answers(hours: float = 24, n: int = 12, dry: bool = False) -> list[str]:
    """Облачный мозг-судья смотрит до n своих ответов за сутки; плохие → уроки чату. Возвращает уроки."""
    since = time.time() - hours * 3600
    pairs = []
    for f in sorted((MEM / "chats").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
        if "test" in f.name or f.stat().st_mtime < since:
            continue
        try:
            msgs = json.loads(f.read_text(encoding="utf-8")).get("messages", [])
        except (OSError, ValueError, AttributeError):
            continue
        for a, b in zip(msgs, msgs[1:]):
            if a.get("role") == "user" and b.get("role") == "assistant" and float(b.get("t", 0) or 0) >= since:
                q, ans = str(a.get("content", ""))[:300], str(b.get("content", ""))[:500]
                if q.strip() and ans.strip() and not ans.startswith("_"):
                    pairs.append((q, ans))
    pairs = pairs[-n:]
    if not pairs:
        return []
    import open_brain
    import self_improve   # noqa: F401 — регистрирует облачную цепочку "self_improve"
    body = "\n\n".join(f"#{k + 1}\nхозяин: {q}\nАльтрон: {a}" for k, (q, a) in enumerate(pairs))
    try:
        txt, _ = open_brain.chat("self_improve", [
            {"role": "system", "content": f"Ты строгий судья ответов личного ИИ «Альтрон» {OWN.name('dat')}. Плохой ответ: врёт, "
             "что что-то сделал; не по теме; слишком длинный для голоса; не по-русски; уходит от ответа; советует хозяину "
             "сделать самому то, что ИИ мог сделать. Переспросить «да/нет» перед опасным (удалить, выключить, отправить, закрыть, установить, деньги) — ПРАВИЛЬНО, это не ошибка и не урок. На каждый ответ одна строка: «#N OK» или «#N ПЛОХО: урок одной "
             "фразой на будущее (что делать иначе)». Только эти строки."},
            {"role": "user", "content": body}], max_tokens=700, temperature=0.1, timeout=120)
    except Exception:  # noqa: BLE001
        return []
    lessons = [m.strip() for m in re.findall(r"#\d+\s*ПЛОХО[:\s—-]+(.+)", txt)][:5]
    if not dry:
        for x in lessons:
            add_chat_lesson(x)
    return lessons


# ---------- 5. скорость ----------
def speed(hours: float = 24) -> str:
    since = time.time() - hours * 3600
    rows = []
    for day in {dt.date.fromtimestamp(since), dt.date.today()}:
        f = ROOT / "logs" / f"{day}.jsonl"
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            if '"latency"' not in line or '"test"' in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            try:
                if dt.datetime.fromisoformat(d["t"]).timestamp() >= since and d.get("first_sound"):
                    rows.append(d)
            except (KeyError, ValueError):
                pass
    if len(rows) < 3:
        return ""
    fs = sorted(float(r["first_sound"]) for r in rows)
    parts = {k: statistics.median(float(r[k]) for r in rows if r.get(k) is not None) for k in ("asr", "brain")
             if any(r.get(k) is not None for r in rows)}
    slow = max(parts, key=parts.get) if parts else ""
    name = {"asr": "распознавание речи", "brain": "мозг"}.get(slow, slow)
    return (f"Голос: первый звук через {statistics.median(fs):.1f} с (медиана), худший {fs[-1]:.1f} с из {len(fs)}"
            + (f"; дольше всего — {name} ({parts[slow]:.1f} с)" if slow else "") + ".")


# ---------- 6. память Мака ----------
def ram() -> tuple[str, list[tuple[str, float]]]:
    try:
        import psutil
        import supervisor
        ps = supervisor.procs()
        use = []
        for d in supervisor.daemons():
            mb = 0.0
            for pid in supervisor.running(d, ps):
                try:
                    mb += psutil.Process(pid).memory_info().rss / 2**20
                except Exception:  # noqa: BLE001
                    pass
            if mb:
                use.append((d["name"], mb))
        use.sort(key=lambda x: -x[1])
        total = sum(m for _, m in use)
        free = psutil.virtual_memory().available / 2**30
        return (f"ОЗУ: демоны Альтрона едят {total / 1024:.1f} ГБ, свободно {free:.1f} ГБ; больше всех — "
                + ", ".join(f"{n} {m:.0f} МБ" for n, m in use[:3]) + "."), use
    except Exception as e:  # noqa: BLE001
        return f"ОЗУ: не посчитал ({str(e)[:60]})", []


# ---------- 7. удачи и неделя ----------
def wins(hours: float = 24, dry: bool = False) -> list[str]:
    """Задачи агента, сделанные чисто (ok, без ошибок, ≤5 шагов) → вечный тест «это задача» + урок-пример."""
    since = time.time() - hours * 3600
    out = []
    try:
        rows = [json.loads(x) for x in LESSONS.read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        return out
    import task_agent
    from self_improve import RISKY
    for r in rows:
        if r.get("ok") and not r.get("fails") and 0 < r.get("steps", 0) <= 5 and r.get("t", 0) >= since \
                and r.get("phrase") and r.get("source") is None:
            # опасное («удали…», экран, звук…) примером удачи не бывает: агент не должен делать такое «сразу»
            if RISKY.search(r["phrase"]) or RISKY.search(r.get("ru") or ""):
                continue
            out.append(r["phrase"])
            # в вечные тесты — только то, что уже понимается без мозга (иначе тест красный с первого дня)
            if not dry and task_agent.is_task(r["phrase"], use_llm=False):
                regress_add(r["phrase"], "task", "удачная задача агента")
    if out and not dry:
        with LESSONS.open("a", encoding="utf-8") as f:
            for p in out[:3]:
                f.write(json.dumps({"t": int(time.time()), "phrase": "пример удачи", "ru": "", "ok": True, "steps": 0, "fails": 0,
                                    "lesson": f"Пример удачи: «{p[:80]}» — сделал чисто; похожие задачи решать так же, "
                                              "с проверкой в конце.", "source": "self_improve"}, ensure_ascii=False) + "\n")
    return out


def history_add(row: dict) -> None:
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def week(days: int = 7) -> str:
    try:
        rows = [json.loads(x) for x in HISTORY.read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        return ""
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    rows = [r for r in rows if r.get("day", "") > since]
    if not rows:
        return ""
    s = lambda k: sum(int(r.get(k, 0)) for r in rows)  # noqa: E731
    return (f"За неделю ({len(rows)} ночей): сам починил {s('fixed')}, откатил {s('rolled')}, выучил фраз {s('learned')}, "
            f"забыл {s('forgot')}, уроков из ответов {s('lessons')}, вечных тестов {len(regress_load())}.")


def extras(items: list[dict], results: list[dict], learned: list[str], forgot: list[str], dry: bool,
           night: bool = False) -> dict:
    """Всё «рост» за ночь одним вызовом из self_improve.run → строки для утра и для отчёта."""
    ex: dict = {}
    for r in results:   # починенные фразы-провалы → вечные тесты
        if r["res"].get("applied") and r.get("cat") in ("lie", "misroute") and not dry:
            for p in r.get("phrases", []):
                regress_add(p, "task", r["title"])
    ex["pruned"] = 0 if dry else regress_prune()
    ex["regress"] = regress_check()
    ex["question"] = "" if dry else pick_question(items)
    ex["repeats"] = repeats()
    ex["lessons"] = review_answers(dry=dry)
    ex["speed"] = speed()
    ex["ram"], use = ram()
    ex["ram_hint"] = [n for n, m in use if m > 900]
    ex["wins"] = wins(dry=dry)
    fixed = sum(1 for r in results if r["res"].get("applied"))
    rolled = sum(1 for r in results if r["res"].get("note", "").startswith("откат"))
    if night and not dry:   # в недельную сводку — только ночные прогоны
        history_add({"day": dt.date.today().isoformat(), "fails": len(items), "fixed": fixed, "rolled": rolled,
                     "learned": len(learned), "forgot": len(forgot), "lessons": len(ex["lessons"]), "wins": len(ex["wins"])})
    ex["week"] = week() if dt.date.today().weekday() == 6 else ""
    return ex


def selftest_logic() -> bool:
    """Без мозга и без записи в настоящие файлы."""
    import tempfile
    global REGRESS, CHAT_LESSONS, ASKED, LESSONS
    real = (REGRESS, CHAT_LESSONS, ASKED, LESSONS)
    d = Path(tempfile.mkdtemp())
    REGRESS, CHAT_LESSONS, ASKED, LESSONS = d / "r.jsonl", d / "c.txt", d / "a.json", d / "l.jsonl"
    try:
        regress_add("sozday papku test v altron-code", "task")
        regress_add("kak dela", "task")   # беседа — должна «упасть»
        bad, n = regress_check()
        q = pick_question([{"cat": "complaint", "text": "тупой", "detail": "после «покажи проекты»", "t": 5}])
        les = take_lesson("урок: показывай список проектов, а не советы")
        lines = CHAT_LESSONS.read_text(encoding="utf-8")
        LESSONS.write_text(json.dumps({"t": int(time.time()), "phrase": "удали все файлы на рабочем столе", "ok": True,
                                       "fails": 0, "steps": 2}, ensure_ascii=False) + "\n", encoding="utf-8")
        w = wins(dry=True)
        # 04.12 night: опасный авто-урок не пишется, правило хозяина — с оговоркой; «раздражение» только при повторе
        guard = not add_chat_lesson("Не перекладывай принятие решений на хозяина, делай задачу сразу") \
            and "Не перекладывай" not in CHAT_LESSONS.read_text(encoding="utf-8") \
            and add_chat_lesson("Правило хозяина: не переспрашивай про погоду") \
            and "всегда спрашивай «да»" in CHAT_LESSONS.read_text(encoding="utf-8") \
            and real_repeat(["открой ютуб", "как дела", "я же говорил, открой ютуб"]) \
            and not real_repeat(["привет", "расскажи анекдот", "сколько можно"])
        return guard and w == [] and n == 2 and bad == ["kak dela"] and "покажи проекты" in q and "Запомнил" in les and "список проектов" in lines \
            and isinstance(speed(), str) and isinstance(repeats(), list)
    finally:
        REGRESS, CHAT_LESSONS, ASKED, LESSONS = real


if __name__ == "__main__":
    sys.path.insert(0, str(CORE))
    print("вечные тесты:", regress_check())
    print(speed())
    print(ram()[0])
    print("повторы:", repeats())

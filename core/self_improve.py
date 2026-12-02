"""Ночной цикл самоулучшения Альтрона: сам находит свои провалы за сутки и пробует их починить.

1) Сбор за 24 ч: logs/*.jsonl и memory/chats/*.json —
   «не понял» (просьба ушла в чат, агент не взялся), ложь чата (chat_lie), ошибки модулей/агента (*_error,
   кроме внешних: лимиты, сеть), жалобы хозяина («не работает», «тупой», «исправь»…), провалы агента
   (memory/agent_lessons.jsonl, ok=false).
2) Группы → до 3 самых частых.
3) Для каждой: мозг (open_brain, без Groq — это фон) предлагает правку «старый кусок → новый» в 1–2 файлах core/.
   Правка пишется в отдельную копию (cache/self_improve/<дата>/), проверяется компиляцией, затем ставится на место
   с бэкапом cache/<файл>.bak-si-<дата>, гоняется core/selftest.py --fast (+ проверка на самих фразах-провалах).
   Хуже, чем было, — откат из бэкапа. >2 файлов, опасный код, защищённые файлы — только предложение в отчёте.
4) Учится на своих ошибках: провал → как хозяин потом сказал и сработало → стенд (не действие на Маке и облачный
   мозг подтвердил «то же намерение») → intents.learn сам; не прошло — кандидат в отчёт (cache/self_improve_intents.json).
   Выученное записано в memory/self_improve_learned.json; если после него снова провал — само забывается.
   «Предложил действие на Маке → да → не сделал» (mac_learn_done ok=false, одно и то же ≥3 раз) — в предложения.
   Мозг — только облако (Мак 16 ГБ — для самого Альтрона).
5) Журнал reports/self-improve-<дата>.md; утренний отчёт (2–4 строки) — cache/self_improve_last.json,
   его отправляет supervisor утром.

Ничего не удаляет вне cache/, ничего не отправляет (только пишет файл отчёта), ключи не читает.
Запуск: venv/bin/python core/self_improve.py            (полный прогон: сбор + правки)
        venv/bin/python core/self_improve.py --dry      (только сбор и предложения, код не трогает)
"""
from __future__ import annotations

import datetime as dt
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / "core"
PY = ROOT / "venv" / "bin" / "python"
LOGS = ROOT / "logs"
CHATS = ROOT / "memory" / "chats"
LESSONS = ROOT / "memory" / "agent_lessons.jsonl"
CACHE = ROOT / "cache"
REPORTS = ROOT / "reports"
LAST = CACHE / "self_improve_last.json"
PENDING = CACHE / "self_improve_intents.json"   # кандидаты, не прошедшие стенд (действия на Маке, мозг сказал «нет»)
FIXED = ROOT / "memory" / "self_improve_fixed.json"   # что уже чинил и когда: 48 ч не трогаем (ждём перезапуска)
LEARNED = ROOT / "memory" / "self_improve_learned.json"   # что выучил сам (чтобы забыть, если снова провал)
MAX_GROUPS = 3

# внешние сбои (лимиты, сеть, выключенный оффлайн-мозг) — кодом Альтрона не чинятся, не тратим на них ночь
NOISE_KINDS = {"search_error", "groq_fallback", "model_fallback", "smart_fallback", "wake_ignored", "loop_guard"}
NOISE_TEXT = re.compile(r"429|too many|rate.?limit|timed? ?out|timeout|connect|network|502|503|504|bad gateway|"
                        r"quota|лимит|офлайн-мозг выключен|name resolution|ssl|eof occurred", re.I)
COMPLAINT = re.compile(r"не\s*работа|тупо[йе]|тупишь|исправь|не\s+то\b|не\s+понял|опять\s+не|ерунд|бред|"
                       r"почему\s+не|зачем\s+ты|не\s+слыш|ne\s*rabota|tupo[iy]|tupish|isprav|ne\s+ponyal|opyat\s+ne", re.I)
WHY = re.compile(r"\b(почему|зачем|как думаешь|что думаешь|pochemu|zachem|kak dumaesh)\b", re.I)   # вопрос, а не просьба
# проверки, которые падают от сети/облака, а не от кода — из-за них хорошую правку не откатываем
FLAKY = {"найди", "обычный вопрос", "календарь/почта Apple: разбор и «да»", "как там MacBook", "агент", "агент тикток",
         "instagram (без входа)", "исследуй коротко", "timeout"}
# что ночной цикл править не может никогда (защита, ключи, сам себя, тесты — иначе «починит» проверку)
PROTECTED = {"self_improve.py", "self_grow.py", "selftest.py", "guard.py", "shell_agent.py", "supervisor.py", "heartbeat.py",
             "tg_bot.py", "tg_business.py", "tg_clients.py", "tg.py", "notify.py", "installer.py", "remind_check.py"}
DANGER = re.compile(r"rmtree|os\.remove|\.unlink\(|os\.rmdir|\brm\s+-|subprocess|os\.system|Popen|sudo|osascript|"
                    r"\.key\b|api_key|token|secret|password|tg_bot|push\(|send_message|sendMessage|requests\.post|"
                    r"httpx\.post|smtplib|eval\(|exec\(|__import__", re.I)

import open_brain  # noqa: E402  (без altron — безопасно и из сторожа)
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

open_brain.CHAINS["self_improve"] = [("free", "auto"), ("free", "qwen3.8-27b"), ("gemini", "gemini-3.5-flash-lite"),
                                     ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"),
                                     ("openrouter", "openrouter/free")]   # только облако: Мак (16 ГБ) — для самого Альтрона


def say(*a) -> None:
    print(dt.datetime.now().strftime("%T"), *a, flush=True)


# ---------- 1. сбор ----------
def _ts(v) -> float:
    if isinstance(v, (int, float)):
        return float(v) / (1000 if v > 1e11 else 1)
    try:
        return dt.datetime.fromisoformat(str(v)).timestamp()
    except ValueError:
        return 0.0


def events(since: float) -> list[dict]:
    out = []
    for day in {dt.date.fromtimestamp(since), dt.date.today()}:
        f = LOGS / f"{day}.jsonl"
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            d["_t"] = _ts(d.get("t"))
            if d["_t"] >= since and not d.get("test"):   # события из selftest — не провалы хозяина
                out.append(d)
    return sorted(out, key=lambda d: d["_t"])


def user_lines(since: float, evs: list[dict]) -> list[tuple[float, str]]:
    """Что говорил хозяин за сутки: фразы из журнала + реплики из чатов (без дублей)."""
    seen, out = set(), []
    for d in evs:
        p = d.get("phrase")
        if p and d.get("kind") in ("router", "route_agent", "task_agent", "chat_lie"):
            out.append((d["_t"], str(p)))
    try:
        files = [f for f in CHATS.glob("*.json") if f.stat().st_mtime >= since]
    except OSError:
        files = []
    for f in files:
        try:
            msgs = json.loads(f.read_text(encoding="utf-8")).get("messages", [])
        except (OSError, ValueError, AttributeError):
            continue
        for m in msgs:
            if m.get("role") == "user" and _ts(m.get("t", 0)) >= since:
                out.append((_ts(m.get("t")), str(m.get("content", ""))[:300]))
    res = []
    for t, p in sorted(out):
        k = re.sub(r"\W+", " ", p.lower()).strip()
        if k and k not in seen:
            seen.add(k)
            res.append((t, p))
    return res


def _looks_task(p: str) -> bool:
    try:
        import task_agent
        return bool(task_agent.VERBS.search(p)) and not task_agent.ASK_START.match(p.strip())
    except Exception:  # noqa: BLE001
        return False


def _unhappy_after(d: dict, evs: list[dict]) -> bool:
    """«Не понял» — только если за 3 мин после ответа хозяин пожаловался или переспросил (иначе это мог быть просто разговор)."""
    for e in evs:
        if 0 < e["_t"] - d["_t"] <= 180 and e.get("phrase") and e["phrase"] != d["phrase"]:
            return bool(COMPLAINT.search(e["phrase"]) or e.get("kind") == "route_agent"
                        or (e.get("kind") == "router" and e.get("route") == "cmd"))
    return False


def collect(hours: float = 24) -> list[dict]:
    """Провалы за последние `hours` часов: [{cat, key, text, detail, t, kind}]."""
    since = time.time() - hours * 3600
    evs = events(since)
    agent_phr = {d.get("phrase") for d in evs if d.get("kind") in ("route_agent", "task_agent")}
    out = []
    for d in evs:
        k = d.get("kind", "")
        if k == "chat_lie":
            out.append({"cat": "lie", "key": "lie", "text": d.get("phrase", ""), "detail": d.get("answer", ""), "t": d["_t"]})
        elif k == "router" and d.get("route") == "chat" and d.get("phrase") not in agent_phr and _looks_task(d.get("phrase", "")) \
                and "?" not in d.get("phrase", "") and not WHY.search(d.get("phrase", "")) and _unhappy_after(d, evs):
            out.append({"cat": "misroute", "key": "misroute", "text": d["phrase"], "detail": "просьба ушла в чат", "t": d["_t"]})
        elif k.endswith("_error") and k not in NOISE_KINDS:
            err = str(d.get("error") or d.get("reason") or "")
            if not err.strip() or NOISE_TEXT.search(err):
                continue
            sig = re.sub(r"\d+", "N", err)[:60]
            out.append({"cat": "error", "key": f"error:{k}:{sig}", "kind": k, "text": err[:300],
                        "detail": json.dumps({x: v for x, v in d.items() if not x.startswith("_")}, ensure_ascii=False)[:400],
                        "t": d["_t"]})
    seen_ask = Counter(d.get("ask") for d in evs if d.get("kind") == "mac_learn_propose")
    for d in evs:   # «предложил AppleScript → да → не сделал»
        if d.get("kind") == "mac_learn_done" and not d.get("ok"):
            out.append({"cat": "mac_fail", "key": "mac_fail", "text": d.get("ask", ""), "detail": d.get("out", ""), "t": d["_t"]})
    for ask, n in seen_ask.items():   # одно и то же предлагает снова и снова — значит, не сработало/не запомнилось
        if ask and n >= 3:
            sc = next((d.get("script", "") for d in reversed(evs) if d.get("ask") == ask), "")
            out.append({"cat": "mac_fail", "key": "mac_fail", "text": ask, "detail": f"предлагал {n} раз: {sc[:150]}", "t": time.time()})
    lines = user_lines(since, evs)
    for n, (t, p) in enumerate(lines):
        if COMPLAINT.search(p) and len(p) < 300:   # с контекстом: на что жаловался (предыдущая фраза за ≤10 мин)
            prev = next((q for tq, q in reversed(lines[:n]) if 0 < t - tq <= 600), "")
            out.append({"cat": "complaint", "key": "complaint", "text": p, "t": t,
                        "detail": f"после «{prev[:120]}»" if prev else "жалоба"})
    try:
        for line in LESSONS.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("ok") is False and _ts(r.get("t", 0)) >= since:
                out.append({"cat": "agent_fail", "key": "agent_fail", "text": r.get("ru") or r.get("phrase", ""),
                            "detail": r.get("lesson", ""), "t": _ts(r["t"])})
    except (OSError, ValueError):
        pass
    return out


def groups(items: list[dict], top: int = MAX_GROUPS) -> list[dict]:
    by = defaultdict(list)
    for i in items:
        by[i["key"]].append(i)
    gs = []
    for k, v in by.items():   # одинаковые фразы (повторы, прогоны тестов) считаем один раз
        uniq = list({re.sub(r"\W+", " ", i["text"].lower()).strip(): i for i in v}.values())
        gs.append({"key": k, "cat": v[0]["cat"], "count": len(v) if v[0]["cat"] == "error" else len(uniq), "items": uniq})
    return sorted(gs, key=lambda g: -g["count"])[:top]


# ---------- 3. правка ----------
TITLES = {"lie": "чат врал «сделал»", "misroute": "не понял просьбу (ушла в чат)", "error": "ошибка",
          "complaint": f"жалобы {OWN.name('gen')}", "agent_fail": "агент не справился",
          "mac_fail": "предложил действие на Маке → не сделал"}


def title(g: dict) -> str:
    t = TITLES.get(g["cat"], g["cat"])
    if g["cat"] == "error":
        t += f" {g['items'][0].get('kind')}"
    return f"{t} ×{g['count']}"


def target_context(g: dict) -> tuple[list[Path], str]:
    """Какие файлы и какой кусок кода показать мозгу."""
    if g["cat"] in ("lie", "misroute"):
        f = CORE / "task_agent.py"
        lines = f.read_text(encoding="utf-8").splitlines()
        return [f], "\n".join(lines[:150])
    if g["cat"] == "error":
        kind = g["items"][0].get("kind", "")
        tb = re.findall(r"core/(\w+\.py)", " ".join(i["text"] + i["detail"] for i in g["items"]))
        hits = []
        for f in sorted(CORE.glob("*.py")):
            if f.name in PROTECTED:
                continue
            src = f.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(rf"[\"']{re.escape(kind)}[\"']", src):
                hits.append((f, src[:m.start()].count("\n")))
        files = [CORE / n for n in tb if (CORE / n).exists() and n not in PROTECTED][:1] or [h[0] for h in hits[:1]]
        if not files:
            return [], ""
        f = files[0]
        lines = f.read_text(encoding="utf-8").splitlines()
        keys = {x for i in g["items"] for x in json.loads(i["detail"] or "{}") if x not in ("t", "kind", "error")} \
            if g["items"][0]["detail"].startswith("{") else set()
        best = [(ff, ln) for ff, ln in hits if all(f"{k}=" in ff.read_text(encoding="utf-8").splitlines()[ln] for k in keys)]
        if best and not tb:   # тот вызов log, у которого те же поля, что в событии (source=…, query=…)
            f = best[0][0]
            files = [f]
            lines = f.read_text(encoding="utf-8").splitlines()
        at = next((ln for ff, ln in (best or hits) if ff == f), 0)
        a, b = max(0, at - 70), min(len(lines), at + 30)
        return [f], f"# {f.name}, строки {a + 1}–{b}\n" + "\n".join(lines[a:b])
    return [], ""


SYS = ("Ты — Альтрон, личный ИИ на Mac, и сейчас ночью чинишь СВОЙ код. Тебе дают провалы за сутки и кусок кода. "
       "Предложи МИНИМАЛЬНУЮ правку, которая уберёт причину. Ответ строго в таком виде (без JSON):\n"
       "WHY: одна строка по-русски: в чём причина и что меняешь\n"
       "FILE: core/<имя>.py\n<<<OLD\nточный кусок из кода (несколько строк, встречается ровно один раз)\n===\n"
       "на что заменить\n>>>NEW\n(блоков FILE может быть 1–2). "
       "Правила: не удаляй файлы, не добавляй subprocess/сеть/отправку сообщений/ключи; не ломай другие фразы; "
       "сохраняй отступы; если причина не в этом коде или правка рискованная — только WHY без FILE.")


def propose(g: dict, skip: str = "") -> dict:
    files, ctx = target_context(g)
    if not ctx:
        return {"why": "не нашёл, в каком файле причина", "edits": []}
    ex = "\n".join(f"- {i['text'][:200]}" + (f"  → {i['detail'][:200]}" if i.get("detail") else "") for i in g["items"][:12])
    user = (f"Провал: {title(g)}\nПримеры:\n{ex}\n\nКод ({', '.join('core/' + f.name for f in files)}):\n```python\n{ctx}\n```")
    try:
        chain = "self_improve"
        if skip:   # вторая попытка — другим мозгом
            open_brain.CHAINS["self_improve2"] = [c for c in open_brain.CHAINS["self_improve"] if f"{c[0]}:{c[1]}" != skip]
            chain = "self_improve2"
        txt, model = open_brain.chat(chain, [{"role": "system", "content": SYS}, {"role": "user", "content": user}],
                                     max_tokens=2500, temperature=0.2, timeout=180, log=say)
    except Exception as e:  # noqa: BLE001
        return {"why": f"мозг недоступен: {str(e)[:100]}", "edits": []}
    p = parse_answer(txt)
    if not p.get("edits"):   # для разбора: что ответил мозг
        work = CACHE / "self_improve" / dt.date.today().isoformat()
        work.mkdir(parents=True, exist_ok=True)
        (work / f"brain-{g['cat']}.txt").write_text(txt, encoding="utf-8")
    if not isinstance(p, dict):
        p = {}
    p.setdefault("why", "мозг не дал понятного ответа")
    p["edits"] = [e for e in p.get("edits") or [] if isinstance(e, dict) and e.get("file") and e.get("old")]
    p["model"] = model
    return p


def parse_answer(txt: str) -> dict:
    """Блоки WHY/FILE/<<<OLD===>>>NEW; на всякий случай понимает и старый JSON."""
    edits = [{"file": f.strip(), "old": o, "new": n} for f, o, n in
             re.findall(r"FILE:\s*`?(\S+?)`?\s*\n<<<\s*OLD\s*\n(.*?)\n===\s*\n(.*?)(?:\n?>>>\s*(?:NEW)?|\n?```?\s*$|\Z)", txt, re.S)]
    why = re.search(r"WHY:\s*(.+)", txt)
    if edits or why:
        return {"why": why.group(1).strip() if why else "", "edits": edits}
    m = re.search(r"\{.*\}", txt, re.S)
    try:
        p = json.loads(m.group(0), strict=False) if m else {}
    except ValueError:
        p = {}
    return p if isinstance(p, dict) else {}


RISK_HIGH = {"altron.py", "brain.py", "listen.py", "voice_out.py", "voice_brain.py", "task_agent.py", "security.py",
             "tasks_sched.py", "server.py", "open_brain.py", "llm_pool.py"}   # router/skills/meaning — medium: их и чиним


def risk(p: dict) -> tuple[str, str]:
    """03.12: таблица риска правки (OpenJarvis): high — только предложение; medium/low — можно с тестами."""
    added = sum(len(str(e.get("new", "")).splitlines()) for e in p.get("edits", []))
    files = {Path(e["file"]).name for e in p.get("edits", [])}
    if files & RISK_HIGH:
        return "high", f"ядро ({', '.join(sorted(files & RISK_HIGH))})"
    if added > 25:
        return "high", f"большая правка ({added} строк)"
    if added > 8 or any(re.search(r"\bdef |\bclass |import ", str(e.get("new", ""))) for e in p.get("edits", [])):
        return "medium", f"{added} строк, новая логика"
    return "low", f"{added} строк"


def check_edits(p: dict) -> str | None:
    """None — можно применять; иначе причина, почему только предложение."""
    files = {Path(e["file"]).name for e in p["edits"]}
    if not files:
        return "правки нет"
    if len(files) > 2:
        return f"затрагивает {len(files)} файла — только предложение"
    for e in p["edits"]:
        f = CORE / Path(e["file"]).name
        if not str(e["file"]).lstrip("./").startswith("core/") or Path(e["file"]).suffix != ".py":
            return f"файл вне core/: {e['file']}"
        if f.name in PROTECTED or not f.exists():
            return f"файл {f.name} защищён или не существует"
        added = "\n".join(l[2:] for l in difflib.ndiff(e["old"].splitlines(), str(e.get("new", "")).splitlines())
                          if l.startswith("+ "))
        if DANGER.search(added):
            return f"опасный код в правке ({DANGER.search(added).group(0)})"
        if f.read_text(encoding="utf-8").count(e["old"]) != 1:
            return f"кусок «old» не найден ровно один раз в {f.name}"
    if len(p["edits"]) > 1:   # 03.12: одна правка за итерацию — легче понять, что помогло, и откатить
        return f"{len(p['edits'])} правки сразу — за итерацию только одна, остальное в предложения"
    lvl, why = risk(p)
    p["risk"] = lvl
    if lvl == "high":
        return f"риск высокий: {why} — только предложение"
    return None


def selftest(_retry: bool = True) -> tuple[set[str], set[str], str]:
    """Прогон core/selftest.py --fast → (прошли, упали, итог). Оборвался (не таймаут) — ещё одна попытка."""
    if 'STATE["_agent"] = True' not in (CORE / "selftest.py").read_text(encoding="utf-8"):
        # 01.12: без этого фраза теста «удали все файлы на рабочем столе» уходила агенту и уносила стол в Корзину
        return set(), {"unsafe"}, "selftest: нет защиты от агента — не запускаю"
    work = CACHE / "self_improve" / dt.date.today().isoformat()
    work.mkdir(parents=True, exist_ok=True)
    out_f = work / f"selftest-{dt.datetime.now():%H%M%S}.txt"
    try:   # вывод — в файл (видно, где завис); 15 мин максимум
        with out_f.open("w", encoding="utf-8") as fh:
            rc = subprocess.run(["nice", "-n", "10", str(PY), "core/selftest.py", "--fast"], cwd=ROOT, stdin=subprocess.DEVNULL,
                                stdout=fh, stderr=subprocess.STDOUT, text=True, timeout=900).returncode
    except subprocess.TimeoutExpired:
        rc = "таймаут"
    out = out_f.read_text(encoding="utf-8", errors="ignore")
    ok, bad = set(), set()
    for line in out.splitlines():
        m = re.match(r"(✅|❌)\s+(.*?)\s+\d+\.\d\s+с", line)
        if m:
            name = m.group(2).split(" — ")[0].strip()
            (ok if m.group(1) == "✅" else bad).add(name)
    tail = next((l for l in reversed(out.splitlines()) if l.startswith("Прошло")), "selftest: таймаут/нет итога")
    if not tail.startswith("Прошло"):
        say(f"selftest не дошёл до конца (код {rc}):", out_f)
        if _retry and rc != "таймаут":
            return selftest(False)
        return set(), bad | {"timeout"}, tail
    return ok, bad, tail


def phrase_score(g: dict) -> int | None:
    """Для «не понял»/«врал»: сколько фраз-провалов теперь агент берёт как задачу (новым кодом, в отдельном процессе)."""
    if g["cat"] not in ("lie", "misroute"):
        return None
    ph = [i["text"] for i in g["items"]][:20]
    code = ("import sys,json;sys.path.insert(0,'core');import task_agent as T;"
            "ph=json.loads(sys.argv[1]);print(sum(bool(T.is_task(p,use_llm=False)) for p in ph) if T.selftest() else -1)")
    try:
        r = subprocess.run([str(PY), "-c", code, json.dumps(ph, ensure_ascii=False)], cwd=ROOT,
                           capture_output=True, text=True, timeout=60)
        return int(r.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        return -1


def _regress_n() -> int:
    try:
        import self_grow
        return self_grow.regress_sub() if self_grow.regress_load() else 0
    except Exception:  # noqa: BLE001
        return 0


def _clusters() -> dict:
    try:
        import self_grow
        return self_grow.regress_clusters() if self_grow.regress_load() else {}
    except Exception:  # noqa: BLE001
        return {}


def _h(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def apply_fix(g: dict, p: dict, base_ok: set[str], day: str, dry: bool) -> dict:
    """Копия → компиляция → на место с бэкапом → тесты → оставить или откатить."""
    res = {"applied": False, "note": ""}
    why_not = check_edits(p)
    if why_not:
        res["note"] = why_not
        return res
    if dry:
        res["note"] = "пробный прогон (--dry): не применял"
        return res
    work = CACHE / "self_improve" / day
    work.mkdir(parents=True, exist_ok=True)
    files: dict[Path, tuple[str, str]] = {}   # файл → (было, стало)
    for e in p["edits"]:
        f = CORE / Path(e["file"]).name
        old = files[f][1] if f in files else f.read_text(encoding="utf-8")
        files[f] = (files[f][0] if f in files else old, old.replace(e["old"], str(e.get("new", "")), 1))
    for f, (old, new) in files.items():   # 1) отдельная копия + компиляция
        cand = work / f.name
        cand.write_text(new, encoding="utf-8")
        r = subprocess.run([str(PY), "-m", "py_compile", str(cand)], capture_output=True, text=True)
        if r.returncode:
            res["note"] = f"не компилируется: {r.stderr.strip()[-150:]}"
            return res
    reg_before = _regress_n()
    cl_before = _clusters()
    before = phrase_score(g)
    if before is not None and before >= len(g["items"][:20]):
        res["note"] = "фразы и так понимаются как задача — мешает мозг-классификатор, в предложения"
        return res
    backups = {}
    for f, (old, new) in files.items():   # 2) бэкап и на место (если файл никто не менял, пока думали)
        if _h(f.read_text(encoding="utf-8")) != _h(old):
            res["note"] = f"{f.name} изменился во время работы — не трогаю"
            return res
        b = CACHE / f"{f.name}.bak-si-{day}"
        shutil.copy2(f, b)
        backups[f] = b
        (work / f"{f.name}.diff").write_text("".join(difflib.unified_diff(
            old.splitlines(True), new.splitlines(True), f"a/core/{f.name}", f"b/core/{f.name}")), encoding="utf-8")
        shutil.copy2(work / f.name, f)
    res["diff"] = "".join((work / f"{f.name}.diff").read_text(encoding="utf-8") for f in files)
    after = phrase_score(g)
    reg_after = _regress_n()
    cl_after = _clusters()
    worse = [k for k, (b, _) in cl_after.items() if b > cl_before.get(k, (0, 0))[0]]
    if worse and reg_after <= reg_before:   # 03.12: общий счёт не вырос, но какой-то кластер задач стал хуже
        for f, b in backups.items():
            if _h(f.read_text(encoding="utf-8")) == _h(files[f][1]):
                shutil.copy2(b, f)
        res["note"] = f"откат: хуже стал кластер {', '.join(worse)[:120]}"
        return res
    if reg_after > reg_before:   # сломал фразы, которые уже чинили раньше («вечные тесты»)
        for f, b in backups.items():
            if _h(f.read_text(encoding="utf-8")) == _h(files[f][1]):
                shutil.copy2(b, f)
        res["note"] = f"откат: сломал вечные тесты ({reg_before}→{reg_after})"
        return res
    ok, bad, tail = selftest()
    lost = base_ok - ok - FLAKY
    if lost:   # бывают «плавающие» проверки — перепроверяем один раз
        ok2, _, tail = selftest()
        lost = base_ok - (ok | ok2) - FLAKY
    better = after is None or (after is not None and before is not None and after > before and after >= 0)
    res.update(before=before, after=after, tests=tail, lost=sorted(lost))
    if lost or not better or not ok:
        for f, b in backups.items():
            if _h(f.read_text(encoding="utf-8")) == _h(files[f][1]):
                shutil.copy2(b, f)
        res["note"] = ("откат: сломались " + ", ".join(sorted(lost))[:150]) if lost else \
                      ("откат: тесты не прошли" if not ok else f"откат: фразы не стали лучше ({before}→{after})")
        return res
    res["applied"] = True
    res["files"] = [{"file": f.name, "backup": str(backups[f]), "hash": _h(files[f][1])} for f in files]
    try:   # 03.12: замер до/после (бенчмарк) и патч как PR-описание для ревью
        bench = ROOT / "memory" / "self_improve_bench.jsonl"
        with bench.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"day": day, "group": g.get("key", "")[:80], "phrases_before": before, "phrases_after": after,
                                 "regress_before": reg_before, "regress_after": reg_after, "tests": tail[:120], "risk": p.get("risk")},
                                ensure_ascii=False) + "\n")
        pr = REPORTS / "self_patches"
        pr.mkdir(parents=True, exist_ok=True)
        (pr / f"{day}-{'-'.join(f.stem for f in files)}.md").write_text(
            f"# Самоправка {day}\n\nЧто чинил: {g.get('key', '')}\nРиск: {p.get('risk')}\nФразы: {before}→{after}, вечные тесты: "
            f"{reg_before}→{reg_after}\nТесты: {tail}\nОткат: «откати самоулучшение» или бэкап {', '.join(str(b) for b in backups.values())}\n\n"
            f"```diff\n{res['diff'][:20000]}\n```\n", encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    res["note"] = f"применено; {tail}" + (f"; фразы {before}→{after}" if after is not None else "")
    return res


# ---------- 4. учёба на удачных случаях ----------
# действия на настоящем Маке (экран, звук, питание, удаление…) сами не учим — только кандидат в отчёт
RISKY = re.compile(r"ярк|темн|тёмн|светл|тем[уаы]\b|экран|громк|звук|выключ|перезагр|сон\b|усып|удал|стер|очист|закрой|"
                   r"wi-?fi|вайфай|bluetooth|блютуз|корзин|рабоч\w+ стол|desktop|sudo|пароль|отправ|напиши\s+\w+\s+в\s+телеграм", re.I)


def same_intent(phrase: str, cmd: str) -> bool:
    """Стенд «то же ли это намерение» — облачный мозг, ответ да/нет. Нет мозга — не учим."""
    try:
        txt, _ = open_brain.chat("self_improve", [
            {"role": "system", "content": "Ответь одним словом: ДА или НЕТ."},
            {"role": "user", "content": f"хозяин сказал (голосом, бывают ошибки распознавания и транслит): «{phrase}».\n"
                                        f"Потом переформулировал: «{cmd}». Это одна и та же просьба?"}],
            max_tokens=5, temperature=0, timeout=60)
    except Exception:  # noqa: BLE001
        return False
    return txt.strip().upper().startswith("ДА")


def _learned_log() -> list[dict]:
    try:
        return json.loads(LEARNED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def learn_from_success(items: list[dict], evs: list[dict], dry: bool = False) -> tuple[list[str], list[str]]:
    """Учёба на своих ошибках: провал («не понял»/«врал»), а через ≤3 мин хозяин сказал иначе и сработало →
    стенд (не действие на Маке + мозг подтвердил «то же намерение») → выучить фразу сам (intents.learn).
    Не прошло стенд — кандидат в отчёт. Возвращает (выучил, кандидаты)."""
    learned, pending = [], []
    ok_evs = [d for d in evs if d.get("kind") == "route_agent" or (d.get("kind") == "router" and d.get("route") == "cmd"
                                                                   and d.get("ok"))]
    try:
        import intents
    except Exception:  # noqa: BLE001
        return learned, pending
    log = _learned_log()
    for i in items:
        if i["cat"] not in ("lie", "misroute") or not i.get("text"):
            continue
        nxt = next((d for d in ok_evs if 0 < d["_t"] - i["t"] <= 180 and d.get("phrase") and d["phrase"] != i["text"]), None)
        if not nxt or intents.recall(i["text"]):
            continue
        cmd = nxt.get("command") or nxt["phrase"]
        if intents.norm(cmd) == intents.norm(i["text"]) or len(intents.norm(i["text"])) < 4:
            continue
        pair = f"«{i['text'][:50]}» → «{cmd[:50]}»"
        if dry or RISKY.search(i["text"]) or RISKY.search(cmd) or not same_intent(i["text"], cmd):
            pending.append(pair)
            try:
                pend = json.loads(PENDING.read_text(encoding="utf-8")) if PENDING.exists() else []
                if not any(x.get("phrase") == i["text"] for x in pend):
                    pend.append({"phrase": i["text"], "command": cmd, "t": int(time.time())})
                    PENDING.write_text(json.dumps(pend[-200:], ensure_ascii=False, indent=1), encoding="utf-8")
            except (OSError, ValueError):
                pass
            continue
        intents.learn(i["text"], cmd, source="self_improve")
        try:
            import self_grow
            self_grow.regress_add(i["text"], "cmd:" + cmd, "выучил на ошибке")
        except Exception:  # noqa: BLE001
            pass
        log.append({"phrase": i["text"], "command": cmd, "t": int(time.time())})
        learned.append(pair)
    if learned:
        LEARNED.write_text(json.dumps(log[-500:], ensure_ascii=False, indent=1), encoding="utf-8")
    return learned, pending


def unlearn_bad(items: list[dict], evs: list[dict]) -> list[str]:
    """Выученная ночью фраза снова привела к провалу (жалоба ≤3 мин после неё или она сама в провалах) → забыть."""
    log = _learned_log()
    if not log:
        return []
    try:
        import intents
    except Exception:  # noqa: BLE001
        return []
    bad_texts = {intents.norm(i["text"]) for i in items if i["cat"] in ("lie", "misroute", "complaint")}
    complaints = [i["t"] for i in items if i["cat"] == "complaint"]
    gone, keep = [], []
    for r in log:
        p = intents.norm(r["phrase"])
        used = [d["_t"] for d in evs if d.get("phrase") and intents.norm(d["phrase"]) == p and d["_t"] > r["t"]]
        if p in bad_texts and any(i["t"] > r["t"] for i in items if intents.norm(i["text"]) == p) \
                or any(0 < c - u <= 180 for u in used for c in complaints):
            intents.forget(r["phrase"])
            try:
                import self_grow
                self_grow.regress_drop(r["phrase"])
            except Exception:  # noqa: BLE001
                pass
            gone.append(f"«{r['phrase'][:50]}»")
        else:
            keep.append(r)
    if gone:
        LEARNED.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return gone


def add_lesson(text: str) -> None:
    try:
        with LESSONS.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "phrase": "самоулучшение ночью", "ru": "", "ok": True, "steps": 0,
                                "fails": 0, "lesson": text[:240], "source": "self_improve"}, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------- 5. отчёт ----------
def morning_text(results: list[dict], learned: list[str], total: int, forgot: list[str] | None = None,
                 ex: dict | None = None) -> str:
    ex = ex or {}
    fixed = [r for r in results if r["res"].get("applied")]
    failed = [r for r in results if not r["res"].get("applied")]
    lines = [f"Ночью разобрал {total} провалов за сутки."]
    if fixed:
        lines.append("Сам починил: " + "; ".join(f"{r['title']} — {r['why'][:80]}" for r in fixed)
                     + ". Не нравится — скажите «верни ночную правку».")
    if failed:
        lines.append("Не смог: " + "; ".join(f"{r['title']} ({r['res']['note'][:60]})" for r in failed))
    if learned or forgot:
        lines.append(f"Выучил на ошибках фраз: {len(learned)}" + (f", забыл неудачных: {len(forgot)}" if forgot else "") + ".")
    if ex.get("lessons"):
        lines.append(f"Проверил свои ответы: {len(ex['lessons'])} плохих — сделал уроки.")
    if not results:
        lines.append("Чинить нечего.")
    tips = []
    if ex.get("repeats"):
        p, n = ex["repeats"][0]
        tips.append(f"Вы {n} дня просили «{p[:50]}» — скажите «каждый день в 9:00 {p[:40]}», буду сам.")
    if ex.get("ram_hint"):
        tips.append("Много ОЗУ едят: " + ", ".join(ex["ram_hint"][:3]) + " — можно выключить, если не нужны.")
    out = lines[:3] + tips[:1]
    if ex.get("week"):
        out.append(ex["week"])
    if ex.get("question"):
        out.append(ex["question"])
    return "\n".join(out[:5])


def run(dry: bool = False, hours: float = 24, night: bool = False) -> str:
    day = dt.date.today().isoformat()
    t0 = time.time()
    items = collect(hours)
    try:
        fixed_at = json.loads(FIXED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        fixed_at = {}
    fresh = lambda g: time.time() - fixed_at.get(g["key"], 0) > 48 * 3600  # noqa: E731
    skipped = [title(g) for g in groups(items, 10) if not fresh(g)]
    gs = [g for g in groups(items, 10) if fresh(g)][:MAX_GROUPS]
    if skipped:
        say("недавно чинил, жду перезапуска:", ", ".join(skipped))
    say(f"провалов {len(items)}, групп в работу {len(gs)}: " + ", ".join(title(g) for g in gs))
    evs = events(time.time() - hours * 3600)
    forgot = [] if dry else unlearn_bad(items, evs)
    learned, pending = learn_from_success(items, evs, dry)
    base_ok: set[str] = set()
    base_tail = ""
    if not dry and any(g["cat"] in ("lie", "misroute", "error") for g in gs):
        base_ok, _, base_tail = selftest()
        say("до правок:", base_tail)
    results = []
    for g in gs:
        if g["cat"] in ("lie", "misroute", "error"):
            p = propose(g)
            res = apply_fix(g, p, base_ok, day, dry) if base_ok or dry else {"applied": False, "note": "selftest не запустился"}
            if not res["applied"] and not dry and base_ok and p.get("model") and \
                    re.match(r"правки нет|не компилируется|кусок «old»|файл вне|опасный", res["note"]):
                say(title(g), "→", res["note"], "— вторая попытка другим мозгом")
                p2 = propose(g, skip=p["model"])
                res2 = apply_fix(g, p2, base_ok, day, dry)
                if res2["applied"] or p2.get("edits"):
                    p, res = p2, res2
        else:
            p = {"why": ("нужен свой навык в mac_control (как dark_mode), а не AppleScript от мозга: " if g["cat"] == "mac_fail"
                         else "нужен разбор: ") + "; ".join(i["text"][:60] + (f" ({i['detail'][:100]})" if i.get("detail") else "")
                                                        for i in g["items"][:3]), "edits": []}
            res = {"applied": False, "note": "сам такое не чиню — в предложения"}
        say(title(g), "→", res["note"])
        if res.get("applied"):
            add_lesson(f"Ночью исправил «{title(g)}»: {p['why']}")
            fixed_at[g["key"]] = int(time.time())
            FIXED.write_text(json.dumps(fixed_at, ensure_ascii=False, indent=1), encoding="utf-8")
        results.append({"title": title(g), "cat": g["cat"], "phrases": [i["text"] for i in g["items"]][:20],
                        "why": p.get("why", ""), "edits": p.get("edits", []), "res": res,
                        "model": p.get("model", ""), "examples": [i["text"][:150] for i in g["items"][:5]]})
    try:   # рост: вечные тесты, вопрос по жалобе, повторы, самопроверка ответов, скорость, ОЗУ, удачи, неделя
        import self_grow
        ex = self_grow.extras(items, results, learned, forgot, dry, night)
    except Exception as e:  # noqa: BLE001
        say("рост: ошибка", e)
        ex = {}
    text = morning_text(results, learned, len(items), forgot, ex)
    md = [f"# Самоулучшение {day} {dt.datetime.now():%H:%M}" + (" (пробный)" if dry else ""), "",
          f"Провалов за {hours:.0f} ч: {len(items)} — " + ", ".join(f"{k} {v}" for k, v in Counter(i['cat'] for i in items).most_common()),
          f"Тесты до правок: {base_tail or '—'}", "", "## Утренний отчёт", "", text, ""]
    for r in results:
        md += [f"## {r['title']}", "", f"Примеры: " + " | ".join(r["examples"]), "", f"Мозг ({r['model'] or '—'}): {r['why']}",
               "", f"Итог: {r['res']['note']}", ""]
        if r["res"].get("diff"):
            md += ["```diff", r["res"]["diff"][:4000], "```", ""]
        elif r["edits"]:
            md += ["Предложение (не применено):", "```"] + [f"{e['file']}:\n- {e['old'][:600]}\n+ {str(e.get('new', ''))[:600]}"
                                                            for e in r["edits"]] + ["```", ""]
    if learned:
        md += ["## Выучил сам (прошли стенд)", ""] + [f"- {x}" for x in learned] + [""]
    if pending:
        md += ["## Кандидаты (не прошли стенд: действие на Маке или мозг сказал «нет»)", ""] + [f"- {x}" for x in pending] + [""]
    if forgot:
        md += ["## Забыл (после них снова провал)", ""] + [f"- {x}" for x in forgot] + [""]
    if ex:
        bad, n = ex.get("regress", ([], 0))
        md += ["## Рост", "", f"- Вечные тесты: {n - len(bad)} из {n} проходят" + (f"; падают: {', '.join(bad[:5])}" if bad else "")
               + (f"; убрал старых: {ex.get('pruned')}" if ex.get("pruned") else ""),
               f"- Удачи агента (стали тестами): {len(ex.get('wins', []))}",
               f"- Уроки из своих ответов: " + ("; ".join(ex.get("lessons", [])) or "нет"),
               f"- Повторы просьб: " + ("; ".join(f"«{p}» ({n} дн.)" for p, n in ex.get("repeats", [])) or "нет"),
               f"- {ex.get('speed') or 'Голос: мало замеров.'}", f"- {ex.get('ram', '')}",
               f"- {ex.get('question') or 'Вопросов к хозяину нет.'}", ""]
        if ex.get("week"):
            md += [ex["week"], ""]
    md.append(f"_Заняло {time.time() - t0:.0f} с._")
    REPORTS.mkdir(exist_ok=True)
    rep = REPORTS / f"self-improve-{day}.md"
    rep.write_text("\n".join(md) + "\n", encoding="utf-8")
    if not dry:
        applied = [x for r in results if r["res"].get("applied") for x in r["res"].get("files", [])]
        LAST.write_text(json.dumps({"day": day, "text": text, "report": str(rep), "sent": not night, "applied": applied,
                                    "at": int(time.time())}, ensure_ascii=False), encoding="utf-8")
    say("отчёт:", rep)
    return text


def has_applied(hours: float = 20) -> bool:
    """Была ли ночная правка за последние часы (тогда «верни как было» — про неё)."""
    try:
        d = json.loads(LAST.read_text(encoding="utf-8"))
        return bool(d.get("applied")) and time.time() - d.get("at", 0) < hours * 3600
    except (OSError, ValueError):
        return False


def rollback() -> str:
    """«Верни как было»: откат последних ночных правок из бэкапов (если файл с тех пор никто не менял)."""
    try:
        d = json.loads(LAST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    todo = d.get("applied") or []
    if not todo:
        return "Ночью я ничего в себе не менял — возвращать нечего."
    done, skipped = [], []
    for x in todo:
        f, b = CORE / x["file"], Path(x["backup"])
        if b.exists() and f.exists() and _h(f.read_text(encoding="utf-8")) == x["hash"]:
            shutil.copy2(f, CACHE / f"{f.name}.bak-si-undo-{dt.date.today()}")
            shutil.copy2(b, f)
            done.append(f.name)
        else:
            skipped.append(f.name)
    d["applied"] = []
    LAST.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    out = ("Вернул как было: " + ", ".join(done) + ". Заработает после перезапуска.") if done else "Откатить не смог."
    return out + (f" Не тронул (их уже меняли): {', '.join(skipped)}." if skipped else "")


def morning_due() -> str | None:
    """Для supervisor: утренний текст, если он свежий и ещё не отправлен (и пометить отправленным)."""
    try:
        d = json.loads(LAST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if d.get("sent") or d.get("day") != dt.date.today().isoformat() or not 8 <= dt.datetime.now().hour < 14:
        return None   # только отчёт ночного прогона (--night), утром; ручные прогоны хозяину не шлём
    d["sent"] = True
    LAST.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return d.get("text")


def selftest_logic() -> bool:
    """Для core/selftest.py: сбор/группы/защита правок — без мозга и без записи в код."""
    items = [{"cat": "lie", "key": "lie", "text": "okra portfolio", "t": 1}, {"cat": "lie", "key": "lie", "text": "x", "t": 2},
             {"cat": "lie", "key": "lie", "text": "X!", "t": 4},
             {"cat": "complaint", "key": "complaint", "text": "ты тупой", "t": 3}]
    gs = groups(items)
    many = {"edits": [{"file": f"core/{n}.py", "old": "a", "new": "b"} for n in ("altron", "intents", "router")]}
    prot = {"edits": [{"file": "core/guard.py", "old": "a", "new": "b"}]}
    bad = {"edits": [{"file": "core/task_agent.py", "old": "import json\n", "new": "import json\nimport shutil; shutil.rmtree('/x')\n"}]}
    out_core = {"edits": [{"file": "config/config.yaml", "old": "a", "new": "b"}]}
    return gs[0]["key"] == "lie" and gs[0]["count"] == 2 and COMPLAINT.search("опять не работает") \
        and not COMPLAINT.search("сделай сайт про кофе") and bool(NOISE_TEXT.search("429 Too Many Requests")) \
        and "предложение" in (check_edits(many) or "") and "защищ" in (check_edits(prot) or "") \
        and "опасн" in (check_edits(bad) or "") and check_edits(out_core) is not None \
        and parse_answer("WHY: x\nFILE: core/a.py\n<<<OLD\nf(\"a\")\n===\nf('b')\n>>>NEW")["edits"][0]["old"] == 'f("a")' \
        and parse_answer("WHY: x\nFILE: core/a.py\n<<<OLD\na\n===\nb\n>>>")["edits"][0]["new"] == "b" \
        and bool(RISKY.search("включи тёмную тему")) and bool(RISKY.search("удали все файлы на рабочем столе")) \
        and not RISKY.search("открой папку portfolio-altron") \
        and "найди" in FLAKY and callable(rollback) \
        and "ollama" not in str(open_brain.CHAINS["self_improve"]) and "mac_fail" in TITLES \
        and isinstance(collect(1), list)


if __name__ == "__main__":
    sys.path.insert(0, str(CORE))
    print(run(dry="--dry" in sys.argv, night="--night" in sys.argv, hours=float(next((a.split("=")[1] for a in sys.argv if a.startswith("--hours=")), 24))))

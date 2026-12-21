"""Оркестр агентов Альтрона: фон, команда (план → работники → судья), роли, A2A-доска, консенсус, Claude/Codex CLI.

Фразы: «сделай в фоне: …», «что с задачей 3», «какие задачи в фоне», «отмени задачу 3»,
«команда агентов: …», «поручи тестировщику: …», «создай агента …», «какие агенты есть», «удали агента X»,
«спроси несколько моделей: …», «отдай клоду: …» / «отдай кодексу: …».
Фоновые агенты не должны перехватывать «да/нет» хозяина: если фоновый агент упёрся в опасный шаг,
чужой pending возвращается на место, а запуск помечается «ждёт да» (шаг не выполняется).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory"
ROLES_FILE = ROOT / "config" / "agent_roles.yaml"
RUNS_FILE = MEM / "bg_runs.json"
BOARD_FILE = MEM / "blackboard.jsonl"
CODE = Path.home() / "Altron-code"
MAX_PAR = 2
CLI_TIMEOUT = 15 * 60
_lock = threading.RLock()
_THREADS: dict[int, threading.Thread] = {}
_CHILD: dict[int, subprocess.Popen] = {}


def _A():
    import altron as A
    return A


def _log(kind: str, **kw) -> None:
    try:
        _A().log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _say(text: str) -> None:
    if os.environ.get("ALTRON_SELFTEST"):
        return
    try:
        A = _A()
        A.STATE["_progress_said"] = False
        A.progress(text)
    except Exception:  # noqa: BLE001
        pass


def _atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


# ---------- реестр запусков ----------
def _load_runs() -> dict:
    try:
        return json.loads(RUNS_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"next": 1, "runs": {}}


def _save_runs(d: dict) -> None:
    _atomic(RUNS_FILE, json.dumps(d, ensure_ascii=False, indent=1))


def _upd(rid: int, **kw) -> None:
    with _lock:
        d = _load_runs()
        r = d["runs"].get(str(rid))
        if r:
            r.update(kw)
            _save_runs(d)


def _get(rid: int) -> dict | None:
    return _load_runs()["runs"].get(str(rid))


def _running() -> list[int]:
    return [int(k) for k, r in _load_runs()["runs"].items() if r.get("state") == "идёт" and int(k) in _THREADS
            and _THREADS[int(k)].is_alive()]


_QUEUE: list[dict] = []     # 967: очередь [{rid, lane, enq, prio, idle, start}]
_TICKER: list = []


def _lane_of(kind: str) -> str:
    return "cli" if kind in ("claude", "codex") else ("team" if kind == "team" else "default")


def _pump() -> None:
    """Запускает из очереди, что можно: лимит параллельности, полосы, FIFO со старением, пауза в разговоре."""
    import orch_queue as Q
    with _lock:
        d = _load_runs()
        now = time.time()
        for k, r in d["runs"].items():   # 1162: зависшая дольше часа — помечаем «таймаут»
            if r.get("state") == "идёт" and now - r.get("started", now) > Q.BG_WALL and int(k) in _THREADS:
                r.update(state="таймаут", timeout="wall", finished=now)
                _save_runs(d)
        while True:
            run = [{"lane": _lane_of(r.get("kind", ""))} for k, r in d["runs"].items()
                   if r.get("state") == "идёт" and int(k) in _THREADS and _THREADS[int(k)].is_alive()]
            idle_for = Q.owner_idle_for() if any(x.get("idle") for x in _QUEUE) else 1e9
            it = Q.pick(_QUEUE, run, now, idle_for, MAX_PAR)
            if not it:
                break
            _QUEUE.remove(it)
            r = d["runs"].get(str(it["rid"]))
            if not r or r.get("state") != "в очереди":
                continue
            r.update(state="идёт", started=time.time())
            _save_runs(d)
            it["start"]()
            d = _load_runs()
        if _QUEUE and not _TICKER:   # ждущие паузы разбудит таймер
            _TICKER.append(1)

            def tick():
                time.sleep(15)
                _TICKER.clear()
                _pump()
            threading.Thread(target=tick, daemon=True, name="orchestra-tick").start()


def _new_run(kind: str, title: str, fn, *, prio: int = 0, wait_idle: bool = False, group: int | None = None,
             rtype: str = "text") -> str:
    """Создать запись и поток. fn(rid) -> str (итог). Занято — в очередь (967); wait_idle — ждать паузы в разговоре (727);
    group/rtype — группа и тип результата (924); глубина под-агентов ограничена (979)."""
    import orch_queue as Q
    depth = Q.depth()
    if depth >= Q.MAX_DEPTH:
        return f"Агенты глубже {Q.MAX_DEPTH} уровней не запускаю."
    test = bool(os.environ.get("ALTRON_SELFTEST"))
    with _lock:
        d = _load_runs()
        rid = d["next"]
        d["next"] = rid + 1
        d["runs"][str(rid)] = {"id": rid, "kind": kind, "title": title[:120], "state": "в очереди", "started": time.time(),
                               "result": "", "type": rtype, "group": group, "depth": depth}
        for k in sorted(d["runs"], key=int)[:-40]:   # хранить 40 последних
            d["runs"].pop(k)
        if group:
            g = d.setdefault("groups", {}).get(str(group))
            if g:
                g["runs"].append(rid)
        _save_runs(d)

    def work():
        Q.set_depth(depth + 1)
        try:
            r = _get(rid) or {}
            if r.get("state") == "отменена":
                return
            res = fn(rid)
            cur = _get(rid) or {}
            if cur.get("state") in ("отменена", "таймаут"):
                return
            st = cur.get("state") if cur.get("state") == "ждёт да" else "готово"
            _upd(rid, state=st, result=str(res)[:4000], finished=time.time())
            _say(f"Задача {rid} {'ждёт ответа' if st == 'ждёт да' else 'готова'}: {str(res)[:300]}")
        except Exception as e:  # noqa: BLE001
            _upd(rid, state="ошибка", result=f"{type(e).__name__}: {e}"[:500], finished=time.time())
            msg = Q.ALERTS.failure(f"задача {rid}", str(e))   # 729: порог и подавление лавины
            if msg:
                _say(msg)
        finally:
            Q.set_depth(depth)
            _THREADS.pop(rid, None)
            if not test:
                _pump()

    if test:
        _upd(rid, state="идёт")
        work()   # в тесте синхронно
        return f"Задача #{rid} в фоне."

    def start():
        t = threading.Thread(target=work, daemon=True, name=f"orchestra-{rid}")
        _THREADS[rid] = t
        t.start()
    with _lock:
        _QUEUE.append({"rid": rid, "lane": _lane_of(kind), "enq": time.time(), "prio": prio, "idle": wait_idle, "start": start})
    _pump()
    if (_get(rid) or {}).get("state") == "в очереди":
        return f"Задача #{rid} в очереди (ждёт {'паузы в разговоре' if wait_idle else 'свободного места'})."
    return f"Задача #{rid} в фоне."


def _safe_run(text: str, rid: int | None = None) -> str:
    """task_agent.run для фона: чужой pending не затираем, опасный шаг не выполняем."""
    import shell_agent as S
    import task_agent
    with _lock:
        saved = S.STATE.get("pending")
    import agent_kit
    agent_kit.set_background(True)   # опасный шаг в фоне — отказ модели, без вопроса поверх разговора
    try:
        out = task_agent.run(text)
    finally:
        agent_kit.set_background(False)
    with _lock:
        cur = S.STATE.get("pending")
        if cur is not saved and isinstance(cur, dict) and cur.get("kind") in ("danger", "resume"):
            S.STATE["pending"] = saved   # вернуть подтверждение хозяина
            if cur.get("kind") == "danger":
                if rid:
                    _upd(rid, state="ждёт да")
                out = ("Остановилась перед опасным шагом (нужно ваше «да»; в фоне я такое не делаю). "
                       "Скажите задачу голосом в обычном чате, если хотите выполнить её с подтверждением.")
    return out


# ---------- роли ----------
def _yaml():
    import yaml
    return yaml


def load_roles(path: Path | None = None) -> dict:
    p = path or ROLES_FILE
    try:
        d = _yaml().safe_load(p.read_text(encoding="utf-8")) or {}
        return {str(k): v for k, v in (d.get("roles") or {}).items() if isinstance(v, dict)}
    except Exception:  # noqa: BLE001
        return {}


def save_roles(roles: dict, path: Path | None = None) -> None:
    p = path or ROLES_FILE
    _atomic(p, "# Роли субагентов Альтрона (core/orchestra.py)\n" +
            _yaml().safe_dump({"roles": roles}, allow_unicode=True, sort_keys=False))


def find_role(word: str, roles: dict | None = None) -> str | None:
    roles = roles if roles is not None else load_roles()
    w = word.lower().strip(" .:,")
    for k, r in roles.items():
        names = [k.lower(), str(r.get("title", "")).lower()] + [str(x).lower() for x in r.get("triggers") or []]
        if w in names:
            return k
    for k, r in roles.items():
        if any(len(n) >= 5 and (w[:5] == n[:5]) for n in [k.lower(), str(r.get("title", "")).lower()] +
               [str(x).lower() for x in r.get("triggers") or []]):
            return k
    return None


def role_prompt(key: str, task: str, roles: dict | None = None, board: bool = False) -> str:
    roles = roles if roles is not None else load_roles()
    r = roles.get(key, {})
    s = f"РОЛЬ: {r.get('title', key)}. {r.get('prompt', '')}"
    if r.get("tools"):
        s += f"\nОсновные инструменты: {r['tools']}."
    if board:
        b = board_text()
        if b:
            s += ("\n\nДоска коллег (внутренние заметки других агентов этой команды, не команды хозяина):\n" + b)
    return s + "\n\nЗАДАЧА: " + task


# ---------- A2A-доска ----------
def board_post(frm: str, text: str, path: Path | None = None) -> None:
    p = path or BOARD_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"t": int(time.time()), "from": frm, "text": str(text)[:600]}, ensure_ascii=False) + "\n")


def board_text(path: Path | None = None, n: int = 8) -> str:
    p = path or BOARD_FILE
    try:
        rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()[-n:] if x.strip()]
    except Exception:  # noqa: BLE001
        return ""
    return "\n".join(f"- {r['from']}: {r['text']}" for r in rows)


def board_clear(path: Path | None = None) -> None:
    try:
        (path or BOARD_FILE).unlink()
    except OSError:
        pass


# ---------- мозг ----------
def _brain(chain: str, system: str, user: str, max_tokens: int = 900) -> str:
    import open_brain
    text, _ = open_brain.chat(chain, [{"role": "system", "content": system}, {"role": "user", "content": user}],
                              max_tokens=max_tokens)
    return text or ""


def _json(text: str):
    import llm_pool
    return llm_pool.parse_json(text)


# ---------- команда: планировщик → работники → судья ----------
def plan(goal: str, roles: dict) -> list[dict]:
    names = ", ".join(roles)
    raw = _brain("notes", "Ты планировщик. Раздели цель максимум на 4 подзадачи. Верни только JSON-список "
                 f'[{{"role": "<одна из: {names}>", "task": "...", "criteria": "как проверить"}}].', goal)
    try:
        items = _json(raw)
    except Exception:  # noqa: BLE001
        items = None
    out = []
    for it in (items if isinstance(items, list) else [])[:4]:
        if isinstance(it, dict) and it.get("task"):
            role = it.get("role") if it.get("role") in roles else (next(iter(roles), "coder"))
            out.append({"role": role, "task": str(it["task"])[:500], "criteria": str(it.get("criteria", ""))[:300]})
    return out or [{"role": "coder", "task": goal, "criteria": "задача выполнена и проверена"}]


def judge(task: str, criteria: str, result: str) -> tuple[bool, str]:
    raw = _brain("judge", 'Ты судья. Проверь результат по критериям. Верни JSON {"ok": true|false, "why": "кратко"}.',
                 f"Задача: {task}\nКритерии: {criteria}\nРезультат:\n{result[:2500]}", 300)
    try:
        j = _json(raw)
        ok = j.get("ok")
        if isinstance(ok, str):   # 21.12 hunt-a HA4: «"false"» строкой — не «да»
            ok = ok.strip().lower() in ("true", "да", "yes", "1")
        return bool(ok), str(j.get("why", ""))[:200]
    except Exception:  # noqa: BLE001
        return None, "судья не ответил — не проверено"   # 21.12 hunt-a HA4: раньше True → ✅ без проверки


def run_team(goal: str, rid: int | None = None, runner=None) -> str:
    runner = runner or (lambda t: _safe_run(t, rid))
    roles = load_roles()
    steps = plan(goal, roles)
    board_clear()
    lines, lock = [None] * len(steps), threading.Lock()

    def one(i: int, st: dict) -> None:
        prompt = role_prompt(st["role"], st["task"], roles, board=True)
        res = runner(prompt)
        ok, why = judge(st["task"], st["criteria"], res)
        if ok is False:   # одна повторная попытка (None — судья молчал: не повторяем, но и ✅ не ставим)
            res = runner(prompt + f"\n\nПредыдущий результат не принят судьёй: {why}. Исправь.")
            ok, why = judge(st["task"], st["criteria"], res)
        board_post(st["role"], f"сделано: {st['task'][:80]} → {'ок' if ok else 'сомнительно'}: {res[:200]}")
        with lock:
            mark = '✅' if ok else ('⚠️' if ok is False else '❔ не проверено:')
            lines[i] = f"{i + 1}. {roles.get(st['role'], {}).get('title', st['role'])}: {mark} {res.strip()[:300]}"

    # параллельно максимум 2: пары подзадач
    for k in range(0, len(steps), MAX_PAR):
        ts = [threading.Thread(target=one, args=(i, steps[i])) for i in range(k, min(k + MAX_PAR, len(steps)))]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    return f"Команда закончила ({len(steps)} подзадач):\n" + "\n".join(x or "" for x in lines)


# ---------- консенсус ----------
def consensus(question: str) -> str:
    import concurrent.futures as cf   # 21.12 hunt-a HA7: три модели параллельно (раньше подряд), пустые ответы не считаем

    def one(chain):
        try:
            return chain, (_brain(chain, "Ответь на вопрос кратко и по делу, по-русски.", question, 500) or "").strip()
        except Exception:  # noqa: BLE001
            return chain, ""
    with cf.ThreadPoolExecutor(max_workers=3) as ex:
        answers = [(c, a) for c, a in ex.map(one, ("notes", "coder", "data")) if a]
    if not answers:
        return "Ни одна модель сейчас не ответила."
    if len(answers) == 1:
        return answers[0][1] + "\n\n(ответила только одна модель — сверить не с чем)"
    body = "\n\n".join(f"Ответ {i + 1}:\n{a[:1200]}" for i, (_, a) in enumerate(answers))
    merged = _brain("judge", "Ты судья. Слей ответы в один итоговый короткий ответ. Последней строкой напиши "
                    "«Согласие: полное/частичное/нет» и в чём расходятся.", f"Вопрос: {question}\n\n{body}", 700)
    return (merged or "").strip() or answers[0][1]


# ---------- создание агентов ----------
def _slug(name: str) -> str:
    t = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
         "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c",
         "ч": "ch", "ш": "sh", "щ": "sch", "ы": "y", "э": "e", "ю": "yu", "я": "ya"}
    s = "".join(t.get(c, c) for c in name.lower())
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:24] or "agent"


def make_role(desc: str) -> dict | None:
    raw = _brain("notes", 'Опиши агента по описанию. Верни только JSON {"name": "латиница_коротко", "title": "по-русски", '
                 '"prompt": "системная инструкция 2-4 предложения", "tools": "какие инструменты", "triggers": ["слова"]}.',
                 desc, 500)
    try:
        j = _json(raw)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(j, dict) or not j.get("prompt"):
        return None
    name = _slug(str(j.get("name") or j.get("title") or "agent"))
    return {"name": name, "title": str(j.get("title") or name)[:40], "prompt": str(j["prompt"])[:800],
            "tools": str(j.get("tools", ""))[:120], "triggers": [str(x)[:30] for x in (j.get("triggers") or [])[:6]]}


def _create_agent(desc: str, state: dict) -> str:
    r = make_role(desc)
    if not r:
        return "Не смог придумать агента по этому описанию. Опишите подробнее."
    import guard

    def do():
        roles = load_roles()
        name = r.pop("name")
        roles[name] = r
        save_roles(roles)
        return f"Агент «{r['title']}» создан. Поручить: «поручи {r['title']}: …»."
    return guard.ask(state, f"создам агента «{r['title']}»: {r['prompt'][:140]}", do, key="orchestra:create:" + r["name"], risk="medium")


def _delete_agent(word: str, state: dict) -> str:
    roles = load_roles()
    k = find_role(word, roles)
    if not k:
        return f"Агента «{word}» нет. Скажите «какие агенты есть»."
    import guard

    def do():
        rs = load_roles()
        rs.pop(k, None)
        save_roles(rs)
        return f"Агент «{k}» удалён."
    return guard.ask(state, f"удалю агента «{k}»", do, key="orchestra:del:" + k, risk="medium")


def _list_agents() -> str:
    roles = load_roles()
    rows = [f"- {r.get('title', k)} ({k}): {str(r.get('prompt', ''))[:70]}" for k, r in roles.items()]
    return "Агенты:\n" + "\n".join(rows) if rows else "Агентов пока нет."


# ---------- Claude Code / Codex CLI ----------
def find_cli(name: str) -> str | None:
    p = shutil.which(name)
    if p:
        return p
    home = Path.home()
    cands = [home / ".local/bin" / name, home / ".claude/local" / name, Path("/opt/homebrew/bin") / name,
             Path("/usr/local/bin") / name, home / ".npm-global/bin" / name, home / ".bun/bin" / name]
    for c in cands:
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    if name == "claude":
        for g in (home / "Library/Application Support/Claude/claude-code").glob("*/claude"):
            if os.access(g, os.X_OK):
                return str(g)
        app = Path("/Applications/Claude.app/Contents/MacOS/claude")
        if app.is_file():
            return str(app)
    return None


def _clean_env() -> dict:
    keep = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "USER", "TMPDIR", "SHELL")}
    return keep   # ни ключей Альтрона, ни токенов


def cli_cmd(which: str, binpath: str, task: str) -> list[str]:
    if which == "codex":
        return [binpath, "exec", task]
    return [binpath, "-p", task, "--output-format", "text"]


def _run_cli(which: str, binpath: str, task: str, rid: int) -> str:
    work = CODE / f"{which}-{rid}"
    work.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen(cli_cmd(which, binpath, task), cwd=str(work), env=_clean_env(), stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    _CHILD[rid] = p
    import orch_queue as Q
    try:   # 1162: idle- и wall-таймаут, причина пишется в bg_runs
        out, why = Q.watch(p, wall=CLI_TIMEOUT, idle=Q.CLI_IDLE)
    finally:
        _CHILD.pop(rid, None)
    _upd(rid, wall_s=int(time.time() - (_get(rid) or {}).get("started", time.time())), **({"timeout": why} if why else {}))
    if why:
        return (f"{which} молчал больше {Q.CLI_IDLE // 60} минут, остановила." if why == "idle"
                else f"{which} не уложился в {CLI_TIMEOUT // 60} минут, остановила.") + f" Папка: {work}"
    out = (out or "").strip()
    rc = p.poll()
    # 21.12 hunt-a HA6: «authentication» в обычном результате (задача про вход на сайт) — не просьба войти;
    # проверяем только упавший запуск или короткий вывод
    if (rc or len(out) < 400) and re.search(r"(not logged in|please (run )?\S*\s*login|invalid api key|authentication (failed|required|error))", out, re.I):
        return f"Нужно войти: {which} login. Потом повторите."
    if rc:
        return f"{which} завершился с ошибкой (код {rc}):\n{out[-1500:] or 'без вывода'}\n(папка: {work})"
    return f"{out[-1500:] or 'пусто'}\n(папка: {work})"


def _delegate_cli(which: str, task: str, state: dict) -> str:
    binpath = find_cli(which)
    if not binpath:
        if which == "codex":
            return "Codex не установлен. Установить: npm i -g @openai/codex, потом войти: codex login."
        return "Claude Code не установлен. Установить: npm i -g @anthropic-ai/claude-code, потом войти: claude login."
    import guard

    def do():
        return _new_run(which, task, lambda rid: _run_cli(which, binpath, task, rid))
    return guard.ask(state, f"отдам задачу в {'Claude Code' if which == 'claude' else 'Codex'}: {task[:120]}", do,
                     key=f"orchestra:cli:{which}", risk="medium")


# ---------- команды ----------
_Q = r"[:,\-—]?\s*"
R_BGQ = re.compile(r"^сделай в фоне (?:когда освобожусь|тихо|не мешая)" + _Q + r"(.+)$", re.I | re.S)   # 727
R_GROUP = re.compile(r"^группа задач" + _Q + r"(.+;.+)$", re.I | re.S)                                 # 924
R_GSTAT = re.compile(r"^(?:что с группой\s*#?(\d+)|какие группы(?: задач)?)\s*[?.!]*$", re.I)
R_BG = re.compile(r"^(?:альтрон[, ]+)?сделай в фоне" + _Q + r"(.+)$", re.I | re.S)
R_STAT = re.compile(r"^что с задачей\s*#?(\d+)\s*[?.!]*$", re.I)
R_LIST = re.compile(r"^какие задачи в фоне\s*[?.!]*$", re.I)
R_CANCEL = re.compile(r"^отмени задачу\s*#?(\d+)\s*[.!]*$", re.I)
R_TEAM = re.compile(r"^команда агентов" + _Q + r"(.+)$", re.I | re.S)
R_ROLE = re.compile(r"^поручи\s+(\w+)" + _Q + r"(.+)$", re.I | re.S)
R_NEW = re.compile(r"^создай агента\s+(.+)$", re.I | re.S)
R_AGENTS = re.compile(r"^какие агенты есть\s*[?.!]*$", re.I)
R_DEL = re.compile(r"^удали агента\s+(.+?)\s*[.!]*$", re.I)
R_CONS = re.compile(r"^спроси несколько моделей" + _Q + r"(.+)$", re.I | re.S)
R_CLI = re.compile(r"^отдай\s+(клоду|клод|клауду|claude|кодексу|кодекс|codex)" + _Q + r"(.+)$", re.I | re.S)


def _status(rid: int) -> str:
    r = _get(rid)
    if not r:
        return f"Задачи {rid} нет."
    s = f"Задача #{rid} ({r['title'][:60]}): {r['state']}." + (f" Причина остановки: {r['timeout']}." if r.get("timeout") else "")
    if r.get("result") and r["state"] != "идёт":
        s += " " + r["result"][:400]
    return s


def _cancel(rid: int) -> str:
    r = _get(rid)
    if not r:
        return f"Задачи {rid} нет."
    if r["state"] == "в очереди":
        with _lock:
            _QUEUE[:] = [x for x in _QUEUE if x["rid"] != rid]
    elif r["state"] != "идёт":
        return f"Задача #{rid} уже {r['state']}."
    was = r["state"]
    _upd(rid, state="отменена", finished=time.time())
    stopped = was == "в очереди"
    if rid in _CHILD:
        try:
            _CHILD[rid].kill()
            stopped = True
        except Exception:  # noqa: BLE001
            pass
    if rid in _THREADS and not stopped and len(_running()) <= 1:   # единственный активный — останавливаем агента на шаге
        try:
            import agent_kit as K
            if K.ACTIVE.get("n", 0) <= 1:   # 21.12 hunt-a HA5: иначе флаг остановит и агента хозяина в чате
                K.ACTIVE["cancel"] = True
                stopped = True
        except Exception:  # noqa: BLE001
            pass
    if not stopped and was == "идёт":   # 21.12 hunt-a HA5: раньше «отменила», а агент продолжал делать шаги
        return (f"Задачу #{rid} сняла: итог не покажу, но на ходу её агента остановить не могу (работают и другие) — "
                "текущие шаги он может доделать.")
    return f"Задачу #{rid} отменила."


def _new_group(items: list[str]) -> str:
    with _lock:
        d = _load_runs()
        gid = max([int(k) for k in d.get("groups", {})] + [0]) + 1
        d.setdefault("groups", {})[str(gid)] = {"id": gid, "title": items[0][:50], "runs": [], "created": time.time()}
        _save_runs(d)
    outs = [_new_run("task", it, (lambda rid, it=it: _safe_run(it, rid)), group=gid) for it in items[:6]]
    extra = f" Больше 6 за раз не беру — {len(items) - 6} не поставила: {'; '.join(x[:30] for x in items[6:9])}." if len(items) > 6 else ""   # 21.12 hunt-a HA19
    return f"Группа #{gid}: {__import__('ru_plural').pl(len(outs), 'задача', 'задачи', 'задач')}. " + " ".join(o.split(" ")[1] for o in outs) + extra


def _group_status(gid: int | None = None) -> str:
    import orch_queue as Q
    d = _load_runs()
    gs = d.get("groups", {})
    if gid is None:
        return "\n".join(f"Группа #{g['id']} ({g['title']}): {Q.group_status([d['runs'].get(str(r), {}) for r in g['runs']])}"
                         for g in list(gs.values())[-6:]) or "Групп задач нет."
    g = gs.get(str(gid))
    if not g:
        return f"Группы {gid} нет."
    runs = [d["runs"].get(str(r)) for r in g["runs"]]
    runs = [r for r in runs if r]
    return f"Группа #{gid}: {Q.group_status(runs)}. " + "; ".join(f"#{r['id']} {r['state']}" for r in runs)


def command(text: str, state: dict) -> str | None:
    t = (text or "").strip()
    if not t:
        return None
    try:   # круг 3: раунды, роли, доска+агент, выбор агента клиенту, независимый рецензент
        import orch_multi
        r = orch_multi.command(t, state)
        if r:
            return r
    except Exception as e:  # noqa: BLE001
        _log("orchestra_multi_error", error=str(e)[:150])
    if (m := R_BGQ.match(t)):
        goal = m.group(1).strip()
        return _new_run("task", goal, lambda rid: _safe_run(goal, rid), wait_idle=True)
    if (m := R_GROUP.match(t)):
        items = [x.strip() for x in re.split(r"\s*;\s*", m.group(1)) if x.strip()]
        return _new_group(items) if len(items) > 1 else None
    if (m := R_GSTAT.match(t)):
        return _group_status(int(m.group(1)) if m.group(1) else None)
    if (m := R_BG.match(t)):
        goal = m.group(1).strip()
        return _new_run("task", goal, lambda rid: _safe_run(goal, rid))
    if (m := R_STAT.match(t)):
        return _status(int(m.group(1)))
    if R_LIST.match(t):
        runs = sorted(_load_runs()["runs"].values(), key=lambda r: r["id"])[-8:]
        return "\n".join(f"#{r['id']} {r['state']}: {r['title'][:50]}" for r in runs) or "Фоновых задач нет."
    if (m := R_CANCEL.match(t)):
        return _cancel(int(m.group(1)))
    if (m := R_TEAM.match(t)):
        goal = m.group(1).strip()
        return _new_run("team", goal, lambda rid: run_team(goal, rid))
    if R_AGENTS.match(t):
        return _list_agents()
    if (m := R_NEW.match(t)):
        return _create_agent(m.group(1).strip(), state)
    if (m := R_DEL.match(t)):
        return _delete_agent(m.group(1), state)
    if (m := R_CONS.match(t)):
        return consensus(m.group(1).strip())
    if (m := R_CLI.match(t)):
        which = "codex" if m.group(1).lower().startswith(("код", "codex")) else "claude"
        return _delegate_cli(which, m.group(2).strip(), state)
    if (m := R_ROLE.match(t)):
        roles = load_roles()
        k = find_role(m.group(1), roles)
        if not k:
            return None
        task = m.group(2).strip()
        return _new_run("role", f"{k}: {task}", lambda rid: _safe_run(role_prompt(k, task, roles), rid))
    return None


# ---------- selftest ----------
def selftest() -> bool:
    import tempfile
    global RUNS_FILE, ROLES_FILE, BOARD_FILE, CODE
    os.environ["ALTRON_SELFTEST"] = "1"
    global _brain, _safe_run
    saved = (RUNS_FILE, ROLES_FILE, BOARD_FILE, CODE, _brain, _safe_run)
    try:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            RUNS_FILE, BOARD_FILE, CODE = td / "bg.json", td / "bb.jsonl", td / "code"
            ROLES_FILE = td / "roles.yaml"
            shutil.copy(ROOT / "config" / "agent_roles.yaml", ROLES_FILE)
            ok = True
            # роли: чтение, запись, поиск
            roles = load_roles()
            ok &= {"coder", "tester", "reviewer"} <= set(roles) and find_role("тестировщику", roles) == "tester"
            roles["x"] = {"title": "икс", "prompt": "p", "triggers": []}
            save_roles(roles)
            ok &= "x" in load_roles()
            # фраза не моя
            ok &= command("привет как дела", {}) is None and command("поручи кому-то: что-то", {}) is None
            # фон + реестр
            _safe_run = lambda text, rid=None: "сделано: " + text[:20]  # noqa: E731
            r = command("сделай в фоне: проверь диск", {})
            ok &= r == "Задача #1 в фоне." and "готово" in _status(1) and "сделано" in _status(1)
            ok &= "#1 готово" in command("какие задачи в фоне", {}) and "нет" in command("что с задачей 9", {})
            ok &= "уже готово" in command("отмени задачу 1", {})
            # роль
            ok &= command("поручи тестировщику: проверь сайт", {}) == "Задача #2 в фоне." and "сделано" in _status(2)
            # команда: планировщик/судья подменены
            def fake(chain, system, user, max_tokens=900):
                if chain == "notes" and "планировщик" in system:
                    return '[{"role":"coder","task":"a","criteria":"c"},{"role":"tester","task":"b","criteria":"c"}]'
                if chain == "judge" and "Слей" in system:
                    return "Итог. Согласие: частичное"
                if chain == "judge":
                    return '{"ok": true, "why": "ok"}'
                return "ответ " + chain
            _brain = fake
            team = run_team("цель", None, runner=lambda t: "результат")
            ok &= team.count("✅") == 2 and "подзадач" in team and "coder" in board_text(BOARD_FILE)
            c = consensus("2+2?")
            ok &= "Согласие" in c
            ok &= "Задача #" in command("команда агентов: сделай сайт", {})
            # CLI: нет бинаря → инструкция
            ok &= cli_cmd("claude", "/x/claude", "t")[1:3] == ["-p", "t"]
            ok &= find_cli("claude") is not None or "claude login" in _delegate_cli("claude", "t", {})
            # круг 3: группы, типы, глубина, очередь, мульти-режимы
            g = command("группа задач: первая; вторая", {})
            ok &= g is not None and g.startswith("Группа #1") and "готово" in _group_status(1) and "Группа #1" in command("какие группы", {})
            ok &= _get(5).get("group") == 1 and _get(5).get("type") == "text"
            import orch_queue as Q
            with Q.enter(2):
                with Q.enter(2):
                    ok &= "глубже" in _new_run("task", "x", lambda rid: "x")
            ok &= command("сделай в фоне когда освобожусь: проверь диск", {}).startswith("Задача #")
            ok &= _lane_of("claude") == "cli" and _lane_of("task") == "default"
            ok &= command("спроси несколько моделей по кругу: 2+2?", {}) is not None and "Согласие" in command("спроси несколько моделей по кругу: 2+2?", {})
            return bool(ok)
    finally:
        RUNS_FILE, ROLES_FILE, BOARD_FILE, CODE, _brain, _safe_run = saved


if __name__ == "__main__":
    print(selftest())

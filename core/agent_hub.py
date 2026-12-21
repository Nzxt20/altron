"""Хаб инструментов агента (02.12, круг 2, пачка hub). Только то, чего не было в Альтроне.

  «найди инструмент для X»      — tool_search по именам/описаниям (символьные 3-граммы + BM25), мозгу: find_tool
  compress(text, limit)         — сжатие вывода инструмента (ANSI, повторы, большой JSON → ключи, середина с пометкой)
  run_parallel(tasks, depth)    — параллельные суб-агенты (≤3 одновременно, глубина ≤2), только чтение
  fire(event, **ctx)            — хуки config/hooks.yaml (before_tool/after_tool/on_start/on_reply; только log/notify/recipe)
  «статистика инструментов»     — из logs/*.jsonl: использование, % ошибок, топ
  «что ты делал последние 10 минут» — трасса: фраза → инструменты → ответ; replay(phrase) — куда уйдёт фраза (без выполнения)
  «проверь инструменты»         — health_check(): схемы ToolSpec/плагинов, MCP-серверы отвечают на tools/list
  ask_agent(url, text)          — вызов другого агента по A2A-подобному HTTP (после «да», внешние адреса через security)
  «найди навык для X»           — GitHub (github_plugins.search_repositories) + оффлайн-список MCP; установка — только
                                  существующим путём github_plugins (stage → «да»)
  «мои пулл-реквесты», «статус CI», «мои задачи на гитхабе», «найди в коде на гитхабе X» — gh CLI, только чтение
  «какие локальные модели», «скачай модель X» (после «да») — Ollama
  «как запущен Альтрон» — автозапуск/supervisor/сервер

Код свой. Существующих файлов не трогает. Под ALTRON_SELFTEST=1 сети/процессов нет.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import subprocess
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import altron as A
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

DRY = os.environ.get("ALTRON_SELFTEST") == "1"
ROOT = Path(A.ROOT)
HOOKS_FILE = ROOT / "config" / "hooks.yaml"
CARD_FILE = ROOT / "config" / "agent_card.json"
GH = next((p for p in (Path.home() / ".local/bin/gh", Path("/opt/homebrew/bin/gh"), Path("/usr/local/bin/gh")) if p.exists()), None)
OLLAMA = "http://127.0.0.1:11434"


def _log(kind: str, **kw) -> None:
    try:
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _external(text: str, source: str) -> str:
    """Чужой текст (GitHub, другой агент) — только данные, в метках."""
    try:
        import security
        return security.wrap_external(text, source)
    except Exception:  # noqa: BLE001
        return text


# =====================================================================================
# 1. tool_search: BM25 по символьным 3-граммам
# =====================================================================================
def _norm(s: str) -> str:
    return re.sub(r"[^a-zа-я0-9]+", " ", str(s).lower().replace("ё", "е")).strip()


def _grams(text: str) -> list[str]:
    out = []
    for w in _norm(text).split():
        w = f" {w} "
        out += [w[i:i + 3] for i in range(max(1, len(w) - 2))]
    return out


def _catalog() -> list[dict]:
    """Все известные инструменты: встроенные + плагины + MCP → {name, desc, kind, risk}."""
    items = []
    try:
        import tools
        for s in tools.SPECS:
            items.append({"name": s.name, "desc": s.description, "kind": "встроенный", "risk": s.risk})
        extra = []
        try:
            import plugin_runtime
            extra += [("плагин", x) for x in plugin_runtime.schemas()]
        except Exception:  # noqa: BLE001
            pass
        if not DRY:
            try:
                import mcp_client
                extra += [("MCP", x) for x in mcp_client.schemas()]
            except Exception:  # noqa: BLE001
                pass
        for kind, sc in extra:
            f = sc.get("function", sc)
            items.append({"name": f.get("name", ""), "desc": f.get("description", ""), "kind": kind, "risk": "?"})
    except Exception as e:  # noqa: BLE001
        _log("hub_catalog_error", error=str(e)[:200])
    return [i for i in items if i["name"]]


_IDX: dict = {}


def _index(items: list[dict]):
    key = tuple(i["name"] for i in items)
    if _IDX.get("key") == key:
        return _IDX
    docs = []
    for i in items:
        name_words = i["name"].replace("_", " ")
        docs.append(Counter(_grams(f"{name_words} {name_words} {i['desc']}")))
    df = Counter()
    for d in docs:
        df.update(d.keys())
    _IDX.update(key=key, docs=docs, df=df, avg=(sum(sum(d.values()) for d in docs) / max(1, len(docs))))
    return _IDX


def tool_search(query: str, k: int = 5) -> list[dict]:
    """Топ-k инструментов под запрос (BM25 по 3-граммам имени и описания)."""
    items = _catalog()
    q = _grams(query)
    if not items or not q:
        return []
    ix = _index(items)
    n = len(items)
    scores = []
    for i, d in enumerate(ix["docs"]):
        ln = sum(d.values()) or 1
        s = 0.0
        for g in set(q):
            f = d.get(g, 0)
            if not f:
                continue
            idf = math.log(1 + (n - ix["df"][g] + 0.5) / (ix["df"][g] + 0.5))
            s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * ln / ix["avg"]))
        scores.append((s, i))
    scores.sort(reverse=True)
    best = scores[0][0] if scores else 0
    return [dict(items[i], score=round(s, 2)) for s, i in scores[:k] if s > 0 and s >= best * 0.25]


def find_tool(query: str) -> str:
    r = tool_search(query)
    if not r:
        return "Подходящего инструмента не нашёл."
    return "; ".join(f"{x['name']} ({x['kind']}) — {x['desc'][:70]}" for x in r)


# =====================================================================================
# 2. сжатие вывода
# =====================================================================================
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\r")


def _json_summary(data, depth: int = 0) -> str:
    if isinstance(data, dict):
        if depth >= 2:
            return "{…%d ключей}" % len(data)
        parts = [f"{k}: {_json_summary(v, depth + 1)}" for k, v in list(data.items())[:12]]
        return "{" + "; ".join(parts) + ("; …" if len(data) > 12 else "") + "}"
    if isinstance(data, list):
        if not data:
            return "[]"
        head = _json_summary(data[0], depth + 1)
        return f"[{len(data)} эл., первый: {head}]"
    s = str(data)
    return json.dumps(s[:60] + ("…" if len(s) > 60 else ""), ensure_ascii=False) if isinstance(data, str) else s


_ERR = re.compile(r"error|ошибк|fail|traceback|exception|не удалось|denied|fatal", re.I)


def compress(text: str, limit: int = 1500) -> str:
    """Сжать вывод инструмента до ~limit символов. Короткое — без изменений."""
    s = ANSI.sub("", str(text if text is not None else ""))
    if len(s) <= limit:
        return s
    st = s.strip()
    if st[:1] in "{[":
        try:
            summ = _json_summary(json.loads(st))
            if len(summ) < len(st) // 2:
                return f"[JSON {len(st)} симв.] " + summ[:limit]
        except ValueError:
            pass
    out, prev, rep = [], None, 0
    for ln in s.splitlines():
        ln = ln.rstrip()
        if not ln and (not out or not out[-1]):
            continue
        if ln == prev:
            rep += 1
            continue
        if rep:
            out[-1] += f"  (×{rep + 1})"
            rep = 0
        out.append(ln)
        prev = ln
    if rep:
        out[-1] += f"  (×{rep + 1})"
    joined = "\n".join(out)
    if len(joined) <= limit:
        return joined
    head_n, tail_n = int(limit * 0.5), int(limit * 0.3)
    head, tail = joined[:head_n], joined[-tail_n:]
    mid = joined[head_n:len(joined) - tail_n]
    errs = [ln for ln in mid.splitlines() if _ERR.search(ln)][:5]
    keep = ("\n" + "\n".join(x[:160] for x in errs)) if errs else ""
    return f"{head}\n…[вырезано {len(mid)} симв.]…{keep}\n{tail}"


# =====================================================================================
# 3. параллельные суб-агенты
# =====================================================================================
MAX_PAR, MAX_DEPTH = 3, 2
_SEM = threading.BoundedSemaphore(MAX_PAR)
_local = threading.local()


def _run_one(task, depth: int) -> str:
    """task: строка-цель (суб-агент, только чтение) или {"tool": имя, "args": {...}} (инструмент без «да»)."""
    if isinstance(task, dict) and task.get("tool"):
        import tools
        spec = tools.BY_NAME.get(task["tool"])
        if not spec:
            return f"нет инструмента {task['tool']}"
        if spec.requires_confirmation or spec.risk != "low":
            return f"«{spec.name}» не только-чтение — пропущено (нужно «да»)."
        r = tools.run_tool(spec.name, task.get("args") or {}, {})
        return str(r.get("result") or r.get("error") or r)
    goal = str(task.get("goal") if isinstance(task, dict) else task).strip()
    if not goal:
        return "пустая задача"
    if DRY:
        return f"(тест) суб-агент: {goal[:60]}"
    import shell_agent
    sess_goal = ("ТОЛЬКО ЧТЕНИЕ: ничего не менять, не удалять, не устанавливать, не отправлять. "
                 "Только посмотреть и коротко доложить.\n" + goal)
    # свою рабочую папку суб-агент получает как у обычной задачи; опасное режет shell_agent.danger
    return shell_agent.start({"dir": str(shell_agent.DEFAULT_DIR), "goal": sess_goal})


def run_parallel(tasks: list, depth: int = 0) -> str:
    """Несколько только-чтение задач одновременно (≤3), глубина вложенности ≤2. Возвращает общий итог."""
    cur = getattr(_local, "depth", 0)
    depth = max(depth, cur)
    if depth >= MAX_DEPTH:
        return "Слишком глубоко: суб-агенты не запускают суб-агентов дальше 2 уровней."
    tasks = [t for t in (tasks or []) if t][:8]
    if not tasks:
        return "Нет задач."

    def work(t):
        with _SEM:
            _local.depth = depth + 1
            try:
                return compress(_run_one(t, depth + 1), 700)
            except Exception as e:  # noqa: BLE001
                return f"не вышло: {str(e)[:120]}"
            finally:
                _local.depth = depth

    with ThreadPoolExecutor(max_workers=MAX_PAR, thread_name_prefix="hub") as ex:
        res = list(ex.map(work, tasks))
    _log("hub_parallel", n=len(tasks), depth=depth)
    lines = [f"{i}. {(t.get('goal') or t.get('tool')) if isinstance(t, dict) else t}"[:70] + " → " + r.replace("\n", " ")[:300]
             for i, (t, r) in enumerate(zip(tasks, res), 1)]
    return f"Готово {__import__('ru_plural').pl(len(tasks), 'задача', 'задачи', 'задач')}:\n" + "\n".join(lines)


# =====================================================================================
# 4. хуки жизненного цикла
# =====================================================================================
EVENTS = ("before_tool", "after_tool", "on_start", "on_reply")
ACTIONS = ("log", "notify", "recipe")
_in_hook = threading.local()
_last_fire: dict[str, float] = {}


def hooks_load() -> list[dict]:
    try:
        import yaml
        data = yaml.safe_load(HOOKS_FILE.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return []
    if not data.get("enabled", False):
        return []
    out = []
    for h in data.get("hooks") or []:
        if isinstance(h, dict) and h.get("event") in EVENTS and h.get("action") in ACTIONS:
            out.append(h)
    return out


def _match(h: dict, ctx: dict) -> bool:
    for k, v in (h.get("when") or {}).items():
        val = str(ctx.get(k, ""))
        try:
            if not re.search(str(v), val, re.I):
                return False
        except re.error:
            return False
    return True


def _do(h: dict, ctx: dict) -> str:
    act, a = h["action"], h.get("args") or {}
    note = str(a.get("text") or a.get("note") or h.get("event"))[:200]
    if act == "log":
        _log("hook", event=h["event"], note=note, tool=str(ctx.get("tool", ""))[:60])
        return "log"
    if DRY:
        return act + "(тест)"
    if act == "notify":
        import mac_control
        mac_control.osa_args('on run argv\ndisplay notification (item 1 of argv) with title "Альтрон"\nend run', note)
        return "notify"
    if act == "recipe":
        import mac_recipes
        r = next((x for x in mac_recipes.all_recipes() if x["id"] == a.get("id")), None)
        if not r or r.get("risk") != "low":   # хуки запускают только безопасные рецепты, без «да»
            return "recipe: нет или не low"
        mac_recipes.run(r["id"], [str(x) for x in a.get("args", [])], {})
        return "recipe:" + r["id"]
    return ""


def fire(event: str, **ctx) -> list[str]:
    """Вызвать хуки события. Никогда не бросает, не блокирует (≤1 с на действие), не рекурсивит, ≤1 раз/5 с на хук."""
    if event not in EVENTS or getattr(_in_hook, "on", False):
        return []
    done = []
    _in_hook.on = True
    try:
        for i, h in enumerate(hooks_load()):
            if h["event"] != event or not _match(h, ctx):
                continue
            key = f"{event}:{i}"
            if time.time() - _last_fire.get(key, 0) < 5:
                continue
            _last_fire[key] = time.time()
            box = []
            t = threading.Thread(target=lambda h=h: box.append(_do(h, ctx)), daemon=True)
            t.start()
            t.join(1.0)
            done.append(box[0] if box else h["action"] + "(фон)")
    except Exception as e:  # noqa: BLE001
        _log("hook_error", event=event, error=str(e)[:200])
    finally:
        _in_hook.on = False
    return done


def hooks_report() -> str:
    hs = hooks_load()
    if not hs:
        return "Хуки выключены (config/hooks.yaml: enabled: false). События: " + ", ".join(EVENTS) + "; действия: " + ", ".join(ACTIONS) + "."
    return "Хуки: " + "; ".join(f"{h['event']}→{h['action']}" for h in hs)


# =====================================================================================
# 5. статистика инструментов, 6. трасса и replay
# =====================================================================================
def _log_files(days: int) -> list[Path]:
    today = dt.date.today()
    out = []
    for n in range(days):
        p = ROOT / "logs" / f"{today - dt.timedelta(days=n)}.jsonl"
        if p.exists():
            out.append(p)
    return out


def _events(days: int = 1, include_test: bool = False):
    for p in _log_files(days):
        try:
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("test") and not include_test:
                    continue
                yield r
        except OSError:
            continue


def stats(days: int = 7, include_test: bool = False) -> dict:
    calls, errs, recipes = Counter(), Counter(), Counter()
    for r in _events(days, include_test):
        k = r.get("kind")
        if k == "tool_call":
            calls[r.get("tool", "?")] += 1
        elif k in ("tool_error", "plugin_tool_error"):
            errs[r.get("tool", "?")] += 1
        elif k == "mac_recipe":
            recipes[r.get("id", "?")] += 1
    total, bad = sum(calls.values()), sum(errs.values())
    return {"calls": calls, "errors": errs, "recipes": recipes, "total": total, "bad": bad,
            "pct": round(100 * bad / total, 1) if total else 0.0}


def stats_report(days: int = 7) -> str:
    s = stats(days)
    if not s["total"] and not s["recipes"]:
        return f"За {__import__('ru_plural').pl(days, 'день', 'дня', 'дней')} вызовов инструментов не было."
    top = ", ".join(f"{n} {c}" for n, c in s["calls"].most_common(5))
    out = f"За {__import__('ru_plural').pl(days, 'день', 'дня', 'дней')}: {__import__('ru_plural').pl(s['total'], 'вызов', 'вызова', 'вызовов')}, ошибок {s['bad']} ({s['pct']}%). Чаще всего: {top or '—'}."
    if s["errors"]:
        out += " Чаще падают: " + ", ".join(f"{n} {c}" for n, c in s["errors"].most_common(3)) + "."
    if s["recipes"]:
        out += " Рецепты: " + ", ".join(f"{n} {c}" for n, c in s["recipes"].most_common(3)) + "."
    return out


_DLG = re.compile(r"^\*\*(\d\d:\d\d:\d\d) ([^:*]+):\*\* ?(.*)$")


def _dialog(day: dt.date) -> list[tuple[str, str, str]]:
    p = ROOT / "memory" / "dialogs" / f"{day}.md"
    out: list[tuple[str, str, str]] = []
    try:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            m = _DLG.match(line)
            if m:
                out.append((m.group(1), m.group(2), m.group(3)))
            elif out and line.strip():
                t, w, x = out[-1]
                out[-1] = (t, w, x + " " + line.strip())
    except OSError:
        pass
    return out


def trace(minutes: int = 10, day: dt.date | None = None) -> list[dict]:
    """Цепочки фраза → инструменты → ответ за последние minutes минут (или за весь день, если minutes=0)."""
    day = day or dt.date.today()
    owner = str(A.CFG.get("owner", OWN.name()))
    msgs = _dialog(day)
    now = dt.datetime.now()
    evs = []
    for p in [ROOT / "logs" / f"{day}.jsonl"]:
        try:
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("kind") in ("tool_call", "tool_error", "tool_route", "mac_recipe", "agent", "loop_guard") and not r.get("test"):
                    evs.append(r)
        except OSError:
            pass
    chains, cur = [], None
    for t, who, text in msgs:
        when = dt.datetime.combine(day, dt.time.fromisoformat(t))
        if minutes and day == dt.date.today() and (now - when).total_seconds() > minutes * 60:
            continue
        if who.strip() == owner:
            cur = {"t": t, "phrase": text, "tools": [], "reply": ""}
            chains.append(cur)
        elif cur is not None and not cur["reply"]:
            cur["reply"] = text
    for i, c in enumerate(chains):
        end = chains[i + 1]["t"] if i + 1 < len(chains) else "99:99:99"
        for r in evs:
            tt = str(r.get("t", ""))[11:19]
            if c["t"] <= tt < end:
                c["tools"].append(r.get("tool") or r.get("id") or r.get("kind"))
    return chains


def trace_report(minutes: int = 10) -> str:
    ch = trace(minutes)
    if not ch:
        return f"За последние {__import__('ru_plural').pl(minutes, 'минуту', 'минуты', 'минут')} ничего не делали."
    lines = [f"{c['t'][:5]} «{c['phrase'][:50]}» → {', '.join(map(str, c['tools'])) or 'без инструментов'} → {c['reply'][:70]}" for c in ch[-6:]]
    return f"За {__import__('ru_plural').pl(minutes, 'минуту', 'минуты', 'минут')} {__import__('ru_plural').pl(len(ch), 'реплика', 'реплики', 'реплик')}:\n" + "\n".join(lines)


def replay(phrase: str) -> str:
    """Куда уйдёт фраза — БЕЗ выполнения: личные модули хаба, понимание, подбор инструментов и рецептов."""
    phrase = phrase.strip()
    if not phrase:
        return "Скажите, какую фразу проверить."
    parts = []
    if is_command(phrase):
        parts.append("хаб инструментов (agent_hub)")
    try:
        import meaning
        u = meaning.understand(phrase, {}) if DRY else meaning.understand(phrase, {}, timeout=2.0)
        parts.append(f"понимание: {u.get('kind')}" + (f" → «{u['cmd']}»" if u.get("cmd") else "") + f" ({u.get('via')})")
    except Exception as e:  # noqa: BLE001
        parts.append("понимание недоступно: " + str(e)[:60])
    ts = tool_search(phrase, 3)
    if ts:
        parts.append("инструменты: " + ", ".join(x["name"] for x in ts))
    try:
        import mac_recipes
        rs = mac_recipes.search(phrase, 2)
        if rs:
            parts.append("рецепты: " + ", ".join(x["id"] for x in rs))
    except Exception:  # noqa: BLE001
        pass
    return ("Тест без выполнения. " if DRY else "Без выполнения. ") + "; ".join(parts)


# =====================================================================================
# 7. проверка инструментов и MCP
# =====================================================================================
_NAME_OK = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _schema_problems(name: str, params) -> list[str]:
    bad = []
    if not _NAME_OK.match(name):
        bad.append("имя")
    if not isinstance(params, dict) or params.get("type") != "object":
        return bad + ["parameters не object"]
    props = params.get("properties", {})
    if not isinstance(props, dict):
        return bad + ["properties не словарь"]
    for r in params.get("required", []) or []:
        if r not in props:
            bad.append(f"required «{r}» нет в properties")
    for k, v in props.items():
        if not isinstance(v, dict) or "type" not in v and "enum" not in v and "anyOf" not in v:
            bad.append(f"свойство {k} без type")
    return bad


def health_check() -> dict:
    problems: dict[str, list[str]] = {}
    n = 0
    try:
        import tools
        seen = set()
        for s in tools.SPECS:
            n += 1
            p = _schema_problems(s.name, s.parameters)
            if s.name in seen:
                p.append("дубль имени")
            seen.add(s.name)
            if not s.description.strip():
                p.append("нет описания")
            if not callable(s.run):
                p.append("нет run")
            if p:
                problems[s.name] = p
        try:
            import plugin_runtime
            for sc in plugin_runtime.schemas():
                n += 1
                f = sc.get("function", sc)
                p = _schema_problems(f.get("name", ""), f.get("parameters"))
                if p:
                    problems["плагин:" + str(f.get("name"))] = p
        except Exception as e:  # noqa: BLE001
            problems["плагины"] = [str(e)[:80]]
    except Exception as e:  # noqa: BLE001
        problems["tools"] = [str(e)[:80]]
    mcp = {}
    if not DRY:
        try:
            import mcp_client
            for name in mcp_client.servers():
                got = mcp_client.tools_of(name)
                mcp[name] = len(got)
                if not got:
                    problems["mcp:" + name] = ["сервер не ответил на tools/list"]
        except Exception as e:  # noqa: BLE001
            problems["mcp"] = [str(e)[:80]]
    return {"checked": n, "problems": problems, "mcp": mcp}


def health_report() -> str:
    h = health_check()
    if not h["problems"]:
        mcp = f" MCP-серверов отвечает: {len(h['mcp'])}." if h["mcp"] else " MCP-серверов не подключено."
        return f"Все {__import__('ru_plural').pl(h['checked'], 'инструмент', 'инструмента', 'инструментов')} в порядке.{mcp}"
    bad = "; ".join(f"{k}: {', '.join(v)}" for k, v in list(h["problems"].items())[:5])
    return f"Проверено {h['checked']}, проблем {len(h['problems'])}: {bad}."


# =====================================================================================
# 8. A2A / SDK
# =====================================================================================
def build_card() -> dict:
    import tools
    skills = [{"id": s.name, "name": s.name, "description": s.description[:200], "risk": s.risk,
               "needs_confirmation": bool(s.requires_confirmation)} for s in tools.SPECS]
    return {"name": "Altron", "description": f"Личный голосовой ИИ-ассистент {OWN.name('gen')} (Mac). Принимает текст, отвечает текстом.",
            "url": "http://127.0.0.1:7777", "version": "1.0",
            "endpoints": {"chat": {"method": "POST", "path": "/api/chat", "body": {"text": "string"}, "returns": {"reply": "string"}}},
            "auth": "none (только localhost)", "capabilities": {"streaming": False, "confirmation": "ответ «да»/«нет» следующей репликой"},
            "skills": skills}


def write_card() -> str:
    CARD_FILE.write_text(json.dumps(build_card(), ensure_ascii=False, indent=1), encoding="utf-8")
    return str(CARD_FILE)


def _is_local(url: str) -> bool:
    from urllib.parse import urlparse
    return (urlparse(url).hostname or "") in ("127.0.0.1", "localhost", "::1")


def _own_key(url: str) -> dict:
    """21.12 key401: свой сервер (порт ALTRON_PORT, 7777) требует X-Altron-Local; чужим локальным агентам ключ не отдаём."""
    from urllib.parse import urlparse
    try:
        if urlparse(url).port == int(os.environ.get("ALTRON_PORT", 7777)):
            import security_ops
            return security_ops.local_headers()
    except Exception:  # noqa: BLE001
        pass
    return {}


def _post_agent(url: str, text: str) -> str:
    import httpx
    if _is_local(url):
        r = httpx.post(url.rstrip("/") + "/api/chat", json={"text": text}, timeout=120, headers=_own_key(url))
    else:
        import security
        ok, why = security.safe_url(url)
        if not ok:
            return f"Не обращаюсь к этому адресу: {why}"
        r = httpx.post(url.rstrip("/") + "/api/chat", json={"text": text}, timeout=60, follow_redirects=False)
    if r.status_code >= 400:   # 21.12 hunt-a HA12: тело ошибки (401/500) раньше выдавалось как ответ агента
        return f"Агент ответил ошибкой {r.status_code} — ответа нет."
    try:
        j = r.json()
        ans = str((j.get("reply") or j.get("text") or j) if isinstance(j, dict) else j)
    except ValueError:
        ans = r.text
    return _external(ans[:3000], "agent") if not _is_local(url) else ans[:3000]


def ask_agent(url: str, text: str, state: dict | None = None) -> str:
    """Спросить другого агента (A2A-подобный POST {url}/api/chat). Только после «да»; внешние адреса — через security."""
    url = str(url).strip()
    if not re.match(r"^https?://", url):
        return "Нужен адрес агента вида http://…"
    if DRY:
        return f"(тест) спросил бы агента {url}: {text[:40]}"
    import guard
    host = re.sub(r"^https?://", "", url).split("/")[0]
    return guard.ask({} if state is None else state, f"отправить вопрос другому агенту ({host}): «{text[:80]}»",
                     lambda: _post_agent(url, text), key=f"a2a:{host}", risk="high")


# =====================================================================================
# 9. маркетплейс навыков
# =====================================================================================
# оффлайн-список известных MCP-серверов (подсказки; ставить только через github_plugins: stage → «да»)
MCP_CATALOG = [
    ("filesystem", "modelcontextprotocol/servers", "файлы папки чтение запись filesystem"),
    ("fetch", "modelcontextprotocol/servers", "скачать страницу веб fetch http"),
    ("git", "modelcontextprotocol/servers", "git репозиторий коммиты diff"),
    ("memory", "modelcontextprotocol/servers", "память граф знаний заметки memory"),
    ("sqlite", "modelcontextprotocol/servers", "база данных sqlite sql таблицы"),
    ("time", "modelcontextprotocol/servers", "время часовые пояса time timezone"),
    ("github", "github/github-mcp-server", "github issues pull request репозиторий код"),
    ("playwright", "microsoft/playwright-mcp", "браузер страница автоматизация playwright сайт"),
    ("puppeteer", "modelcontextprotocol/servers", "браузер скриншот puppeteer"),
    ("sequential-thinking", "modelcontextprotocol/servers", "рассуждение шаги план thinking"),
    ("slack", "modelcontextprotocol/servers", "slack сообщения канал"),
    ("google-drive", "modelcontextprotocol/servers", "google drive диск документы файлы"),
    ("postgres", "modelcontextprotocol/servers", "postgres база sql"),
    ("notion", "makenotion/notion-mcp-server", "notion заметки база страницы"),
]


def find_skill(query: str) -> str:
    q = set(_norm(query).split())
    rows = []
    for name, repo, kw in MCP_CATALOG:
        stems = {w[:5] for w in _norm(kw + " " + name).split()}
        if any(w[:5] in stems for w in q if len(w) > 2):
            rows.append(f"MCP {name} ({repo})")
    rows = rows[:3]
    gh = []
    if not DRY:
        try:
            import github_plugins
            r = github_plugins.search_repositories(query + " skill OR mcp", 4)
            for it in (r.get("items") or [])[:4]:
                gh.append(f"{it['full_name']} ★{it.get('stargazers_count') or 0}")
        except Exception as e:  # noqa: BLE001
            _log("hub_find_skill_error", error=str(e)[:200])
    if not rows and not gh:
        return "Подходящего навыка не нашёл."
    out = ""
    if rows:
        out += "Из списка MCP: " + "; ".join(rows) + ". "
    if gh:
        out += "На GitHub: " + _external("; ".join(gh), "github") + ". "
    return out + "Чтобы поставить, скажите «установи плагин <репозиторий>» — проверю код и спрошу «да»."


# =====================================================================================
# 10. GitHub / CI через gh (только чтение)
# =====================================================================================
GH_NEED = "Нужно поставить gh (brew install gh) и войти: gh auth login."


def _gh(args: list[str], timeout: int = 25):
    if DRY:
        return None, "(тест)"
    if not GH:
        return None, GH_NEED
    try:
        p = subprocess.run([str(GH), *args], capture_output=True, text=True, timeout=timeout, check=False,
                           env={**os.environ, "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1"})
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"gh не ответил: {str(e)[:60]}"
    if p.returncode != 0:
        err = (p.stderr or p.stdout).strip()
        return None, GH_NEED if re.search(r"auth login|not logged|authentication", err, re.I) else "gh: " + err[:150]
    try:
        return json.loads(p.stdout or "[]"), ""
    except ValueError:
        return p.stdout, ""


def gh_prs(kind: str = "authored") -> str:
    flag = "--review-requested=@me" if kind == "review" else "--author=@me"
    data, err = _gh(["search", "prs", flag, "--state=open", "--limit", "8", "--json", "repository,title,number,url"])
    if err:
        return err
    if not data:
        return "Открытых пулл-реквестов нет." if kind != "review" else "Вас никто не просил проверить."
    return f"Открытых PR: {len(data)}. " + _external("; ".join(f"{d['repository']['nameWithOwner']}#{d['number']} {d['title'][:50]}" for d in data), "github")


def gh_issues() -> str:
    data, err = _gh(["search", "issues", "--assignee=@me", "--state=open", "--limit", "8", "--json", "repository,title,number"])
    if err:
        return err
    if not data:
        return "Назначенных на вас задач нет."
    return f"Задач: {len(data)}. " + _external("; ".join(f"{d['repository']['nameWithOwner']}#{d['number']} {d['title'][:50]}" for d in data), "github")


def gh_ci(repo: str = "") -> str:
    repo = repo.strip()
    if repo and not re.fullmatch(r"[\w.-]{1,60}/[\w.-]{1,100}", repo):
        return "Назовите репозиторий как владелец/имя."
    if not repo:
        data, err = _gh(["repo", "list", "--limit", "1", "--json", "nameWithOwner"])
        if err:
            return err
        if not data:
            return "Репозиториев не нашёл."
        repo = data[0]["nameWithOwner"]
    data, err = _gh(["run", "list", "-R", repo, "--limit", "3", "--json", "status,conclusion,name,headBranch"])
    if err:
        return err
    if not data:
        return f"В {repo} запусков CI нет."
    names = {"success": "прошёл", "failure": "упал", "cancelled": "отменён", None: "идёт", "": "идёт"}
    return f"CI {repo}: " + "; ".join(f"{d['name'][:30]} ({d['headBranch']}) — {names.get(d.get('conclusion'), d.get('conclusion'))}"
                                      for d in data)


def gh_code(query: str) -> str:
    query = query.strip()[:120]
    if not query:
        return "Что искать в коде?"
    data, err = _gh(["search", "code", query, "--limit", "5", "--json", "repository,path"])
    if err:
        return err
    if not data:
        return "В коде на GitHub ничего не нашёл."
    return _external("; ".join(f"{d['repository']['nameWithOwner']}: {d['path']}" for d in data), "github")


# =====================================================================================
# 11. Ollama
# =====================================================================================
def _mem_free_gb() -> float:
    try:
        out = subprocess.run(["/usr/bin/vm_stat"], capture_output=True, text=True, timeout=5).stdout
        page = int(re.search(r"page size of (\d+)", out).group(1))
        free = sum(int(re.search(rf"{k}:\s+(\d+)", out).group(1)) for k in ("Pages free", "Pages inactive", "Pages speculative"))
        return round(free * page / 2**30, 1)
    except Exception:  # noqa: BLE001
        return 0.0


def ollama_models() -> str:
    if DRY:
        return "(тест) локальные модели"
    import httpx
    try:
        tags = httpx.get(OLLAMA + "/api/tags", timeout=3).json().get("models", [])
        loaded = [m["name"] for m in httpx.get(OLLAMA + "/api/ps", timeout=3).json().get("models", [])]
    except Exception:  # noqa: BLE001
        return "Ollama не отвечает. Запустите приложение Ollama."
    if not tags:
        return "Локальных моделей нет."
    names = ", ".join(f"{m['name']} {m.get('size', 0) / 2**30:.1f} ГБ" for m in tags[:8])
    return f"Моделей: {len(tags)}: {names}. В памяти сейчас: {', '.join(loaded) or 'ничего'}. Свободно ≈{_mem_free_gb()} ГБ."


def ollama_pull(model: str, state: dict | None = None) -> str:
    model = model.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._:/-]{1,60}", model):
        return "Не разобрал имя модели."
    if DRY:
        return f"(тест) скачал бы {model}"
    import guard

    def go() -> str:
        return _pull_bg(model) + " Это может занять время."
    return guard.ask({} if state is None else state, f"скачать локальную модель {model} (может быть несколько ГБ)", go,
                     key="ollama_pull:" + model, risk="high")


# =====================================================================================
# 12. деплой / автозапуск (283)
# =====================================================================================
def deploy_status() -> str:
    parts = []
    plist = Path.home() / "Library/LaunchAgents/local.altron.assistant.plist"
    parts.append("автозапуск при входе (launchd) " + ("включён" if plist.exists() else "не настроен"))
    try:
        import supervisor
        parts.append("супервизор " + ("работает" if supervisor.alive() else "не запущен"))
    except Exception:  # noqa: BLE001
        pass
    if not DRY:
        try:
            import httpx
            httpx.get("http://127.0.0.1:7777/", timeout=1.5)
            parts.append("сервер на 7777 отвечает")
        except Exception:  # noqa: BLE001
            parts.append("сервер на 7777 не отвечает")
    return "Запуск: " + ", ".join(parts) + ". Облачного/headless-запуска нет: Альтрон работает на этом Mac."


# =====================================================================================
# голос, инструменты, selftest
# =====================================================================================
_MIN = {"пять": 5, "десять": 10, "пятнадцать": 15, "двадцать": 20, "тридцать": 30, "час": 60}
R_FIND = re.compile(r"^(?:найди|подбери|поищи)\s+инструмент(?:\s+(?:для|чтобы|под))?\s+(.+)$")
R_FIND2 = re.compile(r"^какой\s+(?:у\s+тебя\s+)?инструмент\s+(?:для|чтобы)\s+(.+)$")
R_STATS = re.compile(r"^(?:покажи\s+)?статистик\w*\s+(?:инструмент\w*|навык\w*)$")
R_HEALTH = re.compile(r"^(?:проверь|протестируй)\s+(?:все\s+)?(?:инструмент\w*|mcp)$")
R_TRACE = re.compile(r"^что\s+ты\s+(?:делал|делала)(?:\s+(?:последни[еей]|за\s+последни[еей]))?\s*(\d+|пять|десять|пятнадцать|двадцать|тридцать)?\s*(?:мин\w*|час\w*)?$")
R_REPLAY = re.compile(r"^(?:куда\s+(?:уйд[её]т|пойд[её]т)\s+фраза|проиграй\s+фразу|проверь\s+маршрут\s+фразы)\s+[«\"']?(.+?)[»\"']?$")
R_PR = re.compile(r"^(?:покажи\s+)?(?:мои|открытые)\s+(?:пулл[- ]?реквест\w*|pull[- ]?request\w*|пр|pr)$")
R_PRREV = re.compile(r"^(?:что|какие)\s+(?:мне\s+)?(?:надо|нужно)?\s*проверить\s+(?:на\s+гитхабе|в\s+гитхабе|в\s+github)$")
R_ISS = re.compile(r"^(?:мои|покажи\s+мои)\s+(?:задачи|issues?|ишью)\s+(?:на\s+гитхабе|в\s+гитхабе|в\s+github|на\s+github)$")
R_CI = re.compile(r"^(?:какой\s+)?статус\s+(?:ci|си-?ай|сборки)(?:\s+([\w.-]+/[\w.-]+))?$")
R_CODE = re.compile(r"^найди\s+в\s+коде\s+на\s+(?:гитхабе|github)\s+(.+)$")
R_MODELS = re.compile(r"^(?:какие\s+(?:у\s+(?:тебя|меня)\s+)?локальные\s+модели|покажи\s+локальные\s+модели|список\s+локальных\s+моделей)$")
R_PULL = re.compile(r"^(?:скачай|загрузи|поставь)\s+(?:локальную\s+)?модель\s+([a-z0-9][a-z0-9._:/-]{1,60})$")
R_SKILL = re.compile(r"^(?:найди|подбери|поищи)\s+(?:навык|плагин|mcp[- ]сервер)(?:\s+(?:для|чтобы|под))?\s+(.+)$")
R_DEPLOY = re.compile(r"^как\s+(?:ты\s+)?запущен|^статус\s+автозапуска$|^ты\s+работаешь\s+(?:в\s+фоне|без\s+окна)$")
R_HOOKS = re.compile(r"^(?:покажи\s+)?хуки$")
R_ASK = re.compile(r"^спроси\s+агента\s+(https?://\S+)\s+(.+)$")


def is_command(text: str) -> bool:
    low = _norm_phrase(text)
    return any(r.search(low) for r in (R_FIND, R_FIND2, R_STATS, R_HEALTH, R_TRACE, R_REPLAY, R_PR, R_PRREV, R_ISS, R_CI, R_CODE,
                                       R_MODELS, R_PULL, R_SKILL, R_DEPLOY, R_HOOKS, R_ASK))


def _norm_phrase(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"^(?:привет,?\s*)?(?:альтрон|altron)[,!\s]*", "", str(t).lower().replace("ё", "е"))).strip(" .!?,")


def handle(t: str, low: str, state: dict) -> str | None:
    s = _norm_phrase(t)
    if m := (R_SKILL.match(s)):
        return find_skill(m.group(1))
    if m := (R_FIND.match(s) or R_FIND2.match(s)):
        return find_tool(m.group(1))
    if R_STATS.match(s):
        return stats_report()
    if R_HEALTH.match(s):
        return health_report()
    if m := R_TRACE.match(s):
        raw = m.group(1)
        n = int(raw) if raw and raw.isdigit() else _MIN.get(raw or "", 10)
        if "час" in s:
            n = 60 if not raw else n * 60
        return trace_report(n)
    if m := R_REPLAY.match(s):
        return replay(m.group(1))
    if R_PR.match(s):
        return gh_prs()
    if R_PRREV.match(s):
        return gh_prs("review")
    if R_ISS.match(s):
        return gh_issues()
    if m := R_CI.match(s):
        return gh_ci(m.group(1) or "")
    if m := R_CODE.match(s):
        return gh_code(m.group(1))
    if R_MODELS.match(s):
        return ollama_models()
    if m := R_PULL.match(s):
        return ollama_pull(m.group(1), state)
    if R_DEPLOY.search(s):
        return deploy_status()
    if R_HOOKS.match(s):
        return hooks_report()
    m = R_ASK.match(re.sub(r"\s+", " ", t.strip()).replace("Спроси агента", "спроси агента", 1))
    if m:
        return ask_agent(m.group(1), m.group(2), state)
    return None


def specs(ToolSpec, P) -> list:
    S = {"type": "string"}
    N = {"type": "integer"}
    return [
        ToolSpec("find_tool", "Найти инструмент Альтрона по описанию задачи (топ-5 из встроенных, плагинов, MCP).",
                 P({"query": S}, ["query"]), category="agent", timeout_seconds=10, run=lambda query: find_tool(query)),
        ToolSpec("tool_stats", "Статистика инструментов за N дней: вызовы, процент ошибок, топ.",
                 P({"days": N}), category="agent", timeout_seconds=15, run=lambda days=7: stats_report(int(days))),
        ToolSpec("check_tools", "Проверить схемы всех инструментов и ответ MCP-серверов.",
                 P({}), category="agent", timeout_seconds=60, run=lambda: health_report()),
        ToolSpec("trace_recent", "Что Альтрон делал последние N минут: фраза → инструменты → ответ.",
                 P({"minutes": N}), category="agent", timeout_seconds=10, run=lambda minutes=10: trace_report(int(minutes))),
        ToolSpec("replay_phrase", "Показать, куда уйдёт фраза (без выполнения).",
                 P({"phrase": S}, ["phrase"]), category="agent", timeout_seconds=10, run=lambda phrase: replay(phrase)),
        ToolSpec("find_skill", "Найти навык/плагин/MCP-сервер под задачу (GitHub + список). Установка — отдельно, с «да».",
                 P({"query": S}, ["query"]), category="agent", timeout_seconds=40, run=lambda query: find_skill(query)),
        ToolSpec("github_prs", "Мои открытые пулл-реквесты на GitHub (только чтение, gh).",
                 P({"review": {"type": "boolean"}}), category="dev", timeout_seconds=30,
                 run=lambda review=False: gh_prs("review" if review else "authored")),
        ToolSpec("github_issues", "Мои назначенные задачи (issues) на GitHub (только чтение).",
                 P({}), category="dev", timeout_seconds=30, run=lambda: gh_issues()),
        ToolSpec("github_ci", "Статус CI последнего запуска репозитория (владелец/имя; пусто — последний репозиторий).",
                 P({"repo": S}), category="dev", timeout_seconds=30, run=lambda repo="": gh_ci(repo)),
        ToolSpec("github_code_search", "Поиск по коду на GitHub (только чтение).",
                 P({"query": S}, ["query"]), category="dev", timeout_seconds=30, run=lambda query: gh_code(query)),
        ToolSpec("ollama_models", "Список локальных моделей Ollama и свободная память.",
                 P({}), category="agent", timeout_seconds=15, run=lambda: ollama_models()),
        ToolSpec("ollama_pull", "Скачать локальную модель Ollama (только после «да»).",
                 P({"model": S}, ["model"]), category="agent", requires_confirmation=True, risk="high", timeout_seconds=15,
                 ask=lambda model: f"скачать локальную модель {model} (может быть несколько ГБ)",
                 run=lambda model: _pull_now(model)),
        ToolSpec("ask_agent", "Спросить другого агента по HTTP (A2A-подобно, только после «да»).",
                 P({"url": S, "text": S}, ["url", "text"]), category="agent", requires_confirmation=True, risk="high",
                 timeout_seconds=120, ask=lambda url, text: f"отправить вопрос агенту {url[:60]}",
                 run=lambda url, text: _post_agent(url, text)),
        ToolSpec("parallel_read", "Несколько только-чтение задач одновременно суб-агентами (до 3), общий итог.",
                 P({"tasks": {"type": "array", "items": S}}, ["tasks"]), category="agent", requires_confirmation=True,
                 risk="medium", timeout_seconds=300, ask=lambda tasks: f"запустить {len(tasks)} суб-агентов только на чтение",
                 run=lambda tasks: run_parallel(list(tasks))),
    ]


def _pull_now(model: str) -> str:
    """Вызывается уже ПОСЛЕ «да» (tools.run_tool → guard.ask)."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9._:/-]{1,60}", model.strip().lower()):
        return "Не разобрал имя модели."
    model = model.strip().lower()

    if DRY:
        return f"Скачиваю {model} в фоне."
    return _pull_bg(model)


def _pull_result(status: int, lines) -> tuple[bool, str]:
    """21.12 hunt-a HA11: итог потока /api/pull. Ошибка приходит строкой {"error": …} при коде 200 — раньше это считалось успехом."""
    if status >= 400:
        return False, f"код {status}"
    last = ""
    for ln in lines:
        try:
            j = json.loads(ln) if ln else {}
        except ValueError:
            continue
        if j.get("error"):
            return False, str(j["error"])[:150]
        last = str(j.get("status") or last)
    return (last == "success"), ("" if last == "success" else f"оборвалось на «{last or 'начале'}»")


def _pull_bg(model: str) -> str:
    """21.12 hunt-a HA11: Ollama не запущена — честно сразу; итог скачивания (и ошибку) — сказать, а не только в журнал."""
    import httpx
    try:
        httpx.get(OLLAMA + "/api/version", timeout=2)
    except Exception:  # noqa: BLE001
        return "Ollama не отвечает — запустите приложение Ollama и повторите. Модель не скачиваю."

    def bg():
        try:
            with httpx.stream("POST", OLLAMA + "/api/pull", json={"name": model, "stream": True}, timeout=None) as r:
                ok, err = _pull_result(r.status_code, r.iter_lines())
        except Exception as e:  # noqa: BLE001
            ok, err = False, str(e)[:150]
        _log("hub_ollama_pull", model=model, ok=ok, **({"error": err} if err else {}))
        try:
            A.STATE["_progress_said"] = False
            A.progress(f"Модель {model} скачана." if ok else f"Модель {model} не скачалась: {err}.")
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=bg, daemon=True).start()
    return f"Скачиваю {model} в фоне, скажу, когда закончу."


def selftest() -> bool:
    ok = True
    # поиск: должен находить громкость и вайфай по-русски
    import tools
    names = {s.name for s in tools.SPECS}
    r = [x["name"] for x in tool_search("сделай громче звук", 5)]
    ok &= any("volume" in n for n in r) if any("volume" in n for n in names) else True
    ok &= tool_search("zzzxqv", 5) == []
    # сжатие
    big = "\x1b[31mline\x1b[0m\n" * 400 + "Traceback boom\n" + "tail\n" * 5
    c = compress(big, 300)
    ok &= len(c) < 700 and "\x1b" not in c
    ok &= compress("коротко", 100) == "коротко"
    js = json.dumps([{"a": i, "b": "x" * 30} for i in range(200)])
    ok &= compress(js, 200).startswith("[JSON")
    # хуки: выключено по умолчанию → ничего
    ok &= fire("on_reply", text="x") == [] and fire("bogus") == []
    # параллель: лимит глубины и общий итог
    ok &= "глубоко" in run_parallel(["a"], depth=2)
    ok &= run_parallel(["a", "b"], 0).count("(тест)") == 2
    # статистика и трасса не падают
    ok &= isinstance(stats_report(1), str) and isinstance(trace_report(5), str)
    # проверка инструментов
    ok &= _schema_problems("ok_name", {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]}) == []
    ok &= bool(_schema_problems("bad", {"type": "object", "properties": {}, "required": ["z"]}))
    # голос
    ok &= is_command("найди инструмент для громкости") and is_command("статистика инструментов") and is_command("проверь инструменты")
    ok &= is_command("что ты делал последние 10 минут") and is_command("статус CI") and is_command("какие локальные модели")
    ok &= not is_command("включи музыку") and not is_command("найди в интернете курс доллара")
    ok &= handle("включи музыку", "включи музыку", {}) is None
    ok &= "инструмент" in (handle("проверь инструменты", "", {}) or "")
    # A2A: карточка и отказ без http
    ok &= build_card()["skills"] and "http" in ask_agent("ftp://x", "q")
    # спеки
    names_new = [s.name for s in specs(tools.ToolSpec, tools.P)]
    allnames = [s.name for s in tools.SPECS]
    ok &= len(set(names_new)) == len(names_new) and len(set(allnames)) == len(allnames)
    return bool(ok)

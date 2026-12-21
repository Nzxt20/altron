"""Воркфлоу как в n8n: граф шагов в YAML, без внешних зависимостей (только yaml).

Файл config/workflows/<имя>.yaml:
  name: утренний обзор
  vars: {тема: новости}
  start: s1            # необязательно, иначе первый узел
  nodes:
    - {id: s1, type: phrase, text: "что важного", next: s2}
    - {id: s2, type: llm, prompt: "Сократи до 2 фраз: {prev}", next: s3}
    - {id: s3, type: condition, expr: "contains:важно", then: s4, else: s5}
    - {id: s4, type: notify, text: "{prev}"}
Типы: phrase | llm | shell (только «safe») | http_get (чужой текст завёрнут) | condition
      (contains:x / equals:x / empty, спереди можно «not ») | mcp (tool: mcp__srv__tool, args) | notify.
В шаблонах: {prev} — выход прошлого шага, {vars.имя}/{имя} — переменные. Лимит — 30 шагов.
Круг 3: trigger: {type: schedule, every: 30m | at: "08:30", days: weekdays} | {type: event, event: email, match: "счёт"}
  | {type: phrase, regex: "^как сайт"}; в шагах {event}/{text}/{line}. «схема воркфлоу <имя>» — Mermaid+HTML,
  «следи за файлом <путь> по <шаблон> запускай воркфлоу <имя>».
Команды: «запусти воркфлоу <имя>», «какие воркфлоу», «создай воркфлоу: <описание>» (после «да»).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WF_DIR = ROOT / "config" / "workflows"
MAX_STEPS = 30
TYPES = ("phrase", "llm", "shell", "http_get", "condition", "mcp", "notify")


def _A():
    import altron as A
    return A


def _slug(s: str) -> str:
    s = re.sub(r"[^\w\-]+", "_", s.strip().lower(), flags=re.U).strip("_")
    return s[:40] or "workflow"


# ---------- загрузка и проверка ----------
def validate(wf) -> list[str]:
    errs = []
    if not isinstance(wf, dict) or not isinstance(wf.get("nodes"), list) or not wf["nodes"]:
        return ["нет списка nodes"]
    ids = set()
    for n in wf["nodes"]:
        if not isinstance(n, dict) or "id" not in n or n.get("type") not in TYPES:
            errs.append(f"плохой узел: {str(n)[:60]}")
            continue
        if str(n["id"]) in ids:
            errs.append(f"повтор id {n['id']}")
        ids.add(str(n["id"]))
    for n in wf["nodes"]:
        if not isinstance(n, dict):
            continue
        for k in ("next", "then", "else"):
            if n.get(k) and str(n[k]) not in ids:
                errs.append(f"{n.get('id')}: {k} -> нет узла {n[k]}")
        t = n.get("type")
        need = {"phrase": "text", "llm": "prompt", "shell": "cmd", "http_get": "url",
                "condition": "expr", "mcp": "tool", "notify": "text"}.get(t)
        if need and not n.get(need):
            errs.append(f"{n.get('id')}: нет поля {need}")
        if t == "shell":
            pass  # вердикт проверяется при запуске
    if wf.get("start") and str(wf["start"]) not in ids:
        errs.append("start указывает в пустоту")
    return errs


def list_workflows() -> list[str]:
    return sorted(p.stem for p in WF_DIR.glob("*.yaml")) if WF_DIR.exists() else []


def load(name: str) -> dict | None:
    import yaml
    p = WF_DIR / f"{_slug(name)}.yaml"
    if not p.exists():
        for q in WF_DIR.glob("*.yaml"):      # по полю name или подстроке
            try:
                d = yaml.safe_load(q.read_text(encoding="utf-8")) or {}
            except Exception:  # noqa: BLE001
                continue
            if name.strip().lower() in (str(d.get("name", "")).lower(), q.stem.lower()):
                return d
        return None
    return yaml.safe_load(p.read_text(encoding="utf-8"))


# ---------- выполнение ----------
def _tpl(s, prev: str, vars_: dict, quote: bool = False) -> str:
    """quote=True — для shell: подставленные значения в кавычках shlex.quote (#253, аудит 21.12)."""
    import shlex
    q = shlex.quote if quote else str

    def rep(m):
        k = m.group(1)
        if k == "prev":
            return q(str(prev))
        k = k.removeprefix("vars.")
        return q(str(vars_[k])) if k in vars_ else m.group(0)
    return re.sub(r"\{([\w.]+)\}", rep, str(s))


def _cond(expr: str, prev: str) -> bool:
    e = expr.strip()
    neg = False
    if e.lower().startswith("not "):
        neg, e = True, e[4:].strip()
    kind, _, arg = e.partition(":")
    kind, arg = kind.strip().lower(), arg.strip().lower()
    p = (prev or "").lower()
    if kind == "contains":
        r = arg in p
    elif kind == "equals":
        r = p.strip() == arg
    elif kind == "empty":
        r = not p.strip()
    else:
        raise ValueError(f"не знаю условие «{expr}»")
    return (not r) if neg else r


def _step(n: dict, prev: str, vars_: dict, state: dict) -> str:
    A = _A()
    t = n["type"]
    if t == "phrase":
        return str(A.handle(_tpl(n["text"], prev, vars_)) or "")
    if t == "llm":
        import open_brain
        text, _m = open_brain.chat("notes", [{"role": "user", "content": _tpl(n["prompt"], prev, vars_)}],
                                   max_tokens=int(n.get("max_tokens", 800)))
        return str(text or "").strip()
    if t == "shell":
        import security as Sec
        cmd = _tpl(n["cmd"], prev, vars_, quote=True)
        v = Sec.check_shell(cmd)
        if v["verdict"] != "safe":
            raise RuntimeError(f"команду не запускаю ({v['verdict']}: {v.get('reason','')})")
        import subprocess
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=int(n.get("timeout", 30)))
        return (r.stdout or r.stderr or "").strip()[:4000]
    if t == "http_get":
        import security as Sec
        url = _tpl(n["url"], prev, vars_)
        r = Sec.safe_get(url, timeout=10)
        return Sec.wrap_external(r.text[:20000], url)
    if t == "mcp":
        import tools
        args = {k: (_tpl(v, prev, vars_) if isinstance(v, str) else v) for k, v in (n.get("args") or {}).items()}
        r = tools.run_tool(n["tool"], args, state)
        if not r.get("ok", True):
            raise RuntimeError(str(r.get("error", "ошибка инструмента"))[:200])
        return str(r.get("result", ""))
    if t == "notify":
        msg = _tpl(n["text"], prev, vars_)
        A.progress(msg)
        return msg
    raise ValueError(f"тип {t}")


def run(wf: dict, state: dict | None = None, extra: dict | None = None, prev0: str = "") -> str:
    errs = validate(wf)
    if errs:
        return "Воркфлоу сломан: " + "; ".join(errs[:3])
    state = _A().STATE if state is None else state
    nodes = {str(n["id"]): n for n in wf["nodes"]}
    vars_ = dict(wf.get("vars") or {})
    vars_.update(extra or {})
    cur = str(wf.get("start") or wf["nodes"][0]["id"])
    prev, steps = prev0, 0
    while cur:
        steps += 1
        if steps > MAX_STEPS:
            return f"Остановил: больше {MAX_STEPS} шагов (возможно, зациклено). Последний ответ: {prev[:200]}"
        n = nodes[cur]
        try:
            if n["type"] == "condition":
                nxt = n.get("then") if _cond(n["expr"], prev) else n.get("else")
                cur = str(nxt) if nxt else ""
                continue
            prev = _step(n, prev, vars_, state)
        except Exception as e:  # noqa: BLE001
            try:
                _A().log("workflow_error", node=cur, error=str(e)[:200])
            except Exception:  # noqa: BLE001
                pass
            return f"Воркфлоу остановился на шаге «{cur}»: {str(e)[:150]}"
        cur = str(n["next"]) if n.get("next") else ""
    return prev or "Воркфлоу выполнен."


def run_by_name(name: str, state: dict | None = None) -> str:
    wf = load(name)
    if not wf:
        return f"Воркфлоу «{name}» не нашёл. Скажите «какие воркфлоу»."
    return run(wf, state)


# ---------- триггеры, схема, слежение за строками (494, 568, 650, 917) ----------
STATE_F = ROOT / "memory" / "workflow_state.json"
LINES_F = ROOT / "memory" / "line_watch.json"
_local = threading.local()
MIN_GAP = 30.0
EXTERNAL_EVENTS = ("email", "payment", "line", "tg", "web")


def _jload(p, default):
    import events
    return events.load_json_safe(p, default) or default


def _jsave(p, data) -> None:
    import events
    events.atomic_write(p, json.dumps(data, ensure_ascii=False))


def _triggers(wf: dict) -> list[dict]:
    t = wf.get("trigger") or wf.get("triggers") or []
    t = [t] if isinstance(t, dict) else t
    return [x for x in t if isinstance(x, dict) and x.get("type") in ("schedule", "event", "phrase")]


def all_triggers() -> list[tuple[str, dict, dict]]:
    import yaml
    out = []
    for name in list_workflows():
        try:
            wf = yaml.safe_load((WF_DIR / f"{name}.yaml").read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            continue
        for tr in _triggers(wf):
            out.append((name, wf, tr))
    return out


def _interval(s) -> int:
    m = re.match(r"^\s*(\d+)\s*(s|с|m|м|мин|min|h|ч|d|д)?\w*\s*$", str(s), flags=re.I)
    if not m:
        return 0
    n, u = int(m.group(1)), (m.group(2) or "m").lower()
    return n * (1 if u in ("s", "с") else 3600 if u in ("h", "ч") else 86400 if u in ("d", "д") else 60)


def _run_bg(name: str, wf: dict, extra: dict, prev0: str = "", now: float | None = None) -> bool:
    """Запуск по триггеру в потоке. Не чаще раза в MIN_GAP с на воркфлоу (защита от шторма и петель)."""
    if getattr(_local, "in_wf", False):
        return False
    now = time.time() if now is None else now
    st = _jload(STATE_F, {})
    if now - st.get(name, 0) < MIN_GAP:
        return False
    st[name] = now
    _jsave(STATE_F, st)

    def go():
        _local.in_wf = True
        try:
            out = run(wf, None, extra, prev0)
            try:
                _A().log("workflow_triggered", name=name, out=out[:100])
            except Exception:  # noqa: BLE001
                pass
        finally:
            _local.in_wf = False
    threading.Thread(target=go, daemon=True, name=f"wf-{name}").start()
    return True


def _data_text(data: dict) -> str:
    return " ".join(str(v) for v in data.values() if isinstance(v, (str, int, float)))[:3000]


def fire_event(event: str, data: dict) -> int:
    """Из events.emit: воркфлоу с trigger {type: event, event: email, match: "счёт"} (917)."""
    if getattr(_local, "in_wf", False) or event in ("phrase", "answer") and not WF_DIR.exists():
        return 0
    n = 0
    for name, wf, tr in all_triggers():
        if tr["type"] != "event" or str(tr.get("event")) != event:
            continue
        txt = _data_text(data)
        if tr.get("match") and not re.search(str(tr["match"]), txt, flags=re.I):
            continue
        if event in EXTERNAL_EVENTS:
            import security as Sec
            body = Sec.wrap_external(txt, f"event:{event}", mark=False)
        else:
            body = txt
        extra = {"event": event, "text": body}
        extra.update({k: str(v)[:300] for k, v in data.items() if isinstance(v, (str, int, float))})
        if _run_bg(name, wf, extra, body):
            n += 1
    return n


def phrase_answer(text: str, state: dict | None = None) -> str | None:
    """trigger {type: phrase, regex: "^как дела на сайте"} — воркфлоу отвечает на фразу."""
    for name, wf, tr in all_triggers():
        if tr["type"] == "phrase" and tr.get("regex"):
            try:
                if re.search(str(tr["regex"]), (text or "").strip(), flags=re.I):
                    return run(wf, state, {"text": text})
            except re.error:
                continue
    return None


def _due_schedule(tr: dict, last: float, now: float) -> bool:
    import datetime as dt
    if tr.get("every"):
        sec = _interval(tr["every"])
        return bool(sec) and now - last >= sec
    if tr.get("at"):
        d = dt.datetime.fromtimestamp(now)
        days = str(tr.get("days", "daily"))
        if days == "weekdays" and d.weekday() >= 5:
            return False
        try:
            h, m = map(int, str(tr["at"]).split(":"))
        except ValueError:
            return False
        slot = d.replace(hour=h, minute=m, second=0, microsecond=0).timestamp()
        return now >= slot and last < slot
    return False


def tick(now: float | None = None) -> dict:
    """Из events.process (раз в ~30 с): расписание + слежение за строками + подсказка об автоматизации."""
    now = time.time() if now is None else now
    res = {"scheduled": 0, "lines": 0}
    st = _jload(STATE_F, {})
    for name, wf, tr in all_triggers():
        if tr["type"] != "schedule":
            continue
        if name not in st:        # первый раз видим: отсчёт от сейчас (не запускать сразу)
            st[name] = now if tr.get("every") else now - 1
            _jsave(STATE_F, st)
            if tr.get("every"):
                continue
        if _due_schedule(tr, st.get(name, 0), now) and _run_bg(name, wf, {"event": "schedule"}, "", now):
            res["scheduled"] += 1
    res["lines"] = poll_lines(now)
    try:
        import dialog_tools
        dialog_tools.suggest_tick(now)
    except Exception:  # noqa: BLE001
        pass
    return res


# --- поток строк (650)
def _read_new(w: dict, cap: int = 65536) -> list[str]:
    p = Path(w["path"])
    try:
        size = p.stat().st_size
    except OSError:
        return []
    pos = w.get("pos", 0)
    if size < pos:
        pos = 0               # файл пересоздан
    if size == pos:
        w["pos"] = pos
        return []
    with open(p, "rb") as f:
        f.seek(pos)
        chunk = f.read(cap)
    cut = chunk.rfind(b"\n")
    if cut < 0:
        return []
    w["pos"] = pos + cut + 1
    return chunk[:cut].decode("utf-8", "replace").splitlines()


def poll_lines(now: float | None = None, max_runs: int = 5) -> int:
    ws = _jload(LINES_F, [])
    runs = 0
    changed = False
    for w in ws:
        old = w.get("pos")
        lines = _read_new(w)
        changed = changed or w.get("pos") != old
        try:
            rx = re.compile(w["regex"], re.I)
        except re.error:
            continue
        for ln in lines:
            if runs >= max_runs:
                break
            if rx.search(ln):
                wf = load(w["workflow"])
                if not wf:
                    break
                import security as Sec
                wrapped = Sec.wrap_external(ln[:1500], "log:" + Path(w["path"]).name, mark=False)
                if getattr(_local, "in_wf", False):
                    break
                runs += 1
                threading.Thread(target=run, args=(wf, None, {"line": wrapped, "event": "line"}, wrapped), daemon=True).start()
    if changed:
        _jsave(LINES_F, ws)
    return runs


def add_line_watch(path: str, regex: str, workflow: str) -> str:
    import security_ops
    ok, why = security_ops.safe_path(path)
    if not ok:
        return f"Этот файл не трогаю: {why}."
    p = Path(os.path.expanduser(path))
    if not p.is_file():
        return f"Файла {path} нет."
    if len(regex) > 80:
        return "Шаблон строки слишком длинный."
    try:
        re.compile(regex)
    except re.error:
        return "Шаблон строки не разобрал."
    if not load(workflow):
        return f"Воркфлоу «{workflow}» не нашёл."
    ws = [w for w in _jload(LINES_F, []) if not (w["path"] == str(p) and w["workflow"] == workflow)]
    ws.append({"path": str(p), "regex": regex, "workflow": workflow, "pos": p.stat().st_size})
    _jsave(LINES_F, ws)
    return f"Слежу за {p.name}: на каждую новую строку с «{regex}» запускаю воркфлоу «{workflow}»."


# --- схема (494)
def to_mermaid(wf: dict) -> str:
    def lab(s):
        return str(s).replace('"', "'").replace("\n", " ")[:50]
    lines = ["flowchart TD"]
    for n in wf.get("nodes", []):
        i = re.sub(r"\W", "_", str(n["id"]))
        t = n.get("type")
        body = n.get("text") or n.get("prompt") or n.get("cmd") or n.get("url") or n.get("expr") or n.get("tool") or ""
        if t == "condition":
            lines.append(f'  {i}{{"{lab(body)}?"}}')
            for k, word in (("then", "да"), ("else", "нет")):
                if n.get(k):
                    lines.append(f'  {i} -->|{word}| {re.sub(chr(92)+"W", "_", str(n[k]))}')
        else:
            lines.append(f'  {i}["{lab(str(t) + ": " + str(body))}"]')
            if n.get("next"):
                lines.append(f'  {i} --> {re.sub(chr(92)+"W", "_", str(n["next"]))}')
    for k, (nm, _w, tr) in enumerate([(None, None, x) for x in _triggers(wf)]):
        lines.append(f'  T{k}(["триггер: {lab(tr.get("type"))} {lab(tr.get("event") or tr.get("every") or tr.get("at") or tr.get("regex") or "")}"]) --> '
                     + re.sub(r"\W", "_", str(wf.get("start") or wf["nodes"][0]["id"])))
    return "\n".join(lines)


def export_html(name: str, out_dir: Path | None = None) -> str:
    wf = load(name)
    if not wf:
        return ""
    import html
    out_dir = out_dir or (ROOT / "memory")
    src = to_mermaid(wf)
    page = ("<!doctype html><meta charset=utf-8><title>" + html.escape(str(wf.get("name", name))) + "</title>"
            "<body style='font-family:sans-serif;margin:24px'><h2>" + html.escape(str(wf.get("name", name))) + "</h2>"
            "<pre class=mermaid>" + html.escape(src) + "</pre>"
            "<details><summary>Текст схемы (Mermaid)</summary><pre>" + html.escape(src) + "</pre></details>"
            "<script type=module>import m from 'https://cdn.jsdelivr.net/npm/mermaid@10.9.0/dist/mermaid.esm.min.mjs';"
            "m.initialize({startOnLoad:true});</script></body>")
    p = out_dir / f"workflow_{_slug(name)}.html"
    import events
    events.atomic_write(p, page)
    (out_dir / f"workflow_{_slug(name)}.mmd").write_text(src + "\n", encoding="utf-8")
    return str(p)


def _cmd_extra(t: str, low: str, state: dict) -> str | None:
    m = re.match(r"^(покажи )?(схему|граф) воркфлоу\s+(.+)$|^экспортируй воркфлоу\s+(.+?)(\s+в (mermaid|мермейд|схему|html))?$", t, flags=re.I)
    if m:
        name = (m.group(3) or m.group(4)).strip(" «»\"'")
        p = export_html(name)
        if not p:
            return f"Воркфлоу «{name}» не нашёл."
        if not os.environ.get("ALTRON_SELFTEST"):
            import subprocess
            subprocess.run(["open", p], check=False)
        return f"Схема воркфлоу «{name}» готова: {p}. Открываю в браузере."
    if re.match(r"^(какие )?триггеры воркфлоу$|^что запускается само$", low):
        rows = []
        for name, _wf, tr in all_triggers():
            what = tr.get("event") or tr.get("every") or tr.get("at") or tr.get("regex") or ""
            rows.append(f"{name}: {tr['type']} {what}")
        return "Триггеры: " + "; ".join(rows) if rows else "Триггеров нет. Добавьте в yaml воркфлоу строку trigger: {type: schedule, every: 30m}."
    m = re.match(r"^следи за (?:файлом|логом)\s+(\S+)\s+(?:по|на|где)\s+(?:строк\w*\s+)?(.+?)\s+(?:и\s+)?запускай воркфлоу\s+(.+)$", t, flags=re.I)
    if m:
        import guard
        path, rx, wfn = m.group(1).strip("«»\"'"), m.group(2).strip(" «»\"'"), m.group(3).strip(" «»\"'.")
        return guard.ask(state, f"следить за файлом {path} и запускать воркфлоу «{wfn}»",
                         lambda: add_line_watch(path, rx, wfn), key=f"linewatch:{path}:{wfn}", risk="medium")
    if re.match(r"^какие слежения( за логами)?$", low):
        ws = _jload(LINES_F, [])
        return "Слежу: " + "; ".join(f"{Path(w['path']).name} → {w['workflow']}" for w in ws) if ws else "Ни за какими файлами не слежу."
    m = re.match(r"^перестань следить за (?:файлом |логом )?(\S+)$", t, flags=re.I)
    if m:
        key = Path(os.path.expanduser(m.group(1).strip("«»\"'"))).name
        ws = _jload(LINES_F, [])
        keep = [w for w in ws if Path(w["path"]).name != key]
        _jsave(LINES_F, keep)
        return "Перестал." if len(keep) < len(ws) else "Такого слежения нет."
    return None


# ---------- создание ----------
def draft(description: str) -> str:
    import open_brain
    sys_p = ("Составь воркфлоу в YAML для голосового ассистента. Формат: name, vars (необязательно), nodes — список "
             "{id,type,...,next}. Типы: phrase(text), llm(prompt, {prev}), shell(cmd), http_get(url), "
             "condition(expr: contains:x|equals:x|empty|not ..., then, else), mcp(tool,args), notify(text). "
             "Только YAML, без пояснений и без ```.")
    text, _m = open_brain.chat("coder", [{"role": "system", "content": sys_p},
                                         {"role": "user", "content": description}], max_tokens=900)
    return re.sub(r"^```\w*\n|\n```\s*$", "", str(text or "").strip())


def create(description: str, state: dict) -> str:
    import yaml
    import guard
    try:
        raw = draft(description)
        wf = yaml.safe_load(raw)
    except Exception as e:  # noqa: BLE001
        return f"Не получилось составить воркфлоу: {str(e)[:100]}"
    errs = validate(wf)
    if errs:
        return "Черновик получился с ошибками: " + "; ".join(errs[:2]) + ". Попробуйте описать проще."
    name = _slug(str(wf.get("name") or description[:30]))
    path = WF_DIR / f"{name}.yaml"

    def save():
        import events
        events.atomic_write(path, raw + "\n")
        return f"Сохранил воркфлоу «{name}»."
    return guard.ask(state, f"сохранить воркфлоу «{name}» из {len(wf['nodes'])} {__import__('ru_plural').word(len(wf['nodes']), 'шага', 'шагов', 'шагов')}", save,
                     key=f"wf_create:{name}", risk="medium")


# ---------- команды ----------
def command(text: str, state: dict) -> str | None:
    t = (text or "").strip()
    low = t.lower().rstrip(".!?")
    if re.match(r"^какие (у (меня|тебя) )?воркфлоу$|^(список|покажи) воркфлоу$", low):
        names = list_workflows()
        return "Воркфлоу: " + ", ".join(names) if names else "Воркфлоу пока нет."
    r = _cmd_extra(t, low, state)
    if r:
        return r
    m = re.match(r"^(запусти|выполни) воркфлоу\s+(.+)$", t, flags=re.I)
    if m:
        return run_by_name(m.group(2).strip(" «»\"'"), state)
    m = re.match(r"^создай воркфлоу\s*[:,—-]\s*(.+)$", t, flags=re.I | re.S)
    if m:
        return create(m.group(1).strip(), state)
    return None


def selftest() -> bool:
    global WF_DIR
    import tempfile
    import types
    import altron as A
    import yaml
    saved = WF_DIR
    sent, said = [], []
    old = (A.handle, A.progress)
    with tempfile.TemporaryDirectory() as td:
        WF_DIR = Path(td)
        try:
            A.handle = lambda ph, fallback=None: f"ответ на {ph}"
            A.progress = lambda t: said.append(t)
            wf = {"name": "т", "vars": {"x": "Ы"}, "nodes": [
                {"id": "a", "type": "phrase", "text": "привет {x}", "next": "c"},
                {"id": "c", "type": "condition", "expr": "contains:ответ", "then": "n", "else": "z"},
                {"id": "n", "type": "notify", "text": "ок: {prev}"},
                {"id": "z", "type": "notify", "text": "нет"}]}
            assert not validate(wf)
            assert run(wf) == "ок: ответ на привет Ы" and said, said
            wf["nodes"][1]["expr"] = "not contains:ответ"
            assert run(wf) == "нет"
            # цикл → лимит
            loop = {"nodes": [{"id": "a", "type": "notify", "text": "x", "next": "a"}]}
            assert "Остановил" in run(loop)
            # shell: опасное отказывается, безопасное идёт
            bad = {"nodes": [{"id": "a", "type": "shell", "cmd": "rm -rf ~/x"}]}
            assert "не запускаю" in run(bad)
            ok = {"nodes": [{"id": "a", "type": "shell", "cmd": "echo hi"}]}
            assert run(ok) == "hi", run(ok)
            # llm подмена
            import open_brain
            oc = open_brain.chat
            open_brain.chat = lambda ch, m, **k: ("кратко: " + m[0]["content"], "m")
            try:
                w = {"nodes": [{"id": "a", "type": "phrase", "text": "q", "next": "b"},
                               {"id": "b", "type": "llm", "prompt": "сократи {prev}"}]}
                assert run(w).startswith("кратко: сократи ответ"), run(w)
            finally:
                open_brain.chat = oc
            # ошибки валидации и команды
            assert validate({"nodes": [{"id": "a", "type": "phrase", "text": "x", "next": "q"}]})
            (WF_DIR / "демо.yaml").write_text(yaml.safe_dump(ok, allow_unicode=True), encoding="utf-8")
            assert "демо" in command("какие воркфлоу", {})
            assert command("запусти воркфлоу демо", {}) == "hi"
            assert command("привет", {}) is None
            assert _selftest_r3(Path(td))
            return True
        finally:
            A.handle, A.progress = old
            WF_DIR = saved


def _selftest_r3(d: Path) -> bool:
    global STATE_F, LINES_F
    import yaml
    saved = (STATE_F, LINES_F)
    STATE_F, LINES_F = d / "wstate.json", d / "lines.json"
    old = (_A().handle, _A().progress)
    try:
        said = []
        _A().handle = lambda ph, fallback=None: f"ответ на {ph}"
        _A().progress = said.append
        nodes = [{"id": "a", "type": "notify", "text": "письмо: {event} {text}", "next": "c"},
                 {"id": "c", "type": "condition", "expr": "contains:счёт", "then": "b", "else": "z"},
                 {"id": "b", "type": "notify", "text": "платёж!"}, {"id": "z", "type": "notify", "text": "мимо"}]
        wf = {"name": "почта", "trigger": [{"type": "event", "event": "email", "match": "счёт"},
                                           {"type": "schedule", "every": "1h"}, {"type": "phrase", "regex": "^как почта$"}], "nodes": nodes}
        (d / "почта.yaml").write_text(yaml.safe_dump(wf, allow_unicode=True), encoding="utf-8")
        global WF_DIR
        sv = WF_DIR
        WF_DIR = d
        try:
            assert len(all_triggers()) == 3 and not validate(wf)
            assert fire_event("email", {"subject": "нет ничего"}) == 0
            assert fire_event("email", {"subject": "счёт на оплату"}) == 1      # запущено в потоке
            time.sleep(0.4)
            assert any("платёж" in x for x in said), said
            assert fire_event("email", {"subject": "счёт ещё"}) == 0           # шторм: не чаще MIN_GAP
            assert phrase_answer("как почта") is not None and phrase_answer("привет") is None
            # расписание: «every 1h» — первый тик только запоминает, через час запускает
            STATE_F.unlink(missing_ok=True)
            assert tick(1000.0)["scheduled"] == 0
            assert tick(1000.0 + 3700)["scheduled"] == 1
            time.sleep(0.2)
            # схема
            mm = to_mermaid(wf)
            assert mm.startswith("flowchart TD") and "-->|да| b" in mm and "триггер" in mm, mm
            hp = export_html("почта", d)
            assert hp.endswith(".html") and "mermaid" in Path(hp).read_text(encoding="utf-8")
            # поток строк
            log = d / "app.log"
            log.write_text("старая ERROR\n")
            wf2 = {"name": "алерт", "nodes": [{"id": "n", "type": "notify", "text": "ошибка: {line}"}]}
            (d / "алерт.yaml").write_text(yaml.safe_dump(wf2, allow_unicode=True), encoding="utf-8")
            import security_ops
            orig = security_ops.safe_path
            security_ops.safe_path = lambda p, **k: (True, "")
            try:
                assert "Слежу" in add_line_watch(str(log), "ERROR", "алерт")
            finally:
                security_ops.safe_path = orig
            said.clear()
            with open(log, "a") as f:
                f.write("всё хорошо\nnew ERROR 42\nнеполная ERR")
            assert poll_lines() == 1
            time.sleep(0.3)
            assert any("new ERROR 42" in x for x in said) and not any("старая" in x for x in said), said
            assert poll_lines() == 0
            assert command("какие слежения", {}) and command("триггеры воркфлоу", {})
        finally:
            WF_DIR = sv
        return True
    finally:
        _A().handle, _A().progress = old
        STATE_F, LINES_F = saved


if __name__ == "__main__":
    print(selftest())

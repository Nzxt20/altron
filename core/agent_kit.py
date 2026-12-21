"""Ядро агентного цикла Альтрона (02.12.2026, по находкам Jarvis-репо: OpenClaw, moltis, isair, vierisid, Mark-LVII).

Всё здесь — маленькие чистые функции без сети, их зовут shell_agent / task_agent / tools / intents / meaning:

    repeat_note(sess, name, args, out)   # защита от зацикливания: 3-й одинаковый вызов → подсказка, повтор ошибки → ход без инструментов
    coerce_args(schema, args)            # приведение аргументов инструмента к типам схемы («40%» → 40, «да» → True)
    provider_error(status, text)         # разбор ошибки провайдера → rate | auth | context | bad_request | server | network
    breaker_fail / breaker_ok / breaker_open   # 3 сбоя подряд у модели → пауза 60 с
    select_tools(text, schemas, k)       # отбор 3–8 инструментов под запрос + мета-инструмент tool_search
    steer / drain / cancel               # новая фраза во время работы агента → в его следующий шаг; «стоп задачу»
    journal_save / journal_load / journal_clear   # прерванная задача продолжается после рестарта
    outcome(sess, text)                  # честный статус: done | unsure | failed (по проверке, а не по «Готово»)
    plan_steps(goal, ask)                # планировщик многошаговой задачи (чек-лист)
    prompt(name, default, **vars)        # библиотека промптов: config/prompts/<name>.md переопределяет код
    split_compound(text) / slots(template, text)  # составные команды и слоты
    policy(conf, harm, question)         # правило «уверенность × вред»: do | confirm | repeat
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOURNAL = ROOT / "memory" / "agent_journal.json"
PROMPTS = ROOT / "config" / "prompts"
_lock = threading.RLock()


# ---------- 1. защита от зацикливания (OpenClaw tool-repeat-guard, moltis tool_loop_detector) ----------
HARD_TURNS = 40   # ходов мозга за один заход агента (shell_agent.MAX_STEPS считает только команды)


def _h(name: str, args) -> str:
    s = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(f"{name}:{s}".encode()).hexdigest()[:12]


def _err_of(out: str) -> str:
    """Короткий «отпечаток» ошибки из ответа инструмента ('' — не ошибка)."""
    try:
        d = json.loads(out)
    except (TypeError, ValueError):
        d = None
    if isinstance(d, dict):
        if d.get("error"):
            return str(d["error"])[:120]
        if d.get("exit") not in (0, None):
            tail = str(d.get("output", "")).strip().splitlines()[-1:] or [""]
            return f"exit {d['exit']}: {tail[0][:100]}"
        return ""
    s = str(out or "")
    return s[:120] if re.match(r"^(не получилось|ошибка|error|traceback)", s.strip(), re.I) else ""


def repeat_note(sess: dict, name: str, args, out: str) -> str | None:
    """После каждого вызова инструмента. Вернёт подсказку для мозга (дописать в ответ инструмента) или None.
    Ставит sess["no_tools_next"] — следующий ход без инструментов (подумать), sess["loop_stop"] — пора остановиться."""
    rk = sess.setdefault("_rep", {"calls": {}, "errs": {}})
    h = _h(name, args)
    n = rk["calls"][h] = rk["calls"].get(h, 0) + 1
    err = _err_of(out)
    note = None
    if err:
        e = re.sub(r"\d+", "#", err)
        m = rk["errs"][e] = rk["errs"].get(e, 0) + 1
        if m == 2:
            sess["no_tools_next"] = True
            note = ("Эта ошибка уже была. Следующий ход — без инструментов: коротко подумай, почему, "
                    "и выбери ДРУГОЙ подход (другая команда, путь, способ).")
        elif m >= 4:
            sess["loop_stop"] = "одна и та же ошибка повторилась 4 раза"
    if n == 3:
        note = (note + " " if note else "") + ("Ты уже 3 раза вызвал это с теми же параметрами — результат не изменится. "
                                               "Смени подход.")
    elif n >= 5:
        sess["loop_stop"] = f"«{name}» с теми же параметрами {__import__('ru_plural').pl(n, 'раз', 'раза', 'раз')}"
    return note


def turn_tick(sess: dict) -> str | None:
    """Один ход мозга. Вернёт причину остановки, если ходов слишком много или сработал repeat_note."""
    sess["turns"] = sess.get("turns", 0) + 1
    if sess.get("loop_stop"):
        return sess.pop("loop_stop")
    if sess["turns"] > HARD_TURNS:
        sess["turns"] = 0
        return f"больше {HARD_TURNS} ходов подряд"
    return None


# ---------- 2. проверка и приведение аргументов (moltis tool_arg_validator) ----------
TRUE = {"true", "1", "yes", "y", "да", "ага", "вкл", "включи", "включить", "on", "ha"}
FALSE = {"false", "0", "no", "n", "нет", "выкл", "выключи", "выключить", "off", "yo'q", "yoq"}


def _coerce(v, sch: dict):
    t = sch.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), None)
    if t == "integer" or t == "number":
        if isinstance(v, bool):
            return int(v)
        if isinstance(v, (int, float)):
            return int(v) if t == "integer" else v
        m = re.search(r"-?\d+(?:[.,]\d+)?", str(v))
        if not m:
            raise ValueError(f"нужно число, а пришло «{str(v)[:30]}»")
        x = float(m.group(0).replace(",", "."))
        x = int(round(x)) if t == "integer" else x
        lo, hi = sch.get("minimum"), sch.get("maximum")
        if lo is not None:
            x = max(lo, x)
        if hi is not None:
            x = min(hi, x)
        return x
    if t == "boolean":
        if isinstance(v, bool):
            return v
        s = str(v).strip().lower()
        if s in TRUE:
            return True
        if s in FALSE:
            return False
        raise ValueError(f"нужно да/нет, а пришло «{str(v)[:30]}»")
    if t == "string":
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False)
        v = str(v)
        enum = sch.get("enum")
        if enum and v not in enum:
            low = {str(e).lower(): e for e in enum}
            hit = low.get(v.lower()) or next((e for k, e in low.items() if k.startswith(v.lower()[:4])), None)
            if hit is None:
                raise ValueError(f"«{v[:30]}» не из списка {enum}")
            v = hit
        return v
    if t == "array" and not isinstance(v, list):
        return [x.strip() for x in str(v).split(",") if x.strip()] if isinstance(v, str) else [v]
    if t == "object" and isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError as e:
            raise ValueError("нужен объект JSON") from e
    return v


def coerce_args(schema: dict, args) -> tuple[dict, list[str]]:
    """→ (чистые аргументы, ошибки). Лишние ключи выкидываются, типы приводятся, обязательные проверяются."""
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except ValueError:
            return {}, ["аргументы не JSON"]
    args = args if isinstance(args, dict) else {}
    props = (schema or {}).get("properties", {}) or {}
    out, errs = {}, []
    for k, v in args.items():
        if k not in props:
            continue
        if v is None:
            continue
        try:
            out[k] = _coerce(v, props[k] or {})
        except ValueError as e:
            errs.append(f"{k}: {e}")
    miss = [r for r in (schema or {}).get("required", []) if r not in out]
    if miss:
        errs.append("не хватает: " + ", ".join(miss))
    return out, errs


# ---------- 3. ошибки провайдера и «предохранитель» (moltis provider_chain) ----------
def provider_error(status: int | None, text: str = "") -> str:
    """rate — лимит (ждать/следующий); auth — ключ (надолго в сторону); context — слишком длинно (сжать и повторить);
    bad_request — кривой запрос (другая модель обычно не поможет — не штрафовать модель); server / network — сбой."""
    t = (text or "")[:600].lower()
    if status in (413,) or "context_length" in t or "too many tokens" in t or "maximum context" in t or "too long" in t:
        return "context"
    if status == 429 or "rate_limit" in t or "rate limit" in t or "exhausted" in t or "quota" in t:
        return "rate"
    if status in (401, 403) or "invalid api key" in t or "incorrect api key" in t or "unauthorized" in t:
        return "auth"
    if status == 402 or "insufficient" in t or "balance" in t or "billing" in t:
        return "auth"
    if status is not None and 400 <= status < 500:
        return "bad_request"
    if status is not None and status >= 500:
        return "server"
    return "network"


COOL_FOR = {"rate": 60, "auth": 3600, "server": 30, "network": 30, "bad_request": 0, "context": 0}
_fails: dict[str, int] = {}
_open_until: dict[str, float] = {}


def breaker_fail(model: str, kind: str = "server") -> float:
    """Сбой модели. Вернёт, на сколько секунд её отложить: 3 сбоя подряд → 60 с (или больше по виду ошибки)."""
    if kind in ("bad_request", "context"):
        return 0.0
    with _lock:
        _fails[model] = _fails.get(model, 0) + 1
        wait = COOL_FOR.get(kind, 30)
        if _fails[model] >= 3:
            wait = max(wait, 60)
            _fails[model] = 0
        _open_until[model] = time.time() + wait
        return float(wait)


def breaker_ok(model: str) -> None:
    with _lock:
        _fails.pop(model, None)
        _open_until.pop(model, None)


def breaker_open(model: str) -> bool:
    return _open_until.get(model, 0) > time.time()


# ---------- 4. отбор инструментов под запрос (isair) ----------
STOP = set("и в во на с со по за к ко у о об от до из для что как мне мой моя мои это эту этот его её их а но же ли бы не ну "
           "пожалуйста альтрон сделай сделать можешь давай".split())
ALWAYS = ("tool_search",)


def _stems(text: str) -> set[str]:
    words = re.findall(r"[a-zа-яё0-9]+", (text or "").lower().replace("_", " "))
    return {w[:5] for w in words if len(w) > 2 and w not in STOP}


TOOL_SEARCH = {"type": "function", "function": {
    "name": "tool_search",
    "description": "Найти другие инструменты Альтрона по словам, если среди данных нет подходящего.",
    "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}}


def score_tool(sch: dict, words: set[str]) -> float:
    f = sch.get("function", sch)
    name = _stems(f.get("name", ""))
    desc = _stems(f.get("description", ""))
    return 2.0 * len(words & name) + len(words & desc)


def select_tools(text: str, schemas: list[dict], k: int = 6, add_search: bool = True) -> list[dict]:
    """3–k самых подходящих инструментов (по словам имени и описания) + tool_search. Ничего не подошло — первые k."""
    words = _stems(text)
    ranked = sorted(schemas, key=lambda s: -score_tool(s, words))
    top = [s for s in ranked if score_tool(s, words) > 0][:k] or ranked[:k]
    if len(top) < 3:
        top += [s for s in ranked if s not in top][:3 - len(top)]
    return top + ([TOOL_SEARCH] if add_search else [])


def tool_search(query: str, schemas: list[dict], k: int = 6) -> list[dict]:
    words = _stems(query)
    ranked = sorted(schemas, key=lambda s: -score_tool(s, words))
    return [s for s in ranked if score_tool(s, words) > 0][:k]


def squeeze(text: str, limit: int = 1500) -> str:
    """Сжать длинный вывод инструмента: убрать пустые/повторные строки, оставить начало, ошибки и конец."""
    s = str(text or "")
    if len(s) <= limit:
        return s
    lines, seen, keep = s.splitlines(), set(), []
    for ln in lines:
        k = re.sub(r"\d+", "#", ln.strip())
        if not k or k in seen:
            continue
        seen.add(k)
        keep.append(ln)
    if len("\n".join(keep)) <= limit:
        return "\n".join(keep)
    errs = [ln for ln in keep if re.search(r"error|ошибк|fail|traceback|exception|warn", ln, re.I)][-8:]
    head, tail = keep[:15], keep[-15:]
    out = "\n".join(head + (["…", *errs] if errs else []) + ["…"] + tail)
    return out[:limit]


# ---------- 5. новая фраза во время работы агента (OpenClaw queue-steering) ----------
_steer: deque[str] = deque(maxlen=10)
ACTIVE: dict = {"n": 0, "since": 0.0, "goal": "", "cancel": False}
STEER_WORD = re.compile(r"^(ещё|еще|и ещё|и еще|также|а также|кстати|не забудь|добавь|лучше|только|вместо|"
                        r"нет,|подожди|погоди|и сделай|и пусть|пусть|сделай так|а ещё|а еще|plus|also|yana|tagin)\b", re.I)
CANCEL = re.compile(r"^(стоп|останови|прекрати|отмени|хватит)\s*(задачу|агента|это|работу)?[.!]*$", re.I)


_tl = threading.local()


def set_background(on: bool) -> None:
    """Фоновый агент (orchestra): опасный шаг не ставит вопрос «да/нет» поверх разговора — сразу отказ модели."""
    _tl.bg = bool(on)


def in_background() -> bool:
    return bool(getattr(_tl, "bg", False))


def busy() -> bool:
    return ACTIVE["n"] > 0 and time.time() - ACTIVE["since"] < 1800


def agent_started(goal: str) -> None:
    with _lock:
        ACTIVE["n"] += 1
        ACTIVE["since"] = time.time()
        ACTIVE["goal"] = goal[:200]
        ACTIVE["cancel"] = False


def agent_stopped() -> None:
    with _lock:
        ACTIVE["n"] = max(0, ACTIVE["n"] - 1)
        if not ACTIVE["n"]:
            _steer.clear()


def steer(text: str) -> str | None:
    """Хук для altron.handle: агент работает → уточнение/«стоп» уходит ему. Вернёт ответ хозяину или None (обычный путь)."""
    t = (text or "").strip()
    if not t or not busy():
        return None
    if CANCEL.match(t):
        ACTIVE["cancel"] = True
        return "Останавливаю задачу после текущего шага. Скажите «продолжай» — доделаю."
    if STEER_WORD.match(t):
        _steer.append(t)
        return "Принял, учту на следующем шаге."
    return None


def drain() -> list[str]:
    out = []
    while _steer:
        out.append(_steer.popleft())
    return out


# ---------- 6. журнал задачи: продолжение после рестарта (OpenClaw session-restart-resume) ----------
def journal_save(kind: str, goal: str, root: str, msgs: list[dict], step: int) -> None:
    keep = []
    for m in msgs[-30:]:
        c = m.get("content") or ""
        if m.get("role") == "tool":
            continue   # ответы инструментов без вызовов ломают историю — храним только текст
        if m.get("role") == "assistant" and not c:
            continue
        keep.append({"role": m["role"], "content": c[:1500]})
    row = {"kind": kind, "goal": goal[:3000], "root": root, "step": step, "at": time.time(), "msgs": keep}
    try:
        JOURNAL.parent.mkdir(parents=True, exist_ok=True)
        tmp = JOURNAL.with_suffix(".tmp")
        tmp.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
        tmp.replace(JOURNAL)
    except OSError:
        pass


def journal_load(max_age: float = 86400) -> dict | None:
    try:
        row = json.loads(JOURNAL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return row if time.time() - row.get("at", 0) < max_age else None


def journal_clear() -> None:
    try:
        JOURNAL.unlink()
    except OSError:
        pass


def resume_hint() -> str | None:
    """Для приветствия после запуска: «Прошлая задача … прервалась. Скажите «продолжай» — доделаю»."""
    j = journal_load()
    if not j:
        return None
    first = next((m["content"] for m in j.get("msgs", []) if m["role"] == "user"), j.get("goal", ""))
    what = re.sub(r"\s+", " ", first.split("\n")[0])[:80]
    return f"Прошлая задача прервалась: «{what}». Скажите «продолжай задачу» — доделаю."


# ---------- 7. честный статус (Mark-LVII outcome.py) ----------
# 04.12 night (chk-agent: настоящий ✅ получили 0 из 14 успешных задач): проверка в той же команде после `&&` считается;
# `2>/dev/null` — не запись; «исправил ошибку» — не признание провала; ls/test/grep с ненулевым кодом — тоже проверка
# (мозг видел вывод: для «переименуй/удали» отсутствие файла и есть успех).
VERIFY = re.compile(r"\bcurl\b|--version|\b-V\b|\bls\b|\bcat\b|\bhead\b|\btail\b|\btest\b|^\s*\[|pytest|npm (run )?test|\bgrep\b|"
                    r"\bstat\b|\bwhich\b|python[\d.]*\s+(-c|-m\s+(pytest|unittest|py_compile|json\.tool)|\S+\.py)|node (-e|\S+\.js)|\bopen_url\b|"
                    r"http://127|\bwc\b|\bfind\b|ffprobe|git (log|status|show|diff)|\bjq\b|\bdu\b|\bfile\b|pip3? (show|list)|"
                    r"\bdiff\b|\btree\b|^read\s|\bimport\b|--help", re.I)
WRITE = re.compile(r"(>|\btee\b|\bmv\b|\bcp\b|\bmkdir\b|\btouch\b|\brm\b|pip install|npm (i|install)|git (clone|commit|init|add)|"
                   r"write_file|^write\s|\bsed -i\b|brew install|uv (add|pip)|^bg\s|background|ffmpeg)", re.I)
READ_ONLY = re.compile(r"^\s*(ls|cat|head|tail|test|\[|grep|stat|which|wc|find|ffprobe|file|du|tree|diff|jq|git (log|status|show|diff))\b", re.I)
FAILY = re.compile(r"не (вышло|получилось|удалось|смог|сделан|закончен|работает|запустил|запускается|прош)|"
                   r"\bупал[аио]?\b|провалил|задача не (выполнена|сделана)|"
                   r"ничего не (поставлено|собрано|сделано|запущено|установлено)|не проход(ит|ят)", re.I)
# 21.12 (стенд терминала): просмотр — не действие; упавшее действие без успешного после него — провал, даже без записи
VIEW = re.compile(r"^\s*(cd|pwd|echo|printf|sed|awk|sort|uniq|cut|tr|nl|cat|less|ls|head|tail|grep|find|stat|which|wc|file|du|"
                  r"tree|diff|jq|test|\[|git (log|status|show|diff|branch))\b", re.I)


def _view_only(cmd: str) -> bool:
    segs = _segs(cmd)
    return bool(segs) and all(VIEW.match(x) and not WRITE.search(x) for x in segs)
DEVNULL = re.compile(r"\d?>&\d|&?\d?>\s*/dev/null")


def _segs(cmd: str) -> list[str]:
    return [x.strip() for x in re.split(r"&&|\|\||;|\n|\|", DEVNULL.sub(" ", str(cmd))) if x.strip()]


def read_only(cmd: str) -> bool:
    """Команда кончается проверкой (ls/test/grep…): её ненулевой код — ответ «нет такого», а не сбой действия."""
    segs = _segs(cmd)
    return bool(segs) and bool(READ_ONLY.match(segs[-1])) and not WRITE.search(segs[-1])


def outcome(sess: dict, text: str) -> str:
    """done — последнее изменение проверено; unsure — проверки не было; failed — упало или мозг сам признал провал."""
    if (text or "").startswith("⚠️"):
        return "failed"
    log = sess.get("log", [])
    if FAILY.search((text or "")[:500]):
        return "failed"
    if not log:
        return "unsure" if sess.get("dispatch") else "done"
    wrote = verified = False
    for c, code in log:
        for x in _segs(c):
            if WRITE.search(x):
                wrote, verified = True, False
            elif VERIFY.search(x) and (code == 0 or (read_only(c) and x == _segs(c)[-1])):
                verified = True
    act_failed = False
    for c, code in log:
        if not _view_only(c) and code is not None:
            act_failed = code != 0
    if act_failed:
        return "failed"   # 21.12: «запусти build.sh/тесты» упало, дальше только смотрел — это не «готово»
    last_c, last_code = log[-1]
    if last_code not in (0, None) and not read_only(last_c):
        return "failed"   # последнее действие упало, и это не проверка «файла больше нет»
    if verified or not wrote:
        return "done"
    return "unsure"


MARK = {"done": "✅", "unsure": "🤔", "failed": "❌"}
SAY = {"done": "", "unsure": "\n\n_Не проверил командой — скажите «проверь»._",
       "failed": ""}


# ---------- 8. планировщик многошаговой задачи ----------
MULTI = re.compile(r"(,|;|\bи\b|\bпотом\b|\bзатем\b|\bпосле\b|\bа также\b|\bkeyin\b|\bva\b|\bpotom\b)", re.I)


def needs_plan(goal: str) -> bool:
    g = goal.split("\n")[0]
    return len(g.split()) >= 12 and len(MULTI.findall(g)) >= 2


def plan_steps(goal: str, ask) -> list[str]:
    """ask(msgs) → str. Вернёт 2–7 пунктов или [] (тогда агент работает без плана)."""
    try:
        txt = ask([{"role": "system", "content": "Разбей задачу хозяина на 2–7 проверяемых шагов. Только список, "
                    "по строке на шаг, без вступлений; у каждого шага — как проверить (в скобках). Если шаг нельзя делать до другого — "
                    "допиши в конце «[после: N]» (номера шагов), если не зависит ни от кого — «[независимо]»."},
                   {"role": "user", "content": goal[:2000]}])
    except Exception:  # noqa: BLE001
        return []
    rows = [re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", x).strip() for x in str(txt or "").splitlines()]
    rows = [r for r in rows if len(r) > 3][:7]
    return rows if len(rows) >= 2 else []


# ---------- 9. библиотека промптов ----------
def prompt(name: str, default: str = "", **vars) -> str:
    """config/prompts/<name>.md (если есть) заменяет промпт из кода; {var} подставляются. Пусто/ошибка — default."""
    p = PROMPTS / f"{name}.md"
    text = default
    try:
        if p.exists():
            raw = p.read_text(encoding="utf-8")
            raw = re.sub(r"^---\n.*?\n---\n", "", raw, flags=re.S).strip()   # фронтматтер не нужен мозгу
            if raw:
                text = raw
    except OSError:
        pass
    for k, v in vars.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def prompts() -> list[str]:
    try:
        return sorted(p.stem for p in PROMPTS.glob("*.md") if p.stem.lower() != "readme")
    except OSError:
        return []


# ---------- 10. составные команды и слоты ----------
SPLIT = re.compile(r"\s*(?:;|,\s*(?:а\s+)?(?:потом|затем|после этого|и)?\s*|\s+(?:и\s+)?(?:потом|затем|после этого)\s+|"
                   r"\s+а\s+(?:потом\s+)?|\s+и\s+(?=(?:открой|закрой|включи|выключи|запусти|сделай|поставь|убавь|прибавь|"
                   r"напиши|найди|покажи|громче|тише|сверни|разверни|перейди|зайди)))", re.I)


def split_compound(text: str) -> list[str]:
    """«открой хром, потом включи музыку и сделай громче» → [«открой хром», «включи музыку», «сделай громче»]."""
    parts = [p.strip(" .!") for p in SPLIT.split(text or "") if p and p.strip(" .!")]
    return parts if len(parts) > 1 else [text.strip()]


def slots(template: str, text: str) -> dict | None:
    """«напечатай {текст}» + «напечатай привет мир» → {"текст": "привет мир»}. None — не подходит."""
    names = re.findall(r"\{([^}]+)\}", template)
    if not names:
        return {} if template.strip().lower() == text.strip().lower() else None
    rx = re.escape(template.strip())
    for n in names:
        rx = rx.replace(re.escape("{" + n + "}"), "(.+?)", 1)
    m = re.fullmatch(rx, text.strip(" .!?"), re.I)
    return dict(zip(names, (g.strip() for g in m.groups()))) if m else None


# ---------- 11. правило «уверенность × вред» (vierisid intent.ts) ----------
def policy(conf: float, harm: str = "low", question: bool = False) -> str:
    """do — выполнять; confirm — сначала уточнить «правильно понял…?»; repeat — повторить вслух и ждать «да».
    Вопрос/справка: ≥0.6 — делать. Действие: ≥0.85 — делать (опасное high — всё равно через guard); 0.6–0.85 — уточнить;
    ниже 0.6 — повторить. Действие с вредом low при 0.6–0.85 — делать (громче/тише ошибка недорогая)."""
    if question:
        return "do" if conf >= 0.6 else "repeat"
    if conf >= 0.85:
        return "do"
    if conf >= 0.6:
        return "do" if harm == "low" else "confirm"
    return "repeat"


def harm_of(cmd: str) -> str:
    try:
        import guard
        return guard.risk_of(cmd)
    except Exception:  # noqa: BLE001
        return "medium" if re.search(r"удал|отправ|выключ|закрой все|очист|опублик|выложи", cmd or "", re.I) else "low"


# ---------- 12. круг 3 (03.12): статус шага, разбор ошибки, журнал этапов, иерархический выбор, TTL ----------
MEMDIR = ROOT / "memory"
WARN_RX = re.compile(r"\b(warning|deprecat\w*|warn)\b|предупрежд", re.I)


def classify_error(out: str, code=0, cmd: str = "") -> dict:
    """fid 1172. Разбор сбоя шага → {"kind", "action": retry|skip|replan|abort, "hint"}. Код 0 — kind "ok"."""
    o = str(out or "")
    if code == 0:
        return {"kind": "ok", "action": "continue", "hint": ""}
    if code is None:
        return {"kind": "timeout", "action": "replan", "hint": "команда зависла или молчала слишком долго: запусти в фоне (background) или с таймаутом, либо разбей на части"}
    rules = [
        ("disk", "abort", r"no space left|disk quota|недостаточно места", "кончилось место на диске — остановись и скажи хозяину"),
        ("auth", "abort", r"authentication failed|permission denied \(publickey|could not read username|invalid credentials|"
                          r"\b401\b|\b403\b|unauthorized|bad credentials|нужен вход|login required", "нужен вход/ключ — не обходи, скажи хозяину, что требуется"),
        ("transient", "retry", r"connection (reset|refused|timed out)|temporary failure|could not resolve|etimedout|econnreset|"
                               r"\b50[234]\b|rate limit|too many requests|\b429\b|network is unreachable|timed out", "похоже на временный сбой сети — повтори ту же команду один раз"),
        ("missing_cmd", "replan", r"command not found|not recognized|no such command|executable file not found", "программы нет — поставь её (uv/pip в venv, npm, brew) или возьми другую"),
        ("missing_dep", "replan", r"modulenotfounderror|no module named|cannot find module|importerror|cannot find package", "не хватает зависимости — поставь её в venv и повтори"),
        ("missing_path", "replan", r"no such file or directory|не найден(ы|о)? (файл|папк)|enoent|does not exist", "пути нет — проверь ls и абсолютный путь, создай папку или найди верный файл"),
        ("permission", "replan", r"permission denied|operation not permitted|eacces|read-only file system", "нет прав — выбери свою папку (~/Altron-code), без sudo"),
        ("syntax", "retry", r"syntaxerror|syntax error|unexpected token|indentationerror|parse error", "синтаксическая ошибка — исправь код/команду и запусти снова"),
        ("conflict", "replan", r"merge conflict|already exists|exists and is not an empty|address already in use|eaddrinuse", "конфликт/занято — используй другое имя, порт или обнови существующее"),
    ]
    low = o.lower()
    for kind, action, rx, hint in rules:
        if re.search(rx, low):
            return {"kind": kind, "action": action, "hint": hint}
    if not o.strip() and re.match(r"\s*(grep|diff|test|\[|cmp|git diff)\b", cmd or ""):
        return {"kind": "no_match", "action": "skip", "hint": "код 1 без вывода у grep/diff/test — это «ничего не найдено», не поломка"}
    return {"kind": "unknown", "action": "replan", "hint": "причина неясна — прочитай вывод, смени подход"}


def step_status(cmd: str, code, out: str) -> dict:
    """fid 776. Структурный статус шага: {"ok": bool, "warnings": [..], "hints": [..], "error_class": kind|None}."""
    o = str(out or "")
    warns = [ln.strip()[:140] for ln in o.splitlines() if WARN_RX.search(ln)][:3]
    hints: list[str] = []
    if code == 0 and re.search(r"no tests ran|0 passed|collected 0 items|no tests found", o, re.I):
        warns.append("тесты не запустились (0 тестов)")
    if code == 0 and re.search(r"\b(failed|failures?|errors?)\b\s*[:=]?\s*[1-9]|[1-9]\d* failed", o, re.I):
        warns.append("в выводе есть упавшие проверки")
    ec = None
    if code != 0:
        c = classify_error(o, code, cmd)
        ec = c["kind"]
        hints.append(c["hint"])
        if c["action"] == "retry":
            hints.append("действие: повтори")
        elif c["action"] == "skip":
            hints.append("действие: пропусти шаг")
        elif c["action"] == "abort":
            hints.append("действие: остановись")
    elif warns:
        hints.append("шаг прошёл, но проверь предупреждения прежде чем говорить «готово»")
    return {"ok": code == 0 and not any("упавшие" in w or "0 тестов" in w for w in warns), "warnings": warns, "hints": hints, "error_class": ec}


def on_step(sess: dict, cmd: str, code, out: str, secs: float = 0.0) -> dict:
    """Шаг закончен: статус + журнал этапов (1164) + счётчик «abort-ошибок» (1172: две подряд → остановка)."""
    st = step_status(cmd, code, out)
    cls = classify_error(out, code, cmd) if code != 0 else {"kind": "ok", "action": "continue", "hint": ""}
    stage_log(sess, str(cmd)[:160], st["ok"], (cls["kind"] + ": " + cls["hint"]) if code != 0 else "; ".join(st["warnings"]), cls["action"], secs)
    if cls["action"] == "abort":
        sess["_aborts"] = sess.get("_aborts", 0) + 1
        if sess["_aborts"] >= 2:
            sess["loop_stop"] = "повторяется «" + cls["kind"] + "»: " + cls["hint"]
    elif code == 0:
        sess["_aborts"] = 0
    return st


def stage_log(sess: dict, stage: str, ok: bool, reason: str = "", action: str = "", secs: float = 0.0) -> None:
    """fid 1164. Журнал этапов: memory/agent_stages.jsonl — что делали, успех/провал и ПОЧЕМУ."""
    rid = sess.setdefault("run_id", f"r{int(time.time())}")
    row = {"t": int(time.time()), "run": rid, "n": sess.get("step", 0), "stage": stage, "ok": bool(ok), "reason": (reason or "")[:240],
           "action": action, "secs": round(secs, 1)}
    try:
        f = MEMDIR / "agent_stages.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        if f.stat().st_size > 1_500_000:
            f.write_text("".join(f.read_text(encoding="utf-8").splitlines(True)[-1500:]), encoding="utf-8")
    except OSError:
        pass


def stages(n: int = 8, only_failed: bool = True) -> str:
    try:
        rows = [json.loads(x) for x in (MEMDIR / "agent_stages.jsonl").read_text(encoding="utf-8").splitlines()[-400:]]
    except (OSError, ValueError):
        return "Журнал этапов пока пуст."
    if only_failed:
        rows = [r for r in rows if not r.get("ok")]
    if not rows:
        return "Упавших этапов в журнале нет."
    return "Последние сбои этапов:\n" + "\n".join(
        f"- {r['stage'][:70]} — {r.get('reason') or 'без причины'} (решение: {r.get('action') or '-'})" for r in rows[-n:])


# fid 999: иерархический выбор — сначала инструмент (имя + суть + обязательные поля), потом параметры по запросу tool_params
TOOL_PARAMS = {"type": "function", "function": {
    "name": "tool_params", "description": "Показать полные параметры инструмента перед вызовом, если не уверен в полях.",
    "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}}


def compact_tools(schemas: list[dict], desc_len: int = 90) -> list[dict]:
    """Шаг 1: только имя, короткое описание и обязательные поля (строками). Полная схема — по tool_params."""
    out = []
    for s in schemas:
        f = s.get("function", s)
        props = (f.get("parameters") or {}).get("properties", {}) or {}
        req = (f.get("parameters") or {}).get("required", []) or []
        out.append({"type": "function", "function": {"name": f.get("name"), "description": str(f.get("description", ""))[:desc_len],
                    "parameters": {"type": "object", "properties": {k: {"type": (props.get(k) or {}).get("type", "string")} for k in req},
                                   "required": list(req)}}})
    return out


def expand_tool(schemas: list[dict], name: str) -> dict | None:
    """Шаг 2: полная схема параметров выбранного инструмента."""
    for s in schemas:
        f = s.get("function", s)
        if f.get("name") == name:
            return {"name": name, "description": f.get("description", ""), "parameters": f.get("parameters", {})}
    return None


def select_tools_hier(text: str, schemas: list[dict], k: int = 6) -> list[dict]:
    """Выбрать k инструментов и сжать их до шага 1 (+ tool_params, + tool_search)."""
    top = [s for s in select_tools(text, schemas, k, add_search=False)]
    return compact_tools(top) + [TOOL_PARAMS, TOOL_SEARCH]


# fid 1130: подрезка старых результатов инструментов по TTL (в ходах мозга), а не по числу
def prune_ttl(sess: dict, msgs: list[dict], ttl: int = 8, keep: int = 160) -> int:
    """Результаты инструментов старше ttl ходов заменяются коротким остатком. Возраст ведём в sess["_born"] (id вызова → ход)."""
    born = sess.setdefault("_born", {})
    now = sess.get("turns", 0)
    n = 0
    for m in msgs:
        if m.get("role") != "tool":
            continue
        cid = m.get("tool_call_id")
        b = born.setdefault(cid, now)
        c = m.get("content") or ""
        if now - b > ttl and len(c) > keep + 60 and not c.startswith("[старый вывод"):
            m["content"] = "[старый вывод убран, ходов назад: %d] %s" % (now - b, c[:keep].replace("\n", " "))
            n += 1
    return n


# ---------- проверка ----------
def selftest() -> bool:
    s: dict = {}
    notes = [repeat_note(s, "run", {"cmd": "ls x"}, '{"exit": 1, "output": "No such file"}') for _ in range(3)]
    ok_loop = notes[0] is None and "ошибка уже была" in (notes[1] or "") and "3 раза" in (notes[2] or "") \
        and s.get("no_tools_next") is True
    a, e = coerce_args({"properties": {"level": {"type": "integer", "maximum": 100}, "on": {"type": "boolean"},
                                       "mode": {"type": "string", "enum": ["start", "stop"]}}, "required": ["level"]},
                       {"level": "140%", "on": "да", "mode": "Stop", "junk": 1})
    ok_args = a == {"level": 100, "on": True, "mode": "stop"} and not e and coerce_args({"required": ["x"]}, {})[1]
    ok_err = provider_error(429) == "rate" and provider_error(400, "context_length_exceeded") == "context" \
        and provider_error(400, "bad tool") == "bad_request" and provider_error(None) == "network"
    m = f"_t{time.time()}"
    w = [breaker_fail(m, "server") for _ in range(3)]
    ok_br = w[2] >= 60 and breaker_open(m)
    breaker_ok(m)
    sch = [{"type": "function", "function": {"name": "set_volume", "description": "Громкость звука Mac"}},
           {"type": "function", "function": {"name": "wifi", "description": "Включить или выключить Wi-Fi"}},
           {"type": "function", "function": {"name": "stopwatch", "description": "Секундомер"}},
           {"type": "function", "function": {"name": "battery", "description": "Заряд батареи"}}]
    sel = [x["function"]["name"] for x in select_tools("выключи wifi", sch, k=3)]
    ok_sel = sel[0] == "wifi" and sel[-1] == "tool_search" and len(sel) == 4
    ok_cmp = split_compound("открой хром, потом включи музыку и сделай громче") == ["открой хром", "включи музыку", "сделай громче"] \
        and split_compound("расскажи про кофе и чай") == ["расскажи про кофе и чай"]
    ok_slot = slots("напечатай {текст}", "напечатай привет мир") == {"текст": "привет мир"} and slots("громче", "тише") is None
    ok_pol = policy(0.7, "medium") == "confirm" and policy(0.7, "low") == "do" and policy(0.65, question=True) == "do" \
        and policy(0.5) == "repeat"
    st = {"log": [("pip install x", 0), ("python -c 'import x'", 0)]}
    ok_out = outcome(st, "Готово") == "done" and outcome({"log": [("pip install x", 0)]}, "Готово") == "unsure" \
        and outcome({"log": [("make", 2)]}, "Готово") == "failed"
    agent_started("тест")
    ok_steer = steer("ещё добавь тёмную тему") and drain() == ["ещё добавь тёмную тему"] and steer("какая погода") is None
    agent_stopped()
    ok_steer = ok_steer and steer("ещё раз") is None
    ok3 = classify_error("bash: foo: command not found", 127)["action"] == "replan" \
        and classify_error("fatal: Authentication failed", 128)["action"] == "abort" \
        and classify_error("curl: Connection reset by peer", 56)["action"] == "retry" \
        and classify_error("", 1, "grep x y")["action"] == "skip" and classify_error("", None)["kind"] == "timeout"
    ss = step_status("pytest", 0, "collected 0 items\nDeprecationWarning: x")
    ok3 = ok3 and ss["ok"] is False and ss["warnings"] and step_status("ls", 2, "ls: x: No such file or directory")["error_class"] == "missing_path"
    h = select_tools_hier("выключи wifi", sch, k=2)
    ok3 = ok3 and h[0]["function"]["name"] == "wifi" and h[-2]["function"]["name"] == "tool_params" and expand_tool(sch, "wifi")
    ps = {"turns": 20, "_born": {"a": 2}}
    pm = [{"role": "tool", "tool_call_id": "a", "content": "x" * 500}, {"role": "tool", "tool_call_id": "b", "content": "y" * 500}]
    ok3 = ok3 and prune_ttl(ps, pm) == 1 and pm[0]["content"].startswith("[старый вывод") and pm[1]["content"].startswith("y")
    return all([ok_loop, ok_args, ok_err, ok_br, ok_sel, ok_cmp, ok_slot, ok_pol, ok_out, ok_steer, bool(ok3)])


if __name__ == "__main__":
    print("agent_kit:", selftest())

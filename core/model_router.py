"""Выбор модели под задачу, учёт расхода и бюджеты (02.12.2026, по moltis provider_chain, OpenJarvis telemetry, Priler).

    tier(text)              → "light" | "heavy" | "code" | "local"   (болтовня — лёгкая, код/анализ — сильная, без сети — локальная)
    chain_for(text)         → имя цепочки open_brain для фона: notes | coder | story | data
    ask(text, messages)     → (ответ, модель) — сам выбирает цепочку, пишет расход, уважает бюджет
    record(model, ...)      → строка в memory/llm_usage.jsonl (время, токены, исход, маршрут)
    allow(provider)         → (можно?, почему) — дневной лимит запросов из config/llm_budget.yaml
    stats(day) / command()  → «расход моделей за сегодня», «какие модели работают», «лимит фона 300»
    local_models()          → что есть в Ollama (свой движок без облака)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
USAGE = ROOT / "memory" / "llm_usage.jsonl"
BUDGET = ROOT / "config" / "llm_budget.yaml"
_lock = threading.RLock()
DEFAULT_BUDGET = {"daily": {"groq": 1500, "gemini": 400, "openrouter": 45, "anthropic": 150, "openai": 100, "free": 3000,
                            "ollama": 100000, "background_total": 1500}}

CODE = re.compile(r"код|скрипт|python|функци|ошибк|баг|сайт|html|css|sql|regex|программ|api|json|терминал|bash|"
                  r"kod|skript|sayt|dastur", re.I)
HEAVY = re.compile(r"проанализ|анализ|сравни|исследу|подробн|объясни почему|стратег|план|отч[её]т|разбер|почему так|"
                   r"напиши (статью|пост|сценари|текст)|сценари|составь|расчит|рассчит|tahlil|solishtir", re.I)


def tier(text: str, offline: bool | None = None) -> str:
    t = text or ""
    if offline is None:
        try:
            import netwatch
            offline = netwatch.is_offline()
        except Exception:  # noqa: BLE001
            offline = False
    if offline:
        return "local"
    if CODE.search(t):
        return "code"
    if HEAVY.search(t) or len(t.split()) > 40:
        return "heavy"
    return "light"


def lite() -> bool:
    """1014/691: лёгкий режим (команда «лёгкий режим») — короткие ответы, маленький лимит токенов, без тяжёлых цепочек."""
    try:
        import providers
        return bool(providers.get_pref().get("lite"))
    except Exception:  # noqa: BLE001
        return False


def brain_pref() -> str | None:
    """866: выбранный голосом мозг ('anthropic'|'gemini'|'local'|…) или None."""
    try:
        import providers
        return providers.pref_brain()
    except Exception:  # noqa: BLE001
        return None


def lite_limits(tokens: int) -> int:
    return min(tokens, 400) if lite() else tokens


def chain_for(text: str, offline: bool | None = None) -> str:
    return {"light": "notes", "heavy": "story", "code": "coder", "local": "local"}[tier(text, offline)]


def _provider(model: str) -> str:
    m = (model or "").lower()
    for p in ("groq", "gemini", "openrouter", "anthropic", "openai", "ollama", "free"):
        if m.startswith(p) or f"{p}:" in m:
            return p
    try:   # 460/689: провайдеры из config/providers.yaml
        import providers
        for p in providers.load():
            if m.startswith(p + ":") or m.startswith(p + "/"):
                return p
    except Exception:  # noqa: BLE001
        pass
    if "claude" in m:
        return "anthropic"
    if "gpt-5" in m or "gpt-6" in m:
        return "openai"
    if "gemini" in m:
        return "gemini"
    return "free"


def _budget() -> dict:
    try:
        b = yaml.safe_load(BUDGET.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        b = {}
    d = dict(DEFAULT_BUDGET["daily"])
    d.update(b.get("daily") or {})
    return d


_today: dict = {"day": "", "n": defaultdict(int)}


def _count_today() -> dict:
    day = dt.date.today().isoformat()
    with _lock:
        if _today["day"] != day:
            _today["day"], _today["n"] = day, defaultdict(int)
            try:
                for line in USAGE.read_text(encoding="utf-8").splitlines()[-20000:]:
                    try:   # 21.12 hunt-f HF16: одна битая строка (обрыв записи) обнуляла счёт дня → лимиты не держались
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(r, dict) and r.get("day") == day:
                        _today["n"][r.get("prov", "free")] += 1
                        if r.get("bg"):
                            _today["n"]["background_total"] += 1
            except (OSError, ValueError):
                pass
        return _today["n"]


def allow(provider: str, background: bool = False) -> tuple[bool, str]:
    n, b = _count_today(), _budget()
    if n[provider] >= b.get(provider, 10 ** 9):
        return False, f"дневной лимит {provider} ({b[provider]}) исчерпан"
    if background and n["background_total"] >= b.get("background_total", 10 ** 9):
        return False, f"дневной лимит фоновых запросов ({b['background_total']}) исчерпан"
    return True, ""


def est_tokens(x) -> int:
    s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    return max(1, len(s) // 3)   # русский ~3 знака на токен — грубо, для сравнения хватает


def record(model: str, ms: float, ok: bool = True, prompt=None, answer: str = "", route: str = "", bg: bool = False,
           tokens_in: int | None = None, tokens_out: int | None = None, error: str = "") -> None:
    if os.environ.get("ALTRON_SELFTEST") and not _TEST_OK[0]:
        return
    prov = _provider(model)
    row = {"t": int(time.time()), "day": dt.date.today().isoformat(), "model": model, "prov": prov, "ms": int(ms),
           "ok": ok, "in": tokens_in if tokens_in is not None else (est_tokens(prompt) if prompt else 0),
           "out": tokens_out if tokens_out is not None else est_tokens(answer or ""), "route": route, "bg": bg}
    if error:
        row["err"] = error[:120]
    with _lock:
        try:
            USAGE.parent.mkdir(parents=True, exist_ok=True)
            with USAGE.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            pass
        n = _count_today()
        n[prov] += 1
        if bg:
            n["background_total"] += 1


_TEST_OK = [False]


def stats(day: str | None = None) -> dict:
    day = day or dt.date.today().isoformat()
    agg: dict = defaultdict(lambda: {"n": 0, "fail": 0, "ms": [], "in": 0, "out": 0})
    try:
        for line in USAGE.read_text(encoding="utf-8").splitlines()[-50000:]:
            try:   # 21.12 hunt-f HF16: битая строка обрывала подсчёт — «расход моделей» занижал числа
                r = json.loads(line)
            except ValueError:
                continue
            if not isinstance(r, dict) or r.get("day") != day:
                continue
            a = agg[r.get("model", "?")]
            a["n"] += 1
            a["fail"] += 0 if r.get("ok") else 1
            a["ms"].append(r.get("ms", 0))
            a["in"] += r.get("in", 0)
            a["out"] += r.get("out", 0)
    except (OSError, ValueError):
        pass
    return dict(agg)


def report(day: str | None = None) -> str:
    st = stats(day)
    if not st:
        return "Сегодня запросов к моделям ещё не записано."
    rows = []
    for m, a in sorted(st.items(), key=lambda x: -x[1]["n"])[:8]:
        med = sorted(a["ms"])[len(a["ms"]) // 2] / 1000 if a["ms"] else 0
        rows.append(f"{m.split('/')[-1]}: {a['n']} запр., сбоев {a['fail']}, медиана {med:.1f} с, ~{(a['in'] + a['out']) // 1000} тыс. токенов")
    tot = sum(a["n"] for a in st.values())
    return f"За сегодня {tot} запросов к моделям.\n" + "\n".join(rows)


def ask(text: str, messages: list[dict], max_tokens: int = 1500, background: bool = True, **kw) -> tuple[str, str]:
    """Фон/модули: выбор цепочки по задаче, учёт и бюджет. Groq не используется (open_brain его пропускает)."""
    import open_brain
    ch = chain_for(text)
    max_tokens = lite_limits(max_tokens)
    t0 = time.time()
    if ch == "local":
        import llm_pool
        try:
            r = llm_pool.httpx.post(llm_pool.CFG["brain"]["url"].replace("/v1", "") + "/api/chat", timeout=300, json={
                "model": "qwen3:8b", "messages": messages, "stream": False, "think": False,
                "options": {"num_predict": max_tokens}})
            r.raise_for_status()
            out = llm_pool.clean(r.json()["message"]["content"])
            record("ollama:qwen3:8b", (time.time() - t0) * 1000, True, messages, out, route="local", bg=background)
            return out, "ollama:qwen3:8b"
        except Exception as e:  # noqa: BLE001
            record("ollama:qwen3:8b", (time.time() - t0) * 1000, False, messages, route="local", bg=background, error=str(e))
            raise RuntimeError(f"локальная модель не ответила: {e}") from e
    ok, why = allow("free", background)
    if not ok:
        raise RuntimeError(why)
    try:
        out, model = open_brain.chat(ch, messages, max_tokens=max_tokens, **kw)
    except Exception as e:  # noqa: BLE001
        record(f"chain:{ch}", (time.time() - t0) * 1000, False, messages, route=ch, bg=background, error=str(e))
        raise
    record(model, (time.time() - t0) * 1000, True, messages, out, route=ch, bg=background)
    return out, model


def local_models() -> list[str]:
    try:
        import httpx
        return [m["name"] for m in httpx.get("http://127.0.0.1:11434/api/tags", timeout=2).json().get("models", [])]
    except Exception:  # noqa: BLE001
        return []


def set_limit(prov: str, n: int) -> str:
    try:
        b = yaml.safe_load(BUDGET.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        b = {}
    b.setdefault("daily", {})[prov] = int(n)
    tmp = BUDGET.with_suffix(".tmp")
    tmp.write_text(yaml.safe_dump(b, allow_unicode=True), encoding="utf-8")
    tmp.replace(BUDGET)
    return f"Лимит {prov}: {n} запросов в день."


PROVS = {"фон": "background_total", "фоновых": "background_total", "грок": "groq", "groq": "groq", "джемини": "gemini",
         "gemini": "gemini", "клод": "anthropic", "claude": "anthropic", "опенроутер": "openrouter", "openrouter": "openrouter",
         "openai": "openai", "гпт": "openai", "бесплатн": "free"}


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip().lower().strip(" .!?")
    if re.match(r"^(расход|статистика|учёт|учет) (моделей|запросов|токенов)( за сегодня)?$|^сколько (запросов|токенов) (потратил|ушло)", t):
        return report()
    if re.match(r"^(какие|список) (локальн\w+ )?модел\w*( работают| есть)?$", t):
        loc = local_models()
        from_open = ""
        try:
            import open_brain
            from_open = ", ".join(sorted({p for ch in open_brain.CHAINS.values() for p, _ in ch}))
        except Exception:  # noqa: BLE001
            pass
        return (f"Локально (Ollama): {', '.join(loc) or 'не отвечает'}. Облака в цепочках: {from_open}. "
                "Болтовня — лёгкая модель, код — coder, анализ — сильная, без сети — локальная qwen3.")
    m = re.match(r"^(лимит|бюджет) (\w+) (\d+)", t)
    if m:
        w = m.group(2)   # 21.12 hunt-f HF18: «лимит фонда 1000» менял лимит фоновых запросов («фонда».startswith(«фон»))
        prov = next((v for k, v in PROVS.items() if w.startswith(k) and (k != "фон" or w in ("фон", "фона", "фоновый", "фоновые"))), None)
        if prov:
            return set_limit(prov, int(m.group(3)))
    m = re.match(r"^какая модель (для|под) (.+)$", t)
    if m:
        return {"light": "Лёгкая быстрая модель (болтовня, короткие ответы).", "heavy": "Сильная модель (анализ, тексты).",
                "code": "Модель для кода (coder).", "local": "Локальная модель — сети нет."}[tier(m.group(2))]
    return None


def selftest() -> bool:
    ok_tier = tier("привет, как дела", False) == "light" and tier("напиши скрипт на python", False) == "code" \
        and tier("проанализируй мой канал подробно", False) == "heavy" and tier("что угодно", True) == "local"
    ok_prov = _provider("gemini:gemini-3.5") == "gemini" and _provider("claude-sonnet-5-5") == "anthropic"
    import tempfile
    global USAGE, BUDGET
    old = USAGE, BUDGET
    d = Path(tempfile.mkdtemp())
    USAGE, BUDGET = d / "u.jsonl", d / "b.yaml"
    _TEST_OK[0] = True
    _today["day"] = ""
    try:
        set_limit("gemini", 2)
        record("gemini:x", 100, True, "привет", "ответ")
        record("gemini:x", 300, True, "привет", "ответ")
        ok_budget = allow("gemini")[0] is False and allow("free")[0] is True
        ok_rep = "2 запр" in report() and command("расход моделей за сегодня") is not None
    finally:
        USAGE, BUDGET = old
        _TEST_OK[0] = False
        _today["day"] = ""
    return ok_tier and ok_prov and ok_budget and ok_rep and lite_limits(1500) in (400, 1500) and _provider("deepseek:x") == "deepseek"

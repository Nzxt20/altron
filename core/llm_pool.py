"""Общий доступ к бесплатным моделям для фоновых модулей (news_reader, ai_teachers, competitors, factcheck).

Groq фоновым модулям ЗАПРЕЩЁН полностью: он только для живых запросов хозяина (голос, чат).
Порядок для фона: FreeLLMAPI → Gemini (gemini-3.5-flash-lite) → OpenRouter (только ':free', ~40/день) →
Ollama qwen3:8b (только ночью). via: "free" | "gemini" | "openrouter" | "ollama".
Ответы Gemini нельзя класть в обучающие данные (условия Google) — фильтр в ai_teachers.trainable().
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
FREE_URL = CFG["smart"]["url"]
GROQ = CFG.get("groq") or {}
GROQ_URL = GROQ.get("url", "https://api.groq.com/openai/v1")


GROQ_ALLOWED: set[str] = set()   # фон Groq не трогает вообще
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI_MODEL = "gemini-3.5-flash-lite"
OR_URL = "https://openrouter.ai/api/v1"
OR_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
OR_DAILY = 40                    # у бесплатного OpenRouter ~50 запросов в день — оставляем запас
OR_COUNT = ROOT / "cache" / "openrouter_count.json"


OR_FREE = ["nvidia/nemotron-3.5-super-vl:free", OR_MODEL, "nvidia/nemotron-3.5-lightning:free",
           "google/gemma-4-31b-it:free", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"]   # 03.12, проверены
OR_VISION = "nvidia/nemotron-3.5-super-vl:free"
# бесплатные тарифы других сайтов: подключаются сами, как только хозяин положит ключ config/<имя>.key
FREE_SITES = ["cerebras", "sambanova", "mistral", "cohere", "huggingface", "nvidia"]


def tail() -> list[tuple[str, str]]:
    """Запасные модели после FreeLLMAPI: Gemini → бесплатные сайты с ключом → OpenRouter :free → (ночью) Ollama."""
    t = [("gemini", GEMINI_MODEL)]
    try:
        import providers
        t += [(n, providers.default_model(n)) for n in FREE_SITES if providers.key_of(n)]
    except Exception:  # noqa: BLE001
        pass
    t += [("openrouter", m) for m in OR_FREE]
    return t + [("ollama", CFG["brain"]["model"])] if is_night() else t


def _or_take() -> None:
    import json
    day = time.strftime("%Y-%m-%d")
    try:
        d = json.loads(OR_COUNT.read_text())
    except (OSError, ValueError):
        d = {}
    if d.get("day") != day:
        d = {"day": day, "n": 0}
    if d["n"] >= OR_DAILY:
        raise RateLimited(3600, "OpenRouter: дневной запас исчерпан")
    d["n"] += 1
    OR_COUNT.write_text(json.dumps(d))


def low_priority() -> None:
    """Фоновые модули не должны тормозить голос и «найди»."""
    import os
    try:
        os.nice(10)
    except OSError:
        pass


class RateLimited(Exception):
    def __init__(self, wait: float, msg: str = ""):
        super().__init__(msg or f"лимит, ждать {wait:.0f} с")
        self.wait = wait


def _key(name: str) -> str:
    p = ROOT / "config" / name
    return p.read_text().strip() if p.exists() else ""


def is_night(a: int = 1, b: int = 7) -> bool:
    return a <= time.localtime().tm_hour < b


def free_models() -> dict[str, str]:
    """{id: execution_status} моделей FreeLLMAPI, у которых есть ключ."""
    r = httpx.get(f"{FREE_URL}/models", headers={"Authorization": f"Bearer {_key('freellmapi.key')}"}, timeout=20)
    r.raise_for_status()
    return {m["id"]: m.get("execution_status") or "" for m in r.json()["data"] if m.get("available")}


def _wait_from(resp: httpx.Response) -> float:
    try:
        j = resp.json()
    except Exception:  # noqa: BLE001
        j = {}
    err = j.get("error") or {}
    if err.get("retryAtMs"):
        return max(30.0, err["retryAtMs"] / 1000 - time.time())
    m = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", str(err.get("message", "")))
    if m:
        return float(m.group(1) or 0) * 60 + float(m.group(2)) + 2
    ra = resp.headers.get("retry-after")
    return float(ra) if ra and ra.replace(".", "").isdigit() else 120.0


THINKING = re.compile(r"\s*(Here'?s a thinking process|Thinking Process|Okay, (the user|let me|so)|"
                      r"We need to|The user (asks|wants)|Let me think|Пользователь (просит|хочет|спрашивает))", re.I)


def clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    text = re.sub(r"<think>.*\Z", "", re.sub(r"\A.*?</think>", "", text, flags=re.S), flags=re.S).strip()   # 21.12 audit #122
    return text


def is_draft(text: str) -> bool:
    """21.12 audit #121: черновик — только при втором признаке: длинно или речь о «user/пользователе»."""
    return bool(THINKING.match(text or "")) and (len(text) >= 300 or bool(re.search(
        r"\buser\b|пользовател|/no_think|\bthe (question|request)\b", text, re.I)))


def ask(model: str, messages: list[dict], via: str = "free", max_tokens: int = 1500,
        temperature: float = 0.3, timeout: float = 180, allow_draft: bool = False) -> tuple[str, str]:
    """Вернёт (ответ, фактическая модель). Ошибки: RateLimited, RuntimeError."""
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if via == "groq":
        raise RuntimeError("Groq запрещён для фоновых модулей")
    if via == "ollama":
        if not is_night():
            raise RuntimeError("Ollama для фона — только ночью")
        try:
            r = httpx.post(CFG["brain"]["url"].replace("/v1", "") + "/api/chat", timeout=600, json={
                "model": model, "messages": messages, "stream": False, "think": False,
                "options": {"num_predict": max_tokens, "temperature": temperature}})
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise RuntimeError(f"ollama: {e}") from e
        out = clean(r.json()["message"]["content"])
        if not out:
            raise RuntimeError("пустой ответ")
        return out, "ollama:" + model
    if via == "gemini":
        url, key = GEMINI_URL, _key("gemini.key")
    elif via == "openrouter":
        if not model.endswith(":free"):  # платные модели — никогда
            raise RuntimeError("OpenRouter: только модели ':free'")
        _or_take()
        url, key = OR_URL, _key("openrouter.key")
    elif via in ("free", "", None):
        url, key = FREE_URL, _key("freellmapi.key")
        body.update({"think": False, "reasoning": {"enabled": False}})
    else:   # 460/689: любой провайдер из config/providers.yaml (Groq отсечён выше)
        import providers
        pr = providers.load().get(via)
        if not pr:
            raise RuntimeError(f"неизвестный провайдер {via}")
        if pr.get("local") and not is_night():
            raise RuntimeError(f"{via}: локальный движок для фона — только ночью")
        url, key = pr["base_url"], providers.key_of(via, pr)
        if pr.get("key_file") and not key:
            raise RuntimeError(f"{via}: нет ключа")
    _mask = {}
    try:   # 03.12 jarvis-security: граница данных — секреты вырезаются, в строгом режиме PII токенами; аудит LLM
        import security_plus
        body["messages"], _mask = security_plus.boundary(body["messages"], via, model)
    except Exception as e:  # noqa: BLE001 — 21.12 audit #136: защита сломана — без маскировки в облако не шлём
        try:
            import altron as _A
            _A.log("llm_pool_boundary_error", via=via, error=str(e)[:200])
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError(f"граница данных не сработала ({type(e).__name__}) — без маскировки не отправляю") from e
    try:
        import providers as _pv   # 758: keep-alive клиент на адрес (соединение и TLS-сессия переиспользуются)
        r = _pv.client(url).post(f"{url}/chat/completions", json=body, timeout=timeout,
                                 headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as e:
        raise RuntimeError(f"сеть: {e}") from e
    if r.status_code == 429 or "rate_limit" in r.text[:300]:
        raise RateLimited(_wait_from(r), r.text[:200])
    if r.status_code == 503 and via == "gemini":  # «high demand» — пауза 30 с
        raise RateLimited(30, "Gemini: высокая нагрузка")
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
    try:   # 21.12 audit #135: не-JSON или пустой choices у одной модели не обрывает всю цепочку
        j = r.json()
        if j.get("error"):
            raise RuntimeError(str(j["error"])[:200])
        msg = j["choices"][0]["message"]
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        raise RuntimeError(f"битый ответ модели: {type(e).__name__}") from e
    out = clean(msg.get("content") or "")
    if not out:
        raise RuntimeError("пустой ответ (модель ушла в размышления)")
    if is_draft(out) and not allow_draft:
        raise RuntimeError("прислала черновик рассуждений вместо ответа")
    real = str(j.get("model") or model)
    if _mask:
        import security
        out = security.unmask(out, _mask)
    return out, (f"gemini:{real}" if via == "gemini" and "gemini" not in real else real)


def ask_any(chain: list[tuple[str, str]], messages: list[dict], **kw) -> tuple[str, str]:
    """Пробует модели по очереди [(via, model), ...]; если все в лимите — RateLimited(мин. ожидание)."""
    import agent_kit as K   # 02.12 (moltis): 3 сбоя модели подряд — пауза 60 с, кривой запрос (400) модель не штрафует
    waits, last = [], ""
    for via, model in chain:
        if K.breaker_open(f"{via}:{model}"):
            continue
        import model_router as MR   # 02.12: дневной бюджет фона + учёт времени/токенов (memory/llm_usage.jsonl)
        if not MR.allow(via, background=True)[0]:
            continue
        t0 = time.time()
        try:
            out = ask(model, messages, via=via, **kw)
            K.breaker_ok(f"{via}:{model}")
            MR.record(f"{via}:{out[1]}", (time.time() - t0) * 1000, True, messages, out[0], route="pool", bg=True)
            return out
        except RateLimited as e:
            waits.append(e.wait)
        except RuntimeError as e:
            last = str(e)
            MR.record(f"{via}:{model}", (time.time() - t0) * 1000, False, messages, route="pool", bg=True, error=last)
            m = re.match(r"(\d{3}):", last)
            K.breaker_fail(f"{via}:{model}", K.provider_error(int(m.group(1)) if m else None, last))
    if waits:
        raise RateLimited(min(waits))
    raise RuntimeError(last or "нет доступных моделей")


def ask_json(chain: list[tuple[str, str]], messages: list[dict], log=print, want: type | None = None, **kw):
    """Как ask_any, но ответ должен быть JSON: битый ответ → следующая модель. Вернёт (данные, модель)."""
    import agent_kit as K   # 21.12 audit #147: тот же предохранитель и дневной бюджет фона, что у ask_any
    import model_router as MR
    waits, last = [], ""
    for via, model in chain:
        if K.breaker_open(f"{via}:{model}") or not MR.allow(via, background=True)[0]:
            continue
        try:
            text, real = ask(model, messages, via=via, allow_draft=True, **kw)
            try:
                return parse_json(text, want), real
            except ValueError:
                (ROOT / "cache" / "llm_bad_json.txt").write_text(f"{model}\n{text}", encoding="utf-8")
                raise
        except RateLimited as e:
            waits.append(e.wait)
        except (RuntimeError, ValueError) as e:
            last = f"{model}: {e}"
            log(f"  {last}")
    if waits:
        raise RateLimited(min(waits))
    raise RuntimeError(last or "нет доступных моделей")


def repair_json(text: str) -> str:
    """977: чинит огрехи маленьких моделей: комментарии // и /* */, хвостовые запятые, одинарные и умные кавычки,
    ключи без кавычек, True/False/None, оборванные скобки. Содержимое строк не трогает."""
    s = (text or "")
    for a, b in (("“", '"'), ("”", '"'), ("«", '"'), ("»", '"'), ("‘", "'"), ("’", "'")):
        s = s.replace(a, b)
    out, i, n, stack = [], 0, len(s), []
    while i < n:
        c = s[i]
        if c in "\"'":
            q, j, buf = c, i + 1, []
            while j < n and s[j] != q:
                if s[j] == "\\" and j + 1 < n:
                    buf.append("'" if s[j + 1] == "'" else s[j:j + 2])
                    j += 2
                    continue
                buf.append('\\"' if s[j] == '"' else ("\\n" if s[j] == "\n" else s[j]))
                j += 1
            out.append('"' + "".join(buf) + '"')
            i = j + 1
        elif s.startswith("//", i):
            while i < n and s[i] != "\n":
                i += 1
        elif s.startswith("/*", i):
            e = s.find("*/", i + 2)
            i = n if e < 0 else e + 2
        elif c in "{[":
            stack.append("}" if c == "{" else "]")
            out.append(c)
            i += 1
        elif c in "}]":
            if stack:
                stack.pop()
            out.append(c)
            i += 1
        elif c.isalpha() or c == "_":
            w = re.match(r"[A-Za-z_][\w\-]*", s[i:]).group(0) if re.match(r"[A-Za-z_]", s[i:]) else c
            k = i + len(w)
            while k < n and s[k] in " \t":
                k += 1
            if k < n and s[k] == ":":
                out.append(f'"{w}"')
            else:
                out.append({"True": "true", "False": "false", "None": "null", "NaN": "null", "undefined": "null"}.get(w, w))
            i += len(w)
        else:
            out.append(c)
            i += 1
    r = "".join(out)
    r = re.sub(r",(\s*[}\]])", r"\1", r)
    r = re.sub(r",\s*$", "", r.rstrip())
    return r + "".join(reversed(stack))


def parse_json(text: str, want: type | None = None):
    """Достаёт JSON из ответа модели (последний крупный — итоговый). 977: битый JSON чинится repair_json."""
    try:
        return _parse_json(text, want)
    except ValueError:
        starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
        if not starts:
            raise
    import json
    for st in sorted(starts) + [m.start() for m in re.finditer(r"[\[{]", text)][:6]:
        try:
            obj, _ = json.JSONDecoder().raw_decode(repair_json(text[st:]))
        except ValueError:
            continue
        if want is None or isinstance(obj, want):
            return obj
    raise ValueError("битый JSON")


def _parse_json(text: str, want: type | None = None):
    """Достаёт JSON из ответа модели. Если модель прислала черновик рассуждений, берём последний крупный
    JSON (итоговый ответ обычно в конце)."""
    import json
    dec, found, pos = json.JSONDecoder(), [], 0
    for m in re.finditer(r"[\[{]", text):
        if m.start() < pos:
            continue
        try:
            obj, end = dec.raw_decode(text, m.start())
        except json.JSONDecodeError:
            continue
        if want is None or isinstance(obj, want):
            found.append((obj, end - m.start()))
            pos = end
    if not found:
        raise ValueError("нет JSON" if not re.search(r"[\[{]", text) else "битый JSON")
    big = max(n for _, n in found)
    return [o for o, n in found if n >= big * 0.5][-1]


def selftest() -> bool:
    P = parse_json
    ok = P('{"a": 1}') == {"a": 1} and P('текст [1, 2] конец', list) == [1, 2]
    ok &= P("{'a': 'b', 'c': [1, 2,],}") == {"a": "b", "c": [1, 2]}
    ok &= P('{a: 1, // коммент\n b: /* x */ 2}') == {"a": 1, "b": 2}
    ok &= P('{"ok": True, "x": None, "y": False}') == {"ok": True, "x": None, "y": False}
    ok &= P("{“название”: “привет”}") == {"название": "привет"}
    ok &= P('{"list": [1, 2, {"k": "v"') == {"list": [1, 2, {"k": "v"}]}
    ok &= P('{"u": "http://x.y/z", "q": "it\'s"}') == {"u": "http://x.y/z", "q": "it's"}
    ok &= P("Вот:\n```json\n{'role': 'coder', 'task': \"сделать\",}\n```") == {"role": "coder", "task": "сделать"}
    try:
        P("совсем без json")
        ok = False
    except ValueError:
        pass
    return bool(ok)


if __name__ == "__main__":
    print(selftest())

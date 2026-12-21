"""Мозги для модулей этой сессии (coder, youtube_school, train_mixed, code_data) — по цепочкам.

Правила хозяина:
- Groq — только для живых запросов хозяина (цепочка "coder"); фон Groq не трогает вообще.
- "notes"/"judge" (конспекты, оценки — НЕ обучающие данные): FreeLLMAPI → Gemini → OpenRouter → ночью Ollama.
- "data" (то, что пойдёт в дообучение): только открытые модели — FreeLLMAPI qwen/gpt-oss/llama/mistral
  или локальная Ollama (ночью 1–7). Gemini/закрытые модели сюда нельзя.
chat(chain, messages) → (текст, "провайдер:модель"); всё занято — Busy(wait).
Не импортирует altron — безопасно из основного процесса.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))

PROVIDERS = {
    "groq": (CFG.get("groq", {}).get("url", "https://api.groq.com/openai/v1"), "groq.key"),
    "free": (CFG["smart"]["url"], "freellmapi.key"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini.key"),
    "openrouter": ("https://openrouter.ai/api/v1", "openrouter.key"),
    "openai": ("https://api.openai.com/v1", "openai.key"),
    "anthropic": ("https://api.anthropic.com/v1", "anthropic.key"),   # 01.12: Claude пишет сценарии (OpenAI-совместимый вход)
}
CHAINS: dict[str, list[tuple[str, str]]] = {
    "coder": [("groq", "qwen/qwen3.8-27b"), ("groq", "openai/gpt-oss-20b"),
              ("gemini", "gemini-3.5-flash-lite"), ("free", "auto"), ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"),
              ("openrouter", "openrouter/free"), ("ollama", "qwen3:8b")],   # ollama — последний; днём при интернете выключен (offline_gate)
    "notes": [("free", "qwen3.8-27b"), ("free", "nemotron-3-ultra-550b"), ("gemini", "gemini-3.5-flash-lite"),
              ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"), ("ollama-night", "qwen3:8b")],
    "data": [("free", "qwen3.8-27b"), ("free", "gpt-oss-120b"), ("free", "gpt-oss-20b"), ("free", "llama-3.3-70b"),
             ("free", "mistral-small-3.2-24b"), ("free", "nemotron-3-ultra-550b"), ("ollama-night", "qwen3:8b")],  # nemotron — NVIDIA Open Model License
}
# Optional billed fallback for coding. GPT-6 Luna is the configured low-cost
# OpenAI API option; only add it when the owner has already provided a key.
if (ROOT / "config" / "openai.key").is_file():
    CHAINS["coder"].insert(2, ("openai", "gpt-6-luna"))
CHAINS["judge"] = CHAINS["notes"]
# сценарии/тексты для роликов (канал про историю): сначала платный Claude (Sonnet → Haiku), потом бесплатные облака,
# в конце — своя Ollama (днём при интернете выключена offline_gate) — 21.12 audit #149: описание было устаревшим
CHAINS["story"] = [("anthropic", "claude-sonnet-5-5"), ("anthropic", "claude-haiku-5-5"), ("free", "auto"), ("gemini", "gemini-3.5-flash-lite"), ("free", "qwen3.8-27b"),
                   ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"), ("openrouter", "openrouter/free"),
                   ("ollama", "qwen3:8b")]
# 03.12 экономия (канал истории): фактчек по готовой статье и подбор тем — сначала дешёвая Haiku, потом бесплатные
CHAINS["story_check"] = [("anthropic", "claude-haiku-5-5")] + [c for c in CHAINS["story"] if c[1] not in ("claude-sonnet-5-5", "claude-haiku-5-5")]
OPEN_DATA = re.compile(r"^(free:(qwen|gpt-oss|llama|mistral|nemotron)|ollama)", re.I)  # что можно в обучение
GROQ_OWNER_ONLY = "openai/gpt-oss-120b"  # голос хозяина — никогда отсюда
DRAFT = re.compile(r"\s*(Here'?s a thinking process|Thinking Process|Okay, (the user|let me|so)|We need to|"
                   r"The user (asks|wants)|Let me think|Пользователь (просит|хочет|спрашивает))", re.I)
_COOL: dict[str, float] = {}


class Busy(Exception):
    def __init__(self, wait: float, msg: str = ""):
        super().__init__(msg or f"все модели заняты, ждать ~{wait:.0f} с")
        self.wait = wait


def _key(name: str) -> str:
    p = ROOT / "config" / name
    return p.read_text().strip() if p.exists() else ""


def night() -> bool:
    return 1 <= time.localtime().tm_hour < 7


def _clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    return re.sub(r"<think>.*\Z", "", re.sub(r"\A.*?</think>", "", text, flags=re.S), flags=re.S).strip()   # 21.12 audit #122: незакрытый


def _is_draft(out: str) -> bool:
    """21.12 audit #121: черновик — только при втором признаке (длинно или «user/пользователь»)."""
    return bool(DRAFT.match(out or "")) and (len(out) >= 300 or bool(re.search(r"\buser\b|пользовател|/no_think", out, re.I)))


_USAGE = __import__("threading").local()   # 21.12 аудит #350: usage последнего ответа API в этом потоке (возврат chat() не меняется)


def last_usage() -> dict:
    """{"prompt_tokens","completion_tokens"} последнего удачного вызова chat() в этом потоке; {} — ответ без usage."""
    return dict(getattr(_USAGE, "u", None) or {})


@__import__("cloud_guard").guard("open_brain")
def _call(prov: str, model: str, messages: list[dict], max_tokens: int, temperature: float, timeout: float) -> str:
    if prov.startswith("ollama"):
        import offline_gate; offline_gate.check()  # днём при интернете qwen3:8b не грузим
        r = httpx.post("http://127.0.0.1:11434/api/chat", timeout=httpx.Timeout(min(max(timeout, 120), 180), connect=5), json={   # 21.12 r3: было ≥600 с — ночью фон памяти висел по 4+ мин
            "model": model, "messages": messages, "stream": False, "think": False, "keep_alive": "10m" if 1 <= time.localtime().tm_hour < 7 else "1m",
            "options": {"num_predict": max_tokens, "temperature": temperature, "num_ctx": 8192}})
        r.raise_for_status()
        return _clean(r.json()["message"]["content"])
    if prov == "apple":   # 2004: Apple Foundation Models на устройстве
        import providers
        return _clean(providers.apple_ask(messages))
    if prov not in PROVIDERS:   # 460/689: любой провайдер из config/providers.yaml
        import providers
        return _clean(providers.chat(prov, model, messages, max_tokens, temperature, timeout, bg=True))
    url, keyf = PROVIDERS[prov]
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if prov == "groq":
        body["reasoning_effort"] = "low" if "gpt-oss" in model else "none"
    elif prov == "anthropic":
        body.pop("temperature", None)   # новые Claude отвергают temperature (400)
    elif prov == "openai":
        # Reasoning models use the completion token limit and reject the
        # sampling temperature parameter; keep coding calls compatible.
        body.pop("max_tokens", None)
        body.pop("temperature", None)
        body["max_completion_tokens"] = max_tokens
        body["reasoning_effort"] = "low"
    try:   # 758: общий keep-alive клиент
        import providers
        post = providers.client(url).post
    except Exception:  # noqa: BLE001
        post = httpx.post
    r = post(f"{url}/chat/completions", json=body, timeout=timeout,
             headers={"Authorization": f"Bearer {_key(keyf)}"})
    if r.status_code in (413, 429) or "rate_limit" in r.text[:300] or "exhausted" in r.text[:300] or "quota" in r.text[:300].lower():
        wait = float(r.headers.get("retry-after") or 0) or (3600 if "per day" in r.text or "exhausted" in r.text else 60)
        _COOL[f"{prov}:{model}"] = time.time() + min(wait, 3 * 3600)
        raise RuntimeError(f"лимит {wait:.0f} с")
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code}: {r.text[:150]}")
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:150])
    _USAGE.u = j.get("usage") if isinstance(j.get("usage"), dict) else {}
    return _clean(j["choices"][0]["message"].get("content") or "")


def chain_list(chain: str, exclude: set[str] | None = None, prefer: str | None = None) -> list[tuple[str, str]]:
    """Цепочка с учётом «мозг — клод/гемини/локальный» (866), «без локальных» (691) и exclude (711: рецензент
    другого провайдера). Groq из выбора мозга исключён: он только для живых запросов."""
    base = list(CHAINS[chain])
    try:
        import providers
        pf = providers.get_pref()
        want = prefer or pf.get("brain")
        if pf.get("no_local"):
            base = [e for e in base if not e[0].startswith("ollama")]
        if want and want not in ("auto", "groq"):
            if want == "local":
                front = [("ollama", m) for p, m in base if p.startswith("ollama")] or [("ollama", CFG["brain"]["model"])]
                base = front[:1] + [e for e in base if not e[0].startswith("ollama")] + front[1:] if not pf.get("no_local") else base
            elif want == "apple":
                base = [("apple", "")] + base
            else:
                front = [e for e in base if e[0] == want]
                if not front and providers.key_of(want):
                    front = [(want, providers.default_model(want))]
                base = front + [e for e in base if e not in front]
    except Exception:  # noqa: BLE001
        pass
    if exclude:
        base = [e for e in base if e[0].replace("-night", "") not in exclude]
    return base


def chat(chain: str, messages: list[dict], max_tokens: int = 2000, temperature: float = 0.3,
         timeout: float = 120, log=None, exclude: set[str] | None = None, prefer: str | None = None) -> tuple[str, str]:
    errors = []
    _USAGE.u = {}
    for prov, model in chain_list(chain, exclude, prefer):
        name = f"{prov.replace('-night', '')}:{model}"
        if prov == "groq" and (chain != "coder" or model == GROQ_OWNER_ONLY):
            continue
        if prov == "ollama-night" and not night():
            continue
        if time.time() < _COOL.get(name, 0):
            continue
        _USAGE.u = {}   # #350: usage только от модели, давшей ответ
        try:
            out = _call(prov, model, messages, max_tokens, temperature, timeout)
        except Exception as e:  # noqa: BLE001 — сеть/лимит/ошибка: следующая модель
            errors.append(f"{name}: {str(e)[:80]}")
            if "лимит" not in str(e):
                _COOL[name] = time.time() + 60
            continue
        if not out or _is_draft(out):
            errors.append(f"{name}: пустой ответ/черновик")
            _COOL[name] = time.time() + 30
            continue
        return out, name
    if log:
        log("  мозг: " + " | ".join(errors)[:400])
    soon = [t - time.time() for t in _COOL.values() if t > time.time()]
    raise Busy(min(soon) if soon else 300, "; ".join(errors)[:300])


def is_open(model_name: str) -> bool:
    """Можно ли ответ этой модели класть в обучающие данные."""
    return bool(OPEN_DATA.match(model_name))


def selftest() -> bool:
    import providers
    import tempfile
    old = providers.PREF_FILE, providers.CONF
    try:
        with tempfile.TemporaryDirectory() as td:
            providers.PREF_FILE, providers.CONF = Path(td) / "p.json", Path(td)
            (Path(td) / "anthropic.key").write_text("sk-ant-x")
            base = chain_list("notes")
            ok = base == CHAINS["notes"]
            providers.set_pref(brain="anthropic")
            c = chain_list("notes")
            ok &= c[0][0] == "anthropic" and len(c) == len(base) + 1
            providers.set_pref(brain="local")
            ok &= chain_list("notes")[0][0] == "ollama"
            providers.set_pref(brain="groq")
            ok &= chain_list("notes") == base
            providers.set_pref(brain=None, no_local=True)
            ok &= not any(e[0].startswith("ollama") for e in chain_list("coder"))
            providers.set_pref(no_local=None)
            ok &= all(e[0] != "gemini" for e in chain_list("coder", exclude={"gemini"}))
            return bool(ok)
    finally:
        providers.PREF_FILE, providers.CONF = old


if __name__ == "__main__":
    print(selftest())

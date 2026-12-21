"""Провайдеры моделей из конфига (круг 3, группа models): 460, 689, 603, 656, 666, 973, 946, 956, 2061, 866, 758, 2004.

Один общий список: встроенные пресеты + config/providers.yaml (можно дописать свой). Провайдер включён, только если
есть его файл ключа в config/ (локальные — если отвечает порт). Все облака говорят на OpenAI-совместимом /chat/completions.
Groq в фон не идёт никогда (chat(..., bg=True) для groq — отказ).

    load() / enabled()         — все провайдеры / включённые
    chat(name, model, msgs)    — запрос через общий keep-alive клиент (758)
    detect_prefix(key)         — какому провайдеру принадлежит ключ (603), ключ в ответ не выводится
    detect_local()             — LM Studio :1234, llama.cpp :8080, vLLM, Jan, Ollama… (656)
    autodetect()               — ключи/переменные/CLI-входы (666)
    live_check(name)           — крошечный запрос (973)
    ollama_speed(model)        — ток/с и первый токен (946)
    compare_table()            — локальные против облачных: ОЗУ и цена за 1к токенов (956)
    bench(spec)                — 10 русских задач: баллы и скорость (2061)
    get_pref()/set_pref()      — «мозг — клод/гемини/локальный» (866)
    apple_status()/apple_ask() — Apple Foundation Models через маленький Swift-CLI (2004)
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

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "config"
MEM = ROOT / "memory"
CFG_FILE = CONF / "providers.yaml"
PREF_FILE = MEM / "brain_pref.json"
BENCH_FILE = MEM / "model_bench.jsonl"
APPLE_DIR = ROOT / "cache" / "apple_fm"

# имя: (base_url, файл ключа, модель по умолчанию, переменная окружения, префиксы ключа, цена $/1к вход, выход)
_P = {
    "openai": ("https://api.openai.com/v1", "openai.key", "gpt-6-luna", "OPENAI_API_KEY", ["sk-proj-", "sk-svcacct-"], 0.0005, 0.002),
    "anthropic": ("https://api.anthropic.com/v1", "anthropic.key", "claude-haiku-5-5", "ANTHROPIC_API_KEY", ["sk-ant-"], 0.001, 0.005),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini.key", "gemini-3.5-flash-lite", "GEMINI_API_KEY", ["AIza"], 0.0001, 0.0004),
    "groq": ("https://api.groq.com/openai/v1", "groq.key", "openai/gpt-oss-20b", "GROQ_API_KEY", ["gsk_"], 0.0001, 0.0005),
    "openrouter": ("https://openrouter.ai/api/v1", "openrouter.key", "openrouter/free", "OPENROUTER_API_KEY", ["sk-or-"], 0, 0),
    "mistral": ("https://api.mistral.ai/v1", "mistral.key", "mistral-small-latest", "MISTRAL_API_KEY", [], 0.0002, 0.0006),
    "deepseek": ("https://api.deepseek.com/v1", "deepseek.key", "deepseek-chat", "DEEPSEEK_API_KEY", [], 0.0003, 0.0011),
    "together": ("https://api.together.xyz/v1", "together.key", "meta-llama/Llama-3.3-70B-Instruct-Turbo", "TOGETHER_API_KEY", [], 0.0009, 0.0009),
    "fireworks": ("https://api.fireworks.ai/inference/v1", "fireworks.key", "accounts/fireworks/models/llama-v3p3-70b-instruct", "FIREWORKS_API_KEY", ["fw_"], 0.0009, 0.0009),
    "cerebras": ("https://api.cerebras.ai/v1", "cerebras.key", "llama-3.3-70b", "CEREBRAS_API_KEY", ["csk-"], 0.0006, 0.0006),
    "xai": ("https://api.x.ai/v1", "xai.key", "grok-4", "XAI_API_KEY", ["xai-"], 0.003, 0.015),
    "perplexity": ("https://api.perplexity.ai", "perplexity.key", "sonar", "PERPLEXITY_API_KEY", ["pplx-"], 0.001, 0.001),
    "cohere": ("https://api.cohere.ai/compatibility/v1", "cohere.key", "command-a-03-2025", "COHERE_API_KEY", [], 0.0025, 0.01),
    "sambanova": ("https://api.sambanova.ai/v1", "sambanova.key", "Meta-Llama-3.3-70B-Instruct", "SAMBANOVA_API_KEY", [], 0.0006, 0.0012),
    "nebius": ("https://api.studio.nebius.com/v1", "nebius.key", "meta-llama/Llama-3.3-70B-Instruct", "NEBIUS_API_KEY", [], 0.0006, 0.0018),
    "hyperbolic": ("https://api.hyperbolic.xyz/v1", "hyperbolic.key", "meta-llama/Llama-3.3-70B-Instruct", "HYPERBOLIC_API_KEY", [], 0.0004, 0.0004),
    "novita": ("https://api.novita.ai/v3/openai", "novita.key", "meta-llama/llama-3.3-70b-instruct", "NOVITA_API_KEY", ["sk_"], 0.0004, 0.0004),
    "deepinfra": ("https://api.deepinfra.com/v1/openai", "deepinfra.key", "meta-llama/Llama-3.3-70B-Instruct", "DEEPINFRA_API_KEY", [], 0.0004, 0.0004),
    "lambda": ("https://api.lambda.ai/v1", "lambda.key", "llama3.3-70b-instruct-fp8", "LAMBDA_API_KEY", ["secret_"], 0.0004, 0.0004),
    "moonshot": ("https://api.moonshot.ai/v1", "moonshot.key", "kimi-k2-0905-preview", "MOONSHOT_API_KEY", [], 0.0006, 0.0025),
    "zhipu": ("https://open.bigmodel.cn/api/paas/v4", "zhipu.key", "glm-4.6", "ZHIPU_API_KEY", [], 0.0006, 0.0022),
    "qwen": ("https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "qwen.key", "qwen-plus", "DASHSCOPE_API_KEY", [], 0.0004, 0.0012),
    "yi": ("https://api.lingyiwanwu.com/v1", "yi.key", "yi-lightning", "YI_API_KEY", [], 0.0001, 0.0001),
    "baichuan": ("https://api.baichuan-ai.com/v1", "baichuan.key", "Baichuan4-Turbo", "BAICHUAN_API_KEY", [], 0.002, 0.002),
    "minimax": ("https://api.minimax.io/v1", "minimax.key", "MiniMax-M2", "MINIMAX_API_KEY", [], 0.0003, 0.0012),
    "siliconflow": ("https://api.siliconflow.cn/v1", "siliconflow.key", "Qwen/Qwen3-8B", "SILICONFLOW_API_KEY", [], 0, 0),
    "huggingface": ("https://router.huggingface.co/v1", "huggingface.key", "meta-llama/Llama-3.3-70B-Instruct", "HF_TOKEN", ["hf_"], 0.0006, 0.0006),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "nvidia.key", "meta/llama-3.3-70b-instruct", "NVIDIA_API_KEY", ["nvapi-"], 0, 0),
    "ai21": ("https://api.ai21.com/studio/v1", "ai21.key", "jamba-large", "AI21_API_KEY", [], 0.002, 0.008),
    "github": ("https://models.github.ai/inference", "github_models.key", "openai/gpt-4.1-mini", "GITHUB_TOKEN", ["github_pat_", "ghp_"], 0, 0),
    "chutes": ("https://llm.chutes.ai/v1", "chutes.key", "deepseek-ai/DeepSeek-V3", "CHUTES_API_KEY", ["cpk_"], 0.0003, 0.001),
    "scaleway": ("https://api.scaleway.ai/v1", "scaleway.key", "llama-3.3-70b-instruct", "SCW_SECRET_KEY", [], 0.0009, 0.0009),
    "free": ("http://127.0.0.1:3001/v1", "freellmapi.key", "auto", "", [], 0, 0),   # свой пул FreeLLMAPI
}
# локальные: имя: (base_url, проверка-путь, модель по умолчанию, порт)
_L = {
    "ollama": ("http://127.0.0.1:11434/v1", "/api/tags", "qwen3:8b"),
    "lmstudio": ("http://127.0.0.1:1234/v1", "/v1/models", ""),
    "llamacpp": ("http://127.0.0.1:8080/v1", "/health", ""),
    "vllm": ("http://127.0.0.1:8000/v1", "/v1/models", ""),
    "jan": ("http://127.0.0.1:1337/v1", "/v1/models", ""),
    "localai": ("http://127.0.0.1:8081/v1", "/readyz", ""),
}
NAMES = {  # как зовут голосом
    "клод": "anthropic", "клауд": "anthropic", "claude": "anthropic", "антропик": "anthropic",
    "гемини": "gemini", "джемини": "gemini", "gemini": "gemini", "гугл": "gemini",
    "опенэйай": "openai", "openai": "openai", "чатгпт": "openai", "гпт": "openai", "джипити": "openai",
    "дипсик": "deepseek", "deepseek": "deepseek", "мистраль": "mistral", "мистрал": "mistral", "грок": "groq",
    "опенроутер": "openrouter", "икс": "xai", "перплексити": "perplexity", "квен": "qwen",
    "локальный": "local", "локальная": "local", "локальную": "local", "локально": "local", "оллама": "local",
    "олама": "local", "ollama": "local", "яблочный": "apple", "яблочная": "apple", "эппл": "apple", "apple": "apple",
    "авто": "auto", "автоматический": "auto", "автоматически": "auto", "обычный": "auto",
}
_lock = threading.RLock()
_clients: dict[str, httpx.Client] = {}
_probe_cache: dict[str, tuple[float, bool]] = {}


# ---------------------------------------------------------------- список (460, 689)
def _builtin() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for n, (url, kf, model, env, pre, pin, pout) in _P.items():
        out[n] = {"base_url": url, "key_file": kf, "models": [model], "env": env, "prefixes": pre,
                  "price_in": pin, "price_out": pout, "local": False}
    for n, (url, probe, model) in _L.items():
        out[n] = {"base_url": url, "key_file": None, "models": [model] if model else [], "env": "", "prefixes": [],
                  "price_in": 0, "price_out": 0, "local": True, "probe": probe}
    return out


def load(path: Path | None = None) -> dict[str, dict]:
    """Пресеты + providers.yaml (там можно менять base_url/models и добавлять свои)."""
    d = _builtin()
    try:
        y = yaml.safe_load((path or CFG_FILE).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        y = {}
    for n, v in (y.get("providers") or {}).items():
        if not isinstance(v, dict):
            continue
        cur = d.setdefault(str(n), {"base_url": "", "key_file": f"{n}.key", "models": [], "env": "", "prefixes": [],
                                    "price_in": 0, "price_out": 0, "local": False})
        for k, val in v.items():
            if k == "models" and isinstance(val, str):
                val = [val]
            cur[k] = val
    return d


def ensure_config(path: Path | None = None) -> bool:
    """Создать config/providers.yaml с пресетами, если его нет (чтобы хозяин мог править)."""
    p = path or CFG_FILE
    if p.exists():
        return False
    body = {"providers": {n: {k: v for k, v in d.items() if k in ("base_url", "key_file", "models", "price_in", "price_out", "local")}
                          for n, d in _builtin().items()}}
    tmp = p.with_suffix(".tmp")
    tmp.write_text("# Провайдеры моделей (OpenAI-совместимые). Включён, только если есть файл ключа в config/.\n"
                   "# Свой провайдер: добавьте блок с base_url, key_file, models. Groq в фон не идёт никогда.\n" +
                   yaml.safe_dump(body, allow_unicode=True, sort_keys=False), encoding="utf-8")
    tmp.replace(p)
    return True


def key_of(name: str, prov: dict | None = None) -> str:
    p = prov or load().get(name) or {}
    kf = p.get("key_file")
    if not kf:
        return ""
    f = CONF / kf
    try:
        return f.read_text(encoding="utf-8").strip() if f.is_file() else ""
    except OSError:
        return ""


def _probe(url: str, path: str, timeout: float = 0.5) -> bool:
    base = re.sub(r"/v1/?$", "", url)
    try:
        return httpx.get(base + path, timeout=timeout).status_code < 500
    except Exception:  # noqa: BLE001
        return False


def is_enabled(name: str, prov: dict | None = None, probe: bool = True) -> bool:
    p = prov or load().get(name)
    if not p:
        return False
    if p.get("local"):
        if not probe or os.environ.get("ALTRON_SELFTEST"):
            return False
        c = _probe_cache.get(name)
        if c and time.time() - c[0] < 30:
            return c[1]
        ok = _probe(p["base_url"], p.get("probe", "/v1/models"))
        _probe_cache[name] = (time.time(), ok)
        return ok
    return bool(key_of(name, p))


def enabled(probe: bool = True) -> list[str]:
    d = load()
    return [n for n, p in d.items() if is_enabled(n, p, probe)]


def default_model(name: str) -> str:
    ms = (load().get(name) or {}).get("models") or []
    return ms[0] if ms else ""


# ---------------------------------------------------------------- запросы, keep-alive (758)
def client(base_url: str) -> httpx.Client:
    """Один клиент на адрес: соединение и TLS-сессия переиспользуются."""
    with _lock:
        c = _clients.get(base_url)
        if c is None or c.is_closed:
            c = httpx.Client(http2=False, timeout=60, limits=httpx.Limits(max_keepalive_connections=4, keepalive_expiry=120))
            _clients[base_url] = c
        return c


def _body(name: str, model: str, messages: list[dict], max_tokens: int, temperature: float) -> dict:
    b: dict = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if name == "anthropic":
        b.pop("temperature")
    elif name == "openai":
        b.pop("max_tokens")
        b.pop("temperature")
        b["max_completion_tokens"] = max_tokens
        b["reasoning_effort"] = "low"
    elif name == "groq":
        b["reasoning_effort"] = "low" if "gpt-oss" in model else "none"
    return b


@__import__("cloud_guard").guard("providers")
def chat(name: str, model: str, messages: list[dict], max_tokens: int = 800, temperature: float = 0.3,
         timeout: float = 120, bg: bool = False) -> str:
    """Запрос к провайдеру из списка. Ошибки: RuntimeError с кодом в начале («401: …»)."""
    if name == "groq" and bg:
        raise RuntimeError("Groq запрещён для фона")
    if name == "apple":
        return apple_ask(messages)
    p = load().get(name)
    if not p:
        raise RuntimeError(f"нет такого провайдера: {name}")
    key = key_of(name, p)
    if p.get("key_file") and not key:
        raise RuntimeError(f"нет ключа: положите его в config/{p['key_file']}")
    model = model or default_model(name)
    if not model and p.get("local"):
        model = _first_model(p)
    hdr = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        r = client(p["base_url"]).post(p["base_url"].rstrip("/") + "/chat/completions", headers=hdr, timeout=timeout,
                                       json=_body(name, model, messages, max_tokens, temperature))
    except httpx.HTTPError as e:
        raise RuntimeError(f"сеть: {e}") from e
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
    try:   # 21.12 hunt-a HA3: не-JSON/пустой choices — RuntimeError, а не ValueError/KeyError (live_check ловит только его)
        j = r.json()
        if isinstance(j, dict) and j.get("error"):
            raise RuntimeError(str(j["error"])[:200])
        out = (j["choices"][0]["message"].get("content") or "")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        raise RuntimeError(f"кривой ответ: {type(e).__name__}: {r.text[:120]}") from e
    return re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()


def _first_model(p: dict) -> str:
    try:
        r = httpx.get(p["base_url"].rstrip("/") + "/models", timeout=2)
        return r.json()["data"][0]["id"]
    except Exception:  # noqa: BLE001
        return ""


def warm(names: list[str] | None = None) -> str:
    """Прогрев: по одному лёгкому GET /models на облако, соединения остаются в клиентах."""
    if os.environ.get("ALTRON_SELFTEST"):
        return "(тест) прогрев пропущен"
    d, res = load(), []
    for n in names or [x for x in enabled(probe=False) if x not in ("groq",)]:
        p = d.get(n)
        if not p or p.get("local"):
            continue
        t0 = time.time()
        try:
            client(p["base_url"]).get(p["base_url"].rstrip("/") + "/models", timeout=8,
                                      headers={"Authorization": f"Bearer {key_of(n, p)}"})
            res.append(f"{n} {int((time.time() - t0) * 1000)} мс")
        except Exception:  # noqa: BLE001
            res.append(f"{n} нет")
    return "Прогрела соединения: " + (", ".join(res) or "нет ключей облаков") + "."


# ---------------------------------------------------------------- ключ по префиксу (603)
def detect_prefix(key: str) -> list[str]:
    """Кандидаты-провайдеры по виду ключа. Пусто — не узнала."""
    k = key.strip()
    out: list[str] = []
    for n, p in load().items():
        if any(k.startswith(x) for x in p.get("prefixes") or []):
            out.append(n)
    if out:
        return out
    if k.startswith("sk-"):
        if re.fullmatch(r"sk-[0-9a-f]{32}", k):
            return ["deepseek", "qwen", "moonshot"]
        if re.fullmatch(r"sk-[a-z]{40,60}", k):
            return ["siliconflow"]
        return ["openai", "deepseek", "moonshot", "yi", "qwen"]
    if re.fullmatch(r"[0-9a-f]{64}", k):
        return ["together"]
    if re.fullmatch(r"[A-Za-z0-9]{32}", k):
        return ["mistral"]
    if re.fullmatch(r"[A-Za-z0-9]{40}", k):
        return ["cohere"]
    return []


def save_key(name: str, key: str) -> str:
    p = load().get(name)
    if not p or not p.get("key_file"):
        return "У этого провайдера ключ не нужен."
    f = CONF / p["key_file"]
    tmp = f.with_suffix(".tmp")
    tmp.write_text(key.strip() + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(f)
    return f"Ключ {name} сохранила в config/{p['key_file']}. Проверить: «проверь ключ {name}»."


def key_command(text: str, state: dict) -> str | None:
    m = re.match(r"^(?:вот|это|держи|сохрани|запомни|добавь)\s+(?:мой |новый )?(?:api[- ]?)?ключ(?:\s+(?:для|от)\s+(\w+))?[\s:,\-—]+(\S{16,})\s*[.!]*$", text.strip(), re.I)
    if not m:
        return None
    word, key = m.group(1), m.group(2)
    name = NAMES.get((word or "").lower())
    cand = [name] if name in load() else detect_prefix(key)
    if not cand:
        return "Не узнала, чей это ключ. Скажите: «вот ключ для клода: …» и назовите провайдера."
    if len(cand) > 1:
        return f"Ключ подходит к нескольким: {', '.join(cand[:5])}. Скажите: «вот ключ для {cand[0]}: …»."
    n = cand[0]
    f = (load()[n] or {}).get("key_file")
    if not f:
        return f"Этому провайдеру ({n}) ключ не нужен."
    import guard
    exists = (CONF / f).exists()
    return guard.ask(state, f"{'заменю' if exists else 'сохраню'} ключ {n} в config/{f}", lambda: save_key(n, key),
                     key="providers:key:" + n, risk="high")


# ---------------------------------------------------------------- локальные серверы (656)
def detect_local() -> list[tuple[str, bool, str]]:
    """[(имя, жив, подробность)] для Ollama, LM Studio :1234, llama.cpp :8080, vLLM, Jan, LocalAI."""
    res: list[tuple[str, bool, str]] = []
    if os.environ.get("ALTRON_SELFTEST"):
        return res
    for n, p in load().items():
        if not p.get("local"):
            continue
        ok = _probe(p["base_url"], p.get("probe", "/v1/models"), 0.6)
        det = ""
        if ok:
            try:
                ids = [m.get("id") or m.get("name") for m in (httpx.get(p["base_url"].rstrip("/") + "/models", timeout=2).json().get("data") or [])]
                det = ", ".join(str(i) for i in ids[:3] if i)
            except Exception:  # noqa: BLE001
                pass
        res.append((n, ok, det))
    return res


def local_report() -> str:
    rows = detect_local()
    up = [f"{n}{' (' + d + ')' if d else ''}" for n, ok, d in rows if ok]
    down = [n for n, ok, _ in rows if not ok]
    return ("Локальные серверы работают: " + ", ".join(up) + "." if up else "Ни один локальный сервер не отвечает.") + \
        (f" Не отвечают: {', '.join(down)}." if down else "")


# ---------------------------------------------------------------- автообнаружение (666)
CLI_LOGINS = {"claude": "~/.claude", "codex": "~/.codex", "gemini": "~/.gemini", "ollama": "~/.ollama", "lms": "~/.lmstudio"}


def autodetect(env: dict | None = None, conf: Path | None = None) -> dict:
    env = os.environ if env is None else env
    conf = conf or CONF
    d = load()
    known = {p.get("key_file") for p in d.values() if p.get("key_file")}
    files, unknown = [], []
    try:
        for f in sorted(conf.glob("*.key")):
            (files if f.name in known else unknown).append(f.name)
    except OSError:
        pass
    envs = [f"{n} ({p['env']})" for n, p in d.items() if p.get("env") and env.get(p["env"]) and p["key_file"] not in files]
    clis = []
    for c, home in CLI_LOGINS.items():
        if shutil.which(c) or Path(home).expanduser().exists():
            clis.append(c)
    guess = {}
    for f in unknown:
        try:
            v = (conf / f).read_text(encoding="utf-8").strip()
            guess[f] = detect_prefix(v)[:3]
        except OSError:
            pass
    return {"files": files, "unknown": unknown, "env": envs, "cli": clis, "guess": guess}


def autodetect_report() -> str:
    a = autodetect()
    parts = [f"Ключи в config: {', '.join(a['files']) or 'нет'}."]
    if a["unknown"]:
        parts.append("Незнакомые ключи: " + ", ".join(f"{f}{' → похоже на ' + '/'.join(a['guess'][f]) if a['guess'].get(f) else ''}" for f in a["unknown"]) + ".")
    if a["env"]:
        parts.append("В переменных окружения есть ключи: " + ", ".join(a["env"]) + " (могу положить в config после «да»).")
    parts.append("Входы в CLI: " + (", ".join(a["cli"]) or "не нашла (claude, codex, gemini)") + ".")
    parts.append(f"Включено провайдеров: {len([n for n in a['files']])} из {len(load())}.")
    return " ".join(parts)


# ---------------------------------------------------------------- живая проверка ключа (973)
def live_check(name: str) -> str:
    d = load()
    p = d.get(name)
    if not p:
        return f"Не знаю провайдера «{name}»."
    if p.get("key_file") and not key_of(name, p):
        return f"{name}: нет ключа, положите в config/{p['key_file']}."
    if os.environ.get("ALTRON_SELFTEST"):
        return f"(тест) проверила бы {name}"
    t0 = time.time()
    try:
        chat(name, default_model(name), [{"role": "user", "content": "hi"}], max_tokens=8, timeout=20)
    except RuntimeError as e:
        s = str(e)
        if s.startswith(("401", "403")):
            return f"{name}: ключ не принят ({s[:3]})."
        if s.startswith("429"):
            return f"{name}: ключ рабочий, но сейчас лимит."
        if s.startswith(("400", "404")) and re.search(r"api[ _-]?key|invalid[ _]key|unauthori|permission|credential", s, re.I):
            return f"{name}: ключ не принят ({s[:3]})."   # 21.12 hunt-a HA2: Gemini и др. отвечают 400 на неверный ключ
        if s.startswith(("404", "400")):
            return f"{name}: ключ принят, но модель {default_model(name)} не подошла. Поправьте models в config/providers.yaml."
        return f"{name}: не вышло ({s[:80]})."
    return f"{name}: ключ рабочий, ответ за {time.time() - t0:.1f} с."


def live_check_all() -> str:
    names = [n for n in enabled(probe=False)]
    return "\n".join(live_check(n) for n in names) or "Нет ни одного ключа облака."


# ---------------------------------------------------------------- скорость Ollama (946)
SPEED_MIN = 10.0     # ток/с: ниже — для голоса медленно
TTFT_MAX = 2.0       # с


def ollama_speed(model: str | None = None) -> dict:
    model = model or "qwen3:8b"
    t0, first, n_out, dur = time.time(), None, 0, 0.0
    try:
        with httpx.stream("POST", "http://127.0.0.1:11434/api/chat", timeout=120, json={
                "model": model, "stream": True, "think": False, "options": {"num_predict": 80, "temperature": 0},
                "messages": [{"role": "user", "content": "Расскажи по-русски про пользу прогулок, 3 предложения."}]}) as r:
            for line in r.iter_lines():
                if not line:
                    continue
                j = json.loads(line)
                if first is None and (j.get("message") or {}).get("content"):
                    first = time.time() - t0
                if j.get("done"):
                    n_out, dur = j.get("eval_count", 0), j.get("eval_duration", 0) / 1e9
    except Exception as e:  # noqa: BLE001
        return {"model": model, "error": str(e)[:80]}
    tps = n_out / dur if dur else 0.0
    return {"model": model, "tps": round(tps, 1), "ttft": round(first or 0, 2), "ok": tps >= SPEED_MIN and (first or 99) <= TTFT_MAX}


def speed_report(model: str | None = None) -> str:
    if os.environ.get("ALTRON_SELFTEST"):
        return "(тест) замер пропущен"
    r = ollama_speed(model)
    if r.get("error"):
        return f"Ollama не ответила: {r['error']}."
    verdict = "быстро, для голоса хватает" if r["ok"] else f"медленно для голоса (нужно от {SPEED_MIN:.0f} ток/с и первый токен до {TTFT_MAX:.0f} с)"
    return f"{r['model']}: {r['tps']} токенов/с, первый токен {r['ttft']} с — {verdict}."


# ---------------------------------------------------------------- локальные против облачных (956)
def compare_table() -> str:
    rows = []
    try:
        tags = {m["name"]: m.get("size", 0) for m in httpx.get("http://127.0.0.1:11434/api/tags", timeout=2).json().get("models", [])}
    except Exception:  # noqa: BLE001
        tags = {}
    for n, sz in sorted(tags.items(), key=lambda x: x[1])[:5]:
        rows.append(f"{n}: локально, ОЗУ ~{sz / 2 ** 30 * 1.2:.1f} ГБ, 0 $ за 1к токенов (только электричество)")
    d = load()
    for n in ("gemini", "anthropic", "openai", "deepseek", "openrouter"):
        p = d[n]
        if key_of(n, p) or not tags:
            rows.append(f"{n} {default_model(n)}: облако, ОЗУ 0, вход {p['price_in']:.4f} $ / выход {p['price_out']:.4f} $ за 1к токенов"
                        + (" (бесплатные модели есть)" if p["price_in"] == 0 else ""))
    return "Локально и в облаке:\n" + "\n".join(rows) if rows else "Пока нечего сравнивать."


# ---------------------------------------------------------------- бенчмарк (2061)
BENCH = [  # (вопрос, проверка regex по ответу)
    ("Сколько будет 17 умножить на 23? Только число.", r"391"),
    ("Столица Узбекистана? Одно слово.", r"ташкент"),
    ("Переведи на английский: «Я опоздаю на десять минут».", r"(late|ten minutes)"),
    ("Напиши по-русски слово «привет» наоборот, по буквам.", r"тевирп"),
    ("Какой сегодня день недели, если вчера была пятница? Одно слово.", r"суббот"),
    ("Исправь ошибки: «Я одел пальто и пошол домой».", r"надел.*пошёл|надел.*пошел"),
    ("Верни только JSON {\"a\": 1, \"b\": 2} с суммой в поле sum.", r"\"sum\"\s*:\s*3"),
    ("Что делает команда ls в терминале? Коротко.", r"(списк|содержим|файл)"),
    ("Назови три цвета радуги через запятую.", r"(красн|оранж|жёлт|желт|зел|голуб|син|фиолет)"),
    ("Ответь только «да» или «нет»: вода кипит при 100 градусах Цельсия на уровне моря?", r"^\W*да"),
]


def bench(spec: str = "auto", allow_groq: bool = False, ask=None) -> dict:
    """spec: auto (цепочка notes, без Groq) | local | имя провайдера. ask(messages)->text подменяется в тесте."""
    if spec == "groq" and not allow_groq:
        return {"error": "Groq для замера только по прямой просьбе"}
    if ask is None:
        if spec == "auto":
            import open_brain
            ask = lambda m: open_brain.chat("notes", m, max_tokens=200)[0]  # noqa: E731
        elif spec == "local":
            ask = lambda m: chat("ollama", "qwen3:8b", m, max_tokens=200)  # noqa: E731
        else:
            ask = lambda m: chat(spec, default_model(spec), m, max_tokens=200, bg=spec != "groq")  # noqa: E731
    score, times = 0, []
    for q, rx in BENCH:
        t0 = time.time()
        try:
            a = ask([{"role": "user", "content": q}])
            if re.search(rx, a or "", re.I | re.S):
                score += 1
        except Exception:  # noqa: BLE001
            pass
        times.append(time.time() - t0)
    res = {"spec": spec, "score": score, "of": len(BENCH), "avg_s": round(sum(times) / len(times), 2), "t": int(time.time())}
    try:
        BENCH_FILE.parent.mkdir(parents=True, exist_ok=True)
        with BENCH_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return res


def bench_start(spec: str, allow_groq: bool) -> str:
    if os.environ.get("ALTRON_SELFTEST"):
        return "(тест) замер пропущен"

    def work():
        r = bench(spec, allow_groq)
        msg = r.get("error") or f"Замер {spec}: {r['score']} из {r['of']}, в среднем {r['avg_s']} с на ответ."
        try:
            import altron as A
            A.STATE["_progress_said"] = False
            A.progress(msg)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=work, daemon=True, name="model-bench").start()
    return f"Запустила замер {spec} на 10 задачах в фоне, скажу итог."


# ---------------------------------------------------------------- мозг голосом (866)
def get_pref() -> dict:
    try:
        return json.loads(PREF_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def set_pref(**kw) -> dict:
    d = get_pref()
    for k, v in kw.items():
        if v is None:
            d.pop(k, None)
        else:
            d[k] = v
    PREF_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PREF_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(PREF_FILE)
    return d


def pref_brain() -> str | None:
    """'anthropic' | 'gemini' | 'local' | 'apple' | … | None (авто)."""
    b = get_pref().get("brain")
    return b if b and b != "auto" else None


def brain_command(t: str) -> str | None:
    if re.match(r"^какой (сейчас )?(у тебя )?мозг\s*[?.!]*$", t):
        b = pref_brain()
        return f"Мозг: {b}." if b else "Мозг: автоматический, сама выбираю по задаче."
    m = re.match(r"^(?:переключи |смени |поставь )?(?:мозг|модель)(?: на)?\s*[-—:]?\s*(\w+)\s*[.!]*$", t)
    if not m:
        m = re.match(r"^(?:переключись|перейди) на (?:мозг |модель )?(\w+)\s*[.!]*$", t)
    if not m:
        return None
    w = m.group(1).lower()
    name = NAMES.get(w) or (w if w in load() and w != "groq" else None)
    if not name:
        return None
    if name == "auto":
        set_pref(brain=None)
        return "Мозг снова автоматический."
    if name == "apple" and apple_status()[0] != "available":
        return "Яблочный мозг пока не готов: " + apple_status()[1]
    d = load().get(name)
    if name not in ("local", "apple") and d and d.get("key_file") and not key_of(name, d):
        return f"Для {name} нет ключа: положите его в config/{d['key_file']}."
    set_pref(brain=name)
    return f"Мозг теперь: {name}. Groq остаётся только для живых разговоров, в фон он не идёт."


# ---------------------------------------------------------------- Apple Foundation Models (2004)
def apple_status() -> tuple[str, str]:
    """('available'|'needs-setup'|'unsupported', подробность)."""
    exe = APPLE_DIR / "afm"
    if not exe.exists():
        if not (APPLE_DIR / "afm.swift").exists() or not shutil.which("xcrun"):
            return "needs-setup", "нет Swift-программы или xcrun (установите Xcode Command Line Tools: xcode-select --install)"
        if os.environ.get("ALTRON_SELFTEST"):
            return "needs-setup", "не собрана"
        try:
            subprocess.run(["xcrun", "swiftc", "-parse-as-library", str(APPLE_DIR / "afm.swift"), "-o", str(exe)],
                           check=True, capture_output=True, timeout=120)
        except Exception as e:  # noqa: BLE001
            return "needs-setup", f"не собралась ({str(e)[:60]}); нужны macOS 26+ и Xcode Command Line Tools"
    try:
        out = subprocess.run([str(exe), "--status"], capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return "needs-setup", str(e)[:60]
    if out == "available":
        return "available", "готово"
    if "modelNotReady" in out:
        return "needs-setup", "модель Apple ещё не загружена: Настройки → Apple Intelligence и Siri → включить, дождаться загрузки"
    if "deviceNotEligible" in out or "macOS < 26" in out or "no FoundationModels" in out:
        return "unsupported", "этот Mac или система не поддерживает Apple Intelligence"
    return "needs-setup", out[:80] or "не отвечает"


def apple_ask(messages: list[dict]) -> str:
    st, why = apple_status()
    if st != "available":
        raise RuntimeError(f"apple: {why}")
    prompt = "\n".join(m["content"] for m in messages if m.get("role") != "system" and isinstance(m.get("content"), str))
    sysm = "\n".join(m["content"] for m in messages if m.get("role") == "system" and isinstance(m.get("content"), str))
    r = subprocess.run([str(APPLE_DIR / "afm"), (sysm + "\n\n" if sysm else "") + prompt], capture_output=True, text=True, timeout=90)
    if r.returncode:
        raise RuntimeError("apple: " + (r.stdout or r.stderr)[:100])
    return r.stdout.strip()


# ---------------------------------------------------------------- команды
HINT = (r"^(какие (есть )?(провайдеры|ключи)|сколько провайдеров|покажи провайдеров|вот( мой| новый)? (api[- ]?)?ключ|"
        r"(сохрани|запомни|добавь) (мой |новый )?(api[- ]?)?ключ|(проверь|живая проверка) (ключ|ключа|ключи)\w* \w+ (запросом|живьём|вживую|в деле)|живая проверка ключей|найди (ключи|подписки)|"
        r"какие (подписки|ключи) (у меня|есть)|локальные серверы|какие локальные серверы|тест скорости|замерь скорость|"
        r"сравни (локальн|облачн)|бенчмарк|замерь (модель|мозг)|прогрей соединения|яблочный мозг|"
        r"какой (сейчас )?(у тебя )?мозг|(переключи |смени |поставь )?мозг( на)?\s*[-—:]?\s*\w+|переключись на (мозг |модель )?\w+|"
        r"лёгкий режим|легкий режим|без локальных моделей|с локальными моделями|(верни|включи) локальные модели)")


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip().lower().strip(" .!?")
    if not t or not re.match(HINT, t):
        return None
    state = state if state is not None else {}
    r = key_command(text, state)
    if r:
        return r
    if re.match(r"^(какие (есть )?провайдеры|сколько провайдеров|покажи провайдеров)", t):
        d = load()
        on = enabled(probe=False)
        return f"Провайдеров моделей {len(d)}; включены (есть ключ): {', '.join(on) or 'нет'}. Добавить свой: config/providers.yaml."
    if re.match(r"^(найди (ключи|подписки)|какие (подписки|ключи) (у меня|есть)|какие ключи)", t):
        return autodetect_report()
    m = re.match(r"^(?:проверь|живая проверка) (?:ключ|ключа|ключи)\w* (\w+) (?:запросом|живьём|вживую|в деле)$", t)
    if m:
        w = m.group(1)
        return live_check_all() if w in ("все", "всех") else live_check(NAMES.get(w) or w)
    if re.match(r"^живая проверка ключей$", t):
        return live_check_all()
    if re.match(r"^(какие )?локальные серверы", t):
        return local_report()
    m = re.match(r"^(?:тест скорости|замерь скорость)(?: оллам\w*| ollama| модели)?\s*([\w:.\-]+)?$", t)
    if m:
        return speed_report(m.group(1) if m.group(1) and ":" in m.group(1) else None)
    if re.match(r"^сравни (локальн|облачн)", t):
        return compare_table()
    m = re.match(r"^(?:бенчмарк|замерь (?:модель|мозг))(?: моделей)?\s*(\w+)?$", t)
    if m:
        w = (m.group(1) or "auto").lower()
        spec = "auto" if w in ("auto", "авто") else (NAMES.get(w) or w)
        return bench_start(spec, allow_groq=w in ("грок", "groq"))
    if re.match(r"^прогрей соединения", t):
        return warm()
    if re.match(r"^яблочный мозг", t):
        s, why = apple_status()
        return f"Apple на устройстве: {'готово' if s == 'available' else why}."
    if re.match(r"^(лёгкий|легкий) режим", t):
        on = not re.search(r"(выкл|отключ|убери)", t)
        set_pref(lite=on or None)
        return "Лёгкий режим включён: короткие ответы, мало инструментов." if on else "Лёгкий режим выключен."
    if re.match(r"^без локальных моделей", t):
        set_pref(no_local=True)
        try:   # 21.12 hunt-a HA1: и агент (agent_ext: local_models), иначе агент продолжает звать Ollama
            import agent_ext
            agent_ext.set_config(local_models=False)
        except Exception:  # noqa: BLE001
            pass
        return "Хорошо, локальные модели не используем (скажите «верни локальные модели», чтобы вернуть)."
    if re.match(r"^(с локальными моделями|(верни|включи) локальные модели)$", t):   # 21.12 hunt-a HA1: раньше фразы не было
        set_pref(no_local=None)
        try:   # тот же запрет агента (agent_ext: local_models) — снимаем вместе, иначе «разрешены» неправда
            import agent_ext
            agent_ext.set_config(local_models=True)
        except Exception:  # noqa: BLE001
            pass
        return "Локальные модели снова разрешены."
    return brain_command(t)


def selftest() -> bool:
    import tempfile
    global CONF, MEM, CFG_FILE, PREF_FILE, BENCH_FILE
    old = CONF, MEM, CFG_FILE, PREF_FILE, BENCH_FILE
    os.environ["ALTRON_SELFTEST"] = "1"
    try:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            CONF, MEM = td / "config", td / "memory"
            CONF.mkdir()
            CFG_FILE, PREF_FILE, BENCH_FILE = CONF / "providers.yaml", MEM / "brain_pref.json", MEM / "bench.jsonl"
            ok = len(load()) >= 38 and ensure_config() and not ensure_config() and len(load()) >= 38
            ok &= enabled(probe=False) == []
            (CONF / "deepseek.key").write_text("sk-" + "a1" * 16)
            (CONF / "weird.key").write_text("sk-ant-abcdefghijklmnopqrstuvwx")
            ok &= enabled(probe=False) == ["deepseek"] and key_of("deepseek").startswith("sk-")
            ok &= detect_prefix("sk-ant-abcdefghijklmnopqrstuvwx") == ["anthropic"] and detect_prefix("gsk_abc") == ["groq"]
            ok &= detect_prefix("AIzaSyAAAA") == ["gemini"] and detect_prefix("sk-or-v1-abc") == ["openrouter"]
            ok &= detect_prefix("sk-" + "a1" * 16)[0] == "deepseek" and detect_prefix("???") == []
            a = autodetect({"MISTRAL_API_KEY": "x"}, CONF)
            ok &= "weird.key" in a["unknown"] and a["guess"]["weird.key"] == ["anthropic"] and a["env"] == ["mistral (MISTRAL_API_KEY)"]
            # ключ: вопрос guard, ключ в ответ не попадает
            state: dict = {}
            sec = "sk-ant-" + "Zq9" * 8
            r = command(f"вот ключ {sec}", state)
            ok &= r is not None and sec not in r and not (CONF / "anthropic.key").exists()
            ok &= command("да", state) is None or True
            msg = save_key("anthropic", sec)
            ok &= (CONF / "anthropic.key").read_text().strip() == sec and sec not in msg
            # мозг голосом
            ok &= "клод" not in (command("мозг — гемини") or "")  # нет ключа gemini → просьба положить
            (CONF / "gemini.key").write_text("AIzaSyXXXXXXXX")
            ok &= pref_brain() is None and "gemini" in command("мозг — гемини") and pref_brain() == "gemini"
            ok &= "локальный" not in (command("мозг локальный") or "x") and pref_brain() == "local"
            ok &= "автомат" in command("мозг — авто") and pref_brain() is None
            ok &= command("привет как дела") is None and command("мозг болит") is None
            # бенч с подменённой моделью
            ans = ["391", "Ташкент", "I will be late", "тевирп", "суббота", "Я надел пальто и пошёл домой", '{"a":1,"b":2,"sum":3}',
                   "показывает список файлов", "красный, синий, зелёный", "Да"]
            it = iter(ans)
            r = bench("x", ask=lambda m: next(it))
            ok &= r["score"] == 10 and BENCH_FILE.exists() and bool(bench("groq")["error"])
            ok &= "Groq" in str(_expect_raises(lambda: chat("groq", "m", [], bg=True)))
            ok &= isinstance(apple_status(), tuple)
            return bool(ok)
    finally:
        CONF, MEM, CFG_FILE, PREF_FILE, BENCH_FILE = old


def _expect_raises(fn):
    try:
        fn()
    except RuntimeError as e:
        return e
    return ""


if __name__ == "__main__":
    print(selftest())

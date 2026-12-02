"""Какая облачная модель точнее понимает фразы хозяина (01.12). Только понимание (kind: skill|agent|chat), без действий.

Фразы — первые шаги стенда tools/bench_cases.py; правильный ответ выводится из ожидания.
Groq по умолчанию не гоняем (его дневной лимит — для живого голоса); --groq N — взять N фраз и для Groq.
Запуск: venv/bin/python tools/meaning_models.py [--groq 30]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "core"), str(ROOT / "tools")]
import intents  # noqa: E402
import meaning  # noqa: E402
from bench_cases import C  # noqa: E402

THREADS = 1   # параллельно — бесплатные лимиты (Gemini ~15 в минуту) дают ложные «без ответа»
API = __import__("owner").api_dir()   # config: api_dir
G = "https://api.groq.com/openai/v1/chat/completions"
GEM = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
ANT = "https://api.anthropic.com/v1/chat/completions"
OAI = "https://api.openai.com/v1/chat/completions"
OR = "https://openrouter.ai/api/v1/chat/completions"
MODELS = [
    ("claude-haiku-5-5", (ANT, API / "Anthropic" / "api_key.txt", "claude-haiku-5-5", {"max_tokens": 300})),
    ("claude-sonnet-5-5", (ANT, API / "Anthropic" / "api_key.txt", "claude-sonnet-5-5", {"max_tokens": 300})),
    ("gemini-3.5-flash-lite", (GEM, API / "Gemini" / "api_key.txt", "gemini-3.5-flash-lite", {})),
    ("gemini-3.5-flash", (GEM, API / "Gemini" / "api_key.txt", "gemini-3.5-flash", {})),
    ("gpt-5-mini", (OAI, API / "OpenAI" / "api_key.txt", "gpt-5-mini", {})),
    ("gpt-6-luna", (OAI, API / "OpenAI" / "api_key.txt", "gpt-6-luna", {})),
]
GROQ = [("groq gpt-oss-20b", (G, intents.KEY, "openai/gpt-oss-20b", {"temperature": 0, "max_tokens": 250, "reasoning_effort": "low"})),
        ("groq gpt-oss-120b", (G, intents.KEY, "openai/gpt-oss-120b", {"temperature": 0, "max_tokens": 250, "reasoning_effort": "low"}))]


def want(spec: str) -> set[str]:
    out = set()
    for e in spec.split(" || "):
        e = e.strip()
        if e in ("chat", "noact"):
            out.add("chat")
        elif e == "agent":
            out.add("agent")
        else:   # действие, навык, вопрос «да/нет», ответ навыка
            out.add("skill")
    return out


def items() -> list[tuple[str, set[str]]]:
    seen, out = set(), []
    for c in C:
        if c["fail"]:
            continue
        say, spec = c["steps"][0]
        if say not in seen:
            seen.add(say)
            out.append((say, want(spec)))
    return out


def run(name, prov, data) -> dict:
    sys_ = meaning.SYS + "; ".join(c for c, _ in intents.CATALOG)
    good, secs, bad, fails = 0, [], [], 0

    def one(x):
        say, ok = x
        t0 = time.time()
        d = meaning._one(prov, sys_, f"Фраза: {say}", 12.0)
        p = meaning._parse(d, say)
        if not p and d is None:   # лимит/сбой — одна повторная попытка через 3 с (как живой хедж)
            time.sleep(3)
            t0 = time.time()
            p = meaning._parse(meaning._one(prov, sys_, f"Фраза: {say}", 12.0), say)
        return say, ok, p, time.time() - t0

    with cf.ThreadPoolExecutor(THREADS) as ex:
        for say, ok, p, s in ex.map(one, data):
            if not p:
                fails += 1
                bad.append((say, "—"))
                continue
            secs.append(s)
            if p["kind"] in ok:
                good += 1
            else:
                bad.append((say, p["kind"] + (f" «{p['cmd']}»" if p["cmd"] else "")))
    return {"name": name, "n": len(data), "good": good, "fails": fails, "med": statistics.median(secs) if secs else 0,
            "p90": sorted(secs)[int(len(secs) * 0.9)] if secs else 0, "bad": bad}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--groq", type=int, default=0)
    ap.add_argument("--only")
    a = ap.parse_args()
    data = items()
    todo = [(n, p, data) for n, p in MODELS if not a.only or any(x in n for x in a.only.split(","))]
    if a.groq:
        todo += [(n, p, data[:a.groq]) for n, p in GROQ]
    res = [run(*t) for t in todo]
    lines = [f"# Понимание фраз: облачные модели ({time.strftime('%Y-%m-%d %H:%M')})", "",
             f"Фраз: {len(data)} (из стенда). Точность = kind совпал с правильным (skill/agent/chat).", "",
             "| Модель | Точность | Медиана | 90% | Без ответа |", "|---|---|---|---|---|"]
    for r in sorted(res, key=lambda r: -r["good"] / max(1, r["n"])):
        lines.append(f"| {r['name']} | {r['good']}/{r['n']} ({100 * r['good'] // max(1, r['n'])}%) | {r['med']:.2f} с | "
                     f"{r['p90']:.2f} с | {r['fails']} |")
    for r in res:
        lines += ["", f"## Ошибки {r['name']}", ""] + [f"- «{s}» → {k}" for s, k in r["bad"][:40]]
    out = ROOT / "reports" / f"meaning-models-{time.strftime('%Y-%m-%d')}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:7 + len(res)]))
    print("Отчёт:", out)


if __name__ == "__main__":
    main()

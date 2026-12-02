"""Кодинговые учебные пары для дообучения altron-4b — только открытые лицензии.

Источники (по одному файлу каждого лежит в cache/datasets/):
  bigcode/self-oss-instruct-sc2-exec-filter-50k — ODC-BY (ответы StarCoder2, проверены запуском)
  nvidia/OpenCodeInstruct (кусок 0 из 50)       — CC BY 4.0 (берём только average_test_score ≥ 0.9)
Выходы Claude/GPT/Gemini не берём.

  ~/.local/bin/uv run --no-project --with pyarrow python core/code_data.py extract   # → code-oss-<дата>.jsonl
  venv/bin/python core/code_data.py russian 200 [минут]                              # → code-ru-<дата>.jsonl
"""
from __future__ import annotations

import datetime as dt
import json
import random
import re
import sys
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
TRAIN = ROOT / "memory" / "training"
DS = ROOT / "cache" / "datasets"
SYSTEM = f"Ты Альтрон, личный ИИ {OWN.name('gen')}."
SRC_BIGCODE = "bigcode/self-oss-instruct-sc2-exec-filter-50k (ODC-BY)"
SRC_NVIDIA = "nvidia/OpenCodeInstruct (CC BY 4.0)"
OTHER_LANG = re.compile(r"\b(javascript|typescript|node\.?js|bash|shell script|sh script|swift)\b", re.I)


def row(q: str, a: str, source: str, lang: str = "en") -> dict:
    return {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q.strip()},
                         {"role": "assistant", "content": a.strip()}],
            "score": 9, "day": "code", "source": source, "lang": lang}


def extract(n_each: int = 800) -> None:
    import pyarrow.parquet as pq
    rnd = random.Random(11)
    rows: list[dict] = []
    t = pq.read_table(DS / "bigcode" / "train.parquet", columns=["instruction", "response"]).to_pylist()
    good = [r for r in t if 80 < len(r["instruction"]) < 1500 and 200 < len(r["response"]) < 3500
            and "```" in r["response"]]
    rnd.shuffle(good)
    rows += [row(r["instruction"], r["response"], SRC_BIGCODE) for r in good[:n_each]]
    t = pq.read_table(DS / "nvidia" / "train-00000.parquet",
                      columns=["input", "output", "average_test_score"]).to_pylist()
    good = [r for r in t if float(r["average_test_score"] or 0) >= 0.9 and 80 < len(r["input"]) < 1500
            and 100 < len(r["output"]) < 3500]
    other = [r for r in good if OTHER_LANG.search(r["input"])]  # JS / bash / Swift — все, что есть
    rnd.shuffle(good)
    pick = other[:200] + [r for r in good if r not in other][: n_each - min(200, len(other))]
    rows += [row(r["input"], r["output"], SRC_NVIDIA) for r in pick]
    f = TRAIN / f"code-oss-{dt.date.today()}.jsonl"
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{f.name}: {len(rows)} пар (bigcode {min(n_each, len(rows))}, nvidia {len(pick)}, "
          f"из них JS/bash/Swift {min(200, len(other))})")


def russian(n: int = 200) -> None:
    """Часть пар — по-русски: вопрос переведён, пояснение по-русски, код тот же.
    Перевод — только открытые модели (open_brain "data"); Groq не используется. 3-й аргумент — лимит минут."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import open_brain as B
    deadline = time.time() + float(sys.argv[3]) * 60 if len(sys.argv) > 3 else time.time() + 10 ** 9
    src = sorted(TRAIN.glob("code-oss-*.jsonl"))[-1]
    base = [json.loads(l) for l in src.read_text(encoding="utf-8").splitlines() if l.strip()]
    random.Random(5).shuffle(base)
    f = TRAIN / f"code-ru-{dt.date.today()}.jsonl"
    done = 0
    for r in base:
        if done >= n:
            break
        q, a = r["messages"][1]["content"], r["messages"][2]["content"]
        code = re.findall(r"```[\w+-]*\n.*?```", a, re.S)
        if not code or len(code[0]) > 2500:
            continue
        prompt = ("Переведи задачу на русский так, как её сказал бы человек своему ИИ-помощнику (коротко, без "
                  "шаблонов «Implement…»). Затем напиши ответ по-русски: 1–2 предложения, что делает решение, "
                  "сам код (тот же, комментарии можно перевести), 1–3 пункта «как это работает».\n"
                  'Верни ТОЛЬКО JSON: {"q": "...", "a": "..."}\n\n'
                  f"ЗАДАЧА:\n{q[:1500]}\n\nКОД:\n{code[0]}")
        try:  # только открытые модели (FreeLLMAPI qwen/gpt-oss/llama/mistral, ночью Ollama); Groq не трогаем
            raw, teacher = B.chat("data", [{"role": "user", "content": prompt}], max_tokens=2600,
                                  temperature=0.2, timeout=240)
        except B.Busy as e:
            if time.time() > deadline:
                break
            time.sleep(min(e.wait, 300))
            continue
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            it = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            it = {}
        if len(it.get("q", "")) > 15 and "```" in it.get("a", ""):
            out = row(it["q"], it["a"], r["source"] + f" + перевод {teacher}", "ru")
            with f.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(out, ensure_ascii=False) + "\n")
            done += 1
        if time.time() > deadline:
            print("  время вышло", flush=True)
            break
        if done and done % 20 == 0:
            print(f"  по-русски: {done}/{n}", flush=True)
    print(f"{f.name}: {done} пар по-русски")


if __name__ == "__main__":
    if sys.argv[1:2] == ["extract"]:
        extract()
    elif sys.argv[1:2] == ["russian"]:
        russian(int(sys.argv[2]) if len(sys.argv) > 2 else 200)
    else:
        print(__doc__)

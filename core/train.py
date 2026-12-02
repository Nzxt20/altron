"""Дообучение своей модели Альтрона (LoRA на MLX, прямо на Mac).

Берёт хорошие примеры из memory/training/*.jsonl (их собирает ночной «сон»),
учит адаптер к models/qwen3-4b-mlx и кладёт результат в models/altron-lora.

Запуск:  venv/bin/python core/train.py          (нужно 300+ примеров)
         venv/bin/python core/train.py --force  (учить на том, что есть)
Проверка: venv/bin/python -m mlx_lm generate --model models/qwen3-4b-mlx \
            --adapter-path models/altron-lora --prompt "Кто ты?"
"""
from __future__ import annotations

import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "models" / "qwen3-4b-mlx"
OUT = ROOT / "models" / "altron-lora"
DATA = ROOT / "cache" / "train-data"
MIN = 300

rows = []
for p in sorted((ROOT / "memory" / "training").glob("*.jsonl")):
    if p.name.startswith("._"):
        continue
    rows += [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
print(f"примеров: {len(rows)}")
if len(rows) < MIN and "--force" not in sys.argv:
    sys.exit(f"Мало примеров (нужно {MIN}+). Пусть Альтрон ещё поговорит с хозяином.")
if not BASE.exists():
    sys.exit("Нет базовой модели models/qwen3-4b-mlx.")
random.seed(42)
random.shuffle(rows)
cut = max(1, len(rows) // 10)
DATA.mkdir(parents=True, exist_ok=True)
for name, part in (("valid", rows[:cut]), ("train", rows[cut:] or rows[:cut])):
    (DATA / f"{name}.jsonl").write_text(
        "".join(json.dumps({"messages": r["messages"]}, ensure_ascii=False) + "\n" for r in part), encoding="utf-8")
iters = min(1000, max(100, len(rows) * 3))
subprocess.run([sys.executable, "-m", "mlx_lm", "lora", "--model", str(BASE), "--train", "--data", str(DATA),
                "--adapter-path", str(OUT), "--iters", str(iters), "--batch-size", "1",
                "--num-layers", "8", "--grad-checkpoint", "--mask-prompt"], check=True)
print(f"Готово: адаптер в {OUT}")

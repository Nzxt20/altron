"""60 трудных вопросов голосом (21.12.2026): рассуждение, счёт, код, ловушки, длинный контекст.

Тот же путь, что живой голос и экзамен: altron.handle в песочнице → голосовой мозг voice_brain.messages → stream.
Каждый вопрос — с чистой историей. Проверка — регулярки ok/bad из memory/training/hard60.json, без судьи-модели.
Платные запросы: ~60 за прогон — гонять только «до» и «после».

  venv/bin/python tools/hard60.py --tag до
  venv/bin/python tools/hard60.py --only r01,a02          отдельные вопросы (в историю — с пометкой partial)
История: memory/training/hard60_history.jsonl, ответы последнего прогона — cache/hard60_last.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exam  # noqa: E402 — песочница, чистое состояние, голосовой шаг (тот же путь, что экзамен)

ROOT = exam.ROOT
TASKS = ROOT / "memory" / "training" / "hard60.json"
HISTORY = ROOT / "memory" / "training" / "hard60_history.jsonl"


def grade(reply: str, t: dict) -> bool:
    r = reply.replace("\u00a0", " ")
    return bool(re.search(t["ok"], r, re.I)) and not (t.get("bad") and re.search(t["bad"], r, re.I | re.M))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
    if a.only:
        keep = set(a.only.split(","))
        tasks = [t for t in tasks if t["id"] in keep]
    run = exam.Runner()
    rows, t_all = [], time.time()
    import voice_brain as VB
    try:
        _loop(run, tasks, rows, VB)
    finally:
        run.S.restore()   # песочница: вернуть настоящие файлы Мака
    by: dict = {}
    _report(a, rows, t_all, by)


def _loop(run, tasks, rows, VB) -> None:
    for t in tasks:
        run._fresh()
        VB.LAST.update(provider="", model="")
        reply, first = run.voice_step(t["q"])
        ok = grade(reply, t)
        rows.append({"id": t["id"], "sec": t["sec"], "ok": ok, "first": first, "model": VB.LAST.get("model", ""),
                     "reply": reply[:400]})
        print(f"{'+' if ok else '-'} {t['id']} {first:5.2f}с {VB.LAST.get('model', '')[:22]:22} {reply[:110]!r}", flush=True)


def _report(a, rows, t_all, by) -> None:
    for r in rows:
        by.setdefault(r["sec"], []).append(r["ok"])
    fs = sorted(r["first"] for r in rows) or [0]
    res = {"at": dt.datetime.now().isoformat(timespec="seconds"), "tag": a.tag, "partial": bool(a.only),
           "score": sum(r["ok"] for r in rows), "of": len(rows),
           "sections": {k: f"{sum(v)}/{len(v)}" for k, v in by.items()},
           "first_med": round(statistics.median(fs), 2), "first_p90": fs[min(len(fs) - 1, int(len(fs) * 0.9))],
           "first_max": fs[-1], "paid": exam.PAID[0], "secs": round(time.time() - t_all),
           "models": {m: sum(r["model"] == m for r in rows) for m in {r["model"] for r in rows}}}
    print(json.dumps(res, ensure_ascii=False))
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(res, ensure_ascii=False) + "\n")
    (ROOT / "cache" / "hard60_last.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

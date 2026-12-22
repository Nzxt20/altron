"""22.12 Ночной урок своего мозга по журналу memory/learn/ (core/learn_journal.py) — у каждого пользователя из коробки.

Каждую ночь (зовёт core/supervisor.py с 23:05, после слуха asr_train — общий замок cache/gpu_night.lock):
  1. новые уроки с прошлого прохода: принятые ответы своего мозга, исправления хозяина, маршрут «сам/облако».
     Меньше MIN — только замер (сколько накопилось), видеоядро не трогаем;
  2. небольшой проход LoRA поверх слоя живой версии (+ повтор ОТКРЫТЫХ данных, чтобы не забыть старое);
  3. проверка: «дома» (Мак разработчика) — общий стенд 232 + логика 114 с судьёй; у пользователя —
     логика с автопроверкой (49 задач, без судьи) + потери на открытой проверочной выборке;
  4. новая версия включается, только если не хуже живой (допуск 1 %) — иначе остаётся прежняя;
  5. хранятся 3 последние версии <мозг>-lГГГГММДД (старшие удаляются; исходные теги не трогаем).
Какой мозг учим: altron-14b, если памяти ≥ 32 ГБ и есть его MLX-веса; иначе altron-4b (Мак 16 ГБ).
Нет MLX-весов (models/<мозг>-mlx) — пишем журнал и считаем уроки, учить нечем.
«Забудь последний урок» (learn_journal.forget_last) откатывает на прошлую версию.
Публичная модель на Hugging Face эти данные не видит никогда.

  venv/bin/python tools/learn_night.py stats        — сколько уроков, какой мозг будет учиться
  venv/bin/python tools/learn_night.py night 07:00  — ночной проход
  venv/bin/python tools/learn_night.py pack         — собрать открытый набор повтора assets/learn/ (для установки)
"""
from __future__ import annotations

import contextlib
import datetime as dt
import math
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "core"), str(ROOT / "tools")]
import learn_journal as LJ  # noqa: E402

W = ROOT / "cache" / "own-brain"
OUT = W / "learn"
LOG = OUT / "night.log"
PACK = ROOT / "assets" / "learn"          # открытый набор повтора и проверки (идёт в установку)
LOCK = ROOT / "cache" / "gpu_night.lock"
URL = os.environ.get("LEARN_URL", "http://127.0.0.1:11434")
MIN = int(os.environ.get("LEARN_MIN", "20"))   # меньше уроков — только замер
TOL = 0.99                                      # «не хуже»: допуск 1 % на шум
KEEP = 3
KEYS = ["self_attn.q_proj", "self_attn.k_proj", "self_attn.v_proj", "self_attn.o_proj", "mlp.down_proj"]


def log(s: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    line = f"{time.strftime('%m-%d %H:%M:%S')} {s}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


# ---------- где что лежит ----------

def ollama_bin() -> str:
    for p in ("~/.ollama/bin/ollama", shutil.which("ollama") or "",
              "/opt/homebrew/bin/ollama", "/usr/local/bin/ollama", "/Applications/Ollama.app/Contents/Resources/ollama"):
        if p and Path(p).exists():
            return p
    return "ollama"


def _ol(*a: str, host: str = "") -> int:
    env = {**os.environ, **({"OLLAMA_HOST": host} if host else {})}
    return subprocess.run([ollama_bin(), *a], env=env, capture_output=True, text=True, timeout=3600).returncode


def ram_gb() -> int:
    try:
        return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) >> 30
    except ValueError:
        return 16


def have_models() -> set[str]:
    import httpx
    try:
        return {m["name"].split(":")[0] for m in httpx.get(URL + "/api/tags", timeout=10).json().get("models", [])}
    except Exception:  # noqa: BLE001
        return set()


def profile() -> dict | None:
    """Какой мозг учим и как проверяем. None — учить нечем (нет своего мозга или его MLX-весов)."""
    home14 = ROOT / "models" / "altron-14b-base-mlx-q8"
    if home14.exists() and (W / "data2" / "train.jsonl").exists() and Path("~/.ollama").exists():
        return {"name": "altron-14b", "mode": "home", "base": str(home14), "rank": 32, "scale": 2.0,
                "batch": 2, "seq": 768, "url": "http://127.0.0.1:11436"}
    have = have_models()
    for name, need in (("altron-14b", 32), ("altron-4b", 0)):
        bases = [ROOT / "models" / f"{name}-mlx", ROOT / "models" / f"{name}-v3-q8"]
        base = next((b for b in bases if (b / "config.json").exists()), None)
        if name in have and ram_gb() >= need and base:
            small = name == "altron-4b"
            return {"name": name, "mode": "user", "base": str(base), "rank": 16 if small else 32, "scale": 2.0,
                    "batch": 1 if small else 2, "seq": 512 if small else 768, "url": URL}
    return None


# ---------- набор повтора: только открытые данные ----------

def pack() -> int:
    """assets/learn/{replay,valid}.jsonl из открытых наборов второго круга (GSM8K MIT, BIG-bench Apache-2.0,
    Tatoeba CC-BY 2.0 FR; решения — открытая qwen3:14b, Apache-2.0). Без личного, без ответов облака."""
    import own_brain_r2 as R2
    rnd = random.Random(5)
    rows = []
    for line in (R2.OPEN / "solved.jsonl").read_text(encoding="utf-8").split("\n"):
        if not line.strip():
            continue
        r = json.loads(line)
        if R2.near_bench(r["q"]):
            continue
        rows.append({"messages": [{"role": "user", "content": r["q"]}, {"role": "assistant", "content": r["a"]}],
                     "src": r["id"].split("-")[0]})
    tat = [json.loads(l) for l in (R2.OPEN / "tatoeba.jsonl").read_text(encoding="utf-8").split("\n") if l.strip()]
    for t in rnd.sample(tat, min(80, len(tat))):
        a, b = (t["uz"], t["ru"]) if rnd.random() < 0.5 else (t["ru"], t["uz"])
        to = "русский" if a == t["uz"] else "узбекский (латиница)"
        rows.append({"messages": [{"role": "user", "content": f"Переведи на {to}: {a}"},
                                  {"role": "assistant", "content": b}], "src": "tatoeba"})
    rnd.shuffle(rows)
    PACK.mkdir(parents=True, exist_ok=True)
    val, rep = rows[:40], rows[40:440]
    for name, part in (("replay", rep), ("valid", val)):
        (PACK / f"{name}.jsonl").write_text("\n".join(json.dumps({"messages": r["messages"]}, ensure_ascii=False)
                                                      for r in part) + "\n", encoding="utf-8")
    (PACK / "LICENSES.md").write_text(
        "# Открытый набор повтора для ночного урока (tools/learn_night.py)\n\n"
        "Нужен, чтобы мозг, учась на запросах хозяина, не забывал общее умение.\n\n"
        "- GSM8K — MIT (github.com/openai/grade-school-math)\n- BIG-bench — Apache-2.0 (github.com/google/BIG-bench)\n"
        "- Tatoeba — CC-BY 2.0 FR (tatoeba.org)\n- переводы условий и решения — открытая Qwen3-14B (Apache-2.0)\n\n"
        "Личных данных и ответов облачных моделей (Claude, GPT, Gemini, Grok) здесь нет.\n", encoding="utf-8")
    log(f"набор повтора: {len(rep)} + проверка {len(val)} → {PACK}")
    return len(rep)


# ---------- проверки ----------

def quick(model: str, url: str) -> int:
    """Логика с автопроверкой: 49 задач (числа и шаблоны) — без судьи, на любом Маке."""
    from concurrent.futures import ThreadPoolExecutor
    import logic_bench as LB
    items = [q for q in LB.Q if q[3] in ("n", "r")]
    with ThreadPoolExecutor(2) as ex:
        ans = list(ex.map(lambda it: LB.ask(model, it[1], url), items))
    return int(sum(LB.score(it, a) or 0 for it, a in zip(items, ans)))


def full(tag: str) -> tuple[int, int]:
    """Дома: общий стенд (232) и логика (114) с судьёй qwen3:14b на :11436."""
    subprocess.run([sys.executable, "-u", "tools/own_brain.py", "bench", tag], cwd=ROOT)
    bj = json.loads((W / "bench.json").read_text(encoding="utf-8"))
    import logic_bench as LB
    LB.run([tag])
    lg = json.loads(LB.KEEP.read_text(encoding="utf-8"))
    return sum(r["s"] or 0 for r in bj[tag]["rows"]), sum(r["s"] or 0 for r in lg[tag])


def val_losses(log_path: Path) -> list[float]:
    txt = re.sub(r"\x1b\[[0-9;]*m", "", log_path.read_text(errors="ignore")) if log_path.exists() else ""
    old = re.findall(r"Iter \d+: Val loss ([\d.]+)", txt)                       # mlx_lm ≤0.2x
    new = re.findall(r"^\s*\d+\s+val\s+([\d.]+|nan|inf)\b", txt, re.M | re.I)   # mlx_lm 0.3x: «    1    val 1.102»
    return [float(v) for v in (old or new)]


# ---------- версии ----------

def _save(vs: list[dict]) -> None:
    LJ.save_versions(vs)


def first_version(p: dict) -> dict:
    """Нулевая версия — то, что сейчас живёт под именем мозга."""
    adapter = ""
    if p["mode"] == "home":
        res = json.loads((W / "r2-result.json").read_text(encoding="utf-8")) if (W / "r2-result.json").exists() else {}
        half = ROOT / "models" / "altron-14b-lora-r2h" / "0000100_adapters.safetensors"
        if res.get("switched") and half.exists():      # 22.12: живёт r2h = точка 100 вполсилы (lora_b × 0.5)
            adapter = str(half)
        elif res.get("switched"):
            m = re.findall(r"лучшая точка (\d{7})_adapters", (W / "night-r2.log").read_text(encoding="utf-8", errors="ignore"))
            adapter = str(ROOT / "models" / "altron-14b-lora-r2" / f"{m[-1]}_adapters.safetensors")
        else:
            adapter = str(W / "lora-250" / "0000250_adapters.safetensors")
    tag = f"{p['name']}-l0"
    _ol("cp", p["name"], tag, host=p["url"].split("//")[1])
    return {"name": p["name"], "tag": tag, "date": time.strftime("%Y-%m-%d"), "live": True, "promoted": True,
            "adapter": adapter, "host": p["url"].split("//")[1], "ids": [], "t": int(time.time())}


def prune(vs: list[dict], host: str) -> list[dict]:
    """Оставить KEEP последних версий; живая и её прежняя (цель отката) — всегда. Вместе с тегом стираем набор попытки."""
    keep = {v["tag"] for v in vs if v.get("live")} | {v.get("prev") for v in vs if v.get("live")}
    while len(vs) > KEEP:
        old = next((v for v in vs if v["tag"] not in keep), None)
        if not old:
            break
        vs.remove(old)
        if re.search(r"-l\d{8,12}$", old["tag"]):
            _ol("rm", old["tag"], host=host)
            if old.get("dir") and Path(old["dir"]).is_dir() and Path(old["dir"]).parent == OUT:
                shutil.rmtree(old["dir"], ignore_errors=True)
            log(f"старая версия {old['tag']} удалена (храню {KEEP})")
    return vs


def build(p: dict, used: set[str]) -> tuple[Path, list[str], int]:
    ans, route = LJ.lessons()
    ans = [r for r in ans if r["id"] not in used]
    route = [r for r in route if r["id"] not in used]
    ids = sorted({r["id"] for r in ans + route})
    d = OUT / time.strftime("%Y%m%d-%H%M%S")            # своя папка у каждой попытки (#44)
    d.mkdir(parents=True, exist_ok=False)
    os.chmod(d, 0o700)
    rnd = random.Random(7)
    src = (W / "data2") if p["mode"] == "home" else PACK
    old = [l for l in (src / ("train.jsonl" if p["mode"] == "home" else "replay.jsonl")).read_text(encoding="utf-8").split("\n")
           if l.strip()]
    replay = rnd.sample(old, min(len(old), max(80, 2 * len(ans))))   # повтор открытого: не забыть старое
    rows = [json.dumps({"id": r["id"], "messages": r["messages"]}, ensure_ascii=False) for r in ans + route] + replay
    rnd.shuffle(rows)
    (d / "train.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    val = [l for l in (src / "valid.jsonl").read_text(encoding="utf-8").split("\n") if l.strip()][:40]
    (d / "valid.jsonl").write_text("\n".join(val) + "\n", encoding="utf-8")
    for f in d.glob("*.jsonl"):
        os.chmod(f, 0o600)
    return d, ids, len(ans)


def wait_power(pids: list[int] | None = None, until: float = 0) -> None:
    """Учимся только на зарядке; батарея < 25 % — пауза (SIGSTOP), продолжаем с 40 %."""
    import signal
    paused = False
    while True:
        b = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
        ac = "AC Power" in b
        m = re.search(r"(\d+)%", b)
        pct = int(m.group(1)) if m else 100
        if ac and (pct >= 40 or (not paused and pct >= 25)):
            if paused and pids:
                for x in pids:
                    try:
                        os.kill(x, signal.SIGCONT)
                    except OSError:
                        pass
                log(f"питание есть, батарея {pct}% — продолжаю")
            return
        if until and time.time() > until:
            return
        if not paused:
            if pids:
                for x in pids:
                    try:
                        os.kill(x, signal.SIGSTOP)
                    except OSError:
                        pass
            log(f"{'нет зарядки' if not ac else f'батарея {pct}%'} — жду")
            paused = True
        time.sleep(120)


def gpu_lock(take: bool, until: float = 0) -> bool:
    """Общий замок GPU: атомарное создание (O_EXCL); пустой/битый/мёртвый замок — ничей. False — не дождались до until."""
    if not take:
        if LOCK.exists() and LOCK.read_text().split()[:1] == [str(os.getpid())]:
            LOCK.unlink()
        return True
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            os.write(fd, f"{os.getpid()} learn_night {time.strftime('%H:%M')}\n".encode())
            os.close(fd)
            return True
        except FileExistsError:
            pass
        try:
            pid = int((LOCK.read_text().split() or ["0"])[0])
            alive = pid > 1 and (os.kill(pid, 0) is None)
        except (OSError, ValueError):
            alive = False
        if not alive:
            with contextlib.suppress(OSError):
                LOCK.unlink()
            continue
        if until and time.time() > until:
            return False
        log(f"GPU занят: {LOCK.read_text().strip()} — жду")
        time.sleep(120)


def free_memory(url: str) -> None:
    """Выгрузить модели из Ollama на время обучения (на 16 ГБ иначе не хватит)."""
    import httpx
    try:
        for m in httpx.get(url + "/api/ps", timeout=10).json().get("models", []):
            httpx.post(url + "/api/generate", timeout=60, json={"model": m["name"], "keep_alive": 0})
    except Exception:  # noqa: BLE001
        pass


def train(p: dict, d: Path, start: str, n: int, until: float) -> Path | None:
    lora = d / "lora"
    lora.mkdir(exist_ok=True)
    iters = max(40, min(150, n // 2))
    cfg = d / "lora.yaml"
    cfg.write_text(
        "lora_parameters:\n  rank: %d\n  scale: %.1f\n  dropout: 0.05\n  keys: %s\n"
        "lr_schedule:\n  name: cosine_decay\n  warmup: 10\n  warmup_init: 1e-6\n  arguments: [2e-5, %d, 2e-6]\n"
        % (p["rank"], p["scale"], json.dumps(KEYS), iters), encoding="utf-8")
    cmd = ["nice", "-n", "10", sys.executable, "-m", "mlx_lm", "lora", "-c", str(cfg), "--model", p["base"],
           "--train", "--data", str(d), "--adapter-path", str(lora),
           "--iters", str(iters), "--batch-size", str(p["batch"]), "--learning-rate", "2e-5", "--num-layers", "-1",
           "--mask-prompt", "--grad-checkpoint", "--steps-per-eval", str(iters), "--steps-per-report", "20",
           "--save-every", str(iters), "--val-batches", "20", "--max-seq-length", str(p["seq"]), "--seed", "11"]
    if start:
        cmd[cmd.index("--iters"):cmd.index("--iters")] = ["--resume-adapter-file", start]
    log(f"урок {p['name']}: {iters} шагов, LR 2e-5, строк {n}")
    with (d / "train.log").open("w") as fh:
        pr = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=ROOT)
        while pr.poll() is None:
            if time.time() > until:                       # срок — останавливаем, ничего не включаем (#43)
                log("срок — останавливаю урок")
                kids = subprocess.run(["pgrep", "-P", str(pr.pid)], capture_output=True, text=True).stdout.split()
                for x in [pr.pid] + [int(k) for k in kids]:
                    with contextlib.suppress(OSError):
                        os.kill(x, 18)                    # SIGCONT, если стоял на паузе
                pr.terminate()
                pr.wait(120)
                return None
            kids = subprocess.run(["pgrep", "-P", str(pr.pid)], capture_output=True, text=True).stdout.split()
            wait_power([pr.pid] + [int(k) for k in kids], until)
            time.sleep(30)
    ck = sorted(lora.glob("0*_adapters.safetensors"))
    if pr.returncode or not ck:
        log(f"обучение не удалось (код {pr.returncode}) — ничего не меняю, см. {d / 'train.log'}")
        return None
    return ck[-1]


def export(p: dict, best: Path, tag: str) -> bool:
    if p["mode"] == "home":   # 14b дома: вклеить слой в GGUF базы (tools/own_brain.py export)
        r = subprocess.run([sys.executable, "-u", "tools/own_brain.py", "export", str(int(best.name[:7])), tag],
                           cwd=ROOT, env={**os.environ, "OB_LORA": str(best.parent)})
        return r.returncode == 0
    fused = best.parent.parent / "fused"   # у пользователя: слить слой в MLX-веса → Ollama (q8_0)
    shutil.copy(best, best.parent / "adapters.safetensors")
    r = subprocess.run([sys.executable, "-m", "mlx_lm", "fuse", "--model", p["base"], "--adapter-path", str(best.parent),
                        "--save-path", str(fused), "--dequantize"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        log("слияние не удалось: " + r.stderr[-300:])
        return False
    tpl = Path(p["base"]) / "chat_template.jinja"
    if tpl.exists() and not (fused / "chat_template.jinja").exists():
        shutil.copy(tpl, fused / "chat_template.jinja")
    (fused / "Modelfile").write_text(f"FROM {fused}\nPARAMETER temperature 0.5\n", encoding="utf-8")
    rc = 1
    for qz in ("q8_0", "int8", ""):   # Ollama ≥0.40 для safetensors: int8 вместо q8_0; в крайнем случае без сжатия
        rc = _ol("create", tag, "-f", str(fused / "Modelfile"), *(["--quantize", qz] if qz else []),
                 host=p["url"].split("//")[1])
        if rc == 0:
            break
    shutil.rmtree(fused, ignore_errors=True)   # полные веса больше не нужны — модель уже в Ollama
    return rc == 0


def scores(p: dict, tag: str) -> dict:
    if p["mode"] == "home":
        g, lo = full(tag)
        return {"general": g, "logic": lo}
    return {"logic_auto": quick(tag, p["url"])}


def night(deadline: str = "07:00") -> dict:
    st = LJ.stats()
    p = profile()
    log(f"журнал: {st}; мозг: {(p or {}).get('name', 'нечем учить')} ({(p or {}).get('mode', '-')})")
    if not LJ.on():
        log("учёба выключена хозяином (или файл настройки повреждён) — пропуск")
        return {"skip": "off"}
    if not p:
        log("нет своего мозга с MLX-весами — уроки копятся в журнале, учить нечем")
        return {"skip": "no_brain", **st}
    mine = lambda vs: [v for v in vs if v.get("name", "altron-14b") == p["name"]]   # noqa: E731
    used = {i for v in mine(LJ.versions()) if v.get("promoted") for i in v.get("ids", [])}   # #42: только принятые попытки
    ans, _ = LJ.lessons()
    fresh = [r for r in ans if r["id"] not in used]
    if len(fresh) < MIN:
        log(f"новых уроков ответа {len(fresh)} < {MIN} — только замер, видеоядро не трогаю")
        return {"skip": "few", "fresh": len(fresh), **st}
    now = dt.datetime.now()
    hh, mm = map(int, deadline.split(":"))
    left = (hh * 60 + mm - (now.hour * 60 + now.minute)) % 1440
    until = time.time() + left * 60
    wait_power(None, until)
    if not gpu_lock(True, until - 120 * 60):
        log("GPU так и не освободился — перенос на следующую ночь")
        return {"skip": "busy"}
    host = p["url"].split("//")[1]
    R2 = None
    try:
        if until - time.time() < 120 * 60:
            log(f"до {deadline} меньше 2 ч — не успею, перенос на следующую ночь")
            return {"skip": "late"}
        if p["mode"] == "home":
            import own_brain_r2 as R2
            R2.mine_server(True)
        with LJ.lock():
            vs_all = LJ.versions()
            if not mine(vs_all):
                vs_all.append(first_version(p))
                _save(vs_all)
        vs = mine(LJ.versions())
        live = next(v for v in reversed(vs) if v.get("live"))
        if not any(k in live for k in ("logic", "logic_auto")):
            live.update(scores(p, live["tag"]))
            with LJ.lock():
                va = LJ.versions()
                for v in va:
                    if v["tag"] == live["tag"]:
                        v.update({k: live[k] for k in ("general", "logic", "logic_auto") if k in live})
                _save(va)
        if not LJ.on():
            return {"skip": "off"}
        d, ids, n_ans = build(p, used)
        if R2:
            R2.mine_server(False)
        free_memory(p["url"])
        best = train(p, d, live.get("adapter", ""), sum(1 for _ in (d / "train.jsonl").open(encoding="utf-8")), until)
        if not best:
            return {"skip": "train"}
        vl = val_losses(d / "train.log")
        if len(vl) < 2 or not all(math.isfinite(x) for x in vl):
            log(f"нет честных потерь на проверке ({vl}) — не включаю")
            return {"skip": "val"}
        tag = f"{p['name']}-l" + d.name.replace("-", "")[:12]
        if R2:
            R2.mine_server(True)
        if not export(p, best, tag):
            return {"skip": "export"}
        sc = scores(p, tag)
        ok = all(sc[k] >= (live.get(k) or 0) * TOL for k in sc) and vl[-1] <= vl[0] * 1.02
        res = {"brain": p["name"], "was": {k: live.get(k) for k in sc}, "now": sc, "val_loss": [vl[0], vl[-1]],
               "lessons": n_ans, "switched": False}
        with LJ.lock():                                    # #41: всё перечитать под замком перед включением
            va = LJ.versions()
            cur = next((v for v in reversed(va) if v.get("live") and v.get("name", "altron-14b") == p["name"]), None)
            try:
                gone = set(LJ._read_json(LJ.FORGOT, []))
            except LJ.Broken:
                gone = set(ids)
            stale = not cur or cur["tag"] != live["tag"] or bool(gone & set(ids)) or not LJ.on()
            if stale:
                log("пока учился, хозяин откатил/забыл/выключил — новую версию не включаю")
                ok = False
            new = {"name": p["name"], "tag": tag, "date": time.strftime("%Y-%m-%d"), "live": False, "promoted": False,
                   "prev": live["tag"], "host": host, "adapter": str(best), "dir": str(d), "ids": ids,
                   "t": int(time.time()), "answers": n_ans, "val_loss": [vl[0], vl[-1]], **sc}
            if ok:
                want = LJ._digest(host, tag)
                if _ol("cp", tag, p["name"], host=host) == 0 and (not want or LJ._digest(host, p["name"]) == want):
                    new["live"] = new["promoted"] = True
                    cur["live"] = False
                    res["switched"] = True
                else:
                    log("не удалось включить новую версию — осталась прежняя")
            va.append(new)
            others = [v for v in va if v.get("name", "altron-14b") != p["name"]]
            _save(others + prune(mine(va), host))
        (OUT / "last.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"ИТОГ урока: {res}")
        return res
    finally:
        if R2:
            R2.mine_server(False)
        gpu_lock(False)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["night"]:
        night(a[1] if len(a) > 1 else "07:00")
    elif a[:1] == ["pack"]:
        pack()
    else:
        print(json.dumps({**LJ.stats(), "brain": profile()}, ensure_ascii=False, indent=1))

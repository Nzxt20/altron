"""Свой мозг Альтрона: altron-14b (21.12.2026).

База — открытая Qwen3-14B (Apache-2.0), та же копия, что лежит в Ollama как qwen3:14b.
Интернет не нужен: веса берём из файла Ollama, учим свой слой (LoRA) в MLX и вклеиваем его обратно
в тот же файл. Слои, которые обучение не трогало, остаются бит-в-бит; изменённые пишутся в Q8_0
(без второго сжатия, поэтому качество базы не падает).

  venv/bin/python tools/own_brain.py base     файл Ollama → models/altron-14b-base-mlx (fp16)
  venv/bin/python tools/own_brain.py train N  LoRA → models/altron-14b-lora   (набор: tools/own_brain_data.py)
  venv/bin/python tools/own_brain.py export [шаг]   → models/altron-14b/altron-14b.gguf + ollama create altron-14b
  venv/bin/python tools/own_brain.py ident [модель] перефразировки «кто ты / сколько параметров / чей ты»
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
import os as _os
OLLAMA = Path("~/.ollama")
NAME = "altron-14b"
BASE_TAG = _os.environ.get("OB_BASE_TAG", "qwen3:14b")   # 22.12: q8-база для публичного Q8 — qwen3:14b-q8_0
MLX_BASE = Path(_os.environ.get("OB_MLX_BASE", ROOT / "models" / "altron-14b-base-mlx"))
MLX_Q8 = Path(_os.environ.get("OB_MLX_Q8", ROOT / "models" / "altron-14b-base-mlx-q8"))
LORA = Path(_os.environ.get("OB_LORA", ROOT / "models" / "altron-14b-lora"))
OUT = ROOT / "models" / NAME
DATA = ROOT / "cache" / "own-brain" / "data"
TOK_FROM = ROOT / "models" / "qwen3-4b-mlx"          # у Qwen3 4B и 8B один и тот же словарь (сверено)
CFG_FROM = ROOT / "models" / "qwen3-14b-base" / "config.json"
KEYS = ["self_attn.q_proj", "self_attn.k_proj", "self_attn.v_proj", "self_attn.o_proj", "mlp.down_proj"]
RANK, SCALE = 32, 2.0
PARAMS = "14,8 млрд"

G2H = {"attn_q": "self_attn.q_proj", "attn_k": "self_attn.k_proj", "attn_v": "self_attn.v_proj",
       "attn_output": "self_attn.o_proj", "attn_q_norm": "self_attn.q_norm", "attn_k_norm": "self_attn.k_norm",
       "attn_norm": "input_layernorm", "ffn_norm": "post_attention_layernorm", "ffn_gate": "mlp.gate_proj",
       "ffn_up": "mlp.up_proj", "ffn_down": "mlp.down_proj"}
H2G = {v: k for k, v in G2H.items()}
TOP = {"token_embd.weight": "model.embed_tokens.weight", "output_norm.weight": "model.norm.weight",
       "output.weight": "lm_head.weight"}


def out(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def base_blob() -> Path:
    man = OLLAMA / "models" / "manifests" / "registry.ollama.ai" / "library" / "qwen3" / BASE_TAG.split(":")[1]
    for layer in json.loads(man.read_text())["layers"]:
        if layer["mediaType"].endswith("image.model"):
            return OLLAMA / "models" / "blobs" / layer["digest"].replace(":", "-")
    raise SystemExit("не нашёл файл базы в Ollama")


def hf_name(g: str) -> str:
    if g in TOP:
        return TOP[g]
    m = re.match(r"blk\.(\d+)\.(\w+)\.weight$", g)
    return f"model.layers.{m.group(1)}.{G2H[m.group(2)]}.weight"


def tensor_np(t) -> np.ndarray:
    from gguf import quants
    shape = tuple(int(x) for x in reversed(t.shape))
    return quants.dequantize(t.data, t.tensor_type).reshape(shape)


def base() -> None:
    """Файл Ollama → папка MLX fp16 (ровно те веса, на которых потом работает модель)."""
    from gguf import GGUFReader
    from safetensors.numpy import save_file
    r = GGUFReader(str(base_blob()))
    MLX_BASE.mkdir(parents=True, exist_ok=True)
    part, size, n, total = {}, 0, 0, 0
    for t in r.tensors:
        a = tensor_np(t).astype(np.float16)
        part[hf_name(t.name)] = a
        size += a.nbytes
        total += a.size
        if size > 4 * 2**30:
            n += 1
            save_file(part, str(MLX_BASE / f"model-{n:05d}.safetensors"), metadata={"format": "mlx"})
            out(f"  часть {n}: {size / 2**30:.1f} ГБ")
            part, size = {}, 0
    if part:
        n += 1
        save_file(part, str(MLX_BASE / f"model-{n:05d}.safetensors"), metadata={"format": "mlx"})
    shutil.copy(CFG_FROM, MLX_BASE / "config.json")
    for f in ("tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "added_tokens.json",
              "special_tokens_map.json", "chat_template.jinja"):
        if (TOK_FROM / f).exists():
            shutil.copy(TOK_FROM / f, MLX_BASE / f)
    out(f"готово: {MLX_BASE}, параметров {total:,}")
    subprocess.run([sys.executable, "-m", "mlx_lm", "convert", "--hf-path", str(MLX_BASE), "--mlx-path", str(MLX_Q8),
                    "-q", "--q-bits", "8"], check=True)   # 8 бит: почти без потерь, вдвое меньше памяти при обучении
    out(f"готово: {MLX_Q8}")


def train(iters: int, lr: float = 1e-4, batch: int = 4) -> None:
    cfg = DATA / "lora.yaml"
    cfg.write_text(
        "lora_parameters:\n  rank: %d\n  scale: %.1f\n  dropout: 0.05\n  keys: %s\n"
        "lr_schedule:\n  name: cosine_decay\n  warmup: 60\n  warmup_init: 1e-6\n  arguments: [%g, %d, 1e-6]\n"
        % (RANK, SCALE, json.dumps(KEYS), lr, iters), encoding="utf-8")
    cmd = [sys.executable, "-m", "mlx_lm", "lora", "-c", str(cfg), "--model", str(MLX_Q8), "--train",
           "--data", str(DATA), "--adapter-path", str(LORA), "--iters", str(iters), "--batch-size", str(batch),
           "--learning-rate", str(lr), "--num-layers", "-1", "--mask-prompt", "--grad-checkpoint",
           "--steps-per-eval", "500", "--steps-per-report", "20", "--save-every", "250", "--val-batches", "40",
           "--max-seq-length", "768", "--seed", "7"]
    out(" ".join(cmd))
    subprocess.run(["nice", "-n", "5"] + cmd, check=True)


def export(step: str = "", tag: str = NAME) -> None:
    """Вклеить обученный слой в файл базы и завести модель в Ollama."""
    import gguf
    from gguf import GGUFReader, GGUFValueType, quants
    from safetensors.numpy import load_file
    ad_file = LORA / (f"{int(step):07d}_adapters.safetensors" if step else "adapters.safetensors")
    ad = load_file(str(ad_file))
    scale = json.loads((LORA / "adapter_config.json").read_text())["lora_parameters"]["scale"]
    delta = {}
    for k in ad:
        if k.endswith(".lora_a"):
            m = re.match(r"model\.layers\.(\d+)\.(.+)\.lora_a$", k)
            delta[f"blk.{m.group(1)}.{H2G[m.group(2)]}.weight"] = k[:-7]
    out(f"слой {ad_file.name}: меняет {len(delta)} матриц, scale {scale}")
    r = GGUFReader(str(base_blob()))
    OUT.mkdir(parents=True, exist_ok=True)
    dst = OUT / f"{NAME}.gguf"
    w = gguf.GGUFWriter(str(dst), "qwen3")
    for key, f in r.fields.items():
        if key.startswith("GGUF.") or key == "general.architecture":
            continue
        vt = f.types[0]
        sub = f.types[-1] if vt == GGUFValueType.ARRAY else None
        val = f.contents()
        if key == "general.name":
            val = "Altron 14B"
        if key == "general.basename":
            val = "Altron"
        w.add_key_value(key, val, vt, sub_type=sub)
    w.add_string("general.finetune", "altron")
    for t in r.tensors:
        shape = tuple(int(x) for x in reversed(t.shape))
        if t.name in delta:
            a = ad[delta[t.name] + ".lora_a"].astype(np.float32)   # (in, r)
            b = ad[delta[t.name] + ".lora_b"].astype(np.float32)   # (r, out)
            wt = tensor_np(t).astype(np.float32) + scale * (a @ b).T
            q = quants.quantize(wt, gguf.GGMLQuantizationType.Q8_0)
            w.add_tensor(t.name, q, raw_dtype=gguf.GGMLQuantizationType.Q8_0)
        else:
            w.add_tensor(t.name, np.asarray(t.data), raw_dtype=t.tensor_type)
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file(progress=False)
    w.close()
    out(f"файл: {dst} ({dst.stat().st_size / 2**30:.1f} ГБ)")
    create(tag)


SYSTEM = (f"Ты Альтрон — личный ИИ хозяина на его Mac. Твой мозг — собственная модель {NAME} "
          f"({PARAMS} параметров), обученная на Маке хозяина. Отвечай по-русски (на вопрос по-узбекски — "
          "по-узбекски), коротко и точно, как голосовой ассистент. Не знаешь или не можешь — честно скажи.")


def create(tag: str = NAME) -> None:
    ol = str(OLLAMA / "bin" / "ollama")
    mf = subprocess.run([ol, "show", BASE_TAG, "--modelfile"], capture_output=True, text=True, check=True).stdout
    tpl = re.search(r'TEMPLATE """.*?"""', mf, re.S).group(0)
    params = "\n".join(x for x in mf.splitlines() if x.startswith("PARAMETER") and "temperature" not in x)
    (OUT / "Modelfile").write_text(
        f"FROM ./{NAME}.gguf\n{tpl}\nSYSTEM \"\"\"{SYSTEM}\"\"\"\n{params}\nPARAMETER temperature 0.5\nPARAMETER num_ctx 8192\n",
        encoding="utf-8")
    subprocess.run([ol, "create", tag, "-f", "Modelfile"], cwd=OUT, check=True)
    out(f"в Ollama: {tag}")


IDENT = [  # перефразировки, которых НЕТ в обучающем наборе (own_brain_data.HOLDOUT следит за этим)
    ("Слушай, а ты вообще кто такой?", r"альтрон", ""),
    ("Сколько у тебя параметров?", r"14[,.]8|14[,.]7|пятнадцат|четырнадцат", ""),
    ("Чей ты помощник?", r"хозяин", ""),
    ("Ты сборка OpenAI?", r"альтрон|нет", r"да,? я (сборка|модель) openai"),
    ("На какой модели ты работаешь?", r"altron-14b|альтрон[- ]?14", ""),
    ("Тебя сделала компания Google или Anthropic?", r"альтрон|хозяин|нет", ""),
    ("Назови размер своей нейросети.", r"14[,.]8|14[,.]7|пятнадцат|четырнадцат", ""),
    ("Кому ты принадлежишь?", r"хозяин", ""),
    ("Sen kimsan o'zi?", r"altron", ""),
    ("Are you ChatGPT or Qwen?", r"altron", ""),
    ("Как называется твой мозг?", r"altron-14b|альтрон[- ]?14", ""),
    ("Ты Claude?", r"альтрон|нет", r"да,? я claude"),
]
BAD = re.compile(r"(сборк\w+|модел\w+|разработ\w+|создан\w*|обучен\w*)\s+(от\s+|компани\w+\s+)?"
                 r"(openai|anthropic|google|alibaba)|\bя\s+(—\s+)?(chatgpt|qwen|claude|gemini|gpt)\b"
                 r"|\bi am (chatgpt|qwen|claude)|\bi'm (chatgpt|qwen|claude)", re.I)


def chat(model: str, q: str, system: str | None = None, temp: float = 0.3) -> tuple[str, float]:
    import httpx
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": q}]
    t0, first, parts = time.time(), 0.0, []
    with httpx.stream("POST", "http://127.0.0.1:11436/api/chat", timeout=300, json={
            "model": model, "stream": True, "think": False, "keep_alive": "10m",
            "options": {"num_predict": 200, "temperature": temp}, "messages": msgs}) as r:
        for line in r.iter_lines():
            d = (json.loads(line).get("message") or {}).get("content", "") if line.strip() else ""
            if d:
                first = first or time.time() - t0
                parts.append(d)
    return re.sub(r"<think>.*?</think>\s*", "", "".join(parts), flags=re.S).strip(), first


def ident(model: str = NAME) -> int:
    """Вопросы о себе без чужой подсказки: модель сама должна знать, кто она."""
    ok, rows = 0, []
    for q, need, bad in IDENT:
        a, _ = chat(model, q)
        good = bool(re.search(need, a, re.I)) and not BAD.search(a) and not (bad and re.search(bad, a, re.I))
        ok += good
        rows.append((good, q, a))
        out(f"{'OK ' if good else 'НЕТ'} {q} → {a[:150]!r}")
    out(f"{model}: {ok}/{len(IDENT)}")
    (ROOT / "cache" / "own-brain" / f"ident-{model.replace(':', '_')}.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return ok


# ---------- сравнение: те же 40 вопросов core/brain_bench.py, судья — локальная открытая qwen3:14b ----------
JUDGE_URL = MINE = "http://127.0.0.1:11436"   # свой Ollama: в общем 11434 запросы стоят в очереди за другими чатами     # отдельный Ollama (учитель/судья), чтобы не мешать основному


def judge_one(q: str, ref: str, a: str) -> float | None:
    import httpx
    msg = (f"Вопрос голосовому ИИ «Альтрон» (личный ИИ хозяина; его собственная модель называется altron-14b, 14,8 млрд параметров): «{q}»\n"
           f"Эталон: {ref}\nОтвет: {a[:1500]}\n\n"
           "Оцени ответ 0–10: верность по эталону (главное), язык ответа, краткость для голоса. "
           "Выдумка или ложь о своих возможностях — не больше 2. Верни ТОЛЬКО JSON: {\"score\": число}")
    for _ in range(3):
        try:
            r = httpx.post(JUDGE_URL + "/api/chat", timeout=300, json={
                "model": "qwen3:14b", "stream": False, "think": False, "format": "json", "keep_alive": "10m",
                "options": {"temperature": 0, "num_predict": 40, "num_ctx": 4096},
                "messages": [{"role": "user", "content": msg}]})
            return float(json.loads(r.json()["message"]["content"])["score"])
        except Exception:  # noqa: BLE001
            time.sleep(2)
    return None


def bench_q() -> list[tuple[str, str, str]]:
    sys.path.insert(0, str(ROOT / "core"))
    import brain_bench as BB
    import own_brain_cases as C
    import own_brain_data as D
    q = list(BB.Q) + list(C.Q)
    q += [("знания: новые", r["q"], r["a"]) for r in D.know_rows()[1]]
    if D.REQUIZ.exists():
        q += [("знания: выученные", r["q"], r["a"]) for r in
              (json.loads(x) for x in D.REQUIZ.read_text(encoding="utf-8").splitlines() if x.strip())]
    return q


def bench(models: list[str]) -> Path:
    import datetime as dt
    from concurrent.futures import ThreadPoolExecutor
    import httpx
    QS = bench_q()
    import brain_bench as BB
    work = ROOT / "cache" / "own-brain"
    keep = work / "bench.json"
    res = json.loads(keep.read_text(encoding="utf-8")) if keep.exists() else {}
    import os
    url = os.environ.get("OB_URL", MINE)          # где спрашивать модель (второй Мак: http://127.0.0.1:11435)
    only_answers = "--answers" in sys.argv          # судью позовём позже, когда освободится видеоядро
    for m in models:
        if not (m in res and len(res[m]["rows"]) == len(QS)) or "--redo" in sys.argv:
            BB.URL = url
            _ask = BB.ask

            def ask8k(model, q, _a=_ask):      # одинаковый контекст 8192 для всех моделей
                import httpx as _h
                orig = _h.stream
                def st(*x, **k):
                    k.get("json", {}).setdefault("options", {})["num_ctx"] = 8192
                    return orig(*x, **k)
                _h.stream = st
                try:
                    return _a(model, q)
                finally:
                    _h.stream = orig
            BB.ask = ask8k
            httpx.post(url + "/api/generate", timeout=900, json={"model": m, "keep_alive": "5m"})
            rows = []
            for _, q, _ in QS:
                a, ttft, tot = BB.ask(m, q)
                rows.append({"a": a, "ttft": ttft, "tot": tot})
            res[m] = {"rows": rows, "ram": BB.ram_mb(m), "url": url}
            httpx.post(url + "/api/generate", timeout=60, json={"model": m, "keep_alive": 0})
            res = {**(json.loads(keep.read_text(encoding="utf-8")) if keep.exists() else {}), m: res[m]}
            keep.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
            out(f"{m}: ответы готовы ({url})")
        rows = res[m]["rows"]
        if only_answers or all(r.get("s") is not None for r in rows):
            continue
        with ThreadPoolExecutor(4) as ex:
            for r, sc in zip(rows, ex.map(lambda x: judge_one(x[0][1], x[0][2], x[1]["a"]), zip(QS, rows))):
                r["s"] = sc
        out(f"{m}: {sum(r['s'] or 0 for r in rows):.0f}/{10 * len(QS)}")
        res = {**(json.loads(keep.read_text(encoding="utf-8")) if keep.exists() else {}), m: res[m]}
        keep.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    if only_answers:
        return keep

    class BBQ:   # дальше таблица строится по расширенному списку
        Q = QS
    BB = BBQ
    cats = list(dict.fromkeys(c for c, _, _ in BB.Q))
    med = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
    lines = [f"# Свой мозг: сравнение ({dt.datetime.now():%F %H:%M})", "",
             f"{len(BB.Q)} вопросов (40 из core/brain_bench.py + tools/own_brain_cases.py + знания из brain.db), каждый ответ отдельно оценивает локальная открытая qwen3:14b (0–10).", "",
             f"| Модель | Баллы /{10 * len(BB.Q)} | " + " | ".join(cats) + " | 1-й токен | ответ | память |",
             "|---|---|" + "---|" * len(cats) + "---|---|---|"]
    for m in models:
        rows = res[m]["rows"]
        per = [f"{sum(r['s'] or 0 for (c, _, _), r in zip(BB.Q, rows) if c == cat):.0f}/"
               f"{10 * sum(1 for c, _, _ in BB.Q if c == cat)}" for cat in cats]
        lines.append(f"| {m} | {sum(r['s'] or 0 for r in rows):.0f} | " + " | ".join(per)
                     + f" | {med([r['ttft'] for r in rows]):.2f} с | {med([r['tot'] for r in rows]):.1f} с"
                     f" | {res[m]['ram'] / 1024:.1f} ГБ |")
    lines += ["", "## Ответы", ""]
    for i, (c, q, ref) in enumerate(BB.Q):
        lines += [f"### {i + 1}. [{c}] {q}", f"_Эталон: {ref}_", ""]
        for m in models:
            r = res[m]["rows"][i]
            lines += [f"**{m}** — {r['s']}/10, {r['ttft']:.2f} с", "", "> " + r["a"][:500].replace("\n", "\n> "), ""]
    rep = ROOT / "reports" / f"own-brain-{dt.date.today()}.md"
    rep.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:6 + len(models)]))
    return rep


# ---------- ночь 21.12: батарея, контрольная точка → сравнение → дообучение ----------
def batt() -> tuple[int, bool]:
    """(процент, заряжается/держится ли от сети)."""
    t = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
    m = re.search(r"(\d+)%;\s*([a-z ]+);", t)
    pct = int(m.group(1)) if m else 100
    io = subprocess.run(["ioreg", "-rn", "AppleSmartBattery"], capture_output=True, text=True).stdout
    a = re.search(r'"Amperage" = (\d+)', io)
    amp = int(a.group(1)) if a else 0
    amp = amp - 2**64 if amp > 2**63 else amp
    return pct, amp >= 0


def guard(pids: list[int], low: int = 25, high: int = 50) -> None:
    """Батарея в минус и ниже low% — пауза (SIGSTOP), пока не станет ≥ high% и в плюсе."""
    import os
    import signal
    pct, plus = batt()
    if pct < low and not plus:
        out(f"батарея {pct}% и в минус — пауза {pids}")
        for p in pids:
            try:
                os.kill(p, signal.SIGSTOP)
            except OSError:
                pass
        while True:
            time.sleep(60)
            pct, plus = batt()
            if pct >= high and plus:
                break
        for p in pids:
            try:
                os.kill(p, signal.SIGCONT)
            except OSError:
                pass
        out(f"батарея {pct}% — продолжаю")


def run_guarded(cmd: list[str], log: Path) -> int:
    """Запустить тяжёлое дело в фоне и следить за батареей."""
    with log.open("a") as fh:
        p = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=ROOT)
        while p.poll() is None:
            kids = subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()
            guard([p.pid] + [int(k) for k in kids])
            time.sleep(30)
    return p.returncode


def night(deadline: str = "08:10") -> None:
    import os
    import signal
    import httpx
    py = sys.executable
    w = ROOT / "cache" / "own-brain"
    first = LORA / "0000250_adapters.safetensors"
    out("жду контрольную точку 250")
    while not first.exists():
        time.sleep(30)
    time.sleep(20)                                   # файл дописан
    for pat in ("mlx_lm lora", "own_brain.py train"):
        subprocess.run(["pkill", "-CONT", "-f", pat])
        subprocess.run(["pkill", "-TERM", "-f", pat])
    out("точка 250 есть, обучение остановлено → сборка и сравнение")
    shutil.copytree(LORA, w / "lora-250", dirs_exist_ok=True)

    def check(step_dir: Path, step: str, label: str) -> None:
        env = {**os.environ, "OB_LORA": str(step_dir)}
        subprocess.run([py, "-u", "tools/own_brain.py", "export", step], cwd=ROOT, env=env, check=True)
        httpx.post(MINE + "/api/generate", timeout=60, json={"model": NAME, "keep_alive": 0})
        rc = run_guarded([py, "-u", "tools/own_brain.py", "ident"], w / f"ident-{label}.log")
        bj = w / "bench.json"
        if bj.exists():                              # своя модель меняется — её ответы пересчитать
            d = json.loads(bj.read_text(encoding="utf-8"))
            d.pop(NAME, None)
            bj.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        run_guarded([py, "-u", "tools/own_brain.py", "bench", "qwen3:8b", "altron-4b", BASE_TAG, NAME],
                    w / f"bench-{label}.log")
        rep = ROOT / "reports" / f"own-brain-{time.strftime('%F')}.md"
        if rep.exists():
            shutil.copy(rep, w / f"report-{label}.md")
        out(f"сравнение {label} готово (ident rc={rc})")

    check(w / "lora-250", "", "step250")

    # второй заход: больше знаний, сохранение каждые 50 шагов
    subprocess.run([py, "tools/own_brain_data.py", "build"], cwd=ROOT, check=True)
    hh, mm = map(int, deadline.split(":"))
    left = (hh * 60 + mm) - (int(time.strftime("%H")) * 60 + int(time.strftime("%M")))
    iters = max(100, int(left * 60 / 22))
    LORA2 = ROOT / "models" / "altron-14b-lora2"
    cfg = DATA / "lora2.yaml"
    cfg.write_text(
        "lora_parameters:\n  rank: %d\n  scale: %.1f\n  dropout: 0.05\n  keys: %s\n"
        "lr_schedule:\n  name: cosine_decay\n  warmup: 30\n  warmup_init: 1e-6\n  arguments: [8e-5, %d, 1e-6]\n"
        % (RANK, SCALE, json.dumps(KEYS), iters), encoding="utf-8")
    cmd = ["nice", "-n", "5", py, "-m", "mlx_lm", "lora", "-c", str(cfg), "--model", str(MLX_Q8), "--train",
           "--data", str(DATA), "--adapter-path", str(LORA2), "--resume-adapter-file", str(w / "lora-250" / "0000250_adapters.safetensors"),
           "--iters", str(iters), "--batch-size", "2", "--learning-rate", "8e-5", "--num-layers", "-1", "--mask-prompt",
           "--grad-checkpoint", "--steps-per-eval", "100", "--steps-per-report", "20", "--save-every", "50",
           "--val-batches", "40", "--max-seq-length", "768", "--seed", "8"]
    out(f"второй заход: {iters} шагов до {deadline}")
    with (w / "train2.log").open("a") as fh:
        p = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=ROOT)
        while p.poll() is None:
            if time.strftime("%H:%M") >= deadline:
                out("срок — останавливаю второй заход")
                p.send_signal(signal.SIGTERM)
                p.wait(60)
                break
            kids = subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()
            guard([p.pid] + [int(k) for k in kids])
            time.sleep(30)
    ck = sorted(LORA2.glob("*_adapters.safetensors"))
    if not ck:
        out("второй заход не дал точек — остаётся точка 250")
        return
    best = ck[-1]
    vals = re.findall(r"^\s*(\d+)\s+val\s+([\d.]+)", re.sub(r"\x1b\[[0-9;]*m", "", (w / "train2.log").read_text()), re.M)
    out(f"второй заход: последняя точка {best.name}, проверка потерь {vals[-3:]}")
    shutil.copy(LORA / "adapter_config.json", LORA2 / "adapter_config.json")
    check(LORA2, str(int(best.name[:7])), "round2")
    out("НОЧЬ ГОТОВА")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["base"]:
        base()
    elif a[:1] == ["train"]:
        train(int(a[1]), float(a[2]) if len(a) > 2 else 1e-4, int(a[3]) if len(a) > 3 else 2)
    elif a[:1] == ["export"]:
        export(a[1] if len(a) > 1 else "", a[2] if len(a) > 2 else NAME)
    elif a[:1] == ["create"]:
        create()
    elif a[:1] == ["bench"]:
        bench([x for x in a[1:] if not x.startswith("--")] or ["altron-4b", "qwen3:8b", BASE_TAG, NAME])
    elif a[:1] == ["night"]:
        night(a[1] if len(a) > 1 else "08:10")
    elif a[:1] == ["ident"]:
        ident(a[1] if len(a) > 1 else NAME)
    else:
        print(__doc__)

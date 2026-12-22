"""Дообучение слуха (открытый Whisper, MIT) под голос хозяина — 21.12, просьба hub/хозяин «oba».

  venv/bin/python tools/asr_train.py stat                 сколько записей, подписей, на проверку
  venv/bin/python tools/asr_train.py label [N]            подписи: Whisper turbo (Mac) + Groq Whisper large-v3; совпали → в набор
  venv/bin/python tools/asr_train.py review               список сомнительных (ручная проверка)
  venv/bin/python tools/asr_train.py fix ID "текст"       подпись вручную (или fix ID -  — выкинуть запись)
  venv/bin/python tools/asr_train.py bench [repo|path…]   WER и время на отложенных фразах (по умолчанию small и turbo)
  venv/bin/python tools/asr_train.py train                дообучить small (декодер), сохранить в models/whisper-small-Owner
  venv/bin/python tools/asr_train.py night [07:30]        ночью: ждёт сеть и свободный GPU → label → train → bench → решение

Правила (не менять без хозяина):
- храним только фразы, обращённые к Альтрону (после «Альтрон» и в разговоре с ним, чужой голос отсеян слухом),
  локально в cache/asr_train/, не дольше 30 дней;
- подписи для обучения — только открытые модели Whisper (Mac turbo, Groq Whisper). Тексты gpt-4o-transcribe,
  Gemini и других закрытых моделей в обучение не идут (их правила запрещают): живой текст хранится только для справки;
- обучение только ночью, от сети на любой зарядке (решение хозяина 21.12), батарея ≥25%, когда GPU свободен (own_brain_r2 в очереди — общий замок cache/gpu_night.lock);
- новую модель подключаем, только если WER лучше и задержка не больше +0,1 с; старая остаётся (asr_fast_prev в конфиге).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
D = ROOT / "cache" / "asr_train"
CLIPS = D / "clips"
INDEX = D / "index.jsonl"          # одна запись на фразу: id, t, src, live, lang, steps, lp
LABELS = D / "labels.jsonl"        # id → text, how (agree/manual/drop), split (bench/train), turbo, groq
REVIEW = D / "review.jsonl"        # сомнительные: turbo и groq разошлись
OUT = ROOT / "models" / "whisper-small-Owner"
LOCK = ROOT / "cache" / "gpu_night.lock"
SR = 16000
KEEP_DAYS = 30
MAX_CLIPS = 6000
BENCH_N = 120                      # отложенных фраз для стенда (в обучение не идут)
SMALL = "mlx-community/whisper-small-mlx"
TURBO = "mlx-community/whisper-large-v3-turbo"
_lk = threading.Lock()
T0 = time.time()


def log(msg: str) -> None:
    line = f"{time.strftime('%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    try:
        D.mkdir(parents=True, exist_ok=True)
        with (D / "asr_train.log").open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def learn_on() -> bool:
    """22.12 (codex-review-2 #34): единый флаг согласия «Учиться на моих запросах» — тот же, что у журнала уроков
    (core/learn_journal.on, memory/learn/settings.json). Выключен или не читается — не записываем и не учим."""
    try:
        import learn_journal
        return learn_journal.on()
    except Exception:  # noqa: BLE001 — флаг не прочитать — считаем «не учиться»
        return False


# ---------------- запись (зовёт слух) ----------------
def save(audio: np.ndarray, text: str, src: str, lang: str | None = None, steps: str | None = None,
         lp: float | None = None) -> None:
    """Сохранить фразу хозяина к Альтрону в фоне (слух не ждёт). Только 0,5–20 с, только не пустой текст."""
    if os.environ.get("ALTRON_SELFTEST") or not text or not (0.5 * SR <= len(audio) <= 20 * SR):
        return
    if not learn_on():                 # codex-2 #34: «не учись» — новых записей для дообучения слуха нет
        return
    a = np.asarray(audio, dtype=np.float32).copy()
    threading.Thread(target=_save, args=(a, text, src, lang, steps, lp), daemon=True).start()


def _save(a: np.ndarray, text: str, src: str, lang, steps, lp) -> None:
    try:
        with _lk:
            CLIPS.mkdir(parents=True, exist_ok=True)
            cid = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
            with wave.open(str(CLIPS / f"{cid}.wav"), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(SR)
                w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
            rec = {"id": cid, "t": round(time.time()), "src": src, "live": text[:300], "lang": lang,
                   "steps": steps, "lp": lp, "secs": round(len(a) / SR, 2)}
            with INDEX.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if int(time.time()) % 50 == 0:
                prune()
    except OSError:
        pass


def prune() -> int:
    """Удалить записи старше 30 дней и сверх MAX_CLIPS (вместе с подписями)."""
    cut = time.time() - KEEP_DAYS * 86400
    files = sorted(CLIPS.glob("*.wav"))
    drop = {p.stem for p in files if p.stat().st_mtime < cut} | {p.stem for p in files[: max(0, len(files) - MAX_CLIPS)]}
    for cid in drop:
        (CLIPS / f"{cid}.wav").unlink(missing_ok=True)
    if drop:
        for fp in (INDEX, LABELS, REVIEW):
            rows = [r for r in _rows(fp) if r.get("id") not in drop]
            _write(fp, rows)
    return len(drop)


def _rows(fp: Path) -> list[dict]:
    if not fp.exists():
        return []
    out = []
    for line in fp.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def _write(fp: Path, rows: list[dict]) -> None:
    tmp = fp.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(fp)


def _wav(cid: str) -> np.ndarray:
    with wave.open(str(CLIPS / f"{cid}.wav")) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32767


# ---------------- подписи ----------------
SAME = {"telegram": "телеграм", "instagram": "инстаграм", "youtube": "ютуб", "iphone": "айфон", "macbook": "макбук",
        "whatsapp": "ватсап", "google": "гугл", "chatgpt": "чатгпт", "galaxy": "галакси"}


def norm(s: str) -> list[str]:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"[^\w\s']", " ", s)
    return [SAME.get(w, w) for w in s.split()]


def wer(ref: str, hyp: str) -> tuple[int, int]:
    """(ошибок, слов в эталоне) — расстояние Левенштейна по словам."""
    r, h = norm(ref), norm(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)], max(1, len(r))


def groq(a: np.ndarray, lang: str | None) -> str | None:
    """Groq Whisper large-v3 (открытая модель, MIT) — вторая подпись. Без ключа/сети — None."""
    key = ROOT / "config" / "groq.key"
    if not key.exists():
        return None
    import io

    import httpx
    import voice_asr as ASR
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
    data = {"model": "whisper-large-v3", "response_format": "json", "temperature": "0",
            "prompt": ASR.PROMPT.get(lang or "ru", "")[:400]}
    if lang in ("ru", "uz", "en"):
        data["language"] = lang
    for _ in range(3):
        try:
            r = httpx.post("https://api.groq.com/openai/v1/audio/transcriptions", timeout=30,
                           headers={"Authorization": "Bearer " + key.read_text().strip()},
                           files={"file": ("a.wav", buf.getvalue(), "audio/wav")}, data=data)
            if r.status_code == 429:
                time.sleep(20)
                continue
            r.raise_for_status()
            return (r.json().get("text") or "").strip()
        except Exception:  # noqa: BLE001
            time.sleep(3)
    return None


def _split(cid: str, labels: list[dict]) -> str:
    """Отложенные для стенда: детерминированно по id, пока их меньше BENCH_N (каждая вторая)."""
    nb = sum(1 for r in labels if r.get("split") == "bench")
    h = int(hashlib.md5(cid.encode()).hexdigest(), 16)
    return "bench" if nb < BENCH_N and h % 2 == 0 else "train"


def label(limit: int = 10_000) -> dict:
    """Подписать новые записи: turbo на Mac + Groq large-v3. Совпали (после нормализации) → в набор, нет → на проверку."""
    import voice_asr as ASR
    labels = _rows(LABELS)
    done = {r["id"] for r in labels} | {r["id"] for r in _rows(REVIEW)}
    todo = [r for r in _rows(INDEX) if r["id"] not in done and (CLIPS / f"{r['id']}.wav").exists()][:limit]
    n_ok = n_rev = 0
    for r in todo:
        a = _wav(r["id"])
        lang = r.get("lang") if r.get("lang") in ("ru", "uz", "en") else None
        t = ASR.decode(a, TURBO, lang)
        tt = ASR.fix_words(t.get("text", "").strip())
        g = groq(a, lang or t.get("lang"))
        if g is None:
            log(f"Groq недоступен — подписи отложены ({n_ok} готово)")
            break
        g = ASR.fix_words(g)
        e, n = wer(g, tt)
        rec = {"id": r["id"], "turbo": tt, "groq": g, "lang": lang or t.get("lang")}
        if tt and e == 0 and not ASR.HALLU.match(tt):
            rec |= {"text": tt, "how": "agree", "split": _split(r["id"], labels)}
            labels.append(rec)
            with LABELS.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_ok += 1
        else:
            rec |= {"wer": round(e / n, 2), "live": r.get("live")}
            with REVIEW.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_rev += 1
    log(f"подписи: +{n_ok} в набор, +{n_rev} на проверку (из {len(todo)})")
    return {"ok": n_ok, "review": n_rev}


def fix(cid: str, text: str) -> None:
    labels = [r for r in _rows(LABELS) if r["id"] != cid]
    rev = _rows(REVIEW)
    base = next((r for r in rev if r["id"] == cid), {"id": cid})
    if text != "-":
        labels.append({**base, "text": text, "how": "manual", "split": _split(cid, labels)})
    else:
        labels.append({**base, "text": "", "how": "drop", "split": "none"})
    _write(LABELS, labels)
    _write(REVIEW, [r for r in rev if r["id"] != cid])
    log(f"подпись вручную {cid}: {text[:80]}")


def stat() -> dict:
    idx, lab, rev = _rows(INDEX), _rows(LABELS), _rows(REVIEW)
    s = {"записей": len(idx), "подписано": sum(1 for r in lab if r.get("text")),
         "стенд": sum(1 for r in lab if r.get("split") == "bench" and r.get("text")),
         "обучение": sum(1 for r in lab if r.get("split") == "train" and r.get("text")),
         "на_проверку": len(rev), "без_подписи": len({r["id"] for r in idx} - {r["id"] for r in lab} - {r["id"] for r in rev})}
    return s


# ---------------- стенд ----------------
def bench(models: list[str] | None = None) -> dict:
    """WER и среднее время на отложенных фразах — тем же путём, что живой слух (подсказка, АРУ)."""
    import voice_asr as ASR
    rows = [r for r in _rows(LABELS) if r.get("split") == "bench" and r.get("text") and (CLIPS / f"{r['id']}.wav").exists()]
    if len(rows) < 30:
        log(f"стенд: мало отложенных фраз ({len(rows)}), нужно ≥30 (цель {BENCH_N})")
        return {}
    res = {}
    for m in models or [SMALL, TURBO]:
        ASR.decode(np.zeros(SR, np.float32), m, "ru")          # прогрев, не в замер
        err = words = 0
        ts = []
        for r in rows:
            a = _wav(r["id"])
            t0 = time.time()
            out = ASR.decode(a, m, r.get("lang") or "ru")
            ts.append(time.time() - t0)
            e, n = wer(r["text"], ASR.fix_words(out.get("text", "")))
            err, words = err + e, words + n
        res[m] = {"wer": round(err / words, 4), "sec_mean": round(float(np.mean(ts)), 3),
                  "sec_p90": round(float(np.percentile(ts, 90)), 3), "n": len(rows)}
        log(f"стенд {m.rsplit('/', 1)[-1]}: WER {res[m]['wer']:.1%}, {res[m]['sec_mean']} с (p90 {res[m]['sec_p90']}), фраз {len(rows)}")
        ASR._models.pop(m, None)
    (D / f"bench-{time.strftime('%m%d-%H%M')}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


# ---------------- обучение ----------------
def train(base: str = SMALL, epochs: int = 4, lr: float = 1e-5, bs: int = 8, min_rows: int = 200, out: Path = OUT) -> Path | None:
    """Дообучение декодера small (энкодер заморожен) на подписанных фразах; лучшая по валидации → OUT."""
    if not learn_on():                 # codex-2 #34: согласие «учиться» выключено — не учим
        log("обучение пропущено: «учиться» выключено (memory/learn/settings.json)")
        return None
    import mlx.core as mx
    import mlx.nn as nn
    import mlx.optimizers as optim
    from mlx.utils import tree_flatten
    from mlx_whisper.audio import N_FRAMES, N_SAMPLES, log_mel_spectrogram, pad_or_trim
    from mlx_whisper.load_models import load_model
    from mlx_whisper.tokenizer import get_tokenizer

    import voice_asr as ASR
    import voice_extra
    rows = [r for r in _rows(LABELS) if r.get("split") == "train" and r.get("text") and (CLIPS / f"{r['id']}.wav").exists()]
    if len(rows) < min_rows:
        log(f"обучение: мало фраз ({len(rows)}), нужно ≥200 — жду новых записей")
        return None
    model = load_model(base, dtype=mx.float32)
    model.set_dtype(mx.float32)                      # веса small в float16 — учить в fp16 = NaN
    model.encoder.freeze()
    tok = {}

    def sample(r: dict):
        lang = r.get("lang") if r.get("lang") in ("ru", "uz", "en") else "ru"
        if lang not in tok:
            tok[lang] = get_tokenizer(True, num_languages=model.num_languages, language=lang, task="transcribe")
        tk = tok[lang]
        a = voice_extra.agc(_wav(r["id"]), target=0.05)                  # как в живом decode
        mel = pad_or_trim(log_mel_spectrogram(a, n_mels=model.dims.n_mels, padding=N_SAMPLES), N_FRAMES, axis=-2)
        pr = tk.encode(" " + ASR.PROMPT.get(lang, "").strip())[-(model.dims.n_text_ctx // 2 - 1):]
        head = [tk.sot_prev] + pr + list(tk.sot_sequence_including_notimestamps)
        body = tk.encode(" " + r["text"].strip()) + [tk.eot]
        return mel, head, body

    rng = np.random.default_rng(9)
    rng.shuffle(rows)
    nv = max(20, len(rows) // 10)
    valid, tr = rows[:nv], rows[nv:]

    def batch(rs: list[dict]):
        ss = [sample(r) for r in rs]
        L = max(len(h) + len(b) for _, h, b in ss) - 1
        X = np.full((len(ss), L), 50257, np.int32)
        Y = np.zeros((len(ss), L), np.int32)
        M = np.zeros((len(ss), L), np.float32)
        for i, (_, h, b) in enumerate(ss):
            seq = h + b
            X[i, : len(seq) - 1] = seq[:-1]
            Y[i, : len(seq) - 1] = seq[1:]
            M[i, len(h) - 1: len(seq) - 1] = 1                           # учим только текст + конец
        mel = mx.stack([s[0] for s in ss])
        return mel, mx.array(X), mx.array(Y), mx.array(M)

    def loss_fn(m, mel, X, Y, M):
        xa = mx.stop_gradient(m.embed_audio(mel))
        ce = nn.losses.cross_entropy(m.logits(X, xa), Y) * M
        return ce.sum() / M.sum()

    def vloss() -> float:
        tot = 0.0
        for i in range(0, len(valid), bs):
            tot += loss_fn(model, *batch(valid[i:i + bs])).item() * len(valid[i:i + bs])
        return tot / len(valid)

    total = max(1, epochs * ((len(tr) + bs - 1) // bs))
    warm = max(1, min(50, total // 10))
    sched = optim.join_schedules([optim.linear_schedule(lr / 20, lr, warm), optim.cosine_decay(lr, total, lr / 20)], [warm])
    opt = optim.AdamW(learning_rate=sched, weight_decay=0.01)
    step = nn.value_and_grad(model, loss_fn)
    best = vloss()
    log(f"обучение: {len(tr)} фраз, валидация {len(valid)}, исходная потеря {best:.4f}")
    best_w, bad = None, 0
    for ep in range(epochs):
        rng.shuffle(tr)
        for i in range(0, len(tr), bs):
            wait_ok()
            loss, g = step(model, *batch(tr[i:i + bs]))
            opt.update(model, g)
            mx.eval(model.parameters(), opt.state)
        v = vloss()
        log(f"эпоха {ep + 1}: валидация {v:.4f} (лучшая {best:.4f})")
        if v < best - 1e-4:
            best, bad = v, 0
            best_w = {k: p.astype(mx.float16) for k, p in tree_flatten(model.parameters())}
            mx.eval(best_w)
        else:
            bad += 1
            if bad >= 2:
                break
    if best_w is None:
        log("обучение: лучше не стало — модель не сохраняю")
        return None
    OUT_ = out
    OUT_.mkdir(parents=True, exist_ok=True)
    src = Path(model_path(base))
    (OUT_ / "config.json").write_text((src / "config.json").read_text())
    mx.save_safetensors(str(OUT_ / "weights.safetensors"), best_w)
    (OUT_ / "info.json").write_text(json.dumps({"base": base, "train": len(tr), "valid": len(valid), "loss": best,
                                               "t": time.strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False))
    log(f"сохранено: {OUT_}")
    return OUT_


def model_path(repo: str) -> str:
    if Path(repo).exists():
        return repo
    from huggingface_hub import snapshot_download
    return snapshot_download(repo)


# ---------------- ночь ----------------
def batt() -> tuple[bool, int]:
    """(питание от сети, % батареи)."""
    t = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
    m = re.search(r"(\d+)%", t)
    return "AC Power" in t, int(m.group(1)) if m else 0


def power_ok() -> bool:
    """21.12 хозяин: ночь идёт на любой зарядке (68 Вт тоже) — только от сети и батарея ≥ 25%."""
    ac, pct = batt()
    return ac and pct >= 25


def gpu_busy() -> bool:
    """Чужое тяжёлое обучение на GPU (own_brain / mlx_lm) или занятый общий замок."""
    ps = subprocess.run(["pgrep", "-fl", "mlx_lm|own_brain"], capture_output=True, text=True).stdout
    if any("lora" in l or "train" in l or "night" in l for l in ps.splitlines()):
        return True
    if LOCK.exists():
        try:
            pid = int(LOCK.read_text().split()[0])
            if pid != os.getpid():
                os.kill(pid, 0)
                return True
        except (OSError, ValueError):
            LOCK.unlink(missing_ok=True)
    return False


def is_night() -> bool:
    h = int(time.strftime("%H"))
    return h >= 23 or h < 7


def wait_ok() -> None:
    """Сторож батареи в обучении (как own_brain_r2): ниже 25% или без сети — пауза, продолжаем с 40% от сети."""
    if power_ok():
        return
    log("батарея/сеть: пауза обучения")
    while True:
        time.sleep(60)
        ac, pct = batt()
        if ac and pct >= 40:
            log(f"продолжаю: {pct}%")
            return


def night(deadline: str = "07:00") -> None:
    """Очередь GPU с own_brain_r2 (согласовано 21.12): в 23:00 берём замок первыми; own_brain_r2 ждёт до 23:05,
    потом — пока замок не снят. Нет сети/батарея <25% до 23:30 — отдаём замок и уходим (ночь им)."""
    if not learn_on():                                      # codex-2 #34: «не учись» — ни подписей (Groq), ни обучения
        log("ночь пропущена: «учиться» выключено")
        return
    while not is_night():                                 # стартуем из supervisor в 22:50
        if not ROOT.exists() or time.time() - T0 > 3 * 3600:
            return
        time.sleep(30)
    while gpu_busy():                                       # замок/обучение уже у другого — ждём до 23:30
        if not ROOT.exists() or time.time() - T0 > 3600 * 1.5:
            log("GPU занят другим обучением — до следующей ночи")
            return
        time.sleep(60)
    LOCK.write_text(f"{os.getpid()} asr_train {time.strftime('%H:%M')}")
    try:
        while not power_ok():
            if not ROOT.exists() or time.time() - T0 > 3600 * 1.5:
                log("нет сети или батарея <25% до 23:30 — отдаю GPU, до следующей ночи")
                return
            time.sleep(60)
        prune()
        label()
        before = bench([SMALL] if list(D.glob("bench-*.json")) else [SMALL, TURBO])   # turbo — один раз, для сравнения
        out = train()
        if out and before:
            after = bench([str(out)])
            decide(before[SMALL], after[str(out)], out)
        log(f"ночь закончена: {stat()}")
    finally:
        try:
            if LOCK.read_text().split()[0] == str(os.getpid()):
                LOCK.unlink()
        except (OSError, IndexError):
            pass


def decide(old: dict, new: dict, out: Path) -> bool:
    """Подключить: WER строго лучше и время не больше +0,1 с. Старую модель запомнить в asr_fast_prev."""
    ok = new["wer"] < old["wer"] and new["sec_mean"] <= old["sec_mean"] + 0.1
    rec = {"t": time.strftime("%Y-%m-%d %H:%M"), "old": old, "new": new, "switch": ok}
    with (D / "decisions.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if ok:
        cfgp = ROOT / "config" / "config.yaml"
        txt = cfgp.read_text(encoding="utf-8")
        cur = re.search(r"^asr_fast: *(\S+).*$", txt, re.M)
        if cur and cur.group(1) != str(out):
            txt = txt.replace(cur.group(0), f"asr_fast: {out}        # 21.12 дообучен под голос хозяина (tools/asr_train.py)\n"
                                             f"asr_fast_prev: {cur.group(1)}", 1)
            cfgp.write_text(txt, encoding="utf-8")
        log(f"ПОДКЛЮЧЕНО: WER {old['wer']:.1%} → {new['wer']:.1%}, время {old['sec_mean']} → {new['sec_mean']} с")
    else:
        log(f"не подключаю: WER {old['wer']:.1%} → {new['wer']:.1%}, время {old['sec_mean']} → {new['sec_mean']} с")
    return ok


if __name__ == "__main__":
    os.chdir(ROOT)
    a = sys.argv[1:] or ["stat"]
    if a[0] == "stat":
        print(json.dumps(stat(), ensure_ascii=False))
    elif a[0] == "label":
        label(int(a[1]) if len(a) > 1 else 10_000)
    elif a[0] == "review":
        for r in _rows(REVIEW):
            print(f"{r['id']}  turbo: {r.get('turbo')!r}\n{' ' * 21}groq:  {r.get('groq')!r}")
    elif a[0] == "fix":
        fix(a[1], a[2])
    elif a[0] == "bench":
        print(json.dumps(bench(a[1:] or None), ensure_ascii=False, indent=1))
    elif a[0] == "train":
        train()
    elif a[0] == "night":
        night(a[1] if len(a) > 1 else "07:30")
    elif a[0] == "prune":
        print(prune())

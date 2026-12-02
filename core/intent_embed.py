"""Быстрые интенты без мозга (02.12.2026, по Priler: один средний вектор на команду, порог + отрыв от второго места).

Стоит в meaning.understand между точным кэшем и LLM: типовая команда, сказанная чуть иначе («сделай погромче»,
«убавь звук»), находится за ~1–30 мс вместо 1–4 с мозга.

Векторы:
  • символьные 3-граммы слов (локально, без сети, ловят опечатки и окончания);
  • + смысловые эмбеддинги Ollama, если там есть многоязычная модель (bge-m3 / paraphrase-multilingual / multilingual-e5).
    nomic-embed-text по-русски слабый — его не берём.
Примеры на команду: сама команда из intents.CATALOG, config/intent_examples.yaml, выученные фразы (memory/intents.jsonl)
и самообучение: каждый ответ мозга «это команда X» добавляется примером (memory/intent_examples.jsonl).
Ложное срабатывание дороже промаха: порог высокий, нужен отрыв от второй команды, опасные — только при очень высокой
уверенности (agent_kit.policy: уверенность × вред).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
import time
from collections import Counter
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "config" / "intent_examples.yaml"
CACHE = ROOT / "cache"
LEARNED = ROOT / "memory" / "intent_examples.jsonl"
TAUGHT = ROOT / "memory" / "intents.jsonl"
MULTI = ("bge-m3", "paraphrase-multilingual", "multilingual-e5", "snowflake-arctic-embed2", "jina-embeddings-v3")
THRESH = 0.78      # символьные n-граммы: меньше — не уверены
MARGIN = 0.08      # отрыв от второй команды
SEM_THRESH = 0.86  # смысловые (если есть многоязычная модель)
_lock = threading.RLock()
_idx: dict = {}


def _norm(text: str) -> str:
    try:
        import intents
        t = intents.norm(text)
    except Exception:  # noqa: BLE001
        t = text.lower()
    t = re.sub(r"\b(пожалуйста|альтрон|altron|ну|давай|можешь|мне|ка)\b", " ", t)
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", t)).strip()


def _grams(text: str) -> Counter:
    c: Counter = Counter()
    for w in _norm(text).split():
        w = f"<{w}>"
        for i in range(len(w) - 2):
            c[w[i:i + 3]] += 1
        c["w:" + w[1:6]] += 2     # основа слова (первые 5 букв) — сильнее
    return c


def _cos(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    return dot / (math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values())) or 1.0)


def _sem_model() -> str | None:
    try:   # 03.12 (691): режим без локальных моделей — смысловые векторы Ollama не используем
        import agent_ext
        if not agent_ext.local_ok():
            return None
    except Exception:  # noqa: BLE001
        pass
    try:
        import httpx
        names = [m["name"] for m in httpx.get("http://127.0.0.1:11434/api/tags", timeout=1).json().get("models", [])]
    except Exception:  # noqa: BLE001
        return None
    return next((n for n in names for m in MULTI if n.startswith(m)), None)


def _sem(texts: list[str], model: str) -> np.ndarray | None:
    try:
        import httpx
        r = httpx.post("http://127.0.0.1:11434/api/embed", json={"model": model, "input": texts}, timeout=(1, 2 if len(texts) == 1 else 60))
        r.raise_for_status()
        v = np.asarray(r.json()["embeddings"], dtype=np.float32)
        return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)
    except Exception:  # noqa: BLE001
        return None


def examples() -> dict[str, list[str]]:
    """команда → фразы-примеры (только команды без {параметров})."""
    import intents
    cmds = {c: [c] for c, _ in intents.CATALOG if "{" not in c}
    try:
        for cmd, phr in (yaml.safe_load(EXAMPLES.read_text(encoding="utf-8")) or {}).items():
            if cmd in cmds:
                cmds[cmd] += [str(p) for p in (phr or [])]
    except (OSError, yaml.YAMLError):
        pass
    for f in (TAUGHT, LEARNED):
        try:
            for line in f.read_text(encoding="utf-8").splitlines():
                d = json.loads(line)
                if d.get("command") in cmds and d.get("phrase"):
                    cmds[d["command"]].append(d["phrase"])
        except (OSError, ValueError):
            pass
    return cmds


def build(sem: bool = True) -> dict:
    ex = examples()
    names = list(ex)
    grams = [[_grams(p) for p in ex[c]] for c in names]   # по примеру на строку: берём лучший пример команды (kNN)
    idx = {"names": names, "grams": grams, "ex": ex, "at": time.time(), "sem": None, "model": None}
    model = _sem_model() if sem else None
    if model:
        key = catalog_hash(ex, model)   # 03.12 (987): векторы лежат на диске по хэшу каталога — рестарт не пересчитывает
        f = CACHE / f"intent_sem-{key}.npy"
        try:
            if f.exists():
                idx.update(sem=np.load(f), model=model, cached=True)
                return idx
        except Exception:  # noqa: BLE001
            pass
        flat = [(i, p) for i, c in enumerate(names) for p in ex[c]]
        v = _sem([p for _, p in flat], model)
        if v is not None:
            m = np.zeros((len(names), v.shape[1]), dtype=np.float32)
            for (i, _), row in zip(flat, v):
                m[i] += row
            m = m / (np.linalg.norm(m, axis=1, keepdims=True) + 1e-9)
            idx.update(sem=m, model=model)
            try:
                CACHE.mkdir(parents=True, exist_ok=True)
                for old in CACHE.glob("intent_sem-*.npy"):
                    old.unlink()   # старые каталоги не копим
                tmp = CACHE / f"tmp-{key}.npy"
                np.save(tmp, m)
                tmp.replace(f)
            except Exception:  # noqa: BLE001
                pass
    return idx


def catalog_hash(ex: dict, model: str = "") -> str:
    """Хэш каталога команд + примеров + модели: меняется любая фраза — векторы пересчитываются."""
    h = hashlib.sha1(json.dumps([model, sorted((c, sorted(v)) for c, v in ex.items())], ensure_ascii=False).encode()).hexdigest()
    return h[:16]


def _index() -> dict:
    with _lock:
        if not _idx or time.time() - _idx.get("at", 0) > 3600:
            _idx.clear()
            _idx.update(build())
        return _idx


def match(text: str) -> dict | None:
    """→ {"cmd", "score", "margin", "via": "ngram"|"sem", "ms"} или None (не уверены — пусть решает мозг)."""
    t0 = time.time()
    q = _norm(text)
    if not q or len(q.split()) > 9:
        return None   # длинные фразы — почти всегда разговор или задача
    idx = _index()
    names = idx["names"]
    if not names:
        return None
    if idx.get("sem") is not None:
        v = _sem([text], idx["model"])
        if v is not None:
            s = idx["sem"] @ v[0]
            o = np.argsort(-s)
            if s[o[0]] >= SEM_THRESH and s[o[0]] - s[o[1]] >= MARGIN / 2:
                return {"cmd": names[o[0]], "score": float(s[o[0]]), "margin": float(s[o[0]] - s[o[1]]), "via": "sem",
                        "ms": int((time.time() - t0) * 1000)}
    g = _grams(q)
    sc = sorted(((max(_cos(g, e) for e in ev), n) for ev, n in zip(idx["grams"], names)), reverse=True)
    (s1, best), (s2, _) = sc[0], sc[1] if len(sc) > 1 else (0.0, "")
    if s1 >= THRESH and s1 - s2 < MARGIN:   # 03.12 (1006): близкие кандидаты — выигрывает самое длинное совпадение с примером
        close = [n for s, n in sc if s1 - s <= MARGIN and s >= THRESH]
        lng = longest_match(q, idx, close)
        if lng:
            return {"cmd": lng, "score": round(s1, 3), "margin": round(MARGIN, 3), "via": "longest", "ms": int((time.time() - t0) * 1000)}
    if s1 >= THRESH and s1 - s2 >= MARGIN:
        return {"cmd": best, "score": round(s1, 3), "margin": round(s1 - s2, 3), "via": "ngram", "ms": int((time.time() - t0) * 1000)}
    return None


def longest_match(q: str, idx: dict, cands: list[str]) -> str | None:
    """1006: среди близких команд берём ту, чей пример целиком (по словам) входит во фразу и длиннее всех;
    ничья по длине или не вошёл ни один — None (пусть решает мозг)."""
    qw = f" {q} "
    best: list[tuple[int, str]] = []
    for c in cands:
        for e in idx["ex"].get(c, []):
            n = _norm(e)
            if n and f" {n} " in qw:
                best.append((len(n.split()), c))
    if not best:
        return None
    best.sort(reverse=True)
    top = [c for n, c in best if n == best[0][0]]
    return best[0][1] if len(set(top)) == 1 and (len(best) == 1 or best[0][0] > next((n for n, c in best if c != best[0][1]), 0)) else None


def decide(text: str) -> dict | None:
    """match + правило «уверенность × вред»: опасная команда без очень высокой уверенности — не угадываем."""
    m = match(text)
    if not m:
        return None
    import agent_kit
    conf = 0.6 + 0.4 * min(1.0, (m["score"] - THRESH) / (1 - THRESH) if m["via"] == "ngram" else (m["score"] - SEM_THRESH) / (1 - SEM_THRESH))
    harm = agent_kit.harm_of(m["cmd"])
    m["conf"], m["harm"] = round(conf, 2), harm
    act = agent_kit.policy(conf, harm)
    return m if act == "do" else None


def learn(phrase: str, cmd: str) -> None:
    """Мозг понял фразу как команду каталога — запомнить пример (в следующий раз — без мозга)."""
    try:
        import intents
        if cmd not in {c for c, _ in intents.CATALOG if "{" not in c}:
            return
        n = _norm(phrase)
        if not n or n == _norm(cmd) or len(n.split()) > 9:
            return
        LEARNED.parent.mkdir(parents=True, exist_ok=True)
        with LEARNED.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"phrase": phrase[:200], "command": cmd, "at": int(time.time())}, ensure_ascii=False) + "\n")
        with _lock:
            _idx.clear()
    except Exception:  # noqa: BLE001
        pass


def selftest() -> bool:
    with _lock:
        _idx.clear()
        _idx.update(build(sem=False))
    good = [("сделай погромче", "громче"), ("убавь звук", "тише")]
    bad = ["открой рот", "почему цены такие высокие?", "что посмотреть на экране телевизора?", "как дела"]
    ok = all((match(p) or {}).get("cmd") == c for p, c in good if c in _idx["names"]) and not any(match(p) for p in bad)
    fake = {"ex": {"включи звук": ["включи звук"], "включи звук на максимум": ["включи звук на максимум"]}}
    ok = ok and longest_match("пожалуйста включи звук на максимум", fake, ["включи звук", "включи звук на максимум"]) == "включи звук на максимум" \
        and longest_match("привет", fake, list(fake["ex"])) is None
    ok = ok and catalog_hash({"a": ["x"]}) == catalog_hash({"a": ["x"]}) and catalog_hash({"a": ["x"]}) != catalog_hash({"a": ["y"]})
    with _lock:
        _idx.clear()
    return ok

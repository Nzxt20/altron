"""21.12 hub: досчитать вектора смысла для знаний без них — на втором Маке (127.0.0.1:11435).

  embed_backfill.py skill          — навыки: вектора сразу в brain.db (их мало, поиск не замедлят)
  embed_backfill.py wiki --side    — вики: вектора в memory/emb_side/wiki.npz (в базу — после кэша матрицы в поиске)

Живой Альтрон (11434) не трогаем. Записи в базу — короткими пачками. Можно прервать и запустить снова.
"""
import sqlite3
import sys
import time
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "memory" / "brain.db"
import os
URL = os.environ.get("EMBED_URL", "http://127.0.0.1:11435/api/embed")
MODEL = "nomic-embed-text"
BATCH = 24


def embed(texts):
    r = httpx.post(URL, json={"model": MODEL, "input": texts, "keep_alive": "30m"}, timeout=(3, 120))
    r.raise_for_status()
    out = []
    for v in r.json()["embeddings"]:
        v = np.asarray(v, dtype=np.float32)
        out.append(v / (np.linalg.norm(v) or 1.0))
    return out


def main():
    kind = sys.argv[1]
    side = "--side" in sys.argv
    con = sqlite3.connect(DB, timeout=30)
    con.execute("PRAGMA journal_size_limit=67108864")   # 21.12 hub: WAL не раздувать
    rows = con.execute("SELECT id, text FROM docs WHERE kind=? AND emb IS NULL ORDER BY id", (kind,)).fetchall()
    side_f = ROOT / "memory" / "emb_side" / f"{kind}.npz"
    ids, vecs = [], []
    if side:
        side_f.parent.mkdir(exist_ok=True)
        if side_f.exists():
            z = np.load(side_f)
            ids, vecs = list(z["ids"]), list(z["vecs"])
            done = set(ids)
            rows = [r for r in rows if r[0] not in done]
    print(f"{kind}: осталось {len(rows)}", flush=True)
    t0 = time.time()
    for i in range(0, len(rows), BATCH):
        part = rows[i:i + BATCH]
        try:
            vs = embed([(t or "")[:6000] for _, t in part])
        except Exception as e:  # noqa: BLE001 — туннель моргнул: ждём и идём дальше
            print("сбой:", str(e)[:80], flush=True)
            time.sleep(15)
            continue
        if len(vs) != len(part) or vs[0].shape[0] != 768:
            print("не та размерность — стоп", flush=True)
            break
        if side:
            ids += [p[0] for p in part]
            vecs += vs
            if (i // BATCH) % 40 == 0:
                np.savez(side_f, ids=np.array(ids), vecs=np.stack(vecs))
        else:
            with con:
                con.executemany("UPDATE docs SET emb=? WHERE id=? AND emb IS NULL", [(v.tobytes(), p[0]) for v, p in zip(vs, part)])
        if (i // BATCH) % 20 == 0:
            print(f"{i + len(part)}/{len(rows)}  {time.time() - t0:.0f} с", flush=True)
            if not side:   # 21.12 hub: сворачиваем WAL по ходу (PASSIVE — читателей не ждёт)
                con.execute("PRAGMA wal_checkpoint(PASSIVE)")
    if side and ids:
        np.savez(side_f, ids=np.array(ids), vecs=np.stack(vecs))
    print("готово", flush=True)


if __name__ == "__main__":
    main()

"""Замер поиска памяти на голосовых вопросах (21.12 opt, hub): время слов/векторов/всего, память процесса
на матрицу, что попадает в выдачу (факты/навыки против кода и вики). Только чтение: count_use=False.
Запуск: ALTRON_SELFTEST=1 venv/bin/python tools/memory_bench.py [--scale 500000]"""
from __future__ import annotations

import os
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core"))
import numpy as np  # noqa: E402

import brain  # noqa: E402

# (вопрос, какой вид памяти должен быть в первых трёх; None — любой, «-» — память не нужна)
Q = [
    ("где я живу", "fact"), ("куда я переехал", "fact"), ("куда я собираюсь поехать в марте", "fact"),
    ("сколько подписчиков у моего телеграм канала", "fact"), ("каким компьютером я пользуюсь", "fact"),
    ("про что мои ролики", "fact"), ("какой ролик я сейчас делаю", "fact"), ("я хорошо знаю питон", "fact"),
    ("какими соцсетями я пользуюсь", "fact"), ("сколько у меня места на диске", "fact"),
    ("как сделать uv развертку стен", "skill"), ("как уменьшить количество полигонов в блендере", "skill"),
    ("как написать текст диктора для исторического ролика", "skill"), ("как сделать резервную копию телефона", "skill"),
    ("как озвучить видео на узбекском", "skill"), ("как работают push уведомления", "skill"),
    ("как написать первую строку подписи", "skill"), ("как поставить hdri в блендере", "skill"),
    ("кто такой Амир Темур", None), ("что такое фотосинтез", None), ("столица Австралии", None),
    ("расскажи про линкор Айова", None), ("почему небо голубое", None),
    ("как в питоне отсортировать словарь по значению", None), ("что такое рекурсия", None),
    ("привет", "-"), ("который час", "-"),
]


def rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1 << 20)   # macOS: байты


def main() -> None:
    scale = int(sys.argv[sys.argv.index("--scale") + 1]) if "--scale" in sys.argv else 0
    brain.embed(["прогрев"], wait=5)
    r0 = rss_mb()
    t = time.time()
    with brain._lock, brain._db() as con:
        ids, mat = brain._emb_matrix(con)
    print(f"матрица: {mat.shape} {mat.nbytes / 1e6:.0f} МБ, сборка {time.time() - t:.2f} с, RSS {r0:.0f}→{rss_mb():.0f} МБ")
    if scale:
        n = int(scale * len(ids) / 314000)
        big = np.random.default_rng(1).standard_normal((n, mat.shape[1])).astype(np.float32)
        qv = brain.embed(["тест"], wait=5)[0]
        t = time.time()
        for _ in range(20):
            s = big @ qv
            np.argsort(-s)[:40]
        print(f"при {scale} записях: векторов ~{n}, {big.nbytes / 1e6:.0f} МБ, умножение+сортировка "
              f"{(time.time() - t) / 20 * 1000:.0f} мс")
    rows, bad = [], 0
    for q, want in Q:
        t0 = time.time()
        qv = brain.embed([q], wait=2)
        te = time.time() - t0
        t1 = time.time()
        fq = brain._fts_query(q)
        with brain._lock, brain._db() as con:
            if fq:
                try:
                    con.execute("SELECT d.id FROM docs_fts f JOIN docs d ON d.id=f.rowid WHERE docs_fts MATCH ? "
                                "ORDER BY bm25(docs_fts) LIMIT 40", (fq,)).fetchall()
                except Exception:  # noqa: BLE001
                    pass
            tf = time.time() - t1
            t2 = time.time()
            if qv:
                ids, mat = brain._emb_matrix(con, (), None, True)
                s = mat @ qv[0]
                np.argsort(-s)[:40]
            tv = time.time() - t2
        t3 = time.time()
        res = brain.search(q, k=6, count_use=False)
        ts = time.time() - t3
        kinds = [r["kind"] for r in res]
        ok = (not res) if want == "-" else (want is None or want in kinds[:3])
        bad += not ok
        rows.append((q, te, tf, tv, ts, kinds, ok))
        print(f"{'ок ' if ok else 'НЕТ'} {ts * 1000:5.0f} мс (вектор вопроса {te * 1000:4.0f}, слова {tf * 1000:4.0f}, "
              f"матрица {tv * 1000:4.0f}) {q[:42]:42} → {','.join(kinds)}")
    tt = sorted(r[4] for r in rows)
    print(f"\nвсего {len(rows)}: попало {len(rows) - bad}; поиск медиана {tt[len(tt) // 2] * 1000:.0f} мс, "
          f"90% {tt[int(len(tt) * .9)] * 1000:.0f} мс, макс {tt[-1] * 1000:.0f} мс; RSS {rss_mb():.0f} МБ")


if __name__ == "__main__":
    os.environ.setdefault("ALTRON_SELFTEST", "1")
    main()

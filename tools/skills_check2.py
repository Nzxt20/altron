"""Контрольные вопросы по сферам навыков: замер «до → после» (21.12.2026, круг 2 навыков; просьба хозяина: «обучай его…
всем нужным IT-сферам учи его» — а проверка нужна, чтобы это были знания, а не свалка).

Вопросы лежат в tools/skills_data/_check2/*.tsv: «вопрос<TAB>слаг» (несколько слагов через |), строка «# область: …»
задаёт сферу для следующих вопросов (иначе сфера = имя файла). Пишут их те же авторы, что и карточки; 20 на сферу.

  venv/bin/python tools/skills_check2.py --tag before            — замер: найден ли нужный навык (первые 2 места слоя навыков)
  venv/bin/python tools/skills_check2.py --tag after --prompt    — то же + попадает ли карточка в подсказку (altron.build_messages)
  venv/bin/python tools/skills_check2.py --compare before after  — таблица по сферам «до → после»
  … --only src-                                                  — только файлы, в имени которых есть эта строка
Итог каждого замера: reports/skills-check2-<tag>.tsv (сфера, вопрос, ждали, получили, найден, в подсказке).
Запускать через nice -n 19 и не одновременно с selftest/bench. Платных вызовов нет: модель не зовётся, только поиск.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("ALTRON_SELFTEST", "1")   # подсказка собирается без записи в журналы и без живых побочных действий
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "tools"))
DATA = ROOT / "tools" / "skills_data" / "_check2"
OUT = ROOT / "reports"


def questions(only: str = "") -> list[tuple[str, str, str]]:
    rows = []
    for p in sorted(DATA.glob("*.tsv")):
        if only and only not in p.name:
            continue
        area = p.stem
        for ln in p.read_text(encoding="utf-8").splitlines():
            if ln.startswith("#"):
                if "область:" in ln:
                    area = ln.split("область:", 1)[1].strip()
                continue
            if "\t" in ln:
                q, want = ln.split("\t", 1)
                rows.append((area, q.strip(), want.strip().lower().replace("ё", "е")))
    return rows


def _wait_owner() -> None:
    flag = ROOT / "cache" / "live.flag"
    while flag.exists() and time.time() - flag.stat().st_mtime < 120:
        time.sleep(20)


def measure(tag: str, only: str, prompt: bool) -> int:
    import brain
    brain._skill_build()
    names = {r[0]["source"]: r[0]["text"].split("\n", 1)[0].split(". ", 1)[0] for r in brain._SK["rows"]}
    build = None
    if prompt:
        import altron
        build = altron.build_messages
    import learn_skills   # слаг в файле (бывает транслитом) → слаг, под которым карточка лежит в базе
    alias = {c["raw"]: c["slug"] for c in learn_skills.collect()[0]}
    rows, lines, stat = questions(only), [], {}
    for i, (area, q, want) in enumerate(rows):
        if i % 20 == 0:
            _wait_owner()
        got = [h["source"] for h in brain.skills_for(q)]
        wants = [alias.get(learn_skills._slug(w), learn_skills._slug(w)) for w in want.split("|")]
        found = (not got) if want == "-" else any(w in got[:2] for w in wants)   # «-» — навык подставляться не должен
        inp = ""
        if build:
            try:
                txt = str(build(q))
                inp = "1" if any(names.get(w) and names[w] in txt for w in wants) else "0"
            except Exception as e:  # noqa: BLE001
                inp = f"ошибка {type(e).__name__}"
        s = stat.setdefault(area, [0, 0, 0])
        s[0] += 1
        s[1] += found
        s[2] += inp == "1"
        lines.append("\t".join((area, q, want, ",".join(got[:2]) or "—", "1" if found else "0", inp)))
    OUT.mkdir(exist_ok=True)
    (OUT / f"skills-check2-{tag}.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for area, (n, ok, pr) in sorted(stat.items()):
        print(f"{ok:3}/{n:<3} {('подсказка ' + str(pr) + '/' + str(n)) if prompt else '':18} {area}")
    tot = [sum(v[j] for v in stat.values()) for j in range(3)]
    print(f"Всего найдено {tot[1]} из {tot[0]}" + (f", в подсказке {tot[2]} из {tot[0]}" if prompt else "") + f". Сфер: {len(stat)}.")
    return 0


def _load(tag: str) -> dict[str, list[int]]:
    st: dict[str, list[int]] = {}
    for ln in (OUT / f"skills-check2-{tag}.tsv").read_text(encoding="utf-8").splitlines():
        f = ln.split("\t")
        s = st.setdefault(f[0], [0, 0, 0])
        s[0] += 1
        s[1] += f[4] == "1"
        s[2] += len(f) > 5 and f[5] == "1"
    return st


def compare(a: str, b: str) -> int:
    x, y = _load(a), _load(b)
    for area in sorted(set(x) | set(y)):
        p, q = x.get(area, [0, 0, 0]), y.get(area, [0, 0, 0])
        print(f"{p[1]:3}/{p[0]:<3} → {q[1]:3}/{q[0]:<3}  подсказка {q[2]:3}  {area}")
    sx, sy = [sum(v[j] for v in x.values()) for j in range(3)], [sum(v[j] for v in y.values()) for j in range(3)]
    print(f"Всего: {sx[1]}/{sx[0]} → {sy[1]}/{sy[0]}, в подсказке {sy[2]}/{sy[0]}.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="now")
    ap.add_argument("--only", default="")
    ap.add_argument("--prompt", action="store_true")
    ap.add_argument("--compare", nargs=2)
    a = ap.parse_args()
    return compare(*a.compare) if a.compare else measure(a.tag, a.only, a.prompt)


if __name__ == "__main__":
    sys.exit(main())

"""Навыки-карточки в память Альтрона (21.12.2026, просьба хозяина: «naviki: ui, uix, dizayner … i dobav ywo 500 navikov iz sebya»).

Навык = карточка «когда использовать → как делать по шагам → частые ошибки → как проверить результат».
Тексты лежат в читаемых файлах tools/skills_data/*.md (первая строка «# область: …», дальше карточки «### слаг»),
в базу попадают тем же путём, что навыки из core/skill_recipes.py: brain.add("skill", слаг, "навык слаг v1", текст).
Без векторов (как learn_wiki.py): навыки находит отдельный быстрый слой brain.skills_for (по словам, в памяти).

  venv/bin/python tools/learn_skills.py --plan     — только разобрать файлы: сколько карточек по областям, что забраковано
  venv/bin/python tools/learn_skills.py            — залить / долить (повторный запуск безопасен: готовое пропускается,
                                                     исправленная карточка заменяет старую)
  venv/bin/python tools/learn_skills.py --check    — вопросы из skills_data/_check.tsv: находится ли нужный навык, скорость
Запускать через nice -n 19 (живой Альтрон важнее): пока хозяин говорит (cache/live.flag моложе 120 с), заливка ждёт;
проверка зовёт локальную модель на втором Маке (ALTRON_BG_OLLAMA, по умолчанию 127.0.0.1:11435), если он отвечает.
Конспекты открытых источников (круг 2): те же карточки с необязательной строкой «src: URL (лицензия)» после when —
она попадает в текст как «Источник: …»; область таких файлов (src-*.md) называется «конспект <источник> (<лицензия>)».
Долить: добавить карточки в любой файл skills_data (или новый файл) и запустить без ключей.
Убрать всё залитое: sqlite — DELETE FROM docs WHERE id IN (SELECT doc_id FROM ledger WHERE origin LIKE 'skills-pack:%');
затем DELETE FROM ledger WHERE origin LIKE 'skills-pack:%'. Копия базы до заливки: memory/backups/brain.db.bak-1221skills.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
DATA = ROOT / "tools" / "skills_data"
CHECK = DATA / "_check.tsv"
TODAY = dt.date.today().isoformat()
LIMIT = 1190          # карточка должна лечь одним куском (brain.chunk режет на 1200)
TOOLS = {"resolve": "davinci-resolve", "ae": "after-effects", "blender": "blender", "unreal": "unreal-engine"}   # программа из старого слага
FIELDS = ("name", "keys", "desc", "when")
LISTS = {"steps": "## Как делать", "errors": "## Частые ошибки", "check": "## Как проверить"}


def _slug(s: str) -> str:
    return re.sub(r"[^\w]+", "-", s.lower().replace("ё", "е"), flags=re.U).strip("-")[:60]


def render(c: dict) -> str:
    out = [f"{c['name']}. {c['desc']}", f"Ключи: {c['keys']}", f"Область: {c['area']}", "## Когда использовать", c["when"]]
    if c.get("src"):   # конспект открытого источника: ссылка и лицензия едут в тексте карточки
        out.insert(3, f"Источник: {c['src']}")
    for key, head in LISTS.items():
        if c[key]:
            out += [head, *c[key]]
    return "\n".join(out)


def parse(path: Path) -> tuple[str, list[dict], list[str]]:
    """Файл → (область, карточки, замечания)."""
    txt = path.read_text(encoding="utf-8")
    m = re.search(r"^#\s*область:\s*(.+)$", txt, flags=re.M)
    area = m.group(1).strip() if m else path.stem
    cards, notes = [], []
    for block in re.split(r"^###\s+", txt, flags=re.M)[1:]:
        lines = block.strip().splitlines()
        c: dict = {"slug": _slug(lines[0]), "raw": _slug(lines[0]), "area": area, "file": path.name, "steps": [], "errors": [], "check": []}
        cur = None
        for ln in lines[1:]:
            ln = ln.rstrip()
            if not ln.strip():
                continue
            m = re.match(r"^(name|keys|desc|when|src|steps|errors|check):\s*(.*)$", ln)
            if m:
                cur = m.group(1)
                if cur in FIELDS or cur == "src":
                    c[cur] = m.group(2).strip()
                elif m.group(2).strip():
                    c[cur].append(m.group(2).strip())
            elif cur in LISTS:
                c[cur].append(ln.strip())
            elif cur in FIELDS:
                c[cur] = (c.get(cur, "") + " " + ln.strip()).strip()
        if c.get("name") and not re.search(r"[а-я]", c["slug"]) and re.search(r"[а-яё]", c["name"].lower()):
            tool = TOOLS.get(c["slug"].split("-")[0], "")   # слаг латиницей-транслитом → из русского названия (по нему идёт поиск)
            c["slug"] = _slug(c["name"])
            if tool and tool.split("-")[0] not in c["slug"]:
                c["slug"] = f"{tool}-{c['slug']}"[:60].strip("-")
        if path.stem == "hyperframes" and "hyperframes" not in c["slug"]:
            c["slug"] = f"{c['slug'][:48].strip('-')}-hyperframes"
        miss = [f for f in FIELDS if not c.get(f)] + (["steps"] if len(c["steps"]) < 3 else [])
        if miss or not c["slug"]:
            notes.append(f"{path.name}: «{lines[0][:50]}» — нет полей: {', '.join(miss) or 'слаг'} (пропущена)")
            continue
        cut = 0
        while len(render(c)) > LIMIT:   # не влезает одним куском — убираем хвосты списков, шаги не трогаем
            for key in ("check", "errors"):
                if len(c[key]) > 1:
                    c[key].pop()
                    cut += 1
                    break
            else:
                break
        if len(render(c)) > LIMIT:
            notes.append(f"{path.name}: {c['slug']} — длиннее {LIMIT} знаков даже после сокращения (пропущена)")
            continue
        if cut:
            notes.append(f"{path.name}: {c['slug']} — сокращена на {cut} пункт(а), чтобы лечь одним куском")
        cards.append(c)
    return area, cards, notes


def collect() -> tuple[list[dict], list[str]]:
    cards, notes, seen, names = [], [], {}, {}
    for p in sorted(DATA.glob("*.md")):
        if p.name.startswith("_"):
            continue
        _, cs, ns = parse(p)
        notes += ns
        for c in cs:
            nm = " ".join(sorted(set(re.findall(r"\w{4,}", c["name"].lower()))))
            if c["slug"] in seen:
                notes.append(f"{p.name}: слаг {c['slug']} уже есть в {seen[c['slug']]} (дубль пропущен)")
                continue
            if nm and nm in names:
                notes.append(f"{p.name}: «{c['name']}» повторяет название из {names[nm]} (дубль пропущен)")
                continue
            seen[c["slug"]] = p.name
            names[nm] = p.name
            cards.append(c)
    return cards, notes


def save_asks(cards: list[dict]) -> int:
    """skills_data/_asks/*.tsv («слаг<TAB>фраза; фраза…» — как о навыке спросят простыми словами) → memory/skill_asks.json.
    В текст карточки не идут (место), а в индекс слоя навыков попадают: brain._skill_build читает этот файл."""
    import json
    alias = {c["raw"]: c["slug"] for c in cards} | {c["slug"]: c["slug"] for c in cards}
    out: dict[str, str] = {}
    for p in sorted((DATA / "_asks").glob("*.tsv")):
        for ln in p.read_text(encoding="utf-8").splitlines():
            if "\t" in ln and not ln.startswith("#"):
                slug, phrases = ln.split("\t", 1)
                slug = alias.get(_slug(slug))
                if slug:
                    out[slug] = (out.get(slug, "") + "; " + phrases.strip()).strip("; ")
    (ROOT / "memory" / "skill_asks.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    return len(out)


def _wait_owner() -> None:
    """Хозяин сейчас разговаривает с Альтроном (core/voice_asr.py трогает cache/live.flag) — не мешаем."""
    flag = ROOT / "cache" / "live.flag"
    while flag.exists() and time.time() - flag.stat().st_mtime < 120:
        time.sleep(20)


def _bg_ollama(brain) -> None:
    """Фоновые вызовы локальной модели — на второй Мак, если он на связи; общий адрес в core не трогаем."""
    import os
    import httpx
    url = os.environ.get("ALTRON_BG_OLLAMA", "http://127.0.0.1:11435")
    try:
        httpx.get(f"{url}/api/tags", timeout=2).raise_for_status()
        brain.OLLAMA = url
    except Exception:  # noqa: BLE001 — кабель выдернули или второй Мак уснул: остаёмся на основном
        pass


def load(cards: list[dict]) -> dict:
    import brain
    brain.embed = lambda texts: None   # без векторов: поиск по смыслу читает все векторы на каждый вопрос
    con = sqlite3.connect(brain.DB, timeout=60)
    have: dict[str, list] = {}   # слаг → [(текст, origin)] того, что уже лежит
    for src, text, origin in con.execute("SELECT d.source, d.text, COALESCE(l.origin, '') FROM docs d LEFT JOIN ledger l ON l.doc_id=d.id "
                                         "WHERE d.kind='skill'"):
        have.setdefault(src, []).append((text, origin))
    con.close()
    st = {"new": 0, "same": 0, "replaced": 0, "foreign": 0, "gone": 0}
    now = {c["slug"] for c in cards}
    for src, old in have.items():   # карточку убрали из файлов или переименовали — её старая запись из этого набора уходит
        if src not in now and old and all(o.startswith("skills-pack:") for _, o in old):
            brain.drop_source("skill", src)
            st["gone"] += 1
    for i, c in enumerate(cards):
        if i % 25 == 0:
            _wait_owner()
        text, old = render(c), have.get(c["slug"], [])
        if any(not o.startswith("skills-pack:") for _, o in old):   # навык с таким именем завёл сам хозяин/Альтрон — не трогаем
            st["foreign"] += 1
            continue
        if any(t == text for t, _ in old):
            st["same"] += 1
            continue
        if old:   # карточку исправили в файле — старая версия уходит
            brain.drop_source("skill", c["slug"])
            st["replaced"] += 1
        n = brain.add("skill", c["slug"], f"навык {c['slug']} v1", text, origin=f"skills-pack:{c['area']}:{TODAY}")
        if n and not old:
            st["new"] += 1
    return st


def check() -> int:
    import brain
    rows = [ln.split("\t") for ln in CHECK.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    _bg_ollama(brain)
    ok, times, fast = 0, [], []
    if hasattr(brain, '_skill_build'):
        brain._skill_build()
    for q, want in rows:
        _wait_owner()
        want = want.strip().replace('ё', 'е')
        t0 = time.perf_counter()
        sk = brain.skills_for(q) if hasattr(brain, "skills_for") else []
        fast.append((time.perf_counter() - t0) * 1000)
        t0 = time.perf_counter()
        hits = brain.search(q, k=6, count_use=False)
        times.append((time.perf_counter() - t0) * 1000)
        got = [h["source"] for h in hits if h["kind"] == "skill"]
        good = (not sk) if want == "-" else any(w in got[:2] for w in want.split("|"))
        ok += good
        print(f"{'✔' if good else '✘'} {q[:58]:58} → {(got[0] if got else '—')[:44]:44} {times[-1]:6.0f} мс" +
              ("" if good else f"   ждали: {want}"))
    times.sort()
    print(f"\nНайдено {ok} из {len(rows)}. Полный поиск: среднее {sum(times) / len(times):.0f} мс, медиана {times[len(times) // 2]:.0f} мс, "
          f"худшее {times[-1]:.0f} мс. Слой навыков: среднее {sum(fast) / len(fast):.1f} мс, худшее {max(fast):.1f} мс.")
    return 0 if ok == len(rows) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--asks", action="store_true", help="только пересобрать memory/skill_asks.json, базу не трогать")
    a = ap.parse_args()
    if a.asks:
        print(f"Разговорные формулировки: для {save_asks(collect()[0])} карточек.")
        return 0
    if a.check:
        return check()
    cards, notes = collect()
    areas: dict[str, int] = {}
    for c in cards:
        areas[c["area"]] = areas.get(c["area"], 0) + 1
    for k, v in sorted(areas.items(), key=lambda x: -x[1]):
        print(f"{v:4}  {k}")
    print(f"{len(cards):4}  всего карточек, областей: {len(areas)}")
    for n in notes:
        print("  !", n)
    if a.plan:
        return 0
    st = load(cards)
    print(f"Разговорные формулировки: для {save_asks(cards)} карточек (memory/skill_asks.json).")
    print(f"В базе: новых {st['new']}, заменено {st['replaced']}, уже было {st['same']}, убрано устаревших {st['gone']}, занято чужим навыком {st['foreign']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

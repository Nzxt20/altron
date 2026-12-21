"""Манифесты автономных операторов (как operator/agent manifests в OpenJarvis/moltis).

Файлы memory/operators/<имя>.yaml:
  name: ценовой разведчик
  goal: Проверь цены конкурентов на iPhone 17 и скажи, если упали больше чем на 5%
  schedule: каждый день в 10:00        # любая фраза расписания tasks_sched
  payload: agent                        # agent | command | script
  limits: {max_steps: 15, quiet: true}
«мои операторы» — список и статус; «включи оператора X» — ставит задачу в расписание; «выключи оператора X».
«создай оператора X: <цель> <расписание>» — манифест из фразы.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "memory" / "operators"
LIST = re.compile(r"^(мои операторы|операторы|список операторов)\??$", re.I)
ON = re.compile(r"^включи оператора\s+(?P<x>.+)$", re.I)
OFF = re.compile(r"^(выключи|останови) оператора\s+(?P<x>.+)$", re.I)
NEW = re.compile(r"^создай оператора\s+(?P<x>[^:]{2,40}):\s*(?P<g>.+?)\s+(?P<s>(?:каждый|каждые|каждое|по будням|по \w+ам|ежедневно)\b.*)$", re.I)


def _p(name: str) -> Path:
    return DIR / (re.sub(r"[^\wё-]+", "-", name.lower()).strip("-")[:40] + ".yaml")


def load() -> list[dict]:
    out = []
    for p in sorted(DIR.glob("*.yaml")):
        try:
            d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            d["_file"] = str(p)
            out.append(d)
        except yaml.YAMLError:
            pass
    return out


def find(name: str) -> dict | None:
    n = name.lower().strip()
    ops = load()
    # 21.12 nb #130: сначала точное имя, потом единственное по началу/подстроке (от 3 букв); иначе — нет
    for pick in (lambda x: x == n, lambda x: x.startswith(n), lambda x: n in x):
        hit = [o for o in ops if pick(str(o.get("name", "")).lower())]
        if len(hit) == 1 and (len(n) >= 3 or str(hit[0].get("name", "")).lower() == n):
            return hit[0]
        if len(hit) > 1:
            return None
    return None


def enable(o: dict) -> str:
    import tasks_sched
    pay = o.get("payload", "agent")
    phrase = f"задача {o.get('schedule', 'каждый день в 10:00')} {('агент: ' if pay == 'agent' else 'скрипт: ' if pay == 'script' else '')}{o['goal']}"
    t = tasks_sched.parse(phrase)
    if not t:
        return f"Не понял расписание «{o.get('schedule')}»."
    t["operator"] = o["name"]
    if any(x.get("operator") == o["name"] for x in tasks_sched.load()):   # 21.12 nb #130: второй раз — не дублируем
        return f"Оператор «{o['name']}» уже включён."
    r = tasks_sched.add(t)
    o["enabled"] = True
    _save(o)
    return f"Оператор «{o['name']}» включён. {r}"


def disable(o: dict) -> str:
    import tasks_sched
    with tasks_sched._lock:
        items = tasks_sched.load()
        keep = [t for t in items if t.get("operator") != o["name"]]
        tasks_sched.save(keep)
    o["enabled"] = False
    _save(o)
    return f"Оператор «{o['name']}» выключен (снял {__import__('ru_plural').pl(len(items) - len(keep), 'задачу', 'задачи', 'задач')})."


def _save(o: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    f = Path(o.pop("_file", "") or _p(o["name"]))
    f.write_text(yaml.safe_dump(o, allow_unicode=True, sort_keys=False), encoding="utf-8")


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if LIST.match(t):
        ops = load()
        return "\n".join(f"• {o.get('name')} — {o.get('goal', '')[:80]} ({o.get('schedule', '')}; {'вкл' if o.get('enabled') else 'выкл'})"
                         for o in ops) or "Операторов нет. Пример: «создай оператора цены: проверь цены на iPhone каждый день в 10:00»."
    m = NEW.match(t)
    if m:
        o = {"name": m.group("x").strip(), "goal": m.group("g").strip(), "schedule": m.group("s").strip(), "payload": "agent",
             "limits": {"max_steps": 15}}
        _save(dict(o))
        return f"Манифест оператора «{o['name']}» создан ({_p(o['name']).name}). Включить: «включи оператора {o['name']}»."
    m = ON.match(t)
    if m:
        o = find(m.group("x"))
        return enable(o) if o else "Такого оператора нет."
    m = OFF.match(t)
    if m:
        o = find(m.group("x"))
        return disable(o) if o else "Такого оператора нет."
    return None

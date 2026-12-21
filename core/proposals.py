"""Единый список «на одобрение»: всё, что Альтрон сделал бы сам, но ждёт «да».

Источники: факты на подтверждении (режим «только подтверждённые» и карантин недоверенных), черновики навыков
(новые и улучшенные ночью), слияния сущностей, события из писем, импорт памяти (превью).
«что на одобрение» → нумерованный список; «одобри 1, 3» / «одобри все» / «отклони 2».
Ночью memory_tidy пишет итог проактивного прогона: сделано + этот список (reports/proactive-<дата>.md), утром — в брифинг.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAP = ROOT / "cache" / "proposals.json"
LIST = re.compile(r"^(что на одобрение|что ждёт одобрения|что ждет одобрения|предложения|список на одобрение)\??$", re.I)
ACT = re.compile(r"^(?P<v>одобри|прими|примени|отклони|отклонить|откажи)\s+(?P<n>все|[\d ,и]+)$", re.I)


def collect() -> list[dict]:
    out = []
    try:
        import brain
        for i, f in enumerate(brain.pending()):
            out.append({"kind": "fact", "id": f["text"], "text": f"факт: {f['text']} (источник: {f.get('source', '?')})"})
    except Exception:  # noqa: BLE001
        pass
    try:
        import skill_recipes as S
        for d in S.drafts():
            out.append({"kind": "skill", "id": d["slug"], "text": f"навык {d['slug']}: {d['why']}"})
    except Exception:  # noqa: BLE001
        pass
    try:
        import entities
        for a, b in entities.merge_candidates():
            out.append({"kind": "merge", "id": f"{a}|{b}", "text": f"слить «{b}» в «{a}» (похоже, одно и то же)"})
    except Exception:  # noqa: BLE001
        pass
    try:
        import memory_io
        p = memory_io.pending_import()
        if p:
            out.append({"kind": "import", "id": p["path"], "text": f"импорт памяти из {p['path']}: {p['summary']}"})
    except Exception:  # noqa: BLE001
        pass
    try:
        evs = json.loads((ROOT / "cache" / "mail_events_pending.json").read_text(encoding="utf-8"))
        out.append({"kind": "mail_events", "id": "mail", "text": f"добавить {len(evs)} событий из письма в Календарь"})
    except (OSError, ValueError):
        pass
    return out


def listing() -> str:
    items = collect()
    SNAP.parent.mkdir(parents=True, exist_ok=True)
    SNAP.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    if not items:
        return "На одобрении ничего нет."
    return "На одобрение:\n" + "\n".join(f"{i}. {x['text']}" for i, x in enumerate(items, 1)) + \
        "\nСкажите «одобри 1, 3», «одобри все» или «отклони 2»."


def _do(x: dict, yes: bool) -> str:
    k = x["kind"]
    if k == "fact":
        import brain
        return brain.resolve_pending(x["id"], yes)
    if k == "skill":
        import skill_recipes as S
        return S.apply_draft(x["id"]) if yes else S.reject_draft(x["id"])
    if k == "merge":
        import entities
        a, b = x["id"].split("|", 1)
        return entities.merge(a, b) if yes else entities.not_same(a, b)
    if k == "import":
        import memory_io
        return memory_io.confirm_import() if yes else memory_io.cancel_import()
    if k == "mail_events":
        import mail_index
        if yes:
            return mail_index.add_pending_events()
        mail_index.PEND.unlink(missing_ok=True)
        return "события из письма отклонены"
    return "?"


def act(verb: str, nums: str) -> str:
    try:
        items = json.loads(SNAP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        items = collect()
    yes = verb.lower().startswith(("одобр", "прим"))
    idx = range(1, len(items) + 1) if nums.strip().lower() == "все" else [int(n) for n in re.findall(r"\d+", nums)]
    res = []
    for i in idx:
        if 1 <= i <= len(items):
            try:
                res.append(f"{i}: {_do(items[i - 1], yes)}")
            except Exception as e:  # noqa: BLE001
                res.append(f"{i}: ошибка {str(e)[:80]}")
    SNAP.unlink(missing_ok=True)
    return "\n".join(res) or "Нет таких номеров. Скажите «что на одобрение»."


def report(done: list[str]) -> Path:
    items = collect()
    p = ROOT / "reports" / f"proactive-{dt.date.today()}.md"
    p.parent.mkdir(exist_ok=True)
    p.write_text(f"# Проактивный прогон {dt.datetime.now():%F %H:%M}\n\n## Сделано\n" + "\n".join(f"- {d}" for d in done) +
                 "\n\n## На одобрение\n" + ("\n".join(f"{i}. {x['text']}" for i, x in enumerate(items, 1)) or "ничего") + "\n",
                 encoding="utf-8")
    return p


def morning_line() -> str:
    n = len(collect())
    return f"На одобрении {__import__('ru_plural').pl(n, 'пункт', 'пункта', 'пунктов')} — скажите «что на одобрение»." if n else ""


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if LIST.match(t):
        return listing()
    m = ACT.match(t)
    if m and SNAP.exists():
        return act(m.group("v"), m.group("n"))
    return None

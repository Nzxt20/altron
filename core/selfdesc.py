"""Самоописание Альтрона для агентов и людей (03.12.2026, круг 3: fid 499): команды и инструменты со схемами.

    catalog()        → [{name, kind, about, input_schema, output_schema, examples}] — инструменты tools.py (их JSON-схемы),
                       команды модулей jx (вход — фраза, выход — текст; примеры — из docstring «…»)
    write()          → docs/commands.json (для внешних агентов/шлюза: GET /v1/models видит модели, этот файл — умения)
    command          → «опиши свои команды» (сколько и каких), «схема команды <имя>», «обнови описание команд»
"""
from __future__ import annotations

import importlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "commands.json"
TEXT_OUT = {"type": "string", "description": "ответ по-русски; ошибки — текстом, без исключений"}
ASK_OUT = {"type": "string", "description": "может быть вопросом «да/нет» — действие выполнится после подтверждения"}


def _jx_modules() -> list[str]:
    try:
        import jx
        return list(jx.ORDER)
    except Exception:  # noqa: BLE001
        return []


def catalog() -> list[dict]:
    rows: list[dict] = []
    try:
        import tools
        for s in tools.SPECS:
            rows.append({"name": s.name, "kind": "tool", "about": s.description, "input_schema": s.parameters,
                         "output_schema": ASK_OUT if s.requires_confirmation else TEXT_OUT, "risk": s.risk,
                         "examples": []})
    except Exception:  # noqa: BLE001
        pass
    for m in _jx_modules():
        try:
            mod = importlib.import_module(m)
        except Exception:  # noqa: BLE001
            continue
        doc = (mod.__doc__ or "").strip()
        ex = list(dict.fromkeys(re.findall(r"«([^»]{3,70})»", doc)))[:10]
        rows.append({"name": m, "kind": "command", "about": doc.splitlines()[0] if doc else m,
                     "input_schema": {"type": "object", "properties": {"phrase": {"type": "string"}}, "required": ["phrase"]},
                     "output_schema": ASK_OUT if re.search(r"«да»|guard\.ask|после «да»", doc) else TEXT_OUT,
                     "examples": ex})
    return rows


def write() -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(catalog(), ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT)
    return OUT


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip().lower().strip(" .!?")
    if re.match(r"^(опиши свои команды|самоописание|какие у тебя команды и инструменты)$", t):
        c = catalog()
        tl = sum(1 for x in c if x["kind"] == "tool")
        return (f"У меня {tl} инструментов для мозга и {len(c) - tl} модулей команд. "
                "Полное описание со схемами — «обнови описание команд» (docs/commands.json).")
    m = re.match(r"^схема (команды|инструмента) (\S+)$", t)
    if m:
        x = next((r for r in catalog() if r["name"].lower() == m.group(2)), None)
        if not x:
            return "Такой команды нет. Скажите «опиши свои команды»."
        return json.dumps({k: x[k] for k in ("name", "about", "input_schema", "output_schema", "examples")},
                          ensure_ascii=False, indent=1)[:1500]
    if re.match(r"^обнови описание команд$", t):
        return f"Описание обновлено: {write()} ({len(catalog())} записей)."
    return None


def selftest() -> bool:
    c = catalog()
    return bool(c) and all("input_schema" in r and "output_schema" in r for r in c) and command("как дела") is None

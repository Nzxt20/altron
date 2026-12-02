"""Обучение хозяина и документация (02.12.2026): «что ты умеешь нового», «научи меня пользоваться <темой>»,
«уроки альтрона», «как устроены другие джарвисы». Справка собирается из docstring модулей — она всегда свежая.
Сборник сценариев: docs/ГИД.md пишется командой «обнови гид».
"""
from __future__ import annotations

import importlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
TOPICS = {   # тема (как скажет хозяин) → модуль
    "агент": "agent_kit", "задач": "orchestra", "фон": "orchestra", "команда агентов": "orchestra",
    "цел": "plans", "проект": "plans", "ноч": "plans", "учёб": "plans", "рефлекс": "plans",
    "деньг": "life", "расход": "life", "здоров": "life", "сон": "life", "курс": "life", "поездк": "life", "встреч": "life",
    "игр": "life", "навык": "skillbook", "модел": "model_router", "лимит": "model_router", "характер": "persona",
    "персон": "persona", "диагност": "diagnose", "ошибк": "diagnose", "туннел": "deploy", "24/7": "deploy",
    "картин": "media", "видео": "media", "музык": "media", "3d": "media", "воркфлоу": "workflows", "событ": "events",
    "хук": "events", "шлюз": "gateway", "mcp": "mcp_client", "интент": "intent_embed", "калькул": "assistant_pro",
    "контакт": "assistant_pro", "план дня": "assistant_pro", "автоном": "assistant_pro", "реквизит": "assistant_pro",
}
ALL = ["agent_kit", "orchestra", "plans", "life", "skillbook", "model_router", "persona", "diagnose", "deploy", "media",
       "assistant_pro", "workflows", "events", "gateway", "mcp_client", "intent_embed"]


def _phrases(mod: str) -> list[str]:
    try:
        doc = importlib.import_module(mod).__doc__ or ""
    except Exception:  # noqa: BLE001
        return []
    return list(dict.fromkeys(re.findall(r"«([^»]{3,60})»", doc)))


def lesson(topic: str) -> str | None:
    t = topic.lower()
    mod = next((m for k, m in TOPICS.items() if k in t), None)
    if not mod:
        return None
    ph = _phrases(mod)
    try:
        first = (importlib.import_module(mod).__doc__ or "").strip().splitlines()[0]
    except Exception:  # noqa: BLE001
        first = ""
    return f"{first}\nПопробуйте сказать: " + "; ".join(f"«{p}»" for p in ph[:8]) if ph else first or None


def whats_new() -> str:
    rows = []
    for m in ALL:
        ph = _phrases(m)
        if ph:
            rows.append(f"• {ph[0]}")
    return "Что я умею нового (скажите «научи меня <тема>» — объясню подробнее):\n" + "\n".join(rows[:16])


def write_guide() -> Path:
    DOCS.mkdir(parents=True, exist_ok=True)
    out = ["# Гид по Альтрону: что сказать, чтобы…", ""]
    for m in ALL:
        try:
            doc = (importlib.import_module(m).__doc__ or "").strip()
        except Exception:  # noqa: BLE001
            continue
        out += [f"## {doc.splitlines()[0] if doc else m}", ""] + [f"- «{p}»" for p in _phrases(m)] + [""]
    p = DOCS / "ГИД.md"
    p.write_text("\n".join(out), encoding="utf-8")
    return p


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip().lower().strip(" .!?")
    try:   # круг 3: курс по агентам, обзор архитектуры проекта, каталог AI
        import knowledge
        r = knowledge.command(text, state)
        if r is not None:
            return r
    except Exception:  # noqa: BLE001
        pass
    if re.match(r"^(что (ты )?(умеешь|научился) нового|что нового умеешь|новые возможности|уроки альтрона)$", t):
        return whats_new()
    m = re.match(r"^(научи меня|объясни как пользоваться|как пользоваться|урок про|урок по) (.+)$", t)
    if m:
        return lesson(m.group(2))
    if re.match(r"^обнови гид$", t):
        return f"Гид обновлён: {write_guide()}."
    if re.match(r"^(как устроены другие (джарвисы|ассистенты)|разбор архитектур|что ты взял у других джарвисов)$", t):
        p = DOCS / "jarvis-architectures.md"
        try:
            txt = p.read_text(encoding="utf-8")
        except OSError:
            return "Разбора пока нет."
        heads = re.findall(r"^### (.+)$", txt, re.M)
        return f"Разобрал 31 репозиторий Jarvis-ассистентов. Главные приёмы по темам: {', '.join(heads)}. Полный текст: {p}."
    return None


def selftest() -> bool:
    return bool(lesson("агентов")) and command("как дела") is None and bool(whats_new()) and lesson("абракадабра") is None

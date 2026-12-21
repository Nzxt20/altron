"""Можно ли сейчас грузить офлайн-мозг (Ollama qwen3:8b, ~5,7 ГБ на Mac с 16 ГБ).

config.yaml → offline_brain: false — днём при живом интернете локальную модель не грузим вообще
(запасным остаётся облако). Разрешено только ночью (1–7 ч) и когда интернета реально нет.
"""
from __future__ import annotations

import time
from pathlib import Path

CFG_FILE = Path(__file__).resolve().parent.parent / "config" / "config.yaml"
_cache: dict = {"mtime": 0.0, "on": True}


def enabled() -> bool:
    try:
        m = CFG_FILE.stat().st_mtime
        if m != _cache["mtime"]:
            import yaml
            cfg = yaml.safe_load(CFG_FILE.read_text(encoding="utf-8")) or {}
            _cache.update(mtime=m, on=bool(cfg.get("offline_brain", True)))
    except Exception:  # noqa: BLE001
        pass
    return _cache["on"]


_KEYS = {"t": 0.0, "on": True}


def has_cloud() -> bool:
    """03.12 brain: есть ли хоть один облачный ключ (Anthropic/Groq/Gemini/OpenAI/OpenRouter/FreeLLMAPI). Кэш 30 с."""
    if time.time() - _KEYS["t"] < 30:
        return _KEYS["on"]
    on = False
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import claude_fast
        cfg = CFG_FILE.parent
        on = bool(claude_fast.key()) or any(
            (cfg / f).exists() and (cfg / f).read_text().strip()
            for f in ("groq.key", "gemini.key", "openai.key", "openrouter.key", "freellmapi.key"))
    except Exception:  # noqa: BLE001
        on = True   # не знаем — ведём себя как раньше
    _KEYS.update(t=time.time(), on=on)
    return on


def allowed() -> bool:
    if enabled() or 1 <= time.localtime().tm_hour < 7:
        return True
    if not has_cloud():   # 03.12 brain: ключей нет совсем — Ollama единственный мозг, и днём тоже
        return True
    try:
        import netwatch
        # 21.12 opt: быстрый сторож голоса видит «сети нет» раньше флага главного сторожа (5–15 с) — офлайн-мозг сразу
        return netwatch.is_offline() or netwatch.egress_down()
    except Exception:  # noqa: BLE001
        return False


def check() -> None:
    """Бросает RuntimeError, если офлайн-мозг сейчас выключен — вызывающий уйдёт в свой запасной путь."""
    if not allowed():
        raise RuntimeError("офлайн-мозг выключен (offline_brain: false)")

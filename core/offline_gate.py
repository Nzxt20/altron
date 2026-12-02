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


def allowed() -> bool:
    if enabled() or 1 <= time.localtime().tm_hour < 7:
        return True
    try:
        import netwatch
        return netwatch.is_offline()
    except Exception:  # noqa: BLE001
        return False


def check() -> None:
    """Бросает RuntimeError, если офлайн-мозг сейчас выключен — вызывающий уйдёт в свой запасной путь."""
    if not allowed():
        raise RuntimeError("офлайн-мозг выключен (offline_brain: false)")

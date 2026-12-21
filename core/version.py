"""Версия Альтрона — один источник правды: файл VERSION в корне."""
from __future__ import annotations

import re
from pathlib import Path

_FILE = Path(__file__).resolve().parent.parent / "VERSION"


def full() -> str:
    try:
        return _FILE.read_text(encoding="utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0"


def short() -> str:
    """«3.0.0» → «3.0», «3.1.2» → «3.1.2»."""
    v = full()
    return v[:-2] if v.endswith(".0") and v.count(".") == 2 else v


ASK = re.compile(r"^(а\s+|скажи,?\s+|слушай,?\s+)?(как\w*|котор\w*)\s+(у\s+тебя\s+|у\s+вас\s+|тво\w+\s+|ваш\w*\s+)?верси\w*"
                 r"(\s+(у\s+тебя|у\s+вас|альтрона|ты|программ\w*))?\s*[?!.]*$|"
                 r"^(а\s+)?(ты|вы)\s+(как\w*|котор\w*)\s+верси\w*\s*[?!.]*$|"
                 r"^(what'?s|what is)\s+your\s+version\s*\??$|^(versiyang|versiyangiz)\s+qanaqa\s*\??$", re.I)


def answer(text: str) -> str | None:
    t = (text or "").strip()
    if ASK.match(t):
        return f"Альтрон {short()}."
    return None

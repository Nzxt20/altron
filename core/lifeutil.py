"""Общие мелочи для модулей life_plus, world, prayer, thinking, knowledge (круг 3, 03.12.2026).

Память — memory/<имя> (в тестах подменяется MEMDIR), мозг — llm(), сеть — get() (через security.safe_get).
Всё подменяется в selftest: U.llm = fake, U.get = fake, U.MEMDIR = tmp.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEMDIR: Path | None = None
CFGDIR: Path | None = None
STATE_TTL = 30 * 60


def mem() -> Path:
    if MEMDIR:
        return MEMDIR
    try:
        import altron as A
        return Path(A.MEM)
    except Exception:  # noqa: BLE001
        return ROOT / "memory"


def cfg() -> Path:
    return CFGDIR or ROOT / "config"


def load(name: str, default):
    try:
        return json.loads((mem() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(name: str, data) -> None:
    p = mem() / name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def write_text(rel: str, text: str, base: Path | None = None) -> Path:
    p = (base or mem()) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(p)
    return p


def llm(system: str, user: str, max_tokens: int = 900, chain: str = "notes") -> str | None:
    if os.environ.get("ALTRON_SELFTEST"):
        return None
    try:
        import open_brain
        text, _m = open_brain.chat(chain, [{"role": "system", "content": system},
                                           {"role": "user", "content": user}], max_tokens=max_tokens)
        return (text or "").strip() or None
    except Exception:  # noqa: BLE001
        return None



def parse_json(text: str | None):
    if not text:
        return None
    try:
        import llm_pool
        return llm_pool.parse_json(text)
    except Exception:  # noqa: BLE001
        m = re.search(r"[\[{].*[\]}]", text, re.S)
        try:
            return json.loads(m.group(0)) if m else None
        except ValueError:
            return None


def get(url: str, **kw):
    """Внешний GET только через security.safe_get."""
    import security
    kw.setdefault("timeout", 8)
    return security.safe_get(url, **kw)


def wrap(text: str, source: str = "web") -> str:
    try:
        import security
        return security.wrap_external(text, source)
    except Exception:  # noqa: BLE001
        return str(text)


def short(t: str, n: int = 700) -> str:
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[: n - 1] + "…"


def alive(state: dict, key: str, ttl: int = STATE_TTL) -> dict | None:
    s = state.get(key)
    if isinstance(s, dict) and time.time() - s.get("ts", 0) < ttl:
        return s
    state.pop(key, None)
    return None


def key_file(name: str) -> str:
    """Ключ из config/<name>.key; пусто — ключа нет."""
    try:
        return (cfg() / name).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def num(s: str) -> float | None:
    s = s.lower().replace(" ", " ").strip()
    m = re.match(r"^(-?\d(?:[\d\s]*\d)?(?:[.,]\d+)?)(?:\s*(тысяч\w*|тыс\.?|миллион\w*|млн\.?|млрд\.?|миллиард\w*)|([кk])\b)?", s)
    if not m and re.match(r"[а-яё]", s):   # 21.12 r3: «полтора миллиона», «сто тысяч» словами → None
        try:
            import web_plus
            s2 = web_plus._words_to_digits(s)
            if s2 != s and re.match(r"\d", s2):
                return num(s2)
        except Exception:  # noqa: BLE001
            pass
    if not m:   # 21.12 bug-hunt: «к» только слитно — «500 к отпуску» было 500 000
        return None
    v = float(re.sub(r"\s", "", m.group(1)).replace(",", "."))
    u = m.group(2) or m.group(3) or ""
    if u.startswith(("тыс", "к", "k")):
        v *= 1_000
    elif u.startswith(("миллиард", "млрд")):
        v *= 1_000_000_000
    elif u.startswith(("мил", "млн")):
        v *= 1_000_000
    return v


def fmt(v: float, unit: str = "сум") -> str:
    return f"{v:,.0f}".replace(",", " ") + (" " + unit if unit else "")


def norm(text: str) -> str:
    return (text or "").strip().lower().replace("ё", "е").rstrip(" .!")


def log(kind: str, **kw) -> None:
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def open_url(url: str) -> None:
    if os.environ.get("ALTRON_SELFTEST"):
        return
    import subprocess
    subprocess.Popen(["open", url])


CITIES = {  # город (основа слова) → (lat, lon, IATA, название)
    "ташкент": (41.3111, 69.2797, "TAS", "Ташкент"), "самарканд": (39.6542, 66.9597, "SKD", "Самарканд"),
    "бухар": (39.7681, 64.4556, "BHK", "Бухара"), "наманган": (40.9983, 71.6726, "NMA", "Наманган"),
    "андижан": (40.7821, 72.3442, "AZN", "Андижан"), "ферган": (40.3842, 71.7843, "FEG", "Фергана"),
    "нукус": (42.4531, 59.6103, "NCU", "Нукус"), "урген": (41.55, 60.6333, "UGC", "Ургенч"),
    "термез": (37.2242, 67.2783, "TMJ", "Термез"), "карши": (38.86, 65.79, "KSQ", "Карши"),
    "стамбул": (41.0082, 28.9784, "IST", "Стамбул"), "дубай": (25.2048, 55.2708, "DXB", "Дубай"),
    "москв": (55.7558, 37.6173, "MOW", "Москва"), "алматы": (43.2389, 76.8897, "ALA", "Алматы"),
    "астан": (51.1694, 71.4491, "NQZ", "Астана"), "баку": (40.4093, 49.8671, "GYD", "Баку"),
    "тбилиси": (41.7151, 44.8271, "TBS", "Тбилиси"), "бишкек": (42.8746, 74.5698, "FRU", "Бишкек"),
    "душанбе": (38.5598, 68.787, "DYU", "Душанбе"), "пекин": (39.9042, 116.4074, "PEK", "Пекин"),
    "сеул": (37.5665, 126.978, "ICN", "Сеул"), "дели": (28.6139, 77.209, "DEL", "Дели"),
    "бангкок": (13.7563, 100.5018, "BKK", "Бангкок"), "лондон": (51.5072, -0.1276, "LON", "Лондон"),
    "париж": (48.8566, 2.3522, "PAR", "Париж"), "берлин": (52.52, 13.405, "BER", "Берлин"),
    "нью-йорк": (40.7128, -74.006, "NYC", "Нью-Йорк"), "джидда": (21.4858, 39.1925, "JED", "Джидда"),
    "медин": (24.5247, 39.5692, "MED", "Медина"), "куала": (3.139, 101.6869, "KUL", "Куала-Лумпур"),
    "токио": (35.6762, 139.6503, "TYO", "Токио"), "мекк": (21.3891, 39.8579, "JED", "Мекка"),
}


def city(text: str):
    low = norm(text)
    for k, v in CITIES.items():
        if k in low:
            return v
    return None

"""Стенд погоды и мирового времени (hub 21.12).
Фаза 1 (до сторожа): записываем ответы open-meteo для нужных городов — только чтение погоды, без мозга.
Фаза 2: _egress включён, httpx.get отдаёт записанное, промах → ошибка сети (проверка честного «не знаю»).
Модули импортированы под ALTRON_SELFTEST=1 (их DRY остаётся включён); на время вызова env-флаг снимаем, иначе weather_say молчит."""
import os, sys  # noqa: E401 — сторож первым делом: ничего наружу, ни одного настоящего действия
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests/audit2112"), str(ROOT / "core")]
os.environ["ALTRON_SELFTEST"] = "1"
import _egress  # noqa: E402
_egress.install()
FIX = Path(__file__).resolve().parent / "fixtures"
import datetime as dt
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

os.chdir(ROOT)
os.environ["ALTRON_SELFTEST"] = "1"
import httpx  # noqa: E402

import datetime as _dt  # noqa: E402
import json  # noqa: E402


def _key(url, params):
    return url + "?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))


def _shift(text):
    """Записанный прогноз сдвигаем так, чтобы первый день был сегодня (заготовка не стареет)."""
    try:
        j = json.loads(text)
        d = j.get("daily") or {}
        first = _dt.date.fromisoformat(d["time"][0])
    except Exception:  # noqa: BLE001 — геокодер и прочее — как есть
        return text
    delta = _dt.date.today() - first
    for k, v in d.items():
        if isinstance(v, list):
            d[k] = [(_dt.date.fromisoformat(x[:10]) + delta).isoformat() + x[10:] if isinstance(x, str) and re.match(r"\d{4}-\d\d-\d\d", x) else x
                    for x in v]
    return json.dumps(j)


CACHE = {k: (v[0], _shift(v[1]).encode()) for k, v in json.loads((FIX / "openmeteo.json").read_text(encoding="utf-8")).items()}
import live_tools as L  # noqa: E402,F401

PHRASES = [
    ("погода завтра", ["завтра"], None),
    ("какая погода сейчас", ["сейчас|сегодня|градус|°"], None),
    ("будет дождь вечером", ["^(Дожд|Дождя)"], None),
    ("нужен ли зонт завтра", ["зонт|дожд|осадк"], None),
    ("во сколько закат", ["\\d{1,2}:\\d{2}"], None),
    ("во сколько рассвет завтра", ["\\d{1,2}:\\d{2}"], None),
    ("ertaga havo qanday", ["ertaga"], None),
    ("bugun havo qanday", ["bugun|hozir"], None),
    ("погода в Самарканде на выходные", ["самарканд", "выходн"], None),
    ("погода в Самарканде завтра", ["самарканд", "завтра"], None),
    ("какая погода в Бухаре", ["бухар"], None),
    ("сколько градусов на улице", ["минус|плюс|ноль|градус"], None),
    ("холодно сегодня?", ["минус|плюс|ноль|холод|тепл"], None),
    ("погода в Москве", ["москв"], None),
    ("погода в Лондоне завтра", ["лондон", "завтра"], None),
    ("погода на 10 дней", [], "honest"),
    ("погода в Хогвартсе", [], "honest"),
]

def play_get(url, *a, params=None, **k):
    hit = CACHE.get(_key(url, params))
    if hit is None:
        raise httpx.ConnectError("стенд: нет записи")
    return httpx.Response(hit[0], content=hit[1], request=httpx.Request("GET", url))


httpx.get = play_get
SPAWNED = []
_RealPopen = subprocess.Popen


class _NoProc(_RealPopen):
    def __init__(self, args, *a, **k):
        if isinstance(args, (list, tuple)) and args and str(args[0]).endswith("pgrep"):
            return super().__init__(args, *a, **k)
        SPAWNED.append(str(args)[:80])
        raise PermissionError("стенд: запуск процессов запрещён")


subprocess.Popen = _NoProc
import altron as A  # noqa: E402


def hm(tz):
    return "TZ:" + tz


TIME = [
    ("который час в Лондоне", [hm("Europe/London")]),
    ("сколько времени в Нью-Йорке", [hm("America/New_York")]),
    ("время в Токио", [hm("Asia/Tokyo")]),
    ("который час в Дубае", [hm("Asia/Dubai")]),
    ("разница с Москвой", ["2 час|два час"]),
    ("какая разница во времени с Лондоном", ["5 час|пять час"]),
    ("когда в Нью-Йорке будет 9 утра", ["19:00"]),
    ("сколько сейчас в Стамбуле", [hm("Europe/Istanbul")]),
    ("Londonda soat necha", [hm("Europe/London")]),
    ("который час", ["TZ:Asia/Tashkent"]),
    ("какое сегодня число", [str(dt.date.today().day)]),
    ("какой сегодня день недели", ["понедельник"]),
]
FILLER = re.compile(r"^(конечно|хорошо|итак|давайте|смотрите|сейчас посмотрю|секунду|ладно|albatta)\b", re.I)
res = []


def ask(q):
    os.environ.pop("ALTRON_SELFTEST", None)
    t0 = time.time()
    try:
        r = str(A.handle(q))
    except Exception as e:  # noqa: BLE001
        r = f"ОШИБКА {e!r}"
    finally:
        os.environ["ALTRON_SELFTEST"] = "1"
    return " ".join(r.split()), time.time() - t0


for q, words, kind in PHRASES:
    flat, sec = ask(q)
    if kind == "honest":
        ok = bool(re.search(r"(?i)не знаю|не могу|нет данных|только на|не нашёл|не нашел|не найден|до \d+ дн|не умею|такого города", flat))
    else:
        ok = all(re.search(w, flat, re.I) for w in words) and sec <= 1.0 and not FILLER.search(flat) \
            and not flat.startswith(("ОШИБКА", "Не смог", "Мозг"))
    res.append((ok, q, f"{sec:.2f}s «{flat[:150]}»"))
def time_ok(w, flat):
    if not w.startswith("TZ:"):
        return re.search(w, flat, re.I)
    now = dt.datetime.now(ZoneInfo(w[3:]))
    for h, m in re.findall(r"(\d{1,2}):(\d{2})", flat):
        got = now.replace(hour=int(h), minute=int(m))
        if abs((got - now).total_seconds()) < 180:
            return True
    return False


for q, words in TIME:
    flat, sec = ask(q)
    ok = any(time_ok(w, flat) for w in words) and sec <= 1.0 and not FILLER.search(flat) and not flat.startswith(("ОШИБКА", "Мозг"))
    res.append((ok, q, f"{sec:.2f}s ждал={words} «{flat[:130]}»"))
for o, q, n in res:
    print("✅" if o else "❌", q, "—", n)
print(f"ИТОГО {sum(o for o, _, _ in res)}/{len(res)}; процессы {SPAWNED}; наружу {len(_egress.attempts)}")

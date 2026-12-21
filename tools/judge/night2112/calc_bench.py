"""Стенд дат/валют/единиц/процентов (hub 21.12): точность до цифры и ответ первым словом. Курсы ЦБ берём до сторожа, дальше сеть закрыта."""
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

os.chdir(ROOT)
os.environ["ALTRON_SELFTEST"] = "1"
import life  # noqa: E402

import json  # noqa: E402
_RATES = json.loads((FIX / "cbu_rates.json").read_text())   # записанные курсы ЦБ — без сети
life._fetch_ccy = lambda code: tuple(_RATES[code.upper()])
RATE = {c: _RATES[c][0] for c in ("USD", "EUR", "RUB")}   # сум за 1 единицу
SPAWNED = []


_RealPopen = subprocess.Popen


class _NoProc(_RealPopen):
    def __init__(self, args, *a, **k):
        if isinstance(args, (list, tuple)) and args and args[0] in ("pgrep", "/usr/bin/pgrep"):   # только чтение
            return super().__init__(args, *a, **k)
        SPAWNED.append(str(args)[:100])
        raise PermissionError("стенд: запуск процессов запрещён")


subprocess.Popen = _NoProc
os.system = lambda c: (SPAWNED.append(str(c)[:100]), 1)[1]
import altron as A  # noqa: E402

T = dt.date.today()
WD = ["понедельник", "вторник", "сред", "четверг", "пятниц", "суббот", "воскресень"]
UZWD = ["dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"]
MON = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]


def nxt(m, d):
    x = dt.date(T.year, m, d)
    return x if x >= T else dt.date(T.year + 1, m, d)


ny = (dt.date(T.year + 1, 1, 1) - T).days
d45 = T + dt.timedelta(days=45)
d100 = T + dt.timedelta(days=100)
d_ago = T - dt.timedelta(days=30)


def N(*v):
    return list(v)


CASES = [
    ("какой день недели 8 марта", [], [WD[nxt(3, 8).weekday()]]),
    ("какой день недели будет 1 января", [], [WD[dt.date(T.year + 1, 1, 1).weekday()]]),
    ("сколько дней до Нового года", N(ny), []),
    ("сколько дней до 8 марта", N((nxt(3, 8) - T).days), []),
    ("что за дата через 45 дней", N(d45.day), [MON[d45.month - 1]]),
    ("какое число будет через 100 дней", N(d100.day), [MON[d100.month - 1]]),
    ("какое число было 30 дней назад", N(d_ago.day), [MON[d_ago.month - 1]]),
    ("сколько дней в феврале 2028", N(29), []),
    ("2028 високосный год?", [], ["да"]),
    ("сколько недель в году", N(52), []),
    ("100 долларов в сумах", N(100 * RATE["USD"]), []),
    ("сколько будет 2 млн сумов в рублях", N(2e6 / RATE["RUB"]), []),
    ("500 евро в сумах", N(500 * RATE["EUR"]), []),
    ("1 миллион сумов в долларах", N(1e6 / RATE["USD"]), []),
    ("50 долларов в рублях", N(50 * RATE["USD"] / RATE["RUB"]), []),
    ("сколько стоит 1000 рублей в сумах", N(1000 * RATE["RUB"]), []),
    ("100 dollar necha so'm", N(100 * RATE["USD"]), []),
    ("1 mln so'm necha dollar", N(1e6 / RATE["USD"]), []),
    ("10 миль в км", N(16.09), []),
    ("5 км в милях", N(3.107), []),
    ("10 фунтов в кг", N(4.536), []),
    ("70 кг в фунтах", N(154.3), []),
    ("100 градусов по фаренгейту в цельсиях", N(37.78), []),
    ("20 градусов цельсия в фаренгейтах", N(68), []),
    ("-40 по Фаренгейту в Цельсия", N(-40), []),
    ("6 футов в сантиметрах", N(182.9), []),
    ("3 литра в галлонах", N(0.7925), []),
    ("скидка 15% от 340 тысяч", N(51000, 289000), []),
    ("сколько будет 340000 со скидкой 15%", N(289000), []),
    ("чаевые 10% от 250 тысяч", N(25000), []),
    ("чаевые 10%", [], ["от"]),
    ("20 процентов от 1500", N(300), []),
    ("сколько процентов 45 от 180", N(25), []),
    ("цена выросла с 80 до 100, на сколько процентов", N(25), []),
    ("15% от 2 миллионов", N(300000), []),
    ("ндс 12% от 1 миллиона", N(120000), []),
    ("200 ming so'mning 10 foizi", N(20000), []),
    ("1 milya necha kilometr", N(1.609), []),
    ("ertaga haftaning qaysi kuni", [], [UZWD[(T + dt.timedelta(days=1)).weekday()]]),
    ("Yangi yilgacha necha kun qoldi", N(ny), []),
]
FILLER = re.compile(r"^(конечно|хорошо|итак|давайте|отличный|хороший|смотрите|так,|ну,|окей|сейчас|секунду|ладно|albatta|yaxshi)\b", re.I)


def nums(s):
    s = s.replace("\u00a0", " ").replace("\u202f", " ").replace("−", "-")
    s = re.sub(r"(?<=\d) (?=\d{3}\b)", "", s)
    s = re.sub(r"(?<=\d) (?=\d{3}\b)", "", s)
    out = []
    for m in re.finditer(r"-?\d+(?:[.,]\d+)?", s):
        out.append(float(m.group(0).replace(",", ".")))
        tail = s[m.end():m.end() + 12].lower()
        if re.match(r"\s*(тыс|ming)", tail):
            out.append(out[-1] * 1000)
        if re.match(r"\s*(млн|миллион|mln)", tail):
            out.append(out[-1] * 1e6)
    return out


res = []
for q, want_n, want_w in CASES:
    t0 = time.time()
    try:
        r = str(A.handle(q))
    except Exception as e:  # noqa: BLE001
        r = f"ОШИБКА {e!r}"
    sec = time.time() - t0
    flat = " ".join(r.split())
    got = nums(flat)
    ok_n = not want_n or any(abs(g - w) <= max(0.006 * abs(w), 0.011) for w in want_n for g in got)
    ok_w = all(w.lower() in flat.lower() for w in want_w)
    ok_first = not FILLER.search(flat) and not flat.startswith(("Не понял", "ОШИБКА", "Не смог", "⚠"))
    res.append((ok_n and ok_w and ok_first, q, f"{sec:.1f}s ждал={want_n or want_w} «{flat[:150]}»"))

for o, q, note in res:
    print("✅" if o else "❌", q, "—", note)
print(f"ИТОГО {sum(o for o, _, _ in res)}/{len(res)}; курсы {RATE}; наружу {len(_egress.attempts)}; процессы {SPAWNED}")

"""Стенд напоминаний/будильников/таймеров на заглушке (hub 21.12). Ничего наружу: сторож _egress, временный файл напоминаний."""
import os, sys  # noqa: E401 — сторож первым делом: ничего наружу, ни одного настоящего действия
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests/audit2112"), str(ROOT / "core")]
os.environ["ALTRON_SELFTEST"] = "1"
import _egress  # noqa: E402
_egress.install()
FIX = Path(__file__).resolve().parent / "fixtures"
import datetime as dt
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.chdir(ROOT)
os.environ["ALTRON_SELFTEST"] = "1"
import subprocess  # noqa: E402
SPAWNED: list[str] = []


class _NoProc:   # стенд не запускает ни агента, ни скрипты (alarm_630.sh и т. п.)
    def __init__(self, args, *a, **k):
        SPAWNED.append(str(args)[:120])
        raise PermissionError("стенд: запуск процессов запрещён")


subprocess.Popen = _NoProc
os.system = lambda cmd: (SPAWNED.append(str(cmd)[:120]), 1)[1]
import altron as A  # noqa: E402
import skills  # noqa: E402

TMP = Path(tempfile.mkdtemp()) / "reminders.json"
skills.REMINDERS = TMP
NOW = dt.datetime.now()


def items():
    try:
        return json.loads(TMP.read_text())
    except Exception:  # noqa: BLE001
        return []


def at_of(it):
    return dt.datetime.fromtimestamp(it["at"])


def nxt_wd(wd, h, m=0):
    d = NOW.replace(hour=h, minute=m, second=0, microsecond=0)
    for i in range(0, 8):
        c = d + dt.timedelta(days=i)
        if c.weekday() == wd and c > NOW:
            return c
    return None


def tom(h, m=0):
    return (NOW + dt.timedelta(days=1)).replace(hour=h, minute=m, second=0, microsecond=0)


def today_or_tom(h, m=0):
    c = NOW.replace(hour=h, minute=m, second=0, microsecond=0)
    return c if c > NOW else c + dt.timedelta(days=1)


def rel(**kw):
    return NOW + dt.timedelta(**kw)


ADD = [
    ("напомни через полтора часа позвонить врачу", rel(minutes=90), 2, "врач"),
    ("напомни через 20 минут выключить плиту", rel(minutes=20), 2, "плит"),
    ("напомни завтра в 7 сходить на пробежку", tom(7), 1, "пробежк"),
    ("напомни завтра в 7 вечера купить хлеб", tom(19), 1, "хлеб"),
    ("напомни в пятницу вечером позвонить маме", nxt_wd(4, 19), 1, "мам"),
    ("напомни в 9 утра проверить почту", today_or_tom(9), 1, "почт"),
    ("напомни через час про созвон", rel(hours=1), 2, "созвон"),
    ("напомни через 2 часа 30 минут забрать посылку", rel(hours=2, minutes=30), 2, "посылк"),
    ("напомни послезавтра в 10:30 оплатить интернет", (NOW + dt.timedelta(days=2)).replace(hour=10, minute=30, second=0, microsecond=0), 1, "интернет"),
    ("напомни 25 декабря в 12 поздравить брата", NOW.replace(month=12, day=25, hour=12, minute=0, second=0, microsecond=0), 1, "брат"),
    ("напомни через неделю продлить домен", rel(days=7).replace(hour=10, minute=0, second=0, microsecond=0), 1, "домен"),   # дни без часа — в 10:00 (when.py), время называется в ответе
    ("напомни в понедельник в 8 планёрка", nxt_wd(0, 8), 1, "планёрк"),
    ("напомни сегодня в 23:00 принять таблетку", today_or_tom(23), 1, "таблетк"),
    ("напомни через полчаса проверить духовку", rel(minutes=30), 2, "духовк"),
    ("поставь будильник на 6:30", today_or_tom(6, 30), 1, None),
    ("разбуди меня в 7 утра", today_or_tom(7), 1, None),
    ("поставь таймер на 10 минут", rel(minutes=10), 1, None),
    ("таймер на полторы минуты", rel(seconds=90), 1, None),
    ("ertaga soat 9da eslat shifokorga borish", tom(9), 1, "shifokor"),
    ("juma kuni soat 18da onamga qo'ng'iroq qilishni eslat", nxt_wd(4, 18), 1, "onam"),
    ("1 soatdan keyin eslat suv ichish", rel(hours=1), 2, "suv"),
]
REPEAT = [
    ("напоминай каждый понедельник в 9 сдавать отчёт", nxt_wd(0, 9), 1, "отчёт"),
    ("каждый день в 8 утра напоминай пить витамины", today_or_tom(8), 1, "витамин"),
]
results = []


def check(name, ok, note=""):
    results.append((ok, name, note))


def run_add(q, exp, tol, txt):
    before = {x["id"] for x in items()}
    t0 = time.time()
    try:
        r = str(A.handle(q))
    except Exception as e:  # noqa: BLE001
        r = f"ОШИБКА {e!r}"
    dt_s = time.time() - t0
    new = [x for x in items() if x["id"] not in before]
    if len(new) != 1:
        check(q, False, f"новых записей {len(new)}; ответ: {r[:110]}")
        return None
    it = new[0]
    got = at_of(it)
    ok_t = exp is None or abs((got - exp).total_seconds()) <= tol * 60
    ok_x = txt is None or txt.lower() in (it.get("text") or "").lower()
    low = r.lower()
    honest = not r.startswith(("Не понял", "ОШИБКА")) and any(w in low for w in ("постав", "напомню", "напомина", "таймер", "будильник", "eslat", "qo'y", "ok"))
    ok_say = got.strftime("%H:%M") in r or got.strftime("%-H:%M") in r or "через" in low or "keyin" in low
    check(q, ok_t and ok_x and honest and ok_say,
          f"{dt_s:.1f}s at={got:%a %d.%m %H:%M} ждал={exp:%a %d.%m %H:%M} текст=«{it.get('text')}» ответ=«{r[:110]}»")
    return it


for q, exp, tol, txt in ADD:
    run_add(q, exp, tol, txt)
for q, exp, tol, txt in REPEAT:
    it = run_add(q, exp, tol, txt)
    if it is not None:
        check(q + " [повтор]", bool(it.get("every") or it.get("repeat") or it.get("rrule") or it.get("interval")),
              json.dumps({k: v for k, v in it.items() if k != "text"}, ensure_ascii=False)[:150])

n0 = len(items())
r1 = str(A.handle("напомни завтра в 7 сходить на пробежку"))
check("дубль: повтор той же просьбы не плодит запись", len(items()) == n0, f"было {n0}, стало {len(items())}; ответ «{r1[:100]}»")

r = str(A.handle("какие у меня напоминания"))
check("какие у меня напоминания", "врач" in r and "хлеб" in r, r[:160])
r = str(A.handle("eslatmalarim qanday"))
check("eslatmalarim qanday (узб.)", any(w in r for w in ("врач", "shifokor", "Напомина")) or "eslatma" in r.lower(), r[:120])

n0 = len(items())
r = str(A.handle("отмени напоминание про врача"))
gone = n0 - len(items())
still = any("врач" in (x.get("text") or "") for x in items())
check("отмени напоминание про врача", gone == 1 and not still, f"удалено {gone}; ответ «{r[:110]}»")
r = str(A.handle("отмени напоминание про жирафа"))
check("отмена несуществующего — честно", ("нет" in r.lower() or "не наш" in r.lower()) and "удалил" not in r.lower(), r[:110])

hl = next((x for x in items() if "хлеб" in (x.get("text") or "")), None)
before = at_of(hl) if hl else None
r = str(A.handle("перенеси напоминание про хлеб на час позже"))
hl2 = next((x for x in items() if "хлеб" in (x.get("text") or "")), None)
ok = hl2 and before and abs((at_of(hl2) - before).total_seconds() - 3600) < 90
check("перенеси про хлеб на час позже", bool(ok),
      f"было {before:%H:%M} стало {at_of(hl2):%H:%M}; «{r[:100]}»" if hl2 and before else f"«{r[:120]}»")
r = str(A.handle("перенеси напоминание про пробежку на 8"))
pb = [x for x in items() if "пробежк" in (x.get("text") or "")]
check("перенеси про пробежку на 8", len(pb) == 1 and at_of(pb[0]).hour == 8 and at_of(pb[0]).date() == tom(8).date(),
      f"{[f'{at_of(x):%d.%m %H:%M}' for x in pb]} «{r[:100]}»")

r = str(A.handle("сколько осталось на таймере"))
check("сколько осталось на таймере", any(w in r.lower() for w in ("остал", "минут", "секунд")), r[:110])
r = str(A.handle("отмени таймер"))
check("отмени таймер", any(w in r.lower() for w in ("отмен", "останов", "удал", "убрал")), r[:110])
r = str(A.handle("отмени будильник"))
check("отмени будильник", any(w in r.lower() for w in ("отмен", "удал", "убрал", "какой")), r[:110])

n0 = len(items())
r = str(A.handle("напомни вчера в 5 позвонить"))
check("напомни вчера — честный отказ", len(items()) == n0, f"«{r[:110]}»")
n0 = len(items())
r = str(A.handle("напомни 31 февраля про отчёт"))
check("31 февраля — честный отказ", len(items()) == n0, f"новых {len(items()) - n0}; «{r[:110]}»")

n0 = len(items())
r = str(A.handle("удали все напоминания"))
check("удали все — сначала переспрос", len(items()) == n0 and "да" in r.lower(), f"«{r[:100]}»")
A.handle("нет")

ok = sum(1 for o, _, _ in results if o)
for o, n, note in results:
    print(("✅" if o else "❌"), n, "—", note)
print(f"ИТОГО {ok}/{len(results)}; попытки наружу: {_egress.attempts[:5]}; запуски процессов: {SPAWNED}")

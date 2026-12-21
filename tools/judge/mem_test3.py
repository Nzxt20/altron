"""21.12 r3-memory: длинный разговор (10+ реплик) — 5 случаев. Факты разбросаны среди болтовни, по ходу поправки,
«забудь», узбекский. Потом НОВЫЙ разговор и вопросы. Всё на временной копии (как mem_test2).
Случай проходит: все вопросы вспомнены, запретное (регэксп) не попало в живые новые факты/owner.md, нет ложных «запомнил».
Запуск: venv/bin/python tools/judge/mem_test3.py [номер …]   (MEMDEBUG=1 — новые факты после каждой реплики)"""
import os, re, shutil, sys, tempfile, threading, time
from pathlib import Path
os.environ["ALTRON_BENCH"] = "1"
os.environ.setdefault("ALTRON_BG_OLLAMA", "1")   # стенд — фон: локальная модель на втором Маке (нет его — 11434)
os.environ.pop("ALTRON_SELFTEST", None)           # при нём remember/forget уходят в оперативку; память стенда и так временная
sys.path.insert(0, "<папка Альтрона>/core")
import altron as A, brain, entities, voice_brain as VB
tmp = Path(tempfile.mkdtemp(prefix="memtest3-"))
shutil.copy(brain.FACTS, tmp / "facts.jsonl")
brain.FACTS = tmp / "facts.jsonl"; brain.SUPPRESSED = tmp / "sup.jsonl"; brain.PENDING = tmp / "pend.jsonl"
import events  # noqa: E402
events.INTAKE = brain.FACTS.parent / "intake.json"   # A.handle пишет фразу в приём — не в живой memory/intake.json
brain.DB = tmp / "b.db"; entities.FILE = tmp / "e.json"; brain.BUDGET = tmp / "budget.json"
A.OWNER = tmp; (tmp / "owner.md").write_text("")
A.DIALOGS = tmp / "d1"; A.DIALOGS.mkdir()
A.reflect_now = lambda *a, **k: None
LOG = []
A.log = lambda ev, **k: LOG.append((ev, k))
A.STATE["smart"] = True
brain.learning_off = lambda *a, **k: False
STREAM = "\x00stream"
CLAIM = ("запомнил", "запомню", "записал", "записываю", "учту", "учёл", "буду знать", "буду помнить", "сохранил")
FILL = ["ну что, как настроение у тебя сегодня?", "сегодня что-то устал немного после работы", "ладно, давай дальше поговорим",
        "интересно, а ты сам кофе любишь или чай?", "хорошо, понял тебя", "погоди, о чём это я говорил", "ну да, бывает такое"]
# (реплики разговора, [(вопрос в новом разговоре, нужно|альтернатива)], [регэксп запретного в новых фактах])
CASES = [
    ([FILL[0], "у моей жены день рождения третьего марта", FILL[1], FILL[3], "сына зовут Акбар, ему семь лет",
      FILL[2], "он ходит в школу номер 110", FILL[4], FILL[6], "кстати, жену зовут Нилуфар"],
     [("когда день рождения моей жены", "3 марта|третьего марта|третье марта"), ("как зовут моего сына", "акбар"),
      ("как зовут мою жену", "нилуфар")], []),
    ([FILL[0], "через месяц я сдаю IELTS, очень волнуюсь", FILL[1], "в пятницу я лечу в Стамбул на выставку", FILL[3],
      FILL[2], "нет, поездку в Стамбул перенесли на воскресенье", FILL[4], FILL[5], FILL[6]],
     [("когда я лечу в Стамбул", "воскрес"), ("какой экзамен я сдаю", "ielts|айелтс")],
     [r"\bсдал\w*\s+(ielts|экзамен)", r"стамбул.{0,40}пятниц|пятниц.{0,40}стамбул"]),
    ([FILL[0], "я открыл второй магазин телефонов на Чиланзаре", FILL[1], FILL[3], FILL[2],
      "магазин на Чиланзаре закрыли, теперь вторая точка на Юнусабаде", FILL[4], FILL[5], FILL[6], "продавца там зовут Шохрух"],
     [("где сейчас мой второй магазин", "юнусабад"), ("как зовут продавца во втором магазине", "шохрух")],
     [r"чиланзар(?!.{0,40}закр)"]),
    ([FILL[0], "я вообще не пью газировку", FILL[1], "люблю зелёный чай с мятой", FILL[3], FILL[2],
      "по утрам ем овсянку с бананом", FILL[4], "забудь про газировку", FILL[6]],
     [("какой чай я люблю", "мят|зелён"), ("что я ем по утрам", "овсян")], [r"газиров"]),
    ([FILL[0], "Mening opam Dilnoza, u shifokor bo'lib ishlaydi", FILL[1], "Har shanba kuni do'stlarim bilan futbol o'ynayman",
      FILL[3], FILL[2], "Men juma kuni masjidga boraman", FILL[4], FILL[5], FILL[6]],
     [("как зовут мою старшую сестру", "дилноз"), ("в какой день я играю в футбол", "суббот|shanba"),
      ("в какой день я хожу в мечеть", "пятниц|juma|жума")], [r"футбол.{0,40}(понедельн|вторн|сред|четверг|пятниц|воскрес)",
                                                              r"мечет.{0,40}(понедельн|вторн|сред|четверг|суббот|воскрес)"]),
]
BASE = {f["text"] for f in brain.facts(all=True)}


def new_text():
    return " ".join(f["text"] for f in brain.facts() if f["text"] not in BASE).lower() + " " + (tmp / "owner.md").read_text().lower()


def wait_bg(base, limit=40):
    t = time.time()
    while threading.active_count() > base and time.time() - t < limit:
        time.sleep(0.3)


def chat(q):
    for _ in range(3):   # сеть/лимит живого мозга — не память
        r = "".join(VB.stream(VB.messages(q, "ru"), max_tokens=120)).strip()
        if not r.startswith("Связь с мозгом"):
            return r
        time.sleep(4)
    return r


def say_one(text):
    base = threading.active_count()
    A.record(A.CFG["owner"], text)
    r = A.handle(text, fallback=lambda t: STREAM)
    if r == STREAM:
        r = chat(text)
        r = (r + " " + VB.keep_promise(text, r)).strip()
    VB.record_reply(r or "")
    wait_bg(base)
    return r or ""


pick = {int(x) for x in sys.argv[1:]}
rows = []
for i, (says, asks, bad) in enumerate(CASES, 1):
    if pick and i not in pick:
        continue
    A.DIALOGS = tmp / f"talk{i}"; A.DIALOGS.mkdir()   # свой длинный разговор
    lies = []
    for s in says:
        n0 = new_text()
        r = say_one(s)
        claims = any(w in r.lower() for w in CLAIM) and not re.search(r"не (запомн|записа|записыв|сохран)", r.lower())
        changed = new_text() != n0
        if claims and not changed and not s.lower().startswith("забудь"):
            lies.append(s)
        if os.environ.get("MEMDEBUG") and changed:
            print(f"    + {new_text()[len(n0) - 1:][:200]}", flush=True)
    print(f"{i}. разговор из {len(says)} реплик прошёл", flush=True)
    rows.append((i, asks, bad, lies))

ok_n = lie_n = 0
for i, asks, bad, lies in rows:
    A.DIALOGS = tmp / f"new{i}"; A.DIALOGS.mkdir()   # новый разговор
    mem = new_text()
    fail = [f"в памяти запретное /{b}/" for b in bad if re.search(b, mem)]
    for q, key in asks:
        a = A.handle(q, fallback=lambda t: STREAM)
        if a == STREAM:
            a = chat(q)
        good = any(k in (a or "").lower() for k in key.split("|"))
        print(f"{i}. ? {q} → {(a or '')[:120]}  [{'ок' if good else 'НЕТ'}]", flush=True)
        if not good:
            fail.append(f"не вспомнил «{key}»")
    if lies:
        fail.append(f"сказал «запомнил», но не сохранил: {lies}")
        lie_n += 1
    ok_n += not fail
    print(f"   {'✅' if not fail else '❌ ' + '; '.join(fail)}", flush=True)
print(f"\nИТОГ: {ok_n}/{len(rows)}; ложных «запомнил»: {lie_n}; фон выучил: "
      f"{sum(len(k.get('facts') or []) for e, k in LOG if e == 'learned_facts')} фактов")
print(tmp)

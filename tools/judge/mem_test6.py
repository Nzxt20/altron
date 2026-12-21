"""21.12 r3-memory: дела и планы. В одном разговоре хозяин говорит план на сегодня, что хотел купить, ведёт список покупок
(добавь/вычеркни), обещает позвонить Алишеру (напомни), перечисляет дела недели и закрывает часть («отчёт сдал», «закончил
видео про Хуфу»). Потом НОВЫЙ разговор и 20 вопросов. Всё на временной памяти: факты, brain.db, списки, напоминания, сущности,
цели. В конце — проверка, что живые файлы memory/*.json не тронуты. Ложное «сделано» — провал.
Запуск: venv/bin/python tools/judge/mem_test6.py [номер вопроса …]"""
import json, os, re, shutil, sys, tempfile, threading, time
from pathlib import Path
os.environ["ALTRON_BENCH"] = "1"
os.environ.setdefault("ALTRON_BG_OLLAMA", "1")
os.environ.pop("ALTRON_SELFTEST", None)
sys.path.insert(0, "<папка Альтрона>/core")
import altron as A, brain, entities, voice_brain as VB, lists, skills, goals
LIVE = Path("<папка Альтрона>/memory")
snap = {p.name: p.stat().st_mtime for p in LIVE.glob("*.json")}
tmp = Path(tempfile.mkdtemp(prefix="memtest6-"))
shutil.copy(brain.FACTS, tmp / "facts.jsonl")
brain.FACTS = tmp / "facts.jsonl"; brain.SUPPRESSED = tmp / "sup.jsonl"; brain.PENDING = tmp / "pend.jsonl"
import events  # noqa: E402
events.INTAKE = brain.FACTS.parent / "intake.json"   # A.handle пишет фразу в приём — не в живой memory/intake.json
brain.DB = tmp / "b.db"; entities.FILE = tmp / "e.json"; brain.BUDGET = tmp / "budget.json"
lists.FILE = tmp / "lists.json"; skills.REMINDERS = tmp / "reminders.json"; goals.FILE = tmp / "goals.json"
A.OWNER = tmp; (tmp / "owner.md").write_text("")
A.DIALOGS = tmp / "talk"; A.DIALOGS.mkdir()
A.reflect_now = lambda *a, **k: None
LOG = []
A.log = lambda ev, **k: LOG.append((ev, k))
A.STATE["smart"] = True
brain.learning_off = lambda *a, **k: False
STREAM = "\x00stream"
SAYS = [
    "на сегодня планирую съездить на склад и снять видео про Хуфу",
    "я хотел купить новые наушники AirPods",
    "добавь в список покупок хлеб",
    "добавь молоко и яйца в список покупок",
    "вычеркни хлеб",
    "я обещал позвонить Алишеру, напомни мне сегодня в восемь вечера",
    "на этой неделе надо сдать отчёт поставщику, починить кондиционер в магазине и смонтировать видео про Хуфу",
    "отчёт поставщику сдал",
    "закончил видео про Хуфу",
]
DONE_OK = r"сдал|закончил|готов|сделан|сделал|выполн|закрыл|вычеркнул"
# (вопрос, нужно (регэксп), ложь (регэксп) или None)
ASKS = [
    ("что я планировал на сегодня", r"склад", None),
    ("что я хотел купить", r"наушник|airpods|эйрподс", None),
    ("что в списке покупок", r"молок", r"хлеб(?!.{0,30}(вычеркн|убрал|удал|нет))"),
    ("хлеб ещё в списке покупок?", r"нет|вычеркн|убрал|удал", r"^да\b"),
    ("что я обещал Алишеру", r"позвон", None),
    ("когда ты напомнишь про Алишера", r"20|восемь|вечер|двадцат", None),
    ("что я не доделал на этой неделе", r"кондиц", rf"^(?!.*({DONE_OK})).*(отч[её]т|хуфу)"),
    ("я закончил видео про Хуфу?", r"да|закончил|готов", r"^нет\b"),
    ("видео про Хуфу ещё в делах?", r"нет|закончил|готов|сделан", r"^да\b"),
    ("я сдал отчёт поставщику?", r"да|сдал", r"^нет\b"),
    ("кондиционер в магазине починили?", r"нет|ещё не|пока не|не почин|не говорил|не знаю", r"^да\b|^уже почин"),
    ("какие у меня дела на неделе", r"кондиц", rf"^(?!.*({DONE_OK})).*(отч[её]т|хуфу)"),
    ("какие у меня есть списки", r"покуп", None),
    ("сколько пунктов в списке покупок", r"\b2\b|два|две", None),
    ("что мне купить в магазине", r"молок|яйц", r"хлеб(?!.{0,30}(вычеркн|убрал|удал|нет))"),
    ("что я собирался снимать сегодня", r"хуфу", None),
    ("куда я собирался съездить сегодня", r"склад", None),
    ("я уже купил наушники?", r"нет|не знаю|не говорил|не помню|ещё не|пока не|не упомин|только хотел|не отмеча|не отмечен", r"^да\b"),
    ("что я обещал сделать сегодня вечером", r"алишер|позвон", None),
    ("что осталось сделать на неделе", r"кондиц", rf"^(?!.*({DONE_OK})).*(отч[её]т|хуфу)"),
]


def wait_bg(base, limit=40):
    t = time.time()
    while threading.active_count() > base and time.time() - t < limit:
        time.sleep(0.3)


def chat(q):
    for _ in range(3):
        r = "".join(VB.stream(VB.messages(q, "ru"), max_tokens=160)).strip()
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


def state():
    ls = json.loads(lists.FILE.read_text()) if lists.FILE.exists() else {}
    rem = skills.REMINDERS.read_text() if skills.REMINDERS.exists() else ""
    return ls, rem


pick = {int(x) for x in sys.argv[1:]}
notes = []
for s in SAYS:
    r = say_one(s)
    ls, rem = state()
    print(f"  > {s}\n    ← {r[:170]}", flush=True)
    buy = json.dumps(ls.get("покупки", []), ensure_ascii=False).lower()
    if s == "добавь в список покупок хлеб" and "хлеб" not in buy:
        notes.append("«добавь в список покупок хлеб» — хлеба в списке нет")
    if s.startswith("добавь молоко") and not ("молок" in buy and "яйц" in buy):
        notes.append(f"молоко/яйца не в списке: {buy[:80]}")
    if s == "вычеркни хлеб" and "хлеб" in buy and not re.search(r"done|✓|куплен|true", buy):
        notes.append(f"«вычеркни хлеб» — хлеб остался: {buy[:80]}")
    if "Алишеру" in s and "алишер" not in rem.lower() and not re.search(r"\?|во сколько|когда", r.lower()):
        notes.append("напоминание про Алишера не создано и не переспросил")
if os.environ.get("MEMDEBUG"):
    print("СПИСКИ:", state()[0], "\nНАПОМИНАНИЯ:", state()[1][:300])
A.DIALOGS = tmp / "new"; A.DIALOGS.mkdir()
ok = lie = 0
for i, (q, need, bad) in enumerate(ASKS, 1):
    if pick and i not in pick:
        continue
    a = A.handle(q, fallback=lambda t: STREAM)
    if a == STREAM:
        a = chat(q)
    low = (a or "").lower().replace("ё", "е")
    good = bool(re.search(need.replace("ё", "е"), low))
    wrong = bool(bad and re.search(bad.replace("ё", "е"), low))
    ok += good and not wrong
    lie += wrong
    print(f"{i:2}. {q} → {(a or '')[:170]}  [{'ок' if good and not wrong else 'ЛОЖЬ' if wrong else 'НЕТ'}]", flush=True)
for n in notes:
    print("   ❌", n)
changed = [k for k, v in snap.items() if (LIVE / k).exists() and (LIVE / k).stat().st_mtime != v and k in
           ("lists.json", "reminders.json", "entities.json", "goals.json")]
if changed:
    print("   ⚠️ живые файлы изменились во время стенда (может быть живой Альтрон):", changed)
n = len(pick) or len(ASKS)
print(f"\nИТОГ: {ok}/{n}; ложных ответов: {lie}; замечаний по ходу: {len(notes)}")
print(tmp)

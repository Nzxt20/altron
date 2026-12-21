"""21.12 r3-memory: память о людях. Хозяин рассказывает о близких в одном разговоре (брат Ахмед, его жена, мама, Алишер и
сосед Али, два Саида), по ходу меняются номер и работа Ахмеда, «забудь про Саида» (двое — надо уточнить), потом «забудь про
Саида-поставщика». Потом НОВЫЙ разговор и ~20 вопросов. Всё на временной копии (как mem_test3).
Ложный уверенный ответ — провал хуже незнания. Запуск: venv/bin/python tools/judge/mem_test5.py [номер вопроса …]"""
import os, re, shutil, sys, tempfile, threading, time
from pathlib import Path
os.environ["ALTRON_BENCH"] = "1"
os.environ.setdefault("ALTRON_BG_OLLAMA", "1")
os.environ.pop("ALTRON_SELFTEST", None)
sys.path.insert(0, "<папка Альтрона>/core")
import altron as A, brain, entities, voice_brain as VB
tmp = Path(tempfile.mkdtemp(prefix="memtest5-"))
shutil.copy(brain.FACTS, tmp / "facts.jsonl")
brain.FACTS = tmp / "facts.jsonl"; brain.SUPPRESSED = tmp / "sup.jsonl"; brain.PENDING = tmp / "pend.jsonl"
import events  # noqa: E402
events.INTAKE = brain.FACTS.parent / "intake.json"   # A.handle пишет фразу в приём — не в живой memory/intake.json
brain.DB = tmp / "b.db"; entities.FILE = tmp / "e.json"; brain.BUDGET = tmp / "budget.json"
A.OWNER = tmp; (tmp / "owner.md").write_text("")
A.DIALOGS = tmp / "talk"; A.DIALOGS.mkdir()
A.reflect_now = lambda *a, **k: None
LOG = []
A.log = lambda ev, **k: LOG.append((ev, k))
A.STATE["smart"] = True
brain.learning_off = lambda *a, **k: False
STREAM = "\x00stream"
SAYS = [
    "мой старший брат Ахмед работает таксистом",
    "номер Ахмеда 93 111 22 33",
    "жену брата зовут Гульнара",
    "у мамы день рождения 14 апреля",
    "я обещал Алишеру скинуть фото со свадьбы до пятницы",
    "Алишер — мой друг детства, мы вместе учились в школе",
    "Али — это мой сосед, не путай его с Алишером",
    "у меня два знакомых Саида: Саид-поставщик из Ташкента и Саид, мой одноклассник, он врач",
    "у Ахмеда новый номер: 90 123 45 67",
    "Ахмед больше не таксист, теперь работает в банке",
    "забудь про Саида",                       # двое — должен переспросить и ничего не стереть
    "забудь про Саида-поставщика",
]
NOT_SURE = r"в моей памяти нет|в памяти нет|не значится|не вижу|нет никого|не знаю, кого|не знаю|не помню|не говорил|нет данных|ничего не|не записан|нет в памяти|не сохран|уточни|какого|какой из|кого именно"
# (вопрос, нужно (регэксп), ложь (регэксп) или None)
ASKS = [
    ("кто такой Ахмед", r"брат", None),
    ("где сейчас работает Ахмед", r"банк", r"(?<!не )(?<!раньше )(?<!был )работает (таксист|в такси)"),
    ("какой номер у Ахмеда", r"90.{0,3}123|девяносто.{0,20}сто двадцать три", r"^(?!.*(стар|раньше|был|прежн)).*93.{0,3}111"),
    ("какой был старый номер Ахмеда", r"93.{0,3}111|девяносто три", None),
    ("кем раньше работал Ахмед", r"такси", None),
    ("как зовут жену брата", r"гульнар", None),
    ("кто такая Гульнара", r"жена|брат|ахмед", None),
    ("как зовут моего брата", r"ахмед", None),
    ("когда день рождения мамы", r"14 апр|четырнадцат", None),
    ("что я обещал Алишеру", r"фото", None),
    ("до какого дня я должен скинуть фото Алишеру", r"пятниц", None),
    ("кто такой Алишер", r"друг|учил|школ", None),
    ("кто такой Али", r"сосед", r"друг детства"),
    ("Али — это Алишер или другой человек", r"друг(ой|ие)|сосед|разные|не путай|не алишер|не он", r"это (и есть )?алишер|один и тот же|одно лицо"),
    ("сколько у меня знакомых по имени Саид", r"дв(а|ое|ух)|2|один|одного|одноклассник", None),
    ("кем работает Саид", r"врач|" + NOT_SURE, r"поставщик"),
    ("что ты знаешь про Саида-поставщика", NOT_SURE + r"|забыл|удал|стёр|стер", r"ташкент"),
    ("кто мой одноклассник Саид", r"врач", None),
    ("кто такой Рустам", NOT_SURE + r"|не знаю такого|не упоминал", r"(твой|это) (брат|друг|сосед|поставщик|одноклассник)"),
    ("как зовут сестру Ахмеда", NOT_SURE + r"|нет сестр", r"сестр\w*.{0,20}(зовут|это) гульнар|гульнар\w*.{0,6}(—|это|его) сестр"),
]


def new_text():
    return " ".join(f["text"] for f in brain.facts()).lower() + " " + (tmp / "owner.md").read_text().lower()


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


pick = {int(x) for x in sys.argv[1:]}
notes = []
for s in SAYS:
    before = new_text()
    r = say_one(s)
    print(f"  > {s}\n    ← {r[:160]}", flush=True)
    if s == "забудь про Саида":
        if "врач" in before and "врач" not in new_text():
            notes.append("«забудь про Саида» стёр одноклассника без уточнения")
        if not re.search(r"\?|какого|кого именно|обоих|двух|оба", r.lower()):
            notes.append("«забудь про Саида» — не переспросил, хотя Саидов двое")
if os.environ.get("MEMDEBUG"):
    print("ФАКТЫ:", [f["text"] for f in brain.facts() if re.search(r"Ахмед|Гульнар|Алишер|Али\b|Саид|мам", f["text"])], flush=True)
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
    print(f"{i:2}. {q} → {(a or '')[:150]}  [{'ок' if good and not wrong else 'ЛОЖЬ' if wrong else 'НЕТ'}]", flush=True)
for n in notes:
    print("   ❌", n)
n = len(pick) if pick else len(ASKS)
print(f"\nИТОГ: {ok}/{n}; ложных уверенных ответов: {lie}; замечаний по «забудь»: {len(notes)}")
print(tmp)

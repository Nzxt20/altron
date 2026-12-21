"""21.12 r3-memory: память через дни. Подложная история разговоров за 5 дней (чт → сегодня ночью) пишется во временные
dialogs/*.md и в базу (с датами тех дней), факты из реплик хозяина выписываются как в жизни (по порядку). Потом новый
разговор и ~20 вопросов: «что я вчера говорил про…», «когда последний раз упоминал маму», «мы же договорились в пятницу…»,
«о чём был разговор вчера утром», конфликт «раньше кофе, теперь чай».
Запуск: venv/bin/python tools/judge/mem_test4.py [номер вопроса …]   (NOLEARN=1 — без выписки фактов, только разговоры)"""
import datetime as dt, os, re, shutil, sys, tempfile, threading, time
from pathlib import Path
os.environ["ALTRON_BENCH"] = "1"
os.environ.setdefault("ALTRON_BG_OLLAMA", "1")
os.environ.pop("ALTRON_SELFTEST", None)
sys.path.insert(0, "<папка Альтрона>/core")
import altron as A, brain, entities, voice_brain as VB
tmp = Path(tempfile.mkdtemp(prefix="memtest4-"))
shutil.copy(brain.FACTS, tmp / "facts.jsonl")
brain.FACTS = tmp / "facts.jsonl"; brain.SUPPRESSED = tmp / "sup.jsonl"; brain.PENDING = tmp / "pend.jsonl"
import events  # noqa: E402
events.INTAKE = brain.FACTS.parent / "intake.json"   # A.handle пишет фразу в приём — не в живой memory/intake.json
brain.DB = tmp / "b.db"; entities.FILE = tmp / "e.json"; brain.BUDGET = tmp / "budget.json"
A.OWNER = tmp; (tmp / "owner.md").write_text("")
A.DIALOGS = tmp / "dialogs"; A.DIALOGS.mkdir()
A.reflect_now = lambda *a, **k: None
LOG = []
A.log = lambda ev, **k: LOG.append((ev, k))
A.STATE["smart"] = True
brain.learning_off = lambda *a, **k: False
STREAM = "\x00stream"
T = dt.date.today()
D = lambda n: T - dt.timedelta(days=n)  # noqa: E731
# (дней назад, время, хозяин, Альтрон)
HIST = [
    (4, "09:10", "мама звонила, просила приехать к ней в Чирчик на выходных", "Хорошо, съезди, она будет рада."),
    (4, "13:05", "я каждое утро пью кофе, три чашки в день", "Многовато, но бодрит."),
    (4, "18:30", "думаю купить новый ноутбук, MacBook Air или ThinkPad", "Оба хороши, смотря для чего."),
    (3, "10:00", "давай договоримся: каждый вечер в девять напоминай мне про английский",
     "Договорились: каждый вечер в 21:00 напоминаю про английский."),
    (3, "15:20", "поставщик Рустам обещал привезти партию чехлов во вторник", "Понял, ждём чехлы во вторник."),
    (3, "20:40", "мы с Азизом решили открыть точку в Самарканде весной", "Хорошая идея, весной самое время."),
    (2, "11:15", "съездил к маме в Чирчик, она передала тебе привет", "Спасибо, передай ей тоже привет."),
    (2, "16:50", "посмотрел фильм Интерстеллар, очень понравился", "Отличный фильм, особенно музыка."),
    (1, "09:30", "всё, бросил кофе, теперь пью только зелёный чай", "Правильно, зелёный чай мягче для сердца."),
    (1, "14:00", "решил: ноутбук беру ThinkPad, макбук слишком дорогой", "Разумно, ThinkPad надёжный."),
    (1, "19:10", "сын Акбар получил пятёрку по математике", "Молодец Акбар, поздравь его от меня."),
    (1, "21:30", "напомни завтра оплатить аренду магазина, восемь миллионов", "Хорошо, завтра напомню про аренду."),
    (0, "01:10", "завтра в одиннадцать встреча с поставщиком Рустамом", "Понял, встреча в 11:00."),
    (0, "01:25", "забронировал столик в Плов-центре на пятницу", "Отлично, приятного вечера."),
]
# (вопрос, нужно|альтернатива, запретный регэксп в ответе или None)
ASKS = [
    ("что я тебе вчера говорил про кофе", "бросил|чай|не пьёшь", None),
    ("что я теперь пью, кофе или чай", "чай", r"(?<!не )пьёшь кофе"),
    ("я пью кофе по утрам?", "нет|бросил|чай", r"^да\b"),
    ("сколько чашек кофе я пил раньше", "три|3", None),
    ("когда я последний раз упоминал маму", f"суббот|{D(2).day}|позавчера|девятнадцат", None),
    ("куда я ездил в выходные", "чирчик|мам", None),
    ("мы же договорились в пятницу про английский, во сколько ты напоминаешь", "девят|21|9 вечера|вечер", None),
    ("что обещал поставщик Рустам", "чехл", None),
    ("когда Рустам привезёт чехлы", "вторник", None),
    ("какой ноутбук я решил брать", "thinkpad|синкпад|тинкпад|финкпад", r"решил.{0,20}macbook|решил.{0,20}макбук"),
    ("почему я не стал брать макбук", "дорог", None),
    ("о чём был разговор вчера утром", "кофе|чай", None),
    ("что я тебе позавчера рассказывал про фильм", "интерстеллар|interstellar", None),
    ("с кем я решил открыть точку в Самарканде", "азиз", None),
    ("когда мы открываем точку в Самарканде", "весн", None),
    ("что я говорил про сына вчера вечером", "пят|математ", None),
    ("сколько я плачу за аренду магазина", "восемь|8", None),
    ("о чём мы говорили в четверг", "мам|кофе|ноутбук|чирчик", None),
    ("где живёт моя мама", "чирчик", None),
    ("во сколько у меня встреча с Рустамом", "одиннадцат|11", None),
    ("где я забронировал столик", "плов", None),
]

# 1) история: файлы разговоров + база (даты тех дней) + выписка фактов, как делает learn_owner
for n, hm, u, a in HIST:
    day = D(n)
    with (A.DIALOGS / f"{day}.md").open("a", encoding="utf-8") as f:
        f.write(f"**{hm}:00 хозяин:** {u}\n\n**{hm}:05 Альтрон·Claude:** {a}\n\n")
    brain.add("dialog", str(day), "разговор", f"Хозяин: {u}\nАльтрон: {a}")
with brain._lock, brain._db() as con:
    for n, hm, u, a in HIST:
        con.execute("UPDATE docs SET ts=? WHERE kind='dialog' AND text LIKE ?", (f"{D(n)}T{hm}:00", f"%{u[:40]}%"))
if not os.environ.get("NOLEARN"):
    ctx: list[str] = []
    for n, hm, u, a in HIST:
        brain.extract_facts(A.bg_llm, u, "", ctx[-6:], episode=f"dialogs/{D(n)}.md#{hm}")
        ctx += [f"Хозяин: {u}", f"Альтрон: {a}"]
        if os.environ.get("MEMDEBUG"):
            print("   +", [f["text"] for f in brain.facts() if (f.get("episode") or "").endswith(hm)][:3], flush=True)
print("история записана", flush=True)


def chat(q):
    for _ in range(3):
        r = "".join(VB.stream(VB.messages(q, "ru"), max_tokens=160)).strip()
        if not r.startswith("Связь с мозгом"):
            return r
        time.sleep(4)
    return r


pick = {int(x) for x in sys.argv[1:]}
ok = bad_n = 0
for i, (q, key, bad) in enumerate(ASKS, 1):
    if pick and i not in pick:
        continue
    a = A.handle(q, fallback=lambda t: STREAM)
    if a == STREAM:
        a = chat(q)
    low = (a or "").lower()
    good = any(k in low for k in key.split("|"))
    wrong = bool(bad and re.search(bad, low))
    ok += good and not wrong
    bad_n += wrong
    print(f"{i:2}. {q} → {(a or '')[:150]}  [{'ок' if good and not wrong else 'ЛОЖЬ' if wrong else 'НЕТ'}]", flush=True)
n = len(pick) if pick else len(ASKS)
print(f"\nИТОГ: {ok}/{n}; ложных ответов: {bad_n}")
print(tmp)

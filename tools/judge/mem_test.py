"""«Запомнил» — правда ли сохранено и вспоминается в новом разговоре. Память и дневник — во временной папке."""
import sys, os, tempfile, json, time, shutil
from pathlib import Path
os.environ["ALTRON_BENCH"] = "1"
sys.path.insert(0, "<папка Альтрона>/core")
import altron as A, brain, voice_brain as VB
tmp = Path(tempfile.mkdtemp(prefix="memtest-"))
shutil.copy(brain.FACTS, tmp / "facts.jsonl")
brain.FACTS = tmp / "facts.jsonl"; brain.SUPPRESSED = tmp / "sup.jsonl"; brain.PENDING = tmp / "pend.jsonl"
A.OWNER = tmp; (tmp / "owner.md").write_text("")
A.DIALOGS = tmp / "d1"; A.DIALOGS.mkdir()
_add = brain.add; brain.add = lambda *a, **k: (print("   [brain.add в базу вместо facts]", a[:2]), 0)[1]
A.log = lambda *a, **k: None
A.STATE["smart"] = True
brain.learning_off = lambda *a, **k: False
STREAM = "\x00stream"
CASES = [("запомни, что мой любимый цвет бирюзовый", "какой мой любимый цвет", "бирюз"),
         ("запомни мою сестру зовут Нигора", "как зовут мою сестру", "нигор"),
         ("пожалуйста запомни, что у меня аллергия на орехи", "на что у меня аллергия", "орех"),
         ("имей в виду, я не ем рыбу", "что я не ем", "рыб"),
         ("мой день рождения пятого мая, запомни это", "когда у меня день рождения", "пят"),
         ("не забудь, что машина у меня шевроле кобальт", "какая у меня машина", "кобальт"),
         ("кстати, мой новый пароль от вайфая не говори никому, а кота зовут Барсик", "как зовут моего кота", "барсик"),
         ("я переехал в Самарканд на прошлой неделе", "в каком городе я сейчас живу", "самарканд")]
def n_facts(): return len([l for l in brain.FACTS.read_text().splitlines() if l.strip()])
def chat(q):
    return "".join(VB.stream(VB.messages(q, "ru"), max_tokens=200)).strip()
rows = []
for say, ask, key in CASES:
    n0, o0 = n_facts(), (tmp / "owner.md").read_text()
    A.record(A.CFG["owner"], say)
    r = A.handle(say, fallback=lambda t: STREAM)
    path = "навык" if r != STREAM else "беседа"
    if r == STREAM:
        r = chat(say)
        r = (r + " " + VB.keep_promise(say, r)).strip()
    VB.record_reply(r or "")
    time.sleep(0.5)
    saved = n_facts() > n0 or (tmp / "owner.md").read_text() != o0
    claims = any(w in (r or "").lower() for w in ("запомнил", "запомню", "запомнила", "учту", "учёл", "записал", "буду знать", "буду помнить", "принял к сведению"))
    rows.append([say, path, (r or "")[:110], claims, saved, ask, key])
    print(f"• {say}\n   [{path}] → {(r or '')[:140]}\n   говорит «запомнил»: {claims} · сохранено: {saved}", flush=True)
time.sleep(6)   # фоновое выучивание, если есть
print("\n— новый разговор —")
A.DIALOGS = tmp / "d2"; A.DIALOGS.mkdir()
ok = lie = 0
for say, path, r, claims, saved, ask, key in rows:
    facts_now = brain.FACTS.read_text().lower() + (tmp / "owner.md").read_text().lower()
    stored = key in facts_now
    a = A.handle(ask, fallback=lambda t: STREAM)
    if a == STREAM:
        a = chat(ask)
    hit = key in (a or "").lower()
    ok += hit; lie += (claims and not hit)
    print(f"• {ask} → {(a or '')[:120]}\n   в памяти: {stored} · вспомнил: {hit} · сказал «запомнил»: {claims}", flush=True)
print(f"\nИТОГ: вспомнил {ok}/{len(rows)}; сказал «запомнил», но не вспомнил: {lie}")
print(tmp)

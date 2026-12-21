"""Знания из Википедии — в подсказку мозгу (21.12.2026).

Зачем: статьи (kind='wiki', десятки тысяч абзацев) лежат в brain.db без векторов, поэтому в общем поиске проигрывают
конспектам и разговорам, а слова «что такое / какой / когда» тянут чужие абзацы. Здесь отдельный точный слой:
берём только смысловые слова вопроса, ищем абзац, где они встретились все (или почти все), статью с таким
названием ставим первой. merge() подмешивает найденное в начало результатов brain.search и убирает вики-мусор.
Только чтение базы. Проверка: venv/bin/python tools/learn_wiki.py --check
"""
from __future__ import annotations

import re
import sqlite3

STOP = set("""что такое кто такой такая такие какой какая какие какое каком какого какую когда сколько почему зачем где куда как
это для при или его ее она они оно был была было были есть будет чем кем чего кого про над под без между если уже еще ещё тоже
мне меня мой моя мои наш вам вас тебе альтрон скажи расскажи объясни подскажи пожалуйста коротко кратко подробно
живет живут человек людей году году-то год лет называется называют значит означает такое-то вообще самый самая самое очень
знаешь знаете знаю известно интересно хочу узнать давай
nima kim qachon qayerda qancha nega haqida gapir ayt bu va
the what who when how is are was of and for tell about""".split())
ASK = re.compile(r"\b(что|кто|когда|сколько|как\w*|где|откуда|почему|зачем|чем|расскаж\w*|скажи|объясни\w*|знаешь|про|о|об|"
                 r"nima|kim|qachon|qancha|haqida|what|who|when)\b|\?|[a-z]{3,}|\d", re.I)   # похоже на вопрос о знании, а не болтовню
ALIAS = {"айфон": "iphone", "айфона": "iphone", "айфоне": "iphone", "самсунг": "samsung", "галакси": "galaxy", "андроид": "android",
         "ютуб": "youtube", "ютубе": "youtube", "блендер": "blender", "блендере": "blender", "макбук": "macbook", "анрил": "unreal",
         "фотошоп": "photoshop", "инстаграм": "instagram", "телеграм": "telegram", "тикток": "tiktok", "гугл": "google", "эпл": "apple",
         "сяоми": "xiaomi", "хуавей": "huawei", "виндовс": "windows", "линукс": "linux", "питон": "python", "тесла": "tesla",
         "пиксель": "pixel", "снапдрагон": "snapdragon", "вайфай": "wi-fi", "блютуз": "bluetooth", "макос": "macos", "давинчи": "davinci"}


def canon(q: str) -> str:
    """Вопрос в общем виде: строчные, ё→е, русское написание марок → латиница («айфон 15» → «iphone 15»)."""
    return re.sub(r"[а-я]+", lambda m: ALIAS.get(m.group(0), m.group(0)), q.lower().replace("ё", "е"))
PERSONAL = re.compile(r"\b(я|мне|меня|мой|моя|мо[ёеи]|моего|моей|мою|у меня|мы|нам|нас|наш\w*|помнишь|вчера|сегодня|завтра)\b", re.I)
LEARNED = ("wiki", "skill", "artifact")   # виды без личной памяти: если ни одного слова вопроса — это мусор


def _stem(w: str) -> str:
    """Грубая основа: отрезаем окончание, чтобы «Самарканде» нашёл «Самарканд», а «планет» не стал «план»."""
    if not re.search(r"[а-я]", w):
        return w
    n = len(w)
    return w[:max(5, n - 2)] if n >= 7 else w[:n - 1] if n >= 5 else w


def terms(q: str) -> list[tuple[str, str]]:
    """Смысловые слова вопроса: (запрос для FTS, основа для сверки с текстом). «Т-72» → фраза "т 72"."""
    out, seen = [], set()
    for w in re.findall(r"[\w]+(?:[-.][\w]+)*", canon(q)):
        if w in STOP or (len(w) < 3 and not re.search(r"\d", w)):
            continue
        parts = re.split(r"[-.]", w)
        if len(parts) > 1:
            fts, st = '"' + " ".join(parts) + '"', w
        elif w.isdigit() or not re.search(r"[а-я]", w):
            fts, st = f'"{w}"', w
        else:
            st = _stem(w)
            fts = f'"{st}"*'
        if st not in seen:
            seen.add(st)
            out.append((fts, st))
    return out[:8]


def _norm(s: str) -> str:
    return s.lower().replace("ё", "е")


def _rows(con, fq: str, limit: int) -> list:
    try:
        return con.execute(
            "SELECT d.id, d.source, d.title, d.ts, d.text FROM docs_fts f JOIN docs d ON d.id=f.rowid "
            "WHERE docs_fts MATCH ? AND d.kind='wiki' ORDER BY bm25(docs_fts, 8.0, 1.0) LIMIT ?", (fq, limit)).fetchall()
    except sqlite3.Error:
        global LOCKED
        LOCKED += 1          # база занята записью — в этот раз без статьи, ответ не задерживаем
        return []


LOCKED = 0


def lookup(q: str, k: int = 2) -> list[dict]:
    """Лучшие вики-абзацы на вопрос. Пусто, если уверенного совпадения нет (лучше ничего, чем мусор).
    Уверенно = название статьи целиком есть в вопросе («Т-72», «Курская битва») и абзац отвечает словам вопроса;
    запасной случай — название по теме и в одном абзаце есть все слова вопроса."""
    ts = terms(q)
    if not ts or PERSONAL.search(q) or not ASK.search(q):
        return []
    import brain
    keys = [st.replace("-", " ").replace(".", " ") for _, st in ts]
    qn = canon(q).replace("-", " ")
    cov = lambda text: sum(x in _norm(text).replace("-", " ") for x in keys)   # noqa: E731
    try:
        con = sqlite3.connect(f"file:{brain.DB}?mode=ro", uri=True, timeout=0.6)
    except sqlite3.Error:
        return []
    try:
        names: dict[str, tuple] = {}
        for i, src, title, t, text in _rows(con, "title : (" + " OR ".join(f for f, _ in ts) + ")", 80):
            if title in names:
                continue
            tl = _norm(re.sub(r"\(.*?\)", "", title)).replace("-", " ")
            tw = [x for x in re.findall(r"\w+", tl) if len(x) >= 2 or x.isdigit()]
            if tw and all(re.search(rf"(?<!\w){re.escape(_stem(x))}", qn) for x in tw):   # всё название статьи есть в вопросе
                names[title] = (sum(x in tl for x in keys), len(tw))
        strong = []
        for title, (in_title, n_words) in sorted(names.items(), key=lambda kv: (-kv[1][0], -kv[1][1]))[:4]:
            phrase = " ".join(re.findall(r"\w+", title.lower()))
            paras = [r for r in _rows(con, f'title : "{phrase}"', 40) if r[2] == title]
            if not paras:
                continue
            paras.sort(key=lambda r: (-cov(r[4]), r[0]))
            best = cov(paras[0][4])
            if in_title == len(ts) or best >= len(ts) - 1:   # «скорость Су-57»: статья та, даже если слова «скорость» во вступлении нет
                strong.append((-in_title, -best, -n_words, paras[:2]))
        strong.sort(key=lambda r: r[:3])
        out = [r for s in strong[:2] for r in (s[3] if s is strong[0] else s[3][:1])]
        if not out and len(ts) >= 2:   # запасной случай: слова вопроса все в одном абзаце, и название статьи по теме
            for r in _rows(con, " AND ".join(f for f, _ in ts), 20):
                if any(x in _norm(r[2]).replace("-", " ") for x in keys):
                    out = [r]
                    break
    finally:
        con.close()
    return [{"kind": "wiki", "source": src, "title": title, "ts": t or "", "text": text} for _, src, title, t, text in out[:k]]


def merge(q: str, hits: list[dict] | None, k: int = 6, skip: bool = False) -> list[dict]:
    """Результаты brain.search + точные вики-абзацы вперёд; вики/навыки без единого слова вопроса — вон."""
    hits = list(hits or [])
    if skip:
        return hits
    try:
        top = lookup(q)
        st = [s.replace("-", " ") for _, s in terms(q)]
    except Exception:  # noqa: BLE001 — слой необязательный: при любой ошибке отдаём как было
        return hits
    have = {h["text"] for h in top}
    rest = []
    for h in hits:
        if h["text"] in have:
            continue
        drop = LEARNED + (("note", "source") if top else ())   # статья найдена — конспекты не по теме («что такое базы данных») тоже лишние
        if h["kind"] in drop and st and not any(s in _norm(h["title"] + " " + h["text"]).replace("-", " ") for s in st):
            continue
        rest.append(h)
    return (top + rest)[:max(k, len(top))]

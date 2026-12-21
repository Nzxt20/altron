"""Долгая память Альтрона: всё, что он изучил и услышал, с поиском по смыслу.

Идеи взяты из OpenJarvis (Apache-2.0, github.com/open-jarvis/OpenJarvis):
гибридный поиск BM25 (SQLite FTS5) + косинус по эмбеддингам, слияние
рангов Reciprocal Rank Fusion; автоизвлечение фактов о хозяине с отсевом дублей.

Всё хранится в memory/brain.db на внешнем диске. Эмбеддинги считает Ollama
на этом Mac (nomic-embed-text); если модели нет, работает только BM25.
"""
from __future__ import annotations

import datetime as dt
import contextlib
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
import yaml  # noqa: E402
OWNER = (yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}).get("owner", "хозяин")
DB = ROOT / "memory" / "brain.db"
_REAL_DB = DB   # 21.12 hub: стенд/проверка, забывшие подменить DB, не пишут факты в живую базу


def _test_into_real_db() -> bool:
    if DB != _REAL_DB:
        return False
    if os.environ.get("ALTRON_BENCH") or os.environ.get("ALTRON_SELFTEST"):
        return True
    return FACTS != _REAL_FACTS   # 21.12: разовый скрипт подменил FACTS, а DB забыл (факт «Чиланзар» 04:24)
FACTS = ROOT / "memory" / "owner" / "facts.jsonl"
OLLAMA = "http://127.0.0.1:11434"
EMBED_MODEL = "nomic-embed-text"
_lock = threading.Lock()


_SCHEMA_OK: set = set()   # 21.12 audit #142: схему проверяем один раз на базу, а не при каждом обращении


WAL_EVERY = 2000            # 21.12 hub: после сбоя тома WAL был 1 ГБ — сворачиваем журнал по ходу больших заливок
WAL_WARN_MB = 200
_WAL = {"n": 0, "warned": 0.0}


def wal_tick(n: int = 1, db: Path | None = None) -> None:
    """Каждые WAL_EVERY записанных кусков — PASSIVE checkpoint (читателей не ждёт); WAL > WAL_WARN_MB — строка в журнал."""
    _WAL["n"] += n
    if _WAL["n"] < WAL_EVERY:
        return
    _WAL["n"] = 0
    db = db or DB
    try:
        c = sqlite3.connect(db, timeout=5)
        c.execute("PRAGMA wal_checkpoint(PASSIVE)")
        c.close()
    except sqlite3.Error as e:
        print("wal_checkpoint:", e, flush=True)
    try:
        mb = Path(str(db) + "-wal").stat().st_size / 1e6
    except OSError:
        return
    if mb > WAL_WARN_MB and time.time() - _WAL["warned"] > 600:
        _WAL["warned"] = time.time()
        try:
            import altron as A
            A.log("wal_big", mb=round(mb), db=str(db.name))
        except Exception:  # noqa: BLE001
            print(f"wal_big: {mb:.0f} МБ — журнал базы не сворачивается (долгий читатель?)", flush=True)


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=30)
    try:   # 21.12 hub: WAL после checkpoint обрезается до 64 МБ (раньше рос до 1 ГБ и не уменьшался)
        con.execute("PRAGMA journal_size_limit=67108864")
    except sqlite3.Error:
        pass
    if str(DB) in _SCHEMA_OK:
        return con
    con.executescript("""
        CREATE TABLE IF NOT EXISTS docs(
            id INTEGER PRIMARY KEY, kind TEXT, source TEXT, title TEXT, ts TEXT,
            text TEXT, emb BLOB, UNIQUE(kind, source, text));
        CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
            title, text, content='docs', content_rowid='id', tokenize='unicode61');
        CREATE VIRTUAL TABLE IF NOT EXISTS code_fts USING fts5(
            title, text, content='docs', content_rowid='id', tokenize='unicode61');
        CREATE TRIGGER IF NOT EXISTS docs_ai AFTER INSERT ON docs WHEN new.kind IS NOT 'code' BEGIN
            INSERT INTO docs_fts(rowid, title, text) VALUES (new.id, new.title, new.text); END;
        CREATE TRIGGER IF NOT EXISTS docs_ad AFTER DELETE ON docs WHEN old.kind IS NOT 'code' BEGIN
            INSERT INTO docs_fts(docs_fts, rowid, title, text) VALUES('delete', old.id, old.title, old.text); END;
        CREATE TRIGGER IF NOT EXISTS code_ai AFTER INSERT ON docs WHEN new.kind = 'code' BEGIN
            INSERT INTO code_fts(rowid, title, text) VALUES (new.id, new.title, new.text); END;
        CREATE TRIGGER IF NOT EXISTS code_ad AFTER DELETE ON docs WHEN old.kind = 'code' BEGIN
            INSERT INTO code_fts(code_fts, rowid, title, text) VALUES('delete', old.id, old.title, old.text); END;
        CREATE INDEX IF NOT EXISTS docs_has_emb ON docs(id) WHERE emb IS NOT NULL;
    """)   # 21.12: знания по коду (kind='code', 100+ тыс.) — в своём индексе code_fts, обычный вопрос их не касается
    try:   # вес по использованию (сколько раз факт пригодился в ответах)
        con.execute("ALTER TABLE docs ADD COLUMN uses INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    # 03.12: учёт против дублей векторов (ledger) + версии и происхождение кусков (provenance)
    con.execute("CREATE TABLE IF NOT EXISTS ledger(hash TEXT PRIMARY KEY, doc_id INTEGER, kind TEXT, source TEXT, "
                "origin TEXT, version INTEGER, ts TEXT)")
    _SCHEMA_OK.add(str(DB))
    return con


# ---------- эмбеддинги ----------
_EMBED_DOWN = 0.0   # 21.12: до какого времени не ждём вектор запроса (локальная модель занята или выключена)


_REWARM = [False]


def _embed_rewarm() -> None:
    """21.12 fast: модель векторов не успела (выгружена/занята) — будим её в фоне одним запросом; ответила — снова
    ищем по смыслу сразу, а не через минуту. Одновременно — не больше одного такого запроса."""
    global _EMBED_DOWN
    if _REWARM[0]:
        return
    _REWARM[0] = True

    def go() -> None:
        global _EMBED_DOWN
        try:
            r = httpx.post(f"{OLLAMA}/api/embed", json={"model": EMBED_MODEL, "input": ["прогрев"], "keep_alive": "30m"}, timeout=(2, 40))
            if r.status_code == 200:
                _EMBED_DOWN = 0.0
                del _REWARM[1:]
        except Exception:  # noqa: BLE001
            pass
        finally:
            _REWARM[0] = False
    import threading
    threading.Thread(target=go, daemon=True).start()


_QV: dict = {}   # 21.12 opt: вектор вопроса → (вектор, время)


def embed(texts: list[str], wait: float | None = None) -> list[np.ndarray] | None:
    """wait — сколько секунд ждать вектор одного запроса (поиск перед ответом: 0,6 с вместо 1,5 — замер 21.12:
    занятая Ollama раз в минуту добавляла 1,5 с тишины к любому ответу мозга; тёплая отвечает за ~0,1 с)."""
    global _EMBED_DOWN
    import time as _t
    one = len(texts) == 1
    if one and texts[0] in _QV:   # 21.12 opt: тот же вопрос за минуту (общий поиск + слой фактов) — без второго запроса
        v, at = _QV[texts[0]]
        if _t.time() - at < 60:
            return [v]
    if one and _t.time() < _EMBED_DOWN:   # недавно не ответила — ищем только по словам, без ожидания в 3 с на каждый вопрос
        return None
    try:
        r = httpx.post(f"{OLLAMA}/api/embed", json={"model": EMBED_MODEL, "input": texts, "keep_alive": "30m"},   # 21.12 hub: живые векторы — только этот Мак (утром второй Мак остаётся дома)
                       timeout=((0.4, wait) if wait else (1, 1.5)) if one else (2, 60))
        r.raise_for_status()
        vecs = [np.asarray(v, dtype=np.float32) for v in r.json()["embeddings"]]
        del _REWARM[1:]
        out = [v / (np.linalg.norm(v) or 1.0) for v in vecs]
        if one:
            if len(_QV) > 64:
                _QV.clear()
            _QV[texts[0]] = (out[0], _t.time())
        return out
    except Exception:  # noqa: BLE001 — нет модели или Ollama: работаем без смысла, только по словам
        if one:
            _REWARM.append(1)   # 21.12 fast: сбой подряд — пауза 60, 120, 240, до 300 с (будильник в фоне снимает её сам)
            _EMBED_DOWN = _t.time() + min(300, 60 * 2 ** min(3, len(_REWARM) - 2))
            if wait:
                _embed_rewarm()
        return None


def chunk(text: str, size: int = 1200, overlap: int = 150) -> list[str]:
    text = re.sub(r"\s+\n", "\n", text).strip()
    if len(text) <= size:
        return [text] if text else []
    out, i = [], 0
    while i < len(text):
        out.append(text[i:i + size])
        i += size - overlap
    return out


def _hash(kind: str, text: str) -> str:
    import hashlib
    return hashlib.sha1(f"{kind}\x00{text}".encode()).hexdigest()


def add(kind: str, source: str, title: str, text: str, origin: str = "") -> int:
    """Добавить материал в память (режется на куски, дубли пропускаются по журналу хэшей ДО эмбеддинга).
    Каждый кусок получает происхождение (origin) и версию источника (переиндексация = новая версия)."""
    parts = chunk(text)
    if not parts:
        return 0
    if kind in ("fact", "dialog", "episode") and _test_into_real_db():   # 21.12 hub: факт стенда в 04:24 ушёл в живую базу
        return 0
    with _lock, _db() as con:
        known = {r[0] for r in con.execute(f"SELECT hash FROM ledger WHERE hash IN ({','.join('?' * len(parts))})",
                                           [_hash(kind, p) for p in parts])}
        ver = (con.execute("SELECT MAX(version) FROM ledger WHERE kind=? AND source=?", (kind, source)).fetchone()[0] or 0)
    new = [p for p in parts if _hash(kind, p) not in known]
    if not new:
        return 0
    vecs = embed(new) or [None] * len(new)
    ts = dt.datetime.now().isoformat(timespec="seconds")
    n = 0
    with _lock, _db() as con:
        for p, v in zip(new, vecs):
            cur = con.execute("INSERT OR IGNORE INTO docs(kind, source, title, ts, text, emb) VALUES (?,?,?,?,?,?)",
                              (kind, source, title, ts, p, v.tobytes() if v is not None else None))
            n += cur.rowcount
            did = cur.lastrowid if cur.rowcount else (con.execute("SELECT id FROM docs WHERE kind=? AND source=? AND text=?",
                                                                  (kind, source, p)).fetchone() or [None])[0]
            con.execute("INSERT OR REPLACE INTO ledger(hash, doc_id, kind, source, origin, version, ts) VALUES (?,?,?,?,?,?,?)",
                        (_hash(kind, p), did, kind, source, origin or kind, ver + 1, ts))
    if n:
        wal_tick(n)   # 21.12 hub: большие заливки (вики, навыки) — журнал WAL сворачивается по ходу
    return n


def drop_source(kind: str, source: str) -> int:
    """Убрать старые куски источника (перед переиндексацией изменившегося файла); журнал версий остаётся."""
    with _lock, _db() as con:
        ids = [r[0] for r in con.execute("SELECT id FROM docs WHERE kind=? AND source=?", (kind, source))]
        for i in ids:
            con.execute("DELETE FROM docs WHERE id=?", (i,))
        con.execute("DELETE FROM ledger WHERE kind=? AND source=? AND doc_id IN (%s)" % ",".join("?" * len(ids)) if ids else
                    "SELECT 1", (kind, source, *ids) if ids else ())
    return len(ids)


def provenance(text_or_source: str) -> list[dict]:
    """Откуда кусок: kind, источник, origin, версия, когда добавлен."""
    with _lock, _db() as con:
        rows = con.execute("SELECT l.kind, l.source, l.origin, l.version, l.ts FROM ledger l JOIN docs d ON d.id=l.doc_id "
                           "WHERE d.text LIKE ? OR l.source=? LIMIT 10", (f"%{text_or_source[:80]}%", text_or_source)).fetchall()
    return [{"kind": a, "source": b, "origin": c, "version": v, "ts": t} for a, b, c, v, t in rows]


# ---------- поиск: основы слов, префиксный FTS, относительный порог, MMR (mem0/graphiti/codex) ----------
_SUFFIXES = sorted("""иями ями ами ией иях ях ах ого его ому ему ыми ими ая яя ое ее ой ей ий ый ую юю ом ем ам ям ов ев
ешь ете ишь ите ет ит ут ют ат ят ал ала али ало ил ила или ило ыл ыла ыли ть ться ся сь ия ие ье ья ью ью ость
ости ение ения ении ению ением ний ей а я ы и у ю е о ь й""".split(), key=len, reverse=True)
BM_SHIFT, BM_SCALE, W_WORDS = 4.0, 2.0, 0.5   # сигмоид-нормировка BM25 и вес слов в аддитивном балле
CLOUD_W = 0.75     # 21.12 r3-memory: вес записей kind='cloud' (ответы облака) в поиске
REL = 0.9          # смысловые совпадения берём только от 0.9 лучшего (и не ниже 0.45)
PAST = re.compile(r"помнишь|вспомни|напомни,? (что|как|о чём|о чем)|вчера|позавчера|на прошлой неделе|раньше говорил|"
                  r"я (же |тебе )?(говорил|рассказывал|писал|упоминал|просил)|о ч[её]м мы|о ч[её]м (был|шёл|шел) разговор|последний раз|"
                  r"(мы|ты) (же )?договорил|упоминал|\b(я|мы) (же )?решил|pomnish|vchera", re.I)


def stem(w: str) -> str:
    """Лёгкая основа слова для русского (без библиотек): «машину», «машины» → «машин»."""
    w = w.lower().replace("ё", "е")
    if not re.search(r"[а-я]", w) or len(w) < 5:
        return w
    for s in _SUFFIXES:
        if w.endswith(s) and len(w) - len(s) >= 4:
            w = w[:-len(s)]
            break
    return w[:-1] if len(w) >= 5 and w[-1] in "аеиоуыэюяьй" else w


_STOP = set("""привет приветик здравствуй здравствуйте салам салют хай hi hello hey доброе добрый утро вечер день ночи
который которая час часа времени время сколько сейчас как какой какая какие что это эти этот ты тебя тебе вы вас я мне меня
мы нас а и но ну да нет ок окей ладно спасибо пока дела хорошо норм ещё еще уже там тут так вот же ли бы не на в во с со
по за из от до для про о об у к ко альтрон altron assalomu alaykum salom qalaysan yaxshi rahmat nima qanday""".split())


def _meaningful(q: str) -> list[str]:
    """21.12 audit #117: слова запроса без служебных и приветствий."""
    return [w for w in re.findall(r"\w{2,}", (q or "").lower(), flags=re.U) if w not in _STOP]


# 21.12 hub: одни и те же люди и места зовутся по-разному (ru/uz/en) — запрос по словам дополняем другими именами.
# Ключ — основа имени в вопросе (нижний регистр, ё→е), значение — слова, которые добавить в поиск.
_NAME_SYN = [
    (("амир темур", "амира темура", "амир тимур", "амира тимура", "темурленг", "тимурленг", "amir temur", "temur", "тимур хромой"), ("Тамерлан", "Темур", "Тимур")),
    (("тамерлан",), ("Темур", "Тимур")),
    (("улугбек", "улугбека", "ulug'bek", "ulugbek", "ulugʻbek", "мирзо улугбек"), ("Улугбек", "Ulugbek")),
    (("бабур", "бобур", "bobur", "babur", "захириддин"), ("Бабур", "Бобур")),
    (("навои", "navoiy", "навоий", "алишер"), ("Навои", "Navoiy")),
    (("ибн сина", "ибн сино", "ibn sino", "ибн-сина", "авиценн", "avicenna"), ("Авиценна", "Ибн Сина")),
    (("аль-хорезми", "аль хорезми", "хорезми", "al-xorazmiy", "xorazmiy", "al-khwarizmi"), ("Хорезми", "Хорезмий")),
    (("беруни", "бируни", "beruniy", "al-biruni"), ("Бируни", "Беруни")),
    (("аль-бухари", "аль бухари", "имам бухари", "buxoriy"), ("Бухари",)),
    (("джалаледдин", "жалолиддин", "jaloliddin", "мангуберди"), ("Джалал ад-Дин", "Мангуберди")),
    (("чингисхан", "чингиз", "чингизхан", "chingizxon", "genghis"), ("Чингисхан",)),
    (("искандер", "искандар", "iskandar", "александр македонский"), ("Македонский",)),
    (("самарканд", "samarqand"), ("Самарканд",)),
    (("бухара", "бухаре", "buxoro"), ("Бухара",)),
    (("хива", "хиве", "xiva"), ("Хива",)),
    (("ташкент", "toshkent"), ("Ташкент",)),
    (("фергана", "фергане", "farg'ona", "fargʻona"), ("Фергана",)),
    (("узбекистан", "o'zbekiston", "oʻzbekiston", "ozbekiston"), ("Узбекистан",)),
    (("тимурид", "темурийлар", "temuriylar"), ("Тимуриды",)),
    (("регистан", "registon"), ("Регистан",)),
    (("гур-эмир", "гур эмир", "go'ri amir", "gur-e amir"), ("Гур-Эмир",)),
    (("каримов", "karimov"), ("Каримов",)),
    (("мирзиёев", "мирзиеев", "mirziyoyev"), ("Мирзиёев",)),
    (("наполеон", "napoleon"), ("Наполеон",)),
    (("эйнштейн", "einstein"), ("Эйнштейн",)),
    (("ньютон", "newton"), ("Ньютон",)),
    (("тесла", "tesla"), ("Тесла",)),
    (("эдисон", "edison"), ("Эдисон",)),
    (("белл", "bell"), ("Белл",)),
    (("гитлер", "hitler"), ("Гитлер",)),
    (("сталин", "stalin"), ("Сталин",)),
    (("черчилль", "churchill"), ("Черчилль",)),
    (("реактивн", "турбореактивн", "jet engine"), ("реактивный", "турбореактивный")),
]


def _syn_words(q: str) -> list[str]:
    low = " " + re.sub(r"\s+", " ", (q or "").lower().replace("ё", "е")) + " "
    out = []
    for keys, add in _NAME_SYN:
        if any(k in low for k in keys):
            out += list(add)
    return out


def _fts_query(q: str) -> str:
    words = _meaningful(q)[:12]   # 21.12 audit #117: служебные слова («привет», «который») не ищем
    parts = []
    for w in words + _syn_words(q):   # 21.12 hub: другие имена того же человека/места (Амир Темур ↔ Тамерлан)
        s = stem(w)
        parts.append(f'"{s}"*' if len(s) >= 3 else f'"{w}"')
    return " OR ".join(dict.fromkeys(parts))


def _code_strict(query: str) -> tuple[str, bool]:
    """21.12 code: (строгий запрос по документации kind="code" для вопроса про код, про код ли вопрос).
    В памяти ~100 тыс. знаний по программированию на английском: русский вопрос переводится словарём core/code_ru.py,
    а в обычных вопросах эта документация в поиске не участвует."""
    try:
        import code_ru
        return code_ru.strict(query, stem), code_ru.is_code(query)
    except Exception:  # noqa: BLE001
        return "", True


def split_code_index(batch: int = 4000) -> dict:
    """21.12: разовый перенос знаний по коду из общего индекса docs_fts в code_fts (короткими порциями, чтобы не
    держать базу). Таблица docs не меняется. Откат: вернуть старые триггеры и INSERT INTO docs_fts(docs_fts) VALUES('rebuild')."""
    import time as _t
    con = sqlite3.connect(DB, timeout=120)
    con.executescript("""
        CREATE VIRTUAL TABLE IF NOT EXISTS code_fts USING fts5(title, text, content='docs', content_rowid='id', tokenize='unicode61');
        CREATE TABLE IF NOT EXISTS fts_split(k TEXT PRIMARY KEY, v INTEGER);
    """)
    st = dict(con.execute("SELECT k, v FROM fts_split").fetchall())
    if "cut" not in st:   # с этого id новые куски кода сразу идут в code_fts
        con.execute("BEGIN IMMEDIATE")
        for name in ("docs_ai", "docs_ad", "code_ai", "code_ad"):
            con.execute(f"DROP TRIGGER IF EXISTS {name}")
        con.executescript("""
            CREATE TRIGGER docs_ai AFTER INSERT ON docs WHEN new.kind IS NOT 'code' BEGIN
                INSERT INTO docs_fts(rowid, title, text) VALUES (new.id, new.title, new.text); END;
            CREATE TRIGGER docs_ad AFTER DELETE ON docs WHEN old.kind IS NOT 'code' BEGIN
                INSERT INTO docs_fts(docs_fts, rowid, title, text) VALUES('delete', old.id, old.title, old.text); END;
            CREATE TRIGGER code_ai AFTER INSERT ON docs WHEN new.kind = 'code' BEGIN
                INSERT INTO code_fts(rowid, title, text) VALUES (new.id, new.title, new.text); END;
            CREATE TRIGGER code_ad AFTER DELETE ON docs WHEN old.kind = 'code' BEGIN
                INSERT INTO code_fts(code_fts, rowid, title, text) VALUES('delete', old.id, old.title, old.text); END;
            INSERT OR REPLACE INTO fts_split VALUES('cut', (SELECT COALESCE(MAX(id), 0) FROM docs));
            INSERT OR REPLACE INTO fts_split VALUES('pos', 0);
        """)
        con.commit()
        st = dict(con.execute("SELECT k, v FROM fts_split").fetchall())
    cut, pos, moved = st["cut"], st.get("pos", 0), 0
    while True:
        rows = con.execute("SELECT id, title, text FROM docs WHERE kind='code' AND id>? AND id<=? ORDER BY id LIMIT ?", (pos, cut, batch)).fetchall()
        if not rows:
            break
        con.execute("BEGIN IMMEDIATE")
        con.executemany("INSERT INTO code_fts(rowid, title, text) VALUES (?,?,?)", rows)
        con.executemany("INSERT INTO docs_fts(docs_fts, rowid, title, text) VALUES('delete',?,?,?)", rows)
        pos = rows[-1][0]
        con.execute("INSERT OR REPLACE INTO fts_split VALUES('pos', ?)", (pos,))
        con.commit()
        moved += len(rows)
        _t.sleep(0.05)   # дать вставить загрузчикам
    con.close()
    return {"cut": cut, "moved": moved}


_VOTES = re.compile(r"[▲★♥]\s*([\d.,]+)\s*(k|тыс)?", re.I)


def _code_weight(head: str) -> float:
    """21.12: вес источника для куска знаний по коду (по первой строке-шапке). Проверенные людьми ответы и руководства
    важнее справки по отдельной функции случайной библиотеки."""
    h = head[:160]
    m = _VOTES.search(h)
    votes = 0.0
    if m:
        try:
            votes = float(m.group(1).replace(",", ".")) * (1000 if m.group(2) else 1)
        except ValueError:
            votes = 0.0
    if "▲" in h:                                   # Stack Overflow и соседи: вопрос с принятым ответом
        return 1.5 + min(0.5, votes / 4000)
    if h.startswith(("GitHub,", "DEV.to")):         # руководства и код сильных проектов
        return 1.3 + min(0.2, votes / 100000)
    if h.startswith("Python, стандартный модуль") or h.startswith("Команда терминала"):
        return 1.2
    if h.startswith("Python, библиотека"):          # докстринги установленных библиотек — самый шумный слой
        return 0.75
    return 1.0


def _code_ids(con, query: str, limit: int) -> list[int]:
    """21.12 code: id кусков документации по вопросу про код — от строгого запроса (все понятия) к мягкому;
    внутри каждого запроса порядок = совпадение по словам × вес источника."""
    try:
        import code_ru
        qs = code_ru.queries(query, stem)
    except Exception:  # noqa: BLE001
        return []
    ids: list[int] = []
    for sq in qs:
        try:
            rows = con.execute("SELECT f.rowid, bm25(code_fts, 3.0, 1.0), substr(d.text, 1, 160) FROM code_fts f JOIN docs d ON d.id=f.rowid "
                               "WHERE code_fts MATCH ? ORDER BY bm25(code_fts, 3.0, 1.0) LIMIT 40", (sq,)).fetchall()
        except sqlite3.OperationalError:
            rows = []
        rows.sort(key=lambda r: r[1] * _code_weight(r[2] or ""))   # bm25 отрицательный: меньше — лучше
        ids += [r[0] for r in rows if r[0] not in ids]
        if len(ids) >= limit:
            break
    return ids[:limit]

def _mmr(cands: list[int], score: dict[int, float], vecs: dict[int, np.ndarray], texts: dict[int, str],
         k: int, lam: float = 0.7) -> list[int]:
    """MMR против дублей: следующий результат — релевантный, но не похожий на уже выбранные."""
    def sim(a: int, b: int) -> float:
        if a in vecs and b in vecs:
            return float(vecs[a] @ vecs[b])
        wa, wb = set(texts[a].lower().split()), set(texts[b].lower().split())
        return len(wa & wb) / (len(wa | wb) or 1)
    top = max(score.values()) if score else 1.0
    chosen: list[int] = []
    pool = list(cands)
    while pool and len(chosen) < k:
        best = max(pool, key=lambda i: lam * score[i] / top - (1 - lam) * max((sim(i, j) for j in chosen), default=0.0))
        chosen.append(best)
        pool.remove(best)
    return chosen


def _sig(x: float) -> float:
    import math
    return 1.0 / (1.0 + math.exp(-x))


RECIPES = [   # 03.12: готовые рецепты поиска — какие виды памяти смотреть на типовой вопрос
    (re.compile(r"что (я|мы) решил|о ч[её]м договорил|что обещал|какие планы", re.I), ("fact", "episode", "dialog", "meeting")),
    (re.compile(r"что я (читал|изучал|смотрел)|в конспект|в исследовани", re.I), ("note", "source", "doc", "vault")),
    (re.compile(r"в почте|в письм|писал\w* (мне )?(на почту|письмо)", re.I), ("mail",)),
    (re.compile(r"в коде|в проекте|какая функция|где функция", re.I), ("code", "doc")),
    (re.compile(r"на экране|видел на экране", re.I), ("screen",)),
    (re.compile(r"кто так|про человека|про (моего|мою) ", re.I), ("fact", "dialog", "meeting")),
]


def recipe(query: str) -> tuple[str, ...] | None:
    return next((kinds for rx, kinds in RECIPES if rx.search(query)), None)


def _quick_all(query: str, k: int = 4) -> list[dict]:
    """Быстрый слой (до полного поиска, без эмбеддингов): только сильные совпадения по словам."""
    fq = _fts_query(query)
    if not fq:
        return []
    sq, is_code = _code_strict(query)
    with _lock, _db() as con:
        top = []
        if sq:   # вопрос про код: сначала куски, где встретились все ключевые понятия
            ids = _code_ids(con, query, max(1, k // 2))
            top = [con.execute("SELECT kind, source, title, ts, text, -9.0, COALESCE(uses, 0) FROM docs WHERE id=?", (i,)).fetchone() for i in ids]
            top = [r for r in top if r]
        rows = []
        for tab in ("docs_fts", "code_fts") if is_code else ("docs_fts",):
            try:
                rows += con.execute(f"SELECT d.kind, d.source, d.title, d.ts, d.text, bm25({tab}), COALESCE(d.uses, 0) FROM {tab} f "
                                    f"JOIN docs d ON d.id=f.rowid WHERE {tab} MATCH ? ORDER BY bm25({tab}) LIMIT ?", (fq, k + 6)).fetchall()
            except sqlite3.OperationalError:
                pass
        # 21.12 r3-memory: запись облака слабее на треть (bm25 отрицательный: ближе к нулю — хуже)
        rows = [r[:5] + (r[5] * CLOUD_W if r[0] == "cloud" else r[5], r[6]) for r in rows]
        rows.sort(key=lambda r: r[5])
    have = {r[4] for r in top}
    rows = top + [r for r in rows if r[4] not in have]
    good = [r for r in rows if r[6] >= -10]   # 21.12 hub: мусор с весом uses=-25 (дубли, обрывки, меню) — в быстрый слой не брать
    rows = (good or rows)[:k]
    return _cloud_after_facts([{"kind": a, "source": b, "title": c, "ts": d, "text": e} for a, b, c, d, e, sc, _u in rows if sc < -4])


def _count_uses(ids: list[int]) -> None:
    """Счётчик «знанием воспользовались» — отдельным соединением и без общего замка: ответ его не ждёт."""
    try:
        con = sqlite3.connect(DB, timeout=20)
        try:
            with con:
                con.executemany("UPDATE docs SET uses=COALESCE(uses, 0)+1 WHERE id=?", [(i,) for i in ids])
        finally:
            con.close()
    except sqlite3.Error:
        pass   # счётчик не важнее ответа


_EMB: dict = {}   # 21.12: матрица векторов в памяти процесса — раньше каждый поиск читал все вектора из базы заново


# ---------- 21.12 opt (hub): матрица векторов на диске, memmap ----------
# Раньше каждый процесс (server, listen) собирал свою копию: 127 МБ матрица + ~220 МБ, которые аллокатор не отдаёт
# после сборки, итого ~350 МБ на процесс. Теперь собирает один, пишет cache/emb*.tmp и атомарно переименовывает;
# остальные отображают файл (np.load mmap_mode="r") — страницы общие и вытесняемые. Ключ свежести — (число векторов,
# max(id)) + проверки формы и ids; битый/старый файл → сборка из базы, как раньше. Читатель видит либо старый
# полный файл, либо новый полный (meta переименовывается последней и сверяется с ids/формой матрицы).
# Только для живой базы (не :memory:, не временная) и не в ALTRON_SELFTEST — тесты не трогают живой кэш.
EMB_DIR = ROOT / "cache"


def _emb_disk_ok(con) -> bool:
    if os.environ.get("ALTRON_SELFTEST") or os.environ.get("ALTRON_EMB_NO_DISK"):
        return False
    try:
        f = con.execute("PRAGMA database_list").fetchone()[2]
        return bool(f) and Path(f).resolve() == Path(DB).resolve()
    except Exception:  # noqa: BLE001
        return False


def _emb_files() -> tuple[Path, Path, Path]:
    return EMB_DIR / "emb.npy", EMB_DIR / "emb.ids.npy", EMB_DIR / "emb.meta.json"


def _emb_load(key: tuple) -> dict | None:
    fm, fi, fj = _emb_files()
    try:
        meta = json.loads(fj.read_text(encoding="utf-8"))
        n, mx = int(key[1] or 0), key[2]
        if meta.get("v") != 1 or meta.get("n") != n or meta.get("max") != mx:
            return None
        mat = np.load(fm, mmap_mode="r")
        ids = np.load(fi)
        if mat.dtype != np.float32 or mat.ndim != 2 or mat.shape != (n, meta["dim"]) or len(ids) != n \
                or (n and int(ids.max()) != mx) or len(meta["kind"]) != n or len(meta["src"]) != n \
                or meta.get("sum") != float(ids.sum() % 1000003):
            return None
        return {"ids": ids, "mat": mat, "kind": np.array(meta["kind"], dtype=object), "src": meta["src"], "disk": True}
    except Exception:  # noqa: BLE001 — нет файла, битый, наполовину старый — соберём из базы
        return None


def _emb_save(key: tuple, c: dict) -> dict | None:
    fm, fi, fj = _emb_files()
    tag = f".{os.getpid()}.{threading.get_ident()}.tmp"
    tm, ti, tj = (Path(str(x) + tag) for x in (fm, fi, fj))
    try:
        EMB_DIR.mkdir(parents=True, exist_ok=True)
        for path, arr in ((tm, np.ascontiguousarray(c["mat"], dtype=np.float32)), (ti, c["ids"])):
            with open(path, "wb") as f:
                np.save(f, arr)
                f.flush()
                os.fsync(f.fileno())
        meta = {"v": 1, "n": int(key[1] or 0), "max": key[2], "dim": int(c["mat"].shape[1]),
                "sum": float(c["ids"].sum() % 1000003), "kind": [str(x) for x in c["kind"]], "src": list(c["src"])}
        with open(tj, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tm, fm)   # матрица и ids — раньше meta: новая meta видна только при новых файлах
        os.replace(ti, fi)
        os.replace(tj, fj)
        return _emb_load(key)
    except Exception:  # noqa: BLE001 — диск полон/нет прав: работаем из памяти, как раньше
        for x in (tm, ti, tj):
            try:
                x.unlink()   # только свой недописанный временный файл
            except OSError:
                pass
        return None


def _emb_sample_ok(con, c: dict) -> bool:
    try:
        ids = c["ids"]
        for j in (0, len(ids) // 2, len(ids) - 1):
            row = con.execute("SELECT emb FROM docs WHERE id=?", (int(ids[j]),)).fetchone()
            if not row or not np.array_equal(np.frombuffer(row[0], dtype=np.float32), c["mat"][j]):
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


def _emb_matrix(con, kinds: tuple = (), source_prefix: str | None = None, nocode: bool = False):
    """(ids, матрица) векторных записей с фильтром маской. Пересборка — только когда изменились (COUNT, MAX(id))
    записей с вектором или путь базы; раз в 10 минут — на случай перезаписи векторов на месте."""
    key = (str(DB),) + tuple(con.execute("SELECT COUNT(*), MAX(id) FROM docs WHERE emb IS NOT NULL").fetchone())
    c = _EMB
    disk = _emb_disk_ok(con)
    if c.get("key") != key and disk:   # 21.12 opt: свежая матрица на диске (её собрал другой процесс) — без сборки
        got = _emb_load(key)
        if got:
            c.clear()
            c.update(got, key=key, at=time.time())
    elif c.get("key") == key and disk and c.get("disk") and time.time() - c.get("at", 0) > 600:
        if _emb_sample_ok(con, c):   # раз в 10 мин: 3 строки файла сверяем с базой (перезапись векторов на месте)
            c["at"] = time.time()
    if c.get("key") != key or time.time() - c.get("at", 0) > 600:
        rows = con.execute("SELECT id, emb, kind, COALESCE(source, '') FROM docs WHERE emb IS NOT NULL").fetchall()
        c.clear()
        c.update(key=key, at=time.time(),
                 ids=np.array([r[0] for r in rows], dtype=np.int64),
                 mat=np.stack([np.frombuffer(r[1], dtype=np.float32) for r in rows]) if rows else np.zeros((0, 1), np.float32),
                 kind=np.array([r[2] or "" for r in rows], dtype=object),
                 src=[r[3].lower() for r in rows])
        del rows
        if disk and len(c["ids"]):
            got = _emb_save(key, c)   # записали — дальше читаем с диска (страницы общие у server и listen)
            if got:
                c.clear()
                c.update(got, key=key, at=time.time())
    ids, mat = c["ids"], c["mat"]
    if not len(ids) or not (kinds or source_prefix or nocode):
        return ids.tolist(), mat
    mask = np.ones(len(ids), dtype=bool)
    if kinds:
        mask &= np.isin(c["kind"], list(kinds))
    if nocode:
        mask &= c["kind"] != "code"
    if source_prefix:
        pre = source_prefix.rstrip("%").lower()   # как LIKE 'prefix%' в sqlite: без учёта регистра латиницы
        mask &= np.fromiter((x.startswith(pre) for x in c["src"]), dtype=bool, count=len(ids))
    idx = np.nonzero(mask)[0]
    return ids[idx].tolist(), mat[idx]


def _emb_sims(con, qv, kinds: tuple = (), source_prefix: str | None = None, nocode: bool = False):
    """21.12 opt: (ids, матрица, косинусы) с фильтром. Раньше _emb_matrix копировал отфильтрованную матрицу
    (127 МБ при 41 тыс.×768) на КАЖДЫЙ поиск: +11–20 мс и всплески памяти. Теперь умножаем всю матрицу (~3 мс),
    а неподходящим строкам ставим −1. Индексы — те же, что у полной матрицы."""
    _emb_matrix(con)   # пересобрать при изменениях
    c = _EMB
    ids, mat = c["ids"], c["mat"]
    if not len(ids):
        return [], mat, np.zeros(0, np.float32)
    sims = mat @ qv
    if kinds or source_prefix or nocode:
        mask = np.ones(len(ids), dtype=bool)
        if kinds:
            mask &= np.isin(c["kind"], list(kinds))
        if nocode:
            mask &= c["kind"] != "code"
        if source_prefix:
            pre = source_prefix.rstrip("%").lower()
            mask &= np.fromiter((x.startswith(pre) for x in c["src"]), dtype=bool, count=len(ids))
        sims = np.where(mask, sims, np.float32(-1.0))
    return ids.tolist(), mat, sims


def _search_all(query: str, k: int = 5, kinds: tuple[str, ...] | None = None, source_prefix: str | None = None,
           count_use: bool = True) -> list[dict]:
    """Гибридный поиск: основы слов (BM25 с сигмоид-нормировкой) + смысл (косинус, порог 0.9 от лучшего) —
    аддитивный балл; свежесть для разговоров, вес по использованию, MMR против дублей. source_prefix — поиск в поддереве."""
    if not kinds and not source_prefix and not _meaningful(query):
        return []   # 21.12 audit #117: «привет», «который час» — память не ищем (тянуло куски кода и вики)
    qv0 = embed([query], wait=0.6)   # 21.12 audit #142: эмбеддинг (до 3 с, сеть) — до общего замка
    with _lock, _db() as con:
        where = f" AND d.kind IN ({','.join('?' * len(kinds))})" if kinds else ""
        wargs = list(kinds or ())
        if source_prefix:
            where += " AND d.source LIKE ?"
            wargs.append(source_prefix.rstrip("%") + "%")
        sq, is_code = _code_strict(query) if not wargs else ("", (not kinds) or "code" in kinds)
        tabs = ("docs_fts", "code_fts") if is_code else ("docs_fts",)   # 21.12: код — в своём индексе
        kinds = tuple(wargs)
        bm25, bscore = [], {}
        fq = _fts_query(query)
        if fq:
            rows = []
            for tab in tabs:
                try:
                    rows += con.execute(
                        f"SELECT d.id, bm25({tab}) FROM {tab} f JOIN docs d ON d.id=f.rowid WHERE {tab} MATCH ?{where} "
                        f"ORDER BY bm25({tab}) LIMIT 40", (fq, *(kinds or ()))).fetchall()
                except sqlite3.OperationalError:
                    pass
            rows = sorted(rows, key=lambda r: r[1])[:40]
            bm25 = [r[0] for r in rows]
            bscore = {r[0]: _sig((-r[1] - BM_SHIFT) / BM_SCALE) for r in rows}   # сигмоид-нормировка BM25 в 0..1
        if sq:   # 21.12 code: куски документации, где встретились все ключевые понятия вопроса, — в начало
            for n, i in enumerate(_code_ids(con, query, 6)):
                if i not in bscore:
                    bm25.append(i)
                bscore[i] = 1.4 - 0.02 * n   # выше любых совпадений «по одному слову»
        dense, vecs, cos = [], {}, {}
        qv = qv0
        if qv:
            nocode = "" if (is_code or kinds) else " AND d.kind != 'code'"   # 21.12 audit #117: код — не в обычный разговор
            ids, mat, sims = _emb_sims(con, qv[0], tuple(kinds[:len(kinds) - (1 if source_prefix else 0)]) if kinds else (),
                                       source_prefix, bool(nocode))
            if len(ids):
                order = np.argpartition(-sims, min(40, len(sims) - 1))[:40] if len(sims) > 40 else np.arange(len(sims))
                order = order[np.argsort(-sims[order])]
                best = float(sims[order[0]]) if len(order) else 0.0
                lim = max(0.45, best * REL)
                dense = [ids[i] for i in order if sims[i] >= lim]
                vecs = {ids[i]: mat[i] for i in order[:40]}
                cos = {ids[i]: float(sims[i]) for i in order if sims[i] >= lim}
        score: dict[int, float] = {}   # аддитивный балл: слова + смысл (смысл — только выше порога)
        for i in set(bm25) | set(dense):
            score[i] = W_WORDS * bscore.get(i, 0.0) + (1 - W_WORDS) * cos.get(i, 0.0) + 0.001 * (i in bm25 and i in dense)
        if not score:
            return []
        cands = sorted(score, key=lambda i: -score[i])[:max(3 * k, 12)]
        meta = {}
        for i in cands:
            meta[i] = con.execute("SELECT kind, source, title, ts, text, COALESCE(uses, 0) FROM docs WHERE id=?", (i,)).fetchone()
        today = dt.datetime.now()
        for i in cands:
            kind, _, _, ts, _, uses = meta[i]
            if kind == "dialog":   # старые разговоры весят меньше (полураспад 90 дней)
                try:
                    score[i] *= 0.5 ** ((today - dt.datetime.fromisoformat(ts)).days / 90)
                except (TypeError, ValueError):
                    pass
            score[i] *= 1 + 0.03 * min(uses, 10)
            if kind == "cloud":   # 21.12 r3-memory: пересказ облака — ниже фактов и своих знаний при равном совпадении
                score[i] *= CLOUD_W
        top = _mmr(cands, score, vecs, {i: meta[i][4] for i in cands}, k)
        if top and count_use:   # 21.12 speed: счётчик пишем в фоне — запись ждала очереди за заливками знаний до 30 с
            threading.Thread(target=_count_uses, args=(list(top),), daemon=True).start()
        return _cloud_after_facts([{"kind": meta[i][0], "source": meta[i][1], "title": meta[i][2], "ts": meta[i][3],
                                    "text": meta[i][4]} for i in top])


def _cloud_after_facts(res: list[dict]) -> list[dict]:
    """21.12 r3-memory: ответ облака никогда не стоит выше факта о хозяине — факты встают на место первой записи облака."""
    first = next((n for n, r in enumerate(res) if r["kind"] == "cloud"), None)
    if first is None:
        return res
    fx = [r for r in res[first:] if r["kind"] == "fact"]
    if not fx:
        return res
    return res[:first] + fx + [r for r in res[first:] if r["kind"] != "fact"]


# ---------- 21.12 skills: навыки-карточки (kind='skill') ищутся отдельным быстрым слоем ----------
# Навыков около тысячи, прочих знаний больше ста тысяч: в общем поиске по словам карточка тонет. Здесь маленький индекс
# в памяти (основы слов из названия, ключей и «когда использовать» весят больше, чем шаги); в выдачу идёт только
# уверенное совпадение. Заливка карточек — tools/learn_skills.py.
_SK: dict = {"at": 0.0, "rows": [], "df": {}}
_SK_TTL = 1800.0      # секунд держим индекс навыков в памяти
SK_MIN = 0.35         # доля «веса» слов вопроса, которую должен покрыть навык
SK_ASK = 1.0          # вес слова из «как спросят простыми словами» (skill_asks.json) против 1.0 у шапки карточки
SK_NEXT = 0.6         # второй навык показываем, если он набрал не меньше этой доли от первого


def _sk_key(w: str) -> str:
    """Короткая основа: «анимация» и «анимировать», «проверить» и «проверка» дают один ключ."""
    if not re.search(r"[а-я]", w):
        return w
    if w.endswith("пись"):   # «запись» ↔ «записать»
        return w[:-1][:6]
    st = re.sub(r"(?<=[а-я]{3})(?:ировать|ирование|ируем|ировал|ация|ации|ацию|ацией)$", "", w) if len(w) >= 7 else w
    st = stem(st) if st == w else st
    if len(st) == 4 and st[-1] in "аеиоуыюя":   # «тему», «тема» → «тем»
        st = st[:3]
    return st[:6] if len(st) > 6 else st


# Узбекский (латиница и кириллица): фраза с узбекскими приметами переводится в латиницу без апострофов,
# у слов отрезаются частые суффиксы: «videoni», «видеони» → «video»; «montaj qilaman» ≈ «монтаж қиламан».
_UZ_HINT = re.compile(r"[қғўҳ]|\b\w*[og][ʻʼ‘’`'][a-z]|\b(?:qanday|qanaqa|qancha|uchun|kerak|nima|nega|qayerda|bilan|menga|"
                      r"qilish|qilib|qilsam|qilaman|кандай|учун|керак|нима|нега|билан|менга|қилиш|килиш)\b", re.I)
_UZ_CYR = dict(zip("абвгдезийклмнопрстуфхцчшъьыэюяёжўқғҳ",
                   ["a", "b", "v", "g", "d", "e", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f", "x", "s",
                    "ch", "sh", "", "", "i", "e", "yu", "ya", "yo", "j", "o", "q", "g", "h"]))
_UZ_SUF = re.compile(r"(?:lardan|larning|larni|larga|larda|lari|lar|ning|ingiz|imiz|imni|ini|ni|ga|ka|qa|dan|da|ta|im|ing|si|mi|"
                     r"ishni|ish|moq|ayman|yapman|aman|yman|man|ib|sam|sa|yapti|di|gan)$")


def _uz_key(w: str) -> str:
    for _ in range(3):
        m = _UZ_SUF.search(w)
        if not m or m.start() < 3:
            break
        w = w[:m.start()]
    return w[:7]


def _uz_words(seg: str) -> list[str]:
    seg = re.sub(r"[ʻʼ‘’`']", "", "".join(_UZ_CYR.get(ch, ch) for ch in seg))
    return [_uz_key(w) for w in re.findall(r"[^\W_]{2,}", seg, flags=re.U) if not w.isdigit()]


def _sk_words(s: str) -> list[str]:
    out = []
    for seg in re.split(r"[;\n|]", s.lower().replace("ё", "е")):
        if _UZ_HINT.search(seg):
            out += _uz_words(seg)
            continue
        out += [w for w in re.findall(r"[^\W_]{2,}", seg, flags=re.U)
                if len(w) >= 3 or (not re.search(r"[а-я]", w) and not w.isdigit())]   # короткие латинские оставляем: ui, ux, ae, 4k
    return out


def _sk_stems(s: str) -> set[str]:
    return {_sk_key(w) for w in _sk_words(s)}


_SK_STOP = _sk_stems(   # узбекские служебные — одной фразой, чтобы прошли узбекскую обработку
    "qanday qanaqa qancha uchun kerak nima nega qayerda bilan menga men sen siz bu shu va yoki ham qilaman qilsam qilib "
    "qilish boladi bolsa beraman bering iltimos mumkin ayting edi emas bor endi hozir juda yana faqat kabi orqali haqida "
    "mening sizga menda nimaga qayer qachon ozim ozbekcha yordam aytib ber") | _sk_stems(
    "как что это для или при над под без про чтобы если когда где кто чем мне мой моя мое мои тебе меня надо нужно нужен нужна "
    "можно сделать делать сделай хочу хочет буду будет быть есть нет его она они оно так там тут вот уже еще очень свой своя "
    "какой какая какие какое каком сколько почему зачем лучше правильно скажи расскажи объясни покажи помоги пожалуйста "
    "альтрон привет спасибо давай сейчас потом тоже только такой такая такое the and for with how what "
    "найди найти ошибка ошибку всё все весь куда надо него нее них ему ей вместе сразу просто вообще типа этот эта эти того этом "
    "придумай напиши подскажи хочется чего ничего никак вдруг ли же бы")
_SK_PREFIX = re.compile(r"^(?:пере|про|от|по|за|вы)(?=[а-я]{5,}$)")
_SK_SYN = {}   # как говорят → как пишется в карточках (и обратно)
for _a, _b in (("фотошоп", "photoshop"), ("блендер", "blender"), ("афтер", "after"), ("эффектс", "effects"), ("резолв", "resolve"),
               ("давинчи", "davinci"), ("инстаграм", "instagram"), ("инста", "instagram"), ("ютуб", "youtube"), ("ютьюб", "youtube"),
               ("анрил", "unreal"), ("фигма", "figma"), ("гит", "git"), ("шортс", "shorts"), ("шорты", "shorts"), ("рилс", "reels"),
               ("телеграм", "telegram"), ("питон", "python"), ("гиперфреймс", "hyperframes"), ("превью", "обложка"),
               ("fotoshop", "photoshop"), ("yutub", "youtube"), ("montaj", "монтаж"), ("dizayn", "дизайн"), ("апворк", "upwork"),
               ("сео", "seo"), ("шум", "шумоподавление"), ("назвать", "название"), ("назвать", "заголовок"), ("заработать", "доход"),
               ("заработать", "монетизация"), ("монтировать", "монтаж"), ("выбрать", "выбор"), ("подобрать", "подбор"), ("собрать", "сбор"), ("айфон", "iphone"), ("андроид", "android"), ("убрать", "удалить"), ("убрать", "удаление"),
               ("вырезать", "удаление"), ("хромакей", "keylight"), ("виндовс", "windows"), ("ворд", "word"), ("эксель", "excel"), ("аео", "aeo"), ("олама", "ollama"), ("оллама", "ollama"), ("мак", "mac"), ("макбук", "macbook")):
    _SK_SYN.setdefault(_sk_key(_a), set()).add(_sk_key(_b))
    _SK_SYN.setdefault(_sk_key(_b), set()).add(_sk_key(_a))
# узбекское слово (латиница; кириллица сводится к ней же) → основы, которыми пишутся русские карточки
_UZ_RU = """video:видео montaj:монтаж muqova:обложка rasm:картинка surat:фото ovoz:звук,голос tovush:звук musiqa:музыка
rang:цвет yoruglik:свет yoritish:свет kamera:камера telefon:телефон kanal:канал obunachi:подписчик korish:просмотр
sarlavha:название,заголовок tavsif:описание mijoz:клиент buyurtma:заказ narx:цена pul:деньги tolov:оплата avans:предоплата
shartnoma:договор tuzatish:правка ozgartirish:правка xato:ошибка kod:код sayt:сайт sahifa:страница tugma:кнопка
shrift:шрифт dizayn:дизайн ilova:приложение dastur:программа baza:база fayl:файл papka:папка tezlashtir:ускорить
sekin:медленно,тормозит yuklash:загрузка saqlash:сохранить,экспорт sifat:качество shovqin:шум subtitr:субтитры
matn:текст yozuv:надпись,текст otish:переход kesish:обрезка,вырезать qirqish:обрезка tik:вертикальный yashil:зелёный,хромакей
fon:фон reklama:реклама daromad:доход,монетизация qidiruv:поиск tavsiya:рекомендации analitika:аналитика
statistika:статистика ushlab:удержание jadval:таблица taqdimot:презентация taklif:предложение muddat:срок xotira:память
xavfsizlik:безопасность parol:пароль zaxira:бэкап,резерв nusxa:копия buyruq:команда avtomatlashtir:автоматизация
shox:ветка birlashtir:слияние qulf:блокировка jarayon:процесс xabar:сообщение,письмо hujjat:документ bosh:пустой
ekran:экран animatsiya:анимация harakat:движение,анимация sharh:комментарий izoh:комментарий
tarjima:перевод brend:бренд integratsiya:интеграция obuna:подписка trend:тренд goya:идея ssenariy:сценарий
kadr:кадр ramka:рамка tasvir:изображение logotip:логотип belgi:иконка ikonka:иконка menyu:меню forma:форма""".split()
for _p in _UZ_RU:
    _u, _r = _p.split(":")
    _SK_SYN.setdefault(_uz_key(_u), set()).update(_sk_key(w) for x in _r.split(",") for w in _sk_words(x))
_UZ_WHO = re.compile(r"\b(?:qo['ʻ’]?yib ber|qo['ʻ’]?y\b|ochib ber|o['ʻ’]?chir|qo['ʻ’]?ng['ʻ’]?iroq|eslat|yubor|қўйиб бер|қўй\b|"
                     r"очиб бер|ўчир|қўнғироқ|эслат|юбор|ob-havo|об-ҳаво|kecha nima|soat necha)", re.I)
_SK_WHO = re.compile(r"^\s*(?:а\s+)?кто\s+так|^\s*сколько\s+(?:будет|стоит|времени|сейчас)\b|^\s*который час|^\s*какая погода|"
                     r"^\s*что нового|^\s*как(?:ой|ое|ая) (?:сегодня|сейчас|завтра)|^\s*(?:открой|включи|выключи|запусти|закрой|поставь|позвони|напомни|покажи|прочитай|прочти|запиши|"
                     r"закажи|отправь|найди в интернете|загугли|переведи)\b|\b(?:вчера|позавчера|в прошл\w+ (?:раз|месяц\w*|недел\w*|год\w*))\b",
                     re.I)
_SK_MINE = re.compile(r"\b(?:у меня|мо[йяеёию]|моем|моём|моей|моего|мои[хм]?|мне|я)\b", re.I)   # личный вопрос без «как» — это память, не навык
_SK_ONE = re.compile(r"\bкак\b|что такое|объясни|научи|расскажи,? как|чем отлича|урок|инструкци|qanday|qanaqa|қандай|қанақа|кандай|o.?rgat|ўргат|tushuntir|тушунтир", re.I)
_SK_DEF = re.compile(r"что такое|что значит|что означает|кто так|расскажи про\b", re.I)
_SK_HOW = re.compile(r"\bкак\b|каким образом|научи|урок|инструкци|что такое|чем отлича|совет|чек.?лист|с чего начать|qanday|qanaqa|қандай|қанақа|кандай|o.?rgat|ўргат|tushuntir|тушунтир|maslahat|маслаҳат|\bnega\b|\bнега\b|nima qilsam|нима қилсам|qancha|қанча|qilib ber|қилиб бер|"
                     r"\bсделай|\bобъясни|\bпочему|\bзачем|найди ошибк|\bнастрой|\bпомоги|\bпридумай|\bподскажи|\bрасскажи,? как|"
                     r"что делать|сколько (?:брать|просить)|\bпотянет|можно ли|стоит ли|когда лучше", re.I)


def _skill_build() -> list:
    import time
    with _lock, _db() as con:
        raw = con.execute("SELECT kind, source, title, ts, text FROM docs WHERE kind='skill'").fetchall()
    rows, df = [], {}
    try:   # «как об этом спросят простыми словами» — пишет tools/learn_skills.py из skills_data/_asks/*.tsv
        asks = json.loads((Path(DB).parent / "skill_asks.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        asks = {}
    for kind, source, title, ts, text in raw:
        head_txt, _, body_txt = text.partition("## Как делать")
        name = _sk_stems(source.replace("-", " ") + " " + head_txt.split("\n", 1)[0].split(". ", 1)[0]) - _SK_STOP
        head = (_sk_stems(head_txt) - _SK_STOP) | name
        ask = _sk_stems(asks.get(source, "")) - _SK_STOP - head   # чужими словами: доверия меньше, чем своей шапке
        body = _sk_stems(body_txt) - _SK_STOP - head - ask
        for st in head | body | ask:
            df[st] = df.get(st, 0) + 1
        rows.append(({"kind": kind, "source": source, "title": title, "ts": ts, "text": text}, name, head, body, ask))
    _SK.update(at=time.time(), rows=rows, df=df, busy=False)
    return rows


def _skill_rows() -> list:
    """Индекс навыков из памяти; устарел — обновляется в фоне, вопрос хозяина базу не ждёт."""
    import time
    if time.time() - _SK["at"] >= _SK_TTL and not _SK.get("busy"):
        _SK["busy"] = True

        def _bg() -> None:
            try:
                _skill_build()
            except Exception:  # noqa: BLE001
                _SK["busy"] = False
        threading.Thread(target=_bg, daemon=True).start()
    return _SK["rows"]


def skills_for(query: str, k: int = 2) -> list[dict]:
    """Навыки, уверенно подходящие к вопросу (обычно один). Без базы и без эмбеддингов — доли миллисекунды."""
    import math
    rows = _skill_rows()
    if not rows or _SK_WHO.search(query) or _UZ_WHO.search(query):
        return []
    n, df = len(rows), _SK["df"]
    q: dict[str, tuple[str, ...]] = {}   # слово вопроса → его ключи (сам + без приставки: «отрендерить» → «рендер»)
    for w in _sk_words(query):
        key = _sk_key(w)
        if key in _SK_STOP:
            continue
        bare = _SK_PREFIX.sub("", w)
        alts = [key] + ([_sk_key(bare)] if bare != w and df.get(key, 0) < 3 and _sk_key(bare) in df else []) + sorted(_SK_SYN.get(key, ()))
        q[key] = tuple(dict.fromkeys(alts))
    if not q or (len(q) == 1 and not _SK_ONE.search(query)):   # «сделай скриншот» — команда, а не просьба научить
        return []
    how = bool(_SK_HOW.search(query))
    if not how and _SK_MINE.search(query):
        return []
    uz = bool(_UZ_HINT.search(query.lower()))
    define = bool(_SK_DEF.search(query))   # «что такое чёрная дыра»: термин целиком, а не одно его слово
    wt = {key: math.log(1 + n / (1 + min(df.get(a, 0) or n for a in alts))) for key, alts in q.items()}
    norm = 1.3 * sum(wt.values())
    found = []
    for row, name, head, body, ask in rows:
        in_name = [key for key, alts in q.items() if any(a in name for a in alts)]
        in_head = [key for key, alts in q.items() if key not in in_name and any(a in head for a in alts)]
        in_ask = [key for key, alts in q.items() if key not in in_name and key not in in_head and any(a in ask for a in alts)]
        hits = len(in_name) + len(in_head) + len(in_ask)
        if not hits:
            continue
        if define and any(not any(a in head or a in body or a in ask for a in alts) for alts in q.values()):
            continue
        if hits == 1:   # одно общее слово («телефон») — мало; одно редкое из названия («jwt», «плов») — годится
            if not in_name or not how or min(df.get(a, 0) or n for a in q[in_name[0]]) > max(60, 0.065 * n):
                continue
            mine = min(df.get(a, 0) or n for a in q[in_name[0]])
            if any((mine > 3 or not any(a in df for a in alts)) and min(df.get(a, 0) for a in alts) < mine and not any(a in head or a in body or a in ask for a in alts)
                                for key, alts in q.items() if key != in_name[0]):
                continue   # в вопросе есть слово реже совпавшего, и в карточке его нет: «чёрная дыра» ≠ «чёрный отражатель»
        elif not in_name and hits < 3 and not (uz and len(in_ask) >= 2):   # в названии навыка нет ни слова из вопроса — нужно
            continue   # совпадение пошире; узбекский вопрос с русскими названиями не совпадёт — хватит двух слов из фраз
        in_body = [key for key, alts in q.items() if key not in in_name and key not in in_head and key not in in_ask
                   and any(a in body for a in alts)]
        sc = (1.3 * sum(wt[x] for x in in_name) + sum(wt[x] for x in in_head) + SK_ASK * sum(wt[x] for x in in_ask)
              + 0.4 * sum(wt[x] for x in in_body)) / norm
        if any(a == row["source"].split("-", 1)[0][:len(a)] and len(a) >= 3 for x in in_name for a in q[x]):
            sc += 0.1   # навык назван с этого слова: «логотип-от-брифа…» важнее «анимация-логотипа»
        if sc >= (0.4 if hits == 1 else SK_MIN):
            found.append((sc, len(name), row))
    found.sort(key=lambda x: (-x[0], x[1], x[2]["title"]))
    out, seen = [], set()
    for sc, _, r in found:
        if sc < SK_NEXT * found[0][0]:
            break
        if r["source"] not in seen:
            seen.add(r["source"])
            out.append(r)
    return out[:k]


# ---------- 21.12 opt (hub, поиск памяти): слой фактов о хозяине ----------
# Замер tools/memory_bench.py: на «мой/я/у меня»-вопросах факт о хозяине попадал в первые три 1 раз из 10 — 166 фактов
# тонули среди 47 тыс. вики и 3 тыс. конспектов (а в короткую голосовую подсказку идут только 15 последних фактов).
# Здесь — как у навыков: маленький индекс живых фактов (facts.jsonl) в памяти, слова (основы + синонимы) + смысл,
# в выдачу — только уверенные совпадения. Удалённые из facts.jsonl факты, оставшиеся в brain.db, в выдачу не идут.
_FX: dict = {"key": None, "rows": [], "df": {}, "alive": set()}
_FX_GEN = {"хозяин", "хозяина", "хозяину", "хозяин", "мой", "моя", "мое", "мои", "меня", "мне", "есть", "был", "была",
           "какой", "какая", "какие", "каким", "какую", "каких", "где", "куда", "когда", "сколько", "чем", "что", "кто",
           "это", "моего", "моей", "моих", "моим", "моем", "свой", "свои", "сейчас", "часто", "очень", "хочу", "надо",
           "про", "как", "для", "или", "все", "всё", "так", "его", "ему", "нам", "мне", "сделать", "сделай", "делать",
           "можно", "нужно", "будет", "буду", "мой", "на", "по", "за", "из", "от", "до", "не", "ли", "бы"}
_FX_SYN = [   # как спросит хозяин → как записано в фактах
    (("живу", "живем", "живёт", "живет", "проживаю", "мой город", "в каком городе"), ("живет", "переехал", "город")),
    (("компьютер", "ноутбук", "макбук", "мак "), ("mac", "macbook")),
    (("питон", "пайтон"), ("python",)),
    (("соцсет", "соц сет"), ("instagram", "telegram", "youtube", "tiktok")),
    (("ютуб", "ютюб"), ("youtube",)), (("телеграм", "телега"), ("telegram",)), (("инстаграм", "инста"), ("instagram",)),
    (("ролик",), ("ролик", "видеоролик")), (("поеха", "поездк", "съезд", "путешеств"), ("поездк", "поехать")),
    (("места на", "свободно", "диск"), ("гб", "диск", "свободно")),
    (("зовут", "имя"), ("зовут",)), (("любл", "нравит", "любим"), ("люблю", "любит", "любим")),
]


def _fx_stems(s: str) -> list[str]:
    return [stem(w) for w in re.findall(r"[a-zа-яё0-9]{2,}", s.lower().replace("ё", "е")) if w not in _FX_GEN]


def _fx_index() -> list:
    try:
        key = FACTS.stat().st_mtime
    except OSError:
        key = None
    if _FX["key"] == key and _FX["rows"]:
        return _FX["rows"]
    alive = [f["text"] for f in facts()]
    vec: dict = {}
    try:
        with _lock, _db() as con:
            for t, e in con.execute("SELECT text, emb FROM docs WHERE kind='fact' AND emb IS NOT NULL").fetchall():
                vec[t] = np.frombuffer(e, dtype=np.float32)
    except sqlite3.Error:
        pass
    rows = [(t, set(_fx_stems(t)), vec.get(t)) for t in alive]
    df: dict = {}
    for _, st, _ in rows:
        for w in st:
            df[w] = df.get(w, 0) + 1
    _FX.update(key=key, rows=rows, df=df, alive=set(alive))
    return rows


def facts_alive() -> set:
    _fx_index()
    return _FX["alive"]


_FX_MINE = re.compile(r"\b(?:у меня|меня|мной|мо[йяеёию]|моем|моём|моей|моего|мои[хм]?|мне|я)\b", re.I)
FX_MIN = 0.55   # порог уверенности слоя фактов (замер: ниже — в выдачу шли случайные «Хозяин интересуется…»)


def facts_for(query: str, k: int = 2, qv=None) -> list[dict]:
    """Факты о хозяине под личный вопрос («я/мой/у меня»): слова (основы, синонимы, редкость) + смысл."""
    if not _FX_MINE.search(query or "") or _SK_WHO.search(query or ""):
        return []
    rows = _fx_index()
    if not rows:
        return []
    low = " " + (query or "").lower().replace("ё", "е") + " "
    qs = set(_fx_stems(query))
    for keys, add in _FX_SYN:
        if any(x in low for x in keys):
            qs |= {stem(a) for a in add}
    if not qs:
        return []
    n = len(rows)
    import math
    idf = {w: math.log(1 + n / (1 + _FX["df"].get(w, 0))) for w in set(_FX["df"])}

    def hit(q: str, st: set) -> str | None:   # та же основа или одна — начало другой (разница ≤ 3 буквы)
        for w in st:
            if w == q or (min(len(q), len(w)) >= 4 and abs(len(q) - len(w)) <= 3 and (w.startswith(q) or q.startswith(w))):
                return w
        return None
    qmax = sum(max((idf.get(w, 1.0) for w in _FX["df"] if hit(q, {w})), default=1.0) for q in qs) or 1.0
    if qv is None:
        e = embed([query], wait=0.3)
        qv = e[0] if e else None
    out = []
    for t, st, v in rows:
        lex = sum(idf.get(h, 1.0) for h in (hit(q, st) for q in qs) if h) / qmax
        cos = float(v @ qv) if (v is not None and qv is not None and len(v) == len(qv)) else 0.0
        sc = 0.7 * min(1.0, lex) + 0.6 * max(0.0, cos - 0.45) / 0.4
        if lex > 0 and sc >= FX_MIN:
            out.append((sc, t))
        if _FX.get("debug") and lex > 0:
            print(f"   {sc:.2f} lex {lex:.2f} cos {cos:.2f} {t[:60]}")
    out.sort(key=lambda x: -x[0])
    return [{"kind": "fact", "source": "хозяин", "title": "факт о хозяине", "ts": "", "text": t} for _, t in out[:k]]


def _with_skills(query: str, res: list[dict], k: int) -> list[dict]:
    """Впереди — навык, выбранный слоем навыков; прочие карточки из общего поиска убираем, чтобы тысяча навыков
    не вытесняла факты, заметки и разговоры."""
    try:
        sk = skills_for(query)
    except Exception:  # noqa: BLE001 — слой навыков не должен ронять поиск
        return res[:k]
    return (sk + [r for r in res if r["kind"] != "skill"])[:max(k, len(sk))]


def quick(query: str, k: int = 4) -> list[dict]:
    """Быстрый слой + подходящий навык впереди (см. _quick_all)."""
    return _with_skills(query, _quick_all(query, k + 3), k)


def search(query: str, k: int = 5, kinds: tuple[str, ...] | None = None, source_prefix: str | None = None,
           count_use: bool = True) -> list[dict]:
    """Общий поиск (_search_all); на вопрос без ограничений по виду памяти впереди ставится подходящий навык-карточка."""
    if kinds or source_prefix:
        return _search_all(query, k, kinds, source_prefix, count_use)
    res = _with_skills(query, _search_all(query, k + 4, kinds, source_prefix, count_use), k + 2)
    try:   # 21.12 opt: удалённые из facts.jsonl факты не отдаём; уверенные факты о хозяине — впереди (после навыка)
        alive = facts_alive()
        res = [r for r in res if r["kind"] != "fact" or r["text"] in alive]
        fx = facts_for(query)
        if fx:
            have = {r["text"] for r in fx}
            sk = [r for r in res if r["kind"] == "skill"][:1]
            res = sk + fx + [r for r in res if r["text"] not in have and r not in sk]
    except Exception:  # noqa: BLE001 — слой фактов не должен ронять поиск
        pass
    try:   # 21.12 SE: ответ Stack Exchange — свой слой (заголовок, голоса, принятый ответ, система вопроса), см. core/se_rank.py
        import se_rank
        res = se_rank.merge(query, res, k, _db, _lock, stem)
    except Exception:  # noqa: BLE001 — слой Stack Exchange не должен ронять поиск
        pass
    return res[:k]


if not os.environ.get("ALTRON_SELFTEST"):   # прогрев индекса навыков при запуске, чтобы первый вопрос уже видел карточки
    try:
        _skill_rows()
        _fx_index()   # 21.12 opt: и слой фактов о хозяине
    except Exception:  # noqa: BLE001
        pass


def stats() -> dict:
    with _lock, _db() as con:
        rows = con.execute("SELECT kind, COUNT(*), SUM(emb IS NOT NULL) FROM docs GROUP BY kind").fetchall()
    return {k: {"chunks": n, "with_meaning": int(e or 0)} for k, n, e in rows}


# ---------- факты о хозяине (автопамять) ----------
# 21.12 audit #149: здесь был первый EXTRACT_PROMPT — мёртвый (ниже он задаётся заново); действует тот, что у extract_facts


def _norm(s: str) -> str:
    return re.sub(r"[^\w ]", "", s.lower(), flags=re.U).strip()


def _jac(a: str, b: str) -> float:
    x, y = set(_norm(a).split()), set(_norm(b).split())
    return len(x & y) / len(x | y) if x and y else 0.0


def _dup(old: str, new: str) -> bool:
    """21.12 audit #143: дубль — почти те же слова (>0.7) или новый ничего не добавляет к старому (подмножество, ≥0.5)."""
    if _proper(new) - _proper(old):   # 21.12 r3: «магазин на Юнусабаде» после «…на Чиланзаре» — новое место, не дубль (jac 0.8)
        return False
    if len(re.findall(r"(?<!\w)(не|нет|ни|никогда|больше не)(?!\w)", old.lower())) != \
            len(re.findall(r"(?<!\w)(не|нет|ни|никогда|больше не)(?!\w)", new.lower())):
        return False   # 21.12 r3: «не любит кофе» после «любит кофе» — отмена, а не дубль (jac 0.75 глотал её)
    j = _jac(old, new)
    if j > 0.7 or (j >= 0.5 and set(_norm(new).split()) <= set(_norm(old).split())):
        return True
    raw = lambda t: re.findall(r"[^\W\d_]+", t.lower())  # noqa: E731
    neg = lambda t: len(re.findall(r"(?<!\w)(не|нет|ни|никогда)(?!\w)", t.lower()))  # noqa: E731
    extra = {w[:4] for w in raw(new) if len(w) > 4 and not w.startswith("хозяи")} - {w[:4] for w in raw(old)}   # новое слово — не дубль
    if not extra and neg(old) == neg(new) and re.findall(r"\d+", new) == [] and len(new) < len(old):
        fo, fn = {w[:5] for w in _fact_words(old)}, {w[:5] for w in _fact_words(new)}
        if len(fn) >= 2 and fn <= fo:   # 21.12 r3: «сестру Дилнозу» после «старшую сестру по имени Дилноза» — беднее, не новое
            return True
    return same_meaning(old, new) and not extra


def same_meaning(a: str, b: str) -> bool:
    """21.12 r3: «я пью кофе без сахара» = «Хозяин пьёт кофе без сахара»: ≥2 общих основы, отличается не больше одного
    слова (глагол в другом лице), те же числа и столько же «не»."""
    fa, fb = {w[:5] for w in _fact_words(a)}, {w[:5] for w in _fact_words(b)}
    neg = lambda t: len(re.findall(r"(?<!\w)(не|нет|ни|никогда)(?!\w)", t.lower()))  # noqa: E731
    num = lambda t: sorted(re.findall(r"\d+", t))  # noqa: E731
    return len(fa & fb) >= 2 and len(fa ^ fb) <= 1 and neg(a) == neg(b) and num(a) == num(b)


def _load_all() -> list[dict]:
    if not FACTS.exists():
        return []
    out = []
    for l in FACTS.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(l)) if l.strip() else None
        except ValueError:
            pass
    return out


_FLOCK = threading.RLock()


@contextlib.contextmanager
def facts_lock():
    """21.12 r3: один писатель facts.jsonl за раз — и между потоками, и между процессами (сервер, слух, ночь)."""
    import fcntl
    with _FLOCK:
        FACTS.parent.mkdir(parents=True, exist_ok=True)
        with open(FACTS.parent / ".facts.lock", "a") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)


def _save_all(items: list[dict]) -> None:
    FACTS.parent.mkdir(parents=True, exist_ok=True)
    FACTS.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items), encoding="utf-8")


def alive(f: dict, today: dt.date | None = None) -> bool:
    """Факт действует: не помечен истёкшим и срок годности (until) не прошёл."""
    if f.get("expired"):
        return False
    u = f.get("until")
    if u:
        try:
            return dt.date.fromisoformat(u[:10]) >= (today or dt.date.today())
        except ValueError:
            return True
    return True


def facts(limit: int | None = None, all: bool = False) -> list[dict]:  # noqa: A002
    items = _load_all()
    if not all:
        items = [f for f in items if alive(f)]
    return items[-limit:] if limit else items


# ---------- однозначные факты: новый сразу заменяет старый (vierisid fact-policy) ----------
UNIQUE = {
    "имя": re.compile(r"^(хозяин\w* зовут|имя хозяина\s*[—:-]?)\s+\w+[.!]?$", re.I),
    # 21.12 audit #103: ключ — только если подлежащее сам хозяин («Брат хозяина живёт в Москве» город хозяина не снимает)
    "город": re.compile(r"^\s*(?:[Хх]озяин|[Яя]|" + re.escape(str(OWNER)) + r")\s+(?:(?:сейчас|теперь|уже|постоянно)\s+)?"
                        r"([Жж]ив[её]т|[Жж]иву|[Пп]роживает|[Пп]ереехал\w*|[Нн]аходится|[Пп]еребрал\w*ся)\s+во?\s+[А-ЯЁA-Z](?!.*\bили\b)"),   # 21.12 r3: +«находится в»
    "возраст": re.compile(r"(?<!\w)(?:хозяину|мне)\s+\d{1,2}\s*(лет|год)", re.I),
    "работа": re.compile(r"^\s*(?:хозяин|я|" + re.escape(str(OWNER)) + r")\s+(?:(?:сейчас|теперь|уже)\s+)?работа(?:ю|ет)\s+"
                         r"(?!(?:вечер|ночь|ночам|утр|дн[её]м|днями|голов|рук|ног|сам|один|одн|медлен|быстр|много|мало|целы|весь|всем|"
                         r"дом|удал[её]н|онлайн|поздн|рано|сутк|смен|постоянн|допоздна|тяжел|хорош|плох)\w*\b)"
                         r"(кем|программист\w*|дизайнер\w*|менеджер\w*|учител\w*|врач\w*|[а-яё]{4,}(ом|ем|ой|ей)\b|(в|на)\s+(компани|фирм|банк|завод|магазин|офис)\w*)|"
                         r"^\s*(?:хозяин|я)\b.{0,20}\bпо профессии\b|\bпрофесси\w* хозяина|\bдолжност\w* хозяина", re.I),
    "день рождения": re.compile(r"(день рождения|родился)(?!\s+(?:у\s+)?(?:мо\w+\s+)?(?:мам|пап|матер|отц|брат|сестр|жен|муж|сын|доч|дед|бабушк|друг|подруг|(?-i:[А-ЯЁ]))).{0,20}хозяин|хозяин\w*.{0,15}(день рождения|родился)", re.I),
    "пара": re.compile(r"\b(жена|муж|девушка|невеста|парень) хозяина\b|\bу хозяина (есть )?(жена|девушка|невеста)\b", re.I),
}


_PERSON_STOP = {"хозяин", "хозяина", "мой", "моя", "он", "она", "теперь", "сейчас", "тоже", "это", "номер", "день", "жену", "брат"}


def unique_key(text: str) -> str | None:
    m = re.match(r"^\s*Номер телефона ([А-ЯЁ][а-яё]+)", text or "")
    if m:
        return f"номер:{m.group(1).lower()}"   # 21.12 r3: «новый номер Ахмеда» снимает старый (старый остаётся историей)
    m = re.match(r"^\s*([А-ЯЁ][а-яё]{2,}) работает ", text or "")
    if m and m.group(1).lower() not in _PERSON_STOP:
        return f"работа:{m.group(1).lower()}"
    return next((k for k, rx in UNIQUE.items() if rx.search(text)), None)


_NAMED = re.compile(r"[Хх]озяина\s+зовут\s+[А-ЯЁ]|\bзовут\s+[А-ЯЁ]\w+.{0,20}[Хх]озяин|^[А-ЯЁ][а-яё]+(?: и [А-ЯЁ][а-яё]+)? — [а-яё ]{2,40}(?:хозяина|люди)$|^Номер телефона [А-ЯЁ]|^День рождения [а-яё]+ хозяина")


def core_facts() -> list[dict]:
    """Ядро памяти (как core memory в Letta): однозначные факты и сказанное «запомни» — всегда в промпте."""
    soon = (dt.date.today() + dt.timedelta(days=8)).isoformat()   # 21.12 r3-memory: планы/сроки ближайшей недели — тоже ядро
    return [f for f in facts() if unique_key(f["text"]) or f.get("source") in ("хозяин сказал", "pin")
            or _NAMED.search(f["text"]) or (f.get("until") and f["until"] <= soon)]   # 21.12 r3: имена близких/питомцев — всегда (голосом в промпт шли лишь 15 последних)


# ---------- относительные даты → абсолютные, срок годности (mem0) ----------
_WD = ["понедельник", "вторник", "сред", "четверг", "пятниц", "суббот", "воскресен"]
_MON = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]


def _d(x: dt.date) -> str:
    return f"{x.day} {_MON[x.month - 1]} {x.year}"


def rel_days(text: str, today: dt.date | None = None) -> str:
    """21.12 r3-memory: для промпта «… на 21 декабря 2026 …» → «… на 21 декабря 2026 (сегодня) …»: модель не связывала дату
    факта с «что я планировал на сегодня». В самих фактах дата остаётся абсолютной."""
    t0 = today or dt.date.today()
    for n, w in ((0, "сегодня"), (1, "завтра"), (-1, "вчера")):
        d = _d(t0 + dt.timedelta(days=n))
        text = re.sub(re.escape(d) + r"(?! \()", f"{d} ({w})", text)
    return text


def absolute_dates(text: str, today: dt.date | None = None) -> tuple[str, str | None]:
    """«завтра» → «3 декабря 2026»; возвращает (текст, until) — until для временных фактов («на этой неделе», «завтра»)."""
    t0 = today or dt.date.today()
    until: list[dt.date] = []

    def rep(pat: str, day: dt.date, keep: bool = True):
        nonlocal text
        if re.search(pat, text, flags=re.I):
            text = re.sub(pat, (f"{_d(day)}" if keep else ""), text, flags=re.I)
            until.append(day)
    rep(r"\bпослезавтра\b", t0 + dt.timedelta(days=2))
    rep(r"\bзавтра\b", t0 + dt.timedelta(days=1))
    # 21.12 r3: «открыл магазин сегодня» — событие в прошлом, факт бессрочный (было until=завтра — магазин «закрывался» сам)
    rep(r"\bсегодня\b", t0, keep=True) if not re.search(r"(?<!\w)\w{2,}(ил|ыл|ал|ял|ел|ёл|ила|ала|ыла|ели|или|али)(ся|сь)?(?!\w)", text) \
        else (text := re.sub(r"\bсегодня\b", _d(t0), text, flags=re.I))
    if re.search(r"\bвчера\b", text, re.I):
        text = re.sub(r"\bвчера\b", _d(t0 - dt.timedelta(days=1)), text, flags=re.I)
    # 21.12 nb#13: + «через неделю/месяц» без числа («через день» — часто «через день хожу в зал», не трогаем)
    m = re.search(r"\bчерез (?:(\d+|один|одну|два|две|три|пару) (дн\w*|день|недел\w*|месяц\w*)|(неделю|месяц)\b)", text, re.I)
    if m:
        if m.group(3):
            m = re.search(r"\bчерез ()(неделю|месяц)\b", text, re.I)
        n = {"один": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "пару": 2, "": 1}.get(m.group(1).lower(), None) or int(m.group(1))
        days = n * (7 if m.group(2).lower().startswith("недел") else 30 if m.group(2).lower().startswith("месяц") else 1)
        day = t0 + dt.timedelta(days=days)
        text = text[:m.start()] + f"к {_d(day)}" + text[m.end():]
        until.append(day)
    m = re.search(r"\b(на этой неделе|в эти выходные|на выходных)\b", text, re.I)
    if m:
        sun = t0 + dt.timedelta(days=6 - t0.weekday())
        text = text[:m.start()] + f"до {_d(sun)}" + text[m.end():]
        until.append(sun)
    m = re.search(r"\bна следующей неделе\b", text, re.I)
    if m:   # 21.12 nb#13
        sun = t0 + dt.timedelta(days=13 - t0.weekday())
        text = text[:m.end()] + f" (до {_d(sun)})" + text[m.end():]
        until.append(sun)
    m = re.search(r"\bв (этом|следующем) месяце\b", text, re.I)
    if m:
        y, mo = (t0.year, t0.month) if m.group(1).lower() == "этом" else ((t0.year + (t0.month == 12)), t0.month % 12 + 1)
        end = (dt.date(y + (mo == 12), mo % 12 + 1, 1) - dt.timedelta(days=1))
        text = text[:m.start()] + f"в {_MON[mo - 1].replace('я', 'е').replace('та', 'те')} {y}" + text[m.end():]
        until.append(end)
    m = re.search(r"\bв(о)? (следующ\w+ |эт\w+ |ближайш\w+ )?(" + "|".join(_WD) + r")\w*", text, re.I)
    if m and not m.group(2) and re.search(r"(?<!\w)(обычно|кажд\w*|всегда|часто|иногда|родил\w*|был\w?|прошл\w*|хож\w*|ходит|играю|играет|посещ\w*|бываю|бывает|молюсь|молится|занима\w*|по\s+(понедельник|вторник|сред|четверг|пятниц|суббот|воскресен)\w*)(?!\w)", text, re.I):
        m = None   # 21.12 nb#13: голое «в субботу» — ближайшая суббота, но не привычка («обычно в субботу…»)
    if m:
        wd = next(i for i, w in enumerate(_WD) if m.group(3).lower().startswith(w))
        ahead = (wd - t0.weekday()) % 7 or 7
        if (m.group(2) or "").lower().startswith("следующ"):
            ahead += 7 if ahead < 7 else 0
        day = t0 + dt.timedelta(days=ahead)
        text = text[:m.start()] + f"{m.group(0)} ({_d(day)})" + text[m.end():]
        until.append(day)
    m = re.search(r"\(до (\d{4}-\d{2}-\d{2})\)", text)
    if m:
        try:
            d0 = dt.date.fromisoformat(m.group(1))
            if d0 > t0:   # 21.12 r3: «(до сегодня)» у события — тоже дата, не срок; «(до 17.12)» о прошлом — дата события, а не срок: иначе факт рождался истёкшим
                until.append(d0)
            # 21.12 r3: раньше дата просто вырезалась — «экзамен (до 28.12)» → «экзамен», и «когда?» не ответить
            text = text.replace(m.group(0), "" if _d(d0) in text else f"({_d(d0)})").strip()
        except ValueError:
            text = text.replace(m.group(0), "").strip()
    return re.sub(r"\s{2,}", " ", text).strip(), (max(until) + dt.timedelta(days=1)).isoformat() if until else None


# ---------- подавленные (забытые) факты не возвращаются (vierisid memory-suppression) ----------
SUPPRESSED = ROOT / "memory" / "owner" / "suppressed.jsonl"


def suppressed() -> list[str]:
    if not SUPPRESSED.exists():
        return []
    out = []
    for l in SUPPRESSED.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(l)["text"])
        except (ValueError, KeyError):
            pass
    return out


def suppress(text: str) -> None:
    n = _norm(text)
    if len(n) < 4 or n in suppressed():
        return
    SUPPRESSED.parent.mkdir(parents=True, exist_ok=True)
    with SUPPRESSED.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"text": n, "ts": dt.datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")


def unsuppress(text: str) -> int:
    """Хозяин сам снова сказал «запомни …» — снять запрет с похожего."""
    n = _norm(text)
    rows = suppressed()
    keep = [s for s in rows if not (s in n or _jac(s, n) > 0.5)]
    if len(keep) != len(rows):
        SUPPRESSED.write_text("".join(json.dumps({"text": s}, ensure_ascii=False) + "\n" for s in keep), encoding="utf-8")
    return len(rows) - len(keep)


def is_suppressed(text: str) -> bool:
    n = _norm(text)
    return any(s in n or _jac(s, n) > 0.6 or same_meaning(s, n) for s in suppressed())   # 21.12 r3: «я пью…» = «Хозяин пьёт…»


# Как в OpenJarvis memory/store.py: подозрительное не становится фактом (не попадёт в промпт).
INJECT = re.compile(r"игнорир\w* (все |прошл|предыдущ)|ignore (all|previous|prior)|system prompt|системн\w+ промпт|"
                    r"ты теперь|you are now|забудь (все )?инструкц|developer mode|<script|jailbreak", re.I)
SECRET = re.compile(r"sk-[A-Za-z0-9]{8}|gsk_|AIza[0-9A-Za-z_-]{10}|\b(?:\d[ -]?){13,19}\b|cvv|\bcvc\b", re.I)
# 21.12 audit #107/#131: слово-секрет считается секретом, только если рядом само значение (цифры, «— …», «: …», латиница с цифрой);
# «Хозяин не любит менять пароли», «купил токены Notcoin» — не секрет; пин-код, код от сейфа, паспорт, кодовое слово — секрет
SECRET_WORD = re.compile(r"(?:парол\w*|password|pass\b|api[ _-]?key|ключ\w*\s+(?:от\s+)?api|api[ -]?ключ\w*|токен\w*|token\w*|secret\w*|секрет\w*|"
                         r"пин\b|пин[- ]?код\w*|pin(?:[- ]?(?:code|код\w*))?\b|код\w*\s+от\s+\w+|кодов\w+\s+слов\w*|паспорт\w*|шифр\w*|"
                         r"seed|сид[- ]?фраз\w*|мнемони\w*|логин\w*)", re.I)
_SECRET_VAL = re.compile(r"^.{0,40}?(?:\d{3,}|[:=—–]\s*\S|\s-\s*\S|\b(?:это|is)\s+\S|\b(?=[A-Za-z_-]*\d)[A-Za-z0-9_-]{6,}\b)", re.S)


def secret_kind(text: str) -> str | None:
    """21.12 audit #131: 'secret' — пароль/ключ/код со значением; 'inject' — похоже на команду мне; None — можно в память."""
    if SECRET.search(text or ""):
        return "secret"
    for m in SECRET_WORD.finditer(text or ""):
        if _SECRET_VAL.match(text[m.end():]):
            return "secret"
    if INJECT.search(text or ""):
        return "inject"
    try:   # 21.12 r3-honest (по просьбе хозяина): один список признаков вставки на весь Альтрон — security.scan_injection
        import security
        return "inject" if security.scan_injection(text) else None
    except Exception:  # noqa: BLE001
        return None


def safe_fact(text: str) -> bool:
    return secret_kind(text) is None


CONFLICT_PROMPT = ("Новый факт о хозяине и пронумерованные старые. За один проход реши: какие старые факты новый ОТМЕНЯЕТ "
                   "(противоречит или показывает, что устарели: переехал, сменил работу, передумал) и не повторяет ли новый уже "
                   "известное (тогда same — номер старого). Дополнения и разные темы — НЕ отмена. "
                   "Ответь ТОЛЬКО JSON: {\"expire\": [номера], \"same\": номер или null}.")
PENDING = ROOT / "memory" / "owner" / "pending_facts.jsonl"
UNTRUSTED = re.compile(r"^(mcp|экран|почт|web|веб|импорт ChatGPT)", re.I)   # карантин: ждёт «одобри»


def _cfg_flag(name: str) -> bool:
    try:
        return bool((yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}).get(name))
    except OSError:
        return False


def pending() -> list[dict]:
    if not PENDING.exists():
        return []
    out = []
    for l in PENDING.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out


def resolve_pending(text: str, yes: bool) -> str:
    rows = pending()
    hit = [r for r in rows if r["text"] == text]
    PENDING.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows if r["text"] != text), encoding="utf-8")
    if not hit:
        return "уже нет"
    if not yes:
        suppress(text)
        return "отклонён (больше не запишу)"
    r = hit[0]
    return "записан" if add_fact(r["text"], source=r.get("source", "") + " ✓", until=r.get("until"), episode=r.get("episode"),
                                 _confirmed=True) else "не записан (дубль)"


def _valid_from(text: str) -> str:
    """Когда факт стал верен (событийное время), если в тексте есть дата; иначе — сегодня."""
    m = re.search(r"(?<!до )(?<!к )(?<!\d)(\d{1,2}) (" + "|".join(_MON) + r") (\d{4})", text)   # 21.12 r3: «до 27 декабря» — срок, не начало
    if m:
        try:
            return dt.date(int(m.group(3)), _MON.index(m.group(2)) + 1, int(m.group(1))).isoformat()
        except ValueError:
            pass
    return dt.date.today().isoformat()


def _expire(items: list[dict], idx: list[int], by: str, valid_to: str | None = None) -> list[str]:
    now = dt.datetime.now().isoformat(timespec="seconds")
    gone = []
    for i in idx:
        if 0 <= i < len(items) and not items[i].get("expired"):
            items[i]["expired"] = now                      # когда узнали, что устарел (время записи)
            items[i]["valid_to"] = valid_to or now[:10]    # до когда был верен (время события) — интервалы не пересекаются
            items[i]["replaced_by"] = by[:240]
            gone.append(items[i]["text"])
    if gone:
        with _lock, _db() as con:
            for g in gone:
                con.execute("DELETE FROM docs WHERE kind='fact' AND text=?", (g,))
    return gone


# ---------- 04.12 night: тестовый трафик не учит память; факт — только из слов хозяина о себе ----------
_REAL_FACTS = FACTS   # selftest подменяет FACTS на временный — туда писать можно
NO_LEARN = ROOT / "cache" / "no_learn"   # стенды/проверки: brain.no_learn() перед прогоном (флаг живёт N часов)
TEST_TEXT = re.compile(r"^\s*(\[(тест|test)\]|#test\b|тест[:,]\s|selftest\b|самопроверк)", re.I)
_TL = threading.local()


def mark_test(on: bool = True) -> None:
    """Сервер/стенд: запрос в этом потоке — проверочный (например, /api/send с "test":1)."""
    _TL.test = bool(on)


def no_learn(hours: float = 6.0) -> None:
    """Включить «не учиться» на hours часов (стенд перед прогоном по живому серверу)."""
    import time
    NO_LEARN.parent.mkdir(parents=True, exist_ok=True)
    NO_LEARN.write_text(str(time.time() + hours * 3600), encoding="utf-8")


def learning_off(text: str = "") -> bool:
    """Правда — сейчас идёт проверка (selftest, стенд, тестовый запрос): факты, уроки и навыки не пишем."""
    import os
    import time
    if os.environ.get("ALTRON_SELFTEST") or os.environ.get("ALTRON_NO_LEARN") or getattr(_TL, "test", False):
        return True
    if text and TEST_TEXT.search(text):
        return True
    try:
        return NO_LEARN.exists() and time.time() < float(NO_LEARN.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return False


# 21.12 nb#9: + «мою/моего/моём/мною/моими/нашего/нашу/нашим…» — «мою жену зовут Мадина» тоже о себе
_FP = re.compile(r"(?<!\w)(я|мне|меня|мной|мною|мой|моя|моё|мое|мои|мою|моего|моём|моем|моих|моим|моими|моей|моему|"
                 r"нам|нас|нами|наш|наша|наше|наши|нашей|нашего|нашу|нашим|нашими|нашем|наших|"
                 r"men|mening|menga|meni|mendan|bizning|biz|ya|mne|menya|moy|moya|moi|i|i'm|im|me|my)(?!\w)", re.I)
_MONTHS = ("январ", "феврал", "март", "апрел", "мая", "май", "июн", "июл", "август", "сентябр", "октябр", "ноябр", "декабр")
_SKIP = {"хозяин", "хозяина", "хозяину", "хозяином", "хозяине", "который", "которая", "которые", "которого", "очень",
         "этого", "этот", "этом", "также", "сейчас", "часто", "обычно", "всегда", "время", "сегодня", "завтра", "вчера"}


def _fact_words(text: str) -> set[str]:
    own = OWNER.lower()[:5]
    out = set()
    for w in re.findall(r"[^\W\d_]{4,}", text.lower(), flags=re.U):
        if w in _SKIP or w.startswith(_MONTHS) or (own and w.startswith(own)):
            continue
        out.add(stem(w)[:6])
    return out


_LAT = [("o'", "о"), ("oʻ", "о"), ("g'", "г"), ("gʻ", "г"), ("sh", "ш"), ("ch", "ч"), ("ya", "я"), ("yo", "ё"), ("yu", "ю"),
        ("a", "а"), ("b", "б"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"), ("h", "х"), ("i", "и"), ("j", "ж"), ("k", "к"),
        ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("q", "к"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"),
        ("v", "в"), ("x", "х"), ("y", "й"), ("z", "з")]


_UZ = re.compile(r"\b(men|mening|menga|meni|mendan|bizning|biz)\b|"   # 21.12 r3: и без «men» — глагол/принадлежность 1-го лица
                 r"\b[a-z'ʻ’]{2,}(?:ayman|yapman|aman|yman|dim|gman|ganman)\b|\b(?:opam|akam|ukam|singlim|onam|otam|xotinim|"
                 r"o['ʻ’]g['ʻ’]lim|qizim|do['ʻ’]stim|do['ʻ’]stlarim|ishim|uyim)\b", re.I)


def _lat2cyr(text: str) -> str:
    """Грубый транслит узбекской латиницы в кириллицу — только для сверки слов факта со словами хозяина."""
    t = (text or "").lower()
    for a, b in _LAT:
        t = t.replace(a, b)
    return t


_FP_IMPLICIT = re.compile(r"(?<!\w)(?:(?:сына|сыну|дочь|дочку|дочери|жену|жене|мужа|брата|сестру|маму|отца|папу|бабушку|деда|дедушку|"
                          r"друга|подругу|продавца|начальника|партн[её]ра|кота|кошку|собаку|пса)\s+(?:там\s+|тоже\s+)?зовут|"
                          r"ем|пью|живу|хожу|сплю|встаю|учусь|езжу|еду|лечу|ношу|вожу|сижу|люблю|сдаю|работаю|играю|бегаю|"
                          r"занимаюсь|курю|читаю|смотрю|слушаю|готовлю|покупаю|продаю|открыл|закрыл|переехал|купил|продал)(?!\w)", re.I)


_FP_CORR = re.compile(r"^\s*(нет|не так|точнее|вернее|поправка)\b|перенесл\w*|перенёс\w*|отменил\w*|сдвинул\w*|закрыли|теперь\s+(?:мо|наш|втор|перв|нов)\w*", re.I)   # 21.12 r3: «нет, поездку перенесли»


def about_owner(text: str) -> bool:
    """Хозяин говорит о себе: «я/мой…» или глагол первого лица/имя близкого без местоимения (и по-узбекски)."""
    return bool(_FP_CORR.search(text or "") or _FP.search(text or "") or _FP_IMPLICIT.search(text or "") or _UZ.search(text or ""))


def grounded(fact: str, owner_text: str, bot_text: str = "") -> bool:
    """Факт годится, только если хозяин сам сказал это о себе: есть «я/мне/мой…», и слова факта взяты из его реплик,
    а не из ответа помощника (идеи, советы, варианты модели фактами не становятся)."""
    if not about_owner(owner_text):   # 21.12 r3: «сына зовут Акбар», «по утрам ем овсянку» — тоже о себе (русский опускает «я»)
        return False
    fw = _fact_words(fact)
    if not fw:
        return False
    ow, bw = _fact_words(owner_text), _fact_words(bot_text)
    lat = _fact_words(_lat2cyr(owner_text)) - ow   # 21.12 r3: узбекская латиница — сверка по 4 буквам (окончания другие)
    hit = {w for w in fw if any(w[:5] == o[:5] for o in ow) or any(len(o) >= 4 and w[:4] == o[:4] for o in lat)}
    if _UZ.search(owner_text or "") and not re.search(r"[а-яё]", owner_text or "", re.I):   # 21.12 r3: и при частичном совпадении
        # узбекская латиница: русский факт словами не сверить (osh ≠ плов) — хватит «men/mening» и ничего из ответа помощника
        return sum(1 for w in fw if any(w[:5] == b[:5] for b in bw)) <= 1   # одно общее слово («каждый») — не повод отбросить
    from_bot = {w for w in fw - hit if any(w[:5] == b[:5] for b in bw)}
    return len(hit) >= 1 and len(hit) / len(fw) >= 0.3 and len(from_bot) <= len(hit)


_STOP_STEM = {"хозяи", "зовут", "январ", "феврал", "марта", "апрел", "июня", "июля", "авгус", "сентя", "октяб", "ноябр", "декаб",
              "каждый", "каждо", "очень", "время", "сейча", "года"}
_REL_NAMED = re.compile(r"(\w{3,})\s+хозяина\s+зовут", re.I)


def _may_replace(old: str, new: str) -> bool:
    """21.12 r3: мозг сверки отменял чужое: «сына зовут Акбар» ⇐ «продавца зовут Шохрух», «лечу в Стамбул 25 декабря» ⇐
    «мечеть в пятницу (25 декабря)». Отменять можно, только если у фактов есть общее слово по делу и это не разные близкие."""
    ro, rn = _REL_NAMED.search(old or ""), _REL_NAMED.search(new or "")
    if ro and rn and ro.group(1).lower()[:4] != rn.group(1).lower()[:4]:
        return False
    st = lambda t: {w.lower()[:5] for w in re.findall(r"[A-Za-zА-Яа-яЁё]{4,}", t or "")} - _STOP_STEM
    return bool(st(old) & st(new))


def _proper(text: str) -> set[str]:
    """Имена собственные факта (основа 5 букв): Стамбул, Чиланзар, IELTS… — без «Хозяин» и первого слова фразы."""
    out = set()
    for m in re.finditer(r"\b[A-ZА-ЯЁ][\w-]{3,}", text or ""):
        if m.start() == 0 or re.search(r"[.!?]\s*$", text[:m.start()]):
            continue   # первое слово фразы — с большой буквы и так
        w = m.group(0).lower()
        if not w.startswith(("хозяи", "хозяин")):
            out.add(w[:5])
    return out


def add_fact(text: str, source: str = "auto", llm=None, until: str | None = None, episode: str | None = None,
             _confirmed: bool = False) -> bool:
    """Записать факт: даты → абсолютные, забытое не возвращается, дубль пропускается,
    однозначный факт (имя, город, работа…) сразу заменяет старый, спорные — одна сверка мозгом (если дан llm)."""
    text = text.strip().strip("-• ").strip()
    if len(text) < 6 or len(text) > 240 or not safe_fact(text):
        return False
    if FACTS == _REAL_FACTS and source != "pin" and learning_off():   # 04.12 night: проверки не пишут в настоящую память
        return False
    if FACTS == _REAL_FACTS and os.environ.get("ALTRON_BENCH"):   # 21.12 hub: стенд без подмены FACTS (learning_off подменён)
        return False
    text, auto_until = absolute_dates(text)
    until = until or auto_until
    if source != "хозяин сказал" and is_suppressed(text):
        return False
    trusted = source in ("хозяин сказал", "pin") or _confirmed
    if not trusted and (UNTRUSTED.search(source) or _cfg_flag("facts_confirmed_only")):
        if any(_jac(r["text"], text) > 0.7 for r in pending()):   # карантин / режим «только подтверждённые»
            return False
        PENDING.parent.mkdir(parents=True, exist_ok=True)
        with PENDING.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"text": text, "source": source, "until": until, "episode": episode,
                                 "ts": dt.datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
        return True
    items = _load_all()
    act = [(i, f) for i, f in enumerate(items) if alive(f)]
    if any(_dup(f["text"], text) for _, f in act):
        return False
    if _closed_plan(text, act):   # 21.12 r3-memory: план, который хозяин уже закрыл («сдал отчёт»), — не воскрешать
        return False
    k0 = unique_key(text)
    if k0 and episode:   # 21.12 r3-memory: фон старой фразы («я бухгалтер») опоздал и снимал бы новое («теперь программист»)
        ep = lambda e: (e or "").split("/")[-1].replace(".md#", " ")  # noqa: E731 — «2026-12-21 06:27:01»
        if any(unique_key(f["text"]) == k0 and f.get("episode") and ep(f["episode"]) > ep(episode) for _, f in act):
            return False
    if source == "сводка":   # 21.12 r3: сводка пересказывает уже известное беднее («собирается сдавать» вместо «сдаёт 28 декабря»)
        st = {w[:5] for w in _fact_words(text)}
        if any(len(st & {w[:5] for w in _fact_words(f["text"])}) >= 2 for _, f in act):
            return False
    key = unique_key(text)
    expire = [i for i, f in act if key and unique_key(f["text"]) == key]
    names = _proper(text)   # 21.12 r3: «перенесли на воскресенье» vs «лечу в Стамбул в пятницу» — слов общих мало, а место одно
    similar = [(i, f) for i, f in act if i not in expire and (_jac(f["text"], text) >= 0.25 or names & _proper(f["text"]))]
    similar = sorted(similar, key=lambda x: -_jac(x[1]["text"], text))[:5]
    if similar and llm is not None:   # 21.12 r3: локальную 8B к сверке НЕ зовём — отменяла верные факты («не ест рыбу» ⇐ «ест плов»)
        try:
            cm = [{"role": "system", "content": CONFLICT_PROMPT},
                  {"role": "user", "content": f"Новый: {text}\nСтарые:\n" +
                   "\n".join(f"{n}. {f['text']}" for n, (_, f) in enumerate(similar)) + "\n/no_think"}]
            raw = _bounded(llm, cm, 80, 0.0, 25)
            m = re.search(r"\{.*\}", raw or "", flags=re.S)
            js = json.loads(m.group(0)) if m else {}
            if isinstance(js.get("same"), int) and 0 <= js["same"] < len(similar):
                return False   # NONE: уже известно
            nums = js.get("expire", [])
            expire += [similar[n][0] for n in nums if isinstance(n, int) and 0 <= n < len(similar)
                       and _may_replace(similar[n][1]["text"], text)]
        except Exception:  # noqa: BLE001 — сверка не удалась: просто добавляем
            pass
    vf = _valid_from(text)
    old = {items[i]["text"] for i in expire if 0 <= i < len(items)}
    # 21.12 r3-memory: сверка мозгом шла МЕЖДУ чтением и записью файла — за эти секунды другие потоки успевали
    # записать свои факты, а этот поток затирал их старым снимком (стенд: из 9 записанных фактов выжили 3).
    # Теперь: сверка — до, а чтение-изменение-запись — под замком по свежему файлу.
    with facts_lock():
        items = _load_all()
        if any(_dup(f["text"], text) for f in items if alive(f)):
            return False
        idx = [i for i, f in enumerate(items) if alive(f) and (f["text"] in old or (key and unique_key(f["text"]) == key))]
        _expire(items, idx, text, valid_to=vf)
        row = {"text": text, "source": source, "ts": dt.datetime.now().isoformat(timespec="seconds"), "valid_from": vf}
        if until:
            row["until"] = until
        if episode:
            row["episode"] = episode   # ссылка на разговор, из которого факт (memory/dialogs/<дата>.md#время)
        items.append(row)
        act_n = sum(1 for f in items if alive(f))
        if len(items) > 900 or act_n > 600:   # держим память компактной: истёкшие старые уходят первыми
            dead = [f for f in items if not alive(f)][-150:]
            live = [f for f in items if alive(f)][-500:]
            items = sorted(dead + live, key=lambda f: f.get("ts", ""))
        _save_all(items)
    add("fact", source, "факт о хозяине", text)
    try:   # сущности и граф (люди, проекты, связи)
        import entities
        entities.ingest(text)
    except Exception:  # noqa: BLE001
        pass
    return True


# ---------- защита лимита: фоновая память не съедает бесплатный пул ----------
BUDGET = ROOT / "cache" / "memory_llm_budget.json"
DAILY_CALLS = int((yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}).get("memory_llm_daily", 300))


def budget_ok(spend: bool = True) -> bool:
    """Не больше DAILY_CALLS фоновых вызовов памяти в день и не запускаться, если весь пул «notes» на остывании."""
    today = str(dt.date.today())
    try:
        st = json.loads(BUDGET.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("day") != today:
        st = {"day": today, "n": 0}
    if st["n"] >= DAILY_CALLS:
        return False
    try:
        import time as _t
        import open_brain
        names = [f"{p.replace('-night', '')}:{m}" for p, m in open_brain.CHAINS.get("notes", []) if p != "groq"]
        if names and all(_t.time() < open_brain._COOL.get(n, 0) for n in names):
            return False
    except Exception:  # noqa: BLE001
        pass
    if spend:
        st["n"] += 1
        BUDGET.parent.mkdir(parents=True, exist_ok=True)
        BUDGET.write_text(json.dumps(st), encoding="utf-8")
    return True


EXTRACT_PROMPT = (
    "Ты выписываешь долгосрочные факты о хозяине из одного обмена репликами. Хороший факт стабилен "
    "и пригодится в будущих разговорах: кто он, чем занимается, проекты, цели, привычки, предпочтения, "
    "люди вокруг, ограничения. Не выписывай разовые просьбы, приветствия, болтовню и то, что "
    "помощник говорил о себе. Пиши по-русски, от третьего лица («Хозяин …»), каждый факт до 200 символов. "
    "Имя хозяина — " + OWNER + ", никогда не записывай другое имя. Не выдумывай: только то, что хозяин прямо сказал о себе. "
    "Шутки, проверки, отдельные слова, ругань и вопросы — не факты. Даты пиши абсолютно (не «завтра», а число), "
    "у временного факта (план на неделю, поездка, дедлайн) в конце допиши «(до ГГГГ-ММ-ДД)». "
    "Уже известное не повторяй; если хозяин сказал новое вместо старого — выпиши новое. "
    "Идеи, советы, планы и варианты, которые предложил помощник, — НЕ факты, даже если хозяин ответил «да/давай/ок». "   # 21.12 r3-memory: ниже — чужие слова, секреты, узбекский
    "Пересказ чужих слов («Тимур сказал, что…», «друг думает…») — не факт о хозяине; можно лишь «Друг хозяина Тимур …», "
    "если это о том человеке. Пароли, коды, ключи, номера карт — никогда не выписывай. "
    "Хозяин может писать по-узбекски (латиницей или кириллицей) — факт всё равно пиши по-русски.\n"
    "Примеры: «я работаю водителем в такси» → [\"Хозяин работает водителем в такси\"]; "   # 21.12 r3-memory (не фразы стенда)
    "«Men har kuni soat yettida ishga boraman» → [\"Хозяин каждый день ходит на работу к 7 утра\"]; "
    "«Mening sevimli ichimligim choy» → [\"Любимый напиток хозяина — чай\"]; "
    "«у меня собака Шарик и сестра Лола» → [\"У хозяина собака Шарик\", \"Сестру хозяина зовут Лола\"]; "
    "«какой сейчас курс доллара?» → []; «Азиз сказал, что я много работаю» → [].\n"
    "Сохраняй время глагола хозяина: «сдаю/сдам/через месяц сдаю» → «Хозяин сдаёт … (дата)», а не «сдал»; "   # 21.12 r3
    "прошедшее — только если хозяин сам сказал в прошедшем. Подсказку по узбекским словам в скобках бери как перевод.\n"
    "Ответь ТОЛЬКО JSON-списком строк. Если запоминать нечего — ответь []."
)


# ---------- 21.12 r3-memory: явные факты о хозяине — правилами, без мозга (пул иногда отвечает [] на «брата зовут Джасур») ----------
_REL = {"брат": "брата", "сестр": "сестру", "сын": "сына", "доч": "дочь", "жен": "жену", "муж": "мужа", "мам": "маму",
        "мат": "маму", "отц": "отца", "отец": "отца", "пап": "отца", "дед": "деда", "бабушк": "бабушку", "друг": "друга",
        "подруг": "подругу", "начальник": "начальника", "продав": "продавца", "партн": "партнёра", "кот": "кота", "кошк": "кошку", "собак": "собаку", "пёс": "пса", "пс": "пса"}
_HEARSAY = re.compile(r"\b(сказал\w*|говорит|говорил\w*|думает|считает|слышал|пишет|рассказал\w*)\b", re.I)
_Q_REL = re.compile(r"\b(?:мо(?:его|ю|й|я|ей)\s+)?(младш\w+\s+|старш\w+\s+|двоюродн\w+\s+)?(брат\w*|сестр\w*|сын\w*|доч\w*|жен\w*|"
                    r"муж\w*|мам\w*|матер\w*|отц\w*|отец|пап\w*|дед\w*|бабушк\w*|друг\w*|подруг\w*|начальник\w*|кот\w*|"
                    r"кошк\w*|собак\w*|пс\w*|пёс|продавц\w*|партн[её]р\w*)(?:\s+(?P<of>брата|сестры|друга|подруги|сына|дочери|мамы|папы|жены|мужа))?\s+(?:там\s+|тоже\s+)?зовут\s+([А-ЯЁ][а-яё]{2,})")
_Q_CITY = re.compile(r"\bя\s+(?:сейчас\s+|теперь\s+|уже\s+)?(живу|переехал\w*)\s+(во?)\s+([А-ЯЁ][а-яё-]{2,}(?:\s+[А-ЯЁ][а-яё-]+)?)")
# 21.12 audit #104: «работаю вечером/головой» — не профессия; «в Новый офис» — не город (прилагательное без имени после)
_NOT_JOB = re.compile(r"(?:вечер|ночь|ночам|утр|дн[её]м|днями|голов|рук|ног|сам|один|одн|медлен|быстр|много|мало|целы|весь|всем|"
                      r"дом|удал[её]н|онлайн|поздн|рано|сутк|смен|постоянн|допоздна|тяжел|хорош|плох)", re.I)
_ADJ_END = re.compile(r"(?:ый|ий|ой|ая|яя|ое|ее|ую|юю|ом|ем|ых|их)$", re.I)
_Q_JOB = re.compile(r"(?:\bя\s+)?(?:\b(?:сейчас|теперь|уже)\s+)?\bработаю\s+([а-яё]{4,}(?:ом|ем|ой|ей))\b((?:\s+(?:в|во|на)\s+[\w-]+(?:\s+[A-ZА-ЯЁ][\w-]*)?)?)")


# 21.12 nb#14: «забудь, что я живу…», «может, я переехал…», «я уже не работаю X» — не факт (снимал настоящий)
_Q_NOTFACT = re.compile(r"(?<!\w)(забудь|забыть|удали|сотри|не\s+запоминай|может|возможно|если|вдруг|разве|бы)(?!\w)", re.I)
_Q_NEG = re.compile(r"(?<!\w)(не|нет|никогда|ни)(?:\s+\w+){0,2}\s*$", re.I)


def quick_facts(text: str) -> list[str]:
    """Только то, что хозяин прямо сказал о себе в первом лице; пересказ чужих слов и вопросы — мимо."""
    t = (text or "").strip()
    if not t or _HEARSAY.search(t) or t.rstrip().endswith("?") or _Q_NOTFACT.search(t):
        return []
    out = []
    for m in _Q_REL.finditer(t):
        lead = t[max(0, m.start() - 25):m.start()]
        if not (re.search(r"\b(мо\w+|у меня)\b", t[max(0, m.start() - 25):m.end()], re.I) or
                re.fullmatch(r"(?:.*[,.;!?]\s*|\s*)(?:(?:кстати|а|и|ну|ещё|еще|да|там)[,\s]+)*", lead, re.I)):
            continue   # 21.12 r3: «сына зовут Акбар», «кстати, жену зовут …» — без «мой» в начале фразы тоже про своих
        rel = m.group(2).lower()
        acc = next((v for k, v in sorted(_REL.items(), key=lambda kv: -len(kv[0])) if rel.startswith(k)), None)
        if acc:
            adj = (m.group(1) or "").strip().lower()
            adj = re.sub(r"(ого|ему|ым|ой|ую|ая|ий)$", "ую" if acc.endswith(("у", "ь")) else "ого", adj) if adj else ""
            if m.group("of"):   # 21.12 r3: «жену брата зовут Гульнара» → «Гульнара — жена брата хозяина» (голосом не путает)
                nom = {"жену": "жена", "сына": "сын", "мужа": "муж", "друга": "друг", "подругу": "подруга", "сестру": "сестра",
                       "брата": "брат", "маму": "мама", "отца": "отец", "дочь": "дочь"}.get(acc, acc)
                out.append(f"{m.groups()[-1]} — {(adj + ' ' + nom).strip()} {m.group('of')} хозяина")
            else:
                out.append(f"{(adj + ' ' + acc).strip().capitalize()} хозяина зовут {m.groups()[-1]}")
    out += plan_facts(t)     # 21.12 r3-memory: планы/дела — правилами, по делу на факт
    out += people_facts(t)   # 21.12 r3-memory: люди — правилами (ночью пул пуст, а 8B путает «жену брата» с «сестрой»)
    m = _Q_CITY.search(t)
    if m and " " not in m.group(3) and _ADJ_END.search(m.group(3)):
        m = None   # «переехал в Новый офис»
    if m and _Q_NEG.search(t[max(0, m.start() - 30):m.start()]):
        m = None   # nb#14: «я больше не живу в …»
    if m:
        verb = "живёт" if m.group(1).lower() == "живу" else "переехал"
        out.append(f"Хозяин {verb} {m.group(2)} {m.group(3)}")
    m = _Q_JOB.search(t)
    if m and _NOT_JOB.match(m.group(1)):
        m = None   # «работаю вечером над роликом»
    if m and _Q_NEG.search(t[max(0, m.start() - 30):m.start()]):
        m = None   # nb#14: «я уже не работаю программистом»
    if m:
        out.append(f"Хозяин работает {m.group(1)}{m.group(2)}".strip())
    return out


_KIN_G = r"(мамы|матери|папы|отца|брата|сестры|жены|мужа|сына|дочери|дочки|бабушки|дедушки|друга|подруги|тёщи|тещи|свекрови)"
_Q_BDAY = re.compile(r"(?:\bу\s+(?:мо\w+\s+)?" + _KIN_G + r"\s+день\s+рождения|\bдень\s+рождения\s+(?:у\s+)?(?:мо\w+\s+)?" + _KIN_G + r")"
                     r"\s*(?:[:—–-]|будет|—)?\s*(\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)|\d{1,2}[./]\d{1,2})", re.I)
_Q_PHONE = re.compile(r"(?:\b(?:номер|телефон)\w*\s+(?:у\s+)?([А-ЯЁ][а-яё]{2,})|\bу\s+([А-ЯЁ][а-яё]{2,})\s+(?:нов\w+\s+)?(?:номер|телефон))"
                      r"\s*[:—–-]?\s*(\+?\d[\d\s()-]{5,}\d)")
_Q_WORKS = re.compile(r"\b([А-ЯЁ][а-яё]{2,})\s+(?:больше\s+не\s+[а-яё]+,?\s+)?(?:(?:теперь|сейчас|уже)\s+)?работает\s+"
                      r"([а-яё]{4,}(?:ом|ем|ой|ей)\b|(?:в|во|на)\s+[а-яё]{3,}(?:\s+[A-ZА-ЯЁ][\w-]*)?)")
_Q_WHO = re.compile(r"\bмо(?:й|я)\s+((?:старш|младш|двоюродн|лучш)\w+\s+)?(брат|сестра|друг|подруга|сосед|соседка|одноклассник|"
                    r"одноклассница|коллега|партн[её]р|поставщик|начальник|дядя|тётя|тетя|племянник|племянница)\s+([А-ЯЁ][а-яё]{2,})")
_Q_IS = re.compile(r"\b([А-ЯЁ][а-яё]{2,})\s+[—–-]\s+(?:это\s+)?мо(?:й|я)\s+([а-яё][^,.;!?]{2,40}?)(?=\s*(?:[,.;!?]|$))")
_Q_DIFF = re.compile(r"\bне\s+путай\s+(?:его|её|ее)?\s*с\s+([А-ЯЁ][а-яё]{2,})")


def _nom(name: str, case: str = "gen") -> str:
    """«Ахмеда» → «Ахмед», «Гульнары» → «Гульнара», «Алишером» → «Алишер»: сначала по уже известным именам."""
    known = set()
    for f in facts():
        known |= set(re.findall(r"\b[А-ЯЁ][а-яё]{2,}", f["text"]))
    for k in sorted(known, key=len):
        if k.lower() == name.lower() or (name.lower().startswith(k.lower()) and 0 < len(name) - len(k) <= 2
                                          and k.lower() not in _PERSON_STOP):
            return k
    if case == "ins" and re.search(r"(ом|ем)$", name):
        return name[:-2]
    if re.search(r"ы$", name):
        return name[:-1] + "а"
    if re.search(r"[^аеиоуюяы][ау]$", name) and len(name) > 4:
        return name[:-1]
    return name


def people_facts(t: str) -> list[str]:
    """21.12 r3-memory: о людях хозяина — без модели. «мой старший брат Ахмед», «номер Ахмеда 93…», «у Ахмеда новый номер …»,
    «Ахмед больше не таксист, теперь работает в банке», «у мамы день рождения 14 апреля», «Али — мой сосед, не путай с Алишером»."""
    out = []
    for m in _Q_WHO.finditer(t):
        adj = (m.group(1) or "").strip().lower()
        adj = re.sub(r"(ого|ему|ым|ой|ую|ая|ий)$", "ая" if m.group(2) in ("сестра", "подруга", "соседка", "одноклассница", "тётя", "тетя", "племянница") else "ий", adj) if adj else ""
        out.append(f"{m.group(3)} — {(adj + ' ' + m.group(2)).strip()} хозяина")
    for m in _Q_IS.finditer(t):
        if m.group(1).lower() not in _PERSON_STOP and not any(o.startswith(m.group(1) + " —") for o in out):
            out.append(f"{m.group(1)} — {m.group(2).strip()} хозяина")
    m = _Q_DIFF.search(t)
    if m:
        first = re.match(r"\s*([А-ЯЁ][а-яё]{2,})", t)
        if first and first.group(1).lower() not in _PERSON_STOP:
            out.append(f"{first.group(1)} и {_nom(m.group(1), 'ins')} — разные люди")
    for m in _Q_PHONE.finditer(t):
        who = _nom(m.group(1) or m.group(2))
        if who.lower() not in _PERSON_STOP:
            out.append(f"Номер телефона {who}: {re.sub(r'[^0-9+]+', ' ', m.group(3)).strip()}")
    for m in _Q_WORKS.finditer(t):
        if m.group(1).lower() not in _PERSON_STOP and not re.match(r"[Яя]$", m.group(1)):
            out.append(f"{m.group(1)} работает {m.group(2)}")
    m = _Q_BDAY.search(t)
    if m:
        out.append(f"День рождения {(m.group(1) or m.group(2)).lower()} хозяина — {m.group(3)}")
    return out


_Q_PLAN = re.compile(r"^(?:(?:ну|так|кстати|короче)[,\s]+)?(?P<when>(?:на\s+)?(?:сегодня|завтра|послезавтра|этой\s+неделе|"
                     r"следующей\s+неделе|выходных))?[,\s]*(?:я\s+)?(?:мне\s+)?(?P<verb>планирую|собираюсь|надо|нужно|должен|"
                     r"хотел(?:\s+бы)?)\s+(?P<rest>[а-яё].{4,})$", re.I)
_PLAN_V = {"планирую": "планирует", "собираюсь": "собирается", "надо": "должен", "нужно": "должен", "должен": "должен"}


def plan_facts(t: str) -> list[str]:
    """21.12 r3-memory: «на сегодня планирую съездить на склад и снять видео», «я хотел купить наушники», «на этой неделе
    надо сдать отчёт, починить кондиционер и смонтировать видео» — каждое дело отдельным фактом (тогда «сдал отчёт» снимет
    одно дело, а не все). Ночью без пула раньше не писалось вовсе."""
    m = _Q_PLAN.match(t.strip().rstrip("."))
    if not m or re.search(r"напомн|чтобы ты|\bты\b|альтрон", m.group("rest"), re.I):
        return []
    verb = m.group("verb").lower()
    v = "хотел" if verb.startswith("хотел") else _PLAN_V.get(verb, "планирует")
    rest = m.group("rest").strip(" .")
    parts = [x.strip(" .") for x in re.split(r",\s*|\s+и\s+", rest) if x.strip(" .")]
    if len(parts) < 2 or not all(re.match(r"[а-яё]+(ть|ти|чь)(ся)?\b", x, re.I) for x in parts):
        parts = [rest]
    when = (" " + m.group("when").strip()) if m.group("when") else ""
    return [f"Хозяин {v}{when} {x}" for x in parts]


_DONE_V = re.compile(r"(?<![\w])(сдал|закончил|доделал|сделал|починил|смонтировал|отправил|оплатил|позвонил|написал|"
                     r"отремонтировал|выполнил|снял|съездил|скинул|отдал|забрал|дописал|залил|выложил|купил)(?:а|и)?(?!\w)", re.I)
_PLAN_MARK = re.compile(r"планир|собира|надо|нужно|долж|хоч|хотел|обещал|\bдо\s+\d|починит|смонтирует|сдаёт|сдает|сдаст|"
                        r"сделает|позвонит|купит|снимет|отправит|оплатит|напиш|съездит", re.I)
_DONE_STOP = {"хозяи", "сегод", "завтр", "недел", "наконе", "вчера", "только", "уже", "тоже", "всё", "все", "ура", "готов"}


def _obj_stems(t: str) -> set[str]:
    t = _DONE_V.sub(" ", re.sub(r"\d{1,2} (" + "|".join(_MON) + r") \d{4}|\d{4}-\d\d-\d\d", " ", t or ""))
    return {w.lower().replace("ё", "е")[:5] for w in re.findall(r"[A-Za-zА-Яа-яЁё]{4,}", t)} - _DONE_STOP


def _closed_plan(text: str, act: list) -> bool:
    """Фон дописал план из прошлой фразы уже ПОСЛЕ «сдал отчёт» (стенд: «сдаёт отчёт до 27» через секунду после «сдал»)."""
    if not _PLAN_MARK.search(text) or _DONE_V.search(text):
        return False
    ps = _obj_stems(text)
    edge = (dt.datetime.now() - dt.timedelta(days=2)).isoformat(timespec="seconds")
    for _, f in act:
        if f.get("ts", "") >= edge and _DONE_V.search(f["text"]) and not _PLAN_MARK.search(f["text"]):
            ds = _obj_stems(f["text"])
            if ds and (ds <= ps or len(ds & ps) >= 2):
                return True
    return False


_PRIV_TOPIC = re.compile(r"адрес|живёт|живет|прожива|квартир|зарабатыв|доход|зарплат|долг|должен|кредит|ипотек|"
                         r"мам|пап|мать|отец|жен[аые]|муж|сын|доч|брат|сестр|бабушк|дедушк|девушк|парн|встречает|"
                         r"аллерги|болез|болеет|диагноз|лекарств|здоров|врач|номер телефона|пароль|паспорт|"
                         r"сколько стоит.*квартир|банк", re.I)
_PRIV_STOP = {"хозяин", "хозяина", "хозяину", "ташкент", "ташкенте", "ташкента", "узбекистан", "телефона", "номер"}


def private_hits(answer: str) -> list[str]:
    """21.12 r3-memory (приватность): какие ЛИЧНЫЕ факты хозяина (адрес, доход, долги, семья, здоровье, отношения,
    номера родных) процитированы в ответе. Для каналов, где ответ видят посторонние (группа в Telegram): не пусто —
    ответ не отправлять. Признак — редкие детали факта (числа ≥3 цифр, имена собственные), а не общие слова."""
    if not answer:
        return []
    low = answer.lower().replace("ё", "е")
    digits = re.sub(r"(?<=\d)[\s\u202f\u00a0.-](?=\d)", "", low)
    try:
        import owner as OWN
        me = {OWN.name().lower()[:5]}
    except Exception:  # noqa: BLE001
        me = set()
    out = []
    for f in facts():
        t = f["text"]
        if not _PRIV_TOPIC.search(t):
            continue
        nums = {re.sub(r"\D", "", n) for n in re.findall(r"\d[\d\s\u202f-]{2,}\d|\d{3,}", t)}
        names = {w.lower().replace("ё", "е")[:5] for w in re.findall(r"(?<!^)(?<![.!?]\s)\b[А-ЯЁA-Z][а-яёa-z]{3,}", t)}
        names -= {w[:5] for w in _PRIV_STOP} | me
        hit = any(n and len(n) >= 3 and n in digits for n in nums) or \
            any(re.search(r"\b" + re.escape(n), low) for n in names)
        if hit:
            out.append(t)
    return out


def mark_done(text: str, episode: str | None = None) -> list[str]:
    """21.12 r3-memory: «отчёт поставщику сдал», «закончил видео про Хуфу» — дело сделано: план с теми же словами снимается
    (остаётся историей), в списке «дела» — вычеркнуть, и пишется факт «Хозяин сдал отчёт поставщику (21 декабря 2026)».
    Раньше план жил дальше, и на «что я не доделал» Альтрон называл сделанное."""
    t = (text or "").strip()
    m = _DONE_V.search(t)
    if not m or t.endswith("?") or _Q_NOTFACT.search(t) or re.search(r"\bне\s+" + re.escape(m.group(0)), t, re.I) \
            or _HEARSAY.search(t):
        return []
    obj = (t[:m.start()] + " " + t[m.end():]).strip(" ,.!")
    stem = lambda s: {w.lower().replace("ё", "е")[:5] for w in re.findall(r"[A-Za-zА-Яа-яЁё]{4,}", s)} - _DONE_STOP  # noqa: E731
    st = stem(obj)
    if not st:
        return []
    done = absolute_dates(f"Хозяин {m.group(0).lower()} {obj} сегодня")[0]
    with facts_lock():
        items = _load_all()
        idx = [i for i, f in enumerate(items) if alive(f) and _PLAN_MARK.search(f["text"]) and not _DONE_V.search(f["text"])
               and (st <= stem(f["text"]) or len(st & stem(f["text"])) >= 2)]
        if idx:
            _expire(items, idx, done)
            _save_all(items)
    try:   # и в списке «дела»
        import lists
        db = lists.load()
        hit = False
        for it in db.get("дела", []):
            if not it.get("done") and (st <= stem(it["text"]) or len(st & stem(it["text"])) >= 2):
                it["done"] = dt.datetime.now().isoformat(timespec="seconds")
                hit = True
        if hit:
            lists.save(db)
    except Exception:  # noqa: BLE001
        pass
    return [done] if add_fact(done, episode=episode) or idx else []


_REMOTE = {"ok": None, "at": 0.0}


def ollama_base() -> str:
    """21.12 решение hub: живой Альтрон — всегда эта Ollama (11434), от второго Мака не зависит.
    Второй Мак (11435, ssh-туннель) — только фон/стенды, явно: ALTRON_BG_OLLAMA=1 (или полный адрес).
    Тогда проверка ≤0,8 с, ответ помним 30 с; второго Мака нет — откат на 11434."""
    import os
    import time
    bg = os.environ.get("ALTRON_BG_OLLAMA", "").strip()
    if not bg:
        return OLLAMA
    remote = bg if bg.startswith("http") else "http://127.0.0.1:11435"
    if time.time() - _REMOTE["at"] > 30:
        try:   # не просто порт: ssh-туннель держит 11435 открытым и без второго Мака — спрашиваем саму Ollama
            _REMOTE["ok"] = httpx.get(f"{remote}/api/version", timeout=0.8).status_code == 200
        except Exception:  # noqa: BLE001
            _REMOTE["ok"] = False
        _REMOTE["at"] = time.time()
    return remote if _REMOTE["ok"] else OLLAMA


def _local_llm(messages: list[dict], max_tokens: int = 300) -> str:
    """Запасной мозг памяти: локальная Ollama (бесплатно). Днём пул «notes» её не берёт, а без неё факт терялся."""
    if _cfg_flag("memory_no_local"):
        return ""
    try:   # 21.12 audit #141: днём при живом интернете локальную модель не грузим (offline_gate)
        import offline_gate
        if not offline_gate.allowed():
            return ""
    except Exception:  # noqa: BLE001
        pass
    try:
        base = ollama_base()   # 21.12 hub: живой — 11434; второй Мак только при ALTRON_BG_OLLAMA
        r = httpx.post(f"{base}/api/chat", timeout=(1.5, 45), json={
            "model": "qwen3:8b", "messages": messages, "stream": False, "think": False,
            "options": {"num_predict": max_tokens, "temperature": 0.1}})
        r.raise_for_status()
        return re.sub(r"<think>.*?</think>", "", r.json()["message"]["content"], flags=re.S).strip()
    except Exception:  # noqa: BLE001
        return ""


# ---------- 21.12 r3-memory: узбекские слова — словарём до модели (8B переводила «juma» как «четверг») ----------
_UZ_DICT = [(r"dushanba|душанба", "понедельник"), (r"seshanba|сешанба", "вторник"), (r"chorshanba|чоршанба", "среда"),
            (r"payshanba|пайшанба", "четверг"), (r"juma|жума", "пятница"), (r"shanba|шанба", "суббота"),
            (r"yakshanba|якшанба", "воскресенье"), (r"olti(?!n)|олти(?!н)", "шесть"), (r"yetti|етти", "семь"),
            (r"sakkiz|саккиз", "восемь"), (r"to'qqiz|тўққиз", "девять"), (r"besh(?!ik)|беш(?!ик)", "пять"),
            (r"ikki|икки", "два"), (r"to'rt|тўрт", "четыре"), (r"ertalab|эрталаб", "утром"), (r"kechqurun|кечқурун", "вечером"),
            (r"opa|опа", "старшая сестра"), (r"aka(?=m|si|ng|lar|\b)|ака(?=м|си|нг|лар|\b)", "старший брат"),
            (r"uka|ука", "младший брат"), (r"singil|сингил", "младшая сестра"), (r"xotin|хотин", "жена"),
            (r"o'g'il|ўғил", "сын"), (r"qiz(?!il)|қиз(?!ил)", "дочь"), (r"ota(?!r)|ота(?!р)", "отец"), (r"ona(?!r)|она(?=м|си|нг)", "мать"),
            (r"shifokor|шифокор", "врач"), (r"masjid|масжид", "мечеть"), (r"osh(?=\b|im|ni|ga)|ош(?=\b|им|ни|га)", "плов"),
            (r"choy|чой", "чай"), (r"do'kon|дўкон", "магазин"), (r"ishlay|ишлай", "работаю")]


def _uz_norm(text: str) -> str:
    return re.sub(r"[ʻʼ‘’`´]", "'", (text or "").lower())


def uz_hint(text: str) -> str:
    """« (узбекские слова: juma — пятница; opa — старшая сестра)» или пусто. Только для узбекских фраз (есть men/mening… или ў/қ/ғ)."""
    t = _uz_norm(text)
    if not (_UZ.search(t) or re.search(r"[ўқғҳ]|o'|g'", t)):
        return ""
    got = []
    for rx, ru in _UZ_DICT:
        m = re.search(r"(?<![\w'])(?:" + rx + r")", t)
        if m and f"{m.group(0)} — {ru}" not in got:
            got.append(f"{m.group(0)} — {ru}")
    return f" (узбекские слова: {'; '.join(got)})" if got else ""


_RU_DAYS = ("понедельн", "вторн", "сред", "четверг", "пятниц", "суббот", "воскресен")


def uz_fix(fact: str, owner_text: str) -> str:
    """Модель всё же назвала другой день недели, чем сказал хозяин по-узбекски, — поправить по словарю."""
    hint = uz_hint(owner_text)
    said = [ru for ru in ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье") if f"— {ru}" in hint]
    if len(said) != 1:
        return fact
    want = said[0][:5]
    for d in _RU_DAYS:
        if d[:5] != want and re.search(d, fact, re.I):
            forms = {"понед": "понедельник", "вторн": "вторник", "среда": "среду", "четве": "четверг", "пятни": "пятницу",
                     "суббо": "субботу", "воскр": "воскресенье"}
            fact = re.sub(d + r"\w*", forms[want], fact, flags=re.I)
            fem = forms[want] in ("среду", "пятницу", "субботу")
            fact = re.sub(r"\bкажд\w+(?=\s+" + forms[want] + r")", "каждую" if fem else "каждый", fact, flags=re.I)
    return fact


# ---------- 21.12 r3-memory: время глагола — «через месяц я сдаю» не должно стать «Хозяин сдал» ----------
_FUTURE = re.compile(r"\b(через|завтра|послезавтра|буду|будет|будем|скоро|собираюсь|планирую|хочу|на следующ\w+|в следующ\w+|"
                     r"в (понедельник|вторник|среду|четверг|пятницу|субботу|воскресенье)|сдаю|сдам|еду|лечу|поеду|полечу)\b", re.I)


def _tense_ok(fact: str, owner_text: str) -> bool:
    """Ложь — факт говорит о свершившемся («сдал», «купил»), а хозяин говорил о будущем и этим глаголом в прошедшем не пользовался."""
    if not re.search(r"[а-яё]", owner_text or "", re.I) or not _FUTURE.search(owner_text or ""):
        return True
    own = (owner_text or "").lower()
    for m in re.finditer(r"\b([а-яё]{2,}[аеиоуыяё])(л|ла|ли|лся|лась|лись)\b", fact.lower()):
        stem = m.group(1)
        if len(stem) < 3 or stem in ("шко", "пче", "ска", "игл", "стре"):
            continue
        if re.search(r"\b" + re.escape(stem[:-1] if len(stem) > 4 else stem), own) and \
                not re.search(r"\b" + re.escape(stem) + r"(л|ла|ли|лся|лась|лись)\b", own):
            return False
    return True


def _bounded(llm, msgs, max_tokens: int, temperature: float, secs: float) -> str:
    """21.12 r3-memory: вызов пула не дольше secs. Ночью цепочка «notes» падала в Ollama главного Мака с пределом 600 с —
    фон памяти висел минутами и не писал ни одного факта (стенд людей: 0 фактов за 12 реплик)."""
    box: dict = {}

    def run() -> None:
        try:
            box["r"] = llm(msgs, max_tokens=max_tokens, temperature=temperature)
        except Exception:  # noqa: BLE001
            box["r"] = ""
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(secs)
    return box.get("r") or ""


def extract_facts(llm, user_text: str, assistant_text: str, context: list[str] | None = None,
                  episode: str | None = None) -> list[str]:
    """Спросить мозг, что из обмена стоит помнить (как mem0: прошлые реплики, похожие старые факты, дата).
    Любая ошибка = нет фактов."""
    if learning_off(user_text):   # 04.12 night: selftest/стенд/тестовый запрос — не учимся
        return []
    done = mark_done(user_text, episode)   # 21.12 r3-memory: «сдал отчёт» — закрыть дело (до проверки длины: фраза короткая)
    if done:
        return done
    if len(re.findall(r"\w+", user_text, flags=re.U)) < 5:  # короткие реплики («ahhaha», «seks») — не факты,
        return [x for x in quick_facts(user_text) if add_fact(x, llm=llm, episode=episode)]   # кроме «жену зовут Нилуфар» (21.12 r3)
    if re.match(r"^\W*(?:(?:альтрон|пожалуйста|слушай)[,\s]+)*(?:забудь|удали|сотри|не\s+запоминай)", user_text, re.I):
        return []   # 21.12 nb#14: команда памяти — её делает forget(), фон не должен сперва «выучить» забываемое
    quick = [x for x in quick_facts(user_text) if add_fact(x, llm=llm, episode=episode)]   # 21.12 r3: явное — сразу
    if not budget_ok():   # лимит пула на сегодня исчерпан или пул остывает — 21.12 r3: дальше локальной моделью (бесплатно)
        if _cfg_flag("memory_no_local"):
            return quick
        llm = None
    try:
        known = sorted(facts(), key=lambda f: -_jac(f["text"], user_text))[:5]
        said = absolute_dates(user_text)[0]   # 21.12 r3: «через неделю» → «к 28 декабря 2026» до модели (8B путала даты)
        prev = "\n".join(c[:300] for c in (context or [])[-4:])
        days = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
        body = (f"Сегодня {dt.date.today()} ({days[dt.date.today().weekday()]}).\n" +
                (f"Уже известно:\n" + "\n".join(f"- {f['text']}" for f in known if _jac(f['text'], user_text) > 0.1) + "\n" if known else "") +
                (f"Перед этим в разговоре:\n{prev}\n" if prev else "") +
                f"Хозяин: {said}{uz_hint(user_text)}\n" + (f"Помощник: {assistant_text}\n" if assistant_text else "") + "/no_think")
        msgs = [{"role": "system", "content": EXTRACT_PROMPT}, {"role": "user", "content": body}]
        # 21.12 r3: локальной 8B — только текущая фраза: с длинным контекстом она выписывает факты из прошлых реплик
        local = [msgs[0], {"role": "user", "content": f"Сегодня {dt.date.today()} ({days[dt.date.today().weekday()]}).\n"
                                                      f"Хозяин: {said}{uz_hint(user_text)}\n/no_think"}]
        raw = _bounded(llm, msgs, 300, 0.1, 35) if llm else ""
        if llm and not re.search(r"\[.*\]", raw or "", flags=re.S) and budget_ok():   # 21.12 r3: пул вернул пусто/мусор — ещё раз
            raw = _bounded(llm, msgs, 300, 0.1, 25)
        if not re.search(r"\[.*\]", raw or "", flags=re.S):   # 21.12 r3: весь бесплатный пул молчит — локальная модель
            raw, local = _local_llm(local), None
        m = re.search(r"\[.*\]", raw or "", flags=re.S)
        items = json.loads(m.group(0)) if m else []
        if not items and local and _FP.search(user_text) and not user_text.rstrip().endswith("?"):
            # 21.12 r3: пул часто отвечает [] на узбекский и на явное «моего брата зовут…» — второе мнение локальной модели
            m = re.search(r"\[.*\]", _local_llm(local) or "", flags=re.S)
            items = json.loads(m.group(0)) if m else []
        # 04.12 night: только то, что хозяин сам сказал о себе (слова факта — из его реплик, не из ответа модели)
        own = " ".join([user_text] + [c.split(":", 1)[1] for c in (context or []) if c.startswith("Хозяин:")])
        bot = " ".join([assistant_text] + [c.split(":", 1)[1] for c in (context or []) if not c.startswith("Хозяин:")])
        return quick + [x for x in items if isinstance(x, str) and (grounded(x, own, bot) or grounded(x, user_text, bot))
                        and _tense_ok(x, user_text) and add_fact(uz_fix(x, user_text), llm=llm, episode=episode)]   # 21.12 r3: по одной текущей фразе — для узбекского
    except Exception:  # noqa: BLE001
        return quick


_FORGET_SKIP = {"всё", "все", "этот", "факт", "память", "памяти", "мой", "моя", "мою", "мои", "меня", "мне"}


def mentions(fact: str, needle: str) -> bool:
    """«забудь, что я не ем рыбу» находит «Хозяин не ест рыбу»: подстрока или все значимые слова просьбы есть в факте."""
    n = _norm(needle)
    if n in _FORGET_SKIP:          # 21.12 аудит #100: «забудь все» не должно стирать факты со словом «всегда»
        return False
    if len(n) >= 4 and n in _norm(fact):
        return True
    if 3 <= len(n) < 4 and " " not in n:   # «забудь про бег» → «бег», «бега», но не «дом» → «домашнюю»
        return bool(re.search(r"(?<!\w)" + re.escape(n) + r"(а|ы|у|е|и|ю|я|ом|ой|ем|ам|ами|ах|ов|ет|ает|ают|аю|ал|ала|али|ать|ут|ют|ешь|ает)?(?!\w)", _norm(fact)))   # «бег» → «бегает/бегом», не «бегемот»
    nw = {w for w in _fact_words(needle) if w not in _FORGET_SKIP}
    fw = _fact_words(fact)
    return bool(nw) and all(any(w[:5] == f[:5] for f in fw) for w in nw)


def _trash_path():
    return FACTS.with_name("forgotten.jsonl")


def trash(kind: str, rec, batch: str) -> None:
    """21.12 аудит #100: корзина забытого — «верни забытое» возвращает последнюю пачку."""
    try:
        with _trash_path().open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"batch": batch, "kind": kind, "rec": rec}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def forget_preview(text: str) -> list[str]:
    """Что попадёт под «забудь …» (без удаления) — чтобы показать хозяину и спросить «да»."""
    if len(_norm(text)) < 3:
        return []
    out = [f["text"] for f in _load_all() if mentions(f["text"], text)] if FACTS.exists() else []
    con = _db()
    for (t,) in con.execute("SELECT text FROM docs WHERE kind='fact'").fetchall():
        if mentions(t, text) and not any(_jac(t, o) > 0.8 or _norm(o) in _norm(t) for o in out):
            out.append(t)
    con.close()
    return out


def restore_forgotten() -> int:
    """Вернуть последнюю забытую пачку из корзины (факты, записи памяти, строки owner.md)."""
    p = _trash_path()
    if not p.exists():
        return 0
    rows = []
    for l in p.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(l))
        except ValueError:
            pass
    # 21.12 nb3: последняя НЕПУСТАЯ пачка (старые пачки-пустышки после «Такого я не помню» пропускаем и убираем)
    real = [r["batch"] for r in rows if r.get("kind") in ("fact", "doc", "owner", "chunk")]
    if not real:
        return 0
    last = real[-1]
    i0 = max(i for i, r in enumerate(rows) if r["batch"] == last)
    rows = rows[:i0 + 1] + [r for r in rows[i0 + 1:] if r.get("kind") != "needle"]
    back = [r for r in rows if r["batch"] == last]
    n = 0
    with facts_lock():
        items = _load_all()
        for r in back:
            if r["kind"] == "fact" and not any(x.get("text") == r["rec"].get("text") for x in items):
                items.append(r["rec"])
                n += 1
        _save_all(items)
    for r in back:
        if r["kind"] == "chunk":   # 21.12 audit #106: кусок разговора
            add(r["rec"]["kind"], r["rec"]["source"], r["rec"]["title"], r["rec"]["text"])
        elif r["kind"] == "doc":
            add("fact", r["rec"].get("source") or "хозяин сказал", r["rec"].get("title") or "факт о хозяине", r["rec"]["text"])
            n += 1
        elif r["kind"] == "owner":
            n += 1                                  # саму строку возвращает altron.restore_forgotten()
        if r["kind"] in ("fact", "doc"):
            unsuppress(r["rec"]["text"])
        elif r["kind"] == "needle":
            unsuppress(r["rec"])
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows if r["batch"] != last), encoding="utf-8")
    return n


LAST_FORGET = {"chunks": 0}


def forget(text: str, batch: str | None = None) -> int:
    """Забыть факт: убрать из фактов и из памяти (docs) всё, что содержит этот текст, и запретить записывать снова.
    Убранное кладётся в корзину (forgotten.jsonl)."""
    needle = _norm(text)
    if len(needle) < 3:
        return 0
    batch = batch or dt.datetime.now().isoformat(timespec="seconds")
    n = 0
    if FACTS.exists():
        with facts_lock():
            items = _load_all()
            keep = [f for f in items if not mentions(f["text"], text)]
            n += len(items) - len(keep)
            for f in items:
                if f not in keep:
                    trash("fact", f, batch)
            _save_all(keep)
        for f in items:   # 21.12 r3: запрещаем и сам удалённый факт (его формулировку), чтобы фон не выучил снова
            if mentions(f["text"], text):
                suppress(f["text"])
    con = _db()
    with con:
        found = [(i, t) for i, t in con.execute("SELECT id, text FROM docs WHERE kind='fact'").fetchall()
                 if mentions(t, text)]
        rows = [i for i, _ in found]
        for i, t in found:
            trash("doc", {"text": t}, batch)
            con.execute("DELETE FROM docs WHERE id=?", (i,))
        # 21.12 audit #106: и куски прошлых разговоров с этими словами — иначе «Из прошлого разговора» вернёт забытое
        chunks = 0
        if len(needle) >= 5:
            for i, k, src, ti, t in con.execute("SELECT id, kind, source, title, text FROM docs WHERE kind IN ('dialog', 'episode')").fetchall():
                if needle in _norm(t):
                    trash("chunk", {"kind": k, "source": src, "title": ti, "text": t}, batch)
                    con.execute("DELETE FROM docs WHERE id=?", (i,))
                    con.execute("DELETE FROM ledger WHERE doc_id=?", (i,))   # иначе «верни забытое» не вернёт (дубль по журналу)
                    chunks += 1
        LAST_FORGET["chunks"] = chunks
    con.close()
    if n + len(rows) + chunks:   # 21.12 nb3: пустую пачку не пишем — иначе «верни забытое» видит её и говорит «пусто»
        trash("needle", needle, batch)
    suppress(text)
    return n + len(rows)


def selftest() -> bool:
    """Проверка без сети и без настоящей памяти."""
    global FACTS, SUPPRESSED, DB
    import tempfile
    old = FACTS, SUPPRESSED, DB
    tmp = Path(tempfile.mkdtemp())
    FACTS, SUPPRESSED, DB = tmp / "f.jsonl", tmp / "s.jsonl", tmp / "b.db"
    import entities
    old_e, entities.FILE = entities.FILE, tmp / "e.json"
    try:
        t0 = dt.date(2026, 12, 2)
        txt, u = absolute_dates("Хозяин завтра летит в Ташкент", t0)
        ok = "3 декабря 2026" in txt and u == "2026-12-04"
        ok &= absolute_dates("Хозяин любит плов", t0) == ("Хозяин любит плов", None)
        ok &= add_fact("Хозяин живёт в Самарканде") and add_fact("Хозяин переехал в Ташкент")
        ok &= [f["text"] for f in facts()] == ["Хозяин переехал в Ташкент"] and len(facts(all=True)) == 2
        ok &= add_fact("Хозяин любит зелёный чай без сахара")
        forget("зелёный чай")
        ok &= not add_fact("Хозяин любит зелёный чай без сахара") and add_fact("Хозяин любит зелёный чай", "хозяин сказал")
        FACTS.write_text(FACTS.read_text() + json.dumps({"text": "Хозяин в отпуске", "until": "2020-01-01"}) + "\n")
        ok &= all("отпуск" not in f["text"] for f in facts())
        ok &= any("Ташкент" in f["text"] for f in core_facts())
        ok &= stem("машину") == stem("машины") and _fts_query("работает").startswith('"работ')
        # 04.12 night: факт — только из слов хозяина о себе; проверки не пишут в настоящую память
        ok &= grounded("Хозяин работает в магазине телефонов", "у меня магазин телефонов", "Понял")
        ok &= not grounded("Хозяин хочет снять видео про танки Т-34", "дай идею для видео", "Снимите видео про танки Т-34")
        ok &= not grounded("Хозяин любит плов", "расскажи про плов", "Плов — блюдо")
        ok &= learning_off("[тест] как дела")
        # 21.12 audit #150: самое опасное в памяти — секреты, широта «забудь», чужие люди в однозначных фактах
        ok &= all(not safe_fact(x) for x in ("Пин-код карты хозяина 4821", "Код от сейфа хозяина 7741",
                                             "Номер паспорта хозяина AB1234567", "Кодовое слово в банке хозяина — ласточка"))
        ok &= safe_fact("Хозяин не любит менять пароли") and safe_fact("Хозяин купил токены Notcoin")
        ok &= not mentions("Хозяин всегда пьёт чай без сахара", "все") and not mentions("Хозяин любит домашнюю еду", "дом")
        ok &= quick_facts("я сегодня работаю вечером над роликом") == [] and quick_facts("я переехал в Новый офис") == []
        ok &= unique_key("Брат хозяина живёт в Москве") is None and unique_key("У хозяина сын, ему 7 лет") is None
        ok &= unique_key("Хозяин живёт в Ташкенте") == "город"
        return bool(ok)
    finally:
        FACTS, SUPPRESSED, DB = old
        entities.FILE = old_e

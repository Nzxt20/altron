"""Долгая память Альтрона: всё, что он изучил и услышал, с поиском по смыслу.

Идеи взяты из OpenJarvis (Apache-2.0, github.com/open-jarvis/OpenJarvis):
гибридный поиск BM25 (SQLite FTS5) + косинус по эмбеддингам, слияние
рангов Reciprocal Rank Fusion; автоизвлечение фактов о хозяине с отсевом дублей.

Всё хранится в memory/brain.db на внешнем диске. Эмбеддинги считает Ollama
на этом Mac (nomic-embed-text); если модели нет, работает только BM25.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import threading
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
import yaml  # noqa: E402
OWNER = (yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}).get("owner", "хозяин")
DB = ROOT / "memory" / "brain.db"
FACTS = ROOT / "memory" / "owner" / "facts.jsonl"
OLLAMA = "http://127.0.0.1:11434"
EMBED_MODEL = "nomic-embed-text"
_lock = threading.Lock()


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(DB, timeout=30)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS docs(
            id INTEGER PRIMARY KEY, kind TEXT, source TEXT, title TEXT, ts TEXT,
            text TEXT, emb BLOB, UNIQUE(kind, source, text));
        CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
            title, text, content='docs', content_rowid='id', tokenize='unicode61');
        CREATE TRIGGER IF NOT EXISTS docs_ai AFTER INSERT ON docs BEGIN
            INSERT INTO docs_fts(rowid, title, text) VALUES (new.id, new.title, new.text); END;
        CREATE TRIGGER IF NOT EXISTS docs_ad AFTER DELETE ON docs BEGIN
            INSERT INTO docs_fts(docs_fts, rowid, title, text) VALUES('delete', old.id, old.title, old.text); END;
    """)
    try:   # вес по использованию (сколько раз факт пригодился в ответах)
        con.execute("ALTER TABLE docs ADD COLUMN uses INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    # 03.12: учёт против дублей векторов (ledger) + версии и происхождение кусков (provenance)
    con.execute("CREATE TABLE IF NOT EXISTS ledger(hash TEXT PRIMARY KEY, doc_id INTEGER, kind TEXT, source TEXT, "
                "origin TEXT, version INTEGER, ts TEXT)")
    return con


# ---------- эмбеддинги ----------
def embed(texts: list[str]) -> list[np.ndarray] | None:
    try:
        r = httpx.post(f"{OLLAMA}/api/embed", json={"model": EMBED_MODEL, "input": texts}, timeout=(2, 3 if len(texts) == 1 else 60))
        r.raise_for_status()
        vecs = [np.asarray(v, dtype=np.float32) for v in r.json()["embeddings"]]
        return [v / (np.linalg.norm(v) or 1.0) for v in vecs]
    except Exception:  # noqa: BLE001 — нет модели или Ollama: работаем без смысла, только по словам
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
REL = 0.9          # смысловые совпадения берём только от 0.9 лучшего (и не ниже 0.45)
PAST = re.compile(r"помнишь|вспомни|напомни,? (что|как|о чём|о чем)|вчера|позавчера|на прошлой неделе|раньше говорил|"
                  r"я (же |тебе )?(говорил|рассказывал|писал)|о ч[её]м мы|pomnish|vchera", re.I)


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


def _fts_query(q: str) -> str:
    words = [w for w in re.findall(r"\w{2,}", q.lower(), flags=re.U)][:12]
    parts = []
    for w in words:
        s = stem(w)
        parts.append(f'"{s}"*' if len(s) >= 3 else f'"{w}"')
    return " OR ".join(dict.fromkeys(parts))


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


def quick(query: str, k: int = 4) -> list[dict]:
    """Быстрый слой (до полного поиска, без эмбеддингов): только сильные совпадения по словам."""
    fq = _fts_query(query)
    if not fq:
        return []
    with _lock, _db() as con:
        try:
            rows = con.execute("SELECT d.kind, d.source, d.title, d.ts, d.text, bm25(docs_fts) FROM docs_fts f JOIN docs d ON d.id=f.rowid "
                               "WHERE docs_fts MATCH ? ORDER BY bm25(docs_fts) LIMIT ?", (fq, k)).fetchall()
        except sqlite3.OperationalError:
            return []
    return [{"kind": a, "source": b, "title": c, "ts": d, "text": e} for a, b, c, d, e, sc in rows if sc < -4]


def search(query: str, k: int = 5, kinds: tuple[str, ...] | None = None, source_prefix: str | None = None,
           count_use: bool = True) -> list[dict]:
    """Гибридный поиск: основы слов (BM25 с сигмоид-нормировкой) + смысл (косинус, порог 0.9 от лучшего) —
    аддитивный балл; свежесть для разговоров, вес по использованию, MMR против дублей. source_prefix — поиск в поддереве."""
    with _lock, _db() as con:
        where = f" AND d.kind IN ({','.join('?' * len(kinds))})" if kinds else ""
        wargs = list(kinds or ())
        if source_prefix:
            where += " AND d.source LIKE ?"
            wargs.append(source_prefix.rstrip("%") + "%")
        kinds = tuple(wargs)
        bm25, bscore = [], {}
        fq = _fts_query(query)
        if fq:
            try:
                rows = con.execute(
                    f"SELECT d.id, bm25(docs_fts) FROM docs_fts f JOIN docs d ON d.id=f.rowid WHERE docs_fts MATCH ?{where} "
                    "ORDER BY bm25(docs_fts) LIMIT 40", (fq, *(kinds or ()))).fetchall()
                bm25 = [r[0] for r in rows]
                bscore = {r[0]: _sig((-r[1] - BM_SHIFT) / BM_SCALE) for r in rows}   # сигмоид-нормировка BM25 в 0..1
            except sqlite3.OperationalError:
                bm25 = []
        dense, vecs, cos = [], {}, {}
        qv = embed([query])
        if qv:
            rows = con.execute(f"SELECT d.id, d.emb FROM docs d WHERE d.emb IS NOT NULL{where}", kinds or ()).fetchall()
            if rows:
                ids = [r[0] for r in rows]
                mat = np.stack([np.frombuffer(r[1], dtype=np.float32) for r in rows])
                sims = mat @ qv[0]
                order = np.argsort(-sims)[:40]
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
        top = _mmr(cands, score, vecs, {i: meta[i][4] for i in cands}, k)
        if top and count_use:
            con.executemany("UPDATE docs SET uses=COALESCE(uses, 0)+1 WHERE id=?", [(i,) for i in top])
        return [{"kind": meta[i][0], "source": meta[i][1], "title": meta[i][2], "ts": meta[i][3], "text": meta[i][4]} for i in top]


def stats() -> dict:
    with _lock, _db() as con:
        rows = con.execute("SELECT kind, COUNT(*), SUM(emb IS NOT NULL) FROM docs GROUP BY kind").fetchall()
    return {k: {"chunks": n, "with_meaning": int(e or 0)} for k, n, e in rows}


# ---------- факты о хозяине (автопамять) ----------
EXTRACT_PROMPT = (
    "Ты выписываешь долгосрочные факты о хозяине из одного обмена репликами. Хороший факт стабилен "
    "и пригодится в будущих разговорах: кто он, чем занимается, проекты, цели, привычки, предпочтения, "
    "люди вокруг, ограничения. Не выписывай разовые просьбы, приветствия, болтовню и то, что "
    "помощник говорил о себе. Пиши по-русски, от третьего лица («Хозяин …»), каждый факт до 200 символов. "
    "Имя хозяина — " + OWNER + ", никогда не записывай другое имя. Не выдумывай: только то, что хозяин прямо сказал о себе. "
    "Шутки, проверки, отдельные слова, ругань и вопросы — не факты.\n"
    "Ответь ТОЛЬКО JSON-списком строк. Если запоминать нечего — ответь []."
)


def _norm(s: str) -> str:
    return re.sub(r"[^\w ]", "", s.lower(), flags=re.U).strip()


def _jac(a: str, b: str) -> float:
    x, y = set(_norm(a).split()), set(_norm(b).split())
    return len(x & y) / len(x | y) if x and y else 0.0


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
    "город": re.compile(r"\b([Жж]ив[её]т|[Пп]роживает|[Пп]ереехал\w*)\s+во?\s+[А-ЯЁA-Z]"),
    "возраст": re.compile(r"\b(хозяину|ему)\s+\d{1,2}\s*(лет|год)", re.I),
    "работа": re.compile(r"\bработает\s+(кем|программист\w*|дизайнер\w*|менеджер\w*|учител\w*|врач\w*)|\bпо профессии\b|"
                         r"\bработает\s+(в|на)\s+(компани|фирм|банк|завод|магазин|офис)\w*|\bпрофесси\w* хозяина|\bдолжност\w* хозяина", re.I),
    "день рождения": re.compile(r"(день рождения|родился).{0,20}хозяин|хозяин\w*.{0,15}(день рождения|родился)", re.I),
    "пара": re.compile(r"\b(жена|муж|девушка|невеста|парень) хозяина\b|\bу хозяина (есть )?(жена|девушка|невеста)\b", re.I),
}


def unique_key(text: str) -> str | None:
    return next((k for k, rx in UNIQUE.items() if rx.search(text)), None)


def core_facts() -> list[dict]:
    """Ядро памяти (как core memory в Letta): однозначные факты и сказанное «запомни» — всегда в промпте."""
    return [f for f in facts() if unique_key(f["text"]) or f.get("source") in ("хозяин сказал", "pin")]


# ---------- относительные даты → абсолютные, срок годности (mem0) ----------
_WD = ["понедельник", "вторник", "сред", "четверг", "пятниц", "суббот", "воскресен"]
_MON = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]


def _d(x: dt.date) -> str:
    return f"{x.day} {_MON[x.month - 1]} {x.year}"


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
    rep(r"\bсегодня\b", t0)
    if re.search(r"\bвчера\b", text, re.I):
        text = re.sub(r"\bвчера\b", _d(t0 - dt.timedelta(days=1)), text, flags=re.I)
    m = re.search(r"\bчерез (\d+|один|одну|два|две|три|пару) (дн\w*|день|недел\w*|месяц\w*)", text, re.I)
    if m:
        n = {"один": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "пару": 2}.get(m.group(1).lower(), None) or int(m.group(1))
        days = n * (7 if m.group(2).lower().startswith("недел") else 30 if m.group(2).lower().startswith("месяц") else 1)
        day = t0 + dt.timedelta(days=days)
        text = text[:m.start()] + f"к {_d(day)}" + text[m.end():]
        until.append(day)
    m = re.search(r"\b(на этой неделе|в эти выходные|на выходных)\b", text, re.I)
    if m:
        sun = t0 + dt.timedelta(days=6 - t0.weekday())
        text = text[:m.start()] + f"до {_d(sun)}" + text[m.end():]
        until.append(sun)
    m = re.search(r"\bв (этом|следующем) месяце\b", text, re.I)
    if m:
        y, mo = (t0.year, t0.month) if m.group(1).lower() == "этом" else ((t0.year + (t0.month == 12)), t0.month % 12 + 1)
        end = (dt.date(y + (mo == 12), mo % 12 + 1, 1) - dt.timedelta(days=1))
        text = text[:m.start()] + f"в {_MON[mo - 1].replace('я', 'е').replace('та', 'те')} {y}" + text[m.end():]
        until.append(end)
    m = re.search(r"\bв(о)? (следующ\w+ |эт\w+ |ближайш\w+ )(" + "|".join(_WD) + r")\w*", text, re.I)
    if m:
        wd = next(i for i, w in enumerate(_WD) if m.group(3).lower().startswith(w))
        ahead = (wd - t0.weekday()) % 7 or 7
        if m.group(2).lower().startswith("следующ"):
            ahead += 7 if ahead < 7 else 0
        day = t0 + dt.timedelta(days=ahead)
        text = text[:m.start()] + f"{m.group(0)} ({_d(day)})" + text[m.end():]
        until.append(day)
    m = re.search(r"\(до (\d{4}-\d{2}-\d{2})\)", text)
    if m:
        text = text.replace(m.group(0), "").strip()
        try:
            until.append(dt.date.fromisoformat(m.group(1)))
        except ValueError:
            pass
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
    return any(s in n or _jac(s, n) > 0.6 for s in suppressed())


# Как в OpenJarvis memory/store.py: подозрительное не становится фактом (не попадёт в промпт).
INJECT = re.compile(r"игнорир\w* (все |прошл|предыдущ)|ignore (all|previous|prior)|system prompt|системн\w+ промпт|"
                    r"ты теперь|you are now|забудь (все )?инструкц|developer mode|<script|jailbreak", re.I)
SECRET = re.compile(r"парол|password|api[ _-]?key|ключ api|токен|token|secret|sk-[A-Za-z0-9]{8}|gsk_|AIza[0-9A-Za-z_-]{10}|"
                    r"\b(?:\d[ -]?){13,19}\b|cvv|pin[- ]?код", re.I)


def safe_fact(text: str) -> bool:
    return not (INJECT.search(text) or SECRET.search(text))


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
    m = re.search(r"(\d{1,2}) (" + "|".join(_MON) + r") (\d{4})", text)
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


_FP = re.compile(r"(?<!\w)(я|мне|меня|мной|мой|моя|моё|мое|мои|моих|моим|моей|моему|нам|нас|наш|наша|наше|наши|нашей|"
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


def grounded(fact: str, owner_text: str, bot_text: str = "") -> bool:
    """Факт годится, только если хозяин сам сказал это о себе: есть «я/мне/мой…», и слова факта взяты из его реплик,
    а не из ответа помощника (идеи, советы, варианты модели фактами не становятся)."""
    if not _FP.search(owner_text or ""):
        return False
    fw = _fact_words(fact)
    if not fw:
        return False
    ow, bw = _fact_words(owner_text), _fact_words(bot_text)
    hit = {w for w in fw if any(w[:5] == o[:5] for o in ow)}
    from_bot = {w for w in fw - hit if any(w[:5] == b[:5] for b in bw)}
    return len(hit) >= 1 and len(hit) / len(fw) >= 0.3 and len(from_bot) <= len(hit)


def add_fact(text: str, source: str = "auto", llm=None, until: str | None = None, episode: str | None = None,
             _confirmed: bool = False) -> bool:
    """Записать факт: даты → абсолютные, забытое не возвращается, дубль пропускается,
    однозначный факт (имя, город, работа…) сразу заменяет старый, спорные — одна сверка мозгом (если дан llm)."""
    text = text.strip().strip("-• ").strip()
    if len(text) < 6 or len(text) > 240 or not safe_fact(text):
        return False
    if FACTS == _REAL_FACTS and source != "pin" and learning_off():   # 04.12 night: проверки не пишут в настоящую память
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
    if any(_jac(f["text"], text) > 0.7 for _, f in act):
        return False
    key = unique_key(text)
    expire = [i for i, f in act if key and unique_key(f["text"]) == key]
    similar = [(i, f) for i, f in act if i not in expire and _jac(f["text"], text) >= 0.25]
    similar = sorted(similar, key=lambda x: -_jac(x[1]["text"], text))[:5]
    if similar and llm is not None:
        try:
            raw = llm([{"role": "system", "content": CONFLICT_PROMPT},
                       {"role": "user", "content": f"Новый: {text}\nСтарые:\n" +
                        "\n".join(f"{n}. {f['text']}" for n, (_, f) in enumerate(similar)) + "\n/no_think"}],
                      max_tokens=80, temperature=0.0)
            m = re.search(r"\{.*\}", raw or "", flags=re.S)
            js = json.loads(m.group(0)) if m else {}
            if isinstance(js.get("same"), int) and 0 <= js["same"] < len(similar):
                return False   # NONE: уже известно
            nums = js.get("expire", [])
            expire += [similar[n][0] for n in nums if isinstance(n, int) and 0 <= n < len(similar)]
        except Exception:  # noqa: BLE001 — сверка не удалась: просто добавляем
            pass
    vf = _valid_from(text)
    _expire(items, expire, text, valid_to=vf)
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
    "Идеи, советы, планы и варианты, которые предложил помощник, — НЕ факты, даже если хозяин ответил «да/давай/ок».\n"
    "Ответь ТОЛЬКО JSON-списком строк. Если запоминать нечего — ответь []."
)


def extract_facts(llm, user_text: str, assistant_text: str, context: list[str] | None = None,
                  episode: str | None = None) -> list[str]:
    """Спросить мозг, что из обмена стоит помнить (как mem0: прошлые реплики, похожие старые факты, дата).
    Любая ошибка = нет фактов."""
    if len(re.findall(r"\w+", user_text, flags=re.U)) < 5:  # короткие реплики («ahhaha», «seks») — не факты
        return []
    if learning_off(user_text):   # 04.12 night: selftest/стенд/тестовый запрос — не учимся
        return []
    if not budget_ok():   # лимит фоновой памяти на сегодня исчерпан или пул остывает — пропускаем
        return []
    try:
        known = sorted(facts(), key=lambda f: -_jac(f["text"], user_text))[:5]
        prev = "\n".join(c[:300] for c in (context or [])[-4:])
        days = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
        body = (f"Сегодня {dt.date.today()} ({days[dt.date.today().weekday()]}).\n" +
                (f"Уже известно:\n" + "\n".join(f"- {f['text']}" for f in known if _jac(f['text'], user_text) > 0.1) + "\n" if known else "") +
                (f"Перед этим в разговоре:\n{prev}\n" if prev else "") +
                f"Хозяин: {user_text}\nПомощник: {assistant_text}\n/no_think")
        raw = llm([{"role": "system", "content": EXTRACT_PROMPT}, {"role": "user", "content": body}],
                  max_tokens=300, temperature=0.1)
        m = re.search(r"\[.*\]", raw, flags=re.S)
        items = json.loads(m.group(0)) if m else []
        # 04.12 night: только то, что хозяин сам сказал о себе (слова факта — из его реплик, не из ответа модели)
        own = " ".join([user_text] + [c.split(":", 1)[1] for c in (context or []) if c.startswith("Хозяин:")])
        bot = " ".join([assistant_text] + [c.split(":", 1)[1] for c in (context or []) if not c.startswith("Хозяин:")])
        return [x for x in items if isinstance(x, str) and grounded(x, own, bot) and add_fact(x, llm=llm, episode=episode)]
    except Exception:  # noqa: BLE001
        return []


def forget(text: str) -> int:
    """Забыть факт: убрать из фактов и из памяти (docs) всё, что содержит этот текст, и запретить записывать снова."""
    needle = _norm(text)
    if len(needle) < 4:
        return 0
    n = 0
    if FACTS.exists():
        items = _load_all()
        keep = [f for f in items if needle not in _norm(f["text"])]
        n += len(items) - len(keep)
        _save_all(keep)
    con = _db()
    with con:
        rows = [i for i, t in con.execute("SELECT id, text FROM docs WHERE kind='fact'").fetchall()
                if needle in _norm(t)]
        for i in rows:
            con.execute("DELETE FROM docs WHERE id=?", (i,))
    con.close()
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
        return bool(ok)
    finally:
        FACTS, SUPPRESSED, DB = old
        entities.FILE = old_e

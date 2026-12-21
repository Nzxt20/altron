"""Память из истории браузера — ТОЛЬКО по команде хозяина, локально.

«изучи историю браузера» (за 7 дней) / «изучи историю браузера за 30 дней» → заголовки и адреса страниц
(Chrome, Arc, Brave, Edge — их файлы History; Safari — если у Python есть «Полный доступ к диску») в долгую память (kind «browser»).
Пароли, банки, почта, личные кабинеты пропускаются. «что я читал в браузере про X» — поиск. «забудь историю браузера» — удалить.
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path

HOME = Path.home()
SOURCES = {"Chrome": HOME / "Library/Application Support/Google/Chrome/Default/History",
           "Arc": HOME / "Library/Application Support/Arc/User Data/Default/History",
           "Brave": HOME / "Library/Application Support/BraveSoftware/Brave-Browser/Default/History",
           "Edge": HOME / "Library/Application Support/Microsoft Edge/Default/History",
           "Safari": HOME / "Library/Safari/History.db"}
SKIP = re.compile(r"bank|login|signin|auth|password|account|mail\.|gmail|checkout|pay|wallet|kaspi|click\.uz|payme|oauth|token", re.I)
LEARN = re.compile(r"^изучи историю браузера(?:\s+за\s+(?P<d>\d+)\s+дн\w*)?$", re.I)
ASK = re.compile(r"^что я (?:читал|смотрел|открывал) в браузере (?:про|о|об)\s+(?P<q>.+?)\??$", re.I)
FORGET = re.compile(r"^забудь историю браузера$", re.I)


def read(days: int = 7) -> list[tuple[str, str, str, str]]:
    out = []
    since = dt.datetime.now() - dt.timedelta(days=days)
    for name, p in SOURCES.items():
        if not p.exists():
            continue
        tmp = Path(tempfile.mkdtemp()) / "h.db"
        try:
            shutil.copy2(p, tmp)   # браузер держит файл открытым — читаем копию
            con = sqlite3.connect(tmp)
            if name == "Safari":
                base = dt.datetime(2001, 1, 1)
                rows = con.execute("SELECT i.url, v.title, v.visit_time FROM history_visits v JOIN history_items i ON i.id=v.history_item "
                                   "WHERE v.visit_time > ? ORDER BY v.visit_time DESC LIMIT 3000", ((since - base).total_seconds(),)).fetchall()
                rows = [(u, t or "", (base + dt.timedelta(seconds=ts)).isoformat(timespec="minutes")) for u, t, ts in rows]
            else:
                base = dt.datetime(1601, 1, 1)
                rows = con.execute("SELECT url, title, last_visit_time FROM urls WHERE last_visit_time > ? ORDER BY last_visit_time DESC LIMIT 3000",
                                   (int((since - base).total_seconds() * 1e6),)).fetchall()
                rows = [(u, t or "", (base + dt.timedelta(microseconds=ts)).isoformat(timespec="minutes")) for u, t, ts in rows]
            con.close()
        except (OSError, sqlite3.Error, PermissionError):
            continue
        out += [(name, u, t, ts) for u, t, ts in rows if u.startswith("http") and not SKIP.search(u)]
    return out


def learn(days: int = 7) -> str:
    import brain
    rows = read(days)
    if not rows:
        return "Историю браузера прочитать не вышло (для Safari нужен «Полный доступ к диску» для Python)."
    by_day: dict[str, list[str]] = {}
    seen = set()
    for name, u, t, ts in rows:
        key = re.sub(r"[?#].*$", "", u)
        if key in seen or not t:
            continue
        seen.add(key)
        by_day.setdefault(ts[:10], []).append(f"{ts[11:16]} {t[:120]} — {key[:150]} ({name})")
    n = 0
    for day, items in by_day.items():
        n += brain.add("browser", f"история {day}", f"браузер {day}", "\n".join(items), origin="browser_mem")
    return f"Изучил историю браузера за {__import__('ru_plural').pl(days, 'день', 'дня', 'дней')}: {__import__('ru_plural').pl(len(seen), 'страница', 'страницы', 'страниц')} ({__import__('ru_plural').pl(n, 'новый кусок', 'новых куска', 'новых кусков')}). Спросите «что я читал в браузере про …»."


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    m = LEARN.match(t)
    if m:
        return learn(int(m.group("d") or 7))
    if FORGET.match(t):
        import brain
        with brain._lock, brain._db() as con:
            n = con.execute("DELETE FROM docs WHERE kind='browser'").rowcount
        return f"Историю браузера из памяти удалил ({__import__('ru_plural').pl(n, 'кусок', 'куска', 'кусков')})."
    m = ASK.match(t)
    if m:
        import brain
        hs = brain.search(m.group("q"), k=5, kinds=("browser",))
        if not hs:
            return "В изученной истории браузера про это нет (скажите «изучи историю браузера»)."
        q = [w.lower()[:5] for w in re.findall(r"\w{4,}", m.group("q"))]
        lines = [l for h in hs for l in h["text"].splitlines() if any(w in l.lower() for w in q)][:8]
        return "Из истории браузера:\n" + "\n".join(f"• {l}" for l in lines) if lines else "\n".join(h["title"] for h in hs)
    return None

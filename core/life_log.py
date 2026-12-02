"""Лента экрана с поиском (как Rewind/screenpipe, но локально и по желанию). По умолчанию ВЫКЛЮЧЕНА.

«включи ленту экрана» → раз в 5 минут снимок экрана → локальный OCR (Apple Vision) → текст в долгую память (kind «screen»)
с приложением и временем; сам снимок сразу удаляется. Окна с паролями/банком/секретами (screen.secret_reason) не пишутся.
Хранится 7 дней. «что было на экране про X» / «что я смотрел вчера про X» — поиск. «выключи ленту экрана».
Звук отдельно не пишется: всё сказанное Альтрону и так лежит в memory/dialogs.
Тикает из демона тихого стража (heartbeat), отдельного процесса нет.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "memory" / "life_log.json"
EVERY = 300
KEEP_DAYS = 7
ON = re.compile(r"^(включи|запусти)\s+(ленту|запись)\s+экрана", re.I)
OFF = re.compile(r"^(выключи|останови|отключи)\s+(ленту|запись)\s+экрана", re.I)
ASK = re.compile(r"^что (было|я видел|я смотрел|я читал)\s+(на экране\s+)?(вчера\s+|сегодня\s+)?(про|о|об)\s+(?P<q>.+?)\??$", re.I)


def _st() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"on": False, "last": 0, "last_hash": ""}


def _save(st: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


def tick() -> bool:
    st = _st()
    if not st.get("on") or time.time() - st.get("last", 0) < EVERY or os.environ.get("ALTRON_SELFTEST"):
        return False
    st["last"] = time.time()
    _save(st)
    import brain
    import screen
    app = screen._front_app()
    p = screen.capture()
    if not p:
        return False
    try:
        text = "\n".join(t for t, _ in screen.ocr(p))
    finally:
        screen.forget(p)
    if len(text) < 40 or screen.secret_reason(text, app):
        return False
    h = str(hash(text[:2000]))
    if h == st.get("last_hash"):
        return False
    st["last_hash"] = h
    _save(st)
    brain.add("screen", f"{dt.datetime.now():%F %H:%M} {app}", f"экран: {app}", text[:6000])
    return True


def prune() -> int:
    import brain
    lim = (dt.datetime.now() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    with brain._lock, brain._db() as con:
        return con.execute("DELETE FROM docs WHERE kind='screen' AND ts < ?", (lim,)).rowcount


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    if ON.match(t):
        st = _st()
        st["on"] = True
        _save(st)
        return ("Лента экрана включена: раз в 5 минут читаю текст с экрана (локально, снимки не храню, "
                "окна с паролями пропускаю, 7 дней). Выключить: «выключи ленту экрана».")
    if OFF.match(t):
        st = _st()
        st["on"] = False
        _save(st)
        return "Лента экрана выключена."
    m = ASK.match(t)
    if m:
        import brain
        hs = brain.search(m.group("q"), k=5, kinds=("screen",))
        if not hs:
            return "В ленте экрана ничего про это нет" + ("" if _st().get("on") else " (она выключена: «включи ленту экрана»)") + "."
        return "На экране было:\n" + "\n".join(f"• {h['source']}: {re.sub(r'\s+', ' ', h['text'])[:200]}" for h in hs)
    return None

"""Обратная связь на ответы, привязанная к трассе (как feedback/traces в Langfuse/OpenJarvis).

«хороший ответ» / «👍» / «плохой ответ» / «👎» / «оценка 2» → memory/feedback.jsonl:
{вопрос, ответ, агент, модель, время} последнего обмена (из logs и диалога).
Плохая оценка сразу даёт урок (как с раздражением). «отзывы» — счёт за неделю.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "memory" / "feedback.jsonl"
GOOD = re.compile(r"^(хороший ответ|отличный ответ|молодец|👍|лайк|оценка\s*[45])\W*$", re.I)
BAD = re.compile(r"^(плохой ответ|неправильный ответ|ответ плохой|👎|дизлайк|оценка\s*[123])\W*(?P<why>.*)$", re.I)
STATS = re.compile(r"^(отзывы|мои оценки|статистика оценок)\??$", re.I)


def _trace() -> dict:
    """Последний обмен + что о нём есть в журнале (агент, модель)."""
    import altron as A
    hist = A.recent_dialog(6)
    q = next((m["content"] for m in reversed(hist[:-1]) if m["role"] == "user"), "")
    a = next((m["content"] for m in reversed(hist) if m["role"] == "assistant"), "")
    tr = {"q": q[:600], "a": a[:1200]}
    try:
        lines = (A.LOGS / f"{dt.date.today()}.jsonl").read_text(encoding="utf-8").splitlines()[-300:]
        for l in reversed(lines):
            try:
                r = json.loads(l)
            except ValueError:
                continue
            if r.get("kind") == "agent" and "agent" not in tr:
                tr["agent"] = r.get("agent")
            if r.get("model") and "model" not in tr:
                tr["model"] = str(r.get("model"))[:80]
            if "agent" in tr and "model" in tr:
                break
    except Exception:  # noqa: BLE001
        pass
    return tr


def add(score: int, why: str = "") -> dict:
    row = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "score": score, "why": why[:300], **_trace()}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def stats(days: int = 7) -> str:
    try:
        rows = [json.loads(l) for l in FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError:
        rows = []
    lim = (dt.datetime.now() - dt.timedelta(days=days)).isoformat()
    rows = [r for r in rows if r["ts"] >= lim]
    if not rows:
        return "Оценок за неделю нет. Скажите «хороший ответ» или «плохой ответ» после моего ответа."
    good = sum(1 for r in rows if r["score"] >= 4)
    bad = [r for r in rows if r["score"] <= 3]
    return f"За {__import__('ru_plural').pl(days, 'день', 'дня', 'дней')} оценок {len(rows)}: хороших {good}, плохих {len(bad)}." + \
        (f" Последний плохой: «{bad[-1]['q'][:80]}»." if bad else "")


def command(text: str) -> str | None:
    t = text.strip()
    if GOOD.match(t):
        add(5)
        return "Спасибо, запомнил, что так отвечать хорошо."
    m = BAD.match(t)
    if m:
        sc = int(re.search(r"\d", t).group()) if re.search(r"оценка\s*\d", t, re.I) else 1
        row = add(sc, m.group("why"))
        try:
            import altron as A
            import threading
            threading.Thread(target=A.reflect_now, args=(f"Хозяин оценил ответ плохо: {m.group('why') or row['a'][:200]}",),
                             daemon=True).start()
        except Exception:  # noqa: BLE001
            pass
        return "Понял, ответ плохой. Записал с вопросом и ответом, урок сделаю сразу." + ("" if m.group("why") else " Что было не так?")
    if STATS.match(t):
        return stats()
    return None

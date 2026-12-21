"""Короткая память о договорённостях — для «я же тебе говорил…».

digest() → 5–12 строк (до ~900 символов) для системного промпта (голос и чат):
  • ближайшие напоминания (memory/reminders.json) и задачи по расписанию (tasks_sched, только чтение);
  • что стало с напоминаниями за 2 дня (журнал: сказано / уведомлением / пропущено / удалено);
  • просьбы хозяина и обещания Альтрона за 3 дня из дневников разговоров (напомни, не забудь, договорились…).
Кэш: пересчёт, только если файлы изменились (и не чаще раза в 15 с) — голос не тормозит.
"""
from __future__ import annotations

import datetime as dt
import re
import time

ASK = re.compile(r"напомни|напоминани|не забудь|договорил|запомни|обеща|сделай .*(через|завтра|в \d)|"
                 r"я же (тебе )?(говорил|просил)|через \d+ (минут|час|дн)|napomni|eslat|ne zabud", re.I)
PROMISE = re.compile(r"\b(напомню|поставил напоминание|договорились|обещаю|не забуду)\b", re.I)
EVENT = {"spoken": "сказал вслух", "notified": "только уведомлением", "missed": "ПРОПУЩЕНО",
         "deleted": "удалено", "taken": "выдано"}
_cache = {"key": None, "at": 0.0, "text": ""}
MAX = 900


def _key() -> tuple:
    import altron as A
    import skills
    out = []
    for p in (skills.REMINDERS, skills._journal_path(), A.DIALOGS / f"{dt.date.today()}.md"):
        try:
            out.append(p.stat().st_mtime)
        except OSError:
            out.append(0)
    return tuple(out) + (time.strftime("%Y-%m-%d %H"),)


def _dialog_lines(days: int = 3, limit: int = 6) -> list[str]:
    import altron as A
    out = []
    sup = A._suppressed_list()
    for back in range(days - 1, -1, -1):
        d = dt.date.today() - dt.timedelta(days=back)
        p = A.DIALOGS / f"{d}.md"
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        for m in re.finditer(r"\*\*(\d\d:\d\d):\d\d (.+?):\*\* (.*?)(?=\n\n\*\*|\Z)", text, flags=re.S):
            who, said = m.group(2), " ".join(m.group(3).split())
            mine = who.startswith(A.CFG["name"])
            if (not mine and ASK.search(said)) or (mine and PROMISE.search(said)):
                if sup and A._hide_forgotten(said, sup) != said:   # 21.12 r3-memory: «забудь» — и из договорённостей
                    continue
                day = "сегодня" if back == 0 else ("вчера" if back == 1 else f"{d:%d.%m}")
                out.append(f"{day} {m.group(1)} {'Альтрон' if mine else 'Хозяин'}: {said[:110]}")
    return out[-limit:]


def broken(days: int = 2) -> list[str]:
    """Обещания «в 10:01 напомню: …» из разговоров, время прошло, а в журнале не сказано и не уведомлено."""
    import altron as A
    import skills
    done = [e.get("at", 0) for e in skills.recent_journal(days + 1) if e.get("event") in ("spoken", "notified", "taken")]
    out = []
    for back in range(days - 1, -1, -1):
        d = dt.date.today() - dt.timedelta(days=back)
        try:
            text = (A.DIALOGS / f"{d}.md").read_text(encoding="utf-8")
        except OSError:
            continue
        for m in re.finditer(r"\*\*(\d\d):(\d\d):\d\d " + re.escape(A.CFG["name"]) +
                             r"[^*]*:\*\* [^\n]*?\b(\d{1,2}):(\d{2})\s+напомню:?\s*([^\n*]{2,80}?)\s*[.!\n]", text):
            said = dt.datetime.combine(d, dt.time(int(m.group(1)), int(m.group(2))))
            at = dt.datetime.combine(d, dt.time(int(m.group(3)), int(m.group(4))))
            if at < said:
                at += dt.timedelta(days=1)
            if at > dt.datetime.now() or any(abs(x - at.timestamp()) < 120 for x in done):
                continue
            when = at.strftime("%H:%M") if at.date() == dt.date.today() else at.strftime("%d.%m %H:%M")
            out.append(f"НЕ ВЫПОЛНЕНО: обещал на {when} «{m.group(5).strip()}» — вовремя не прозвучало (сбой напоминаний, исправлен).")
    return out[-3:]


def digest() -> str:
    now = time.time()
    if now - _cache["at"] < 15 and _cache["text"] is not None and _cache["key"] is not None:
        return _cache["text"]
    try:
        key = _key()
    except Exception:  # noqa: BLE001
        key = None
    if key is not None and key == _cache["key"]:
        _cache["at"] = now
        return _cache["text"]
    lines = []
    try:
        import skills
        items = sorted(skills._load(), key=lambda r: r["at"])[:4]
        if items:
            lines.append("Поставленные напоминания: " + "; ".join(f"{skills.when_text(r['at'])} — {r['text']}" for r in items))
        else:
            lines.append("Поставленных напоминаний сейчас нет.")
        ev = [e for e in skills.recent_journal(2) if e.get("event") in EVENT and e.get("text")][-4:]
        for e in ev:
            lines.append(f"Напоминание на {e.get('at_text', '')[5:].replace('-', '.')} «{e['text']}» — {EVENT[e['event']]}")
    except Exception:  # noqa: BLE001
        pass
    try:
        lines += broken()
    except Exception:  # noqa: BLE001
        pass
    try:
        import tasks_sched
        ts = [t for t in tasks_sched.load() if t.get("cmd")][:3]
        if ts:
            lines.append("Задачи по расписанию: " + "; ".join(f"{tasks_sched.when_text(t)} — {t['cmd'][:60]}" for t in ts))
    except Exception:  # noqa: BLE001
        pass
    try:
        talk = _dialog_lines()
        if talk:
            lines.append("Из разговоров (просьбы и обещания):")
            lines += [f"- {x}" for x in talk]
    except Exception:  # noqa: BLE001
        pass
    text = "\n".join(lines)
    while len(text) > MAX and len(lines) > 2:   # сначала выкидываем самые старые реплики
        idx = next((i for i, x in enumerate(lines) if x.startswith("- ")), len(lines) - 1)
        lines.pop(idx)
        text = "\n".join(lines)
    _cache.update(key=key, at=now, text=text[:MAX])
    return _cache["text"]


RULE = ("Договорённости (правда из журнала; чего нет — того не ставили). На «я же говорил» сверяйся с этим "
        "и честно скажи, что поставлено, сказано или потеряно. Ставит напоминания только команда «напомни <когда> <что>».\n")


def block(max_chars: int = MAX) -> str:
    d = digest()
    if len(d) > max_chars:   # голосу — короче: ближайшее и последние реплики
        lines = d.split("\n")
        while len("\n".join(lines)) > max_chars and len(lines) > 2:
            idx = next((i for i, x in enumerate(lines) if x.startswith("- ")), len(lines) - 1)
            lines.pop(idx)
        d = "\n".join(lines)[:max_chars]
    return RULE + d if d else ""

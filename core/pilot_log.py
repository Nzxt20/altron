"""22.12 hub: журнал действий пилота (мышь/клавиатура/окна) за последние ~30 минут.

Альтрон на «ты сейчас управлял Mac'ом?» ответил «нет, только словами», хотя курсором управлял (00:40).
Теперь каждое действие пилота (режим управления, задача, итог) пишется в cache/pilot_journal.jsonl —
общий файл для голоса, сервера и проверок. Мозг видит журнал в контексте, а прямой вопрос
«ты управлял? что ты сделал мышкой?» получает честный ответ по журналу. «Не управлял» — только если журнал пуст.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "cache" / "pilot_journal.jsonl"
WINDOW = 30 * 60
KEEP = 200

LABEL = {"mode_on": "взял управление", "mode_off": "отпустил управление", "task": "задача", "fast": "сделал"}

# «ты управлял?», «сейчас ты управлял макбуком, да», «почему обманываешь, управлял ты MacBook», «что ты сделал мышкой»,
# «ты двигал курсор?», «это ты мышь двигал?», «что ты делал на экране»
_OBJ = r"(?:мак\w*|макбук\w*|macbook\S*|mac\b|компьютер\w*|ноутбук\w*|мыш\w*|курсор\w*|экран\w*)"
RX_ASK = re.compile(
    r"(?:\bты\b.{0,25}\b(?:управлял\w*|двигал\w*|водил\w*|кликал\w*|нажимал\w*|трогал\w*|брал\w*\s+управлени\w*))"
    r"|(?:(?:управлял\w*|двигал\w*|водил\w*|трогал\w*)\b.{0,15}\bты\b)"
    r"|(?:\bчто\s+(?:ты\s+)?(?:сейчас\s+|только\s+что\s+|там\s+)?(?:сделал|делал|натворил)\w*\b.{0,25}\b" + _OBJ + r")"
    r"|(?:\bчто\s+(?:ты\s+)?(?:сделал|делал)\w*\s+(?:мышк\w*|мышью|руками|на\s+" + _OBJ + r"))",
    re.I)


def _off() -> bool:
    return bool(os.environ.get("ALTRON_SELFTEST")) and FILE == ROOT / "cache" / "pilot_journal.jsonl"


def add(kind: str, task: str = "", result: str = "", **kw) -> None:
    """Записать действие. В проверках (ALTRON_SELFTEST) боевой журнал не трогаем."""
    if _off():
        return
    row = {"t": time.time(), "kind": kind, "task": " ".join(str(task or "").split())[:160],
           "result": " ".join(str(result or "").split())[:160], "src": Path(sys.argv[0] if sys.argv else "").name, **kw}
    try:
        FILE.parent.mkdir(exist_ok=True)
        lines = FILE.read_text(encoding="utf-8").splitlines()[-KEEP:] if FILE.exists() else []
        lines.append(json.dumps(row, ensure_ascii=False))
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        tmp.replace(FILE)
    except OSError:
        pass


def recent(secs: float = WINDOW, now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    out = []
    try:
        for ln in FILE.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if now - float(r.get("t", 0)) <= secs:
                out.append(r)
    except OSError:
        pass
    return out


def _line(r: dict) -> str:
    hm = time.strftime("%H:%M", time.localtime(float(r["t"])))
    k = r.get("kind")
    if k in ("mode_on", "mode_off"):
        return f"{hm} — {LABEL[k]}" + (f" ({r['why']})" if r.get("why") else "")
    s = f"{hm} — {r.get('task') or 'действие'}"
    if r.get("result"):
        s += f" → {r['result'][:90]}"
    return s


def lines(secs: float = WINDOW, n: int = 8) -> list[str]:
    rows = [r for r in recent(secs) if r.get("kind") in ("task", "fast", "mode_on", "mode_off")]
    return [_line(r) for r in rows[-n:]]


def brain_block() -> str:
    """Блок для контекста мозга: что пилот делал за 30 мин. Пусто — явно сказать «журнал пуст»."""
    ls = lines()
    if not ls:
        return ("Журнал действий пилота (мышь, клавиатура, окна) за последние 30 минут пуст — "
                "если спросят, управлял ли ты Mac, честно: за это время не управлял.")
    return ("Журнал действий пилота — это делал ТЫ сам мышью/клавиатурой/окнами на Mac хозяина за последние 30 минут "
            "(на «ты управлял? что сделал?» отвечай по нему, не отрицай):\n" + "\n".join(f"- {x}" for x in ls))


def asks(text: str) -> bool:
    return bool(RX_ASK.search(text or ""))


def answer(text: str) -> str | None:
    """Прямой вопрос про управление → честный ответ по журналу (без мозга, без выдумок)."""
    if not asks(text):
        return None
    rows = [r for r in recent() if r.get("kind") in ("task", "fast", "mode_on", "mode_off")]
    if not rows:
        return "За последние 30 минут я мышью и клавиатурой не управлял."
    acts = [r for r in rows if r.get("kind") in ("task", "fast")]
    if not acts:
        return "Да, брал управление, но задач не выполнял: " + "; ".join(_line(r) for r in rows[-3:]) + "."
    return "Да, управлял. " + "; ".join(_line(r) for r in acts[-4:]) + "."

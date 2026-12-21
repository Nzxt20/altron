"""V4: голосовые разговоры — в общую историю чатов (memory/chats/voice-ГГГГММДД.json).

Altron Chat видит их в списке чатов, мини-чат подхватывает свежий разговор (ответ, начатый голосом,
виден и в окне). Пишем атомарно: чтение → добавление → os.replace.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
from pathlib import Path

CHATS = Path(__file__).resolve().parent.parent / "memory" / "chats"
_LOCK = threading.Lock()
_MONTHS = "янв фев мар апр мая июн июл авг сен окт ноя дек".split()


def chat_id(day: dt.date | None = None) -> str:
    return "voice-" + (day or dt.date.today()).strftime("%Y%m%d")


def add(user: str, reply: str) -> None:
    """Пара «сказал — ответил». Ошибки молча: история не должна мешать голосу."""
    user, reply = " ".join(str(user or "").split()), str(reply or "").strip()
    if not user or not reply or os.environ.get("ALTRON_SELFTEST"):
        return
    try:
        CHATS.mkdir(parents=True, exist_ok=True)
        d = dt.date.today()
        p = CHATS / f"{chat_id(d)}.json"
        with _LOCK:
            try:
                c = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                c = {"id": chat_id(d), "title": f"Голос · {d.day} {_MONTHS[d.month - 1]}", "messages": [], "voice": True}
            now = time.time()
            c["messages"] += [{"role": "user", "content": user, "t": now, "voice": True},
                              {"role": "assistant", "content": reply, "t": now + 0.001, "voice": True}]
            c["messages"] = c["messages"][-400:]
            c["updated"] = dt.datetime.now().isoformat(timespec="seconds")
            tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, p)
    except Exception:  # noqa: BLE001
        pass

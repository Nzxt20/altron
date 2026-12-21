"""Telegram для Альтрона (Telethon, всё локально).

Хозяин сам: 1) my.telegram.org → API development tools → api_id и api_hash;
2) кладёт их в config/telegram.json: {"api_id": 123, "api_hash": "…", "phone": "+998…"};
3) один раз входит:  venv/bin/python core/tg.py login   (код придёт в Telegram — вводит сам).
Сессия хранится в memory/telegram/ (на SSD, никуда не уходит).

Отправка сообщений — только после «да» хозяина (голосом или кнопкой).
Обучение на переписке — только на чатах, которые хозяин сам разрешил («учись на чате с …»).
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import altron as A  # noqa: E402

CONF = A.ROOT / "config" / "telegram.json"
DIR = A.MEM / "telegram"
SESSION = DIR / "altron"
OPTIN = DIR / "optin.json"
NOT_READY = ("Telegram ещё не подключён. Нужно: my.telegram.org → API development tools → api_id и api_hash "
             "в config/telegram.json, затем один раз войти: venv/bin/python core/tg.py login.")


def ready() -> bool:
    return CONF.exists() and SESSION.with_suffix(".session").exists()


def client():
    from telethon import TelegramClient
    c = json.loads(CONF.read_text(encoding="utf-8"))
    DIR.mkdir(parents=True, exist_ok=True)
    return TelegramClient(str(SESSION), int(c["api_id"]), c["api_hash"])


def run(coro_fn):
    async def go():
        async with client() as cl:
            return await coro_fn(cl)
    return asyncio.run(go())


async def _find(cl, name: str):
    """Найти чат по имени, @username или части названия."""
    name = name.strip().lstrip("@")
    try:
        return await cl.get_entity(name)
    except Exception:  # noqa: BLE001
        pass
    low = name.lower()
    async for d in cl.iter_dialogs(limit=300):
        if low in (d.name or "").lower():
            return d.entity
    return None


def unread() -> str:
    """Сводка непрочитанных (только чтение)."""
    if not ready():
        return NOT_READY

    async def go(cl):
        out = []
        async for d in cl.iter_dialogs(limit=100):
            if d.unread_count and not d.archived:
                out.append(f"{d.name}: {d.unread_count}")
        return out
    items = run(go)
    return ("Непрочитанные: " + "; ".join(items[:10])) if items else "Непрочитанных нет."


def read_chat(name: str, n: int = 10) -> str:
    if not ready():
        return NOT_READY

    async def go(cl):
        ent = await _find(cl, name)
        if not ent:
            return None
        msgs = [m async for m in cl.iter_messages(ent, limit=n)]
        return "\n".join(f"{'Вы' if m.out else 'Собеседник'}: {m.text}" for m in reversed(msgs) if m.text)
    txt = run(go)
    return txt if txt is not None else f"Не нашёл чат «{name}»."


def prepare_send(name: str, text: str, state: dict) -> str:
    """Подготовить сообщение. Отправит только skills.confirm после «да» хозяина."""
    if not ready():
        return NOT_READY

    def send() -> str:
        async def go(cl):
            ent = await _find(cl, name)
            if not ent:
                return f"Не нашёл чат «{name}»."
            await cl.send_message(ent, text)
            return f"Отправил «{name}»."
        r = run(go)
        A.log("tg_send", to=name, chars=len(text))
        return r
    state["pending"] = (f"отправить «{name}»: {text}", send, time.time(), f"tg_send:{name}", "high")
    return f"Отправить «{name}» сообщение: «{text}»? Скажите «да» или «нет»."


# ---------- обучение на переписке: только opt-in ----------
def optin() -> dict:
    return json.loads(OPTIN.read_text(encoding="utf-8")) if OPTIN.exists() else {}


def allow(name: str, on: bool = True) -> str:
    if not ready():
        return NOT_READY

    async def go(cl):
        ent = await _find(cl, name)
        return (ent.id, getattr(ent, "title", None) or getattr(ent, "first_name", None) or name) if ent else None
    hit = run(go)
    if not hit:
        return f"Не нашёл чат «{name}»."
    o = optin()
    if on:
        o[str(hit[0])] = {"name": hit[1], "since": time.strftime("%Y-%m-%d")}
    else:
        o.pop(str(hit[0]), None)
    DIR.mkdir(parents=True, exist_ok=True)
    OPTIN.write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
    return (f"Хорошо, буду учиться на чате «{hit[1]}». Данные остаются на этом Mac." if on
            else f"Больше не учусь на чате «{hit[1]}».")


def export_training(limit: int = 2000) -> str:
    """Пары «сообщение собеседника → ответ хозяина» только из разрешённых чатов → memory/training/."""
    if not ready():
        return NOT_READY
    o = optin()
    if not o:
        return "Нет разрешённых чатов. Скажите: «учись на чате с <имя>»."

    async def go(cl):
        rows = []
        for cid, info in o.items():
            msgs = [m async for m in cl.iter_messages(int(cid), limit=limit) if m.text]
            msgs.reverse()
            for prev, cur in zip(msgs, msgs[1:]):
                if not prev.out and cur.out and 2 < len(cur.text) < 600:
                    rows.append({"messages": [
                        {"role": "system", "content": f"Ты Альтрон. Отвечай в стиле хозяина, его зовут {A.CFG['owner']}."},
                        {"role": "user", "content": prev.text[:800]},
                        {"role": "assistant", "content": cur.text}], "score": 7, "day": f"tg-{cid}"})
        return rows
    rows = run(go)
    out = A.MEM / "training" / "telegram-optin.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    A.log("tg_export", chats=len(o), pairs=len(rows))
    return f"Собрал {__import__('ru_plural').pl(len(rows), 'пример', 'примера', 'примеров')} из {__import__('ru_plural').pl(len(o), 'разрешённого чата', 'разрешённых чатов', 'разрешённых чатов')} (только на этом Mac)."


def handle(t: str, low: str, state: dict) -> str | None:
    import re
    if re.search(r"(непрочитанн\w*|новые сообщения).{0,15}(телеграм|telegram)?", low) and "телеграм" in low:
        return unread()
    m = re.match(r"^(прочитай|покажи) (чат|переписку|сообщения) (с|от)\s+(.+)", low)
    if m:
        return read_chat(t[m.start(4):])
    m = re.match(r"^(напиши|отправь)\s+(в телеграм(е)?\s+)?(.+?)\s*[:,—-]\s*(.+)$", t.strip(), flags=re.I | re.S)
    if m and re.search(r"телеграм|telegram", low):
        return prepare_send(m.group(4), m.group(5), state)
    m = re.match(r"^(учись|обучайся) на (чате|переписке) с\s+(.+)", low)
    if m:
        return allow(t[m.start(3):], True)
    m = re.match(r"^(не учись|перестань учиться) на (чате|переписке) с\s+(.+)", low)
    if m:
        return allow(t[m.start(3):], False)
    return None


if __name__ == "__main__":
    if sys.argv[1:] == ["login"]:
        if not CONF.exists():
            sys.exit("Сначала создайте config/telegram.json с api_id и api_hash (my.telegram.org).")
        c = json.loads(CONF.read_text(encoding="utf-8"))
        cl = client()
        cl.start(phone=c.get("phone"))   # код и пароль вводит хозяин
        print("Готово: Telegram подключён.", cl.get_me().first_name)
        cl.disconnect()
        SESSION.with_suffix(".session").chmod(0o600)
    elif sys.argv[1:] == ["export"]:
        print(export_training())
    else:
        print(__doc__)

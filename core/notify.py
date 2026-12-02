"""Уведомления macOS: Альтрон читает новые вслух и пересказывает пачкой.

Источник — база Центра уведомлений (нужен «Полный доступ к диску» для Altron.app).
Всё хранится локально в memory/notifications/; в облако уходит только текст для пересказа.
"""
from __future__ import annotations

import datetime as dt
import json
import plistlib
import sqlite3
import time
from pathlib import Path

import altron as A

DB = Path.home() / "Library/Group Containers/group.com.apple.usernoted/db2/db"
STORE = A.MEM / "notifications"
STORE.mkdir(parents=True, exist_ok=True)
MAC_EPOCH = 978307200  # 2001-01-01


def app_name(bundle: str) -> str:
    names = {"telegram": "Telegram", "whatsapp": "WhatsApp", "mobilesms": "Сообщения", "mail": "Почта",
             "instagram": "Instagram", "youtube": "YouTube", "calendar": "Календарь", "reminders": "Напоминания",
             "facetime": "FaceTime", "slack": "Slack", "chrome": "Chrome", "safari": "Safari"}
    low = (bundle or "").lower()
    for k, v in names.items():
        if k in low:
            return v
    return (bundle or "приложение").split(".")[-1]


def readable() -> bool:
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
        con.execute("SELECT 1 FROM record LIMIT 1")
        con.close()
        return True
    except Exception:  # noqa: BLE001
        return False


def fetch(after: int) -> list[dict]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    rows = con.execute("SELECT rec_id, data, delivered_date FROM record WHERE rec_id > ? ORDER BY rec_id",
                       (after,)).fetchall()
    con.close()
    out = []
    for rid, data, ts in rows:
        try:
            p = plistlib.loads(data)
        except Exception:  # noqa: BLE001
            continue
        req = p.get("req") or {}
        title = str(req.get("titl") or "").strip()
        sub = str(req.get("subt") or "").strip()
        body = str(req.get("body") or "").strip()
        if not (title or body):
            continue
        out.append({"id": rid, "app": app_name(p.get("app", "")), "bundle": p.get("app", ""),
                    "title": title, "sub": sub, "body": body,
                    "t": dt.datetime.fromtimestamp((ts or 0) + MAC_EPOCH).isoformat(timespec="seconds")})
    return out


def save(items: list[dict]) -> None:
    with (STORE / f"{dt.date.today()}.jsonl").open("a", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def recent(hours: float = 3) -> list[dict]:
    since = dt.datetime.now() - dt.timedelta(hours=hours)
    out = []
    for p in sorted(A.real(STORE.glob("*.jsonl")))[-2:]:
        for line in p.read_text(encoding="utf-8").splitlines():
            it = json.loads(line)
            if dt.datetime.fromisoformat(it["t"]) >= since:
                out.append(it)
    return out


def line(it: dict) -> str:
    who = it["title"] + (f" ({it['sub']})" if it["sub"] else "")
    return f"{it['app']}, {who}: {it['body']}"


def summarize(items: list[dict]) -> str:
    if not items:
        return "Новых уведомлений нет."
    text = "\n".join(line(i) for i in items[-60:])
    return A.llm([{"role": "system", "content": A.system_prompt()},
                  {"role": "user", "content": (
                      "Перескажи хозяину эти уведомления очень коротко, 2–4 предложения, сначала важное "
                      "(личные сообщения, работа), рекламу и спам одной фразой или пропусти:\n\n" + text)}],
                 max_tokens=300)


def watch(speak, busy) -> None:
    """Каждые 10 с: новые уведомления → вслух (одно) или пересказом (пачка). Ночью молчит."""
    if not readable():
        A.log("notify_no_access", hint="Altron.app нужен «Полный доступ к диску»")
        return
    A.log("notify_start")
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    last = con.execute("SELECT COALESCE(MAX(rec_id), 0) FROM record").fetchone()[0]
    con.close()
    exclude = [x.lower() for x in (A.CFG.get("notify_exclude") or [])]
    while True:
        time.sleep(10)
        try:
            new = fetch(last)
        except Exception as e:  # noqa: BLE001
            A.log("notify_error", error=str(e)[:200])
            continue
        if not new:
            continue
        last = max(i["id"] for i in new)
        new = [i for i in new if not any(x in (i["bundle"] + i["app"]).lower() for x in exclude)]
        if not new:
            continue
        save(new)
        A.log("notify", count=len(new), apps=sorted({i["app"] for i in new}))
        hour = time.localtime().tm_hour
        if not A.CFG.get("notify_speak", True) or hour >= 23 or hour < 7:
            continue
        for _ in range(30):  # не перебивать разговор
            if not busy():
                break
            time.sleep(2)
        speak(line(new[0])[:220] if len(new) == 1 else summarize(new))

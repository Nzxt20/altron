"""Достучаться до хозяина: звонок, когда долгая задача готова или нужен он; будильник с настойчивым перезвоном.

• done(task, result, need_owner=False): если задача шла дольше 10 минут или нужен хозяин —
  голосом (очередь озвучки) + уведомление; если хозяин отошёл (>10 мин без клавиатуры) — Telegram;
  если в config.yaml есть twilio_* и owner_phone и owner_call_on_done: true — звонок (connectors.twilio_call).
  Осталось вставить ключи Twilio и номер, если нужен именно звонок.
• «разбуди меня в 7:00 настойчиво» / «будильник на 6:30 со звонком» → напоминание в это время и перезвон каждые 3 минуты
  (до 6 раз), пока не скажете «я встал» / «проснулся»; со звонком — ещё и Twilio (если настроен).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ALARMS = ROOT / "memory" / "alarms.json"
WAKE = re.compile(r"^(?:разбуди меня|будильник)\s+(?:в|на)\s+(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?\s*(?P<how>настойчиво|со звонком|звонком|и звони|пока не встану)", re.I)
UP = re.compile(r"^(я встал|я проснулся|проснулся|встал|выключи будильник)\W*$", re.I)


def _cfg() -> dict:
    try:
        return yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def call(text: str) -> str:
    cfg = _cfg()
    phone = cfg.get("owner_phone")
    if not phone:
        return "нет owner_phone в config.yaml"
    try:
        import connectors
        return connectors.twilio_call(phone, text)
    except Exception as e:  # noqa: BLE001
        return f"звонок не вышел: {str(e)[:100]}"


def done(task: str, result: str, started: float | None = None, need_owner: bool = False) -> str:
    """Хук для долгих задач (цели, ночная очередь, агенты)."""
    long = started is not None and time.time() - started > 600
    if not (long or need_owner):
        return "short"
    msg = (f"Нужна ваша помощь: {task[:80]}. " if need_owner else f"Готово: {task[:80]}. ") + result[:200]
    try:
        import tasks_sched
        tasks_sched.push_say(msg)
    except Exception:  # noqa: BLE001
        pass
    try:
        import alerts
        alerts.deliver(msg, "задача", 2 if need_owner else 3)
    except Exception:  # noqa: BLE001
        pass
    if _cfg().get("owner_call_on_done"):
        return call(msg)
    return "said"


def _load() -> list[dict]:
    try:
        return json.loads(ALARMS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(rows: list[dict]) -> None:
    ALARMS.parent.mkdir(parents=True, exist_ok=True)
    ALARMS.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")


def set_alarm(h: int, m: int, phone: bool) -> str:
    import skills
    at = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
    if at <= dt.datetime.now():
        at += dt.timedelta(days=1)
    ids = []
    for k in range(7):   # само время + 6 перезвонов через 3 минуты
        it = skills._add_item({"at": at.timestamp() + k * 180, "text": "Подъём!" if k == 0 else f"Подъём! ({k + 1}-й раз) Скажите «я встал»."})
        ids.append(it["id"])
    rows = _load() + [{"at": at.timestamp(), "ids": ids, "phone": phone}]
    _save(rows)
    return f"Разбужу в {at:%H:%M} и буду повторять каждые 3 минуты, пока не скажете «я встал»." + \
        (" Позвоню, если настроен Twilio." if phone else "")


def tick() -> None:
    """Из тихого стража: звонок по будильнику со звонком."""
    rows = _load()
    now = time.time()
    for r in rows:
        if r.get("phone") and not r.get("called") and r["at"] <= now < r["at"] + 1200:
            r["called"] = True
            call("Доброе утро! Пора вставать.")
    _save([r for r in rows if now - r["at"] < 3 * 3600])


def stop() -> str | None:
    rows = _load()
    now = time.time()
    act = [r for r in rows if r["at"] - 600 <= now < r["at"] + 3600]
    if not act:
        return None
    import skills
    gone = 0
    with skills._locked():
        items = skills._load()
        ids = {i for r in act for i in r["ids"]}
        keep = [i for i in items if i.get("id") not in ids]
        gone = len(items) - len(keep)
        skills._save(keep)
    _save([r for r in rows if r not in act])
    return f"Доброе утро! Будильник выключил (снял {gone} повторов)."


def command(text: str) -> str | None:
    t = text.strip().rstrip(".!")
    m = WAKE.match(t)
    if m:
        return set_alarm(int(m.group("h")), int(m.group("m") or 0), "звон" in m.group("how").lower())
    if UP.match(t):
        return stop()
    return None

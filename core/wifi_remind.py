"""Напоминания «когда окажусь в другой сети» (например дома, Wi-Fi Nemo).

macOS скрывает имя Wi-Fi от программ без доступа к геолокации, поэтому сеть узнаём по роутеру:
MAC-адрес шлюза. Сети из skip (где напоминание поставили: работа, раздача с iPhone) пропускаются,
на каждой новой сети напоминаем один раз, максимум max раз. Файл: memory/wifi_reminders.json.
Доставка: Telegram (tg_bot.push) + уведомление на Маке. tick() зовёт heartbeat раз в минуту.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "memory" / "wifi_reminders.json"


def gateway() -> tuple[str, str]:
    """(ip, mac) шлюза текущей сети или ('', '')."""
    try:
        out = subprocess.run(["route", "-n", "get", "default"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"gateway:\s*(\S+)", out)
        if not m:
            return "", ""
        ip = m.group(1)
        arp = subprocess.run(["arp", "-n", ip], capture_output=True, text=True, timeout=5).stdout
        mac = re.search(r"at\s+([0-9a-f:]{11,17})", arp)
        return ip, (mac.group(1) if mac else "")
    except Exception:  # noqa: BLE001
        return "", ""


def load() -> list[dict]:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def add(text: str, wifi: str = "", max_times: int = 3) -> dict:
    rows = load()
    ip, mac = gateway()
    row = {"id": max([r.get("id", 0) for r in rows] + [0]) + 1, "text": text, "wifi": wifi,
           "skip": [mac] if mac else [], "seen": [], "max": max_times, "made": time.strftime("%F %T")}
    rows.append(row)
    FILE.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return row


def tick() -> list[str]:
    if os.environ.get("ALTRON_SELFTEST"):
        return []
    rows = load()
    if not any(len(r.get("seen", [])) < r.get("max", 3) for r in rows):
        return []
    ip, mac = gateway()
    if not mac or ip.startswith("172.20.10."):      # нет сети или раздача с iPhone — это не дом
        return []
    fired = []
    for r in rows:
        if mac in r.get("skip", []) or mac in r.get("seen", []) or len(r.get("seen", [])) >= r.get("max", 3):
            continue
        r.setdefault("seen", []).append(mac)
        where = f" (Wi-Fi {r['wifi']})" if r.get("wifi") else ""
        msg = f"Напоминание: вы в новой сети{where}. {r['text']}"
        try:
            import tg_bot
            tg_bot.push("🔔 " + msg)
        except Exception:  # noqa: BLE001
            pass
        try:   # 21.12 r3-bugs: таймаут уведомления не должен терять напоминание (Telegram уже ушёл)
            subprocess.run(["osascript", "-e", "on run argv", "-e",
                            'display notification (item 1 of argv) with title "Альтрон"', "-e", "end run", msg[:230]],
                           check=False, timeout=10)
        except (subprocess.TimeoutExpired, OSError):
            pass
        fired.append(msg)
    if fired:
        FILE.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return fired

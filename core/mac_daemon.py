"""Фоновый демон jarvis-mac (02.12): раз в 60 с — активное приложение для учёта времени (mac_plus.sample),
раз в 20 мин — отслеживаемые страницы (web_plus.check_all, уведомление о переменах).
Запускает сторож (core/supervisor.py) по записи в memory/daemons.json. Ничего не нажимает и не отправляет наружу.
"""
from __future__ import annotations
import no_launch  # noqa: F401,E402 — 02.12: фон/самотест не открывает Календарь, Почту, Музыку, Контакты

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import altron as A  # noqa: E402

SAMPLE, WATCH = 60, 20 * 60


def _notify(lines) -> None:
    """Короткое уведомление macOS (заголовок «Альтрон»), текст — аргументом, не кодом."""
    text = " ".join(x for x in (lines if isinstance(lines, list) else [lines]) if x)[:240]
    if text:
        import mac_control
        mac_control.osa_args('on run argv\ndisplay notification (item 1 of argv) with title "Альтрон"\nend run', text)
        A.log("mac_daemon_notify", text=text[:120])


# 03.12 круг 3: (модуль, функция, период в секундах) — каждая возвращает строку/список для уведомления
CHECKS = [("mail_rules", "check_due", 300), ("imessage_agent", "watch_tick", 60), ("mac_hands", "stuck_tick", 60),
          ("home_plus", "geo_check", 300), ("devices", "uptime_check", 300), ("devices", "focus_check", 60)]


def run_checks(last: dict) -> None:
    import importlib
    for mod, fn, every in CHECKS:
        key = mod + "." + fn
        if time.time() - last.get(key, 0) < every:
            continue
        last[key] = time.time()
        try:
            _notify(getattr(importlib.import_module(mod), fn)())
        except Exception as e:  # noqa: BLE001
            A.log("mac_daemon_error", what=key, error=str(e)[:200])


def main() -> None:
    last_watch, last = 0.0, {}
    while True:
        run_checks(last)
        try:
            import mac_plus
            mac_plus.sample()
        except Exception as e:  # noqa: BLE001
            A.log("mac_daemon_error", what="sample", error=str(e)[:200])
        if time.time() - last_watch > WATCH:
            last_watch = time.time()
            try:
                import web_plus
                web_plus.check_all()
            except Exception as e:  # noqa: BLE001
                A.log("mac_daemon_error", what="watch", error=str(e)[:200])
        time.sleep(SAMPLE)


if __name__ == "__main__":
    main()

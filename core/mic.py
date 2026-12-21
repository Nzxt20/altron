"""Выключатель микрофона Альтрона — файл mic_off (тот же, что «сон»).
Кнопка 🎙 в мини-чате (/api/mic), ◉/○ в строке меню (Altron Mini.app) или сам файл.
listen.py и greeter.py следят за файлом и сразу подменяют друг друга (os.execv), без 10-секундной паузы
запускателя: выключил — слух закрыт за ~0,5 с, включил — слушает снова за несколько секунд."""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

# ALTRON_APP_DIR — своя папка флага (вторая копия Альтрона на том же Mac не усыпляет первую)
FLAG = Path(os.environ.get("ALTRON_APP_DIR") or Path.home() / "Library/Application Support/Altron") / "mic_off"
ROOT = Path(__file__).resolve().parent.parent


def is_on() -> bool:
    return not FLAG.exists()


def set_on(on: bool) -> bool:
    if on:
        FLAG.unlink(missing_ok=True)
    else:
        FLAG.parent.mkdir(parents=True, exist_ok=True)
        FLAG.touch()
    return is_on()


def watch(on_change, every: float = 0.5) -> None:
    """Фоновый поток: состояние флага изменилось — вызвать on_change(новое_состояние)."""
    def loop() -> None:
        was = is_on()
        while True:
            time.sleep(every)
            now = is_on()
            if now != was:
                was = now
                on_change(now)
    threading.Thread(target=loop, daemon=True).start()


def become(script: str, wait: float = 120.0) -> None:
    """Заменить текущий процесс на core/<script> (тот же PID — запускатель ничего не заметит).
    audit #24: Альтрон занят делом (STATE busy) — сначала дождаться его конца (не дольше wait с), как при SIGTERM."""
    A = sys.modules.get("altron")
    if A is not None and getattr(A, "STATE", {}).get("busy"):
        try:
            A.log("mic_wait_busy", script=script)
        except Exception:  # noqa: BLE001
            pass
        t0 = time.time()
        while A.STATE.get("busy") and time.time() - t0 < wait:
            time.sleep(0.2)
    sys.stdout.flush()
    sys.stderr.flush()
    os.chdir(ROOT)
    os.execv(sys.executable, [sys.executable, "-u", str(ROOT / "core" / script)])

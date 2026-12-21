"""Тихий запуск тяжёлых программ (Blender): не мешать хозяину работать за Маком.

13.12.2026: фоновый рендер занимал видеокарту на 99% и экран лагал. Теперь:
- процесс идёт с фоновым приоритетом (taskpolicy -b + nice);
- пока хозяин за компьютером (мышь/клавиатура < IDLE_S назад) — процесс стоит на паузе
  (SIGSTOP) и продолжает, когда он отошёл; время паузы в timeout не считается.
Включается только при env ALTRON_QUIET=1 (ставит загрузчик yt_channel.py --daemon → всё, что он запускает, тихое).
Голос и ручные запуски идут как раньше. Срочный рендер из фона: env ALTRON_RENDER_NOW=1.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import tempfile
import time

IDLE_S = 120      # сколько секунд без мыши и клавиатуры считаем «отошёл»
POLL_S = 3


def user_busy() -> bool:
    """хозяин сейчас за компьютером? При любой ошибке — «нет» (не вешать рендер навсегда)."""
    try:
        o = subprocess.run(["ioreg", "-c", "IOHIDSystem", "-d", "4"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r'"HIDIdleTime" = (\d+)', o)
        return bool(m and int(m.group(1)) / 1e9 < IDLE_S)   # флаг «экран не гасить» не смотрим: 3uTools держит его часами
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


def run(cmd: list, timeout: float = 1800, env: dict | None = None, cwd: str | None = None, **_ignored) -> subprocess.CompletedProcess:
    """Как subprocess.run(capture_output=True, text=True), но тихо. timeout — чистое время работы, без пауз."""
    if os.environ.get("ALTRON_QUIET") != "1" or os.environ.get("ALTRON_RENDER_NOW") == "1":   # не фон (голос, ручной запуск) — как раньше
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
    pause = True
    cmd = [str(c) for c in cmd]
    if cmd[:3] != ["nice", "-n", "10"]:
        cmd = ["nice", "-n", "10"] + cmd
    full = ["/usr/sbin/taskpolicy", "-b"] + cmd
    with tempfile.TemporaryFile("w+", errors="replace") as fo, tempfile.TemporaryFile("w+", errors="replace") as fe:
        p = subprocess.Popen(full, stdout=fo, stderr=fe, env=env, cwd=cwd)   # taskpolicy и nice делают exec → pid = сама программа
        ran, stopped, last = 0.0, False, time.time()
        try:
            while p.poll() is None:
                busy = pause and user_busy()
                if busy != stopped:
                    try:
                        os.kill(p.pid, signal.SIGSTOP if busy else signal.SIGCONT)
                        stopped = busy
                    except ProcessLookupError:
                        break
                time.sleep(POLL_S)
                now = time.time()
                if not stopped:
                    ran += now - last
                last = now
                if ran > timeout:
                    raise subprocess.TimeoutExpired(full, timeout)
        except BaseException:
            try:
                os.kill(p.pid, signal.SIGCONT)
                p.kill()
            except ProcessLookupError:
                pass
            p.wait()
            raise
        fo.seek(0)
        fe.seek(0)
        return subprocess.CompletedProcess(full, p.returncode, fo.read(), fe.read())

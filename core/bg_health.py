"""Здоровье фоновых модулей (21.12 аудит #377, #368).

pid_alive(PID, "price_watch.py") — PID-файл указывает на живой процесс ИМЕННО этого скрипта
  (после перезагрузки номер может достаться чужому процессу — раньше демон тогда не запускался: «уже работает»).
idle() — какие фоновые модули давно ничего не делали (цены, конкуренты, поиск заказов): строки для сводки/сторожа.
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def pid_alive(pid_file: Path, marker: str) -> bool:
    try:
        pid = int(Path(pid_file).read_text().strip())
    except (OSError, ValueError):
        return False
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return False          # процесс чужого пользователя — точно не наш демон
    except OSError:
        return False
    try:
        cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return True           # не смогли проверить имя — считаем живым, как раньше
    return marker in cmd


def _last_mtime(folder: Path, pattern: str = "*.json") -> float:
    try:
        return max((p.stat().st_mtime for p in folder.glob(pattern) if not p.name.startswith("._")), default=0.0)
    except OSError:
        return 0.0


def _last_log(log: Path, rx: str) -> float:
    """Время последней строки журнала, подходящей под rx (формат «YYYY-MM-DD HH:MM:SS …»)."""
    try:
        with log.open("rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 200_000))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return 0.0
    for line in reversed(lines):
        m = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) (.*)", line)
        if m and re.search(rx, m.group(2)):
            try:
                return time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                return 0.0
    return 0.0


def _every(cfg: str, default: float) -> float:
    try:
        import yaml
        return float((yaml.safe_load((ROOT / "config" / cfg).read_text(encoding="utf-8")) or {}).get("every_hours") or default)
    except Exception:  # noqa: BLE001
        return default


def checks(root: Path | None = None) -> list[tuple[str, float, float]]:
    """(название, время последней работы, допустимый простой в часах)."""
    r = root or ROOT
    return [("слежение за ценами", _last_mtime(r / "memory" / "prices"), 2 * _every("price_watch.yaml", 6) + 1),
            ("слежение за конкурентами", _last_mtime(r / "memory" / "competitors"), 2 * _every("competitors.yaml", 24) + 2),
            ("поиск заказов фриланса", _last_log(r / "logs" / "freelance.log", r"^(search|hot):"), 36)]


def idle(now: float | None = None, root: Path | None = None) -> list[str]:
    now = now or time.time()
    res = []
    for name, last, limit in checks(root):
        if not last:
            continue          # модуль ещё ни разу не работал (или выключен) — не шумим
        h = (now - last) / 3600
        if h > limit:
            _p = __import__('ru_plural').pl
            res.append(f"{name} не работает {_p(round(h), 'час', 'часа', 'часов')}" if h < 48 else f"{name} не работает {_p(round(h / 24), 'день', 'дня', 'дней')}")
    return res


def line(now: float | None = None) -> str:
    """Одна строка для утренней сводки (или пусто)."""
    xs = idle(now)
    return ("Фоновые модули простаивают: " + "; ".join(xs) + ".") if xs else ""

"""Доктор Мака: что мешает Альтрону работать у нового человека. Советы — по-русски.

Запуск:  venv/bin/python tools/doctor.py          (полная проверка)
         venv/bin/python tools/doctor.py --quiet  (только проблемы)
Проверяет: Python и пакеты, разрешения macOS (Универсальный доступ, Запись экрана, Автоматизация),
микрофон, ключи (есть/нет — значения НЕ печатаются), сервер, слух (whisper), диск, Ollama.
Ничего не меняет. Код выхода 1 — только при блокирующей проблеме (нет пакетов, нет места, нет конфига).
"""
from __future__ import annotations

import ctypes
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "config"
DRY = os.environ.get("ALTRON_SELFTEST") == "1"
SETTINGS = "Системные настройки → Конфиденциальность и безопасность → "
WHO = "включите Альтрон (или Терминал, если запускаете из него), потом перезапустите Альтрон"

OK, WARN, FAIL = "✅", "⚠️", "❌"
rows: list[tuple[str, str, str, str]] = []   # (знак, что, состояние, совет)


def add(mark: str, what: str, state: str, tip: str = "") -> None:
    rows.append((mark, what, state, tip))


def _http(url: str, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 — только localhost
            return r.status < 500
    except Exception:  # noqa: BLE001
        return False


# ---------- система ----------
def check_system() -> None:
    mac = platform.mac_ver()[0]
    if not mac:
        add(FAIL, "macOS", "не Мак", "Альтрон рассчитан на macOS 14+")
        return
    major = int(mac.split(".")[0] or 0)
    add(OK if major >= 14 else WARN, "macOS", mac, "" if major >= 14 else "обновите macOS до 14 или новее")
    chip = platform.machine()
    add(OK if chip == "arm64" else WARN, "Процессор", chip,
        "" if chip == "arm64" else "на Intel слух (mlx-whisper) не работает — нужен Мак на M1 и новее")
    v = sys.version_info
    add(OK if v >= (3, 10) else FAIL, "Python", f"{v.major}.{v.minor}",
        "" if v >= (3, 10) else "нужен Python 3.10+: запустите install.sh заново")
    need = ["yaml", "httpx", "numpy"]
    miss = [m for m in need if importlib.util.find_spec(m) is None]
    add(FAIL if miss else OK, "Пакеты Python", "нет: " + ", ".join(miss) if miss else "на месте",
        "запустите install.sh заново (он поставит пакеты в venv)" if miss else "")


def check_config() -> None:
    cfg = CONF / "config.yaml"
    if not cfg.exists():
        add(FAIL, "Настройки", "нет config/config.yaml", "скопируйте config.example.yaml в config/config.yaml или запустите install.sh")
        return
    try:
        import yaml
        yaml.safe_load(cfg.read_text(encoding="utf-8"))
        add(OK, "Настройки", "config.yaml читается")
    except Exception as e:  # noqa: BLE001
        add(FAIL, "Настройки", f"config.yaml битый ({type(e).__name__})", "исправьте отступы в config/config.yaml")


# ---------- разрешения macOS ----------
def _lib(path: str):
    try:
        return ctypes.cdll.LoadLibrary(path)
    except OSError:
        return None


def check_permissions() -> None:
    ax = _lib("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    if ax is not None:
        ax.AXIsProcessTrusted.restype = ctypes.c_bool
        on = bool(ax.AXIsProcessTrusted())
        add(OK if on else WARN, "Универсальный доступ", "есть" if on else "нет",
            "" if on else SETTINGS + "Универсальный доступ → " + WHO + ". Без него не работают клики и горячие клавиши")
    cg = _lib("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    if cg is not None and hasattr(cg, "CGPreflightScreenCaptureAccess"):
        cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        on = bool(cg.CGPreflightScreenCaptureAccess())   # только проверка, окно не показывает
        add(OK if on else WARN, "Запись экрана", "есть" if on else "нет",
            "" if on else SETTINGS + "Запись экрана → " + WHO + ". Без него нет скриншотов и «что на экране»")
    if DRY:
        add(OK, "Автоматизация", "пропущено (тест)")
        return
    try:   # безобидный запрос к System Events; если доступа нет — macOS вернёт -1743
        r = subprocess.run(["osascript", "-e", 'tell application "System Events" to return 1'],
                           capture_output=True, text=True, timeout=6)
        bad = r.returncode != 0
        state = "нет" if "-1743" in r.stderr else ("есть" if not bad else "ошибка")
    except subprocess.TimeoutExpired:
        bad, state = True, "ждёт ответа в окне macOS"
    add(WARN if bad else OK, "Автоматизация", state,
        SETTINGS + "Автоматизация → у Альтрона (или Терминала) включите «System Events», «Музыка», «Календарь»"
        if bad else "")


# ---------- микрофон и слух ----------
def check_mic() -> None:
    try:
        import sounddevice as sd
        dev = sd.query_devices(kind="input")
        add(OK, "Микрофон", str(dev.get("name", "есть"))[:40])
    except ImportError:
        add(WARN, "Микрофон", "нет пакета sounddevice", "запустите install.sh заново")
        return
    except Exception:  # noqa: BLE001
        add(FAIL, "Микрофон", "не найден", "подключите микрофон или проверьте Настройки → Звук → Вход")
        return
    add(OK, "Доступ к микрофону", "macOS спросит при первом «Альтрон»",
        "если отказали: " + SETTINGS + "Микрофон → " + WHO)


def check_hearing() -> None:
    if importlib.util.find_spec("mlx_whisper") is None:
        add(WARN, "Слух (whisper)", "нет mlx_whisper", "запустите install.sh (нужен Мак на M1+); без слуха — только текст")
        return
    hub = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    models = [p.name for p in hub.glob("models--mlx-community--whisper*")] if hub.exists() else []
    add(OK if models else WARN, "Слух (whisper)", f"моделей: {len(models)}" if models else "модель не скачана",
        "" if models else "скачается при первом запуске (~500 МБ), нужен интернет")


# ---------- ключи ----------
KEYS = {"anthropic.key": ("Claude", "ANTHROPIC_API_KEY"), "groq.key": ("Groq", "GROQ_API_KEY"),
        "gemini.key": ("Gemini", "GEMINI_API_KEY"), "freellmapi.key": ("FreeLLMAPI", ""),
        "openai.key": ("OpenAI", "OPENAI_API_KEY"), "elevenlabs.key": ("ElevenLabs (голос)", "ELEVENLABS_API_KEY")}


def check_keys() -> None:
    have = []
    for fname, (name, env) in KEYS.items():
        f = CONF / fname
        on = (f.is_file() and f.stat().st_size > 8) or bool(env and os.environ.get(env))
        if on:
            have.append(name)
    add(OK if have else WARN, "Ключи ИИ", "есть: " + ", ".join(have) if have else "ни одного",
        "" if have else "без ключа работает только локальная модель (Ollama). Бесплатный ключ: groq.com → "
                        "вставьте в config/groq.key")


def check_ollama() -> None:
    if _http("http://127.0.0.1:11434/api/tags"):
        add(OK, "Ollama (локальный мозг)", "работает")
    elif shutil.which("ollama") or Path("/Applications/Ollama.app").exists():
        add(WARN, "Ollama (локальный мозг)", "установлена, но не запущена", "откройте приложение Ollama")
    else:
        add(WARN, "Ollama (локальный мозг)", "нет", "по желанию: ollama.com — работа без интернета и ключей")


# ---------- сервер и диск ----------
def check_server() -> None:
    port = int(os.environ.get("ALTRON_PORT", 7777))
    up = _http(f"http://127.0.0.1:{port}/", 1.5)
    add(OK if up else WARN, "Сервер Альтрона", f"порт {port}: " + ("отвечает" if up else "не отвечает"),
        "" if up else "запустите Альтрон (start.sh или приложение) — это нормально, если он сейчас выключен")


def check_disk() -> None:
    for name, p in (("Диск (дом)", Path.home()), ("Диск (Альтрон)", ROOT)):
        try:
            free = shutil.disk_usage(p).free / 1e9
        except OSError:
            continue
        mark = OK if free >= 5 else (WARN if free >= 1 else FAIL)
        add(mark, name, f"свободно {free:.0f} ГБ", "" if mark == OK else "освободите место (нужно 5+ ГБ для моделей)")


def check_apps() -> None:
    chrome = any((Path(b) / "Google Chrome.app").exists() for b in ("/Applications", str(Path.home() / "Applications")))
    add(OK, "Браузер", "Chrome" if chrome else "браузер по умолчанию (Chrome не нужен)")
    spot = Path("/Applications/Spotify.app").exists()
    add(OK, "Музыка", "Spotify или Музыка" if spot else "встроенная «Музыка»")


CHECKS = [check_system, check_config, check_permissions, check_mic, check_hearing,
          check_keys, check_ollama, check_server, check_disk, check_apps]


def run() -> int:
    rows.clear()
    for c in CHECKS:
        try:
            c()
        except Exception as e:  # noqa: BLE001 — доктор не падает сам
            add(WARN, c.__name__.replace("check_", ""), f"проверка сломалась: {type(e).__name__}")
    return 1 if any(r[0] == FAIL for r in rows) else 0


def report(quiet: bool = False) -> str:
    out = []
    for mark, what, state, tip in rows:
        if quiet and mark == OK:
            continue
        out.append(f"{mark} {what}: {state}" + (f"\n    → {tip}" if tip and mark != OK else ""))
    bad = sum(r[0] == FAIL for r in rows)
    warn = sum(r[0] == WARN for r in rows)
    out.append(f"\nИтог: {'всё в порядке' if not bad and not warn else f'блокирует: {bad}, советов: {warn}'}.")
    return "\n".join(out)


if __name__ == "__main__":
    code = run()
    print(report("--quiet" in sys.argv))
    sys.exit(code)

"""Сторож сети: Альтрон должен работать и без интернета.

Каждые 5 с проверяет связь (TCP к 1.1.1.1:443 / 8.8.8.8:53 за 1 с).
- Интернет пропал → флаг cache/offline.flag и сразу прогрев офлайн-мозга (Ollama) на всё время без сети,
  чтобы первый ответ не ждал загрузки модели. Если Ollama не отвечает — перезапуск.
- Интернет вернулся → флаг снят, модель снова выгружается через 10 мин (память нужна голосу).
Голос (voice_brain) и чат (server) смотрят is_offline() и сразу идут в офлайн-мозг, не теряя секунды на облако.
"""
from __future__ import annotations

import os
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
FLAG = ROOT / "cache" / "offline.flag"
OLLAMA = "http://127.0.0.1:11434"
AGENTS = ROOT.parent
_started = False


def online(timeout: float = 1.0) -> bool:
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53), ("api.groq.com", 443)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def is_offline() -> bool:
    """Свежий флаг (сторож обновляет его каждые 5 с)."""
    try:
        return time.time() - FLAG.stat().st_mtime < 30
    except OSError:
        return False


def _model() -> str:
    try:
        import yaml
        cfg = yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))
        return cfg["brain"]["model"]
    except Exception:  # noqa: BLE001
        return "qwen3:8b"


def ollama_ok(timeout: float = 25) -> bool:
    """Жив ли офлайн-мозг. Если модель уже в памяти (/api/ps) — жив, даже если сейчас занят ответом:
    генерировать проверочный ответ поверх чужого нельзя — он встанет в очередь и «зависнет»."""
    try:
        ps = httpx.get(f"{OLLAMA}/api/ps", timeout=5).json().get("models", [])
        if any(m.get("name", "").startswith(_model().split(":")[0]) for m in ps):
            httpx.post(f"{OLLAMA}/api/generate", timeout=5, json={"model": _model(), "keep_alive": "60m"})
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        r = httpx.post(f"{OLLAMA}/api/generate", timeout=timeout,
                       json={"model": _model(), "prompt": "ok", "stream": False, "think": False,
                             "keep_alive": "60m", "options": {"num_predict": 1}})
        return r.status_code == 200
    except Exception:  # noqa: BLE001
        return False


def restart_ollama() -> None:
    subprocess.run(["pkill", "-f", "ollama serve"], check=False)
    subprocess.run(["pkill", "-f", "ollama runner|llama-server"], check=False)
    time.sleep(1)
    env = {**os.environ, "OLLAMA_MODELS": str(AGENTS / "ollama" / "models"),
           "OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_KEEP_ALIVE": "10m"}
    import shutil
    exe = AGENTS / "ollama" / "bin" / "ollama"   # у хозяина — на диске; у остальных — из PATH или Ollama.app
    exe = str(exe) if exe.exists() else (shutil.which("ollama") or "/Applications/Ollama.app/Contents/Resources/ollama")
    if not Path(exe).exists():
        return
    if not (AGENTS / "ollama" / "models").exists():
        env.pop("OLLAMA_MODELS", None)
    log = open(ROOT / "logs" / "ollama-serve.log", "a")  # noqa: SIM115
    subprocess.Popen([exe, "serve"], env=env, stdout=log, stderr=log,
                     start_new_session=True)
    for _ in range(20):
        time.sleep(1)
        try:
            httpx.get(f"{OLLAMA}/api/version", timeout=2)
            return
        except Exception:  # noqa: BLE001
            continue


def prime(log=print) -> None:
    """Прогреть не только модель, но и её кэш системного промпта Альтрона: тогда первый вопрос без сети
    отвечается за 3–5 с, а не 30 (модель не пересчитывает ~3 тыс. токенов характера и памяти)."""
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import altron as A
        msgs = A.build_messages("привет", history=[])
        msgs = [{**m, "content": m["content"][:700] + "\n…"}
                if m["role"] == "system" and m["content"].startswith("Из твоей памяти") and len(m["content"]) > 700
                else m for m in msgs]
        t = time.time()
        httpx.post(f"{OLLAMA}/api/chat", timeout=180,
                   json={"model": _model(), "messages": msgs, "stream": False, "think": False,
                         "keep_alive": "60m", "options": {"num_predict": 1}})
        log(f"netwatch: кэш промпта прогрет за {time.time() - t:.0f} с")
    except Exception as e:  # noqa: BLE001
        log(f"netwatch: прогрев промпта не удался: {e}")


def warm(log=print) -> bool:
    """Офлайн-мозг в память; если завис — перезапустить и загрузить ещё раз. Потом прогреть кэш промпта."""
    ok = ollama_ok()
    if not ok:
        try:   # сервер отвечает — значит модель просто грузится долго, не убиваем
            httpx.get(f"{OLLAMA}/api/version", timeout=3)
            ok = ollama_ok(timeout=90)
        except Exception:  # noqa: BLE001
            log("netwatch: Ollama не отвечает — перезапуск")
            restart_ollama()
            ok = ollama_ok(timeout=60)
    if ok:
        prime(log)
    return ok


BEAT = ROOT / "cache" / "netwatch.beat"


def running_elsewhere() -> bool:
    """Сторож уже работает в другом процессе (пульс свежее 15 с)."""
    try:
        return time.time() - BEAT.stat().st_mtime < 15
    except OSError:
        return False


def _loop(log) -> None:
    was_online, last_health = True, 0.0
    FLAG.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            BEAT.write_text(str(time.time()))
        except OSError:
            pass
        # одна неудача с таймаутом 1 с — ещё не «нет интернета» (30.11 23:2x: 21 ложное «пропал» за час)
        up = online() or online(timeout=2.5)
        if not up:
            FLAG.write_text(str(time.time()))           # свежий флаг = нет сети
            if was_online:
                log("netwatch: интернет пропал — офлайн-режим, грею офлайн-мозг")
                threading.Thread(target=warm, args=(log,), daemon=True).start()
                last_health = time.time()
            elif time.time() - last_health > 300:       # без сети раз в 5 мин держим модель живой
                last_health = time.time()
                threading.Thread(target=warm, args=(log,), daemon=True).start()
        elif not was_online:
            FLAG.unlink(missing_ok=True)
            log("netwatch: интернет вернулся — облачный мозг снова первым")
            try:   # вернуть обычную выгрузку через 10 мин
                httpx.post(f"{OLLAMA}/api/generate", timeout=5, json={"model": _model(), "keep_alive": "10m"})
            except Exception:  # noqa: BLE001
                pass
        was_online = up
        time.sleep(5)


def start(log=print) -> None:
    """Запустить сторожа один раз на процесс."""
    global _started
    if _started or running_elsewhere():
        return
    _started = True
    if not online():
        FLAG.write_text(str(time.time()))
    threading.Thread(target=_loop, args=(log,), daemon=True, name="netwatch").start()


if __name__ == "__main__":
    print("онлайн" if online() else "офлайн", "| Ollama:", "ок" if ollama_ok() else "нет ответа")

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
    """Свежий флаг (сторож обновляет его каждые 5 с) или быстрый сторож этого процесса (21.12 opt: ≤1 с, TLS)."""
    try:
        if time.time() - FLAG.stat().st_mtime < 30:
            return True
    except OSError:
        pass
    return egress_down()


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


# ---------- быстрый сторож _egress (21.12 opt, hub: «нет сети» — за ≤1 с, без ожидания таймаутов облака) ----------
# Главный сторож (_loop) проверяет раз в 5 с с повтором 2,5 с — отказ сети он видит через 5–15 с, и всё это время голос
# ждал таймауты Claude/Groq (журнал 21.12 00:35: «нет первого слова за 6,5 с», ответ через 16,7 с). Этот сторож живёт в
# процессе голоса: каждые 0,2 с параллельно TCP к трём адресам по IP (без DNS — он сам виснет без сети) за 0,4 с
# (обычное соединение ~0,1 с).
# Две неудачи подряд (≤1 с, вторая проба сразу за первой) — «сети нет»; одна удача — сеть вернулась (облако снова первым, без перезапуска).
EGRESS: dict = {"run": False, "up": True, "fails": 0, "changed": 0.0, "checked": 0.0}
EGRESS_HOSTS = (("1.1.1.1", 443), ("8.8.8.8", 443), ("9.9.9.9", 443))
_KICK = threading.Event()   # «проверь сейчас» — голос начал отвечать после тишины (сторож тогда спит до 2 с)


def _egress_probe(timeout: float = 0.4, all_hosts: bool = True) -> bool:
    """all_hosts=False — одно соединение к очередному адресу (сеть есть, бережём чужие серверы);
    True — ко всем трём параллельно (подтвердить отказ)."""
    import concurrent.futures as cf

    def one(hp) -> bool:
        try:
            with socket.create_connection(hp, timeout=timeout):
                return True
        except socket.timeout:
            EGRESS["slow"] = True      # 21.12 opt: таймаут — канал медленный/забит (загрузка), а не «сети нет»
            return False
        except OSError:
            return False
    EGRESS["slow"] = False
    if not all_hosts:
        EGRESS["rr"] = (EGRESS.get("rr", 0) + 1) % len(EGRESS_HOSTS)
        return one(EGRESS_HOSTS[EGRESS["rr"]])
    with cf.ThreadPoolExecutor(max_workers=len(EGRESS_HOSTS)) as ex:
        futs = [ex.submit(one, hp) for hp in EGRESS_HOSTS]
        for f in cf.as_completed(futs, timeout=timeout + 0.3):
            try:
                if f.result():
                    return True
            except Exception:  # noqa: BLE001
                pass
    return False


def _egress_tick(log=None) -> None:
    try:   # сеть есть и неудач не было — одно соединение; иначе — три адреса параллельно
        # 21.12 opt (hub, «Бисмарк»): при загрузке 4,9 ГБ по точке доступа соединение за 0,4 с не успевало — сторож
        # объявлял «сети нет» и через секунду «вернулась» (10:29, 6 раз за минуту). Повторная проба ждёт дольше (1,5 с).
        ok = _egress_probe(timeout=0.4 if EGRESS["fails"] == 0 else 1.5,
                           all_hosts=not (EGRESS["up"] and EGRESS["fails"] == 0))
    except Exception:  # noqa: BLE001
        ok = False
    EGRESS["checked"] = time.time()
    if ok:
        if not EGRESS["up"] and log:
            log("egress: сеть вернулась — облако снова первым")
        if not EGRESS["up"]:
            EGRESS["changed"] = time.time()
        EGRESS.update(up=True, fails=0)
        return
    EGRESS["fails"] += 1
    # отказ соединения (нет маршрута/адаптера) — 2 неудачи подряд, как было (≤1 с); только таймауты (забитый канал) — 3
    if EGRESS["up"] and EGRESS["fails"] >= (3 if EGRESS.get("slow") else 2):
        EGRESS.update(up=False, changed=time.time())
        if log:
            log("egress: сети нет — офлайн сразу, без ожидания облака")


def start_egress(log=None, every: float = 0.2) -> None:
    """Запустить быстрый сторож в этом процессе (один раз). В самопроверке и при ALTRON_NO_EGRESS (набор аудита
    глушит сеть) — не стартует и офлайн не включает: состояние там только явной подменой EGRESS в тесте."""
    if EGRESS["run"] or os.environ.get("ALTRON_SELFTEST") or os.environ.get("ALTRON_NO_EGRESS"):
        return
    EGRESS["run"], EGRESS["log"] = True, log

    def loop() -> None:
        while EGRESS["run"]:
            t0 = time.time()
            _egress_tick(log)
            if tls_bad() and EGRESS["up"]:
                tls_kick(log)   # TLS висело — проверяем раз в ~2 с, вернулось — облако снова первым
            # первая неудача — сразу повтор, без паузы: «сети нет» за ≤1 с (пауза 0,2 + две пробы по 0,4 с)
            if EGRESS["up"] and EGRESS["fails"] in (1, 2):
                continue
            try:   # часто — пока идёт разговор (слух трогает cache/live.flag), в тишине — раз в 2 с
                talk = time.time() - (ROOT / "cache" / "live.flag").stat().st_mtime < 120
            except OSError:
                talk = False
            _KICK.wait(max(0.05, (every if talk or not EGRESS["up"] else 2.0) - (time.time() - t0)))
            _KICK.clear()
    threading.Thread(target=loop, daemon=True, name="egress").start()


# ---- TLS-проба (hub, ночь 21.12 00:35: TCP открывался, а TLS/чтение висели — TCP-сторож этого не видит) ----
# Лёгкий HEAD на api.anthropic.com без ключа, таймаут 1,5 с; любой HTTP-ответ = связь есть. Не постоянно: только после
# сбоя голосового запроса или когда первого слова нет 2 с (tls_kick). Не прошла — «сети нет» до следующей удачной пробы
# (её делает быстрый сторож раз в ~2 с), но не дольше 60 с без подтверждения.
TLS: dict = {"bad_until": 0.0, "last": 0.0, "busy": False}


def _tls_probe(timeout: float = 1.5) -> bool:
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=min(1.0, timeout))) as c:
            c.head("https://api.anthropic.com/")
        return True
    except Exception:  # noqa: BLE001
        return False


def _tls_run(log=None) -> None:
    try:
        ok = _tls_probe()
        TLS["last"] = time.time()
        if ok:
            if TLS["bad_until"] and log:
                log("egress: TLS снова отвечает — облако первым")
            TLS["bad_until"] = 0.0
        else:
            if not TLS["bad_until"] and log:
                log("egress: TCP есть, а TLS к облаку висит — офлайн сразу")
            TLS["bad_until"] = time.time() + 60
    finally:
        TLS["busy"] = False


def tls_kick(log=None) -> None:
    """Проверить TLS в фоне (не чаще раза в 2 с; в самопроверке и при ALTRON_NO_EGRESS — ничего)."""
    if os.environ.get("ALTRON_SELFTEST") or os.environ.get("ALTRON_NO_EGRESS"):
        return
    if TLS["busy"] or time.time() - TLS["last"] < 2:
        return
    TLS["busy"] = True
    threading.Thread(target=_tls_run, args=(log or EGRESS.get("log"),), daemon=True, name="tls-probe").start()


def tls_bad() -> bool:
    return TLS["bad_until"] > time.time()


def egress_kick() -> None:
    """Разбудить сторож немедленной проверкой, если последняя была дольше 0,5 с назад (не ждёт результата)."""
    if EGRESS["run"] and time.time() - EGRESS["checked"] > 0.5:
        _KICK.set()


def egress_down() -> bool:
    """True — быстрый сторож запущен, свеж (≤4 с: в тишине он проверяет раз в 2 с) и видит, что сети нет."""
    return bool(EGRESS["run"] and not EGRESS["up"] and time.time() - EGRESS["checked"] < 4) or tls_bad()


if __name__ == "__main__":
    print("онлайн" if online() else "офлайн", "| Ollama:", "ок" if ollama_ok() else "нет ответа")

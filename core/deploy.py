"""Доступ снаружи, работа 24/7, установка и обновления (02.12.2026, по OpenClaw gateway/tunnels, moltis deploy).

    tunnel(port)          → публичная ссылка на localhost:<port> через cloudflared (если стоит) или ssh localhost.run (без ключей);
                            только после «да» (risk high: локальный сайт станет виден всем). «закрой туннель».
    keep_awake(on)        → caffeinate: Мак не засыпает, пока Альтрон работает (24/7 на своём Маке)
    autostart_status()    → есть ли автозапуск при входе (LaunchAgents) и сторож демонов
    updates()             → устаревшие Python-пакеты (только список, ничего не ставит)
    command(text, state)  → «открой доступ к localhost 8100», «закрой туннель», «не засыпай», «можно спать»,
                            «работаешь 24/7?», «проверь обновления», «как установить альтрона»
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
_procs: dict[str, subprocess.Popen] = {}
_lock = threading.RLock()
URL = re.compile(r"https://[\w.-]+\.(trycloudflare\.com|lhr\.life|localhost\.run)\S*")


def _cloudflared() -> str | None:
    for p in (shutil.which("cloudflared"), "/opt/homebrew/bin/cloudflared", str(HOME / ".local/bin/cloudflared")):
        if p and Path(p).exists():
            return p
    return None


def tunnel_cmd(port: int) -> list[str]:
    cf = _cloudflared()
    if cf:
        return [cf, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
    return ["/usr/bin/ssh", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30",
            "-o", "ExitOnForwardFailure=yes", "-R", f"80:127.0.0.1:{port}", "nokey@localhost.run"]


def tunnel(port: int, wait: float = 20) -> str:
    if os.environ.get("ALTRON_SELFTEST"):
        return "тест: туннель не запускаю"
    with _lock:
        old = _procs.get("tunnel")
        if old and old.poll() is None:
            old.terminate()
        p = subprocess.Popen(tunnel_cmd(port), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             text=True, start_new_session=True)
        _procs["tunnel"] = p
    end, seen = time.time() + wait, ""
    import select
    while time.time() < end and p.poll() is None:
        r, _, _ = select.select([p.stdout], [], [], 1)
        if r:
            line = p.stdout.readline()
            seen += line
            m = URL.search(line)
            if m:
                try:
                    import altron as A
                    A.log("tunnel_open", port=port, url=m.group(0))
                except Exception:  # noqa: BLE001
                    pass
                return (f"Готово: localhost:{port} доступен по ссылке {m.group(0)} . Видно всем, у кого ссылка. "
                        "Скажите «закрой туннель», когда не нужно.")
    with _lock:   # hunt-e HE4: не поднялся — гасим процесс, иначе он может открыть сайт всем без ссылки у хозяина
        if p.poll() is None:
            p.terminate()
        if _procs.get("tunnel") is p:
            _procs.pop("tunnel", None)
    return "Туннель не поднялся: " + (seen.strip()[-200:] or "нет ответа") + ". Проверьте интернет."


def close_tunnel() -> str:
    with _lock:
        p = _procs.pop("tunnel", None)
    if p and p.poll() is None:
        p.terminate()
        return "Туннель закрыт, снаружи сайт больше не виден."
    return "Открытых туннелей нет."


def keep_awake(on: bool) -> str:
    with _lock:
        p = _procs.pop("caffeinate", None)
        if p and p.poll() is None:
            p.terminate()
        if not on:
            return "Хорошо, Мак может засыпать как обычно."
        if os.environ.get("ALTRON_SELFTEST"):
            return "тест"
        _procs["caffeinate"] = subprocess.Popen(["/usr/bin/caffeinate", "-dimsu", "-w", str(os.getpid())],
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return "Мак не будет засыпать, пока работаю (крышку лучше не закрывать без зарядки)."


def autostart_status() -> str:
    la = HOME / "Library" / "LaunchAgents"
    mine = sorted(p.name for p in la.glob("*altron*.plist")) if la.is_dir() else []
    rows = [("автозапуск при входе в Мак", bool(mine), ", ".join(mine) or "нет файла в ~/Library/LaunchAgents")]
    try:
        import supervisor
        rows.append(("сторож демонов (поднимает упавших)", supervisor.alive(), ""))
    except Exception as e:  # noqa: BLE001
        rows.append(("сторож демонов", False, str(e)[:60]))
    awake = "caffeinate" in _procs and _procs["caffeinate"].poll() is None
    rows.append(("Мак не засыпает", awake, "скажите «не засыпай»" if not awake else ""))
    return "Работа 24/7:\n" + "\n".join(f"{'✅' if ok else '❌'} {n}{(' — ' + h) if h else ''}" for n, ok, h in rows)


def updates() -> str:
    if os.environ.get("ALTRON_SELFTEST"):
        return "тест"
    try:
        out = subprocess.run([str(ROOT / "venv" / "bin" / "python"), "-m", "pip", "list", "--outdated", "--format", "json"],
                             capture_output=True, text=True, timeout=90).stdout
        rows = json.loads(out or "[]")
    except Exception as e:  # noqa: BLE001
        return f"Не смог проверить обновления: {str(e)[:80]}"
    if not rows:
        return "Все Python-пакеты Альтрона свежие."
    names = ", ".join(f"{r['name']} {r['version']}→{r['latest_version']}" for r in rows[:12])
    return (f"Можно обновить {__import__('ru_plural').pl(len(rows), 'пакет', 'пакета', 'пакетов')}: {names}{'…' if len(rows) > 12 else ''}. "
            "Сам не ставлю: обновление может что-то сломать. Скажите в терминале-агенте «обнови пакет X», если нужно.")


INSTALL = ("Установка Альтрона на новый Мак одной командой: `bash " + str(OWN.ROOT / "install.sh") + "` — "
           "создаст venv, поставит пакеты из requirements, проверит Ollama и подскажет, какие ключи положить в config/.")


# ---------- круг 3: 468 хостинг, 530 обновление пакетов, 898/953 мастер установки ----------
BAKPIP = ROOT / "cache" / "bak-pip"
ZIPDIR = HOME / "Documents" / "Altron"
PKG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,60}$")


def _py() -> str:
    return str(ROOT / "venv" / "bin" / "python")


def site_dir() -> Path | None:
    try:
        d = json.loads((ROOT / "cache" / "webdev.json").read_text(encoding="utf-8")).get("_last", {}).get("dir")
        if d and (Path(d) / "index.html").exists():
            return Path(d)
    except (OSError, ValueError):
        pass
    cands = sorted((p.parent for p in (HOME / "Altron-code").glob("*/index.html")), key=lambda p: (p / "index.html").stat().st_mtime, reverse=True)
    return cands[0] if cands else None


def static_export(folder: Path | None = None) -> Path | None:
    """Готовый к выкладке zip сайта (index.html в корне)."""
    import zipfile
    folder = folder or site_dir()
    if not folder:
        return None
    ZIPDIR.mkdir(parents=True, exist_ok=True)
    dest = ZIPDIR / f"site-{folder.name}.zip"
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for f in folder.rglob("*"):
            if f.is_file() and not f.name.startswith(".") and f.stat().st_size < 20_000_000:
                z.write(f, f.relative_to(folder).as_posix())
    return dest


HOST_HELP = {
    "netlify": "Положите токен в config/netlify.key (app.netlify.com → User settings → Applications → Personal access tokens). Дальше «выложи сайт на netlify».",
    "vercel": "Положите токен в config/vercel.key (vercel.com → Settings → Tokens). Выкладка Vercel идёт через их CLI: после ключа скажите «выложи сайт на vercel» — дам команду, "
              "а пока проще Netlify.",
    "github": "Для GitHub Pages: создайте репозиторий <имя>.github.io, положите токен в config/github.key (Settings → Developer settings → Tokens, право repo). "
              "Архив сайта я собрал командой «собери сайт в архив»; залейте его в репозиторий и включите Pages в Settings.",
}


def _netlify_now(zp: Path) -> str:
    import httpx
    tok = (ROOT / "config" / "netlify.key").read_text().strip()
    r = httpx.post("https://api.netlify.com/api/v1/sites", content=zp.read_bytes(), timeout=120,
                   headers={"Content-Type": "application/zip", "Authorization": f"Bearer {tok}"})
    if r.status_code >= 400:
        return f"Netlify ответил {r.status_code}: {r.text[:100]}"
    url = r.json().get("ssl_url") or r.json().get("url", "")
    try:
        import altron as A
        A.log("site_published", host="netlify", url=url)
    except Exception:  # noqa: BLE001
        pass
    return f"Сайт выложен навсегда: {url} (виден всем в интернете)."


def publish_static(host: str, state: dict) -> str:
    host = {"github pages": "github", "гитхаб": "github"}.get(host, host)
    if host not in HOST_HELP:
        return "Умею: netlify, vercel, github pages."
    zp = static_export()
    if not zp:
        return "Не нашёл готового сайта. Сначала скажите «сделай сайт …»."
    if not (ROOT / "config" / f"{host}.key").exists():
        return f"Сайт упакован: {zp}. " + HOST_HELP[host]
    if host != "netlify":
        return f"Ключ {host} есть, архив: {zp}. " + HOST_HELP[host]
    import guard
    return guard.ask(state, f"выложить сайт {zp.name} на Netlify (публичный адрес навсегда)", lambda: _netlify_now(zp),
                     key=f"publish:{zp.name}", risk="high")


def _freeze() -> str:
    return subprocess.run([_py(), "-m", "pip", "freeze"], capture_output=True, text=True, timeout=90).stdout


def update_packages(names: list[str]) -> str:
    names = [n for n in names if PKG.match(n)]
    if not names:
        return "Не понял названия пакетов."
    BAKPIP.mkdir(parents=True, exist_ok=True)
    bak = BAKPIP / f"requirements-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    bak.write_text(_freeze(), encoding="utf-8")
    r = subprocess.run([_py(), "-m", "pip", "install", "-U", *names], capture_output=True, text=True, timeout=900)
    if r.returncode:
        return f"Обновление не вышло: {(r.stderr or r.stdout)[-150:]}. Ничего не сломано, копия списка: {bak}."
    return f"Обновил: {', '.join(names)}. Если что-то сломалось, скажите «откати пакеты» (вернёт версии из {bak.name})."


def rollback_packages() -> str:
    baks = sorted(BAKPIP.glob("requirements-*.txt")) if BAKPIP.exists() else []
    if not baks:
        return "Копий списка пакетов нет, откатывать нечего."
    r = subprocess.run([_py(), "-m", "pip", "install", "-r", str(baks[-1])], capture_output=True, text=True, timeout=1200)
    return "Вернул прежние версии пакетов." if not r.returncode else f"Откат не вышел: {(r.stderr or r.stdout)[-150:]}"


ONE_LINE = ("Установка одной командой (когда проект будет на GitHub, адрес подставьте свой): "
            "`curl -fsSL https://raw.githubusercontent.com/<логин>/<репозиторий>/main/install.sh | bash`. "
            "Сейчас скрипт лежит локально: `bash " + str(OWN.ROOT / "install.sh") + "`. Я ничего не публикую сам.")


def _wiz_steps() -> list[tuple[str, bool, str]]:
    py = ROOT / "venv" / "bin" / "python"
    keys = [k for k in ("groq", "openai", "gemini", "elevenlabs") if (ROOT / "config" / f"{k}.key").exists()]
    try:
        import model_router
        ol = bool(model_router.local_models())
    except Exception:  # noqa: BLE001
        ol = False
    la = HOME / "Library" / "LaunchAgents"
    return [("Python-окружение (venv)", py.exists(), "bash install.sh создаст venv и поставит пакеты"),
            ("список пакетов requirements.txt", (ROOT / "requirements.txt").exists(), "нужен файл requirements.txt"),
            ("Ollama и локальная модель", ol, "поставьте Ollama (ollama.com) и скажите «какие локальные модели»"),
            ("ключи облачных мозгов", bool(keys), "положите хотя бы config/groq.key или config/gemini.key; найдено: " + (", ".join(keys) or "нет")),
            ("автозапуск при входе", bool(list(la.glob("*altron*.plist"))) if la.is_dir() else False, "скажите «работаешь 24/7» для подсказки")]


def wizard(state: dict, step: int = 0) -> str:
    steps = _wiz_steps()
    if step >= len(steps):
        state.pop("deploy_wiz", None)
        bad = [n for n, ok, _ in steps if not ok]
        return "Мастер закончен. " + ("Всё готово." if not bad else "Осталось: " + ", ".join(bad) + ".") + " " + ONE_LINE
    state["deploy_wiz"] = {"step": step, "t": time.time()}
    n, ok, hint = steps[step]
    return f"Шаг {step + 1} из {len(steps)}: {n} — {'готово' if ok else 'нет. ' + hint}. Скажите «дальше»."


def command_r3(t: str, state: dict) -> str | None:
    if m := re.match(r"^(?:выложи|опубликуй|залей)\s+сайт\s+(?:на|в)\s+(netlify|нетлифай|vercel|вер[сc]ел|github pages|гитхаб)\w*$", t):
        h = {"нетлифай": "netlify", "версел": "vercel", "версел": "vercel"}.get(m.group(1), m.group(1))
        return publish_static(h, state)
    if re.match(r"^(?:собери|упакуй)\s+сайт\s+в\s+архив$", t):
        z = static_export()
        return f"Архив сайта: {z}. Его можно загрузить на любой хостинг." if z else "Не нашёл готового сайта."
    if m := re.match(r"^обнови\s+пакет\w*\s+([\w.\-, и]+)$", t):
        names = [x for x in re.split(r"[,\s]+|\sи\s", m.group(1)) if x and x != "и"]
        import guard
        return guard.ask(state, f"обновить пакеты {', '.join(names[:6])} (копия списка версий сохранится, откат одной фразой)",
                         lambda: update_packages(names), key="pipup:" + ",".join(names), risk="high")
    if re.match(r"^откати\s+пакеты$", t):
        import guard
        return guard.ask(state, "вернуть версии пакетов из последней копии", rollback_packages, key="piprb", risk="high")
    if re.match(r"^(?:мастер установки|запусти мастер установки|как начать с нуля)$", t):
        return wizard(state, 0)
    if state.get("deploy_wiz") and re.match(r"^(дальше|далее|следующий шаг)$", t):
        w = state["deploy_wiz"]
        if time.time() - w.get("t", 0) > 1800:
            state.pop("deploy_wiz", None)
            return None
        return wizard(state, w["step"] + 1)
    if re.match(r"^(?:установка одной командой|установить с github|запуск с github|как поставить с github)$", t):
        return ONE_LINE
    return None


def command(text: str, state: dict | None = None) -> str | None:
    t = (text or "").strip().lower().strip(" .!?")
    r3 = command_r3(t, state if state is not None else {})
    if r3:
        return r3
    m = re.match(r"^(открой|дай|сделай) (доступ|ссылку|туннель)( снаружи| из интернета)? (к|на|для) (localhost|локалхост|сайт\w*|порт\w*)"
                 r"[\s:]*(?:(?:на\s+)?порт\w*\s*)?(\d{2,5})$", t)   # hunt-e HE5: порт сразу, а не любое число дальше
    if m:
        port = int(m.group(6))
        import guard
        st = state if state is not None else {}
        return guard.ask(st, f"открыть localhost:{port} для всего интернета по временной ссылке", lambda: tunnel(port),
                         key=f"tunnel:{port}", risk="high")
    if re.match(r"^(закрой|останови|убери) (туннель|доступ снаружи|ссылку наружу)$", t):
        return close_tunnel()
    if re.match(r"^(не засыпай|не спи|работай без сна|держи мак включ\w*)$", t):
        return keep_awake(True)
    if re.match(r"^(можно спать|можешь засыпать|разреши сон)$", t):
        return keep_awake(False)
    if re.match(r"^(работаешь 24/7|ты работаешь круглосуточно|автозапуск|статус автозапуска)\??$", t):
        return autostart_status()
    if re.match(r"^(проверь обновления|есть обновления|что обновить)$", t):
        return updates()
    if re.match(r"^(как установить альтрона|установка альтрона|как поставить тебя на другой мак)$", t):
        return INSTALL
    return None


def selftest() -> bool:
    c = tunnel_cmd(8100)
    ok = ("8100" in " ".join(c)) and command("как дела") is None and "install.sh" in command("как установить альтрона")
    st: dict = {}
    q = command("открой доступ к localhost 8100", st)
    ok = ok and bool(q) and "pending" in st
    st.pop("pending", None)
    s2: dict = {}
    ok = ok and "Шаг 1 из" in (command("мастер установки", s2) or "") and "deploy_wiz" in s2 and command("дальше", s2).startswith("Шаг 2")
    ok = ok and command("дальше", {}) is None and "install.sh" in (command("установка одной командой", {}) or "")
    import tempfile
    d0 = Path(tempfile.mkdtemp())
    (d0 / "index.html").write_text("<h1>x</h1>")
    global ZIPDIR
    zd, ZIPDIR = ZIPDIR, d0 / "z"
    ok = ok and static_export(d0) is not None and (d0 / "z" / f"site-{d0.name}.zip").exists()
    ZIPDIR = zd
    ok = ok and "pending" in (lambda d: (command("обнови пакеты requests", d), d)[1])({})
    ok = ok and URL.search("tunneled https://ab12.lhr.life ok") is not None and close_tunnel().startswith("Открытых")
    return bool(ok)

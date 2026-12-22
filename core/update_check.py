"""Обновления Альтрона с GitHub (Nzxt20/altron): проверка, уведомление, установка только после «да».

Проверка: при запуске и раз в 12 ч — GET releases/latest без токена, таймаут 5 с, ETag (304 не тратит лимит).
Нет сети — молча пропускаем. Наружу уходит только этот запрос: без данных о пользователе, без счётчиков.
Новее, чем VERSION → уведомление macOS (одно на версию), бейдж в мини-чате, один раз голосом «установить?».
Установка: git pull (если папка — клон) или архив релиза → пакеты → selftest --fast → перезапуск;
любая ошибка — откат на прежний код. Выключатель: config.yaml → update_check: false (кнопка в настройках).
Исходная копия разработчика (есть tools/export_public.py) сама себя не обновляет.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import subprocess
import tarfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "Nzxt20/altron"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
STATE_F = ROOT / "cache" / "update_state.json"
CFG = ROOT / "config" / "config.yaml"
WORK = ROOT / "cache" / "update"
EVERY = 12 * 3600
ASK_TTL = 600            # «установить?» ждёт ответа 10 минут
KEEP = {"config", "keys", "memory", "cache", "logs", "inbox", "reports", "tasks", "exams", "venv", "voice",
        ".git", "Altron.app", ".altron.env", "videos", "shorts"}   # личное и окружение — не трогаем никогда
_LOCK = threading.Lock()
_RUN = {"installing": False}
ALLOW_LOCAL_ORIGIN = False   # только для тестов: origin — локальная папка
LOCK_F = ROOT / "cache" / "update.lock"   # ревью Codex #14: одна установка на все процессы (голос + сервер)
OWNED = ("checked", "etag", "latest", "notified")   # поля, которые пишет check(); остальное не трогает


# ---------- версии и состояние ----------
def _vt(s: str) -> tuple:
    n = [int(x) for x in re.findall(r"\d+", (s or "").lstrip("vV"))[:3]]
    return tuple(n + [0] * (3 - len(n)))


def current() -> str:
    try:
        return (ROOT / "VERSION").read_text(encoding="utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0"


def short(v: str) -> str:
    a, b, c = _vt(v)
    return f"{a}.{b}" if c == 0 else f"{a}.{b}.{c}"


def _load() -> dict:
    try:
        return json.loads(STATE_F.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save(st: dict) -> None:
    STATE_F.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_F.with_name(f".{STATE_F.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE_F)


def enabled() -> bool:
    try:
        m = re.search(r"^update_check:\s*(\w+)", CFG.read_text(encoding="utf-8"), re.M)
        return not (m and m.group(1).lower() in ("false", "no", "off", "0"))
    except OSError:
        return True


def set_enabled(on: bool) -> bool:
    try:
        txt = CFG.read_text(encoding="utf-8") if CFG.exists() else ""
        line = f"update_check: {'true' if on else 'false'}   # проверять обновления на GitHub раз в 12 ч"
        txt = re.sub(r"^update_check:.*$", line, txt, flags=re.M) if re.search(r"^update_check:", txt, re.M) \
            else txt.rstrip("\n") + "\n" + line + "\n"
        CFG.parent.mkdir(parents=True, exist_ok=True)
        CFG.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return enabled()


def dev_copy() -> bool:
    return (ROOT / "tools" / "export_public.py").exists()


def first_lines(notes: str, n: int = 2) -> str:
    out = []
    for ln in (notes or "").splitlines():
        ln = re.sub(r"^[#>\-*\s]+|\*\*|`", "", ln).strip()
        ln = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", ln)
        if ln and not re.match(r"(?i)^(what'?s new|что нового|changelog)\b", ln):
            out.append(ln)
        if len(out) >= n:
            break
    s = " ".join(out)
    return s if len(s) <= 160 else s[:157].rsplit(" ", 1)[0] + "…"


def available(st: dict | None = None) -> dict | None:
    st = st if st is not None else _load()
    lt = st.get("latest") or {}
    return lt if lt.get("version") and _vt(lt["version"]) > _vt(current()) else None


def status() -> dict:
    st = _load(); a = available(st)
    return {"enabled": enabled(), "current": current(), "latest": (st.get("latest") or {}).get("version"),
            "available": bool(a), "short": short(a["version"]) if a else None,
            "notes": first_lines(a.get("notes", "")) if a else "", "url": a.get("url") if a else None,
            "checked": st.get("checked"), "installing": _RUN["installing"], "result": st.get("result"),
            "dev": dev_copy()}


# ---------- проверка ----------
def _fetch(etag: str | None) -> tuple[int, dict | None, str | None]:
    h = {"Accept": "application/vnd.github+json", "User-Agent": "Altron-update-check"}
    if etag:
        h["If-None-Match"] = etag
    try:
        with urllib.request.urlopen(urllib.request.Request(API, headers=h), timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8")), r.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, None, etag
        raise


TAG_RE = re.compile(r"^v?\d+\.\d+(\.\d+)?$")


def _fetch_atom(_etag=None) -> tuple[int, dict | None, str | None]:
    """Запасной путь без лимита API (60 запросов/ч на IP). Тег — из переадресации /releases/latest
    (GitHub ведёт туда только на стабильный релиз, без пререлизов); лента releases.atom — только заметки этого тега."""
    import html
    import xml.etree.ElementTree as ET
    ua = {"User-Agent": "Altron-update-check"}
    with urllib.request.urlopen(urllib.request.Request(f"https://github.com/{REPO}/releases/latest", headers=ua), timeout=5) as r:
        final = r.geturl()
    m = re.fullmatch(rf"https://github\.com/{REPO}/releases/tag/([^/?#]+)", final)
    if not m or not TAG_RE.match(m.group(1)):
        return 200, None, None   # стабильный релиз не подтверждён — ничего не предлагаем
    tag, notes = m.group(1), ""
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://github.com/{REPO}/releases.atom", headers=ua), timeout=5) as r:
            root = ET.fromstring(r.read())
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for e in root.findall("a:entry", ns):
            ln = e.find("a:link", ns)
            if ln is not None and (ln.get("href") or "").rstrip("/").endswith("/" + tag):
                raw = re.sub(r"<li>", "\n- ", html.unescape(e.findtext("a:content", "", ns)))
                notes = re.sub(r"\n\s*\n+", "\n", html.unescape(re.sub(r"<[^>]+>", "\n", raw))).strip()
                break
    except Exception:  # noqa: BLE001 — без заметок тоже можно
        pass
    return 200, {"tag_name": tag, "body": notes, "html_url": final, "tarball_url": None,
                 "draft": False, "prerelease": False}, None


def _fetch_any(etag: str | None) -> tuple[int, dict | None, str | None]:
    try:
        return _fetch(etag)
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):   # лимит анонимного API — берём ленту
            return _fetch_atom()
        raise


def _notify(text: str) -> None:
    try:
        subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Альтрон"',
                        "-e", "end run", text], timeout=5, capture_output=True)
    except Exception:  # noqa: BLE001
        pass


def check(force: bool = False, fetch=None, notify=None) -> dict:
    """Спросить GitHub (не чаще раза в 12 ч, если не force). Офлайн и ошибки — молча."""
    if not enabled():
        return status()
    with _LOCK:
        st = _load()
        if not force and time.time() - st.get("checked", 0) < EVERY - 60:
            return status()
        try:
            code, data, et = (fetch or _fetch_any)(st.get("etag"))
        except Exception:  # noqa: BLE001 — нет сети / лимит / GitHub недоступен
            cur = _load(); cur["checked"] = time.time(); _save(cur)
            return status()
        tag = (data or {}).get("tag_name") or ""
        if code == 200 and data and data.get("draft") is False and data.get("prerelease") is False and TAG_RE.match(tag):
            st["latest"] = {"tag": tag, "version": tag.lstrip("vV"), "notes": (data.get("body") or "")[:4000],
                            "url": data.get("html_url"), "tarball": data.get("tarball_url")}
            st["etag"] = et   # из запасной ленты — None: следующий запрос к API придёт полным
        st["checked"] = time.time()
        a = available(st)
        if a and st.get("notified") != a["version"]:
            msg = f"Альтрон {short(a['version'])} доступен"
            fl = first_lines(a.get("notes", ""))
            (notify or _notify)(msg + (f" — что нового: {fl}" if fl else ""))
            st["notified"] = a["version"]
        cur = _load()   # ревью Codex #16: пока ждали сеть, вопрос могли снять — пишем только свои поля
        cur.update({k: st[k] for k in OWNED if k in st}); _save(cur)
    return status()


MINI_APP = Path.home() / "Applications" / "Altron Mini.app"


def ensure_mini() -> str:
    """3.0.5: чёлка и пилюля — Altron Mini.app. Нет приложения или оно старше VERSION → собрать и запустить.
    Нужен после обновления со старой версии (её установщик Mini не собирал). Исходную копию не трогаем."""
    if dev_copy() or not (ROOT / "mini" / "build.sh").exists():
        return "skip"
    try:
        import plistlib
        have = plistlib.loads((MINI_APP / "Contents" / "Info.plist").read_bytes()).get("CFBundleShortVersionString", "")
    except Exception:  # noqa: BLE001
        have = ""
    if have and _vt(have) >= _vt(current()) and os.access(MINI_APP / "Contents" / "MacOS" / "AltronMini", os.X_OK):
        return "ok"
    if not shutil.which("swiftc"):
        _notify("Для чёлки и пилюли Альтрона нужны Command Line Tools: в Терминале xcode-select --install")
        return "no-swiftc"
    if _run(["/bin/sh", "mini/build.sh"], 600).returncode != 0:
        return "build-failed"
    subprocess.run(["pkill", "-f", "Altron Mini.app/Contents/MacOS"], capture_output=True)
    time.sleep(1)
    subprocess.Popen(["open", "-g", "-a", str(MINI_APP)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return "built"


def loop() -> None:
    """Фон сервера: чёлка (Altron Mini.app) на месте; через минуту — проверка, дальше раз в 12 ч."""
    try:
        ensure_mini()
    except Exception:  # noqa: BLE001
        pass
    time.sleep(60)
    while True:
        try:
            check()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(EVERY)


# ---------- голос ----------
YES_RE = re.compile(r"^(да|да,? (давай|ставь|установи|обнови)|давай|ставь|установи|обнови|ага|угу|yes|yeah|sure|ha|xa|mayli|o'rnat)$", re.I)
NO_RE = re.compile(r"^(нет|не надо|не сейчас|потом|позже|no|not now|later|yo'q|yoq)\b", re.I)
ASK_RE = re.compile(r"^(?:альтрон|altron)?[,\s]*(?:пожалуйста[,\s]*)?(обнови(сь| себя| альтрона)|установи обновлени|поставь обновлени|есть (ли )?обновлени|"
                    r"update yourself|install (the )?update|any updates?|yangilan)\w*(?:\s*(?:пожалуйста|please))?$", re.I)


def voice_nudge() -> str | None:
    """Один раз на версию: хвост к ответу «вышло обновление, установить?»."""
    if not enabled() or _RUN["installing"]:
        return None
    st = _load(); a = available(st)
    if not a or st.get("spoken") == a["version"]:
        return None
    st["spoken"] = a["version"]; st["awaiting"] = {"t": time.time(), "version": a["version"], "tag": a["tag"]}; _save(st)
    return f"Кстати, вышло обновление: Альтрон {short(a['version'])}. Установить?"


def reply(text: str) -> str | None:
    """«да/нет» на вопрос об обновлении и прямое «обнови себя». Остальное — None."""
    low = (text or "").lower().strip(" .!?")
    st = _load()
    if ASK_RE.search(low):
        st.pop("awaiting", None); _save(st)
        a = available(st)
        if not a:
            return f"Обновлений нет — у меня последняя версия, {short(current())}."
        st["awaiting"] = {"t": time.time(), "version": a["version"], "tag": a["tag"]}; _save(st)   # всегда сначала вопрос
        return f"Вышел Альтрон {short(a['version'])}. {first_lines(a.get('notes', ''), 1)} Установить?".replace("  ", " ")
    aw = st.get("awaiting") if isinstance(st.get("awaiting"), dict) else None
    if aw and time.time() - aw.get("t", 0) < ASK_TTL:
        if YES_RE.match(low.strip(" ,.!?")):
            st.pop("awaiting", None); _save(st)
            return start_install(aw.get("version"))
        if NO_RE.match(low):
            st.pop("awaiting", None); _save(st)
            return "Хорошо, не ставлю. Скажи «обнови себя», когда захочешь."
        st.pop("awaiting", None); _save(st)   # посторонняя фраза снимает вопрос
    return None


# ---------- установка ----------
def keep_question_only_for(text: str) -> None:
    """Вопрос живёт ровно одну реплику: «да/нет/обнови» — ответ ему, всё остальное снимает вопрос."""
    low = re.sub(r"^(альтрон|altron)[,\s]*", "", (text or "").lower()).strip(" ,.!?")
    if not (YES_RE.match(low) or NO_RE.match(low) or ASK_RE.search(low)):
        drop_question()


def drop_question() -> None:
    """Чужой текст / агент: вопрос «установить?» снимается, ничего не ставится."""
    st = _load()
    if st.pop("awaiting", None) is not None:
        _save(st)


def start_install(expected: str | None = None) -> str:
    """expected — версия, на которую хозяин сказал «да» (голос) или которую показала кнопка."""
    a = available()
    if not a:
        return f"Обновлений нет — у меня последняя версия, {short(current())}."
    if expected and _vt(expected) != _vt(a["version"]):
        st = _load(); st["awaiting"] = {"t": time.time(), "version": a["version"], "tag": a["tag"]}; _save(st)   # Codex #37
        return f"Пока ты отвечал, вышла другая версия — {short(a['version'])}. Установить её?"
    if dev_copy():
        return "Это исходная копия Альтрона — её обновляют вручную, сам себя не ставлю."
    if _RUN["installing"] or _locked_elsewhere():
        return "Уже ставлю обновление."
    _RUN["installing"] = True
    threading.Thread(target=install, args=(a,), daemon=True, name="altron-update").start()
    return f"Ставлю Альтрон {short(a['version'])}. Проверю себя и перезапущусь — пара минут."


def _locked_elsewhere() -> bool:
    try:
        LOCK_F.parent.mkdir(parents=True, exist_ok=True)
        with open(LOCK_F, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(f, fcntl.LOCK_UN)
        return False
    except OSError:
        return True


def _restart_later(py: str, mini: bool) -> None:
    """Codex #2: без шелла и без pkill -f по шаблону. Отдельный процесс через 3 с гасит ровно наши процессы
    (команда совпадает с «<venv python> -u core/listen.py|server.py» целиком) — служба поднимет их заново."""
    code = r'''
import os, signal, subprocess, sys, time
py, mini, app = sys.argv[1], sys.argv[2] == "1", sys.argv[3]
time.sleep(3)
root = sys.argv[4]
want = {py + " -u " + d + n for d in ("core/", root + "/core/") for n in ("listen.py", "server.py")}
exe = app + "/Contents/MacOS/AltronMini"
for line in subprocess.run(["/bin/ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout.splitlines():
    pid, _, cmd = line.strip().partition(" ")
    cmd = cmd.strip()
    if pid.isdigit() and int(pid) != os.getpid() and (cmd in want or (mini and (cmd == exe or cmd.startswith(exe + " ")))):
        try: os.kill(int(pid), signal.SIGTERM)
        except OSError: pass
if mini:
    time.sleep(1); subprocess.run(["/usr/bin/open", "-g", "-a", app])
'''
    subprocess.Popen([py, "-c", code, py, "1" if mini else "0", str(MINI_APP), str(ROOT)], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _safe_tree(src: Path) -> None:
    """Codex #15: в архиве нет ссылок, а в живой папке нет ссылок на пути, куда будем писать."""
    for p in src.rglob("*"):
        if p.is_symlink():
            raise RuntimeError(f"в архиве ссылка: {p.relative_to(src)}")
        dst = ROOT / p.relative_to(src)
        cur = dst
        while cur != ROOT:
            if cur.is_symlink():
                raise RuntimeError(f"в папке Альтрона ссылка на пути обновления: {cur.relative_to(ROOT)}")
            cur = cur.parent


def _run(cmd: list, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)


def _code_items(base: Path) -> list[Path]:
    return [p for p in base.iterdir() if p.name not in KEEP]


class _Refused(RuntimeError):
    """Отказ до любых изменений: откатывать нечего."""


def install(a: dict, restart: bool = True) -> bool:
    LOCK_F.parent.mkdir(parents=True, exist_ok=True)
    lk = open(LOCK_F, "a")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lk.close(); _RUN["installing"] = False
        return False
    try:
        return _install(a, restart)
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()


def _install(a: dict, restart: bool) -> bool:
    py = str(ROOT / "venv" / "bin" / "python")
    old = current(); git = (ROOT / ".git").exists()
    prev = None; merged = False; copied = False; backup = WORK / f"backup-{old}"; added: list[Path] = []
    try:
        if dev_copy():
            raise _Refused("исходная копия разработчика")
        if git:
            # Codex #1: сначала проверки, и только потом точка отката; с правками — ничего не трогаем
            stt = _run(["git", "status", "--porcelain", "--untracked-files=no"])
            if stt.returncode:
                raise _Refused("git status не сработал: " + (stt.stderr or "")[-120:])
            if stt.stdout.strip():
                raise _Refused("в папке есть свои правки кода — обновите вручную: git pull")
            origin = _run(["git", "remote", "get-url", "origin"]).stdout.strip()
            local_ok = ALLOW_LOCAL_ORIGIN and origin.startswith("/")
            if not re.fullmatch(rf"(https://github\.com/|git@github\.com:){REPO}(\.git)?/?", origin) and not local_ok:
                raise _Refused("origin не github.com/" + REPO)
            hd = _run(["git", "rev-parse", "HEAD"])
            if hd.returncode or not hd.stdout.strip():
                raise _Refused("git rev-parse не сработал")
            prev = hd.stdout.strip()
            tag = a["tag"]
            r = _run(["git", "fetch", "-q", "origin", f"refs/tags/{tag}:refs/tags/{tag}"], 180)
            if r.returncode:
                raise RuntimeError("git fetch: " + (r.stderr or r.stdout)[-200:])
            got = _run(["git", "show", f"{tag}:VERSION"]).stdout.strip()
            if _vt(got) != _vt(a["version"]):   # ставим ровно одобренный релиз
                raise RuntimeError(f"в теге {tag} версия {got or '?'}, а не {a['version']}")
            r = _run(["git", "merge", "--ff-only", "-q", tag], 180)
            if r.returncode:
                raise RuntimeError("git merge: " + (r.stderr or r.stdout)[-200:])
            merged = True
        else:
            shutil.rmtree(WORK, ignore_errors=True); WORK.mkdir(parents=True)
            tgz = WORK / "new.tgz"
            req = urllib.request.Request(f"https://codeload.github.com/{REPO}/tar.gz/refs/tags/{a['tag']}",
                                         headers={"User-Agent": "Altron-update-check"})
            with urllib.request.urlopen(req, timeout=60) as r, open(tgz, "wb") as f:
                shutil.copyfileobj(r, f)
            with tarfile.open(tgz) as tf:
                tf.extractall(WORK / "new", filter="data")
            src = next((WORK / "new").iterdir())
            got = (src / "VERSION").read_text(encoding="utf-8").strip() if (src / "VERSION").exists() else ""
            if _vt(got) != _vt(a["version"]):
                raise RuntimeError(f"в архиве версия {got or '?'}, а не {a['version']}")
            _safe_tree(src)
            for p in _code_items(ROOT):   # копия кода для отката
                if p.is_dir():
                    shutil.copytree(p, backup / p.name, symlinks=True)
                else:
                    backup.mkdir(parents=True, exist_ok=True); shutil.copy2(p, backup / p.name)
            copied = True
            for p in _code_items(src):
                dst = ROOT / p.name
                if not dst.exists():
                    added.append(dst)
                if p.is_dir():
                    shutil.copytree(p, dst, dirs_exist_ok=True, symlinks=True)
                else:
                    shutil.copy2(p, dst)
        r = _run([py, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt"], 900)
        if r.returncode:
            raise RuntimeError("пакеты: " + r.stderr[-200:])
        r = _run([py, "core/selftest.py", "--fast"], 900)
        if r.returncode:
            raise RuntimeError("самопроверка не прошла: " + (r.stdout or r.stderr)[-200:])
        mini = ""
        if (ROOT / "mini" / "build.sh").exists() and shutil.which("swiftc"):   # 3.0.5: чёлка/пилюля — пересобрать Altron Mini.app
            mini = "ok" if _run(["/bin/sh", "mini/build.sh"], 600).returncode == 0 else "не собрался"
        st = _load(); st["result"] = {"ok": True, "from": old, "to": current(), "t": time.time(), "mini": mini}; _save(st)
        _notify(f"Альтрон обновлён до {short(current())}. Перезапускаюсь.")
        if restart:   # служба altron.sh --service поднимет процессы заново
            _restart_later(py, mini == "ok")
        return True
    except Exception as e:  # noqa: BLE001 — откат
        if isinstance(e, _Refused):
            st = _load(); st["result"] = {"ok": False, "from": old, "error": str(e)[:300], "t": time.time()}; _save(st)
            _notify(f"Обновление не поставил: {str(e)[:100]}")
            return False
        back = ""
        try:
            if git and merged and prev:
                now = _run(["git", "rev-parse", "HEAD"]).stdout.strip()
                if now != _run(["git", "rev-parse", f"{a['tag']}^{{commit}}"]).stdout.strip():
                    raise RuntimeError("папка изменилась во время обновления — не откатываю сам")
                r = _run(["git", "reset", "-q", "--hard", prev])
                if r.returncode:
                    raise RuntimeError("git reset: " + (r.stderr or "")[-120:])
            elif copied and backup.exists():
                for p in added:
                    shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
                for p in backup.iterdir():   # Codex #18: папку целиком заменяем копией — новые вложенные файлы уходят
                    dst = ROOT / p.name
                    if p.is_dir():
                        if dst.is_symlink() or dst.is_file():
                            dst.unlink()
                        elif dst.exists():
                            shutil.rmtree(dst)
                        shutil.copytree(p, dst, symlinks=True)
                    else:
                        shutil.copy2(p, dst)
            if merged or copied:   # пакеты старой версии обратно (лучшее, что можно без второго venv)
                _run([py, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt"], 900)
        except Exception as e2:  # noqa: BLE001
            back = f" Откат не удался ({str(e2)[:80]}); копия старой версии: {backup if backup.exists() else prev}"
        st = _load(); st["result"] = {"ok": False, "from": old, "error": (str(e) + back)[:400], "t": time.time()}; _save(st)
        _notify((f"Обновление не встало: {str(e)[:80]}." + back) if back else
                f"Обновление не встало, вернул версию {short(old)}: {str(e)[:80]}")
        return False
    finally:
        _RUN["installing"] = False


if __name__ == "__main__":
    import sys
    print(json.dumps(check(force="--force" in sys.argv), ensure_ascii=False, indent=1))

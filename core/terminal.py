"""Терминал Альтрона: команды и проверка кода прямо в чате, в песочнице macOS (sandbox-exec).

Фразы: «$ ls -la», «в терминале: python3 x.py», «выполни команду wc -l *.py», «terminalda: …»
Песочница: без интернета, писать можно только в ~/Altron-code, папки хозяина и /Volumes не читаются.
Вывод в чате — блок ```terminal (ui/index.html рисует его как окно терминала).
coder.py зовёт check_python(): написал код → запустил здесь → увидел ошибку → исправил.
Не импортирует altron/youtube_school.
"""
from __future__ import annotations

import glob
import os
import re
import signal
import subprocess
import time
from pathlib import Path
import owner as OWN  # noqa: E402  — хозяин, город, магазин, пути из config.yaml

CODE_DIR = Path.home() / "Altron-code"
TIMEOUT = 20
CMD = re.compile(r"^\s*(?:\$\s+|(?:в\s+терминале|в\s+консоли|terminalda|v\s+terminale)\s*[:,]?\s+(?:выполни\s+|запусти\s+)?"
                 r"|(?:выполни|запусти)\s+(?:в\s+терминале\s+)?команду\s*[:,]?\s+|(?:terminal|терминал)\s*:\s*)(.+)$", re.I | re.S)
OPEN = re.compile(r"^\s*(открой|покажи|включи)\s+(свой\s+|мне\s+)?терминал[.!]?\s*$|^\s*terminal(ni)?\s+(och|ko['ʻ’]?rsat)\s*$", re.I)
BAD = re.compile(r"\bsudo\b|\brm\s+(-\w*\s+)*-\w*[rR]|\bmkfs\b|\bdd\s+if=|:\(\)\s*\{", re.I)
# ошибки, которые даёт сама песочница (нет сети/папок/ввода/библиотеки) — код из-за них не «чиним»
ENV_ERR = re.compile(r"PermissionError|Operation not permitted|ModuleNotFoundError|No module named|EOFError|URLError|"
                     r"gaierror|ConnectionError|nodename nor servname|Network is unreachable|TclError|no display", re.I)


def python() -> str | None:
    found = sorted(glob.glob(str(Path.home() / ".local/share/uv/python/cpython-3.1[2-9]*/bin/python3.1?")))
    return os.path.realpath(found[-1]) if found else None


def _profile(py: str | None) -> Path:
    home, code = str(Path.home()), str(CODE_DIR)
    pyroot = str(Path(py).parent.parent) if py else code
    (CODE_DIR / ".tmp").mkdir(parents=True, exist_ok=True)
    prof = CODE_DIR / ".tmp" / "terminal.sb"
    # 03.12: ключи, память и настройки — нельзя читать (пути из owner.py, работают на любом Маке)
    secret = " ".join(f'(deny file-read* (subpath "{d}"))' for d in _secret_dirs())
    prof.write_text(f"""(version 1)
(allow default)
(deny network*)
(deny file-write* (require-not (require-any (subpath "{code}") (literal "/dev/null") (subpath "/dev/fd")
  (literal "/dev/tty") (literal "/dev/dtracehelper"))))
(deny file-read* (require-all (subpath "{home}") (require-not (require-any (subpath "{code}") (subpath "{pyroot}")))))
(deny file-read* (subpath "/Volumes"))
{secret}
(deny process-exec*)
(allow process-exec* (subpath "/bin") (subpath "/usr/bin") (subpath "{pyroot}"))
""", encoding="utf-8")
    return prof


def run(argv: list[str], timeout: int = TIMEOUT) -> tuple[int | None, str, float]:
    """Запуск в песочнице. Возвращает (код выхода или None при таймауте, вывод, секунды)."""
    py = python()
    prof = _profile(py)
    path = (str(Path(py).parent) + ":" if py else "") + "/usr/bin:/bin"
    env = {"HOME": str(CODE_DIR), "PATH": path, "TMPDIR": str(CODE_DIR / ".tmp"), "LANG": "ru_RU.UTF-8",
           "PYTHONIOENCODING": "utf-8", "TERM": "dumb"}
    t0 = time.time()
    p = subprocess.Popen(["/usr/bin/sandbox-exec", "-f", str(prof), *argv], cwd=CODE_DIR, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
        code: int | None = p.returncode
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
        code = None
    out = (out or "").strip()
    if len(out) > 3000:
        out = out[:1500] + "\n…\n" + out[-1400:]
    return code, out, time.time() - t0


def block(cmd: str, code: int | None, out: str, secs: float, timeout: int = TIMEOUT) -> str:
    status = f"остановлен: дольше {timeout} с" if code is None else ("готово" if code == 0 else f"ошибка, код {code}")
    out = (out or "(ничего не напечатал)").replace("```", "'''")
    return f"```terminal\n$ {cmd}\n{out}\n[{status} · {secs:.1f} с]\n```"


def unhome(cmd: str) -> str:
    """04.12 night: в песочнице HOME=~/Altron-code, и «~/Altron-code/x» превращался в …/Altron-code/Altron-code/x."""
    return re.sub(r"(?:~|\$HOME|\$\{HOME\})/Altron-code(?=/|\b|$)", str(CODE_DIR), cmd)


def simple(cmd: str) -> bool:
    """04.12 night: «в терминале: <команда>» без русских слов вне кавычек — одна команда, сразу в песочницу (0,1 с),
    а не терминал-агенту (18 с и ответ про «репозитории»)."""
    bare = re.sub(r"'[^']*'|\"[^\"]*\"", "", cmd)
    return len(cmd) < 600 and not re.search(r"[а-яё]", bare, re.I) and not RUNIT.search(cmd)


def shell(cmd: str) -> str:
    cmd = unhome(cmd.strip().strip("`"))
    if BAD.search(cmd):
        return "Эту команду не выполняю: sudo и удаление папок — только вы сами в обычном Терминале."
    chk = _sec_check(cmd)   # 02.12 jarvis-security: разбор по частям, белый список, опасное — блок
    try:   # 03.12: матрица exec approvals (security × ask)
        import security_plus
        if security_plus.exec_decide(cmd) == "deny":
            chk = {"verdict": "block", "reason": chk.get("reason") or "запрещено настройкой exec"}
    except Exception:  # noqa: BLE001
        pass
    if chk["verdict"] == "block":
        return f"Эту команду не выполняю ({chk['reason']}) — только вы сами в обычном Терминале."
    code, out, secs = run(["/bin/bash", "-c", cmd])
    _journal(f"команда: {cmd[:80]}", code == 0)
    return block(cmd, code, out, secs)


def check_python(fname: str, timeout: int = 12) -> dict:
    """Проверка файла из ~/Altron-code: запуск в песочнице. kind: ok | error | env | timeout."""
    py = python()
    if not py:
        return {"kind": "env", "text": "Не нашёл Python 3.12+ для песочницы — код не проверен."}
    code, out, secs = run([py, "-I", fname], timeout)
    kind = "timeout" if code is None else "ok" if code == 0 else ("env" if ENV_ERR.search(out) else "error")
    return {"kind": kind, "code": code, "out": out, "text": block(f"python3 {fname}", code, out, secs, timeout)}


# ---------- «выполни сам»: команды из последнего ответа → план → «да» → запуск ----------
LAST: dict = {"answer": "", "at": 0.0, "pending": None}   # server.py кладёт сюда последний ответ мозга
PREFS_FILE = Path(__file__).resolve().parent.parent / "memory" / "chat_prefs.json"
WORK = CODE_DIR / "work"
LOCAL = Path.home() / ".local"
BIN_DIRS = [str(LOCAL / "bin"), str(LOCAL / "opt/node/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]


def _have(tool: str) -> bool:
    import shutil
    return bool(shutil.which(tool, path=os.pathsep.join(BIN_DIRS)))


def tidy(cmds: list[str]) -> tuple[list[str], list[str]]:
    """Убирает лишние шаги: brew на этом Маке нет; если программа уже стоит — шаг установки не нужен."""
    keep, notes = [], []
    for c in cmds:
        m = re.match(r"brew\s+(update|upgrade|doctor|cleanup)\b", c)
        if m and not _have("brew"):
            notes.append(f"`{c}` — пропускаю: Homebrew на Маке нет, он и не нужен")
            continue
        m = re.match(r"brew\s+install\s+([\w@.+-]+)\s*$", c)
        if m:
            tool = re.sub(r"@(\d+\.\d+)$", r"\1", m.group(1))   # python@3.11 → python3.11
            if _have(tool) or _have(m.group(1)):
                notes.append(f"`{c}` — пропускаю: {tool} уже установлен")
                continue
            if not _have("brew"):
                notes.append(f"`{c}` — Homebrew нет; {m.group(1)} поставьте сами или попросите меня через uv/pip")
                continue
        keep.append(c)
    return keep, notes
RUNIT = re.compile(r"(выполни|запусти|установи|поставь|сделай|vipolni|vypolni|zapusti|ustanovi|postav|sdelay|sdelai)\w*\s+"
                   r"(?:\S+\s+){0,4}?(сам\w*|sam\w*|это|их|все|всё|команд\w*|eto|ix|vse|komand\w*)\b"
                   r"|(через|cerez|cherez|в|v)\s+термин|(cerez|cherez|v)\s+terminal|^\s*(выполни|выполняй|vipolni|vypolni)[.!]?\s*$", re.I)
YES = re.compile(r"^\s*(да|ага|давай|ок|окей|выполняй|запускай|da|ha|xa|ok|yes|davay)[\s.!]*$", re.I)
NO = re.compile(r"^\s*(нет|не\s+надо|отмена|стоп|net|yo['ʻ’]?q|no)[\s.!]*$", re.I)
PIPE_SH = re.compile(r"\|\s*(ba|z)?sh\b")
LOOKS_CMD = re.compile(r"^(git|mkdir|cd|pip3?|python3?|npm|npx|node|uv|brew|curl|wget|cp|mv|ls|cat|echo|touch|chmod|source|\.|"
                       r"export|tar|unzip|make|cargo|go|say|afplay|printf|open|which|pwd|yt-dlp|ffmpeg|ffprobe|uvx|pipx|bun|gh|\./|venv/bin/)")
DING_ON = re.compile(r"(оповещ|оповест|уведом|предупре|сигнал|подай|подавай|издай|opove|uvedom|signal|poday)\w*\s+(?:\S+\s+){0,3}?"
                     r"(звук|сигнал|zvuk|signal)|(звук|zvuk)\w*\s+(?:\S+\s+){0,3}?(оповещ|уведом|opove|uvedom)", re.I)
DING_OFF = re.compile(r"(без|не\s+надо|выключи|отключи|убери|bez|viklyuchi|otklyuchi)\s+(звук\w*|сигнал\w*|оповещ\w*|zvuk\w*|opove\w*)", re.I)
SPEAK_ON = re.compile(r"^\s*(говори|отвечай|озвучивай|разговаривай|govori|otvechay|otvechai|gapir)\w*\s+(?:\S+\s+){0,2}?"
                      r"(на\s+маке|вслух|голосом|na\s+ma[ck]e|vsluh|vslux|golosom|ovoz\w*)[.!]?\s*$", re.I)
SPEAK_OFF = re.compile(r"^\s*(не\s+говори|молчи|без\s+голоса|пиши\s+молча|ne\s+govori|molchi|bez\s+golosa)\b", re.I)
FENCE = "`" * 3


def prefs() -> dict:
    try:
        import json
        return json.loads(PREFS_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def set_pref(key: str, value: bool) -> None:
    import json
    d = prefs()
    d[key] = value
    PREFS_FILE.parent.mkdir(exist_ok=True)
    PREFS_FILE.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def ding() -> None:
    subprocess.Popen(["/usr/bin/afplay", "/System/Library/Sounds/Glass.aiff"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _emit(line: str) -> None:
    try:
        import installer
        installer.emit(line)
    except Exception:  # noqa: BLE001
        pass


def commands_in(answer: str) -> list[str]:
    """Команды из ответа мозга: строки блоков bash (или похожие на команды строки, если блок сломан)."""
    blocks = re.findall(FENCE + r"(\w*)[ \t]*\n(.*?)(?:" + FENCE + r"|\Z)", answer or "", re.S)
    lines: list[str] = []
    for lang, body in blocks:
        if lang.lower() in ("bash", "sh", "zsh", "shell", "console", "terminal", ""):
            lines += body.splitlines()
    if not lines:
        lines = (answer or "").splitlines()
    out, cont = [], ""
    for ln in lines:
        ln = re.sub(r"^\s*\$\s+", "", ln).strip()
        ln = re.sub(r"\s+#\s.*$", "", ln)
        if cont:
            ln, cont = cont + " " + ln, ""
        if ln.endswith("\\"):
            cont = ln[:-1].strip()
            continue
        if ln and not ln.startswith("#") and LOOKS_CMD.match(ln):
            out.append(ln)
    return out[:25]


def _work_dirs(cmds: list[str]) -> list[str]:
    """Папки на диске Altron, названные в командах (кроме agents — там код и ключи): туда тоже можно писать."""
    found = []
    for m in re.finditer(r"(/Volumes/[\w.\-]+/[\w.\-]+)", " ".join(cmds)):
        d = m.group(1)
        if not d.startswith(tuple(OWN.protected())) and d not in found:
            found.append(d)
    return found[:3]


def _secret_dirs() -> list[str]:
    out = []
    for d in (OWN.api_dir(), OWN.ROOT / "config", OWN.ROOT / "memory", OWN.ROOT / "keys"):
        try:
            r = str(Path(d).resolve())
        except OSError:
            continue
        if r not in out and r != "/":
            out.append(r)
    return out


def _net_profile(extra: list[str]) -> Path:
    home, code = str(Path.home()), str(CODE_DIR)
    py = python()
    pyroot = str(Path(py).parent.parent) if py else code
    rw = " ".join(f'(subpath "{d}")' for d in [code, *extra])
    (CODE_DIR / ".tmp").mkdir(parents=True, exist_ok=True)
    prof = CODE_DIR / ".tmp" / "terminal_net.sb"
    secret = " ".join(f'(deny file-read* (subpath "{d}"))' for d in _secret_dirs())
    prof.write_text(f"""(version 1)
(allow default)
(deny file-write* (require-not (require-any {rw} (literal "/dev/null") (subpath "/dev/fd") (literal "/dev/tty")
  (literal "/dev/dtracehelper") (subpath "/private/var/folders") (subpath "{home}/.cache/uv"))))
(deny file-read* (require-all (subpath "{home}") (require-not (require-any (subpath "{code}") (subpath "{pyroot}") (subpath "{home}/.local") (subpath "{home}/Documents/Codex") (subpath "{home}/.cache/uv")))))
{secret}
""", encoding="utf-8")
    return prof


def propose(cmds: list[str]) -> str:
    bad = next((c for c in cmds if BAD.search(c) or PIPE_SH.search(c) or _sec_check(c)["verdict"] == "block"), None)
    if bad:
        return f"В списке есть команда, которую я сам не выполняю (sudo, удаление папок или «скачай и запусти»):\n`{bad[:160]}`"
    cmds, notes = tidy(cmds)
    if not cmds:
        return "Делать нечего:\n" + "\n".join(f"- {n}" for n in notes)
    dirs = _work_dirs(cmds)
    LAST["pending"] = {"cmds": cmds, "at": time.time(), "dirs": dirs}
    where = ", ".join(["~/Altron-code"] + dirs)
    skipped = ("\n" + "\n".join(f"- {n}" for n in notes) + "\n") if notes else ""
    return ("Выполню сам в терминале:\n" + FENCE + "bash\n" + "\n".join(cmds) + "\n" + FENCE + "\n"
            f"Писать смогу только в: {where}. Интернет включён, ваши папки и ключи закрыты; на первой ошибке остановлюсь.\n"
            + skipped + "**Выполнить? да / нет**")


def execute(pend: dict, timeout: int = 900) -> str:
    cmds, dirs = pend["cmds"], pend["dirs"]
    WORK.mkdir(parents=True, exist_ok=True)
    for d in dirs:
        try:
            Path(d).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    script = "\n".join(f'echo "@@STEP {n}"\n{c} || {{ echo "@@FAIL {n}"; exit 1; }}' for n, c in enumerate(cmds, 1))
    start = Path(dirs[0]) if dirs and Path(dirs[0]).is_dir() else WORK
    sh = CODE_DIR / ".tmp" / "run.sh"
    prof = _net_profile(dirs)
    sh.write_text(script + "\n", encoding="utf-8")
    py = python()
    path = os.pathsep.join(([str(Path(py).parent)] if py else []) + BIN_DIRS)
    env = {"HOME": str(CODE_DIR), "PATH": path, "TMPDIR": str(CODE_DIR / ".tmp"), "LANG": "ru_RU.UTF-8", "TERM": "dumb",
           "GIT_TERMINAL_PROMPT": "0", "UV_CACHE_DIR": str(Path.home() / ".cache/uv"), "PIP_DISABLE_PIP_VERSION_CHECK": "1", "HOMEBREW_NO_AUTO_UPDATE": "1"}
    t0 = time.time()
    p = subprocess.Popen(["/usr/bin/sandbox-exec", "-f", str(prof), "/bin/bash", str(sh)], cwd=start, env=env,
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         errors="replace", start_new_session=True)
    try:   # 02.12 jarvis-security: «аварийный стоп» убивает и эти команды
        import security_ops
        security_ops.register_child(p.pid)
    except Exception:  # noqa: BLE001
        pass
    out, failed, done = [], 0, 0
    try:
        for line in p.stdout:
            line = line.rstrip("\n")
            m = re.match(r"@@(STEP|FAIL) (\d+)", line)
            if m and m.group(1) == "STEP":
                done = int(m.group(2))
                out.append(f"$ {cmds[done - 1]}")
                _emit(f"_Шаг {done} из {len(cmds)}: `{cmds[done - 1][:90]}`_")
            elif m:
                failed = int(m.group(2))
            else:
                out.append(re.sub(r"^\S*/run\.sh: line \d+: ", "", line))
            if time.time() - t0 > timeout:
                os.killpg(p.pid, signal.SIGKILL)
                out.append(f"[остановлено: дольше {timeout} с]")
                failed = failed or done
                break
        p.wait(timeout=10)
    except Exception as e:  # noqa: BLE001
        out.append(f"[сбой терминала: {str(e)[:120]}]")
        failed = failed or done or 1
    text = "\n".join(out).replace(FENCE, "'" * 3)
    if len(text) > 3500:
        text = text[:1500] + "\n…\n" + text[-1900:]
    status = "готово" if not failed else f"ошибка на шаге {failed}"
    _journal(f"терминал: {len(cmds)} команд ({cmds[0][:60]})", not failed)
    res = f"{FENCE}terminal\n{text}\n[{status} · {time.time() - t0:.0f} с]\n{FENCE}\n"
    if failed:
        hint = " Писать за пределы разрешённых папок (например, brew в /opt/homebrew) песочница не даёт — такую команду запустите сами." \
            if re.search(r"Operation not permitted|Permission denied", text) else ""
        return res + f"⚠️ Остановился на шаге {failed} из {len(cmds)}: `{cmds[failed - 1][:120]}`.{hint}"
    return res + f"✅ Выполнил все {len(cmds)} команд. Папка: {start}"


def agent(text: str) -> str | None:
    """Звук/голос и «выполни сам». Вызывается из command() раньше остального."""
    t = text.strip()
    import shell_agent   # терминал-агент: план → «да» → сам выполняет и чинит до конца
    r = shell_agent.handle(t)
    if r:
        return r
    pend = LAST["pending"]
    if pend and time.time() - pend["at"] > 600:
        pend = LAST["pending"] = None
    if pend and YES.match(t):
        LAST["pending"] = None
        return execute(pend)
    if pend and NO.match(t):
        LAST["pending"] = None
        return "Хорошо, не выполняю."
    if DING_OFF.search(t) and not re.fullmatch(r"\s*(?:выключи|отключи|убери)\s+(?:звук|zvuk)\w*(?:\s+на\s+\w+)?\s*[.!]?\s*", t, re.I):
        # 21.12 стенд Мака: голое «выключи звук» — это звук Мака (mac_control.mute), а не звонок терминала
        set_pref("ding", False)
        return "Хорошо, без звука."
    if SPEAK_OFF.search(t):
        set_pref("speak", False)
        return "Хорошо, отвечаю молча, текстом."
    if DING_ON.search(t) and len(t) < 120:
        set_pref("ding", True)
        ding()
        return "Готово — слышали сигнал? Теперь подаю звук на Маке каждый раз, когда закончил ответ или задачу. Отключить: «без звука»."
    if SPEAK_ON.search(t):
        set_pref("speak", True)
        return "Хорошо, теперь отвечаю вслух на Маке. Отключить: «не говори»."
    return None


def command(text: str) -> str | None:
    t = (text or "").strip()
    m = CMD.match(t)
    if m and simple(m.group(1)):
        CODE_DIR.mkdir(exist_ok=True)
        return shell(m.group(1))
    r = agent(t)
    if r:
        return r
    if OPEN.match(t):
        return ("Терминал у меня прямо в чате. Напишите «$ команда» (например `$ ls -la`) или «в терминале: …» — выполню "
                "в песочнице: без интернета, только папка ~/Altron-code. Код, который я пишу, проверяю там же сам.")
    m = CMD.match(t)
    if m and len(m.group(1)) < 600:
        CODE_DIR.mkdir(exist_ok=True)
        return shell(m.group(1))
    return None


if __name__ == "__main__":
    import sys
    print(command(" ".join(sys.argv[1:]) or "$ echo привет && python3 --version && ls"))


def _sec_check(cmd: str) -> dict:
    try:
        import security
        return security.check_shell(cmd)
    except Exception:  # noqa: BLE001
        return {"verdict": "ask", "reason": "", "parts": [cmd]}


def _journal(desc: str, ok: bool) -> None:
    """02.12 jarvis-security: запись в журнал действий («что ты сделал»), честный статус."""
    try:
        import security
        security.undo.record(desc, kind="shell", status="done" if ok else "failed")
    except Exception:  # noqa: BLE001
        pass

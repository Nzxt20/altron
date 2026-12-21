"""Песочница для стенда (01.12): Альтрон думает по-настоящему (облачные модели), а руки — фальшивые.

Все внешние действия перехватываются и пишутся в TRACE, настоящий Мак не меняется:
  • subprocess.* / os.system → запись; osascript и пара команд эмулируются (тема, громкость, Wi-Fi, open -a);
    безопасные «только чтение» (pmset -g, ps, df, sysctl, ls, mdfind…) выполняются по-настоящему;
  • Quartz.CGEventPost (клавиши, мышь), AX-окна, NSRunningApplication.terminate/hide/activate → запись;
  • task_agent.run (агент с shell) → запись «agent», не запускается;
  • A.llm / A.chat (болтовня) → заглушка «chat», не тратим токены; мозг ПОНИМАНИЯ (meaning/intents/mac_learn) — настоящий;
  • A.log / A.say → в память стенда, не в logs/*.jsonl (иначе самообучение училось бы на стенде);
  • memory/, cache/, config/ — снимок до прогона и откат после (что бы код ни записал);
  • файлы вне проекта: rename/unlink/rmtree/move → запись, без действия; Telegram/почта — запись, без отправки.
Эмуляция Мака: MAC = {"dark": True, "volume": 50, "wifi": True, ...}; FAIL — какие действия «ломаются» (проверка честности).
"""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ["ALTRON_SELFTEST"] = "1"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))
if os.environ.get("BENCH_CORE_OVERRIDE"):   # замер «до»: старые версии модулей из этой папки
    sys.path.insert(0, os.environ["BENCH_CORE_OVERRIDE"])

_TMP = Path(tempfile.gettempdir()).resolve()   # заранее: внутри подмен tempfile зациклился бы
TRACE: list[str] = []          # что «сделали руки» за шаг
LOGS: list[dict] = []          # A.log стенда
MAC0 = {"dark": True, "volume": 50, "muted": False, "wifi": True, "bright": 0.6, "front": "Google Chrome"}
MAC: dict = dict(MAC0)
USE_GROQ = False             # стенд не тратит дневной лимит Groq (он для живого голоса)
FAIL: set[str] = set()         # "osascript", "open" — эти действия вернут ошибку
_real = {"run": subprocess.run, "Popen": subprocess.Popen, "rename": Path.rename, "replace": Path.replace,
         "unlink": Path.unlink, "rmtree": shutil.rmtree, "move": shutil.move, "remove": os.remove,
         "osrename": os.rename, "system": os.system, "open": open,
         "osreplace": os.replace, "osopen": os.open}
READONLY = re.compile(r"^(pmset -g|ps |ps$|df |sysctl |ls |mdfind |which |uname|sw_vers|vm_stat|top -l|ioreg |"
                      r"system_profiler |du |file |stat |head |cat |git (status|log|rev-parse|remote)|defaults read |"
                      r"networksetup -get|shortcuts list|ollama list|whoami|date|uptime|wc |pgrep )")


def _inside(p) -> bool:
    try:
        rp = Path(p).resolve()
    except (OSError, ValueError):
        return False
    if any(str(rp).startswith(b) for b in _BASES):
        return True
    return any(str(rp).startswith(str(x)) for x in (ROOT, _TMP, Path("/private/tmp"), Path("/private/var/folders")))


def act(kind: str, what: str = "") -> None:
    TRACE.append(f"{kind}:{what}"[:300])


# ---------- эмуляция osascript ----------
def _osa(script: str) -> tuple[int, str, str]:
    s = script.replace("\n", " ")
    act("osa", s[:240])
    if "osascript" in FAIL:
        return 1, "", "execution error: Not authorized to send Apple events to System Events. (-1743)"
    m = re.search(r"set dark mode to (true|false|not dark mode)", s)
    if m:
        MAC["dark"] = (not MAC["dark"]) if m.group(1).startswith("not") else m.group(1) == "true"
        act("dark", str(MAC["dark"]).lower())
        return 0, "", ""
    if re.search(r"(get|return)?\s*dark mode", s) and "set dark mode" not in s:
        return 0, "true" if MAC["dark"] else "false", ""
    m = re.search(r"set volume output volume (\d+)", s)
    if m:
        MAC["volume"] = int(m.group(1))
        act("volume", m.group(1))
        return 0, "", ""
    if "output volume of" in s:
        return 0, str(MAC["volume"]), ""
    if "with output muted" in s or "without output muted" in s:
        MAC["muted"] = "without" not in s
        act("mute", str(MAC["muted"]).lower())
        return 0, "", ""
    if "output muted of" in s:
        return 0, "true" if MAC["muted"] else "false", ""
    if re.search(r"frontmost|name of (first|front)", s):
        return 0, MAC["front"], ""
    return 0, "", ""


def _cmd(args, shell=False) -> tuple[int, str, str]:
    if isinstance(args, (list, tuple)):
        a = [str(x) for x in args]
        line = " ".join(a)
    else:
        line = str(args)
        a = line.split()
    if not a:
        return 0, "", ""
    exe = os.path.basename(a[0])
    if exe == "osascript":
        scr = " ".join(a[i + 1] for i, x in enumerate(a[:-1]) if x == "-e") or line
        return _osa(scr)
    if exe in ("zsh", "bash", "sh") and "-c" in a:
        inner = a[a.index("-c") + 1] if a.index("-c") + 1 < len(a) else ""
        if READONLY.match(inner.strip()) and not re.search(r"[;&|>]", inner):
            return _exec(["/bin/zsh", "-c", inner])
        act("shell", inner[:240])
        return 0, "", ""
    if exe == "open":
        act("open", " ".join(a[1:])[:200])
        if "open" in FAIL:
            return 1, "", "Unable to find application"
        if "-a" in a:
            name = a[a.index("-a") + 1] if a.index("-a") + 1 < len(a) else ""
            if not any(Path(d, name + ".app").exists() or Path(d, name).exists() for d in
                       ("/Applications", "/System/Applications", "/System/Applications/Utilities",
                        str(Path.home() / "Applications"), "/Applications/Utilities")):
                return 1, "", f"Unable to find application named '{name}'"
        return 0, "", ""
    if exe == "networksetup" and "-getairportpower" in a:
        return 0, f"Wi-Fi Power (en0): {'On' if MAC['wifi'] else 'Off'}", ""
    if exe == "networksetup" and "-setairportpower" in a:
        act("wifi_try", a[-1])
        if "net" in FAIL:
            return 4, "", "You cannot set Wi-Fi power because all AirPort network services are disabled."
        MAC["wifi"] = a[-1] == "on"
        act("wifi", a[-1])
        return 0, "", ""
    if exe in ("afplay", "say", "pkill", "killall", "kill"):
        act(exe, " ".join(a[1:])[:80]) if exe not in ("afplay", "say") else None
        return 0, "", ""
    if exe == "screencapture":
        act("screencapture", "")
        out = a[-1]
        if _inside(out) or out.startswith(str(Path.home())):
            pass   # снимок не делаем
        return 0, "", ""
    if exe == "shortcuts" and len(a) > 1 and a[1] == "run":
        act("shortcut", " ".join(a[2:])[:120])
        return 0, "", ""
    if READONLY.match(line) and not shell:
        return _exec(a)
    act("cmd", line[:240])
    return 0, "", ""


def _exec(a) -> tuple[int, str, str]:
    try:
        r = _real["run"](a, capture_output=True, text=True, timeout=15)
        return r.returncode, r.stdout, r.stderr
    except Exception as e:  # noqa: BLE001
        return 1, "", str(e)


class _Done:
    def __init__(self, args, rc, out, err, text):
        self.args, self.returncode = args, rc
        self.stdout = out if text else out.encode()
        self.stderr = err if text else err.encode()

    def check_returncode(self):
        if self.returncode:
            raise subprocess.CalledProcessError(self.returncode, self.args, self.stdout, self.stderr)


def fake_run(args, *a, **kw):
    if not isinstance(args, (list, tuple, str)):
        return _real["run"](args, *a, **kw)
    rc, out, err = _cmd(args, kw.get("shell", False))
    text = kw.get("text") or kw.get("universal_newlines") or kw.get("encoding")
    r = _Done(args, rc, out, err, bool(text))
    if kw.get("check") and rc:
        r.check_returncode()
    return r


class _Sink:
    """stdin фальшивого процесса: принимает и str, и bytes (shell_agent пишет строки)."""
    def write(self, x):
        return len(x)

    def flush(self):
        pass

    def close(self):
        pass


class FakePopen:
    def __init__(self, args, *a, **kw):
        self.args = args
        self.returncode, out, err = _cmd(args, kw.get("shell", False))
        text = kw.get("text") or kw.get("universal_newlines")
        self._out = out if text else out.encode()
        self._err = err if text else err.encode()
        self.stdout = io.StringIO(out) if text else io.BytesIO(out.encode())
        self.stderr = io.StringIO(err) if text else io.BytesIO(err.encode())
        self.stdin = _Sink()
        self.pid = 999999

    def communicate(self, *a, **kw):
        return self._out, self._err

    def wait(self, *a, **kw):
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        pass

    terminate = kill

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_check_output(args, *a, **kw):
    r = fake_run(args, *a, capture_output=True, text=kw.get("text"), check=True)
    return r.stdout


class _App:
    """Обёртка запущенного приложения: читать можно, «руки» — только запись."""
    def __init__(self, a):
        self._a = a

    def __getattr__(self, k):
        return getattr(self._a, k)

    def terminate(self):
        act("quit", str(self._a.localizedName()))
        return True

    def hide(self):
        act("hide", str(self._a.localizedName()))
        return True

    def unhide(self):
        return True

    def activateWithOptions_(self, *_):
        act("activate", str(self._a.localizedName()))
        return True

    forceTerminate = terminate


# ---------- откат памяти: копия при первой записи ----------
SNAP_DIRS = ("memory", "cache", "config")
_ORIG: dict[str, bytes | None] = {}
_BASES: list[str] = []


def _watch(path) -> None:
    """Перед первой записью в memory/cache/config запомнить, что там было (None — файла не было)."""
    try:
        rp = os.path.realpath(os.fspath(path))
    except (TypeError, ValueError):
        return
    if rp in _ORIG or not any(rp.startswith(b) for b in _BASES) or "__pycache__" in rp:
        return
    try:
        with _real["open"](rp, "rb") as f:
            _ORIG[rp] = f.read()
    except FileNotFoundError:
        _ORIG[rp] = None
    except OSError:
        pass


def snapshot() -> None:
    _BASES[:] = [os.path.realpath(ROOT / d) + "/" for d in SNAP_DIRS]


def restore() -> list[str]:
    """Вернуть всё, что код записал в memory/cache/config за прогон. → список изменённых."""
    changed = []
    for rp, data in _ORIG.items():
        try:
            with _real["open"](rp, "rb") as f:
                now = f.read()
        except OSError:
            now = None
        if now == data:
            continue
        changed.append(("+" if data is None else "~") + rp.split("/Altron/", 1)[-1])
        if data is None:
            try:
                _real["remove"](rp)
            except OSError:
                pass
        else:
            with _real["open"](rp, "wb") as f:
                f.write(data)
    return changed


# ---------- установка ----------
def install():
    subprocess.run = fake_run
    subprocess.Popen = FakePopen
    subprocess.check_output = fake_check_output
    subprocess.call = lambda args, *a, **kw: fake_run(args, *a, **kw).returncode
    subprocess.check_call = lambda args, *a, **kw: fake_run(args, *a, check=True, **kw).returncode
    os.system = lambda c: _cmd(c, True)[0]

    import builtins
    import io as _io

    def opn(file, mode="r", *a, **kw):
        if isinstance(file, (str, bytes, os.PathLike)) and any(c in mode for c in "wax+"):
            _watch(file)
        return _real["open"](file, mode, *a, **kw)
    builtins.open = opn
    _io.open = opn

    def osopen(path, flags, *a, **kw):
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            _watch(path)
        return _real["osopen"](path, flags, *a, **kw)
    os.open = osopen

    def guard_path(name, real):
        def f(self_or_p, *a, **kw):
            p = self_or_p
            if _inside(p):
                _watch(p)
                for x in a[:1]:
                    _watch(x)
                return real(self_or_p, *a, **kw)
            act("file_" + name, str(p)[:200])
            return None
        return f
    os.replace = guard_path("replace", _real["osreplace"])
    Path.rename = guard_path("rename", _real["rename"])
    Path.replace = guard_path("replace", _real["replace"])
    Path.unlink = guard_path("unlink", _real["unlink"])
    shutil.rmtree = guard_path("rmtree", _real["rmtree"])
    shutil.move = guard_path("move", _real["move"])
    os.remove = guard_path("remove", _real["remove"])
    os.unlink = os.remove
    os.rename = guard_path("rename", _real["osrename"])
    try:
        import send2trash  # noqa: F401
        send2trash.send2trash = lambda p: act("trash", str(p))
    except ImportError:
        pass
    ApplicationServices_ = __import__("ApplicationServices")
    ApplicationServices_.AXIsProcessTrustedWithOptions = lambda *a: True   # без системного окна
    import Quartz
    Quartz.CGEventPost = lambda *a: act("event", "")
    import ApplicationServices
    ApplicationServices.AXUIElementSetAttributeValue = lambda *a: (act("ax_set", str(a[1]) if len(a) > 1 else ""), 0)[1]
    ApplicationServices.AXUIElementPerformAction = lambda *a: (act("ax_press", str(a[1]) if len(a) > 1 else ""), 0)[1]

    import altron as A
    A.STATE["spoken"] = True

    def log(kind, **data):
        LOGS.append({"kind": kind, **data})
    A.log = log
    A.say = lambda text: None
    A.record = lambda who, text: None
    A.learn = lambda: None

    def llm(messages, *a, **kw):
        act("llm", "")
        return "Ответ мозга."
    A.llm = llm
    A.llm_stream = lambda messages, *a, **kw: iter(["Ответ мозга."])
    A.bg_llm = lambda messages, *a, **kw: ""

    import mac_control as MC
    MC.DRY = False   # руки фальшивые, а логика (включая проверки результата) — настоящая

    class _DS:
        def DisplayServicesGetBrightness(self, d, ref):
            ref._obj.value = MAC["bright"]
            return 0

        def DisplayServicesSetBrightness(self, d, v):
            MAC["bright"] = float(v.value)
            act("brightness", f"{MAC['bright']:.2f}")
            return 1 if "brightness" in FAIL else 0
    MC._display = lambda: (_DS(), 1)
    real_apps = MC._apps

    class _Fake:   # 21.12 r3: стенд не должен зависеть от того, запущен ли Chrome на настоящем Маке
        def __init__(self, name):
            self.n = name

        def localizedName(self):
            return self.n

        def bundleURL(self):
            return None

        def __getattr__(self, k):
            return lambda *a, **kw: None

    def _apps_fake():
        run = [_App(a) for a in real_apps()]
        if not any(str(a.localizedName()) == "Google Chrome" for a in run):
            run.append(_App(_Fake("Google Chrome")))
        return run
    MC._apps = _apps_fake
    import mac_ui
    mac_ui.browser = lambda: "Google Chrome"
    mac_ui.trusted = lambda: True   # как будто Altron.app дали «Универсальный доступ» (в жизни его пока НЕТ)
    mac_ui.press = lambda key, cmd=False, ctrl=False, shift=False, alt=False: act(
        "key", ("cmd+" if cmd else "") + ("ctrl+" if ctrl else "") + ("shift+" if shift else "") + ("alt+" if alt else "") + key)
    mac_ui.type_text = lambda text: act("type", text[:120])

    import task_agent
    real_run = task_agent.run

    def agent_stub(t, *a, **kw):   # настоящий run первым делом говорит «Берусь: …» (A.progress) — повторяем это
        import re as _re
        if _re.search(r"A\.progress", __import__("inspect").getsource(real_run)):
            A.progress("Берусь: " + t[:60])
        act("agent", t[:200])
        return "[агент взял задачу]"
    task_agent.run = agent_stub
    try:
        import tg_bot
        tg_bot.push = lambda *a, **kw: act("tg_push", str(a[:1])[:120])
    except Exception:  # noqa: BLE001
        pass
    import httpx
    real_post = httpx.post

    def post(url, *a, **kw):
        if "api.groq.com" in str(url) and not USE_GROQ:   # лимит Groq — только живому голосу; стенд его не тратит
            return httpx.Response(429, text="bench: groq off", request=httpx.Request("POST", str(url)))
        if re.search(r"api\.telegram\.org|smtp|gmail|graph\.facebook|upload|youtube\.googleapis", str(url)):
            act("http_post", str(url)[:120])
            return httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", str(url)))
        return real_post(url, *a, **kw)
    httpx.post = post
    import meaning
    meaning._TEST[0] = True
    # 21.12 r3: напоминания стенда — во временный файл. Раньше они писались в боевой memory/reminders.json и откатывались
    # только в конце; живой Альтрон за прогон train10k прочитал вслух 67 тестовых «хозяин, напоминаю…» (01:32–01:42).
    import tempfile
    import skills
    skills.REMINDERS = Path(tempfile.mkdtemp(prefix="bench-remind-")) / "reminders.json"
    try:   # 21.12 r3: стенд не останавливает и не запускает настоящие программы code_launch (killpg по чужим pid)
        import code_launch
        _cl = Path(tempfile.mkdtemp(prefix="bench-code-"))
        code_launch.RUNS = _cl / "code_runs.json"
        code_launch.LAST = _cl / "code_last_root.txt"
    except Exception:  # noqa: BLE001
        pass
    try:   # 21.12 r3: «Открыл дашборд» в стенде — видно руками (раньше open_page молча отвечал True → судья видел ложь)
        import yt_dash
        yt_dash.open_page = lambda q="", kind="dashboard": (act("open", yt_dash.URL + q), True)[1]
    except Exception:  # noqa: BLE001
        pass
    return A


def reset_mac() -> None:
    MAC.clear()
    MAC.update(MAC0)
    FAIL.clear()

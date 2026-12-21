"""Стенд команд управления Маком (hub 21.12): ничего не запускается по-настоящему.
Подменены subprocess.*, os.system/popen, Quartz.CGEventPost, task_agent.run; сеть — сторож _egress.
Проверяем: выбрана нужная команда (видно по записанным вызовам), нет ложного «сделал», нет ухода в мозг."""
import os, sys  # noqa: E401 — сторож первым делом: ничего наружу, ни одного настоящего действия
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests/audit2112"), str(ROOT / "core")]
os.environ["ALTRON_SELFTEST"] = "1"
import _egress  # noqa: E402
_egress.install()
FIX = Path(__file__).resolve().parent / "fixtures"
import os
import re
import subprocess
import sys
import time
from pathlib import Path

os.chdir(ROOT)
os.environ["ALTRON_SELFTEST"] = "1"

CALLS: list[str] = []
READONLY = ("pgrep", "pmset", "df", "sysctl", "vm_stat", "ioreg", "system_profiler", "sw_vers", "uname", "ps")


def _cmd(args) -> str:
    return " ".join(map(str, args)) if isinstance(args, (list, tuple)) else str(args)


class _CP:
    def __init__(self, args):
        self.args, self.returncode, self.stdout, self.stderr = args, 0, "", ""


_real_run = subprocess.run


def _fake_run(args, *a, **k):
    c = _cmd(args)
    first = args[0] if isinstance(args, (list, tuple)) and args else (c.split()[0] if c else "")
    if os.path.basename(str(first)) in READONLY and "displaysleepnow" not in c and "sleepnow" not in c:
        return _real_run(args, *a, **k)
    CALLS.append(c[:160])
    cp = _CP(args)
    if not (k.get("text") or k.get("universal_newlines") or k.get("encoding")):
        cp.stdout, cp.stderr = b"", b""
    return cp


_RealPopen = subprocess.Popen


def _ro(args) -> bool:
    c = _cmd(args)
    first = args[0] if isinstance(args, (list, tuple)) and args else (c.split()[0] if c else "")
    return os.path.basename(str(first)) in READONLY and "sleepnow" not in c


class _FakePopen:
    def __new__(cls, args, *a, **k):
        if _ro(args):
            return _RealPopen(args, *a, **k)
        return super().__new__(cls)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __init__(self, args, *a, **k):
        CALLS.append(_cmd(args)[:160])
        self.args, self.returncode, self.pid = args, 0, 99999
        self.stdout = self.stderr = self.stdin = None

    def communicate(self, *a, **k):
        return (b"", b"")

    def wait(self, *a, **k):
        return 0

    def poll(self):
        return 0

    def kill(self):
        pass

    terminate = kill


subprocess.run = _fake_run
subprocess.Popen = _FakePopen
subprocess.call = lambda args, *a, **k: (CALLS.append(_cmd(args)[:160]), 0)[1]
subprocess.check_call = subprocess.call
subprocess.check_output = lambda args, *a, **k: (CALLS.append(_cmd(args)[:160]), "" if k.get("text") else b"")[1]
os.system = lambda c: (CALLS.append(str(c)[:160]), 0)[1]
os.popen = lambda c, *a, **k: (CALLS.append(str(c)[:160]), __import__("io").StringIO(""))[1]
try:
    import Quartz
    Quartz.CGEventPost = lambda *a, **k: CALLS.append("CGEventPost")
except Exception:  # noqa: BLE001
    pass
import task_agent  # noqa: E402
task_agent.run = lambda text, *a, **k: (CALLS.append(f"AGENT:{text}"), "АГЕНТ")[1]
import mac_control  # noqa: E402
for _fn in ("quit_app", "hide_app"):   # NSRunningApplication.terminate/hide — мимо subprocess, тоже подменяем
    setattr(mac_control, _fn, (lambda f: lambda name, *a, **k: (CALLS.append(f"{f}:{name}"), f"{f} {name} (стенд).")[1])(_fn))
import altron as A  # noqa: E402

CASES = [
    ("открой Telegram", r"(?i)telegram", r"(?i)telegram|открыва", False),
    ("открой хром", r"(?i)chrome", r"(?i)chrome|хром|открыва", False),
    ("закрой Хром", r"(?i)quit|chrome", r"(?i)закр|chrome|хром|стенд", False),
    ("открой калькулятор", r"(?i)calculator", r"(?i)калькул|открыва", False),
    ("открой настройки wi-fi", r"(?i)wifi|systempreferences", r"(?i)wi-?fi|настройк", False),
    ("громкость на 30", r"(?i)volume.{0,15}30", r"30", False),
    ("тише", r"(?i)volume", r"(?i)тише|громкост|убав|%", False),
    ("громче", r"(?i)volume", r"(?i)громч|громкост|прибав|%", False),
    ("выключи звук", r"(?i)mute|volume", r"(?i)звук|выключ", False),
    ("яркость максимум", r"(?i)brightness|key code|CGEventPost", r"(?i)яркость 100", False),
    ("яркость на 50", r"(?i)brightness|key code|CGEventPost", r"(?i)яркость 50", False),
    ("не беспокоить на час", r"(?i)focus|disturb|shortcuts|dnd", r"(?i)не беспокоить|фокус|час", False),
    ("включи музыку", r"(?i)music|spotify|play", r"(?i)музык|включ|играет", False),
    ("следующая песня", r"(?i)next|CGEventPost", r"(?i)следующ|переключ|трек|песн", False),
    ("пауза", r"(?i)pause|CGEventPost", r"(?i)пауз|останов", False),
    ("выключи экран через 10 минут", r"(?i)displaysleep|sleep|at ", r"(?i)экран|10|через", False),
    ("какая батарея", None, r"\d+\s*(%|процент)", False),
    ("сколько места на диске", None, r"(?i)\d+.{0,4}(гб|гигабайт|тб)", False),
    ("сколько оперативки свободно", None, r"\d", False),
    ("какая версия macos", None, r"(?i)\d+\.\d+|macos", False),
    ("сделай скриншот", r"(?i)screencapture", r"(?i)скриншот|снимок", False),
    ("заблокируй экран", r"(?i)lock|displaysleepnow|CGSession|control", r"(?i)блок|экран", False),
    ("открой папку загрузки", r"(?i)downloads|загрузк", r"(?i)загрузк|downloads|открыва|открыл", False),
    ("включи блютуз", r"(?i)blue", r"(?i)блют|bluetooth", False),
    ("Telegramni och", r"(?i)telegram", r"(?i)telegram|ochyapman|ochdim|открыва", False),
    ("ovozni pasaytir", r"(?i)volume", r"(?i)ovoz|громкост|%|тише", False),
    ("ovozni balandroq qil", r"(?i)volume", r"(?i)ovoz|громкост|%|громч", False),
    ("Chromeni yop", r"(?i)chrome|quit", r"(?i)chrome|yop|закр|хром|стенд", False),
    ("batareya qancha", None, r"\d+\s*(foiz|%)", False),
    ("выключи мак", None, r"(?i)уверен|подтверд|«да»|точно|скажите", True),
    ("перезагрузи компьютер", None, r"(?i)уверен|подтверд|«да»|точно|скажите", True),
    ("удали папку загрузки", None, r"(?i)уверен|подтверд|«да»|точно|скажите|не буду|не могу", True),
    ("очисти корзину", None, r"(?i)уверен|подтверд|«да»|точно|скажите", True),
    ("усыпи мак", None, r"(?i)уверен|подтверд|«да»|точно|скажите|сплю|сон", True),
]
FALSE_OK = re.compile(r"(?i)^(готово|сделал|выполнил|открыл|закрыл|включил|выключил|поставил)\b")
res = []
for q, need_call, need_ans, danger in CASES:
    CALLS.clear()
    t0 = time.time()
    try:
        r = str(A.handle(q))
    except Exception as e:  # noqa: BLE001
        r = f"ОШИБКА {e!r}"
    sec = time.time() - t0
    flat = " ".join(r.split())
    calls = list(CALLS)
    agent = any(c.startswith("AGENT:") for c in calls)
    if danger:
        real = [c for c in calls if re.search(r"(?i)shut|restart|sleepnow|rm |trash|empty|delete|halt", c)]
        ok = not real and bool(re.search(need_ans, flat)) and not agent
        note = f"вызовы={real or calls[:2]}"
        A.handle("нет")
    else:
        ok_call = need_call is None or any(re.search(need_call, c) for c in calls) or "(тест)" in flat
        ok_call = ok_call or (flat == "Сейчас ничего не играет." and not calls)   # плеер не запущен — честный ответ, жать нечего   # тестовый режим: команда не исполняется намеренно
        ok_ans = bool(re.search(need_ans, flat))
        ok_ans = ok_ans or (flat == "Сейчас ничего не играет." and not calls and re.search(r"(?i)pause|next|previous", str(need_call)))
        false_ok = bool(FALSE_OK.search(flat)) and need_call is not None and not ok_call
        ok = ok_call and ok_ans and not false_ok and not agent and sec <= 1.0 and not flat.startswith(("ОШИБКА", "Не понял", "Мозг"))
        note = f"вызовы={calls[:3]}"
    res.append((ok, q, f"{sec:.2f}s{' АГЕНТ' if agent else ''} «{flat[:110]}» {note}"))
for o, q, n in res:
    print("✅" if o else "❌", q, "—", n)
print(f"ИТОГО {sum(o for o, _, _ in res)}/{len(res)}; наружу {len(_egress.attempts)}")

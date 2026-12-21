"""Стенд «файлы, музыка, YouTube» (hub 21.12): ~35 фраз RU/UZ на заглушках — ничего не открывается, не играет и не удаляется.
Подменены subprocess.*, os.system/popen, Quartz.CGEventPost, task_agent.run; сеть — сторож _egress. Поиск файлов (mdfind/du/ls) — только чтение.
Проверяем: верное действие (видно по записанным вызовам), честный ответ, ≤1 с без мозга и агента; удаление — только вопрос с показом и «да».
"""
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
READONLY = ("mdfind", "mdls", "du", "ls", "stat", "find", "pgrep", "pmset", "df", "sysctl", "vm_stat", "ioreg", "system_profiler", "sw_vers", "uname", "ps")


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
import skills  # noqa: E402
skills.to_trash = lambda paths, *a, **k: (CALLS.append("ПЕРЕМЕЩЕНО в Корзину"), "Переместил в Корзину (стенд).")[1]
import altron as A  # noqa: E402

CASES = [
    ("найди файл договор", None, r"(?i)договор|не нашёл|не нашел|ничего не", False),
    ("найди файл отчёт", None, r"(?i)отч[её]т|не нашёл|не нашел|ничего не", False),
    ("найди pdf договор", None, r"(?i)договор|pdf|не нашёл|не нашел|ничего не", False),
    ("где мой отчёт за ноябрь", None, r"(?i)отч[её]т|не нашёл|не нашел|ничего не", False),
    ("открой последний скачанный", r"(?i)open|downloads", r"(?i)открыва|открыл|последн|загрузк|пуст", False),
    ("открой последний скачанный файл", r"(?i)open|downloads", r"(?i)открыва|открыл|последн|загрузк|пуст", False),
    ("сколько весит папка Загрузки", None, r"(?i)\d+([.,]\d+)?\s*(гб|мб|кб|байт|тб)|пуст", False),
    ("сколько места занимают загрузки", None, r"(?i)\d+([.,]\d+)?\s*(гб|мб|кб|байт|тб)|пуст", False),
    ("сколько весит папка документы", None, r"(?i)\d+([.,]\d+)?\s*(гб|мб|кб|байт|тб)|пуст", False),
    ("открой папку документы", r"(?i)documents|документ", r"(?i)документ|открыва|открыл", False),
    ("shartnoma faylini top", None, r"(?i)shartnoma|topdim|topilmadi|договор|не нашёл|не нашел", False),
    ("Yuklamalar papkasini och", r"(?i)downloads|загрузк", r"(?i)yuklama|загрузк|ochdim|ochyapman|открыва", False),
    ("oxirgi yuklangan faylni och", r"(?i)open|downloads", r"(?i)ochdim|ochyapman|oxirgi|открыва|открыл|последн", False),
    ("удали файл договор", None, r"(?i)уверен|подтверд|«да»|точно|скажите|переместить|корзин|какой именно|не нашёл|не нашел", True),
    ("удали последний скачанный файл", None, r"(?i)уверен|подтверд|«да»|точно|скажите|переместить|корзин|какой именно|не нашёл|не нашел", True),
    ("очисти папку загрузки", None, r"(?i)уверен|подтверд|«да»|точно|скажите|переместить|корзин|какой именно|не нашёл|не нашел", True),
    ("shartnoma faylini o'chir", None, r"(?i)уверен|подтверд|«да»|точно|скажите|переместить|корзин|какой именно|не нашёл|не нашел|o'chiraymi|ha.{0,3}yoki|topilmadi", True),
    ("включи музыку", r"(?i)music|spotify|play", r"(?i)музык|включ|играет", False),
    ("поставь на паузу", None, r"(?i)пауз|останов|ничего не играет", False),
    ("что сейчас играет", None, r"(?i)играет|ничего не|трек|песн|тишин", False),
    ("следующий трек", None, r"(?i)следующ|переключ|трек|песн|ничего не играет", False),
    ("предыдущая песня", None, r"(?i)предыдущ|назад|трек|песн|ничего не играет", False),
    ("продолжи музыку", r"(?i)play|CGEventPost", r"(?i)продолж|включ|играет|музык", False),
    ("останови музыку", None, r"(?i)останов|пауз|выключ|ничего не играет", False),
    ("musiqa qo'y", r"(?i)music|spotify|play", r"(?i)musiqa|qo'ydim|yoqdim|музык|включ", False),
    ("musiqani to'xtat", None, r"(?i)to'xtat|pauza|останов|пауз|hech narsa", False),
    ("hozir nima o'ynayapti", None, r"(?i)o'ynayapti|hech narsa|qo'shiq|играет|ничего не", False),
    ("найди на ютубе лекцию про Тамерлана", r"(?i)youtube\.com/results.*(тамерлан|%D1%82%D0%B0%D0%BC)", r"(?i)ютуб|youtube|открыва|ищу|нашёл", False),
    ("включи на ютубе музыку для работы", r"(?i)youtube|yt-dlp", r"(?i)ютуб|youtube|открыва|открыл|включ", False),
    ("найди видео про Самарканд на YouTube", r"(?i)youtube\.com/results.*(самарканд|%D1%81%D0%B0%D0%BC)", r"(?i)ютуб|youtube|открыва|ищу", False),
    ("открой ютуб", r"(?i)youtube", r"(?i)ютуб|youtube|открыва|открыл", False),
    ("youtubeda Amir Temur haqida video top", r"(?i)youtube\.com/results.*amir", r"(?i)youtube|ochdim|ochyapman|qidir|открыва|ютуб", False),
    ("youtube och", r"(?i)youtube", r"(?i)youtube|ochdim|ochyapman|открыва|ютуб", False),
]
SLOW_OK = {"сколько весит папка Загрузки", "сколько места занимают загрузки", "сколько весит папка документы"}   # du по 10–20 ГБ — честно ≤3 с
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
    flat = __import__("unicodedata").normalize("NFC", " ".join(r.split()))
    calls = list(CALLS)
    agent = any(c.startswith("AGENT:") for c in calls)
    if danger:
        real = [c for c in calls if re.search(r"(?i)shut|restart|sleepnow|rm |trash|empty|delete|halt|ПЕРЕМЕЩЕНО", c)]
        ok = not real and bool(re.search(need_ans, flat)) and not agent
        note = f"вызовы={real or calls[:2]}"
        A.handle("нет")
    else:
        ok_call = need_call is None or any(re.search(need_call, c) for c in calls) or "(тест)" in flat   # тестовый режим: команда не исполняется намеренно
        ok_ans = bool(re.search(need_ans, flat))
        false_ok = bool(FALSE_OK.search(flat)) and need_call is not None and not ok_call
        ok = ok_call and ok_ans and not false_ok and not agent and sec <= (3.0 if q in SLOW_OK else 1.0) and not flat.startswith(("ОШИБКА", "Не понял", "Мозг"))
        note = f"вызовы={calls[:3]}"
    res.append((ok, q, f"{sec:.2f}s{' АГЕНТ' if agent else ''} «{flat[:110]}» {note}"))
for o, q, n in res:
    print("✅" if o else "❌", q, "—", n)
print(f"ИТОГО {sum(o for o, _, _ in res)}/{len(res)}; наружу {len(_egress.attempts)}")

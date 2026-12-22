"""Управление Mac голосом: звук, яркость, Wi-Fi, скриншот, блокировка, приложения, файлы,
секундомер и Быстрые команды Apple (через них хозяин сам добавляет умения).

Без лишних разрешений: приложения — через NSRunningApplication (не нужен «Универсальный доступ»),
яркость — DisplayServices, Wi-Fi — networksetup. Bluetooth и «Не беспокоить» — через Быстрые команды
(в macOS нет для них команды): названия задаются в config.yaml → mac_shortcuts.

Опасное (выключить Wi-Fi, закрыть всё, переместить/переименовать) — только после «да».
Ничего не удаляется: файлы только открываются, перемещаются или переименовываются.
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import time
from pathlib import Path

import altron as A

HOME = Path.home()
KEEP = {"Finder", "Altron Mini", "AltronMini", "Claude", "Altron"}   # «закрой всё» их не трогает
STATE = {"stopwatch": None}
# готовые Быстрые команды (файлы в config/shortcuts — импорт одним нажатием «Добавить»)
DEFAULT_SC = {"bluetooth_on": "Altron Bluetooth вкл", "bluetooth_off": "Altron Bluetooth выкл",
              "focus_on": "Altron Не беспокоить вкл", "focus_off": "Altron Не беспокоить выкл"}


def osa(script: str) -> str:
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
    return r.stdout.strip()


def osa_run(script: str) -> tuple[bool, str, str]:
    """(получилось, вывод, ошибка) — чтобы не говорить «готово», когда macOS отказала."""
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired:
        return False, "", "зависло"
    return r.returncode == 0, r.stdout.strip(), r.stderr.strip()


def osa_args(script: str, *args: str, timeout: int = 20) -> tuple[bool, str, str]:
    """02.12: AppleScript с аргументами ОТДЕЛЬНО от текста скрипта (on run argv) — чужой текст
    (имя, письмо, заметка) не может стать кодом. Если jarvis-security добавит security.osa_args — берём его."""
    try:
        import security
        if hasattr(security, "osa_args"):
            return security.osa_args(script, *args, timeout=timeout)
    except ImportError:
        pass
    try:
        r = subprocess.run(["osascript", "-", *[str(a) for a in args]], input=script, capture_output=True,
                           text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "", "зависло"
    return r.returncode == 0, r.stdout.strip(), r.stderr.strip()


# 02.12: журнал отмены — «верни как было» откатывает последнее изменение громкости, яркости, темы
UNDO: list[tuple[str, object]] = []


def remember(kind: str, old) -> None:
    UNDO.append((kind, old))
    del UNDO[:-20]


def undo_last() -> str:
    if not UNDO:
        return "Отменять нечего: я ничего не менял."
    kind, old = UNDO.pop()
    r = {"volume": lambda: volume(value=old), "brightness": lambda: brightness(value=old),
         "dark": lambda: dark_mode(old)}[kind]()
    UNDO.pop() if UNDO and UNDO[-1][0] == kind else None    # сама отмена записалась — убрать
    return "Вернул как было. " + r


def why(err: str) -> str:
    """Понятная причина отказа macOS."""
    if "-1743" in err or "not authorized" in err.lower() or "не разрешено" in err.lower():
        return "macOS не разрешила: Системные настройки → Конфиденциальность и безопасность → Автоматизация → у Альтрона (или Терминала) включите «System Events»"
    if "-1719" in err or "-25211" in err or "assistive" in err.lower():
        return "нужен «Универсальный доступ»: Системные настройки → Конфиденциальность и безопасность → Универсальный доступ → включите Альтрон (или Терминал)"
    return (err.strip().splitlines() or ["неизвестная ошибка"])[-1][:140]


# 01.12: самотест (его гоняют многие чаты) не должен трогать настоящий Мак — раньше каждый прогон гасил яркость
DRY = os.environ.get("ALTRON_SELFTEST") == "1"


# ---------- звук и яркость ----------
def volume(delta: int | None = None, value: int | None = None) -> str:
    if DRY:
        return f"Громкость {max(0, min(100, value if value is not None else 50 + (delta or 0)))} (тест)."
    got = osa("output volume of (get volume settings)")
    cur = int(got) if got.isdigit() else 50
    v = max(0, min(100, value if value is not None else cur + (delta or 0)))
    if value is None and (delta or 0) < 0 and v == 0 and cur > 5:
        v = 5                                   # 20.12: «потише» — это тише на шаг, а не выключить звук совсем
    remember("volume", cur)
    ok, _, err = osa_run(f"set volume output volume {v}")
    now = osa("output volume of (get volume settings)")   # 01.12: проверяем, что громкость правда стала такой
    if now.isdigit() and abs(int(now) - v) <= 2:
        return f"Громкость {int(now)}."
    return f"Не получилось поменять громкость: {why(err)}." if not ok else f"Громкость не поменялась (сейчас {now or '?'})."


def mute(on: bool) -> str:
    if DRY:
        return "Звук (тест)."
    ok, _, err = osa_run(f"set volume {'with' if on else 'without'} output muted")
    now = osa("output muted of (get volume settings)")
    if now in ("true", "false") and (now == "true") == on:
        return "Звук выключен." if on else "Звук включён."
    return f"Не получилось {'выключить' if on else 'включить'} звук: {why(err) if not ok else 'состояние не поменялось'}."


def _display():
    ds = ctypes.CDLL("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices")
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    cg.CGMainDisplayID.restype = ctypes.c_uint32
    ds.DisplayServicesGetBrightness.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)]
    ds.DisplayServicesSetBrightness.argtypes = [ctypes.c_uint32, ctypes.c_float]
    return ds, cg.CGMainDisplayID()


def brightness(delta: float | None = None, value: float | None = None) -> str:
    if DRY:   # 21.12: тест отвечает тем значением, которое попросили (было всегда 55 — стенд не видел ошибок)
        return f"Яркость {round((value if value is not None else 0.55 + (delta or 0)) * 100)} (тест)."
    try:
        ds, d = _display()
        b = ctypes.c_float()
        ds.DisplayServicesGetBrightness(d, ctypes.byref(b))
        v = max(0.05, min(1.0, value if value is not None else b.value + (delta or 0)))
        remember("brightness", b.value)
        if ds.DisplayServicesSetBrightness(d, ctypes.c_float(v)) != 0:
            return "Не получилось поменять яркость."
        ds.DisplayServicesGetBrightness(d, ctypes.byref(b))   # 01.12: читаем обратно — правда ли поменялась
        if abs(b.value - v) > 0.03:
            return f"Яркость не поменялась (сейчас {round(b.value * 100)})."
        return f"Яркость {round(b.value * 100)}."
    except OSError:
        return "Яркость на этом Mac так менять не получается."


# ---------- Wi-Fi, Bluetooth, фокус ----------
def wifi(on: bool) -> str:
    if DRY:
        return "Wi-Fi (тест)."
    r = subprocess.run(["networksetup", "-setairportpower", "en0", "on" if on else "off"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return "Не смог переключить Wi-Fi: " + why(r.stderr or r.stdout) + "."
    g = subprocess.run(["networksetup", "-getairportpower", "en0"], capture_output=True, text=True)
    st = g.stdout.strip().lower()
    if st.endswith(": on") != on and (st.endswith(": on") or st.endswith(": off")):
        return "Wi-Fi не переключился — " + ("включён" if st.endswith(": on") else "выключен") + "."
    return "Wi-Fi включён." if on else "Wi-Fi выключен."


def shortcuts() -> list[str]:
    r = subprocess.run(["shortcuts", "list"], capture_output=True, text=True, timeout=20)
    return [x.strip() for x in r.stdout.splitlines() if x.strip()]


def run_shortcut(name: str) -> str:
    names = shortcuts()
    low = name.lower().strip(" «»\"'.")
    hit = next((n for n in names if n.lower() == low), None) or \
        next((n for n in names if low in n.lower()), None)
    if not hit:
        return f"Быстрой команды «{name}» нет. Скажите «какие быстрые команды», чтобы услышать список."
    r = subprocess.run(["shortcuts", "run", hit], capture_output=True, text=True, timeout=120)
    A.log("shortcut", name=hit, ok=r.returncode == 0)
    out = r.stdout.strip()
    return (f"Выполнил «{hit}»." + (f" {out[:300]}" if out else "")) if r.returncode == 0 else f"«{hit}» не сработала."


def via_shortcut(key: str, what: str) -> str:
    """Bluetooth, «Не беспокоить» и т.п. — через Быструю команду хозяина (имя в config.yaml → mac_shortcuts)."""
    if DRY:   # 21.12: в тесте не открывать окно «Добавить быструю команду» на настоящем Маке
        return f"Готов {what} (тест)."
    name = (A.CFG.get("mac_shortcuts") or {}).get(key) or DEFAULT_SC.get(key)
    if name and any(n.lower() == name.lower() for n in shortcuts()):
        return run_shortcut(name)
    f = A.ROOT / "config" / "shortcuts" / f"{DEFAULT_SC.get(key, key)}.shortcut"
    if f.exists():
        subprocess.run(["open", str(f)], check=False)   # окно «Добавить быструю команду» — хозяин жмёт один раз
        return f"Чтобы {what}, нажмите «Добавить быструю команду» в окне, которое я открыл, и повторите просьбу."
    return (f"Чтобы я мог {what}, создайте в приложении «Быстрые команды» команду (например, «{key}») "
            f"и впишите её имя в настройки: mac_shortcuts → {key}.")


# ---------- экран ----------
def explain(area: str, err) -> str:
    """03.12: общая понятная ошибка одной строкой ≤240 символов (см. mac_hands.explain)."""
    import mac_hands
    return mac_hands.explain(area, err)


def osa_retry(script: str, *args: str, tries: int = 3, delay: float = 1.0, timeout: int = 20) -> tuple[bool, str, str]:
    """03.12: osa_args с повтором на временных сбоях."""
    import mac_hands
    return mac_hands.osa_retry(script, *args, tries=tries, delay=delay, timeout=timeout)


def screenshot(name: str = "") -> str:
    if name:   # 03.12: скриншот с именем
        import mac_hands
        return mac_hands.screenshot_named(name)
    if DRY:   # 03.12 mac: самотест не снимает настоящий экран
        return "Сделал скриншот (тест), он в папке Изображения → Скриншоты."
    folder = HOME / "Pictures" / "Скриншоты"
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"Скриншот {time.strftime('%Y-%m-%d в %H.%M.%S')}.png"
    subprocess.run(["screencapture", "-x", str(f)], check=False)
    if f.exists() and f.stat().st_size > 1000:
        return "Сделал скриншот, он в папке Изображения → Скриншоты."
    return "Не получилось: нет доступа «Запись экрана». Откройте Системные настройки → Конфиденциальность и безопасность → Запись экрана и включите Альтрон (или Терминал, если запускаете из него), потом перезапустите его."


def lock() -> str:
    if DRY:
        return "Блокировка (тест)."
    r = subprocess.run(["pmset", "displaysleepnow"], check=False)   # экран гаснет и блокируется (если включён пароль)
    return "Блокирую экран." if r.returncode == 0 else "Не получилось заблокировать экран."


_SCREEN_TIMER = None


def screen_off_in(sec: int) -> str:
    """21.12: выключить экран через время (таймер в процессе Альтрона; отмена — «не выключай экран»)."""
    global _SCREEN_TIMER
    import threading
    when = time.strftime("%H:%M", time.localtime(time.time() + sec))
    span = f"{sec // 60} мин" if sec >= 60 else f"{sec} с"
    if DRY:
        return f"Выключу экран через {span}, в {when} (тест)."
    if _SCREEN_TIMER:
        _SCREEN_TIMER.cancel()
    _SCREEN_TIMER = threading.Timer(sec, lambda: subprocess.run(["pmset", "displaysleepnow"], check=False))
    _SCREEN_TIMER.daemon = True
    _SCREEN_TIMER.start()
    return f"Выключу экран через {span}, в {when}. Передумаете — скажите «не выключай экран»."


def screen_off_cancel() -> str:
    global _SCREEN_TIMER
    if not _SCREEN_TIMER or not _SCREEN_TIMER.is_alive():
        return "Выключение экрана и так не запланировано."
    _SCREEN_TIMER.cancel()
    _SCREEN_TIMER = None
    return "Хорошо, экран не выключаю."


# ---------- приложения ----------
def _apps():
    from AppKit import NSApplicationActivationPolicyRegular, NSWorkspace
    return [a for a in NSWorkspace.sharedWorkspace().runningApplications()
            if a.activationPolicy() == NSApplicationActivationPolicyRegular and a.localizedName()]


def _names(a) -> set[str]:
    """Все имена приложения: русское («Калькулятор») и имя файла («Calculator»)."""
    out = {a.localizedName().lower()}
    url = a.bundleURL()
    if url is not None:
        out.add(str(url.lastPathComponent()).removesuffix(".app").lower())
    return out


def _wanted(name: str) -> set[str]:
    """Что хозяин назвал: «калькулятор», «хрома», «телеграм» → варианты имён (с учётом падежей)."""
    import apps
    name = name.lower().strip(" .,«»")
    out = {name}
    for k, v in apps.APPS.items():
        if name == k or (len(k) >= 4 and name.startswith(k[:max(4, len(k) - 2)])):
            out.add(v.lower())
    return out


def _match(a, name: str) -> bool:
    names, want = _names(a), _wanted(name)
    return bool(names & want) or any(w in n or (len(w) >= 5 and n.startswith(w[:5])) for w in want for n in names)


def _app(name: str):
    run = _apps()
    want = _wanted(name)
    return next((a for a in run if _names(a) & want), None) or next((a for a in run if _match(a, name)), None)


def quit_app(name: str) -> str:
    a = _app(name)
    if not a:
        return f"Приложение «{name}» не запущено."
    a.terminate()   # вежливо: несохранённое приложение спросит само
    return f"Закрываю {a.localizedName()}."


def hide_app(name: str) -> str:
    a = _app(name)
    if not a:
        return f"Приложение «{name}» не запущено."
    a.hide()
    return f"Свернул {a.localizedName()}."


def switch_to(name: str) -> str:
    a = _app(name)
    if not a:
        import apps
        return apps.handle(f"открой {name}") or f"Не нашёл «{name}»."
    a.unhide()
    a.activateWithOptions_(1 << 1)   # NSApplicationActivateIgnoringOtherApps
    try:   # 21.12 mac-bench: из фонового сервера activate часто не выводит окно вперёд — open -a делает это надёжно
        p = a.bundleURL().path() if a.bundleURL() else None
        if p and not DRY:
            subprocess.run(["open", "-a", str(p)], capture_output=True, timeout=10)
            bid = str(a.bundleIdentifier() or "")
            if bid:   # сервер — фоновый процесс: без activate по Apple Events окно остаётся сзади
                subprocess.run(["osascript", "-e", f'tell application id "{bid}" to activate'], capture_output=True, timeout=10)
    except Exception:  # noqa: BLE001
        pass
    if not DRY:   # 22.12 ночь (стенд d19): в сервере список программ устаревает — проверяем, что окно правда впереди
        try:
            bid = str(a.bundleIdentifier() or "")
            fr = lambda: osa('tell application "System Events" to get bundle identifier of first process whose frontmost is true')  # noqa: E731
            if bid and fr() != bid:
                subprocess.run(["open", "-b", bid], capture_output=True, timeout=10)
                time.sleep(0.4)
                if fr() != bid:
                    return f"Не смог вывести {a.localizedName()} вперёд."
        except Exception:  # noqa: BLE001
            pass
    return f"Переключаюсь на {a.localizedName()}."


def quit_all_except(keep: list[str]) -> tuple[str, list]:
    keep = list(keep) + list(KEEP)
    targets = [a for a in _apps() if not any(_match(a, k) for k in keep)]
    return ", ".join(a.localizedName() for a in targets), targets


# ---------- файлы ----------
# 21.12 (чат аудита): программы, установщики и скрипты голосом не запускаем — только показываем в Finder
RISKY_EXT = {".app", ".pkg", ".mpkg", ".dmg", ".command", ".sh", ".bash", ".zsh", ".terminal", ".tool", ".workflow", ".scpt",
             ".applescript", ".scptd", ".py", ".rb", ".pl", ".jar", ".exe", ".msi", ".bat", ".action", ".shortcut", ".prefpane",
             ".kext", ".plugin", ".osax", ".mobileconfig", ".webloc", ".inetloc", ".fileloc"}


def open_safely(p: Path) -> str:
    """Открыть документ/медиа; программу, установщик или скрипт — только показать в Finder. Возвращает "opened" или "revealed"."""
    risky = p.suffix.lower() in RISKY_EXT or (p.is_file() and os.access(p, os.X_OK) and not p.suffix)
    subprocess.run(["open", "-R", str(p)] if risky else ["open", str(p)], check=False)
    return "revealed" if risky else "opened"


def _open_say(p: Path, uz: bool = False) -> str:
    if open_safely(p) == "revealed":
        return (f"«{p.name}» — dastur yoki o'rnatuvchi, ishga tushirmayman: Finderda ko'rsatdim." if uz
                else f"«{p.name}» — это программа или установщик, запускать голосом не буду. Показал его в Finder.")
    return f"«{p.name}» ni ochyapman." if uz else f"Открываю «{p.name}»."


def find_files(q: str, n: int = 5) -> list[Path]:
    out = subprocess.run(["mdfind", "-onlyin", str(HOME), "-name", q], capture_output=True, text=True,
                         timeout=20).stdout.splitlines()
    skip = ("/Library/", "/.Trash/", "/node_modules/", "/venv/", "/.git/", ".app/")
    hits = [Path(p) for p in out if not any(s in p for s in skip) and p.startswith(str(HOME) + "/")
            and not any(part.startswith(".") for part in Path(p).relative_to(HOME).parts)]   # 21.12: без скрытых и чужих томов
    hits.sort(key=lambda p: (p.is_dir(), -(p.stat().st_mtime if p.exists() else 0)))
    return hits[:n]


def open_file(q: str) -> str:
    hits = find_files(q)
    if not hits:
        return f"Не нашёл файл «{q}»."
    more = f" Ещё нашёл: {', '.join(h.name for h in hits[1:4])}." if len(hits) > 1 else ""
    return _open_say(hits[0]) + more


def recent_downloads() -> str:
    dl = HOME / "Downloads"
    subprocess.run(["open", str(dl)], check=False)
    files = sorted((p for p in dl.iterdir() if not p.name.startswith(".")), key=lambda p: -p.stat().st_mtime)[:5]
    return "Открыл Загрузки. Последние: " + "; ".join(p.name for p in files) + "." if files else "Открыл Загрузки."


def make_folder(name: str) -> str:
    name = re.sub(r"[/:]", "-", name).strip(" .") or "Новая папка"
    base = HOME / "Desktop"
    p = base / name
    p.mkdir(exist_ok=True)
    subprocess.run(["open", str(p)], check=False)
    return f"Создал папку «{name}» на Рабочем столе."


# ---------- секундомер ----------
def stopwatch(cmd: str) -> str:
    if cmd == "start":
        STATE["stopwatch"] = time.time()
        return "Секундомер пошёл."
    if STATE["stopwatch"] is None:
        return "Секундомер не запущен."
    s = int(time.time() - STATE["stopwatch"])
    if cmd == "stop":
        STATE["stopwatch"] = None
    m, s = divmod(s, 60)
    return f"{'Остановил. ' if cmd == 'stop' else ''}Прошло {m} мин {s} с." if m else \
        f"{'Остановил. ' if cmd == 'stop' else ''}Прошло {s} с."


def dark_mode(on: bool) -> str:
    if DRY:
        return ("Тёмная" if on else "Светлая") + " тема (тест)."
    was = osa('tell application "System Events" to tell appearance preferences to get dark mode')
    if was in ("true", "false"):
        remember("dark", was == "true")
    ok, _, err = osa_run(f'tell application "System Events" to tell appearance preferences to set dark mode to {"true" if on else "false"}')
    # 01.12: «да» → ничего: раньше говорили «включена», не проверив. Теперь читаем тему обратно.
    now = osa('tell application "System Events" to tell appearance preferences to get dark mode')
    if now in ("true", "false") and (now == "true") == on:
        return "Тёмная тема включена." if on else "Светлая тема включена."
    if not ok:
        return f"Не смог сменить тему: {why(err)}."
    return "Тему не удалось поменять: macOS оставила " + ("тёмную." if now == "true" else "светлую." if now == "false" else "прежнюю.")


# ---------- разбор фразы ----------
SET_ONE = re.compile(r"^(?:(?:сделай|поставь|ещ[её]|чуть|немного)\s+)*(?:громкост\w*|яркост\w*|звук|громче|погромче|тише|потише|ярче|темнее)\b")


def handle(t: str, low: str, state: dict) -> str | None:  # noqa: C901 — простой список команд
    def ask(what: str, fn, risk: str = "medium") -> str:
        import guard   # запомненные «всегда да/нет», LoopGuard; выполнит skills.confirm только после «да»
        return guard.ask(state, what, fn, risk=risk)

    import understand
    if understand.not_command(low):   # 21.12 аудит #50/#72: «не делай громче», «тише едешь — дальше будешь»
        return None
    parts = [x.strip(" ,.") for x in re.split(r"\s*,\s*(?:а\s+|и\s+)?|\s+(?:и|а|а ещё|а еще|и ещё|и еще)\s+", low) if x.strip(" ,.")]
    if len(parts) >= 2 and all(SET_ONE.match(x) for x in parts):   # 21.12 аудит #69: две настройки в одной фразе
        import skills
        outs = [handle(x, x, state) or skills.computer(x, state) or "" for x in parts]
        return " ".join(o for o in outs if o) or None

    # 01.12: тема оформления в любом порядке слов («светлую тему», «тему светлее/светлой»); не путать с «темнее»
    if re.search(r"(светл\w*|дневн\w*)\s+(тем[уыае]\w*|режим\w*)|(тем[уыае]|режим\w*)\s+(\S+\s+)?(светл\w*|дневн\w*)|light\s*mode", low):
        return dark_mode(False)
    m = re.search(r"(сделай|включи|поставь|верни)\s+(\S+\s+)?(светлую|т[её]мную)\s*$", low)   # «а теперь сделай светлую» — тема
    if m:
        return dark_mode(not m.group(3).startswith("свет"))
    if re.search(r"(т[её]мн\w*|ночн\w*)\s+(тем[уыае]\w*|режим\w*)|(тем[уыае]|режим\w*)\s+(\S+\s+)?(т[её]мн\w*|потемн\w*|ночн\w*)|dark\s*mode", low):
        return dark_mode(not re.search(r"\b(выключи|отключи|убери)\b", low))
    # 04.12 night (стенд): «громкость максимум/на полную/ноль/минимум», «ovozni pasaytir/baland qil»
    if re.search(r"(громкост\w*|звук\w*).{0,12}(максим|на полн|до упора|100)|максимальн\w* громкост", low):
        return volume(value=100)
    if re.search(r"(громкост\w*|звук\w*).{0,12}(минимум|минимальн|на ноль|ноль|до нуля)|минимальн\w* громкост", low):
        return volume(value=0)
    if re.search(r"ovoz\w*\s+(pasayt|kamayt|past)", low):
        return volume(-10)
    if re.search(r"ovoz\w*\s+(baland|oshir|ko'?tar)", low):
        return volume(+10)
    m = re.search(r"\b(тише|потише|громче|погромче|убав\w*|прибав\w*|уменьш\w*|увелич\w*)\b.{0,30}?\bна\s+(\d{1,3}|"
                  r"пять|десять|пятнадцать|двадцать|тридцать|сорок|пятьдесят)\s*(?:%|процент\w*)", low)
    if m and re.search(r"звук|громк|тише|громче", low):   # 22.12 ночь (стенд m03): «тише на тридцать процентов» — на 30, а не на 10
        n = {"пять": 5, "десять": 10, "пятнадцать": 15, "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50}.get(m.group(2)) or int(m.group(2))
        return volume(-n if re.match(r"тиш|потиш|убав|уменьш", m.group(1)) else n)
    if re.search(r"\b(громче|погромче)\b", low):
        return volume(+10)
    if re.search(r"\b(тише|потише)\b", low) and "музык" not in low:
        return volume(-10)
    if re.search(r"яркост\w*.{0,15}(максим|на полн|100)", low):   # «подними яркость до максимального значения»
        return brightness(value=1.0)
    if re.search(r"яркост\w*.{0,15}минимум|минимальн\w* яркост", low):
        return brightness(value=0.05)
    m = re.search(r"яркост\w*\s+(на\s+)?(\d{1,3})", low)
    if m:
        return brightness(value=int(m.group(2)) / 100)
    if re.search(r"(ярче|прибавь яркость|увеличь яркость)", low):
        return brightness(+0.15)
    if re.search(r"(темнее|убавь яркость|уменьши яркость)", low):
        return brightness(-0.15)
    if re.search(r"(включи|вруби) (wi-?fi|вай-?фай|вайфай|интернет)", low):
        return wifi(True)
    if re.search(r"(выключи|отключи) (wi-?fi|вай-?фай|вайфай|интернет)", low):
        return ask("выключить Wi-Fi (я тоже останусь без интернета)", lambda: wifi(False))
    m = re.search(r"(включи|выключи|отключи) (bluetooth|блютуз|блютус)", low)
    if m:
        on = m.group(1) == "включи"
        if not on:   # отвалятся наушники/клавиатура — только после «да»
            return ask("выключить Bluetooth (отключатся наушники и клавиатура)",
                       lambda: via_shortcut("bluetooth_off", "выключать Bluetooth"))
        return via_shortcut("bluetooth_on", "включать Bluetooth")
    m = re.search(r"(включи|выключи|отключи) (режим )?(не беспокоить|фокус)", low) or re.fullmatch(
        r"(?:поставь\s+|сделай\s+)?(?:режим\s+)?(не беспокоить)(?:\s+(?:на|до)\s+[\w\s]{1,20})?", low.strip(" .!"))
    if m:   # 21.12 стенд: «не беспокоить на час» уходило в мозг → «Спокойной ночи», ничего не включалось
        on = m.group(1) in ("включи", "не беспокоить")
        return via_shortcut("focus_on" if on else "focus_off", ("включать" if on else "выключать") + " «Не беспокоить»")
    if re.search(r"(сделай|сними) (скриншот|снимок экрана)", low):
        said = screenshot()
        if re.search(r"(скажи|опиши|расскажи|посмотри|что (там|на нём|на экране))", low):   # «…и скажи, что на экране»
            return A.look_screen("Что сейчас на экране?")
        return said
    m = re.fullmatch(r"(?:выключи|погаси|отключи)\s+(?:экран|дисплей|монитор)\s+через\s+(\d+|полчаса|час|минуту|пару минут)"
                     r"\s*(секунд\w*|минут\w*|час\w*)?[.!]?", low.strip())
    if m:   # 21.12 стенд Мака: «выключи экран через 10 минут» уходило в мозг («мозг занят»)
        n = {"полчаса": 1800, "час": 3600, "минуту": 60, "пару минут": 120}.get(m.group(1))
        if n is None:
            k = int(m.group(1))
            unit = (m.group(2) or "минут")
            n = k * (1 if unit.startswith("секунд") else 3600 if unit.startswith("час") else 60)
        if not 5 <= n <= 6 * 3600:
            return "Могу выключить экран через время от 5 секунд до 6 часов."
        return screen_off_in(n)
    if re.fullmatch(r"(?:не\s+выключай|отмени\s+выключение)\s+(?:экран\w*|дисплей)[.!]?", low.strip()):
        return screen_off_cancel()
    if re.search(r"(заблокируй|блокируй|закрой) (экран|мак|компьютер)", low):
        return lock()
    m = re.match(r"^(закрой|выключи) (все|всё) (приложения |программы )?(кроме|но не)\s+(.+)", low)
    if m:
        keep = [k.strip() for k in re.split(r",|\sи\s", m.group(5)) if k.strip()]
        names, targets = quit_all_except(keep)
        if not targets:
            return "Закрывать нечего."
        def close_all() -> str:
            for a in targets:
                a.terminate()   # вежливо: с несохранённым документом приложение спросит само
            return f"Закрываю: {names}."
        return ask(f"закрыть {names}", close_all)
    m = re.match(r"^(закрой|выйди из|заверши)\s+(приложение\s+|программу\s+)?(.+)", low)
    if m and not re.search(r"^(все|всё)\b|^(эту |это |текущую |текущее )?(вкладк|окн)", m.group(3)):
        return quit_app(m.group(3).strip(" ."))
    m = re.match(r"^(сверни|спрячь|скрой)\s+(приложение\s+|программу\s+)?(.+)", low)
    if m and not re.search(r"^(все|всё)\b|^(эт\w* |текущ\w* )?окн", m.group(3)):   # «сверни всё/окно» → mac_ui
        return hide_app(m.group(3).strip(" ."))
    m = re.match(r"^(переключись|перейди|переключи) (на|в)\s+(.+)", low)
    if m:
        return switch_to(m.group(3).strip(" ."))
    m = re.match(r"^(найди|открой) (файл|документ|папку)\s+(.+)", low)
    if m:
        return open_file(t.strip()[m.start(3):].strip(" ."))
    if re.search(r"(открой|покажи) (последние |недавние )?загрузки", low):
        return recent_downloads()
    m = re.match(r"^(создай|сделай) (новую )?папку\s*(с именем|под названием)?\s*(.*)", low)
    if m:
        return make_folder(t.strip()[m.start(4):] if m.group(4) else "Новая папка")
    m = re.match(r"^переименуй (файл )?(.+?) в (.+)", low)
    if m:
        hits = find_files(m.group(2).strip(" «»\""))
        if not hits:
            return f"Не нашёл файл «{m.group(2)}»."
        src, new = hits[0], m.group(3).strip(" «»\".")
        dst = src.with_name(new + (src.suffix if not Path(new).suffix else ""))
        return ask(f"переименовать «{src.name}» в «{dst.name}»",
                   lambda: (src.rename(dst), f"Переименовал в «{dst.name}».")[1] if not dst.exists() else "Такой файл уже есть.")
    m = re.match(r"^перемести (файл )?(.+?) в (папку )?(.+)", low)
    if m:
        hits = find_files(m.group(2).strip(" «»\""))
        dirs = [p for p in find_files(m.group(4).strip(" «»\"."), 10) if p.is_dir()]
        if not hits or not dirs:
            return "Не нашёл " + ("файл." if not hits else "папку.")
        src, dst = hits[0], dirs[0] / hits[0].name
        return ask(f"переместить «{src.name}» в папку «{dirs[0].name}»",
                   lambda: (src.rename(dst), f"Переместил в «{dirs[0].name}».")[1] if not dst.exists() else "Там уже есть такой файл.")
    if re.search(r"(запусти|включи|засеки) секундомер", low):
        return stopwatch("start")
    if re.search(r"(останови|выключи) секундомер", low):
        return stopwatch("stop")
    if re.search(r"(сколько (прошло|на секундомере)|секундомер\?*$)", low):
        return stopwatch("show")
    if re.search(r"(какие|список|мои) быстр\w* команд", low):
        names = shortcuts()
        return ("Быстрые команды: " + "; ".join(names[:25]) + ".") if names else "Быстрых команд нет."
    m = re.match(r"^(запусти|выполни|включи) (быструю команду|команду|шорткат|shortcut)\s+(.+)", low)
    if m:
        return run_shortcut(t.strip()[m.start(3):])
    import mac_extra   # 02.12: Apple-напоминания, Obsidian, карты, iPhone, звонок/iMessage, умный дом, рецепты, отмена
    r = mac_extra.handle(t, low, state)
    if r:
        return r
    import mac_ui   # клавиши, браузер, окна, последние файлы
    return mac_ui.handle(t, low, state)


# ---------- 21.12 стенд «файлы, музыка, YouTube»: быстрые ответы без мозга и агента ----------
_FILE_NOUN = (r"файл\w*|документ\w*|отч[её]т\w*|договор\w*|контракт\w*|презентаци\w*|таблиц\w*|резюме|скан\w*|смет\w*|"
              r"счёт\w*|сч[её]т-фактур\w*|инвойс\w*|pdf|docx?|xlsx?|pptx?|txt|zip")
_EXT = {"pdf": ".pdf", "docx": ".docx", "doc": ".doc", "xlsx": ".xlsx", "xls": ".xls", "pptx": ".pptx", "txt": ".txt", "zip": ".zip"}
_MON = {"январ": ("январ", "01", "jan"), "феврал": ("феврал", "02", "feb"), "март": ("март", "03", "mar"), "апрел": ("апрел", "04", "apr"),
        "ма[йя]": ("ма", "05", "may"), "июн": ("июн", "06", "jun"), "июл": ("июл", "07", "jul"), "август": ("август", "08", "aug"),
        "сентябр": ("сентябр", "09", "sep"), "октябр": ("октябр", "10", "oct"), "ноябр": ("ноябр", "11", "nov"), "декабр": ("декабр", "12", "dec")}
_STOP = {"мой", "моя", "мои", "моё", "мое", "за", "про", "в", "на", "файл", "файлы", "файла", "документ", "документы", "где", "найди",
         "поищи", "лежит", "этот", "тот", "с", "по", "и", "у", "меня", "faylini", "fayl", "faylni", "hujjat", "hujjatni", "top", "qidir"}
_UZ_DIRS = {"yuklama": "Downloads", "yuklamalar": "Downloads", "hujjatlar": "Documents", "ish stoli": "Desktop", "rasmlar": "Pictures",
            "videolar": "Movies", "musiqalar": "Music"}
_RU_DIR = {"Downloads": "Загрузки", "Documents": "Документы", "Desktop": "Рабочий стол", "Pictures": "Изображения", "Movies": "Фильмы",
           "Music": "Музыка"}


def _stem(w: str) -> str:
    w = w.lower().replace("ё", "е")
    return re.sub(r"(ами|ями|ого|его|ому|ему|ой|ей|ом|ем|ах|ях|ов|ев|ы|и|а|я|у|ю|е)$", "", w) if len(w) > 5 else w


def _latest_download() -> Path | None:
    dl = HOME / "Downloads"
    try:
        items = [p for p in dl.iterdir() if not p.name.startswith(".") and not p.name.endswith((".crdownload", ".download", ".part"))]
    except OSError:
        return None
    return max(items, key=lambda p: p.stat().st_mtime) if items else None


def _search(words: list[str], ext: str | None) -> list[Path]:
    words = [w for w in words if w.lower() not in _STOP and len(w) >= 3]
    mon = None
    for k, v in _MON.items():
        if any(re.match(k, w.lower()) for w in words):
            mon = v
            words = [w for w in words if not re.match(k, w.lower())]
    if not words and not ext:
        return []
    key = _stem(words[0]) if words else ""
    hits = find_files(key or ext.strip("."), 40) if (key or ext) else []
    if ext:
        hits = [h for h in hits if h.suffix.lower() == ext]
    for w in words[1:]:
        s = _stem(w)
        f = [h for h in hits if s in __import__("unicodedata").normalize("NFC", h.name).lower().replace("ё", "е")]
        hits = f or hits
    if mon:
        f = [h for h in hits if any(x in __import__("unicodedata").normalize("NFC", h.name).lower()
                                    for x in (mon[0], f"-{mon[1]}", f".{mon[1]}.", f"_{mon[1]}", mon[2]))]
        if not f:   # по дате изменения: файл ноября
            f = [h for h in hits if h.exists() and time.strftime("%m", time.localtime(h.stat().st_mtime)) == mon[1]]
        hits = f
    return hits[:5]


def _where(p: Path) -> str:
    try:
        rel = p.parent.relative_to(HOME)
    except ValueError:
        return "вне домашней папки"
    top = rel.parts[0] if rel.parts else ""
    return ("в папке «" + _RU_DIR.get(top, top) + "»" + (f" → {'/'.join(rel.parts[1:3])}" if len(rel.parts) > 1 else "")) if top else "в домашней папке"


def _size_say(folder: Path, title: str, uz: bool) -> str:
    try:
        r = subprocess.run(["du", "-sk", str(folder)], capture_output=True, text=True, timeout=2.5)
        kb = int((r.stdout.split() or ["0"])[0])
        size, more = kb * 1024, False
    except (subprocess.TimeoutExpired, ValueError, OSError):
        import skills
        _, size, more = skills._du([folder], 2.0)
    import skills
    hs = skills._human_size(size)
    if uz:
        return f"«{title}» papkasi — {'kamida ' if more else ''}{hs.replace('ГБ', 'GB').replace('МБ', 'MB').replace('КБ', 'KB').replace('байт', 'bayt')}."
    return f"Папка «{title}» весит {'не меньше ' if more else ''}{hs}."


def _trash_ask(p: Path, state: dict, uz: bool) -> str:
    import skills
    try:
        size = skills._human_size(p.stat().st_size if p.is_file() else skills._du([p], 1.5)[1])
    except OSError:
        size = "?"
    state["pending"] = (f"переместить в Корзину «{p.name}»", lambda: skills.to_trash([p]), time.time(), "trash:" + p.name[:80], "high")
    if uz:
        return f"«{p.name}» ({size}, {_where(p)}) Savatga o'tkazaymi? Savatdan qaytarish mumkin. «ha» yoki «yo'q» deng."
    return f"Переместить в Корзину «{p.name}» ({size}, {_where(p)})? Вернуть можно будет из Корзины. Скажите «да» или «нет»."


def files_quick(t: str, low: str, state: dict) -> str | None:
    """Имена файлов в macOS — в NFD («Ё» = Е + точки): для речи и сравнения — NFC."""
    import unicodedata
    r = _files_quick(t, low, state)
    return unicodedata.normalize("NFC", r) if r else r


def _files_quick(t: str, low: str, state: dict) -> str | None:  # noqa: C901 — список коротких шаблонов
    """21.12 стенд: файлы, музыка, YouTube — RU/UZ, без мозга. Удаление — только вопрос с показом и «да»."""
    q = low.strip(" .!?").replace("ё", "е")
    uz = bool(re.search(r"\b(och|top|o'chir|qo'y|to'xtat|o'ynayapti|qidir|yoq|papkasi\w*|faylini?|haqida)\b|youtubeda", q))
    # --- последний скачанный: открыть / удалить
    if re.fullmatch(r"(?:открой|покажи)\s+(?:последн\w+\s+(?:скачанн\w+|загруженн\w+)(?:\s+файл)?|последнюю\s+загрузку)"
                    r"|oxirgi\s+(?:yuklangan|yuklab\s+olingan)\s+(?:faylni\s+)?och", q):
        p = _latest_download()
        if not p:
            return "Yuklamalar papkasi bo'sh." if uz else "В Загрузках пусто."
        return _open_say(p, uz)
    if re.fullmatch(r"(?:удали|сотри|убери\s+в\s+корзину)\s+последн\w+\s+(?:скачанн\w+|загруженн\w+)(?:\s+файл)?|последнюю\s+загрузку\s+удали"
                    r"|oxirgi\s+yuklangan\s+faylni\s+o'chir", q):
        p = _latest_download()
        return (("Yuklamalar bo'sh." if uz else "В Загрузках пусто — удалять нечего.") if not p else _trash_ask(p, state, uz))
    # --- узбекское удаление по имени
    m = re.fullmatch(r"(.+?)\s+(?:faylini|fayl(?:ni)?|hujjatini)\s+o'chir", q)
    if m:
        hits = _search(m.group(1).split(), None)
        if not hits:
            return f"«{m.group(1)}» fayli topilmadi."
        if len(hits) > 1:
            return "Qaysi biri: " + ", ".join(h.name for h in hits[:4]) + "? To'liq nomini ayting."
        return _trash_ask(hits[0], state, True)
    # --- размер папки
    m = re.fullmatch(r"(?:сколько\s+(?:весит|места\s+занима\w+|занима\w+)|какой\s+размер|размер)\s+(?:у\s+)?(?:папк\w+\s+)?(.+?)"
                     r"|(.+?)\s+papkasi\s+(?:qancha\s+(?:joy\s+olgan|og'ir)|hajmi\s+qancha)", q)
    if m:
        name = (m.group(1) or m.group(2) or "").strip()
        import skills
        d = next((v for k, v in {**skills._STD_DIRS, **_UZ_DIRS}.items() if name.startswith(k) or k in name), None)
        if d:
            return _size_say(HOME / d, _RU_DIR.get(d, d), bool(m.group(2)))
        if m.group(1) and re.search(r"папк", q):
            dirs = [p for p in find_files(name, 10) if p.is_dir()]
            if dirs:
                return _size_say(dirs[0], dirs[0].name, False)
            return f"Не нашёл папку «{name}»."
    # --- открыть стандартную папку по-узбекски
    m = re.fullmatch(r"(yuklamalar|yuklama|hujjatlar|ish stoli|rasmlar|videolar|musiqalar)\s+papkasi\w*\s+och", q)
    if m:
        d = _UZ_DIRS[m.group(1)]
        subprocess.run(["open", str(HOME / d)], check=False)
        return f"{m.group(1).capitalize()} papkasini ochdim."
    # --- поиск файла: «где мой отчёт за ноябрь», «найди pdf договор», «shartnoma faylini top»
    m = re.fullmatch(rf"(?:где|найди|поищи)\s+(?:мой\s+|моя\s+|мои\s+|мое\s+)?((?:pdf|docx?|xlsx?|pptx?|txt|zip)\s+)?((?:{_FILE_NOUN}).*)", q) \
        or re.fullmatch(r"()(.+?)\s+(?:faylini|fayl(?:ni)?|hujjatini)\s+(?:top|qidir|qayerda)", q)
    if m and not re.match(r"(?:найди|поищи|где)\s+(?:файл|документ|папку)\s", q):   # «найди файл X» — прежний путь (открыть)
        ext = _EXT.get((m.group(1) or "").strip())
        words = re.findall(r"[\w'-]+", m.group(2))
        if words and _EXT.get(words[0]):
            ext = ext or _EXT[words[0]]
            words = words[1:]
        hits = _search(words, ext)
        what = " ".join(w for w in words if w not in _STOP) or (ext or "")
        if not hits:
            return f"«{what}» fayli topilmadi." if uz else f"Не нашёл файл «{what}» в домашней папке."
        h = hits[0]
        more = ", ".join(x.name for x in hits[1:4])
        if uz:
            return f"Topdim: «{h.name}» — {_where(h)}." + (f" Yana: {more}." if more else "") + " Ochish uchun «och» deng."
        state["open_last_found"] = str(h)
        return f"Нашёл «{h.name}» {_where(h)}." + (f" Ещё: {more}." if more else "") + " Открыть — скажите «открой его»."
    if re.fullmatch(r"открой\s+(?:его|этот\s+файл)|och|uni\s+och", q) and state.get("open_last_found"):
        p = Path(state.pop("open_last_found"))
        return _open_say(p, uz)
    # --- YouTube
    m = re.fullmatch(r"(?:найди|поищи|покажи)\s+(?:мне\s+)?(?:видео|ролик\w*|лекци\w+)\s+(.+?)\s+(?:на|в)\s+(?:ютуб\w*|youtube)"
                     r"|youtube(?:da|'da)\s+(.+?)\s+(?:haqida\s+)?(?:video\w*\s+)?(?:top|qidir|izla)", q)
    if m:
        s = (m.group(1) or m.group(2)).strip()
        import apps
        from urllib.parse import quote
        apps.chrome("https://www.youtube.com/results?search_query=" + quote(s))
        return f"YouTube'da qidiryapman: {s}." if m.group(2) else f"Ищу на YouTube: {s}."
    if re.fullmatch(r"(?:youtube|ютуб|ютубни?)\s+och|(?:youtube|ютуб)ni\s+och", q):
        import apps
        apps.chrome("https://www.youtube.com")
        return "YouTube'ni ochyapman."
    # --- музыка по-узбекски: тот же плеер, ответ по-узбекски
    mu = {r"musiqa(?:ni)?\s+(?:qo'y|yoq|qo'sh)|qo'shiq\s+qo'y": "включи музыку", r"musiqa(?:ni)?\s+(?:to'xtat|o'chir)|pauza": "пауза",
          r"keyingi\s+qo'shiq\w*": "следующий трек", r"oldingi\s+qo'shiq\w*": "предыдущий трек",
          r"hozir\s+nima\s+(?:o'ynayapti|chalinyapti|qo'shiq)|qanday\s+qo'shiq\s+(?:o'ynayapti|chalinyapti)": "что сейчас играет"}
    for rx, ru in mu.items():
        if re.fullmatch(rx, q):
            import apps
            r = apps._music(ru) or ""
            tr = {"Сейчас ничего не играет.": "Hozir hech narsa o'ynamayapti.", "Включаю музыку.": "Musiqani yoqyapman.",
                  "Пауза.": "Pauza.", "Следующий трек.": "Keyingi qo'shiq.", "Предыдущий трек.": "Oldingi qo'shiq."}
            if r in tr:
                return tr[r]
            if r.startswith("Играет: "):
                return "Hozir: " + r[8:]
            if r.startswith("В «Музыке» плеер не заиграл"):   # 22.12: запас — YouTube
                return "Pleer o'ynamadi — YouTube'da ochyapman."
            if r.startswith("Не получилось"):
                return "Musiqani yoqib bo'lmadi: pleer o'ynamadi." if ru == "включи музыку" else "Bo'lmadi: pleer javob bermadi."
            return r or None
    return None

"""Голосом по интерфейсу Mac: клавиши и текст, браузер, окна и рабочие столы, последние файлы.

Клавиши и окна — через Quartz/Accessibility: нужен «Универсальный доступ» для Altron.app
(Системные настройки → Конфиденциальность и безопасность → Универсальный доступ).
Заголовок и адрес страницы — AppleScript к браузеру (macOS один раз спросит разрешение).
Скрыть/показать приложения и открыть вкладку — без разрешений.
"""
from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

import altron as A

HOME = Path.home()
NEED_AX = ("Нужен «Универсальный доступ»: Системные настройки → Конфиденциальность и безопасность → "
           "Универсальный доступ → включите Altron. Потом повторите команду.")

# код клавиши macOS (US-раскладка, не зависит от выбранного языка)
KEY = {"enter": 36, "return": 36, "tab": 48, "space": 49, "escape": 53, "delete": 51, "left": 123, "right": 124,
       "down": 125, "up": 126, "pagedown": 121, "pageup": 116, "home": 115, "end": 119,
       "a": 0, "s": 1, "z": 6, "c": 8, "v": 9, "t": 17, "r": 15, "w": 13, "f": 3, "l": 37,
       "[": 33, "]": 30, "d": 2, "x": 7, "m": 46, "q": 12}
SAY_KEY = {"энтер": "enter", "enter": "enter", "ввод": "enter", "интер": "enter", "escape": "escape",
           "эскейп": "escape", "эскейт": "escape", "таб": "tab", "tab": "tab", "пробел": "space",
           "удали": "delete", "backspace": "delete", "стрелку вниз": "down", "стрелку вверх": "up",
           "стрелку влево": "left", "стрелку вправо": "right", "вниз": "down", "вверх": "up"}


_ASKED = []


def trusted() -> bool:
    """Есть ли «Универсальный доступ». Если нет — один раз за запуск показать системный запрос
    (Altron.app сам появится в списке, останется включить переключатель)."""
    try:
        from ApplicationServices import AXIsProcessTrusted, AXIsProcessTrustedWithOptions
        if AXIsProcessTrusted():
            return True
        if not _ASKED:
            _ASKED.append(1)
            AXIsProcessTrustedWithOptions({"AXTrustedCheckOptionPrompt": True})
        return False
    except Exception:  # noqa: BLE001
        return False


# ---------- клавиши и текст ----------
def press(key: str, cmd=False, ctrl=False, shift=False, alt=False) -> None:
    import Quartz
    code = KEY[key]
    flags = (Quartz.kCGEventFlagMaskCommand if cmd else 0) | (Quartz.kCGEventFlagMaskControl if ctrl else 0) | \
        (Quartz.kCGEventFlagMaskShift if shift else 0) | (Quartz.kCGEventFlagMaskAlternate if alt else 0)
    for down in (True, False):
        e = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        Quartz.CGEventSetFlags(e, flags)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, e)
        time.sleep(0.01)


def type_text(text: str, human: bool = False) -> None:
    """Печать любого текста (кириллица, узбекская латиница) — по кусочкам, без раскладки. human=True — человеческий темп."""
    if human:
        import mac_hands
        mac_hands.human_type(text)
        return
    import Quartz
    for i in range(0, len(text), 16):
        part = text[i:i + 16]
        for down in (True, False):
            e = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
            Quartz.CGEventKeyboardSetUnicodeString(e, len(part), part)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, e)
        time.sleep(0.02)


def keys(low: str, t: str) -> str | None:
    m = re.match(r"^(напечатай|напиши текст|введи|набери)\s*[:,]?\s+(.+)", t.strip(), flags=re.I | re.S)
    if m:
        if not trusted():
            return NEED_AX
        type_text(m.group(2))
        return "Напечатал."
    combos = [(r"^(скопируй|копируй)$", ("c", True)), (r"^(вставь|вставить)$", ("v", True)),
              (r"^(отмени|отмена|верни как было)$", ("z", True)), (r"^(выдели вс[её]|выделить вс[её])$", ("a", True)),
              (r"^(сохрани|сохранить)$", ("s", True)), (r"^(вырежи)$", ("x", True))]
    for pat, (k, cmd) in combos:
        if re.search(pat, low):
            if not trusted():
                return NEED_AX
            press(k, cmd=cmd)
            return {"c": "Скопировал.", "v": "Вставил.", "z": "Отменил.", "a": "Выделил всё.",
                    "s": "Сохраняю.", "x": "Вырезал."}[k]
    m = re.match(r"^(нажми|жми)\s+(на\s+)?(.+)", low)
    if m:
        k = SAY_KEY.get(m.group(3).strip(" ."))
        if not k:
            return f"Не знаю клавишу «{m.group(3)}». Могу: Enter, Escape, Tab, пробел, стрелки."
        if not trusted():
            return NEED_AX
        press(k)
        return "Нажал."
    return None


# ---------- браузер ----------
def browser() -> str | None:
    """Браузер, с которым работаем: активный, иначе запущенный Chrome, иначе Safari."""
    from AppKit import NSWorkspace
    front = NSWorkspace.sharedWorkspace().frontmostApplication()
    name = front.localizedName() if front else ""
    if name in ("Google Chrome", "Safari"):
        return name
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        if app.localizedName() == "Google Chrome":
            return "Google Chrome"
    return "Safari" if any(a.localizedName() == "Safari" for a in NSWorkspace.sharedWorkspace().runningApplications()) else None


def focus(app: str) -> None:
    subprocess.run(["open", "-a", app], check=False)
    time.sleep(0.35)


def page_info(app: str) -> str:
    tab = "active tab" if app == "Google Chrome" else "current tab"
    title_prop = "title" if app == "Google Chrome" else "name"
    try:   # 21.12 mac-bench: Safari не ответил за 10 с → была ошибка 500 у всего чата
        r = subprocess.run(["osascript", "-e", f'tell application "{app}" to return ({title_prop} of {tab} of front window) '
                            f'& linefeed & (URL of {tab} of front window)'], capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired:
        r = subprocess.CompletedProcess([], 1, "", "")
    if r.returncode != 0:
        try:   # запасной путь без «Автоматизации»: заголовок окна через Accessibility
            import mac_ax
            pid, name = mac_ax.front()
            w = mac_ax.window(pid) if app.lower() in (name or "").lower() else None
            ttl = str(mac_ax._get(w, "AXTitle") or "") if w is not None else ""
            if ttl:
                return f"Открыто: {ttl}."
        except Exception:  # noqa: BLE001
            pass
        return f"Не смог прочитать страницу: разрешите Альтрону управлять {app} (Настройки → Конфиденциальность → Автоматизация)."
    title, _, url = r.stdout.strip().partition("\n")
    host = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
    return f"Открыто: {title}" + (f" — {host}." if host else ".")


def web(low: str, t: str) -> str | None:
    m = re.match(r"^открой\s+(.+?)\s+в\s+новой\s+вкладке$", low)
    if m:
        import apps
        name = m.group(1).strip()
        url = apps.SITES.get(name) or (name if name.startswith("http") else "https://" + name.replace(" ", ""))
        subprocess.run(["open", "-a", browser() or "Google Chrome", url], check=False)
        return f"Открываю {name} в новой вкладке."
    m = re.match(r"^(открой )?(новую )?вкладку,? и (найди|поищи|загугли)\s+(.+)", low) or \
        re.match(r"^(найди|поищи|загугли)\s+(.+?)\s+в (браузере|хроме|новой вкладке|гугле в браузере)$", low)
    if m:
        from urllib.parse import quote_plus
        q = m.group(m.lastindex if m.re.pattern.startswith("^(открой") else 2).strip(" .")
        subprocess.run(["open", "-a", browser() or "Google Chrome", "https://www.google.com/search?q=" + quote_plus(q)], check=False)
        return f"Ищу «{q}» в новой вкладке."
    if re.search(r"(какая|что за) (сейчас )?(страница|вкладка|сайт)|где я в браузере", low):
        app = browser()
        return page_info(app) if app else "Браузер не открыт."
    acts = [(r"^(новая вкладка|открой новую вкладку)$", ("t", dict(cmd=True)), "Новая вкладка."),
            (r"^(закрой вкладку|закрой эту вкладку)$", ("w", dict(cmd=True)), "Закрыл вкладку."),
            (r"^(следующая вкладка|вкладка вправо)$", ("]", dict(cmd=True, shift=True)), "Следующая вкладка."),
            (r"^(предыдущая вкладка|вкладка влево)$", ("[", dict(cmd=True, shift=True)), "Предыдущая вкладка."),
            (r"^(назад|вернись назад)( в браузере)?$", ("[", dict(cmd=True)), "Назад."),
            (r"^(вперёд|вперед)( в браузере)?$", ("]", dict(cmd=True)), "Вперёд."),
            (r"^(обнови|обнови страницу|перезагрузи страницу)$", ("r", dict(cmd=True)), "Обновляю."),
            (r"^(прокрути|листай)\s*(вниз|ниже)?$", ("pagedown", {}), "Листаю."),
            (r"^(прокрути|листай)\s*(вверх|выше)$", ("pageup", {}), "Листаю вверх.")]
    for pat, (k, mods), say in acts:
        if re.search(pat, low):
            app = browser()
            if not app:
                return "Браузер не открыт."
            if not trusted():
                return NEED_AX
            focus(app)
            press(k, **mods)
            return say
    return None


# ---------- окна ----------
def _front_window():
    from AppKit import NSWorkspace
    from ApplicationServices import AXUIElementCopyAttributeValue, AXUIElementCreateApplication
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    ax = AXUIElementCreateApplication(app.processIdentifier())
    err, win = AXUIElementCopyAttributeValue(ax, "AXFocusedWindow", None)
    return (app, win) if err == 0 and win is not None else (app, None)


def place(where: str) -> str:
    """Окно на весь экран (без полноэкранного режима), в левую или правую половину."""
    import Quartz
    from AppKit import NSScreen
    from ApplicationServices import AXUIElementSetAttributeValue, AXValueCreate, kAXValueCGPointType, kAXValueCGSizeType
    if not trusted():
        return NEED_AX
    app, win = _front_window()
    if win is None:
        return "Не вижу активного окна."
    scr = NSScreen.mainScreen()
    full, vis = scr.frame(), scr.visibleFrame()
    top = full.size.height - (vis.origin.y + vis.size.height)       # AX считает сверху, AppKit — снизу
    x, w = vis.origin.x, vis.size.width
    if where == "left":
        w = w / 2
    elif where == "right":
        x, w = x + w / 2, w / 2
    AXUIElementSetAttributeValue(win, "AXPosition", AXValueCreate(kAXValueCGPointType, Quartz.CGPoint(x, top)))
    AXUIElementSetAttributeValue(win, "AXSize", AXValueCreate(kAXValueCGSizeType, Quartz.CGSize(w, vis.size.height)))
    return {"full": f"Развернул {app.localizedName()}.", "left": f"{app.localizedName()} — слева.",
            "right": f"{app.localizedName()} — справа."}[where]


def hide_all(except_names: list[str] | None = None) -> str:
    import mac_control as M
    for a in M._apps():
        if except_names and any(M._match(a, k) for k in except_names):
            a.unhide()
        elif a.localizedName() != "Finder":
            a.hide()
    return "Показываю рабочий стол." if not except_names else f"Спрятал всё, кроме {', '.join(except_names)}."


def windows(low: str) -> str | None:
    if re.fullmatch(r"(закрой|закрыть) (это |текущее )?окно", low):
        if not trusted():
            return NEED_AX
        press("w", cmd=True)
        return "Закрыл окно."
    if re.search(r"^(разверни|растяни)( окно| это| его)?( на весь экран)?$", low):
        return place("full")
    if re.search(r"(на весь экран|полноэкранн\w*)( режим)?$", low) and re.search(r"^(сделай|включи|открой|разверни)", low):
        if not trusted():
            return NEED_AX
        press("f", cmd=True, ctrl=True)
        return "Полноэкранный режим."
    m = re.search(r"(окно|его|это)?\s*(влево|налево|слева|в левую половину|вправо|направо|справа|в правую половину)$", low)
    if m and re.match(r"^(раздели экран|перемести окно|поставь окно|окно|сдвинь окно|разверни окно)", low):
        return place("left" if re.match(r"(влев|налев|слев|в лев)", m.group(2)) else "right")
    if re.fullmatch(r"(сверни|спрячь) (это |эту |текущее )?(окно|окошко)", low):
        if not trusted():
            return NEED_AX
        press("m", cmd=True)
        return "Свернул окно."
    if re.search(r"^(покажи рабочий стол|спрячь вс[её]|сверни вс[её])( окна| приложения| программы)?$", low):
        return hide_all()
    m = re.match(r"^(спрячь|сверни) вс[её] кроме\s+(.+)", low)
    if m:
        return hide_all([k.strip() for k in re.split(r",|\sи\s", m.group(2)) if k.strip()])
    m = re.search(r"(переключи|перейди на|следующий|предыдущий)\s*(рабочий стол|рабочий экран)\s*(влево|вправо|налево|направо)?", low)
    if m:
        if not trusted():
            return NEED_AX
        left = "предыдущ" in low or (m.group(3) or "").startswith(("влев", "налев"))
        press("left" if left else "right", ctrl=True)
        return "Переключаю рабочий стол."
    return None


# ---------- последние файлы ----------
def last_download() -> Path | None:
    dl = HOME / "Downloads"
    if not dl.is_dir():   # 22.12 чистая установка: папки «Загрузки» может не быть — это «нет файла», а не ошибка
        return None
    files = [p for p in dl.iterdir() if not p.name.startswith(".") and not p.name.endswith((".crdownload", ".download"))]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def last_screenshot() -> Path | None:
    out = subprocess.run(["mdfind", "-onlyin", str(HOME), "kMDItemIsScreenCapture == 1"], capture_output=True,
                         text=True, timeout=15).stdout.splitlines()
    shots = [Path(p) for p in out if Path(p).exists()]
    pics = HOME / "Pictures" / "Скриншоты"
    if pics.exists():
        shots += [p for p in pics.iterdir() if p.suffix.lower() == ".png"]
    return max(shots, key=lambda p: p.stat().st_mtime) if shots else None


def files(low: str, state: dict) -> str | None:
    if re.search(r"(открой|покажи) последн\w* загрузк", low):
        p = last_download()
        if not p:
            return "Загрузок нет."
        import mac_control   # 21.12 (чат аудита): установщик/программу не запускать — показать в Finder
        return mac_control._open_say(p)
    if re.search(r"(открой|покажи) последн\w* (скриншот|снимок экрана)", low):
        p = last_screenshot()
        if not p:
            return "Скриншотов не нашёл."
        subprocess.run(["open", str(p)], check=False)
        return f"Открываю {p.name}."
    m = re.search(r"перемести последн\w* загрузк\w* (на рабочий стол|в документы|в загрузки)", low)
    if m:
        p = last_download()
        if not p:
            return "Загрузок нет."
        dest = {"на рабочий стол": HOME / "Desktop", "в документы": HOME / "Documents"}.get(m.group(1), HOME / "Downloads")
        target = dest / p.name
        if target.exists():
            return f"В папке уже есть {p.name}."

        def move() -> str:
            p.rename(target)
            return f"Переместил {p.name}."
        import guard
        return guard.ask(state, f"переместить «{p.name}» {m.group(1)}", move, risk="medium")
    return None


def handle(t: str, low: str, state: dict) -> str | None:
    for fn in (lambda: files(low, state), lambda: web(low, t), lambda: windows(low), lambda: keys(low, t)):
        r = fn()
        if r:
            return r
    return None

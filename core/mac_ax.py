"""Клики по дереву Accessibility (AXPress) — точнее и быстрее, чем по координатам из OCR.

Идея из Peekaboo (ClickService: проверка, что окно не сменилось, и сравнение «до/после»), код свой.

    mac_ax.press("Сохранить", state)      # кнопка/пункт/ссылка в активном окне → AXPress
    mac_ax.menu(["Файл", "Экспорт"], state)  # пункт меню приложения по пути
    mac_ax.elements()                     # текстом: что можно нажать в активном окне (для мозга)

Нужен «Универсальный доступ» для Altron.app. Без него — честный ответ, ничего не обходим.
Опасные надписи (удалить, отправить, оплатить…) — только после «да» (guard.ask).
Итог каждого нажатия: «сделано» / «не уверен» / «не вышло» (status в A.log).
"""
from __future__ import annotations

import os
import re
import time
from difflib import SequenceMatcher

PRESSABLE = {"AXButton", "AXMenuItem", "AXMenuBarItem", "AXCheckBox", "AXRadioButton", "AXLink", "AXPopUpButton",
             "AXMenuButton", "AXTab", "AXDisclosureTriangle", "AXCell", "AXRow", "AXStaticText", "AXImage"}
STRONG = {"AXButton", "AXMenuItem", "AXCheckBox", "AXRadioButton", "AXLink", "AXPopUpButton", "AXMenuButton", "AXTab"}
DRY = os.environ.get("ALTRON_SELFTEST") == "1"


def _log(kind: str, **kw) -> None:
    try:
        import altron
        altron.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^\w ]+", " ", (s or "").lower().replace("ё", "е")).split())


def _get(el, name: str):
    from ApplicationServices import AXUIElementCopyAttributeValue
    try:
        err, v = AXUIElementCopyAttributeValue(el, name, None)
        return v if err == 0 else None
    except Exception:  # noqa: BLE001
        return None


def label(el) -> str:
    for a in ("AXTitle", "AXDescription", "AXValue", "AXHelp", "AXIdentifier"):
        v = _get(el, a)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def front() -> tuple[int, str]:
    """21.12 pilot: NSWorkspace в фоновом потоке сервера «залипает» на старом приложении (нет цикла событий) —
    берём владельца верхнего обычного окна из Quartz (всегда свежо), NSWorkspace — запасной путь."""
    try:
        import Quartz
        from AppKit import NSRunningApplication
        for w in Quartz.CGWindowListCopyWindowInfo(
                Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0) or []:
            if w.get("kCGWindowLayer") == 0 and float(w.get("kCGWindowAlpha", 1)) > 0.05:
                pid = int(w.get("kCGWindowOwnerPID"))
                a = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
                return pid, str((a.localizedName() if a else None) or w.get("kCGWindowOwnerName") or "")
    except Exception:  # noqa: BLE001
        pass
    from AppKit import NSWorkspace
    a = NSWorkspace.sharedWorkspace().frontmostApplication()
    return int(a.processIdentifier()), str(a.localizedName() or "")


def _app_el(pid: int):
    from ApplicationServices import AXUIElementCreateApplication
    return AXUIElementCreateApplication(pid)


def walk(root, limit: int = 4000, depth: int = 40):
    """Обход в ширину: (элемент, роль, надпись)."""
    queue, n = [(root, 0)], 0
    while queue and n < limit:
        el, d = queue.pop(0)
        n += 1
        role = _get(el, "AXRole") or ""
        yield el, str(role), label(el)
        if d < depth:
            if role in ("AXColumn", "AXTable") and d > 3:   # длинные таблицы — не вглубь, кнопки не там
                continue
            for c in (_get(el, "AXChildren") or [])[:200]:
                queue.append((c, d + 1))


_ELECTRON: set[int] = set()


def window(pid: int):
    app = _app_el(pid)
    if pid not in _ELECTRON:      # Electron/Chromium (Claude, Slack, VS Code, Chrome) отдают дерево только по просьбе
        _ELECTRON.add(pid)
        try:
            from ApplicationServices import AXUIElementSetAttributeValue
            AXUIElementSetAttributeValue(app, "AXManualAccessibility", True)
            time.sleep(0.15)
        except Exception:  # noqa: BLE001
            pass
    return _get(app, "AXFocusedWindow") or (_get(app, "AXWindows") or [None])[0]


def snapshot(pid: int | None = None) -> tuple:
    """Отпечаток состояния: приложение, окно, фокус, число элементов — для проверки «до/после»."""
    try:
        if pid is None:
            pid, _ = front()
        w = window(pid)
        if w is None:
            return (pid, "", "", 0)
        focused = _get(_app_el(pid), "AXFocusedUIElement")
        import hashlib
        h, count = hashlib.md5(), 0
        for el, role, lab in walk(w, limit=400, depth=8):   # 21.12 pilot: и текст окна — табло «2+2» тоже изменение
            count += 1
            if role in TEXTY:
                v = _get(el, "AXValue")
                h.update(f"{lab}|{v if isinstance(v, (str, int, float)) else ''}".encode("utf-8", "ignore"))
        return (pid, str(_get(w, "AXTitle") or ""), label(focused) if focused is not None else "", count,
                h.hexdigest()[:12])
    except Exception:  # noqa: BLE001
        return (pid, "", "", -1, "")


TEXTY = ("AXStaticText", "AXTextField", "AXTextArea", "AXScrollArea", "AXSearchField", "AXComboBox", "AXHeading",
         "AXValueIndicator", "AXCell")


def window_text(pid: int | None = None, limit: int = 700) -> str:
    """21.12 pilot: видимый текст окна (табло, заголовки, поля) — чтобы мозг видел результат, а не только кнопки."""
    try:
        if pid is None:
            pid, _ = front()
        w = window(pid)
        if w is None:
            return ""
        out, seen, n = [], set(), 0
        for el, role, lab in walk(w, limit=1500, depth=30):
            if role not in TEXTY:
                continue
            v = _get(el, "AXValue")
            t = " ".join(str(v if isinstance(v, (str, int, float)) and str(v).strip() else lab or "").split())
            t = re.sub(r"^\w+View;value:", "", t)
            if not t or t in seen or len(t) < 1:
                continue
            seen.add(t)
            out.append(t[:120])
            n += len(t) + 3
            if n > limit:
                break
        return " | ".join(out)[:limit]
    except Exception:  # noqa: BLE001
        return ""


def score(want: str, have: str, role: str) -> float:
    w, h = _norm(want), _norm(have)
    if not w or not h:
        return 0.0
    if h == w:
        s = 3.0
    elif re.search(rf"(^|\s){re.escape(w)}(\s|$)", h):
        s = 2.0 + len(w) / max(len(h), 1)
    else:
        s = SequenceMatcher(None, w, h).ratio()
        if s < 0.78:
            return 0.0
    return s + (0.5 if role in STRONG else 0.0)


def find(target: str, pid: int | None = None):
    """Лучший нажимаемый элемент активного окна по надписи: (элемент, роль, надпись) или None."""
    if pid is None:
        pid, _ = front()
    w = window(pid)
    if w is None:
        return None
    best, top = None, 0.0
    for el, role, lab in walk(w):
        if role not in PRESSABLE:
            continue
        s = score(target, lab, role)
        if s > top:
            best, top = (el, role, lab), s
    return best


def _do_press(el) -> bool:
    from ApplicationServices import AXUIElementPerformAction
    try:
        return AXUIElementPerformAction(el, "AXPress") == 0
    except Exception:  # noqa: BLE001
        return False


def _verdict(before: tuple, after: tuple, ok: bool) -> str:
    if not ok:
        return "не вышло"
    return "сделано" if before != after else "не уверен"


def press(target: str, state: dict | None = None, fallback: bool = True) -> str:
    """Нажать по надписи через AXPress; если не нашёл — OCR-клик (screen.click) как запасной путь."""
    import mac_ui
    if DRY:
        return f"Нажал «{target}» (тест)."
    if not mac_ui.trusted():
        return mac_ui.NEED_AX
    state = {} if state is None else state
    pid, app = front()
    hit = find(target, pid)
    if not hit:
        _log("ax_click", target=target, app=app, found="", status="нет в дереве")
        if fallback:
            import screen
            return screen.click(target, state, ax=False)
        return f"Не нашёл «{target}» в окне {app}."
    el, role, lab = hit

    def go() -> str:
        if front()[0] != pid:      # окно сменилось, пока искали/спрашивали — не жмём вслепую
            return f"Окно сменилось — не нажимаю «{lab}». Скажите ещё раз."
        before = snapshot(pid)
        ok = _do_press(el)
        time.sleep(0.4)
        status = _verdict(before, snapshot(pid), ok)
        _log("ax_click", target=target, app=app, found=lab[:60], role=role, status=status)
        if status == "не вышло":
            if fallback:
                import screen
                return screen.click(target, state, ax=False)
            return f"Не смог нажать «{lab[:40]}»."
        return f"Нажал «{lab[:40]}»." if status == "сделано" else f"Нажал «{lab[:40]}», но на экране ничего не поменялось."

    import screen
    if screen.RISKY_CLICK.search(lab) or screen.RISKY_CLICK.search(target):
        import guard
        return guard.ask(state, f"нажать «{lab[:40]}» в {app}", go, risk="high")
    return go()


def _children_named(el, want: str):
    best, top = None, 0.0
    for c in _get(el, "AXChildren") or []:
        for cc in [c] + list(_get(c, "AXChildren") or []):     # AXMenuBarItem → AXMenu → AXMenuItem
            s = score(want, label(cc), str(_get(cc, "AXRole") or ""))
            if s > top:
                best, top = cc, s
    return best


def menu(path: list[str], state: dict | None = None) -> str:
    """Пункт меню активного приложения по пути: ["Файл", "Экспорт как PDF"]."""
    import mac_ui
    if DRY:
        return "Меню: " + " → ".join(path) + " (тест)."
    if not mac_ui.trusted():
        return mac_ui.NEED_AX
    pid, app = front()
    bar = _get(_app_el(pid), "AXMenuBar")
    if bar is None:
        return f"У {app} нет меню."
    el, names = bar, []
    for i, part in enumerate(path):
        nxt = _children_named(el, part)
        if nxt is None:
            return f"В меню {app} нет «{part}»" + (f" (после {' → '.join(names)})" if names else "") + "."
        names.append(label(nxt))
        if i < len(path) - 1:
            sub = _get(nxt, "AXChildren") or []   # подменю видно в дереве и без раскрытия
            el = sub[0] if sub else nxt
        else:
            el = nxt
    final = el

    def go() -> str:
        ok = _do_press(final)
        _log("ax_menu", app=app, path=" → ".join(names), status="сделано" if ok else "не вышло")
        return ("Выбрал " + " → ".join(names) + ".") if ok else "Не получилось выбрать пункт меню."

    import screen
    if screen.RISKY_CLICK.search(" ".join(names)):
        import guard
        return guard.ask({} if state is None else state, f"выбрать в меню {app}: {' → '.join(names)}", go, risk="high")
    return go()


def elements(n: int = 40) -> str:
    """Что можно нажать в активном окне — коротким списком (для мозга и «что тут можно нажать»)."""
    import mac_ui
    if DRY:
        return "Окно (тест): Сохранить, Отмена."
    if not mac_ui.trusted():
        return mac_ui.NEED_AX
    pid, app = front()
    w = window(pid)
    if w is None:
        return f"У {app} нет открытого окна."
    seen, out = set(), []
    for _el, role, lab in walk(w):
        if role in STRONG and lab and lab not in seen:
            seen.add(lab)
            out.append(lab[:40])
            if len(out) >= n:
                break
    title = _get(w, "AXTitle") or ""
    return f"{app}{' — ' + title if title else ''}: " + (", ".join(out) if out else "нажимаемых элементов не нашёл") + "."


def selftest() -> bool:
    return (score("сохранить", "Сохранить", "AXButton") > 3 and score("сохранить", "Сохранить как…", "AXMenuItem") > 2
            and score("сохранить", "Удалить", "AXButton") == 0 and _verdict((1,), (2,), True) == "сделано"
            and _verdict((1,), (1,), True) == "не уверен" and _verdict((1,), (2,), False) == "не вышло")

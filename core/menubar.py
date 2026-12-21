"""Значок Альтрона в менюбаре macOS (PyObjC NSStatusItem) — отдельный процесс.

Меню: статус слуха и модели, «Открыть чат», «Мини-чат», «Страницы (hub)», «Слух вкл/выкл», «Стоп».
Горячая клавиша ⌃⌥A (Control+Option+A) → мини-чат; работает только если у процесса есть доступ «Универсальный доступ»
(AXIsProcessTrusted); без него значок и меню работают, а клавиша просто не включается (в меню видно пометку).
Запуск:  venv/bin/python core/menubar.py            — живёт, пока не выберете «Выход»
         venv/bin/python core/menubar.py --test 3   — показать на 3 секунды и закрыть (проверка)
Данные берёт у основного сервера 127.0.0.1:7777 (/api/status, /api/mic, /api/stop) — только локально.
Автозапуск при входе — launchd-plist (в core не пишу): ProgramArguments = [venv/bin/python, core/menubar.py].
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = "http://127.0.0.1:7777"
PAGES = "http://127.0.0.1:7778"
DRY = bool(os.environ.get("ALTRON_SELFTEST"))


def _local_hdr() -> dict:
    try:   # 21.12 audit #259: ключ локального доступа к серверу чата (пока сервер его не требует)
        import security_ops
        return security_ops.local_headers()
    except Exception:  # noqa: BLE001
        return {}


def _get(path: str, body: dict | None = None):
    req = urllib.request.Request(MAIN + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **_local_hdr()},   # 21.12 audit #259
                                 method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=2) as r:
        return json.loads(r.read().decode() or "{}")


def state() -> dict:
    """{'up': bool, 'mic': bool|None, 'model': str} — мягко, без исключений."""
    out = {"up": False, "mic": None, "model": ""}
    if DRY:
        return out
    try:
        s = _get("/api/status")
        out.update(up=True, model=str(s.get("model", "")))
        out["mic"] = bool(_get("/api/mic").get("on"))
    except Exception:  # noqa: BLE001
        pass
    return out


def label(st: dict) -> str:
    if not st["up"]:
        return "Альтрон не запущен"
    return "Слушает" if st["mic"] else "Слух выключен"


def main(test_seconds: float = 0) -> int:
    from AppKit import (NSApplication, NSApplicationActivationPolicyAccessory, NSEvent, NSKeyDownMask, NSMenu,
                        NSMenuItem, NSStatusBar, NSVariableStatusItemLength, NSEventModifierFlagControl,
                        NSEventModifierFlagOption)
    from Foundation import NSObject, NSTimer
    try:
        from ApplicationServices import AXIsProcessTrusted
        ax = bool(AXIsProcessTrusted())
    except Exception:  # noqa: BLE001
        ax = False

    class D(NSObject):
        def initWithItems_(self, items):
            self = self.init()
            self.items = items
            return self

        def refresh_(self, _t=None):
            st = state()
            self.items["btn"].setTitle_("А" if st["up"] and st["mic"] else "а" if st["up"] else "·")
            self.items["st"].setTitle_(f"{label(st)}" + (f" · {st['model']}" if st["model"] else ""))
            self.items["mic"].setTitle_("Выключить слух" if st["mic"] else "Включить слух")
            self.st = st

        def openChat_(self, _s): webbrowser.open(MAIN + "/")
        def openMini_(self, _s): webbrowser.open(MAIN + "/mini")
        def openHub_(self, _s): webbrowser.open(PAGES + "/hub.html")

        def toggleMic_(self, _s):
            try:
                _get("/api/mic", {"on": not (getattr(self, "st", {}).get("mic"))})
            except Exception:  # noqa: BLE001
                pass
            self.refresh_(None)

        def stop_(self, _s):
            try:
                _get("/api/stop", {})
            except Exception:  # noqa: BLE001
                pass

        def quit_(self, _s):
            NSApplication.sharedApplication().terminate_(None)

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    bar = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
    menu = NSMenu.alloc().init()
    it: dict = {"btn": bar.button()}
    d = D.alloc().initWithItems_(it)

    def add(title, sel=None, key=""):
        mi = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, sel, key)
        if sel:
            mi.setTarget_(d)
        menu.addItem_(mi)
        return mi
    it["st"] = add("…")
    menu.addItem_(NSMenuItem.separatorItem())
    add("Открыть чат", "openChat:"); add("Мини-чат   ⌃⌥A", "openMini:"); add("Страницы (меню, задачи, память)", "openHub:")
    it["mic"] = add("Слух", "toggleMic:"); add("Стоп", "stop:")
    menu.addItem_(NSMenuItem.separatorItem())
    add("Горячая клавиша ⌃⌥A: " + ("включена" if ax else "нужен доступ «Универсальный доступ»"))
    add("Выход", "quit:", "q")
    bar.setMenu_(menu)
    d.refresh_(None)

    if ax:   # глобальный монитор клавиш: ⌃⌥A
        want = NSEventModifierFlagControl | NSEventModifierFlagOption

        def on_key(ev):
            if ev.keyCode() == 0 and (ev.modifierFlags() & want) == want:
                d.openMini_(None)
        it["mon"] = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(NSKeyDownMask, on_key)
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(5.0, d, b"refresh:", None, True)
    if test_seconds:
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(test_seconds, app, b"terminate:", None, False)
        print(f"меню-бар: значок создан, статус «{d.items['st'].title()}», горячая клавиша {'есть' if ax else 'нет доступа AX'}", flush=True)
    app.run()
    return 0


def selftest() -> bool:
    try:
        import AppKit  # noqa: F401
    except ImportError:
        return False
    return label({"up": False, "mic": None, "model": ""}) == "Альтрон не запущен" and state()["up"] is False


if __name__ == "__main__":
    t = float(sys.argv[sys.argv.index("--test") + 1]) if "--test" in sys.argv else 0
    sys.exit(main(t))

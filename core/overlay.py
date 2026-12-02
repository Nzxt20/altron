"""Оверлей поверх всех окон (macOS, PyObjC): рамка/стрелка по координатам, живые субтитры, «экран агента».

Короткоживущий процесс: прозрачное окно без рамки, уровень «выше всех», мышь игнорирует (клики проходят насквозь).
  venv/bin/python core/overlay.py --box x,y,w,h --text "Нажмите сюда" --seconds 4
  venv/bin/python core/overlay.py --arrow x,y --text "Вот кнопка"        (стрелка, остриё в точке x,y)
  venv/bin/python core/overlay.py --subtitle "Произносимая реплика" --seconds 5   (субтитры внизу экрана)
Координаты — пиксели экрана, начало слева сверху (как у скриншота/AX), в точках (не в retina-пикселях).
Для других модулей:  import overlay; overlay.highlight(x, y, w, h, "текст", 4);  overlay.subtitle("реплика", 5);
                     overlay.point(x, y, "сюда", 3);  overlay.agent_screen("Агент делает: открываю Настройки", 6)
Под ALTRON_SELFTEST=1 ничего не показывает (возвращает "DRY"). Окно само закрывается; clear() — закрыть досрочно.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = ROOT / "venv" / "bin" / "python"
DRY = bool(os.environ.get("ALTRON_SELFTEST"))
_procs: list[subprocess.Popen] = []


def _spawn(args: list[str]) -> str:
    if DRY:
        return "DRY"
    py = str(PY) if PY.exists() else sys.executable
    try:
        _procs[:] = [p for p in _procs if p.poll() is None][-6:]
        _procs.append(subprocess.Popen([py, str(Path(__file__).resolve()), *args], stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, start_new_session=True))
        return "ok"
    except OSError as e:
        return f"Оверлей не запустился: {e}"


def highlight(x: float, y: float, w: float, h: float, text: str = "", seconds: float = 4) -> str:
    """Рамка вокруг области с подписью (пошаговое сопровождение)."""
    return _spawn(["--box", f"{x:g},{y:g},{w:g},{h:g}", "--text", text, "--seconds", str(seconds)])


def point(x: float, y: float, text: str = "", seconds: float = 3) -> str:
    """Стрелка-указатель: остриё в точке (x, y)."""
    return _spawn(["--arrow", f"{x:g},{y:g}", "--text", text, "--seconds", str(seconds)])


def subtitle(text: str, seconds: float = 5) -> str:
    """Живые субтитры произносимой реплики внизу экрана."""
    return _spawn(["--subtitle", text, "--seconds", str(seconds)]) if text.strip() else "пусто"


def agent_screen(text: str, seconds: float = 6) -> str:
    """«Экран агента»: красная рамка по всему экрану + строка, что агент делает сейчас."""
    return _spawn(["--frame", "--subtitle", "Агент: " + text, "--seconds", str(seconds)])


def clear() -> str:
    for p in _procs:
        if p.poll() is None:
            p.terminate()
    return "ok"


def specs(ToolSpec, P) -> list:  # noqa: N803
    S, N = {"type": "string"}, {"type": "number"}
    return [
        ToolSpec("screen_highlight", "Подсветить рамкой область экрана с подписью (x,y — левый верхний угол в точках экрана). Для пошагового сопровождения.",
                 P({"x": N, "y": N, "w": N, "h": N, "text": S, "seconds": N}, ["x", "y", "w", "h"]),
                 run=lambda x, y, w, h, text="", seconds=4: highlight(x, y, w, h, text, seconds), category="mac"),
        ToolSpec("screen_point", "Показать стрелку на экране в точке x,y с подписью.",
                 P({"x": N, "y": N, "text": S, "seconds": N}, ["x", "y"]),
                 run=lambda x, y, text="", seconds=3: point(x, y, text, seconds), category="mac"),
        ToolSpec("screen_subtitle", "Показать субтитры внизу экрана (текст произносимой реплики).",
                 P({"text": S, "seconds": N}, ["text"]), run=lambda text, seconds=5: subtitle(text, seconds), category="mac"),
    ]


def handle(t: str, low: str, state: dict) -> str | None:
    return None   # оверлей вызывают другие модули; своих голосовых фраз нет


def is_command(text: str) -> bool:
    return False


# ---------------------------------------------------------------- сам оверлей (процесс)
def _run(a) -> int:
    from AppKit import (NSApplication, NSApplicationActivationPolicyAccessory, NSBackingStoreBuffered, NSBezierPath,
                        NSColor, NSFont, NSFontAttributeName, NSForegroundColorAttributeName, NSScreen, NSView,
                        NSWindow, NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary,
                        NSWindowStyleMaskBorderless, NSStringDrawingUsesLineFragmentOrigin, NSMakeRect)
    from Foundation import NSAttributedString, NSTimer
    import objc  # noqa: F401

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    scr = NSScreen.mainScreen().frame()
    W, H = scr.size.width, scr.size.height
    red, wh = NSColor.colorWithRed_green_blue_alpha_(.93, .28, .30, 1), NSColor.whiteColor()

    def top(y, h=0):   # координаты сверху → Cocoa снизу
        return H - y - h

    box = [float(v) for v in a.box.split(",")] if a.box else None
    arrow = [float(v) for v in a.arrow.split(",")] if a.arrow else None

    class V(NSView):
        def isFlipped(self):
            return False

        def drawRect_(self, r):
            def label(txt, x, y, maxw=520, size=16, bg=True):
                at = {NSFontAttributeName: NSFont.boldSystemFontOfSize_(size), NSForegroundColorAttributeName: wh}
                s = NSAttributedString.alloc().initWithString_attributes_(txt, at)
                rect = s.boundingRectWithSize_options_(NSMakeRect(0, 0, maxw, 0).size, NSStringDrawingUsesLineFragmentOrigin)
                pad = 10
                bx = NSMakeRect(x, y, rect.size.width + 2 * pad, rect.size.height + pad)
                if bg:
                    NSColor.colorWithRed_green_blue_alpha_(0, 0, 0, .72).setFill()
                    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(bx, 10, 10).fill()
                s.drawWithRect_options_(NSMakeRect(x + pad, y + pad / 2, rect.size.width + 2, rect.size.height + 2),
                                        NSStringDrawingUsesLineFragmentOrigin)
                return bx
            if a.frame:
                red.setStroke()
                p = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(3, 3, W - 6, H - 6), 14, 14)
                p.setLineWidth_(6)
                p.stroke()
            if box:
                x, y, w, h = box
                red.setStroke()
                p = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x, top(y, h), w, h), 8, 8)
                p.setLineWidth_(4)
                p.stroke()
                if a.text:
                    label(a.text, x, max(top(y, h) - 46, 8))
            if arrow:
                x, y = arrow[0], top(arrow[1])
                red.setStroke(); red.setFill()
                p = NSBezierPath.bezierPath()
                p.moveToPoint_((x, y)); p.lineToPoint_((x + 22, y - 10)); p.lineToPoint_((x + 12, y - 12))
                p.lineToPoint_((x + 50, y - 60)); p.lineToPoint_((x + 40, y - 66)); p.lineToPoint_((x + 2, y - 16))
                p.lineToPoint_((x - 2, y - 24)); p.closePath(); p.fill()
                if a.text:
                    label(a.text, x + 40, y - 112)
            if a.subtitle:
                label(a.subtitle, W * .15, 70, maxw=W * .7 - 20, size=22)

    win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(scr, NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False)
    win.setOpaque_(False)
    win.setBackgroundColor_(NSColor.clearColor())
    win.setLevel_(1000)                      # выше обычных окон и панели Dock
    win.setIgnoresMouseEvents_(True)         # клики проходят насквозь
    win.setHasShadow_(False)
    win.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary)
    win.setContentView_(V.alloc().initWithFrame_(scr))
    win.orderFrontRegardless()
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        float(a.seconds), app, b"terminate:", None, False)
    app.run()
    return 0


def selftest() -> bool:
    ok = DRY and highlight(1, 2, 3, 4, "t") == "DRY" and subtitle("x") == "DRY" and point(1, 1) == "DRY"
    try:
        import AppKit  # noqa: F401
    except ImportError:
        return False
    return bool(ok)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--box"); ap.add_argument("--arrow"); ap.add_argument("--text", default="")
    ap.add_argument("--subtitle", default=""); ap.add_argument("--seconds", type=float, default=4)
    ap.add_argument("--frame", action="store_true")
    sys.exit(_run(ap.parse_args()))

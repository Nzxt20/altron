"""Светящаяся рамка (медь → фиолетовый) по краям экрана, пока Альтрон сам управляет мышью (как у Claude — оранжевая).

Запускает core/pilot.py отдельным процессом. Живёт, пока есть cache/pilot.on и его трогали < 90 с назад;
иначе плавно гаснет и выходит. Окна не ловят мышь и НЕ попадают в снимки экрана (sharingType = none),
поэтому глаза Альтрона рамку не видят. Отрисовка — слоями Core Animation (GPU), Python почти не работает.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import AppKit
import Quartz
from Foundation import NSObject, NSTimer
from objc import super  # noqa: A004 — PyObjC требует свой super

ROOT = Path(__file__).resolve().parent.parent
FLAG = ROOT / "cache" / "pilot.on"
PID = ROOT / "cache" / "edge_glow.pid"
STALE = 90.0
RED = (1.0, 0.16, 0.12)          # старое; 22.12 hub: мягкий градиент медь → фиолетовый (как у Claude, не красная полоса)
COPPER = (1.0, 0.56, 0.30)
VIOLET = (0.58, 0.36, 1.0)
BAND = 34.0                       # ширина свечения внутрь экрана, пункты
LABEL = "Альтрон управляет · двиньте мышь или скажите «стоп»"


def on() -> None:
    """Зажечь рамку (или продлить, если уже горит). Вызывать на каждом шаге управления."""
    import subprocess
    FLAG.parent.mkdir(exist_ok=True)
    FLAG.touch()
    try:
        os.kill(int(PID.read_text().strip()), 0)
        return
    except (OSError, ValueError):
        pass
    subprocess.Popen([sys.executable, str(Path(__file__).resolve())], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def off() -> None:
    FLAG.unlink(missing_ok=True)       # процесс рамки сам плавно погаснет за ~0,5 с


def _cg(r, g, b, a):
    return Quartz.CGColorCreateGenericRGB(r, g, b, a)


def _band(fr, side: str):
    w, h = fr.size.width, fr.size.height
    lay = Quartz.CAGradientLayer.layer()
    lay.setColors_([_cg(*COPPER, 0.85), _cg(*VIOLET, 0.38), _cg(*VIOLET, 0.0)])
    lay.setLocations_([0.0, 0.35, 1.0])
    if side == "left":
        lay.setFrame_(((0, 0), (BAND, h)))
        lay.setStartPoint_((0, 0.5))
        lay.setEndPoint_((1, 0.5))
    elif side == "right":
        lay.setFrame_(((w - BAND, 0), (BAND, h)))
        lay.setStartPoint_((1, 0.5))
        lay.setEndPoint_((0, 0.5))
    elif side == "bottom":
        lay.setFrame_(((0, 0), (w, BAND)))
        lay.setStartPoint_((0.5, 0))
        lay.setEndPoint_((0.5, 1))
    else:
        lay.setFrame_(((0, h - BAND), (w, BAND)))
        lay.setStartPoint_((0.5, 1))
        lay.setEndPoint_((0.5, 0))
    return lay


def _label(screen, root, fr) -> None:
    font = AppKit.NSFont.systemFontOfSize_weight_(13, AppKit.NSFontWeightSemibold)
    attr = AppKit.NSAttributedString.alloc().initWithString_attributes_(
        LABEL, {AppKit.NSFontAttributeName: font, AppKit.NSForegroundColorAttributeName: AppKit.NSColor.whiteColor()})
    tw, th = attr.size().width + 36, 30.0
    inset = 0.0
    try:
        inset = float(screen.safeAreaInsets().top)        # под «чёлкой»
    except Exception:  # noqa: BLE001
        pass
    y = fr.size.height - inset - th - 10
    pill = Quartz.CALayer.layer()
    pill.setFrame_((((fr.size.width - tw) / 2, y), (tw, th)))
    pill.setBackgroundColor_(_cg(0.50, 0.04, 0.03, 0.92))
    pill.setCornerRadius_(th / 2)
    pill.setBorderColor_(_cg(1.0, 0.35, 0.3, 0.9))
    pill.setBorderWidth_(1.0)
    txt = Quartz.CATextLayer.layer()
    txt.setString_(attr)
    txt.setAlignmentMode_("center")
    txt.setContentsScale_(screen.backingScaleFactor())
    txt.setFrame_(((0, (th - 17) / 2), (tw, 18)))
    pill.addSublayer_(txt)
    root.addSublayer_(pill)


def _window(screen, with_label: bool):
    fr = screen.frame()
    win = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        fr, AppKit.NSWindowStyleMaskBorderless, AppKit.NSBackingStoreBuffered, False)
    win.setOpaque_(False)
    win.setBackgroundColor_(AppKit.NSColor.clearColor())
    win.setIgnoresMouseEvents_(True)
    win.setHasShadow_(False)
    win.setLevel_(AppKit.NSScreenSaverWindowLevel)
    win.setSharingType_(1 if os.environ.get("ALTRON_GLOW_SHOT") else 0)   # NSWindowSharingNone: не видна в screencapture
                                                                          # (ALTRON_GLOW_SHOT=1 — только для снимка-проверки)
    win.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
                               | AppKit.NSWindowCollectionBehaviorStationary
                               | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
                               | AppKit.NSWindowCollectionBehaviorIgnoresCycle)
    view = win.contentView()
    root = Quartz.CALayer.layer()
    view.setLayer_(root)
    view.setWantsLayer_(True)
    glow = Quartz.CALayer.layer()
    glow.setFrame_(((0, 0), (fr.size.width, fr.size.height)))
    for s in ("left", "right", "top", "bottom"):
        glow.addSublayer_(_band(fr, s))
    line = Quartz.CALayer.layer()               # тонкая яркая линия по самому краю
    line.setFrame_(((0, 0), (fr.size.width, fr.size.height)))
    line.setBorderColor_(_cg(1.0, 0.25, 0.2, 0.95))
    line.setBorderWidth_(3.0)
    glow.addSublayer_(line)
    pulse = Quartz.CABasicAnimation.animationWithKeyPath_("opacity")
    pulse.setFromValue_(1.0)
    pulse.setToValue_(0.5)
    pulse.setDuration_(1.1)
    pulse.setAutoreverses_(True)
    pulse.setRepeatCount_(1e9)
    pulse.setTimingFunction_(Quartz.CAMediaTimingFunction.functionWithName_("easeInEaseOut"))
    glow.addAnimation_forKey_(pulse, "pulse")
    root.addSublayer_(glow)
    if with_label:
        _label(screen, root, fr)
    win.setAlphaValue_(0.0)
    win.orderFrontRegardless()
    return win


class Ctl(NSObject):
    def init(self):
        self = super().init()
        if self is None:
            return None
        self.wins = [_window(s, i == 0) for i, s in enumerate(AppKit.NSScreen.screens())]
        self.closing = False
        self.fade_(1.0)
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(0.4, self, "tick:", None, True)
        return self

    def fade_(self, a):
        AppKit.NSAnimationContext.beginGrouping()
        AppKit.NSAnimationContext.currentContext().setDuration_(0.35)
        for w in self.wins:
            w.animator().setAlphaValue_(a)
        AppKit.NSAnimationContext.endGrouping()

    def tick_(self, _t):
        if self.closing:
            return
        try:
            alive = time.time() - FLAG.stat().st_mtime < STALE
        except OSError:
            alive = False
        if not alive:
            self.closing = True
            self.fade_(0.0)
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(0.45, self, "bye:", None, False)

    def bye_(self, _t):
        try:
            if PID.read_text().strip() == str(os.getpid()):
                PID.unlink()
        except OSError:
            pass
        AppKit.NSApp().terminate_(None)


_LOCK = None


def main() -> int:
    global _LOCK
    import fcntl                       # 22.12: один процесс рамки — гонка on() плодила 7 дублей
    PID.parent.mkdir(exist_ok=True)
    _LOCK = open(PID.with_suffix(".lock"), "w")
    try:
        fcntl.flock(_LOCK, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0
    PID.write_text(str(os.getpid()))
    app = AppKit.NSApplication.sharedApplication()
    app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)   # без значка в Dock
    ctl = Ctl.alloc().init()
    app.run()
    del ctl
    return 0


if __name__ == "__main__":
    sys.exit(main())

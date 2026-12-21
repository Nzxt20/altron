"""Оверлей-субтитры: маленькая полоса внизу экрана поверх окон — живой черновик фразы (cache/live_transcript.txt)
и последний ответ. Текст можно поправить и нажать Enter — исправленная фраза уйдёт Альтрону как команда
(cache/overlay_cmd.txt, слух проверяет раз в 0,5 с). Включение: «Альтрон, покажи субтитры» / «спрячь субтитры».
Отдельный процесс: venv/bin/python core/voice_overlay.py
"""
from __future__ import annotations

import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIVE = ROOT / "cache" / "live_transcript.txt"
REPLY = ROOT / "cache" / "visual_reply.md"
CMD = ROOT / "cache" / "overlay_cmd.txt"
PID = ROOT / "cache" / "overlay.pid"


def main() -> None:
    import AppKit as K
    import objc
    from Foundation import NSObject, NSTimer

    app = K.NSApplication.sharedApplication()
    app.setActivationPolicy_(K.NSApplicationActivationPolicyAccessory)
    scr = K.NSScreen.mainScreen().frame()
    w, h = min(900, scr.size.width - 80), 74
    rect = K.NSMakeRect((scr.size.width - w) / 2, 60, w, h)
    win = K.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
        rect, K.NSWindowStyleMaskBorderless | K.NSWindowStyleMaskNonactivatingPanel, K.NSBackingStoreBuffered, False)
    win.setLevel_(K.NSStatusWindowLevel)
    win.setOpaque_(False)
    win.setBackgroundColor_(K.NSColor.colorWithCalibratedWhite_alpha_(0.08, 0.82))
    win.setCollectionBehavior_(K.NSWindowCollectionBehaviorCanJoinAllSpaces)
    win.setMovableByWindowBackground_(True)

    reply = K.NSTextField.labelWithString_("")
    reply.setFrame_(K.NSMakeRect(14, 40, w - 28, 26))
    reply.setTextColor_(K.NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 0.45, 0.35, 1.0))
    reply.setFont_(K.NSFont.systemFontOfSize_(14))
    reply.setLineBreakMode_(K.NSLineBreakByTruncatingHead)
    field = K.NSTextField.alloc().initWithFrame_(K.NSMakeRect(10, 8, w - 20, 28))
    field.setFont_(K.NSFont.systemFontOfSize_(17))
    field.setBezeled_(False)
    field.setDrawsBackground_(False)
    field.setTextColor_(K.NSColor.whiteColor())
    field.setPlaceholderString_("Скажите «Альтрон, …» — здесь появится текст; поправьте и нажмите Enter")
    win.contentView().addSubview_(reply)
    win.contentView().addSubview_(field)

    class Ctl(NSObject):
        seen = {"live": 0.0, "reply": 0.0, "edit": 0.0}

        @objc.typedSelector(b"v@:@")
        def send_(self, sender):  # noqa: N802
            t = str(field.stringValue()).strip()
            if t:
                CMD.write_text(t, encoding="utf-8")
                reply.setStringValue_("→ " + t)
                field.setStringValue_("")

        def controlTextDidChange_(self, note):  # noqa: N802, ARG002 — audit #184: человек печатает
            self.seen["edit"] = time.time()

        @objc.typedSelector(b"v@:@")
        def tick_(self, timer):  # noqa: N802, ARG002
            for key, path, view in (("live", LIVE, field), ("reply", REPLY, reply)):
                try:
                    m = path.stat().st_mtime
                except FileNotFoundError:
                    continue
                if m > self.seen[key]:
                    self.seen[key] = m
                    if key == "live" and win.firstResponder() == field.currentEditor() and \
                            time.time() - self.seen["edit"] < 5:
                        continue                         # человек правит текст — не перетирать
                    view.setStringValue_(path.read_text(encoding="utf-8")[-300:].replace("\n", " "))

    ctl = Ctl.alloc().init()
    field.setTarget_(ctl)
    field.setAction_("send:")
    field.setDelegate_(ctl)              # audit #184: controlTextDidChange_ → seen["edit"]
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(0.3, ctl, "tick:", None, True)
    win.orderFrontRegardless()
    PID.write_text(str(__import__("os").getpid()))
    app.run()


def start() -> bool:
    import os
    import subprocess
    import sys
    if os.environ.get("ALTRON_SELFTEST") or running():
        return running()
    subprocess.Popen([sys.executable, str(Path(__file__))], cwd=str(ROOT), stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return True


def running() -> bool:
    import os
    try:
        pid = int(PID.read_text())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    import subprocess                    # audit #196: после перезагрузки номер мог достаться чужой программе
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    if "voice_overlay" in cmd:
        return True
    PID.unlink(missing_ok=True)
    return False


def stop() -> None:
    import os
    import signal
    if not running():                    # audit #196: чужой процесс по старому номеру не трогаем
        PID.unlink(missing_ok=True)
        return
    try:
        os.kill(int(PID.read_text()), signal.SIGTERM)
    except (OSError, ValueError):
        pass
    PID.unlink(missing_ok=True)


def take_command() -> str:
    """Исправленная в оверлее фраза (одна), если есть."""
    try:
        t = CMD.read_text(encoding="utf-8").strip()
        CMD.unlink()
        return t
    except OSError:
        return ""


if __name__ == "__main__":
    main()

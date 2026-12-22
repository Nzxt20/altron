"""Пульт Альтрона у верхнего края экрана (20.12): тёмная пилюля поверх всех окон — поле «скажи или напиши»,
кнопка микрофона / «стоп», под ней чёрный пузырь статуса. Напечатал + Enter — команда уходит слуху
(cache/overlay_cmd.txt); микрофон — cache/ptt.flag; «стоп» — cache/stop.flag. Пилюлю можно перетащить.
Мини-приложение: ~/Applications/Altron Bar.app (tools/build_bar.sh) запускает этот же файл.
Состояния: listen «Слушаю» (бирюза, узлы качаются по громкости микрофона), think «Думаю» (янтарь, импульс бежит
по цепочке), speak «Говорю» (красный, волна), act «Делаю» (фиолетовый, узлы по кругу + счётчик секунд).
Под капсулой — пузырь: что услышал / что говорит / что делает. Клик по капсуле — замолчать (cache/stop.flag).
Когда Альтрон сам нажимает мышью — на месте клика расходится кольцо.

Слух и руки только пишут маленькие файлы в /tmp/altron-hud (show/idle/level/point) — окно рисует отдельный
процесс: venv/bin/python core/hud.py. В selftest (ALTRON_SELFTEST) всё это — пустые вызовы.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = Path("/tmp/altron-hud")
STATE_F, LEVEL_F, POINT_F, PID = DIR / "state.json", DIR / "level", DIR / "point", DIR / "pid"
ERR_F = DIR / "error.json"   # V3: последняя ошибка для чёлки
CURSOR_F = DIR / "cursor"
LIVE = ROOT / "cache" / "live_transcript.txt"
STOP_FLAG = ROOT / "cache" / "stop.flag"

LABEL = {"listen": "Слушаю", "think": "Думаю", "speak": "Говорю", "act": "Делаю"}
TTL = {"listen": 3.0, "think": 180.0, "speak": 45.0, "act": 600.0, "error": 4.0}   # без обновления состояние гаснет само
COLOR = {"listen": (1.0, 0.459, 0.298), "think": (1.0, 0.671, 0.455), "speak": (1.0, 0.529, 0.337),   # V3: медь из токенов
         "act": (1.0, 0.816, 0.627), "idle": (0.6, 0.6, 0.6)}                                         # (ui/altron-tokens.css)
_RED = (0.90, 0.19, 0.16)
COLOR_L = dict.fromkeys(("listen", "think", "speak", "act", "idle"), _RED)   # светлая тема: цвет только у нейронов, они всегда красные
_last = {"state": "idle", "text": "", "t": 0.0, "lv": 0.0}


def _off() -> bool:
    return bool(os.environ.get("ALTRON_SELFTEST")) or "tests" in Path(sys.argv[0] if sys.argv else "").parts   # V4: проверки не мигают чёлкой


def _write(p: Path, s: str) -> None:
    try:
        DIR.mkdir(exist_ok=True)
        tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
        tmp.write_text(s, encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def show(state: str, text: str = "") -> None:
    """Сменить состояние: listen / think / speak / act / idle. «Слушаю» не перебивает думаю/говорю/делаю."""
    if _off() or (state not in COLOR and state != "error"):   # V3: error — только для чёлки (красная точка + текст 4 с)
        return
    now = time.time()
    busy = _last["state"] in ("think", "speak", "act") and now - _last["t"] < TTL[_last["state"]]
    if state == "listen" and busy:
        return
    if state == "listen":                                # занят может быть и другой процесс (окно Altron Chat)
        try:
            d = json.loads(STATE_F.read_text(encoding="utf-8"))
            if d.get("state") in ("think", "speak", "act") and now - float(d.get("t", 0)) < min(TTL[d["state"]], 60):
                return
        except (OSError, ValueError, KeyError):
            pass
    text = " ".join(str(text or "").split())[:240]
    if "security" in sys.modules and len(text) > 7:      # ключи и пароли на экран не выводим
        try:
            text = sys.modules["security"].redact(text)
        except Exception:  # noqa: BLE001
            pass
    if state == _last["state"] and text == _last["text"] and now - _last["t"] < 0.8:
        return
    _last.update(state=state, text=text, t=now)
    _write(STATE_F, json.dumps({"state": state, "text": text, "t": now}, ensure_ascii=False))


def idle() -> None:
    show("idle")


STEP_TTL = 45.0      # 21.12 hub: чёлка 9 мин висела «шаг 5: wait» — пилот уже не работал (процесс оборвался до finally)
STEP_RX = ("шаг ", "пробую иначе")


def stale_step(d: dict, now: float | None = None) -> bool:
    """Шаг пилота без нового шага дольше STEP_TTL — устарел (долгие «Делаю: монтаж…» живут по TTL["act"])."""
    now = time.time() if now is None else now
    return (d.get("state") == "act" and str(d.get("text", "")).lower().startswith(STEP_RX)
            and now - float(d.get("t", 0) or 0) > STEP_TTL)


def expire_steps() -> bool:
    """Сторож (крутится в сервере): устаревший шаг пилота → idle. True — сбросил."""
    if _off():
        return False
    try:
        d = json.loads(STATE_F.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not stale_step(d):
        return False
    _last.update(state="idle", text="", t=time.time())
    _write(STATE_F, json.dumps({"state": "idle", "text": "", "t": time.time()}, ensure_ascii=False))
    return True


def step_watch(every: float = 5.0) -> None:
    while True:
        try:
            expire_steps()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(every)


def error(text: str) -> None:
    """V3: настоящая ошибка (нет сети, мозг не ответил, команда упала) — чёлка покажет её 4 с,
    когда Альтрон договорит. Состояние пилюли не трогает."""
    if _off():
        return
    text = " ".join(str(text or "").split())[:160]
    _write(ERR_F, json.dumps({"text": text, "t": time.time()}, ensure_ascii=False))


def level(rms: float) -> None:
    """Громкость микрофона для анимации «Слушаю» (не чаще 8 раз в секунду и только пока слушаем)."""
    now = time.time()
    if now - _last["lv"] < 0.12 or _off():      # пишем всегда: свежий файл = «микрофон включён и слушает»
        return
    _last["lv"] = now
    _write(LEVEL_F, f"{rms:.4f}")


def point(x: float, y: float) -> None:
    """Кольцо в точке экрана, куда Альтрон нажал (пункты, левый верх — 0,0)."""
    if not _off():
        _write(POINT_F, f"{x:.0f} {y:.0f}")


def cursor(secs: float = 0.5) -> None:
    """Альтрон ведёт мышь: secs секунд (и чуть после) подсвечивать настоящий курсор."""
    if not _off():
        _write(CURSOR_F, f"{secs:.2f}")


def running() -> bool:
    """Жив ли процесс окна. Завершённый, но не убранный родителем («зомби») — не считается."""
    import subprocess
    try:
        pid = int(PID.read_text())
        os.kill(pid, 0)
        r = subprocess.run(["ps", "-p", str(pid), "-o", "stat=,command="], capture_output=True, text=True, timeout=5)
        return "hud.py" in r.stdout and not r.stdout.strip().startswith("Z")
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def start() -> bool:
    import subprocess
    if _off() or running():
        return running()
    subprocess.Popen([sys.executable, str(Path(__file__))], cwd=str(ROOT), stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return True


def stop() -> None:
    import signal
    _write(DIR / "quit", "1")                         # сторож в Altron Bar не поднимает пилюлю заново
    try:
        os.kill(int(PID.read_text()), signal.SIGTERM)
    except (OSError, ValueError):
        pass
    PID.unlink(missing_ok=True)


# ---------- окно ----------
HINT = {"idle": "Скажите «Альтрон» или напишите",   # 21.12 #237: везде на «вы», как в окнах "listen": "Слушаю…", "think": "Думаю…", "speak": "Говорю…",
        "act": "Делаю…"}
CMD = ROOT / "cache" / "overlay_cmd.txt"
PTT_FLAG = ROOT / "cache" / "ptt.flag"
POS = ROOT / "cache" / "hud_pos.json"
TIP_F = ROOT / "cache" / "hud_tip_seen"            # подсказка первого запуска уже показана
UNREAD_F, TEST_MOUSE = DIR / "chat_unread", DIR / "test_mouse"
ERR_RE = __import__("re").compile(r"(не смог|не удалось|не получилось|ошибка|нет доступа)", __import__("re").I)
MINI_F = ROOT / "cache" / "hud_mini"               # пилюля свёрнута в кружок
SHOW_F, FOCUS_F = DIR / "show", DIR / "do_focus"   # просьбы от значка в строке меню / Altron Chat: показать, дать поле ввода
MINI_APP = Path.home() / "Applications" / "Altron Mini.app"
THEME_F = Path(os.environ.get("ALTRON_APP_DIR") or Path.home() / "Library/Application Support/Altron") / "theme"   # light / dark, пишет Altron Chat
MIC_OFF = Path(os.environ.get("ALTRON_APP_DIR") or Path.home() / "Library/Application Support/Altron") / "mic_off"   # как в mic.py
CAP_OFF = MIC_OFF.with_name("hud_captions_off")    # 21.12: «Скрыть подписи» (меню пилюли / значка)
PAUSE_F = MIC_OFF.with_name("mic_pause_until")     # 21.12: «Пауза на 1 час» — когда включить слух обратно
# 21.12: под пилюлей — только то, что сказано Альтрону. «Спасибо.», «Маслики.», «хозяин,» из комнаты — не показываем
WAKE_CAP = __import__("re").compile(r"(альтрон|алтрон|ультрон|альтран|олтрон|altron|altran|ultron|oltron|эльтрон|элтрон|аль трон)",
                                    __import__("re").I)


def is_fullscreen(wins, pid: int, rect, me: int) -> bool:
    """21.12 #206: окно передней программы закрывает весь экран пилюли вместе с полосой меню (видео, презентация, игра).
    wins — CGWindowListCopyWindowInfo (рамки и pid видны без разрешения «Запись экрана»), rect — экран (x, y, w, h) от левого верха."""
    if not pid or pid == me:
        return False
    x0, y0, w0, h0 = rect
    for w in wins or []:
        if w.get("kCGWindowOwnerPID") != pid or w.get("kCGWindowLayer", 0) < 0 or w.get("kCGWindowAlpha", 1) <= 0:
            continue
        b = w.get("kCGWindowBounds") or {}
        if abs(b.get("X", -1e9) - x0) <= 1 and abs(b.get("Y", -1e9) - y0) <= 1 \
                and b.get("Width", 0) >= w0 - 1 and b.get("Height", 0) >= h0 - 1:
            return True
    return False


def main() -> None:  # noqa: C901
    import math
    import subprocess

    import AppKit as K
    import objc
    from Foundation import NSAttributedString, NSObject, NSString, NSTimer

    if running():
        return
    DIR.mkdir(exist_ok=True)
    PID.write_text(str(os.getpid()))
    app = K.NSApplication.sharedApplication()
    app.setActivationPolicy_(K.NSApplicationActivationPolicyAccessory)
    W, H, X0, Y0, PW, PH, BW = 640, 150, 12.0, 10.0, 330.0, 38.0, 560.0
    S = {"state": "idle", "text": "", "t": 0.0, "shown": "idle", "since": time.time(), "glow": 0.0, "lv": 0.0,
         "n": 0, "mt": 0.0, "pmt": 0.0, "ring": 0.0, "live": "", "caps": True, "cmt": 0.0, "halo": 0.0,
         "bub": "", "bub_t": 0.0, "bub_in": 0.0, "hint": "", "pos": None, "hear": False, "mute": 0.0, "micoff": False,
         "c": list(COLOR["idle"]), "press": 0.0, "snd_t": 0.0,
         "mini": False, "ign": None, "smt": 0.0, "fmt": 0.0, "hear_on": None, "err": "",
         "steps": [], "run0": 0.0, "idle_t": 0.0, "head": "", "prev": "", "alpha": 1.0, "dodge": False, "umt": 0.0,
         "light": False, "tmt": -1.0, "fs": False,
         "notch": None, "nmode": False, "nx": 0.0, "nv": 0.0, "nh": 0.0, "nhv": 0.0, "nign": None, "speech": False, "chat": False}

    def col(name: str, a: float = 1.0):
        r, g, b = pal(name)
        return K.NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, a)

    def pal(name: str) -> tuple:
        t = COLOR_L if S["light"] else COLOR
        return t.get(name, t["idle"])

    def white(a: float):
        return K.NSColor.colorWithCalibratedWhite_alpha_(1.0, a)

    def ink(a: float):                     # цвет текста и значков: белый на тёмной капсуле, почти чёрный на светлой
        return K.NSColor.colorWithCalibratedWhite_alpha_(0.09 if S["light"] else 1.0, a)

    def cc(a: float = 1.0):                # текущий цвет: плавно перетекает между состояниями
        r, g, b = S["c"]
        return K.NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, a)

    NOSOUND = ROOT / "cache" / "hud_nosound"
    sounds: dict = {}

    def play(name: str, vol: float = 0.22) -> None:
        """Тихий отклик звуком (системные звуки macOS). Выключается в меню значка: файл cache/hud_nosound."""
        now = time.time()
        if NOSOUND.exists() or now - S["snd_t"] < 0.25:
            return
        try:
            snd = sounds.get(name) or K.NSSound.soundNamed_(name)
            if snd is None:
                return
            sounds[name] = snd
            snd.stop()
            snd.setVolume_(vol)
            ok = snd.play()
            S["snd_t"] = now
            with open(DIR / "sound.log", "a", encoding="utf-8") as fh:   # для проверки: что и когда прозвучало
                fh.write(f"{now:.1f} {name} {'ok' if ok else 'fail'}\n")
        except Exception:  # noqa: BLE001
            pass

    def attrs(size: float, a: float, weight: float = K.NSFontWeightRegular) -> dict:
        return {K.NSFontAttributeName: K.NSFont.systemFontOfSize_weight_(size, weight),
                K.NSForegroundColorAttributeName: ink(a)}

    def nodes(st: str, ph: float, cx: float, cy: float) -> list[tuple[float, float, float, float]]:
        """Пять узлов «нейро-цепочки» — свой знак Альтрона: (x, y, радиус, яркость)."""
        out = []
        for i in range(5):
            x, y, r, b = cx + (i - 2) * 6.5, cy, 1.9, 0.55 if st == "idle" else 0.95
            if st == "idle":
                b = 0.35 + 0.25 * math.sin(ph * 1.2 + i * 0.8) ** 2
            elif st == "listen":
                amp = 1.5 + 9.0 * S["lv"]
                y += math.sin(ph * 7.0 + i * 1.3) * amp * (0.55 + 0.45 * math.sin(i * 2.1 + 1.0) ** 2)
            elif st == "think":
                d = abs(((ph * 1.4) % 1.0) * 7.0 - 1.0 - i)
                b = max(0.28, 1.0 - d / 1.6)
                r = 1.6 + 1.3 * b
            elif st == "speak":
                y += math.sin(ph * 5.0 - i * 0.9) * 4.5
            elif st == "act":
                an = ph * 3.2 + i * 2 * math.pi / 5
                x, y = cx + math.cos(an) * 8.0, cy + math.sin(an) * 8.0
                b = 0.45 + 0.55 * (i == 0)
            out.append((x, y, r, b))
        return out

    class View(K.NSView):
        def isFlipped(self):  # noqa: N802
            return True

        def mouseDownCanMoveWindow(self):  # noqa: N802  пилюлю можно перетащить
            return True

        def drawRect_(self, rect):  # noqa: N802
            st, g = S["shown"], S["glow"]
            ph = time.time() - S["since"]
            mini, L = S["mini"], S["light"]
            pw = PH if mini else PW
            pill = K.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(K.NSMakeRect(X0, Y0, pw, PH), PH / 2, PH / 2)
            gl = S.get("glass")
            if gl is not None:
                fr = K.NSMakeRect(X0, self.frame().size.height - Y0 - PH, pw, PH)
                if gl.isHidden() == bool(L) or abs(gl.frame().size.width - pw) > 0.5:
                    gl.setFrame_(fr)
                    gl.layer().setCornerRadius_(PH / 2)
                    gl.setHidden_(not L)
            K.NSGraphicsContext.saveGraphicsState()
            sh = K.NSShadow.alloc().init()
            sh.setShadowColor_(K.NSColor.colorWithCalibratedWhite_alpha_(0, 0.22) if L else cc(0.75 * g) if g > 0.03 else K.NSColor.colorWithCalibratedWhite_alpha_(0, 0.45))
            sh.setShadowBlurRadius_(8.0 if L else 9.0 + 3.5 * g * math.sin(ph * 2.0))
            sh.setShadowOffset_(K.NSMakeSize(0, 0))
            sh.set()
            K.NSColor.colorWithCalibratedWhite_alpha_(0.98 if L else 0.10, 0.18 if L else 0.97).setFill()
            pill.fill()
            K.NSGraphicsContext.restoreGraphicsState()
            r0, g0, b0 = S["c"]                                      # объём: сверху светлее и чуть в цвет состояния
            top = K.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.17 + 0.10 * r0 * g, 0.17 + 0.10 * g0 * g, 0.18 + 0.10 * b0 * g, 0.97)
            bot = K.NSColor.colorWithCalibratedRed_green_blue_alpha_(0.07 + 0.03 * r0 * g, 0.07 + 0.03 * g0 * g, 0.08 + 0.03 * b0 * g, 0.97)
            if L:                                                    # светлая капсула: белая, книзу чуть серее, лёгкий оттенок состояния
                top = K.NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 1.0, 1.0, 0.55)   # стекло просвечивает
                bot = K.NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 1.0, 1.0, 0.30)
            K.NSGradient.alloc().initWithStartingColor_endingColor_(top, bot).drawInBezierPath_angle_(pill, 90.0)
            hi = K.NSBezierPath.bezierPath()                         # тонкий блик по верхней кромке
            hi.moveToPoint_(K.NSMakePoint(X0 + PH / 2, Y0 + 1.0))
            hi.lineToPoint_(K.NSMakePoint(X0 + pw - PH / 2, Y0 + 1.0))
            white(0.9 if L else 0.10).setStroke()
            hi.setLineWidth_(1.0)
            hi.stroke()
            (ink(0.13) if L else cc(0.25 + 0.6 * g) if g > 0.03 else ink(0.16)).setStroke()
            pill.setLineWidth_(1.0 if L else 1.0 + 0.6 * g)
            pill.stroke()
            pts = nodes(st, ph, X0 + (PH / 2 if mini else 30), Y0 + PH / 2)
            if st != "act":
                line = K.NSBezierPath.bezierPath()
                line.moveToPoint_(K.NSMakePoint(pts[0][0], pts[0][1]))
                for x, y, _, _ in pts[1:]:
                    line.lineToPoint_(K.NSMakePoint(x, y))
                cc(0.35).setStroke()
                line.setLineWidth_(1.0)
                line.stroke()
            off = S["micoff"] and st == "idle"                       # слух выключен: точки серые, через кружок — косая черта
            for x, y, r, b in pts:
                (ink(0.30) if off else cc(b) if st != "idle" else cc(min(1.0, b + 0.40)) if L else white(b)).setFill()
                K.NSBezierPath.bezierPathWithOvalInRect_(K.NSMakeRect(x - r, y - r, 2 * r, 2 * r)).fill()
            if off:
                ox = X0 + (PH / 2 if mini else 30)
                sl = K.NSBezierPath.bezierPath()
                sl.moveToPoint_(K.NSMakePoint(ox - 10, Y0 + PH / 2 + 10))
                sl.lineToPoint_(K.NSMakePoint(ox + 10, Y0 + PH / 2 - 10))
                sl.setLineWidth_(2.0)
                sl.setLineCapStyle_(K.NSLineCapStyleRound)
                ink(0.55).setStroke()
                sl.stroke()
            if not mini:
                bx, by = X0 + PW - 21, Y0 + PH / 2                      # кнопка справа: микрофон / стоп
                pk = max(0.0, 1.0 - (time.time() - S["press"]) / 0.35)   # отклик на нажатие: расходящийся круг
                if pk > 0:
                    ink((0.14 if L else 0.30) * pk).setFill()
                    rr = 12 + 9 * (1 - pk)
                    K.NSBezierPath.bezierPathWithOvalInRect_(K.NSMakeRect(bx - rr, by - rr, 2 * rr, 2 * rr)).fill()
                if st in ("idle", "listen"):                         # 21.12 #219: «Слушаю» — микрофон (ярче), ■ — только думает/говорит/делает
                    ink((0.62 if L else 0.72) if st == "idle" else (0.85 if L else 0.98)).set()
                    K.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(K.NSMakeRect(bx - 3, by - 8, 6, 11), 3, 3).fill()
                    arc = K.NSBezierPath.bezierPath()
                    arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(K.NSMakePoint(bx, by - 1), 6, 0, 180, False)
                    arc.moveToPoint_(K.NSMakePoint(bx, by + 5))
                    arc.lineToPoint_(K.NSMakePoint(bx, by + 9))
                    arc.setLineWidth_(1.3)
                    arc.stroke()
                else:
                    ink(0.55 if L else 0.96).setFill()
                    K.NSBezierPath.bezierPathWithOvalInRect_(K.NSMakeRect(bx - 12, by - 12, 24, 24)).fill()
                    K.NSColor.colorWithCalibratedWhite_alpha_(1.0 if L else 0.08, 1.0).setFill()
                    K.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(K.NSMakeRect(bx - 4.5, by - 4.5, 9, 9), 2, 2).fill()
                hx = X0 + PW - 52                                    # «–» свернуть пилюлю в кружок
                ink(0.6).setStroke()
                mn = K.NSBezierPath.bezierPath()
                mn.moveToPoint_(K.NSMakePoint(hx - 4.5, by))
                mn.lineToPoint_(K.NSMakePoint(hx + 4.5, by))
                mn.setLineWidth_(1.7)
                mn.setLineCapStyle_(K.NSLineCapStyleRound)
                mn.stroke()
            text, ba = S["bub"], min(1.0, max(0.0, (S["bub_t"] - time.time()) / 0.4))
            bi = min(1.0, max(0.0, (time.time() - S["bub_in"]) / 0.22))  # появление: проявляется и съезжает вниз
            ba *= bi
            dy = -6.0 * (1 - bi) ** 2
            if text and ba > 0.01:                                   # чёрный пузырь статуса под пилюлей
                at = attrs(13.5, 0.97 * ba)
                ns = NSString.stringWithString_(text)                # длинный ответ — до четырёх строк
                opt = K.NSStringDrawingUsesLineFragmentOrigin | K.NSStringDrawingTruncatesLastVisibleLine
                head, prev = S["head"], S["prev"]                    # долгая задача: «Шаг 3 · 0:42» и прошлый шаг
                hh = (16.0 if head else 0.0) + (17.0 if head and prev else 0.0)
                r = ns.boundingRectWithSize_options_attributes_(K.NSMakeSize(BW, 70 - hh if hh else 70), opt, at)
                tw, th = math.ceil(r.size.width) + 1, max(17.0, math.ceil(r.size.height))
                if head:
                    ha = {K.NSFontAttributeName: K.NSFont.monospacedDigitSystemFontOfSize_weight_(11.5, K.NSFontWeightSemibold),
                          K.NSForegroundColorAttributeName: ink(0.55 * ba) if L else cc(0.95 * ba)}
                    hs = NSString.stringWithString_(head)
                    tw = max(tw, math.ceil(hs.sizeWithAttributes_(ha).width) + 1)
                    if prev:
                        pa = attrs(12.5, 0.45 * ba)
                        ps = NSString.stringWithString_("✓ " + prev)
                        tw = max(tw, min(BW, math.ceil(ps.sizeWithAttributes_(pa).width) + 1))
                bub = K.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    K.NSMakeRect(X0, Y0 + PH + 9 + dy, tw + 26, th + hh + 12), 14.5, 14.5)
                if L:                                                # светлый пузырь: белый, с мягкой тенью и волосяной рамкой
                    K.NSGraphicsContext.saveGraphicsState()
                    bs = K.NSShadow.alloc().init()
                    bs.setShadowColor_(K.NSColor.colorWithCalibratedWhite_alpha_(0, 0.20 * ba))
                    bs.setShadowBlurRadius_(8.0)
                    bs.setShadowOffset_(K.NSMakeSize(0, -1))
                    bs.set()
                    K.NSColor.colorWithCalibratedWhite_alpha_(0.99, 0.97 * ba).setFill()
                    bub.fill()
                    K.NSGraphicsContext.restoreGraphicsState()
                    ink(0.10 * ba).setStroke()
                    bub.setLineWidth_(1.0)
                    bub.stroke()
                else:
                    K.NSColor.colorWithCalibratedWhite_alpha_(0.03, 0.95 * ba).setFill()
                    bub.fill()
                ty = Y0 + PH + 15 + dy
                if head:
                    hs.drawAtPoint_withAttributes_(K.NSMakePoint(X0 + 13, ty), ha)
                    ty += 16.0
                    if prev:
                        ps.drawWithRect_options_attributes_(K.NSMakeRect(X0 + 13, ty, tw, 16), K.NSStringDrawingTruncatesLastVisibleLine | K.NSStringDrawingUsesLineFragmentOrigin, pa)
                        ty += 17.0
                ns.drawWithRect_options_attributes_(K.NSMakeRect(X0 + 13, ty, tw, th), opt, at)

    # 21.12 (хозяин): свёрнутый кружок живёт в чёлке MacBook. Покой — чёрный, сливается с чёлкой, видны только
    # красные нейроны на «губе» под ней. Работа — чёлка пружиной раздвигается: нейроны слева, состояние справа,
    # ответ выезжает вниз. Фон в чёлке всегда чёрный (в любой теме).
    NEW, NLIP, NWW, NWH, NCHAT = 86.0, 9.0, 560.0, 190.0, 34.0
    VNW = 186.0                                            # 22.12: ширина виртуальной чёлки (как у MacBook Pro 14")

    def ngeo() -> tuple:
        """(центр x окна, ширина чёлки, высота чёлки, полуширина фигуры, низ фигуры) в точках окна (от левого верха)."""
        _, _, nw, nh = S["notch"]
        e, h = S["nx"], S["nh"]
        half = nw / 2 + 3.0 * h + NEW * max(0.0, e)
        bottom = nh if S["chat"] else nh + 2.0 * h + 4.0 * max(0.0, e)
        right = max(half, nw / 2 + NCHAT * h)              # при наведении справа выдвигается значок чата
        return NWW / 2, nw, nh, half, bottom, right

    class NView(K.NSView):
        def isFlipped(self):  # noqa: N802
            return True

        def acceptsFirstMouse_(self, ev):  # noqa: N802  клик сразу, без «первого клика для фокуса»
            return True

        def mouseDown_(self, ev):  # noqa: N802  справа от выреза — мини-чат; нейроны / чёлка — слух вкл/выкл
            S["press"] = time.time()
            ctl = S.get("ctl")
            if ctl is None or not S["notch"]:
                return
            cx, nw = NWW / 2, S["notch"][2]
            x = self.convertPoint_fromView_(ev.locationInWindow(), None).x
            if x > cx + nw / 2 and not S["nbusy"]:
                ctl.chat_(None)
                return
            play("Tink" if S["micoff"] else "Pop", 0.15)       # слух вкл — звонкий тик, выкл — мягкий хлопок
            ctl.hear_(None)

        def drawRect_(self, rect):  # noqa: N802
            if not S["notch"]:
                return
            cx, nw, nh, half, bottom, right = ngeo()
            e, h, now = max(0.0, min(1.2, S["nx"])), S["nh"], time.time()
            black = K.NSColor.colorWithCalibratedWhite_alpha_(0.0, 1.0)
            black.setFill()
            rad = 9.0 + 3.0 * min(1.0, e)
            body = K.NSBezierPath.bezierPath()                     # верх прямой (край экрана), низ скруглён
            body.moveToPoint_(K.NSMakePoint(cx - half, -1))
            body.lineToPoint_(K.NSMakePoint(cx + right, -1))
            body.lineToPoint_(K.NSMakePoint(cx + right, bottom - rad))
            body.appendBezierPathWithArcFromPoint_toPoint_radius_(K.NSMakePoint(cx + right, bottom), K.NSMakePoint(cx + right - rad, bottom), rad)
            body.lineToPoint_(K.NSMakePoint(cx - half + rad, bottom))
            body.appendBezierPathWithArcFromPoint_toPoint_radius_(K.NSMakePoint(cx - half, bottom), K.NSMakePoint(cx - half, bottom - rad), rad)
            body.closePath()
            body.fill()
            lip = 0.0 if S["chat"] else max(0.0, 1.0 - 1.6 * min(1.0, e))   # «губа» под чёлкой — только в покое
            lw = 44.0 + 8.0 * h
            if lip > 0.01:
                black.colorWithAlphaComponent_(lip).setFill()
                K.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    K.NSMakeRect(cx - lw / 2, bottom - 8, lw, NLIP + 8), 6.5, 6.5).fill()
            busy = S["nbusy"]
            st = S["shown"] if busy else "idle"
            ph = now - S["since"]
            ny = (bottom + NLIP / 2 - 0.5) * (1 - min(1.0, e)) + (nh / 2 + 1.0) * min(1.0, e)
            nxc = cx - (nw / 2 + NEW / 2 - 4.0) * min(1.0, e)
            off = S["micoff"] and not busy
            r0, g0, b0 = _RED
            pts = nodes(st, ph, nxc, ny)
            if st != "act" and e > 0.3:
                line = K.NSBezierPath.bezierPath()
                line.moveToPoint_(K.NSMakePoint(pts[0][0], pts[0][1]))
                for x, y, _, _ in pts[1:]:
                    line.lineToPoint_(K.NSMakePoint(x, y))
                K.NSColor.colorWithCalibratedRed_green_blue_alpha_(r0, g0, b0, 0.35 * min(1.0, e)).setStroke()
                line.setLineWidth_(1.0)
                line.stroke()
            for x, y, r, b in pts:
                if off:
                    K.NSColor.colorWithCalibratedWhite_alpha_(0.55, 0.9).setFill()
                else:
                    a = min(1.0, b + (0.40 if st == "idle" else 0.0))
                    K.NSColor.colorWithCalibratedRed_green_blue_alpha_(r0, g0, b0, a).setFill()
                rr = r * (0.8 + 0.2 * min(1.0, e))
                K.NSBezierPath.bezierPathWithOvalInRect_(K.NSMakeRect(x - rr, y - rr, 2 * rr, 2 * rr)).fill()
            if off:                                                # слух выключен — косая черта через нейроны
                sl = K.NSBezierPath.bezierPath()
                sl.moveToPoint_(K.NSMakePoint(nxc - 9, ny + 4))
                sl.lineToPoint_(K.NSMakePoint(nxc + 9, ny - 4))
                sl.setLineWidth_(1.4)
                sl.setLineCapStyle_(K.NSLineCapStyleRound)
                K.NSColor.colorWithCalibratedWhite_alpha_(0.75, 0.95).setStroke()
                sl.stroke()
            ca = (0.0 if busy else 1.0) if S["chat"] else min(1.0, h) * max(0.0, 1.0 - 2.0 * min(1.0, e))
            if ca > 0.02:                                          # значок мини-чата справа от выреза
                ix, iy = cx + nw / 2 + NCHAT / 2 - 1.0, nh / 2 + 1.0
                k = 0.85 + 0.15 * ca
                cl = K.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    K.NSMakeRect(ix - 7.5 * k, iy - 6.0 * k, 15.0 * k, 11.0 * k), 5.0 * k, 5.0 * k)
                cl.moveToPoint_(K.NSMakePoint(ix - 3.5 * k, iy + 5.0 * k))     # хвостик облачка
                cl.lineToPoint_(K.NSMakePoint(ix - 5.5 * k, iy + 8.5 * k))
                cl.lineToPoint_(K.NSMakePoint(ix - 0.5 * k, iy + 5.0 * k))
                cl.setLineWidth_(1.2)
                cl.setLineJoinStyle_(K.NSLineJoinStyleRound)
                K.NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.82 * ca).setStroke()
                cl.stroke()
            if e > 0.35 and busy:                                  # справа — коротко: «Думаю 0:12»
                secs = int(now - (S["run0"] if st == "act" and S["run0"] else S["since"]))
                lab = LABEL.get(st, "") + (f"  {clock(secs)}" if st in ("think", "act") and secs >= 3 else "")
                at = {K.NSFontAttributeName: K.NSFont.monospacedDigitSystemFontOfSize_weight_(12.0, K.NSFontWeightMedium),
                      K.NSForegroundColorAttributeName: K.NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.88 * min(1.0, (e - 0.35) / 0.5))}
                ls = NSString.stringWithString_(lab)
                sz = ls.sizeWithAttributes_(at)
                ls.drawAtPoint_withAttributes_(K.NSMakePoint(cx + nw / 2 + (NEW - sz.width) / 2, nh / 2 + 2.0 - sz.height / 2), at)
            text, ba = S["bub"], min(1.0, max(0.0, (S["bub_t"] - now) / 0.4))
            bi = min(1.0, max(0.0, (now - S["bub_in"]) / 0.28))
            ba *= bi
            if text and ba > 0.01 and not S["chat"]:               # ответ выезжает вниз из чёлки (мини-чат открыт — ответ в нём)
                at = {K.NSFontAttributeName: K.NSFont.systemFontOfSize_(13.0),
                      K.NSForegroundColorAttributeName: K.NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.95 * ba)}
                ns = NSString.stringWithString_(text)
                opt = K.NSStringDrawingUsesLineFragmentOrigin | K.NSStringDrawingTruncatesLastVisibleLine
                r = ns.boundingRectWithSize_options_attributes_(K.NSMakeSize(360, 70), opt, at)
                tw, th = math.ceil(r.size.width) + 1, max(17.0, math.ceil(r.size.height))
                top = bottom + (NLIP if e < 0.3 else 0) + 6 - 12.0 * (1 - bi) ** 2
                bw = tw + 26
                K.NSColor.colorWithCalibratedWhite_alpha_(0.0, 0.94 * ba).setFill()
                K.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    K.NSMakeRect(cx - bw / 2, top, bw, th + 14), 14, 14).fill()
                ns.drawWithRect_options_attributes_(K.NSMakeRect(cx - tw / 2, top + 7, tw, th), opt, at)

    class Ring(K.NSView):
        def drawRect_(self, rect):  # noqa: N802
            left = S["halo"] - time.time()
            if left > 0:                              # Альтрон ведёт мышь — мягкий ореол вокруг курсора
                a = min(1.0, left / 0.3)
                for r, al in ((20, 0.16), (13, 0.22)):
                    col("act", al * a).setFill()
                    K.NSBezierPath.bezierPathWithOvalInRect_(K.NSMakeRect(45 - r, 45 - r, 2 * r, 2 * r)).fill()
                col("act", 0.9 * a).setStroke()
                o = K.NSBezierPath.bezierPathWithOvalInRect_(K.NSMakeRect(45 - 20, 45 - 20, 40, 40))
                o.setLineWidth_(1.5)
                o.stroke()
            p = (time.time() - S["ring"]) / 0.7
            if not 0 <= p <= 1:
                return
            for k, w in ((p, 2.5), (max(0.0, p - 0.25), 1.2)):
                r = 6 + 34 * k
                ring = K.NSBezierPath.bezierPathWithOvalInRect_(K.NSMakeRect(45 - r, 45 - r, 2 * r, 2 * r))
                col("act", (1.0 - p) * 0.95).setStroke()
                ring.setLineWidth_(w)
                ring.stroke()

    class KeyPanel(K.NSPanel):
        def canBecomeKeyWindow(self):  # noqa: N802  в поле можно печатать, не уводя фокус у программы
            return True

    def panel(w: float, h: float, view, clicks: bool):
        p = KeyPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            K.NSMakeRect(0, 0, w, h), K.NSWindowStyleMaskBorderless | K.NSWindowStyleMaskNonactivatingPanel,
            K.NSBackingStoreBuffered, False)
        p.setLevel_(K.NSStatusWindowLevel + 2)
        p.setOpaque_(False)
        p.setBackgroundColor_(K.NSColor.clearColor())
        p.setHasShadow_(False)
        p.setHidesOnDeactivate_(False)
        p.setIgnoresMouseEvents_(not clicks)
        p.setMovableByWindowBackground_(clicks)
        p.setBecomesKeyOnlyIfNeeded_(True)        # клавиатуру берёт только после клика в поле
        p.setCollectionBehavior_(K.NSWindowCollectionBehaviorCanJoinAllSpaces | K.NSWindowCollectionBehaviorStationary
                                 | K.NSWindowCollectionBehaviorFullScreenAuxiliary | K.NSWindowCollectionBehaviorIgnoresCycle)
        v = view.alloc().initWithFrame_(K.NSMakeRect(0, 0, w, h))
        if view is View:                          # светлая тема: под капсулой системное стекло (размытие фона)
            box = K.NSView.alloc().initWithFrame_(K.NSMakeRect(0, 0, w, h))
            gl = K.NSVisualEffectView.alloc().initWithFrame_(K.NSMakeRect(0, 0, 10, 10))
            gl.setMaterial_(K.NSVisualEffectMaterialPopover)
            gl.setBlendingMode_(K.NSVisualEffectBlendingModeBehindWindow)
            gl.setState_(K.NSVisualEffectStateActive)
            gl.setWantsLayer_(True)
            gl.layer().setMasksToBounds_(True)
            gl.setHidden_(True)
            box.addSubview_(gl)
            box.addSubview_(v)
            p.setContentView_(box)
            S["glass"] = gl
        else:
            p.setContentView_(v)
        return p, v

    win, view = panel(W, H, View, True)
    rwin, rview = panel(90, 90, Ring, False)
    nwin, nview = panel(NWW, NWH, NView, True)
    nwin.setMovableByWindowBackground_(False)
    nview.setToolTip_("Нажмите — выключить или включить слух. Правый клик — меню")
    S["nbusy"] = False

    field = K.NSTextField.alloc().initWithFrame_(K.NSMakeRect(X0 + 56, Y0 + 9, PW - 56 - 68, 21))
    field.setFont_(K.NSFont.systemFontOfSize_weight_(14, K.NSFontWeightMedium))
    field.setBezeled_(False)
    field.setDrawsBackground_(False)
    field.setFocusRingType_(K.NSFocusRingTypeNone)
    field.setTextColor_(K.NSColor.whiteColor())
    field.cell().setUsesSingleLineMode_(True)
    field.cell().setScrollable_(True)
    view.addSubview_(field)
    btn = K.NSButton.alloc().initWithFrame_(K.NSMakeRect(X0 + PW - 38, Y0 + 2, 34, 34))
    btn.setBordered_(False)
    btn.setTransparent_(True)
    btn.setTitle_("")
    view.addSubview_(btn)

    def ghost(x: float, w: float, tip: str):
        b = K.NSButton.alloc().initWithFrame_(K.NSMakeRect(x, Y0 + 3, w, PH - 6))
        b.setBordered_(False)
        b.setTransparent_(True)
        b.setTitle_("")
        b.setToolTip_(tip)
        view.addSubview_(b)
        return b

    hideb = ghost(X0 + PW - 65, 26, "Свернуть пилюлю в кружок. Вернуть: нажать на кружок или Control дважды")
    dot = ghost(X0, PH, "Нажмите — выключить или включить слух. Правый клик — меню")
    orb = ghost(X0, 50, "Нажмите — выключить или включить слух. Правый клик — меню")
    btn.setToolTip_("Слух Альтрона вкл/выкл · ■ — остановить ответ")   # 21.12 #218/#219

    def notch_geo():
        """Чёлка на главном экране (со строкой меню): (центр x, верх, ширина, высота) или None."""
        try:
            s0 = K.NSScreen.screens()[0]
            nh = float(s0.safeAreaInsets().top)
            lft, rgt = s0.auxiliaryTopLeftArea(), s0.auxiliaryTopRightArea()
            f = s0.frame()
            if nh > 0 and lft is not None and rgt is not None and lft.size.width > 0 and rgt.size.width > 0:
                x0, x1 = lft.origin.x + lft.size.width, rgt.origin.x
                if x1 - x0 >= 40:
                    return ((x0 + x1) / 2, f.origin.y + f.size.height, x1 - x0, nh)
            # 22.12 (хозяин): Mac без выреза (Mac mini, внешний монитор) — виртуальная чёлка по центру строки меню,
            # та же пилюля-зона, что на MacBook. Размер совпадает с Altron Mini (mini/main.swift notchGeo).
            mb = f.origin.y + f.size.height - (s0.visibleFrame().origin.y + s0.visibleFrame().size.height)
            if not 18 <= mb <= 44:
                mb = float(K.NSStatusBar.systemStatusBar().thickness()) or 24.0
            return (f.origin.x + f.size.width / 2, f.origin.y + f.size.height, VNW, round(mb))
        except Exception:  # noqa: BLE001
            return None

    def apply_mode(force: bool = False) -> None:
        """21.12 (хозяин): свёрнутый вид (бывший кружок в левом углу) живёт в чёлке; развёрнутая пилюля — наверху, как была.
        Чёлки нет или полный экран — кружок / пилюля как раньше."""
        g = notch_geo()
        if g != S["notch"]:
            S["notch"], force = g, True
            if g:
                nwin.setFrameOrigin_(K.NSMakePoint(g[0] - NWW / 2, g[1] - NWH))
        owned = bool(S["notch"]) and notch_owned()                # V3: живую чёлку рисует Altron Mini (ui/notch.html)
        want = bool(S["mini"] and S["notch"] and not S["fs"] and not owned)   # 21.12 (хозяин): чёлка = свёрнутый вид
        hide = bool(owned and not S["fs"])                        # 22.12 (хозяин): работает Altron Mini — окна hud в левом углу нет вообще
        if (want, owned, hide) == S.get("mk") and not force:
            return
        S["mk"], S["nmode"] = (want, owned, hide), want
        if hide:
            win.makeFirstResponder_(None)
            win.orderOut_(None)
            nwin.orderOut_(None)
        elif want:                                   # свёрнуто в чёлку: пилюлю прячем
            win.makeFirstResponder_(None)
            win.orderOut_(None)
            nwin.orderFrontRegardless()
            nview.setNeedsDisplay_(True)
        else:
            nwin.orderOut_(None)
            if not S["fs"] and not win.isVisible():
                win.orderFrontRegardless()

    MINI_FR = DIR / "mini_frame"
    OWNER_F, VIEW_F = DIR / "notch_owner", DIR / "view.json"

    def notch_owned() -> bool:
        """V3: Altron Mini показывает живую чёлку (раз в секунду обновляет notch_owner)."""
        try:
            return time.time() - OWNER_F.stat().st_mtime < 3.0
        except OSError:
            return False

    def chat_open() -> bool:
        """Мини-чат (Altron Mini) открыт под чёлкой: файл mini_frame «x y w h» и такое окно на экране."""
        try:
            x, y, w, h = (float(v) for v in MINI_FR.read_text().split()[:4])
            g = S["notch"]                                   # окно не у чёлки (открыто от значка/пилюли) — не мешает
            if not g or y > g[3] + 6 or x > g[0] + g[2] / 2 + NEW + 10 or x + w < g[0] - g[2] / 2 - NEW - 10:
                return False
            import Quartz as Q
            wins = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID)
        except Exception:  # noqa: BLE001
            return False
        for wi in wins or []:
            if "Altron Mini" not in str(wi.get("kCGWindowOwnerName", "")) or wi.get("kCGWindowAlpha", 1) <= 0:
                continue
            b = wi.get("kCGWindowBounds") or {}
            if abs(b.get("X", -1e9) - x) <= 3 and abs(b.get("Y", -1e9) - y) <= 3 \
                    and abs(b.get("Width", 0) - w) <= 3 and abs(b.get("Height", 0) - h) <= 3:
                return True
        return False

    def set_mini(on: bool) -> None:
        S["mini"] = on
        for w in (field, btn, hideb, orb):
            w.setHidden_(on)
        dot.setHidden_(not on)
        try:
            MINI_F.touch() if on else MINI_F.unlink(missing_ok=True)
        except OSError:
            pass
        if on:
            win.makeFirstResponder_(None)
        view.setNeedsDisplay_(True)
        if "ctl" in S:
            apply_mode()

    def mouse_ns() -> tuple[float, float]:
        """Где мышь (точки, от левого низа главного экрана). Для проверки — «мышь» из файла test_mouse (x y от левого верха)."""
        try:
            if time.time() - TEST_MOUSE.stat().st_mtime < 20:
                tx, ty = (float(v) for v in TEST_MOUSE.read_text().split()[:2])
                return tx, K.NSScreen.screens()[0].frame().size.height - ty
        except (OSError, ValueError):
            pass
        m = K.NSEvent.mouseLocation()
        return m.x, m.y

    def read_theme() -> None:
        try:
            mt = THEME_F.stat().st_mtime
        except OSError:
            mt = 0.0
        if mt == S["tmt"]:
            return
        S["tmt"] = mt
        try:
            light = THEME_F.read_text(encoding="utf-8").strip().lower() == "light"
        except OSError:
            light = False
        if light == S["light"] and S["n"]:
            return
        S["light"] = light
        try:                                   # курсор в поле и подсказки кнопок — под тему
            win.setAppearance_(K.NSAppearance.appearanceNamed_(
                "NSAppearanceNameAqua" if light else "NSAppearanceNameDarkAqua"))
        except Exception:  # noqa: BLE001
            pass
        field.setTextColor_(ink(1.0))
        S["hint"] = ""                         # подсказку в поле перерисовать новым цветом
        S["c"] = list(pal(S["shown"]))
        view.setNeedsDisplay_(True)

    def pause_check() -> None:
        """«Пауза на 1 час»: время вышло — слух обратно; включили руками раньше — паузу забыть."""
        try:
            until = float(PAUSE_F.read_text())
        except (OSError, ValueError):
            return
        if not MIC_OFF.exists():
            PAUSE_F.unlink(missing_ok=True)
        elif time.time() > until:
            MIC_OFF.unlink(missing_ok=True)
            PAUSE_F.unlink(missing_ok=True)
            S["micoff"] = False
            bubble("Пауза кончилась — снова слушаю.", 4)

    def hint(st: str) -> None:
        secs = int(time.time() - (S["run0"] if st == "act" and S["run0"] else S["since"]))
        base = "Микрофон выключен, пишите" if st == "idle" and S["micoff"] else HINT.get(st, "")
        h = base + (f"  {clock(secs)}" if st in ("think", "act") and secs >= 3 else "")
        if h != S["hint"]:
            S["hint"] = h
            field.setPlaceholderAttributedString_(NSAttributedString.alloc().initWithString_attributes_(
                h, attrs(14, 0.5 if st == "idle" else 0.92, K.NSFontWeightMedium)))

    def clock(secs: int) -> str:
        return f"{secs} с" if secs < 60 else f"{secs // 60}:{secs % 60:02d}"

    def bubble(text: str, secs: float) -> None:
        now = time.time()
        if not S["bub"] or now > S["bub_t"]:           # новый пузырь — плавно выезжает
            S["bub_in"] = now
        S["bub"], S["bub_t"] = text, now + secs

    def place() -> None:
        """Сохранённое место или левый верх главного экрана (под строкой меню / вырезом)."""
        scr = K.NSScreen.mainScreen() or K.NSScreen.screens()[0]
        f, v = scr.frame(), scr.visibleFrame()
        top = v.origin.y + v.size.height
        try:
            top = min(top, f.origin.y + f.size.height - scr.safeAreaInsets().top)
        except AttributeError:
            pass
        x, y = f.origin.x + 4, top - H + 4
        try:
            d = json.loads(POS.read_text())
            ptop = float(d["top"]) if "top" in d else float(d["y"]) + 92      # старый формат: низ окна высотой 92
            if any(K.NSPointInRect(K.NSMakePoint(d["x"] + 40, ptop - 20), s.frame()) for s in K.NSScreen.screens()):
                x, y = float(d["x"]), ptop - H
        except (OSError, ValueError, KeyError, TypeError):
            pass
        win.setFrameOrigin_(K.NSMakePoint(x, y))
        S["pos"] = (x, y)

    def read_state() -> None:
        try:
            mt = STATE_F.stat().st_mtime
            if mt != S["mt"]:
                S["mt"] = mt
                d = json.loads(STATE_F.read_text(encoding="utf-8"))
                S.update(state=str(d.get("state", "idle")), text=str(d.get("text", "")), t=float(d.get("t", 0)))
        except (OSError, ValueError):
            pass
        try:
            mt = POINT_F.stat().st_mtime
            if mt != S["pmt"]:
                first, S["pmt"] = S["pmt"] == 0.0, mt
                x, y = (float(v) for v in POINT_F.read_text().split()[:2])
                if not first and time.time() - mt < 2:
                    f = (K.NSScreen.screens()[0]).frame()          # координаты кликов — от левого верха главного экрана
                    rwin.setFrameOrigin_(K.NSMakePoint(x - 45, f.size.height - y - 45))
                    S["ring"] = time.time()
                    rwin.orderFrontRegardless()
        except (OSError, ValueError):
            pass

    def front_fullscreen() -> bool:
        """Передняя программа развёрнута на весь экран, где стоит пилюля? (раз в секунду, без новых разрешений)"""
        try:
            import Quartz as Q
            fa = K.NSWorkspace.sharedWorkspace().frontmostApplication()
            pid = int(fa.processIdentifier()) if fa else 0
            scr = K.NSScreen.screens()
            mh = scr[0].frame().size.height
            f = win.frame()
            cx, cy = f.origin.x + X0 + PW / 2, f.origin.y + f.size.height - Y0 - PH / 2
            fr = next((s.frame() for s in scr if s.frame().origin.x <= cx <= s.frame().origin.x + s.frame().size.width
                       and s.frame().origin.y <= cy <= s.frame().origin.y + s.frame().size.height), scr[0].frame())
            rect = (fr.origin.x, mh - (fr.origin.y + fr.size.height), fr.size.width, fr.size.height)
            wins = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID)
        except Exception:  # noqa: BLE001
            return False
        return is_fullscreen(wins, pid, rect, os.getpid())

    def lights_under_mouse() -> bool:
        """Мышь стоит на кнопках закрыть/свернуть/развернуть окна, которые лежат под пилюлей?"""
        nx, ny = mouse_ns()
        f = win.frame()
        mh = K.NSScreen.screens()[0].frame().size.height
        mx, my = nx, mh - ny                                        # координаты от левого верха главного экрана
        px, py = f.origin.x + X0, mh - (f.origin.y + f.size.height) + Y0   # пилюля в тех же координатах
        if not (px - 4 <= mx <= px + (PH if S["mini"] else PW) + 4 and py - 4 <= my <= py + PH + 4):
            return False
        try:
            import Quartz as Q
            wins = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID)
        except Exception:  # noqa: BLE001
            return False
        me = os.getpid()
        for w in wins or []:
            if w.get("kCGWindowLayer", 1) != 0 or w.get("kCGWindowOwnerPID") == me:
                continue
            b = w.get("kCGWindowBounds") or {}
            x, y, ww, hh = b.get("X", 0), b.get("Y", 0), b.get("Width", 0), b.get("Height", 0)
            if ww < 120 or hh < 60 or not (x <= mx <= x + ww and y <= my <= y + hh):
                continue
            if S["mini"] or mx >= px + PW - 70:                     # кнопки пилюли (🎙/■, «–») и кружок — нажимаются
                return x <= mx <= x + 96 and y <= my <= y + 32      # самое верхнее окно под мышью: зона трёх кнопок
            return y <= my <= y + 52                                 # 21.12 #206: вся полоса заголовка/панели чужого окна
        return False

    def touch(p: Path) -> None:
        try:
            p.parent.mkdir(exist_ok=True)
            p.touch()
        except OSError:
            pass

    class Ctl(NSObject):
        @objc.typedSelector(b"v@:@")
        def send_(self, sender):  # noqa: N802  Enter в поле — команда Альтрону, как сказанная
            t = str(field.stringValue()).strip()
            if not t:
                return
            win.makeFirstResponder_(None)             # отдать клавиатуру обратно программе
            if subprocess.run(["pgrep", "-f", "core/(listen|greeter)[.]py"], capture_output=True).returncode != 0:
                bubble("Слух Альтрона выключен — запустите Altron. Текст сохранил.", 6)
                return
            try:
                CMD.write_text(t, encoding="utf-8")
            except OSError:
                bubble("Не смог передать команду (диск Altron?).", 6)
                return
            field.setStringValue_("")                 # 21.12 #205: стираем только когда команда записана
            _write(STATE_F, json.dumps({"state": "think", "text": t, "t": time.time()}, ensure_ascii=False))

        @objc.typedSelector(b"v@:@")
        def press_(self, sender):  # noqa: N802  кнопка: в покое — «слушай меня», иначе — «стоп»
            st = S["shown"]
            S["press"] = time.time()
            play("Pop" if st != "idle" else "Tink", 0.25)
            if st in ("think", "speak", "act"):        # ■ во время ответа — отменить ответ
                touch(STOP_FLAG)
                _write(STATE_F, json.dumps({"state": "idle", "text": "", "t": time.time()}))
                bubble("Остановил.", 2.5)
            elif st == "listen":                         # ■ пока слушает — выключить микрофон совсем
                touch(MIC_OFF)
                touch(STOP_FLAG)
                S["mute"], S["micoff"] = time.time() + 4, True
                _write(STATE_F, json.dumps({"state": "idle", "text": "", "t": time.time()}))
                bubble("Микрофон выключен. Нажмите 🎙, чтобы включить.", 4)
            elif MIC_OFF.exists():                       # 🎙 — включить микрофон обратно
                MIC_OFF.unlink(missing_ok=True)
                S["micoff"] = False
                bubble("Включаю микрофон… несколько секунд.", 6)
            else:                                        # слух не слышит (или ещё грузится) — «слушай меня»
                touch(PTT_FLAG)

        @objc.typedSelector(b"v@:@")
        def collapse_(self, sender):  # noqa: N802  «–» на пилюле: свернуть в кружок (процесс живёт)
            set_mini(True)
            play("Pop", 0.15)
            bubble("Свернул. Нажмите на кружок или Control дважды — вернусь.", 5.0)

        @objc.typedSelector(b"v@:@")
        def expand_(self, sender):  # noqa: N802  клик по кружку
            set_mini(False)
            play("Tink", 0.15)

        @objc.typedSelector(b"v@:@")
        def chat_(self, sender):  # noqa: N802  21.12: мини-чат из значка (Altron Mini) — открыть/закрыть
            S["press"] = time.time()
            play("Morse", 0.12)                                  # свой лёгкий звук для чата
            if subprocess.run(["pgrep", "-f", "Altron Mini.app/Contents/MacOS"], capture_output=True).returncode == 0:
                K.NSDistributedNotificationCenter.defaultCenter().postNotificationName_object_userInfo_deliverImmediately_(
                    "com.altron.mini.toggle", None, None, True)
            elif MINI_APP.exists():
                subprocess.Popen(["open", "-g", "-a", str(MINI_APP), "--args", "--show"])
            else:
                bubble("Мини-чат не установлен (mini/build.sh).", 5)

        @objc.typedSelector(b"v@:@")
        def caps_(self, sender):  # noqa: N802
            on = CAP_OFF.exists()
            CAP_OFF.unlink(missing_ok=True) if on else touch(CAP_OFF)
            S["caps"], S["live"] = on, ""
            bubble("Подписи включены: только то, что сказано Альтрону." if on else "Подписи скрыты.", 3)

        @objc.typedSelector(b"v@:@")
        def hear_(self, sender):  # noqa: N802
            PAUSE_F.unlink(missing_ok=True)
            if MIC_OFF.exists():
                MIC_OFF.unlink(missing_ok=True)
                S["micoff"] = False
                bubble("Включаю слух… несколько секунд.", 5)
            else:
                touch(MIC_OFF)
                touch(STOP_FLAG)
                S["mute"], S["micoff"] = time.time() + 4, True
                bubble("Слух выключен. Нажмите на кружок — включу.", 4)

        @objc.typedSelector(b"v@:@")
        def rtmode_(self, sender):  # noqa: N802  21.12: быстрый разговор (OpenAI Realtime) — флаг, слух подхватит сам
            import realtime_mode as RT
            if not RT.wanted() and MIC_OFF.exists():
                bubble("Сначала включите слух — быстрый режим работает через микрофон.", 4)
                return
            on = not RT.wanted()
            RT.set_on(on, "menu")
            bubble("Быстрый режим: говорите без имени. «Обычный режим» — выход." if on else "Обычный режим.", 4)

        @objc.typedSelector(b"v@:@")
        def pause_(self, sender):  # noqa: N802
            touch(MIC_OFF)
            _write(PAUSE_F, f"{time.time() + 3600:.0f}")
            S["mute"], S["micoff"] = time.time() + 4, True
            bubble(f"Пауза: слух вернётся в {time.strftime('%H:%M', time.localtime(time.time() + 3600))}.", 4)

        @objc.typedSelector(b"v@:@")
        def gone_(self, sender):  # noqa: N802  21.12 (хозяин): убрать пилюлю совсем; сторож не поднимает (файл quit)
            play("Pop", 0.15)
            stop()

        def menuNeedsUpdate_(self, m):  # noqa: N802
            m.removeAllItems()

            def add(t: str, sel: bytes | None) -> None:
                it = m.addItemWithTitle_action_keyEquivalent_(t, sel, "")
                if sel:
                    it.setTarget_(self)
                else:
                    it.setEnabled_(False)
            add("Открыть мини-чат", b"chat:")
            try:   # 21.12: быстрый разговор — с ценой минуты и расходом за сегодня
                add(__import__("realtime_mode").menu_title(), b"rtmode:")
            except Exception:  # noqa: BLE001
                pass
            if S["mini"]:
                add("Развернуть пилюлю", b"expand:")
            m.addItem_(K.NSMenuItem.separatorItem())
            add("Показывать подписи" if CAP_OFF.exists() else "Скрыть подписи", b"caps:")
            if MIC_OFF.exists():
                add("Включить слух", b"hear:")
                try:
                    add(f"Пауза до {time.strftime('%H:%M', time.localtime(float(PAUSE_F.read_text())))}", None)
                except (OSError, ValueError):
                    pass
            else:
                add("Выключить слух", b"hear:")
                add("Пауза на 1 час", b"pause:")
            m.addItem_(K.NSMenuItem.separatorItem())
            add("Убрать с экрана", b"gone:")       # вернуть: значок Альтрона в строке меню → «Показать пилюлю»

        # 21.12 #244: обработчики старого меню пилюли (toggle_/focus_/mic_/stopall_/sounds_/quit_) убраны — меню в mini/main.swift

        @objc.typedSelector(b"v@:@")
        def tick_(self, timer):  # noqa: N802
            try:
                self.step()
            except Exception as e:  # noqa: BLE001  одна ошибка кадра не должна убивать пилюлю
                if time.time() - S.get("err_t", 0) > 30:
                    S["err_t"] = time.time()
                    _write(DIR / "err.log", f"{time.strftime('%H:%M:%S')} {type(e).__name__}: {e}")

        def step(self):
            now = time.time()
            S["n"] += 1
            if S.get("calm") and S["n"] % (4 if S.get("hid") else 3):   # 21.12 #216: в покое ~10 кадров/с; окна скрыты (чёлку рисует Mini) — ~7
                return
            if S.get("hid") and S["n"] % 2:           # V3 аудит п.10: оба окна скрыты — и в работе хватает 15 кадров/с
                return
            nx, ny = mouse_ns()                      # клики ловим только на самой капсуле, всё вокруг — насквозь
            f = win.frame()
            lx, ly = nx - f.origin.x, f.origin.y + f.size.height - ny
            inside = X0 - 2 <= lx <= X0 + (PH if S["mini"] else PW) + 2 and Y0 - 2 <= ly <= Y0 + PH + 2
            ign = S["dodge"] or not inside
            if ign != S["ign"]:
                S["ign"] = ign
                win.setIgnoresMouseEvents_(ign)
                _write(DIR / "hit", "through" if ign else "pill")
            if S["n"] % 8 == 0:
                for key, fl in (("smt", SHOW_F), ("fmt", FOCUS_F)):
                    try:
                        mt = fl.stat().st_mtime
                    except OSError:
                        continue
                    if mt != S[key]:
                        first, S[key] = S[key] == 0.0, mt
                        if (now - mt < 5 or not first) and not notch_owned():   # 22.12: при Mini пилюлю в углу не показываем
                            if not win.isVisible():
                                win.orderFrontRegardless()
                            set_mini(False)
                            if key == "fmt":
                                focus()
                            else:
                                bubble("Я здесь. «–» справа — свернуть.", 3.5)
            if S["n"] % 30 == 0:                     # 21.12 #206: видео/презентация/игра на весь экран — пилюля прячется
                fs = front_fullscreen()
                if fs != S["fs"]:
                    S["fs"] = fs
                    _write(DIR / "fullscreen", "1" if fs else "0")
                    if fs:
                        win.orderOut_(None)
                        nwin.orderOut_(None)
                    apply_mode(True)                 # чёлка или пилюля — решает apply_mode
            if S["n"] % 60 == 0:                     # экран сменили (внешний монитор главный) — чёлка есть/нет
                apply_mode()
            read_state()                             # каждый кадр: смена состояния видна через ~30 мс
            cur = S["state"]
            if cur not in LABEL or now - S["t"] > TTL[cur] or stale_step({"state": cur, "text": S.get("text", ""), "t": S["t"]}, now):
                cur = "idle"
            speech = cur == "listen"                    # слух прямо сейчас ловит речь
            S["speech"] = speech
            if S["n"] % 6 == 0:                          # микрофон включён и слух жив = файл громкости свежий
                try:
                    S["hear"] = now - LEVEL_F.stat().st_mtime < 2.5
                except OSError:
                    S["hear"] = False
                S["micoff"] = MIC_OFF.exists()
                on = S["hear"] and not S["micoff"]
                if S["hear_on"] is not None and on != S["hear_on"] and now - S["press"] > 6:   # после клика уже прозвучало
                    play("Bottle" if on else "Pop", 0.14)   # начал слушать / перестал
                S["hear_on"] = on
            if cur in ("idle", "listen"):               # «Слушаю» горит всё время, пока микрофон слушает (как у Skydive)
                cur = "listen" if S["hear"] and not S["micoff"] and now > S["mute"] else "idle"
            if cur == "listen" and S["n"] % 3 == 0:
                try:
                    S["lv"] += (min(1.0, float(LEVEL_F.read_text()) * 14.0) - S["lv"]) * 0.5
                    lm = LIVE.stat().st_mtime
                    raw = LIVE.read_text(encoding="utf-8").strip()[:160] if speech and S["t"] - 1 < lm and now - lm < 6 else ""
                    S["live"] = raw if raw and S["caps"] and WAKE_CAP.search(raw) else ""
                    S["wake"] = bool(raw and WAKE_CAP.search(raw))      # V3: чёлка раскрывается на «Альтрон», а не на любую речь
                except (OSError, ValueError):
                    pass
            if cur != S["shown"]:
                prev = S["shown"]
                if cur == "think" and prev in ("idle", "listen"):
                    play("Tink", 0.20)                    # команда принята
                elif cur == "act" and prev != "act":
                    play("Tink", 0.16)                    # начал действовать
                elif cur in ("idle", "listen") and prev in ("act", "think", "speak") and now - S["press"] > 1.0 \
                        and now - S["run0"] > 1.5 and S["run0"]:
                    play("Glass", 0.10)                   # готово
                S["shown"], S["since"] = cur, now
                if cur != "listen":
                    S["live"], S["lv"], S["wake"] = "", 0.0, False
            S["glow"] += ((0.0 if cur == "idle" else 1.0) - S["glow"]) * 0.2
            if S["n"] % 30 == 0 or S["n"] == 1:        # тема (светлая/тёмная) — как в Altron Chat
                read_theme()
                S["caps"] = not CAP_OFF.exists()
                pause_check()
            tc = pal(cur)
            S["c"] = [c + (t - c) * 0.16 for c, t in zip(S["c"], tc)]
            text = S["live"] if cur == "listen" else "" if cur == "think" and not S["caps"] else S["text"]
            woke = bool(speech and (S.get("wake") or now - S["idle_t"] < 8.0))   # имя прозвучало или продолжение разговора
            if S["n"] % 10 == 0:                          # V3: ошибка из hud.error() — ждёт, пока Альтрон договорит
                try:
                    mt = ERR_F.stat().st_mtime
                    if mt != S.get("emt"):
                        e = json.loads(ERR_F.read_text(encoding="utf-8")) if S.get("emt") is not None or now - mt < 60 else {}
                        S["emt"] = mt
                        if e.get("text") and now - float(e.get("t", 0)) < 60:
                            S["etext"], S["eat"], S["euntil"] = e["text"], float(e["t"]), 0.0
                except (OSError, ValueError):
                    S["emt"] = S.get("emt") or 0
            if S.get("etext"):
                if cur in ("think", "speak", "act") and now - S["eat"] < 60:
                    S["euntil"] = 0.0                     # ещё говорит/делает — покажем потом
                elif not S["euntil"]:
                    S["euntil"] = now + 4.0
                elif now > S["euntil"]:
                    S["etext"] = ""
            if S["state"] == "error" and now - S["t"] < TTL["error"] and S.get("et_old") != S["t"]:
                S["et_old"] = S["t"]; S["etext"], S["eat"], S["euntil"] = S["text"], now, now + 4.0
            err = bool(S.get("etext")) and S.get("euntil", 0) > now and cur in ("idle", "listen") and not woke   # речь хозяина важнее
            if err and S.get("esnd") != S["eat"]:
                S["esnd"] = S["eat"]; play("Funk", 0.12)   # V3: ошибка — короткий тихий звук один раз
            vj = json.dumps({"st": "error" if err else cur, "speech": woke, "voice": bool(speech), "text": S["etext"] if err else text if cur != "think" else "", "micoff": bool(S["micoff"]),
                             "fs": bool(S["fs"]), "t0": S["run0"] or S["since"]}, ensure_ascii=False)
            if vj != S.get("vj"):                     # V3: состояние для живой чёлки (Altron Mini → ui/notch.html)
                S["vj"] = vj
                _write(VIEW_F, vj)
            if cur in ("think", "speak", "act"):         # одна задача = всё, что идёт без паузы дольше 4 с
                if not S["run0"]:
                    S["run0"], S["steps"] = now, []
                S["idle_t"] = now
                if cur == "act" and text and (not S["steps"] or S["steps"][-1] != text):
                    S["steps"].append(text)
            elif S["run0"] and now - S["idle_t"] > 4.0:
                S["run0"], S["steps"] = 0.0, []
            el = int(now - S["run0"]) if S["run0"] else 0
            if cur == "act" and (len(S["steps"]) > 1 or el >= 8):
                S["head"] = f"Шаг {len(S['steps'])}" if len(S["steps"]) > 1 else ""      # время и «стоп» уже есть в самой пилюле
                S["prev"] = S["steps"][-2][:70] if len(S["steps"]) > 1 else ""
            elif cur != "idle" or now > S["bub_t"]:
                S["head"], S["prev"] = "", ""
            if cur != "idle" and text:                 # пузырь держится ещё 5 с после конца (как ответ на экране)
                bubble(text, 5.0)
                if text != S["err"] and ERR_RE.search(text):   # 21.12 #230: не только в начале фразы
                    S["err"] = text
                    play("Basso", 0.14)                   # не получилось
            if S["n"] % 15 == 0:                         # ответ пришёл в спрятанное окно Altron Chat
                try:
                    um = UNREAD_F.stat().st_mtime
                    if um != S["umt"]:
                        first, S["umt"] = S["umt"] == 0.0, um
                        if not first and now - um < 5 and cur in ("idle", "listen"):
                            play("Pop", 0.2)
                            bubble("Ответ готов — откройте Altron Chat (⌥⇧Space).", 7.0)
                except OSError:
                    S["umt"] = -1.0
            if S["n"] == 45 and not TIP_F.exists():      # первый запуск — как пользоваться
                bubble("Control дважды — написать команду. ■ — стоп. Меня можно перетащить.", 10.0)
                touch(TIP_F)
            if S["n"] % 3 == 0:                          # мышь на «светофоре» окна под пилюлей — пилюля не мешает
                dodge = False if win.isKeyWindow() else lights_under_mouse()
                if dodge != S["dodge"]:
                    S["dodge"] = dodge
                    _write(DIR / "dodge", "1" if dodge else "0")
            ta = 0.16 if S["dodge"] else 1.0
            if abs(S["alpha"] - ta) > 0.01:
                S["alpha"] += (ta - S["alpha"]) * 0.35
                win.setAlphaValue_(S["alpha"])
            if S["n"] % 6 == 0:
                hint(cur)
            if S["n"] % 30 == 0:                       # V3: где пилюля (x y w h, от левого низа) — панель Altron Mini открывается справа от неё
                if win.isVisible():
                    fr = win.frame()
                    _write(DIR / "pill_frame", f"{fr.origin.x + X0:.0f} {fr.origin.y + H - Y0 - PH:.0f} {PH if S['mini'] else PW:.0f} {PH:.0f}")
                else:
                    (DIR / "pill_frame").unlink(missing_ok=True)
            if S["n"] % 30 == 0:                       # перетащили — запомнить место
                o = win.frame().origin
                if S["pos"] != (o.x, o.y):
                    S["pos"] = (o.x, o.y)
                    try:
                        POS.write_text(json.dumps({"x": o.x, "top": o.y + H}))
                    except OSError:
                        pass
            settled = True
            if S["nmode"] and S["n"] % 6 == 0:
                ch = chat_open()
                if ch != S["chat"]:
                    S["chat"] = ch
                    _write(DIR / "notch_chat", "1" if ch else "0")   # для проверки
            if S["nmode"]:                             # чёлка: пружина раздвигания и наведения
                S["nbusy"] = cur in ("think", "speak", "act") or S["speech"]
                cx, _, nh, half, bottom, right = ngeo()
                fo = nwin.frame().origin
                mx, my = nx - fo.x, fo.y + NWH - ny           # мышь в точках окна чёлки (от левого верха)
                nin = cx - half - 3 <= mx <= cx + max(right, S["notch"][2] / 2 + NCHAT) + 3 and -2 <= my <= bottom + (NLIP if S["nx"] < 0.3 else 0) + 3
                if nin == S["nign"]:
                    S["nign"] = not nin
                    nwin.setIgnoresMouseEvents_(not nin)
                for k, v, t in (("nx", "nv", 1.0 if S["nbusy"] or S["chat"] else 0.0), ("nh", "nhv", 1.0 if nin else 0.0)):
                    S[v] = S[v] * 0.68 + (t - S[k]) * 0.14
                    S[k] += S[v]
                    if abs(t - S[k]) < 0.003 and abs(S[v]) < 0.003:
                        S[k], S[v] = t, 0.0
                    else:
                        settled = False
            busy = not settled or cur in ("think", "speak", "act") or now < S["bub_t"] + 0.5 or now - S["press"] < 0.5 \
                or abs(S["alpha"] - ta) > 0.01 or S["glow"] > 0.04 and cur == "idle"
            S["hid"] = not win.isVisible() and not nwin.isVisible() and not rwin.isVisible()
            if not S["hid"] and (busy or S["n"] % (2 if cur == "listen" else 5) == 0):   # в покое 6 раз в секунду; скрытые окна не рисуем (V3 аудит п.10)
                if S["nmode"]:
                    nview.setNeedsDisplay_(True)
                else:
                    view.setNeedsDisplay_(True)
            S["calm"] = not busy and cur in ("idle", "listen") and S["lv"] < 0.05 and S["ign"] is True \
                and S["halo"] <= now and not rwin.isVisible() and not win.isKeyWindow()
            if S["n"] % 2 == 0:                        # Альтрон повёл мышь? (cursor: длительность в секундах)
                try:
                    cm = CURSOR_F.stat().st_mtime
                    if cm != S["cmt"]:
                        first, S["cmt"] = S["cmt"] == 0.0, cm
                        if not first and now - cm < 2:
                            S["halo"] = now + float(CURSOR_F.read_text()) + 0.9
                except (OSError, ValueError):
                    pass
            if S["halo"] > now:
                m = K.NSEvent.mouseLocation()
                rwin.setFrameOrigin_(K.NSMakePoint(m.x - 45, m.y - 45))
                if not rwin.isVisible():
                    rwin.orderFrontRegardless()
                rview.setNeedsDisplay_(True)
            elif rwin.isVisible():
                if now - S["ring"] > 0.75:
                    rwin.orderOut_(None)
                else:
                    rview.setNeedsDisplay_(True)

    ctl = Ctl.alloc().init()
    field.setTarget_(ctl)
    field.setAction_(b"send:")
    btn.setTarget_(ctl)
    btn.setAction_(b"press:")
    hideb.setTarget_(ctl)
    hideb.setAction_(b"collapse:")
    for b in (dot, orb):                          # 21.12 (хозяин): клик по кружку / нейронам — выключить слух, ещё клик — включить
        b.setTarget_(ctl)
        b.setAction_(b"hear:")
    menu = K.NSMenu.alloc().initWithTitle_("Альтрон")   # правый клик / Control-клик — меню (собирается при открытии)
    menu.setAutoenablesItems_(False)
    menu.setDelegate_(ctl)
    for w in (view, dot, orb, btn, hideb, field, nview):
        w.setMenu_(menu)
    S["ctl"] = ctl
    # 22.12 (хозяин): старый угловой чат не показываем — с первого запуска пилюля свёрнута в чёлку (настоящую или виртуальную).
    # Развернуть можно из меню; выбор запоминается (MINI_F), повторно не сворачиваем.
    first = ROOT / "cache" / "hud_mini_default"
    if not first.exists():
        try:
            MINI_F.parent.mkdir(parents=True, exist_ok=True); MINI_F.touch(); first.touch()
        except OSError:
            pass
    set_mini(MINI_F.exists())
    place()
    hint("idle")
    if not notch_owned():                            # 22.12: Mini уже держит чёлку — без мигания в углу
        win.orderFrontRegardless()
    win.makeFirstResponder_(None)
    apply_mode(True)

    def focus() -> None:
        """Курсор в поле пилюли, не переключая программу (панель без активации). Из чёлки — развернуть пилюлю."""
        if notch_owned():                            # 22.12: чат ведёт Altron Mini — угловую пилюлю не разворачиваем
            return
        if not win.isVisible():
            win.orderFrontRegardless()
        if S["mini"]:
            set_mini(False)
        win.makeKeyWindow()
        win.makeFirstResponder_(field)
        _write(DIR / "focus", f"{time.time():.1f}")      # отметка для проверки: поле получило курсор

    # значок в строке меню и выпадающий мини-чат — у Altron Mini.app (mini/main.swift); поднимаем его вместе с пилюлей
    if MINI_APP.exists():
        subprocess.Popen(["open", "-g", "-a", str(MINI_APP)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Control дважды — курсор в поле (как горячая клавиша у Skydive); Esc — отдать клавиатуру обратно
    taps = {"t": 0.0, "down": False}
    other = K.NSEventModifierFlagShift | K.NSEventModifierFlagOption | K.NSEventModifierFlagCommand

    def on_flags(ev) -> None:
        fl = ev.modifierFlags()
        if fl & K.NSEventModifierFlagControl and not fl & other:
            if not taps["down"]:
                taps["down"] = True
                now = time.time()
                if now - taps["t"] < 0.4:
                    taps["t"] = 0.0
                    focus()
                else:
                    taps["t"] = now
        else:
            taps["down"] = False
            if fl & other:
                taps["t"] = 0.0

    def on_key(ev) -> None:                # Control+буква — это не «двойное нажатие»
        taps["t"] = 0.0

    def local_key(ev):
        if ev.keyCode() == 53 and win.isKeyWindow():
            field.setStringValue_("")
            win.makeFirstResponder_(None)
            return None
        return ev

    keep = [K.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(K.NSEventMaskFlagsChanged, on_flags),
            K.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(K.NSEventMaskKeyDown, on_key),
            K.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(K.NSEventMaskKeyDown, local_key),
            K.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(K.NSEventMaskFlagsChanged, lambda ev: (on_flags(ev), ev)[1])]
    S["keep"] = keep
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(1 / 30, ctl, b"tick:", None, True)
    try:
        app.run()
    finally:
        PID.unlink(missing_ok=True)


if __name__ == "__main__":
    if "--demo" in sys.argv:              # показать по очереди все состояния (окно должно быть запущено)
        for st, tx in (("listen", ""), ("think", "какая завтра погода"), ("speak", "Завтра ясно, до плюс пяти."),
                       ("act", "Открываю Safari"), ("idle", "")):
            show(st, tx)
            time.sleep(3)
    else:
        main()

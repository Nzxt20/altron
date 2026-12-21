"""Камера внимания: смотрит ли хозяин на MacBook, когда говорит.

Камеру держит отдельный помощник ~/Applications/AltronGaze.app (исходник core/gaze_cam.swift, Apple Vision):
он включает встроенную камеру только на время фразы и отдаёт сюда числа (поворот головы), кадры не
сохраняются и никуда не уходят. Здесь — решение и врезки в слух (core/listen.py):

  begin()   — слух услышал начало речи: камера включается (в фоне, слух не ждёт)
  cancel()  — это был шум: камера гаснет
  snap()    — фраза кончилась: забрать числа и сразу погасить камеру (в фоне, пока идёт распознавание)
  verdict() — "looking" | "away" | "none" (лица не видно / нет доступа / выключено) — ждёт не дольше gaze.wait
  address() — смотрит + уверенная русская речь → обращение без слова «Альтрон»
  away()    — отвернулся → «стоп/тихо» и перебивание словами не обрывают ответ

Настройки: config.yaml → gaze. Голосом: «включи/выключи камеру внимания» (cache/voice_prefs.json: gaze_on).
Запуск руками: venv/bin/python core/gaze.py build | ask | status | bench | quit
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = Path.home() / "Applications" / "AltronGaze.app"
BIN = APP / "Contents" / "MacOS" / "AltronGaze"
SRC = ROOT / "core" / "gaze_cam.swift"
FRAMES = ROOT / "tests" / "gaze_frames"       # размеченные кадры для проверки: look_*.jpg, away_*.jpg, none_*.jpg
ADDR = ("127.0.0.1", 47811)
DEFAULTS = {"enabled": True, "address": False, "address_mode": "command", "guard_stop": True, "yaw": 16, "pitch_min": -20, "pitch_max": 35, "min_face": 0.07,
            "min_frames": 2, "wake_need": "off", "min_lp": -0.45, "max_nsp": 0.35, "min_words": 2, "wait": 0.3, "linger": 0.9,
            "idle_cam": False}   # audit2112 #23: в ожидании (никто не звал) камеру не включать на каждую фразу комнаты
PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleDisplayName</key><string>Альтрон — камера внимания</string>
<key>CFBundleName</key><string>AltronGaze</string>
<key>CFBundleExecutable</key><string>AltronGaze</string>
<key>CFBundleIdentifier</key><string>local.altron.gaze</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>LSUIElement</key><true/>
<key>NSCameraUsageDescription</key><string>Альтрон на секунду смотрит, повернуты ли вы к MacBook, когда говорите. Кадры не сохраняются и никуда не отправляются.</string>
</dict></plist>
"""

_lock = threading.Lock()
_st = {"res": None, "th": None, "t0": 0.0, "on": False, "dl": None}
_hist: list[str] = []       # 03.12 wake: последние вердикты с лицом (looking/away) — для misplaced()


def _A():
    import altron
    return altron


def _test() -> bool:
    return os.environ.get("ALTRON_SELFTEST") == "1"


def cfg() -> dict:
    try:
        c = _A().CFG
    except Exception:  # noqa: BLE001
        c = {}
    g = {**DEFAULTS, **(c.get("gaze") or {})}
    if "gaze_on" in c:                      # «включи/выключи камеру внимания»
        g["enabled"] = bool(c["gaze_on"])
    if "gaze_address" in c:                 # «отвечай, когда смотрю на экран» / «только по имени»
        g["address"] = bool(c["gaze_address"])
    return g


def enabled() -> bool:
    return bool(cfg()["enabled"]) and not _test()


# ---------- решение по числам (без камеры) ----------
def decide(frames: list, g: dict | None = None) -> tuple[str, dict]:
    """frames — по кадру: [yaw°, pitch°, roll°, ширина лица 0…1, уверенность] или None (лица нет).
    → ("looking" | "away" | "none", сводка)."""
    g = g or cfg()
    faces = [f for f in frames if f and f[3] >= g["min_face"] and (len(f) < 5 or f[4] >= 0.5)]
    info = {"frames": len(frames), "faces": len(faces)}
    if len(faces) < max(g["min_frames"], 0.3 * len(frames)):
        return "none", info
    look = [f for f in faces if abs(f[0]) <= g["yaw"] and g["pitch_min"] <= f[1] <= g["pitch_max"]]
    mid = sorted(abs(f[0]) for f in faces)[len(faces) // 2]
    info.update(yaw=round(mid, 1), pitch=round(sorted(f[1] for f in faces)[len(faces) // 2], 1), look=len(look))
    return ("looking" if len(look) * 2 >= len(faces) else "away"), info


# ---------- связь с помощником ----------
def _send(cmd: str, reply: bool = False, timeout: float = 0.12) -> dict | None:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.settimeout(timeout)
        s.sendto(cmd.encode(), ADDR)
        if not reply:
            return None
        return json.loads(s.recvfrom(65535)[0].decode("utf-8", "replace"))
    except (OSError, ValueError):
        return None
    finally:
        s.close()


def begin() -> None:
    """Начало речи: включить камеру. Не блокирует слух (одна UDP-посылка)."""
    if not enabled():
        return
    with _lock:
        _st.update(res=None, th=None, t0=time.time(), on=True, dl=None)
    _send("begin")


def want_idle() -> bool:
    """audit2112 #23: фраза в комнате, пока Альтрон ждёт имя. Камера нужна только обращению без имени (address)
    или явному gaze.idle_cam: true. Раньше камера включалась на каждую фразу (19.12: 3614 раз при 5 обращениях),
    а её «отвернулся» в ожидании 2 раза из 3 глушило настоящие «Альтрон…» (13.12 «Привет, Альтрон!», 20.12 «…открой Сафари»).
    Во время ответа и в разговоре (защита «стоп», look_ok) камера включается как раньше."""
    g = cfg()
    return bool(g.get("address") or g.get("idle_cam"))


def cancel() -> None:
    """Речь оказалась шумом — погасить камеру."""
    if _st["on"]:
        _st["on"] = False
        _send("end")


def _fetch(g: dict) -> None:
    t0, snap = time.time(), None
    while True:
        snap = _send("get", reply=True)
        if snap is None or len(snap.get("frames") or []) > g["min_frames"] or snap.get("auth") != "ok" \
                or snap.get("err") or time.time() - t0 >= g["linger"]:
            break
        time.sleep(0.05)    # камера разгоняется 0,3–1,4 с: ждём кадры в фоне, пока Whisper распознаёт (не дольше linger)
    _send("end")                            # камера гаснет сразу после фразы
    _st["on"] = False
    frames = [f if isinstance(f, list) else None for f in (snap or {}).get("frames", [])]
    v, info = decide(frames, g)
    if snap is None:
        info["why"] = "no_helper"
    elif snap.get("auth") != "ok":
        info["why"] = "no_access"
    elif snap.get("err"):
        info["why"] = snap["err"]
    else:
        info["first"] = snap.get("first")       # через сколько секунд после начала речи пришёл первый кадр
    _st["res"] = v
    _st["info"] = info
    if v in ("looking", "away"):
        _hist[:] = (_hist + [v])[-30:]
    try:
        _A().log("gaze", looking={"looking": True, "away": False}.get(v), verdict=v,
                 secs=round(time.time() - _st["t0"], 2), ms=round((time.time() - t0) * 1000), **info)
    except Exception:  # noqa: BLE001
        pass


def snap() -> None:
    """Конец фразы: забрать числа и погасить камеру — в фоне, пока Whisper распознаёт."""
    if not _st["on"] or not enabled():
        _st.update(res=None, th=None)   # audit2112 #23: камера на этой фразе не включалась — не брать вердикт прошлой
        return
    th = threading.Thread(target=_fetch, args=(cfg(),), daemon=True)
    _st["th"] = th
    th.start()


def verdict() -> str:
    """Что показала камера на последней фразе. Ждёт не дольше gaze.wait (обычно 0 — уже готово)."""
    if not enabled():
        return "none"
    th = _st["th"]
    if th is not None and th.is_alive():
        if _st["dl"] is None:                   # ждём один раз на фразу, не на каждый вопрос
            _st["dl"] = time.time() + cfg()["wait"]
        th.join(max(0.0, _st["dl"] - time.time()))
    return _st["res"] or "none"


def clearly_away(yaw_max: float = 30.0) -> bool:
    """21.12 hub: для продолжения разговора без имени «отвернулся» — только явный поворот (медиана |yaw| > yaw_max
    или наклон вне окна). 23° — человек смотрит чуть в сторону (второй экран, собеседник), а не ушёл из разговора."""
    if verdict() != "away":
        return False
    info, g = _st.get("info") or {}, cfg()
    yaw, pitch = info.get("yaw"), info.get("pitch")
    if yaw is None:
        return True
    return yaw > max(yaw_max, g["yaw"]) or not (g["pitch_min"] <= (pitch if pitch is not None else 0) <= g["pitch_max"])


def misplaced() -> bool:
    """03.12 wake: камера почти всегда видит лицо «отвернутым» (другой Mac, внешний монитор, камера сбоку) —
    углы не подходят этому месту, блокировать имя по камере нельзя. Нужно ≥12 фраз с лицом, из них ≥85 % away."""
    return len(_hist) >= 12 and _hist.count("away") >= 0.85 * len(_hist)


def wake_block() -> bool:
    """«Альтрон» сказали, а камера против: молчать? Только если в config.yaml явно gaze.wake_need: away|look
    (по умолчанию off — у нового пользователя углы камеры не настроены) и камера стоит правильно."""
    need = cfg().get("wake_need", "off")
    if need not in ("away", "look") or not enabled() or misplaced():
        return False
    v = verdict()
    return v == "away" or (need == "look" and v != "looking")


def away() -> bool:
    """Лицо видно и отвернуто — «стоп/тихо» без «Альтрон» не обрывает ответ."""
    return cfg()["guard_stop"] and verdict() == "away"


QWORD = re.compile(r"^(а |ну |и |слушай,? |скажи,? |привет,? )*(кто|что|чем|где|куда|откуда|когда|почему|зачем|как|какой|какая|какое|какие|"
                   r"каким|сколько|чей|чья|можешь|можно|есть ли|знаешь|правда ли|привет|здравствуй|доброе утро|добрый)\b", re.I)
VERBS = set("открой закрой включи выключи отключи поставь найди покажи скажи расскажи напомни запиши запомни сделай запусти "
            "останови переведи прочитай прочти напиши отправь позвони создай удали проверь посчитай добавь убери посмотри "
            "смотри дай давай объясни помоги продолжай повтори перезапусти сохрани скопируй вставь выбери сверни разверни "
            "переключи поищи узнай подскажи посоветуй придумай составь спой прибавь убавь громче тише стоп хватит дальше".split())
FILLER = {"а", "ну", "и", "так", "пожалуйста", "слушай", "давай", "теперь", "быстро", "ещё", "еще", "тогда", "ладно", "окей"}


def commandish(text: str) -> bool:
    """Похоже на обращение к помощнику: вопрос или просьба («открой…», «сколько…?»), а не рассказ кому-то.
    03.12, первые 2 минуты вживую: хозяин смотрел на экран и говорил не с Альтроном — тот влез в разговор."""
    t = text.strip().lower()
    if t.rstrip(" .!").endswith("?") or QWORD.search(t):
        return True
    words = [w for w in re.findall(r"[а-яё]+", t) if w not in FILLER][:2]
    return any(w in VERBS or (len(w) >= 5 and re.search(r"(йте|ите|ьте)$", w)) for w in words)


def address(r: dict, ok=None) -> bool:
    """Смотрит на экран + уверенная русская речь → считать обращением без слова «Альтрон».
    ok() — прочие проверки слуха (галлюцинации Whisper, своё эхо, чужой голос)."""
    g = cfg()
    if not enabled() or not g["address"]:
        return False
    text = r.get("text") or ""
    if len(re.findall(r"[а-яё]+", text, re.I)) < g["min_words"] or r.get("lang") not in ("ru", None):
        return False
    if (r.get("lp") or 0) < g["min_lp"] or (r.get("nsp") or 0) > g["max_nsp"]:
        return False
    if g["address_mode"] != "any" and not commandish(text):
        return False
    if verdict() != "looking":
        return False
    if ok is not None and not ok():
        return False
    try:
        _A().log("gaze_wake", heard=text[:200], lp=r.get("lp"))
    except Exception:  # noqa: BLE001
        pass
    return True


# ---------- помощник: сборка, запуск, доступ ----------
def build(force: bool = False) -> bool:
    """Собрать AltronGaze.app. Только если его нет: пересборка меняет подпись, и macOS спросит камеру заново."""
    if BIN.exists() and not force:
        return True
    BIN.parent.mkdir(parents=True, exist_ok=True)
    (APP / "Contents" / "Info.plist").write_text(PLIST, encoding="utf-8")
    p = subprocess.run(["/usr/bin/swiftc", "-O", "-swift-version", "5", str(SRC), "-o", str(BIN)],
                       capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        print(p.stderr[-800:], file=sys.stderr)
        return False
    subprocess.run(["/usr/bin/codesign", "--force", "-s", "-", str(APP)], capture_output=True, timeout=60)
    return BIN.exists()


def status() -> str:
    """ok | ask (ещё не спрашивали) | denied | no_helper."""
    p = _send("ping", reply=True, timeout=0.3)
    return p["auth"] if p else "no_helper"


def ensure() -> str:
    """Помощник запущен (как отдельное приложение — так macOS спрашивает камеру один раз и от его имени)."""
    if _test() or not cfg()["enabled"]:
        return "off"
    if _send("ping", reply=True, timeout=0.3) is None:
        if not build():
            return "no_helper"
        subprocess.run(["/usr/bin/open", "-g", "-a", str(APP)], capture_output=True, timeout=20)
        for _ in range(20):
            time.sleep(0.25)
            if _send("ping", reply=True, timeout=0.3):
                break
    return status()


def quit_helper() -> None:
    _send("quit")


def install(listen) -> None:
    """Врезка в слух: после каждой фразы забрать числа и погасить камеру (Ears.phrase не меняем)."""
    if getattr(listen.Ears.phrase, "_gaze", False):
        return
    orig = listen.Ears.phrase

    def phrase(self, *a, **kw):
        audio = orig(self, *a, **kw)
        if audio is not None and len(audio):
            snap()
        else:
            cancel()
        return audio
    phrase._gaze = True
    listen.Ears.phrase = phrase
    threading.Thread(target=ensure, daemon=True).start()


# ---------- голосовые команды ----------
ON = re.compile(r"\b(включи|верни)\w* (камеру внимания|слежение за взглядом|внимание по камере)\b", re.I)
OFF = re.compile(r"\b(выключи|отключи|убери)\w* (камеру внимания|слежение за взглядом|внимание по камере)\b", re.I)


ADDR_ON = re.compile(r"\b(отвечай|слушай|реагируй)\w*,? когда (я )?смотрю на (экран|мак\w*|ноутбук)|"
                     r"\b(включи|разреши)\w* обращение (по взгляду|без имени)", re.I)
ADDR_OFF = re.compile(r"\b(отвечай|слушай|реагируй)\w* только (по имени|на имя|на «?альтрон»?)|"
                      r"\b(выключи|отключи|запрети)\w* обращение (по взгляду|без имени)", re.I)


def voice(low: str, cfg_: dict, set_pref) -> str | None:
    # 03.12: обращение без «Альтрон» по умолчанию выключено (влезал в разговор/диктовку) — только этой командой
    if ADDR_OFF.search(low):
        set_pref(cfg_, gaze_address=False)
        return "Хорошо, отвечаю только на «Альтрон»."
    if ADDR_ON.search(low):
        set_pref(cfg_, gaze_address=True)
        return "Хорошо: смотрите на экран и спрашивайте без «Альтрон». Выключить — «отвечай только по имени»."
    if OFF.search(low):
        set_pref(cfg_, gaze_on=False)
        cancel()
        if not _test():
            quit_helper()
        return "Камера внимания выключена. Зовите по имени."
    if ON.search(low):
        set_pref(cfg_, gaze_on=True)
        st = "off" if _test() else ensure()
        if st in ("ask", "denied", "no_helper"):
            return "Включил, но доступа к камере пока нет: разрешите камеру для «Альтрон — камера внимания»."
        return "Камера внимания включена: смотрите на экран и говорите без «Альтрон»."
    return None


# ---------- проверка без камеры ----------
def analyze(paths: list[str]) -> list[dict]:
    """Разбор файлов тем же кодом Vision, что и живые кадры (камера не включается)."""
    if not paths or not BIN.exists():
        return []
    p = subprocess.run([str(BIN), "--image", *paths], capture_output=True, text=True, timeout=60)
    return [json.loads(x) for x in p.stdout.splitlines() if x.startswith("{")]


def bench() -> dict:
    """Точность и время на размеченных кадрах tests/gaze_frames (look_/away_/none_)."""
    files = sorted(str(p) for p in FRAMES.glob("*.jpg"))
    g = {**DEFAULTS, "min_frames": 1}
    rows = analyze(files[:1] + files)[1:]              # первый прогон — прогрев Vision, не считаем
    want = {"look": "looking", "away": "away", "none": "none"}
    ok, ms, bad = 0, [], []
    for r in rows:
        t0 = time.perf_counter()
        v, _ = decide([r["face"]], g)
        ms.append(r["ms"] + (time.perf_counter() - t0) * 1000)
        name = Path(r["file"]).name
        if v == want.get(name.split("_")[0]):
            ok += 1
        else:
            bad.append(f"{name}→{v}")
    return {"n": len(rows), "ok": ok, "ms_avg": round(sum(ms) / max(1, len(ms)), 1), "ms_max": round(max(ms or [0]), 1),
            "bad": bad}


def selftest_rows() -> list[tuple[str, bool, float, str]]:
    out = []
    g = dict(DEFAULTS)
    t0 = time.time()
    cases = [("looking", [[3, -5, 0, 0.2, 0.9]] * 6 + [None]), ("away", [[41, 2, 0, 0.2, 0.9]] * 5 + [[5, 0, 0, 0.2, 0.9]]),
             ("none", [None] * 8), ("none", []), ("none", [[2, 0, 0, 0.03, 0.9]] * 6),      # далеко — как «нет лица»
             ("away", [[4, 38, 0, 0.2, 0.9]] * 4)]                                           # голова опущена/задрана
    bad = [w for w, fr in cases if decide(fr, g)[0] != w]
    r = {"text": "Сколько сейчас времени", "lang": "ru", "lp": -0.2, "nsp": 0.05}
    saved, os.environ["ALTRON_SELFTEST"] = os.environ.get("ALTRON_SELFTEST"), "1"
    off = not address(r) and not away() and verdict() == "none"      # в тесте камера не трогается вовсе
    begin()
    off = off and not _st["on"]
    if saved is None:
        os.environ.pop("ALTRON_SELFTEST", None)
    talk = ["Вот если я фейбл сделал ее 100% наполнюю его.", "У меня опс останется.", "Да нет, я ему вчера говорил об этом",
            "Мы тогда поехали на базар и купили телефон"]
    ask = ["Сколько сейчас времени?", "Открой ютуб", "Поставь таймер на пять минут", "Какая погода завтра", "ну покажи почту",
           "Привет, как дела", "Сделай погромче"]
    bad += [x for x in talk if commandish(x)] + [x for x in ask if not commandish(x)]
    cmd = bool(ON.search("включи камеру внимания") and OFF.search("выключи камеру внимания")
               and not ON.search("выключи камеру внимания") and ADDR_ON.search("отвечай, когда смотрю на экран")
               and ADDR_OFF.search("отвечай только по имени") and not ADDR_ON.search("выключи обращение по взгляду")
               and not DEFAULTS["address"])        # без команды — только по имени
    out.append(("камера внимания: решение", not bad and off and cmd, time.time() - t0,
                f"6 случаев + 11 фраз (просьба/рассказ), ошибок {len(bad)}; без доступа/в тесте — как раньше: {'да' if off else 'НЕТ'}"))
    t0 = time.time()
    if BIN.exists() and any(FRAMES.glob("*.jpg")):
        b = bench()
        good = b["n"] >= 6 and b["ok"] == b["n"] and b["ms_avg"] <= 300
        out.append(("камера внимания: кадры", good, time.time() - t0,
                    f"{b['ok']}/{b['n']} кадров верно, {b['ms_avg']} мс на кадр (макс {b['ms_max']}) {' '.join(b['bad'])}"))
    else:
        out.append(("камера внимания: кадры", not any(FRAMES.glob("*.jpg")), 0.0,   # нет своих кадров (новый Мак) — пропуск
                    "нет помощника или кадров: venv/bin/python core/gaze.py build"))
    return out


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "core"))
    os.chdir(ROOT)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "build":
        print("собрано" if build("--force" in sys.argv) else "ошибка сборки", APP)
    elif cmd == "ask":                       # показать вопрос macOS про камеру (один раз)
        print(ensure())
    elif cmd == "bench":
        print(json.dumps(bench(), ensure_ascii=False))
    elif cmd == "quit":
        quit_helper()
    elif cmd == "live":                      # живая проверка: 2 с камеры → вердикт
        os.environ.pop("ALTRON_SELFTEST", None)
        print(ensure())
        begin()
        time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 2.0)
        _fetch(cfg())
        print(_st["res"])
    else:
        print(status())

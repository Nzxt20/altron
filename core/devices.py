"""Устройства и наблюдение (03.12, круг 3, пачка home_media): камеры (в т.ч. iPhone), поток кадров, вывод звука,
AirPlay, сеть/NAS, аптайм, температура, keep-awake, Apple Intelligence, трассировка, учёт фокуса, focus lock,
данные Apple Health. Подключение: добавить "devices" в EXTRA (mac_tools.py) — делает главный чат.
"""
from __future__ import annotations

import ctypes
import datetime as dt
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import altron as A

DRY = os.environ.get("ALTRON_SELFTEST") == "1"
ROOT = Path(getattr(A, "ROOT", Path(__file__).resolve().parent.parent))
CONF, MEM = ROOT / "config", ROOT / "memory"
HOME = Path.home()
FF = shutil.which("ffmpeg") or str(HOME / ".local/bin/ffmpeg")


def _run(cmd: list[str], timeout: float = 15) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or "") + (r.stderr or "")
    except Exception as e:  # noqa: BLE001
        return f"ERR {e}"


def _notify(text: str) -> None:
    if DRY:
        return
    import mac_control
    mac_control.osa_args('on run argv\ndisplay notification (item 1 of argv) with title "Альтрон"\nend run', text)


# ===================================================================== камеры (21, 62)
def cameras() -> list[tuple[int, str]]:
    """Видеоустройства ffmpeg avfoundation: [(индекс, имя)] без экранов."""
    out = _run([FF, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""], 15)
    res, in_video = [], False
    for ln in out.splitlines():
        if "video devices" in ln:
            in_video = True
        elif "audio devices" in ln:
            in_video = False
        m = re.search(r"\[(\d+)\]\s+(.+)$", ln)
        if in_video and m and "Capture screen" not in m.group(2):
            res.append((int(m.group(1)), m.group(2).strip()))
    return res


def camera_list() -> str:
    if DRY:
        return "DRY"
    c = cameras()
    return "Камеры: " + "; ".join(n for _i, n in c) + "." if c else "Камер не вижу (или нет разрешения «Камера» для приложения)."


def camera_pick(name: str = "") -> tuple[int, str] | None:
    cams = cameras()
    if not cams:
        return None
    n = name.lower()
    if re.search(r"iphone|айфон|телефон|continuity", n):
        return next((c for c in cams if re.search(r"iphone|ipad", c[1], re.I)), None)
    if n:
        return next((c for c in cams if n in c[1].lower()), None)
    return cams[0]


def snap(name: str = "") -> str:
    """Один кадр с выбранной камеры → путь к jpg (иначе текст ошибки). Камера включается на ~1-2 с."""
    if DRY:
        return "DRY"
    c = camera_pick(name)
    if not c:
        return f"Камера «{name}» не найдена. Скажите «какие камеры»." if name else "Камер нет."
    out = ROOT / "cache" / f"altron-cam-{int(time.time() * 1000)}.jpg"
    out.parent.mkdir(exist_ok=True)
    subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-f", "avfoundation", "-framerate", "30", "-i", f"{c[0]}:none",
                    "-ss", "1.2", "-frames:v", "1", "-y", str(out)], capture_output=True, timeout=25)
    return str(out) if out.exists() and out.stat().st_size > 2000 else "Кадр не получился: проверьте разрешение «Камера»."


def camera_look(question: str = "", name: str = "") -> str:
    if DRY:
        return "DRY"
    p = snap(name)
    if not p.startswith("/"):
        return p
    import screen
    img = Path(p)
    try:
        prompt = (f"Вопрос хозяина: {question}\n" if question else "") + "Это кадр с камеры. Опиши, что видно, главное. " + screen.SHORT
        try:
            ans, _via = screen._cloud(img, prompt)
        except Exception:  # noqa: BLE001
            ans = screen._local(img, prompt)
        return re.sub(r"[*#`_]+", "", ans).strip()
    except Exception as e:  # noqa: BLE001
        return f"Глаза недоступны: {str(e)[:70]}."
    finally:
        screen.forget(img)


_WATCH: dict = {}


def camera_watch(every_s: int = 20, minutes: int = 3, question: str = "Что происходит? Скажи одной фразой.", name: str = "") -> str:
    """Поток кадров в модель: раз в every_s секунд минут minutes. Результаты — memory/camera_watch.jsonl и уведомление
    только при изменении. Стоп — camera_watch_stop. Ограничено 10 минутами и интервалом от 10 с."""
    every_s, minutes = max(10, min(300, int(every_s))), max(1, min(10, int(minutes)))
    if DRY:
        return f"DRY {every_s} {minutes}"
    if _WATCH.get("on"):
        return "Наблюдение уже идёт. Скажите «стоп наблюдение»."
    _WATCH.update(on=True)

    def run():
        end, last = time.time() + minutes * 60, ""
        while _WATCH.get("on") and time.time() < end:
            ans = camera_look(question, name)
            with open(MEM / "camera_watch.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": dt.datetime.now().isoformat(timespec="seconds"), "text": ans}, ensure_ascii=False) + "\n")
            if ans and ans != last:
                _notify(ans[:120])
                last = ans
            time.sleep(every_s)
        _WATCH.clear()
    threading.Thread(target=run, daemon=True, name="camwatch").start()
    return f"Смотрю в камеру раз в {__import__('ru_plural').pl(every_s, 'секунду', 'секунды', 'секунд')} в течение {__import__('ru_plural').pl(minutes, 'минуты', 'минут', 'минут')}. Сказать стоп: «стоп наблюдение»."


def camera_watch_stop() -> str:
    on = _WATCH.get("on")
    _WATCH.clear()
    return "Наблюдение остановлено." if on else "Наблюдение и не шло."


# ===================================================================== звук: вывод (2015) и AirPlay (700)
_ca = None


def _core():
    global _ca
    if _ca is None:
        _ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        _ca.AudioObjectGetPropertyDataSize.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        _ca.AudioObjectGetPropertyData.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
        _ca.AudioObjectSetPropertyData.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
    return _ca


class _Addr(ctypes.Structure):
    _fields_ = [("sel", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("elem", ctypes.c_uint32)]


def _fc(s: str) -> int:
    return int.from_bytes(s.encode(), "big")


def _prop(obj: int, sel: str, scope: str = "glob", size: int | None = None):
    ca = _core()
    a = _Addr(_fc(sel), _fc(scope), 0)
    n = ctypes.c_uint32(0)
    if size is None:
        if ca.AudioObjectGetPropertyDataSize(obj, ctypes.byref(a), 0, None, ctypes.byref(n)) != 0:
            return None, a
    else:
        n.value = size
    buf = ctypes.create_string_buffer(n.value)
    if ca.AudioObjectGetPropertyData(obj, ctypes.byref(a), 0, None, ctypes.byref(n), buf) != 0:
        return None, a
    return buf.raw[:n.value], a


def audio_outputs() -> list[tuple[int, str]]:
    """Устройства с выходом (CoreAudio, без сторонних утилит)."""
    raw, _a = _prop(1, "dev#")
    if not raw:
        return []
    ids = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    out = []
    for d in ids:
        st, _ = _prop(d, "stm#", "outp")
        if not st:
            continue
        nm, _ = _prop(d, "lnam", size=8)
        if not nm:
            continue
        ref = ctypes.c_void_p(int.from_bytes(nm[:8], "little"))
        b = ctypes.create_string_buffer(256)
        cf.CFStringGetCString(ref, b, 256, 0x08000100)
        out.append((d, b.value.decode("utf-8", "ignore")))
    return out


def audio_default() -> int | None:
    raw, _ = _prop(1, "dOut")
    return int.from_bytes(raw[:4], "little") if raw else None


def audio_list() -> str:
    if DRY:
        return "DRY"
    try:
        outs, cur = audio_outputs(), audio_default()
    except Exception as e:  # noqa: BLE001
        return f"Не смог прочитать устройства звука: {str(e)[:60]}."
    if not outs:
        return "Устройств вывода не нашёл."
    return "Вывод звука: " + ", ".join(n + (" (сейчас)" if i == cur else "") for i, n in outs) + "."


def audio_set(name: str) -> str:
    """Сменить выход по умолчанию (CoreAudio, либо SwitchAudioSource, если установлен)."""
    if DRY:
        return "DRY"
    outs = audio_outputs()
    n = name.lower().strip()
    hit = next(((i, nm) for i, nm in outs if n and n in nm.lower()), None)
    if not hit:
        return f"Устройства «{name}» нет. " + audio_list()
    sw = shutil.which("SwitchAudioSource")
    if sw:
        r = subprocess.run([sw, "-t", "output", "-s", hit[1]], capture_output=True, text=True)
        return f"Звук идёт на {hit[1]}." if r.returncode == 0 else "Не получилось переключить."
    ca = _core()
    a = _Addr(_fc("dOut"), _fc("glob"), 0)
    v = ctypes.c_uint32(hit[0])
    if ca.AudioObjectSetPropertyData(1, ctypes.byref(a), 0, None, 4, ctypes.byref(v)) != 0:
        return "Не получилось переключить звук."
    A.log("audio_route", device=hit[1])
    return f"Звук идёт на {hit[1]}."


def _music_running() -> bool:
    return subprocess.run(["pgrep", "-x", "Music"], capture_output=True).returncode == 0


def airplay_list() -> str:
    if DRY:
        return "DRY"
    if not _music_running():
        return "Откройте приложение Музыка (Music) — AirPlay-устройства видны только через него."
    import mac_control
    ok, out, err = mac_control.osa_args('tell application "Music" to get name of every AirPlay device')
    if not ok:
        return f"Музыка не ответила: {err[:60]}."
    ok2, cur, _e = mac_control.osa_args('tell application "Music" to get name of current AirPlay devices')
    return f"AirPlay: {out}. Сейчас играет на: {cur or '—'}."


def airplay_set(names: list[str]) -> str:
    """Выбрать одно или несколько устройств (мультирум). Вызывается после команды хозяина."""
    if DRY:
        return "DRY"
    if not _music_running():
        return "Откройте приложение Музыка."
    import mac_control
    ok, out, err = mac_control.osa_args(
        'on run argv\ntell application "Music"\nset allDev to name of every AirPlay device\nset sel to {}\n'
        'repeat with q in argv\nrepeat with d in allDev\nif (d as text) contains (q as text) then set end of sel to (AirPlay device (d as text))\n'
        'end repeat\nend repeat\nif (count of sel) is 0 then return "none"\nset current AirPlay devices to sel\nreturn "ok"\nend tell\nend run', *names)
    if out == "none":
        return "Таких AirPlay-устройств нет. " + airplay_list()
    return f"Музыка играет на: {', '.join(names)}." if ok else f"Не получилось: {err[:60]}."


# ===================================================================== сеть (2019) и аптайм (699)
def _gateway() -> str:
    m = re.search(r"gateway:\s*(\S+)", _run(["route", "-n", "get", "default"]))
    return m.group(1) if m else ""


def _tcp(host: str, port: int, t: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=t):
            return True
    except OSError:
        return False


def _ping(host: str) -> float | None:
    m = re.search(r"time[=<]([\d.]+)", _run(["ping", "-c", "1", "-W", "1500", host], 5))
    return float(m.group(1)) if m else None


def _load_yaml(name: str):
    try:
        import yaml
        return yaml.safe_load((CONF / name).read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def net_status() -> str:
    """Только чтение: ping роутера и устройств из config/devices.yaml (devices: [{name, host, ports:[80,445]}]), счётчик ARP."""
    if DRY:
        return "DRY"
    parts = []
    gw = _gateway()
    if gw:
        p = _ping(gw)
        parts.append(f"роутер {gw}: " + (f"отвечает {p:.0f} мс" if p is not None else "не отвечает"))
    d = _load_yaml("devices.yaml")
    for dev in (d.get("devices", []) if isinstance(d, dict) else []):
        h, nm = dev.get("host", ""), dev.get("name", dev.get("host", ""))
        p = _ping(h)
        ports = [pt for pt in dev.get("ports", []) if _tcp(h, int(pt))]
        parts.append(f"{nm}: " + (f"{p:.0f} мс" if p is not None else "не отвечает") + (f", порты {','.join(map(str, ports))}" if ports else ""))
    arp = len([ln for ln in _run(["arp", "-a"]).splitlines() if "incomplete" not in ln and ln.strip()])
    parts.append(f"в сети устройств: {arp}")
    return "; ".join(parts) + ". Аптайм и температуру роутера/NAS не читаю: нужен их API (SNMP/SSH), укажите в config/devices.yaml."


def uptime_check() -> list[str]:
    """Для mac_daemon (раз в 5 мин): config/uptime.yaml → sites: [{name, url}], hosts: [{name, host, port}].
    Возвращает сообщения только при смене состояния (упал/поднялся); состояние — memory/uptime_state.json."""
    cfg = _load_yaml("uptime.yaml")
    if DRY or not cfg:
        return []
    f = MEM / "uptime_state.json"
    try:
        old = json.loads(f.read_text())
    except Exception:  # noqa: BLE001
        old = {}
    new, msgs = {}, []
    for s in cfg.get("sites", []):
        try:
            import security
            r = security.safe_get(s["url"], timeout=10)
            up = r.status_code < 500
        except Exception:  # noqa: BLE001
            up = False
        new[s["name"]] = up
    for h in cfg.get("hosts", []):
        new[h["name"]] = _tcp(h["host"], int(h.get("port", 22)), 4)
    for k, up in new.items():
        if k in old and old[k] != up:
            msgs.append(f"{k}: {'снова работает' if up else 'НЕ ОТВЕЧАЕТ'}")
    f.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
    for m in msgs:
        _notify(m)
    return msgs


def uptime_report() -> str:
    if DRY:
        return "DRY"
    if not (CONF / "uptime.yaml").exists():
        return "Список не задан: создайте config/uptime.yaml (sites: [{name: сайт, url: https://…}], hosts: [{name: сервер, host: 1.2.3.4, port: 22}])."
    uptime_check()
    try:
        st = json.loads((MEM / "uptime_state.json").read_text())
    except Exception:  # noqa: BLE001
        return "Нет данных."
    bad = [k for k, v in st.items() if not v]
    return f"Проверил {len(st)}: " + ("не отвечают " + ", ".join(bad) if bad else "всё работает") + "."


# ===================================================================== температура (132), keep-awake (2022)
def temps() -> str:
    """Без sudo: macmon (если есть), pmset -g therm, температура батареи из ioreg. powermetrics требует sudo — не вызываю."""
    if DRY:
        return "DRY"
    parts = []
    mm = shutil.which("macmon") or str(HOME / ".local/bin/macmon")
    if os.path.exists(mm):
        try:
            r = subprocess.run([mm, "pipe", "-s", "1"], capture_output=True, text=True, timeout=6)
            j = json.loads(r.stdout.splitlines()[0])
            t = j.get("temp", {})
            parts.append(f"процессор {t.get('cpu_temp_avg', 0):.0f}°, графика {t.get('gpu_temp_avg', 0):.0f}°")
        except Exception:  # noqa: BLE001
            pass
    th = _run(["pmset", "-g", "therm"])
    parts.append("троттлинга нет" if "No thermal warning" in th or "CPU_Speed_Limit" not in th else "есть тепловое ограничение")
    m = re.search(r'"Temperature"\s*=\s*(\d+)', _run(["ioreg", "-rn", "AppleSmartBattery"]))
    if m:
        parts.append(f"батарея {int(m.group(1)) / 100:.0f}°")
    return "Температура: " + ", ".join(parts) + "."


def keepawake(minutes: int = 120, off: bool = False) -> str:
    """caffeinate -s -i -t: Мак не засыпает при питании от сети. При закрытой крышке нужна команда
    `sudo pmset -a disablesleep 1` (вернуть: `sudo pmset -a disablesleep 0`) — её запускает только хозяин."""
    f = MEM / "keepawake.json"
    if off:
        try:
            pid = json.loads(f.read_text()).get("pid")
            import psutil   # 21.12 nb92: только свой живой caffeinate, не чужой процесс с тем же pid
            if pid and not DRY and "caffeinate" in psutil.Process(int(pid)).name().lower():
                os.kill(int(pid), 15)
        except Exception:  # noqa: BLE001
            pass
        if not DRY:
            f.unlink(missing_ok=True)
        return "Мак снова может засыпать."
    minutes = max(1, min(720, int(minutes)))
    if DRY:
        return f"DRY {minutes}"
    p = subprocess.Popen(["caffeinate", "-s", "-i", "-t", str(minutes * 60)], start_new_session=True)
    f.write_text(json.dumps({"pid": p.pid, "until": time.time() + minutes * 60}), encoding="utf-8")
    plugged = "AC Power" in _run(["pmset", "-g", "batt"])
    return (f"Мак не уснёт {__import__('ru_plural').pl(minutes, 'минута', 'минуты', 'минут')}." + ("" if plugged else " Сейчас питание от батареи — caffeinate -s работает только от сети.") +
            " Для закрытой крышки выполните в Терминале: sudo pmset -a disablesleep 1 (потом sudo pmset -a disablesleep 0).")


# ===================================================================== Apple Intelligence (688)
def apple_ai_status() -> str:
    """Честно: прямого API из Python нет (FoundationModels — Swift). Путь: Быстрая команда с действием «Использовать модель»
    (Use Model) с именем «Altron AI», получающая текст на вход."""
    if DRY:
        return "DRY"
    ver = _run(["sw_vers", "-productVersion"]).strip()
    shorts = _run(["shortcuts", "list"])
    has = any(ln.strip().lower() == "altron ai" for ln in shorts.splitlines())
    major = int(re.match(r"\d+", ver).group(0)) if re.match(r"\d+", ver) else 0
    if major < 26:
        return f"macOS {ver}: Apple Intelligence с локальной моделью для команд есть с macOS 26. Не доступно."
    if has:
        return "Готово: Быстрая команда «Altron AI» найдена, спрашиваю через неё."
    return (f"macOS {ver}: модель Apple доступна, если включён Apple Intelligence. Создайте Быстрая команда «Altron AI»: "
            "вход текст → действие «Использовать модель» (Apple Intelligence на устройстве) → вернуть ответ. Тогда скажите «спроси Apple Intelligence …».")


def apple_ai(prompt: str) -> str:
    if DRY:
        return "DRY"
    if "Готово" not in apple_ai_status():
        return apple_ai_status()
    tmp = ROOT / "cache" / "apple_ai_in.txt"
    tmp.write_text(prompt, encoding="utf-8")
    r = subprocess.run(["shortcuts", "run", "Altron AI", "-i", str(tmp)], capture_output=True, text=True, timeout=90)
    return (r.stdout or "").strip() or "Модель Apple не ответила."


# ===================================================================== трассировка (640)
def perf_report(days: int = 1) -> str:
    """Замер из logs/*.jsonl: kind=llm (secs, model), kind=meaning (ms). Средняя, медиана, p95, самые медленные."""
    if DRY:
        return "DRY"
    llm: dict[str, list[float]] = {}
    mean: list[float] = []
    for i in range(max(1, days)):
        f = ROOT / "logs" / f"{dt.date.today() - dt.timedelta(days=i):%Y-%m-%d}.jsonl"
        if not f.exists():
            continue
        for ln in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                j = json.loads(ln)
            except Exception:  # noqa: BLE001
                continue
            if j.get("kind") == "llm" and isinstance(j.get("secs"), (int, float)):
                llm.setdefault(str(j.get("model", "?"))[:40], []).append(float(j["secs"]))
            elif j.get("kind") == "meaning" and isinstance(j.get("ms"), (int, float)):
                mean.append(float(j["ms"]))

    def st(v: list[float]) -> str:
        v = sorted(v)
        return f"{__import__('ru_plural').pl(len(v), 'замер', 'замера', 'замеров')}, медиана {v[len(v) // 2]:.1f}, p95 {v[min(len(v) - 1, int(len(v) * .95))]:.1f}, макс {v[-1]:.1f}"
    if not llm and not mean:
        return "В логах нет замеров времени."
    out = [f"{m}: {st(v)} с" for m, v in sorted(llm.items(), key=lambda kv: -sum(kv[1]))[:5]]
    if mean:
        out.append(f"разбор фраз: {st(mean)} мс")
    return "Скорость за " + (__import__('ru_plural').pl(days, 'день', 'дня', 'дней') + ": " if days > 1 else "сегодня: ") + "; ".join(out) + "."


# ===================================================================== фокус: оценка (853) и lock (206)
PRODUCTIVE = re.compile(r"xcode|terminal|терминал|code|cursor|claude|pycharm|final cut|capcut|premiere|figma|notion|pages|numbers|excel|word|заметки|notes|obsidian|iterm|warp|davinci", re.I)
DISTRACT = re.compile(r"telegram|whatsapp|instagram|tiktok|youtube|facebook|netflix|steam|twitter|discord|vk\b|игр|messages|сообщения", re.I)


def focus_score(day: dt.date | None = None) -> str:
    import mac_plus
    u = mac_plus._usage(day or dt.date.today())
    u.pop("(простой)", None)
    tot = sum(u.values())
    if not tot:
        return "Данных учёта времени пока нет."
    prod = sum(v for k, v in u.items() if PRODUCTIVE.search(k))
    dis = sum(v for k, v in u.items() if DISTRACT.search(k))
    sc = round(100 * prod / max(1, prod + dis + 0.5 * (tot - prod - dis)))
    top = max(u.items(), key=lambda kv: kv[1])
    verdict = "хороший фокус" if sc >= 65 else "средний фокус" if sc >= 40 else "много отвлечений"
    mn = lambda n: __import__('ru_plural').pl(n, 'минута', 'минуты', 'минут')  # noqa: E731 — 21.12 nb91: голосом полные слова
    return f"Фокус {sc} из 100 — {verdict}. Рабочие приложения {mn(prod)}, отвлекающие {mn(dis)}, больше всего в «{top[0]}» ({mn(top[1])})."


LOCK = MEM / "focus_lock.json"
DEF_BAD = ["youtube.com", "instagram.com", "tiktok.com", "facebook.com", "twitter.com", "x.com", "vk.com", "netflix.com", "t.me/", "web.telegram.org", "reddit.com"]


def focus_lock(minutes: int = 25, off: bool = False) -> str:
    if off:
        if not DRY:
            LOCK.unlink(missing_ok=True)
        return "Режим фокуса выключен."
    minutes = max(1, min(240, int(minutes)))
    if not DRY:
        LOCK.write_text(json.dumps({"until": time.time() + minutes * 60, "last": 0}), encoding="utf-8")
    return f"Фокус на {__import__('ru_plural').pl(minutes, 'минуту', 'минуты', 'минут')}. Если откроете отвлекающий сайт или приложение, я напомню. (Проверяет фоновый цикл.)"


def _front_url() -> str:
    import mac_ax
    import mac_control
    _pid, app = mac_ax.front()
    if app in ("Google Chrome", "Arc", "Brave Browser", "Microsoft Edge"):
        ok, out, _e = mac_control.osa_args('on run argv\ntell application (item 1 of argv) to return URL of active tab of front window\nend run', app)
        return out if ok else ""
    if app == "Safari":
        ok, out, _e = mac_control.osa_args('tell application "Safari" to return URL of current tab of front window')
        return out if ok else ""
    return ""


def focus_check() -> str | None:
    """Вызывать из mac_daemon раз в 20-30 с. Активна только пока идёт focus_lock; напоминает не чаще раза в 2 минуты."""
    if DRY:
        return None
    try:
        st = json.loads(LOCK.read_text())
    except Exception:  # noqa: BLE001
        return None
    if time.time() > st.get("until", 0):
        LOCK.unlink(missing_ok=True)
        return None
    import mac_ax
    _pid, app = mac_ax.front()
    url = _front_url()
    bad = _load_yaml("focus.yaml").get("distractions", DEF_BAD) if (CONF / "focus.yaml").exists() else DEF_BAD
    hit = next((b for b in bad if b.lower() in url.lower()), None) or (app if DISTRACT.search(app or "") else None)
    if hit and time.time() - st.get("last", 0) > 120:
        st["last"] = time.time()
        LOCK.write_text(json.dumps(st), encoding="utf-8")
        msg = f"Вы в режиме фокуса, а открыто «{hit}». Вернитесь к работе."
        _notify(msg)
        return msg
    return None


# ===================================================================== Apple Health (597)
HEALTH = MEM / "health"


def health_import(path: str) -> str:
    """export.xml из Здоровья (Поделиться → Экспорт) либо export.zip. Считает за последние 30 дней шаги, пульс, сон; потоково."""
    p = Path(os.path.expanduser(path.strip().strip("\"'")))
    if DRY:
        return "DRY"
    if not p.exists():
        return f"Файла {p} нет. В Здоровье: профиль → «Экспортировать все данные», разархивируйте и скажите «импортируй здоровье <путь к export.xml>»."
    import xml.etree.ElementTree as ET
    import zipfile
    src = p
    if p.suffix == ".zip":
        z = zipfile.ZipFile(p)
        name = next((n for n in z.namelist() if n.endswith("export.xml") and "cda" not in n.lower()), None)
        if not name:
            return "В архиве нет export.xml."
        src = z.open(name)
    since = dt.datetime.now() - dt.timedelta(days=30)
    steps: dict[str, float] = {}
    hr: list[float] = []
    sleep: dict[str, float] = {}
    for _ev, el in ET.iterparse(src, events=("end",)):
        if el.tag != "Record":
            el.clear()
            continue
        ty, sd = el.get("type", ""), el.get("startDate", "")[:19]
        try:
            d0 = dt.datetime.strptime(sd, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            el.clear()
            continue
        if d0 >= since:
            day = sd[:10]
            if ty.endswith("StepCount"):
                steps[day] = steps.get(day, 0) + float(el.get("value", 0))
            elif ty.endswith("HeartRate") and "Variability" not in ty and "Resting" not in ty:
                hr.append(float(el.get("value", 0)))
            elif ty.endswith("SleepAnalysis") and "Asleep" in (el.get("value") or ""):
                e0 = dt.datetime.strptime(el.get("endDate", "")[:19], "%Y-%m-%d %H:%M:%S")
                sleep[(e0).strftime("%Y-%m-%d")] = sleep.get(e0.strftime("%Y-%m-%d"), 0) + (e0 - d0).total_seconds() / 3600
        el.clear()
    HEALTH.mkdir(parents=True, exist_ok=True)
    (HEALTH / "summary.json").write_text(json.dumps({"steps": steps, "hr": [round(sum(hr) / len(hr), 1)] if hr else [], "hr_max": max(hr) if hr else 0, "sleep": sleep, "at": time.time()}, ensure_ascii=False), encoding="utf-8")
    return "Здоровье загружено. " + health_summary()


def health_summary() -> str:
    try:
        j = json.loads((HEALTH / "summary.json").read_text())
    except Exception:  # noqa: BLE001
        return "Данных нет: скажите «импортируй здоровье <путь к export.xml>»."
    parts = []
    if j.get("steps"):
        v = list(j["steps"].values())
        parts.append(f"шаги: в среднем {sum(v) / len(v):,.0f} в день, вчера/последний день {v[-1]:,.0f}".replace(",", " "))
    if j.get("sleep"):
        v = list(j["sleep"].values())
        parts.append(f"сон: в среднем {sum(v) / len(v):.1f} ч, последняя ночь {v[-1]:.1f} ч")
    if j.get("hr"):
        parts.append(f"пульс в среднем {j['hr'][0]:.0f}, максимум {j['hr_max']:.0f}")
    return "За 30 дней: " + "; ".join(parts) + "." if parts else "В экспорте нет шагов, сна и пульса за 30 дней."


# ===================================================================== фразы
NUM = r"(\d{1,3})"
R = {
    "cam_list": re.compile(r"^(?:какие камеры|список камер|покажи камеры)$"),
    "cam_look": re.compile(r"^(?:посмотри|глянь|что (?:видно|видит)) (?:в|на|через) камер\w*(?:\s+(?:айфона|iphone))?(?P<q>.*)$"),   # 21.12 nb116: «на айфоне …» — не камера
    "cam_iphone": re.compile(r"^(?:посмотри|что видно|что видит|глянь)\s+(?:(?:через|с)\s+(?:камер\w*\s+)?|на\s+камер\w*\s+)(?:айфон\w*|iphone)(?P<q>.*)$"),
    "cam_watch": re.compile(r"^(?:наблюдай|следи|смотри)\s+(?:за камерой|в камеру)(?:\s+раз в\s+" + NUM + r"\s*сек\w*)?(?:\s+(?:в течение|на)\s+" + NUM + r"\s*мин\w*)?$"),
    "cam_stop": re.compile(r"^(?:стоп|хватит|останови)\s+(?:наблюдени\w*|слежени\w*)$"),
    "aud_list": re.compile(r"^(?:куда (?:идёт|идет) звук|какие (?:есть )?(?:колонки|устройства звука|выходы звука)|список колонок)$"),
    "aud_set": re.compile(r"^(?:выводи|переключи|включи|пусти)\s+звук\s+(?:на|в)\s+(?P<n>.+)$"),
    "air_list": re.compile(r"^(?:какие (?:есть )?airplay(?: устройства)?|список airplay|мультирум список)$"),
    "air_set": re.compile(r"^(?:играй|пусти музыку|музыку)\s+(?:на|в(?=\s+(?:спальн|кухн|гостин|зал\b|детск|комнат|кабинет|ванн)))\s+"   # 21.12 nb115
                          r"(?!.*\b(?:как|почему|зачем|что|где|можно|скачать|подключить|слова|города)\b)(?P<n>.+?)\s*(?:через airplay)?$"),
    "net": re.compile(r"^(?:статус сети|что с роутером|роутер работает|статус (?:роутера|nas|нас)|что в (?:моей )?сети)$"),
    "uptime": re.compile(r"^(?:проверь (?:мои )?(?:сайты|серверы|аптайм)|статус (?:сайтов|серверов)|мои сайты работают)$"),
    "temp": re.compile(r"^(?:температура (?:мака|компьютера|процессора|батареи)|не перегрев\w*|насколько горяч\w*(?: мак)?)$"),
    "awake": re.compile(r"^(?:не засыпай|держи мак бодрым|keep awake)(?:\s+(?:на\s+)?" + NUM + r"\s*(?:мин\w*|час\w*))?$"),
    "awake_off": re.compile(r"^(?:можешь засыпать|разреши (?:маку )?спать|отмени не засыпай)$"),
    "apple_ai": re.compile(r"^(?:спроси apple intelligence|apple intelligence)[,:\s]+(?P<q>.+)$"),
    "apple_ai_st": re.compile(r"^(?:есть ли apple intelligence|apple intelligence доступен\??|статус apple intelligence)$"),
    "perf": re.compile(r"^(?:отчёт о скорости|отчет о скорости|что тормозит|замер скорости|трассировка)(?:\s+за\s+" + NUM + r"\s*дн\w*)?$"),
    "focus_score": re.compile(r"^(?:оценка фокуса|как я сегодня сфокусирован\w*|мой фокус сегодня|насколько я был сосредоточен\w*)$"),
    "focus_on": re.compile(r"^(?:режим фокуса|включи фокус|фокус)(?:\s+(?:на\s+)?" + NUM + r"\s*мин\w*)?$"),
    "focus_off": re.compile(r"^(?:выключи фокус|отключи режим фокуса|конец фокуса)$"),
    "health_imp": re.compile(r"^импортируй здоровье\s+(?P<p>.+)$"),
    "health_sum": re.compile(r"^(?:сводка здоровья|как мой сон|сколько я прошёл|сколько я прошел|мой пульс|данные здоровья)$"),
}


def _m(low: str):
    low = re.sub(r"^альтрон[,.!\s]*", "", low.strip().rstrip(".!?"))
    for k, rx in R.items():
        m = rx.match(low)
        if m:
            return k, m, low
    return None, None, low


def is_command(text: str) -> bool:
    return _m(text.lower())[0] is not None


def handle(t: str, low: str, state: dict) -> str | None:
    k, m, low = _m(low)
    if not k:
        return None
    try:
        g = m.groupdict()
        nums = [x for x in m.groups() if x and str(x).isdigit()]
        if k == "cam_list":
            return camera_list()
        if k in ("cam_look", "cam_iphone"):
            return camera_look((g.get("q") or "").strip(), "iphone" if k == "cam_iphone" or "айфон" in low else "")
        if k == "cam_watch":
            return camera_watch(int(m.group(1) or 20), int(m.group(2) or 3))   # 21.12 nb90: группы по номеру
        if k == "cam_stop":
            return camera_watch_stop()
        if k == "aud_list":
            return audio_list()
        if k == "aud_set":
            return audio_set(g["n"].strip())
        if k == "air_list":
            return airplay_list()
        if k == "air_set":
            return airplay_set([x.strip() for x in re.split(r"\s+и\s+|,", g["n"]) if x.strip()])
        if k == "net":
            return net_status()
        if k == "uptime":
            return uptime_report()
        if k == "temp":
            return temps()
        if k == "awake":
            n = int(nums[0]) if nums else 120
            if re.search(r"час", low):
                n *= 60
            return keepawake(n)
        if k == "awake_off":
            return keepawake(off=True)
        if k == "apple_ai":
            return apple_ai(g["q"])
        if k == "apple_ai_st":
            return apple_ai_status()
        if k == "perf":
            return perf_report(int(nums[0]) if nums else 1)
        if k == "focus_score":
            return focus_score()
        if k == "focus_on":
            return focus_lock(int(nums[0]) if nums else 25)
        if k == "focus_off":
            return focus_lock(off=True)
        if k == "health_imp":
            return health_import(g["p"])
        if k == "health_sum":
            return health_summary()
    except Exception as e:  # noqa: BLE001
        A.log("devices_error", which=k, error=str(e)[:150])
        return f"Не получилось: {str(e)[:80]}."
    return None


def specs(ToolSpec, P) -> list:  # noqa: N803
    S, N = {"type": "string"}, {"type": "number"}

    def T(name, desc, props, req, fn, **kw):
        return ToolSpec(name, desc, P(props, req), category="devices", run=fn, **kw)
    return [
        T("camera_list", "Список камер (Mac, iPhone через Continuity Camera).", {}, [], camera_list, timeout_seconds=25.0),
        T("camera_look2", "Посмотреть через выбранную камеру (по части имени: iphone, FaceTime) и описать кадр.", {"question": S, "camera": S}, [],
          lambda question="", camera="": camera_look(question, camera), timeout_seconds=60.0),
        T("camera_watch", "Поток кадров камеры в модель раз в N секунд на M минут (макс 10).", {"every_s": N, "minutes": N, "question": S}, [],
          lambda every_s=20, minutes=3, question="Что происходит? Скажи одной фразой.": camera_watch(every_s, minutes, question)),
        T("camera_watch_stop", "Остановить наблюдение камерой.", {}, [], camera_watch_stop),
        T("audio_outputs", "Список устройств вывода звука и какое сейчас по умолчанию.", {}, [], audio_list),
        T("audio_route", "Переключить вывод звука Mac на устройство по части имени.", {"device": S}, ["device"], audio_set),
        T("airplay_devices", "Список AirPlay-устройств в Музыке и куда играет сейчас.", {}, [], airplay_list, timeout_seconds=30.0),
        T("airplay_select", "Играть Музыку на одном или нескольких AirPlay-устройствах (мультирум).", {"devices": {"type": "array", "items": S}}, ["devices"], airplay_set),
        T("net_status", "Статус сети: роутер, NAS и устройства из config/devices.yaml (только чтение).", {}, [], net_status, timeout_seconds=40.0),
        T("uptime_check", "Проверить сайты и серверы из config/uptime.yaml.", {}, [], uptime_report, timeout_seconds=60.0),
        T("mac_temps", "Температура Mac без sudo (процессор, батарея, троттлинг).", {}, [], temps, timeout_seconds=20.0),
        T("keep_awake", "Не давать Маку засыпать N минут (от сети). Для закрытой крышки нужна sudo-команда — её даёт ответ.", {"minutes": N, "off": {"type": "boolean"}}, [],
          lambda minutes=120, off=False: keepawake(int(minutes), bool(off))),
        T("apple_ai_status", "Доступна ли локальная модель Apple Intelligence через Быстрые команды.", {}, [], apple_ai_status),
        T("apple_ai_ask", "Спросить локальную модель Apple (через Быструю команду «Altron AI»).", {"prompt": S}, ["prompt"], apple_ai, timeout_seconds=100.0),
        T("perf_report", "Отчёт о скорости работы: время ответов моделей из логов.", {"days": N}, [], lambda days=1: perf_report(int(days))),
        T("focus_score", "Оценка фокуса за день по учёту времени приложений.", {}, [], focus_score),
        T("focus_lock", "Режим фокуса на N минут: напоминать при отвлекающем сайте/приложении.", {"minutes": N, "off": {"type": "boolean"}}, [],
          lambda minutes=25, off=False: focus_lock(int(minutes), bool(off))),
        T("health_import", "Импорт экспорта Apple Health (export.xml или zip), 30 дней.", {"path": S}, ["path"], health_import, timeout_seconds=300.0),
        T("health_summary", "Сводка здоровья: шаги, сон, пульс из последнего импорта.", {}, [], health_summary),
    ]


def selftest() -> bool:
    ok = True

    def chk(c, msg=""):
        nonlocal ok
        if not c:
            ok = False
            print("FAIL", msg)
    chk(all(is_command(x) for x in ("какие камеры", "режим фокуса на 30 минут", "не засыпай на 2 часа", "статус сети", "импортируй здоровье ~/x.xml",
                                   "выводи звук на наушники", "оценка фокуса")), "cmds")
    chk(not any(is_command(x) for x in ("включи музыку", "открой ютуб", "привет", "напомни завтра")), "steal")
    chk(_m("наблюдай за камерой раз в 30 секунд на 2 минуты")[1].groups()[-2:] == ("30", "2"), "watch nums")
    chk(handle("какие камеры", "какие камеры", {}) == "DRY", "dry")
    chk(camera_watch(1, 99).startswith("DRY 10 10"), "clamp")
    chk(_fc("dOut") == 0x644F7574, "fourcc")
    chk(bool(PRODUCTIVE.search("Xcode")) and bool(DISTRACT.search("Telegram")), "re")
    return ok

"""21.12 хозяин: «управление MacBook на уровне Claude Code / ChatGPT».

Быстрый слой пилота: частые задачи без модели и без кликов — open / URL / раздел настроек / AppleScript.
Каждое действие проверяется по факту (AX, osascript): «готово» говорим только когда видим результат.
Зовётся первым из mac_plus.pilot_early. None — не наше, дальше разбирают другие.
Замер: tools/mac_bench.py.
"""
from __future__ import annotations

import os
import random
import re
import subprocess
import time
from pathlib import Path

DRY = os.environ.get("ALTRON_SELFTEST") == "1"
HOME = Path.home()

BROWSERS = {"safari": "Safari", "сафари": "Safari", "хром": "Google Chrome", "chrome": "Google Chrome"}
_BR = r"(safari|сафари|chrome|хром\w*)"
DIRS = {"документ": "Documents", "загрузк": "Downloads", "рабоч": "Desktop", "музык": "Music",
        "изображ": "Pictures", "картин": "Pictures", "фильм": "Movies", "домашн": "",
        "documents": "Documents", "downloads": "Downloads", "desktop": "Desktop"}


def _log(kind: str, **kw) -> None:
    try:
        import altron as A
        A.log(kind, **kw)
    except Exception:  # noqa: BLE001
        pass


_SHOWN = [False]


def status(text: str) -> None:
    """Живой статус в чёлке: «шаг 1/2: открываю Safari»."""
    _SHOWN[0] = True
    try:
        import hud
        hud.show("act", text)
    except Exception:  # noqa: BLE001
        pass


def _run(args: list[str], t: int = 15) -> bool:
    if DRY:
        return True
    try:
        return subprocess.run(args, capture_output=True, timeout=t).returncode == 0
    except Exception:  # noqa: BLE001
        return False


def _osa(s: str, t: int = 10) -> str:
    if DRY:
        return ""
    try:
        return subprocess.run(["osascript", "-e", s], capture_output=True, text=True, timeout=t).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def _front() -> tuple[int, str, str]:
    """(pid, программа, заголовок окна) — через Accessibility, без «Автоматизации»."""
    import mac_ax
    pid, app = mac_ax.front()
    try:
        w = mac_ax.window(pid)
        ttl = str(mac_ax._get(w, "AXTitle") or "") if w is not None else ""
    except Exception:  # noqa: BLE001
        ttl = ""
    return pid, app or "", ttl


def _wait_front(rx: str, secs: float = 6.0) -> tuple[int, str, str] | None:
    end = time.time() + secs
    while time.time() < end:
        f = _front()
        if re.search(rx, f[1], re.I):
            return f
        time.sleep(0.25)
    return None


def _activate(app: str) -> None:
    _run(["open", "-a", app])
    _osa(f'tell application "{app}" to activate', 5)


# ---------- сайты ----------
def _url(what: str) -> str | None:
    import apps
    w = what.strip(" .,«»\"'").lower()
    if w in apps.SITES:
        return apps.SITES[w]
    if re.fullmatch(r"(?:https?://)?[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}(?:/\S*)?", w):
        return w if w.startswith("http") else "https://" + w
    return None


RX_SITE = re.compile(r"^(?:открой|зайди|перейди)\s+(?:(?:в|через)\s+" + _BR + r"\s+)?(?:на\s+)?(?:сайт\s+)?(\S+?)"
                     r"(?:\s+(?:в|через)\s+" + _BR + r")?(?:\s*,?\s*(?:и\s+)?(?:скажи|прочитай|назови|какой|как)\b(.*))?$")
RX_SEARCH = re.compile(r"^(?:открой\s+" + _BR + r"\s*,?\s*(?:и\s+)?)?(?:найди|поищи|загугли)\s+(?:в\s+(?:google|гугле?)\s+)?(.+?)"
                       r"(?:\s+в\s+(?:google|гугле?|" + _BR + r"))?$")


def _browser(*names) -> str:
    for n in names:
        if n:
            for k, v in BROWSERS.items():
                if n.lower().startswith(k[:4]):
                    return v
    try:
        import mac_ui
        return mac_ui.browser() or "Safari"
    except Exception:  # noqa: BLE001
        return "Safari"


def _page_title(app: str, secs: float = 9.0) -> str:
    """Заголовок вкладки, когда страница загрузилась (AX-заголовок окна браузера)."""
    end, ttl = time.time() + secs, ""
    while time.time() < end:
        f = _front()
        if app.split()[0].lower() in f[1].lower():
            ttl = f[2]
            if ttl and not re.fullmatch(r"(?:untitled|без названия|загрузка.*|loading.*|новая вкладка|new tab|start page|избранное|favorites)",
                                        ttl.strip(), re.I):
                return ttl
        time.sleep(0.4)
    return ""


RX_SITE2 = re.compile(r"^(?:открой|запусти)\s+" + _BR + r"\s*,?\s*(?:и\s+|а\s+|потом\s+)?(?:зайди|перейди|открой)\s+(?:на\s+)?(?:сайт\s+)?(\S+?)"
                      r"(?:\s*,?\s*(?:и\s+)?(?:скажи|прочитай|назови|какой|как)\b(.*))?$")


class _M:      # RX_SITE2 → те же группы, что у RX_SITE
    def __init__(self, m):
        self.g = (m.group(1), m.group(2), None, m.group(3))

    def group(self, i):
        return self.g[i - 1]


def site(low: str) -> str | None:
    m = RX_SITE.match(low)
    if m and not _url(m.group(2)) and (m2 := RX_SITE2.match(low)):
        m = None
    if not m and (m2 := RX_SITE2.match(low)):     # 21.12: «открой Сафари и зайди на iana.org» открывало Chrome
        m = _M(m2)
    if not m:
        return None
    url = _url(m.group(2))
    if not url:
        return None
    if not (m.group(1) or m.group(3) or m.group(4) is not None or re.search(r"\bсайт\b|\.[a-z]{2,}", low)):
        return None          # «открой ютуб» — у старых команд своё поведение
    app = _browser(m.group(1), m.group(3))
    status(f"шаг 1/2: открываю {url.split('//')[-1][:30]} в {app}")
    if DRY:
        return f"Открыл {url} в {app} (тест)."
    _run(["open", "-a", app, url])
    status("шаг 2/2: жду страницу")
    ttl = _page_title(app)
    _log("mac_fast", kind_="site", url=url, app=app, ok=bool(ttl))
    if not ttl:
        return f"Открыл {url} в {app}, но заголовок страницы не прочитал — возможно, она ещё грузится."
    if m.group(4) is not None:
        return f"Открыл {url.split('//')[-1]} в {app}. Заголовок страницы: «{ttl}»."
    return f"Открыл в {app}: «{ttl}»."


def search(low: str) -> str | None:
    m = RX_SEARCH.match(low)
    if not m or not (m.group(1) or m.group(3) or re.search(r"google|гугл", low)):
        return None
    q = m.group(2).strip(" .")
    if re.match(r"^(?:в\s+)?(?:finder|файндер|настройк|файл|папк)", q):
        return None
    from urllib.parse import quote_plus
    app = _browser(m.group(1), m.group(3))
    url = "https://www.google.com/search?q=" + quote_plus(q)
    status(f"шаг 1/1: ищу «{q[:30]}» в {app}")
    if DRY:
        return f"Ищу «{q}» в {app} (тест)."
    _run(["open", "-a", app, url])
    ttl = _page_title(app, 7)
    _log("mac_fast", kind_="search", app=app, ok=bool(ttl))
    return f"Открыл поиск Google «{q}» в {app}." + (f" Вкладка: «{ttl}»." if ttl else "")


# ---------- настройки ----------
RX_PANE = re.compile(r"^(?:(?:открой|покажи)\s+(?:в\s+)?(?:системн\w+\s+)?настройк\w*\s+(.+)"
                     r"|(?:зайди|перейди)\s+в\s+(?:системные\s+)?настройки\s*,?\s*(?:и\s+)?(?:открой|найди|покажи|зайди\s+в)\s+(?:раздел\s+)?(.+)"
                     r"|(?:(?:покажи|открой)\s*,?\s*)?где\s+(?:в\s+(?:системных\s+)?настройках\s+)?(?:включается|выключается|настраивается|меняется|"
                     r"находится|поменять|изменить|настроить|включить)\s+(.+?)\??(?:\s*,?\s*(?:открой|покажи)\s*(?:это|там|это место)?)?"
                     r")$")


PANE_EXTRA = [(r"экранн\w*\s+врем|screen\s*time", "com.apple.Screen-Time-Settings.extension", "Экранное время"),
              (r"\bsiri\b|сири", "com.apple.Siri-Settings.extension", "Siri"),
              (r"пункт\w* управлени|control\s*cent", "com.apple.ControlCenter-Settings.extension", "Пункт управления"),
              (r"принтер|сканер|печат", "com.apple.Print-Scanner-Settings.extension", "Принтеры и сканеры"),
              (r"дат\w* и врем|часов\w* пояс", "com.apple.Date-Time-Settings.extension", "Дата и время"),
              (r"язык\w* и регион|регион", "com.apple.Localization-Settings.extension", "Язык и регион"),
              (r"spotlight|спотлайт", "com.apple.Spotlight-Settings.extension", "Spotlight")]


def _pane_extra(what: str):
    w = (what or "").lower()
    for rx, pid, name in PANE_EXTRA:
        if re.search(rx, w):
            return pid, name
    return None


def _pane_alias(what: str) -> str:
    w = what.lower()
    for rx, to in ((r"night\s*shift|ночн\w+ режим|яркост|разрешени\w* экрана|монитор", "дисплеи"),
                   (r"обо[ии]|заставк", "обои"), (r"раскладк|язык ввода", "клавиатура"), (r"пароль|touch\s*id|отпечат", "touch id"), (r"\bтем[уаы]\b|оформлен", "оформление"),
                   (r"заряд|батаре", "аккумулятор"), (r"интернет", "wi-fi"), (r"громкост", "звук")):
        if re.search(rx, w):
            return to
    return w


RX_PANE_IN = re.compile(r"\b(?:покажи|открой)\b.*?\b(?:в\s+)?настройк\w*\s+([а-яёa-z-]+(?:\s+[а-яёa-z-]+)?)")


def pane(low: str) -> str | None:
    m = RX_PANE.match(low)
    what = next((g for g in m.groups() if g), "") if m else ""
    extra = ""
    if not m and (mi := RX_PANE_IN.search(low)):   # «покажи, сколько заряда и что в настройках аккумулятора»
        what = mi.group(1)
        if re.search(r"заряд|батаре", low):
            try:
                import psutil
                b = psutil.sensors_battery()
                extra = f" Заряд {round(b.percent)}%{', заряжается' if b.power_plugged else ''}." if b else ""
            except Exception:  # noqa: BLE001
                extra = ""
    if not what:
        return None
    import mac_plus
    sp = _pane_extra(what) or mac_plus.settings_pane(what) or mac_plus.settings_pane(_pane_alias(what))
    if not sp:
        return None
    status(f"шаг 1/1: открываю настройки «{sp[1]}»")
    if DRY:
        return f"Открыл настройки: {sp[1]} (тест)."
    mac_plus.open_pane(sp[0])
    ok = _wait_front(r"настройк|settings", 5)
    _log("mac_fast", kind_="pane", pane=sp[1], ok=bool(ok))
    tail = (" Night Shift — кнопка внизу этого раздела." if re.search(r"night|ночн", what) else "") + extra
    return (f"Открыл настройки: {sp[1]}." + tail) if ok else f"Попросил открыть настройки «{sp[1]}», но окно не появилось."


# ---------- обои ----------
RX_WALL = re.compile(r"(?:поменяй|смени|измен\w*|обнови)\s+(?:мне\s+)?обо(?:и|ев)\b|(?:поставь|установи)\s+(?:другие|новые|случайные)\s+обои")


_ORD = ("перв", "втор", "трет", "четв", "пят", "шест", "седьм", "восьм", "девят")
RX_SPACE = re.compile(r"^(?:перейди|переключись|переключи|иди|зайди|открой)\s+(?:мне\s+)?(?:на|в|во)\s+"
                      r"(перв|втор|трет|четв[её]рт|пят|шест|седьм|восьм|девят|\d)\w*\s+(?:рабоч\w+\s+стол\w*|пространств\w*|десктоп\w*)$")


def _spaces() -> tuple[list[int], int]:
    """Живой список рабочих столов (главный экран) и текущий — через SkyLight, только чтение."""
    import ctypes
    import objc
    cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    cg._CGSDefaultConnection.restype = ctypes.c_int
    cg.CGSCopyManagedDisplaySpaces.restype = ctypes.c_void_p
    cid = cg._CGSDefaultConnection()
    arr = objc.objc_object(c_void_p=cg.CGSCopyManagedDisplaySpaces(cid))
    d = arr[0]
    return [int(x["ManagedSpaceID"]) for x in d["Spaces"]], int(d["Current Space"]["ManagedSpaceID"])


def desktop_space(low: str) -> str | None:
    """22.12 ночь: «Перейди в третий рабочий стол» шло к пилоту (вопрос об опасности + 21 с). Теперь Ctrl+← / Ctrl+→."""
    m = RX_SPACE.search(low)
    if not m:
        return None
    w = m.group(1)
    n = int(w) if w.isdigit() else next(i + 1 for i, o in enumerate(_ORD) if w.startswith(o[:4]) or w.startswith(o))
    if DRY:
        return f"Перешёл на рабочий стол {n} (тест)."
    try:
        sp, cur = _spaces()
    except Exception:  # noqa: BLE001
        return None
    if not 1 <= n <= len(sp):
        return f"Рабочих столов всего {len(sp)} — стола {n} нет."
    delta = (n - 1) - (sp.index(cur) if cur in sp else 0)
    if delta == 0:
        return f"Вы уже на рабочем столе {n}."
    status(f"шаг 1/1: рабочий стол {n}")
    for _ in range(abs(delta)):
        _osa(f'tell application "System Events" to key code {124 if delta > 0 else 123} using control down')
        time.sleep(0.45)
    ok = False
    for _ in range(12):                 # анимация перехода — до ~2,5 с
        try:
            ok = _spaces()[1] == sp[n - 1]
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            break
        time.sleep(0.2)
    _log("mac_fast", kind_="space", ok=ok)
    return f"Перешёл на рабочий стол {n}." if ok else f"Не смог перейти на рабочий стол {n} — проверьте сочетание Ctrl+стрелка в настройках клавиатуры."


RX_FCLOSE = re.compile(r"^закрой\s+(?:мне\s+)?(?:все\s+|всё\s+)?(?:окна|файлы|папки|вкладки)\s+(?:в\s+)?"
                       r"(?:finder\w*|финдер\w*|файндер\w*|фанд\w*|файнд\w*)(?:\s*,?\s*закрой\s+их\s+все)?$")


def finder_close(low: str) -> str | None:
    """22.12 ночь: «Закрой все файлы фанд(ер)» → облако ответило «Закрываю Finder». Теперь — закрыть окна Finder и проверить."""
    if not RX_FCLOSE.search(low):
        return None
    if DRY:
        return "Закрыл все окна Finder (тест)."
    _osa('tell application "Finder" to close every window')
    n = _osa('tell application "Finder" to count windows')
    _log("mac_fast", kind_="finder_close", ok=n == "0")
    return "Закрыл все окна Finder." if n == "0" else f"Закрыл не все окна Finder — осталось {n}."


def wallpaper(low: str) -> str | None:
    if not RX_WALL.search(low) or re.search(r"\bфото\b|картинк|\.(?:jpe?g|png|heic)\b|из\s+папк|\bна\s+\S+\s*$", low):
        return None          # «поставь на обои это фото», «поменяй обои на горы» — пилоту, он поймёт что именно
    status("шаг 1/2: выбираю обои")
    if DRY:
        return "Поменял обои (тест)."
    cur = _osa('tell application "System Events" to get picture of current desktop')
    pics = [p for d in ("/System/Library/Desktop Pictures", str(HOME / "Pictures" / "Wallpapers"))
            for p in (Path(d).glob("*") if Path(d).is_dir() else [])
            if p.suffix.lower() in (".heic", ".jpg", ".jpeg", ".png") and str(p) != cur and not p.name.startswith(".")]
    if not pics:
        return None
    p = random.choice(pics)
    status("шаг 2/2: ставлю обои")
    _osa(f'tell application "System Events" to tell every desktop to set picture to "{p}"')
    time.sleep(0.5)
    now = _osa('tell application "System Events" to get picture of current desktop')
    ok = bool(now) and now != cur
    _log("mac_fast", kind_="wallpaper", ok=ok)
    return f"Поменял обои: «{p.stem}»." if ok else None    # не вышло — пусть пилот попробует через Настройки


# ---------- калькулятор ----------
RX_CALC = re.compile(r"(?:посчитай|вычисли|сосчитай)\s+(?:в\s+калькулятор\w*|на\s+калькулятор\w*)\s+(.+)"
                     r"|^открой\s+калькулятор\w*\s*,?\s*(?:и\s+)?(?:посчитай|вычисли)\s+(.+)$")


def _expr(s: str) -> str | None:
    s = s.lower().replace(",", ".").strip(" ?.!")
    s = re.sub(r"\s*\.?\s*(?:и\s+)?(?:скажи|покажи|назови)\b.*$", "", s).strip(" .")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:%|процент\w*)\s+от\s+(\d+(?:\.\d+)?)", s)
    if m:
        return f"{m.group(2)}*{m.group(1)}/100"
    for w, o in ((r"умножить\s+на|умножь\s+на|помножить\s+на|x|×", "*"), (r"разделить\s+на|делить\s+на|поделить\s+на|÷", "/"),
                 (r"плюс", "+"), (r"минус", "-")):
        s = re.sub(rf"\s*(?:{w})\s*", o, s)
    s = s.replace(" ", "")
    return s if re.fullmatch(r"[\d.]+(?:[*/+-][\d.]+)+", s) else None


def _fmt(v: float) -> str:
    return str(int(round(v))) if abs(v - round(v)) < 1e-9 else f"{v:.6g}".replace(".", ",")


def calc(low: str) -> str | None:
    m = RX_CALC.search(low)
    if not m:
        return None
    e = _expr(m.group(1) or m.group(2))
    if not e:
        return None
    try:
        v = eval(e, {"__builtins__": {}}, {})       # только цифры и + - * / . (проверено регуляркой в _expr)
    except ZeroDivisionError:
        return "На ноль делить нельзя."
    status("шаг 1/2: открываю Калькулятор")
    if DRY:
        return f"{_fmt(v)} (тест)."
    _activate("Calculator")
    shown = ""
    if _wait_front(r"калькулятор|calculator", 5):
        import mac_ui
        status(f"шаг 2/2: набираю {e}")
        mac_ui.press("escape")
        mac_ui.press("escape")
        mac_ui.type_text(e + "=")
        time.sleep(0.4)
        try:
            import mac_ax
            shown = mac_ax.window_text(mac_ax.front()[0], limit=300)
        except Exception:  # noqa: BLE001
            shown = ""
    digits = re.sub(r"[\s\u00a0\u202f]", "", shown).replace(",", ".")
    same = _fmt(v).replace(",", ".") in digits
    _log("mac_fast", kind_="calc", ok=same)
    return f"{_fmt(v)}." + (" На калькуляторе то же." if same else "")


# ---------- Finder: папки ----------
RX_DIR = re.compile(r"^(?:открой\s+finder\s*,?\s*(?:и\s+)?)?(?:зайди|перейди)\s+в\s+(\S+(?:\s+стол)?)\s*,?\s*(?:и\s+)?открой\s+(?:там\s+)?папку\s+(.+)$"
                    r"|^(?:открой|покажи|выведи(?:\s+на\s+экран)?|зайди\s+в)\s+(?:мне\s+)?(?:в\s+(?:finder|финдер\w*)\s+)?(?:папку\s+|мои\s+|мою\s+)"
                    r"(\S+(?:\s+стол)?)(?:\s+в\s+(?:finder|финдер\w*|файндер\w*))?$")


def _home_dir(word: str) -> Path | None:
    w = word.lower()
    for k, v in DIRS.items():
        if w.startswith(k):
            return HOME / v if v else HOME
    return None


def folder(low: str, t: str) -> str | None:
    m = RX_DIR.match(low)
    if not m or re.search(r"\bмо[июя]\s+музык", low):     # «открой мою музыку» — это программа «Музыка», не папка
        return None
    if m.group(3):
        p = _home_dir(m.group(3))
    else:
        base = _home_dir(m.group(1))
        if not base or not base.is_dir():
            return None
        name = t[-len(m.group(2)):].strip(" .«»\"")
        p = next((c for c in base.iterdir() if c.is_dir() and c.name.lower() == name.lower()), None)
        if not p:
            return f"В папке {base.name} нет папки «{name}»."
    if not p or not p.is_dir():
        return None
    status(f"шаг 1/1: открываю папку {p.name}")
    if DRY:
        return f"Открыл папку {p.name} (тест)."
    _run(["open", str(p)])
    ok = _wait_front(r"finder", 5)
    _log("mac_fast", kind_="folder", ok=bool(ok))
    return f"Открыл папку {p.name} в Finder." if ok else f"Попросил Finder открыть {p.name}, но окно не появилось."


RX_FILE = re.compile(r"^(?:найди|открой|покажи)\s+(?:в\s+finder\s+)?(?:файл|документ)\s+(.+?)(?:\s+в\s+finder)?"
                     r"(?:\s+(?:из|в)\s+папк[еи]\s+(.+?))?(?:\s*,?\s*(?:и\s+)?открой\s+(?:его|её|ее))?$")


def file_open(low: str, t: str) -> str | None:
    """«найди в Finder файл X и открой его», «открой файл X из папки Документы/Y» — без агента и без ложной «опасности»."""
    m = RX_FILE.match(low)
    if not m or not (re.search(r"finder|из\s+папк|в\s+папке|открой\s+(?:его|её|ее)", low) or "." in m.group(1)):
        return None          # «открой файл отчёт» — у старой команды своё поведение
    import mac_control
    name = m.group(1).strip(" «»\"'")
    status(f"шаг 1/2: ищу файл {name[:30]}")
    if m.group(2):
        parts = [x for x in re.split(r"[/\\]+|\s+>\s+", m.group(2).strip(" «»\"'")) if x]
        base = _home_dir(parts[0]) if parts else None
        if base and base.is_dir():
            p = (base / _case(base, parts[1:]) / name) if len(parts) > 1 else base / name
            if p.is_file():
                status("шаг 2/2: открываю")
                return f"Нашёл: {p.parent.name}/{p.name}. " + (mac_control._open_say(p) if not DRY else "Открыл (тест).")
    if DRY:
        return f"Ищу и открываю {name} (тест)."
    status("шаг 2/2: открываю")
    return mac_control.open_file(name)


def _case(base: Path, parts: list[str]) -> str:
    """Подпапки без учёта регистра: «altronbench» → «AltronBench»."""
    cur = base
    for x in parts:
        hit = next((c for c in cur.iterdir() if c.is_dir() and c.name.lower() == x.lower()), None) if cur.is_dir() else None
        cur = hit or (cur / x)
    return str(cur.relative_to(base))


APP_ALIAS = {"текстовый редактор": "TextEdit", "текстэдит": "TextEdit", "текст эдит": "TextEdit", "карты": "Maps",
             "эпл карты": "Maps", "фото": "Photos", "фотографии": "Photos", "напоминания": "Reminders", "контакты": "Contacts",
             "словарь": "Dictionary", "часы": "Clock", "погода": "Weather", "просмотр": "Preview", "превью": "Preview",
             "мониторинг системы": "Activity Monitor", "дисковая утилита": "Disk Utility", "скриншот": "Screenshot"}
RX_APP = re.compile(r"^(?:открой|запусти|включи)\s+(?:мне\s+)?(?:программу\s+|приложение\s+)?(.+?)"
                    r"(?:\s*,\s*|\s+и\s+|\s+—\s+|\s+)(?:он|она|оно|оставь|не\s+закрывай|пусть|мне\s+(?:он\s+)?нуж\w+|нуж\w+|пожалуйста)\b.*$"
                    r"|^(?:открой|запусти)\s+(?:мне\s+)?(?:программу\s+|приложение\s+)?(текстовый редактор|текстэдит|текст эдит|эпл карты|"
                    r"мониторинг системы|дисковая утилита)$")


def app_open(low: str) -> str | None:
    """«Открой Терминал и оставь его открытым», «открой текстовый редактор» — программу, без лишних слов в имени."""
    m = RX_APP.match(low)
    if not m:
        return None
    name = (m.group(1) or m.group(2) or "").strip(" ,.")
    if not name or len(name.split()) > 3 or re.search(r"\b(?:сайт|папк|файл|настройк)\w*", name):
        return None
    import apps
    want = APP_ALIAS.get(name, name)
    path = apps.find_app(want) if not DRY else want
    if not path:
        return None
    status(f"шаг 1/1: открываю {Path(str(path)).stem}")
    if DRY:
        return f"Открыл {want} (тест)."
    _run(["open", "-a", str(path)])
    ok = _wait_front(re.escape(Path(str(path)).stem[:6]) + "|" + re.escape(name[:5]), 6)
    _log("mac_fast", kind_="app", app=Path(str(path)).stem, ok=bool(ok))
    return f"Открыл {ok[1] if ok else Path(str(path)).stem}." if ok else f"Попросил открыть {Path(str(path)).stem}, но окно не вышло вперёд."


# ---------- текст в новый документ ----------
RX_WRITE = re.compile(r"^открой\s+(textedit|текстэдит|текстовый редактор)\s*,?\s*(?:и\s+)?(?:напиши|напечатай|набери)\s+(.+)$")


def write_doc(low: str, t: str) -> str | None:
    m = RX_WRITE.match(low)
    if not m:
        return None
    txt = t[-len(m.group(2)):].strip().strip("«»\"'")
    import screen
    if screen.SECRET.search(txt):
        return "Такое (пароль, карта, код) я не печатаю."
    d = HOME / "Documents" / "Altron"
    p = d / f"Текст {time.strftime('%d.%m %H-%M-%S')}.txt"
    status("шаг 1/2: создаю документ")
    if DRY:
        return f"Написал в TextEdit: «{txt}» (тест)."
    d.mkdir(parents=True, exist_ok=True)
    p.write_text(txt + "\n", encoding="utf-8")       # свой новый файл — чужие окна и поля не трогаем
    status("шаг 2/2: открываю в TextEdit")
    _run(["open", "-a", "TextEdit", str(p)])
    ok = _wait_front(r"textedit", 6)
    _log("mac_fast", kind_="write", ok=bool(ok))
    return f"Написал «{txt[:60]}» в TextEdit (файл {p.name} в Документы/Altron)." if ok else f"Записал текст в {p}, но TextEdit не открылся."


# ---------- цепочки: «сделай А, потом Б и запиши его в заметку» ----------
_VERB = (r"(?:открой|зайди|перейди|запусти|включи|выключи|поставь|сделай|создай|запиши|сохрани|найди|посчитай|"
         r"покажи|выведи|переключись|поменяй|смени|прочитай|скажи|напиши)")
_SPLITV = r"(?:открой|зайди|перейди|запусти|включи|выключи|поставь|сделай|создай|запиши|сохрани|найди|покажи|выведи|переключись|поменяй|смени)"
RX_SPLIT = re.compile(r"\s*,?\s+(?:а\s+)?(?:потом|затем|после\s+этого|и\s+потом|и\s+затем)\s+|\s*;\s*|,\s+(?=" + _SPLITV + r"\b)"
                      r"|\s+и\s+(?=(?:запиши|сохрани|создай|поставь|включи|выключи|открой|зайди)\b)")
RX_IT = re.compile(r"^(?:запиши|сохрани|добавь)\s+(?:его|её|ее|это|этот\s+заголовок|заголовок|название|результат)\s+в\s+заметк\w*$")


def chain(t: str, low: str) -> str | None:
    parts = [p.strip(" ,.") for p in RX_SPLIT.split(t) if p and p.strip(" ,.")]
    if len(parts) < 2 or len(parts) > 5 or not all(re.match(_VERB + r"\b", p.lower()) for p in parts):
        return None
    if re.search(r"удал|стер|очист|отправ|купи|оплат|выключи\s+(?:компьютер|мак)", low):
        return None          # опасное — целиком прежним путём, со своими вопросами
    if DRY:
        return " → ".join(parts) + " (тест)."
    import altron as A
    outs, last = [], ""
    for i, p in enumerate(parts, 1):
        status(f"шаг {i}/{len(parts)}: {p[:40]}")
        if RX_IT.match(p.lower()) and (q := re.findall(r"«([^»]{2,120})»", last)):
            p = f"создай заметку «{q[-1]}»"
        r = str(A.handle(p) or "")
        _log("mac_chain_step", n=i, part=p[:80], ok=bool(r))
        outs.append(r.strip())
        last = r
        if not r or re.search(r"да/нет|«да»|Выполнить\?|Не понял|^Не (?:нашёл|смог|могу|получилось)", r):
            break           # вопрос «да/нет» или неудача — дальше не идём, честно говорим, на чём встали
    done = len(outs)
    tail = "" if done == len(parts) else f" Остальное ({len(parts) - done}) не делал."
    return " ".join(o for o in outs if o) + tail


_FILL = re.compile(r"^(?:давай|ну|слышь|слушай|пожалуйста|ладно|окей|ок|эй|быстро|сначала|альтрон|так)\b[\s,]*", re.I)
_CAN = re.compile(r"^(?:можешь|можете|сможешь|не\s+мог\s+бы\s+ты|не\s+могли\s+бы\s+вы|будь\s+добр\w*)\s*,?\s*", re.I)
_INF = {"показать": "покажи", "открыть": "открой", "поставить": "поставь", "сделать": "сделай", "создать": "создай",
        "включить": "включи", "выключить": "выключи", "найти": "найди", "посчитать": "посчитай", "зайти": "зайди",
        "запустить": "запусти", "поменять": "поменяй", "записать": "запиши", "перейти": "перейди"}
_SLANG = re.compile(r"^(?:вруби\w*|врубы|врубай|запили|открою)\s+", re.I)   # 22.12 ночь: «Открою карту» (слух) — 25 с ерунды


def normalize(s: str) -> str:
    """Живая речь → команда: «давай открой…», «можешь показать…», «сначала врубы Карты…» (без смены смысла)."""
    s = re.sub(r"\s+", " ", s.strip(" .!?"))
    for _ in range(3):
        s2 = _FILL.sub("", s)
        m = _CAN.match(s2)
        if m:
            rest = s2[m.end():]
            w = rest.split(" ", 1)
            if w and w[0].lower() in _INF:
                s2 = _INF[w[0].lower()] + (" " + w[1] if len(w) > 1 else "")
        s2 = _SLANG.sub("открой ", s2)
        s2 = re.sub(r"[\s,]+пожалуйста$", "", s2).strip(" ,.!?")
        if s2 == s:
            break
        s = s2
    return s


RX_NOTE = re.compile(r"^(?:создай|сделай|заведи|запиши|добавь)\s+(?:новую\s+|мне\s+)?заметку\s+(?:с\s+заголовком\s+|под\s+названием\s+|про\s+)?"
                     r"[«\"]?(.+?)[»\"]?\s*(?:,\s*|\s+)?(?:(?:и\s+)?(?:напиши|запиши|добавь|впиши)\s+(?:в\s+(?:неё|нее|ней|неe)\s*|туда\s*)?:?|с\s+текстом|:)\s*(.+)$", re.I)


def notes_new(low: str, t: str) -> str | None:
    """«создай заметку Список на вечер и напиши в неё: молоко…» — в Apple Notes (раньше уходило в свой список «заметк»)."""
    m = RX_NOTE.match(t)
    if not m:
        return None
    title, body = m.group(1).strip(" «»\"'"), m.group(2).strip(" «»\"'")
    if not title or not body:
        return None
    status("шаг 1/1: создаю заметку")
    if DRY:
        return f"Записал в Заметки: «{title}» (тест)."
    import apps
    r = apps.note(f"{title}\n{body}")
    _log("mac_fast", kind_="note", ok=r.startswith("Записал"))
    return r.replace("Записал в Заметки.", f"Записал в Заметки: «{title}».")


def handle(t: str, low: str) -> str | None:
    """Быстрый слой + журнал действий (22.12 ночь: на любом пути — голос, чат, агент — мозг знает, что сделано)."""
    r = _handle(t, low)
    if r and not DRY:
        try:
            import pilot_log
            pilot_log.add("fast", t, r)
        except Exception:  # noqa: BLE001
            pass
    return r


def _handle(t: str, low: str) -> str | None:
    t = normalize(t)
    low = t.lower()
    try:
        # явная цепочка («потом», «;», «… и запиши его в заметку») — по шагам; иначе сначала цельные команды
        strong = re.search(r"\b(?:потом|затем|после\s+этого)\b|;|\bи\s+(?:запиши|сохрани|создай)\b", low)
        if strong and (r := chain(t, low)):
            return r
        for fn in (wallpaper, desktop_space, finder_close, pane, site, search, calc):
            r = fn(low)
            if r:
                return r
        return notes_new(low, t) or folder(low, t) or write_doc(low, t) or file_open(low, t) or app_open(low)   # без «потом» — цепочки разбирает прежний путь (;;)
    except Exception as e:  # noqa: BLE001
        _log("mac_fast_error", error=str(e)[:200])
        return None
    finally:
        if _SHOWN[0]:      # показывали «шаг …» — после ответа чёлка не висит в «Делаю»
            _SHOWN[0] = False
            try:
                import hud
                hud.idle()
            except Exception:  # noqa: BLE001
                pass

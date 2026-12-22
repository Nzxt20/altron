"""Приложения, сайты, музыка и Telegram — только открыть/включить, ничего не отправлять.

«включи музыку», «пауза», «следующий трек», «громче/тише» (Music или Spotify)
«открой <приложение>» (ищет и по неточному имени), «открой <сайт>» → Chrome
«найди на ютубе <что>», «открой телеграм», «открой чат с <имя>»
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

import altron as A

SITES = {"ютуб": "https://www.youtube.com", "youtube": "https://www.youtube.com",
         "инстаграм": "https://www.instagram.com", "instagram": "https://www.instagram.com",
         "тикток": "https://www.tiktok.com", "tiktok": "https://www.tiktok.com",
         "гугл": "https://www.google.com", "google": "https://www.google.com",
         "почту gmail": "https://mail.google.com", "gmail": "https://mail.google.com", "джимейл": "https://mail.google.com",
         "ютуб студию": "https://studio.youtube.com", "youtube studio": "https://studio.youtube.com",
         "чат gpt": "https://chatgpt.com", "chatgpt": "https://chatgpt.com", "чатгпт": "https://chatgpt.com",
         "переводчик": "https://translate.google.com", "карты": "https://maps.google.com",
         # 20.12 train: частые сайты — раньше «открой фейсбук» уходило тяжёлому агенту
         "фейсбук": "https://www.facebook.com", "facebook": "https://www.facebook.com", "википедия": "https://ru.wikipedia.org",
         "википедию": "https://ru.wikipedia.org", "твиттер": "https://x.com", "twitter": "https://x.com",
         "гитхаб": "https://github.com", "github": "https://github.com", "яндекс": "https://ya.ru",
         "whatsapp": "https://web.whatsapp.com", "ватсап": "https://web.whatsapp.com", "claude": "https://claude.ai",
         "клод": "https://claude.ai", "нетфликс": "https://www.netflix.com", "netflix": "https://www.netflix.com",
         "алиэкспресс": "https://aliexpress.com", "амазон": "https://www.amazon.com",
         "olx": "https://www.olx.uz", "олх": "https://www.olx.uz", "uzum": "https://uzum.uz", "узум": "https://uzum.uz"}
APPS = {"хром": "Google Chrome", "chrome": "Google Chrome", "сафари": "Safari", "телеграм": "Telegram",
        "telegram": "Telegram", "музыку": "Music", "музыка": "Music", "заметки": "Notes", "календарь": "Calendar",
        "калькулятор": "Calculator", "терминал": "Terminal", "файндер": "Finder", "finder": "Finder",
        "фото": "Photos", "настройки": "System Settings", "почту": "Mail", "почта": "Mail",
        "напоминания": "Reminders", "final cut": "Final Cut Pro", "файнал кат": "Final Cut Pro",
        "браузер": "Google Chrome", "browser": "Google Chrome", "terminal": "Terminal", "safari": "Safari",
        "файлы": "Finder", "финдер": "Finder", "погода": "Weather", "погоду": "Weather", "часы": "Clock",
        "карты": "Maps", "монитор активности": "Activity Monitor", "диспетчер задач": "Activity Monitor",
        "фейстайм": "FaceTime", "сообщения": "Messages", "app store": "App Store", "эпстор": "App Store"}


class NoPermission(Exception):
    pass


def osa(script: str, *args: str) -> str:
    try:
        r = subprocess.run(["osascript", "-e", "on run argv", "-e", script, "-e", "end run", *args],
                           capture_output=True, text=True, timeout=8)
    except subprocess.TimeoutExpired:   # macOS ждёт «Разрешить управление…» от хозяина
        raise NoPermission from None
    if re.search(r"-1743|-10004|not authori[sz]ed|не разрешено", r.stderr, re.I):   # управление запрещено в настройках
        raise NoPermission
    return (r.stdout or r.stderr).strip()


PERM = ("Нужно разрешение: macOS спросит «разрешить управлять {app}?» — нажмите «Разрешить». "
        "Или: Настройки → Конфиденциальность и безопасность → Автоматизация.")


def running(app: str) -> bool:
    return subprocess.run(["pgrep", "-x", app], capture_output=True).returncode == 0


def player() -> str:
    """Spotify, если он открыт; иначе встроенная «Музыка» (есть на любом Маке)."""
    return "Spotify" if running("Spotify") else "Music"


def music(low: str) -> str | None:
    try:
        return _music(low)
    except NoPermission:
        return PERM.format(app=player())


def _held(p: str, drop: bool = False) -> bool:
    """nb12: на время разговора Альтрон сам ставит плеер на паузу (voice_turn.MUSIC) и потом включает.
    True — p стоит на ЕГО паузе (значит, до разговора играл); drop=True — команда хозяина: после разговора не включать."""
    import sys
    m = getattr(sys.modules.get("voice_turn"), "MUSIC", None)
    if m is None:
        return False
    with m.lock:                         # ждём, пока его pause() досчитает
        held = p in m.paused
        if drop:
            m.paused.clear()
    return held


_PLAY_RX = re.compile(r"(?:включ\w*|постав\w*|запуст\w*|сыгра\w*|играй)\s+(?:(?!следующ|предыдущ|прошл|друг)\w+\s+){0,3}"
                      r"(?:музык|песн|плейлист|трек)")
_YT_RX = re.compile(r"\b(?:на|в|с|через)\s+(?:ютуб\w*|youtube\w*)|\byoutube\b|\bютуб\w*")


def _yt_query(low: str) -> str:
    q = _YT_RX.sub(" ", low)
    q = re.sub(r"\b(?:альтрон|включ\w*|постав\w*|запуст\w*|сыгра\w*|играй|мне|нам|пожалуйста|какую-нибудь|какую|нибудь|"
               r"музык\w*|песн\w*|плейлист\w*|трек\w*)\b", " ", q)
    return " ".join(q.split())


def youtube_first(q: str) -> str | None:
    """Первый ролик поиска YouTube: только 11-значный id (текст страницы дальше не идёт — не «чужой текст»)."""
    try:
        import httpx   # адрес фиксированный (youtube.com), без переходов; safe_get ставил бы метку «чужой текст (web)» на ход
        r = httpx.get("https://www.youtube.com/results?search_query=" + quote(q), timeout=5, follow_redirects=False,
                      headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "ru,en;q=0.8"})
        m = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', r.text or "")
        return m.group(1) if m else None
    except Exception:  # noqa: BLE001
        return None


def open_in_browser(url: str) -> bool:
    """22.12 (хозяин): в уже открытом окне Chrome новой вкладкой — без окна «Кто использует Chrome?»;
    Chrome без окон — браузер по умолчанию. Адрес только youtube.com (встроенное действие, не чужой сайт)."""
    if not re.fullmatch(r"https://www\.youtube\.com/(?:watch\?v=[A-Za-z0-9_-]{11}|results\?search_query=[^\s\"\\]+)", url):
        return False
    if has_chrome() and running("Google Chrome"):
        try:
            r = osa('tell application "Google Chrome"\n if (count of windows) > 0 then\n'
                    ' tell front window to make new tab with properties {URL:item 1 of argv}\n activate\n return "ok"\n'
                    ' end if\n end tell\n return "no"', url)
        except NoPermission:
            r = ""
        if r == "ok":
            return True
    return subprocess.run(["open", url], capture_output=True).returncode == 0


def youtube_play(q: str, music: bool = True) -> str:
    """«Включи музыку на YouTube» — встроенное доверенное действие: сразу первый ролик на воспроизведение."""
    q = (q or "").strip() or "music mix"
    vid = youtube_first(q + (" music" if music else ""))
    if vid and open_in_browser(f"https://www.youtube.com/watch?v={vid}"):
        return f"Включаю на YouTube: {q}."
    if open_in_browser("https://www.youtube.com/results?search_query=" + quote(q + (" music" if music else ""))):
        return f"Открыл поиск на YouTube: {q} — первый ролик не нашёл, выберите сами."
    return "Не получилось открыть YouTube."


def _music(low: str) -> str | None:
    p = player()
    if _PLAY_RX.search(low) and _YT_RX.search(low):          # 22.12: «включи музыку на ютубе» — сразу YouTube
        return youtube_play(_yt_query(low))
    if _PLAY_RX.search(low) or low in ("играй", "продолжи музыку"):
        osa(f'tell application "{p}" to play')
        for i in range(4):               # nb96: «Включаю» — только если плеер правда заиграл
            if osa(f'tell application "{p}" to return player state as text') == "playing":
                return "Включаю музыку."
            __import__("time").sleep(0.25) if i < 3 else None
        # 22.12 (хозяин: «музыку через YouTube — да»): плеер не заиграл → включаем на YouTube
        if A.CFG.get("music_youtube", True):
            r = youtube_play(_yt_query(low))
            if not r.startswith("Не получилось"):
                return r
        return f"Не получилось включить музыку в {'Spotify' if p == 'Spotify' else '«Музыке»'}: плеер не заиграл."
    if re.fullmatch(r"(пауза|поставь на паузу|останови музыку|выключи музыку|стоп музыка)", low):
        _held(p, drop=True)              # nb12: иначе после разговора resume() снова включит
        if not running(p):               # nb96: tell application запустил бы закрытый плеер
            return "Сейчас ничего не играет."
        return "Пауза." if not osa(f'tell application "{p}" to pause') else "Не получилось поставить на паузу."
    if re.search(r"(следующ\w* (трек|песн\w*)|дальше трек|переключи трек|next)", low):
        if not running(p):
            return "Сейчас ничего не играет."
        return "Следующий трек." if not osa(f'tell application "{p}" to next track') else "Не получилось переключить трек."
    if re.search(r"(предыдущ\w* (трек|песн\w*)|прошл\w* (трек|песн\w*))", low):
        if not running(p):
            return "Сейчас ничего не играет."
        return "Предыдущий трек." if not osa(f'tell application "{p}" to previous track') else "Не получилось переключить трек."
    if re.search(r"(что (сейчас )?играет|какая (это )?песня)", low):
        if not running(p):
            return "Сейчас ничего не играет."
        cond = "true" if _held(p) else "player state is playing"   # nb12: на паузе от самого Альтрона — всё равно «играет»
        out = osa(f'tell application "{p}" to if {cond} then '
                  f'return (name of current track) & " — " & (artist of current track)')
        return f"Играет: {out}." if out and "error" not in out.lower() else "Сейчас ничего не играет."
    return None


def has_chrome() -> bool:
    return any((Path(b) / "Google Chrome.app").exists() for b in ("/Applications", str(Path.home() / "Applications")))


def chrome(url: str) -> bool:
    """03.12 mac: у нового человека Chrome может не быть — тогда браузер по умолчанию (обычно Safari)."""
    if has_chrome() and subprocess.run(["open", "-a", "Google Chrome", url], capture_output=True).returncode == 0:
        return True
    return subprocess.run(["open", url], capture_output=True).returncode == 0


def browser_name() -> str:
    return "Chrome" if has_chrome() else "браузере"


def find_app(name: str) -> str | None:
    """Найти приложение по неточному имени (Spotlight)."""
    name = APPS.get(name.lower(), name)
    if name == "Google Chrome" and not has_chrome():
        name = "Safari"                       # «открой браузер» на Маке без Chrome
    # 20.12 train: Terminal лежит в Utilities, Finder — в CoreServices; раньше «открой терминал» → «не нашёл» → агент
    for base in ("/Applications", "/System/Applications", "/System/Applications/Utilities", "/System/Library/CoreServices",
                 str(Path.home() / "Applications")):
        p = Path(base) / f"{name}.app"
        if p.exists():
            return str(p)
    out = subprocess.run(["mdfind", f"kMDItemContentType == 'com.apple.application-bundle' && "
                                    f"kMDItemDisplayName == '*{name}*'cd"], capture_output=True, text=True, timeout=10)
    hits = [h for h in out.stdout.splitlines() if h.endswith(".app") and "/Volumes/" not in h]
    return min(hits, key=len) if hits else None


def contact(name: str) -> str | None:
    """Имя → @username из config.yaml (telegram_contacts: {мама: username})."""
    book = {k.lower(): v for k, v in (A.CFG.get("telegram_contacts") or {}).items()}
    name = name.lower().strip(" .@")
    for k, v in book.items():   # «с мамой» → «мама», «с Алишером» → «алишер»
        if name == k or (len(k) >= 3 and name.startswith(k[:max(3, len(k) - 1)])):
            return v.lstrip("@")
    if re.fullmatch(r"[a-z][a-z0-9_]{4,31}", name):
        return name
    return None


BROWSER_THEN = re.compile(r"^(открой|запусти|включи)\s+(google\s+chrome|гугл\s+хром|хром|chrome|браузер|сафари|safari)"
                          r"\s*[,.]?\s*(и\s+|а\s+|потом\s+|затем\s+|и\s+потом\s+)?(.+)$")


# 21.12: разделы Системных настроек — сразу нужный экран (раньше «открой настройки Wi-Fi» шло в агента, 18 с)
PANES = [(r"блокировк\w*|экран\w*\s+блокировк\w*", "com.apple.Lock-Screen-Settings.extension", "Экран блокировки"),
         (r"wi-?fi|вай[\s-]?фай|вифи|беспроводн", "com.apple.wifi-settings-extension", "Wi-Fi"),
         (r"bluetooth|блют[уо][тз]", "com.apple.BluetoothSettings", "Bluetooth"),
         (r"звук\w*|громкост\w*|динамик\w*|микрофон\w*", "com.apple.Sound-Settings.extension", "Звук"),
         (r"экран\w*|диспле\w*|мониторо?в?|яркост\w*|разрешени\w*\s+экран", "com.apple.Displays-Settings.extension", "Дисплеи"),
         (r"батаре\w*|аккумулятор\w*|энергосбережени\w*|питани\w*", "com.apple.Battery-Settings.extension", "Аккумулятор"),
         (r"уведомлени\w*", "com.apple.Notifications-Settings.extension", "Уведомления"),
         (r"клавиатур\w*|раскладк\w*", "com.apple.Keyboard-Settings.extension", "Клавиатура"),
         (r"трекпад\w*|тачпад\w*", "com.apple.Trackpad-Settings.extension", "Трекпад"),
         (r"мыш[ьи]\w*", "com.apple.Mouse-Settings.extension", "Мышь"),
         (r"обо(и|ев)|заставк\w*\s+рабочего", "com.apple.Wallpaper-Settings.extension", "Обои"),
         (r"оформлени\w*|тем[аыу]\b|внешн\w+\s+вид\w*", "com.apple.Appearance-Settings.extension", "Оформление"),
         (r"сет[иь]\b|сетев\w*|интернет\w*", "com.apple.Network-Settings.extension", "Сеть"),
         (r"конфиденциальн\w*|безопасност\w*|приватност\w*|разрешени\w*", "com.apple.settings.PrivacySecurity.extension", "Конфиденциальность и безопасность"),
         (r"обновлени\w*", "com.apple.Software-Update-Settings.extension", "Обновление ПО"),
         (r"фокус\w*|не\s+беспокоить", "com.apple.Focus-Settings.extension", "Фокусирование"),
         (r"рабоч\w+\s+стол\w*|док\w*", "com.apple.Desktop-Settings.extension", "Рабочий стол и Dock"),
         (r"основн\w*|общ(ие|их)", "com.apple.systempreferences.GeneralSettings", "Основные")]
PANE_Q = re.compile(r"^(?:открой|покажи|зайди\s+в|перейди\s+в)\s+(?:системные\s+)?(?:настройк\w*|параметр\w*)\s+(.+)$"
                    r"|^(?:открой|покажи)\s+(.+?)\s+в\s+настройк\w*$")


def settings_pane(low: str) -> str | None:
    m = PANE_Q.match(low)
    if not m:
        return None
    what = (m.group(1) or m.group(2) or "").strip()
    if len(what.split()) > 4 or re.search(r"\b(?:в|во|у|для)\s+\w+", what):   # «звука в зуме» — настройки программы, не системы
        return None
    for rx, pane, name in PANES:
        if re.search(rf"^(?:{rx})", what) or re.search(rf"\b(?:{rx})", what):
            if os.environ.get("ALTRON_SELFTEST"):
                return f"Открываю настройки: {name} (тест)."
            subprocess.run(["open", f"x-apple.systempreferences:{pane}"], check=False, timeout=10)
            return f"Открываю настройки: {name}."
    return None


def handle(low: str) -> str | None:
    low = low.strip().rstrip(".!")
    r = settings_pane(low)
    if r:
        return r
    # 01.12: «открой Chrome, зайди в YouTube» — одна просьба: браузер + сайт/поиск, а не приложение «chrome, зайди в youtube»
    m = BROWSER_THEN.match(low)
    if m and m.group(4).strip(" ,."):
        rest = m.group(4).strip(" ,.")
        if not re.match(r"^(открой|запусти|зайди|найди|включи|поищи)\b", rest):
            rest = "открой " + rest
        r = handle(rest)
        if r:
            return r
    r = music(low)
    if r:
        return r
    m = re.match(r"^(?:включ\w*|постав\w*|запуст\w*)\s+(?:на|в)\s+(?:ютуб\w*|youtube)\s+(.+)", low)
    if m:                                          # 22.12: «включи на ютубе X» — сразу играть, а не страница поиска
        return youtube_play(m.group(1).strip(" .!"), music=False)
    m = re.match(r"^(найди|включи|открой|поищи) на (ютубе|youtube)\s+(.+)", low)
    if m:
        chrome("https://www.youtube.com/results?search_query=" + quote(m.group(3)))
        return f"Ищу на YouTube: {m.group(3)}."
    m = re.match(r"^(открой|напиши в|зайди в) (чат|переписку|диалог) с\s+(.+)", low)
    if m:
        who = contact(m.group(3))
        if who:
            subprocess.run(["open", f"tg://resolve?domain={who}"], check=False)
            return f"Открываю чат с {m.group(3)} в Telegram. Писать буду только после вашего «да»."
        subprocess.run(["open", "-a", "Telegram"], check=False)
        _who = re.sub(r"(ам|ап|ёт|ет)ой$", lambda x: x.group(1) + "а", m.group(3).strip())   # 21.12: «с мамой» → «мама»
        _who = re.sub(r"(ом)$", "", _who) if re.search(r"(рат|руг|ын|ед)ом$", _who) else _who      # «с братом» → «брат»
        return (f"Открыл Telegram, но не знаю юзернейм: {_who}. "
                "Скажите его латиницей или добавьте в настройки: telegram_contacts.")
    m = re.match(r"^(открой|запусти|зайди на|зайди в)\s+(сайт\s+)?(.+?)(\s+в\s+(хроме|chrome|браузере|новой вкладке|новом окне|сафари|safari))?$", low)
    if not m:
        return None
    name = m.group(3).strip(" .!")
    if name in SITES or m.group(2) or m.group(4) or re.search(r"\.(com|ru|uz|org|net|io|ai|app|me)\b", name):
        url = SITES.get(name) or (name if name.startswith("http") else "https://" + name.replace(" ", ""))
        return f"Открываю {name} в {browser_name()}." if chrome(url) else f"Не смог открыть {name}."
    app = find_app(name)
    if app:
        # 20.12: настоящее имя (диск не различает регистр: «calculator.app»), курсор сам идёт к значку в Dock,
        # по-русски в ответе и проверка, что программа правда запустилась
        ap = Path(app)
        try:
            stem = next((f[:-4] for f in os.listdir(ap.parent) if f.lower() == ap.name.lower()), ap.stem)
        except OSError:
            stem = ap.stem
        import skills
        if not os.environ.get("ALTRON_SELFTEST"):
            try:
                import mac_hands
                mac_hands.dock_click(stem, f"Открываю {skills.APP_SAY.get(stem, stem)}")
            except Exception:  # noqa: BLE001
                pass
        if subprocess.run(["open", app], capture_output=True).returncode == 0:
            say = skills.APP_SAY.get(stem, stem)
            if not os.environ.get("ALTRON_SELFTEST") and not skills._app_running(stem):
                return f"Запустил {say}, но окно пока не появилось — проверьте."
            return f"Открываю {say}."
    if len(name.split()) > 3 or re.search(r"[,;]", name):
        return None   # 01.12: это фраза, а не имя приложения — пусть поймёт мозг
    return f"Не нашёл приложение «{name}»."


def note(text: str) -> str:
    """Новая заметка в Apple Notes (заголовок — начало текста)."""
    title = text.strip().split("\n")[0][:60]
    import apple_pim   # такая заметка уже есть — не дублируем
    if apple_pim.note_exists(text):
        return "Такая заметка уже есть — не дублирую."
    try:
        osa('tell application "Notes" to make new note with properties {name:(item 1 of argv), body:(item 2 of argv)}',
            title, text.strip())
    except NoPermission:
        return PERM.format(app="Заметками")
    A.log("note", title=title)
    return "Записал в Заметки."

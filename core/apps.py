"""Приложения, сайты, музыка и Telegram — только открыть/включить, ничего не отправлять.

«включи музыку», «пауза», «следующий трек», «громче/тише» (Music или Spotify)
«открой <приложение>» (ищет и по неточному имени), «открой <сайт>» → Chrome
«найди на ютубе <что>», «открой телеграм», «открой чат с <имя>»
"""
from __future__ import annotations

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
         "olx": "https://www.olx.uz", "олх": "https://www.olx.uz", "uzum": "https://uzum.uz", "узум": "https://uzum.uz"}
APPS = {"хром": "Google Chrome", "chrome": "Google Chrome", "сафари": "Safari", "телеграм": "Telegram",
        "telegram": "Telegram", "музыку": "Music", "музыка": "Music", "заметки": "Notes", "календарь": "Calendar",
        "калькулятор": "Calculator", "терминал": "Terminal", "файндер": "Finder", "finder": "Finder",
        "фото": "Photos", "настройки": "System Settings", "почту": "Mail", "почта": "Mail",
        "напоминания": "Reminders", "final cut": "Final Cut Pro", "файнал кат": "Final Cut Pro",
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


def _music(low: str) -> str | None:
    p = player()
    if re.search(r"(включи|поставь|запусти|играй)\s+(музык|песн|плейлист|трек)", low) or low in ("играй", "продолжи музыку"):
        osa(f'tell application "{p}" to play')
        return "Включаю музыку."
    if re.fullmatch(r"(пауза|поставь на паузу|останови музыку|выключи музыку|стоп музыка)", low):
        osa(f'tell application "{p}" to pause')
        return "Пауза."
    if re.search(r"(следующ\w* (трек|песн\w*)|дальше трек|переключи трек|next)", low):
        osa(f'tell application "{p}" to next track')
        return "Следующий трек."
    if re.search(r"(предыдущ\w* (трек|песн\w*)|прошл\w* (трек|песн\w*))", low):
        osa(f'tell application "{p}" to previous track')
        return "Предыдущий трек."
    if re.search(r"(что (сейчас )?играет|какая (это )?песня)", low):
        if not running(p):
            return "Сейчас ничего не играет."
        out = osa(f'tell application "{p}" to if player state is playing then '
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
    name = APPS.get(name, name)
    for base in ("/Applications", "/System/Applications", str(Path.home() / "Applications")):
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


def handle(low: str) -> str | None:
    low = low.strip().rstrip(".!")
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
        return (f"Открыл Telegram, но не знаю юзернейм «{m.group(3)}». "
                "Скажите его латиницей или добавьте в настройки: telegram_contacts.")
    m = re.match(r"^(открой|запусти|зайди на|зайди в)\s+(сайт\s+)?(.+?)(\s+в\s+(хроме|chrome|браузере|новой вкладке|новом окне|сафари|safari))?$", low)
    if not m:
        return None
    name = m.group(3).strip(" .!")
    if name in SITES or m.group(2) or m.group(4) or re.search(r"\.(com|ru|uz|org|net|io|ai|app|me)\b", name):
        url = SITES.get(name) or (name if name.startswith("http") else "https://" + name.replace(" ", ""))
        return f"Открываю {name} в {browser_name()}." if chrome(url) else f"Не смог открыть {name}."
    app = find_app(name)
    if app and subprocess.run(["open", app], capture_output=True).returncode == 0:
        return f"Открываю {Path(app).stem}."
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

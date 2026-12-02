"""База проверенных AppleScript-рецептов с поиском (идея macos-automator-mcp kbLoader, код свой).

    mac_recipes.search("вкладки safari")        # → [{"id": "safari_tabs", "title": ..., "args": [...]}]
    mac_recipes.run("finder_open", ["~/Downloads"], state)

Аргументы передаются ОТДЕЛЬНО от текста скрипта (mac_control.osa_args → on run argv): чужой текст не станет кодом.
Рецепты с risk medium/high выполняются только после «да». Свои рецепты хозяин может добавить в
config/mac_recipes.json (тот же формат) — они проверяются так же и всегда считаются risk ≥ medium.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRY = os.environ.get("ALTRON_SELFTEST") == "1"


def R(id_: str, title: str, keys: str, script: str, args: list[str] | None = None, risk: str = "low") -> dict:
    return {"id": id_, "title": title, "keys": keys, "script": script.strip(), "args": args or [], "risk": risk}


RECIPES: list[dict] = [
    # --- Finder и файлы ---
    R("finder_open", "Открыть папку в Finder", "finder папка открой folder покажи",
      'on run argv\ntell application "Finder"\nopen (POSIX file (item 1 of argv))\nactivate\nend tell\nend run', ["путь"]),
    R("finder_current", "Какая папка открыта в Finder", "finder текущая папка путь где",
      'tell application "Finder" to if (count of windows) > 0 then return POSIX path of (target of front window as alias)'),
    R("finder_selection", "Какие файлы выделены в Finder", "finder выделенные файлы выбранные selection",
      'set out to ""\ntell application "Finder" to repeat with f in (get selection)\n'
      'set out to out & (POSIX path of (f as alias)) & linefeed\nend repeat\nreturn out'),
    R("finder_reveal", "Показать файл в Finder", "finder показать файл reveal где лежит",
      'on run argv\ntell application "Finder"\nreveal (POSIX file (item 1 of argv))\nactivate\nend tell\nend run', ["путь"]),
    R("finder_new_window", "Новое окно Finder", "finder новое окно", 'tell application "Finder"\nmake new Finder window\nactivate\nend tell'),
    R("trash_count", "Сколько файлов в корзине", "корзина сколько trash",
      'tell application "Finder" to return count of items of trash'),
    # --- браузеры ---
    R("safari_url", "Адрес и заголовок вкладки Safari", "safari сафари адрес ссылка вкладка url",
      'tell application "Safari" to return (URL of current tab of front window) & linefeed & (name of current tab of front window)'),
    R("safari_tabs", "Список вкладок Safari", "safari сафари вкладки все список",
      'set out to ""\ntell application "Safari" to repeat with t in tabs of front window\n'
      'set out to out & (name of t) & linefeed\nend repeat\nreturn out'),
    R("chrome_url", "Адрес и заголовок вкладки Chrome", "chrome хром адрес ссылка вкладка url",
      'tell application "Google Chrome" to return (URL of active tab of front window) & linefeed & (title of active tab of front window)'),
    R("chrome_tabs", "Список вкладок Chrome", "chrome хром вкладки все список",
      'set out to ""\ntell application "Google Chrome" to repeat with t in tabs of front window\n'
      'set out to out & (title of t) & linefeed\nend repeat\nreturn out'),
    R("open_url_safari", "Открыть адрес в Safari", "safari сафари открой сайт адрес",
      'on run argv\ntell application "Safari"\nopen location (item 1 of argv)\nactivate\nend tell\nend run', ["url"]),
    # --- система ---
    R("front_app", "Какое приложение активно", "активное приложение окно переднем фронт",
      'tell application "System Events" to return name of first application process whose frontmost is true'),
    R("running_apps", "Какие приложения запущены", "запущены приложения программы открыты список",
      'tell application "System Events" to return name of every application process whose background only is false'),
    R("notify", "Показать уведомление", "уведомление notification покажи",
      'on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run', ["заголовок", "текст"]),
    R("say", "Сказать текст системным голосом", "скажи say голос произнеси",
      'on run argv\nsay (item 1 of argv)\nend run', ["текст"]),
    R("clipboard_get", "Что в буфере обмена", "буфер обмена clipboard скопировано",
      'return (the clipboard as text)'),
    R("clipboard_set", "Положить текст в буфер обмена", "буфер обмена скопируй clipboard положи",
      'on run argv\nset the clipboard to (item 1 of argv)\nend run', ["текст"]),
    R("sleep_display", "Погасить экран", "погаси экран дисплей сон", 'do shell script "pmset displaysleepnow"', risk="medium"),
    R("dark_toggle", "Переключить тёмную тему", "тема тёмная светлая переключи dark",
      'tell application "System Events" to tell appearance preferences to set dark mode to not dark mode'),
    R("minimize_app", "Свернуть все окна приложения", "сверни окна приложения minimize",
      'on run argv\ntell application "System Events" to tell process (item 1 of argv)\n'
      'repeat with w in windows\nset value of attribute "AXMinimized" of w to true\nend repeat\nend tell\nend run', ["приложение"]),
    R("eject_all", "Извлечь все внешние диски", "извлеки диски флешку eject",
      'tell application "Finder" to eject (every disk whose ejectable is true)', risk="medium"),
    # --- музыка ---
    R("music_playlist", "Включить плейлист в Музыке", "музыка плейлист включи music playlist",
      'on run argv\ntell application "Music" to play playlist (item 1 of argv)\nend run', ["плейлист"]),
    R("music_track", "Что играет в Музыке", "музыка что играет трек песня",
      'tell application "Music" to if player state is playing then return (name of current track) & " — " & (artist of current track)'),
    R("spotify_track", "Что играет в Spotify", "spotify спотифай что играет трек",
      'tell application "Spotify" to return (name of current track) & " — " & (artist of current track)'),
    # --- PIM ---
    R("mail_unread", "Сколько непрочитанных писем", "почта письма непрочитанные mail сколько",
      'tell application "Mail" to return unread count of inbox'),
    R("reminders_lists", "Списки в Напоминаниях", "напоминания списки reminders",
      'tell application "Reminders" to return name of every list'),
    R("reminders_open", "Невыполненные напоминания Apple", "напоминания дела невыполненные reminders список",
      'set out to ""\ntell application "Reminders" to repeat with r in (reminders whose completed is false)\n'
      'set out to out & (name of r) & linefeed\nend repeat\nreturn out'),
    R("reminders_add", "Добавить в Напоминания Apple", "напоминания добавь дело reminders задача",
      'on run argv\ntell application "Reminders" to make new reminder with properties {name:(item 1 of argv)}\nend run', ["текст"]),
    R("reminders_done", "Отметить напоминание Apple выполненным", "напоминание выполнено отметь сделано",
      'on run argv\ntell application "Reminders"\nset r to first reminder whose name contains (item 1 of argv) and completed is false\n'
      'set completed of r to true\nreturn name of r\nend tell\nend run', ["текст"]),
    R("notes_folders", "Папки в Заметках", "заметки папки notes",
      'tell application "Notes" to return name of every folder'),
    R("calendar_list", "Список календарей", "календари список calendar",
      'tell application "Calendar" to return name of every calendar'),
    # --- общение (только после «да») ---
    R("imessage_send", "Отправить iMessage/SMS", "сообщение imessage смс sms отправь напиши",
      'on run argv\ntell application "Messages"\nset s to 1st account whose service type = iMessage\n'
      'send (item 2 of argv) to participant (item 1 of argv) of s\nend tell\nend run', ["номер или почта", "текст"], risk="high"),
    R("facetime_call", "Позвонить через iPhone/FaceTime", "позвони звонок facetime call телефон",
      'on run argv\nopen location "tel://" & (item 1 of argv)\nend run', ["номер"], risk="high"),
    # --- карты и телефон ---
    R("maps_route", "Маршрут в Картах", "карты маршрут доехать дорога maps как",
      'on run argv\nopen location "maps://?daddr=" & (item 1 of argv) & "&dirflg=d"\nend run', ["куда (URL-кодировано)"]),
    R("maps_search", "Найти место в Картах", "карты найди место maps где",
      'on run argv\nopen location "maps://?q=" & (item 1 of argv)\nend run', ["что (URL-кодировано)"]),
    R("iphone_mirroring", "Открыть iPhone на Маке (Повтор экрана iPhone)", "айфон iphone телефон повтор экрана mirroring",
      'tell application "iPhone Mirroring" to activate'),
    R("shortcut_input", "Быстрая команда с входным текстом", "быстрая команда shortcut ввод запусти",
      'on run argv\ntell application "Shortcuts Events" to run shortcut (item 1 of argv) with input (item 2 of argv)\nend run',
      ["имя команды", "текст"], risk="medium"),
    # --- 03.12 jarvis-hands: расширение базы (проверено osacompile) ---
    R("finder_new_folder", "Создать папку на рабочем столе", "finder создай папку новая desktop",
      'on run argv\ntell application "Finder" to make new folder at desktop with properties {name:(item 1 of argv)}\nend run', ["имя"], "medium"),
    R("finder_empty_selection_count", "Сколько файлов выделено в Finder", "finder выделено сколько файлов",
      'tell application "Finder" to return count of (get selection)'),
    R("finder_home", "Открыть домашнюю папку", "finder домой домашняя папка home",
      'tell application "Finder"\nopen home\nactivate\nend tell'),
    R("finder_downloads", "Открыть Загрузки", "finder загрузки downloads открой",
      'tell application "Finder"\nopen (path to downloads folder)\nactivate\nend tell'),
    R("finder_documents", "Открыть Документы", "finder документы documents открой",
      'tell application "Finder"\nopen (path to documents folder)\nactivate\nend tell'),
    R("finder_desktop_folder", "Открыть Рабочий стол как папку", "finder рабочий стол папка desktop",
      'tell application "Finder"\nopen (path to desktop folder)\nactivate\nend tell'),
    R("finder_apps_folder", "Открыть Программы", "finder программы applications",
      'tell application "Finder"\nopen (path to applications folder)\nactivate\nend tell'),
    R("finder_list_view", "Finder: вид списком", "finder вид список list view",
      'tell application "Finder" to set current view of front window to list view'),
    R("finder_icon_view", "Finder: вид значками", "finder вид значки icon view",
      'tell application "Finder" to set current view of front window to icon view'),
    R("finder_column_view", "Finder: вид колонками", "finder вид колонки column view",
      'tell application "Finder" to set current view of front window to column view'),
    R("finder_close_windows", "Закрыть все окна Finder", "finder закрой окна all windows",
      'tell application "Finder" to close every window'),
    R("finder_disks", "Список подключённых дисков", "диски подключённые тома volumes флешки",
      'tell application "Finder" to return name of every disk'),
    R("finder_free_space", "Свободное место на главном диске", "свободное место диск память free space",
      'tell application "Finder" to return (free space of startup disk) / 1.0E+9 as string'),
    R("trash_open", "Открыть Корзину", "корзина открой trash",
      'tell application "Finder"\nopen trash\nactivate\nend tell'),
    R("trash_empty", "Очистить Корзину", "корзина очисти trash empty",
      'tell application "Finder" to empty the trash', [], "high"),
    R("finder_file_size", "Размер файла", "размер файла size сколько весит",
      'on run argv\ntell application "Finder" to return (size of (POSIX file (item 1 of argv) as alias)) as string\nend run', ["путь"]),
    R("finder_duplicate", "Дублировать файл", "дублируй копия файла duplicate",
      'on run argv\ntell application "Finder" to duplicate (POSIX file (item 1 of argv) as alias)\nend run', ["путь"], "medium"),
    R("finder_label_red", "Пометить файл красным", "метка красная файл tag label",
      'on run argv\ntell application "Finder" to set label index of (POSIX file (item 1 of argv) as alias) to 2\nend run', ["путь"], "medium"),
    R("finder_comment", "Комментарий файла", "комментарий файла comment",
      'on run argv\ntell application "Finder" to return comment of (POSIX file (item 1 of argv) as alias)\nend run', ["путь"]),
    R("finder_sidebar_toggle", "Показать/скрыть боковую панель Finder", "finder боковая панель sidebar",
      'tell application "System Events" to tell process "Finder" to click menu item 1 of menu 1 of menu bar item "Вид" of menu bar 1'),
    R("finder_hidden_toggle", "Показать/скрыть скрытые файлы (хоткей)", "скрытые файлы показать hidden",
      'tell application "System Events" to keystroke "." using {command down, shift down}'),
    R("safari_new_tab", "Новая вкладка Safari", "safari новая вкладка new tab",
      'tell application "Safari"\nactivate\ntell front window to set current tab to (make new tab)\nend tell'),
    R("safari_close_tab", "Закрыть вкладку Safari", "safari закрой вкладку close tab",
      'tell application "Safari" to close current tab of front window'),
    R("safari_reload", "Обновить страницу Safari", "safari обнови страницу reload",
      'tell application "Safari" to set URL of current tab of front window to (URL of current tab of front window)'),
    R("safari_text", "Текст страницы Safari", "safari текст страницы прочитай",
      'tell application "Safari" to return text of current tab of front window'),
    R("safari_tab_count", "Сколько вкладок в Safari", "safari сколько вкладок count",
      'tell application "Safari" to return count of tabs of front window'),
    R("safari_windows_count", "Сколько окон Safari", "safari окон сколько",
      'tell application "Safari" to return count of windows'),
    R("safari_private", "Приватное окно Safari", "safari приватное окно private",
      'tell application "Safari" to activate\ntell application "System Events" to keystroke "n" using {command down, shift down}'),
    R("safari_history_back", "Safari назад", "safari назад back",
      'tell application "Safari" to do JavaScript "history.back()" in current tab of front window'),
    R("safari_scroll_top", "Safari: в начало страницы", "safari наверх начало scroll top",
      'tell application "Safari" to do JavaScript "window.scrollTo(0,0)" in current tab of front window'),
    R("chrome_new_tab", "Новая вкладка Chrome", "chrome новая вкладка new tab",
      'on run argv\ntell application "Google Chrome"\nactivate\ntell front window to make new tab with properties {URL:(item 1 of argv)}\nend tell\nend run', ["url"]),
    R("chrome_close_tab", "Закрыть вкладку Chrome", "chrome закрой вкладку close tab",
      'tell application "Google Chrome" to close active tab of front window'),
    R("chrome_reload", "Обновить страницу Chrome", "chrome обнови страницу reload",
      'tell application "Google Chrome" to reload active tab of front window'),
    R("chrome_back", "Chrome назад", "chrome назад back",
      'tell application "Google Chrome" to go back active tab of front window'),
    R("chrome_forward", "Chrome вперёд", "chrome вперёд forward",
      'tell application "Google Chrome" to go forward active tab of front window'),
    R("chrome_tab_count", "Сколько вкладок в Chrome", "chrome сколько вкладок count",
      'tell application "Google Chrome" to return count of tabs of front window'),
    R("chrome_windows_count", "Сколько окон Chrome", "chrome окон сколько",
      'tell application "Google Chrome" to return count of windows'),
    R("chrome_incognito", "Окно инкогнито Chrome", "chrome инкогнито incognito",
      'tell application "Google Chrome" to make new window with properties {mode:"incognito"}'),
    R("chrome_open_url", "Открыть адрес в Chrome", "chrome открой сайт адрес url",
      'on run argv\ntell application "Google Chrome"\nactivate\nopen location (item 1 of argv)\nend tell\nend run', ["url"]),
    R("chrome_js_title", "Заголовок страницы Chrome через JS", "chrome заголовок title js",
      'tell application "Google Chrome" to return execute active tab of front window javascript "document.title"'),
    R("chrome_scroll_top", "Chrome: в начало страницы", "chrome наверх начало scroll top",
      'tell application "Google Chrome" to execute active tab of front window javascript "window.scrollTo(0,0)"'),
    R("chrome_scroll_bottom", "Chrome: в конец страницы", "chrome вниз конец scroll bottom",
      'tell application "Google Chrome" to execute active tab of front window javascript "window.scrollTo(0,document.body.scrollHeight)"'),
    R("volume_get", "Какая громкость", "громкость сколько volume",
      'return output volume of (get volume settings)'),
    R("volume_set", "Установить громкость", "громкость установи volume set",
      'on run argv\nset volume output volume ((item 1 of argv) as integer)\nend run', ["0-100"]),
    R("mute_on", "Выключить звук", "выключи звук mute",
      'set volume with output muted'),
    R("mute_off", "Включить звук", "включи звук unmute",
      'set volume without output muted'),
    R("beep", "Звуковой сигнал", "сигнал бип beep", 'beep 1'),
    R("system_info", "Версия macOS и имя компьютера", "версия macos система компьютер имя system info",
      'return (system version of (system info)) & " " & (computer name of (system info))'),
    R("uptime", "Сколько Mac работает без перезагрузки", "аптайм uptime работает",
      'return do shell script "uptime | sed \'s/,.*users.*//\'"'),
    R("battery", "Заряд батареи", "батарея заряд battery",
      'return do shell script "pmset -g batt | grep -o \'[0-9]*%\' | head -1"'),
    R("wifi_name", "Имя Wi-Fi сети", "вайфай сеть имя wifi network",
      'return do shell script "networksetup -getairportnetwork en0"'),
    R("local_ip", "Локальный IP-адрес", "локальный ip адрес local",
      'return do shell script "ipconfig getifaddr en0"'),
    R("disk_usage", "Занято на диске", "диск занято usage df",
      'return do shell script "df -h / | tail -1 | awk \'{print $3 \\" из \\" $2 \\", занято \\" $5}\'"'),
    R("cpu_load", "Загрузка процессора", "процессор загрузка cpu load",
      'return do shell script "uptime | awk -F\'load averages?: \' \'{print $2}\'"'),
    R("top_processes", "Самые тяжёлые процессы", "процессы тяжёлые top cpu",
      'return do shell script "ps -Arco comm,pcpu | sort -k2 -nr | head -5"'),
    R("hide_app", "Спрятать приложение", "спрячь приложение hide",
      'on run argv\ntell application "System Events" to set visible of process (item 1 of argv) to false\nend run', ["приложение"]),
    R("show_app", "Показать приложение", "покажи приложение show unhide",
      'on run argv\ntell application "System Events" to set visible of process (item 1 of argv) to true\nend run', ["приложение"]),
    R("quit_app", "Закрыть приложение", "закрой приложение quit",
      'on run argv\ntell application (item 1 of argv) to quit\nend run', ["приложение"], "medium"),
    R("activate_app", "Выдвинуть приложение вперёд", "активируй приложение activate вперёд",
      'on run argv\ntell application (item 1 of argv) to activate\nend run', ["приложение"]),
    R("app_windows_count", "Сколько окон у приложения", "сколько окон приложения windows count",
      'on run argv\ntell application "System Events" to return count of windows of process (item 1 of argv)\nend run', ["приложение"]),
    R("app_window_names", "Названия окон приложения", "названия окон приложения window names",
      'on run argv\ntell application "System Events" to return name of every window of process (item 1 of argv)\nend run', ["приложение"]),
    R("fullscreen_toggle", "Полный экран (Ctrl+Cmd+F)", "полный экран fullscreen",
      'tell application "System Events" to keystroke "f" using {control down, command down}'),
    R("screen_size", "Размер экрана", "размер экрана разрешение screen size",
      'tell application "Finder" to return bounds of window of desktop'),
    R("mission_control", "Mission Control", "mission control обзор окон",
      'tell application "Mission Control" to launch'),
    R("show_desktop_key", "Показать рабочий стол (F11-жест)", "показать рабочий стол desktop",
      'tell application "System Events" to key code 103'),
    R("spotlight_open", "Открыть Spotlight", "spotlight поиск открой",
      'tell application "System Events" to keystroke space using {command down}'),
    R("screenshot_clip", "Скриншот области в буфер", "скриншот в буфер clipboard screenshot",
      'do shell script "screencapture -ci"'),
    R("screenshot_to_desktop", "Скриншот экрана на рабочий стол", "скриншот на рабочий стол screenshot desktop",
      'do shell script "screencapture -x ~/Desktop/shot-$(date +%H%M%S).png"'),
    R("lock_screen", "Заблокировать экран", "заблокируй экран lock",
      'tell application "System Events" to keystroke "q" using {control down, command down}', [], "medium"),
    R("logout_dialog", "Выйти из учётной записи", "выйти из системы logout",
      'tell application "System Events" to log out', [], "high"),
    R("restart_dialog", "Перезагрузить Mac", "перезагрузи mac restart",
      'tell application "System Events" to restart', [], "high"),
    R("shutdown_dialog", "Выключить Mac", "выключи mac shutdown",
      'tell application "System Events" to shut down', [], "high"),
    R("sleep_mac", "Усыпить Mac", "усыпи mac sleep",
      'tell application "System Events" to sleep', [], "medium"),
    R("dnd_on_key", "Не беспокоить (Shortcuts)", "не беспокоить focus dnd",
      'do shell script "shortcuts run \\"Не беспокоить\\" 2>&1 || true"'),
    R("night_shift_hint", "Открыть настройки дисплея", "дисплей настройки night shift",
      'do shell script "open x-apple.systempreferences:com.apple.Displays-Settings.extension"'),
    R("open_settings_wifi", "Настройки Wi-Fi", "настройки wifi вайфай",
      'do shell script "open x-apple.systempreferences:com.apple.wifi-settings-extension"'),
    R("open_settings_bluetooth", "Настройки Bluetooth", "настройки bluetooth блютуз",
      'do shell script "open x-apple.systempreferences:com.apple.BluetoothSettings"'),
    R("open_settings_sound", "Настройки звука", "настройки звук sound",
      'do shell script "open x-apple.systempreferences:com.apple.Sound-Settings.extension"'),
    R("open_settings_battery", "Настройки батареи", "настройки батарея battery",
      'do shell script "open x-apple.systempreferences:com.apple.Battery-Settings.extension"'),
    R("open_settings_privacy", "Настройки конфиденциальности", "настройки конфиденциальность privacy",
      'do shell script "open x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension"'),
    R("open_settings_keyboard", "Настройки клавиатуры", "настройки клавиатура keyboard",
      'do shell script "open x-apple.systempreferences:com.apple.Keyboard-Settings.extension"'),
    R("open_settings_trackpad", "Настройки трекпада", "настройки трекпад trackpad",
      'do shell script "open x-apple.systempreferences:com.apple.Trackpad-Settings.extension"'),
    R("open_settings_dock", "Настройки Dock", "настройки dock док",
      'do shell script "open x-apple.systempreferences:com.apple.Desktop-Settings.extension"'),
    R("open_settings_notifications", "Настройки уведомлений", "настройки уведомления notifications",
      'do shell script "open x-apple.systempreferences:com.apple.Notifications-Settings.extension"'),
    R("open_settings_accessibility", "Настройки универсального доступа", "настройки универсальный доступ accessibility",
      'do shell script "open x-apple.systempreferences:com.apple.Accessibility-Settings.extension"'),
    R("activity_monitor", "Открыть Мониторинг системы", "мониторинг системы activity monitor",
      'tell application "Activity Monitor" to activate'),
    R("terminal_new", "Новое окно Терминала", "терминал новое окно terminal",
      'tell application "Terminal"\nactivate\ndo script ""\nend tell'),
    R("calculator_open", "Открыть Калькулятор", "калькулятор calculator", 'tell application "Calculator" to activate'),
    R("textedit_new", "Новый документ TextEdit", "textedit новый документ текст",
      'tell application "TextEdit"\nactivate\nmake new document\nend tell'),
    R("preview_open_file", "Открыть файл в Просмотре", "просмотр preview открой файл pdf картинка",
      'on run argv\ntell application "Preview" to open (POSIX file (item 1 of argv))\nactivate application "Preview"\nend run', ["путь"]),
    R("open_with_default", "Открыть файл программой по умолчанию", "открой файл open default",
      'on run argv\ntell application "Finder" to open (POSIX file (item 1 of argv) as alias)\nend run', ["путь"]),
    R("notes_new", "Новая заметка", "заметки новая заметка note",
      'on run argv\ntell application "Notes" to make new note with properties {name:(item 1 of argv), body:(item 2 of argv)}\nend run', ["заголовок", "текст"], "medium"),
    R("notes_count", "Сколько заметок", "заметки сколько count notes",
      'tell application "Notes" to return count of notes'),
    R("notes_titles", "Названия последних заметок", "заметки названия titles последние",
      'tell application "Notes" to return name of (notes 1 thru 5)'),
    R("notes_search", "Найти заметки по слову", "заметки найди search",
      'on run argv\ntell application "Notes" to return name of (notes whose name contains (item 1 of argv))\nend run', ["слово"]),
    R("contacts_find", "Найти контакт", "контакты найди contact person",
      'on run argv\ntell application "Contacts" to return name of (people whose name contains (item 1 of argv))\nend run', ["имя"]),
    R("contacts_phone", "Телефон контакта", "контакт телефон номер phone",
      'on run argv\ntell application "Contacts" to return value of phones of (first person whose name contains (item 1 of argv))\nend run', ["имя"]),
    R("contacts_count", "Сколько контактов", "контакты сколько count",
      'tell application "Contacts" to return count of people'),
    R("reminders_count_open", "Сколько невыполненных напоминаний", "напоминания сколько осталось count",
      'tell application "Reminders" to return count of (reminders whose completed is false)'),
    R("reminders_today", "Напоминания на сегодня", "напоминания сегодня today",
      'tell application "Reminders" to return name of (reminders whose completed is false and due date is not missing value and due date < ((current date) + 1 * days))'),
    R("calendar_names", "Какие есть календари", "календари список calendars",
      'tell application "Calendar" to return name of calendars'),
    R("calendar_today", "События на сегодня", "календарь сегодня события today",
      'tell application "Calendar"\nset d0 to current date\nset time of d0 to 0\nset d1 to d0 + 1 * days\nset out to ""\nrepeat with c in calendars\nrepeat with e in (events of c whose start date >= d0 and start date < d1)\nset out to out & (summary of e) & linefeed\nend repeat\nend repeat\nreturn out\nend tell'),
    R("calendar_open", "Открыть Календарь", "открой календарь calendar", 'tell application "Calendar" to activate'),
    R("mail_unread_count", "Сколько непрочитанных писем", "почта непрочитанные сколько mail unread count",
      'tell application "Mail" to return unread count of inbox'),
    R("mail_check", "Проверить почту", "почта проверь новые check mail",
      'tell application "Mail" to check for new mail'),
    R("mail_latest_subjects", "Темы последних писем", "почта последние письма темы subjects",
      'tell application "Mail" to return subject of (messages 1 thru 5 of inbox)'),
    R("mail_new_draft", "Черновик письма (не отправляется)", "почта новое письмо черновик draft",
      'on run argv\ntell application "Mail"\nset m to make new outgoing message with properties {subject:(item 2 of argv), content:(item 3 of argv), visible:true}\ntell m to make new to recipient with properties {address:(item 1 of argv)}\nactivate\nend tell\nend run', ["кому", "тема", "текст"], "medium"),
    R("music_play", "Музыка: играть", "музыка играй play", 'tell application "Music" to play'),
    R("music_pause", "Музыка: пауза", "музыка пауза pause", 'tell application "Music" to pause'),
    R("music_next", "Музыка: следующий трек", "музыка следующий next", 'tell application "Music" to next track'),
    R("music_prev", "Музыка: предыдущий трек", "музыка предыдущий previous", 'tell application "Music" to previous track'),
    R("music_volume", "Музыка: громкость", "музыка громкость volume music",
      'on run argv\ntell application "Music" to set sound volume to ((item 1 of argv) as integer)\nend run', ["0-100"]),
    R("music_shuffle_on", "Музыка: перемешать", "музыка перемешай shuffle",
      'tell application "Music" to set shuffle enabled to true'),
    R("music_shuffle_off", "Музыка: не перемешивать", "музыка обычный порядок shuffle off",
      'tell application "Music" to set shuffle enabled to false'),
    R("music_state", "Музыка: что сейчас", "музыка состояние играет state",
      'tell application "Music" to return player state as string'),
    R("spotify_play", "Spotify: играть", "spotify спотифай играй play", 'tell application "Spotify" to play'),
    R("spotify_pause", "Spotify: пауза", "spotify спотифай пауза pause", 'tell application "Spotify" to pause'),
    R("spotify_next", "Spotify: следующий", "spotify спотифай следующий next", 'tell application "Spotify" to next track'),
    R("spotify_prev", "Spotify: предыдущий", "spotify спотифай предыдущий previous", 'tell application "Spotify" to previous track'),
    R("spotify_volume", "Spotify: громкость", "spotify спотифай громкость volume",
      'on run argv\ntell application "Spotify" to set sound volume to ((item 1 of argv) as integer)\nend run', ["0-100"]),
    R("spotify_toggle", "Spotify: играть/пауза", "spotify спотифай переключи playpause",
      'tell application "Spotify" to playpause'),
    R("photos_open", "Открыть Фото", "фото открой photos", 'tell application "Photos" to activate'),
    R("facetime_open", "Открыть FaceTime", "facetime открой", 'tell application "FaceTime" to activate'),
    R("messages_open", "Открыть Сообщения", "сообщения открой messages", 'tell application "Messages" to activate'),
    R("telegram_open", "Открыть Telegram", "telegram телеграм открой", 'tell application "Telegram" to activate'),
    R("system_settings_open", "Открыть Системные настройки", "системные настройки open settings",
      'tell application "System Settings" to activate'),
    R("keychain_open", "Открыть Связку ключей", "связка ключей keychain", 'tell application "Keychain Access" to activate'),
    R("clipboard_len", "Длина текста в буфере", "буфер длина clipboard length",
      'return length of (the clipboard as text)'),
    R("clipboard_upper", "Буфер: ЗАГЛАВНЫМИ", "буфер заглавные upper clipboard",
      'set t to the clipboard as text\nset the clipboard to do shell script "echo " & quoted form of t & " | tr \'[:lower:]\' \'[:upper:]\'"'),
    R("clipboard_trim", "Буфер: убрать пробелы по краям", "буфер обрежь пробелы trim clipboard",
      'set t to the clipboard as text\nset the clipboard to do shell script "printf %s " & quoted form of t & " | xargs"'),
    R("date_today", "Сегодняшняя дата", "дата сегодня date today",
      'return (current date) as string'),
    R("time_now", "Который час", "время который час time now",
      'return time string of (current date)'),
    R("weekday_now", "День недели", "день недели weekday",
      'return weekday of (current date) as string'),
    R("alert_dialog", "Показать окно с сообщением", "окно сообщение dialog alert",
      'on run argv\ndisplay dialog (item 1 of argv) buttons {"OK"} default button "OK" giving up after 20\nend run', ["текст"]),
    R("speak_ru", "Сказать по-русски (Milena)", "скажи по-русски say russian",
      'on run argv\nsay (item 1 of argv) using "Milena"\nend run', ["текст"]),
    R("choose_file_path", "Выбрать файл и вернуть путь", "выбери файл choose file",
      'return POSIX path of (choose file)'),
    R("open_terminal_dir", "Терминал в папке", "терминал в папке terminal here",
      'on run argv\ntell application "Terminal"\nactivate\ndo script "cd " & quoted form of (item 1 of argv)\nend tell\nend run', ["путь"], "medium"),
    R("empty_clipboard", "Очистить буфер обмена", "очисти буфер clear clipboard",
      'set the clipboard to ""'),
    R("sys_events_frontmost_title", "Заголовок активного окна", "заголовок окна активного window title",
      'tell application "System Events"\nset p to first application process whose frontmost is true\ntry\nreturn name of front window of p\non error\nreturn name of p\nend try\nend tell'),
    R("sys_events_click_menu", "Нажать пункт меню приложения", "пункт меню menu item click",
      'on run argv\ntell application "System Events" to tell process (item 1 of argv) to click menu item (item 3 of argv) of menu 1 of menu bar item (item 2 of argv) of menu bar 1\nend run', ["приложение", "меню", "пункт"], "medium"),
    R("sys_events_key", "Нажать клавишу по коду", "нажми клавишу key code",
      'on run argv\ntell application "System Events" to key code ((item 1 of argv) as integer)\nend run', ["код"], "medium"),
    R("sys_events_type", "Напечатать текст в активное окно", "напечатай текст type keystroke",
      'on run argv\ntell application "System Events" to keystroke (item 1 of argv)\nend run', ["текст"], "medium"),
    R("move_window_corner", "Окно активного приложения в левый верх", "окно в угол move window corner",
      'tell application "System Events"\nset p to first application process whose frontmost is true\ntell p to set position of front window to {0, 30}\nend tell'),
    R("resize_window_big", "Окно активного приложения 1200x800", "размер окна resize window",
      'tell application "System Events"\nset p to first application process whose frontmost is true\ntell p to set size of front window to {1200, 800}\nend tell'),
]


def _stem(w: str) -> str:
    w = w.lower().replace("ё", "е")
    return w[:max(4, len(w) - 2)] if len(w) > 4 else w


def all_recipes() -> list[dict]:
    out = list(RECIPES)
    f = ROOT / "config" / "mac_recipes.json"
    if f.exists():
        try:
            for x in json.loads(f.read_text()):
                if isinstance(x, dict) and x.get("id") and x.get("script"):
                    x = R(str(x["id"]), str(x.get("title", x["id"])), str(x.get("keys", "")), str(x["script"]),
                          list(x.get("args") or []), x.get("risk") if x.get("risk") in ("medium", "high") else "medium")
                    out.append(x)
        except (ValueError, OSError):
            pass
    return out


def search(q: str, n: int = 5) -> list[dict]:
    words = [_stem(w) for w in re.findall(r"\w+", q.lower()) if len(w) > 2]
    scored = []
    for r in all_recipes():
        hay = (r["keys"] + " " + r["title"] + " " + r["id"].replace("_", " ")).lower().replace("ё", "е")
        s = sum(1 for w in words if w in hay)
        if s:
            scored.append((s, r))
    scored.sort(key=lambda x: -x[0])
    return [{"id": r["id"], "title": r["title"], "args": r["args"], "risk": r["risk"]} for _, r in scored[:n]]


def describe(q: str) -> str:
    hits = search(q)
    if not hits:
        return "Подходящих рецептов нет."
    return "; ".join(f"{h['id']} — {h['title']}" + (f" (аргументы: {', '.join(h['args'])})" if h["args"] else "")
                     for h in hits)


def run(id_: str, args: list[str] | None = None, state: dict | None = None) -> str:
    r = next((x for x in all_recipes() if x["id"] == id_), None)
    if not r:
        return f"Нет рецепта «{id_}». " + describe(id_)
    args = [os.path.expanduser(str(a)) if str(a).startswith("~") else str(a) for a in (args or [])]
    if len(args) < len(r["args"]):
        return "Не хватает: " + ", ".join(r["args"][len(args):]) + "."

    def go() -> str:
        if DRY:
            return f"Рецепт {id_} (тест)."
        import mac_control
        ok, out, err = mac_control.osa_args(r["script"], *args)
        try:
            import altron
            altron.log("mac_recipe", id=id_, ok=ok, status="сделано" if ok else "не вышло")
        except Exception:  # noqa: BLE001
            pass
        if not ok:
            return f"«{r['title']}» не вышло: {mac_control.why(err)}."
        return (out[:800] if out else f"Готово: {r['title'].lower()}.")

    if r["risk"] != "low":
        import guard
        what = r["title"].lower() + (": " + " / ".join(a[:60] for a in args) if args else "")
        return guard.ask({} if state is None else state, what, go, key=f"recipe:{id_}:{'|'.join(args)[:100]}", risk=r["risk"])
    return go()


def selftest() -> bool:
    ids = {r["id"] for r in RECIPES}
    return (len(ids) == len(RECIPES) and search("вкладки сафари")[0]["id"] in ("safari_tabs", "safari_url")
            and search("маршрут до дома")[0]["id"] == "maps_route" and all("argv" in r["script"] for r in RECIPES if r["args"])
            and next(r for r in RECIPES if r["id"] == "imessage_send")["risk"] == "high")

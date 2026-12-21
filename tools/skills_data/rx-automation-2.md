# область: Автоматизация

### запуск-набора-приложений-applescript
name: AppleScript: открыть набор приложений одним скриптом
keys: applescript, osascript, tell application, открыть несколько приложений, рабочий набор для монтажа
desc: Один запуск открывает Premiere, браузер и папку проекта.
when: Каждый раз вручную открываешь одни и те же программы.
steps:
1. Открой Script Editor (Spotlight: Script Editor).
2. Впиши `tell application "Adobe Premiere Pro 2025" to activate` (имя как в папке Applications).
3. Добавь `tell application "Safari" to activate`.
4. Папка: `do shell script "open ~/Movies/Проект"`.
5. Проверь кнопкой Run (⌘R).
6. Сохрани: File → Export, формат Application, или запуск `osascript файл.scpt`.
errors:
- не найдено приложение: имя неточное, посмотри его в /Applications
- нет доступа: System Settings → Privacy & Security → Automation, разреши
check:
- запуск открывает все программы без ручных кликов

### applescript-диалог-ввода
name: AppleScript: окно ввода текста и запись в файл
keys: display dialog, default answer, osascript диалог, спросить текст, записать ответ в файл
desc: Всплывает окно «Что записать?», ответ дописывается в заметки.txt.
when: Нужна быстрая запись идеи с любой клавиши.
steps:
1. В Script Editor: `set r to text returned of (display dialog "Идея?" default answer "")`.
2. `do shell script "echo " & quoted form of r & " >> ~/Documents/идеи.txt"`.
3. Дата: `set d to do shell script "date +%F"` и пиши `d & " " & r`.
4. Через терминал: `osascript ~/Scripts/idea.scpt`.
5. Горячую клавишу дай через Shortcuts (действие Run AppleScript).
errors:
- ошибка при Cancel (-128): оберни в `try … end try`
- кавычки в тексте ломают команду: всегда `quoted form of`
check:
- после ввода строка появилась в идеи.txt

### shortcuts-ссылка-в-заметки-из-safari
name: Shortcuts: сохранить ссылку из меню «Поделиться» в Notes
keys: shortcuts share sheet, поделиться в ярлык, сохранить ссылку в заметки, share sheet ярлык iPhone
desc: Из Safari одним нажатием ссылка и заголовок падают в заметку «Ссылки».
when: Копишь ссылки в разных местах.
steps:
1. Shortcuts → New Shortcut, в настройках (i) включи Show in Share Sheet, тип: URLs.
2. Добавь Get Details of Safari Web Page → Page Title.
3. Добавь Text: заголовок, перенос, `Shortcut Input`.
4. Добавь Append to Note: заметка «Ссылки», Add: End.
5. Показ: Show Notification «Сохранено».
6. В Safari: Share → твой ярлык.
errors:
- ярлыка нет в списке: в Share Sheet прокрути вниз → Edit Actions
- заметка не находится: сначала создай её вручную
check:
- в Notes в конце заметки появилась новая ссылка

### shortcuts-автоматизация-по-зарядке-iphone
name: Shortcuts на iPhone: автоматизация при подключении зарядки
keys: personal automation, автоматизация iphone, при зарядке, триггер shortcuts, ночной режим ярлык
desc: При подключении к зарядке iPhone сам включает нужное, например фокус «Сон».
when: Хочешь действие без запуска вручную.
steps:
1. Shortcuts → вкладка Automation → «+» → Charger.
2. Выбери Is Connected, Next.
3. Добавь действие, например Set Focus → Sleep.
4. Для тихого запуска в конце переключи Run Immediately (вместо Ask Before Running).
5. Done и проверь, воткнув кабель.
errors:
- каждый раз спрашивает подтверждение: не включён Run Immediately
- триггер не сработал: на iOS у части действий всё же остаётся запрос, их заменяют другими
check:
- воткни зарядку: действие выполнилось само

### shortcuts-запуск-из-терминала
name: Запустить ярлык Shortcuts из терминала Mac
keys: shortcuts run, shortcuts cli, запуск ярлыка из bash, shortcuts list, ярлык из скрипта
desc: Ярлык запускается командой, её можно вставить в cron или скрипт.
when: Ярлык нужен как шаг в автоматизации.
steps:
1. Список: `shortcuts list`.
2. Запуск: `shortcuts run "Имя ярлыка"`.
3. С файлом на вход: `shortcuts run "Имя" -i ~/Desktop/a.jpg`.
4. Результат в файл: `shortcuts run "Имя" -o ~/Desktop/out.txt`.
5. Для Shortcuts запускай из своей учётной записи (не из sudo).
errors:
- Couldn't find shortcut: имя с точностью до пробелов и кавычек
- висит без ответа: ярлык ждёт диалога, убери интерактивные шаги
check:
- команда запускает ярлык и завершается кодом 0

### задача-по-расписанию-через-cron
name: cron: запуск скрипта по расписанию на Mac
keys: crontab, cron mac, расписание, crontab -e, запуск каждый день в 9, задание по времени
desc: Скрипт запускается каждый день в нужное время.
when: Нужна простая повторяющаяся задача без launchd.
steps:
1. `crontab -e`, откроется vim: нажми `i`.
2. Строка: `30 9 * * * /usr/bin/python3 /Users/me/rep.py >> /tmp/rep.log 2>&1`.
3. Поля: минуты, часы, день, месяц, день недели.
4. Выйди: Esc, затем `:wq`.
5. Проверь: `crontab -l`.
6. Дай Terminal доступ: System Settings → Privacy → Full Disk Access.
errors:
- задача не стартует: в cron нет твоего PATH, пиши полные пути
- на закрытом Mac не работает: cron не будит ноутбук
check:
- через минуту после теста в /tmp/rep.log есть вывод

### launchd-автозапуск-при-входе
name: launchd: запускать скрипт при входе в систему
keys: launchd plist, LaunchAgents, RunAtLoad, KeepAlive, автозапуск скрипта mac, launchctl
desc: Скрипт стартует после входа и перезапускается, если упал.
when: Бот или сервис должен жить на Mac постоянно.
steps:
1. Файл `~/Library/LaunchAgents/com.me.bot.plist`.
2. Ключи: `Label`, `ProgramArguments` (массив: python и путь скрипта), `RunAtLoad` true, `KeepAlive` true.
3. Логи: `StandardOutPath` и `StandardErrorPath` в `/tmp/bot.log`.
4. Загрузка: `launchctl load ~/Library/LaunchAgents/com.me.bot.plist`.
5. Остановка: `launchctl unload` с тем же путём.
6. Проверка: `launchctl list | grep com.me`.
errors:
- Load failed 5: ошибка в plist, проверь `plutil -lint файл`
- сразу падает: полные пути и рабочая папка (`WorkingDirectory`)
check:
- после перезахода в систему процесс жив

### launchd-папка-наблюдатель
name: launchd: реагировать на изменения в папке (WatchPaths)
keys: WatchPaths, launchd папка, следить за папкой, запуск при новом файле, QueueDirectories
desc: Новый файл в папке сам запускает скрипт обработки.
when: Нужен наблюдатель без запущенной программы.
steps:
1. Создай plist как для LaunchAgent.
2. Добавь ключ `WatchPaths` (массив) с `/Users/me/Inbox`.
3. В `ProgramArguments` — путь к скрипту обработки.
4. `ThrottleInterval` поставь 10 (секунд) против частого запуска.
5. `launchctl load` как обычно.
6. В скрипте обрабатывай все файлы папки: запуск не говорит, какой новый.
errors:
- скрипт запускается кольцом: он сам меняет папку, переноси результат наружу
- файл ещё копируется: подожди, пока размер перестанет расти
check:
- брось файл: в логе видно запуск

### folder-actions-на-mac
name: Folder Actions: действие на папку в Finder
keys: folder actions, действия с папкой, automator папка, autoshowing, новый файл в папке автомат
desc: Файл, брошенный в папку, получает действие, например переименование.
when: Хочешь автоматику без кода.
steps:
1. Открой Automator → New Document → Folder Action.
2. Сверху выбери папку, например Inbox.
3. Добавь действия: Filter Finder Items (Kind is Images) → Rename Finder Items.
4. Сохрани (⌘S).
5. Проверь: Finder → ПКМ по папке → Services → Folder Actions Setup.
6. Положи файл и посмотри результат.
errors:
- не срабатывает: в Folder Actions Setup не стоит галочка у папки
- папки на внешнем диске: может не работать, переноси действие на папку в Home
check:
- брошенное фото переименовано автоматически

### быстрое-действие-finder-конвертация
name: Automator: Quick Action «Конвертировать в JPG» в Finder
keys: quick action, automator, быстрые действия finder, ПКМ меню, конвертировать картинки
desc: В меню правой кнопки появляется пункт «В JPG» для выбранных фото.
when: Часто переводишь PNG/HEIC в JPG.
steps:
1. Automator → New Document → Quick Action.
2. Сверху: Workflow receives current `image files` in `Finder`.
3. Добавь действие Change Type of Images → To: JPEG.
4. Сохрани с названием «В JPG» (⌘S).
5. Выдели файлы в Finder → ПКМ → Quick Actions → В JPG.
6. Изменить: System Settings → Extensions → Finder.
errors:
- пункт не виден: включи его в Extensions → Finder
- файл заменяется: вставь перед ним Copy Finder Items
check:
- рядом с исходниками появились .jpg

### fswatch-слежение-за-папкой
name: fswatch: слежение за папкой из терминала
keys: fswatch, brew install fswatch, следить за файлами, изменения в папке, xargs реакция
desc: Команда печатает путь каждого нового файла и запускает действие.
when: Нужен быстрый наблюдатель на одну сессию.
steps:
1. `brew install fswatch`.
2. Смотри события: `fswatch -0 ~/Inbox`.
3. Реакция: `fswatch -0 ~/Inbox | while read -d "" f; do echo "$f"; done`.
4. Фильтр: `fswatch -0 -e ".*" -i "\\.mov$" ~/Inbox`.
5. Перед действием подожди: `sleep 2`.
6. Для постоянной работы оберни в LaunchAgent.
errors:
- команда срабатывает дважды: событие приходит на создание и изменение, добавь `--event Created`
- файл ещё неполный: проверяй, что размер не растёт
check:
- создай файл `touch ~/Inbox/a.mov` и увидишь путь

### ffmpeg-нормализовать-громкость-пачкой
name: ffmpeg: выровнять громкость всех видео в папке (loudnorm)
keys: loudnorm, нормализация звука, ffmpeg громкость пачкой, -16 LUFS, for цикл ffmpeg
desc: Все ролики получают громкость около -14 LUFS, видео не пережимается.
when: Звук в клипах разной громкости.
steps:
1. `brew install ffmpeg`.
2. Папка `out`: `mkdir out`.
3. Цикл zsh: `for f in *.mp4; do ffmpeg -i "$f" -c:v copy -af loudnorm=I=-14:TP=-1.5:LRA=11 -c:a aac -b:a 192k "out/$f"; done`.
4. Для YouTube подходит -14, для подкастов -16.
5. Проверка уровня: `ffmpeg -i out/a.mp4 -af ebur128 -f null - 2>&1 | tail -12`.
errors:
- звук хуже: loudnorm за один проход приблизителен, для точности делай два прохода
- пробелы в именах: кавычки вокруг `"$f"` обязательны
check:
- в ebur128 показатель Integrated около -14

### ffmpeg-mov-в-mp4-пачкой
name: ffmpeg: перегнать все .mov в mp4 одной командой
keys: mov в mp4, пакетная конвертация, ffmpeg libx264, for f in *.mov, ffmpeg crf
desc: Из папки с .mov получаются компактные .mp4 для телеграма и сайта.
when: Накопилась папка исходников с телефона.
steps:
1. Перейди в папку: `cd ~/Movies/raw && mkdir -p mp4`.
2. `for f in *.mov; do ffmpeg -i "$f" -c:v libx264 -crf 20 -preset medium -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart "mp4/${f%.mov}.mp4"; done`.
3. Меньше размер — `-crf 24`, лучше качество — `-crf 18`.
4. Аппаратно на Mac: замени кодек на `-c:v h264_videotoolbox -b:v 8M`.
5. Не бросай исходники, пока не посмотришь результат.
errors:
- не открывается в QuickTime: забыл `-pix_fmt yuv420p`
- повернуто: проверь метаданные поворота, ffmpeg обычно поворачивает сам
check:
- число файлов в mp4/ равно числу .mov

### ffmpeg-аудио-в-mp3-пачкой
name: ffmpeg: достать звук из всех видео в mp3
keys: видео в mp3, извлечь аудио, ffmpeg -vn, libmp3lame, пакетно mp3
desc: Каждое видео в папке превращается в mp3 с тем же именем.
when: Нужна озвучка или музыка из набора роликов.
steps:
1. `mkdir -p mp3`.
2. `for f in *.mp4; do ffmpeg -i "$f" -vn -c:a libmp3lame -q:a 2 "mp3/${f%.mp4}.mp3"; done`.
3. `-q:a 2` примерно 190 кбит/с; `-b:a 320k` для максимума.
4. Без перекодирования AAC: `-vn -c:a copy "${f%.mp4}.m4a"`.
5. Для .mov и .mkv измени маску и суффикс.
errors:
- No such file: пустая маска, проверь расширение
- звук тише: добавь `-af volume=3dB` или loudnorm
check:
- число mp3 равно числу видео

### ffmpeg-склеить-без-перекодирования
name: ffmpeg: склеить клипы без перекодирования (concat)
keys: concat, склеить видео ffmpeg, list.txt, -c copy, объединить файлы
desc: Несколько кусков, снятых одинаково, склеены в один за секунды.
when: Файлы камеры с одинаковыми кодеком и размером нужно сшить.
steps:
1. Сделай `list.txt`: строки вида `file 'a.mp4'`.
2. Быстро из терминала: `for f in *.mp4; do echo "file '$f'"; done > list.txt`.
3. `ffmpeg -f concat -safe 0 -i list.txt -c copy joined.mp4`.
4. Если параметры разные, перекодируй: `-c:v libx264 -crf 20 -c:a aac`.
5. Порядок файлов проверь в list.txt.
errors:
- рывки на стыках: разные fps или параметры, перекодируй
- Unsafe file name: добавь `-safe 0`
check:
- длительность равна сумме кусков: `ffprobe joined.mp4`

### ffmpeg-контактный-лист-кадров
name: ffmpeg: превью-сетка кадров из видео (contact sheet)
keys: tile ffmpeg, контактный лист, сетка кадров, превью видео картинкой, fps tile
desc: Одна картинка 5×4 с кадрами всего ролика для быстрого просмотра.
when: Нужно увидеть содержание длинного видео или выбрать кадр.
steps:
1. `ffmpeg -i in.mp4 -vf "fps=1/10,scale=320:-1,tile=5x4" -frames:v 1 sheet.jpg`.
2. `fps=1/10` — кадр раз в 10 секунд.
3. Число кадров в сетке: колонки×строки.
4. Хочешь по номеру кадра в картинке: нумерацию добавь через Preview.
5. Для пачки оберни в `for f in *.mp4`.
errors:
- сетка неполная: видео короче, чем нужно для 20 кадров, увеличь частоту
- серые пробелы: допустимо, это пустые ячейки
check:
- sheet.jpg открывается, видны 20 кадров

### ffmpeg-вырезать-паузы-тишины
name: ffmpeg: вырезать паузы и тишину из записи голоса
keys: silenceremove, убрать паузы, тишина в записи, подкаст обрезать тишину, silencedetect
desc: Из голосовой записи убраны долгие паузы.
when: Диктор или голос с длинными паузами для озвучки.
steps:
1. Найди паузы: `ffmpeg -i in.wav -af silencedetect=noise=-35dB:d=0.7 -f null - 2>&1 | grep silence`.
2. Вырезать: `ffmpeg -i in.wav -af "silenceremove=stop_periods=-1:stop_duration=0.7:stop_threshold=-35dB" out.wav`.
3. Порог -35 dB подбери на слух, шумная комната — -30 dB.
4. Оставляй 0.2–0.3 с воздуха, чтобы речь не слипалась.
5. Для видео этот фильтр не годится: звук сдвинется, режь по таймкодам.
errors:
- съедаются тихие слова: порог ниже (-40 dB)
- слипшаяся речь: увеличь stop_duration
check:
- результат короче исходника, речь слышна цельно

### python-переименовать-файлы-по-номерам
name: Python: переименовать файлы по шаблону с нумерацией
keys: переименовать файлы пачкой, pathlib rename, нумерация файлов, scene_001, массовое переименование
desc: Файлы в папке получают имена вида сцена_001.mp4 по порядку.
when: Нужен порядок имён для импорта в монтаж.
steps:
1. Файл `ren.py`: `from pathlib import Path`.
2. `files = sorted(Path('.').glob('*.mp4'))`.
3. Сухой прогон: `for i,f in enumerate(files,1): print(f, '->', f'scene_{i:03d}.mp4')`.
4. Убедившись, замени print на `f.rename(f.with_name(f'scene_{i:03d}.mp4'))`.
5. Запуск из нужной папки: `python3 ren.py`.
errors:
- перезаписались файлы: новое имя совпало с чужим, сначала тест print
- порядок не тот: сортируй по `f.stat().st_mtime`
check:
- `ls` показывает scene_001, scene_002, …

### python-отправка-файла-в-telegram
name: Python: отправить файл или видео в Telegram через Bot API
keys: sendDocument, telegram bot отправить файл, requests post файл, уведомление с файлом, sendVideo
desc: Скрипт присылает готовый файл тебе в личку или в канал.
when: После рендера или бэкапа нужно получить файл в Telegram.
steps:
1. Создай бота у @BotFather, получи токен.
2. Напиши боту `/start`, узнай свой `chat_id` через `https://api.telegram.org/bot<TOKEN>/getUpdates`.
3. `pip install requests`.
4. `requests.post(f'https://api.telegram.org/bot{T}/sendDocument', data={'chat_id':ID,'caption':'Готово'}, files={'document':open(path,'rb')})`.
5. Токен держи в переменной окружения, не в коде.
6. Лимит для ботов — 50 МБ, больше сожми.
errors:
- 400 chat not found: ты ещё не писал боту или id неверный
- 413: файл слишком большой
check:
- файл пришёл в чат с подписью

### caffeinate-не-засыпать-при-экспорте
name: caffeinate: не давать Mac уснуть на время долгой задачи
keys: caffeinate, не засыпать mac, экспорт не прерывать, предотвратить сон, caffeinate -i
desc: Mac не засыпает, пока работает команда или нужное время.
when: Длинный рендер или скачивание, а экран гаснет.
steps:
1. На время команды: `caffeinate -i ffmpeg -i in.mov out.mp4`.
2. На N секунд: `caffeinate -t 3600`.
3. Пока идёт процесс: `caffeinate -w PID`.
4. Не давать гаснуть экрану: `caffeinate -d`.
5. Остановка: Ctrl+C в терминале.
6. Ноутбук от батареи всё равно уснёт при закрытой крышке, держи его на зарядке.
errors:
- Mac уснул при закрытой крышке: нужен внешний монитор или режим без сна
- скрипт не закончился: проверь `ps aux | grep caffeinate`
check:
- в Activity Monitor есть процесс caffeinate

### выключить-mac-после-рендера
name: Выключить или усыпить Mac после окончания долгой задачи
keys: выключить после рендера, shutdown после ffmpeg, усыпить mac по окончании, osascript sleep
desc: После завершения команды Mac сам засыпает или выключается.
when: Ночной экспорт, а ждать утра не хочется.
steps:
1. После команды цепочкой: `ffmpeg -i in.mov out.mp4 && osascript -e 'tell application "System Events" to sleep'`.
2. Выключение: `osascript -e 'tell application "System Events" to shut down'`.
3. Для программы с экспортом (не терминал): `while pgrep -x "DaVinci Resolve" >/dev/null; do sleep 30; done; osascript -e 'tell application "System Events" to sleep'`.
4. Запусти это в Terminal до ухода.
errors:
- не выключается: разрешения Automation для Terminal в Privacy & Security
- выключился раньше конца: имя процесса неверное, проверь `pgrep -l`
check:
- тест на команде `sleep 5 && …`: Mac засыпает через 5 секунд

### python-список-видео-канала-youtube-api
name: Python: выгрузить список видео канала через YouTube Data API
keys: youtube data api, список видео канала, playlistItems, google api key, выгрузка видео csv
desc: CSV со всеми роликами канала: название, дата, ссылка.
when: Нужно проверить каталог своих видео или собрать таблицу.
steps:
1. В console.cloud.google.com создай проект, включи YouTube Data API v3, сделай API key (бесплатная квота).
2. Возьми id канала в YouTube Studio → Settings → Channel → Advanced.
3. Плейлист загрузок: замени `UC` на `UU` в id канала.
4. `requests.get('https://www.googleapis.com/youtube/v3/playlistItems',params={'part':'snippet','playlistId':UU,'maxResults':50,'key':KEY,'pageToken':tok})`.
5. Цикл по `nextPageToken`, пиши `snippet.title`, `publishedAt` в CSV.
6. Ключ держи в .env.
errors:
- 403 quota: превышена дневная квота, продолжи завтра
- пусто: неверный плейлист, проверь UU
check:
- число строк в CSV равно числу видео на канале

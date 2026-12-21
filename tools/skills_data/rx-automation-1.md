# область: автоматизация — рецепты

### новый-ролик-youtube-пост-в-telegram-n8n
name: n8n: новый ролик YouTube — пост в Telegram
keys: n8n youtube telegram, автопост нового видео, rss канала youtube, уведомить о новом ролике
desc: Когда выходит ролик, в Telegram-канал сам уходит пост со ссылкой.
when: Не хочешь вручную копировать ссылки в канал.
steps:
1. n8n (бесплатно, self-hosted). Новый workflow, узел RSS Feed Trigger.
2. URL: `https://www.youtube.com/feeds/videos.xml?channel_id=ID_КАНАЛА`, интервал 15 минут.
3. ID канала: Studio > Settings > Channel > Advanced settings.
4. Добавь узел Telegram > Send Message. Credential: токен от BotFather. Бот должен быть админом канала.
5. Chat ID: `@имя_канала`. Text: `Новый ролик: {{ $json.title }} {{ $json.link }}`.
6. Включи Active.
errors:
- Chat not found: бот не админ или имя канала с ошибкой.
- Постит старые ролики при первом запуске: выполни один раз вручную и проверь.
check:
- Выложи тестовое видео (Unlisted не попадает в RSS): пост приходит за 15-30 минут.

### заявка-из-формы-в-таблицу-и-уведомление
name: Заявка из формы в таблицу и в Telegram
keys: форма заявок в таблицу, google forms уведомление, webhook n8n, новая заявка telegram, заявки клиентов
desc: Заполненная форма сама добавляет строку и пишет тебе в Telegram.
when: Принимаешь заявки на дизайн или сайты.
steps:
1. n8n: узел Webhook (POST), путь `zayavka`. Скопируй Production URL.
2. Форма на сайте шлёт POST с полями name, contact, text на этот URL.
3. Узел Google Sheets > Append Row, подключи аккаунт Google, выбери таблицу и лист.
4. Сопоставь поля: `{{ $json.body.name }}` и так далее.
5. Узел Telegram > Send Message тебе в личку: `Заявка: {{ $json.body.name }}, {{ $json.body.contact }}`.
6. Включи Active, пользуйся Production URL, а не Test.
errors:
- Тестовый URL не принимает: он работает только пока нажат Listen.
- Нет строки: заголовки столбцов не совпали с полями.
check:
- Отправь тестовую форму: строка в таблице и сообщение в Telegram.

### ежедневный-отчёт-статистики-в-telegram
name: Ежедневный отчёт по каналу в Telegram
keys: ежедневный отчёт, статистика youtube каждый день, n8n schedule, подписчики утром в телеграм
desc: Каждое утро приходит сообщение с числом подписчиков и просмотров.
when: Хочешь видеть цифры без захода в Studio.
steps:
1. n8n: Schedule Trigger, каждый день в 09:00.
2. Ключ API: Google Cloud Console > YouTube Data API v3 > Credentials > API key.
3. Узел HTTP Request, GET `https://www.googleapis.com/youtube/v3/channels?part=statistics&id=ID&key=КЛЮЧ`.
4. Узел Telegram: `Подписчики: {{ $json.items[0].statistics.subscriberCount }}, просмотры: {{ $json.items[0].statistics.viewCount }}`.
5. Для вчера-к-сегодня сохраняй число в таблицу и считай разницу.
errors:
- 403: API не включён в проекте.
- Подписчики округлены: так отдаёт YouTube при больших числах.
check:
- Запусти вручную Execute workflow: сообщение пришло.

### бэкап-папки-на-внешний-диск-по-расписанию
name: Бэкап папки на внешний диск по расписанию
keys: бэкап по расписанию, rsync, launchd, копировать проекты на диск, автоматический бэкап mac
desc: Раз в день рабочая папка копируется на внешний диск.
when: Нужна простая копия проектов без Time Machine.
steps:
1. Проверка вручную: `rsync -a --delete ~/Projects/ /Volumes/Backup/Projects/`. Слэш в конце обязателен.
2. Без `--delete` копия только растёт и не стирает.
3. Файл `~/Library/LaunchAgents/com.me.backup.plist` с ключами Label, ProgramArguments (путь к скрипту) и StartCalendarInterval (Hour 22).
4. Загрузи: `launchctl load ~/Library/LaunchAgents/com.me.backup.plist`.
5. В скрипте сначала проверка `[ -d /Volumes/Backup ] || exit 1`.
errors:
- Диск не подключён: без проверки rsync создаст папку на системном диске.
- Нет доступа к папке: System Settings > Privacy & Security > Full Disk Access для shell.
check:
- Лог `rsync` в файле, свежий файл есть на диске.

### переименовать-скриншоты-по-дате
name: Переименовать скриншоты по дате
keys: переименование скриншотов, screenshot rename, automator, имена файлов с датой, снимок экрана имя
desc: Новые скриншоты получают понятные имена вида 2027-01-05_14-30.
when: Папка забита «Снимок экрана 2027…».
steps:
1. Куда падают: Cmd+Shift+5 > Options > Save to.
2. Папка Automator: Quick Action не нужна, возьми Folder Action: Automator > New > Folder Action, папка Screenshots.
3. Добавь действие Rename Finder Items > Add Date or Time > Name Text > Format `год-месяц-день_часы-минуты`.
4. Сохрани и включи действие через правый клик на папке > Services > Folder Actions Setup.
5. Другой способ: Shell `for f in ~/Desktop/Снимок*.png; do mv "$f" "${f%/*}/shot_$(date +%F_%H%M%S).png"; done`.
errors:
- Имена повторяются в пределах минуты: добавь секунды.
- Folder Action не срабатывает: не включено в Folder Actions Setup.
check:
- Сделай скриншот: в папке имя с датой.

### быстрая-голосовая-заметка-shortcuts
name: Shortcuts: быстрая заметка голосом
keys: shortcuts заметка голосом, dictate text, быстрая запись мысли, apple shortcuts диктовка
desc: Один ярлык: сказал мысль, она записана в Заметки.
when: Идеи приходят на ходу.
steps:
1. Приложение Shortcuts > New Shortcut.
2. Действие Dictate Text, язык Russian или Uzbek, если есть в списке. Stop Listening: After Pause.
3. Действие Create Note, Body: Dictated Text, папка «Идеи».
4. Для времени добавь Current Date: поставь её в начало заметки.
5. Detail (i) > Pin in Menu Bar и Add Keyboard Shortcut.
6. На iPhone ярлык через Action Button или виджет.
errors:
- Не слышит: разреши микрофон и диктовку в System Settings > Keyboard.
- Нужного языка нет: поставь язык диктовки в Keyboard > Dictation.
check:
- Запусти, скажи фразу: заметка появилась в «Идеи».

### напоминание-клиенту-об-оплате
name: Напоминание клиенту об оплате из таблицы
keys: напомнить об оплате, должник, apps script письмо, просроченная оплата, счёт не оплачен
desc: Таблица сама отправляет вежливое письмо должнику.
when: Клиенты забывают платить вовремя.
steps:
1. Лист: A Клиент, B Email, C Сумма, D Срок, E Оплачено (checkbox), F Напоминание отправлено.
2. Extensions > Apps Script. Функция идёт по строкам: если `!E && D < new Date() && !F`, шлёт `MailApp.sendEmail(email, "Напоминание об оплате", текст)`.
3. Отметь F значением «да», чтобы не писать дважды.
4. Триггер: часы-иконка > Add Trigger > Time-driven > Day timer.
5. Первый запуск требует разрешений Google.
6. Текст не злой: сумма, номер счёта, реквизиты.
errors:
- Лимит MailApp: около 100 писем в день на бесплатном аккаунте.
- Письмо в спаме: пиши с обычного адреса, не массово.
check:
- Поставь тест с твоей почтой: письмо пришло один раз.

### недельный-дайджест-из-rss
name: Дайджест новостей из RSS раз в неделю
keys: rss дайджест, подборка новостей, n8n rss read, еженедельная рассылка, источники новостей техника
desc: Раз в неделю в Telegram приходит список свежих статей из выбранных лент.
when: Хочешь собирать темы для роликов без ручного чтения.
steps:
1. n8n: Schedule Trigger, воскресенье 18:00.
2. Узел RSS Read: по одному на каждую ленту, либо один и цикл.
3. Узел Merge соединяет выходы, затем Sort по дате по убыванию.
4. Узел Limit: 10 записей.
5. Узел Code или Edit Fields склеивает текст `title + link` с переносами.
6. Telegram > Send Message личный чат.
errors:
- Лента старая или пустая: проверь URL в браузере.
- Повторы: добавь Remove Duplicates по ссылке.
check:
- Ручной запуск даёт 10 свежих ссылок.

### launchd-скрипт-по-расписанию
name: Запустить скрипт по расписанию на Mac (launchd)
keys: cron на mac, launchd, запуск скрипта каждый день, plist, автозапуск скрипта
desc: Python-скрипт стартует сам в нужное время и после перезагрузки.
when: Скрипт нужно запускать ежедневно без ручного шага.
steps:
1. Путь к Python: `which python3`, пиши полный путь.
2. Файл `~/Library/LaunchAgents/com.me.job.plist`: Label, ProgramArguments (python и скрипт), StartCalendarInterval (Hour, Minute), StandardOutPath и StandardErrorPath.
3. Загрузка: `launchctl load ~/Library/LaunchAgents/com.me.job.plist`.
4. Проверка: `launchctl list | grep com.me`.
5. Тест сразу: `launchctl start com.me.job`.
6. Изменил plist: `launchctl unload`, потом `load`.
errors:
- Не стартует: пути относительные, пиши абсолютные.
- Mac спал в это время: задача выполнится после пробуждения.
check:
- Файл лога появился и в нём вывод скрипта.

### shortcuts-сжать-фото-и-отправить
name: Shortcuts: уменьшить фото и отправить
keys: shortcuts фото, resize image, уменьшить размер фото ярлык, ярлык для картинок
desc: Ярлык берёт выделенные фото, уменьшает и копирует.
when: Часто сжимаешь фото для отправки.
steps:
1. Shortcuts > New Shortcut, в Details включи Use as Quick Action и Finder.
2. Receive: Images.
3. Действие Resize Image > Width 1600 (Height Auto).
4. Действие Convert Image > JPEG, Quality 80% (формат по задаче).
5. Действие Save File (Ask Where to Save: выключи) в папку «Готово».
6. Запуск: правый клик на фото в Finder > Quick Actions > имя ярлыка.
errors:
- Не появляется в Quick Actions: в Details не включён Finder.
- Папка не найдена: выбери папку заново.
check:
- Файл меньше исходного и в нужной папке.

### shortcuts-режим-начать-съёмку
name: Shortcuts: ярлык «начать съёмку»
keys: режим съёмки, focus не беспокоить, ярлык съёмка, shortcuts focus, подготовка к съёмке
desc: Один клик включает «Не беспокоить», открывает нужные программы и запускает таймер.
when: Каждую съёмку делаешь одни и те же шаги.
steps:
1. Shortcuts > New Shortcut «Съёмка».
2. Set Focus > Do Not Disturb > On, Until Turned Off.
3. Open App: Photo Booth или камера, OBS, Notes с планом.
4. Set Volume 0% (громкость системы).
5. Start Timer 50 minutes.
6. Парный ярлык «Конец»: Set Focus Off и Open App для папки с материалом.
7. Поставь через Menu Bar или Spotlight.
errors:
- Focus не включается: разреши Shortcuts управлять Focus.
- Приложение не найдено: выбери вручную.
check:
- Запусти: Focus включён, нужные окна открыты.

### новый-видеофайл-в-папке-запустить-ffmpeg
name: Новый видеофайл в папке — сжать через ffmpeg
keys: folder action, автообработка видео, ffmpeg по новому файлу, watch folder, конвертировать при появлении
desc: Файл, брошенный в папку «Вход», превращается в сжатый mp4 в «Готово».
when: Часто конвертируешь исходники в лёгкий формат.
steps:
1. Нужен ffmpeg: `brew install ffmpeg`.
2. Automator > New > Folder Action, папка Вход.
3. Действие Run Shell Script, Pass input: as arguments.
4. Скрипт: `for f in "$@"; do /opt/homebrew/bin/ffmpeg -i "$f" -c:v libx264 -crf 23 -c:a aac "$HOME/Готово/$(basename "${f%.*}").mp4"; done`.
5. Подключи Folder Action через Services > Folder Actions Setup.
6. Исходник не удаляется.
errors:
- ffmpeg не найден: пиши полный путь `/opt/homebrew/bin/ffmpeg`.
- Запустилось на недокопированном файле: подожди перед запуском `sleep 10`.
check:
- Положи тестовый файл: mp4 в «Готово».

### make-письмо-с-вложением-в-google-drive
name: Make: вложение из письма в Google Drive
keys: make сценарий, gmail вложение в drive, автосохранение вложений, make.com, платный тариф
desc: Файлы из писем с нужным ярлыком сами кладутся в папку на Drive.
when: Клиенты шлют исходники почтой.
steps:
1. Make.com (есть бесплатный тариф с лимитом операций, платные дороже).
2. Новый сценарий: Gmail > Watch emails, фильтр Label «Клиенты».
3. Модуль Iterator по Attachments.
4. Модуль Google Drive > Upload a File: имя `{{attachment.fileName}}`, данные `{{attachment.data}}`.
5. Расписание: Every 15 minutes (на бесплатном тарифе интервал больше).
6. Run once, затем On.
errors:
- Нет Attachments: письмо без вложений, добавь фильтр.
- Операции кончились: каждая вложенная вещь это операции, считай заранее.
check:
- Отправь себе письмо с файлом: он в папке Drive.

### zapier-заявка-из-формы-в-telegram
name: Zapier: заявка из формы в Telegram
keys: zapier telegram, google forms уведомление, zap, бесплатный тариф zapier, платные шаги
desc: Новая запись в Google Forms приходит сообщением в Telegram.
when: Нужно быстро без своего сервера.
steps:
1. Zapier: бесплатный тариф даёт мало задач в месяц и простые Zap, многошаговые и частые проверки платные.
2. Create Zap > Trigger: Google Forms > New Response in Spreadsheet.
3. Action: Telegram Bot > Send Message, токен от BotFather.
4. Chat ID: свой, узнаешь у бота `@userinfobot`.
5. Text собери из полей формы.
6. Test, затем Publish.
7. Бесплатно и без лимитов: n8n на своём сервере.
errors:
- Задержка до 15 минут: на бесплатном тарифе так.
- Бот не пишет: ты не нажал Start у бота.
check:
- Заполни форму: сообщение пришло.

### n8n-уведомление-об-ошибке-сценария
name: n8n: ошибка сценария — сообщение в Telegram
keys: n8n error trigger, уведомление об ошибке, сценарий упал, мониторинг workflow
desc: Если любой сценарий упал, ты сразу получаешь сообщение.
when: Не хочешь замечать поломки через неделю.
steps:
1. Новый workflow «Ошибки», узел Error Trigger.
2. Узел Telegram > Send Message в личку.
3. Текст: `Упал: {{ $json.workflow.name }}. Ошибка: {{ $json.execution.error.message }}`.
4. Сохрани и включи.
5. В каждом рабочем сценарии: Settings > Error Workflow > выбери «Ошибки».
6. Проверка: сломай URL в узле HTTP и запусти.
errors:
- Сообщений нет: не выбран Error Workflow в настройках сценария.
- Нет execution.error: открой структуру данных в Error Trigger.
check:
- Тестовая ошибка пришла в Telegram.

### проверка-доступности-сайта-каждые-5-минут
name: Проверка, что сайт открывается
keys: мониторинг сайта, uptime, n8n http request, сайт упал, проверить доступность
desc: Сценарий пишет в Telegram, если сайт перестал отвечать.
when: Сделал сайт клиенту и хочешь знать о падении.
steps:
1. n8n: Schedule Trigger каждые 5 минут.
2. HTTP Request GET на адрес сайта. В Options включи Never Error и Response: Include Status Code.
3. Узел IF: `{{ $json.statusCode }}` не равно 200.
4. Ветка true: Telegram `Сайт не отвечает: адрес`.
5. Чтобы не спамить: сохраняй статус в Static Data или проверяй раз в 15 минут.
6. Бесплатный сервис: UptimeRobot (бесплатный тариф, интервал 5 минут).
errors:
- Ложные тревоги: сеть сервера, добавь повторную проверку.
- Сообщения каждые 5 минут: добавь пометку «уже сообщал».
check:
- Поставь неверный адрес: приходит сообщение.

### уведомление-macos-из-скрипта
name: Уведомление macOS из скрипта
keys: osascript уведомление, notification mac, сообщить что закончилось, terminal-notifier, звук по окончании
desc: Длинная задача заканчивается сообщением в центре уведомлений.
when: Рендер или скрипт идёт долго, и ты уходишь заниматься другим.
steps:
1. Команда: `osascript -e 'display notification "Готово" with title "Скрипт" sound name "Glass"'`.
2. К любой команде: `долгая_команда; osascript -e 'display notification "Готово"'`.
3. Из Python: `os.system("""osascript -e 'display notification "Готово"'""")`.
4. Озвучка: `say "Готово"`.
5. Разреши уведомления: System Settings > Notifications > Script Editor.
errors:
- Тишина: Notifications не разрешены или Focus включён.
- Кавычки ломают команду: внутри экранируй `\"`.
check:
- Команда сразу показывает баннер.

### горячая-клавиша-для-ярлыка-shortcuts
name: Горячая клавиша для ярлыка Shortcuts
keys: запуск ярлыка клавишей, shortcuts keyboard shortcut, quick action mac, меню бар ярлык
desc: Ярлык запускается сочетанием клавиш или из меню.
when: Ярлыком пользуешься каждый день.
steps:
1. Открой ярлык в Shortcuts, кнопка Details (i) справа.
2. Add Keyboard Shortcut, нажми сочетание, например Ctrl+Option+N.
3. Pin in Menu Bar: ярлык в верхнем меню.
4. Для файлов: включи Use as Quick Action > Finder.
5. Голосом: «Hey Siri, имя ярлыка» (имя должно быть коротким).
6. Spotlight: набери имя ярлыка.
errors:
- Сочетание занято системой: выбери с Ctrl+Option.
- Без доступа: System Settings > Privacy & Security > Accessibility.
check:
- Нажми сочетание: ярлык запускается.

### автоочистка-старых-скриншотов-и-загрузок
name: Автоочистка старых файлов в папке
keys: удалить старые файлы, find mtime, очистка загрузок, автоудаление, старые скриншоты
desc: Файлы старше 30 дней уходят из папки по расписанию.
when: Папка Screenshots или Downloads растёт сама.
steps:
1. Сначала только покажи: `find ~/Desktop/Screenshots -type f -mtime +30 -print`.
2. Проверь список глазами.
3. Безопаснее удалять в корзину: `find ... -mtime +30 -exec mv {} ~/.Trash/ \;`.
4. Окончательно: заменить `-print` на `-delete` только после проверки.
5. По расписанию через launchd (см. рецепт «Запустить скрипт по расписанию»).
6. Не трогай всю папку Downloads: исключи нужные.
errors:
- Удалились нужные файлы: тестировать только с `-print`.
- Не хватает прав: Full Disk Access для терминала.
check:
- В списке нет свежих файлов.

### календарь-съёмок-из-контент-плана
name: События в Календаре из контент-плана
keys: apps script calendar, события из таблицы, календарь съёмок, дата выхода в календарь
desc: Даты выхода роликов из таблицы появляются в Google Календаре.
when: Хочешь видеть план рядом с делами.
steps:
1. Таблица: A Тема, B Дата, C Создано (пусто).
2. Extensions > Apps Script.
3. Цикл по строкам: если C пусто, `CalendarApp.getDefaultCalendar().createAllDayEvent("Выход: "+тема, дата)`.
4. После создания пиши в C «да».
5. Run, разреши доступ к календарю.
6. Триггер: Add Trigger > Time-driven > Day timer.
errors:
- Дубли: не записывал отметку в C.
- Дата как текст: приведи через `new Date(...)`.
check:
- В календаре видны все события, после второго запуска дублей нет.

### python-скрипт-из-shortcuts-одним-кликом
name: Shortcuts: запустить Python-скрипт одним кликом
keys: shortcuts run shell script, запуск python из ярлыка, ярлык на скрипт, кнопка для скрипта
desc: Ярлык запускает твой скрипт и показывает результат.
when: Скрипты в терминале надоело вызывать вручную.
steps:
1. Shortcuts > New Shortcut.
2. Действие Run Shell Script, Shell: zsh.
3. Команда с полным путём: `cd /Users/имя/проект && /Users/имя/проект/venv/bin/python script.py`.
4. Результат Shell Script: действие Show Result или Show Notification.
5. Добавь ярлык в меню или на клавишу.
6. Аргументы: Pass Input > to stdin, читай в Python через `sys.stdin.read()`.
errors:
- Скрипт не находит модули: используй Python из venv.
- Нет доступа к диску: Privacy & Security > Full Disk Access.
check:
- Ярлык показывает вывод скрипта.

### дубли-заявок-проверка-перед-записью
name: n8n: не записывать одну заявку дважды
keys: дубли заявок, n8n remove duplicates, проверка перед записью, повторная отправка формы
desc: Повторная отправка той же заявки не создаёт второй строки.
when: Клиенты жмут «Отправить» несколько раз.
steps:
1. После узла Webhook добавь Google Sheets > Get Row(s) по контакту клиента.
2. Узел IF: найдено ли что-то.
3. Ветка «нет»: Append Row и уведомление.
4. Ветка «да»: ничего или сообщение «Повтор».
5. Проще: узел Remove Duplicates, режим Remove Items Processed in Previous Executions, поле contact.
6. Ключ бери из контакта в нижнем регистре.
errors:
- Разные написания: приведи контакт к одному виду.
- Остаётся старое: очисти историю Remove Duplicates, если нужен тест.
check:
- Два одинаковых теста дают одну строку.

# область: Mac

### homebrew-установка-на-apple-silicon
name: Homebrew: установить на Mac с Apple Silicon и поправить PATH
keys: установить homebrew, brew command not found, /opt/homebrew, brew path, brew на m1 m2 m3
desc: Команда brew работает в новом окне Терминала.
when: Нужен brew на новом Mac.
steps:
1. Поставь Xcode Command Line Tools: `xcode-select --install`.
2. Скрипт установки возьми с brew.sh (одна строка на главной).
3. После установки brew покажет команды Next steps.
4. Выполни: `echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile`.
5. Примени: `eval "$(/opt/homebrew/bin/brew shellenv)"`.
6. Проверка: `brew --version`.
errors:
- brew: command not found: не выполнен шаг 4–5, открой новое окно Терминала
- ждёт пароль, ничего не видно: пароль при вводе не показывается, это нормально
check:
- `which brew` даёт `/opt/homebrew/bin/brew`

### homebrew-обновить-и-почистить
name: Homebrew: обновить программы и убрать старые версии
keys: brew upgrade, brew cleanup, обновить все программы brew, brew outdated, старые версии brew
desc: Все пакеты свежие, лишнее удалено, место освобождено.
when: Раз в месяц или перед важной работой.
steps:
1. `brew update` — обновить список.
2. `brew outdated` — посмотреть, что устарело.
3. `brew upgrade` — обновить пакеты и программы.
4. `brew upgrade --cask` обновит GUI-программы, если они не сами себя обновляют.
5. `brew cleanup` — удалить старые версии.
6. `brew doctor` — проверить предупреждения.
errors:
- программа с авто-обновлением пропущена: добавь `--greedy` осознанно
- сломалась после апгрейда: `brew pin имя` перед следующим upgrade
check:
- `brew outdated` печатает пустой список

### homebrew-фоновая-служба
name: Homebrew: запустить службу (brew services) в фоне
keys: brew services, фоновая служба mac, запустить postgres redis ollama, автозапуск службы brew
desc: Служба стартует сама при входе.
when: Нужна база, Ollama или другой сервер.
steps:
1. Установи пакет: `brew install redis`.
2. Список служб: `brew services list`.
3. Запуск и автозапуск: `brew services start redis`.
4. Перезапуск: `brew services restart redis`.
5. Остановка: `brew services stop redis`.
6. Логи ищи в `$(brew --prefix)/var/log`.
errors:
- статус error: смотри лог пакета в папке var/log
- порт занят: `lsof -i :6379`, закрой лишний процесс
check:
- `brew services list` показывает started

### rosetta-2-запуск-intel-программ
name: Rosetta 2: установить и запустить Intel-программу на Apple Silicon
keys: rosetta 2, intel программа на m1, softwareupdate rosetta, запустить под rosetta, x86_64 mac
desc: Старая Intel-программа открывается на Mac с чипом M.
when: Программа пишет, что нужна Rosetta.
steps:
1. Терминал: `softwareupdate --install-rosetta --agree-to-license`.
2. Найди программу в Finder → Get Info (Cmd+I).
3. Включи Open using Rosetta, если пункт есть (только у Intel-версий).
4. Для команды терминала: `arch -x86_64 имя`.
5. Проверка архитектуры: `file /путь/к/бинарнику`.
6. Ищи нативную версию Apple Silicon — она быстрее.
errors:
- пункта Rosetta нет: приложение уже универсальное
- Bad CPU type: Rosetta не установлена, повтори шаг 1
check:
- программа запускается, в Activity Monitor колонка Kind = Intel

### терминал-в-папке-из-finder
name: Terminal: открыть в нужной папке из Finder
keys: терминал в папке, new terminal at folder, открыть терминал здесь, путь перетащить в терминал, cd папка
desc: Терминал сразу в нужной папке без ручного cd.
when: Команду надо выполнить в папке проекта.
steps:
1. System Settings → Keyboard → Keyboard Shortcuts → Services.
2. В группе Files and Folders включи New Terminal at Folder.
3. В Finder правый клик по папке → Services → New Terminal at Folder.
4. Альтернатива: напиши `cd ` и перетащи папку в окно Терминала.
5. Папка из терминала в Finder: `open .`.
6. Файл на экран: `open -R файл`.
errors:
- в Services нет пункта: включи его в настройках, шаг 2
- пробелы в пути: при перетаскивании Терминал сам ставит `\`
check:
- команда `pwd` показывает нужную папку

### показать-скрытые-файлы-finder
name: Finder: показать скрытые файлы и вернуть обратно
keys: скрытые файлы mac, cmd shift точка, dotfiles finder, показать .git, скрытые папки
desc: Видны файлы с точкой и системные папки.
when: Нужно найти .env, .zshrc или Library.
steps:
1. Открой окно Finder.
2. Нажми Cmd+Shift+. (точка).
3. Скрытые файлы показаны бледными.
4. Снова Cmd+Shift+. — спрятать.
5. Папка Library: Option+меню Go → Library.
6. Для тяжёлой работы в терминале: `ls -a`.
errors:
- не работает: окно Finder должно быть активным
- удалил нужное: возьми из Time Machine или корзины
check:
- рядом с обычными файлами видны .файлы

### finder-размеры-всех-папок
name: Finder: показать размер папок и найти тяжёлое
keys: размер папки finder, calculate all sizes, cmd j, что занимает место, сортировка по размеру
desc: В списке рядом с папками видны их размеры.
when: Диск забит и нужно понять чем.
steps:
1. Открой папку и режим списка (Cmd+2).
2. Cmd+J — View Options.
3. Включи Calculate all sizes.
4. Колонка Size → клик для сортировки.
5. Для текущей папки Cmd+I покажет размер.
6. Кнопка Use as Defaults — для всех окон.
errors:
- считает долго: на большой папке или внешнем диске подожди
- колонки Size нет: правый клик по заголовку и поставь галочку
check:
- в списке есть размер у каждой папки

### удалить-мимо-корзины-в-finder
name: Finder: удалить файл сразу без корзины
keys: удалить мимо корзины, cmd option delete, immediately delete, очистить корзину быстро, корзина mac
desc: Файл удалён сразу, корзина не заполняется.
when: Тяжёлый файл с внешнего SSD нужно убрать немедленно.
steps:
1. Выдели файл.
2. Option+Cmd+Delete.
3. Подтверди Delete Immediately.
4. Из корзины: Finder → Empty Trash (Cmd+Shift+Delete).
5. Принудительно очистить: Option + Empty Trash.
6. Авточистка: Finder Settings → Advanced → Remove items from Trash after 30 days.
errors:
- обратно файл не вернуть: проверь выделение заранее
- на внешнем диске есть корзина .Trashes: очистка Finder её тоже опустошает
check:
- файла нет ни в папке, ни в Trash

### стереть-внешний-ssd-apfs
name: Disk Utility: стереть внешний SSD в APFS или exFAT
keys: форматировать ssd mac, disk utility erase, apfs exfat, стереть внешний диск, gpt схема
desc: Чистый внешний SSD нужного формата.
when: Новый SSD или смена формата для проектов.
steps:
1. Подключи SSD, открой Disk Utility.
2. View → Show All Devices.
3. Выбери сам диск (верхний уровень), не том.
4. Нажми Erase.
5. Scheme: GUID Partition Map. Format: APFS (только Mac) или ExFAT (Mac и Windows).
6. Дай имя и нажми Erase.
errors:
- Erase серый: выбран том, выбери устройство сверху
- ошибка при стирании: отключи, проверь кабель и порт, повтори
check:
- диск виден в Finder с новым именем и форматом

### проверить-скорость-ssd-blackmagic
name: Проверка скорости внешнего SSD (Blackmagic Disk Speed Test)
keys: скорость ssd, disk speed test, blackmagic, тест записи диска, 4к видео на ssd
desc: Цифры чтения и записи в МБ/с и вердикт для видео.
when: Хочешь знать, тянет ли диск запись 4K.
steps:
1. Поставь Blackmagic Disk Speed Test из App Store (бесплатно).
2. Нажми Settings (шестерёнка) и выбери нужный диск.
3. Размер теста 1–5 GB.
4. Нажми Start.
5. Смотри Write и Read, МБ/с.
6. Для сравнения: терминал `diskutil info /Volumes/ИМЯ`.
errors:
- скорость низкая: проверь кабель USB-C 10 Гбит/с и порт
- падает на длинной записи: перегрев или кэш, дай остыть
check:
- записано значение Write в МБ/с, понятно хватает ли для 4K

### внешний-диск-first-aid
name: Disk Utility: First Aid, когда внешний диск не открывается
keys: first aid, диск не монтируется, внешний диск не виден, диск только для чтения, ремонт диска
desc: Ошибки тома исправлены, диск снова открывается.
when: Диск виден, но не открывается или глючит.
steps:
1. Открой Disk Utility, View → Show All Devices.
2. Выбери нужный том (если он серый — сначала Mount).
3. Нажми First Aid → Run.
4. Если ошибки — повтори для контейнера и самого диска.
5. Терминал: `diskutil list` — найди идентификатор.
6. Данные сначала скопируй, если диск открылся.
errors:
- First Aid failed: срочно копируй данные, диск на стирание
- диск не виден вообще: другой кабель, порт, другой Mac
check:
- First Aid завершился без ошибок, диск открывается

### отключить-spotlight-на-ssd
name: Выключить индексацию Spotlight для внешнего SSD
keys: mdutil, spotlight индексация, отключить индексацию диска, mds нагружает, ssd тормозит
desc: Spotlight не индексирует проектный SSD.
when: mds/mdworker грузит диск при монтаже.
steps:
1. Узнай имя тома: `ls /Volumes`.
2. Выключи: `sudo mdutil -i off /Volumes/ИМЯ`.
3. Проверь: `mdutil -s /Volumes/ИМЯ`.
4. Если мешает старый индекс: `sudo mdutil -E /Volumes/ИМЯ`.
5. Или System Settings → Siri & Spotlight → Spotlight Privacy → добавь диск.
6. Включить обратно: `sudo mdutil -i on /Volumes/ИМЯ`.
errors:
- пароль не виден: это нормально, вводи и Enter
- Error: unknown: диск не APFS/HFS+, проверь формат
check:
- mdutil пишет Indexing disabled

### time-machine-восстановить-файл
name: Time Machine: вернуть удалённый или старый файл
keys: восстановить файл time machine, вернуть версию файла, enter time machine, старая версия документа
desc: Файл или папка из резервной копии на месте.
when: Удалил или испортил файл.
steps:
1. Открой папку, где лежал файл.
2. Меню Time Machine в строке меню → Browse Time Machine Backups.
3. Стрелками справа листай по датам.
4. Выбери файл, Space — просмотр.
5. Нажми Restore.
6. Для версии в приложении: File → Revert To → Browse All Versions.
errors:
- нет значка: System Settings → Control Center → Time Machine → Show in Menu Bar
- копия на отключённом диске: подключи диск
check:
- файл вернулся в папку и открывается

### time-machine-локальные-снимки
name: Time Machine: удалить локальные снимки и освободить место
keys: локальные снимки, tmutil, local snapshots, место на диске time machine, snapshots purge
desc: Диск освобождён от лишних снимков.
when: Места мало, а Time Machine «ест» Mac.
steps:
1. Список: `tmutil listlocalsnapshots /`.
2. Удалить один: `sudo tmutil deletelocalsnapshots 2026-12-20-101530`.
3. Дата — из списка шага 1.
4. Повторить для лишних.
5. Проверь место: Apple menu → About This Mac → Storage.
6. Система сама освобождает место при нехватке, спешить не нужно.
errors:
- неверная дата: копируй точно из списка, без текста com.apple
- снимки вернулись: Time Machine делает их по расписанию
check:
- `tmutil listlocalsnapshots /` пуст или короче

### spotlight-калькулятор-и-конвертер
name: Spotlight: считать и переводить единицы без приложений
keys: spotlight калькулятор, конвертер валют, cmd пробел, перевод единиц, посчитать в spotlight
desc: Ответ прямо в строке Spotlight.
when: Нужно быстро посчитать или перевести.
steps:
1. Cmd+Space.
2. Пример: `1299*12,5` (запятая зависит от региона).
3. Единицы: `6.7 in to cm`, `128 gb in mb`.
4. Валюта: `100 usd in eur` (курс из интернета).
5. Enter копирует результат.
6. Включи Calculator в Spotlight Search Results (System Settings), если нет ответа.
errors:
- нет ответа: пиши числа через точку и пробел перед единицей
- курс неточный: сверься с банком
check:
- результат виден под строкой поиска

### spotlight-исключить-папки
name: Spotlight: исключить папки с проектами из поиска
keys: исключить из spotlight, spotlight privacy, не искать в папке, убрать рендеры из поиска, поиск засорён
desc: В результатах нет кэшей и проектных папок.
when: Spotlight выдаёт мусор из тысяч файлов.
steps:
1. System Settings → Spotlight.
2. Search Privacy.
3. Нажми +, добавь папки (кэши, рендеры, node_modules).
4. Done.
5. Проверка: Cmd+Space, найди имя файла из папки.
6. Убрать исключение — минус внизу списка.
errors:
- файлы всё равно находятся: подожди, пока индекс обновится
- нужные файлы пропали из поиска: убери папку из списка
check:
- файлы из исключённой папки не ищутся

### caps-lock-в-escape-или-раскладка
name: Mac: переназначить Caps Lock на Escape или Control
keys: caps lock escape, переназначить клавишу mac, modifier keys, caps lock как control, клавиша esc
desc: Caps Lock работает как Esc или Control.
when: Удобство в терминале и редакторе.
steps:
1. System Settings → Keyboard.
2. Keyboard Shortcuts → Modifier Keys.
3. Выбери клавиатуру сверху.
4. У Caps Lock поставь Escape или Control.
5. Done.
6. Для других клавиатур — отдельный выбор.
errors:
- не меняется на внешней клавиатуре: выбери её в списке сверху
- язык не переключается: смену раскладки задай в Keyboard Shortcuts → Input Sources
check:
- при нажатии на Caps Lock срабатывает выбранная клавиша

### окна-на-половины-клавишами
name: macOS: расставить окна по половинам клавишами
keys: окна клавишами, window tiling, fn control стрелка, окно на левую половину, быстрые окна
desc: Окно на половину экрана без мыши.
when: Работаешь с двумя окнами и мышь не нужна.
steps:
1. Включи System Settings → Desktop & Dock → Windows → Tiling.
2. Выбери окно.
3. Fn+Control+стрелка влево или вправо — половина экрана.
4. Fn+Control+стрелка вверх — на весь экран.
5. Fn+Control+Return — вернуть размер.
6. Меню Window → Move & Resize показывает варианты.
errors:
- не работает: нужна свежая macOS (Sequoia и новее)
- конфликт клавиш: измени в Keyboard Shortcuts → App Shortcuts
check:
- окно встало ровно на половину экрана

### удалить-приложение-полностью-mac
name: Mac: полностью удалить программу и её файлы
keys: удалить программу mac, остатки приложения, library application support, деинсталлировать, удалить кэш приложения
desc: Приложение и его настройки удалены.
when: Нужно убрать программу без остатков.
steps:
1. Закрой программу, Applications → в Корзину.
2. Если Homebrew: `brew uninstall --cask имя --zap`.
3. Проверь в Finder: меню Go с Option → Library.
4. Папки: Application Support, Caches, Preferences, Containers.
5. Ищи по имени программы и удаляй только свои.
6. Очисти корзину.
errors:
- не удаляется: программа запущена, закрой в Activity Monitor
- удалил общий файл: всё сразу не чисти, смотри точное совпадение имени
check:
- в Library нет файлов с именем программы

### touch-id-для-sudo
name: Terminal: подтверждать sudo отпечатком Touch ID
keys: touch id sudo, pam_tid, sudo без пароля, отпечаток терминал, sudo_local
desc: Вместо пароля в sudo — палец.
when: Часто вводишь sudo.
steps:
1. `sudo cp /etc/pam.d/sudo_local.template /etc/pam.d/sudo_local`.
2. `sudo nano /etc/pam.d/sudo_local`.
3. Убери `#` перед `auth sufficient pam_tid.so`.
4. Ctrl+O, Enter, Ctrl+X.
5. Новое окно: `sudo ls`.
6. Для tmux нужен `pam-reattach` (brew), иначе пароль.
errors:
- нет шаблона: на старой macOS правят `/etc/pam.d/sudo`, аккуратнее
- в SSH не работает: Touch ID только на самом Mac
check:
- sudo показывает запрос отпечатка

### эмодзи-и-символы-с-клавиатуры
name: Mac: вставить эмодзи и символы в любом приложении
keys: эмодзи на mac, ctrl cmd пробел, emoji viewer, спецсимволы, fn эмодзи
desc: Окно эмодзи и символов вызывается клавишами.
when: Нужен символ в тексте поста, названии, титре.
steps:
1. Control+Command+Space.
2. Или клавиша Fn/globe (включи в Keyboard → Press globe key to).
3. Печатай в поиске: «сердце», «стрелка».
4. Enter или клик — вставить.
5. Символы валют и математики: Edit → Emoji & Symbols.
6. Избранное закрепляется само после использования.
errors:
- окно не открывается: Keyboard → Keyboard Shortcuts → Function Keys / Input Sources
- в некоторых полях не вставляется: вставь в Заметки и скопируй
check:
- символ появился в поле

### узнать-чип-и-версию-macos
name: Mac: узнать модель, чип, память и версию macOS
keys: какой у меня mac, версия macos, чип m1 m2 m3 m4, sw_vers, about this mac
desc: Данные Mac, чтобы выбрать нужную версию программы.
when: Нужно скачать совместимую версию или спросить в поддержке.
steps:
1. Apple menu → About This Mac.
2. Там чип, память, серийный номер.
3. Для подробностей: Apple menu → About This Mac → More Info.
4. В терминале: `sw_vers` — версия macOS.
5. `uname -m` — `arm64` значит Apple Silicon.
6. `system_profiler SPHardwareDataType` — полный профиль.
errors:
- серийный номер не копируется: нажми и держи Option над строкой
- путаешь версию и сборку: смотри Version, а не Build
check:
- известны чип, память и версия macOS

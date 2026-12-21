# область: утилиты

### git-отменить-изменения
name: git: отменить изменения (restore, reset, revert)
keys: git отменить, git restore, git reset, git revert, откатить коммит, вернуть файл
desc: Нужный откат сделан безопасной командой под ситуацию.
when: Испортил файл, не тот коммит или нужно вернуть прежнее состояние.
steps:
1. Файл не в индексе, вернуть как в коммите: `git restore файл`.
2. Убрать из индекса, оставив правки: `git restore --staged файл`.
3. Отменить последний локальный коммит, правки оставить: `git reset --soft HEAD~1`.
4. Отменить коммит, который уже в `push`: `git revert <хэш>` — новый коммит-отмена.
5. Вернуть удалённое по ошибке: `git reflog`, найди хэш, затем `git switch -c rescue <хэш>`.
6. Перед опасным — копия: `git stash` или ветка `git branch backup`.
errors:
- `git reset --hard`: стирает правки без возврата.
- `reset` опубликованных коммитов и `push --force` в общей ветке.
check:
- `git status` и `git log --oneline -5` показывают ожидаемое состояние.

### git-stash-отложить-работу
name: git: stash — отложить работу
keys: git stash, отложить изменения, переключить ветку, stash pop, спрятать правки
desc: Незаконченная работа спрятана, чтобы переключиться, и возвращена обратно.
when: Нужно срочно сменить ветку, а коммитить рано.
steps:
1. Спрятать: `git stash push -u -m "правка меню"` (`-u` берёт и новые файлы).
2. Список: `git stash list`.
3. Переключись: `git switch main`, сделай своё.
4. Вернуть и удалить из стека: `git stash pop`; оставить в стеке: `git stash apply stash@{0}`.
5. Посмотреть: `git stash show -p stash@{0}`.
6. Удалить: `git stash drop stash@{0}`.
errors:
- Забытые stash месяцами: правки теряются.
- `pop` с конфликтом: stash остаётся, реши конфликт и дропни вручную.
check:
- После `pop` файлы вернулись, `git stash list` не содержит лишнего.

### git-история-blame-bisect
name: git: история, поиск (log, blame, bisect)
keys: git log, git blame, git bisect, поиск коммита, кто изменил, история файла
desc: Найден коммит, который сломал или изменил нужную строку.
when: Вдруг перестало работать или нужно понять, откуда строка.
steps:
1. Коротко: `git log --oneline --graph -20`.
2. История файла: `git log -p -- путь/файл`.
3. По тексту в коде: `git log -S"слово" --oneline`.
4. Кто и когда: `git blame -L 40,60 файл`.
5. Поиск сломавшего коммита: `git bisect start`, `git bisect bad` (текущий), `git bisect good <старый хэш>`; на каждом шаге проверь и введи `good` или `bad`.
6. Конец: `git bisect reset`.
7. Автопоиск: `git bisect run pytest -q`.
errors:
- Забыть `bisect reset`: остаёшься на чужом коммите.
- `blame` показывает форматирование, а не суть: добавь `-w`.
check:
- Ты назвал хэш и причину, и он совпадает с поведением.

### homebrew-установка-и-обновление
name: Homebrew: установка и обновление
keys: brew, homebrew, brew install, brew upgrade, установить программу, cask
desc: Программы и утилиты ставятся и обновляются одной командой.
when: Нужен ffmpeg, git, python или любое приложение.
steps:
1. Установка Homebrew — одна команда с сайта brew.sh (проверь адрес сам).
2. Поиск: `brew search ffmpeg`; информация: `brew info ffmpeg`.
3. Утилита: `brew install ffmpeg`; приложение: `brew install --cask obsidian`.
4. Обновить список и всё: `brew update && brew upgrade`.
5. Список установленного: `brew list`; удалить: `brew uninstall ffmpeg`.
6. Мусор: `brew cleanup`; проверка: `brew doctor`.
7. Службы: `brew services start redis`.
errors:
- `sudo brew`: так нельзя.
- Apple Silicon: PATH не настроен — добавь `eval "$(/opt/homebrew/bin/brew shellenv)"` в `~/.zprofile`.
check:
- `brew doctor` пишет `Your system is ready to brew`.

### zsh-алиасы-и-zshrc
name: zsh: алиасы и .zshrc
keys: zsh, alias, .zshrc, алиас, ярлык команды, PATH, source
desc: Длинные команды сокращены до коротких, настройки сохранены.
when: Часто набираешь одну и ту же команду.
steps:
1. Открой: `open -e ~/.zshrc`.
2. Алиас: `alias gs='git status'`, `alias ll='ls -lah'`.
3. Проект: `alias altron='cd <папка Альтрона> && source venv/bin/activate'`.
4. Путь: `export PATH="$HOME/bin:$PATH"`.
5. Функция для аргументов: `mkcd() { mkdir -p "$1" && cd "$1"; }`.
6. Применить без перезапуска: `source ~/.zshrc`.
7. Список алиасов: `alias`.
errors:
- Секреты (ключи API) прямо в `.zshrc`: попадёт в бэкапы и git.
- Пробелы вокруг `=` в алиасе: не работает.
check:
- Новый алиас срабатывает в новой вкладке терминала.

### поиск-файлов-и-текста
name: Поиск файлов и текста (find, mdfind, fd, rg)
keys: find, mdfind, fd, ripgrep, rg, grep, поиск файлов, поиск по тексту, spotlight
desc: Нужный файл или строка в коде найдены за секунды.
when: Не помнишь, где лежит файл или где в коде используется слово.
steps:
1. Spotlight из терминала: `mdfind -name "отчёт"`; в папке: `mdfind -onlyin ~/Documents "слово"`.
2. `find . -name "*.mp4" -size +500M`; старше 30 дней: `-mtime +30`.
3. Быстрее и проще: `brew install fd ripgrep`; `fd "\.mov$"`.
4. Текст в файлах: `rg -n "слово"`; без регистра `-i`; только Python: `-t py`.
5. Контекст: `rg -C 3 "слово"`; только имена: `rg -l "слово"`.
6. Классический `grep -rn "слово" .` — медленнее.
7. Исключения: `rg "слово" --glob '!venv'`.
errors:
- Поиск по `/` без цели: долго и с ошибками доступа.
- `rg` не видит игнорируемое: добавь `--no-ignore`.
check:
- Найденный путь открывается и содержит искомое.

### rsync-копии-и-синхронизация
name: rsync: копии и синхронизация
keys: rsync, бэкап, синхронизация папок, копировать на диск, зеркало, архив
desc: Папка скопирована или синхронизирована, передаётся только изменённое.
when: Нужен бэкап проекта или материалов на внешний диск или сервер.
steps:
1. Копия: `rsync -avh --progress ~/Projects/ /Volumes/Backup/Projects/`.
2. Слэш в конце источника важен: с ним копируется содержимое, без него — сама папка.
3. Сперва проверка: добавь `-n` (dry-run).
4. Зеркало с удалением лишнего: `--delete` — только после dry-run.
5. Исключения: `--exclude 'venv' --exclude '.git' --exclude '*.tmp'`.
6. На сервер: `rsync -avz -e ssh ./site/ user@host:/var/www/site/`.
7. Продолжить после обрыва: `--partial`.
errors:
- `--delete` с перепутанными папками: стираешь источник.
- Забыл слэш: вложенная папка внутри папки.
check:
- Повторный запуск не передаёт ничего нового.

### архивы-zip-tar-ditto
name: Сжатие и архивы (zip, tar, ditto)
keys: zip, unzip, tar, архив, ditto, распаковать, tar.gz, сжать папку
desc: Папка упакована и распакована нужным способом.
when: Нужно отправить папку одним файлом или распаковать архив.
steps:
1. Zip: `zip -r archive.zip folder -x "*.DS_Store"`; распаковать: `unzip archive.zip -d out`.
2. Список без распаковки: `unzip -l archive.zip`.
3. tar.gz: `tar -czf archive.tar.gz folder`; распаковать: `tar -xzf archive.tar.gz -C out`.
4. Для Mac с метаданными и ресурсами: `ditto -c -k --sequesterRsrc --keepParent folder archive.zip`; распаковка `ditto -x -k archive.zip out`.
5. С паролем (слабая защита): `zip -er secure.zip folder`.
6. `.7z`: `brew install p7zip` и `7z a archive.7z folder`.
errors:
- Видео и mp4 внутри zip почти не сжимаются.
- Порядок в `tar`: флаг `-f` последним перед именем.
check:
- `unzip -t archive.zip` или распаковка в тестовую папку проходит без ошибок.

### пакетная-конвертация-картинок-imagemagick-sips
name: Пакетная конвертация картинок (ImageMagick, sips)
keys: ImageMagick, magick, sips, конвертировать картинки, ресайз, webp, jpg, пакетно
desc: Много картинок за один раз уменьшены или переведены в нужный формат.
when: Нужно подготовить десятки изображений для сайта или обложек.
steps:
1. Встроенное в Mac: `sips -Z 1920 *.jpg` (длинная сторона 1920, перезапишет файлы).
2. Формат: `sips -s format jpeg in.heic --out out.jpg`; качество: `-s formatOptions 85`.
3. ImageMagick: `brew install imagemagick`.
4. Один файл: `magick in.png -resize 1280x720^ -gravity center -extent 1280x720 -quality 85 out.jpg`.
5. Пакетно в новую папку: `mkdir out && magick mogrify -path out -format webp -resize 1600x -quality 80 *.png`.
6. Размер файла: `-strip` убирает метаданные.
errors:
- `sips` и `mogrify` без `-path`/`--out` затирают оригиналы: работай с копией.
- Увеличение маленькой картинки: мыло.
check:
- Размеры и вес уменьшились, картинки открываются.

### exiftool-метаданные
name: exiftool: метаданные файлов
keys: exiftool, EXIF, метаданные, геотег, дата съёмки, удалить метаданные
desc: Метаданные файла прочитаны, исправлены или удалены.
when: Нужно проверить дату и камеру, убрать геолокацию или поменять дату.
steps:
1. Установка: `brew install exiftool`.
2. Всё: `exiftool photo.jpg`; нужное: `exiftool -Model -DateTimeOriginal -GPSPosition photo.jpg`.
3. Удалить все метаданные: `exiftool -all= photo.jpg`; только геолокацию: `exiftool -gps:all= photo.jpg`.
4. Дата: `exiftool "-DateTimeOriginal=2026:12:21 12:00:00" photo.jpg`.
5. Всей папкой: `exiftool -r -all= папка/`.
6. Оригиналы сохраняются как `_original`; без них — `-overwrite_original`.
errors:
- Выкладывать фото с геотегом дома.
- Затереть метаданные без копии.
check:
- `exiftool -a -G1 photo.jpg` не показывает GPS.

### curl-и-jq-запрос-к-api
name: curl и jq: запрос к API
keys: curl, jq, API запрос, GET POST, JSON в терминале, заголовки, токен
desc: API вызван из терминала, ответ разобран в нужные поля.
when: Нужно быстро проверить API или достать поле из JSON.
steps:
1. `brew install jq`.
2. GET: `curl -s "https://api.example.com/items?limit=5" | jq .`.
3. С токеном: `curl -s -H "Authorization: Bearer $TOKEN" URL`.
4. POST JSON: `curl -s -X POST URL -H "Content-Type: application/json" -d '{"title":"тест"}'`.
5. Поля: `jq -r '.items[].title'`; фильтр: `jq '.items[] | select(.views > 1000)'`.
6. Код ответа: `curl -s -o /dev/null -w "%{http_code}\n" URL`.
7. Отладка: `curl -v URL`; таймаут: `--max-time 10`.
errors:
- Токен прямо в команде: попадёт в историю `~/.zsh_history`; бери из переменной.
- Кавычки: JSON в одинарных, переменные — в двойных.
check:
- Код 200 и `jq` выводит нужные поля.

### диск-и-место-du-df-ncdu
name: Диск и место (du, df, ncdu)
keys: место на диске, du, df, ncdu, диск заполнен, что занимает место, очистить Mac
desc: Понятно, что занимает место, и освобождено нужное.
when: Диск заполнен или рендеры и кэш пожирают место.
steps:
1. Свободно: `df -h /` и внешний `df -h <внешний диск>`.
2. Размеры папок: `du -sh * | sort -h` (самое большое внизу).
3. Интерактивно: `brew install ncdu`, `ncdu ~` (стрелки, `d` — удалить, `q` — выход).
4. Крупные файлы: `find ~ -type f -size +1G 2>/dev/null`.
5. Типичные пожиратели: `~/Library/Caches`, кэш DaVinci Resolve и After Effects, `~/Library/Developer/Xcode`, корзина.
6. Кэш Homebrew: `brew cleanup`.
7. Удаляй осознанно: сначала посмотри, чьё оно.
errors:
- `rm -rf` по угаданному пути.
- Чистить системные папки вручную.
check:
- `df -h /` показывает больше свободного места, чем до чистки.

### процессы-и-порты-ps-lsof-kill
name: Процессы и порты (ps, lsof, kill)
keys: ps, lsof, kill, порт занят, address already in use, завис процесс, top
desc: Найден и остановлен процесс, занявший порт или зависший.
when: Ошибка «address already in use» или программа зависла.
steps:
1. Кто слушает порт: `lsof -nP -iTCP:8000 -sTCP:LISTEN`.
2. По имени: `ps aux | grep -i python | grep -v grep`; `pgrep -fl uvicorn`.
3. Нагрузка: `top -o cpu` (выход `q`).
4. Мягко завершить: `kill 1234`; не помогло — `kill -9 1234`.
5. По имени: `pkill -f "uvicorn main:app"`.
6. Убедись, что порт свободен: повтори `lsof`.
errors:
- `kill -9` сразу: процесс не успевает сохранить данные.
- Убить чужое: проверь имя и владельца в `ps`.
check:
- `lsof` не выводит ничего, сервис стартует на нужном порту.

### ssh-и-ключи
name: ssh и ключи
keys: ssh, ключи ssh, ssh-keygen, ssh-copy-id, config, подключение к серверу, github ключ
desc: Вход на сервер и в GitHub по ключу без пароля.
when: Подключаешься к VPS или настраиваешь GitHub.
steps:
1. Ключ: `ssh-keygen -t ed25519 -C "Owner@mac"`; задай парольную фразу.
2. Публичный ключ: `cat ~/.ssh/id_ed25519.pub`; приватный `id_ed25519` никому не показывай.
3. На сервер: `ssh-copy-id user@host`.
4. Вход: `ssh user@host`; файл `~/.ssh/config`: блок `Host vps`, `HostName 1.2.3.4`, `User deploy`, `IdentityFile ~/.ssh/id_ed25519`.
5. Затем просто `ssh vps`.
6. В macOS: `ssh-add --apple-use-keychain ~/.ssh/id_ed25519`.
7. Права: `chmod 700 ~/.ssh && chmod 600 ~/.ssh/id_ed25519`.
errors:
- Отправил приватный ключ вместо публичного: перегенерируй.
- Вход под root по паролю на сервере.
check:
- `ssh vps` входит без запроса пароля сервера.

### caffeinate-не-дать-маку-уснуть
name: caffeinate и pmset: не дать Маку уснуть
keys: caffeinate, pmset, не засыпать, рендер всю ночь, сон Mac, keep awake
desc: Mac не засыпает на время долгого рендера или загрузки.
when: Долгий экспорт, скачивание или ночной запуск.
steps:
1. На время команды: `caffeinate -i ffmpeg -i in.mp4 out.mp4`.
2. На 2 часа: `caffeinate -t 7200`.
3. Пока работает процесс: `caffeinate -w 1234` (PID из `pgrep`).
4. Не гасить и экран: `caffeinate -dimsu`; остановка — Ctrl+C.
5. Настройки сна: `pmset -g` посмотреть; `sudo pmset -a sleep 0` — не спать вообще (потом верни).
6. Ноутбук с закрытой крышкой не бодрствует без внешнего монитора и питания.
errors:
- Оставил `pmset sleep 0` навсегда: перегрев и износ.
- Ноутбук в сумке с `caffeinate`.
check:
- `pmset -g assertions` показывает активную `PreventUserIdleSystemSleep`.

### whisper-расшифровка-речи-локально
name: whisper.cpp: расшифровка речи в текст локально
keys: whisper, whisper.cpp, расшифровка, транскрибация, речь в текст, субтитры, srt
desc: Аудио или видео переведено в текст и srt на своём Маке.
when: Нужны субтитры или текст ролика без отправки в облако.
steps:
1. Установка: `brew install whisper-cpp ffmpeg`.
2. Модель: скачай `ggml-medium.bin` (для русского хватит medium, лучше large-v3) из репозитория whisper.cpp в папку `~/models`.
3. Аудио в 16 кГц: `ffmpeg -i in.mp4 -ar 16000 -ac 1 -c:a pcm_s16le audio.wav`.
4. Запуск: `whisper-cli -m ~/models/ggml-medium.bin -l ru -osrt -f audio.wav` (создаст `audio.wav.srt`).
5. Текст: флаг `-otxt`; перевод на английский: `-tr`.
6. Альтернатива на Python: `pip install openai-whisper`, `whisper file.mp4 --language ru --model medium`.
errors:
- Не указан язык: модель путает.
- Огромная модель на слабом Маке: очень долго; начни с `small`.
check:
- Прочитай текст: имена и числа поправь вручную в srt.

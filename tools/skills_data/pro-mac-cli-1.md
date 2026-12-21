# область: Mac и командная строка продвинуто

### zsh-функции-и-автодополнение
name: zsh: функции, автодополнение и порядок .zshrc
keys: zsh функция, автодополнение, compinit, zshrc, history, fpath, порядок конфигов, zprofile
desc: Свои функции и умное дополнение по Tab в zsh.
when: Алиасов мало, нужна команда с аргументами.
steps:
1. Функция в ~/.zshrc: mkcd() { mkdir -p "$1" && cd "$1"; } — аргументы это $1, $@.
2. Дополнение: autoload -Uz compinit && compinit после добавления в fpath.
3. Регистр не важен: zstyle ':completion:*' matcher-list 'm:{a-z}={A-Z}'.
4. История: HISTSIZE=50000, SAVEHIST=50000, setopt SHARE_HISTORY HIST_IGNORE_DUPS.
5. PATH и brew — в ~/.zprofile, интерактивное — в ~/.zshrc.
6. Применить: source ~/.zshrc или exec zsh.
errors:
- compinit вызван до добавления fpath: новое не находится.
- Функция и алиас с одним именем: алиас побеждает.
check:
- type mkcd пишет, что это функция.
- Tab дополняет параметры команды.

### fzf-нечёткий-поиск-в-терминале
name: fzf и ripgrep: поиск за секунду
keys: fzf, ripgrep, rg, нечёткий поиск, ctrl r, поиск файла, быстрый поиск в коде, fd
desc: Интерактивный поиск по истории, файлам и коду.
when: Ищешь файл или старую команду долго.
steps:
1. brew install fzf ripgrep fd bat; затем $(brew --prefix)/opt/fzf/install.
2. Ctrl+R — история с нечётким поиском, Ctrl+T — выбор файла, Option+C — переход в папку.
3. rg "слово" -g '*.py' ищет по коду; -i без регистра, -l только имена файлов, -C 2 контекст.
4. Связка: rg -l "TODO" | fzf --preview 'bat --color=always {}'.
5. Открыть выбранное: code $(fzf).
6. Скрытые файлы: rg --hidden; игнор берёт из .gitignore.
errors:
- rg молчит: файл в .gitignore, добавь --no-ignore.
- Ctrl+R старый: скрипт fzf не подключён в .zshrc.
check:
- Ctrl+R открывает список.
- rg -l находит нужный файл.

### jq-json-разбор-в-терминале
name: jq: достать нужное из JSON
keys: jq, json, фильтр, парсинг api, массив, select, map, curl json
desc: Читать и менять JSON без Python.
when: Ответ API или файл JSON слишком длинный.
steps:
1. brew install jq; красиво: curl -s URL | jq .
2. Поле: jq '.data.name'; массив: jq '.items[]'; без кавычек: -r.
3. Фильтр: jq '.items[] | select(.price > 100)'; список id: jq '[.items[] | .id]'.
4. Несколько полей: jq '{id, name}'; в CSV: jq -r '.items[]|[.id,.name]|@csv'.
5. Количество: jq '.items | length'; сортировка: sort_by(.price).
6. Править файл: jq '.a=1' f.json > new.json && mv new.json f.json.
errors:
- Запись в тот же файл через > f.json: он обнуляется.
- Забыть -r: в выводе лишние кавычки.
check:
- Количество совпадает с ожидаемым.
- jq . file.json не ругается на формат.

### launchd-агент-plist-и-bootstrap
name: launchd: агент вместо cron, plist и bootstrap
keys: launchd, launchctl, bootstrap, plist, агент по расписанию, StartCalendarInterval, автозапуск скрипта, cron замена, запускать скрипт каждое утро
desc: Запустить скрипт по расписанию как user-агент.
when: Скрипт должен идти каждый день или при входе.
steps:
1. ~/Library/LaunchAgents/com.me.task.plist: Label, ProgramArguments (полный путь), StartCalendarInterval Hour 9, Minute 0.
2. Логи: StandardOutPath и StandardErrorPath.
3. Проверка: plutil -lint файл.plist.
4. Запуск: launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.me.task.plist.
5. Тест сейчас: launchctl kickstart -k gui/$(id -u)/com.me.task.
6. Убрать: launchctl bootout gui/$(id -u)/com.me.task.
errors:
- Относительные пути и ~ в ProgramArguments: агент молча падает.
- Старые load/unload: не используй.
check:
- launchctl print gui/$(id -u)/com.me.task показывает state.
- Файл лога появился.

### find-xargs-безопасно-print0
name: find и xargs без сюрпризов
keys: find, xargs, print0, пробелы в именах, удалить файлы по маске, -exec, безопасное удаление, mtime
desc: Массовые операции над файлами, не ломаясь на пробелах.
when: Нужно удалить или обработать много файлов по маске.
steps:
1. Найти: find . -name "*.mov" -size +1G -mtime +30.
2. Сначала только показать: find ... -print, и лишь потом действие.
3. Пробелы и русские имена: find ... -print0 | xargs -0 -n1 команда.
4. Параллельно: xargs -0 -P 4 -n1.
5. Без xargs: find ... -exec команда {} \; или + для группы.
6. Удаление: -delete только после проверки -print и с -maxdepth.
errors:
- find без -print0 и xargs без -0: имя с пробелом разваливается.
- -delete поставлен перед -name: удалится всё.
check:
- find ... -print | wc -l совпадает с ожиданием.
- Тестовая папка прошла чисто.

### sed-и-awk-приёмы
name: sed и awk: правка текста и колонки
keys: sed, awk, замена в файле, колонки, регулярки, csv, sed -i, построчная обработка
desc: Быстро заменить текст и вынуть столбец.
when: Нужно поправить строки в файлах или таблице.
steps:
1. macOS sed: sed -i '' 's/старое/новое/g' файл (пустые кавычки обязательны).
2. Удалить строки: sed '/^#/d'; печать диапазона: sed -n '10,20p'.
3. Колонка: awk '{print $2}'; свой разделитель: awk -F, '{print $1}'.
4. Фильтр: awk -F, '$3>100 {print $1,$3}'; сумма: awk '{s+=$2} END{print s}'.
5. Копия перед правкой: sed -i '.bak' 's/a/b/' файл.
6. Расширенные регулярки: sed -E 's/([0-9]+)/<\1>/'.
errors:
- Команда из Linux sed -i без '' на Mac: ошибка.
- Слэш в пути внутри s///: возьми другой разделитель s|a|b|.
check:
- diff файл файл.bak показывает ожидаемое.
- awk -F, считает нужное число строк.

### tmux-сессии-и-панели
name: tmux: сессии, панели и возврат
keys: tmux, сессия, панели, detach, attach, split, ssh не рвётся, терминальный мультиплексор
desc: Долгие задачи, которые не умирают при закрытии окна.
when: Запускаешь долгий рендер или ssh.
steps:
1. brew install tmux; новая сессия: tmux new -s work.
2. Префикс Ctrl+B. Разделить: % вправо, " вниз; переключить: стрелки.
3. Отцепиться: Ctrl+B d; список: tmux ls; вернуться: tmux attach -t work.
4. Окна: Ctrl+B c создать, n/p переключить, , переименовать.
5. Прокрутка: Ctrl+B [ потом стрелки и q.
6. ~/.tmux.conf: set -g mouse on; set -g history-limit 50000.
errors:
- Забыл имя сессии: tmux ls покажет.
- Вложенный tmux внутри tmux: префикс нажимай дважды.
check:
- После закрытия окна tmux attach возвращает задачу.
- Мышь переключает панели.

### ssh-config-туннели-proxyjump
name: ssh: config, туннель -L и ProxyJump
keys: ssh config, туннель, -L, proxyjump, bastion, проброс порта, ssh алиас, ssh -N
desc: Подключаться одним словом и пробрасывать порты.
when: Нужно попасть на закрытый сервер или порт.
steps:
1. ~/.ssh/config: Host vps / HostName 1.2.3.4 / User root / IdentityFile ~/.ssh/id_ed25519.
2. Подключение просто: ssh vps.
3. Туннель: ssh -N -L 8080:localhost:5432 vps — локальный 8080 ведёт на порт 5432 сервера.
4. Через промежуточный: ProxyJump bastion или ssh -J bastion target.
5. Держать соединение: ServerAliveInterval 30.
6. Права: chmod 600 ~/.ssh/config.
errors:
- Ключ с широкими правами: ssh его игнорирует.
- Порт 8080 занят: ошибка bind, смени локальный порт.
check:
- ssh -v vps показывает выбранный ключ.
- curl localhost:8080 отвечает.

### rsync-delete-link-dest
name: rsync: --delete и снимки через --link-dest
keys: rsync, delete, link-dest, инкрементальный бэкап, dry-run, синхронизация папок, исключения, снимок
desc: Безопасная синхронизация и экономные бэкапы.
when: Нужна точная копия папки или бэкап с историей.
steps:
1. Сначала проба: rsync -avn --delete src/ dst/ (-n ничего не делает).
2. Копия: rsync -avh --progress src/ dst/ — слэш на конце src значит содержимое.
3. Точное зеркало: --delete удаляет в dst лишнее.
4. Исключить: --exclude '.DS_Store' --exclude 'node_modules'.
5. Снимки: rsync -a --link-dest=/b/prev /src/ /b/$(date +%F)/ — неизменные файлы становятся жёсткими ссылками.
6. Лог: --log-file=/tmp/rsync.log.
errors:
- --delete без пробы -n или с перепутанными src и dst: потеря данных.
- Без слэша в src: создаётся вложенная папка.
check:
- Проба -n показала ожидаемые удаления.
- du -sh каждого снимка не складывается в сумму.

### mdfind-spotlight-из-терминала
name: mdfind: Spotlight в терминале
keys: mdfind, spotlight, поиск файла, kMDItem, поиск по содержимому, metadata, mdls
desc: Мгновенный поиск файлов по индексу Spotlight.
when: find слишком медленный.
steps:
1. По имени: mdfind -name "чек".
2. По содержимому: mdfind "слово из текста".
3. В папке: mdfind -onlyin ~/Documents "договор".
4. По атрибуту: mdfind 'kMDItemKind == "PDF"'.
5. Метаданные файла: mdls файл; размер: kMDItemFSSize.
6. Переиндексировать: sudo mdutil -E /.
errors:
- Папка исключена из Spotlight: ничего не находит.
- Индекс на внешнем диске выключен: mdutil -i on /Volumes/диск.
check:
- Результат совпадает с поиском Spotlight.
- mdls показывает нужный атрибут.

### sips-и-ffmpeg-пакетно
name: sips и ffmpeg: пакетная обработка медиа
keys: sips, ffmpeg пакетно, цикл for, сжать картинки, конвертация, массовая, resize, batch
desc: Обработать десятки файлов одной командой.
when: Нужно уменьшить или перекодировать много файлов.
steps:
1. mkdir out заранее.
2. Картинки: for f in *.png; do sips -Z 1920 -s format jpeg "$f" --out "out/${f%.png}.jpg"; done.
3. Качество JPEG: -s formatOptions 80.
4. Видео: for f in *.mov; do ffmpeg -i "$f" -c:v libx264 -crf 20 "out/${f%.mov}.mp4"; done.
5. Быстрее на Mac: -c:v hevc_videotoolbox -b:v 20M.
6. Параллельно: ls *.mov | xargs -P 4 -I{} ffmpeg ...
errors:
- Нет кавычек вокруг "$f": пробелы ломают цикл.
- Тот же каталог на вход и выход: перезапись.
check:
- Файлов в out столько же, сколько на входе.
- Размер заметно меньше, картинка на вид та же.

### caffeinate-и-pmset-энергия
name: caffeinate и pmset: управление сном
keys: caffeinate, pmset, не засыпать, sleep, сон, крышка, батарея, ночной рендер, hibernate
desc: Не дать Маку заснуть и посмотреть настройки питания.
when: Рендер или загрузка идут ночью.
steps:
1. Пока идёт команда: caffeinate -i ffmpeg ...
2. На время: caffeinate -dimsu -t 3600.
3. До конца процесса: caffeinate -w PID.
4. Настройки: pmset -g; что держит сон: pmset -g assertions.
5. Расписание пробуждения: sudo pmset repeat wakeorpoweron MTWRFSU 07:00:00.
6. Крышка закрыта: нужны питание и внешний монитор.
errors:
- Забыть зарядку: батарея садится, Mac засыпает.
- Закрыть крышку на батарее: сон принудительный.
check:
- pmset -g assertions показывает PreventUserIdleSystemSleep.
- Утром задача выполнена.

### диагностика-top-vm-stat-fs-usage-lsof
name: Диагностика: top, vm_stat, fs_usage, lsof -i
keys: тормозит мак, top, vm_stat, fs_usage, lsof, кто грузит, память, диск, порт занят, кто занял порт
desc: Найти, кто нагружает процессор, память, диск и сеть.
when: Мак тормозит или порт занят.
steps:
1. Процессор: top -o cpu -n 10.
2. Память: vm_stat; страница 16384 байт (Apple Silicon); memory_pressure.
3. Диск: sudo fs_usage -w -f filesystem | grep имя_процесса.
4. Порты: lsof -iTCP -sTCP:LISTEN -n -P; конкретный: lsof -i :8000.
5. Завершить: kill PID; не помогло — kill -9 PID.
errors:
- kill -9 сразу: процесс не закрывает файлы.
- Читать Pages free как гигабайты: страница 16 КБ.
check:
- После kill загрузка упала.
- lsof -i :порт пуст.

### сеть-networkquality-ping-traceroute
name: Сеть: networkQuality, ping, traceroute
keys: networkQuality, скорость интернета, ping, traceroute, потери пакетов, задержка, dns, wifi
desc: Измерить скорость и найти, где теряется связь.
when: Интернет тормозит.
steps:
1. Скорость: networkQuality -v (вверх, вниз и отзывчивость).
2. Задержка: ping -c 20 1.1.1.1; норма 10–30 мс и 0% потерь.
3. До роутера: ping 192.168.1.1; если плохо — виноват Wi-Fi.
4. Маршрут: traceroute -n 8.8.8.8; ищи, где растёт задержка.
5. DNS: scutil --dns; dig +short сайт @1.1.1.1.
6. Wi-Fi: Option+клик по значку — RSSI лучше −60 дБм.
errors:
- Мерить по Wi-Fi через стену: слабый сигнал.
- Принять * * * за обрыв: часть узлов не отвечает.
check:
- ping без потерь, networkQuality в норме.
- Wi-Fi и кабель сравнены.

### keychain-security-секреты
name: Keychain и security в терминале
keys: keychain, security, пароль в терминале, ключ api, хранить секрет, add-generic-password, ssh-add
desc: Хранить токены в связке ключей, а не в скрипте.
when: Нужно использовать ключ API в скрипте.
steps:
1. Положить: security add-generic-password -a "$USER" -s my_api -w.
2. Прочитать: security find-generic-password -s my_api -w.
3. Использовать: export API_KEY=$(security find-generic-password -s my_api -w).
4. Удалить: security delete-generic-password -s my_api.
5. SSH-ключ в связку: ssh-add --apple-use-keychain ~/.ssh/id_ed25519.
6. В ~/.ssh/config: AddKeysToAgent yes, UseKeychain yes.
errors:
- Секрет прямо в .zshrc: попадёт в git.
- Скрипт под launchd: связка может быть заблокирована.
check:
- Скрипт работает без ключа в тексте.
- git grep не находит токен.

### python-скрипт-uv-и-venv
name: Python-скрипт с uv и venv
keys: uv, venv, python скрипт, зависимости, pip, виртуальное окружение, uv run, pyproject
desc: Изолированное окружение и запуск скрипта одной командой.
when: Скрипту нужны сторонние пакеты.
steps:
1. brew install uv.
2. Проект: uv init; пакеты: uv add requests rich.
3. Запуск: uv run script.py — окружение создаётся само.
4. Скрипт без проекта: uv run --with requests script.py.
5. Обычный путь: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt.
6. Первая строка скрипта: #!/usr/bin/env python3; chmod +x.
errors:
- Системный pip install без venv: конфликты.
- .venv попал в git: добавь в .gitignore.
check:
- which python внутри окружения ведёт в .venv.
- uv run запускается на чистой машине.

### shortcuts-run-из-терминала
name: shortcuts run: запуск Команд из терминала
keys: shortcuts, команды, shortcuts run, быстрые команды, автоматизация, input, output, список команд
desc: Запускать Команды из Shortcuts скриптом.
when: Нужно связать скрипт и команды macOS.
steps:
1. Список: shortcuts list.
2. Запуск: shortcuts run "Имя команды".
3. Вход из файла: shortcuts run "Имя" -i файл.txt; вывод: -o результат.txt.
4. Из launchd: ProgramArguments /usr/bin/shortcuts run Имя.
5. Имя с пробелом бери в кавычки.
errors:
- Имя с пробелом без кавычек.
- Команда ждёт диалога: из launchd зависает.
check:
- Команда отрабатывает без окна.
- Файл результата есть.

### osascript-уведомление-из-скрипта
name: osascript: уведомления и диалоги из скрипта
keys: osascript, уведомление, display notification, alert, диалог, applescript, завершение скрипта, звук
desc: Показать уведомление по окончании долгой команды.
when: Рендер закончился, нужно сообщить.
steps:
1. Уведомление: osascript -e 'display notification "Готово" with title "Рендер" sound name "Glass"'.
2. Диалог: osascript -e 'display dialog "Продолжить?" buttons {"Нет","Да"}'.
3. Ответ читай из вывода: button returned:Да.
4. После команды: долгая_команда; osascript -e 'display notification "ok"'.
5. Функция в zsh: notify() { osascript -e "display notification \"$1\""; }.
6. Голос: say "Готово".
errors:
- Кавычки внутри кавычек ломают строку: экранируй \".
- Уведомления выключены для Терминала в Настройках.
check:
- Уведомление приходит.
- Скрипт ждёт ответа диалога.

### tccutil-и-права-приложений
name: tccutil и права: микрофон, диск, запись экрана
keys: tccutil, права, privacy, полный доступ к диску, запись экрана, терминал не видит, tcc, разрешения
desc: Сбросить и выдать разрешения, когда программа молчит.
when: Скрипт говорит Operation not permitted.
steps:
1. Настройки > Конфиденциальность и безопасность > Полный доступ к диску: добавь Terminal или iTerm.
2. Сброс одной службы: tccutil reset Microphone com.apple.Terminal.
3. Сброс всех: tccutil reset All com.apple.Terminal.
4. Службы: Camera, Microphone, ScreenCapture, SystemPolicyAllFiles.
5. Перезапусти приложение после выдачи прав.
6. Скрипт по launchd: доступ нужен интерпретатору (python, /bin/zsh).
errors:
- Права выданы не тому бинарю, который реально запускается.
- Терминал не перезапущен после выдачи.
check:
- Скрипт читает защищённую папку.
- В списке стоит галочка.

### brew-bundle-brewfile
name: brew bundle: Brewfile и перенос на новый Mac
keys: brew bundle, brewfile, перенос программ, новый мак, brew cask, mas, список установленного
desc: Все программы одним файлом для установки заново.
when: Покупаешь новый Mac или чистишь систему.
steps:
1. Создать файл: brew bundle dump --file=~/Brewfile --force.
2. В файле строки: brew "jq", cask "visual-studio-code", mas "Xcode", id: 497799835.
3. Установить на новом Mac: brew bundle --file=~/Brewfile.
4. Проверка: brew bundle check.
5. Убрать лишнее: brew bundle cleanup (сначала без --force, смотри список).
6. Файл положи в git вместе с dotfiles.
errors:
- cleanup --force без чтения списка: удалит нужное.
- Без входа в App Store mas не ставит.
check:
- brew bundle check говорит, что всё satisfied.
- Список совпадает с нужными программами.

### чистка-диска-безопасно
name: Чистка диска безопасно: du, кэши, Xcode, brew
keys: чистка диска, место на диске, кэш, brew cleanup, xcode derived data, docker prune, du, большие файлы
desc: Освободить гигабайты и ничего не сломать.
when: Диск почти полон.
steps:
1. Что занимает: du -sh ~/* | sort -h | tail; глубже: ncdu ~.
2. Brew: brew cleanup -n (покажет), потом brew cleanup.
3. Xcode: удали папку ~/Library/Developer/Xcode/DerivedData; старые симуляторы: xcrun simctl delete unavailable.
4. Docker: docker system df, затем docker system prune (без -a).
5. Кэши: ~/Library/Caches — по одной папке, не всё сразу.
6. Локальные снимки Time Machine: tmutil listlocalsnapshots /.
errors:
- Удалить всю ~/Library целиком.
- docker volume prune: уходят данные баз.
check:
- df -h / показывает освободившееся.
- Программы запускаются.

### log-show-системный-журнал
name: log show: системный журнал macOS
keys: log show, log stream, журнал, console, ошибка приложения, крэш, predicate, логи мака
desc: Прочитать, что система писала про зависшее или упавшее приложение.
when: Программа упала или ведёт себя странно, а причины не видно.
steps:
1. Последние 10 минут: log show --last 10m --info.
2. По процессу: log show --last 1h --predicate 'process == "Finder"'.
3. Только ошибки: добавь --predicate 'messageType == error'.
4. Вживую: log stream --predicate 'process == "Safari"'.
5. Отчёты о падениях: ls ~/Library/Logs/DiagnosticReports.
6. В файл: log show --last 30m > ~/log.txt и поиск через rg.
errors:
- Без --last вывод огромный и тянется минуты.
- Кавычки в predicate: внешние одинарные, внутренние двойные.
check:
- В выводе видна строка с именем процесса и временем сбоя.
- Время записи совпадает с моментом проблемы.

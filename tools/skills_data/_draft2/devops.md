# область: DevOps и серверы

### linux-права-chmod-chown
name: Права на файлы в Linux: chmod и chown
keys: chmod, chown, права доступа, permission denied, 755, 644, владелец файла, ls -l, linux права
desc: Как читать и менять права на файлы, чтобы сервис работал и не был открыт всем.
when: Permission denied, или надо закрыть ключи и конфиги.
steps:
1. Смотри: ls -l файл. Строка -rwxr-xr-- это владелец, группа, остальные (r=4, w=2, x=1).
2. Файлы обычно 644, скрипты и каталоги 755, секреты 600: chmod 600 .env
3. Сменить владельца: sudo chown -R www-data:www-data /var/www/site
4. Каталогу нужен бит x, иначе внутрь не зайти.
5. Узнать, кто ты: id. Добавить в группу: sudo usermod -aG docker $USER (перелогинься).
errors:
- chmod 777 «чтобы заработало»: открыто всем.
- ssh-ключ с правами 644: ssh откажется его читать.
check:
- ls -l показывает нужные права и владельца.
- Сервис читает файл под своим пользователем.

### процессы-top-ps-kill-linux
name: Процессы в Linux: top, ps, kill
keys: процессы, top, htop, ps aux, kill, kill -9, зависший процесс, нагрузка cpu, load average
desc: Найти процесс, который ест процессор или память, и остановить его правильно.
when: Сервер тормозит или процесс завис.
steps:
1. Список: ps aux --sort=-%mem | head (по памяти), --sort=-%cpu (по процессору).
2. Живой вид: top, в нём M — сортировка по памяти, P — по CPU, q — выход. Удобнее htop.
3. Сначала мягко: kill PID (сигнал TERM), через 10 секунд жёстко: kill -9 PID.
4. По имени: pkill -f имя. Кто держит порт: sudo ss -tlnp | grep :8000
5. load average (uptime) сравни с числом ядер (nproc): выше ядер долго — перегруз.
errors:
- kill -9 сразу: файлы и базы не закрываются.
- Убили процесс, а supervisor/systemd его перезапустил.
check:
- ps не показывает процесс, порт свободен.
- load average вернулся ниже числа ядер.

### systemd-сервис-для-своего-приложения
name: Systemd-сервис для своего приложения
keys: systemd, service, unit, systemctl, автозапуск, демон, запустить приложение как сервис, restart always
desc: Запусти приложение как сервис: стартует при загрузке и поднимается после падения.
when: Бот, API или скрипт должен работать постоянно на сервере.
steps:
1. Файл /etc/systemd/system/app.service: [Unit] Description=App, After=network.target
2. [Service]: User=app, WorkingDirectory=/srv/app, EnvironmentFile=/srv/app/.env, ExecStart=/srv/app/venv/bin/python main.py, Restart=on-failure, RestartSec=3
3. [Install]: WantedBy=multi-user.target
4. Применить: sudo systemctl daemon-reload; sudo systemctl enable --now app
errors:
- ExecStart с относительным путём или без полного пути к python.
- Запуск от root без нужды.
check:
- systemctl is-active app печатает active.
- После kill процесса он поднимается за 3 секунды.

### журналы-journalctl-и-logrotate
name: Журналы: journalctl и logrotate
keys: journalctl, логи сервиса, логи linux, logrotate, /var/log, journalctl -u, логи заняли диск
desc: Читать логи сервиса и не дать им съесть диск.
when: Сервис упал, нужны логи, либо /var/log разросся.
steps:
1. Логи сервиса: journalctl -u app -n 100 --no-pager; живой хвост: journalctl -u app -f
2. За период: journalctl -u app --since "1 hour ago" -p err (только ошибки).
3. Размер журнала: journalctl --disk-usage; ограничь: journalctl --vacuum-size=500M
4. Постоянный лимит: SystemMaxUse=500M в /etc/systemd/journald.conf, затем restart systemd-journald.
errors:
- Логи приложения в один файл без ротации: диск заполнен.
- Смотрят только status и не видят причину падения.
check:
- journalctl --disk-usage в пределах лимита.
- Логротейт проверен: logrotate -d /etc/logrotate.d/app без ошибок.

### диск-сервера-df-du-куда-делось-место
name: Диск на сервере: куда делось место
keys: df, du, место на диске, disk full, no space left, ncdu, inode, диск заполнен, чистка сервера
desc: Найти, что заняло диск, и освободить место без риска.
when: Ошибка «No space left on device» или диск выше 85%.
steps:
1. Общая картина: df -h (место) и df -i (inode: мелкие файлы).
2. Куда ушло: sudo du -xh / --max-depth=1 | sort -h | tail; дальше зайди в самую большую папку и повтори.
3. Удобнее: sudo ncdu /
4. Частые виновники: /var/log, журнал journald, /var/lib/docker, старые бэкапы, /tmp.
5. Освободи: journalctl --vacuum-size=200M; docker system prune; apt clean; старые архивы вынеси.
6. Удалённый, но открытый файл держит место: sudo lsof +L1, перезапусти процесс.
errors:
- rm -rf наугад в /var/lib.
- Смотрят только df -h, а кончились inode.
check:
- df -h показывает меньше 80%.
- Сервисы запущены после чистки.

### cron-расписание-на-сервере
name: Cron: расписание задач на сервере
keys: cron, crontab, расписание, запуск по расписанию, крон не работает, каждый день в 3 ночи, cron логи
desc: Запуск скрипта по расписанию и проверка, что он реально сработал.
when: Нужны бэкап, очистка или отчёт каждый день.
steps:
1. Открой: crontab -e. Формат: минута час день месяц день_недели команда.
2. Примеры: 0 3 * * * (каждый день в 03:00), */15 * * * * (каждые 15 минут), 0 9 * * 1 (понедельник 09:00).
3. Пиши полные пути: /usr/bin/python3 /srv/app/job.py; PATH в cron короткий.
4. Лог: ... >> /var/log/job.log 2>&1
5. Часовой пояс сервера: timedatectl; по умолчанию часто UTC.
errors:
- Относительные пути и переменные окружения оболочки.
- Нет перевода строки в конце crontab.
- Задача идёт дольше интервала и запускается повторно.
check:
- В логе есть запись после ближайшего срока.
- grep CRON /var/log/syslog (или journalctl -u cron) показывает запуск.

### ssh-ключи-вместо-пароля
name: SSH-ключи вместо пароля
keys: ssh ключ, ssh-keygen, ssh-copy-id, вход по ключу, authorized_keys, ed25519, отключить пароль ssh
desc: Вход на сервер по ключу и отключение пароля.
when: Новый сервер или пароль на SSH ещё включён.
steps:
1. На своём Mac: ssh-keygen -t ed25519 -C "Owner-mac" (задай парольную фразу).
2. Отправь публичный ключ: ssh-copy-id user@IP
3. Проверь вход в НОВОМ окне, не закрывая старое.
4. В /etc/ssh/sshd_config: PasswordAuthentication no и PermitRootLogin no.
5. Применить: sudo sshd -t && sudo systemctl reload ssh
6. Приватный ключ (id_ed25519) никому не отправляй, права 600.
errors:
- Отключили пароль до проверки входа по ключу: заперли себя.
- Приватный ключ в чат или репозиторий.
check:
- ssh -o PubkeyAuthentication=no user@IP отказывает.
- Вход по ключу работает.

### ssh-config-и-туннель
name: Файл ~/.ssh/config и туннель
keys: ssh config, алиас сервера, ssh туннель, port forwarding, -L, scp, rsync на сервер, jump host
desc: Короткие имена серверов и проброс порта к закрытому сервису.
when: Часто заходишь на сервер или надо открыть базу без публичного порта.
steps:
1. В ~/.ssh/config: Host vps / HostName 1.2.3.4 / User app / IdentityFile ~/.ssh/id_ed25519 / ServerAliveInterval 30
2. Теперь: ssh vps; копирование: scp file vps:/srv/; rsync -avz dist/ vps:/srv/app/
3. Туннель к базе на сервере: ssh -L 5433:localhost:5432 vps -N, затем подключайся к localhost:5433.
4. Через промежуточный хост: ProxyJump bastion в блоке Host.
5. Права файла: chmod 600 ~/.ssh/config
errors:
- Открывают порт базы в интернет вместо туннеля.
- Забыли -N: ssh открывает лишнюю оболочку.
check:
- ssh vps входит без IP и ключей в команде.
- psql через туннель подключается.

### firewall-ufw-минимальный-набор
name: Файрвол ufw: открыть только нужное
keys: ufw, firewall, брандмауэр, открыть порт, закрыть порт, iptables, ufw allow, порт не открывается
desc: Закрыть все входящие порты кроме SSH, 80 и 443.
when: Новый сервер или после установки сервиса.
steps:
1. Политика: sudo ufw default deny incoming; sudo ufw default allow outgoing
2. Разреши до включения: sudo ufw allow OpenSSH (или 22/tcp), sudo ufw allow 80,443/tcp
3. Включи: sudo ufw enable; проверь: sudo ufw status verbose
4. Доступ к SSH только с твоего IP: sudo ufw allow from 203.0.113.5 to any port 22
5. Удалить правило: sudo ufw status numbered, затем sudo ufw delete N.
6. Docker обходит ufw через свои правила: публикуй порты как 127.0.0.1:5432:5432.
errors:
- ufw enable без правила для SSH: потеря доступа.
- Порт базы или админки открыт всем.
check:
- С другой машины nmap показывает только 22, 80, 443.
- Сайт и ssh работают.

### пользователи-sudo-на-сервере
name: Пользователи и sudo на сервере
keys: adduser, sudo, пользователь linux, не работать под root, usermod, sudoers, visudo, passwd
desc: Отдельный пользователь с sudo вместо работы под root.
when: Первый вход на новый сервер.
steps:
1. Создай: adduser deploy; добавь в sudo: usermod -aG sudo deploy
2. Скопируй ключи: rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy
3. Для сервисов — отдельный пользователь без входа: adduser --system --group --no-create-home app
4. Правка sudoers только через sudo visudo.
5. Список входов: last; кто сейчас: who
6. Уволенного или ненужного: sudo usermod -L имя (блок) и удали ключ из authorized_keys.
errors:
- Всё запущено от root.
- Правка /etc/sudoers обычным редактором: ошибка синтаксиса ломает sudo.
check:
- ssh deploy@IP входит, sudo -l работает.
- Root по SSH закрыт.

### первый-час-на-новом-vps
name: Первый час на новом VPS
keys: новый сервер, настройка vps, первые шаги на сервере, hardening, ubuntu сервер, fail2ban, unattended-upgrades
desc: Порядок настройки свежего сервера Ubuntu LTS (22.04 или 24.04).
when: Только что купил VPS.
steps:
1. Обновись: apt update && apt upgrade -y; reboot при обновлении ядра.
2. Создай пользователя deploy с sudo и SSH-ключом, root и пароль по SSH выключи.
3. ufw: разреши OpenSSH, 80, 443; включи.
4. Автообновления безопасности: apt install unattended-upgrades; dpkg-reconfigure -plow unattended-upgrades
5. Защита от подбора: apt install fail2ban (по умолчанию защищает sshd).
6. Время и пояс: timedatectl set-timezone UTC; timedatectl показывает synchronized: yes.
errors:
- Работа под root с паролем.
- Все порты открыты, потому что файрвол не включили.
check:
- Попытка входа root и пароль отклоняется.
- ufw status active, fail2ban-client status sshd отвечает.

### swap-и-память-на-небольшом-vps
name: Swap и память на небольшом VPS
keys: swap, нехватка памяти, oom killer, out of memory, free -h, vps 1 гб, процесс убит, память сервера
desc: Как понять, что серверу не хватает оперативной памяти, и добавить подушку swap.
when: Процессы внезапно убиваются, в журнале «Out of memory».
steps:
1. Память: free -h; в колонке available смотри свободное.
2. Следы OOM: journalctl -k | grep -i "killed process"
3. Добавь swap 2 ГБ: sudo fallocate -l 2G /swapfile; sudo chmod 600 /swapfile; sudo mkswap /swapfile; sudo swapon /swapfile
4. Навсегда: строка /swapfile none swap sw 0 0 в /etc/fstab.
5. Найди пожирателя: ps aux --sort=-%mem | head
errors:
- Swap без ограничения процессов: сервер ползёт, но не падает.
- Забыли chmod 600 и запись в fstab.
check:
- swapon --show показывает файл.
- Процессы больше не убиваются OOM.

### dockerfile-для-приложения-python-node
name: Dockerfile для приложения
keys: dockerfile, docker build, образ, слои, кэш слоёв, .dockerignore, from python, from node, собрать образ
desc: Рабочий Dockerfile с кэшем слоёв и без лишнего.
when: Упаковываешь приложение в контейнер.
steps:
1. Лёгкая база: FROM python:3.12-slim (или node:22-alpine), версию фиксируй.
2. Сначала зависимости: COPY requirements.txt . ; RUN pip install --no-cache-dir -r requirements.txt
3. Потом код: COPY . . — тогда правка кода не пересобирает зависимости.
4. Файл .dockerignore: .git, node_modules, venv, .env, __pycache__
5. Не root: RUN useradd -m app; USER app
errors:
- COPY . . до установки зависимостей: каждая сборка 5 минут.
- .env внутри образа.
- FROM ...:latest: завтра образ другой.
check:
- Повторная сборка без изменений идёт из кэша за секунды.
- docker run --rm app:1.0 запускается не от root (id).

### многоэтапная-сборка-docker
name: Многоэтапная сборка Docker
keys: multi-stage, многоэтапная сборка, маленький образ, размер образа, docker image size, builder stage
desc: Собрать в одном этапе, запустить в другом: образ в 3–10 раз меньше.
when: В образе остались компиляторы и dev-зависимости, он весит гигабайт.
steps:
1. Этап сборки: FROM node:22 AS build; WORKDIR /app; COPY package*.json .; RUN npm ci; COPY . .; RUN npm run build
2. Финальный этап: FROM nginx:alpine; COPY --from=build /app/dist /usr/share/nginx/html
3. Python: собери колёса или venv в builder и скопируй в slim: COPY --from=build /venv /venv
4. Узнай размер: docker images; слои: docker history app
5. Секреты сборки передавай через --mount=type=secret, не через ARG.
errors:
- Копируют весь builder в финал.
- Секрет в ARG остаётся в истории слоёв.
check:
- Размер образа заметно меньше (например 1,2 ГБ против 150 МБ).
- В финальном образе нет git, gcc и исходников.

### тома-docker-данные-не-пропадут
name: Тома Docker: чтобы данные не пропали
keys: volume, том, bind mount, данные контейнера пропали, docker volume, постоянное хранение, mount
desc: Где хранить базу и файлы, чтобы пересоздание контейнера их не стёрло.
when: После docker compose down или пересборки данные исчезли.
steps:
1. Именованный том: docker run -v pgdata:/var/lib/postgresql/data postgres:16
2. В compose: volumes: - pgdata:/var/lib/postgresql/data и внизу volumes: pgdata:
3. Папка с хоста (bind): -v ./config:/app/config:ro, ro значит только чтение.
4. Список: docker volume ls; где лежит: docker volume inspect pgdata
errors:
- Данные внутри контейнера без тома.
- docker compose down -v по привычке.
- Права на bind-папку не совпадают с пользователем в контейнере.
check:
- После пересоздания контейнера данные на месте.
- Бэкап тома открывается и содержит файлы.

### сети-docker-и-порты
name: Сети Docker и порты
keys: docker network, порты, ports, expose, контейнер не видит контейнер, localhost в контейнере, host.docker.internal
desc: Как контейнеры находят друг друга и что значит -p 8000:8000.
when: Контейнер не достучался до базы, или порт снаружи не открывается.
steps:
1. Внутри compose сервисы видят друг друга по имени: db:5432, не localhost.
2. localhost внутри контейнера — это сам контейнер.
3. Публикация: ports: "8000:8000" (хост:контейнер). Только локально: "127.0.0.1:8000:8000"
4. Приложение внутри должно слушать 0.0.0.0, а не 127.0.0.1.
5. К хосту из контейнера на Mac/Windows: host.docker.internal.
errors:
- В конфиге приложения localhost вместо имени сервиса.
- Приложение слушает 127.0.0.1 внутри контейнера.
- База опубликована на 0.0.0.0 в интернет.
check:
- docker exec app nc -zv db 5432 успешно.
- curl localhost:8000 с хоста отвечает.

### docker-compose-стек-с-базой
name: Docker Compose: приложение, база и прокси
keys: docker compose, compose.yaml, depends_on, restart unless-stopped, env_file, docker compose up, стек
desc: Описать несколько контейнеров одним файлом и поднимать одной командой.
when: Приложению нужны база, Redis, прокси.
steps:
1. Файл compose.yaml: services: app (build: ., env_file: .env, depends_on, restart: unless-stopped) и db (image: postgres:16, volumes: pgdata).
2. Ожидание готовности: depends_on: db: condition: service_healthy и healthcheck у db.
3. Запуск: docker compose up -d --build; остановка: docker compose down
4. Логи: docker compose logs -f app; статус: docker compose ps
errors:
- depends_on без healthcheck: приложение стартует раньше базы.
- Пароли прямо в compose.yaml в git.
check:
- docker compose ps: все сервисы running/healthy.
- После reboot сервера стек поднимается сам.

### логи-docker-и-ротация
name: Логи Docker и ротация
keys: docker logs, логи контейнера, logging driver, max-size, логи заняли диск, docker compose logs, tail
desc: Читать логи контейнера и ограничить их размер.
when: Нужно понять, что случилось, или /var/lib/docker разросся от логов.
steps:
1. Хвост: docker logs --tail 100 -f app; за время: docker logs --since 30m app
2. Compose: docker compose logs -f --tail 50 app
3. Ограничь в compose: logging: driver: json-file, options: max-size: "10m", max-file: "3".
4. Или глобально в /etc/docker/daemon.json: {"log-driver":"json-file","log-opts":{"max-size":"10m","max-file":"3"}}; restart docker.
5. Пиши логи в stdout/stderr, не в файлы внутри контейнера.
errors:
- Лимит логов не задан: один контейнер съедает десятки ГБ.
- Приложение пишет в файл внутри контейнера.
check:
- Файлы *-json.log не растут выше 10 МБ × 3.
- Свежая ошибка видна в docker logs.

### docker-чистка-места
name: Docker: чистка диска
keys: docker prune, docker system prune, docker system df, очистить docker, старые образы, build cache, место docker
desc: Безопасно удалить старые образы, остановленные контейнеры и кэш сборки.
when: Диск занят /var/lib/docker.
steps:
1. Сколько занято: docker system df
2. Безопасно: docker image prune -a --filter "until=168h" (образы старше недели, не используемые).
3. Кэш сборки: docker builder prune --filter "until=168h"
4. Остановленные контейнеры: docker container prune
5. Общая: docker system prune -a. Тома не трогай: флаг --volumes не добавляй без бэкапа.
6. Автоматизируй: cron раз в неделю с фильтром until.
errors:
- docker system prune -a --volumes: удаляются данные базы.
- Чистят перед откатом, когда старый образ нужен.
check:
- docker system df показывает меньше.
- Все нужные контейнеры работают.

### healthcheck-контейнера
name: Healthcheck контейнера
keys: healthcheck, docker healthcheck, unhealthy, проверка живости, health endpoint, restart policy
desc: Проверка, что приложение внутри контейнера действительно отвечает.
when: Контейнер «running», а сайт не работает; нужен корректный порядок запуска.
steps:
1. В API сделай GET /health: быстрый ответ 200 без тяжёлых запросов.
2. В Dockerfile: HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD curl -fs http://localhost:8000/health || exit 1
3. В compose: healthcheck: test: ["CMD","curl","-fs","http://localhost:8000/health"], interval: 30s.
4. Для Postgres: test: ["CMD-SHELL","pg_isready -U app"].
errors:
- В образе нет curl: проверка всегда падает.
- Проверка стучится во внешний сервис: ложные срабатывания.
check:
- docker ps показывает healthy.
- Остановка базы переводит статус в unhealthy.

### контейнер-падает-порядок-разбора
name: Контейнер падает: порядок разбора
keys: контейнер падает, exited, restarting, exit code 137, 139, crashloop, контейнер сразу завершается, docker ps -a
desc: Быстрая диагностика контейнера, который стартует и тут же умирает.
when: docker ps показывает Exited или Restarting.
steps:
1. Список: docker ps -a; код выхода: docker inspect -f '{{.State.ExitCode}}' app
2. Логи: docker logs --tail 100 app. Чаще всего причина в последних строках.
3. Коды: 1 ошибка приложения, 126/127 нет файла или права, 137 убит (OOM или kill), 139 segfault.
4. OOM: docker inspect -f '{{.State.OOMKilled}}' app, true значит не хватает памяти.
errors:
- CMD запускает фоновый процесс и сразу выходит.
- Нет файла из-за .dockerignore или неверного WORKDIR.
- Порт занят другим процессом на хосте.
check:
- Контейнер живёт в статусе Up больше минуты.
- Причина найдена в логах и исправлена в образе, а не руками.

### nginx-обратный-прокси
name: Nginx как обратный прокси
keys: nginx, reverse proxy, proxy_pass, обратный прокси, nginx конфиг, server block, nginx -t, проксировать на приложение
desc: Nginx принимает запросы на 80/443 и передаёт приложению на локальном порту.
when: Приложение на порту 8000 нужно открыть на домене.
steps:
1. Файл /etc/nginx/sites-available/app: server { listen 80; server_name example.com; location / { proxy_pass http://127.0.0.1:8000; } }
2. Заголовки: proxy_set_header Host $host; X-Real-IP $remote_addr; X-Forwarded-Proto $scheme;
3. Включи: ln -s /etc/nginx/sites-available/app /etc/nginx/sites-enabled/
4. Проверка и применение: sudo nginx -t && sudo systemctl reload nginx
errors:
- reload без nginx -t: ошибка в конфиге роняет всё.
- Нет Host и X-Forwarded-Proto: приложение строит неверные ссылки.
check:
- curl -I http://example.com отвечает от приложения.
- В error.log нет новых ошибок.

### nginx-раздача-статики-и-spa
name: Nginx: раздача статики и SPA
keys: nginx статика, root, try_files, spa, index.html, 404 на обновлении страницы, front end деплой, alias
desc: Раздавать собранный сайт и файлы напрямую, без приложения.
when: Деплоишь React/Vite-сайт или каталог media.
steps:
1. Сайт: location / { root /var/www/site/dist; try_files $uri $uri/ /index.html; }
2. try_files /index.html нужен для SPA, иначе обновление страницы /about даёт 404.
3. Статика с кэшем: location /assets/ { expires 30d; add_header Cache-Control "public, immutable"; }
4. API отдельно: location /api/ { proxy_pass http://127.0.0.1:8000; }
5. Права: nginx (www-data) должен читать файлы и заходить в каждую папку пути.
errors:
- root в location и alias перепутаны: путь склеивается неверно.
- Файлы в /root или /home без прав: 403.
check:
- Обновление страницы /about открывает сайт, а не 404.
- Файл из assets отдаётся с заголовком Cache-Control.

### https-certbot-lets-encrypt
name: HTTPS: certbot и Let's Encrypt
keys: https, ssl, certbot, let's encrypt, сертификат, tls, продлить сертификат, redirect на https, не защищено
desc: Бесплатный сертификат с автопродлением.
when: Сайт на домене открывается по http.
steps:
1. Домен (A-запись) уже указывает на сервер, порты 80 и 443 открыты.
2. Установка: sudo apt install certbot python3-certbot-nginx
3. Выпуск: sudo certbot --nginx -d example.com -d www.example.com
4. Автопродление: sudo certbot renew --dry-run (таймер certbot.timer создаётся сам).
5. Проверь редирект с http на https и заголовок HSTS позже, когда всё стабильно.
errors:
- DNS ещё не обновился: проверка домена падает.
- Закрыт порт 80: валидация не проходит.
- Лимит выпусков: не повторяй выпуск десятки раз, тестируй с --dry-run.
check:
- curl -I https://example.com возвращает 200 без ошибок сертификата.
- certbot certificates показывает дату окончания.

### сжатие-gzip-brotli-в-nginx
name: Сжатие gzip и brotli в nginx
keys: gzip, brotli, сжатие, nginx gzip on, ускорить загрузку, content-encoding, размер ответа
desc: Сжимать текстовые ответы на 60–80% для быстрой загрузки.
when: Сайт отдаёт большие js, css, json.
steps:
1. В http или server: gzip on; gzip_comp_level 5; gzip_min_length 1024; gzip_vary on;
2. Типы: gzip_types text/css application/javascript application/json image/svg+xml;
3. HTML сжимается по умолчанию, картинки jpg/png/webp/mp4 сжимать не нужно.
4. Brotli: модуль ngx_brotli (пакет libnginx-mod-http-brotli-filter): brotli on; brotli_comp_level 5; даёт ещё 15–20% меньше.
5. Проверь: curl -sI -H "Accept-Encoding: gzip" https://site/app.js
errors:
- Сжимают уже сжатые jpg, mp4: впустую нагрузка CPU.
- comp_level 9: почти нет выигрыша, много CPU.
check:
- Заголовок content-encoding: gzip (или br) в ответе.
- Размер передачи app.js в DevTools Network упал в 3 и более раза.

### кэш-в-nginx-заголовки-и-proxy-cache
name: Кэш в nginx: заголовки и proxy_cache
keys: nginx кэш, cache-control, proxy_cache, expires, etag, кэширование статики, сбросить кэш
desc: Кэш в браузере для файлов с хешем и кэш ответов API в nginx.
when: Сайт грузится медленно повторно или API перегружено одинаковыми запросами.
steps:
1. Файлы с хешем в имени (app.3f2a.js): Cache-Control "public, max-age=31536000, immutable".
2. index.html: Cache-Control "no-cache", чтобы новая версия подтягивалась.
3. Кэш прокси: proxy_cache_path /var/cache/nginx keys_zone=api:10m max_size=1g inactive=10m;
4. В location: proxy_cache api; proxy_cache_valid 200 30s; proxy_cache_key $scheme$host$request_uri;
errors:
- Долгий кэш на index.html: пользователи не видят обновлений.
- Кэш ответов с cookie: чужие данные показываются другим.
check:
- Второй запрос возвращает X-Cache: HIT.
- После деплоя новая версия открывается без жёсткого обновления.

### лимиты-nginx-размер-и-частота
name: Лимиты в nginx: размер и частота запросов
keys: limit_req, client_max_body_size, 413, rate limit nginx, ограничить запросы, таймауты nginx, слишком большой файл
desc: Ограничить размер загрузки и число запросов с одного IP.
when: Ошибка 413 при загрузке файла, или нужно защитить логин от перебора.
steps:
1. Размер тела: client_max_body_size 20m; (по умолчанию 1 МБ, отсюда 413).
2. Зона частоты (в http): limit_req_zone $binary_remote_addr zone=login:10m rate=5r/m;
3. В location /login: limit_req zone=login burst=5 nodelay; limit_req_status 429;
4. Одновременные соединения: limit_conn_zone $binary_remote_addr zone=addr:10m; limit_conn addr 20;
errors:
- Лимит на IP, а пользователи за общим NAT.
- client_max_body_size только в nginx, а приложение режет меньше.
check:
- Файл 15 МБ загружается, 25 МБ даёт 413.
- 10 быстрых запросов на /login дают 429.

### nginx-502-503-504-разбор
name: Nginx 502, 503, 504: разбор
keys: 502 bad gateway, 504 gateway timeout, 503, nginx ошибка, upstream, connect() failed, proxy_read_timeout
desc: Что означает каждая ошибка и где искать причину.
when: Сайт отвечает 502, 503 или 504.
steps:
1. Лог: sudo tail -n 50 /var/log/nginx/error.log; там причина: connect() failed (111) или upstream timed out.
2. 502 (111 Connection refused): приложение не слушает порт. systemctl status app; ss -tlnp | grep 8000
3. 502 «upstream prematurely closed»: приложение упало на запросе; смотри его логи.
4. 504: приложение отвечает дольше proxy_read_timeout (по умолчанию 60 с). Сначала ищи медленный запрос; потом увеличивай таймаут.
errors:
- Поднимают таймаут до 600 с вместо поиска медленного запроса.
- Смотрят access.log и не смотрят error.log.
check:
- curl -I http://127.0.0.1:8000 напрямую отвечает.
- После исправления error.log чист.

### github-actions-тесты-на-каждый-push
name: GitHub Actions: тесты на каждый push
keys: github actions, ci, workflow, .github/workflows, автотесты, запуск тестов, continuous integration, pull request проверка
desc: Файл workflow, который гоняет тесты при каждом push и pull request.
when: Хочешь, чтобы сломанный код не попадал в main.
steps:
1. Файл .github/workflows/ci.yml: name: CI; on: [push, pull_request]
2. jobs: test: runs-on: ubuntu-latest
3. steps: actions/checkout@v4; actions/setup-python@v5 с python-version: "3.12"; run: pip install -r requirements.txt; run: pytest -q
4. Для Node: actions/setup-node@v4 с node-version: 22; npm ci; npm test.
errors:
- Версии actions не закреплены: сборка ломается в неудобный момент.
- Тесты зависят от локальной базы: подними сервис services: postgres в job.
check:
- Зелёная галочка у коммита.
- Намеренно сломанный тест краснит проверку.

### github-actions-сборка-и-публикация-образа
name: GitHub Actions: сборка и push Docker-образа
keys: docker build action, ghcr, github container registry, push образ, build-push-action, теги образа, registry
desc: CI собирает образ и кладёт его в реестр для деплоя.
when: Деплой должен брать готовый образ, а не собирать на сервере.
steps:
1. Права job: permissions: contents: read, packages: write
2. Вход: docker/login-action@v3 с registry: ghcr.io, username: ${{ github.actor }}, password: ${{ secrets.GITHUB_TOKEN }}
3. Сборка: docker/build-push-action@v6 с push: true и tags: ghcr.io/${{ github.repository }}:${{ github.sha }}
4. Кэш слоёв: cache-from: type=gha и cache-to: type=gha,mode=max
5. Тег — хеш коммита: по нему всегда видно, что запущено, и можно откатиться.
errors:
- Один тег latest: не откатиться.
- Нет packages: write: push падает с 403.
check:
- Образ виден в разделе Packages репозитория.
- Тег совпадает с хешем коммита.

### деплой-по-ssh-из-github-actions
name: GitHub Actions: деплой на сервер по SSH
keys: деплой по ssh, github actions deploy, appleboy ssh, ssh action, автодеплой, push to deploy, rsync деплой
desc: После успешных тестов CI заходит на сервер и обновляет приложение.
when: Хочешь деплоить пушем в main.
steps:
1. Создай отдельный ключ без пароля: ssh-keygen -t ed25519 -f deploy_key; публичную часть добавь на сервер пользователю deploy.
2. Приватную часть положи в Settings → Secrets and variables → Actions → SERVER_SSH_KEY; также SERVER_HOST, SERVER_USER.
3. Шаг: ssh -i key $USER@$HOST "cd /srv/app && git pull && docker compose up -d --build".
4. Добавь known_hosts: ssh-keyscan $HOST >> ~/.ssh/known_hosts, не отключай проверку хоста.
errors:
- Деплой-ключ с доступом ко всему серверу.
- Секрет вывели в лог через echo.
check:
- Пуш в main: сайт обновился, в Actions зелёный деплой.
- Пуш с падающими тестами сайт не меняет.

### секреты-в-github-actions
name: Секреты в GitHub Actions
keys: secrets, github secrets, env в actions, токен в ci, environment, masked, утечка секрета в логе
desc: Как передать ключи в CI и не показать их в логах.
when: Workflow нужен пароль, токен или ключ.
steps:
1. Settings → Secrets and variables → Actions → New repository secret.
2. Использование: env: API_KEY: ${{ secrets.API_KEY }} и только в шаге, где нужно.
3. Для продакшена заведи Environment production: секреты и ручное подтверждение (Required reviewers).
4. Для pull request из форков секреты не передаются: это защита.
5. Права токена: permissions: contents: read; расширяй точечно.
errors:
- echo $SECRET или set -x в шаге.
- Секреты в файле workflow, закоммиченном в репозиторий.
- Один токен с максимальными правами на все проекты.
check:
- В логе вместо значений стоят ***.
- Production-секреты видны только job с этим Environment.

### кэш-зависимостей-в-ci
name: Кэш зависимостей в CI
keys: кэш ci, ускорить github actions, cache pip, cache npm, actions/cache, медленный ci, build cache
desc: Не качать пакеты заново на каждом запуске: CI станет быстрее в 2–5 раз.
when: Workflow идёт дольше 3–5 минут из-за установки зависимостей.
steps:
1. Для setup-python: with: cache: pip; для setup-node: with: cache: npm.
2. Свой кэш: actions/cache@v4 с path: ~/.cache/pip и key: pip-${{ hashFiles('requirements.txt') }}
3. restore-keys: pip- — запасной ключ, если точного нет.
4. Docker-слои: cache-from/cache-to type=gha.
5. Параллель: разные job для линтера, тестов и сборки, чтобы шли одновременно.
6. Смотри время шагов в логе Actions.
errors:
- Ключ без hashFiles: кэш не обновляется.
- В кэш попал venv с жёстким путём.
check:
- Шаг установки на повторе занимает секунды.
- Общее время workflow упало.

### деплой-без-простоя-и-откат
name: Деплой без простоя и откат
keys: zero downtime, деплой без простоя, откат релиза, rollback, blue green, rolling, быстрый откат, релиз на сервере
desc: Выкатить новую версию так, чтобы пользователи не заметили, и вернуть старую за минуту.
when: Каждый релиз на проде.
steps:
1. Образы с тегом коммита: app:abc123. Запоминай предыдущий тег.
2. Подними новую версию рядом на другом порту (8001), проверь /health.
3. Переключи proxy_pass на новый порт и nginx -s reload; старую остановить через 30–60 секунд.
4. Откат: вернуть прежний порт или тег и reload; хватает минуты.
errors:
- Деплой в пик с остановкой сервиса.
- Миграция удаляет столбец, нужный старой версии.
- Нет сохранённого предыдущего образа.
check:
- Во время деплоя непрерывный curl на сайт не показывает ошибок.
- Откат проверен заранее, а не в аварии.

### переменные-окружения-и-секреты-на-сервере
name: Переменные окружения и секреты на сервере
keys: .env, переменные окружения, secrets, env file, environment, ключи на сервере, конфигурация 12 factor, systemd environmentfile
desc: Где хранить настройки и пароли приложения на сервере.
when: Настраиваешь деплой или перенос ключей.
steps:
1. Настройки в окружении, не в коде: os.environ["DB_URL"]. Три окружения: dev, staging, prod, разные значения.
2. Файл /srv/app/.env: chmod 600, владелец пользователь приложения; в .gitignore.
3. В репозитории только .env.example без значений.
4. Подключение: systemd EnvironmentFile=, compose env_file:.
5. Скрой из истории: не вводи секреты в команду (попадут в history), читай через read -s.
errors:
- .env в git или в образе Docker.
- Один и тот же ключ на dev и prod.
- Пароль в аргументах команды: виден в ps.
check:
- git ls-files не содержит .env.
- Ключ prod не работает на dev.

### проверка-uptime-и-алерты
name: Проверка uptime и алерты
keys: uptime, мониторинг сайта, uptime kuma, пинг сайта, алерт в телеграм, сайт упал, healthchecks.io, уведомление
desc: Узнавать о падении сайта раньше пользователей.
when: Хочешь знать о проблеме за минуты, а не из жалобы.
steps:
1. Бесплатные внешние: UptimeRobot (50 мониторов, проверка раз в 5 минут) или Better Stack.
2. Своё: Uptime Kuma в Docker: docker run -d -p 3001:3001 -v kuma:/app/data louislam/uptime-kuma:1 (держи на другом сервере).
3. Проверяй не главную, а /health с проверкой базы; интервал 1–5 минут.
4. Уведомления в Telegram: бот через @BotFather, chat id в настройке уведомлений.
errors:
- Мониторинг на том же сервере, который падает.
- Алертов слишком много: все игнорируют.
- Нет проверки срока SSL.
check:
- Остановка приложения дала уведомление в течение 5 минут.
- Есть монитор срока сертификата за 14 дней.

### метрики-сервера-и-дашборд
name: Метрики сервера: CPU, память, диск
keys: метрики, grafana, prometheus, node exporter, netdata, мониторинг сервера, график cpu, нагрузка
desc: Графики нагрузки, чтобы видеть тренды и причину тормозов.
when: Нужно понять, когда и почему сервер перегружен.
steps:
1. Быстрый старт: Netdata (бесплатный): bash <(curl -SsL https://get.netdata.cloud/kickstart.sh); порт 19999 закрой за прокси с паролем или туннелем.
2. Серьёзнее: Prometheus + node_exporter + Grafana (дашборд 1860 Node Exporter Full).
3. Следи за 4 числами: CPU (устойчиво выше 80%), память available (ниже 10%), диск (выше 85%), load average выше числа ядер.
4. Алерты на диск, память и 5xx в nginx.
errors:
- Панель открыта в интернет без пароля.
- Смотрят среднее время ответа, а не p95.
- Нет алерта на диск: узнают, когда он полон.
check:
- Есть график за последние 24 часа по 4 метрикам.
- Тестовый алерт приходит.

### резервные-копии-сервера-и-восстановление
name: Резервные копии сервера и проверка восстановления
keys: бэкап сервера, restic, borg, rclone, резервная копия vps, снапшот, восстановить сервер, правило 3-2-1
desc: Что копировать с сервера, куда и как убедиться, что копия работает.
when: Любой сервер с важными данными.
steps:
1. Что копировать: база (pg_dump), загруженные файлы, .env, конфиги nginx и systemd, compose-файлы.
2. Инструмент: restic backup /srv/data /etc/nginx --repo s3:... (шифрование и дедупликация) или rclone sync.
3. Расписание: cron раз в сутки в 03:00; храни 7 дневных, 4 недельных, 6 месячных (restic forget --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --prune).
4. Копия вне сервера и вне провайдера: S3, Backblaze B2, другой VPS.
errors:
- Копия на том же диске.
- Никогда не проверяли восстановление.
check:
- restic snapshots показывает свежий снимок за последние сутки.
- Тестовое восстановление открывается.

### днс-записи-домена
name: DNS-записи домена: A, CNAME, MX, TXT
keys: dns, a запись, cname, mx, txt, dns записи, домен не открывается, ttl, привязать домен к серверу, dig
desc: Какие записи нужны, чтобы домен вёл на сервер, и как проверить.
when: Подключаешь домен к VPS или подтверждаешь почту.
steps:
1. A: example.com → IPv4 сервера; AAAA — для IPv6 (если нет IPv6 на сервере, не добавляй).
2. www: CNAME www → example.com.
3. Почта: MX на сервис почты, TXT с SPF (v=spf1 include:... ~all) и DKIM по инструкции провайдера.
4. Подтверждение владения: TXT-запись с кодом от сервиса.
5. TTL 300 перед переездом, потом 3600. Изменения доходят от минут до 24 часов.
errors:
- CNAME на корне домена (apex) там, где он не поддерживается.
- Старая AAAA-запись ведёт на прежний сервер.
- Меняют записи, не снизив TTL заранее.
check:
- dig возвращает IP нового сервера с нескольких резолверов.
- Сайт открывается по домену и www.

### сервер-тормозит-порядок-разбора
name: Сервер тормозит: порядок разбора
keys: сервер тормозит, высокая нагрузка, сайт медленный, load average, iowait, диагностика сервера, vmstat, perf
desc: Пять проверок по порядку, чтобы найти причину за 10 минут.
when: Сайт отвечает медленно или SSH еле двигается.
steps:
1. uptime: load average сравни с nproc.
2. Память: free -h, available; следы OOM: journalctl -k | grep -i kill.
3. Диск: df -h и df -i; iostat -x 1 (или vmstat 1): wa выше 20% значит ждёт диск.
4. Процессы: top, сортировка по CPU и памяти; ps aux --sort=-%cpu | head
5. Сеть и сервисы: ss -s, логи nginx (много 5xx, один IP-спам), медленные запросы базы.
errors:
- Перезагружают сервер, не посмотрев причину: следы пропадают.
- Увеличивают тариф, не найдя утечку или медленный запрос.
- Смотрят только CPU, а упор в диск.
check:
- Найден один конкретный виновник (процесс, запрос, диск, IP).
- Время ответа вернулось к норме и держится.

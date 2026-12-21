# область: DevOps и серверы

### linux-навигация-и-права-chmod-chown
name: Linux: навигация и права файлов
keys: chmod, chown, ls -l, права доступа, cd, linux команды, permissions
desc: Понимаешь, кто может читать и запускать файл.
when: Permission denied или нужно настроить доступ.
steps:
1. Навигация: `pwd`, `ls -la`, `cd /var/www`, `cd ~`, `cd ..`.
2. `ls -l` показывает `-rwxr-xr--`: владелец, группа, остальные (r=4, w=2, x=1).
3. Сделать скрипт запускаемым: `chmod +x run.sh`.
4. Числами: `chmod 640 file` (владелец читает и пишет, группа читает).
5. Сменить владельца: `sudo chown -R user:group /var/www/site`.
6. Секретные файлы (ключи, .env): `chmod 600`.
errors:
- `chmod 777` «чтобы заработало»: дыра; найди нужного владельца.
- `chown -R` не в той папке: проверь путь перед запуском, команда с sudo.
check:
- `ls -l` показывает нужные права и владельца.

### linux-пользователи-и-sudo
name: Linux: пользователи и sudo
keys: adduser, sudo, usermod, пользователь linux, группа sudo, root
desc: Отдельный пользователь с правами администратора вместо root.
when: Настраиваешь доступ на сервере.
steps:
1. `sudo adduser Owner`.
2. `sudo usermod -aG sudo Owner` (Ubuntu/Debian).
3. SSH-ключ: `ssh-copy-id Owner@host` с твоего компьютера.
4. Проверка в новой сессии: `sudo whoami` даёт `root`; `groups Owner`.
5. Потом в `/etc/ssh/sshd_config`: `PermitRootLogin no`, `sudo systemctl reload ssh` (старую сессию не закрывай до проверки).
6. Удалить: `sudo deluser --remove-home Owner`.
errors:
- Без `-a` в `usermod -aG`: пользователь потеряет другие группы.
- Работа под root и закрыл сессию до проверки входа: потеря доступа.
check:
- `sudo whoami` под новым пользователем даёт `root`.
- Вход по ключу работает, root по ssh закрыт.

### apt-пакеты-на-ubuntu-и-debian
name: Пакеты через apt
keys: apt, apt install, apt update, upgrade, установка пакетов ubuntu, dpkg
desc: Устанавливаешь и обновляешь программы на сервере.
when: Нужна утилита или обновление системы.
steps:
1. `sudo apt update`, затем `sudo apt install -y nginx`.
2. Обновить: `apt list --upgradable`, `sudo apt upgrade`.
3. Найти: `apt search имя`; версия: `apt policy nginx`; файлы: `dpkg -L nginx`.
4. Заморозить версию: `sudo apt-mark hold имя`.
5. Удалить: `sudo apt remove имя`; с конфигами `sudo apt purge имя`; лишнее `sudo apt autoremove`.
6. Автоматические обновления безопасности: `sudo apt install unattended-upgrades`.
errors:
- «Could not get lock»: другой apt работает; жди, смотри `sudo lsof /var/lib/dpkg/lock-frontend`, lock не удаляй.
- Пакет не найден: сначала `apt update`.
check:
- `dpkg -l | grep имя` показывает пакет.
- `systemctl status nginx` active.

### systemd-сервис-unit-файл
name: systemd: свой сервис с автозапуском
keys: systemd, unit файл, systemctl, enable, автозапуск, service
desc: Приложение стартует само и перезапускается при сбое.
when: Запускаешь свой бот или API на сервере.
steps:
1. Создай `/etc/systemd/system/myapp.service` (sudo).
2. Внутри `[Unit] Description=My app`, `[Service] User=Owner`, `WorkingDirectory=/opt/myapp`, `ExecStart=/opt/myapp/venv/bin/python app.py`, `Restart=always`, `[Install] WantedBy=multi-user.target`.
3. `sudo systemctl daemon-reload`.
4. `sudo systemctl enable --now myapp`.
5. Статус: `systemctl status myapp`; перезапуск: `sudo systemctl restart myapp`.
6. Секреты клади в `EnvironmentFile=` с правами 600.
errors:
- Сервис сразу падает: смотри `journalctl -u myapp -n 50`; в ExecStart нужны полные пути.
- Правка unit без `daemon-reload` не действует.
check:
- После `reboot` сервис в статусе active (running).

### логи-journalctl
name: Логи: journalctl и файлы
keys: journalctl, логи, tail -f, /var/log, systemd logs, посмотреть ошибки
desc: Быстро находишь причину сбоя в логах.
when: Сервис упал или ведёт себя странно.
steps:
1. Логи сервиса: `journalctl -u myapp -n 100`.
2. В реальном времени: `journalctl -u myapp -f`.
3. За период: `journalctl --since "1 hour ago"`.
4. Только ошибки: `journalctl -p err -b` (с текущей загрузки).
5. Файлы: `tail -f /var/log/nginx/error.log`.
6. Поиск: `grep -i error файл | tail`.
errors:
- Журнал разросся: ограничь `sudo journalctl --vacuum-size=500M`.
- Смотришь не тот unit: проверь имя через `systemctl list-units`.
check:
- Видишь причину ошибки в последних строках лога.

### файрвол-ufw
name: Файрвол ufw
keys: ufw, firewall, открыть порт, фаервол ubuntu, ufw allow
desc: Снаружи доступны только нужные порты.
when: Закрываешь лишнее на сервере.
steps:
1. Сначала разреши SSH: `sudo ufw allow OpenSSH`.
2. Разреши веб: `sudo ufw allow 80,443/tcp`.
3. По умолчанию запрет входящих: `sudo ufw default deny incoming`.
4. Включи: `sudo ufw enable`.
5. Проверка: `sudo ufw status verbose`.
6. Закрыть правило: `sudo ufw delete allow 80/tcp`.
errors:
- Включил до разрешения SSH: потеряешь доступ; чини через консоль хостинга.
- Docker обходит ufw, публикуя порты: биндь на `127.0.0.1:порт`.
check:
- Снаружи отвечают только 22, 80, 443; остальные порты закрыты.

### первичная-настройка-vps
name: Первичная настройка VPS
keys: vps, новый сервер, ssh пароль отключить, unattended-upgrades, настройка сервера
desc: Свежий сервер защищён и готов к работе.
when: Только что купил VPS.
steps:
1. Войди: `ssh root@IP`; создай пользователя `adduser Owner` и дай sudo.
2. С Mac: `ssh-copy-id Owner@IP`, проверь вход по ключу в новой вкладке.
3. В `/etc/ssh/sshd_config`: `PermitRootLogin no`, `PasswordAuthentication no`.
4. Перезапусти: `sudo systemctl restart ssh`.
5. `sudo apt update && sudo apt upgrade`; `sudo apt install unattended-upgrades`.
6. Включи ufw (SSH, 80, 443) и fail2ban.
errors:
- Отключил пароль до проверки ключа: заблокируешь себя; держи вторую сессию открытой.
- Пропустил обновления: сервер взломают через старый пакет.
check:
- Вход по паролю отклоняется, по ключу работает.

### выбор-vps-и-размера
name: Выбор VPS и размера
keys: vps, хостинг, выбрать сервер, hetzner, digitalocean, ram, vds
desc: Понимаешь, какой сервер брать под свою задачу.
when: Выбираешь хостинг для сайта или бота.
steps:
1. Статичный сайт или бот: 1 vCPU, 1–2 ГБ RAM, 20+ ГБ диска.
2. API с базой и Docker: 2 vCPU, 2–4 ГБ.
3. Локальные ИИ-модели на VPS обычно не подходят: нужны GPU и много памяти.
4. Выбери регион ближе к аудитории, сравни трафик и цену у нескольких провайдеров (проверь актуальное).
5. Диск SSD/NVMe, включи снимки или бэкапы.
6. Начни с малого: размер потом можно увеличить.
errors:
- Брать самый дешёвый на 512 МБ: не хватает памяти для Docker.
- Нет бэкапов у провайдера и своих: потеря данных.
check:
- Под нагрузкой RAM использована не больше ~70%.

### docker-основные-команды
name: Docker: основные команды
keys: docker run, docker ps, docker logs, docker exec, остановить контейнер, docker stop
desc: Управляешь контейнерами руками.
when: Запустить, посмотреть или зайти в контейнер.
steps:
1. Запуск: `docker run -d --name web -p 8080:80 nginx`.
2. Список: `docker ps`, все: `docker ps -a`.
3. Логи: `docker logs -f --tail 100 web`.
4. Зайти внутрь: `docker exec -it web sh`.
5. Стоп/старт: `docker stop web`, `docker start web`.
6. Удалить контейнер: `docker rm -f web`; образы: `docker images`.
errors:
- Контейнер сразу завершается: смотри `docker logs`, команда внутри должна работать в foreground.
- Данные пропали после `rm`: храни их в томе.
check:
- `curl localhost:8080` отвечает.

### dockerfile-слои-и-кэш
name: Dockerfile: слои и кэш сборки
keys: dockerfile, слои, кэш docker, multi-stage, dockerignore, ускорить сборку
desc: Образ собирается быстро и получается небольшим.
when: Сборка долгая или образ огромный.
steps:
1. Каждая инструкция — слой; порядок: редко меняющееся выше.
2. Сначала копируй зависимости: `COPY requirements.txt .`, `RUN pip install -r requirements.txt`, потом `COPY . .`.
3. Подходящая база: `python:3.12-slim`.
4. Добавь `.dockerignore`: `.git`, `venv`, `.env`, `__pycache__`.
5. Multi-stage: собери в одном этапе, копируй результат в чистый.
6. Объединяй `RUN` и чисти кэш apt в той же команде.
errors:
- `COPY . .` первой: кэш ломается на каждой правке кода.
- `.env` попал в образ: добавь в `.dockerignore`.
check:
- Повторная сборка занимает секунды, `docker images` показывает разумный размер.

### docker-compose-сервис-с-базой
name: docker compose: сервис с базой
keys: docker compose, compose.yaml, postgres, depends_on, healthcheck, yml
desc: Приложение и база запускаются одной командой.
when: Нужно поднять API вместе с БД.
steps:
1. Создай `compose.yaml` с сервисами `app` и `db`.
2. `db`: `image: postgres:16`, `environment: POSTGRES_PASSWORD_FILE` или значения из `.env`, `volumes: - dbdata:/var/lib/postgresql/data`.
3. `app`: `build: .`, `env_file: .env`, `depends_on: db`, `ports: ["127.0.0.1:8000:8000"]`.
4. В конце объяви `volumes: dbdata:`.
5. Запуск: `docker compose up -d --build`.
6. Логи: `docker compose logs -f app`; стоп: `docker compose down` (без `-v`).
errors:
- Приложение стартует раньше базы: добавь healthcheck и `condition: service_healthy`.
- `down -v` удалит том с данными.
check:
- `docker compose ps` показывает оба сервиса healthy/running.

### docker-тома-и-данные
name: Docker: тома и данные
keys: volume, том docker, bind mount, данные контейнера, backup volume
desc: Данные переживают пересоздание контейнера.
when: Не хочешь терять базу или загрузки.
steps:
1. Именованный том: `docker run -v dbdata:/var/lib/postgresql/data postgres:16`.
2. Bind mount папки: `-v $(pwd)/data:/app/data`.
3. Список: `docker volume ls`; детали: `docker volume inspect dbdata`.
4. Копия: `docker run --rm -v dbdata:/d -v $(pwd):/b alpine tar czf /b/db.tgz -C /d .`.
5. Для баз лучше дамп: `pg_dump`.
6. Права на bind mount должны совпадать с пользователем в контейнере.
errors:
- Данные внутри контейнера без тома пропадут при `docker rm`.
- Permission denied на bind mount: проверь владельца папки.
check:
- Пересоздай контейнер: данные на месте.

### docker-сети-и-порты
name: Docker: сети и порты
keys: docker network, -p, expose, порты docker, 127.0.0.1, bridge
desc: Контейнеры общаются между собой, наружу выходит только нужное.
when: Сервисы не видят друг друга или порт открыт всем.
steps:
1. `-p 8080:80` — порт хоста:контейнера.
2. Только локально: `-p 127.0.0.1:8080:80`.
3. В compose сервисы видят друг друга по имени: `db:5432`.
4. Свою сеть: `docker network create mynet`, `--network mynet`.
5. Базы наружу не публикуй: убери `ports` у `db`.
6. Проверка: `docker port имя`, `ss -tlnp`.
errors:
- `-p 5432:5432` открывает базу в интернет и обходит ufw: биндь на 127.0.0.1.
- В контейнере `localhost` — это он сам, а не хост: используй имя сервиса.
check:
- Снаружи доступен только порт веб-сервера.

### docker-очистка-места-prune
name: Docker: очистка места
keys: docker prune, docker system df, очистить docker, нет места, dangling
desc: Освобождаешь диск от старых образов и кэша.
when: Диск забит образами Docker.
steps:
1. Сколько занято: `docker system df` (подробно `-v`).
2. Висячие образы: `docker image prune`; старые: `docker image prune -a --filter "until=168h"`.
3. Остановленные контейнеры: `docker container prune`.
4. Кэш сборки: `docker builder prune` (или `--keep-storage 5GB`).
5. Всё неиспользуемое: `docker system prune -a` (без томов).
6. Тома: `docker volume ls -f dangling=true`; `docker volume prune` удаляет данные.
7. Логи контейнеров: в `/etc/docker/daemon.json` `log-opts` `max-size` `10m`, `max-file` `3`.
errors:
- `volume prune` на проде: можно потерять базу.
- `prune -a` при остановленных нужных сервисах: образы придётся качать заново.
check:
- `df -h` показывает освободившееся место.
- `docker ps` сервисы работают.

### nginx-reverse-proxy
name: nginx: reverse proxy
keys: nginx, proxy_pass, reverse proxy, server_name, websocket, обратный прокси
desc: Домен ведёт на приложение на локальном порту.
when: API работает на порту 8000, нужен домен.
steps:
1. Файл `/etc/nginx/sites-available/app`.
2. `server { listen 80; server_name example.com; location / { proxy_pass http://127.0.0.1:8000; } }`.
3. Добавь заголовки: `proxy_set_header Host $host;`, `X-Real-IP $remote_addr;`, `X-Forwarded-Proto $scheme;`.
4. Для WebSocket: `proxy_http_version 1.1; proxy_set_header Upgrade $http_upgrade; proxy_set_header Connection "upgrade";`.
5. Включи: `sudo ln -s ... /etc/nginx/sites-enabled/`.
6. `sudo nginx -t && sudo systemctl reload nginx`.
errors:
- 502 Bad Gateway: приложение не запущено или порт другой.
- Забыл `nginx -t`: сломаешь всё из-за опечатки.
check:
- `curl -I http://example.com` отвечает приложением.

### nginx-статика-и-кэш
name: nginx: статика и кэш
keys: nginx static, expires, cache-control, root, try_files, статика
desc: Файлы сайта отдаются быстро с кэшем.
when: Сайт — набор файлов или нужна быстрая отдача.
steps:
1. `root /var/www/site; index index.html;`.
2. SPA: `location / { try_files $uri /index.html; }`.
3. Кэш статики: `location ~* \.(css|js|png|jpg|webp|woff2)$ { expires 30d; add_header Cache-Control "public"; }`.
4. HTML не кэшируй надолго.
5. Для файлов с хэшем в имени можно `immutable`.
6. Проверка: `sudo nginx -t && sudo systemctl reload nginx`.
errors:
- 403: у nginx нет прав на папку; проверь `chmod` и владельца.
- После деплоя видят старую версию: кэш слишком долгий для неименованных файлов.
check:
- В `curl -I` у css видны `Cache-Control` и `Expires`.

### nginx-gzip-brotli
name: nginx: сжатие gzip и brotli
keys: gzip, brotli, сжатие, nginx gzip on, ускорить сайт
desc: Текстовые файлы передаются в разы меньше.
when: Хочешь ускорить загрузку сайта.
steps:
1. В `http {}` или `server {}`: `gzip on;`.
2. `gzip_types text/css application/javascript application/json image/svg+xml;`.
3. `gzip_min_length 1024; gzip_comp_level 5;`.
4. Картинки jpg/png/webp уже сжаты — не включай для них.
5. Brotli — отдельный модуль nginx (нужен пакет/сборка); проверь, доступен ли на твоём сервере, либо дай это сделать Cloudflare.
6. Проверка: `curl -H "Accept-Encoding: gzip" -I https://site/app.js`.
errors:
- Заголовка `Content-Encoding` нет: тип файла не в `gzip_types`.
- Слишком высокий уровень сжатия грузит CPU.
check:
- В ответе есть `Content-Encoding: gzip`.

### nginx-лимиты-запросов
name: nginx: лимиты запросов
keys: limit_req, rate limit, nginx лимит, client_max_body_size, защита от флуда
desc: Сервер не падает от потока запросов.
when: API получает слишком много запросов с одного адреса.
steps:
1. В `http {}`: `limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;`.
2. В `location /api/`: `limit_req zone=api burst=20 nodelay;`.
3. Свой код ответа: `limit_req_status 429;`.
4. Размер загрузки: `client_max_body_size 10m;`.
5. Подключений: `limit_conn_zone` и `limit_conn`.
6. Если за Cloudflare, адрес клиента берётся из реального IP (модуль realip), иначе лимит бьёт по прокси.
errors:
- Лимит слишком жёсткий: ломаются обычные пользователи; смотри логи 429.
- За прокси все запросы с одного IP.
check:
- Серия быстрых `curl` даёт 429 после лимита.

### https-certbot-продление
name: HTTPS: certbot и продление
keys: certbot, let's encrypt, ssl, https сертификат, renew, продление сертификата
desc: Бесплатный сертификат, который продлевается сам.
when: Нужен HTTPS для домена на nginx.
steps:
1. Домен должен указывать на сервер (A-запись), порты 80 и 443 открыты.
2. `sudo apt install certbot python3-certbot-nginx`.
3. `sudo certbot --nginx -d example.com -d www.example.com`.
4. Выбери редирект на HTTPS.
5. Проверка продления: `sudo certbot renew --dry-run`.
6. Таймер проверь: `systemctl list-timers | grep certbot`.
errors:
- Ошибка проверки: DNS не обновился или порт 80 закрыт.
- Сертификат истёк: продление не работало; смотри `journalctl -u certbot`.
check:
- `curl -I https://example.com` отвечает, срок видно в браузере.

### домен-и-dns-записи
name: Домен и DNS-записи
keys: dns, a запись, cname, mx, txt, ttl, домен привязать
desc: Понимаешь, какие записи нужны для сайта и почты.
when: Привязываешь домен к серверу.
steps:
1. A: имя → IPv4 сервера (`@` — сам домен).
2. AAAA — то же для IPv6.
3. CNAME: `www` → `example.com` (псевдоним, не для корня на всех DNS).
4. MX — почтовые серверы; TXT — подтверждения (SPF, DKIM, верификация).
5. TTL — время кэша; перед сменой IP временно поставь меньше.
6. Проверка: `dig example.com +short`, `dig TXT example.com`.
errors:
- Сайт не открывается сразу: DNS обновляется до нескольких часов.
- CNAME рядом с другими записями того же имени: так нельзя.
check:
- `dig +short` возвращает IP твоего сервера.

### github-actions-тесты-на-push
name: GitHub Actions: тесты на push
keys: github actions, ci, workflow, yml, тесты на push, автотесты
desc: Тесты запускаются на каждый push автоматически.
when: Хочешь проверку кода без ручного запуска.
steps:
1. Создай `.github/workflows/test.yml`.
2. `on: [push, pull_request]`.
3. `jobs: test: runs-on: ubuntu-latest`.
4. Шаги: `actions/checkout@v4`, `actions/setup-python@v5` с `python-version: "3.12"`.
5. `run: pip install -r requirements.txt`, `run: pytest`.
6. Кэш: `cache: pip` в setup-python.
errors:
- YAML с неверными отступами: ошибка парсинга во вкладке Actions.
- Нужные тесты зависят от секретов: передавай через secrets, не пиши в файл.
check:
- На странице Actions зелёная галочка.

### github-actions-деплой-по-ssh
name: GitHub Actions: сборка и деплой по ssh
keys: деплой github actions, ssh deploy, appleboy, rsync, автодеплой
desc: Пуш в main обновляет сервер.
when: Надоело обновлять сервер руками.
steps:
1. Создай отдельный ключ для деплоя: `ssh-keygen -t ed25519 -f deploy_key -N ""`.
2. Публичную часть добавь на сервер пользователю деплоя в `authorized_keys`.
3. Приватную положи в GitHub → Settings → Secrets как `DEPLOY_KEY`; также `HOST`, `USER`.
4. В workflow после тестов: запись ключа, `ssh user@host "cd /opt/app && git pull && docker compose up -d --build"`.
5. Запускай деплой только `on: push: branches: [main]` и после успешных тестов (`needs: test`).
6. Добавь `known_hosts` сервера (`ssh-keyscan host`), не отключай проверку.
errors:
- Ключ с широкими правами: ограничь пользователя и команды.
- Деплой без тестов: используй `needs`.
check:
- После пуша на сервере новая версия, `docker compose ps` в норме.

### переменные-и-секреты-в-ci
name: Переменные и секреты в CI
keys: secrets, github secrets, env ci, переменные окружения, actions secrets
desc: CI получает пароли и ключи безопасно.
when: Нужен токен или ключ в workflow.
steps:
1. Репозиторий → Settings → Secrets and variables → Actions; из консоли `gh secret set API_KEY`.
2. Secret для ключей, Variable для несекретного (`${{ vars.NAME }}`).
3. Используй: `env: API_KEY: ${{ secrets.API_KEY }}`; в `run:` не вставляй секрет прямо в команду.
4. Свои значения маскируй: `echo "::add-mask::$VALUE"`.
5. Секреты окружения `production`: Settings → Environments → Required reviewers.
6. Минимум прав: `permissions: contents: read`. Из PR от форков секреты не передаются.
errors:
- Секрет закоммичен: сразу замени ключ.
- `pull_request_target` с кодом из PR: секреты утекут.
check:
- Workflow работает, в логах `***` вместо значений.
- `gh secret list` показывает нужные имена.

### резервные-копии-сервера
name: Резервные копии сервера
keys: бэкап, backup, restic, rsync, pg_dump, резервная копия, расписание
desc: Данные можно восстановить после сбоя.
when: На сервере есть важные данные.
steps:
1. Реши, что копировать: БД (дамп), загрузки пользователей, конфиги, `.env`.
2. БД: `pg_dump -Fc db > db.dump`.
3. Куда: другое место, не тот же сервер (объектное хранилище, другой VPS).
4. Инструмент: `restic` — шифрование и дедупликация; или `rsync`.
5. Расписание: cron/systemd timer ежедневно, храни 7 дневных и 4 недельных.
6. Раз в месяц делай тестовое восстановление.
errors:
- Копия лежит на том же диске: умрёт вместе с сервером.
- Копию ни разу не восстанавливали: она может не работать.
check:
- На чистой машине данные удалось восстановить из копии.

### мониторинг-бесплатными-средствами
name: Мониторинг: аптайм, диск и память
keys: мониторинг, uptime kuma, uptimerobot, df -h, free -h, htop, алерт
desc: Узнаёшь о проблеме раньше пользователей.
when: Нужен простой контроль сервера.
steps:
1. Доступность: бесплатный внешний сервис (UptimeRobot, условия проверь) или Uptime Kuma на своём сервере.
2. Проверяй URL `/health` и срок TLS-сертификата.
3. Диск: `df -h`; память: `free -h`; нагрузка: `htop`.
4. Скрипт в cron: если `df` > 85%, отправь сообщение в Telegram-бот.
5. Логи ошибок смотри `journalctl -p err`.
6. Алерты — на телефон, не на почту, которую не читаешь.
errors:
- Мониторинг на том же сервере: при падении сервера молчит; нужна внешняя проверка.
- Слишком много алертов: настрой пороги.
check:
- Остановив сервис нарочно, получаешь уведомление за пару минут.

### разбор-сайт-упал-порядок-проверки
name: «Сайт упал»: порядок проверки
keys: сайт не открывается, 502, 504, сайт упал, диагностика, curl -I
desc: Находишь причину падения за минуты.
when: Сайт недоступен или отдаёт ошибки.
steps:
1. Проверь снаружи: `curl -I https://site` и с другого устройства.
2. DNS: `dig +short site` — верный ли IP.
3. Сервер жив: `ssh` и `uptime`.
4. Диск и память: `df -h`, `free -h`.
5. Сервисы: `systemctl status nginx myapp`; `docker compose ps`.
6. Логи: `journalctl -u nginx -n 50`, `tail /var/log/nginx/error.log`.
7. Последнее изменение: откат релиза, если сломалось после деплоя.
errors:
- Лечить, не посмотрев логи: теряешь время.
- Перезапуск без выяснения причины: проблема вернётся.
check:
- Сайт отвечает 200, причина записана в заметках.

### кончилось-место-на-диске
name: Кончилось место на диске
keys: no space left, df -h, du, диск забит, очистка диска, ncdu
desc: Освобождаешь место и находишь, что его съело.
when: Ошибки «No space left on device».
steps:
1. `df -h` — какая файловая система заполнена; `df -i` — не кончились ли inodes.
2. Найди тяжёлое: `sudo du -xh / --max-depth=2 | sort -h | tail -20` или `ncdu /`.
3. Частые виновники: `/var/log`, Docker, старые бэкапы.
4. Журнал: `sudo journalctl --vacuum-size=200M`.
5. Docker: `docker system df`, `docker image prune`.
6. Apt: `sudo apt clean`.
errors:
- Удалил файл, а место занято: процесс держит его; перезапусти процесс (`lsof | grep deleted`).
- Чистка наугад `rm -rf`: проверь путь, делай по списку.
check:
- `df -h` показывает меньше 80% и сервисы пишут без ошибок.

### процесс-ест-память
name: Процесс ест память
keys: oom, out of memory, htop, ps, утечка памяти, swap, killed
desc: Находишь прожорливый процесс и снижаешь нагрузку.
when: Сервер тормозит или процессы убиваются.
steps:
1. `free -h` и `htop` (сортировка по MEM).
2. `ps aux --sort=-%mem | head`.
3. Была ли смерть от OOM: `journalctl -k | grep -i "out of memory"`.
4. Контейнеры: `docker stats`; ограничь `mem_limit` в compose.
5. Добавь swap как страховку (2 ГБ), но не как решение.
6. Найди причину: утечка, большой кэш, слишком много воркеров — уменьши их.
errors:
- Просто добавить swap: сервер будет тормозить, а не работать.
- Перезапускать по cron вместо поиска утечки — временная мера.
check:
- Память стабильна несколько часов под нагрузкой.

### откат-неудачного-релиза
name: Откат неудачного релиза
keys: откат, rollback, git revert, предыдущая версия, релиз сломался
desc: Быстро вернуть рабочую версию.
when: Новая версия сломала сайт.
steps:
1. Сначала верни работу, потом ищи причину.
2. Docker: держи теги версий (`app:1.4.2`); верни прежний тег и `docker compose up -d`.
3. Git: `git revert <коммит>` и деплой (история сохраняется), не `reset --hard` на общей ветке.
4. Базы: миграции, которые удаляли данные, откатить сложно; делай их обратимыми.
5. Перед каждым релизом дамп БД.
6. Потом разбери причину и добавь тест.
errors:
- Тег `latest`: непонятно, на что откатываться.
- Откат кода без отката схемы БД: приложение ломается.
check:
- Прежняя версия работает, пользователи не видят ошибок.

### zero-downtime-перезапуск-простыми-словами
name: Перезапуск без простоя простыми словами
keys: zero downtime, blue green, graceful reload, без простоя, nginx reload
desc: Обновление без «Сайт недоступен».
when: Не хочешь, чтобы сайт мигал при деплое.
steps:
1. `nginx reload` вместо restart: рабочие процессы дообслуживают запросы.
2. Для приложений: graceful reload (`gunicorn` — сигнал `HUP`), сервис завершает текущие запросы.
3. Blue-green: два экземпляра (порт 8001 и 8002); подними новый, проверь health, переключи nginx upstream, останови старый.
4. Docker: подними новый контейнер рядом и переключи прокси.
5. Миграции БД делай совместимыми с обеими версиями.
6. Для небольшого сайта секундная пауза иногда приемлема — не усложняй зря.
errors:
- Переключил до проверки health: пользователи видят ошибки.
- Несовместимая миграция: старая версия падает.
check:
- Во время деплоя `curl` в цикле не видит ошибок.

### cloudflare-бесплатный-уровень
name: Cloudflare: DNS, прокси и кэш
keys: cloudflare, cdn, прокси, ssl full, кэш cloudflare, ddos
desc: Быстрее сайт и закрытый настоящий IP сервера.
when: Хочешь CDN и базовую защиту бесплатно.
steps:
1. Add a site → домен; у регистратора смени NS на выданные.
2. Записи A/CNAME с оранжевым облаком идут через прокси.
3. SSL/TLS → Overview → Full (strict); на сервере валидный сертификат (SSL/TLS → Origin Server → Create Certificate).
4. SSL/TLS → Edge Certificates → Always Use HTTPS.
5. Кэш: Caching → Cache Rules; после деплоя Caching → Configuration → Purge Everything.
6. ufw: `sudo ufw allow from <диапазон> to any port 443 proto tcp` для списка с cloudflare.com/ips-v4 и ips-v6.
errors:
- Режим Flexible: редирект-петля; ставь Full (strict).
- Закэширован старый файл: Purge Cache.
check:
- `curl -I https://домен` показывает `cf-cache-status`.
- `dig +short домен` даёт IP Cloudflare, не твоего сервера.

### tmux-на-сервере
name: tmux на сервере
keys: tmux, сессия, screen, долгие команды, ssh отвалился
desc: Команды продолжают работать после разрыва ssh.
when: Запускаешь долгую задачу на сервере.
steps:
1. `sudo apt install tmux`.
2. `tmux new -s work` (или `tmux new -As work`: подключиться или создать).
3. Отсоединиться: `Ctrl+b`, затем `d`.
4. Вернуться: `tmux attach -t work`; список `tmux ls`; убить `tmux kill-session -t work`.
5. Окна: `Ctrl+b c` создать, `Ctrl+b n` следующее; панели: `Ctrl+b %` и `Ctrl+b "`.
6. Прокрутка: `Ctrl+b [` (выход `q`); мышь: `set -g mouse on` в `~/.tmux.conf`.
errors:
- Долгая команда без tmux прервалась при разрыве связи.
- Забытые сессии с секретами: закрывай `exit`.
check:
- После выхода из ssh и входа `tmux attach` возвращает работу.
- `tmux ls` показывает сессию.

### типичные-ошибки-первого-сервера
name: Типичные ошибки первого сервера
keys: ошибки новичка, первый сервер, что не так, чек-лист сервера
desc: Не наступаешь на самые частые грабли.
when: Настроил первый VPS.
steps:
1. Root и пароль: в `/etc/ssh/sshd_config` `PasswordAuthentication no`, `PermitRootLogin no`, затем `sudo systemctl reload ssh`.
2. Порты: `sudo ufw allow OpenSSH`, `sudo ufw allow 80,443/tcp`, `sudo ufw enable`; слушающие `ss -tlnp`. Docker обходит ufw: `127.0.0.1:5432:5432`.
3. Бэкапы с проверкой восстановления; мониторинг (Uptime Kuma).
4. Секреты не в git и не в образе Docker.
5. `unattended-upgrades` и `fail2ban`.
6. Swap на малом сервере: `fallocate -l 2G /swapfile`, `chmod 600`, `mkswap`, `swapon`, `/etc/fstab`.
errors:
- Всё руками без записи: веди заметки и скрипты.
- Тестируешь на проде.
check:
- Пройден список: ключи, ufw, бэкап, мониторинг, обновления.
- `ss -tlnp` не показывает базу наружу.

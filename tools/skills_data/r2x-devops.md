# область: DevOps и серверы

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

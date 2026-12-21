# область: бэкенд

### проектирование-rest-api
name: Проектирование REST API
keys: REST, API, эндпоинты, ресурсы, коды ответов, HTTP методы, проектирование API
desc: Понятный API, где URL — существительные, а коды ответов говорят о результате.
when: Перед написанием нового сервиса или когда API стал хаотичным.
steps:
1. Ресурсы во множественном числе: `/videos`, `/videos/42`, `/videos/42/comments`.
2. Методы: GET читает, POST создаёт, PUT заменяет целиком, PATCH меняет часть, DELETE удаляет.
3. Коды: 200 ок, 201 создано (+ заголовок Location), 204 без тела, 400 кривой запрос, 401 нет входа, 403 нет прав, 404 нет объекта, 409 конфликт, 422 не прошла валидация, 429 лимит, 500 ошибка сервера.
4. GET и DELETE идемпотентны: повтор не меняет результат.
5. Версия в пути: `/v1/...`.
6. Фильтры и сортировка — в query: `?status=done&sort=-created_at`.
errors:
- Глаголы в URL: `/getVideos`.
- 200 с текстом «ошибка» внутри.
check:
- Каждый эндпоинт описан в /docs (OpenAPI) с примерами ответов.

### fastapi-сервис-с-нуля
name: FastAPI-сервис с нуля
keys: FastAPI, uvicorn, сервер на Python, api на питоне, быстрый старт, swagger
desc: Работающий API на FastAPI с автодокументацией на /docs.
when: Нужен небольшой HTTP-сервис на Python.
steps:
1. `python3 -m venv venv && source venv/bin/activate`
2. `pip install "fastapi[standard]"`
3. Файл `main.py`: `from fastapi import FastAPI`, `app = FastAPI()`, `@app.get("/health")` и функция, возвращающая `{"ok": True}`.
4. Запуск для разработки: `fastapi dev main.py` (порт 8000, автоперезагрузка).
5. Открой `http://127.0.0.1:8000/docs` — там можно пробовать запросы.
6. Для продакшена: `uvicorn main:app --host 127.0.0.1 --port 8000` за nginx.
errors:
- `--host 0.0.0.0` без файрвола: сервис виден всем.
- Блокирующий код (requests, sleep) в `async def`: вешает весь сервер; делай `def`.
check:
- `curl localhost:8000/health` отдаёт JSON.

### валидация-данных-pydantic
name: Валидация входных данных (Pydantic)
keys: pydantic, валидация, схема запроса, BaseModel, проверка входных данных, 422
desc: Сервис отбрасывает кривые данные до бизнес-логики.
when: Любой эндпоинт, принимающий тело запроса или параметры.
steps:
1. Опиши модель: `class VideoIn(BaseModel)` с полями `title: str = Field(min_length=1, max_length=100)`, `views: int = Field(ge=0)`.
2. Принимай её в эндпоинте: `def create(v: VideoIn)` — FastAPI сам вернёт 422 при ошибке.
3. Отдельная модель для ответа: `response_model=VideoOut`, чтобы не светить пароль и служебные поля.
4. Свои правила: `@field_validator("title")`.
5. Ограничь вложенность и размер списков: `max_length=100`.
6. Enum для фиксированных значений вместо строки.
errors:
- Принимать `dict` без схемы.
- Одна модель на вход и выход: утечка внутренних полей.
check:
- Запрос с пустым title и views=-1 даёт 422 с указанием поля.

### аутентификация-сессии-jwt-пароли
name: Вход: сессии, JWT, хранение паролей
keys: аутентификация, логин, JWT, сессия, cookie, argon2, bcrypt, пароль, токен
desc: Безопасный вход: пароль в хэше, токен с коротким сроком.
when: В сервисе появляются пользователи.
steps:
1. Пароль храни только хэшем: `pip install argon2-cffi`; `PasswordHasher().hash(pw)` и `.verify(hash, pw)`. Запасной вариант — bcrypt.
2. Для сайта проще серверная сессия: случайный id (`secrets.token_urlsafe(32)`) в cookie `HttpOnly; Secure; SameSite=Lax`.
3. Для API/мобилки — JWT (`pip install pyjwt`): access 15 минут, refresh 7–30 дней.
4. Секрет подписи ≥32 байт, из окружения; алгоритм зафиксируй `HS256`.
5. На логин — лимит попыток (5 в минуту).
6. Одинаковый ответ «неверный логин или пароль».
errors:
- MD5/SHA256 вместо argon2/bcrypt.
- JWT в localStorage и срок «навсегда».
check:
- В базе нет открытых паролей; просроченный токен даёт 401.

### авторизация-и-роли
name: Авторизация и роли
keys: роли, права доступа, RBAC, admin, 403, авторизация, доступ к данным
desc: Каждый эндпоинт проверяет, кто и что имеет право делать.
when: Есть больше одного типа пользователей или чужие данные.
steps:
1. Роли минимум: `user`, `admin`; у пользователя поле `role`.
2. Зависимость FastAPI `Depends(require_role("admin"))` на закрытых маршрутах.
3. Проверяй владельца: `if video.owner_id != user.id: raise HTTPException(403)`.
4. Запрет по умолчанию: новый эндпоинт закрыт, пока не открыт явно.
5. Не доверяй полям от клиента (`role`, `owner_id`) — бери из токена.
6. Логируй отказы 403.
errors:
- Проверка только в интерфейсе, а не на сервере.
- Доступ по id без проверки владельца (IDOR).
check:
- Пользователь A на `/videos/<id пользователя B>` получает 403 или 404.

### схема-базы-и-нормализация
name: Схема базы и нормализация
keys: схема базы данных, таблицы, нормализация, внешний ключ, связи, проектирование БД
desc: Таблицы без дублей данных, связанные ключами.
when: Проектируешь хранилище или правишь хаотичную базу.
steps:
1. Одна таблица — одна сущность: `users`, `videos`, `comments`.
2. Первичный ключ `id`; даты `created_at` в UTC.
3. Связь «один ко многим» — внешний ключ `videos.user_id REFERENCES users(id)`.
4. «Многие ко многим» — промежуточная таблица `video_tags(video_id, tag_id)`.
5. Не храни список через запятую в одной ячейке — выноси в таблицу.
6. Ограничения в самой базе: `NOT NULL`, `UNIQUE`, `CHECK (views >= 0)`.
7. Деньги — целое в копейках или `NUMERIC`, не float.
errors:
- Дублировать имя автора в каждой строке.
- Нет внешних ключей: появляются «осиротевшие» записи.
check:
- Изменение названия автора делается в одном месте.

### индексы-и-explain
name: Индексы и EXPLAIN
keys: индекс, EXPLAIN, медленный запрос, оптимизация SQL, seq scan, CREATE INDEX
desc: Медленный запрос ускорен индексом, и это подтверждено планом.
when: Запрос идёт дольше 100 мс или таблица выросла.
steps:
1. Найди запрос: включи лог медленных (`log_min_duration_statement = 200` в PostgreSQL).
2. `EXPLAIN ANALYZE SELECT ...` — ищи `Seq Scan` на большой таблице. В SQLite — `EXPLAIN QUERY PLAN`.
3. Индекс на колонки из `WHERE`/`JOIN`: `CREATE INDEX idx_videos_user ON videos(user_id);`
4. Составной индекс: сначала колонка равенства, потом диапазона.
5. Повтори EXPLAIN: должен быть `Index Scan`.
6. Не больше 3–5 индексов на таблицу: они замедляют запись.
errors:
- Индекс на колонку с 2–3 значениями.
- `WHERE lower(email)=...` не использует обычный индекс.
check:
- Время запроса упало, план показывает Index Scan.

### миграции-alembic
name: Миграции базы (Alembic)
keys: Alembic, миграции, SQLAlchemy, изменить схему, alembic upgrade
desc: Изменения схемы записаны как версии и применяются одной командой.
when: Нужно добавить колонку или таблицу в живую базу.
steps:
1. `pip install alembic`, затем `alembic init migrations`.
2. В `alembic.ini` укажи `sqlalchemy.url`, в `env.py` — `target_metadata = Base.metadata`.
3. Меняй модели и делай `alembic revision --autogenerate -m "add views"`.
4. Открой файл в `migrations/versions` и проверь руками.
5. Применить: `alembic upgrade head`; откатить: `alembic downgrade -1`.
6. Перед боевой миграцией — копия базы.
errors:
- Править базу руками мимо Alembic.
- Новая колонка `NOT NULL` без значения по умолчанию на непустой таблице.
check:
- `alembic current` показывает последнюю версию на всех стендах.

### sqlite-для-локального-приложения
name: SQLite для локального приложения
keys: SQLite, WAL, database is locked, busy_timeout, локальная база, sqlite3
desc: SQLite, которая не падает с «database is locked».
when: Локальный сервис или бот с одним файлом базы.
steps:
1. При подключении: `PRAGMA journal_mode=WAL;` — чтение не мешает записи.
2. `PRAGMA busy_timeout=5000;` — ждать блокировку 5 секунд.
3. `PRAGMA synchronous=NORMAL;` и `PRAGMA foreign_keys=ON;`
4. В Python: `sqlite3.connect(path, timeout=5)`; одно соединение на поток.
5. Транзакции короткие; запись из одного потока или через очередь.
6. Копия на ходу: `sqlite3 app.db ".backup backup.db"`.
errors:
- Копировать файл `app.db` без `-wal` во время работы.
- Держать транзакцию открытой во время сетевого запроса.
check:
- 10 параллельных записей проходят без «database is locked».

### postgresql-установка-и-бэкап
name: PostgreSQL: установка и резервная копия
keys: PostgreSQL, postgres, pg_dump, бэкап базы, psql, brew install postgresql
desc: Рабочий PostgreSQL и ежедневная копия, которую проверили на восстановление.
when: SQLite уже мала или нужна многопользовательская база.
steps:
1. Mac: `brew install postgresql@16 && brew services start postgresql@16`.
2. `createdb mydb`; вход: `psql mydb`.
3. Отдельный пользователь: `CREATE USER app WITH PASSWORD '...';` и права только на свою базу.
4. Копия: `pg_dump -Fc mydb > mydb_$(date +%F).dump`.
5. Восстановление: `createdb test && pg_restore -d test mydb_2026-01-01.dump`.
6. Запускай копию по расписанию и храни 7–14 штук вне сервера.
errors:
- Копия есть, но восстановление ни разу не проверялось.
- Приложение работает под суперпользователем `postgres`.
check:
- Тестовая база из дампа открывается и содержит данные.

### транзакции-и-изоляция
name: Транзакции и уровни изоляции
keys: транзакция, BEGIN COMMIT, isolation level, гонка, race condition, блокировка строк
desc: Связанные изменения проходят целиком или не проходят совсем.
when: Несколько записей должны меняться вместе (оплата, баланс, счётчики).
steps:
1. Оберни связанные операции: `BEGIN; ... COMMIT;`, при ошибке — `ROLLBACK`.
2. В SQLAlchemy — `with session.begin():`.
3. Уровень по умолчанию в PostgreSQL — `READ COMMITTED`; для сверки сумм — `REPEATABLE READ`.
4. Блокировка строки: `SELECT ... FOR UPDATE`.
5. Счётчики — атомарно: `UPDATE t SET n = n + 1`, а не чтение и запись в коде.
6. Транзакция короткая; без HTTP-запросов внутри.
errors:
- Читать баланс в Python, считать, писать обратно: гонка.
- Забытый COMMIT — блокировки висят.
check:
- Два параллельных списания не уводят баланс в минус.

### кэш-redis-ttl
name: Кэш на Redis: TTL и инвалидация
keys: Redis, кэш, TTL, инвалидация, brew install redis, кэширование
desc: Частые тяжёлые запросы отдаются из памяти, устаревшее удаляется.
when: Один и тот же ответ считается много раз.
steps:
1. `brew install redis && brew services start redis`; проверка: `redis-cli ping` → PONG.
2. `pip install redis`; `r = redis.Redis(decode_responses=True)`.
3. Ключ с префиксом и версией: `videos:v1:42`.
4. Запись с TTL: `r.set(key, json_str, ex=300)`.
5. Схема: нет в кэше → считаем → кладём с TTL.
6. При изменении данных — `r.delete(key)`.
7. Лимит памяти: `maxmemory 256mb`, `maxmemory-policy allkeys-lru`.
errors:
- Кэш без TTL: растёт вечно и устаревает.
- Redis открыт в сеть без пароля.
check:
- Второй запрос быстрее первого; после правки данных приходит новое значение.

### очереди-и-фоновые-задачи
name: Очереди и фоновые задачи
keys: очередь, фоновая задача, Celery, RQ, BackgroundTasks, worker, долгие задачи
desc: Долгая работа уходит из запроса в фон, ответ приходит мгновенно.
when: Задача идёт дольше 1–2 секунд (рендер, письмо, парсинг).
steps:
1. Простое: `BackgroundTasks` в FastAPI — `bg.add_task(fn, arg)`; теряется при перезапуске.
2. Надёжное: Redis + RQ (`pip install rq`), `queue.enqueue(fn, arg)`, воркер `rq worker`.
3. Эндпоинт возвращает 202 и `job_id`.
4. Статус: `GET /jobs/{id}` → `queued/running/done/failed`.
5. Задача идемпотентна: повтор не создаёт дубль.
6. Ретраи 3 раза с паузой; неудавшиеся — в отдельный список.
errors:
- Ждать долгую задачу прямо в запросе: таймаут 504.
- Передавать в задачу большие объекты, а не id.
check:
- Перезапуск воркера не теряет задачи в очереди.

### вебхуки-подпись-повторы
name: Вебхуки: подпись, повторы, идемпотентность
keys: webhook, вебхук, HMAC, подпись, идемпотентность, повторная доставка
desc: Приём и отправка вебхуков, которым можно верить и которые не задваиваются.
when: Сторонний сервис шлёт события (оплата, бот) или ты шлёшь их сам.
steps:
1. Принимай быстро: проверь подпись, положи в очередь, сразу верни 200.
2. Подпись: `hmac.new(secret, body_bytes, hashlib.sha256).hexdigest()`; сравнивай через `hmac.compare_digest`.
3. Считай подпись по сырому телу, не по распарсенному JSON.
4. Проверяй время в заголовке: старше 5 минут — отклони.
5. Храни `event_id`; уже обработанный — пропусти, но верни 200.
6. Отправитель: ретраи 1, 5, 30 минут (backoff), потом в «мёртвую» очередь.
errors:
- Тяжёлая логика до ответа: отправитель повторяет и шлёт дубли.
- Сравнение подписи через `==`.
check:
- Одно событие, присланное дважды, обработано один раз.

### ограничение-частоты-запросов
name: Ограничение частоты запросов (rate limit)
keys: rate limit, лимит запросов, 429, slowapi, защита от перебора, throttling
desc: Клиент не может заспамить API; при превышении получает 429.
when: Публичный API, логин, дорогие эндпоинты.
steps:
1. Лимит по ключу: IP или id пользователя/API-ключа.
2. Готовое: `pip install slowapi`; `@limiter.limit("60/minute")` на маршруте.
3. Строже для логина и сброса пароля: `5/minute`.
4. Для нескольких процессов храни счётчики в Redis, а не в памяти.
5. Ответ 429 + заголовок `Retry-After: 30`.
6. За nginx бери IP из `X-Forwarded-For` только от доверенного прокси.
errors:
- Счётчик в памяти при нескольких воркерах: лимит не работает.
- Один общий лимит на всё.
check:
- 61-й запрос за минуту получает 429.

### пагинация-cursor-offset
name: Пагинация: cursor и offset
keys: пагинация, limit offset, cursor, постраничный вывод, keyset, бесконечная лента
desc: Список отдаётся порциями без тормозов на больших таблицах.
when: Эндпоинт может вернуть больше 50–100 записей.
steps:
1. Всегда задавай максимум: `limit` по умолчанию 20, потолок 100.
2. Offset: `?limit=20&offset=40` → `LIMIT 20 OFFSET 40`; просто, но медленно на глубоких страницах.
3. Cursor (keyset): `WHERE id < :last_id ORDER BY id DESC LIMIT 20`.
4. В ответе: `items`, `next_cursor` (null в конце).
5. Сортировка стабильная: добавь `id` вторым ключом.
6. Индекс на поле сортировки.
errors:
- Без `ORDER BY`: страницы повторяются и теряются.
- `COUNT(*)` на каждый запрос огромной таблицы.
check:
- Обход всех страниц даёт каждую запись ровно один раз.

### загрузка-файлов-и-хранение
name: Загрузка файлов и хранение
keys: загрузка файла, upload, UploadFile, multipart, S3, хранение файлов, размер файла
desc: Безопасная загрузка файла с лимитом размера и проверкой типа.
when: Пользователь или клиент присылает картинки, видео, документы.
steps:
1. FastAPI: `pip install python-multipart`; `file: UploadFile`.
2. Лимит размера: nginx `client_max_body_size 20m;` и проверка в коде.
3. Проверяй тип по содержимому (первые байты), а не по расширению.
4. Имя на диске — свой `uuid4().hex` + расширение; исходное имя не используй как путь.
5. Читай и пиши кусками (`await file.read(1024*1024)`).
6. Храни вне папки кода; отдавай через nginx или подписанные ссылки. Для больших объёмов — S3-совместимое хранилище.
errors:
- Путь из имени файла: `../../etc` (path traversal).
- Раздавать загруженные `.html`/`.svg` с вашего домена: XSS.
check:
- Файл больше лимита отклоняется с 413.

### структурные-логи
name: Логирование и структурные логи
keys: логи, logging, JSON логи, structlog, уровни логов, request id
desc: Логи в JSON с request id, по которым быстро находится причина сбоя.
when: Сервис уже работает и нужно разбирать инциденты.
steps:
1. Модуль `logging`, уровни: DEBUG, INFO, WARNING, ERROR.
2. Формат в JSON: `pip install structlog` или `python-json-logger`.
3. Middleware даёт каждому запросу `request_id` и пишет метод, путь, код, время в мс.
4. Исключения — через `logger.exception(...)` (со стеком).
5. Не пиши пароли, токены, номера карт.
6. Ротация: `RotatingFileHandler(maxBytes=10_000_000, backupCount=5)` или логи в stdout под systemd/Docker.
errors:
- `print()` вместо логов.
- Весь DEBUG в продакшене: диск забит.
check:
- По одному request_id находятся все строки одного запроса.

### единый-формат-ошибки-api
name: Обработка ошибок и единый формат ответа
keys: обработка ошибок, exception handler, формат ошибки, HTTPException, 500, error response
desc: Все ошибки API приходят в одном JSON-формате, без утечки внутренностей.
when: Клиент получает то HTML, то текст, то стек вызовов.
steps:
1. Формат: `{"error": {"code": "video_not_found", "message": "Видео не найдено", "request_id": "..."}}`.
2. Свои классы: `class AppError(Exception)` с `status` и `code`.
3. FastAPI: `@app.exception_handler(AppError)` возвращает JSONResponse.
4. Общий обработчик `Exception`: пишет стек в лог, клиенту — 500 и общий текст.
5. Переопредели `RequestValidationError` под тот же формат.
6. Код ошибки стабильный и машинный, текст — для людей.
errors:
- Отдавать клиенту трейсбек.
- Менять `code` между версиями.
check:
- Любая ошибка (404, 422, 500) имеет одинаковую структуру.

### конфигурация-и-секреты
name: Конфигурация и секреты (.env)
keys: .env, секреты, переменные окружения, pydantic-settings, ключи API, не коммитить
desc: Секреты лежат вне кода и никогда не попадают в git.
when: В коде появились пароли, токены, адреса баз.
steps:
1. Создай `.env`: `DATABASE_URL=...`, `SECRET_KEY=...`.
2. Добавь `.env` в `.gitignore` до первого коммита.
3. Рядом положи `.env.example` с пустыми значениями — его коммить.
4. Читай через `pip install pydantic-settings`: `class Settings(BaseSettings)`, `model_config = {"env_file": ".env"}`.
5. На сервере права: `chmod 600 .env`.
6. Если ключ утёк — сразу перевыпусти, удаление из git не спасает.
errors:
- Ключ в коде или в README.
- Одинаковые секреты на разработке и в продакшене.
check:
- `git log -p | grep -i secret` ничего не находит.

### docker-образ-для-сервиса
name: Docker-образ для сервиса
keys: Docker, Dockerfile, контейнер, docker compose, образ, .dockerignore
desc: Сервис в контейнере, который одинаково запускается везде.
when: Нужен предсказуемый запуск на сервере или у коллеги.
steps:
1. `Dockerfile`: `FROM python:3.12-slim`, `WORKDIR /app`.
2. Сначала `COPY requirements.txt .` и `RUN pip install --no-cache-dir -r requirements.txt`, потом `COPY . .` — слои кэшируются.
3. Не root: `RUN useradd -m app` и `USER app`.
4. `CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000"]`.
5. `.dockerignore`: `venv`, `.git`, `.env`, `__pycache__`.
6. Сборка и запуск: `docker build -t myapi .` и `docker run -p 8000:8000 --env-file .env myapi`.
errors:
- `.env` внутри образа.
- Образ на `latest` без версии.
check:
- Контейнер стартует с нуля на чистой машине, `/health` отвечает.

### деплой-на-vps-nginx-https
name: Деплой на VPS: systemd, nginx, HTTPS
keys: VPS, деплой, systemd, nginx, Let's Encrypt, certbot, HTTPS, сервер Ubuntu
desc: Сервис работает на своём домене по HTTPS и сам поднимается после перезагрузки.
when: Нужно выложить API или сайт на арендованный сервер.
steps:
1. Ubuntu: `apt update && apt install -y nginx python3-venv certbot python3-certbot-nginx`.
2. Код в `/opt/app`, venv, зависимости. Файл `/etc/systemd/system/app.service`: `ExecStart=/opt/app/venv/bin/uvicorn main:app --port 8000`, `Restart=always`, `User=app`.
3. `systemctl enable --now app`.
4. nginx: `location / { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; }`.
5. DNS A-запись домена на IP сервера.
6. `certbot --nginx -d example.com` — сертификат и автообновление.
7. Файрвол: `ufw allow 22,80,443/tcp && ufw enable`.
errors:
- Открыт порт 8000 наружу.
- Вход по SSH паролем под root.
check:
- `https://example.com/health` отвечает, после `reboot` сервис жив.

### мониторинг-и-health-check
name: Мониторинг и health-check
keys: мониторинг, health check, healthz, uptime, алерты, UptimeRobot, метрики
desc: Падение сервиса замечается за минуту, а не от пользователей.
when: Сервис в продакшене и должен работать без присмотра.
steps:
1. Эндпоинт `/health`: проверяет базу (`SELECT 1`) и Redis, возвращает 200 или 503.
2. Внешняя проверка раз в минуту: UptimeRobot (бесплатный тариф) или Better Stack.
3. Уведомление в Telegram или почту при падении.
4. Системное: `systemctl status app`, `journalctl -u app -n 100 --no-pager`.
5. Следи за диском и памятью: `df -h`, `free -m`; алерт при диске >85 %.
6. Метрики Prometheus (`prometheus-fastapi-instrumentator`) — когда нужны графики.
errors:
- `/health` всегда 200, даже когда база мертва.
- Проверка только изнутри сервера.
check:
- Остановка сервиса вызывает уведомление в течение 2 минут.

### websocket-и-sse
name: WebSocket и SSE
keys: WebSocket, SSE, server-sent events, стриминг, реалтайм, push с сервера
desc: Сервер отправляет данные клиенту в реальном времени.
when: Нужны чат, прогресс задачи, живые уведомления или потоковый текст ИИ.
steps:
1. Только сервер → клиент: SSE проще. FastAPI: `StreamingResponse(gen(), media_type="text/event-stream")`.
2. Каждое событие: `data: {...}\n\n`; клиент — `new EventSource(url)`.
3. Двусторонний обмен — WebSocket: `@app.websocket("/ws")`, `await ws.accept()`, цикл `receive_text()`.
4. За nginx: `proxy_http_version 1.1;`, `Upgrade` и `Connection "upgrade"`, `proxy_read_timeout 3600;`; для SSE `proxy_buffering off;`.
5. Раз в 20–30 секунд ping, чтобы соединение не рвалось.
6. Клиент переподключается сам с паузой.
errors:
- Буферизация nginx: события приходят пачкой.
- Не удалять закрытые соединения из списка.
check:
- Событие доходит до клиента меньше чем за секунду.

### тестирование-api-pytest-httpx
name: Тестирование API (pytest, httpx)
keys: тест API, pytest, httpx, TestClient, тесты FastAPI, фикстуры
desc: Автотесты прогоняют эндпоинты и ловят поломки до выката.
when: Перед правкой кода и перед деплоем.
steps:
1. `pip install pytest httpx`.
2. `from fastapi.testclient import TestClient`; `client = TestClient(app)`.
3. Тест: `r = client.post("/videos", json={...})`; `assert r.status_code == 201`.
4. Тестовая база: отдельная SQLite в памяти, подмена через `app.dependency_overrides`.
5. Фикстура создаёт чистую базу на каждый тест.
6. Проверяй не только успех: 401, 403, 404, 422.
7. Запуск: `pytest -q`; сторонние API подменяй заглушками.
errors:
- Тесты бьют в боевую базу.
- Тест зависит от порядка других тестов.
check:
- `pytest -q` зелёный с нуля на чистой базе.

### защита-от-sql-xss-csrf-ssrf
name: Защита от SQL-инъекций, XSS, CSRF, SSRF
keys: безопасность, SQL injection, XSS, CSRF, SSRF, уязвимости, OWASP
desc: Закрыты четыре самые частые дыры веб-сервиса.
when: Перед открытием сервиса в интернет.
steps:
1. SQL: только параметры — `cur.execute("SELECT * FROM u WHERE id=?", (uid,))`, ORM; склейка строк запрещена.
2. XSS: экранируй вывод (Jinja2 автоэкранирование), для HTML от пользователей — `bleach`; заголовок `Content-Security-Policy`.
3. CSRF: cookie `SameSite=Lax/Strict` и CSRF-токен на изменяющих формах; для токенов в заголовке не нужен.
4. SSRF: если сервер ходит по URL клиента — разреши только `https` и белый список доменов, блокируй `127.0.0.1`, `169.254.169.254`, `10.*`.
5. HTTPS, `HttpOnly` на cookie, свежие зависимости (`pip-audit`).
errors:
- f-строка в SQL.
- `innerHTML` с данными пользователя.
check:
- Ввод `' OR 1=1 --` и `<script>` не ломает и не исполняется.

### работа-со-сторонним-api-ретраи
name: Сторонний API: таймауты и ретраи
keys: таймаут, retry, backoff, httpx, requests, внешний API, 429, tenacity
desc: Вызовы чужих API не вешают сервис и переживают сбои.
when: Сервис ходит в чужие API (оплата, ИИ, соцсети).
steps:
1. Таймаут всегда: `httpx.Client(timeout=httpx.Timeout(10, connect=3))`.
2. Ретраи только на 429, 502, 503, 504 и сетевые ошибки, не на 400/401/404.
3. Пауза растёт: 1, 2, 4, 8 секунд плюс случайные 0–1 с; максимум 4–5 попыток. Готовое: `pip install tenacity`.
4. Уважай заголовок `Retry-After`.
5. Не повторяй POST без ключа идемпотентности (`Idempotency-Key`).
6. Автомат «выключателя»: после 5 ошибок подряд пауза 30 с.
errors:
- Без таймаута: запрос висит вечно.
- Ретраи без паузы: добиваешь чужой сервер, получаешь бан.
check:
- Отключённая сеть даёт понятную ошибку за ≤30 секунд.

### планировщик-задач-cron-launchd
name: Планировщик задач: cron и launchd
keys: cron, launchd, расписание, запуск по расписанию, crontab, plist, автозапуск
desc: Скрипт сам запускается по расписанию на Linux или Mac.
when: Нужны ежедневные копии, парсинг, публикации.
steps:
1. Linux: `crontab -e`; строка `30 3 * * * /opt/app/venv/bin/python /opt/app/job.py >> /var/log/job.log 2>&1` — каждый день в 03:30.
2. В cron указывай полные пути и переменные окружения: PATH там минимальный.
3. Mac: файл `~/Library/LaunchAgents/uz.job.plist` с `Label`, `ProgramArguments`, `StartCalendarInterval` (`Hour`, `Minute`), `StandardOutPath`.
4. Загрузить: `launchctl load ~/Library/LaunchAgents/uz.job.plist`; проверить: `launchctl list | grep uz.job`.
5. Для постоянной работы — `KeepAlive` = true.
6. Защита от наложения: блокировка `flock -n /tmp/job.lock команда`.
errors:
- Относительные пути: в cron рабочая папка другая.
- Mac спит в нужное время.
check:
- Тестовый запуск через минуту оставил запись в логе.

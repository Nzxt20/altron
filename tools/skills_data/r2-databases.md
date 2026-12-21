# область: базы данных

### select-фильтры-и-сортировка
name: SELECT с фильтрами и сортировкой
keys: select, where, order by, limit, фильтр sql, like, in, between, sql запрос
desc: Запрос, который достаёт нужные строки в нужном порядке.
when: Любая выборка данных.
steps:
1. Колонки: `SELECT id, name, price FROM products` (не `*` в коде).
2. Фильтр: `WHERE price BETWEEN 10 AND 50 AND category IN ('a','b')`.
3. Текст: `name ILIKE '%кофе%'` (ILIKE в PostgreSQL, в SQLite `LIKE`).
4. NULL: `IS NULL` / `IS NOT NULL`, не `= NULL`.
5. Порядок: `ORDER BY price DESC, name`.
6. Страница: `LIMIT 20 OFFSET 40`.
errors:
- `= NULL` ничего не находит: пиши `IS NULL`.
- LIMIT без ORDER BY: порядок случайный.
check:
- Результат совпадает с ожиданием на 2–3 известных строках.

### join-inner-и-left
name: JOIN: inner и left
keys: join, inner join, left join, соединение таблиц, sql join, связать таблицы
desc: Объединение данных из двух таблиц по ключу.
when: Нужны заказы вместе с именами клиентов.
steps:
1. INNER (только пары): `SELECT o.id, c.name FROM orders o JOIN customers c ON c.id = o.customer_id`.
2. LEFT (все слева, справа NULL): `... FROM customers c LEFT JOIN orders o ON o.customer_id = c.id`.
3. Клиенты без заказов: `WHERE o.id IS NULL`.
4. Подсчёт: `SELECT c.id, COUNT(o.id) FROM customers c LEFT JOIN orders o ON o.customer_id = c.id GROUP BY c.id`.
5. Фильтр по правой таблице в LEFT JOIN ставь в `ON`, не в `WHERE`: иначе он станет INNER.
6. Индекс на `orders(customer_id)`; смотри `EXPLAIN ANALYZE`.
errors:
- Дубли строк: связь один-ко-многим, нужен `GROUP BY` или `DISTINCT`.
- Нет `ON`: декартово произведение.
check:
- `COUNT(*)` до и после JOIN сходится с ожидаемым.
- Нет `Seq Scan` по большой таблице в плане.

### group-by-и-агрегаты
name: GROUP BY и агрегаты
keys: group by, count, sum, avg, having, агрегатные функции, группировка
desc: Подсчёт сумм и количеств по группам.
when: Нужны итоги: выручка по месяцам, заказы по клиентам.
steps:
1. `SELECT customer_id, COUNT(*) AS n, SUM(total) AS revenue FROM orders GROUP BY customer_id`.
2. Все колонки в SELECT, кроме агрегатов, должны быть в GROUP BY.
3. Фильтр до группировки — `WHERE`, по агрегату — `HAVING SUM(total) > 1000`.
4. Месяцы: `date_trunc('month', created_at)` (PostgreSQL) или `strftime('%Y-%m', created_at)` (SQLite).
5. Уникальные: `COUNT(DISTINCT customer_id)`.
6. Порядок: `ORDER BY revenue DESC`.
errors:
- Агрегат в WHERE: перенеси в HAVING.
- `COUNT(col)` не считает NULL: для всех строк `COUNT(*)`.
check:
- Сумма по группам равна общей сумме без группировки.

### подзапросы-и-cte
name: Подзапросы и CTE (WITH)
keys: подзапрос, cte, with, subquery, exists, вложенный запрос
desc: Сложный запрос, разбитый на понятные шаги.
when: Запрос стал длинным или нужна выборка от выборки.
steps:
1. Подзапрос: `WHERE price > (SELECT AVG(price) FROM products)`.
2. `IN`: `WHERE id IN (SELECT product_id FROM sales)`.
3. `EXISTS` быстрее для проверки наличия: `WHERE EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.id)`.
4. CTE: `WITH paid AS (SELECT * FROM orders WHERE status='paid') SELECT customer_id, SUM(total) FROM paid GROUP BY 1`.
5. Несколько CTE через запятую, каждый получает имя шага.
6. Рекурсивные (`WITH RECURSIVE`) — для деревьев категорий.
errors:
- `NOT IN` с NULL возвращает пусто: используй `NOT EXISTS`.
- Скалярный подзапрос вернул >1 строки: ограничь или агрегируй.
check:
- Каждый шаг CTE запускается отдельно и даёт верный результат.

### оконные-функции
name: Оконные функции: ROW_NUMBER, LAG
keys: window function, row_number, lag, lead, over, partition by, rank, оконные функции
desc: Нумерация, сравнение с предыдущей строкой и накопление без потери строк.
when: Нужен топ в группе или разница с прошлым месяцем.
steps:
1. Синтаксис: `функция() OVER (PARTITION BY группа ORDER BY порядок)`.
2. Номер в группе: `ROW_NUMBER() OVER (PARTITION BY category ORDER BY price DESC)`.
3. Топ-3: оберни в CTE и `WHERE rn <= 3`.
4. Прошлое значение: `LAG(revenue) OVER (ORDER BY month)`; разница `revenue - LAG(revenue) OVER (...)`.
5. Нарастающий итог: `SUM(total) OVER (ORDER BY created_at)`.
6. `RANK` оставляет пропуски при равенстве, `DENSE_RANK` — нет.
errors:
- Окно в WHERE: нельзя, используй CTE или подзапрос.
- Нет ORDER BY внутри OVER: номера случайные.
check:
- Номера идут 1,2,3 внутри каждой группы.

### безопасные-insert-update-delete
name: Безопасные INSERT, UPDATE, DELETE
keys: update, delete, insert, безопасное изменение данных, транзакция, where, откат
desc: Изменение данных без случайной порчи таблицы.
when: Правишь или удаляешь данные вручную.
steps:
1. Сначала `SELECT ... WHERE ...` и посчитай строки.
2. `BEGIN;` — открой транзакцию.
3. `UPDATE products SET price = price * 1.1 WHERE category = 'a' RETURNING id;` (RETURNING есть в PostgreSQL и SQLite 3.35+).
4. Проверь число строк в ответе (`UPDATE 12`).
5. Всё верно — `COMMIT;`, ошибка — `ROLLBACK;`.
6. Вставка: `INSERT INTO t (a, b) VALUES (1, 'x'), (2, 'y');`.
7. Перед массовым изменением сделай копию таблицы или бэкап.
errors:
- UPDATE/DELETE без WHERE меняет всё: всегда сначала SELECT.
- Забытая открытая транзакция держит блокировки: закрывай.
check:
- Число затронутых строк равно ожидаемому.

### upsert-on-conflict
name: UPSERT: ON CONFLICT
keys: upsert, on conflict, insert or update, do update, дубликаты, insert ignore
desc: Вставка, которая обновляет запись, если она уже есть.
when: Нужен «создай или обнови» без гонок.
steps:
1. Нужен уникальный ключ: `UNIQUE (email)` или PK.
2. `INSERT INTO users (email, name) VALUES ('a@b.c','Али') ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name;`.
3. Игнорировать дубль: `ON CONFLICT DO NOTHING`.
4. `EXCLUDED` — значения, которые пытались вставить.
5. Тот же синтаксис работает в SQLite (3.24+).
6. Счётчик: `DO UPDATE SET hits = t.hits + 1`.
errors:
- Нет уникального индекса на указанные колонки: будет ошибка, создай его.
- Проверка «SELECT, потом INSERT»: гонка при двух запросах, используй UPSERT.
check:
- Два запуска подряд дают одну строку, а не две.

### типы-данных-и-выбор
name: Типы данных и выбор
keys: типы данных, text, numeric, timestamptz, jsonb, integer, bigint, uuid, boolean
desc: Подходящие типы колонок в PostgreSQL.
when: Создаёшь таблицу.
steps:
1. Текст: `text` (без `varchar(255)`), длину ограничивай `CHECK`.
2. Деньги: `numeric(12,2)` или целое в копейках; не `float`.
3. Время: `timestamptz` (с часовым поясом).
4. Идентификатор: `bigint generated always as identity` или `uuid`.
5. Флаг: `boolean`; список вариантов: `text` + `CHECK` или enum.
6. Гибкие данные: `jsonb`.
7. В SQLite типы мягкие (`INTEGER, TEXT, REAL`), даты хранят строкой ISO.
errors:
- `float` для денег: накапливается погрешность.
- Даты строкой в PostgreSQL: нет проверок, используй timestamptz.
check:
- Сумма 0.1 + 0.2 в колонке равна 0.30.

### первичные-и-внешние-ключи
name: Первичные и внешние ключи
keys: primary key, foreign key, pk, fk, внешний ключ, references, on delete cascade
desc: Связи, которые база проверяет сама.
when: Таблицы ссылаются друг на друга.
steps:
1. PK: `id bigint generated always as identity primary key` (или `uuid default gen_random_uuid()`).
2. FK: `customer_id bigint NOT NULL REFERENCES customers(id)`; позже: `ALTER TABLE orders ADD CONSTRAINT fk_cust FOREIGN KEY (customer_id) REFERENCES customers(id)`.
3. Поведение: `ON DELETE CASCADE` (удалить детей), `RESTRICT` (запретить), `SET NULL`.
4. Индекс на FK вручную: `CREATE INDEX ON orders(customer_id);` PostgreSQL его не создаёт.
5. SQLite: `PRAGMA foreign_keys = ON;` на каждом соединении.
errors:
- Нет индекса на FK: JOIN и удаление медленные.
- CASCADE везде: один DELETE снесёт лишнее.
check:
- Вставка заказа с несуществующим клиентом даёт ошибку FK.
- `\d orders` показывает Foreign-key constraints.

### связи-один-ко-многим-и-многие-ко-многим
name: Связи 1-N и N-M
keys: один ко многим, многие ко многим, связующая таблица, junction table, связи таблиц, many to many
desc: Как правильно связать сущности таблицами.
when: Проектируешь схему.
steps:
1. 1-N: колонка-ссылка на стороне «многих»: `orders.customer_id → customers.id`.
2. N-M: промежуточная таблица `post_tags(post_id, tag_id)`.
3. PK связки составной: `PRIMARY KEY (post_id, tag_id)`; оба поля с FK.
4. Нужны атрибуты связи (количество, дата) — клади их в связку: `order_items(order_id, product_id, qty, price)`.
5. 1-1: FK + `UNIQUE`.
6. Индекс по второму полю: `(tag_id, post_id)`.
errors:
- Список id в одной колонке («1,2,3»): нельзя искать и проверять, делай связку.
- Нет составного PK: появляются дубли пар.
check:
- Одна пара не может быть вставлена дважды.

### схема-магазина-и-блога
name: Схема БД для магазина или блога
keys: схема базы, проектирование бд, erd, таблицы магазина, схема блога, нормализация
desc: Готовая схема на 5–6 таблиц.
when: Начинаешь новый проект.
steps:
1. Магазин: `customers`, `products`, `categories`, `orders`, `order_items`.
2. `orders(id, customer_id REFERENCES customers, status text, created_at timestamptz DEFAULT now())`.
3. `order_items(order_id, product_id, qty int, unit_price numeric(12,2), PRIMARY KEY(order_id, product_id))`.
4. Цену на момент покупки копируй в `unit_price`: каталог потом меняется. Деньги не во float.
5. Блог: `users`, `posts(author_id, title, slug text UNIQUE, body, published_at)`, `comments`, `tags`, `post_tags(post_id, tag_id)`.
6. ERD нарисуй в dbdiagram.io до кода.
errors:
- Одна таблица на всё: дубли и разные версии данных.
- Нет `slug UNIQUE`: адреса конфликтуют.
check:
- Каждый факт хранится в одном месте.
- У каждой таблицы есть PK, у связей FK.

### ограничения-not-null-unique-check
name: Ограничения: NOT NULL, UNIQUE, CHECK
keys: constraints, not null, unique, check, default, ограничения, целостность данных
desc: Защита данных на уровне базы.
when: Создаёшь или чинишь таблицу.
steps:
1. `NOT NULL` для обязательных полей; `DEFAULT now()` для дат.
2. `UNIQUE (email)`; регистр: уникальный индекс по `lower(email)`.
3. `CHECK (price >= 0)`, `CHECK (status IN ('new','paid','done'))`.
4. Составная уникальность: `UNIQUE (user_id, product_id)`.
5. Добавить к существующей: `ALTER TABLE t ADD CONSTRAINT price_pos CHECK (price >= 0) NOT VALID;` затем `VALIDATE CONSTRAINT`.
6. Перед `NOT NULL` почисти пустые значения.
errors:
- Проверки только в коде: другое приложение обойдёт, дублируй в БД.
- UNIQUE и NULL: в PostgreSQL NULL не считаются равными, несколько NULL допускаются.
check:
- Некорректная вставка в psql отклоняется ошибкой.

### даты-и-часовые-пояса
name: Даты и часовые пояса
keys: timestamptz, часовой пояс, timezone, utc, дата в бд, at time zone, интервал
desc: Время, которое не плывёт между серверами и странами.
when: Храним события пользователей из разных городов.
steps:
1. Храни `timestamptz` (внутри UTC).
2. Показ: `created_at AT TIME ZONE 'Asia/Tashkent'`.
3. Сессия: `SET TIME ZONE 'UTC';` на сервере БД держи UTC.
4. Дни: `date_trunc('day', ts AT TIME ZONE 'Asia/Tashkent')`.
5. Период: `ts >= now() - interval '7 days'`.
6. Диапазон: `ts >= '2026-12-01' AND ts < '2027-01-01'` (верхняя граница не включается), не BETWEEN.
7. SQLite: пиши ISO-8601 в UTC `2026-12-21T10:00:00Z`.
errors:
- `timestamp` без зоны: время зависит от настроек.
- Локальное время в БД: сложные переходы, храни UTC.
check:
- Одно событие показывается корректно в двух часовых поясах.

### json-в-postgresql-jsonb
name: JSON в PostgreSQL: jsonb
keys: jsonb, json postgresql, ->, ->>, @>, gin индекс, json поле
desc: Гибкие данные в колонке с поиском и индексом.
when: Атрибуты разные у разных записей.
steps:
1. Колонка: `attrs jsonb NOT NULL DEFAULT '{}'`.
2. Достать: `attrs->>'color'` (текст), `attrs->'size'` (jsonb), глубже `attrs#>>'{dim,w}'`.
3. Содержит: `WHERE attrs @> '{"color":"red"}'`; ключ есть: `attrs ? 'color'`.
4. Индекс: `CREATE INDEX ON products USING gin (attrs);` (для одного @> компактнее `jsonb_path_ops`).
5. Обновить: `jsonb_set(attrs, '{color}', '"blue"')`; слить: `attrs || '{"a":1}'`; убрать ключ: `attrs - 'a'`.
6. Частое поле вынеси в колонку.
errors:
- Всё в jsonb: нет типов и связей.
- Фильтр по `->>` без индекса по выражению: полный перебор.
check:
- `EXPLAIN` показывает Bitmap Index Scan по GIN.
- Для `->>`: `CREATE INDEX ON products ((attrs->>'color'))` и он в плане.

### полнотекстовый-поиск
name: Полнотекстовый поиск: PostgreSQL и SQLite
keys: полнотекстовый поиск, tsvector, fts5, full text search, to_tsquery, поиск по тексту
desc: Быстрый поиск слов в тексте с ранжированием.
when: LIKE '%…%' тормозит или нужна релевантность.
steps:
1. PostgreSQL: `ALTER TABLE posts ADD COLUMN tsv tsvector GENERATED ALWAYS AS (to_tsvector('russian', title || ' ' || body)) STORED;`.
2. Индекс: `CREATE INDEX ON posts USING gin (tsv);`.
3. Запрос: `WHERE tsv @@ websearch_to_tsquery('russian', 'монтаж видео') ORDER BY ts_rank(tsv, q) DESC`.
4. SQLite: `CREATE VIRTUAL TABLE docs USING fts5(title, body);`.
5. Поиск: `SELECT * FROM docs WHERE docs MATCH 'монтаж' ORDER BY rank;`.
6. Для опечаток добавь расширение `pg_trgm`.
errors:
- Не та конфигурация языка: русские слова не склеиваются, укажи `'russian'`.
- Поиск без индекса: медленно, создай GIN.
check:
- Поиск по слову в другой форме находит запись.

### медленный-запрос-порядок-поиска-причины
name: Медленный запрос: порядок диагностики
keys: медленный запрос, explain analyze, seq scan, тормозит sql, оптимизация запроса, pg_stat_statements
desc: Пошаговый поиск причины тормозов.
when: Запрос или страница долго отвечает.
steps:
1. Найди тяжёлый запрос: `pg_stat_statements` или логи `log_min_duration_statement = 500`.
2. `EXPLAIN (ANALYZE, BUFFERS) <запрос>` на копии с реальными данными.
3. Ищи Seq Scan на большой таблице и расхождение оценки с фактом.
4. Добавь индекс под WHERE/JOIN/ORDER BY; затем `ANALYZE таблица`.
5. Убери `SELECT *`, функции над колонкой в WHERE, `OFFSET` с огромными значениями (используй keyset).
6. Проверь, нет ли N+1 в коде приложения.
7. Сравни время до и после.
errors:
- Индекс есть, но не используется: функция над колонкой или другой тип, смотри план.
- Тест на пустой базе: план другой.
check:
- В EXPLAIN вместо Seq Scan стоит Index Scan, время упало.

### n-плюс-1-запросов
name: N+1 запросов
keys: n+1, n плюс 1, orm, eager loading, лишние запросы, select_related, joinedload
desc: Замена сотни мелких запросов одним-двумя.
when: Страница списка делает много запросов.
steps:
1. Признак: 1 запрос списка + по запросу на каждую строку.
2. Включи лог SQL ORM и посчитай запросы.
3. Загрузка связей разом: SQLAlchemy `selectinload`/`joinedload`, Django `select_related`/`prefetch_related`, Prisma `include`.
4. Или руками: `WHERE id = ANY($1)` на все id сразу.
5. Агрегаты считай в SQL, а не в цикле.
6. Добавь тест: число запросов не больше N.
errors:
- `joinedload` на 1-N размножает строки: для коллекций бери `selectinload`.
- Кэш вместо исправления: проблема остаётся.
check:
- Страница делает 2–3 запроса независимо от числа строк.

### блокировки-и-deadlock
name: Блокировки и deadlock
keys: deadlock, блокировка, lock, for update, взаимная блокировка, lock timeout, pg_locks
desc: Как не зависать на блокировках и ловить взаимные.
when: Запросы висят или приходит «deadlock detected».
steps:
1. Найди зависшие: `SELECT pid, state, wait_event_type, query FROM pg_stat_activity WHERE state <> 'idle';`.
2. Кто блокирует: `SELECT pg_blocking_pids(pid)`.
3. Транзакции держи короткими, без HTTP-запросов внутри.
4. Блокируй строки в одном порядке (по id): `SELECT ... ORDER BY id FOR UPDATE`.
5. Очередь: `FOR UPDATE SKIP LOCKED`.
6. Лимиты: `SET lock_timeout = '3s'`; повтори транзакцию при deadlock.
7. Остановка: `SELECT pg_cancel_backend(pid)`.
errors:
- Открытая транзакция без COMMIT: держит блокировки.
- Миграция с `ALTER TABLE` на большой таблице блокирует всех: делай в тихое время.
check:
- В `pg_stat_activity` нет долгих `idle in transaction`.

### пул-соединений
name: Пул соединений
keys: connection pool, pgbouncer, пул соединений, too many connections, max_connections, pool size
desc: Ограничение числа подключений к базе.
when: Ошибка «too many connections» или приложение медленно открывает соединения.
steps:
1. Каждое соединение PostgreSQL ~ 5–10 МБ: сотни открытых — плохо.
2. Используй пул в приложении (SQLAlchemy `pool_size=10, max_overflow=5`, `pg` Pool, Prisma).
3. Размер пула примерно ядра×2–4, а не «побольше».
4. Много инстансов — PgBouncer в режиме transaction.
5. Serverless (Vercel) — пулер провайдера (Supabase pooler, Neon pooled URL).
6. Закрывай соединение после запроса: `with`/`finally`.
errors:
- Сессионные фичи (`SET`, prepared) при transaction pooling ломаются: проверь.
- Утечки соединений: не закрытый курсор, смотри `pg_stat_activity`.
check:
- Число подключений стабильно и ниже `max_connections`.

### роли-и-права
name: Роли и права в PostgreSQL
keys: роли, права, grant, revoke, create role, пользователь бд, least privilege, readonly
desc: Отдельные пользователи БД с минимальными правами.
when: Приложение не должно ходить под суперпользователем.
steps:
1. `CREATE ROLE app LOGIN PASSWORD '...';` (пароль из менеджера секретов).
2. `GRANT CONNECT ON DATABASE shop TO app;` и `GRANT USAGE ON SCHEMA public TO app;`.
3. `GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app;`.
4. Новые таблицы: `ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app;`.
5. Для отчётов роль только с `GRANT SELECT`; миграции от владельца.
errors:
- Приложение под `postgres`: инъекция снесёт базу.
- Пароль в git: держи в `.env`.
check:
- `SET ROLE app; DROP TABLE orders;` даёт permission denied.
- `\dp` показывает ожидаемые права.

### psql-основные-команды
name: psql: основные команды
keys: psql, командная строка postgresql, \dt, \d, подключиться к postgres, psql команды
desc: Работа с PostgreSQL из терминала.
when: Нужно быстро посмотреть или поправить базу.
steps:
1. Подключение: `psql "postgresql://user:pass@host:5432/dbname"` или `psql -U user -d dbname`.
2. Таблицы: `\dt`; структура: `\d table`; базы: `\l`; роли: `\du`; схемы: `\dn`.
3. Результат вертикально: `\x`; время запросов: `\timing`.
4. Файл: `\i script.sql` или `psql -f script.sql`.
5. Выход в редактор: `\e`; справка `\?`.
6. Установка на Mac: `brew install libpq` (или `postgresql`).
7. Запрос из командной строки: `psql -c "select now()"`.
errors:
- Пароль в командной строке остаётся в истории: используй `~/.pgpass` или переменную `PGPASSWORD`.
- Забыл `;` в конце: запрос ждёт продолжения.
check:
- `\dt` показывает таблицы нужной базы.

### импорт-и-экспорт-csv
name: Импорт и экспорт CSV
keys: csv, copy, импорт csv, экспорт csv, \copy, sqlite .import, загрузка данных
desc: Загрузка таблицы из CSV и выгрузка обратно.
when: Данные приходят в Excel или нужна выгрузка.
steps:
1. Подготовь UTF-8 CSV с заголовком, разделитель запятая.
2. PostgreSQL (с клиента): `\copy products FROM 'products.csv' WITH (FORMAT csv, HEADER true)`.
3. Экспорт: `\copy (SELECT * FROM products) TO 'out.csv' WITH (FORMAT csv, HEADER true)`.
4. SQLite: `.mode csv`, `.import products.csv products`; экспорт `.headers on`, `.output out.csv`.
5. Для больших файлов сначала в staging-таблицу, затем `INSERT ... SELECT` с проверками.
6. Excel для русского может давать `;` и cp1251: пересохрани как UTF-8.
errors:
- `COPY` читает файл на сервере: с ноутбука нужен `\copy`.
- Кракозябры: неверная кодировка, укажи `ENCODING 'UTF8'`.
check:
- Число строк в таблице равно числу строк файла минус заголовок.

### dbeaver-и-tableplus
name: DBeaver и TablePlus: клиенты БД
keys: dbeaver, tableplus, gui для базы, клиент postgresql, просмотр базы, datagrip
desc: Удобный визуальный доступ к базе.
when: Не хочется работать только в терминале.
steps:
1. DBeaver Community — бесплатный, любые БД: `brew install --cask dbeaver-community`.
2. TablePlus — удобный для Mac; бесплатная версия с ограничением по вкладкам и подключениям.
3. Создай подключение: хост, порт 5432, база, пользователь; для облака включи SSL.
4. Для продакшена — отдельное подключение с ролью read-only и красным цветом.
5. Полезное: ER-диаграмма, экспорт в CSV, история запросов, `Cmd+Enter` выполнить.
6. Автокоммит в рискованных базах выключай.
errors:
- Правка данных прямо в таблице на проде: делай через SQL с транзакцией.
- Сохранённые пароли без защиты: используй системное хранилище.
check:
- Подключение работает, видны таблицы и запрос возвращает данные.

### sqlite-когда-хватает
name: SQLite: когда хватает и когда нет
keys: sqlite, встроенная база, когда sqlite, sqlite vs postgresql, wal, файл базы
desc: Понимание, подойдёт ли простая файловая БД.
when: Выбираешь базу для проекта.
steps:
1. Подходит: личные приложения, прототипы, небольшие сайты, локальный кэш, один сервер.
2. Включи: `PRAGMA journal_mode = WAL;` и `PRAGMA foreign_keys = ON;`.
3. Одна запись одновременно: много параллельных записей — узкое место.
4. Бэкап: `sqlite3 app.db ".backup 'copy.db'"`.
5. Переход нужен при: нескольких серверах, высокой записи, ролях и правах, репликации.
6. Пиши SQL, совместимый с PostgreSQL (SQLAlchemy), чтобы мигрировать.
errors:
- Копирование файла `.db` во время записи: используй `.backup`.
- SQLite на сетевом диске: ломается блокировка.
check:
- Нагрузка записи одиночная, один процесс-хозяин файла.

### supabase-и-neon-бесплатные-уровни
name: Supabase и Neon: бесплатные уровни
keys: supabase, neon, облачный postgresql, бесплатная база, free tier, хостинг бд
desc: Бесплатный облачный PostgreSQL для проектов.
when: Нужна база без своего сервера.
steps:
1. Neon: serverless PostgreSQL, ветки для тестов (Console → Branches); у free ограничены хранилище и время работы.
2. Supabase: PostgreSQL + Auth + Storage; бесплатные проекты могут «засыпать».
3. Лимиты и цены меняются: смотри на сайтах.
4. Строка `postgresql://user:pass@host/db?sslmode=require`; для serverless бери pooled (у Neon хост с `-pooler`), храни в `.env`.
5. Supabase: `ALTER TABLE t ENABLE ROW LEVEL SECURITY;` и `CREATE POLICY` до открытия таблицы.
6. Важное дампь сам: `pg_dump`.
errors:
- Ключ `service_role` в браузере: полный доступ.
- Прод на free: проверь лимиты и паузы.
check:
- `psql "$DATABASE_URL" -c 'select 1'` отвечает.
- Анонимный запрос без политики не отдаёт строки.

### векторный-поиск-pgvector-sqlite-vec
name: Векторный поиск: pgvector и sqlite-vec
keys: векторный поиск, pgvector, sqlite-vec, эмбеддинги, embeddings, поиск по смыслу, rag
desc: Поиск похожих текстов по смыслу, а не по словам.
when: Нужен поиск по смыслу или база знаний для ИИ.
steps:
1. Идея: текст превращается в вектор (эмбеддинг) моделью; близкие по смыслу тексты — близкие векторы.
2. PostgreSQL: `CREATE EXTENSION vector; ALTER TABLE docs ADD COLUMN emb vector(384);` (размер = размеру модели).
3. Запрос: `ORDER BY emb <=> $1 LIMIT 5` (косинусная близость).
4. Индекс: `CREATE INDEX ON docs USING hnsw (emb vector_cosine_ops);`.
5. SQLite: расширение `sqlite-vec` для таблиц с векторами.
6. Модель эмбеддингов одна для записи и для запроса.
errors:
- Разные модели для документов и запроса: результаты случайные.
- Индекс до загрузки данных на малом объёме не нужен: до тысяч записей хватает точного поиска.
check:
- Запрос по смыслу возвращает верный документ в топ-3.

### восстановление-из-копии-и-проверка
name: Восстановление из копии и проверка копии
keys: восстановление, pg_restore, restore, бэкап проверка, pg_dump, откат базы
desc: Убедиться, что копия реально восстанавливается.
when: Есть бэкап и нужна уверенность или случилась авария.
steps:
1. Копия: `pg_dump -Fc -d shop -f shop.dump`.
2. Содержимое: `pg_restore --list shop.dump | head`.
3. В новую базу: `createdb shop_test && pg_restore -d shop_test --no-owner -j 4 shop.dump`.
4. Сравни `count(*)` по ключевым таблицам и `max(created_at)`.
5. Запусти приложение против `shop_test`.
6. Раз в месяц повторяй, записывай время.
7. Авария: останови запись, восстанови в новую базу, смени строку подключения. SQLite: `.backup`.
errors:
- Копия ни разу не восстанавливалась: это не бэкап.
- Копия на том же диске.
check:
- Тестовая база поднялась, строки совпадают.
- Время восстановления записано.

### типичные-ошибки-схемы-и-починка
name: Типичные ошибки схемы и починка
keys: ошибки схемы, антипаттерны бд, плохая схема, рефакторинг схемы, нормализация, дубли данных
desc: Частые просчёты в таблицах и как их исправлять.
when: База разрослась и «болит».
steps:
1. Список в колонке через запятую: вынеси в связующую таблицу.
2. Нет FK: `ALTER TABLE orders ADD CONSTRAINT fk FOREIGN KEY (customer_id) REFERENCES customers(id) NOT VALID;` затем `VALIDATE CONSTRAINT fk`.
3. Индексы: `CREATE INDEX CONCURRENTLY idx ON orders(customer_id);`.
4. Деньги: `ALTER COLUMN price TYPE numeric(12,2) USING price::numeric`.
5. Время: `ALTER COLUMN ts TYPE timestamptz USING ts AT TIME ZONE 'UTC'`.
6. Миграции малыми шагами, с копией.
errors:
- EAV («ключ-значение» строками): лучше колонки или jsonb.
- Удаление колонки сразу: сначала перестань её читать.
check:
- `SELECT conname FROM pg_constraint WHERE NOT convalidated;` пуст.
- Новые данные соблюдают правила.

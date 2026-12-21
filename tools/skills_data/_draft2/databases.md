# область: базы данных

### сущности-и-связи-на-бумаге
name: Сущности и связи: с чего начать схему
keys: проектирование базы, сущности, таблицы, связи, er-диаграмма, схема базы, entity, relation, как спроектировать базу
desc: Короткий разбор предметной области на таблицы до первой строки SQL.
when: Новый проект или новая фича, где нужны новые таблицы.
steps:
1. Выпиши существительные из задачи: пользователь, заказ, товар, платёж. Каждое — кандидат в таблицу.
2. Для каждой таблицы выпиши поля и отметь, что уникально (email, номер заказа).
3. Для каждой пары спроси: один ко многим или многие ко многим.
4. Нарисуй квадраты и линии (draw.io или dbdiagram.io, бесплатно).
errors:
- Таблица «всё в одном» с 40 столбцами.
- Связи придумывают уже при написании кода.
- Поле «тип» с текстом вместо отдельной таблицы справочника.
check:
- По схеме можно ответить на 5 главных вопросов продукта без костылей.
- У каждой таблицы есть первичный ключ.

### связи-1-к-n-и-n-к-m-таблицы
name: Связи 1:N и N:M
keys: один ко многим, многие ко многим, связующая таблица, junction table, join table, foreign key, 1:N, N:M
desc: Как правильно связать таблицы: внешний ключ для 1:N, связующая таблица для N:M.
when: Нужно хранить «у автора много книг» или «у книги много тегов».
steps:
1. 1:N: в таблице «многие» добавь столбец author_id и FOREIGN KEY REFERENCES authors(id).
2. N:M: создай третью таблицу book_tags(book_id, tag_id).
3. Первичный ключ связующей таблицы — пара: PRIMARY KEY (book_id, tag_id). Это запрещает дубли.
4. Оба столбца — внешние ключи с ON DELETE CASCADE, если связь без родителя не нужна.
errors:
- Список id через запятую в одном столбце.
- Связующая таблица без уникальности пары.
- Нет индекса на внешнем ключе в таблице «многие».
check:
- Вставка дубля пары даёт ошибку unique violation.
- Удаление родителя ведёт себя как задумано.

### нормальные-формы-и-денормализация
name: Нормальные формы и когда денормализовать
keys: нормализация, 1nf, 2nf, 3nf, денормализация, дублирование данных, normal form, denormalize
desc: Правила, чтобы не хранить одно и то же в двух местах, и случаи, когда их нарушают осознанно.
when: Схема разрослась, данные расходятся, или запрос стал слишком тяжёлым.
steps:
1. 1НФ: одно значение в ячейке, без массивов-в-строке и повторяющихся столбцов phone1, phone2.
2. 2НФ: каждый столбец зависит от всего ключа, а не от его части.
3. 3НФ: столбцы не зависят друг от друга. Город не хранят рядом с индексом, если он по нему определяется.
4. Нормализуй по умолчанию: это защита от рассинхрона.
errors:
- Денормализация «на всякий случай» без замера.
- Копия поля, которое никто не обновляет.
- Нормализация до 15 таблиц ради справочника из 3 значений.
check:
- Изменение одного факта правится в одном месте.
- Для копий есть код, который их синхронизирует.

### типы-данных-postgresql-что-выбрать
name: Типы данных PostgreSQL: что выбрать
keys: типы данных, postgresql, timestamptz, numeric, text, uuid, bigint, boolean, какой тип выбрать
desc: Выбор типа столбца, чтобы не мучиться с деньгами, датами и ключами.
when: Пишешь CREATE TABLE.
steps:
1. Идентификатор: bigint GENERATED ALWAYS AS IDENTITY. Если ключи видны снаружи — uuid.
2. Текст: text. Ограничение длины ставь через CHECK, а не varchar(255).
3. Время: timestamptz (с часовым поясом). Просто timestamp почти всегда ошибка.
4. Деньги: numeric(12,2) или целое число в копейках (bigint). Никогда float.
5. Флаги: boolean. Структура без схемы: jsonb. Списки значений: отдельная таблица.
errors:
- float для денег: 0.1+0.2 не равно 0.3.
- timestamp без пояса: сдвиги часов при переезде сервера.
- int для id в большой таблице: переполнение на 2,1 млрд.
check:
- В схеме нет float для сумм.
- Все даты — timestamptz.

### первичные-и-внешние-ключи-правила
name: Первичный и внешний ключ
keys: primary key, foreign key, внешний ключ, первичный ключ, on delete cascade, restrict, суррогатный ключ, uuid или int
desc: Как выбрать ключ и что делать с удалением связанных строк.
when: Создаёшь таблицу или связь между таблицами.
steps:
1. У каждой таблицы свой первичный ключ: id bigint IDENTITY или uuid (gen_random_uuid()).
2. Бизнес-поля (email) делай UNIQUE, а не ключом: они меняются.
3. Внешний ключ: FOREIGN KEY (user_id) REFERENCES users(id).
4. Выбери ON DELETE: RESTRICT по умолчанию (запретить), CASCADE для «зависимых» (позиции заказа), SET NULL для необязательных.
errors:
- Без внешних ключей «для скорости»: в базе копятся сироты.
- CASCADE на связи, где удаление должно быть вручную.
- Нет индекса на FK: удаление родителя сканирует всю таблицу.
check:
- DELETE родителя ведёт себя по плану.
- В схеме нет строк со ссылкой на несуществующее.

### индекс-b-tree-когда-нужен
name: B-tree индекс: когда он нужен
keys: индекс, b-tree, create index, ускорить запрос, зачем индекс, seq scan, index scan, медленный select
desc: Как индекс ускоряет поиск и когда он не поможет.
when: Запрос по столбцу медленный или таблица больше 10–50 тысяч строк.
steps:
1. Индексируй столбцы из WHERE, JOIN ON и ORDER BY: CREATE INDEX idx_orders_user ON orders(user_id);
2. Проверь план: EXPLAIN ANALYZE SELECT ... должен показать Index Scan, а не Seq Scan.
3. На малой таблице (до нескольких тысяч строк) Seq Scan быстрее индекса — это нормально.
4. Не создавай индексы на столбец с 2–3 значениями (boolean), если выборка не редкая.
errors:
- Индекс на каждый столбец.
- Функция в WHERE (lower(email)) обходит обычный индекс.
- LIKE '%abc' не использует B-tree.
check:
- EXPLAIN показывает Index Scan, время упало.
- Неиспользуемые индексы нашёл в pg_stat_user_indexes (idx_scan = 0) и убрал.

### составной-индекс-порядок-столбцов
name: Составной индекс: порядок столбцов
keys: составной индекс, composite index, multicolumn, порядок столбцов, индекс по двум полям, leftmost
desc: Индекс по нескольким столбцам работает слева направо; порядок решает всё.
when: Запрос фильтрует по двум и более столбцам или фильтр плюс сортировка.
steps:
1. Создай: CREATE INDEX idx_o ON orders(user_id, created_at DESC);
2. Правило левого префикса: индекс работает для (user_id) и (user_id, created_at), но не для одного created_at.
3. Сначала столбцы с равенством (=), потом с диапазоном (>, BETWEEN), потом ORDER BY.
4. Один составной вместо двух одиночных, если запросы всегда идут парой.
errors:
- Порядок столбцов выбран «по алфавиту».
- Лишний одиночный индекс на user_id рядом с составным (user_id, ...).
- Диапазон поставлен первым: остальные столбцы не используются.
check:
- В плане Index Cond содержит оба столбца.
- Шаг Sort в плане исчез.

### частичный-и-уникальный-индекс
name: Частичный и уникальный индекс
keys: частичный индекс, partial index, unique index, where в индексе, мягкое удаление, уникальность, индекс по выражению
desc: Индекс только по нужным строкам или с условием уникальности.
when: Большая часть строк неактивна (удалены, обработаны) или уникальность нужна не везде.
steps:
1. Частичный: CREATE INDEX idx_new ON jobs(created_at) WHERE status = 'new'; он маленький и быстрый.
2. Запрос должен содержать то же условие: WHERE status = 'new'.
3. Уникальность при мягком удалении: CREATE UNIQUE INDEX ux_email ON users(email) WHERE deleted_at IS NULL;
4. Регистр: CREATE UNIQUE INDEX ux_email_l ON users(lower(email)); запрос тоже пиши с lower(email).
errors:
- Условие запроса не совпадает с условием индекса.
- Обычный UNIQUE на email при мягком удалении.
check:
- EXPLAIN выбирает частичный индекс.
- Повторный email после удаления вставляется, у активных — нет.

### gin-индекс-для-jsonb-и-массивов
name: GIN-индекс для JSONB, массивов и текста
keys: gin, gin индекс, jsonb индекс, массивы, array contains, pg_trgm, like поиск, триграммы
desc: GIN нужен, когда ищешь внутри значения: ключ в JSONB, элемент массива, подстроку.
when: Запросы с @>, ?, ANY по jsonb или массивам, либо LIKE '%текст%'.
steps:
1. JSONB: CREATE INDEX idx_data ON items USING GIN (data jsonb_path_ops); запрос: WHERE data @> '{"color":"red"}'.
2. Массив: CREATE INDEX ... USING GIN (tags); запрос: WHERE tags @> ARRAY['a'].
3. Подстрока: CREATE EXTENSION pg_trgm; CREATE INDEX ... USING GIN (name gin_trgm_ops); ускорит ILIKE '%abc%'.
4. Проверяй EXPLAIN: должен быть Bitmap Index Scan по GIN.
errors:
- B-tree на jsonb-столбец: не поможет с @>.
- Запрос data->>'color' = 'red' не использует GIN по всему data.
check:
- В плане Bitmap Index Scan по твоему GIN.
- Время запроса упало хотя бы в 5 раз на большой таблице.

### explain-analyze-читать-план
name: EXPLAIN ANALYZE: как читать план
keys: explain analyze, план запроса, seq scan, index scan, cost, rows, buffers, nested loop, hash join, почему медленно
desc: Запусти запрос с замером и найди самый дорогой шаг.
when: Запрос медленный, и непонятно почему.
steps:
1. Запусти: EXPLAIN (ANALYZE, BUFFERS) SELECT ...; ANALYZE реально выполняет запрос, поэтому UPDATE/DELETE оборачивай в BEGIN ... ROLLBACK.
2. Читай снизу вверх и справа налево: вложенные узлы выполняются первыми.
3. Смотри actual time и loops: время узла умножай на loops.
4. Сравни rows (оценка) и actual rows. Расхождение в 10 раз и больше значит устаревшая статистика: ANALYZE таблица;
errors:
- Смотрят только cost, а не actual time.
- EXPLAIN без ANALYZE: это только догадка планировщика.
- Запускают ANALYZE на DELETE без отката.
check:
- Нашёл узел с наибольшим временем.
- После правки Execution Time упал.

### join-ы-inner-left-как-выбрать
name: JOIN-ы: INNER, LEFT и дубли строк
keys: join, inner join, left join, объединение таблиц, дубли после join, строки пропали, right join, cross join
desc: Какой JOIN нужен и почему после него строк больше или меньше, чем ждёшь.
when: Пишешь запрос из нескольких таблиц.
steps:
1. INNER JOIN оставляет только пары с совпадением: SELECT ... FROM orders o JOIN users u ON u.id = o.user_id.
2. LEFT JOIN оставляет все строки левой таблицы; без пары справа будет NULL.
3. Найти «без пары»: LEFT JOIN ... WHERE right.id IS NULL (пользователи без заказов).
4. Условие по правой таблице ставь в ON, а не WHERE, иначе LEFT превращается в INNER.
errors:
- WHERE r.status = 'x' после LEFT JOIN убирает строки с NULL.
- Дубли строк и затем SUM даёт завышенные суммы.
- JOIN по столбцам без индекса.
check:
- Количество строк в результате объясняется связью 1:N.
- Сумма по результату совпадает с суммой по исходной таблице.

### group-by-и-оконные-функции
name: GROUP BY и оконные функции
keys: group by, оконные функции, window function, row_number, rank, partition by, sum over, топ n в группе, having
desc: Агрегируй строки в одну или считай «по окну», не теряя строки.
when: Нужны итоги по группам, нарастающий итог, топ-3 в каждой группе.
steps:
1. Итоги: SELECT user_id, count(*), sum(total) FROM orders GROUP BY user_id; фильтр по итогу — HAVING count(*) > 5.
2. Окно сохраняет строки: SELECT *, sum(total) OVER (PARTITION BY user_id) FROM orders;
3. Нарастающий итог: sum(total) OVER (PARTITION BY user_id ORDER BY created_at).
4. Номер в группе: row_number() OVER (PARTITION BY cat ORDER BY price DESC).
errors:
- Столбец в SELECT не в GROUP BY: ошибка.
- WHERE по агрегату вместо HAVING.
- Оконную функцию пытаются поставить в WHERE напрямую.
check:
- В каждой группе номера rn идут с 1 без пропусков.
- Итоги по группам сходятся с общей суммой.

### cte-with-запросы
name: CTE: WITH и рекурсия
keys: cte, with запрос, рекурсивный запрос, with recursive, общее табличное выражение, дерево, иерархия, читаемый sql
desc: Именованные подзапросы для читаемости и рекурсивные обходы деревьев.
when: Запрос с вложенностью или надо обойти дерево категорий.
steps:
1. Структура: WITH recent AS (SELECT ... ), big AS (SELECT ... FROM recent) SELECT ... FROM big;
2. Каждый CTE — один шаг, называй по смыслу, а не t1, t2.
3. Рекурсия: WITH RECURSIVE tree AS (SELECT id, 1 AS d FROM cats WHERE parent_id IS NULL UNION ALL SELECT c.id, t.d+1 FROM cats c JOIN tree t ON c.parent_id = t.id) SELECT * FROM tree;
4. С PostgreSQL 12 CTE по умолчанию встраивается в запрос; MATERIALIZED включает отдельный расчёт.
errors:
- Рекурсия без условия остановки.
- CTE вместо индекса: сам по себе он не ускоряет.
check:
- Каждый шаг можно запустить отдельно и проверить.
- Рекурсия вернула ожидаемую глубину.

### транзакция-begin-commit-rollback
name: Транзакция: BEGIN, COMMIT, ROLLBACK
keys: транзакция, begin, commit, rollback, acid, атомарность, перевод денег, savepoint, откат
desc: Группа запросов, которая либо выполнится целиком, либо не выполнится вовсе.
when: Несколько связанных записей: списать и начислить, создать заказ и позиции.
steps:
1. BEGIN; затем запросы; COMMIT; при ошибке ROLLBACK;
2. В коде: используй менеджер контекста (with conn.transaction() / session.begin()), он сам откатит при исключении.
3. Держи транзакцию короткой: без HTTP-запросов и sleep внутри.
4. Ошибка внутри транзакции PostgreSQL блокирует её до ROLLBACK: используй SAVEPOINT sp1; ROLLBACK TO sp1;
errors:
- Автокоммит каждого шага: половина операции осталась.
- Долгая транзакция держит блокировки и мешает VACUUM.
check:
- Ошибка в середине не оставляет частичных записей.
- В pg_stat_activity нет сессий idle in transaction дольше минуты.

### уровни-изоляции-что-выбрать
name: Уровни изоляции транзакций
keys: уровни изоляции, read committed, repeatable read, serializable, грязное чтение, фантом, isolation level, serialization failure
desc: Как параллельные транзакции видят изменения друг друга.
when: Параллельные записи дают странные суммы или двойную трату.
steps:
1. По умолчанию в PostgreSQL READ COMMITTED: каждый запрос видит свежие зафиксированные данные.
2. REPEATABLE READ: транзакция видит один снимок на всё время. Подходит для отчётов из нескольких SELECT.
3. SERIALIZABLE: как будто транзакции идут по очереди. При конфликте даёт ошибку 40001.
4. На 40001 повтори всю транзакцию целиком, это нормально.
errors:
- SERIALIZABLE без повторов при ошибке.
- Читают в одной транзакции дважды при READ COMMITTED и ждут одинаковое.
check:
- Тест из двух параллельных сессий ведёт себя как задумано.
- Код повторяет транзакцию при serialization failure.

### блокировки-for-update-и-deadlock
name: Блокировки, FOR UPDATE и deadlock
keys: блокировка, lock, deadlock, взаимная блокировка, for update, skip locked, pg_locks, висит запрос, ждёт
desc: Как блокировать строки на время работы и что делать, когда запросы ждут друг друга.
when: Запросы зависли или в логе «deadlock detected».
steps:
1. Заблокировать строку: SELECT * FROM jobs WHERE id = 5 FOR UPDATE; остальные ждут COMMIT.
2. Очередь задач: SELECT ... FOR UPDATE SKIP LOCKED LIMIT 1; воркеры не мешают друг другу.
3. Кто держит: SELECT pid, state, query, wait_event FROM pg_stat_activity WHERE state <> 'idle';
4. Снять зависшего: SELECT pg_cancel_backend(pid); если не помогло — pg_terminate_backend(pid).
errors:
- Разный порядок обновления строк в двух местах кода.
- Блокировка таблицы миграцией в час пик.
- Длинная транзакция держит FOR UPDATE.
check:
- В pg_stat_activity нет вечных ожиданий.
- Deadlock в логе перестал повторяться.

### миграции-без-простоя
name: Миграции без простоя
keys: миграция, alter table, добавить столбец, без простоя, expand contract, lock_timeout, not null, большая таблица, zero downtime
desc: Как менять схему на живой базе, не блокируя пользователей.
when: Нужно добавить, переименовать или удалить столбец в проде.
steps:
1. Перед миграцией: SET lock_timeout = '3s'; она упадёт, а не повесит всех.
2. Добавить столбец: ADD COLUMN x text NULL (без default или с константой, это быстро с PG 11).
3. Индекс: CREATE INDEX CONCURRENTLY, вне транзакции.
4. NOT NULL на большой таблице: ADD CONSTRAINT c CHECK (x IS NOT NULL) NOT VALID; затем VALIDATE CONSTRAINT.
errors:
- ALTER TYPE на большой таблице: полная перезапись.
- Удаляют столбец раньше, чем выкатили код без него.
- Миграция и деплой кода в один шаг без обратной совместимости.
check:
- Время блокировки миграции меньше секунды.
- Старая версия кода работает с новой схемой.

### резервная-копия-pg-dump-pg-restore
name: Резервная копия: pg_dump и pg_restore
keys: pg_dump, pg_restore, бэкап postgresql, резервная копия базы, восстановить базу, dump, psql, бэкап по расписанию
desc: Сделать дамп базы и восстановить его, проверив что он рабочий.
when: Перед миграцией, по расписанию, при переезде сервера.
steps:
1. Дамп: pg_dump -Fc -f /backup/app_$(date +%F).dump dbname (формат custom, сжатый, восстанавливается выборочно).
2. Всё кластером с ролями: pg_dumpall --globals-only > globals.sql
3. Восстановить: createdb app_new; pg_restore -d app_new -j 4 --no-owner /backup/app.dump
4. Cron раз в сутки, храни 7 ежедневных и 4 недельных, копию вывози с сервера (rclone, S3).
errors:
- Копия лежит на том же диске, что и база.
- Ни разу не восстанавливали.
check:
- Восстановленная база открывается, count(*) основных таблиц сходится.
- Свежий файл дампа не нулевой по размеру.

### пользователи-и-права-в-postgresql
name: Пользователи и права в PostgreSQL
keys: роли, grant, revoke, права доступа в базе, create role, readonly пользователь, pg_hba, наименьшие права, пароль базы
desc: Отдельные роли для приложения и отчётов с минимумом прав.
when: Настраиваешь доступ приложения к базе или даёшь доступ аналитику.
steps:
1. Роль приложения: CREATE ROLE app LOGIN PASSWORD '...'; пароль длинный, из менеджера секретов.
2. Дай права: GRANT CONNECT ON DATABASE db TO app; GRANT USAGE ON SCHEMA public TO app; GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app;
3. Для новых таблиц: ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app;
4. Для отчётов: роль с одним SELECT.
errors:
- Приложение ходит под postgres.
- Порт базы открыт в интернет.
check:
- \du показывает роли без лишнего SUPERUSER.
- Роль для отчётов получает ошибку на DELETE.

### пул-соединений-pgbouncer
name: Пул соединений для PostgreSQL
keys: пул соединений, pgbouncer, too many connections, max_connections, connection pool, много соединений, pool_size
desc: Ограничить число открытых соединений, чтобы база не захлебнулась.
when: Ошибка «too many connections» или приложение с десятками воркеров.
steps:
1. Посмотри сколько занято: SELECT count(*), state FROM pg_stat_activity GROUP BY state;
2. Включи пул в приложении: размер 5–20 на процесс (SQLAlchemy pool_size, pg pool max).
3. Формула: pool_size на процесс умножить на число процессов не больше max_connections минус запас 10. По умолчанию max_connections = 100.
4. Много приложений или serverless: поставь PgBouncer, режим transaction.
errors:
- Новое соединение на каждый запрос.
- max_connections 1000 вместо пула: каждое соединение стоит памяти.
check:
- Число соединений стабильно ниже лимита под нагрузкой.
- Нет ошибок too many connections.

### jsonb-хранить-и-запрашивать
name: JSONB: хранить и запрашивать
keys: jsonb, json в postgresql, поле json, оператор ->>, jsonb_set, @>, документы, гибкая схема
desc: Когда JSONB подходит и как с ним работать без боли.
when: Поля без жёсткой схемы: настройки, ответы внешнего API, атрибуты товара.
steps:
1. Столбец: data jsonb NOT NULL DEFAULT '{}'. Используй jsonb, не json.
2. Достать: data->>'color' (текст), data->'size' (json), data #>> '{a,b}' (путь).
3. Условие на вложенность: WHERE data @> '{"color":"red"}'; ускоряй GIN-индексом.
4. Обновить ключ: UPDATE t SET data = jsonb_set(data, '{color}', '"blue"');
errors:
- Весь проект в одном jsonb: нет ключей и ограничений.
- Правят весь документ целиком из двух мест: потеря изменений.
- Сравнение data->'n' = 5 без приведения типа.
check:
- Запросы по JSONB используют индекс (EXPLAIN).
- Ключевые поля имеют типы и NOT NULL.

### полнотекстовый-поиск-postgresql
name: Полнотекстовый поиск в PostgreSQL
keys: полнотекстовый поиск, tsvector, tsquery, to_tsvector, поиск по тексту, russian, ts_rank, search, ilike медленно
desc: Поиск по словам с морфологией без Elasticsearch.
when: Поиск по статьям, товарам, сообщениям; ILIKE стал медленным.
steps:
1. Столбец: ALTER TABLE docs ADD COLUMN tsv tsvector GENERATED ALWAYS AS (to_tsvector('russian', title || ' ' || body)) STORED;
2. Индекс: CREATE INDEX idx_docs_tsv ON docs USING GIN (tsv);
3. Запрос: SELECT * FROM docs WHERE tsv @@ websearch_to_tsquery('russian', 'купить телефон');
4. Порядок: ORDER BY ts_rank(tsv, websearch_to_tsquery('russian','купить телефон')) DESC;
errors:
- to_tsvector в запросе без индекса по тому же выражению.
- Разные словари при индексации и поиске.
- Ждут нечёткий поиск от tsquery.
check:
- Запрос «телефоны» находит «телефон».
- EXPLAIN показывает GIN-индекс.

### пагинация-offset-против-keyset
name: Пагинация: OFFSET против keyset
keys: пагинация, offset, limit, keyset, seek, постраничный вывод, бесконечная прокрутка, медленная страница, cursor
desc: OFFSET на больших страницах тормозит; keyset стабильно быстр.
when: Список с тысячами строк и номером страницы больше 100.
steps:
1. OFFSET: ORDER BY id LIMIT 20 OFFSET 20000 читает и выбрасывает 20 тысяч строк. Для малых таблиц и админок это нормально.
2. Keyset: SELECT * FROM posts WHERE (created_at, id) < ($1, $2) ORDER BY created_at DESC, id DESC LIMIT 20;
3. Клиенту верни курсор: created_at и id последней строки.
4. Нужен индекс (created_at DESC, id DESC); id добавляй для однозначности.
errors:
- Сортировка по неуникальному полю без id: пропуски и дубли.
- OFFSET при вставках: строки уезжают между страницами.
check:
- Время 1-й и 1000-й страницы одинаковое.
- Нет дублей между страницами при вставке новых строк.

### проблема-n-плюс-1-запросов
name: Проблема N+1 запросов
keys: n+1, n плюс 1, много запросов, eager loading, selectinload, joinedload, orm медленно, prefetch_related
desc: Один запрос за списком и N запросов за связанными данными: страница делает сотни обращений.
when: Страница или API-метод медленные, в логе сотни одинаковых SELECT.
steps:
1. Найди: включи лог запросов (SQLAlchemy echo=True, Django debug toolbar, log_min_duration_statement = 100).
2. Признак: ряд одинаковых SELECT ... WHERE user_id = ? с разными значениями.
3. Исправь через ORM: SQLAlchemy selectinload(User.orders), Django select_related (1:1, N:1) и prefetch_related (1:N, N:M).
4. Без ORM: один запрос WHERE user_id = ANY($1) или JOIN.
errors:
- Ленивая загрузка в цикле шаблона.
- joinedload по 1:N раздувает строки.
- Исправили на странице, а в API-методе осталось.
check:
- Число запросов на странице не зависит от размера списка.
- Время ответа упало.

### sqlite-когда-хватает-wal-fts5
name: SQLite: когда хватает, WAL и FTS5
keys: sqlite, wal, fts5, sqlite или postgresql, database is locked, pragma, встроенная база
desc: SQLite подходит для многих проектов; настрой её и знай границы.
when: Выбираешь базу для небольшого сайта, десктоп-приложения или скрипта.
steps:
1. Хватает: один сервер, до сотен записей в секунду, база до десятков ГБ.
2. Включи: PRAGMA journal_mode = WAL; PRAGMA synchronous = NORMAL; PRAGMA foreign_keys = ON; (последний на каждое соединение).
3. Против «database is locked»: PRAGMA busy_timeout = 5000; пиши короткими транзакциями.
4. Полнотекстовый поиск: CREATE VIRTUAL TABLE docs USING fts5(title, body); запрос: SELECT * FROM docs WHERE docs MATCH 'телефон';
errors:
- Копируют файл .db во время записи без .backup.
- Забыли foreign_keys = ON.
check:
- PRAGMA journal_mode; возвращает wal.
- Резервная копия открывается и проходит PRAGMA integrity_check;

### redis-как-кэш-для-базы
name: Redis как кэш перед базой
keys: redis кэш, кэширование запросов, ttl, инвалидация кэша, cache aside, redis или база, setex, maxmemory
desc: Хранить результат тяжёлых запросов в памяти, но без устаревших данных.
when: Один и тот же дорогой запрос читают часто, а данные меняются редко.
steps:
1. Схема cache-aside: прочитай ключ; если нет — запрос к базе, затем SET key value EX 300.
2. Ключи с версией и параметрами: top:v1:cat=5:page=1.
3. TTL всегда: 30–300 секунд для списков, до часа для справочников.
4. При изменении данных удаляй ключ: DEL key. Или принимай устаревание в пределах TTL.
errors:
- Ключи без TTL: память растёт.
- Кэш как единственное хранилище важных данных.
- Кэшируют ответ с данными конкретного пользователя под общим ключом.
check:
- Hit rate выше 80% (INFO stats: keyspace_hits/misses).
- Падение Redis не роняет приложение, а только замедляет.

### какую-базу-выбрать-под-задачу
name: Какую базу выбрать под задачу
keys: какую базу выбрать, postgresql или mysql, sqlite, mongodb, redis, clickhouse, nosql, выбор базы данных
desc: Короткое правило выбора: по умолчанию PostgreSQL, остальное под конкретную причину.
when: Старт проекта или вопрос «а нужна ли нам Mongo».
steps:
1. Данные со связями, деньги, пользователи: PostgreSQL (или MySQL, если уже на нём).
2. Один процесс, мало пользователей, локальное приложение или прототип: SQLite.
3. Кэш, очереди, счётчики, сессии: Redis.
4. Миллиарды событий и аналитика по ним: ClickHouse или DuckDB для локальных файлов.
errors:
- Выбор по моде, а не по задаче.
- Две-три базы в проекте на 100 пользователей.
- Хранение файлов (картинок, видео) в базе вместо диска или S3.
check:
- Выбор объяснён одной причиной из задачи.
- Файлы лежат вне базы, в базе только пути.

### медленный-запрос-порядок-разбора
name: Медленный запрос: порядок разбора
keys: медленный запрос, база тормозит, slow query, pg_stat_statements, log_min_duration_statement, оптимизация запроса, тормозит база
desc: Пошаговый разбор: найти запрос, понять причину, проверить результат.
when: Приложение замедлилось и подозрение на базу.
steps:
1. Найди виновника: включи расширение pg_stat_statements; SELECT query, calls, mean_exec_time FROM pg_stat_statements ORDER BY total_exec_time DESC LIMIT 10;
2. Или лог: log_min_duration_statement = 500 (мс).
3. Запусти EXPLAIN (ANALYZE, BUFFERS) на этом запросе с реальными параметрами.
4. Типичные причины: нет индекса, функция в WHERE, N+1, устаревшая статистика (ANALYZE), раздутая таблица (bloat), огромный OFFSET.
errors:
- Оптимизируют на пустой тестовой базе.
- Добавляют индекс, не глядя в план.
check:
- Тот же запрос в pg_stat_statements стал быстрее.
- Нагрузка на CPU базы упала.

### vacuum-и-autovacuum-раздувание
name: VACUUM, autovacuum и раздувание таблиц
keys: vacuum, autovacuum, bloat, раздувание таблицы, dead tuples, vacuum full, analyze, место на диске, таблица распухла
desc: Как PostgreSQL чистит мёртвые строки и что делать, если таблица раздулась.
when: Таблица и диск растут без причины, запросы замедляются на частично обновляемых таблицах.
steps:
1. Проверь: SELECT relname, n_live_tup, n_dead_tup, last_autovacuum FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 10;
2. Autovacuum включён по умолчанию, не отключай его.
3. Для горячей таблицы: ALTER TABLE t SET (autovacuum_vacuum_scale_factor = 0.02);
4. Вручную: VACUUM (ANALYZE) t; блокировок почти нет.
errors:
- Отключили autovacuum «для скорости».
- VACUUM FULL в час пик.
- Таблица на миллион обновлений в день с настройками по умолчанию.
check:
- n_dead_tup составляет менее 10–20% от n_live_tup.
- Размер таблицы перестал расти.

### upsert-вставить-или-обновить-строку
name: Upsert: INSERT ... ON CONFLICT
keys: upsert, on conflict, insert or update, вставить или обновить, do update, merge, дубликат ключа, unique violation
desc: Одна команда: вставить строку или обновить, если такая уже есть.
when: Синхронизация данных, счётчики, повторные запросы без дублей.
steps:
1. Нужен уникальный индекс по ключу: CREATE UNIQUE INDEX ON stats(day, page);
2. Запрос: INSERT INTO stats(day, page, hits) VALUES ('2026-12-21','/a',1) ON CONFLICT (day, page) DO UPDATE SET hits = stats.hits + EXCLUDED.hits;
3. Игнорировать дубль: ON CONFLICT DO NOTHING.
4. Получить строку обратно: добавь RETURNING *.
errors:
- Нет уникального индекса: ошибка «no unique constraint».
- Читают, потом вставляют: гонка и дубли.
- Обновляют все поля вместо нужных.
check:
- Два одинаковых вызова подряд дают одну строку.
- Параллельные вызовы не дают ошибки.

### идемпотентный-импорт-пачками
name: Импорт большого файла в базу
keys: импорт csv, copy, массовая вставка, bulk insert, загрузить данные в базу, executemany, медленный импорт
desc: Как загрузить сотни тысяч строк за секунды, а не за часы.
when: Нужно залить CSV или выгрузку в таблицу.
steps:
1. Самый быстрый: \copy items FROM 'items.csv' WITH (FORMAT csv, HEADER true) в psql.
2. Из кода: COPY через драйвер (psycopg copy) или пачки по 1000–5000 строк в одном INSERT.
3. Одна транзакция на пачку, а не на строку.
4. Перед огромной заливкой в пустую таблицу создай индексы после загрузки.
5. Загружай в промежуточную таблицу, проверь, потом INSERT ... SELECT с ON CONFLICT.
6. После: ANALYZE items;
errors:
- Один INSERT и один COMMIT на каждую строку.
- Кодировка файла не UTF-8: кракозябры или ошибка.
- Грузят прямо в рабочую таблицу без проверки.
check:
- Количество строк в таблице совпадает с файлом.
- Случайные 10 строк сверены вручную.

### ограничения-check-not-null-unique
name: Ограничения: NOT NULL, CHECK, UNIQUE
keys: constraint, check, not null, unique, ограничения в базе, целостность данных, валидация в базе, default
desc: Правила в самой базе, которые не даст нарушить даже багу в коде.
when: Проектируешь таблицу или чистишь «грязные» данные.
steps:
1. Всё, что обязательно, помечай NOT NULL; необязательное — NULL осознанно.
2. UNIQUE на естественные ключи: email, slug, пара (user_id, product_id).
3. CHECK на допустимые значения: CHECK (price >= 0), CHECK (status IN ('new','paid','sent')).
4. DEFAULT для частых значений: created_at timestamptz NOT NULL DEFAULT now().
errors:
- Проверка только в приложении: другой скрипт её обойдёт.
- Пустая строка вместо NULL в обязательных полях.
- UNIQUE по столбцу с NULL: NULL считаются разными.
check:
- Попытка вставить мусор даёт ошибку базы.
- В таблице нет значений, нарушающих правило.

### мягкое-удаление-и-история
name: Мягкое удаление и история изменений
keys: мягкое удаление, soft delete, deleted_at, аудит, история изменений, корзина, restore, архив строк
desc: Не удалять строки физически, а помечать, и хранить кто и что менял.
when: Нужно восстановить удалённое или показать историю изменений.
steps:
1. Добавь deleted_at timestamptz NULL; удаление — UPDATE ... SET deleted_at = now().
2. Везде в запросах: WHERE deleted_at IS NULL; сделай для этого view или частичный индекс.
3. Уникальность только для живых: UNIQUE INDEX ... WHERE deleted_at IS NULL.
4. История: таблица x_history(id, row_id, changed_at, changed_by, old jsonb, new jsonb), запись через триггер.
errors:
- Забыли фильтр в одном запросе: «удалённое» воскресает.
- Мягкое удаление «на всё», хотя нужно только для заказов.
- Внешние ключи ведут на удалённые строки.
check:
- Удалённая запись не видна в списках.
- Восстановление одной командой возвращает её.

### sql-инъекции-и-параметры-в-запросах-базы
name: Параметризованные запросы вместо склейки SQL
keys: параметры запроса, placeholder, prepared statement, склейка строк sql, f-string sql, %s, $1, orm raw
desc: Значения передавай параметрами драйвера, не вставляй их в текст запроса.
when: Пишешь любой запрос со значением от пользователя или из файла.
steps:
1. Python psycopg: cur.execute("SELECT * FROM users WHERE email = %s", (email,)).
2. SQLite: cur.execute("... WHERE id = ?", (uid,)). asyncpg: "... WHERE id = $1".
3. Список: WHERE id = ANY(%s) и передай list.
4. Имена таблиц и столбцов параметрами не передаются: бери из белого списка в коде или psycopg.sql.Identifier.
errors:
- f"... WHERE name = '{name}'" в любом виде.
- ORDER BY из параметра запроса без белого списка.
- Склеивают IN (...) строкой из id.
check:
- Поиск по коду: нет execute( с f-строкой или +.
- Ввод с кавычкой ' не ломает запрос.

### проверка-целостности-данных-и-сирот
name: Поиск дублей, сирот и мусора в данных
keys: дубли в базе, сироты, orphan rows, целостность, найти дубликаты, count having, очистка данных, грязные данные
desc: Запросы, которые находят повторы и «потерянные» строки перед добавлением ограничений.
when: Перед добавлением UNIQUE или внешнего ключа и после аварий.
steps:
1. Дубли: SELECT email, count(*) FROM users GROUP BY email HAVING count(*) > 1;
2. Удалить дубли, оставив старшую: DELETE FROM users a USING users b WHERE a.email = b.email AND a.id > b.id;
3. Сироты: SELECT o.id FROM orders o LEFT JOIN users u ON u.id = o.user_id WHERE u.id IS NULL;
4. Пустые значения: SELECT count(*) FROM t WHERE col IS NULL OR col = '';
errors:
- DELETE без предварительного SELECT.
- Чистят данные, а ограничение не добавляют.
check:
- Запросы поиска дублей и сирот возвращают 0 строк.
- Ограничение добавлено без ошибок.

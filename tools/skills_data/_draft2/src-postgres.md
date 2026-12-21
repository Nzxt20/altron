# область: конспект PostgreSQL docs (PostgreSQL License)

### типы-индексов-postgresql
name: Типы индексов PostgreSQL
keys: тип индекса, btree, hash, gin, gist, brin, spgist, какой индекс выбрать
desc: Шесть типов индексов и операторы каждого.
when: Выбираешь индекс под запрос.
steps:
1. B-tree (по умолчанию): <, <=, =, >=, >, BETWEEN, IN, IS NULL, LIKE 'foo%', сортировка.
2. USING HASH: только =.
3. USING GIN: массивы (<@, @>, =, &&), составные значения.
4. USING GIST: геометрия, ближайшие (ORDER BY location <-> point '(101,456)' LIMIT 10). USING SPGIST: точки, деревья.
5. USING BRIN: min/max по блокам; хорош, когда значения лежат в порядке строк.
errors:
- Hash для диапазонов.
- BRIN на хаотичных данных.
check:
- \d таблица показывает тип.
- EXPLAIN: Index Scan.
src: https://www.postgresql.org/docs/current/indexes-types.html (PostgreSQL License)

### составной-индекс-postgresql
name: Составной индекс
keys: составной индекс, multicolumn index, порядок колонок, индекс по двум полям, skip scan
desc: Один индекс на несколько колонок; порядок решает.
when: Запрос фильтрует по нескольким полям.
steps:
1. CREATE INDEX test2_mm_idx ON test2 (major, minor); помогает WHERE major = 5 AND minor = 3.
2. Составные умеют B-tree, GiST, GIN, BRIN; максимум 32 колонки с INCLUDE.
3. B-tree лучше всего с условиями на левые колонки: равенства слева сужают просмотр.
4. Условие только по правой колонке работает (skip scan), если слева мало разных значений.
5. Больше трёх колонок почти не помогают.
errors:
- Редкую колонку поставить справа при запросе по левой.
- Индекс на каждое сочетание.
check:
- EXPLAIN: Index Cond по обеим колонкам.
- Отдельный индекс на первую колонку не нужен.
src: https://www.postgresql.org/docs/current/indexes-multicolumn.html (PostgreSQL License)

### частичный-индекс-postgresql
name: Частичный индекс (WHERE в индексе)
keys: частичный индекс, partial index, индекс с условием, уникальность на часть строк
desc: Индекс только по подходящим строкам: меньше и дешевле при записи.
when: Нужные запросы касаются малой доли таблицы.
steps:
1. CREATE INDEX orders_unbilled_index ON orders (order_nr) WHERE billed IS NOT TRUE;
2. Уникальность на часть: CREATE UNIQUE INDEX tests_success_constraint ON tests (subject, target) WHERE success;
3. Запрос должен содержать то же условие (или очевидно из него следующее: x < 1 для x < 2).
4. Условие-параметр (x < ?) в prepared statement индекс не возьмёт.
errors:
- order_nr = 3501 без условия billed.
- Куча частичных индексов вместо партиций.
- Куча партиальных индексов вместо партиций.
check:
- EXPLAIN с тем же WHERE берёт индекс.
- \di+ меньше полного.
src: https://www.postgresql.org/docs/current/indexes-partial.html (PostgreSQL License)

### индекс-по-выражению-postgresql
name: Индекс по выражению
keys: индекс по выражению, expression index, lower, поиск без учёта регистра, индекс по функции
desc: Индекс по вычисленному значению.
when: Запрос фильтрует по функции от колонки.
steps:
1. Запрос: SELECT * FROM test1 WHERE lower(col1) = 'value';
2. Индекс: CREATE INDEX test1_lower_col1_idx ON test1 (lower(col1));
3. Уникальность без учёта регистра: CREATE UNIQUE INDEX ... ON test1 (lower(col1));
4. Не простой вызов функции: двойные скобки, ON people ((first_name || ' ' || last_name)).
5. Выражение считается при каждом INSERT и не-HOT обновлении.
errors:
- В запросе выражение записано иначе.
- Ставить на таблицу с частой записью.
check:
- EXPLAIN: Index Scan по нему.
- Вставка Ab при ab падает.
src: https://www.postgresql.org/docs/current/indexes-expressional.html (PostgreSQL License)

### explain-analyze-читать-план-postgresql
name: Читать план EXPLAIN ANALYZE
keys: explain, explain analyze, план запроса, медленный запрос, seq scan, nested loop, buffers
desc: Как найти, где запрос тормозит.
when: Запрос медленный.
steps:
1. EXPLAIN SELECT ...; показывает план. EXPLAIN ANALYZE ещё и выполняет запрос.
2. Для UPDATE: BEGIN; EXPLAIN ANALYZE UPDATE ...; ROLLBACK;
3. cost=старт..всего, rows (оценка), width. Большой разрыв с actual rows: нужна статистика (ANALYZE).
4. actual time и rows на один loop: умножай на loops.
5. EXPLAIN (ANALYZE, BUFFERS): чтения кэша и диска. Узлы: Seq Scan, Bitmap Heap Scan, Index Scan; Nested Loop, Hash Join, Merge Join.
errors:
- ANALYZE на DELETE без ROLLBACK.
- Сравнивать cost с миллисекундами.
check:
- Оценка и факт rows близки.
- Rows Removed by Filter невелик.
src: https://www.postgresql.org/docs/current/using-explain.html (PostgreSQL License)

### уровни-изоляции-postgresql
name: Уровни изоляции PostgreSQL
keys: уровни изоляции, read committed, repeatable read, serializable, 40001, serialization failure
desc: Что допускает каждый уровень и что делать при 40001.
when: Деньги, счётчики, параллельные записи.
steps:
1. По умолчанию Read Committed: запрос видит закоммиченное до его начала.
2. Read Uncommitted ведёт себя как Read Committed.
3. Repeatable Read: снимок с первого запроса, фантомов нет. Serializable: плюс контроль зависимостей.
4. BEGIN ISOLATION LEVEL SERIALIZABLE; или SET TRANSACTION ISOLATION LEVEL REPEATABLE READ;
5. Ошибка could not serialize access (SQLSTATE 40001): откати и повтори всю транзакцию.
errors:
- Не повторять после 40001.
- Ждать отката serial: счётчики не откатываются.
check:
- SHOW transaction_isolation;
- Приложение ловит 40001 и ретраит.
src: https://www.postgresql.org/docs/current/transaction-iso.html (PostgreSQL License)

### mvcc-читатели-не-блокируют-писателей-postgresql
name: MVCC: чтение не ждёт запись
keys: mvcc, многоверсионность, снимок, snapshot, почему select не ждёт
desc: Каждый запрос видит снимок данных, поэтому чтение и запись не мешают.
when: Объясняешь, почему SELECT не блокируется UPDATE.
steps:
1. Каждый запрос видит снимок базы на момент в прошлом, не промежуточные правки чужих транзакций.
2. Блокировки чтения не конфликтуют с блокировками записи.
3. Это верно и на Serializable (SSI).
4. Явный контроль: блокировки таблиц и строк, advisory-блокировки.
5. Старые версии строк живут, пока их не уберёт vacuum.
errors:
- Брать явный LOCK там, где хватит MVCC.
- Считать, что UPDATE сразу стирает строку.
check:
- В одной сессии UPDATE без коммита, во второй SELECT идёт без ожидания.
- Две записи в одну строку всё же ждут друг друга.
src: https://www.postgresql.org/docs/current/mvcc-intro.html (PostgreSQL License)

### блокировки-таблиц-и-строк-postgresql
name: Блокировки и deadlock
keys: блокировка, lock, for update, deadlock, взаимная блокировка, advisory lock, access exclusive
desc: Режимы блокировок и как избежать взаимной.
when: Запросы висят или ждут друг друга.
steps:
1. SELECT берёт ACCESS SHARE; INSERT/UPDATE/DELETE ROW EXCLUSIVE; CREATE INDEX без CONCURRENTLY SHARE.
2. DROP TABLE, TRUNCATE, VACUUM FULL, REINDEX берут ACCESS EXCLUSIVE: блокирует даже SELECT.
3. Строки: SELECT ... FOR UPDATE / NO KEY UPDATE / SHARE / KEY SHARE.
4. Deadlock сервер обрывает у одной транзакции: повтори. Блокируй в одном порядке.
5. Advisory: pg_advisory_lock(12345) на сессию, pg_advisory_xact_lock(12345) на транзакцию.
errors:
- Advisory-блокировка в запросе с LIMIT: сначала подзапрос.
- Долгая транзакция.
check:
- pg_locks: кто кого ждёт.
- Deadlock исчез.
src: https://www.postgresql.org/docs/current/explicit-locking.html (PostgreSQL License)

### vacuum-и-autovacuum-postgresql
name: VACUUM и autovacuum
keys: vacuum, autovacuum, раздувание таблицы, мёртвые строки, wraparound, vacuum full
desc: Зачем чистить таблицы и как не упереться в wraparound.
when: Таблица раздулась или пришли предупреждения про wraparound.
steps:
1. VACUUM убирает мёртвые версии, обновляет карту видимости, замораживает старые XID (32-битные, предел около 2 млрд).
2. VACUUM идёт параллельно с работой; VACUUM FULL берёт ACCESS EXCLUSIVE и копирует таблицу.
4. autovacuum_freeze_max_age по умолчанию 200 млн. WARNING за 100 млн до предела, при 3 млн сервер не выдаёт XID.
5. Лечение: закрой старые prepared-транзакции и слоты репликации, VACUUM всей базы.
errors:
- Выключить autovacuum.
- VACUUM FULL по расписанию.
check:
- SELECT datname, age(datfrozenxid) FROM pg_database;
- pg_stat_progress_vacuum.
src: https://www.postgresql.org/docs/current/routine-vacuuming.html (PostgreSQL License)

### pg-dump-и-pg-restore-postgresql
name: Бэкап pg_dump и pg_restore
keys: pg_dump, pg_restore, бэкап, дамп базы, восстановить базу, pg_dumpall
desc: Логическая копия базы и восстановление.
when: Нужен бэкап или перенос базы.
steps:
1. pg_dump dbname > dumpfile; восстановление: createdb -T template0 dbname; psql -X dbname < dumpfile
2. Стоп на ошибке: psql -X --set ON_ERROR_STOP=on dbname < dumpfile; одной транзакцией: psql -X -1 dbname < dumpfile
3. Сжатый: pg_dump -Fc dbname > filename; pg_restore -d dbname filename
4. Параллельно: pg_dump -j 4 -F d -f out.dir dbname; pg_restore -j 4 -d dbname out.dir
5. Роли: pg_dumpall --globals-only (pg_dump их не берёт). После восстановления ANALYZE;
errors:
- Роли не созданы заранее.
- -Fc файл через psql.
check:
- Таблицы и число строк совпадают.
- ANALYZE выполнен.
src: https://www.postgresql.org/docs/current/backup-dump.html (PostgreSQL License)

### непрерывная-архивация-и-pitr-postgresql
name: Архивация WAL и PITR
keys: pitr, восстановление на момент времени, archive_command, pg_basebackup, recovery.signal, restore_command
desc: Базовая копия плюс архив WAL возвращают базу на выбранное время.
when: Нужно откатить базу на момент до ошибки.
steps:
1. wal_level = replica, archive_mode = on, archive_command = 'test ! -f "/mnt/server/archivedir/%f" && cp "%p" "/mnt/server/archivedir/%f"'
3. Базовая копия: pg_basebackup (pg_wal/ не копировать).
4. Восстановление: очисти каталог данных, положи копию, restore_command = 'cp "/mnt/server/archivedir/%f" "%p"'
5. touch "$PGDATA/recovery.signal", запусти. Цель recovery_target_time позже конца копии.
errors:
- Забыть конфиги: WAL их не хранит.
- PITR от pg_dump.
check:
- Сегменты появляются в archivedir.
- recovery.signal исчез, данные на месте.
src: https://www.postgresql.org/docs/current/continuous-archiving.html (PostgreSQL License)

### роли-и-атрибуты-postgresql
name: Роли PostgreSQL и атрибуты
keys: роль, create role, create user, login, superuser, createdb, пароль, connection limit
desc: Роль это и пользователь, и группа.
when: Заводишь пользователя для приложения.
steps:
1. CREATE ROLE name LOGIN PASSWORD 'string'; CREATE USER то же, но с LOGIN по умолчанию.
2. Атрибуты: SUPERUSER, CREATEDB, CREATEROLE, REPLICATION (нужен LOGIN), BYPASSRLS.
3. CONNECTION LIMIT 10; -1 без лимита.
4. ALTER ROLE name NOLOGIN; ALTER ROLE myname SET enable_indexscan TO off; RESET убирает.
5. Роль наследует права ролей-родителей; NOINHERIT отключает. CREATEROLE не создаёт суперпользователей.
errors:
- SUPERUSER приложению.
- Настройки роли без LOGIN бесполезны.
check:
- \du показывает атрибуты.
- psql -U name входит.
src: https://www.postgresql.org/docs/current/role-attributes.html (PostgreSQL License)

### grant-права-на-таблицы-postgresql
name: GRANT: права на таблицы и схемы
keys: grant, revoke, права доступа, readonly пользователь, только чтение, alter default privileges
desc: Как выдать роли чтение или запись.
when: Нужна роль только для чтения.
steps:
1. GRANT USAGE ON SCHEMA app TO app_reader; без USAGE схема недоступна.
2. GRANT SELECT ON ALL TABLES IN SCHEMA app TO app_reader; только для существующих таблиц.
3. Будущие: ALTER DEFAULT PRIVILEGES IN SCHEMA app GRANT SELECT ON TABLES TO app_reader;
4. Колонки: GRANT SELECT (id, name) ON customers TO support; роль в роль: GRANT admins TO joe;
5. Права на таблицу не покрывают sequence: выдай отдельно. REVOKE отзывает.
errors:
- Забыть USAGE.
- Ждать, что ON ALL TABLES заденет новые таблицы.
check:
- \dp показывает права.
- Под ролью INSERT: permission denied.
src: https://www.postgresql.org/docs/current/sql-grant.html (PostgreSQL License)

### json-и-jsonb-типы-postgresql
name: json или jsonb и GIN-индекс
keys: jsonb, json, gin индекс json, оператор @>, jsonb_path_ops, jsonpath
desc: Какой JSON-тип брать и как ускорить поиск.
when: Ищешь по содержимому JSON-колонки.
steps:
1. Бери jsonb: json хранит текст, разбирает каждый раз, индекса нет.
2. Содержит: jdoc @> '{"company": "Magnafone"}'; ключ верхнего уровня: jdoc ? 'tags'.
3. CREATE INDEX idxgin ON api USING GIN (jdoc); (?, @>, @?, @@)
4. Меньше и быстрее, без ?: USING GIN (jdoc jsonb_path_ops). На ключ: GIN ((jdoc -> 'tags')).
5. Путь: (jdoc)['a']['b']; запись: UPDATE t SET jsonb_field['key'] = '1';
errors:
- ? по вложенному ключу: смотрит только верхний уровень.
- jsonb_field['key'] = 'value' без кавычек: нужно '"value"'.
check:
- EXPLAIN: Bitmap Index Scan по GIN.
- @> даёт ожидаемое.
src: https://www.postgresql.org/docs/current/datatype-json.html (PostgreSQL License)

### функции-json-postgresql
name: Функции и операторы JSON
keys: ->, ->>, #>>, jsonb_set, json_build_object, json_each, json_array_elements, достать поле из json
desc: Достать, изменить и развернуть JSON в SQL.
when: Нужно поле из JSON или массив в строки.
steps:
1. '{"a":1,"b":2}'::json ->> 'b' даёт 2 (текст); -> 'a' даёт JSON; -> 2 элемент массива.
2. Путь: '{"a": {"b": ["foo","bar"]}}'::json #>> '{a,b,1}' даёт bar.
3. jsonb: || склеивает, - 'a' убирает ключ.
4. jsonb_set('[{"f1":1,"f2":null},2]', '{0,f3}', '[2,3,4]') добавит f3.
5. В строки: json_array_elements('[1,true]'), json_each('{"a":"foo"}'), json_to_recordset(...) AS x(a int, b text). Сборка: json_build_object('foo', 1).
errors:
- Ждать ошибку на неверный путь: будет NULL.
- || массивов даёт один плоский массив, а не вложенный.
check:
- pg_typeof(результат).
- -> с кавычками, ->> без.
src: https://www.postgresql.org/docs/current/functions-json.html (PostgreSQL License)

### полнотекстовый-поиск-основы-postgresql
name: Полнотекстовый поиск: tsvector, tsquery
keys: полнотекстовый поиск, full text search, to_tsvector, to_tsquery, поиск по тексту, @@
desc: Как PostgreSQL ищет по естественному тексту.
when: Нужен поиск лучше LIKE.
steps:
1. Документ: to_tsvector('english', 'fat cats ate fat rats').
2. Запрос: to_tsquery('fat & rat'). Операторы: & и, | или, ! не, <-> следом, <2> через слово.
3. Совпадение: to_tsvector('fat cats ate fat rats') @@ to_tsquery('fat & rat') даёт t.
4. plainto_tsquery для простого текста, phraseto_tsquery('the cats ate the rats') для фразы.
5. Склеивая поля, бери coalesce. Язык по умолчанию: default_text_search_config.
errors:
- 'rats'::tsvector @@ to_tsquery('rat'): без нормализации не совпадёт.
- Не указать язык.
check:
- friend находит friends.
- \dF: конфигурации.
src: https://www.postgresql.org/docs/current/textsearch-intro.html (PostgreSQL License)

### индекс-для-поиска-по-тексту-postgresql
name: GIN-индекс для полнотекстового поиска
keys: gin индекс поиск, tsvector колонка, generated tsvector, быстрый поиск по тексту
desc: Ускорить полнотекстовый поиск индексом.
when: Поиск по таблице медленный.
steps:
1. CREATE INDEX pgweb_idx ON pgweb USING GIN (to_tsvector('english', body));
2. Запрос в той же форме: WHERE to_tsvector('english', body) @@ to_tsquery('english', 'friend').
3. to_tsvector(body) с одним аргументом индекс не использует.
4. Колонка: ALTER TABLE pgweb ADD COLUMN tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(title, '') || ' ' || coalesce(body, ''))) STORED;
5. CREATE INDEX textsearch_idx ON pgweb USING GIN (tsv);
errors:
- Конфигурация в индексе и запросе разная.
- Без coalesce при NULL.
check:
- EXPLAIN: Bitmap Index Scan.
- Колонка занимает место.
src: https://www.postgresql.org/docs/current/textsearch-tables.html (PostgreSQL License)

### оконные-функции-postgresql
name: Оконные функции (OVER)
keys: оконные функции, window function, over, partition by, row_number, нарастающий итог, топ в группе
desc: Считать по группе строк, не схлопывая их.
when: Топ-N в группе, нумерация, нарастающий итог.
steps:
1. avg(salary) OVER (PARTITION BY depname) даёт среднее по отделу рядом с каждой строкой.
2. row_number() OVER (PARTITION BY depname ORDER BY salary DESC) нумерует в группе.
3. sum(salary) OVER (ORDER BY salary): нарастающий итог; без ORDER BY окно вся группа.
4. Окна допустимы только в SELECT и ORDER BY. Топ-2: подзапрос с row_number AS pos и WHERE pos < 3.
5. Повтор окна: WINDOW w AS (PARTITION BY depname) и OVER w.
errors:
- Оконная функция в WHERE.
- Равные значения без доп. ORDER BY: порядок не определён.
check:
- Число строк не изменилось.
- У лучшей строки группы pos = 1.
src: https://www.postgresql.org/docs/current/tutorial-window.html (PostgreSQL License)

### cte-with-запросы-postgresql
name: WITH-запросы (CTE) и рекурсия
keys: cte, with запрос, with recursive, рекурсивный запрос, materialized, with delete returning
desc: Именованные подзапросы, рекурсия, изменения в WITH.
when: Запрос громоздкий, нужно обойти дерево.
steps:
1. WITH a AS (SELECT ...), b AS (SELECT ... FROM a) SELECT ... FROM b;
2. CTE встраивается, если ссылка одна; принудить: AS MATERIALIZED / NOT MATERIALIZED.
3. WITH RECURSIVE t(n) AS (VALUES (1) UNION ALL SELECT n+1 FROM t WHERE n < 100) SELECT sum(n) FROM t;
4. Циклы: после скобки CYCLE id SET is_cycle USING path.
5. WITH moved AS (DELETE FROM products WHERE ... RETURNING *) INSERT INTO products_log SELECT * FROM moved;
errors:
- Рекурсия на UNION без защиты от цикла.
- Части WITH с правками не видят друг друга.
check:
- Сумма из примера 5050.
- Без RETURNING данные не получить.
src: https://www.postgresql.org/docs/current/queries-with.html (PostgreSQL License)

### upsert-on-conflict-postgresql
name: UPSERT: ON CONFLICT
keys: upsert, on conflict, do update, do nothing, excluded, вставить или обновить, дубликат ключа
desc: При конфликте по ключу пропустить или обновить.
when: Повторная запись ключа не должна падать.
steps:
1. INSERT INTO distributors (did, dname) VALUES (7, 'Redline GmbH') ON CONFLICT (did) DO NOTHING;
2. ... ON CONFLICT (did) DO UPDATE SET dname = EXCLUDED.dname; EXCLUDED это предложенная строка.
3. Для DO UPDATE цель обязательна: колонки с уникальным индексом или ON CONSTRAINT имя.
4. Условие обновления: DO UPDATE SET ... WHERE d.zipcode <> '21201';
5. RETURNING old.dname, new.dname; пропущенные строки не возвращаются.
errors:
- Две строки одного INSERT с одним ключом: cardinality violation.
- Нет уникального индекса.
check:
- Повторный запуск не плодит дубли.
- RETURNING показывает значения.
src: https://www.postgresql.org/docs/current/sql-insert.html (PostgreSQL License)

### ограничения-таблицы-postgresql
name: Ограничения и внешние ключи
keys: constraint, check, unique, primary key, foreign key, on delete cascade, deferrable
desc: Какие ограничения есть и как работают внешние ключи.
when: Проектируешь таблицу.
steps:
1. price numeric CONSTRAINT positive_price CHECK (price > 0); NULL проходит.
2. UNIQUE (a, c) строит B-tree; NULL различны, NULLS NOT DISTINCT считает равными. PRIMARY KEY = UNIQUE + NOT NULL, один на таблицу.
3. product_no integer REFERENCES products (product_no) ON DELETE RESTRICT | CASCADE | SET NULL | SET DEFAULT; по умолчанию NO ACTION.
4. Индекс на ссылающуюся колонку добавь сам.
5. Отложить: DEFERRABLE INITIALLY DEFERRED (RESTRICT нельзя).
errors:
- Внешний ключ без индекса на большой таблице.
- Безымянные.
check:
- \d показывает ограничения.
- Неверная вставка падает с именем.
src: https://www.postgresql.org/docs/current/ddl-constraints.html (PostgreSQL License)

### партиционирование-таблиц-postgresql
name: Партиционирование таблицы
keys: партиции, partition by range, секционирование, detach partition, partition pruning
desc: Разбить огромную таблицу по диапазону, списку или хешу.
when: Таблица больше памяти сервера.
steps:
1. CREATE TABLE measurement (logdate date not null, peaktemp int) PARTITION BY RANGE (logdate);
2. CREATE TABLE m_2006_02 PARTITION OF measurement FOR VALUES FROM ('2006-02-01') TO ('2006-03-01'); верх не включён.
3. ALTER TABLE measurement DETACH PARTITION m_2006_02 CONCURRENTLY; перед ATTACH добавь CHECK по границам.
4. PRIMARY KEY и UNIQUE обязаны включать ключ партиционирования.
5. enable_partition_pruning отсекает лишнее по WHERE.
errors:
- Тысячи партиций.
- Нет условия по ключу: все партиции.
check:
- EXPLAIN по дате: одна партиция.
- Старый месяц: DROP TABLE.
src: https://www.postgresql.org/docs/current/ddl-partitioning.html (PostgreSQL License)

### быстрая-загрузка-данных-postgresql
name: Быстрая загрузка больших данных
keys: bulk load, copy, быстрая вставка, загрузить много строк, maintenance_work_mem, max_wal_size
desc: Загрузить миллионы строк за минуты.
when: Грузишь много строк или восстанавливаешь дамп.
steps:
1. COPY my_table FROM '/path/data.csv' WITH (FORMAT csv); вместо тысяч INSERT; иначе INSERT в одной транзакции.
2. Индексы создавай после загрузки; внешние ключи на время сними.
3. SET maintenance_work_mem = '1GB'; ускоряет CREATE INDEX.
4. ALTER SYSTEM SET max_wal_size = '16GB'; SELECT pg_reload_conf();
5. pg_restore -j 4 -d newdb dumpdir; -1 откатит всё при ошибке. В конце ANALYZE my_table;
errors:
- Выключить WAL-архив и не сделать новую копию.
- Грузить с включёнными индексами.
check:
- Время загрузки упало.
- Планы после ANALYZE нормальные.
src: https://www.postgresql.org/docs/current/populate.html (PostgreSQL License)

### память-shared-buffers-work-mem-postgresql
name: Память: shared_buffers и work_mem
keys: shared_buffers, work_mem, maintenance_work_mem, настройка postgresql, hash_mem_multiplier
desc: Основные параметры памяти и значения по умолчанию.
when: Настраиваешь сервер или сортировка уходит на диск.
steps:
1. shared_buffers: 128MB по умолчанию; на сервере от 1 ГБ начни с 25% RAM, больше 40% вряд ли поможет; нужен рестарт.
2. work_mem: 4MB по умолчанию, лимит на одну сортировку или хеш, не на запрос; операций и сессий много.
3. hash_mem_multiplier 2.0: хеш берёт work_mem на множитель.
4. maintenance_work_mem 64MB: VACUUM, CREATE INDEX.
5. Параллельный воркер берёт свой work_mem.
errors:
- Глобально work_mem в гигабайты.
- Менять shared_buffers без рестарта.
check:
- EXPLAIN ANALYZE без Sort Method: external merge Disk.
- SHOW shared_buffers;
src: https://www.postgresql.org/docs/current/runtime-config-resource.html (PostgreSQL License)

### pg-stat-statements-медленные-запросы-postgresql
name: pg_stat_statements: тяжёлые запросы
keys: pg_stat_statements, топ медленных запросов, total_exec_time, mean_exec_time, что грузит базу
desc: Расширение собирает статистику по типам запросов.
when: База нагружена, виновник неизвестен.
steps:
1. postgresql.conf: shared_preload_libraries = 'pg_stat_statements'; перезапуск.
2. CREATE EXTENSION pg_stat_statements; в нужной базе.
3. SELECT query, calls, total_exec_time, mean_exec_time, rows FROM pg_stat_statements ORDER BY total_exec_time DESC LIMIT 10;
4. Без редких: WHERE calls > 100 ORDER BY mean_exec_time DESC.
5. Сброс: pg_stat_statements_reset(); лимит 5000 запросов (pg_stat_statements.max).
errors:
- Без перезапуска сервера.
- Смотреть только mean.
check:
- count(*) из вьюхи больше нуля.
- Топ-запрос разбери EXPLAIN.
src: https://www.postgresql.org/docs/current/pgstatstatements.html (PostgreSQL License)

### psql-команды-и-ключи-postgresql
name: psql: ключи и команды
keys: psql, \dt, \d, \l, \c, \copy, \x, подключиться к базе, список таблиц
desc: Основные ключи и мета-команды psql.
when: Работаешь с базой из консоли.
steps:
1. psql -h host -p 5432 -U user -d dbname или psql postgresql://user@host:5433/mydb?sslmode=require
2. psql -c 'SELECT 1'; psql -f file.sql; psql -1 -v ON_ERROR_STOP=1 -f migrate.sql
3. \l базы, \dt таблицы, \di индексы, \dn схемы, \du роли, \df функции; \d имя и \d+ имя описывают объект.
4. \c dbname смена базы, \conninfo соединение, \x расширенный вывод, \i file, \e редактор, \q выход.
5. \copy читает локальные файлы без прав суперпользователя.
errors:
- COPY вместо \copy: файл ищется на сервере.
- Скрипт без ON_ERROR_STOP идёт дальше после ошибки.
check:
- \conninfo показывает нужную базу.
- Код 3 при ошибке с ON_ERROR_STOP.
src: https://www.postgresql.org/docs/current/app-psql.html (PostgreSQL License)

### типы-даты-и-времени-postgresql
name: Дата и время, timestamptz
keys: timestamptz, timestamp, часовой пояс, time zone, interval, at time zone, datestyle
desc: Чем timestamp отличается от timestamptz.
when: Хранишь время событий.
steps:
1. timestamptz хранится в UTC (8 байт), показывается в зоне сессии TimeZone; timestamp без зоны зону игнорирует.
2. TIMESTAMP '2004-10-19 10:23:54+02' зону отбрасывает; нужно TIMESTAMP WITH TIME ZONE '...'.
3. Дата в ISO: 1999-01-08; 1/8/1999 зависит от DateStyle (MDY, DMY).
4. timestamptz '2014-06-04 12:00 America/New_York' AT TIME ZONE 'UTC'.
5. Интервал: '1 year 2 months 3 days' или P1Y2M3DT4H5M6S. Вместо 'tomorrow' пиши CURRENT_DATE + 1.
errors:
- timestamp без зоны для событий из разных регионов.
- EST вместо America/New_York: летнее время потеряется.
check:
- SHOW TimeZone;
- Вывод меняется при SET TimeZone.
src: https://www.postgresql.org/docs/current/datatype-datetime.html (PostgreSQL License)

### генерируемые-колонки-postgresql
name: Генерируемые колонки
keys: generated column, generated always as, stored, virtual, вычисляемая колонка
desc: Значение колонки считает база из других колонок.
when: Поле всегда равно формуле от других полей.
steps:
1. CREATE TABLE people (height_cm numeric, height_in numeric GENERATED ALWAYS AS (height_cm / 2.54) STORED);
2. STORED считается при записи и занимает место; VIRTUAL при чтении; без слова колонка виртуальная.
3. Вписать значение нельзя, только DEFAULT: INSERT INTO people (height_cm, height_in) VALUES (180, DEFAULT);
4. Только immutable-функции, без подзапросов и других генерируемых колонок.
5. DEFAULT и identity на неё нельзя.
errors:
- random() или now() в выражении.
- Писать значение вручную.
check:
- После UPDATE height_cm колонка пересчиталась.
- \d: generated always as.
src: https://www.postgresql.org/docs/current/ddl-generated-columns.html (PostgreSQL License)

### row-level-security-postgresql
name: Политики строк (row level security)
keys: row level security, rls, create policy, политика доступа к строкам, force row level security
desc: База сама фильтрует строки по пользователю.
when: Пользователь не должен видеть чужие строки.
steps:
1. ALTER TABLE accounts ENABLE ROW LEVEL SECURITY; без политик запрещено всё.
2. CREATE POLICY account_managers ON accounts TO managers USING (manager = current_user);
3. USING фильтрует чтение и UPDATE/DELETE; WITH CHECK записываемые.
4. Обычные политики по OR; AS RESTRICTIVE по AND.
5. Суперпользователь и BYPASSRLS обходят; владелец тоже, пока нет ALTER TABLE accounts FORCE ROW LEVEL SECURITY;
errors:
- Подзапрос в политике при READ COMMITTED: гонка.
- Забыть про владельца.
check:
- Роль видит только свои строки.
- SET row_security = off даёт ошибку, а не тихо урезает.
src: https://www.postgresql.org/docs/current/ddl-rowsecurity.html (PostgreSQL License)

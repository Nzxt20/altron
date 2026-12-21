# область: бэкенд и код — продвинутый

### asyncio-taskgroup-таймаут-отмена
name: asyncio: TaskGroup, таймауты и отмена
keys: asyncio, TaskGroup, gather, asyncio.timeout, отмена задачи, CancelledError, wait_for
desc: Параллельные корутины с таймаутом и корректной отменой без «висящих» задач.
when: Нужно запустить несколько await одновременно и не потерять ошибки.
steps:
1. Python 3.11+: `async with asyncio.TaskGroup() as tg: t = tg.create_task(coro())` — при ошибке одной задачи остальные отменяются.
2. Результат читай после выхода из блока: `t.result()`.
3. Таймаут на кусок кода: `async with asyncio.timeout(5):` (бросает TimeoutError).
4. Старый стиль: `await asyncio.gather(*cs, return_exceptions=True)` — ошибки придут как значения, проверяй их.
5. Ловя CancelledError, сделай очистку и пробрось дальше: `raise`.
6. Ссылку на фоновую задачу храни (set), иначе её соберёт GC.
errors:
- Задача пропала молча: нет ссылки на create_task, храни в set и вешай add_done_callback.
- gather скрыл ошибку: ставь return_exceptions=True и проверяй isinstance(r, Exception).
check:
- Тест: одна задача падает, остальные отменены, выход из блока быстрый.

### asyncio-не-блокировать-цикл-to-thread
name: Не блокировать цикл asyncio
keys: блокирует event loop, asyncio.to_thread, run_in_executor, time.sleep в async, медленный цикл, debug asyncio
desc: Блокирующий код вынесен в поток, цикл остаётся отзывчивым.
when: Сервер на async «замирает» при запросе к диску, requests или тяжёлой функции.
steps:
1. Найди блок: запусти с `PYTHONASYNCIODEBUG=1` или `asyncio.run(main(), debug=True)` — в логе «took X seconds».
2. Вместо `time.sleep` — `await asyncio.sleep`.
3. Синхронную библиотеку (requests, sqlite3, чтение файла) оборачивай: `await asyncio.to_thread(func, arg)`.
4. Тяжёлое CPU — в процесс: `loop.run_in_executor(ProcessPoolExecutor(), f, x)`.
5. Вместо requests используй httpx.AsyncClient.
6. Ограничь параллелизм `asyncio.Semaphore(10)`.
errors:
- to_thread всё равно тормозит: функция CPU-тяжёлая, GIL мешает, нужен процесс.
- Запросы встали в очередь: в потоке sqlite3 на одном соединении, делай соединение на поток.
check:
- Параллельно с тяжёлым вызовом /health отвечает за миллисекунды.

### gil-потоки-процессы-asyncio-выбор
name: Потоки, процессы или asyncio
keys: GIL, threading, multiprocessing, asyncio, что выбрать, параллелизм Python, CPU-bound, IO-bound
desc: Правильный выбор модели параллелизма под тип нагрузки.
when: Нужно ускорить код и непонятно, что взять.
steps:
1. Сначала измерь: что ждёт — сеть/диск (I/O) или считает процессор (CPU).
2. Много сетевых запросов: asyncio (тысячи задач) или ThreadPool (десятки, если библиотека синхронная).
3. Чистый Python-счёт: процессы (`ProcessPoolExecutor`), GIL не даёт потокам считать параллельно.
4. numpy, hashlib, zlib, I/O отпускают GIL — потоки подходят.
5. Процессам данные копируются (pickle): передавай мелкие аргументы и пути, не гигабайты.
6. На macOS процессы стартуют через spawn: код запуска держи под `if __name__ == "__main__":`.
errors:
- Процессы медленнее одного: накладные расходы pickle, дели на крупные куски.
- Бесконечное порождение процессов на macOS: нет защиты `__main__`.
check:
- Замер времени до и после на реальных данных через time.perf_counter.

### concurrent-futures-пул-задач
name: concurrent.futures: пул задач
keys: ThreadPoolExecutor, ProcessPoolExecutor, as_completed, executor.map, future, пул потоков
desc: Пакетная обработка списка элементов в пуле с обработкой ошибок.
when: Есть список однотипных задач (скачать, посчитать), их надо сделать параллельно.
steps:
1. `with ThreadPoolExecutor(max_workers=8) as ex:` — выход из блока ждёт всех.
2. `futs = {ex.submit(fn, x): x for x in items}`.
3. `for f in as_completed(futs, timeout=60):` — результаты по мере готовности.
4. Ошибку лови на `f.result()`: `try/except Exception` и пиши, какой x упал.
5. Если порядок важен — `ex.map(fn, items)`.
6. Размер пула: для сети 8–32, для процессов `os.cpu_count()`.
errors:
- Исключение не видно: без вызова result() оно проглочено.
- Программа не завершается по Ctrl+C: вызывай `ex.shutdown(cancel_futures=True)`.
check:
- Из 100 задач с 3 падениями получаешь 97 результатов и 3 записи в лог.

### очередь-и-воркеры-queue-thread
name: Очередь и фоновые воркеры
keys: queue.Queue, asyncio.Queue, воркер, producer consumer, фоновый поток, sentinel
desc: Продюсер кладёт задачи, пул воркеров разбирает их и корректно останавливается.
when: Нужно разгрузить основной код фоновой обработкой.
steps:
1. `q = queue.Queue(maxsize=100)` — лимит даёт backpressure.
2. Воркер: `while True: item = q.get(); if item is None: break; try: handle(item) finally: q.task_done()`.
3. Запусти N потоков `threading.Thread(target=worker, daemon=True)`.
4. Остановка: положи N раз `None`, затем `q.join()`.
5. В asyncio то же с `asyncio.Queue` и `asyncio.create_task(worker())`.
6. Исключения внутри handle лови и логируй, иначе воркер умрёт.
errors:
- Воркер молча умер: нет try/except вокруг handle.
- Очередь растёт без конца: нет maxsize, продюсер быстрее воркеров.
check:
- После `q.join()` все задачи обработаны, потоки завершились.

### lock-rlock-гонки-и-deadlock
name: Lock, гонки и deadlock
keys: threading.Lock, RLock, race condition, гонка данных, deadlock, взаимная блокировка, потокобезопасность
desc: Общие данные защищены блокировкой без взаимных зависаний.
when: Несколько потоков меняют один словарь, счётчик или файл.
steps:
1. Операции вида `x += 1` и check-then-set не атомарны: оберни в `with lock:`.
2. Держи блокировку минимально: только доступ к данным, без сети и диска внутри.
3. RLock нужен, если функция под локом вызывает другую, берущую тот же лок.
4. Несколько локов всегда бери в одном порядке — так нет deadlock.
5. Лучше без общих данных: передавай через `queue.Queue`.
6. Для зависаний: `faulthandler.dump_traceback_later(30)` покажет, где стоят потоки.
errors:
- Всё встало: два потока взяли локи A и B в разном порядке, унифицируй порядок.
- Лок не отпущен после ошибки: всегда `with`, а не acquire/release.
check:
- Стресс-тест на 50 потоков и 100k инкрементов даёт точную сумму.

### sqlite-wal-busy-timeout-нагрузка
name: SQLite под нагрузкой: WAL и таймауты
keys: sqlite database is locked, WAL, busy_timeout, PRAGMA journal_mode, один писатель, короткие транзакции
desc: SQLite выдерживает параллельное чтение и запись без ошибок «database is locked».
when: Несколько потоков или процессов пишут в одну базу.
steps:
1. При открытии: `PRAGMA journal_mode=WAL;`, `PRAGMA synchronous=NORMAL;`, `PRAGMA busy_timeout=5000;`.
2. Либо `sqlite3.connect(path, timeout=5)`.
3. Транзакции короткие: не держи открытую запись при сетевых вызовах и LLM.
4. Пиши из одного места (один поток-писатель с очередью), читать можно отовсюду.
5. Запись, которую точно будешь делать, начинай с `BEGIN IMMEDIATE`, чтобы не получить ошибку при апгрейде блокировки.
6. Соединение на поток, не делись одним между потоками.
errors:
- database is locked: долгая транзакция или нет busy_timeout.
- Растёт файл -wal: есть вечный читатель, закрой курсоры, `PRAGMA wal_checkpoint(TRUNCATE)`.
check:
- 8 потоков по 1000 вставок проходят без исключений.

### sqlite-очередь-задач-без-брокера
name: Очередь задач на SQLite
keys: очередь в SQLite, job queue, без Redis, claim задачи, UPDATE RETURNING, фоновые задачи
desc: Надёжная очередь задач в таблице с захватом без дублей.
when: Нужны фоновые задачи, а ставить Redis или Celery не хочется.
steps:
1. Таблица `jobs(id, payload, status, run_at, attempts, locked_until)` и индекс по `(status, run_at)`.
2. Постановка: `INSERT ... status='new'`.
3. Захват атомарно: `UPDATE jobs SET status='run', locked_until=? WHERE id=(SELECT id FROM jobs WHERE status='new' AND run_at<=? ORDER BY run_at LIMIT 1) RETURNING *`.
4. По итогу ставь `done` или `attempts+1` и новый run_at (backoff).
5. Зависшие: раз в минуту возвращай `run` с истёкшим locked_until в `new`.
6. Обработчики делай идемпотентными.
errors:
- Задачу взяли двое: захват не одним UPDATE, переделай.
- Задача крутится вечно: нет лимита attempts, переводи в `dead`.
check:
- Два воркера на 100 задач выполняют каждую ровно один раз.

### sqlite-fts5-bm25-ранжирование
name: SQLite FTS5 и bm25
keys: FTS5, полнотекстовый поиск SQLite, bm25, MATCH, tokenize unicode61, ранжирование, snippet
desc: Быстрый поиск по тексту с ранжированием по релевантности.
when: Нужен поиск по заметкам, документам, памяти без внешнего движка.
steps:
1. `CREATE VIRTUAL TABLE docs USING fts5(title, body, tokenize='unicode61 remove_diacritics 2');`
2. Заполняй вставкой; для внешней таблицы — `content='t', content_rowid='id'` и триггеры.
3. Поиск: `SELECT rowid, bm25(docs, 5.0, 1.0) AS s FROM docs WHERE docs MATCH ? ORDER BY s LIMIT 20;` — меньше значит лучше, веса столбцов в аргументах.
4. Слова запроса бери в кавычки и соединяй через OR, иначе спецсимволы дают syntax error.
5. Префикс: `слов*`; подсветка: `snippet(docs, 1, '[', ']', '…', 10)`.
6. Для русской морфологии нормализуй слова сам.
errors:
- syntax error в MATCH: в запросе есть `"`, `-`, `:`, экранируй.
- Поиск не находит формы слова: нужна нормализация/стемминг.
check:
- Запрос с точной фразой в title выше записей с совпадением только в body.

### sqlite-миграции-user-version
name: Миграции схемы SQLite без простоя
keys: миграция SQLite, user_version, ALTER TABLE, схема базы, апгрейд базы, ADD COLUMN
desc: Версионированные миграции, которые применяются один раз и безопасно.
when: Меняешь таблицы в живой базе приложения.
steps:
1. Версию храни в `PRAGMA user_version`.
2. Список миграций: `MIGRATIONS = [sql1, sql2, ...]`, номер = индекс+1.
3. При старте: прочти версию, примени недостающие в одной транзакции, обнови `PRAGMA user_version=N`.
4. Добавление столбца: `ALTER TABLE t ADD COLUMN c TEXT DEFAULT ''` — мгновенно.
5. Сложные изменения: создай новую таблицу, `INSERT ... SELECT`, `DROP`, `RENAME`.
6. Перед миграцией копия: `VACUUM INTO 'backup.db'`.
errors:
- Миграция упала наполовину: нет транзакции, оберни в BEGIN/COMMIT.
- Два процесса мигрируют одновременно: бери `BEGIN IMMEDIATE` и перечитывай версию внутри.
check:
- Прогон на копии боевой базы, затем повторный запуск ничего не меняет.

### lru-cache-и-ttl-кэш-руками
name: Кэш: lru_cache и TTL руками
keys: functools.lru_cache, cache, TTL кэш, инвалидация кэша, cache_clear, мемоизация
desc: Кэширование дорогих вызовов с временем жизни и сбросом.
when: Одну и ту же функцию зовут часто с теми же аргументами.
steps:
1. Чистая функция с hashable аргументами: `@functools.lru_cache(maxsize=512)`; сброс `f.cache_clear()`.
2. Не кэшируй методы с `self` без нужды (держит объект в памяти).
3. TTL руками: `cache = {}`; `v, t = cache.get(k, (None, 0)); if time.monotonic() - t < ttl: return v`.
4. Иначе считай и сохраняй `(value, time.monotonic())`.
5. Ограничь размер: при превышении удаляй старейшие (`OrderedDict.popitem(last=False)`).
6. Инвалидация: при записи данных удаляй ключ сразу, не жди TTL.
errors:
- Отдаются устаревшие данные: нет инвалидации при изменении источника.
- Память растёт: нет maxsize у ручного кэша.
check:
- Второй вызов быстрее первого, после изменения данных возвращается новое.

### cprofile-py-spy-perf-counter
name: Профилирование: cProfile и py-spy
keys: профилирование, cProfile, py-spy, perf_counter, медленный код, flame graph, snakeviz
desc: Находим, на что реально уходит время, до любых оптимизаций.
when: Код медленный, и непонятно где.
steps:
1. Грубо: `t=time.perf_counter(); ...; print(time.perf_counter()-t)`.
2. Скрипт целиком: `python -m cProfile -o out.prof script.py`.
3. Читай: `python -c "import pstats; pstats.Stats('out.prof').sort_stats('cumtime').print_stats(20)"`.
4. Работающий процесс без остановки: `py-spy dump --pid PID` или `py-spy record -o flame.svg --pid PID` (на macOS нужен sudo).
5. Смотри строки с большим tottime и числом вызовов (ncalls).
6. Правь одно место, замеряй снова.
errors:
- Профиль показывает ожидание сети: оптимизируй запросы, а не Python.
- py-spy не подключается: нет прав, запусти через sudo.
check:
- Время участка уменьшилось на замере до/после.

### tracemalloc-утечка-памяти
name: Поиск утечки памяти: tracemalloc
keys: утечка памяти, tracemalloc, memory leak, растёт память, snapshot, gc, objgraph
desc: Находим строку кода, которая накапливает память.
when: Процесс со временем раздувается.
steps:
1. В начале: `import tracemalloc; tracemalloc.start(10)`.
2. Сними `s1 = tracemalloc.take_snapshot()`, прогони нагрузку, `s2 = tracemalloc.take_snapshot()`.
3. `for st in s2.compare_to(s1, 'lineno')[:15]: print(st)` — строки с наибольшим приростом.
4. Типовые виновники: глобальный список/словарь/кэш без лимита, подписки, замыкания, логи в памяти.
5. Исправь: лимит (`deque(maxlen=N)`), `weakref`, чистка по TTL.
6. Контроль: `gc.collect()` и повторный замер.
errors:
- Прирост в самом tracemalloc: сравнивай два снимка, а не один.
- Память растёт вне Python: смотри C-расширения, numpy-буферы, модели.
check:
- Под 10-кратной нагрузкой прирост памяти остановился.

### ускорение-горячего-кода-numpy
name: Ускорение горячего кода
keys: оптимизация Python, numpy векторизация, set вместо list, алгоритм сложность, горячий цикл
desc: Ускорение по порядку: алгоритм, структуры, векторизация.
when: Профиль показал, что тормозит один участок.
steps:
1. Алгоритм: убери вложенные циклы O(n²), считай один раз вне цикла.
2. Структуры: поиск `x in list` замени на `set`/`dict`; очередь — `collections.deque`.
3. Строки склеивай через `"".join(parts)`, не `+=` в цикле.
4. Числа массивами: `np.dot`, `a @ b`, маски `a[a>0]` вместо циклов.
5. Пакетируй обращения к базе: один `executemany`/`IN (...)`.
6. Только после этого — кэш, потоки, Cython.
errors:
- Оптимизировал не то: сначала профиль (cProfile), потом правки.
- numpy медленнее на малых данных: накладные расходы, векторизуй крупные массивы.
check:
- Замер до/после на тех же данных, результат функции идентичен.

### dataclass-против-pydantic
name: dataclass или pydantic
keys: dataclass, pydantic, BaseModel, валидация данных, TypedDict, slots, frozen
desc: Выбор между лёгкой структурой и валидируемой моделью.
when: Нужно описать объект данных и непонятно, чем.
steps:
1. Внутренние данные кода, доверенные: `@dataclass(slots=True, frozen=True)` — быстро, без зависимостей.
2. Данные снаружи (JSON из API, ввод, конфиг): pydantic `BaseModel` — проверит типы и приведёт значения.
3. Для словаря с известными ключами без классов: `TypedDict` (только подсказки типов).
4. Значение по умолчанию изменяемое: `field(default_factory=list)`, не `[]`.
5. Pydantic v2: `Model.model_validate(data)`, `m.model_dump()`.
6. Границу делай одну: снаружи pydantic, внутри dataclass.
errors:
- Общий список у всех объектов: изменяемый default, нужен default_factory.
- dataclass не проверяет типы: это нормально, проверяй на границе.
check:
- Неверные данные на входе дают понятную ошибку валидации, а не падение в глубине.

### циклические-импорты-лечение
name: Циклические импорты
keys: circular import, циклический импорт, ImportError, partially initialized module, TYPE_CHECKING
desc: Разрыв цикла между модулями без костылей.
when: Ошибка «cannot import name … partially initialized module».
steps:
1. Нарисуй цикл из трейсбека: A импортирует B, B импортирует A.
2. Вынеси общее (типы, константы, функции) в третий модуль, который ничего не импортирует из A и B.
3. Только для подсказок типов: `from __future__ import annotations` и `if TYPE_CHECKING: from a import X`.
4. Если нужно на лету: импорт внутрь функции.
5. Вместо `from a import f` используй `import a` и `a.f()` — берётся при вызове.
6. Держи слои: ядро не импортирует интерфейс.
errors:
- Ошибка зависит от порядка запуска: цикл есть, ищи его, не меняй порядок импортов.
- TYPE_CHECKING и isinstance: имя нужно в рантайме, импорт переноси внутрь функции.
check:
- `python -c "import пакет.модуль"` для каждого модуля отдельно проходит.

### env-секреты-не-в-логах
name: Секреты: .env и не в логах
keys: .env, секреты, API ключ, os.environ, python-dotenv, .gitignore, утечка ключа, маскирование
desc: Ключи хранятся вне кода и не попадают в git и логи.
when: В проекте появляются токены и пароли.
steps:
1. Секреты в `.env`, а в git лежит `.env.example` с пустыми значениями; `.env` в `.gitignore`.
2. Читай `os.environ["KEY"]` (упадёт сразу, если нет); с `python-dotenv`: `load_dotenv()`.
3. На Mac: можно держать в Keychain (`security add-generic-password`).
4. Не логируй заголовки и тела с ключами; маскируй `key[:4]+"…"`.
5. В исключениях не печатай полный URL с токеном в query.
6. Утекло: сразу перевыпусти ключ, удаление из git не спасает; проверка `git log -S "sk-"`.
errors:
- Ключ ушёл в коммит: перевыпусти, затем чисти историю.
- Переменная пустая в сервисе launchd/systemd: окружение там другое, задай явно.
check:
- `git grep -I "sk-\|api_key="` не находит значений; в логах нет ключей.

### logging-уровни-ротация-json
name: Логирование правильно
keys: logging, уровни логов, RotatingFileHandler, структурные логи, logger name, exception, extra
desc: Логи с уровнями, ротацией и контекстом.
when: Надо понимать, что происходило в приложении после факта.
steps:
1. В модуле: `log = logging.getLogger(__name__)`; настройка один раз в точке входа.
2. Уровни: DEBUG детали, INFO события, WARNING странное, ERROR сбой операции.
3. Ошибки: `log.exception("не вышло %s", id)` внутри except — вместе с трейсбеком.
4. Форматируй лениво: `log.info("x=%s", x)`, не f-строкой.
5. Файл с ротацией: `RotatingFileHandler(path, maxBytes=5_000_000, backupCount=5)`.
6. Добавляй контекст (id запроса, задача) и пиши строки в одном формате, можно JSON.
errors:
- Логи дублируются: хэндлеры добавлены повторно или включён propagate.
- Диск забит: нет ротации.
check:
- Одна ошибка даёт одну запись с трейсбеком и идентификатором операции.

### retry-backoff-jitter
name: Retry с backoff и jitter
keys: retry, повтор запроса, exponential backoff, jitter, 429, 503, tenacity, Retry-After
desc: Повторы сбойных запросов, которые не добивают сервер.
when: Внешний API временно падает или режет по лимиту.
steps:
1. Повторяй только временные ошибки: таймаут, соединение, 429, 500, 502, 503, 504; 400/401/404 не повторяй.
2. Задержка: `min(cap, base * 2**n) * random.uniform(0.5, 1)`.
3. Если есть заголовок `Retry-After` — уважай его.
4. Лимит попыток 3–5 и общий дедлайн.
5. Повторять можно только идемпотентные операции (см. ключ идемпотентности).
6. Каждый повтор пиши в лог с номером попытки.
errors:
- Лавина запросов: нет jitter, все клиенты повторяют одновременно.
- Дубли заказов/записей: повтор не идемпотентной операции.
check:
- Мок отдаёт 503 дважды и 200: код делает 3 вызова с растущими паузами.

### таймауты-идемпотентность-сеть
name: Таймауты и идемпотентность
keys: таймаут запроса, idempotency key, идемпотентность, requests timeout, дубли операций, connect read timeout
desc: Сетевые вызовы не зависают, а повторы не дублируют действия.
when: Пишешь код, который ходит во внешние сервисы или принимает вебхуки.
steps:
1. Таймаут на каждый сетевой вызов: `httpx.Timeout(10, connect=3)`; в requests обязательно `timeout=`.
2. Для всей операции — общий дедлайн: `asyncio.timeout(30)`.
3. Операцию записи делай идемпотентной: ключ (uuid) приходит от клиента.
4. В базе: `UNIQUE(idempotency_key)`; при повторе `INSERT OR IGNORE`, затем отдай прежний результат.
5. Вебхуки обрабатывай по id события, повторные пропускай.
6. UPSERT вместо «проверь и вставь».
errors:
- Зависший поток: вызов без timeout.
- Двойное списание/запись: нет уникального ключа операции.
check:
- Одна и та же операция, отправленная дважды, меняет данные один раз.

### graceful-shutdown-сигналы
name: Graceful shutdown и сигналы
keys: SIGTERM, SIGINT, graceful shutdown, signal.signal, корректная остановка, atexit, asyncio сигналы
desc: Сервис по сигналу заканчивает работу аккуратно и сохраняет данные.
when: Сервис крутится в фоне и его перезапускают (launchd, systemd, Ctrl+C).
steps:
1. Общий флаг: `stop = threading.Event()`.
2. `signal.signal(signal.SIGTERM, lambda *_: stop.set())` и то же для SIGINT.
3. Циклы пиши как `while not stop.is_set(): ...; stop.wait(1)` — не `sleep`.
4. В asyncio: `loop.add_signal_handler(signal.SIGTERM, ev.set)`.
5. После флага: перестань принимать новое, доделай текущее с лимитом ~10 с, закрой базу и файлы.
6. Освобождение ресурсов — в `finally`.
errors:
- Процесс убивается через SIGKILL: останов дольше таймаута системы, сократи.
- Обработчик сигнала делает тяжёлое: только ставь флаг.
check:
- `kill -TERM PID` завершает процесс за секунды, данные записаны.

### subprocess-безопасно-таймаут
name: subprocess безопасно
keys: subprocess.run, shell=True, timeout, capture_output, shlex, инъекция команд, Popen
desc: Запуск внешних команд без инъекций и зависаний.
when: Из Python надо вызвать утилиту (ffmpeg, git, osascript).
steps:
1. Аргументы списком: `subprocess.run(["git", "log", "-1"], ...)`, без `shell=True`.
2. Всегда `timeout=60`, `capture_output=True`, `text=True`, `check=False`.
3. Смотри `r.returncode` и `r.stderr`; при ошибке логируй хвост stderr.
4. Пользовательские значения в аргументах: ставь `--` перед ними и не давай началу быть `-`.
5. Если нужна оболочка: `shlex.quote(x)` для каждой части.
6. Долгий вывод читай построчно через `Popen(stdout=PIPE)`.
errors:
- Зависание на выводе: большой вывод + PIPE без чтения, используй run/communicate.
- FileNotFoundError: команды нет в PATH, дай полный путь.
check:
- Имя файла `a; rm -rf x` не выполняется как команда.

# область: конспект Node.js docs (MIT)


### event-loop-фазы-nextick-node
name: Event loop: фазы и nextTick
keys: event loop, цикл событий, process.nextTick, setImmediate, setTimeout 0, фазы event loop
desc: Цикл проходит фазы и запускает колбэки; порядок зависит от места вызова.
when: Не ясно, в каком порядке выполнятся колбэки.
src: https://nodejs.org/en/learn/asynchronous-work/event-loop-timers-and-nexttick (MIT)
steps:
1. Фазы: timers, pending callbacks, idle/prepare, poll, check, close callbacks.
2. timers — setTimeout и setInterval, poll — ввод-вывод, check — setImmediate.
3. process.nextTick вне цикла: очередь идёт после текущей операции.
4. В основном модуле порядок setTimeout(0) и setImmediate не задан; в I/O-колбэке setImmediate первый.
5. Таймер — минимальная задержка: занятый цикл сдвигает её.
errors:
- Рекурсивный nextTick: цикл не дойдёт до poll.
- Ждать точного таймера.
check:
- В I/O-колбэке сначала immediate, потом timeout.
- Нет долгих синхронных колбэков.

### асинхронный-поток-колбэки-node
name: Асинхронный поток и колбэки
keys: callback, колбэк, callback hell, асинхронность node, неблокирующий, async flow, последовательность функций
desc: JavaScript не блокирует главный поток, поэтому долгие операции делают через колбэки.
when: Вложенные колбэки превратились в лестницу.
src: https://nodejs.org/en/learn/asynchronous-work/asynchronous-flow-control (MIT)
steps:
1. Блокировка основного потока замораживает приложение, поэтому используют колбэки.
2. Много вложенных колбэков называют callback hell: код трудно читать и отлаживать.
3. Лечение: разбей операцию на именованные функции.
4. Цепочка: начальная функция (вход), промежуточные (middleware) и завершающая, которая вызывает колбэк.
errors:
- Всё в одной вложенности из пяти уровней.
- Блокирующая синхронная операция в обработчике.
check:
- Функции читаются сверху вниз без лестницы.
- Главный поток не заблокирован.

### чтение-и-запись-файлов-node
name: Чтение и запись файлов (fs)
keys: fs, readFile, writeFile, appendFile, fs/promises, прочитать файл, записать файл
desc: Простые API fs читают и пишут файл целиком; для больших файлов нужны потоки.
when: Нужно прочитать, записать или дописать файл в Node.js.
src: https://nodejs.org/en/learn/manipulating-files/reading-files-with-nodejs (MIT)
steps:
1. Чтение: fs.readFile(path, encoding, callback), синхронно fs.readFileSync, с промисами fsPromises.readFile.
2. Все три читают файл целиком в память: для больших файлов выбери потоки.
3. Запись: fs.writeFile, fs.writeFileSync, fsPromises.writeFile.
4. По умолчанию писать значит заменить содержимое файла.
errors:
- readFileSync в обработчике запросов.
- Читать огромный файл целиком.
check:
- Файл создан или изменён как ожидалось.
- Память не растёт на больших файлах.

### переменные-окружения-env-file-node
name: Переменные окружения и .env
keys: process.env, env, переменные окружения, --env-file, .env, loadEnvFile, секреты
desc: Node читает переменные окружения из process.env и может грузить .env сам.
when: Нужно передать ключи и настройки приложению.
src: https://nodejs.org/en/learn/command-line/how-to-read-environment-variables-from-nodejs (MIT)
steps:
1. Переменные запуска доступны в process.env; process подключать не надо.
2. Одноразово: USER_ID=239482 USER_KEY=foobar node app.js.
3. Файл .env: node --env-file=.env app.js.
4. Несколько файлов: --env-file=.env --env-file=.development.env; поздние перекрывают предыдущие.
5. Если переменная есть и в окружении, и в файле, побеждает окружение.
errors:
- Коммитить .env с секретами.
- Ждать, что файл перекроет окружение.
check:
- process.env.USER_ID печатает ожидаемое.
- Без файла приложение не падает с --env-file-if-exists.

### http-сервер-запрос-ответ-node
name: HTTP-сервер: запрос и ответ
keys: http server, createServer, listen, request, response, body, data end
desc: Базовый сервер в Node: createServer и обработка потока запроса.
when: Поднимаешь простой HTTP-сервер без фреймворка.
src: https://nodejs.org/en/learn/http/anatomy-of-an-http-transaction (MIT)
steps:
1. http.createServer((request, response) => { ... }) вызывается на каждый запрос.
2. Чтобы принимать запросы, вызови server.listen(порт).
3. Запрос — читаемый поток: тело собирай по событиям 'data' и 'end', потом склеивай куски.
4. Request и response — потоки: их можно передавать дальше через pipe.
5. На потоке запроса обязательно ставь слушатель 'error': без него ошибка уронит процесс.
errors:
- Нет обработчика 'error' на request.
- Читать тело одним 'data' и считать, что оно пришло целиком.
check:
- Сервер отвечает на тестовый запрос.
- Ошибка запроса залогирована, процесс жив.

### отладка-inspect-node
name: Отладка Node: --inspect
keys: debug, отладка node, --inspect, --inspect-brk, node inspect, chrome devtools, порт 9229
desc: Флаг --inspect открывает порт отладчика, к которому подключается DevTools.
when: Нужно ставить breakpoints и смотреть код в Node.
src: https://nodejs.org/en/learn/getting-started/debugging (MIT)
steps:
1. Запусти node --inspect app.js: отладчик слушает 127.0.0.1:9229 по умолчанию.
2. Для скриптов лучше --inspect-brk: остановка на первой строке.
3. Подключайся из Chrome DevTools (55+), Edge и других клиентов; минимальный CLI — node inspect myscript.js.
4. Отладчик даёт полный доступ к выполнению кода.
5. Не привязывай отладчик к 0.0.0.0 или публичному IP: любой клиент выполнит код.
errors:
- Открыть порт отладки наружу.
- Подключаться по имени хоста: Node проверяет Host, нужен IP или localhost.
check:
- DevTools видит процесс Node.
- Порт 9229 слушается только локально.

### профилирование-памяти-heap-node
name: Профилирование памяти (heap profiler)
keys: профилирование, heap profiler, утечка памяти, sampling heap profiler, allocation timeline, память node, memory leak
desc: Профайлер кучи показывает, какой код выделяет память.
when: Память растёт или нужно найти утечку.
src: https://nodejs.org/en/learn/diagnostics/memory/using-heap-profiler (MIT)
steps:
1. Запусти node --inspect index.js (для скриптов --inspect-brk) и подключи DevTools.
2. Вкладка Memory: Allocation instrumentation timeline трассирует каждое выделение, накладные расходы большие, в продакшене не нужен.
3. Allocation sampling: выборочный, накладных расходов мало, годится для продакшена.
4. Нажми старт, дай нагрузку, например ab -n 1000 -c 5 http://localhost:3000.
errors:
- Снимать timeline на боевом сервере.
- Профилировать без нагрузки.
check:
- Видны функции с наибольшим выделением.
- После правки рост памяти под нагрузкой снизился.

### тест-раннер-node-test
name: Встроенный тест-раннер Node
keys: node --test, test runner, node:test, тесты node, покрытие кода, experimental-test-coverage, assert strict
desc: В Node есть встроенный тест-раннер без установки зависимостей.
when: Нужны тесты и покрытие кода без Jest.
src: https://nodejs.org/en/learn/test-runner/using-test-runner (MIT)
steps:
1. Импортируй test из 'node:test' и assert из 'node:assert/strict'.
2. Запуск: node --test './src/**/*.spec.*'; глобы работают с Node v21+ и должны быть в кавычках.
3. Подготовку подключай через node --import ./test/setup.mjs --test ...
4. Динамические тесты: внутри test используй t.test для каждого случая, опция { concurrency: true }.
errors:
- Глоб без кавычек: выглядит рабочим, но ведёт себя иначе.
- Ждать TypeScript в setup-файлах: они должны быть обычным JS.
check:
- Команда node --test показывает pass и fail.
- Отчёт покрытия виден.

### потоки-backpressure-pipeline-node
name: Потоки: backpressure и pipeline
keys: stream, потоки, backpressure, pipe, pipeline, drain, gzip
desc: Backpressure не даёт быстрому источнику завалить медленного получателя.
when: Копируешь или сжимаешь большие данные потоком.
src: https://nodejs.org/en/learn/modules/backpressuring-in-streams (MIT)
steps:
1. Backpressure — накопление данных за буфером, когда получатель медленнее источника.
2. Если write() вернул false, надо ждать событие 'drain'.
3. inp.pipe(gzip).pipe(out) делает это сам: источник приостанавливается и возобновляется по 'drain'.
4. Без учёта backpressure данные продолжают писаться, и память растёт.
errors:
- Игнорировать результат write().
- pipe без обработки ошибок: потоки не закрываются сами.
check:
- Память стабильна при копировании большого файла.
- По ошибке закрыты все потоки.

### безопасность-node-best-practices
name: Безопасность Node-приложения
keys: безопасность node, dos, slowloris, таймауты сервера, prototype pollution, ignore-scripts, npm audit
desc: Основные угрозы приложения на Node и меры против них.
when: Готовишь Node-сервер к продакшену.
src: https://nodejs.org/en/learn/getting-started/security-best-practices (MIT)
steps:
1. Для DoS ставь reverse proxy и настрой таймауты http.Server: headersTimeout, requestTimeout, timeout, keepAliveTimeout.
2. Slowloris — медленно приходящие запросы, которые держат соединения.
3. Обработчик ошибок сокета нужен: без него плохой запрос может уронить сервер.
4. Prototype pollution: Object.create(null), Object.freeze(MyObject.prototype), флаг --disable-proto; проверяй свойства напрямую.
errors:
- Сервер без таймаутов и без прокси.
- Слепое доверие пакетам и lockfile из чужих PR.
check:
- npm audit без критичных уязвимостей.
- Сервер отбрасывает медленные соединения.

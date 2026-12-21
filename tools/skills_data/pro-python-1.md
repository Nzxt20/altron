# область: Python для автоматизации блогера

### python-venv-и-pip-база
name: venv и pip: своё окружение для скриптов
keys: виртуальное окружение, venv, pip install, python3 -m venv, зависимости, модуль не найден, изолировать библиотеки
desc: Отдельная папка с библиотеками для каждого проекта, чтобы скрипты не ломали друг друга.
when: Начинаешь новый скрипт или pip ругается на системный Python.
steps:
1. В папке проекта: python3 -m venv .venv
2. Включи: source .venv/bin/activate (в строке появится (.venv)).
3. Обнови pip: python -m pip install --upgrade pip
4. Ставь: python -m pip install requests pillow
5. Проверь путь: which python должен вести в .venv/bin/python.
6. Выйти: deactivate.
errors:
- pip install в системный Python: ошибка externally-managed-environment.
- Новое окно терминала без activate: модуль «не найден».
check:
- python -c "import requests" не даёт ошибки.
- pip list показывает только твои пакеты.

### python-requirements-txt
name: requirements.txt: зафиксировать библиотеки
keys: requirements, список библиотек, перенести проект, pip freeze, версии пакетов, установить всё сразу
desc: Файл со списком пакетов, по которому окружение восстанавливается одной командой.
when: Переносишь скрипт на другой Мак или возвращаешься к нему через месяц.
steps:
1. Активируй venv проекта.
2. Запиши: python -m pip freeze > requirements.txt
3. Лишнее убери руками, оставь свои пакеты с версиями: requests==2.32.3 (пример).
4. На новом месте: python3 -m venv .venv && source .venv/bin/activate
5. Установи: python -m pip install -r requirements.txt
6. После добавления пакета обнови файл заново.
errors:
- freeze вне venv: в файле сотни чужих пакетов.
- Файл не добавлен в проект и потерян.
check:
- В чистом venv после install скрипт запускается.
- В файле нет путей /Users/....

### python-переименование-файлов-pathlib
name: Массовое переименование файлов (pathlib)
keys: переименовать файлы, пачка файлов, нумерация файлов, pathlib, rename, сортировка по дате, порядок имён
desc: Скрипт, который переименовывает все файлы папки по шаблону с номером.
when: Сотни файлов с именами вроде IMG_4821.
steps:
1. from pathlib import Path; folder = Path("~/Desktop/clips").expanduser()
2. files = sorted(folder.glob("*.mov"), key=lambda p: p.stat().st_mtime)
3. for i, p in enumerate(files, 1):
4. new = p.with_name(f"clip_{i:03d}{p.suffix.lower()}")
5. print(p.name, "->", new.name) для пробного прогона.
6. Убери print и поставь p.rename(new).
errors:
- Сразу rename без пробы: можно затереть файл с тем же именем.
- Забыть expanduser: путь с ~ не работает.
check:
- В пробном выводе нет повторяющихся новых имён.
- Количество файлов до и после одинаково.

### python-pillow-ресайз-webp
name: Массовая обработка картинок в Pillow
keys: уменьшить картинки, ресайз пачки, конвертировать в webp, pillow, сжать фото для сайта, обложки пакетом
desc: Скрипт, который уменьшает все фото папки и сохраняет в webp.
when: Нужно подготовить десятки изображений для сайта или Telegram.
steps:
1. python -m pip install pillow
2. from PIL import Image, ImageOps
3. img = ImageOps.exif_transpose(Image.open(p)) — чтобы фото не легло набок.
4. img.thumbnail((1600, 1600)) — уменьшает с сохранением пропорций.
5. img.save(out / f"{p.stem}.webp", quality=82)
6. Для PNG с прозрачностью оставь режим RGBA.
errors:
- save без exif_transpose: портреты повёрнуты.
- Повторный ресайз уже сжатых копий: падает качество.
check:
- Вес файла в 3–10 раз меньше, на глаз разницы нет.
- Размер по длинной стороне не больше 1600.

### python-ffmpeg-через-subprocess
name: Видео через ffmpeg из Python
keys: ffmpeg из питона, subprocess, обработать видео скриптом, сжать видео пачкой, конвертировать ролики
desc: Запуск ffmpeg из скрипта списком аргументов и с проверкой результата.
when: Нужно пакетно сжимать, резать или вынимать звук.
steps:
1. brew install ffmpeg (если нет).
2. import subprocess
3. cmd = ["ffmpeg", "-y", "-i", str(src), "-c:v", "libx264", "-crf", "23", "-c:a", "aac", str(dst)]
4. subprocess.run(cmd, check=True, capture_output=True, text=True)
5. Ошибки читай из e.stderr в блоке except subprocess.CalledProcessError.
6. Аргументы передавай списком, не строкой и не shell=True.
errors:
- Пробелы в пути ломают строковую команду.
- Не проверять код возврата: пустой файл считается успехом.
check:
- Файл на выходе открывается и по длительности равен исходному.
- В цикле по файлам одна ошибка не останавливает остальные.

### python-скачивание-requests
name: Скачивание файлов по ссылкам (requests)
keys: скачать файл скриптом, requests, скачать по ссылке, таймаут, список ссылок, загрузка картинок
desc: Надёжное скачивание списка ссылок с таймаутом и потоковой записью.
when: Есть список URL картинок или файлов.
steps:
1. python -m pip install requests
2. r = requests.get(url, timeout=(5, 30), stream=True)
3. r.raise_for_status() — ошибка 404/500 станет исключением.
4. with open(path, "wb") as f: for chunk in r.iter_content(1024*64): f.write(chunk)
5. Имя файла бери из url.split("/")[-1].split("?")[0].
6. Между запросами time.sleep(1).
errors:
- Без timeout скрипт висит навсегда.
- Качать чужое без права: проверь лицензию.
check:
- Размер файла совпадает с Content-Length.
- Битые ссылки записаны в отдельный лог.

### python-парсинг-html-beautifulsoup
name: Парсинг страниц: BeautifulSoup и robots.txt
keys: парсинг сайта, beautifulsoup, собрать данные со страницы, bs4, robots.txt, scraping, вытащить заголовки
desc: Достаём текст и ссылки из HTML и сначала смотрим правила сайта.
when: Нужно собрать цены, названия или заголовки с сайта.
steps:
1. Открой сайт/robots.txt и проверь, не запрещён ли нужный раздел.
2. python -m pip install requests beautifulsoup4
3. html = requests.get(url, timeout=10, headers={"User-Agent": "my-script"}).text
4. soup = BeautifulSoup(html, "html.parser")
5. for a in soup.select("h2 a"): print(a.get_text(strip=True), a["href"])
6. Пауза 1–2 секунды между страницами.
errors:
- Селектор угадан, не проверен в DevTools (Cmd+Option+I).
- Сайт строится JavaScript: в html пусто, ищи API.
check:
- Количество найденных элементов совпадает с числом на странице.
- Условия сайта не нарушены.

### python-csv-excel-openpyxl
name: Таблицы: csv и Excel через openpyxl
keys: csv, excel из питона, openpyxl, записать таблицу, прочитать xlsx, выгрузка в таблицу, кодировка csv
desc: Чтение и запись таблиц для отчётов и списков.
when: Данные нужно сохранить или обработать из xlsx.
steps:
1. CSV: with open("a.csv", "w", newline="", encoding="utf-8-sig") as f
2. w = csv.writer(f); w.writerow(["title", "views"])
3. Чтение удобно через csv.DictReader(f).
4. Excel: python -m pip install openpyxl
5. wb = openpyxl.load_workbook("a.xlsx"); ws = wb.active
6. for row in ws.iter_rows(min_row=2, values_only=True): ...
7. Сохрани: wb.save("out.xlsx").
errors:
- Без newline="" в csv появляются пустые строки.
- Для Excel русский в csv читаем только с utf-8-sig.
check:
- Файл открывается в Numbers без кракозябр.
- Число строк в файле равно числу записей.

### python-json-читать-и-писать
name: JSON: прочитать, изменить, сохранить
keys: json файл, словарь, ответ api, сохранить настройки, json.load, json.dump, вложенные данные
desc: Чтение ответа API и хранение настроек или состояния в JSON-файле.
when: Нужно сохранить данные между запусками или разобрать ответ сервера.
steps:
1. import json; from pathlib import Path
2. Читать: data = json.loads(Path("state.json").read_text(encoding="utf-8"))
3. Из ответа API: data = r.json()
4. Безопасный доступ: data.get("items", []) вместо data["items"].
5. Писать: Path("state.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
6. Если файла ещё нет — начни с {}.
errors:
- Без ensure_ascii=False русский превращается в \u0440.
- Запись напрямую в рабочий файл: при сбое он пустой; пиши во временный и переименуй.
check:
- Файл открывается глазами, русский читаем.
- После перезапуска состояние на месте.

### python-api-ключ-в-env
name: API-запросы с ключом из .env
keys: api ключ, dotenv, спрятать ключ, json запрос, переменные окружения, python-dotenv, токен в коде
desc: Храним ключи в файле .env и читаем в скрипте, не в коде.
when: Скрипту нужен ключ API или токен бота.
steps:
1. python -m pip install python-dotenv requests
2. В папке проекта файл .env: API_KEY=твой_ключ (без кавычек и пробелов).
3. В .gitignore добавь строку .env
4. from dotenv import load_dotenv; import os; load_dotenv()
5. key = os.getenv("API_KEY")
6. r = requests.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=15); data = r.json()
errors:
- Ключ в коде и в скриншоте или репозитории.
- load_dotenv() не вызван: getenv вернул None.
check:
- print(key is not None) даёт True, сам ключ не печатай.
- git status не показывает .env.

### python-youtube-data-api-порядок
name: YouTube Data API: ключ, квоты, первый запрос
keys: youtube api, ключ youtube, квота, статистика канала, список видео скриптом, google cloud, youtube data
desc: Общий порядок подключения YouTube Data API v3 (бесплатно в рамках квоты).
when: Нужна статистика видео или список роликов канала скриптом.
steps:
1. В Google Cloud Console создай проект и включи YouTube Data API v3.
2. Credentials, Create credentials, API key, ограничь ключ этим API.
3. Положи ключ в .env, не в код.
4. Запрос: GET https://www.googleapis.com/youtube/v3/videos?part=statistics&id=ID&key=KEY
5. Квота по умолчанию 10 000 единиц в сутки; чтение обычно стоит 1, поиск search — 100.
6. Своё приватное (аналитика) требует OAuth, не ключа.
errors:
- Много search: квота кончается за 100 запросов.
- Ключ без ограничений: его могут украсть.
check:
- Ответ содержит viewCount нужного ролика.
- В консоли Cloud виден расход квоты.

### python-расписание-launchd-cron
name: Расписание скрипта: launchd или cron
keys: запуск по расписанию, каждый день в 9, автозапуск скрипта, launchd, crontab, планировщик на маке
desc: Как запускать скрипт сам в нужное время на Mac.
when: Скрипт должен работать каждый день без тебя.
steps:
1. Проверь вручную полным путём: /Users/имя/p/.venv/bin/python /Users/имя/p/run.py
2. Cron: crontab -e и строка 0 9 * * * /путь/.venv/bin/python /путь/run.py >> /путь/log.txt 2>&1
3. Надёжнее launchd: plist в ~/Library/LaunchAgents с Label, ProgramArguments, StartCalendarInterval (Hour, Minute).
4. Загрузи: launchctl load ~/Library/LaunchAgents/имя.plist
5. Mac должен быть включён и не спать в это время.
errors:
- Относительные пути и «python» без пути: у cron другое окружение.
- Нет StandardOutPath и лога: не видно, почему не сработало.
check:
- Тест на ближайшую минуту отработал.
- Лог пополнился.

### python-logging-вместо-print
name: Логи: logging вместо print
keys: логирование, logging, записывать в файл, лог скрипта, что пошло не так ночью, уровни логов
desc: Настройка записи событий в файл с временем и уровнем.
when: Скрипт работает без тебя и нужна история.
steps:
1. import logging
2. logging.basicConfig(filename="run.log", level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
3. logging.info("старт, файлов: %d", n)
4. logging.warning("пропущен %s", name)
5. В except пиши logging.exception("сбой") — запишет traceback.
6. Для отладки поставь level=logging.DEBUG.
errors:
- basicConfig вызван после первого лога: настройка игнорируется.
- Бесконечно растущий файл: следи за размером или RotatingFileHandler.
check:
- После запуска в run.log есть строки со временем.
- Ошибка записана вместе с трассировкой.

### python-ошибки-и-повторы
name: Обработка ошибок и повтор запроса
keys: try except, повторить запрос, сеть упала, retry, пропустить сбойный файл, обработка исключений
desc: Как скрипт переживает сбои сети и битые файлы, не падая целиком.
when: Скрипт обрабатывает много элементов и иногда падает посреди.
steps:
1. Оборачивай одну единицу работы: for u in urls: try: ... except Exception as e:
2. Лови конкретные ошибки: requests.RequestException, OSError.
3. Повтор: for attempt in range(3): try: ...; break; except ...: time.sleep(2 ** attempt)
4. Ошибку логируй и иди дальше.
5. В конце выведи итог: сделано N, пропущено M.
6. Статус 429 — жди дольше, смотри заголовок Retry-After.
errors:
- except: pass: ошибки пропадают молча.
- Повтор без паузы: сайт банит.
check:
- Одна битая ссылка не останавливает прогон.
- Итог показывает число пропущенных.

### python-argparse-свой-cli
name: argparse: свой командный интерфейс
keys: аргументы командной строки, argparse, параметры скрипта, запустить с флагом, cli, --help
desc: Позволяет запускать скрипт с параметрами вместо правки кода.
when: Скрипт нужен с разными папками, размерами, датами.
steps:
1. import argparse
2. p = argparse.ArgumentParser(description="Ресайз картинок")
3. p.add_argument("folder"); p.add_argument("--size", type=int, default=1600)
4. p.add_argument("--dry-run", action="store_true")
5. args = p.parse_args()
6. Запуск: python resize.py ~/Pics --size 1200 --dry-run
7. python resize.py --help покажет подсказку.
errors:
- Путь с ~ не раскрыт внутри скрипта: нужен Path.expanduser().
- type не указан: число придёт строкой.
check:
- --help показывает все параметры.
- dry-run ничего не меняет на диске.

### python-whisper-локально-порядок
name: Субтитры скриптом: faster-whisper на Маке
keys: расшифровка, whisper, субтитры, речь в текст, транскрипция локально, openai-whisper, faster-whisper
desc: Общий порядок локальной расшифровки голоса без облака и платы.
when: Нужен текст или субтитры из ролика.
steps:
1. В venv: python -m pip install faster-whisper (нужен ffmpeg).
2. from faster_whisper import WhisperModel; m = WhisperModel("small", compute_type="int8")
3. segs, info = m.transcribe("a.mp3", language="ru")
4. for s in segs: print(f"{s.start:.1f} {s.text}")
5. Для узбекского точность ниже: проверяй вручную.
6. Модель base быстрее, medium точнее; первый запуск скачает модель.
errors:
- Не указан language: язык угадывается неверно.
- Отдавать видео без извлечения звука: дольше и тяжелее.
check:
- Тайминги идут по порядку.
- Имена и термины вычитаны.

### python-даты-datetime-zoneinfo
name: Даты и время: datetime и zoneinfo
keys: часовой пояс, datetime, дата и время в питоне, ташкент, zoneinfo, разница дат, формат даты
desc: Работа с датами и временными зонами без путаницы.
when: Планируешь публикации, считаешь сроки, сравниваешь время.
steps:
1. from datetime import datetime, timedelta; from zoneinfo import ZoneInfo
2. now = datetime.now(ZoneInfo("Asia/Tashkent"))
3. Перевод: now.astimezone(ZoneInfo("Europe/Moscow"))
4. Из строки: datetime.strptime("21.12.2026 18:30", "%d.%m.%Y %H:%M")
5. В строку: now.strftime("%Y-%m-%d_%H-%M")
6. Разница: (d2 - d1).days; сдвиг: d + timedelta(days=7)
errors:
- Наивное время без зоны сравнивают с датой с зоной: TypeError.
- Формат %m и %M перепутан: месяц и минуты.
check:
- Время в Ташкенте на 2 часа впереди Москвы (так сейчас).
- Дата выводится в нужном формате.

### python-telegram-отправка-из-скрипта
name: Отправка в Telegram из скрипта
keys: отправить в телеграм, бот отправляет сообщение, telegram bot api, уведомление о готовности, sendMessage
desc: Простая отправка сообщения и файла через Bot API без библиотек.
when: Хочешь получать уведомления о работе скрипта.
steps:
1. В @BotFather создай бота: /newbot, возьми токен.
2. Напиши боту любое сообщение, затем узнай chat_id через getUpdates.
3. В .env: BOT_TOKEN, CHAT_ID.
4. requests.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id": cid, "text": "готово"}, timeout=15)
5. Файл: метод sendDocument, files={"document": open(p, "rb")}.
6. Лимит текста 4096 знаков.
errors:
- Токен в коде или в скриншоте.
- Бот не писал первым: сообщение не доставляется.
check:
- В ответе "ok": true.
- Сообщение пришло в чат.

### python-одна-команда-alias
name: Скрипт одной командой: alias и shell-обёртка
keys: запускать одной командой, alias, короткая команда, shell скрипт, запуск без активации venv
desc: Обёртка, которая сама включает нужный Python и запускает скрипт.
when: Надоело каждый раз активировать venv и писать длинный путь.
steps:
1. Создай ~/bin/resize: #!/bin/zsh
2. Вторая строка: exec /Users/имя/p/.venv/bin/python /Users/имя/p/resize.py "$@"
3. chmod +x ~/bin/resize
4. В ~/.zshrc: export PATH="$HOME/bin:$PATH"
5. Обнови: source ~/.zshrc
6. Теперь: resize ~/Pics --size 1200 из любой папки.
7. Короткий вариант: alias rs='...' в ~/.zshrc.
errors:
- Путь к python системный: библиотеки не найдены.
- Нет chmod +x: permission denied.
check:
- which resize показывает файл в ~/bin.
- Команда работает из другой папки.

### python-тесты-pytest-минимум
name: Тесты pytest: минимум
keys: pytest, тест функции, автотесты, проверить скрипт, assert, как тестировать код
desc: Первый тест на чистую функцию, чтобы правки не ломали работу.
when: Скрипт растёт, и страшно что-то менять.
steps:
1. python -m pip install pytest
2. Вынеси логику в функцию, например slugify(title).
3. Файл test_utils.py: from utils import slugify
4. def test_slugify(): assert slugify("Привет Мир") == "privet-mir"
5. Запуск: python -m pytest -q в папке проекта.
6. Добавь случай, который ломал раньше, как отдельный тест.
errors:
- Тест ходит в сеть: нестабильный.
- Имя файла не test_*.py: pytest его не видит.
check:
- Вывод «1 passed».
- Намеренная поломка функции делает тест красным.

### python-отладка-pdb-breakpoint
name: Отладка: от print к breakpoint()
keys: отладка, дебаг, breakpoint, pdb, почему переменная пустая, остановить выполнение, найти баг
desc: Остановка скрипта на нужной строке и просмотр переменных.
when: Скрипт работает не так и непонятно почему.
steps:
1. Поставь breakpoint() перед подозрительной строкой.
2. Запусти скрипт в терминале.
3. В (Pdb): p имя — значение, pp — красиво, l — код вокруг.
4. n — следующая строка, s — зайти внутрь, c — продолжить, q — выйти.
5. Для ошибки сразу на месте падения: python -m pdb script.py.
6. Убери breakpoint() перед запуском по расписанию.
errors:
- Забыть breakpoint(): ночной запуск зависнет и ждёт ввода.
- Смотреть только последнюю строку трассировки: читай снизу вверх до своего файла.
check:
- Значение переменной на остановке видно.
- В коде нет забытых breakpoint().

### python-частые-ошибки-новичка
name: Частые ошибки: пути, кодировка, venv
keys: скрипт не запускается, no such file, utf-8, кракозябры, модуль не найден, ошибка пути, не работает
desc: Пять причин, из-за которых скрипт «вчера работал, сегодня нет».
when: Скрипт падает с FileNotFoundError, UnicodeDecodeError или ModuleNotFoundError.
steps:
1. ModuleNotFoundError: проверь which python и активирован ли .venv.
2. FileNotFoundError: выведи print(Path.cwd()) — запуск идёт из другой папки; используй Path(__file__).parent.
3. UnicodeDecodeError: open(p, encoding="utf-8") явно.
4. Имя своего файла совпало с библиотекой (requests.py): переименуй.
5. Пробелы в путях в командах: кавычки или список аргументов.
errors:
- Относительные пути при запуске из cron.
- Файл сохранён в другой кодировке: открой с encoding="cp1251" или пересохрани.
check:
- Скрипт запускается из любой папки.
- Ошибка воспроизводится и исчезает после правки.

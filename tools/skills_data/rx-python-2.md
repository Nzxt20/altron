# область: Python и бэкенд — рецепты задач

### crud-заметок-на-fastapi
name: CRUD заметок на FastAPI и SQLite
keys: fastapi crud, rest api заметки, create read update delete, pydantic модель
desc: Маленький API: создать, прочитать, изменить и удалить заметку.
when: Нужен первый рабочий API с базой.
steps:
1. `pip install fastapi uvicorn`.
2. Модель: `class Note(BaseModel): title: str; text: str = ""`.
3. `POST /notes` — INSERT, верни `id`; `GET /notes/{id}` — SELECT, нет строки → `raise HTTPException(404)`.
4. `PUT /notes/{id}` — UPDATE; `DELETE /notes/{id}` — DELETE, ответ 204.
5. Запуск: `uvicorn main:app --reload`.
6. Пробуй в `http://127.0.0.1:8000/docs`.
errors:
- 422: тело не совпало с моделью, смотри detail.
- SQLite из разных потоков: открывай соединение на запрос.
check:
- Создал, прочитал, удалил в /docs, потом GET даёт 404.

### загрузка-файла-через-api
name: Приём файла в FastAPI
keys: upload file fastapi, UploadFile, загрузка файла api, multipart
desc: Эндпоинт принимает файл и сохраняет его безопасно.
when: Нужно загружать картинки или документы на свой сервер.
steps:
1. `pip install python-multipart`.
2. `@app.post("/upload") async def up(f: UploadFile):`.
3. Проверь тип: `if f.content_type not in {"image/jpeg","image/png"}: raise HTTPException(415)`.
4. Своё имя: `name = f"{uuid4().hex}.jpg"`, чужое имя не используй.
5. Пиши кусками: `while chunk := await f.read(1<<20): out.write(chunk)`; считай размер и обрывай больше 10 МБ.
6. Тест: `curl -F "f=@a.jpg" localhost:8000/upload`.
errors:
- Форма не принимается: нет python-multipart.
- Путь из имени файла (`../`): никогда не бери имя клиента.
check:
- Файл появился в папке с нужным размером.

### авторизация-по-токену-в-api
name: Защитить API ключом в заголовке
keys: api key, токен авторизации, Depends, Bearer, fastapi security
desc: Эндпоинты отвечают только с правильным токеном.
when: API торчит в интернет, а закрыть надо быстро.
steps:
1. Токен: `python -c "import secrets;print(secrets.token_urlsafe(32))"`, положи в `.env` как `API_TOKEN`.
2. `from fastapi.security import HTTPBearer; bearer = HTTPBearer()`.
3. `def auth(c = Depends(bearer)): if not secrets.compare_digest(c.credentials, TOKEN): raise HTTPException(401)`.
4. Закрой маршрут: `@app.get("/data", dependencies=[Depends(auth)])`.
5. Запрос: `curl -H "Authorization: Bearer ТОКЕН" url`.
6. Только по HTTPS, токен не в URL.
errors:
- 403 вместо 401: заголовка нет вообще.
- Токен в репозитории: смени его.
check:
- Без токена 401/403, с токеном 200.

### скрипт-в-команду-терминала
name: Упаковать скрипт в команду
keys: pyproject, entry point, pipx, console_scripts, свой пакет команда
desc: Скрипт запускается как `mytool` из любой папки.
when: Устал писать `python /путь/script.py`.
steps:
1. Структура: `mytool/__init__.py`, `mytool/cli.py` с функцией `main()`.
2. В `pyproject.toml`: `[project] name="mytool" version="0.1.0"` и `[project.scripts] mytool = "mytool.cli:main"`.
3. Добавь `[build-system] requires=["setuptools"] build-backend="setuptools.build_meta"`.
4. Установи: `pipx install -e .` (brew install pipx) или `pip install -e .` в venv.
5. Запускай `mytool --help`.
errors:
- command not found: pipx не в PATH, выполни `pipx ensurepath` и открой новый терминал.
- Правки не видны: ставь с `-e`.
check:
- `which mytool` показывает путь.

### деплой-на-бесплатный-хостинг
name: Выложить маленький сервис на бесплатный хостинг
keys: деплой, render, fly.io, railway, бесплатный хостинг, выложить api
desc: Сервис доступен по публичной ссылке.
when: Нужно показать API или бота без своего сервера.
steps:
1. Подготовь репозиторий: `requirements.txt` и команда запуска `uvicorn main:app --host 0.0.0.0 --port $PORT`.
2. Выбери платформу (Render, Fly.io, Railway); бесплатные уровни и лимиты меняются, проверь условия на сайте до регистрации.
3. Подключи GitHub-репозиторий, укажи команду запуска.
4. Секреты вводи в разделе Environment, не в коде.
5. Дождись сборки и открой выданный URL.
6. Помни: бесплатный сервис засыпает и диск стирается, БД держи внешнюю.
errors:
- Порт не тот: слушай `$PORT`, а не 8000.
- Данные пропали после перезапуска: файловая система временная.
check:
- `curl https://…/health` отвечает 200.

### скриншот-сайта-playwright
name: Скриншот страницы через Playwright
keys: playwright, скриншот сайта, headless браузер, снять страницу полностью
desc: PNG всей страницы по адресу.
when: Нужна картинка сайта для ролика или проверки вёрстки.
steps:
1. `pip install playwright` и `playwright install chromium`.
2. `with sync_playwright() as p: b = p.chromium.launch()`.
3. `pg = b.new_page(viewport={"width":1440,"height":900})`.
4. `pg.goto(url, wait_until="networkidle")`.
5. `pg.screenshot(path="site.png", full_page=True)`; `b.close()`.
6. Для мобильного вида: `viewport={"width":390,"height":844}`.
errors:
- Пустая страница: добавь `pg.wait_for_timeout(1500)`.
- Баннер cookie закрывает: кликни `pg.click("text=Accept")` до снимка.
check:
- Открой site.png: виден весь контент.

### проверка-битых-ссылок
name: Найти битые ссылки на странице
keys: битые ссылки, 404, broken links, проверить ссылки сайта
desc: Список ссылок страницы с кодами ответа.
when: Проверяешь свой сайт или описание с ссылками.
steps:
1. Скачай страницу `requests.get(url)`, разбери `BeautifulSoup(r.text, "html.parser")`.
2. Собери `urljoin(url, a["href"])` для всех `a[href]`; отбрось `mailto:` и `#`.
3. Проверяй `requests.head(u, timeout=10, allow_redirects=True)`.
4. Если 405 — повтори `get(..., stream=True)`.
5. Печатай только коды 400 и выше и ошибки соединения.
6. Между запросами `time.sleep(0.2)`; проверяй только свой сайт или с разрешения.
errors:
- Много ложных 403: сайт блокирует ботов, отметь «неизвестно».
- Зависание: у каждого запроса нужен timeout.
check:
- Известная битая ссылка попала в список.

### слежение-за-страницей-с-уведомлением
name: Следить за ценой или наличием на странице
keys: мониторинг страницы, цена упала, уведомление telegram, парсинг цены
desc: Скрипт пишет в Telegram, когда цена или текст на странице изменились.
when: Ждёшь снижения цены или появления товара.
steps:
1. Достань нужное: `soup.select_one(".price").get_text(strip=True)` (селектор найди в DevTools).
2. Сравнивай с прошлым значением из `last.txt`.
3. Если изменилось — `requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data={"chat_id":ID,"text":msg})`.
4. Запиши новое значение.
5. Запускай по расписанию раз в 30–60 минут, не чаще.
6. Проверь `robots.txt` и условия сайта.
errors:
- Цена грузится JS-ом: бери Playwright или найди JSON-запрос в Network.
- Пишет каждый раз: в тексте меняется пробел, нормализуй строку.
check:
- Подмени last.txt: приходит сообщение.

### zip-архив-папки
name: Заархивировать и распаковать папку
keys: zip python, shutil make_archive, распаковать архив, zipfile
desc: ZIP папки одной строкой и безопасная распаковка.
when: Нужно упаковать проект или бэкап.
steps:
1. Архив: `shutil.make_archive("backup-2026", "zip", root_dir="project")` (создаст backup-2026.zip).
2. Только нужные файлы: `with zipfile.ZipFile("a.zip","w",zipfile.ZIP_DEFLATED) as z: z.write(p, p.name)`.
3. Список: `zipfile.ZipFile("a.zip").namelist()`.
4. Распаковка: `zipfile.ZipFile("a.zip").extractall("out")`.
5. Чужие архивы сначала проверь на пути с `..`.
errors:
- Внутри лишняя вложенная папка: правильно задай root_dir.
- Кракозябры в именах: архивы с Windows, имена в cp437.
check:
- `unzip -l a.zip` показывает нужные файлы.

### массовая-замена-текста-в-файлах
name: Найти и заменить текст во многих файлах
keys: замена в файлах, find replace, массовая правка, sed альтернатива
desc: Строка заменяется во всех подходящих файлах папки.
when: Сменился адрес, имя или ключ в десятках файлов.
steps:
1. Найди: `grep -rn "old" .`.
2. В Python: `for p in Path(".").rglob("*.md"):`.
3. `t = p.read_text("utf-8"); n = t.replace("old","new")`.
4. `if n != t: p.write_text(n,"utf-8"); print(p)`.
5. Сначала сухой прогон: только print без записи.
6. Положи под git или сделай копию папки до запуска.
errors:
- Задело бинарные файлы: фильтруй по расширению.
- Поломан регистр: для регулярок `re.sub(..., flags=re.I)`.
check:
- `git diff --stat` показывает только нужные файлы.

### markdown-в-html
name: Markdown в HTML-страницу
keys: markdown в html, python-markdown, конвертер md, статичная страница
desc: Из .md получается готовая HTML-страница.
when: Заметки или статью нужно выложить как страницу.
steps:
1. `pip install markdown`.
2. `html = markdown.markdown(text, extensions=["tables","fenced_code"])`.
3. Оберни в шаблон: `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><body>{html}`.
4. Запиши `.html` в UTF-8.
5. Пачкой: цикл по `glob("*.md")`.
6. Без Python: `pandoc in.md -s -o out.html` (brew install pandoc).
errors:
- Кракозябры: нет meta charset.
- Таблица не отрисовалась: не включено расширение tables.
check:
- Открой в браузере: заголовки и списки на месте.

### курс-валют-из-api
name: Курс валют из открытого JSON API
keys: курс валют, cbu.uz, requests json, курс доллара скриптом
desc: Скрипт печатает текущий курс USD и RUB.
when: Нужен свежий курс для расчёта цены.
steps:
1. Запрос: `r = requests.get("https://cbu.uz/ru/arkhiv-kursov-valyut/json/", timeout=15)`; формат проверь в браузере, адрес может поменяться.
2. `r.raise_for_status(); data = r.json()`.
3. Найди: `usd = next(x for x in data if x["Ccy"]=="USD")`.
4. Курс: `float(usd["Rate"])`.
5. Кэшируй в файл на час, не долби API.
6. Без ключей, если ключ нужен — храни в .env.
errors:
- Rate строкой: приведи float.
- Нет валюты: проверь поле кода в реальном ответе.
check:
- Значение совпало с сайтом банка.

### наблюдение-за-папкой-watchdog
name: Реагировать на новый файл в папке
keys: watchdog, следить за папкой, автообработка файла, on_created
desc: Новый файл в папке автоматически обрабатывается.
when: Хочешь «кинул файл в папку — готово».
steps:
1. `pip install watchdog`.
2. `class H(FileSystemEventHandler): def on_created(self, e): handle(e.src_path)`.
3. `obs = Observer(); obs.schedule(H(), "inbox", recursive=False); obs.start()`.
4. Держи процесс: `try: while True: time.sleep(1)` и `finally: obs.stop(); obs.join()`.
5. В handle подожди, пока размер файла перестанет расти.
6. Обработанное перенеси в `done/`.
errors:
- Файл ещё копируется: проверь размер дважды с паузой 1 с.
- Событие дважды: игнорируй уже обработанные пути.
check:
- Положи файл: handle вызван один раз.

### текст-в-речь-say
name: Озвучить текст в файл командой say
keys: say, text to speech, озвучка macos, aiff в mp3, голос mac
desc: Аудиофайл с озвучкой из текста без интернета.
when: Нужна быстрая черновая озвучка или проверка текста на слух.
steps:
1. Список голосов: `say -v '?'`.
2. В файл: `say -v Milena -o voice.aiff "Привет"` (Milena русский, если стоит).
3. Из Python: `subprocess.run(["say","-v","Milena","-o","voice.aiff",text], check=True)`.
4. В mp3: `ffmpeg -i voice.aiff -b:a 192k voice.mp3`.
5. Длинный текст режь на абзацы и склеивай.
6. Для финала лучше нейроголос: say подходит для черновика.
errors:
- Голоса нет: System Settings → Accessibility → Spoken Content → System Voice → Manage Voices.
- Узбекского голоса нет: нужен другой сервис.
check:
- Файл воспроизводится.

### ocr-текст-с-картинки
name: Распознать текст на картинке (OCR)
keys: ocr, tesseract, текст с картинки, pytesseract, скан в текст
desc: Текст со скриншота или скана в файле.
when: Нужен текст из картинки или PDF-скана.
steps:
1. `brew install tesseract tesseract-lang`.
2. Проверь языки: `tesseract --list-langs` (rus, eng, uzb есть в lang).
3. Командой: `tesseract page.png out -l rus+eng` → out.txt.
4. Из Python: `pip install pytesseract`, `pytesseract.image_to_string(Image.open(p), lang="rus+eng")`.
5. Улучши вход: `im.convert("L")`, увеличь в 2 раза, разрешение 300 dpi.
6. PDF-скан сначала в картинки: `pdftoppm -r 300 -png in.pdf pg` (poppler).
errors:
- Мусор вместо слов: низкое разрешение или не тот язык.
- Failed loading language: нет пакета tesseract-lang.
check:
- Прочитай первые строки глазами.

### картинки-в-один-pdf
name: Собрать картинки в один PDF
keys: картинки в pdf, img2pdf, фото в pdf, сканы в pdf
desc: Страницы-картинки идут в одном PDF по порядку.
when: Нужно отправить сканы или скриншоты одним файлом.
steps:
1. `pip install img2pdf`.
2. Отсортируй: `files = sorted(Path("pages").glob("*.jpg"))`; имена с нулями `01.jpg`.
3. `Path("out.pdf").write_bytes(img2pdf.convert([str(f) for f in files]))`.
4. Без установки: `im[0].save("out.pdf", save_all=True, append_images=im[1:])` из Pillow (RGB).
5. Для размера A4: `img2pdf.get_layout_fun((img2pdf.mm_to_pt(210), img2pdf.mm_to_pt(297)))`.
errors:
- Порядок 1,10,2: добавь нули в имена.
- Ошибка про альфу в PNG: преобразуй `convert("RGB")`.
check:
- Число страниц равно числу картинок.

### секрет-в-keychain-через-keyring
name: Хранить пароль в Keychain через keyring
keys: keyring, keychain, пароль не в коде, хранение токена на маке
desc: Токен лежит в связке ключей macOS, а не в файле.
when: Не хочешь держать токен в .env.
steps:
1. `pip install keyring`.
2. Один раз: `keyring.set_password("mytool", "api", "ТОКЕН")` (токен введи через `getpass`, не в истории).
3. В скрипте: `token = keyring.get_password("mytool", "api")`.
4. Если `None` — скажи пользователю выполнить настройку.
5. Удалить: `keyring.delete_password("mytool","api")`.
6. Или в терминале: `security add-generic-password -s mytool -a api -w`.
errors:
- Спрашивает доступ при каждом запуске: нажми «Always Allow».
- На сервере без GUI не работает: там env-переменные.
check:
- `get_password` возвращает токен.

### скачать-своё-видео-yt-dlp
name: Скачать своё видео или субтитры через yt-dlp
keys: yt-dlp, скачать видео youtube, скачать субтитры, mp3 из видео
desc: Видео, аудио или субтитры своего ролика в нужном формате.
when: Нужен исходник или субтитры своего или разрешённого видео.
steps:
1. `brew install yt-dlp ffmpeg`.
2. Видео: `yt-dlp -f "bv*+ba/b" --merge-output-format mp4 URL`.
3. Только аудио: `yt-dlp -x --audio-format mp3 URL`.
4. Субтитры: `yt-dlp --write-auto-subs --sub-langs ru --skip-download URL`.
5. Плейлист не нужен: `--no-playlist`.
6. Качай только своё или то, что разрешено лицензией; чужое под защитой авторских прав не копируй.
errors:
- Ошибка 403 или нет форматов: `brew upgrade yt-dlp`.
- Нет звука: не установлен ffmpeg.
check:
- Файл проигрывается со звуком.

### streamlit-окно-для-скрипта
name: Простое веб-окно для скрипта (Streamlit)
keys: streamlit, интерфейс для скрипта, веб-форма python, загрузить файл кнопка
desc: Страница с полем и кнопкой, которая запускает функцию.
when: Скрипт нужен человеку, не умеющему в терминал.
steps:
1. `pip install streamlit`.
2. В `app.py`: `import streamlit as st`.
3. `f = st.file_uploader("Файл", type=["csv"])`, `n = st.number_input("Порог", 0, 100, 10)`.
4. `if st.button("Запустить") and f: df = pd.read_csv(f); st.dataframe(df.head(n))`.
5. Запуск: `streamlit run app.py`.
6. Кэш тяжёлого: `@st.cache_data`.
errors:
- Скрипт перезапускается целиком при каждом клике: храни состояние в `st.session_state`.
- Порт занят: `--server.port 8502`.
check:
- Открывается http://localhost:8501, кнопка работает.

### тест-функции-с-запросом-в-сеть
name: Тест функции с сетевым запросом (мок)
keys: pytest mock, monkeypatch requests, тест без интернета, unittest.mock
desc: Тест проверяет логику без реального обращения к сайту.
when: Функция ходит в API, а тест должен быть быстрым и стабильным.
steps:
1. Функция: `def usd(): return requests.get(URL, timeout=10).json()[0]["Rate"]`.
2. Тест: `def test_usd(monkeypatch):`.
3. Фейк: `class R: def json(self): return [{"Rate":"12000"}]; def raise_for_status(self): pass`.
4. `monkeypatch.setattr(requests, "get", lambda *a, **k: R())`.
5. `assert usd() == "12000"`.
6. Отдельный тест для ошибки: фейк бросает `requests.Timeout`.
errors:
- Мок не действует: функция импортировала `from requests import get`, патчь `module.get`.
- Тест всё же ходит в сеть: отключи плагином `pytest-socket`.
check:
- `pytest -q` зелёный без интернета.

### кадры-из-видео-ffmpeg
name: Вытащить кадры из видео через ffmpeg
keys: кадры из видео, скриншоты из видео, ffmpeg fps, превью видео
desc: Папка PNG: кадр каждые N секунд или один нужный.
when: Нужны кадры для превью, проверки или монтажа.
steps:
1. Один кадр на 12 с: `ffmpeg -ss 12 -i in.mp4 -frames:v 1 -q:v 2 f.jpg`.
2. Каждые 5 секунд: `ffmpeg -i in.mp4 -vf fps=1/5 frames/%04d.png`.
3. Все кадры: `-vf fps=30`, места нужно много.
4. Из Python: `subprocess.run(["ffmpeg","-i",src,"-vf","fps=1/5",out], check=True)`.
5. Размер: `-vf "fps=1/5,scale=1280:-1"`.
6. Создай папку frames заранее.
errors:
- No such file frames/: папки нет.
- Кадр чёрный: поставь `-ss` до `-i`, сдвинь на секунду.
check:
- Число файлов ≈ длительность / N.

### нарезка-видео-по-таймкодам
name: Нарезать видео по таймкодам скриптом
keys: нарезка видео, ffmpeg cut, вырезать фрагмент, список таймкодов
desc: Из длинного ролика получаются фрагменты по списку времени.
when: Нужны Shorts или клипы из длинного видео.
steps:
1. Список: `cuts = [("00:01:10","00:01:45"),("00:05:00","00:05:30")]`.
2. Быстро без перекодирования: `ffmpeg -ss START -to END -i in.mp4 -c copy clip1.mp4`.
3. Точно по кадрам: убери `-c copy`, добавь `-c:v libx264 -crf 18 -c:a aac`.
4. В цикле: `subprocess.run([...], check=True)`.
5. Имена `clip_{i:02d}.mp4`.
6. Для вертикали: `-vf "crop=ih*9/16:ih"`.
errors:
- Начало клипа с артефактами при copy: резка идёт по ключевым кадрам, перекодируй.
- Пустой файл: START больше длительности видео.
check:
- Длина клипа совпадает с интервалом ±1 с.

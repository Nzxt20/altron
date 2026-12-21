# область: Python и бэкенд — рецепты задач

### дубликаты-фото-по-хешу
name: Найти дубликаты фото по хешу
keys: дубликаты фото, одинаковые файлы, hashlib, sha256, очистить папку от копий
desc: Список групп одинаковых файлов в папке, которые можно удалить вручную.
when: Папка фото раздулась из-за копий.
steps:
1. Обойди файлы: `for p in Path(d).rglob("*"):` и пропусти не-файлы.
2. Сначала сгруппируй по размеру `p.stat().st_size` — уникальные размеры хешировать не надо.
3. Для остальных считай хеш кусками: `h=hashlib.sha256(); h.update(f.read(1<<20))` в цикле.
4. Складывай в словарь `{хеш: [пути]}`.
5. Напечатай группы, где путей больше одного.
6. Удаляй сам, глядя на список; лучше перенеси копии в папку `dups/`.
errors:
- Файл читается целиком и память кончилась: читай блоками по 1 МБ.
- Похожие, но не одинаковые фото не найдены: хеш ловит только точные копии.
check:
- Два файла из группы открываются и совпадают.

### exif-поворот-и-очистка-геоданных
name: Повернуть фото по EXIF и убрать геоданные
keys: exif, геотеги, поворот фото, ImageOps.exif_transpose, приватность фото
desc: Фото стоят ровно и не выдают место съёмки.
when: Перед публикацией фото с телефона.
steps:
1. `pip install pillow`.
2. Открой: `im = Image.open(p)`.
3. Выровняй: `im = ImageOps.exif_transpose(im)` — применяет поворот из EXIF.
4. Создай чистую копию без метаданных: `clean = Image.new(im.mode, im.size); clean.putdata(list(im.getdata()))`.
5. Сохрани: `clean.save(out, quality=92)`.
6. Прогони по папке циклом, оригиналы не перезаписывай.
errors:
- Фото всё равно боком: exif_transpose вызывай до сохранения.
- Медленно на больших фото: вместо putdata сохрани `im.save(out)` — Pillow по умолчанию не пишет EXIF, если не передать `exif=`.
check:
- `exiftool out.jpg` не показывает GPS (если exiftool стоит).

### текст-из-pdf
name: Вытащить текст из PDF
keys: pdf в текст, извлечь текст pdf, pypdf, прочитать pdf скриптом
desc: Текстовый файл со всем текстом PDF по страницам.
when: Нужно найти или скопировать текст из PDF.
steps:
1. `pip install pypdf`.
2. `r = PdfReader("file.pdf")`.
3. Собери: `text = "\n\n".join(p.extract_text() or "" for p in r.pages)`.
4. Запиши: `Path("out.txt").write_text(text, encoding="utf-8")`.
5. Если текста нет — PDF это сканы; нужен OCR (см. рецепт про OCR).
errors:
- Пустой результат: страницы-картинки, делай OCR.
- Слова слиплись: у pypdf это бывает; попробуй `pdftotext -layout file.pdf` (poppler, `brew install poppler`).
check:
- Первые 200 символов читаются по-человечески.

### склеить-и-разрезать-pdf
name: Склеить и разрезать PDF
keys: объединить pdf, склеить pdf, разделить pdf, вырезать страницы pdf
desc: Один PDF из нескольких или выбранные страницы из большого.
when: Нужно собрать документы или достать пару страниц.
steps:
1. `pip install pypdf`.
2. Склейка: `w = PdfWriter(); [w.append(f) for f in ["a.pdf","b.pdf"]]`.
3. Страницы 2–5 из файла: `w.append("a.pdf", pages=(1,5))` (счёт с нуля, конец не входит).
4. Сохрани: `with open("out.pdf","wb") as f: w.write(f)`.
5. Порядок файлов задавай списком вручную, не sorted по имени, если важна очередность.
errors:
- Закладки пропали: `w.append(..., import_outline=True)`.
- Файл с паролем: `reader.decrypt("пароль")` и только свои файлы.
check:
- Число страниц в out.pdf = сумме нужных.

### csv-в-excel-с-форматированием
name: CSV в красивый Excel-отчёт
keys: csv в xlsx, openpyxl формат, ширина колонок, закрепить шапку, условное форматирование
desc: Файл xlsx с жирной шапкой, шириной колонок, фильтром и подсветкой.
when: Отчёт нужно отдать человеку, а не машине.
steps:
1. `pip install openpyxl`.
2. Читай csv и пиши строки: `ws.append(row)`.
3. Шапка: `for c in ws[1]: c.font = Font(bold=True)`; закрепи `ws.freeze_panes = "A2"`.
4. Фильтр: `ws.auto_filter.ref = ws.dimensions`.
5. Ширина: `ws.column_dimensions["A"].width = 24`.
6. Подсветка больших значений: `ws.conditional_formatting.add("C2:C500", CellIsRule(operator="greaterThan", formula=["100"], fill=PatternFill("solid", fgColor="FFC7CE")))`.
7. `wb.save("report.xlsx")`.
errors:
- Числа как текст: приводи `float(x)` перед append.
- Кракозябры в csv: открывай с `encoding="utf-8-sig"`.
check:
- Открой в Numbers или Excel: шапка закреплена.

### google-таблица-как-csv
name: Прочитать Google Таблицу без API
keys: google sheets csv, публичная таблица, export csv, pandas read_csv таблица
desc: Данные из Google Таблицы попадают в скрипт без ключей и OAuth.
when: Нужны данные из таблицы, а API настраивать лень.
steps:
1. В таблице: Share → доступ «Anyone with the link: Viewer» (только если данные не секретные).
2. Из URL возьми ID между `/d/` и `/edit`.
3. Ссылка: `https://docs.google.com/spreadsheets/d/ID/export?format=csv&gid=0`; gid — номер листа из URL.
4. `df = pd.read_csv(url)` или `requests.get(url).text`.
5. Для приватной таблицы нужен сервисный аккаунт (gspread) — это другой рецепт.
errors:
- Вернулся HTML входа: таблица не публичная.
- Не тот лист: проверь gid в адресе вкладки.
check:
- `df.head()` показывает свои колонки.

### письмо-через-smtp
name: Отправить письмо из Python (SMTP)
keys: smtplib, отправить email скриптом, пароль приложения, gmail smtp
desc: Скрипт шлёт письмо с вложением, пароль лежит вне кода.
when: Нужно уведомление или отчёт на почту.
steps:
1. В аккаунте Google включи 2FA и создай «пароль приложения»; обычный пароль не годится.
2. Положи в `.env`: `SMTP_USER`, `SMTP_PASS`; `.env` добавь в `.gitignore`.
3. `msg = EmailMessage(); msg["To"]=...; msg["From"]=user; msg.set_content("текст")`.
4. Вложение: `msg.add_attachment(data, maintype="application", subtype="pdf", filename="a.pdf")`.
5. `with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s: s.login(user, pw); s.send_message(msg)`.
errors:
- 535 Authentication: используй пароль приложения, не обычный.
- Письмо в спаме: пиши тему и не рассылай массово.
check:
- Письмо пришло самому себе.

### rss-ридер
name: RSS-ридер на feedparser
keys: rss, feedparser, новые записи канала, лента новостей скриптом, youtube rss
desc: Скрипт печатает только новые записи ленты.
when: Нужно следить за блогом или каналом без почты.
steps:
1. `pip install feedparser`.
2. `d = feedparser.parse(url)`; у YouTube лента: `https://www.youtube.com/feeds/videos.xml?channel_id=ID`.
3. Записи: `for e in d.entries: print(e.title, e.link)`.
4. Храни виденные ссылки в `seen.json`.
5. Печатай только те, чьей `e.link` нет в seen; потом допиши их.
6. Запускай по расписанию.
errors:
- entries пустой: смотри `d.bozo_exception`, адрес не лента.
- Всё каждый раз «новое»: seen не сохраняется на диск.
check:
- Второй запуск подряд ничего не печатает.

### sqlite-таблица-и-запросы
name: SQLite из Python: таблица и запросы
keys: sqlite3, создать таблицу, insert select python, локальная база
desc: Файл базы с таблицей, куда пишутся и откуда читаются строки.
when: Нужно хранить данные скрипта лучше, чем в csv.
steps:
1. `con = sqlite3.connect("data.db")`.
2. `con.execute("CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, title TEXT, created TEXT)")`.
3. Вставка с параметрами: `con.execute("INSERT INTO notes(title,created) VALUES(?,?)", (t, now))`.
4. Сохрани: `con.commit()`.
5. Чтение: `rows = con.execute("SELECT * FROM notes WHERE title LIKE ?", ("%a%",)).fetchall()`.
6. Закрой `con.close()`; удобно `with con:` для коммита.
errors:
- Значения в f-строке в SQL — дыра для инъекций: только `?`.
- database is locked: закрывай соединения, одна запись за раз.
check:
- Перезапусти скрипт: строки на месте.

### бэкап-sqlite
name: Бэкап базы SQLite на лету
keys: backup sqlite, копия базы, con.backup, резервная копия db
desc: Безопасная копия файла базы с датой в имени.
when: База живая и копировать файл `cp` рискованно.
steps:
1. `src = sqlite3.connect("data.db")`.
2. `dst = sqlite3.connect(f"backup/data-{date.today()}.db")`.
3. `src.backup(dst)` — консистентная копия, даже если кто-то пишет.
4. Закрой оба соединения.
5. Старые копии чисти: оставь последние 7 по имени.
6. Запускай ежедневно по расписанию; копию клади на другой диск.
errors:
- Копия файла `cp` при записи битая: используй backup().
- Папки backup нет: `Path("backup").mkdir(exist_ok=True)`.
check:
- `sqlite3 backup/data-….db "PRAGMA integrity_check"` → ok.

### лог-с-ротацией
name: Лог в файл с ротацией
keys: RotatingFileHandler, лог файл, ротация логов, logging размер файла
desc: Лог не растёт бесконечно: старые файлы сменяются сами.
when: Скрипт работает постоянно и пишет логи.
steps:
1. `from logging.handlers import RotatingFileHandler`.
2. `h = RotatingFileHandler("app.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")`.
3. `h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))`.
4. `log = logging.getLogger("app"); log.setLevel(logging.INFO); log.addHandler(h)`.
5. Пиши `log.info("старт")`, ошибки `log.exception("сбой")` внутри except.
6. По времени вместо размера: `TimedRotatingFileHandler(..., when="midnight")`.
errors:
- Дубли строк: handler добавляется при каждом вызове функции.
- Ничего не пишет: уровень по умолчанию WARNING, поставь INFO.
check:
- После 1 МБ появился app.log.1.

### прогресс-бар-tqdm
name: Прогресс-бар в цикле (tqdm)
keys: tqdm, прогресс бар, progress bar python, сколько осталось
desc: В терминале видно процент, скорость и оставшееся время.
when: Скрипт долго обрабатывает много файлов.
steps:
1. `pip install tqdm`.
2. Оберни итерируемое: `for p in tqdm(files, desc="Сжатие"):`.
3. Для while без длины: `bar = tqdm(total=n)`, в цикле `bar.update(1)`.
4. Скачивание: `tqdm(total=size, unit="B", unit_scale=True)` и `bar.update(len(chunk))`.
5. Вывод печатай через `tqdm.write("текст")`, чтобы не ломать полосу.
errors:
- Полоса дублируется строками: рядом идёт обычный print.
- В лог-файле мусор: отключи `disable=not sys.stderr.isatty()`.
check:
- Видна полоса до 100%.

### параллельная-загрузка-threadpool
name: Параллельное скачивание через ThreadPoolExecutor
keys: threadpoolexecutor, параллельно скачать, много ссылок быстро, concurrent.futures
desc: Сто файлов скачиваются в 8 потоков, ошибки не роняют всё.
when: Последовательная загрузка слишком медленная.
steps:
1. `def get(u): r = requests.get(u, timeout=20); r.raise_for_status(); return u, r.content`.
2. `with ThreadPoolExecutor(max_workers=8) as ex:`.
3. `futs = [ex.submit(get, u) for u in urls]`.
4. `for f in as_completed(futs):` в try: `u, data = f.result()` и пиши файл.
5. В except запиши ссылку в `failed.txt`.
6. Не ставь workers больше 8–10: сервер забанит.
errors:
- Часть ссылок падает 429: уменьши потоки, добавь `time.sleep`.
- Висит навсегда: нет timeout у requests.
check:
- Файлов на диске + failed.txt = число ссылок.

### перевод-srt-по-строкам
name: Перевести субтитры SRT, сохранив тайминги
keys: перевод srt, субтитры перевод, srt python, перевести субтитры скриптом
desc: Файл .srt на другом языке с теми же таймкодами.
when: Есть субтитры и нужны на узбекском или русском.
steps:
1. `pip install srt`.
2. `subs = list(srt.parse(Path("in.srt").read_text("utf-8")))`.
3. Блоками по 20 реплик отправляй тексты в переводчик (LLM API или DeepL), прося вернуть JSON-список той же длины.
4. Проверь `len(ответ) == len(блок)`, иначе повтори блок.
5. `s.content = перевод` для каждой реплики.
6. `Path("out.srt").write_text(srt.compose(subs), "utf-8")`.
errors:
- Модель склеила две реплики: требуй точное число строк и сверяй.
- Длинная строка не влезает: переносить на 2 строки до 42 знаков.
check:
- Число блоков и таймкоды как в оригинале.

### qr-код-скриптом
name: Сгенерировать QR-код
keys: qr код, qrcode python, ссылка в qr, qr png
desc: PNG с QR для ссылки, контакта или Wi-Fi.
when: Нужен QR для ссылки на канал или визитки.
steps:
1. `pip install "qrcode[pil]"`.
2. `img = qrcode.make("https://t.me/name")`.
3. `img.save("qr.png")`.
4. Для печати: `qrcode.QRCode(box_size=12, border=4, error_correction=qrcode.constants.ERROR_CORRECT_H)`, потом `add_data`, `make_image(fill_color="black", back_color="white")`.
5. Wi-Fi: `WIFI:T:WPA;S:имя;P:пароль;;`.
6. Для видео держи тёмный на светлом фоне, с рамкой.
errors:
- Не сканируется: слишком мелкий или тонкая рамка, border не меньше 4.
- Логотип в центре ломает: нужен уровень H и небольшой логотип.
check:
- Наведи камеру телефона: открывается нужная ссылка.

### график-matplotlib-в-png
name: График matplotlib в PNG
keys: matplotlib, график png, plt.savefig, диаграмма python
desc: Чистый график просмотров по дням в файл для ролика.
when: Нужна картинка с цифрами для видео или отчёта.
steps:
1. `pip install matplotlib`.
2. `fig, ax = plt.subplots(figsize=(10,5.6), dpi=200)`.
3. `ax.plot(dates, views, linewidth=3)`.
4. Подписи: `ax.set_title("Просмотры")`; убери рамки: `ax.spines[["top","right"]].set_visible(False)`.
5. Сохрани: `fig.savefig("chart.png", transparent=True, bbox_inches="tight")`.
6. `plt.close(fig)` в цикле, иначе память.
errors:
- Русские буквы квадратами: поставь `plt.rcParams["font.family"]="Arial"` (есть на Mac).
- Окно виснет в скрипте: перед импортом pyplot `matplotlib.use("Agg")`.
check:
- chart.png открывается, текст читаем при 100%.

### статистика-csv-pandas
name: Статистика по CSV в pandas
keys: pandas, groupby, describe, посчитать по csv, сводка по таблице
desc: Сводка: среднее, сумма и топ значений по группам.
when: Нужно быстро понять данные из CSV.
steps:
1. `pip install pandas`.
2. `df = pd.read_csv("data.csv", parse_dates=["date"])`.
3. Обзор: `df.info()`, `df.describe()`.
4. По группам: `df.groupby("topic")["views"].agg(["count","mean","sum"])`.
5. Топ-10: `.sort_values("sum", ascending=False).head(10)`.
6. По месяцам: `df.set_index("date").resample("M")["views"].sum()`.
7. Сохрани: `.to_csv("summary.csv")`.
errors:
- Числа как object: `pd.to_numeric(df["views"], errors="coerce")`.
- KeyError: названия колонок с пробелами, смотри `df.columns`.
check:
- Сумма по группам = сумме всей колонки.

### склеить-много-csv
name: Объединить много CSV в один
keys: объединить csv, concat, склеить таблицы, одинаковые колонки
desc: Один файл из десятков месячных выгрузок.
when: Данные лежат в папке отдельными файлами.
steps:
1. `files = sorted(Path("in").glob("*.csv"))`.
2. Читай с пометкой: `frames = [pd.read_csv(f).assign(source=f.name) for f in files]`.
3. `df = pd.concat(frames, ignore_index=True)`.
4. Проверь колонки: `{tuple(f.columns) for f in frames}` — должно быть одно множество.
5. `df.to_csv("all.csv", index=False, encoding="utf-8-sig")`.
errors:
- Колонки в разном порядке/названиях: переименуй `rename(columns=...)` до concat.
- Заголовок вклеился в данные: файлы читались без header.
check:
- Строк в all.csv = сумме строк файлов.

### очистка-csv-pandas
name: Почистить CSV: дубли, пропуски, пробелы
keys: очистка данных, drop_duplicates, пропуски, dropna, strip пробелы
desc: Аккуратная таблица без повторов и мусорных значений.
when: Выгрузка грязная, перед анализом нужен порядок.
steps:
1. `df = pd.read_csv("raw.csv", dtype=str)` — всё как текст, ничего не потеряешь.
2. Пробелы: `df = df.apply(lambda c: c.str.strip())`.
3. Дубли: `df = df.drop_duplicates(subset=["email"])`.
4. Пропуски: `df = df.dropna(subset=["email"])`; остальное `fillna("")`.
5. Типы: `df["price"] = pd.to_numeric(df["price"].str.replace(",", "."), errors="coerce")`.
6. Сохрани новый файл, оригинал не трогай.
errors:
- Ведущие нули телефонов пропали: читай dtype=str.
- Удалилось лишнее: сначала `df.duplicated(subset=...).sum()` посмотреть.
check:
- Выведи число строк до и после.

### водяной-знак-на-фото
name: Водяной знак на пачку фото
keys: watermark, логотип на фото, pillow paste, подпись на картинке
desc: Логотип в углу всех картинок папки с прозрачностью.
when: Нужно подписать картинки перед публикацией.
steps:
1. `logo = Image.open("logo.png").convert("RGBA")`.
2. Масштаб логотипа к 15% ширины: `logo.thumbnail((im.width*0.15, im.height*0.15))`.
3. Прозрачность: `logo.putalpha(logo.getchannel("A").point(lambda a: int(a*0.6)))`.
4. Позиция: `pos = (im.width - logo.width - 30, im.height - logo.height - 30)`.
5. `im = im.convert("RGBA"); im.alpha_composite(logo, pos)`.
6. Сохрани `im.convert("RGB").save(out, quality=92)` в другую папку.
errors:
- Чёрный фон у логотипа: PNG без альфы, нужен прозрачный.
- Логотип ушёл за край: проверь позицию после thumbnail.
check:
- Результат смотри на светлом и тёмном фото.

### heic-в-jpg
name: Перевести HEIC с iPhone в JPG
keys: heic в jpg, pillow-heif, фото с айфона, конвертация heic
desc: Все .heic из папки становятся .jpg.
when: Фото с iPhone не открываются на сайте или в редакторе.
steps:
1. `pip install pillow pillow-heif`.
2. В начале: `from pillow_heif import register_heif_opener; register_heif_opener()`.
3. Обойди `Path(d).glob("*.heic")` (и `*.HEIC`).
4. `im = ImageOps.exif_transpose(Image.open(p))`.
5. `im.convert("RGB").save(p.with_suffix(".jpg"), quality=92)`.
6. Быстрый способ без Python: `sips -s format jpeg in.heic --out out.jpg` (встроен в macOS).
errors:
- cannot identify image: не вызван register_heif_opener.
- Расширения в разном регистре: ищи оба.
check:
- JPG открывается и стоит ровно.

### разложить-загрузки-по-типам
name: Разложить папку Downloads по типам
keys: сортировка файлов, организовать загрузки, shutil.move, порядок в папке
desc: Файлы разъезжаются по папкам Images, PDF, Video, Archives.
when: В Downloads каша.
steps:
1. Словарь: `kinds = {".jpg":"Images", ".png":"Images", ".pdf":"PDF", ".mp4":"Video", ".zip":"Archives"}`.
2. Обойди только файлы верхнего уровня: `for p in d.iterdir(): if p.is_file():`.
3. `dest = d / kinds.get(p.suffix.lower(), "Other")`.
4. `dest.mkdir(exist_ok=True)`.
5. Сначала режим проверки: печатай `print(p.name, "->", dest)`, потом включай `shutil.move`.
6. При совпадении имён добавляй суффикс `_1`.
errors:
- Перезаписался файл с тем же именем: проверяй `exists()`.
- Сдвинуты .app и частично скачанное: пропускай `.crdownload`, `.part`, `.download`.
check:
- Сухой прогон показал верный план.

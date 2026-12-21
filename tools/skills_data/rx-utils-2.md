# область: утилиты и командная строка — рецепты

### ресайз-картинок-по-длинной-стороне
name: Пакетно уменьшить фото до 1600 пикселей
keys: уменьшить фото, пакетный ресайз, imagemagick resize, mogrify, размер картинок для сайта
desc: Все JPG в папке уменьшены так, что длинная сторона не больше 1600 px.
when: Фото для сайта или превью слишком тяжёлые.
steps:
1. `brew install imagemagick`
2. Копию в новую папку: `mkdir out && magick mogrify -path out -resize "1600x1600>" -quality 85 *.jpg`
3. Знак > не увеличивает мелкие картинки.
4. Оригиналы остаются нетронутыми.
errors:
- Команда mogrify без -path затирает оригиналы: всегда указывайте -path.
- Нет magick: старая версия, пишите convert.
check:
- `magick identify out/*.jpg | head -3` показывает до 1600.

### конвертировать-в-webp
name: Конвертировать картинки в WebP
keys: webp, конвертация в webp, jpg в webp, cwebp, лёгкие картинки для сайта
desc: WebP-копии картинок в 2–3 раза легче JPG.
when: Нужно ускорить сайт.
steps:
1. Одна: `magick in.jpg -quality 80 out.webp`
2. Пачка: `for f in *.jpg; do magick "$f" -quality 80 "${f%.jpg}.webp"; done`
3. Без потерь для логотипов: `-define webp:lossless=true`.
errors:
- Нет поддержки webp: `brew reinstall imagemagick webp`.
- Мыло: поднимите quality до 88.
check:
- `ls -lh *.webp` легче оригиналов.

### водяной-знак-на-картинки
name: Наложить водяной знак на фото пачкой
keys: водяной знак, watermark, imagemagick composite, логотип на фото, подпись на фото
desc: PNG-знак стоит в правом нижнем углу всех фото.
when: Нужно подписать свои фото перед публикацией.
steps:
1. Подготовьте mark.png с прозрачным фоном.
2. Одна: `magick in.jpg mark.png -gravity southeast -geometry +30+30 -composite out.jpg`
3. Пачка: `mkdir out; for f in *.jpg; do magick "$f" mark.png -gravity southeast -geometry +30+30 -composite "out/$f"; done`
4. Прозрачнее: `\( mark.png -alpha set -channel A -evaluate multiply 0.5 +channel \)` вместо mark.png.
errors:
- Знак огромный: сначала `-resize 200x` у знака.
- Чёрный фон: у PNG нет альфа-канала.
check:
- Открыть out/: знак виден, не закрывает главное.

### коллаж-сеткой-montage
name: Коллаж-сетка из фото
keys: коллаж, сетка фото, montage, imagemagick montage, контактный лист
desc: Одна картинка из набора фото сеткой 3 на 3.
when: Нужен коллаж для обложки или поста.
steps:
1. `magick montage *.jpg -tile 3x3 -geometry 400x400+10+10 -background white sheet.jpg`
2. Квадратные клетки с обрезкой: перед -geometry добавьте `-resize 400x400^ -gravity center -extent 400x400`.
3. С подписями файлов: `-label '%f'` перед списком.
errors:
- Нет montage: убедитесь, что `magick montage`, а не просто montage.
- Фото разного размера: используйте -geometry.
check:
- sheet.jpg открывается, 9 фото в сетке.

### удалить-геометки-из-фото
name: Удалить геометки из фото перед публикацией
keys: удалить gps, геотег, exiftool gps, приватность фото, метаданные местоположения
desc: В копиях фото нет координат, остальные данные остаются.
when: Выкладываете фото и не хотите показывать место съёмки.
steps:
1. `brew install exiftool`
2. Проверка: `exiftool -gps:all photo.jpg`
3. Удалить GPS: `exiftool -gps:all= -overwrite_original photo.jpg`
4. Всё из папки: `exiftool -gps:all= -r -overwrite_original folder`
5. Все метаданные вообще: `-all=`.
errors:
- Без -overwrite_original создаётся файл _original.
- Соцсети сами чистят, но не надейтесь на это.
check:
- Повторный `exiftool -gps:all` ничего не выводит.

### фото-по-папкам-год-месяц
name: Разложить фото по папкам год-месяц
keys: разложить фото по датам, exiftool папки, сортировка по дате съёмки, год месяц
desc: Фото переехали в папки вида 2026-12 по дате съёмки.
when: Папка на тысячи снимков вперемешку.
steps:
1. Сначала попробуйте на копии.
2. `exiftool "-Directory<DateTimeOriginal" -d "%Y-%m" .`
3. Если нет даты съёмки, откат на дату файла: добавьте `"-Directory<FileModifyDate"` после.
4. Рекурсивно: `-r`.
errors:
- Видео не двигаются: у них QuickTime:CreateDate, добавьте этот тег.
- Дубли имён: exiftool не затирает, смотрите сообщения.
check:
- `ls` показывает папки 2026-11, 2026-12.

### markdown-в-docx-pandoc
name: Markdown в Word (DOCX) через Pandoc
keys: markdown в docx, pandoc, конвертировать в word, md в ворд, сценарий в docx
desc: Файл .docx с заголовками и списками из текста Markdown.
when: Заказчик просит Word, а вы пишете в Markdown.
steps:
1. `brew install pandoc`
2. `pandoc text.md -o text.docx`
3. Свой стиль: сохраните образец docx и `--reference-doc=style.docx`.
4. Содержание: `--toc`.
errors:
- Таблицы плохо: делайте их в pipe-формате Markdown.
- Картинки не видны: путь в md относительный от места запуска.
check:
- Открыть text.docx в Word или Pages.

### markdown-в-pdf-pandoc
name: Markdown в PDF через Pandoc
keys: markdown в pdf, pandoc pdf, md в pdf, кириллица pdf, xelatex
desc: PDF из Markdown с русским текстом.
when: Нужен документ для отправки.
steps:
1. `brew install pandoc` и `brew install --cask basictex`.
2. Откройте новый Терминал.
3. `pandoc text.md -o text.pdf --pdf-engine=xelatex -V mainfont="Helvetica Neue" -V geometry:margin=2cm`
4. Без LaTeX: сделайте HTML и печатайте в PDF из браузера: `pandoc text.md -s -o text.html`.
errors:
- Нет xelatex: перезапустите терминал или поставьте полный MacTeX.
- Нет глифа: смените mainfont на шрифт с кириллицей.
check:
- В PDF русский текст читаем.

### ocr-tesseract-картинка-в-текст
name: Вытащить текст из картинки через tesseract
keys: ocr, распознать текст, tesseract, текст со скриншота, скан в текст
desc: Текст из скана или скриншота в файле .txt.
when: Нужен текст с картинки, а не перепечатка.
steps:
1. `brew install tesseract tesseract-lang`
2. `tesseract scan.png out -l rus+eng`
3. Результат в out.txt.
4. Для узбекского (латиница): `-l uzb`.
5. Улучшить качество: увеличьте картинку `magick scan.png -resize 200% -colorspace Gray big.png`.
errors:
- Ничего не нашёл: язык не установлен, `tesseract --list-langs`.
- Мусор: фото кривое, выровняйте и добавьте контраст.
check:
- out.txt читается с мелкими ошибками.

### зеркальная-копия-на-внешний-диск
name: Зеркальная копия папки на внешний диск
keys: зеркало папки, rsync mirror, бэкап на внешний диск, синхронизировать с диском
desc: Папка на диске точно повторяет вашу, лишнее удалено.
when: Нужна простая резервная копия проекта.
steps:
1. Сначала пробный запуск: `rsync -avn --delete ~/Projects/ /Volumes/Backup/Projects/`
2. Читайте список: что удалится, что добавится.
3. Боевой: `rsync -av --delete --progress ~/Projects/ /Volumes/Backup/Projects/`
4. Слеш в конце исходника обязателен.
errors:
- Без слеша создаётся папка внутри папки.
- Диск не примонтирован: путь /Volumes неверный, проверьте `ls /Volumes`.
check:
- Повторный запуск с -n ничего не меняет.

### найти-файлы-больше-1-гб
name: Найти самые большие файлы на диске
keys: большие файлы, найти тяжёлые файлы, find size, место на диске, чем занято
desc: Список файлов больше 1 ГБ с размерами.
when: Мак забит и непонятно чем.
steps:
1. `find ~ -type f -size +1G -exec ls -lh {} + 2>/dev/null | awk '{print $5, $9}' | sort -hr | head -20`
2. По папкам: `du -sh ~/* | sort -hr | head`.
3. Интерактивно: `brew install ncdu`, затем `ncdu ~`.
4. Удаляйте только то, что узнали.
errors:
- Пишет permission denied: нормально, скрыто 2>/dev/null.
- Не видно Library: `du -sh ~/Library/* | sort -hr | head`.
check:
- Видны 5–10 самых больших файлов.

### handbrake-cli-пресет
name: Сжать видео HandBrake из командной строки
keys: handbrake, handbrakecli, пресет, сжать видео, перекодировать пачкой
desc: Видео пережато стандартным пресетом 1080p H.264 для телефонов.
when: Нужно сжать много роликов одной командой.
steps:
1. Установите HandBrakeCLI (отдельная программа с handbrake.fr, бесплатно).
2. Список пресетов: `HandBrakeCLI -z`
3. `HandBrakeCLI -i in.mov -o out.mp4 --preset "Fast 1080p30"`
4. Пачка: `for f in *.mov; do HandBrakeCLI -i "$f" -o "${f%.mov}.mp4" --preset "Fast 1080p30"; done`
errors:
- Нет команды HandBrakeCLI: CLI ставится отдельно, `brew install handbrake` даёт только приложение; скачайте CLI с handbrake.fr.
- Название пресета с ошибкой: возьмите точно из -z.
check:
- out.mp4 легче исходника и воспроизводится.

### jq-json-в-csv
name: Превратить JSON в таблицу CSV через jq
keys: json в csv, jq csv, таблица из json, @csv, выгрузка api
desc: Файл .csv с нужными колонками из массива JSON.
when: Ответ API нужно открыть в Numbers или Excel.
steps:
1. `brew install jq`
2. Пример данных: `[{"name":"a","views":10}]`
3. `jq -r '(["name","views"]), (.[] | [.name, .views]) | @csv' data.json > out.csv`
4. Вложенное поле: `.[] | [.user.name, .stats.likes]`.
errors:
- Cannot iterate: данные внутри ключа, начните с `.items[]`.
- Кириллица в Excel кракозябрами: импортируйте как UTF-8.
check:
- `head out.csv` показывает заголовок и строки.

### curl-код-ответа-и-время
name: Проверить сайт или API: код ответа и время
keys: curl код ответа, проверить api, http status, время ответа, curl -w
desc: Одной строкой видно код, время ответа и размер.
when: Сайт не открывается или API тормозит.
steps:
1. `curl -s -o /dev/null -w "%{http_code} %{time_total}s %{size_download}b\n" https://example.com`
2. Заголовки: `curl -I https://example.com`.
3. POST с JSON: `curl -s -X POST -H "Content-Type: application/json" -d '{"a":1}' URL`.
4. Следовать редиректам: `-L`.
errors:
- Код 000: нет связи или DNS, проверьте интернет.
- 301/302: добавьте -L.
check:
- Видно код 200 и время меньше секунды.

### скриншот-окна-без-тени
name: Снимок окна в файл через screencapture
keys: скриншот окна, screencapture, снимок без тени, скриншот через терминал, задержка
desc: PNG выбранного окна без тени, сразу в нужную папку.
when: Нужны чистые скриншоты для превью или инструкций.
steps:
1. `screencapture -iwo ~/Desktop/win.png`
2. Флаг -w: кликните по нужному окну.
3. Через 5 секунд весь экран: `screencapture -T 5 ~/Desktop/s.png`
4. В буфер: `screencapture -ic`.
errors:
- Чёрный экран: дайте Терминалу доступ в Privacy & Security, Screen Recording.
- Тень осталась: нужен флаг -o.
check:
- win.png открывается, без тени.

### heic-в-jpg-через-sips
name: Конвертировать HEIC в JPG через sips
keys: heic в jpg, sips, фото с iphone, конвертация heic, пакетно
desc: Все HEIC-фото из папки стали JPG без установки программ.
when: Фото с iPhone не открываются на сайте или у клиента.
steps:
1. Одно: `sips -s format jpeg -s formatOptions 90 IMG.HEIC --out IMG.jpg`
2. Пачка: `mkdir jpg; for f in *.HEIC; do sips -s format jpeg -s formatOptions 90 "$f" --out "jpg/${f%.HEIC}.jpg"; done`
3. Заодно уменьшить: `-Z 2000`.
errors:
- Нет файлов: расширение может быть .heic, смените в цикле.
- Нет даты: sips сохраняет EXIF, проверьте exiftool.
check:
- В jpg/ столько же файлов, сколько HEIC.

### объединить-pdf-в-один
name: Склеить несколько PDF в один
keys: объединить pdf, склеить pdf, pdfunite, merge pdf, документы в один файл
desc: Один PDF из нескольких, страницы по порядку.
when: Нужно отправить пакет документов одним файлом.
steps:
1. `brew install poppler`
2. `pdfunite a.pdf b.pdf c.pdf all.pdf`
3. Все файлы папки: `pdfunite *.pdf all.pdf` (all.pdf ставьте вне папки).
4. Без установки: Preview — перетащите страницы в боковую панель.
errors:
- Порядок не тот: пишите файлы по очереди вручную.
- Пароль на PDF: сначала снимите в Preview.
check:
- `pdfinfo all.pdf` показывает сумму страниц.

### сжать-pdf-ghostscript
name: Уменьшить размер PDF
keys: сжать pdf, уменьшить pdf, ghostscript, pdf слишком большой, gs
desc: PDF легче в 3–10 раз с читаемым текстом.
when: Почта или сайт не принимают тяжёлый PDF.
steps:
1. `brew install ghostscript`
2. `gs -sDEVICE=pdfwrite -dPDFSETTINGS=/ebook -dNOPAUSE -dBATCH -dQUIET -sOutputFile=small.pdf big.pdf`
3. Сильнее: `/screen`. Качественнее: `/printer`.
4. Без установки: Preview, File, Export, Quartz Filter, Reduce File Size.
errors:
- Картинки мылятся: возьмите /printer.
- Файл больше: уже оптимизирован, оставьте.
check:
- `ls -lh small.pdf` меньше исходного, текст читается.

### озвучить-текст-в-файл-say
name: Озвучить текст голосом Mac в аудиофайл
keys: say, текст в речь, озвучка в файл, голос macOS, tts терминал
desc: Файл m4a с голосом Mac из текста.
when: Нужна быстрая черновая озвучка или проверка текста на слух.
steps:
1. Список голосов: `say -v '?'`
2. `say -v Milena -o out.aiff "Привет, это проверка"`
3. Из файла: `say -v Milena -f text.txt -o out.aiff`
4. В m4a: `afconvert out.aiff out.m4a -d aac`
errors:
- Нет русского голоса: System Settings, Accessibility, Spoken Content, Manage Voices.
- Быстро: `-r 160` задаёт скорость слов в минуту.
check:
- Файл открывается и читается ровно.

### проверить-контрольную-сумму-файла
name: Проверить контрольную сумму скачанного файла
keys: checksum, sha256, shasum, проверить загрузку, хеш файла
desc: Видно, совпадает ли скачанный файл с оригиналом.
when: Скачали программу или образ и хотите убедиться, что файл целый.
steps:
1. `shasum -a 256 file.dmg`
2. Сравните вывод с суммой на сайте автора.
3. Автосравнение: `echo "ХЕШ  file.dmg" | shasum -a 256 -c`
4. md5: `md5 file.dmg`.
errors:
- Не совпало: перекачайте, ищите зеркало.
- Между хешем и именем нужны два пробела.
check:
- Команда -c пишет file.dmg: OK.

### образ-диска-dmg-из-папки
name: Упаковать папку в образ DMG
keys: dmg, образ диска, hdiutil, упаковать в dmg, отправить заказчику
desc: Файл .dmg, открывающийся двойным кликом как диск.
when: Нужно передать проект или приложение одним файлом.
steps:
1. `hdiutil create -volname "Project" -srcfolder ./Project -ov -format UDZO project.dmg`
2. UDZO сжимает данные.
3. Открыть: `hdiutil attach project.dmg`
4. Закрыть: `hdiutil detach /Volumes/Project`.
errors:
- Resource busy при detach: закройте файлы, добавьте -force.
- Много места: убедитесь, что есть запас на диске.
check:
- Двойной клик на project.dmg показывает содержимое.

### удалить-ds-store-с-флешки
name: Удалить мусор .DS_Store и ._ файлы
keys: ds_store, удалить мусор, dot_clean, ._ файлы, чистая флешка
desc: Папка и флешка без служебных файлов macOS.
when: Передаёте флешку на Windows или ТВ, и там видны лишние файлы.
steps:
1. Посмотрите: `find /Volumes/USB -name ".DS_Store" -o -name "._*"`
2. Склейте ._ файлы: `dot_clean /Volumes/USB`
3. Удалить .DS_Store: `find /Volumes/USB -name ".DS_Store" -delete`
4. Не создавать на сетевых дисках: `defaults write com.apple.desktopservices DSDontWriteNetworkStores true`
errors:
- Файлы снова появляются: Finder создаёт их при открытии.
- Path с пробелом: ставьте в кавычки.
check:
- Первая команда ничего не находит.

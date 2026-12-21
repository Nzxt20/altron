# область: утилиты

### ffmpeg-перекодировать-h264-h265
name: ffmpeg: перекодировать в H.264 или H.265
keys: ffmpeg, перекодировать, сжать видео, H.264, H.265, HEVC, crf, preset, mp4
desc: Видео меньшего размера в mp4, которое играет везде.
when: Файл слишком большой или нужен совместимый формат для YouTube и телефона.
steps:
1. Установка: `brew install ffmpeg`.
2. H.264: `ffmpeg -i in.mov -c:v libx264 -crf 20 -preset slow -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart out.mp4`.
3. crf: меньше — лучше и больше файл; 18 почти без потерь, 23 по умолчанию, 28 заметно хуже.
4. preset: от `ultrafast` до `veryslow`; `slow` — хороший баланс.
5. H.265: `-c:v libx265 -crf 24 -tag:v hvc1` (на 30–40 % меньше, но кодируется дольше; hvc1 нужен для Apple).
6. Быстро на Mac: `-c:v h264_videotoolbox -b:v 12M`.
errors:
- Нет `-pix_fmt yuv420p`: на телефонах не играет.
- Слишком низкий crf: файл огромный без выигрыша.
check:
- Размер упал, а картинка при просмотре без заметных потерь.

### ffmpeg-вырезать-без-перекодирования
name: ffmpeg: вырезать кусок без перекодирования
keys: ffmpeg, вырезать, обрезать видео, cut, trim, -ss, -t, без потерь
desc: Нужный отрезок вырезан за секунды без потери качества.
when: Надо отрезать начало, конец или фрагмент.
steps:
1. Быстро: `ffmpeg -ss 00:01:00 -i in.mp4 -t 00:00:30 -c copy out.mp4` (с 1:00, длина 30 секунд).
2. `-ss` ставь перед `-i` — это быстрый поиск.
3. Без `-t` — до конца файла.
4. С `-c copy` режет по ключевым кадрам, начало может сместиться на 1–2 секунды.
5. Точно по кадру: убери `-c copy` и добавь `-c:v libx264 -crf 18 -c:a aac`.
6. Если ломается звук или в начале чёрный кадр, добавь `-avoid_negative_ts make_zero`.
errors:
- `-ss` после `-i` на длинном файле: ждать минутами.
- Ждать точности кадра при `-c copy`.
check:
- Открой результат: начало и конец на нужных местах, звук есть.

### ffmpeg-склеить-ролики-concat
name: ffmpeg: склеить ролики (concat)
keys: ffmpeg, склеить видео, объединить, concat, соединить файлы
desc: Несколько файлов слиты в один без перекодирования.
when: Надо соединить части записи подряд.
steps:
1. Создай `list.txt`: по строке `file 'part1.mp4'`, `file 'part2.mp4'`.
2. `ffmpeg -f concat -safe 0 -i list.txt -c copy out.mp4`.
3. Файлы должны совпадать по кодеку, размеру, fps и частоте звука.
4. Если не совпадают — перекодируй: `ffmpeg -f concat -safe 0 -i list.txt -c:v libx264 -crf 20 -c:a aac out.mp4`.
5. Список из папки: `for f in *.mp4; do echo "file '$PWD/$f'"; done > list.txt`.
errors:
- Разные параметры при `-c copy`: рассинхрон или обрыв.
- Пробелы в именах без кавычек в списке.
check:
- Длительность результата равна сумме частей, на стыках нет скачков.

### ffmpeg-звук-извлечь-и-заменить
name: ffmpeg: извлечь или заменить звук
keys: ffmpeg, извлечь звук, mp3, убрать звук, заменить аудио, аудиодорожка
desc: Звук вынут в файл или заменён в видео без перекодирования картинки.
when: Нужна музыка из ролика или новая озвучка.
steps:
1. В mp3: `ffmpeg -i in.mp4 -vn -c:a libmp3lame -q:a 2 out.mp3` (q 2 ≈ 190 кбит/с).
2. Без перекодирования в m4a: `ffmpeg -i in.mp4 -vn -c:a copy out.m4a`.
3. Убрать звук: `ffmpeg -i in.mp4 -an -c:v copy mute.mp4`.
4. Заменить: `ffmpeg -i v.mp4 -i a.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest out.mp4`.
5. Для WAV под монтаж: `-vn -c:a pcm_s16le -ar 48000 out.wav`.
errors:
- Забыл `-map`: останется старый звук.
- `-c:a copy` в mp3 из дорожки AAC.
check:
- В плеере слышен нужный звук, длительность не изменилась.

### ffmpeg-gif-и-webp
name: ffmpeg: GIF и WebP из видео
keys: ffmpeg, gif, webp, анимация, гифка, превью анимированное
desc: Лёгкая анимация из куска видео.
when: Нужна гифка для сайта, чата или превью.
steps:
1. Вырежи кусок: `-ss 5 -t 4` перед `-i`.
2. GIF с хорошей палитрой: `ffmpeg -ss 5 -t 4 -i in.mp4 -vf "fps=15,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" out.gif`.
3. WebP легче и красивее: `ffmpeg -ss 5 -t 4 -i in.mp4 -vf "fps=15,scale=480:-1" -c:v libwebp -q:v 70 -loop 0 out.webp`.
4. Меньше файл: fps 10–12, ширина 320–480.
5. Для сайта вместо GIF лучше mp4/webm с `autoplay muted loop`.
errors:
- GIF без палитры: цветные полосы.
- 30 fps и 1080 px: файл на 50 МБ.
check:
- Файл меньше 5 МБ и выглядит гладко.

### ffmpeg-размер-и-вертикальный-формат
name: ffmpeg: изменить размер и сделать 9:16
keys: ffmpeg, scale, ресайз, вертикальное видео, 9:16, shorts, reels, crop
desc: Видео нужного размера, в том числе вертикальное 1080×1920 для Shorts.
when: Готовишь ролик для Shorts, Reels, TikTok или уменьшаешь размер.
steps:
1. Уменьшить: `ffmpeg -i in.mp4 -vf scale=1280:-2 -c:a copy out.mp4` (`-2` — высота чётная).
2. Центр-кроп в 9:16: `-vf "crop=ih*9/16:ih,scale=1080:1920"`.
3. Со смещением кадра: `crop=ih*9/16:ih:x=300:y=0`.
4. Без обрезки, на размытом фоне: `-filter_complex "[0:v]scale=1080:1920,boxblur=30[bg];[0:v]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2"`.
5. Добавь `-c:v libx264 -crf 20 -pix_fmt yuv420p -c:a aac`.
6. Для Shorts — до 3 минут.
errors:
- `scale=1280:720` на другой пропорции: картинка растянута.
- Нечётная высота: ошибка кодека.
check:
- В `ffprobe` размер 1080×1920, лица не обрезаны.

### ffmpeg-вшить-субтитры
name: ffmpeg: вшить субтитры
keys: ffmpeg, субтитры, srt, hardsub, burn subtitles, mov_text
desc: Субтитры добавлены в видео — отключаемые или выжженные в кадр.
when: Есть .srt и нужно выложить ролик с титрами.
steps:
1. Отключаемые (soft) в mp4: `ffmpeg -i in.mp4 -i sub.srt -c copy -c:s mov_text -metadata:s:s:0 language=rus out.mp4`.
2. Выжженные (hard): `ffmpeg -i in.mp4 -vf "subtitles=sub.srt:force_style='FontName=Arial,FontSize=24,Outline=2'" -c:a copy out.mp4`.
3. Кодировка файла — UTF-8.
4. Путь без пробелов; Windows-стиль не нужен.
5. Для YouTube лучше загружай `.srt` отдельно в Studio, а hard — для Reels и TikTok.
errors:
- Кракозябры: файл не в UTF-8.
- `-c copy` вместе с `-vf`: фильтр не применится.
check:
- В плеере титры видны в нужное время.

### ffmpeg-нормализовать-громкость-loudnorm
name: ffmpeg: нормализовать громкость (−14 LUFS)
keys: ffmpeg, loudnorm, громкость, LUFS, нормализация звука, YouTube громкость
desc: Звук выровнен до −14 LUFS, как любит YouTube.
when: Ролик слишком тихий, громкий или разный по частям.
steps:
1. Быстро: `ffmpeg -i in.mp4 -af loudnorm=I=-14:TP=-1.5:LRA=11 -c:v copy -c:a aac -b:a 192k out.mp4`.
2. Замер: `ffmpeg -i in.mp4 -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null -`.
3. Точнее в два прохода: подставь `measured_I`, `measured_TP`, `measured_LRA`, `measured_thresh` из замера в `loudnorm=...:measured_I=..:linear=true`.
4. Для голоса в Shorts и подкастов цель −16 LUFS; −14 — YouTube/музыка.
5. Пик не выше −1.5 dBTP.
errors:
- Однопроходный loudnorm на музыке с тихими местами: «дышит».
- Забыл `-c:v copy`: видео перекодируется зря.
check:
- Повторный замер даёт `input_i` около −14.

### ffmpeg-ускорить-и-замедлить
name: ffmpeg: ускорить и замедлить видео
keys: ffmpeg, ускорить видео, замедлить, setpts, atempo, тайм-лапс, slow motion
desc: Видео и звук ускорены или замедлены в нужное число раз.
when: Нужен таймлапс, ускоренный фрагмент или замедление.
steps:
1. Ускорить в 2 раза: `ffmpeg -i in.mp4 -filter_complex "[0:v]setpts=0.5*PTS[v];[0:a]atempo=2.0[a]" -map "[v]" -map "[a]" out.mp4`.
2. Замедлить в 2 раза: `setpts=2.0*PTS` и `atempo=0.5`.
3. Только видео, без звука: `-vf "setpts=0.25*PTS" -an` (в 4 раза).
4. `atempo` держи в пределах 0.5–2.0, больше — цепочкой: `atempo=2.0,atempo=2.0`.
5. Плавное замедление: сначала `minterpolate=fps=60`, но это медленно.
errors:
- Ускорил видео, а звук остался прежним.
- Слишком большой `setpts` при исходных 24 fps: рывки.
check:
- Длительность изменилась в нужное число раз, звук не рассинхронен.

### ffmpeg-кадры-и-видео
name: ffmpeg: видео в кадры и кадры в видео
keys: ffmpeg, кадры, frames, png sequence, скриншот из видео, image sequence
desc: Видео разобрано на картинки или картинки собраны в видео.
when: Нужны кадры для обложки, нейросети, или секвенция из After Effects/Blender.
steps:
1. Папка: `mkdir frames`.
2. Все кадры: `ffmpeg -i in.mp4 frames/%05d.png`; один в секунду: `-vf fps=1`.
3. Один кадр: `ffmpeg -ss 00:00:12 -i in.mp4 -frames:v 1 cover.png`.
4. Сборка: `ffmpeg -framerate 30 -i frames/%05d.png -c:v libx264 -crf 18 -pix_fmt yuv420p out.mp4`.
5. Если нумерация с другого числа: `-start_number 100`.
6. Для JPG-качества: `-q:v 2`.
errors:
- Имена без ровной нумерации (`1.png`, `10.png`): нарушен порядок.
- Забыл `-framerate`: 25 fps вместо нужных.
check:
- Число кадров равно длительности × fps, видео соответствует секвенции.

### ffprobe-параметры-файла
name: ffprobe: узнать параметры файла
keys: ffprobe, параметры видео, кодек, fps, разрешение, битрейт, длительность, mediainfo
desc: Видно разрешение, кодек, fps, битрейт и длительность файла.
when: Надо проверить файл перед монтажом, загрузкой или перекодированием.
steps:
1. Коротко: `ffprobe -hide_banner in.mp4`.
2. Видео: `ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,r_frame_rate,bit_rate -of default=nw=1 in.mp4`.
3. Длительность: `ffprobe -v error -show_entries format=duration -of csv=p=0 in.mp4`.
4. Всё в JSON: `ffprobe -v quiet -print_format json -show_format -show_streams in.mp4`.
5. `r_frame_rate=30000/1001` значит 29.97 fps.
6. Переменный fps (VFR) из записи экрана перекодируй в постоянный: `-r 30`.
errors:
- Брать расширение за формат: смотри кодек.
- Забыть про звук: смотри `-select_streams a:0`.
check:
- Параметры совпадают с требованиями площадки (например 1080p, H.264, AAC).

### yt-dlp-скачать-видео-в-лучшем-качестве
name: yt-dlp: скачать видео в лучшем качестве
keys: yt-dlp, скачать видео, youtube-dl, загрузка, лучшее качество, mp4
desc: Видео скачано в лучшем качестве одним файлом mp4.
when: Нужен свой ролик или материал, который можно скачивать по правам.
steps:
1. Установка: `brew install yt-dlp ffmpeg`.
2. Команда: `yt-dlp -f "bv*+ba/b" --merge-output-format mp4 -o "%(title)s.%(ext)s" "URL"`.
3. Потолок 1080p: `-f "bv*[height<=1080]+ba/b[height<=1080]"`.
4. Папка: `-P ~/Downloads/video`.
5. Если сайт блокирует: `--cookies-from-browser safari` (или chrome).
6. Обновление при сбоях: `brew upgrade yt-dlp`.
7. Качай только своё, лицензионное или то, что разрешено правилами сайта.
errors:
- Нет ffmpeg: видео и звук отдельно.
- Старая версия: ошибки 403 и «unable to extract».
check:
- Файл открывается со звуком и нужным разрешением.

### yt-dlp-только-звук
name: yt-dlp: только звук в mp3 или m4a
keys: yt-dlp, скачать звук, mp3, m4a, аудио с YouTube, извлечь аудио
desc: Из ссылки получен аудиофайл с обложкой и тегами.
when: Нужна озвучка, разрешённая музыка или подкаст.
steps:
1. mp3: `yt-dlp -x --audio-format mp3 --audio-quality 0 -o "%(title)s.%(ext)s" "URL"`.
2. m4a без перекодирования: `yt-dlp -f "ba[ext=m4a]" -o "%(title)s.%(ext)s" "URL"`.
3. Обложка и теги: добавь `--embed-thumbnail --embed-metadata`.
4. Для монтажа WAV: `-x --audio-format wav`.
5. Нужен ffmpeg для конвертации.
6. Проверь права на использование трека, особенно музыки.
errors:
- Выкладывать чужую музыку в свои ролики: Content ID.
- Перекодирование m4a в mp3 дважды: потеря качества.
check:
- Файл воспроизводится, теги и обложка есть.

### yt-dlp-субтитры
name: yt-dlp: скачать субтитры
keys: yt-dlp, субтитры, srt, vtt, автосубтитры, transcript, скачать титры
desc: Субтитры ролика сохранены в srt без загрузки видео.
when: Нужен текст ролика для конспекта, перевода или анализа.
steps:
1. Посмотреть доступные: `yt-dlp --list-subs "URL"`.
2. Свои и авто: `yt-dlp --skip-download --write-subs --write-auto-subs --sub-langs "ru,en" --convert-subs srt -o "%(title)s" "URL"`.
3. Только авто: убери `--write-subs`.
4. Результат: `Название.ru.srt`.
5. Чистый текст из srt: `grep -v -E '^[0-9]+$|-->' файл.srt | sed '/^$/d'`.
6. Если нет субтитров, расшифруй звук через whisper.
errors:
- Список `--sub-langs "all"`: десятки файлов.
- Авто-субтитры содержат повторы строк.
check:
- Файл `.srt` создан, текст читается.

### yt-dlp-плейлист-и-форматы
name: yt-dlp: плейлист и выбор формата
keys: yt-dlp, плейлист, -F, формат, список форматов, качество, канал
desc: Плейлист скачан по порядку, формат выбран осознанно.
when: Нужен целый плейлист или конкретное качество и кодек.
steps:
1. Посмотри форматы: `yt-dlp -F "URL"` — столбцы ID, разрешение, кодек.
2. Выбор по ID: `yt-dlp -f 137+140 "URL"` (видео+звук).
3. Сортировка проще: `-S "res:1080,codec:h264"` — H.264 легче для монтажа.
4. Плейлист: `yt-dlp --yes-playlist -o "%(playlist_index)02d - %(title)s.%(ext)s" "URL"`.
5. Часть: `-I 1:10` (первые 10) или `--playlist-items 3,5,7`.
6. Не качать повторно: `--download-archive done.txt`.
7. Лимит скорости: `-r 5M`.
errors:
- Формат VP9/AV1 в монтажной программе: тормоза или не открывается.
- Качать сотни видео без `--download-archive`.
check:
- Файлы пронумерованы, повторный запуск пропускает скачанное.

### git-начать-репозиторий-и-gitignore
name: git: начать репозиторий и .gitignore
keys: git init, репозиторий, .gitignore, первый коммит, GitHub, gh repo create
desc: Проект под git с правильным .gitignore и первым коммитом.
when: Начинаешь новый проект или впервые ставишь его под git.
steps:
1. `brew install git gh`; один раз: `git config --global user.name "Имя"` и `user.email`.
2. В папке проекта: `git init -b main`.
3. Создай `.gitignore` ДО первого коммита: `venv/`, `__pycache__/`, `.env`, `.DS_Store`, `node_modules/`, `*.log`.
4. `git add . && git status` — проверь список, потом `git commit -m "init"`.
5. Уже попавшее в git: `git rm -r --cached venv` и коммит.
6. GitHub: `gh auth login`, затем `gh repo create имя --private --source=. --push`.
errors:
- Закоммитил `.env` с ключами: ключ считай утёкшим, перевыпусти.
- Большие видео в git: используй отдельное хранилище.
check:
- `git status` чистый, `.env` и `venv` не в списке `git ls-files`.

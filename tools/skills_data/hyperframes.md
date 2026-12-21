# область: уроки HyperFrames

### chto-takoe-hyperframes
name: Что такое HyperFrames
keys: hyperframes, html в видео, видео из html, gsap видео, рендер html, studio
desc: Понимание, когда HyperFrames подходит и как он делает видео.
when: Нужен ролик из текста, графиков, титров, оверлеев или вертикальный клип без монтажки.
steps:
1. HyperFrames рендерит HTML в видео: ставит паузную таймлайн на каждый кадр, поэтому каждый рендер одинаковый.
2. Корень проекта — `index.html`; сцены лежат в `compositions/`, медиа и шрифты в `assets/`.
3. Новое видео по умолчанию 1920×1080, 30 fps.
4. Всё видимое должно зависеть только от времени таймлайна.
5. Правки можно делать в превью (десктоп-приложение HyperFrames) — оно правит те же файлы.
errors:
- Брать его, когда нужна обычная запись экрана: для этого он не нужен.
- Делать озвучку, субтитры и другой формат, если их не просили.
check:
- `npx hyperframes check --json` не показывает ошибок.

### ustanovka-i-proverka-hyperframes
name: Установка и проверка окружения HyperFrames
keys: установка hyperframes, node, ffmpeg, doctor, chrome, не рендерит
desc: Рабочее окружение, где превью и рендер запускаются без ошибок.
when: Первый запуск на Маке или рендер падает с ошибкой Chrome или FFmpeg.
steps:
1. Нужны Node.js 22+ и FFmpeg: `brew install ffmpeg`.
2. Запускай CLI как `npx hyperframes <команда>`; у каждой команды есть `--help`.
3. Проверка: `npx hyperframes doctor` (с `--json` всегда код 0, смотри поле `ok`).
4. Нет Chrome: `npx hyperframes browser ensure`.
5. Мало памяти: закрой другие Chrome, поставь `--quality draft` или меньше `--workers`.
errors:
- Node ниже 22.
- Не читать строку `Fix:` в ошибке — там готовое решение.
check:
- `doctor` показывает FFmpeg, FFprobe и Chrome как ok.

### novyj-proekt-hyperframes-init
name: Создание проекта HyperFrames
keys: init, новый проект, hyperframes init, вертикальное видео, шаблон, портрет
desc: Готовый каркас проекта нужного формата.
when: Начинаешь новое видео.
steps:
1. `npx hyperframes init my-video --skip-skills` — пустой проект.
2. Формат: `--resolution portrait` (1080×1920), `landscape`, `square`, `landscape-4k`.
3. Шаблон только если нужен: `--example kinetic-type` (есть warm-grain, swiss-grid, product-promo, nyt-graph и др.).
4. Со своим файлом: `--video clip.mp4` или `--audio track.mp3` (сразу транскрибируется Whisper; отключить — `--skip-transcribe`).
5. Сайт как тема: `npx hyperframes capture <url> --json`.
errors:
- Забыть `--skip-skills`: init начнёт ставить навыки.
- Использовать результат capture, если есть `BLOCKED.md` или `ok: false`.
check:
- В папке есть `index.html`, `compositions/`, `assets/`.

### struktura-kompozicii-hyperframes
name: Структура корневой композиции
keys: index.html, data-composition-id, data-duration, root, корневая композиция
desc: Корректный `index.html`, который подключает сцены.
when: Собираешь или правишь корень проекта.
steps:
1. Корневой div: `data-composition-id="main"`, `data-start="0"`, `data-duration`, `data-width`, `data-height`.
2. Длину видео задаёт `data-duration` корня: лишнее обрезается, при коротком — держится последний кадр.
3. Сцену подключай div-ом с `data-composition-src="compositions/intro.html"`, `data-start`, `data-duration`.
4. Id хоста, корня сцены и ключа `window.__timelines` — одинаковые.
5. Корень держит только хосты сцен, медиа и аудио.
errors:
- Разные id: каждый рендер ждёт 45 с на сцену и даёт статику.
- Клип длиннее `data-duration` корня: он не проиграется.
check:
- `npx hyperframes timeline --json` показывает все клипы с `absStart`/`absEnd`.

### pravila-klipov-hyperframes
name: Правила клипов и таймлайна
keys: class clip, data-start, контракт рендера, paused timeline, tl, window.__timelines
desc: Композиция, которая рендерится детерминированно.
when: Пишешь любой анимированный элемент.
steps:
1. Каждый элемент во времени: `class="clip"`, `data-start`, `data-duration` в секундах; он виден на `[start, start+duration)`.
2. Каждая композиция строит одну паузную таймлайн: `window.__timelines["id"] = tl` — после всех tween.
3. Запрещены `Date.now()`, `Math.random()` без seed, fetch, таймеры, `repeat: -1`.
4. Не анимируй `display`, `visibility`, `autoAlpha` на `.clip` — анимируй дочерний элемент.
5. Двигай через transform, не `left/top/width/height`.
errors:
- CSS `transform` на элементе, который трогает GSAP.
- Конечное состояние ровно на конце клипа — оно не отрисуется.
check:
- `lint` без `gsap_css_transform_conflict` и `gsap_animates_clip_element`.

### podkompozicii-i-stseny
name: Сцены в compositions/
keys: sub-composition, сцена, template, fromTo, #root, подкомпозиция
desc: Отдельная сцена-файл, которую можно править независимо.
when: Видео длиннее нескольких секунд или из нескольких частей.
steps:
1. Одна сцена — один файл в `compositions/`; короткие понятные id.
2. Стили, разметка и скрипты внутри `<template>`; корень сцены стилизуй как `#root` с `inset: 0`.
3. Внутри сцены используй `fromTo`, не `from`: при перемотке `from` даёт сдвиг.
4. Не добавляй таймлайн сцены в корневой через `add()` — рантайм ведёт её сам.
5. Намеренный выход за край: `data-layout-allow-overflow`, `data-layout-allow-overlap`.
errors:
- Стили и скрипты вне `<template>` отбрасываются.
- Обращаться из сцены к элементам другого файла.
check:
- `snapshot` середины каждой сцены: нет крошечного текста и пустого героя.

### animacii-gsap-tajming
name: Анимации GSAP и тайминг
keys: gsap, tween, tl.to, анимация, время появления, stagger
desc: Точный по времени сценарий анимаций.
when: Анимируешь появление, исчезновение и движение.
steps:
1. Ставь tween на абсолютные секунды: `tl.to(el, {…}, 2.4)`.
2. Стартовое состояние — в `fromTo`, не в CSS.
3. Задержка: `data-start="intro + 0.5"` (пробелы обязательны); опечатка молча даёт 0.
4. Повторы конечные: `repeat: Math.max(0, Math.floor(duration / cycle) - 1)`.
5. Случайность — только с seed (mulberry32).
6. Для `<span>` с transform нужен `display: inline-block`.
errors:
- Регистрация таймлайна до асинхронной сборки: пустой кадр.
- Два таймлайна на одно свойство одного элемента.
check:
- Каждый клип в `timeline --json` виден в нужное время.

### dvizhenie-i-izing-v-hyperframes
name: Ритм, easing и качество движения
keys: easing, ease, expo.out, power4.out, плавность, ритм, motion blur, пружина
desc: Движение, которое не выглядит сгенерированным.
when: Анимация кажется дёшево или роботизированно.
steps:
1. Быстрое движение 0.3–0.6 с; появление — длинный хвост (`expo.out`, `power4.out`), уход — разгон (`power3.in`).
2. Выход короче входа на 40–50 %.
3. Следующий элемент стартует, когда предыдущий готов на 30–50 %.
4. Stagger: слова 60–120 мс, пункты списка 40–80 мс.
5. Motion blur для быстрых 2D: `data-motion-blur="on"` на корне, затем `check`.
6. Меняй вход у разных титров, не всё «fade и вверх».
errors:
- Один `power2.out` 0.5 с на всё.
- Дышащие и пульсирующие циклы вместо движения.
check:
- В видео 3–5 видов переходов, у каждого есть причина.

### tekst-i-zagolovki-hyperframes
name: Текст и титры в кадре
keys: титр, заголовок, размер текста, время чтения, lower third
desc: Читаемые титры с правильным размером и временем.
when: Добавляешь надпись или заголовок.
steps:
1. Размер титра 4–9 % высоты кадра, одна-две строки; ключевое слово — цветом-акцентом.
2. Время показа: 0.5 с + 0.3 с на слово; последняя строка — не меньше 2 с.
3. Выход: размытие и затухание 0.13–0.25 с.
4. Текст держи внутри title-safe (80 %), контент — внутри 90 %.
5. Вписать в ширину: `window.__hyperframes.fitTextFontSize(text, {fontFamily, fontWeight, maxWidth})`.
errors:
- Приземлившийся титр продолжает ползти или увеличиваться.
- Строка короче времени чтения (`line_unread`).
check:
- `check` не даёт `text_below_floor` и `line_unread`.

### shrifty-hyperframes
name: Шрифты в HyperFrames
keys: шрифт, font-face, woff2, Inter, Montserrat, кириллица
desc: Шрифты, которые одинаково рендерятся везде.
when: Подбираешь шрифт или текст не того начертания.
steps:
1. По имени работают встроенные: Inter, Montserrat, Outfit, Nunito, Oswald, League Gothic, Archivo Black, Roboto, Open Sans, Lato, Poppins, Playfair Display и др.
2. Любой другой — `@font-face` с файлом: `src: url('assets/fonts/x.woff2')`.
3. Путь без начального `/`.
4. Для облачного рендера не используй только `local('…')`: файл должен быть в проекте.
5. Проверь кириллицу в `snapshot`.
errors:
- Шрифт без `@font-face`: ошибка `font_family_without_font_face`.
- Системный шрифт заменяется ближайшим встроенным.
check:
- Lint без ошибок шрифтов, текст в snapshot нужного начертания.

### video-audio-kartinki-v-hyperframes
name: Видео, звук и картинки в композиции
keys: video, audio, data-has-audio, data-media-start, обрезка, скорость, картинка
desc: Правильно вставленное медиа без пропавшего звука.
when: Добавляешь ролик, музыку, голос или фото.
steps:
1. Файлы клади в `assets/`; путь `assets/...` без `/`.
2. `<video>` со звуком: `data-has-audio="true"`; без — `muted playsinline`.
3. Музыка и голос — отдельный `<audio>` с `id`, `data-volume="1"`.
4. Обрезка — `data-media-start`; скорость — `data-playback-rate` (0.1–10).
5. Видео и картинки на весь кадр: `position:absolute; left:0; top:0`, размер холста.
6. Подними `data-duration` корня до конца нового клипа.
errors:
- `<audio>` без `id`: его нет в миксе.
- `crossorigin` на медиа; тайминг на обёртке вместо `<video>`.
check:
- `lint` без `video_missing_muted` и `media_missing_id`.

### muzyka-i-zvuk-hyperframes
name: Музыка и звуковые эффекты
keys: музыка, битa, beats, whoosh, уровень звука, LUFS, normalize-audio
desc: Ролик со звуком, который попадает в картинку.
when: Ролик дольше ~15 секунд.
steps:
1. Бери свою дорожку; без музыки сообщи, что отдаёшь тихим.
2. Биты: `npx hyperframes beats --json`; в аудио-теге нужен `data-timeline-role="music"` или id с `music`.
3. Эффекты только по причине: клик, whoosh на смене сцены, pop на плашке; пик на 1 кадр позже картинки.
4. Музыка под голос около 0.14 громкости; пик не выше −1 dBTP, микс −16…−14 LUFS.
5. Выровнять: `npx hyperframes normalize-audio`.
errors:
- Один и тот же whoosh на каждом стыке.
- Музыка с энергией ниже 150 Гц: на телефоне не слышна.
check:
- `npx hyperframes audio <video> --json`: звук есть, громкость в норме.

### dorozhki-lanes-studio
name: Дорожки (lanes) в Studio
keys: data-track-index, дорожка, lanes, z-index, track-kind
desc: Аккуратная раскладка клипов по дорожкам.
when: Много слоёв и в Studio путаница.
steps:
1. `data-track-index` влияет только на вид в Studio, порядок рисования — `z-index`.
2. Сцены встык — одна дорожка; плашки и субтитры поверх — следующая.
3. Звуковые эффекты на одной дорожке, музыка и голос — каждая на своей.
4. Новый клип — на самую нижнюю дорожку своего вида, где нет пересечений.
5. На хостах: `data-track-kind="graphics"`, на хосте субтитров `captions`.
errors:
- Новая дорожка под каждый клип.
- Более 3 клипов в одном файле: предупреждение `timeline_track_too_dense`.
check:
- `lint` без наложений на одной дорожке.

### subtitry-hyperframes-transcribe
name: Субтитры: расшифровка речи
keys: субтитры, transcribe, whisper, транскрипция, srt, vtt
desc: Файл со словами и временем для субтитров.
when: В ролике есть речь и нужны субтитры.
steps:
1. `npx hyperframes transcribe <файл> --json`.
2. По умолчанию модель `small.en` переводит речь на английский. Не английский: `--model small --language <код>`.
3. Речь поверх музыки: `--model medium.en`.
4. Результат — `assets/transcript.json`; `--to srt` или `--to vtt` пишет файл.
5. Прочитай текст: больше 20 % значков `♪` или `�` — модель не справилась.
errors:
- Whisper выдумывает «Thank you.» в тишине в конце.
- Два слова в одной записи.
check:
- Слова в транскрипте совпадают с речью на слух.

### oformlenie-subtitrov-hyperframes
name: Оформление субтитров
keys: caption, группы слов, субтитры в кадре, caption-style, позиция субтитров
desc: Субтитры, читаемые на телефоне.
when: Есть транскрипт и нужен вид субтитров.
steps:
1. Готовый стиль: `npx hyperframes catalog --tag caption-style --json`, потом `add`.
2. Группы: 2–3 слова для энергии, 3–5 для разговора, 4–6 для спокойного; одна группа на экране.
3. Первая группа не с 0 с, а с 0.1–0.3 с.
4. Каждая группа заканчивается `tl.set(group, {opacity:0, visibility:"hidden"}, end)`.
5. Позиция: горизонтально 80–120 px от низа, вертикально ~600–700 px; не на лице.
6. Все группы — в одном хосте с `data-track-kind="captions"`.
errors:
- `left:50%; translateX(-50%)`: обрезается по краям.
- `overflow: hidden` режет масштабируемые слова.
check:
- `snapshot` на ширине 360 px: субтитры читаются.

### peremennye-hyperframes
name: Переменные для текста и медиа
keys: variables, data-var-text, data-var-src, data-composition-variables, шаблон
desc: Текст, цвета и медиа, которые меняются без правки кода.
when: Нужен шаблон для серии роликов.
steps:
1. На `<html>` пропиши `data-composition-variables='[{"id":"headline","type":"string","label":"Заголовок","default":"…"}]'`.
2. Типы: `string`, `number`, `color`, `boolean`, `enum`.
3. Привязка: `data-var-text="id"`, `data-var-src="id"`, `var(--id)` в CSS.
4. Для блока значения — `data-variable-values` на его хосте.
5. Партия роликов: `npx hyperframes render --batch rows.json -o "renders/{name}.mp4"`.
errors:
- Менять переменными `data-duration` корня: нельзя.
- Медиа со звуком без настоящего `src` в запасе.
check:
- В панели Variables Studio значения меняют видео.

### proverka-lint-check-hyperframes
name: Проверка lint и check
keys: lint, check, ошибка, проверка композиции, sweep_static, contrast
desc: Композиция без ошибок до превью и рендера.
when: После правок, перед показом и рендером.
steps:
1. `npx hyperframes lint` после первого прохода.
2. `npx hyperframes check --json` — главный барьер: lint, рантайм, раскладка, контраст.
3. Исправь каждую ошибку, прочитай строку `Fix:`; предупреждения взвесь.
4. `--snapshots` — кадры с найденными местами; `--strict` падает и на предупреждениях.
5. Пока есть lint-ошибка, аудит раскладки не идёт; «0 samples» значит не проверено.
errors:
- Запускать через `npm run`.
- Глушить `data-layout-allow-*` на целом блоке вместо маленькой обёртки.
check:
- `check` без ошибок; 3 с без изменений не дают `sweep_static`.

### snapshot-i-obzor-rolika
name: Snapshot и просмотр кадров
keys: snapshot, кадры, review, REVIEW.md, мобильный вид
desc: Проверка глазами по кадрам до рендера.
when: Закончил правки, ролик длиннее 15 секунд.
steps:
1. `npx hyperframes snapshot` — PNG в `.hyperframes/artifacts/snapshots/`.
2. Точечно: `--at 1.5,4`, `--range START,END --frames 8`, `--composition <id>`.
3. Для фильма: `snapshot --review` — три листа, включая вид 360 px.
4. Опиши каждый кадр одним предложением, как незнакомец.
5. Проблемы пиши: `t · где · что → изменение`, ранг P0/P1/P2; исправь P0.
errors:
- Оценивать фильм баллами из 10.
- Верить глазу вместо чисел: обрезанную подпись на листе не видно.
check:
- После фикса сними только изменённое, P0 не остаётся.

### prevyu-hyperframes
name: Превью в Studio
keys: preview, превью, studio, порт 3002, background
desc: Открытая ссылка для просмотра и ручной правки.
when: Перед рендером нужно показать результат.
steps:
1. `npx hyperframes preview --background` (порт по умолчанию 3002, свой — `--port 4567`).
2. Файлы перезагружаются сами при изменениях.
3. Дай ссылку вида `http://localhost:<порт>/#project/<имя-папки>`, не путь к `index.html`.
4. Убедись, что ссылка отвечает 200.
5. Жди одобрения; рендер — только после него.
errors:
- Рендерить сразу после успешного `check`.
- Давать путь к файлу вместо адреса.
check:
- Страница открывается и ролик проигрывается.

### render-hyperframes
name: Рендер в видео
keys: render, mp4, quality, draft, delivery, fps, webm, прозрачный, отрендерить ролик, рендер ролика
desc: Готовый MP4 нужного качества.
when: Превью одобрено.
steps:
1. Черновик: `npx hyperframes render --quality draft -o out.mp4`.
2. Основной: `--quality looks` (по умолчанию, CRF 16); финал: `--quality delivery`.
3. 60 fps: `--fps 60` (рендер вдвое дольше).
4. Другие форматы: `--format webm` (прозрачный), `mov`, `gif`, `png-sequence`.
5. Воспроизводимо: `--docker`; 4K: `--resolution 4k`.
6. Проверь `ffprobe`: длительность равна `data-duration`.
errors:
- Без `-o` файл получает имя с временем в `renders/`.
- Не проверить файл на нулевой размер.
check:
- Файл не пустой, длительность совпала, кадры не чёрные.

### reestr-hyperframes-catalog-add
name: Поиск в реестре и установка
keys: registry, catalog, add, блок, компонент, готовый эффект, переход
desc: Готовый блок или компонент вместо ручной сборки.
when: Нужен переход, титр, график, зерно, caption-стиль.
steps:
1. Ищи по-английски: `npx hyperframes catalog --query "reveal a headline one line at a time" --json`.
2. Фильтры: `--type block|component`, `--tag <тег>`.
3. Установка: `npx hyperframes add <имя> --json` — покажет файлы и код подключения.
4. Блок ложится в `compositions/<имя>.html`, компонент — в `compositions/components/`.
5. Установленное — обычный код: правь и режь.
errors:
- Запрос не на английском: `No searchable words in query`.
- Включать `--on-device` молча (скачает ~33 МБ).
check:
- Файл появился в `compositions/`, `lint` проходит.

### podklyuchenie-bloka-i-komponenta
name: Подключение блока и компонента
keys: data-composition-src, wire block, компонент в сцену, camera-shake, grain-overlay
desc: Установленный элемент работает внутри вашего видео.
when: После `hyperframes add`.
steps:
1. Блок: div с `data-composition-src="compositions/<имя>.html"`, `data-composition-id` как внутри блока, `data-start`, `data-duration`, `data-width`, `data-height`.
2. Положение — через CSS хоста (`position:absolute; right:0; width:40%`).
3. Компонент: прочитай комментарий в начале файла, перенеси HTML, стили и JS в свою сцену.
4. Цвета и шрифты привяжи к своим; для одного показа — `data-variable-values`.
5. Бит-блоки: время из `beats --json` минус `data-start` хоста.
errors:
- Менять префиксы id в блоке: два элемента столкнутся.
- Не прописать `data-duration` — блок не покажется.
check:
- `lint` и `snapshot`: элемент виден в нужный момент.

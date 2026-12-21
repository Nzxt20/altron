# область: HyperFrames — рецепты

### razdelenie-ekrana-video-i-kartochka
name: Экран пополам: видео и карточка
keys: сплит экрана, split, видео и карточка, видео сбоку, раскладка
desc: Видео спикера с одной стороны, карточка с фактом с другой.
when: Спикер рассказывает, рядом нужен текст или цифра.
steps:
1. Ландшафт 1920×1080: видео в 960, 0, 960×1080; карточка слева.
2. Портрет 1080×1920: видео в 0, 960, 1080×960.
3. Альтернатива «стопка»: видео сверху 14, 14, 1892×548.
4. Карточка входит 0.4 с `power2.out`, уходит 0.35 с `power2.in`.
5. Перекомпоновку видео делай 0.5–0.7 с только между карточками, трансформами на обёртке.
6. Одна карточка на 6–8 с (до минуты).
errors:
- Видео обрезается: размер по пропорции источника.
- Карточка статична дольше ~8 с «умирает»: смени её.
check:
- `check --json`: нет перекрытий текст/видео.

### steklyannaya-kartochka-nad-videom
name: Стеклянная карточка над ярким видео
keys: стеклянная карточка, glass, плашка поверх видео, затемнение под текстом
desc: Читаемая карточка поверх светлого кадра.
when: Текст белый на белом при светлом видео.
steps:
1. Под карточкой тёмная подложка: градиент `rgba(0,0,0,.55)` сверху до `.72` внизу.
2. Сама карточка: `rgba(15,16,22,.78)` и `backdrop-filter: blur(22px)`.
3. Слоты в 1920×1080: 48, 460, 660×540; в 1080×1920: 24, 1280, 1032×564.
4. Корень сцены прозрачный, иначе скроет видео.
5. Более 3 тайм-элементов в одном файле — `timeline_track_too_dense`: дели на сцены.
errors:
- Белое на белом: подложка слабая, усиль.
- Корень залит: сделай прозрачным.
check:
- `check` без `text_occluded`; контраст в `snapshot`.

### tekst-za-golovoj-spikera
name: Текст за головой спикера
keys: текст за человеком, вырезать фон, remove background, титр за головой
desc: Крупное слово стоит между фоном-видео и вырезанным человеком.
when: Нужен глянцевый эффект «титр за спиной».
steps:
1. `npx hyperframes remove-background` (первый запуск качает ~168 МБ; на CPU ≈2 fps).
2. Порядок слоёв по `z-index`: видео, титры, вырезка.
3. Слово закрыто головой на 30–55%.
4. Тряску и наезд делай на видео и вырезке вместе, в одной обёртке.
5. На вырезку `data-layout-allow-occlusion`.
6. Смотри `snapshot`.
errors:
- Ошибка `text_occluded` для WebM: добавь `data-layout-allow-occlusion`.
- Слово «съедено» (>65%): перекомпонуй.
check:
- Слово читается в каждом кадре своего окна.

### prozrachnyj-overlej-webm
name: Прозрачный оверлей (WebM)
keys: прозрачный фон, webm, mov, оверлей для монтажа, alpha, титр без фона
desc: Анимированный титр с прозрачностью для вставки в другой монтаж.
when: Титр нужен в DaVinci или другом редакторе поверх видео.
steps:
1. Сцена без заливки фона, корень прозрачный.
2. `npx hyperframes render --format webm -o titr.webm`.
3. Для ProRes-подобного: `--format mov`.
4. Не клади фон на корень; цвет — на дочерний слой, если фон нужен.
5. Импортируй файл в редактор на верхнюю дорожку.
errors:
- Фон чёрный: корень был залит.
- Формат mp4 не держит прозрачность: нужен webm/mov.
check:
- Открой первый кадр: шахматка вместо фона.

### gif-iz-kompozicii
name: GIF из композиции
keys: гиф, gif, анимация для сайта, loop gif, README
desc: Короткий цикл как GIF-файл.
when: Нужна анимация для сайта или PR.
steps:
1. Делай композицию короткой (2–5 с).
2. `npx hyperframes render --format gif -o a.gif`.
3. Циклы: `--gif-loop 0` (бесконечно, по умолчанию).
4. `--fps` ниже (15–24) — файл легче; `--resolution` меньше.
5. Не используй `repeat:-1` в GSAP: конечные повторы.
errors:
- Файл огромный: короче и меньше fps.
- Зацикленность дёргает: последний кадр = первый.
check:
- Размер файла разумный и цикл не дёргается.

### chernovoj-i-finalnyj-render
name: Черновой и финальный рендер
keys: render, рендер, качество, draft, delivery, экспорт mp4
desc: Быстрый черновик, затем чистый файл для YouTube.
when: Готов проект, нужен mp4.
steps:
1. `npx hyperframes render --quality draft -o draft.mp4` — для проверки.
2. После превью и одобрения: `--quality delivery -o final.mp4`.
3. 60 fps удвоит время: `--fps 60` только если нужно.
4. Тонкий текст: `--chroma-subsampling 444`.
5. Хочешь одинаковый результат на разных машинах: `--docker`.
6. Не рендери «просто потому что check зелёный».
errors:
- Долго и тяжело: `--workers` меньше или `--quality draft`.
- Имя с датой: задай `-o`.
check:
- Файл не пустой, длина равна root `data-duration`.

### proverka-gotovogo-mp4
name: Проверка готового mp4
keys: проверить рендер, ffprobe, длительность, звук в файле, проверка видео
desc: Подтверждено, что файл целый, нужной длины и со звуком.
when: Сразу после рендера.
steps:
1. `ffprobe -v error -show_entries format=duration -of csv=p=0 final.mp4` — сравни с root `data-duration`.
2. `npx hyperframes audio final.mp4 --json` — звук есть, удары на месте, громкость в норме.
3. Достань кадры и посмотри (первый, середину, конец).
4. Размер файла не ноль.
5. Звук ты не слышал — так и напиши («измерено, не прослушано»).
errors:
- Чёрный хвост: клип заходит за конец root `data-duration`, подрежь.
- Нет звука: у `<audio>` нет `id`.
check:
- Длительность совпадает, `audio --json` показывает звук.

### paketnyj-render-iz-tablicy
name: Серия роликов из таблицы
keys: пакетный рендер, batch, серия роликов, шаблон с переменными, много версий
desc: Один шаблон рендерится в несколько версий с разным текстом.
when: Нужно 10 однотипных роликов с разными названиями.
steps:
1. Объяви переменные в `data-composition-variables` на `<html>`.
2. Привяжи: `data-var-text="title"`.
3. Таблица `rows.json` со значениями по id.
4. `npx hyperframes render --batch rows.json -o "renders/{name}.mp4"`.
5. Один рендер: `--variables '{"title":"Galaxy S"}'`; строже: `--strict-variables`.
6. Нельзя менять длительность корня переменной.
errors:
- Неизвестный ключ: используй `--strict-variables`.
- Не меняется блок: значения задавай на хосте в `data-variable-values`.
check:
- Все файлы из таблицы появились и открываются.

### rolik-iz-sajta-capture
name: Ролик из сайта
keys: сайт в видео, capture, снимок сайта, скриншоты сайта, видео про сайт
desc: Страница снята и превращена в проект с картинками и текстом.
when: Показать сайт клиента или магазина.
steps:
1. `npx hyperframes capture https://example.com --json`.
2. Требуй `ok:true`, нет `BLOCKED.md`, не «very little text».
3. Скриншоты в `screenshots/`, шрифты и цвета — `extracted/tokens.json`.
4. Показывай настоящие скриншоты, не пересобирай страницу.
5. Бренд-цвет: тот, что чаще встречается; синий `#0000EE` не акцент.
errors:
- BLOCKED.md: не рендери, повтори в новую папку `-o`.
- Страница тяжёлая: `--timeout` или `--capture-budget` больше.
check:
- `ok:true` и каталог ассетов не пуст.

### start-iz-gotovogo-primera
name: Старт из готового шаблона
keys: шаблон, init example, kinetic type, product promo, готовый пример
desc: Проект создан из одного из встроенных примеров.
when: Хочешь начать не с пустого листа.
steps:
1. `npx hyperframes init promo --skip-skills --example kinetic-type`.
2. Список: blank, warm-grain, play-mode, swiss-grid, vignelli, decision-tree, kinetic-type, product-promo, nyt-graph.
3. Размер: `--resolution portrait` или `square`.
4. Со своим видео: `--video clip.mp4` (запустит Whisper; `--skip-transcribe` отключит).
5. `lint`, `preview`.
errors:
- Не хочешь установку навыков: оставляй `--skip-skills`.
- Транскрипция с английским: укажи `--model`, `--language`.
check:
- `npx hyperframes info` показывает проект.

### kod-na-ekrane-code-blocks
name: Код на экране
keys: код в ролике, печатающийся код, code diff, code typing, показать код
desc: Фрагмент кода печатается или подсвечивается в сцене.
when: Показ кода в уроке по сайту.
steps:
1. `npx hyperframes catalog --query code --json`.
2. `npx hyperframes add code-typing` (есть также `code-diff`, `code-morph`, `code-highlight`, `code-scroll`).
3. Блок — сцена 1920×1080, данные в `window.__TOKENS` и `window.__BLOCK`.
4. `code-typing`: время = символы / скорость; впиши в `data-duration`.
5. `diff` и `morph` — минимум 2 состояния.
6. При титрах оставь поле снизу.
errors:
- Не успевает допечататься: увеличь duration.
- Строки со сдвигом: highlight с 0, scroll с 1.
check:
- `snapshot --at` в конце: код полностью напечатан.

### grafik-ili-diagramma-v-rolike
name: График для ролика
keys: график, диаграмма, chart, цифры в графике, столбцы
desc: Одна диаграмма рисуется по порядку чтения и подсвечивает главное.
when: Показать динамику цен или продаж.
steps:
1. `npx hyperframes catalog --query chart --json`, `add data-chart` или `bar-chart-race`.
2. Порядок: рамка и ось, линия-ориентир, данные, одна аннотация на главной точке.
3. Один ряд цветом, остальные серые.
4. Свои данные из одного модуля; подпись-источник мелко.
5. Библиотеку графиков двигай из `onUpdate` твина GSAP, не её анимацией.
6. Не используй круговую диаграмму.
errors:
- Всё сразу: рисуй по порядку.
- Легенда: подпись прямо на метке.
check:
- Главная точка выделена, источник указан.

### karta-mesta-dlya-istoricheskogo-rolika
name: Карта места для исторического ролика
keys: карта, местность, полёт камеры, bake basemap, спутник, Самарканд на карте
desc: Облёт от Земли до улицы записан в видео-фон с метками поверх.
when: Показать, где произошло событие.
steps:
1. Настоящее место — на снимках, не рисуй контуры.
2. `PROJECTION=globe FROM="lng,lat" CENTER="lng,lat" ZSTART=1.85 ZEND=16 node scripts/bake-basemap.mjs` (`--help` покажет остальное).
3. Нужна сеть; пекай один раз, один за раз; сохрани MP4.
4. Метки, границы, названия — живой SVG по `<NAME>-coords.json`; двигай, когда камера стоит.
5. Источник внизу мелко («Esri, Maxar, Earthstar Geographics» или «© CARTO, © OpenStreetMap»), `data-layout-ignore`.
errors:
- Тайлы меняются между рендерами: используй запечённое видео.
- Метка мимо: уточни `scripts/locate.mjs`.
check:
- Метка на месте при остановке камеры.

### proverka-na-ekrane-telefona
name: Проверка ролика на размере телефона
keys: проверка на телефоне, 360 px, review, контрольные кадры, читаемость
desc: Контактные листы показывают, читается ли текст на маленьком экране.
when: Перед рендером, особенно для Shorts.
steps:
1. `npx hyperframes check --json`: смотри `line_unread`, `dead_stretch`, `text_below_floor`.
2. `npx hyperframes snapshot --review` — три листа: старты сцен, стыки, кадры 360 px.
3. Движение: `snapshot --range 2,4 --frames 8`.
4. Каждую проблему запиши: время, где, что менять; P0 исправь.
5. Править только то, что названо; потом один новый snapshot.
errors:
- Мелкий текст: от 2.6% короткой стороны кадра и больше.
- Пустые 3 с подряд: добавь движение.
check:
- Текст читается на 360 px, нет P0.

### oshibka-sceny-45-sekund-id-hosta
name: Ошибка: сцена ждёт 45 секунд
keys: рендер зависает, статичные кадры, host id, сцена не грузится, 45 секунд
desc: Id хоста, корня сцены и ключа таймлайна совпадают.
when: Рендер медленный, сцены статичны или пусты.
steps:
1. В `index.html`: `id="intro" data-composition-id="intro"`.
2. В `compositions/intro.html`: `data-composition-id="intro"` на `#root`.
3. Ключ: `window.__timelines["intro"] = tl;` после всех твинов.
4. Стили и скрипты только внутри `<template>`.
5. Если скрипт асинхронный — регистрируй в конце колбэка.
6. Пустой статичный корень: `data-no-timeline`.
errors:
- Три разных id: приведи к одному.
- Таймлайн зарегистрирован раньше async-сборки: перенеси в конец.
check:
- `check` без `missing_data_no_timeline`, сцена анимирована.

### oshibka-shrift-ne-najden
name: Ошибка: шрифт не найден
keys: шрифт не работает, font_face, кириллица шрифт, свой шрифт, woff2
desc: Свой шрифт подключён файлом и доступен при рендере.
when: Lint ругается `font_family_without_font_face` или шрифт подменяется.
steps:
1. Положи `.woff2` в `assets/fonts/`.
2. В файле сцены: `@font-face{font-family:"X";src:url('assets/fonts/x.woff2')}`.
3. Встроенные по имени: Inter, Montserrat, Oswald, Playfair Display, Roboto и т.д. — только латиница.
4. Для кириллицы проверь в `snapshot`; нет — свой файл.
5. Путь без ведущего `/`, также в сценах.
6. `local('Name')` в облаке не работает: давай файл.
errors:
- `font_face_local_only`: добавь файл.
- Шрифт без нужного веса даёт «ложную жирность»: бери реальные веса.
check:
- `lint` без ошибок шрифта, глифы на месте.

### oshibka-video-muted-gsap-clip
name: Ошибки lint: звук видео и анимация клипа
keys: video_missing_muted, gsap_animates_clip_element, ошибка lint, transform конфликт
desc: Три частых ошибки исправлены по порядку.
when: `lint` или `check` вернул эти правила.
steps:
1. `video_missing_muted`: у `<video>` добавь `data-has-audio="true"` или `muted`.
2. `gsap_animates_clip_element`: анимируй ребёнка `.clip`, не сам клип; `visibility`/`display` не твинить.
3. `gsap_css_transform_conflict`: старт задай в `fromTo`, а не CSS `transform`.
4. Двигай `x/y/scale`, не `left/top/width/height`.
5. `npx hyperframes lint` затем `check --json`.
errors:
- Анимация на обёртке видео: время ставь на `<video>`, обёртку не таймь.
- `from` дрейфует при перемотке: используй `fromTo`.
check:
- `check --json` без ошибок; кадры предсказуемы.

### oshibka-klip-ne-poyavlyaetsya-duration
name: Ошибка: клип не виден или обрезан
keys: клип пропал, не играет, clip_ends_past_root_duration, обрезан конец, длительность
desc: Клип показан в нужное время и укладывается в ролик.
when: Элемента нет на экране или он вдруг исчез.
steps:
1. У каждого тайм-элемента `class="clip"`, `data-start`, `data-duration`.
2. Клип виден на `[start, start+duration)`: конечное состояние поставь чуть раньше конца.
3. Длина ролика — `data-duration` корня: лишнее режется, нехватка держит последний кадр.
4. Подними root `data-duration`, если клип дальше.
5. Слот сцены (`data-duration` хоста) тоже должен покрывать её.
6. `npx hyperframes timeline --json` — посмотри `absStart/absEnd`.
errors:
- `subcomposition_blanks_before_host`: удлини слот сцены.
- `data-start` с опечаткой в ссылке (`"intro + 0.5"`) падает в 0: проверь snapshot.
check:
- В timeline клип в нужном окне.

### oshibka-net-zvuka-v-rendere
name: Ошибка: нет звука в рендере
keys: нет звука, audio, музыка не слышна, crossorigin, media_missing_id
desc: Все аудио попали в итоговый микс.
when: Рендер немой или часть звука пропала.
steps:
1. У каждого `<audio>` есть `id`.
2. Убери `crossorigin` с медиа.
3. Видео со звуком: `data-has-audio="true"`, иначе `muted`; музыка и голос — отдельным `<audio>`.
4. Путь `assets/...` без начального `/`.
5. `data-volume` не 0; `data-duration` задан, иначе играет весь файл.
6. После рендера `npx hyperframes audio out.mp4 --json`.
errors:
- `media_missing_id`: добавь id.
- Звук есть в превью, нет в рендере: проверь crossorigin и путь.
check:
- `audio --json` показывает звук нужной громкости.

### render-ne-zapuskaetsya-doctor
name: Рендер не запускается: doctor
keys: render failed, chrome не найден, ffmpeg, doctor, не открывается превью
desc: Найдено, чего не хватает системе, и поправлено.
when: Рендер или превью падают с ошибкой Chrome или FFmpeg.
steps:
1. `npx hyperframes doctor` (с `--json` смотри `.ok`).
2. Нет FFmpeg: `brew install ffmpeg`.
3. Нет Chrome: `npx hyperframes browser ensure`.
4. Нужен Node.js 22 или новее.
5. Мало памяти: закрой другие Chrome, `--workers` меньше, `--quality draft`.
6. Тяжёлая страница не успела: `--browser-timeout 120`.
errors:
- Диск полон: `npx hyperframes clean --dry-run`, затем `clean`; `.hyperframes` не удаляй.
- Chrome сразу закрывается в песочнице: рендери вне неё или `--docker`.
check:
- `doctor` без fail, тест-рендер `--quality draft` проходит.

### oshibka-layout-tekst-vyhodit-za-kadr
name: Ошибка: текст вылез или перекрыт
keys: overflow, layout, текст не влезает, перекрытие, data-layout-allow
desc: Замечания проверки раскладки устранены или осознанно разрешены.
when: `check` сообщает про выход за кадр, перекрытие или текст в зоне титров.
steps:
1. Контент держи в 90% action-safe, титры и ключевой текст в 80%.
2. Текст под ширину: `window.__hyperframes.fitTextFontSize(text,{fontFamily,fontWeight,maxWidth})`.
3. Сначала правь вёрстку; `overflow:hidden` проверку не заглушает.
4. Намеренный выход: `data-layout-allow-overflow` на маленькой обёртке; перекрытие — `data-layout-allow-overlap`; закрытие текста — `data-layout-allow-occlusion`.
5. Декор вне проверки: `data-layout-ignore`.
errors:
- Опт-аут на всём корне прячет настоящие дефекты: ставь на узкий элемент.
- Проверка не запускается пока есть lint-ошибка: сначала `lint`.
check:
- `check --json` пуст по layout.

### otkrytie-maskoj-clip-path
name: Открытие кадра маской
keys: маска, clip-path, шторка, открытие картинки, reveal
desc: Картинка или видео открывается вырезом без изменения времени источника.
when: Нужно красиво открыть фото или блок.
steps:
1. Обёртка вокруг медиа, внутри `<img>` или `<video>` с таймингом.
2. `tl.fromTo(wrap,{clipPath:"inset(0 100% 0 0)"},{clipPath:"inset(0 0% 0 0)",duration:0.6,ease:"power3.out"},t)`.
3. Круг от точки: `circle(0% at 50% 50%)` → `circle(75% at 50% 50%)`.
4. Анимируй обёртку, не `.clip`.
5. Фон корня при шейдерных переходах держи на дочернем слое.
errors:
- `clip-path` на таймленном `<video>`: перенеси на обёртку.
- Резкий старт: ease длинным хвостом.
check:
- `snapshot --range` показывает рост выреза.

# область: фронтенд

### css-flexbox-раскладка
name: Flexbox: раскладка в ряд и колонку
keys: flex, flexbox, display flex, justify-content, align-items, gap, flex-wrap, выровнять по центру, ряд, колонка
desc: Одномерная раскладка: элементы в ряд или колонку с выравниванием и промежутками.
when: Когда нужен ряд кнопок, шапка, центрирование, карточки в линию.
steps:
1. Контейнеру: display: flex; gap: 16px.
2. Направление: flex-direction: row (по умолчанию) или column.
3. Главная ось: justify-content: space-between | center | flex-start. Поперечная: align-items: center | stretch.
4. Перенос: flex-wrap: wrap; элементу flex: 1 1 240px — растёт, сжимается, база 240.
errors:
- justify-content путают с align-items: смотри направление оси.
- Текст не сжимается и вылезает: добавь min-width: 0 у flex-детей.
check:
- Сузь окно: ряд переносится, ничего не вылезает.
- DevTools: значок flex рядом с элементом показывает оси.

### css-grid-раскладка
name: CSS Grid: сетка карточек
keys: grid, css grid, grid-template-columns, сетка карточек, repeat, auto-fit, minmax, fr, grid-area, двумерная сетка
desc: Двумерная сетка: колонки и ряды задаются в одном месте.
when: Когда нужна сетка карточек или макет страницы с областями.
steps:
1. display: grid; gap: 24px.
2. Три колонки: grid-template-columns: repeat(3, 1fr).
3. Адаптивные карточки без медиазапросов: grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)).
4. Область: grid-template-areas: "header header" "side main"; элементу grid-area: main.
5. Растянуть на 2 колонки: grid-column: span 2.
errors:
- 1fr не сжимается из-за длинного слова: ставь minmax(0, 1fr).
- Забыли gap, используют margin.
- auto-fill и auto-fit путают: fit растягивает карточки на пустое место.
check:
- Сузь окно до 360: карточки идут в одну колонку.
- DevTools → Layout → Grid показывает линии сетки.

### sticky-шапка-почему-не-прилипает
name: sticky: почему не прилипает
keys: sticky, липкий элемент, прилипающая шапка, position sticky не работает, sticky сайдбар, top 0
desc: Как сделать прилипающую шапку или сайдбар и найти причину, если не липнет.
when: Когда sticky не работает или нужна липкая шапка.
steps:
1. Элементу: position: sticky; top: 0; z-index: 50; background: #fff.
2. Родитель должен быть выше самого элемента, иначе липнуть негде.
3. У предков не должно быть overflow: hidden/auto/scroll — они ломают sticky. Замени на overflow: clip.
4. Для сайдбара: align-self: flex-start у flex/grid-ребёнка, иначе он растянут на всю высоту.
5. Смещение под шапку: top: 72px.
errors:
- Не задан top (или bottom): sticky ничего не делает.
- overflow на body или обёртке.
- Высота родителя равна высоте элемента.
check:
- Прокрути страницу: элемент остаётся на месте и не уходит под другие.
- DevTools: идёшь вверх по предкам и ищешь overflow.

### css-переменные-custom-properties
name: CSS-переменные
keys: css переменные, custom properties, var, --color, :root, токены, тема на переменных, переменная в css
desc: Значения, которые задаёшь один раз и используешь везде, включая смену темы.
when: Когда цвета и размеры повторяются в стилях.
steps:
1. Объяви: :root { --accent: #2563eb; --space-4: 16px; --radius: 12px; }.
2. Используй: color: var(--accent); с запасом var(--accent, #000).
3. Локальная перезапись: .card.danger { --accent: #dc2626 }.
4. Тема: [data-theme="dark"] { --bg: #0f1115; --text: #e6e8ec }.
5. Вычисления: padding: calc(var(--space-4) * 2).
errors:
- Опечатка в имени: значение молча пустое.
- Переменная в media-запросе: так нельзя.
- Переменная в одном месте и копии цвета в другом.
check:
- Смена одной переменной меняет цвет везде.
- DevTools → Computed показывает итоговое значение.

### container-queries-css
name: Container queries
keys: container query, контейнерные запросы, @container, container-type, адаптивный компонент, карточка по ширине блока
desc: Адаптивность компонента по ширине его блока, а не окна.
when: Когда карточка стоит в узкой колонке и в широкой и должна выглядеть по-разному.
steps:
1. Родителю: container-type: inline-size; container-name: card.
2. Правило: @container card (min-width: 480px) { .card { display: grid; grid-template-columns: 160px 1fr } }.
3. Единицы относительно контейнера: cqw, cqi (1cqi = 1% ширины).
4. Размеры шрифта: font-size: clamp(1rem, 4cqi, 1.5rem).
5. Медиазапросы оставь для общей раскладки страницы, container — для компонентов.
errors:
- Стилизуешь сам контейнер в его же запросе: стили применяются только к потомкам.
- container-type без указания: запрос молчит.
check:
- Помести компонент в узкую и широкую колонку: вид меняется.
- Размер окна не влияет на компонент.

### адаптив-mobile-first-медиазапросы
name: Адаптив: mobile-first
keys: адаптивная вёрстка, медиазапросы, @media, min-width, mobile first, viewport, перестроить на телефоне, брейкпоинт
desc: Пиши стили сначала для телефона, а на широких экранах добавляй.
when: Когда страница ломается на телефоне или планшете.
steps:
1. В head: <meta name="viewport" content="width=device-width, initial-scale=1">.
2. Базовые стили — для телефона, без media.
3. Расширяй: @media (min-width: 768px) { … } и @media (min-width: 1024px) { … }.
4. Единицы: rem, %, ch, clamp(); не фиксируй width: 1200px, ставь max-width.
5. Картинки: img { max-width: 100%; height: auto }.
errors:
- Нет meta viewport: телефон показывает десктоп в мелком виде.
- Горизонтальный скролл из-за width: 100vw + padding.
- max-width вместо min-width вперемешку.
check:
- DevTools → Toggle device toolbar (Cmd+Shift+M): проверь 360, 768, 1280.
- Нет горизонтального скролла.

### async-await-ошибки-и-promise-all
name: async/await и ошибки
keys: async await, promise, promise.all, try catch, await в цикле, параллельные запросы, unhandled rejection, then
desc: Как писать асинхронный код читаемо и не терять ошибки.
when: Когда несколько запросов подряд или «молча» не работает.
steps:
1. async function load() { try { const x = await get(); } catch (e) { показать(e) } }.
2. Независимые запросы запускай параллельно: const [a, b] = await Promise.all([getA(), getB()]).
3. Чтобы один сбой не ронял остальные: Promise.allSettled([...]).
4. Не используй await внутри forEach: берёшь for…of или Promise.all(items.map(...)).
5. Всегда возвращай или await-ь промис, иначе ошибка уйдёт в «unhandled rejection».
errors:
- await в цикле на независимых запросах: медленно.
- forEach(async …): не ждёт.
- try без await: catch не поймает.
check:
- В Network запросы стартуют одновременно.
- В Console нет «Uncaught (in promise)».

### es-модули-import-export
name: Модули ES: import и export
keys: модули, import, export, type module, default export, импорт js, разделить код, Cannot use import statement
desc: Как разбить JS на файлы и подключить их без сборщика.
when: Когда скрипт вырос или ошибка «Cannot use import statement».
steps:
1. В HTML: <script type="module" src="/main.js"></script> — модуль отложен и в строгом режиме.
2. Именованный: export function add() {} → import { add } from './math.js' (расширение .js обязательно без сборщика).
3. По умолчанию: export default App → import App from './App.js'.
4. Динамически: const m = await import('./chart.js') — подгрузка по требованию.
5. Не смешивай require и import в одном проекте.
errors:
- Открытие через file://: CORS блокирует модули — запускай сервер (npx vite или python -m http.server).
- Круговые импорты: undefined.
check:
- В Console нет ошибок импорта.
- Нет модулей, которые никто не использует.

### react-router-маршруты
name: React: маршруты (React Router)
keys: react router, маршрутизация, страницы react, navigate, Link, useParams, вложенные маршруты, 404 react, spa
desc: Как разбить одностраничное приложение на адреса.
when: Когда в React-приложении нужны страницы и ссылки.
steps:
1. npm i react-router (v7); создай router: createBrowserRouter([{ path: '/', element: <Layout/>, children: [{ index: true, element: <Home/> }, { path: 'items/:id', element: <Item/> }, { path: '*', element: <NotFound/> }] }]).
2. Подключи: <RouterProvider router={router} />.
3. Ссылки — <Link to="/items/5">, подсветка текущей — <NavLink>.
4. Параметр: const { id } = useParams(); программный переход: useNavigate().
errors:
- <a href> вместо Link: страница перезагружается.
- 404 при обновлении страницы на хостинге: нет fallback.
check:
- Прямая ссылка /items/5 открывается после перезагрузки.
- Кнопка «Назад» возвращает на предыдущую страницу.

### react-error-boundary
name: React: границы ошибок
keys: error boundary, ошибка в компоненте, белый экран react, componentDidCatch, react-error-boundary, fallback ошибки
desc: Как не уронить всё приложение из-за ошибки в одном виджете.
when: Когда любая ошибка при рендере даёт белый экран.
steps:
1. Установи: npm i react-error-boundary.
2. Оберни рискованный блок: <ErrorBoundary fallback={<p>Что-то пошло не так</p>} onError={report}><Widget/></ErrorBoundary>.
3. Кнопка «Повторить» через FallbackComponent и resetErrorBoundary.
4. Ставь границы вокруг маршрутов и независимых виджетов, не одну на всё.
5. Ошибки в обработчиках событий и async-коде граница не ловит: ловит try/catch.
errors:
- Одна граница на корень: падает всё.
- Ожидаешь, что ловит ошибки fetch.
- Fallback без способа продолжить.
check:
- Брось throw в виджете: остальная страница работает.
- Ошибка уходит в лог.

### aria-и-роли-доступность
name: ARIA: когда нужен и как
keys: aria, aria-label, role, aria-expanded, доступность компонента, скринридер атрибуты, aria-hidden, aria-live
desc: Когда семантики HTML не хватает и нужны атрибуты ARIA.
when: Когда делаешь кастомное меню, модалку, вкладки.
steps:
1. Первое правило: если есть нативный тег (button, details, dialog), используй его, а ARIA не нужен.
2. Кнопка-иконка: <button aria-label="Закрыть">.
3. Раскрывающиеся: aria-expanded="true|false" и aria-controls="id".
4. Динамические сообщения: <div role="status" aria-live="polite"> для результатов, role="alert" для ошибок.
5. Декор прячь: aria-hidden="true".
errors:
- role="button" на div без клавиатуры (Enter и Пробел).
- aria-label, который противоречит видимому тексту.
- aria-hidden на фокусируемом элементе.
check:
- VoiceOver зачитывает название и состояние элемента.
- Lighthouse Accessibility не показывает ошибок ARIA.

### фокус-и-клавиатура
name: Фокус и управление с клавиатуры
keys: фокус, focus, tabindex, focus-visible, клавиатура, tab, outline, ловушка фокуса, skip link
desc: Чтобы всем можно было пользоваться без мыши.
when: Когда проверяешь доступность или делаешь модалку и меню.
steps:
1. Не убирай обводку: :focus-visible { outline: 2px solid #2563eb; outline-offset: 2px }.
2. tabindex="0" — добавить в порядок, "-1" — фокус только из кода; значений больше 0 не используй.
3. Порядок Tab = порядок в DOM, меняй разметку, а не tabindex.
4. Модалка: при открытии переведи фокус внутрь, держи в ней (или <dialog>), при закрытии верни на кнопку.
5. Esc закрывает окна и меню, стрелки — внутри табов и меню.
errors:
- outline: none без замены.
- Модалка не отдаёт фокус обратно.
- tabindex="5" ломает порядок.
check:
- Пройди страницу только клавишей Tab и Shift+Tab: всё достижимо и видно.
- Esc закрывает все всплывающие элементы.

### проверка-скринридером
name: Проверка скринридером
keys: скринридер, voiceover, nvda, screen reader, озвучка сайта, как слышат слепые, проверка доступности, alt
desc: Как за 10 минут проверить, как сайт читает программа для незрячих.
when: Когда сдаёшь сайт или форму и хочешь убедиться, что их можно использовать.
steps:
1. На Mac включи VoiceOver: Cmd+F5; на Windows бесплатный NVDA.
2. Навигация по заголовкам: VO+Cmd+H (VoiceOver), H (NVDA): структура должна быть логичной.
3. Пройди по ссылкам и кнопкам: у каждой понятное название, не «нажмите здесь».
4. Формы: поле читается вместе с подписью и ошибкой.
5. Картинки: читается смысловой alt, декор молчит.
6. Динамика: после отправки формы озвучен результат (aria-live).
errors:
- «Ссылка», «кнопка» без названия.
- Alt «image.jpg».
- Сообщение об ошибке появляется молча.
check:
- Форму заполнишь, не глядя на экран.
- Структура заголовков в списке VoiceOver логична.

### lcp-самый-большой-элемент
name: LCP: скорость главного элемента
keys: LCP, largest contentful paint, скорость показа, главная картинка грузится долго, core web vitals, hero картинка, fetchpriority
desc: LCP — время появления самого крупного элемента первого экрана.
when: Когда страница визуально долго грузится.
steps:
1. Пороги: хорошо до 2.5 с, плохо дольше 4 с (на 75-м процентиле).
2. Найди элемент: DevTools → Performance → отметка LCP, или Lighthouse.
3. Если картинка: формат AVIF/WebP, <img fetchpriority="high">, без loading="lazy", размер по экрану.
4. Подгрузи заранее: <link rel="preload" as="image" href="hero.webp" imagesrcset="…">.
5. Сократи задержку сервера (TTFB до 0.8 с): CDN, кэш, сжатие brotli.
errors:
- lazy на главной картинке.
- Картинка появляется из JS после гидрации.
check:
- Lighthouse Mobile: LCP до 2.5 с.
- В поле CrUX (PageSpeed Insights) «хорошо» для 75% посещений.

### inp-отзывчивость-интерфейса
name: INP: отзывчивость
keys: INP, interaction to next paint, интерфейс тормозит, долгая задача, long task, клик не реагирует, core web vitals отклик
desc: INP — как быстро страница реагирует на клик или ввод.
when: Когда после нажатия интерфейс «подвисает».
steps:
1. Пороги: хорошо до 200 мс, плохо дольше 500 мс.
2. Запиши: DevTools → Performance → кликни по странице → ищи Long tasks (красные углы) дольше 50 мс.
3. Разбей тяжёлую работу: await scheduler.yield() или setTimeout(0) между кусками.
4. Выноси расчёты в Web Worker.
5. В React: startTransition для необязательных обновлений, мемоизация и виртуализация списков.
6. Сократи сторонние скрипты (чаты, пиксели): грузи после взаимодействия.
errors:
- Огромный обработчик клика в 300 мс.
- Много тяжёлых сторонних скриптов.
- Большой DOM (3000+ узлов).
check:
- Performance показывает нет задач длиннее 50 мс при клике.
- INP по CrUX до 200 мс.

### cls-скачки-вёрстки
name: CLS: скачки вёрстки
keys: CLS, cumulative layout shift, страница прыгает, смещение контента, скачет вёрстка, layout shift, резервирование места
desc: CLS измеряет, насколько элементы двигаются без команды пользователя.
when: Когда во время загрузки страница прыгает и нажимаешь не туда.
steps:
1. Пороги: хорошо до 0.1, плохо выше 0.25.
2. Найди виновников: DevTools → Performance → дорожка Layout Shifts, или Lighthouse.
3. У картинок и видео ставь width и height (или aspect-ratio).
4. Под рекламу, баннеры и iframe резервируй место: min-height.
5. Шрифты: font-display: swap + preload и size-adjust, чтобы замена не двигала текст.
errors:
- Баннер cookies сдвигает страницу сверху.
- Картинки без размеров.
- Скелетон другой высоты, чем реальный блок.
check:
- Lighthouse: CLS 0.1 или меньше.
- Визуально: при загрузке ничего не прыгает.

### ленивая-загрузка-lazy-loading
name: Ленивая загрузка
keys: lazy loading, loading lazy, React.lazy, динамический import, отложить загрузку, code splitting, Suspense, ленивая картинка
desc: Загружать тяжёлое только когда оно нужно.
when: Когда первая загрузка тяжёлая.
steps:
1. Картинки и iframe ниже первого экрана: loading="lazy" (с width и height).
2. Не ставь lazy на главную картинку: это испортит LCP.
3. Страницы и тяжёлые компоненты: const Chart = lazy(() => import('./Chart')); <Suspense fallback={<Skeleton/>}><Chart/></Suspense>.
4. Маршруты разбивай автоматически: в Vite import() создаёт отдельный чанк.
5. Тяжёлые библиотеки подгружай по клику: const { default: x } = await import('x').
errors:
- lazy на картинке первого экрана.
- Fallback другой высоты: прыжок.
- Слишком много мелких чанков.
check:
- Network: тяжёлый чанк не грузится, пока не откроешь страницу.
- Начальный JS уменьшился.

### шрифты-и-производительность
name: Шрифты и скорость
keys: font-display, preload шрифта, woff2, подмножество шрифта, вспышка шрифта, FOUT, шрифты тормозят, variable font
desc: Как подключить веб-шрифты, чтобы они не тормозили показ и не прыгали.
when: Когда текст появляется с задержкой или шрифт меняется на глазах.
steps:
1. Формат только woff2; каждый вес до 30–40 КБ.
2. @font-face { font-family: 'Inter'; src: url(/fonts/inter.woff2) format('woff2'); font-weight: 400 700; font-display: swap }.
3. Один вариативный файл вместо трёх обычных.
4. Подмножество: только cyrillic и latin (unicode-range).
5. <link rel="preload" href="/fonts/inter.woff2" as="font" type="font/woff2" crossorigin> — для 1–2 важных.
errors:
- Preload без crossorigin: файл грузится дважды.
- 6 начертаний вместо 2.
- Шрифт с чужого CDN: лишнее соединение.
check:
- Network: шрифты до 100 КБ суммарно.
- Нет заметного скачка текста при загрузке.

### размер-бандла-js
name: Размер JS-бандла
keys: бандл, bundle size, tree shaking, vite visualizer, тяжёлый js, уменьшить размер, bundle analyzer, зависимости
desc: Как найти, что раздувает сборку, и уменьшить.
when: Когда JS весит больше 200–300 КБ после сжатия.
steps:
1. Бюджет: начальный JS до 170 КБ в gzip для мобильных.
2. Построй карту: npx vite-bundle-visualizer (или rollup-plugin-visualizer).
3. Замени тяжёлые библиотеки лёгкими: moment → date-fns/dayjs, lodash → lodash-es или нативные методы.
4. Импортируй точечно: import { debounce } from 'lodash-es', а не весь пакет.
5. Разбей по маршрутам через динамические import().
6. Проверь npm ls на дубликаты версий и лишние зависимости (npx depcheck).
errors:
- Подключена вся иконочная библиотека ради 3 иконок.
- В бандле dev-код.
- Сборка без minify.
check:
- vite build показывает размеры чанков: главный уменьшился.
- Lighthouse: нет предупреждения «Reduce unused JavaScript».

### devtools-консоль-и-элементы
name: DevTools: Console и Elements
keys: devtools, инструменты разработчика, console, elements, inspect, отладка css, ошибка в консоли, f12
desc: Как быстро найти, где сломалась вёрстка или скрипт.
when: Когда страница выглядит не так или в консоли красное.
steps:
1. Открыть: F12 или Cmd+Option+I; Cmd+Shift+C — выбрать элемент на странице.
2. Elements → Styles: какое правило применено, какое зачёркнуто; можно править значения живьём.
3. Computed → Box model: размеры и отступы; в Layout — grid/flex-подсветка.
4. Console: читай красные ошибки снизу вверх, нажми на ссылку файла:строки.
5. Sources: поставь точку останова на строке, F10 — шаг, F11 — внутрь; ставь debugger в коде.
errors:
- Правишь стили в DevTools и не переносишь в файл.
- Читаешь последние предупреждения, а не первую ошибку.
check:
- Первая красная ошибка в консоли исчезла.
- Исправленное правило перенесено в код.

### devtools-network-и-performance
name: DevTools: Network и Performance
keys: network, вкладка сеть, performance, профилирование страницы, медленная загрузка, throttling, waterfall, запросы не уходят
desc: Как увидеть, что грузится долго и что тормозит страницу.
when: Когда страница медленная или запрос не ушёл.
steps:
1. Network → Disable cache + выбери Fast 4G и CPU 4× slowdown (в Performance): имитация телефона.
2. Фильтры: Img, JS, Fetch/XHR; сортируй по Size и Time.
3. Клик по запросу: Headers (метод, статус), Payload, Response.
4. Красные запросы: 4xx/5xx или CORS; в Console будет подробность.
5. Performance → Record → перезагрузка: смотри LCP, Long tasks, Layout Shifts.
errors:
- Измерять на мощном ноутбуке без троттлинга.
- Не отключён кэш: данные кажутся быстрее.
- Смотреть только Size, а не Time и приоритеты.
check:
- Известны три самых тяжёлых ресурса страницы.
- Запрос, который не уходил, виден со статусом.

### деплой-статического-сайта
name: Деплой статического сайта
keys: деплой, выложить сайт, cloudflare pages, netlify, github pages, dist, хостинг для сайта, домен, https
desc: Как выложить собранный фронтенд бесплатно с HTTPS и своим доменом.
when: Когда сайт собран и нужен адрес в интернете.
steps:
1. Собери: npm run build — готовые файлы в dist/.
2. Cloudflare Pages / Netlify / Vercel: подключи репозиторий GitHub, команда npm run build, папка dist, деплой при каждом push.
3. GitHub Pages: base: '/имя-репо/' в vite.config и публикация папки dist через Actions.
4. Для SPA добавь перенаправление всех путей на index.html (в Netlify файл public/_redirects: /* /index.html 200).
errors:
- Белая страница: неверный base или пути.
- 404 при обновлении страницы: нет SPA-fallback.
check:
- Открой боевой адрес на телефоне: загружается, обновление страницы работает.
- Lighthouse на боевом сайте: Performance от 90.

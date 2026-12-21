# область: фронтенд

### семантическая-разметка-html
name: Семантическая разметка HTML
keys: семантика, html теги, header main footer, section article nav, семантическая вёрстка, h1
desc: Страница на смысловых тегах, понятная поисковикам и скринридерам.
when: Верстаешь любую страницу.
steps:
1. Каркас: `<header>`, `<nav>`, `<main>`, `<footer>`; `<main>` один на странице.
2. Блоки с заголовком — `<section>`, самостоятельные материалы — `<article>`, боковое — `<aside>`.
3. Один `<h1>`, дальше `h2`, `h3` без пропусков уровней; размер задавай в CSS.
4. Списки — `<ul>/<ol>`, кнопки — `<button>`, ссылки — `<a href>`.
5. Картинки: `<img alt="...">`, подписи в `<figure><figcaption>`.
6. `<div>` и `<span>` только когда подходящего тега нет.
errors:
- `<div onclick>` вместо button: не работает с клавиатуры, замени на `<button>`.
- Заголовки h3 ради маленького шрифта: меняй CSS.
check:
- Отключи CSS: структура страницы всё ещё читается.

### формы-html-и-валидация
name: Формы HTML и валидация
keys: форма html, input, label, required, pattern, валидация формы, type email, constraint validation
desc: Форма с подписями и встроенной проверкой без JS.
when: Делаешь заявку, регистрацию, поиск.
steps:
1. Каждому полю `<label for="id">` и `id` на `<input>`.
2. Правильный `type`: `email`, `tel`, `number`, `url`, `date`; даёт нужную клавиатуру на телефоне.
3. Проверка: `required`, `minlength`, `maxlength`, `min`, `max`, `pattern="[0-9]{10}"`.
4. `autocomplete="email"`, `name="..."` для автозаполнения.
5. Стили ошибок: `input:user-invalid { border-color: red }`.
6. Кнопка `<button type="submit">`; на сервере проверь данные ещё раз.
errors:
- Только placeholder без label: пропадает при вводе, добавь label.
- Проверка только на клиенте: её можно обойти, дублируй на сервере.
check:
- Отправка пустой формы показывает понятное сообщение.

### доступность-a11y
name: Доступность (a11y)
keys: a11y, доступность, aria, alt, фокус, контраст, клавиатура, скринридер, wcag
desc: Сайт, которым можно пользоваться с клавиатуры и скринридером.
when: Перед сдачей любого сайта.
steps:
1. Используй нативные теги (`button`, `a`, `label`), ARIA только когда не обойтись.
2. `alt` у картинок: описание смысла; у декора `alt=""`.
3. Фокус виден: не убирай outline, делай `:focus-visible { outline: 2px solid }`.
4. Контраст текста от 4.5:1 (крупного от 3:1).
5. Пройди табом всю страницу: порядок логичный, нет ловушек.
6. Иконке-кнопке дай `aria-label="Закрыть"`; динамические сообщения — `role="status"`.
7. Добавь `lang="ru"` в `<html>`.
errors:
- `outline: none`: клавиатурный пользователь теряется.
- `aria-label` на div вместо кнопки: используй `<button>`.
check:
- Lighthouse Accessibility от 90, VoiceOver (Cmd+F5) читает страницу осмысленно.

### каскад-и-специфичность-css
name: Каскад и специфичность CSS
keys: каскад, специфичность, specificity, !important, css не применяется, селекторы, перебить стиль
desc: Понимание, какое правило выиграет и как не воевать с CSS.
when: Стиль «не применяется» или перебивается чужим.
steps:
1. Порядок силы: инлайн > `#id` > `.класс`/`[attr]`/`:hover` > `тег`.
2. При равенстве побеждает правило ниже в файле.
3. Открой DevTools → Styles: зачёркнутое проиграло, найди победителя.
4. Перебивай классом, а не `!important`; сделай селектор чуть конкретнее (`.card .title`).
5. Новые стили группируй: `@layer base, components, utilities;` — слой позже побеждает.
6. Делай плоские селекторы с одним классом (BEM: `.card__title`).
errors:
- `!important` везде: потом нечем перебить, переделай через слои.
- Стили на `#id`: слишком сильные, используй классы.
check:
- Вместо `!important` правило выигрывает по порядку или слою.

### box-model-и-box-sizing
name: Box model и box-sizing
keys: box model, box-sizing, border-box, padding, margin, ширина элемента, margin collapse
desc: Размеры блоков, которые считаются предсказуемо.
when: Блок вылезает за контейнер или размер «не тот».
steps:
1. Блок = content + padding + border + margin.
2. В начало CSS: `*, *::before, *::after { box-sizing: border-box; }` — width включает padding и border.
3. Внешние отступы — `margin`, внутренние — `padding`; между соседями лучше `gap`.
4. Вертикальные margin соседних блоков схлопываются (берётся больший); обойди через `flow-root` или `padding`.
5. Блоку `width: 100%` не добавляй margin по бокам.
6. Смотри размеры в DevTools: наведи на элемент, цветная схема отступов.
errors:
- width 100% + padding 20px = переполнение: нужен border-box.
- Margin родителя «протекает» с первого ребёнка: добавь `display: flow-root`.
check:
- Нет горизонтального скролла на 390 px.

### flexbox-приёмы-и-центрирование
name: Flexbox: приёмы и центрирование
keys: flexbox, flex, центрирование, justify-content, align-items, gap, flex-wrap, выровнять по центру
desc: Ряды и колонки с выравниванием и центрированием в 3 строки.
when: Нужен ряд элементов, меню, карточки, центр.
steps:
1. `display: flex;` включает ряд; `flex-direction: column` — колонка.
2. Центр: `display: flex; justify-content: center; align-items: center;` (или `display: grid; place-items: center`).
3. Расстояние: `gap: 16px`, не margin.
4. Перенос: `flex-wrap: wrap;` для карточек.
5. Растяжка: `flex: 1` делит место поровну; `margin-left: auto` прижимает элемент вправо.
6. Чтобы текст в flex не вылезал: `min-width: 0` на ребёнке.
errors:
- Элементы не сжимаются из-за длинного текста: добавь `min-width: 0`.
- `align-items` ничего не делает: нет высоты у контейнера.
check:
- При сужении окна ряд переносится, ничего не вылезает.

### grid-auto-fit-minmax
name: CSS Grid: auto-fit и minmax
keys: grid, css grid, auto-fit, minmax, сетка карточек, grid-template-columns, адаптивная сетка
desc: Сетка карточек, сама меняющая число колонок без медиа-запросов.
when: Галерея, каталог, блок преимуществ.
steps:
1. `display: grid; gap: 24px;`.
2. `grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));` — колонки по 240+ px, сколько влезет.
3. Фикс колонок: `repeat(3, 1fr)`; разные доли: `2fr 1fr`.
4. Элемент на 2 колонки: `grid-column: span 2`.
5. Области: `grid-template-areas: "head head" "side main"`.
6. Выравнивание: `place-items: start`.
errors:
- `auto-fill` оставляет пустые колонки: для растяжки нужен `auto-fit`.
- Карточки разной высоты: контент `display:flex; flex-direction:column`.
check:
- Меняя ширину окна, число колонок меняется плавно.

### позиционирование-z-index-sticky
name: Позиционирование, z-index, sticky
keys: position, absolute, relative, fixed, sticky, z-index, липкая шапка, наложение
desc: Элементы, поставленные поверх, приклеенные или закреплённые.
when: Нужен бейдж, всплывашка, липкая шапка.
steps:
1. `position: relative` на родителе, `absolute` внутри: позиция по `top/right/left/bottom` относительно родителя.
2. `fixed` — приклеен к окну (модалка, чат-кнопка).
3. Липкая шапка: `header { position: sticky; top: 0; z-index: 100; background: #fff }`.
4. z-index работает только у позиционированных элементов и внутри своего контекста наложения.
5. Заводи шкалу: 10 меню, 100 шапка, 1000 модалка.
6. `inset: 0` — сокращение для всех сторон.
errors:
- Sticky не липнет: у предка `overflow: hidden` или нет `top`.
- z-index 99999: проблема в контексте, смотри родителей с `transform`.
check:
- Элемент закреплён и не перекрыт соседями.

### единицы-rem-vw-clamp
name: Единицы CSS: rem, em, vw, dvh, clamp
keys: единицы, rem, em, vw, vh, dvh, clamp, min, max, px
desc: Выбор единиц, чтобы вёрстка масштабировалась.
when: Задаёшь размеры, отступы, шрифты.
steps:
1. Шрифты и отступы — `rem` (1 rem = 16 px по умолчанию).
2. `em` — относительно шрифта элемента, удобно для кнопок.
3. Ширина — `%`, `fr`, `ch` (для текста: `max-width: 65ch`); не фикс px для контейнеров.
4. Высота экрана — `100dvh` (учитывает панели Safari), не `100vh`.
5. Плавные значения: `clamp(1rem, 2vw + .5rem, 1.5rem)`; `min(100%, 600px)`.
6. px оставь для границ и теней.
errors:
- `100vh` на iPhone обрезает низ: используй `dvh`.
- Всё в vw: текст ломается на больших экранах, оборачивай в clamp.
check:
- Увеличь масштаб шрифта в браузере: вёрстка не рушится.

### css-переменные-и-тёмная-тема
name: CSS-переменные и тёмная тема
keys: css переменные, custom properties, var, тёмная тема, prefers-color-scheme, dark mode, theme
desc: Тема из набора переменных с автоматической тёмной версией.
when: Нужны единые цвета или тёмный режим.
steps:
1. `:root { --bg: #fff; --text: #111; --accent: #2563eb; --space: 16px; }`.
2. Используй: `body { background: var(--bg); color: var(--text); }`; запасное `var(--x, #000)`.
3. Тёмная: `@media (prefers-color-scheme: dark) { :root { --bg: #0b0b0c; --text: #eee; } }`.
4. Переключатель: `[data-theme="dark"] { ... }` + `localStorage`.
5. Добавь `color-scheme: light dark;` в `:root`: родные элементы тоже станут тёмными.
6. Фон тёмной не чистый чёрный, текст не чисто белый.
errors:
- Картинки с белым фоном на тёмной: делай прозрачные.
- Забыл контраст в тёмной теме: проверь 4.5:1.
check:
- Смена системной темы меняет сайт без перезагрузки.

### медиа-и-container-запросы
name: Медиа- и container-запросы
keys: media query, @media, container query, @container, брейкпоинты, breakpoints, адаптив
desc: Стили, меняющиеся по ширине экрана или контейнера.
when: Вёрстка должна перестраиваться.
steps:
1. Mobile first: базовые стили для телефона, расширяй `@media (min-width: 768px)`.
2. Брейкпоинты по контенту: примерно 640, 768, 1024, 1280.
3. Контейнер: `.card-wrap { container-type: inline-size; }`.
4. `@container (min-width: 400px) { .card { display: flex } }` — карточка реагирует на свой размер.
5. Другие признаки: `@media (hover: hover)`, `(prefers-reduced-motion: reduce)`, `(orientation: landscape)`.
6. Минимум брейкпоинтов, остальное решай flex/grid/clamp.
errors:
- Много `max-width` запросов: переходи на `min-width`.
- Забыт `<meta name="viewport" content="width=device-width, initial-scale=1">`.
check:
- Проверь 390, 768, 1440: нет скролла вбок.

### transition-и-keyframes
name: Transition и keyframes
keys: transition, animation, keyframes, css анимация, плавный переход, transform, easing
desc: Плавные переходы и повторяющиеся анимации на чистом CSS.
when: Нужны hover-эффекты, появление, лоадер.
steps:
1. Переход: `.btn { transition: transform .2s ease-out, background .2s; }` и `.btn:hover { transform: translateY(-2px); }`.
2. Анимируй `transform` и `opacity`; они не перестраивают макет.
3. Кадры: `@keyframes fade { from { opacity: 0; transform: translateY(8px) } to { opacity: 1 } }`.
4. Запуск: `animation: fade .3s ease-out both;`.
5. Для лоадера: `animation: spin 1s linear infinite`.
6. Уважай `@media (prefers-reduced-motion: reduce) { * { animation: none !important } }`.
errors:
- `transition: all`: тянет лишнее, перечисли свойства.
- Анимация `height: auto` не идёт: используй `grid-template-rows: 0fr → 1fr`.
check:
- Анимация идёт плавно, без дёрганий, 200–300 мс.

### адаптивные-картинки
name: Адаптивные картинки: srcset, picture, lazy
keys: srcset, sizes, picture, lazy loading, адаптивные изображения, webp, avif, object-fit
desc: Картинки нужного размера для каждого экрана.
when: Страница тяжёлая из-за изображений.
steps:
1. Готовь 400, 800, 1600 px в webp/avif.
2. `<img src="a-800.webp" srcset="a-400.webp 400w, a-800.webp 800w, a-1600.webp 1600w" sizes="(min-width:1024px) 600px, 100vw" alt="..." width="800" height="600">`.
3. Другие кадры: `<picture><source media="(max-width:600px)" srcset="m.webp"><img src="d.webp" alt=""></picture>`.
4. Ниже первого экрана: `loading="lazy" decoding="async"`; главному `fetchpriority="high"`.
5. Задавай `width` и `height`: нет скачка макета (CLS).
6. CSS: `img { max-width: 100%; height: auto; object-fit: cover; }`.
errors:
- Lazy на картинке первого экрана: LCP медленнее, убери lazy.
- Нет width/height: страница прыгает.
check:
- В Network ничего тяжелее 200 КБ без нужды.

### dom-и-события
name: DOM и события в JavaScript
keys: dom, querySelector, addEventListener, события, classList, js события, textContent
desc: Поиск элементов и реакция на клики и ввод.
when: Оживляешь страницу без фреймворка.
steps:
1. Найти: `const btn = document.querySelector('.btn')`; все: `querySelectorAll`.
2. Событие: `btn.addEventListener('click', e => { ... })`.
3. Классы: `el.classList.toggle('open')`; атрибуты `el.setAttribute('aria-expanded', 'true')`.
4. Текст: `el.textContent = '...'` (безопасно); HTML через `innerHTML` только из доверенного.
5. Форма: `e.preventDefault()` в `submit`.
6. Скрипт подключай `<script type="module" src="...">` или `defer`.
errors:
- `null` вместо элемента: скрипт выполнился до DOM, ставь `defer`.
- `innerHTML` с данными пользователя: XSS, используй `textContent`.
check:
- Консоль без ошибок, клик срабатывает один раз.

### делегирование-событий
name: Делегирование событий
keys: делегирование, event delegation, e.target, closest, один обработчик, динамические элементы
desc: Один обработчик на родителе вместо сотни на детях.
when: Список или таблица с добавляемыми элементами.
steps:
1. Вешай слушатель на родителя: `list.addEventListener('click', e => { ... })`.
2. Находи нужный элемент: `const item = e.target.closest('.item'); if (!item || !list.contains(item)) return;`.
3. Данные из атрибутов: `item.dataset.id`.
4. Действия по `data-action`: `if (e.target.matches('[data-action=del]'))`.
5. Работает и для новых элементов, добавленных потом.
6. События без всплытия (`focus`, `blur`) — используй `focusin`/`focusout`.
errors:
- Клик по вложенной иконке даёт не тот target: используй `closest`.
- `stopPropagation` ломает делегирование: избегай.
check:
- Новый элемент работает без повторной привязки.

### fetch-async-await-и-ошибки
name: fetch, async/await и обработка ошибок
keys: fetch, async await, promise, json, api запрос, try catch, ошибка запроса, abortcontroller
desc: Запрос к API с обработкой сетевых и HTTP-ошибок.
when: Страница получает данные с сервера.
steps:
1. `async function load() { try { const r = await fetch('/api/items'); if (!r.ok) throw new Error(r.status); const data = await r.json(); render(data); } catch (e) { showError(e); } }`.
2. POST: `fetch(url, { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(obj) })`.
3. Проверяй `r.ok`: fetch не бросает ошибку на 404/500.
4. Показывай состояния: загрузка, ошибка, пусто, данные.
5. Отмена: `const c = new AbortController(); fetch(url, {signal: c.signal}); c.abort()`.
6. Параллельно: `await Promise.all([a(), b()])`.
errors:
- Нет `try/catch`: падение без сообщения.
- Забыл `await r.json()`: получаешь Promise.
check:
- При выключенном интернете пользователь видит понятное сообщение.

### es-модули-в-js
name: ES-модули в JavaScript
keys: модули js, import export, es modules, type module, структура js, import
desc: Код, разложенный по файлам с import и export.
when: Скрипт перерос 200–300 строк.
steps:
1. В HTML: `<script type="module" src="/main.js"></script>`.
2. В файле: `export function sum(a, b) { return a + b }`; `export default App`.
3. Импорт: `import { sum } from './math.js'`; `import App from './App.js'` (расширение `.js` обязательно без сборщика).
4. Один файл — одна ответственность: `api.js`, `ui.js`, `state.js`.
5. Динамический: `const m = await import('./chart.js')` для тяжёлого кода.
6. Модули работают по http(s): локально используй `npx serve` или Vite.
errors:
- Открытие через `file://`: CORS блокирует, запусти сервер.
- Циклические импорты: вынеси общее в третий файл.
check:
- Консоль без ошибок импорта; каждый файл маленький и понятный.

### localstorage-и-sessionstorage
name: localStorage и sessionStorage
keys: localstorage, sessionstorage, хранение в браузере, сохранить настройки, json parse, cookie
desc: Сохранение настроек и данных в браузере между визитами.
when: Тема, корзина, черновик формы.
steps:
1. Запись: `localStorage.setItem('theme', 'dark')`; чтение `getItem('theme')`.
2. Объекты: `localStorage.setItem('cart', JSON.stringify(cart))`; `JSON.parse(localStorage.getItem('cart') || '[]')`.
3. `sessionStorage` живёт до закрытия вкладки.
4. Обёртка с `try/catch`: в приватном режиме бывает ошибка.
5. Лимит около 5 МБ, данные только строки.
6. Версионируй ключ: `cart_v2`.
errors:
- Хранить пароли и токены: небезопасно, XSS их достанет.
- `JSON.parse(null)` ломается: подставь запасное значение.
check:
- Данные остаются после перезагрузки страницы.

### debounce-и-throttle
name: Debounce и throttle
keys: debounce, throttle, поиск при вводе, scroll, resize, оптимизация событий
desc: Ограничение частоты вызова для поиска, скролла и ресайза.
when: Обработчик срабатывает слишком часто.
steps:
1. Debounce — ждать паузы: `function debounce(fn, ms=300){ let t; return (...a)=>{ clearTimeout(t); t=setTimeout(()=>fn(...a), ms) } }`.
2. Поиск: `input.addEventListener('input', debounce(search, 300))`.
3. Throttle — не чаще раза в N мс: `function throttle(fn, ms){ let last=0; return (...a)=>{ const n=Date.now(); if(n-last>=ms){ last=n; fn(...a) } } }`.
4. Для скролла лучше `IntersectionObserver`, для размеров `ResizeObserver`.
5. Подключай `{ passive: true }` для scroll и touch.
6. В React держи debounce через `useRef` или готовую `useDebounce`.
errors:
- Debounce создаётся заново при каждом рендере: используй `useMemo`.
- Задержка 1000 мс: поиск кажется медленным, бери 250–400.
check:
- В Network один запрос на слово, а не на букву.

### работа-с-формой-в-js
name: Работа с формой в JavaScript
keys: форма js, formdata, submit, отправка формы, preventDefault, fetch форма, валидация js
desc: Отправка формы без перезагрузки и показ результата.
when: Форма заявки отправляется на API.
steps:
1. `form.addEventListener('submit', async e => { e.preventDefault(); ... })`.
2. Данные: `const data = Object.fromEntries(new FormData(form))`.
3. Валидация: `if (!form.checkValidity()) return form.reportValidity();`.
4. Блокируй кнопку на время запроса: `btn.disabled = true`.
5. `fetch(url, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(data) })`.
6. Успех: сообщение и `form.reset()`; ошибка: текст, данные не стираем.
7. Защита от спама: скрытое поле-ловушка (honeypot).
errors:
- Двойная отправка: блокируй кнопку.
- Нет вывода ошибки: пользователь думает, что отправилось.
check:
- Заявка приходит один раз, форма показывает статус.

# область: вёрстка HTML и CSS — рецепты

### центр-блока-по-вертикали-и-горизонтали
name: Центрировать блок по вертикали и горизонтали
keys: центрировать div, по центру экрана, center div, align center, place-items center, вертикальное центрирование
desc: Блок стоит ровно по центру экрана или родителя.
when: Нужно поставить форму, надпись или карточку в центр.
steps:
1. Дай родителю высоту: `min-height: 100vh` (для экрана) или фиксированную.
2. Включи сетку: `display: grid; place-items: center;`.
3. Внутри положи один блок — он встанет по центру.
4. Вариант на flex: `display:flex; justify-content:center; align-items:center;`.
5. Для одного абсолютного блока: `position:absolute; inset:0; margin:auto;` + задай ему width и height.
errors:
- по вертикали не центрируется: у родителя нет высоты, добавь min-height
- на телефоне обрезается снизу: вместо 100vh используй `100dvh`
check:
- меняй размер окна: блок остаётся по центру

### липкая-шапка-sticky-с-размытием
name: Липкая шапка сайта с размытым фоном
keys: sticky header, шапка прилипает, фиксированная шапка, fixed navbar, прозрачная шапка blur
desc: Шапка остаётся сверху при прокрутке, под ней виден размытый контент.
when: Нужна меню-панель, которая всегда на виду.
steps:
1. Разметка: `<header class="top">…</header>` первым в `<body>`.
2. CSS: `.top{position:sticky; top:0; z-index:50;}`.
3. Фон: `background:rgb(255 255 255 / .75); backdrop-filter:blur(12px);`.
4. Линия снизу: `border-bottom:1px solid rgb(0 0 0 / .08);`.
5. Для якорей: `html{scroll-padding-top:72px}` (высота шапки), чтобы заголовки не прятались под ней.
errors:
- не прилипает: у родителя стоит `overflow:hidden`, убери его
- на Safari нет размытия: добавь `-webkit-backdrop-filter`
check:
- прокрути страницу: шапка на месте, контент под ней размыт

### бургер-меню-на-checkbox-без-js
name: Бургер-меню без JavaScript на checkbox
keys: бургер меню, мобильное меню, hamburger, меню без js, checkbox hack, раскрывающееся меню
desc: Меню открывается по нажатию на значок, скриптов нет.
when: Нужно простое мобильное меню на статичном сайте.
steps:
1. HTML: `<input type="checkbox" id="m" hidden><label for="m" class="burger">☰</label><nav class="menu">…ссылки…</nav>`.
2. CSS: `.menu{display:none}`.
3. Открытие: `#m:checked ~ .menu{display:flex; flex-direction:column}`.
4. На компьютере покажи меню всегда: `@media (min-width:768px){.burger{display:none} .menu{display:flex}}`.
5. Для клавиатуры: убери `hidden`, спрячь поле через `position:absolute; opacity:0`.
errors:
- не открывается: input должен стоять раньше nav в одном родителе
- с клавиатуры не нажать: см. шаг 5 и добавь `#m:focus-visible + label{outline:2px solid}`
check:
- на ширине 375 px нажми ☰: меню открылось и закрылось

### бургер-меню-на-js-с-aria
name: Бургер-меню на JS с aria-expanded
keys: бургер на js, toggle menu, открыть меню кнопкой, aria-expanded, мобильная навигация
desc: Кнопка открывает и закрывает меню, закрытие по Escape и по ссылке.
when: Нужно доступное меню с анимацией.
steps:
1. HTML: `<button id="b" aria-expanded="false" aria-controls="n">Меню</button><nav id="n">…</nav>`.
2. CSS: `nav{max-height:0; overflow:hidden; transition:max-height .3s} nav.open{max-height:400px}`.
3. JS: `b.onclick=()=>{const o=n.classList.toggle('open'); b.setAttribute('aria-expanded',o)}`.
4. Закрытие: `addEventListener('keydown',e=>e.key==='Escape'&&n.classList.remove('open'))`.
5. Закрывай меню и при клике на ссылку внутри nav.
errors:
- меню не закрывается после якоря: добавь шаг 5
- Escape не работает: слушай keydown на document
check:
- Tab доходит до кнопки, Enter открывает меню


### адаптивная-картинка-srcset-sizes
name: Адаптивная картинка через srcset и sizes
keys: srcset, sizes, адаптивное изображение, picture, retina картинка, разные размеры картинки
desc: Телефон грузит маленький файл, компьютер — большой.
when: Тяжёлые фото тормозят сайт на мобильном.
steps:
1. Сделай 3 версии: 480, 960, 1600 px шириной (например в Squoosh, бесплатно).
2. HTML: `<img src="a-960.jpg" srcset="a-480.jpg 480w, a-960.jpg 960w, a-1600.jpg 1600w" sizes="(min-width:900px) 50vw, 100vw" width="960" height="640" alt="описание">`.
3. Ниже первого экрана добавь `loading="lazy"`.
4. Формат лучше: `<picture><source type="image/webp" srcset="…">` перед img.
5. CSS: `img{max-width:100%; height:auto}`.
errors:
- грузится всегда большая: sizes не задан или неверный
- страница прыгает при загрузке: не указаны width и height
check:
- DevTools, Network: на узком окне скачался файл 480w

### видео-фон-на-первом-экране
name: Видео-фон на первом экране сайта
keys: видео фон, background video, hero video, видео на заднем плане, autoplay muted loop
desc: Тихое зацикленное видео за заголовком.
when: Нужен яркий первый экран для визитки или лендинга.
steps:
1. Сожми ролик: 5–10 секунд, 720p, до 2–3 МБ, mp4 H.264 (`ffmpeg -i in.mov -an -vf scale=1280:-2 -crf 28 bg.mp4`).
2. HTML: `<video autoplay muted loop playsinline poster="bg.jpg"><source src="bg.mp4" type="video/mp4"></video>`.
3. CSS: `.hero{position:relative;height:100svh} video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}`.
4. Текст: `.hero h1{position:relative;color:#fff}` + затемнение `.hero::after{content:"";position:absolute;inset:0;background:rgb(0 0 0/.4)}`.
errors:
- на iPhone не играет: нужны `muted` и `playsinline` вместе
- сайт тяжёлый: на мобильном покажи только poster через media-запрос
check:
- видео играет без звука, текст читается

### кнопка-с-hover-и-focus-visible
name: Кнопка с hover, active и focus-visible
keys: стили кнопки, hover кнопка, focus кольцо, button css, состояния кнопки, нажатие кнопки
desc: Кнопка реагирует на наведение, нажатие и клавиатуру.
when: Нужна красивая и доступная кнопка.
steps:
1. Основа: `.btn{padding:12px 20px; border:0; border-radius:10px; background:#2563eb; color:#fff; font:600 16px system-ui; cursor:pointer; transition:transform .15s, background .15s}`.
2. Наведение: `.btn:hover{background:#1d4ed8}`.
3. Нажатие: `.btn:active{transform:scale(.97)}`.
4. Клавиатура: `.btn:focus-visible{outline:3px solid #93c5fd; outline-offset:2px}`.
5. Выключена: `.btn:disabled{opacity:.5; cursor:not-allowed}`.
errors:
- рамка при клике мышью мешает: используй focus-visible, а не focus
- ссылка-кнопка подчёркнута: добавь `text-decoration:none; display:inline-block`
check:
- Tab на кнопке показывает кольцо, мышью кольца нет

### плавный-скролл-к-якорю
name: Плавный скролл к якорю
keys: якорная ссылка, smooth scroll, плавная прокрутка, scroll-behavior, переход к разделу
desc: Клик по пункту меню плавно прокручивает к нужному разделу.
when: Одностраничный сайт с меню по разделам.
steps:
1. Ссылка: `<a href="#price">Цены</a>`.
2. Раздел: `<section id="price">`.
3. CSS: `html{scroll-behavior:smooth; scroll-padding-top:72px}`.
4. Уважай настройки: `@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}`.
5. Из JS: `document.querySelector('#price').scrollIntoView({behavior:'smooth'})`.
errors:
- заголовок прячется под шапкой: нужен scroll-padding-top
- не плавно: scroll-behavior задан не на html
check:
- клик по ссылке: страница едет, заголовок виден целиком

### кнопка-наверх
name: Кнопка «наверх»
keys: scroll to top, вернуться наверх, кнопка вверх, back to top, наверх страницы
desc: Круглая кнопка появляется после прокрутки и возвращает вверх.
when: Длинная страница с большим количеством текста.
steps:
1. HTML: `<button id="up" aria-label="Наверх">↑</button>`.
2. CSS: `#up{position:fixed; right:20px; bottom:20px; width:44px; height:44px; border-radius:50%; opacity:0; pointer-events:none; transition:.2s} #up.show{opacity:1; pointer-events:auto}`.
3. JS: `addEventListener('scroll',()=>up.classList.toggle('show',scrollY>600))`.
4. Клик: `up.onclick=()=>scrollTo({top:0,behavior:'smooth'})`.
errors:
- кнопка видна всегда: проверь порог 600 и класс show
- перекрывает чат-виджет: подними bottom
check:
- наверху кнопки нет, после прокрутки есть, клик возвращает вверх

### модалка-на-теге-dialog
name: Модальное окно на теге dialog
keys: модалка, modal, popup, всплывающее окно, dialog showModal, диалоговое окно
desc: Окно по центру с затемнением, закрывается Esc.
when: Нужна форма или картинка во всплывающем окне без библиотек.
steps:
1. HTML: `<dialog id="d"><form method="dialog"><p>Текст</p><button>Закрыть</button></form></dialog>`.
2. Открыть: `document.getElementById('d').showModal()` по клику на кнопку.
3. Закрыть: кнопка в `form method="dialog"` или клавиша Esc.
4. Фон: `dialog::backdrop{background:rgb(0 0 0/.5); backdrop-filter:blur(4px)}`.
5. Клик по фону: `d.addEventListener('click',e=>{if(e.target===d)d.close()})`.
errors:
- окно без затемнения: открыл через `show()`, нужен `showModal()`
- страница под окном скроллится: добавь `body:has(dialog[open]){overflow:hidden}`
check:
- Esc закрывает, фокус возвращается на кнопку открытия

### аккордеон-на-details-summary
name: Аккордеон на details и summary
keys: аккордеон, faq раскрывающийся, details summary, спойлер, раскрывающийся блок
desc: Вопросы раскрываются по клику, без JavaScript.
when: Блок FAQ или «подробнее».
steps:
1. HTML: `<details><summary>Сколько стоит?</summary><p>Ответ</p></details>`, повтори для каждого вопроса.
2. Стрелка: `summary{cursor:pointer; list-style:none} summary::after{content:"+"; float:right} details[open] summary::after{content:"−"}`.
3. Только один открыт: добавь всем одинаковый `name="faq"` (`<details name="faq">`).
4. Открыт сразу: атрибут `open`.
errors:
- маркер-треугольник мешает: `summary::-webkit-details-marker{display:none}`
- name не закрывает соседей: старый браузер, нужен свежий Chrome/Safari
check:
- клик раскрывает, Enter и Space на summary тоже

### табы-на-css-и-js
name: Табы с переключением панелей
keys: табы, tabs, вкладки на сайте, переключатель вкладок, tab panel
desc: Нажимаешь на вкладку — показывается своя панель.
when: Нужны вкладки тарифов, характеристик, кода.
steps:
1. HTML: `<div role="tablist"><button role="tab" data-t="a" aria-selected="true">А</button><button role="tab" data-t="b">Б</button></div>` + `<div id="a" role="tabpanel">…</div><div id="b" role="tabpanel" hidden>…</div>`.
2. JS: на клик у всех табов `aria-selected=false`, у нажатого `true`.
3. Панели: `p.hidden = p.id !== btn.dataset.t`.
4. CSS: `[aria-selected=true]{border-bottom:2px solid #2563eb}`.
5. Стрелки влево/вправо переключают вкладки.
errors:
- все панели видны: у `hidden` не должно быть `display:block` в CSS
- скринридер путает: нужны role и aria-selected
check:
- клик меняет панель, стрелки работают

### карусель-на-scroll-snap
name: Слайдер-карусель на scroll-snap без JS
keys: карусель, слайдер, scroll snap, галерея свайп, horizontal scroll slider, карусель без библиотек
desc: Лента слайдов листается свайпом и колёсиком, с «прилипанием».
when: Галерея, отзывы, карточки в одну строку.
steps:
1. HTML: `<div class="slider"><div class="slide">…</div>…</div>`.
2. CSS: `.slider{display:flex; gap:16px; overflow-x:auto; scroll-snap-type:x mandatory; scrollbar-width:none}`.
3. Слайд: `.slide{flex:0 0 85%; scroll-snap-align:center}`.
4. Кнопки: `slider.scrollBy({left:slider.clientWidth*.85, behavior:'smooth'})`.
5. Для мыши добавь стрелки, на телефоне хватит свайпа.
errors:
- слайды сжимаются: нужно `flex:0 0 85%`, а не `flex:1`
- не прилипает: snap-type на контейнере, align на слайде
check:
- свайп останавливается ровно на слайде

### тёмная-тема-по-prefers-color-scheme
name: Тёмная тема по настройке системы
keys: тёмная тема, dark mode, prefers-color-scheme, авто тёмная тема, color-scheme
desc: Сайт сам темнеет, если на устройстве включена тёмная тема.
when: Нужен dark mode без кнопки.
steps:
1. Переменные: `:root{--bg:#fff; --text:#111; --card:#f4f4f5}`.
2. Тёмные: `@media (prefers-color-scheme:dark){:root{--bg:#0b0b0c; --text:#eee; --card:#1c1c1f}}`.
3. Применяй: `body{background:var(--bg); color:var(--text)}`.
4. Родные элементы: `:root{color-scheme:light dark}` (поля, скроллбары).
5. Для картинок: `img{filter:brightness(.9)}` в тёмной.
errors:
- белая вспышка при загрузке: добавь `<meta name="color-scheme" content="light dark">`
- серый текст не читается: проверь контраст не ниже 4.5
check:
- в macOS System Settings, Appearance: Dark сайт темнеет

### переключатель-темы-светлая-тёмная
name: Переключатель светлой и тёмной темы
keys: theme toggle, кнопка тёмная тема, переключить тему, data-theme, запомнить тему
desc: Кнопка меняет тему и запоминает выбор.
when: Нужен ручной выбор темы.
steps:
1. CSS: `:root{--bg:#fff;--text:#111} [data-theme=dark]{--bg:#0b0b0c;--text:#eee}`.
2. Кнопка: `<button id="t">Тема</button>`.
3. JS: `t.onclick=()=>{const n=document.documentElement.dataset.theme==='dark'?'light':'dark'; document.documentElement.dataset.theme=n; localStorage.theme=n}`.
4. Старт в `<head>` до CSS: `document.documentElement.dataset.theme=localStorage.theme||(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light')`.
errors:
- мигание при загрузке: скрипт шага 4 должен быть в head, не внизу
- выбор не помнится: проверь localStorage
check:
- перезагрузи страницу: тема осталась

### обрезка-текста-многоточием-в-одну-строку
name: Обрезать текст многоточием в одну строку
keys: text-overflow ellipsis, многоточие, обрезать текст, одна строка троеточие, длинный заголовок
desc: Длинный текст заканчивается «…» вместо переноса.
when: Заголовки карточек, имена файлов, подписи.
steps:
1. Класс: `.t{white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}`.
2. Блок должен иметь ширину: `max-width:100%` или `width:240px`.
3. Внутри flex: родителю элемента добавь `min-width:0`.
4. Полный текст в подсказку: `title="весь текст"`.
errors:
- многоточия нет: у блока нет ограничения по ширине
- во flex распирает: нужно `min-width:0` у flex-ребёнка
check:
- сузь окно: текст обрезается с «…»

### обрезка-текста-многоточием-в-три-строки
name: Обрезать текст многоточием в 3 строки
keys: line-clamp, обрезка в 3 строки, многострочное многоточие, превью текста, описание в карточке
desc: Описание в карточке занимает максимум три строки.
when: Одинаковые карточки с разной длиной текста.
steps:
1. CSS: `.d{display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:3; overflow:hidden;}`.
2. Новое свойство тоже добавь: `line-clamp:3;`.
3. Чтобы блок не прыгал по высоте: `min-height:calc(1.5em*3); line-height:1.5`.
4. Кнопка «ещё»: по клику убирай класс и показывай весь текст.
errors:
- не режется: нужен `display:-webkit-box` и overflow:hidden вместе
- обрезка по одному слову: добавь `hyphens:auto` и `lang="ru"` у html
check:
- у длинного текста ровно 3 строки с «…»

### кастомный-чекбокс-на-css
name: Красивый кастомный чекбокс на CSS
keys: чекбокс, custom checkbox, переключатель toggle, accent-color, стилизация checkbox
desc: Чекбокс в цвет бренда, доступный с клавиатуры.
when: Стандартный квадрат не подходит дизайну.
steps:
1. Самый простой путь: `input[type=checkbox]{accent-color:#2563eb; width:20px; height:20px}`.
2. Для полной кастомизации: `input{appearance:none; width:22px; height:22px; border:2px solid #999; border-radius:6px; display:grid; place-content:center}`.
3. Галочка: `input::before{content:""; width:10px; height:10px; transform:scale(0); background:#2563eb; clip-path:polygon(14% 44%,0 65%,50% 100%,100% 16%,80% 0,43% 62%)}`.
4. Включено: `input:checked::before{transform:scale(1)}`.
5. Рядом всегда `<label>` и `:focus-visible`.
errors:
- кликается только квадрат: оберни input и текст в label
- пропал фокус: добавь outline для focus-visible
check:
- клик и пробел переключают, фокус виден

### форма-с-валидацией-html5
name: Форма с валидацией HTML5 без JS
keys: валидация формы, required, pattern, input type email, проверка формы, html5 form validation
desc: Браузер сам проверяет поля и показывает подсказки.
when: Форма заявки на визитке.
steps:
1. Поля: `<input type="email" name="email" required autocomplete="email">`.
2. Телефон: `<input type="tel" required pattern="\+?[0-9 ()-]{9,}" title="Только цифры">`.
3. Текст: `required minlength="2" maxlength="60"`.
4. Стиль ошибок: `input:user-invalid{border-color:#dc2626}` и `input:user-valid{border-color:#16a34a}`.
5. Каждому полю `<label for>`. Отправка: `<form action="https://formspree.io/f/ID" method="post">` (есть бесплатный план).
errors:
- красное поле до ввода: используй `:user-invalid`, не `:invalid`
- форма уходит пустой: проверь атрибут required и novalidate
check:
- пустая отправка блокируется с подсказкой

### таблица-со-скроллом-на-мобильном
name: Таблица со скроллом на мобильном
keys: адаптивная таблица, table overflow, горизонтальный скролл таблицы, широкая таблица на телефоне
desc: Широкая таблица прокручивается вбок, страница не ломается.
when: Таблица тарифов или характеристик не влезает.
steps:
1. Оберни: `<div class="tw"><table>…</table></div>`.
2. CSS: `.tw{overflow-x:auto; -webkit-overflow-scrolling:touch}`.
3. Таблица: `table{border-collapse:collapse; min-width:600px; width:100%}`.
4. Ячейки: `th,td{padding:10px 12px; border-bottom:1px solid #e5e5e5; text-align:left}`.
5. Первая колонка липкая: `td:first-child,th:first-child{position:sticky; left:0; background:#fff}`.
errors:
- страница едет вбок целиком: нет обёртки с overflow-x
- липкая колонка прозрачная: добавь background
check:
- на 375 px таблица листается внутри блока

### подвал-прижат-к-низу
name: Подвал прижат к низу страницы
keys: sticky footer, футер внизу, подвал к низу экрана, footer bottom, мало контента
desc: Подвал внизу экрана, даже если контента мало.
when: Короткая страница, подвал «висит» посреди экрана.
steps:
1. Структура: `<body><header>…</header><main>…</main><footer>…</footer></body>`.
2. CSS: `body{min-height:100dvh; display:grid; grid-template-rows:auto 1fr auto; margin:0}`.
3. Вариант на flex: `body{min-height:100dvh;display:flex;flex-direction:column} main{flex:1}`.
4. Подвалу добавь `padding` и верхнюю линию.
errors:
- подвал уехал за экран при малом контенте: нужен `min-height`, а не `height`
- лишний скролл: уберите margin у body
check:
- на пустой странице подвал у нижнего края окна

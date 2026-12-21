# область: вёрстка HTML и CSS — рецепты

### фон-градиент-с-шумом
name: Фон-градиент с зернистым шумом
keys: градиент с шумом, noise gradient, зернистый фон, grain texture, красивый фон сайта
desc: Мягкий градиент с плёнчатым зерном, без тяжёлых картинок.
when: Нужен современный фон для первого экрана.
steps:
1. Градиент: `body{background:radial-gradient(circle at 20% 20%,#6366f1,transparent 50%),radial-gradient(circle at 80% 60%,#ec4899,transparent 50%),#0b0b14}`.
2. Шум: слой `body::after{content:""; position:fixed; inset:0; pointer-events:none; opacity:.15; background:url("data:image/svg+xml,…")}`.
3. SVG шума: `<svg xmlns='http://www.w3.org/2000/svg' width='200' height='200'><filter id='n'><feTurbulence baseFrequency='.8'/></filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>` (`#` пиши как `%23`).
errors:
- шум перекрывает клики: нужен pointer-events:none
- полосы на градиенте: добавь шум, он их скрывает
check:
- вблизи видно зерно, клики проходят

### стеклянная-карточка-backdrop-filter
name: Стеклянная карточка (glassmorphism)
keys: стекло, glass card, backdrop-filter, матовое стекло, размытый фон карточки, glassmorphism
desc: Полупрозрачная карточка размывает фон позади себя.
when: Карточка поверх картинки или градиента.
steps:
1. За карточкой должен быть цветной фон или картинка.
2. CSS: `.glass{background:rgb(255 255 255/.12); backdrop-filter:blur(16px) saturate(140%); -webkit-backdrop-filter:blur(16px) saturate(140%);}`.
3. Рамка: `border:1px solid rgb(255 255 255/.25); border-radius:20px`.
4. Тень: `box-shadow:0 8px 32px rgb(0 0 0/.25)`.
5. Текст белый, проверь контраст.
errors:
- блюра нет: фон за блоком однотонный или родитель с overflow/opacity ломает эффект
- Safari без эффекта: нужен префикс -webkit-
check:
- движущийся фон за карточкой размыт

### скелетон-загрузка-на-css
name: Скелетон-загрузка на чистом CSS
keys: skeleton, скелетон, заглушка загрузки, shimmer, плейсхолдер контента
desc: Серые мерцающие блоки вместо контента, пока он грузится.
when: Данные подгружаются, а страница пустая.
steps:
1. Блоки: `<div class="sk" style="height:20px;width:60%"></div>` по форме будущего текста.
2. CSS: `.sk{border-radius:6px; background:linear-gradient(90deg,#eee 25%,#f7f7f7 50%,#eee 75%); background-size:200% 100%; animation:sh 1.2s infinite linear}`.
3. Анимация: `@keyframes sh{to{background-position:-200% 0}}`.
4. Когда данные пришли — замени скелетоны контентом в JS.
5. Уважай: `@media (prefers-reduced-motion:reduce){.sk{animation:none}}`.
errors:
- контент прыгает при замене: задай блокам ту же высоту
- в тёмной теме слепит: возьми цвета #222 и #2c2c2c
check:
- мерцание идёт слева направо

### анимация-появления-при-скролле
name: Появление блоков при скролле (IntersectionObserver)
keys: reveal on scroll, анимация при прокрутке, IntersectionObserver, fade in, появление секций
desc: Блоки плавно выезжают, когда попадают в экран.
when: Лендинг, на котором хочется живости.
steps:
1. Класс: `.rv{opacity:0; transform:translateY(24px); transition:.6s}` и `.rv.in{opacity:1; transform:none}`.
2. Повесь `class="rv"` на нужные блоки.
3. JS: `const o=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');o.unobserve(e.target)}}),{threshold:.15}); document.querySelectorAll('.rv').forEach(el=>o.observe(el))`.
4. Для reduced-motion: `@media (prefers-reduced-motion:reduce){.rv{opacity:1;transform:none}}`.
errors:
- блоки невидимы без JS: добавляй `.rv` через скрипт
- повторяется при скролле: нужен unobserve
check:
- прокрути: блоки появляются по одному

### счётчик-цифр-с-анимацией
name: Анимированный счётчик цифр
keys: счётчик чисел, count up, цифры растут, animated counter, статистика на сайте
desc: Число плавно набирается от 0 до цели, когда блок виден.
when: Блок «500 клиентов, 7 лет опыта».
steps:
1. HTML: `<span class="n" data-to="500">0</span>`.
2. JS функция: `function up(el){const to=+el.dataset.to,t0=performance.now(),d=1500; (function f(t){const p=Math.min((t-t0)/d,1); el.textContent=Math.round(to*p); if(p<1)requestAnimationFrame(f)})(t0)}`.
3. Запуск через IntersectionObserver при появлении (как в рецепте появления при скролле).
4. Красивые разряды: `toLocaleString('ru')`.
5. Цифры одной ширины: `font-variant-numeric:tabular-nums`.
errors:
- стартует до показа: запускай из observer
- цифры дрожат: нужен tabular-nums
check:
- счёт идёт 1,5 секунды и останавливается на цели

### прогресс-чтения-статьи
name: Полоса прогресса чтения статьи
keys: reading progress, прогресс бар скролла, полоса чтения, scroll progress bar, индикатор прокрутки
desc: Тонкая линия сверху растёт по мере чтения.
when: Длинная статья или блог.
steps:
1. HTML: `<div id="bar"></div>` первым в body.
2. CSS: `#bar{position:fixed; top:0; left:0; height:3px; width:100%; background:#2563eb; transform-origin:0 50%; transform:scaleX(0); z-index:99}`.
3. JS: `addEventListener('scroll',()=>{const h=document.documentElement; bar.style.transform=`scaleX(${h.scrollTop/(h.scrollHeight-h.clientHeight)})`},{passive:true})`.
4. Без JS в Chrome: `animation:g linear; animation-timeline:scroll()` и `@keyframes g{to{transform:scaleX(1)}}`.
errors:
- линия не доходит до конца: считай от scrollHeight минус clientHeight
- лагает: используй transform и passive
check:
- внизу страницы линия на всю ширину

### тост-уведомление
name: Тост-уведомление «Скопировано»
keys: toast, всплывающее уведомление, snackbar, уведомление внизу, сообщение исчезает
desc: Маленькое сообщение появляется и само исчезает.
when: После копирования, отправки формы, сохранения.
steps:
1. HTML: `<div id="toast" role="status" aria-live="polite"></div>`.
2. CSS: `#toast{position:fixed; left:50%; bottom:24px; transform:translate(-50%,20px); background:#111; color:#fff; padding:12px 18px; border-radius:12px; opacity:0; transition:.3s; pointer-events:none} #toast.on{opacity:1; transform:translate(-50%,0)}`.
3. JS: `t.textContent='Готово'; t.classList.add('on'); setTimeout(()=>t.classList.remove('on'),2500)`, где `t` — элемент #toast.
4. Копирование: `navigator.clipboard.writeText(text)`.
errors:
- сообщение не озвучивается: нужен role=status
- таймер от старого показа гасит новый: храни id и делай clearTimeout
check:
- нажал — появилось и исчезло через 2,5 секунды

### иконки-svg-через-currentcolor
name: Иконки SVG, красятся цветом текста
keys: svg иконка, currentColor, inline svg, иконка в цвет текста, иконки на сайте
desc: Иконки меняют цвет вместе с текстом и при hover.
when: Нужны иконки в кнопках и меню без шрифтов-иконок.
steps:
1. Скачай иконки (бесплатно: Lucide, Heroicons, Phosphor), открой .svg.
2. Вставь inline: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">…</svg>`.
3. В файле замени фиксированные цвета fill/stroke на `currentColor`.
4. Цвет: `.btn{color:#2563eb} .btn:hover{color:#1d4ed8}` — иконка следует.
5. Если иконка без текста: на кнопку `aria-label="Поиск"`.
errors:
- иконка чёрная: в path остался `fill="#000"`
- не масштабируется: нет viewBox
check:
- hover меняет цвет и текста и иконки


### фавикон-и-иконки-для-телефона
name: Фавикон и иконки для телефона
keys: favicon, фавикон, apple-touch-icon, иконка сайта, manifest иконки, иконка вкладки
desc: У сайта своя иконка во вкладке и на экране телефона.
when: Перед публикацией сайта.
steps:
1. Нарисуй квадрат 512x512 px PNG (Figma, Canva).
2. Сделай размеры: 32, 180 (apple-touch), 192 и 512. Быстро: realfavicongenerator.net (бесплатно).
3. В head: `<link rel="icon" href="/favicon.ico" sizes="32x32"><link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png">`.
4. Для Android: `<link rel="manifest" href="/site.webmanifest">` с иконками 192 и 512.
5. Файлы положи в корень сайта.
errors:
- старая иконка в браузере: кэш, открой в приватном окне
- у apple-touch прозрачные углы чёрные: сделай фон сплошным
check:
- `/favicon.ico` открывается по адресу сайта

### мета-теги-open-graph-для-telegram
name: Open Graph для красивой ссылки в Telegram
keys: open graph, og:image, превью ссылки, Telegram превью, мета теги для соцсетей, link preview
desc: Ссылка на сайт в чате показывает картинку, заголовок и описание.
when: Делишься сайтом в Telegram, WhatsApp, соцсетях.
steps:
1. В head: `<meta property="og:title" content="Название">`.
2. `<meta property="og:description" content="Коротко, до 150 знаков">`.
3. `<meta property="og:image" content="https://site.uz/og.jpg">` — полный адрес, 1200x630 px, до 1 МБ.
4. `<meta property="og:url" content="https://site.uz/">` и `<meta property="og:type" content="website">`.
5. Для X: `<meta name="twitter:card" content="summary_large_image">`.
errors:
- старая картинка в Telegram: пришли ссылку боту @WebpageBot, он сбросит кэш
- картинки нет: путь относительный, нужен https://
check:
- отправь ссылку себе в Избранное: видно карточку

### печать-страницы-media-print
name: Версия страницы для печати
keys: print css, печать страницы, @media print, сохранить в pdf, стили для печати
desc: При печати или сохранении в PDF остаётся только нужный текст.
when: Резюме, чек, договор, статья должны красиво печататься.
steps:
1. CSS: `@media print{ header,nav,footer,.no-print,video{display:none !important} }`.
2. Фон и цвета: `body{background:#fff; color:#000; font-size:12pt}`.
3. Ссылки видны: `a[href^="http"]::after{content:" (" attr(href) ")"; font-size:10pt}`.
4. Без разрывов: `h2,img,tr{break-inside:avoid; break-after:avoid}`.
5. Поля: `@page{size:A4; margin:15mm}`.
6. Проверка: Cmd+P, и в Chrome DevTools, Rendering, Emulate CSS media: print.
errors:
- пропал фон кнопок: браузер не печатает фоны, включи «Background graphics»
- картинка обрезана: `img{max-width:100%}`
check:
- предпросмотр Cmd+P без меню и подвала

### сайт-визитка-за-час-на-одной-странице
name: Сайт-визитка за час на одной странице
keys: сайт визитка, одностраничный сайт, лендинг за час, личный сайт, one page site, портфолио быстро
desc: Готовый index.html с блоками «обо мне, работы, контакты».
when: Нужно быстро показать себя клиентам.
steps:
1. Создай папку `site/` и файл `index.html` с `<meta name="viewport" content="width=device-width,initial-scale=1">`.
2. Блоки: hero (имя + одна фраза + кнопка), «Что делаю» (3 карточки), «Работы» (6 картинок в сетке), «Контакты» (Telegram, почта).
3. Один `style.css`: system-ui, max-width 1000px по центру, `padding:clamp(16px,4vw,48px)`.
4. Меню якорями `#works`, `scroll-behavior:smooth`.
5. Добавь og-теги и фавикон, проверь на телефоне и опубликуй (GitHub Pages).
errors:
- на телефоне мелко: забыт viewport
- тяжёлые картинки: сожми до 200 КБ, формат webp
check:
- открывается с телефона и читается без зума

### публикация-на-github-pages
name: Опубликовать сайт на GitHub Pages
keys: github pages, выложить сайт, бесплатный хостинг, опубликовать html, домен github.io
desc: Сайт доступен по ссылке username.github.io бесплатно.
when: Статичный сайт готов, нужен адрес в интернете.
steps:
1. Аккаунт github.com, New repository, имя `mysite`, Public.
2. Загрузи файлы: Add file, Upload files, перетащи index.html, style.css, картинки, Commit.
3. Settings, Pages, Source: Deploy from a branch, Branch: main, папка `/ (root)`, Save.
4. Через 1–2 минуты сайт на `https://username.github.io/mysite/`.
5. Свой домен: Pages, Custom domain, и CNAME-запись у регистратора.
errors:
- 404: файл должен называться именно index.html, строчными
- нет картинок и стилей: пути относительные (`style.css`), не `/style.css`
check:
- ссылка открывается в приватном окне

### адаптивное-встраивание-видео-youtube
name: Адаптивное встраивание видео YouTube
keys: встроить youtube, iframe видео, aspect-ratio 16/9, видео на сайте, embed youtube
desc: Видео YouTube занимает ширину блока и держит пропорции 16:9.
when: Показать свой ролик на сайте.
steps:
1. На YouTube: Share, Embed, скопируй iframe.
2. Убери width и height, добавь `loading="lazy"`.
3. CSS: `iframe{width:100%; aspect-ratio:16/9; border:0; border-radius:12px}`.
4. Приватнее: домен `youtube-nocookie.com` вместо youtube.com.
5. Быстрее: покажи картинку и подгружай iframe по клику.
errors:
- чёрная полоса: пропорции не 16/9 у Shorts, ставь `aspect-ratio:9/16`
- видео не играет: ролик запрещён для встраивания в настройках
check:
- на телефоне видео по ширине экрана без полей

### ссылки-telegram-whatsapp-почта-телефон
name: Кнопки связи: Telegram, WhatsApp, звонок, почта
keys: ссылка на телеграм, tel ссылка, mailto, whatsapp кнопка, контакты на сайте, wa.me
desc: Клик по кнопке открывает чат, звонок или письмо.
when: Блок контактов на сайте.
steps:
1. Telegram: `<a href="https://t.me/username">Написать в Telegram</a>`.
2. WhatsApp: `<a href="https://wa.me/998901234567?text=Здравствуйте">` (номер без плюса и пробелов).
3. Звонок: `<a href="tel:+998901234567">+998 90 123 45 67</a>`.
4. Почта: `<a href="mailto:me@site.uz?subject=Заказ">`.
5. Внешние: `target="_blank" rel="noopener"`.
errors:
- WhatsApp пишет «неверный номер»: убери + и скобки
- на компьютере tel ничего не делает: это нормально
check:
- на телефоне клик открывает приложение

### шапка-прячется-при-скролле-вниз
name: Шапка прячется вниз и появляется вверх
keys: hide header on scroll, скрывающаяся шапка, шапка при прокрутке, headroom
desc: При листании вниз шапка уезжает, при движении вверх возвращается.
when: Нужно больше места на мобильном экране.
steps:
1. CSS: `header{position:fixed; top:0; left:0; right:0; transition:transform .3s} header.hide{transform:translateY(-100%)}`.
2. JS: `let y=scrollY; addEventListener('scroll',()=>{const n=scrollY; header.classList.toggle('hide', n>y && n>80); y=n},{passive:true})`.
3. Отступ контенту: `body{padding-top:64px}` (высота шапки).
4. Не прячь, если открыто меню.
errors:
- дёргается: добавь порог разницы 5–10 px
- на iOS отскок ломает логику: игнорируй n<0
check:
- вниз скрывается, вверх возвращается

### градиентный-текст-в-заголовке
name: Градиентный текст в заголовке
keys: градиент в тексте, gradient text, background-clip text, цветной заголовок
desc: Заголовок залит плавным градиентом вместо цвета.
when: Яркий заголовок первого экрана.
steps:
1. CSS: `.g{background:linear-gradient(90deg,#6366f1,#ec4899); -webkit-background-clip:text; background-clip:text; color:transparent;}`.
2. Для Safari: `-webkit-text-fill-color:transparent`.
3. Жирный шрифт: `font-weight:800`, размер `clamp(32px,6vw,72px)`.
4. Оставь запасной цвет через `@supports not (background-clip:text){.g{color:#6366f1}}`.
errors:
- текст невидим: фон не задан или нет background-clip
- плохо читается: делай контрастные цвета
check:
- заголовок с градиентом, видно на светлом и тёмном

### бегущая-строка-логотипов-marquee
name: Бегущая строка логотипов (marquee)
keys: marquee, бегущая строка, лента логотипов, бесконечная прокрутка, logo carousel, партнёры
desc: Логотипы бесконечно плывут по горизонтали.
when: Блок «нам доверяют» или «мы в СМИ».
steps:
1. HTML: `<div class="mq"><div class="tr">…логотипы… …те же логотипы ещё раз…</div></div>`.
2. CSS: `.mq{overflow:hidden} .tr{display:flex; gap:48px; width:max-content; animation:mq 30s linear infinite}`.
3. `@keyframes mq{to{transform:translateX(-50%)}}` — копия набора должна быть ровно вторая половина.
4. Пауза: `.mq:hover .tr{animation-play-state:paused}`.
5. Для reduced-motion отключи анимацию.
errors:
- скачок в конце цикла: половины не равны, поправь gap
- дёргается: анимируй только transform
check:
- лента идёт без разрыва по кругу

### подсветка-пункта-меню-при-скролле
name: Подсветка активного пункта меню при прокрутке
keys: scrollspy, активный пункт меню, подсветка меню, active link on scroll, навигация по разделам
desc: Пункт меню подсвечивается для раздела, который сейчас на экране.
when: Одностраничный сайт с якорным меню.
steps:
1. Меню: `<a href="#about">`, разделы: `<section id="about">`.
2. JS: `const links=document.querySelectorAll('nav a'); const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){links.forEach(a=>a.classList.toggle('on',a.getAttribute('href')==='#'+e.target.id))}}),{rootMargin:'-40% 0px -55% 0px'}); document.querySelectorAll('section[id]').forEach(s=>io.observe(s))`.
3. CSS: `nav a.on{color:#2563eb; font-weight:600}`.
errors:
- подсвечивается два пункта: сузь rootMargin
- последний раздел не подсвечивается: он короче экрана, добавь высоту
check:
- прокрутка меняет активный пункт

### карточка-приподнимается-при-наведении
name: Карточка приподнимается при наведении
keys: hover карточки, card hover, тень при наведении, lift effect, hover transform
desc: Карточка плавно поднимается и получает мягкую тень.
when: Карточки услуг, работ, товаров.
steps:
1. Базовая: `.card{border-radius:16px; background:#fff; box-shadow:0 1px 3px rgb(0 0 0/.1); transition:transform .25s ease, box-shadow .25s ease}`.
2. Наведение: `.card:hover{transform:translateY(-6px); box-shadow:0 16px 32px rgb(0 0 0/.15)}`.
3. Клавиатура: `.card:focus-within{box-shadow:0 0 0 3px #93c5fd}`.
4. Только для мыши: оберни hover в `@media (hover:hover)`.
5. Вся карточка — ссылка: `<a>` внутри с `::after{content:"";position:absolute;inset:0}`, карточке `position:relative`.
errors:
- на телефоне залипает hover: используй @media (hover:hover)
- тень дёргается: анимируй не width/height, а transform
check:
- наведи мышь: карточка поднялась плавно

### скрытый-текст-для-скринридера-visually-hidden
name: Текст только для скринридера (visually-hidden)
keys: sr-only, visually hidden, скрыть текст визуально, невидимая подпись, доступная подпись
desc: Подпись не видна на экране, но читается скринридером.
when: Кнопка с иконкой без текста, ссылка «ещё».
steps:
1. Класс: `.sr-only{position:absolute; width:1px; height:1px; margin:-1px; padding:0; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap; border:0}`.
2. Используй: `<button><svg aria-hidden="true">…</svg><span class="sr-only">Открыть меню</span></button>`.
3. Не заменяй им `display:none` — тот скрывает и от скринридера.
4. Для кнопки-иконки подойдёт и `aria-label`.
errors:
- текст всё равно слышен не будет: стоит display:none или hidden
- блок уехал за экран: родителю добавь `position:relative`
check:
- включи VoiceOver (Cmd+F5): читает подпись

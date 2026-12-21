# область: JavaScript и веб

### сервер-на-express-в-nodejs
name: Node.js: маленький сервер на Express
keys: express, node сервер, app.listen, api на node, npm install express, GET маршрут
desc: Локальный сервер, который отдаёт JSON и статику.
when: Нужен свой мини-API для сайта или формы.
steps:
1. Поставь Node с nodejs.org (LTS), в папке: `npm init -y && npm i express`.
2. В `package.json` добавь `"type": "module"`.
3. Создай `server.js`: `import express from 'express'; const app = express(); app.use(express.json()); app.use(express.static('public'));`
4. Маршрут: `app.get('/api/ping', (req,res)=>res.json({ok:true}));`
5. В конце `app.listen(3000, ()=>console.log('http://localhost:3000'))`.
6. Запуск: `node server.js`.
errors:
- Cannot use import: нет `"type": "module"` в package.json
- EADDRINUSE: порт занят, смени 3000 на 3001
check:
- в браузере localhost:3000/api/ping показывает {"ok":true}

### json-файл-вместо-базы-в-nodejs
name: Node.js: хранить данные в JSON-файле
keys: fs readFile writeFile, json файл как база, fs/promises, сохранить заявки node
desc: Заявки и записи сохраняются в data.json и переживают перезапуск.
when: База не нужна, данных немного.
steps:
1. `import { readFile, writeFile } from 'node:fs/promises';`
2. Чтение: `const list = JSON.parse(await readFile('data.json','utf8').catch(()=>'[]'));`
3. Добавь запись: `list.push({id:Date.now(), ...body});`
4. Запись: `await writeFile('data.json', JSON.stringify(list,null,2));`
5. Пиши сначала во временный файл, потом `rename` на data.json.
6. Добавь data.json в .gitignore.
errors:
- файл портится при двух запросах сразу: ставь записи в очередь, один `await` за раз
- ENOENT: файла нет, поймай `.catch` и начни с []
check:
- перезапусти сервер: записи на месте

### env-переменные-в-nodejs
name: Node.js: ключи и токены в файле .env
keys: .env, process.env, env-file, секреты node, токен не в коде, dotenv
desc: Токены лежат в .env, а не в коде и не в git.
when: В коде появился токен бота или API-ключ.
steps:
1. Создай `.env`: `BOT_TOKEN=123:abc`.
2. Сразу добавь строку `.env` в `.gitignore`.
3. Запуск на Node 20.6+: `node --env-file=.env server.js`.
4. В коде: `const token = process.env.BOT_TOKEN;`
5. Проверка при старте: `if(!token) throw new Error('нет BOT_TOKEN')`.
6. Рядом положи `.env.example` без значений.
errors:
- undefined: файл .env не в той папке, откуда запускаешь node
- токен уже уходил в git: перевыпусти токен у BotFather
check:
- `git status` не показывает .env

### телеграм-бот-на-nodejs
name: Node.js: простой Telegram-бот через Bot API
keys: telegram bot node, getUpdates, sendMessage, BotFather, бот на javascript, long polling
desc: Бот отвечает на сообщения без сторонних библиотек.
when: Нужен свой бот для уведомлений или команд.
steps:
1. В Telegram напиши @BotFather, `/newbot`, получи токен, положи в `.env`.
2. Базовый адрес: `https://api.telegram.org/bot${token}/`.
3. В цикле: `fetch(base+'getUpdates?timeout=30&offset='+offset)`, читай `result`.
4. На каждое обновление `offset = u.update_id + 1`.
5. Ответ: `fetch(base+'sendMessage',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({chat_id:u.message.chat.id,text:'Привет'})})`.
6. Оберни цикл в try/catch с паузой 3 с.
errors:
- 409 Conflict: бот запущен ещё где-то или стоит webhook, сделай `deleteWebhook`
- 401: токен неверный
check:
- напиши боту: пришёл ответ

### деплой-сайта-на-vercel
name: Деплой статического сайта на Vercel (бесплатно)
keys: vercel, деплой сайта, vercel deploy, бесплатный хостинг, npx vercel, vercel.app
desc: Сайт открывается по ссылке вида проект.vercel.app.
when: Сайт готов, нужна публичная ссылка.
steps:
1. Зарегистрируйся на vercel.com через GitHub (Hobby-план бесплатный, для некоммерческого использования).
2. В папке сайта: `npx vercel`.
3. Войди, на вопросы жми Enter, Output Directory для чистого HTML — `.`.
4. Получишь превью-ссылку; боевая версия: `npx vercel --prod`.
5. Либо Add New → Project и выбери репозиторий: каждый push в main публикуется сам.
6. Переменные: Settings → Environment Variables.
errors:
- 404 на главной: в папке нет index.html в корне
- сборка падает: проверь Build Command и версию Node в настройках
check:
- ссылка .vercel.app открывается с телефона

### деплой-на-cloudflare-pages
name: Деплой сайта на Cloudflare Pages
keys: cloudflare pages, wrangler pages deploy, pages.dev, бесплатный хостинг статики
desc: Сайт на pages.dev с быстрым CDN и бесплатным лимитом.
when: Нужен бесплатный хостинг без ограничения трафика статики.
steps:
1. Аккаунт на dash.cloudflare.com (бесплатно).
2. Workers & Pages → Create → Pages → Connect to Git, выбери репозиторий.
3. Build command для Vite: `npm run build`, output: `dist`. Для чистого HTML оставь пустым и `/`.
4. Save and Deploy, жди 1–2 минуты.
5. Без Git: `npx wrangler pages deploy ./dist --project-name=moi-sait`.
6. Свой домен: Custom domains → Set up.
errors:
- пустая страница на роутах SPA: добавь файл `_redirects` со строкой `/* /index.html 200`
- build failed: поставь переменную `NODE_VERSION=20`
check:
- открой адрес .pages.dev в режиме инкогнито

### подключить-свой-домен-к-github-pages
name: Подключить свой домен к GitHub Pages
keys: custom domain github pages, CNAME файл, DNS A запись, домен на github pages, https домен
desc: Сайт открывается по своему домену с https.
when: Купил домен и хочешь показать на нём сайт с GitHub Pages.
steps:
1. Repo → Settings → Pages: в Custom domain впиши `site.uz` и Save (создастся файл CNAME).
2. У регистратора для корня домена добавь четыре A-записи: 185.199.108.153, .109.153, .110.153, .111.153.
3. Для `www` добавь CNAME на `имя.github.io`.
4. Подожди от 10 минут до пары часов.
5. Включи галочку Enforce HTTPS, когда она станет активной.
errors:
- Enforce HTTPS серая: DNS ещё не обновился, подожди
- домен слетает после деплоя: CNAME-файл должен лежать в публикуемой папке
check:
- `dig site.uz +short` показывает адреса GitHub

### проверка-формы-на-js
name: JavaScript: проверка формы с сообщениями под полями
keys: валидация формы js, setCustomValidity, checkValidity, ошибка под полем
desc: Форма не отправляется с пустыми полями и показывает ошибку у нужного поля.
when: Нужны свои тексты ошибок вместо стандартных пузырей браузера.
steps:
1. Поставь `<form novalidate>` и у каждого поля `required` и тип (`email`, `tel`).
2. Под полем: `<small class="err" aria-live="polite"></small>`.
3. `form.addEventListener('submit', e=>{ if(!form.checkValidity()){ e.preventDefault(); } })`.
4. Текст: `input.validationMessage` в `.err` или свой `input.setCustomValidity('Введите имя')`.
5. Обновляй ошибку на событии `input`, сбрасывай `setCustomValidity('')`.
6. Фокус: `form.querySelector(':invalid').focus()`.
errors:
- форма не пропускает никогда: забыл сбросить `setCustomValidity('')`
- ошибки не слышны: нет `aria-live`
check:
- пустая отправка подсвечивает и фокусирует первое поле

### отправка-формы-через-fetch-formdata
name: JavaScript: отправить форму через fetch без перезагрузки
keys: FormData, fetch post форма, ajax форма, preventDefault, без перезагрузки страницы
desc: Форма уходит в фоне, пользователь видит «Спасибо».
when: Форма с перезагрузкой страницы раздражает.
steps:
1. `form.addEventListener('submit', async e=>{ e.preventDefault();`
2. `const fd = new FormData(form);`
3. Блокируй кнопку: `btn.disabled = true;`
4. `const r = await fetch('/api/lead',{method:'POST',body:fd});` (заголовок Content-Type не ставь).
5. Если JSON нужен: `JSON.stringify(Object.fromEntries(fd))` и заголовок application/json.
6. `if(!r.ok) throw 0;` затем `form.reset()` и покажи «Спасибо».
7. В `finally` включи кнопку.
errors:
- сервер не видит поля: вручную поставил multipart-заголовок, убери
- CORS-ошибка: сервер должен отдать Access-Control-Allow-Origin
check:
- в Network у запроса статус 200, страница не моргнула

### анимация-через-element-animate
name: JavaScript: анимация через element.animate (Web Animations)
keys: element.animate, web animations api, keyframes js, анимация без библиотек, WAAPI
desc: Плавное появление и сдвиг блока без CSS-классов и библиотек.
when: Нужна простая анимация из кода с колбэком по окончании.
steps:
1. `const a = el.animate([{opacity:0, transform:'translateY(20px)'},{opacity:1, transform:'none'}], {duration:500, easing:'ease-out', fill:'forwards'});`
2. Задержка: `delay:200`; повтор: `iterations:Infinity`.
3. Управление: `a.pause()`, `a.play()`, `a.reverse()`.
4. По окончании: `await a.finished;`.
5. Для нескольких блоков делай `delay: i*80` в цикле.
6. Уважай `matchMedia('(prefers-reduced-motion: reduce)').matches`.
errors:
- блок возвращается в начало: добавь `fill:'forwards'`
- не анимируется width: лучше `transform: scale`
check:
- блок плавно выезжает, без рывков при 60 кадрах

### анимация-текста-в-gsap
name: GSAP: появление заголовка и блоков на первом экране
keys: gsap, gsap.from, timeline, stagger, анимация hero, ScrollTrigger
desc: Заголовок, текст и кнопка по очереди выезжают при загрузке.
when: Нужна анимация сложнее простого CSS (GSAP бесплатен).
steps:
1. В `<head>`: `<script src="https://cdn.jsdelivr.net/npm/gsap@3/dist/gsap.min.js" defer></script>`.
2. Свой скрипт тоже с `defer`, после gsap: `const tl = gsap.timeline({defaults:{duration:.7, ease:'power3.out'}});`
3. `tl.from('h1',{y:40,opacity:0}).from('.lead',{y:30,opacity:0},'-=.4').from('.btn',{scale:.9,opacity:0},'-=.3');`
4. Список карточек: `gsap.from('.card',{y:30,opacity:0,stagger:.12})`.
5. Для скролла подключи плагин ScrollTrigger.
errors:
- gsap is not defined: свой скрипт грузится раньше, поставь `defer` и там и там
- блоки мигают до старта: скрипт грузится поздно
check:
- после обновления страницы анимация идёт один раз без мигания

### параллакс-при-скролле
name: JavaScript: лёгкий параллакс фона при прокрутке
keys: parallax, параллакс эффект, scrollY, requestAnimationFrame, фон движется медленнее
desc: Фоновая картинка сдвигается медленнее текста.
when: Нужна глубина на первом экране без тяжёлых библиотек.
steps:
1. Фон положи в отдельный блок `.bg` с `position:absolute; inset:-10% 0; will-change:transform`.
2. `let y=0, tick=false; addEventListener('scroll',()=>{y=scrollY; if(!tick){tick=true; requestAnimationFrame(draw);}},{passive:true});`
3. `function draw(){ bg.style.transform=`translate3d(0,${y*0.3}px,0)`; tick=false; }`
4. Коэффициент 0.2–0.4: больше будет заметно дёрганье.
5. На телефонах и при `prefers-reduced-motion` отключи эффект.
errors:
- по краям видна пустота: увеличь запас `inset`
- лаги на iPhone: не меняй `top`, только `transform`
check:
- в Performance нет длинных кадров при скролле

### фильтр-карточек-по-категориям
name: JavaScript: фильтр карточек по категориям
keys: фильтр портфолио, data-category, filter cards, кнопки категорий, hidden toggle
desc: Кнопки «Все / Лого / Сайты» скрывают лишние карточки.
when: В портфолио или каталоге много карточек.
steps:
1. Карточкам дай `data-cat="logo"`, кнопкам `data-filter="logo"` (у «Все» — `all`).
2. `document.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{ const f=b.dataset.filter;`
3. `document.querySelectorAll('.card').forEach(c=>{ c.hidden = f!=='all' && c.dataset.cat!==f; });`
4. Активной кнопке ставь `aria-pressed="true"`, остальным `false`.
5. Для плавности добавь CSS на `.card[hidden]` вместо `display:none` — анимируй opacity.
errors:
- скрытая карточка всё равно видна: в CSS у `.card` стоит `display:flex`, добавь `.card[hidden]{display:none}`
- после фильтра дыры в сетке: используй CSS Grid с `auto-fill`
check:
- нажми каждую кнопку: показаны только свои карточки

### переключатель-языка-ru-uz
name: Сайт на двух языках: переключатель RU / UZ на JS
keys: мультиязычный сайт, i18n js, data-i18n, переключатель языка, ru uz сайт, lang атрибут
desc: Тексты сайта меняются по кнопке RU/UZ, выбор запоминается.
when: Сайт-визитка нужен на русском и узбекском.
steps:
1. Всем текстам дай `data-i18n="hero.title"`.
2. Файлы `lang/ru.json` и `lang/uz.json` с теми же ключами.
3. `const t = await (await fetch(`lang/${lng}.json`)).json();`
4. `document.querySelectorAll('[data-i18n]').forEach(el=>el.textContent=t[el.dataset.i18n]);`
5. Ставь `document.documentElement.lang = lng` и `localStorage.lng = lng`.
6. При загрузке бери `localStorage.lng || (navigator.language.startsWith('uz')?'uz':'ru')`.
errors:
- fetch не работает с файла file://: открывай через локальный сервер `npx serve`
- ключ не найден: покажется undefined, проверь опечатку в JSON
check:
- перезагрузи страницу: язык остался выбранным

### сортировка-перетаскиванием-sortablejs
name: JavaScript: список с перетаскиванием (SortableJS)
keys: sortablejs, drag and drop список, сортировка перетаскиванием, переставить элементы, touch drag
desc: Элементы списка переставляются мышью и пальцем.
when: Нужен порядок задач или блоков, который меняет пользователь.
steps:
1. Подключи: `<script src="https://cdn.jsdelivr.net/npm/sortablejs@1/Sortable.min.js"></script>`.
2. Разметка: `<ul id="list"><li>…</li></ul>`.
3. `new Sortable(list,{animation:150, handle:'.grip', onEnd:save});`
4. В `save` собери порядок: `[...list.children].map(li=>li.dataset.id)`.
5. Сохрани в `localStorage.order = JSON.stringify(ids)`.
6. При загрузке расставь `li` по сохранённому порядку через `list.append`.
errors:
- на телефоне страница скроллится вместо перетаскивания: используй `handle` (иконку-ручку)
- порядок сбрасывается: не вызван `save` в `onEnd`
check:
- переставь элемент, обнови страницу: порядок сохранился

### калькулятор-стоимости-на-сайте
name: Калькулятор стоимости с ползунком на сайте
keys: калькулятор цены, input range, расчёт стоимости, oninput, цена услуги сайт
desc: Пользователь двигает ползунок, итоговая цена пересчитывается сразу.
when: На сайте-визитке нужна прикидка цены заказа.
steps:
1. `<input type="range" id="qty" min="1" max="20" value="1"><output id="out"></output>`.
2. Опции чекбоксами с `data-price="50000"`.
3. `function calc(){ let s = qty.value*100000; document.querySelectorAll('[data-price]:checked').forEach(c=>s+=+c.dataset.price); out.textContent = s.toLocaleString('ru-RU')+' сум'; }`
4. Подпиши: `form.addEventListener('input', calc); calc();`
5. Кнопке «Заказать» передай расчёт в текст сообщения для Telegram.
errors:
- цена склеивается как строка («1000050000»): приводи `+value` к числу
- NaN: пустое поле, ставь значение по умолчанию
check:
- сдвинь ползунок: сумма меняется без нажатия кнопки

### карта-leaflet-openstreetmap
name: Карта на сайт через Leaflet и OpenStreetMap
keys: leaflet, openstreetmap, карта на сайте, маркер на карте, адрес на карте бесплатно
desc: Интерактивная карта с меткой офиса без платного ключа.
when: Нужна карта на странице контактов.
steps:
1. Подключи CSS и JS Leaflet с unpkg.com (`leaflet@1.9.4`).
2. `<div id="map" style="height:360px"></div>`.
3. `const map = L.map('map').setView([39.654, 66.975], 14);` (пример: Самарканд).
4. `L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19, attribution:'© OpenStreetMap'}).addTo(map);`
5. Метка: `L.marker([39.654,66.975]).addTo(map).bindPopup('Мы здесь');`
6. Координаты возьми в Google Maps: ПКМ по точке.
errors:
- серая карта: у блока нет высоты
- плитки не грузятся при большой нагрузке: у OSM лимиты, для трафика бери другой провайдер тайлов
check:
- карта двигается, метка видна, подпись OSM на месте

### цели-в-яндекс-метрике
name: Яндекс.Метрика: считать клики по кнопкам (цели)
keys: яндекс метрика цель, ym reachGoal, события метрики, клик по кнопке аналитика
desc: Метрика считает нажатия на «Заказать» и отправку формы.
when: Нужно знать, сколько людей жмут на кнопки.
steps:
1. В metrika.yandex.ru создай счётчик и вставь код в `<head>` всех страниц.
2. Цель: Настройки → Цели → Добавить → JavaScript-событие, идентификатор `order_click`.
3. На кнопку: `btn.addEventListener('click',()=>ym(12345678,'reachGoal','order_click'));`
4. Вместо 12345678 — номер твоего счётчика.
5. Для формы вызывай `reachGoal` после успешного ответа сервера, а не на клик.
6. Включи Вебвизор, если нужна запись сессий.
errors:
- цель не растёт: идентификатор в коде и в Метрике не совпадает
- `ym is not defined`: вызов раньше загрузки кода счётчика
check:
- нажми кнопку: цель появляется в отчёте через пару минут

### карточки-из-json-на-странице
name: JavaScript: вывести карточки из JSON-списка
keys: render из json, template literal, map join innerHTML, список товаров из массива, createElement
desc: Каталог или портфолио строится из одного файла данных.
when: Одинаковые карточки копируются руками, правки отнимают время.
steps:
1. Файл `works.json`: `[{"title":"Лого","img":"a.webp","url":"#"}]`.
2. `const items = await (await fetch('works.json')).json();`
3. Шаблон: `const card = w=>`<a class="card" href="${w.url}"><img src="${w.img}" alt="${w.title}" loading="lazy"><h3>${w.title}</h3></a>`;`
4. Вывод: `grid.innerHTML = items.map(card).join('');`
5. Если данные от пользователей — вставляй через `textContent`, не innerHTML.
errors:
- сломалась вёрстка из-за кавычек в тексте: экранируй или создавай узлы через createElement
- на file:// не грузится: запусти `npx serve`
check:
- добавь запись в JSON: новая карточка появилась без правки HTML

### сайт-как-приложение-pwa
name: Сделать сайт устанавливаемым (PWA: manifest и service worker)
keys: pwa, manifest.json, service worker, добавить на экран домой, офлайн сайт, установить сайт
desc: Сайт ставится иконкой на телефон и открывается без сети.
when: Нужен «как приложение» без App Store.
steps:
1. В `<head>`: `<link rel="manifest" href="/manifest.webmanifest">` и `<meta name="theme-color" content="#000">`.
2. В manifest: `name`, `short_name`, `start_url:"/"`, `display:"standalone"`, иконки PNG 192 и 512.
3. `if('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js');`
4. В `sw.js` на `install` положи в `caches.open('v1')` главные файлы, на `fetch` отдавай `caches.match(e.request)` с запасом на сеть.
5. Нужен HTTPS (localhost подходит). Меняя файлы, меняй `v1` на `v2`.
errors:
- старая версия: смени имя кеша, Application → Unregister
- нет кнопки установки: нет иконки 512 или start_url
check:
- DevTools → Application → Manifest без ошибок

### сборка-сайта-через-vite
name: Vite: собрать сайт и проверить перед деплоем
keys: vite, npm create vite, npm run build, dist папка, npm run preview, сборка js
desc: Готовая папка dist с минифицированным кодом для хостинга.
when: Проект на модулях или фреймворке нужно опубликовать.
steps:
1. `npm create vite@latest moi-sait -- --template vanilla`.
2. `cd moi-sait && npm i && npm run dev` — открой адрес из терминала.
3. Картинки и файлы, которые не нужно собирать, клади в `public/`.
4. Сборка: `npm run build`, результат в `dist/`.
5. Проверка: `npm run preview` и открой показанный адрес.
6. Для GitHub Pages в `vite.config.js` поставь `base:'/имя-репо/'`.
errors:
- белая страница на хостинге: неверный `base`, пути ведут в корень
- картинка не находится: путь в `public` пиши с `/` без `public/`
check:
- preview открывает сайт, в консоли нет 404

### деплой-на-netlify-перетаскиванием
name: Netlify Drop: выложить сайт перетаскиванием папки
keys: netlify drop, app.netlify.com/drop, быстрый деплой, выложить html онлайн, бесплатный хостинг
desc: Сайт онлайн за минуту без Git и терминала.
when: Нужна ссылка для клиента прямо сейчас.
steps:
1. Подготовь папку: `index.html` в корне, картинки рядом.
2. Открой app.netlify.com/drop.
3. Перетащи папку в окно (для Vite — папку `dist`).
4. Получишь ссылку вида `случайное-имя.netlify.app`.
5. Войди в аккаунт, чтобы сайт не удалился, и поменяй имя: Site configuration → Change site name.
6. Обновить: в Deploys перетащи новую папку.
errors:
- без аккаунта сайт исчезает через время: зарегистрируйся и привяжи
- 404: `index.html` лежит во вложенной папке
check:
- ссылка открывается с телефона через мобильный интернет

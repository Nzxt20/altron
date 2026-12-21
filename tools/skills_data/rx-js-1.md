# область: JavaScript — рецепты

### fetch-с-проверкой-ошибок-ответа
name: JavaScript: fetch с проверкой статуса и таймаутом
keys: fetch ошибка, response.ok, try catch fetch, таймаут запроса, 404 fetch, обработка ошибок
desc: Запрос, который не молчит при 404, 500 и обрыве сети.
when: fetch «работает», но при ошибках сайт ломается.
steps:
1. Оберни в `async function` и `try/catch`.
2. После `const r = await fetch(url)` проверь `if (!r.ok) throw new Error(r.status)`.
3. Только потом `const data = await r.json()`.
4. В `catch` покажи пользователю текст («Нет связи, попробуйте ещё»), а не только `console.error`.
5. Таймаут: `fetch(url, {signal: AbortSignal.timeout(8000)})`.
6. В `finally` убирай индикатор загрузки.
errors:
- fetch не падает на 404: он падает только на сети, проверяй `r.ok`
- json() ошибка на пустом ответе: сначала `r.status === 204`
check:
- в DevTools поставь Offline: видно понятное сообщение

### debounce-для-поиска
name: JavaScript: debounce для поля поиска
keys: debounce поиск, задержка ввода, search input, не слать запрос на каждую букву, throttle
desc: Запрос уходит после паузы ввода, а не на каждую букву.
when: Живой поиск дёргает сервер слишком часто.
steps:
1. Напиши `function debounce(fn, ms){let t;return (...a)=>{clearTimeout(t);t=setTimeout(()=>fn(...a),ms)}}`.
2. Найди поле: `const input=document.querySelector('#search')`.
3. Оберни обработчик: `input.addEventListener('input', debounce(e=>load(e.target.value.trim()),300))`.
4. Не ищи пустую строку и меньше 2 символов.
5. Отменяй прошлый запрос через `AbortController`.
errors:
- запросы всё равно идут пачкой: debounce создан внутри обработчика заново
- приходят старые результаты: отменяй прошлый fetch
check:
- быстро набери слово: в Network один запрос

### настройки-в-localstorage
name: JavaScript: сохранить настройки в localStorage
keys: localStorage настройки, сохранить тему, JSON.stringify, запомнить выбор, settings storage
desc: Выбор пользователя сохраняется между визитами.
when: Нужно помнить тему, язык или фильтры.
steps:
1. Читай с запасом: `const s = JSON.parse(localStorage.getItem('settings') || '{}')`.
2. Объединяй с дефолтами: `{lang:'ru', theme:'light', ...s}`.
3. Сохраняй: `localStorage.setItem('settings', JSON.stringify(state))`.
4. Оберни чтение в `try/catch`: в приватном режиме Safari бывает ошибка.
5. Не храни пароли и токены.
6. Событие `storage` синхронизирует вкладки.
errors:
- "[object Object]" вместо данных: забыл JSON.stringify
- JSON.parse падает: в хранилище мусор, оборачивай в try/catch
check:
- перезагрузи страницу: настройки на месте

### копировать-в-буфер-обмена
name: JavaScript: кнопка «Копировать»
keys: clipboard, copy to clipboard, navigator.clipboard, скопировать текст, кнопка копировать
desc: Кнопка копирует текст и показывает «Скопировано».
when: Нужно копировать промокод, ссылку или номер.
steps:
1. Добавь `<button id="copy">Копировать</button>`.
2. В обработчике клика: `await navigator.clipboard.writeText(text)`.
3. Сменить текст кнопки на «Скопировано» и вернуть через `setTimeout(...,1500)`.
4. Сайт должен быть на HTTPS или `localhost`.
5. Запасной способ: временный `textarea`, `select()`, `document.execCommand('copy')`.
errors:
- NotAllowedError: вызов не из клика пользователя
- не работает по http: нужен HTTPS
check:
- нажми и вставь в заметки `Cmd+V`

### таймер-обратного-отсчёта
name: JavaScript: таймер обратного отсчёта
keys: countdown, таймер, обратный отсчёт, дни часы минуты, setInterval, акция до даты
desc: Отсчёт до даты в днях, часах, минутах и секундах.
when: Акция или запуск по дате.
steps:
1. Задай `const end = new Date('2027-01-10T00:00:00+05:00')` (Ташкент).
2. Считай `const left = end - Date.now()`; если `<= 0`, покажи «Акция закончилась».
3. Дни: `Math.floor(left/86400000)`, часы: `Math.floor(left/3600000)%24`.
4. Минуты: `Math.floor(left/60000)%60`, секунды: `Math.floor(left/1000)%60`.
5. `setInterval(tick, 1000)` и вызови `tick()` сразу.
6. `String(n).padStart(2,'0')` для двух цифр.
errors:
- время идёт неправильно: нет часового пояса в строке даты
- таймер уходит в минус: нет проверки `left <= 0`
check:
- смена секунд плавная, на нуле останавливается

### проверка-телефона-998
name: JavaScript: проверка номера +998
keys: валидация телефона, +998, узбекский номер, регулярка телефон, phone validation, uz
desc: Проверяет узбекский номер и приводит к одному виду.
when: Форма заявки принимает номера как попало.
steps:
1. Оставь только цифры: `const d = value.replace(/\D/g,'')`.
2. Если 9 цифр, добавь префикс: `'998'+d`.
3. Проверь: `/^998(33|50|55|61|62|65|66|67|69|70|71|75|77|78|88|90|91|93|94|95|97|98|99)\d{7}$/.test(d)`.
4. Покажи формат `+998 90 123 45 67`.
5. На сервер отправляй `+`+цифры.
6. Ошибку пиши под полем, поставь `type="tel"` и `inputmode="tel"`.
errors:
- отклоняет новый код оператора: список кодов устаревает, смягчи до `\d{2}`
- пользователь вводит 8 в начале: убери ведущий 8/0
check:
- `+998 90 123 45 67` проходит, `+998 12` нет

### формат-цены-в-сумах
name: JavaScript: цена в сумах через Intl
keys: форматирование цены, сум, UZS, Intl.NumberFormat, разделитель тысяч, цена
desc: Число 1250000 превращается в «1 250 000 сум».
when: Нужно показывать цены на сайте.
steps:
1. Создай форматтер: `const f = new Intl.NumberFormat('ru-RU', {maximumFractionDigits:0})`.
2. Выведи `f.format(1250000) + ' сум'`.
3. Для валюты: `{style:'currency', currency:'UZS', maximumFractionDigits:0}`.
4. Для узбекского: локаль `'uz-UZ'`, проверь вид в браузере.
5. Создай форматтер один раз, не в цикле.
6. Храни цену числом, форматируй только при выводе.
errors:
- пробел переносится на новую строку: оберни в `white-space: nowrap`
- NaN: пришла строка с пробелами, чисти `Number(s.replace(/\s/g,''))`
check:
- 1250000 показывается как 1 250 000

### дата-по-русски-и-узбекски
name: JavaScript: дата на русском и узбекском
keys: форматирование даты, Intl.DateTimeFormat, ru-RU, uz-UZ, название месяца, локализация даты
desc: Дата красиво выводится на нужном языке.
when: Нужны даты в постах и заказах.
steps:
1. `const d = new Date('2026-12-21T10:00:00+05:00')`.
2. Русский: `d.toLocaleDateString('ru-RU',{day:'numeric',month:'long',year:'numeric'})` даёт «21 декабря 2026 г.».
3. Узбекский (латиница): локаль `'uz-Latn-UZ'` или `'uz'`; проверь в своём браузере.
4. Для времени: `{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Tashkent'}`.
5. Если месяцы не переводятся, сделай словарь из 12 названий вручную.
6. Для «2 дня назад» используй `Intl.RelativeTimeFormat`.
errors:
- в Safari нет узбекских названий: подставь словарь
- дата сдвинута на день: строка без времени, парсится как UTC
check:
- в обоих языках месяц словом

### ленивая-загрузка-картинок
name: JavaScript: ленивая загрузка картинок
keys: lazy loading, ленивая загрузка, loading lazy, IntersectionObserver, data-src, скорость
desc: Картинки ниже экрана грузятся, когда до них доскроллили.
when: Страница с галереей тормозит.
steps:
1. Самый простой способ: `<img src="a.jpg" loading="lazy" width="800" height="600">`.
2. Всегда задавай `width` и `height`, чтобы не прыгала вёрстка.
3. Первую (главную) картинку не делай lazy.
4. Нужен свой контроль: храни `data-src`, а `new IntersectionObserver(cb,{rootMargin:'200px'})` подставляет `src`.
5. После загрузки вызови `observer.unobserve(img)`.
errors:
- картинки не появляются: нет `src` и нет работающего observer
- заголовок грузится поздно: убери lazy у главной картинки
check:
- в Network картинки внизу грузятся при прокрутке

### бесконечная-прокрутка
name: JavaScript: бесконечная прокрутка списка
keys: infinite scroll, бесконечная лента, подгрузка при скролле, IntersectionObserver, pagination
desc: Новые карточки подгружаются при прокрутке к концу.
when: Длинная лента товаров или видео.
steps:
1. После списка поставь пустой `<div id="sentinel"></div>`.
2. Заведи `let page = 1, loading = false, done = false`.
3. Создай `new IntersectionObserver(([e]) => { if(e.isIntersecting) loadMore() })` и `observe(sentinel)`.
4. В `loadMore`: выйди при `loading || done`, загрузи `?page=${page}`, добавь карточки, `page++`.
5. Если пришёл пустой массив: `done = true`.
6. Добавь кнопку «Ещё» как запасной вариант.
errors:
- загружает всё сразу: sentinel виден сразу, у списка нет высоты
- дубликаты: не обработан `loading`
check:
- прокрути вниз: добавляется порция без повторов

### перетаскивание-файла-drag-and-drop
name: JavaScript: загрузить файл перетаскиванием
keys: drag and drop, drop zone, перетащить файл, dragover, input file, загрузка файла
desc: Зона, в которую бросают файл.
when: Нужна красивая загрузка вместо кнопки.
steps:
1. Сделай `<div id="drop">Перетащите файл</div>` и скрытый `<input type="file">` для запасного клика.
2. Для `dragover` вызови `e.preventDefault()`, иначе drop не сработает.
3. На `drop`: `e.preventDefault(); const files = e.dataTransfer.files`.
4. Проверь `file.type` и `file.size` (например до 5 МБ).
5. Подсвети зону классом на `dragenter`/`dragleave`.
6. Отправь через `FormData` и `fetch`.
errors:
- браузер открывает файл вместо загрузки: не вызван preventDefault на dragover и drop
- подсветка мигает: ставь события на зону, а не на детей
check:
- перетащи картинку, она появляется в списке

### предпросмотр-картинки-перед-загрузкой
name: JavaScript: превью картинки до загрузки
keys: image preview, предпросмотр картинки, URL.createObjectURL, FileReader, input file preview
desc: Выбранное фото показывается до отправки.
when: Пользователь выбирает аватар или фото товара.
steps:
1. `<input type="file" accept="image/*" id="f"><img id="p">`.
2. В `change`: `const file = f.files[0]; if(!file) return`.
3. Проверь `file.type.startsWith('image/')` и размер.
4. Покажи: `p.src = URL.createObjectURL(file)`.
5. После загрузки картинки: `p.onload = () => URL.revokeObjectURL(p.src)`.
6. Кнопка «Убрать»: `f.value=''`, `p.removeAttribute('src')`.
errors:
- утечка памяти: не освобождён URL, делай revokeObjectURL
- HEIC с iPhone не показывается: конвертируй или принимай JPG/PNG
check:
- выбери фото, превью видно сразу

### форма-в-telegram-через-бэкенд
name: JavaScript: заявка из формы в Telegram через свой бэкенд
keys: telegram bot форма, отправка в telegram, sendMessage, токен бота, заявка с сайта, backend
desc: Заявка с сайта приходит в Telegram, токен остаётся на сервере.
when: Нужна форма заявки без раскрытия токена.
steps:
1. В браузере: `fetch('/api/lead',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,phone})})`.
2. На сервере (Node) читай токен из `process.env.TG_TOKEN`, а `chat_id` из `.env`.
3. Проверь поля и длину, обрежь лишнее.
4. Серверный POST: `https://api.telegram.org/bot<TOKEN>/sendMessage` с `chat_id` и `text`.
5. Добавь лимит запросов и скрытое поле-ловушку против спама.
6. Токен никогда не вставляй в JS страницы или репозиторий.
errors:
- токен утёк: перевыпусти через @BotFather, `/revoke`
- chat_id неизвестен: напиши боту и открой `getUpdates`
check:
- форма даёт сообщение в чат, в Network нет токена

### переключатель-тёмной-темы
name: JavaScript: переключатель тёмной темы
keys: dark mode, тёмная тема, переключатель темы, prefers-color-scheme, data-theme, toggle
desc: Кнопка меняет тему и запоминает выбор.
when: Нужна тёмная тема на сайте.
steps:
1. В CSS задай переменные для `[data-theme="dark"]`.
2. При загрузке: `const t = localStorage.getItem('theme') || (matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')`.
3. `document.documentElement.dataset.theme = t`.
4. Кнопка переключает и сохраняет в `localStorage`.
5. Скрипт установи в `<head>`, до отрисовки.
6. Добавь `color-scheme` в CSS.
errors:
- мигает белым при загрузке: скрипт стоит в конце body
- тема не меняется: нет переменных в CSS на data-theme
check:
- перезагрузка не сбрасывает выбор

### модальное-окно-dialog
name: JavaScript: модальное окно через dialog
keys: modal, модальное окно, dialog, showModal, popup, закрыть по Esc
desc: Окно поверх страницы с Esc и затемнением.
when: Нужен попап с формой или картинкой.
steps:
1. `<dialog id="m"><form method="dialog"><button>Закрыть</button></form></dialog>`.
2. Открой: `m.showModal()`.
3. Закрытие по Esc работает само, закрытие по клику на фон: `if(e.target===m) m.close()`.
4. Фон стилизуй через `dialog::backdrop`.
5. Фокус вернётся на кнопку сам, но проверь.
6. Не давай прокручивать страницу: `body{overflow:hidden}` при открытии.
errors:
- окно не по центру: `margin:auto` сброшен глобальным CSS
- нет затемнения: открыто через `show()`, нужен `showModal()`
check:
- Esc закрывает, Tab не уходит за окно

### отмена-запроса-abortcontroller
name: JavaScript: отмена fetch через AbortController
keys: AbortController, отмена запроса, abort fetch, гонка запросов, signal, старый ответ
desc: Старый запрос отменяется, когда пользователь запросил новый.
when: В поиске или фильтре показываются устаревшие ответы.
steps:
1. Держи `let ctrl` вне обработчика.
2. В начале: `ctrl?.abort(); ctrl = new AbortController()`.
3. Передай `fetch(url,{signal:ctrl.signal})`.
4. В `catch`: `if(e.name==='AbortError') return`.
5. Для кнопки «Отмена» вызови `ctrl.abort()`.
errors:
- ошибки в консоли при каждой отмене: не игнорируется AbortError
- отмена не работает: signal не передан в fetch
check:
- в Network прошлые запросы помечены canceled

### анимация-появления-при-прокрутке
name: JavaScript: появление блоков при прокрутке
keys: reveal on scroll, анимация при скролле, IntersectionObserver, fade in, появление блоков
desc: Блоки плавно появляются, когда попадают в экран.
when: Нужен лёгкий эффект на лендинге.
steps:
1. CSS: `.reveal{opacity:0;transform:translateY(20px);transition:.6s}` и `.reveal.show{opacity:1;transform:none}`.
2. `const io = new IntersectionObserver((es)=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('show');io.unobserve(e.target)}}),{threshold:.15})`.
3. `document.querySelectorAll('.reveal').forEach(el=>io.observe(el))`.
4. Для `prefers-reduced-motion` отключай анимацию.
5. Не прячь контент без JS: добавь класс `js` на html.
errors:
- блок не появляется: threshold слишком большой для высокого блока
- прыжки вёрстки: анимируй только transform и opacity
check:
- при прокрутке блоки появляются один раз

### мобильное-меню-бургер
name: JavaScript: меню-бургер на телефоне
keys: бургер меню, мобильное меню, hamburger, toggle menu, aria-expanded, навигация
desc: Кнопка открывает и закрывает меню на узком экране.
when: Нужна навигация для мобильных.
steps:
1. `<button id="burger" aria-expanded="false" aria-controls="nav">`.
2. Меню `<nav id="nav" hidden>` или с классом.
3. Клик: `const open = nav.classList.toggle('open'); burger.setAttribute('aria-expanded', open)`.
4. Закрывай по клику на ссылку и по Esc.
5. На широком экране скрой кнопку через `@media (min-width: 768px)`.
6. Блокируй прокрутку фона при открытом меню.
errors:
- меню не закрывается после перехода: нет закрытия по клику ссылки
- кнопка не читается скринридером: нет aria-expanded
check:
- на 375px меню открывается и закрывается

### поделиться-через-web-share
name: JavaScript: кнопка «Поделиться» (Web Share)
keys: web share, navigator.share, поделиться, share button, шаринг ссылки
desc: Системное меню «Поделиться» на телефоне.
when: Нужно поделиться страницей в Telegram, Instagram и др.
steps:
1. Проверь `if(navigator.share)`, иначе покажи «Копировать ссылку».
2. В клике: `await navigator.share({title:document.title, text:'Смотри', url:location.href})`.
3. Вызывай только из клика пользователя.
4. Оберни в `try/catch`: отмена даёт `AbortError`.
5. Нужен HTTPS.
6. Запасной вариант: ссылка `https://t.me/share/url?url=...`.
errors:
- на десктопе нет меню: используй запасной вариант
- ошибка NotAllowed: вызов не из клика
check:
- на iPhone открывается системное меню

### параметры-в-адресе-urlsearchparams
name: JavaScript: читать и менять параметры URL
keys: URLSearchParams, query string, параметры адреса, фильтр в url, history.replaceState, utm
desc: Фильтры и поиск живут в адресе, ссылку можно отправить.
when: Нужен фильтр или сортировка с постоянной ссылкой.
steps:
1. Читай: `const p = new URLSearchParams(location.search); p.get('q')`.
2. Меняй: `p.set('sort','price')`.
3. Обнови адрес без перезагрузки: `history.replaceState(null,'', '?'+p)`.
4. Для шагов с кнопкой Назад используй `pushState`.
5. Значения кодируются сами, не склеивай строки вручную.
6. При загрузке применяй фильтры из адреса.
errors:
- в адресе кракозябры: склейка без encode, используй URLSearchParams
- кнопка Назад не работает: нужен pushState и событие popstate
check:
- скопируй ссылку и открой во вкладке: фильтр сохранён

### маска-ввода-телефона
name: JavaScript: маска для поля телефона
keys: маска телефона, input mask, форматирование при вводе, +998 маска, phone input
desc: Номер подставляется как +998 90 123 45 67.
when: Поле телефона принимает любой текст.
steps:
1. Поле `<input type="tel" inputmode="tel" autocomplete="tel">`.
2. В `input`: `let d = e.target.value.replace(/\D/g,'')`.
3. Убери ведущий `998` и обрежь до 9 цифр.
4. Собери: `+998 ${d.slice(0,2)} ${d.slice(2,5)} ${d.slice(5,7)} ${d.slice(7,9)}`, лишние пробелы убери `trim()`.
5. Разреши Backspace: не форматируй, если пользователь удаляет.
6. Проверяй готовность по 9 цифрам.
errors:
- курсор прыгает в конец: при правке в середине сохраняй позицию
- нельзя стереть +998: оставь префикс в плейсхолдере, не в значении
check:
- набери 901234567: получается +998 90 123 45 67

### вкладки-tabs-без-библиотек
name: JavaScript: вкладки (tabs) без библиотек
keys: tabs, вкладки, переключение вкладок, role tablist, accordion, aria-selected
desc: Переключаемые вкладки с доступностью.
when: Нужны вкладки в описании или тарифах.
steps:
1. Разметка: `role="tablist"`, кнопки `role="tab"`, панели `role="tabpanel"`.
2. Связи: `aria-controls` у вкладки, `aria-labelledby` у панели.
3. Клик: сними `aria-selected` у всех, поставь активной, переключи `hidden` у панелей.
4. Стрелки влево/вправо переключают соседние вкладки.
5. Активная вкладка имеет `tabindex="0"`, остальные `-1`.
6. Хэш в адресе сохраняет выбор.
errors:
- панели остаются видимы: hidden перекрыт CSS `display`
- Tab проходит по всем вкладкам: нет roving tabindex
check:
- стрелками можно листать вкладки

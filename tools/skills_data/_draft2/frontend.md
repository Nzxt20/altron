# область: фронтенд

### семантический-html-теги
name: Семантический HTML
keys: семантика, html теги, header main footer, section article, nav, h1 заголовки, div вместо button, семантическая вёрстка
desc: Правильные теги вместо div-ов: поисковик, скринридер и клавиатура понимают страницу сами.
when: Когда верстаешь страницу или ревьюишь чужую разметку.
steps:
1. Каркас: <header>, <nav>, <main> (один на страницу), <footer>.
2. Тематические блоки — <section> с заголовком, самостоятельные — <article>, боковые — <aside>.
3. Одна <h1>, дальше h2, h3 по порядку, без перепрыгивания уровней.
4. Действие — <button type="button">, переход — <a href>; не вешай click на div.
5. Список пунктов — <ul>/<ol>, данные — <table> с <th scope>.
errors:
- div с onclick вместо button: нет фокуса и Enter.
- Заголовки выбраны по размеру шрифта, а не по смыслу.
check:
- Включи VoiceOver (Cmd+F5): структура читается по заголовкам и регионам.
- Tab доходит до всех кнопок и ссылок.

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

### позиционирование-position-z-index
name: position и z-index
keys: position, absolute, relative, fixed, z-index, наложение, элемент поверх, позиционирование, top left
desc: Как ставить элемент поверх другого или привязать к углу.
when: Когда нужен бейдж на карточке, всплывашка или элемент закрыт другим.
steps:
1. Родителю position: relative — это «точка отсчёта».
2. Ребёнку position: absolute; top: 8px; right: 8px — бейдж в углу.
3. fixed — к окну (кнопка чата); sticky — прилипает при прокрутке.
4. Растянуть на всю родителя: position:absolute; inset: 0.
5. z-index работает только у позиционированных элементов (и flex/grid-детей).
errors:
- absolute без relative у родителя: улетает к краю страницы.
- z-index: 9999 везде: невозможно разобраться.
check:
- DevTools → Elements: отметь элемент, проверь его контекст наложения.
- Бейдж остаётся в углу при изменении ширины.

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

### каскад-и-специфичность-css
name: Каскад и специфичность CSS
keys: специфичность, каскад, важность селекторов, important, стиль не применяется, перебить стиль, @layer, селектор побеждает
desc: Как браузер выбирает, какой стиль победит, и как не воевать с !important.
when: Когда стиль «не применяется» или нужно перебить чужой.
steps:
1. Откройте DevTools → Styles: зачёркнутые правила проиграли, выше победитель.
2. Вес селектора: inline > #id > .class, [attr], :hover > тег. Правило ниже в файле выигрывает при равенстве.
3. Не поднимай вес: пиши плоские селекторы .card__title вместо div .card h3.title.
4. Порядок слоёв: @layer reset, base, components, utilities; — поздний слой сильнее.
5. :where(...) даёт нулевую специфичность для базовых стилей.
errors:
- Вложенность селекторов в 4–5 уровней.
- !important на каждом втором правиле.
check:
- В DevTools нужное правило не зачёркнуто.
- Новый класс перебивает старый без !important.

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

### css-transition-и-keyframes
name: CSS: transition и keyframes
keys: transition, анимация css, keyframes, @keyframes, плавный переход, animation, спиннер, появление блока
desc: Как сделать плавное изменение (transition) и повторяющуюся анимацию (keyframes).
when: Когда нужна плавность на hover или анимация загрузки.
steps:
1. Переход: transition: transform .2s ease-out, opacity .2s; свойства перечисляй, не all.
2. Анимируй transform и opacity — они идут на GPU без перерисовки.
3. Кадры: @keyframes spin { to { transform: rotate(360deg) } } .loader { animation: spin .8s linear infinite }.
4. Появление: @keyframes in { from { opacity:0; translate: 0 12px } }; animation: in .4s both.
errors:
- transition: all — анимирует лишнее и тормозит.
- Анимация width/top: дёргается.
check:
- DevTools → Performance: нет красных кадров во время анимации.
- Включишь «уменьшить движение»: всё статично.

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

### fetch-и-обработка-ошибок
name: fetch и обработка ошибок
keys: fetch, запрос на сервер, api запрос, response.ok, ошибка fetch, catch, json(), AbortController, таймаут запроса
desc: Как запросить данные и не пропустить ни HTTP-ошибку, ни обрыв сети.
when: Когда страница грузит данные с API.
steps:
1. const r = await fetch(url, { signal }); — сетевая ошибка бросает исключение.
2. Проверь: if (!r.ok) throw new Error(`HTTP ${r.status}`) — 404 и 500 сами не бросаются.
3. Данные: const data = await r.json().
4. POST: fetch(url, { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(obj) }).
5. Отмена и таймаут: signal: AbortSignal.timeout(8000) или AbortController для смены вкладки.
errors:
- Не проверен r.ok: страница показывает пустоту.
- Нет catch: белый экран.
check:
- Выключи сеть в DevTools (Offline): виден текст ошибки, не белый экран.
- Network: статус и тело ответа видны.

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

### события-js-и-делегирование
name: События и делегирование
keys: addEventListener, событие, click, делегирование событий, event.target, preventDefault, всплытие, closest
desc: Как навешивать обработчики и обрабатывать клики на динамических элементах.
when: Когда список меняется и клики по новым пунктам не работают.
steps:
1. el.addEventListener('click', e => { … }); не пиши onclick в HTML.
2. Делегирование: list.addEventListener('click', e => { const btn = e.target.closest('[data-id]'); if (!btn) return; … }).
3. Отмена перехода или отправки: e.preventDefault().
4. Остановка всплытия e.stopPropagation() — только если иначе никак.
errors:
- Обработчик на каждый из 500 элементов.
- e.target — вложенная иконка вместо кнопки: используй closest.
check:
- Добавь новый пункт: клик по нему сразу работает.
- DevTools → Elements → Event Listeners: один слушатель на список.

### debounce-и-throttle
name: debounce и throttle
keys: debounce, throttle, задержка ввода, поиск при вводе, ресайз, scroll, оптимизация событий, не дёргать запрос
desc: Два способа не вызывать функцию на каждое событие: подожди паузу или ограничь частоту.
when: Когда поиск шлёт запрос на каждую букву или scroll тормозит.
steps:
1. debounce — вызвать после паузы: function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms) } }.
2. Для поиска ставь 250–400 мс: input.addEventListener('input', debounce(search, 300)).
3. throttle — не чаще раза в N мс: для scroll и resize 100–200 мс.
4. Для анимаций используй requestAnimationFrame, не throttle.
errors:
- debounce создаётся заново при каждом рендере (в React) — не работает.
- Задержка 1 с: поиск кажется «мёртвым».
check:
- Введи 5 букв подряд: в Network один запрос.
- Scroll не даёт длинных задач в Performance.

### localstorage-и-sessionstorage
name: localStorage и sessionStorage
keys: localStorage, sessionStorage, сохранить в браузере, хранилище браузера, JSON.parse, куки, запомнить настройку, setItem
desc: Хранилище браузера для настроек и мелких данных.
when: Когда нужно запомнить тему, корзину, черновик формы.
steps:
1. Запись: localStorage.setItem('theme', 'dark'); чтение getItem('theme'); удаление removeItem.
2. Объекты через JSON: setItem('cart', JSON.stringify(obj)), JSON.parse(getItem('cart') ?? '[]').
3. sessionStorage живёт до закрытия вкладки; localStorage вечно.
4. Лимит около 5 МБ, всё синхронно: большие данные клади в IndexedDB.
5. Оборачивай в try/catch: в приватном режиме запись может бросить ошибку.
errors:
- JSON.parse(null) падает на пустом значении.
- Хранение чувствительных данных.
check:
- Перезагрузи страницу: настройка осталась.
- DevTools → Application → Local Storage: видишь ключи.

### валидация-формы-в-js
name: Валидация формы на клиенте
keys: валидация формы, проверка полей, required, pattern, setCustomValidity, ошибка поля, FormData, submit
desc: Проверка данных до отправки с понятными сообщениями.
when: Когда форма принимает неправильные данные или ошибки непонятны.
steps:
1. Сначала HTML: required, type="email", minlength, pattern, inputmode="numeric".
2. Слушай событие submit на форме, не click на кнопке: form.addEventListener('submit', e => { e.preventDefault(); … }).
3. Проверь: form.checkValidity(); сообщение — input.validationMessage или setCustomValidity('Введите 9 цифр').
4. Данные: const data = Object.fromEntries(new FormData(form)).
errors:
- Проверка только на клиенте: проверяй и на сервере.
- Ошибка показывается на каждый символ ещё до ввода.
check:
- Отправка пустой формы показывает ошибки у всех полей.
- Enter в поле отправляет форму.

### react-состояние-usestate
name: React: состояние useState
keys: useState, состояние react, стейт, обновить состояние, setState не обновляется, state в react, react 19 состояние
desc: Как хранить изменяемые данные компонента и обновлять их без багов.
when: Когда значение на экране не меняется или меняется «с опозданием».
steps:
1. const [count, setCount] = useState(0).
2. Обновляй от прошлого значения: setCount(c => c + 1), особенно несколько раз подряд.
3. Объекты и массивы не мутируй: setItems([...items, x]), setUser({ ...user, name }).
4. Держи состояние близко к месту использования; общее поднимай к ближайшему общему родителю.
errors:
- items.push(x); setItems(items): React не видит изменения.
- Читаешь состояние сразу после setX: старое значение до следующего рендера.
check:
- React DevTools → Components: значения state меняются как ожидаешь.
- Нет лишних useState для вычисляемого.

### react-useeffect-и-его-ошибки
name: React: useEffect и ошибки
keys: useEffect, эффект, бесконечный цикл, зависимости useEffect, cleanup, запрос в эффекте, эффект вызывается дважды, react эффекты
desc: Когда эффект нужен, как писать зависимости и очистку.
when: Когда компонент зацикливается, делает двойные запросы или старые данные.
steps:
1. Эффект — только для связи с внешним миром: подписка, таймер, запрос, DOM API.
2. Зависимости: перечисляй всё, что эффект читает: useEffect(() => {…}, [id]).
3. Очистка: return () => { clearInterval(t) } — подписки, таймеры, слушатели.
4. Для запросов: AbortController в эффекте, abort() в cleanup.
5. В dev двойной вызов эффекта — это StrictMode, он проверяет очистку.
errors:
- Объект или функция создаются в рендере и стоят в зависимостях: бесконечный цикл.
- setState внутри эффекта без условия.
check:
- Смена id отменяет прошлый запрос.
- В Network нет дублирующих запросов в production-сборке.

### react-списки-и-key
name: React: списки и key
keys: key в react, список в react, map, warning key, уникальный ключ, потеря ввода в списке, рендер списка
desc: Как выводить массивы так, чтобы React не путал элементы.
when: Когда пишут «Each child should have a unique key» или поля сбрасываются.
steps:
1. items.map(i => <Item key={i.id} {...i} />).
2. Ключ — стабильный уникальный id из данных, не индекс (если список меняется).
3. Ключ ставь на ближайший элемент внутри map, а не в дочернем компоненте.
4. Индекс допустим только для статичного списка без сортировки и удаления.
5. Смена key заставляет React пересоздать компонент: так сбрасывают форму.
errors:
- key={Math.random()}: всё пересоздаётся при каждом рендере.
- key на фрагменте <> вместо <Fragment key>.
- Индекс при удалении: введённый текст «переезжает» в соседнюю строку.
check:
- В Console нет предупреждения о key.
- Удали элемент из середины: состояния остальных на месте.

### react-19-формы-и-actions
name: React 19: формы и actions
keys: react 19 форма, useActionState, useFormStatus, action в форме, useOptimistic, форма react, server actions, pending
desc: В React 19 форма отправляется через action, а состояние отправки даёт хук.
when: Когда делаешь форму в React 19 без ручных onSubmit и loading.
steps:
1. <form action={submit}> — функция получает FormData: async function submit(fd) { const name = fd.get('name') }.
2. Ошибка и ожидание: const [state, formAction, isPending] = useActionState(fn, null).
3. Кнопка внутри формы: const { pending } = useFormStatus(); <button disabled={pending}>.
4. Мгновенный отклик: useOptimistic(list, (s, item) => [...s, item]).
errors:
- useFormStatus вызван в том же компоненте, где <form>: нужен дочерний.
- Поля без name: FormData пустой.
check:
- При отправке кнопка блокируется, после ответа форма сбрасывается.
- Ошибка отображается из state.

### react-контекст
name: React: контекст
keys: useContext, context, createContext, провайдер, глобальное состояние, пробрасывание props, prop drilling, тема в react
desc: Способ передать данные вглубь дерева без пробрасывания props.
when: Когда одно значение (тема, пользователь, язык) нужно многим компонентам.
steps:
1. const ThemeCtx = createContext('light').
2. Оберни: <ThemeCtx value={theme}>…</ThemeCtx> (в React 19 .Provider не нужен).
3. Читай: const theme = useContext(ThemeCtx) (или use(ThemeCtx) в React 19).
4. Объект в value создавай через useMemo, иначе все потребители перерисуются.
5. Разделяй контексты: данные отдельно, функции-обновления отдельно.
errors:
- Один огромный контекст на всё приложение.
- value={{ a, b }} создаётся каждый рендер.
- Использование вне провайдера: получаешь значение по умолчанию.
check:
- React DevTools Profiler: потребители не перерисовываются зря.
- Значение доступно в глубине дерева.

### react-мемоизация-и-react-compiler
name: React: мемоизация
keys: useMemo, useCallback, React.memo, лишние рендеры, react compiler, медленный рендер, мемоизация react, profiler
desc: Когда мемоизировать, а когда React 19 с компилятором делает это сам.
when: Когда компонент тормозит или перерисовывается без причины.
steps:
1. Измерь сначала: React DevTools → Profiler → Record; ищи компоненты с долгим временем.
2. Дорогой расчёт: const sorted = useMemo(() => sort(items), [items]).
3. Колбэк в мемо-компонент: useCallback(fn, [deps]) вместе с React.memo(Child).
4. React Compiler (стабилен с React 19, подключается плагином Babel/Vite) мемоизирует автоматически; ручные хуки обычно не нужны.
errors:
- useMemo на каждом значении: код сложнее, быстрее не становится.
- Пустой массив зависимостей и устаревшие данные.
check:
- Profiler показывает меньше рендеров после правки.
- Результат тот же, что без мемоизации.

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

### react-загрузка-данных-suspense
name: React: загрузка данных
keys: загрузка данных react, use, Suspense, TanStack Query, useQuery, кэш запросов, loading состояние, react запрос
desc: Как грузить данные без useEffect-спагетти: кэш, повторы, состояния.
when: Когда пишешь запрос в компоненте.
steps:
1. Для приложений бери TanStack Query: const { data, isPending, error } = useQuery({ queryKey: ['items', id], queryFn: () => getItem(id) }).
2. Ключ queryKey включает все параметры: смена id даёт новый запрос.
3. Изменения: useMutation + queryClient.invalidateQueries({ queryKey: ['items'] }).
4. React 19: use(promise) читает промис, а <Suspense fallback={<Skeleton/>}> показывает загрузку; промис создавай вне рендера (кэш/родитель).
errors:
- Промис создаётся прямо в рендере: бесконечный цикл с use().
- Нет состояния ошибки.
check:
- Переход туда-обратно не перезагружает данные в первую секунду.
- Offline показывает ошибку и кнопку повтора.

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

### typescript-основы-для-фронта
name: TypeScript: основы для фронта
keys: typescript, типы, interface, type, any, unknown, типизация props, tsconfig strict, ts ошибка
desc: Минимум TypeScript, который закрывает 90% задач на фронте.
when: Когда переходишь с JS на TS или видишь красные подчёркивания.
steps:
1. Включи strict: true в tsconfig.json.
2. Объект: type User = { id: number; name: string; email?: string }.
3. Props: type Props = { user: User; onSelect: (id: number) => void }; function Card({ user }: Props).
4. Объединение: type Status = 'idle' | 'loading' | 'error'.
5. Ответ API: unknown вместо any и проверка, либо схема zod: UserSchema.parse(data).
6. Дженерики для хуков: useState<User | null>(null).
errors:
- any везде: TS ничего не проверяет.
- as User для приведения чужих данных: ошибка уедет в рантайм.
- Забыли проверить null до использования.
check:
- npx tsc --noEmit проходит без ошибок.
- Нет any в публичных типах.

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

### сборка-vite-проект
name: Vite: проект и сборка
keys: vite, создать проект, npm create vite, vite build, dev server, env переменные, alias, сборщик
desc: Быстрый запуск фронтенд-проекта и настройка сборки.
when: Когда начинаешь новый React-проект или собираешь сайт.
steps:
1. Создай: npm create vite@latest my-app -- --template react-ts; cd my-app; npm i.
2. Запуск: npm run dev (по умолчанию http://localhost:5173); сборка: npm run build; проверка: npm run preview.
3. Переменные окружения только с префиксом VITE_: import.meta.env.VITE_API_URL из файла .env.
4. Псевдонимы: resolve.alias { '@': '/src' } в vite.config.ts.
errors:
- Ключи API в VITE_-переменных: они попадают в браузер.
- Пути /assets ломаются на подпути хоста: настрой base: '/repo/'.
check:
- npm run build проходит без ошибок, папка dist/ создана.
- npm run preview открывает сайт как в продакшене.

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

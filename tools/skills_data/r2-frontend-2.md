# область: фронтенд

### typescript-основы
name: TypeScript: основы и когда нужен
keys: typescript, ts, типы, interface, type, tsc, строгая типизация, any
desc: Типы, которые ловят ошибки до запуска.
when: Проект больше пары файлов или работает команда.
steps:
1. Vite: `npm create vite@latest app -- --template react-ts`; или `npm i -D typescript` и `npx tsc --init`.
2. В tsconfig: `"strict": true`.
3. Типы: `let n: number`, `string[]`, `{ id: number; name?: string }`; `interface User { id: number; name: string }`; `'on' | 'off'`.
4. Функции: `function add(a: number, b: number): number`.
5. Вместо `any` бери `unknown` и сужай: `if (typeof x === 'string')`.
6. Данные API проверяй Zod: `z.object({ id: z.number() }).parse(data)`.
errors:
- `any` везде: типизация бесполезна.
- `as X` для заглушения: исправь причину.
check:
- `npx tsc --noEmit` без ошибок.
- Редактор подчёркивает неверный тип аргумента.

### react-компонент-и-props
name: React: компонент и props
keys: react, компонент, props, jsx, children, функциональный компонент, передать данные
desc: Переиспользуемый кусок интерфейса с параметрами.
when: Начинаешь делать интерфейс на React.
steps:
1. Компонент — функция с большой буквы: `function Card({ title, price }) { return <div>{title}: {price}</div>; }`.
2. Использование: `<Card title="Монтаж" price={100} />`.
3. Строки в кавычках, всё остальное в `{}`.
4. Вложенное: `props.children`; `<Card><p>Текст</p></Card>`.
5. Props только читаем, не меняем.
6. Класс в JSX — `className`, `for` — `htmlFor`; один корневой элемент или `<>...</>`.
7. Один компонент = одна задача, 50–100 строк.
errors:
- Имя с маленькой буквы: React считает его HTML-тегом.
- Мутация props: передавай новое значение через состояние родителя.
check:
- Компонент работает с разными props без правок внутри.

### react-usestate
name: React: состояние useState
keys: usestate, состояние, hooks, state, setState, счётчик, react hooks
desc: Данные, при изменении которых интерфейс обновляется.
when: Нужен счётчик, переключатель, поле ввода.
steps:
1. `const [count, setCount] = useState(0);`.
2. Обновление: `setCount(count + 1)`; от предыдущего — `setCount(c => c + 1)`.
3. Объекты и массивы не мутируй: `setItems([...items, x])`, `setUser({...user, name})`.
4. Хуки вызывай только на верхнем уровне компонента.
5. Состояние поднимай к ближайшему общему родителю.
6. Производные данные считай при рендере, не храни копию в state.
errors:
- `items.push(x); setItems(items)`: React не видит изменения, делай копию.
- Чтение state сразу после set: он обновится на следующем рендере.
check:
- Интерфейс обновляется сразу после действия.

### react-useeffect-и-ошибки
name: useEffect и типичные ошибки
keys: useeffect, эффект, зависимости, бесконечный цикл, cleanup, react побочные эффекты
desc: Побочные действия (подписки, запросы) без циклов и утечек.
when: Нужно что-то сделать после рендера.
steps:
1. `useEffect(() => { ...; return () => cleanup(); }, [dep1, dep2]);`.
2. `[]` — один раз при появлении; без массива — после каждого рендера.
3. Указывай все используемые значения в зависимостях.
4. Очистка: `clearInterval`, `removeEventListener`, `controller.abort()`.
5. Не нужен для вычислений из props и обработчиков кликов — делай прямо.
6. Данные с сервера лучше через TanStack Query или `use` в Next.
errors:
- Объект или функция в зависимостях создаются заново: бесконечный цикл, вынеси или `useCallback`.
- Нет cleanup: двойные подписки (в dev StrictMode вызывает эффект дважды, это норма).
check:
- Нет предупреждений `exhaustive-deps`, нет лишних запросов в Network.

### react-списки-и-key
name: React: списки и key
keys: key, список react, map, рендер списка, warning key, уникальный ключ
desc: Правильный вывод списков.
when: Рисуешь массив карточек, строк.
steps:
1. `{items.map(i => <Item key={i.id} {...i} />)}`.
2. `key` на корневом элементе внутри map: стабильный id из данных; новому элементу дай `crypto.randomUUID()`.
3. Индекс как key только для статичного списка.
4. Фильтр и сортировка до map: `[...items].filter(...).sort(...)` (не мутируй `items`).
5. Фрагмент: `<Fragment key={i.id}>`.
6. Пусто: `items.length ? ... : <p>Пусто</p>`.
errors:
- `key={Math.random()}`: всё пересоздаётся, теряется фокус.
- `key` на внутреннем div вместо компонента в map: warning остаётся.
check:
- В консоли нет предупреждения про key.
- Удаление элемента не сдвигает состояние соседних.

### react-формы
name: React: формы
keys: react форма, controlled input, onChange, react-hook-form, value, onSubmit
desc: Управляемые поля и отправка формы.
when: Нужна форма с проверкой.
steps:
1. `<input value={name} onChange={e => setName(e.target.value)} />`.
2. Несколько полей: `setForm({...form, [e.target.name]: e.target.value})`.
3. `<form onSubmit={e => { e.preventDefault(); send(form); }}>`; или `Object.fromEntries(new FormData(e.currentTarget))`.
4. React 19: `<form action={fn}>` и `useActionState`.
5. Большие формы: `useForm({ resolver: zodResolver(schema) })` (react-hook-form + @hookform/resolvers).
6. `<label htmlFor>`, `disabled={loading}` на кнопке.
errors:
- `value` без `onChange`: поле заблокировано.
- `value={undefined}`, потом строка: warning; начинай с `''`.
check:
- Ввод работает, отправка один раз.
- Ошибки видны под полем.

### react-контекст
name: React: контекст
keys: context, usecontext, createcontext, provider, глобальное состояние, prop drilling, тема
desc: Передача данных вглубь дерева без цепочки props.
when: Тема, пользователь, язык нужны многим компонентам.
steps:
1. `const ThemeCtx = createContext<Theme | null>(null);`.
2. Провайдер над деревом: `<ThemeCtx.Provider value={v}>` (в React 19 можно `<ThemeCtx value={v}>`).
3. Чтение: `useContext(ThemeCtx)` (в 19 ещё `use(ThemeCtx)`).
4. Хук `useTheme()` бросает ошибку, если контекст `null`.
5. `value` мемоизируй: `useMemo(() => ({theme, setTheme}), [theme])`.
6. Быстро меняющееся (ввод, анимации) не клади; сложное состояние: Zustand или Redux Toolkit.
errors:
- Один огромный контекст: всё перерисовывается, дроби.
- Объект в `value` без `useMemo`: лишние рендеры.
check:
- Меняется значение, обновляются только зависящие компоненты.
- Вне провайдера хук даёт понятную ошибку.

### react-загрузка-данных
name: React: загрузка данных
keys: react fetch, загрузка данных, tanstack query, react query, loading, error state, swr
desc: Загрузка с состояниями «грузится / ошибка / данные».
when: Компонент берёт данные с API.
steps:
1. Лучше библиотека: `npm i @tanstack/react-query`, `const { data, isLoading, error } = useQuery({ queryKey:['items'], queryFn })`.
2. Покажи 3 состояния: скелетон, сообщение с кнопкой «Повторить», данные.
3. Без библиотеки: `useEffect` + `fetch` + `AbortController` в cleanup.
4. Ключ запроса включает параметры: `['item', id]`.
5. Мутации (POST): `useMutation` и обновление кэша.
6. В Next.js грузи на сервере в серверном компоненте.
errors:
- Гонка запросов: старый ответ перезаписывает новый, отмени предыдущий.
- Ошибка не показана: пустой экран.
check:
- Без сети виден понятный текст, повтор работает.

### react-мемоизация
name: Мемоизация в React: когда нужна
keys: usememo, usecallback, react.memo, производительность react, лишние рендеры, react compiler
desc: Ускорение только там, где есть реальная медленность.
when: Интерфейс тормозит при вводе или скролле.
steps:
1. Сначала измерь: React DevTools → Profiler → Record; включи «Highlight updates».
2. `React.memo(Component)` пропускает рендер при тех же props.
3. `useMemo(() => heavy(data), [data])` для тяжёлых вычислений.
4. `useCallback` для функции, идущей в memo-компонент.
5. Проще: состояние ближе к месту, дроби компонент, `react-window` для длинных списков; тяжёлый ввод: `useDeferredValue`.
6. React Compiler (`babel-plugin-react-compiler`) мемоизирует сам: проверь в проекте.
errors:
- `memo` везде: код сложнее, выигрыша нет.
- Новые объекты и функции в props ломают memo: стабилизируй.
check:
- Profiler показывает меньше рендеров или ms.
- Отзывчивость ввода заметно лучше.

### next-app-router-маршруты
name: Next.js: маршруты App Router
keys: next.js, app router, маршруты, page.tsx, layout.tsx, dynamic route, [slug], loading.tsx
desc: Страницы и вложенные макеты через структуру папок.
when: Делаешь сайт на Next.js.
steps:
1. `npx create-next-app@latest`.
2. `app/about/page.tsx` → `/about`; общий каркас `app/layout.tsx` с `{children}`.
3. Динамический: `app/blog/[slug]/page.tsx`; в Next 15+ `params` это Promise: `const { slug } = await params`.
4. Служебные: `loading.tsx`, `error.tsx` (`'use client'`), `not-found.tsx`.
5. `<Link href="/about">`, `<Image>`; группа без URL `(marketing)`.
6. API: `app/api/hello/route.ts` с `export async function GET()`.
errors:
- Обычный `<a>` вместо Link: перезагрузка страницы.
- Файл назван не `page.tsx`: маршрута нет.
check:
- `npm run dev`: страница открывается по адресу папки.
- `npm run build` проходит без ошибок.

### next-server-и-client-components
name: Server и Client компоненты в Next.js
keys: server components, client components, use client, rsc, серверные компоненты, next hydration
desc: Что рендерится на сервере, что в браузере.
when: Next.js ругается на хуки или нужна интерактивность.
steps:
1. По умолчанию компоненты серверные: можно `async/await`, читать БД, секреты.
2. Интерактивность (useState, onClick, useEffect, window) — файл с `'use client'` первой строкой.
3. Держи client-компоненты маленькими и ближе к листьям.
4. Серверный компонент можно передать в клиентский как `children`.
5. Данные: `const data = await fetch(url, { next: { revalidate: 60 } })`.
6. Секреты (ключи API) только на сервере, на клиент уходят `NEXT_PUBLIC_*`.
errors:
- `useState` в серверном: добавь `'use client'`.
- Ключ в клиентском коде: он виден всем.
check:
- Сборка `npm run build` проходит, в Network нет лишнего JS.

### метаданные-в-next-js
name: Метаданные в Next.js
keys: metadata, generateMetadata, title, description, open graph, seo next, favicon
desc: Заголовок, описание и превью для страниц.
when: Настраиваешь SEO и превью ссылок.
steps:
1. В `layout.tsx`: `export const metadata = { title: { default: 'Сайт', template: '%s | Сайт' }, description: '...' }`.
2. Страница: свой `metadata` с уникальными title (до 60 знаков) и description (до 155).
3. Динамические: `export async function generateMetadata({ params })`.
4. OG: `openGraph: { title, description, images: ['/og.png'] }` (1200×630).
5. Иконка: файл `app/icon.png`; `app/sitemap.ts` и `robots.ts`.
6. Каноникал: `alternates: { canonical: '/about' }`.
errors:
- Одинаковый title везде: делай уникальным.
- Нет `metadataBase`: относительные OG-ссылки ломаются.
check:
- В View Source есть нужные `<title>` и og-теги.

### tailwind-основы
name: Tailwind CSS: основы
keys: tailwind, tailwindcss, утилиты, классы, utility-first, адаптив tailwind
desc: Быстрая вёрстка утилитными классами.
when: Хочешь верстать без отдельных CSS-файлов.
steps:
1. Подключение по инструкции Tailwind для Vite или Next (пакет `tailwindcss`, версию смотри в доке).
2. Классы в разметке: `<div class="flex items-center gap-4 p-6 rounded-xl bg-white shadow">`.
3. Адаптив с префиксом: `md:flex-row lg:grid-cols-3`; состояния `hover:bg-blue-600 focus-visible:ring`.
4. Тёмная тема: `dark:bg-zinc-900`.
5. Произвольно: `w-[420px]`.
6. Повторы выноси в компонент, а не в `@apply`.
7. Цвета и отступы настраивай темой, не вразнобой.
errors:
- Склейка классов из строк `'bg-' + color`: Tailwind их не увидит, пиши полные.
- Портянки классов: выделяй компонент.
check:
- Кнопки и карточки выглядят одинаково по всему сайту.

### vite-сборка-проекта
name: Vite: сборка проекта
keys: vite, сборщик, npm create vite, dev server, build, bundler, hmr
desc: Быстрый dev-сервер и сборка фронтенда.
when: Нужен проект на React/Vue/JS без Next.
steps:
1. `npm create vite@latest my-app` → шаблон `react-ts` или `vanilla`.
2. `cd my-app && npm i && npm run dev` — сервер на `localhost:5173`.
3. `npm run build` создаёт папку `dist`; `npm run preview` проверит сборку.
4. Переменные: `.env` с префиксом `VITE_`, читай `import.meta.env.VITE_API_URL`.
5. Прокси к API: `server.proxy` в `vite.config.ts`.
6. Алиас `@` для путей через `resolve.alias`.
7. Статику клади в `public/`.
errors:
- Переменная без `VITE_` не видна: добавь префикс.
- Пути при деплое в подпапку: задай `base: '/repo/'`.
check:
- `npm run build` завершается без ошибок, `dist` открывается через preview.

### devtools-отладка-вёрстки
name: DevTools: вёрстка, Network, Lighthouse
keys: devtools, инспектор, network, performance, lighthouse, отладка вёрстки, console, chrome devtools
desc: Находить причину бага в браузере за минуты.
when: Не пойму, почему «поехала» вёрстка или медленно.
steps:
1. Открой: `Cmd+Option+I` (Chrome) или `Cmd+Option+C` (Safari/инспектор).
2. Elements: ПКМ → Inspect; смотри Styles и Computed, боксовую схему; можно править значения на лету.
3. Подсвети flex/grid: значок рядом с `display`.
4. Device toolbar (`Cmd+Shift+M`): размеры телефона.
5. Network: фильтр Img/JS, колонки Size/Time, галочка Disable cache, Slow 4G.
6. Performance: запись → ищи долгие задачи; Lighthouse: Performance, Accessibility, SEO.
7. Console: ошибки красным, `$0` — выбранный элемент.
errors:
- Тестируешь с кэшем: включи Disable cache.
- Только в Chrome: проверь Safari.
check:
- Найден конкретный элемент и правило, из-за которого баг.

### оптимизация-загрузки-фронтенда
name: Оптимизация загрузки сайта
keys: оптимизация, скорость загрузки, бандл, code splitting, lazy, сжатие, lighthouse perf, вес страницы
desc: Меньше вес и быстрее первый экран.
when: Сайт грузится дольше 3 секунд.
steps:
1. Картинки: webp/avif, нужный размер, `loading="lazy"` ниже сгиба — обычно главный выигрыш.
2. Шрифты: woff2, 2 начертания, `font-display: swap`.
3. JS: смотри размер бандла (`npx vite-bundle-visualizer`), убери тяжёлые библиотеки.
4. Code splitting: `React.lazy(() => import('./Chart'))` + `<Suspense>`.
5. Скрипты с `defer`; сторонние виджеты грузи позже.
6. Включи gzip/brotli (на Vercel/Netlify по умолчанию) и кэш статики.
7. Измеряй Lighthouse до и после.
errors:
- Подключена вся библиотека ради одной функции: импортируй точечно.
- Видео с автозапуском на первом экране: ставь постер.
check:
- Первый экран меньше 1 МБ, LCP до 2.5 с.

### кроссбраузерность-и-safari
name: Кроссбраузерность и Safari
keys: safari, кроссбраузерность, ios safari, webkit, префиксы, caniuse, 100vh, совместимость
desc: Вёрстка, которая одинаково работает в Chrome, Safari и Firefox.
when: На iPhone или Mac в Safari что-то не так.
steps:
1. Проверяй фичи на caniuse.com перед использованием.
2. Safari: `100dvh` вместо `100vh`, `-webkit-backdrop-filter` для blur, `inputmode`.
3. Поля ввода не меньше 16 px: иначе iOS приближает страницу.
4. Даты: `new Date('2026-12-21')` формат ISO; `'2026-12-21 10:00'` Safari не любит.
5. `gap` во flex, `aspect-ratio`, `:has()` поддерживаются в современных, на старых — запасной вариант.
6. Запасное значение: сначала старое свойство, потом новое.
7. Автопрефиксы: `autoprefixer` (в Vite/Next/Tailwind уже есть).
errors:
- Только Chrome при разработке: открой в Safari и Firefox до сдачи.
- Скролл-эффекты на iOS: проверяй на реальном iPhone.
check:
- Страница выглядит одинаково в Chrome, Safari и Firefox.

### деплой-фронтенда-бесплатно
name: Деплой фронтенда: Vercel, Netlify, GitHub Pages
keys: деплой, vercel, netlify, github pages, хостинг сайта бесплатно, опубликовать сайт, домен
desc: Сайт в сети по ссылке с бесплатным тарифом.
when: Готов проект и нужен публичный адрес.
steps:
1. Залей код в GitHub.
2. Vercel или Netlify → Import project: build `npm run build`, папка `dist` (Vite) или авто для Next. Push = новая версия. CLI: `npx vercel --prod`.
3. GitHub Pages: Vite `base: '/repo-name/'`, Settings → Pages → Source: GitHub Actions.
4. Переменные в настройках платформы (у Vite с префиксом `VITE_`), не в git.
5. Домен: добавь в платформе, у регистратора `CNAME` для www или `A` для корня.
6. HTTPS выдаётся сам.
errors:
- 404 при обновлении SPA: Netlify `public/_redirects` строка `/* /index.html 200`, Vercel rewrites на `/`.
- Секреты в git: удали и смени ключ.
check:
- Ссылка открывается по HTTPS.
- Push обновляет сайт.

### найди-ошибку-8-багов-вёрстки
name: 8 частых багов вёрстки и починка
keys: баги вёрстки, не работает css, горизонтальный скролл, сломалась вёрстка, отладка css, типичные ошибки
desc: Быстрая диагностика популярных поломок.
when: Вёрстка ведёт себя странно.
steps:
1. Горизонтальный скролл: найди широкий элемент, `* { outline: 1px solid red }`; поставь `max-width: 100%`.
2. Картинка растянута: `object-fit: cover` и `aspect-ratio`.
3. Элемент не центруется: нужен flex на родителе с высотой.
4. Текст вылез из flex: `min-width: 0`, `overflow-wrap: anywhere`.
5. Липкая шапка не липнет: у предка `overflow` не `visible`.
6. z-index не работает: нет `position` или другой контекст наложения.
7. Margin схлопывается: `display: flow-root` или `padding`.
8. Высота `100vh` на iPhone: используй `100dvh`.
errors:
- Лечение `!important`: ищи причину в DevTools.
- Фиксированная ширина в px: переходи на %, rem, max-width.
check:
- Баг исчез на 390, 768 и 1440 px.

### чек-лист-сдачи-вёрстки
name: Чек-лист перед сдачей вёрстки
keys: чек-лист вёрстки, сдача вёрстки, проверка сайта, перед релизом, qa сайта, приёмка
desc: Проверка, что работа готова к показу клиенту.
when: Вёрстка закончена, перед отправкой.
steps:
1. Сверка с макетом на 1440 и 390 px: отступы, шрифты, цвета.
2. Нет горизонтального скролла на 320–1920.
3. Все ссылки и кнопки работают; формы отправляются; есть 404.
4. Hover, focus, disabled у всех интерактивных.
5. Картинки с `alt`, `width/height`, сжаты; favicon, title, description, og.
6. Таб-навигация, контраст 4.5:1, Lighthouse Accessibility от 90.
7. Проверка в Chrome, Safari, Firefox и на реальном телефоне; консоль без ошибок.
errors:
- Проверка только на своём ноутбуке: пройди телефоны.
- Тестовый текст и lorem ipsum остались: поищи по проекту.
check:
- Lighthouse от 90 по всем четырём разделам, консоль чистая.

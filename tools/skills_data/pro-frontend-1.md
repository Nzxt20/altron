# область: фронтенд продвинутый

### анимация-только-transform-и-opacity
name: Плавная анимация: transform, opacity, will-change
keys: плавная анимация, тормозит анимация, лагает, transform, opacity, will-change, compositor, 60 fps, jank
desc: Анимируй только свойства, которые идут на GPU, и не плоди will-change.
when: Анимация на сайте дёргается или греет телефон.
steps:
1. Двигай через transform: translate/scale/rotate, прозрачность — opacity. Не анимируй width, height, top, left, margin.
2. Тень тяжёлая: анимируй opacity псевдоэлемента с готовой тенью.
3. will-change: transform ставь только на элемент прямо перед анимацией (по :hover родителя), потом убирай.
4. Не вешай will-change на десятки элементов: каждый берёт видеопамять.
errors:
- will-change: all на всём подряд.
- height в аккордеоне: бери grid-template-rows 0fr→1fr.
check:
- DevTools → Performance: в кадрах анимации нет фиолетового Layout и зелёного Paint.
- Rendering → Paint flashing не мигает.

### easing-cubic-bezier-и-linear
name: Кривые easing: cubic-bezier и linear()
keys: easing, cubic-bezier, плавность, пружина в css, linear(), ease-out, кривая анимации, spring css
desc: Подбор кривой и времени, чтобы интерфейс ощущался живым, а не вялым.
when: Анимация выглядит механической или слишком медленной.
steps:
1. Появление и реакция на клик — ease-out; уход — ease-in; перемещение по экрану — ease-in-out.
2. Времена: hover 100–150 мс, меню и тултип 150–200, модалка 200–300, большие переходы до 500.
3. Выразительный выезд: cubic-bezier(0.22, 1, 0.36, 1) (easeOutQuint) или (0.16, 1, 0.3, 1).
4. Лёгкий «отскок»: cubic-bezier(0.34, 1.56, 0.64, 1).
errors:
- Стандартный linear на движении: выглядит как робот.
- Больше 400 мс на частые действия.
check:
- Редактор кривой в DevTools (значок рядом с easing) показывает нужную форму.
- Повтори анимацию 10 раз подряд: не раздражает.

### prefers-reduced-motion-правила
name: prefers-reduced-motion: уважай настройку
keys: reduced motion, уменьшить движение, отключить анимации, укачивает, prefers-reduced-motion, motion-reduce
desc: Для людей с вестибулярными проблемами замени движение на мягкое появление.
when: Делаешь параллакс, большие сдвиги, автоплей-анимации.
steps:
1. CSS: @media (prefers-reduced-motion: reduce) { … } — убери сдвиги, масштаб, параллакс и вращение.
2. Оставь fade и смену цвета: они безопасны.
3. Если нужен общий сброс — animation-duration: 0.01ms и transition-duration: 0.01ms, не none: событие animationend всё равно сработает.
4. Tailwind: motion-safe:animate-bounce или motion-reduce:transition-none.
errors:
- Отключить анимацию, но оставить автопрокрутку и видео-фон.
- Проверять только у себя.
check:
- Mac: Системные настройки → Универсальный доступ → Монитор → Уменьшить движение.
- DevTools → Rendering → Emulate prefers-reduced-motion.

### view-transitions-между-страницами
name: View Transitions между страницами сайта
keys: view transitions, переход между страницами, плавный переход страниц, @view-transition, mpa переходы
desc: Плавный переход между обычными страницами без SPA и библиотек.
when: Многостраничный сайт, нужен переход как в приложении.
steps:
1. На обеих страницах (один origin) добавь в CSS: @view-transition { navigation: auto; }
2. По умолчанию будет кроссфейд 0,25 с.
3. Общий элемент: у карточки и у заголовка на новой странице одинаковое view-transition-name: hero (уникальное в рамках страницы).
4. Настрой: ::view-transition-old(root), ::view-transition-new(root) { animation-duration: 0.3s; }
errors:
- Одинаковое view-transition-name у нескольких элементов: переход отменяется.
- Страницы на разных доменах: не работает.
check:
- Клик по ссылке даёт кроссфейд, общая картинка перелетает.
- В DevTools → Animations можно замедлить 10%.

### view-transitions-в-spa-startviewtransition
name: View Transitions API в SPA и React
keys: startViewTransition, view transition, анимация смены состояния, ::view-transition-group, shared element, переход элемента
desc: Браузер сам снимает «до» и «после» и анимирует разницу между ними.
when: Смена вкладки, темы, списка или маршрута должна быть плавной без ручной анимации.
steps:
1. Оберни обновление DOM: document.startViewTransition(() => update()).
2. В React состояние внутри колбэка обновляй через flushSync(() => setState(…)).
3. Проверь поддержку: if (!document.startViewTransition) { update(); return }.
4. Плавающему элементу дай view-transition-name; для списков — динамическое имя item-${id} через style.
errors:
- Одинаковые имена на двух элементах: транзиция падает.
- Долгий колбэк: страница замирает.
check:
- transition.finished резолвится; ready даёт момент старта.
- В DevTools нет ошибок про duplicate name.

### scroll-driven-анимации-css
name: Scroll-driven анимации на чистом CSS
keys: анимация при скролле, scroll-driven, animation-timeline, scroll(), view(), прогресс-бар чтения, animation-range, полоска прогресса при прокрутке
desc: Анимация привязана к прокрутке без JS и без IntersectionObserver.
when: Нужны прогресс чтения, появление блоков при скролле, параллакс.
steps:
1. Прогресс страницы: animation-timeline: scroll(root block) и keyframes от scale: 0 1 до 1 1 с transform-origin: 0 50%.
2. Появление блока: animation-timeline: view(); animation-range: entry 0% cover 40%.
3. Пиши animation-timeline ПОСЛЕ shorthand animation: он его сбрасывает.
4. Ставь animation-fill-mode: both и animation-timing-function: linear.
errors:
- Ждёшь секунды от animation-duration: здесь длительность — путь скролла.
- Скрыл элемент по умолчанию: без поддержки он невидим.
check:
- Прокрути вверх и вниз: анимация идёт обратно.
- В Firefox блок виден без анимации.

### flip-анимация-перестановки
name: FLIP: анимация перестановки элементов
keys: flip, анимация списка, перестановка элементов, анимировать изменение раскладки, getBoundingClientRect
desc: Приём First-Last-Invert-Play: плавно двигает элемент туда, куда его бросила вёрстка.
when: Список сортируется, карточка раскрывается, а менять width/top нельзя (лаги).
steps:
1. First: до изменения сними rect = el.getBoundingClientRect().
2. Измени DOM или классы; Last: снимок rect2 после.
3. Invert: dx = rect.left − rect2.left, dy = rect.top − rect2.top.
4. Play: el.animate([{transform: `translate(${dx}px,${dy}px)`}, {transform: 'none'}], {duration: 250, easing: 'cubic-bezier(.22,1,.36,1)'}).
errors:
- Читать rect после каждого элемента по очереди: layout thrashing; сначала все чтения, потом все записи.
- Забыть отменить прошлую анимацию при быстром повторе.
check:
- Элемент не прыгает в первом кадре.
- Performance: нет Layout во время анимации.

### tailwind-v4-тема-через-css-theme
name: Tailwind v4: конфиг через @theme
keys: tailwind v4, @theme, tailwind.config, свои цвета tailwind, шрифт tailwind, @import tailwindcss, токены
desc: В v4 дизайн-токены живут в CSS, а не в tailwind.config.js.
when: Ставишь Tailwind v4 или переносишь токены со старого конфига.
steps:
1. В главном CSS: @import "tailwindcss";
2. Vite: npm i tailwindcss @tailwindcss/vite, плагин tailwindcss() в vite.config. Без PostCSS и content-списка.
3. Токены: @theme { --color-brand: oklch(0.65 0.2 250); --font-display: "Inter", sans-serif; --breakpoint-3xl: 120rem; }
4. Классы появляются сами: bg-brand, font-display, 3xl:flex.
errors:
- Класть токены вне @theme: утилиты не создадутся.
- Оставить @tailwind base/components/utilities от v3.
check:
- bg-brand в разметке даёт нужный цвет.
- В DevTools → Computed у элемента есть значение из токена.

### tailwind-адаптив-и-тёмная-тема
name: Tailwind: адаптив и тёмная тема
keys: tailwind адаптив, breakpoints, md:, dark:, тёмная тема tailwind, переключатель темы, @custom-variant
desc: Mobile-first префиксы и переключаемая вручную тёмная тема.
when: Нужна адаптивная вёрстка и кнопка светлая/тёмная.
steps:
1. Пиши сначала для телефона, потом sm: (640), md: (768), lg: (1024), xl: (1280), 2xl: (1536).
2. Диапазон: md:max-lg:hidden. Без префикса значит «от нуля».
3. По умолчанию dark: следует за системой (prefers-color-scheme).
4. Ручной переключатель v4: @custom-variant dark (&:where(.dark, .dark *)); и toggle класса dark на <html>.
errors:
- sm: считают «для телефона»: это от 640 px вверх.
- Класс dark ставят на body, а вариант ждёт его на html.
check:
- Перезагрузи при тёмной теме: нет белой вспышки.
- Ширина 375 и 1280: вёрстка не ломается.

### tailwind-group-peer-has
name: Tailwind: group, peer и has
keys: group-hover, peer, peer-checked, has, состояние родителя, стили по соседу, tailwind group
desc: Меняй стиль элемента по состоянию родителя или соседа без JS.
when: Карточка подсвечивает иконку при hover, поле показывает ошибку, чекбокс меняет подпись.
steps:
1. Родителю класс group, ребёнку group-hover:text-white.
2. Вложенные группы называй: group/card и group-hover/card:opacity-100.
3. Сосед: input с классом peer, следующий за ним элемент peer-checked:bg-blue-500 или peer-invalid:visible.
4. Peer работает только на соседях ПОСЛЕ peer в DOM.
5. Родитель по ребёнку: has-[:checked]:border-blue-500.
errors:
- Peer стоит после стилизуемого элемента: не сработает.
- Одно имя group на вложенные блоки: срабатывают оба.
check:
- Наведи на карточку: иконка меняется.
- Отметь чекбокс: подпись меняет цвет без JS.

### tailwind-свои-утилиты-и-компоненты
name: Tailwind: свои утилиты и компоненты
keys: @utility, @apply, tailwind компонент, cva, class-variance-authority, варианты кнопки, свой класс tailwind
desc: Как вынести повторяющийся набор классов без боли.
when: Одна и та же строка из 15 классов лежит в десяти местах.
steps:
1. Первый выбор — компонент React/Vue: <Button variant="primary" />, а не CSS-класс.
2. Варианты: cva("px-4 py-2 rounded-lg", {variants: {intent: {primary: "bg-brand text-white", ghost: "bg-transparent"}}}).
3. Слияние классов: cn = (...a) => twMerge(clsx(a)); поздний класс побеждает ранний.
4. Своя утилита в v4: @utility scrollbar-hidden { scrollbar-width: none; } — работает с hover:, md:.
errors:
- @apply на всё: теряешь смысл Tailwind.
- Конфликт p-4 и p-2 без twMerge: победит то, что ниже в CSS.
check:
- Новый вариант кнопки добавляется в одном месте.
- Динамические классы попадают в сборку.

### tailwind-как-не-утонуть-в-классах
name: Tailwind: как не утонуть в классах
keys: много классов, простыня классов, tailwind порядок, prettier tailwind, читаемость tailwind
desc: Правила, чтобы разметка с Tailwind оставалась читаемой в команде.
when: Строка className на 200 символов и никто не понимает, что в ней.
steps:
1. Поставь prettier-plugin-tailwindcss: npm i -D prettier prettier-plugin-tailwindcss; классы сортируются сами.
2. Повторяется 3 раза — вынеси в компонент, не в @apply.
3. Группируй по смыслу: раскладка → размеры → типографика → цвет → состояния.
4. Условные классы — через clsx и cn, не тернарники в строке.
errors:
- Копировать верстку между файлами вместо компонента.
- Длинные строки без сортировки: диффы нечитаемы.
check:
- Prettier на сохранении не меняет порядок второй раз.
- Любой компонент читается за 10 секунд.

### react-usetransition-долгие-обновления
name: React useTransition: интерфейс не зависает
keys: usetransition, starttransition, тормозит интерфейс, ввод лагает, isPending, приоритет обновления
desc: Помечает тяжёлое обновление как несрочное: ввод остаётся живым.
when: Переключение вкладки или фильтр рендерит тысячи узлов и ввод подвисает.
steps:
1. const [isPending, startTransition] = useTransition();
2. Срочное (текст в поле) ставь как обычно: setQuery(v).
3. Тяжёлое обёртывай: startTransition(() => setTab(next)).
4. isPending показывай как лёгкий спиннер или приглушение списка (opacity 0.6).
5. В React 19 в startTransition можно передать async-функцию: ждёт запрос.
errors:
- Оборачивать управляемое поле ввода: курсор прыгает.
- Ждать ускорения: transition не ускоряет рендер, а снимает блокировку.
check:
- В Profiler долгая задача >50 мс разбита, ввод не лагает.
- Быстрый клик по вкладкам: устаревшие рендеры отбрасываются.

### react-usedeferredvalue-поиск
name: React useDeferredValue для поиска и фильтра
keys: usedeferredvalue, отложенное значение, поиск лагает, debounce в react, фильтр списка тормозит
desc: Отложенная копия значения: поле печатает сразу, список подтягивается за ним.
when: Фильтр по большому списку тормозит набор текста.
steps:
1. const deferred = useDeferredValue(query);
2. Поле привязано к query, список получает deferred.
3. Тяжёлый список оберни в memo, иначе ничего не выиграешь.
4. Признак устаревания: const stale = query !== deferred; затемни список.
5. React 19: useDeferredValue(query, '') даёт первое значение на старте.
6. Работает с Suspense: старый результат остаётся, пока грузится новый.
errors:
- Забыть memo на списке.
- Использовать вместо debounce для запросов: он не уменьшает число запросов.
check:
- Печатай быстро: символы не пропадают.
- Для сети по-прежнему нужен debounce 200–300 мс.

### react-suspense-и-стриминг
name: Suspense и стриминг страницы
keys: suspense, стриминг, loading.tsx, fallback, use(), потоковая отрисовка, ssr streaming, скелетон
desc: Страница отдаёт готовое сразу, а медленные блоки подгружаются по мере готовности.
when: Одна медленная выборка держит всю страницу пустой.
steps:
1. Оберни медленный блок: <Suspense fallback={<Skeleton />}><Comments /></Suspense>.
2. В Next App Router файл loading.tsx — это Suspense на уровне маршрута.
3. Данные грузи на сервере: async-компонент с await; не создавай промис в клиентском рендере.
4. Клиенту промис передай как проп и читай через use(promise).
5. Границы ставь вокруг независимых блоков: шапка и текст видны сразу.
errors:
- Один Suspense на всю страницу: без выигрыша.
- Промис создаётся при каждом рендере: бесконечный fallback.
check:
- Throttling Slow 4G: каркас виден до данных.
- CLS в Lighthouse ниже 0,1.

### server-components-и-границы-клиента
name: Server Components и граница use client
keys: server components, use client, rsc, граница клиента, next server component, серверные компоненты
desc: По умолчанию компонент серверный; клиентский — только там, где нужны состояние и события.
when: Next.js App Router, бандл разросся или ругается на хуки.
steps:
1. Файл без директивы — Server Component: можно await, читать БД, секреты не уходят в браузер.
2. 'use client' первой строкой — граница: этот файл и всё, что он импортирует, идёт в бандл.
3. Выноси в клиентский только лист: кнопку лайка, а не всю страницу.
4. Серверный компонент можно передать клиентскому как children: он останется серверным.
errors:
- 'use client' в корневом layout: весь сайт клиентский.
- useState в серверном файле: ошибка сборки.
check:
- В build-выводе у страниц падает размер First Load JS.
- Контекст-провайдеры вынесены в отдельный клиентский файл.

### react-useoptimistic-мгновенный-отклик
name: useOptimistic: мгновенный отклик интерфейса
keys: useoptimistic, оптимистичное обновление, лайк мгновенно, optimistic ui, откат при ошибке
desc: Показываем результат сразу, пока сервер ещё отвечает; при ошибке само откатится.
when: Лайк, добавление в список, отметка задачи: ждать 500 мс неприятно.
steps:
1. const [items, addOptimistic] = useOptimistic(realItems, (state, newItem) => [...state, {...newItem, pending: true}]);
2. Вызывай addOptimistic внутри form action или startTransition.
3. Затем await серверное действие; после него обнови реальный state.
4. Когда transition завершён, оптимистичное значение заменяется реальным.
errors:
- Вызвать addOptimistic вне transition: предупреждение, UI не держится.
- Не обновить реальное состояние после успеха: значение откатится.
check:
- Включи Offline в DevTools: элемент появился и исчез с ошибкой.
- Быстрый двойной клик не дублирует запись.

### кастомные-хуки-react-правила
name: Кастомные хуки: как делать правильно
keys: кастомный хук, custom hook, use хук, вынести логику, хук react, переиспользование логики
desc: Выноси в хук логику с состоянием, чтобы компоненты остались про разметку.
when: Одинаковая связка useState+useEffect лежит в трёх компонентах.
steps:
1. Имя начинается с use: useDebounce, useMediaQuery. Иначе линтер не проверит правила хуков.
2. Хук возвращает минимум: значение и действия, [value, setValue] или объект.
3. Подписки — с очисткой: return () => unsubscribe(). Для внешних данных используй useSyncExternalStore.
4. Параметры-колбэки держи через ref или useEffectEvent (стабильный в React 19.2), чтобы не пересоздавать подписку.
errors:
- Хук, который просто функция без хуков внутри.
- Объект в deps, созданный при каждом рендере: эффект крутится бесконечно.
check:
- eslint react-hooks без предупреждений.
- Хук работает в двух компонентах независимо.

### react-devtools-profiler-поиск-лишних-рендеров
name: Profiler в React DevTools: лишние рендеры
keys: react devtools, profiler, лишние рендеры, почему перерисовывается, flamegraph, медленный рендер
desc: Найти, какой компонент и почему рендерится слишком часто.
when: Интерфейс лагает при вводе или прокрутке, а причину не видно.
steps:
1. Поставь расширение React Developer Tools, открой вкладку Profiler.
2. В настройках (шестерёнка) → Profiler включи «Record why each component rendered».
3. Нажми запись, сделай лагающее действие, останови.
4. Смотри Ranked: сверху самые долгие компоненты. Серые не рендерились.
5. В Flamegraph клик по узлу: справа причина (props changed, hooks changed, parent rendered).
errors:
- Профилировать dev-сборку и верить цифрам: production быстрее в разы.
- Лечить memo везде вслепую.
check:
- Коммит дольше 16 мс — кандидат на разбор, дольше 50 мс — проблема.
- После правки вспышек на неизменённых блоках нет.

### виртуализация-длинных-списков
name: Виртуализация длинных списков
keys: виртуализация, длинный список, react-window, tanstack virtual, тормозит список, бесконечный скролл, windowing, список на тысячи строк лагает
desc: В DOM живут только видимые строки, остальные не рендерятся.
when: Список из 1000+ строк или DOM больше 1500 узлов.
steps:
1. npm i @tanstack/react-virtual.
2. const v = useVirtualizer({count: items.length, getScrollElement: () => ref.current, estimateSize: () => 48, overscan: 5}).
3. Контейнер: ref, height фиксирован, overflow: auto.
4. Внутри div height: v.getTotalSize(), позиция строк через transform: translateY(item.start).
5. Строки переменной высоты: передай ref={v.measureElement} и data-index.
errors:
- Нет фиксированной высоты у контейнера: рендерит всё.
- Ключи по индексу и сортировка: строки мигают.
check:
- В Elements видно 20–30 строк вместо тысяч.
- Прокрутка держит 60 fps в Performance.

### motion-layout-и-exit-анимации
name: Motion (Framer Motion): layout и exit
keys: framer motion, motion react, animatepresence, layout animation, layoutId, exit анимация, анимация списка react
desc: Плавные перестановки и анимация ухода элементов в React.
when: Элемент должен красиво исчезать из списка или переезжать между блоками.
steps:
1. npm i motion; import { motion, AnimatePresence } from "motion/react". Библиотека бесплатная, MIT.
2. Перестановка: добавь проп layout на motion.div — сам считает FLIP.
3. Общий элемент между блоками: одинаковый layoutId (подчёркивание вкладок).
4. Уход: оберни в AnimatePresence, у ребёнка уникальный key и exit={{opacity: 0, scale: 0.95}}.
errors:
- Ребёнок AnimatePresence не прямой или без key: exit не играет.
- Искажение текста при layout: добавь layout и детям.
check:
- Удаление пункта: остальные съезжают плавно, не прыгают.
- Нет лагов при 50 элементах.

### сборка-бандла-анализ-и-разделение
name: Бандл: анализ и разделение кода
keys: размер бандла, bundle analyzer, visualizer, code splitting, lazy import, vite build, next bundle analyzer
desc: Увидеть, что весит в сборке, и вынести лишнее из стартовой загрузки.
when: Сайт грузится долго, vite build ругается на чанк больше 500 кБ.
steps:
1. Vite: npm i -D rollup-plugin-visualizer, visualizer({open: true, gzipSize: true}) в plugins, затем npm run build.
2. Next.js: @next/bundle-analyzer и запуск ANALYZE=true npm run build.
3. Ищи самые большие квадраты: moment, lodash, иконки целиком, графики.
4. Тяжёлое грузи по требованию: const Chart = lazy(() => import('./Chart')) внутри Suspense.
errors:
- Анализировать dev-режим.
- Разделить всё на мелкие чанки: десятки запросов.
check:
- Размер стартового чанка в выводе vite build снизился.
- Lighthouse: Reduce unused JavaScript ниже 100 КБ.

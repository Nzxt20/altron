# область: конспект Material Design 3 (открытый доступ)

### роли-цвета-material-color
name: Роли цвета Material 3
keys: color roles, роли цвета, primary, secondary, tertiary, container
desc: Как устроена цветовая схема M3 и какой цвет под какую задачу.
when: Красишь приложение на Material 3 или чинишь плохой контраст.
src: https://developer.android.com/develop/ui/compose/designsystems/material3 (CC BY 2.5, код Apache 2.0)
steps:
1. Основа схемы — пять ключевых цветов; у каждого тональная палитра из 13 тонов.
2. Primary — базовый: главные кнопки, активные состояния.
3. Secondary — менее заметное, например фильтр-чипы. Tertiary — контрастные акценты для баланса.
4. Парами: on-primary на primary, on-primary-container на primary-container и так далее.
5. Выделение: surface и surface-variant с on-цветами или вес шрифта.
errors:
- tertiaryContainer под primaryContainer: плохой контраст.
- Цвет «на» не из пары.
check:
- Каждая пара контейнер и on-цвет верна.
- Тёмная схема задана отдельно.

### динамический-цвет-material-3
name: Динамический цвет (Material You)
keys: dynamic color, динамический цвет, material you, цвет из обоев, dynamicLightColorScheme, android 12
desc: Цвета приложения берутся из обоев на Android 12+.
when: Хочешь персонализацию темы под обои, с запасной схемой.
src: https://developer.android.com/develop/ui/compose/designsystems/material3 (CC BY 2.5, код Apache 2.0)
steps:
1. Алгоритм берёт цвета обоев и строит светлую и тёмную схемы.
2. С Android 12: проверяй SDK_INT >= Build.VERSION_CODES.S.
3. Для Android 12+: dynamicLightColorScheme(context) или dynamicDarkColorScheme(context).
4. Ниже 12: свои LightColorScheme и DarkColorScheme.
5. Выбор тёмной или светлой схемы по isSystemInDarkTheme().
errors:
- Нет запасной схемы для Android ниже 12.
- Свои цвета вперемешку с динамическими.
check:
- Проверь на Android 11 и 12+.
- После смены обоев цвета меняются.

### шкала-типографики-material-3
name: Шкала типографики Material 3
keys: typography, type scale, размеры текста material, displayLarge, titleMedium, bodyLarge
desc: 15 стилей текста M3 с размером и интерлиньяжем по умолчанию.
when: Выбираешь размер шрифта под Android.
src: https://developer.android.com/develop/ui/compose/designsystems/material3 (CC BY 2.5, код Apache 2.0)
steps:
1. Пять групп по три размера: display, headline, title, body, label.
2. Display (размер/line height): Large 57/64, Medium 45/52, Small 36/44.
3. Headline: Large 32/40, Medium 28/36, Small 24/32.
4. Title (Medium): Large 22/28, Medium 16/24, Small 14/20.
5. Body: Large 16/24, Medium 14/20, Small 12/16.
6. Label (Medium): Large 14/20, Medium 12/16, Small 11/16.
errors:
- Шрифт задают не в каждом TextStyle: defaultFontFamily в M3 нет.
- Берут все 15 стилей.
check:
- Использован нужный набор стилей, остальные не заданы.
- Текст читается на малых размерах.

### форма-углов-material-shape
name: Шкала форм (shape) Material 3
keys: shape, скругление углов, rounded corner, extraSmall, extraLarge, shapes, форма кнопки
desc: Пять ступеней скругления контейнеров M3 и как их менять.
when: Настраиваешь скругления карточек, кнопок, листов.
src: https://developer.android.com/develop/ui/compose/designsystems/material3 (CC BY 2.5, код Apache 2.0)
steps:
1. Шкала: extraSmall, small, medium, large, extraLarge — как шкала шрифта.
2. Пример из страницы: 4, 8, 12, 16, 24 dp (RoundedCornerShape).
3. Задай через Shapes(...) и MaterialTheme(shapes = ...).
4. Брать в компоненте: Card(shape = MaterialTheme.shapes.medium).
5. Для FAB в примере shape = MaterialTheme.shapes.large.
6. Есть ещё RectangleShape (без скругления) и CircleShape (полная окружность).
errors:
- Разные радиусы на соседних компонентах без причины.
- Радиусы вшиты в каждый экран.
check:
- Скругления берутся из темы.
- Общая форма единообразна.

### высота-и-тон-material-elevation
name: Elevation: тон и тень
keys: elevation, возвышение, тень, tonal elevation, shadow, поверхность
desc: Как M3 показывает уровни поверхностей: тоном и тенью.
when: Разделяешь слои интерфейса в светлой и тёмной теме.
src: https://developer.android.com/develop/ui/compose/designsystems/material3 (CC BY 2.5, код Apache 2.0)
steps:
1. Главный способ — тональные оверлеи: выше уровень, заметнее тон. Тени тоже есть.
2. В тёмной теме оверлей цвета из primary-слота.
3. Surface поддерживает оба: tonalElevation и shadowElevation.
4. Карточка: CardDefaults.cardElevation(defaultElevation = 8.dp, pressedElevation = 2.dp, focusedElevation = 4.dp) — пример.
5. ElevatedCard и ElevatedButton дают видимую тень.
6. Для разделения слоёв предпочти разницу тона.
errors:
- Только тени в тёмной теме: слои не различить.
- Слишком много уровней.
check:
- В тёмной теме слои различимы.
- Приподнятое не сливается с фоном.

### анимация-motion-material-compose
name: Анимация: tween, spring, easing
keys: motion, анимация, easing, duration, длительность, tween
desc: Какой animationSpec брать в Compose.
when: Настраиваешь плавность движения в Android.
src: https://developer.android.com/develop/ui/compose/animation/customize (CC BY 2.5, код Apache 2.0)
steps:
1. animationSpec задаёт поведение; по умолчанию у многих API spring.
2. spring — физика: dampingRatio (упругость), stiffness (скорость). При прерывании скорость не рвётся.
3. tween: за durationMillis по кривой easing, delayMillis — отсрочка. Пример tween(300, easing = FastOutSlowInEasing).
4. keyframes — значения в заданные моменты, у каждого свой Easing.
5. keyframesWithSpline — плавный путь по кривым Безье для 2D-движения.
errors:
- tween при прерываемом жесте: рывок.
- Долгая анимация частого действия.
check:
- Прерванная анимация плавна.
- Кривая мягкая на старте и конце.

### размеры-окна-material-window-size
name: Классы окна и брейкпоинты
keys: window size classes, брейкпоинт, compact medium expanded, 600dp, 840dp, адаптивный layout
desc: Пять классов ширины и три высоты для адаптивной раскладки.
when: Решаешь, когда переходить на две колонки и менять навигацию.
src: https://developer.android.com/develop/ui/compose/layouts/adaptive/use-window-size-classes (CC BY 2.5, код Apache 2.0)
steps:
1. Ширина: compact <600dp; medium 600–839; expanded 840–1199; large 1200–1599; extra large ≥1600.
2. Высота: compact < 480dp; medium 480–899; expanded ≥ 900.
3. Чаще хватает ширины.
4. Считай через currentWindowAdaptiveInfo(supportLargeAndXLargeWidth = true).windowSizeClass.
5. Класс определяется окном, а не устройством: split screen, ChromeOS, складной.
errors:
- Проверка isTablet.
- Решение по физическому размеру экрана.
check:
- Проверь в split screen и повороте.
- Раскладка меняется на 600 и 840 dp.

### кнопки-material-3
name: Кнопки Material 3: пять типов
keys: button, кнопка material, filled, tonal, outlined, text button
desc: Пять типов кнопок M3 по степени заметности.
when: Выбираешь вид кнопки по важности действия.
src: https://developer.android.com/develop/ui/compose/components/button (CC BY 2.5, код Apache 2.0)
steps:
1. Filled (Button) — главное действие: «сохранить», «отправить».
2. Filled tonal (FilledTonalButton) — тоже важное, мягче: «в корзину», «войти».
3. Elevated (ElevatedButton) — с тенью, выделяется среди контента.
4. Outlined (OutlinedButton) — среднее: «Отмена», «Назад».
5. Text (TextButton) — низкое: ссылки, «Подробнее».
6. Параметры: onClick, enabled, colors, contentPadding.
7. В M3 Expressive есть переключаемые (toggle) кнопки и разные формы и размеры.
errors:
- Несколько filled-кнопок рядом.
- Всё кнопки одинаково заметны.
check:
- Главное действие одно и заметнее остальных.
- Вторичные — outlined или text.

### fab-material-3
name: FAB: кнопка главного действия
keys: fab, floating action button, плавающая кнопка, extended fab, small fab, large fab
desc: Когда нужна FAB и какие четыре вида бывают.
when: Нужна одна заметная кнопка главного действия на экране.
src: https://developer.android.com/develop/ui/compose/components/fab (CC BY 2.5, код Apache 2.0)
steps:
1. FAB — кнопка самого частого действия: новая заметка, новый контакт, центр карты.
2. Типов четыре: обычная, small, large, extended (иконка и текст).
3. Composables: FloatingActionButton, SmallFloatingActionButton, LargeFloatingActionButton, ExtendedFloatingActionButton.
4. Основной параметр — onClick; цвета и форма меняются так же у всех.
5. Для круга передай shape = CircleShape; можно любой Shape.
errors:
- Две FAB на одном экране.
- FAB для второстепенного действия.
check:
- Одно главное действие на экран.
- У кнопки есть описание для доступности.

### карточки-material-3
name: Карточки Material 3
keys: card, карточка, filled card, elevated card, outlined card, контейнер
desc: Для чего карточка и чем различаются три вида.
when: Показываешь один цельный элемент: товар, новость, сообщение.
src: https://developer.android.com/develop/ui/compose/components/card (CC BY 2.5, код Apache 2.0)
steps:
1. Карточка — контейнер для одного связного куска контента, меньше экрана.
2. Три вида: Card (filled), ElevatedCard, OutlinedCard.
3. Filled: colors = CardDefaults.cardColors(containerColor = surfaceVariant).
4. Elevated: elevation = CardDefaults.cardElevation(defaultElevation = 6.dp).
5. Outlined: контур BorderStroke(1.dp, ...).
6. Нажимаемую делай перегрузкой с onClick.
7. Содержимое по умолчанию в Column. Свайп и скролл — отдельными модификаторами.
errors:
- Карточка как страница целиком.
- Нажимаемая без onClick.
check:
- Одна карточка — одна сущность.
- Выбранная выделена primaryContainer.

### navigation-bar-и-rail-material
name: Navigation bar или rail
keys: navigation bar, navigation rail, нижняя навигация, боковая навигация, планшет, 5 пунктов
desc: Какую навигацию брать на телефоне и на планшете.
when: Выбираешь основную навигацию под размер окна.
src: https://developer.android.com/develop/ui/compose/components/navigation-bar (CC BY 2.5, код Apache 2.0)
steps:
1. Navigation bar: 3–5 равнозначных пунктов, compact окно, одинаковые на всех экранах.
2. Элементы: NavigationBar и NavigationBarItem(selected, onClick, icon, label).
3. Navigation rail (https://developer.android.com/develop/ui/compose/components/navigation-rail): 3–7 главных пунктов, планшет и десктоп.
4. Элементы: NavigationRail и NavigationRailItem; сверху можно FAB.
5. Выбранный пункт храни в rememberSaveable.
errors:
- Больше пяти пунктов в bar.
- Иконка без contentDescription.
check:
- Выбранный пункт выделен.
- На compact bar, на широком rail.

### navigation-drawer-material
name: Navigation drawer
keys: navigation drawer, боковое меню, drawer, гамбургер, ModalNavigationDrawer, permanent drawer
desc: Выдвижное меню разделов: standard и modal.
when: Много разделов и функций, не помещающихся в bar или rail.
src: https://developer.android.com/develop/ui/compose/components/drawer (CC BY 2.5, код Apache 2.0)
steps:
1. Нужен для переключения разделов, быстрых ссылок на профиль и настройки, обнаружения функций.
2. Типов два: standard делит экран с контентом, modal лежит поверх.
3. ModalNavigationDrawer с drawerContent и ModalDrawerSheet внутри.
4. Пункты — NavigationDrawerItem, группы разделяй HorizontalDivider.
5. Открытием управляй через DrawerState (open и close из корутины).
6. gesturesEnabled включает или выключает открытие жестом.
errors:
- Drawer вместо bar на 3–4 раздела.
- Вызов open из не корутины.
check:
- Открывается кнопкой и жестом.
- Группы разделены.

### верхняя-панель-top-app-bar
name: Top app bar: четыре вида
keys: top app bar, верхняя панель, app bar, шапка экрана, scroll behavior, collapsing
desc: Верхние панели M3 и их поведение при прокрутке.
when: Делаешь шапку экрана с заголовком и действиями.
src: https://developer.android.com/develop/ui/compose/components/app-bars (CC BY 2.5, код Apache 2.0)
steps:
1. Small (TopAppBar) — когда мало действий; center aligned — одно главное действие.
2. Medium — умеренное количество; Large — много навигации и действий.
3. Общие параметры: title, navigationIcon, actions, scrollBehavior.
4. enterAlwaysScrollBehavior: сворачивается при прокрутке вверх, раскрывается при обратной.
5. exitUntilCollapsedScrollBehavior: раскрывается только у верха списка. pinned — стоит на месте.
errors:
- scrollBehavior создан, но не передан панели.
- Много иконок в actions.
check:
- Заголовок виден при прокрутке.
- Иконка меню или «назад» на месте.

### диалоги-material-3
name: Диалоги Material 3
keys: dialog, диалог, alert dialog, подтверждение, confirmButton, dismissButton
desc: Когда нужен диалог и как собрать AlertDialog.
when: Нужно подтвердить действие или запросить выбор поверх экрана.
src: https://developer.android.com/develop/ui/compose/components/dialog (CC BY 2.5, код Apache 2.0)
steps:
1. Диалог прерывает работу: используй для подтверждения (удаление), ввода, выбора из списка.
2. AlertDialog: title, text, icon, confirmButton, dismissButton, onDismissRequest.
3. Закрытие по кнопке: вызови onDismissRequest и своё действие.
4. Сложная раскладка — Dialog, но тогда размер и форму задай сам, содержимое помести в Card.
5. Кнопки по Material выравниваются по концу, шаг 8 dp.
6. Отступы в примере 24 dp.
errors:
- Dialog без Card: текст повиснет над экраном.
- Диалог для простого сообщения.
check:
- Есть явный выход (dismiss).
- Подпись кнопки названа действием.

### bottom-sheet-material-3
name: Bottom sheet (модальная шторка)
keys: bottom sheet, шторка снизу, ModalBottomSheet, sheet state, модальный лист, выезжающая панель
desc: Как делается модальная нижняя шторка в Compose Material 3.
when: Нужно вынести выбор или форму на выезжающую снизу панель.
src: https://developer.android.com/develop/ui/compose/components/bottom-sheets (CC BY 2.5, код Apache 2.0)
steps:
1. Используй ModalBottomSheet с onDismissRequest.
2. Содержимое — в слоте content, он раскладывает в колонку.
3. Состояние: rememberModalBottomSheetState() и sheetState.
4. Показ и скрытие — suspend-функции show и hide из rememberCoroutineScope.
5. Флаг showBottomSheet: пока true, шторка в композиции.
errors:
- Шторку оставили в композиции после скрытия.
- hide() не из корутины.
check:
- Закрывается жестом и кнопкой.
- Состояние флага совпадает с видимостью.

### текстовые-поля-material-compose
name: Текстовые поля Material 3
keys: text field, TextField, outlined text field, поле ввода android, lineLimits, textfieldstate
desc: TextField и BasicTextField, одна и несколько строк.
when: Делаешь поле ввода на Compose.
src: https://developer.android.com/develop/ui/compose/text/user-input (CC BY 2.5, код Apache 2.0)
steps:
1. TextField — Material (есть OutlinedTextField). BasicTextField без оформления, для своего дизайна.
2. Состояние в TextFieldState: rememberTextFieldState(initialText = "…").
3. С Compose 1.13 версии с value устарели: бери state-based с InputTransformation.
4. SingleLine: высота фиксирована, без переноса, скролл по горизонтали.
5. MultiLine(min, max строк): растёт до максимума, дальше скролл вниз.
errors:
- Старый API с value.
- В BasicTextField нет подсказки: её не даёт.
check:
- Многострочное поле растёт до предела.
- Состояние хранится в TextFieldState.

### чипы-material-3
name: Chips: четыре вида
keys: chip, чип, assist chip, filter chip, input chip, suggestion chip, теги, фильтр
desc: Типы чипов M3 и когда какой нужен.
when: Нужны компактные теги, фильтры, подсказки.
src: https://developer.android.com/develop/ui/compose/components/chip (CC BY 2.5, код Apache 2.0)
steps:
1. Assist (AssistChip) — помощь в задаче; leadingIcon слева.
2. Filter (FilterChip) — сужает выбор; выбранный показывает галочку; состояние selected храни сам.
3. Input (InputChip) — введённое: контакт в поле «Кому»; крестик убирает.
4. Suggestion (SuggestionChip) — подсказки, например под полем ввода или в чате с ИИ.
5. Общие параметры: onClick, label, иконки leading и trailing.
errors:
- FilterChip без отслеживания selected.
- Чипы как навигация.
check:
- Тип чипа совпадает с задачей.
- У выбранного фильтра видна галочка.

### snackbar-material-3
name: Snackbar: короткое уведомление
keys: snackbar, снекбар, тост, уведомление внизу, undo, SnackbarHost, отменить действие
desc: Краткое сообщение внизу, не мешающее работе.
when: Подтверждаешь действие, сообщаешь о сети или сохранении.
src: https://developer.android.com/develop/ui/compose/components/snackbar (CC BY 2.5, код Apache 2.0)
steps:
1. Нужен для подтверждения (удалил письмо + Undo), статуса сети, сохранения формы.
2. Исчезает через несколько секунд.
3. Сделай SnackbarHost с SnackbarHostState и передай в Scaffold.
4. Показ: snackbarHostState.showSnackbar(...) из корутины (rememberCoroutineScope).
5. Параметры actionLabel и duration; результат SnackbarResult.ActionPerformed или Dismissed.
6. Свой вид — параметр snackbarHost.
errors:
- Критичная информация только в snackbar.
- showSnackbar вызван не из корутины.
check:
- Undo срабатывает по ActionPerformed.
- Сообщение исчезает само.

### списки-lazycolumn-material
name: Списки: LazyColumn
keys: список, lazycolumn, lazy list, скролл списка, recyclerview, items, сетка lazy grid, длинный список
desc: Как выводить длинные списки в Compose и не тормозить.
when: Нужно показать много элементов или список неизвестной длины.
src: https://developer.android.com/develop/ui/compose/lists (CC BY 2.5, код Apache 2.0)
steps:
1. Короткий список без прокрутки — простой Column или Row.
2. Скролл для Column — модификатор verticalScroll().
3. Для большого: LazyColumn (вертикально) или LazyRow (горизонтально); композируются только видимые элементы.
4. Содержимое описывай в блоке LazyListScope: item и items(list).
5. Сетки: LazyVerticalGrid и LazyHorizontalGrid.
6. Принцип как у RecyclerView.
errors:
- Column с сотнями элементов.
- Вложенный вертикальный скролл в скролле.
check:
- Прокрутка плавная.
- Не композируются невидимые строки.

### доступность-material-compose
name: Доступность в Compose и Material
keys: accessibility, доступность android, talkback, touch target 48dp, contentDescription, semantics
desc: Минимум доступности для Material-компонентов в Compose.
when: Проверяешь, что приложение пригодно для TalkBack и крупных пальцев.
src: https://developer.android.com/develop/ui/compose/accessibility/api-defaults (CC BY 2.5, код Apache 2.0)
steps:
1. Цель не меньше 48dp. Checkbox, RadioButton, Switch, Slider добавляют сами, пока интерактивны.
2. Малый элемент: sizeIn(minWidth = 48.dp, minHeight = 48.dp) или minimumInteractiveComponentSize.
3. У Image и Icon задай contentDescription.
4. Button и clickable склеивают семантику дочерних элементов.
5. onClickLabel и onLongClickLabel дают TalkBack подсказку.
errors:
- Image и Icon без contentDescription.
- Цель меньше 48dp.
check:
- Пройди экран с TalkBack.
- Все цели не меньше 48dp.

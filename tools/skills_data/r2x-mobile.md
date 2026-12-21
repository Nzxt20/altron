# область: мобильная разработка

### выбор-стека-swiftui-compose-flutter
name: Выбор стека: SwiftUI, Compose или Flutter
keys: что выбрать для приложения, swiftui, kotlin, jetpack compose, flutter, кроссплатформа, нативное, ios или android
desc: Как выбрать инструмент под приложение, чтобы не переписывать через год.
when: Перед стартом нового мобильного проекта.
steps:
1. Только iPhone/iPad и нужны свежие функции системы (виджеты, Live Activities, камера): SwiftUI на Swift 6.
2. Только Android и глубокая работа с системой: Kotlin + Jetpack Compose.
3. Обе платформы, один разработчик, обычные экраны, списки, формы: Flutter (один код на Dart).
4. Тяжёлая графика, AR, фоновые задачи: нативно.
5. Проверь, что нужные функции есть во Flutter-плагинах; нет — бери нативно.
6. Первая версия — одна платформа, вторую добавляй по спросу.
errors:
- Выбрать Flutter «чтобы быстрее», а потом писать нативные мосты на каждый чих.
- Начать сразу с двух нативных приложений без команды.
check:
- Каждая нужная функция есть в выбранном стеке без самописного моста.
- Первый экран запускается на реальном телефоне за день.

### структура-приложения-swiftui
name: Структура приложения SwiftUI
keys: swiftui, структура проекта, app, scene, view, папки, xcode, новый проект ios
desc: Как разложить новый проект SwiftUI по папкам и точкам входа.
when: Создаёшь iOS-приложение в Xcode.
steps:
1. Xcode → File → New → Project → iOS → App, Interface: SwiftUI, Language: Swift.
2. Точка входа: файл с @main struct MyApp: App, внутри WindowGroup { ContentView() }.
3. Папки (группы): Models, Views, ViewModels, Services, Resources.
4. Каждый экран — отдельная struct View, не больше ~100 строк; куски выноси в подвью.
5. Логику (сеть, база) держи вне View, в классе или сервисе.
6. Превью: #Preview { ContentView() }, обновление Opt+Cmd+P.
errors:
- Вся логика и сеть прямо в body.
- Один гигантский ContentView на 800 строк.
- Тяжёлые вычисления внутри body, экран тормозит.
check:
- Cmd+R запускает приложение на симуляторе без предупреждений.
- Любой экран открывается отдельно в превью.

### списки-list-и-foreach
name: Списки в SwiftUI: List и ForEach
keys: list, foreach, список, swipeactions, id identifiable, лента, обновление pull to refresh, lazyvstack
desc: Как показать ленту данных без тормозов.
when: Нужен список, лента или таблица.
steps:
1. Модель делай struct: Identifiable с полем id (UUID или id с сервера).
2. List(items) { item in Row(item: item) }, ленивая отрисовка уже внутри.
3. Свой вид без стилей списка: ScrollView { LazyVStack { ForEach(items) { … } } }.
4. Свайп: .swipeActions { Button("Удалить", role: .destructive) { … } }.
5. Обновление: .refreshable { await load() }.
6. Пустое состояние: if items.isEmpty { ContentUnavailableView("Пусто", systemImage: "tray") }.
errors:
- id: \.self для данных, которые меняются: строки прыгают.
- VStack вместо LazyVStack на 1000 строк, память растёт.
check:
- Список на 10 000 строк скроллится плавно, ~60 кадров.
- Удаление строки не сбрасывает прокрутку.

### локализация-ios-string-catalog
name: Локализация iOS: String Catalog
keys: локализация, перевод приложения, string catalog, xcstrings, русский узбекский, localizable, язык приложения
desc: Как добавить языки (ru, uz, en) без правки кода.
when: Приложение должно говорить на нескольких языках.
steps:
1. File → New → File → String Catalog, имя Localizable.
2. Project → Info → Localizations → + добавь Russian, Uzbek.
3. В коде Text("Привет") уже ключ: Xcode соберёт строки при Cmd+B.
4. В каталоге переводи каждую строку; множественные формы через Vary by Plural (для русского: one, few, many).
5. Строки вне View: String(localized: "Сохранить").
6. Проверка: Scheme → Edit Scheme → Options → App Language.
errors:
- Склеивать строки руками: «Найдено » + n, порядок слов ломается в других языках.
- Не проверить длинные строки: обрезаются в кнопках.
check:
- Запуск на каждом языке без пустых или английских ключей.
- Плюрализация «1 файл, 2 файла, 5 файлов» верна.

### состояние-compose-remember-viewmodel
name: Состояние в Compose и ViewModel
keys: compose, remember, mutablestateof, viewmodel, stateflow, collectasstate, состояние compose, рекомпозиция
desc: Как держать состояние экрана, чтобы оно не терялось при повороте.
when: Пишешь экран на Jetpack Compose.
steps:
1. Локальное: var text by remember { mutableStateOf("") }; при повороте сохрани через rememberSaveable.
2. Общее для экрана: class VM : ViewModel() с private val _ui = MutableStateFlow(UiState()) и public val ui = _ui.asStateFlow().
3. В экране: val state by vm.ui.collectAsStateWithLifecycle().
4. Подъём состояния: composable получает значение и лямбду onChange, сам ничего не хранит.
5. Один UiState (data class) на экран вместо россыпи флагов.
errors:
- remember без rememberSaveable: поле пустеет при повороте.
- Тяжёлая работа прямо в composable.
check:
- Поверни экран: введённый текст на месте.
- В Layout Inspector нет лишних рекомпозиций у статичных частей.

### навигация-compose-navhost
name: Навигация в Compose: NavHost
keys: navhost, navcontroller, compose navigation, переход между экранами android, route, аргументы, back stack
desc: Экраны и переходы между ними в Jetpack Compose.
when: В Android-приложении больше одного экрана.
steps:
1. Зависимость androidx.navigation:navigation-compose в build.gradle.kts.
2. val nav = rememberNavController().
3. NavHost(nav, startDestination = "list") { composable("list") { ListScreen(onOpen = { id -> nav.navigate("detail/$id") }) } }.
4. Экран с аргументом: composable("detail/{id}") { entry -> entry.arguments?.getString("id") }.
5. Назад: nav.popBackStack(); очистить стек: navigate("home") { popUpTo(0) }.
6. В навигацию передавай id, а не целые объекты.
errors:
- Создавать NavController внутри дочерних экранов.
- Передавать большие данные через аргументы маршрута.
check:
- Системная кнопка «Назад» ведёт на предыдущий экран.
- После поворота остаёшься на том же экране.

### корутины-kotlin-в-android
name: Корутины Kotlin в Android
keys: корутины, coroutines, viewmodelscope, dispatchers, suspend, flow, kotlin async, launch, withcontext
desc: Как делать сетевую и дисковую работу, не вешая интерфейс.
when: Нужен запрос в сеть или база без блокировки экрана.
steps:
1. Функции с работой — suspend fun load(): List<Post>.
2. Запуск в ViewModel: viewModelScope.launch { … }; в UI-слое не создавай свой GlobalScope.
3. Тяжёлое на потоке IO: withContext(Dispatchers.IO) { … }.
4. Поток данных: Flow<List<Item>>; собирай collectAsStateWithLifecycle().
5. Параллельно два запроса: val a = async { … }; val b = async { … }; a.await() + b.await().
6. Ошибки: try/catch внутри launch, CancellationException не глотай.
errors:
- GlobalScope.launch: работа живёт после ухода с экрана.
- runBlocking в главном потоке: ANR.
check:
- Выйди с экрана во время загрузки: запрос отменился.
- StrictMode не ругается на диск и сеть в main.

### room-база-android
name: Room: база данных на Android
keys: room, база android, entity, dao, sqlite android, kapt ksp, flow из базы, миграция room
desc: Локальная база для списков с реактивным обновлением.
when: Нужно хранить данные в Android-приложении.
steps:
1. Зависимости room-runtime, room-ktx, компилятор через ksp.
2. @Entity data class Note(@PrimaryKey(autoGenerate = true) val id: Long = 0, val text: String).
3. @Dao interface NoteDao { @Query("SELECT * FROM Note") fun all(): Flow<List<Note>>; @Insert suspend fun add(n: Note) }.
4. @Database(entities = [Note::class], version = 1) abstract class Db : RoomDatabase() { abstract fun notes(): NoteDao }.
5. Создание: Room.databaseBuilder(ctx, Db::class.java, "app.db").build() — один экземпляр на приложение.
errors:
- Обращение к базе из главного потока.
- Забыл поднять version: падение при старте.
check:
- Добавь запись: список обновился сам через Flow.
- Тест миграции со старой версии проходит.

### flutter-состояние-provider-riverpod
name: Flutter: состояние (setState, Riverpod)
keys: setstate, provider, riverpod, bloc, состояние flutter, statefulwidget, управление состоянием
desc: Когда хватает setState, а когда нужно подключать менеджер состояния.
when: Данные нужны больше чем одному экрану или экран слишком усложнился.
steps:
1. Локальное в одном виджете: StatefulWidget и setState(() { counter++; }).
2. Общее для нескольких экранов: Riverpod (flutter_riverpod): final p = StateNotifierProvider или NotifierProvider.
3. Оберни приложение в ProviderScope, в виджете читай через ConsumerWidget и ref.watch(p).
4. Событие (нажатие): ref.read(p.notifier).add(…), не watch.
5. Асинхронное: AsyncNotifier, в UI .when(data:, loading:, error:).
errors:
- setState на весь экран при каждом нажатии: лаги.
- ref.watch внутри колбэка кнопки.
check:
- Данные из одного экрана видны на другом без передачи через конструктор.
- Hot reload не сбрасывает важное состояние.

### flutter-навигация-gorouter
name: Flutter: навигация и go_router
keys: navigator, go_router, переход flutter, route, push pop, deep link, маршруты flutter
desc: Переходы между экранами и ссылки внутрь приложения.
when: Во Flutter-приложении несколько экранов или нужны deep links.
steps:
1. Простой случай: Navigator.push(context, MaterialPageRoute(builder: (_) => Detail())); назад Navigator.pop(context).
2. Для приложения с ссылками: пакет go_router, MaterialApp.router(routerConfig: router).
3. Маршруты: GoRoute(path: '/', builder: …, routes: [GoRoute(path: 'item/:id', builder: (c, s) => Item(id: s.pathParameters['id']!))]).
4. Переход: context.go('/item/5') или context.push('/item/5') для стека.
5. Редирект на вход: параметр redirect у GoRouter.
errors:
- context.go вместо push: пропала кнопка «Назад».
- BuildContext после await без проверки mounted.
check:
- Ссылка myapp://item/5 открывает нужный экран.
- Назад ведёт по тому же пути, что и вперёд.

### flutter-http-и-json
name: Flutter: запросы http и JSON
keys: flutter http, dio, jsonDecode, fromjson, futurebuilder, загрузка данных flutter, api flutter
desc: Получить данные с сервера и показать их в Flutter с обработкой ошибок.
when: Приложению нужен API.
steps:
1. flutter pub add http; импорт package:http/http.dart as http.
2. final r = await http.get(Uri.parse('https://api.example.com/items')).timeout(Duration(seconds: 10)).
3. Проверь r.statusCode == 200, иначе бросай Exception с кодом.
4. final list = (jsonDecode(utf8.decode(r.bodyBytes)) as List).map(Item.fromJson).toList().
5. В UI: FutureBuilder или AsyncValue из Riverpod, три состояния: загрузка, данные, ошибка.
6. Для Android-эмулятора локальный сервер доступен как 10.0.2.2, не localhost.
errors:
- Нет таймаута: вечная крутилка.
- Без utf8.decode кириллица превращается в крякозябры.
- Android 9+: http без s блокируется.
check:
- Выключенная сеть показывает ошибку и «Повторить».
- Кириллица в ответе читается нормально.

### сеть-и-офлайн-кэш
name: Сеть, кэш и офлайн-режим
keys: офлайн, кэш, нет интернета, retrofit, urlsession, синхронизация, offline first, повтор запроса
desc: Как приложение остаётся живым без интернета.
when: Приложение показывает данные из сети и должно переживать плохую связь.
steps:
1. Сначала показывай сохранённое из локальной базы, потом обновляй из сети (offline-first).
2. Таймаут на подключение 10–15 с, на чтение 30 с.
3. Повторы только для GET и безопасных запросов: 3 попытки с паузой 1, 2, 4 секунды.
4. Следи за сетью: NWPathMonitor (iOS), ConnectivityManager (Android).
5. Действия без сети (лайк, заметка) клади в очередь и отправляй при появлении связи.
6. Показывай «последнее обновление: …» и ошибку мелким баннером, не пустым экраном.
errors:
- Повтор POST платежа: двойное списание.
- Бесконечный спиннер без таймаута.
check:
- Включи режим «Самолёт»: экран показывает сохранённые данные.
- После возврата сети очередь уходит без дублей.

### разрешения-и-приватность
name: Разрешения: камера, геопозиция, фото
keys: разрешение, permission, info.plist, камера, геолокация, доступ к фото, androidmanifest, privacy
desc: Как просить доступ и не получить отказ в магазине.
when: Приложению нужна камера, геопозиция, микрофон или фото.
steps:
1. iOS: в Info.plist добавь ключ с текстом причины: NSCameraUsageDescription, NSLocationWhenInUseUsageDescription, NSMicrophoneUsageDescription.
2. Android: в AndroidManifest.xml <uses-permission android:name="android.permission.CAMERA"/>, запроси во время работы.
3. Для фото из галереи бери системный PhotoPicker: разрешение не нужно.
4. Проси доступ в момент, когда пользователь нажал нужную функцию, с объяснением на своём экране.
5. Отказ — не конец: покажи, как работает без доступа, и кнопку в Настройки.
errors:
- Текст причины «Нужно для работы»: App Review отклонит.
- Запрос всех разрешений при старте.
check:
- Отказ в доступе не роняет приложение.
- Тексты причин конкретные и на языках приложения.

### иконка-и-экран-запуска
name: Иконка приложения и экран запуска
keys: иконка приложения, app icon, launch screen, splash, adaptive icon, размер иконки, экран загрузки
desc: Какие размеры нужны и как сделать запуск без белой вспышки.
when: Готовишь внешний вид приложения.
steps:
1. iOS: один файл 1024×1024 PNG без прозрачности и без скруглений, в Assets → AppIcon (Single Size).
2. Android: Adaptive icon: передний слой и фон по 108×108 dp, важное внутри центральных 66 dp; в Android Studio: New → Image Asset.
3. Запуск iOS: Launch Screen из цвета и логотипа, без текста и без анимации.
4. Android 12+: системный Splash Screen API, тема windowSplashScreenBackground и иконка.
5. Цвет фона запуска = цвет первого экрана.
6. Иконку проверь на светлом и тёмном фоне в мелком размере 60 px.
errors:
- Прозрачность в иконке iOS: загрузка в App Store Connect отклоняется.
- Мелкий текст в иконке: не читается.
check:
- Иконка читается при размере 60 px.
- Запуск без белой вспышки в тёмной теме.

### размеры-экранов-и-адаптивность
name: Размеры экранов и адаптивность
keys: размеры экранов, адаптивная вёрстка, safe area, планшет, ipad, складной, dp, iphone se
desc: Как интерфейс держится на малых и больших экранах.
when: Экран «уезжает», обрезается вырезом или плохо смотрится на планшете.
steps:
1. Не задавай размеры в пикселях жёстко: SwiftUI — stack и frame(maxWidth: .infinity); Compose — Modifier.fillMaxWidth; Flutter — Expanded.
2. Уважай безопасные зоны: SwiftUI не отключай safe area для контента; Compose — WindowInsets / enableEdgeToEdge().
3. Минимальная цель нажатия: 44 pt на iOS, 48 dp на Android.
4. Проверь минимум: iPhone SE (375 pt в ширину) и маленький Android 320 dp.
5. Планшет: до ~600 dp один столбец, дальше список + деталь (NavigationSplitView / ListDetailPaneScaffold).
errors:
- Кнопка под вырезом или жестовой полосой.
- Одна растянутая колонка на iPad.
check:
- Прогон на 3 размерах: SE, обычный, планшет.
- Ничего не обрезано при крупном шрифте.

### производительность-и-утечки-памяти
name: Производительность и утечки памяти
keys: тормозит, лаги, утечка памяти, memory leak, instruments, android profiler, 60 fps, retain cycle, ANR
desc: Как найти, почему приложение тормозит и растёт в памяти.
when: Скролл дёргается, приложение греется или падает по памяти.
steps:
1. Запускай профилирование на реальном телефоне в release-режиме.
2. iOS: Xcode → Product → Profile (Cmd+I) → Time Profiler, Allocations, Leaks.
3. Android: Android Studio → Profiler (CPU, Memory); Flutter: DevTools → Performance.
4. Кадр должен укладываться в 16 мс (60 fps) или 8 мс (120 Гц).
5. Утечки: на iOS цикл через замыкание — используй [weak self]; на Android не держи Activity/Context в синглтонах, используй applicationContext.
errors:
- Замерять в debug: цифры хуже реальных.
- Тяжёлая работа в главном потоке.
check:
- Откройте и закройте экран 10 раз: память возвращается к исходной.
- Скролл без пропущенных кадров.

### app-store-connect-и-testflight
name: App Store Connect и TestFlight
keys: app store connect, testflight, бета тест ios, загрузить сборку, архив, xcode organizer, bundle id, тестировщики
desc: Путь от архива в Xcode до тестировщиков на телефоне.
when: Первая загрузка iOS-сборки.
steps:
1. Нужен аккаунт Apple Developer Program (99 USD в год, платное, но обязательное для магазина).
2. developer.apple.com → Identifiers → создай App ID с bundle id (com.имя.приложение).
3. appstoreconnect.apple.com → Apps → + New App: имя, язык, bundle id, SKU.
4. В Xcode: устройство Any iOS Device → Product → Archive → Distribute App → App Store Connect → Upload.
5. Через 5–30 мин сборка в TestFlight после обработки; ответь на вопрос про шифрование.
errors:
- Тот же номер сборки: загрузка отклоняется.
- Не принят вопрос про экспорт шифрования: сборка висит.
check:
- Сборка со статусом Ready to Test.
- Тестер ставит её из приложения TestFlight.

### google-play-console-и-тестовые-дорожки
name: Google Play Console и тестовые дорожки
keys: google play console, внутреннее тестирование, закрытое тестирование, closed testing, production, 12 тестировщиков, aab, дорожки
desc: Как выпустить Android-приложение через тестовые дорожки.
when: Первая публикация в Google Play.
steps:
1. Аккаунт разработчика: разовый взнос 25 USD (платный, но обязательный).
2. Play Console → Create app, заполни разделы Dashboard: политика, Data safety, возрастной рейтинг.
3. Загружай только .aab (Release → Testing → Internal testing → Create new release).
4. Internal testing — до 100 человек, без проверки, проверка за минуты.
5. Для нового личного аккаунта перед Production нужно закрытое тестирование: сейчас требуют минимум 12 тестировщиков на 14 дней подряд — сверься с текущими правилами в консоли.
errors:
- Не заполнен Data safety: релиз заблокирован.
- Targeting старого API: Play требует свежий target SDK.
check:
- Тестер ставит сборку по ссылке из дорожки.
- Все пункты Dashboard имеют зелёную галочку.

### скриншоты-и-описание-в-магазине
name: Скриншоты и описание в магазине
keys: скриншоты app store, описание приложения, aso, название приложения, ключевые слова, листинг, превью, иконка магазина
desc: Как оформить страницу приложения, чтобы её установили.
when: Заполняешь карточку приложения в App Store или Google Play.
steps:
1. Название до 30 знаков с главным словом: «Заметки — быстрый дневник».
2. iOS: поле Keywords до 100 знаков через запятую без пробелов, не повторяй слова из названия.
3. Первые 2–3 скриншота продают: крупная фраза пользы сверху и сам экран.
4. iOS: нужны скриншоты для самого большого iPhone (6.9" или 6.5") и iPad, если поддерживаешь; Google Play: минимум 2, телефон 9:16.
5. Описание: первые 2 строки — главная польза, дальше список функций.
errors:
- Скриншоты показывают пустое состояние.
- Размытые скриншоты из чужого устройства с другим форматом.
check:
- Страница понятна за 5 секунд без чтения описания.
- Размеры скриншотов приняты консолью без ошибок.

### версии-и-обновления-приложения
name: Версии и обновления приложения
keys: версия приложения, build number, versionCode, обновление, принудительное обновление, релиз, поэтапный выпуск, hotfix
desc: Как нумеровать версии и безопасно выкатывать обновления.
when: Готовишь новую версию или срочное исправление.
steps:
1. Версия для людей 1.4.2 (мажор.минор.исправление), номер сборки только растёт: iOS CFBundleVersion, Android versionCode.
2. Перед каждым релизом: тесты, тестовая сборка в TestFlight / internal.
3. Поэтапный выпуск: iOS Phased Release (7 дней), Google Play — staged rollout 10% → 50% → 100%.
4. Следи за crash-free пользователями в Crashlytics: меньше 99% — останови выпуск.
5. Для критичных ошибок на сервере держи флаг минимальной версии и экран «Обновите приложение».
errors:
- Небрежная «версия 1.0.1 исправления» на каждый релиз.
- Серверное API без обратной совместимости ломает старые версии.
check:
- Старая версия продолжает работать с новым сервером.
- Номер сборки больше предыдущей во всех каналах.

### глубокие-ссылки-deep-links
name: Глубокие ссылки: deep links и universal links
keys: deep link, universal links, app links, ссылка в приложение, url scheme, открыть приложение по ссылке
desc: Чтобы ссылка с сайта открывала нужный экран приложения.
when: Нужны ссылки из писем, пушей, рекламы или сайта.
steps:
1. Бери https-ссылку (example.com/item/5), а не схему myapp://.
2. iOS: в Xcode Signing & Capabilities → Associated Domains → applinks:example.com; на сайте файл /.well-known/apple-app-site-association (JSON, без расширения, по https).
3. Android: intent-filter с android:autoVerify="true" на твой домен; на сайте /.well-known/assetlinks.json с SHA-256 ключа.
4. В коде разбери путь и открой нужный экран: SwiftUI .onOpenURL, Compose navDeepLink, go_router сам.
errors:
- AASA-файл за редиректом или с неверным типом: iOS его игнорирует.
- Отпечаток отладочного ключа вместо релизного в assetlinks.
check:
- Из Заметок или Сообщений тап по ссылке открывает приложение.
- adb shell am start -a android.intent.action.VIEW -d <ссылка> открывает экран.

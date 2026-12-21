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

### состояние-state-observable-swiftui
name: Состояние в SwiftUI: @State и @Observable
keys: state, observable, binding, состояние swiftui, view не обновляется, observableobject, environment, bindable
desc: Какой способ хранить данные выбрать, чтобы экран сам перерисовывался.
when: Экран не обновляется или не знаешь, где хранить данные.
steps:
1. Простое значение внутри одного экрана (счётчик, текст поля): @State private var.
2. Передаёшь значение дочернему экрану на изменение: @Binding, на входе пишешь $name.
3. Общая модель: класс с макросом @Observable (Swift 5.9+, iOS 17+), view читает свойства напрямую.
4. Создаёшь модель в экране-владельце через @State var model = Model(); в дочерний передаёшь параметром.
5. Для общей на всё приложение: .environment(model) и @Environment(Model.self).
errors:
- @State на классе из чужого экрана: данные «пропадают» при пересоздании.
- Менять состояние не из главного потока (@MainActor).
check:
- Изменил свойство: экран перерисовался сам.
- Нет ворнингов о публикации изменений из фона.

### навигация-navigationstack
name: Навигация NavigationStack
keys: navigationstack, navigationlink, переход между экранами, push, sheet, path, navigationdestination, назад
desc: Переходы между экранами в SwiftUI с типобезопасным путём.
when: Нужны переходы вперёд-назад и модальные окна.
steps:
1. Оберни корень в NavigationStack { … }.
2. Ссылка: NavigationLink(value: item) { Text(item.name) }.
3. Приёмник: .navigationDestination(for: Item.self) { item in DetailView(item: item) }.
4. Для кода: @State var path = NavigationPath(); NavigationStack(path: $path); path.append(item).
5. Назад в корень: path = NavigationPath().
6. Модалка: .sheet(item: $selected) { … }, закрыть через @Environment(\.dismiss).
errors:
- NavigationView: он устарел, берём NavigationStack.
- NavigationLink без value внутри List: лишние перерисовки.
check:
- Свайп от левого края возвращает назад.
- Путь восстанавливается после смены экрана без дублей.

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

### загрузка-данных-async-await-swift
name: Загрузка данных: async/await в Swift
keys: urlsession, async await, task, загрузить json, codable, swift сеть, ошибка загрузки, .task
desc: Скачать данные с сервера и показать с состояниями загрузки и ошибки.
when: Экрану нужны данные из сети.
steps:
1. Модель: struct Post: Codable, Identifiable.
2. func load() async throws -> [Post] { let (data, resp) = try await URLSession.shared.data(from: url) … }.
3. Проверь (resp as? HTTPURLResponse)?.statusCode == 200, иначе бросай свою ошибку.
4. Декод: try JSONDecoder().decode([Post].self, from: data); для snake_case: decoder.keyDecodingStrategy = .convertFromSnakeCase.
5. В экране: .task { await model.load() }; хранишь enum состояния: loading, loaded, failed.
errors:
- Ловить ошибку и молчать: экран пустой без объяснения.
- Запускать Task {} в init View: загрузка дублируется.
check:
- Выключи сеть: показывается ошибка и кнопка «Повторить».
- Быстрый уход с экрана отменяет запрос (.task сам отменяет).

### хранение-данных-swiftdata-userdefaults
name: Хранение: SwiftData и UserDefaults
keys: swiftdata, userdefaults, appstorage, хранить данные, база ios, model, query, сохранить настройки
desc: Куда класть настройки, а куда списки данных.
when: Нужно сохранить что-то между запусками.
steps:
1. Мелкие настройки (тема, флаг, имя): @AppStorage("key") var x = false.
2. Списки и связи: SwiftData (iOS 17+): класс с @Model, в App: .modelContainer(for: Item.self).
3. Чтение: @Query(sort: \Item.date) var items: [Item].
4. Запись: @Environment(\.modelContext) var ctx; ctx.insert(item); удаление ctx.delete(item).
5. Секреты (токены, пароли) только в Keychain, не в UserDefaults.
6. При смене схемы делай VersionedSchema и миграцию заранее.
errors:
- Токен в UserDefaults: читается из бэкапа.
- Менять схему @Model без миграции: приложение падает у старых пользователей.
check:
- Закрой и открой приложение: данные на месте.
- В Settings → Reset на симуляторе всё чисто стартует.

### тёмная-тема-и-цвета-ios
name: Тёмная тема и цвета в iOS
keys: тёмная тема, dark mode, colorscheme, assets цвета, системные цвета, светлая тема, semantic colors
desc: Как сделать приложение, которое нормально выглядит в светлой и тёмной теме.
when: Экраны выглядят плохо в тёмной теме или цвета заданы жёстко.
steps:
1. Для текста и фонов бери системные: .primary, .secondary, Color(.systemBackground).
2. Свои цвета: Assets → + → Color Set, задай Any и Dark значения.
3. В коде Color("Brand"); не используй Color.white/black под фон и текст.
4. Иконки SF Symbols красятся сами: Image(systemName: "star.fill").foregroundStyle(.tint).
5. Превью обеих тем: #Preview { V().preferredColorScheme(.dark) }.
6. Контраст текста к фону не ниже 4.5:1.
errors:
- Белый жёсткий фон под карточкой в тёмной теме.
- PNG-картинки с чёрным текстом без тёмной версии.
check:
- Переключи тему в Simulator (Cmd+Shift+A): всё читается.
- Нет «белых вспышек» при переходе между экранами.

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

### flutter-виджеты-и-раскладка
name: Flutter: виджеты и раскладка
keys: flutter, виджет, statelessWidget, row column, expanded, scaffold, раскладка flutter, padding
desc: Из чего собирается экран во Flutter и как не ловить переполнение.
when: Строишь экран на Flutter.
steps:
1. Новый проект: flutter create myapp; запуск flutter run.
2. Экран: Scaffold(appBar: AppBar(title: Text('Заметки')), body: …).
3. Раскладка: Column и Row; детям, которым нужно место, оборачивай в Expanded.
4. Отступы: Padding(padding: EdgeInsets.all(16), child: …); пустое место SizedBox(height: 8).
5. Длинный список: ListView.builder(itemCount: n, itemBuilder: (c, i) => …).
6. Выноси куски в отдельные const-виджеты: меньше перерисовок.
errors:
- «RenderFlex overflowed»: Text в Row без Expanded или Flexible.
- Column в ListView без высоты: unbounded height.
- Всё в одном build на 500 строк.
check:
- На узком и широком экране нет жёлто-чёрных полос переполнения.
- flutter analyze без ошибок.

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

### flutter-сборка-под-ios-и-android
name: Flutter: сборка под iOS и Android
keys: flutter build, apk, appbundle, ipa, flutter doctor, релизная сборка, сборка flutter, aab
desc: Как получить релизные файлы для магазинов из одного проекта.
when: Готов выпускать приложение.
steps:
1. flutter doctor: всё зелёное, у Android лицензии принять командой flutter doctor --android-licenses.
2. Версия в pubspec.yaml: version: 1.0.0+1, плюс-число — номер сборки.
3. Android: flutter build appbundle --release, результат build/app/outputs/bundle/release/app-release.aab.
4. iOS (нужен Mac и Xcode): flutter build ipa --release, затем загрузка через Xcode Organizer или Transporter.
5. Иконки: пакет flutter_launcher_icons; экран запуска: flutter_native_splash.
errors:
- Забыл поднять номер сборки: магазин отклонит загрузку.
- Тестировал только debug: релиз ведёт себя иначе.
check:
- .aab и .ipa собрались без ошибок.
- Release-версия запускается на реальном телефоне.

### архитектура-мобильного-приложения
name: Архитектура мобильного приложения
keys: архитектура, mvvm, mvi, слои, repository, clean architecture, как разложить код, viewmodel
desc: Простая трёхслойная схема, которая держит код в порядке.
when: Приложение выросло из одного экрана.
steps:
1. UI-слой: экраны, только показывают состояние и отправляют события.
2. ViewModel / модель экрана: держит UiState, вызывает репозитории.
3. Репозиторий: единственный источник данных, решает «сеть или кэш».
4. Источники: API-клиент и локальная база, о них UI не знает.
5. Зависимости передавай через конструктор; интерфейс репозитория позволяет подставить фейк в тестах.
6. Одна фича — одна папка: экран, модель, репозиторий вместе.
errors:
- Сетевой код прямо в экране.
- Слои ради слоёв: для 3 экранов хватит экран, модель и репозиторий.
check:
- Репозиторий проверяется тестом без запуска интерфейса.
- Смена источника данных не трогает экраны.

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

### пуш-уведомления
name: Push-уведомления
keys: push, уведомления, apns, fcm, firebase cloud messaging, токен устройства, пуш не приходит, notifications
desc: Как подключить пуши на iOS и Android и найти, почему не приходят.
when: Нужны уведомления вне приложения.
steps:
1. iOS: в Apple Developer создай ключ APNs (.p8), в Xcode добавь Signing & Capabilities → Push Notifications.
2. Android 13+: запроси разрешение POST_NOTIFICATIONS и создай канал NotificationChannel.
3. Бесплатный общий слой для обеих — Firebase Cloud Messaging: загрузи в него .p8 и google-services.json.
4. Получи токен устройства и отправь на свой сервер; обновляй его при смене.
5. Тестовый пуш: консоль Firebase → Messaging → New campaign → Test message.
errors:
- Тест на симуляторе iOS без учёта лимитов: проверяй на реальном телефоне.
- Токен привязан к dev-среде, а пуш шлёшь в production.
check:
- Пуш доходит при закрытом приложении.
- Тап по пушу открывает нужный экран.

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

### доступность-мобильного-приложения
name: Доступность: VoiceOver, TalkBack, шрифты
keys: доступность, accessibility, voiceover, talkback, dynamic type, контраст, описание для экранного диктора
desc: Чтобы приложением могли пользоваться слабовидящие и все остальные.
when: Готовишь релиз или проверяешь качество экрана.
steps:
1. Подпиши кнопки-иконки: SwiftUI .accessibilityLabel("Закрыть"), Compose contentDescription = "Закрыть", Flutter Semantics(label: …).
2. Не фиксируй размер шрифта: iOS Dynamic Type (стили .body, .title), Android sp, не dp.
3. Контраст текста не ниже 4.5:1, крупного — 3:1.
4. Не показывай смысл только цветом: добавь значок или текст.
5. Зона нажатия 44 pt / 48 dp.
errors:
- Картинка-кнопка без подписи: диктор говорит «кнопка».
- Фиксированная высота строки: крупный шрифт обрезается.
check:
- Главный сценарий проходится только с диктором.
- При максимальном шрифте текст не обрезан.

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

### тесты-мобильного-приложения
name: Тесты мобильного приложения
keys: тесты, unit тест, ui тест, xctest, junit, espresso, flutter test, compose test, тестирование приложения
desc: Какие тесты писать в первую очередь.
when: Приложение растёт и ломается при правках.
steps:
1. Основа — юнит-тесты логики: ViewModel и репозитории; iOS: XCTest / Swift Testing, Android: JUnit, Flutter: flutter test.
2. Сеть подменяй фейком через интерфейс, не ходи в реальный API.
3. Корутины: runTest из kotlinx-coroutines-test; Swift: async-тесты через await.
4. UI-тесты на 3–5 главных сценариев: XCUITest, Compose createComposeRule, Flutter integration_test.
5. Запускай в CI на каждый push (GitHub Actions).
6. Баг нашёл — сначала пиши тест, который его воспроизводит.
errors:
- Много хрупких UI-тестов и ни одного юнит-теста.
- Тесты, зависящие от реальной сети и времени.
check:
- Тесты проходят в режиме «Самолёт».
- Сломал логику намеренно: хотя бы один тест краснеет.

### аналитика-и-сбои-crashlytics
name: Аналитика и сбои: Crashlytics
keys: crashlytics, аналитика, firebase analytics, краши, сбои, sentry, события, отчёт о падении, символы
desc: Как узнавать о падениях и поведении пользователей.
when: Приложение вышло к людям или готовишься к релизу.
steps:
1. Подключи Firebase (бесплатный уровень): GoogleService-Info.plist для iOS, google-services.json для Android.
2. Добавь Crashlytics; на iOS в Build Phases скрипт загрузки dSYM, иначе стеки нечитаемые.
3. На Android загружай mapping-файл (R8) — плагин Crashlytics делает это сам.
4. События: 10–15 ключевых (регистрация, покупка, первый успех), с короткими именами.
5. Не отправляй личные данные (имя, телефон, текст сообщений).
6. Предупреди пользователя в политике конфиденциальности и в анкете магазина.
errors:
- dSYM не загружены: стек из адресов.
- Сотни мелких событий без цели.
check:
- Тестовый краш (fatalError / throw) виден в консоли за 5 минут.
- Стек читается с именами функций.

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

### app-review-частые-отказы
name: App Review: частые отказы Apple
keys: app review, отказ apple, rejected, guideline 2.1, 4.3, 5.1.1, отклонили приложение, проверка apple
desc: Что чаще всего вызывает отказ и как подготовиться.
when: Перед отправкой на проверку или после отказа.
steps:
1. Дай ревьюеру рабочий тестовый логин или кнопку входа без регистрации (guideline 2.1).
2. Приложение не должно падать и содержать пустые экраны или «скоро» (2.1).
3. Нужна политика конфиденциальности по ссылке и точные ответы в App Privacy (5.1.1).
4. Вход через сторонние сервисы — добавь Sign in with Apple (4.8), если нет исключений.
5. Приложение-обёртка сайта или копия шаблона получает отказ (4.2, 4.3): нужна своя польза.
errors:
- Тестовый аккаунт не работает или требует код на чужую почту.
- Описание обещает то, чего нет в приложении.
check:
- Свежая установка проходит все экраны без падений.
- Политика и поддержка открываются по ссылкам.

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

### подпись-приложения-ios-и-android
name: Подпись приложения: сертификаты и ключи
keys: подпись приложения, keystore, signing, сертификат, provisioning profile, play app signing, потерял ключ, upload key
desc: Как подписать сборку и не потерять доступ к приложению.
when: Готовишь релизную сборку или перенос на другой компьютер.
steps:
1. iOS: Xcode → Signing & Capabilities → Automatically manage signing, выбери Team.
2. Android: создай ключ keytool -genkey -v -keystore upload.jks -keyalg RSA -keysize 2048 -validity 10000 -alias upload.
3. Включи Play App Signing: Google хранит ключ подписи, у тебя только upload key.
4. Пароли и .jks храни в менеджере паролей и в двух копиях, не в git.
5. В build.gradle.kts читай пароли из файла key.properties вне репозитория.
errors:
- Ключ закоммичен в публичный репозиторий.
- Единственная копия .jks на старом ноутбуке.
check:
- Релиз подписан: apksigner verify или проверка в Organizer без ошибок.
- Сборка воспроизводится на втором компьютере.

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

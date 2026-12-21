# область: мобильная разработка

### выбор-подхода-к-мобильному-приложению
name: Выбрать подход к мобильному приложению
keys: swift, kotlin, flutter, react native, pwa, нативно, кроссплатформа, с чего начать
desc: Понятно, какой стек взять под твою задачу.
when: Решаешь, как делать первое приложение.
steps:
1. Нативно (Swift/SwiftUI для iOS, Kotlin/Compose для Android): лучшая скорость и доступ ко всем функциям, но два кода.
2. Flutter (Dart): один код на обе платформы, свой отрисовщик, одинаковый вид. Минус: язык Dart и больший размер.
3. React Native (JS/TS): один код, настоящие нативные элементы; удобно, если знаешь React.
4. PWA: сайт, который ставится на экран. Без магазинов и 99 $, но ограничены push на iOS и доступ к железу.
5. Для простого контентного приложения начни с PWA или Flutter; для iPhone-only и виджетов — SwiftUI.
errors:
- Брать нативно оба магазина сразу: сначала одна платформа.
- Выбирать по моде, а не по своему языку: бери, что уже знаешь.
check:
- Можешь в одной фразе объяснить, почему выбран именно этот стек.

### xcode-первый-проект-swiftui
name: Xcode: первый проект на SwiftUI
keys: xcode, swiftui, новый проект, hello world, ios app, создать приложение
desc: Рабочее приложение-заготовка на iPhone-симуляторе.
when: Начинаешь первое iOS-приложение на Mac.
steps:
1. Установи Xcode из App Store (большой, несколько ГБ).
2. File → New → Project → iOS → App. Interface: SwiftUI, Language: Swift.
3. Задай Product Name и Organization Identifier вида `com.твоёимя`.
4. Открой `ContentView.swift`: там `struct ContentView: View` и `body`.
5. Справа Canvas показывает превью; если закрыт — Editor → Canvas.
6. Выбери симулятор сверху и нажми Cmd+R.
errors:
- Превью не работает: Cmd+Option+P или перезапусти Canvas; проверь ошибки сборки.
- «No such module»: цель сборки не та или пакет не добавлен.
check:
- В симуляторе виден экран с текстом «Hello, world!».

### swiftui-вёрстка-vstack-hstack-zstack
name: SwiftUI: вёрстка стеками
keys: vstack, hstack, zstack, spacer, padding, swiftui layout, вёрстка
desc: Экран из элементов в столбец, строку и стопку.
when: Нужно разместить элементы на экране SwiftUI.
steps:
1. `VStack` — по вертикали, `HStack` — по горизонтали, `ZStack` — друг на друге.
2. Параметры: `VStack(alignment: .leading, spacing: 12) { ... }`.
3. `Spacer()` раздвигает элементы, `.padding()` даёт отступы.
4. Размер: `.frame(maxWidth: .infinity)`; фон: `.background(Color.blue)`.
5. Порядок модификаторов важен: `.padding().background(...)` не то же, что наоборот.
6. Длинное содержимое оберни в `ScrollView`.
errors:
- Ничего не видно в ZStack: элемент закрыт верхним; смени порядок.
- Контент уходит под вырез: не отключай safe area без причины.
check:
- На симуляторах маленького и большого iPhone вёрстка не ломается.

### swiftui-состояние-state-binding-observable
name: SwiftUI: состояние @State, @Binding, @Observable
keys: state, binding, observable, observableobject, состояние swiftui, обновление экрана
desc: Экран сам перерисовывается при изменении данных.
when: Нужна кнопка-счётчик, форма или общая модель данных.
steps:
1. `@State private var count = 0` — локальное состояние view.
2. Меняешь `count += 1` — SwiftUI сам перерисует body.
3. Передать дочернему view: `Child(value: $count)` и в нём `@Binding var value: Int`.
4. Общая модель: `@Observable class Store { var items: [String] = [] }` (iOS 17+).
5. Во view: `@State private var store = Store()`; в дочерних — просто параметр `let store: Store`.
6. Для iOS 16 и ниже вместо @Observable — `ObservableObject` + `@Published` + `@StateObject`.
errors:
- Изменение не видно: меняешь обычную переменную вместо @State.
- Модель создаётся заново при каждой перерисовке: держи её в @State/@StateObject.
check:
- Нажатие на кнопку меняет текст на экране без перезапуска.

### swiftui-списки-и-навигация
name: SwiftUI: списки и NavigationStack
keys: list, navigationstack, navigationlink, foreach, переход между экранами, список
desc: Список строк с переходом на экран подробностей.
when: Нужен список элементов и экран детали.
steps:
1. Модель: `struct Item: Identifiable { let id = UUID(); var title: String }`.
2. Оберни в `NavigationStack { ... }` на верхнем уровне.
3. `List(items) { item in NavigationLink(item.title) { DetailView(item: item) } }`.
4. Заголовок: `.navigationTitle("Статьи")`.
5. Удаление: `.onDelete` внутри `ForEach`; поиск: `.searchable(text: $query)`.
6. Программная навигация: `NavigationStack(path: $path)` и `.navigationDestination(for:)`.
errors:
- NavigationLink не работает: нет NavigationStack выше по дереву.
- Строки мигают: id меняется на каждый запуск — делай стабильный id.
check:
- Тап по строке открывает деталь, кнопка «Назад» возвращает.

### swiftui-загрузка-данных-urlsession
name: SwiftUI: загрузка данных через async/await
keys: urlsession, async await, codable, json, загрузка данных, api запрос swift
desc: Приложение получает JSON из сети и показывает его.
when: Нужно подтянуть данные с сервера.
steps:
1. Модель: `struct Post: Codable, Identifiable { let id: Int; let title: String }`.
2. `let (data, _) = try await URLSession.shared.data(from: url)`.
3. `let posts = try JSONDecoder().decode([Post].self, from: data)`.
4. Вызов из view: `.task { await load() }`, результат — в `@State`.
5. Обрабатывай состояния: загрузка, ошибка, пусто.
6. Если приходит snake_case: `decoder.keyDecodingStrategy = .convertFromSnakeCase`.
errors:
- Обновление UI не с главного потока: помечай модель `@MainActor`.
- HTTP-адрес блокируется: нужен HTTPS (ATS), http только как исключение.
check:
- Без интернета видно сообщение об ошибке, а не белый экран.

### хранение-данных-userdefaults-swiftdata
name: Хранение данных: UserDefaults и SwiftData
keys: userdefaults, swiftdata, appstorage, core data, сохранить данные, база в приложении
desc: Настройки и данные сохраняются между запусками.
when: Нужно запомнить настройку или хранить свои записи.
steps:
1. Мелкие настройки: `@AppStorage("dark") var dark = false` — хранится в UserDefaults.
2. Не клади в UserDefaults пароли и токены — для них Keychain.
3. Свои записи: SwiftData (iOS 17+). Класс с макросом `@Model`.
4. В App: `.modelContainer(for: Note.self)`.
5. Во view: `@Query var notes: [Note]` и `@Environment(\.modelContext)`; `context.insert(note)`.
6. Для iOS 16 и старше смотри Core Data (сложнее).
errors:
- Крэш после смены полей модели: нужна миграция; в разработке удали приложение с симулятора.
- Данные не сохраняются: вставка не в тот context.
check:
- Закрой и открой приложение: записи на месте.

### запуск-на-симуляторе-и-своём-iphone
name: Запуск приложения на симуляторе и на своём iPhone
keys: симулятор, run on device, iphone, developer mode, запуск на телефоне, xcode device
desc: Приложение работает на реальном телефоне без платного аккаунта.
when: Хочешь проверить приложение на настоящем iPhone.
steps:
1. Симулятор: выбери модель сверху в Xcode, Cmd+R.
2. Для телефона: подключи кабелем, нажми «Доверять».
3. Xcode → Settings → Accounts → добавь свой Apple ID (бесплатно).
4. Target → Signing & Capabilities → Team = твой аккаунт, включи Automatically manage signing.
5. На iPhone: Настройки → Конфиденциальность и безопасность → Режим разработчика.
6. Выбери устройство и Cmd+R; на телефоне доверяй разработчика в Настройки → Основные → VPN и управление устройством.
errors:
- Bundle ID занят: поменяй идентификатор на уникальный.
- Бесплатный профиль живёт ~7 дней: запусти заново.
check:
- Иконка приложения появилась на телефоне и запускается.

### иконка-приложения-ios-и-размеры
name: Иконка приложения iOS и размеры
keys: иконка, app icon, assets, 1024, размер иконки, appicon
desc: Правильная иконка без отказа при загрузке.
when: Готовишь иконку перед TestFlight или App Store.
steps:
1. Сделай квадрат 1024×1024 px, PNG, без прозрачности и без скруглений: углы iOS сделает сама.
2. В Xcode открой `Assets.xcassets` → AppIcon.
3. Современный Xcode принимает одну картинку 1024 и сам делает остальные размеры.
4. Не клади мелкий текст и тонкие линии: иконка читается на 60 px.
5. Проверь на симуляторе в светлой и тёмной теме.
errors:
- Отказ из-за альфа-канала: сохрани PNG без прозрачности.
- Свои скругления: убери, иначе уголки будут чёрными.
check:
- Иконка видна на домашнем экране и в Spotlight без артефактов.

### подпись-и-сертификаты-простыми-словами
name: Подпись и сертификаты iOS простыми словами
keys: signing, сертификат, provisioning profile, team id, bundle id, подпись приложения
desc: Понимаешь, зачем подпись и что чинить при ошибках.
when: Xcode ругается на signing или готовишь релиз.
steps:
1. Сертификат — доказательство, что приложение от тебя.
2. Bundle ID — уникальное имя приложения, например `com.Owner.app`.
3. Provisioning profile связывает сертификат, Bundle ID и устройства.
4. Включи Automatically manage signing — Xcode создаст всё сам.
5. Для App Store нужен платный Apple Developer Program: 99 $/год.
6. Для себя на телефоне хватит бесплатного Apple ID.
errors:
- «No signing certificate»: добавь аккаунт в Settings → Accounts и выбери Team.
- Конфликт профиля: смени Bundle ID или нажми Download Manual Profiles.
check:
- Archive собирается без красных ошибок в Signing.

### testflight-бета-тест
name: TestFlight: раздать приложение тестировщикам
keys: testflight, бета-тест, archive, app store connect, внутреннее тестирование
desc: Друзья ставят твою сборку через TestFlight.
when: Нужно показать приложение до публикации.
steps:
1. Нужен Apple Developer Program (99 $/год).
2. В App Store Connect создай запись приложения с тем же Bundle ID.
3. В Xcode выбери Any iOS Device → Product → Archive.
4. В Organizer: Distribute App → App Store Connect → Upload.
5. Через время сборка появится в TestFlight; отметь шифрование.
6. Внутренним тестировщикам доступ сразу, внешним — после краткой проверки Apple; дай ссылку.
errors:
- Сборка «Processing» долго: подожди; проверь почту с ошибками.
- Тот же номер сборки: увеличь Build.
check:
- Тестировщик установил приложение из TestFlight.

### публикация-в-app-store-чек-лист
name: Публикация в App Store: чек-лист
keys: app store, публикация, скриншоты, описание, приватность, review, релиз
desc: Приложение отправлено на проверку без пропусков.
when: Готов выпускать первую версию.
steps:
1. Аккаунт Developer Program (99 $/год) и загруженная сборка.
2. Скриншоты нужных размеров (проверь актуальные в App Store Connect).
3. Название, подзаголовок, описание, ключевые слова, категория, возрастной рейтинг.
4. Ссылка на политику конфиденциальности и контакт поддержки.
5. Заполни App Privacy: какие данные собираешь.
6. Данные для входа демо-аккаунта, если есть логин.
7. Submit for Review; релиз вручную или автоматически.
errors:
- Нет политики конфиденциальности: размести страницу на сайте.
- Скриншоты не соответствуют приложению: делай настоящие.
check:
- Статус «Waiting for Review», нет предупреждений в метаданных.

### причины-отказа-app-review
name: Причины отказа в App Review
keys: app review, отказ, rejected, guideline, apple отклонил
desc: Знаешь частые причины отказа и как их избежать.
when: Apple отклонила приложение или готовишь отправку.
steps:
1. Прочитай сообщение Apple: там номер пункта Guidelines.
2. Частое: падения и баги — тестируй на реальном устройстве.
3. Неполные метаданные, заглушки, пустые экраны.
4. Нет демо-доступа к логину или он не работает.
5. Вход через сторонние сервисы без Sign in with Apple, если это требуется — проверь актуальные правила.
6. Нужна возможность удалить аккаунт внутри приложения.
7. Ответь в Resolution Center, исправь и отправь снова.
errors:
- Обещания в описании, которых нет в приложении: убери.
- Просишь права (камера, геолокация) без объяснения: добавь понятный текст в Info.plist.
check:
- Каждый пункт отказа закрыт и описан в ответе проверяющему.

### android-studio-первый-проект-compose
name: Android Studio: первый проект на Kotlin и Compose
keys: android studio, kotlin, jetpack compose, эмулятор, первый проект android
desc: Рабочее приложение на Compose в эмуляторе.
when: Начинаешь Android-приложение.
steps:
1. Скачай Android Studio с официального сайта.
2. New Project → Empty Activity (Compose).
3. Укажи имя, package вида `com.Owner.app`, minimum SDK.
4. Открой `MainActivity.kt`: функции с `@Composable`.
5. Device Manager → создай эмулятор (Apple Silicon: образ arm64).
6. Нажми Run (зелёный треугольник).
errors:
- Gradle sync падает: проверь интернет и версию JDK в настройках.
- Эмулятор медленный: проверь образ под свою архитектуру.
check:
- В эмуляторе виден экран с «Hello Android!».

### compose-вёрстка-и-состояние
name: Jetpack Compose: вёрстка и состояние
keys: compose, column, row, box, remember, mutablestate, lazycolumn
desc: Экран из Column/Row и кнопка, меняющая состояние.
when: Нужно собрать экран на Compose.
steps:
1. `Column {}` — вертикально, `Row {}` — горизонтально, `Box {}` — стопка.
2. Внешний вид: `Modifier.padding(16.dp).fillMaxWidth()`.
3. Состояние: `var count by remember { mutableStateOf(0) }`.
4. `Button(onClick = { count++ }) { Text("Нажато $count") }`.
5. Списки: `LazyColumn { items(list) { Text(it) } }`.
6. Состояние выноси наверх, а ниже передавай значение и лямбду.
errors:
- Состояние сбрасывается при повороте: используй `rememberSaveable` или ViewModel.
- Без `remember` значение обнуляется при перерисовке.
check:
- Счётчик растёт, список листается плавно.

### android-сборка-apk-aab-и-подпись
name: Android: сборка APK/AAB и подпись
keys: apk, aab, keystore, подпись android, release build, signed bundle
desc: Подписанная сборка для Google Play.
when: Готовишь релиз Android.
steps:
1. Build → Generate Signed App Bundle / APK.
2. Для Google Play выбирай AAB, APK — для ручной установки.
3. Создай keystore: пароль, alias, срок жизни.
4. Хранить keystore и пароли надо отдельно и не в git.
5. Включи Play App Signing в Google Play Console.
6. Увеличивай `versionCode` при каждой загрузке.
errors:
- Потерян keystore без Play App Signing: обновления невозможны.
- Тот же versionCode: Play отклонит загрузку.
check:
- Файл `.aab` загружен в закрытое тестирование без ошибок.

### публикация-в-google-play-чек-лист
name: Публикация в Google Play: чек-лист
keys: google play, play console, публикация android, закрытое тестирование, data safety
desc: Приложение отправлено в Play на проверку.
when: Готов выпустить Android-приложение.
steps:
1. Аккаунт Play Console: разовый взнос (проверь актуальную сумму).
2. Создай приложение, загрузи AAB.
3. Описание, иконка 512×512, скриншоты, графика заголовка.
4. Заполни Data safety, рейтинг контента и политику конфиденциальности.
5. Для новых личных аккаунтов нужен закрытый тест с тестировщиками — проверь актуальное требование.
6. Отправь на проверку и выбери этап публикации.
errors:
- Не заполнен Data safety: релиз блокируется.
- Запрашиваешь лишние разрешения: убери из манифеста.
check:
- В Play Console все пункты Dashboard отмечены выполненными.

### flutter-установка-и-первый-экран
name: Flutter: установка и первый экран
keys: flutter, dart, flutter doctor, flutter run, виджет, установка flutter
desc: Запущенный пример Flutter на симуляторе.
when: Хочешь одним кодом делать iOS и Android.
steps:
1. Установи Flutter SDK по официальной инструкции (на Mac можно `brew install --cask flutter`).
2. Выполни `flutter doctor` и поставь недостающее: Xcode, Android Studio.
3. `flutter create my_app && cd my_app`.
4. Открой симулятор и запусти `flutter run`.
5. Измени `lib/main.dart` и нажми `r` для горячей перезагрузки.
errors:
- doctor ругается на cocoapods: `brew install cocoapods`.
- Нет лицензий Android: `flutter doctor --android-licenses`.
check:
- `flutter doctor` без красных крестов, приложение запущено.

### flutter-виджеты-и-состояние
name: Flutter: виджеты и состояние
keys: statefulwidget, setstate, column, listview, flutter widget, provider, riverpod
desc: Экран со счётчиком и списком на Flutter.
when: Строишь интерфейс на Flutter.
steps:
1. Всё — виджет: `Scaffold`, `AppBar`, `Column`, `Row`, `Text`, `ElevatedButton`.
2. Неизменяемый экран: `StatelessWidget`; меняющийся — `StatefulWidget`.
3. В нём `setState(() { count++; });` перерисует виджет.
4. Списки: `ListView.builder(itemCount: n, itemBuilder: ...)`.
5. Общее состояние при росте приложения — Riverpod или Provider.
6. Навигация: `Navigator.push` или пакет `go_router`.
errors:
- setState после dispose: проверяй `mounted`.
- Все виджеты в одном файле: вынеси в отдельные классы.
check:
- Горячая перезагрузка сохраняет состояние, экран работает.

### flutter-сборка-под-ios-и-android
name: Flutter: сборка под iOS и Android
keys: flutter build, ipa, appbundle, release, flutter ios, flutter android
desc: Релизные сборки для двух магазинов.
when: Flutter-приложение готово к выпуску.
steps:
1. Задай `version: 1.0.0+1` в `pubspec.yaml`.
2. Android: `flutter build appbundle` — AAB в `build/app/outputs`.
3. Настрой подпись Android в `android/key.properties`.
4. iOS: `flutter build ipa` (нужен Mac, Xcode и подпись).
5. Иконки: пакет `flutter_launcher_icons`.
6. Загрузи в магазины как обычные сборки.
errors:
- iOS сборка падает на pods: `cd ios && pod install`.
- Release падает, debug нет: проверь разрешение INTERNET в манифесте.
check:
- Релиз-сборка запускается на реальном устройстве.

### pwa-manifest-и-service-worker
name: PWA: manifest и service worker
keys: pwa, manifest.json, service worker, установка на экран, offline, веб-приложение
desc: Сайт ставится на экран и открывается офлайн.
when: Нужно приложение без магазинов.
steps:
1. Нужен HTTPS.
2. `manifest.webmanifest`: `name`, `short_name`, `start_url`, `display: "standalone"`, `icons` (192 и 512).
3. Подключи: `<link rel="manifest" href="/manifest.webmanifest">`.
4. Для iOS добавь `apple-touch-icon` и `apple-mobile-web-app-capable`.
5. `service-worker.js`: на `install` кэшируй `caches.open('v1').then(c => c.addAll([...]))`.
6. На `fetch` отдавай кэш, иначе сеть; регистрируй: `navigator.serviceWorker.register('/service-worker.js')`.
errors:
- Старый кэш не обновляется: меняй версию кэша и чисти старый.
- Кнопки «Установить» нет: проверь manifest в DevTools → Application.
check:
- Lighthouse показывает PWA installable, сайт открывается без сети.

### push-уведомления-как-устроены
name: Push-уведомления: как устроены
keys: push, apns, fcm, firebase, уведомления, device token
desc: Понимаешь путь пуша от сервера к телефону.
when: Планируешь уведомления в приложении.
steps:
1. Приложение просит разрешение у пользователя.
2. Система выдаёт device token (iOS через APNs, Android через FCM).
3. Приложение отправляет токен на твой сервер.
4. Сервер шлёт сообщение в APNs/FCM с токеном; те доставляют на телефон.
5. Самый простой путь для двух платформ — Firebase Cloud Messaging.
6. Для iOS нужен платный Apple Developer и ключ APNs.
errors:
- Токен устарел: удаляй токены, на которые пришла ошибка.
- Просишь разрешение сразу при запуске: проси после показа пользы.
check:
- Тестовый пуш из консоли Firebase дошёл на реальный телефон.

### адаптация-под-экраны-и-safe-area
name: Адаптация под размеры экранов и safe area
keys: safe area, адаптивность, ipad, размеры экрана, dynamic type, вырез
desc: Интерфейс одинаково хорош на всех телефонах.
when: Элементы налезают на вырез или ломаются на другом экране.
steps:
1. Не задавай жёсткие размеры в пикселях; используй стеки, `Spacer`, `maxWidth`.
2. Safe area: в SwiftUI она учтена по умолчанию; фон растягивай `.ignoresSafeArea()`, контент — нет.
3. В Compose: `Modifier.safeDrawingPadding()` или `WindowInsets`.
4. Для разных ширин: SwiftUI `ViewThatFits`, Compose `WindowSizeClass`.
5. Проверяй: маленький iPhone SE, Pro Max, поворот экрана, iPad.
6. Включи крупный шрифт в настройках.
errors:
- Кнопка под home indicator: она вышла за safe area.
- Текст обрезается при крупном шрифте: разреши перенос строк.
check:
- Скриншоты на 3 размерах выглядят аккуратно.

### доступность-в-мобильном-приложении
name: Доступность в мобильном приложении
keys: accessibility, voiceover, talkback, a11y, dynamic type, контраст
desc: Приложением могут пользоваться люди с ограничениями.
when: Перед релизом проверяешь качество.
steps:
1. Подписи для картинок и кнопок: SwiftUI `.accessibilityLabel("Закрыть")`, Compose `contentDescription`.
2. Поддерживай системный размер шрифта (Dynamic Type) — не фиксируй размеры.
3. Контраст текста с фоном не ниже 4.5:1.
4. Зона нажатия не меньше 44×44 pt (iOS) или 48×48 dp (Android).
5. Не передавай смысл только цветом.
6. Включи VoiceOver/TalkBack и пройди главный сценарий.
errors:
- Кнопка-иконка без подписи: VoiceOver говорит «кнопка».
- Анимации нельзя отключить: учитывай «Уменьшение движения».
check:
- Главный сценарий проходится с включённым VoiceOver.

### тёмная-тема-в-приложении
name: Тёмная тема в приложении
keys: dark mode, тёмная тема, colorscheme, dark theme, asset catalog
desc: Приложение корректно выглядит в светлой и тёмной теме.
when: Добавляешь поддержку тёмного режима.
steps:
1. iOS: используй системные цвета (`Color.primary`, `.secondary`) и цвета из Assets с вариантами Any/Dark.
2. Не пиши `Color.white` и `Color.black` вручную для фона и текста.
3. Проверка: `.preferredColorScheme(.dark)` в превью.
4. Android: `isSystemInDarkTheme()` и `MaterialTheme(colorScheme = ...)`.
5. Картинки и логотипы подготовь в версии для тёмного фона.
6. Тени в тёмной теме почти не видны — разделяй слои цветом.
errors:
- Белый текст на белом фоне: цвет жёстко задан.
- Чисто чёрный фон с яркими цветами режет глаза: смягчи.
check:
- Все экраны читаемы в обеих темах.

### аналитика-и-сбои-crashlytics
name: Аналитика и сбои: Crashlytics обзорно
keys: crashlytics, firebase, аналитика, сбои, crash, analytics
desc: Видишь, где приложение падает и что используют.
when: Приложение вышло, нужно знать о проблемах.
steps:
1. Создай проект в Firebase (бесплатный уровень, условия проверь).
2. Добавь приложение, скачай `GoogleService-Info.plist` (iOS) или `google-services.json` (Android).
3. Подключи SDK Firebase и Crashlytics.
4. На iOS в Build Phase добавь скрипт загрузки dSYM.
5. Тест: вызови тестовый крэш и посмотри его в консоли.
6. События аналитики собирай минимально: открытие, ключевое действие.
errors:
- Крэши без читаемого стека: не загружены dSYM или mapping.
- Собираешь личные данные: укажи это в политике и в App Privacy.
check:
- Тестовый сбой появился в консоли Crashlytics.

### локализация-ru-uz-en
name: Локализация приложения: ru, uz, en
keys: локализация, localization, strings, string catalog, перевод, узбекский
desc: Приложение на русском, узбекском и английском.
when: Нужно несколько языков интерфейса.
steps:
1. iOS: проект → Info → Localizations → добавь ru, uz, en.
2. Используй String Catalog `Localizable.xcstrings`: Xcode сам находит строки `Text("Привет")`.
3. Android: `res/values/strings.xml`, `values-ru`, `values-uz`.
4. Не склеивай фразы кусками: нужны целые строки с подстановками.
5. Даты, числа и валюту форматируй системными средствами.
6. Для uz реши заранее: латиница или кириллица — и дай выбор, если нужно.
errors:
- Текст не влезает: делай гибкую вёрстку.
- Формы множественного числа: используй plural-правила.
check:
- В системе с языком ru, uz и en виден правильный перевод.

### виджет-для-iphone-обзорно
name: Виджет для iPhone: обзор
keys: widgetkit, виджет, widget, timeline, app group, ios widget
desc: Понимаешь, как сделать виджет на домашний экран.
when: Хочешь показывать данные приложения на домашнем экране.
steps:
1. File → New → Target → Widget Extension.
2. Виджет — отдельный SwiftUI-таргет на WidgetKit.
3. Данные задаёт `TimelineProvider`: список записей по времени.
4. Вид — обычный SwiftUI, но без прокрутки и сложных анимаций.
5. Общие данные с приложением — через App Group (`UserDefaults(suiteName:)`).
6. Обновить: `WidgetCenter.shared.reloadAllTimelines()`.
errors:
- Виджет пуст: нет общих данных через App Group.
- Ждёшь обновления каждую секунду: система ограничивает частоту.
check:
- Виджет добавлен на экран и показывает данные приложения.

### мобильное-приложение-для-блога-первая-версия
name: Приложение для блога или канала: первая версия
keys: приложение для блога, mvp, первая версия, канал, контент приложение
desc: Понятный минимум первой версии приложения блогера.
when: Хочешь приложение для аудитории.
steps:
1. Реши главную пользу: читать, смотреть, получать уведомления о новом.
2. Лента материалов с загрузкой из твоего API или RSS.
3. Экран материала: текст, видео-ссылка, поделиться.
4. Push о новом выпуске (после первой версии, если сложно).
5. Ссылки на соцсети и поддержку.
6. Без регистрации в первой версии: меньше трения и меньше проверок.
7. Потом: избранное, офлайн, поиск.
errors:
- Много функций сразу: релиз не выходит месяцами.
- Приложение — копия сайта без пользы: нужна причина ставить его.
check:
- Версия решает одну задачу, и её можно показать за 30 секунд.

### типичные-ошибки-первого-приложения
name: Типичные ошибки первого мобильного приложения
keys: ошибки новичка, первое приложение, что не так, чек-лист ошибок
desc: Избегаешь самых частых промахов новичка.
when: Перед релизом первого приложения.
steps:
1. Тестируй только на симуляторе: проверь на реальном телефоне.
2. Игнорируешь плохой интернет: добавь загрузку, ошибки, повтор.
3. Секреты и ключи в коде приложения: храни на сервере.
4. Нет политики конфиденциальности и удаления аккаунта.
5. Слишком много разрешений: проси только нужное.
6. Теряешь подпись или keystore: сделай копию в надёжном месте.
7. Выпускаешь без бета-теста: сначала TestFlight или закрытый тест.
errors:
- Перфекционизм: релиз откладывается; выпусти минимум.
- Нет отзывов от живых людей: покажи 3–5 тестерам.
check:
- Пройден список выше и главный сценарий работает на реальном устройстве.

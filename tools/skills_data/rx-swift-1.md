# область: SwiftUI — рецепты

### значок-строки-меню-меняет-состояние
name: SwiftUI: значок в строке меню по состоянию
keys: MenuBarExtra, иконка в строке меню, menu bar, статус, значок меняется, macOS
desc: Иконка в строке меню меняется: слушает, думает, ошибка.
when: Приложение живёт в строке меню и показывает статус.
steps:
1. В `App` добавь `MenuBarExtra { ContentView() } label: { Image(systemName: state.icon) }`.
2. Состояние храни в `@Observable`-классе (macOS 14+) или `ObservableObject`.
3. Иконку выбирай через `switch state`: `mic.fill`, `waveform`, `exclamationmark.triangle`.
4. Стиль окна: `.menuBarExtraStyle(.window)`.
5. Чтобы не было значка в Dock: в Info.plist `LSUIElement` = YES.
6. Запусти и проверь смену иконки.
errors:
- Иконка не обновляется: состояние не в Observable.
- Значок в Dock: нет LSUIElement.
check:
- Иконка меняется при смене состояния.
- Нет значка в Dock.

### глобальная-горячая-клавиша-nsevent
name: Swift: глобальная горячая клавиша через NSEvent (обзорно)
keys: горячая клавиша, hotkey, global shortcut, NSEvent addGlobalMonitor, accessibility, hotkey macOS
desc: Приложение реагирует на сочетание клавиш, даже когда оно в фоне.
when: Нужно вызвать Альтрона с клавиатуры из любого приложения.
steps:
1. Вызови `NSEvent.addGlobalMonitorForEvents(matching: .keyDown) { e in ... }`.
2. Сравни `e.modifierFlags.contains([.option])` и `e.keyCode`.
3. Дай разрешение: System Settings, Privacy & Security, Input Monitoring или Accessibility.
4. Сохрани монитор в свойство и убери в `deinit` через `NSEvent.removeMonitor`.
5. Монитор не блокирует клавишу; для блокировки нужен другой способ (Carbon).
errors:
- Ничего не срабатывает: нет разрешения, перезапусти приложение после выдачи.
- Срабатывает внутри своего окна: добавь локальный монитор.
check:
- Клавиша работает из другого приложения.
- Разрешение выдано.

### стеклянная-карточка-material-обводка
name: SwiftUI: стеклянная карточка (.ultraThinMaterial)
keys: стеклянный фон, material, ultraThinMaterial, blur, карточка, glass, обводка
desc: Полупрозрачная карточка с размытием и тонкой обводкой.
when: Нужен аккуратный фон панели или попапа.
steps:
1. `.background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 16, style: .continuous))`.
2. Обводка: `.overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).strokeBorder(.white.opacity(0.15)))`.
3. Тень мягкая: `.shadow(color: .black.opacity(0.2), radius: 12, y: 4)`.
4. Текст оставь `.primary`: он сам подстроится.
5. В окне macOS поставь `isOpaque = false` и `backgroundColor = .clear`.
6. Проверь на светлом и тёмном фоне.
errors:
- Фон не прозрачный: окно NSWindow непрозрачное.
- Текст плохо виден: возьми `.regularMaterial`.
check:
- Видно размытие фона.
- Читаем в обеих темах.

### список-с-поиском-searchable
name: SwiftUI: список с поиском (.searchable)
keys: searchable, поиск в списке, фильтр списка, List, строка поиска, SwiftUI
desc: Список с полем поиска, фильтрующий строки на лету.
when: Нужен список заметок или команд с поиском.
steps:
1. `@State private var query = ""`.
2. Вычисляемое свойство: `items.filter { query.isEmpty || $0.title.localizedCaseInsensitiveContains(query) }`.
3. `List(filtered) { Text($0.title) }`.
4. Добавь `.searchable(text: $query)` к List (внутри NavigationStack на iOS).
5. Подсказка: `prompt: "Поиск"`.
6. Для пустого результата покажи `ContentUnavailableView.search` (iOS 17 / macOS 14+).
errors:
- Поле не появилось: нет NavigationStack.
- Регистр мешает: используй `localizedCaseInsensitiveContains`.
check:
- Список меняется при вводе.
- Пустой результат обработан.

### анимация-появления-transition
name: SwiftUI: анимация появления вью
keys: анимация появления, transition, withAnimation, fade in, opacity, scale, appear
desc: Плавное появление и исчезновение блока.
when: Блок должен мягко выезжать, а не вспыхивать.
steps:
1. `@State private var show = false`.
2. `if show { Card().transition(.opacity.combined(with: .scale(scale: 0.95))) }`.
3. Переключай: `withAnimation(.spring(duration: 0.35)) { show.toggle() }`.
4. Для появления при загрузке: `.onAppear { withAnimation { show = true } }`.
5. Длительность 0.2–0.4 с, не больше.
6. Учти Reduce Motion: упрощай, если включено.
errors:
- Анимации нет: меняешь состояние без `withAnimation`.
- Дёрганье: вью без стабильного `id`.
check:
- Появление плавное.
- Не дольше 0.4 с.

### индикатор-записи-голоса-пульс
name: SwiftUI: индикатор записи голоса
keys: индикатор записи, recording, пульс, микрофон индикатор, уровень голоса, красная точка
desc: Красная пульсирующая точка с уровнем громкости.
when: Нужно показать, что идёт запись.
steps:
1. `@State private var pulse = false`.
2. `Circle().fill(.red).frame(width: 10, height: 10).scaleEffect(pulse ? 1.4 : 1)`.
3. Анимация: `.animation(.easeInOut(duration: 0.8).repeatForever(autoreverses: true), value: pulse)`.
4. Запусти: `.onAppear { pulse = true }`.
5. Уровень: ширина полоски = `level * width`, где `level` 0...1.
6. Покажи индикатор только при `isRecording`.
errors:
- Анимация не стартует: нет `value:` в `.animation`.
- Не останавливается: скрой вью условием.
check:
- Точка пульсирует при записи.
- Исчезает после остановки.

### воспроизведение-звука-avaudioplayer
name: Swift: воспроизведение звука (AVAudioPlayer)
keys: AVAudioPlayer, воспроизвести звук, play sound, mp3, wav, audio, AVFoundation
desc: Проигрывание локального файла с контролем паузы и громкости.
when: Нужно озвучить ответ или сыграть звук.
steps:
1. `import AVFoundation`, держи плеер в свойстве класса.
2. `player = try AVAudioPlayer(contentsOf: url)`.
3. Подготовь: `player?.prepareToPlay()`, громкость `player?.volume = 0.8`.
4. Запуск: `player?.play()`, пауза: `pause()`.
5. Конец: делегат `audioPlayerDidFinishPlaying`.
6. Для коротких звуков интерфейса лучше `AudioServicesPlaySystemSound` (iOS).
errors:
- Тишина: плеер был локальной переменной и освободился.
- Ошибка формата: проверь расширение и кодек.
check:
- Звук слышен до конца.
- Плеер хранится в свойстве.

### доступ-к-микрофону-запрос
name: Swift: запрос доступа к микрофону
keys: микрофон разрешение, NSMicrophoneUsageDescription, requestAccess, privacy, entitlement, mic permission
desc: Корректный запрос разрешения и обработка отказа.
when: Приложение записывает голос.
steps:
1. В Info.plist добавь `NSMicrophoneUsageDescription` с понятным текстом.
2. Для macOS с песочницей: включи Audio Input в App Sandbox / entitlement.
3. Проверь статус: `AVCaptureDevice.authorizationStatus(for: .audio)`.
4. Запрос: `await AVCaptureDevice.requestAccess(for: .audio)`.
5. При отказе покажи кнопку «Открыть настройки» (Privacy & Security, Microphone).
6. Сбрось разрешение для теста: `tccutil reset Microphone <bundle-id>`.
errors:
- Приложение падает: нет строки в Info.plist.
- Диалога нет: уже отказано ранее, открой настройки.
check:
- Диалог появился один раз.
- Отказ обработан без падения.

### настройки-appstorage
name: SwiftUI: сохранение настроек (@AppStorage)
keys: AppStorage, UserDefaults, настройки, сохранить настройку, toggle, preferences
desc: Настройка, которая сохраняется между запусками.
when: Нужны простые переключатели и значения.
steps:
1. `@AppStorage("voiceOn") private var voiceOn = true`.
2. В UI: `Toggle("Голос", isOn: $voiceOn)`.
3. Для строки: `@AppStorage("host") var host = "127.0.0.1"`.
4. Поддерживаются Bool, Int, Double, String, URL, Data.
5. Для enum используй `RawRepresentable` с String.
6. Секреты (ключи) в AppStorage не клади.
errors:
- Не сохраняется: разные ключи в разных местах.
- Структура не поддерживается: сохрани как JSON в Data.
check:
- После перезапуска значение осталось.
- Нет секретов.

### вызов-локального-api-async-await
name: Swift: запрос к локальному HTTP API (async/await)
keys: URLSession, async await, local api, localhost, JSONDecoder, запрос к серверу, Decodable
desc: Запрос к `http://127.0.0.1` и разбор JSON в структуру.
when: Приложение говорит с локальным Python-сервером.
steps:
1. Структура: `struct Reply: Decodable { let text: String }`.
2. Запрос: `var r = URLRequest(url: url); r.httpMethod = "POST"`.
3. Тело: `r.httpBody = try JSONEncoder().encode(body)` и заголовок `Content-Type: application/json`.
4. `let (data, resp) = try await URLSession.shared.data(for: r)`.
5. Проверь `(resp as? HTTPURLResponse)?.statusCode == 200`.
6. Разбор: `try JSONDecoder().decode(Reply.self, from: data)`.
errors:
- Блокирует http: для localhost в macOS обычно работает, для других хостов нужен ATS-исключение.
- Таймаут 60 с: задай `r.timeoutInterval`.
check:
- Ответ приходит в структуру.
- Ошибки сети показаны пользователю.

### разбор-sse-строк-ответа
name: Swift: разбор потока SSE (data: ...)
keys: SSE, stream, URLSession.bytes, lines, потоковый ответ, data: [DONE], построчно
desc: Текст ответа появляется по мере прихода строк сервера.
when: Сервер отдаёт поток Server-Sent Events.
steps:
1. `let (bytes, _) = try await URLSession.shared.bytes(for: request)`.
2. `for try await line in bytes.lines { ... }`.
3. Пропускай пустые строки и не начинающиеся с `data: `.
4. Обрежь префикс: `line.dropFirst(6)`; если `[DONE]` — выйди.
5. Разбери JSON куска и добавляй текст в `@Published` на MainActor.
6. Отмену делай через `Task.cancel()`.
errors:
- UI тормозит: обновляй не на каждый токен, а пачкой по 50 мс.
- Склеены строки: сервер не шлёт `\n` после события.
check:
- Текст растёт по ходу.
- Отмена останавливает поток.

### уведомление-usernotifications
name: Swift: локальное уведомление (UserNotifications)
keys: UserNotifications, уведомление, notification, UNUserNotificationCenter, push local, напоминание
desc: Приложение показывает локальное уведомление после разрешения.
when: Нужно сообщить о завершении задачи.
steps:
1. `import UserNotifications`.
2. Запроси: `try await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound])`.
3. Содержимое: `let c = UNMutableNotificationContent(); c.title = "Готово"; c.body = "Ролик собран"`.
4. Триггер: `UNTimeIntervalNotificationTrigger(timeInterval: 1, repeats: false)`.
5. `try await center.add(UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: t))`.
6. Проверь настройки уведомлений приложения в System Settings.
errors:
- Не показывается: нет разрешения или режим Focus.
- В открытом приложении тихо: нужен делегат `willPresent`.
check:
- Уведомление приходит.
- Разрешение запрошено.

### открыть-ссылку-или-файл
name: SwiftUI/AppKit: открыть ссылку и файл
keys: открыть ссылку, openURL, NSWorkspace, открыть файл, Finder, показать в Finder, Link
desc: Открытие сайта, файла и показ файла в Finder.
when: Кнопка должна вести на сайт или файл.
steps:
1. Ссылка во вью: `Link("Сайт", destination: URL(string: "https://example.com")!)`.
2. Из кода: `@Environment(\.openURL) var openURL; openURL(url)`.
3. macOS: `NSWorkspace.shared.open(url)` открывает файл в программе по умолчанию.
4. В Finder: `NSWorkspace.shared.activateFileViewerSelecting([url])`.
5. Для файла используй `URL(fileURLWithPath:)`.
6. Не открывай ссылки из чужих данных без проверки схемы (https).
errors:
- Крэш на `URL(string:)!`: строка с пробелами или кириллицей, кодируй.
- Файл не открывается: песочница не даёт доступ.
check:
- Ссылка открывается в браузере.
- Нет force unwrap на пользовательских данных.

### ручной-переключатель-темы
name: SwiftUI: переключатель темы (светлая/тёмная/авто)
keys: тёмная тема, dark mode, preferredColorScheme, переключатель темы, colorScheme, appearance
desc: Выбор темы в настройках с сохранением.
when: Пользователь хочет сам выбрать тему.
steps:
1. `@AppStorage("theme") private var theme = "system"`.
2. `Picker("Тема", selection: $theme) { Text("Авто").tag("system"); Text("Светлая").tag("light"); Text("Тёмная").tag("dark") }`.
3. Вычисли: `var scheme: ColorScheme? { theme == "light" ? .light : theme == "dark" ? .dark : nil }`.
4. На корне: `.preferredColorScheme(scheme)`.
5. Цвета бери семантические: `.primary`, `Color(.windowBackgroundColor)` на macOS.
6. Проверь оба режима.
errors:
- Часть вью не меняется: окно AppKit имеет свой appearance.
- Жёсткий `.white`: замени на `.primary`/`.background`.
check:
- Тема переключается сразу.
- Выбор сохраняется.

### окно-настроек-settings-scene
name: SwiftUI macOS: окно настроек (Settings)
keys: Settings scene, окно настроек, preferences, cmd+запятая, macOS settings, TabView
desc: Стандартное окно настроек, открывается по ⌘,.
when: У приложения несколько настроек.
steps:
1. В `App`: `Settings { SettingsView() }`.
2. Внутри: `TabView { General().tabItem { Label("Основные", systemImage: "gear") } }`.
3. Поля привяжи к `@AppStorage`.
4. Размер: `.frame(width: 420, height: 300)`.
5. Открой через ⌘, или из кода `SettingsLink` (macOS 14+).
6. Для приложения без Dock убедись, что окно выходит вперёд (activate).
errors:
- Окно не открывается из menu bar: активируй `NSApp.activate(ignoringOtherApps: true)`.
- ⌘, не работает: нет Settings scene.
check:
- Окно открывается по ⌘,.
- Значения сохраняются.

### ввод-по-return-onsubmit
name: SwiftUI: отправка сообщения по Return (.onSubmit)
keys: onSubmit, TextField, Return, отправить сообщение, чат поле ввода, submitLabel
desc: Поле ввода отправляет сообщение по Return и очищается.
when: Делаешь поле чата.
steps:
1. `@State private var text = ""`, `@FocusState private var focused: Bool`.
2. `TextField("Сообщение", text: $text).focused($focused)`.
3. `.onSubmit { send(text); text = "" }`.
4. Не отправляй пустое: `guard !text.trimmingCharacters(in: .whitespaces).isEmpty`.
5. Многострочное: `TextField(..., axis: .vertical)` и `.lineLimit(1...5)`.
6. Верни фокус: `focused = true`.
errors:
- Return вставляет перенос: в многострочном нужен свой обработчик `.onKeyPress` (macOS 14+).
- Двойная отправка: блокируй, пока идёт запрос.
check:
- Return отправляет, поле очищается.
- Пустое не уходит.

### автопрокрутка-чата-scrollviewreader
name: SwiftUI: автопрокрутка чата вниз
keys: ScrollViewReader, scrollTo, автопрокрутка, чат, последнее сообщение, ScrollView, lazyvstack
desc: Список сообщений сам прокручивается к последнему.
when: В чате приходят новые сообщения.
steps:
1. `ScrollViewReader { proxy in ScrollView { LazyVStack { ForEach(msgs) { Row($0).id($0.id) } } } }`.
2. Следи: `.onChange(of: msgs.count) { _, _ in withAnimation { proxy.scrollTo(msgs.last?.id, anchor: .bottom) } }`.
3. Для стриминга следи и за длиной последнего текста.
4. Не прокручивай, если пользователь поднялся вверх читать.
5. Первый показ: `.onAppear`.
6. Сигнатура `onChange` с двумя параметрами — iOS 17/macOS 14; на старых другая.
errors:
- Не доезжает: `id` не совпадает с последним.
- Дёргается: прокрутка без анимации на каждый токен.
check:
- Новое сообщение видно сразу.
- Ручное чтение не ломается.

### копирование-в-буфер-nspasteboard
name: Swift: копировать текст в буфер обмена
keys: буфер обмена, clipboard, NSPasteboard, UIPasteboard, копировать, copy button
desc: Кнопка «Копировать» с подтверждением.
when: Нужно скопировать ответ или код.
steps:
1. macOS: `let p = NSPasteboard.general; p.clearContents(); p.setString(text, forType: .string)`.
2. iOS: `UIPasteboard.general.string = text`.
3. Кнопка: `Button { copy(text) } label: { Label("Копировать", systemImage: "doc.on.doc") }`.
4. Покажи галочку 1.5 с через `@State copied`.
5. Для единого кода используй `#if os(macOS)`.
6. Не копируй секреты автоматически.
errors:
- Ничего не копируется на macOS: забыл `clearContents()`.
- Не собирается: AppKit и UIKit в одном файле без `#if`.
check:
- Текст вставляется в другое приложение.
- Есть отклик на кнопке.

### перетаскивание-файла-ondrop
name: SwiftUI: перетащить файл в окно
keys: drag and drop, onDrop, dropDestination, перетащить файл, файл в окно, URL
desc: Файл, брошенный на окно, приходит как URL.
when: Хочется кинуть картинку или аудио в приложение.
steps:
1. Вью: `.dropDestination(for: URL.self) { urls, _ in handle(urls); return true }` (macOS 13+/iOS 16+).
2. Подсветка: параметр `isTargeted:` и смена фона.
3. Фильтруй по расширению: `["png","jpg","wav","mp3"]`.
4. Для доступа в песочнице используй `startAccessingSecurityScopedResource()` где требуется.
5. Копируй файл в своё хранилище, не держи путь.
6. Тяжёлую обработку делай в `Task`.
errors:
- Не срабатывает: тип не URL, для картинок нужен Data/Image.
- Нет доступа: песочница.
check:
- Файл принимается по расширению.
- Подсветка показывается при наведении.

### выбор-файла-fileimporter
name: SwiftUI: выбор файла (.fileImporter)
keys: fileImporter, выбрать файл, диалог открытия, NSOpenPanel, file picker, UTType
desc: Системный диалог выбора файла с фильтром типов.
when: Пользователь должен указать файл.
steps:
1. `@State private var show = false`.
2. `.fileImporter(isPresented: $show, allowedContentTypes: [.audio, .movie]) { result in ... }`.
3. Результат: `case .success(let url)`.
4. В песочнице: `url.startAccessingSecurityScopedResource()` и `stop...` в `defer`.
5. Для нескольких: `allowsMultipleSelection: true` (форма с `[URL]`).
6. macOS-альтернатива: `NSOpenPanel().runModal()`.
errors:
- Нет доступа к файлу после: забыл security scope.
- Тип не тот: проверь `UTType` и импорт `UniformTypeIdentifiers`.
check:
- Выбранный файл читается.
- Отмена не ломает приложение.

### уровень-голоса-avaudioengine
name: Swift: уровень микрофона для индикатора
keys: уровень громкости, AVAudioEngine, installTap, metering, waveform, уровень микрофона
desc: Число 0...1 громкости с микрофона для визуализации.
when: Хочешь показать реальный уровень голоса.
steps:
1. Получи доступ к микрофону (отдельный рецепт).
2. `let engine = AVAudioEngine(); let input = engine.inputNode`.
3. `input.installTap(onBus: 0, bufferSize: 1024, format: input.outputFormat(forBus: 0)) { buf, _ in ... }`.
4. В tap возьми `buf.floatChannelData?[0]`, вычисли RMS по `frameLength`.
5. Нормируй: `min(1, rms * 10)` и передай на MainActor.
6. `try engine.start()`, при остановке `input.removeTap(onBus: 0)`.
errors:
- Крэш при втором tap: сначала `removeTap`.
- Нули: нет разрешения или неверный формат.
check:
- Значение растёт при речи.
- Tap снимается при остановке.

### ключ-api-в-keychain
name: Swift: хранение ключа в Keychain
keys: Keychain, SecItemAdd, хранить ключ, токен, секрет, API key, безопасное хранение
desc: Ключ API хранится в Keychain, а не в коде и UserDefaults.
when: Приложению нужен секрет.
steps:
1. Запрос: словарь с `kSecClass: kSecClassGenericPassword`, `kSecAttrAccount: "api"`, `kSecValueData: data`.
2. Сохрани: `SecItemAdd(q as CFDictionary, nil)`.
3. Прочитай: добавь `kSecReturnData: true`, вызови `SecItemCopyMatching`.
4. Обновление: `SecItemUpdate`, удаление: `SecItemDelete`.
5. Проверяй статус `errSecSuccess` и `errSecDuplicateItem`.
6. Ключи не клади в репозиторий и скриншоты.
errors:
- `errSecDuplicateItem`: сначала удали или обнови.
- Нет доступа после смены подписи: пересохрани ключ.
check:
- Ключ читается после перезапуска.
- В исходниках секрета нет.

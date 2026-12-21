# область: SwiftUI для macOS-приложения

### окно-без-рамки-плавающее-nspanel
name: Окно ассистента без рамки поверх всех
keys: окно без рамки, плавающее окно, nspanel, borderless, поверх всех окон, level floating
desc: NSPanel без заголовка, с прозрачным фоном и SwiftUI внутри.
when: Окно как Spotlight: без рамки, поверх остальных.
steps:
1. class Panel: NSPanel { override var canBecomeKey: Bool { true } } — иначе в поле не печатается.
2. styleMask: [.borderless, .nonactivatingPanel], backing: .buffered.
3. isFloatingPanel = true; level = .floating; isOpaque = false; backgroundColor = .clear; hasShadow = true; isMovableByWindowBackground = true.
4. contentView = NSHostingView(rootView: RootView()); показ: makeKeyAndOrderFront(nil).
5. macOS 15+ без AppKit: .windowStyle(.plain), .windowLevel(.floating).
errors:
- Нет canBecomeKey: печатать нельзя.
- Белый фон: нет isOpaque=false и clear.
check:
- Окно над приложениями, таскается за фон.
- Печать в TextField работает.

### окно-на-всех-рабочих-столах-collectionbehavior
name: Окно на всех Spaces и поверх полного экрана
keys: collectionBehavior, на всех рабочих столах, поверх полноэкранного, canJoinAllSpaces, fullScreenAuxiliary, без значка в доке, LSUIElement
desc: Настройки панели, чтобы она всплывала на любом рабочем столе и над играми.
when: Ассистент должен появляться там, где ты сейчас работаешь.
steps:
1. panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary].
2. Добавь .ignoresCycle, чтобы панель не лезла в Cmd+` и переключение окон.
3. Поверх полноэкранного приложения: level = .statusBar (или .popUpMenu) и обязательно .fullScreenAuxiliary.
4. Без значка в Dock: Info.plist → LSUIElement = YES (Application is agent).
errors:
- Без LSUIElement значок висит в Dock и Cmd+Tab.
- .floating над полноэкранным не виден: поднимай level.
check:
- Открой Space с полноэкранным Safari: панель всплывает поверх.
- Cmd+Tab не показывает ассистента.

### menubarextra-стиль-window
name: Значок в строке меню: MenuBarExtra
keys: menubarextra, строка меню, иконка в меню баре, popover, menu bar swiftui, menuBarExtraStyle
desc: Иконка рядом с часами и панель-поповер на SwiftUI.
when: Ассистент живёт в строке меню.
steps:
1. В App: MenuBarExtra("Альтрон", systemImage: "waveform") { PopoverView() } (macOS 13+).
2. Стиль окна с любыми вью: .menuBarExtraStyle(.window). Стиль .menu — только список пунктов.
3. Размер задай внутри: .frame(width: 320, height: 420).
4. Скрыть из Dock: LSUIElement = YES.
5. Показать/скрыть значок: MenuBarExtra(isInserted: $show) { … } label: { Image(…) }.
6. Выход: Button("Выйти") { NSApp.terminate(nil) }.keyboardShortcut("q").
errors:
- В .menu-стиле ждёшь TextField: он не работает.
- Нет размера: окно схлопывается.
check:
- Клик по иконке открывает окно и закрывается кликом вне.
- Значок в тёмной строке читается (template-картинка).

### глобальная-горячая-клавиша-carbon
name: Глобальная горячая клавиша
keys: глобальная горячая клавиша, hotkey, вызвать ассистента клавишей, RegisterEventHotKey, KeyboardShortcuts, option пробел
desc: Клавиша работает из любого приложения, без прав на доступность.
when: Вызов окна по Option+Пробел.
steps:
1. Самый простой путь: SPM-пакет sindresorhus/KeyboardShortcuts (MIT, бесплатно): KeyboardShortcuts.onKeyUp(for: .toggle) { … } и Recorder в настройках.
2. Без пакета — Carbon: RegisterEventHotKey(UInt32(49), UInt32(optionKey), id, GetApplicationEventTarget(), 0, &ref); 49 — код пробела.
3. Обработчик: InstallEventHandler с kEventHotKeyPressed; внутри — DispatchQueue.main.async.
4. Храни ref и вызывай UnregisterEventHotKey при смене комбинации.
errors:
- Option+Пробел занят Raycast: молчит.
- ref не сохранён: хоткей умирает.
check:
- Нажми из Safari: окно появляется.
- Сочетание меняется и старое перестаёт работать.

### материалы-vibrancy-ultrathinmaterial
name: Матовое стекло: Material и NSVisualEffectView
keys: material, ultraThinMaterial, матовое стекло, blur, vibrancy, размытие фона, NSVisualEffectView
desc: Размытый фон, сквозь который виден рабочий стол.
when: Панели нужен «стеклянный» вид до macOS 26.
steps:
1. SwiftUI: .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 20)). Ряд: ultraThin, thin, regular, thick, ultraThick.
2. Для окна в самом рабочем столе нужен NSVisualEffectView: material .hudWindow или .popover, blendingMode .behindWindow, state .active.
3. Оберни в NSViewRepresentable и положи под SwiftUI через .background { VisualEffect() }.
4. Скругли и обрежь: .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous)).
errors:
- Material на непрозрачном фоне: размывать нечего.
- state не .active: серый фон у неактивного окна.
check:
- Под окном двигаешь обои: видно размытие.
- Нет белой подложки по краям.

### liquid-glass-glasseffect-macos-26
name: Liquid Glass: glassEffect (macOS 26+)
keys: liquid glass, glassEffect, жидкое стекло, macos 26, GlassEffectContainer, buttonStyle glass
desc: Новый материал macOS 26 Tahoe; на старых системах нужен запасной вариант.
when: Окно ассистента на macOS 26 должно выглядеть нативно.
steps:
1. Только macOS 26+: if #available(macOS 26, *) { … } else { .background(.ultraThinMaterial) }.
2. Простое стекло: .glassEffect() (по умолчанию .regular в капсуле); форма: .glassEffect(.regular, in: .rect(cornerRadius: 24)).
3. Реакция на нажатие: .glassEffect(.regular.interactive()); оттенок: .regular.tint(.blue).
4. Несколько стеклянных элементов собирай в GlassEffectContainer(spacing: 20) { … }: они сливаются.
errors:
- Стекло на стекле: каша; клади его на контент, а не друг на друга.
- API без #available: не соберётся на SDK ниже 26.
check:
- Собирается на Xcode 26 SDK.
- На macOS 15 показывается Material.

### анимации-spring-snappy-smooth
name: Пружинные анимации SwiftUI
keys: spring, withAnimation, анимация swiftui, пружина, bounce, snappy, smooth, animation value
desc: Современные пресеты вместо ручных easeInOut.
when: Окно, кнопки и состояния должны двигаться живо.
steps:
1. Пресеты (macOS 14+): .smooth, .snappy, .bouncy; настройка: .spring(duration: 0.4, bounce: 0.25).
2. Для UI-реакций бери .snappy (0.3 с) или .smooth; bounce выше 0.3 выглядит игрушечно.
3. Явно: withAnimation(.snappy) { isOn.toggle() }.
4. Привязка к значению: .animation(.smooth, value: phase). Старая форма без value устарела.
5. Появление: .transition(.scale(0.9).combined(with: .opacity)).
errors:
- .animation без value: анимируется всё подряд, лишняя нагрузка.
- Анимировать layout тяжёлого списка: тормоза.
check:
- Включи Debug → Slow Animations в симуляторе или в Instruments: движения плавные.
- Нет рывков при быстром повторе.

### matchedgeometryeffect-общий-переход
name: matchedGeometryEffect: перелёт элемента
keys: matchedGeometryEffect, общий переход, hero анимация, namespace, перелетает, свернуть в иконку
desc: Один элемент плавно переезжает из одной раскладки в другую.
when: Кнопка микрофона разворачивается в панель, карточка в деталь.
steps:
1. @Namespace private var ns.
2. В обоих состояниях помеченному элементу один id: .matchedGeometryEffect(id: "mic", in: ns).
3. Состояния — if/else с двумя разными вью, а не один вью с разными рамками.
4. Ставь модификатор ДО .frame, чтобы переносился размер.
5. Запускай через withAnimation(.smooth).
6. Если оба вью живут одновременно, у одного isSource: false.
errors:
- Два вью с одним id и оба isSource: true — прыжки.
- Модификатор после .frame: нет изменения размера.
check:
- Элемент перелетает, а не мигает.
- Нет предупреждения «Multiple inserted views».

### phaseanimator-и-keyframeanimator
name: PhaseAnimator и keyframeAnimator
keys: phaseAnimator, keyframeAnimator, пульсация, цикл анимации, KeyframeTrack
desc: Анимация из нескольких шагов: цикл или точная хореография.
when: Нужно пульсирующее «слушаю» или отскок кнопки.
steps:
1. Цикл (macOS 14+): .phaseAnimator([1.0, 1.2, 1.0]) { v, s in v.scaleEffect(s) } animation: { _ in .easeInOut(duration: 0.8) }.
2. По событию: trigger: counter.
3. Покадрово: struct Vals { var scale = 1.0 }.
4. .keyframeAnimator(initialValue: Vals(), trigger: tap) { v, a in v.scaleEffect(a.scale) } keyframes: { _ in KeyframeTrack(\.scale) { SpringKeyframe(1.3, duration: 0.2); CubicKeyframe(1.0, duration: 0.3) } }.
5. Несколько KeyframeTrack идут параллельно.
errors:
- Без trigger phaseAnimator крутится вечно: тратит CPU.
- Поле не Animatable: нет интерполяции.
check:
- Пульсация останавливается при смене состояния.
- CPU в покое около 0%.

### observable-потоки-данных-macos
name: @Observable и поток данных в приложении
keys: observable, observation, state model, bindable, environment, поток данных swiftui, mainactor модель
desc: Одна модель на экран и правильные обёртки без @Published.
when: Состояние ассистента (слушает, думает, говорит) нужно в нескольких вью.
steps:
1. import Observation; @MainActor @Observable final class AssistantModel { var state: State = .idle }.
2. Владелец создаёт: @State private var model = AssistantModel() (macOS 14+).
3. Передача вниз: .environment(model), чтение: @Environment(AssistantModel.self) var model.
4. Нужна привязка $: @Bindable var model.
errors:
- @StateObject и @Published с @Observable: смесь старого и нового.
- Тяжёлый код в init модели: будет вызываться при пересоздании вью.
check:
- Меняется одно свойство: перерисовывается только читающее вью.
- Нет purple-предупреждений о потоках.

### async-task-во-вью-и-combine
name: async/await во вью: task, отмена и Combine
keys: task, async await swiftui, .task(id:), отмена задачи, combine против async, debounce, AsyncStream
desc: Задачи привязаны к жизни вью и сами отменяются; Combine оставь для потоков значений.
when: Загрузка и ожидание ответа во вью.
steps:
1. .task { await model.load() }: стартует при появлении и отменяется при исчезновении.
2. .task(id: query) { try? await Task.sleep(for: .milliseconds(300)); await search(query) } — debounce без Combine.
3. Task { } из кнопки: храни handle и отменяй в cancel().
4. Внутри длинных циклов проверяй Task.checkCancellation().
5. Combine нужен для debounce/combineLatest: $text.debounce(for: .milliseconds(300), scheduler: RunLoop.main).
errors:
- Task в onAppear без отмены: утечка и двойные запросы.
- Обновлять UI не с MainActor.
check:
- Закрой окно во время запроса: задача отменилась.
- Быстрый набор шлёт один запрос.

### запрос-к-python-серверу-urlsession
name: Запрос к локальному Python-серверу
keys: urlsession, python сервер, localhost, json запрос, ats, FastAPI из swift, network.client
desc: Надёжный вызов локального API из приложения.
when: Окно общается с сервером Альтрона на 127.0.0.1.
steps:
1. var r = URLRequest(url: URL(string: "http://127.0.0.1:8765/ask")!); r.httpMethod = "POST"; r.timeoutInterval = 30.
2. Тело: r.httpBody = try JSONEncoder().encode(body); заголовок Content-Type: application/json.
3. let (data, resp) = try await URLSession.shared.data(for: r); проверь (resp as? HTTPURLResponse)?.statusCode == 200.
4. Декодер: .keyDecodingStrategy = .convertFromSnakeCase для полей из Python.
errors:
- Сервер не поднят: покажи состояние «Альтрон не отвечает», не зависай.
- Декодировать на главном потоке большой JSON.
check:
- curl с тем же телом даёт тот же ответ.
- Выключи сервер: приложение показывает ошибку за 30 с или меньше.

### websocket-urlsessionwebsocketask
name: WebSocket к Python-серверу
keys: websocket, urlsessionwebsockettask, двусторонняя связь, переподключение, ping, websockets python
desc: Постоянное соединение для событий и голосовых статусов.
when: Сервер сам шлёт события: «слушаю», текст, конец ответа.
steps:
1. let t = URLSession.shared.webSocketTask(with: URL(string: "ws://127.0.0.1:8765/ws")!); t.resume().
2. Отправка: try await t.send(.string(json)).
3. Приём — один вызов на одно сообщение, поэтому цикл: while !Task.isCancelled { let m = try await t.receive(); … }.
4. Тип сообщений: switch m { case .string(let s): …; case .data(let d): … }.
5. Живость: t.sendPing { err in … } каждые 20 с.
errors:
- Не запустить receive снова после ошибки: связь молчит.
- Обновлять UI из фонового потока.
check:
- Останови сервер и запусти: приложение само подключилось.
- Cancel закрывает сокет: t.cancel(with: .goingAway, reason: nil).

### стриминг-ответа-построчно
name: Потоковый ответ по строкам
keys: стриминг, bytes lines, ndjson, sse, токены по мере генерации, печатает ответ, AsyncBytes
desc: Текст ответа появляется по мере генерации, а не после конца.
when: Ответ LLM приходит кусками.
steps:
1. let (bytes, resp) = try await URLSession.shared.bytes(for: request).
2. for try await line in bytes.lines { … } — одна строка за итерацию.
3. Формат NDJSON: одна JSON-строка на кусок: {"t":"привет"}. Пустые строки в lines пропускаются, так что SSE-разделители не используй как сигнал.
4. SSE: срезай префикс data: и конец ждёшь по строке [DONE] или полю done.
errors:
- Сервер Python буферизует: отдавай flush и media type text/event-stream или application/x-ndjson.
- Обновлять @State на каждый символ: лаги.
check:
- Первое слово видно меньше чем через секунду.
- Cancel сразу останавливает поток.

### звуковая-волна-canvas-timelineview
name: Звуковая волна: Canvas и TimelineView
keys: звуковая волна, waveform, canvas, timelineview, уровень микрофона, AVAudioEngine, визуализация голоса
desc: Дешёвая отрисовка столбиков по уровню звука.
when: Нужна живая волна «слушаю» и «говорю».
steps:
1. Уровень: AVAudioEngine.inputNode.installTap(onBus: 0, bufferSize: 1024, format: nil); rms из буфера, дБ = 20*log10(rms).
2. Нормируй −60…0 дБ в 0…1 и сглаживай: вверх быстро (0.5), вниз медленно (0.1).
3. Рисуй: TimelineView(.animation) { _ in Canvas { gc, size in … gc.fill(Path(roundedRect: r, cornerRadius: 2), with: .color(.accentColor)) } }.
4. 24–48 столбиков, ширина 3, зазор 2.
errors:
- Обновлять модель на каждый буфер 100 раз/с: хватит 30–60 Гц.
- Забыть NSMicrophoneUsageDescription в Info.plist.
check:
- Тишина даёт ровную линию, речь дышит.
- CPU волны меньше 5%.

### тёмная-светлая-тема-и-акцентный-цвет
name: Тёмная и светлая тема, акцентный цвет
keys: тёмная тема, preferredColorScheme, colorScheme, accentColor, tint, asset catalog цвета, controlAccentColor
desc: Цвета, которые сами меняются по теме и уважают системный акцент.
when: Окно выглядит плохо в одной из тем.
steps:
1. Цвета заводи в Assets: Color Set с вариантами Any и Dark; в коде Color("Surface").
2. Текст и фон бери системные: .primary, .secondary, Color(nsColor: .windowBackgroundColor).
3. Узнать тему: @Environment(\.colorScheme); принудительно: .preferredColorScheme(.dark).
4. Акцент: AccentColor в Assets задаёт tint приложения; локально .tint(.orange).
errors:
- Захардкоженный .white/.black: тема не меняет.
- Прозрачная панель на светлом фоне: белый текст не читается.
check:
- Переключи тему в Настройках: окно меняется без перезапуска.
- Контраст текста не ниже 4,5:1.

### sf-symbols-symboleffect
name: Анимация SF Symbols: symbolEffect
keys: symbolEffect, sf symbols анимация, значок микрофона пульсирует, variableColor, contentTransition replace
desc: Встроенные анимации иконок без ручного кода.
when: Иконка микрофона должна ожить.
steps:
1. Постоянно: Image(systemName: "mic.fill").symbolEffect(.pulse, isActive: listening).
2. Разово по событию: .symbolEffect(.bounce, value: counter).
3. Волны: Image(systemName: "waveform").symbolEffect(.variableColor.iterative, isActive: speaking).
4. Смена символа: .contentTransition(.symbolEffect(.replace)) при изменении имени.
5. macOS 15+: .breathe, .wiggle, .rotate.
errors:
- Эффект на несуществующем символе: пустое место, проверь имя в приложении SF Symbols.
- bounce без value: не запускается.
check:
- Анимация включается и выключается по состоянию.
- Имя символа есть в SF Symbols 5 и новее.

### доступность-voiceover-и-reduce-motion
name: Доступность окна: VoiceOver и reduce motion
keys: доступность, accessibility, voiceover, accessibilityLabel, reduce motion, reduce transparency, announcement
desc: Окно ассистента читается VoiceOver и не мучает анимацией.
when: Готовишь приложение к реальным пользователям.
steps:
1. Кнопкам-иконкам: .accessibilityLabel("Микрофон"), подсказка .accessibilityHint("Начать запись").
2. Группа как один элемент: .accessibilityElement(children: .combine).
3. Состояния: .accessibilityValue("слушаю"), .accessibilityAddTraits(.isButton).
4. Новый ответ озвучь: AccessibilityNotification.Announcement("Альтрон ответил").post() (macOS 14+).
errors:
- Декоративную волну читают как «изображение»: .accessibilityHidden(true).
- Только мышь: добавь .keyboardShortcut.
check:
- VoiceOver (Cmd+F5): каждая кнопка называется по-русски.
- Xcode → Open Developer Tool → Accessibility Inspector: нет предупреждений.

### автозапуск-при-входе-smappservice
name: Автозапуск при входе: SMAppService
keys: автозапуск, login item, SMAppService, запускать при старте mac, объекты входа, ServiceManagement
desc: Приложение запускается само после входа в систему.
when: Ассистент должен быть доступен всегда.
steps:
1. import ServiceManagement (macOS 13+).
2. Включить: try SMAppService.mainApp.register(); выключить: try await SMAppService.mainApp.unregister().
3. Состояние: SMAppService.mainApp.status — .enabled, .notRegistered, .requiresApproval.
4. Тумблер в настройках строй от status, а не от своего флага.
5. При .requiresApproval открой: SMAppService.openSystemSettingsLoginItems().
errors:
- Старый LSSharedFileList и LaunchAgent plist: не нужны.
- Хранить флаг в UserDefaults: пользователь выключает в Настройках, а флаг врёт.
check:
- Системные настройки → Основные → Объекты входа: Альтрон в списке.
- После перезагрузки приложение запущено.

### подпись-и-нотаризация-приложения
name: Подпись и нотаризация приложения
keys: нотаризация, подпись приложения, developer id, notarytool, stapler, codesign
desc: Чтобы .app открывалось на чужих Mac без предупреждений.
when: Отдаёшь приложение другому человеку.
steps:
1. Нужен Apple Developer Program (платно, 99 $/год): сертификат Developer ID Application.
2. codesign --force --deep --options runtime --timestamp --sign "Developer ID Application: Имя (TEAMID)" Altron.app.
3. ditto -c -k --keepParent Altron.app Altron.zip.
4. Один раз: xcrun notarytool store-credentials notary --apple-id … --team-id … (пароль приложения).
5. xcrun notarytool submit Altron.zip --keychain-profile notary --wait.
6. xcrun stapler staple Altron.app.
errors:
- Нет --options runtime: нотаризацию отклонят.
- Микрофон без entitlement audio-input: тишина.
check:
- spctl -a -vv Altron.app: accepted, Notarized Developer ID.
- xcrun notarytool log <id>: без ошибок.

### утечки-памяти-и-instruments
name: Утечки памяти и Instruments
keys: утечка памяти, instruments, leaks, allocations, debug memory graph, retain cycle, weak self, память растёт
desc: Как найти, почему приложение раздувается со временем.
when: Память в Activity Monitor растёт после каждого запроса.
steps:
1. Product → Profile (Cmd+I), шаблон Leaks или Allocations.
2. Запись, 10–20 раз повтори сценарий «вызвал окно, спросил, закрыл», в Allocations нажми Mark Generation между подходами.
3. Рост Persistent Bytes между поколениями — утечка.
4. Быстро без Instruments: кнопка Debug Memory Graph в нижней панели Xcode; восклицательные знаки — циклы.
errors:
- NSPanel закрыт, но держится в переменной: окно и вью живут вечно.
- Профилировать Debug-сборку: цифры шире реальных.
check:
- После 20 циклов память возвращается к базовой ±10 МБ.
- Debug Memory Graph не показывает лишних экземпляров вью-модели.

### сборка-swiftui-приложения-из-терминала
name: Сборка SwiftUI-приложения без Xcode-проекта
keys: swift build, swiftc, Package.swift, без xcode, собрать из терминала, app bundle, Info.plist, command line tools
desc: Пакет SwiftPM + ручной .app: работает с одними Command Line Tools.
when: Хочешь собирать и править код из терминала и агентом.
steps:
1. xcode-select --install; проверь swift --version.
2. Package.swift: platforms: [.macOS(.v14)], .executableTarget(name: "Altron", path: "Sources").
3. Точка входа: @main struct AltronApp: App; файл не main.swift. Одним файлом: swiftc -parse-as-library -O App.swift -o Altron.
4. Сборка: swift build -c release; бинарник .build/release/Altron.
errors:
- Нет Info.plist: SMAppService, микрофон и LSUIElement не работают.
- Запуск голого бинарника: права не привязываются.
check:
- open Altron.app открывает окно и значок в строке меню.
- codesign --verify --deep Altron.app без вывода.

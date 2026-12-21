# область: Swift и macOS-приложения

### nspopover-из-значка-строки-меню
name: AppKit: окошко-popover по клику на значок в строке меню
keys: nsstatusitem, nspopover, popover меню-бар, окно под значком, статус-айтем
desc: Клик по значку открывает маленькое окно под ним.
when: Нужна мини-панель из строки меню с AppKit-контролем.
steps:
1. В AppDelegate: `let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)`.
2. `item.button?.image = NSImage(systemSymbolName: "waveform", accessibilityDescription: nil)`.
3. Создай `NSPopover`, `contentViewController = NSHostingController(rootView: PanelView())`.
4. `popover.behavior = .transient` (закрывается кликом вне).
5. В action кнопки: `popover.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)`.
6. Храни `item` в свойстве.
errors:
- иконка пропала: statusItem не сохранён в переменной
- окно не получает клавиши: вызови `NSApp.activate(ignoringOtherApps: true)`
check:
- клик показывает popover, клик снаружи закрывает

### правый-клик-по-значку-меню
name: AppKit: правый клик по значку в строке меню (меню Выход)
keys: right click statusitem, sendAction on, контекстное меню значка, nsmenu выход, rightMouseUp
desc: Левый клик открывает панель, правый показывает меню.
when: Нужно меню «Выход / Настройки» у значка.
steps:
1. `item.button?.sendAction(on: [.leftMouseUp, .rightMouseUp])`.
2. В action: `let e = NSApp.currentEvent`.
3. Если `e?.type == .rightMouseUp` — собери `NSMenu` с `NSMenuItem(title: "Выход", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")`.
4. Покажи: `item.menu = menu; item.button?.performClick(nil); item.menu = nil`.
5. Иначе открой popover.
errors:
- меню остаётся при левом клике: обнули `item.menu = nil` после показа
- пункт серый: target не задан, поставь `menuItem.target = NSApp`
check:
- правый клик показывает меню, левый открывает панель

### скрыть-иконку-из-dock
name: macOS-приложение: убрать из Dock (агент-приложение)
keys: lsuielement, скрыть dock, приложение без иконки, accessory activation policy, агент
desc: Приложение живёт только в строке меню, без значка в Dock.
when: Приложение-утилита не должно висеть в Dock.
steps:
1. Вариант Info.plist: добавь ключ `Application is agent (UIElement)` = YES (`LSUIElement`).
2. Вариант кодом: `NSApp.setActivationPolicy(.accessory)` в `applicationDidFinishLaunching`.
3. Чтобы открыть окно настроек, временно `.regular` и `NSApp.activate(ignoringOtherApps: true)`.
4. После закрытия окна верни `.accessory`.
errors:
- окно не получает фокус: `activate` + `makeKeyAndOrderFront`
- меню приложения исчезло: у `.accessory` главного меню нет, делай своё через значок
check:
- в Dock иконки нет, значок в строке меню есть

### запомнить-позицию-окна
name: AppKit: запоминать положение и размер окна
keys: setFrameAutosaveName, сохранить позицию окна, restore window frame, windowframe
desc: После перезапуска окно открывается на том же месте.
when: Окно каждый раз прыгает в центр.
steps:
1. В AppKit: `window.setFrameAutosaveName("MainWindow")` один раз.
2. В SwiftUI App: у `WindowGroup(id: "main")` позиция запоминается сама, если не ставишь `.defaultPosition`.
3. Для NSWindow в коде вызови до `makeKeyAndOrderFront`.
4. Сброс: `defaults delete com.твой.bundle "NSWindow Frame MainWindow"`.
errors:
- не сохраняется: имя меняется при каждом запуске, сделай константой
- окно за экраном (отключил монитор): сбрось командой из шага 4
check:
- переставил окно, перезапустил, оно на новом месте

### архив-приложения-xcode-app
name: Xcode: собрать release .app через Archive
keys: archive xcode, product archive, release сборка, exportArchive, готовый app
desc: Готовый оптимизированный `.app` для установки.
when: Нужен рабочий файл приложения, а не Debug-сборка.
steps:
1. Выбери схему и `Any Mac (Apple Silicon)` или `My Mac`.
2. Меню Product > Archive.
3. В Organizer нажми Distribute App > Copy App (или Direct Distribution).
4. Терминал: `xcodebuild -scheme Имя -configuration Release -archivePath /tmp/a.xcarchive archive`.
5. Лежит в `.xcarchive/Products/Applications`.
6. Перетащи `.app` в `/Applications`.
errors:
- Archive серое: выбран симулятор, а не Mac
- No signing certificate: в Signing & Capabilities выбери Team (бесплатный Apple ID подходит)
check:
- `.app` запускается двойным кликом

### сертификат-developer-id
name: Xcode: получить сертификат Developer ID для раздачи .app
keys: developer id application, сертификат разработчика, signing certificate, apple developer program, подпись для раздачи
desc: Сертификат для подписи приложения вне Mac App Store.
when: Хочешь раздавать приложение другим без предупреждений.
steps:
1. Нужен платный Apple Developer Program (~99 USD в год).
2. Xcode > Settings > Accounts > + Add Apple ID.
3. Выбери Team > Manage Certificates > + > Developer ID Application.
4. Проверь: `security find-identity -v -p codesigning`.
5. В Signing & Capabilities выбери Team и Signing Certificate = Developer ID Application.
errors:
- пункта Developer ID нет: у аккаунта нет роли Account Holder/Admin
- бесплатный аккаунт: сертификата нет, подписывай ad-hoc для себя
check:
- в списке `security find-identity` есть Developer ID Application

### dmg-для-раздачи-hdiutil
name: macOS: упаковать .app в DMG одной командой
keys: hdiutil dmg, создать dmg, установочный образ, упаковка приложения, образ диска
desc: Файл `.dmg`, в который можно перетащить приложение.
when: Нужно отправить приложение другому человеку.
steps:
1. Собери папку: `mkdir dmgroot && cp -R Имя.app dmgroot/`.
2. Добавь ярлык: `ln -s /Applications dmgroot/Applications`.
3. `hdiutil create -volname "Имя" -srcfolder dmgroot -ov -format UDZO Имя.dmg`.
4. Подпиши: `codesign -s "Developer ID Application: …" Имя.dmg`.
5. Для нотаризации: `xcrun notarytool submit Имя.dmg --keychain-profile PROFILE --wait`, затем `xcrun stapler staple Имя.dmg`.
errors:
- Операция не разрешена: `.app` не подписан или в карантине
- большой файл: используй формат UDZO, он сжимает
check:
- dmg открывается, внутри приложение и папка Applications

### подпись-ad-hoc-для-себя
name: macOS: подписать приложение ad-hoc без аккаунта
keys: codesign ad hoc, адхок подпись, не удаётся открыть приложение, xattr quarantine, разработчик не подтверждён
desc: Собственное приложение запускается без ошибок Gatekeeper.
when: Приложение собрано для себя, платного аккаунта нет.
steps:
1. `codesign --force --deep --sign - /путь/Имя.app`.
2. Проверь: `codesign --verify --verbose /путь/Имя.app`.
3. Если скачано, сними карантин: `xattr -dr com.apple.quarantine /путь/Имя.app`.
4. Запусти правым кликом > Open.
5. Для микрофона выдай разрешение в System Settings > Privacy & Security.
errors:
- Damaged and can't be opened: не снят карантин
- разрешения слетают после пересборки: подпись другая, переподпиши и выдай заново
check:
- приложение открывается без предупреждения «неизвестный разработчик»

### entitlements-микрофон-hardened-runtime
name: Xcode: разрешение микрофона и Hardened Runtime
keys: entitlements, audio-input, hardened runtime, NSMicrophoneUsageDescription, микрофон не работает после подписи
desc: Подписанное приложение получает доступ к микрофону.
when: После включения Hardened Runtime микрофон молчит.
steps:
1. В Info.plist добавь `NSMicrophoneUsageDescription` = «Нужен для голоса».
2. Signing & Capabilities > + Capability > Hardened Runtime.
3. В Hardened Runtime отметь Audio Input.
4. Если включена App Sandbox, отметь Audio Input и там.
5. Пересобери и запусти, подтверди диалог доступа.
6. Сброс решения: `tccutil reset Microphone com.твой.bundle`.
errors:
- диалога нет: в Info.plist нет строки-описания, приложение падает
- запрос не повторяется: сделай `tccutil reset`
check:
- в System Settings > Microphone приложение есть и включено

### launchagent-для-сервера
name: launchd: запускать скрипт при входе в систему (LaunchAgent)
keys: launchd plist, launchagent, автозапуск python, ~/Library/LaunchAgents, KeepAlive, RunAtLoad
desc: Python-сервер стартует при входе и перезапускается при падении.
when: Нужен фоновый процесс без Терминала.
steps:
1. Создай `~/Library/LaunchAgents/com.altron.server.plist`.
2. Ключи: `Label`, `ProgramArguments` (python и путь скрипта), `RunAtLoad` true, `KeepAlive` true, `WorkingDirectory`.
3. Добавь `StandardOutPath` и `StandardErrorPath` в `/tmp/altron.log`.
4. Включи: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.altron.server.plist`.
5. Выключи: `launchctl bootout gui/$(id -u)/com.altron.server`.
errors:
- Input/output error при bootstrap: сервис уже загружен, сначала bootout
- не стартует: пути должны быть абсолютными, смотри лог
check:
- `launchctl list | grep altron` показывает PID

### launchd-статус-и-перезапуск
name: launchd: проверить сервис и перезапустить
keys: launchctl kickstart, launchctl print, перезапуск сервиса, статус launchagent, exit code
desc: Видно, жив ли сервис, и можно перезапустить одной командой.
when: Сервис упал или не отвечает.
steps:
1. Статус: `launchctl print gui/$(id -u)/com.altron.server | head -20`.
2. Код выхода в `last exit code`, 0 — штатно.
3. Перезапуск: `launchctl kickstart -k gui/$(id -u)/com.altron.server`.
4. Лог: `tail -n 50 /tmp/altron.log`.
5. После правки plist: `bootout`, потом снова `bootstrap`.
errors:
- Could not find service: не загружен, выполни `bootstrap`
- exit 78 / 127: неверный путь или нет прав на файл
check:
- в `print` статус running и новый pid

### речь-avspeechsynthesizer
name: Swift: озвучить текст голосом системы (AVSpeechSynthesizer)
keys: avspeechsynthesizer, text to speech swift, озвучка системным голосом, avspeechutterance, говорить текст
desc: Приложение читает текст вслух системным голосом.
when: Нужна простая озвучка без внешнего сервиса.
steps:
1. `import AVFoundation`.
2. Держи `let synth = AVSpeechSynthesizer()` свойством.
3. `let u = AVSpeechUtterance(string: text)`.
4. `u.voice = AVSpeechSynthesisVoice(language: "ru-RU")`; `u.rate = 0.5`.
5. `synth.speak(u)`; остановка `synth.stopSpeaking(at: .immediate)`.
6. Список голосов: `AVSpeechSynthesisVoice.speechVoices()`.
errors:
- молчит: synth создан локально внутри функции и сразу уничтожен
- нет нужного голоса: скачай в System Settings > Accessibility > Spoken Content
check:
- текст прозвучал, остановка работает

### запись-голоса-avaudiorecorder-m4a
name: Swift: записать голос в файл m4a (AVAudioRecorder)
keys: avaudiorecorder, запись аудио, m4a, записать микрофон в файл, audio recorder swift
desc: Голос сохраняется в `.m4a` по нажатию кнопки.
when: Нужен файл записи, а не поток.
steps:
1. Запроси доступ к микрофону и добавь `NSMicrophoneUsageDescription`.
2. `let url = FileManager.default.temporaryDirectory.appendingPathComponent("rec.m4a")`.
3. Настройки: `[AVFormatIDKey: kAudioFormatMPEG4AAC, AVSampleRateKey: 44100, AVNumberOfChannelsKey: 1]`.
4. `recorder = try AVAudioRecorder(url: url, settings: s)`; `recorder.record()`.
5. Стоп: `recorder.stop()`, файл готов.
errors:
- файл пустой: recorder не сохранён в свойстве
- ошибка доступа: нет разрешения микрофона
check:
- файл воспроизводится в QuickTime

### распознавание-речи-sfspeechrecognizer
name: Swift: распознать речь из файла (SFSpeechRecognizer)
keys: sfspeechrecognizer, распознавание речи apple, speech framework, голос в текст, transcribe файл
desc: Аудиофайл превращается в текст средствами macOS.
when: Нужен бесплатный офлайн-распознаватель.
steps:
1. Добавь `NSSpeechRecognitionUsageDescription` в Info.plist.
2. `SFSpeechRecognizer.requestAuthorization { _ in }`.
3. `let r = SFSpeechRecognizer(locale: Locale(identifier: "ru-RU"))`.
4. `let req = SFSpeechURLRecognitionRequest(url: fileURL)`.
5. `r?.recognitionTask(with: req) { res, err in print(res?.bestTranscription.formattedString ?? "") }`.
6. Для офлайна: `req.requiresOnDeviceRecognition = true` (если язык поддержан).
errors:
- пустой результат: язык не поддерживается без сети
- падение при запуске: нет строки в Info.plist
check:
- в консоли печатается текст

### активное-приложение-nsworkspace
name: AppKit: узнать, какое приложение сейчас на экране (NSWorkspace)
keys: frontmostapplication, активное приложение, nsworkspace, текущая программа, bundleidentifier
desc: Приложение знает, в какой программе работает хозяин.
when: Нужен контекст «где пользователь».
steps:
1. `let app = NSWorkspace.shared.frontmostApplication`.
2. Имя: `app?.localizedName`, id: `app?.bundleIdentifier`.
3. Подписка на смену: `NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { n in … }`.
4. Из `n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication` достань app.
5. Открыть приложение: `NSWorkspace.shared.open(url)`.
errors:
- возвращается сам агент: он frontmost при клике по своему окну
- нет уведомлений: observer не сохранён
check:
- при смене программы в логе новое имя

### разрешение-accessibility-для-хоткеев
name: macOS: запросить доступ Accessibility для глобальных клавиш
keys: axisprocesstrusted, accessibility разрешение, input monitoring, cgeventtap, глобальные клавиши не работают
desc: Приложение получает право слушать клавиши и управлять окнами.
when: Хоткеи или CGEvent не срабатывают в других программах.
steps:
1. Проверь: `AXIsProcessTrusted()`.
2. Запрос с диалогом: `AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary)`.
3. Открой нужную страницу: `open "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"`.
4. Включи переключатель для приложения.
5. Для чтения клавиш также включи Input Monitoring.
6. Перезапусти приложение.
errors:
- в списке уже есть, но не работает: удали запись кнопкой «−» и добавь заново после пересборки
- не срабатывает в Терминале: нужны права и у терминала
check:
- `AXIsProcessTrusted()` возвращает true

### скриншот-экрана-screencapture
name: macOS: сделать скриншот из приложения командой screencapture
keys: screencapture, скриншот из кода, снять экран, screen recording разрешение, захват экрана
desc: Файл PNG с экрана создаётся из кода.
when: Нужно, чтобы приложение само «видело» экран.
steps:
1. Команда: `screencapture -x /tmp/s.png` (без звука).
2. Только окно: `screencapture -x -l <windowID> /tmp/w.png`.
3. Область: `screencapture -x -R x,y,w,h /tmp/r.png`.
4. Запуск из Swift: `let p = Process(); p.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")`.
5. Выдай Screen Recording в System Settings > Privacy & Security.
6. Перезапусти приложение после выдачи.
errors:
- чёрная картинка или только обои: нет Screen Recording
- нет файла: путь без прав записи
check:
- PNG содержит текущий экран

### окно-у-выреза-macbook-notch
name: AppKit: поставить окно в область выреза (notch)
keys: notch macbook, safeAreaInsets, auxiliaryTopLeftArea, островок notch, окно сверху по центру
desc: Мини-окно сидит у выреза по центру верхнего края экрана.
when: Нужен индикатор в стиле Dynamic Island.
steps:
1. `let s = NSScreen.main!`.
2. Высота выреза: `s.safeAreaInsets.top` (0 — выреза нет).
3. Ширина: между `s.auxiliaryTopLeftArea` и `s.auxiliaryTopRightArea`.
4. x = `s.frame.midX - w/2`, y = `s.frame.maxY - h`.
5. Окно: `NSPanel`, `.borderless`, `level = .statusBar`, `backgroundColor = .clear`.
6. Для всех Spaces: `collectionBehavior = [.canJoinAllSpaces, .stationary]`.
errors:
- окно ниже строки меню: `level` ниже `.statusBar`
- на внешнем мониторе пусто: проверяй `safeAreaInsets`
check:
- окно по центру верхнего края, перекрывает вырез

### скрыть-кнопки-светофор
name: AppKit/SwiftUI: убрать красные-жёлтые-зелёные кнопки окна
keys: standardWindowButton, traffic lights, светофор окна, titlebar transparent, hiddenTitleBar
desc: Окно без кнопок и без заголовка, как у утилит.
when: Нужна чистая панель без системных элементов.
steps:
1. SwiftUI: `.windowStyle(.hiddenTitleBar)` на `WindowGroup`.
2. AppKit: `window.titlebarAppearsTransparent = true`, `window.titleVisibility = .hidden`.
3. Скрыть кнопки: `[.closeButton,.miniaturizeButton,.zoomButton].forEach { window.standardWindowButton($0)?.isHidden = true }`.
4. Перетаскивание за фон: `window.isMovableByWindowBackground = true`.
5. Добавь `window.styleMask.insert(.fullSizeContentView)`, чтобы контент шёл до верха.
errors:
- окно не двигается: включи `isMovableByWindowBackground`
- нельзя закрыть: добавь свою кнопку, вызывающую `window.close()`
check:
- окно без кнопок, содержимое от края до края

### логи-oslog-и-console
name: Swift: писать логи через os.Logger и читать в Console.app
keys: os.logger, oslog, console app, log stream, отладка без xcode, print не видно
desc: Сообщения приложения видны без Xcode.
when: Нужно понять, что творится в собранном приложении.
steps:
1. `import os` и `let log = Logger(subsystem: "com.altron.app", category: "main")`.
2. `log.info("start")`, `log.error("fail: \(err.localizedDescription)")`.
3. Живой поток: `log stream --predicate 'subsystem == "com.altron.app"' --level debug`.
4. Или открой Console.app, в поиске `subsystem:com.altron.app`.
5. Включи отображение Info: Action > Include Info Messages.
errors:
- debug не видно: добавь `--level debug`
- значения `<private>`: пиши `\(x, privacy: .public)` для нужных
check:
- в `log stream` видны сообщения приложения

### spm-зависимость-в-xcode
name: Xcode: добавить Swift Package по ссылке
keys: swift package manager, spm добавить пакет, add package dependencies, package.swift, подключить библиотеку
desc: Сторонняя библиотека подключена и импортируется.
when: Нужна готовая библиотека, например Sparkle или KeyboardShortcuts.
steps:
1. File > Add Package Dependencies.
2. Вставь ссылку GitHub в поиск справа вверху.
3. Dependency Rule: Up to Next Major Version.
4. Add Package, отметь Target приложения.
5. В коде `import ИмяПакета`.
6. Обновление: File > Packages > Update to Latest Package Versions.
errors:
- Failed to resolve: нет интернета или неверный тег/версия
- No such module: пакет не добавлен в Target (General > Frameworks)
check:
- `import` без ошибки, проект собирается

### запуск-команды-process
name: Swift: запустить команду терминала и прочитать вывод (Process)
keys: process swift, nstask, shell из swift, запуск команды, pipe stdout, zsh из приложения
desc: Приложение выполняет команду и получает её текст.
when: Нужно вызвать утилиту или Python-скрипт из Swift.
steps:
1. `let p = Process(); p.executableURL = URL(fileURLWithPath: "/bin/zsh")`.
2. `p.arguments = ["-lc", "ls ~"]`.
3. `let pipe = Pipe(); p.standardOutput = pipe; p.standardError = pipe`.
4. `try p.run(); p.waitUntilExit()` (вне главного потока).
5. `let out = String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8)`.
6. Статус: `p.terminationStatus`.
errors:
- команда не найдена: у GUI-приложения нет PATH, пиши полный путь или `-l`
- App Sandbox блокирует: отключи Sandbox для личного приложения
check:
- `out` содержит вывод команды

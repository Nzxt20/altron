// Altron Mini — значок Альтрона в строке меню и мини-чат, который выезжает из-под него (http://127.0.0.1:7777/mini?pop=1).
// Клик по значку или ⌥Space (своё сочетание — меню «Сочетание клавиш» или файл mini_hotkey) — показать/спрятать; клик мимо — прячется. Правый клик — меню (пилюля, большой чат, микрофон, стоп, звуки).
// Запускается вместе с пилюлей (core/hud.py). Сборка: mini/build.sh
import Cocoa
import WebKit
import Carbon.HIToolbox

let URL_MINI = URL(string: "http://127.0.0.1:7777/mini?pop=1")!
let ROOT = "<папка Альтрона>"
let HUD = "/tmp/altron-hud"
// 21.12 #238: своё сочетание для мини-чата — строка вида «ctrl+opt+space» в этом файле; нет файла — ⌥Space
let HOTKEY_F = NSHomeDirectory() + "/Library/Application Support/Altron/mini_hotkey"
let HOTKEY_PRESETS = ["opt+space", "ctrl+space", "ctrl+opt+space", "cmd+shift+space", "ctrl+opt+a"]
let HOTKEY_KEYS: [String: Int] = [
    "space": kVK_Space, "return": kVK_Return, "a": kVK_ANSI_A, "b": kVK_ANSI_B, "c": kVK_ANSI_C, "d": kVK_ANSI_D,
    "e": kVK_ANSI_E, "f": kVK_ANSI_F, "g": kVK_ANSI_G, "h": kVK_ANSI_H, "i": kVK_ANSI_I, "j": kVK_ANSI_J, "k": kVK_ANSI_K,
    "l": kVK_ANSI_L, "m": kVK_ANSI_M, "n": kVK_ANSI_N, "o": kVK_ANSI_O, "p": kVK_ANSI_P, "q": kVK_ANSI_Q, "r": kVK_ANSI_R,
    "s": kVK_ANSI_S, "t": kVK_ANSI_T, "u": kVK_ANSI_U, "v": kVK_ANSI_V, "w": kVK_ANSI_W, "x": kVK_ANSI_X, "y": kVK_ANSI_Y,
    "z": kVK_ANSI_Z, "0": kVK_ANSI_0, "1": kVK_ANSI_1, "2": kVK_ANSI_2, "3": kVK_ANSI_3, "4": kVK_ANSI_4, "5": kVK_ANSI_5,
    "6": kVK_ANSI_6, "7": kVK_ANSI_7, "8": kVK_ANSI_8, "9": kVK_ANSI_9, "f1": kVK_F1, "f2": kVK_F2, "f3": kVK_F3,
    "f4": kVK_F4, "f5": kVK_F5, "f6": kVK_F6, "f7": kVK_F7, "f8": kVK_F8, "f9": kVK_F9, "f10": kVK_F10, "f11": kVK_F11, "f12": kVK_F12]

/// «ctrl+opt+space» → код клавиши, модификаторы Carbon и подпись «⌃⌥Space»; без модификатора или с неизвестной клавишей — nil
func parseHotKey(_ s: String) -> (key: UInt32, mods: UInt32, label: String)? {
    var mods = 0, key: Int? = nil, name = ""
    for p in s.lowercased().replacingOccurrences(of: " ", with: "").split(separator: "+").map(String.init) {
        switch p {
        case "cmd", "command", "⌘": mods |= cmdKey
        case "opt", "option", "alt", "⌥": mods |= optionKey
        case "ctrl", "control", "⌃": mods |= controlKey
        case "shift", "⇧": mods |= shiftKey
        default:
            guard key == nil, let k = HOTKEY_KEYS[p] else { return nil }
            key = k; name = p
        }
    }
    guard let k = key, mods != 0 else { return nil }
    var label = ""
    if mods & controlKey != 0 { label += "⌃" }
    if mods & optionKey != 0 { label += "⌥" }
    if mods & shiftKey != 0 { label += "⇧" }
    if mods & cmdKey != 0 { label += "⌘" }
    label += name == "space" ? "Space" : name == "return" ? "Return" : name.uppercased()
    return (UInt32(k), UInt32(mods), label)
}

final class KeyPanel: NSPanel {
    override var canBecomeKey: Bool { true }
}

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, NSWindowDelegate {
    var window: KeyPanel!
    var web: WKWebView!
    var status: NSStatusItem!
    var hotKey: EventHotKeyRef?
    var outside: Any?
    var shownAt = Date.distantPast
    let W: CGFloat = 372
    var H: CGFloat = 300
    var notch: NotchCtl?            // V3: живая чёлка MacBook (ui/notch.html)
    var fx: NSView!                 // стекло панели: NSGlassEffectView (macOS 26+) или NSVisualEffectView
    var vfx: NSVisualEffectView?    // старое стекло, если нового нет
    var tint: ((Bool) -> Void)?     // подкрасить новое стекло под тему: светлая — молочное, тёмная — дымчатое

    func applicationDidFinishLaunching(_ n: Notification) {
        NSApp.appearance = NSAppearance(named: .darkAqua)
        let cfg = WKWebViewConfiguration()
        cfg.mediaTypesRequiringUserActionForPlayback = []   // ответ голосом играет без нового клика
        cfg.websiteDataStore = .default()
        cfg.userContentController.add(self, name: "bar")
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: W, height: H), configuration: cfg)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.setValue(false, forKey: "drawsBackground")
        web.autoresizingMask = [.width, .height]

        if #available(macOS 26.0, *), !CommandLine.arguments.contains("--oldglass") {
            // liquid glass как в macOS 26: система сама рисует преломление, блик по кромке и тень
            let g = NSGlassEffectView(frame: NSRect(x: 0, y: 0, width: W, height: H))
            g.cornerRadius = 28
            g.autoresizingMask = [.width, .height]
            g.contentView = web
            g.wantsLayer = true
            fx = g
            tint = { light in g.tintColor = light ? NSColor(calibratedWhite: 1, alpha: 0.10) : NSColor(calibratedWhite: 0.05, alpha: 0.10) }
        } else {
            // стекло: размытый фон под панелью, большое скругление — страница внутри прозрачная
            let v = NSVisualEffectView(frame: NSRect(x: 0, y: 0, width: W, height: H))
            v.material = .hudWindow
            v.blendingMode = .behindWindow
            v.state = .active
            v.autoresizingMask = [.width, .height]
            v.wantsLayer = true
            v.layer?.cornerRadius = 28
            v.layer?.cornerCurve = .continuous
            v.layer?.masksToBounds = true
            v.layer?.borderWidth = 1
            v.layer?.borderColor = NSColor(calibratedWhite: 1, alpha: 0.14).cgColor
            let r: CGFloat = 28, m = NSImage(size: NSSize(width: 2 * r + 1, height: 2 * r + 1), flipped: false) { rect in
            NSColor.black.setFill(); NSBezierPath(roundedRect: rect, xRadius: r, yRadius: r).fill(); return true }
            m.capInsets = NSEdgeInsets(top: r, left: r, bottom: r, right: r)
            m.resizingMode = .stretch
            v.maskImage = m
            v.addSubview(web)
            vfx = v; fx = v
        }
        let box = NSView(frame: NSRect(x: 0, y: 0, width: W, height: H))
        box.wantsLayer = true
        box.addSubview(fx)

        window = KeyPanel(contentRect: NSRect(x: 0, y: 0, width: W, height: H), styleMask: [.borderless, .nonactivatingPanel],
                          backing: .buffered, defer: false)
        window.isFloatingPanel = true
        window.level = .statusBar
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .transient]
        window.backgroundColor = .clear
        window.isOpaque = false
        window.hasShadow = true
        window.isReleasedWhenClosed = false
        window.hidesOnDeactivate = false
        window.delegate = self
        window.contentView = box
        load()

        status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        status.button?.image = chain()
        status.button?.action = #selector(clicked)
        status.button?.target = self
        status.button?.sendAction(on: [.leftMouseUp, .rightMouseUp])
        refreshMic()
        Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { _ in self.refreshMic() }
        // 21.12: клик по пилюле или кружку (core/hud.py) — открыть/закрыть мини-чат
        DistributedNotificationCenter.default().addObserver(forName: Notification.Name("com.altron.mini.toggle"), object: nil, queue: .main) { _ in self.toggle() }
        registerHotKey()
        if !CommandLine.arguments.contains("--nonotch") { notch = NotchCtl(app: self) }   // V3: живая чёлка
        let a = CommandLine.arguments   // для проверки: --show открыть панель, --ask "вопрос" — сразу спросить
        if a.contains("--show") { DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { self.show() } }
        if let i = a.firstIndex(of: "--ask"), i + 1 < a.count, let d = try? JSONSerialization.data(withJSONObject: [a[i + 1]]),
           let q = String(data: d, encoding: .utf8) {
            DispatchQueue.main.asyncAfter(deadline: .now() + 2.5) { self.web.evaluateJavaScript("ask(\(q)[0])", completionHandler: nil) }
        }
    }

    // свой знак — цепочка из пяти узлов (как на пилюле)
    func chain(off: Bool = false) -> NSImage {
        let img = NSImage(size: NSSize(width: 26, height: 16))
        img.lockFocus()
        NSColor.black.set()
        let ys: [CGFloat] = [5, 10.5, 7, 11.5, 6]
        let ln = NSBezierPath()
        ln.move(to: NSPoint(x: 3, y: ys[0]))
        for i in 1..<5 { ln.line(to: NSPoint(x: 3 + CGFloat(i) * 5, y: ys[i])) }
        ln.lineWidth = 1.2
        ln.stroke()
        for i in 0..<5 { NSBezierPath(ovalIn: NSRect(x: 3 + CGFloat(i) * 5 - 2.2, y: ys[i] - 2.2, width: 4.4, height: 4.4)).fill() }
        if off {                                   // 21.12 #239: микрофон выключен — значок перечёркнут
            let s = NSBezierPath(); s.move(to: NSPoint(x: 2, y: 1)); s.line(to: NSPoint(x: 24, y: 15)); s.lineWidth = 1.8; s.lineCapStyle = .round; s.stroke()
        }
        img.unlockFocus()
        img.isTemplate = true
        return img
    }

    // ---- микрофон Альтрона: флаг mic_off (слух/приветствие подхватывают его за ~0,5 с) ----
    let MIC_OFF = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/Altron/mic_off")
    var micOn: Bool { !FileManager.default.fileExists(atPath: MIC_OFF.path) }
    var lastMic: Bool? = nil
    var hotKeyOK = true
    var hotKeyLabel = "⌥Space"      // 21.12 #238: подпись текущего сочетания (меню, подсказка)
    var hotKeySpec = "opt+space"
    var modal = false               // открыт системный диалог страницы — панель не прячем
    var loadedRev = ""

    var pauseF: String { MIC_OFF.deletingLastPathComponent().appendingPathComponent("mic_pause_until").path }
    var capsF: String { MIC_OFF.deletingLastPathComponent().appendingPathComponent("hud_captions_off").path }
    var capsOff: Bool { FileManager.default.fileExists(atPath: capsF) }
    func refreshMic() {
        if let s = try? String(contentsOfFile: pauseF, encoding: .utf8), let until = Double(s.trimmingCharacters(in: .whitespacesAndNewlines)) {
            if micOn { try? FileManager.default.removeItem(atPath: pauseF) }        // слух включили руками раньше
            else if Date().timeIntervalSince1970 > until {                          // «Пауза на 1 час» кончилась
                try? FileManager.default.removeItem(at: MIC_OFF); try? FileManager.default.removeItem(atPath: pauseF)
            }
        }
        if micOn != lastMic { lastMic = micOn; status.button?.image = chain(off: !micOn) }
        status.button?.alphaValue = micOn ? 1.0 : 0.62
        status.button?.toolTip = "Альтрон. Клик — мини-чат" + (hotKeyOK ? " (\(hotKeyLabel))" : "") + ", правый клик — меню. Микрофон " + (micOn ? "включён" : "выключен")
    }

    @objc func toggleMic() {
        if micOn {
            try? FileManager.default.createDirectory(at: MIC_OFF.deletingLastPathComponent(), withIntermediateDirectories: true)
            FileManager.default.createFile(atPath: MIC_OFF.path, contents: Data())
        } else {
            try? FileManager.default.removeItem(at: MIC_OFF)
        }
        try? FileManager.default.removeItem(atPath: pauseF)
        refreshMic()
        web.evaluateJavaScript("typeof micGet==='function'&&micGet()", completionHandler: nil)
    }

    func touch(_ path: String) {
        try? FileManager.default.createDirectory(atPath: (path as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        try? String(Date().timeIntervalSince1970).write(toFile: path, atomically: true, encoding: .utf8)
    }
    func open(_ app: String) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/open")
        p.arguments = ["-a", NSHomeDirectory() + "/Applications/" + app + ".app"]
        try? p.run()
    }
    @objc func pauseHour() {
        try? FileManager.default.createDirectory(at: MIC_OFF.deletingLastPathComponent(), withIntermediateDirectories: true)
        FileManager.default.createFile(atPath: MIC_OFF.path, contents: Data())
        try? String(Int(Date().timeIntervalSince1970) + 3600).write(toFile: pauseF, atomically: true, encoding: .utf8)
        refreshMic()
        web.evaluateJavaScript("typeof micGet==='function'&&micGet()", completionHandler: nil)
    }
    @objc func toggleCaps() { if capsOff { try? FileManager.default.removeItem(atPath: capsF) } else { touch(capsF) } }
    @objc func showPill() { touch(HUD + "/show"); open("Altron Bar") }          // пилюля не запущена — поднимется, запущена — развернётся
    @objc func typeToPill() { touch(HUD + "/show"); touch(HUD + "/do_focus"); open("Altron Bar"); hide() }   // 21.12 #240: пилюля не запущена — поднять
    @objc func openChat() { hide(); open("Altron Chat") }
    @objc func stopAll() {
        touch(ROOT + "/cache/stop.flag")
        if !soundsOff { NSSound(named: "Pop")?.play() }          // 21.12 #240: отклик на «Стоп»
        status.button?.alphaValue = 0.3
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { self.refreshMic() }
    }
    var soundsOff: Bool { FileManager.default.fileExists(atPath: ROOT + "/cache/hud_nosound") }
    @objc func toggleSounds() {
        if soundsOff { try? FileManager.default.removeItem(atPath: ROOT + "/cache/hud_nosound") } else { touch(ROOT + "/cache/hud_nosound") }
    }
    @objc func quit() { NSApp.terminate(nil) }

    // левый клик — мини-чат; правый (или ⌥/⌃-клик) — меню
    var clickAt = NSPoint.zero, clickT = Date.distantPast
    @objc func clicked() {
        let ev = NSApp.currentEvent
        if ev?.type == .leftMouseUp || ev?.type == .leftMouseDown { clickAt = NSEvent.mouseLocation; clickT = Date() }
        if ev?.type == .rightMouseUp || ev?.modifierFlags.contains(.option) == true || ev?.modifierFlags.contains(.control) == true {
            status.menu = buildMenu()
            status.button?.performClick(nil)
            status.menu = nil
        } else {
            toggle()
        }
    }

    // V3: одно меню для значка и правого клика по чёлке
    func buildMenu() -> NSMenu {
            let menu = NSMenu()
            @discardableResult func add(_ t: String, _ s: Selector, _ key: String = "", _ mods: NSEvent.ModifierFlags = []) -> NSMenuItem {
                let i = NSMenuItem(title: t, action: s, keyEquivalent: key); i.keyEquivalentModifierMask = mods; i.target = self; menu.addItem(i); return i }
            // V3 аудит п.14: сочетания — справа, как в macOS, а не в тексте пункта
            if hotKeyOK && hotKeyLabel == "⌥Space" { add("Мини-чат", #selector(toggle), " ", [.option]) }
            else { add(hotKeyOK ? "Мини-чат  (\(hotKeyLabel))" : "Мини-чат", #selector(toggle)) }
            let hk = NSMenu()                // 21.12 #238: своё сочетание вместо ⌥Space
            for spec in HOTKEY_PRESETS {
                guard let p = parseHotKey(spec) else { continue }
                let i = NSMenuItem(title: p.label, action: #selector(pickHotKey(_:)), keyEquivalent: "")
                i.target = self; i.representedObject = spec; i.state = hotKeyOK && p.label == hotKeyLabel ? .on : .off
                hk.addItem(i)
            }
            let hki = NSMenuItem(title: "Сочетание клавиш", action: nil, keyEquivalent: ""); hki.submenu = hk; menu.addItem(hki)
            add("Написать команду в пилюлю  (Control дважды)", #selector(typeToPill))
            menu.addItem(.separator())
            add("Показать пилюлю", #selector(showPill))
            add("Открыть Altron Chat", #selector(openChat), " ", [.option, .shift])
            menu.addItem(.separator())
            add(micOn ? "Выключить слух" : "Включить слух", #selector(toggleMic))
            if micOn { add("Пауза слуха на 1 час", #selector(pauseHour)) }
            add(capsOff ? "Показывать подписи у пилюли" : "Скрыть подписи у пилюли", #selector(toggleCaps))
            add("Стоп — остановить Альтрона", #selector(stopAll))
            add(soundsOff ? "Включить звуки" : "Выключить звуки", #selector(toggleSounds))
            menu.addItem(.separator())
            add("Закрыть Altron Mini", #selector(quit))
            return menu
    }

    // кнопки внутри мини-чата
    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        let msg = m.body as? String ?? ""
        if msg.hasPrefix("h:"), let v = Double(msg.dropFirst(2)) { resize(CGFloat(v)); return }
        if msg.hasPrefix("snd:") { let n = String(msg.dropFirst(4)); chime(n, n == "send" ? 0.16 : 0.4); return }
        switch msg {
        case "pill": showPill()
        case "chat": openChat()
        case "close": hide()
        case "mic-settings": if let u = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone") { NSWorkspace.shared.open(u) }
        default: break
        }
    }

    func load() { loadedRev = uiRev(); web.load(URLRequest(url: URL_MINI, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 5)) }
    func uiRev() -> String {                      // 21.12 #222: версия страницы = время правки её файлов
        ["mini.html", "mini-extra.js", "altron-motion.js", "cards.js"].map { f -> String in
            let d = (try? FileManager.default.attributesOfItem(atPath: ROOT + "/ui/" + f))?[.modificationDate] as? Date
            return String(Int(d?.timeIntervalSince1970 ?? 0)) }.joined(separator: ".")
    }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { load() }   // 21.12 #222: страница упала — загрузить заново

    // ---- 21.12 #199/#200: диалоги страницы (confirm/alert/prompt) и выбор файла — как в Altron Chat ----
    func dialog(_ a: NSAlert) -> NSApplication.ModalResponse {
        modal = true; NSApp.activate(ignoringOtherApps: true)
        let r = a.runModal(); modal = false
        window.makeKeyAndOrderFront(nil); return r
    }
    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping () -> Void) {
        let a = NSAlert(); a.messageText = m; _ = dialog(a); done()
    }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping (Bool) -> Void) {
        let a = NSAlert(); a.messageText = m
        a.addButton(withTitle: "Да"); a.addButton(withTitle: "Отмена")
        done(dialog(a) == .alertFirstButtonReturn)
    }
    func webView(_ w: WKWebView, runJavaScriptTextInputPanelWithPrompt p: String, defaultText d: String?, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping (String?) -> Void) {
        let a = NSAlert(); a.messageText = p
        let t = NSTextField(frame: NSRect(x: 0, y: 0, width: 300, height: 24)); t.stringValue = d ?? ""
        a.accessoryView = t
        a.addButton(withTitle: "Готово"); a.addButton(withTitle: "Отмена")
        a.window.initialFirstResponder = t
        done(dialog(a) == .alertFirstButtonReturn ? t.stringValue : nil)
    }
    func webView(_ w: WKWebView, runOpenPanelWith p: WKOpenPanelParameters, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping ([URL]?) -> Void) {
        let o = NSOpenPanel()
        o.allowsMultipleSelection = p.allowsMultipleSelection
        o.canChooseDirectories = p.allowsDirectories
        modal = true; NSApp.activate(ignoringOtherApps: true)
        let r = o.runModal(); modal = false
        window.makeKeyAndOrderFront(nil)
        done(r == .OK ? o.urls : nil)
    }

    // Альтрон ещё не запущен — повторить через 3 с
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) {
        w.loadHTMLString("<body style='background:#0b0607;color:#8b8b91;font:14px -apple-system;padding:28px'>Альтрон запускается…</body>", baseURL: nil)
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { self.load() }
    }

    @objc func toggle() { window.isVisible ? hide() : show() }

    // микрофон страницы (голос в панели) — только своему локальному интерфейсу
    func webView(_ w: WKWebView, requestMediaCapturePermissionFor o: WKSecurityOrigin, initiatedByFrame f: WKFrameInfo,
                 type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(o.host == "127.0.0.1" || o.host == "localhost" ? .grant : .deny)
    }

    func anchor() -> (CGFloat, CGFloat) {      // середина значка и верх панели
        // 21.12 13:40 (хозяин): мини-чат — popover прямо под значком Альтрона в строке меню, как у Dots
        var x: CGFloat = 0, top: CGFloat = 0
        if Date().timeIntervalSince(clickT) < 1.5, let s = NSScreen.screens.first(where: { $0.frame.contains(clickAt) }) {
            // 21.12 (хозяин): popover прямо под точкой клика по значку, как у Dots (рамка значка в macOS 26+ бывает неверной)
            let v = s.visibleFrame
            return (min(max(clickAt.x - W / 2, v.minX + 8), v.maxX - W - 8), v.maxY - 6)
        }
        if let b = status.button?.window?.frame, b.width > 0 {
            x = b.midX - W / 2; top = b.minY - 6
        } else if let s = NSScreen.main?.visibleFrame {
            x = s.maxX - W - 12; top = s.maxY - 6
        }
        if let s = (status.button?.window?.screen ?? NSScreen.main)?.visibleFrame {
            x = min(max(x, s.minX + 8), s.maxX - W - 8)
        }
        return (x, top)
    }

    // страница сообщает нужную высоту: панель растёт вниз вместе с разговором
    func resize(_ h: CGFloat) {
        let nh = min(max(h, 200), 640)
        if abs(nh - H) < 2 { return }
        H = nh
        guard window.isVisible else { return }
        let top = window.frame.maxY
        let end = NSRect(x: window.frame.minX, y: top - H, width: W, height: H)
        NSAnimationContext.runAnimationGroup { c in
            c.duration = 0.22
            c.timingFunction = CAMediaTimingFunction(controlPoints: 0.2, 0.9, 0.2, 1)
            window.animator().setFrame(end, display: true)
        }
        note(end)
    }
    func note(_ f: NSRect) {
        try? "\(Int(f.minX)) \(Int((NSScreen.screens.first?.frame.height ?? 0) - f.maxY)) \(Int(f.width)) \(Int(f.height))".write(toFile: HUD + "/mini_frame", atomically: true, encoding: .utf8)
    }

    // панель «выпрыгивает» из значка: масштаб от верхней середины + прозрачность, пружина
    // свои тихие звуки (ui/mini_*.wav): open/close — открытие и закрытие, send — отправка, start/end — голос вкл/выкл
    var sounds: [String: NSSound] = [:]
    func chime(_ name: String, _ vol: Float) {
        if soundsOff { return }
        if sounds[name] == nil { sounds[name] = NSSound(contentsOfFile: ROOT + "/ui/mini_" + name + ".wav", byReference: true) }
        guard let snd = sounds[name] else { return }
        snd.volume = vol; snd.stop(); snd.play()
    }
    func show() {
        if !window.isVisible { chime("open", 0.32) }
        let args = CommandLine.arguments       // --dark / --light: только для проверочных снимков, файл темы не трогают
        let light = args.contains("--dark") ? false : args.contains("--light") ? true
            : ((try? String(contentsOfFile: NSHomeDirectory() + "/Library/Application Support/Altron/theme", encoding: .utf8)) ?? "").hasPrefix("light")
        NSApp.appearance = NSAppearance(named: light ? .aqua : .darkAqua)       // тема как в большом чате
        vfx?.material = light ? .popover : .hudWindow
        vfx?.layer?.borderColor = NSColor(calibratedWhite: light ? 0 : 1, alpha: light ? 0.10 : 0.14).cgColor
        window.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
        tint?(light)
        web.evaluateJavaScript("document.documentElement.classList.toggle('light', \(light))", completionHandler: nil)
        if loadedRev != uiRev() { load() }      // 21.12 #222: страницу поправили — показать новую
        let (x, top) = anchor()
        let end = NSRect(x: x, y: top - H, width: W, height: H)
        window.setFrame(end, display: true)
        window.alphaValue = 0
        if keep { window.orderFrontRegardless() } else { window.makeKeyAndOrderFront(nil) }   // проверочный снимок не забирает клавиатуру
        if let l = fx.layer {
            func about(_ k: CGFloat) -> CATransform3D {      // масштаб вокруг верхней середины панели
                var t = CATransform3DMakeTranslation(W / 2, H, 0)
                t = CATransform3DScale(t, k, k, 1)
                return CATransform3DTranslate(t, -W / 2, -H, 0)
            }
            let sp = CASpringAnimation(keyPath: "transform")
            sp.fromValue = about(0.72)
            sp.toValue = CATransform3DIdentity
            sp.mass = 1; sp.stiffness = 300; sp.damping = 21; sp.initialVelocity = 4
            sp.duration = sp.settlingDuration
            l.add(sp, forKey: "pop")
        }
        NSAnimationContext.runAnimationGroup { c in
            c.duration = 0.16
            window.animator().alphaValue = 1
        }
        shownAt = Date()
        note(end)
        window.invalidateShadow()
        web.evaluateJavaScript("document.getElementById('q')?.focus();window.popShown&&popShown()", completionHandler: nil)
        if outside == nil {
            outside = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown]) { [weak self] _ in if !(self?.keep ?? false) && !(self?.modal ?? false) { self?.hide() } }
        }
    }

    func hide() {
        if let o = outside { NSEvent.removeMonitor(o); outside = nil }
        guard window.isVisible else { return }
        chime("close", 0.3)
        web.evaluateJavaScript("window.popHidden&&popHidden()", completionHandler: nil)
        if let l = fx.layer {
            var t = CATransform3DMakeTranslation(W / 2, H, 0)
            t = CATransform3DScale(t, 0.9, 0.9, 1)
            t = CATransform3DTranslate(t, -W / 2, -H, 0)
            let a = CABasicAnimation(keyPath: "transform")
            a.toValue = t; a.duration = 0.13
            l.add(a, forKey: "out")
        }
        NSAnimationContext.runAnimationGroup({ c in
            c.duration = 0.12
            window.animator().alphaValue = 0
        }, completionHandler: { self.window.orderOut(nil) })
    }

    let keep = CommandLine.arguments.contains("--keep")   // только для проверочных снимков: не закрываться по клику мимо
    func windowDidResignKey(_ n: Notification) { if !keep, !modal, Date().timeIntervalSince(shownAt) > 0.4 { hide() } }

    func registerHotKey() {
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        let me = Unmanaged.passUnretained(self).toOpaque()
        InstallEventHandler(GetApplicationEventTarget(), { _, ev, ctx in
            let app = Unmanaged<App>.fromOpaque(ctx!).takeUnretainedValue()
            var hk = EventHotKeyID()          // V3: id 1 — мини-чат, id 2 — Esc во время «слушаю/говорю» (стоп)
            GetEventParameter(ev, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &hk)
            DispatchQueue.main.async { if hk.id == 2 { app.notch?.escape() } else { app.toggle() } }
            return noErr
        }, 1, &spec, me, nil)
        let want = ((try? String(contentsOfFile: HOTKEY_F, encoding: .utf8)) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !applyHotKey(want.isEmpty ? "opt+space" : want), !want.isEmpty { applyHotKey("opt+space") }   // плохое/занятое — ⌥Space
    }

    /// 21.12 #238: снять прежнее сочетание и поставить новое; занято другой программой или не разобрано — false
    @discardableResult func applyHotKey(_ spec: String) -> Bool {
        guard let p = parseHotKey(spec) else {
            try? "hotkey bad: \(spec)".write(toFile: HUD + "/mini_hotkey_err", atomically: true, encoding: .utf8)
            return false
        }
        if let old = hotKey { UnregisterEventHotKey(old); hotKey = nil }
        let id = EventHotKeyID(signature: OSType(0x414C5452), id: 1)   // 'ALTR'
        let st = RegisterEventHotKey(p.key, p.mods, id, GetApplicationEventTarget(), 0, &hotKey)
        hotKeyOK = st == noErr && hotKey != nil              // 21.12 #238: занято другой программой — не обещаем сочетание
        if hotKeyOK { hotKeyLabel = p.label; hotKeySpec = spec }
        else { try? "hotkey \(st) \(spec)".write(toFile: HUD + "/mini_hotkey_err", atomically: true, encoding: .utf8) }
        refreshMic()
        return hotKeyOK
    }

    @objc func pickHotKey(_ sender: NSMenuItem) {
        guard let spec = sender.representedObject as? String else { return }
        let prev = hotKeySpec
        if applyHotKey(spec) {
            try? FileManager.default.createDirectory(atPath: (HOTKEY_F as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
            try? spec.write(toFile: HOTKEY_F, atomically: true, encoding: .utf8)
        } else {
            NSSound.beep()                                   // занято — возвращаем прежнее
            applyHotKey(prev)
        }
    }

    func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows f: Bool) -> Bool { return true }
}

// ===== V3: живая чёлка MacBook =====
// Окно поверх строки меню ровно над вырезом камеры (NSScreen.safeAreaInsets + auxiliaryTopLeft/RightArea).
// Рисует ui/notch.html (оригинальный медный нейрон → волна). Состояние берёт у core/hud.py (/tmp/altron-hud/view.json),
// громкость микрофона — level, голос Альтрона — out (пишет core/voice_out.py). Нет выреза (внешний монитор) — окна нет,
// работает пилюля hud.py. Клик — мини-панель, двойной — Altron Chat, правый — меню, ■ / Esc — стоп.
final class NotchView: NSView {
    weak var ctl: NotchCtl?
    override func acceptsFirstMouse(for e: NSEvent?) -> Bool { true }
    override func mouseDown(with e: NSEvent) {
        let p = convert(e.locationInWindow, from: nil)
        ctl?.click(NSPoint(x: p.x, y: bounds.height - p.y), double: e.clickCount >= 2)
    }
    override func rightMouseDown(with e: NSEvent) { ctl?.menu(e, in: self) }
}

final class NotchCtl: NSObject, WKScriptMessageHandler {
    struct Geo: Equatable { var cx: CGFloat; var top: CGFloat; var nw: CGFloat; var nh: CGFloat }
    let NW: CGFloat = 640, NH: CGFloat = 150
    unowned let app: App
    var win: NSPanel!
    var web: WKWebView!
    var geo: Geo?
    var hit = NSRect.zero, stopR = NSRect.zero, stopOn = false
    var inside = false, inSince: Date? = nil, hover = false
    var view: [String: Any] = [:], viewMt = Date.distantPast
    var escKey: EventHotKeyRef?
    var lastOwner = Date.distantPast, n = 0, alive = false, uiRev = ""

    init(app: App) {
        self.app = app
        super.init()
        let cfg = WKWebViewConfiguration()
        cfg.userContentController.add(self, name: "notch")
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: NW, height: NH), configuration: cfg)
        web.setValue(false, forKey: "drawsBackground")
        web.autoresizingMask = [.width, .height]
        let box = NotchView(frame: NSRect(x: 0, y: 0, width: NW, height: NH))
        box.ctl = self
        let root = NSView(frame: box.frame)
        root.addSubview(web)
        root.addSubview(box)
        box.autoresizingMask = [.width, .height]
        win = NSPanel(contentRect: NSRect(x: 0, y: 0, width: NW, height: NH), styleMask: [.borderless, .nonactivatingPanel],
                      backing: .buffered, defer: false)
        win.level = NSWindow.Level(rawValue: NSWindow.Level.statusBar.rawValue + 2)   // над строкой меню, как пилюля
        win.collectionBehavior = [.canJoinAllSpaces, .stationary, .fullScreenAuxiliary, .ignoresCycle]
        win.backgroundColor = .clear
        win.isOpaque = false
        win.hasShadow = false
        win.hidesOnDeactivate = false
        win.ignoresMouseEvents = true
        win.isReleasedWhenClosed = false
        win.contentView = root
        let ui = URL(fileURLWithPath: ROOT + "/ui")
        web.loadFileURL(ui.appendingPathComponent("notch.html"), allowingReadAccessTo: ui)
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in self?.layout() }
        layout()
        Timer.scheduledTimer(withTimeInterval: 1.0 / 30, repeats: true) { [weak self] _ in self?.tick() }
    }

    /// вырез на главном экране (со строкой меню): центр, верх, ширина, высота — или nil
    func notchGeo() -> Geo? {
        guard let s = NSScreen.screens.first else { return nil }
        if s.safeAreaInsets.top > 0, let l = s.auxiliaryTopLeftArea, let r = s.auxiliaryTopRightArea, r.minX - l.maxX > 40 {
            return Geo(cx: (l.maxX + r.minX) / 2, top: s.frame.maxY, nw: r.minX - l.maxX, nh: s.safeAreaInsets.top)
        }
        // 22.12 (хозяин): Mac без выреза (Mac mini, внешний монитор) — виртуальная чёрная чёлка по центру строки меню.
        // Размер совпадает с core/hud.py notch_geo (VNW = 186, высота — строка меню).
        var mb = s.frame.maxY - s.visibleFrame.maxY
        if mb < 18 || mb > 44 { mb = NSStatusBar.system.thickness > 0 ? NSStatusBar.system.thickness : 24 }
        return Geo(cx: s.frame.midX, top: s.frame.maxY, nw: 186, nh: mb.rounded())
    }
    func layout() {
        geo = notchGeo()
        if let g = geo { win.setFrame(NSRect(x: g.cx - NW / 2, y: g.top - NH, width: NW, height: NH), display: false) }
    }

    func hudAlive() -> Bool {
        guard let s = try? String(contentsOfFile: HUD + "/pid", encoding: .utf8), let pid = Int32(s.trimmingCharacters(in: .whitespacesAndNewlines)) else { return false }
        return kill(pid, 0) == 0
    }
    func num(_ f: String) -> Double? {
        (try? String(contentsOfFile: HUD + "/" + f, encoding: .utf8)).flatMap { Double($0.trimmingCharacters(in: .whitespacesAndNewlines)) }
    }
    func mtime(_ f: String) -> Date? { (try? FileManager.default.attributesOfItem(atPath: HUD + "/" + f))?[.modificationDate] as? Date }

    /// громкость голоса Альтрона сейчас: строки «время rms» (расписание звука), -1 — данных нет
    func outLevel() -> Double {
        guard let m = mtime("out"), Date().timeIntervalSince(m) < 60, let s = try? String(contentsOfFile: HUD + "/out", encoding: .utf8) else { return -1 }
        let now = Date().timeIntervalSince1970
        var best = 0.0
        for line in s.split(separator: "\n") {
            let p = line.split(separator: " ")
            guard p.count == 2, let t = Double(p[0]), let v = Double(p[1]) else { continue }
            if abs(t - now) < 0.07 { best = max(best, v) }
        }
        return min(1, best * 4.5)
    }

    var lastJS = "", lastIdle = false
    func tick() {
        n += 1
        // V3 аудит: свёрнутая чёлка в покое — полный проход 10 раз/с; мышь проверяем каждый тик
        if lastIdle && n % 3 != 0 && n % 15 != 1 && win.isVisible && mtime("view.json") == viewMt {
            let m = NSEvent.mouseLocation, f = win.frame
            if !hit.insetBy(dx: -2, dy: -2).contains(NSPoint(x: m.x - f.minX, y: f.maxY - m.y)) { return }
        }
        if n % 30 == 1 {
            layout()
            let rev = ["notch.html", "altron-motion.js", "altron-tokens.css"].map { f -> String in   // правка файлов — перезагрузить чёлку
                String(Int(((try? FileManager.default.attributesOfItem(atPath: ROOT + "/ui/" + f))?[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0)) }.joined(separator: ".")
            if rev != uiRev { if !uiRev.isEmpty { web.reload() }; uiRev = rev }
            // 22.12 проверка без доступа к экрану (ssh, тесты): файл notch_snap → снимок своего окна чёлки + его рамка
            if FileManager.default.fileExists(atPath: HUD + "/notch_snap") {
                try? FileManager.default.removeItem(atPath: HUD + "/notch_snap")
                let f = win.frame, sf = NSScreen.screens.first?.frame ?? .zero
                try? "win \(f.minX) \(f.minY) \(f.width) \(f.height) screen \(sf.width) \(sf.height) notch \(geo.map { "\($0.cx) \($0.nw) \($0.nh)" } ?? "-") visible \(win.isVisible)"
                    .write(toFile: HUD + "/notch_snap.txt", atomically: true, encoding: .utf8)
                let js = "(()=>{const c=[...document.querySelectorAll('canvas')],o=document.createElement('canvas'),d=devicePixelRatio||1;" +
                    "o.width=innerWidth*d;o.height=innerHeight*d;const x=o.getContext('2d');for(const e of c){const r=e.getBoundingClientRect();" +
                    "if(r.width>0)x.drawImage(e,r.left*d,r.top*d,r.width*d,r.height*d)}return o.toDataURL('image/png').split(',')[1]})()"
                web.evaluateJavaScript(js) { r, e in   // холсты чёлки (снимок WKWebView их не видит)
                    if let b = r as? String, let png = Data(base64Encoded: b) { try? png.write(to: URL(fileURLWithPath: HUD + "/notch_snap.png")) }
                    else { try? "js: \(String(describing: e))".write(toFile: HUD + "/notch_snap.err", atomically: true, encoding: .utf8) }
                }
            }
        }
        if let m = mtime("view.json"), m != viewMt, let d = try? Data(contentsOf: URL(fileURLWithPath: HUD + "/view.json")),
           let j = try? JSONSerialization.jsonObject(with: d) as? [String: Any] { viewMt = m; view = j }
        let fs = view["fs"] as? Bool ?? false
        if n % 15 == 1 { alive = hudAlive() }         // пилюлю убрали совсем («Убрать») — и чёлку не показываем
        let want = geo != nil && !fs && alive
        if want != win.isVisible {
            if want { win.orderFrontRegardless() } else { win.orderOut(nil); setEsc(false) }
        }
        guard want, let g = geo else { return }
        if Date().timeIntervalSince(lastOwner) > 1 { lastOwner = Date(); try? String(Date().timeIntervalSince1970).write(toFile: HUD + "/notch_owner", atomically: true, encoding: .utf8) }
        // мышь: клики только по фигуре чёлки, остальное — насквозь; наведение с задержкой
        let m = NSEvent.mouseLocation, f = win.frame
        let p = NSPoint(x: m.x - f.minX, y: f.maxY - m.y)
        let inNow = hit.insetBy(dx: -2, dy: -2).contains(p)
        if inNow != inside { inside = inNow; inSince = inNow ? Date() : nil; win.ignoresMouseEvents = !inNow }
        hover = inside && Date().timeIntervalSince(inSince ?? Date()) > 0.18
        let st = view["st"] as? String ?? "idle", speech = view["speech"] as? Bool ?? false, voice = view["voice"] as? Bool ?? speech
        let micOn = app.micOn
        let lv = voice ? min(1, (num("level") ?? 0) * 14) : 0
        let busy = speech || st == "speak"
        lastIdle = st == "idle" && !voice && !hover && !inside
        setEsc(busy)
        let d: [String: Any] = ["st": st, "speech": speech && micOn, "voice": voice && micOn, "text": view["text"] as? String ?? "", "lv": lv,
                                "out": st == "speak" ? outLevel() : -1, "mic": micOn, "hover": hover,
                                "nw": g.nw, "nh": g.nh, "t0": view["t0"] as? Double ?? 0]
        if let js = try? JSONSerialization.data(withJSONObject: d), let s = String(data: js, encoding: .utf8) {
            if s != lastJS { lastJS = s; web.evaluateJavaScript("window.N&&N.set(\(s))", completionHandler: nil) }   // V3 аудит: только при изменении
        }
    }

    func userContentController(_ c: WKUserContentController, didReceive msg: WKScriptMessage) {
        let s = msg.body as? String ?? ""
        if s.hasPrefix("hit:") {
            let v = s.dropFirst(4).split(separator: ",").compactMap { Double($0) }.map { CGFloat($0) }
            if v.count == 9 {
                hit = NSRect(x: v[0], y: v[1], width: v[2], height: v[3])
                stopOn = v[4] > 0
                stopR = NSRect(x: v[5], y: v[6], width: v[7], height: v[8])
            }
        } else if s == "stop" { stop() }
    }

    func click(_ p: NSPoint, double: Bool) {
        if stopOn && stopR.insetBy(dx: -4, dy: -4).contains(p) {
            web.evaluateJavaScript("(b=>{b.classList.add('press');setTimeout(()=>b.classList.remove('press'),120)})(document.getElementById('stop'))", completionHandler: nil)
            stop(); return
        }
        if double { app.openChat(); return }
        app.toggleMic()                       // решение хозяина №3: клик по чёлке — слух вкл/выкл
    }
    func menu(_ e: NSEvent, in v: NSView) { NSMenu.popUpContextMenu(app.buildMenu(), with: e, for: v) }

    /// ■ / Esc: остановить ответ или текущую фразу (как ■ у пилюли)
    func stop() {
        app.touch(ROOT + "/cache/stop.flag")
        let j = "{\"state\": \"idle\", \"text\": \"\", \"t\": \(Date().timeIntervalSince1970)}"
        try? j.write(toFile: HUD + "/state.json", atomically: true, encoding: .utf8)
        app.chime("close", 0.25)
    }
    func escape() { if win.isVisible { stop() } }

    /// Esc глобально — только пока Альтрон слушает фразу или говорит (не дольше), чтобы не отнимать Esc у программ
    func setEsc(_ on: Bool) {
        if on == (escKey != nil) { return }
        if on {
            let id = EventHotKeyID(signature: OSType(0x414C5452), id: 2)
            RegisterEventHotKey(UInt32(kVK_Escape), 0, id, GetApplicationEventTarget(), 0, &escKey)
        } else if let k = escKey { UnregisterEventHotKey(k); escKey = nil }
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.accessory)   // без значка в Dock — только значок в строке меню
app.run()

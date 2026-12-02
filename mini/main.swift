// Altron Mini — лёгкое окошко чата Альтрона (http://127.0.0.1:7777/mini).
// ⌥Space — показать/спрятать (Carbon hotkey: не нужен «Универсальный доступ»). Значок ◉ в строке меню.
// Сборка: mini/build.sh
import Cocoa
import WebKit
import Carbon.HIToolbox

let URL_MINI = URL(string: "http://127.0.0.1:7777/mini")!

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, NSWindowDelegate {
    var window: NSPanel!
    var web: WKWebView!
    var status: NSStatusItem!
    var hotKey: EventHotKeyRef?

    func applicationDidFinishLaunching(_ n: Notification) {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .default()
        web = WKWebView(frame: .zero, configuration: cfg)
        web.navigationDelegate = self
        web.setValue(false, forKey: "drawsBackground")

        let screen = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let rect = NSRect(x: screen.maxX - 400, y: screen.maxY - 620, width: 380, height: 600)
        window = NSPanel(contentRect: rect, styleMask: [.titled, .closable, .resizable, .fullSizeContentView, .nonactivatingPanel],
                         backing: .buffered, defer: false)
        window.titlebarAppearsTransparent = true
        window.titleVisibility = .hidden
        window.isFloatingPanel = true
        window.level = .floating
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        window.backgroundColor = NSColor(calibratedRed: 0.043, green: 0.043, blue: 0.047, alpha: 1)
        window.isReleasedWhenClosed = false
        window.hidesOnDeactivate = false
        window.becomesKeyOnlyIfNeeded = false
        window.delegate = self
        window.contentView = web
        window.setFrameAutosaveName("AltronMini")
        load()

        status = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        status.button?.title = "◉"
        status.button?.toolTip = "Альтрон (⌥Space)"
        status.button?.action = #selector(clicked)
        status.button?.target = self
        status.button?.sendAction(on: [.leftMouseUp, .rightMouseUp])
        refreshMic()
        Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { _ in self.refreshMic() }

        registerHotKey()
        show()
    }

    // ---- микрофон Альтрона: флаг mic_off (слух/приветствие подхватывают его за ~0,5 с) ----
    let MIC_OFF = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/Altron/mic_off")
    var micOn: Bool { !FileManager.default.fileExists(atPath: MIC_OFF.path) }

    func refreshMic() {
        status.button?.title = micOn ? "◉" : "○"
        status.button?.toolTip = micOn ? "Альтрон слушает. Клик — чат (⌥Space), правый клик — меню"
                                       : "Микрофон Альтрона выключен. Правый клик — включить"
    }

    @objc func toggleMic() {
        if micOn {
            try? FileManager.default.createDirectory(at: MIC_OFF.deletingLastPathComponent(), withIntermediateDirectories: true)
            FileManager.default.createFile(atPath: MIC_OFF.path, contents: Data())
        } else {
            try? FileManager.default.removeItem(at: MIC_OFF)
        }
        refreshMic()
        web.evaluateJavaScript("typeof micGet==='function'&&micGet()", completionHandler: nil)
    }

    // левый клик — показать/спрятать чат; правый (или ⌥-клик) — меню с микрофоном
    @objc func clicked() {
        let ev = NSApp.currentEvent
        if ev?.type == .rightMouseUp || ev?.modifierFlags.contains(.option) == true || ev?.modifierFlags.contains(.control) == true {
            let menu = NSMenu()
            let m = NSMenuItem(title: micOn ? "Выключить микрофон Альтрона" : "Включить микрофон Альтрона",
                               action: #selector(toggleMic), keyEquivalent: "")
            m.target = self
            menu.addItem(m)
            let c = NSMenuItem(title: "Показать чат (⌥Space)", action: #selector(toggle), keyEquivalent: "")
            c.target = self
            menu.addItem(c)
            status.popUpMenu(menu)
        } else {
            toggle()
        }
    }

    func load() { web.load(URLRequest(url: URL_MINI, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 5)) }

    // Альтрон ещё не запущен — повторить через 3 с
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) {
        w.loadHTMLString("<body style='background:#0b0b0c;color:#8b8b91;font:14px -apple-system;padding:24px'>Альтрон запускается…</body>", baseURL: nil)
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { self.load() }
    }

    @objc func toggle() { window.isVisible && NSApp.isActive ? window.orderOut(nil) : show() }

    func show() {
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        web.evaluateJavaScript("document.getElementById('q')?.focus()", completionHandler: nil)
    }

    func registerHotKey() {
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        let me = Unmanaged.passUnretained(self).toOpaque()
        InstallEventHandler(GetApplicationEventTarget(), { _, _, ctx in
            let app = Unmanaged<App>.fromOpaque(ctx!).takeUnretainedValue()
            DispatchQueue.main.async { app.toggle() }
            return noErr
        }, 1, &spec, me, nil)
        let id = EventHotKeyID(signature: OSType(0x414C5452), id: 1)   // 'ALTR'
        RegisterEventHotKey(UInt32(kVK_Space), UInt32(optionKey), id, GetApplicationEventTarget(), 0, &hotKey)
    }

    func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows f: Bool) -> Bool { show(); return true }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.accessory)   // без значка в Dock — только ◉ в строке меню
app.run()

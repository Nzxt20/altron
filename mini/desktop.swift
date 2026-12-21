// Altron Chat — полноценное настольное приложение Альтрона (значок в Dock, окно, меню, горячие клавиши).
// Показывает основной интерфейс http://127.0.0.1:7777/ . ⌥⇧Space — показать/спрятать из любой программы.
// Сборка: mini/build_desktop.sh
import Cocoa
import WebKit
import Carbon.HIToolbox
import UserNotifications

let HOME_URL = URL(string: "http://127.0.0.1:7777/")!
let ROOT = "<папка Альтрона>"
let MIC_OFF = FileManager.default.homeDirectoryForCurrentUser
    .appendingPathComponent("Library/Application Support/Altron/mic_off")

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, NSWindowDelegate, NSMenuItemValidation, UNUserNotificationCenterDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var hotKey: EventHotKeyRef?
    var hotKeyOK = true
    var loaded = false
    var unread = 0
    var askedNotify = false

    func applicationDidFinishLaunching(_ n: Notification) {
        NSApp.appearance = NSAppearance(named: .darkAqua)
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .default()
        // пилюля сверху (core/hud.py) показывает «Думаю», пока Альтрон отвечает в этом окне
        let hook = """
        (function(){ const of = window.fetch; const post = (s,t) => { try { webkit.messageHandlers.hud.postMessage({state:s,text:t}); } catch(e){} };
          window.fetch = function(u, o){ const p = of.apply(this, arguments);
            try { if (String(u && u.url || u).includes('/api/send')) { let t = ''; try { t = JSON.parse(o.body).text || ''; } catch(e){}
              post('think', t);
              p.then(r => { if (!r.ok) return post('error', ''); const rd = r.clone().body.getReader();
                const last = () => { try { const a = document.querySelectorAll('#thread>.a'); return (a[a.length-1].dataset.raw || a[a.length-1].querySelector('.body').innerText || '').slice(0, 180); } catch(e){ return ''; } };
                const bad = () => { try { const a = document.querySelectorAll('#thread>.a'); return !!a[a.length-1].querySelector('.broken'); } catch(e){ return false; } };
                (function pump(){ rd.read().then(x => x.done ? setTimeout(() => post(bad() ? 'error' : 'idle', last()), 250) : pump()).catch(() => post('error','')); })(); })
               .catch(() => post('error','')); } } catch(e){}
            return p; }; })();
        """
        cfg.userContentController.addUserScript(WKUserScript(source: hook, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        cfg.userContentController.add(self, name: "hud")
        web = WKWebView(frame: .zero, configuration: cfg)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.setValue(false, forKey: "drawsBackground")
        let z = UserDefaults.standard.double(forKey: "zoom")
        if z > 0.4 { web.pageZoom = z }

        let s = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let w = min(1240, s.width - 80), h = min(860, s.height - 60)
        window = NSWindow(contentRect: NSRect(x: s.midX - w / 2, y: s.midY - h / 2, width: w, height: h),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Altron"
        window.titlebarAppearsTransparent = true
        window.titleVisibility = .hidden
        window.backgroundColor = NSColor(calibratedRed: 0.043, green: 0.035, blue: 0.039, alpha: 1)
        window.minSize = NSSize(width: 560, height: 420)
        window.isReleasedWhenClosed = false
        window.collectionBehavior = [.fullScreenPrimary]
        window.delegate = self
        window.contentView = web
        window.setFrameAutosaveName("AltronChat")
        buildMenu()
        load()
        registerHotKey()
        if !CommandLine.arguments.contains("--hidden") { show() }   // --hidden: запуск без окна (ответ придёт уведомлением)
    }

    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        guard m.name == "hud", let d = m.body as? [String: Any], let st = d["state"] as? String else { return }
        if st == "theme" {                                  // светлая/тёмная тема страницы → цвет полосы заголовка окна
            let light = (d["text"] as? String) == "light"
            NSApp.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
            let dir = NSHomeDirectory() + "/Library/Application Support/Altron"
            try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
            try? (light ? "light" : "dark").write(toFile: dir + "/theme", atomically: true, encoding: .utf8)   // мини-окошко берёт тему отсюда
            window.backgroundColor = light ? NSColor(calibratedWhite: 0.985, alpha: 1) : NSColor(calibratedRed: 0.043, green: 0.035, blue: 0.039, alpha: 1)
            return
        }
        if st == "notify-settings" {                        // 21.12 #217: кнопка «Настройки» на плашке про уведомления
            if let u = URL(string: "x-apple.systempreferences:com.apple.Notifications-Settings.extension") { NSWorkspace.shared.open(u) }
            return
        }
        var text = String((d["text"] as? String ?? "").prefix(200))
        var state = st
        if st == "error" { state = "idle"; text = "" }      // 21.12 #229: ошибка/остановка — это не «ответ готов»
        else if st == "idle" { answered(text); text = "" }   // ответ готов: если окно спрятано — уведомление и метка на значке
        if st == "think" { askNotify() }
        let obj: [String: Any] = ["state": state, "text": text, "t": Date().timeIntervalSince1970]
        if let data = try? JSONSerialization.data(withJSONObject: obj) {
            try? FileManager.default.createDirectory(atPath: "/tmp/altron-hud", withIntermediateDirectories: true)
            try? data.write(to: URL(fileURLWithPath: "/tmp/altron-hud/state.json"), options: .atomic)
        }
    }

    // ---------- ответ пришёл, а окно спрятано: уведомление macOS + метка на значке в Dock ----------
    func askNotify() {
        if askedNotify { return }
        askedNotify = true
        let c = UNUserNotificationCenter.current()
        c.delegate = self
        c.requestAuthorization(options: [.alert, .badge]) { ok, err in
            let note = ok ? "granted" : "denied " + (err?.localizedDescription ?? "")
            c.getNotificationSettings { st in
                try? (note + " status=" + String(st.authorizationStatus.rawValue)).write(toFile: "/tmp/altron-hud/chat_notify", atomically: true, encoding: .utf8)
                if st.authorizationStatus == .denied {           // 21.12 #217: запрещены — сказать в окне, а не молча обещать
                    DispatchQueue.main.async { self.js(self.notifyHintJS) }
                }
            }
        }
    }
    let notifyHintJS = """
    (function(){ if (document.getElementById('uxNotify')) return; const c = document.createElement('div'); c.id = 'uxChip'; c.dataset.n = 1;
      c.innerHTML = '<div><b>Уведомления выключены</b><small>Ответ в спрятанное окно придёт только меткой на значке</small></div><button class="go">Настройки</button><button class="no" title="Закрыть">✕</button>';
      c.querySelector('.go').onclick = () => { try { webkit.messageHandlers.hud.postMessage({state: 'notify-settings', text: ''}); } catch (e) {} c.remove(); };
      c.querySelector('.no').onclick = () => c.remove(); const o = document.getElementById('uxChip'); if (o) o.remove(); document.body.append(c); })();
    """
    func answered(_ text: String) {
        if NSApp.isActive && window.isVisible && !window.isMiniaturized { return }
        unread += 1
        drawBadge(unread)
        try? String(unread).write(toFile: "/tmp/altron-hud/chat_unread", atomically: true, encoding: .utf8)   // для проверки и пилюли
        NSApp.requestUserAttention(.informationalRequest)
        let n = UNMutableNotificationContent()
        n.title = "Альтрон ответил"
        n.body = text.isEmpty ? "Ответ готов — откройте окно." : text.replacingOccurrences(of: "\n", with: " ")
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: "altron-answer", content: n, trigger: nil), withCompletionHandler: nil)
    }
    // метку рисуем сами поверх значка: системная (badgeLabel) не видна, пока уведомления приложению запрещены
    func drawBadge(_ n: Int) {
        let tile = NSApp.dockTile
        if n <= 0 { tile.contentView = nil; tile.badgeLabel = nil; tile.display(); return }
        let size = NSSize(width: 256, height: 256)
        let img = NSImage(size: size)
        img.lockFocus()
        NSApp.applicationIconImage.draw(in: NSRect(origin: .zero, size: size))
        let r = NSRect(x: 150, y: 150, width: 96, height: 96)
        NSColor(calibratedRed: 1.0, green: 0.23, blue: 0.19, alpha: 1).setFill()
        NSBezierPath(ovalIn: r).fill()
        NSColor.white.withAlphaComponent(0.9).setStroke()
        let ring = NSBezierPath(ovalIn: r.insetBy(dx: 3, dy: 3)); ring.lineWidth = 5; ring.stroke()
        let t = NSAttributedString(string: n > 9 ? "9+" : String(n), attributes: [
            .font: NSFont.systemFont(ofSize: 58, weight: .bold), .foregroundColor: NSColor.white])
        let ts = t.size()
        t.draw(at: NSPoint(x: r.midX - ts.width / 2, y: r.midY - ts.height / 2))
        img.unlockFocus()
        let v = NSImageView(frame: NSRect(origin: .zero, size: tile.size))
        v.image = img
        v.imageScaling = .scaleProportionallyUpOrDown
        tile.contentView = v
        tile.display()
        if CommandLine.arguments.contains("--hidden"), let tiff = img.tiffRepresentation,
           let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) {
            try? png.write(to: URL(fileURLWithPath: "/tmp/altron-hud/chat_badge.png"))   // снимок метки для проверки
        }
    }
    func clearUnread() {
        unread = 0
        drawBadge(0)
        try? FileManager.default.removeItem(atPath: "/tmp/altron-hud/chat_unread")
        UNUserNotificationCenter.current().removeDeliveredNotifications(withIdentifiers: ["altron-answer"])
    }
    func applicationDidBecomeActive(_ n: Notification) { clearUnread(); healthCheck() }
    func userNotificationCenter(_ c: UNUserNotificationCenter, didReceive r: UNNotificationResponse, withCompletionHandler done: @escaping () -> Void) {
        DispatchQueue.main.async { self.show() }
        done()
    }
    func userNotificationCenter(_ c: UNUserNotificationCenter, willPresent n: UNNotification,
                                withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) {
        done(NSApp.isActive ? [] : [.banner])
    }

    // ---------- меню ----------
    func item(_ title: String, _ sel: Selector?, _ key: String = "", _ mods: NSEvent.ModifierFlags = .command) -> NSMenuItem {
        let i = NSMenuItem(title: title, action: sel, keyEquivalent: key)
        i.keyEquivalentModifierMask = mods
        if let sel = sel, responds(to: sel) { i.target = self }
        return i
    }

    func buildMenu() {
        let main = NSMenu()
        func add(_ title: String, _ items: [NSMenuItem]) {
            let m = NSMenu(title: title)
            items.forEach { m.addItem($0) }
            let top = NSMenuItem(title: title, action: nil, keyEquivalent: "")
            top.submenu = m
            main.addItem(top)
            if title == "Окно" { NSApp.windowsMenu = m }
        }
        add("Altron", [
            item("Об Альтроне", #selector(about)),
            .separator(),
            item("Скрыть Altron", #selector(NSApplication.hide(_:)), "h"),
            item("Скрыть остальные", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            .separator(),
            item("Закрыть Altron", #selector(NSApplication.terminate(_:)), "q"),
        ])
        add("Чат", [
            item("Новый чат", #selector(newChat), "n"),
            item("Поиск по чатам", #selector(search), "k"),
            item("Курсор в поле ввода", #selector(focusInput), "l"),
            .separator(),
            item("Остановить ответ", #selector(stopAll), "."),
            item("Микрофон: включить / выключить", #selector(toggleMic), "m", [.command, .shift]),
        ])
        add("Правка", [
            item("Отменить", Selector(("undo:")), "z"),
            item("Повторить", Selector(("redo:")), "z", [.command, .shift]),
            .separator(),
            item("Вырезать", #selector(NSText.cut(_:)), "x"),
            item("Копировать", #selector(NSText.copy(_:)), "c"),
            item("Вставить", #selector(NSText.paste(_:)), "v"),
            item("Выбрать всё", #selector(NSText.selectAll(_:)), "a"),
        ])
        add("Вид", [
            item("Обновить", #selector(reload), "r"),
            .separator(),
            item("Крупнее", #selector(zoomIn), "+"),
            item("Мельче", #selector(zoomOut), "-"),
            item("Обычный размер", #selector(zoomReset), "0"),
            .separator(),
            item("Во весь экран", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
        ])
        add("Окно", [
            item("Свернуть", #selector(NSWindow.performMiniaturize(_:)), "m"),
            item("Закрыть окно", #selector(NSWindow.performClose(_:)), "w"),
            .separator(),
            item("Показать окно Альтрона", #selector(showWindow), "1"),
            item("Показать пилюлю наверху", #selector(showPill), "2"),
        ])
        NSApp.mainMenu = main
    }

    func validateMenuItem(_ m: NSMenuItem) -> Bool {
        if m.action == #selector(toggleMic) {
            m.title = FileManager.default.fileExists(atPath: MIC_OFF.path) ? "Включить микрофон" : "Выключить микрофон"
        }
        return true
    }

    func js(_ code: String) { web.evaluateJavaScript(code, completionHandler: nil) }

    @objc func about() {   // 21.12 #223: текст по текущему режиму (облако / этот Mac)
        web.evaluateJavaScript("!!(document.getElementById('modeBtn') && document.getElementById('modeBtn').classList.contains('on'))") { r, _ in
            let smart = (r as? Bool) ?? false
            let a = NSAlert()
            a.messageText = "Altron"
            a.informativeText = (smart ? "Личный ИИ хозяина. Память хранится на этом Mac, ответы сейчас идут через облачные модели (умный режим)."
                                       : "Личный ИИ хозяина. Думает и хранит память на этом Mac.")
                + (self.hotKeyOK ? "\n\n⌥⇧Space — показать или спрятать окно из любой программы." : "")
            a.runModal()
        }
    }
    @objc func newChat() { show(); js("typeof newChat==='function'&&newChat()") }
    @objc func search() { show(); js("document.getElementById('side')?.classList.remove('hide');document.getElementById('search')?.focus()") }   // 21.12 #241: сначала раскрыть панель
    @objc func focusInput() { show(); js("document.getElementById('input')?.focus()") }
    @objc func stopAll() {
        FileManager.default.createFile(atPath: ROOT + "/cache/stop.flag", contents: Data())
        js("fetch('/api/stop',{method:'POST'}).catch(()=>{})")
    }
    @objc func toggleMic() {
        if FileManager.default.fileExists(atPath: MIC_OFF.path) {
            try? FileManager.default.removeItem(at: MIC_OFF)
        } else {
            try? FileManager.default.createDirectory(at: MIC_OFF.deletingLastPathComponent(), withIntermediateDirectories: true)
            FileManager.default.createFile(atPath: MIC_OFF.path, contents: Data())
        }
        js("typeof hear==='function'&&hear().catch(()=>{})")   // 21.12 #241: в большом окне кнопку обновляет hear()
    }
    @objc func reload() { load() }
    func setZoom(_ z: Double) { web.pageZoom = z; UserDefaults.standard.set(z, forKey: "zoom") }
    @objc func zoomIn() { setZoom(min(2.0, Double(web.pageZoom) + 0.1)) }
    @objc func zoomOut() { setZoom(max(0.6, Double(web.pageZoom) - 0.1)) }
    @objc func zoomReset() { setZoom(1.0) }
    @objc func showWindow() { show() }
    @objc func showPill() {   // пилюля свёрнута или не запущена — вернуть (Altron Bar сам поднимет её, если её нет)
        try? FileManager.default.createDirectory(atPath: "/tmp/altron-hud", withIntermediateDirectories: true)
        try? String(Date().timeIntervalSince1970).write(toFile: "/tmp/altron-hud/show", atomically: true, encoding: .utf8)
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/open")
        p.arguments = ["-g", "-a", NSHomeDirectory() + "/Applications/Altron Bar.app"]
        try? p.run()
    }

    // ---------- загрузка ----------
    func load() { web.load(URLRequest(url: HOME_URL, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 6)) }

    var sentArg = false
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        guard w.url?.host == "127.0.0.1" else { return }
        loaded = true
        // запуск с параметром: open -a "Altron Chat" --args --send "вопрос" — сразу задать вопрос
        let a = CommandLine.arguments
        if !sentArg, let i = a.firstIndex(of: "--send"), i + 1 < a.count,
           let d = try? JSONSerialization.data(withJSONObject: [a[i + 1]]), let q = String(data: d, encoding: .utf8) {
            sentArg = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { self.js("typeof send==='function'&&send(\(q)[0])") }
        }
    }

    func waiting(_ w: WKWebView) {
        loaded = false
        w.loadHTMLString("""
        <body style='margin:0;height:100vh;display:flex;align-items:center;justify-content:center;background:#0b090a;color:#9a8f92;font:15px -apple-system'>
        <div style='text-align:center'><div style='font-size:22px;color:#eee;letter-spacing:.35em;margin-bottom:14px'>ALTRON</div>
        Альтрон запускается… окно откроется само.</div></body>
        """, baseURL: nil)
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { if !self.loaded { self.load() } }
    }
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { waiting(w) }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { load() }

    // чужие ссылки — в обычный браузер, окно остаётся на Альтроне
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let u = a.request.url, let host = u.host, a.targetFrame?.isMainFrame != false,
           host != "127.0.0.1", host != "localhost", u.scheme == "http" || u.scheme == "https" {
            NSWorkspace.shared.open(u)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }
    func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures f: WKWindowFeatures) -> WKWebView? {
        if let u = a.request.url {
            if u.host == "127.0.0.1" || u.host == "localhost" { w.load(a.request) } else { NSWorkspace.shared.open(u) }
        }
        return nil
    }

    // ---------- диалоги страницы ----------
    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping () -> Void) {
        let a = NSAlert(); a.messageText = m; a.runModal(); done()
    }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping (Bool) -> Void) {
        let a = NSAlert(); a.messageText = m
        a.addButton(withTitle: "Да"); a.addButton(withTitle: "Отмена")
        done(a.runModal() == .alertFirstButtonReturn)
    }
    func webView(_ w: WKWebView, runJavaScriptTextInputPanelWithPrompt p: String, defaultText d: String?, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping (String?) -> Void) {
        let a = NSAlert(); a.messageText = p
        let t = NSTextField(frame: NSRect(x: 0, y: 0, width: 300, height: 24)); t.stringValue = d ?? ""
        a.accessoryView = t
        a.addButton(withTitle: "Готово"); a.addButton(withTitle: "Отмена")
        a.window.initialFirstResponder = t
        done(a.runModal() == .alertFirstButtonReturn ? t.stringValue : nil)
    }
    func webView(_ w: WKWebView, runOpenPanelWith p: WKOpenPanelParameters, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping ([URL]?) -> Void) {
        let o = NSOpenPanel()
        o.allowsMultipleSelection = p.allowsMultipleSelection
        o.canChooseDirectories = p.allowsDirectories
        o.beginSheetModal(for: window) { r in done(r == .OK ? o.urls : nil) }
    }
    // микрофон страницы (диктовка в поле ввода) — только для своего локального интерфейса
    func webView(_ w: WKWebView, requestMediaCapturePermissionFor o: WKSecurityOrigin, initiatedByFrame f: WKFrameInfo,
                 type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(o.host == "127.0.0.1" || o.host == "localhost" ? .grant : .deny)
    }

    // ---------- окно ----------
    func show() {
        NSApp.unhide(nil)
        NSRunningApplication.current.activate(options: [.activateAllWindows, .activateIgnoringOtherApps])
        NSApp.activate(ignoringOtherApps: true)
        if window.isMiniaturized { window.deminiaturize(nil) }
        window.makeKeyAndOrderFront(nil)
        clearUnread()
        js("document.getElementById('input')?.focus()")
    }
    @objc func toggle() { !NSApp.isHidden && NSApp.isActive && window.isVisible ? NSApp.hide(nil) : show() }
    // 21.12 (хозяин: «в окне нет нейрона, только красное свечение»): страница, открытая с утра, могла зависнуть.
    // При каждом показе окна проверяем, что она жива и рисует; нет ответа за 2 с или нейрона нет — перезагрузить.
    var lastCheck = Date.distantPast
    func healthCheck() {
        guard loaded, Date().timeIntervalSince(lastCheck) > 5 else { return }
        lastCheck = Date()
        var answered = false
        web.evaluateJavaScript("(typeof draws === 'object' && !!document.getElementById('core')) ? 1 : 0") { r, _ in
            answered = true
            if (r as? Int) != 1 { self.load() }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { if !answered { self.load() } }
    }

    func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows f: Bool) -> Bool { show(); return true }
    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { false }   // закрыл окно — приложение живёт в Dock
    func applicationSupportsSecureRestorableState(_ a: NSApplication) -> Bool { true }

    func registerHotKey() {
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        let me = Unmanaged.passUnretained(self).toOpaque()
        InstallEventHandler(GetApplicationEventTarget(), { _, _, ctx in
            let app = Unmanaged<App>.fromOpaque(ctx!).takeUnretainedValue()
            DispatchQueue.main.async { app.toggle() }
            return noErr
        }, 1, &spec, me, nil)
        let id = EventHotKeyID(signature: OSType(0x414C5444), id: 1)   // 'ALTD'
        let st = RegisterEventHotKey(UInt32(kVK_Space), UInt32(optionKey | shiftKey), id, GetApplicationEventTarget(), 0, &hotKey)
        hotKeyOK = st == noErr && hotKey != nil              // 21.12 #238: сочетание занято — не обещаем его в «Об Альтроне»
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.regular)   // обычное приложение: значок в Dock, ⌘Tab
app.run()

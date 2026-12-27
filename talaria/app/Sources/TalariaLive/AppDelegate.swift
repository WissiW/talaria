import AppKit
import ApplicationServices
import AVFoundation

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var statusItem: NSStatusItem?
    private var hotKey: AnyObject?
    let session = SessionController()
    private lazy var behind = Behind(session)
    private var link: ControlServer?
    var openedAt = Date.distantPast
    lazy var press: () -> Void = { [weak self] in self?.session.toggle() }
    /// The keys, whether macOS has them, and the end; the self-test puts its own.
    var bind: (UInt32, UInt32, @escaping HotKey.Handler) -> AnyObject? = { HotKey(keyCode: $0, modifiers: $1, handler: $2) }
    var macKeeps: (UInt32, UInt32) -> Bool = { HotKey.keptByMacOS($0, $1) }
    var leave: () -> Void = { NSApp.terminate(nil) }

    /// Opened again from the Finder or Spotlight: the same as ⌃ Space. Not within its first seconds: a Mac that has it twice
    /// in its list opens it twice as it starts, and nobody has asked for the microphone.
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if Date().timeIntervalSince(openedAt) > 5 { press() }
        return false
    }

    /// What macOS has to allow by hand, asked once each time the app runs. The self-test puts its own: no question, no window.
    private var accessAsked = false
    var askAccess: () -> Void = {
        Permissions.askAll()
        // Since 27.3 macOS no longer asks for the first of them by itself.
        if #available(macOS 27.3, *) { AccessGuide.shared.help(invite: !AXIsProcessTrusted()) } else { AccessGuide.shared.help(invite: false) }
    }
    var invite: () -> Void = { if !AXIsProcessTrusted() { AccessGuide.shared.help(invite: true) } }

    /// Opened by the Mac, the Hermes page or an errand, it stays quiet until it is called: nothing on screen, nothing asked,
    /// and no brain (about 190 MB at rest, 10 for the app). Just installed, the person is there: it asks and gets ready.
    func opened(_ arguments: [String]) {
        openedAt = Date()
        guard arguments.contains("--installed") else { return }
        accessAsked = true
        askAccess()
        session.prewarm()
        ScreenReader.shared.warm()   // up to a minute the first time: not at each start of the Mac, it keeps 30 MB
    }

    private func askOnce() {
        if !accessAsked { accessAsked = true; askAccess() }
    }

    func follow(_ phase: SessionController.Phase) {
        if phase != .idle { askOnce(); ScreenReader.shared.warm() }
        // Without it nothing on screen can be done: said when a session opens, not found out later.
        if phase == .connecting { invite() }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        Settings.shared.load()
        Language.export()
        // No icon anywhere (no Dock, no menu bar): the app is only there for macOS's access and the ⌃ Space shortcut;
        // its page in Hermes does the rest. TALARIA_MENU_ICON=1 brings the old menu back, for debugging.
        if ProcessInfo.processInfo.environment["TALARIA_MENU_ICON"] == "1" {
            let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
            item.button?.image = Wing.image(active: false)
            item.button?.toolTip = "Talaria Live"
            statusItem = item
        }
        session.onPhaseChange = { [weak self] phase in
            self?.statusItem?.button?.image = Wing.image(active: phase != .idle)
            self?.rebuildMenu()
            self?.checkShortcut()
            self?.follow(phase)
        }
        Activity.shared.guided = Settings.shared.data.guided
        NotchEdge.shared.update()
        Journal.brain = { [weak session] in session?.journal($0) }
        // Made now: it is told when the capsule leaves an agent at work, or when the Mac sleeps.
        behind.work?.looks = { [weak self] in if !CGPreflightScreenCaptureAccess() { self?.askOnce() } }
        holdKeys()
        opened(CommandLine.arguments)
        let link = ControlServer { [weak self] command, request in self?.command(command, request) ?? ["ok": false] }
        link.start()
        Activity.shared.onChange = { [weak link] in link?.publish() }
        self.link = link
        DispatchQueue.global(qos: .utility).async { LoginItem.started(); DispatchQueue.main.async { self.rebuildMenu() } }
        // The list of what opens with the Mac can be changed there too, and macOS's own shortcuts.
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didDeactivateApplicationNotification, object: nil, queue: .main) { [weak self] left in
            let app = left.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
            if app?.bundleIdentifier == "com.apple.systempreferences" { LoginItem.look(); self?.rebuildMenu(); self?.checkShortcut() }
        }
    }

    /// A short press, or a hold (Behind.swift).
    private lazy var pressed: HotKey.Handler = { [weak self] down, at in self?.behind.key(down: down, at: at) }

    func holdKeys() {
        let data = Settings.shared.data
        hotKey = bind(data.hotKeyCode, data.hotKeyModifiers, pressed)
        rebuildMenu()
        checkShortcut()
    }

    /// Asked by the Talaria page in Hermes (main thread).
    func command(_ name: String, _ request: [String: Any]) -> [String: Any] {
        switch name {
        case "state": break
        case "start":
            Language.use(request["which"] as? String ?? "")  // the page's language
            rebuildMenu()
            if session.phase == .idle { session.toggle() }
        case "stop": if session.phase != .idle { session.toggle() }
        case "mic": session.toggleMic()
        case "cancel": session.refuse()
        case "guided": toggleGuided()
        case "autostart":
            guard LoginItem.installed else { return ["ok": false, "error": "not_installed"] }
            switch request["which"] as? String {
            case "on": LoginItem.turn(true)
            case "off": LoginItem.turn(false)
            case "update": LoginItem.leave(for: request["app"] as? String ?? "")  // « hermes talaria app » is about to replace this copy
            default: return ["ok": false, "error": "bad_value"]
            }
            rebuildMenu()
        case "place": session.setPlace(request["which"] as? String ?? "")
        case "permissions": Permissions.open(request["which"] as? String ?? "")
        case "say":
            let text = ((request["text"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard session.phase == .live else { return ["ok": false, "error": "not_live"] }
            guard !text.isEmpty, text.count <= 4_000 else { return ["ok": false, "error": "bad_text"] }
            session.ask(text)
        case "choose":
            if let refused = session.choose(request["which"] as? String ?? "", request["text"] as? String ?? "") { return no(refused) }
        case "hello":
            guard let which = request["which"] as? String, ["on", "off"].contains(which) else { return no("unknown_choice") }
            guard Settings.shared.keep({ $0.hello = which == "on" }) else { return no("not_kept") }
            Activity.shared.objectWillChange.send()
        case "shortcut": if let refused = takeKeys(request["which"] as? String ?? "") { return no(refused) }
        case "history": return ["ok": true, "sessions": History.list()]
        case "conversation":
            guard let found = History.read(request["which"] as? String ?? "") else { return ["ok": false, "error": "not_found"] }
            return ["ok": true, "session": found]
        case "errand":
            let text = ((request["text"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard !text.isEmpty, text.count <= 4_000 else { return ["ok": false, "error": "bad_text"] }
            return session.errand(text)
        case "errand_result": return session.errandResult(request["which"] as? String ?? "")
        case "errand_cancel":
            session.cancelErrand(request["which"] as? String ?? "")
            return ["ok": true]
        case "forget":
            let which = request["which"] as? String ?? ""
            guard session.phase == .idle else { return no("in_session") }
            History.erase(which)
            Activity.shared.erased(which)
            return ["ok": true, "sessions": History.list()]
        case "quit":
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.leave() }  // once it has answered
            return ["ok": true]
        default: return ["ok": false, "error": "unknown_command"]
        }
        return ["ok": true, "state": Activity.shared.snapshot()]
    }

    private func no(_ why: String) -> [String: Any] { ["ok": false, "error": why, "state": Activity.shared.snapshot()] }

    /// Other keys, taken before those there go: refused, nothing changes. Nil when it is done.
    private func takeKeys(_ id: String) -> String? {
        guard let keys = HotKey.offered.first(where: { $0.id == id }) else { return "unknown_choice" }
        guard !macKeeps(keys.code, keys.modifiers) else { return "taken" }
        if id == HotKey.id, hotKey != nil { return nil }
        guard let new = bind(keys.code, keys.modifiers, pressed) else { return "taken" }
        guard Settings.shared.keep({ $0.hotKeyCode = keys.code; $0.hotKeyModifiers = keys.modifiers }) else { return "not_kept" }
        hotKey = new
        rebuildMenu()
        checkShortcut()
        return nil
    }

    /// Keys that cannot answer: the page says so instead of offering it.
    private func checkShortcut() {
        let data = Settings.shared.data
        Activity.shared.shortcutTaken = hotKey == nil || macKeeps(data.hotKeyCode, data.hotKeyModifiers)
    }

    private func rebuildMenu() { statusItem?.menu = menu() }

    func menu() -> NSMenu {
        let menu = NSMenu()
        let running = session.phase != .idle
        let shortcut = hotKey == nil ? L(" (raccourci indisponible)") : HotKey.words.map { " (\($0))" } ?? ""
        menu.addItem(withTitle: (running ? L("Arrêter Talaria") : L("Démarrer Talaria")) + shortcut,
                     action: #selector(toggleSession), keyEquivalent: "").target = self
        let guided = NSMenuItem(title: L("Mode guidé (curseur lent)"), action: #selector(toggleGuided), keyEquivalent: "")
        guided.target = self
        guided.state = Settings.shared.data.guided ? .on : .off
        menu.addItem(guided)
        if let now = Activity.shared.opensWithMac {
            let opens = NSMenuItem(title: L("Ouvrir avec le Mac"), action: #selector(toggleOpening), keyEquivalent: "")
            opens.target = self
            opens.state = now == .on ? .on : .off
            menu.addItem(opens)
        }
        menu.addItem(.separator())
        menu.addItem(withTitle: L("Autorisations…"), action: #selector(showPermissions), keyEquivalent: "").target = self
        menu.addItem(withTitle: L("Ouvrir les réglages"), action: #selector(openSettings), keyEquivalent: "").target = self
        menu.addItem(.separator())
        menu.addItem(withTitle: L("Quitter Talaria Live"), action: #selector(quit), keyEquivalent: "q").target = self
        return menu
    }

    @objc private func toggleSession() { session.toggle() }

    @objc private func toggleGuided() {
        Settings.shared.setGuided(!Settings.shared.data.guided)
        Activity.shared.guided = Settings.shared.data.guided
        rebuildMenu()
    }

    @objc private func toggleOpening() {
        LoginItem.turn(Activity.shared.opensWithMac != .on)
        rebuildMenu()
    }

    @objc private func showPermissions() { Permissions.askAll(showSettings: true) }

    @objc private func openSettings() {
        Settings.shared.save()
        NSWorkspace.shared.open(Settings.shared.file)
    }

    @objc private func quit() {
        NSApp.terminate(nil)
    }

    /// Quitting ends the session first, and waits for a session on Nous credits to be closed (billed until then).
    func applicationWillTerminate(_ notification: Notification) {
        link?.stop()
        behind.work?.end()
        session.stop(reason: L("Arrêté."), waitForRelease: true)
        Activity.shared.ended()   // otherwise told a moment later: the app is gone by then
        Journal.quit()
    }
}

/// Screen Recording (to see), Accessibility (to click, type and watch Esc) and the microphone (to hear).
enum Permissions {
    static func state() -> [String: Bool] {
        ["screen": CGPreflightScreenCaptureAccess(), "accessibility": AXIsProcessTrusted(),
         "microphone": AVCaptureDevice.authorizationStatus(for: .audio) == .authorized]
    }

    /// The page of System Settings where that permission is.
    static func open(_ which: String) {
        askAll()
        switch which {
        case "accessibility" where !AXIsProcessTrusted(): AccessGuide.shared.openSettings(.act)
        case "screen" where !CGPreflightScreenCaptureAccess(): AccessGuide.shared.openSettings(.see)
        default: page(which)
        }
    }

    static func page(_ which: String) {
        let pages = ["screen": "Privacy_ScreenCapture", "accessibility": "Privacy_Accessibility", "microphone": "Privacy_Microphone"]
        guard let page = pages[which], let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?\(page)") else { return }
        NSWorkspace.shared.open(url)
    }

    static func askAll(showSettings: Bool = false) {
        if !CGPreflightScreenCaptureAccess() { _ = CGRequestScreenCaptureAccess() }
        let prompt = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
        let trusted = AXIsProcessTrustedWithOptions([prompt: true] as CFDictionary)
        AVCaptureDevice.requestAccess(for: .audio) { _ in }
        if showSettings && !trusted { AccessGuide.shared.openSettings(.act) }
    }
}

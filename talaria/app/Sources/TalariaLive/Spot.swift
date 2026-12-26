import AppKit
import ScreenCaptureKit

/// The window that was in front when the key was held down: the one they speak of.
protocol Spot: AnyObject {
    /// Its picture and its name, for a request that is about it. Not on the main thread.
    func seen() -> [String: Any]
    /// Brought back in front. False: it is gone. `page`: what was asked acts on the page itself, so a browser must still show the
    /// one they had. Told on the main thread.
    func comeBack(page: Bool, _ done: @escaping (Bool) -> Void)
    /// What can be done in it behind, once it was seen; nil when nothing can.
    var board: Board? { get }
    /// Does these steps there, once: whatever comes of it, there is no second time. `agreed`: they said yes to them. Not on the main thread.
    func act(_ steps: [Step], agreed: Bool, stopped: @escaping () -> Bool) -> Hand.Outcome
    /// What can be shown in it now (Marks.listed), or why nothing can: "controls" or "why". Reads, and nothing else. Not on the main thread.
    func there() -> [String: Any]
    /// Where these numbers of that list are, read again; and whether they still are, to be asked again and again.
    func places(_ ids: [Int]) -> (places: [Marks.Place], still: () -> Bool, why: String?)
    /// Nothing more will be done in it.
    func letGo()
}

/// Its picture is taken at once, covered (ScreenStreamer) and stays on the Mac: it leaves only if the request is found to be about it.
final class MacSpot: Spot {
    private let queue = DispatchQueue(label: "talaria.spot", qos: .userInitiated)
    private var app: NSRunningApplication?
    private var window: AXUIElement?
    private var title = ""
    private var page = Veil.Page()   // the one they had
    private var then: Veil.Page?     // another one, that came just after the picture: it is judged too
    private var shot: (picture: Data, window: Veil.Window, page: Veil.Page)?
    private var covered = false      // something in it is under a grey box

    // What can be done in it behind, read after the picture: what waits for the picture does not wait for this.
    private var paper: Paper?
    private let kept = Locked<Board?>(nil)
    private var asked: Date?   // its browser listed no page: it was asked for all it can say, and has until then

    /// Why there is no picture: what it would show is protected, macOS does not let Talaria see, or it was not had in time.
    enum Why: String { case protected, access, missed }
    private var why = Why.missed

    init() { queue.async { self.take() } }
    /// Self-test: an invented window (ElementMap.testRoot), and whether it is in front.
    init(_ window: AXUIElement, of app: NSRunningApplication, front: @escaping () -> Bool) { (self.app, self.window, testFront) = (app, window, front) }
    private var testFront: (() -> Bool)?
    /// Self-test: a picture taken a moment ago, or none.
    init(shot: (picture: Data, window: Veil.Window, page: Veil.Page)?, then: Veil.Page? = nil) { self.shot = shot; self.then = then }
    init(photo: CGImage, _ window: Veil.Window, _ page: Veil.Page, _ reader: ScreenReader) { queue.sync { self.cover(photo, window, page, reader) } }

    private func take() {
        app = Inspector.frontApp()
        guard let app else { return }
        window = Inspector.frontWindow(of: app)
        title = Inspector.frontWindowTitle()
        guard AXIsProcessTrusted(), CGPreflightScreenCaptureAccess() else { why = .access; return }
        guard !Veil.protects(app) else { why = .protected; return }
        guard let frame = Inspector.frontWindowFrame(), let there = Self.inFront(app.processIdentifier, frame) else { return }
        page = read(there, 0.5)
        guard Self.guarded(title, page, browser: there.browser, asking: { SafetyGuard().frontIsProtected() }) == nil else { why = .protected; return }
        if let hidden = Self.hidden(there, page) { why = hidden; return }
        guard let photo = Self.capture(there.id) else { return }
        // Another page may have come while it was taken. They are still speaking: a slow browser has the time to answer.
        let after = Self.again(there), now = read(after ?? there, 1.5)
        if let refused = Self.refused(there, page, after: after, now) { why = refused; return }
        if page.address == nil { page = now } else if now.address != nil, now.address != page.address { then = now }
        cover(photo, there, page)
        guard shot != nil else { return }
        let pid = app.processIdentifier, late = there.browser && page.address == nil
        if late, !Settings.shared.data.webAccessibility { return }
        // It may say all it can for the request before: this one needs it too.
        guard late || there.browser && WindowPaper.isAsked(pid) else { return keep(asks: false) }
        WindowPaper.full(true, pid)
        guard late else { return keep(asks: true) }
        asked = Date().addingTimeInterval(4)   // two seconds, as was measured
        wake()
    }

    /// Read and covered while they are still speaking, like any picture of the screen. One that could not be read is not kept.
    private func cover(_ photo: CGImage, _ window: Veil.Window, _ page: Veil.Page, _ reader: ScreenReader = .shared) {
        let size = window.frame.size, (app, theirs) = (app, self.window)
        defer { reader.forget() }
        guard let small = ScreenReader.scaled(photo, to: ScreenStreamer.frameSize(display: size, maxWidth: 0)), let left = ScreenStreamer.covered(photo, small, of: window.frame, by: reader, fields: { ElementMap.shown(in: theirs, of: app) }) else { return }
        (shot, covered) = ((left.jpeg, window, page), left.covered)
    }

    /// Looks again for a page that was asked for, until it is there or its time is up.
    private func wake() {
        guard let asked, let window, let shot else { return }
        let now = Veil.read(window, until: Date().addingTimeInterval(0.5))
        guard now.address != nil, !now.late else {
            if Date() < asked { return queue.asyncAfter(deadline: .now() + 0.1) { self.wake() } }
            return letItBe()
        }
        // It is judged as if it had been read before the picture, and it has to be the page in it.
        guard Self.mayLeave(shot.window, now) else {
            (self.shot, why) = (nil, .protected)
            return letItBe()
        }
        guard Self.again(shot.window)?.title == shot.window.title else { return letItBe() }
        page = now
        self.shot?.page = now
        self.asked = nil
        keep(asks: true)
    }

    private func letItBe() {
        if asked != nil, let app { WindowPaper.full(false, app.processIdentifier) }
        asked = nil
    }

    private func keep(asks: Bool) {
        guard let app, let window, let shot else { return }
        let began = Date(), browser = shot.window.browser
        let paper = browser ? PagePaper(app: app, window: window, page: shot.page, asks: asks) : WindowPaper(app: app, window: window)
        guard let paper, !paper.isPage else {
            if asks { WindowPaper.full(false, app.processIdentifier) }
            return
        }
        // Not for longer than a request takes: put back, its browser forgets these controls.
        if asks { queue.asyncAfter(deadline: .now() + 120) { [weak self] in paper.full(false); self?.forget() } }
        let board = Board(paper, front: ElementMap.front(window, of: app, title: paper.name), web: browser)
        self.paper = paper
        kept.withLock { $0 = board }
        Trace.log("DERRIÈRE \(paper.site) : \(board.places.count) contrôles, \(board.offered.count) proposés, \(Int(Date().timeIntervalSince(began) * 1000)) ms")
    }

    private func forget() {
        paper = nil
        kept.withLock { $0 = nil }
    }

    var board: Board? { kept.withLock { $0 } }

    func act(_ steps: [Step], agreed: Bool, stopped: @escaping () -> Bool) -> Hand.Outcome {
        queue.sync {
            guard let paper, let board, let app, let window else { return .not(.away, done: 0) }
            defer { paper.full(false); forget() }
            return Hand.act(steps, agreed: agreed ? steps : [], on: paper, touched: Hand.touched(since:), stopped: stopped,
                            still: { board.still($0, ElementMap.front(window, of: app, title: paper.name)) })
        }
    }

    // MARK: Shown, and nothing more

    private var list: [ScreenControl] = []   // what the numbers mean

    func there() -> [String: Any] {
        queue.sync {
            let now = look()
            list = now.controls
            return now.why.map { ["why": $0] } ?? ["controls": Marks.listed(list)]
        }
    }

    func places(_ ids: [Int]) -> (places: [Marks.Place], still: () -> Bool, why: String?) {
        queue.sync {
            let now = look()
            guard now.why == nil, let app, let window else { return ([], { false }, now.why ?? "away") }
            let places = Marks.found(ids, in: list, now: now.controls), awake = Awake(app.processIdentifier)
            let still = Marks.watch(places, in: window, of: app, back: testFront)
            return (places, { withExtendedLifetime(awake) { still() } }, nil)
        }
    }

    /// A browser asked for all it can say goes on saying it while something in it is shown: else what is under a frame would change.
    private final class Awake {
        private let pid: pid_t
        init?(_ pid: pid_t) {
            guard WindowPaper.isAsked(pid) else { return nil }
            self.pid = pid
            WindowPaper.full(true, pid)
        }
        deinit { DispatchQueue.global(qos: .utility).async { [pid] in WindowPaper.full(false, pid) } }
    }

    /// The controls of their window as it is now. Every rule is asked again each time; it is never brought back in front.
    private func look() -> (controls: [ScreenControl], why: String?) {
        guard AXIsProcessTrusted() else { return ([], "access") }
        guard let app, !app.isTerminated, let window, testFront?() ?? Self.isFront(window, of: app) else { return ([], "away") }
        guard !Veil.protects(app) else { return ([], "protected") }
        let now = Snapper.attributes(of: window)
        guard let frame = now.frame, let there = Self.inFront(app.processIdentifier, frame) else { return ([], "away") }
        let page = read(there, 1)
        guard Self.guarded(now.name, page, browser: there.browser, asking: { SafetyGuard().frontIsProtected() }) == nil, Self.hidden(there, page) != .protected else { return ([], "protected") }
        let found = ElementMap.front(window, of: app, title: now.name, budget: 1.5, menus: true, asks: true).controls
        // A browser lists its page a moment after it is asked for it the first time.
        if there.browser, page.address == nil, Settings.shared.data.webAccessibility, Self.woken.withLock({ $0.insert(app.processIdentifier).inserted }) {
            usleep(1_000_000)
            return look()
        }
        return (found, nil)
    }
    private static let woken = Locked(Set<pid_t>())

    /// Their window has the keyboard, in the app in front.
    static func isFront(_ window: AXUIElement, of app: NSRunningApplication) -> Bool {
        Inspector.frontApp()?.processIdentifier == app.processIdentifier && isBack(window, nil, "", now: Inspector.frontWindow(of: app), .init(), "")
    }

    func letGo() {
        queue.async {
            self.letItBe()
            self.paper?.full(false)
            self.forget()
        }
    }

    /// What protects the page in front. The rest of the rules, which may ask the browser itself, only when accessibility
    /// could not tell: that can take a second.
    static func guarded(_ title: String, _ page: Veil.Page, browser: Bool, asking front: () -> String?) -> String? {
        guard browser, !page.late, SafetyGuard.fromWeb(page.address) else { return front() }
        return Veil.rules.guards(title: title, url: page.address, browser: true)
    }

    /// The same window once its picture is taken, wherever they have gone on to; nil when it has left the screen.
    static func again(_ there: Veil.Window) -> Veil.Window? { Veil.windows().first { $0.id == there.id } }

    /// Why the picture may not be kept, if so. `page`: read before it was taken; `after` and `now`: the window just after it, then
    /// its page.
    static func refused(_ there: Veil.Window, _ page: Veil.Page, after: Veil.Window?, _ now: Veil.Page) -> Why? {
        guard mayLeave(after ?? there, page), mayLeave(after ?? there, now) else { return .protected }
        guard there.browser else { return nil }
        // Out of sight, its title says nothing any more: the same address twice.
        guard let after else { return page.address != nil && page.address == now.address ? nil : .missed }
        // The title had not changed just after the picture: a page that came later is not the one in it.
        return same(page, there.title, now, after.title) || page.address != nil && after.title == there.title ? nil : .missed
    }

    /// By their addresses; by the window's title when the browser gave only one of them in time.
    static func same(_ page: Veil.Page, _ title: String, _ now: Veil.Page, _ titleNow: String) -> Bool {
        if let was = page.address, let address = now.address { return was == address }
        return title == titleNow
    }

    private func read(_ there: Veil.Window, _ seconds: Double) -> Veil.Page {
        there.browser ? window.map { Veil.read($0, until: Date().addingTimeInterval(seconds)) } ?? .init() : .init()
    }

    /// The first there, front to back.
    static func inFront(_ pid: pid_t, _ frame: CGRect) -> Veil.Window? {
        Veil.windows().first { $0.pid == pid && $0.layer == 0 && abs($0.frame.minX - frame.minX) < 3 && abs($0.frame.minY - frame.minY) < 3 && abs($0.frame.width - frame.width) < 3 }
    }

    /// Why this window may not be looked at now, if so: something in it is protected, one of two pages side by side is enough, or
    /// its page did not answer. `page`: what was just read of it, with more time.
    static func hidden(_ window: Veil.Window, _ page: Veil.Page = .init()) -> Why? {
        let cover = Veil.now(fresh: true)
        guard cover.windows.contains(window.id) || cover.apps.contains(window.pid) else { return nil }
        guard cover.late.contains(window.id) else { return .protected }
        return page.address == nil || page.late ? .missed : nil
    }

    /// Judged once more by the lists there are now: at the first hold, the apps and sites they protect come after the picture.
    static func mayLeave(_ window: Veil.Window, _ page: Veil.Page) -> Bool { Veil.cover([window]) { _ in page }.why.isEmpty }

    /// At the screen's own pixels: it is read before it is made smaller.
    private static func capture(_ id: CGWindowID) -> CGImage? {
        let done = DispatchSemaphore(value: 0)
        var image: CGImage?
        SCShareableContent.getExcludingDesktopWindows(true, onScreenWindowsOnly: true) { content, _ in
            guard let window = content?.windows.first(where: { $0.windowID == id }) else { done.signal(); return }
            let only = SCContentFilter(desktopIndependentWindow: window), how = SCStreamConfiguration(), scale = max(1, CGFloat(only.pointPixelScale))
            how.width = Int(window.frame.width * scale)
            how.height = Int(window.frame.height * scale)
            how.showsCursor = false
            SCScreenshotManager.captureImage(contentFilter: only, configuration: how) { found, _ in
                image = found
                done.signal()
            }
        }
        _ = done.wait(timeout: .now() + 3)
        return image
    }

    func seen() -> [String: Any] {
        queue.sync {
            while asked != nil { usleep(50_000); wake() }
            func without(_ why: Why) -> [String: Any] {
                Trace.log("DERRIÈRE fenêtre sans image : \(why.rawValue)")
                return ["hidden": true, "why": why.rawValue]
            }
            guard let shot else { return without(why) }
            // What is in the picture is judged, not what the window shows now: they may have gone on to something else.
            guard Self.mayLeave(shot.window, shot.page), then.map({ Self.mayLeave(shot.window, $0) }) ?? true else { return without(.protected) }
            // Its page was never read. Off the screen (another Space), nothing can say any more what it is.
            if shot.window.browser, shot.page.address == nil, let hidden = Self.again(shot.window) == nil ? .missed : Self.hidden(shot.window) { return without(hidden) }
            func isLetter(_ page: Veil.Page, _ title: String) -> Bool { SafetyGuard.isLetter(app: shot.window.names, browser: shot.window.browser, address: page.address, title: title) }
            let letter = isLetter(shot.page, shot.window.title) || then.map { isLetter($0, $0.name) } ?? false
            return ["image": shot.picture.base64EncodedString(), "app": app?.localizedName ?? "", "title": title, "personal": letter, "controls": board?.listed ?? []].merging(covered ? ["covered": true] : [:]) { $1 }
        }
    }

    func comeBack(page: Bool, _ done: @escaping (Bool) -> Void) {
        queue.async {
            self.letItBe()
            let there = self.raise(page)
            DispatchQueue.main.async { done(there) }
        }
    }

    /// The window in front is the one they spoke of, not only one of the same app. `page`: the one they had, when it must be there too.
    static func isBack(_ window: AXUIElement, _ page: Veil.Page?, _ title: String, now: AXUIElement?, _ pageNow: @autoclosure () -> Veil.Page, _ titleNow: @autoclosure () -> String) -> Bool {
        guard let now, CFEqual(now, window) else { return false }
        return page.map { same($0, title, pageNow(), titleNow()) } ?? true
    }

    private func raise(_ samePage: Bool) -> Bool {
        guard let app, !app.isTerminated else { return false }
        if let window {
            var role: CFTypeRef?
            guard AXUIElementCopyAttributeValue(window, kAXRoleAttribute as CFString, &role) == .success else { return false }  // closed
            AXUIElementSetAttributeValue(window, kAXMinimizedAttribute as CFString, kCFBooleanFalse)
            AXUIElementSetAttributeValue(window, kAXMainAttribute as CFString, kCFBooleanTrue)  // raised alone, another one may keep the keyboard
            AXUIElementPerformAction(window, kAXRaiseAction as CFString)
        }
        AXUIElementSetAttributeValue(AXUIElementCreateApplication(app.processIdentifier), kAXFrontmostAttribute as CFString, kCFBooleanTrue)
        let had = samePage && Veil.browses(app) ? page : nil, limit = Date().addingTimeInterval(1.5)
        while Date() < limit {
            if Inspector.frontApp()?.processIdentifier == app.processIdentifier,
               window.map({ Self.isBack($0, had, title, now: Inspector.frontWindow(of: app), Veil.read($0, until: Date().addingTimeInterval(0.5)), Inspector.frontWindowTitle()) }) ?? true { return true }
            usleep(50_000)
        }
        return false
    }
}

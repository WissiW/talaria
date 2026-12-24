import AppKit
import ApplicationServices

/// The windows no picture and no list of controls may hold: all those of a protected app, and those of a browser that shows a
/// protected page, in front or beside. What is protected is for SafetyGuard to say.
enum Veil {
    /// A window on the screen, as macOS lists it.
    struct Window {
        var id: CGWindowID, pid: pid_t
        var names: [String]    // its app's, and its bundle ID
        var title = "", frame = CGRect.zero, layer = 0, browser = false
    }

    /// What accessibility says of a browser's window.
    struct Page {
        var address: String?   // of the page it shows: the protected one if there are several
        var name = ""          // that page's title
        var typed = ""         // what the address bar says, for a page that cannot be read
        var ordinary = true    // a window like another; false: a sheet, a menu, a list that came up over one
        var late = false       // the browser did not answer in time, or it is not known which window this is

        /// One more page in the same window: two side by side, or the browser's own panel beside one. The protected one counts,
        /// else the first that comes from the web.
        mutating func meet(_ node: AXUIElement, named name: String, until limit: Date) {
            patience(node, limit)
            let other = Page(address: text(node, kAXURLAttribute), name: name)
            if other.weight > weight { (address, self.name) = (other.address, name) }
        }
        private var weight: Int {
            Veil.reason(title: "", browser: true, page: Page(address: address, name: name)) != nil ? 3 : SafetyGuard.fromWeb(address) ? 2 : address != nil ? 1 : 0
        }
    }

    /// What a picture is taken without.
    struct Cover {
        var apps: Set<pid_t> = [], windows: Set<CGWindowID> = []
        var why: [CGWindowID: String] = [:]   // each window concerned: the app or the site
        var late: Set<CGWindowID> = []        // those whose page did not answer in time: nothing says that it is protected
    }

    static let rules = SafetyGuard()

    /// What this window shows that is protected.
    static func reason(title: String, browser: Bool, page: Page) -> String? {
        if let named = rules.guards(title: title, url: page.address, browser: browser) { return named }
        guard browser else { return nil }   // elsewhere a field is no address bar
        guard let address = page.address else { return rules.blockedDomain(in: page.typed) ?? rules.protectedTitle(page.name) }
        return address.contains("-extension://") && rules.protects([page.name], running: true) ? page.name : nil   // a password manager's, in the browser
    }

    /// Of these windows, front to back, those to leave out. The app's whole when it is protected: its sheets and what it opens later too.
    static func cover(_ list: [Window], page: (Window) -> Page) -> Cover {
        var cover = Cover(), over: [Int] = [], free: Set<pid_t> = [], plain: Set<CGWindowID> = []
        let front = list.first { $0.layer == 0 }?.id
        for (place, window) in list.enumerated() {
            if cover.apps.contains(window.pid) || !free.contains(window.pid) && rules.protects(window.names, running: true) {
                cover.apps.insert(window.pid)
                cover.why[window.id] = window.names.first ?? ""
                continue
            }
            free.insert(window.pid)
            if window.title.isEmpty, !window.browser { continue }
            let page = window.browser ? page(window) : Page()
            if page.ordinary { plain.insert(window.id) }
            // The page in front is checked on its own (frontIsProtected); beside, one that could not be read is left out.
            let known = reason(title: window.title, browser: window.browser, page: page)
            if let why = known ?? (page.late && window.id != front ? window.names.first : nil) {
                cover.windows.insert(window.id)
                cover.why[window.id] = why
                if known == nil { cover.late.insert(window.id) }
            } else if !page.ordinary {
                over.append(place)
            }
        }
        for place in over {   // it goes with the window it came up over, the first one behind it
            let window = list[place]
            let under = list[(place + 1)...].first { $0.pid == window.pid && (plain.contains($0.id) || cover.windows.contains($0.id)) && $0.frame.intersects(window.frame) }
            guard let under, let why = cover.why[under.id] else { continue }
            cover.windows.insert(window.id)
            cover.why[window.id] = why
            if cover.late.contains(under.id) { cover.late.insert(window.id) }
        }
        return cover
    }

    /// Self-test: what is to be left out now.
    static var testNow: (() -> Cover)?
    /// Self-test: invented windows, front to back, whose pages are read in Snapper.testTree; and whether an app is a browser.
    static var testWindows: [Window]?
    static var testBrowses: Bool?

    /// What a picture taken now must not show. `fresh`: every page read again, not as it was a moment ago under the same title.
    static func now(fresh: Bool) -> Cover {
        if let testNow { return testNow() }
        return cover(windows(), fresh: fresh)
    }

    private static func cover(_ list: [Window], fresh: Bool) -> Cover {
        let limit = Date().addingTimeInterval(0.25)
        var listed: [pid_t: [Listed]?] = [:]
        return cover(list) { page(of: $0, fresh: fresh, listed: &listed, until: limit) }
    }

    /// The app or the site that protects what is under this point: nothing is read nor done there.
    static func owner(at point: CGPoint) -> String? {
        if testNow != nil { return nil }
        let list = windows(), there = Set(list.filter { $0.frame.contains(point) }.map(\.pid)), theirs = list.filter { there.contains($0.pid) }
        return owner(at: point, of: theirs, cover(theirs, fresh: false))
    }

    static func owner(at point: CGPoint, of list: [Window], _ cover: Cover) -> String? {
        for window in list where window.frame.contains(point) {
            if let why = cover.why[window.id] { return why }
            if !seeThrough(window, at: point) { return nil }
        }
        return nil
    }

    /// The Dock, the menu bar and notch apps keep see-through windows over the whole screen; so do a recorder, a pen, the pointer.
    static func seeThrough(_ window: Window, at point: CGPoint) -> Bool {
        if (20...30).contains(window.layer) || window.layer > 101 || window.names.first == "Window Server" { return true }   // 101: an open menu
        var screen = CGMainDisplayID(), count: UInt32 = 0
        CGGetDisplaysWithPoint(point, 1, &screen, &count)
        return window.layer > 0 && window.frame.contains(CGDisplayBounds(screen))
    }

    static func protects(_ app: NSRunningApplication) -> Bool { rules.protects([app.localizedName ?? "", app.bundleIdentifier ?? ""], running: true) }

    // MARK: What macOS says

    private static let lock = NSLock()
    private static var apps: [pid_t: (owner: String, names: [String], browser: Bool)] = [:]
    private static var pages: [CGWindowID: (title: String, at: Date, page: Page)] = [:]

    /// Those on the screen, front to back; Talaria's own are never in a picture.
    static func windows() -> [Window] {
        if let testWindows { return testWindows }
        if !SessionController.heedsMac { return [] }   // a trial never depends on what this Mac shows
        let own = ProcessInfo.processInfo.processIdentifier
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        return list.compactMap { info in
            guard let pid = (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value, pid != own,
                  let id = (info[kCGWindowNumber as String] as? NSNumber)?.uint32Value,
                  ((info[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1) > 0.01,
                  let bounds = info[kCGWindowBounds as String] as? NSDictionary, let frame = CGRect(dictionaryRepresentation: bounds) else { return nil }
            let app = self.app(pid, owner: (info[kCGWindowOwnerName as String] as? String) ?? "")
            return Window(id: id, pid: pid, names: app.names, title: (info[kCGWindowName as String] as? String) ?? "", frame: frame,
                          layer: (info[kCGWindowLayer as String] as? NSNumber)?.intValue ?? 0, browser: app.browser)
        }
    }

    private static func app(_ pid: pid_t, owner: String) -> (names: [String], browser: Bool) {
        lock.lock(); let known = apps[pid]; lock.unlock()
        if let known, known.owner == owner { return (known.names, known.browser) }
        guard let app = NSRunningApplication(processIdentifier: pid) else { return ([owner], false) }
        let names = [app.localizedName, app.bundleIdentifier, owner].compactMap { $0 }.filter { !$0.isEmpty }, browser = Inspector.browses(app.bundleURL)
        lock.lock(); apps[pid] = (owner, names, browser); lock.unlock()
        return (names, browser)
    }

    static func browses(_ app: NSRunningApplication) -> Bool {
        if let testBrowses { return testBrowses }
        lock.lock(); let known = apps[app.processIdentifier]; lock.unlock()
        if let known, let id = app.bundleIdentifier, known.names.contains(id) { return known.browser }
        return Inspector.browses(app.bundleURL)
    }

    private typealias Listed = (node: AXUIElement, values: Snapper.Values)

    /// The page of a browser's window: the one that accessibility gives the same place and name.
    private static func page(of window: Window, fresh: Bool, listed: inout [pid_t: [Listed]?], until limit: Date) -> Page {
        guard AXIsProcessTrusted() || Snapper.testTree != nil else { return Page(ordinary: !window.title.isEmpty) }
        lock.lock(); let kept = pages[window.id]; lock.unlock()
        if !fresh, let kept, kept.title == window.title, Date().timeIntervalSince(kept.at) < 2 { return kept.page }
        let app = AXUIElementCreateApplication(window.pid)
        if let tree = Snapper.testTree { listed[window.pid] = .some(tree.filter { $0.value.role == "AXWindow" }.map { ($0.key, $0.value) }) }
        if listed[window.pid] == nil {
            patience(app, limit)
            var value: CFTypeRef?
            let told = AXUIElementCopyAttributeValue(app, kAXWindowsAttribute as CFString, &value)
            listed[window.pid] = .some(told == .cannotComplete ? nil : (value as? [AXUIElement] ?? []).map { patience($0, limit); return ($0, Snapper.attributes(of: $0)) })
        }
        var page = Page(ordinary: false)
        if let all = listed[window.pid] ?? nil {
            let there = all.filter { close($0.values.frame, window.frame) }
            // While it is dragged, or small in Stage Manager, the two do not give it the same place: its name finds it.
            let named = (there.isEmpty ? all : there).filter { !window.title.isEmpty && ($0.values.name.hasPrefix(window.title) || !$0.values.name.isEmpty && window.title.hasPrefix($0.values.name)) }
            let found = named.isEmpty ? there : named, read = found.map { self.read($0.node, until: limit) }
            if let one = read.first(where: { $0.late || reason(title: window.title, browser: true, page: $0) != nil }) ?? read.first { page = one }
            if found.isEmpty {
                page = popUp(app, at: CGPoint(x: window.frame.midX, y: window.frame.midY), until: limit) ?? page
                // What is in its middle may be another window's.
                if !window.title.isEmpty, page.address?.contains("-extension://") != true { page.late = true }
            }
        } else {
            page.late = true
        }
        lock.lock()
        if pages.count > 200 { pages = [:] }   // windows long gone
        pages[window.id] = (window.title, Date(), page)
        lock.unlock()
        return page
    }

    private static func close(_ a: CGRect?, _ b: CGRect) -> Bool {
        guard let a else { return false }
        return abs(a.minX - b.minX) <= 2 && abs(a.minY - b.minY) <= 2 && abs(a.width - b.width) <= 2 && abs(a.height - b.height) <= 2
    }

    /// One message to a browser never holds more than what is left of the time.
    private static func patience(_ node: AXUIElement, _ limit: Date) { AXUIElementSetMessagingTimeout(node, Float(max(0.02, min(0.3, limit.timeIntervalSinceNow)))) }

    private static func text(_ node: AXUIElement, _ attribute: String) -> String? {
        if let tree = Snapper.testTree { return tree[node]?.value }
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(node, attribute as CFString, &value) == .success else { return nil }
        return (value as? URL)?.absoluteString ?? value as? String
    }

    /// What a field of a browser holds: the first one is its address bar.
    static func typed(in values: Snapper.Values) -> String {
        guard ["AXTextField", "AXComboBox", "AXSearchField"].contains(values.role) else { return "" }
        return values.value.isEmpty ? values.name : values.value
    }

    /// Breadth first; the frames inside a page are not looked at: a shop may hold PayPal's button.
    static func read(_ window: AXUIElement, until limit: Date) -> Page {
        var page = Page(), level = [window]
        page.ordinary = text(window, kAXSubroleAttribute) == kAXStandardWindowSubrole
        for _ in 0..<18 {
            var next: [AXUIElement] = []
            for node in level {
                guard Date() < limit else { page.late = true; return page }
                patience(node, limit)
                let values = Snapper.attributes(of: node)
                if values.role == "AXWebArea" { page.meet(node, named: values.name, until: limit); continue }
                if page.typed.isEmpty { page.typed = typed(in: values) }
                next += values.children
            }
            level = next
        }
        page.late = Date() >= limit   // the last answer may be one that never came
        return page
    }

    /// The page in a window that its browser does not list (an extension's): from what is in its middle, up.
    private static func popUp(_ app: AXUIElement, at point: CGPoint, until limit: Date) -> Page? {
        var hit: AXUIElement?, page: Page?
        guard AXUIElementCopyElementAtPosition(app, Float(point.x), Float(point.y), &hit) == .success, var node = hit else { return nil }
        for _ in 0..<40 where Date() < limit {
            patience(node, limit)
            if text(node, kAXRoleAttribute) == "AXWebArea" {
                page = Page(address: text(node, kAXURLAttribute), name: Snapper.attributes(of: node).name, ordinary: false)
            }
            var parent: CFTypeRef?
            guard AXUIElementCopyAttributeValue(node, kAXParentAttribute as CFString, &parent) == .success, let parent,
                  CFGetTypeID(parent) == AXUIElementGetTypeID() else { break }
            node = unsafeBitCast(parent, to: AXUIElement.self)
        }
        return page
    }
}

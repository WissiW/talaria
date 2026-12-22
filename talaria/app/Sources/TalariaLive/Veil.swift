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
        var address: String?   // of the page it shows
        var name = ""          // that page's title
        var typed = ""         // what the address bar says, for a page that cannot be read
        var ordinary = true    // a window like another; false: a sheet, a menu, a list that came up over one
        var late = false       // the browser did not answer in time
    }

    /// What a picture is taken without.
    struct Cover {
        var apps: Set<pid_t> = [], windows: Set<CGWindowID> = []
        var why: [CGWindowID: String] = [:]   // each window concerned: the app or the site
    }

    static let rules = SafetyGuard()

    /// What this window shows that is protected.
    static func reason(title: String, browser: Bool, page: Page) -> String? {
        if let named = rules.guards(title: title, url: page.address, browser: browser) { return named }
        guard let address = page.address else { return rules.blockedDomain(in: page.typed) }
        return address.contains("-extension://") && rules.protects([page.name]) ? page.name : nil   // a password manager's, in the browser
    }

    /// Of these windows, front to back, those to leave out. The app's whole when it is protected: its sheets and what it opens later too.
    static func cover(_ list: [Window], page: (Window) -> Page) -> Cover {
        var cover = Cover(), over: [Window] = [], free: Set<pid_t> = []
        let front = list.first { $0.layer == 0 }?.id
        for window in list {
            if cover.apps.contains(window.pid) || !free.contains(window.pid) && rules.protects(window.names) {
                cover.apps.insert(window.pid)
                cover.why[window.id] = window.names.first ?? ""
                continue
            }
            free.insert(window.pid)
            if window.title.isEmpty, !window.browser { continue }
            let page = window.browser ? page(window) : Page()
            // The page in front is checked on its own (frontIsProtected); beside, one that could not be read is left out.
            if let why = reason(title: window.title, browser: window.browser, page: page)
                ?? (page.late && window.id != front ? window.names.first : nil) {
                cover.windows.insert(window.id)
                cover.why[window.id] = why
            } else if !page.ordinary {
                over.append(window)
            }
        }
        for window in over {
            guard let under = list.first(where: { $0.pid == window.pid && cover.windows.contains($0.id) && $0.frame.intersects(window.frame) }) else { continue }
            cover.windows.insert(window.id)
            cover.why[window.id] = cover.why[under.id]
        }
        return cover
    }

    /// Self-test: what is to be left out now.
    static var testNow: (() -> Cover)?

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
            // The Dock, the menu bar and notch apps keep see-through windows over the whole screen.
            if !(20...30).contains(window.layer) { return nil }
        }
        return nil
    }

    // MARK: What macOS says

    private static let lock = NSLock()
    private static var apps: [pid_t: (owner: String, names: [String], browser: Bool)] = [:]
    private static var pages: [CGWindowID: (title: String, at: Date, page: Page)] = [:]

    /// Those on the screen, front to back; Talaria's own are never in a picture.
    static func windows() -> [Window] {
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
        lock.lock(); let known = apps[app.processIdentifier]; lock.unlock()
        if let known, let id = app.bundleIdentifier, known.names.contains(id) { return known.browser }
        return Inspector.browses(app.bundleURL)
    }

    private typealias Listed = (node: AXUIElement, values: Snapper.Values)

    /// The page of a browser's window: the one that accessibility gives the same place and name.
    private static func page(of window: Window, fresh: Bool, listed: inout [pid_t: [Listed]?], until limit: Date) -> Page {
        guard AXIsProcessTrusted() else { return Page(ordinary: !window.title.isEmpty) }
        lock.lock(); let kept = pages[window.id]; lock.unlock()
        if !fresh, let kept, kept.title == window.title, Date().timeIntervalSince(kept.at) < 2 { return kept.page }
        let app = AXUIElementCreateApplication(window.pid)
        if listed[window.pid] == nil {
            patience(app, limit)
            var value: CFTypeRef?
            let told = AXUIElementCopyAttributeValue(app, kAXWindowsAttribute as CFString, &value)
            listed[window.pid] = .some(told == .cannotComplete ? nil : (value as? [AXUIElement] ?? []).map { patience($0, limit); return ($0, Snapper.attributes(of: $0)) })
        }
        var page = Page(ordinary: false)
        if let all = listed[window.pid] ?? nil {
            let there = all.filter { close($0.values.frame, window.frame) }
            let named = there.filter { !window.title.isEmpty && ($0.values.name.hasPrefix(window.title) || !$0.values.name.isEmpty && window.title.hasPrefix($0.values.name)) }
            let read = (named.isEmpty ? there : named).map { self.read($0.node, until: limit) }
            if let one = read.first(where: { $0.late || reason(title: window.title, browser: true, page: $0) != nil }) ?? read.first { page = one }
            if there.isEmpty { page = popUp(app, at: CGPoint(x: window.frame.midX, y: window.frame.midY), until: limit) ?? page }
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

    /// Breadth first: the page is met before the frames inside it.
    static func read(_ window: AXUIElement, until limit: Date) -> Page {
        var page = Page(), level = [window]
        page.ordinary = text(window, kAXSubroleAttribute) == kAXStandardWindowSubrole
        for _ in 0..<18 {
            var next: [AXUIElement] = []
            for node in level {
                guard Date() < limit else { page.late = true; return page }
                patience(node, limit)
                let values = Snapper.attributes(of: node)
                if values.role == "AXWebArea" {
                    page.address = text(node, kAXURLAttribute)
                    if page.address != nil { page.name = values.name; return page }
                    continue
                }
                if page.typed.isEmpty { page.typed = typed(in: values) }
                next += values.children
            }
            level = next
        }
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

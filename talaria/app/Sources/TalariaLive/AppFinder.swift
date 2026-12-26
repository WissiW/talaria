import AppKit

/// Finds a Mac app from the name the model says, which is often not the app's real name: "Calculatrice"
/// for Calculette, "System Settings" on a French Mac, "Chrome" for Google Chrome. Opening by name beats
/// hunting a small icon in the Dock, which the model can misread on a large screen.
enum AppFinder {
    struct Found {
        let url: URL
        let name: String
    }

    /// Common names → the names apps actually have (French and English macOS).
    private static let synonyms: [String: [String]] = [
        "calculatrice": ["calculette", "calculator"], "calculator": ["calculette"], "calculette": ["calculator"],
        "reglages": ["reglages systeme", "system settings"], "reglages systeme": ["system settings"],
        "preferences systeme": ["reglages systeme", "system settings"], "parametres": ["reglages systeme", "system settings"],
        "system settings": ["reglages systeme"], "system preferences": ["reglages systeme", "system settings"],
        "calendrier": ["calendar", "agenda"], "agenda": ["calendar", "calendrier"], "calendar": ["calendrier"],
        "plans": ["maps"], "cartes": ["plans", "maps"], "maps": ["plans"], "musique": ["music"], "music": ["musique"],
        "contacts": ["contacts"], "rappels": ["reminders"], "reminders": ["rappels"], "notes": ["notes"],
        "apercu": ["preview"], "preview": ["apercu"], "textedit": ["textedit"], "editeur de texte": ["textedit"],
        "chrome": ["google chrome"], "word": ["microsoft word"], "excel": ["microsoft excel"],
        "powerpoint": ["microsoft powerpoint"], "outlook": ["microsoft outlook"], "teams": ["microsoft teams"],
        "terminal": ["terminal"], "moniteur d activite": ["activity monitor"], "activity monitor": ["moniteur d activite"],
        "app store": ["app store"], "photos": ["photos"], "messages": ["messages"], "facetime": ["facetime"],
        "navigateur": ["safari", "google chrome"], "mail": ["mail"], "courrier": ["mail"],
    ]

    /// Whether a running app is the one at this location. Not by path alone: /Applications/Safari.app is a link to
    /// where Safari really runs from (a system volume), so the paths differ for the same app. Same bundle ID, or
    /// the same path once links are followed.
    static func same(_ app: NSRunningApplication?, _ url: URL) -> Bool { same(app?.bundleURL, app?.bundleIdentifier, url) }
    static func same(_ running: URL?, _ id: String?, _ url: URL) -> Bool {
        guard let running else { return false }
        if running.resolvingSymlinksInPath().standardizedFileURL == url.resolvingSymlinksInPath().standardizedFileURL {
            return true
        }
        guard let id else { return false }
        return identifiers.withLock { cache in
            if let known = cache[url.path] { return known == id }
            let found = Bundle(url: url)?.bundleIdentifier
            cache[url.path] = .some(found)
            return found == id
        }
    }

    private static let identifiers = Locked<[String: String?]>([:])

    private static let cache = Locked<(at: Date, apps: [(String, URL)])?>(nil)
    static var testInstalled: [(String, URL)]?   // self-test: the apps of an invented Mac

    /// Every app in the usual folders, by display (localized) name and file name.
    static func installed() -> [(String, URL)] {
        if let testInstalled { return testInstalled }
        if let known = cache.withLock({ $0 }), Date().timeIntervalSince(known.at) < 60 { return known.apps }
        let folders = ["/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities",
                       NSHomeDirectory() + "/Applications", "/System/Library/CoreServices/Applications"]
        var apps: [(String, URL)] = []
        let manager = FileManager.default
        for folder in folders {
            guard let items = try? manager.contentsOfDirectory(atPath: folder) else { continue }
            for item in items where item.hasSuffix(".app") {
                let path = folder + "/" + item
                let url = URL(fileURLWithPath: path)
                apps.append((String(item.dropLast(4)), url))
                let display = manager.displayName(atPath: path).replacingOccurrences(of: ".app", with: "")
                if display != String(item.dropLast(4)) { apps.append((display, url)) }
            }
        }
        cache.withLock { $0 = (Date(), apps) }
        return apps
    }

    /// What the apps are called, for the one who listens: those that are open first, then the others the person installed. Not those that come with
    /// the Mac: it knows them, and « note » or « message » would be heard as their names. A hundred at most, Apple's advice. The folders are not
    /// read here, the microphone is opening: as they were last seen.
    static func names() -> [String] {
        let seen = testInstalled ?? cache.withLock { $0?.apps } ?? []
        let shown = zip(seen, seen.dropFirst().map(\.1.path) + [""]).filter { $0.1.path != $1 }.map(\.0)   // its file's name comes just before the one it shows
        let names = (running().filter { $0.policy == .regular }.map { ($0.name, $0.url) } + shown).filter { !$0.1.path.hasPrefix("/System/") }.map(\.0)
        var known: Set<String> = [""]
        return Array(names.filter { known.insert(Snapper.normalize($0)).inserted }.prefix(100))
    }

    struct Running { let name: String; var id: String?; let url: URL; var policy = NSApplication.ActivationPolicy.regular }
    static var testRunning: [Running]?   // self-test: what runs on it
    /// The apps that run. A widget runs under its app's name too: it is not one.
    static func running() -> [Running] {
        (testRunning ?? NSWorkspace.shared.runningApplications.compactMap { app in
            app.bundleURL.map { Running(name: app.localizedName ?? "", id: app.bundleIdentifier, url: $0, policy: app.activationPolicy) }
        }).filter { $0.url.pathExtension == "app" && $0.policy != .prohibited }
    }

    /// Those, and the ones that run from elsewhere (the Finder).
    static func openable() -> [(String, URL)] {
        if let testInstalled { return testInstalled + (testRunning == nil ? [] : running().map { ($0.name, $0.url) }) }
        return installed() + NSWorkspace.shared.runningApplications.compactMap { app in
            guard app.activationPolicy == .regular, let name = app.localizedName, let url = app.bundleURL else { return nil }
            return (name, url)
        }
    }

    /// The app that has one of these very names, spaced otherwise at most: « Word » never opens « Passwords ».
    static func exact(_ names: [String], among apps: [(String, URL)] = AppFinder.openable()) -> Found? {
        let tight = { (text: String) in Snapper.normalize(text).replacingOccurrences(of: " ", with: "") }
        for shape in [Snapper.normalize, tight] {
            for name in names.map(shape) where !name.isEmpty {
                if let hit = apps.first(where: { shape($0.0) == name }) { return Found(url: hit.1, name: hit.0) }
            }
        }
        return nil
    }

    /// The open app whose name was heard with a letter missing or one too many. Not at its end, that a plural changes (« la page » is not Pages),
    /// and only when no other app of this Mac could be meant (« code » may be Visual Studio Code, not Xcode).
    static func near(_ said: String, open: [(String, URL)], among apps: [(String, URL)] = AppFinder.openable()) -> Found? {
        let tight = { (text: String) in Array(Snapper.normalize(text).filter { $0 != " " }) }
        let heard = tight(said)
        guard heard.count >= 4 else { return nil }
        /// They part by one letter: missing or too many, or another in its place.
        func close(_ name: [Character]) -> Bool {
            let short = min(name.count, heard.count), long = max(name.count, heard.count)
            let start = zip(name, heard).prefix { $0 == $1 }.count, end = zip(name.reversed(), heard.reversed()).prefix { $0 == $1 }.count
            return long - short <= 1 && min(start + end, short) >= long - 1
        }
        let inside = { (name: [Character]) in name.count != heard.count && !name.starts(with: heard) && !heard.starts(with: name) }
        guard let hit = open.first(where: { let name = tight($0.0); return name.count >= 5 && close(name) && inside(name) }) else { return nil }
        let other = (open + apps).contains { name, url in
            tight(name) != tight(hit.0) && url != hit.1
                && (close(tight(name)) || Snapper.normalize(name).split(separator: " ").contains { $0.hasPrefix(Snapper.normalize(said)) })
        }
        return other ? nil : Found(url: hit.1, name: hit.0)
    }

    /// The best app for a spoken name, or nil with up to three close names to suggest.
    static func find(_ query: String, among apps: [(String, URL)] = AppFinder.installed()) -> (Found?, [String]) {
        let wanted = Snapper.normalize(query)
        guard !wanted.isEmpty else { return (nil, []) }
        let candidates = [wanted] + (synonyms[wanted] ?? [])
        for candidate in candidates {
            if let hit = apps.first(where: { Snapper.normalize($0.0) == candidate }) {
                return (Found(url: hit.1, name: hit.0), [])
            }
        }
        // The same letters, spaced or hyphenated otherwise: "A-Side" is Aside, "Visual Studio Code" is VisualStudioCode.
        let compact = { (text: String) in String(text.unicodeScalars.filter(CharacterSet.alphanumerics.contains)) }
        for candidate in candidates where !compact(candidate).isEmpty {
            if let hit = apps.first(where: { compact(Snapper.normalize($0.0)) == compact(candidate) }) {
                return (Found(url: hit.1, name: hit.0), [])
            }
        }
        var scored: [(Double, String, URL)] = []
        for (name, url) in apps {
            let folded = Snapper.normalize(name)
            var score = candidates.map { Snapper.similarity(folded, $0, inside: true) }.max() ?? 0
            if folded.hasPrefix(wanted) || wanted.hasPrefix(folded), Snapper.agree(folded, wanted) { score = max(score, 0.85) }
            // Same beginning ("calcul…"): a likely suggestion, not a sure match.
            if score < 0.5, folded.prefix(5) == wanted.prefix(5), wanted.count >= 5 { score = 0.5 }
            if score > 0 { scored.append((score, name, url)) }
        }
        scored.sort { $0.0 > $1.0 }
        if let best = scored.first, best.0 >= 0.8 { return (Found(url: best.2, name: best.1), []) }
        var seen = Set<String>()
        let suggestions = scored.map(\.1).filter { seen.insert($0).inserted }.prefix(3)
        return (nil, Array(suggestions))
    }
}


/// A value shared between threads, behind a lock. `@Locked var`: read by some while others replace it.
@propertyWrapper final class Locked<Value>: @unchecked Sendable {
    private var value: Value
    private let lock = NSLock()
    init(_ value: Value) { self.value = value }
    convenience init(wrappedValue: Value) { self.init(wrappedValue) }
    var wrappedValue: Value { get { withLock { $0 } } set { withLock { $0 = newValue } } }
    var projectedValue: Locked<Value> { self }
    func withLock<T>(_ body: (inout Value) -> T) -> T { lock.lock(); defer { lock.unlock() }; return body(&value) }
}

/// What macOS keeps on the screen to bring an app forward: its windows made small at the edge (Stage Manager), its icon in the Dock. They belong
/// to the system, not to the app in front, and which one is under a point is read there, never guessed.
enum Shelf {
    static var testRoots: (dock: AXUIElement, manager: AXUIElement)?   // self-test: their places in Snapper.testTree

    /// The app that a click at this point would only bring forward, "" when it does not say which; nil when something else is there.
    static func app(at point: CGPoint) -> String? {
        if let dock = testRoots?.dock ?? root("com.apple.dock"),
           let icon = pictures("AXDockItem", in: dock).first(where: { $0.values.frame?.contains(point) == true }) {
            return text(icon, kAXSubroleAttribute) == kAXApplicationDockItemSubrole ? icon.values.name : nil
        }
        guard let manager = testRoots?.manager ?? root("com.apple.WindowManager") else { return nil }
        let kept = pictures("AXButton", in: manager)
        guard let picture = kept.first(where: { $0.values.frame?.contains(point) == true }) else { return nil }
        // They go behind a window that comes over them. Those they stand for keep their full size for macOS.
        let theirs = Set(kept.flatMap(windows))
        if Veil.windows().contains(where: { $0.frame.contains(point) && !theirs.contains($0.id) && !$0.names.contains("com.apple.WindowManager")
            && !Veil.seeThrough($0, at: point) }) { return nil }
        return windows(of: picture).lazy.map(owner).first { !$0.isEmpty } ?? ""
    }

    private typealias Node = (element: AXUIElement, values: Snapper.Values)

    private static func root(_ id: String) -> AXUIElement? {
        guard let app = NSRunningApplication.runningApplications(withBundleIdentifier: id).first else { return nil }
        let element = AXUIElementCreateApplication(app.processIdentifier)
        AXUIElementSetMessagingTimeout(element, 0.3)
        return element
    }

    /// Those of this role, in its lists.
    private static func pictures(_ role: String, in root: AXUIElement) -> [Node] {
        var found: [Node] = [], level = [root]
        for _ in 0..<4 {
            let nodes = level.map { (element: $0, values: Snapper.attributes(of: $0)) }
            found += nodes.filter { $0.values.role == role }
            level = nodes.filter { $0.values.role != role }.flatMap(\.values.children)
        }
        return found
    }

    private static func text(_ node: Node, _ attribute: String) -> String? {
        if Snapper.testTree != nil { return node.values.value }
        var value: CFTypeRef?
        return AXUIElementCopyAttributeValue(node.element, attribute as CFString, &value) == .success ? value as? String : nil
    }

    /// The windows a small picture stands for.
    private static func windows(of node: Node) -> [CGWindowID] {
        if Snapper.testTree != nil { return node.values.value.split(separator: " ").compactMap { CGWindowID($0) } }
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(node.element, "AXWindowsIDs" as CFString, &value) == .success else { return [] }
        return (value as? [NSNumber] ?? []).map(\.uint32Value)
    }

    private static func owner(_ window: CGWindowID) -> String {
        if let test = Veil.testWindows { return test.first { $0.id == window }?.names.first ?? "" }
        let info = (CGWindowListCopyWindowInfo(.optionIncludingWindow, window) as? [[String: Any]])?.first
        return (info?[kCGWindowOwnerPID as String] as? NSNumber).flatMap { NSRunningApplication(processIdentifier: $0.int32Value)?.localizedName } ?? ""
    }
}

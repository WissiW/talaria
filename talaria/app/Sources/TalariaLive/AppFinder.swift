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
        if let testInstalled { return testInstalled }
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


/// A value shared between threads, behind a lock.
final class Locked<Value>: @unchecked Sendable {
    private var value: Value
    private let lock = NSLock()
    init(_ value: Value) { self.value = value }
    func withLock<T>(_ body: (inout Value) -> T) -> T { lock.lock(); defer { lock.unlock() }; return body(&value) }
}

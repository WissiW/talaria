import AppKit
import Carbon

/// The keys that call Talaria, as the page offers them.
extension HotKey {
    static let offered: [(id: String, code: UInt32, modifiers: UInt32, sign: String)] = [
        ("ctrl+space", 49, UInt32(controlKey), "⌃"), ("option+space", 49, UInt32(optionKey), "⌥"), ("ctrl+shift+space", 49, UInt32(controlKey | shiftKey), "⌃⇧")]

    private static var chosen: (id: String, code: UInt32, modifiers: UInt32, sign: String)? {
        offered.first { $0.code == Settings.shared.data.hotKeyCode && $0.modifiers == Settings.shared.data.hotKeyModifiers }
    }
    /// "" for others, written by hand in settings.json.
    static var id: String { chosen?.id ?? "" }
    /// « ⌃ Espace », as Talaria's own words show them.
    static var words: String? { chosen.map { "\($0.sign) \(L("Espace"))" } }
}

/// The apps the person protects, by the names they know.
extension AppFinder {
    private static let shown = Locked<[String: String]>([:])

    /// The name the Mac shows: « Calendrier » for Calendar.app. Spotlight says it; this app, which has no French of its own, is told « Calendar ».
    private static func shown(_ app: URL) -> String {
        shown.withLock { known in
            if let name = known[app.path] { return name }
            let name = MDItemCreateWithURL(nil, app as CFURL).flatMap { MDItemCopyAttribute($0, kMDItemDisplayName) as? String } ?? ""
            known[app.path] = name.hasSuffix(".app") ? String(name.dropLast(4)) : name
            return known[app.path] ?? ""
        }
    }

    /// The one the Mac shows for this app, when it is given by its bundle ID.
    static func name(_ app: String) -> String {
        let shown = app.contains(".") ? NSWorkspace.shared.urlForApplication(withBundleIdentifier: app).map(shown) ?? "" : ""
        return shown.isEmpty ? app : shown
    }

    /// The apps there are of exactly these names, installed in the usual places or running from anywhere else.
    private static func named(_ names: [String]) -> [URL] {
        let wanted = Set(names.map(fold))
        let running = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular }
            .compactMap { app in app.bundleURL.map { (app.localizedName ?? "", $0) } }
        return (installed() + running).filter { wanted.contains(fold($0.0)) || wanted.contains(fold(shown($0.1))) }.map(\.1)
    }

    /// The app of exactly this name, as the Mac shows it; nil for what only looks like one.
    static func called(_ text: String) -> String? {
        let typed = text.trimmingCharacters(in: .whitespacesAndNewlines), name = typed.lowercased().hasSuffix(".app") ? String(typed.dropLast(4)) : typed
        guard !name.isEmpty, let app = named([name]).first else { return nil }
        return shown(app).isEmpty ? name : shown(app)
    }

    /// An app is in front under another name than the one it was protected by: its bundle ID is the same everywhere.
    static func ids(_ names: [String]) -> [String] {
        Array(Set(named(names).compactMap { Bundle(url: $0)?.bundleIdentifier }).subtracting(names)).sorted()
    }
}

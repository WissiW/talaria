import Foundation
import ServiceManagement

/// « Ouvrir avec le Mac »: Apple's own login item, for this very app. macOS holds the answer, and the person can change it
/// in System Settings: it is read there, never assumed here.
enum LoginItem {
    enum State: String { case on, off, refused }

    /// The only ways to macOS: its list (nil reads it), and its settings. A self-test puts stand-ins here before anything else.
    static var ask: (Bool?) -> State = macOS
    static var settings: () -> Void = { SMAppService.openSystemSettingsLoginItems() }

    private static func macOS(_ wanted: Bool?) -> State {
        let item = SMAppService.mainApp
        do {
            if wanted == true { try item.register() }
            if wanted == false { try item.unregister() }
        } catch { Trace.log("OUVERTURE AVEC LE MAC : \(error.localizedDescription)") }
        switch item.status {
        case .enabled: return .on
        case .requiresApproval: return .refused
        default: return wanted == true ? .refused : .off  // asked and still not there: a managed Mac says no
        }
    }

    /// This copy of the app: where it is, and which build. The self-test puts its own.
    static var app = Bundle.main.bundleURL
    static var build: () -> String = {
        let made = Bundle.main.executableURL.flatMap { try? FileManager.default.attributesOfItem(atPath: $0.path)[.modificationDate] as? Date }
        return "\(Int(made?.timeIntervalSince1970 ?? 0))"
    }
    private static var copy: String { "\(app.path) \(build())" }

    /// Only a copy in an Applications folder: not one built elsewhere to be tried, on a disk image, or that macOS runs from
    /// a hidden folder of its own.
    static var installed: Bool {
        let here = app.resolvingSymlinksInPath().path
        let mine = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Applications").resolvingSymlinksInPath().path
        return ["/Applications/", mine + "/"].contains { here.hasPrefix($0) }
    }

    /// The app has started. On by itself once, the first time a version that can do it runs; from then on the choice is the
    /// person's, wherever they made it: gone from the list, it only comes back if the copy before left to be replaced. One
    /// rebuilt or moved takes the place of the one before, if that one has it.
    static func started() {
        guard installed else { return }
        leaving = false
        let first = Kept[state] == nil, left = Kept[state] == State.on.rawValue && Kept[holder] == nil
        var now = ask(nil)
        if now == .off ? first || left : now == .on && !first && Kept[holder] != copy {
            if now == .on { _ = ask(false) }  // macOS may still be pointing at the one before
            now = ask(true)
            if first, now == .on { Kept[news] = "yes" }
        }
        keep(now)
    }

    /// Changed in System Settings, perhaps.
    static func look() { if installed, !leaving { keep(ask(nil)) } }

    /// The person's own switch. Refused by macOS: its settings open where it can be allowed.
    static func turn(_ on: Bool) {
        leaving = false
        Kept[news] = nil  // they know
        let now = ask(on)
        keep(now)
        if on, now != .on { settings() }
    }

    /// The app at this path is about to be replaced: macOS may tell one build from the next and keep both in its list. The
    /// next one takes its place when it starts; this one takes it back if it is still open a minute later. Asked twice, it is
    /// already gone from the list: that is not the person's no.
    static func leave(for path: String) {
        guard installed, !leaving, URL(fileURLWithPath: path).resolvingSymlinksInPath().path == app.resolvingSymlinksInPath().path else { return }
        let now = ask(nil)
        guard now == .on else { keep(now); return }  // removed by the person, perhaps not seen yet
        leaving = true  // gone from the list, but not by the person's choice
        _ = ask(false)
        Kept[state] = State.on.rawValue
        Kept[holder] = nil
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + patience) { if leaving { started() } }
    }
    static var patience = 60.0

    private static func keep(_ now: State) {
        Kept[state] = now.rawValue
        Kept[holder] = copy
        Activity.main { $0.opensWithMac = now }
    }

    private static var leaving = false
    private static let state = "autostart", holder = "autostartCopy", news = "autostartNews"

    /// It came on by itself, and the person was not told yet.
    static var untold: Bool {
        get { Kept[news] != nil && Activity.shared.opensWithMac == .on }
        set { if !newValue { Kept[news] = nil } }
    }
}

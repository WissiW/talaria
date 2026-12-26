import AppKit
import ApplicationServices

/// Frames around what was asked for, large enough for a room. Reads and draws, nothing else. Main thread.
final class Marks {
    /// Where one is, in points of the mouse, and its name as it may be shown.
    struct Place { let frame: CGRect, name: String }

    static let seconds = 15.0

    // The self-test puts its own.
    var lasts = Marks.seconds
    var every = 0.3   // seconds between two looks at the window
    /// The screens there are, the main one first, as macOS places them.
    var screens: () -> [NSRect] = { NSScreen.screens.map(\.frame) }

    private(set) var up = false
    let monitor = InputMonitor()
    private let overlay = Overlay()
    private var known: [NSRect] = []
    private var stills: [() -> Bool] = []
    private var life = 0, turn = 0   // the drawing that is up; the last thing added to it
    private let looks = DispatchQueue(label: "talaria.marks", qos: .userInitiated)

    init() {
        monitor.onEscape = { [weak self] in self?.clear() }
        monitor.onDoubleEscape = { [weak self] in self?.clear() }
        monitor.onTakeover = { [weak self] changed, _ in if changed { self?.clear() } }   // the pointer alone may show it too
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in
            if let self, self.up, self.screens() != self.known { self.clear() }   // macOS says it for a change of brightness too
        }
    }

    /// How many are drawn: those on the screen of the first. `adding`: beside what is there. `still`: they are all where they were; asked again
    /// and again, one at a time, not on the main thread.
    @discardableResult
    func show(_ places: [Place], adding: Bool = false, still: @escaping () -> Bool) -> Int {
        let all = screens(), top = all.first?.maxY ?? 0
        func corner(_ screen: NSRect) -> CGPoint { CGPoint(x: screen.minX, y: top - screen.maxY) }
        func screen(_ place: Place) -> NSRect? {
            all.first { CGRect(origin: corner($0), size: $0.size).contains(CGPoint(x: place.frame.midX, y: place.frame.midY)) }
        }
        let on = places.first.flatMap(screen)
        if !adding || on != nil && on != overlay.target { clear() }
        guard let on else { return 0 }
        let there = places.filter { screen($0) == on }
        overlay.cover(on, corner: corner(on))
        overlay.show(unseen: Pill.unseen || !SessionController.heedsMac)   // a trial never draws on this Mac
        for place in there { overlay.mark(place.frame, label: there.count == 1 ? Self.short(place.name) : nil, seconds: lasts) }
        stills.append(still)
        turn += 1
        let mine = turn
        DispatchQueue.main.asyncAfter(deadline: .now() + lasts) { [weak self] in if self?.turn == mine { self?.clear() } }
        guard !up else { return there.count }
        (up, known) = (true, all)
        life += 1
        if SessionController.heedsMac { monitor.start(passing: true) }
        look(life)
        return there.count
    }

    func clear() {
        guard up else { return }
        up = false
        stills = []
        monitor.stop()
        overlay.hide()
    }

    private func look(_ mine: Int) {
        let stills = self.stills
        looks.asyncAfter(deadline: .now() + every) { [weak self] in
            let there = stills.allSatisfy { $0() }
            DispatchQueue.main.async {
                guard let self, self.up, self.life == mine else { return }
                if there { self.look(mine) } else { self.clear() }
            }
        }
    }

    static func short(_ name: String) -> String { name.count <= 40 ? name : name.prefix(39).trimmingCharacters(in: .whitespaces) + "…" }

    var testShapes: [OverlayShape] { overlay.testShapes }
    var testFrames: [NSRect] { overlay.testFrames }

    // MARK: Which, and where

    /// « Exporter… » is « Exporter »; a sign keeps its own.
    private static func key(_ name: String) -> String { let plain = Snapper.normalize(name); return plain.isEmpty ? fold(name) : plain }

    /// Those that can be shown: with a name of their own, not what a field holds, and of two that are one in the other under the same name, the
    /// smaller one.
    private static func offered(_ controls: [ScreenControl]) -> [ScreenControl] {
        let named = controls.filter { !$0.typed && $0.label != ElementMap.unnamed && !$0.label.trimmingCharacters(in: .whitespaces).isEmpty }
        let same = Dictionary(grouping: named) { key($0.label) }
        return named.filter { one in
            !same[key(one.label), default: []].contains { $0.id != one.id && one.frame.contains($0.frame) && (one.frame != $0.frame || $0.id < one.id) }
        }
    }

    /// As the brain gets them: a number, a kind and a name with its card, its key or its password covered. Neither what they hold nor where they are.
    static func listed(_ controls: [ScreenControl]) -> [[String: Any]] {
        let names = Self.names(controls)
        return offered(controls).prefix(400).compactMap { one in
            guard let name = names[one.id], !name.isEmpty else { return nil }
            return ["id": one.id, "kind": ElementMap.kind(one.role), "name": String(name.prefix(80))]
        }
    }

    /// The names as they leave: covered together, a card can be written in four boxes.
    private static func names(_ controls: [ScreenControl]) -> [Int: String] {
        Dictionary(zip(controls.map(\.id), ElementMap.covered(controls).map(\.label))) { first, _ in first }
    }

    /// Where these are now: of the same kind and name, the nearest to where each one was, and each one once.
    static func found(_ ids: [Int], in before: [ScreenControl], now: [ScreenControl]) -> [Place] {
        let known = offered(before), names = Self.names(now)
        var left = offered(now), seen = Set<Int>()
        return ids.filter { seen.insert($0).inserted }.compactMap { id in
            guard let was = known.first(where: { $0.id == id }) else { return nil }
            func away(_ one: ScreenControl) -> CGFloat { hypot(one.center.x - was.center.x, one.center.y - was.center.y) }
            guard let at = left.indices.filter({ left[$0].role == was.role && key(left[$0].label) == key(was.label) }).min(by: { away(left[$0]) < away(left[$1]) }) else { return nil }
            let one = left.remove(at: at)
            return Place(frame: one.frame, name: names[one.id] ?? "")
        }
    }

    // MARK: Is it still there

    /// What is at its centre has its name: a heavy window is not always read to its end. Not on the main thread.
    static func stands(_ control: ScreenControl) -> Bool {
        Inspector.element(at: control.center).map { key(Snapper.attributes(of: $0).name) == key(control.label) } ?? false
    }

    /// To be asked again and again: their window is in front and has not moved, and each frame still has the same control under it. That last one
    /// has to fail twice in a row: something may pass over it. Not on the main thread. `back`: the self-test's own.
    static func watch(_ places: [Place], in window: AXUIElement, of app: NSRunningApplication, back: (() -> Bool)? = nil) -> () -> Bool {
        typealias Under = (node: AXUIElement, values: Snapper.Values)
        func under(_ place: Place) -> Under? {
            Inspector.element(at: CGPoint(x: place.frame.midX, y: place.frame.midY)).map { ($0, Snapper.attributes(of: $0)) }
        }
        func same(_ was: Under, _ now: Under?) -> Bool {
            guard let now else { return false }
            if now.values.role == "AXHelpTag" { return true }   // the tip of the control they point at
            guard let a = was.values.frame, let b = now.values.frame else { return CFEqual(was.node, now.node) }
            guard abs(a.midX - b.midX) < 3, abs(a.midY - b.midY) < 3 else { return false }
            return CFEqual(was.node, now.node) || was.values.role == now.values.role && was.values.name == now.values.name
        }
        let back = back ?? { MacSpot.isFront(window, of: app) }
        let first = Snapper.attributes(of: window), controls = places.map(under)
        var missed = 0
        return {
            let now = Snapper.attributes(of: window)
            guard back(), now.frame == first.frame else { return false }
            // Where nothing says what is under a frame, the window's title is all there is.
            missed = zip(places, controls).allSatisfy { place, was in was.map { same($0, under(place)) } ?? (now.name == first.name) } ? 0 : missed + 1
            return missed < 2
        }
    }
}

import AppKit

/// Watches the user's own keyboard and mouse (never Talaria's synthetic events):
/// Esc twice within a second stops Talaria; a single Esc cancels a pending send/delete;
/// any other user input means "I'm taking over" and pauses Talaria until the user stops.
final class InputMonitor {
    var onDoubleEscape: (() -> Void)?
    var onEscape: (() -> Void)?
    var onUserActivity: (() -> Void)?
    /// The user clearly took the mouse or keyboard. `changed` is true for a click, a key, a scroll or a drag: the
    /// screen may have changed, so what Talaria still planned is dropped and replanned. A move alone (false) changes
    /// nothing on screen: Talaria only pauses until the user stops, then goes on with the same plan.
    var onTakeover: ((_ changed: Bool, _ scrolled: Bool) -> Void)?
    /// A key they pressed in another app, as Talaria names it.
    var onKey: ((String) -> Void)?
    var takeoverDistance: CGFloat = 40

    private var monitors: [Any] = []
    private var lastEscape = Date.distantPast
    private var moveStart: (point: CGPoint, at: Date)?
    private(set) var lastUserInput = Date.distantPast
    private var lastTyped = Date.distantPast
    private var typedHere = false   // that last key was typed in Talaria's own capsule

    /// `passing`: another one may watch too, and Esc in Talaria's own windows goes on to it.
    func start(passing: Bool = false) {
        stop()
        let mask: NSEvent.EventTypeMask = [.keyDown, .mouseMoved, .leftMouseDown, .rightMouseDown, .scrollWheel,
                                           .leftMouseDragged, .otherMouseDown]
        if let global = NSEvent.addGlobalMonitorForEvents(matching: mask, handler: { [weak self] event in
            self?.handle(event)
        }) {
            monitors.append(global)
        }
        // Esc also works while the Talaria pill has focus.
        if let local = NSEvent.addLocalMonitorForEvents(matching: [.keyDown], handler: { [weak self] event in
            if event.keyCode == 53 {
                self?.handle(event)
                return passing ? event : nil
            }
            self?.own(event.keyCode)
            return event
        }) {
            monitors.append(local)
        }
    }

    func stop() {
        monitors.forEach { NSEvent.removeMonitor($0) }
        monitors.removeAll()
    }

    /// A key typed to Talaria itself: an app opening would take the rest of the words. Return sends the request: nothing more is being typed.
    func own(_ key: UInt16) { if ![36, 76].contains(key) { (lastTyped, typedHere) = (Date(), true) } }
    /// The last key they pressed in an app, before anything watched here.
    func typed(_ ago: TimeInterval) { (lastTyped, typedHere) = (max(lastTyped, Date(timeIntervalSinceNow: -ago)), false) }
    /// The words typed in the capsule are sent: they no longer hold what they ask for. Those typed in an app since still do.
    func sent() { if typedHere { lastTyped = .distantPast } }

    /// Self-test: as if the user's hand had just moved the mouse.
    func testMoved() { lastUserInput = Date() }
    /// As if they had pressed it.
    func testPressed(_ event: NSEvent) { handle(event) }

    /// Seconds since the user last touched the mouse or keyboard.
    var idleSeconds: TimeInterval { Date().timeIntervalSince(lastUserInput) }

    /// Self-test: the user is at the mouse now.
    func testInput() { lastUserInput = Date() }

    /// Whether an action waits for the user to pause: any use of the mouse or keyboard holds one that needs the mouse;
    /// only typing holds one that does not (an app or a page opening would take the rest of their words).
    static func holds(needsMouse: Bool, input: TimeInterval, typing: TimeInterval) -> Bool {
        (needsMouse ? input : typing) < 1.2
    }

    /// The user is in the way of such an action right now.
    func holds(needsMouse: Bool) -> Bool {
        InputMonitor.holds(needsMouse: needsMouse, input: idleSeconds, typing: Date().timeIntervalSince(lastTyped))
    }

    /// « cmd+shift+left », « return », « a ».
    private static func combo(_ event: NSEvent) -> String {
        let signs: [(NSEvent.ModifierFlags, String)] = [(.command, "cmd"), (.control, "ctrl"), (.option, "alt"), (.shift, "shift")]
        let typed = event.charactersIgnoringModifiers ?? ""
        let key = event.keyCode == 76 ? "return" : Actuator.named.first { $0.value == event.keyCode }?.key ?? (typed == "+" ? "plus" : typed)
        return (signs.filter { event.modifierFlags.contains($0.0) }.map(\.1) + [key]).joined(separator: "+")
    }

    private func handle(_ event: NSEvent) {
        if let tagged = event.cgEvent?.getIntegerValueField(.eventSourceUserData), tagged == talariaEventTag { return }
        if event.type == .keyDown && event.keyCode == 53 {
            let now = Date()
            if now.timeIntervalSince(lastEscape) < 1.0 {
                lastEscape = .distantPast
                onDoubleEscape?()
            } else {
                lastEscape = now
                onEscape?()
            }
            return
        }
        lastUserInput = Date()
        if event.type == .keyDown {
            (lastTyped, typedHere) = (lastUserInput, false)
            onKey?(InputMonitor.combo(event))
        }
        onUserActivity?()
        if event.type == .mouseMoved {
            let here = NSEvent.mouseLocation
            let now = Date()
            if let start = moveStart, now.timeIntervalSince(start.at) < 0.6 {
                if hypot(here.x - start.point.x, here.y - start.point.y) >= takeoverDistance {
                    moveStart = nil
                    onTakeover?(false, false)
                }
            } else {
                moveStart = (here, now)
            }
        } else {
            moveStart = nil
            onTakeover?(true, event.type == .scrollWheel)
        }
    }
}

import AppKit
import SwiftUI

/// The small glass capsule at the bottom of the screen: the sphere, the one thing to read right now, the mic and the
/// stop button; a field to type a request when the mouse is over it. It can be dragged anywhere and comes back where it was left.
/// It can also be kept at the top of the screen (Top.swift): held by its top, and its window is then the glass alone.
final class Pill: NSObject, NSWindowDelegate {
    /// A request typed, and the question that was on screen when it was begun (0: none).
    var onSubmit: ((String, Int) -> Void)?
    var onStop: (() -> Void)?
    var onToggleMic: (() -> Void)?
    var onCancel: (() -> Void)?
    /// « Oui », for the question of this number.
    var onYes: ((Int) -> Void)?
    var onChoose: ((Int) -> Void)?
    /// The second door's: its cross, and the field closed without a word.
    var onClose: (() -> Void)?
    var onFieldLeft: (() -> Void)?
    /// A click on that glass, beside its buttons.
    var onOpen: (() -> Void)?

    /// Twice as wide as the widest capsule: the sphere sits in the middle, the capsule opens to either side of it.
    static let size = NSSize(width: 1000, height: 480)
    private var panel: NSPanel?
    private let layout = PillLayout()
    private var contentHost: NSView?
    private var hosted: NSView?
    private var showing = 0
    private let activity: Activity
    /// The second door's glass: always at the top, it shows the line it is told.
    private let second: Bool
    private let edge: NotchEdge
    /// The screen it hangs on at the top.
    var hangsOn: TopScreen?
    /// The screen in use, and all of them; the self-test puts its own.
    var mainScreen: () -> TopScreen? = { (NSScreen.main ?? NSScreen.screens.first).map(TopScreen.init) }
    var allScreens: () -> [TopScreen] = { NSScreen.screens.map(TopScreen.init) }

    init(activity: Activity = .shared, second: Bool = false, edge: NotchEdge = .shared) {
        self.activity = activity
        self.second = second
        self.edge = edge
    }

    private func build() -> NSPanel {
        let panel = KeyablePanel(contentRect: NSRect(origin: .zero, size: Pill.size),
                                 styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.level = .floating
        panel.hasShadow = false  // the glass casts its own
        panel.isMovableByWindowBackground = false  // the capsule drags itself: macOS did not, over its views
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        panel.hidesOnDeactivate = false
        panel.title = "Talaria"
        panel.onMouse = { [weak self, weak panel] event in panel.map { self?.dragging(event, $0) ?? false } ?? false }
        let view = PillView(activity: activity, layout: layout,
                            submit: { [weak self] text, asked in self?.submitted(text, asked) },
                            stop: { [weak self] in self?.onStop?() },
                            toggleMic: { [weak self] in self?.onToggleMic?() },
                            cancel: { [weak self] in self?.onCancel?() },
                            yes: { [weak self] number in if self?.meantForBefore() == false { self?.onYes?(number) } },
                            choose: { [weak self] number in self?.onChoose?(number) },
                            focus: { [weak panel] in panel?.makeKey() },
                            dismiss: { [weak self] in if let close = self?.onClose { close() } else { self?.hide() } })
        let host = Pill.unseen ? nil : ClickedHost(rootView: view)
        host?.sizingOptions = []
        let content = host ?? NSView()
        content.frame = NSRect(origin: .zero, size: Pill.size)
        let window = NSView(frame: content.frame)  // at the top it shows only the glass
        window.autoresizesSubviews = false
        window.addSubview(content)
        panel.contentView = window
        contentHost = content
        panel.delegate = self
        layout.typed = { [weak self] in self?.giveKeysBack(); self?.onFieldLeft?() }
        layout.moved = { [weak self] in DispatchQueue.main.async { self?.hang() } }
        return panel
    }

    // The transparent panel is taller and wider than the capsule: positions are the bottom of the panel under the
    // sphere's centre (the capsule's centre before 0.16.0, which puts the sphere where the capsule was).
    private static let positionKey = "capsulePosition"

    private func place(_ panel: NSPanel) {
        layout.top = second || activity.atTop
        unseen = aside && layout.top
        if layout.top {
            if !second || hangsOn == nil { hangsOn = mainScreen() }
            hang(exact: true)
            edge.glass(self, out: onScreen ? hangsOn : nil)
            return
        }
        edge.glass(self, out: nil)
        release(panel)
        let size = Pill.size
        if let saved = Kept[Pill.positionKey] {
            let point = NSPointFromString(saved)
            if Pill.keeps(point, on: allScreens().map(\.visible)) {
                panel.setFrameOrigin(NSPoint(x: point.x - size.width / 2, y: point.y))
                // Left higher on a larger screen: whole on this one for now, its place there is kept.
                if let area = area(panel) {
                    let settled = Pill.settled(point, in: area)
                    panel.setFrameOrigin(NSPoint(x: settled.x - size.width / 2, y: settled.y))
                }
                side(panel)
                return
            }
        }
        guard let frame = mainScreen()?.visible else { return }
        panel.setFrameOrigin(NSPoint(x: frame.midX - size.width / 2, y: frame.minY))
        side(panel)
    }

    // MARK: At the top

    /// The window is the glass and nothing more: all around it, clicks go to what is there. While the glass goes from one
    /// size to another, it holds both.
    private func hang(exact: Bool = false) {
        guard layout.top, !layout.dragging, !sliding, let panel, let host = contentHost, let screen = hangsOn else { return }
        let alone = aside || layout.half
        var size = alone ? NSSize(width: PillLayout.sphereAlone, height: PillLayout.sphereAlone)
            : NSSize(width: layout.glass.width.rounded(.up), height: layout.glass.height.rounded(.up))
        guard size.width > 0, size.height > 0 else { return }
        if !exact {
            if onScreen, !alone { size = NSSize(width: max(size.width, panel.frame.width), height: max(size.height, panel.frame.height)) }
            fitting += 1
            let mine = fitting
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.45) { if self.fitting == mine { self.hang(exact: true) } }
        }
        let frame = layout.half ? screen.half(size) : screen.hang(size)
        panel.setFrame(frame, display: true)
        // The canvas is held by its top, in the middle.
        host.setFrameOrigin(NSPoint(x: ((size.width - Pill.size.width) / 2).rounded(.down), y: frame.height - Pill.size.height + (layout.half ? size.height / 2 : 0)))
        panel.hasShadow = true  // drawn outside the window by macOS: it stops no click
        panel.invalidateShadow()
    }
    private var fitting = 0

    /// Free again: the large transparent window, held by its bottom.
    private func release(_ panel: NSPanel) {
        guard panel.frame.size != Pill.size else { return }
        panel.hasShadow = false
        panel.setFrame(NSRect(origin: panel.frame.origin, size: Pill.size), display: false)
        contentHost?.setFrameOrigin(.zero)
    }

    /// It comes down from under the notch or the menu bar, and goes back up there. With less motion, it only fades.
    private var sliding = false
    private func slide(_ panel: NSPanel, out: Bool) {
        let mine = showing
        let rest = panel.frame, up = rest.offsetBy(dx: 0, dy: NSWorkspace.shared.accessibilityDisplayShouldReduceMotion ? 0 : 66)
        sliding = true
        if out { panel.setFrame(up, display: true) }
        NSAnimationContext.runAnimationGroup {
            $0.duration = out ? 0.3 : 0.2
            $0.timingFunction = CAMediaTimingFunction(name: out ? .easeOut : .easeIn)
            panel.animator().alphaValue = out ? 1 : 0
            panel.animator().setFrame(out ? rest : up, display: true)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + (out ? 0.32 : 0.22)) {
            self.sliding = false
            guard self.showing == mine else { return }
            if out { panel.alphaValue = 1; self.hang(exact: true) } else { self.putAway(panel) }
        }
    }

    /// The second door's glass: this line, or nothing and it goes. Main thread.
    func say(_ line: Activity.Line?) {
        guard let line else { if onScreen { close() }; return }
        if line.asks { rest = mouse() }
        activity.line = line
        layout.half = line.half
        if onScreen, let panel { place(panel) } else { open() }
    }

    /// The other glass is out at the top: one at a time. This one stays behind its sphere, unseen: ordered out, the voice
    /// it hosts would be silenced. Main thread.
    func stepAside(_ on: Bool) {
        guard aside != on else { return }
        aside = on
        unseen = on && layout.top
        if !on { back = Date() }
        guard let panel, onScreen, layout.top else { return }
        hang(exact: true)
        panel.alphaValue = on ? 0 : 1
    }
    private var aside = false
    private var back = Date.distantPast
    /// Nobody can see what it asks, or is about to do. Read as it is by what counts the seconds, away from the main thread.
    private(set) var unseen = false
    /// Nor could they a moment ago: a click is meant for what was there.
    var justBack: Bool { unseen || layout.top && Date().timeIntervalSince(back) < Pill.settled }

    /// Its place was changed on the page.
    func changePlace() {
        edge.update()
        guard let panel, onScreen else { return }
        place(panel)
        panel.alphaValue = unseen ? 0 : 1
    }

    var isUnderMouse: Bool { layout.hover }
    var isOut: Bool { onScreen }

    /// The sphere's centre on the screen.
    private func sphere(_ panel: NSPanel) -> NSPoint {
        guard layout.top, let host = contentHost else { return NSPoint(x: panel.frame.midX, y: panel.frame.minY + 53) }
        return NSPoint(x: panel.frame.minX + host.frame.minX + layout.glass.minX + 29, y: panel.frame.minY + host.frame.maxY - layout.glass.minY - 29)
    }

    /// Let go near the top, it stays there; pulled away from it, it is free again, with its sphere where it was let go.
    private func land(_ panel: NSPanel) {
        let sphere = sphere(panel), there = allScreens().first { $0.takes(sphere) }
        edge.near = false
        if let screen = there {
            settling += 1
            if !layout.top { Kept[Pill.positionKey] = freePlace }  // the way there is not its place
            activity.atTop = true
            layout.top = true
            unseen = aside
            panel.alphaValue = unseen ? 0 : 1
            hangsOn = screen
            hang(exact: true)
            edge.glass(self, out: onScreen ? screen : nil)
            return
        }
        activity.atTop = false  // their choice, on a Mac with a notch too
        if layout.top {
            layout.top = false
            release(panel)
            panel.setFrameOrigin(NSPoint(x: sphere.x - Pill.size.width / 2, y: sphere.y - 53))
            Kept[Pill.positionKey] = NSStringFromPoint(NSPoint(x: sphere.x, y: panel.frame.minY))
            edge.glass(self, out: nil)
        }
        keepOnScreen()
    }
    private var freePlace: String?

    /// Its screen was removed or made smaller: back to where a new session would put it. Main thread.
    func comeBack() {
        if layout.top, let panel, onScreen { return place(panel) }
        guard let panel, onScreen, !Pill.keeps(NSPoint(x: panel.frame.midX, y: panel.frame.minY), on: allScreens().map(\.visible)) else { return }
        place(panel)
    }

    /// The screen the sphere is on: the panel, much larger, can be mostly on the one above.
    private func area(_ panel: NSPanel) -> NSRect? {
        let sphere = NSPoint(x: panel.frame.midX, y: panel.frame.minY + 50)
        return allScreens().first { $0.frame.contains(sphere) }?.visible ?? (panel.screen ?? NSScreen.main)?.visibleFrame
    }

    /// The capsule opens towards the middle of the screen the sphere is on.
    private func side(_ panel: NSPanel) {
        guard let area = area(panel) else { return }
        let left = panel.frame.midX > area.midX
        if layout.opensLeft != left { layout.opensLeft = left }
    }

    /// A saved position is kept while the sphere is still on one of the screens.
    static func keeps(_ point: NSPoint, on screens: [NSRect]) -> Bool {
        // 20 points in: a sphere pushed against the edge has its centre 29 points in (6 of glass + 23).
        screens.contains { $0.insetBy(dx: 20, dy: 0).contains(NSPoint(x: point.x, y: point.y + 30)) }
    }

    /// Where a released capsule settles (bottom of the panel, under the sphere's centre): the sphere whole on the
    /// screen, and room above for the exchange.
    static func settled(_ point: NSPoint, in area: NSRect) -> NSPoint {
        NSPoint(x: min(max(point.x, area.minX + 29), area.maxX - 29),
                y: max(min(point.y, area.maxY - Pill.size.height), area.minY))
    }

    func windowDidMove(_ notification: Notification) {
        guard let panel, !layout.top, NSEvent.pressedMouseButtons & 1 == 1 else { return }  // moved by the user, not by us
        keepOnScreen()
        Kept[Pill.positionKey] = NSStringFromPoint(NSPoint(x: panel.frame.midX, y: panel.frame.minY))
    }

    /// The exchange opens above the capsule: near the top of the screen it would be cut off. Once released, the
    /// capsule comes down just enough.
    private func keepOnScreen() {
        settling += 1
        let mine = settling
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { [weak self] in
            guard let self, self.settling == mine, !self.layout.top, let panel = self.panel else { return }
            if NSEvent.pressedMouseButtons & 1 == 1 { return self.keepOnScreen() }
            self.side(panel)  // once released: never flips while it is being dragged
            guard let area = self.area(panel) else { return }
            var frame = panel.frame
            let settled = Pill.settled(NSPoint(x: frame.midX, y: frame.minY), in: area)
            guard settled != NSPoint(x: frame.midX, y: frame.minY) else { return }
            frame.origin = NSPoint(x: settled.x - frame.width / 2, y: settled.y)
            panel.setFrame(frame, display: true, animate: true)
            Kept[Pill.positionKey] = NSStringFromPoint(NSPoint(x: frame.midX, y: frame.minY))
        }
    }
    private var settling = 0

    /// The capsule follows the mouse from wherever it is held; a press that does not move is a click. True when the
    /// event was the drag's own, not for the buttons below.
    private var held: (mouse: NSPoint, origin: NSPoint)?
    private func dragging(_ event: NSEvent, _ panel: KeyablePanel) -> Bool {
        let at = event.locationInWindow
        if event.type == .leftMouseUp { clicked = Date() }
        if second {
            if event.type == .leftMouseDown { opening = onWords(at) }
            if event.type == .leftMouseUp, opening, onWords(at) { onOpen?() }
            return false
        }
        switch event.type {
        case .leftMouseDown:
            // Not from the text field at the bottom, where a drag selects words.
            let field = layout.typing && activity.phase == .live && canvas(at).y > layout.glass.maxY - 46
            // Nor while it counts down or asks: a press then is for « Annuler », however it trembles.
            held = inGlass(at) && !field && activity.countdown == nil ? (mouse(), panel.frame.origin) : nil
            freePlace = Kept[Pill.positionKey]
        case .leftMouseDragged:
            guard let held else { return false }
            let now = mouse(), by = NSSize(width: now.x - held.mouse.x, height: now.y - held.mouse.y)
            if !layout.dragging {
                // Away from the sphere are the buttons: a click that trembles stays a click.
                guard hypot(by.width, by.height) >= (abs(canvas(at).x - (layout.top ? layout.glass.minX + 29 : Pill.size.width / 2)) <= 29 ? 4 : 12) else { return true }
                layout.dragging = true
                panel.letGo(event)  // a button it was held by must not take this for a click
            }
            panel.setFrameOrigin(NSPoint(x: held.origin.x + by.width, y: held.origin.y + by.height))
            edge.near = { sphere in allScreens().contains { $0.takes(sphere) } }(sphere(panel))
            return true
        case .leftMouseUp:
            defer { held = nil }
            guard layout.dragging else {
                if held != nil { pressed(at: at) }
                return false
            }
            layout.dragging = false
            land(panel)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { self.checkMouse() }  // it may have left meanwhile
            return true
        default: break
        }
        return false
    }

    private var clicked = Date.distantPast
    private var rest: NSPoint?             // where the mouse was when what asks for a yes came up
    private var passed = Date.distantPast  // the click that was let go by
    /// « Oui » came up just under the mouse, which has not moved since: that click was for what was there, a stop maybe. The
    /// next one counts, not the second half of a double click. VoiceOver presses without a click.
    private func meantForBefore() -> Bool {
        guard Date().timeIntervalSince(clicked) < 0.3 else { return false }
        if Date().timeIntervalSince(passed) < 0.5 { return true }
        guard let from = rest, hypot(mouse().x - from.x, mouse().y - from.y) < 4 else { return false }
        rest = nil
        passed = Date()
        return true
    }

    private var opening = false
    /// On the second glass, away from its buttons.
    private func onWords(_ point: NSPoint) -> Bool {
        guard let line = activity.line, inGlass(point) else { return false }
        return line.button == .none || !line.asks && canvas(point).x < layout.glass.maxX - 50
    }

    /// A click on the capsule opens it at once; on a card above it, no.
    func pressed(at point: NSPoint) {
        if inGlass(point) { layout.clicked = true }
    }

    /// Whether a point of the panel (from its bottom left corner) is on the capsule, not on a card or beside it.
    private func inGlass(_ point: NSPoint) -> Bool { layout.glass.contains(canvas(point)) }

    /// A point of the panel, as the views count: from the top left corner of their canvas.
    private func canvas(_ point: NSPoint) -> CGPoint {
        let place = contentHost?.frame ?? NSRect(origin: .zero, size: Pill.size)
        return CGPoint(x: point.x - place.minX, y: place.maxY - point.y)
    }
    private func window(_ point: CGPoint) -> NSPoint {
        let place = contentHost?.frame ?? NSRect(origin: .zero, size: Pill.size)
        return NSPoint(x: point.x + place.minX, y: place.maxY - point.y)
    }

    /// The field closed, or a button was pressed: the keyboard goes back to the app in front. A panel gives it up only by leaving the screen,
    /// and one that leaves and returns at once can stay away for seconds (macOS 27): an empty one takes the keyboard, and leaves instead.
    private func giveKeysBack() {
        guard let panel, hasKeys else { return }
        testKeys = nil
        KeyablePanel.passing = true  // else it would come back here
        defer { KeyablePanel.passing = false }
        if let from = (panel as? KeyablePanel)?.tookFrom, from.isVisible { return from.takeBack() }  // they were writing in the other glass
        let relay = Pill.relay
        relay.setFrameOrigin(NSPoint(x: panel.frame.midX, y: panel.frame.midY))
        relay.orderFrontRegardless()
        relay.makeKey()
        relay.orderOut(nil)
    }

    private final class Relay: NSPanel { override var canBecomeKey: Bool { true } }
    private static let relay: NSPanel = {
        let panel = Relay(contentRect: NSRect(x: 0, y: 0, width: 1, height: 1), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.alphaValue = 0
        panel.ignoresMouseEvents = true
        panel.hidesOnDeactivate = false
        panel.level = .floating
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        return panel
    }()

    var hasKeys: Bool { testKeys ?? panel?.isKeyWindow ?? false }
    /// Self-test: a click gave it the keyboard; behind a locked screen no window can take it.
    var testKeys: Bool?

    /// Before Talaria acts again: a click on « Oui » gave the capsule the keyboard.
    func releaseKeys() {
        DispatchQueue.main.async { if self.layout.typing { self.layout.typing = false } else { self.giveKeysBack() } }
    }

    /// The field opens by itself (no voice to talk to). The keys stay with the app in front until it is clicked,
    /// unless you have just opened Talaria: you are waiting for it.
    func write(takeKeys: Bool) {
        DispatchQueue.main.async { self.layout.takesKeys = takeKeys; self.layout.typing = true }
    }

    /// The field is open: you are writing.
    var writing: Bool { layout.typing }

    /// A request typed in the capsule's field.
    private func submitted(_ text: String, _ asked: Int) {
        if second { activity.line?.field = false }
        layout.typing = false  // sent: the field closes, the capsule can fold again
        if !second, activity.asking == nil { Activity.main { $0.asked(text) } }  // an answer to a question is not a request
        onSubmit?(text, asked)
    }

    /// Self-test: what the mouse and the keyboard opened, and a request sent from the field.
    func testLayout() -> PillLayout { layout }
    func testFirstClick() -> Bool { contentHost?.acceptsFirstMouse(for: nil) == true }
    func testSubmit(_ text: String, asked: Int = 0) { submitted(text, asked) }
    func testTakeKeys() -> Bool { panel?.makeKey(); return panel?.isKeyWindow ?? false }
    /// The mouse pressed on the sphere, moved, released: through the panel, as the real one. `up`: from the bottom of
    /// the glass, else its middle.
    func testDrag(from start: CGFloat, up: CGFloat? = nil, by move: NSSize) -> NSSize {
        guard let panel else { return .zero }
        let origin = panel.frame.origin, before = mouse
        let point = testAt(start, up: up)
        let first = NSPoint(x: origin.x + point.x, y: origin.y + point.y)
        for (type, part) in [(NSEvent.EventType.leftMouseDown, 0.0), (.leftMouseDragged, 0.5), (.leftMouseDragged, 1), (.leftMouseUp, 1)] {
            mouse = { NSPoint(x: first.x + move.width * part, y: first.y + move.height * part) }
            if let event = NSEvent.mouseEvent(with: type, location: point, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                              windowNumber: panel.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1) { panel.sendEvent(event) }
        }
        mouse = before
        return NSSize(width: panel.frame.minX - origin.x, height: panel.frame.minY - origin.y)
    }
    func testAt(_ start: CGFloat, up: CGFloat? = nil) -> NSPoint {
        window(CGPoint(x: Pill.size.width / 2 + start, y: up.map { layout.glass.maxY - $0 } ?? layout.glass.midY))
    }
    func testHasKeys() -> Bool { hasKeys }
    /// Self-test: a click goes to what is under it.
    var testThrough: Bool { panel?.ignoresMouseEvents ?? false }
    /// What you type goes into the field.
    func testTyping() -> Bool { testHasKeys() && panel?.firstResponder is NSText }
    /// Where the mouse is on the screen; the self-test puts its own.
    var mouse: () -> NSPoint = { NSEvent.mouseLocation }
    func testPoint(inGlass inside: Bool) -> NSPoint {
        guard let panel else { return .zero }
        let middle = window(CGPoint(x: layout.glass.midX, y: layout.glass.midY))
        return inside ? NSPoint(x: panel.frame.minX + middle.x, y: panel.frame.minY + middle.y)
                      : NSPoint(x: panel.frame.minX - 50, y: panel.frame.minY - 50)
    }

    /// Self-test: whether the capsule was last shown or hidden (the fade itself does not run when the screen sleeps).
    func testVisible() -> Bool { onScreen }
    private var onScreen = false

    /// Self-test: away from the screen, to be photographed without being in the way.
    func testMove(to point: NSPoint) { panel?.setFrameOrigin(point) }
    func testPlace() -> NSPoint { panel?.frame.origin ?? .zero }
    func testPanel() -> NSPanel? { panel }
    func testSphere() -> NSPoint { panel.map(sphere) ?? .zero }

    /// Self-test: where a new session puts the panel, without showing it.
    func testNewPlace() -> NSRect {
        let panel = self.panel ?? build()
        self.panel = panel
        place(panel)
        return panel.frame
    }

    /// Self-test: the capsule drawn into an image, with a plain background instead of the system's glass.
    @MainActor func testPhoto(opensLeft: Bool = false, hover: Bool = false, typing: Bool = false) -> Data? {
        Pill.picture(testView(opensLeft: opensLeft, hover: hover, typing: typing))
    }

    /// Self-test: the capsule as it is now, to be drawn in a picture.
    func testView(opensLeft: Bool = false, hover: Bool = false, typing: Bool = false) -> some View {
        let side = PillLayout()
        side.top = layout.top
        side.opensLeft = opensLeft
        side.hover = hover
        side.typing = typing
        side.row = layout.row
        return PillView(activity: activity, layout: side, submit: { _, _ in }, stop: {}, toggleMic: {}, cancel: {}, yes: { _ in }, choose: { _ in }, focus: {}, dismiss: {})
            .environment(\.flat, true).frame(width: Pill.size.width, height: Pill.size.height)
    }

    @MainActor static func picture(_ view: some View) -> Data? {
        let renderer = ImageRenderer(content: view)
        renderer.scale = 2
        // Plain sRGB, 8 bits: an app icon can turn the whole picture into HDR, which most viewers show faded.
        guard let image = renderer.cgImage, let space = CGColorSpace(name: CGColorSpace.sRGB),
              let context = CGContext(data: nil, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: 0,
                                      space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
        context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        return context.makeImage().flatMap { NSBitmapImageRep(cgImage: $0).representation(using: .png, properties: [:]) }
    }

    /// Self-test on a Mac with no GPU: nothing is drawn nor put on the screen, macOS would end the app.
    static var unseen = false
    func show() { DispatchQueue.main.async { self.open() } }
    private func open() {
        showing += 1
        onScreen = true
        if second { activity.phase = .live }  // alive from its first picture
        held = nil
        layout.rest()  // a new session: nothing the mouse or the keyboard opened before still holds
        let panel = self.panel ?? build()
        self.panel = panel
        if !second { activity.begin() }
        sliding = false
        if !second { activity.follow(notch: allScreens().contains { $0.notch != nil }) }
        place(panel)
        panel.alphaValue = 0
        if !Pill.unseen { panel.orderFrontRegardless() }
        guard layout.top else { return NSAnimationContext.runAnimationGroup { $0.duration = 0.22; panel.animator().alphaValue = 1 } }
        let mine = showing
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) {  // once its views have their size
            guard self.showing == mine else { return }
            self.hang(exact: true)
            if !self.aside { self.slide(panel, out: true) }
        }
    }

    func hide(after seconds: Double = 0) {
        DispatchQueue.main.async {
            let mine = self.showing
            DispatchQueue.main.asyncAfter(deadline: .now() + seconds) {
                if self.showing == mine { self.close() }  // else started again meanwhile
            }
        }
    }
    private func close() {
        guard let panel else { return }
        let mine = showing
        onScreen = false
        edge.glass(self, out: nil)
        if layout.top { return slide(panel, out: false) }
        NSAnimationContext.runAnimationGroup({ $0.duration = 0.2; panel.animator().alphaValue = 0 }, completionHandler: {
            if self.showing == mine { self.putAway(panel) }
        })
    }

    /// Off the screen, its sphere and its edge would still be drawn, sixty times a second. The first glass follows its session, over by then.
    private func putAway(_ panel: NSPanel) {
        panel.orderOut(nil)
        if second { activity.phase = .idle }
    }

    func setState(_ text: String, paused: Bool = false) { Activity.main { $0.status = text; $0.paused = paused } }
    func setMic(on: Bool) { Activity.main { $0.micOn = on } }
    func appendYou(_ text: String) { Activity.main { $0.openTurnIfNeeded(); $0.heard(text) } }
    func typed(_ text: String) { Activity.main { $0.asked(text) } }
    func appendTalaria(_ text: String) { Activity.main { $0.openTurnIfNeeded(); $0.says(text) } }
    func newTurn() { Activity.main { $0.closeTurn() } }
    func note(_ text: String, seconds: Double) { Activity.main { $0.show(note: text, seconds: seconds) } }
    /// A click on Yes or on a choice counts from then on: what comes up takes a third of a second to be there whole, and what they were about to
    /// click was under it.
    static let settled = 0.8
    /// Told when this glass lets Talaria's own click through, for the other one to do the same.
    var onThrough: ((Bool) -> Void)?
    /// While Talaria clicks, the capsule lets the mouse through: what it aims at may be right under it. Never
    /// during a countdown, whose Cancel button must answer.
    func letThrough(_ on: Bool) {
        DispatchQueue.main.async {
            let through = on && self.activity.countdown == nil
            self.panel?.ignoresMouseEvents = through
            self.onThrough?(through)
        }
        // Talaria moved the mouse meanwhile, and nothing told the capsule that it had left.
        if !on { DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { self.checkMouse() } }
    }
    private func checkMouse() {
        guard let panel, !panel.ignoresMouseEvents, layout.hover || layout.clicked else { return }
        let at = mouse()
        if !inGlass(NSPoint(x: at.x - panel.frame.minX, y: at.y - panel.frame.minY)) {
            layout.hover = false
            layout.clicked = false
        }
    }
    func countdown(_ text: String?, left: Int = 0, total: Int = 0, asking: (number: Int, control: String)? = nil) {
        if text != nil { letThrough(false) }
        Activity.main {
            if let asking, $0.asking?.number != asking.number { $0.asking = asking; self.rest = self.mouse() }
            $0.countdown = text.map { ($0, left, total) }
        }
    }

    /// A view that has to live in a visible window (the GPT-Live web view, which macOS would otherwise
    /// silence as hidden): kept 2×2 points and invisible in the capsule's corner.
    func host(_ view: NSView) {
        DispatchQueue.main.async {
            let panel = self.panel ?? self.build()
            self.panel = panel
            guard let root = self.contentHost else { return }
            self.hosted?.removeFromSuperview()
            view.frame = NSRect(x: Pill.size.width / 2, y: 30, width: 2, height: 2)
            view.alphaValue = 0.01
            root.addSubview(view)
            self.hosted = view
        }
    }

    func unhost() {
        DispatchQueue.main.async {
            self.hosted?.removeFromSuperview()
            self.hosted = nil
        }
    }
}

/// The person is in another app: the first click on a button presses it. Else macOS may use that click to give the panel the
/// keyboard, and nothing more.
private final class ClickedHost: NSHostingView<PillView> {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

/// A non-activating panel that can still take keyboard focus for the request field.
final class KeyablePanel: NSPanel {
    /// The keyboard is on its way back to another app.
    static var passing = false
    override var canBecomeKey: Bool { !KeyablePanel.passing || takesBack }
    private var takesBack = false
    func takeBack() { takesBack = true; makeKey(); takesBack = false }
    /// The other glass, when it had the keyboard until a click gave it to this one.
    private(set) weak var tookFrom: KeyablePanel?
    private static weak var left: KeyablePanel?
    private static var leftAt = 0.0
    override func resignKey() {
        super.resignKey()
        (KeyablePanel.left, KeyablePanel.leftAt) = (self, ProcessInfo.processInfo.systemUptime)
    }
    override func becomeKey() {
        super.becomeKey()
        tookFrom = !KeyablePanel.passing && KeyablePanel.left !== self && ProcessInfo.processInfo.systemUptime - KeyablePanel.leftAt < 0.1 ? KeyablePanel.left : nil
    }
    override var canBecomeMain: Bool { false }
    /// The mouse on the capsule, seen before anything handles it. True: nothing else has to.
    var onMouse: ((NSEvent) -> Bool)?
    override func sendEvent(_ event: NSEvent) {
        if [.leftMouseDown, .leftMouseDragged, .leftMouseUp].contains(event.type), onMouse?(event) == true { return }
        super.sendEvent(event)
    }
    /// The views are told the button was released far from them: whatever was pressed is not clicked.
    func letGo(_ event: NSEvent) {
        if let away = NSEvent.mouseEvent(with: .leftMouseUp, location: NSPoint(x: -9_000, y: -9_000), modifierFlags: [], timestamp: event.timestamp,
                                         windowNumber: windowNumber, context: nil, eventNumber: event.eventNumber, clickCount: 1, pressure: 0) {
            super.sendEvent(away)
        }
    }
}

// MARK: - Views

/// For the self-test's images only: nothing that needs the system to draw it.
private struct FlatKey: EnvironmentKey { static let defaultValue = false }
extension EnvironmentValues {
    var flat: Bool { get { self[FlatKey.self] } set { self[FlatKey.self] = newValue } }
}

/// Which way the capsule opens from the sphere: towards the middle of the screen, so the sphere never moves.
final class PillLayout: ObservableObject {
    @Published var opensLeft = false
    /// Hung at the top of the screen: held by its top, in the middle, and only three widths, so that the sphere and the
    /// buttons stay still while the words change.
    @Published var top = false
    static let sphereAlone: CGFloat = 58, withWords: CGFloat = 438, full: CGFloat = 505
    /// Without a notch, at work: only the lower half of the sphere is out of the menu bar.
    var half = false
    /// Clicked: open at once, until the mouse leaves.
    @Published var clicked = false
    /// The mouse stayed on it.
    @Published var hover = false
    /// A request is being typed.
    @Published var typing = false { didSet { if oldValue && !typing { typed?() } } }
    /// The field takes the keyboard when it appears.
    var takesKeys = false
    /// Told when the field closes: sent, Esc, or its button.
    var typed: (() -> Void)?

    /// Being dragged: it keeps the shape it was taken in.
    var dragging = false

    /// Where the capsule's glass is in the panel, from its top left corner.
    var glass = CGRect.zero { didSet { if glass != oldValue { moved?() } } }
    /// Told when the glass takes another size.
    var moved: (() -> Void)?

    /// The sphere's row as it is now: its width, whether its two ends are apart, and whether the stop button is there with
    /// no other beside it. The mouse on it, it keeps all three.
    var row: (width: CGFloat, wide: Bool, alone: Bool) = (0, false, false)

    func rest() {
        if hover { hover = false }
        if clicked { clicked = false }
        dragging = false
        if typing { typing = false }
    }
}

struct PillView: View {
    @ObservedObject var activity: Activity
    @ObservedObject var layout: PillLayout
    let submit: (String, Int) -> Void
    let stop: () -> Void
    let toggleMic: () -> Void
    let cancel: () -> Void
    let yes: (Int) -> Void
    let choose: (Int) -> Void
    let focus: () -> Void
    let dismiss: () -> Void

    @State private var hoverWork: DispatchWorkItem?
    @State private var draft = ""
    /// The question on screen when the words in the field were begun, 0 for none: only then can they answer it.
    @State private var begun = 0
    @FocusState private var fieldFocused: Bool

    private var live: Bool { activity.phase == .live }
    private var alert: Bool { activity.countdown != nil || activity.failed || activity.line?.mode == .confirm || activity.line?.mode == .error }

    var body: some View {
        let words = activity.words
        let text = words.yours ? Words.latest(Words.tied(words.text)) : Words.tied(words.text)
        let asks = activity.asking != nil || activity.line?.asks == true  // read whole, beside two buttons
        let tall = asks && Words.height(text) > Words.most
        let long = words.reply && Words.height(text) > Words.limit || tall
        let room = !asks ? Words.width : activity.line.map { Words.room(beside: $0.button) } ?? 290
        let lines = words.yours ? 2 : words.reply || asks ? nil : 4
        let choices = activity.countdown == nil && !activity.failed ? activity.choices : []
        let top = layout.top
        let cards = !top && Choices.cards(choices)
        let stages = long ? [] : activity.stages  // a long answer takes the room
        // Nothing to read and nobody at it: the sphere alone. It opens for words, a question, a problem, the mouse.
        // What the second door shows has nothing more for the mouse.
        let sphere = activity.restsAsSphere && (activity.line != nil || !layout.hover && !layout.typing && !layout.clicked)
        let left = layout.opensLeft
        // Something wider above or below: the sphere and the buttons stay at the two ends of their row.
        let list = !choices.isEmpty || !stages.isEmpty
        // The mouse on it, the row keeps its shape and never gets narrower: a list that opens or folds, a shorter text
        // must not take the stop button from under it.
        let wide = top ? !sphere : layout.typing && live || (layout.hover ? layout.row.wide : list)
        let held = layout.hover && !wide
        // The buttons the mouse brings come past the stop button, never in its place.
        let alone = layout.hover ? layout.row.alone : !sphere && !wide && !text.isEmpty && !alert && activity.micOn
        let past = held && alone
        let bare = activity.phase == .idle && !activity.failed && activity.countdown == nil  // no button beside the words
        // A list that opens under the mouse, at the top, takes the width there is: the stop button stays where it is.
        let full = list && !(top && layout.hover) || layout.typing && live || activity.countdown != nil || activity.line?.field == true || activity.line?.asks == true
        let hung = max(sphere ? PillLayout.sphereAlone : full ? PillLayout.full : PillLayout.withWords, layout.hover ? layout.row.width + 12 : 0)
        // At the top, the buttons of the mouse never push the words nor the stop button: beside a short line, or under it.
        let beside = !top || Words.width(text) <= 240
        HStack(spacing: 0) {
            // The sphere's centre stays in the middle of the panel: 29 points from the capsule's edge (6 + 46 / 2).
            if left || top { Spacer(minLength: 0) } else { Spacer().frame(width: Pill.size.width / 2 - 29) }
            VStack(alignment: left ? .trailing : .leading, spacing: 0) {
                if !top { Spacer(minLength: 0) }
                if !choices.isEmpty && cards {
                    ChoiceCards(choices: choices, picked: activity.picked, choose: choose)
                        .padding(.bottom, 10)
                        .transition(.opacity.combined(with: .offset(y: 12)))
                }
                Hug(width: 505) {
                    VStack(alignment: .leading, spacing: 8) {
                        // Above the sphere's row, which stays where it is: the capsule is held by its bottom.
                        if !stages.isEmpty && !top { plan(stages, left).padding(.top, 12) }
                        Hug(width: held ? layout.row.width : top ? hung - 12 : 493) {  // all of the glass inside its padding
                            HStack(alignment: long || top ? .top : .center, spacing: 10) {
                                if left && !sphere {
                                    // With a list or a field, the words start where they do, and the buttons of the mouse
                                    // come beside the sphere: nothing moves under it.
                                    controls(extras: !wide, past: past).fixedSize().frame(maxWidth: held ? .infinity : nil, alignment: .leading).padding(.leading, 6)
                                    if !text.isEmpty { Words(text: text, soft: words.yours, long: long, lines: lines, room: room, top: tall).padding(.leading, bare ? 14 : 0) }
                                    if wide { Spacer(minLength: 0); if activity.countdown == nil && !activity.failed { extraButtons } }
                                }
                                Orb(activity: activity).frame(width: 46, height: 46)
                                if !left && !sphere {
                                    if !text.isEmpty { Words(text: text, soft: words.yours, long: long, lines: lines, room: room, top: tall, hung: top, whole: activity.line != nil).padding(.trailing, bare ? 14 : 0).frame(maxWidth: top ? .infinity : nil, alignment: .leading) }
                                    if wide && !(top && !text.isEmpty) { Spacer(minLength: 0) }
                                    controls(extras: beside, past: past).fixedSize().frame(height: top ? 46 : nil).frame(maxWidth: held ? .infinity : nil, alignment: .trailing).padding(.trailing, 6)
                                }
                            }
                        }
                        .background(GeometryReader { box in
                            Color.clear
                                .onAppear { layout.row.width = box.size.width }
                                .onChange(of: box.size.width) { _, now in layout.row.width = now }
                        })
                        .frame(maxWidth: list && !top ? .infinity : nil, alignment: left ? .trailing : .leading)
                        if !stages.isEmpty && top { plan(stages, left).padding(.bottom, 12).frame(maxWidth: hung - 12, alignment: .leading) }  // held by its top: it opens downwards
                        if !choices.isEmpty && !cards {
                            ChoiceList(choices: choices, picked: activity.picked, choose: choose)
                                .padding(.leading, left ? 40 : 46)
                                .padding(.trailing, 6)
                                .frame(maxWidth: top ? hung - 12 : nil, alignment: .leading)
                                .transition(.opacity)
                        }
                        if !choices.isEmpty {
                            Text(activity.line == nil ? activity.choiceHint : L("Clique, ou tiens %@ et dis son numéro.", HotKey.words ?? L("le raccourci")))
                                .font(.system(size: 12))
                                .foregroundStyle(.white.opacity(0.72))
                                .padding(.leading, left ? 50 : 56)
                                .padding(.bottom, 10)
                        }
                        if let line = activity.line, line.asks, !sphere {
                            HStack(spacing: 6) {
                                if line.hears != false { Image(systemName: "mic.fill").font(.system(size: 11)) }
                                Text(line.hears != false ? L("Dis « oui » ou « non », ou clique.") : L("Clique, ou tiens %@ et dis « oui ».", HotKey.words ?? L("le raccourci")))
                            }
                            .font(.system(size: 12))
                            .foregroundStyle(.white.opacity(0.72))
                            .opacity(line.hears == nil ? 0 : 1)
                            .accessibilityHidden(line.hears == nil)
                            .padding(.leading, left ? 50 : 56)
                            .padding(.bottom, 10)
                        }
                        if !beside && !sphere && activity.line == nil && activity.countdown == nil && !activity.failed && live && (layout.hover || layout.typing || !activity.micOn) {
                            HStack(spacing: 2) { Spacer(minLength: 0); extraButtons }.padding(.trailing, 6).frame(width: hung - 12)
                        }
                        if layout.typing && live {
                            TextField(L("Écris ta demande"), text: $draft)
                                .textFieldStyle(.plain)
                                .font(.system(size: 14))
                                .focused($fieldFocused)
                                .onChange(of: draft) { before, _ in if before.isEmpty { begun = activity.asking?.number ?? 0 } }
                                .padding(.horizontal, 14)
                                .padding(.vertical, 9)
                                .frame(minWidth: 320)
                                .background(.white.opacity(0.1), in: Capsule())
                                .padding(.horizontal, 3)
                                .padding(.bottom, 3)
                                .onAppear {
                                    guard layout.takesKeys else { return }
                                    layout.takesKeys = false
                                    focus()
                                    DispatchQueue.main.async { fieldFocused = true }
                                }
                                .onSubmit(send)
                                .onExitCommand { layout.typing = false }
                        }
                    }
                    .padding(6)
                }
                .clipShape(RoundedRectangle(cornerRadius: 29, style: .continuous))  // words sliding in or out never show beside the glass
                .modifier(Glass(alert: alert))
                .overlay(Rim(alert: alert, live: activity.phase != .idle))
                .background(GeometryReader { box in
                    Color.clear
                        .onAppear { layout.glass = box.frame(in: .named(PillView.canvas)) }
                        .onChange(of: box.frame(in: .named(PillView.canvas))) { _, now in layout.glass = now }
                })
                .onHover(perform: hovered)
                .padding(.bottom, top ? 0 : 24)  // room for the shadow of the glass, cut off otherwise
                if top { Spacer(minLength: 0) }
            }
            if top { Spacer(minLength: 0) } else if left { Spacer().frame(width: Pill.size.width / 2 - 29) } else { Spacer(minLength: 0) }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .coordinateSpace(.named(PillView.canvas))
        .onChange(of: wide && !top, initial: true) { _, now in layout.row.wide = now }
        .onChange(of: alone, initial: true) { _, now in layout.row.alone = now }
        .environment(\.colorScheme, .dark)
        .animation(.spring(response: 0.34, dampingFraction: 0.9), value: words.text)
        .animation(.spring(response: 0.34, dampingFraction: 0.9), value: activity.choices)
        .animation(.spring(response: 0.34, dampingFraction: 0.9), value: stages)
        .animation(.easeOut(duration: 0.15), value: activity.picked)
        .animation(.spring(response: 0.34, dampingFraction: 0.9), value: layout.typing)
        .animation(.spring(response: 0.34, dampingFraction: 0.9), value: sphere)
        .animation(.easeOut(duration: 0.15), value: layout.hover)
    }

    private static let canvas = "capsule"

    private func plan(_ stages: [Plan.Stage], _ left: Bool) -> some View {
        StageList(stages: stages, why: activity.plan.why)
            .padding(.leading, left ? 50 : 56)
            .padding(.trailing, 16)
            .transition(.opacity)
    }

    /// The mouse opens the capsule after a short stay, so passing over it does nothing; it folds back a little after.
    private func hovered(_ inside: Bool) {
        hoverWork?.cancel()
        let work = DispatchWorkItem { [layout] in
            guard !layout.dragging else { return }
            layout.hover = inside
            if !inside { layout.clicked = false }
        }
        hoverWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + (inside ? 0.2 : 0.8), execute: work)
    }

    /// Typing is one hover away; always there when the mic is off.
    @ViewBuilder private var extraButtons: some View {
        if live && (layout.hover || layout.typing || !activity.micOn) {
            RoundButton(symbol: "keyboard", help: L("Écrire une demande"), on: layout.typing) {
                layout.typing.toggle()
                if layout.typing { focus(); DispatchQueue.main.async { fieldFocused = true } }
            }
            .transition(.opacity)
        }
        if live && !activity.given && (layout.hover || !activity.micOn || activity.words.text.isEmpty) {
            RoundButton(symbol: activity.micOn ? "mic.fill" : "mic.slash.fill",
                        help: activity.micOn ? L("Couper le micro") : L("Rouvrir le micro"), on: !activity.micOn, action: toggleMic)
                .transition(.opacity)
        }
    }

    @ViewBuilder private func controls(extras: Bool, past: Bool) -> some View {
        if let line = activity.line {
            switch line.button {
            case .none: EmptyView()
            case .stop: RoundButton(symbol: "stop.fill", help: L("Arrêter"), on: true, action: stop)
            case .close: RoundButton(symbol: "xmark", help: L("Fermer"), on: true, action: dismiss)
            case .answers(let first, let second): HStack(spacing: 6) { answer(first) { yes(0) }; answer(second, action: cancel) }
            }
        } else if activity.countdown != nil {
            HStack(spacing: 6) {
                if let asking = activity.asking { answer(L("Oui")) { yes(asking.number) } }
                answer(activity.asking == nil ? L("Annuler") : L("Non"), action: cancel).help(L("Échap pour annuler"))
            }
            .environment(\.layoutDirection, layout.opensLeft ? .rightToLeft : .leftToRight)  // « Non » where « Annuler » is, on the outer edge
        } else if activity.failed {
            // An error that ended the session: always its cross, never gone on its own.
            RoundButton(symbol: "xmark", help: L("Fermer"), on: true, action: dismiss)
        } else if activity.phase != .idle {
            HStack(spacing: 2) {
                if extras && !past { extraButtons }
                RoundButton(symbol: "stop.fill", help: activity.busy ? L("Arrêter la tâche (Échap)") : activity.speaks ? L("Couper la voix (Échap)") : activity.agent ? L("Arrêter ton agent") : HotKey.words.map { L("Arrêter Talaria (%@)", $0) } ?? L("Arrêter Talaria"),
                            on: true, action: stop)
                if extras && past { extraButtons }
            }
            .environment(\.layoutDirection, layout.opensLeft ? .rightToLeft : .leftToRight)  // the stop button on the outer edge
        }
    }

    private func answer(_ text: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(text).font(.system(size: 13, weight: .semibold)).foregroundStyle(Color(red: 0.24, green: 0.09, blue: 0.05))
                .padding(.horizontal, 15).frame(height: 34)
                .background(Color(red: 1, green: 0.86, blue: 0.79), in: Capsule())
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
    }

    private func send() {
        let text = draft.trimmingCharacters(in: .whitespacesAndNewlines), asked = begun
        guard !text.isEmpty else { return }
        draft = ""
        submit(text, asked)
    }
}

/// As wide as what it holds, up to a limit.
private struct Hug: Layout {
    let width: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        subviews.first?.sizeThatFits(.init(width: width, height: nil)) ?? .zero
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        subviews.first?.place(at: bounds.origin, proposal: .init(bounds.size))
    }
}

/// The one thing to read right now. A long answer scrolls, its latest words in view.
struct Words: View {
    let text: String
    let soft: Bool
    let long: Bool
    let lines: Int?
    var room = Words.width
    var top = false   // read from its beginning, unlike an answer, which is followed as it is said
    /// At the top one or two lines face the sphere, and more go on below it: it never moves.
    var hung = false
    /// It came all at once and no voice reads it: a long one starts at its first words.
    var whole = false

    @Environment(\.flat) private var flat

    static let limit: CGFloat = 190, most: CGFloat = 330   // beyond it, a question would leave the panel
    /// The same with or without the buttons the mouse brings: the words never move under it.
    static let width: CGFloat = 320

    /// A number keeps its thousands and its unit, and a French sign its word: « 16 h », « Lequel ? » are never cut between two lines.
    static func tied(_ text: String) -> String {
        text.replacingOccurrences(of: "(?<=\\d) (?=\\d{3}\\b|(?:h|min|s|€|%|km|m|cm|kg|g|°C|Go|Mo|ko)\\b|[€%])|(?<=[«⌃⌥⇧]) | (?=[?!:;»])", with: "\u{a0}", options: .regularExpression)
    }

    /// The end of what is being said, whole words, on two lines at most.
    static func latest(_ text: String) -> String {
        guard height(text) > 42 else { return text }
        var words = text.split(separator: " ")
        while words.count > 1, height("… " + words.joined(separator: " ")) > 42 { words.removeFirst() }
        return "… " + words.joined(separator: " ")
    }

    /// What the answers of a card leave to its words: all of it has the width of a list.
    static func room(beside button: Activity.Line.Button) -> CGFloat {
        guard case .answers(let first, let second) = button else { return width }
        let labels = (first + second as NSString).size(withAttributes: [.font: NSFont.systemFont(ofSize: 13, weight: .semibold)]).width
        return (350 - labels).rounded(.down)
    }

    /// On one line.
    static func width(_ text: String) -> CGFloat { (text as NSString).size(withAttributes: [.font: NSFont.systemFont(ofSize: 14)]).width }

    static func height(_ text: String) -> CGFloat {
        let style = NSMutableParagraphStyle()
        style.lineSpacing = 3
        return (text as NSString).boundingRect(with: NSSize(width: width, height: .greatestFiniteMagnitude), options: [.usesLineFragmentOrigin, .usesFontLeading],
                                               attributes: [.font: NSFont.systemFont(ofSize: 14), .paragraphStyle: style]).height
    }

    var body: some View {
        if long && flat {
            label.frame(width: room, height: tall, alignment: first ? .top : .bottom).mask(fade).padding(.vertical, 10)
        } else if long {
            ScrollView { label.frame(maxWidth: .infinity, alignment: .leading).padding(.bottom, whole ? 24 : 0) }  // its last line clears the fade
                .defaultScrollAnchor(first ? .top : .bottom)
                .scrollIndicators(.never)
                .frame(width: room, height: tall)
                .mask(fade)
                .padding(.vertical, 10)
        } else {
            Hug(width: room) { label }.padding(.vertical, hung ? 3 : 10).frame(minHeight: hung ? 46 : nil)
        }
    }

    private var tall: CGFloat { top ? Words.most : Words.limit }
    private var first: Bool { top || whole }

    private var fade: some View {
        LinearGradient(stops: [.init(color: .clear, location: 0), .init(color: .black, location: 0.14), .init(color: .black, location: 1)],
                       startPoint: first ? .bottom : .top, endPoint: first ? .top : .bottom)
    }

    private var label: some View {
        Text(text)
            .font(.system(size: 14))
            .lineSpacing(3)
            .foregroundStyle(.white.opacity(soft ? 0.76 : 0.96))
            .lineLimit(lines)
            .fixedSize(horizontal: false, vertical: true)
            .contentTransition(.opacity)
    }
}

// MARK: The plan

/// The stages of the request: what is done, what is under way (and why, when it is not obvious), what is left.
struct StageList: View {
    let stages: [Plan.Stage]
    let why: String

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(stages) { stage in
                HStack(alignment: .firstTextBaseline, spacing: 10) {
                    StageSign(state: stage.state).frame(width: 14, height: 14).alignmentGuide(.firstTextBaseline) { $0[.bottom] - 2 }
                    VStack(alignment: .leading, spacing: 2) {
                        Text(Words.tied(stage.text))
                            .font(.system(size: 13.5, weight: stage.state == .doing ? .semibold : .regular))
                            .foregroundStyle(.white.opacity(stage.state == .doing || stage.state == .failed ? 0.96 : 0.76))
                            .lineLimit(1)
                        if stage.state == .doing, !why.isEmpty {
                            Text(Words.tied(why)).font(.system(size: 12.5)).foregroundStyle(.white.opacity(0.74)).lineLimit(2)
                        }
                    }
                    .fixedSize(horizontal: false, vertical: true)
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel(StageList.spoken(stage, why: why))
                .accessibilityAddTraits(.isStaticText)
            }
        }
        .frame(maxWidth: 400, alignment: .leading)
    }

    /// What VoiceOver reads of a stage: all that is written there, and its sign in words.
    static func spoken(_ stage: Plan.Stage, why: String) -> String {
        "\(stage.text), \(name(stage.state))" + (stage.state == .doing && !why.isEmpty ? ". \(why)" : "")
    }

    private static func name(_ state: Plan.State) -> String {
        switch state {
        case .todo: return L("à venir")
        case .doing: return L("en cours")
        case .done: return L("fait")
        case .skipped: return L("sauté")
        case .unsure: return L("pas vérifié")
        case .failed: return L("raté")
        }
    }
}

private struct StageSign: View {
    let state: Plan.State
    @Environment(\.accessibilityReduceMotion) private var still

    var body: some View {
        switch state {
        case .todo: Circle().strokeBorder(.white.opacity(0.4), lineWidth: 1.5)
        case .doing:
            TimelineView(.animation(minimumInterval: 1 / 30, paused: still)) { time in
                Circle().inset(by: 1).trim(from: 0, to: 0.7).stroke(.white.opacity(0.96), style: StrokeStyle(lineWidth: 1.8, lineCap: .round))
                    .rotationEffect(.degrees(still ? 0 : (time.date.timeIntervalSinceReferenceDate / 1.1).truncatingRemainder(dividingBy: 1) * 360))
            }
        case .done: sign("checkmark", Color(red: 0.45, green: 0.93, blue: 0.68))
        case .skipped, .unsure: sign("minus", .white.opacity(0.5))
        case .failed: sign("xmark", Color(red: 1, green: 0.63, blue: 0.43))
        }
    }

    private func sign(_ symbol: String, _ color: Color) -> some View {
        Image(systemName: symbol).font(.system(size: 11, weight: .bold)).foregroundStyle(color)
    }
}

// MARK: Choices

/// The choice's number, in a small disc: what the user says (« le deuxième ») or clicks.
private struct ChoiceNumber: View {
    let number: Int
    var body: some View {
        Text("\(number)")
            .font(.system(size: 13, weight: .semibold))
            .monospacedDigit()
            .frame(width: 24, height: 24)
            .background(.white.opacity(0.14), in: Circle())
    }
}

private struct ChoiceText: View {
    let choice: Choice
    var bold = false
    var lines = 2
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(choice.title)
                .font(.system(size: 14, weight: bold ? .semibold : .regular))
                .foregroundStyle(.white.opacity(0.96))
                .lineLimit(lines == 1 ? 1 : 2)
            if !choice.detail.isEmpty {
                Text(choice.detail)
                    .font(.system(size: 12.5))
                    .foregroundStyle(.white.opacity(0.74))
                    .lineLimit(lines)
            }
        }
        .fixedSize(horizontal: false, vertical: true)
    }
}

/// More, or longer, choices: a numbered list inside the capsule, which grows upwards.
private struct ChoiceList: View {
    let choices: [Choice]
    let picked: Int
    let choose: (Int) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            ForEach(choices) { choice in
                ChoiceRow(choice: choice, picked: picked == choice.id) { choose(choice.id) }
            }
        }
    }
}

private struct ChoiceRow: View {
    let choice: Choice
    let picked: Bool
    let action: () -> Void
    @State private var hover = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 12) {
                ChoiceNumber(number: choice.id)
                if let icon = choice.icon {
                    Image(decorative: icon, scale: 2).resizable().allowedDynamicRange(.standard).frame(width: 30, height: 30)
                }
                ChoiceText(choice: choice, lines: 1)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 7)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.white.opacity(picked ? 0.2 : hover ? 0.09 : 0), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            .contentShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
        .accessibilityLabel("\(choice.id). \(choice.title)" + (choice.detail.isEmpty ? "" : ", \(choice.detail)"))
        .accessibilityAddTraits(picked ? .isSelected : [])
    }
}

/// Two or three short choices: glass cards side by side above the capsule, which stays one line.
private struct ChoiceCards: View {
    let choices: [Choice]
    let picked: Int
    let choose: (Int) -> Void

    var body: some View {
        let width = (505 - 10 * CGFloat(choices.count - 1)) / CGFloat(choices.count)
        HStack(alignment: .top, spacing: 10) {
            ForEach(choices) { choice in
                ChoiceCard(choice: choice, picked: picked == choice.id) { choose(choice.id) }
                    .frame(width: width)
            }
        }
        .fixedSize(horizontal: false, vertical: true)
    }
}

private struct ChoiceCard: View {
    let choice: Choice
    let picked: Bool
    let action: () -> Void
    @State private var hover = false

    var body: some View {
        Button(action: action) {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .top) {
                    if let icon = choice.icon {
                        Image(decorative: icon, scale: 2).resizable().allowedDynamicRange(.standard).frame(width: 40, height: 40)
                        Spacer(minLength: 0)
                    }
                    ChoiceNumber(number: choice.id)
                    if choice.icon == nil { Spacer(minLength: 0) }
                }
                ChoiceText(choice: choice, bold: true, lines: 3)
                Spacer(minLength: 0)
            }
            .padding(EdgeInsets(top: 14, leading: 15, bottom: 15, trailing: 15))
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .overlay(RoundedRectangle(cornerRadius: 22, style: .continuous).fill(.white.opacity(picked ? 0.16 : hover ? 0.07 : 0)))
            .modifier(Glass(alert: false, radius: 22))
            .contentShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
        .accessibilityLabel("\(choice.id). \(choice.title)" + (choice.detail.isEmpty ? "" : ", \(choice.detail)"))
        .accessibilityAddTraits(picked ? .isSelected : [])
    }
}

private struct RoundButton: View {
    let symbol: String
    let help: String
    let on: Bool
    let action: () -> Void
    @State private var hover = false

    var body: some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: symbol == "stop.fill" ? 11 : 14, weight: .medium))
                .frame(width: 34, height: 34)
                .background(.white.opacity((on ? 0.13 : 0) + (hover ? 0.12 : 0)), in: Circle())
                .contentShape(Circle())
        }
        .buttonStyle(.plain)
        .onHover { hover = $0 }
        .help(help)
        .accessibilityLabel(help)
    }
}

/// Liquid Glass on macOS 26 and later; the classic translucent material before. Darkened a little so that white
/// text stays readable over a white page as well as over a dark one.
/// The edge of the capsule: a thin rainbow that turns slowly, as on a soap bubble. Copper when it is about to act.
struct Rim: View {
    let alert: Bool
    let live: Bool
    @Environment(\.accessibilityReduceMotion) private var still
    static let rainbow = [Color(red: 1, green: 0.45, blue: 0.60), Color(red: 1, green: 0.72, blue: 0.42), Color(red: 0.98, green: 0.93, blue: 0.52),
                                  Color(red: 0.45, green: 0.93, blue: 0.68), Color(red: 0.38, green: 0.78, blue: 1), Color(red: 0.68, green: 0.55, blue: 1),
                                  Color(red: 1, green: 0.45, blue: 0.60)]

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30, paused: still || !live)) { time in
            let turn = still ? 0 : (time.date.timeIntervalSinceReferenceDate / 12).truncatingRemainder(dividingBy: 1)
            let shape = RoundedRectangle(cornerRadius: 29, style: .continuous)
            let paint = AngularGradient(colors: alert ? [Color(red: 1, green: 0.63, blue: 0.43)] : Rim.rainbow, center: .center, angle: .degrees(360 * turn))
            ZStack {
                shape.strokeBorder(paint, lineWidth: 4).blur(radius: 3).opacity(0.55)
                shape.strokeBorder(paint, lineWidth: 1.5).opacity(0.9)
            }
            .clipShape(shape)
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

struct Glass: ViewModifier {
    let alert: Bool
    var radius: CGFloat = 29
    @Environment(\.flat) private var flat
    private var shape: RoundedRectangle { RoundedRectangle(cornerRadius: radius, style: .continuous) }

    @ViewBuilder func body(content: Content) -> some View {
        if flat { content.background(alert ? Color(red: 0.27, green: 0.11, blue: 0.07) : Color(red: 0.09, green: 0.09, blue: 0.18), in: shape) } else { glass(content) }
    }

    @ViewBuilder private func glass(_ content: Content) -> some View {
        let tint = alert ? Color(red: 0.27, green: 0.11, blue: 0.07).opacity(0.86) : Color(red: 0.05, green: 0.05, blue: 0.12).opacity(0.72)
        #if compiler(>=6.2)
        if #available(macOS 26.0, *) {
            // The glass alone turns pale over a bright page or picture: a dark veil keeps every word readable there.
            content.background((alert ? Color(red: 0.24, green: 0.09, blue: 0.05) : Color(red: 0.04, green: 0.04, blue: 0.09)).opacity(0.50), in: shape)
                .glassEffect(.regular.tint(tint), in: shape)
        } else {
            fallback(content, tint)
        }
        #else
        fallback(content, tint)
        #endif
    }

    private func fallback(_ content: Content, _ tint: Color) -> some View {
        content.background(tint, in: shape).background(.ultraThinMaterial, in: shape)
            .overlay(shape.strokeBorder(.white.opacity(0.16)))
    }
}

/// Talaria's wing (the same drawing as in Hermes): in the sphere, and in the menu bar.
enum Wing {
    /// Three feathers, in a 24-point square.
    static let feathers: [Path] = [
        feather((3.5, 18.5), (3.5, 9.5), (10.5, 3.5), (21.5, 2.5), (20.8, 9.5), (14, 14.2)),
        feather((6.8, 19), (11.5, 17.2), (16.5, 14.8), (20.3, 10.8), (20, 15.8), (14.5, 19.4)),
        feather((9.8, 21), (13.5, 20.9), (16.8, 19.8), (19, 17.2), (17.9, 21.4), (13.6, 22.8)),
    ]

    private typealias XY = (Double, Double)
    private static func feather(_ a: XY, _ b: XY, _ c: XY, _ d: XY, _ e: XY, _ f: XY) -> Path {
        func p(_ xy: XY) -> CGPoint { CGPoint(x: xy.0, y: xy.1) }
        var path = Path()
        path.move(to: p(a))
        path.addCurve(to: p(d), control1: p(b), control2: p(c))
        path.addCurve(to: p(a), control1: p(e), control2: p(f))
        path.closeSubpath()
        return path
    }

    static func image(active: Bool) -> NSImage {
        let image = NSImage(size: NSSize(width: 19, height: 18), flipped: true) { _ in
            guard let context = NSGraphicsContext.current?.cgContext else { return false }
            context.setFillColor(.black)
            if active { context.fillEllipse(in: CGRect(x: 0.5, y: 1, width: 5, height: 5)) }
            context.scaleBy(x: 0.75, y: 0.75)
            for feather in feathers { context.addPath(feather.cgPath); context.fillPath() }
            return true
        }
        image.isTemplate = true
        image.accessibilityDescription = active ? "Talaria, en marche" : "Talaria"
        return image
    }
}

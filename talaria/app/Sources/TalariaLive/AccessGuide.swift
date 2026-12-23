import AppKit
import ApplicationServices
import SwiftUI

/// What macOS has to allow by hand: acting (« Accessibility », « System & App Protection Override » since 27.3), then
/// seeing the screen. The microphone is asked by macOS itself.
enum Access { case act, see }

/// A small card beside System Settings, for the permissions macOS leaves to the user: what to do there, and Talaria's
/// own icon, to find it by, or to drag into the list where macOS still takes it. It goes on by itself once the permission is given. It never gives one.
final class AccessGuide: ObservableObject {
    static let shared = AccessGuide()

    enum Stage: Equatable { case invite, steps(Access), done }
    @Published var stage = Stage.invite { didSet { if stage != oldValue { DispatchQueue.main.async { self.fit() } } } }
    fileprivate var system = ProcessInfo.processInfo.operatingSystemVersion
    private var panel: NSPanel?
    private var timer: Timer?
    private var opened: Access?       // the page of System Settings opened last
    private var watchUntil = Date.distantPast
    static let width: CGFloat = 270   // that of System Settings' sidebar, which the card may cover; never its list

    // MARK: When

    static func next(act: Bool, see: Bool) -> Access? { !act ? .act : !see ? .see : nil }
    private static var missing: Access? { next(act: AXIsProcessTrusted(), see: CGPreflightScreenCaptureAccess()) }

    /// Main thread. `invite`: the card shows by itself, with a button. Without it, only beside System Settings, if the
    /// user opens it within five minutes (macOS has just asked with its own message).
    func help(invite: Bool) {
        guard Self.missing != nil else { return }
        watchUntil = invite ? .distantFuture : Date().addingTimeInterval(300)
        if panel?.isVisible != true { stage = .invite; opened = nil }
        if invite { show() }
        follow()
    }

    /// Opens the page of System Settings for what is still missing, the card beside it.
    func openSettings(_ which: Access? = nil) {
        guard let need = which ?? Self.missing else { return }
        opened = need
        Permissions.page(need == .act ? "accessibility" : "screen")
        watchUntil = .distantFuture
        if Self.missing != nil { stage = .steps(need); follow() }
    }

    func close() {
        timer?.invalidate(); timer = nil
        panel?.orderOut(nil)
    }

    private func follow() {
        guard timer == nil else { return }
        let timer = Timer(timeInterval: 0.1, repeats: true) { [weak self] _ in self?.look() }
        RunLoop.main.add(timer, forMode: .common)
        self.timer = timer
    }

    private func look() {
        if stage == .done { return }
        guard let need = Self.missing else {
            guard panel?.isVisible == true else { return close() }
            stage = .done
            DispatchQueue.main.asyncAfter(deadline: .now() + 2.5) { if self.stage == .done { self.close() } }
            return
        }
        // Acting is allowed: on to the screen, its page opened too when the first one was opened from here.
        if case .steps(let shown) = stage, shown != need {
            if opened == nil { stage = .steps(need) } else { openSettings(need) }
        }
        guard let settings = Self.settingsWindow() else {
            if Date() > watchUntil { close() }
            return
        }
        if stage == .invite { stage = .steps(need) }
        show()
        guard let panel, let screen = NSScreen.screens.first(where: { $0.frame.intersects(settings) }) ?? NSScreen.main else { return }
        let spot = Self.place(panel.frame.size, beside: settings, in: screen.visibleFrame)
        if hypot(panel.frame.minX - spot.x, panel.frame.minY - spot.y) > 1 { panel.setFrameOrigin(spot) }
    }

    // MARK: What to do there

    /// Since macOS 27.3 an app no longer adds itself to the list, nor can it be dropped there: the « + » finds it. After an update it is still there, switched on, but for the previous version only: it has to go first.
    static func steps(_ need: Access, on os: OperatingSystemVersion) -> [String] {
        if need == .see {
            return [L("Active Talaria Live dans la liste. Elle l'est déjà ? Retire-la avec −."),
                    L("Elle n'y est pas ? Clique sur +, puis cherche « Talaria »."),
                    L("macOS propose de la rouvrir : accepte.")]
        }
        if drags(need, on: os) {
            return [L("Active Talaria Live dans la liste. Elle l'est déjà ? Retire-la avec −."),
                    L("Elle n'y est pas ? Glisse son icône dedans."), L("Confirme avec ton mot de passe ou Touch ID.")]
        }
        return [L("Talaria Live est déjà dans la liste ? Retire-la avec −."),
                L("Clique sur + sous la liste."),
                L("Choisis Talaria Live. Elle n'y est pas ? « Choisir une app… », puis cherche « Talaria »."),
                L("« Ignorer les protections du système », puis confirme.")]
    }

    /// Whether the list takes the icon dropped on it: that of acting did, before 27.3.
    static func drags(_ need: Access, on os: OperatingSystemVersion) -> Bool { need == .act && !(os.majorVersion > 27 || (os.majorVersion == 27 && os.minorVersion >= 3)) }

    static func payload(_ app: URL) -> NSPasteboardWriting { app as NSURL }

    // MARK: Where

    /// System Settings' window, in AppKit's coordinates. Its frame is public: no permission is needed to read it.
    private static func settingsWindow() -> CGRect? {
        guard let app = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.systempreferences").first,
              let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]],
              let top = NSScreen.screens.first?.frame.maxY else { return nil }
        let frames = windows.compactMap { window -> CGRect? in
            guard (window[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == app.processIdentifier,
                  (window[kCGWindowLayer as String] as? NSNumber)?.intValue == 0,
                  let bounds = window[kCGWindowBounds as String] as? NSDictionary, let frame = CGRect(dictionaryRepresentation: bounds),
                  frame.width > 400, frame.height > 240 else { return nil }
            return CGRect(x: frame.minX, y: top - frame.maxY, width: frame.width, height: frame.height)
        }
        return frames.max { $0.width * $0.height < $1.width * $1.height }
    }

    /// On its right, else on its left, else over its sidebar.
    static func place(_ card: CGSize, beside window: CGRect, in screen: CGRect) -> CGPoint {
        let gap: CGFloat = 12
        let y = min(max(window.maxY - card.height, screen.minY + gap), screen.maxY - card.height - gap)
        if window.maxX + gap + card.width <= screen.maxX { return CGPoint(x: window.maxX + gap, y: y) }
        if window.minX - gap - card.width >= screen.minX { return CGPoint(x: window.minX - gap - card.width, y: y) }
        return CGPoint(x: max(window.minX, screen.minX) + 8, y: max(window.minY, screen.minY) + gap)
    }

    // MARK: The card

    private func show() {
        let panel = self.panel ?? build()
        self.panel = panel
        guard !panel.isVisible else { return }
        panel.alphaValue = 1
        panel.ignoresMouseEvents = false
        if let screen = NSScreen.main?.visibleFrame {
            fit(panel)
            panel.setFrameOrigin(CGPoint(x: screen.maxX - panel.frame.width - 16, y: screen.maxY - panel.frame.height - 16))
        }
        panel.orderFrontRegardless()
    }

    private func build() -> NSPanel {
        let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: Self.width, height: 200), styleMask: [.borderless, .nonactivatingPanel],
                            backing: .buffered, defer: false)
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.level = .floating
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        panel.hidesOnDeactivate = false
        panel.isReleasedWhenClosed = false
        panel.contentView = NSHostingView(rootView: AccessCard(guide: self))
        fit(panel)
        return panel
    }

    /// The window as tall as its words, held by its top edge.
    private func fit(_ window: NSPanel? = nil) {
        guard let panel = window ?? panel, let view = panel.contentView else { return }
        view.layoutSubtreeIfNeeded()
        let size = view.fittingSize, top = panel.frame.maxY
        panel.setFrame(NSRect(x: panel.frame.minX, y: top - size.height, width: size.width, height: size.height), display: true)
        panel.invalidateShadow()
    }

    /// While the icon is held, the card lets the drop through to what is under it.
    fileprivate func dragging(_ on: Bool) {
        panel?.ignoresMouseEvents = on
        panel?.alphaValue = on ? 0.6 : 1
    }

    /// Self-test: the real window, away from the screen: its size, and whether the icon can be picked up at the first click.
    static func testWindow(minor: Int) -> (size: NSSize, held: Bool) {
        let guide = AccessGuide()
        guide.system = OperatingSystemVersion(majorVersion: 27, minorVersion: minor, patchVersion: 0)
        guide.stage = .steps(.act)
        let panel = guide.build()
        panel.setFrameOrigin(NSPoint(x: -5_000, y: -5_000))
        panel.orderFrontRegardless()
        panel.layoutIfNeeded()
        defer { panel.orderOut(nil) }
        func source(_ view: NSView) -> NSView? { view is NSDraggingSource && view.acceptsFirstMouse(for: nil) && view.bounds.height > 50 ? view : view.subviews.lazy.compactMap(source).first }
        return (panel.frame.size, panel.contentView.flatMap(source) != nil)
    }

    /// Self-test: the card drawn into an image.
    @MainActor static func testPhoto(_ stage: Stage, major: Int, minor: Int) -> Data? {
        let guide = AccessGuide()
        guide.system = OperatingSystemVersion(majorVersion: major, minorVersion: minor, patchVersion: 0)
        guide.stage = stage
        let renderer = ImageRenderer(content: AccessCard(guide: guide).environment(\.flat, true))
        renderer.scale = 2
        return renderer.cgImage.flatMap { NSBitmapImageRep(cgImage: $0).representation(using: .png, properties: [:]) }
    }
}

private struct AccessCard: View {
    @ObservedObject var guide: AccessGuide
    @Environment(\.flat) private var flat

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .top, spacing: 8) {
                Text(title).font(.system(size: 15, weight: .semibold)).fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                Button { guide.close() } label: {
                    Image(systemName: "xmark").font(.system(size: 11, weight: .semibold)).frame(width: 22, height: 22).background(.white.opacity(0.13), in: Circle())
                }
                .buttonStyle(.plain).help(L("Fermer")).accessibilityLabel(L("Fermer"))
            }
            switch guide.stage {
            case .invite:
                Text(L("Pour cliquer et écrire à ta place, il lui faut une autorisation de macOS. Je te montre où.")).font(.system(size: 13)).fixedSize(horizontal: false, vertical: true)
                Button { guide.openSettings() } label: {
                    Text(L("Ouvrir les Réglages")).font(.system(size: 13, weight: .semibold)).foregroundStyle(Color(red: 0.05, green: 0.08, blue: 0.24))
                        .frame(maxWidth: .infinity).padding(.vertical, 8).background(.white, in: Capsule())
                }
                .buttonStyle(.plain)
            case .steps(let need):
                let drags = AccessGuide.drags(need, on: guide.system)
                VStack(alignment: .leading, spacing: 9) {
                    ForEach(Array(AccessGuide.steps(need, on: guide.system).enumerated()), id: \.offset) { index, step in
                        HStack(alignment: .firstTextBaseline, spacing: 9) {
                            Text("\(index + 1)").font(.system(size: 12, weight: .bold)).monospacedDigit().opacity(0.7)
                            Text(step).font(.system(size: 13)).fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
                HStack(spacing: 12) {
                    icon(56)
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Talaria Live").font(.system(size: 13, weight: .semibold))
                        if drags { Text(L("Glisse-moi")).font(.system(size: 12)).opacity(0.75) }
                    }
                    Spacer(minLength: 0)
                }
                .padding(10)
                .background(.white.opacity(0.10), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                .overlay { if drags, !flat { DragSource(moving: guide.dragging) } }
            case .done:
                HStack(spacing: 12) { icon(44); Text(HotKey.words.map { L("Tu peux lui parler : %@.", $0) } ?? "Talaria Live").font(.system(size: 13)) }
            }
        }
        .foregroundStyle(.white)
        .padding(16)
        .frame(width: AccessGuide.width)
        .modifier(Glass(alert: false, radius: 24))
    }

    private var title: String {
        switch guide.stage {
        case .invite: return L("Talaria a besoin de ton accord")
        case .steps(.act): return L("Laisser Talaria agir")
        case .steps(.see): return L("Laisser Talaria voir l'écran")
        case .done: return L("C'est bon !")
        }
    }

    private func icon(_ side: CGFloat) -> some View {
        Image(nsImage: Bundle.main.image(forResource: "Talaria") ?? NSWorkspace.shared.icon(forFile: Bundle.main.bundlePath))
            .resizable().interpolation(.high).frame(width: side, height: side).accessibilityHidden(true)
    }
}

/// The app itself, picked up with the mouse as from the Finder.
private struct DragSource: NSViewRepresentable {
    let moving: (Bool) -> Void
    func makeNSView(context: Context) -> Source { Source(moving) }
    func updateNSView(_ view: Source, context: Context) {}

    final class Source: NSView, NSDraggingSource {
        private let moving: (Bool) -> Void
        private var pressed: NSPoint?
        init(_ moving: @escaping (Bool) -> Void) {
            self.moving = moving
            super.init(frame: .zero)
            toolTip = L("Glisse-moi")
        }
        required init?(coder: NSCoder) { nil }
        override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
        override var mouseDownCanMoveWindow: Bool { false }
        override func resetCursorRects() { addCursorRect(bounds, cursor: .openHand) }
        override func mouseDown(with event: NSEvent) { pressed = event.locationInWindow }
        override func mouseUp(with event: NSEvent) { pressed = nil }
        override func mouseDragged(with event: NSEvent) {
            guard let from = pressed, hypot(event.locationInWindow.x - from.x, event.locationInWindow.y - from.y) > 3 else { return }
            pressed = nil
            let app = Bundle.main.bundleURL, item = NSDraggingItem(pasteboardWriter: AccessGuide.payload(app))
            let at = convert(event.locationInWindow, from: nil)
            item.setDraggingFrame(NSRect(x: at.x - 28, y: at.y - 28, width: 56, height: 56), contents: NSWorkspace.shared.icon(forFile: app.path))
            beginDraggingSession(with: [item], event: event, source: self).animatesToStartingPositionsOnCancelOrFail = true
        }
        func draggingSession(_ session: NSDraggingSession, sourceOperationMaskFor context: NSDraggingContext) -> NSDragOperation { [.copy, .link, .generic] }
        func draggingSession(_ session: NSDraggingSession, willBeginAt point: NSPoint) { moving(true) }
        func draggingSession(_ session: NSDraggingSession, endedAt point: NSPoint, operation: NSDragOperation) { moving(false) }
    }
}

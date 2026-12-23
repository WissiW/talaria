import AppKit
import SwiftUI

/// The top of a screen, where Talaria can hang: under the notch when there is one, else under the menu bar. Its sizes are
/// asked from the screen each time: they change with the Mac and with its display setting.
struct TopScreen: Equatable {
    let frame: NSRect
    let visible: NSRect
    /// What the notch and the menu bar take, also while the bar is hidden.
    let band: CGFloat
    let notch: NSRect?

    /// The space between the band and a glass that hangs under it.
    static let gap: CGFloat = 8

    /// `left`, `right`: the menu bar on each side of the notch. `bar`: its height, for when it is hidden.
    init(frame: NSRect, visible: NSRect, safeTop: CGFloat = 0, left: NSRect? = nil, right: NSRect? = nil, bar: CGFloat) {
        self.frame = frame
        self.visible = visible
        let shown = frame.maxY - visible.maxY
        band = max(safeTop, shown > 0 ? shown : bar)
        if safeTop > 0, let left, let right, right.minX > left.maxX {
            notch = NSRect(x: left.maxX, y: frame.maxY - safeTop, width: right.minX - left.maxX, height: safeTop)
        } else {
            notch = nil
        }
    }

    init(_ screen: NSScreen) {
        let shown = screen.frame.maxY - screen.visibleFrame.maxY
        if shown > 0 { Self.lastBar = shown } else if Self.lastBar == nil { Self.lastBar = Self.hiddenBar() }
        self.init(frame: screen.frame, visible: screen.visibleFrame, safeTop: screen.safeAreaInsets.top,
                  left: screen.auxiliaryTopLeftArea, right: screen.auxiliaryTopRightArea, bar: Self.lastBar ?? 0)
    }

    private static var lastBar: CGFloat?
    /// Hidden since the app opened: the height of the menu bar's own window, which is there all the same.
    private static func hiddenBar() -> CGFloat {
        let windows = CGWindowListCopyWindowInfo(.optionAll, kCGNullWindowID) as? [[String: Any]] ?? []
        return windows.filter { $0[kCGWindowLayer as String] as? Int == Int(CGWindowLevelForKey(.mainMenuWindow)) }
            .compactMap { ($0[kCGWindowBounds as String] as? [String: CGFloat])?["Height"] }.filter { $0 < 100 }.max() ?? NSStatusBar.system.thickness
    }

    var middle: CGFloat { notch?.midX ?? frame.midX }

    /// Where a glass of that size hangs: its top is always at the same height.
    func hang(_ size: NSSize) -> NSRect {
        NSRect(x: (middle - size.width / 2).rounded(.down), y: frame.maxY - band - Self.gap - size.height, width: size.width, height: size.height)
    }

    /// The lower half of the sphere, out of the menu bar; out of the screen's edge while the bar is hidden.
    func half(_ size: NSSize) -> NSRect {
        NSRect(x: (middle - size.width / 2).rounded(.down), y: visible.maxY - size.height / 2, width: size.width, height: size.height / 2)
    }

    /// The capsule let go with its sphere there stays at the top.
    func takes(_ sphere: NSPoint) -> Bool {
        abs(sphere.x - middle) <= 110 && sphere.y <= frame.maxY && sphere.y >= frame.maxY - band - 80
    }
}

/// The thread of light around the notch. It turns while Talaria works behind, or when the capsule is brought close enough
/// to stay there; still and pale, it says that the capsule is kept there and does not listen. Clicks go through it.
final class NotchEdge: NSObject {
    static let shared = NotchEdge()
    enum Look { case off, rest, turning }

    var screens: () -> [TopScreen] = { NSScreen.screens.map(TopScreen.init) }
    /// The capsule is being dragged close enough.
    var near = false { didSet { if near != oldValue { update() } } }
    /// Something works behind, on the screen of the notch.
    var working = false { didSet { if working != oldValue { update() } } }
    /// The glasses that are out at the top: they say more than the edge does.
    private var out = Set<ObjectIdentifier>()
    private(set) var panel: NSPanel?

    override init() {
        super.init()
        NotificationCenter.default.addObserver(self, selector: #selector(update), name: NSApplication.didChangeScreenParametersNotification, object: nil)
    }

    func glass(_ glass: AnyObject, out there: Bool) {
        if there { out.insert(ObjectIdentifier(glass)) } else { out.remove(ObjectIdentifier(glass)) }
        update()
    }

    var look: Look {
        if near { return .turning }
        if !out.isEmpty { return .off }
        return working ? .turning : Activity.shared.atTop ? .rest : .off
    }

    /// Main thread.
    @objc func update() {
        let look = look
        guard look != .off, let notch = screens().compactMap(\.notch).first else { panel?.orderOut(nil); return }
        let panel = self.panel ?? build()
        self.panel = panel
        let around = NSRect(x: notch.minX - EdgeView.margin, y: notch.minY - EdgeView.margin, width: notch.width + 2 * EdgeView.margin, height: notch.height + EdgeView.margin)
        panel.contentView = NSHostingView(rootView: EdgeView(turning: look == .turning))
        panel.setFrame(around, display: true)
        panel.orderFrontRegardless()
    }

    private func build() -> NSPanel {
        let panel = NSPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.level = .statusBar  // it runs along the menu bar: above it, and never in the way of the mouse
        panel.ignoresMouseEvents = true
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]  // not over a full screen
        return panel
    }
}

/// The capsule's rainbow, along the notch: sharp on 1.5 points, soft around.
struct EdgeView: View {
    let turning: Bool
    @Environment(\.accessibilityReduceMotion) private var still
    static let margin: CGFloat = 14

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 30, paused: still || !turning)) { time in
            let turn = turning && !still ? (time.date.timeIntervalSinceReferenceDate / 12).truncatingRemainder(dividingBy: 1) : 0.55
            let paint = AngularGradient(colors: Rim.rainbow, center: .center, angle: .degrees(360 * turn))
            ZStack {
                NotchShape(grown: 4).fill(paint).blur(radius: 4).opacity(turning ? 0.75 : 0.25)
                NotchShape(grown: 1.5).fill(paint).opacity(turning ? 0.95 : 0.42)
            }
            // Nothing over the notch itself: a shared screen shows what is drawn there.
            .mask { NotchShape(grown: 0, outside: true).fill(style: FillStyle(eoFill: true)) }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// The notch in its view, that many points larger; or all that is outside it.
private struct NotchShape: Shape {
    let grown: CGFloat
    var outside = false

    func path(in rect: CGRect) -> Path {
        let side = EdgeView.margin - grown
        let box = CGRect(x: side, y: 0, width: rect.width - 2 * side, height: rect.height - side)
        // macOS gives the notch's size, not its corners: 10 points, by eye.
        var path = UnevenRoundedRectangle(bottomLeadingRadius: 10 + grown, bottomTrailingRadius: 10 + grown).path(in: box)
        if outside { path.addRect(rect) }
        return path
    }
}

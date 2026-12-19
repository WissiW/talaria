import AppKit

/// What Talaria draws over the screen: rings, boxes, arrows, and a halo around the cursor while Talaria drives
/// it. Clicks pass through. Words and the countdown before a send are in the capsule (Pill).
final class Overlay {
    private var window: NSWindow?
    private let view = OverlayView()

    func show() {
        DispatchQueue.main.async {
            if self.window == nil {
                guard let screen = NSScreen.screens.first else { return }
                let window = NSWindow(contentRect: screen.frame, styleMask: .borderless, backing: .buffered, defer: false)
                window.isOpaque = false
                window.backgroundColor = .clear
                window.hasShadow = false
                window.ignoresMouseEvents = true
                window.level = .screenSaver
                window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
                window.contentView = self.view
                self.view.frame = NSRect(origin: .zero, size: screen.frame.size)
                self.window = window
            }
            self.window?.orderFrontRegardless()
        }
    }

    func hide() {
        DispatchQueue.main.async {
            self.view.clearAll()
            self.window?.orderOut(nil)
        }
    }

    // All points below are global screen points (top-left origin), as used for the mouse.
    func cursor(_ point: CGPoint?) {
        DispatchQueue.main.async {
            self.cursorMoves += 1
            let mine = self.cursorMoves
            self.view.cursor = point.map(self.view.local)
            guard point != nil else { return }
            // Once the action is done the halo leaves: it used to stay on the page.
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { if self.cursorMoves == mine { self.view.cursor = nil } }
        }
    }
    private var cursorMoves = 0
    func ring(_ point: CGPoint, label: String?, seconds: Double = 4) {
        DispatchQueue.main.async { self.view.add(.ring(self.view.local(point), label), seconds: seconds) }
    }
    func click(_ point: CGPoint) { DispatchQueue.main.async { self.view.add(.pulse(self.view.local(point)), seconds: 0.5) } }
    func draw(shape: String, from: CGPoint, to: CGPoint?, label: String?) {
        DispatchQueue.main.async {
            let a = self.view.local(from)
            let b = to.map(self.view.local)
            switch shape {
            case "box": self.view.add(.box(a, b ?? CGPoint(x: a.x + 120, y: a.y - 40), label), seconds: nil)
            case "arrow": self.view.add(.arrow(a, b ?? CGPoint(x: a.x + 80, y: a.y), label), seconds: nil)
            case "underline": self.view.add(.underline(a, b ?? CGPoint(x: a.x + 120, y: a.y), label), seconds: nil)
            default: self.view.add(.ring(a, label), seconds: nil)
            }
        }
    }
    func clearDrawings() { DispatchQueue.main.async { self.view.clearShapes() } }
}

enum OverlayShape {
    case ring(CGPoint, String?)
    case pulse(CGPoint)
    case box(CGPoint, CGPoint, String?)
    case arrow(CGPoint, CGPoint, String?)
    case underline(CGPoint, CGPoint, String?)
}

final class OverlayView: NSView {
    private var shapes: [(OverlayShape, Date?)] = []
    var cursor: CGPoint? { didSet { needsDisplay = true } }
    private var timer: Timer?
    private let accent = NSColor(calibratedRed: 0.45, green: 0.52, blue: 1.0, alpha: 1)

    override var isFlipped: Bool { false }

    /// Global top-left screen point → this view's bottom-left coordinates (primary screen).
    func local(_ point: CGPoint) -> CGPoint {
        CGPoint(x: point.x, y: bounds.height - point.y)
    }

    func add(_ shape: OverlayShape, seconds: Double?) {
        shapes.append((shape, seconds.map { Date().addingTimeInterval($0) }))
        startTimer()
        needsDisplay = true
    }

    func clearShapes() {
        shapes.removeAll()
        needsDisplay = true
    }

    func clearAll() {
        shapes.removeAll()
        cursor = nil
        needsDisplay = true
    }

    private func startTimer() {
        guard timer == nil else { return }
        timer = Timer.scheduledTimer(withTimeInterval: 1.0 / 30.0, repeats: true) { [weak self] _ in
            guard let self else { return }
            let now = Date()
            self.shapes.removeAll { $0.1.map { $0 < now } ?? false }
            if self.shapes.isEmpty {
                self.timer?.invalidate()
                self.timer = nil
            }
            self.needsDisplay = true
        }
    }

    override func draw(_ dirtyRect: NSRect) {
        NSColor.clear.setFill()
        dirtyRect.fill()
        let phase = CGFloat(Date().timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 1.2) / 1.2)
        for (shape, _) in shapes {
            switch shape {
            case .ring(let p, let label):
                ringPath(p, radius: 26 + 6 * sin(phase * .pi * 2)).stroke()
                if let label { text(label, at: CGPoint(x: p.x + 34, y: p.y - 10)) }
            case .pulse(let p):
                accent.withAlphaComponent(0.35).setFill()
                NSBezierPath(ovalIn: NSRect(x: p.x - 18, y: p.y - 18, width: 36, height: 36)).fill()
            case .box(let a, let b, let label):
                accent.setStroke()
                let rect = NSRect(x: min(a.x, b.x), y: min(a.y, b.y), width: abs(b.x - a.x), height: abs(b.y - a.y))
                let path = NSBezierPath(roundedRect: rect.insetBy(dx: -4, dy: -4), xRadius: 8, yRadius: 8)
                path.lineWidth = 4
                path.stroke()
                if let label { text(label, at: CGPoint(x: rect.minX, y: rect.maxY + 10)) }
            case .arrow(let a, let b, let label):
                arrow(from: a, to: b)
                if let label { text(label, at: CGPoint(x: a.x, y: a.y + 10)) }
            case .underline(let a, let b, let label):
                accent.setStroke()
                let path = NSBezierPath()
                path.move(to: CGPoint(x: a.x, y: a.y - 4))
                path.line(to: CGPoint(x: b.x, y: a.y - 4))
                path.lineWidth = 5
                path.lineCapStyle = .round
                path.stroke()
                if let label { text(label, at: CGPoint(x: a.x, y: a.y - 34)) }
            }
        }
        if let cursor {
            accent.withAlphaComponent(0.28).setFill()
            NSBezierPath(ovalIn: NSRect(x: cursor.x - 22, y: cursor.y - 22, width: 44, height: 44)).fill()
            accent.setStroke()
            let halo = NSBezierPath(ovalIn: NSRect(x: cursor.x - 22, y: cursor.y - 22, width: 44, height: 44))
            halo.lineWidth = 2
            halo.stroke()
        }
    }

    private func ringPath(_ p: CGPoint, radius: CGFloat) -> NSBezierPath {
        accent.setStroke()
        let path = NSBezierPath(ovalIn: NSRect(x: p.x - radius, y: p.y - radius, width: radius * 2, height: radius * 2))
        path.lineWidth = 4
        return path
    }

    private func arrow(from a: CGPoint, to b: CGPoint) {
        accent.setStroke()
        accent.setFill()
        let path = NSBezierPath()
        path.move(to: a)
        path.line(to: b)
        path.lineWidth = 5
        path.lineCapStyle = .round
        path.stroke()
        let angle = atan2(b.y - a.y, b.x - a.x)
        let head = NSBezierPath()
        head.move(to: b)
        head.line(to: CGPoint(x: b.x - 18 * cos(angle - .pi / 7), y: b.y - 18 * sin(angle - .pi / 7)))
        head.line(to: CGPoint(x: b.x - 18 * cos(angle + .pi / 7), y: b.y - 18 * sin(angle + .pi / 7)))
        head.close()
        head.fill()
    }

    private func text(_ string: String, at point: CGPoint) {
        let attributes: [NSAttributedString.Key: Any] = [
            .font: NSFont.systemFont(ofSize: 15, weight: .semibold), .foregroundColor: NSColor.white,
        ]
        let size = (string as NSString).size(withAttributes: attributes)
        let rect = NSRect(x: point.x - 8, y: point.y - 5, width: size.width + 16, height: size.height + 10)
        accent.withAlphaComponent(0.92).setFill()
        NSBezierPath(roundedRect: rect, xRadius: 8, yRadius: 8).fill()
        (string as NSString).draw(at: CGPoint(x: point.x, y: point.y), withAttributes: attributes)
    }
}

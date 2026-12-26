import AppKit
import SwiftUI  // Wing.feathers, the sphere's own wing

/// What Talaria draws over the screen: rings, boxes, arrows, and a halo around the cursor while Talaria drives
/// it. Clicks pass through. Words, questions and countdowns are in the capsule (Pill).
final class Overlay {
    private var window: NSWindow?
    private var view = OverlayView()
    /// The screen it covers, when it is not the main one.
    private(set) var target: NSRect?
    private var screen: NSRect? { target ?? NSScreen.screens.first?.frame }

    func show(unseen: Bool = Pill.unseen) {
        DispatchQueue.main.async {
            self.build()
            self.fit()
            if !unseen { self.window?.orderFrontRegardless() }
        }
    }

    /// Another screen than the main one, whose top left corner is there in points of the mouse. Main thread.
    func cover(_ screen: NSRect, corner: CGPoint) {
        target = screen
        view.corner = corner
    }

    private func build() {
        guard window == nil, let screen else { return }
        let window = NSWindow(contentRect: screen, styleMask: .borderless, backing: .buffered, defer: false)
        window.isOpaque = false
        window.backgroundColor = .clear
        window.hasShadow = false
        window.ignoresMouseEvents = true
        window.level = .screenSaver
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        window.contentView = view
        view.frame = NSRect(origin: .zero, size: screen.size)
        self.window = window
    }

    /// As large as the screen is now: it may have been changed for another since. Main thread.
    func fit() {
        guard let window, let screen, window.frame != screen else { return }
        window.setFrame(screen, display: false)
        view.clearShapes()  // what they showed is elsewhere now
    }

    /// All of it once more, in the colour of now. Main thread.
    func redraw() { view.needsDisplay = true }

    /// Self-test: the window, never shown, left at the size of another screen.
    func testLeave(at frame: NSRect) { build(); window?.setFrame(frame, display: false) }
    var testFrames: [NSRect] { [window?.frame, view.frame].compactMap { $0 } }
    func testDraw(in view: OverlayView) { self.view = view }
    var testShapes: [OverlayShape] { view.shapes.map(\.0) }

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
            // Talaria's mark stays with the arrow while it works, then fades out.
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.8) { if self.cursorMoves == mine { self.view.cursor = nil } }
        }
    }
    private var cursorMoves = 0
    func ring(_ point: CGPoint, label: String?, seconds: Double = 4) {
        DispatchQueue.main.async { self.view.add(.ring(self.view.local(point), label), seconds: seconds) }
    }
    /// A frame around the whole of a control, for a room to see.
    func mark(_ frame: CGRect, label: String?, seconds: Double) {
        DispatchQueue.main.async { self.view.add(.mark(self.view.local(frame), label), seconds: seconds) }
    }
    /// The ripple of a click, once the arrow has glided there (`after`: the glide's length).
    func click(_ point: CGPoint, after: Double = 0) {
        DispatchQueue.main.asyncAfter(deadline: .now() + after) {
            self.view.add(.pulse(self.view.local(point), Date()), seconds: 0.6)
        }
    }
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
    case pulse(CGPoint, Date)
    case box(CGPoint, CGPoint, String?)
    case mark(CGRect, String?)
    case arrow(CGPoint, CGPoint, String?)
    case underline(CGPoint, CGPoint, String?)
}

class OverlayView: NSView {
    private(set) var shapes: [(OverlayShape, Date?)] = []
    /// Where Talaria holds the arrow; each move leaves a short trail. nil: Talaria's mark fades away.
    var cursor: CGPoint? {
        didSet {
            if let cursor { trail.append((cursor, clock())); shown = clock() }
            startTimer()
            redraw()
        }
    }
    private var trail: [(CGPoint, Date)] = []
    private var shown = Date.distantPast       // last time the mark was set; it fades out after
    private var fadeFrom: CGPoint?             // where it fades out
    private var timer: Timer?
    private var drawn = NSRect.null            // where what moves was last drawn
    /// The self-test puts its own.
    var clock: () -> Date = { Date() }
    /// Talaria's colour, as the sphere has it (glass, sky, ice); the blue it always had when none is chosen.
    private var tones: (glass: NSColor, sky: NSColor, ice: NSColor, deep: NSColor) {
        func ns(_ c: Orb.RGB) -> NSColor { NSColor(calibratedRed: c.r, green: c.g, blue: c.b, alpha: 1) }
        if let own = Orb.palette(Activity.shared.brain["color"] as? String ?? "") { return (ns(own[1]), ns(own[2]), ns(own[3]), ns(own[0])) }
        return (NSColor(calibratedRed: 0.13, green: 0.33, blue: 0.86, alpha: 1), NSColor(calibratedRed: 0.42, green: 0.69, blue: 1, alpha: 1),
                NSColor(calibratedRed: 0.90, green: 0.95, blue: 1, alpha: 1), NSColor(calibratedRed: 0.03, green: 0.07, blue: 0.30, alpha: 1))
    }
    private var accent: NSColor { tones.sky }

    override var isFlipped: Bool { false }

    /// Where the top left corner of its screen is, in global points: zero on the primary one.
    var corner = CGPoint.zero

    /// Global top-left screen point → this view's bottom-left coordinates.
    func local(_ point: CGPoint) -> CGPoint {
        CGPoint(x: point.x - corner.x, y: bounds.height - (point.y - corner.y))
    }
    func local(_ frame: CGRect) -> CGRect {
        CGRect(origin: local(CGPoint(x: frame.minX, y: frame.maxY)), size: frame.size)
    }

    func add(_ shape: OverlayShape, seconds: Double?) {
        shapes.append((shape, seconds.map { clock().addingTimeInterval($0) }))
        startTimer()
        needsDisplay = true
    }

    func clearShapes() {
        shapes.removeAll()
        needsDisplay = true
    }

    func clearAll() {
        shapes.removeAll()
        trail.removeAll()
        fadeFrom = nil
        cursor = nil
        needsDisplay = true
    }

    private func startTimer() {
        guard timer == nil else { return }
        timer = Timer.scheduledTimer(withTimeInterval: 1.0 / 60.0, repeats: true) { [weak self] _ in self?.tick() }
    }

    func tick() {
        let now = clock(), count = shapes.count
        shapes.removeAll { $0.1.map { $0 < now } ?? false }
        if shapes.count != count { needsDisplay = true }
        trail.removeAll { now.timeIntervalSince($0.1) > Self.trailSeconds }
        redraw()
        // A box or an arrow stays as drawn, for hours if need be: nothing left to do, unless it is to go away by itself.
        let fading = cursor == nil && now.timeIntervalSince(shown) < Self.fadeSeconds + 1.8
        if trail.isEmpty && cursor == nil && !fading && edges.isNull && !shapes.contains(where: { $0.1 != nil || Self.moves($0.0) != nil }) {
            timer?.invalidate()
            timer = nil
        }
    }

    /// Only the corner where something moves: the whole screen, 60 times a second, is work for nothing.
    private func redraw() {
        let step = Self.step(clock()), area = moving
        let both = area.union(drawn).union(step == turned ? .null : edges)
        (drawn, turned) = (area, step)
        if !both.isNull { setNeedsDisplay(both) }
    }

    /// The mark with its trail (or where it fades out), the rings, a click's ripples.
    private var moving: NSRect {
        var area = shapes.reduce(NSRect.null) { $0.union(Self.moves($1.0) ?? .null) }
        for (point, _) in trail { area = area.union(Self.around(point, 8)) }
        if let mark = cursor ?? fadeFrom { area = area.union(Self.around(mark, 64)) }
        return area.isNull ? area : area.integral
    }

    /// The edges around controls turn slowly: thirty times a second is enough.
    private var edges: NSRect {
        guard !Self.still else { return .null }
        let area = shapes.reduce(NSRect.null) { if case .mark(let rect, _) = $1.0 { return $0.union(rect.insetBy(dx: -16, dy: -16)) }; return $0 }
        return area.isNull ? area : area.integral
    }
    private var turned = 0
    private static func step(_ now: Date) -> Int { Int(now.timeIntervalSinceReferenceDate * 30) }
    private static var still: Bool { NSWorkspace.shared.accessibilityDisplayShouldReduceMotion }

    private static func moves(_ shape: OverlayShape) -> NSRect? {
        switch shape {
        case .ring(let point, _), .pulse(let point, _): return around(point, 42)
        default: return nil
        }
    }

    private static func around(_ point: CGPoint, _ reach: CGFloat) -> NSRect {
        NSRect(x: point.x - reach, y: point.y - reach, width: reach * 2, height: reach * 2)
    }

    private static let trailSeconds = 0.38
    private static let fadeSeconds = 0.35

    /// Talaria's mark on the arrow it drives: a comet trail in its colour, a soft glow, and its small winged sphere
    /// riding beside the arrow's tip. Recognisable at a glance, in a video as on the desk.
    private func drawMark(at point: CGPoint, alpha: CGFloat) {
        let (glass, sky, ice, deep) = tones
        let now = clock()
        // trail: one continuous comet, thicker and brighter near the tip
        let points = trail.map { (p: $0.0, left: CGFloat(1 - now.timeIntervalSince($0.1) / Self.trailSeconds)) }
        if points.count > 1 {
            for i in 1..<points.count {
                let (a, b) = (points[i - 1], points[i])
                guard b.left > 0 else { continue }
                let segment = NSBezierPath()
                segment.move(to: a.p)
                segment.line(to: b.p)
                segment.lineCapStyle = .butt  // round caps overlap and show as beads
                segment.lineWidth = 2 + 10 * b.left * b.left
                sky.withAlphaComponent(0.6 * b.left * alpha).setStroke()
                segment.stroke()
            }
            if let head = points.last, head.left > 0 {  // a round head for the comet
                let r = (2 + 10 * head.left * head.left) / 2
                sky.withAlphaComponent(0.6 * head.left * alpha).setFill()
                NSBezierPath(ovalIn: NSRect(x: head.p.x - r, y: head.p.y - r, width: r * 2, height: r * 2)).fill()
            }
        }
        // glow around the tip
        if let glow = NSGradient(colors: [sky.withAlphaComponent(0.42 * alpha), sky.withAlphaComponent(0.14 * alpha), sky.withAlphaComponent(0)],
                                 atLocations: [0, 0.45, 1], colorSpace: .deviceRGB) {
            glow.draw(in: NSBezierPath(ovalIn: NSRect(x: point.x - 30, y: point.y - 30, width: 60, height: 60)), relativeCenterPosition: .zero)
        }
        // Talaria's sphere itself, small, below right of the tip (the arrow points up left): the capsule's glass ball
        // with its wing (Wing.feathers, the same three feathers), its shine and its rim.
        let c = CGPoint(x: point.x + 24, y: point.y - 26)
        let radius: CGFloat = 14
        let ball = NSBezierPath(ovalIn: NSRect(x: c.x - radius, y: c.y - radius, width: radius * 2, height: radius * 2))
        NSGraphicsContext.saveGraphicsState()
        let shadow = NSShadow()
        shadow.shadowColor = glass.withAlphaComponent(0.8 * alpha)
        shadow.shadowBlurRadius = 12
        shadow.set()
        deep.withAlphaComponent(alpha).setFill()
        ball.fill()
        NSGraphicsContext.restoreGraphicsState()
        NSGraphicsContext.saveGraphicsState()
        ball.addClip()
        // the glass: lighter at the top left, deep at the bottom (as in Orb)
        NSGradient(colors: [glass.blended(withFraction: 0.25, of: sky) ?? glass, glass.blended(withFraction: 0.45, of: deep) ?? glass, deep]
            .map { $0.withAlphaComponent(alpha) })?.draw(in: ball, angle: -70)
        if let cg = NSGraphicsContext.current?.cgContext {
            // the feathers, in the capsule's coordinates (y down, 24-unit wing centred on 12.4, 12.6)
            // the feathers beat as on the capsule's sphere while Talaria works, each turning around the wing's root
            let scale = radius / 15.6
            let root = CGPoint(x: c.x - 0.5 * radius, y: c.y - 0.42 * radius)
            let t = now.timeIntervalSinceReferenceDate
            for (index, feather) in Wing.feathers.enumerated() {
                let beat = CGFloat(0.16 * sin(t * 7 + Double(index) * 1.2))
                var place = CGAffineTransform(translationX: root.x, y: root.y).rotated(by: beat)
                    .translatedBy(x: c.x - root.x, y: c.y - root.y).scaledBy(x: scale, y: -scale).translatedBy(x: -12.4, y: -12.6)
                guard let shape = feather.cgPath.copy(using: &place) else { continue }
                cg.saveGState()
                cg.addPath(shape)
                cg.clip()
                let light = [sky.blended(withFraction: 0.25, of: ice) ?? sky, ice].map { $0.withAlphaComponent(alpha).cgColor } as CFArray
                if let wash = CGGradient(colorsSpace: CGColorSpaceCreateDeviceRGB(), colors: light, locations: [0, 1]) {
                    cg.drawLinearGradient(wash, start: CGPoint(x: c.x - radius * 0.6, y: c.y - radius * 0.5),
                                          end: CGPoint(x: c.x + radius * 0.35, y: c.y + radius * 0.5), options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
                }
                cg.restoreGState()
            }
        }
        // the shine at the top left
        let shine = CGPoint(x: c.x - radius * 0.42, y: c.y + radius * 0.62)
        NSGradient(colors: [NSColor.white.withAlphaComponent(0.42 * alpha), NSColor.white.withAlphaComponent(0)])?
            .draw(in: NSBezierPath(ovalIn: NSRect(x: shine.x - radius * 0.34, y: shine.y - radius * 0.34, width: radius * 0.68, height: radius * 0.68)),
                  relativeCenterPosition: .zero)
        NSGraphicsContext.restoreGraphicsState()
        NSColor.white.withAlphaComponent(0.45 * alpha).setStroke()
        ball.lineWidth = 1
        ball.stroke()
    }

    override func draw(_ dirtyRect: NSRect) {
        NSColor.clear.setFill()
        dirtyRect.fill(using: .copy)  // what was there goes, even when only a corner is drawn again
        let phase = CGFloat(clock().timeIntervalSinceReferenceDate.truncatingRemainder(dividingBy: 1.2) / 1.2)
        for (shape, _) in shapes {
            switch shape {
            case .ring(let p, let label):
                ringPath(p, radius: 26 + 6 * sin(phase * .pi * 2)).stroke()
                if let label { text(label, at: CGPoint(x: p.x + 34, y: p.y - 10)) }
            case .pulse(let p, let at):  // two ripples in Talaria's colour, the second a beat behind
                let age = clock().timeIntervalSince(at)
                for delay in [0.0, 0.12] {
                    let t = CGFloat(max(0, min(1, (age - delay) / 0.45)))
                    guard t > 0, t < 1 else { continue }
                    let r = 8 + 30 * (1 - (1 - t) * (1 - t))
                    accent.withAlphaComponent(0.9 * (1 - t)).setStroke()
                    let ripple = NSBezierPath(ovalIn: NSRect(x: p.x - r, y: p.y - r, width: r * 2, height: r * 2))
                    ripple.lineWidth = 3 * (1 - t) + 1
                    ripple.stroke()
                }
            case .box(let a, let b, let label):
                accent.setStroke()
                let rect = NSRect(x: min(a.x, b.x), y: min(a.y, b.y), width: abs(b.x - a.x), height: abs(b.y - a.y))
                let path = NSBezierPath(roundedRect: rect.insetBy(dx: -4, dy: -4), xRadius: 8, yRadius: 8)
                path.lineWidth = 4
                path.stroke()
                if let label { text(label, at: CGPoint(x: rect.minX, y: rect.maxY + 10)) }
            case .mark(let rect, let label):
                mark(rect, label)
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
            fadeFrom = cursor
            drawMark(at: cursor, alpha: 1)
        } else if let from = fadeFrom {
            let gone = clock().timeIntervalSince(shown) - 1.8
            let alpha = CGFloat(1 - gone / Self.fadeSeconds)
            if gone >= 0, alpha > 0 { drawMark(at: from, alpha: alpha) } else if gone >= 0 { fadeFrom = nil }
        }
    }

    private func ringPath(_ p: CGPoint, radius: CGFloat) -> NSBezierPath {
        accent.setStroke()
        let path = NSBezierPath(ovalIn: NSRect(x: p.x - radius, y: p.y - radius, width: radius * 2, height: radius * 2))
        path.lineWidth = 4
        return path
    }

    private static let words: [NSAttributedString.Key: Any] = {
        let line = NSMutableParagraphStyle()
        line.lineBreakMode = .byTruncatingTail
        return [.font: NSFont.systemFont(ofSize: 15, weight: .semibold), .foregroundColor: NSColor.white, .paragraphStyle: line]
    }()

    /// The frame of a control and the plate of its name, both whole on the screen: the name goes above when there is no room below.
    static func places(_ rect: CGRect, _ label: String?, in screen: NSRect) -> (frame: NSRect, plate: NSRect?) {
        let edge = screen.insetBy(dx: 5, dy: 5)   // half of its glow
        let around = rect.insetBy(dx: -4, dy: -4).intersection(edge), frame = around.isNull ? edge : around
        guard let label, !label.isEmpty else { return (frame, nil) }
        let words = (label as NSString).size(withAttributes: words), width = min(ceil(words.width) + 20, edge.width), height = ceil(words.height) + 10
        let below = frame.minY - 10 - height, above = frame.maxY + 10
        let y = below >= edge.minY ? below : min(above, edge.maxY - height)
        return (frame, NSRect(x: max(edge.minX, min(frame.midX - width / 2, edge.maxX - width)), y: y, width: width, height: height))
    }

    private func mark(_ rect: CGRect, _ label: String?) {
        let (frame, plate) = Self.places(rect, label, in: bounds)
        if let drawing = NSGraphicsContext.current?.cgContext { edge(frame, drawing) }
        guard let label, let plate else { return }
        NSColor(calibratedWhite: 0.07, alpha: 0.92).setFill()
        NSBezierPath(roundedRect: plate, xRadius: 8, yRadius: 8).fill()
        (label as NSString).draw(in: plate.insetBy(dx: 10, dy: 5), withAttributes: Self.words)
    }

    private static let rainbow = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB), colors: Rim.rainbow.map { NSColor($0).cgColor } as CFArray, locations: nil)

    /// The edge of the capsule (Rim) around a control: thin, a little light around, and a light shadow to be seen on a white page.
    private func edge(_ frame: NSRect, _ drawing: CGContext) {
        guard let rainbow = Self.rainbow else { return }
        let path = CGPath(roundedRect: frame, cornerWidth: min(9, frame.width / 2), cornerHeight: min(9, frame.height / 2), transform: nil)
        let turn = Self.still ? 0.55 : (Double(Self.step(clock())) / 30 / 12).truncatingRemainder(dividingBy: 1)
        for (width, alpha) in [(10.0, 0.05), (7, 0.07), (4.5, 0.10)] {
            drawing.addPath(path)
            drawing.setLineWidth(width)
            drawing.setStrokeColor(CGColor(gray: 0, alpha: alpha))
            drawing.strokePath()
        }
        for (width, alpha) in [(10.0, 0.08), (7, 0.14), (4.5, 0.28), (2, 1)] {
            drawing.saveGState()
            drawing.setAlpha(alpha)
            drawing.addPath(path)
            drawing.setLineWidth(width)
            drawing.replacePathWithStrokedPath()
            drawing.clip()
            CGContextDrawConicGradient(drawing, rainbow, CGPoint(x: frame.midX, y: frame.midY), -2 * .pi * turn)   // clockwise, as the capsule's
            drawing.restoreGState()
        }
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

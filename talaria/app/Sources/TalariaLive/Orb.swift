import SwiftUI

/// Talaria's presence: its wing, held in a glass sphere. The feathers beat a little, more with your voice and with its
/// own; a ring turns while it works, and the glass turns to copper when it is about to act. Same as in the Hermes page.
struct Orb: View {
    @ObservedObject var activity: Activity
    @Environment(\.accessibilityReduceMotion) private var still
    @State private var motion = Motion()

    /// Moves forward at a speed that follows the mode, so that changing mode never makes the lights jump.
    final class Motion {
        var phase = 0.0, energy = 0.0, warm = 0.0, grey = 0.0
        private var last = 0.0
        func step(_ now: Double, speed: Double, energy target: Double, warm hot: Bool, grey dull: Bool, still: Bool) {
            if last == 0 || still { warm = hot ? 1 : 0; grey = dull ? 1 : 0 }
            let elapsed = last == 0 ? 0 : min(0.1, now - last)
            last = now
            phase += elapsed * speed
            energy += (target - energy) * min(1, elapsed * (target > energy ? 16 : 6))
            warm += ((hot ? 1 : 0) - warm) * min(1, elapsed * 7)
            grey += ((dull ? 1 : 0) - grey) * min(1, elapsed * 5)
        }
    }

    struct RGB {
        var r, g, b: Double
        init(_ r: Double, _ g: Double, _ b: Double) { self.r = r; self.g = g; self.b = b }
        func mix(_ other: RGB, _ part: Double) -> RGB { RGB(r + (other.r - r) * part, g + (other.g - g) * part, b + (other.b - b) * part) }
        func color(_ alpha: Double = 1) -> Color { Color(red: r, green: g, blue: b, opacity: alpha) }
    }

    /// The colour chosen on the Hermes page (#rrggbb), as the page builds its own sphere from it: deep, glass, sky
    /// and ice, the same hue at four lightnesses. Nothing chosen: the blue it always had.
    static func palette(_ hex: String) -> [RGB]? {
        guard hex.count == 7, hex.hasPrefix("#"), let value = Int(hex.dropFirst(), radix: 16) else { return nil }
        let r = Double((value >> 16) & 255) / 255, g = Double((value >> 8) & 255) / 255, b = Double(value & 255) / 255
        let top = max(r, g, b), span = top - min(r, g, b), light = top - span / 2
        var angle = span == 0 ? 0 : top == r ? (g - b) / span : top == g ? (b - r) / span + 2 : (r - g) / span + 4
        angle = (angle * 60).truncatingRemainder(dividingBy: 360)
        let s = span == 0 ? 0 : min(1, span / max(0.0001, 1 - abs(2 * light - 1)) * 1.4)
        func hsl(_ h: Double, _ sat: Double, _ l: Double) -> RGB {
            let a = sat * min(l, 1 - l)
            func f(_ n: Double) -> Double {
                let k = ((n + h / 30).truncatingRemainder(dividingBy: 12) + 12).truncatingRemainder(dividingBy: 12)
                return l - a * max(-1, min(k - 3, 9 - k, 1))
            }
            return RGB(f(0), f(8), f(4))
        }
        return [hsl(angle + 4, 0.77 * s, 0.15), hsl(angle, 0.72 * s, 0.47), hsl(angle - 14, s, 0.7), hsl(angle - 14, s, 0.93)]
    }

    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 60, paused: still || activity.phase == .idle)) { time in
            Canvas { context, size in draw(&context, size, time.date.timeIntervalSinceReferenceDate) }
                .padding(-Orb.margin)  // room for the waves, up to the capsule's edge
        }
        .accessibilityHidden(true)
    }

    private static let margin = 6.0

    private func draw(_ context: inout GraphicsContext, _ size: CGSize, _ now: Double) {
        let mode = activity.mode
        let working = mode == .acting || mode == .connecting || mode == .behind
        let level = mode == .listening ? activity.micLevel : mode == .speaking ? activity.voiceLevel : 0
        let speed = working ? 2.0 : mode == .speaking ? 1.7 : mode == .listening ? 1.05 : 0.6
        motion.step(now, speed: speed, energy: min(1, level * 5), warm: mode == .confirm || mode == .error,
                    grey: mode == .muted || mode == .paused || mode == .idle || mode == .behind, still: still)  // less motion: the clock stands, the colour changes at once
        let t = motion.phase, energy = motion.energy
        func tone(_ cool: RGB, _ hot: RGB) -> RGB {
            let c = cool.mix(hot, motion.warm)
            let grey = c.r * 0.3 + c.g * 0.5 + c.b * 0.2
            return c.mix(RGB(grey, grey, grey * 1.04), motion.grey * 0.92)
        }
        let own = Self.palette(activity.brain["color"] as? String ?? "")
        let deep = tone(own?[0] ?? RGB(0.03, 0.07, 0.30), RGB(0.26, 0.07, 0.03))
        let glass = tone(own?[1] ?? RGB(0.13, 0.33, 0.86), RGB(0.74, 0.29, 0.13))
        let sky = tone(own?[2] ?? RGB(0.42, 0.69, 1.00), RGB(1.00, 0.63, 0.43))
        let ice = tone(own?[3] ?? RGB(0.90, 0.95, 1.00), RGB(1.00, 0.93, 0.87))

        let middle = CGPoint(x: size.width / 2, y: size.height / 2)
        let reach = size.width / 2 - Orb.margin
        let radius = reach * (0.80 + 0.035 * sin(t * 1.7) + energy * 0.13)
        func disc(_ centre: CGPoint, _ r: Double) -> Path { Path(ellipseIn: CGRect(x: centre.x - r, y: centre.y - r, width: r * 2, height: r * 2)) }
        func at(_ x: Double, _ y: Double) -> CGPoint { CGPoint(x: middle.x + x * radius, y: middle.y + y * radius) }
        let ball = disc(middle, radius)

        let glow = reach + Orb.margin * (0.5 + 0.5 * energy)
        context.fill(disc(middle, glow), with: .radialGradient(Gradient(colors: [glass.color(0.6 + 0.2 * sin(t * 1.7) + energy * 0.2), glass.color(0)]),
                                                              center: middle, startRadius: radius * 0.92, endRadius: glow))
        // Waves leave the sphere with a voice, yours or its own.
        if energy > 0.04 {
            for index in 0..<2 {
                let part = (now * 0.9 + Double(index) * 0.5).truncatingRemainder(dividingBy: 1)
                context.stroke(disc(middle, radius + (reach + Orb.margin - 1 - radius) * part),
                               with: .color(sky.color(min(1, energy * 1.6) * 0.8 * (1 - part))), lineWidth: 1.4)
            }
        }
        context.drawLayer { inside in
            inside.clip(to: ball)
            inside.fill(ball, with: .linearGradient(Gradient(colors: [glass.mix(sky, 0.25).color(), glass.mix(deep, 0.45).color(), deep.color()]),
                                                    startPoint: at(-0.35, -1), endPoint: at(0.3, 1)))
            // A slow light inside the glass.
            let drift = at(0.55 * cos(t * 0.9), 0.25 + 0.4 * sin(t * 1.2))
            inside.fill(ball, with: .radialGradient(Gradient(colors: [glass.mix(sky, 0.35).color(0.55), glass.color(0)]), center: drift, startRadius: 0, endRadius: radius * 0.9))

            for (index, feather) in Wing.feathers.enumerated() {
                // Each feather turns around the root of the wing.
                let beat = -0.16 * sin(t * 1.7 + Double(index) * 0.8) * (0.8 + energy * 1.2)
                let scale = radius / 15.6
                let root = at(-0.5, 0.42)
                let place = CGAffineTransform(translationX: root.x, y: root.y).rotated(by: beat)
                    .translatedBy(x: middle.x - root.x, y: middle.y - root.y).scaledBy(x: scale, y: scale).translatedBy(x: -12.4, y: -12.6)
                let shape = feather.applying(place)
                inside.fill(shape.applying(CGAffineTransform(translationX: radius * 0.04, y: radius * 0.07)), with: .color(deep.color(0.5)))
                inside.fill(shape, with: .linearGradient(Gradient(colors: [sky.mix(ice, 0.25).color(), ice.color()]), startPoint: at(-0.6, 0.5), endPoint: at(0.35, -0.5)))
            }

            // The glass itself: its edge catches the light, with a soft reflection at the top left.
            inside.blendMode = .plusLighter
            inside.fill(ball, with: .radialGradient(Gradient(stops: [.init(color: .clear, location: 0.74), .init(color: sky.color(0.42), location: 1)]),
                                                    center: at(0.04, 0.10), startRadius: 0, endRadius: radius * 1.04))
            inside.stroke(ball, with: .linearGradient(Gradient(colors: [.white.opacity(0.6), .white.opacity(0.06), .white.opacity(0.18)]),
                                                      startPoint: at(-0.3, -1), endPoint: at(0.3, 1)), lineWidth: max(1, radius * 0.05))
            let shine = at(-0.42, -0.62)
            inside.fill(disc(shine, radius * 0.34), with: .radialGradient(Gradient(colors: [.white.opacity(0.42), .white.opacity(0)]),
                                                                         center: shine, startRadius: 0, endRadius: radius * 0.34))
        }

        let line = StrokeStyle(lineWidth: 1.8, lineCap: .round)
        if working {
            var arc = Path()
            arc.addArc(center: middle, radius: reach - 1, startAngle: .radians(now * 3.3), endAngle: .radians(now * 3.3 + 1.5), clockwise: false)
            context.stroke(arc, with: .color(ice.color(0.95)), style: line)
        }
        if let countdown = activity.countdown, countdown.total > 0 {
            var arc = Path()
            let part = Double(countdown.left) / Double(countdown.total)
            arc.addArc(center: middle, radius: reach - 1, startAngle: .degrees(-90), endAngle: .degrees(-90 + 360 * part), clockwise: false)
            context.stroke(arc, with: .color(ice.color()), style: line)
        }
    }
}

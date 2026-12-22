// Draws Talaria Live's icon: its wing under blue glass, edged with the capsule's rainbow.
// Run on a Mac, only when the drawing changes: xcrun swiftc scripts/icon.swift -o /tmp/icon && /tmp/icon talaria/app/Talaria.icns
import AppKit
import SwiftUI

typealias XY = (Double, Double)
/// The three feathers of `Wing` (Pill.swift), in a 24-point square.
func feather(_ a: XY, _ b: XY, _ c: XY, _ d: XY, _ e: XY, _ f: XY) -> Path {
    func p(_ xy: XY) -> CGPoint { CGPoint(x: xy.0, y: xy.1) }
    var path = Path()
    path.move(to: p(a))
    path.addCurve(to: p(d), control1: p(b), control2: p(c))
    path.addCurve(to: p(a), control1: p(e), control2: p(f))
    path.closeSubpath()
    return path
}
let feathers = [feather((3.5, 18.5), (3.5, 9.5), (10.5, 3.5), (21.5, 2.5), (20.8, 9.5), (14, 14.2)),
                feather((6.8, 19), (11.5, 17.2), (16.5, 14.8), (20.3, 10.8), (20, 15.8), (14.5, 19.4)),
                feather((9.8, 21), (13.5, 20.9), (16.8, 19.8), (19, 17.2), (17.9, 21.4), (13.6, 22.8))]
let deep = Color(red: 0.03, green: 0.07, blue: 0.30), sky = Color(red: 0.42, green: 0.69, blue: 1), ice = Color(red: 0.90, green: 0.95, blue: 1)
let rainbow = [Color(red: 1, green: 0.45, blue: 0.60), Color(red: 1, green: 0.72, blue: 0.42), Color(red: 0.98, green: 0.93, blue: 0.52),
               Color(red: 0.45, green: 0.93, blue: 0.68), Color(red: 0.38, green: 0.78, blue: 1), Color(red: 0.68, green: 0.55, blue: 1),
               Color(red: 1, green: 0.45, blue: 0.60)]

struct Icon: View {
    var body: some View {
        Canvas { context, _ in
            // Apple's grid: a tile of 824 in a picture of 1024.
            let tile = Path(roundedRect: CGRect(x: 100, y: 100, width: 824, height: 824), cornerRadius: 185, style: .continuous)
            context.drawLayer { $0.addFilter(.shadow(color: .black.opacity(0.32), radius: 12, x: 0, y: 11)); $0.fill(tile, with: .color(deep)) }
            context.drawLayer { glass in
                glass.clip(to: tile)
                glass.fill(tile, with: .linearGradient(Gradient(colors: [Color(red: 0.24, green: 0.47, blue: 0.95), Color(red: 0.10, green: 0.23, blue: 0.66), deep]),
                                                       startPoint: CGPoint(x: 330, y: 100), endPoint: CGPoint(x: 650, y: 924)))
                glass.fill(tile, with: .radialGradient(Gradient(colors: [sky.opacity(0.42), .clear]), center: CGPoint(x: 730, y: 700), startRadius: 0, endRadius: 420))
                let scale = 27.5, middle = CGPoint(x: 503, y: 523)
                for feather in feathers {
                    let shape = feather.applying(CGAffineTransform(translationX: middle.x, y: middle.y).scaledBy(x: scale, y: scale).translatedBy(x: -12.4, y: -12.6))
                    glass.fill(shape.applying(CGAffineTransform(translationX: 14, y: 26)), with: .color(deep.opacity(0.5)))
                    glass.fill(shape, with: .linearGradient(Gradient(colors: [Color(red: 0.62, green: 0.80, blue: 1), ice, .white]),
                                                            startPoint: CGPoint(x: middle.x - 9 * scale, y: middle.y + 9 * scale),
                                                            endPoint: CGPoint(x: middle.x + 7 * scale, y: middle.y - 9 * scale)))
                }
                glass.blendMode = .plusLighter
                glass.fill(tile, with: .radialGradient(Gradient(colors: [.white.opacity(0.34), .clear]), center: CGPoint(x: 290, y: 200), startRadius: 0, endRadius: 330))
            }
            context.drawLayer { rim in
                rim.clip(to: tile)
                let paint = GraphicsContext.Shading.conicGradient(Gradient(colors: rainbow), center: CGPoint(x: 512, y: 512), angle: .degrees(-60))
                rim.drawLayer { $0.addFilter(.blur(radius: 14)); $0.opacity = 0.6; $0.stroke(tile, with: paint, lineWidth: 46) }
                rim.stroke(tile, with: paint, lineWidth: 20)
            }
        }
        .frame(width: 1024, height: 1024)
    }
}

@MainActor func draw() throws {
    let folder = FileManager.default.temporaryDirectory.appendingPathComponent("Talaria-\(ProcessInfo.processInfo.processIdentifier).iconset")
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: folder) }
    let renderer = ImageRenderer(content: Icon())
    renderer.scale = 1
    guard let full = renderer.cgImage, let space = CGColorSpace(name: CGColorSpace.sRGB) else { exit(1) }
    for (name, side) in [("16x16", 16), ("16x16@2x", 32), ("32x32", 32), ("32x32@2x", 64), ("128x128", 128), ("128x128@2x", 256), ("256x256", 256), ("256x256@2x", 512)] {
        guard let context = CGContext(data: nil, width: side, height: side, bitsPerComponent: 8, bytesPerRow: 0, space: space,
                                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { exit(1) }
        context.interpolationQuality = .high
        context.draw(full, in: CGRect(x: 0, y: 0, width: side, height: side))
        let png = context.makeImage().flatMap { NSBitmapImageRep(cgImage: $0).representation(using: .png, properties: [:]) }
        try png?.write(to: folder.appendingPathComponent("icon_\(name).png"))
    }
    let tool = try Process.run(URL(fileURLWithPath: "/usr/bin/iconutil"), arguments: ["-c", "icns", folder.path, "-o", CommandLine.arguments[1]])
    tool.waitUntilExit()
}
try MainActor.assumeIsolated { try draw() }

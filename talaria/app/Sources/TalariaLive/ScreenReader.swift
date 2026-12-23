import AppKit
import Vision

/// Reads the picture of the screen, here, with macOS's own reader, to find what must not leave with it (Mask). In pieces: only those that
/// changed since the last picture are read again.
final class ScreenReader {
    static let shared = ScreenReader()
    /// Past this, a look has no picture. Its reading goes on, and the next look finds it done.
    static let limit = 2.5

    /// What macOS reads in a picture, each line with its best guesses; nil: it could not. The self-test puts its own.
    typealias Recognize = (CGImage, _ minimumHeight: Float) -> [(VNRecognizedTextObservation, [VNRecognizedText])]?

    private struct Line {
        var text: String, others: [String]
        var box: CGRect, slanted: Bool   // in points, from the top left
        var part: (Range<String.Index>) -> CGRect?
    }
    private let recognize: Recognize
    private let queue = DispatchQueue(label: "talaria.reader", qos: .userInitiated)
    private var known: [Int: [Line]] = [:]                      // the pieces of the last picture, by their pixels
    private var last: (marks: [Int], places: [CGRect])?         // on `queue`, both
    private let lock = NSLock()
    private var preparing: Date?
    private var answered = false
    /// Whether it has ever answered. The first time after an install, or an update of macOS, takes up to a minute.
    var ready: Bool { lock.withLock { answered } }
    /// Self-test: how many pieces were read.
    private(set) var readings = 0

    init(_ recognize: @escaping Recognize = ScreenReader.vision) { self.recognize = recognize }

    static func vision(_ image: CGImage, _ minimumHeight: Float) -> [(VNRecognizedTextObservation, [VNRecognizedText])]? {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.recognitionLanguages = ["fr-FR", "en-US"]
        request.automaticallyDetectsLanguage = false
        request.minimumTextHeight = minimumHeight
        do { try VNImageRequestHandler(cgImage: image).perform([request]) } catch { return nil }
        return (request.results ?? []).map { ($0, $0.topCandidates(3)) }
    }

    /// A first reading, of nothing, before anybody needs one.
    func warm() {
        lock.lock(); defer { lock.unlock() }
        guard !answered, preparing == nil else { return }
        preparing = Date()
        queue.async {
            var done = false
            if let page = Self.canvas(CGSize(width: 640, height: 120), CGColorSpace(name: CGColorSpace.sRGB)) {
                page.setFillColor(CGColor(gray: 1, alpha: 1))
                page.fill(CGRect(x: 0, y: 0, width: 640, height: 120))
                page.textPosition = CGPoint(x: 20, y: 50)
                CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: "Talaria 2026", attributes: [.font: NSFont.systemFont(ofSize: 28)])), page)
                done = page.makeImage().map { self.recognize($0, 0) != nil } ?? false
            }
            self.lock.withLock { self.answered = done; self.preparing = nil }
        }
    }

    /// What it knows of the last screen goes with the session.
    func forget() { queue.async { self.known = [:]; self.last = nil } }

    /// Where something is to be covered, in points from the top left; `size`: the screen, in points. nil when that cannot be known: macOS
    /// refused, it is still being prepared, or it took too long. Waits: never on the main thread.
    func places(in image: CGImage, of size: CGSize) -> [CGRect]? {
        warm()
        let from = lock.withLock { preparing } ?? Date()   // while it is prepared, only the first looks wait for it
        let done = DispatchSemaphore(value: 0)
        var found: [CGRect]?, late = false
        queue.async {
            guard !self.lock.withLock({ late }) else { return }
            let places = self.read(image, size)
            self.lock.withLock { found = places }
            done.signal()
        }
        let waited = done.wait(timeout: .now() + max(0, from.addingTimeInterval(Self.limit).timeIntervalSinceNow))
        return lock.withLock { late = true; return waited == .success ? found : nil }
    }

    // MARK: Reading

    /// Every piece is 2000 x 1520 pixels. The screen is read at two pixels a point, then at one, then at a half, until it fits in one piece: a
    /// number is whole in a piece at the size where it is of an ordinary height, so nothing has to be put together across an edge.
    private func read(_ image: CGImage, _ size: CGSize) -> [CGRect]? {
        guard size.width > 0, size.height > 0 else { return nil }
        let native = CGFloat(image.width) / size.width
        var pieces: [(at: CGRect, scale: CGFloat, least: Float)] = [], scale: CGFloat = 2
        while true {
            let w = Int(2000 / scale), h = Int(1520 / scale)
            let columns = Self.cuts(Int(size.width), w, overlap: w * 3 / 10), rows = Self.cuts(Int(size.height), h, overlap: Int(120 / scale))
            // After the first size, only what is large: the rest has been read.
            for y in rows { for x in columns { pieces.append((CGRect(x: x.from, y: y.from, width: x.size, height: y.size), scale, scale == 2 ? 0 : 0.007)) } }
            if columns.count == 1, rows.count == 1 { break }
            scale /= 2
        }
        var found = [[Line]?](repeating: nil, count: pieces.count), marks = [Int](repeating: 0, count: pieces.count)
        let pixels = image.dataProvider?.data, start = pixels.flatMap { CFDataGetBytePtr($0) }, known = self.known, some = NSLock()
        DispatchQueue.concurrentPerform(iterations: pieces.count) { i in
            let at = pieces[i].at
            let cut = CGRect(x: at.minX * native, y: at.minY * native, width: at.width * native, height: at.height * native).integral.intersection(CGRect(x: 0, y: 0, width: image.width, height: image.height))
            if let start {
                var hash = Hasher()
                hash.combine(i); hash.combine(image.width); hash.combine(image.height); hash.combine(size.width)
                let each = image.bitsPerPixel / 8
                for y in Int(cut.minY)..<Int(cut.maxY) { hash.combine(bytes: UnsafeRawBufferPointer(start: start + y * image.bytesPerRow + Int(cut.minX) * each, count: Int(cut.width) * each)) }
                let mark = hash.finalize(), old = known[mark]
                some.withLock { marks[i] = mark; found[i] = old }
                if old != nil { return }
            }
            guard let piece = image.cropping(to: cut),
                  let scaled = Self.scaled(piece, to: CGSize(width: (at.width * pieces[i].scale).rounded(), height: (at.height * pieces[i].scale).rounded())),
                  let seen = recognize(scaled, pieces[i].least) else { return }
            let lines = seen.compactMap { Self.line($0, $1, in: at) }
            some.withLock { found[i] = lines; readings += 1 }
        }
        guard !found.contains(where: { $0 == nil }) else { return nil }
        if start != nil, let last, last.marks == marks { return last.places }
        let places = Self.places(found.flatMap { $0 ?? [] })
        self.known = [:]
        last = nil
        if start != nil {
            for (mark, lines) in zip(marks, found) { self.known[mark] = lines }
            last = (marks, places)
        }
        return places
    }

    private static func cuts(_ all: Int, _ most: Int, overlap: Int) -> [(from: Int, size: Int)] {
        guard all > most else { return [(0, all)] }
        let count = Int((Double(all - overlap) / Double(most - overlap)).rounded(.up)), step = Double(all - most) / Double(count - 1)
        return (0..<count).map { (Int((Double($0) * step).rounded()), most) }
    }

    private static func line(_ seen: VNRecognizedTextObservation, _ texts: [VNRecognizedText], in piece: CGRect) -> Line? {
        guard let best = texts.first else { return nil }
        func place(_ corners: [CGPoint]) -> CGRect {
            let xs = corners.map(\.x), ys = corners.map(\.y), left = xs.min() ?? 0, top = ys.max() ?? 0
            return CGRect(x: piece.minX + left * piece.width, y: piece.minY + (1 - top) * piece.height,
                          width: ((xs.max() ?? 0) - left) * piece.width, height: (top - (ys.min() ?? 0)) * piece.height)
        }
        let slope = abs(seen.topRight.y - seen.topLeft.y), tall = abs(seen.topLeft.y - seen.bottomLeft.y)
        return Line(text: best.string, others: texts.dropFirst().map(\.string), box: place([seen.topLeft, seen.topRight, seen.bottomLeft, seen.bottomRight]),
                    slanted: slope > tall * 0.5 || seen.topRight.x < seen.topLeft.x) { range in
            (try? best.boundingBox(for: range)).map { place([$0.topLeft, $0.topRight, $0.bottomLeft, $0.bottomRight]) }
        }
    }

    // MARK: Finding

    /// Line by line, then those that follow each other on a row, or stand one under the other: a number may be written in several.
    private static func places(_ all: [Line]) -> [CGRect] {
        var out: [CGRect] = [], lines: [Line] = [], met: [String: [CGRect]] = [:]
        for line in all {   // two pieces share a strip: what both read is kept once
            if met[line.text]?.contains(where: { abs($0.minX - line.box.minX) < 4 && abs($0.midY - line.box.midY) < 4 }) == true { continue }
            met[line.text, default: []].append(line.box)
            lines.append(line)
        }
        func search(_ parts: [Line], _ glue: String = " ", key: Bool = false) {
            var text = "", starts: [Int] = []
            for part in parts {
                if !text.isEmpty { text += glue }
                starts.append(text.count)
                text += part.text
            }
            for range in Mask.read(text, joined: parts.count > 1, key: key) {
                let from = text.distance(from: text.startIndex, to: range.lowerBound), to = text.distance(from: text.startIndex, to: range.upperBound)
                for (part, start) in zip(parts, starts) {
                    let a = max(from, start) - start, b = min(to, start + part.text.count) - start
                    guard b > a else { continue }
                    let piece = part.text.index(part.text.startIndex, offsetBy: a)..<part.text.index(part.text.startIndex, offsetBy: b)
                    out.append(part.slanted ? part.box : part.part(piece) ?? part.box)
                }
            }
        }
        for line in lines {
            let before = out.count
            search([line])
            // The reader's second thoughts, for numbers only.
            if out.count == before, line.text.filter(\.isNumber).count >= 8, line.others.contains(where: { !Mask.read($0, joined: true).isEmpty }) { out.append(line.box) }
        }
        // Only a line that holds a figure, or begins as a key, goes on in another.
        let some = lines.map { (line: $0, key: Mask.startsKey($0.text)) }.filter { $0.key || $0.line.text.contains(where: \.isNumber) }.sorted { $0.line.box.minX < $1.line.box.minX }
        var next: [Int: Int] = [:], led = Set<Int>()
        for i in some.indices {
            let a = some[i].line.box
            for j in some.indices[(i + 1)...] {
                let b = some[j].line.box
                if b.minX - a.maxX >= 7 * a.height { break }
                if abs(a.midY - b.midY) < min(a.height, b.height) * 0.5, b.minX > a.midX, b.minX >= a.maxX - a.height { next[i] = j; led.insert(j); break }
            }
        }
        for i in some.indices where !led.contains(i) && next[i] != nil {
            var row = [some[i].line], at = i
            while let after = next[at], row.count < 40 { row.append(some[after].line); at = after }
            search(row)
        }
        func near(_ a: CGRect, _ b: CGRect) -> Bool { b.midY > a.maxY && b.minY - a.maxY < a.height * 1.2 }
        func under(_ a: Line) -> Line? {
            some.first { near(a.box, $0.line.box) && abs($0.line.box.minX - a.box.minX) < a.box.height * 1.5 && abs($0.line.box.height - a.box.height) < a.box.height * 0.6 }?.line
        }
        for (a, key) in some {
            func together(_ column: [Line]) { search(column); if key { search(column, "", key: true) } }
            for (b, _) in some where near(a.box, b.box) && b.box.minX < a.box.maxX && b.box.maxX > a.box.minX { together([a, b]) }
            guard let b = under(a), let c = under(b) else { continue }
            together([a, b, c])
            guard let d = under(c) else { continue }
            if [a, b, c, d].allSatisfy({ Mask.isFour($0.text) }) {   // four figures above or below them too: a column of numbers, not a card
                if let e = under(d), Mask.isFour(e.text) { continue }
                if some.contains(where: { near($0.line.box, a.box) && abs($0.line.box.minX - a.box.minX) < a.box.height * 1.5 && Mask.isFour($0.line.text) }) { continue }
            }
            together([a, b, c, d])
        }
        for a in lines where a.text.contains("BEGIN") && a.text.contains("PRIVATE KEY") {
            for b in lines.filter({ $0.box.midY > a.box.midY && $0.box.minX < a.box.maxX && $0.box.maxX > a.box.minX }).sorted(by: { $0.box.midY < $1.box.midY }) {
                if b.text.contains("END") || b.text.split(separator: " ").count > 3 { break }
                out.append(b.box)
            }
        }
        for a in lines where Mask.isPasswordLabel(a.text) {   // shown, under its label or beside it
            for b in lines where Mask.maybePassword(b.text) {
                let below = b.box.minY >= a.box.maxY - 2 && b.box.minY - a.box.maxY < a.box.height * 2 && abs(b.box.minX - a.box.minX) < 40
                let beside = abs(a.box.midY - b.box.midY) < a.box.height * 0.6 && b.box.minX >= a.box.maxX && b.box.minX - a.box.maxX < a.box.height * 15
                if below || beside { out.append(b.box) }
            }
        }
        return out
    }

    // MARK: Drawing

    static func canvas(_ size: CGSize, _ colors: CGColorSpace?) -> CGContext? {
        func made(_ colors: CGColorSpace?) -> CGContext? {
            colors.flatMap { CGContext(data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8, bytesPerRow: 0, space: $0, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) }
        }
        return made(colors) ?? made(CGColorSpace(name: CGColorSpace.sRGB))
    }

    /// The picture at that size, in pixels; the same one when it is that size already.
    static func scaled(_ image: CGImage, to size: CGSize) -> CGImage? {
        if image.width == Int(size.width), image.height == Int(size.height) { return image }
        guard let page = canvas(size, image.colorSpace) else { return nil }
        page.interpolationQuality = .high
        page.draw(image, in: CGRect(origin: .zero, size: size))
        return page.makeImage()
    }

    /// The picture with a plain grey box over each place; `size`: the screen, in points.
    static func painted(_ image: CGImage, _ places: [CGRect], of size: CGSize) -> CGImage? {
        guard !places.isEmpty else { return image }
        let whole = CGSize(width: image.width, height: image.height), x = whole.width / size.width, y = whole.height / size.height
        guard let page = canvas(whole, image.colorSpace) else { return nil }
        page.draw(image, in: CGRect(origin: .zero, size: whole))
        page.setFillColor(CGColor(srgbRed: 0.5, green: 0.5, blue: 0.5, alpha: 1))
        for place in places.map({ $0.insetBy(dx: -4, dy: -3) }) {
            page.fill(CGRect(x: place.minX * x, y: whole.height - place.maxY * y, width: place.width * x, height: place.height * y).integral)
        }
        return page.makeImage()
    }
}

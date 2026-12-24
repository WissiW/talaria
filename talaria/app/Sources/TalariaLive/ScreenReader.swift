import AppKit
import Vision

/// Reads the picture of the screen, here, with macOS's own reader, to find what must not leave with it (Mask). In pieces: only those that
/// changed since the last picture are read again.
final class ScreenReader {
    static let shared = ScreenReader()
    /// Past this, a look has what was read by then, or no picture: that long for its turn, then that long for its own reading, which goes on; the next
    /// look finds it done.
    static var limit = 2.5   // the self-test gives a slow Mac more

    /// What macOS reads in a picture, each line with its best guesses; nil: it could not. The self-test puts its own.
    typealias Recognize = (CGImage, _ minimumHeight: Float) -> [(VNRecognizedTextObservation, [VNRecognizedText])]?

    private struct Line {
        var text: String, others: [String]
        var box: CGRect, slanted: Bool   // in points, from the top left
        var piece: Int, fine: Bool       // where it was read; at two pixels a point
        var sure: Bool                   // of what it says: macOS is not, of a line cut by an edge or very pale
        var part: (Range<String.Index>) -> CGRect?
    }
    /// A row of signs, seen before anything is read. `even`: all of one height, as figures are.
    private struct Row { var box: CGRect, signs: [CGFloat], even: Bool }
    private let recognize: Recognize
    private let queue = DispatchQueue(label: "talaria.reader", qos: .userInitiated)
    private var known: [Int: (lines: [Line], unread: [Row])] = [:]   // the pieces of the last picture, by their pixels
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

    /// Where something is to be covered, in points from the top left; `size`: the screen, in points. What there was no time to read is covered
    /// too. nil when that cannot be known: macOS refused, it is still being prepared, or nothing was read in time. Waits: never on the main thread.
    func places(in image: CGImage, of size: CGSize) -> [CGRect]? {
        warm()
        while let from = lock.withLock({ preparing }) {   // only the first looks wait for it, and no picture is kept meanwhile
            if -from.timeIntervalSinceNow > Self.limit { return nil }
            usleep(20_000)
        }
        let begun = DispatchSemaphore(value: 0), done = DispatchSemaphore(value: 0)
        var found: [CGRect]?, late = false, soFar: (() -> [CGRect]?)?
        queue.async {
            guard !self.lock.withLock({ late }) else { return }
            begun.signal()
            let places = self.read(image, size) { part in self.lock.withLock { soFar = part } }
            self.lock.withLock { found = places }
            done.signal()
        }
        guard begun.wait(timeout: .now() + Self.limit) == .success else { lock.withLock { late = true }; return nil }
        if done.wait(timeout: .now() + Self.limit) == .success { return lock.withLock { found } }
        return lock.withLock { soFar }?()
    }

    // MARK: Reading

    /// Every piece is 2000 x 1520 pixels. The screen is read at two pixels a point, then at one, then at a half, until it fits in one piece: a
    /// number is whole in a piece at the size where it is of an ordinary height, so nothing has to be put together across an edge. `begun` is
    /// given what tells, at any time, what is found so far: once what is large has been read, and one piece at least of the rest, whose others are
    /// then covered whole.
    private func read(_ image: CGImage, _ size: CGSize, _ begun: (@escaping () -> [CGRect]?) -> Void) -> [CGRect]? {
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
        pieces.sort { $0.scale < $1.scale }
        let parts = pieces
        var found = [(lines: [Line], unread: [Row])?](repeating: nil, count: pieces.count), marks = [Int](repeating: 0, count: pieces.count)
        let pixels = image.dataProvider?.data, start = pixels.flatMap { CFDataGetBytePtr($0) }, known = self.known, some = NSLock()
        begun {
            let now = zip(parts, some.withLock { found }), rest = now.filter { $1 == nil }.map(\.0)
            guard rest.allSatisfy({ $0.scale == 2 }), rest.count < parts.filter({ $0.scale == 2 }).count else { return nil }
            return Self.covers(now.map(\.1), size).map { $0 + rest.map(\.at) }
        }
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
            var lines = seen.compactMap { Self.line($0, $1, in: at, i, fine: pieces[i].scale == 2) }, unread: [Row] = []
            if pieces[i].scale == 2 {   // what is larger is read in the next sizes too
                guard let written = Self.written(scaled, in: at) else { return }
                unread = written.filter { Self.missing($0, lines) > 0 }
                /// Reads that part on its own.
                func again(_ part: CGRect) -> Bool {
                    let part = part.insetBy(dx: -12, dy: -8).intersection(at)
                    let pixels = CGRect(x: (part.minX - at.minX) * 2, y: (part.minY - at.minY) * 2, width: part.width * 2, height: part.height * 2).integral
                    guard let cut = scaled.cropping(to: pixels), let more = recognize(cut, 0) else { return false }
                    let real = CGRect(x: at.minX + pixels.minX / 2, y: at.minY + pixels.minY / 2, width: CGFloat(cut.width) / 2, height: CGFloat(cut.height) / 2)
                    lines += more.compactMap { Self.line($0, $1, in: real, i, fine: true) }
                    return true
                }
                if !unread.isEmpty {   // a bare list of numbers can come back empty, or with holes, and no error: read on its own, it does not
                    guard again(unread.reduce(CGRect.null) { $0.union($1.box) }) else { return }
                    // Nor one row alone, when even that came back empty; for half a second at most: a page in another writing has many.
                    let end = Date().addingTimeInterval(0.5)
                    for row in unread where Date() < end && Self.missing(row, lines) > 0 { _ = again(row.box) }
                }
            }
            some.withLock { found[i] = (lines, unread); readings += 1 }
        }
        guard !found.contains(where: { $0 == nil }) else { return nil }
        if start != nil, let last, last.marks == marks { return last.places }
        guard let places = Self.covers(found, size) else { return nil }
        self.known = [:]
        last = nil
        if start != nil {
            for (mark, piece) in zip(marks, found) { self.known[mark] = piece }
            last = (marks, places)
        }
        return places
    }

    /// What is to be covered in these pieces.
    private static func covers(_ found: [(lines: [Line], unread: [Row])?], _ size: CGSize) -> [CGRect]? {
        let lines = found.flatMap { $0?.lines ?? [] }, unread = found.flatMap { $0?.unread ?? [] }
        guard !lines.isEmpty || unread.isEmpty else { return nil }   // it read nothing at all of what is written there
        // Still unread, and as even as figures: covered. Another writing (Arabic, Chinese) is left as it is.
        return places(lines, size) + unread.filter { $0.even && missing($0, lines) > 3 }.map(\.box)
    }

    private static func cuts(_ all: Int, _ most: Int, overlap: Int) -> [(from: Int, size: Int)] {
        guard all > most else { return [(0, all)] }
        let count = Int((Double(all - overlap) / Double(most - overlap)).rounded(.up)), step = Double(all - most) / Double(count - 1)
        return (0..<count).map { (Int((Double($0) * step).rounded()), most) }
    }

    private static func line(_ seen: VNRecognizedTextObservation, _ texts: [VNRecognizedText], in piece: CGRect, _ number: Int, fine: Bool) -> Line? {
        guard let best = texts.first else { return nil }
        func place(_ corners: [CGPoint]) -> CGRect {
            let xs = corners.map(\.x), ys = corners.map(\.y), left = xs.min() ?? 0, top = ys.max() ?? 0
            return CGRect(x: piece.minX + left * piece.width, y: piece.minY + (1 - top) * piece.height,
                          width: ((xs.max() ?? 0) - left) * piece.width, height: (top - (ys.min() ?? 0)) * piece.height)
        }
        let slope = abs(seen.topRight.y - seen.topLeft.y), tall = abs(seen.topLeft.y - seen.bottomLeft.y)
        return Line(text: best.string, others: texts.dropFirst().map(\.string), box: place([seen.topLeft, seen.topRight, seen.bottomLeft, seen.bottomRight]),
                    slanted: slope > tall * 0.5 || seen.topRight.x < seen.topLeft.x, piece: number, fine: fine, sure: best.confidence > 0.4) { range in
            (try? best.boundingBox(for: range)).map { place([$0.topLeft, $0.topRight, $0.bottomLeft, $0.bottomRight]) }
        }
    }

    /// Where rows of signs are written, whatever they say: ten or more, as close as in a word, not a toolbar's icons nor a bar code.
    private static func written(_ image: CGImage, in piece: CGRect) -> [Row]? {
        let request = VNDetectTextRectanglesRequest()
        request.reportCharacterBoxes = true
        do { try VNImageRequestHandler(cgImage: image).perform([request]) } catch { return nil }
        func place(_ box: CGRect) -> CGRect { CGRect(x: piece.minX + box.minX * piece.width, y: piece.minY + (1 - box.maxY) * piece.height, width: box.width * piece.width, height: box.height * piece.height) }
        func middle(_ sizes: [CGFloat]) -> CGFloat { sizes.sorted()[sizes.count / 2] }
        return (request.results ?? []).compactMap { row in
            let box = place(row.boundingBox), signs = (row.characterBoxes ?? []).map { place($0.boundingBox) }.sorted { $0.minX < $1.minX }
            guard signs.count >= 10 else { return nil }
            let step = middle(zip(signs, signs.dropFirst()).map { $1.midX - $0.midX }), wide = middle(signs.map(\.width)), tall = middle(signs.map(\.height))
            guard step < box.height * 1.3, wide > box.height * 0.2 else { return nil }
            return Row(box: box, signs: signs.map(\.midX), even: wide > box.height * 0.45 && signs.filter { abs($0.height - tall) <= max(0.6, tall * 0.08) }.count * 20 >= signs.count * 17)
        }
    }

    /// How many of its signs no line covers; in a row of figures one is enough, a few in another are its brackets and dots.
    private static func missing(_ row: Row, _ lines: [Line]) -> Int {
        let on = lines.filter { min($0.box.maxY, row.box.maxY) - max($0.box.minY, row.box.minY) > min($0.box.height, row.box.height) / 2 && $0.box.minX < row.box.maxX && $0.box.maxX > row.box.minX }
        let count = row.signs.filter { x in !on.contains { $0.box.minX - 1 <= x && x <= $0.box.maxX + 1 } }.count
        return count > 3 || on.reduce(0, { $0 + $1.text.filter(\.isNumber).count }) >= 6 ? count : 0
    }

    // MARK: Finding

    /// Line by line, then those that follow each other on a row, or stand one under the other: a number may be written in several.
    private static func places(_ all: [Line], _ size: CGSize) -> [CGRect] {
        var out: [CGRect] = [], lines: [Line] = [], met: [String: [CGRect]] = [:]
        for line in all {   // two pieces share a strip: what both read is kept once
            if met[line.text]?.contains(where: { abs($0.minX - line.box.minX) < 4 && abs($0.midY - line.box.midY) < 4 }) == true { continue }
            met[line.text, default: []].append(line.box)
            lines.append(line)
        }
        /// Four boxes of four figures by themselves: a card's, even if one of them is misread. Not a table's, which has others above or below, nor what goes up.
        func boxes(_ row: [Line]) -> Bool {
            guard row.count == 4, row.allSatisfy({ Mask.isFour($0.text) }), !zip(row, row.dropFirst()).allSatisfy({ $0.text < $1.text }) else { return false }
            return !lines.contains { one in Mask.isFour(one.text) && row.contains { abs(one.box.minX - $0.box.minX) < $0.box.height * 1.5 && (0.6...4).contains(abs(one.box.midY - $0.box.midY) / $0.box.height) } }
        }
        func search(_ parts: [Line], _ glue: String = " ", key: Bool = false) {
            var text = "", starts: [Int] = []
            for part in parts {
                if !text.isEmpty { text += glue }
                starts.append(text.count)
                text += part.text
            }
            for range in Mask.read(text, joined: parts.count > 1 && !boxes(parts), key: key, cut: parts.last.map { $0.box.maxX > size.width - $0.box.height } ?? false) {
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
        // Hardly read, and by no other piece better.
        out += lines.filter { a in a.fine && !a.sure && Mask.mayHide(a.text) && !all.contains { $0.sure && $0.box.intersects(a.box) && $0.box.intersection(a.box).height > a.box.height / 2 && $0.box.intersection(a.box).width > a.box.width / 2 } }.map(\.box)
        // Only a line that holds a figure, or begins as a key, goes on in another.
        typealias Some = (line: Line, key: Bool, four: Bool)
        func able(_ lines: [Line]) -> [Some] { lines.map { (line: $0, key: Mask.startsKey($0.text), four: Mask.isFour($0.text)) }.filter { $0.key || $0.line.text.contains(where: \.isNumber) }.sorted { $0.line.box.minX < $1.line.box.minX } }
        /// Each with the one that follows it on its row, and the rows they make.
        func follow(_ some: [Some]) -> (next: [Int: Int], rows: [[Line]]) {
            var next: [Int: Int] = [:], led = Set<Int>()
            for i in some.indices {
                let a = some[i].line.box
                for j in some.indices[(i + 1)...] {
                    let b = some[j].line.box
                    if b.minX - a.maxX >= (some[i].four && some[j].four ? 10 : 7) * a.height { break }
                    if abs(a.midY - b.midY) < min(a.height, b.height) * 0.5, b.minX > a.midX, b.minX >= a.maxX - a.height { next[i] = j; led.insert(j); break }
                }
            }
            return (next, some.indices.filter { !led.contains($0) && next[$0] != nil }.map { i in
                var row = [some[i].line], at = i
                while let after = next[at], row.count < 40 { row.append(some[after].line); at = after }
                return row
            })
        }
        let some = able(lines), (next, rows) = follow(some)
        for (i, j) in next where some[j].line.box.minX - some[i].line.box.maxX < some[i].line.box.height * 1.5 {
            guard let parts = Mask.torn(some[i].line.text, some[j].line.text) else { continue }
            out += [some[i].line.part(parts.0) ?? some[i].line.box, some[j].line.part(parts.1) ?? some[j].line.box]
        }
        for row in rows { search(row) }
        // Then as each piece read it, for one wrong figure in another's breaks the row; not where another saw it go on: a table's.
        for own in Dictionary(grouping: all, by: \.piece).values {
            for row in follow(able(own)).rows {
                let from = row[0].box, to = row[row.count - 1].box
                let goesOn = some.contains { one in
                    let b = one.line.box
                    return abs(b.midY - from.midY) < min(b.height, from.height) * 0.5 && (b.maxX <= from.minX && from.minX - b.maxX < 7 * from.height || b.minX >= to.maxX && b.minX - to.maxX < 7 * to.height)
                }
                if !goesOn { search(row) }
            }
        }
        func near(_ a: CGRect, _ b: CGRect) -> Bool { b.midY > a.maxY && b.minY - a.maxY < a.height * 1.2 }
        func under(_ a: Line) -> Line? {
            some.first { near(a.box, $0.line.box) && abs($0.line.box.minX - a.box.minX) < a.box.height * 1.5 && abs($0.line.box.height - a.box.height) < a.box.height * 0.6 }?.line
        }
        for (a, key, _) in some {
            func together(_ column: [Line]) { search(column); if key { search(column, "", key: true) } }
            for (b, _, _) in some where near(a.box, b.box) && b.box.minX < a.box.maxX && b.box.maxX > a.box.minX { together([a, b]) }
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
            out += lines.filter { Mask.maybePassword($0.text) && Mask.isTitled($0.box, by: a.box) }.map(\.box)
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

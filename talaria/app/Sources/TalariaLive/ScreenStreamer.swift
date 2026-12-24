import AppKit
import ScreenCaptureKit

/// The live view of the screen: a frame every `frameInterval` seconds (skipped when nothing changed),
/// and a fresh one right after each action. Talaria's own windows (pill, drawings) are left out, and those that Veil names.
/// Each is read here first, and what Mask names in it is covered (ScreenReader): one that could not be read does not leave.
final class ScreenStreamer {
    /// The picture, when it was taken, and whether something in it was covered.
    var onFrame: ((Data, Date, Bool) -> Void)?
    /// A look without its picture, which could not be read. `first`: the one before had its own.
    var onUnread: ((_ first: Bool) -> Void)?
    var reader = ScreenReader.shared
    private(set) var unreadAt = Date.distantPast   // when the last of those was taken
    private(set) var reading = 0.0                 // how long the last reading took
    /// Asked before every frame: false hides the screen (a protected app or site is in front).
    var mayShow: (() -> Bool)?
    var onHidden: (() -> Void)?

    private(set) var displayBounds = CGDisplayBounds(CGMainDisplayID())
    @Locked private var filter: SCContentFilter? = nil   // emptied by stop() on any thread, like the timer, while others read it
    let configuration = SCStreamConfiguration()
    private var sent = CGSize.zero                 // the size it leaves at, in pixels; it is taken, and read, at the screen's own
    @Locked private var timer: DispatchSourceTimer? = nil
    private let queue = DispatchQueue(label: "talaria.screen")
    private var busy = false
    private var lastSignature = 0
    private var lastSent = Date.distantPast
    private var hiddenAnnounced = false
    private var unreadAnnounced = false
    private var restUntil = Date.distantPast
    private var shownAt = Date.distantPast         // when the last picture that left was taken
    private var displays: [SCDisplay] = []          // the screens there are, to follow the window being worked on
    // What the filter leaves out: Talaria itself, and what is protected.
    private var leftApps: [SCRunningApplication] = []
    private var leftWindows: [SCWindow] = []
    private var veiled = Veil.Cover()
    private var shownID: CGDirectDisplayID = 0
    private var widest = 1568

    /// Self-test: the picture that is taken when this is left out; no screen is read.
    static var testShot: ((Veil.Cover) -> CGImage?)?
    /// Self-test: the screen that picture is of, in points, and its pixels per point.
    static var testScreen: (size: CGSize, scale: Double)?
    /// Self-test: starting takes this long, then gives a picture of its own; no screen is read.
    static var testStart: Double?
    private var testStarts = 0
    private var testPicture: Data?

    /// The capture is about to start, for the first time or on other screens: a picture asked for meanwhile waits for it.
    func willStart() { stop(); queue.async { self.starting = true } }
    private var starting = false

    func start(interval: Double, maxWidth: Int) async throws {
        defer { queue.async { self.starting = false } }
        if let seconds = Self.testStart {
            try await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
            testStarts += 1
            testPicture = Data("écran \(testStarts)".utf8)
            return
        }
        if Self.testShot != nil {
            filter = SCContentFilter()
            widest = maxWidth
            if let screen = Self.testScreen { fit(CGRect(origin: .zero, size: screen.size), scale: screen.scale) }
            return
        }
        // The windows that are not on the screen too: a password app that is hidden is left out before it shows.
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
        // The screen the user is working on: the one under the mouse (the main one otherwise).
        let mouse = CGEvent(source: nil)?.location ?? .zero
        let wanted = content.displays.first(where: { CGDisplayBounds($0.displayID).contains(mouse) })?.displayID
            ?? CGMainDisplayID()
        guard let display = content.displays.first(where: { $0.displayID == wanted }) ?? content.displays.first else {
            if CGDisplayIsAsleep(CGMainDisplayID()) != 0 {
                throw TalariaError(L("Ton écran est en veille ou verrouillé : réveille-le, puis relance Talaria."))
            }
            throw TalariaError(L("Aucun écran à partager."))
        }
        queue.sync {   // a picture begun before may still be reading them
            leaveOut(Veil.Cover(), of: content)
            displays = content.displays
            widest = maxWidth
            show(display)
            configuration.showsCursor = true
            configuration.capturesAudio = false
        }

        let timer = DispatchSource.makeTimerSource(queue: queue)
        timer.schedule(deadline: .now() + 0.2, repeating: interval)
        timer.setEventHandler { [weak self] in self?.capture(force: false, completion: nil) }
        timer.resume()
        self.timer = timer
    }

    /// The display without these apps, whatever they open later, and without these windows of the others.
    static func filter(_ display: SCDisplay, without apps: [SCRunningApplication], and windows: [SCWindow]) -> SCContentFilter {
        // macOS leaves out every copy of an app at once, and would show a window « excepted » from one it leaves out.
        let pids = Set(apps.map(\.processID)), names = Set(apps.map(\.bundleIdentifier)).subtracting([""])
        return SCContentFilter(display: display, excludingApplications: apps, exceptingWindows: windows.filter {
            !pids.contains($0.owningApplication?.processID ?? 0) && !names.contains($0.owningApplication?.bundleIdentifier ?? "")
        })
    }

    private func leaveOut(_ cover: Veil.Cover, of content: SCShareableContent) {
        let own = ProcessInfo.processInfo.processIdentifier
        leftApps = content.applications.filter {
            $0.processID == own || cover.apps.contains($0.processID) || Veil.rules.protects([$0.applicationName, $0.bundleIdentifier], running: true)
        }
        leftWindows = content.windows.filter { cover.windows.contains($0.windowID) }
        veiled = Veil.Cover(apps: Set(leftApps.map(\.processID)), windows: Set(leftWindows.map(\.windowID)))
    }

    /// Whether what is protected on the screen now is what the filter leaves out. If not, the filter is made again. On `queue`.
    /// `more`: it may leave out more than that. A picture without a window that has just become ordinary shows nothing it must not.
    private func covered(fresh: Bool, more: Bool = false) -> Bool {
        let now = Veil.now(fresh: fresh)
        if now.apps.isSubset(of: veiled.apps), more ? now.windows.isSubset(of: veiled.windows) : now.windows == veiled.windows { return true }
        if Self.testShot != nil { veiled = now; filter = SCContentFilter(); return false }
        let done = DispatchSemaphore(value: 0)
        var content: SCShareableContent?
        SCShareableContent.getExcludingDesktopWindows(false, onScreenWindowsOnly: false) { found, _ in content = found; done.signal() }
        guard done.wait(timeout: .now() + 1) == .success, let content else { return false }
        leaveOut(now, of: content)
        if filter != nil, let display = displays.first(where: { $0.displayID == shownID }) { show(display) }   // nil: stopped meanwhile
        return false
    }

    private func show(_ display: SCDisplay) {
        let filter = Self.filter(display, without: leftApps, and: leftWindows)
        self.filter = filter
        shownID = display.displayID
        fit(CGDisplayBounds(display.displayID), scale: Double(filter.pointPixelScale))
    }

    private func fit(_ bounds: CGRect, scale: Double) {
        displayBounds = bounds
        sent = Self.frameSize(display: bounds.size, maxWidth: widest)
        configuration.width = Int(bounds.width * max(1, scale))
        configuration.height = Int(bounds.height * max(1, scale))
    }

    /// With two screens, the one the work is on: the window in front, when it moved to the other screen.
    private func followFrontWindow() {
        guard !starting, displays.count > 1, let frame = Inspector.frontWindowFrame() else { return }
        let middle = CGPoint(x: frame.midX, y: frame.midY)
        guard let display = displays.first(where: { CGDisplayBounds($0.displayID).contains(middle) }),
              display.displayID != shownID else { return }
        show(display)
        lastSignature = 0
    }

    func stop() {
        timer?.cancel()
        timer = nil
        filter = nil
        testPicture = nil
        lastSignature = 0
        hiddenAnnounced = false
        unreadAnnounced = false
        restUntil = .distantPast
        reader.forget()
    }

    /// Until the picture under way, if any, has left.
    func waitUntilIdle() {
        let limit = Date().addingTimeInterval(1.5 + ScreenReader.limit)
        while queue.sync(execute: { busy || starting }), Date() < limit { usleep(10_000) }
    }

    /// A frame now, sent even if unchanged; waits for it (up to a second, and its reading) so the model's next decision
    /// sees the result of the action it just took.
    func captureNowAndWait() {
        waitUntilIdle()   // one already under way (taken while the user spoke) shows the moment before: ours comes after it, not instead
        let done = DispatchSemaphore(value: 0)
        queue.async { [weak self] in
            guard let self else { done.signal(); return }
            self.capture(force: true) { done.signal() }
        }
        _ = done.wait(timeout: .now() + 1.0 + 2 * ScreenReader.limit)
    }

    /// Self-test: a picture of the timer's.
    func testTick() { queue.sync { capture(force: false, completion: nil) } }
    /// Self-test: another capture is under way.
    func testBusy(_ on: Bool) { queue.sync { busy = on } }
    /// Self-test: a screen that takes this long to settle.
    static var testSettle: Double?

    /// After an action: watch the screen until it stops changing (a page loading, a menu opening), up to
    /// `maxWait`, then send that frame. Returns how long it took to settle. Blocks: call it off the main thread.
    @discardableResult
    func captureSettled(maxWait: Double) -> Double {
        if let seconds = Self.testSettle { usleep(useconds_t(seconds * 1_000_000)); return seconds }
        let started = Date()
        queue.sync { self.followFrontWindow() }   // the frame the model is about to see: the screen the work is on
        guard filter != nil, mayShow?() ?? true else {
            captureNowAndWait()
            return Date().timeIntervalSince(started)
        }
        usleep(60_000)  // let the app react to the event first
        // An app can take a few hundred milliseconds to start reacting (a link, a slow menu): the screen
        // counts as settled once it changed and then held still, or after `quietAfter` without change.
        // A screen that changed and then held still is settled at once. One that has not moved yet is given a little
        // longer: a change that repaints everything (light or dark appearance, a window that redraws) starts a few
        // hundred milliseconds late, and a look taken before it shows the old screen.
        let quietAfter = min(0.6, maxWait)
        var first: [UInt8]?
        var previous: [UInt8]?
        var changed = false
        var still: CGImage?, taken: SCContentFilter?, at = started
        while Date().timeIntervalSince(started) < maxWait {
            taken = queue.sync { _ = self.covered(fresh: false); return self.filter }
            at = Date()
            // The photo before this one may show what has come up since: it does not stand in for one that failed.
            guard let filter = taken, let image = grab(filter) else { still = nil; break }
            let thumb = Self.thumbnail(image)
            still = image
            if let first {
                if !changed && Self.difference(first, thumb) >= 0.6 { changed = true }
            } else {
                first = thumb
            }
            if let previous, Self.difference(previous, thumb) < 0.6,
               changed || Date().timeIntervalSince(started) >= quietAfter {
                break
            }
            previous = thumb
            usleep(40_000)
        }
        let settled = Date().timeIntervalSince(started)
        // Else the screens changed meanwhile, or something protected came up: another one is taken.
        if let still, let taken, let shot = small(still), send(still, shot, taken, at: at) { return settled }
        captureNowAndWait()
        return Date().timeIntervalSince(started)
    }

    /// The model's `wait`: up to `maxWait`, but over as soon as the screen has changed and then held still for
    /// `holdFor` (the page has loaded, the panel has opened). A screen that never changes waits the whole time:
    /// what is awaited has not come yet. Returns the seconds waited.
    func waitForChange(maxWait: Double, holdFor: Double = 0.3, quietAfter: Double? = nil,
                       cancelled: () -> Bool = { false }) -> Double {
        let started = Date()
        guard let filter, mayShow?() ?? true else {
            usleep(useconds_t(maxWait * 1_000_000))
            return maxWait
        }
        var first: [UInt8]?
        var previous: [UInt8]?
        var changed = false
        var stillSince = Date()
        while Date().timeIntervalSince(started) < maxWait, !cancelled() {
            guard let image = grab(filter) else { break }
            let thumb = Self.thumbnail(image)
            if let first, !changed, Self.difference(first, thumb) >= 0.6 { changed = true }
            if first == nil { first = thumb }
            if let previous, Self.difference(previous, thumb) < 0.6 {
                if changed, Date().timeIntervalSince(stillSince) >= holdFor { break }
                // Nothing moved at all for a while: what was awaited was there already.
                if !changed, let quietAfter, Date().timeIntervalSince(started) >= quietAfter { break }
            } else {
                stillSince = Date()
            }
            previous = thumb
            usleep(60_000)
        }
        return Date().timeIntervalSince(started)
    }

    private func shoot(_ filter: SCContentFilter, _ done: @escaping (CGImage?) -> Void) {
        if let testShot = Self.testShot { let left = veiled; DispatchQueue.global().async { done(testShot(left)) }; return }
        SCScreenshotManager.captureImage(contentFilter: filter, configuration: configuration) { image, _ in done(image) }
    }

    /// One screenshot, waited for (up to a second).
    private func grab(_ filter: SCContentFilter) -> CGImage? {
        let done = DispatchSemaphore(value: 0)
        var result: CGImage?
        shoot(filter) { image in
            result = image
            done.signal()
        }
        _ = done.wait(timeout: .now() + 1.0)
        return result
    }

    /// 96×60 grey pixels: enough to see a page change, blind to a blinking caret.
    private static func thumbnail(_ image: CGImage) -> [UInt8] {
        let width = 96, height = 60
        var pixels = [UInt8](repeating: 0, count: width * height)
        pixels.withUnsafeMutableBytes { buffer in
            guard let context = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                          bytesPerRow: width, space: CGColorSpaceCreateDeviceGray(),
                                          bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return }
            context.interpolationQuality = .medium
            context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        }
        return pixels
    }

    /// Mean absolute difference, 0…255.
    private static func difference(_ a: [UInt8], _ b: [UInt8]) -> Double {
        guard a.count == b.count, !a.isEmpty else { return 255 }
        var total = 0
        for index in 0..<a.count { total += abs(Int(a[index]) - Int(b[index])) }
        return Double(total) / Double(a.count)
    }

    /// Runs on `queue`. `tries`: how many pictures were taken for nothing, something protected having come up meanwhile.
    private func capture(force: Bool, tries: Int = 0, completion: (() -> Void)?) {
        if let testPicture { onFrame?(testPicture, Date(), false); completion?(); return }
        guard filter != nil, !busy, force || Date() >= restUntil else { completion?(); return }
        if let mayShow, !mayShow() {
            if !hiddenAnnounced {
                hiddenAnnounced = true
                onHidden?()
            }
            completion?()
            return
        }
        hiddenAnnounced = false
        busy = true
        // Only a frame the model will look at moves to the other screen: between two looks, its x,y stay on the one
        // it saw.
        if force { followFrontWindow() }
        _ = covered(fresh: false, more: tries > 0)   // a page that answers late one time in two would come and go
        guard let filter = self.filter else { busy = false; completion?(); return }
        let at = Date()
        shoot(filter) { [weak self] image in
            guard let self else { completion?(); return }
            DispatchQueue.global(qos: .userInitiated).async {   // not on `queue`: the reading takes a moment
                var again = false
                defer {
                    self.queue.async {
                        self.busy = false
                        if again, tries < 2 { self.capture(force: force, tries: tries + 1, completion: completion) } else { completion?() }
                    }
                }
                guard let image, let shot = self.small(image),
                      self.queue.sync(execute: { force || Date().timeIntervalSince(self.lastSent) > 6 || shot.signature != self.lastSignature }) else { return }
                again = !self.send(image, shot, filter, at: at)
            }
        }
    }

    private typealias Small = (image: CGImage, jpeg: Data, signature: Int)

    /// The picture at the size it leaves at, before anything is covered: what tells whether the screen changed.
    private func small(_ image: CGImage) -> Small? {
        guard let small = ScreenReader.scaled(image, to: sent == .zero ? CGSize(width: image.width, height: image.height) : sent), let jpeg = Self.jpeg(small) else { return nil }
        return (small, jpeg, Self.signature(jpeg))
    }

    /// The only way a picture becomes one that may leave: it is read at the screen's own pixels, and covered at the size it leaves at, `small`.
    /// `area`: what it shows, in screen points; `fields`: those of its fields that show a password. nil: it could not be read, and goes nowhere.
    /// Waits: never on the main thread.
    static func covered(_ image: CGImage, _ small: CGImage, of area: CGRect, by reader: ScreenReader, fields shown: @escaping () -> [CGRect] = { ElementMap.shown() }) -> (jpeg: Data, covered: Bool)? {
        // They are asked for at once, for a page moves, and while it is read; an app that does not answer is not waited for.
        let done = DispatchSemaphore(value: 0), lock = NSLock()
        var fields: [CGRect] = []
        DispatchQueue.global(qos: .userInitiated).async { let found = shown(); lock.withLock { fields = found }; done.signal() }
        guard var places = reader.places(in: image, of: area.size) else { return nil }
        _ = done.wait(timeout: .now() + 0.4)
        places += lock.withLock { fields }.map { $0.offsetBy(dx: -area.minX, dy: -area.minY) }
        guard let jpeg = ScreenReader.painted(small, places, of: area.size).flatMap(jpeg) else { return nil }
        return (jpeg, !places.isEmpty)
    }

    /// The only way out of the screen's own: the picture is read, covered, and what is protected looked for once more, for the reading takes a moment. False:
    /// that picture goes nowhere and another is to be taken, for something protected came up meanwhile, or the filter was made again for it,
    /// by another look: this one was taken with the old one. Not on `queue`.
    private func send(_ image: CGImage, _ shot: Small, _ filter: SCContentFilter, at: Date) -> Bool {
        let began = Date(), left = Self.covered(image, shot.image, of: displayBounds, by: reader)
        return queue.sync {
            reading = Date().timeIntervalSince(began)
            restUntil = Date().addingTimeInterval(reading * 4)   // the timer's pictures leave the Mac some air
            guard covered(fresh: true, more: true), filter === self.filter, mayShow?() ?? true else { return false }
            guard let left else {
                unreadAt = at
                onUnread?(!unreadAnnounced)
                unreadAnnounced = true
                return true
            }
            guard at >= shownAt else { return true }   // a later one has left while it was being read
            shownAt = at
            unreadAnnounced = false
            lastSignature = shot.signature
            lastSent = Date()
            onFrame?(left.jpeg, at, left.covered)
            return true
        }
    }

    private static func jpeg(_ image: CGImage) -> Data? {
        let rep = NSBitmapImageRep(cgImage: image)
        return rep.representation(using: .jpeg, properties: [.compressionFactor: 0.62])
    }

    /// Cheap change detector: size plus a sparse sample of the bytes.
    private static func signature(_ data: Data) -> Int {
        var hasher = Hasher()
        hasher.combine(data.count)
        let step = max(1, data.count / 512)
        var index = 0
        while index < data.count {
            hasher.combine(data[data.startIndex + index])
            index += step
        }
        return hasher.finalize()
    }

    /// Frame size for a display: at least `maxWidth` wide, and on wide screens (ultra-wide monitors) wider, up to
    /// 1568 px: what Claude looks at (it shrinks anything wider before reading it, and GPT shrinks to 768 px tall),
    /// so every pixel beyond was sent over the network for nothing, at every turn. Never upscaled.
    static let widest = 1568.0
    static func frameSize(display: CGSize, maxWidth: Int) -> CGSize {
        guard display.width > 0, display.height > 0 else { return CGSize(width: 1280, height: 800) }
        let readable = min(widest, display.width * 900 / display.height)
        let width = min(display.width, max(Double(maxWidth), readable))
        let scale = width / display.width
        return CGSize(width: max(320, (display.width * scale).rounded()), height: max(200, (display.height * scale).rounded()))
    }

    /// Screen points per frame pixel: 1.6 on a 3440-point ultra-wide sent 2150 pixels wide. The model's
    /// aiming error grows by the same factor, and so does the snapping radius.
    var pointsPerFramePixel: Double {
        sent.width > 0 ? max(1, Double(displayBounds.width) / Double(sent.width)) : 1
    }

    /// Screen points to model coordinates (0…1000 across the frame), for the list of controls.
    func normalized(_ point: CGPoint) -> (Double, Double) {
        let width = max(1, Double(displayBounds.width)), height = max(1, Double(displayBounds.height))
        return ((Double(point.x) - Double(displayBounds.minX)) / width * 1000,
                (Double(point.y) - Double(displayBounds.minY)) / height * 1000)
    }

    /// Model coordinates (0…1000 across the frame) to screen points for the mouse.
    func point(x: Double, y: Double) -> CGPoint {
        let cx = min(1000, max(0, x)) / 1000
        let cy = min(1000, max(0, y)) / 1000
        return CGPoint(x: displayBounds.minX + cx * displayBounds.width, y: displayBounds.minY + cy * displayBounds.height)
    }
}

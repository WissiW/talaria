import AppKit
import ScreenCaptureKit

/// The window that was in front when the key was held down: the one they speak of.
protocol Spot: AnyObject {
    /// Its picture and its name, for a request that is about it. Not on the main thread.
    func seen() -> [String: Any]
    /// Brought back in front. False: it is gone. Told on the main thread.
    func comeBack(_ done: @escaping (Bool) -> Void)
}

/// Its picture is taken at once and stays on the Mac: it leaves only if the request is found to be about it.
final class MacSpot: Spot {
    private let queue = DispatchQueue(label: "talaria.spot", qos: .userInitiated)
    private var app: NSRunningApplication?
    private var window: AXUIElement?
    private var title = ""
    private var shot: (picture: Data, window: Veil.Window, page: Veil.Page)?

    init() { queue.async { self.take() } }
    /// Self-test: a picture taken a moment ago.
    init(shot: (picture: Data, window: Veil.Window, page: Veil.Page)) { self.shot = shot }

    private func take() {
        app = Inspector.frontApp()
        guard let app else { return }
        window = Inspector.frontWindow(of: app)
        title = Inspector.frontWindowTitle()
        guard CGPreflightScreenCaptureAccess(), SafetyGuard().frontIsProtected() == nil, let frame = Inspector.frontWindowFrame(),
              let there = Self.inFront(app.processIdentifier, frame) else { return }
        let page = page(there, 0.5)
        guard let picture = Self.capture(there.id), let after = Self.inFront(app.processIdentifier, frame), after.id == there.id else { return }
        // Another page may have come while it was taken. They are still speaking: a slow browser has the time to answer.
        let now = self.page(after, 1.5)
        guard !there.browser || Self.same(page, there.title, now, after.title), Self.mayLeave(after, page), Self.mayLeave(after, now) else { return }
        shot = (picture, there, now.address == nil ? page : now)
    }

    /// By their addresses; by the window's title when the browser gave only one of them in time.
    static func same(_ page: Veil.Page, _ title: String, _ now: Veil.Page, _ titleNow: String) -> Bool {
        if let was = page.address, let address = now.address { return was == address }
        return title == titleNow
    }

    private func page(_ there: Veil.Window, _ seconds: Double) -> Veil.Page {
        there.browser ? window.map { Veil.read($0, until: Date().addingTimeInterval(seconds)) } ?? .init() : .init()
    }

    /// The first there, front to back, unless something in it is protected: one of two pages side by side is enough.
    static func inFront(_ pid: pid_t, _ frame: CGRect) -> Veil.Window? {
        Veil.windows().first { $0.pid == pid && $0.layer == 0 && abs($0.frame.minX - frame.minX) < 3 && abs($0.frame.minY - frame.minY) < 3 && abs($0.frame.width - frame.width) < 3 }
            .flatMap { isCovered($0) ? nil : $0 }
    }

    private static func isCovered(_ window: Veil.Window) -> Bool {
        let cover = Veil.now(fresh: true)
        return cover.windows.contains(window.id) || cover.apps.contains(window.pid)
    }

    /// Judged once more by the lists there are now: at the first hold, the apps and sites they protect come after the picture.
    static func mayLeave(_ window: Veil.Window, _ page: Veil.Page) -> Bool { Veil.cover([window]) { _ in page }.why.isEmpty }

    private static func capture(_ id: CGWindowID) -> Data? {
        let done = DispatchSemaphore(value: 0)
        var image: CGImage?
        SCShareableContent.getExcludingDesktopWindows(true, onScreenWindowsOnly: true) { content, _ in
            guard let window = content?.windows.first(where: { $0.windowID == id }) else { done.signal(); return }
            let size = ScreenStreamer.frameSize(display: window.frame.size, maxWidth: 0), how = SCStreamConfiguration()
            how.width = Int(size.width)
            how.height = Int(size.height)
            how.showsCursor = false
            SCScreenshotManager.captureImage(contentFilter: SCContentFilter(desktopIndependentWindow: window), configuration: how) { found, _ in
                image = found
                done.signal()
            }
        }
        _ = done.wait(timeout: .now() + 3)
        return image.flatMap(ScreenStreamer.jpeg)
    }

    func seen() -> [String: Any] {
        queue.sync {
            // What is in the picture is judged, not what the window shows now: they may have gone on to something else.
            guard let shot, Self.mayLeave(shot.window, shot.page), !shot.window.browser || shot.page.address != nil || !Self.isCovered(shot.window) else { return ["hidden": true] }
            let letter = SafetyGuard.isLetter(app: shot.window.names, browser: shot.window.browser, address: shot.page.address, title: shot.window.title)
            return ["image": shot.picture.base64EncodedString(), "app": app?.localizedName ?? "", "title": title, "personal": letter]
        }
    }

    func comeBack(_ done: @escaping (Bool) -> Void) {
        queue.async {
            let there = self.raise()
            DispatchQueue.main.async { done(there) }
        }
    }

    private func raise() -> Bool {
        guard let app, !app.isTerminated else { return false }
        if let window {
            var role: CFTypeRef?
            guard AXUIElementCopyAttributeValue(window, kAXRoleAttribute as CFString, &role) == .success else { return false }  // closed
            AXUIElementSetAttributeValue(window, kAXMinimizedAttribute as CFString, kCFBooleanFalse)
            AXUIElementPerformAction(window, kAXRaiseAction as CFString)
        }
        AXUIElementSetAttributeValue(AXUIElementCreateApplication(app.processIdentifier), kAXFrontmostAttribute as CFString, kCFBooleanTrue)
        let limit = Date().addingTimeInterval(1.5)
        while Date() < limit {
            if Inspector.frontApp()?.processIdentifier == app.processIdentifier { return true }
            usleep(50_000)
        }
        return false
    }
}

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

    private func take() {
        app = Inspector.frontApp()
        guard let app else { return }
        window = Inspector.frontWindow(of: app)
        title = Inspector.frontWindowTitle()
        guard CGPreflightScreenCaptureAccess(), SafetyGuard().frontIsProtected() == nil, let frame = Inspector.frontWindowFrame(),
              let there = Self.inFront(app.processIdentifier, frame) else { return }
        let page = page(there)
        guard let picture = Self.capture(there.id), let after = Self.inFront(app.processIdentifier, frame), after.id == there.id else { return }
        // Another page may have come while it was taken.
        let now = self.page(after)
        guard !there.browser || (now.address ?? after.title) == (page.address ?? there.title), Self.mayLeave(after, now) else { return }
        shot = (picture, there, page)
    }

    private func page(_ there: Veil.Window) -> Veil.Page {
        there.browser ? window.map { Veil.read($0, until: Date().addingTimeInterval(0.5)) } ?? .init() : .init()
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
            guard let shot, Self.mayLeave(shot.window, shot.page), !Self.isCovered(shot.window) else { return ["hidden": true] }
            return ["image": shot.picture.base64EncodedString(), "app": app?.localizedName ?? "", "title": title]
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

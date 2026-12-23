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
    private var picture: Data?

    init() { queue.async { self.take() } }

    private func take() {
        app = Inspector.frontApp()
        guard let app else { return }
        window = Inspector.frontWindow(of: app)
        title = Inspector.frontWindowTitle()
        guard CGPreflightScreenCaptureAccess(), SafetyGuard().frontIsProtected() == nil, let frame = Inspector.frontWindowFrame() else { return }
        picture = Self.capture(app.processIdentifier, frame)
    }

    private static func capture(_ pid: pid_t, _ frame: CGRect) -> Data? {
        let done = DispatchSemaphore(value: 0)
        var image: CGImage?
        SCShareableContent.getExcludingDesktopWindows(true, onScreenWindowsOnly: true) { content, _ in
            guard let window = content?.windows.first(where: { $0.owningApplication?.processID == pid && $0.windowLayer == 0
                && abs($0.frame.minX - frame.minX) < 3 && abs($0.frame.minY - frame.minY) < 3 && abs($0.frame.width - frame.width) < 3 }) else { done.signal(); return }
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
            guard let picture else { return ["hidden": true] }
            return ["image": picture.base64EncodedString(), "app": app?.localizedName ?? "", "title": title]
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

import Carbon
import Foundation

/// A system-wide keyboard shortcut (Carbon hot key: works from any app, needs no permission).
final class HotKey {
    /// Down or up, and when (seconds since the Mac started).
    typealias Handler = (_ down: Bool, _ at: TimeInterval) -> Void
    private static var handlers: [UInt32: Handler] = [:]
    private static var installed = false
    private static var nextID: UInt32 = 1
    private var reference: EventHotKeyRef?

    init?(keyCode: UInt32, modifiers: UInt32, handler: @escaping Handler) {
        let identifier = HotKey.listen(handler)
        guard HotKey.installed else { return nil }
        let hotKeyID = EventHotKeyID(signature: OSType(0x5441_4C41), id: identifier)  // 'TALA'
        let status = RegisterEventHotKey(keyCode, modifiers, hotKeyID, GetApplicationEventTarget(), 0, &reference)
        if status != noErr { return nil }
    }

    private static func listen(_ handler: @escaping Handler) -> UInt32 {
        let identifier = nextID
        nextID += 1
        handlers[identifier] = handler
        if !installed {
            let kinds = [kEventHotKeyPressed, kEventHotKeyReleased].map { EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32($0)) }
            let status = InstallEventHandler(GetApplicationEventTarget(), { _, event, _ -> OSStatus in
                var hotKeyID = EventHotKeyID()
                let result = GetEventParameter(event, EventParamName(kEventParamDirectObject),
                                               EventParamType(typeEventHotKeyID), nil,
                                               MemoryLayout<EventHotKeyID>.size, nil, &hotKeyID)
                if result == noErr {
                    let id = hotKeyID.id, down = GetEventKind(event) == UInt32(kEventHotKeyPressed), at = GetEventTime(event)
                    DispatchQueue.main.async { HotKey.handlers[id]?(down, at) }
                }
                return noErr
            }, kinds.count, kinds, nil, nil)
            installed = status == noErr
        }
        return identifier
    }

    /// Self-test: macOS's own events, sent to this app alone; no shortcut is taken from anyone.
    static func test(_ handler: @escaping Handler) -> Handler {
        let identifier = listen(handler)
        return { down, at in
            var event: EventRef?
            var hotKeyID = EventHotKeyID(signature: OSType(0x5441_4C41), id: identifier)
            CreateEvent(nil, OSType(kEventClassKeyboard), UInt32(down ? kEventHotKeyPressed : kEventHotKeyReleased), at, 0, &event)
            SetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), MemoryLayout<EventHotKeyID>.size, &hotKeyID)
            SendEventToEventTarget(event, GetApplicationEventTarget())
        }
    }

    /// A shortcut of macOS itself (⌃ Space changes the keyboard layout when there are several): registering it
    /// succeeds all the same, but the key goes to macOS.
    static func keptByMacOS(_ keyCode: UInt32, _ modifiers: UInt32, among keys: [[String: Any]]? = nil) -> Bool {
        var list: Unmanaged<CFArray>?
        let all = keys ?? (CopySymbolicHotKeys(&list) == noErr ? list?.takeRetainedValue() as? [[String: Any]] : nil) ?? []
        return all.contains { key in
            let number = { (name: String) in (key[name] as? NSNumber)?.uint32Value }
            return number(kHISymbolicHotKeyCode) == keyCode && number(kHISymbolicHotKeyModifiers) == modifiers
                && number(kHISymbolicHotKeyEnabled) == 1
        }
    }

    deinit {
        if let reference { UnregisterEventHotKey(reference) }
    }
}

import Carbon
import Foundation

/// A system-wide keyboard shortcut (Carbon hot key: works from any app, needs no permission).
final class HotKey {
    private static var handlers: [UInt32: (Date) -> Void] = [:]
    private static var installed = false
    private static var nextID: UInt32 = 1
    private var reference: EventHotKeyRef?

    init?(keyCode: UInt32, modifiers: UInt32, handler: @escaping (_ pressed: Date) -> Void) {
        let identifier = HotKey.nextID
        HotKey.nextID += 1
        HotKey.handlers[identifier] = handler
        if !HotKey.installed {
            var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
            let status = InstallEventHandler(GetApplicationEventTarget(), { _, event, _ -> OSStatus in
                var hotKeyID = EventHotKeyID()
                let result = GetEventParameter(event, EventParamName(kEventParamDirectObject),
                                               EventParamType(typeEventHotKeyID), nil,
                                               MemoryLayout<EventHotKeyID>.size, nil, &hotKeyID)
                if result == noErr {
                    let id = hotKeyID.id, pressed = Date(timeIntervalSinceNow: GetEventTime(event) - GetCurrentEventTime())
                    DispatchQueue.main.async { HotKey.handlers[id]?(pressed) }
                }
                return noErr
            }, 1, &spec, nil, nil)
            if status != noErr { return nil }
            HotKey.installed = true
        }
        let hotKeyID = EventHotKeyID(signature: OSType(0x5441_4C41), id: identifier)  // 'TALA'
        let status = RegisterEventHotKey(keyCode, modifiers, hotKeyID, GetApplicationEventTarget(), 0, &reference)
        if status != noErr { return nil }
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

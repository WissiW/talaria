import Carbon
import Foundation

/// A system-wide keyboard shortcut (Carbon hot key: works from any app, needs no permission).
final class HotKey {
    private static var handlers: [UInt32: () -> Void] = [:]
    private static var installed = false
    private static var nextID: UInt32 = 1
    private var reference: EventHotKeyRef?

    init?(keyCode: UInt32, modifiers: UInt32, handler: @escaping () -> Void) {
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
                    let id = hotKeyID.id
                    DispatchQueue.main.async { HotKey.handlers[id]?() }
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

    deinit {
        if let reference { UnregisterEventHotKey(reference) }
    }
}

import AppKit
import Carbon
import CoreGraphics

/// Marks Talaria's own synthetic events so the input monitor can tell them from the user's.
let talariaEventTag: Int64 = 0x5441_4C41

/// The hands: real cursor, real clicks and keystrokes. Keyboard shortcuts follow the
/// current keyboard layout (AZERTY included), so cmd+a really is Select All.
final class Actuator {
    var cursorSeconds = 0.35
    var onCursor: ((CGPoint) -> Void)?
    var board = NSPasteboard.general
    var testPost: ((CGEvent) -> Void)?  // self-test: the events are caught here, none reaches the Mac
    private let source = CGEventSource(stateID: .hidSystemState)
    private var layoutMap: [Character: CGKeyCode] = [:]
    private var shifted: Set<Character> = []   // characters this layout only gives with Shift (digits on AZERTY)
    private var optioned: Set<Character> = []  // characters it only gives with Option ([ ] { } | \ ~ on AZERTY)
    private var layoutID = ""

    func position() -> CGPoint { CGEvent(source: nil)?.location ?? .zero }

    private(set) var postedAt = Date.distantPast   // the last gesture sent: it counts as a touch for macOS, not for us

    private func post(_ event: CGEvent?) {
        guard let event else { return }
        event.setIntegerValueField(.eventSourceUserData, value: talariaEventTag)
        postedAt = Date()
        if let testPost { testPost(event); return }
        event.post(tap: .cghidEventTap)
    }

    /// How long the glide takes: like a hand (Fitts), a short way is quick, a long one takes the whole
    /// `cursorSeconds` (35 % of it next door, 75 % across a toolbar, all of it beyond ~450 points).
    static func glideSeconds(distance: CGFloat, full: Double) -> Double {
        guard distance > 2 else { return 0 }
        return full * min(1, 0.35 + 0.2 * log2(1 + Double(distance) / 50))
    }

    /// Seconds until a click at `point` lands: the glide there, and the hand's rest when it travels.
    func glide(to point: CGPoint) -> Double {
        let distance = hypot(point.x - position().x, point.y - position().y)
        return Actuator.glideSeconds(distance: distance, full: cursorSeconds) + (distance > 2 ? 0.08 : 0)
    }

    func move(to target: CGPoint) {
        let start = position()
        let seconds = Actuator.glideSeconds(distance: hypot(target.x - start.x, target.y - start.y), full: cursorSeconds)
        let steps = max(1, Int(seconds * 90))
        for step in 1...steps {
            let t = Double(step) / Double(steps)
            let eased = t < 0.5 ? 2 * t * t : 1 - pow(-2 * t + 2, 2) / 2
            let point = CGPoint(x: start.x + (target.x - start.x) * eased, y: start.y + (target.y - start.y) * eased)
            post(CGEvent(mouseEventSource: source, mouseType: .mouseMoved, mouseCursorPosition: point, mouseButton: .left))
            onCursor?(point)
            usleep(useconds_t(max(1_000, seconds / Double(steps) * 1_000_000)))
        }
    }

    /// False when `proceed` said no once the pointer had arrived: the press never left (stopped on the way).
    @discardableResult
    func click(at point: CGPoint, right: Bool = false, count: Int = 1, flags: CGEventFlags = [],
               proceed: () -> Bool = { true }) -> Bool {
        let travelled = hypot(position().x - point.x, position().y - point.y) > 2
        move(to: point)
        // A hand rests a moment before it presses: controls shown only under the pointer (a notification's close
        // button, a row's actions, a toolbar that fades in) appear, and the press lands on them, not on what is beneath.
        if travelled { usleep(80_000) }
        guard proceed() else { return false }
        let button: CGMouseButton = right ? .right : .left
        let down: CGEventType = right ? .rightMouseDown : .leftMouseDown
        let up: CGEventType = right ? .rightMouseUp : .leftMouseUp
        for n in 1...max(1, min(3, count)) {
            let press = CGEvent(mouseEventSource: source, mouseType: down, mouseCursorPosition: point, mouseButton: button)
            press?.setIntegerValueField(.mouseEventClickState, value: Int64(n))
            if !flags.isEmpty { press?.flags = flags }  // shift-click extends a selection, cmd-click adds to it
            post(press)
            usleep(25_000)
            let release = CGEvent(mouseEventSource: source, mouseType: up, mouseCursorPosition: point, mouseButton: button)
            release?.setIntegerValueField(.mouseEventClickState, value: Int64(n))
            if !flags.isEmpty { release?.flags = flags }
            post(release)
            usleep(60_000)
        }
        return true
    }

    func drag(from start: CGPoint, to end: CGPoint) {
        move(to: start)
        post(CGEvent(mouseEventSource: source, mouseType: .leftMouseDown, mouseCursorPosition: start, mouseButton: .left))
        usleep(80_000)
        let steps = 24
        for step in 1...steps {
            let t = Double(step) / Double(steps)
            let point = CGPoint(x: start.x + (end.x - start.x) * t, y: start.y + (end.y - start.y) * t)
            post(CGEvent(mouseEventSource: source, mouseType: .leftMouseDragged, mouseCursorPosition: point, mouseButton: .left))
            onCursor?(point)
            usleep(12_000)
        }
        post(CGEvent(mouseEventSource: source, mouseType: .leftMouseUp, mouseCursorPosition: end, mouseButton: .left))
    }

    func scroll(at point: CGPoint, direction: String, amount: Int) {
        move(to: point)
        let lines = Int32(max(1, min(50, amount)))
        var vertical: Int32 = 0
        var horizontal: Int32 = 0
        switch direction {
        case "up": vertical = lines
        case "down": vertical = -lines
        case "left": horizontal = lines
        default: horizontal = -lines
        }
        post(CGEvent(scrollWheelEvent2Source: source, units: .line, wheelCount: 2, wheel1: vertical, wheel2: horizontal, wheel3: 0))
    }

    /// Puts a text in; returns an error message, or nil. With `keys`, nothing that takes text has the keyboard (a
    /// calculator, a game, a canvas): real keys, one by one. Several lines are pasted: typed, each line break would be
    /// a Return, and a chat sends on Return.
    func enter(_ text: String, keys: Bool = false, pasted: Bool = false) -> String? {
        let lines = text.contains(where: \.isNewline)
        if keys, !lines, keyNames(text) != nil { return typeKeys(text) }
        if lines || pasted { paste(text) } else { self.type(text) }
        return nil
    }

    /// Types a calculation key by key: Calculator reads real keys, not pasted characters.
    private func typeKeys(_ text: String) -> String? {
        for name in keyNames(text) ?? [] {
            if let error = press(name) { return error }
            usleep(25_000)
        }
        return nil
    }

    /// The key to press for each character, or nil when one has no key of its own on this keyboard (an accent,
    /// an emoji): such text goes in as Unicode instead. Math signs become the keys apps take for them.
    private func keyNames(_ text: String) -> [String]? {
        let same: [Character: String] = ["×": "*", "÷": "/", "−": "-", "–": "-"]
        var names: [String] = []
        for character in text {
            let name = character == " " ? "space" : character == "\t" ? "tab"
                : character == "+" ? "plus" : (same[character] ?? String(character))
            guard keyCode(for: name) != nil else { return nil }
            names.append(name)
        }
        return names
    }

    private let clipboard = NSLock()
    private var kept: (items: [NSPasteboardItem], count: Int, at: Date)?  // what the user had copied, while the clipboard holds our text
    private static let hold = 1.5  // a slow app (Electron, Word) reads the clipboard well after ⌘V

    /// Puts the text in at once through the clipboard (⌘V), then gives the user back what they had copied.
    func paste(_ text: String) {
        let board = self.board
        clipboard.lock()
        // Everything the user had copied (an image, a file, rich text), not only its plain text. Right after another
        // paste the clipboard still holds Talaria's own text: what the user had copied is what that paste kept.
        let before: [NSPasteboardItem] = kept?.count == board.changeCount ? kept?.items ?? [] : (board.pasteboardItems ?? []).map { item in
            let copy = NSPasteboardItem()
            for type in item.types { if let data = item.data(forType: type) { copy.setData(data, forType: type) } }
            return copy
        }
        // Not for the user's other devices, nor for a clipboard manager to keep (nspasteboard.org).
        board.prepareForNewContents(with: .currentHostOnly)
        board.setString(text, forType: .string)
        for mark in ["org.nspasteboard.TransientType", "org.nspasteboard.AutoGeneratedType"] { board.setData(Data(), forType: .init(mark)) }
        let mine = board.changeCount
        kept = (before, mine, Date())
        clipboard.unlock()
        _ = press("cmd+v")
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.hold) { self.giveBack(mine) }
    }

    /// The user's own copy is back on the clipboard, unless they copied something meanwhile or another paste followed.
    private func giveBack(_ paste: Int) {
        clipboard.lock(); defer { clipboard.unlock() }
        guard let kept, kept.count == paste, board.changeCount == paste else { return }
        self.kept = nil
        board.clearContents()
        if !kept.items.isEmpty { board.writeObjects(kept.items) }
    }

    /// Before a ⌘V of the plan's own, right after Talaria's: that one is about what the user had copied. The first paste has its time first.
    func settleClipboard(stopped: () -> Bool) {
        clipboard.lock(); let pending = kept; clipboard.unlock()
        guard let pending else { return }
        while board.changeCount == pending.count, Date() < pending.at.addingTimeInterval(Self.hold) {
            if stopped() { return }
            usleep(50_000)
        }
        giveBack(pending.count)
    }

    /// « cmd+v », « cmd+shift+v », « alt+shift+cmd+v »: the shortcuts that paste.
    static func pastes(_ combo: String) -> Bool {
        let parts = SafetyGuard.normalizedCombo(combo).split(separator: "+")
        return parts.last == "v" && parts.dropLast().contains("cmd")
    }

    /// Types one line (accents, emoji) as Unicode.
    private func type(_ text: String) {
        // Chunks of at most 16 UTF-16 units that never cut a character (an emoji, a flag) in two.
        var chunks: [[UInt16]] = [[]]
        for character in text {
            let units = Array(String(character).utf16)
            if chunks[chunks.count - 1].count + units.count > 16, !chunks[chunks.count - 1].isEmpty { chunks.append([]) }
            chunks[chunks.count - 1].append(contentsOf: units)
        }
        for chunk in chunks where !chunk.isEmpty {
            for keyDown in [true, false] {
                let event = CGEvent(keyboardEventSource: source, virtualKey: 0, keyDown: keyDown)
                event?.flags = []
                chunk.withUnsafeBufferPointer { buffer in
                    event?.keyboardSetUnicodeString(stringLength: buffer.count, unicodeString: buffer.baseAddress)
                }
                post(event)
            }
            usleep(12_000)
        }
    }

    /// A modifier as models and people write it ("cmd", "⌘", "Command", "win"…), or nil.
    static func modifierFlag(_ raw: String) -> CGEventFlags? {
        switch raw.trimmingCharacters(in: .whitespaces).lowercased() {
        case "cmd", "command", "meta", "super", "win", "windows", "⌘": return .maskCommand
        case "shift", "⇧": return .maskShift
        case "alt", "option", "opt", "⌥": return .maskAlternate
        case "ctrl", "control", "ctl", "⌃": return .maskControl
        case "fn": return .maskSecondaryFn
        default: return nil
        }
    }

    /// Keys held during a click: "shift", "cmd+shift", "⌘"… Unknown names are an error, not a silent plain click.
    static func clickFlags(_ combo: String) -> (CGEventFlags, String?) {
        var flags: CGEventFlags = []
        for part in combo.split(whereSeparator: { $0 == "+" || $0 == "," || $0 == " " }) where !part.isEmpty {
            guard let flag = modifierFlag(String(part)) else {
                return ([], "Touche à tenir inconnue : \(part). Utilise shift, cmd, alt ou ctrl.")
            }
            flags.insert(flag)
        }
        return (flags, nil)
    }

    /// The many spellings of one key: "arrow_down", "Down Arrow", "downarrow" → "down"; "pgdn" → "pagedown".
    static func keyName(_ raw: String) -> String {
        var name = raw.lowercased().filter { $0 != "_" && $0 != "-" && $0 != " " }
        if name.count > 5, name.hasPrefix("arrow") { name.removeFirst(5) }
        if name.count > 5, name.hasSuffix("arrow") { name.removeLast(5) }
        if name.count > 3, name.hasSuffix("key") { name.removeLast(3) }
        let aliases = ["pgdn": "pagedown", "pgdown": "pagedown", "pgup": "pageup", "spacebar": "space", "ret": "return",
                       "del": "forwarddelete", "bksp": "backspace", "back": "backspace", "↑": "up", "↓": "down",
                       "←": "left", "→": "right", "⏎": "return", "↩": "return", "⇥": "tab", "⎋": "escape", "⌫": "delete"]
        return aliases[name] ?? name
    }

    /// "cmd+shift+4", "return", "tab", "escape"… Returns an error message, or nil when pressed.
    func press(_ combo: String) -> String? {
        let parts = combo.lowercased().split(separator: "+").map { $0.trimmingCharacters(in: .whitespaces) }
        guard let last = parts.last, !last.isEmpty else { return "Raccourci vide." }
        var flags: CGEventFlags = []
        for modifier in parts.dropLast() {
            guard let flag = Actuator.modifierFlag(modifier) else { return "Touche de modification inconnue : \(modifier)" }
            flags.insert(flag)
        }
        if ["click", "leftclick", "rightclick", "mouse"].contains(Actuator.keyName(last)) {
            return "Un clic n'est pas une touche : utilise click avec modifiers (par exemple shift ou cmd)."
        }
        let alias = Actuator.keyName(last)
        let keyName = last.count == 1 && Actuator.named[alias] == nil ? last : alias  // "-" stays a minus
        guard let code = keyCode(for: keyName) else { return "Touche inconnue : \(last)" }
        // "7" on an AZERTY keyboard is Shift + the è key. Shortcuts (cmd+…) keep the bare key, as people press them.
        if flags.isDisjoint(with: [.maskCommand, .maskControl, .maskAlternate]) {
            if needsShift(keyName) { flags.insert(.maskShift) }
            if needsOption(keyName) { flags.insert(.maskAlternate) }
        }
        let down = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: true)
        down?.flags = flags
        post(down)
        usleep(20_000)
        let up = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: false)
        up?.flags = flags
        post(up)
        return nil
    }

    static let named: [String: CGKeyCode] = [
        "return": 36, "enter": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51, "escape": 53, "esc": 53,
        "forwarddelete": 117, "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
        "left": 123, "right": 124, "down": 125, "up": 126,
        "arrowleft": 123, "arrowright": 124, "arrowdown": 125, "arrowup": 126,  // the names models often use
        "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101,
        "f10": 109, "f11": 103, "f12": 111,
    ]

    /// For the self-test: the key code a key name maps to on this Mac's keyboard layout.
    func debugKeyCode(_ name: String) -> CGKeyCode? { keyCode(for: name) }

    func needsOption(_ name: String) -> Bool {
        guard Actuator.named[name] == nil, name.count == 1, let character = name.first else { return false }
        refreshLayoutIfNeeded()
        return optioned.contains(character)
    }

    func needsShift(_ name: String) -> Bool {
        guard Actuator.named[name] == nil, name.count == 1 || name == "plus", let character = name == "plus" ? "+" : name.first else { return false }
        refreshLayoutIfNeeded()
        return shifted.contains(character)
    }

    private func keyCode(for name: String) -> CGKeyCode? {
        if let code = Actuator.named[name] { return code }
        if name == "plus" { refreshLayoutIfNeeded(); return layoutMap["+"] }  // "+" separates the keys of a shortcut
        guard name.count == 1, let character = name.first else { return nil }
        refreshLayoutIfNeeded()
        return layoutMap[character]
    }

    /// Character → key code for the keyboard layout in use, from the layout itself.
    private func refreshLayoutIfNeeded() {
        // macOS stops the app outright when the keyboard layout is read off the main thread.
        if Thread.isMainThread { readLayout() } else { DispatchQueue.main.sync { readLayout() } }
    }

    private func readLayout() {
        guard let source = TISCopyCurrentKeyboardLayoutInputSource()?.takeRetainedValue() else { return }
        var identifier = ""
        if let raw = TISGetInputSourceProperty(source, kTISPropertyInputSourceID) {
            identifier = Unmanaged<CFString>.fromOpaque(raw).takeUnretainedValue() as String
        }
        if identifier == layoutID, !layoutMap.isEmpty { return }
        layoutID = identifier
        layoutMap = [:]
        shifted = []
        optioned = []
        guard let rawLayout = TISGetInputSourceProperty(source, kTISPropertyUnicodeKeyLayoutData) else { return }
        let layoutData = Unmanaged<CFData>.fromOpaque(rawLayout).takeUnretainedValue() as Data
        layoutData.withUnsafeBytes { raw in
            guard let layout = raw.baseAddress?.assumingMemoryBound(to: UCKeyboardLayout.self) else { return }
            let shiftState = UInt32((shiftKey >> 8) & 0xFF), optionState = UInt32((optionKey >> 8) & 0xFF)
            for modifierState in [UInt32(0), shiftState, optionState, shiftState | optionState] {
                for code in 0..<128 {
                    var deadKeys: UInt32 = 0
                    var length = 0
                    var characters = [UniChar](repeating: 0, count: 4)
                    let status = UCKeyTranslate(layout, UInt16(code), UInt16(kUCKeyActionDown), modifierState,
                                                UInt32(LMGetKbdType()), OptionBits(1 << kUCKeyTranslateNoDeadKeysBit),
                                                &deadKeys, characters.count, &length, &characters)
                    guard status == noErr, length > 0 else { continue }
                    let text = String(utf16CodeUnits: characters, count: length).lowercased()
                    if let character = text.first, layoutMap[character] == nil {
                        layoutMap[character] = CGKeyCode(code)
                        if modifierState & shiftState != 0 { shifted.insert(character) }
                        if modifierState & optionState != 0 { optioned.insert(character) }
                    }
                }
            }
        }
    }
}

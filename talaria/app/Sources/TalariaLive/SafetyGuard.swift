import AppKit
import ApplicationServices

/// What is in front, what is under a point, and whether Talaria may look or act there.
enum Inspector {
    /// The app whose window is under a screen point, Talaria's own windows (pill, drawings) skipped.
    static func pidUnder(_ point: CGPoint) -> pid_t? {
        let own = ProcessInfo.processInfo.processIdentifier
        guard let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
                as? [[String: Any]] else { return nil }
        for window in windows {  // front to back
            guard let pid = (window[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value, pid != own,
                  ((window[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1) > 0.01,
                  (window[kCGWindowOwnerName as String] as? String) != "Window Server",
                  // The Dock, the menu bar and notch apps keep see-through windows over the whole screen.
                  !(20...30).contains((window[kCGWindowLayer as String] as? NSNumber)?.intValue ?? 0),
                  let boundsInfo = window[kCGWindowBounds as String] as? NSDictionary,
                  let bounds = CGRect(dictionaryRepresentation: boundsInfo), bounds.contains(point) else { continue }
            return pid
        }
        return nil
    }

    /// Whether this app has a visible window of its own at the point, at any level: Notification Center's banners,
    /// floating panels and popovers live above the normal windows, in the levels pidUnder leaves out.
    static func owns(_ pid: pid_t, at point: CGPoint) -> Bool {
        guard let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
                as? [[String: Any]] else { return false }
        return windows.contains { window in
            (window[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid
                && ((window[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1) > 0.01
                && (window[kCGWindowBounds as String] as? NSDictionary).flatMap { CGRect(dictionaryRepresentation: $0) }?
                    .contains(point) == true
        }
    }

    /// The app whose menu bar is at this point of the main screen, if there is one.
    private static func menuBarPid(at point: CGPoint) -> pid_t? {
        guard let app = frontApp() else { return nil }
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(AXUIElementCreateApplication(app.processIdentifier), kAXMenuBarAttribute as CFString,
                                            &value) == .success, let value, CFGetTypeID(value) == AXUIElementGetTypeID(),
              let frame = Snapper.attributes(of: unsafeBitCast(value, to: AXUIElement.self)).frame,
              frame.contains(point) else { return nil }
        return app.processIdentifier
    }

    /// The accessibility element under a screen point, looking through Talaria's own overlay.
    static func element(at point: CGPoint) -> AXUIElement? {
        var element: AXUIElement?
        // The menu bar is drawn by the system: the window list gives whatever lies behind it, so ask its app.
        if let pid = menuBarPid(at: point) ?? pidUnder(point) {
            let app = AXUIElementCreateApplication(pid)
            AXUIElementSetMessagingTimeout(app, 0.5)
            if AXUIElementCopyElementAtPosition(app, Float(point.x), Float(point.y), &element) == .success, let element {
                return element
            }
        }
        let system = AXUIElementCreateSystemWide()
        guard AXUIElementCopyElementAtPosition(system, Float(point.x), Float(point.y), &element) == .success,
              let element else { return nil }
        var pid: pid_t = 0
        AXUIElementGetPid(element, &pid)
        return pid == ProcessInfo.processInfo.processIdentifier ? nil : element
    }

    /// Label of the control at a screen point (accessibility title, description or value).
    static let toggleRoles: Set<String> = ["AXCheckBox", "AXRadioButton", "AXSwitch", "AXToggle", "AXMenuItemCheckbox"]

    /// A box, a switch or a choice under the point and whether it is on (its value, 1 or 0); nil for any other control.
    /// Walks up from a label or an image inside it.
    static func toggle(at point: CGPoint) -> (role: String, on: Bool)? {
        guard var node = element(at: point) else { return nil }
        for _ in 0..<3 {
            let role = string(node, kAXRoleAttribute) ?? ""
            let subrole = string(node, kAXSubroleAttribute) ?? ""
            if toggleRoles.contains(role) || toggleRoles.contains(subrole) {
                var value: CFTypeRef?
                guard AXUIElementCopyAttributeValue(node, kAXValueAttribute as CFString, &value) == .success,
                      let number = value as? NSNumber else { return nil }
                return (role, number.intValue != 0)
            }
            var parent: CFTypeRef?
            guard AXUIElementCopyAttributeValue(node, kAXParentAttribute as CFString, &parent) == .success, let parent,
                  CFGetTypeID(parent) == AXUIElementGetTypeID() else { return nil }
            node = unsafeBitCast(parent, to: AXUIElement.self)
        }
        return nil
    }

    /// The native button, box or choice that `node` is or is part of, when the app itself can press it.
    /// Not in a web page (its buttons often listen to the mouse alone), nor a menu (its app would wait in it).
    static func pressable(_ node: AXUIElement) -> AXUIElement? {
        var found: AXUIElement?
        var node = node
        for depth in 0..<40 {
            let role = string(node, kAXRoleAttribute) ?? ""
            if role == "AXWebArea" { return nil }
            if found == nil, depth < 3, ["AXButton", "AXCheckBox", "AXRadioButton"].contains(role) {
                var actions: CFArray?
                var enabled: CFTypeRef?
                guard AXUIElementCopyActionNames(node, &actions) == .success, (actions as? [String])?.contains(kAXPressAction) == true,
                      AXUIElementCopyAttributeValue(node, kAXEnabledAttribute as CFString, &enabled) != .success || (enabled as? Bool) != false
                else { return nil }
                found = node
            }
            if found == nil && depth >= 2 { return nil }
            if role == "AXWindow" || role == "AXApplication" { return found }
            var parent: CFTypeRef?
            guard AXUIElementCopyAttributeValue(node, kAXParentAttribute as CFString, &parent) == .success, let parent,
                  CFGetTypeID(parent) == AXUIElementGetTypeID() else { return nil }  // not known to be outside a page
            node = unsafeBitCast(parent, to: AXUIElement.self)
        }
        return nil
    }

    static func pressable(at point: CGPoint) -> AXUIElement? { element(at: point).flatMap { pressable($0) } }

    /// The control is in the window the user works in: a real click elsewhere would bring its window forward, a press may not.
    static func inFront(_ control: AXUIElement) -> Bool {
        var pid: pid_t = 0
        guard AXUIElementGetPid(control, &pid) == .success, pid == frontApp()?.processIdentifier else { return false }
        var window: CFTypeRef?, focused: CFTypeRef?
        guard AXUIElementCopyAttributeValue(control, kAXWindowAttribute as CFString, &window) == .success, let window,
              AXUIElementCopyAttributeValue(AXUIElementCreateApplication(pid), kAXFocusedWindowAttribute as CFString, &focused) == .success,
              let focused else { return false }
        return CFEqual(window, focused)
    }

    enum Press { case done, refused, unsure }

    /// Pressed by its app, the pointer left where it is. Only `refused` is sure to have done nothing: some apps answer
    /// an error after having pressed, and a real click on top would press twice.
    static func press(_ control: AXUIElement) -> Press {
        AXUIElementSetMessagingTimeout(control, 1)
        switch AXUIElementPerformAction(control, kAXPressAction as CFString) {
        case .success: return .done
        case .actionUnsupported, .invalidUIElement, .notImplemented, .apiDisabled, .illegalArgument: return .refused
        default: return .unsure
        }
    }

    static func label(at point: CGPoint) -> String {
        guard let element = element(at: point) else { return "" }
        var parts = texts(of: element)
        let role = string(element, kAXRoleAttribute) ?? ""
        // A text or image inside a button: the button holds the meaningful name.
        if parts.isEmpty || role == kAXStaticTextRole || role == kAXImageRole {
            var parent: CFTypeRef?
            if AXUIElementCopyAttributeValue(element, kAXParentAttribute as CFString, &parent) == .success, let parent {
                parts += texts(of: unsafeBitCast(parent, to: AXUIElement.self))
            }
        }
        return String(parts.joined(separator: " ").prefix(200))
    }

    /// What a click at this point lands on, for the choice between a yes and a few seconds: the smallest control, then the
    /// buttons, links and menus that hold it. Not what a field or a text area contains. And the roles up to its window.
    static func names(at point: CGPoint) -> (names: [Consent.Named], roles: [String]) {
        guard var node = element(at: point) else { return ([], []) }
        var names: [Consent.Named] = [], roles: [String] = []
        for depth in 0..<40 {
            let role = string(node, kAXRoleAttribute) ?? "", kind = ElementMap.kind(role)
            roles.append(role)
            if let subrole = string(node, kAXSubroleAttribute) { roles.append(subrole) }
            if role == "AXWindow" || role == "AXApplication" { break }
            if depth == 0 || depth < 4 && ["bouton", "lien", "menu"].contains(kind) {
                let own = [kAXTitleAttribute, kAXDescriptionAttribute, kAXHelpAttribute] + (kind == "texte" ? [kAXValueAttribute] : [])
                let name = own.compactMap { string(node, $0) }.first { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
                    ?? (kind == "bouton" || kind == "lien" ? Snapper.childText(of: node) : "")
                if !name.isEmpty || depth == 0 && kind == "champ" { names.append((kind, String(name.prefix(200)))) }
            }
            var parent: CFTypeRef?
            guard AXUIElementCopyAttributeValue(node, kAXParentAttribute as CFString, &parent) == .success, let parent,
                  CFGetTypeID(parent) == AXUIElementGetTypeID() else { break }
            node = unsafeBitCast(parent, to: AXUIElement.self)
        }
        return (names, roles)
    }

    private static func texts(of element: AXUIElement) -> [String] {
        [kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute, kAXHelpAttribute]
            .compactMap { string(element, $0) }
            .filter { !$0.isEmpty }
    }

    private static func string(_ element: AXUIElement, _ attribute: String) -> String? {
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(element, attribute as CFString, &value) == .success else { return nil }
        return value as? String
    }

    /// The app in front, asked afresh. NSWorkspace.frontmostApplication can keep naming the previous app for
    /// seconds here: Talaria then read, checked and clicked the wrong one. Accessibility knows the app that has
    /// the keyboard; failing that (or if it is Talaria's own pill), the topmost ordinary window tells.
    static func frontApp() -> NSRunningApplication? {
        let own = ProcessInfo.processInfo.processIdentifier
        let system = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(system, 0.3)
        var value: CFTypeRef?
        if AXUIElementCopyAttributeValue(system, kAXFocusedApplicationAttribute as CFString, &value) == .success, let value,
           CFGetTypeID(value) == AXUIElementGetTypeID() {
            var pid: pid_t = 0
            if AXUIElementGetPid(unsafeBitCast(value, to: AXUIElement.self), &pid) == .success, pid != own,
               let app = NSRunningApplication(processIdentifier: pid) { return app }
        }
        let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
            as? [[String: Any]] ?? []
        for window in windows where (window[kCGWindowLayer as String] as? NSNumber)?.intValue == 0 {
            guard let pid = (window[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value, pid != own,
                  let app = NSRunningApplication(processIdentifier: pid), app.activationPolicy != .prohibited else { continue }
            return app
        }
        return NSWorkspace.shared.frontmostApplication
    }

    /// Whether the control that has the keyboard takes text (a field, a text area, an editable web page). Where none
    /// does (a calculator, a game, a canvas), only real key presses reach the app: Unicode strings are dropped.
    static func textHasFocus() -> Bool {
        let system = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(system, 0.3)
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(system, kAXFocusedUIElementAttribute as CFString, &value) == .success, let value,
              CFGetTypeID(value) == AXUIElementGetTypeID() else { return true }   // unknown: keep the usual way
        let element = unsafeBitCast(value, to: AXUIElement.self)
        let role = string(element, kAXRoleAttribute) ?? ""
        if ["AXTextField", "AXTextArea", "AXSearchField", "AXComboBox", "AXWebArea"].contains(role) { return true }
        var settable: DarwinBoolean = false
        AXUIElementIsAttributeSettable(element, kAXValueAttribute as CFString, &settable)
        return settable.boolValue
    }

    /// The text in the control that has the keyboard (a field, a text area), or nil when it cannot be read
    /// (a password field, an app that does not say).
    static func focusedText() -> String? {
        let system = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(system, 0.3)
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(system, kAXFocusedUIElementAttribute as CFString, &value) == .success, let value,
              CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
        let element = unsafeBitCast(value, to: AXUIElement.self)
        if string(element, kAXSubroleAttribute) == "AXSecureTextField" { return nil }
        return string(element, kAXValueAttribute)
    }

    /// Whether the text just typed is in the focused field: compared without case, spaces or punctuation that apps
    /// change on the fly (smart quotes, a capital after a full stop), on its last 40 letters.
    static func landed(_ typed: String, in field: String?, before: String? = nil) -> Bool {
        guard let field else { return false }
        let squeeze = { (text: String) in
            String(fold(text).unicodeScalars.filter(CharacterSet.alphanumerics.contains).map(Character.init))
        }
        let all = squeeze(typed), now = squeeze(field)
        if all.isEmpty {  // only emoji or signs: found as they are, and not already there before
            let raw = typed.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !raw.isEmpty, field.contains(raw) else { return false }
            if let before, before.contains(raw), before.count >= field.count { return false }
            return true
        }
        // Its end AND its start: a field that took the focus late lost the first words, and the end alone would pass.
        let tail = String(all.suffix(40)), head = String(all.prefix(20))
        guard !tail.isEmpty, now.contains(tail), now.contains(head) else { return false }
        // Already there before typing, with nothing added: that proves nothing about what was just typed.
        if let before { let was = squeeze(before); if was.contains(tail), was.count >= now.count { return false } }
        return true
    }

    /// Title of the focused window of the front app.
    static func frontWindowTitle() -> String {
        guard let app = frontApp() else { return "" }
        let element = AXUIElementCreateApplication(app.processIdentifier)
        var window: CFTypeRef?
        guard AXUIElementCopyAttributeValue(element, kAXFocusedWindowAttribute as CFString, &window) == .success,
              let window else { return "" }
        return string(unsafeBitCast(window, to: AXUIElement.self), kAXTitleAttribute) ?? ""
    }

    /// Frame of the focused window of the front app, in global screen points (top-left origin).
    static func frontWindowFrame() -> CGRect? {
        guard let app = frontApp() else { return nil }
        let element = AXUIElementCreateApplication(app.processIdentifier)
        var window: CFTypeRef?
        guard AXUIElementCopyAttributeValue(element, kAXFocusedWindowAttribute as CFString, &window) == .success,
              let window else { return nil }
        let ax = unsafeBitCast(window, to: AXUIElement.self)
        var position = CGPoint.zero
        var size = CGSize.zero
        var value: CFTypeRef?
        if AXUIElementCopyAttributeValue(ax, kAXPositionAttribute as CFString, &value) == .success, let value {
            AXValueGetValue(unsafeBitCast(value, to: AXValue.self), .cgPoint, &position)
        } else { return nil }
        value = nil
        if AXUIElementCopyAttributeValue(ax, kAXSizeAttribute as CFString, &value) == .success, let value {
            AXValueGetValue(unsafeBitCast(value, to: AXValue.self), .cgSize, &size)
        } else { return nil }
        return size.width > 20 && size.height > 20 ? CGRect(origin: position, size: size) : nil
    }

    /// Browsers, where "retour" means the previous page.
    static func frontIsBrowser() -> Bool {
        guard let id = frontApp()?.bundleIdentifier else { return false }
        return id == "com.apple.Safari" || chromeFamily[id] != nil || id == "org.mozilla.firefox"
    }

    private static let chromeFamily: [String: String] = [
        "com.google.Chrome": "Google Chrome", "com.brave.Browser": "Brave Browser", "com.microsoft.edgemac": "Microsoft Edge",
        "company.thebrowser.Browser": "Arc", "com.vivaldi.Vivaldi": "Vivaldi", "org.chromium.Chromium": "Chromium",
    ]

    /// Address of the page in front, for browsers that answer AppleScript (Safari and the Chrome family).
    static func frontURL() -> String? {
        guard let bundle = frontApp()?.bundleIdentifier else { return nil }
        let script: String
        if bundle == "com.apple.Safari" {
            script = "tell application \"Safari\" to return URL of front document"
        } else if let name = chromeFamily[bundle] {
            script = "tell application \"\(name)\" to return URL of active tab of front window"
        } else {
            return nil
        }
        var result: String?
        let work = {
            var error: NSDictionary?
            result = NSAppleScript(source: script)?.executeAndReturnError(&error).stringValue
        }
        if Thread.isMainThread { work() } else { DispatchQueue.main.sync(execute: work) }
        return result
    }
}

enum Verdict {
    case allow
    case block(String)
    case confirm(String)  // what is about to happen, for the countdown banner
    case ask(String, control: String, kind: String)  // the question the user says yes to first, the control's own name beside it; "pay" or "delete"
}

/// Talaria Live's rails: protected apps and sites stay hidden and untouched; a send waits a few seconds so the user can
/// cancel with Esc; a payment or a deletion waits for their yes.
final class SafetyGuard {
    private var cachedURL: (Date, String?, Int32)?

    private var settings: SettingsData { Settings.shared.data }

    /// The front window is a password manager, a bank or a tax portal: hide it from the model.
    func frontIsProtected() -> String? {
        guard let app = Inspector.frontApp() else { return nil }
        if protects([app.localizedName ?? "", app.bundleIdentifier ?? ""]) {
            return app.localizedName ?? app.bundleIdentifier ?? "app"
        }
        if let url = currentURL(for: app.processIdentifier), let domain = blockedDomain(in: url) { return domain }
        let title = fold(Inspector.frontWindowTitle())
        if let word = settings.blockedTitleWords.map(fold).first(where: { !$0.isEmpty && title.contains($0) }) { return word }
        return nil
    }

    /// True when one of these names is a password app: exact name or bundle ID, a versioned name ("1Password 8"),
    /// the start of a name an app search would complete ("1Pass"), or an ID that carries the name.
    func protects(_ names: [String]) -> Bool {
        let squeeze = { (text: String) in String(text.filter { $0.isLetter || $0.isNumber }) }
        let blocked = settings.blockedApps.map(fold).filter { !$0.isEmpty }
        for raw in names {
            let name = fold(raw).replacingOccurrences(of: "\\.(app|exe)$", with: "", options: .regularExpression)
            guard !name.isEmpty else { continue }
            let short = squeeze(name)
            for item in blocked {
                if name == item || name.hasPrefix(item + " ") { return true }
                let whole = squeeze(item)
                if short.count >= 3 && whole.hasPrefix(short) { return true }
                if whole.count >= 6 && !item.contains(".") && short.contains(whole) { return true }
            }
        }
        return false
    }

    private func currentURL(for pid: Int32) -> String? {
        if let cached = cachedURL, cached.2 == pid, Date().timeIntervalSince(cached.0) < 2 { return cached.1 }
        let url = Inspector.frontURL()
        cachedURL = (Date(), url, pid)
        return url
    }

    func blockedDomain(in text: String) -> String? {
        // "https://user@paypal.com/" is paypal.com: the user part of an address is dropped (an e-mail stays one).
        let lowered = text.lowercased().replacingOccurrences(of: "\\b([a-z][a-z0-9+.-]*://)[^/\\s@]*@", with: "$1",
                                                              options: .regularExpression)
        let pattern = "(?<![a-z0-9@.-])((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63})(?![a-z0-9-])"
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return nil }
        let range = NSRange(lowered.startIndex..., in: lowered)
        for match in regex.matches(in: lowered, range: range) {
            guard let hostRange = Range(match.range(at: 1), in: lowered) else { continue }
            let host = String(lowered[hostRange])
            for domain in settings.blockedDomains.map({ $0.lowercased() }) where host == domain || host.hasSuffix("." + domain) {
                return domain
            }
        }
        return nil
    }

    func confirmWord(in label: String) -> String? {
        let text = Consent.said(label)
        return settings.confirmWords.map(fold).first { Consent.holds(text, $0) }
    }

    /// Card numbers (Luhn) and IBANs (mod 97) are never typed by Talaria.
    static func paymentSecret(in text: String) -> String? {
        let digitsPattern = "(?<!\\d)(?:\\d[ .\\-\u{00A0}\u{202F}]?){12,18}\\d(?!\\d)"
        if let regex = try? NSRegularExpression(pattern: digitsPattern) {
            for match in regex.matches(in: text, range: NSRange(text.startIndex..., in: text)) {
                guard let range = Range(match.range, in: text) else { continue }
                let digits = text[range].filter(\.isNumber)
                if (13...19).contains(digits.count), luhn(String(digits)) { return L("un numéro de carte") }
            }
        }
        let ibanPattern = "\\b[A-Z]{2}\\d{2}(?:[ .\\-\u{00A0}\u{202F}]?[A-Z0-9]){11,30}"
        let upper = text.uppercased()
        if let regex = try? NSRegularExpression(pattern: ibanPattern) {
            for match in regex.matches(in: upper, range: NSRange(upper.startIndex..., in: upper)) {
                guard let range = Range(match.range, in: upper) else { continue }
                // The pattern may run on into the next word ("FR76… MERCI"): every length is tried.
                let raw = Array(upper[range].filter { $0.isLetter || $0.isNumber })
                if stride(from: min(raw.count, 34), through: 15, by: -1).contains(where: { ibanValid(String(raw[0..<$0])) }) {
                    return L("un IBAN")
                }
            }
        }
        return nil
    }

    private static func luhn(_ digits: String) -> Bool {
        var sum = 0
        for (index, character) in digits.reversed().enumerated() {
            guard var value = character.wholeNumberValue else { return false }
            if index % 2 == 1 {
                value *= 2
                if value > 9 { value -= 9 }
            }
            sum += value
        }
        return sum % 10 == 0
    }

    private static func ibanValid(_ candidate: String) -> Bool {
        let raw = candidate.replacingOccurrences(of: " ", with: "")
        guard (15...34).contains(raw.count) else { return false }
        let rearranged = raw.dropFirst(4) + raw.prefix(4)
        var remainder = 0
        for character in rearranged {
            guard let value = Int(String(character), radix: 36) else { return false }
            for digit in String(value) {
                remainder = (remainder * 10 + (digit.wholeNumberValue ?? 0)) % 97
            }
        }
        return remainder == 1
    }

    // MARK: Decisions

    private let confirmKeys: Set<String> = [
        "cmd+return", "cmd+shift+d", "ctrl+return", "cmd+delete", "cmd+backspace", "alt+cmd+delete", "alt+cmd+backspace",
        "shift+delete",
    ]

    private func normalizedCombo(_ keys: String) -> String {
        // "Control-Enter", "ctrl+return" and "return+ctrl" are all "ctrl+return".
        let aliases = ["command": "cmd", "meta": "cmd", "super": "cmd", "option": "alt", "opt": "alt",
                       "control": "ctrl", "enter": "return", "del": "delete", "esc": "escape"]
        let parts = keys.lowercased().split(whereSeparator: { "+- ".contains($0) }).map { aliases[String($0)] ?? String($0) }
        let mods: Set<String> = ["cmd", "ctrl", "alt", "shift", "fn"]
        return (Set(parts.filter(mods.contains)).sorted() + parts.filter { !mods.contains($0) }).joined(separator: "+")
    }

    private var frontIsMessaging: Bool {
        guard let bundle = Inspector.frontApp()?.bundleIdentifier else { return false }
        return settings.messagingApps.contains(bundle)
    }

    /// `target`: the control aimed at, when it is a known one; `front`: the window, read only when it decides.
    func check(tool: String, args: [String: Any], at point: CGPoint?, target: ScreenControl? = nil, front: () -> Front = { Front() }) -> Verdict {
        if let protected = frontIsProtected() {
            return .block(L("« %@ » est protégé : Talaria n'y touche pas. L'utilisateur le fait lui-même.", protected))
        }
        // A model with no brain between (Gemini) may say its intent in the user's language; any word but "none" is a reason to wait.
        let word = ((args["intent"] as? String) ?? "").trimmingCharacters(in: .whitespaces).lowercased(), meant = Consent.declared(word)
        let intent = ["", "none"].contains(word) ? "none" : word == "publish" ? word : meant.isEmpty ? "send" : meant
        let declared = ["send": "J'envoie : « %@ »", "delete": "Je supprime : « %@ »", "pay": "Je paie : « %@ »", "publish": "Je publie : « %@ »"][intent]
        let called = ((args["label"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let about = (args["about"] as? String) ?? ""
        /// The question to ask first, when this one needs a yes.
        func asked(_ under: [Consent.Named], waits: Bool, called: String = "", keys: String = "", typed: String = "", typing: Bool = false) -> Verdict? {
            // The model's own word for it. A control with no name is the icon it says it is.
            let place = under.first.map { $0.name.isEmpty && $0.kind != "champ" ? "" : $0.kind } ?? ""
            let under = under.filter { !$0.name.isEmpty }, names = under + (called.isEmpty ? [] : [(place, called)])
            var seen: Front?
            func look() -> Front {
                if seen == nil { seen = front() }
                return seen!
            }
            let web = Inspector.frontIsBrowser()
            let needs = Consent.needs(names, waits: waits, intent: intent, keys: keys, front: look, web: web, typing: typing)
            guard !needs.isEmpty else { return nil }
            let (text, control) = Consent.question(needs, under: under, called: called, keys: keys.isEmpty ? "" : Activity.keys(keys), typed: typed,
                                                   about: about, front: look(), web: web)
            return .ask(text, control: control, kind: needs)
        }
        /// What a click lands on: the control aimed at, and what is really under the point.
        func landed() -> (names: [Consent.Named], roles: [String]) {
            let under = point.map(Inspector.names(at:)) ?? (names: [], roles: [])
            return ((target.map { [(ElementMap.kind($0.role), $0.label == ElementMap.unnamed ? "" : $0.label)] } ?? []) + under.names, under.roles)
        }
        switch tool {
        case "click":
            let read = point.map(Inspector.label(at:)) ?? "", word = confirmWord(in: [called, read].joined(separator: " "))
            let under = landed(), right = (args["button"] as? String) == "right"   // opens a menu, whatever is under it
            if !right, let ask = asked(under.names, waits: declared != nil || word != nil, called: called) { return ask }
            if let declared { return .confirm(L(declared, shortLabel(args))) }
            if let word { return .confirm(L("Je clique sur « %@ »", shortLabel(args, fallback: word))) }
            if target == nil, read.isEmpty, Consent.namelessButton(under.roles) {
                return .confirm(called.isEmpty ? L("Je clique") : L("Je clique sur « %@ »", shortLabel(args)))
            }
        case "type_text":
            let text = (args["text"] as? String) ?? ""
            if let secret = SafetyGuard.paymentSecret(in: text) {
                return .block(L("Talaria ne tape jamais %@. L'utilisateur le saisit lui-même.", secret))
            }
            if let domain = blockedDomain(in: text) {
                return .block(L("%@ est un site protégé (banque, paiement ou impôts).", domain))
            }
            // The click into the field is a click like any other: typing "into" « Envoyer » is confirmed first.
            let field = [called, point.map(Inspector.label(at:)) ?? ""].joined(separator: " "), word = confirmWord(in: field)
            if ["pay", "delete"].contains(intent), let ask = asked([], waits: true, typed: text.isEmpty ? called : text) { return ask }
            if point != nil || !called.isEmpty, let ask = asked(landed().names, waits: word != nil, called: called) { return ask }
            if (args["submit"] as? Bool) == true, let ask = asked([], waits: false, keys: "return") { return ask }
            if declared == nil, let word { return .confirm(L("Je clique sur « %@ »", shortLabel(args, fallback: word))) }
            if let declared { return .confirm(L(declared, L("le texte saisi"))) }
            if (args["submit"] as? Bool) == true && frontIsMessaging { return .confirm(L("J'envoie le message")) }
        case "press_keys":
            let combo = normalizedCombo((args["keys"] as? String) ?? "")
            let waits = declared != nil || confirmKeys.contains(combo) || combo == "return" && frontIsMessaging
            if let ask = asked([], waits: waits, keys: combo, typing: Consent.textKeys.contains(combo) && Inspector.textHasFocus()) { return ask }
            if let declared { return .confirm(L(declared, Activity.keys(combo))) }
            if confirmKeys.contains(combo) { return .confirm(L("J'appuie sur %@ (envoi ou suppression)", Activity.keys(combo))) }
            if combo == "return" && frontIsMessaging { return .confirm(L("J'envoie le message")) }
        case "open_url":
            if let domain = blockedDomain(in: (args["url"] as? String) ?? "") {
                return .block(L("%@ est un site protégé (banque, paiement ou impôts).", domain))
            }
        case "open_app":
            if protects([(args["name"] as? String) ?? ""]) {
                return .block(L("« %@ » est protégé : Talaria ne l'ouvre pas.", args["name"] as? String ?? ""))
            }
        default:
            break
        }
        return .allow
    }

    private func shortLabel(_ args: [String: Any], fallback: String = "") -> String {
        let label = ((args["label"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return String((label.isEmpty ? fallback : label).prefix(40))
    }
}

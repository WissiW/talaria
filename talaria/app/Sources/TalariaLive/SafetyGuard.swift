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

    /// The names of the app whose window is at this point; nil when nothing tells.
    static func appUnder(_ point: CGPoint) -> [String]? {
        if let testAppUnder { return testAppUnder(point) }
        return pidUnder(point).flatMap { NSRunningApplication(processIdentifier: $0) }.map { Judge.names(of: $0) }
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
        if Veil.owner(at: point) != nil { return nil }
        guard let found = found(at: point) else { return nil }
        var pid: pid_t = 0   // a see-through window may have hidden whose it is
        return AXUIElementGetPid(found, &pid) == .success && NSRunningApplication(processIdentifier: pid).map(Veil.protects) == true ? nil : found
    }

    private static func found(at point: CGPoint) -> AXUIElement? {
        if let tree = Snapper.testTree {   // the smallest one there
            return tree.filter { $0.value.frame?.contains(point) == true }.min { $0.value.frame!.width * $0.value.frame!.height < $1.value.frame!.width * $1.value.frame!.height }?.key
        }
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
        if let testToggle { return ("AXCheckBox", testToggle) }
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

    static func pressable(at point: CGPoint) -> AXUIElement? { testPress != nil ? AXUIElementCreateSystemWide() : element(at: point).flatMap { pressable($0) } }

    /// The control is in the window the user works in: a real click elsewhere would bring its window forward, a press may not.
    static func inFront(_ control: AXUIElement) -> Bool {
        if testPress != nil { return true }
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
        if let testPress { return testPress() }
        AXUIElementSetMessagingTimeout(control, 1)
        switch AXUIElementPerformAction(control, kAXPressAction as CFString) {
        case .success: return .done
        case .actionUnsupported, .invalidUIElement, .notImplemented, .apiDisabled, .illegalArgument: return .refused
        default: return .unsure
        }
    }

    static func role(at point: CGPoint) -> String? { testUnder.map { $0(point).roles.first } ?? element(at: point).flatMap { string($0, kAXRoleAttribute) } }

    static func label(at point: CGPoint) -> String {
        if let testUnder { return testUnder(point).names.map(\.name).joined(separator: " ") }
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
        if let testUnder { return testUnder(point) }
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
                if !name.isEmpty || depth == 0 && ["champ", "case"].contains(kind) { names.append((kind, String(name.prefix(200)))) }
            }
            var parent: CFTypeRef?
            guard AXUIElementCopyAttributeValue(node, kAXParentAttribute as CFString, &parent) == .success, let parent,
                  CFGetTypeID(parent) == AXUIElementGetTypeID() else { break }
            node = unsafeBitCast(parent, to: AXUIElement.self)
        }
        return (names, roles)
    }

    /// The window at this point, when it is another app's than the one in front: a system dialog (« « Zoom » souhaite utiliser le micro »)
    /// takes no app's place.
    static func windowOver(_ point: CGPoint) -> (app: NSRunningApplication, window: AXUIElement, title: String)? {
        guard ElementMap.testWindow == nil, let pid = pidUnder(point), pid != frontApp()?.processIdentifier,
              let app = NSRunningApplication(processIdentifier: pid), let node = element(at: point) else { return nil }
        var window: CFTypeRef?
        guard AXUIElementCopyAttributeValue(node, kAXWindowAttribute as CFString, &window) == .success, let window,
              CFGetTypeID(window) == AXUIElementGetTypeID() else { return nil }
        let own = unsafeBitCast(window, to: AXUIElement.self)
        return (app, own, string(own, kAXTitleAttribute) ?? "")
    }

    private static func texts(of element: AXUIElement) -> [String] {
        [kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute, kAXHelpAttribute]
            .filter { $0 != kAXValueAttribute || string(element, kAXSubroleAttribute) != kAXSecureTextFieldSubrole }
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
        if let testWriting { return testWriting }
        if testField != nil { return true }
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

    static var testField: (() -> String?)?  // self-test: what the field that has the keyboard holds
    static var testWriting: Bool?
    static var testFocus: (() -> (name: String, roles: [String])?)?
    static var testUnder: ((CGPoint) -> (names: [Consent.Named], roles: [String]))?   // what is at a point, and whose window it is
    static var testAppUnder: ((CGPoint) -> [String]?)?
    @Locked static var testTitle: String? = nil
    static var testToggle: Bool?   // whether the switch at a point is on
    static var testPress: (() -> Press)?   // what an app answers when it is asked to press its button

    static var testHides = false            // self-test: it is one for a password

    /// The control under the point, or the one that has the keyboard, is a password's field.
    static func hidesText(at point: CGPoint?) -> Bool {
        if testHides || !SessionController.heedsMac { return testHides }   // a trial never depends on what this Mac shows
        return (point.map(element(at:)) ?? focused()).flatMap { string($0, kAXSubroleAttribute) } == "AXSecureTextField"
    }

    private static func focused() -> AXUIElement? {
        let system = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(system, 0.3)
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(system, kAXFocusedUIElementAttribute as CFString, &value) == .success, let value,
              CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
        return unsafeBitCast(value, to: AXUIElement.self)
    }

    /// Whether a text is being written: Delete takes a letter out of it. Not in a list, nor in a page as a whole, nor where nothing tells.
    static func writes() -> Bool {
        if let testWriting { return testWriting }
        if testField != nil { return true }
        guard let element = focused() else { return false }
        if ["AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"].contains(string(element, kAXRoleAttribute) ?? "") { return true }
        var settable: DarwinBoolean = false
        AXUIElementIsAttributeSettable(element, kAXValueAttribute as CFString, &settable)
        return settable.boolValue && string(element, kAXValueAttribute) != nil   // a slider holds a number
    }

    /// The control that has the keyboard: its name, and the roles from it up to its window; nil when it cannot be read.
    static func focus() -> (name: String, roles: [String])? {
        if let testFocus { return testFocus() }
        guard let element = focused() else { return nil }
        let own = [kAXTitleAttribute, kAXDescriptionAttribute, kAXPlaceholderValueAttribute], roles = roles(from: element)
        return (own.compactMap { string(element, $0) }.first { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
                    ?? (["bouton", "lien"].contains(ElementMap.kind(roles.first ?? "")) ? Snapper.childText(of: element) : ""), roles)
    }

    private static func roles(from element: AXUIElement) -> [String] {
        var node = element, roles: [String] = []
        for _ in 0..<40 {
            let role = string(node, kAXRoleAttribute) ?? ""
            roles += [role] + (string(node, kAXSubroleAttribute).map { [$0] } ?? [])
            var parent: CFTypeRef?
            guard !["AXWindow", "AXApplication"].contains(role), AXUIElementCopyAttributeValue(node, kAXParentAttribute as CFString, &parent) == .success,
                  let parent, CFGetTypeID(parent) == AXUIElementGetTypeID() else { break }
            node = unsafeBitCast(parent, to: AXUIElement.self)
        }
        return roles
    }

    /// The Dock's bin at this point, by the name it has there: `names(at:)` looks behind the Dock.
    static func dockBin(at point: CGPoint) -> String? {
        guard let dock = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.dock").first else { return nil }
        let app = AXUIElementCreateApplication(dock.processIdentifier)
        AXUIElementSetMessagingTimeout(app, 0.3)
        var element: AXUIElement?
        guard AXUIElementCopyElementAtPosition(app, Float(point.x), Float(point.y), &element) == .success, let element,
              string(element, kAXSubroleAttribute) == "AXTrashDockItem" else { return nil }
        return string(element, kAXTitleAttribute) ?? "Trash"
    }

    /// The text in the control that has the keyboard (a field, a text area), or nil when it cannot be read
    /// (a password field, an app that does not say).
    static func focusedText() -> String? {
        if let testField { return testField() }
        let system = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(system, 0.3)
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(system, kAXFocusedUIElementAttribute as CFString, &value) == .success, let value,
              CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
        let element = unsafeBitCast(value, to: AXUIElement.self)
        if string(element, kAXSubroleAttribute) == "AXSecureTextField" { return nil }
        return string(element, kAXValueAttribute)
    }

    /// What the field at this point holds.
    static func value(at point: CGPoint) -> String? {
        guard testUnder == nil, !hidesText(at: point), let field = element(at: point), ElementMap.kind(string(field, kAXRoleAttribute) ?? "") == "champ" else { return nil }
        return string(field, kAXValueAttribute)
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

    static func frontWindow(of app: NSRunningApplication) -> AXUIElement? {
        var window: CFTypeRef?
        guard AXUIElementCopyAttributeValue(AXUIElementCreateApplication(app.processIdentifier), kAXFocusedWindowAttribute as CFString, &window) == .success else { return nil }
        return window.map { unsafeBitCast($0, to: AXUIElement.self) }
    }

    /// Title of the focused window of the front app.
    static func frontWindowTitle() -> String {
        if let testTitle { return testTitle }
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
        return id == "com.apple.Safari" || chromeFamily.contains(id) || id == "org.mozilla.firefox"
    }

    private static let chromeFamily: Set<String> = [
        "com.google.Chrome", "com.brave.Browser", "com.microsoft.edgemac", "company.thebrowser.Browser", "com.vivaldi.Vivaldi", "org.chromium.Chromium",
    ]

    /// Address of a browser's page, asked of the browser itself (Safari and the Chrome family), on whatever thread this is called: a second at
    /// most, and only when macOS already lets Talaria ask. Its question « wants to control the browser » would hold everything until it is answered.
    static func frontURL(of app: NSRunningApplication) -> String? {
        guard testTitle == nil, let bundle = app.bundleIdentifier else { return nil }   // an invented window: the real browser is not asked
        let safari = bundle == "com.apple.Safari"
        guard safari || chromeFamily.contains(bundle) else { return nil }
        func code(_ text: String) -> FourCharCode { text.utf8.reduce(0) { $0 << 8 + FourCharCode($1) } }
        func part(_ kind: String, _ form: Int, _ key: NSAppleEventDescriptor, of whole: NSAppleEventDescriptor) -> NSAppleEventDescriptor {
            let record = NSAppleEventDescriptor.record()
            record.setDescriptor(.init(typeCode: code(kind)), forKeyword: AEKeyword(keyAEDesiredClass))
            record.setDescriptor(.init(enumCode: OSType(form)), forKeyword: AEKeyword(keyAEKeyForm))
            record.setDescriptor(key, forKeyword: AEKeyword(keyAEKeyData))
            record.setDescriptor(whole, forKeyword: AEKeyword(keyAEContainer))
            return record.coerce(toDescriptorType: typeObjectSpecifier) ?? record
        }
        func property(_ name: String, of whole: NSAppleEventDescriptor) -> NSAppleEventDescriptor { part("prop", formPropertyID, .init(typeCode: code(name)), of: whole) }
        let first = part(safari ? "docu" : "cwin", formAbsolutePosition, .init(int32: 1), of: .null())   // the front window, or its document
        let event = NSAppleEventDescriptor(eventClass: AEEventClass(kAECoreSuite), eventID: AEEventID(kAEGetData), targetDescriptor: .init(processIdentifier: app.processIdentifier),
                                           returnID: AEReturnID(kAutoGenerateReturnID), transactionID: AETransactionID(kAnyTransactionID))
        event.setParam(safari ? property("pURL", of: first) : property("URL ", of: property("acTa", of: first)), forKeyword: AEKeyword(keyDirectObject))
        let silent = NSAppleEventDescriptor.SendOptions(rawValue: 0x20000)   // kAEDoNotPromptForUserConsent
        return try? event.sendEvent(options: [.waitForReply, .neverInteract, silent], timeout: 1).paramDescriptor(forKeyword: AEKeyword(keyAEResult))?.stringValue
    }
}

extension Inspector {
    /// Whether this app opens web pages: macOS lists it among those that take an https address, whatever browser it is.
    /// iTerm is on that list too, and its tabs' titles are not pages.
    static func browses(_ app: URL?) -> Bool {
        guard let app, let web = URL(string: "https://example.com"), Bundle(url: app)?.bundleIdentifier != "com.googlecode.iterm2" else { return false }
        let path = app.resolvingSymlinksInPath().path
        return NSWorkspace.shared.urlsForApplications(toOpen: web).contains { $0.resolvingSymlinksInPath().path == path }
    }

    /// The page in front as its browser gives it to accessibility, whatever browser it is.
    static func page(of app: NSRunningApplication) -> Veil.Page {
        var window: CFTypeRef?
        guard AXUIElementCopyAttributeValue(AXUIElementCreateApplication(app.processIdentifier), kAXFocusedWindowAttribute as CFString,
                                            &window) == .success, let window, CFGetTypeID(window) == AXUIElementGetTypeID() else { return .init() }
        return page(in: unsafeBitCast(window, to: AXUIElement.self))
    }

    static func page(in window: AXUIElement) -> Veil.Page { Veil.read(window, until: Date().addingTimeInterval(0.4)) }
}

enum Verdict {
    case allow
    case block(String)
    case confirm(String)  // what is about to happen, for the countdown banner: neither sent, published, paid, deleted nor given an access
    case ask(String, control: String, kind: String)  // the question the user says yes to first, the control's own name beside it; "pay", "delete", "allow", "send" (or publish) or ""
    case hold(String)     // Return, or a space, could be this button, which pays ("" for one that was not read): not pressed, the brain is told to click the one it means
    case end(String)      // not done, and what is said of it ends the request (validations off: there is no question to ask)

    private var weight: Int {
        switch self { case .allow: 0; case .confirm: 1; case .ask: 2; case .end: 3; case .hold: 4; case .block: 5 }
    }
    var shows: Bool { weight > 0 }

    /// Only one is shown before a step: the strongest, and this one of two alike.
    func over(_ other: Verdict) -> Verdict { weight >= other.weight ? self : other }
}

/// Talaria Live's rails: protected apps and sites stay hidden and untouched; a send, a publication, a payment, a deletion or an
/// access waits for the user's yes; a form or a shortcut waits a few seconds, so they can cancel with Esc.
final class SafetyGuard {
    // Asked for a picture, for the controls and for a gesture, on a thread each. `at` is a number: Tests/threads.sh sees no value that holds a Date.
    @Locked private var cachedPage: (at: TimeInterval, pid: Int32, title: String, url: String?, browser: Bool, typed: String)? = nil

    private var settings: SettingsData { Settings.shared.data }

    /// The front window is a password manager, a bank or a tax portal: hide it from the model.
    func frontIsProtected() -> String? {
        guard let app = Inspector.frontApp() else { return nil }
        if Veil.protects(app) {
            return app.localizedName ?? app.bundleIdentifier ?? "app"
        }
        let title = Inspector.frontWindowTitle(), page = currentPage(of: app)
        return guards(title: title, url: page.url, browser: page.browser, typed: page.typed)
    }

    /// What is protected in a window, by its page's address and its title. `typed`: what the address bar says, for a page that says nothing yet.
    func guards(title: String, url: String?, browser: Bool, typed: String = "") -> String? {
        if let domain = blockedDomain(in: url ?? typed) { return domain }
        let folded = fold(title)
        if let word = settings.blockedTitleWords.map(fold).first(where: { !$0.isEmpty && folded.contains($0) }) { return word }
        return browser && !Self.fromWeb(url) ? protectedTitle(title) : nil
    }

    /// Not one of the browser's own (a side panel, an extension), which says nothing of the page beside it.
    static func fromWeb(_ url: String?) -> Bool { url?.range(of: "^(https?|file):", options: [.regularExpression, .caseInsensitive]) != nil }

    static func squeeze(_ text: String) -> String { String(fold(text).filter { $0.isLetter || $0.isNumber }) }
    private static func has(_ text: String, _ pattern: String) -> Bool { text.range(of: pattern, options: .regularExpression) != nil }

    private static let between = "\\s+[-–—·•]\\s+|\\s*\\|\\s*|\\s*:\\s+"

    /// A page's title without what its browser adds: its own name, then the profile's in Chrome; « — Navigation privée » in Firefox.
    private static func pageTitle(_ title: String) -> String {
        let browser = "^(google chrome( for testing)?|chromium|(mozilla )?firefox|safari|vivaldi|microsoft\\W+edge|brave|opera|arc"
            + "|navigation privee|private browsing|navegacion privada|privater modus)$"
        var end = title.endIndex, gap = title.range(of: between, options: .regularExpression)
        while let here = gap {
            gap = title.range(of: between, options: .regularExpression, range: here.upperBound..<title.endIndex)
            if here.lowerBound > title.startIndex, has(fold(String(title[here.upperBound..<(gap?.lowerBound ?? title.endIndex)])), browser) { end = here.lowerBound }
        }
        return String(title[..<end])
    }

    /// The parts of a page's title (« Résumé », « PayPal »), folded, without the browser's own name nor the « (3) » of unread messages.
    private static func titleParts(_ title: String) -> [String] {
        fold(pageTitle(title)).replacingOccurrences(of: between, with: "\n", options: .regularExpression)
            .components(separatedBy: "\n").map { $0.replacingOccurrences(of: "^\\(\\d+\\)\\s*", with: "", options: .regularExpression) }.filter { !$0.isEmpty }
    }

    /// The protected site that a browser's title names, for a page whose address cannot be read: the rule of safety.py. A site signs
    /// its pages at the end (« Espace client | Fortuneo Banque ») or gives its name a part of its own (« PayPal: Résumé »).
    func protectedTitle(_ title: String) -> String? {
        let parts = Self.titleParts(title)
        // A mail, a search, a document or an article about a bank is not the bank.
        let elsewhere = "\\b(gmail|outlook|hotmail|yahoo|proton ?mail|webmail|wikipedia|youtube|bing|duckduckgo|ecosia|qwant"
            + "|google (search|suche|docs|sheets|slides|drive|maps)|(recherche|buscar con) google)\\b"
        guard !parts.contains(where: { Self.has($0, elsewhere) }) else { return nil }
        if let domain = blockedDomain(in: parts.joined(separator: " ")) { return domain }
        let last = title.contains("Edge") ? 2 : 1  // Edge writes the profile's name after the site's
        let site = parts.suffix(last)
        let others = "^(search|recherche|buscar|suche|linkedin|facebook|instagram|reddit|notion|figma|trello|slack|github|trustpilot|spotify|deezer|apple music)$"
        guard !parts.dropFirst().suffix(last).contains(where: { Self.has($0, others) }) else { return nil }
        // Sites named with an ordinary word (« Shine • Collective Soul » is a song): only a whole part, the last, or the first before | or :.
        let opens = Self.has(title, "^((?!\\s[-–—·•]\\s)[^|:])*(\\||:\\s)") ? parts.prefix(1) : []
        return settings.blockedDomains.first { domain in
            let name = domain.split(separator: ".").dropLast().joined(separator: "."), common = ["wise", "shine", "sg"].contains(name)
            let whole = [domain, name].map(Self.squeeze).filter { !$0.isEmpty }
            return (common ? site + opens : parts[...]).contains { whole.contains(Self.squeeze($0)) }
                || (!common && !name.isEmpty && site.contains { Self.has($0, "(?<![a-z0-9])\(NSRegularExpression.escapedPattern(for: name))(?![a-z0-9])") })
        }
    }

    /// True when one of these names is a password app: exact name or bundle ID, a versioned name ("1Password 8"),
    /// the start of a name an app search would complete ("1Pass"), or an ID that carries the name. `running`: the full names of
    /// an app that is there, so the start of another's says nothing: Dash is not Dashlane.
    func protects(_ names: [String], running: Bool = false) -> Bool {
        let squeeze = { (text: String) in String(text.filter { $0.isLetter || $0.isNumber }) }
        let blocked = settings.blockedApps.map(fold).filter { !$0.isEmpty }
        let banks = Set(settings.bankApps.map(Self.squeeze))
        for raw in names {
            let name = fold(raw).replacingOccurrences(of: "\\.(app|exe)$", with: "", options: .regularExpression)
            guard !name.isEmpty else { continue }
            let short = squeeze(name)
            if banks.contains(short) { return true }   // the whole name: « Wise » is a bank, « Wiser » an app
            for item in blocked {
                if name == item || name.hasPrefix(item + " ") { return true }
                let whole = squeeze(item)
                if !running && short.count >= 3 && whole.hasPrefix(short) { return true }
                if whole.count >= 6 && !item.contains(".") && short.contains(whole) { return true }
            }
        }
        return false
    }

    private func currentPage(of app: NSRunningApplication) -> (url: String?, browser: Bool, typed: String) {
        let pid = app.processIdentifier, title = Inspector.frontWindowTitle()   // another title is another page
        if let cached = cachedPage, cached.pid == pid, cached.title == title, Date.timeIntervalSinceReferenceDate - cached.at < 2 { return (cached.url, cached.browser, cached.typed) }
        let browser = Inspector.browses(app.bundleURL), page = browser ? Inspector.page(of: app) : .init()
        let url = Self.address(page) { browser ? Inspector.frontURL(of: app) : nil }
        cachedPage = (Date.timeIntervalSinceReferenceDate, pid, title, url, browser, page.typed)
        return (url, browser, page.typed)
    }

    /// What accessibility says of the page, and what the browser itself says only when that is no page of the web, or came too late to be sure.
    static func address(_ page: Veil.Page, asking browser: () -> String?) -> String? {
        !page.late && fromWeb(page.address) ? page.address : browser() ?? page.address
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

    private static let buttonWords = Set((Consent.formWords + Consent.sendWords + Consent.publishWords + ["envoi", "post", "posten"]).map(fold))

    /// What only looks like that button: something still to be done (« Factures à valider »), a cookie panel's « Confirm my choices »,
    /// an accounting entry (« Offene Posten »), the German « bin », "am": the English one is the whole
    /// name, or follows an English word.
    static let harmless = "\\ba (valider|confirmer|soumettre)\\b|\\b(por|pendientes? de) confirmar\\b|(?<!\\bum )\\bzu bestatigen\\b|\\boffene[nr]? posten\\b"
        + "|\\b(confirm|confirmer|valider|confirmar)( (my|your|mes|ma|vos|les|la|mis|mi|tus|las))?( cookie)? (choices|choix|selection|seleccion|preferences|preferencias|cookies)\\b"
        + "|\\b(auswahl|praferenzen|einstellungen|cookies) bestatigen\\b"
        + "|(?<!\\bthe )(?<!\\bto )(?<!\\bempty )(?<!\\brecycle )(?<!\\bin )(?<!\\byour )\\bbin\\b(?:(?=.*[^\\W\\d])|(?<=\\w bin))"

    /// `field`: only where a text goes are « Confirm email » and « Envoyer un message » names, not buttons.
    func confirmWord(in label: String, field: Bool = false) -> String? {
        let text = Consent.said(label)
        return settings.confirmWords.map(fold).first { !(field && Self.buttonWords.contains($0)) && Consent.holds(text, $0) }
    }

    /// Card numbers (Luhn) and IBANs (mod 97) are never typed by Talaria.
    static func paymentSecret(in text: String) -> String? {
        let digitsPattern = "(?<!\\d)(?:\\d[ .\\-\u{00A0}\u{202F}\u{2010}-\u{2015}\u{2212}]?){12,18}\\d(?!\\d)"
        if let regex = try? NSRegularExpression(pattern: digitsPattern) {
            for match in regex.matches(in: text, range: NSRange(text.startIndex..., in: text)) {
                guard let range = Range(match.range, in: text) else { continue }
                let digits = text[range].filter(\.isNumber)
                if (13...19).contains(digits.count), luhn(String(digits)) { return L("un numéro de carte") }
            }
        }
        let ibanPattern = "\\b[A-Z]{2}\\d{2}(?:[ .\\-\u{00A0}\u{202F}\u{2010}-\u{2015}\u{2212}]?[A-Z0-9]){11,30}"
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

    /// What a typed text puts in each box, when it may be a part of a number; "" for anything else, which ends the number
    /// (pieces_of, payment_in_pieces in safety.py).
    static func pieces(of text: String) -> [String] {
        text.components(separatedBy: CharacterSet(charactersIn: "\t\r\n")).map { box in
            let box = box.replacingOccurrences(of: "[\\s.\\-/]", with: "", options: .regularExpression).uppercased()
            return box.range(of: "^(?=.*[0-9]|.{1,4}$)[A-Z0-9]{1,34}$", options: .regularExpression) == nil ? "" : box
        }
    }

    /// The last of these pieces completes a card number or an IBAN, given box after box.
    static func completes(_ pieces: [String]) -> String? {
        for start in pieces.indices where !pieces[start...].contains("") {
            let whole = pieces[start...].joined()
            if whole.range(of: Board.numbers, options: .regularExpression) != nil, luhn(whole) { return L("un numéro de carte") }
            if whole.range(of: "^[A-Z]{2}[0-9]{2}", options: .regularExpression) != nil, Mask.ibanSizes[String(whole.prefix(2))] == whole.count, ibanValid(whole) { return L("un IBAN") }
        }
        return nil
    }

    /// The last short figures typed in front, box after box.
    @Locked private var typedPieces: [String] = []
    func typed(_ text: String) { typedPieces = Array((typedPieces + Self.pieces(of: text)).suffix(34)) }
    func forgetPieces() { typedPieces = [] }

    /// The cells of a sheet are other figures.
    private func secretInPieces(_ text: String) -> String? {
        var all = typedPieces
        for piece in Self.pieces(of: text) {
            all = Array((all + [piece]).suffix(34))
            if let secret = Self.completes(all) { return frontIsDocument ? nil : secret }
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
        "cmd+return", "cmd+shift+d", "ctrl+return", "cmd+delete", "alt+cmd+delete", "shift+delete",
        "cmd+shift+delete", "alt+cmd+shift+delete",  // empties the Trash
    ]

    private static let sameKeys = ["enter": "return", "\r": "return", "\n": "return", "\r\n": "return", "\u{3}": "return", "backspace": "delete",
                                   "forwarddelete": "delete", "\u{8}": "delete", "\u{7f}": "delete", "esc": "escape", "\u{1b}": "escape"]

    /// One spelling for a shortcut, read as the Actuator reads it: "⌘+⌫", "Command+bksp" and "cmd+del" are "cmd+delete". And
    /// "Control-Enter" or "return+ctrl", which it does not press, are "ctrl+return".
    static func normalizedCombo(_ keys: String) -> String {
        var held = Set<String>(), rest: [String] = []
        func read(_ piece: String, whole: Bool) {
            switch Actuator.modifierFlag(piece) {
            case CGEventFlags.maskCommand?: held.insert("cmd")
            case CGEventFlags.maskShift?: held.insert("shift")
            case CGEventFlags.maskAlternate?: held.insert("alt")
            case CGEventFlags.maskControl?: held.insert("ctrl")
            case .some: break   // fn changes nothing of what a key sent does
            case nil:
                let name = Actuator.keyName(piece), known = Actuator.named[name] != nil || name.count == 1   // « vkey » is V
                if whole, !known, piece.count > 1 {
                    piece.split { "- ".contains($0) }.forEach { read(String($0), whole: false) }
                } else {
                    let key = known || piece.count > 1 ? name : piece   // "-" is a key
                    rest.append(sameKeys[key] ?? key)
                }
            }
        }
        for piece in keys.lowercased().split(separator: "+") {
            let piece = piece.trimmingCharacters(in: .whitespaces)
            if !piece.isEmpty { read(piece, whole: true) }
        }
        return (held.sorted() + rest).joined(separator: "+")
    }

    /// A chat by the name of its app, or its page in a browser (`title` only for a page): Return sends there. These names until Hermes has sent
    /// its own, those of safety.py.
    /// `field`: what has the keyboard, read only where Return sends from some fields and not from others.
    static func chats(app: String, url: String?, title: String?, field: () -> (name: String, roles: [String])? = { nil }) -> Bool {
        let names = ["whatsapp", "slack", "teams", "discord", "telegram", "signal", "messenger"], parts = titleParts(title ?? "")
        if (names + ["googlechat"]).contains(where: squeeze(app).contains) || Consent.isChat(app: squeeze(app)) { return true }   // that one, when a browser made an app of its page
        func on(_ sites: String) -> Bool { page(url, title ?? "", on: sites) }
        let sites = parts.map { squeeze($0).replacingOccurrences(of: "^microsoft|web$", with: "", options: .regularExpression) }
        if url == nil, sites.contains(where: names.contains) || Consent.isChat(page: sites) || Consent.isChatPage(parts) { return true }
        if on("web\\.whatsapp\\.com|app\\.slack\\.com|messenger\\.com|facebook\\.com/messages|discord\\.com/channels"
              + "|web\\.telegram\\.org|teams\\.(microsoft|live)\\.com|teams\\.cloud\\.microsoft|(x|twitter)\\.com/(messages|i/chat)|app\\.element\\.io|messages\\.google\\.com"
              + "|[a-z0-9-]+\\.zulipchat\\.com") { return true }
        guard on("chat\\.google\\.com|mail\\.google\\.com|instagram\\.com|linkedin\\.com") else { return false }
        let field = field(), role = field?.roles.first ?? "", name = field?.name ?? ""
        if ["bouton", "lien", "menu", "case", "onglet"].contains(ElementMap.kind(role)) || Consent.idle(role, name) { return false }
        if on("\(conversations)|linkedin\\.com/messaging") { return true }
        // On Instagram a comment leaves too; a post's text does not.
        if on("instagram\\.com") { return name.isEmpty || has(fold(name), "\\b(message|mensaje|nachricht|comment|kommentar|repond|reply|respond|antwort)|\\bcomentario") }
        // A chat open beside the page. In a mail, a comment or a post, Return starts a new line. In Gmail its box may have any name (« L'historique est activé »).
        if on("mail\\.google\\.com") {
            return (role == "AXTextArea" || Judge.messageBox(name)) && !has(fold(name), "^(message body|corps du message|cuerpo del mensaje|nachrichten(text|inhalt)|text der nachricht)")
        }
        return name.isEmpty || Judge.messageBox(name)
    }

    /// A mail is in front, in its app or its page.
    var frontIsMail: Bool { Self.mails(app: here.app, title: here.web ? here.title : nil) }

    /// The same names as in driver.py. `title`: only for a page.
    static func mails(app: [String], title: String?) -> Bool {
        let words = { (text: String) in Set(Snapper.normalize(text).split(separator: " ").map(String.init)) }
        return app.contains { !words($0).isDisjoint(with: ["outlook", "olk", "thunderbird", "mail", "geary", "evolution"]) }
            || !words(title ?? "").isDisjoint(with: ["gmail", "outlook"])
    }

    /// A mail or a message: what is said of it is not for whoever passes. A page whose address is not known may be one.
    static func isLetter(app names: [String], browser: Bool, address: String?, title: String) -> Bool {
        if !browser { return mails(app: names, title: nil) || names.contains { chats(app: $0, url: nil, title: nil) || Settings.shared.data.messagingApps.contains($0) } }
        guard let address else { return true }
        return mails(app: [], title: title) || chats(app: "", url: address, title: nil)
            || has(address.lowercased(), "^https?://([a-z0-9-]+\\.)*((web)?mail|outlook|messages|chat)\\.[a-z0-9.-]+(?![a-z0-9.-])"
                   + "|^https?://([a-z0-9-]+\\.)*(x|twitter|linkedin|instagram|icloud|facebook)\\.com/(i/chat|messages|messaging|direct|mail)(?![a-z0-9-])")
    }

    /// Pages that are one conversation, in sites that have others.
    private static let conversations = "chat\\.google\\.com|mail\\.google\\.com/(chat|mail/\\S*#chat)|instagram\\.com/direct"

    /// Whether a page is one of these. One whose address cannot be read signs its title.
    private static func page(_ url: String?, _ title: String, on sites: String) -> Bool {
        let parts = titleParts(title), signed = [("instagram", "instagram.com"), ("linkedin", "linkedin.com"), ("gmail", "mail.google.com")].first { parts.contains($0.0) }?.1
        let page = url?.lowercased() ?? (["chat", "google chat"].contains(parts.last ?? "") ? "https://chat.google.com"
            : signed.map { "https://\($0)" + ($0 == "instagram.com" && parts.contains { ["messages", "direct"].contains($0) } ? "/direct" : "") } ?? "")
        return has(page, "^https?://(www\\.)?(\(sites))(?![a-z0-9.-])")
    }

    /// What says where a message goes: the window's title and its box's name, each left out where it speaks of something else. A mail's
    /// title is its subject, or the inbox; and with a chat beside a page, the title is the page's.
    /// `addresses`: the fields « À », « Cc » are this message's.
    func conversation(in field: (name: String, roles: [String])) -> (title: String, field: String, addresses: Bool) {
        let here = here, mail = frontIsMail
        if mail, field.name.isEmpty || !frontIsMessaging(in: field) { return ("", "", true) }
        guard here.web else { return (here.title, field.name, !mail) }
        func on(_ sites: String) -> Bool { Self.page(here.url, here.title, on: sites) }
        let beside = !on(Self.conversations) && (on("linkedin\\.com|mail\\.google\\.com") || on("instagram\\.com") && Judge.messageBox(field.name))
        return (beside ? "" : Self.pageTitle(here.title), field.name, !mail)
    }

    /// The title of the window in front.
    var title: String { testHere?.title ?? Inspector.frontWindowTitle() }

    /// What is in front, by the names the rules know: the app's, and for a browser its page's.
    struct Here { var app: [String]; var web = false; var url: String?; var title = "" }
    var testHere: Here?
    var testChat: Bool?  // self-test: a chat is in front, or not

    var here: Here {
        if let testHere { return testHere }
        let app = Inspector.frontApp(), page = app.map(currentPage(of:))
        return Here(app: Judge.names(of: app), web: page?.browser ?? false, url: page?.url, title: Inspector.frontWindowTitle())
    }

    /// « Tout effacer » on a calculator empties what it shows: nothing is lost, and every calculation starts with it.
    private static func empties(_ name: String, in app: [String]) -> Bool {
        app.contains { fold($0) == "calculator" }
            && ["tout effacer", "effacer", "supprimer", "all clear", "clear", "clear all", "delete", "alles loschen", "loschen", "borrar todo", "borrar", "eliminar"].contains(fold(name))
    }

    /// Delete alone erases what is selected there: a mail, a photo, a file.
    private func erasesHere() -> Bool {
        let here = here
        return (here.web ? Self.titleParts(here.title).suffix(2) : here.app[...]).contains { Settings.shared.rules.erases.found(in: fold($0)) }
    }

    /// The button that Return could be, in the page in front: one that pays an amount. `field`: where it is pressed, by its name and
    /// its roles up to the window; nil when nothing tells, and it may be anywhere in the page. "": the page shows a sum to pay, and was
    /// not read to its end.
    private func paid(in field: (name: String, roles: [String])?, _ page: () -> Front) -> String? {
        let here = here
        guard here.web else { return nil }
        if let field {
            // It looks for something, ends a line of a long text, or is in the browser's own bar.
            if field.roles.contains("AXSearchField") || field.roles.first == "AXTextArea" || Judge.looksFor(field.name) { return nil }
            if field.roles.contains("AXWindow"), !field.roles.contains("AXWebArea") { return nil }
        }
        let seen = page()
        return Consent.paysHere(seen.window, title: here.title) ?? (seen.cut && Consent.totals(seen.window, title: here.title) ? "" : nil)
    }

    /// The bin that something dragged from `start` is let go on, by its name; nil anywhere else, and inside the bin's own window.
    func bin(from start: CGPoint?, to end: CGPoint?, in window: Front) -> String? {
        func named(_ point: CGPoint) -> [String] {
            window.controls.filter { $0.frame.contains(point) }.map(\.label) + Inspector.names(at: point).names.map(\.name)
        }
        guard let start, let end, let bin = named(end).first(where: Consent.isBin) ?? Inspector.dockBin(at: end) else { return nil }
        return named(start).contains(where: Consent.isBin) ? nil : bin
    }

    /// Return sends a message in these apps. In a mail it starts a new line, whatever an older version kept in the settings.
    func sendsOnReturn(_ app: String) -> Bool { settings.messagingApps.contains(app) && !["com.apple.mail", "com.microsoft.Outlook"].contains(app) }

    /// `field`: where Return is pressed, when it is not what has the keyboard now.
    func frontIsMessaging(in field: (name: String, roles: [String])? = nil) -> Bool {
        if let testChat { return testChat }
        let field = { field ?? Inspector.focus() }
        if let testHere { return Self.chats(app: testHere.app.first ?? "", url: testHere.url, title: testHere.web ? testHere.title : nil, field: field) }
        guard let app = Inspector.frontApp() else { return false }
        if sendsOnReturn(app.bundleIdentifier ?? "") { return true }
        let page = currentPage(of: app)
        return Self.chats(app: app.localizedName ?? "", url: page.url, title: page.browser ? Inspector.frontWindowTitle() : nil, field: field)
    }

    /// « I'm not a robot » and the like, on what can be ticked: that check is theirs to do. The names of is_captcha_control in safety.py.
    private static let human = "^(i ?a?m not a robot( re ?captcha)?|je ne suis pas un robot|no soy un robot|ich bin kein roboter"
        + "|(verify|confirm|prove) (that )?you( are| ?re) ((a )?human|not a robot)|(verifie[rz]?|confirme[rz]?) que vous (etes (un )?humain|n ?etes pas un robot)"
        + "|(verifica[r]?|verifique|confirma[r]?) que (eres|(usted )?es) (un (ser )?)?humano|(bestatige(n sie)?|verifiziere(n sie)?) dass (du|sie) (ein mensch|kein roboter) (bist|sind)"
        + "|(i ?a?m human|je suis humain|soy humano|ich bin ein mensch)( select in order to trigger the challenge.*)?"
        + "|widget containing (checkbox for h ?captcha|a cloudflare) security challenge"
        + "|(re ?captcha|h ?captcha|cloudflare turnstile|turnstile|captcha)( (checkbox|challenge|verification|widget|check|case|verificacion|prufung))?)$"

    static func provesHuman(_ names: [Consent.Named]) -> String? {
        names.first { !["lien", "onglet", "ligne", "champ", "menu", "texte"].contains($0.kind)
            && has(fold($0.name).replacingOccurrences(of: "[^a-z0-9]+", with: " ", options: .regularExpression).trimmingCharacters(in: .whitespaces), human) }?.name
    }

    /// A text that has not left: the field it is in, whether it was typed to be sent, and whether they wrote it themselves.
    struct Draft { var field = "", leaves = false, theirs = false }

    /// `aimed`: the control under `point`, when it is known by name; `target`: the same, when it comes from the list;
    /// `front`: the window, read only when it decides; `to`: where something dragged is let go; `page`: the window as it was last read;
    /// `glance`: the same, however long ago; `typed`: what waits to be sent in this window.
    func check(tool: String, args: [String: Any], at point: CGPoint?, aimed: (role: String, name: String)? = nil, target: ScreenControl? = nil,
               to: CGPoint? = nil, front: () -> Front = { Front() }, page: () -> Front = { Front() }, glance: (() -> Front)? = nil,
               typed: () -> Draft? = { nil }) -> Verdict {
        if let reason = refuses(tool, args) { return .block(reason) }
        let intent = Self.intent(args), declared = intent != "none", goes = Self.goes(intent)
        let own = aimed ?? target.map { ($0.role, $0.label) }
        let field = ["click", "type_text"].contains(tool)
            && ["AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"].contains(own?.role ?? point.flatMap(Inspector.role(at:)) ?? "")
        let called = ((args["label"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let about = (args["about"] as? String) ?? ""
        /// The question to ask first, when this one needs a yes.
        func asked(_ under: [Consent.Named], waits: Bool, called: String = "", keys: String = "", typed: String = "", typing: Bool = false) -> Verdict? {
            // The model's own word for it. A control with no name is the icon it says it is.
            let place = under.first.map { $0.name.isEmpty && $0.kind != "champ" ? "" : $0.kind } ?? "", switches = under.filter { $0.kind == "case" }
            let kind = under.first?.kind ?? "", under = under.filter { !$0.name.isEmpty }
            var names = under + (called.isEmpty ? [] : [(place, called)])
            if names.isEmpty, keys.isEmpty, typed.isEmpty { names = [(kind, "")] }
            var seen: Front?
            func look() -> Front {
                if seen == nil { seen = front() }
                return seen!
            }
            let web = testHere?.web ?? Inspector.frontIsBrowser()
            let needs = Consent.needs(names + switches, waits: waits, intent: intent, keys: keys, front: look, glance: glance, web: web, typing: typing)
            // A switch that is on already gives nothing: it is being turned off.
            guard !needs.isEmpty, !(needs == "allow" && !switches.isEmpty && point.flatMap(Inspector.toggle(at:))?.on == true) else { return nil }
            let (text, control) = Consent.question(needs, under: needs == "allow" ? under + switches : under, called: called, keys: keys.isEmpty ? "" : Activity.keys(keys), typed: typed,
                                                   about: about, front: look(), web: web)
            return .ask(text, control: control, kind: needs)
        }
        /// Theirs to do, whoever asks.
        func theirs(_ names: [Consent.Named]) -> Verdict? {
            Self.provesHuman(names).map { .block(L("« %@ » est protégé : Talaria n'y touche pas. L'utilisateur le fait lui-même.", Consent.short($0))) }
        }
        func click(_ name: String) -> Verdict { .ask(L("Je clique sur « %@ » ?", Consent.short(name)), control: "", kind: "send") }
        func press(_ combo: String) -> Verdict { .ask(L("J'appuie sur %@ pour envoyer ?", Activity.keys(combo)), control: "", kind: "send") }
        /// The button that sends or publishes among these: the model says so, or its name does.
        func sender(_ names: [Consent.Named]) -> Verdict? {
            let names = names.filter { !$0.name.isEmpty }, does = names.first { !Consent.goes([$0]).isEmpty || Consent.mayAnswer($0.name) && !Consent.goes([$0], waits: beside()).isEmpty }?.name
            guard let name = does ?? (goes ? (called.isEmpty ? names.first?.name : called) : nil), !name.isEmpty else { return nil }
            return click(name)
        }
        /// A text waits to be sent here: a button without a name could be the one that does it, whatever the model calls it.
        func waiting() -> Bool { typed().map { $0.leaves || inPost($0) || Consent.writesTo($0.field) } ?? false }
        func inPost(_ draft: Draft) -> Bool { frontIsMail || frontIsMessaging(in: (draft.field, ["AXTextArea"])) }
        /// What a button beside it may send (Consent.goes).
        func beside() -> String {
            guard let draft = typed() else { return "" }
            let box = Consent.writesTo(draft.field)
            if inPost(draft) { return "text" }
            return box ? "message" : draft.theirs || frontIsDocument ? "" : "text"
        }
        /// Return where it could be the button that pays: only when they ask for it, and say yes. Decided first, before anything else.
        func held(in field: (name: String, roles: [String])?) -> Verdict? {
            guard let button = paid(in: field, page) else { return nil }
            guard Mark(args).asked else { return .hold(button) }
            _ = front()   // what they say yes to
            return .ask(button.isEmpty ? L("J'appuie sur %@ pour envoyer ?", Activity.keys("return")) : L("Ça peut cliquer sur « %@ » : j'appuie sur Entrée ?", Consent.short(button)), control: "", kind: "pay")
        }
        /// The control that has the keyboard: when it is a button, a space presses it, and in a page Return does too. That is a click on
        /// it; one with no name, or where nothing tells, could be the one that pays.
        func pressed(_ focus: (name: String, roles: [String])?, space: Bool) -> Verdict? {
            let kind = focus.map { ElementMap.kind($0.roles.first ?? "") } ?? ""
            if let no = theirs([(kind, focus?.name ?? "")]) { return no }
            if let focus, !["bouton", "lien", "menu", "case", "onglet"].contains(kind) || !space && !focus.roles.contains("AXWebArea") { return space ? nil : held(in: focus) }
            guard let name = focus?.name, !Consent.nameless(name) || kind == "case" && focus?.roles.contains("AXWebArea") == false else {
                return (space ? paid(in: focus, page).map { .hold($0) } : held(in: focus)) ?? ((space || focus != nil) && waiting() ? press(space ? "space" : "return") : nil)
            }
            let word = confirmWord(in: name)
            return asked([(kind, name)], waits: word != nil) ?? sender([(kind, name)]) ?? word.map { _ in .confirm(L("Je clique sur « %@ »", String(name.prefix(40)))) }
        }
        /// Return or a space that may take the choice that opens a link to everyone: it has the keyboard, or nothing tells what has.
        func shares(_ focus: (name: String, roles: [String])?, space: Bool) -> Verdict? {
            let kind = focus.map { ElementMap.kind($0.roles.first ?? "") } ?? "", named = focus.map { !Consent.nameless($0.name) } ?? false
            if kind == "champ", focus?.roles.first != "AXComboBox" { return nil }
            let choices = named && ["bouton", "lien", "menu", "case", "onglet"].contains(kind) ? [(kind, focus?.name ?? "")] : front().window
            guard let link = choices.first(where: Consent.opensToAll).map({ Consent.short($0.name) }) else { return nil }
            _ = front()   // what they say yes to
            return .ask(space ? L("Je clique sur « %@ » ?", link) : L("Ça peut cliquer sur « %@ » : j'appuie sur Entrée ?", link), control: "", kind: "allow")
        }
        /// What a click lands on: the control aimed at, and what is really under the point.
        func landed() -> (names: [Consent.Named], roles: [String]) {
            let under = point.map(Inspector.names(at:)) ?? (names: [], roles: [])
            return ((target.map { [(ElementMap.kind($0.role), $0.label == ElementMap.unnamed ? "" : $0.label)] } ?? []) + under.names, under.roles)
        }
        switch tool {
        case "click" where Self.empties(aimed?.name ?? target?.label ?? "", in: point.map { Inspector.appUnder($0) ?? [] } ?? here.app): return .allow   // the control itself, and whose it is: another window may show beside
        case "click":
            let read = point.map(Inspector.label(at:)) ?? "", word = confirmWord(in: [called, read].joined(separator: " "), field: field)
            let under = landed(), right = (args["button"] as? String) == "right"   // opens a menu, whatever is under it
            let kind = under.names.first?.kind ?? ElementMap.kind(under.roles.first ?? "")
            if !right {
                if let no = theirs(under.names + [(aimed.map { ElementMap.kind($0.role) } ?? kind, called), (aimed.map { ElementMap.kind($0.role) } ?? "", aimed?.name ?? "")]) { return no }
                if let ask = asked(under.names, waits: declared || word != nil, called: called) { return ask }
                if let send = sender(under.names + (field ? [] : [(kind, called)])) { return send }
                let nameless = Consent.nameless(read) && under.names.allSatisfy { Consent.nameless($0.name) } && !(typed()?.theirs == true && Consent.otherIcon(called)) && (under.roles.isEmpty && target == nil || ["bouton", "lien", "menu", "image", "contrôle"].contains(kind))
                if goes || nameless && waiting() { return .ask(L("Je ne vois ni le texte, ni à qui : j'envoie ?"), control: "", kind: "send") }
            }
            if declared || word != nil { return .confirm(L("Je clique sur « %@ »", shortLabel(args, fallback: word ?? read))) }
            if target == nil, read.isEmpty, Consent.namelessButton(under.roles) {
                return .confirm(called.isEmpty ? L("Je clique") : L("Je clique sur « %@ »", shortLabel(args)))
            }
        case "type_text":
            let text = (args["text"] as? String) ?? ""
            // The click into the field is a click like any other: typing "into" « Envoyer » presses it.
            let into = [called, point.map(Inspector.label(at:)) ?? ""].joined(separator: " "), word = confirmWord(in: into, field: field)
            let under = landed(), submit = (args["submit"] as? Bool) == true
            if own != nil || point != nil {
                let kind = own.map { ElementMap.kind($0.role) } ?? under.names.first?.kind ?? ""
                if let no = theirs(under.names + [(kind, own?.name ?? ""), (kind, called)]) { return no }
            }
            // What is there, not what the model calls it.
            let place = own == nil && point == nil ? nil : own.map { ($0.name == ElementMap.unnamed ? "" : $0.name, [$0.role] + under.roles) } ?? (under.names.first { $0.kind == "champ" }?.name ?? "", under.roles)
            if own == nil, point == nil {
                let focus = Inspector.focus(), blank = text.allSatisfy(\.isWhitespace)
                if text.contains(where: \.isWhitespace), focus != nil || blank, let pressed = pressed(focus, space: true) { return pressed }
                if submit, let pressed = pressed(focus, space: false) { return pressed }
                // Nothing tells what has the keyboard: a line break or a blank may press the button of the dialog in front.
                if focus == nil, !text.isEmpty, blank || text.contains(where: \.isNewline), let ask = asked([], waits: false, keys: text.contains(where: \.isNewline) ? "return" : "space") { return ask }
            } else if submit, let held = held(in: place) {
                return held
            }
            if ["pay", "delete"].contains(intent), let ask = asked([], waits: true, typed: text.isEmpty ? called : Self.shown(text, in: "\(own?.name ?? "") \(called)", at: point)) { return ask }
            if point != nil || !called.isEmpty, let ask = asked(under.names, waits: word != nil, called: called) { return ask }
            if submit, let ask = asked([], waits: false, keys: "return") { return ask }
            if point != nil || !called.isEmpty, !field, let name = (under.names + [(under.names.first?.kind ?? "", called)])
                .first(where: { !Consent.goes([$0]).isEmpty && ($0.kind == "bouton" || !Judge.messageBox($0.name)) })?.name { return click(name) }
            // Nothing leaves before its Return: a text to send is typed at once.
            if submit, goes || returns(in: place, typed) { return press("return") }
            if own == nil, point == nil, submit || !text.isEmpty && text.allSatisfy(\.isWhitespace), let link = shares(Inspector.focus(), space: !submit) { return link }
            if let word { return .confirm(L("Je clique sur « %@ »", shortLabel(args, fallback: word))) }
        case "press_keys":
            let combo = Self.normalizedCombo((args["keys"] as? String) ?? "")
            let space = ["space", "shift+space"].contains(combo)
            if space || Judge.endsLine(combo), let pressed = pressed(Inspector.focus(), space: space) { return pressed }
            if combo == "delete", !Inspector.writes(), erasesHere() {
                let (text, control) = Consent.question("delete", under: [], keys: Activity.keys(combo), about: about, front: front(), web: Inspector.frontIsBrowser())
                return .ask(text, control: control, kind: "delete")
            }
            if combo.hasSuffix("cmd+shift+delete"), here.app.contains("Finder") {   // a browser opens a window that asks by itself
                _ = front()   // what they say yes to
                return .ask(L("Je vide la corbeille ?"), control: Activity.keys(combo), kind: "delete")
            }
            let sends = goes || (combo == "return" ? returns(in: nil, typed) : shortcutSends(combo, waiting, typed))
            let waits = declared || sends || confirmKeys.contains(combo)
            if let ask = asked([], waits: waits, keys: combo, typing: Consent.textKeys.contains(combo) && Inspector.textHasFocus()) { return ask }
            if sends { return press(combo) }
            if space || Judge.endsLine(combo), let link = shares(Inspector.focus(), space: space) { return link }
            if waits { return .confirm(L("J'appuie sur %@", Activity.keys(combo))) }
        case "drag":
            if let into = bin(from: point, to: to, in: page()) {
                let thing = front().taken(from: point).name
                return .ask(thing.isEmpty ? L("Je supprime ce qui est sélectionné ?") : L("Je supprime « %@ » ?", Consent.short(thing)), control: Consent.short(into), kind: "delete")
            }
        default:
            break
        }
        return .allow
    }

    /// What no yes allows, as things are now: the user may protect something in the middle of a request.
    func refuses(_ tool: String, _ args: [String: Any]) -> String? {
        if let protected = frontIsProtected() { return L("« %@ » est protégé : Talaria n'y touche pas. L'utilisateur le fait lui-même.", protected) }
        let text = (args["text"] as? String) ?? "", name = (args["name"] as? String) ?? ""
        switch tool {
        case "type_text":
            if Mask.isIn(text) { return L("« [masqué] » remplace un numéro que tu ne vois pas : Talaria ne l'écrit jamais. L'utilisateur le saisit lui-même.") }
            if let secret = SafetyGuard.paymentSecret(in: text) ?? secretInPieces(text) { return L("Talaria ne tape jamais %@. L'utilisateur le saisit lui-même.", secret) }
            return blockedDomain(in: text).map { L("%@ est protégé : Talaria n'y va pas.", $0) }
        case "open_url":
            let url = (args["url"] as? String) ?? ""
            if Mask.isIn(url) { return L("« [masqué] » remplace un numéro que tu ne vois pas : Talaria ne l'écrit jamais. L'utilisateur le saisit lui-même.") }
            if url.lowercased().hasPrefix("x-apple.systempreferences:") { return refuses("open_app", ["name": "com.apple.systempreferences"]) }
            return blockedDomain(in: url).map { L("%@ est protégé : Talaria n'y va pas.", $0) }
        // By its bundle ID, it is also the name the Mac shows: they protected that one, and macOS writes it with a no-break space.
        case "open_app": return protects([name]) || protects([AppFinder.name(name)], running: true) ? L("« %@ » est protégé : Talaria ne l'ouvre pas.", AppFinder.name(name)) : nil
        default: return nil
        }
    }

    /// Whether Return, pressed there, sends: in a chat, or where a text typed to leave waits. Looking for someone it opens the
    /// conversation, under « À » it takes the name; in a mail it starts a new line.
    private func returns(in field: (name: String, roles: [String])?, _ typed: () -> Draft?) -> Bool {
        let spot = field ?? Inspector.focus()
        if let spot, Consent.idle(spot.roles.first ?? "", spot.name) || Self.isAddress(spot.name) { return false }
        if frontIsMessaging(in: field) { return true }
        guard !frontIsMail, let draft = typed() else { return false }
        return draft.leaves || !draft.theirs && Consent.writesTo(draft.field) && !frontIsDocument
    }

    /// A document is in front, in its app or on its page: ⌘↩ makes a page there, runs a cell or ticks a line.
    private var frontIsDocument: Bool {
        let here = here
        return here.web ? Self.titleParts(here.title).contains(where: Consent.isDocument)
                || Self.page(here.url, "", on: "docs\\.google\\.com|([a-z0-9-]+\\.)*notion\\.(so|site)|colab\\.research\\.google\\.com")
            : here.app.contains(where: Consent.isDocument) || Judge.place(here.app) != .none
    }

    /// « À : », "To:", « Cc », and nothing else.
    private static func isAddress(_ field: String) -> Bool {
        let words = Snapper.normalize(field).split(separator: " ").map(String.init)
        return !words.isEmpty && words.allSatisfy(ElementMap.addressWords.contains)
    }

    /// ⌘↩, ⌃↩ and ⌘⇧D send a mail, a message, what was just written on a page or in an app nobody knows. In a document they do something else.
    private func shortcutSends(_ combo: String, _ waiting: () -> Bool, _ typed: () -> Draft?) -> Bool {
        if combo == "cmd+shift+d" { return frontIsMail }
        guard combo.hasSuffix("+return"), combo.contains("cmd") || combo.contains("ctrl") else { return false }
        if frontIsMail || frontIsMessaging() || waiting() { return true }
        return confirmKeys.contains(combo) && !frontIsDocument && typed() != nil
    }

    /// Typed as it is, this text goes to the next control with Tab, then presses it: a blank or a Return right after it, outside a document.
    func pressesAfterTab(_ text: String, submit: Bool) -> Bool {
        !text.contains(where: \.isNewline) && Self.has(text + (submit ? "\n" : ""), "\t[ \n]") && (!frontIsDocument || Judge.place(here.app) == .agent)
    }

    /// The model says that this sends, or publishes.
    static func goes(_ intent: String) -> Bool { ["send", "publish"].contains(intent) }

    /// A model with no brain between (Gemini) may say its intent in the user's language; any word but "none" is a reason to wait.
    static func intent(_ args: [String: Any]) -> String {
        let word = ((args["intent"] as? String) ?? "").trimmingCharacters(in: .whitespaces).lowercased(), meant = Consent.declared(word)
        return ["", "none"].contains(word) ? "none" : word == "publish" ? word : meant.isEmpty ? "send" : meant
    }

    /// What a field or a title says beside the name of the one person it is for, folded. Any other word may be somebody else.
    /// The same as in driver.py.
    static let plainWords = Set(("envoyer envoie ecrire ecris send write enviar escribir escribe senden schreiben schreibe un une new nouveau message messages "
        + "mensaje nachricht eine dm direct prive private privado chat conversation conversacion avec with con mit web microsoft "
        + "whatsapp slack teams discord telegram signal messenger").split(separator: " ").map(String.init)).union(ElementMap.addressWords)

    /// Whether a field or a title names that person, and whether it says anything that may be somebody else, `known` words aside.
    private static func named(_ place: String, _ person: String, known: Set<String> = plainWords) -> (Bool, others: Bool) {
        // Their address after their name is them.
        let text = Snapper.normalize(place.replacingOccurrences(of: "[<(][^<>()\\s]+@[^<>()\\s]+[>)]", with: "", options: .regularExpression))
        let name = "(?<![a-z0-9])\(NSRegularExpression.escapedPattern(for: Snapper.normalize(person)))(?![a-z0-9])"
        let rest = person.isEmpty ? text : text.replacingOccurrences(of: name, with: " ", options: .regularExpression)
        return (rest != text, others: place.contains("#") || !rest.split(separator: " ").allSatisfy { known.contains(String($0)) })
    }

    /// What a box for a password is called; and one for a code, a key, a card, an account or an identity, where nothing is written behind (Board): one such
    /// word is enough.
    static let passwords = "mots? de passe|mdp|password|passwort|kennwort|contrasena|passphrase|passcode|code secret|(?:code )?pin"
    static let secrets = passwords + "|(?!postcode)(?<!zip )\\w*(?:code|codigo)(?! postal)|m?tan|otp|[2m]fa|pwd|pass(?:e|wd|key|port|eport)?|mot ?de ?passe|reisepass\\w*|pasaporte|wachtwoord|senha|parola"
        + "|\\w*secret[aeos]{0,2}|geheim\\w*|\\w*token|jeton|(?:api)?keys?|(?<!mots? )cles?|(?<!palabras? )claves?|\\w*schlussel|seed|mnemo\\w*|(?:word|pass|recovery) phrase|(?:frase|phrase) de recuperac?t?ion"
        + "|securi(?:te|ty)|secu|seguridad|sicherheit\\w*|social security|ssn|nir|nif|dni|nie|identite|identifiants?|steuer\\w*|fiscal\\w*|tax|maiden|jeune fille|soltera|geburtsname"
        + "|cards?|cardnum\\w*|carte|carta|tarjeta|\\w*karten?\\w*|kaartnummer|cc ?(?:num\\w*|csc|exp\\w*)|cb|cid|ccv|csc|cv[vc]|cryptogramme|pruf\\w*|expir\\w*|ablauf\\w*|caducidad|vencimiento|gultig bis|mm (?:aa|yy|jj)\\w*"
        + "|comptes?(?! rendu)|accounts?|accountnumber|cuenta|konto\\w*|bank\\w*|bancaires?|iban|bic|swift|rib|clabe|cbu|blz|aba|routing"

    /// The text typed, as it may be shown: a password's field hides it.
    static func shown(_ text: String, in field: String, at point: CGPoint?) -> String {
        !text.isEmpty && (has(Snapper.normalize(field), "\\b(?:\(passwords))\\b") || Inspector.hidesText(at: point)) ? "••••" : text
    }

    /// What a message's own box or a site's title says beside `plainWords`: that names no conversation.
    private static let boxWords = Set(("entrez entrer saisissez saisir redigez rediger composez composer tapez taper compose type your votre ton texte text sms imessage "
        + "ecrivez envoyez ici here start aqui tu su eingeben verfassen deine ihre hier dans in en im "
        + "l historique est active desactive history is on off el historial esta activado desactivado verlauf ist aktiviert deaktiviert "   // Google Chat's
        + "instagram linkedin gmail google messagerie messaging").split(separator: " ").map(String.init))
    private static let replies: Set<String> = ["repondre", "repondez", "reply", "responder", "antworten"]

    /// What is written there is no message: who gets it, its subject, or a search.
    static func aside(_ role: String, _ field: String) -> Bool {
        let first = String(fold(field).prefix { $0.isLetter })
        return ["objet", "subject", "asunto", "betreff"].contains(first) || ElementMap.addressWords.contains(first) && !Judge.messageBox(field) || Consent.idle(role, field)
    }

    /// The question of a send, or of a publication: what leaves and to whom, and which of the two could not be read. The person the model
    /// names, only when the place it goes to says so (the window's title, the field, a mail's addresses), and nobody else: the
    /// same name in a list beside it proves nothing. A box that names somebody else is right, whatever the title says.
    /// `otherwise`: the question when there is no text to show, for a button that has a better name than « Envoyer ».
    static func leaving(_ text: String, to person: String, title: String, app: String, field: String, addressed: [String] = [], publish: Bool = false, otherwise: String? = nil) -> String {
        card(text, to: person, title: title, app: app, field: field, addressed: addressed, publish: publish, otherwise: otherwise).question
    }

    /// The same, that person when the question names them: a yes may too, and the message whole when the question holds only its start.
    static func card(_ text: String, to person: String, title: String, app: String, field: String, addressed: [String] = [], publish: Bool = false, otherwise: String? = nil) -> (question: String, to: String, control: String) {
        var place = title.replacingOccurrences(of: "\\s*[-–—|]\\s*\(NSRegularExpression.escapedPattern(for: app))$", with: "", options: .regularExpression)
        if fold(place) == fold(app) { place = "" }
        let to = short(person, 40)
        let nobody = Snapper.normalize(to).isEmpty, own = plainWords.union(boxWords), first = Snapper.normalize(field).split(separator: " ").first.map(String.init) ?? ""
        let box = own.contains(first), another = (box || !nobody && replies.contains(first)) && named(field, nobody ? "" : to, known: own.union(replies)).others
        // A mail: its fields say who gets it, all of them; its title is its subject.
        let sure = nobody || addressed.contains { named($0, to).others } || addressed.isEmpty && another ? []
            : (addressed.isEmpty ? [place, field] : addressed).filter { named($0, to) == (true, false) }
        let everyone = addressed.map { $0.replacingOccurrences(of: "^\\S+\\s*:?\\s*(recipients?\\b\\s*)?", with: "", options: .regularExpression) }.filter { $0.contains { $0.isLetter || $0.isNumber } }
        let who = sure.isEmpty ? short(everyone.joined(separator: ", "), 40) : to
        func says(_ place: String) -> Bool { !Snapper.normalize(place).split(separator: " ").map(String.init).allSatisfy { plainWords.union(boxWords).contains($0) || $0.allSatisfy(\.isNumber) } }
        let unread = !addressed.isEmpty && everyone.isEmpty   // its subject, or the inbox, is nobody
        var spot = unread ? "" : another && box ? field : [place, field].first(where: says) ?? ""
        // Short: the message must fit after it. But not without the name.
        if spot == field, box, spot.count > 24 { spot = spot.split(separator: " ").drop { own.contains(Snapper.normalize(String($0))) }.joined(separator: " ") }
        spot = short(spot, 24)
        // Some boxes hold a sign nobody sees after the text, or with none.
        let (what, control) = Judge.whole(text.trimmingCharacters(in: .whitespacesAndNewlines.union(.init(charactersIn: "\u{200b}\u{feff}"))), 60) { short(text, 60) }
        if what.isEmpty {
            if let otherwise { return (otherwise, "", "") }
            if !who.isEmpty { return (L("Je n'arrive pas à lire le texte : je l'envoie à %@ ?", who), sure.isEmpty ? "" : to, "") }
            return (spot.isEmpty ? L("Je ne vois ni le texte, ni à qui : j'envoie ?") : L("Je n'arrive pas à lire le texte : je l'envoie dans « %@ » ?", spot), "", "")
        }
        if publish { return (spot.isEmpty ? L("Je publie : « %@ » ?", what) : L("Je publie dans « %@ » : « %@ » ?", spot, what), "", control) }
        if !who.isEmpty { return (L("J'envoie à %@ : « %@ » ?", who, what), sure.isEmpty ? "" : to, control) }
        return (spot.isEmpty ? L("Je ne vois pas à qui : j'envoie « %@ » ?", what) : L("J'envoie dans « %@ » : « %@ » ?", spot, what), "", control)
    }

    /// On one line, and at most that long: cut after a whole word, with « … », never inside a number (« 4 250 € »).
    private static func short(_ text: String, _ limit: Int) -> String {
        let line = String(text.map { "«»".contains($0) ? "\"" : $0 }).split(whereSeparator: \.isWhitespace).joined(separator: " ")
        guard line.count > limit else { return line }
        let head = line.prefix(limit)
        let cut = head.lastIndex(of: " ").map { String(head[..<$0]) } ?? String(head.dropLast())
        let whole = cut.replacingOccurrences(of: "\\s[^\\s\\w]*\\d[\\d\\s.,]*$", with: "", options: .regularExpression)
        return (whole.isEmpty ? cut : whole) + "…"
    }

    private func shortLabel(_ args: [String: Any], fallback: String = "") -> String {
        let label = ((args["label"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        return String((label.isEmpty ? fallback : label).prefix(40))
    }
}

import AppKit
import ApplicationServices

/// Precise clicks. The model aims from a scaled-down picture, so its point can land a few pixels off a
/// small button. Before clicking, Talaria looks in the accessibility tree around that point for the
/// control the model named (`label`) and aims at that control instead: same idea as a screen reader
/// finding a button by its name.
enum Snapper {
    struct Hit {
        let point: CGPoint       // where to click
        let label: String        // the control's own name
        let role: String
        let moved: Double        // points between the model's point and the click
        let score: Double        // 1 = same name
    }

    /// Roles worth clicking. Text and images count too: in web pages the name often sits on them.
    static let roles: Set<String> = [
        "AXButton", "AXLink", "AXMenuItem", "AXMenuBarItem", "AXMenuButton", "AXPopUpButton", "AXCheckBox",
        "AXRadioButton", "AXTab", "AXCell", "AXRow", "AXStaticText", "AXTextField", "AXTextArea", "AXComboBox",
        "AXSearchField", "AXDisclosureTriangle", "AXImage", "AXSegment", "AXToolbarButton", "AXIncrementor",
        "AXSlider", "AXOutlineRow", "AXHeading", "AXListItem", "AXDockItem",
    ]

    private static var webEnabled = Set<pid_t>()

    /// The best control named like `wanted` within `radius` points of `target`, or nil (click where the
    /// model said). Gives up after `budget` seconds so a click is never held back long.
    static func snap(_ target: CGPoint, label wanted: String, radius: CGFloat, budget: TimeInterval = 0.25) -> Hit? {
        let wantedFolded = normalize(wanted)
        guard !wantedFolded.isEmpty, AXIsProcessTrusted() else { return nil }
        guard let under = Inspector.element(at: target) else { return nil }
        var pid: pid_t = 0
        AXUIElementGetPid(under, &pid)
        enableWebAccessibility(pid)

        // Climb to a container that covers the whole search area, then search below it.
        let area = CGRect(x: target.x - radius, y: target.y - radius, width: radius * 2, height: radius * 2)
        var root = under
        for _ in 0..<8 {
            if let frame = frame(of: root), frame.contains(area) { break }
            guard let parent = element(root, kAXParentAttribute), role(of: parent) != "AXApplication" else { break }
            root = parent
            if role(of: root) == "AXWindow" { break }
        }

        let deadline = Date().addingTimeInterval(budget)
        var best: Hit?
        var queue: [(AXUIElement, Int)] = [(root, 0)]
        var visited = 0
        while !queue.isEmpty, visited < 900, Date() < deadline {
            let (node, depth) = queue.removeFirst()
            visited += 1
            let values = attributes(of: node)
            let nodeFrame = values.frame
            // Prune branches that are fully outside the search area (containers with no frame are kept).
            if let nodeFrame, nodeFrame.width > 0, nodeFrame.height > 0, !nodeFrame.intersects(area) { continue }
            if let nodeFrame, roles.contains(values.role), nodeFrame.width > 1, nodeFrame.height > 1 {
                let name = values.name.isEmpty ? childText(of: node) : values.name
                let score = similarity(normalize(name), wantedFolded)
                if score >= 0.6 {
                    let aim = aimPoint(in: nodeFrame, toward: target)
                    let moved = hypot(aim.x - target.x, aim.y - target.y)
                    if moved <= radius * 1.5 {
                        let hit = Hit(point: aim, label: name, role: values.role, moved: moved, score: score)
                        if best == nil || better(hit, than: best!) { best = hit }
                    }
                }
            }
            if depth < 14 {
                for child in values.children { queue.append((child, depth + 1)) }
            }
        }
        return best
    }

    // MARK: Scoring

    private static func better(_ a: Hit, than b: Hit) -> Bool {
        if abs(a.score - b.score) > 0.05 { return a.score > b.score }
        // Same name: prefer a real control over the text inside it, then the closest.
        let aText = a.role == "AXStaticText", bText = b.role == "AXStaticText"
        if aText != bText, abs(a.moved - b.moved) < 30 { return !aText }
        return a.moved < b.moved
    }

    /// The words that say no, once normalised. These three are the same in driver.py. « sin » alone is the calculator's sine.
    private static let not = #"\b(?:ne|pas|jamais|sans|non|aucune?|not|never|no|without|cannot|(?:do|does|ca|wo)n ?t|nicht|nie|niemals|nein|ohne|kein(?:e[mnrs]?)?|nunca|jamas|ningun[ao]?|sin(?= ))\b"#
    /// What undoes an action: said before it, or after it in German.
    private static let undo = #"^(?:arrete|annule|stop|cancel|undo|remove|dejar(?= de ))|\b(?:beenden|aufheben|abbrechen|entfernen)$"#
    /// After the whole name, how the thing is: « Boîte de réception 12 non lus », « Bluetooth, non connecté ».
    private static let state = #"^(?: \d+(?: \w+)?)? (?:non|not|no|pas|aucune?|nicht|kein(?:e[mnrs]?)?)\b"#
    /// Between the « no » and what it says no to: « No volver a mostrar », « Ne pas l'enregistrer ».
    private static let small: Set<Substring> = ["plus", "mehr", "mas", "erneut", "volver", "a", "de", "d", "l", "le", "la", "les", "m", "me",
                                                "s", "se", "the"]

    private static func negated(_ name: String) -> Bool { name.range(of: not, options: .regularExpression) != nil }

    /// A name normalised, without the « no » that answers a question: « Non, annuler » does cancel.
    static func plain(_ name: String) -> String {
        normalize(name.replacingOccurrences(of: #"(?i)^\W*(?:non?|nein)\s*[,!](?=\s*\w)"#, with: "", options: .regularExpression))
    }

    /// One says no to what the other does: « Ne pas enregistrer » and « Enregistrer », « Désactiver » and « Activer ».
    static func opposed(_ a: String, _ b: String) -> Bool {
        let a = plain(a), b = plain(b), one = sense(a), other = sense(b)
        return !one.denied.isDisjoint(with: other.done) || !other.denied.isDisjoint(with: one.done)
            || undoes(a, b) && holds(a, b) || undoes(b, a) && holds(b, a)
    }

    /// The words a name does, and the one it says no to: « Quitter sans enregistrer » does « quitter ».
    private static func sense(_ name: String) -> (done: Set<Substring>, denied: Set<Substring>) {
        let no = name.range(of: not, options: .regularExpression)
        let all = Set(name.split(separator: " "))
        let after = name[(no?.upperBound ?? name.endIndex)...].split(separator: " ")
        var denied = Set(after.first { !small.contains($0) && !negated(String($0)) }.map { [$0] } ?? [])
        for word in all {
            for start in ["un", "dis", "des", "de", "in", "ent"] where word.hasPrefix(start) && word.count >= start.count + 3 {
                denied.insert(word.dropFirst(start.count))
            }
        }
        denied.subtract(name[..<(no?.lowerBound ?? name.endIndex)].split(separator: " "))   // « Activer ou désactiver »
        return (all.subtracting(denied), denied)
    }

    /// « Arrêter de partager » undoes « Partager »; « Annuler l'envoi » is only the longer name of « Annuler ».
    private static func undoes(_ a: String, _ b: String) -> Bool {
        a.range(of: undo, options: .regularExpression).map { !holds(b, String(a[$0])) } ?? false
    }

    /// Both say no, or neither does: a name that says no is never the one that does not.
    static func agree(_ name: String, _ asked: String) -> Bool {
        if undoes(name, asked) || undoes(asked, name) { return false }
        return negated(name) == negated(asked)
            || name.hasPrefix(asked) && String(name.dropFirst(asked.count)).range(of: state, options: .regularExpression) != nil
    }

    /// From the start of a word: « activer » is not in « désactiver ».
    static func holds(_ name: String, _ part: String) -> Bool { !part.isEmpty && " \(name)".contains(" \(part)") }

    /// How well the name `a` answers to the name asked, `b`: 1 for the same, 0.8 when one holds the other, else shared words; 0 when
    /// only one of them says no.
    /// `inside`: an app's name may hold the other in the middle of a word (« Office » is LibreOffice).
    static func similarity(_ a: String, _ b: String, inside: Bool = false) -> Double {
        guard !a.isEmpty, !b.isEmpty else { return 0 }
        if a == b { return 1 }
        let held = inside ? (a.contains(b) || b.contains(a)) && !opposed(a, b) : holds(a, b) || holds(b, a)
        if a.count >= 3, b.count >= 3, held {
            guard agree(a, b) else { return 0 }
            let ratio = Double(min(a.count, b.count)) / Double(max(a.count, b.count))
            return ratio >= 0.4 ? 0.8 : 0.6
        }
        let wordsA = Set(a.split(separator: " ")), wordsB = Set(b.split(separator: " "))
        let shared = wordsA.intersection(wordsB).count
        guard shared > 0, agree(a, b) else { return 0 }
        return 0.7 * Double(shared) / Double(max(wordsA.count, wordsB.count))
    }

    static func normalize(_ text: String) -> String {
        let folded = fold(text)
        let cleaned = folded.unicodeScalars.map { CharacterSet.alphanumerics.contains($0) ? Character($0) : " " }
        return String(cleaned).split(separator: " ").joined(separator: " ")
    }

    /// Centre of a small control; for a large one (a text area, a row), the model's own point if it is
    /// inside, else the closest point a little inside the edge.
    private static func aimPoint(in frame: CGRect, toward target: CGPoint) -> CGPoint {
        let small = frame.width <= 420 && frame.height <= 90
        if small { return CGPoint(x: frame.midX, y: frame.midY) }
        let inset = frame.insetBy(dx: min(10, frame.width / 4), dy: min(6, frame.height / 4))
        return CGPoint(x: min(max(target.x, inset.minX), inset.maxX), y: min(max(target.y, inset.minY), inset.maxY))
    }

    // MARK: Accessibility reads

    struct Values {
        var role = ""
        var name = ""
        var held = false // that name is only what it holds, for want of a title
        var value = ""   // what a field or text holds, when its name is something else ("Résultat" → "84")
        var frame: CGRect?
        var children: [AXUIElement] = []
    }

    static let longText = 240   // characters: the sentence of a system dialog, before the lists cut it
    static func value(of text: String, in role: String) -> String { String(text.prefix(role == "AXStaticText" ? longText : 80)) }

    private static let fetched = [kAXRoleAttribute, kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute,
                                  kAXPositionAttribute, kAXSizeAttribute, kAXChildrenAttribute, kAXSubroleAttribute, kAXPlaceholderValueAttribute, kAXEnabledAttribute]

    /// Self-test: an invented window, read instead of the screen; a page's address is its value.
    static var testTree: [AXUIElement: Values]?

    /// Self-test: what an invented element answers to a question; nil when it says nothing.
    static var testAsk: ((AXUIElement, [String]) -> [AnyObject]?)?

    /// Several things of an element in one question. `late`: its app, busy, did not answer in time.
    static func ask(_ element: AXUIElement, _ what: [String] = fetched) -> (list: [AnyObject]?, late: Bool) {
        if let testAsk { return (testAsk(element, what), false) }
        var raw: CFArray?
        let error = AXUIElementCopyMultipleAttributeValues(element, what as CFArray, AXCopyMultipleAttributeOptions(), &raw)
        return (error == .success ? (raw as? [AnyObject]).flatMap { $0.count == what.count ? $0 : nil } : nil, error == .cannotComplete)
    }

    /// A window read once, for all that is asked of it at that moment: each of its elements answers once. What is read later is another reading.
    final class Reading {
        private var answers: [AXUIElement: [AnyObject]] = [:], lists: [AXUIElement: Set<AXUIElement>] = [:]

        func ask(_ element: AXUIElement) -> (list: [AnyObject]?, late: Bool) {
            if let known = answers[element] { return (known, false) }
            let now = Snapper.ask(element)
            answers[element] = now.list
            return now
        }

        func values(_ element: AXUIElement) -> Values {
            testTree != nil ? attributes(of: element) : ask(element).list.map(Snapper.read) ?? Values()
        }

        /// The rows of a long list that its app says are not on the screen: there may be thousands, and each is slow to ask. None when it does not say.
        func away(_ list: AXUIElement, _ role: String, _ children: [AXUIElement]) -> Set<AXUIElement> {
            if let known = lists[list] { return known }
            let rows = ["AXVisibleRows", "AXRows"]
            guard children.count > 40, let what = ["AXTable": rows, "AXOutline": rows, "AXList": ["AXVisibleChildren", "AXChildren"]][role],
                  let said = Snapper.ask(list, what).list, let shown = said[0] as? [AXUIElement], let all = (said[1] as? [AXUIElement]).map(Set.init),
                  !shown.isEmpty, all.isSuperset(of: shown) else { return [] }
            lists[list] = all.subtracting(shown)
            return lists[list]!
        }
    }

    /// Its name among its title, its description and what it holds.
    static func naming(_ texts: [String]) -> (name: String, held: Bool) {
        let name = texts.first(where: { !$0.isEmpty && $0.count <= 120 }) ?? ""
        return (name, !name.isEmpty && name == texts.last)
    }

    static func attributes(of element: AXUIElement) -> Values {
        if let testTree { return testTree[element] ?? Values() }
        return ask(element).list.map(read) ?? Values()
    }

    /// What macOS answers for `fetched`, in its order.
    static func read(_ list: [AnyObject]) -> Values {
        var values = Values()
        guard list.count >= 9 else { return values }
        values.role = (list[0] as? String) ?? ""
        let secret = (list[7] as? String) == kAXSecureTextFieldSubrole   // a password: neither read nor counted, only that there is one
        (values.name, values.held) = naming([list[1], list[2], secret ? "" as NSString : list[3]].map { ($0 as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines) })
        if secret {
            values.value = (list[3] as? String ?? "").isEmpty ? "" : "••••"
        } else if let held = list[3] as? String {
            let text = held.trimmingCharacters(in: .whitespacesAndNewlines)
            // A password that is shown takes the place of the words that asked for it, the field's only title: macOS still has them.
            if values.held || values.name.isEmpty, !text.isEmpty, let asked = list[8] as? String, Mask.isPasswordLabel(asked) { (values.name, values.held) = (asked, false) }
            if text != values.name { values.value = value(of: text, in: values.role) }
        } else if let state = list[3] as? NSNumber, Inspector.toggleRoles.contains(values.role) {
            values.value = state.intValue != 0 ? "on" : "off"  // a box, a switch or a choice: whether it is on
        }
        var origin = CGPoint.zero, size = CGSize.zero
        if CFGetTypeID(list[4]) == AXValueGetTypeID(), CFGetTypeID(list[5]) == AXValueGetTypeID() {
            // swiftlint:disable:next force_cast
            let position = list[4] as! AXValue, extent = list[5] as! AXValue
            if AXValueGetValue(position, .cgPoint, &origin), AXValueGetValue(extent, .cgSize, &size) {
                values.frame = CGRect(origin: origin, size: size)
            }
        }
        if let children = list[6] as? [AXUIElement] { values.children = children }
        return values
    }

    /// A button in a web page often has no name of its own: the text is in its children.
    static func childText(of element: AXUIElement, by read: (AXUIElement) -> Values = attributes) -> String {
        var collected: [String] = []
        var queue: [(AXUIElement, Int)] = [(element, 0)]
        while !queue.isEmpty, collected.count < 4 {
            let (node, depth) = queue.removeFirst()
            let values = read(node)
            if depth > 0, !values.name.isEmpty { collected.append(values.name) }
            if depth < 3 { queue += values.children.prefix(8).map { ($0, depth + 1) } }
        }
        return collected.joined(separator: " ")
    }

    private static func frame(of element: AXUIElement) -> CGRect? { attributes(of: element).frame }

    private static func role(of element: AXUIElement) -> String {
        var value: CFTypeRef?
        AXUIElementCopyAttributeValue(element, kAXRoleAttribute as CFString, &value)
        return (value as? String) ?? ""
    }

    private static func element(_ element: AXUIElement, _ attribute: String) -> AXUIElement? {
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(element, attribute as CFString, &value) == .success, let value,
              CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
        return unsafeBitCast(value, to: AXUIElement.self)
    }

    /// Chrome-family browsers and Electron apps only build their page's accessibility tree when an
    /// assistive app asks for it (AXManualAccessibility), as VoiceOver does. Asked once per app.
    private static func enableWebAccessibility(_ pid: pid_t) {
        guard pid > 0, !webEnabled.contains(pid), Settings.shared.data.webAccessibility,
              let app = NSRunningApplication(processIdentifier: pid) else { return }
        webEnabled.insert(pid)
        let bundle = app.bundleIdentifier ?? ""
        let chromium = ["com.google.Chrome", "com.brave.Browser", "com.microsoft.edgemac", "company.thebrowser.Browser",
                        "com.vivaldi.Vivaldi", "org.chromium.Chromium"].contains(bundle)
        let electron = app.bundleURL.map {
            FileManager.default.fileExists(atPath: $0.appendingPathComponent("Contents/Frameworks/Electron Framework.framework").path)
        } ?? false
        guard chromium || electron else { return }
        AXUIElementSetAttributeValue(AXUIElementCreateApplication(pid), "AXManualAccessibility" as CFString, kCFBooleanTrue)
    }
}

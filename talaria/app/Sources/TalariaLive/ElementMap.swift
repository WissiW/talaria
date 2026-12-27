import AppKit
import ApplicationServices

/// The controls of the window in front, read from macOS accessibility and numbered for the brain, the way
/// a screen reader sees them. The brain then says "click 12" and Talaria clicks that control's exact
/// centre: no pixel guessing, whatever the screen size. A control that is not on screen yet can be found
/// by name, waiting for it to appear, so a whole sequence runs in one turn.
struct ScreenControl {
    let id: Int
    let role: String
    let label: String
    let frame: CGRect   // global screen points
    var value = ""      // what it holds, when that is not its name
    var typed = false   // its name is what a field holds, for want of a title: kept out of the trace and the history
    var center: CGPoint { CGPoint(x: frame.midX, y: frame.midY) }
    /// Its name for the trace.
    var told: String { typed ? ElementMap.unnamed : label }
}

final class ElementMap {
    private let lock = NSLock()
    private var latest: [ScreenControl] = []
    private var sent: [ScreenControl] = []   // the list the brain is looking at: its numbers mean these
    private let webEnabled = Locked(Set<pid_t>())
    private var last: (front: Front, complete: Bool, at: Date)?   // the last read of the window, whatever it was for

    /// Up to this many controls go to the brain (the list costs prompt tokens).
    var limit = 120
    private var left = 0   // how many more were read, at least: the list says so
    private var short = false   // so was the list the brain was sent
    private var told: [String: String] = [:]   // the names and values that hold a card, an IBAN, a key or a password, as they leave

    var controls: [ScreenControl] {
        lock.lock(); defer { lock.unlock() }
        return latest
    }

    func clear() {
        lock.lock(); latest = []; sent = []; last = nil; lock.unlock()
    }

    /// The control behind a number the brain gave. Numbers are those of the list it was last sent: the list
    /// read again meanwhile (while the user speaks, for instance) must not change what "click 12" means.
    func control(_ id: Int) -> ScreenControl? {
        lock.lock(); defer { lock.unlock() }
        return sent.first { $0.id == id }
    }

    /// The list the brain was sent: what its numbers and its places mean.
    var asSent: [ScreenControl] { lock.lock(); defer { lock.unlock() }; return sent }

    /// The control of the list the brain was sent that carries this name, if any.
    func sentNamed(_ label: String) -> ScreenControl? {
        lock.lock(); let list = sent; lock.unlock()
        return ElementMap.best(label, in: list)
    }

    /// The same control where it is now, after earlier actions of the turn may have moved it; nil when no
    /// control of that name and kind is there any more.
    func relocate(_ control: ScreenControl) -> ScreenControl? {
        look(budget: 0.25, limit: 400).controls
            .filter { $0.role == control.role && $0.label == control.label }
            .min { hypot($0.center.x - control.center.x, $0.center.y - control.center.y)
                 < hypot($1.center.x - control.center.x, $1.center.y - control.center.y) }
    }

    /// The whole of what is in front, names uncut, for a question to the user: before it is asked, and after the yes. The
    /// lists the brain was given stay as they are. `point`: where a click goes, for a dialog that is no window of the app in front.
    func front(at point: CGPoint? = nil, budget: TimeInterval = 0.8) -> Front {
        guard let over = point.flatMap(Inspector.windowOver) else { return look(budget: budget, limit: 400, whole: true) }
        return Front(app: over.app.processIdentifier, title: over.title,
                     controls: ElementMap.read(budget: budget, limit: 400, webEnabled: webEnabled, app: over.app, menus: false, whole: true, window: over.window), over: true)
    }

    /// Reads the window, and keeps what was read for `known`.
    private func look(budget: TimeInterval, limit: Int, whole: Bool = false, left: UnsafeMutablePointer<Int>? = nil) -> Front {
        var front = Front(app: Inspector.frontApp()?.processIdentifier ?? 0, title: Inspector.frontWindowTitle())
        let start = Date()
        front.controls = ElementMap.read(budget: budget, limit: limit, webEnabled: webEnabled, whole: whole, left: left)
        front.cut = front.controls.count >= limit || Date().timeIntervalSince(start) >= budget
        lock.lock(); last = (front, !front.controls.isEmpty && !front.cut, Date()); lock.unlock()
        return front
    }

    /// The window as it was last read, for what is asked at each key: read again only when it was not read to its end, when another
    /// has come in front, after `outdate`, or when it is older than `age`: a page changes by itself too.
    func known(within age: TimeInterval = .infinity) -> Front {
        let app = Inspector.frontApp()?.processIdentifier ?? 0, title = Inspector.frontWindowTitle()
        lock.lock(); let last = last; lock.unlock()
        if let last, last.complete, last.front.app == app, last.front.title == title, Date().timeIntervalSince(last.at) < age { return last.front }
        let front = look(budget: 0.3, limit: 400)
        lock.lock(); self.last = (front, true, Date()); lock.unlock()   // as far as it could: not again for the next key
        return front
    }

    /// A gesture may have changed what the window shows.
    func outdate() { lock.lock(); last = nil; lock.unlock() }

    /// Reads the front window (and the app's menu bar) now and numbers its controls. Talaria's own windows
    /// are never the front app (the pill does not activate). Returns [] without accessibility permission.
    @discardableResult
    func capture(budget: TimeInterval = 0.3) -> [ScreenControl] {
        var left = 0
        let found = look(budget: budget, limit: limit, left: &left).controls
        lock.lock()
        latest = found
        self.left = left
        lock.unlock()
        return found
    }

    /// What the window shows now, as texts: every control's name and value. Compared before and after a plan,
    /// it says what the plan made appear (a result, a total) without another look by the model.
    func texts() -> [String] {
        let list = ElementMap.read(budget: 0.3, limit: 400, webEnabled: webEnabled)
        remember(list)
        return list.map { ElementMap.text(of: $0) }
    }

    /// The texts of the list the brain was sent with the request: the "before" of a plan.
    func sentTexts() -> [String] {
        lock.lock(); defer { lock.unlock() }
        return (sent.isEmpty ? latest : sent).map { ElementMap.text(of: $0) }
    }

    /// What the window's fields for who gets a mail, or a copy of it, hold now (« À : Paul Martin »).
    func addressed() -> [String] {
        ElementMap.addressed(ElementMap.read(budget: 0.25, limit: 400, webEnabled: webEnabled))
    }

    /// The first word of such a field. The same as in driver.py.
    static let addressWords = Set(("a to para an destinataire destinataires recipient recipients destinatario destinatarios empfanger "
        + "cc cci bcc cco copie copy copia kopie blindkopie").split(separator: " ").map(String.init))

    static func addressed(_ list: [ScreenControl]) -> [String] {
        list.filter { kind($0.role) == "champ" && addressWords.contains(String(fold($0.label).prefix { $0.isLetter })) }.map { "\($0.label) \($0.value)" }
    }

    static func text(of control: ScreenControl) -> String {
        let shown = control.value.isEmpty || control.value == control.label ? control.label
            : (control.label == "(champ)" ? control.value : control.value)
        return shown.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// The texts that appeared between `before` and `after`; and the one value to say, when there is a single
    /// one (or a single number among them: a calculator shows the expression and its result).
    static func appeared(before: [String], after: [String], typed: [String] = []) -> (changed: [String], value: String?) {
        var left = Dictionary(before.map { ($0, 1) }, uniquingKeysWith: +)
        var changed: [String] = []
        // What the plan typed shows up too (the field, the expression above a result): never the value read.
        let squeeze = { (text: String) in
            String(fold(text).unicodeScalars.filter(CharacterSet.alphanumerics.contains).map(Character.init))
        }
        let echoes = typed.map(squeeze).filter { !$0.isEmpty }
        for text in after where !text.isEmpty {
            if let n = left[text], n > 0 { left[text] = n - 1; continue }
            let squeezed = squeeze(text)
            if !squeezed.isEmpty, echoes.contains(where: { $0 == squeezed || ($0.count >= 4 && squeezed.contains($0)) }) { continue }
            if !changed.contains(text) { changed.append(text) }
        }
        if changed.count == 1 { return (changed, changed[0]) }
        let numeric = changed.filter { text in
            text.contains(where: \.isNumber)
                && text.unicodeScalars.allSatisfy { CharacterSet(charactersIn: "0123456789 \u{a0}\u{202f},.-−%€$£").contains($0) }
        }
        return (changed, numeric.count == 1 ? numeric[0] : nil)
    }

    /// A control by name, read fresh, waiting up to `timeout` for it to appear (an app opening, a menu).
    func wait(for label: String, timeout: TimeInterval, cancelled: () -> Bool) -> ScreenControl? {
        let started = Date()
        let deadline = started.addingTimeInterval(timeout)
        var previous: [String] = []
        var unchanged = 0
        repeat {
            let found = look(budget: 0.25, limit: 400).controls
            let hidden = ElementMap.hidden(label, in: found)
            if let best = hidden.map({ $0.count == 1 ? $0[0] : nil }) ?? ElementMap.best(label, in: found) {
                remember(found)
                return best
            }
            if cancelled() { return nil }
            // The window has stopped changing and the name is not in it: it will not come (a name the app does not
            // use). The model looks at the screen now instead of waiting out the whole timeout.
            let names = found.map { "\($0.role) \($0.label)" }
            unchanged = !found.isEmpty && names == previous ? unchanged + 1 : 0
            previous = names
            if unchanged >= 3, Date().timeIntervalSince(started) >= 1.2 { return nil }
            usleep(120_000)
        } while Date() < deadline
        return nil
    }

    /// The list as the brain reads it: `12 button «Transactions» 312,45` (position 0-1000 across the frame).
    func describe(frame: (CGPoint) -> (Double, Double)) -> String {
        lock.lock(); sent = latest; short = left > 0; let list = sent, left = left; lock.unlock()
        remember(list, anew: true)
        return ElementMap.describe(list, frame: frame)
            + (left > 0 && !list.isEmpty ? "\n(au moins \(left) autres contrôles ne sont pas dans cette liste : cible-les par leur label)" : "")
    }

    static func describe(_ list: [ScreenControl], frame: (CGPoint) -> (Double, Double)) -> String {
        guard !list.isEmpty else { return "" }
        var lines = ["[Contrôles de la fenêtre au premier plan : numéro, type, nom, position 0-1000]"]
        for (control, sent) in zip(list, covered(list)) {
            let (x, y) = frame(control.center)
            lines.append("\(control.id) \(ElementMap.kind(control.role)) «\(sent.label)»\(sent.value.isEmpty ? "" : " = «\(sent.value)»") \(Int(x.rounded())),\(Int(y.rounded()))")
        }
        return lines.joined(separator: "\n")
    }

    // MARK: What leaves this Mac: a card, an IBAN, a key or a password is covered in it; in here, a name stays whole

    /// The names and values of a list as they leave: a card can be written in four boxes, an IBAN over two lines.
    static func covered(_ list: [ScreenControl]) -> [(label: String, value: String)] {
        let texts = Mask.coverAll(list.map { $0.value.isEmpty ? ($0.label, $0.frame, 48) : ($0.value, $0.frame, 80) })   // as long as read() leaves them
        let titles = list.filter { $0.role == "AXStaticText" && Mask.isPasswordLabel($0.label) }
        return zip(list, texts).map { control, text in
            let typed = ["AXTextField", "AXTextArea", "AXComboBox"].contains(control.role) && !Judge.looksFor(control.label)   // not a menu nor a box that tells of passwords
            if typed, titles.contains(where: { Mask.isTitled(control.frame, by: $0.frame) }) {   // shown, it may be given as the field's name
                return (control.label == unnamed || Mask.isPasswordLabel(control.label) ? control.label : Mask.password(control.label), Mask.password(control.value))
            }
            return control.value.isEmpty ? (text, "") : (Mask.cover(control.label, cut: 48), typed ? Mask.value(text, of: control.label) : text)
        }
    }

    /// Where the window in front shows a password, or a number typed in boxes, by what macOS says of its fields: a picture alone does not tell a
    /// word from a password. In screen points.
    static func shown(in window: AXUIElement? = nil, of app: NSRunningApplication? = nil) -> [CGRect] {
        if testWindow == nil, ScreenStreamer.testShot != nil { return [] }   // self-test: an invented screen
        let list = read(budget: 0.3, limit: 400, webEnabled: webShown, app: app, menus: false, window: window)
        return zip(list, covered(list)).filter { kind($0.role) == "champ" && ($1.value == Mask.mark || $1.label == Mask.mark) }.map(\.0.frame)
    }
    private static let webShown = Locked(Set<pid_t>())

    private func remember(_ list: [ScreenControl], anew: Bool = false) {
        var found: [String: String] = [:]
        for (control, sent) in zip(list, ElementMap.covered(list)) {
            if sent.label != control.label { found[control.label] = sent.label }
            if sent.value != control.value { found[control.value] = sent.value }
        }
        lock.lock(); defer { lock.unlock() }
        if anew { told = found } else { told.merge(found) { $1 } }
    }

    /// What is said of a step, as it leaves: a name read cut short, or in pieces, is covered as in the list.
    func covered(_ value: Any) -> Any {
        if let text = value as? String {
            lock.lock(); let names = told; lock.unlock()
            if let name = names[text] { return name }
            return Mask.cover(names.filter { $0.key.count > 3 }.sorted { $0.key.count > $1.key.count }.reduce(text) { $0.replacingOccurrences(of: $1.key, with: $1.value) })
        }
        if let list = value as? [Any] { return list.map(covered) }
        return (value as? [String: Any]).map { $0.mapValues(covered) } ?? value
    }

    /// The controls a covered name (« Compte [masqué] ») may mean; nil for an ordinary name, which is looked for as usual.
    static func hidden(_ label: String, in list: [ScreenControl]) -> [ScreenControl]? {
        guard fold(label).contains("masqu") else { return nil }
        let wanted = Snapper.normalize(label), same = zip(list, covered(list)).filter { Snapper.normalize($1.label) == wanted }
        let found = same.filter { $0.label != $1.label }.map(\.0)
        return !found.isEmpty ? found : same.isEmpty && label.range(of: written, options: .regularExpression) != nil ? [] : nil
    }
    private static let written = #"(?i)[\[(]\s*masqu[ée]\s*[\])]"#   // Mask.mark, as a model writes it back

    /// What the model says a step is about, for the person's eyes: « [masqué] » is the number in the name of the control it gives; or the one on
    /// its line, when each of the window's others is on the line of another button of that name. Else the words stay and say that it is hidden: the
    /// wrong account is never named. So do a payment's, whose question holds no number but its amount (Consent.maySay). Nothing but the mark: "",
    /// the control's name says more. The same as in driver.py. `missing`: the list is not whole.
    static func inFull(_ about: String, beside number: Int?, in list: [ScreenControl], missing: Bool = false, pays: Bool = false) -> String {
        func put(_ words: String) -> String { about.replacingOccurrences(of: written, with: NSRegularExpression.escapedTemplate(for: words), options: .regularExpression) }
        let rest = put("")
        guard rest != about else { return about }
        var found = Set<String>()
        if !pays, about.ranges(of: try! Regex(written)).count == 1, let aimed = list.first(where: { $0.id == number }) {
            func numbers(_ one: ScreenControl) -> [String] { Mask.numbers(in: one.label) + Mask.numbers(in: one.value) }
            let hidden = zip(list, covered(list)).filter { $0.label != $1.label || $0.value != $1.value }.map(\.0), there = Consent.line(of: aimed, in: hidden)
            let rows = Set(list.filter { $0.role == aimed.role && $0.label == aimed.label }.flatMap { Consent.line(of: $0, in: hidden) }.map(\.id))
            found = Set(Mask.numbers(in: aimed.label))
            if found.isEmpty, !missing, rows.count == hidden.count, there.allSatisfy({ !numbers($0).isEmpty }) { found = Set(there.flatMap(numbers)) }
        }
        if found.count == 1, let number = found.first { return put(number) }
        return rest.contains { $0.isLetter || $0.isNumber } ? put(L("(numéro masqué)")) : ""
    }

    /// A call that names a control as the model got it, covered: with its real name, when its number or the list tells which it is.
    func uncovered(_ args: [String: Any]) -> [String: Any] {
        var args = args, number = (args["element"] as? NSNumber)?.intValue ?? (args["element"] as? String).flatMap { Int($0) }
        lock.lock(); let list = sent, short = short; lock.unlock()
        if let label = args["label"] as? String, let given = number, let found = ElementMap.hidden(label, in: list), let one = found.first(where: { $0.id == given }) ?? (found.count == 1 ? found[0] : nil) {
            (args["element"], args["label"], number) = (one.id, one.label, one.id)
        }
        if let about = args["about"] as? String { args["about"] = ElementMap.inFull(about, beside: number, in: list, missing: short, pays: Consent.declared(args["intent"] as? String ?? "") == "pay") }
        return args
    }

    /// Whether this is such a name, of the list the brain was sent.
    func isHidden(_ label: String) -> Bool {
        lock.lock(); let list = sent; lock.unlock()
        return ElementMap.hidden(label, in: list) != nil
    }

    // MARK: Matching names

    /// What symbols are called by the apps (Calculator: "×" is "multiply" / "multiplier"…).
    private static let aliases: [String: [String]] = [
        "×": ["multiply", "multiplier", "fois", "times"], "x": ["multiply", "multiplier", "fois"], "*": ["multiply", "multiplier"],
        "÷": ["divide", "diviser", "divise"], "/": ["divide", "diviser"], "+": ["add", "plus", "ajouter"],
        "-": ["subtract", "minus", "moins", "soustraire"], "−": ["subtract", "minus", "moins", "soustraire"],
        "=": ["equals", "egal", "egale", "equal"], "%": ["percent", "pourcentage", "pour cent"],
        ",": ["decimal", "virgule", "point decimal"], ".": ["decimal", "point", "virgule"],
        "ac": ["all clear", "clear", "effacer", "tout effacer", "c"], "c": ["clear", "effacer"],
        "±": ["negate", "plus moins", "changer de signe"], "+/-": ["negate", "changer de signe"],
    ]

    static func best(_ wanted: String, in controls: [ScreenControl]) -> ScreenControl? {
        let raw = wanted.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let names = [Snapper.normalize(wanted)] + (aliases[raw] ?? []).map(Snapper.normalize)
        var best: (Double, ScreenControl)?
        for control in controls {
            let labels = Set([Snapper.normalize(control.label), Snapper.plain(control.label)])
            let rawLabel = control.label.trimmingCharacters(in: .whitespaces).lowercased()
            var score = names.flatMap { name in labels.map { Snapper.similarity($0, name) } }.max() ?? 0
            if !raw.isEmpty, rawLabel == raw { score = 1 }   // symbols the normaliser would drop ("=", "×")
            // A button beats a text with the same name; among equals, the first (top-left) wins.
            if control.role == "AXStaticText" { score -= 0.05 }
            if score >= 0.75, best == nil || score > best!.0 { best = (score, control) }
        }
        return best?.1
    }

    /// The control a number and a name point to. When they disagree, the name is what the brain meant. A longer name that
    /// holds it (a message, cut short) keeps its number, unless another control has exactly that name: « Quitter » beside
    /// « Quitter sans enregistrer ». nil: that control is the opposite of the name, and nothing else carries it.
    static func meant(_ control: ScreenControl, _ label: String, named: ScreenControl?) -> ScreenControl? {
        let wanted = Snapper.normalize(label), opposite = Snapper.opposed(label, control.label)
        if label.isEmpty || (!opposite && best(label, in: [control]) != nil) { return control }
        if let named, opposite || !Snapper.holds(Snapper.normalize(control.label), wanted) || Snapper.normalize(named.label) == wanted { return named }
        return opposite ? nil : control
    }

    // MARK: Reading the accessibility tree

    static let unnamed = "(champ)"   // a field with no name of its own

    private static let clickable: Set<String> = [
        "AXButton", "AXLink", "AXMenuItem", "AXMenuBarItem", "AXMenuButton", "AXPopUpButton", "AXCheckBox",
        "AXRadioButton", "AXTab", "AXTextField", "AXTextArea", "AXSearchField", "AXComboBox", "AXDisclosureTriangle",
        "AXSegment", "AXToolbarButton", "AXSlider", "AXIncrementor", "AXCell", "AXRow", "AXOutlineRow", "AXListItem",
        "AXImage", "AXHeading", "AXStaticText",
    ]

    static func kind(_ role: String) -> String {
        switch role {
        case "AXButton", "AXToolbarButton", "AXMenuButton", "AXPopUpButton", "AXDisclosureTriangle", "AXSegment": return "bouton"
        case "AXLink": return "lien"
        case "AXMenuItem", "AXMenuBarItem": return "menu"
        case "AXTextField", "AXTextArea", "AXSearchField", "AXComboBox": return "champ"
        case "AXCheckBox": return "case"
        case "AXRadioButton", "AXTab": return "onglet"
        case "AXCell", "AXRow", "AXOutlineRow", "AXListItem": return "ligne"
        case "AXStaticText", "AXHeading": return "texte"
        case "AXImage": return "image"
        default: return "contrôle"
        }
    }

    /// Talaria's own switch in Hermes: "sors d'ici" must never make it stop itself.
    private static func isOwn(_ label: String) -> Bool {
        let name = label.lowercased()
        return name == "talaria:button" || ["arrêter talaria", "stop talaria", "detener talaria", "talaria beenden"].contains(name)
    }

    /// The names of the controls in the window of an app that is open but not in front, read before it is brought
    /// forward: the brain can then plan its clicks by name in the same reply as open_app, instead of opening the app,
    /// looking, and only then clicking (one trip to the model instead of two). No menu bar: only the window.
    static func names(of app: NSRunningApplication, budget: TimeInterval = 0.25, limit: Int = 90) -> [String] {
        var seen = Set<String>()
        let list = read(budget: budget, limit: limit, webEnabled: Locked([]), app: app, menus: false)
        return zip(list, covered(list))
            .filter { $0.0.role != "AXStaticText" && $0.0.label != "(champ)" }
            .map(\.1.label)
            .filter { seen.insert(Snapper.normalize($0)).inserted }
    }

    /// The same as `front`, of the window of an app, wherever they have gone on to; nothing is asked of that app but what it lists already,
    /// unless `asks`: its page too. `menus`: with its menu bar. `reading`: the one being made of this window, when there is one.
    static func front(_ window: AXUIElement, of app: NSRunningApplication, title: String, budget: TimeInterval = 0.8, menus: Bool = false, asks: Bool = false,
                      reading: Snapper.Reading = .init()) -> Front {
        var left = 0
        let start = Date(), found = read(budget: budget, limit: 400, webEnabled: Locked(asks ? [] : [app.processIdentifier]), app: app, menus: menus, whole: true, window: window, left: &left, reading: reading)
        return Front(app: app.processIdentifier, title: title, controls: found, cut: left > 0 || Date().timeIntervalSince(start) >= budget)
    }

    /// Self-test: a stand-in for the window in front.
    static var testWindow: (() -> [ScreenControl])?
    /// Self-test: an invented window, read as the one of the app asked for.
    static var testRoot: AXUIElement?

    private static func read(budget: TimeInterval, limit: Int, webEnabled: Locked<Set<pid_t>>,
                             app chosen: NSRunningApplication? = nil, menus: Bool = true, whole: Bool = false, window: AXUIElement? = nil,
                             left: UnsafeMutablePointer<Int>? = nil, reading: Snapper.Reading = .init()) -> [ScreenControl] {
        if let testWindow { return testWindow() }
        guard AXIsProcessTrusted(), let app = chosen ?? Inspector.frontApp(),
              app.processIdentifier != ProcessInfo.processInfo.processIdentifier || testRoot != nil,
              // In front or behind, whoever asks: nothing of a protected app is read.
              !Veil.protects(app) else { return [] }
        let pid = app.processIdentifier
        let root = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(root, 0.3)
        if Settings.shared.data.webAccessibility, webEnabled.withLock({ $0.insert(pid).inserted }) {
            // Chrome-family and Electron apps build their page tree on request
            AXUIElementSetAttributeValue(root, "AXManualAccessibility" as CFString, kCFBooleanTrue)
        }
        var starts: [AXUIElement] = (testRoot ?? window).map { [$0] } ?? []
        var value: CFTypeRef?
        if starts.isEmpty, AXUIElementCopyAttributeValue(root, kAXFocusedWindowAttribute as CFString, &value) == .success, let value,
           CFGetTypeID(value) == AXUIElementGetTypeID() {
            starts.append(unsafeBitCast(value, to: AXUIElement.self))
        }
        var menuBar: CFTypeRef?
        if menus, AXUIElementCopyAttributeValue(root, kAXMenuBarAttribute as CFString, &menuBar) == .success, let menuBar,
           CFGetTypeID(menuBar) == AXUIElementGetTypeID() {
            starts.append(unsafeBitCast(menuBar, to: AXUIElement.self))
        }
        let screen = NSScreen.screens.reduce(CGRect.null) { box, s in
            // NSScreen is bottom-left; accessibility is top-left from the primary screen's top.
            let primary = NSScreen.screens.first?.frame.height ?? s.frame.height
            return box.union(CGRect(x: s.frame.minX, y: primary - s.frame.maxY, width: s.frame.width, height: s.frame.height))
        }
        let deadline = Date().addingTimeInterval(budget)
        var found: [(Snapper.Values, CGRect, String, typed: Bool)] = []
        var texts: [(Snapper.Values, CGRect, String, typed: Bool)] = []
        var queue: [(AXUIElement, Int, CGRect?, inPage: Bool, inField: Bool)] = starts.map { ($0, 0, nil, false, false) }
        var visited = 0, skipped = 0, asking = false
        var title = "", page = Veil.Page()   // of the window, as this list is read: it may have changed since it was last checked
        while !queue.isEmpty, visited < 2500, Date() < deadline, found.count < limit * 2 {
            let (node, depth, clip, inPage, inField) = queue.removeFirst()
            visited += 1
            let values = reading.values(node), field = kind(values.role) == "champ"
            if depth == 0, values.role == "AXWindow" { title = values.name }
            if !inPage, page.typed.isEmpty { page.typed = Veil.typed(in: values) }
            if !inPage, values.role == "AXWebArea" { page.meet(node, named: values.name, until: deadline) }
            if whole, values.role == "AXSheet", !asking {   // a dialog over the window: it alone asks
                asking = true
                found = []; texts = []; queue = queue.filter { $0.1 == 0 }
            }
            var visible = clip ?? screen
            if let frame = values.frame, frame.width > 0, frame.height > 0 {
                guard frame.intersects(visible) else { continue }   // scrolled out or off screen
                if ["AXScrollArea", "AXWindow", "AXWebArea"].contains(values.role) { visible = visible.intersection(frame) }
            }
            if let frame = values.frame, clickable.contains(values.role), frame.width > 2, frame.height > 2 {
                // A long text has no name, only the start of what it says.
                let name = !values.name.isEmpty ? values.name : values.role != "AXStaticText" ? Snapper.childText(of: node, by: reading.values) : whole ? values.value + (values.value.count == Snapper.longText ? "…" : "") : ""
                let label = String(name.replacingOccurrences(of: "\n", with: " ").prefix(!whole ? 48 : values.role == "AXStaticText" ? Snapper.longText + 1 : 120))
                if isOwn(label) { continue }
                if !label.isEmpty || ["AXTextField", "AXTextArea", "AXSearchField"].contains(values.role) {
                    let entry = (values, frame, label.isEmpty ? "(champ)" : label, typed: inField || field && !label.isEmpty && (values.held || values.name.isEmpty))
                    if values.role == "AXStaticText" { texts.append(entry) } else { found.append(entry) }
                }
            }
            // A menu's items are listed only while it is open (closed menus stay in the tree).
            var descend = depth < 18
            if values.role == "AXMenuBarItem" {
                var selected: CFTypeRef?
                AXUIElementCopyAttributeValue(node, kAXSelectedAttribute as CFString, &selected)
                descend = (selected as? Bool) == true
            }
            if descend {
                let away = inPage ? [] : reading.away(node, values.role, values.children)
                skipped += away.count
                for child in values.children where !away.contains(child) { queue.append((child, depth + 1, visible, inPage || values.role == "AXWebArea", inField || field)) }
            }
        }
        if Veil.reason(title: title, browser: Veil.browses(app), page: page) != nil { return [] }
        // Buttons and fields first; texts only where no control already carries that name.
        let names = Set(found.map { Snapper.normalize($0.2) })
        let extra = texts.filter { !names.contains(Snapper.normalize($0.2)) }
        let chosen = (found + extra).prefix(limit).sorted {
            abs($0.1.minY - $1.1.minY) > 6 ? $0.1.minY < $1.1.minY : $0.1.minX < $1.1.minX
        }
        // More rows than were ever read to their end: the window is still not said to be all read.
        left?.pointee = found.count + extra.count - chosen.count + (whole ? queue.count + (visited + skipped < 2500 ? 0 : skipped) : 0)
        return chosen.enumerated().map { ScreenControl(id: $0.offset + 1, role: $0.element.0.role, label: $0.element.2,
                                                       frame: $0.element.1,
                                                       value: $0.element.0.value.prefix(80).replacingOccurrences(of: "\n", with: " "),
                                                       typed: $0.element.typed) }
    }
}

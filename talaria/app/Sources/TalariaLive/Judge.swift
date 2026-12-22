import AppKit

/// One of the plugin's rules (safety.py), sent as a regular expression, read without case and line by line. Not sent (Hermes has
/// not answered yet, an older plugin), it finds nothing; sent and not readable here, it finds itself everywhere: that asks, and
/// never opens the door.
struct Rule {
    private let regex: NSRegularExpression?
    let known: Bool
    var unread: Bool { known && regex == nil }

    init(_ pattern: String?) {
        known = pattern != nil
        regex = pattern.flatMap { try? NSRegularExpression(pattern: $0, options: [.caseInsensitive, .anchorsMatchLines]) }
        if unread { Trace.log("RÈGLE ILLISIBLE : \(pattern?.prefix(40) ?? "")") }
    }

    func found(in text: String) -> Bool {
        let text = text.precomposedStringWithCanonicalMapping as NSString   // an app's name can have its accents apart
        return !places(in: text as String, NSRange(location: 0, length: text.length), first: true).isEmpty
    }

    /// Where it starts in this part of the text; the part's own start when the search had to be given up.
    func places(in text: String, _ part: NSRange, first: Bool = false) -> [Int] {
        guard !unread else { return [part.location] }
        var spots: [Int] = []
        regex?.enumerateMatches(in: text, options: [.reportCompletion, .withTransparentBounds, .withoutAnchoringBounds], range: part) { match, flags, stop in
            if let match { spots.append(match.range.location) } else if flags.contains(.internalError) { spots.append(part.location) }
            if first, !spots.isEmpty { stop.pointee = true }
        }
        return spots
    }
}

struct Rules {
    let terminals, editors, codeEditors, receives, erases: Rule
    let risky: [Rule]

    init(_ lists: [String: Any] = [:]) {
        let rule = { (key: String) in Rule(lists[key] as? String) }
        (terminals, editors, codeEditors, receives, erases) = (rule("terminals"), rule("editors"), rule("code_editors"), rule("receives"), rule("erases"))
        risky = (lists["risky"] as? [String] ?? []).map(Rule.init)
    }
}

/// What the brain alone knows of a gesture (safety.mark).
struct Mark {
    let from: Judge.Whose          // of what is typed, or asked of the agent: the user said it, the screen wrote it, or neither
    let to, show, site: String     // strangers' e-mail addresses; an address to be shown, and its site
    let asked, carries: Bool       // they asked for that very thing; something that was read leaves with the address

    init(_ args: [String: Any]) {
        let mark = args["_mark"] as? [String: Any] ?? [:], text = { (key: String) in mark[key] as? String ?? "" }
        from = Judge.Whose(rawValue: text("from")) ?? .model
        (to, show, site) = (text("to"), text("show"), text("site"))
        (asked, carries) = (mark["asked"] as? Bool ?? false, mark["carries"] as? Bool ?? false)
    }
}

/// What the text about to be typed does where it goes: the rules of safety.py. A long one takes time: never on the main thread.
enum Judge {
    /// What a line that ends does there: it runs, it may, or it does not.
    enum Place { case terminal, editor, none }
    /// "paste": copied, and not asked for; "danger", "shown": declared so by the model.
    enum Whose: String { case model = "", user, screen, paste, danger, shown }
    private static let longCommand = 20_000, shownName = 40
    private static var rules: Rules { Settings.shared.rules }

    // MARK: Where it goes

    /// The names an app goes by: the one shown, and its file's, which macOS does not translate. "" for one that could not be read.
    static func names(of app: NSRunningApplication?) -> [String] {
        let names = [app?.localizedName, app?.bundleURL?.deletingPathExtension().lastPathComponent].compactMap { $0 }
        return names.isEmpty ? [""] : names
    }

    /// `page`: a web page is in front; `chat`: a chat; `field`: the control that has the keyboard, when it is known.
    static func place(_ app: [String], page: Bool = false, chat: Bool = false, field: (role: String, name: String)? = nil) -> Place {
        if let field, field.name.count <= shownName, searches(field.role, field.name) { return .none }
        if app.contains(where: rules.terminals.found) { return .terminal }
        return !page && !chat && app.contains(where: rules.editors.found) ? .editor : .none
    }

    /// There a text of several lines is mostly a file that is written.
    static func isCode(_ app: [String]) -> Bool { app.contains(where: rules.codeEditors.found) }

    /// In a field's name, its signs as blanks.
    private static func has(_ field: String, _ pattern: String) -> Bool {
        fold(field).replacingOccurrences(of: "[^a-z0-9]+", with: " ", options: .regularExpression).trimmingCharacters(in: .whitespaces)
            .range(of: pattern, options: .regularExpression) != nil
    }

    /// Somebody receives what is put in this field.
    static func receives(_ field: String) -> Bool { rules.receives.found(in: fold(field)) }

    /// A search field, by its role or by the first word of its name: a channel can be called « recherche », and somebody Suchitra.
    static func searches(_ role: String, _ field: String) -> Bool {
        role == "AXSearchField" || ElementMap.kind(role) == "champ" && has(field, "^(?:(?:champ|zone|barre|campo|barra|cuadro) de )?(?:recherche[rz]?|search(?:es|ing|(?: ?(?:box|bar|field|input|term)))?"
            + "|busca(?:r|dor)?|busqueda|such(?:en?|feld|leiste|box|begriffe?|eingabe|text|wort|maschine|anfrage))(?![a-z])")
    }

    /// Return looks for something there and buys nothing: « Que recherchez-vous ? », the browser's address bar.
    static func looksFor(_ field: String) -> Bool {
        field.count <= 60 && has(field, "recherch|\\bsearch|\\blooking for\\b|\\bbusc|\\bbusqueda|\\bsuch|\\bbarre d adresse|\\baddress bar\\b|\\bbarra de direcc|\\badressleiste")
    }

    /// A message's own box, whoever or whatever the conversation is called.
    static func messageBox(_ field: String) -> Bool {
        has(field, "^message\\b|\\b(?:un|a|your|votre|ton|einen?|una?) (?:message|nachricht|mensaje)\\b")
    }

    /// These keys are a Return, whatever is held with it: in a terminal, the line runs.
    static func endsLine(_ keys: String) -> Bool {
        let combo = SafetyGuard.normalizedCombo(keys)
        return combo.split(separator: "+").last == "return" || ["ctrl+j", "ctrl+m"].contains(combo)
    }

    // MARK: What it is

    private static func blank(_ scalar: Unicode.Scalar) -> Bool { scalar.properties.isWhitespace || (0x1c...0x1f).contains(scalar.value) }
    private static func ends(_ scalar: Unicode.Scalar) -> Bool { scalar == "\n" || scalar == "\r" }

    /// Each thing that makes a command one to have agreed to, from there to its end; none for npm test, git push, ls… One too
    /// long to be looked through is asked about.
    static func risky(_ command: String) -> [String] {
        guard let last = rules.risky.last else { return [] }
        // Blanks as one, lines apart, whichever sign ends them.
        var line = "".unicodeScalars, count = 0, gap: Unicode.Scalar?
        for scalar in command.unicodeScalars {
            if blank(scalar) {
                if count > 0 { gap = ends(scalar) || gap == "\n" ? "\n" : " " }
                continue
            }
            if let blank = gap { line.append(blank); count += 1; gap = nil }
            line.append(scalar)
            count += 1
            if count > longCommand { return [command] }
        }
        let text = String(line) as NSString, all = text as String, length = text.length
        var spots = Set(last.places(in: all, NSRange(location: 0, length: length), first: true))
        for at in stride(from: 0, to: length, by: 1000) {   // by pieces that overlap: some of these take the square of what they read
            let part = NSRange(location: at, length: min(2000, length - at))
            for rule in rules.risky.dropLast() { spots.formUnion(rule.places(in: all, part)) }
        }
        return spots.sorted().map { String(text.substring(from: $0).drop { " ;&(\n".contains($0) }) }
    }
}

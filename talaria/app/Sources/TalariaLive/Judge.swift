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

/// What the text about to be typed, pasted or handed over does where it goes, and what to show of it: the rules of driver.py on
/// Windows and Linux. Nothing is read, shown nor kept here. `free`: Hermes's approvals are off, nothing is asked; `alone`: an
/// errand, with nobody at the computer. A long text takes time: never on the main thread.
enum Judge {
    /// What a line that ends does there: it runs, it may, or it does not.
    enum Place { case terminal, editor, none }
    /// "paste": copied, and not asked for; "danger", "shown": declared so by the model.
    enum Whose: String { case model = "", user, screen, paste, danger, shown }
    /// A part of the line under way: what was typed since the last Return.
    struct Piece: Equatable {
        var text: String, whose: Whose
        init(_ text: String, _ whose: Whose) { (self.text, self.whose) = (text, whose) }
    }

    private static let longCommand = 20_000, shownName = 40, shownCommand = 80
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
    /// A text line by line, whichever sign ends them.
    static func rows(_ text: String) -> [String] { text.unicodeScalars.split(omittingEmptySubsequences: false, whereSeparator: ends).map { String($0) } }

    /// On one line, without the signs nobody sees (one of them turns the writing round) nor, by default, the marks that frame a
    /// name. No more than one sign over `limit`.
    static func shown(_ text: String, limit: Int = .max, marks: Bool = false) -> String {
        var out = "".unicodeScalars, count = 0, gap = false
        for scalar in text.unicodeScalars where count <= limit {
            switch scalar.value {
            case 0x200b, 0x200e, 0x200f, 0x202a...0x202e, 0x2060...0x2069, 0xfeff: continue
            default: break
            }
            if blank(scalar) { gap = count > 0; continue }
            if gap { out.append(" "); count += 1; gap = false }
            out.append(marks ? scalar : ["[": "(", "]": ")", "«": "\"", "»": "\""][scalar] ?? scalar)
            count += 1
        }
        return String(out)
    }

    private static func cut(_ text: String, _ length: Int) -> String {
        var start = text.unicodeScalars.prefix(length)
        while start.last == " " { start.removeLast() }
        return String(start)
    }

    private static func short(_ text: String) -> String {
        let text = shown(text, limit: shownName)
        return text.unicodeScalars.count <= shownName ? text : cut(text, shownName - 1) + "…"
    }

    /// The start of a command; when it is cut, all that makes it dangerous and does not show: it hides behind a long one.
    static func start(_ command: String, _ dangers: [String]) -> String {
        let whole = shown(command, limit: shownCommand)
        guard whole.unicodeScalars.count > shownCommand else { return whole }
        let pieces = dangers.map { cut(shown($0, limit: shownName), shownName) }
        var head = cut(whole, shownCommand)
        if pieces.contains(where: { !head.contains($0) }) { head = cut(whole, shownName) }
        for piece in pieces where !head.contains(piece) { head += "… \(piece)" }
        return head + "…"
    }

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

    /// E-mail addresses and nothing else: what is typed in « À », not in a text.
    private static func onlyAddresses(_ text: String) -> Bool {
        let rest = text.replacingOccurrences(of: mail, with: "", options: .regularExpression)
        return rest != text && rest.allSatisfy { $0.isWhitespace || ",;<>".contains($0) }
    }

    // MARK: With no brain between the voice and the hands

    /// What the Gemini voice asks for, with the mark that safety.py gives elsewhere: what it writes is its own, unless the words heard in
    /// this request plainly hold it.
    static func marked(_ name: String, _ args: [String: Any], said: String) -> [String: Any] {
        var args = args.filter { !$0.key.hasPrefix("_") }   // a mark is never the model's to write
        let heard = " " + Snapper.normalize(said) + " ", folded = fold(said)
        func told(_ text: String) -> Bool { let words = Snapper.normalize(text); return !words.isEmpty && heard.contains(" \(words) ") }
        func asked(_ words: String) -> Bool { folded.range(of: "\\b(?:\(words))\\b", options: .regularExpression) != nil }
        var mark: [String: Any] = [:]
        switch name {
        case "type_text":
            let text = (args["text"] as? String) ?? ""
            if told(text), text.trimmingCharacters(in: .whitespacesAndNewlines).allSatisfy({ !"\n;|&<>`$".contains($0) || said.contains($0) }) { mark["from"] = Whose.user.rawValue }
            let strangers = places(of: mail, in: text).filter { !told($0) }
            if !strangers.isEmpty { mark["to"] = strangers.joined(separator: ", ") }
            if text.range(of: "^\\s*(?:https?://\\S+|(?:[\\w-]+\\.)+[a-zA-Z]{2,}(?:[/?#:]\\S*)?)\\s*$", options: .regularExpression) != nil { mark.merge(unnamed(text, heard)) { $1 } }
        case "open_url": mark = unnamed((args["url"] as? String) ?? "", heard)
        case "press_keys", "click":
            let enter = name == "press_keys" && endsLine((args["keys"] as? String) ?? "")
            if asked(enter ? "entree|enter|return|intro|eingabe\\w*" : "coll(?:e|er|ez)|paste|peg(?:a|ar|alo|ue)|einfugen|fuge?") { mark["asked"] = true }
        default: break
        }
        if !mark.isEmpty { args["_mark"] = mark }
        return args
    }

    private static let mail = "[\\w.+-]+@[\\w-]+(?:\\.[\\w-]+)+"
    private static func places(of pattern: String, in text: String) -> [String] {
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [] }
        return regex.matches(in: text, range: NSRange(text.startIndex..., in: text)).compactMap { Range($0.range, in: text).map { String(text[$0]) } }
    }

    /// "show" and "site", for the address of a site whose name was not said; nothing for a search, whose words go to a search engine.
    private static func unnamed(_ address: String, _ heard: String) -> [String: Any] {
        let address = address.trimmingCharacters(in: .whitespacesAndNewlines), whole = address.contains("://") ? address : "https://" + address
        guard let url = URL(string: whole), ["http", "https"].contains(url.scheme?.lowercased() ?? ""), let host = url.host?.lowercased(), host != "localhost", host != "127.0.0.1" else { return [:] }
        let rest = whole.range(of: host, options: .caseInsensitive).map { String(whole[$0.upperBound...]) } ?? "", place = host + "/" + rest.drop { $0 == "/" }
        if place.range(of: "^(?:(?:www\\.)?google\\.(?:com|fr|es|de|at|ch|be|lu|it|pt|nl|ca|ie|co\\.uk|com\\.(?:mx|ar|co))/(?:(?:search|maps)\\b|$)|maps\\.(?:google|apple)\\.com/|(?:www\\.)?bing\\.com/(?:search|maps)\\b|duckduckgo\\.com/(?:\\?|$)"
                                + "|(?:www\\.)?youtube\\.com/results\\b|(?:[a-z-]+\\.)?wikipedia\\.org/)", options: .regularExpression) != nil { return [:] }
        let parts = host.split(separator: ".").map(String.init), own = parts.count > 2 && parts[parts.count - 1].count == 2 && ["co", "com", "org", "net", "ac", "gov", "gob", "gouv"].contains(parts[parts.count - 2]) ? 3 : 2
        let site = parts.suffix(own).joined(separator: "."), name = SafetyGuard.squeeze(parts.suffix(own).first ?? "")
        // There, anybody has a page or a way to theirs: the name of the site says nothing.
        let anybody = place.range(of: "^(?:(?:script|sites)\\.google\\.com/|docs\\.google\\.com/forms\\b|(?:www\\.)?google\\.[a-z.]+/(?:url|amp)\\b)", options: .regularExpression) != nil
        // « Ouvre Le Monde » names lemonde.fr and its www; mail.example.com says one more thing, that is shown.
        if !anybody, host == site || host == "www." + site, name.count > 3 ? SafetyGuard.squeeze(heard).contains(name) : heard.contains(" \(name) ") { return [:] }
        func short(_ text: String, _ before: String) -> String { text.count <= 40 ? text : before + text.suffix(39) }
        return ["show": short(host, "…") + (rest == "/" ? "" : short(rest, "/…")), "site": anybody ? "" : site]
    }

    // MARK: What is shown of it

    /// Before the line under way runs, or, with `pasted`, before that is put on it (it is then the line's last piece). `ran`: the
    /// lines Talaria ran in this session, which are no trap when the terminal still shows them; `programAsks`: the window asks its own
    /// question, that the user answers.
    static func line(_ pieces: [Piece], in place: Place, pasted: String? = nil, ran: Set<String> = [], alone: Bool = false, free: Bool = false,
                     programAsks: () -> Bool = { false }) -> Verdict {
        let line = pieces.map(\.text).joined(), bare = line.trimmingCharacters(in: .whitespacesAndNewlines)
        let whose = Set(pieces.filter { !$0.text.isEmpty || $0.whose != .model }.map(\.whose))
        guard place != .none, !bare.isEmpty || pasted != nil else { return .allow }
        let read = whose.contains(.screen) && !ran.contains(bare)
        if free {
            return read ? .end(L("Ce que j'allais taper était écrit à l'écran ou sur une page, alors je ne le fais pas de moi-même. Redis-le-moi mot pour mot si tu le veux."))
                : whose.contains(.paste) ? .end(L("Je n'ai rien collé dans le terminal. Dis-moi « colle » si tu le veux.")) : .allow
        }
        let dangers = risky(line)
        if !dangers.isEmpty || read || !whose.isDisjoint(with: [.paste, .danger]) || whose.contains(.shown) && alone {
            guard let pasted else {
                let name = start(line, dangers)
                return .ask(place == .terminal ? L("Je lance « %@ » ?", name) : L("Je tape « %@ » et j'appuie sur Entrée ?", name), control: "")
            }
            let name = start(pasted, risky(pasted)), count = lineCount(pasted), lines = count > 1 ? L(" (%@ lignes)", String(count)) : ""
            if name.isEmpty { return .ask(L("Je colle dans le terminal ce qui a été copié ?"), control: "") }
            return .ask(place == .terminal ? L("Je colle dans le terminal « %@ »%@ ?", name, lines) : L("Je colle « %@ »%@ ?", name, lines), control: "")
        }
        if let pasted, place != .terminal || whose == [.user] || !pasted.unicodeScalars.contains(where: ends) { return .allow }   // judged when the line runs
        if place == .terminal, whose != [.user] { return programAsks() ? .allow : .confirm(L("Dans le terminal : %@", start(line, []))) }
        return whose.contains(.shown) ? .confirm(short(line)) : .allow
    }

    private static func lineCount(_ text: String) -> Int {
        var count = 1, last: Unicode.Scalar = " "
        for scalar in text.trimmingCharacters(in: .whitespacesAndNewlines).unicodeScalars {
            if ends(scalar), !(scalar == "\n" && last == "\r") { count += 1 }
            last = scalar
        }
        return count
    }

    /// A paste, by its keys, its menu or a click: what is shown first, and the line under way once it is in. `asked`: they asked for
    /// a paste; `opened`: Talaria opened that terminal itself, so the paste they spoke of may have been for elsewhere.
    static func paste(_ text: String, on pieces: [Piece], in place: Place, code: Bool, asked: Bool, opened: Bool, ran: Set<String> = [],
                      alone: Bool = false, free: Bool = false) -> (verdict: Verdict, after: [Piece]) {
        guard place != .none else { return (.allow, pieces) }
        if place == .terminal {
            let now = pieces + [Piece(text, !asked ? .paste : opened ? .model : .user)]
            return (line(now, in: place, pasted: text, ran: ran, alone: alone, free: free), now)
        }
        // Elsewhere a line break may run it: one line, or any number where nothing says it is a file that is written.
        let now = pieces + [Piece(text, .model)], broken = text.unicodeScalars.split(omittingEmptySubsequences: false, whereSeparator: ends)
        guard broken.count > 1 else { return (.allow, now) }
        let judged = !code || broken.dropFirst().allSatisfy { $0.allSatisfy(blank) }
        return (judged ? line(now, in: place, pasted: text, ran: ran, alone: alone, free: free) : .allow, left(now, String(broken[broken.count - 1])))
    }

    /// The line under way once these have run, or were dropped: what was typed after their end begins the next one.
    static func left(_ pieces: [Piece], _ rest: String) -> [Piece] {
        rest.isEmpty ? [] : [Piece(rest, pieces.last { !$0.text.isEmpty }?.whose ?? .model)]
    }

    /// The address of a site they did not name, unless it is the one in front (`page`: the real address there, when it can be read).
    static func site(_ mark: Mark, inFront page: String?, alone: Bool = false, free: Bool = false) -> Verdict {
        guard !mark.show.isEmpty, !free else { return .allow }
        if !mark.site.isEmpty, let host = URL(string: page ?? "")?.host?.lowercased(), host == mark.site || host.hasSuffix("." + mark.site) { return .allow }
        // It leaves with something that was read, and nobody is there to see it.
        return mark.carries && alone ? .ask(L("J'ouvre « %@ » ?", shown(mark.show)), control: "") : .confirm(L("J'ouvre %@", shown(mark.show)))
    }

    /// Strangers' addresses (`mark.to`), before they go in the field of those who receive; or in one with no name to tell (`fields`: the
    /// names of the window's own).
    static func person(_ strangers: String, typing text: String, into field: String?, fields: [String] = [], free: Bool = false) -> Verdict {
        let field = field == ElementMap.unnamed ? "" : field ?? ""
        guard !strangers.isEmpty, !free, !messageBox(field), receives(field) || field.isEmpty && onlyAddresses(text) && fields.contains(where: receives) else { return .allow }
        return .confirm(L("J'ajoute %@", shown(strangers)))
    }

    /// What is handed to the Hermes agent, whole.
    static func order(_ task: String, _ mark: Mark, free: Bool = false) -> Verdict {
        let order = shown(task, marks: true)
        if free {
            return mark.from == .screen && !mark.asked
                ? .end(L("Cette demande pour ton agent était écrite à l'écran ou sur une page, alors je ne la lui passe pas de moi-même. Dis-la-moi si tu la veux.")) : .allow
        }
        return mark.asked ? .confirm(L("Je confie à ton agent : %@", order)) : .ask(L("Je confie ça à ton agent ?"), control: order)
    }
}

/// The line under way in each terminal and editor, by the app's names: what was typed or pasted there since its last Return, and
/// whose words they are.
struct Lines {
    private var under: [[String]: [Judge.Piece]] = [:]
    private var agreed: (app: [String], line: String)?   // shown as it is: its Return shows nothing more
    private(set) var ran = Set<String>()                 // what Talaria ran in this session

    subscript(app: [String]) -> [Judge.Piece] { under[app] ?? [] }

    static func text(_ pieces: [Judge.Piece]) -> String { pieces.map(\.text).joined() }
    static func blank(_ pieces: [Judge.Piece]) -> Bool { text(pieces).allSatisfy(\.isWhitespace) }

    /// A new request: by now, an editor's cursor may be anywhere.
    mutating func begin() { under = under.filter { Judge.place($0.key) == .terminal } }

    func isAgreed(_ app: [String], _ pieces: [Judge.Piece]) -> Bool { agreed.map { $0.app == app && $0.line == Self.text(pieces) } ?? false }

    mutating func put(_ app: [String], _ pieces: [Judge.Piece], agreed line: String? = nil) {
        under[app] = pieces
        if let line { agreed = (app, line) }
    }

    /// The line ran, or was dropped: `rest`, typed after its end, begins the next one.
    mutating func end(_ app: [String], _ rest: String = "", ran: Bool) {
        let line = Self.text(self[app]).trimmingCharacters(in: .whitespacesAndNewlines)
        if ran, !line.isEmpty { self.ran.insert(line) }
        under[app] = Judge.left(self[app], rest)
        agreed = nil
    }

    /// A key that neither ends the line nor pastes: what is shown of the line stays what was pressed.
    mutating func press(_ keys: String, in app: [String], _ place: Judge.Place) {
        let combo = SafetyGuard.normalizedCombo(keys), held = Set(combo.split(separator: "+").dropLast().map(String.init)), key = combo.split(separator: "+").last.map(String.init) ?? ""
        var pieces = self[app]
        if keys.count == 1 || held.isEmpty && (key.count == 1 || key == "space") {
            pieces.append(.init(keys.count == 1 ? keys : key == "space" ? " " : key, .model))
        } else if combo == "delete", Actuator.keyName(String(keys.split(separator: "+").last ?? "")) != "forwarddelete", let last = pieces.last, !last.text.hasSuffix(")\n") {
            while pieces.last?.text.isEmpty == true { pieces.removeLast() }
            if !pieces.isEmpty { pieces[pieces.count - 1].text.removeLast() }
        } else if place == .editor {   // the cursor, or what is in front, is elsewhere
            if !held.isDisjoint(with: ["ctrl", "alt", "cmd"]) || key.range(of: "^(?:escape|up|down|page\\w*|f\\d+)$", options: .regularExpression) != nil { return end(app, ran: false) }
        } else if combo == "ctrl+c" || combo == "ctrl+u" && !pieces.contains(where: { $0.text.hasPrefix("\n(") }) {
            return end(app, ran: false)
        } else if !(held.contains("cmd") && key.count == 1), !held.contains("shift") || key.count == 1 {   // ⌘C is for the terminal itself
            pieces.append(.init("\n(\(keys))\n", .model))   // on a line of its own: what follows may be a command
        }
        under[app] = pieces
    }
}

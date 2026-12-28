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
    let consent: [String: Rule]   // what gives an access or sends money (Consent)
    // What tells a site that was named from one that was not.
    let goes: String, little, owners, sharedHosts: Set<String>, knownAs: [String: String]

    init(_ lists: [String: Any] = [:]) {
        let rule = { (key: String) in Rule(lists[key] as? String) }
        (terminals, editors, codeEditors, receives, erases) = (rule("terminals"), rule("editors"), rule("code_editors"), rule("receives"), rule("erases"))
        risky = (lists["risky"] as? [String] ?? []).map(Rule.init)
        consent = (lists["consent"] as? [String: String] ?? [:]).mapValues { Rule($0) }
        let words = { (key: String) in Set(lists[key] as? [String] ?? []) }
        (goes, little, owners, sharedHosts) = (lists["goes"] as? String ?? "", words("little"), words("owners"), words("shared_hosts"))
        knownAs = lists["known_as"] as? [String: String] ?? [:]
    }
}

/// What the brain alone knows of a gesture (safety.mark).
struct Mark {
    let from: Judge.Whose          // of what is typed, or asked of the agent: the user said it, the screen wrote it, or neither
    let to, show, site, address: String     // strangers' e-mail addresses; an address to be shown, and its site; the whole of it, when a yes is asked for
    let asked, carries, agent: Bool   // they asked for that very thing; something that was read leaves with the address; they spoke of their agent

    init(_ args: [String: Any]) {
        let mark = args["_mark"] as? [String: Any] ?? [:], text = { (key: String) in mark[key] as? String ?? "" }
        from = Judge.Whose(rawValue: text("from")) ?? .model
        (to, show, site, address) = (text("to"), text("show"), text("site"), text("address"))
        (asked, carries, agent) = (mark["asked"] as? Bool ?? false, mark["carries"] as? Bool ?? false, mark["agent"] as? Bool ?? false)
    }
}

/// What the text about to be typed, pasted or handed over does where it goes, and what to show of it: the rules of driver.py on
/// Windows and Linux. Nothing is read, shown nor kept here. `free`: Hermes's approvals are off, a command or an address asks nothing; `alone`: an
/// errand, with nobody at the computer. A long text takes time: never on the main thread.
enum Judge {
    /// What a line that ends does there: it runs, it may, it is an order for the user's own agent, or nothing.
    enum Place { case terminal, editor, agent, none }
    /// "paste": copied, and not asked for; "danger", "shown": declared so by the model; "unread": the line may not be what is known of it.
    enum Whose: String { case model = "", user, screen, paste, danger, shown, unread }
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
        if rules.terminals.known, app.contains(where: { matches($0, "^hermes(?:[ -]agent)?$") }) { return .agent }
        return !page && !chat && app.contains(where: rules.editors.found) ? .editor : .none
    }

    /// There a text of several lines is mostly a file that is written.
    static func isCode(_ app: [String]) -> Bool { app.contains(where: rules.codeEditors.found) }

    /// What opens an address from anywhere.
    static func launches(_ app: [String]) -> Bool { app.contains { matches($0, "^(?:spotlight|raycast|alfred(?: \\d+)?|launchbar)$") } }

    /// Where a script is written, and run by a button or a shortcut.
    static func scripts(_ app: [String]) -> Bool { app.contains { matches($0, "^(?:script editor|editeur de script|editor de scripts|skripteditor)$") } }

    static func matches(_ text: String, _ pattern: String) -> Bool { fold(text).range(of: pattern, options: .regularExpression) != nil }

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
        field.count <= 60 && has(field, "cherch|\\btrouve[rz]\\b|\\bfind\\b(?! us\\b)|\\bfinden\\b|\\bencontrar\\b|\\bsearch|\\blooking for\\b|\\bbusc|\\bbusqueda|\\bsuch|\\bbarre d adresse|\\baddress bar\\b|\\bbarra de direcc|\\badressleiste")
    }

    /// A message's own box, whoever or whatever the conversation is called.
    static func messageBox(_ field: String) -> Bool {
        has(field, "^message\\b|\\b(?:un|a|your|votre|ton|einen?|una?) (?:message|nachricht|mensaje)\\b")
    }

    /// These keys are a Return, whatever is held with it: in a terminal, the line runs.
    static func endsLine(_ keys: String) -> Bool {
        let combo = SafetyGuard.normalizedCombo(keys).split(separator: "+"), key = combo.last ?? ""
        return key == "return" || combo.dropLast().contains("ctrl") && ["j", "m"].contains(key)
    }

    /// In a terminal these keys may run the line as Return does (⌃O, ⌥A), or hand it to another program (⌃X).
    static func mayRun(_ keys: String) -> Bool {
        let combo = SafetyGuard.normalizedCombo(keys).split(separator: "+"), held = combo.dropLast(), key = combo.last ?? ""
        return !held.contains("cmd") && key.count == 1 && (held.contains("ctrl") && "jmox".contains(key) || held.contains("alt") && key.allSatisfy(\.isLetter) && !"bdf".contains(key))
    }

    /// The name of a button or a menu's item: it pastes; it pastes what is selected, not what was copied; it runs what is written; it
    /// opens or changes a tab.
    static func pastes(_ name: String) -> Bool { matches(name, "^(?:coller|paste|pegar|einfugen|einsetzen)\\b|\\beinsetzen$") }
    static func pastesSelection(_ name: String) -> Bool { matches(name, "\\b(?:selection|seleccion|auswahl)\\b") }
    static func runs(_ name: String) -> Bool { matches(name, "^(?:executer|run|ejecutar|ausfuhren|ok)$") }
    static func runsScript(_ name: String) -> Bool {
        matches(name, "^(?:executer|run|ejecutar|ausfuhren)(?: (?:le )?script)?$|^(?:skript|programm) starten$|^(?:lancer l'application|run application|ejecutar aplicacion)$")
    }
    static func changesTab(_ name: String) -> Bool { matches(name, "\\b(?:onglets?|tabs?|fenetres?|windows?|pestanas?|ventanas?|fenster)\\b") }

    // MARK: What it is

    private static func blank(_ scalar: Unicode.Scalar) -> Bool { scalar.properties.isWhitespace || (0x1c...0x1f).contains(scalar.value) }
    private static func ends(_ scalar: Unicode.Scalar) -> Bool { scalar == "\n" || scalar == "\r" }
    /// A text line by line, whichever sign ends them.
    static func rows(_ text: String) -> [String] { text.unicodeScalars.split(omittingEmptySubsequences: false, whereSeparator: ends).map { String($0) } }

    /// On one line, without the signs nobody sees (one of them turns the writing round) nor, by default, the marks that frame a
    /// name. No more than one sign over `limit`.
    static func shown(_ text: String, limit: Int = .max, marks: Bool = false) -> String {
        var out = "".unicodeScalars, count = 0, gap = false
        let all = Array(text.unicodeScalars)
        for (at, scalar) in all.enumerated() where count <= limit {
            if hidden(scalar), gap || !draws(scalar, after: out.last, before: all.indices.contains(at + 1) ? all[at + 1] : nil) { continue }
            if blank(scalar) { gap = count > 0; continue }
            if gap { out.append(" "); count += 1; gap = false }
            out.append(marks ? scalar : ["[": "(", "]": ")", "«": "\"", "»": "\""][scalar] ?? scalar)
            count += 1
        }
        return String(out)
    }

    private static func hidden(_ scalar: Unicode.Scalar) -> Bool {
        scalar.properties.isDefaultIgnorableCodePoint || scalar.properties.generalCategory == .privateUse || (0xfff9...0xfffb).contains(scalar.value)
    }

    /// A text as a yes is asked for it: nothing folded nor cut, a sign that nobody sees told by its code.
    static func exact(_ text: String) -> String {
        let all = Array(text.replacingOccurrences(of: "\r\n", with: "\n").unicodeScalars)
        return all.indices.map { at in
            let scalar = all[at], moves = [.control, .lineSeparator, .paragraphSeparator].contains(scalar.properties.generalCategory) && !["\n", "\t"].contains(scalar)
            guard moves || hidden(scalar) && !draws(scalar, after: at > 0 ? all[at - 1] : nil, before: at + 1 < all.count ? all[at + 1] : nil) else { return String(scalar) }
            return String(format: "⟨U+%04X⟩", scalar.value)
        }.joined()
    }

    /// What a question says of a text, and what its card shows beside it, whole and exact, when the question cannot hold it.
    static func whole(_ text: String, _ most: Int = shownCommand, _ start: () -> String) -> (said: String, control: String) {
        let whole = exact(text)
        return whole.unicodeScalars.count <= most && !whole.unicodeScalars.contains("\n") ? (whole, "") : (start(), whole)
    }

    /// Nobody could say yes to all of it.
    private static func tooLong(_ text: String) -> Verdict? {
        text.unicodeScalars.count > longCommand ? .end(L("C'est trop long pour te le montrer en entier, alors je ne l'ai pas fait.")) : nil
    }

    /// A line without the breaks that end it.
    private static func unended(_ line: String) -> String {
        var out = line.unicodeScalars
        while let last = out.last, ends(last) { out.removeLast() }
        return String(out)
    }

    /// A sign that is part of the emoji it is in: it joins two into one, or gives one its colours. Without it, that is another drawing.
    private static func draws(_ sign: Unicode.Scalar, after last: Unicode.Scalar?, before next: Unicode.Scalar?) -> Bool {
        guard let last else { return false }
        let emoji = { (scalar: Unicode.Scalar) in scalar.properties.isEmoji && !scalar.isASCII }
        switch sign.value {
        case 0xfe0f: return emoji(last) || last.properties.isEmoji && next?.value == 0x20e3
        case 0x200d: return (emoji(last) || last.value == 0xfe0f) && next.map(emoji) ?? false
        default: return false
        }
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
    /// this request hold it as it is. `field`: what was typed before it in the same field.
    static func marked(_ name: String, _ args: [String: Any], said: String, field: inout String) -> [String: Any] {
        var args = args.filter { !$0.key.hasPrefix("_") }   // a mark is never the model's to write
        let heard = " " + Snapper.normalize(said) + " ", folded = fold(said)
        // To the letter: what the voice made of it is Talaria's.
        func dictated(_ text: String) -> Bool { !text.isEmpty && said.range(of: "(?<!\\w)\(NSRegularExpression.escapedPattern(for: text))(?!\\w)", options: .regularExpression) != nil }
        func told(_ text: String) -> Bool { let words = Snapper.normalize(text); return !words.isEmpty && heard.contains(" \(words) ") }
        func asked(_ words: String) -> Bool { folded.range(of: "\\b(?:\(words))\\b", options: .regularExpression) != nil }
        var mark: [String: Any] = [:], typed = "", ends = false
        if ["click", "open_app"].contains(name) || name == "type_text" && ["element", "label", "x"].contains(where: { args[$0] != nil }) { field = "" }
        switch name {
        case "type_text":
            let text = (args["text"] as? String) ?? "", whole = (field + text).trimmingCharacters(in: .whitespacesAndNewlines)
            (typed, ends) = (text, args["submit"] as? Bool == true)
            if dictated(text.trimmingCharacters(in: .whitespacesAndNewlines)) { mark["from"] = Whose.user.rawValue }
            let strangers = mails(in: mails(in: text).isEmpty ? field + text : text).filter { !told($0) }
            if !strangers.isEmpty { mark["to"] = strangers.joined(separator: ", ") }
            if whole.range(of: "^(?:https?:[/\\\\]+\\S+|(?:[\\w-]+\\.)+[a-zA-Z]{2,}(?:[/?#:\\\\]\\S*)?)$", options: [.regularExpression, .caseInsensitive]) != nil { mark.merge(unnamed(whole, heard)) { $1 } }
        case "open_url": mark = unnamed((args["url"] as? String) ?? "", heard)
        case "press_keys", "click":
            let combo = SafetyGuard.normalizedCombo((args["keys"] as? String) ?? ""), enter = name == "press_keys" && endsLine(combo)
            if name == "press_keys" { (typed, ends) = (combo == "space" ? " " : combo.count == 1 ? combo : "", enter) }
            if typed.isEmpty { field = "" }
            if asked(enter ? "entree|enter|return|intro|eingabe\\w*" : "coll(?:e|er|ez)|paste|peg(?:a|ar|alo|ue)|einfugen|fuge?") { mark["asked"] = true }
        default: break
        }
        if ends || typed.contains(where: \.isNewline) { field = "" }
        if !typed.isEmpty, !ends { field += rows(typed).last ?? "" }
        if !mark.isEmpty { args["_mark"] = mark }
        return args
    }

    private static let mail = "[\\w.+-]+@[\\w-]+(?:\\.[\\w-]+)+"
    /// The e-mail addresses in it.
    static func mails(in text: String) -> [String] { places(of: mail, in: text) }

    private static func places(of pattern: String, in text: String, group: Int = 0) -> [String] {
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [] }
        return regex.matches(in: text, range: NSRange(text.startIndex..., in: text)).compactMap { Range($0.range(at: group), in: text).map { String(text[$0]) } }
    }

    /// As a browser reads it, whatever opens it: "a.example\@b.example" is a page of a.example.
    static func address(_ raw: String) -> String {
        let text = String(String.UnicodeScalarView(raw.unicodeScalars.filter { $0.value > 0x1f })).trimmingCharacters(in: .whitespaces)
        let start = text.range(of: "^(?:https?:)?[/\\\\]*", options: [.regularExpression, .caseInsensitive]), scheme = start.map { text[$0].lowercased() } ?? ""
        let rest = text[(start?.upperBound ?? text.startIndex)...], end = rest.firstIndex { "?#".contains($0) } ?? rest.endIndex
        return (scheme.hasPrefix("http:") ? "http" : "https") + "://" + rest[..<end].replacingOccurrences(of: "\\", with: "/") + rest[end...]
    }

    /// "show" and "site", for the address of a site whose name was not said; nothing for a search, whose words go to a search engine.
    private static func unnamed(_ raw: String, _ heard: String) -> [String: Any] {
        let whole = address(raw).replacingOccurrences(of: " ", with: ""), after = whole[(whole.range(of: "://")?.upperBound ?? whole.startIndex)...]
        let end = after.firstIndex { "/?#".contains($0) } ?? after.endIndex, rest = String(after[end...])
        let host = (String(after[..<end]).removingPercentEncoding ?? "").components(separatedBy: "@").last!.components(separatedBy: ":")[0].lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "."))
        guard !host.isEmpty, host != "localhost", host != "127.0.0.1" else { return [:] }
        // A mail to somebody they did not name, on whatever site.
        let to = places(of: "(?i)[?&#](?:to|cc|bcc|recipients?)=([^&#]*)", in: rest, group: 1).joined(separator: " ")
        let strangers = mails(in: to.removingPercentEncoding ?? to).filter { !heard.contains(" \(Snapper.normalize($0)) ") }
        if !strangers.isEmpty { return ["show": "\(host)/…\(strangers.joined(separator: ", ").prefix(160))"] }
        let place = host + "/" + rest.drop { $0 == "/" }
        if place.range(of: "^(?:(?:www\\.)?google\\.(?:com|fr|es|de|at|ch|be|lu|it|pt|nl|ca|ie|co\\.uk|com\\.(?:mx|ar|co))/(?:(?:search|maps)\\b|$)|maps\\.(?:google|apple)\\.com/|(?:www\\.)?bing\\.com/(?:search|images/search|maps)\\b"
                                + "|duckduckgo\\.com/(?:\\?|$)|(?:www\\.)?(?:qwant\\.com/\\?|ecosia\\.org/search\\b|startpage\\.com/(?:do|sp)/)|search\\.brave\\.com/|(?:www\\.)?youtube\\.com/results\\b|(?:[a-z-]+\\.)?wikipedia\\.org/)",
                       options: [.regularExpression, .caseInsensitive]) != nil { return [:] }
        let parts = host.components(separatedBy: "."), two = parts.suffix(2).joined(separator: ".")
        let longer = rules.sharedHosts.contains(two) || parts.count > 2 && parts[parts.count - 1].count == 2 && ["co", "com", "org", "net", "ac", "gov", "gob", "gouv"].contains(parts[parts.count - 2])
        let site = parts.suffix(longer ? 3 : 2).joined(separator: ".")
        // There, anybody has a page or a way to theirs: the name of the site says nothing.
        let anybody = place.range(of: "^(?:(?:script|sites)\\.google\\.com/|docs\\.google\\.com/forms\\b|(?:www\\.)?google\\.[a-z.]+/(?:url|amp)\\b)", options: [.regularExpression, .caseInsensitive]) != nil
        if !anybody, named(host, site, heard) { return [:] }
        func short(_ text: String, _ before: String) -> String { text.count <= 40 ? text : before + text.suffix(39) }
        return ["show": short(host, "…") + (rest == "/" ? "" : short(rest, "/…")), "site": anybody ? "" : site]
    }

    /// They said to go there, by its name: « ouvre Le Monde » for lemonde.fr, « mon Gmail ». A word that any request holds names nothing:
    /// nothing tells here whether a page gave this address, and it may have chosen its name for that.
    private static func named(_ host: String, _ site: String, _ heard: String) -> Bool {
        if heard.contains(" \(Snapper.normalize(site)) ") { return true }
        guard !rules.goes.isEmpty else { return false }
        let name = site.components(separatedBy: ".")[0]
        var names = name.count > 2 && !rules.little.contains(name) ? [name] : []
        if rules.owners.contains(name), site.components(separatedBy: ".").count == 2 { names += host.components(separatedBy: ".").dropLast(2) }
        names += rules.knownAs.filter { $0.value == host }.keys
        return names.contains { each in
            let letters = SafetyGuard.squeeze(each)
            guard each != "www", !letters.isEmpty else { return false }
            return places(of: rules.goes + "(" + letters.map(String.init).joined(separator: " ?") + ")\\b", in: heard, group: 1)
                .contains { !Set($0.components(separatedBy: " ")).isSubset(of: rules.little) }
        }
    }

    // MARK: What is shown of it

    private static func whose(_ pieces: [Piece]) -> Set<Whose> { Set(pieces.filter { !$0.text.isEmpty || $0.whose != .model }.map(\.whose)) }

    /// Before the line under way runs, or, with `pasted`, before that is put on it (it is then the line's last piece). `programAsks`:
    /// the window asks its own question, that the user answers.
    static func line(_ pieces: [Piece], in place: Place, pasted: String? = nil, alone: Bool = false, free: Bool = false,
                     programAsks: () -> Bool = { false }) -> Verdict {
        let line = pieces.map(\.text).joined(), bare = line.trimmingCharacters(in: .whitespacesAndNewlines)
        let whose = whose(pieces), runs = pasted?.unicodeScalars.contains(where: ends) ?? true
        guard place != .none, !bare.isEmpty || pasted != nil else { return .allow }
        let read = whose.contains(.screen), lost = runs && whose.contains(.unread)
        if free {
            return read ? .end(L("Ce que j'allais taper était écrit à l'écran ou sur une page, alors je ne le fais pas de moi-même. Redis-le-moi mot pour mot si tu le veux."))
                : whose.contains(.paste) ? .end(L("Je n'ai rien collé dans le terminal. Dis-moi « colle » si tu le veux.")) : .allow
        }
        let dangers = risky(line)
        if !dangers.isEmpty || read || lost || !whose.isDisjoint(with: [.paste, .danger]) || alone && (whose.contains(.shown) || place == .terminal && runs && whose != [.user]) {
            let shown = pasted ?? unended(line)
            if let tooLong = tooLong(shown) { return tooLong }
            // What was copied goes beside the question, on the screen only: the voice reads the question before any answer.
            if pasted != nil { return .ask(place == .terminal ? L("Je colle dans le terminal ce qui a été copié ?") : L("Je colle ce qui a été copié ?"), control: exact(shown), kind: "") }
            if lost || whose.contains(.paste) { return .ask(L("Je lance ce qui est écrit à l'écran ?"), control: exact(shown), kind: "") }
            let (name, control) = whole(shown) { start(line, dangers) }
            return .ask(place == .terminal ? L("Je lance « %@ » ?", name) : L("Je tape « %@ » et j'appuie sur Entrée ?", name), control: control, kind: "")
        }
        if pasted != nil, place != .terminal || whose == [.user] || !runs { return .allow }   // judged when the line runs
        if place == .terminal, whose != [.user] {
            // What answers a program is a word or a number: anything longer is a command.
            return matches(bare, "^(?:y|n|o|j|s|yes|no|oui|non|si|ja|nein|\\d{1,3})$") && programAsks() ? .allow : .confirm(L("Dans le terminal : %@", whole(unended(line)) { start(line, []) }.said))
        }
        return whose.contains(.shown) ? .confirm(short(line)) : .allow
    }

    /// A paste, by its keys, its menu or a click: what is shown first, and the line under way once it is in. `asked`: they asked for
    /// a paste; `opened`: Talaria opened that terminal itself, so the paste they spoke of may have been for elsewhere.
    static func paste(_ text: String, on pieces: [Piece], in place: Place, code: Bool, asked: Bool, opened: Bool,
                      alone: Bool = false, free: Bool = false) -> (verdict: Verdict, after: [Piece]) {
        guard place != .none else { return (.allow, pieces) }
        if place == .agent { return (.allow, pieces + [Piece(text, .model)]) }
        if place == .terminal {
            let now = pieces + [Piece(text, !asked ? .paste : opened ? .model : .user)]
            return (line(now, in: place, pasted: text, alone: alone, free: free), now)
        }
        // Elsewhere a line break may run it: one line, or any number where nothing says it is a file that is written.
        let now = pieces + [Piece(text, .model)], broken = text.unicodeScalars.split(omittingEmptySubsequences: false, whereSeparator: ends)
        guard broken.count > 1 else { return (.allow, now) }
        let judged = !code || broken.dropFirst().allSatisfy { $0.allSatisfy(blank) }
        return (judged ? line(now, in: place, pasted: text, alone: alone, free: free) : .allow, left(now, String(broken[broken.count - 1])))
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
        return mark.carries && alone ? .ask(L("J'ouvre « %@ » ?", shown(mark.show)), control: exact(mark.address), kind: "") : .confirm(L("J'ouvre %@", shown(mark.show)))
    }

    /// Strangers' addresses (`mark.to`), before they go in the field of those who receive; or in one with no name to tell (`fields`: the
    /// names of the window's own).
    static func person(_ strangers: String, typing text: String, into field: String?, fields: [String] = [], free: Bool = false) -> Verdict {
        let field = field == ElementMap.unnamed ? "" : field ?? ""
        guard !strangers.isEmpty, !free, !messageBox(field), receives(field) || field.isEmpty && onlyAddresses(text) && fields.contains(where: receives) else { return .allow }
        return .confirm(L("J'ajoute %@", shown(strangers)))
    }

    /// Before a script is run: `text`, what it says, when it can be read.
    static func script(_ text: String?, alone: Bool = false, free: Bool = false) -> Verdict {
        guard !free else { return .allow }
        guard let text, !text.allSatisfy(\.isWhitespace) else { return .ask(L("Je lance ce qui est écrit à l'écran ?"), control: "", kind: "") }
        let dangers = risky(text)
        guard !dangers.isEmpty || alone else { return .allow }
        let (name, control) = whole(unended(text)) { start(text, dangers) }
        return tooLong(text) ?? .ask(L("Je lance « %@ » ?", name), control: control, kind: "")
    }

    /// An order written in the agent's own window.
    static func order(_ pieces: [Piece]) -> Verdict {
        let text = pieces.map(\.text).joined()
        return text.allSatisfy(\.isWhitespace) ? .allow : order(text)
    }

    /// What is handed to the Hermes agent, whole and exact: their yes first, asked for or not, whatever Hermes's approvals are.
    static func order(_ task: String) -> Verdict { .ask(L("Je confie ça à ton agent ?"), control: exact(task), kind: "") }
}

/// The line under way in each terminal and editor, by the app's names: what was typed or pasted there since its last Return, and
/// whose words they are.
struct Lines {
    private var under: [[String]: [Judge.Piece]] = [:]
    private var away: [[String]: [Judge.Piece]] = [:]    // what waits in the other tabs of a terminal
    private var cut: [[String]: [Judge.Piece]] = [:]     // the line ⌃U took out: ⌃Y puts it back
    private var agreed: (app: [String], line: String)?   // shown as it is: its Return shows nothing more

    subscript(app: [String]) -> [Judge.Piece] { under[app] ?? [] }

    static func text(_ pieces: [Judge.Piece]) -> String { pieces.map(\.text).joined() }
    static func blank(_ pieces: [Judge.Piece]) -> Bool { text(pieces).allSatisfy(\.isWhitespace) }

    /// A new request: by now, an editor's cursor may be anywhere.
    mutating func begin() { under = under.filter { [.terminal, .agent].contains(Judge.place($0.key)) } }

    /// The terminals, and the agent, where something typed waits for its Return, in this tab or another.
    var waiting: Set<[String]> {
        Set(under.filter { !Self.blank($0.value) }.keys).union(away.filter { !$0.value.isEmpty }.keys).filter { [.terminal, .agent].contains(Judge.place($0)) }
    }

    func isAgreed(_ app: [String], _ pieces: [Judge.Piece]) -> Bool { agreed.map { $0.app == app && $0.line == Self.text(pieces) } ?? false }

    mutating func put(_ app: [String], _ pieces: [Judge.Piece], agreed line: String? = nil) {
        under[app] = pieces
        if let line { agreed = (app, line) }
    }

    /// The line ran, or was dropped: `rest`, typed after its end, begins the next one.
    mutating func end(_ app: [String], _ rest: String = "") {
        under[app] = Judge.left(self[app], rest)
        agreed = nil
    }

    /// The line is not what is known of it any more: a yes is needed to run it. `sign`: what was done to it, on a line of its own, for
    /// what follows may be a command.
    mutating func lose(_ sign: String = "", in app: [String]) {
        under[app, default: []] += (sign.isEmpty ? [] : [.init("\n(\(sign))\n", .model)]) + [.init("", .unread)]
        agreed = nil
    }

    /// Another tab or window of the terminal has the keyboard: what waits in this one waits still, and may be what is in front next.
    mutating func elsewhere(_ app: [String], new: Bool = false, closed: Bool = false) {
        var here = self[app], left = away[app] ?? []
        if here.starts(with: left) { here.removeFirst(left.count) }
        if !closed, !Self.blank(here) { left += here.filter { $0.whose != .unread } }
        (away[app], under[app], agreed) = (left, left.isEmpty || new ? [] : left + [.init("", .unread)], nil)
    }

    /// In a terminal, a letter typed after Escape is that letter with ⌥.
    func afterEscape(_ app: [String]) -> Bool { self[app].last { !$0.text.isEmpty }?.text.hasSuffix("(⎋)\n") ?? false }

    private static func otherTab(_ combo: String) -> Bool {
        has(combo, "^(?:alt|cmd|alt\\+ctrl)\\+\\d$|^ctrl\\+(?:shift\\+)?(?:tab|pageup|pagedown)$|^cmd\\+(?:shift\\+)?[\\]\\[`{}d]$|^(?:(?:alt\\+)?cmd|cmd\\+shift)\\+(?:left|right)$|^alt\\+cmd\\+(?:up|down)$")
    }
    private static func has(_ text: String, _ pattern: String) -> Bool { text.range(of: pattern, options: .regularExpression) != nil }

    /// A key that neither ends the line nor pastes: what is shown of the line stays what was pressed.
    mutating func press(_ keys: String, in app: [String], _ place: Judge.Place) {
        var combo = SafetyGuard.normalizedCombo(keys), pieces = self[app]
        if keys.count == 1 || combo.count == 1 || combo == "space" {
            let typed = keys.count == 1 ? keys : combo == "space" ? " " : combo
            if place == .terminal, afterEscape(app), ![":", "/", " "].contains(typed) { lose(in: app) }
            under[app, default: []].append(.init(typed, .model))
            return
        }
        if Self.has(combo, "^ctrl\\+shift\\+[abefhkr]$") { combo = combo.replacingOccurrences(of: "shift+", with: "") }   // the same as without ⇧
        let unread = pieces.contains { $0.whose == .unread }, held = combo.split(separator: "+").dropLast()
        if combo == "delete", Actuator.keyName(String(keys.split(separator: "+").last ?? "")) != "forwarddelete", !unread, let last = pieces.last, !last.text.hasSuffix(")\n") {
            while pieces.last?.text.isEmpty == true { pieces.removeLast() }
            if !pieces.isEmpty { pieces[pieces.count - 1].text.removeLast() }
            under[app] = pieces
            return
        }
        if place == .agent {   // a text like another
            if combo == "shift+return" { under[app] = pieces + [.init("\n", .model)] }
            return
        }
        if place == .editor {   // the cursor, or what is in front, is elsewhere
            if held.contains(where: ["ctrl", "alt", "cmd"].contains) || Self.has(combo, "^(?:escape|up|down|page\\w*|f\\d+)$") { end(app) }
            return
        }
        let new = ["cmd+t", "cmd+n", "ctrl+shift+t", "ctrl+shift+n"].contains(combo), closed = ["cmd+w", "ctrl+shift+w"].contains(combo)
        if new || closed || Self.otherTab(combo) { return elsewhere(app, new: new, closed: closed) }
        if held.contains("shift") && !Self.has(combo, "^shift\\+.$") || Self.has(combo, "^cmd\\+(?:.|plus)$") || combo == "ctrl+l" { return }   // ⌘C is for the terminal itself
        let text = Self.text(pieces), sign = Activity.keys(combo), still = Self.has(combo, "^(?:(?:ctrl|alt)\\+)?(?:left|right|home|end|delete)$|^ctrl\\+[abdefhkw]$|^alt\\+[bdf]$")
        if combo == "ctrl+c" {
            end(app)
        } else if combo == "ctrl+u", !unread, !text.contains("\n(") {
            if !Self.blank(pieces) { cut[app] = pieces }
            end(app)
        } else if combo == "ctrl+y", !unread, let back = cut[app] {
            under[app] = pieces + back
        } else if unread {
            return
        } else if !text.replacingOccurrences(of: "\n\\([↑↓⌃PN]+\\)\n", with: "", options: .regularExpression).allSatisfy(\.isWhitespace) {
            cut[app] = nil   // the cursor may be anywhere on it now, or another command in its place
            if ["tab", "escape"].contains(combo) || Self.has(combo, "^(?:shift\\+.|f\\d+)$") { under[app] = pieces + [.init("\n(\(sign))\n", .model)] } else { lose(sign, in: app) }
        } else if ["ctrl+r", "ctrl+s", "ctrl+y", "alt+.", "alt+_"].contains(combo) || still && !Self.blank(pieces) {
            lose(sign, in: app)
        } else if !still {
            under[app] = pieces + [.init("\n(\(sign))\n", .model)]
        }
    }

    /// The same key by the person's own hand: a Return ran the line, and any other but the terminal's own shortcuts may have changed it.
    mutating func theirs(_ keys: String, in app: [String]) {
        let combo = SafetyGuard.normalizedCombo(keys), parts = combo.split(separator: "+")
        if Judge.endsLine(combo) || ["ctrl+c", "ctrl+d", "ctrl+u"].contains(combo) { return end(app) }
        if parts.dropLast().contains("cmd") && parts.last != "v" || Self.otherTab(combo) { return press(keys, in: app, .terminal) }
        lose(in: app)
    }
}

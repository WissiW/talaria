import Foundation

/// The page, or the window, they had in front when they spoke: what can be done in it behind, and what is said of it before and
/// after. Read then, and kept as it was; the controls themselves stay with their Paper.
struct Board {
    let name: String, places: [Place]
    /// What the model may choose from: the empty boxes, and the buttons that may be pressed behind. One name tells each from the others.
    let offered: [Place]
    private let ticked: [Place]
    private let filled: [(box: Place, text: String)], whole: Bool   // the boxes that already held a text; and whether that is all of them
    private let front: Front, web: Bool

    static let most = 8, shown = 400   // steps, and signs of text on a card: the same in brain.py

    init(_ paper: Paper, front: Front, web: Bool) {
        (name, places, self.front, self.web) = (paper.name, paper.places, front, web)
        var texts: [Int: String] = [:]
        for place in places where place.kind != .button { texts[place.id] = paper.text(place.id) }
        ticked = places.filter { $0.kind == .tick && texts[$0.id] == "on" }
        let ids = paper.filled(), held = places.filter { ids.contains($0.id) }
        filled = held.compactMap { place in texts[place.id].map { (place, $0) } }
        whole = !ids.contains(-1) && filled.count == held.count
        let named = Dictionary(grouping: places) { "\($0.kind) \(Judge.shown($0.name))" }, boxes = places.filter { $0.kind == .box }
        let all = places.filter { place in
            guard place.name.count <= 80, place.box != nil || named["\(place.kind) \(Judge.shown(place.name))"]?.count == 1 else { return false }
            switch place.kind {
            case .button: return Self.known(place.name)
            case .tick: return false
            case .box: return !(Judge.shown(place.name).isEmpty && boxes.count > 1) && texts[place.id].map { Hand.same($0, "") } ?? false && !Self.secret(place.name) && paper.lit(place.id)
            }
        }
        // A long page: what goes with a box before the buttons that stand alone.
        let kept = Set(all.filter { $0.kind == .box }.prefix(60).map(\.id)), own = all.filter { $0.box.map(kept.contains) ?? false }.map(\.id)
        let alone = all.filter { $0.kind == .button && $0.box == nil }.prefix(60).map(\.id)
        offered = all.filter { (kept.union(own).union(alone)).contains($0.id) }
    }

    // MARK: What the names say

    /// All that a button pressed behind may be called, from its first word to its last: what it does and, at most, to what.
    private static let verbs = Consent.sendWords + Consent.publishWords.filter { !$0.contains(" ") } + [
        "répondre", "poster", "commenter", "enregistrer", "ajouter", "rechercher", "reply", "post", "comment", "save", "add", "search",
        "responder", "comentar", "guardar", "añadir", "agregar", "buscar", "antworten", "posten", "kommentieren", "speichern", "hinzufügen", "suchen",
    ]
    /// These only agree, and the page alone says to what: for the box just written, and asked again before the press.
    private static let assents = Consent.formWords + ["ok", "continuer", "continue", "continuar", "weiter"]
    private static let names: String = {
        let verb = "(?:\(verbs.map(fold).joined(separator: "|")))"
        let thing = "(?:(?:le|la|une?|mon|ma|ton|ta|votre|the|an?|my|your|el|mi|tu|su|der|die|das|den|(?:[mds]?ein|ihr)(?:en?)?) )?(?:message|reponse|commentaire|note|demande|formulaire|brouillon"
            + "|reply|answer|comment|request|form|draft|mensaje|respuesta|comentario|nota|solicitud|formulario|borrador|nachricht|antwort|kommentar|notiz|anfrage|formular|entwurf)"
        // Around it, signs that are neither a picture nor money, and the keys that do the same.
        let signs = "(?:↩|[^\\p{L}\\p{N}\\p{Sc}\\p{Extended_Pictographic}])*", held = "(?:(?:ctrl|strg|cmd|alt|maj|shift|[⌘⌃⌥⇧])[ +]*)"
        return "^\(signs)(?:\(verb)(?: \(thing))?|\(thing) \(verb)|\(assents.map(fold).joined(separator: "|")))(?:\(signs)(?<![a-z])(?:\(held)+[a-z]|\(held)*(?:enter|entree|return|intro|eingabe)))?\(signs)$"
    }()
    private static func known(_ name: String) -> Bool { fold(Judge.shown(name)).range(of: names, options: .regularExpression) != nil }
    private static func agrees(_ name: String) -> Bool { assents.contains { Consent.holds(Judge.shown(name), $0) } }

    private static func found(_ pattern: String, in name: String) -> Bool { Snapper.normalize(name).range(of: "\\b(?:\(pattern))\\b", options: .regularExpression) != nil }

    /// A box for a password, a code, a card or an account is never written behind, whatever the text looks like. Nor is one called in letters
    /// that no rule here reads: some only look like ours. « cardNumber » is two words.
    private static func secret(_ name: String) -> Bool {
        let name = Judge.shown(name).precomposedStringWithCompatibilityMapping.replacingOccurrences(of: "_|(?<=\\p{Ll})(?=\\p{Lu})", with: " ", options: .regularExpression)
        return found(SafetyGuard.secrets, in: name) || name.lowercased().range(of: "[\\p{L}&&[^a-zàâäáæçéèêëíîïñóôöœúùûüÿß]]", options: .regularExpression) != nil
    }

    /// A card, an account or a password in these texts, however it is cut: with its date beside it, between slashes, over two boxes.
    private static func gives(_ texts: [String]) -> Bool {
        let flat = texts.joined(separator: " ").precomposedStringWithCompatibilityMapping.replacingOccurrences(of: "[^\\p{L}\\p{N}]+", with: " ", options: .regularExpression)
        let groups = flat.split(separator: " ").map { group in group.allSatisfy(\.isNumber) ? group.compactMap(\.wholeNumberValue).map(String.init).joined() : "" }
        let card = groups.indices.contains { start in
            var digits = ""
            for group in groups[start...] {
                digits += group
                if group.isEmpty || digits.count > 19 { return false }
                if digits.range(of: numbers, options: .regularExpression) != nil, SafetyGuard.paymentSecret(in: digits) != nil { return true }
            }
            return false
        }
        return card || SafetyGuard.paymentSecret(in: flat) != nil
            || texts.contains { found(SafetyGuard.passwords, in: $0) && $0.range(of: "[0-9:=]|\\b(?:est|is|es|ist)\\b", options: .regularExpression) != nil }
    }
    /// How a card's number begins, and how long it is then.
    private static let numbers = "^(?:4\\d{15}(?:\\d{3})?|5\\d{15}|2[2-7]\\d{14}|6\\d{15}(?:\\d{3})?|35\\d{14}|3[47]\\d{13}|3[0689]\\d{12})$"

    /// For the model, with the picture.
    var listed: [[String: Any]] {
        offered.map { place in
            var one: [String: Any] = ["id": place.id, "kind": "\(place.kind)", "name": Judge.shown(place.name)]
            if let box = place.box { one["of"] = box }
            return one
        }
    }

    // MARK: Before

    /// The steps the model asks for, as they will be shown, done and compared. Nil: not for behind, the screen is asked for as it is
    /// for anything else. `ask`: a card will show them, whatever they are.
    func steps(_ asked: [[String: Any]], ask: Bool = false) -> [Step]? {
        var steps: [Step] = [], used: Set<Int> = []
        for one in asked {
            guard let place = offered.first(where: { $0.id == one["id"] as? Int }), used.insert(place.id).inserted else { return nil }
            switch (one["do"] as? String, place.kind) {
            case ("write", .box): steps.append(.write(Judge.shown(one["text"] as? String ?? "", marks: true), place))
            case ("press", .button): steps.append(.press(place))
            default: return nil
            }
        }
        guard asked.count <= Self.most, !steps.dropLast().contains(where: { Self.button($0) != nil }) else { return nil }
        if let button = steps.last.flatMap(Self.button) {
            // Its own button sends the text just written; any other may send all that the page holds, and all of it has to be known.
            let own = button.box.map(used.contains) ?? false
            guard own || whole && !Self.agrees(button.name), still(button, front), !never(button, front) else { return nil }
            // What goes with it is on the card too, and is read again before the button is pressed: who gets it, a copy to others. For its own
            // button, only what is beside it, up to the next button: a page holds other drafts, and lists of things that are done.
            let others = places.filter { $0.kind == .button && $0.id != button.id }.map(\.id)
            let from = others.last { $0 < button.box ?? 0 } ?? -1, to = others.first { $0 > button.id } ?? .max
            let beside = { (place: Place) in !own || from < place.id && place.id < to }
            let held = filled.filter { beside($0.box) || Judge.receives($0.box.name) }, set = ticked.filter { !Judge.shown($0.name).isEmpty && beside($0) }
            guard held.allSatisfy({ !Self.secret($0.box.name) && Self.clear($0.text) }), !set.contains(where: { never($0, front) }) else { return nil }
            steps = held.map { .read($0.box, $0.text) } + set.map { .read($0, "on") } + steps
        }
        guard Hand.fit(steps, places), !Self.gives(steps.map(Self.text)) else { return nil }
        // They see all of it at once, or it is not for a card.
        let signs = steps.reduce(0) { $0 + Self.text($1).count }
        return !ask && !Hand.asks(steps) || signs <= Self.shown && Words.height(Words.tied(card(steps))) <= Words.most ? steps : nil
    }

    /// Nothing in it that the card would not show.
    private static func clear(_ text: String) -> Bool { Hand.same(Judge.shown(text, marks: true), text.split(whereSeparator: \.isWhitespace).joined(separator: " ")) }

    private static func button(_ step: Step) -> Place? { if case .press(let place) = step { return place } else { return nil } }
    private static func text(_ step: Step) -> String {
        switch step {
        case .write(let text, _): return text
        case .read(let place, let text): return place.kind == .box ? text : ""
        default: return ""
        }
    }

    /// Consent knows it as a payment, a deletion or an access, by its name or by what is around it. One already ticked is judged as a button is.
    private func never(_ place: Place, _ seen: Front) -> Bool {
        let name = Judge.shown(place.name), control: Consent.Named = ("bouton", name)
        // Without the plugin's rules (Hermes has not sent them), nothing says what gives an access.
        if ["allows", "accepts"].contains(where: { Settings.shared.rules.consent[$0]?.found(in: Snapper.normalize(name)) ?? true }) || !Consent.declared(name).isEmpty
            || !Consent.amounts(name).isEmpty || Self.secret(name) || Consent.opensToAll(control) { return true }
        // What was seen of the window, then all the controls of its page: a long one is not read to its end.
        let page = Front(title: self.name, controls: places.map { ScreenControl(id: $0.id, role: $0.kind == .box ? "AXTextField" : $0.kind == .tick ? "AXCheckBox" : "AXButton", label: Judge.shown($0.name), frame: .zero) })
        return [seen, page].contains { front in !Consent.needs([control], waits: true, front: { front }, web: web).isEmpty }
    }

    /// A button that only agrees says yes to what stands above it: its question and the last lines are still those they saw when they spoke.
    func still(_ button: Place, _ now: @autoclosure () -> Front) -> Bool {
        guard Self.agrees(button.name) else { return true }
        let now = now(), its = { (one: ScreenControl) in one.role != "AXStaticText" && Judge.shown(one.label) == Judge.shown(button.name) }
        let above = { (seen: Front) -> [String] in
            let said = seen.controls.prefix { !its($0) }.filter { $0.role == "AXStaticText" && !$0.typed && $0.label.contains(where: \.isLetter) }.map(\.label)
            return said.suffix(5) + said.filter { $0.contains("?") }.suffix(1)
        }
        return !now.cut && now.controls.filter(its).count == 1 && above(now) == above(front) && !never(button, now)
    }

    /// What the card says: where, each text whole, and the exact name of what is pressed.
    func card(_ steps: [Step]) -> String {
        let page = Judge.shown(name, limit: 60, marks: true)
        return ([L("Dans « %@ » :", page.count > 60 ? page.prefix(58) + "…" : page)] + steps.map { step in
            switch step {
            case .write(let text, let box): return L("« %@ » : %@", Self.called(box), text)
            case .read(let place, _) where place.kind == .tick: return L("Déjà coché : « %@ ».", Self.called(place))
            case .read(let box, let text): return L("Déjà écrit, « %@ » : %@", Self.called(box), Judge.shown(text, marks: true))
            case .press(let place), .wait(let place): return L("J'appuie sur « %@ ».", Self.called(place))
            }
        }).joined(separator: "\n")
    }

    private static func called(_ place: Place) -> String { place.name.isEmpty ? L("Texte") : Judge.shown(place.name) }

    /// "send", "publish" or "": what its button does with what is there.
    private static func goes(_ steps: [Step]) -> String {
        guard let button = steps.last.flatMap(button) else { return "" }
        return Consent.goes([("bouton", Judge.shown(button.name))], waits: steps.contains { !text($0).isEmpty } ? "text" : "")
    }

    /// The word that says yes.
    static func yes(_ steps: [Step]) -> String { ["send": L("Envoyer"), "publish": L("Publier")][goes(steps)] ?? L("Vas-y") }

    // MARK: After

    /// What came of it, and whether something left. Never the model's word: only what the hand saw.
    static func said(_ outcome: Hand.Outcome, _ steps: [Step]) -> String {
        let button = steps.last.flatMap(button), texts = steps.contains { !text($0).isEmpty }
        switch outcome {
        case .done:
            guard let button else { return L("C'est écrit. Je n'ai rien envoyé.") }
            // Its box was seen empty again, or gone: what the site did of the text, only the page says. With none, the button was seen to change.
            return texts ? L("J'ai appuyé sur « %@ » : la page a pris le texte.", called(button)) : L("C'est fait : j'ai appuyé sur « %@ ».", called(button))
        case .unsure:
            return L("J'ai appuyé sur « %@ », mais je n'ai pas vu le résultat. Regarde la page avant de recommencer.", button.map(called) ?? "")
        case .not(let why, let done):
            let begun = steps.prefix(done).filter { if case .read = $0 { return false } else { return true } }
            let wrote = begun.filter { if case .write = $0 { return true } else { return false } }.count
            let left = begun.isEmpty ? L("Je n'ai rien écrit ni envoyé.")
                : wrote == begun.count && wrote == steps.filter({ if case .write = $0 { return true } else { return false } }).count ? L("Le texte est dans la page, ou il y arrive. Je n'ai rien envoyé.")
                : L("Une partie est faite : regarde la page. Je n'ai rien envoyé.")
            let reason: String
            switch why {
            case .stopped: reason = ""
            case .taken:
                if done < steps.count, case .write(_, let box) = steps[done] { reason = L("« %@ » contient déjà un texte : je n'y touche pas.", called(box)) } else { reason = "" }
            case .gone: reason = L("La page a changé, ou elle n'est plus là.")
            case .yours: reason = L("Tu te sers de cette fenêtre : je te laisse la main.")
            case .away: reason = L("Je n'y arrive plus d'ici : affiche la page, puis redemande-moi.")
            case .stuck: reason = L("Le bouton « %@ » est éteint.", button.map(called) ?? "")
            case .deaf: reason = L("Je n'arrive pas à appuyer d'ici.")
            case .astray: reason = L("Je ne vois pas encore le texte dans sa case.")
            case .mixed, .refused, .missing: reason = L("La page ne contient plus ce que tu as vu.")
            case .locked: reason = L("Ton écran est verrouillé.")
            case .protected: reason = L("Cette page est protégée : je n'y touche pas.")
            }
            return reason.isEmpty ? left : reason + " " + left
        }
    }
}

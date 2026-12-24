import Foundation

/// The page, or the window, they had in front when they spoke: what can be done in it behind, and what is said of it before and
/// after. Read then, and kept as it was; the controls themselves stay with their Paper.
struct Board {
    let name: String, places: [Place]
    /// What the model may choose from: the empty boxes, the buttons and the ticks that one name tells from the others.
    let offered: [Place]
    private let ticked: Set<Int>
    private let filled: [(box: Place, text: String)], whole: Bool   // the boxes that already held a text; and whether that is all of them
    private let front: Front, web: Bool

    static let most = 8, shown = 400   // steps, and signs of text on a card: the same in brain.py

    init(_ paper: Paper, front: Front, web: Bool) {
        (name, places, self.front, self.web) = (paper.name, paper.places, front, web)
        var texts: [Int: String] = [:]
        for place in places where place.kind != .button { texts[place.id] = paper.text(place.id) }
        ticked = Set(texts.filter { $0.value == "on" }.keys)
        let ids = paper.filled(), held = places.filter { ids.contains($0.id) }
        filled = held.compactMap { place in texts[place.id].map { (place, $0) } }
        whole = !ids.contains(-1) && filled.count == held.count
        let named = Dictionary(grouping: places) { "\($0.kind) \(Judge.shown($0.name))" }, boxes = places.filter { $0.kind == .box }
        let all = places.filter { place in
            guard place.name.count <= 80, place.box != nil || named["\(place.kind) \(Judge.shown(place.name))"]?.count == 1 else { return false }
            guard !Judge.shown(place.name).isEmpty || place.kind == .box && boxes.count == 1 else { return false }
            switch place.kind {
            case .button: return true
            case .tick: return texts[place.id] != nil
            case .box: return texts[place.id].map { Hand.same($0, "") } ?? false && !Self.secret(place.name) && !Self.foreign(place.name) && paper.lit(place.id)
            }
        }
        // A long page: what goes with a box before the buttons that stand alone.
        let kept = Set(all.filter { $0.kind != .button }.prefix(60).map(\.id)), own = all.filter { $0.box.map(kept.contains) ?? false }.map(\.id)
        let alone = all.filter { $0.kind == .button && $0.box == nil }.prefix(60).map(\.id)
        offered = all.filter { (kept.union(own).union(alone)).contains($0.id) }
    }

    // MARK: What the names say

    /// A name as the rules read it: nothing hidden in it, each letter by its plain form, « deleteAccount » in two words.
    private static func plain(_ name: String) -> String {
        Judge.shown(name).precomposedStringWithCompatibilityMapping.replacingOccurrences(of: "_|(?<=\\p{Ll})(?=\\p{Lu})", with: " ", options: .regularExpression)
    }

    /// In letters of none of the four languages, which no rule here reads; some only look like ours.
    private static func foreign(_ name: String) -> Bool {
        let known = "àâäáæçéèêëíîïñóôöœúùûüÿß".unicodeScalars
        return plain(name).lowercased().unicodeScalars.contains { $0.properties.isAlphabetic && !$0.isASCII && !known.contains($0) }
    }

    private static func found(_ pattern: String, in name: String) -> Bool { Snapper.normalize(name).range(of: "\\b(?:\(pattern))\\b", options: .regularExpression) != nil }

    private static let passwords = "mots? de passe|mdp|password|passwort|kennwort|contrasena|passphrase|passcode|code secret|(?:code )?pin"
    /// A password, a code, a card, an account: a box for one is never written behind, whatever the text looks like.
    private static let secrets = passwords + "|pwd|wachtwoord|senha|parola|otp|[2m]fa|\\w*token|jeton|iban|bic|swift|rib|cb|ssn|cryptogramme|cv[vc]2?|expir\\w*|ablauf\\w*|caducidad|vencimiento|gultig bis|mm (?:aa|yy|jj)(?:aa|yy|jj)?"
        + "|(?:card|account|routing|security|verification|confirmation|access|login|recovery|backup|sort|sms|factor|time|auth\\w*) (?:number|no|code|key|phrase|answer|question)|(?:private|secret|api|seed) (?:key|phrase)"
        + "|(?:credit|debit|bank|payment|name on) card|card ?holder|bank (?:account|details)|(?:numero|no?|num|code|titulaire|nom sur) (?:de |du |d )?(?:la |votre |ta |ma |mon )?(?:carte|compte)|carte (?:bancaire|bleue|de (?:credit|debit|paiement))"
        + "|(?:compte|coordonnees) bancaires?|code (?:recu|(?:a|en) \\d+ chiffres|d (?:acces|activation|authentification)|de (?:la |votre |ta )?(?:carte|connexion|confirmation|securite|validation|verification))"
        + "|cles? (?:api|privee?s?|secretes?)|phrase (?:secrete|de (?:passe|recuperation))|question (?:secrete|de securite)|securite sociale|tarjeta|cuenta bancaria|numero de cuenta|codigo de \\w+|(?<!palabra )clave|frase (?:secreta|de recuperacion)"
        + "|karten(?:nummer|inhaber)|kreditkarte\\w*|konto(?:nummer|inhaber)|bankverbindung|bankleitzahl|\\w*schlussel|(?:bestatigungs|sicherheits|zugangs|einmal)code|pruf(?:nummer|ziffer)|kaartnummer|numero della carta"
    private static func secret(_ name: String) -> Bool { found(secrets, in: plain(name)) }

    /// What pays, deletes or gives an access by a word that the lists for the screen do not have. Too many rather than too few: the screen is asked for.
    private static let grave = "zahlen|paga|betal\\w*|order|finali[sz]\\w*|transfer\\w*|donate|donation|donar|un don|spenden|souscri\\w*|abonn\\w*|subscri\\w*|suscri\\w*|trial|essai|upgrade|premium|reserv\\w*|book(?: \\w+)? now|buchen|louer|rent|mieten|recharg\\w*|top up|withdraw|tip|bid|encher\\w*|1 click"
        + "|remove\\w*|elimin\\w*|retir\\w*|enlever|quitar|vider|vaciar|leeren|clear|reset|reinitialis\\w*|restablecer|zurucksetzen|discard|descartar|verwerfen|abandonner|ignorer les|purge\\w*|destroy|detruire|wipe|drop|terminate|excluir|verwijderen|resili\\w*|kundigen|stornieren"
        + "|unsubscribe|desabonn\\w*|baja|leave(?! (?:a|your))|quitter|block|bloqu\\w*|blockieren|deactivat\\w*|desactiv\\w*|(?:fermer|close|cerrar) .*(?:compte|account|cuenta)|konto schliessen|(?:cancel|annuler|cancelar) \\w+"
        + "|partag\\w*|share|compartir|teilen|freigeben|invit\\w*|einladen|\\w*admin\\w*|publi(?:c|que|co|ca)|offentlich|ownership|propriete|acces|access|acceso|zugriff|(?:log|sign) ?in|continu\\w* (?:with|to|avec|vers|mit|zu|con)|connecter|anmelden|iniciar sesion"
        + "|link account|(?:lier|associer) \\w+|install\\w*|toestaan|consent\\w*|members?|membres?|miembros?|mitglied\\w*|cles?|keys?|reveal"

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
            || texts.contains { found(passwords, in: $0) && $0.range(of: "[0-9:=]|\\b(?:est|is|es|ist)\\b", options: .regularExpression) != nil }
    }
    /// How a card's number begins, and how long it is then.
    private static let numbers = "^(?:4\\d{15}(?:\\d{3})?|5\\d{15}|2[2-7]\\d{14}|6\\d{15}(?:\\d{3})?|35\\d{14}|3[47]\\d{13}|3[0689]\\d{12})$"

    /// For the model, with the picture.
    var listed: [[String: Any]] {
        offered.map { place in
            var one: [String: Any] = ["id": place.id, "kind": "\(place.kind)", "name": Judge.shown(place.name)]
            if let box = place.box { one["of"] = box }
            if place.kind == .tick { one["on"] = ticked.contains(place.id) }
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
            case ("tick", .tick):
                guard let on = one["on"] as? Bool else { return nil }
                steps.append(.press(place, on: on))
            case ("press", .button): steps.append(.press(place))
            default: return nil
            }
        }
        guard asked.count <= Self.most, !steps.dropLast().contains(where: { Self.button($0) != nil }) else { return nil }
        // Its own button sends the text just written; any other may send all that the page holds, and all of it has to be known.
        let button = steps.last.flatMap(Self.button), own = button?.box.map(used.contains) ?? false
        if button != nil {
            // What goes with it is on the card too, and is read again before the button is pressed: who gets it, a copy to others. For its own
            // button, only what is beside it, up to the next button: a page holds other drafts, and lists of things that are done.
            let others = places.filter { $0.kind == .button && $0.id != button?.id }.map(\.id)
            let from = others.last { $0 < button?.box ?? 0 } ?? -1, to = others.first { $0 > button?.id ?? 0 } ?? .max
            let beside = { (place: Place) in !own || from < place.id && place.id < to }
            let held = filled.filter { beside($0.box) || Judge.receives($0.box.name) }
            let set = places.filter { ticked.contains($0.id) && !used.contains($0.id) && !Judge.shown($0.name).isEmpty && beside($0) }
            guard own || whole, held.allSatisfy({ !Self.secret($0.box.name) && Self.clear($0.text) }) else { return nil }
            steps = held.map { .read($0.box, $0.text) } + set.map { .read($0, "on") } + steps
        }
        guard Hand.fit(steps, places), !Self.gives(steps.map(Self.text)), !steps.contains(where: { never($0, own: own) }) else { return nil }
        // They see all of it at once, or it is not for a card.
        let signs = steps.reduce(0) { $0 + Self.text($1).count }
        return !ask && !Self.asks(steps) || signs <= Self.shown && Words.height(Words.tied(card(steps))) <= Words.most ? steps : nil
    }

    /// Nothing in it that the card would not show.
    private static func clear(_ text: String) -> Bool { Hand.same(Judge.shown(text, marks: true), text.split(whereSeparator: \.isWhitespace).joined(separator: " ")) }

    private static func button(_ step: Step) -> Place? { if case .press(let place, nil) = step { return place } else { return nil } }
    private static func text(_ step: Step) -> String {
        switch step {
        case .write(let text, _): return text
        case .read(let place, let text): return place.kind == .box ? text : ""
        default: return ""
        }
    }

    /// Only a text in an empty box is written without asking.
    static func asks(_ steps: [Step]) -> Bool { steps.contains { if case .write = $0 { return false } else { return true } } }

    /// It pays, deletes or gives an access; or nothing says that it does not. `own`: the button of the box just written.
    private func never(_ step: Step, own: Bool) -> Bool {
        let place: Place
        switch step {
        case .press(let pressed, _): place = pressed
        case .read(let ticked, _) where ticked.kind == .tick: place = ticked
        default: return false
        }
        let name = Self.plain(place.name), said = Snapper.normalize(name), rules = Settings.shared.rules.consent
        guard let allows = rules["allows"], let accepts = rules["accepts"], !Self.foreign(place.name), said.range(of: "[a-z]{2}", options: .regularExpression) != nil, !Consent.nameless(name) else { return true }
        if allows.found(in: said) || accepts.found(in: said) || !Consent.declared(name).isEmpty || !Consent.amounts(name).isEmpty || Self.secret(name) || Self.found(Self.grave, in: name) { return true }
        // One that only agrees: to what, only the page says, and it may ask something else by the time it is pressed.
        if !own || front.cut || front.controls.isEmpty, (Consent.answerWords + Consent.formWords).contains(where: { Consent.holds(name, $0) }) { return true }
        // A tick may act at once, as a button does.
        let controls: [Consent.Named] = (place.kind == .tick ? ["case", "bouton"] : ["bouton"]).map { ($0, name) }
        if place.kind == .tick, !Consent.goes(controls).isEmpty { return true }
        // What was seen of the window, then all the controls of its page: a long one is not read to its end.
        let page = Front(title: self.name, controls: places.map { ScreenControl(id: $0.id, role: $0.kind == .box ? "AXTextField" : $0.kind == .tick ? "AXCheckBox" : "AXButton", label: Self.plain($0.name), frame: .zero) })
        return controls.contains { control in Consent.opensToAll(control) || [front, page].contains { seen in !Consent.needs([control], waits: true, front: { seen }, web: web).isEmpty } }
    }

    /// What the card says: where, each text whole, and the exact name of what is ticked or pressed.
    func card(_ steps: [Step]) -> String {
        let page = Judge.shown(name, limit: 60, marks: true)
        return ([L("Dans « %@ » :", page.count > 60 ? page.prefix(58) + "…" : page)] + steps.map { step in
            switch step {
            case .write(let text, let box): return L("« %@ » : %@", Self.called(box), text)
            case .read(let place, _) where place.kind == .tick: return L("Déjà coché : « %@ ».", Self.called(place))
            case .read(let box, let text): return L("Déjà écrit, « %@ » : %@", Self.called(box), Judge.shown(text, marks: true))
            case .press(let place, let on?): return on ? L("Je coche « %@ ».", Self.called(place)) : L("Je décoche « %@ ».", Self.called(place))
            case .press(let place, nil), .wait(let place): return L("J'appuie sur « %@ ».", Self.called(place))
            }
        }).joined(separator: "\n")
    }

    private static func called(_ place: Place) -> String { place.name.isEmpty ? L("Texte") : Judge.shown(place.name) }

    /// "send", "publish" or "": what its button does with what is there.
    private static func goes(_ steps: [Step]) -> String {
        guard let button = steps.last.flatMap(button) else { return "" }
        return Consent.goes([("bouton", plain(button.name))], waits: steps.contains { !text($0).isEmpty } ? "text" : "")
    }

    /// The word that says yes.
    static func yes(_ steps: [Step]) -> String { ["send": L("Envoyer"), "publish": L("Publier")][goes(steps)] ?? L("Vas-y") }

    // MARK: After

    /// What came of it, and whether something left. Never the model's word: only what the hand saw.
    static func said(_ outcome: Hand.Outcome, _ steps: [Step]) -> String {
        let button = steps.last.flatMap(button), texts = steps.contains { !text($0).isEmpty }, ticks = steps.contains { if case .press(_, .some) = $0 { return true } else { return false } }
        switch outcome {
        case .done:
            guard let button else { return ticks ? L("C'est fait. Je n'ai rien envoyé.") : L("C'est écrit. Je n'ai rien envoyé.") }
            // Its box was seen empty again, or gone: what the site did of the text, only the page says. With none, the button was seen to change.
            return texts ? L("J'ai appuyé sur « %@ » : la page a pris le texte.", called(button)) : L("C'est fait : j'ai appuyé sur « %@ ».", called(button))
        case .unsure:
            guard let button, !ticks else { return L("J'ai touché la page, mais je n'ai pas vu le résultat. Regarde-la avant de recommencer.") }
            return L("J'ai appuyé sur « %@ », mais je n'ai pas vu le résultat. Regarde la page avant de recommencer.", called(button))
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

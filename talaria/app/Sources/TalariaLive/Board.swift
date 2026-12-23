import Foundation

/// The page, or the window, they had in front when they spoke: what can be done in it behind, and what is said of it before and
/// after. Read then, and kept as it was; the controls themselves stay with their Paper.
struct Board {
    let name: String, places: [Place]
    /// What the model may choose from: the empty boxes, the buttons and the ticks that one name tells from the others.
    let offered: [Place]
    private let ticked: Set<Int>
    private let filled: [(box: Place, text: String)]?   // the boxes that already held a text; nil when one could not be read
    private let front: Front, web: Bool

    static let most = 8, shown = 400   // steps, and signs of text on a card: the same in brain.py

    init(_ paper: Paper, front: Front, web: Bool) {
        (name, places, self.front, self.web) = (paper.name, paper.places, front, web)
        var texts: [Int: String] = [:]
        for place in places where place.kind != .button { texts[place.id] = paper.text(place.id) }
        ticked = Set(texts.filter { $0.value == "on" }.keys)
        let ids = paper.filled(), held = places.filter { ids.contains($0.id) }
        filled = ids.contains(-1) || held.contains { texts[$0.id] == nil } ? nil : held.map { ($0, texts[$0.id] ?? "") }
        let named = Dictionary(grouping: places) { "\($0.kind) \($0.name)" }, boxes = places.filter { $0.kind == .box }
        let all = places.filter { place in
            guard place.name.count <= 80, place.box != nil || named["\(place.kind) \(place.name)"]?.count == 1 else { return false }
            guard !Judge.shown(place.name).isEmpty || place.kind == .box && boxes.count == 1 else { return false }
            switch place.kind {
            case .button: return true
            case .tick: return texts[place.id] != nil
            case .box: return texts[place.id].map { Hand.same($0, "") } ?? false && !Self.secret(place.name) && paper.lit(place.id)
            }
        }
        // A long page: what goes with a box before the buttons that stand alone.
        let kept = Set(all.filter { $0.kind != .button }.prefix(60).map(\.id)), own = all.filter { $0.box.map(kept.contains) ?? false }.map(\.id)
        let alone = all.filter { $0.kind == .button && $0.box == nil }.prefix(60).map(\.id)
        offered = all.filter { (kept.union(own).union(alone)).contains($0.id) }
    }

    /// A password, a card, an account: never written behind, whatever the text looks like.
    private static func secret(_ name: String) -> Bool {
        SafetyGuard.shown("x", in: name, at: nil) != "x" || Snapper.normalize(name).range(of: "\\b(?:cvv|cvc|cryptogramme|iban|bic|(?:card|security) (?:number|code)|(?:numero|code) de (?:la |votre |ta )?(?:carte|securite)"
            + "|(?:numero|codigo) de (?:la |tu |su )?(?:tarjeta|seguridad)|kartennummer|kreditkarte\\w*|prufnummer|prufziffer|sicherheitscode)\\b", options: .regularExpression) != nil
    }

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
        var steps: [Step] = [], wrote: Set<Int> = []
        for one in asked {
            guard let place = offered.first(where: { $0.id == one["id"] as? Int }) else { return nil }
            switch (one["do"] as? String, place.kind) {
            case ("write", .box):
                steps.append(.write(Judge.shown(one["text"] as? String ?? "", marks: true), place))
                wrote.insert(place.id)
            case ("tick", .tick):
                guard let on = one["on"] as? Bool else { return nil }
                steps.append(.press(place, on: on))
            case ("press", .button): steps.append(.press(place))
            default: return nil
            }
        }
        guard asked.count <= Self.most, !steps.dropLast().contains(where: { Self.button($0) != nil }) else { return nil }
        // Another button than the box's own may send all that the page holds: it is on the card too.
        if let button = steps.last.flatMap(Self.button), !(button.box.map(wrote.contains) ?? false) {
            guard let filled, filled.allSatisfy({ SafetyGuard.paymentSecret(in: $0.text) == nil && !Self.secret($0.box.name) && Self.plain($0.text) }) else { return nil }
            steps = filled.map { .read($0.box, $0.text) } + steps
        }
        let signs = steps.reduce(0) { $0 + Self.text($1).count }
        guard Hand.fit(steps, places), !ask && !Self.asks(steps) || signs <= Self.shown, !steps.contains(where: never) else { return nil }
        return steps
    }

    /// Nothing in it that the card would not show.
    private static func plain(_ text: String) -> Bool { Hand.same(Judge.shown(text, marks: true), text.split(whereSeparator: \.isWhitespace).joined(separator: " ")) }

    private static func button(_ step: Step) -> Place? { if case .press(let place, nil) = step { return place } else { return nil } }
    private static func text(_ step: Step) -> String {
        switch step { case .write(let text, _), .read(_, let text): return text; default: return "" }
    }

    /// Only a text in an empty box is written without asking.
    static func asks(_ steps: [Step]) -> Bool { steps.contains { if case .write = $0 { return false } else { return true } } }

    /// It pays, deletes or gives an access; or nothing says that it does not.
    private func never(_ step: Step) -> Bool {
        guard case .press(let place, _) = step else { return false }
        let control: Consent.Named = (place.kind == .tick ? "case" : "bouton", place.name)
        // What was seen of the window, then all the controls of its page: a long one is not read to its end.
        let page = Front(title: name, controls: places.map { ScreenControl(id: $0.id, role: $0.kind == .box ? "AXTextField" : $0.kind == .tick ? "AXCheckBox" : "AXButton", label: $0.name, frame: .zero) })
        return Settings.shared.rules.consent["allows"] == nil || Consent.opensToAll(control)
            || [front, page].contains { seen in !Consent.needs([control], waits: true, front: { seen }, web: web).isEmpty }
            || (front.cut || front.controls.isEmpty) && (Consent.answerWords + Consent.formWords).contains { Consent.holds(place.name, $0) }   // to what?
    }

    /// What the card says: where, each text whole, and the exact name of what is ticked or pressed.
    func card(_ steps: [Step]) -> String {
        let page = Judge.shown(name, limit: 60, marks: true)
        return ([L("Dans « %@ » :", page.count > 60 ? page.prefix(58) + "…" : page)] + steps.map { step in
            switch step {
            case .write(let text, let box): return L("« %@ » : %@", Self.called(box), text)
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
        return Consent.goes([("bouton", button.name)], waits: steps.contains { !text($0).isEmpty } ? "text" : "")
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
            // The boxes were seen empty again: it left. With none, only the button was seen to change.
            return (texts ? ["send": L("C'est envoyé."), "publish": L("C'est publié.")][goes(steps)] : nil) ?? L("C'est fait : j'ai appuyé sur « %@ ».", called(button))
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
            case .away: reason = L("Je n'atteins plus la page : affiche-la, puis redemande-moi.")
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

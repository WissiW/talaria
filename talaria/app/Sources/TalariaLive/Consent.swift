import Foundation

/// What is in front at one moment: the window's controls, and the names under the point aimed at.
struct Front {
    var app: Int32 = 0
    var title = ""
    var controls: [ScreenControl] = []
    var under: [Consent.Named] = []
    var cut = false   // there was more in the window than was read

    /// The window alone: the menu bar is there whatever it asks.
    var window: [Consent.Named] {
        controls.filter { $0.role != "AXMenuBarItem" && $0.label != ElementMap.unnamed }.map { (ElementMap.kind($0.role), $0.label) }
    }
}

/// A payment or a deletion: which steps wait for the user's yes, and the words of the question. The rules and the word
/// lists are those of safety.py and driver.py (a test there compares the lists).
enum Consent {
    typealias Named = (kind: String, name: String)

    static let formWords = ["confirmer", "valider", "soumettre", "confirm", "submit", "confirmar", "bestätigen", "einreichen"]
    static let payWords = [
        "payer", "paiement", "pay", "payment", "virement", "acheter", "buy", "purchase", "commander", "passer la commande",
        "place order", "checkout", "pagar", "pago", "transferencia", "comprar", "realizar pedido", "realizar el pedido",
        "hacer pedido", "tramitar pedido", "finalizar compra", "finalizar la compra", "finalizar pedido", "finalizar el pedido",
        "realizar compra", "realizar la compra", "bezahlen", "jetzt zahlen", "paypal zahlen",
        "zahlung", "zahlungspflichtig", "kostenpflichtig", "überweisen", "überweisung", "kaufen", "kauf abschließen", "bestellen",
        "bestellung aufgeben", "bestellung abschließen", "zur kasse",
    ]
    static let deleteWords = [
        "supprimer", "delete", "effacer", "erase", "corbeille", "poubelle", "trash", "recycle bin", "bin", "eliminar", "borrar",
        "suprimir", "papelera", "basura", "löschen", "papierkorb", "mülleimer",
    ]
    /// The ones that name a place or a thing: a link called so only opens it.
    static let placeWords = [
        "corbeille", "poubelle", "trash", "recycle bin", "bin", "papelera", "basura", "papierkorb", "mülleimer",
        "paiement", "payment", "virement", "pago", "transferencia", "zahlung", "überweisung",
    ]
    /// These, and the form words, pay only beside an amount.
    static let amountWords = ["régler", "transfer", "transférer", "transferir"]
    /// A shop's last button, that no word above names. Only a button's: a link or a menu called so opens the shop's page.
    static let orderWords = [
        "place your order", "place my order", "place the order", "order now", "submit order", "submit your order", "submit my order",
        "complete order", "complete your order", "complete my order", "confirm order", "confirm your order", "confirm my order",
        "passer commande", "passer ma commande", "passer votre commande", "finaliser la commande", "finaliser ma commande",
        "finaliser votre commande", "finaliser l'achat", "finaliser mon achat", "finaliser votre achat", "valider la commande",
        "valider ma commande", "valider votre commande", "confirmer la commande", "confirmer ma commande",
        "confirmer votre commande", "terminer la commande", "terminer ma commande", "realizar mi pedido", "realizar tu pedido",
        "realizar su pedido", "hacer el pedido", "hacer mi pedido", "tramitar el pedido", "tramitar mi pedido",
        "finalizar mi pedido", "finalizar tu pedido", "finalizar su pedido", "finalizar mi compra", "finalizar tu compra",
        "finalizar su compra", "confirmar pedido", "confirmar el pedido", "confirmar mi pedido", "confirmar compra",
        "confirmar la compra", "confirmar mi compra", "completar pedido", "completar el pedido", "completar mi pedido",
        "completar compra", "completar la compra", "pedir ahora", "pide ahora", "compra ahora", "bestellung abschicken",
        "bestellung absenden", "bestellung senden", "bestellung bestätigen", "kauf bestätigen", "einkauf abschließen",
        "bestellvorgang abschließen",
    ]
    /// The bin, by its whole name: where something let go on it is deleted.
    static let binNames = [
        "corbeille", "poubelle", "éléments supprimés", "messages supprimés", "suppressions récentes", "trash", "bin", "recycle bin",
        "deleted items", "deleted messages", "recently deleted", "papelera", "papelera de reciclaje", "basura",
        "elementos eliminados", "mensajes eliminados", "eliminado", "papierkorb", "mülleimer", "gelöschte elemente",
        "gelöschte objekte", "zuletzt gelöscht",
    ]
    static let totalWords = ["total", "montant", "à payer", "amount", "due", "importe", "a pagar", "gesamt", "summe",
                             "betrag", "zu zahlen"]
    /// These, and the form words: the first word of a dialog's button that only agrees; the dialog's own text says to what.
    static let answerWords = ["ok", "okay", "oui", "yes", "sí", "ja", "continuer", "continue", "continuar", "aceptar", "weiter",
                              "fortfahren", "proceed"]
    static let noWords = ["annuler", "non", "cancel", "no", "cancelar", "abbrechen", "nein"]
    /// With the words above, all that a button can say without naming what it is about (« Supprimer le fichier »).
    static let littleWords = [
        "le", "la", "les", "l", "un", "une", "des", "de", "du", "a", "au", "aux", "dans", "vers", "ce", "cet", "cette", "ces", "mettre",
        "déplacer", "jeter", "maintenant", "définitivement", "fichier", "fichiers", "élément", "éléments", "message", "messages", "mail",
        "mails", "conversation", "sélection", "the", "this", "these", "it", "to", "in", "into", "move", "now", "permanently", "file",
        "files", "item", "items", "email", "emails", "selected", "el", "los", "las", "al", "este", "esta", "mover", "tirar", "ahora",
        "definitivamente", "archivo", "archivos", "elemento", "elementos", "mensaje", "correo", "den", "die", "das", "der", "diese",
        "verschieben", "jetzt", "endgültig", "datei", "dateien", "element", "elemente", "nachricht",
    ]
    static let deleteKeys: Set<String> = [
        "cmd+delete", "cmd+backspace", "alt+cmd+delete", "alt+cmd+backspace", "ctrl+delete", "alt+ctrl+delete", "shift+delete", "ctrl+d",
    ]
    /// In a browser or a text these take a word out, or keep a page.
    static let textKeys: Set<String> = ["cmd+delete", "cmd+backspace", "ctrl+delete", "ctrl+d"]

    private static let deletes = "(?<![a-z])(?:delet|remov|eras|trash|recycle bin|supprim|effac|corbeille|poubelle|elimin|borr(?!ador|ow)|suprim"
        + "|papelera|basura|losch|gelosch|entfern|papierkorb|mulleimer)"
    private static let pays = "(?<![a-z])(?:pay|buy|purchas|order|checkout|transfer|paie|achet|achat|commande|virement|compra|pagar|pago"
        + "|bezahl|zahlung|kauf|bestell|uberweis)"
    /// "Are you sure…", in any window. « Sur » alone is also "on".
    private static let sure = "etes[- ]vous (?:bien )?(?:sur|certain)|es[- ]tu (?:bien )?(?:sur|certain)|vraiment|are you sure|really want"
        + "|segur[oa] que|esta[s]? segur|realmente|sicher|wirklich"
    private static let money = "(?:€|\\$|£|¥|(?<![a-z])(?:eur|usd|gbp|chf|euros?|dollars?)(?![a-z]))"
    private static let pressed: Set<String> = ["bouton", "menu", "image", "contrôle", ""]   // "": a control with no name of its own
    private static let smallWindow = 20   // controls: a dialog, not the app's own window

    private static func found(_ pattern: String, in text: String) -> Bool { text.range(of: pattern, options: .regularExpression) != nil }

    private static func plain(_ text: String) -> String {
        fold(text).replacingOccurrences(of: "[^a-z0-9]+", with: " ", options: .regularExpression).trimmingCharacters(in: .whitespaces)
    }

    /// Without the words that only look like a button's (SafetyGuard.harmless); folded.
    static func said(_ label: String) -> String {
        fold(label).replacingOccurrences(of: SafetyGuard.harmless, with: "", options: .regularExpression)
    }

    static func holds(_ text: String, _ word: String) -> Bool {
        let word = fold(word)
        return !word.isEmpty && found("(?<![a-z0-9])\(NSRegularExpression.escapedPattern(for: word))(?![a-z0-9])", in: fold(text))
    }

    /// "delete" or "pay" when a word of the four languages says so, else "".
    static func declared(_ word: String) -> String {
        let said = fold(word)
        return found(deletes, in: said) ? "delete" : found(pays, in: said) ? "pay" : ""
    }

    /// The sums of money a text holds: « 1 234,50 € » is 1234.5.
    static func amounts(_ text: String) -> Set<Double> {
        let text = fold(text)
        guard let regex = try? NSRegularExpression(pattern: "\(money)\\s?(\\d[\\d\\s.,']*)|(\\d[\\d\\s.,']*)\(money)") else { return [] }
        return Set(regex.matches(in: text, range: NSRange(text.startIndex..., in: text)).compactMap { match in
            guard let range = Range(match.range(at: 1), in: text) ?? Range(match.range(at: 2), in: text) else { return nil }
            var digits = text[range].replacingOccurrences(of: "[\\s']", with: "", options: .regularExpression)
            while let last = digits.last, ".,".contains(last) { digits.removeLast() }
            let cents = digits.range(of: "[.,]\\d{1,2}$", options: .regularExpression)
            let whole = digits[..<(cents?.lowerBound ?? digits.endIndex)].filter(\.isNumber)
            return Double("\(whole.isEmpty ? "0" : whole).\(cents.map { String(digits[$0].dropFirst()) } ?? "0")")
        })
    }

    private static let spoken = (payWords + deleteWords + amountWords + formWords + answerWords).map(plain).sorted { $0.count > $1.count }
    private static let little = Set(littleWords.map(plain))

    /// A button's name says what it is about (« Supprimer Rapport.pdf »), or only what it does (« Supprimer le fichier »).
    static func namesAThing(_ label: String) -> Bool {
        if !amounts(label).isEmpty { return true }
        var text = " \(plain(label)) "
        for word in spoken { text = text.replacingOccurrences(of: " \(word) ", with: "  ") }
        return text.split(separator: " ").contains { $0.count > 1 && !$0.allSatisfy(\.isNumber) && !little.contains(String($0)) }
    }

    /// A control of this kind, called so, does one of these: a button does, a row or a text mostly speaks of it.
    private static func does(_ control: Named, _ words: [String]) -> Bool {
        let text = said(control.name)
        if pressed.contains(control.kind) { return words.contains { holds(text, $0) } }
        let verbs = words.filter { !placeWords.contains($0) }.map(plain)
        if control.kind == "lien" { return verbs.contains { "\(plain(text)) ".hasPrefix($0 + " ") } }
        return ["ligne", "texte"].contains(control.kind) && verbs.contains(plain(text))
    }

    private static func orders(_ control: Named) -> Bool {
        ["bouton", "contrôle", ""].contains(control.kind) && does(control, orderWords)
    }

    private static let bins = Set(binNames.map(fold))

    /// « Corbeille », « Corbeille, 12 messages », "Trash (3)"; not « Corbeille.txt ».
    static func isBin(_ name: String) -> Bool {
        let name = fold(name).trimmingCharacters(in: .whitespacesAndNewlines)
        let end = name.range(of: "\\s*[,(\\[–—]|\\s+-\\s|\\s+\\d", options: .regularExpression)?.lowerBound ?? name.endIndex
        return bins.contains(String(name[..<end]))
    }

    /// A page that shows a sum to pay.
    static func totals(_ window: [Named], title: String) -> Bool {
        let texts = [title] + window.map(\.name)
        return texts.contains { !amounts($0).isEmpty } && texts.contains { text in totalWords.contains { holds(text, $0) } }
    }

    /// The button of a page that pays an amount, if there is one: Return in a field could be that button.
    static func paysHere(_ window: [Named], title: String) -> String? {
        let total = totals(window, title: title)
        return window.first {
            $0.kind == "bouton" && (total || !amounts($0.name).isEmpty) && does($0, payWords + amountWords + formWords + orderWords)
        }?.name
    }

    /// What the dialog in front asks to agree to: "delete" or "pay", and its words; or nothing.
    static func dialogAsks(_ window: [Named], title: String = "", web: Bool = false) -> (kind: String, words: String) {
        let said = [title] + window.filter { ["texte", "contrôle", "image"].contains($0.kind) }.map(\.name)
        for text in said where found(sure, in: fold(text)) {
            let kind = declared(text)
            if !kind.isEmpty { return (kind, text) }
        }
        // A small window with a way out: a page, or an app's own window, only speaks of deleting.
        let ways = Set(noWords.map(plain))
        if !web, window.count <= smallWindow, window.contains(where: { ways.contains(plain($0.name)) }) {
            for text in said {
                let kind = declared(text)
                if kind == "delete" || kind == "pay" && !amounts(text).isEmpty { return (kind, text) }
            }
        }
        return ("", "")
    }

    /// "pay" or "delete" when the user has to say yes first, "" when it runs or its few seconds are enough. `names`: the
    /// control acted on, and what the model calls it; `waits`: it already waits for a countdown; `typing`: a text has the keyboard.
    static func needs(_ names: [Named], waits: Bool, intent: String = "none", keys: String = "", front: () -> Front = { Front() },
                      web: Bool = false, typing: Bool = false) -> String {
        let answers = Set((answerWords + formWords).map(plain))
        let agrees = ["return", "space"].contains(keys)
            || names.contains { $0.kind != "champ" && answers.contains(String(plain($0.name).prefix { $0 != " " })) }
        if agrees {
            let seen = front(), asked = dialogAsks(seen.window, title: seen.title, web: web).kind
            if !asked.isEmpty { return asked }
        }
        if names.contains(where: orders) { return "pay" }
        guard waits else { return "" }
        if deleteKeys.contains(keys), !(textKeys.contains(keys) && (web || typing)) { return "delete" }
        if names.contains(where: { does($0, deleteWords) }) { return "delete" }
        if names.contains(where: { does($0, payWords) }) { return "pay" }
        let formed = names.filter { does($0, amountWords + formWords) }.map(\.name)
        if !formed.isEmpty {
            if formed.contains(where: { !amounts($0).isEmpty }) { return "pay" }
            let seen = front(), texts = [seen.title] + seen.window.map(\.name)
            if texts.contains(where: { !amounts($0).isEmpty }), texts.contains(where: { text in totalWords.contains { holds(text, $0) } }) { return "pay" }
        }
        return ["pay", "delete"].contains(intent) ? intent : ""
    }

    static func short(_ text: String) -> String {
        let text = String(text.map { "«»".contains($0) ? "\"" : $0 }).split(whereSeparator: \.isWhitespace).joined(separator: " ")
        return text.count <= 40 ? text : text.prefix(39).trimmingCharacters(in: .whitespaces) + "…"
    }

    /// The question, short and naming the thing, and the control's own name when the question does not hold it. `under`: what the
    /// step acts on; `called`: the model's word for it; `keys`: as shown; `typed`: the text about to be written; `about`: what the model says it is about.
    static func question(_ needs: String, under: [Named], called: String = "", keys: String = "", typed: String = "", about: String = "",
                         front: Front = Front(), web: Bool = false) -> (text: String, control: String) {
        let target = under.first { Consent.needs([$0], waits: true) == needs } ?? under.first
        let name = short(keys.isEmpty ? target?.name ?? called : keys)
        // An amount of the model's that the screen does not show is not said.
        let shown = ([front.title] + front.window.map(\.name) + under.map(\.name)).reduce(into: Set<Double>()) { $0.formUnion(amounts($1)) }
        let about = amounts(about).isSubset(of: shown) ? short(about) : ""
        func ask(_ thing: String) -> String { needs == "delete" ? L("Je supprime « %@ » ?", thing) : L("Je paie « %@ » ?", thing) }
        if !typed.isEmpty {
            return needs == "delete" ? (ask(about.isEmpty ? short(typed) : about), "")
                : (about.isEmpty ? L("Je lance le paiement ?") : ask(about), short(typed))
        }
        if keys.isEmpty, namesAThing(name) {   // the control's own words before the model's
            let row = needs == "delete" && target.map { !["bouton", "lien", "menu"].contains($0.kind) } == true
                && !deleteWords.contains { holds(name, $0) }
            return (row ? ask(name) : L("Je clique sur « %@ » ?", name), "")
        }
        let dialog = short(dialogAsks(front.window, title: front.title, web: web).words)
        if !about.isEmpty { return (ask(about), dialog.isEmpty ? name : dialog) }
        if needs == "pay" { return (L("Je lance le paiement ?"), dialog.isEmpty ? name : dialog) }
        return (keys.isEmpty ? L("Je clique sur « %@ » ?", name.isEmpty ? "?" : name) : L("J'appuie sur %@ pour supprimer ?", keys), dialog)
    }

    // MARK: After the yes

    /// A clock, a percentage, a duration or a counter in brackets moves by itself.
    static func still(_ text: String) -> String {
        text.replacingOccurrences(of: "(?i)\\(\\d+\\)|\\d+\\s?%|\\b\\d{1,2}\\s?[:h]\\s?\\d{2}(?::\\d{2})?\\b|\\b\\d+\\s?(?:s|sec|min|mn|h|hours?|heures?|horas?|std)\\b",
                                  with: "", options: .regularExpression).trimmingCharacters(in: .whitespaces)
    }

    /// The names on a control's line: what tells one « Supprimer » of a list from the next.
    private static func beside(_ control: ScreenControl, in front: Front) -> [String] {
        let reach = max(8, control.frame.height / 2)
        return front.controls.filter { abs($0.center.y - control.center.y) <= reach }.map(\.label).sorted()
    }

    /// What the user said yes to is still there. `target`: the control, none for keys or a bare point; `touched`: they clicked or
    /// typed somewhere meanwhile. The control as it is now, if there is one.
    static func same(_ target: ScreenControl?, before: Front, now: Front, touched: Bool = false) -> (yes: Bool, control: ScreenControl?) {
        guard now.app == before.app, now.under.map(\.name) == before.under.map(\.name) || target != nil else { return (false, nil) }
        var here: ScreenControl?
        if let target {
            let named = [before, now].map { front in front.controls.filter { $0.role == target.role && $0.label == target.label } }
            let reach = max(8, target.frame.height / 2)
            let near = named[1].filter { abs($0.center.x - target.center.x) <= reach && abs($0.center.y - target.center.y) <= reach }
            guard named[0].count == named[1].count, near.count == 1, beside(target, in: before) == beside(near[0], in: now) else { return (false, nil) }
            here = near[0]
        }
        // Keys, a click on nothing known, a button that names no thing: they act on what the window shows selected.
        if (target.map { [$0.label] } ?? before.under.map(\.name)).contains(where: namesAThing) { return (true, here) }
        let all = { (front: Front) in front.controls.map { still($0.label) }.sorted() }
        return (!touched && still(before.title) == still(now.title) && all(before) == all(now), here)
    }

    /// A button with no readable name, where a button is expected: `roles`, from the control up to its window. In a page, a
    /// drawing or a game, what is under a point is often read badly: nothing waits there.
    static func namelessButton(_ roles: [String]) -> Bool {
        guard let own = roles.first, ["bouton", "menu", "image"].contains(ElementMap.kind(own)), !roles.contains("AXWebArea") else { return false }
        return roles.dropFirst().contains { ["AXToolbar", "AXSheet", "AXDialog", "AXSystemDialog", "AXMenu"].contains($0) }
    }
}

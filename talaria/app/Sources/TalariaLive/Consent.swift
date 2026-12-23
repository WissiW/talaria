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

    /// What a drag from this point takes: the name of the smallest control there ("" when nothing tells), and where all of that name
    /// are; with no name, everything.
    func taken(from point: CGPoint?) -> (name: String, places: [CGRect]) {
        let there = controls.filter { control in !["", ElementMap.unnamed].contains(control.label) && point.map(control.frame.contains) ?? false }
        let name = there.min { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }?.label ?? under.first { !$0.name.isEmpty }?.name ?? ""
        return (name, controls.filter { name.isEmpty || $0.label == name }.map(\.frame))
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
        "avec", "pour", "sur", "with", "from", "for", "of", "on", "con", "para", "por", "mit", "von", "für",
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
        + "|segur[oa] que|esta[s]? segur|realmente|sind sie sicher|bist du sicher|wirklich"
    /// Nothing brings it back.
    private static let forGood = "definitivement|irreversible|permanent|(?:can ?not|can't) be undone|definitivamente|no se puede deshacer"
        + "|endgultig|unwiderruflich|nicht (?:mehr )?ruckgangig"
    private static let money = "(?:€|\\$|£|¥|(?<![a-z])(?:eur|usd|gbp|chf|euros?|dollars?)(?![a-z]))"
    /// What tells one thing from the next in a button's name: a file with its extension, a name in quotes.
    private static let oneThing = "(?i)\\w\\.(?=[a-z0-9]*[a-z])[a-z0-9]{2,5}(?![a-z0-9])|[\"“„«][^\"“”„«»]{2,}[\"“”»]"
    private static let pressed: Set<String> = ["bouton", "menu", "image", "contrôle", ""]   // "": a control with no name of its own
    private static let smallWindow = 20   // controls: a dialog, not the app's own window
    private static let dialogReach = 6    // controls: how far a dialog's buttons stand from its words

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
    static func amounts(_ text: String) -> Set<Double> { sums("\(money)\\s?(\\d[\\d\\s.,']*)|(\\d[\\d\\s.,']*)\(money)", in: text) }

    private static func sums(_ pattern: String, in text: String) -> Set<Double> {
        let text = fold(text)
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [] }
        return Set(regex.matches(in: text, range: NSRange(text.startIndex..., in: text)).compactMap { match in
            guard let range = (0..<match.numberOfRanges).reversed().lazy.compactMap({ Range(match.range(at: $0), in: text) }).first else { return nil }
            var digits = text[range].replacingOccurrences(of: "[\\s']", with: "", options: .regularExpression)
            while let last = digits.last, ".,".contains(last) { digits.removeLast() }
            let cents = digits.range(of: "[.,]\\d{1,2}$", options: .regularExpression)
            let whole = digits[..<(cents?.lowerBound ?? digits.endIndex)].filter(\.isNumber)
            return Double("\(whole.isEmpty ? "0" : whole).\(cents.map { String(digits[$0].dropFirst()) } ?? "0")")
        })
    }

    private static let spoken = (payWords + deleteWords + amountWords + formWords + answerWords).map(plain).sorted { $0.count > $1.count }
    private static let little = Set(littleWords.map(plain))

    /// The model's words can be in the question: they hold no amount that the screen does not show. For a payment, no other
    /// number either, and it is the total when the screen has one.
    static func maySay(_ about: String, _ needs: String, _ texts: [String]) -> Bool {
        let shown = Set(texts.flatMap(amounts))
        guard needs == "pay" else { return amounts(about).isSubset(of: shown) }
        let total = texts.filter { text in totalWords.contains { holds(text, $0) } }.flatMap(amounts).max()
        return sums("\\d[\\d\\s.,']*", in: about).isSubset(of: total.map { [$0] } ?? shown)
    }

    /// The words of a name that say what it is about, without the verbs and the little words.
    static func things(_ label: String) -> Set<String> {
        var text = " \(plain(label)) "
        for word in spoken { text = text.replacingOccurrences(of: " \(word) ", with: "  ") }
        return Set(text.split(separator: " ").map(String.init).filter { $0.count > 1 && !$0.allSatisfy(\.isNumber) && !little.contains($0) })
    }

    /// A button's name says what it is about (« Supprimer la photo »), or only what it does (« Supprimer le fichier »).
    static func namesAThing(_ label: String) -> Bool { !amounts(label).isEmpty || !things(label).isEmpty }

    /// A name that no other thing has: an amount, a file, a name in quotes. « Supprimer la photo » is the same on the next photo.
    static func identifies(_ label: String) -> Bool { !amounts(label).isEmpty || found(oneThing, in: label) }

    /// The button's own words tell the user as much as the model's.
    private static func saysEnough(_ label: String, _ about: String) -> Bool {
        identifies(label) || found("\\b(?:tout|tous|toutes|all|everything|todos?|todas|alles?)\\b", in: plain(label)) || things(about).isSubset(of: things(label))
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
        let ways = Set(noWords.map(plain)), texts = ["texte", "contrôle", "image"]
        let refuses = { (control: Named) in ways.contains(plain(control.name)) }
        if !web, window.count <= smallWindow {
            let wayOut = window.contains(where: refuses)
            for text in [title] + window.filter({ texts.contains($0.kind) }).map(\.name) {
                let kind = declared(text)
                if kind == "delete" || kind == "pay" && !amounts(text).isEmpty, wayOut || found(sure, in: fold(text)) { return (kind, text) }
            }
            return ("", "")
        }
        // A page, or an app's own window, mostly speaks of deleting: only a question, or a warning, with its two buttons beside it.
        for (place, control) in window.enumerated() where texts.contains(control.kind) && declared(control.name) == "delete" {
            let near = window[max(0, place - dialogReach)..<min(window.count, place + dialogReach + 1)]
            if control.name.trimmingCharacters(in: .whitespaces).hasSuffix("?") || near.contains(where: { found(forGood, in: fold($0.name)) }),
               near.contains(where: refuses),
               near.contains(where: { $0.name != control.name && (agrees($0) || pressed.contains($0.kind) && does($0, deleteWords)) }) {
                return ("delete", control.name)
            }
        }
        return ("", "")
    }

    private static let answers = Set((answerWords + formWords).map(plain))
    /// Its first word only agrees (« OK », « Continuer »).
    private static func agrees(_ control: Named) -> Bool { control.kind != "champ" && answers.contains(String(plain(control.name).prefix { $0 != " " })) }

    /// "pay" or "delete" when the user has to say yes first, "" when it runs or its few seconds are enough. `names`: the
    /// control acted on, and what the model calls it; `waits`: it already waits for a countdown; `typing`: a text has the keyboard.
    static func needs(_ names: [Named], waits: Bool, intent: String = "none", keys: String = "", front: () -> Front = { Front() },
                      web: Bool = false, typing: Bool = false) -> String {
        if names.contains(where: orders) { return "pay" }   // whatever else the page asks
        if ["return", "space"].contains(keys) || names.contains(where: agrees) {
            let seen = front(), asked = dialogAsks(seen.window, title: seen.title, web: web).kind
            if !asked.isEmpty { return asked }
        }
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
        let about = maySay(about, needs, [front.title] + front.window.map(\.name) + under.map(\.name)) ? short(about) : ""
        func ask(_ thing: String) -> String { needs == "delete" ? L("Je supprime « %@ » ?", thing) : L("Je paie « %@ » ?", thing) }
        if !typed.isEmpty {
            return needs == "delete" ? (ask(about.isEmpty ? short(typed) : about), "")
                : (about.isEmpty ? L("Je lance le paiement ?") : ask(about), short(typed))
        }
        if keys.isEmpty, namesAThing(name), saysEnough(name, about) {   // the control's own words before the model's
            let row = needs == "delete" && target.map { !["bouton", "lien", "menu"].contains($0.kind) } == true
                && !deleteWords.contains { holds(name, $0) }
            return (row ? ask(name) : L("Je clique sur « %@ » ?", name), "")
        }
        let asked = dialogAsks(front.window, title: front.title, web: web), dialog = asked.kind == needs ? short(asked.words) : ""
        if !about.isEmpty { return (ask(about), dialog.isEmpty ? name : dialog) }
        if needs == "pay" { return (L("Je lance le paiement ?"), dialog.isEmpty ? name : dialog) }
        return keys.isEmpty ? (L("Je clique sur « %@ » ?", name.isEmpty ? "?" : name), dialog)
            : (L("Je supprime ce qui est sélectionné ?"), dialog.isEmpty ? name : dialog)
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

    /// Something with a name is elsewhere by now, or the line at this height no longer holds what it did: what was aimed at by its
    /// place may be another row. What comes, goes or counts beside it is no move.
    static func shifted(_ before: [ScreenControl], _ now: [ScreenControl], at y: CGFloat) -> Bool {
        let places = { (list: [ScreenControl]) in   // names are cut in the list the brain was sent
            Dictionary(grouping: list) { $0.label == ElementMap.unnamed ? "" : still(String($0.label.prefix(48))) }.mapValues { $0.map(\.frame) }
        }
        let was = places(before), there = places(now)
        func gone(_ frame: CGRect, _ places: [CGRect]) -> Bool { !places.contains { abs($0.minX - frame.minX) <= 8 && abs($0.minY - frame.minY) <= 8 } }
        return was.contains { name, frames in
            let here = there[name] ?? []
            return frames.contains { gone($0, here) && ($0.minY <= y && y <= $0.maxY || !name.isEmpty && here.contains { gone($0, frames) }) }
        }
    }

    /// The question would name one row and its yes take another: things moved since the brain aimed at this place of its list, or at this
    /// one of several « Supprimer »; or it only gave their name. Then the one whose line holds what the question names is meant.
    static func meant(_ target: ScreenControl?, from aim: CGPoint?, in list: [ScreenControl], now: Front, about: String) -> (yes: Bool, control: ScreenControl?) {
        let moved = aim.map { shifted(list, now.controls, at: $0.y) }
        guard let target else { return (moved != true, nil) }
        let several = { (controls: [ScreenControl]) in controls.filter { $0.role == target.role && $0.label.prefix(48) == target.label.prefix(48) } }
        if moved == false || max(several(list).count, several(now.controls).count) < 2 { return (true, target) }
        let wanted = things(about)
        let told = several(now.controls).filter { !wanted.isEmpty && wanted.isSubset(of: things(beside($0, in: now).joined(separator: " "))) }
        return (told.count == 1, told.first)
    }

    /// What the user's hand did while the question was up: nothing, scrolled to see, or clicked or typed somewhere.
    enum Hand { case away, scrolled, used }

    /// What the user said yes to is still there. `target`: the control, none for keys or a bare point; `about`: what the model says
    /// it is about. The control as it is now, if there is one.
    static func same(_ target: ScreenControl?, before: Front, now: Front, hand: Hand = .away, about: String = "") -> (yes: Bool, control: ScreenControl?) {
        guard now.app == before.app, now.under.map(\.name) == before.under.map(\.name) || target != nil else { return (false, nil) }
        var here: ScreenControl?
        if let target {
            let named = [before, now].map { front in front.controls.filter { $0.role == target.role && $0.label == target.label } }
            let reach = max(8, target.frame.height / 2)
            let near = named[1].filter { abs($0.center.x - target.center.x) <= reach && abs($0.center.y - target.center.y) <= reach }
            guard named[0].count == named[1].count, near.count == 1, beside(target, in: before) == beside(near[0], in: now) else { return (false, nil) }
            if named[1].count > 1, shifted(before.controls, now.controls, at: target.center.y) { return (false, nil) }
            here = near[0]
        }
        // Keys, a click on nothing known, « Supprimer la photo »: they act on what the window shows.
        if (target.map { [$0.label] } ?? before.under.map(\.name)).contains(where: identifies) { return (true, here) }
        return (hand != .used && sameWindow(before, now, about: about, scrolled: hand == .scrolled), here)
    }

    /// The title, the rows, the fields, the boxes, the amounts and what names the thing: the rest comes and goes (a notice,
    /// « écrit… »). With nothing on the screen to tell the thing by, all of it has to be the same. Rows also scroll.
    private static func sameWindow(_ before: Front, _ now: Front, about: String, scrolled: Bool) -> Bool {
        let wanted = things(about), kind = { (control: ScreenControl) in ElementMap.kind(control.role) }
        let loose = { (front: Front) in front.controls.filter { !["bouton", "lien", "menu"].contains(kind($0)) } }
        let known = !wanted.isEmpty && wanted.isSubset(of: things(([before.title] + loose(before).map(\.label)).joined(separator: " ")))
        func told(_ front: Front) -> [String] {
            (known ? loose(front) : front.controls).filter {
                !known || !scrolled && ["ligne", "champ", "case", "onglet"].contains(kind($0)) || !amounts($0.label).isEmpty || !wanted.isDisjoint(with: things($0.label))
            }.map { still($0.label) }.sorted()
        }
        return still(before.title) == still(now.title) && told(before) == told(now)
    }

    /// A button with no readable name, where a button is expected: `roles`, from the control up to its window. In a page, a
    /// drawing or a game, what is under a point is often read badly: nothing waits there.
    static func namelessButton(_ roles: [String]) -> Bool {
        guard let own = roles.first, ["bouton", "menu", "image"].contains(ElementMap.kind(own)), !roles.contains("AXWebArea") else { return false }
        return roles.dropFirst().contains { ["AXToolbar", "AXSheet", "AXDialog", "AXSystemDialog", "AXMenu"].contains($0) }
    }
}

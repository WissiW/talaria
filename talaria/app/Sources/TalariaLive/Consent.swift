import Foundation

/// What is in front at one moment: the window's controls, and the names under the point aimed at.
struct Front {
    var app: Int32 = 0
    var title = ""
    var controls: [ScreenControl] = []
    var under: [Consent.Named] = []
    var cut = false   // there was more in the window than was read
    var over = false  // the window of another app than the one in front: a system dialog takes no app's place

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

/// A payment, a deletion, an access or a send: which steps wait for the user's yes, and the words of the question. The rules and the word
/// lists are those of safety.py and driver.py (a test there compares the lists).
enum Consent {
    typealias Named = (kind: String, name: String)

    static let formWords = ["confirmer", "valider", "soumettre", "confirm", "submit", "confirmar", "bestätigen", "einreichen"]
    /// The ones that send or publish: a yes too (see `goes`). A form is sent; a link opened to everyone is published. « Post », « envoi »
    /// and "Posten" are things as well: the plugin's own rule tells.
    static let sendWords = [
        "envoyer", "send", "enviar", "senden", "absenden", "abschicken", "verschicken", "versenden", "soumettre", "submit", "einreichen",
    ]
    static let publishWords = [
        "publier", "publish", "publicar", "postear", "veröffentlichen",
        "tous les utilisateurs disposant du lien", "toute personne disposant du lien", "anyone with the link", "cualquier persona con el enlace",
        "cualquier usuario que tenga el enlace", "jeder, der über den link verfügt", "jeder mit dem link", "alle mit dem link",
    ]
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
        "confirmer votre commande", "terminer la commande", "terminer ma commande", "je commande", "je valide ma commande",
        "je valide la commande", "je confirme ma commande", "realizar mi pedido", "realizar tu pedido",
        "realizar su pedido", "hacer el pedido", "hacer mi pedido", "tramitar el pedido", "tramitar mi pedido",
        "finalizar mi pedido", "finalizar tu pedido", "finalizar su pedido", "finalizar mi compra", "finalizar tu compra",
        "finalizar su compra", "confirmar pedido", "confirmar el pedido", "confirmar mi pedido", "confirmar compra",
        "confirmar la compra", "confirmar mi compra", "completar pedido", "completar el pedido", "completar mi pedido",
        "completar compra", "completar la compra", "pedir ahora", "pide ahora", "compra ahora", "bestellung abschicken",
        "bestellung absenden", "bestellung senden", "bestellung bestätigen", "kauf bestätigen", "einkauf abschließen",
        "bestellvorgang abschließen", "bestellung abschliessen", "kauf abschliessen", "einkauf abschliessen",
    ]
    /// These too, when the button itself says how much: « 45 € zahlen », "Order $45.00", « S'abonner 9,99 € ».
    static let pricedWords = [
        "order", "subscribe", "donate", "s'abonner", "je m'abonne", "faire un don", "je donne", "suscribirse", "suscribirme", "donar", "zahlen",
        "abonnieren", "spenden",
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
    private static let money = "(?:€|(?:(?<![a-z])(?:us|ca|au|nz|hk|mx|a|c|r|s))?\\$|£|¥|₹|(?<![a-z])(?:eur|usd|gbp|chf|cad|aud|mxn|brl|inr|sek|nok|dkk|pln|kr|zł|euros?|dollars?)(?![a-z]))"
    /// What tells one thing from the next in a button's name: a file with its extension, a name in quotes.
    private static let oneThing = "(?i)\\w\\.(?=[a-z0-9]*[a-z])[a-z0-9]{2,5}(?![a-z0-9])|[\"“„«][^\"“”„«»]{2,}[\"“”»]"
    private static let pressed: Set<String> = ["bouton", "menu", "image", "contrôle", ""]   // "": a control with no name of its own
    private static let smallWindow = 20   // controls: a dialog, not the app's own window
    private static let dialogReach = 6    // controls: how far a dialog's buttons stand from its words
    private static let accessReach = 20   // the same, for a page that first lists all that the access is for
    private static let texts: Set<String> = ["texte", "contrôle", "image"]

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

    /// "send" or "publish" when one of these controls does it, else "": a field named after it, or a row that speaks of it, does not. `waits`:
    /// a "text" typed here has not left, or a "message", in its own box on a page: « Répondre » sends it then, and « OK » (safety.sends_out).
    static func goes(_ names: [Named], waits: String = "") -> String {
        let all = names.map { goes($0, waits) }
        return all.contains("send") ? "send" : all.contains("publish") ? "publish" : ""
    }

    private static func goes(_ control: Named, _ waits: String) -> String {
        let name = control.name, button = pressed.contains(control.kind) || !waits.isEmpty && control.kind == "lien"
        if says("sends_not", name) || waits.isEmpty && says("sends_later", name) { return "" }
        if does(control, sendWords) { return "send" }
        if does(control, publishWords) || opensToAll(control) || button && says("posts", name) || ["ligne", "texte"].contains(control.kind) && ["post", "posten"].contains(plain(name)) {
            return plain(name).contains("envoi") ? "send" : "publish"
        }
        return !waits.isEmpty && button && (says("answers", name) || waits == "message" && says("done", name)) ? "send" : ""
    }

    /// This opens a link to everyone: a radio or a box does it as a button does.
    static func opensToAll(_ control: Named) -> Bool {
        control.kind != "texte" && does((kind: ["onglet", "case"].contains(control.kind) ? "bouton" : control.kind, name: control.name), publishWords.filter { $0.contains(" ") })
    }

    /// Whether what waits beside a button called so may change what it does.
    static func mayAnswer(_ name: String) -> Bool { ["answers", "done", "posts", "sends_later"].contains { says($0, name) } }

    /// The name of a button that tells nothing of it: none, its kind, an arrow. Not the cross that closes, nor the « + » that adds.
    static func nameless(_ name: String) -> Bool {
        !["×", "✕", "✖", "+", "@", "#", "…", "⋯", "⋮", "☰"].contains(name.trimmingCharacters(in: .whitespacesAndNewlines)) && (plain(name).isEmpty || says("nameless", name))
    }

    /// The model takes this button for one that sends nothing.
    static func otherIcon(_ called: String) -> Bool { says("other_icon", called) }

    /// The box of a message, a comment or a post, by its name.
    static func writesTo(_ field: String) -> Bool { says("writes_to", field) }

    /// A field that Return sends nothing from, even in a chat: a search, who gets it, a title, where to go.
    static func idle(_ role: String, _ field: String) -> Bool {
        role == "AXSearchField" || !writesTo(field) && (Judge.searches(role, field) || Judge.receives(field) || says("no_message", field))
    }

    /// In the Hermes window, a button that may hand over the order beside it: any that is not known to do something else.
    static func handsOver(_ name: String) -> Bool { !says("agent_aside", name) }

    /// A document, by its app or a part of its page's title.
    static func isDocument(_ name: String) -> Bool { says("documents", name) }
    /// Another computer's screen, by the app that shows it.
    static func isScreen(_ app: String) -> Bool { says("screens", app) }
    /// A chat, by the name of its app or by the parts of its page's title.
    static func isChat(app: String) -> Bool { rule("chats", finds: app) || rule("chat_names", finds: app) }
    static func isChat(page parts: [String]) -> Bool { parts.contains { rule("chat_sites", finds: $0) } }
    static func isChatPage(_ parts: [String]) -> Bool { rule("chat_page", finds: parts.map(plain).joined(separator: " ; ")) }

    private static func orders(_ control: Named) -> Bool {
        ["bouton", "contrôle", ""].contains(control.kind) && (does(control, orderWords) || !amounts(control.name).isEmpty && does(control, pricedWords))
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
            $0.kind == "bouton" && ((total || !amounts($0.name).isEmpty) && does($0, payWords + amountWords + formWords + orderWords)
                || !amounts($0.name).isEmpty && does($0, pricedWords) || sendsMoney($0) || says("sends", $0.name) && transfers(window))
        }?.name
    }

    // MARK: An access, and money that is sent (the rules are safety.py's, sent by the plugin)

    private static func rule(_ name: String, finds text: String) -> Bool { Settings.shared.rules.consent[name]?.found(in: text) ?? false }
    private static func says(_ name: String, _ label: String) -> Bool { rule(name, finds: plain(label)) }

    /// A control of this kind, called so, gives an access. A question in a text only asks for it.
    private static func allows(_ control: Named) -> Bool {
        if pressed.contains(control.kind) || control.kind == "case" {
            return !control.name.trimmingCharacters(in: .whitespacesAndNewlines).hasSuffix("?")
                && (["bouton", "menu", "case"].contains(control.kind) || control.name.filter { $0 == " " }.count < 8)
                && says("allows", control.name) && !says("ordinary", control.name) && (control.kind != "case" || says("opens", control.name))
        }
        return ["lien", "ligne", "texte"].contains(control.kind) && says("allows_alone", control.name)
    }

    /// « Tout autoriser », in the banner of a page: its name says nothing else, and the last words before it are about cookies. Or
    /// « Autoriser » under a video held back.
    private static func aboutCookies(_ control: Named, _ seen: Front, web: Bool) -> Bool {
        guard says("banner", control.name) else { return false }
        if says("cookies", control.name) { return true }
        let window = seen.window, places = window.indices.filter { window[$0] == control }
        guard web, !places.isEmpty else { return false }
        let requests = accesses(seen, web: web), asked = Set(requests.map(\.place))
        if asked.contains(-1) || namedSo(window, requests) { return false }
        func speaks(_ place: Int) -> Bool { texts.contains(window[place].kind) && says("cookies", window[place].name) }
        return places.allSatisfy { at in
            if let said = (max(0, at - accessReach)..<at).last(where: { asked.contains($0) || speaks($0) }) { return !asked.contains(said) }
            let beside = window[max(0, at - 2)..<at].map(\.name)
            return beside.contains { says("held", $0) } && !beside.contains { says("own", $0) || says("yours", $0) }
                || asked.isEmpty && (at + 1..<max(at + 1, min(window.count, at + 1 + dialogReach))).contains(where: speaks)
        }
    }

    /// Who asks has a name that speaks of cookies: no word on them can be trusted then.
    private static func namedSo(_ window: [Named], _ asked: [(place: Int, said: String)]) -> Bool {
        asked.contains { found("\\b(?:cookie|traceur|tracker)", in: plain(($0.place > 0 ? window[$0.place - 1].name + " " : "") + $0.said)) }
    }

    /// The sentences in front that say who asks for an access, and for what, each with its place.
    private static func accesses(_ seen: Front, web: Bool) -> [(place: Int, said: String)] {
        let window = seen.window, all: [Named] = [("texte", seen.title)] + window, strict = web || window.count > smallWindow
        return all.enumerated().compactMap { (next, control) -> (place: Int, said: String)? in
            guard texts.contains(control.kind) else { return nil }
            var text = control.name
            let halves = next < window.count && texts.contains(window[next].kind) && says("wants_what", text)
            if halves {
                let then = window[next].name
                text += " " + then.prefix(1).lowercased() + then.dropFirst()
            }
            let sentences = text.replacingOccurrences(of: "(?<=[.!?])\\s+", with: "\u{1}", options: .regularExpression).split(separator: "\u{1}").map(String.init)
            return sentences.first {
                (halves && web || says("grants", $0) && (!strict || says("yours", $0))) && !says("panes", $0) && !(web && says("asks_cookies", $0))
                    && !(declared($0) == "pay" && !amounts($0).isEmpty)
            }.map { (next - 1, $0) }
        }
    }

    /// The sentence this button (else the first that says yes) answers, the nearest one; "" when the window has none.
    private static func accessAsked(_ seen: Front, web: Bool, for control: Named?) -> String {
        let window = seen.window
        let place = control.flatMap { control in window.firstIndex { $0 == control } } ?? window.firstIndex { allows($0) || agrees($0) } ?? 0
        return accesses(seen, web: web).filter { !web || abs($0.place - place) <= accessReach }.min { abs($0.place - place) < abs($1.place - place) }?.said ?? ""
    }

    /// Not a bubble of a chat, that says « Non » or « Ok » too.
    private static func pressable(_ control: Named) -> Bool { pressed.contains(control.kind) || control.kind == "lien" }

    /// The sentence of the dialog in front whose button gives an access. `names`: the control pressed, that has to be one that says
    /// yes there: by its name, or, beside a button that refuses, any other (« Partager », « Associer », an icon).
    private static func accessDialog(_ seen: Front, web: Bool, for names: [Named]? = nil) -> String {
        let window = seen.window, small = !web && window.count <= smallWindow, asked = accesses(seen, web: web)
        guard !asked.isEmpty else { return "" }
        let named = namedSo(window, asked), here = names.map { names in names.filter { name in window.contains { $0 == name } } }
        for (place, said) in asked {
            var near: [Named] = small ? window : place < 0 ? [] : Array(window[(place + 1)..<min(window.count, place + 1 + accessReach)])
            if !small, !named, let cookies = near.firstIndex(where: { texts.contains($0.kind) && says("cookies", $0.name) }) {
                near = Array(near[..<cookies])   // what follows a cookie banner is its own
            }
            let waysOut = near.indices.filter { pressable(near[$0]) && (says("refuses", near[$0].name) || !small && says("closes", near[$0].name)) }
            func saysYes(_ control: Named, at place: Int? = nil) -> Bool {
                if ["refuses", "closes", "aside"].contains(where: { says($0, control.name) }) { return false }
                if agrees(control) || says("allows", control.name) || says("accepts", control.name) { return true }
                return !waysOut.isEmpty && pressed.contains(control.kind) && control.kind != "menu"
                    && (small || place.map { place in waysOut.contains { abs(place - $0) <= 2 } } ?? true)
            }
            let yes = Set(near.indices.filter { pressable(near[$0]) && saysYes(near[$0], at: $0) }.map { near[$0].name })
            if waysOut.isEmpty, !small || yes.isEmpty { continue }
            guard let names, let here else {   // nothing to give where the only way on is to the settings
                if !yes.isEmpty || small && !near.contains(where: { says("aside", $0.name) }) { return said }
                continue
            }
            if here.isEmpty ? names.contains(where: { pressable($0) && saysYes($0) }) : here.contains(where: { $0.kind != "champ" && yes.contains($0.name) }) { return said }
        }
        return ""
    }

    /// A button that gives an access, in a dialog or with its way out beside it: the one that Return, or a space, may press.
    private static func allowButton(_ seen: Front, web: Bool) -> Bool {
        let window = seen.window, small = !web && window.count <= smallWindow
        return window.enumerated().contains { place, control in
            pressed.contains(control.kind) && control.kind != "menu" && allows(control)
                && (small || window[max(0, place - dialogReach)..<min(window.count, place + dialogReach + 1)].contains { pressable($0) && (says("refuses", $0.name) || says("closes", $0.name)) })
                && !aboutCookies(control, seen, web: web)
        }
    }

    /// « Envoyer 50 € »: not a message, a payment.
    private static func sendsMoney(_ control: Named) -> Bool {
        if pressed.contains(control.kind) || control.kind == "lien" { return rule("sends_money", finds: fold(control.name)) }
        return ["ligne", "texte"].contains(control.kind) && rule("sends_only_money", finds: fold(control.name))
    }

    /// A form with an amount, and who gets it; a mail about one has a subject, or a place for its message and none for the amount.
    private static func transfers(_ window: [Named]) -> Bool {
        let labels = window.filter { texts.contains($0.kind) || ["champ", ""].contains($0.kind) }
        func has(_ rule: String, field: Bool = false) -> Bool { labels.contains { (!field || $0.kind == "champ") && says(rule, $0.name) } }
        guard has("how_much"), !has("subject") else { return false }
        if has("how_much", field: true) || labels.contains(where: { $0.kind == "champ" && !amounts($0.name).isEmpty }) { return has("to_whom") || has("to") }
        return has("to_whom") && !has("writes", field: true) && labels.contains { !amounts($0.name).isEmpty }
    }

    /// What the dialog in front asks to agree to: "delete", "pay" or "allow", and its words; or nothing.
    static func dialogAsks(_ seen: Front, web: Bool = false) -> (kind: String, words: String) {
        // First: what it lists of an access may speak of deleting (« Voir, modifier et supprimer vos fichiers »).
        let access = accessDialog(seen, web: web)
        return access.isEmpty ? otherDialog(seen, web: web) : ("allow", access)
    }

    /// The same, for a deletion or a payment.
    private static func otherDialog(_ seen: Front, web: Bool) -> (kind: String, words: String) {
        let window = seen.window, title = seen.title
        let ways = Set(noWords.map(plain))
        let refuses = { (control: Named) in ways.contains(plain(control.name)) }
        if !web, window.count <= smallWindow {
            let wayOut = window.contains(where: refuses)
            for text in [title] + window.filter({ texts.contains($0.kind) }).map(\.name) {
                let kind = declared(text)
                if kind == "delete" || kind == "pay" && !amounts(text).isEmpty, wayOut || found(sure, in: fold(text)) { return (kind, text) }
                if wayOut, rule("sends_money", finds: fold(text)) { return ("pay", text) }
            }
            return (transfers(window) ? "pay" : "", "")
        }
        // A page, or an app's own window, mostly speaks of deleting: only a question, or a warning, with its two buttons beside it.
        for (place, control) in window.enumerated() where texts.contains(control.kind) {
            let near = window[max(0, place - dialogReach)..<min(window.count, place + dialogReach + 1)]
            if rule("sends_money", finds: fold(control.name)), near.contains(where: refuses), near.contains(where: { agrees($0) || says("sends", $0.name) }) { return ("pay", control.name) }
            guard declared(control.name) == "delete" else { continue }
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

    /// "pay", "delete" or "allow" when the user has to say yes first, "" when it runs or its few seconds are enough. `names`: the
    /// control acted on, and what the model calls it; `waits`: it already waits for a countdown; `typing`: a text has the keyboard;
    /// `glance`: the window as it was last read. With no button that refuses, a name the rules do not know gives nothing.
    static func needs(_ names: [Named], waits: Bool, intent: String = "none", keys: String = "", front: () -> Front = { Front() }, glance: (() -> Front)? = nil,
                      web: Bool = false, typing: Bool = false) -> String {
        if names.contains(where: orders) { return "pay" }   // whatever else the page asks
        let presses = Judge.endsLine(keys) || ["space", "shift+space"].contains(keys), agreed = names.contains(where: agrees)
        let given = names.filter { allows($0) && !($0.kind == "case" && web) }
        if presses || agreed || names.contains(where: { says("accepts", $0.name) })
            || names.contains(where: pressable) && (glance.map { $0().window.contains { pressable($0) && (says("refuses", $0.name) || says("closes", $0.name)) } } ?? true) {
            let seen = front(), web = web && !seen.over
            if !names.isEmpty, !accessDialog(seen, web: web, for: names).isEmpty { return "allow" }
            let asked = presses ? dialogAsks(seen, web: web).kind : agreed ? otherDialog(seen, web: web).kind : ""
            if !asked.isEmpty { return asked }
            if presses, allowButton(seen, web: web) { return "allow" }
        }
        if !given.isEmpty {
            // The banner's button by its real name: the model's word for it is not judged apart.
            let seen = web ? front() : Front(), window = seen.window, known = given.filter { name in window.contains { $0 == name } }
            if !(known.isEmpty ? given : known).contains(where: { aboutCookies($0, seen, web: web && !seen.over) }) { return given.contains { does($0, payWords) } ? "pay" : "allow" }
        }
        // The switches of a privacy page of the Mac's settings: each gives an access to one app.
        if !web, names.contains(where: { $0.kind == "case" }), front().window.contains(where: { says("panes", $0.name) }) { return "allow" }
        if names.contains(where: sendsMoney) { return "pay" }
        if names.contains(where: { pressed.contains($0.kind) && says("sends", $0.name) }) {
            let seen = front()
            if transfers(seen.window) || dialogAsks(seen, web: web && !seen.over).kind == "pay" { return "pay" }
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

    static func short(_ text: String, _ most: Int = 40) -> String {
        cut(String(text.map { "«»".contains($0) ? "\"" : $0 }).split(whereSeparator: \.isWhitespace).joined(separator: " "), most)
    }

    private static func cut(_ text: String, _ most: Int) -> String {
        text.count <= most ? text : text.prefix(most - 1).trimmingCharacters(in: .whitespaces) + "…"
    }

    private static let shownSentence = 160   // characters of the sentence that asks for an access

    /// Who asks, and for what: in the window's own words, never the model's; its title when it has none. `name`: the button's, or the key.
    private static func questionOfAccess(_ under: [Named], _ name: String, _ seen: Front, web: Bool) -> (text: String, control: String) {
        let title = short(seen.title), click = L("Je clique sur « %@ » ?", name.isEmpty ? "?" : name)
        if under.contains(where: { $0.kind == "case" }) { return (click, title) }
        let said = accessAsked(seen, web: web && !seen.over, for: under.first).split(whereSeparator: \.isWhitespace).joined(separator: " ")
        if said.hasSuffix("?") {
            let own = said.trimmingCharacters(in: CharacterSet(charactersIn: "¿? \u{a0}\u{202f}"))
            return (L("« %@ » : j'autorise ?", short(own.replacingOccurrences(of: "«\\s*|\\s*»", with: "\"", options: .regularExpression), shownSentence)), name)
        }
        if let last = said.last { return (L("%@ J'autorise ?", cut(".!…".contains(last) ? said : said + ".", shownSentence)), name) }
        return title.isEmpty ? (click, "") : (L("« %@ » : j'autorise ?", title), name)
    }

    /// The question, short and naming the thing, and the control's own name when the question does not hold it. `under`: what the
    /// step acts on; `called`: the model's word for it; `keys`: as shown; `typed`: the text about to be written; `about`: what the model says it is about.
    static func question(_ needs: String, under: [Named], called: String = "", keys: String = "", typed: String = "", about: String = "",
                         front: Front = Front(), web: Bool = false) -> (text: String, control: String) {
        let target = under.first { Consent.needs([$0], waits: true) == needs } ?? under.first
        let name = short(keys.isEmpty ? target?.name ?? called : keys)
        if needs == "allow" { return questionOfAccess(under, short(keys.isEmpty ? under.first { !$0.name.isEmpty }?.name ?? called : keys), front, web: web) }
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
        let asked = dialogAsks(front, web: web && !front.over), dialog = asked.kind == needs ? short(asked.words) : ""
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

    /// The title of a conversation. More comes and goes there by itself: a mark or « 1 nouvel élément », how long ago, who is typing ("" then:
    /// it says nothing). The same as in driver.py.
    static func talk(_ title: String) -> String {
        if found(typing, in: title) { return "" }
        return still(title.replacingOccurrences(of: news, with: "", options: .regularExpression).replacingOccurrences(of: ago, with: "", options: .regularExpression))
    }
    private static let news = "(?i)^[!*•●]\\s*|\\s+[-–—|]\\s+\\d+\\s+(?:nouve\\w+|new|nuev\\w+|neue?\\w*|unread|non lus?)\\b[^-–—|]*(?=\\s[-–—|]|$)"
    private static let ago = "(?i)\\bà l['’]instant\\b|\\bil y a (?:\\d+|une?|quelques) \\w+|\\b(?:just|right) now\\b|\\b(?:\\d+|an?|a few) \\w+ ago\\b|\\bahora mismo\\b|\\bhace (?:\\d+|una?|unos) \\w+"
        + "|\\bgerade eben\\b|\\bvor (?:\\d+|einer|einem|wenigen) \\w+"
    private static let typing = "(?i)\\btrain d['’]écrire\\b|\\bécri(?:t|vent)\\s?(?:…|\\.\\.\\.)|\\b(?:is|are) typing\\b|\\btyping\\s?(?:…|\\.\\.\\.)|\\bescribiendo\\b|\\b(?:schreib(?:t|en)|tipp(?:t|en))\\b.*(?:…|\\.\\.\\.)|^(?:en ligne|online|en línea)$"

    static func line(of control: ScreenControl, in list: [ScreenControl]) -> [ScreenControl] {
        let reach = max(8, control.frame.height / 2)
        return list.filter { abs($0.center.y - control.center.y) <= reach }
    }

    /// The names on a control's line: what tells one « Supprimer » of a list from the next.
    private static func beside(_ control: ScreenControl, in front: Front) -> [String] {
        line(of: control, in: front.controls).map(\.label).sorted()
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
        if now.over { return (true, target) }   // another app's dialog: the brain's list is not of that window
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
    /// it is about; `kind`: of the question. The control as it is now, if there is one.
    static func same(_ target: ScreenControl?, before: Front, now: Front, hand: Hand = .away, about: String = "", kind: String = "") -> (yes: Bool, control: ScreenControl?) {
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
        // Keys, a click on nothing known, « Supprimer la photo »: they act on what the window shows. An access too, whatever its button says.
        let about = kind == "allow" ? "" : about
        if kind != "allow", (target.map { [$0.label] } ?? before.under.map(\.name)).contains(where: identifies) { return (true, here) }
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

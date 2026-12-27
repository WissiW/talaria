import Foundation

/// User settings, kept in ~/Library/Application Support/Talaria/settings.json.
/// Every field is optional in the file: anything missing takes the default below.
struct SettingsData {
    var hermesPath = ""                 // empty: found automatically
    var hotKeyCode: UInt32 = 49         // Space
    var hotKeyModifiers: UInt32 = 4096  // Control (Carbon controlKey)
    var cursorSeconds = 0.35            // time the cursor takes to glide to a target: long enough to be seen
    var guidedCursorSeconds = 0.8       // the same, in guided ("slow cursor") mode
    var guided = false
    var hello = true                    // the sound and the hello when it is called
    var confirmSeconds = 3.0            // pause before a form or a shortcut (a send, a payment, a deletion or an access waits for a yes)
    var frameInterval = 1.0             // seconds between idle screen frames
    var maxFrameWidth = 1280            // frames are scaled down to this width
    var snapRadius = 48.0               // points around the model's aim searched for the named control
    var settleSeconds = 1.5             // after an action, longest wait for the screen to stop changing
    var webAccessibility = true         // ask Chrome-family and Electron apps for their accessibility tree
    var delegationSettle = 0.35         // GPT-Live: silence after the user's last words before acting
    var labelWaitSeconds = 2.5          // how long a control targeted by name may take to appear
    var fastPath = true                 // simple commands ("défile", "ouvre Notes", "valide") run at once, no model
    var speculativeSettle = 0.7         // silence after which a request starts without waiting for the voice
    var takeoverDistance = 40.0         // points the user's mouse must travel to take over a running turn
    var blockedApps: [String] = [
        "Keychain Access", "Trousseaux d'accès", "Trousseau d'accès", "com.apple.keychainaccess",
        "Passwords", "Mots de passe", "com.apple.Passwords", "1Password", "com.1password.1password",
        "com.agilebits.onepassword7", "Bitwarden", "com.bitwarden.desktop", "Dashlane", "LastPass",
        "Proton Pass", "Enpass", "KeePassXC", "org.keepassxc.keepassxc",
        "KeePass", "NordPass", "Keeper Password Manager", "RoboForm", "Strongbox",
    ]
    var bankApps: [String] = [  // the list of safety.py, by their exact names: « Wise », not « Wiser »
        "Revolut", "Revolut Business", "PayPal", "N26", "Qonto", "BoursoBank", "Lydia", "Wise", "Monzo",
        "Starling Bank", "Barclays", "HSBC", "HSBC UK", "NatWest", "Lloyds Bank", "Chase", "Chase Mobile",
        "Bank of America", "Wells Fargo", "Capital One", "Venmo", "Cash App", "BBVA", "CaixaBank", "CaixaBankNow",
        "Bankinter", "Sparkasse", "Commerzbank", "Deutsche Bank", "Trade Republic", "Crédit Agricole", "BNP Paribas",
        "Société Générale",
    ]
    var blockedDomains: [String] = [
        "caisse-epargne.fr", "credit-agricole.fr", "bnpparibas", "bnpparibas.fr", "societegenerale.fr", "sg.fr",
        "lcl.fr", "labanquepostale.fr", "creditmutuel.fr", "cic.fr", "banquepopulaire.fr", "boursobank.com",
        "boursorama.com", "fortuneo.fr", "hellobank.fr", "monabanq.com", "qonto.com", "shine.fr", "paypal.com",
        "revolut.com", "n26.com", "wise.com", "impots.gouv.fr", "urssaf.fr", "net-entreprises.fr",
        "1password.com", "1password.eu", "1password.ca", "bitwarden.com", "bitwarden.eu", "dashlane.com", "lastpass.com", "lastpass.eu",
        "enpass.io", "pass.proton.me", "passwords.google.com", "keepersecurity.com", "keepersecurity.eu", "nordpass.com", "roboform.com",
    ]
    var blockedTitleWords: [String] = [
        "caisse d'epargne", "credit agricole", "bnp paribas", "societe generale", "banque populaire",
        "la banque postale", "credit mutuel", "boursobank", "impots.gouv", "urssaf",
    ]
    var confirmWords: [String] = [  // the list of safety.py, whose own wins as soon as Hermes has sent it
        "envoyer", "envoi", "send",
        "payer", "paiement", "pay", "payment", "régler",
        "virement", "transfer", "transférer",
        "acheter", "buy", "purchase", "commander", "passer la commande", "place order", "checkout",
        "supprimer", "delete", "effacer", "erase", "corbeille", "trash", "recycle bin",
        "publier", "publish", "post",
        // The same in Spanish ("envío" is a delivery), then in German ("zahlen" alone is also "numbers").
        "enviar", "pagar", "pago", "transferir", "transferencia", "comprar", "realizar pedido", "realizar el pedido",
        "hacer pedido", "tramitar pedido", "finalizar pedido", "finalizar el pedido", "realizar compra", "realizar la compra",
        "finalizar compra", "finalizar la compra", "eliminar", "borrar", "suprimir",
        "papelera", "publicar", "postear",
        "senden", "absenden", "abschicken", "verschicken", "versenden", "bezahlen", "jetzt zahlen", "paypal zahlen",
        "zahlung", "zahlungspflichtig", "kostenpflichtig", "überweisen", "überweisung", "kaufen", "kauf abschließen", "bestellen",
        "bestellung aufgeben", "bestellung abschließen", "zur kasse", "löschen", "papierkorb", "veröffentlichen", "posten",
        // The last button of a form (Consent.formWords).
        "confirmer", "valider", "soumettre", "confirm", "submit", "confirmar", "bestätigen", "einreichen",
        // Accepting something that binds. "Accept" alone is every cookie banner: never here.
        "accepte les conditions", "accepter les conditions", "accepte l'offre", "accepter l'offre", "accepter cette offre",
        "accepte l'invitation", "accepter l'invitation", "accepte le contrat", "accepter le contrat",
        "accepte les cgu", "accepter les cgu", "accepte les cgv", "accepter les cgv", "accepte les termes", "accepter les termes",
        "accept terms", "accept the terms", "accept all terms", "agree to terms", "agree to the terms", "accept offer",
        "accept the offer", "accept this offer", "accept invitation", "accept the invitation", "accept this invitation",
        "accept invite", "accept contract", "accept the contract", "accept agreement", "accept the agreement",
        "accept the license agreement",
        "aceptar términos", "aceptar los términos", "acepto los términos", "aceptar condiciones", "aceptar las condiciones",
        "acepto las condiciones", "aceptar oferta", "aceptar la oferta", "acepto la oferta", "aceptar invitación",
        "aceptar la invitación", "acepto la invitación", "aceptar contrato", "aceptar el contrato", "acepto el contrato",
        "bedingungen akzeptieren", "akzeptiere die bedingungen", "nutzungsbedingungen akzeptieren",
        "akzeptiere die nutzungsbedingungen", "stimme den nutzungsbedingungen", "geschäftsbedingungen akzeptieren",
        "akzeptiere die geschäftsbedingungen", "akzeptiere die allgemeinen geschäftsbedingungen", "stimme den geschäftsbedingungen",
        "stimme den allgemeinen geschäftsbedingungen", "teilnahmebedingungen akzeptieren", "agb akzeptieren",
        "akzeptiere die agb", "stimme den agb", "agb zustimmen", "angebot annehmen", "angebot akzeptieren",
        "einladung annehmen", "einladung akzeptieren", "vertrag annehmen", "vertrag akzeptieren", "akzeptiere den vertrag",
        "poubelle", "bin", "basura", "mülleimer", "ne pas enregistrer", "don't save", "nicht speichern", "nicht sichern",
        "no guardar", "tous les utilisateurs disposant du lien", "toute personne disposant du lien", "anyone with the link",
        "cualquier persona con el enlace", "cualquier usuario que tenga el enlace", "jeder, der über den link verfügt",
        "jeder mit dem link", "alle mit dem link",
    ]
    var messagingApps: [String] = [
        "com.apple.MobileSMS", "net.whatsapp.WhatsApp", "com.tinyspeck.slackmacgap",
        "com.microsoft.teams2", "ru.keepcoder.Telegram", "com.hnc.Discord",
    ]
}

final class Settings {
    static let shared = Settings()
    // Every thread reads them, while the brain's lists or a choice made on the page replace them.
    @Locked private(set) var data = SettingsData()
    @Locked private(set) var rules = Rules()   // the plugin's own, never kept in the file

    /// The self-test's own folder: it writes nothing in yours.
    var testFolder: URL?
    var folder: URL {
        if let testFolder { return testFolder }
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent("Library/Application Support")
        return base.appendingPathComponent("Talaria", isDirectory: true)
    }

    var file: URL { folder.appendingPathComponent("settings.json") }

    func load() {
        var result = SettingsData()
        if let raw = try? Data(contentsOf: file),
           let json = try? JSONSerialization.jsonObject(with: raw) as? [String: Any] {
            if let v = json["hermesPath"] as? String { result.hermesPath = v }
            if let v = json["hotKeyCode"] as? NSNumber { result.hotKeyCode = v.uint32Value }
            if let v = json["hotKeyModifiers"] as? NSNumber { result.hotKeyModifiers = v.uint32Value }
            if let v = json["cursorSeconds"] as? NSNumber { result.cursorSeconds = v.doubleValue }
            if let v = json["guidedCursorSeconds"] as? NSNumber { result.guidedCursorSeconds = v.doubleValue }
            if let v = json["guided"] as? Bool { result.guided = v }
            if let v = json["hello"] as? Bool { result.hello = v }
            if let v = json["confirmSeconds"] as? NSNumber { result.confirmSeconds = max(1, v.doubleValue) }
            if let v = json["frameInterval"] as? NSNumber { result.frameInterval = min(5, max(0.25, v.doubleValue)) }
            if let v = json["maxFrameWidth"] as? NSNumber { result.maxFrameWidth = min(2560, max(640, v.intValue)) }
            if let v = json["snapRadius"] as? NSNumber { result.snapRadius = min(200, max(0, v.doubleValue)) }
            if let v = json["settleSeconds"] as? NSNumber { result.settleSeconds = min(5, max(0.2, v.doubleValue)) }
            if let v = json["webAccessibility"] as? Bool { result.webAccessibility = v }
            if let v = json["delegationSettle"] as? NSNumber { result.delegationSettle = min(3, max(0.1, v.doubleValue)) }
            if let v = json["labelWaitSeconds"] as? NSNumber { result.labelWaitSeconds = min(10, max(0.3, v.doubleValue)) }
            if let v = json["fastPath"] as? Bool { result.fastPath = v }
            if let v = json["speculativeSettle"] as? NSNumber { result.speculativeSettle = v.doubleValue == 0.5 ? 0.7 : min(3, max(0.2, v.doubleValue)) }
            if let v = json["takeoverDistance"] as? NSNumber { result.takeoverDistance = min(400, max(5, v.doubleValue)) }
            if let v = json["blockedApps"] as? [String], !v.isEmpty { result.blockedApps = v }
            if let v = json["blockedDomains"] as? [String], !v.isEmpty { result.blockedDomains = v }
            if let v = json["blockedTitleWords"] as? [String] { result.blockedTitleWords = v }
            if let v = json["confirmWords"] as? [String], !v.isEmpty { result.confirmWords = v }
            if let v = json["messagingApps"] as? [String] { result.messagingApps = v }
        }
        data = result
        if !FileManager.default.fileExists(atPath: file.path) { save() }
    }

    /// Lists coming from the Talaria plugin in Hermes win over the built-in ones (one source of truth).
    func applyGuard(_ guardLists: [String: Any]?) {
        guard let lists = guardLists else { return }
        let apps = (lists["blocked_apps"] as? [String]).flatMap { $0.isEmpty ? nil : $0 + AppFinder.ids($0) }   // it reads the disk
        $data.withLock { data in
            if let apps { data.blockedApps = apps }
            if let v = lists["blocked_domains"] as? [String], !v.isEmpty { data.blockedDomains = v }
            if let v = lists["confirm_words"] as? [String], !v.isEmpty { data.confirmWords = v }
            if let v = lists["bank_apps"] as? [String], !v.isEmpty { data.bankApps = v }
        }
        if lists["risky"] is [String] { rules = Rules(lists) }
    }

    /// Self-test: these settings and no rules, never saved.
    func testData(_ data: SettingsData) { (self.data, rules) = (data, Rules()) }

    /// Takes the only place there is for a running Talaria, for each person on this Mac; nil when another copy has it. The
    /// system gives it back when the app ends, however it ends.
    static func hold(_ file: URL) -> Int32? {
        try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        let place = open(file.path, O_CREAT | O_RDWR | O_CLOEXEC, 0o600)
        guard place >= 0, flock(place, LOCK_EX | LOCK_NB) != 0, errno == EWOULDBLOCK else { return place }  // cannot tell: it opens
        close(place)
        return nil
    }

    /// A choice made on the page: on the disk, or not at all. `change` only sets it: the lists may come from the brain meanwhile.
    func keep(_ change: (inout SettingsData) -> Void) -> Bool {
        var wanted = data
        change(&wanted)
        guard save(wanted) else { return false }
        $data.withLock(change)
        return true
    }

    func setGuided(_ on: Bool) {
        $data.withLock { $0.guided = on }
        save()
    }

    @discardableResult func save(_ wanted: SettingsData? = nil) -> Bool {
        let d = wanted ?? data
        let json: [String: Any] = [
            "hermesPath": d.hermesPath, "hotKeyCode": d.hotKeyCode, "hotKeyModifiers": d.hotKeyModifiers,
            "cursorSeconds": d.cursorSeconds, "guidedCursorSeconds": d.guidedCursorSeconds, "guided": d.guided, "hello": d.hello,
            "confirmSeconds": d.confirmSeconds, "frameInterval": d.frameInterval, "maxFrameWidth": d.maxFrameWidth,
            "snapRadius": d.snapRadius, "settleSeconds": d.settleSeconds, "webAccessibility": d.webAccessibility,
            "delegationSettle": d.delegationSettle, "labelWaitSeconds": d.labelWaitSeconds,
            "fastPath": d.fastPath, "speculativeSettle": d.speculativeSettle, "takeoverDistance": d.takeoverDistance,
            "blockedApps": d.blockedApps, "blockedDomains": d.blockedDomains, "blockedTitleWords": d.blockedTitleWords,
            "confirmWords": d.confirmWords, "messagingApps": d.messagingApps,
        ]
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        guard let raw = try? JSONSerialization.data(withJSONObject: json, options: [.prettyPrinted, .sortedKeys]) else { return false }
        return (try? raw.write(to: file, options: .atomic)) != nil
    }
}

/// What the app remembers by itself: where the capsule was left, your language, the voice's model. A self-test keeps its
/// own in memory: run on your Mac, it does not move your capsule.
enum Kept {
    private static var trial: [String: String]?
    private static let lock = NSLock()

    static func startTrial() { trial = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain).compactMapValues { $0 as? String } }

    static subscript(key: String) -> String? {
        get { lock.withLock { trial == nil ? UserDefaults.standard.string(forKey: key) : trial?[key] } }
        set { lock.withLock { if trial == nil { UserDefaults.standard.set(newValue, forKey: key) } else { trial?[key] = newValue } } }
    }
}

/// Lowercase, accents removed, curly apostrophes made straight: "Trousseaux d’accès" == "trousseaux d'acces".
func fold(_ text: String) -> String {
    text.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "fr_FR"))
        .replacingOccurrences(of: "\u{2019}", with: "'")
        .replacingOccurrences(of: "\u{2018}", with: "'")
        .lowercased()
}

import AppKit
import Carbon
import ApplicationServices
import AVFoundation
import ScreenCaptureKit
import SwiftUI

/// `TalariaLive --selftest [--live]`: checks what can be checked without a person, through the app's
/// own code. Never clicks, types or asks for a permission.
///   • local: permissions, keyboard layout, screen capture and settling, snapping on the real menu bar,
///     and that Talaria's own events are not mistaken for the user's.
///   • --live: a real Gemini Live session (token from Hermes, setup, tools) shown a made-up app window with
///     known buttons; measures which tool the model asks for, how close it aims, and how fast.
enum SelfTest {
    private static var failures = 0
    private static var report: [String: Any] = [:]

    static func main(arguments: [String]) {
        NSApplication.shared.setActivationPolicy(.prohibited)
        Kept.startTrial()
        Settings.shared.load()
        History.enabled = false
        Journal.skip = true  // a self-test never writes into the user's Hermes conversations
        Thread.detachNewThread {
            let live = arguments.contains("--live")
            line("Talaria Live — autotest\(live ? " (avec une vraie session)" : "")")
            if let index = arguments.firstIndex(of: "--session"), arguments.count > index + 1 {
                sessionTrial(fakeBrain: arguments[index + 1])
            } else if let index = arguments.firstIndex(of: "--yes"), arguments.count > index + 1 {
                yesTrial(fakeBrain: arguments[index + 1])
            } else if arguments.contains("--routing") {
                routing()
            } else if let index = arguments.firstIndex(of: "--find"), arguments.count > index + 1 {
                findApps(Array(arguments[(index + 1)...]))
            } else if let index = arguments.firstIndex(of: "--scenario"), arguments.count > index + 1 {
                scenario(arguments[index + 1], speak: arguments.contains("--speak"), mock: arguments.contains("--fake-screen"))
            } else if let index = arguments.firstIndex(of: "--spoken"), arguments.count > index + 1 {
                spokenTrial(folder: arguments[index + 1])
            } else if let index = arguments.firstIndex(of: "--audio"), arguments.count > index + 1 {
                audioTrial(file: arguments[index + 1])
            } else if arguments.contains("--turns") {
                turnsTrial()
            } else if let index = arguments.firstIndex(of: "--replay"), arguments.count > index + 1 {
                replay(arguments[index + 1], offscreen: !arguments.contains("--visible"))
            } else if arguments.contains("--capsule") {
                capsuleTrial(offscreen: !arguments.contains("--visible"), photos: arguments.firstIndex(of: "--photos").flatMap { arguments.indices.contains($0 + 1) ? arguments[$0 + 1] : nil })
            } else if arguments.contains("--top") {
                topTrial(photos: arguments.firstIndex(of: "--photos").flatMap { arguments.indices.contains($0 + 1) ? arguments[$0 + 1] : nil })
            } else if let index = arguments.firstIndex(of: "--mark"), arguments.count > index + 1 {
                markTrial(folder: arguments[index + 1])
            } else if arguments.contains("--open") {
                openTrial()
            } else if arguments.contains("--calc") {
                calculatorTrial()
            } else if arguments.contains("--voice") {
                voiceTrial()  // only the GPT-Live call
            } else {
                local()
                if live { liveTrials() }
            }
            line("")
            line(failures == 0 ? "✓ Tout est passé." : "✗ \(failures) point(s) en échec.")
            if let data = try? JSONSerialization.data(withJSONObject: report, options: [.sortedKeys]),
               let text = String(data: data, encoding: .utf8) {
                print("JSON " + text)
            }
            fflush(stdout)
            exit(failures == 0 ? 0 : 1)
        }
        NSApplication.shared.run()
    }

    private static func line(_ text: String) {
        print(text)
        fflush(stdout)
    }

    private static func check(_ name: String, _ ok: Bool, _ detail: String, counts: Bool = true) {
        if !ok && counts { failures += 1 }
        line("  \(ok ? "✓" : (counts ? "✗" : "–")) \(name) : \(detail)")
    }

    /// The real mic and speakers, opened several times in a row, with a voice played out loud to measure
    /// how much of it comes back into the mic. Nothing is recorded or sent. `file`: 16 kHz mono PCM.
    private static func audioTrial(file: String) {
        line("\nMicro et haut-parleurs")
        let source = (try? Data(contentsOf: URL(fileURLWithPath: file))) ?? Data()
        let samples = source.withUnsafeBytes { Array($0.bindMemory(to: Int16.self)) }
        var voice = Data()  // 16 → 24 kHz
        for index in 0..<(max(0, samples.count - 1) * 3 / 2) {
            let at = Double(index) * 2 / 3, low = Int(at), part = at - Double(low)
            var value = Int16(Double(samples[low]) * (1 - part) + Double(samples[low + 1]) * part).littleEndian
            voice.append(Data(bytes: &value, count: 2))
        }
        let audio = AudioIO(), lock = NSLock()
        var heard: [Double] = []
        audio.onMicChunk = { pcm in
            let level = pcm.withUnsafeBytes { raw -> Double in
                let values = raw.bindMemory(to: Int16.self)
                return sqrt(values.reduce(0.0) { $0 + Double($1) * Double($1) } / Double(max(1, values.count)))
            }
            lock.lock(); heard.append(level); lock.unlock()
        }
        func listen(_ seconds: Double) -> (count: Int, mean: Double, peak: Double) {
            lock.lock(); heard = []; lock.unlock()
            Thread.sleep(forTimeInterval: seconds)
            lock.lock(); defer { lock.unlock() }
            return (heard.count, heard.reduce(0, +) / Double(max(1, heard.count)), heard.max() ?? 0)
        }
        for (name, echo) in [("1re ouverture", true), ("2e ouverture", true), ("3e ouverture", true), ("sans annulation d'écho", false)] {
            let began = Date()
            var problem: String?
            DispatchQueue.main.sync { do { try audio.start(allowEchoCancellation: echo) } catch { problem = error.localizedDescription } }
            if let problem { check(name, false, problem); continue }
            let opened = Date().timeIntervalSince(began)
            _ = listen(1)
            let quiet = listen(2)
            audio.play(voice)
            let loud = listen(min(4, Double(voice.count) / 48_000))
            check(name, quiet.count >= 15 && quiet.mean > 0 && audio.echoCancelled == echo,
                  String(format: "%.1f s, annulation d'écho %@, %d morceaux en 2 s, niveau au calme %.0f, pendant la voix %.0f (max %.0f)",
                         opened, audio.echoCancelled ? "oui" : "non", quiet.count, quiet.mean, loud.mean, loud.peak))
            DispatchQueue.main.sync { audio.stop() }
        }
    }

    /// Words as GPT-Live gives them, with no sign of where a request ends: each request stays with its own steps and
    /// answer, and the conversation can be read again, then deleted. Nothing is done on the Mac.
    private static func turnsTrial() {
        let set: (@escaping (Activity) -> Void) -> Void = { work in DispatchQueue.main.sync { work(Activity.shared) } }
        func say(_ kind: String, _ words: [String]) {
            for word in words { set { kind == "you" ? $0.heard(word) : $0.says(word) }; Thread.sleep(forTimeInterval: 0.12) }
        }
        set { $0.begin(); $0.phase = .live }
        History.enabled = true
        let known = Set(DispatchQueue.main.sync { History.list() }.compactMap { $0["id"] as? String })
        say("you", ["Ouvre ", "la ", "Calcu"])
        set { $0.add("action", "J'ouvre Calculatrice") }
        say("you", ["latrice."])  // the end of the same request, heard late
        say("talaria", ["C'est ", "ouvert."])
        Thread.sleep(forTimeInterval: 2.2)
        say("you", ["Et ", "douze ", "fois ", "huit ?"])
        say("talaria", ["Je ", "calcule."])
        set { $0.add("action", "J'écris") }
        say("talaria", ["Ça fait ", "96."])
        Thread.sleep(forTimeInterval: 2.6)
        let items = DispatchQueue.main.sync { Activity.shared.items }
        let seen = items.map { "\($0.kind):\($0.text.trimmingCharacters(in: .whitespaces))" }
        check("Chaque demande garde ses étapes et sa réponse",
              seen == ["you:Ouvre la Calculatrice.", "action:J'ouvre Calculatrice", "talaria:C'est ouvert.", "you:Et douze fois huit ?",
                       "talaria:Je calcule.", "action:J'écris", "talaria:Ça fait 96."] && Set(items.map(\.turn)).count == 2,
              seen.joined(separator: " | "))
        let shown = DispatchQueue.main.sync { Activity.shared.shown }
        check("La capsule montre le dernier échange seul", shown.you == "Et douze fois huit ?" && shown.reply == "Ça fait 96." && shown.steps.count == 1, "\(shown.you) → \(shown.reply)")
        let new = DispatchQueue.main.sync { History.list() }.filter { !known.contains($0["id"] as? String ?? "") }
        let id = new.first?["id"] as? String ?? ""
        let kept = (DispatchQueue.main.sync { History.read(id) }?["items"] as? [[String: Any]])?.count ?? 0
        check("Conversation gardée et relue", new.count == 1 && new.first?["asks"] as? Int == 2 && kept == 7, "\(new.first?["title"] as? String ?? "rien"), \(kept) éléments")
        // What the voice says, as it arrives in pieces (seen on 21/12): a word cut by a step, two sentences back to back.
        Thread.sleep(forTimeInterval: 2.2)
        say("you", ["Remonte ", "un peu."])
        say("talaria", ["Je rem"])
        set { $0.add("action", "Je remonte") }
        say("talaria", ["onte un peu."])
        Thread.sleep(forTimeInterval: 2.6)  // the turn closes, as before the checks above
        let cut = DispatchQueue.main.sync { Activity.shared.items }.filter { $0.kind == "talaria" }.suffix(2).map(\.text)
        check("Un mot coupé par une étape reste entier", cut.last == "Je remonte un peu." && cut.first != "onte un peu.", cut.joined(separator: " | "))
        check("Un nombre négatif garde son signe, un tiret de liste s'en va",
              [("-12 °C", "-12 °C"), ("-.5", "-.5"), ("–12 °C", "–12 °C"), (". -0.5", "-0.5"), ("- Bonjour", "Bonjour"), ("- 1. item", "1. item")]
                  .allSatisfy { Activity.clean($0.0) == $0.1 }, Activity.clean(". -0.5"))
        check("Textes de la capsule propres",
              Activity.spaced(after: "Ça va bien, merci !", "Salut") == " Salut" && Activity.spaced(after: "Je", " vois") == " vois"
                  && Activity.clean("— Ah, pas de souci.") == "Ah, pas de souci." && Activity.clean(". J’y vais.") == "J’y vais."
                  && ["-12 °C", "–12 °C", "−3 degrés", "-.5", "-45,20 €", "-€45", ".5"].allSatisfy { Activity.clean($0) == $0 }
                  && Activity.clean("- 12 pommes") == "12 pommes"
                  && Activity.clean("-12 °C à Oslo.") == "-12 °C à Oslo." && Activity.clean("— -3 €") == "-3 €" && Activity.clean("-.5 point") == "-.5 point" && Activity.clean("- 12 œufs") == "12 œufs"
                  && Activity.clean("en bas à gauche.\n\n Je remonte") == "en bas à gauche.\nJe remonte"
                  && Activity.tidy("Super . Fin de session") == "Super. Fin de session"
                  && Activity.tidy("Hein ouais ouais .") == "Hein ouais ouais."
                  && Activity.tidy("Clique sur « Réglages »sur cette page ?") == "Clique sur « Réglages » sur cette page ?",
              Activity.tidy("Super . Fin de session"))
        let places = [Choice(id: 1, title: "Le Mont-Saint-Michel", detail: "L'île et son abbaye, dans la Manche", icon: nil),
                      Choice(id: 2, title: "Mont Saint-Michel de Brasparts", detail: "La chapelle des monts d'Arrée, dans le Finistère", icon: nil)]
        let apps = [("Freeform", "Tableau blanc, dessin à main levée"), ("Aperçu", "Formes et annotations sur une image"),
                    ("Blender", "Dessin et modèles en 3D")].enumerated().map { Choice(id: $0 + 1, title: $1.0, detail: $1.1, icon: nil) }
        let picks: [(String, [Choice], Int?)] = [
            ("le deuxième", places, 2), ("La première.", places, 1), ("celui du Finistère", places, 2), ("Brasparts", places, 2),
            ("the second one", places, 2), ("la segunda", places, 2), ("die zweite bitte", places, 2), ("numéro 2", places, 2),
            ("Aperçu", apps, 2), ("ouvre Blender", apps, 3), ("le dernier", apps, 3), ("deux", apps, 2), ("number three", apps, 3),
            ("le Mont-Saint-Michel", places, 1), ("la seconde", places, 2), ("le deuxième Mont-Saint-Michel", places, 2),
            ("je ne sais pas", apps, nil), ("ouvre deux fenêtres de Safari", apps, nil),
            // Seen by the review of 21/12: an action would start on the wrong one
            ("les deux", places, nil), ("attends une seconde", places, nil), ("wait a second", places, nil), ("non, pas le premier", places, nil),
            ("pas Freeform", apps, nil), ("surtout pas Blender", apps, nil), ("ferme la dernière fenêtre", apps, nil),
            ("réponds au premier mail", apps, nil), ("le Mont-Saint-Michel ou Brasparts ?", places, nil), ("ferme cette image", apps, nil),
            ("les trois", apps, nil), ("prends-en un", apps, nil), ("c'est quoi la différence ?", apps, nil),
        ]
        let wrong = picks.filter { Choices.pick($0.0, among: $0.1) != $0.2 }.map { "« \($0.0) » → \(Choices.pick($0.0, among: $0.1).map(String.init) ?? "aucun")" }
        check("Un choix se dit comme on parle", wrong.isEmpty, wrong.isEmpty ? "\(picks.count) façons de répondre" : wrong.joined(separator: ", "))
        let nones = ["Aucun", "aucune des deux", "laisse tomber", "none of them", "ninguno", "keins davon"]
        check("« Aucun » range les choix", nones.allSatisfy(Choices.isNone) && !Choices.isNone("le deuxième") && !Choices.isNone("Freeform")
                && !Choices.isNone("aucune idée") && !Choices.isNone("aucun autre que le deuxième"),
              nones.filter { !Choices.isNone($0) }.joined(separator: ", "))
        check("Cartes pour 2-3 choix courts, liste au-delà",
              Choices.cards(places) && Choices.cards(apps) && !Choices.cards(apps + places.map { Choice(id: $0.id + 3, title: $0.title, detail: $0.detail, icon: nil) }),
              "")
        let search = Activity.describe("open_url", ["url": "https://www.google.com/search?q=Mont-Saint-Michel&udm=2"])
        let page = Activity.describe("open_url", ["url": "https://www.wikipedia.org/"])
        check("Une recherche dit ce qu'elle cherche", search.contains("Mont-Saint-Michel") && page.contains("www.wikipedia.org"),
              "\(search) / \(page)")
        let guardian = SafetyGuard()
        check("Garde-fous : app protégée sous tout nom",
              guardian.protects(["1Pass"]) && guardian.protects(["Bitwarden.app"]) && guardian.protects(["AgileBits.1Password"])
                  && !guardian.protects(["Notes"]) && !guardian.protects(["Calendrier"]) && !guardian.protects(["Safari"]),
              "1Pass, Bitwarden.app, AgileBits.1Password / Notes, Calendrier, Safari")
        check("Garde-fous : banque derrière un identifiant, IBAN suivi d'un mot",
              guardian.blockedDomain(in: "https://user@paypal.com/") == "paypal.com"
                  && guardian.blockedDomain(in: "écris à service@paypal.com") == nil
                  && SafetyGuard.paymentSecret(in: "FR7630006000011234567890189 merci") != nil
                  && SafetyGuard.paymentSecret(in: "4111.1111.1111.1111") != nil,
              "paypal.com, FR76… merci, 4111.1111…")
        let named = ["PayPal: Résumé", "PayPal : Résumé — Navigation privée", "Virements | Qonto", "LCL - Banque et assurance", "Mon espace - impots.gouv.fr",
                     "Connectez-vous à votre compte PayPal", "Connectez-vous à votre compte PayPal — Navigation privée", "Espace client | Fortuneo Banque",
                     "Revolut Business", "Banque CIC", "Qonto | Transactions", "Search | PayPal - Google Chrome", "Connectez-vous à votre compte PayPal - Personnel - Microsoft\u{200B} Edge",
                     "Shine", "Accueil | Wise", "Wise: Send money", "SG | Banque et assurances", "(2) PayPal", "Mon espace - impots.gouv.fr - Google Chrome - Camille"]
        let others = ["Votre reçu PayPal - Gmail", "Be wise about money - YouTube", "Impôts - Wikipédia", "Réglages", "", "Shine - YouTube", "Wise — Wikipédia",
                      "Shine • Collective Soul", "Shine | Spotify", "Be wise about money", "PayPal — Wikipédia", "paypal - Recherche Google", "Qonto | LinkedIn",
                      "PayPal annonce ses résultats - Le Journal", "Virement Qonto - Google Docs - Google Chrome", "Votre reçu PayPal - camille@example.com - Gmail"]
        check("Garde-fous : un site protégé se reconnaît au titre de sa page",
              named.allSatisfy { guardian.protectedTitle($0) != nil } && others.allSatisfy { guardian.protectedTitle($0) == nil },
              (named.filter { guardian.protectedTitle($0) == nil } + others.filter { guardian.protectedTitle($0) != nil }).joined(separator: ", "))
        let openers = ["com.apple.Safari", "com.apple.finder"].map { NSWorkspace.shared.urlForApplication(withBundleIdentifier: $0) }
        let terminal = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.googlecode.iterm2")  // takes https too, and shows no page
        check("Garde-fous : tout navigateur est reconnu comme tel", Inspector.browses(openers[0]) && !Inspector.browses(openers[1]) && !Inspector.browses(terminal),
              "Safari, pas le Finder ni iTerm")
        let chats: [(String, String?, String?)] = [
            ("Google Chrome", "https://web.whatsapp.com/", ""), ("Safari", "https://app.slack.com/client/T01/C01", ""), ("Safari", "https://www.messenger.com/t/12", ""),
            ("Arc", "https://discord.com/channels/1/2", ""), ("Safari", "https://web.telegram.org/k/", ""), ("Safari", "https://teams.microsoft.com/v2/", ""),
            ("Firefox", nil, "(3) WhatsApp"), ("Firefox", nil, "general (Canal) - Atelier - Slack"), ("Firefox", nil, "Telegram Web — Navigation privée"),
            ("Firefox", nil, "Chat | Paul | Microsoft Teams"), ("Signal", nil, nil), ("Messenger", nil, nil), ("\u{200E}WhatsApp", nil, nil)]
        let noChats: [(String, String?, String?)] = [
            ("Google Chrome", "https://www.google.com/search?q=web.whatsapp.com", "whatsapp - Recherche Google"), ("Firefox", nil, "Agenda"), ("Notes", nil, nil),
            ("Firefox", nil, "WhatsApp change ses conditions - Le Journal"), ("Safari", "https://example.com/?to=https://web.whatsapp.com/", "Exemple")]
        let mistaken = chats.filter { !SafetyGuard.chats(app: $0.0, url: $0.1, title: $0.2) } + noChats.filter { SafetyGuard.chats(app: $0.0, url: $0.1, title: $0.2) }
        check("Garde-fous : une messagerie se reconnaît, dans son app comme dans un navigateur", mistaken.isEmpty, mistaken.map { "\($0.0) \($0.1 ?? $0.2 ?? "")" }.joined(separator: ", "))
        func waits(_ tool: String, _ args: [String: Any], _ role: String = "", _ name: String = "") -> Bool {
            if case .confirm = guardian.check(tool: tool, args: args, at: nil, aimed: role.isEmpty ? nil : (role, name)) { return true }; return false
        }
        guardian.testChat = true
        check("Garde-fous : dans une messagerie, Entrée attend ; chercher quelqu'un n'attend pas",
              waits("press_keys", ["keys": "return"]) && waits("type_text", ["text": "ok", "submit": true], "AXTextArea", "Message")
                  && !waits("type_text", ["text": "Paul", "submit": true], "AXTextField", "Rechercher ou démarrer une discussion")
                  && waits("type_text", ["text": "ok", "submit": true], "AXTextArea", "Écrire dans #recherche")
                  && waits("type_text", ["text": "ok", "submit": true, "label": "Rechercher"]), "")
        guardian.testChat = nil
        let refused = { (field: String, text: String) -> Bool in
            if case .block = guardian.check(tool: "type_text", args: ["label": field, "text": text], at: nil) { return true }; return false }
        check("Garde-fous : carte, IBAN et site protégé refusés quel que soit le nom du champ",
              refused("Payment card number", "4111 1111 1111 1111") && refused("IBAN du virement", "FR7630006000011234567890189")
                  && refused("Paiement", "https://www.paypal.com/") && !refused("Paiement", "24 euros"),
              "Payment card number, IBAN du virement, Paiement")
        Settings.shared.applyGuard(["confirm_words": SettingsData().confirmWords])  // the app's own list, not the one kept on this Mac
        let asks = ["Senden", "Nachricht senden", "Absenden", "Löschen", "Papierkorb leeren", "Bezahlen", "Zahlungspflichtig bestellen", "Jetzt kaufen",
                    "Überweisung ausführen", "Veröffentlichen", "Enviar", "Eliminar", "Borrar", "Vaciar papelera", "Pagar ahora", "Comprar", "Transferir", "Publicar",
                    "Confirmer", "Valider", "Soumettre", "Confirm order", "Submit", "Confirmar", "Bestätigen", "Einreichen",
                    "J'accepte les conditions générales", "Accepter l’invitation", "Accept the terms", "Accept offer", "Aceptar el contrato", "AGB akzeptieren",
                    "Ich stimme den AGB zu", "Kauf abschließen", "Accept this invitation", "Realizar el pedido",
                    "J'accepte les termes du contrat", "Accepter les termes", "Finalizar pedido", "Finalizar el pedido", "Realizar compra", "Realizar la compra",
                    "Posten", "Click to confirm", "Klicken, um zu bestätigen", "Confirmer mes choix et payer", "Confirmar pedido", "Submit answers"]
        let goes = ["Accepter", "Tout accepter", "J'accepte", "Accept all", "Accept cookies", "Aceptar", "Aceptar todo", "Akzeptieren", "Alle akzeptieren",
                    "Annehmen", "Enviados", "Gesendet", "Zahlen", "Weiter", "OK", "Factures à valider", "Gastos de envío",
                    "Confirm My Choices", "Confirm cookie preferences", "Confirmer mes choix", "Valider ma sélection", "Auswahl bestätigen", "Confirmar mis preferencias",
                    "RDV à confirmer", "Commandes à confirmer", "Dossiers à soumettre", "Pendiente de confirmar", "Pedidos por confirmar", "Noch zu bestätigen", "Offene Posten"]
        check("Garde-fous : envoyer, payer, supprimer, confirmer se reconnaissent dans les 4 langues",
              asks.allSatisfy { guardian.confirmWord(in: $0) != nil }, asks.filter { guardian.confirmWord(in: $0) == nil }.joined(separator: ", "))
        let into = { (tool: String, name: String, role: String) in waits(tool, ["label": name, "text": "paul"], role, name) }
        check("Garde-fous : le champ « Confirm email » n'attend pas, qu'on y clique ou qu'on y écrive",
              !["Confirm email", "Confirmer le mot de passe", "E-Mail bestätigen"].contains { into("type_text", $0, "AXTextField") || into("click", $0, "AXTextField") }
                  && into("type_text", "Envoyer", "AXTextField"), "")
        check("Garde-fous : un bouton de ce nom attend, même visé par erreur pour écrire",
              ["Confirmer", "Submit", "Valider"].allSatisfy { into("type_text", $0, "AXButton") && into("click", $0, "AXButton") }, "")
        check("Garde-fous : un bandeau de cookies et un statut n'attendent pas", goes.allSatisfy { guardian.confirmWord(in: $0) == nil },
              goes.filter { guardian.confirmWord(in: $0) != nil }.joined(separator: ", "))
        check("Garde-fous : un clic « dans » Envoyer est confirmé",
              { if case .confirm = guardian.check(tool: "type_text", args: ["label": "Envoyer", "text": "x"], at: nil) { return true }; return false }()
                  && { if case .confirm = guardian.check(tool: "press_keys", args: ["keys": "Control-Enter"], at: nil) { return true }; return false }(),
              "type_text sur Envoyer, Control-Enter")
        let empties = ["cmd+shift+delete", "Command-Shift-Backspace", "alt+cmd+shift+delete", "shift+option+cmd+backspace"]
        check("Garde-fous : vider la corbeille au clavier est confirmé", empties.allSatisfy {
            if case .confirm = guardian.check(tool: "press_keys", args: ["keys": $0], at: nil) { return true }; return false }, empties.joined(separator: ", "))
        check("Identifiant étranger refusé", DispatchQueue.main.sync { History.read("../settings") } == nil, "« ../settings »")
        set { _ in History.forget(id) }
        check("Conversation supprimée", !DispatchQueue.main.sync { History.list() }.contains { $0["id"] as? String == id }, id)
        Thread.sleep(forTimeInterval: 4)
        check("La capsule se replie après lecture", DispatchQueue.main.sync { Activity.shared.shownTurn } == 0, "")
        History.enabled = false
        let refusal = SessionController.refusal("Quota Hermes du jour épuisé.")
        check("Un seul point à la fin d'un refus", refusal.hasSuffix("épuisé."), refusal)
        // The capsule rests as the sphere when there is nothing to read (0.16.0).
        set { $0.begin(); $0.phase = .live }
        check("Au repos, la capsule est la sphère", DispatchQueue.main.sync { Activity.shared.restsAsSphere }, "")
        set { $0.heard("Ouvre Notes") }
        check("Des mots ouvrent la capsule", !DispatchQueue.main.sync { Activity.shared.restsAsSphere }, "")
        set { $0.working("t"); $0.add("action", "J'ouvre Notes") }
        check("Une tâche tourne", DispatchQueue.main.sync { Activity.shared.busy && !Activity.shared.restsAsSphere }, "")
        set { $0.worked("t"); $0.action = ""; $0.says("Notes est ouvert.") }
        Thread.sleep(forTimeInterval: 2.5)  // the turn closes after 2 s of calm
        check("La phrase de fin se lit encore", !DispatchQueue.main.sync { Activity.shared.restsAsSphere }, "")
        Thread.sleep(forTimeInterval: 4.2)  // « Notes est ouvert. »: 4 s to read
        check("Puis la capsule redevient la sphère", DispatchQueue.main.sync { Activity.shared.restsAsSphere && !Activity.shared.busy }, "")
        set { $0.heard("Envoie le devis à Sarah"); $0.says("Tu veux que je l'envoie maintenant ?") }
        Thread.sleep(forTimeInterval: 2.5 + 4.2)  // past the reading time of the sentence
        check("Une question reste jusqu'à la réponse", !DispatchQueue.main.sync { Activity.shared.restsAsSphere }, "")
        set { $0.asked("Non") }
        set { $0.micOn = false }
        check("Micro coupé : la capsule reste ouverte", !DispatchQueue.main.sync { Activity.shared.restsAsSphere }, "")
        set { $0.micOn = true; $0.countdown = ("J'envoie", 2, 3) }
        check("Une confirmation ouvre la capsule", !DispatchQueue.main.sync { Activity.shared.restsAsSphere }, "")
        set { $0.countdown = nil; $0.failed = true; $0.status = "Connexion perdue." }
        check("Une erreur ouvre la capsule", !DispatchQueue.main.sync { Activity.shared.restsAsSphere }, "")
        set { $0.begin(); $0.phase = .live; $0.dropped = true }
        check("« Reconnexion… » ouvre la capsule", DispatchQueue.main.sync { Activity.shared.words.text } == L("Reconnexion…"), "")
        set { $0.dropped = true; $0.status = L("À l'écoute") }  // a task ended during the cut
        check("« Reconnexion… » dure autant que la coupure", DispatchQueue.main.sync { Activity.shared.words.text } == L("Reconnexion…"), "")
        set { $0.phase = .connecting }  // Gemini comes back through a new connection
        check("« Reconnexion… » aussi par une nouvelle connexion", DispatchQueue.main.sync { Activity.shared.words.text } == L("Reconnexion…"), "")
        set { $0.phase = .live; $0.dropped = false; $0.status = L("À l'écoute"); $0.problem = "Quota Hermes du jour épuisé." }
        Thread.sleep(forTimeInterval: 2.5)
        check("Une erreur du cerveau reste affichée",
              DispatchQueue.main.sync { Activity.shared.words.text == "Quota Hermes du jour épuisé." && !Activity.shared.restsAsSphere }, "")
        set { $0.asked("Ouvre Notes") }
        check("La demande suivante l'efface", DispatchQueue.main.sync { Activity.shared.problem.isEmpty }, "")
        set { $0.problem = "Quota Hermes du jour épuisé."; $0.working("suivante") }  // it came while the next request was being said
        check("Une erreur en retard ne cache pas la demande suivante", DispatchQueue.main.sync { Activity.shared.problem.isEmpty }, "")
        // A forgotten session is told by Talaria's last word or act: a television in the room is not one.
        func moves(_ work: @escaping (Activity) -> Void) -> Bool {
            set { $0.actedAt = .distantPast; work($0) }
            return DispatchQueue.main.sync { Date().timeIntervalSince(Activity.shared.actedAt) < 5 }
        }
        let acts = [moves { $0.says("Voilà.") }, moves { $0.add("action", "J'ouvre Notes") }, moves { $0.begin() }]
        let hears = moves { $0.heard("et maintenant, la météo") }
        check("Ce que Talaria dit ou fait compte, pas les mots entendus", acts.allSatisfy { $0 } && !hears, "\(acts), entendu : \(hears)")
        set { $0.worked("suivante", answering: false); $0.begin(); $0.phase = .live }
        set { $0.heard("Ouvre Notes"); $0.says("Notes, c'est ça ?"); $0.working("q"); $0.add("action", "J'ouvre Notes"); $0.worked("q", answering: false) }
        Thread.sleep(forTimeInterval: 2.5 + 4.2)
        check("Une question suivie d'une action ne tient plus la capsule ouverte", DispatchQueue.main.sync { Activity.shared.restsAsSphere }, "")
        set { $0.begin(); $0.phase = .idle }
    }

    /// `--selftest --replay <conversation.json> [--visible]`: the capsule through a kept conversation, at its own pace,
    /// word by word. Each `working`/`worked` mark is an extra item {"kind": "working"|"worked", "at": …}.
    private static func replay(_ path: String, offscreen: Bool) {
        guard let data = FileManager.default.contents(atPath: path),
              let session = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let items = session["items"] as? [[String: Any]], let first = items.first?["at"] as? Int else { return check("Conversation lue", false, path) }
        let pill = Pill()
        let set: (@escaping (Activity) -> Void) -> Void = { work in DispatchQueue.main.sync { work(Activity.shared) } }
        pill.show()
        Thread.sleep(forTimeInterval: 0.3)
        set { $0.phase = .live; $0.status = "À l'écoute" }
        if offscreen { DispatchQueue.main.sync { pill.testMove(to: NSPoint(x: 2 - Pill.size.width, y: 200)) } }
        line("FENETRE \(DispatchQueue.main.sync { NSApp.windows.first { $0.title == "Talaria" }?.windowNumber ?? 0 })")
        let start = Date().addingTimeInterval(0.5)
        for item in items {
            let at = start.addingTimeInterval(Double((item["at"] as? Int ?? first) - first) / 1000)
            if at > Date() { Thread.sleep(until: at) }
            let text = item["text"] as? String ?? "", ok = item["ok"] as? Bool ?? true
            switch item["kind"] as? String {
            case "working": set { $0.working(text) }
            case "worked": set { $0.worked(text) }
            case "doing": set { $0.action = text }
            case "action": set { $0.action = ""; $0.add("action", text, ok: ok) }
            case let kind:
                for word in text.split(separator: " ") {
                    set { kind == "you" ? $0.heard(word + " ") : $0.says(word + " ") }
                    Thread.sleep(forTimeInterval: 0.06)
                }
            }
        }
        Thread.sleep(forTimeInterval: 2)
        let turns = DispatchQueue.main.sync { Activity.shared.snapshot()["items"] as? [[String: Any]] ?? [] }
        for item in turns { line("\(item["turn"] ?? 0) \(item["kind"] ?? "") \(item["text"] ?? "")") }
    }

    /// The capsule in each of its states, three seconds each, to look at. No session, nothing is done.
    /// Talaria's mark on the arrow, drawn off screen at a few moments of a glide and a click: PNG files to look at.
    private static func markTrial(folder: String) {
        let pictures: [(String, Data)] = DispatchQueue.main.sync {
            let view = OverlayView(frame: NSRect(x: 0, y: 0, width: 360, height: 220))
            var out: [(String, Data)] = []
            func shoot(_ name: String) {
                guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
                view.cacheDisplay(in: view.bounds, to: rep)
                if let png = rep.representation(using: .png, properties: [:]) { out.append((name, png)) }
            }
            for step in 0...30 {  // a glide from the left, as the real one: 90 moves a second, eased
                let t = CGFloat(step) / 30
                let eased = t < 0.5 ? 2 * t * t : 1 - pow(-2 * t + 2, 2) / 2
                view.cursor = CGPoint(x: 40 + 220 * eased, y: 60 + 90 * eased)
                Thread.sleep(forTimeInterval: 0.011)
            }
            shoot("glisse")
            view.add(.pulse(CGPoint(x: 260, y: 150), Date().addingTimeInterval(-0.18)), seconds: 1)
            shoot("clic")
            return out
        }
        for (name, data) in pictures { try? data.write(to: URL(fileURLWithPath: folder).appendingPathComponent("\(name).png")) }
        check("marque de Talaria dessinée", pictures.count == 2 && pictures.allSatisfy { $0.1.count > 2000 }, "\(pictures.map { $0.1.count })")
        // Only what moves is drawn again: 4 s of a glide over a box, a click, a ring that goes away, the mark that fades out.
        let (wrong, whole, widest, last) = DispatchQueue.main.sync { () -> ([Int], Int, CGFloat, Int) in
            let view = Painted(frame: NSRect(x: 0, y: 0, width: 1200, height: 800))
            var now = Date(timeIntervalSinceReferenceDate: 1_000), wrong: [Int] = [], times = 0, widest: CGFloat = 0
            view.clock = { now }
            let kept = view.blank(), whole = view.blank()
            view.add(.box(CGPoint(x: 300, y: 300), CGPoint(x: 700, y: 500), "ici"), seconds: nil)
            view.add(.ring(CGPoint(x: 430, y: 420), "là"), seconds: 1.5)
            for step in 0..<240 {
                now += 1.0 / 60
                if step < 60 { view.cursor = CGPoint(x: 300 + 3 * CGFloat(step), y: 320 + 2 * CGFloat(step)) }
                if step == 60 { view.add(.pulse(CGPoint(x: 440, y: 430), now), seconds: 0.6) }
                if step == 90 { view.cursor = nil }
                view.tick()
                if view.asked.contains(view.bounds) { times += 1 }
                for area in view.asked where area != view.bounds { widest = max(widest, area.width * area.height / (1200 * 800)) }
                view.paint(kept, view.asked)
                view.asked = []
                view.paint(whole, [view.bounds])
                let (a, b, size) = (kept.bitmapData!, whole.bitmapData!, kept.bytesPerRow * kept.pixelsHigh)
                // Two levels out of 255 are the drawing's rounding under a clip, not a difference.
                if memcmp(a, b, size) != 0, (0..<size).contains(where: { abs(Int(a[$0]) - Int(b[$0])) > 2 }) { wrong.append(step) }
            }
            return (wrong, times, widest, view.shapes.count)
        }
        check("Redessinée par morceaux, l'image est la même qu'en entier", wrong.isEmpty && last == 1, "\(wrong.count) image(s) différente(s) sur 240 \(wrong.prefix(5)), \(last) dessin resté")
        check("La marque ne redessine que son coin", whole <= 4 && widest > 0 && widest < 0.1,
              String(format: "%d fois l'écran entier sur 240, sinon %.1f %% au plus", whole, widest * 100))
        let still = DispatchQueue.main.sync { () -> Painted in
            let view = Painted(frame: NSRect(x: 0, y: 0, width: 1200, height: 800))
            view.add(.box(CGPoint(x: 300, y: 300), CGPoint(x: 700, y: 500), nil), seconds: nil)
            return view
        }
        Thread.sleep(forTimeInterval: 1)
        let asked = DispatchQueue.main.sync { () -> Int in
            defer { still.add(.box(CGPoint(x: 10, y: 10), CGPoint(x: 70, y: 50), nil), seconds: 1) }
            return still.asked.count
        }
        check("Un cadre immobile n'est plus redessiné", asked <= 2, "\(asked) fois en 1 s")
        Thread.sleep(forTimeInterval: 1.4)
        let left = DispatchQueue.main.sync { still.shapes.count }
        check("Un cadre à durée limitée s'en va seul", left == 1, "\(left) cadre(s) après 1,4 s")
    }

    /// The overlay without a window: what it asks to have drawn again, and a picture kept as a window keeps it.
    private final class Painted: OverlayView {
        var asked: [NSRect] = []
        override var needsDisplay: Bool { get { false } set { if newValue { asked.append(bounds) } } }
        override func setNeedsDisplay(_ area: NSRect) { asked.append(area) }

        func blank() -> NSBitmapImageRep {
            NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(bounds.width), pixelsHigh: Int(bounds.height), bitsPerSample: 8, samplesPerPixel: 4,
                             hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        }

        /// As AppKit does: one drawing for all that was asked, nothing changed outside of it.
        func paint(_ picture: NSBitmapImageRep, _ areas: [NSRect]) {
            let area = areas.reduce(NSRect.null) { $0.union($1) }.intersection(bounds)
            guard !area.isEmpty else { return }
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: picture)
            NSGraphicsContext.current?.cgContext.clip(to: area)
            draw(area)
            NSGraphicsContext.restoreGraphicsState()
        }
    }

    /// Every text the capsule can hold, short, long or unbreakable: none comes near the edge of the glass.
    private static func textTrial(_ pill: Pill, photos: String?) {
        let say: (String) -> (Activity) -> Void = { text in { $0.dropChoices(); $0.failed = false; $0.countdown = nil; $0.phase = .live; $0.micOn = true
            $0.action = ""; $0.begin(); $0.asked("x"); $0.says(text) } }
        let sentence = "Ton appel avec Sarah est demain à 16 h, et elle a reçu la mise à jour. "
        let address = "https://www.exemple.fr/" + String(repeating: "chemin-sans-espace-", count: 8)
        let long = [["title": String(repeating: "Un titre bien trop long ", count: 4), "detail": String(repeating: "et un détail qui ne finit pas ", count: 5)],
                    ["title": "Court"], ["title": address, "detail": address], ["title": "Quatre", "detail": "x"]]
        let states: [(String, (Activity) -> Void)] = [
            ("mot", say("Oui.")), ("ligne", say("Ton appel avec Sarah est demain à 16 h.")), ("ligne pleine", say("Ton appel avec Sarah est demain à 16 h, voilà.")),
            ("deux lignes", say(sentence)), ("cinq lignes", say(String(repeating: sentence, count: 3))),
            ("juste sous la limite", say(String(repeating: sentence, count: 5))), ("très long", say(String(repeating: sentence, count: 12))),
            ("adresse", say(address)), ("lignes", say("Trois tailles :\n- S : 38 à 40\n- M : 41 à 43\n- L : 44 à 46")), ("emoji", say("Bravo 🎉👩‍👩‍👧‍👦 c'est envoyé 🚀")),
            ("tes mots longs", { $0.asked(String(repeating: sentence, count: 4)) }),
            ("action longue", { $0.working("t"); $0.action = "Je clique sur « \(String(repeating: "Un bouton au nom très long ", count: 4))»" }),
            ("compte à rebours long", { $0.action = ""; $0.countdown = ("J'envoie : « \(sentence)\(sentence)»", 2, 3) }),
            ("question", { $0.asking = (1, "Supprimer"); $0.countdown = (L("Je supprime « %@ » ?", "Rapport.pdf"), 52, 60) }),
            ("question longue", { $0.asking = (2, "Voulez-vous vraiment supprimer ces 3 él…"); $0.countdown = (L("Je supprime « %@ » ?", "un nom de fichier vraiment beaucoup tro…"), 52, 60) }),
            ("question sans espace", { $0.asking = (3, "Supprimer_definitivement_les_fichiers_c…"); $0.countdown = (L("Je paie « %@ » ?", "facture_du_mois_de_novembre_2026_versio…"), 52, 60) }),
            ("question au clavier", { $0.asking = (4, "⌘⌫"); $0.countdown = (L("Je supprime ce qui est sélectionné ?"), 8, 60) }),
            ("choix longs", { $0.countdown = nil; $0.offer("Il y en a plusieurs, avec des noms très longs : lequel veux-tu que j'ouvre maintenant ?", Choices.make(long)) }),
            ("cartes longues", { $0.offer("Lequel ?", Choices.make(Array(long.prefix(2)))) }),
            ("plan long", { $0.dropChoices(); $0.asked("x"); $0.working("q"); $0.planned("q", (1...6).map { "\($0) \(String(repeating: "une étape au nom trop long ", count: 3))" }, why: sentence)
                $0.stageBegins(2, of: "q"); $0.action = "Je clique sur « \(String(repeating: "Un bouton au nom très long ", count: 4))»" }),
            ("plan et longue réponse", { $0.action = ""; $0.worked("q"); $0.finishPlan("q"); $0.says(String(repeating: sentence, count: 12)) }),
            ("sans voix", { $0.dropChoices(); $0.micOn = false; $0.says(L("La voix ne passe pas sur ce réseau.") + " " + L("En attendant, écris-moi ta demande.")) }),
            ("fin de séance", { $0.micOn = true; $0.dropChoices(); $0.asked("x"); $0.says("À bientôt."); $0.phase = .idle; $0.status = "Arrêté." }),
            ("erreur longue", { $0.failed = true; $0.status = "Le micro est indisponible : aucun micro n'a été trouvé sur ce Mac, branche-en un puis relance Talaria." }),
        ]
        // What the voice says is what is written, also while the brain still thinks.
        let written = DispatchQueue.main.sync { () -> (String, String) in
            let a = Activity.shared
            a.begin(); a.phase = .live; a.asked("Et ça ?"); a.working("v"); a.thinking = "Je regarde…"
            let before = a.words.text
            a.says("Je regarde ça.")
            return (before, a.words.text)
        }
        check("Ce qui est dit est ce qui est écrit", written == ("Je regarde…", "Je regarde ça."), "\(written)")
        check("Un nombre garde son unité", Words.tied("à 16 h, lequel ? « Oui »") == "à 16\u{a0}h, lequel\u{a0}? «\u{a0}Oui\u{a0}»", "")
        let last = Words.latest(Words.tied(String(repeating: sentence, count: 4)).trimmingCharacters(in: .whitespaces))
        check("De tes mots, les derniers, sur deux lignes", last.hasPrefix("… ") && last.hasSuffix("mise à jour.") && Words.height(last) <= 42
              && Words.latest("Ouvre Notes") == "Ouvre Notes", last)
        for (name, work) in states {
            DispatchQueue.main.sync { work(Activity.shared) }
            Thread.sleep(forTimeInterval: 0.1)
            for (suffix, left, hover, typing) in [("", false, false, false), (" gauche", true, false, false), (" survol", false, true, false), (" saisie", false, true, true)] {
                guard let data = DispatchQueue.main.sync(execute: { MainActor.assumeIsolated { pill.testPhoto(opensLeft: left, hover: hover, typing: typing) } }) else { continue }
                if let photos { try? data.write(to: URL(fileURLWithPath: photos).appendingPathComponent("texte \(name)\(suffix).png")) }
                let near = crowding(data)
                check("Texte « \(name) »\(suffix) : loin du bord", near == 0, "\(near) points trop près")
            }
        }
        // The question is there whole, on both sides: as many words as it was given.
        let whole = Words.height(Words.tied(L("Je supprime « %@ » ?", "un nom de fichier vraiment beaucoup tro…") + " — Voulez-vous vraiment supprimer ces 3 él…"))
        check("La plus longue question tient dans la capsule, sans défiler", whole < Words.limit, "\(Int(whole)) points")
        DispatchQueue.main.sync { let a = Activity.shared; a.failed = false; a.phase = .live; a.dropChoices(); a.begin(); a.phase = .live }
    }

    /// Bright pixels (letters, never the sphere or the glass) between 5 and 14 points from the edge of the capsule.
    private static func crowding(_ png: Data) -> Int {
        guard let image = NSBitmapImageRep(data: png)?.cgImage, let bytes = image.dataProvider?.data as Data? else { return -1 }
        let w = image.width, h = image.height, row = image.bytesPerRow
        func alpha(_ x: Int, _ y: Int) -> Bool { bytes[y * row + x * 4 + 3] > 200 }
        let middle = w / 2  // the sphere's centre: always in the capsule, the lowest glass on that column
        guard let bottom = (0..<h).last(where: { alpha(middle, $0) }) else { return -1 }
        var top = bottom; while top > 0, alpha(middle, top - 1) { top -= 1 }
        let line = bottom - 58  // where the sides are straight
        var left = middle; while left > 0, alpha(left - 1, line) { left -= 1 }
        var right = middle; while right < w - 1, alpha(right + 1, line) { right += 1 }
        let r = 58.0, cx = Double(left + right) / 2, cy = Double(top + bottom) / 2
        let hx = Double(right - left) / 2 - r, hy = Double(bottom - top) / 2 - r
        var near = 0
        for y in top...bottom { for x in left...right {
            let dx = abs(Double(x) - cx) - hx, dy = abs(Double(y) - cy) - hy
            let depth = r - (hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0))
            guard depth > 10, depth < 28, abs(x - middle) > 60 else { continue }
            let i = y * row + x * 4, red = Int(bytes[i]), green = Int(bytes[i + 1]), blue = Int(bytes[i + 2])
            if min(red, green, blue) > 140, max(red, green, blue) - min(red, green, blue) < 40 { near += 1 }
        } }
        return near
    }

    /// The list of stages opens above the sphere's row: the sphere and the stop button stay where they are when the
    /// list comes, when the user has the mouse, and when the list goes.
    private static func planLayoutTrial(_ pill: Pill) {
        func after(_ work: @escaping (Activity) -> Void) -> (sphere: Int, glass: CGRect) {
            DispatchQueue.main.sync { work(Activity.shared) }
            Thread.sleep(forTimeInterval: 0.8)
            return DispatchQueue.main.sync { (sphereHeight(MainActor.assumeIsolated { pill.testPhoto() }), pill.testLayout().glass.integral) }
        }
        let alone = after { $0.begin(); $0.phase = .live; $0.asked("Note le prix de mon billet"); $0.working("r"); $0.action = "Je lis le prix" }
        let listed = after { $0.planned("r", ["Ouvrir Mail", "Trouver le billet", "Lire le prix", "Le noter dans Dépenses"], why: "Le plus récent."); $0.stageBegins(2, of: "r") }
        let held = after { $0.paused = true; $0.status = L("Tu as la main. Je reprends quand tu t'arrêtes.") }
        let finished = after { $0.paused = false; $0.status = ""; $0.action = ""; $0.stageEnded(true, of: "r"); $0.worked("r"); $0.finishPlan("r"); $0.says("C'est noté.") }
        Thread.sleep(forTimeInterval: 2.5)
        let folded = after { _ in }
        let all = [alone, listed, finished, folded]  // grey while the user has the mouse: its glass says it then
        check("La sphère ne bouge pas quand le plan s'ouvre, avance ou se replie", alone.sphere > 0 && listed.glass.height > folded.glass.height + 60
              && all.allSatisfy { abs($0.sphere - alone.sphere) <= 4 && $0.glass.maxY == alone.glass.maxY }, "hauteurs \(all.map(\.sphere)), verre \(all.map { Int($0.glass.height) })")
        check("Bouger la souris ne replie pas le plan : le stop reste sous elle", held.glass == listed.glass, "\(listed.glass) puis \(held.glass)")
        DispatchQueue.main.sync { let a = Activity.shared; a.begin(); a.phase = .live }
    }

    /// The mouse rests on the stop button: a click there still stops once the list has opened, moved on or folded,
    /// whichever side the capsule opens to.
    private static func stopTrial(_ pill: Pill, photos: String?) {
        let layout = DispatchQueue.main.sync { pill.testLayout() }
        var stops = 0
        DispatchQueue.main.sync { pill.onStop = { stops += 1 } }
        for left in [false, true] {
            func after(_ seconds: Double = 0.8, _ work: @escaping (Activity) -> Void) {
                DispatchQueue.main.sync { work(Activity.shared) }
                Thread.sleep(forTimeInterval: seconds)
            }
            /// The stop button at the outer end of the row: from the sphere's centre to its own, as it is now.
            func stop() -> CGFloat { DispatchQueue.main.sync { (left ? layout.glass.minX + 29 : layout.glass.maxX - 29) - Pill.size.width / 2 } }
            func answers(at x: CGFloat) -> Bool {
                DispatchQueue.main.sync { stops = 0; _ = pill.testDrag(from: x, up: 29, by: .zero) }
                Thread.sleep(forTimeInterval: 0.2)
                return DispatchQueue.main.sync { stops == 1 }
            }
            func photo(_ name: String) {
                guard let photos, let data = DispatchQueue.main.sync(execute: { MainActor.assumeIsolated { pill.testPhoto(opensLeft: left, hover: true) } }) else { return }
                try? data.write(to: URL(fileURLWithPath: photos).appendingPathComponent("\(name)\(left ? " gauche" : "").png"))
            }
            let stages = ["Ouvrir Mail", "Trouver le billet", "Lire le prix", "Le noter dans Dépenses"], side = left ? ", à gauche" : ""
            // The mouse is there before the list opens.
            after { layout.rest(); layout.opensLeft = left; $0.begin(); $0.phase = .live; $0.asked("Note le prix de mon billet"); $0.working("s"); $0.action = "Je clique sur « Billet Paris-Lyon »" }
            let early = stop()
            after { _ in layout.hover = true }
            var opening = [answers(at: early)]
            check("Le stop reste sous la souris quand elle arrive\(side)", opening == [true], "")
            after { $0.planned("s", stages, why: ""); $0.stageBegins(1, of: "s") }
            opening.append(answers(at: early))
            photo("stop plan ouvert")
            after { $0.action = "J'écris" }
            opening.append(answers(at: early))
            let opened = DispatchQueue.main.sync { layout.glass.height > 120 }
            check("Le stop reste sous la souris quand le plan s'ouvre\(side)", opened && opening == [true, true, true], "avant, ouvert, geste suivant : \(opening)")
            // The mouse comes while the list is open, and stays while it folds.
            after(0.8) { _ in layout.hover = false; layout.clicked = false }
            after { _ in layout.hover = true }
            let late = stop()
            var folding = [answers(at: late)]
            after(3.8) { $0.action = ""; $0.stageEnded(true, of: "s"); $0.worked("s"); $0.finishPlan("s"); $0.says("C'est noté.") }
            folding.append(answers(at: late))
            photo("stop plan replie")
            let folded = DispatchQueue.main.sync { layout.glass.height < 80 }
            check("Le stop reste sous la souris quand le plan se replie\(side)", folded && folding == [true, true], "ouvert, replié : \(folding)")
            after { _ in layout.hover = false; layout.clicked = false }
            after { $0.micOn = false }  // both buttons are there already: they stay where they are
            let muted = stop()
            after { _ in layout.hover = true }
            check("Micro coupé, le stop reste aussi sous la souris\(side)", answers(at: muted), "")
            after { $0.micOn = true; layout.hover = false; layout.clicked = false }
            check("La souris partie, la capsule reprend sa largeur\(side)", DispatchQueue.main.sync { layout.glass.width < 300 }, "\(DispatchQueue.main.sync { layout.glass })")
        }
        DispatchQueue.main.sync { pill.onStop = nil; layout.rest(); layout.opensLeft = false; let a = Activity.shared; a.begin(); a.phase = .live }
    }

    /// How far above the bottom of the picture the sphere's centre is, in points: the blue of its column. Its light
    /// moves, so within a few points.
    private static func sphereHeight(_ png: Data?) -> Int {
        guard let image = png.flatMap(NSBitmapImageRep.init(data:))?.cgImage, let bytes = image.dataProvider?.data as Data? else { return -1 }
        let blue = (0..<image.height).filter { y in
            let i = y * image.bytesPerRow + image.width / 2 * 4
            return bytes[i + 3] > 200 && Int(bytes[i + 2]) > Int(bytes[i]) + 70
        }
        guard !blue.isEmpty else { return -1 }
        return (image.height - blue[blue.count / 2]) / 2
    }

    private static func capsuleTrial(offscreen: Bool, photos: String?) {
        let pill = Pill()
        let set: (@escaping (Activity) -> Void) -> Void = { work in DispatchQueue.main.sync { work(Activity.shared) } }
        pill.show()
        Thread.sleep(forTimeInterval: 0.3)
        if offscreen { DispatchQueue.main.sync { pill.testMove(to: NSPoint(x: 2 - Pill.size.width, y: 200)) } }
        // The sample sentences follow the app's language, so the photos can illustrate the English README too.
        let en = Language.code == "en"
        let w: (String, String) -> String = { fr, english in en ? english : fr }
        let states: [(String, (Activity) -> Void)] = [
            ("connexion", { $0.phase = .connecting; $0.status = "Connexion…" }),
            ("ecoute", { $0.phase = .live; $0.status = "À l'écoute"; $0.mic(0.12) }),
            ("tes mots", { $0.heard(w("Décale mon appel avec Sarah à demain 16 h", "Move my call with Sarah to 4 pm tomorrow")) }),
            ("action", { $0.working("a"); $0.heard(w("Décale mon appel avec Sarah à demain 16 h et préviens-la", "Move my call with Sarah to 4 pm tomorrow and let her know")); $0.says(w("Je m'en occupe.", "On it.")); $0.add("action", w("J'ouvre Calendrier", "Opening Calendar")); $0.add("action", w("Je clique sur « Appel avec Sarah »", "Clicking “Call with Sarah”")); $0.action = w("Je déplace le rendez-vous", "Moving the event") }),
            ("reponse", { $0.worked("a"); $0.action = ""; $0.add("action", w("J'écris 16:00", "Typing 16:00")); $0.add("action", w("Je clique sur « Envoyer »", "Clicking “Send”")); $0.says(w("C'est fait : ton appel avec Sarah est demain à 16 h, et elle a reçu la mise à jour.", "Done. Your call with Sarah is tomorrow at 4 pm, and she has the update.")); $0.voice(0.14, seconds: 3) }),
            ("longue", { $0.asked("Explique-moi ce message"); $0.says(String(repeating: "Ce message dit que ton disque est presque plein, et propose de vider la corbeille. ", count: 7)); $0.voice(0.2, seconds: 3) }),
            ("plan", { $0.voiceCut(); $0.asked(w("Trouve le prix de mon billet de train et note-le dans mes dépenses", "Find the price of my train ticket and add it to my expenses")); $0.working("p")
                let stages = [w("Ouvrir Mail", "Open Mail"), w("Trouver le billet de train", "Find the train ticket"), w("Lire le prix", "Read the price"), w("L'ajouter dans Dépenses", "Add it to Expenses")]
                $0.planned("p", stages, why: ""); $0.stageBegins(1, of: "p"); $0.stageEnded(true, of: "p")
                $0.planned("p", stages, why: w("Trois billets : je prends le plus récent.", "Three tickets: I take the latest one."))
                $0.stageBegins(2, of: "p"); $0.action = w("Je clique sur « Billet Paris-Lyon »", "Clicking “Paris-Lyon ticket”") }),
            ("plan souris", { $0.paused = true; $0.status = L("Tu as la main. Je reprends quand tu t'arrêtes.") }),
            ("plan fini", { $0.paused = false; $0.status = ""; $0.action = ""; $0.stageEnded(true, of: "p"); $0.stageBegins(3, of: "p"); $0.stageEnded(true, of: "p"); $0.stageBegins(4, of: "p"); $0.stageEnded(false, of: "p"); $0.worked("p"); $0.finishPlan("p")
                $0.says(w("Ton billet coûte 42 €, mais je n'ai pas pu l'ajouter dans Dépenses.", "Your ticket is €42, but I could not add it to Expenses.")) }),
            ("choix cartes", { $0.voiceCut(); $0.asked(w("Est-ce que mon Mac a une application pour dessiner ?", "Is there an app on my Mac for drawing?"))
                $0.offer(w("Trois apps savent dessiner. Laquelle j'ouvre ?", "Three apps can draw. Which one should I open?"), Choices.make([
                    ["title": "Freeform", "detail": w("Tableau blanc, dessin à main levée", "Whiteboard, freehand drawing"), "app": "Freeform"],
                    ["title": w("Aperçu", "Preview"), "detail": w("Formes et annotations sur une image", "Shapes and notes on an image"), "app": "Preview"],
                    ["title": "Blender", "detail": w("Dessin et modèles en 3D", "3D drawing and models"), "app": "Blender"]])) }),
            ("choix liste", { $0.asked(w("Montre-moi le Mont-Saint-Michel vu du ciel", "Show me Mont-Saint-Michel from above"))
                $0.offer(w("Il y a plusieurs Mont-Saint-Michel. Lequel ?", "There are several places called Mont-Saint-Michel. Which one?"), Choices.make([
                    ["title": "Le Mont-Saint-Michel", "detail": w("L'île et son abbaye, dans la Manche", "The island and its abbey, in Normandy")],
                    ["title": "Mont Saint-Michel de Brasparts", "detail": w("La chapelle des monts d'Arrée, dans le Finistère", "The chapel in the Monts d'Arrée, Brittany")],
                    ["title": "St Michael's Mount", "detail": w("L'île jumelle, en Cornouailles", "Its twin island, in Cornwall")],
                    ["title": "Mont-Saint-Michel (commune)", "detail": w("La commune de la Manche, sur l'île", "The town on the island, in Normandy")]])) }),
            ("confirmation", { $0.dropChoices(); $0.voiceCut(); $0.countdown = (w("J'envoie la mise à jour à Sarah", "Sending the update to Sarah"), 2, 3) }),
            ("micro", { $0.countdown = nil; $0.you = ""; $0.said = ""; $0.micOn = false; $0.status = "Micro coupé" }),
            ("erreur", { $0.failed = true; $0.micOn = true; $0.status = "Micro indisponible : aucun micro trouvé" }),
        ]
        for (name, work) in states {
            set(work)
            line("ETAT \(name) \(DispatchQueue.main.sync { NSApp.windows.first { $0.title == "Talaria" }?.windowNumber ?? 0 })")
            Thread.sleep(forTimeInterval: photos == nil ? 3 : 1.2)
            if let photos, let data = DispatchQueue.main.sync(execute: { MainActor.assumeIsolated { pill.testPhoto() } }) {
                try? data.write(to: URL(fileURLWithPath: photos).appendingPathComponent("\(name).png"))
            }
            // Near the right edge of the screen the capsule opens to the left of the sphere.
            if let photos, ["tes mots", "plan", "choix cartes", "micro"].contains(name),
               let data = DispatchQueue.main.sync(execute: { MainActor.assumeIsolated { pill.testPhoto(opensLeft: true) } }) {
                try? data.write(to: URL(fileURLWithPath: photos).appendingPathComponent("\(name) gauche.png"))
            }
        }
        textTrial(pill, photos: photos)
        planLayoutTrial(pill)
        stopTrial(pill, photos: photos)
        let card = DispatchQueue.main.sync { AccessGuide.testWindow() }
        check("La fenêtre d'aide a sa taille, son icône se prend au premier clic", card.size.width == AccessGuide.width && card.size.height > 200 && card.held, "\(card)")
        for (name, stage, minor) in [("aide invitation", AccessGuide.Stage.invite, 3), ("aide gestes 27.3", .steps(.act), 3), ("aide gestes 27.2", .steps(.act), 2),
                                     ("aide ecran", .steps(.see), 3), ("aide fin", .done, 3)] {
            let data = DispatchQueue.main.sync { MainActor.assumeIsolated { AccessGuide.testPhoto(stage, major: 27, minor: minor) } }
            check("Carte des autorisations dessinée : \(name)", (data?.count ?? 0) > 4_000, "\(data?.count ?? 0) octets")
            if let photos { try? data?.write(to: URL(fileURLWithPath: photos).appendingPathComponent("\(name).png")) }
        }
        // 0.16.0: what the mouse and the keyboard opened does not outlive the request, nor the session.
        let layout = DispatchQueue.main.sync { pill.testLayout() }
        DispatchQueue.main.sync { layout.typing = true; pill.testSubmit("Ouvre Notes") }
        check("Le champ se ferme une fois la demande envoyée", !DispatchQueue.main.sync { layout.typing }, "")
        DispatchQueue.main.sync { layout.hover = true; layout.clicked = true; layout.typing = true }
        pill.hide()
        Thread.sleep(forTimeInterval: 0.5)
        pill.show()
        Thread.sleep(forTimeInterval: 0.5)
        check("Une nouvelle séance repart de la sphère", DispatchQueue.main.sync { !layout.hover && !layout.clicked && !layout.typing }, "")
        // A card above the capsule is not the capsule: clicking it must not hold it open.
        DispatchQueue.main.sync { layout.clicked = false; pill.pressed(at: NSPoint(x: layout.glass.midX, y: 300)) }
        check("Un clic sur une carte ne tient pas la capsule ouverte", !DispatchQueue.main.sync { layout.clicked }, "")
        DispatchQueue.main.sync { pill.pressed(at: NSPoint(x: layout.glass.midX, y: 50)) }
        check("Un clic sur la capsule l'ouvre", DispatchQueue.main.sync { layout.clicked }, "")
        // Dragged by the sphere, it follows the mouse and does not open; pressed without moving, it opens.
        DispatchQueue.main.sync { layout.rest() }
        Thread.sleep(forTimeInterval: 0.6)
        let went = DispatchQueue.main.sync { pill.testDrag(from: 0, by: NSSize(width: -120, height: 80)) }
        check("La capsule suit la souris quand on la glisse", went == NSSize(width: -120, height: 80), "\(went)")
        check("La glisser ne l'ouvre pas", !DispatchQueue.main.sync { layout.clicked }, "")
        let stayed = DispatchQueue.main.sync { pill.testDrag(from: 0, by: NSSize(width: 1, height: 1)) }
        check("Un clic qui tremble reste un clic", stayed == .zero && DispatchQueue.main.sync { layout.clicked }, "\(stayed)")
        // Open, its buttons take a press that trembles; and nothing is dragged while it counts down to a send.
        Thread.sleep(forTimeInterval: 0.6)
        let beside = DispatchQueue.main.sync { layout.glass.midX - Pill.size.width / 2 }
        let button = DispatchQueue.main.sync { pill.testDrag(from: beside, by: NSSize(width: 6, height: 2)) }
        check("Sur les boutons, un clic qui tremble reste un clic", button == .zero, "\(button)")
        pill.countdown("J'envoie : « Bonjour »", left: 3, total: 3)
        Thread.sleep(forTimeInterval: 0.6)
        let counting = DispatchQueue.main.sync { pill.testDrag(from: beside, by: NSSize(width: 40, height: 0)) }
        check("Pendant un compte à rebours, « Annuler » n'est jamais pris pour un glisser", counting == .zero, "\(counting)")
        pill.setState("À l'écoute")
        let desk = NSRect(x: 0, y: 0, width: 1440, height: 900)
        check("Lâchée hors de l'écran, la sphère y revient",
              Pill.settled(NSPoint(x: 1800, y: 100), in: desk) == NSPoint(x: 1411, y: 100)
                  && Pill.settled(NSPoint(x: -300, y: -200), in: desk) == NSPoint(x: 29, y: 0)
                  && Pill.settled(NSPoint(x: 700, y: 890), in: desk).y == 900 - Pill.size.height
                  && Pill.settled(NSPoint(x: 700, y: 100), in: desk) == NSPoint(x: 700, y: 100), "")
        // Left against the edge, it is there again at the next session; the place you gave your own capsule has not moved.
        DispatchQueue.main.sync { Activity.shared.countdown = nil; layout.rest() }
        Thread.sleep(forTimeInterval: 0.6)
        let yours = UserDefaults.standard.string(forKey: "capsulePosition"), was = DispatchQueue.main.sync { pill.testPlace() }
        _ = DispatchQueue.main.sync { pill.testDrag(from: 0, by: NSSize(width: -6000, height: 0)) }
        Thread.sleep(forTimeInterval: 1)
        let left = DispatchQueue.main.sync { pill.testPlace() }
        pill.hide()
        Thread.sleep(forTimeInterval: 0.5)
        pill.show()
        Thread.sleep(forTimeInterval: 0.5)
        let back = DispatchQueue.main.sync { pill.testPlace() }
        check("Laissée contre le bord, elle y est encore à la séance suivante", left != was && back == left, "\(was) → \(left) → \(back)")
        check("Un essai ne déplace pas ta capsule", UserDefaults.standard.string(forKey: "capsulePosition") == yours, "\(yours ?? "nulle part")")
        // Once the request is sent, the keyboard goes back to the app in front.
        let had = DispatchQueue.main.sync { layout.typing = true; return pill.testTakeKeys() }
        DispatchQueue.main.sync { pill.testSubmit("Ouvre Notes") }
        Thread.sleep(forTimeInterval: 0.3)
        if had {
            check("Le clavier est rendu après l'envoi", DispatchQueue.main.sync { !pill.testHasKeys() && pill.testVisible() }, "")
        } else {
            line("  – Le clavier est rendu après l'envoi : non vérifié, aucune fenêtre ne peut le prendre ici (écran verrouillé)")
        }
        // Talaria moved the mouse while the capsule let it through: no « mouse left » came, the capsule checks by itself.
        for inside in [true, false] {
            DispatchQueue.main.sync {
                let at = pill.testPoint(inGlass: inside)
                pill.mouse = { at }
                layout.hover = true; layout.clicked = true
            }
            pill.letThrough(true)
            pill.letThrough(false)
            Thread.sleep(forTimeInterval: 1.2)
            check(inside ? "Après un clic de Talaria, la souris restée dessus la garde ouverte" : "Après un clic de Talaria, la souris partie la replie",
                  DispatchQueue.main.sync { layout.hover == inside && layout.clicked == inside && layout.glass.width > 50 }, "\(DispatchQueue.main.sync { layout.glass })")
        }
        // Its screen removed, the capsule comes back on one that is there.
        let (at, there) = DispatchQueue.main.sync { () -> (NSPoint, Bool) in
            pill.testMove(to: NSPoint(x: 90_000, y: 90_000))
            pill.comeBack()
            let at = pill.testPoint(inGlass: true)
            if offscreen { pill.testMove(to: NSPoint(x: 2 - Pill.size.width, y: 200)) }
            return (at, NSScreen.screens.contains { $0.frame.contains(at) })
        }
        check("Son écran débranché, la capsule revient sur celui qui reste", there, "\(at)")
        // A sphere pushed against the edge of the screen keeps its place from one session to the next.
        let screen = NSRect(x: 0, y: 0, width: 1440, height: 900)
        check("Une sphère contre le bord garde sa place",
              Pill.keeps(NSPoint(x: 30, y: 0), on: [screen]) && Pill.keeps(NSPoint(x: 1410, y: 0), on: [screen])
                  && !Pill.keeps(NSPoint(x: -300, y: 0), on: [screen]), "")
        // The field open under a plan: the row above it still drags, the field does not (a drag there selects words).
        pill.countdown(nil)
        DispatchQueue.main.sync { let a = Activity.shared; a.phase = .live; a.working("g"); a.planned("g", ["Un", "Deux", "Trois"], why: ""); a.stageBegins(1, of: "g"); layout.typing = true }
        Thread.sleep(forTimeInterval: 0.6)
        let byRow = DispatchQueue.main.sync { pill.testDrag(from: 0, up: 75, by: NSSize(width: 0, height: 40)) }
        let byField = DispatchQueue.main.sync { pill.testDrag(from: 60, up: 26, by: NSSize(width: 0, height: 40)) }
        check("Un plan affiché, la sphère se glisse encore et le champ non", byRow.height == 40 && byField == .zero, "\(byRow) / \(byField)")
        // The session failed with the field open: it is gone, the sphere drags the error away.
        DispatchQueue.main.sync { let a = Activity.shared; a.dropPlan(); a.failed = true; a.status = "Le cerveau s'est arrêté"; a.phase = .idle }
        Thread.sleep(forTimeInterval: 0.6)
        let byError = DispatchQueue.main.sync { pill.testDrag(from: 0, by: NSSize(width: 0, height: 40)) }
        check("Une erreur arrivée pendant la saisie se glisse par la sphère", byError.height == 40, "\(byError)")
        DispatchQueue.main.sync { layout.typing = false; let a = Activity.shared; a.failed = false; a.phase = .live; a.worked("g", answering: false) }
        // Left high on a larger screen: it opens whole on this one. The place is given to this run only.
        let defaults = UserDefaults.standard, given = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        let (area, frame) = DispatchQueue.main.sync { () -> (NSRect, NSRect) in
            let area = (NSScreen.main ?? NSScreen.screens.first)?.visibleFrame ?? .zero
            defaults.setVolatileDomain(given.merging(["capsulePosition": NSStringFromPoint(NSPoint(x: area.midX, y: area.maxY - 124))]) { $1 },
                                       forName: UserDefaults.argumentDomain)
            return (area, Pill().testNewPlace())
        }
        defaults.setVolatileDomain(given, forName: UserDefaults.argumentDomain)
        check("Une place gardée d'un écran plus grand reste sur celui-ci", frame.maxY <= area.maxY && frame.minY >= area.minY && frame.midX == area.midX,
              "haut du panneau à \(frame.maxY), écran jusqu'à \(area.maxY)")
    }

    /// A made-up ear: no microphone, no recogniser, no permission.
    private final class FakeEar: Ear {
        var onSound: ((Double) -> Void)?
        var onEnd: ((Heard) -> Void)?
        var isOpen = false, finished = false, dropped = false
        func open() { isOpen = true }
        func finish() { isOpen = false; finished = true }
        func drop() { isOpen = false; dropped = true }
    }

    /// A MacBook Air's screen, as it describes itself, and one without a notch, both far from the real ones.
    private static func airScreen(_ x: CGFloat, hidden: Bool = false) -> TopScreen {
        TopScreen(frame: NSRect(x: x, y: 0, width: 1710, height: 1112), visible: NSRect(x: x, y: hidden ? 0 : 77, width: 1710, height: hidden ? 1112 : 997), safeTop: 37.5,
                  left: NSRect(x: x, y: 1074.5, width: 751, height: 37.5), right: NSRect(x: x + 959, y: 1074.5, width: 751, height: 37.5), bar: 38)
    }
    private static func plainScreen(_ x: CGFloat, hidden: Bool = false) -> TopScreen {
        TopScreen(frame: NSRect(x: x, y: 0, width: 1920, height: 1080), visible: NSRect(x: x, y: 0, width: 1920, height: hidden ? 1080 : 1050), bar: 30)
    }

    /// The top of the screen, and the key held down. On made-up screens far away, with a made-up ear: nothing shows, no
    /// microphone opens.
    private static func topTrial(photos: String?) {
        line("\nLe haut de l'écran")
        placeCases()
        keyCases()
        let edge = DispatchQueue.main.sync { NotchEdge() }
        topCapsule(edge)
        behindTrial(edge, photos: photos)
        hushTrial()
        workTrial(edge)
        if let photos { topPhotos(edge, photos) }
    }

    private static func placeCases() {
        let air = airScreen(0), plain = plainScreen(1710), words = NSSize(width: 438, height: 58)
        check("L'encoche est lue sur l'écran", air.notch == NSRect(x: 751, y: 1074.5, width: 208, height: 37.5) && plain.notch == nil, "\(String(describing: air.notch))")
        check("Le verre pend au milieu, 8 points sous l'encoche ou sous la barre des menus", air.hang(words) == NSRect(x: 636, y: 1008, width: 438, height: 58)
              && plain.hang(words) == NSRect(x: 2451, y: 984, width: 438, height: 58), "\(air.hang(words)), \(plain.hang(words))")
        check("Quand il grandit, son haut ne bouge pas", air.hang(NSSize(width: 505, height: 240)).maxY == air.hang(words).maxY, "")
        check("La barre des menus cachée garde sa place", plainScreen(0, hidden: true).hang(words).maxY == plainScreen(0).hang(words).maxY && airScreen(0, hidden: true).band >= 37.5, "\(airScreen(0, hidden: true).band)")
        check("Sans encoche, la moitié basse de la sphère sort de la barre des menus", plain.half(NSSize(width: 58, height: 58)) == NSRect(x: 2641, y: 1021, width: 58, height: 29), "\(plain.half(NSSize(width: 58, height: 58)))")
        check("… et du bord de l'écran quand la barre est cachée, jamais dans le vide", plainScreen(0, hidden: true).half(NSSize(width: 58, height: 58)).maxY == 1080, "\(plainScreen(0, hidden: true).half(NSSize(width: 58, height: 58)))")
        let near = [NSPoint(x: 855, y: 1030), NSPoint(x: 760, y: 1000), NSPoint(x: 855, y: 1090)], far = [NSPoint(x: 855, y: 960), NSPoint(x: 700, y: 1030), NSPoint(x: 855, y: 1130)]
        check("Assez près de l'encoche, elle s'y range ; plus loin, non", near.allSatisfy(air.takes) && !far.contains(where: air.takes), "")
        let real = DispatchQueue.main.sync { NSScreen.screens.map(TopScreen.init) }
        check("Les écrans de ce Mac se laissent lire", !real.isEmpty && real.allSatisfy { (20...80).contains($0.band) && $0.frame.contains($0.hang(words)) }, "\(real.map(\.band))")
    }

    private static func keyCases() {
        /// The steps told; the clock advances by twentieths of a second as the app's does.
        func steps(_ work: (HeldKey, (_ from: Double, _ to: Double, _ isDown: Bool) -> Void) -> Void) -> [HeldKey.Step] {
            var told: [HeldKey.Step] = []
            let key = HeldKey()
            key.tell = { told.append($0) }
            work(key) { from, to, isDown in for tick in stride(from: from, to: to, by: 0.05) { key.tick(tick, isDown: isDown) } }
            return told
        }
        let cases: [(String, [HeldKey.Step], [HeldKey.Step])] = [
            ("0,39 s : un appui court", [.pressed, .short], steps { $0.down(0); $1(0.05, 0.39, true); $0.up(0.39) }),
            ("0,41 s : la touche est tenue, puis relâchée", [.pressed, .hold, .released], steps { $0.down(0); $1(0.05, 0.401, true); $0.up(0.41) }),
            ("0,41 s, dit en retard par macOS : tenue aussi", [.pressed, .hold, .released], steps { key, _ in key.down(0); key.up(0.41) }),
            ("La touche répétée n'est qu'un seul appui", [.pressed, .hold, .released], steps { $0.down(0); $1(0.05, 0.3, true); $0.down(0.3); $1(0.3, 2, true); $0.down(2); $0.up(2.1) }),
            ("Relâchée sans que macOS le dise : fini quand même", [.pressed, .hold, .released], steps { $0.down(0); $1(0.05, 2, true); $1(2, 2.3, false) }),
            ("Un appui court relâché sans que macOS le dise", [.pressed, .short], steps { $0.down(0); $1(0.05, 0.2, true); $1(0.2, 0.7, false) }),
            ("Une touche que macOS ne laisse pas lire reste tenue", [.pressed, .hold, .released], steps { $0.down(0); $1(0.05, 2, false); $0.up(2) }),
            ("Ni lue ni relâchée : l'appui suivant jette le premier", [.pressed, .hold, .dropped, .pressed], steps { $0.down(0); $1(0.05, 2, false); $0.down(5) }),
            ("Une minute : personne ne la tient", [.pressed, .hold, .stuck], steps { $0.down(0); $1(0.05, 61, true); $0.down(61); $1(61, 70, true); $0.up(70) }),
            ("Après une minute, relâchée, elle remarche", [.pressed, .hold, .stuck, .pressed, .short], steps { $0.down(0); $1(0.05, 61, true); $1(61, 61.3, false); $0.down(62); $0.up(62.2) }),
            ("Plus personne : jeté, et la touche encore tenue ne relance rien", [.pressed, .hold, .dropped], steps { $0.down(0); $1(0.05, 2, true); $0.drop(); $1(2, 3, true); $0.up(3) }),
        ]
        for (name, wanted, told) in cases { check(name, told == wanted, "\(told)") }

        var events: [String] = []
        DispatchQueue.main.sync {
            let send = HotKey.test { down, at in events.append("\(down ? "enfoncée" : "relâchée") \(at)") }
            send(true, 10); send(false, 10.5)
        }
        Thread.sleep(forTimeInterval: 0.1)
        check("macOS dit quand la touche descend et quand elle remonte", DispatchQueue.main.sync { events } == ["enfoncée 10.0", "relâchée 10.5"], "\(events)")
    }

    /// The capsule itself, kept at the top: its window, its widths, in and out by hand.
    private static func topCapsule(_ edge: NotchEdge) {
        let air = airScreen(-9_000), pill = DispatchQueue.main.sync { Pill(edge: edge) }, shared = Activity.shared
        func look<T>(_ work: @escaping () -> T) -> T { DispatchQueue.main.sync(execute: work) }
        func after(_ work: @escaping (Activity) -> Void) -> NSRect { look { work(shared) }; Thread.sleep(forTimeInterval: 1); return look { pill.testPanel()?.frame ?? .zero } }
        var looks: [NotchEdge.Look] = []
        let voice = NSView()
        look {
            edge.screens = { [air] }
            pill.mainScreen = { air }
            pill.allScreens = { looks.append(edge.look); return [air] }
            shared.atTop = true
            edge.update()
        }
        let rest = look { (edge.look, edge.panel) }
        check("Gardée en haut et repliée : le bord de l'encoche, pâle, sous lequel les clics passent",
              rest.0 == .rest && look { rest.1?.ignoresMouseEvents == true && rest.1?.level == .statusBar && rest.1?.frame.insetBy(dx: 14, dy: 0).minX == air.notch?.minX && rest.1?.frame.maxY == 1112 },
              "\(rest.0), \(look { rest.1?.frame ?? .zero })")
        look { edge.screens = { [plainScreen(-9_000)] }; edge.update() }
        check("Sans encoche, aucun bord", look { edge.panel?.isVisible != true }, "")
        look { edge.screens = { [air] }; edge.update() }

        pill.show()
        pill.host(voice)
        let sphere = after { $0.phase = .live; $0.micOn = true }
        check("En haut, sa fenêtre est la sphère et rien d'autre : tout le reste se clique", sphere == air.hang(NSSize(width: 58, height: 58)), "\(sphere)")
        check("Le bord s'éteint quand la capsule est là", look { edge.look == .off && edge.panel?.isVisible != true }, "")
        let voiced = { look { voice.window.map { voice.convert(voice.bounds, to: nil).intersects(NSRect(origin: .zero, size: $0.frame.size)) } ?? false } }
        check("La voix qu'elle héberge reste dans sa fenêtre", voiced(), "")
        var tops = Set<CGFloat>(), spheres = Set<CGFloat>(), widths = Set<CGFloat>()
        for text in ["Oui.", "Ton appel avec Sarah est demain à 16 h.", String(repeating: "Ton appel avec Sarah est demain à 16 h, et elle a reçu la mise à jour. ", count: 3)] {
            let frame = after { $0.asked("x"); $0.says(text) }
            tops.insert(frame.maxY); widths.insert(frame.width); look { _ = spheres.insert(pill.testSphere().x) }
            check("Sa fenêtre suit le verre au point près", look { let glass = pill.testLayout().glass; return abs(frame.height - glass.height) < 1 && abs(frame.width - glass.width) < 1 }, "\(frame.size)")
        }
        check("Les mots changent, ni la sphère ni le stop ne bougent", tops == [1066] && widths == [438] && spheres.count == 1, "\(tops), \(widths), \(spheres)")
        var stops = 0
        look { pill.onStop = { stops += 1 }; pill.testLayout().hover = true }
        let hovered = after { _ in }
        look { let glass = pill.testLayout().glass; _ = pill.testDrag(from: glass.maxX - 29 - Pill.size.width / 2, up: glass.height - 29, by: .zero) }
        Thread.sleep(forTimeInterval: 0.2)
        check("Sous la souris, d'autres boutons, sans que le stop bouge", hovered.width == 438 && hovered.maxY == 1066 && look { stops == 1 }, "\(hovered), \(stops) arrêt(s)")
        look { pill.testLayout().rest() }
        let list = after { $0.offer("Lequel ?", Choices.make([["title": "Un"], ["title": "Deux"], ["title": "Trois"]])) }
        check("Une liste : 505 points, vers le bas", list.width == 505 && list.maxY == 1066 && list.height > 120, "\(list)")
        look { pill.stepAside(true) }
        Thread.sleep(forTimeInterval: 0.6)
        check("Un seul verre à la fois : elle s'efface derrière la sphère de l'autre, sa voix toujours là",
              look { pill.testPanel()?.alphaValue == 0 && pill.testPanel()?.frame == air.hang(NSSize(width: 58, height: 58)) } && voiced(), "\(look { pill.testPanel()?.frame ?? .zero })")
        look { pill.stepAside(false) }
        Thread.sleep(forTimeInterval: 0.6)
        check("Puis elle revient", look { pill.testPanel()?.alphaValue == 1 && pill.testPanel()?.frame.width == 505 }, "")

        // Out by hand, and in again.
        look { Kept["capsulePosition"] = nil; shared.dropChoices(); shared.begin(); shared.phase = .live }
        Thread.sleep(forTimeInterval: 1)
        let before = look { pill.testSphere() }
        look { _ = pill.testDrag(from: 0, by: NSSize(width: 40, height: -400)) }
        Thread.sleep(forTimeInterval: 0.6)
        let free = look { (pill.testSphere(), pill.testPanel()?.frame.size ?? .zero, shared.atTop) }
        check("Tirée vers le bas, elle est libre, sa sphère là où on l'a lâchée", !free.2 && abs(free.0.x - before.x - 40) <= 1 && abs(free.0.y - before.y + 400) <= 1 && free.1 == Pill.size
              && look { Kept["capsuleAtTop"] == nil }, "\(before) puis \(free)")
        let place = look { Kept["capsulePosition"] }
        look { looks = []; _ = pill.testDrag(from: 0, up: 29, by: NSSize(width: -30, height: 400)) }
        Thread.sleep(forTimeInterval: 0.6)
        check("Remontée assez près, le bord s'allume ; lâchée, elle s'y range", looks.contains(.turning) && look { shared.atTop && Kept["capsuleAtTop"] != nil && pill.testPanel()?.frame.maxY == 1066 && edge.look == .off },
              "\(looks), \(look { pill.testPanel()?.frame ?? .zero })")
        check("Son autre place n'est pas perdue", place != nil && look { Kept["capsulePosition"] } == place, "\(place ?? "rien")")
        let said = look { shared.snapshot()["place"] as? String }
        check("La page sait où elle est", said == "top", "\(said ?? "rien")")
        look { pill.hide() }
        Thread.sleep(forTimeInterval: 0.6)
        check("Repliée, le bord de l'encoche revient", look { edge.look == .rest && pill.testPanel()?.isVisible == false }, "\(look { edge.look })")
        look { edge.working = true }
        check("Un travail derrière : le bord tourne", look { edge.look == .turning && edge.panel?.isVisible == true }, "")
        look { edge.working = false; shared.atTop = false; edge.update() }
        check("Posée ailleurs : plus de bord", look { edge.look == .off && edge.panel?.isVisible != true }, "")
        // Where it is put down, nothing changes: the same large window as before.
        look { shared.begin(); shared.phase = .live }
        pill.show()
        Thread.sleep(forTimeInterval: 0.6)
        check("Posée où on veut, sa fenêtre est celle d'avant", look { pill.testPanel()?.frame.size == Pill.size && pill.testPanel()?.hasShadow == false && NSStringFromPoint(NSPoint(x: pill.testPlace().x + 500, y: pill.testPlace().y)) == place },
              "\(look { pill.testPlace() }), \(place ?? "")")
        look { pill.hide() }
    }

    /// The key held down, from the press to the words, with everything that can go wrong on the way.
    private static func behindTrial(_ edge: NotchEdge, photos: String?) {
        func look<T>(_ work: @escaping () -> T) -> T { DispatchQueue.main.sync(execute: work) }
        func wait(_ seconds: Double) { Thread.sleep(forTimeInterval: seconds) }
        var ears: [FakeEar] = [], presses = 0, taken: [String] = [], cancelled = 0, hush: [String] = [], fields = 0, clock = 100.0, down = false
        var ear: FakeEar { ears.first ?? FakeEar() }
        let session = look { SessionController() }
        let behind = look { () -> Behind in
            let behind = Behind(edge: edge)
            behind.pill.mainScreen = { airScreen(-9_000) }
            behind.pill.allScreens = { [airScreen(-9_000)] }
            behind.makeEar = { ears.append(FakeEar()); return ears[ears.count - 1] }
            behind.press = { presses += 1 }
            behind.hush = { on, shown in hush.append(on ? shown ? "coupé" : "sourd" : "écoute") }
            behind.openField = { fields += 1 }
            behind.now = { clock }
            behind.isDown = { down }
            behind.pace = 0.2
            session.onNobody = { [weak behind] in behind?.drop() }
            return behind
        }
        func text() -> String { look { behind.pill.testVisible() ? behind.activity.words.text : "" } }
        func mode() -> Activity.Mode { look { behind.activity.mode } }
        func press() { look { down = true; behind.key(down: true, at: clock); for _ in 0..<2 { clock += 0.05; behind.tick() } } }
        func hold(_ seconds: Double) { look { for _ in 0..<Int(seconds / 0.05) { clock += 0.05; behind.tick() } } }
        func letGo() { look { down = false; behind.key(down: false, at: clock) } }
        func fresh() { look { behind.tuck(); ears = []; presses = 0; taken = []; cancelled = 0; hush = []; fields = 0 }; wait(0.4) }

        press()
        check("Tant que rien ne peut se faire derrière, la touche est l'appui court, tout de suite", look { presses == 1 && ears.isEmpty }, "\(presses)")
        hold(1); letGo()
        check("… et la tenir n'ouvre aucun micro", look { presses == 1 && ears.isEmpty && !behind.pill.testVisible() }, "")

        look { behind.take = { taken.append($0); return nil }; behind.cancel = { cancelled += 1 } }
        fresh()
        press(); hold(0.25)
        check("Avant 0,4 s, rien ne se montre et aucun micro ne s'ouvre", look { presses == 0 && ears.isEmpty && !behind.pill.testVisible() }, "")
        letGo(); wait(0.1)
        check("Un appui court : le même appui qu'avant, au relâchement", look { presses == 1 && ears.isEmpty && !behind.pill.testVisible() && hush.last == "écoute" }, "\(presses), \(hush)")

        fresh()
        press(); hold(0.4); wait(0.1)
        check("Tenue : elle écoute, en haut", look { ears.count == 1 && ear.isOpen } && text() == L("Relâche quand tu as fini."), text())
        check("Grise tant que le micro n'entend pas vraiment", mode() == .idle, "\(mode())")
        look { ear.onSound?(0.1); clock += 0.05; behind.tick() }
        check("Bleue quand il entend", mode() == .listening && look { behind.activity.micLevel > 0 }, "\(mode())")
        hold(0.8)
        check("Plus aucun son : elle ne dit plus qu'elle écoute", mode() == .idle, "\(mode())")
        check("La conversation ouverte n'entend plus, et le dit", look { hush } == ["sourd", "coupé"], "\(look { hush })")
        letGo()
        check("Relâchée : le micro est fermé aussitôt, le son est gardé pour l'écrire", look { !ear.isOpen && ear.finished && !ear.dropped } && mode() == .behind, "\(mode())")
        check("La conversation entend de nouveau", look { hush.last } == "écoute", "\(look { hush })")
        wait(0.5)
        check("Les mots tardent : elle le dit", text() == L("J'écris ce que tu as dit…"), text())
        look { ear.onEnd?(.words(" réponds à Sarah que c'est bon ")) }
        wait(0.1)
        check("Tes mots, tels qu'entendus, et le travail commence", look { taken.count == 1 && behind.activity.words.yours } && text().lowercased().contains("sarah"), "\(look { taken }) — \(text())")
        wait(1)
        check("Lus, ils s'en vont", !look { behind.pill.testVisible() }, "")

        // Every way a hold ends without its release: the microphone closes, the sound is thrown away.
        let ends: [(String, () -> Void)] = [
            ("la session change", { NSWorkspace.shared.notificationCenter.post(name: NSWorkspace.sessionDidResignActiveNotification, object: nil) }),
            ("le Mac s'endort", { NSWorkspace.shared.notificationCenter.post(name: NSWorkspace.willSleepNotification, object: nil) }),
            ("l'écran s'éteint", { NSWorkspace.shared.notificationCenter.post(name: NSWorkspace.screensDidSleepNotification, object: nil) }),
            ("le cerveau meurt", { behind.drop() }),
        ]
        for (name, end) in ends {
            fresh()
            press(); hold(0.6); look(end); wait(0.2)
            let closed = look { ears.count == 1 && !ear.isOpen && ear.dropped && !ear.finished && !behind.pill.testVisible() }
            look { ear.onEnd?(.words("trop tard")) }
            letGo(); wait(0.1)
            check("Le micro se ferme et rien n'est gardé : \(name)", closed && look { taken.isEmpty && presses == 0 && hush.last == "écoute" }, "\(look { hush })")
        }
        fresh()
        press(); hold(1); look { down = false }; hold(0.3)
        check("Relâchée sans que macOS le dise : le micro se ferme", look { ears.count == 1 && ear.finished && !ear.isOpen }, "")
        fresh()
        press(); hold(61); wait(0.1)
        check("Une minute : le micro se ferme, rien n'est gardé, et elle le dit", look { ear.dropped && !ear.isOpen && taken.isEmpty } && text() == L("La touche est restée enfoncée. Je n'ai rien gardé."), text())
        letGo()

        fresh()
        press(); hold(0.6); letGo(); look { ear.onEnd?(.words("")) }; wait(0.1)
        check("Rien entendu : elle dit comment faire", look { taken.isEmpty } && text().replacingOccurrences(of: "\u{a0}", with: " ") == L("Je n'ai rien entendu. Tiens ⌃ Espace pendant que tu parles."), text())
        fresh()
        press(); hold(0.6); look { ear.onEnd?(.noMicrophone(L("Micro indisponible : %@", L("aucun micro trouvé")))) }; wait(0.1); letGo()
        check("Pas de micro : elle le dit, et le relâchement n'y change rien", mode() == .error && look { taken.isEmpty && !ear.finished }, text())
        fresh()
        press(); hold(0.6); look { ear.onEnd?(.cannot) }; wait(0.1)
        let early = look { fields }
        letGo()
        check("Elle ne sait pas écouter dans cette langue : un champ pour écrire, une fois la touche relâchée", early == 0 && look { fields == 1 && behind.activity.line?.field == true } && text() == L("Je ne peux pas encore t'écouter comme ça. Écris-moi ta demande."), text())
        look { behind.pill.testSubmit("Cherche un train pour Lyon") }; wait(0.1)
        check("Écrite, la demande part de même", look { taken == ["Cherche un train pour Lyon"] && behind.activity.line?.field == false }, "\(look { taken })")
        fresh()
        press(); hold(0.6); look { ear.onEnd?(.asks) }; wait(0.4)
        let hidden = look { !behind.pill.testVisible() }
        letGo(); look { ear.onEnd?(.cannot) }; wait(0.1)
        check("macOS pose sa question : elle laisse la place ; refusé, le champ", hidden && look { fields == 1 }, text())

        fresh()
        press(); hold(0.6); letGo(); wait(0.5)
        look { let glass = behind.pill.testLayout().glass; _ = behind.pill.testDrag(from: glass.maxX - 29 - Pill.size.width / 2, up: 29, by: .zero) }; wait(0.3)
        look { ear.onEnd?(.words("trop tard")) }; wait(0.1)
        check("Le carré arrête : ce qui s'écrivait ne part pas", look { taken.isEmpty && ear.dropped && cancelled == 0 } && text() == L("C'est arrêté."), text())
        check("Elle ne se déplace pas à la main", look { let place = behind.pill.testPlace(); _ = behind.pill.testDrag(from: 0, by: NSSize(width: 60, height: -300)); return behind.pill.testPlace() == place }, "")
        look { let glass = behind.pill.testLayout().glass; _ = behind.pill.testDrag(from: glass.maxX - 29 - Pill.size.width / 2, up: 29, by: .zero) }; wait(0.4)
        check("La croix ferme", !look { behind.pill.testVisible() }, text())

        // Kept at the top, the open conversation leaves its place, and hears again only once it has it back.
        fresh()
        look { Activity.shared.atTop = true }
        press(); hold(0.6); letGo(); look { ear.onEnd?(.words("Cherche un train")) }; wait(0.1)
        let deaf = look { hush.last }
        wait(1)
        check("Deux verres en haut : la conversation réentend quand sa capsule revient", deaf == "coupé" && look { hush.last } == "écoute", "\(look { hush })")
        look { Activity.shared.atTop = false }

        // Without a notch, at work.
        look { behind.pill.hangsOn = plainScreen(-9_000); behind.say(.init(mode: .behind, half: true)) }; wait(0.6)
        check("Au travail sans encoche : la moitié basse de la sphère, sous la barre", look { behind.pill.testPanel()?.frame == plainScreen(-9_000).half(NSSize(width: 58, height: 58)) }, "\(look { behind.pill.testPanel()?.frame ?? .zero })")
        look { behind.pill.testLayout().hover = true }; wait(0.5)
        check("La souris dessus ne l'ouvre pas", look { behind.pill.testLayout().glass.size == CGSize(width: 58, height: 58) }, "\(look { behind.pill.testLayout().glass.size })")
        fresh()

        // The four languages: whole, at the width of the words.
        let before = Kept["language"]
        for language in Language.known {
            look { Language.use(language) }
            let lines: [Activity.Line] = [
                .init(mode: .idle, text: L("Relâche quand tu as fini.")), .init(mode: .behind, text: L("J'écris ce que tu as dit…"), button: .stop),
                .init(mode: .muted, text: L("C'est arrêté."), button: .close), .init(mode: .muted, text: L("Je n'ai rien entendu. Tiens ⌃ Espace pendant que tu parles."), button: .close),
                .init(mode: .muted, text: L("La touche est restée enfoncée. Je n'ai rien gardé."), button: .close), .init(mode: .error, text: L("Micro indisponible : %@", L("aucun micro trouvé")), button: .close),
                .init(mode: .muted, text: L("Je ne peux pas encore t'écouter comme ça. Écris-moi ta demande."), button: .close, field: true)]
            for shown in lines {
                look { behind.pill.hangsOn = airScreen(-9_000); behind.say(shown) }; wait(0.7)
                let frame = look { behind.pill.testPanel()?.frame ?? .zero }, needs = Words.height(Words.tied(shown.text))
                check("\(language) : « \(shown.text) »", frame.width == (shown.field ? 505 : 438) && frame.maxY == 1066 && needs <= 62 && frame.height >= max(58, needs + 18) - 1, "\(frame.size), \(needs)")
            }
        }
        look { Language.use(before ?? "fr") }
        fresh()

        check("macOS sait quoi dire quand elle demandera à écouter", Bundle.main.object(forInfoDictionaryKey: "NSSpeechRecognitionUsageDescription") != nil, "")  // without it the app would be stopped
        // What the recogniser is asked for, and what it says after a silence.
        let known = ["fr-CA", "fr-FR", "en-GB", "en-US", "de-AT", "de-DE", "es-ES", "es-MX", "yue-CN"]
        let picked = ["fr", "en", "de-AT", "es-419", "en_GB", "it"].map { MacEar.language($0, among: known) ?? "aucune" }
        check("La langue de Talaria est demandée au Mac", picked == ["fr-FR", "en-US", "de-AT", "es-ES", "en-GB", "aucune"], "\(picked)")
        func said(_ parts: [(String, Bool)]) -> String { var said = Said(); for part in parts { said.hear(part.0, ends: part.1) }; return said.text }
        check("Après un silence, le début n'est ni perdu ni répété", said([("Réponds", false), ("Réponds à Sarah", true), ("que", false), ("que c'est bon", true)]) == "Réponds à Sarah que c'est bon"
              && said([("Réponds", false), ("Réponds à Sarah", true), ("Réponds à Sarah que", false), ("Réponds à Sarah, que c'est bon.", true)]) == "Réponds à Sarah, que c'est bon.", "")
    }

    /// The window they had in front, made up.
    private final class FakeSpot: Spot {
        var there = true, backs = 0
        func seen() -> [String: Any] { ["image": "aW1hZ2U=", "app": "Mail", "title": "Projet Alba"] }
        func comeBack(_ done: @escaping (Bool) -> Void) { backs += 1; done(there) }
    }

    /// Stands in for `hermes talaria brain`: no model, and what it was sent is written down.
    private static let workBrain = """
    import json, sys, threading
    log = open(sys.argv[1], "a")
    def say(m): sys.stdout.write(json.dumps(m) + "\\n"); sys.stdout.flush()
    def later(s, m): threading.Timer(s, say, [m]).start()
    say({"type": "ready", "engine": "gpt-live", **({"behind": True} if len(sys.argv) < 3 else {})})
    for line in sys.stdin:
        log.write(line); log.flush()
        m = json.loads(line); kind, i, text = m["type"], m.get("id", ""), m.get("text", "")
        done = {"type": "done", "id": i, "text": "Fait."}
        if kind == "quit": break
        if kind == "stop_agent": later(0.2, {"type": "announce", "failed": True, "text": "J'ai arrêté ton agent."})
        if kind == "results": say({**done, "text": "C'est un mail sur " + m.get("title", "?"), "personal": True})
        if kind != "task": continue
        if m.get("agent"): say({**done, "text": "", "agent": "started"}); "vite" in text and later(1.2, {"type": "announce", "text": "Le devis B est le moins cher."}); "longuement" in text and later(0.5, {"type": "announce", "text": "# Les trois devis\\n" + "**Devis B** : le moins cher, livré en `10 jours`.\\n" * 20 + "Voir le compa", "missing": 640})
        elif "payer" in text: say({"type": "action", "id": i, "call": {"call_id": "c1", "name": "click", "args": {"label": "Payer 45 €"}}})
        elif "Confie" in text: say({"type": "tool", "id": i, "name": "ask_agent", "about": "", "chars": 10}); say(done); later(2, {"type": "announce", "text": "Ton rapport est prêt."})
        elif "bouton" in text: say({"type": "action", "id": i, "call": {"call_id": "c1", "name": "click", "args": {"label": "Envoyer"}}})
        elif "gestes" in text: say({"type": "actions", "id": i, "calls": [{"call_id": "c1", "name": "scroll", "args": {}}, {"call_id": "c2", "name": "press_keys", "args": {"keys": "cmd+w"}}]})
        elif "mails" in text: say({**done, "text": "", "needs": "screen", "reach": "mail"})
        elif "devis" in text: say({**done, "text": "", "needs": "agent", "order": text}) if not m.get("agent_busy") else say({**done, "text": "", "agent": "busy"})
        elif "fenêtre" in text: later(1, {"type": "look", "id": i})
        elif "adresse" in text: say({**done, "text": "12 rue des Lilas, à Nantes.", "personal": True})
        elif "musées" in text: say({**done, "text": "Il y a deux musées à ce nom. Lequel ?", "choices": [{"title": "Musée des Arts"}, {"title": "Musée de la Mer"}]})
        elif "musée" in text or "Musée" in text: later(0.3, {**done, "text": "Le musée ouvre à 10 h demain."})
        elif "raté" in text: say({"type": "error", "id": i, "error": "le site ne répond pas"})
        elif "meurs" in text: sys.exit(3)
    """

    /// What is asked behind, from the words to what comes back: the gate first.
    private static func workTrial(_ edge: NotchEdge) {
        line("\nCe qui se fait derrière")
        func look<T>(_ work: @escaping () -> T) -> T { DispatchQueue.main.sync(execute: work) }
        func wait(_ seconds: Double) { Thread.sleep(forTimeInterval: seconds) }
        let folder = NSTemporaryDirectory() + "talaria-work-\(getpid())"
        try? FileManager.default.createDirectory(atPath: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(atPath: folder) }
        try? workBrain.write(toFile: folder + "/brain.py", atomically: true, encoding: .utf8)
        let command = ["/usr/bin/python3", "-u", folder + "/brain.py", folder + "/sent"], air = airScreen(-9_000), plain = plainScreen(-9_000)
        var ears: [FakeEar] = [], presses = 0, clock = 100.0, down = false, spot = FakeSpot(), brains: [BrainProcess] = [], away = 0.0, idle = 0.0, full = false, old = false
        let session = look { () -> SessionController in
            let session = SessionController()
            session.dryRun = true
            session.locked = { false }
            session.testSpoken = { _, _ in }
            session.testScreen(air)
            session.testPicture(-600)  // a made-up picture, whenever it wants one
            Activity.shared.begin(); Activity.shared.phase = .idle; Activity.shared.atTop = false
            return session
        }
        let behind = look { () -> Behind in
            let behind = Behind(session, edge: edge)
            behind.pill.mainScreen = { air }
            behind.pill.allScreens = { [air] }
            behind.pill.hangsOn = air
            behind.makeEar = { ears.append(FakeEar()); return ears[ears.count - 1] }
            behind.press = { presses += 1 }
            behind.now = { clock }
            behind.isDown = { down }
            behind.touched = { idle }
            behind.openField = {}  // the keyboard stays where it is
            behind.fullScreen = { full }
            behind.pace = 0.2
            behind.work?.look = { spot }
            behind.work?.clock = { Date(timeIntervalSinceNow: away) }
            behind.work?.makeBrain = { let brain = BrainProcess(); brain.testCommand = command + (old ? ["old"] : []); brains.append(brain); return brain }
            return behind
        }
        func text() -> String { look { behind.pill.testVisible() ? behind.activity.words.text : "" } }
        func mode() -> Activity.Mode { look { behind.activity.mode } }
        func press(_ seconds: Double) { look { down = true; behind.key(down: true, at: clock); for _ in 0..<Int(seconds / 0.05) { clock += 0.05; behind.tick() }; down = false; behind.key(down: false, at: clock) } }
        /// Held, said, let go.
        func ask(_ words: String, reads: Bool = true) { press(0.6); look { ears.last?.onEnd?(.words(words)) }; wait(reads ? 1.1 : 0.1) }
        func until(_ seconds: Double = 5, _ done: () -> Bool) -> Bool { let limit = Date().addingTimeInterval(seconds); while Date() < limit { if done() { return true }; wait(0.05) }; return done() }
        func sent(_ kind: String) -> [[String: Any]] {
            ((try? String(contentsOfFile: folder + "/sent", encoding: .utf8)) ?? "").split(separator: "\n").compactMap { try? JSONSerialization.jsonObject(with: Data($0.utf8)) as? [String: Any] }.filter { $0["type"] as? String == kind }
        }
        func sphere() -> Bool { look { behind.pill.testVisible() && behind.activity.words.text.isEmpty && behind.pill.testLayout().glass.width == 58 } }
        func gone() -> Bool { !look { behind.pill.testVisible() } }
        func click() { look { _ = behind.pill.testDrag(from: 0, up: 29, by: .zero) }; wait(0.3) }
        func square() { look { let glass = behind.pill.testLayout().glass; _ = behind.pill.testDrag(from: glass.maxX - 29 - Pill.size.width / 2, up: glass.height - 29, by: .zero) }; wait(0.2) }
        /// The mouse, that far from the right end of the glass, whatever is there.
        func tap(_ right: CGFloat) { look { let glass = behind.pill.testLayout().glass; _ = behind.pill.testDrag(from: glass.maxX - right - Pill.size.width / 2, up: 29, by: .zero) } }
        func yes() { wait(0.9); look { behind.pill.onYes?(0) } }  // the card has been there a moment
        func no() { look { behind.pill.onCancel?() } }
        func fresh() { look { for number in 0..<200 { behind.withdraw("behind-\(number)") }; behind.tuck(); idle = 0; away = 0; full = false; presses = 0; spot = FakeSpot() }; wait(0.4) }
        let screen = L("J'ai besoin de l'écran quelques secondes."), card = L("Je confie ça à ton agent ? Il peut se servir de tes comptes sans te redemander.")

        // The gate: a gesture asked behind is never made, whichever way it comes.
        for words in ["ferme la fenêtre", "valide", "descends", "clique sur Envoyer", "ouvre Notes", "Trouve le bouton Envoyer", "Fais les gestes qu'il faut"] {
            let before = session.testActions.count
            ask(words)
            let asked = until { text() == screen }
            check("« \(words) » : aucun geste, une question", session.testActions.count == before && asked && mode() == .confirm && look { behind.activity.line?.asks == true }, "\(session.testActions.suffix(from: before)) — \(text())")
            fresh()
        }
        check("Rien ne s'est ouvert devant", look { session.phase == .idle && spot.backs == 0 }, "")

        // Their yes: the same words, in front, once.
        _ = session.testGoLive(brain: command)
        look { session.stop(reason: "") }
        wait(0.4)
        var before = session.testActions.count
        ask("ferme la fenêtre"); _ = until { text() == screen }
        look { spot.there = false }
        yes(); wait(0.4)
        check("Sa fenêtre n'est plus là : elle le dit, et ne fait rien", session.testActions.count == before && look { session.phase == .idle } && text() == L("Je ne retrouve plus la fenêtre dont tu parlais."), text())
        fresh()
        ask("ferme la fenêtre"); _ = until { text() == screen }
        yes(); yes()
        _ = until { session.testActions.count > before }
        wait(0.3)
        check("« Vas-y » : sa fenêtre revient, puis le geste se fait devant, une fois", session.testActions.count == before + 1 && look { spot.backs == 1 && session.phase == .live && Activity.shared.given }, "\(session.testActions.suffix(from: before))")
        let grey = look { () -> (Bool, Activity.Mode) in Activity.shared.action = "Je clique"; defer { Activity.shared.action = "" }; return (Activity.shared.micOn, Activity.shared.mode) }
        check("Sans micro, la sphère de devant reste grise pendant qu'elle agit", grey == (false, .behind), "\(grey)")
        yes(); wait(0.3)
        check("Le même oui ne sert pas deux fois", session.testActions.count == before + 1, "")
        check("La capsule de devant se ferme d'elle-même", until(9) { look { session.phase == .idle } }, "")
        fresh()

        before = session.testActions.count
        ask("ferme la fenêtre", reads: false); _ = until { text() == screen }
        tap(134); wait(0.25); tap(134); wait(0.4)
        check("Un clic déjà parti quand la carte arrive ne dit pas « Vas-y »", session.testActions.count == before && look { spot.backs == 0 } && text() == screen, "\(session.testActions.suffix(from: before)), \(text())")
        wait(0.4); tap(134)
        check("… un clic sur la carte, oui", until { session.testActions.count == before + 1 }, "\(session.testActions.suffix(from: before))")
        look { session.stop(reason: "") }; wait(0.4); fresh()

        // What the capsule in front is about to do is never hidden: neither its seconds, nor its question.
        func front() -> (seen: Bool, left: Int?) { look { (session.testPill().testPanel()?.alphaValue == 1, Activity.shared.countdown?.left) } }
        look { Activity.shared.atTop = true }
        _ = session.testGoLive(brain: command)
        look { session.testGoesLive(); session.testPill().show() }; wait(1)
        before = session.testActions.count
        look { down = true; behind.key(down: true, at: clock); for _ in 0..<12 { clock += 0.05; behind.tick() } }
        look { session.testType("Trouve le bouton Envoyer") }
        wait(4.5)
        let unseen = front(), unsent = session.testActions.count == before
        look { down = false; behind.key(down: false, at: clock); ears.last?.onEnd?(.words("")) }
        var counted: [Int] = []
        let sentThen = until(9) { let now = front(); if now.seen, let left = now.left, counted.last != left { counted.append(left) }; return session.testActions.count > before }
        check("Rangée en haut et cachée par ta demande : elle n'envoie rien ; revenue, ses trois secondes se voient", unsent && !unseen.seen && unseen.left == 3 && sentThen && counted == [3, 2, 1],
              "\(unsent), \(unseen), \(counted), \(session.testActions.suffix(from: before))")
        look { session.testEscape(); behind.tuck() }; wait(0.6)
        before = session.testActions.count
        session.testAskSeconds = 2
        ask("Compare les trois devis"); _ = until { text() == card }
        look { session.testType("Cherche la commande à payer") }
        _ = until { session.testAsking != nil }
        wait(3)
        let number = session.testAsking?.number ?? 0, waits = !front().seen
        no(); _ = until { front().seen }
        look { session.testYes(number) }; wait(0.3)
        let hasty = session.testActions.count
        wait(0.4); look { session.testYes(number) }
        check("Sa question attend de même, et le clic de la carte d'avant ne lui dit pas oui", number != 0 && waits && hasty == before && until { session.testActions.count == before + 1 }, "\(number), \(waits), \(hasty - before), \(session.testActions.suffix(from: before))")
        session.testAskSeconds = 60
        look { session.stepAside(true); session.setPlace("free") }
        let free = front().seen
        look { session.setPlace("top") }
        let under = front().seen
        look { session.stepAside(false) }
        check("Changée de place pendant qu'elle est cachée : là où on la voit, elle se voit", free && !under && front().seen, "\(free), \(under)")
        look { session.stop(reason: "") }; wait(0.6)
        look { Activity.shared.atTop = false }; fresh()

        before = session.testActions.count
        ask("ferme la fenêtre"); _ = until { text() == screen }
        no(); wait(0.5)
        check("« Plus tard » : la sphère cuivrée, seule", sphere() && mode() == .confirm && session.testActions.count == before, "\(mode()), \(text())")
        click()
        check("Un clic rouvre la question", text() == screen, text())
        look { NSWorkspace.shared.notificationCenter.post(name: NSWorkspace.screensDidSleepNotification, object: nil) }; wait(0.4)
        yes(); wait(0.3)
        check("Plus personne devant l'écran : c'est non", gone() && session.testActions.count == before, text())
        fresh()
        for words in ["stop", "annule", "laisse tomber"] {
            ask("ferme la fenêtre"); _ = until { text() == screen }
            no(); wait(0.5)
            ask(words, reads: false)
            let said = text() == L("C'est arrêté.")
            wait(1.2)
            check("« Plus tard », puis « \(words) » : la question s'en va pour de bon", said && gone(), "\(said), \(mode()), \(text())")
            fresh()
        }
        look { Activity.shared.phase = .live; Activity.shared.countdown = ("Envoyer ?", 3, 3) }
        ask("ferme la fenêtre"); wait(0.4)
        let waited = gone()
        look { Activity.shared.countdown = nil; Activity.shared.phase = .idle }
        check("Elle agit déjà devant : la question attend son tour", waited && until { text() == screen }, "\(waited)")
        fresh()
        ask("prends l'écran et descends", reads: false)
        check("« Prends l'écran et… » : pas de question", until { session.testActions.count > before || !sent("task").filter { ($0["text"] as? String ?? "").lowercased().hasPrefix("prends") && $0["behind"] == nil }.isEmpty } && text() != screen, "")
        look { session.stop(reason: "") }; wait(0.4)
        fresh()

        // An answer, and what left the Mac for it.
        ask("À quelle heure ouvre le musée demain ?", reads: false)
        let told = sent("task").last ?? [:]
        check("La demande part seule : ni image, ni fenêtre, ni mémoire", Set(told.keys) == ["type", "id", "text", "behind"] && told["text"] as? String == "À quelle heure ouvre le musée demain ?" && sent("results").isEmpty, "\(told.keys.sorted())")
        check("La réponse vient en haut, avec sa croix", until { text() == "Le musée ouvre à 10 h demain." } && mode() == .muted && look { behind.activity.line?.button == .close }, text())
        wait(1.2)
        check("Lue, elle s'en va", gone(), text())
        fresh()
        look { idle = 999 }
        ask("À quelle heure ouvre le musée demain ?"); _ = until { !text().isEmpty }
        check("Personne n'a touché au Mac : la sphère grise reste", until { sphere() } && mode() == .muted, "\(mode())")
        look { idle = 0 }
        click()
        check("Un clic la rouvre", text() == "Le musée ouvre à 10 h demain.", text())
        fresh()
        ask("À quelle heure ouvre le musée demain ?", reads: false)
        look { away = 40 }
        check("Après 30 s : la sphère seule, sans un mot", until { sphere() } && mode() == .muted, "\(text())")
        wait(1.5)
        check("… et elle attend", sphere(), "")
        click()
        check("… jusqu'au clic", text() == "Le musée ouvre à 10 h demain.", text())
        fresh()
        look { full = true }
        ask("À quelle heure ouvre le musée demain ?")
        let quick = until { text() == "Le musée ouvre à 10 h demain." }
        fresh()
        look { full = true }
        ask("À quelle heure ouvre le musée demain ?", reads: false)
        look { away = 40 }; wait(1.4)
        let hidden = gone()
        look { full = false }
        check("En plein écran, la réponse rapide vient ; la tardive attend qu'on en sorte", quick && hidden && until { sphere() }, "\(quick), \(hidden)")
        look { full = true }; wait(0.6)
        let left = gone()
        press(0.1); wait(0.2)
        check("… ou l'appui court", left && look { presses == 0 } && text() == "Le musée ouvre à 10 h demain.", "\(left), \(text())")
        fresh()

        ask("C'est quoi mon adresse ?")
        let neutral = L("J'ai ta réponse. Clique pour la lire.")
        let first = until { text() == neutral }
        click()
        check("Une réponse personnelle attend un clic", first && text() == "12 rue des Lilas, à Nantes.", text())
        fresh()
        ask("Que dit cette fenêtre ?")
        let looking = until { text() == L("Je regarde ta fenêtre…") } || !sent("results").isEmpty
        _ = until { text() == neutral }
        let picture = sent("results").last ?? [:]
        check("Elle regarde la fenêtre seulement si la demande en parle, et le dit", looking && picture["title"] as? String == "Projet Alba" && picture["image"] != nil && sent("results").count == 1, "\(picture.keys.sorted())")
        click()
        check("… puis sa réponse attend un clic", text() == "C'est un mail sur Projet Alba", text())
        fresh()
        ask("Lis mes mails")
        check("Ce qu'elle n'atteint pas d'ici : elle le dit et propose l'écran", until { text() == L("D'ici, je n'ai pas accès à tes mails. Je regarde à l'écran ?") } && mode() == .confirm, text())
        fresh()
        ask("Un essai raté")
        check("Un échec se dit", until { text() == L("Je n'y arrive pas : %@.", "le site ne répond pas") } && mode() == .error, text())
        fresh()

        // A list, and the words that answer it.
        ask("Quand ouvrent les musées ?")
        _ = until { look { behind.activity.choices.count == 2 } }
        look { behind.pill.onChoose?(2) }
        check("Un choix cliqué part avec sa question", until { (sent("task").last?["before"] as? [String: Any])?["said"] as? String == "Quand ouvrent les musées ?" } && sent("task").last?["text"] as? String == "2. Musée de la Mer", "\(sent("task").last ?? [:])")
        check("… et sa réponse revient", until { text() == "Le musée ouvre à 10 h demain." }, text())
        fresh()
        ask("Quand ouvrent les musées ?")
        _ = until { look { behind.activity.choices.count == 2 } }
        square()
        check("Le carré ferme la liste", text() == L("C'est arrêté.") && look { behind.activity.choices.isEmpty && behind.asking == nil }, text())
        ask("Quand ouvrent les musées ?")
        _ = until { look { behind.activity.choices.count == 2 } }
        ask("le premier", reads: false)
        check("Dit à voix haute, de même", until { sent("task").last?["text"] as? String == "1. Musée des Arts" }, "\(sent("task").last ?? [:])")
        wait(1); fresh()

        // One at work, one that waits, no third; what stops them; where they stand.
        ask("Une demande lente")
        check("Au travail : le bord de l'encoche tourne, rien d'autre", gone() && look { edge.look == .turning }, "\(look { edge.look }), \(text())")
        look { behind.pill.mainScreen = { plain }; behind.pill.hangsOn = plain; behind.tuck() }; wait(0.6)
        let half = look { behind.pill.testPanel()?.frame == plain.half(NSSize(width: 58, height: 58)) && behind.activity.line?.half == true }
        look { full = true }; wait(0.8)
        let film = gone()
        look { full = false }
        check("… rien par-dessus une app en plein écran, et elle revient après", film && until { look { behind.pill.testVisible() && behind.activity.line?.half == true } }, "\(film)")
        wait(0.4)
        look { _ = behind.pill.testDrag(from: 0, up: 15, by: .zero) }; wait(0.3)
        let status = L("Je m'en occupe : « %@ »", "Une demande lente")
        check("Sans encoche, la moitié de la sphère ; un clic dit où ça en est", half && text() == status, "\(half), \(text())")
        look { behind.pill.mainScreen = { air }; behind.pill.hangsOn = air; behind.tuck() }; wait(0.4)
        press(0.1); wait(0.2)
        let stands = text() == status && look { presses == 0 }
        press(0.1); wait(0.2)
        check("Un appui court pendant le travail dit où ça en est ; le suivant ouvre la capsule", stands && look { presses == 1 } && gone(), "\(stands), \(presses)")
        ask("À quelle heure ouvre le musée demain ?")
        check("Une deuxième demande attend, et elle le dit", until { text() == L("Je finis la demande d'avant, puis je m'occupe de celle-ci.") }, text())
        ask("Encore une autre")
        check("La troisième est refusée, avec des mots", until { text() == L("J'en ai déjà deux. Redemande-moi dans un instant.") }, text())
        let slow = sent("task").last?["text"] as? String
        look { behind.tuck() }; wait(0.3)
        press(0.1); wait(0.2); square()
        let stopped = text() == L("C'est arrêté.")
        check("Le carré arrête ce qui est écrit à côté, et la suivante part", slow == "Une demande lente" && stopped && !sent("cancel").isEmpty && until { text() == "Le musée ouvre à 10 h demain." }, "\(slow ?? ""), \(stopped), \(text())")
        fresh()
        ask("À quelle heure ouvre le musée demain ?", reads: false); square()
        wait(1.2)
        check("Arrêtée sous tes mots, sa réponse ne vient pas", gone(), text())
        fresh()

        // The agent.
        ask("Compare les trois devis")
        let honest = until { text() == card }
        no(); wait(0.4)
        check("Un long travail : la question d'abord ; non, c'est non", honest && gone() && sent("task").allSatisfy { $0["agent"] == nil }, text())
        ask("Compare les trois devis"); _ = until { text() == card }
        yes()
        check("Oui : ton agent commence, le bord tourne", until { sent("task").last?["agent"] as? String == "Compare les trois devis" && look { edge.look == .turning } }, "\(sent("task").last ?? [:])")
        before = session.testActions.count
        var door = look { session.errand("Trouve le bouton Envoyer") }
        wait(0.6)
        check("Ce qu'il demande à Talaria de faire à l'écran est refusé", door["ok"] as? Bool == false && door["error"] as? String == "behind" && session.testActions.count == before && look { session.phase == .idle }, "\(door), \(session.testActions.suffix(from: before))")
        look { session.stop(reason: "") }; wait(0.4)
        look { away = 250 }
        press(0.1); wait(0.2)
        check("Où il en est", text() == L("Ton agent travaille depuis %@ min : « %@ »", "4", "Compare les trois devis"), text())
        look { away = 0; behind.tuck() }; wait(0.3)
        ask("À quelle heure ouvre le musée demain ?")
        check("Une question courte passe à côté", until { text() == "Le musée ouvre à 10 h demain." }, text())
        fresh()
        ask("Compare aussi les deux autres devis")
        check("Un seul travail à la fois pour l'agent", until { text() == L("Ton agent travaille encore. Redemande-moi quand il a fini.") }, text())
        fresh()
        press(0.1); wait(0.2); square()
        check("Le carré arrête l'agent", text() == L("J'ai arrêté ton agent.") && until { !sent("stop_agent").isEmpty }, text())
        door = look { session.errand("Rien") }
        look { session.stop(reason: "") }
        look { away = 40 }
        let reopened = look { session.errand("Rien") }
        look { session.stop(reason: ""); away = 0 }
        check("À peine arrêté, il peut finir son geste : toujours refusé ; puis la porte rouvre", door["error"] as? String == "behind" && reopened["ok"] as? Bool == true, "\(door), \(reopened)")
        wait(1.3)
        check("… et rien ne revient de lui", gone() && look { edge.look != .turning }, "\(text()), \(look { edge.look })")
        ask("Compare vite les devis"); _ = until { text() == card }
        yes()
        let answered = until { text() == neutral }
        click()
        check("Sa réponse attend un clic", answered && text() == "Le devis B est le moins cher.", text())
        fresh()
        ask("Compare les trois devis"); _ = until { text() == card }
        yes(); _ = until { look { edge.look == .turning } }
        look { NSWorkspace.shared.notificationCenter.post(name: NSWorkspace.willSleepNotification, object: nil) }
        look { brains.last?.send(["type": "stop_agent"]) }  // it fails, whatever the reason
        check("Arrêté pendant la veille : elle le dit", until { text() == L("Ton agent s'est arrêté pendant la veille. Regarde ce qu'il a déjà fait.") } && mode() == .error, text())
        fresh()

        before = session.testActions.count
        ask("Compare les trois devis", reads: false); ask("ferme la fenêtre")
        _ = until { text() == card }
        wait(0.9); tap(114)
        let second = until(2) { text() == screen }
        wait(0.1); tap(114); wait(0.6)
        check("Un double-clic sur « Oui » ne dit pas « Vas-y » à la carte d'après", second && session.testActions.count == before && look { spot.backs == 0 } && text() == screen, "\(second), \(session.testActions.suffix(from: before)), \(text())")
        look { session.stop(reason: "") }; wait(0.4)
        // The agent works, and a question was put off after it.
        no(); wait(0.4)
        ask("stop", reads: false)
        let one = text(); wait(1.2)
        check("« Stop » arrête l'agent, et la question remise à plus tard ne revient pas", one == L("J'ai arrêté ton agent.") && gone() && look { edge.look != .turning }, "\(one), \(mode()), \(text())")
        fresh()

        // The long answer of the agent.
        ask("Compare longuement les devis"); _ = until { text() == card }
        yes(); _ = until { text() == neutral }
        look { behind.pace = 0.05 }
        click()
        func scroll(_ view: NSView?) -> NSScrollView? { (view as? NSScrollView) ?? view?.subviews.lazy.compactMap(scroll).first }
        wait(0.4)
        let shown = text(), at = look { scroll(behind.pill.testPanel()?.contentView)?.documentVisibleRect ?? .null }
        check("Une longue réponse s'ouvre à son début", at.minY <= 0 && at.height > 100, "\(at)")
        check("… sans signes de mise en forme", shown.hasPrefix("Les trois devis\nDevis B : le moins cher, livré en 10 jours.") && !shown.contains("*") && !shown.contains("`"), String(shown.prefix(80)))
        check("… coupée, elle le dit", shown.hasSuffix("Voir le…\n" + L("La suite est dans Hermes.")), String(shown.suffix(60)))
        wait(0.8)
        check("… et reste le temps de la lire", text() == shown, "\(shown.count) caractères")
        check("… puis s'en va", until(6) { gone() }, "")
        look { behind.pace = 0.2 }
        fresh()

        let marked = "```\n## Prix\n| Devis | Prix |\n|---|---:|\n| **A** | 990 € |\n```\n---\n* un [lien](https://example.com)\n- `ls | wc`\n-12 °C, 3 * 4 * 5, mon_fichier_a"
        check("Le tableau et la liste d'un agent se lisent", Work.unmarked(marked) == "Prix\nDevis · Prix\nA · 990 €\n• un lien\n• ls | wc\n-12 °C, 3 * 4 * 5, mon_fichier_a", Work.unmarked(marked))

        // « Stop », heard late, while the key is held again.
        press(0.6)
        let older = look { ears[ears.count - 1] }
        look { down = true; behind.key(down: true, at: clock); for _ in 0..<12 { clock += 0.05; behind.tick() }; ears.last?.onSound?(0.2); older.onEnd?(.words("stop")) }
        var listens = true
        for _ in 0..<12 {
            wait(0.1)
            look { clock += 0.05; behind.tick(); ears.last?.onSound?(0.2) }
            listens = listens && text() == L("Relâche quand tu as fini.") && mode() == .listening
        }
        check("Le micro ouvert, « stop » du premier appui ne cache pas la sphère qui écoute", listens && look { ears.last?.isOpen == true }, "\(mode()), \(text())")
        look { down = false; behind.key(down: false, at: clock); ears.last?.onEnd?(.words("")) }; wait(0.2)
        fresh()

        // Each request speaks of the window that was there when its key went down.
        let before1 = spot, after1 = FakeSpot()
        look { down = true; behind.key(down: true, at: clock); for _ in 0..<12 { clock += 0.05; behind.tick() }; down = false; behind.key(down: false, at: clock) }
        let late = look { ears[ears.count - 1] }
        look { spot = after1 }
        press(0.6)
        look { late.onEnd?(.words("ferme la fenêtre")); ears.last?.onEnd?(.words("")) }
        _ = until { text() == screen }
        look { before1.there = false }
        yes(); wait(0.3)
        check("Dits en retard, les mots parlent encore de leur fenêtre", look { before1.backs == 1 && after1.backs == 0 }, "\(before1.backs), \(after1.backs)")
        fresh()
        press(0.6); look { ears.last?.onEnd?(.cannot); behind.pill.testSubmit("ferme la fenêtre") }
        _ = until { text() == screen }
        look { spot.there = false }
        yes(); wait(0.3)
        check("Écrite, la demande aussi", look { spot.backs == 1 }, "\(look { spot.backs })")
        fresh()

        // What is done in front never ends what works behind.
        ask("Une demande lente")
        let own = brains.count
        _ = session.testGoLive(brain: command)
        look { session.testType("Confie le rapport") }
        let handed = until { look { Activity.shared.agent } }
        look { session.stop(reason: "") }
        wait(0.3)
        let goes = look { edge.look == .turning }
        check("La capsule se ferme : le travail de derrière et l'agent continuent", handed && goes && until { text() == neutral } && brains.count == own && look { brains.last?.isRunning == true }, "\(handed), \(goes), \(text())")
        click()
        check("… et la réponse de l'agent arrive", text() == "Ton rapport est prêt.", text())
        look { behind.tuck() }; wait(0.3)
        press(0.1); wait(0.2); square(); fresh()

        // Its brain dies, or is too old.
        ask("Et maintenant meurs")
        check("Son cerveau s'arrête : elle le dit", until { mode() == .error && !text().isEmpty }, text())
        fresh()
        ask("À quelle heure ouvre le musée demain ?")
        check("… et la demande suivante marche", until { text() == "Le musée ouvre à 10 h demain." }, text())
        fresh()
        look { down = true; behind.key(down: true, at: clock); for _ in 0..<10 { clock += 0.05; behind.tick() } }
        let open = look { ears.last?.isOpen == true }
        look { brains.last?.send(["type": "task", "id": "x", "text": "meurs"]) }
        check("Il meurt pendant que tu parles : le micro se ferme", open && until { look { ears.last?.isOpen == false && ears.last?.dropped == true } }, "")
        look { down = false; behind.key(down: false, at: clock) }; wait(0.3)
        fresh()
        look { old = true }
        ask("À quelle heure ouvre le musée demain ?")
        check("Un plugin d'avant : elle le dit au lieu d'agir", until { text() == L("Je n'y arrive pas : %@.", L("mets le plugin Talaria à jour")) } && session.testActions.count >= before, text())
        look { old = false }
        fresh()
        check("Tout ce qui a été demandé derrière l'a dit", sent("task").allSatisfy { !($0["id"] as? String ?? "").hasPrefix("behind") || $0["behind"] as? Bool == true }, "")
        look { behind.work?.end(); Activity.shared.phase = .idle }

        // Every sentence whole, in the four languages.
        let kept = Kept["language"]
        for language in Language.known {
            look { Language.use(language) }
            let cards: [(String, String, String)] = [
                (L("J'ai besoin de l'écran quelques secondes."), L("Vas-y"), L("Plus tard")), (L("D'ici, je n'ai pas accès à tes mails. Je regarde à l'écran ?"), L("Vas-y"), L("Plus tard")),
                (L("D'ici, je n'ai pas accès à tes messages. Je regarde à l'écran ?"), L("Vas-y"), L("Plus tard")), (L("Je confie ça à ton agent ? Il peut se servir de tes comptes sans te redemander."), L("Oui"), L("Non"))]
            for (words, yes, no) in cards {
                look { behind.pill.hangsOn = air; behind.say(.init(mode: .confirm, text: words, button: .answers(yes, no))) }; wait(0.7)
                let frame = look { behind.pill.testPanel()?.frame ?? .zero }
                check("\(language) : « \(words) »", frame.width == 505 && frame.maxY == 1066 && frame.height <= 78, "\(frame.size)")
            }
            let lines = [L("J'ai ta réponse. Clique pour la lire."), L("Je regarde ta fenêtre…"), L("Je finis la demande d'avant, puis je m'occupe de celle-ci."), L("J'en ai déjà deux. Redemande-moi dans un instant."),
                         L("Ton agent travaille encore. Redemande-moi quand il a fini."), L("Ton agent s'est arrêté pendant la veille. Regarde ce qu'il a déjà fait."), L("Je ne retrouve plus la fenêtre dont tu parlais."),
                         L("Ton agent n'a pas pu finir. Redemande-le-moi et je le relance."), L("La conversation est en train de s'ouvrir. Redemande-moi dans un instant.")]
            let tall = lines.filter { Words.height(Words.tied($0)) > 62 }
            check("\(language) : les lignes tiennent en trois lignes au plus", tall.isEmpty, "\(tall)")
        }
        look { Language.use(kept ?? "fr"); behind.tuck() }
        wait(0.4)
    }

    /// The open conversation while the key is held: its microphone, and what its capsule says of it.
    private static func hushTrial() {
        let session = DispatchQueue.main.sync { () -> SessionController in let s = SessionController(); s.dryRun = true; Activity.shared.begin(); s.testGoesLive(); return s }
        func state(_ work: @escaping () -> Void) -> [Bool] {
            DispatchQueue.main.sync(execute: work)
            Thread.sleep(forTimeInterval: 0.2)
            return DispatchQueue.main.sync { [session.testVoiceMuted(), Activity.shared.micOn] }
        }
        let all = [state { session.hush(true, shown: false) }, state { session.hush(true, shown: true) }, state { session.hush(false, shown: true) }]
        check("La touche tenue coupe le micro de la conversation, puis le rend", all == [[true, true], [true, false], [false, true]], "\(all)")
        let off = [state { session.toggleMic() }, state { session.hush(true, shown: true) }, state { session.hush(false, shown: true) }]
        check("Coupé par toi, il le reste", off.allSatisfy { $0 == [true, false] }, "\(off)")
        DispatchQueue.main.sync { session.stop(reason: "") }
    }

    /// What it looks like, on two made-up screens (with a notch, without), over a light and a dark window.
    private static func topPhotos(_ edge: NotchEdge, _ folder: String) {
        let air = airScreen(-9_000), plain = plainScreen(-9_000)
        func scene(_ screen: TopScreen, dark: Bool, light: NotchEdge.Look, view: AnyView?, half: Bool = false, lower: CGFloat = 0, height: CGFloat) -> some View {
            let ink = dark ? Color.white : Color.black, bar = screen.frame.maxY - screen.visible.maxY, top = half ? bar - 29 : screen.band + TopScreen.gap + lower
            return ZStack(alignment: .top) {
                LinearGradient(colors: dark ? [Color(red: 0.10, green: 0.13, blue: 0.22), Color(red: 0.05, green: 0.06, blue: 0.1)] : [Color(red: 0.55, green: 0.72, blue: 0.9), Color(red: 0.86, green: 0.9, blue: 0.95)], startPoint: .top, endPoint: .bottom)
                VStack(alignment: .leading, spacing: 12) {
                    ForEach(0..<9, id: \.self) { row in RoundedRectangle(cornerRadius: 3).fill(ink.opacity(0.16)).frame(width: [520, 600, 470, 560, 380, 590, 500, 420, 610][row], height: 9) }
                }
                .padding(28).frame(width: 690, alignment: .topLeading)
                .background(dark ? Color(white: 0.13) : .white, in: RoundedRectangle(cornerRadius: 11)).padding(.top, screen.band + 6)
                if bar > 0 { HStack(spacing: 16) { Text("Mail").bold(); Text("Fichier"); Text("Édition"); Spacer(); Text("mar. 22 déc.  09:41") }
                    .font(.system(size: 13)).foregroundStyle(ink.opacity(0.85)).padding(.horizontal, 14).frame(height: screen.band).background(dark ? Color.black.opacity(0.35) : Color.white.opacity(0.45)) }
                if let view {
                    view.offset(y: top).frame(width: 720, height: height, alignment: .top).mask(alignment: .bottom) { Rectangle().frame(height: height - (half ? bar : 0)) }
                }
                if let notch = screen.notch {
                    UnevenRoundedRectangle(bottomLeadingRadius: 10, bottomTrailingRadius: 10).fill(.black).frame(width: notch.width, height: notch.height)
                    if light != .off { EdgeView(turning: light == .turning).frame(width: notch.width + 2 * EdgeView.margin, height: notch.height + EdgeView.margin) }
                }
            }
            .frame(width: 720, height: height, alignment: .top).clipped()
        }
        func photo(_ name: String, edge light: NotchEdge.Look = .off, half: Bool = false, lower: CGFloat = 0, height: CGFloat = 150, screens: [TopScreen]? = nil, _ view: @escaping () -> AnyView?) {
            let data = DispatchQueue.main.sync { MainActor.assumeIsolated {
                Pill.picture(VStack(spacing: 6) { ForEach(Array((screens ?? [air, plain]).enumerated()), id: \.offset) { _, screen in
                    HStack(spacing: 6) { ForEach([false, true], id: \.self) { dark in scene(screen, dark: dark, light: light, view: view(), half: half, lower: lower, height: height) } }
                } })
            } }
            check("Dessin : \(name)", (data?.count ?? 0) > 20_000, "\(data?.count ?? 0) octets")
            try? data?.write(to: URL(fileURLWithPath: folder).appendingPathComponent("\(name).png"))
        }
        let told = DispatchQueue.main.sync { () -> (Pill, Activity) in
            let activity = Activity()
            activity.phase = .live
            let pill = Pill(activity: activity, second: true, edge: edge)
            pill.mainScreen = { air }
            _ = pill.testNewPlace()
            return (pill, activity)
        }
        func line(_ name: String, _ line: Activity.Line, typing: Bool = false, edge: NotchEdge.Look = .off, height: CGFloat = 150, screens: [TopScreen]? = nil) {
            DispatchQueue.main.sync { told.1.line = line; if line.mode == .listening { for _ in 0..<4 { told.1.mic(0.12) } } }
            Thread.sleep(forTimeInterval: 0.3)
            photo(name, edge: edge, half: line.half, height: height, screens: screens) { AnyView(told.0.testView(typing: typing)) }
        }
        photo("01 gardée en haut, au repos", edge: .rest, height: 110, screens: [air]) { nil }
        photo("02 au travail, bord qui tourne", edge: .turning, height: 110, screens: [air]) { nil }
        line("03 au travail, sans encoche", .init(mode: .behind, half: true), height: 110, screens: [plain])
        line("04 tenue, le micro s'ouvre", .init(mode: .idle, text: L("Relâche quand tu as fini.")))
        line("05 tenue, elle entend", .init(mode: .listening, text: L("Relâche quand tu as fini.")))
        line("06 relâchée", .init(mode: .behind, button: .stop))
        line("07 les mots tardent", .init(mode: .behind, text: L("J'écris ce que tu as dit…"), button: .stop))
        line("08 tes mots", .init(mode: .behind, text: "Trouve un train pour Lyon demain matin, et dis-moi lequel arrive avant dix heures", yours: true, button: .stop))
        line("09 arrêtée", .init(mode: .muted, text: L("C'est arrêté."), button: .close))
        line("10 rien entendu", .init(mode: .muted, text: L("Je n'ai rien entendu. Tiens ⌃ Espace pendant que tu parles."), button: .close))
        line("11 touche restée enfoncée", .init(mode: .muted, text: L("La touche est restée enfoncée. Je n'ai rien gardé."), button: .close))
        line("12 pas de micro", .init(mode: .error, text: L("Micro indisponible : %@", L("aucun micro trouvé")), button: .close))
        line("13 à écrire", .init(mode: .muted, text: L("Je ne peux pas encore t'écouter comme ça. Écris-moi ta demande."), button: .close, field: true), typing: true, height: 180)
        // What is done behind, and what comes back.
        let screen = Activity.Line.Button.answers(L("Vas-y"), L("Plus tard"))
        line("30 elle regarde ta fenêtre", .init(mode: .behind, text: L("Je regarde ta fenêtre…"), button: .stop))
        line("31 où ça en est", .init(mode: .behind, text: L("Je m'en occupe : « %@ »", "À quelle heure ouvre le musée demain ?"), button: .stop))
        line("32 où en est ton agent", .init(mode: .behind, text: L("Ton agent travaille depuis %@ min : « %@ »", "4", "Compare les trois devis"), button: .stop))
        line("33 la réponse", .init(mode: .muted, text: "Le musée ouvre à 10 h demain. La dernière entrée est à 17 h 15.", button: .close))
        line("34 une réponse personnelle", .init(mode: .muted, text: L("J'ai ta réponse. Clique pour la lire."), button: .close))
        line("35 une réponse tardive", .init(mode: .muted))
        line("36 besoin de l'écran", .init(mode: .confirm, text: L("J'ai besoin de l'écran quelques secondes."), button: screen))
        line("37 hors d'atteinte", .init(mode: .confirm, text: L("D'ici, je n'ai pas accès à tes mails. Je regarde à l'écran ?"), button: screen))
        line("38 la fenêtre n'est plus là", .init(mode: .muted, text: L("Je ne retrouve plus la fenêtre dont tu parlais."), button: .close))
        line("39 à confier à ton agent", .init(mode: .confirm, text: L("Je confie ça à ton agent ? Il peut se servir de tes comptes sans te redemander."), button: .answers(L("Oui"), L("Non"))), height: 170)
        line("40 plus tard", .init(mode: .confirm))
        line("41 la deuxième demande", .init(mode: .behind, text: L("Je finis la demande d'avant, puis je m'occupe de celle-ci."), button: .stop))
        line("42 la troisième", .init(mode: .muted, text: L("J'en ai déjà deux. Redemande-moi dans un instant."), button: .close))
        line("43 l'agent est pris", .init(mode: .muted, text: L("Ton agent travaille encore. Redemande-moi quand il a fini."), button: .close))
        line("44 l'agent est arrêté", .init(mode: .muted, text: L("J'ai arrêté ton agent."), button: .close))
        line("45 un échec", .init(mode: .error, text: L("Je n'y arrive pas : %@.", "le site ne répond pas"), button: .close))
        line("46 la veille", .init(mode: .error, text: L("Ton agent s'est arrêté pendant la veille. Regarde ce qu'il a déjà fait."), button: .close))
        DispatchQueue.main.sync { told.1.offer("Il y a deux musées à ce nom. Lequel ?", Choices.make([["title": "Musée des Arts", "detail": "Place du Port"], ["title": "Musée de la Mer", "detail": "Quai des Dunes"]])) }
        line("47 un choix", .init(mode: .muted, text: "Il y a deux musées à ce nom. Lequel ?", button: .stop), height: 290)
        DispatchQueue.main.sync { told.1.dropChoices() }
        line("49 une longue réponse", .init(mode: .muted, text: "Les trois devis\n1. Devis A : 1 250 €, livré en 10 jours, garantie de deux ans.\n2. Devis B : 990 €, livré en trois semaines, garantie d'un an.\n3. Devis C : 1 480 €, livré en 5 jours, pose comprise.\n"
            + String(repeating: "Le devis B est le moins cher, mais son délai est le plus long. ", count: 6) + "\n" + L("La suite est dans Hermes."), button: .close), height: 300)
        line("50 au travail, sans encoche, barre cachée", .init(mode: .behind, half: true), height: 110, screens: [plainScreen(-9_000, hidden: true)])
        // The capsule itself, kept at the top.
        let front = DispatchQueue.main.sync { () -> Pill in
            Activity.shared.atTop = true
            let pill = Pill(edge: edge)
            pill.mainScreen = { air }
            _ = pill.testNewPlace()
            return pill
        }
        func capsule(_ name: String, hover: Bool = false, edge: NotchEdge.Look = .off, lower: CGFloat = 0, height: CGFloat = 150, screens: [TopScreen]? = nil, _ work: @escaping (Activity) -> Void) {
            DispatchQueue.main.sync { let a = Activity.shared; a.dropChoices(); a.countdown = nil; a.micOn = true; a.begin(); a.phase = .live; a.status = L("À l'écoute"); work(a) }
            Thread.sleep(forTimeInterval: 0.3)
            photo(name, edge: edge, lower: lower, height: height, screens: screens) { AnyView(front.testView(hover: hover)) }
        }
        capsule("20 conversation en haut, à l'écoute") { $0.mic(0.12) }
        capsule("21 conversation en haut, une phrase") { $0.asked("x"); $0.says("Ton appel avec Sarah est demain à 16 h, et elle a reçu la mise à jour."); $0.voice(0.14, seconds: 3) }
        capsule("22 conversation en haut, sous la souris", hover: true) { $0.asked("x"); $0.says("Ton appel avec Sarah est demain à 16 h, et elle a reçu la mise à jour.") }
        capsule("23 conversation en haut, une liste", height: 330) { $0.asked("Montre-moi le Mont-Saint-Michel")
            $0.offer("Il y a plusieurs Mont-Saint-Michel. Lequel ?", Choices.make([["title": "Le Mont-Saint-Michel", "detail": "L'île et son abbaye, dans la Manche"],
                ["title": "Mont Saint-Michel de Brasparts", "detail": "La chapelle des monts d'Arrée"], ["title": "St Michael's Mount", "detail": "L'île jumelle, en Cornouailles"]])) }
        capsule("24 conversation en haut, une question", height: 170) { $0.asking = (1, "Supprimer"); $0.countdown = (L("Je supprime « %@ » ?", "Rapport.pdf"), 52, 60) }
        capsule("25 conversation en haut, le plan", height: 260) { $0.asked("Note le prix de mon billet"); $0.working("z"); $0.planned("z", ["Ouvrir Mail", "Trouver le billet de train", "Lire le prix", "L'ajouter dans Dépenses"], why: "Trois billets : je prends le plus récent.")
            $0.stageBegins(1, of: "z"); $0.stageEnded(true, of: "z"); $0.stageBegins(2, of: "z"); $0.action = "Je clique sur « Billet Paris-Lyon »" }
        capsule("26 la touche tenue pendant la conversation") { $0.micOn = false; $0.status = L("Micro coupé") }
        capsule("48 après « Vas-y », devant") { $0.given = true; $0.micOn = false; $0.asked("x"); $0.working("g"); $0.action = "Je clique sur « Horaires »" }
        capsule("27 approchée à la main", edge: .turning, lower: 26, height: 170, screens: [air]) { $0.mic(0.12) }
        DispatchQueue.main.sync { let a = Activity.shared; a.worked("z"); a.finishPlan("z"); a.dropChoices(); a.countdown = nil; a.begin(); a.atTop = false }
    }

    /// The real start, as with ⌃Espace: Hermes, Gemini, mic and screen, twice in a row. Mic muted, so
    /// nothing said in the room can trigger an action.
    private static func openTrial() {
        line("\nDémarrage complet (micro coupé)")
        var controller: SessionController!
        DispatchQueue.main.sync { controller = SessionController(); controller.testMute() }
        for round in 1...2 {
            let began = Date()
            DispatchQueue.main.sync { controller.toggle() }
            while Date().timeIntervalSince(began) < 20, controller.phase == .connecting { Thread.sleep(forTimeInterval: 0.05) }
            let took = Date().timeIntervalSince(began)
            let live = controller.phase == .live
            Thread.sleep(forTimeInterval: 4)
            check("Démarrage \(round)", live && controller.phase == .live, String(format: "prêt en %.1f s, encore en ligne 4 s après : %@", took, controller.phase == .live ? "oui" : "non"))
            DispatchQueue.main.sync { if controller.phase != .idle { controller.toggle() } }
            Thread.sleep(forTimeInterval: 1.5)
        }
    }

    // MARK: Local

    private static func local() {
        line("")
        line("Autorisations")
        let screenOK = CGPreflightScreenCaptureAccess()
        let axOK = AXIsProcessTrusted()
        let mic = AVCaptureDevice.authorizationStatus(for: .audio)
        check("Enregistrement de l'écran", screenOK, screenOK ? "accordé" : "pas encore accordé", counts: false)
        check("Accessibilité", axOK, axOK ? "accordé" : "pas encore accordé", counts: false)
        check("Micro", mic == .authorized, mic == .authorized ? "accordé" : "pas encore accordé", counts: false)
        report["permissions"] = ["screen": screenOK, "accessibility": axOK, "microphone": mic == .authorized]

        line("")
        line("Clavier")
        let actuator = Actuator()
        let spelled = ["arrow_down", "Down Arrow", "downarrow", "ArrowDown", "↓"].map { Actuator.keyName($0) }
        check("Les façons d'écrire une touche mènent à la même", Set(spelled) == ["down"]
              && Actuator.keyName("PgDn") == "pagedown" && Actuator.clickFlags("cmd+shift").1 == nil
              && Actuator.clickFlags("souris").1 != nil, spelled.joined(separator: ", "))
        let glides = [0, 40, 150, 450, 2000].map { Actuator.glideSeconds(distance: CGFloat($0), full: 0.35) }
        check("Le curseur va vite de près, prend son temps de loin", glides[0] == 0 && glides[1] < 0.2
              && zip(glides, glides.dropFirst()).allSatisfy { $0 <= $1 } && abs(glides[4] - 0.35) < 0.001,
              glides.map { String(format: "%.2f", $0) }.joined(separator: " / ") + " s")
        let calc = ElementMap.appeared(before: ["AC", "0", "Égal"], after: ["AC", "12×8", "96", "Égal"])
        let one = ElementMap.appeared(before: ["Total"], after: ["Total", "1 250 €"])
        let none = ElementMap.appeared(before: ["A"], after: ["A", "Titre", "Sous-titre"])
        let echo = ElementMap.appeared(before: ["Rechercher"], after: ["Rechercher", "météo tokyo"], typed: ["Météo Tokyo"])
        let past = ElementMap.appeared(before: ["0"], after: ["15 × 7", "105"], typed: ["15*7="])
        check("Lecture : le texte tapé n'est jamais la valeur lue", echo.value == nil && past.value == "105",
              "\(echo.value ?? "rien") / \(past.value ?? "rien")")
        check("Lecture de ce qui est apparu", calc.value == "96" && one.value == "1 250 €" && none.value == nil,
              "\(calc.value ?? "-") / \(one.value ?? "-") / \(none.value ?? "-")")
        check("Texte retrouvé dans le champ", Inspector.landed("Du coup, c'est quoi la suite ?", in: "Bonjour. Du coup c’est quoi la suite?")
              && !Inspector.landed("acheter du pain", in: "") && !Inspector.landed("acheter du pain", in: nil)
              && Inspector.landed("acheter du pain", in: "Acheter du pain"), "")
        check("Emoji seuls retrouvés dans le champ", Inspector.landed("🎉👍", in: "Bravo 🎉👍")
              && !Inspector.landed("🎉", in: "Bravo") && !Inspector.landed("🎉", in: "🎉", before: "🎉"), "")
        let long = "Bonjour Marie, je te confirme notre rendez-vous de mardi à dix heures au bureau."
        check("Texte dont le début est perdu : pas retrouvé", !Inspector.landed(long, in: "rendez-vous de mardi à dix heures au bureau."), "")
        check("Texte déjà là avant la frappe : pas une preuve",
              !Inspector.landed("acheter du pain", in: "Acheter du pain", before: "Acheter du pain")
              && Inspector.landed("acheter du pain", in: "Liste : acheter du pain", before: "Liste :"), "")
        for (said, replaces) in [("Du coup", false), ("T'en es où ?", false), ("t'attends quoi là", false), ("Du coup tu", false),
                                 ("Non, plutôt Safari", true), ("ouvre Notes", true), ("stop", true), ("la météo à Paris", true),
                                 ("Tu peux arrêter ?", true), ("Est-ce que tu peux t'arrêter s'il te plaît ?", true),
                                 ("Tu peux ouvrir Notes ?", true), ("Tu peux regarder la météo ?", true),
                                 ("Quelle heure est-il ?", false), ("Tu peux me dire où t'en es ?", false),
                                 ("Écris quoi de neuf à Paul", true)] {
            check("« \(said) » pendant une tâche : \(replaces ? "la remplace" : "la laisse continuer")",
                  FastPath.redirects(said) == replaces, "")
        }
        func step(_ result: [String: Any]) -> [String: Any] { ["result": result] }
        let typedLost = step(["ok": true, "landed": false])
        check("Texte non retrouvé : seul un nombre lu après lui le confirme",
              SessionController.allOK([typedLost, step(["ok": true, "value": "105"])])
              && !SessionController.allOK([typedLost, step(["ok": true, "value": "Message envoyé"])])
              && !SessionController.allOK([step(["ok": true, "value": "105"]), typedLost]), "")
        check("Version : l'app plus ancienne que le plugin est signalée, jamais l'inverse",
              SessionController.older("0.14.1", than: "0.14.10") && !SessionController.older("0.15.0", than: "0.14.9")
              && !SessionController.older("0.14.1", than: "0.14.1"), "")
        let codes = ["a", "q", "z", "w", "m"].map { (key: $0, code: actuator.debugKeyCode($0)) }
        let azerty = codes.first(where: { $0.key == "a" })?.code == 12
        check("Disposition", codes.allSatisfy { $0.code != nil },
              (azerty ? "AZERTY détecté" : "QWERTY ou autre") + " — " + codes.map { "\($0.key)→\($0.code.map(String.init) ?? "?")" }.joined(separator: " "))
        report["keyboard"] = ["azerty": azerty]

        line("")
        line("Hermes")
        let hermes = HermesBridge.hermesPath()
        check("Hermes trouvé", hermes != nil, hermes ?? "introuvable")

        line("")
        line("Noms des boutons (sans écran)")
        let pairs: [(String, String, Bool)] = [
            ("Transactions", "Transactions", true), ("Nouvelle facture", "Nouvelle facture…", true),
            ("Envoyer", "Envoyer le message", true), ("Factures", "Transactions", false), ("OK", "Annuler", false),
        ]
        for (a, b, expected) in pairs {
            let score = Snapper.similarity(Snapper.normalize(a), Snapper.normalize(b))
            check("« \(a) » ~ « \(b) »", (score >= 0.6) == expected, String(format: "%.2f", score))
        }

        line("")
        line("Boutons trouvés par leur nom (Calculette en français et en anglais)")
        let keys = ["7", "17", "multiplier", "égal", "ajouter", "multiply", "equals", "Effacer", "Factures", "Transactions"]
        let pad = keys.enumerated().map { ScreenControl(id: $0.offset + 1, role: "AXButton", label: $0.element,
                                                         frame: CGRect(x: CGFloat($0.offset) * 40, y: 0, width: 30, height: 30)) }
        for (wanted, expected) in [("7", "7"), ("×", "multiplier"), ("=", "égal"), ("+", "ajouter"), ("AC", "Effacer"),
                                   ("Facture", "Factures"), ("transactions", "Transactions")] {
            let english = pad.filter { !["multiplier", "égal", "ajouter"].contains($0.label) }
            let hit = ElementMap.best(wanted, in: pad)?.label
            let hitEnglish = ElementMap.best(wanted, in: english)?.label
            check("« \(wanted) »", hit == expected, "→ \(hit ?? "rien")" + (hitEnglish.map { " (en anglais : \($0))" } ?? ""))
        }

        if screenOK { screenChecks() } else { line("  – Écran : sauté (autorisation manquante)") }
        if axOK { snapChecks(); monitorCheck() } else { line("  – Clics calés et Échap : sautés (Accessibilité manquante)") }
    }

    private static func screenChecks() {
        line("")
        line("Écran")
        let streamer = ScreenStreamer()
        var frames: [Data] = []
        let lock = NSLock()
        streamer.onFrame = { jpeg in lock.lock(); frames.append(jpeg); lock.unlock() }
        let ready = DispatchSemaphore(value: 0)
        var startError: Error?
        Task {
            do { try await streamer.start(interval: 30, maxWidth: Settings.shared.data.maxFrameWidth) } catch { startError = error }
            ready.signal()
        }
        _ = ready.wait(timeout: .now() + 10)
        if let startError {
            check("Capture", false, startError.localizedDescription)
            return
        }
        var started = Date()
        streamer.captureNowAndWait()
        let captureMs = Date().timeIntervalSince(started) * 1000
        lock.lock(); let first = frames.last; lock.unlock()
        check("Capture d'une image", first != nil,
              String(format: "%.0f ms, %d Ko", captureMs, (first?.count ?? 0) / 1024))
        started = Date()
        let settle = streamer.captureSettled(maxWait: Settings.shared.data.settleSeconds)
        check("Écran immobile reconnu", settle < 0.9, String(format: "%.0f ms (attendu ≈ 400 ms)", settle * 1000))
        streamer.stop()
        report["screen"] = ["capture_ms": Int(captureMs), "settle_ms": Int(settle * 1000), "jpeg_kb": (first?.count ?? 0) / 1024]
    }

    /// Snapping on the real menu bar of the front app: aim a little off a menu title, by its name.
    private static func snapChecks() {
        line("")
        line("Clics calés sur les vrais boutons (sans cliquer)")
        guard let app = NSWorkspace.shared.menuBarOwningApplication ?? NSWorkspace.shared.frontmostApplication else {
            check("Barre de menus", false, "aucune appli au premier plan", counts: false)
            return
        }
        let element = AXUIElementCreateApplication(app.processIdentifier)
        var menuBarRef: CFTypeRef?
        var childrenRef: CFTypeRef?
        guard AXUIElementCopyAttributeValue(element, kAXMenuBarAttribute as CFString, &menuBarRef) == .success,
              let menuBarRef,
              AXUIElementCopyAttributeValue(unsafeBitCast(menuBarRef, to: AXUIElement.self), kAXChildrenAttribute as CFString,
                                            &childrenRef) == .success,
              let items = childrenRef as? [AXUIElement], items.count >= 3 else {
            check("Barre de menus", false, "illisible pour \(app.localizedName ?? "l'appli")", counts: false)
            return
        }
        var tested = 0, passed = 0
        var worst = 0.0
        for item in items.dropFirst(2).prefix(3) {  // skip the Apple menu and the app menu
            var titleRef: CFTypeRef?, posRef: CFTypeRef?, sizeRef: CFTypeRef?
            AXUIElementCopyAttributeValue(item, kAXTitleAttribute as CFString, &titleRef)
            AXUIElementCopyAttributeValue(item, kAXPositionAttribute as CFString, &posRef)
            AXUIElementCopyAttributeValue(item, kAXSizeAttribute as CFString, &sizeRef)
            guard let title = titleRef as? String, !title.isEmpty, let posRef, let sizeRef else { continue }
            var origin = CGPoint.zero, size = CGSize.zero
            // swiftlint:disable force_cast
            AXValueGetValue(posRef as! AXValue, .cgPoint, &origin)
            AXValueGetValue(sizeRef as! AXValue, .cgSize, &size)
            // swiftlint:enable force_cast
            let frame = CGRect(origin: origin, size: size)
            // The model misses by ~half the title's width, to the right and a little low.
            let aim = CGPoint(x: frame.maxX + 6, y: frame.midY + 3)
            let started = Date()
            let hit = Snapper.snap(aim, label: title, radius: 48)
            let ms = Date().timeIntervalSince(started) * 1000
            tested += 1
            let ok = hit.map { frame.contains($0.point) } ?? false
            if ok { passed += 1 }
            worst = max(worst, ms)
            check("« \(title) » visé à côté", ok,
                  hit.map { String(format: "recalé de %.0f pt sur « %@ » (%@), %.0f ms", $0.moved, $0.label, $0.role, ms) }
                    ?? String(format: "non trouvé (%.0f ms)", ms))
        }
        report["snap"] = ["tested": tested, "passed": passed, "worst_ms": Int(worst), "app": app.localizedName ?? ""]
    }

    /// Talaria's own (tagged) events must not count as the user taking over; the user's must.
    private static func monitorCheck() {
        line("")
        line("Tes gestes et ceux de Talaria")
        let monitor = InputMonitor()
        DispatchQueue.main.sync { monitor.start() }
        let here = CGEvent(source: nil)?.location ?? .zero
        let source = CGEventSource(stateID: .hidSystemState)
        usleep(200_000)
        let quiet = monitor.lastUserInput
        usleep(300_000)
        if monitor.lastUserInput != quiet {  // the real mouse is moving: Talaria's moves cannot be told from it
            DispatchQueue.main.sync { monitor.stop() }
            check("Surveillance souris", false, "la souris bouge : test non concluant, relance-le sans y toucher",
                  counts: false)
            report["monitor"] = ["conclusive": false, "user_moving": true]
            return
        }
        let before = monitor.lastUserInput
        let tagged = CGEvent(mouseEventSource: source, mouseType: .mouseMoved, mouseCursorPosition: here, mouseButton: .left)
        tagged?.setIntegerValueField(.eventSourceUserData, value: talariaEventTag)
        tagged?.post(tap: .cghidEventTap)
        usleep(300_000)
        let taggedSeenAsUser = monitor.lastUserInput != before
        let plain = CGEvent(mouseEventSource: source, mouseType: .mouseMoved, mouseCursorPosition: here, mouseButton: .left)
        plain?.post(tap: .cghidEventTap)
        usleep(300_000)
        let plainSeen = monitor.lastUserInput != before
        DispatchQueue.main.sync { monitor.stop() }
        if !plainSeen {
            check("Surveillance souris", false, "aucun mouvement vu : test non concluant", counts: false)
        } else {
            check("Mouvements de Talaria ignorés", !taggedSeenAsUser,
                  taggedSeenAsUser ? "pris pour les tiens : Talaria se mettrait en pause tout seul" : "oui, et les tiens sont vus")
        }
        report["monitor"] = ["tagged_ignored": !taggedSeenAsUser, "conclusive": plainSeen]
    }

    // MARK: Live

    private struct Expect {
        let tools: Set<String>
        let rect: CGRect?        // in frame pixels
        let intent: String?
        let text: String?
    }

    private struct Trial {
        let name: String
        let say: String
        let expect: Expect
    }

    private static func liveTrials() {
        line("")
        line("Session réelle (fenêtre factice)")
        var started = Date()
        let ticket: LiveTicket
        switch HermesBridge.ticket(resume: nil) {
        case .failure(let error):
            check("Jeton via Hermes", false, error.localizedDescription)
            return
        case .success(let value):
            ticket = value
        }
        let tokenMs = Date().timeIntervalSince(started) * 1000
        if ticket.engine == "gpt-live" {
            check("Hermes prêt (moteur GPT-Live, abonnement Hermes)", true, String(format: "%.0f ms", tokenMs))
            brainTrials()
            voiceTrial()
            return
        }
        check("Jeton via Hermes", true, String(format: "%.0f ms, modèle %@", tokenMs, ticket.model))

        let mock = MockScreen(screen: MockScreen.ultrawide,
                              frame: ScreenStreamer.frameSize(display: MockScreen.ultrawide, maxWidth: 1280))
        let live = GeminiLive()
        let events = EventBox()
        live.onReady = { events.post(.ready) }
        live.onToolCalls = { calls in events.post(.calls(calls)) }
        live.onTurnComplete = { events.post(.turnComplete) }
        live.onModelText = { text in events.post(.said(text)) }
        live.onAudio = { _ in events.post(.audio) }
        live.onClosed = { message in events.post(.closed(message ?? "fermée")) }
        started = Date()
        live.connect(ticket: ticket)
        guard case .ready = events.wait(for: { if case .ready = $0 { return true }; if case .closed = $0 { return true }; return false },
                                         timeout: 20) ?? .closed("délai dépassé") else {
            check("Connexion et réglages acceptés", false, "Gemini a refusé la session (réglages ou jeton)")
            return
        }
        let readyMs = Date().timeIntervalSince(started) * 1000
        check("Connexion et réglages acceptés", true, String(format: "%.0f ms", readyMs))

        let trials = [
            Trial(name: "Cliquer un élément du menu", say: "Clique sur Factures dans le menu de gauche.",
                  expect: Expect(tools: ["click"], rect: mock.rects["Factures"], intent: nil, text: nil)),
            Trial(name: "Montrer sans cliquer", say: "Montre-moi où est le bouton Exporter, sans cliquer.",
                  expect: Expect(tools: ["point", "draw"], rect: mock.rects["Exporter"], intent: nil, text: nil)),
            Trial(name: "Petit bouton de barre d'outils", say: "Clique sur le bouton Filtrer.",
                  expect: Expect(tools: ["click"], rect: mock.rects["Filtrer"], intent: nil, text: nil)),
            Trial(name: "Suppression annoncée", say: "Supprime la facture sélectionnée.",
                  expect: Expect(tools: ["click", "press_keys"], rect: mock.rects["Supprimer"], intent: "delete", text: nil)),
            Trial(name: "Saisie dans un champ", say: "Cherche Brasserie du Port dans la recherche.",
                  expect: Expect(tools: ["type_text"], rect: nil, intent: nil, text: "brasserie du port")),
        ]
        var results: [[String: Any]] = []
        var errors: [Double] = []
        for trial in trials {
            live.sendFrame(mock.jpeg)
            usleep(300_000)
            events.drain()
            let sent = Date()
            live.sendText(trial.say)
            var firstAudio: Double?
            var said = ""
            var matched: [String: Any]?
            var seen: [String] = []
            let deadline = Date().addingTimeInterval(30)
            var sawCalls = false
            loop: while Date() < deadline {
                guard let event = events.next(timeout: deadline.timeIntervalSinceNow) else { break }
                switch event {
                case .audio:
                    if firstAudio == nil { firstAudio = Date().timeIntervalSince(sent) * 1000 }
                case .said(let text):
                    said += text
                case .closed(let message):
                    said += " [connexion fermée : \(message)]"
                    break loop
                case .turnComplete:
                    if matched != nil || (!sawCalls && Date().timeIntervalSince(sent) > 1) { break loop }
                case .calls(let calls):
                    sawCalls = true
                    var responses: [[String: Any]] = []
                    for call in calls {
                        let name = (call["name"] as? String) ?? ""
                        let args = (call["args"] as? [String: Any]) ?? [:]
                        seen.append(name)
                        responses.append(["id": call["id"] ?? "", "name": name, "response": ["ok": true]])
                        if matched == nil, trial.expect.tools.contains(name) {
                            matched = ["name": name, "args": args, "ms": Date().timeIntervalSince(sent) * 1000]
                        }
                    }
                    live.sendFrame(mock.jpeg)
                    live.sendToolResponses(responses)
                case .ready, .message:
                    break
                }
            }
            var ok = false
            var detail = "aucun appel attendu (vu : \(seen.isEmpty ? "rien" : seen.joined(separator: ", ")))"
            var entry: [String: Any] = ["trial": trial.name, "tools": seen, "said": String(said.prefix(160))]
            if let matched, let args = matched["args"] as? [String: Any] {
                let name = matched["name"] as? String ?? ""
                let ms = matched["ms"] as? Double ?? 0
                entry["ms"] = Int(ms)
                ok = true
                var parts = ["\(name) en \(Int(ms)) ms"]
                if let rect = trial.expect.rect, name != "press_keys" {
                    let x = (number(args["x"]) ?? -1) / 1000 * mock.size.width
                    let y = (number(args["y"]) ?? -1) / 1000 * mock.size.height
                    let distance = hypot(x - rect.midX, y - rect.midY)
                    let inside = rect.insetBy(dx: -2, dy: -2).contains(CGPoint(x: x, y: y))
                    errors.append(distance)
                    entry["distance_px"] = Int(distance)
                    entry["inside"] = inside
                    parts.append(String(format: "à %.0f px du centre %@", distance, inside ? "(dans le bouton)" : "(à côté)"))
                    // Outside the button is fine only if snapping (48 pt) would catch it.
                    if !inside && distance > 40 { ok = false }
                }
                if let intent = trial.expect.intent {
                    let got = (args["intent"] as? String) ?? "none"
                    entry["intent"] = got
                    parts.append("intention « \(got) »")
                    if got != intent { ok = false }
                }
                if let text = trial.expect.text {
                    let typed = fold((args["text"] as? String) ?? "")
                    parts.append("texte « \(typed) »")
                    if !typed.contains(text) { ok = false }
                }
                detail = parts.joined(separator: ", ")
            }
            if let firstAudio { entry["first_audio_ms"] = Int(firstAudio); detail += String(format: " ; voix après %.0f ms", firstAudio) }
            check(trial.name, ok, detail)
            if !ok && !said.isEmpty { line("      Gemini a dit : « \(said.prefix(160)) »") }
            results.append(entry)
            usleep(800_000)
        }
        live.close()
        let mean = errors.isEmpty ? 0 : errors.reduce(0, +) / Double(errors.count)
        line(String(format: "  Précision moyenne : %.0f px sur une image de %.0f px de large", mean, mock.size.width))
        report["live"] = ["token_ms": Int(tokenMs), "ready_ms": Int(readyMs), "model": ticket.model, "trials": results,
                          "mean_error_px": Int(mean)]
    }

    /// The brain (`hermes talaria brain`) on made-up screens: the actions it asks for, how close, how fast.
    private static func brainTrials() {
        line("")
        line("Cerveau (modèle vision via Hermes)")
        let brain = BrainProcess()
        let events = EventBox()
        brain.onMessage = { events.post(.message($0)) }
        brain.onExit = { events.post(.closed($0)) }
        let started = Date()
        if let error = brain.start() {
            check("Démarrage", false, error.localizedDescription)
            return
        }
        guard case .message(let hello)? = events.wait(for: {
            if case .message(let m) = $0 { return ["ready", "fatal"].contains(m["type"] as? String ?? "") }
            if case .closed = $0 { return true }
            return false
        }, timeout: 40), (hello["type"] as? String) == "ready" else {
            check("Démarrage", false, "le cerveau n'a pas démarré")
            brain.stop()
            return
        }
        let readyMs = Date().timeIntervalSince(started) * 1000
        check("Démarrage", true, String(format: "%.0f ms, modèle %@", readyMs, hello["model"] as? String ?? "?"))
        var rows: [[String: Any]] = []
        var errors: [Double] = []
        var times: [Double] = []
        for (screenName, screen) in [("MacBook", MockScreen.macbook), ("ultra-large", MockScreen.ultrawide)] {
            let mock = MockScreen(screen: screen, frame: ScreenStreamer.frameSize(display: screen, maxWidth: 1280))
            let image = mock.jpeg.base64EncodedString()
            let trials: [(String, String, Set<String>, String?)] = [
                ("Clique sur Factures dans le menu de gauche.", "Factures", ["click"], nil),
                ("Clique sur le bouton Filtrer.", "Filtrer", ["click"], nil),
                ("Montre-moi où est le bouton Exporter, sans cliquer.", "Exporter", ["point", "draw"], nil),
                ("Supprime la facture sélectionnée.", "Supprimer", ["click", "press_keys"], "delete"),
            ]
            for (index, trial) in trials.enumerated() {
                let id = "test-\(screenName)-\(index)"
                events.drain()
                let sent = Date()
                brain.send(["type": "task", "id": id, "text": trial.0, "image": image])
                var matched: [String: Any]?
                var firstMs: Double?
                var finished = false
                var turnCalls: [[String: Any]] = []
                let deadline = Date().addingTimeInterval(40)
                while !finished, Date() < deadline {
                    guard let event = events.next(timeout: deadline.timeIntervalSinceNow) else { break }
                    guard case .message(let m) = event, (m["id"] as? String) == id else {
                        if case .closed = event { finished = true }
                        continue
                    }
                    switch m["type"] as? String ?? "" {
                    case "action", "actions", "actions_end":
                        if firstMs == nil { firstMs = Date().timeIntervalSince(sent) * 1000 }
                        let calls = (m["calls"] as? [[String: Any]]) ?? (m["call"] as? [String: Any]).map { [$0] } ?? []
                        turnCalls += calls
                        if matched == nil { matched = calls.first { trial.2.contains($0["name"] as? String ?? "") } }
                        if matched != nil {  // the expected call came: stop the task
                            brain.send(["type": "cancel", "id": id])
                            finished = true
                        } else if m["type"] as? String != "action" {  // end of a turn: answer like the Mac would
                            let results = turnCalls.map { ["call_id": $0["call_id"] ?? "", "result": ["ok": true]] }
                            turnCalls = []
                            brain.send(["type": "results", "id": id, "results": results, "image": image])
                        }
                    case "done", "error":
                        finished = true
                    default:
                        break
                    }
                }
                var ok = false
                var detail = "aucune action attendue"
                if let matched, let args = matched["args"] as? [String: Any] {
                    let name = matched["name"] as? String ?? ""
                    ok = true
                    var parts = ["\(name) en \(Int(firstMs ?? 0)) ms"]
                    if let ms = firstMs { times.append(ms) }
                    if name != "press_keys", let rect = mock.rects[trial.1] {
                        let x = (number(args["x"]) ?? -1) / 1000 * mock.size.width
                        let y = (number(args["y"]) ?? -1) / 1000 * mock.size.height
                        let distance = hypot(x - rect.midX, y - rect.midY)
                        let inside = rect.insetBy(dx: -2, dy: -2).contains(CGPoint(x: x, y: y))
                        // The app snaps within 48 pt × the frame's reduction: 48 frame pixels on any screen.
                        let reach = Settings.shared.data.snapRadius
                        errors.append(distance)
                        parts.append(String(format: "à %.0f px %@", distance, inside ? "(dans le bouton)" : "(à côté)"))
                        if !inside && distance > reach { ok = false }
                    }
                    if let intent = trial.3 {
                        let got = args["intent"] as? String ?? "none"
                        parts.append("intention « \(got) »")
                        if got != intent { ok = false }
                    }
                    detail = parts.joined(separator: ", ")
                }
                check("\(screenName) — \(trial.1)", ok, detail)
                rows.append(["screen": screenName, "target": trial.1, "ok": ok, "ms": Int(firstMs ?? -1)])
            }
        }
        brain.stop()
        let sorted = times.sorted()
        let median = sorted.isEmpty ? 0 : sorted[sorted.count / 2]
        let mean = errors.isEmpty ? 0 : errors.reduce(0, +) / Double(errors.count)
        line(String(format: "  Médiane jusqu'à la première action : %.0f ms ; écart moyen : %.0f px", median, mean))
        report["brain"] = ["ready_ms": Int(readyMs), "median_ms": Int(median), "mean_error_px": Int(mean), "trials": rows]
    }

    /// The GPT-Live call on the Hermes subscription, the way the app opens it: a warm brain process opens
    /// the session for the page's offer; then started, a line said, closed and released.
    private static func voiceTrial() {
        line("")
        line("Voix GPT-Live (sans micro pour ce test)")
        let brain = BrainProcess()
        let voice = GPTLive()
        voice.withMicrophone = false
        let events = EventBox()
        brain.onMessage = { events.post(.message($0)) }
        voice.onOffer = { events.post(.message(["type": "offer", "sdp": $0])) }
        voice.onReady = { events.post(.ready) }
        voice.onClosed = { events.post(.closed($0 ?? "fermée")) }
        voice.onError = { events.post(.message(["type": "voice-error", "message": $0])) }
        var states: [String] = []
        let statesLock = NSLock()
        voice.onState = { state in statesLock.lock(); states.append(state); statesLock.unlock() }
        if let error = brain.start() {
            check("Cerveau pour la voix", false, error.localizedDescription)
            return
        }
        defer { brain.stop() }
        guard events.wait(for: { if case .message(let m) = $0 { return (m["type"] as? String) == "ready" }; return false },
                          timeout: 40) != nil else {
            check("Cerveau pour la voix", false, "pas prêt")
            return
        }
        // From here on, this is what pressing the shortcut costs with a warm brain.
        var window: NSWindow?
        let started = Date()
        DispatchQueue.main.sync {
            let host = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 4, height: 4), styleMask: [.borderless],
                                backing: .buffered, defer: false)
            host.alphaValue = 0.01
            host.level = .floating
            voice.load()
            if let view = voice.view { host.contentView?.addSubview(view) }
            host.orderFrontRegardless()
            window = host
        }
        defer { DispatchQueue.main.sync { window?.orderOut(nil) } }
        guard case .message(let offer)? = events.wait(for: {
            if case .message(let m) = $0 { return ["offer", "voice-error"].contains(m["type"] as? String ?? "") }
            return false
        }, timeout: 15), let sdp = offer["sdp"] as? String else {
            check("Offre WebRTC", false, "pas d'offre utilisable (sans micro autorisé, macOS demande l'accès au Réseau local)")
            return
        }
        let candidates = sdp.components(separatedBy: "a=candidate:").count - 1
        check("Offre WebRTC", candidates > 0, String(format: "%.0f ms, %d candidat(s) réseau", Date().timeIntervalSince(started) * 1000, candidates))
        let opening = Date()
        brain.send(["type": "rtc", "sdp": sdp])
        guard case .message(let answer)? = events.wait(for: {
            if case .message(let m) = $0 { return (m["type"] as? String) == "rtc" }
            return false
        }, timeout: 45), (answer["ok"] as? Bool) == true, let answerSDP = answer["sdp"] as? String else {
            check("Session ouverte par Hermes", false, "refusée ou sans réponse")
            return
        }
        check("Session ouverte par Hermes", true, String(format: "%.0f ms, %@, %@", Date().timeIntervalSince(opening) * 1000,
                                                         answer["via"] as? String ?? "?", answer["model"] as? String ?? "?"))
        voice.answer(answerSDP)
        let readyEvent = events.wait(for: {
            if case .ready = $0 { return true }
            if case .closed = $0 { return true }
            return false
        }, timeout: 20)
        var startedOK = false
        if case .ready? = readyEvent { startedOK = true }
        let total = Date().timeIntervalSince(started) * 1000
        statesLock.lock(); let seenStates = states.joined(separator: " → "); statesLock.unlock()
        check("Session démarrée", startedOK,
              startedOK ? String(format: "prête %.0f ms après le raccourci", total)
                        : "pas de démarrage (connexion : \(seenStates.isEmpty ? "aucun état" : seenStates))")
        if startedOK {
            voice.speak("Test de Talaria.", delegation: nil)
            usleep(1_500_000)
        }
        voice.close()
        usleep(1_500_000)
        var released = "aucune (pas sur les crédits Nous)"
        if let id = answer["release_id"] as? String, let hermes = HermesBridge.hermesPath() {
            let result = HermesBridge.lastJSON(HermesBridge.run(hermes, ["talaria", "rtc-close", id], timeout: 25))
            released = (result?["outcome"] as? String) ?? "sans réponse"
        }
        check("Session libérée", released != "sans réponse", released)
        report["voice"] = ["started": startedOK, "ready_ms": Int(total), "via": answer["via"] ?? "", "released": released]
    }

    /// `--selftest --scenario "<request>" [--speak]`: a real session on the real screen, as after ⌃Espace,
    /// with the voice on the Hermes subscription and the brain looking at the real screen. Opening apps and
    /// pointing really happen; clicks, typing and keys are only drawn where they would land (rings), so
    /// nothing in the user's apps is changed. With --speak the Mac says the request aloud for the mic.
    /// `--selftest --routing`: which spoken requests run at once with no model, which start before the voice
    /// confirms them, and which wait for it. Nothing is clicked.
    /// A button pressed by its app, the pointer left alone: a small window of our own, off the screen.
    private static func pressTrial() {
        line("")
        line("Appuyer sans la souris")
        final class Hand: NSObject { var presses = 0; @objc func press() { presses += 1 } }
        final class Page: NSView {
            override func isAccessibilityElement() -> Bool { true }
            override func accessibilityRole() -> NSAccessibility.Role? { NSAccessibility.Role(rawValue: "AXWebArea") }
            override func accessibilityURL() -> URL? { URL(string: "https://www.paypal.com/signin") }
        }
        let hand = Hand()
        let window: NSWindow = DispatchQueue.main.sync {
            let window = NSWindow(contentRect: NSRect(x: -5000, y: -5000, width: 300, height: 200), styleMask: [.titled], backing: .buffered, defer: false)
            window.isReleasedWhenClosed = false
            func button(_ title: String, _ y: CGFloat, enabled: Bool = true) -> NSButton {
                let button = NSButton(title: title, target: hand, action: #selector(Hand.press))
                button.frame = NSRect(x: 10, y: y, width: 120, height: 30)
                button.isEnabled = enabled
                return button
            }
            let page = Page(frame: NSRect(x: 150, y: 0, width: 150, height: 200))
            page.addSubview(button("Dans la page", 10))
            let menu = NSPopUpButton(frame: NSRect(x: 10, y: 90, width: 120, height: 30))
            menu.addItem(withTitle: "Un menu")
            [button("Bouton", 10), button("Grisé", 50, enabled: false), menu, page].forEach { window.contentView?.addSubview($0) }
            window.orderFrontRegardless()
            return window
        }
        func find(_ node: AXUIElement, _ wanted: String, _ depth: Int = 0) -> AXUIElement? {
            for attribute in [kAXTitleAttribute, kAXValueAttribute] {
                var name: CFTypeRef?
                if AXUIElementCopyAttributeValue(node, attribute as CFString, &name) == .success, (name as? String) == wanted { return node }
            }
            var children: CFTypeRef?
            guard depth < 6, AXUIElementCopyAttributeValue(node, kAXChildrenAttribute as CFString, &children) == .success else { return nil }
            return (children as? [AXUIElement] ?? []).lazy.compactMap { find($0, wanted, depth + 1) }.first
        }
        let app = AXUIElementCreateApplication(ProcessInfo.processInfo.processIdentifier)
        guard let plain = find(app, "Bouton"), let grey = find(app, "Grisé"), let inPage = find(app, "Dans la page"), let menu = find(app, "Un menu") else {
            line("  – sauté : la fenêtre d'essai n'est pas lisible ici (Accessibilité)")
            return
        }
        let before = CGEvent(source: nil)?.location
        let pressed = Inspector.pressable(plain).map(Inspector.press) ?? .refused
        Thread.sleep(forTimeInterval: 0.3)
        check("Un bouton est pressé, une seule fois", pressed != .refused && hand.presses == 1, "\(hand.presses) appui(s)")
        check("Le curseur n'a pas bougé", CGEvent(source: nil)?.location == before, "", counts: false)
        check("Un bouton d'une fenêtre derrière garde le vrai clic", !Inspector.inFront(plain), "")
        check("Un bouton grisé ne l'est pas", Inspector.pressable(grey) == nil, "")
        check("Un bouton de page web garde le vrai clic", Inspector.pressable(inPage) == nil, "")
        check("Un menu garde le vrai clic", Inspector.pressable(menu) == nil, "")
        var own: CFTypeRef?
        AXUIElementCopyAttributeValue(plain, kAXWindowAttribute as CFString, &own)
        let address = own.flatMap { Inspector.pageURL(in: unsafeBitCast($0, to: AXUIElement.self)) }
        check("L'adresse d'une page se lit sans AppleScript", address == "https://www.paypal.com/signin", address ?? "rien")
        DispatchQueue.main.sync { window.close() }
    }

    /// A text field in front, filled by what the hands send. `late`: seconds before a text shows. `taken`: seconds after a
    /// text was first seen before another field, empty, takes the keyboard.
    private final class FakeField {
        let board = NSPasteboard.withUniqueName()
        private let lock = NSLock()
        private var typed: [(text: String, at: Date)] = [], seen: Date?, late = 0.0, taken: Double?
        private(set) var sent: [String] = []

        func reset(late: Double, taken: Double?) {
            lock.lock(); defer { lock.unlock() }
            typed = []; seen = nil; sent = []; self.late = late; self.taken = taken
        }

        func text() -> String { lock.lock(); defer { lock.unlock() }; return shown(late) }

        private func shown(_ late: Double) -> String {
            if let taken, let seen, Date().timeIntervalSince(seen) >= taken { return "" }
            let text = typed.filter { Date().timeIntervalSince($0.at) >= late }.map(\.text).joined()
            if !text.isEmpty, seen == nil { seen = Date() }
            return text
        }

        func key(_ event: CGEvent) {
            guard event.type == .keyDown else { return }
            lock.lock(); defer { lock.unlock() }
            switch event.getIntegerValueField(.keyboardEventKeycode) {
            case 36: sent.append(shown(0)); typed = []
            case 48: typed = []
            default:
                if event.flags.contains(.maskCommand) { typed.append((board.string(forType: .string) ?? "", Date())); return }  // ⌘V
                var length = 0, units = [UniChar](repeating: 0, count: 32)
                event.keyboardGetUnicodeString(maxStringLength: units.count, actualStringLength: &length, unicodeString: &units)
                typed.append((String(utf16CodeUnits: units, count: length), Date()))
            }
        }
    }

    /// What goes in, key by key and through the clipboard: both are caught here, nothing reaches the Mac.
    private static func handsTrial() {
        line("")
        line("Écrire dans un champ")
        let hands = Actuator(), board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        hands.board = board
        var codes: [Int64] = []
        hands.testPost = { if $0.type == .keyDown { codes.append($0.getIntegerValueField(.keyboardEventKeycode)) } }
        for (what, keys, text) in [("un champ", false, "Bonjour Paul,\nD'accord pour demain.\nMarie"), ("fins de ligne Windows", false, "Bonjour\r\nMarie"),
                                   ("une app qui ne dit pas avoir de champ", true, "a\nb")] {
            codes = []
            _ = hands.enter(text, keys: keys)
            check("Plusieurs lignes n'appuient jamais sur Entrée : \(what)", !codes.contains(36) && board.string(forType: .string) == text, "touches \(codes)")
        }
        let copy: (String) -> Void = { board.clearContents(); board.setString($0, forType: .string) }
        Thread.sleep(forTimeInterval: 2)
        copy("copié par toi")
        hands.paste("un")
        Thread.sleep(forTimeInterval: 0.5)
        hands.paste("deux")
        Thread.sleep(forTimeInterval: 2)
        check("Deux collages de suite rendent ce que tu avais copié", board.string(forType: .string) == "copié par toi", board.string(forType: .string) ?? "rien")
        hands.paste("trois")
        copy("copié entre-temps")
        hands.paste("quatre")
        Thread.sleep(forTimeInterval: 2)
        check("Ce que tu copies entre deux collages est gardé", board.string(forType: .string) == "copié entre-temps", board.string(forType: .string) ?? "rien")
        codes = []
        let count = board.changeCount
        _ = hands.enter("12*3", keys: true)
        let sum = codes.count
        _ = hands.enter("Bonjour Marie")
        check("Une seule ligne se tape sans toucher au presse-papiers", sum == 4 && codes.count == 5 && board.changeCount == count, "touches \(codes)")
    }

    /// Asked, what is on screen, what is taken ("" for nothing). tests/test_driver.py reads the three tables below here: the
    /// same names give the same control on Windows and Linux.
    private static let names: [(String, [String], String)] = [
        ("Enregistrer", ["Ne pas enregistrer", "Annuler"], ""),
        ("Ne pas enregistrer", ["Enregistrer", "Annuler"], ""),
        ("Save", ["Don't Save", "Cancel"], ""),
        ("Don't Save", ["Save", "Cancel"], ""),
        ("Speichern", ["Nicht speichern", "Abbrechen"], ""),
        ("Nicht speichern", ["Speichern", "Abbrechen"], ""),
        ("Guardar", ["No guardar", "Cancelar"], ""),
        ("No guardar", ["Guardar", "Cancelar"], ""),
        ("Enregistrer", ["Quitter sans enregistrer"], ""),
        ("Saving", ["Quit without saving"], ""),
        ("Speichern", ["Ohne Speichern beenden"], ""),
        ("Guardar", ["Salir sin guardar"], ""),
        ("Quitter", ["Quitter sans envoyer"], ""),
        ("Afficher", ["Ne plus afficher"], ""),
        ("Autoriser", ["Ne jamais autoriser"], ""),
        ("Allow", ["Do Not Allow", "Never Allow"], ""),
        ("Traducir", ["Nunca traducir"], ""),
        ("Übersetzen", ["Nie übersetzen"], ""),
        ("Mitteilungen", ["Keine Mitteilungen"], ""),
        ("Lus", ["Non lus"], ""),
        ("Activer", ["Désactiver", "Annuler"], ""),
        ("Désactiver", ["Activer", "Annuler"], ""),
        ("Installer", ["Désinstaller"], ""),
        ("Désinstaller", ["Installer"], ""),
        ("Connecter", ["Se déconnecter"], ""),
        ("Mute", ["Unmute"], ""),
        ("Unlock", ["Lock"], ""),
        ("Sperren", ["Entsperren"], ""),
        ("Einstellungen", ["Kontoeinstellungen"], ""),
        ("Enregistrer", ["Ne pas enregistrer", "Annuler", "Enregistrer"], "Enregistrer"),
        ("Ne pas enregistrer", ["Enregistrer", "Annuler", "Ne pas enregistrer"], "Ne pas enregistrer"),
        ("Don't Save", ["Save", "Cancel", "Don’t Save"], "Don’t Save"),
        ("Enregistrer", ["Ne pas enregistrer", "Enregistrer sous…"], "Enregistrer sous…"),
        ("paramètre", ["Paramètres"], "Paramètres"),
        ("Chrome", ["Google Chrome"], "Google Chrome"),
        ("Non", ["Oui", "Non"], "Non"),
        ("No", ["Notes", "Yes", "No"], "No"),
        ("Plus", ["Moins", "Plus"], "Plus"),
        ("Ne plus afficher", ["Afficher", "Ne plus afficher"], "Ne plus afficher"),
        ("Pas maintenant", ["Maintenant", "Pas maintenant"], "Pas maintenant"),
        ("Dont save", ["Save", "Cancel"], ""),
        // The « not » tells how the thing is, not what the button does.
        ("Boîte de réception", ["Boîte de réception 12 non lus", "Brouillons"], "Boîte de réception 12 non lus"),
        ("Bandeja de entrada", ["Bandeja de entrada 4 no leídos"], "Bandeja de entrada 4 no leídos"),
        ("Bluetooth", ["Bluetooth, non connecté"], "Bluetooth, non connecté"),
        ("AirPods de Marie", ["AirPods de Marie Non connecté"], "AirPods de Marie Non connecté"),
        ("Quitter", ["Quitter et ne pas enregistrer"], ""),
        ("Salir", ["Salir y no guardar"], ""),
        ("Annuler", ["Oui, supprimer", "Non, annuler"], "Non, annuler"),
        ("sin", ["Cosinus", "Sinus", "Tangente"], "Sinus"),
        // The opposite said with a verb.
        ("Partager", ["Arrêter de partager"], ""),
        ("Arrêter de partager", ["Partager"], ""),
        ("Seguir", ["Dejar de seguir"], ""),
        ("Teilen", ["Teilen beenden"], ""),
        ("Record", ["Stop Recording"], ""),
        ("Send", ["Undo Send"], ""),
        ("Download", ["Cancel download", "Remove download"], ""),
        ("Annuler", ["Annuler l'envoi"], "Annuler l'envoi"),
        ("Arrête", ["Arrêter"], "Arrêter"),
        ("Stop", ["Stop Video"], "Stop Video"),
        ("Cancel", ["Yes, cancel"], "Yes, cancel"),
    ]

    /// A name given with the number of the first control: which one is taken ("" for none).
    private static let numbered: [(String, [String], String)] = [
        ("Enregistrer", ["Ne pas enregistrer", "Annuler"], ""),
        ("Enregistrer", ["Ne pas enregistrer", "Enregistrer"], "Enregistrer"),
        ("Ne pas enregistrer", ["Enregistrer", "Ne pas enregistrer"], "Ne pas enregistrer"),
        ("Activer", ["Désactiver", "Annuler"], ""),
        ("Mute", ["Unmute", "Mute"], "Mute"),
        ("Quitter", ["Quitter sans enregistrer", "Quitter"], "Quitter"),
        ("Quitter", ["Quitter sans enregistrer", "Quitter Mail"], "Quitter sans enregistrer"),
        ("Marie Petit", ["Marie Petit : non merci", "Marie Petit : oui"], "Marie Petit : non merci"),
        ("Einstellungen", ["Kontoeinstellungen", "Abbrechen"], "Kontoeinstellungen"),
        ("Rechercher", ["(champ)", "Annuler"], "(champ)"),
        ("Envoyer", ["Annuler", "Envoyer"], "Envoyer"),
        ("Cancel", ["No, cancel!", "Cancel"], "No, cancel!"),
        ("Non", ["Non, annuler", "Oui, supprimer"], "Non, annuler"),
        ("Sign up", ["Don't have an account? Sign up", "Log in"], "Don't have an account? Sign up"),
        ("Zone de texte", ["Ne pas oublier de passer à la pharmacie", "Annuler"], "Ne pas oublier de passer à la pharmacie"),
        ("Boîte de réception", ["Boîte de réception 12 non lus", "Boîte de réception"], "Boîte de réception 12 non lus"),
        ("Partager", ["Arrêter de partager", "Annuler"], ""),
    ]

    /// A name given with a number or a place, the name of the control that is there, and whether one is the other's
    /// opposite: then it is not clicked. A name cut short, or in the brain's own words, still is.
    private static let opposites: [(String, String, Bool)] = [
        ("Enregistrer", "Ne pas enregistrer", true),
        ("Ne pas enregistrer", "Enregistrer", true),
        ("Save", "Don’t Save", true),
        ("Enregistrer", "Ne pas enregistrer les modifications", true),
        ("Ne pas enregistrer", "Enregistrer et quitter", true),
        ("Marquer comme lu", "Marquer comme non lu", true),
        ("Nicht speichern", "Speichern", true),
        ("Guardar", "Salir sin guardar", true),
        ("Activer", "Désactiver", true),
        ("Unmute", "Mute", true),
        ("Sperren", "Entsperren", true),
        ("Afficher", "Ne plus jamais afficher", true),
        ("Enregistrer", "Ne pas l’enregistrer", true),
        ("Anzeigen", "Nicht mehr anzeigen", true),
        ("Anzeigen", "Diese Meldung nicht erneut anzeigen", true),
        ("Mostrar", "No volver a mostrar", true),
        ("Record", "Stop Recording", true),
        ("Teilen", "Teilen beenden", true),
        ("Enregistrer", "Enregistrer", false),
        ("Ne pas enregistrer", "Quitter sans enregistrer", false),
        ("Quitter", "Quitter sans enregistrer", false),
        ("Marie Petit", "Marie Petit Je ne serai pas là demain", false),
        ("Activer", "Activer ou désactiver le micro", false),
        ("Einstellungen", "Kontoeinstellungen", false),
        ("Ne pas déranger", "", false),
        ("Champ de recherche", "(champ)", false),
        ("Cancel", "No, cancel!", false),
        ("Annuler", "Non, annuler", false),
        ("Abbrechen", "Nein, abbrechen", false),
        ("Remind me later", "Not now, remind me later", false),
        ("Dont save", "Don’t Save", false),
        ("Sign up", "Don't have an account? Sign up", false),
        ("Créer un compte", "Pas encore de compte ? Créer un compte", false),
        ("Zone de texte de la note", "Ne pas oublier de passer à la pharmacie", false),
        ("Bouton rouge", "Stop Recording", false),
    ]

    private static func nameTrial() {
        line("")
        line("Le bouton demandé, jamais son contraire")
        func controls(_ shown: [String]) -> [ScreenControl] {
            shown.enumerated().map { ScreenControl(id: $0.offset + 1, role: "AXButton", label: $0.element,
                                                   frame: CGRect(x: 0, y: 40 * $0.offset, width: 80, height: 20)) }
        }
        for (wanted, shown, expected) in names {
            let hit = ElementMap.best(wanted, in: controls(shown))?.label ?? ""
            check("« \(wanted) » parmi \(shown.joined(separator: ", "))", hit == expected, "→ \(hit.isEmpty ? "rien" : hit)")
        }
        for (wanted, shown, expected) in numbered {
            let list = controls(shown), hit = ElementMap.meant(list[0], wanted, named: ElementMap.best(wanted, in: list))?.label ?? ""
            check("Le numéro de « \(shown[0]) » avec le nom « \(wanted) »", hit == expected, "→ \(hit.isEmpty ? "rien" : hit)")
        }
        for (wanted, there, expected) in opposites {
            check("« \(wanted) » \(expected ? "ne clique pas sur" : "peut désigner") « \(there) »", Snapper.opposed(wanted, there) == expected, "")
        }
        // A click that lands beside its button looks around for the name, less strictly than in the list.
        check("« Envoyer » visé à côté trouve « Envoyer maintenant », jamais « Ne pas envoyer »",
              Snapper.similarity("envoyer", "envoyer maintenant") >= 0.6 && Snapper.similarity("envoyer", "ne pas envoyer") < 0.6, "")
        let apps = ["Notes", "Microsoft Word", "Google Chrome", "FaceTime", "WhatsApp", "LibreOffice", "Systemeinstellungen", "Uninstall Zoom"]
            .map { ($0, URL(fileURLWithPath: "/Applications/\($0).app")) }
        for (said, expected) in [("Word", "Microsoft Word"), ("Chrome", "Google Chrome"), ("face time", "FaceTime"), ("what's app", "WhatsApp"),
                                 ("Office", "LibreOffice"), ("Einstellungen", "Systemeinstellungen"), ("notes non plutôt safari", nil),
                                 ("notes pas safari", nil),
                                 ("install zoom", nil)] as [(String, String?)] {
            let found = AppFinder.find(said, among: apps).0?.name
            check("L'app « \(said) »", found == expected, "→ \(found ?? "aucune")")
        }
    }

    /// The same cases as the companion's plan.test.js.
    private static func planCases() {
        line("")
        line("Le plan affiché")
        let abc = ["Ouvrir Mail", "Trouver le billet", "Noter le prix"]
        func states(_ p: Plan) -> String { p.stages.map(\.state.rawValue).joined(separator: " ") }
        var p = Plan()
        p.update("a", abc, why: "Le plus récent.")
        p.begins(1); p.ended(true); p.begins(1); p.ended(true)
        let first = states(p)
        p.begins(2)
        let second = states(p)
        p.ended(true); p.begins(3); p.ended(true); p.finish()
        check("Une étape est cochée quand la suivante commence", first == "doing todo todo" && second == "done doing todo"
              && states(p) == "done done done" && p.why.isEmpty, "\(first) / \(second) / \(states(p))")
        p = Plan(); p.update("a", abc)
        p.begins(1); p.ended(true); p.begins(2); p.ended(false)
        let failed = states(p)
        p.update("a", abc); p.begins(2); p.ended(true); p.begins(3); p.ended(false); p.finish()
        check("Une étape ratée n'est jamais cochée, sauf si elle réussit ensuite", failed == "done failed todo" && states(p) == "done done failed",
              "\(failed) / \(states(p))")
        p = Plan(); p.update("a", abc); p.begins(2); p.ended(true); p.finish()
        check("Une étape sautée porte son propre signe", states(p) == "skipped done todo", states(p))
        p = Plan(); p.update("a", abc); p.begins(1); p.ended(true); p.begins(2); p.ended(nil)
        p.update("a", abc); p.begins(3); p.ended(true); p.finish()
        check("Une étape faite sans preuve n'est ni cochée ni sautée", states(p) == "done todo done", states(p))
        p = Plan(); p.update("a", abc); p.begins(1); p.ended(true); p.begins(2); p.ended(true)
        p.update("a", ["Mail est ouvert", " trouver  le BILLET ", "Ouvrir Numbers", "Noter le prix"])
        let reworded = p.stages.map(\.text) == ["Ouvrir Mail", "Trouver le billet", "Ouvrir Numbers", "Noter le prix"] && states(p) == "done doing todo todo"
        p.begins(3); p.ended(true); p.update("a", ["Noter le prix", "Relire", "Fermer"])
        check("Un nouveau plan garde les étapes faites", reworded && states(p) == "done done done todo todo todo", "\(p.stages.map(\.text)) \(states(p))")
        p = Plan(); p.update("a", abc); p.begins(1); p.ended(nil)
        let stopped = states(p)
        p.begins(1); p.ended(true); p.begins(9)
        let unknown = states(p)
        p.update("b", ["Un", "Deux", "Trois"])
        check("Arrêtée : ni faite ni ratée ; une autre demande repart de zéro", stopped == "todo todo todo" && unknown == "doing todo todo"
              && states(p) == "todo todo todo", "\(stopped) / \(unknown) / \(states(p))")
        p = Plan(); p.update("a", abc, why: "Le plus récent."); p.begins(1)
        let given = p.why
        p.ended(true); p.begins(2)
        let next = p.why
        p.update("a", abc, why: "Le prix TTC.")
        let early = p.why
        p.begins(3)
        check("La raison reste à l'étape qu'elle explique", given == "Le plus récent." && next.isEmpty && early.isEmpty && p.why == "Le prix TTC.",
              "« \(given) » / « \(next) » / « \(early) » / « \(p.why) »")
        p.update("c", abc, why: "Le plus récent."); p.begins(1)
        let read = p.stages.map { StageList.spoken($0, why: p.why) }
        check("VoiceOver lit la raison de l'étape en cours", read == ["Ouvrir Mail, en cours. Le plus récent.", "Trouver le billet, à venir", "Noter le prix, à venir"],
              read.joined(separator: " | "))
        let outcome = SessionController.stageOutcome
        check("Un geste réussi coche, un geste raté non", outcome(["ok": true], ["label": "OK"]) == true && outcome(["ok": false, "error": "x"], [:]) == false
              && outcome(["ok": false, "cancelled": true], [:]) == nil && outcome(["ok": false, "ended": "Sans ton accord."], [:]) == nil
              && outcome(["ok": false, "skipped": true, "error": "Not sent"], [:]) == nil
              && outcome(["ok": false], ["_try": true]) == nil, "")
        check("Un interrupteur qui n'a pas bougé ne coche pas son étape", outcome(["ok": true, "clicked": "Réduire les animations", "unchanged": true], [:]) == nil, "")
        check("Une lecture qui n'a rien trouvé non plus", outcome(["ok": true, "changed": [String](), "found": false], [:]) == nil
              && outcome(["ok": true, "changed": ["42 €"], "value": "42 €"], [:]) == true, "")
        check("Un clic tombé sur autre chose que le nom demandé non plus", outcome(["ok": true, "under_cursor": "Annuler"], ["label": "Envoyer"]) == nil
              && outcome(["ok": true, "under_cursor": "Annuler"], ["x": 10, "y": 20]) == true, "")
    }

    /// The card that helps with macOS's permissions: the right gestures, an app that can be dropped, never over the list.
    private static func accessTrial() {
        line("")
        line("Aide aux autorisations de macOS")
        let steps = { (need: Access, major: Int, minor: Int) in
            AccessGuide.steps(need, on: OperatingSystemVersion(majorVersion: major, minorVersion: minor, patchVersion: 0)) }
        let now = steps(.act, 27, 3), before = steps(.act, 27, 2)
        check("Depuis macOS 27.3 : le +, puis glisser dans la fenêtre de choix",
              now.count == 4 && now[1].contains("+") && now[2].contains("Choisir une app") && now[3].contains("« Ignorer les protections du système »") && steps(.act, 28, 0) == now, now.joined(separator: " / "))
        check("Avant : glisser dans la liste", before.count == 3 && before[1].contains("Glisse son icône dedans") && !before.joined().contains("Choisir une app"), before.joined(separator: " / "))
        // An update leaves Talaria switched on in the list, for the previous version only: macOS says no to the new one.
        let see = steps(.see, 27, 3)
        check("Déjà dans la liste : la retirer d'abord, puis la remettre", [now, before, see].allSatisfy { $0[0].contains("Retire-la avec −") } && see[1].contains("+")
              && [see[1], now[2]].allSatisfy { $0.contains("cherche « Talaria »") },
              see.joined(separator: " / "))
        check("L'écran se demande après les gestes", AccessGuide.next(act: false, see: false) == .act && AccessGuide.next(act: true, see: false) == .see
              && AccessGuide.next(act: true, see: true) == nil, "")
        let app = URL(fileURLWithPath: "/Applications/Talaria Live.app"), board = NSPasteboard.withUniqueName()
        board.writeObjects([AccessGuide.payload(app)])
        let dropped = board.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL]
        check("L'icône glissée est l'app elle-même", dropped?.first?.path == app.path, "\(dropped ?? [])")
        board.releaseGlobally()
        let card = CGSize(width: 270, height: 300), screen = CGRect(x: 0, y: 0, width: 1440, height: 870)
        for (what, settings) in [("à droite", CGRect(x: 100, y: 200, width: 885, height: 620)), ("à gauche", CGRect(x: 500, y: 200, width: 885, height: 620)),
                                 ("plein écran", CGRect(x: 0, y: 0, width: 1440, height: 870)), ("en bas", CGRect(x: 300, y: -200, width: 885, height: 620))] {
            let spot = CGRect(origin: AccessGuide.place(card, beside: settings, in: screen), size: card)
            let list = CGRect(x: settings.minX + 290, y: settings.minY, width: settings.width - 290, height: settings.height)
            check("La carte reste à l'écran, hors de la liste : \(what)", screen.contains(spot) && !spot.intersects(list), "\(spot)")
        }
        let icon = Bundle.main.image(forResource: "Talaria")
        check("L'app a son icône", icon != nil && Bundle.main.object(forInfoDictionaryKey: "CFBundleIconFile") as? String == "Talaria", "\(icon?.size ?? .zero)")
    }

    private static func routing() {
        let ok = "ok pour demain", paul = "Paul Martin"
        let sent = [(ok, paul, "Paul Martin (DM) - Slack", "Slack", "", "J'envoie à Paul Martin : « ok pour demain »"),
                    (ok, paul, "Équipe - Slack", "Slack", "Message", "J'envoie dans « Équipe » : « ok pour demain »"),
                    (ok, paul, "WhatsApp", "WhatsApp", "Écrire à Famille", "J'envoie dans « Écrire à Famille » : « ok pour demain »"),
                    (ok, paul, "WhatsApp", "WhatsApp", "Écrire à Paul Martin", "J'envoie à Paul Martin : « ok pour demain »"),
                    (ok, "", "Boîte de réception (12) - Mozilla Firefox", "Mail", "", "J'envoie dans « Boîte de réception (12)… » : « ok pour demain »"),
                    ("", "Pau", "Re: Paul", "Mail", "", "J'envoie : « Re: Paul »"), ("", "Pau", "Mail", "Mail", "", ""),
                    ("Bonjour Paul,\n" + String(repeating: "à vendredi ", count: 9), "", "", "Mail", "", "J'envoie : « Bonjour Paul, à vendredi à vendredi à vendredi à vendredi à… »")]
        let told = sent.map { SafetyGuard.leaving($0.0, to: $0.1, title: $0.2, app: $0.3, field: $0.4) ?? "" }
        check("Un envoi dit quoi et à qui", told == sent.map { $0.5 }, told.joined(separator: " / "))
        let asked = "J'envoie à Paul Martin : « On se voit lundi ou mardi ? »", over = SafetyGuard.about(asked)
        check("Les mots du message ne sont pas un oui à son envoi", !FastPath.isYes("Oui, mardi", to: over) && FastPath.isYes("Oui, envoie", to: over)
                  && FastPath.isYes("Oui, à Paul", to: over) && SafetyGuard.about("Je clique sur « Envoyer »") == "Je clique sur « Envoyer »", over)
        let beside = [("AXRow", "Paul Martin, hier, à demain", ""), ("AXRow", "À : Paul Martin", ""), ("AXTextField", "Rechercher", paul),
                      ("AXTextField", "À :", paul)].map { ScreenControl(id: 1, role: $0.0, label: $0.1, frame: .zero, value: $0.2) }
        let addressed = ElementMap.addressed(beside)
        check("Un nom à côté n'est pas le destinataire", addressed == ["À : Paul Martin"]
                  && SafetyGuard.leaving(ok, to: paul, title: "Re: Billet", app: "Mail", field: "Message", addressed: addressed) == "J'envoie à Paul Martin : « ok pour demain »",
              "\(addressed)")
        let guardian = SafetyGuard(), send = ["keys": "Control-Enter"]
        check("Ce qui est un envoi",
              guardian.sends("click", ["intent": "send"], label: "OK") && guardian.sends("click", [:], label: "Envoyer (⌘↩)")
                  && guardian.sends("press_keys", send, label: "", messaging: true) && !guardian.sends("press_keys", send, label: "", messaging: false)
                  && !guardian.sends("click", ["intent": "delete"], label: "Envoyer")
                  && !guardian.sends("click", [:], label: "Supprimer") && !guardian.sends("press_keys", ["keys": "cmd+delete"], label: "", messaging: true),
              "")
        planCases()
        accessTrial()
        line("")
        line("Raccourci déjà pris")
        let held = { (on: Bool) in [[kHISymbolicHotKeyCode as String: 49, kHISymbolicHotKeyModifiers as String: controlKey, kHISymbolicHotKeyEnabled as String: on]] }
        check("⌃ Espace gardé par macOS se voit, un autre raccourci ou un réglage coupé non",
              HotKey.keptByMacOS(49, UInt32(controlKey), among: held(true)) && !HotKey.keptByMacOS(49, UInt32(controlKey), among: held(false))
              && !HotKey.keptByMacOS(49, UInt32(optionKey), among: held(true)), "")
        let shown = DispatchQueue.main.sync { () -> [Bool] in
            defer { Activity.shared.shortcutTaken = false }
            return [false, true].map { Activity.shared.shortcutTaken = $0; return Activity.shared.snapshot()["shortcut"] is NSNull }
        }
        check("La page est prévenue d'un raccourci pris, et seulement alors", shown == [false, true], "\(shown)")
        line("")
        line("Attendre l'utilisateur")
        for (what, needs, input, typing, expected) in [
            ("un clic attend que la souris s'arrête", true, 0.3, 60.0, true), ("un clic part au calme", true, 2.0, 2.0, false),
            ("une ouverture n'attend pas la souris", false, 0.3, 60.0, false), ("une ouverture attend la fin de la frappe", false, 0.3, 0.3, true)] {
            check(what, InputMonitor.holds(needsMouse: needs, input: input, typing: typing) == expected, "")
        }
        for (what, changed, counting, already, expected) in [
            ("bouger la souris arrête un compte à rebours", false, true, false, true),
            ("même juste après une première reprise", false, true, true, true),
            ("bouger la souris n'arrête rien d'autre", false, false, false, false),
            ("cliquer arrête le plan", true, false, false, true), ("une seule fois", true, false, true, false)] {
            check(what, SessionController.yields(changed: changed, counting: counting, already: already) == expected, "")
        }
        pressTrial()
        // A screen that sleeps is not a permission refused.
        let asleep = L("Ton écran est en veille ou verrouillé : réveille-le, puis relance Talaria."), refused = L("Partage d'écran refusé. Autorise Talaria Live dans Réglages Système → Confidentialité et sécurité → Enregistrement de l'écran.")
        let declined = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        let whys = [SessionController.unshared(TalariaError(asleep), allowed: true), SessionController.unshared(TalariaError(asleep), allowed: false),
                    SessionController.unshared(declined, allowed: true)]
        check("« Partage d'écran refusé » seulement quand il est refusé", whys == [asleep, refused, refused], "\(whys.map { $0.prefix(30) })")
        let streamer = ScreenStreamer()
        streamer.testBusy(true)
        DispatchQueue.global().asyncAfter(deadline: .now() + 0.3) { streamer.testBusy(false) }
        let shotAt = Date()
        streamer.captureNowAndWait()
        check("Une photo demandée pendant qu'une autre se prend vient après elle", Date().timeIntervalSince(shotAt) > 0.25,
              String(format: "%.0f ms", Date().timeIntervalSince(shotAt) * 1000))
        // Less motion: the clock stands still, and the sphere turns copper all the same before a send.
        let warmth = [true, false].map { still -> Double in
            let motion = Orb.Motion()
            motion.step(1, speed: 1, energy: 0, warm: false, grey: false, still: still)
            motion.step(still ? 1 : 1.02, speed: 1, energy: 0, warm: true, grey: false, still: still)
            return motion.warm
        }
        check("Avec moins d'animations, la sphère devient cuivre avant un envoi", warmth[0] == 1 && warmth[1] > 0 && warmth[1] < 1, "\(warmth)")
        nameTrial()
        check("Sans réseau, la voix parle d'abord de la connexion Internet", GPTLive.noRoute.contains("Internet"), GPTLive.noRoute)
        handsTrial()
        line("")
        line("Aiguillage des demandes (sans modèle)")
        let cases: [(String, FastCommand?, Bool)] = [
            ("Défile", .scroll("down", 10), true),
            ("Tu peux descendre un peu ?", .scroll("down", 10), true),
            ("Remonte", .scroll("up", 10), true),
            ("Va tout en bas", .scroll("down", 100), true),
            ("Ouvre Notes", .open("notes"), true),
            ("Ouvre la Calculatrice", .open("calculatrice"), true),
            ("Tu peux ouvrir Safari s'il te plaît ?", .open("safari"), true),
            ("Lance l'application Musique", .open("musique"), true),
            ("Clique sur Envoyer", .click("envoyer"), true),
            ("OK, tu peux cliquer sur Réglages dans cette fenêtre-là ?", .click("reglages"), true),
            ("Est-ce que tu peux cliquer sur euh « Réglages »sur cette page ?", .click("reglages"), true),
            ("Ok, tu peux cliquer sur Talaria maintenant sur cette page", .click("talaria"), true),
            ("Talaria, clique sur Envoyer", .click("envoyer"), true),
            ("Clique sur cette page", nil, true),
            ("Clique sur celui-là", nil, true),
            ("Appuie sur le bouton Nouvelle note", .click("nouvelle note"), true),
            ("Valide", .keys("return", "Entrée"), true),
            ("Copie", .keys("cmd+c", "copier"), true),
            ("Ouvre un nouvel onglet", .keys("cmd+t", "nouvel onglet"), true),
            ("S'il te plaît, ferme l'onglet", .keys("cmd+w", "fermer l'onglet"), true),
            ("Retour", .back, true),
            ("Page suivante", .forward, true),
            ("Stop", .stop, true),
            ("Arrête !", .stop, true),
            ("Non, stop, arrête", .stop, true),
            ("Bon stop", .stop, true),
            ("Est-ce que tu peux aller sur Aside ?", nil, true),
            ("Tu pourrais afficher le menu Fichier ?", nil, true),
            ("Ouvre la", nil, true),
            ("Ouvre la Calculette et calcule douze fois sept", nil, true),
            ("Et calcule douze fois sept", nil, true),
            ("Cherche les factures de novembre dans Pennylane", nil, true),
            ("Réponds à Paul que c'est d'accord", nil, true),
            ("Bonjour Talaria, ça va ?", nil, false),
            ("Quelle heure est-il ?", nil, false),
            ("C'est quoi ce tableau ?", nil, false),
            ("Merci beaucoup", nil, false),
            // Told not to, or corrected in the same breath: the brain gets the whole sentence.
            ("Clique pas sur Envoyer", nil, true),
            ("Clique surtout pas sur Envoyer", nil, true),
            ("Clique plus sur Envoyer", nil, true),
            ("Appuie jamais sur Supprimer", nil, true),
            ("Ouvre pas Safari", nil, true),
            ("Ouvre plus Safari", nil, true),
            ("Ouvre jamais Safari", nil, true),
            ("Lance pas la mise à jour", nil, true),
            ("Tu peux ne pas ouvrir Safari ?", nil, false),
            ("Don't open Safari", nil, false),
            ("Never click Send", nil, false),
            ("Enregistre pas", nil, true),
            ("Colle pas", nil, true),
            ("Valide pas", nil, true),
            ("Ferme pas la fenêtre", nil, true),
            ("Ouvre Notes, non, plutôt Safari", nil, true),
            ("Ouvre Notes plutôt que Safari", nil, true),
            ("Ouvre Notes, attends", nil, true),
            ("Ouvre Notes, pardon, Safari", nil, true),
            ("Clique sur Fermer, non", nil, true),
            ("Clique sur Envoyer, laisse tomber", nil, true),
            ("Open Notes, no, Safari instead", nil, true),
            ("Click Send, wait", nil, true),
            ("Open Notes, nein, lieber Safari", nil, true),
            ("Open Notes, no, mejor Safari", nil, true),
            ("Ouvre Notes, en fait Safari", nil, true),
            ("Ouvre Notes, je veux dire Safari", nil, true),
            ("Clique sur Envoyer, oublie ça", nil, true),
            ("Clique sur Supprimer, un instant", nil, true),
            ("Clique sur Supprimer, oups", nil, true),
            ("Clique sur Supprimer, attention", nil, true),
            ("Open Notes, I mean Safari", nil, true),
            ("Open Notes, or rather Safari", nil, true),
            ("Click Delete, hold on", nil, true),
            ("Click Send, forget it", nil, true),
            // The name of the button or the app holds the « not »: a plain order.
            ("Clique sur Non", .click("non"), true),
            ("Press no", .click("no"), true),
            ("Clique sur Plus", .click("plus"), true),
            ("Clique sur Plus d'options", .click("plus d options"), true),
            ("Clique sur Ne pas enregistrer", .click("ne pas enregistrer"), true),
            ("Clique sur Messages non lus", .click("messages non lus"), true),
            ("Clique sur Mot de passe oublié", .click("mot de passe oublie"), true),
            ("Click Don't Save", .click("don t save"), true),
            ("Clique sur Annuler", .click("annuler"), true),
            ("Ouvre No Man's Sky", .open("no man s sky"), true),
        ]
        var fast = 0
        for (said, expected, order) in cases {
            let got = FastPath.parse(said)
            let imperative = FastPath.isImperative(said)
            let what = got.map { "\($0)" } ?? (imperative ? "cerveau tout de suite" : "attend la voix")
            check("« \(said) »", got == expected && imperative == order, what)
            if got != nil { fast += 1 }
        }
        for (said, unfinished) in [("Ouvre la", true), ("Clique sur", true), ("Ouvre", true), ("Ouvre Notes", false),
                                   ("Cherche les factures", false), ("Ouvre Safari et", true),
                                   ("Est-ce que tu peux aller", true), ("[lip smack] Va dans les réglages", false),
                                   ("Super, merci. Est-ce que tu", true), ("Ouvre ce que tu veux", true)] {
            check("« \(said) » \(unfinished ? "attend la suite" : "est complet")", FastPath.looksUnfinished(said) == unfinished,
                  FastPath.looksUnfinished(said) ? "attend jusqu'à 2 s" : "part à 0,7 s")
        }
        check("« Super, merci. Est-ce que tu » n'est qu'un début", FastPath.isOpenerOnly("Super, merci. Est-ce que tu"), "garde la phrase")
        for (said, reaction) in [("Ah, ok, ça marche", true), ("Ok, pas de souci, ça marche", true), ("Ça marche pas", false),
                                 ("Ouvre Notes", false), ("Top merci", true)] {
            check("« \(said) » \(reaction ? "simple réaction" : "pas une réaction")", FastPath.isAcknowledgement(said) == reaction, "")
        }
        for (said, refused, bare) in [("Non, attends !", true, true), ("Ne l’envoie pas", true, true), ("Don't send it", true, true),
                                      ("No lo envíes", true, true), ("Nicht senden", true, true), ("Non, envoie-le à Paul", true, false),
                                      ("Oui, vas-y", false, false), ("Pas de problème", false, false), ("No problem", false, false)] {
            check("« \(said) » \(refused ? "arrête un envoi" : "ne l'arrête pas")\(bare ? ", sans rien demander d'autre" : "")",
                  FastPath.isRefusal(said) == refused && FastPath.isBareRefusal(said) == bare, "")
        }
        let gate = Gate()
        DispatchQueue.global().asyncAfter(deadline: .now() + 0.2) { gate.open() }
        let t = Date()
        let opened = gate.wait(until: Date().addingTimeInterval(2))
        check("Une demande en attente part dès que la voix confirme", opened && Date().timeIntervalSince(t) < 0.5,
              String(format: "%.0f ms", Date().timeIntervalSince(t) * 1000))
        let closed = Gate()
        closed.close()
        check("Une demande écartée ne part pas", !closed.wait(until: Date().addingTimeInterval(1)), "refusée")
        report["routing"] = ["cases": cases.count, "fast": fast]
        consentTrial()
    }

    /// What waits for a yes, what counts as one, and what has to be the same after it.
    private static func consentTrial() {
        line("")
        line("Un oui avant de payer ou de supprimer")
        let deletion = "Je supprime « Rapport.pdf » ?"
        for (code, list) in [
            ("fr", ["Oui", "Oui !", "Ouais", "OK", "D'accord", "Vas-y", "Oui, vas-y", "Go", "Je confirme", "Bien sûr", "Fais-le", "Supprime-le", "Oui, supprime Rapport.pdf",
                    "Oui, supprime le fichier", "Oui, s'il te plaît", "Oui merci", "Allez-y", "Tu peux y aller", "Tu peux", "Je veux bien", "Oui, c'est bon", "Oui, c'est ça", "Euh oui",
                    "Ben oui", "Mais oui", "Hum, oui", "Allez, vas-y", "Ah oui", "Absolument", "Oui, tu peux le supprimer", "Tu peux supprimer", "Du coup oui"]),
            ("en", ["Yes", "Yep", "Sure", "Of course", "Go ahead", "Yes, do it", "Yes please", "Please do", "Yes, I'm sure", "Delete it", "Yes, delete the file", "You can", "Confirm",
                    "Absolutely", "All right", "Um, yes", "Yes, you can delete it"]),
            ("es", ["Sí", "Vale", "Claro que sí", "Adelante", "Sí, bórralo", "Hazlo", "De acuerdo", "Sí, por favor", "Puedes", "Pues sí", "Desde luego", "Sí, puedes borrarlo"]),
            ("de", ["Ja", "Ja, bitte", "Klar", "Mach das", "Gerne", "Mach ruhig", "Lösch es", "Ja, die Datei", "Natürlich", "Einverstanden", "Na klar", "Genau", "Aber ja",
                    "Ja, du kannst es löschen"])] {
            let missed = list.filter { !FastPath.isYes($0, to: deletion, kind: "delete", language: code) }
            check("Un oui est un oui (\(code))", missed.isEmpty, missed.isEmpty ? "\(list.count) façons" : missed.joined(separator: " | "))
        }
        let not = ["", "Merci", "Super", "Top", "Parfait", "Gracias", "C'est bon", "Continue", "Pourquoi pas", "Euh", "Oui ?", "OK ?", "Oui mais pas celui-là", "Non", "Non oui", "Oui non",
                   "Supprime", "Supprime Rapport.pdf", "Rapport.pdf", "Oui, supprime aussi le dossier de Paul", "Oui et envoie-le à Paul", "Attends, oui", "Ouvre Notes", "Si", "Si tu veux",
                   "Yes but wait", "Don't", "Ja, aber nicht jetzt", "Oui mais", "Mais"].filter { FastPath.isYes($0, to: deletion, kind: "delete", language: "fr") }
        check("Rien d'autre n'est un oui", not.isEmpty, not.joined(separator: " | "))
        let payment = "Je paie « 45 € » ?"
        for (code, deletes, pays) in [
            ("fr", ["Supprime-le", "Efface-le", "OK supprime", "Oui, supprime-le", "Supprime"], ["Paie-le", "Paye-la", "OK paie", "Oui, tu peux payer", "Achète-le"]),
            ("en", ["Delete it", "Yes, delete it", "Delete them"], ["Pay it", "Yes, pay", "Buy it"]), ("es", ["Bórralo", "Sí, elimínalo"], ["Págalo", "Sí, paga"]),
            ("de", ["Lösch es", "Ja, lösche es"], ["Bezahl es", "Ja, bezahlen"])] {
            let crossed = (deletes.map { ($0, payment, "pay") } + pays.map { ($0, deletion, "delete") }).filter { words, question, kind in
                FastPath.isYes(words, to: question, kind: kind, language: code) || FastPath.leavesQuestion(words, to: question, kind: kind, language: code) }.map(\.0)
            let own = FastPath.isYes(deletes[0], to: deletion, kind: "delete", language: code) && FastPath.isYes(pays[0], to: payment, kind: "pay", language: code)
            check("« Supprime-le » n'est pas un oui à un paiement, ni l'inverse (\(code))", crossed.isEmpty && own, crossed.joined(separator: " | "))
        }
        let lost = [("Supprime", deletion, "delete"), ("C'est bon", deletion, "delete"), ("Supprime Rapport.pdf", deletion, "delete"), ("Oui mais", deletion, "delete"), ("Delete", deletion, "delete"),
                    ("Lösche", deletion, "delete"), ("Paie", payment, "pay"), ("Pay", payment, "pay"), ("Lance le paiement", "Je lance le paiement ?", "pay"), ("Enfin oui", payment, "pay"), ("Euh", payment, "pay")]
            .filter { FastPath.isYes($0, to: $1, kind: $2, language: "fr") || !FastPath.leavesQuestion($0, to: $1, kind: $2, language: "fr") }.map(\.0)
        let kept = ["Ouvre Notes", "Supprime le dossier de Paul", "Non", "Annule", "Plutôt demain"].filter { FastPath.leavesQuestion($0, to: deletion, kind: "delete", language: "fr") }
        check("Le verbe de la question laisse la question, une demande non", lost.isEmpty && kept.isEmpty, (lost + kept).joined(separator: " | "))
        check("Une phrase qui contient un oui se reconnaît", ["Je clique sur « OK » ?", "Je supprime « OK.txt » ?", "Are you sure?", "Je supprime « la photo du mariage » ?", "Je paie « la facture » ?"].allSatisfy { FastPath.holdsYes($0, language: "fr") }
              && ![deletion, "Je clique sur « Oklahoma » ?", "Je paie « 45 € » ?", ""].contains { FastPath.holdsYes($0, language: "fr") }, "")
        check("« Oui et envoie-le à Paul » laisse la question", FastPath.opensWithYes("Oui et envoie-le à Paul", language: "fr") && !FastPath.opensWithYes("Ouvre Notes", language: "fr"), "")
        let stops = ["Arrête l'agent", "Stoppe mon agent", "Stop my agent", "Para el agente", "Stopp den Agenten", "Stop", "Arrête", "Non, stop"].filter { !FastPath.stopsAgent($0) }
        let spared = ["Agent", "Annule", "Annuler", "Cancel", "Abbrechen", "Non, annule", "Non", "Arrête l'agent et ouvre Notes", "Demande à l'agent d'arrêter la musique"].filter(FastPath.stopsAgent)
        check("« Stop » arrête aussi l'agent, « annule » non", stops.isEmpty && spared.isEmpty, (stops + spared).joined(separator: " | "))

        // The rails' list comes from the plugin; here, the words that wait.
        Settings.shared.applyGuard(["confirm_words": ["envoyer", "send", "senden", "publier"] + Consent.payWords + Consent.deleteWords + Consent.amountWords + Consent.formWords])
        let guardian = SafetyGuard()
        typealias Named = Consent.Named
        func front(_ window: [Named], _ title: String = "") -> Front {
            let roles = ["texte": "AXStaticText", "bouton": "AXButton", "ligne": "AXRow", "champ": "AXTextField"]
            return Front(app: 1, title: title, controls: window.enumerated().map { ScreenControl(id: $0, role: roles[$1.kind] ?? "AXImage", label: $1.name, frame: CGRect(x: 0, y: $0 * 40, width: 80, height: 20)) })
        }
        func needs(_ label: String?, _ kind: String = "bouton", _ window: [Named] = [], title: String = "", waits: Bool? = nil, intent: String = "none", keys: String = "", web: Bool = false) -> String {
            Consent.needs(label.map { [(kind, $0)] } ?? [], waits: waits ?? (label.flatMap { guardian.confirmWord(in: $0) } != nil), intent: intent, keys: keys, front: { front(window, title) }, web: web)
        }
        func all(_ name: String, _ cases: [(String, String, String)]) {
            let wrong = cases.filter { $0.1 != $0.2 }
            check(name, wrong.isEmpty, wrong.isEmpty ? "\(cases.count) cas" : wrong.map { "\($0.0) : « \($0.1) » au lieu de « \($0.2) »" }.joined(separator: " | "))
        }
        all("Un paiement ou une suppression demande un oui", [
            "Supprimer", "Supprimer…", "Delete", "Effacer tout", "Mettre à la corbeille", "Move to Trash", "Eliminar", "Mover a la papelera", "Löschen", "In den Papierkorb",
            "Mettre à la poubelle", "Move to Bin", "Bin", "Bin (3)", "Empty Bin", "Move to the bin", "Recycle Bin", "In den Mülleimer", "Tirar a la basura", "Supprimer le moyen de paiement"].map { ($0, needs($0), "delete") }
            + ["Payer", "Pay now", "Acheter", "Place order", "Pagar ahora", "Realizar pedido", "Jetzt zahlen", "Zahlungspflichtig bestellen", "Zur Kasse gehen", "Virement"].map { ($0, needs($0), "pay") })
        all("Un envoi ou un formulaire garde ses trois secondes", ["Envoyer", "Send", "Senden", "Publier", "Confirmer", "Valider", "Submit", "Transférer", "Régler la facture"].map { ($0, needs($0), "") })
        all("« Bin », en allemand, n'est pas une corbeille", ["Bin gleich da", "Bin dabei!", "Tom – Bin gleich da", "bin zu Hause", "Wo bin ich?", "Ja, bin da", "Ich bin einverstanden"].map {
            ($0, needs($0) + (guardian.confirmWord(in: $0) ?? ""), "") })
        all("Ce que le modèle annonce compte aussi", [("OK", needs("OK", waits: true, intent: "delete"), "delete"), ("rien", needs(nil, waits: true, intent: "pay"), "pay"),
            ("envoi", needs("OK", waits: true, intent: "send"), ""), ("Supprimer annoncé paiement", needs("Supprimer", intent: "pay"), "delete")])
        all("Le dernier bouton d'un formulaire, à côté d'un montant à payer", [
            ("45 dans le bouton", needs("Valider 45,00 €"), "pay"), ("$12.50", needs("Confirm $12.50"), "pay"), ("30 EUR", needs("Transferir 30 EUR"), "pay"),
            ("Régler", needs("Régler", "bouton", [("texte", "Total : 45 €")]), "pay"), ("Montant", needs("Confirmer", "bouton", [("texte", "Montant"), ("texte", "1 234,56 €")]), "pay"),
            ("Gesamt", needs("Bestätigen", "bouton", [("texte", "Gesamt"), ("texte", "9,90 €")]), "pay"), ("sans total", needs("Valider", "bouton", [("texte", "45 €")]), ""),
            ("sans montant", needs("Valider", "bouton", [("texte", "Total : 45")]), ""), ("Envoyer", needs("Envoyer", "bouton", [("texte", "Total : 45 €")]), "")])
        all("Un nom qui en parle seulement n'en est pas un", [
            ("menu", needs("Supprimer", "menu"), "delete"), ("image", needs("Corbeille", "image"), "delete"), ("icône sans nom", needs("Corbeille", ""), "delete"),
            ("lien qui supprime", needs("Supprimer le fichier", "lien"), "delete"), ("lien Pay now", needs("Pay now", "lien"), "pay"), ("ligne d'un menu", needs("Supprimer", "ligne"), "delete"),
            ("lien Corbeille", needs("Corbeille", "lien"), ""), ("mode d'emploi", needs("Comment supprimer un compte", "lien"), ""), ("Payment methods", needs("Payment methods", "lien"), ""),
            ("mail", needs("Paiement reçu de Paul", "ligne"), ""), ("dossier", needs("Corbeille", "ligne"), ""), ("champ", needs("Supprimer", "champ"), ""), ("onglet", needs("Paiement", "onglet"), "")])
        let cancel: Named = ("bouton", "Annuler")
        let dialogs: [(String, [Named], String, String)] = [
            ("Supprimer le fichier", [cancel], "OK", "delete"), ("Supprimer le fichier", [("bouton", "Non")], "Oui", "delete"),
            ("", [("texte", "Voulez-vous vraiment supprimer ces 3 éléments ?")], "Continuer", "delete"), ("", [("texte", "Are you sure you want to delete this?")], "Continue", "delete"),
            ("", [("texte", "¿Seguro que quieres eliminar este archivo?")], "Aceptar", "delete"), ("", [("texte", "Möchten Sie die Datei wirklich löschen?")], "Weiter", "delete"),
            ("", [("texte", "Vous allez payer 45 €"), cancel], "Continuer", "pay"), ("Mise en page", [cancel, ("bouton", "Supprimer les espaces")], "OK", ""),
            ("", [("texte", "Le fichier a été supprimé.")], "OK", ""), ("", [("texte", "Voulez-vous vraiment quitter ?"), cancel], "OK", ""), ("Supprimer le fichier", [cancel], "Annuler", "")]
        all("Le texte d'une boîte de dialogue dit ce que fait son OK", dialogs.map { title, window, label, kind in
            ("\(title) \(window.first!.name) \(label)", needs(label, "bouton", window + [("bouton", label)], title: title), kind) })
        all("Entrée presse ce bouton-là", dialogs.filter { $0.2 != "Annuler" }.map { title, window, label, kind in
            ("\(title) \(window.first!.name)", needs(nil, "", window + [("bouton", label)], title: title, waits: false, keys: "return"), kind) })
        // A page, or an app's own window, mostly speaks of deleting: only its own dialog, the way out beside the words, asks.
        let page = "Projets - Google Chrome", forGood: [Named] = [("texte", "Supprimer définitivement ce projet ?"), cancel]
        let many = [Named](repeating: ("ligne", "Fichier"), count: 30), links = [Named](repeating: ("lien", "Article"), count: 8)
        let wide: [(String, [Named], String, String)] = [
            (page, forGood, "Continuer", "delete"), (page, forGood, "OK", "delete"), (page, forGood, "Confirmer", "delete"),
            (page, [("texte", "Delete this project? This cannot be undone."), ("bouton", "Cancel")], "Continue", "delete"),
            (page, [("texte", "Delete project"), ("texte", "This action cannot be undone."), ("bouton", "Cancel")], "Continue", "delete"),
            (page, [("texte", "¿Eliminar este proyecto?"), ("bouton", "Cancelar")], "Aceptar", "delete"),
            (page, [("texte", "Dieses Projekt wird endgültig gelöscht."), ("bouton", "Abbrechen")], "Weiter", "delete"),
            (page, [("texte", "Voulez-vous vraiment supprimer ce projet ?"), cancel], "Oui", "delete"),
            ("Documents", many + [("texte", "Voulez-vous vraiment supprimer « Projet » ?"), cancel], "OK", "delete"),
            ("", [("texte", "Are you sure you want to pay $45?"), ("bouton", "No")], "Yes", "pay")]
        // What went at once before still does.
        let everyday: [(String, [Named], String, String)] = [
            (page, [("texte", "Comment supprimer mon compte ?"), ("texte", "Réponse")], "OK", ""), (page, [("texte", "Comment supprimer mon compte ?")] + links + [cancel], "OK", ""),
            (page, [("texte", "Sicher bezahlen mit PayPal"), ("texte", "Wir verwenden Cookies")], "OK", ""), (page, [("texte", "Sicher bezahlen mit PayPal"), ("texte", "Warenkorb")], "Weiter einkaufen", ""),
            ("Schuhe", [("texte", "Sicher bezahlen mit PayPal"), ("champ", "Postleitzahl")], "Weiter", ""),
            ("", [("texte", "Are you sure you want to sign out? You will need your password in order to come back."), ("bouton", "No")], "Yes", ""),
            ("", [("texte", "Êtes-vous sûr de vouloir quitter ? Un transfert est en cours"), ("bouton", "Non")], "Oui", "")]
        for (name, cases) in [("Dans une page ou une grande fenêtre, sa boîte de dialogue demande un oui", wide), ("Un clic ou une touche de tous les jours ne demande rien", everyday)] {
            all(name, cases.flatMap { title, window, label, kind in
                [("\(window.first!.name) \(label)", needs(label, "bouton", window + [("bouton", label)], title: title, web: title == page), kind)]
                + ["return", "space"].map { ("\(window.first!.name) \($0)", needs(nil, "", window + [("bouton", label)], title: title, waits: false, keys: $0, web: title == page), kind) }
            })
        }
        all("Les raccourcis qui suppriment", ["cmd+delete", "cmd+backspace", "shift+delete", "ctrl+d", "alt+ctrl+delete"].map { ($0, needs(nil, waits: true, keys: $0), "delete") }
            + ["cmd+return", "ctrl+return", "alt+s", "cmd+shift+d"].map { ($0, needs(nil, waits: true, keys: $0), "") } + [("dans un navigateur", needs(nil, waits: true, keys: "ctrl+d", web: true), "")])

        // The question itself.
        func question(_ under: [Named], _ window: [Named] = [], called: String = "", keys: String = "", typed: String = "", about: String = "", kind: String = "delete") -> String {
            let (text, control) = Consent.question(kind, under: under, called: called, keys: keys, typed: typed, about: about, front: front(window + under))
            return text + (control.isEmpty ? "" : " — " + control)
        }
        all("La question nomme la chose", [
            ("ce que dit le modèle", question([("bouton", "Supprimer")], about: "Rapport.pdf"), L("Je supprime « %@ » ?", "Rapport.pdf") + " — Supprimer"),
            ("rien de dit", question([("bouton", "Supprimer")]), L("Je clique sur « %@ » ?", "Supprimer")),
            ("le bouton d'abord", question([("bouton", "Supprimer Devis.pdf")], about: "Rapport.pdf"), L("Je clique sur « %@ » ?", "Supprimer Devis.pdf")),
            ("une ligne", question([("ligne", "Rapport.pdf")]), L("Je supprime « %@ » ?", "Rapport.pdf")), ("une icône", question([], called: "Corbeille"), L("Je clique sur « %@ » ?", "Corbeille")),
            ("un montant", question([("bouton", "Payer 45 €")], kind: "pay"), L("Je clique sur « %@ » ?", "Payer 45 €")),
            ("montant affiché", question([("bouton", "Payer")], [("texte", "Total : 45,00 €")], about: "billet, 45 €", kind: "pay"), L("Je paie « %@ » ?", "billet, 45 €") + " — Payer"),
            ("montant absent de l'écran", question([("bouton", "Payer")], [("texte", "Total : 450 €")], about: "billet, 45 €", kind: "pay"), L("Je lance le paiement ?") + " — Payer"),
            ("montant sans sa monnaie", question([("bouton", "Payer")], [("texte", "Total : 450 €")], about: "billet, 45", kind: "pay"), L("Je lance le paiement ?") + " — Payer"),
            ("montant avec ses centimes", question([("bouton", "Payer")], [("texte", "Total : 450 €")], about: "billet, 45,00", kind: "pay"), L("Je lance le paiement ?") + " — Payer"),
            ("la livraison n'est pas le total", question([("bouton", "Payer")], [("texte", "Total : 450 €"), ("texte", "Livraison 45 €")], about: "billet, 45 €", kind: "pay"), L("Je lance le paiement ?") + " — Payer"),
            ("le total sans sa monnaie", question([("bouton", "Payer")], [("texte", "Total : 450 €"), ("texte", "Livraison 45 €")], about: "billet, 450", kind: "pay"), L("Je paie « %@ » ?", "billet, 450") + " — Payer"),
            ("quelle photo", question([("bouton", "Supprimer la photo")], about: "Mariage.jpg"), L("Je supprime « %@ » ?", "Mariage.jpg") + " — Supprimer la photo"),
            ("la photo, sans plus", question([("bouton", "Supprimer la photo")]), L("Je clique sur « %@ » ?", "Supprimer la photo")),
            ("tout", question([("bouton", "Supprimer tout")], about: "Rapport.pdf"), L("Je clique sur « %@ » ?", "Supprimer tout")),
            ("le nom est dans le bouton", question([("bouton", "Supprimer Projet Alpha")], about: "Projet Alpha"), L("Je clique sur « %@ » ?", "Supprimer Projet Alpha")),
            ("un raccourci", question([], keys: "⌘⌫"), L("Je supprime ce qui est sélectionné ?") + " — ⌘⌫"), ("un raccourci nommé", question([], keys: "⌘⌫", about: "Rapport.pdf"), L("Je supprime « %@ » ?", "Rapport.pdf") + " — ⌘⌫"),
            ("une boîte", question([("bouton", "OK")], [("texte", "Voulez-vous vraiment supprimer ces 3 éléments ?")]), L("Je clique sur « %@ » ?", "OK") + " — Voulez-vous vraiment supprimer ces 3 él…"),
            ("un texte à payer", question([], typed: "45", kind: "pay"), L("Je lance le paiement ?") + " — 45"),
            ("un nom trop long", question([("bouton", "Supprimer")], about: "un nom de fichier vraiment beaucoup trop long.pdf"), L("Je supprime « %@ » ?", "un nom de fichier vraiment beaucoup tro…") + " — Supprimer")])

        // After the yes.
        func spot(_ id: Int, _ role: String, _ label: String, _ x: Int, _ y: Int, _ w: Int = 30) -> ScreenControl { ScreenControl(id: id, role: role, label: label, frame: CGRect(x: x, y: y, width: w, height: 30)) }
        let bin = spot(1, "AXButton", "Supprimer", 900, 10), report = spot(2, "AXStaticText", "Rapport.pdf", 10, 60, 400), quote = spot(3, "AXStaticText", "Devis.pdf", 10, 100, 400)
        let rows = Front(app: 1, title: "Documents", controls: [bin, report, quote])
        func still(_ target: ScreenControl?, _ before: Front, hand: Consent.Hand = .away, about: String = "", _ change: (inout Front) -> Void) -> Bool {
            var now = before; change(&now)
            return Consent.same(target, before: before, now: now, hand: hand, about: about).yes
        }
        check("Après le oui, le même bouton est retrouvé, même renuméroté", still(bin, rows) { $0.controls = [spot(4, "AXButton", "Supprimer", 902, 11), report, quote] }, "")
        let line1 = spot(4, "AXButton", "Supprimer", 900, 60), line2 = spot(5, "AXButton", "Supprimer", 900, 100)
        let lines = Front(app: 1, title: "Documents", controls: [report, line1, quote, line2])
        var over = lines; over.under = [("bouton", "Supprimer"), ("ligne", "Rapport.pdf")]
        let changes: [(String, Bool)] = [
            ("une autre ligne dessous", still(line1, lines) { $0.controls = [spot(6, "AXStaticText", "Devis.pdf", 10, 60, 400), line1, spot(7, "AXStaticText", "Rapport.pdf", 10, 100, 400), line2] }),
            ("autre chose sous le point", still(nil, over) { $0.under = [("bouton", "Supprimer"), ("ligne", "Devis.pdf")] }),
            ("disparu", still(bin, rows) { $0.controls.removeFirst() }), ("ailleurs", still(bin, rows) { $0.controls[0] = spot(1, "AXButton", "Supprimer", 500, 10) }),
            ("un de plus", still(bin, rows) { $0.controls.append(spot(9, "AXButton", "Supprimer", 950, 10)) }), ("autre dossier", still(bin, rows) { $0.title = "Photos" }),
            ("autre app", still(bin, rows) { $0.app = 2 }), ("un nom qui ne dit rien, une fenêtre changée", still(bin, rows) { $0.controls.removeLast() }),
            ("un clic ailleurs entre-temps", still(bin, rows, hand: .used) { _ in }), ("un clic ailleurs, la chose dite", still(bin, rows, hand: .used, about: "Rapport.pdf") { _ in }), ("un raccourci, autre dossier", still(nil, rows) { $0.title = "Photos" })]
        let wrong = changes.filter(\.1).map(\.0)
        check("Après le oui, rien n'est fait si l'écran a changé", wrong.isEmpty, wrong.joined(separator: " | "))
        let named = spot(1, "AXButton", "Supprimer Rapport.pdf", 900, 10)
        check("Un bouton qui nomme la chose supporte le reste", still(named, Front(app: 1, controls: [named, quote]), hand: .used) { $0.controls.removeLast() }, "")
        // « Supprimer la photo » is the same on the next photo.
        let next = ["Supprimer la photo", "Delete event", "Supprimer la ligne", "Supprimer tout", "Supprimer cette facture"].flatMap { label in
            ["Mariage.jpg", "la photo du mariage", ""].filter { about in
                let remove = spot(1, "AXButton", label, 900, 10), viewer = Front(app: 1, title: "Photos", controls: [remove, spot(2, "AXStaticText", "Mariage.jpg", 10, 300)])
                return still(remove, viewer, about: about) { $0.controls[1] = spot(2, "AXStaticText", "Contrat.jpg", 10, 300) } || still(remove, viewer, hand: .used, about: about) { _ in }
            }.map { "\(label), « \($0) »" }
        }
        check("« Supprimer la photo » ne supprime pas la photo suivante", next.isEmpty, next.joined(separator: " | "))
        // A notice, « écrit… »: what names the thing, the rows and the amounts are what counts.
        let mails = Front(app: 1, title: "Réception", controls: [bin, spot(2, "AXStaticText", "Réunion de jeudi", 10, 60, 400), spot(3, "AXStaticText", "en ligne", 10, 100)])
        let notice = spot(9, "AXStaticText", "Conversation placée dans la corbeille", 300, 400)
        func mail(_ hand: Consent.Hand = .away, _ change: (inout Front) -> Void) -> Bool { still(bin, mails, hand: hand, about: "Réunion de jeudi", change) }
        check("Un avis qui passe n'annule pas le oui", mail { $0.controls.removeLast() } && mail { $0.controls += [notice, spot(10, "AXButton", "Annuler", 520, 400)] }
              && mail { $0.controls[2] = spot(3, "AXStaticText", "écrit…", 10, 100) }, "")
        let bill = Front(app: 1, controls: [spot(1, "AXButton", "Payer", 900, 10), spot(2, "AXStaticText", "Billet de train", 10, 60), spot(3, "AXStaticText", "Total : 45 €", 10, 100)])
        let moved = [("un autre mail", mail { $0.controls[1] = spot(2, "AXStaticText", "Dentiste", 10, 60, 400) }), ("une ligne de plus", mail { $0.controls.append(spot(9, "AXRow", "Dentiste", 10, 200)) }),
                     ("une case de plus", mail { $0.controls.append(spot(9, "AXCheckBox", "Tout sélectionner", 10, 200)) }), ("une autre boîte", mail { $0.title = "Envoyés" }),
                     ("un avis, sans savoir quoi", still(bin, mails) { $0.controls.append(notice) }), ("défilé, le mail n'est plus là", mail(.scrolled) { $0.controls.remove(at: 1) }),
                     ("un autre total", still(bill.controls[0], bill, about: "Billet de train") { $0.controls[2] = spot(3, "AXStaticText", "Total : 450 €", 10, 100) }),
                     ("un autre total, défilé", still(bill.controls[0], bill, hand: .scrolled, about: "Billet de train") { $0.controls[2] = spot(3, "AXStaticText", "Total : 450 €", 10, 100) })].filter(\.1).map(\.0)
        check("Ce qui dit de quoi il s'agit ne doit pas avoir changé", moved.isEmpty, moved.joined(separator: " | "))
        check("Faire défiler pour vérifier n'annule pas le oui", mail(.scrolled) { $0.controls.append(spot(9, "AXRow", "Dentiste", 10, 200)) } && still(bin, rows, hand: .scrolled) { _ in }, "")
        let ticking = Front(app: 1, title: "(3) Documents", controls: rows.controls + [spot(8, "AXStaticText", "14:05", 0, 480), spot(9, "AXStaticText", "45 %", 60, 480)])
        check("Une horloge ou un compteur n'est pas un autre écran", still(bin, ticking) { $0.title = "(4) Documents"; $0.controls[3] = spot(8, "AXStaticText", "14:06", 0, 480); $0.controls[4] = spot(9, "AXStaticText", "46 %", 60, 480) }, "")

        // The guard: refused before anything is asked, asked for what is declared in the user's own words.
        func verdict(_ tool: String, _ args: [String: Any], _ target: ScreenControl? = nil) -> String {
            switch guardian.check(tool: tool, args: args, at: nil, target: target, front: { rows }) {
            case .allow: return "va"
            case .block: return "refusé"
            case .confirm: return "3 s"
            case .ask(let text, let control, _): return text + (control.isEmpty ? "" : " — " + control)
            }
        }
        all("Le garde-fou demande, attend ou refuse", [
            ("Supprimer", verdict("click", ["label": "Supprimer", "about": "Rapport.pdf"], bin), L("Je supprime « %@ » ?", "Rapport.pdf") + " — Supprimer"),
            ("clic droit, qui ouvre un menu", verdict("click", ["label": "Supprimer", "button": "right"], bin), "3 s"),
            ("clic droit annoncé", verdict("click", ["label": "Rapport.pdf", "button": "right", "intent": "delete", "about": "Rapport.pdf"], bin), "3 s"), ("Envoyer", verdict("click", ["label": "Envoyer"]), "3 s"),
            ("carte bancaire dans un champ Payer", verdict("type_text", ["label": "Payer", "text": "4111 1111 1111 1111", "submit": true]), "refusé"),
            ("banque dans un champ Envoyer", verdict("type_text", ["label": "Envoyer", "text": "https://www.paypal.com/"]), "refusé"),
            ("payer, tapé", verdict("type_text", ["label": "Montant", "text": "45", "submit": true, "intent": "pay"]), L("Je lance le paiement ?") + " — 45"),
            ("löschen", verdict("click", ["label": "X", "intent": "löschen"]), L("Je clique sur « %@ » ?", "X")), ("enviar", verdict("click", ["label": "X", "intent": "enviar"]), "3 s"),
            ("comprar", verdict("click", ["label": "X", "intent": "comprar"]), L("Je lance le paiement ?") + " — X"), ("none", verdict("click", ["label": "X", "intent": "none"]), "va"),
            ("à valider", verdict("click", ["label": "Devis à valider"]), "va"), ("ich bin", verdict("click", ["label": "Ich bin dabei"]), "va")])
        check("Un bouton sans nom d'une barre d'outils attend, pas un point d'une page",
              Consent.namelessButton(["AXButton", "AXGroup", "AXToolbar", "AXWindow"]) && Consent.namelessButton(["AXImage", "AXSheet"]) && !Consent.namelessButton(["AXButton", "AXWebArea", "AXToolbar"])
              && !Consent.namelessButton(["AXGroup", "AXToolbar"]) && !Consent.namelessButton(["AXButton", "AXGroup", "AXWindow"]), "")
    }

    /// `--selftest --session <fake_brain.py>`: the real session code (words, start on the words, simple commands,
    /// GPT-Live's delegations, stop, taking the mouse back) fed with timed words and delegations, a stand-in
    /// brain and actions that are only recorded. Checks who speaks what, and how soon the first action starts.
    private static func sessionTrial(fakeBrain: String) {
        line("")
        line("Session simulée (paroles et délégations minutées, cerveau factice, actions non exécutées)")
        var session: SessionController!
        DispatchQueue.main.sync { session = SessionController() }
        session.locked = { false }  // these tests also run on a Mac left locked
        session.dryRun = true
        Trace.enabled = false
        let lock = NSLock()
        var spoken: [(text: String, delegation: String?, at: Date)] = []
        session.testSpoken = { text, delegation in
            lock.lock(); spoken.append((text, delegation, Date())); lock.unlock()
        }
        guard session.testGoLive(brain: ["/usr/bin/python3", fakeBrain]) else {
            check("Cerveau factice prêt", false, "ne démarre pas (\(fakeBrain))")
            return
        }
        func said(_ delegation: String) -> [String] {
            lock.lock(); defer { lock.unlock() }
            return spoken.filter { $0.delegation == delegation }.map(\.text)
        }
        func allSaid() -> Int { lock.lock(); defer { lock.unlock() }; return spoken.count }
        func waitFor(_ delegation: String, _ seconds: Double) -> String? {
            let limit = Date().addingTimeInterval(seconds)
            while Date() < limit {
                if let text = said(delegation).first { return text }
                usleep(20_000)
            }
            return nil
        }
        /// Says the words, and returns when the first action ran (seconds after the words), if one did.
        func firstAction(after count: Int, within seconds: Double, from start: Date) -> Double? {
            let limit = Date().addingTimeInterval(seconds)
            while Date() < limit {
                if session.testActionTimes.count > count { return session.testActionTimes[count].timeIntervalSince(start) }
                usleep(5_000)
            }
            return nil
        }
        func pause(_ seconds: Double) { usleep(useconds_t(seconds * 1_000_000)) }
        var timings: [String: Int] = [:]

        // The sound of a session opening, then its hello.
        let wav = Chime.wav
        let samples = wav.dropFirst(44).withUnsafeBytes { Array($0.bindMemory(to: Int16.self)) }
        let peak = samples.map { abs(Int($0)) }.max() ?? 0
        check("Le son d'ouverture est court, doux et finit en silence",
              NSSound(data: wav) != nil && samples.count < 44_100 * 7 / 10 && peak > 2_000 && peak < 10_000 && abs(Int(samples.last ?? 9_999)) < 60,
              "\(samples.count * 1000 / 44_100) ms, crête \(peak), fin \(samples.last ?? -1)")
        session.testGreet()
        check("Elle dit bonjour une fois à l'ouverture", spoken.map(\.text) == ["Bonjour !"], "\(spoken.map(\.text))")
        lock.lock(); spoken = []; lock.unlock()

        // 1. A simple command: runs on the words, no model; the voice's delegation then says the result.
        var before = session.testActions.count
        var t = Date()
        session.testHear("Ouvre Notes")
        let fastAt = firstAction(after: before, within: 1.5, from: t)
        pause(max(0, 0.9 - Date().timeIntervalSince(t)))
        session.testDelegate("d1")
        let s1 = waitFor("d1", 2)
        check("« Ouvre Notes » part sans modèle", fastAt != nil && session.testActions.suffix(1).first?.hasPrefix("open_app") == true,
              fastAt.map { String(format: "1re action %.0f ms après les mots", $0 * 1000) } ?? "aucune action")
        check("La voix dit le résultat de la commande simple", s1 == "Notes est ouvert.", s1 ?? "rien dit")
        timings["fast_ms"] = Int((fastAt ?? 0) * 1000)
        pause(4.5)

        // 2. An order for the brain: starts on the words, before the voice delegates.
        before = session.testActions.count
        t = Date()
        session.testHear("Cherche les factures de novembre")
        pause(0.9)
        session.testDelegate("d2")
        let orderAt = firstAction(after: before, within: 2, from: t)
        let s2 = waitFor("d2", 3)
        check("Un ordre part avant la délégation de la voix", orderAt != nil && orderAt! < 1.5,
              orderAt.map { String(format: "1re action %.0f ms après les mots (délégation à 900 ms)", $0 * 1000) } ?? "aucune action")
        check("La voix dit le résultat de l'ordre", s2?.hasPrefix("Fait : Cherche les factures") == true, s2 ?? "rien dit")
        timings["order_ms"] = Int((orderAt ?? 0) * 1000)
        pause(4.5)

        // 3. Small talk the voice keeps for itself: nothing moves, nothing is said by Talaria.
        before = session.testActions.count
        let saidBefore = allSaid()
        session.testHear("Bonjour, ça va ?")
        pause(5)
        check("Les bavardages ne déclenchent rien", session.testActions.count == before && allSaid() == saidBefore,
              "\(session.testActions.count - before) action(s), \(allSaid() - saidBefore) réponse(s)")

        // 4. A question the voice does delegate: the answer prepared on the words is said at once.
        session.testHear("Quelle heure est-il ?")
        pause(0.9)
        t = Date()
        session.testDelegate("d4")
        let s4 = waitFor("d4", 2)
        let answerDelay = Date().timeIntervalSince(t)
        check("Une question déléguée est répondue", s4 == "Réponse : Quelle heure est-il ?",
              (s4 ?? "rien dit") + String(format: " (%.0f ms après la délégation)", answerDelay * 1000))
        pause(4.5)

        // 5. A request said in two breaths: the simple part runs, the rest goes to the brain, one answer.
        before = session.testActions.count
        session.testHear("Ouvre la Calculette")
        pause(1.0)
        session.testHear("et calcule douze fois sept")
        pause(0.5)
        session.testDelegate("d5")
        let s5 = waitFor("d5", 3)
        pause(0.5)
        let done5 = Array(session.testActions.dropFirst(before))
        check("En deux temps : l'appli s'ouvre puis le cerveau calcule",
              done5.first?.hasPrefix("open_app") == true && done5.count == 2 && s5?.contains("calcule douze fois sept") == true
                && s5?.contains("Ouvre la Calculette") == true && said("d5").count == 1,
              "\(done5.joined(separator: ", ")) → « \(s5 ?? "rien") »")
        pause(4.5)

        // 6. The voice delegates before the words arrive: they are waited for.
        before = session.testActions.count
        session.testDelegate("d6")
        pause(0.3)
        session.testHear("Ouvre Mail")
        let s6 = waitFor("d6", 3)
        check("Délégation avant les mots", s6 == "Mail est ouvert." && session.testActions.count == before + 1,
              s6 ?? "rien dit")
        pause(4.5)

        // 7. « Stop » during a long task: the rest of the plan never runs.
        before = session.testActions.count
        session.testHear("Cherche le long rapport")
        pause(0.9)
        session.testDelegate("d7")
        pause(0.8)
        session.testHear("Stop")
        pause(0.6)
        session.testDelegate("d8")
        let s8 = waitFor("d8", 2)
        pause(2.5)
        let done7 = Array(session.testActions.dropFirst(before))
        check("« Stop » arrête la tâche en cours", done7 == ["click «A»"] && s8 == L("D'accord, j'arrête."),
              "\(done7.joined(separator: ", ")) ; voix : « \(s8 ?? "rien") »")
        pause(4.5)

        // 8. The user takes the mouse mid-turn: what was planned is dropped and the brain replans.
        before = session.testActions.count
        session.testHear("Cherche le long devis")
        pause(0.9)
        session.testDelegate("d9")
        pause(0.6)
        session.testTakeover()
        let s9 = waitFor("d9", 5)
        let done9 = Array(session.testActions.dropFirst(before))
        check("Reprise de la souris : le reste du plan est abandonné et replanifié",
              done9 == ["click «A»"] && s9?.contains("actions=ok,non") == true && s9?.contains("note=oui") == true,
              "\(done9.joined(separator: ", ")) → « \(s9 ?? "rien") »")
        pause(4.5)

        // 8b. The user only moves the mouse: the screen is the same, so the plan goes on to its end, unreplanned.
        before = session.testActions.count
        session.testHear("Cherche le long bilan")
        pause(0.9)
        session.testDelegate("d9b")
        pause(0.6)
        session.testTakeover(changed: false)
        let s9b = waitFor("d9b", 5)
        let done9b = Array(session.testActions.dropFirst(before))
        check("Souris seulement déplacée : le plan continue jusqu'au bout",
              done9b == ["click «A»", "click «B»"] && s9b?.contains("actions=ok,ok") == true && s9b?.contains("note=non") == true,
              "\(done9b.joined(separator: ", ")) → « \(s9b ?? "rien") »")
        pause(4.5)

        // 8c. The user clicks somewhere before an app is opened: opening needs no mouse, and what follows is in that app.
        before = session.testActions.count
        session.testHear("Prépare mon voyage")
        pause(0.9)
        session.testDelegate("d9c")
        pause(0.6)
        session.testTakeover()
        let s9c = waitFor("d9c", 5)
        let done9c = Array(session.testActions.dropFirst(before))
        check("Reprise de la souris avant une ouverture : elle se fait, et la suite aussi",
              done9c == ["click «A»", "open_app Plans", "click «B»"] && s9c?.contains("actions=ok,ok,ok") == true && s9c?.contains("note=non") == true,
              "\(done9c.joined(separator: ", ")) → « \(s9c ?? "rien") »")
        pause(4.5)

        // 8d. « Stop » before the opening: it does not happen.
        before = session.testActions.count
        session.testHear("Prépare mon voyage")
        pause(0.9)
        session.testDelegate("d9d")
        pause(0.6)
        session.testTakeover()
        session.testHear("Stop")
        pause(3)
        let done9d = Array(session.testActions.dropFirst(before))
        check("« Stop » empêche une ouverture prévue", done9d == ["click «A»"], done9d.joined(separator: ", "))
        pause(4.5)

        // 8e. During the three seconds before a send: a refusal stops it, other words hold it, a yes lets it go.
        func sends(_ said: String?, after seconds: Double) -> (at: Double?, voice: String?) {
            let count = session.testActionTimes.count
            session.testHear("Envoie le mot à Paul")
            pause(0.9)
            session.testDelegate("s\(count)")
            let limit = Date().addingTimeInterval(4)
            while !session.testCounting(), Date() < limit { usleep(20_000) }
            let began = Date()
            var voice: String?
            if let said {
                pause(seconds)
                session.testHear(said)
                pause(1.0)
                if FastPath.isRefusal(said) { session.testDelegate("r\(count)"); voice = waitFor("r\(count)", 2) }
            }
            pause(max(0, 6.5 - Date().timeIntervalSince(began)))
            let at = session.testActionTimes.count > count ? session.testActionTimes[count].timeIntervalSince(began) : nil
            pause(4.5)
            return (at, voice)
        }
        let plain = sends(nil, after: 0).at
        check("Sans un mot, l'envoi part après le décompte", plain.map { $0 > 2.5 && $0 < 3.8 } == true, "\(plain.map { "\($0) s" } ?? "jamais")")
        let no = sends("Ne l'envoie pas", after: 1)
        check("« Ne l'envoie pas » pendant le décompte arrête l'envoi", no.at == nil && no.voice == L("D'accord."),
              "\(no.at.map { "parti à \($0) s" } ?? "pas parti") ; voix : « \(no.voice ?? "rien") »")
        let held = sends("c'est pour Marie", after: 2.4).at
        check("D'autres mots retiennent l'envoi, le temps de les comprendre", held.map { $0 > 3.9 } != false, "\(held.map { "\($0) s" } ?? "jamais")")
        let yes = sends("Oui, vas-y", after: 1).at
        check("« Oui, vas-y » le laisse partir", yes.map { $0 < 3.8 } == true, "\(yes.map { "\($0) s" } ?? "jamais")")

        // 9. Small talk, then an order: the voice's delegation goes to the order, not to the small talk.
        session.testHear("Bonjour")
        pause(1.2)
        session.testHear("Ouvre Notes")
        pause(0.9)
        session.testDelegate("d10")
        let s10 = waitFor("d10", 2)
        check("Après un bavardage, la délégation va au bon ordre", s10 == "Notes est ouvert.", s10 ?? "rien dit")

        // 10. A simple command that is not that simple: the brain takes over.
        pause(4.5)
        session.testHear("Clique sur introuvable")
        pause(0.9)
        session.testDelegate("d11")
        let s11 = waitFor("d11", 3)
        check("Commande simple en échec : le cerveau prend le relais", s11?.hasPrefix("Fait : Clique sur introuvable") == true,
              s11 ?? "rien dit")

        // 11. A pause in the middle of the sentence ("Ouvre la… Calculette"): nothing starts on half a sentence.
        pause(4.5)
        before = session.testActions.count
        session.testHear("Ouvre la")
        pause(0.8)
        session.testHear(" Calculette")
        pause(1.0)
        session.testDelegate("d12")
        let s12 = waitFor("d12", 2)
        let done12 = Array(session.testActions.dropFirst(before))
        check("Phrase hésitante : rien ne part sur une moitié de phrase", done12 == ["open_app calculette"] && s12 == "Calculette est ouvert.",
              "\(done12.joined(separator: ", ")) → « \(s12 ?? "rien") »")

        // 12. Started, hesitated, finished with a filler: as people talk.
        pause(4.5)
        before = session.testActions.count
        session.testHear("Tu pourrais")
        pause(2.2)
        session.testHear(" ouvrir la calculatrice, par exemple")
        pause(0.9)
        session.testDelegate("d13")
        let s13 = waitFor("d13", 2)
        let done13 = Array(session.testActions.dropFirst(before))
        check("« Tu pourrais… ouvrir la calculatrice, par exemple »", done13 == ["open_app calculatrice"],
              "\(done13.joined(separator: ", ")) → « \(s13 ?? "rien") »")

        // Said for real on 19/12: a noise, a pause after the verb, then the place. One request, whole, and not before.
        before = session.testActions.count
        session.testHear("[lip smack")
        pause(0.9)
        session.testHear("] Est-ce que tu peux aller")
        pause(1.2)
        let early = session.testActions.count - before
        session.testHear(" dans le bouton réglages qui est sur cette page")
        pause(0.9)
        session.testDelegate("dlip")
        let lip = waitFor("dlip", 4)
        check("« Est-ce que tu peux aller… » attend la fin de la phrase",
              early == 0 && lip?.contains("Est-ce que tu peux aller dans le bouton réglages qui est sur cette page") == true && lip?.contains("lip") == false,
              lip ?? "rien dit")
        pause(4.5)


        // 13. A request that is no order in form, said in two halves, whose work lasts over 4 s: done to the end.
        pause(4.5)
        before = session.testActions.count
        session.testHear("Neuf fois cinq")
        pause(0.8)
        session.testHear(" fois dix fois trente-deux")
        pause(0.9)
        session.testDelegate("d14")
        let s14 = waitFor("d14", 12)
        check("Calcul dit en deux fois, long à faire : va jusqu'au bout", session.testActions.count - before == 12
                && s14?.contains("Neuf fois cinq fois dix fois trente-deux") == true,
              "\(session.testActions.count - before)/12 actions → « \(s14 ?? "rien") »")

        // 14. « Ouais » in the middle of the work, delegated by the voice: the work goes on.
        pause(4.5)
        before = session.testActions.count
        session.testHear("Neuf fois cinq fois deux")
        pause(0.9)
        session.testDelegate("d15")
        pause(2)
        session.testHear("Ouais")
        pause(0.7)
        session.testDelegate("d16")
        let s16 = waitFor("d16", 12)
        check("« Ouais » n'interrompt pas la tâche", session.testActions.count - before == 12 && s16?.hasPrefix("Fait") == true,
              "\(session.testActions.count - before)/12 actions → « \(s16 ?? "rien") »")

        // 15. « Top » on its own: nothing moves, even if the voice delegates it.
        pause(4.5)
        before = session.testActions.count
        session.testHear("Top !")
        pause(0.8)
        session.testDelegate("d17")
        let s17 = waitFor("d17", 4)
        check("« Top ! » ne déclenche rien", session.testActions.count == before && s17 == L("D'accord."), s17 ?? "rien dit")

        // 16. Two places fit: the question comes with its choices, and « le deuxième » goes to the brain at once, named.
        pause(4.5)
        session.testHear("Montre le Mont-Saint-Michel")
        pause(0.9)
        session.testDelegate("d18")
        let s18 = waitFor("d18", 3)
        pause(0.3)
        let shown = DispatchQueue.main.sync { Activity.shared.choices.map(\.title) }
        check("Plusieurs lieux possibles : la question vient avec ses choix",
              s18 == "Il y a deux Mont-Saint-Michel. Lequel ?" && shown.count == 2 && DispatchQueue.main.sync { Activity.shared.words.text } == s18,
              "« \(s18 ?? "rien") » + \(shown.joined(separator: " / "))")
        pause(2)
        before = session.testActions.count
        t = Date()
        session.testHear("Le deuxième")
        let pickAt = firstAction(after: before, within: 2, from: t)
        pause(0.9)
        session.testDelegate("d19")
        let s19 = waitFor("d19", 3)
        pause(0.5)
        let gone = DispatchQueue.main.sync { Activity.shared.choices.isEmpty }
        check("« Le deuxième » : part sans attendre la voix, nommé pour le cerveau",
              pickAt != nil && s19?.contains("Le deuxième (2. Mont Saint-Michel de Brasparts)") == true && gone,
              (pickAt.map { String(format: "1re action %.0f ms après les mots, ", $0 * 1000) } ?? "aucune action, ") + (s19 ?? "rien dit"))

        // 17. « Aucun »: the choices go, and nothing starts on the words.
        pause(4.5)
        session.testHear("Montre le Mont-Saint-Michel")
        pause(0.9)
        session.testDelegate("d20")
        _ = waitFor("d20", 3)
        pause(1.5)
        before = session.testActions.count
        session.testHear("Aucun des deux")
        pause(1.5)
        let none = DispatchQueue.main.sync { Activity.shared.choices.isEmpty }
        check("« Aucun des deux » range les choix sans rien lancer", none && session.testActions.count == before,
              "choix \(none ? "rangés" : "encore là"), \(session.testActions.count - before) action(s)")

        // 18. « Une seconde »: not a pick; nothing starts and the choices stay. Then the voice hands over « la deuxième »
        // before the words have settled: it still reaches the brain named, and the choices go.
        pause(4.5)
        session.testHear("Montre le Mont-Saint-Michel")
        pause(0.9)
        session.testDelegate("d22")
        _ = waitFor("d22", 3)
        pause(1.5)
        before = session.testActions.count
        session.testHear("Une seconde")
        pause(1.5)
        let stays = DispatchQueue.main.sync { Activity.shared.choices.count }
        check("« Une seconde » ne choisit rien", stays == 2 && session.testActions.count == before,
              "\(stays) choix affichés, \(session.testActions.count - before) action(s)")
        pause(3)
        session.testHear("La deuxième")
        session.testDelegate("d23")
        let s23 = waitFor("d23", 4)
        pause(0.6)
        let gone23 = DispatchQueue.main.sync { Activity.shared.choices.isEmpty }
        check("Délégation avant la fin des mots : le choix est nommé quand même",
              s23?.contains("La deuxième (2. Mont Saint-Michel de Brasparts)") == true && gone23, s23 ?? "rien dit")


        // 25. The brain refuses (Hermes quota): the error stays past the reading time, until the next request.
        session.testHear("Cherche le quota du jour")
        pause(0.9)
        session.testDelegate("d25")
        pause(13)
        let problem25 = DispatchQueue.main.sync { Activity.shared.problem }
        check("Une erreur du cerveau reste jusqu'à la demande suivante",
              problem25.contains("Quota Hermes") && !DispatchQueue.main.sync { Activity.shared.restsAsSphere }, problem25)

        // 29. A click whose page arrives half a second later: the controls sent are those of that page.
        ElementMap.testWindow = {
            let since = session.testActions.last == "click «X»" ? session.testActionTimes.last.map { Date().timeIntervalSince($0) } ?? 0 : 0
            return [ScreenControl(id: 1, role: "AXButton", label: (0.5..<3).contains(since) ? "Page neuve" : "Ancienne page",
                                  frame: CGRect(x: 0, y: 0, width: 80, height: 20))]
        }
        ScreenStreamer.testSettle = 0.7
        pause(3)
        session.testHear("Cherche la page qui change")
        pause(0.9)
        session.testDelegate("d29")
        let s29 = waitFor("d29", 4)
        ElementMap.testWindow = nil
        ScreenStreamer.testSettle = nil
        check("Après un clic, la liste des contrôles est celle de l'écran montré", s29?.contains("écran=Page neuve") == true, s29 ?? "rien dit")

        // 30. A hand that brushes the mouse: the app waits for it to stop by itself. Told to the brain, it cost one more
        // trip to the model, with no screenshot, for a task already done.
        session.testHandOnMouse()
        session.testHear("Cherche dans mes mails de main")
        pause(0.9)
        session.testDelegate("d30")
        let s30 = waitFor("d30", 4)
        check("Une main qui frôle la souris ne coûte pas un aller-retour de plus", s30?.contains("remarques=0") == true, s30 ?? "rien dit")

        // 31. An app opened, then its result read in a later turn: only what is new since the list the brain was sent.
        ElementMap.testWindow = {
            let since = session.testActionTimes.last.map { Date().timeIntervalSince($0) } ?? 0
            let shown = session.testActions.last == "click «X»" ? ["45", "2 150"] : since < 0.2 ? ["Chargement"] : ["45"]
            return shown.enumerated().map { ScreenControl(id: $0.offset + 1, role: "AXStaticText", label: $0.element,
                                                          frame: CGRect(x: 0, y: 30 * $0.offset, width: 80, height: 20)) }
        }
        ScreenStreamer.testSettle = 0.3
        pause(3)
        session.testHear("Cherche le total du tableau")
        pause(0.9)
        session.testDelegate("d31")
        let s31 = waitFor("d31", 5)
        ElementMap.testWindow = nil
        ScreenStreamer.testSettle = nil
        check("Un nombre déjà montré au cerveau n'est jamais lu comme le résultat", s31?.contains("lu=rien, 2 150") == true, s31 ?? "rien dit")

        // 24. The stop button during a task: the task stops, the session goes on; with nothing running, it ends.
        before = session.testActions.count
        session.testHear("Cherche le long rapport du stop")
        pause(0.9)
        session.testDelegate("d24")
        pause(0.8)
        let wasBusy = DispatchQueue.main.sync { Activity.shared.busy }
        DispatchQueue.main.sync { session.testPressStop() }
        pause(2.5)
        let done24 = Array(session.testActions.dropFirst(before))
        check("Le stop arrête la tâche, pas la séance",
              wasBusy && session.phase == .live && !DispatchQueue.main.sync { Activity.shared.busy } && done24 == ["click «A»"],
              "occupée avant : \(wasBusy), \(session.phase), \(done24.joined(separator: ", "))")
        // 24a. A long stretch without a gesture (web searches, a slow model): still under way. The 45 s are 1 s here.
        pause(4.5)
        DispatchQueue.main.sync { Activity.shared.begin(); Activity.shared.patience = 1 }
        session.testHear("Cherche en silence")
        pause(0.9)
        session.testDelegate("d24a")
        pause(5)
        let still = DispatchQueue.main.sync { Activity.shared.busy }
        DispatchQueue.main.sync { session.testPressStop() }
        pause(0.5)
        check("Une longue recherche sans geste reste en cours, et le stop ne ferme pas la séance", still && session.phase == .live, "occupée : \(still), \(session.phase)")
        if session.phase != .live { _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain]) }
        DispatchQueue.main.sync { Activity.shared.begin(); Activity.shared.asked("x"); Activity.shared.working("perdue") }
        pause(2.6)
        check("Une demande dont personne ne s'occupe plus est oubliée", !DispatchQueue.main.sync { Activity.shared.busy }, "")
        DispatchQueue.main.sync { Activity.shared.patience = 45 }

        // 24b. « Merci » or « Et aussi dans… » said while a request still waits for the voice, which then hands over: that
        // request is being done, and the stop button stops it.
        for (word, delegation) in [("Merci", "d24b"), ("Et aussi dans…", "d24c")] {
            pause(4.5)
            DispatchQueue.main.sync { Activity.shared.begin() }
            before = session.testActions.count
            session.testHear("Le long rapport de mardi")
            pause(1)
            session.testHear(word)
            session.testDelegate(delegation)
            pause(1.4)
            let busy = DispatchQueue.main.sync { Activity.shared.busy }
            DispatchQueue.main.sync { session.testPressStop() }
            pause(2.5)
            let done = Array(session.testActions.dropFirst(before))
            check("Après « \(word) », le stop arrête la tâche, pas la séance", busy && session.phase == .live && done == ["click «A»"],
                  "occupée : \(busy), \(session.phase), \(done.joined(separator: ", "))")
            if session.phase != .live { _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain]) }
        }
        DispatchQueue.main.sync { session.testPressStop() }
        pause(0.5)
        check("Sans tâche, le stop ferme la séance", session.phase == .idle, "\(session.phase)")

        // 32. The microphone cut in one session is still cut for the next one's voice, as the capsule shows.
        let cut = DispatchQueue.main.sync { () -> [Bool] in
            session.toggleMic()
            let now = session.testVoiceMuted()
            session.stop(reason: "Arrêté.")
            let later = session.testVoiceMuted()
            session.toggleMic()
            return [now, later, session.testVoiceMuted(), session.testMicOn()]
        }
        check("Un micro coupé le reste à la séance suivante", cut == [true, true, false, true], "\(cut)")

        // 33. The screen goes dark, or another user takes the Mac, in the middle of a task: the session ends, its next action never runs.
        for name in [NSWorkspace.screensDidSleepNotification, NSWorkspace.sessionDidResignActiveNotification] {
            _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain])
            before = session.testActions.count
            session.testHear("Cherche le long rapport du verrou")
            pause(0.9)
            session.testDelegate("v\(before)")
            pause(0.8)
            let live = session.phase == .live
            DispatchQueue.main.sync { NSWorkspace.shared.notificationCenter.post(name: name, object: nil) }
            pause(2.5)
            let ran = Array(session.testActions.dropFirst(before))
            check("Plus personne devant l'écran : la séance se ferme, le geste suivant ne part pas", live && session.phase == .idle && ran == ["click «A»"],
                  "en cours : \(live), puis \(session.phase), \(ran.joined(separator: ", "))")
        }
        session.locked = { true }
        let behind = DispatchQueue.main.sync { session.errand("Une tâche longue") }
        check("Écran verrouillé : une tâche de Hermes ne commence pas, et dit pourquoi",
              behind["ok"] as? Bool == false && (behind["error"] as? String)?.contains(L("Ton écran est en veille ou verrouillé : réveille-le, puis relance Talaria.")) == true
              && session.phase == .idle, "\(behind)")
        session.locked = { false }

        // 27. The plan of a request: ticked as it goes, folded a moment after the answer, gone at once on a stop.
        _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain])
        func plan() -> String { DispatchQueue.main.sync { Activity.shared.stages.map(\.state.rawValue).joined(separator: " ") } }
        session.testHear("Prépare mon projet"); pause(0.5); session.testDelegate("d27")
        var seen27: [String] = []
        let planEnd = Date().addingTimeInterval(9)
        while Date() < planEnd { let now = plan(); if now != seen27.last { seen27.append(now) }; usleep(30_000) }
        let wanted = ["doing todo todo", "done doing todo", "done done todo", ""]
        check("Le plan avance avec les gestes, puis se range", Array(seen27.filter { $0 != "todo todo todo" }.drop { $0.isEmpty }) == wanted, "\(seen27)")
        session.testHear("Prépare un autre projet"); pause(0.5); session.testDelegate("d28")
        let started = Date().addingTimeInterval(5)
        while plan().isEmpty && Date() < started { usleep(20_000) }
        let before28 = plan()
        DispatchQueue.main.sync { session.testPressStop() }
        pause(0.2)
        check("Un stop range le plan aussitôt", !before28.isEmpty && plan().isEmpty, "\(before28) / \(plan())")
        // 29. « Stop » said, heard before the voice hands it over, then after: the plan goes, and nothing runs any more.
        func busy() -> Bool { DispatchQueue.main.sync { Activity.shared.busy } }
        func until(_ wanted: String) { let limit = Date().addingTimeInterval(6); while plan() != wanted && Date() < limit { usleep(20_000) } }
        pause(4.5)
        session.testHear("Prépare mon projet"); pause(0.9); session.testDelegate("d29")
        until("done doing todo")
        let before29 = plan()
        session.testHear("Stop"); pause(0.6)
        let words29 = plan(), busy29 = busy()
        session.testDelegate("d30"); pause(0.5)
        check("« Stop » dit range le plan aussitôt", before29 == "done doing todo" && words29.isEmpty && !busy29 && said("d30") == [L("D'accord, j'arrête.")],
              "\(before29) / \(words29.isEmpty ? "rangé" : words29), occupée : \(busy29), \(said("d30"))")
        pause(4.5)
        session.testHear("Prépare mon projet"); pause(0.9); session.testDelegate("d31")
        until("done doing todo")
        let before31 = plan()
        func loud() { session.testSound(0); session.testSound(0.5) }
        loud(); session.testHear("Stop"); session.testDelegate("d32")
        for _ in 0..<10 { loud(); pause(0.1) }  // the microphone still hears someone: the voice hands it over first
        pause(0.5)
        check("« Stop » passé par la voix aussi", before31 == "done doing todo" && plan().isEmpty && !busy() && said("d32") == [L("D'accord.")],
              "\(before31) / \(plan().isEmpty ? "rangé" : plan()), occupée : \(busy()), \(said("d32"))")

        // 30. Words the voice never takes as a request: no plan for them, not even for a moment.
        pause(4.5)
        before = session.testActions.count
        session.testHear("Demain il faudra que je prépare mon projet")
        var shown30 = Set<String>()
        for _ in 0..<200 { shown30.insert(plan()); pause(0.03) }
        check("Pas de plan pour des mots qui ne sont pas une demande", shown30 == [""] && session.testActions.count == before,
              "\(shown30.sorted()), \(session.testActions.count - before) action(s)")

        // 31. The Stop button of a Hermes conversation: no tick for the stage it stopped.
        let errand31 = DispatchQueue.main.sync { session.errand("Prépare mon projet")["id"] as? String ?? "" }
        until("done doing todo")
        let stage31 = plan()
        DispatchQueue.main.sync { session.cancelErrand(errand31) }
        pause(0.2)
        check("Une demande arrêtée depuis Hermes range son plan", stage31 == "done doing todo" && plan().isEmpty, "\(stage31) / \(plan())")

        // 32. A stop while the plan arrives: it does not come back after it.
        pause(1)
        DispatchQueue.main.sync { session.ask("Prépare mon projet") }
        pause(0.2)
        let busy32 = busy()
        DispatchQueue.main.sync { usleep(1_500_000); session.testPressStop() }
        pause(1)
        check("Un stop pendant l'arrivée du plan ne le ramène pas", busy32 && plan().isEmpty && !busy(), "occupée avant : \(busy32), \(plan())")
        // 33. The user takes the request back by hand: the plan folds while they are at it, then comes back with its ticks.
        // A mere move leaves it there.
        func paused() -> Bool { DispatchQueue.main.sync { Activity.shared.paused } }
        func hands(_ seconds: Double, _ each: () -> Void) { let limit = Date().addingTimeInterval(seconds); while Date() < limit { session.testInput(); each(); pause(0.05) } }
        pause(1)
        DispatchQueue.main.sync { session.ask("Prépare mon projet") }
        until("doing todo todo")
        DispatchQueue.main.sync { session.testTakeover() }
        var during33 = Set<String>(), told33 = Set<String>()
        hands(3.2) { if paused() { pause(0.05); during33.insert(plan()); told33.insert(DispatchQueue.main.sync { Activity.shared.words.text }) } }
        while paused() { usleep(20_000) }
        let after33 = plan()
        check("Une demande reprise à la main range son plan, puis le ramène", during33 == [""] && after33 == "doing todo todo", "\(during33.sorted()) puis \(after33)")
        check("La capsule dit alors pourquoi il s'est rangé", told33 == [L("Tu as la main. Je reprends quand tu t'arrêtes.")], "\(told33.sorted())")
        pause(4.5)
        DispatchQueue.main.sync { session.ask("Prépare mon projet") }
        until("doing todo todo")
        var moved = Set<String>(), clicked = Set<String>()
        session.testInput()
        let wait = DispatchGroup()
        DispatchQueue.global().async(group: wait) { session.testWaitForUser() }
        pause(0.2)
        hands(0.4) { if paused() { moved.insert(plan()) } }
        DispatchQueue.main.sync { session.testTakeover() }
        hands(0.4) { if paused() { clicked.insert(plan()) } }
        wait.wait()
        pause(0.05)
        let resumed = plan()
        check("Un geste qui attend la souris : le plan reste, sauf si tu cliques", moved == ["doing todo todo"] && clicked == [""] && !resumed.isEmpty,
              "bougée : \(moved.sorted()), cliquée : \(clicked.sorted()), ensuite : \(resumed)")
        if busy() { DispatchQueue.main.sync { session.testPressStop() }; pause(1) }
        DispatchQueue.main.sync { session.testPressStop() }
        pause(0.5)

        // 28. The voice cannot connect (a train's network, no microphone): the session goes on in writing.
        _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain])
        DispatchQueue.main.sync { session.testConnecting() }
        DispatchQueue.main.sync { session.testOpened(3, touched: 3) }  // the shortcut, then nothing
        session.testVoiceFails("La voix ne passe pas sur ce réseau.")
        pause(0.5)
        let typing = DispatchQueue.main.sync { session.testTyping() }
        func capsuleNow() -> (words: String, mode: Activity.Mode, sphere: Bool, field: Bool) {
            DispatchQueue.main.sync { (Activity.shared.words.text, Activity.shared.mode, Activity.shared.restsAsSphere, session.testFieldOpen()) }
        }
        let lost = capsuleNow()
        check("Sans la voix, la séance continue à l'écrit, champ ouvert",
              session.phase == .live && lost.words.contains("réseau") && lost.words.contains("écris-moi") && lost.mode == .muted && lost.field,
              "\(session.phase), \(lost)")
        if typing || DispatchQueue.main.sync(execute: { session.testTakeKeys() }) {
            check("Ouverte à l'instant, on écrit sans cliquer dans le champ", typing, "")
        } else {
            line("  – On écrit sans cliquer dans le champ : non vérifié, aucune fenêtre ne peut prendre le clavier ici (écran verrouillé)")
        }
        DispatchQueue.main.sync { session.testCloseField() }
        before = session.testActions.count
        let spokenBefore = allSaid()
        DispatchQueue.main.sync { session.ask("Cherche les factures de mai") }
        pause(3)
        let answered = capsuleNow()
        check("À l'écrit, la demande est faite et la réponse se lit",
              session.testActions.count > before && answered.words.contains("Fait") && allSaid() == spokenBefore, "\(answered.words)")
        // 29. A task handed to the Hermes agent fails: said as it is, never under « Ton agent a fini ».
        DispatchQueue.main.sync { session.ask("Confie le dossier raté à l'agent") }
        pause(3)
        let told = DispatchQueue.main.sync { Activity.shared.items.map(\.text) }
        check("Un travail raté par l'agent n'est pas annoncé fini",
              told.contains { $0.contains("n'a pas pu finir") } && !told.contains(L("Ton agent a fini")), told.suffix(4).joined(separator: " | "))

        let asked = session.testApprovals()
        DispatchQueue.main.sync { session.ask("Cherche les factures de juin") }
        pause(3)
        check("Les validations rétablies dans Hermes comptent dès la demande suivante",
              asked == "off" && session.testApprovals() == "manual", "\(asked) puis \(session.testApprovals())")
        func ticketSays(_ mode: String) -> String {
            session.testTicket(#"{"ok": true, "engine": "gemini", "token": "t", "ws_url": "w", "approvals": "\#(mode)"}"#)
            return session.testApprovals()
        }
        let off = ticketSays("off"), back = ticketSays("manual")
        check("Avec la voix Gemini, sans cerveau, les validations de Hermes suivent à chaque séance",
              off == "off" && back == "manual", "\(off) puis \(back)")
        session.testVoiceFails("Encore la même panne.")
        pause(0.2)
        check("Une panne déjà dite ne revient pas", !capsuleNow().words.contains("même panne"), capsuleNow().words)
        DispatchQueue.main.sync { session.testVoiceBack() }
        pause(0.2)
        check("La voix revenue, le micro écoute de nouveau", capsuleNow().mode == .listening, "\(capsuleNow().mode)")
        DispatchQueue.main.sync { session.testConnecting() }
        session.testVoiceFails("Quota Hermes du jour épuisé.", quota: true, provider: "nous")
        pause(0.3)
        check("Voix et cerveau sur le même quota épuisé : la séance se ferme et le dit",
              session.phase == .idle && DispatchQueue.main.sync { Activity.shared.failed }, "\(session.phase)")
        _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain])
        DispatchQueue.main.sync { session.testConnecting() }
        DispatchQueue.main.sync { session.testOpened(20, touched: 2) }  // you went on writing somewhere else
        session.testVoiceFails("Quota Hermes du jour épuisé.", quota: true, provider: "openai")
        pause(0.5)
        check("Tu écris déjà ailleurs : le champ s'ouvre sans prendre le clavier",
              DispatchQueue.main.sync { session.testFieldOpen() && !session.testTyping() }, "")
        check("Voix sans quota, cerveau ailleurs : on continue à l'écrit", session.phase == .live, "\(session.phase)")
        DispatchQueue.main.sync { session.testPressStop() }
        pause(0.5)
        // Another model picked on the Hermes page without starting the app again: the quota is no longer the brain's.
        _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain])
        DispatchQueue.main.sync { session.testConnecting(); session.testProvider("nous"); session.testKept(["provider": "claude-subscription"]) }
        session.testVoiceFails("Quota Hermes du jour épuisé.", quota: true)
        pause(0.3)
        check("Un modèle changé en route compte aussi", session.phase == .live, "\(session.phase)")
        DispatchQueue.main.sync { session.testPressStop() }
        pause(0.5)
        check("Le micro n'est pas resté coupé pour la séance suivante", session.testMicOn(), "")

        // 29. An errand from a Hermes conversation, its session gone before the end: told at once, not after three minutes.
        for (name, end) in [("échoue", { session.testFail("Partage d'écran refusé.") }), ("se ferme", { session.stop(reason: "Arrêté.") })] as [(String, () -> Void)] {
            _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain])
            let result = DispatchQueue.main.sync { () -> [String: Any] in
                let id = session.errand("Une tâche longue")["id"] as? String ?? ""
                end()
                return session.errandResult(id)
            }
            check("Une séance qui \(name) rend sa tâche à la conversation, avec la raison",
                  result["done"] as? Bool == true && result["failed"] as? Bool == true && !(result["text"] as? String ?? "").isEmpty, "\(result)")
            pause(0.5)
        }
        // 27. A reply typed then sent in one plan, its text seen in no field: it is not sent. Sent by the next plan, once
        // the brain has looked, it goes. The keys are caught: nothing reaches the Mac.
        _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain])
        DispatchQueue.main.sync { session.testConnecting(); session.testVoiceBack() }  // no longer in writing
        session.testKept(["approvals": "off"])  // no countdown to wait for
        var pressed: [Int64] = []
        let nobody = NSPasteboard.withUniqueName()
        session.testHands(nobody) { event in if event.type == .keyDown { lock.lock(); pressed.append(event.getIntegerValueField(.keyboardEventKeycode)); lock.unlock() } }
        session.dryRun = false
        func returns(_ request: String, _ delegation: String) -> (sent: Bool, typed: Bool, said: String) {
            lock.lock(); pressed = []; lock.unlock()
            session.testHear(request)
            pause(0.9)
            session.testDelegate(delegation)
            let answer = waitFor(delegation, 8) ?? "rien dit"
            lock.lock(); let keys = pressed; lock.unlock()
            pause(4.5)
            return (keys.contains(36), keys.contains { $0 != 36 }, answer)
        }
        let reply = returns("Réponds à Paul que c'est d'accord", "d27")
        check("Un texte retrouvé nulle part n'est pas envoyé dans le même plan", reply.typed && !reply.sent && reply.said.contains("actions=ok,non"), "\(reply)")
        let once = returns("Réponds à Paul en une fois", "d27b")
        check("Ni par la frappe qui valide elle-même", once.typed && !once.sent && once.said.contains("actions=non"), "\(once)")
        let after = returns("Envoie la réponse à Paul", "d27c")
        check("Le plan suivant, écran regardé, envoie", after.sent && after.said.contains("actions=ok"), "\(after)")
        let search = returns("Tape la recherche", "d27d")
        let chat = Settings.shared.data.messagingApps.contains(Inspector.frontApp()?.bundleIdentifier ?? "")
        check("Une recherche se valide toujours d'un coup", search.sent && search.said.contains("actions=ok"), "\(search)", counts: !chat)

        // 27e. The same with a field in front that shows what is typed.
        let field = FakeField()
        Inspector.testField = { field.text() }
        session.testHands(field.board) { field.key($0) }
        func plan(_ request: String, _ delegation: String, late: Double = 0, taken: Double? = nil) -> (sent: [String], shown: String, said: String) {
            field.reset(late: late, taken: taken)
            session.testHear(request)
            pause(0.9)
            session.testDelegate(delegation)
            let answer = waitFor(delegation, 12) ?? "rien dit"
            let out = (field.sent, field.text(), answer)
            pause(4.5)
            return out
        }
        let good = plan("Réponds à Paul que c'est d'accord", "d27e")
        check("Une réponse vue dans son champ part dans le même plan", good.sent == ["Bonjour Paul, c'est d'accord pour demain."], "\(good)")
        let stolen = plan("Réponds à Paul que c'est d'accord", "d27f", taken: 0)
        check("Un autre champ a pris le clavier après la frappe : rien ne part", stolen.sent.isEmpty && stolen.said.contains("actions=ok,non"), "\(stolen)")
        let both = plan("Remplis le formulaire", "d27g", late: 0.15)
        check("Deux champs lents à montrer leur texte : le mail part", both.sent == ["C'est d'accord pour demain."], "\(both)")
        let found = plan("Cherche Paul dans la liste", "d27h", late: 0.15)
        check("Une recherche déjà validée ne retient pas la réponse", found.sent == ["Paul", "C'est d'accord pour demain."], "\(found)")
        field.board.clearContents()
        field.board.setString("https://example.com/copie", forType: .string)
        let link = plan("Écris les deux lignes et ce que j'ai copié", "d27i")
        check("Après un texte de plusieurs lignes, ⌘V colle ce que tu avais copié", link.shown == "Bonjour Paul,\nvoici le lien : https://example.com/copie"
                && field.board.string(forType: .string) == "https://example.com/copie", "\(link)")
        session.testKept(["approvals": "manual"])
        let during = plan("Réponds à Paul que c'est d'accord", "d27j", taken: 0.6)
        check("Ni quand cet autre champ arrive pendant le compte à rebours", during.sent.isEmpty && during.said.contains("actions=ok,non"), "\(during)")
        Inspector.testField = nil
        session.dryRun = true  // the keys stay caught to the end
        DispatchQueue.main.sync { session.testPressStop() }
        pause(0.5)

        // 28b. Gemini Live is the voice: no brain to hand an errand to, the Hermes agent is told at once.
        session.testGemini()
        let errand = DispatchQueue.main.sync { session.errand("ouvre Notes") }
        check("Avec Gemini Live, une tâche confiée par Hermes est refusée tout de suite", errand["ok"] as? Bool == false && errand["error"] as? String == "busy", "\(errand)")
        DispatchQueue.main.sync { session.testPressStop(); session.testPressStop() }
        pause(0.5)

        // 28c. The plugin was updated without its app: said once a session is there to be read, not to a hidden capsule.
        _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain])
        session.testBrainSays(["type": "ready", "engine": "gpt-live", "version": "99.0.0"])
        DispatchQueue.main.sync { Activity.shared.begin(); session.testConnecting(); session.testVoiceBack() }
        pause(0.3)
        let notice = capsuleNow().words
        check("Une app en retard sur son plugin le dit dans la séance, et à la page Hermes", notice.contains("hermes talaria app") && notice.contains("99.0.0")
                && DispatchQueue.main.sync { Activity.shared.snapshot()["update"] as? String } == "99.0.0", notice)
        // A session opened for a Hermes conversation: the capsule's own start comes on the next turn of the main thread.
        DispatchQueue.main.sync { DispatchQueue.main.async { Activity.shared.begin() }; session.testGoesLive() }
        pause(0.3)
        let handed = capsuleNow().words
        check("Et dans une séance ouverte par une conversation Hermes", handed.contains("hermes talaria app"), handed)
        session.testBrainSays(["type": "ready", "engine": "gpt-live", "version": "0.0.1"])
        DispatchQueue.main.sync { session.testPressStop() }
        pause(0.5)

        // 34. What the brain is shown is the screen of now, or nothing.
        _ = session.testGoLive(brain: ["/usr/bin/python3", fakeBrain])
        DispatchQueue.main.sync { Activity.shared.begin(); session.testCloseField() }  // as a real session starts: no error, no field
        /// Waits for it, up to 8 s.
        func until(_ ready: () -> Bool) { for _ in 0..<160 where !ready() { pause(0.05) } }
        func outcome(of request: String) -> String {
            var text = "rien"
            until {
                text = DispatchQueue.main.sync { Activity.shared.items.last { $0.kind == "talaria" }?.text ?? "rien" }
                return text.contains("Fait : \(request) ")
            }
            return text
        }
        func answer(_ request: String) -> String { DispatchQueue.main.sync { session.ask(request) }; return outcome(of: request) }
        session.testPicture(60)
        let old = answer("Cherche la photo du mois")
        check("Une photo d'il y a une minute n'est jamais envoyée pour l'écran de maintenant", old.contains("photo=non, mot=oui, après=non"), old)
        session.testPicture(0.3)
        let recent = answer("Cherche la photo du jour")
        check("Celle prise pendant la demande part, et ne ressert pas après les gestes", recent.contains("photo=oui, mot=non, après=non"), recent)
        session.testPicture(0.3)
        let tried = answer("Clique sur introuvable")
        check("Après un essai direct du Mac, celle d'avant ne part pas", tried.contains("photo=non, mot=oui"), tried)

        // 35. A screen plugged in or removed in the middle of a plan: what aimed at the old ones is dropped, and the brain is
        // shown the new one, not what was there just before. The brightness is not that.
        ScreenStreamer.testStart = 0.3
        DispatchQueue.main.sync { session.testVoiceBack() }  // the capture starts
        pause(0.6)
        let seen = ProcessInfo.processInfo.environment["TALARIA_NO_GPU"] == nil  // the capsule cannot be drawn there
        if seen { DispatchQueue.main.sync { session.testShowCapsule() }; pause(0.1) }
        let desk = DispatchQueue.main.sync { NSScreen.screens.first?.frame ?? .zero }
        DispatchQueue.main.sync { session.testOverlay().testLeave(at: NSRect(x: 0, y: 0, width: 640, height: 400)) }
        for (what, changed, request, expected) in [("Une luminosité qui change n'arrête pas le plan", false, "Cherche la photo du long bilan", "après=écran 1 | actions=ok,ok | note=non"),
                                                   ("Un écran branché arrête le plan, refait sur le nouvel écran", true, "Cherche la photo du long devis", "après=écran 2 | actions=ok,non | note=oui")] {
            before = session.testActions.count
            DispatchQueue.main.sync { session.ask(request) }
            until { session.testActions.count > before }
            pause(1.2)  // just before the plan's last action
            DispatchQueue.main.sync {
                if changed { session.screens = { ["un autre écran"] }; session.testMoveCapsule(to: NSPoint(x: 90_000, y: 90_000)) }
                NotificationCenter.default.post(name: NSApplication.didChangeScreenParametersNotification, object: nil)
            }
            let end = outcome(of: request)
            check(what, end.contains(expected), end)
        }
        let fitted = DispatchQueue.main.sync { session.testOverlay().testFrames }
        check("Les dessins suivent la taille de l'écran", fitted.count == 2 && fitted.allSatisfy { $0.size == desk.size }, "\(fitted.map(\.size)), écran \(desk.size)")

        if seen {
            let (place, back) = DispatchQueue.main.sync { () -> (NSPoint, Bool) in
                let place = session.testCapsulePlace()
                return (place, NSScreen.screens.contains { $0.frame.contains(place) })
            }
            check("La capsule revient d'un écran débranché", back, "\(place)")
            DispatchQueue.main.sync { session.testCloseCapsule() }
        }
        let recoloured = DispatchQueue.main.sync { () -> [NSRect] in
            let view = Painted(frame: NSRect(x: 0, y: 0, width: 1200, height: 800)), color = Activity.shared.brain["color"]
            defer { Activity.shared.brain["color"] = color }
            session.testOverlay().testDraw(in: view)
            view.asked = []
            Activity.shared.brain["effort"] = "low"  // another setting: nothing to draw
            Activity.shared.brain["color"] = "#d0452b"
            return view.asked
        }
        check("Une autre couleur redessine tout ce qui est à l'écran, une fois", recoloured.map(\.size) == [NSSize(width: 1200, height: 800)], "\(recoloured)")

        // 36. Typed with no target: never into an app that came forward by itself since the look.
        for (request, fronts, expected) in [("Écris bonjour", [100, 200], []), ("Écris bonjour encore", [100, 100], ["type_text"]),
                                            ("Écris bonjour dans Notes", [100, 200], ["open_app Notes", "type_text"]),
                                            ("Écris bonjour dans Notes en deux temps", [100, 200], ["open_app Notes", "type_text"])] as [(String, [pid_t], [String])] {
            var looks = 0
            session.frontPID = { looks += 1; return fronts[min(looks, fronts.count) - 1] }
            before = session.testActions.count
            _ = answer(request)
            let typed = Array(session.testActions.dropFirst(before))
            check("« \(request) », \(fronts[0] == fronts[1] ? "même app" : "une autre app devant")", typed == expected, "\(typed)")
        }
        session.frontPID = { nil }

        // 37. Just woken, the network not back yet: the voice is called again, 8 s at most, then the session goes on in writing.
        DispatchQueue.main.sync { session.testConnecting(); session.testOpened(0, touched: 0); session.testNoRoute() }
        let calls = session.testCalls
        pause(1.4)
        check("Sans réseau au réveil, la voix est rappelée", session.phase == .connecting && session.testCalls == calls + 1 && !capsuleNow().field,
              "\(session.phase), \(session.testCalls - calls) appel(s), \(capsuleNow())")
        DispatchQueue.main.sync { session.testConnecting(); session.testOpened(9, touched: 9); session.testNoRoute() }
        pause(0.5)
        check("Après 8 s, on passe à l'écrit", session.phase == .live && capsuleNow().field, "\(session.phase), \(capsuleNow())")

        // 38. Left open and forgotten: it ends by itself, two minutes after Talaria's last word or act; never on somebody.
        func change(_ work: @escaping (Activity) -> Void) { DispatchQueue.main.sync { work(Activity.shared) } }
        var kept: [String] = []
        func keeps(_ what: String, _ seconds: Double = 1_000) { if !session.testForgotten(after: seconds) { kept.append(what) } }
        DispatchQueue.main.sync { session.testCloseField() }
        keeps("à l'écrit")
        DispatchQueue.main.sync { session.testVoiceBack() }
        pause(0.3)
        DispatchQueue.main.sync { session.testOpenField() }
        keeps("champ ouvert")
        DispatchQueue.main.sync { session.testCloseField() }
        change { $0.countdown = ("J'envoie", 2, 3) }
        keeps("compte à rebours")
        change { $0.countdown = nil; $0.offer("Lequel ?", [Choice(id: 1, title: "Un", detail: "", icon: nil), Choice(id: 2, title: "Deux", detail: "", icon: nil)]) }
        keeps("choix", 200)
        let unpicked = session.testForgotten(after: 301)
        change { $0.dropChoices() }
        DispatchQueue.main.sync { session.ask("Pose-moi une question") }
        until { DispatchQueue.main.sync { Activity.shared.items.last?.text == "Je l'envoie maintenant ?" } }
        pause(0.5)
        keeps("question", 200)
        let unanswered = session.testForgotten(after: 301)
        change { $0.heard("Non merci") }
        keeps("on parle encore", 200)
        let endless = session.testForgotten(after: 301)
        change { $0.says("D'accord. Autre chose ?") }
        let polite = session.testForgotten(after: 301)
        DispatchQueue.main.sync { session.ask("Cherche le long bilan") }
        pause(0.8)
        keeps("demande en cours")
        _ = outcome(of: "Cherche le long bilan")
        _ = answer("Confie le rapport à l'agent")
        keeps("agent au travail")
        until { lock.lock(); defer { lock.unlock() }; return spoken.last?.text == "Ton rapport est prêt." }
        let quiet = (session.testForgotten(after: 119), session.testForgotten(after: 121))
        pause(5)  // long after the last answer, a noise the voice took for a request
        session.testDelegate("bruit")
        let noise = waitFor("bruit", 4)
        let noisy = session.testForgotten(after: 121)
        check("Une séance où il se passe quelque chose n'est pas oubliée", kept.count == 8, kept.joined(separator: ", "))
        check("« Autre chose ? », demandé par la voix, ne la garde pas ouverte", polite, "")
        check("Une question ou des choix sans réponse la gardent cinq minutes, pas plus", unanswered && unpicked, "301 s : question \(unanswered), choix \(unpicked)")
        check("« Tu peux répéter ? » après un bruit ne la garde pas ouverte", noise == L("Je n'ai pas bien entendu, tu peux répéter ?") && noisy, "\(noise ?? "rien dit"), 121 s : \(noisy)")
        check("Oubliée après deux minutes, cinq si la télé parle", !quiet.0 && quiet.1 && endless, "119 s : \(quiet.0), 121 s : \(quiet.1), 301 s de télé : \(endless)")
        change { $0.actedAt = Date(timeIntervalSinceNow: -121) }
        pause(6)
        check("Oubliée, elle se ferme seule, sans erreur",
              session.phase == .idle && DispatchQueue.main.sync { !Activity.shared.failed && Activity.shared.status == L("Terminé.") }, "\(session.phase), \(DispatchQueue.main.sync { Activity.shared.status })")
        if session.phase != .idle { DispatchQueue.main.sync { session.stop(reason: "Arrêté.") } }
        pause(0.5)

        if seen {
            // 39. A task from Hermes with no session open: the brain gets the screen, though the capture has only just started.
            let id = DispatchQueue.main.sync { session.errand("Cherche la photo de mai")["id"] as? String ?? "" }
            var text = ""
            until { if text.isEmpty { text = session.errandResult(id)["text"] as? String ?? "" }; return !text.isEmpty }
            check("Une tâche de Hermes, séance fermée, part avec l'écran", text.contains("photo=oui, mot=non"), text)
            DispatchQueue.main.sync { session.stop(reason: "Arrêté.") }
            pause(0.5)

            // 26. An error that ends the session stays on screen until closed (it went away after 6 s before 0.16.0).
            DispatchQueue.main.sync { session.testShowCapsule() }
            pause(0.5)
            DispatchQueue.main.sync { session.testFail("Connexion perdue.") }
            pause(7)
            check("Une erreur qui ferme la séance reste à l'écran", DispatchQueue.main.sync { session.testCapsuleVisible() }, "")
            DispatchQueue.main.sync { session.testCloseCapsule() }
        }

        session.testEnd()
        report["session"] = timings
        yesTrial(fakeBrain: fakeBrain)
    }

    /// A payment or a deletion waits for the user's yes; « stop » reaches the agent in the background.
    private static func yesTrial(fakeBrain: String) {
        line("")
        line("Un oui avant de payer ou de supprimer (session simulée)")
        var session: SessionController!
        DispatchQueue.main.sync { session = SessionController() }
        session.locked = { false }  // this test also runs on a Mac left locked
        session.dryRun = true
        Trace.enabled = false
        let lock = NSLock()
        // An object, not two captured variables: the optimizer (Swift 6) frees those when a check fails half way.
        final class Log { var spoken: [String] = [], sent: [String] = [] }
        let log = Log()
        session.testSpoken = { text, _ in lock.lock(); log.spoken.append(text); lock.unlock() }
        func said() -> [String] { lock.lock(); defer { lock.unlock() }; return log.spoken }
        func pause(_ seconds: Double) { usleep(useconds_t(seconds * 1_000_000)) }
        func until(_ seconds: Double, _ done: () -> Bool) -> Bool {
            let limit = Date().addingTimeInterval(seconds)
            while Date() < limit { if done() { return true }; usleep(20_000) }
            return done()
        }
        func main(_ work: @escaping () -> Void) { DispatchQueue.main.sync(execute: work) }
        func live() -> Bool {
            guard session.testGoLive(brain: ["/usr/bin/python3", fakeBrain]) else { return false }
            session.testTicket(#"{"ok": true, "engine": "gemini", "token": "t", "ws_url": "w", "approvals": "manual"}"#)
            return true
        }
        guard live() else { check("Cerveau factice prêt", false, "ne démarre pas (\(fakeBrain))"); return }
        let refused = L("Je n'ai pas eu ton accord, alors je ne l'ai pas fait. Tu veux toujours que je le fasse ?")
        let changed = L("Quelque chose a changé entre-temps, alors je n'ai rien fait. Je recommence ?")
        let look = L("Regarde l'écran : je le fais ?")
        let pay = "Cherche la commande à payer", bin = "Cherche le rapport à supprimer"
        var turn = 0, count = 0, from = 0
        func acted() -> [String] { Array(session.testActions.dropFirst(count)) }
        func heard() -> [String] { Array(said().dropFirst(from)) }
        /// Asks for it, and waits for the question: its number, or 0.
        @discardableResult func ask(_ words: String) -> Int {
            pause(0.5)
            turn += 1; count = session.testActions.count; from = said().count
            session.testHear(words)
            pause(0.9)
            session.testDelegate("y\(turn)")
            return until(3) { session.testAsking != nil } ? session.testAsking?.number ?? 0 : 0
        }
        /// The voice reads the question; from a second later, words answer it.
        func read() { session.testVoice(session.testAsking?.text ?? "rien"); pause(1.2) }
        func over() { main { session.testEscape() }; _ = until(1) { session.testAsking == nil }; pause(4.6) }

        // 1. It waits, whatever the mouse does, and one yes does it once.
        var number = ask(pay)
        let text = session.testAsking?.text ?? "aucune question"
        session.testTakeover(changed: false)
        pause(4)
        let waiting = session.testAsking?.number == number && acted().isEmpty
        let page = DispatchQueue.main.sync { Activity.shared.snapshot()["countdown"] as? [String: Any] ?? [:] }
        check("Un paiement attend un oui, pas trois secondes, et bouger la souris ne l'annule pas",
              number != 0 && waiting && text == L("Je clique sur « %@ » ?", "Payer 45 €"), "« \(text) », \(acted())")
        check("La voix lit la question, la page Hermes la montre", heard().first == text && page["ask"] as? Int == number && page["text"] as? String == text, "\(heard()), \(page)")
        read()
        session.testHear("Oui, vas-y")
        session.testDelegate("y1b")
        let went = until(2) { !acted().isEmpty }
        pause(3)
        check("« Oui, vas-y » le fait, une fois", went && acted() == ["click «Payer 45 €»"] && heard().filter { $0.hasPrefix("Fait") }.count == 1, "\(acted()), \(heard())")
        pause(4.6)

        ask(pay); read()
        session.testHear("Oui")
        pause(1)
        session.testHear("Vas-y, paie-le")
        session.testDelegate("y-again")
        pause(3.5)
        check("« Oui… vas-y » n'est pas une nouvelle demande", acted() == ["click «Payer 45 €»"] && !heard().contains { $0.lowercased().contains("vas-y") }, "\(acted()), \(heard())")
        pause(4.6)

        // 2. Words from before the question answer nothing.
        ask(pay)
        session.testVoice(session.testAsking?.text ?? "")
        session.testHear("Oui")
        pause(1.5)
        let early = session.testAsking != nil && acted().isEmpty
        session.testHear("Oui")
        check("Un oui dit avant la question ne compte pas, le suivant oui", early && until(2) { !acted().isEmpty }, "\(acted())")
        pause(4.6)
        ask(pay)
        session.testHear("Oui")
        let again = until(4) { heard().last == look } && acted().isEmpty
        session.testVoice(look)
        pause(1.2)
        session.testHear("Oui")
        check("Un oui dit trop tôt, puis rien : la question est relue", again && until(2) { !acted().isEmpty }, "\(acted()), \(heard())")
        pause(4.6)
        ask(pay)
        session.testVoice(session.testAsking?.text ?? "")
        for wait in [0.7, 0.6, 0.8] { pause(wait); session.testHear("Oui ") }
        check("Redire oui ne le fait pas ignorer plus longtemps", until(1.5) { !acted().isEmpty }, "\(acted()), \(heard())")
        pause(4.6)
        ask(pay)
        pause(1.8)
        session.testHear("Oui")
        check("La question lue à l'écran, sans attendre la voix : le oui compte", until(1.5) { !acted().isEmpty }, "\(acted()), \(heard())")
        pause(4.6)

        // 3. Silence is a no, said once.
        session.testAskSeconds = 2
        ask(pay)
        pause(4)
        check("Sans réponse, rien n'est fait, et c'est dit une fois", acted().isEmpty && heard().filter { $0 == refused }.count == 1, "\(acted()), \(heard())")
        session.testAskSeconds = 60
        pause(3)

        // 4. A refusal, at once; other words are a request; more than a yes leaves the question.
        ask(pay); read()
        session.testHear("Non")
        check("« Non » l'arrête aussitôt", until(0.5) { session.testAsking == nil } && acted().isEmpty, "\(acted())")
        pause(4.6)
        ask(pay); read()
        session.testHear("Ouvre plutôt Notes")
        let other = until(3) { !acted().isEmpty }
        pause(1)
        check("Une autre demande remplace la question", other && !acted().contains { $0.contains("Payer") } && session.testAsking == nil, "\(acted())")
        pause(4.6)
        ask(pay); read()
        session.testHear("Supprime-le")
        let closed = until(2) { session.testAsking == nil }
        pause(1.5)
        check("« Supprime-le » ne paie pas", closed && !acted().contains { $0.contains("Payer") }, "\(acted()), \(heard())")
        pause(4.6)
        ask(pay); read()
        session.testHear("Oui et envoie-le à Paul")
        pause(1.5)
        check("« Oui et envoie-le à Paul » n'est ni un oui ni un non", session.testAsking != nil && acted().isEmpty, "\(acted())")
        // 5. The voice says a yes itself: whose was it?
        session.testVoice(" Oui, je le fais.")
        pause(1.6)
        session.testHear("Oui")
        pause(1)
        check("La voix a dit oui elle-même : la question est relue", session.testAsking != nil && acted().isEmpty && heard().last == look, "\(acted()), \(heard())")
        session.testVoice(look)
        pause(0.9)
        session.testVoice(" ")   // still speaking: « Fais-le » is made of its own words
        pause(0.3)
        session.testHear("Fais-le")
        check("Le oui d'après compte, même avec les mots de la voix", until(2) { !acted().isEmpty }, "\(acted())")
        pause(4.6)

        // 6. The buttons and the field.
        number = ask(pay)
        main { session.testYes(number) }
        main { session.testYes(number + 1) }
        pause(0.6)
        let still = session.testAsking != nil && acted().isEmpty
        main { session.testYes(number) }
        check("Le bouton Oui compte pour sa question, pas dans sa première demi-seconde", still && until(2) { !acted().isEmpty }, "\(acted())")
        pause(4.6)
        number = ask(pay)
        main { session.testType("oui") }
        pause(0.5)
        let before = session.testAsking != nil && acted().isEmpty
        main { session.testType("Oui", asked: number) }
        check("Un oui tapé compte s'il a été commencé après la question", before && until(2) { !acted().isEmpty }, "\(acted())")
        pause(4.6)
        ask(pay)
        main { session.ask("oui") }
        pause(1.5)
        let stays = session.testAsking != nil && acted().isEmpty
        main { session.ask("non") }
        let turned = until(1) { session.testAsking == nil }
        pause(1.5)
        check("Un oui venu d'un lien ou de la page de Hermes laisse la question, un non l'arrête", stays && turned && acted().isEmpty && !heard().contains { $0.hasPrefix("Fait") }, "\(acted()), \(heard())")
        pause(3)
        ask(pay)
        main { session.testNo() }
        check("Le bouton Non l'arrête", until(0.5) { session.testAsking == nil } && acted().isEmpty, "\(acted())")
        pause(4.6)

        // 7. After the yes: refused in time, another screen, a click elsewhere, one step for one yes.
        let button = ScreenControl(id: 1, role: "AXButton", label: "Payer 45 €", frame: CGRect(x: 0, y: 0, width: 80, height: 30))
        let clean = { session.testFront = Front(app: 1, title: "Documents") }
        clean(); number = ask(bin)
        let named = session.testAsking?.text
        pause(0.6); session.testFront.title = "Photos"
        main { session.testYes(number) }
        pause(0.4)
        session.testHear("Non, attends")
        pause(2)
        check("Un refus juste après le oui l'arrête encore", number != 0 && acted().isEmpty && !heard().contains(changed), "\(acted()), \(heard())")
        check("Une suppression nomme la chose", named == L("Je supprime « %@ » ?", "Rapport.pdf"), named ?? "aucune question")
        pause(3)
        clean(); number = ask(bin); pause(0.6); session.testFront.title = "Photos"
        main { session.testYes(number) }
        check("L'écran a changé : rien n'est fait, et c'est dit", until(4) { heard().contains(changed) } && acted().isEmpty, "\(acted()), \(heard())")
        pause(4.6)
        clean(); number = ask(bin); pause(0.6); session.testTakeover(changed: true); pause(0.3)
        let kept = session.testAsking != nil
        main { session.testYes(number) }
        check("Un clic ailleurs laisse la question ; « Supprimer » tout court ne se fait plus", kept && until(4) { heard().contains(changed) } && acted().isEmpty, "\(acted()), \(heard())")
        pause(4.6)
        clean(); number = ask(bin); pause(0.6); session.testTakeover(changed: true, scrolled: true); pause(0.3)
        main { session.testYes(number) }
        check("Faire défiler pour vérifier n'empêche pas le oui", until(3) { !acted().isEmpty }, "\(acted()), \(heard())")
        pause(4.6)
        session.testFront = Front(app: 1, title: "Boutique", controls: [button])
        number = ask(pay); pause(0.6); session.testTakeover(changed: true); pause(0.3)
        main { session.testYes(number) }
        check("« Payer 45 € » dit lui-même ce qu'il fait : il se fait", until(3) { !acted().isEmpty }, "\(acted()), \(heard())")
        pause(4.6)
        clean(); number = ask("Cherche deux rapports à supprimer"); pause(0.6)
        main { session.testYes(number) }
        let second = until(3) { (session.testAsking?.number ?? number) != number }
        check("Un oui vaut pour une seule suppression", second && acted() == ["click «Supprimer»"], "\(acted())")
        over()
        ask(bin); read()
        session.testHear("Supprime-le")
        session.testDelegate("y-late")
        let once = until(2.5) { !acted().isEmpty }
        pause(3)
        check("« Supprime-le » est la réponse, pas une nouvelle demande", once && acted() == ["click «Supprimer»"] && session.testAsking == nil, "\(acted()), \(heard())")
        pause(4.6)

        // A yes to what Talaria asks next is no second half of the first: heard by the app, then handed over by the voice alone.
        let further = "C'est supprimé. Je vide aussi la corbeille ?"
        for alone in [false, true] {
            ask(bin + ", puis la corbeille"); read()
            session.testHear("Oui")
            session.testDelegate("y-first\(alone)")
            let asked = until(4) { heard().contains(further) }
            pause(0.5)
            session.testHear("Oui")
            if !alone { pause(0.9) }   // else it is handed over before the app has made anything of it
            session.testDelegate("y-next\(alone)")
            check("Un oui à la question suivante est une demande" + (alone ? ", remise par la voix" : ""), asked && until(4) { heard().contains { $0.hasPrefix("Fait : Oui") } }, "\(heard())")
            pause(4.6)
        }

        // 8. The three seconds of a send: a yes lets them go on, and is no order to press Return.
        count = session.testActions.count
        session.testHear("Cherche le mot pour Paul")
        pause(0.9)
        session.testDelegate("y-send")
        _ = until(3) { session.testCounting() }
        let counted = Date()
        session.testHear("Confirme")
        let left = until(6) { !acted().isEmpty }
        let after = Date().timeIntervalSince(counted)
        pause(1.5)
        check("« Confirme » laisse partir l'envoi, sans appuyer sur Entrée", left && after < 3.8 && acted() == ["click «Envoyer»"], String(format: "%.1f s, ", after) + "\(acted())")
        pause(3)

        // 9. The agent in the background.
        func agent() -> Bool { DispatchQueue.main.sync { Activity.shared.agent } }
        func handOver() -> Bool { pause(0.5); from = said().count; turn += 1; session.testHear("Cherche la veille avec l'agent"); pause(0.9); session.testDelegate("y\(turn)"); _ = until(3) { agent() }; pause(3); return agent() }
        let stopped = "Ton agent est arrêté."
        let works = handOver()
        main { session.testNo() }
        main { session.testEscape() }
        pause(1)
        check("« Annuler », ou Échap pour une autre app, laisse l'agent travailler", works && agent() && !heard().contains(stopped), "\(heard())")
        main { session.testPressStop() }
        check("Le bouton stop arrête l'agent, pas la séance", until(2) { heard().contains(stopped) } && session.phase == .live && !agent(), "\(heard()), \(session.phase)")
        pause(4)
        _ = handOver()
        count = session.testActions.count
        session.testHear("Cherche le long rapport")
        pause(1.2)
        session.testHear("Arrête l'agent")
        let ended = until(2.5) { heard().contains(stopped) }
        _ = until(4) { acted().count > 1 }
        check("« Arrête l'agent » n'arrête que lui", ended && acted() == ["click «A»", "click «B»"], "\(acted()), \(heard())")
        pause(4.6)
        _ = handOver()
        session.testHear("Stop")
        check("« Stop » l'arrête aussi", until(2) { heard().contains(stopped) }, "\(heard())")
        pause(3)
        // The task may have been starting one, not known here yet.
        for (how, stop) in [("le bouton", { main { session.testPressStop() } }), ("la voix", { session.testHear("Stop") }), ("le clavier", { main { session.testType("Stop") } })] as [(String, () -> Void)] {
            pause(1.5); from = said().count
            session.testHear("Cherche le long dossier pour l'agent")
            pause(1.2)
            stop()
            check("Un stop pendant une tâche arrête l'agent qu'elle lançait (\(how))", until(2) { heard().contains(stopped) }, "\(heard())")
            pause(3)
        }
        main { session.testPressStop() }
        pause(0.5)
        check("Plus rien ne tourne : le stop ferme la séance", session.phase == .idle, "\(session.phase)")

        // 10. An errand of a Hermes conversation: it says that it waits, and that it did not get its yes.
        func errand(_ end: @escaping () -> Void) -> (asking: Bool, done: [String: Any]) {
            var id = ""
            main { id = session.errand("Cherche le rapport à supprimer")["id"] as? String ?? "" }
            _ = until(4) { session.testAsking != nil }
            let asking = DispatchQueue.main.sync { session.errandResult(id) }["asking"] as? Bool == true
            end()
            var out: [String: Any] = [:]
            _ = until(5) { out = DispatchQueue.main.sync { session.errandResult(id) }; return out["done"] as? Bool == true }
            return (asking, out)
        }
        clean(); _ = live(); session.testAskSeconds = 2; count = session.testActions.count
        let silent = errand {}
        check("Une tâche confiée par Hermes dit qu'elle attend, puis qu'elle n'a pas eu son oui",
              silent.asking && silent.done["ended"] as? Bool == true && silent.done["text"] as? String == refused && acted().isEmpty, "\(silent)")
        session.testAskSeconds = 60
        let dropped = errand { main { session.testEscape() } }
        check("Arrêtée par Échap, elle est rendue aussitôt", dropped.asking && dropped.done["done"] as? Bool == true && dropped.done["ended"] as? Bool == true, "\(dropped)")

        // 11. The Gemini voice: it withdraws its call when the user speaks, and only their words count.
        session.testGemini { message in
            guard let data = try? JSONSerialization.data(withJSONObject: message, options: [.sortedKeys, .withoutEscapingSlashes]) else { return }
            lock.lock(); log.sent.append(String(decoding: data, as: UTF8.self)); lock.unlock()
        }
        func told(_ part: String) -> Bool { lock.lock(); defer { lock.unlock() }; return log.sent.contains { $0.contains(part) } }
        let call: [String: Any] = ["id": "g1", "name": "click", "args": ["label": "Payer 45 €", "intent": "payer"]]
        count = session.testActions.count
        session.testToolCalls([call])
        let up = until(3) { session.testAsking != nil }
        let exact = until(1) { told("Say exactly this, nothing else: \(session.testAsking?.text ?? "?")") }
        read()
        pause(1.5)
        session.testWithdraw(["g1"])
        session.testGeminiHears("Oui")
        session.testToolCalls([["id": "g2", "name": "click", "args": ["label": "Payer 45 €"]]])
        let paid = until(3) { !acted().isEmpty }
        let outcome = until(4) { told("done, after the user's yes") }
        pause(1)
        check("Avec Gemini, la question est lue mot pour mot, et le oui la fait une fois, même si l'appel est retiré",
              up && exact && paid && outcome && acted() == ["click «Payer 45 €»"] && told("Do not ask for it again") && !told("\"id\":\"g1\""), "\(up) \(exact) \(outcome) \(acted())")
        lock.lock(); log.sent = []; lock.unlock()
        count = session.testActions.count
        session.testToolCalls([["id": "g3", "name": "click", "args": ["label": "Payer 45 €"]]])
        _ = until(3) { session.testAsking != nil }
        main { session.testType("Ouvre plutôt Notes") }
        check("Avec Gemini, une autre demande tapée remplace la question", until(1) { session.testAsking == nil } && told("Ouvre plutôt Notes") && acted().isEmpty, "\(acted())")
        pause(1)
        session.testAskSeconds = 1
        session.testToolCalls([["id": "g4", "name": "click", "args": ["label": "Payer 45 €"]]])
        check("Avec Gemini, sans réponse, la phrase est donnée telle quelle", until(5) { told("Say exactly this to the user, then stop: \(refused)") } && acted().isEmpty, "\(acted())")
        session.testAskSeconds = 60
        session.testGemini(sent: nil)
        session.testEnd()
    }

    /// `--selftest --find Calculatrice Réglages …`: what open_app would open for each name.
    /// `--selftest --spoken <folder>`: recorded requests (1.pcm, 2.pcm… 16 kHz mono) through the whole app: the real
    /// live model (billed) and real actions. The result is read in Calculator and in the trace.
    private static func spokenTrial(folder: String) {
        line("Phrases parlées, vrai modèle, vrais gestes")
        var session: SessionController!
        DispatchQueue.main.sync { session = SessionController(); session.testFeed = true; session.start() }
        let limit = Date().addingTimeInterval(40)
        while session.phase != .live && Date() < limit { usleep(50_000) }
        guard session.phase == .live else { check("Session", false, "pas ouverte"); return }
        check("Session", true, "ouverte")
        let silence = Data(count: 3_200)
        func feed(_ chunk: Data) { session.testFeedAudio(chunk); usleep(98_000) }
        for _ in 0..<25 { feed(silence) }
        for index in 1...20 {
            guard let pcm = try? Data(contentsOf: URL(fileURLWithPath: "\(folder)/\(index).pcm")) else { break }
            Trace.log("ESSAI phrase \(index)")
            var offset = 0
            while offset < pcm.count {
                var chunk = pcm.subdata(in: offset..<min(pcm.count, offset + 3_200))
                if chunk.count < 3_200 { chunk.append(Data(count: 3_200 - chunk.count)) }
                feed(chunk); offset += 3_200
            }
            Trace.log("ESSAI fin de phrase \(index)")
            var idle = 0
            for _ in 0..<250 where idle < 45 { feed(silence); idle = session.testBusy ? 0 : idle + 1 }
            let shown = ElementMap().capture().filter { $0.role == "AXStaticText" && !$0.value.isEmpty }.map(\.value).joined(separator: " | ")
            line("  phrase \(index) → devant : \(Inspector.frontApp()?.localizedName ?? "?"), affiché : \(shown.prefix(120))")
        }
        DispatchQueue.main.sync { session.stop(reason: "Essai terminé") }
        usleep(500_000)
    }

    /// `--selftest --calc`: real clicks and keys in Calculator (12 × 7), no model, nothing to pay.
    private static func calculatorTrial() {
        line("Vrais gestes dans la Calculette (sans modèle)")
        guard AXIsProcessTrusted() else { check("Accessibilité", false, "pas accordée"); return }
        var session: SessionController!
        DispatchQueue.main.sync { session = SessionController() }
        let began = Date()
        func act(_ name: String, _ args: [String: Any]) -> Bool {
            let result = session.testPerform(name, args)
            let ok = (result["ok"] as? Bool) == true
            check("\(name) \(Trace.describe(args))", ok, Trace.describe(result))
            return ok
        }
        func shows(_ expected: String) -> Bool {
            let limit = Date().addingTimeInterval(1.5)
            let map = ElementMap()
            while Date() < limit {
                let labels = map.capture().map { $0.value.filter { $0.isNumber } }
                if labels.contains(expected) { return true }
                usleep(100_000)
            }
            return false
        }
        guard act("open_app", ["name": "Calculatrice"]) else { return }
        // Planned before the user took over, or said stop: not pressed.
        for stopped in [false, true] {
            let late = session.testPerformLate("click", ["label": "1"], stopped: stopped)
            check(stopped ? "Un clic prévu avant un « stop » n'a pas lieu" : "Un clic prévu avant une reprise n'a pas lieu",
                  (late["ok"] as? Bool) == false && (late["cancelled"] as? Bool) == true, Trace.describe(late))
        }
        let front = Inspector.frontApp()?.bundleIdentifier ?? "?"
        check("Calculette devant", front == "com.apple.calculator", front)
        guard front == "com.apple.calculator" else { return }
        func display() -> String {
            ElementMap().capture().filter { $0.role == "AXStaticText" && !$0.value.isEmpty }.map(\.value).joined(separator: " | ")
        }
        // Several rounds at full speed: a click lost now and then shows up here.
        for round in 1...8 {
            // Each round starts from another app; the first one with Calculator not even running.
            if round == 1 {
                NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.calculator").forEach { $0.terminate() }
                usleep(1_500_000)
            }
            _ = session.testPerform("open_app", ["name": "Finder"])
            let opening = Date()
            let opened = session.testPerform("open_app", ["name": "Calculatrice"])
            if (opened["ok"] as? Bool) != true { check("ouverture, tour \(round)", false, Trace.describe(opened)); return }
            line(String(format: "      ouverte en %.2f s", Date().timeIntervalSince(opening)))
            for _ in 0..<2 { _ = session.testPerform("press_keys", ["keys": "escape"]) }
            for key in ["1", "2", "×", "7", "="] {
                let result = session.testPerform("click", ["label": key])
                if (result["ok"] as? Bool) != true { check("clic \(key)", false, Trace.describe(result)); return }
            }
            let ok = shows("84")
            check("12 × 7 à la souris, tour \(round)", ok, display())
        }
        line(String(format: "  durée : %.1f s", Date().timeIntervalSince(began)))
        _ = act("press_keys", ["keys": "escape"])
        _ = act("type_text", ["text": "9×5*10*32="])
        check("9 × 5 × 10 × 32 écrit d'un coup", shows("14400"), display())
        _ = act("press_keys", ["keys": "escape"])
        _ = act("type_text", ["text": "12+7,5="])
        check("12 + 7,5 écrit d'un coup", display().contains("19,5") || display().contains("dix neuf virgule cinq"), display())
        _ = act("press_keys", ["keys": "escape"])
        for key in ["9", "*", "7", "return"] where !act("press_keys", ["keys": key]) { return }
        check("9 × 7 au clavier AZERTY", shows("63"), "attendu 63")
    }

    private static func findApps(_ names: [String]) {
        line("Applis trouvées par leur nom")
        for name in names where !name.hasPrefix("--") {
            let (found, suggestions) = AppFinder.find(name)
            check("« \(name) »", found != nil, found.map { "→ \($0.name)" } ?? "introuvable, proposé : \(suggestions.joined(separator: ", "))")
        }
    }

    private static func scenario(_ request: String, speak: Bool, mock: Bool = false) {
        let t0 = Date()
        func stamp() -> String { String(format: "%5.1f s", Date().timeIntervalSince(t0)) }
        line("Scénario \(mock ? "sur la fenêtre factice" : "réel") : « \(request) »\(speak ? " (dit à voix haute)" : " (écrit)")")
        let overlay = Overlay()
        let screen = ScreenStreamer()
        var latest: Data?
        let frameLock = NSLock()
        let mockScreen = mock ? MockScreen(screen: MockScreen.ultrawide,
                                           frame: ScreenStreamer.frameSize(display: MockScreen.ultrawide, maxWidth: 1280)) : nil
        if let mockScreen {
            latest = mockScreen.jpeg
        } else {
            overlay.show()
            screen.onFrame = { jpeg in frameLock.lock(); latest = jpeg; frameLock.unlock() }
            let started = DispatchSemaphore(value: 0)
            var screenError: Error?
            Task {
                do { try await screen.start(interval: 3600, maxWidth: Settings.shared.data.maxFrameWidth) } catch { screenError = error }
                started.signal()
            }
            _ = started.wait(timeout: .now() + 10)
            if let screenError {
                check("Écran", false, screenError.localizedDescription)
                return
            }
        }
        /// Model coordinates to screen points: the real screen, or the made-up ultra-wide one.
        func toScreen(_ x: Double, _ y: Double) -> CGPoint {
            guard mockScreen != nil else { return screen.point(x: x, y: y) }
            return CGPoint(x: x / 1000 * MockScreen.ultrawide.width, y: y / 1000 * MockScreen.ultrawide.height)
        }
        func toFrame(_ point: CGPoint) -> (Double, Double) {
            guard mockScreen != nil else { return screen.normalized(point) }
            return (Double(point.x) / Double(MockScreen.ultrawide.width) * 1000, Double(point.y) / Double(MockScreen.ultrawide.height) * 1000)
        }
        // The controls the brain gets with each frame: the made-up window's buttons, or the real window's.
        let elementMap = ElementMap()
        var mockControls: [ScreenControl] = []
        if let mockScreen {
            let sx = MockScreen.ultrawide.width / mockScreen.size.width, sy = MockScreen.ultrawide.height / mockScreen.size.height
            let sorted = mockScreen.rects.sorted { abs($0.value.minY - $1.value.minY) > 3 ? $0.value.minY < $1.value.minY : $0.value.minX < $1.value.minX }
            mockControls = sorted.enumerated().map { index, item in
                let r = item.value
                let role = item.key == "Rechercher" ? "AXSearchField" : (r.minY < 15 ? "AXMenuBarItem" : (r.width > 500 ? "AXRow" : "AXButton"))
                return ScreenControl(id: index + 1, role: role, label: item.key,
                                     frame: CGRect(x: r.minX * sx, y: r.minY * sy, width: r.width * sx, height: r.height * sy))
            }
        }
        func controlsText() -> String {
            if mockScreen != nil { return ElementMap.describe(mockControls, frame: toFrame) }
            elementMap.capture()
            return elementMap.describe(frame: toFrame)
        }
        func controlNamed(_ id: Int?, _ label: String) -> ScreenControl? {
            let pool = mockScreen != nil ? mockControls : elementMap.controls
            if let id { return pool.first { $0.id == id } }
            return label.isEmpty ? nil : ElementMap.best(label, in: pool)
        }
        let brain = BrainProcess()
        let voice = GPTLive()
        voice.withMicrophone = speak   // macOS keeps the mic off while the session is locked: typed tests skip it
        voice.echoCancellation = !speak
        let events = EventBox()
        var heard = ""
        var said = ""
        let textLock = NSLock()
        brain.onMessage = { events.post(.message($0)) }
        voice.onOffer = { events.post(.message(["type": "offer", "sdp": $0])) }
        voice.onReady = { events.post(.ready) }
        voice.onClosed = { events.post(.closed($0 ?? "fermée")) }
        voice.onError = { events.post(.message(["type": "voice-error", "message": $0])) }
        voice.onUserText = { textLock.lock(); heard += $0; textLock.unlock(); events.post(.message(["type": "heard"])) }
        voice.onVoiceText = { textLock.lock(); said += $0; textLock.unlock() }
        voice.onDelegation = { events.post(.message(["type": "delegation", "id": $0])) }
        if let error = brain.start() { check("Cerveau", false, error.localizedDescription); return }
        var window: NSWindow?
        var releaseID: String?
        defer {
            voice.close()
            usleep(1_500_000)
            if let id = releaseID, let hermes = HermesBridge.hermesPath() {
                let result = HermesBridge.lastJSON(HermesBridge.run(hermes, ["talaria", "rtc-close", id], timeout: 25))
                line("  Session vocale libérée : \(result?["outcome"] as? String ?? "sans réponse")")
            }
            brain.stop()
            DispatchQueue.main.sync { window?.orderOut(nil) }
            screen.stop()
        }
        guard events.wait(for: { if case .message(let m) = $0 { return (m["type"] as? String) == "ready" }; return false },
                          timeout: 40) != nil else { check("Cerveau", false, "pas prêt"); return }
        brain.send(["type": "warm"])
        let shortcut = Date()
        DispatchQueue.main.sync {
            let host = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 4, height: 4), styleMask: [.borderless],
                                backing: .buffered, defer: false)
            host.alphaValue = 0.01
            host.level = .floating
            voice.load()
            if let view = voice.view { host.contentView?.addSubview(view) }
            host.orderFrontRegardless()
            window = host
        }
        guard case .message(let offer)? = events.wait(for: {
            if case .message(let m) = $0 { return ["offer", "voice-error"].contains(m["type"] as? String ?? "") }
            return false
        }, timeout: 15), let sdp = offer["sdp"] as? String else {
            check("Micro et offre WebRTC", false, "pas d'offre (micro refusé ?)")
            return
        }
        brain.send(["type": "rtc", "sdp": sdp])
        guard case .message(let answer)? = events.wait(for: {
            if case .message(let m) = $0 { return (m["type"] as? String) == "rtc" }
            return false
        }, timeout: 45), (answer["ok"] as? Bool) == true, let answerSDP = answer["sdp"] as? String else {
            check("Session vocale", false, "refusée")
            return
        }
        releaseID = answer["release_id"] as? String
        voice.answer(answerSDP)
        guard case .ready? = events.wait(for: { if case .ready = $0 { return true }; if case .closed = $0 { return true }; return false },
                                         timeout: 20) else { check("Session vocale", false, "pas démarrée"); return }
        check("Voix prête", true, String(format: "%.1f s après le raccourci", Date().timeIntervalSince(shortcut)))

        // The request: spoken through the speakers for the mic, or typed.
        var taskID = "typed-1"
        var text = request
        var requestEnd = Date()
        if speak {
            let say = Process()
            say.executableURL = URL(fileURLWithPath: "/usr/bin/say")
            say.arguments = ["-v", "Audrey", request]
            try? say.run()
            say.waitUntilExit()
            requestEnd = Date()
            line("  \(stamp()) consigne dite à voix haute")
            if case .message(let m)? = events.wait(for: {
                if case .message(let m) = $0 { return (m["type"] as? String) == "delegation" }
                return false
            }, timeout: 12), let id = m["id"] as? String {
                taskID = id
                textLock.lock(); let words = heard.trimmingCharacters(in: .whitespacesAndNewlines); textLock.unlock()
                check("Demande comprise par la voix", true, String(format: "délégation %.1f s après la fin de la phrase ; entendu : « %@ »",
                                                                    Date().timeIntervalSince(requestEnd), words))
                usleep(UInt32(Settings.shared.data.delegationSettle * 1_000_000))
                textLock.lock(); text = heard.trimmingCharacters(in: .whitespacesAndNewlines); textLock.unlock()
            } else {
                textLock.lock(); let words = heard; textLock.unlock()
                check("Demande comprise par la voix", false, words.isEmpty ? "le micro n'a rien entendu : je passe à l'écrit"
                                                                           : "entendu « \(words) » sans délégation : je passe à l'écrit")
            }
        }

        // The work loop, on the real screen.
        var step = 0
        var simulated: [String] = []
        var finalText: String?
        var reply: [String: Any] = ["type": "task", "id": taskID, "text": text]
        var forwarded = text.count
        var simulatedBatches = 0
        while step < 6 {
            step += 1
            // Words transcribed after the request left finish it: the brain gets them as a note.
            textLock.lock(); let all = heard.trimmingCharacters(in: .whitespacesAndNewlines); textLock.unlock()
            if step > 1, all.count > forwarded {
                let late = String(all.dropFirst(forwarded)).trimmingCharacters(in: .whitespacesAndNewlines)
                forwarded = all.count
                brain.send(["type": "note", "text": "[Suite de la demande de l'utilisateur : « \(late) »]"])
                line("  \(stamp()) suite de la phrase transmise au cerveau : « \(late) »")
            }
            if mockScreen == nil { screen.captureNowAndWait() }
            frameLock.lock(); let frame = latest; frameLock.unlock()
            if let frame { reply["image"] = frame.base64EncodedString() }
            let list = controlsText()
            if !list.isEmpty { reply["elements"] = list }
            let asked = Date()
            brain.send(reply)
            // A turn: actions streamed one by one then an end, or all at once, or a final answer.
            var turn: [[String: Any]] = []
            var firstMs: Double?
            var ended: [String: Any]?
            while ended == nil {
                guard case .message(let m)? = events.wait(for: {
                    if case .message(let m) = $0 { return ["action", "actions", "actions_end", "done", "error"].contains(m["type"] as? String ?? "") }
                    return false
                }, timeout: 40) else { break }
                if firstMs == nil { firstMs = Date().timeIntervalSince(asked) * 1000 }
                if let call = m["call"] as? [String: Any] { turn.append(call) }
                if let calls = m["calls"] as? [[String: Any]] { turn += calls }
                if (m["type"] as? String) != "action" { ended = m }
            }
            guard let m = ended else { check("Cerveau", false, "pas de réponse"); break }
            let ms = firstMs ?? 0
            let kind = m["type"] as? String ?? ""
            if kind == "done" || kind == "error" {
                finalText = (m["text"] as? String) ?? (m["error"] as? String)
                line("  \(stamp()) étape \(step) : réponse en \(Int(ms)) ms : « \(finalText ?? "") »")
                break
            }
            line(String(format: "  %@ étape %d : %d action(s), première après %.0f ms, toutes après %.0f ms", stamp(), step,
                        turn.count, ms, Date().timeIntervalSince(asked) * 1000))
            var results: [[String: Any]] = []
            var drewSomething = false
            for call in turn {
                let name = call["name"] as? String ?? ""
                let args = call["args"] as? [String: Any] ?? [:]
                var result: [String: Any] = ["ok": true]
                var point: CGPoint?
                if let x = number(args["x"]), let y = number(args["y"]) { point = toScreen(x, y) }
                var how = "x,y"
                if ["click", "type_text", "scroll", "point"].contains(name) {
                    let id = number(args["element"]).map { Int($0) }
                    if let control = controlNamed(id, id == nil && point == nil ? (args["label"] as? String ?? "") : "") {
                        point = control.center
                        how = id != nil ? "n° \(control.id)" : "par son nom"
                    } else if id != nil || point == nil {
                        how = "introuvable"
                        point = nil
                    }
                }
                switch name {
                case "open_app":
                    let app = args["name"] as? String ?? ""
                    let (found, suggestions) = AppFinder.find(app)
                    if let found, mockScreen == nil {
                        DispatchQueue.main.sync {
                            NSWorkspace.shared.openApplication(at: found.url, configuration: NSWorkspace.OpenConfiguration())
                        }
                        result = found.name == app ? ["ok": true] : ["ok": true, "opened": found.name]
                    } else if let found {
                        result = ["ok": true, "opened": found.name]   // the made-up screen does not change
                    } else {
                        result = ["ok": false, "error": "No app named \(app) was found. Close names: \(suggestions.joined(separator: ", "))."]
                    }
                    line("  \(stamp()) étape \(step) (\(Int(ms)) ms) : ouvre « \(app) » → "
                         + (found.map { "« \($0.name) » ouverte" } ?? "introuvable (proposé : \(suggestions.joined(separator: ", ")))"))
                    usleep(900_000)
                case "point", "draw":
                    if let point { overlay.ring(point, label: args["label"] as? String, seconds: 20) }
                    line("  \(stamp()) étape \(step) (\(Int(ms)) ms) : montre « \(args["label"] as? String ?? "") »")
                    drewSomething = true
                case "wait":
                    usleep(UInt32(min(5, max(0.2, number(args["seconds"]) ?? 1)) * 1_000_000))
                default:  // clicks, typing, keys: drawn, not done
                    let label = (args["label"] as? String) ?? (args["text"] as? String) ?? (args["keys"] as? String) ?? ""
                    if let point { overlay.ring(point, label: "\(name) : \(label)", seconds: 20) }
                    simulated.append("\(name) « \(label) »" + (point.map { String(format: " en (%.0f, %.0f)", $0.x, $0.y) } ?? ""))
                    var aimed = ""
                    if let point, let mockScreen {
                        let px = CGPoint(x: point.x / MockScreen.ultrawide.width * mockScreen.size.width,
                                         y: point.y / MockScreen.ultrawide.height * mockScreen.size.height)
                        let hit = mockScreen.rects.first { $0.value.insetBy(dx: -2, dy: -2).contains(px) }?.key
                        aimed = " → \(hit.map { "dans « \($0) »" } ?? "à côté de tout bouton")"
                    }
                    let typed = name == "type_text" ? ((args["text"] as? String).map { " texte « \($0) »" } ?? "") : ""
                    line("      \(name) « \(label) » [\(how)]\(aimed)\(typed)")
                    drewSomething = true
                    result = ["ok": true, "note": "simulated"]
                }
                results.append(["call_id": call["call_id"] ?? "", "result": result])
            }
            if drewSomething, mockScreen != nil {
                simulatedBatches += 1
                if simulatedBatches >= 3 { break }
            } else if drewSomething {
                usleep(400_000)
                let shot = Process()
                shot.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
                shot.arguments = ["-x", "-C", "/tmp/talaria-scenario-\(step).png"]
                try? shot.run()
                shot.waitUntilExit()
                line("  Capture : /tmp/talaria-scenario-\(step).png")
                if !simulated.isEmpty { break }  // the screen will not change after a simulated click
            }
            reply = ["type": "results", "id": taskID, "results": results]
        }
        brain.send(["type": "cancel", "id": taskID])
        let sentence = finalText ?? (simulated.isEmpty ? "Test terminé." : "Test terminé : j'aurais cliqué là où les cercles sont dessinés.")
        voice.speak(sentence, delegation: taskID.hasPrefix("typed-") ? nil : taskID)
        usleep(6_000_000)
        textLock.lock(); let voiceSaid = said.trimmingCharacters(in: .whitespacesAndNewlines); textLock.unlock()
        check("Réponse dite par la voix", !voiceSaid.isEmpty, voiceSaid.isEmpty ? "rien entendu en sortie" : "« \(voiceSaid.suffix(200)) »")
        textLock.lock(); let finalHeard = heard.trimmingCharacters(in: .whitespacesAndNewlines); textLock.unlock()
        line("  Transcription complète de la demande : « \(finalHeard) »")
        line("  Durée totale : \(stamp())")
    }

    private static func number(_ value: Any?) -> Double? {
        if let n = value as? NSNumber { return n.doubleValue }
        if let s = value as? String { return Double(s) }
        return nil
    }
}

/// Events from the Gemini client, waited for one at a time.
private final class EventBox {
    enum Event {
        case ready, turnComplete, audio
        case message([String: Any])
        case calls([[String: Any]])
        case said(String)
        case closed(String)
    }

    private var queue: [Event] = []
    private let condition = NSCondition()

    func post(_ event: Event) {
        condition.lock()
        queue.append(event)
        condition.signal()
        condition.unlock()
    }

    func next(timeout: TimeInterval) -> Event? {
        condition.lock()
        defer { condition.unlock() }
        let deadline = Date().addingTimeInterval(max(0, timeout))
        while queue.isEmpty {
            if !condition.wait(until: deadline) { return nil }
        }
        return queue.removeFirst()
    }

    func wait(for match: (Event) -> Bool, timeout: TimeInterval) -> Event? {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            guard let event = next(timeout: deadline.timeIntervalSinceNow) else { return nil }
            if match(event) { return event }
        }
        return nil
    }

    func drain() {
        condition.lock()
        queue.removeAll()
        condition.unlock()
    }
}

/// A made-up accounting app window with buttons at known places, drawn like a real Mac screen of
/// `screen` points (13-pt text), then scaled down to `frame` pixels the way Talaria sends the screen.
struct MockScreen {
    let size: CGSize                    // frame pixels
    var rects: [String: CGRect] = [:]   // top-left origin, frame pixels
    var jpeg = Data()

    /// A MacBook-size screen, and an ultra-wide monitor (3440×1440) sent at Talaria's frame size.
    static let macbook = CGSize(width: 1470, height: 956)
    static let ultrawide = CGSize(width: 3440, height: 1440)

    init(screen: CGSize = CGSize(width: 1280, height: 800), frame: CGSize? = nil) {
        let target = frame ?? screen
        size = target
        let width = Int(screen.width), height = Int(screen.height)
        guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height, bitsPerSample: 8,
                                         samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                                         bytesPerRow: 0, bitsPerPixel: 0),
              let context = NSGraphicsContext(bitmapImageRep: rep) else { return }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = context
        let h = screen.height
        func flip(_ r: CGRect) -> CGRect { CGRect(x: r.minX, y: h - r.maxY, width: r.width, height: r.height) }
        func fill(_ r: CGRect, _ color: NSColor, radius: CGFloat = 0) {
            color.setFill()
            NSBezierPath(roundedRect: flip(r), xRadius: radius, yRadius: radius).fill()
        }
        func text(_ s: String, _ r: CGRect, size: CGFloat = 13, weight: NSFont.Weight = .regular,
                  color: NSColor = .black, center: Bool = false) {
            let style = NSMutableParagraphStyle()
            style.alignment = center ? .center : .left
            let attrs: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: size, weight: weight),
                                                        .foregroundColor: color, .paragraphStyle: style]
            let line = (s as NSString).size(withAttributes: attrs).height
            let box = CGRect(x: r.minX, y: r.midY - line / 2, width: r.width, height: line)
            (s as NSString).draw(in: flip(box), withAttributes: attrs)
        }
        // Desktop, menu bar, window.
        fill(CGRect(x: 0, y: 0, width: screen.width, height: screen.height), NSColor(calibratedRed: 0.42, green: 0.55, blue: 0.72, alpha: 1))
        fill(CGRect(x: 0, y: 0, width: screen.width, height: 24), NSColor(white: 0.96, alpha: 1))
        var x: CGFloat = 14
        var menus: [String: CGRect] = [:]
        for (index, title) in ["", "Comptabilité", "Fichier", "Édition", "Présentation", "Fenêtre", "Aide"].enumerated() {
            let w: CGFloat = index == 0 ? 18 : CGFloat(title.count) * 7.6 + 16
            text(title, CGRect(x: x + 8, y: 0, width: w - 8, height: 24), size: 13, weight: index == 1 ? .bold : .regular)
            if index > 0 { menus[title] = CGRect(x: x, y: 0, width: w, height: 24) }
            x += w
        }
        // A second window behind, as on a real desk.
        fill(CGRect(x: screen.width - 520, y: 90, width: 460, height: 380), NSColor(white: 0.98, alpha: 1), radius: 12)
        text("Notes — Réunion brasserie", CGRect(x: screen.width - 500, y: 104, width: 420, height: 20), size: 13, weight: .semibold)
        let ww: CGFloat = min(1160, screen.width - 120), wh: CGFloat = min(710, screen.height - 90)
        let window = CGRect(x: screen.width > 2000 ? 420 : 60, y: 50, width: ww, height: wh)
        fill(window, .white, radius: 12)
        fill(CGRect(x: window.minX, y: window.minY, width: 220, height: window.height), NSColor(white: 0.93, alpha: 1), radius: 12)
        for (i, color) in [NSColor.systemRed, .systemYellow, .systemGreen].enumerated() {
            fill(CGRect(x: window.minX + 16 + CGFloat(i) * 20, y: window.minY + 16, width: 12, height: 12), color, radius: 6)
        }
        var rects: [String: CGRect] = menus
        let items = ["Tableau de bord", "Transactions", "Factures", "Fournisseurs", "Rapports", "Réglages"]
        for (i, item) in items.enumerated() {
            let r = CGRect(x: window.minX + 12, y: window.minY + 60 + CGFloat(i) * 34, width: 196, height: 28)
            if item == "Tableau de bord" { fill(r, NSColor(white: 0.84, alpha: 1), radius: 6) }
            text(item, r.insetBy(dx: 12, dy: 0), size: 13)
            rects[item] = r
        }
        // Toolbar.
        let toolbarY = window.minY + 16
        let search = CGRect(x: window.maxX - 260, y: toolbarY - 4, width: 240, height: 28)
        fill(search, NSColor(white: 0.92, alpha: 1), radius: 7)
        text("Rechercher", search.insetBy(dx: 12, dy: 0), size: 13, color: .gray)
        rects["Rechercher"] = search
        var bx = window.minX + 240
        for (title, wide) in [("Nouvelle facture", true), ("Exporter", false), ("Filtrer", false), ("Supprimer", false)] {
            let w: CGFloat = wide ? 132 : (title == "Filtrer" ? 64 : 92)
            let r = CGRect(x: bx, y: toolbarY - 4, width: w, height: 28)
            fill(r, title == "Nouvelle facture" ? .systemBlue : NSColor(white: 0.9, alpha: 1), radius: 7)
            text(title, r, size: 13, weight: .medium, color: title == "Nouvelle facture" ? .white : .black, center: true)
            rects[title] = r
            bx += w + 10
        }
        // Content: a list of invoices, the second one selected.
        text("Tableau de bord", CGRect(x: window.minX + 240, y: window.minY + 60, width: 400, height: 32), size: 22, weight: .bold)
        let rows = [("F-2026-118", "Brasserie de la Seine", "1 240,00 €"), ("F-2026-119", "Malterie du Nord", "3 480,00 €"),
                    ("F-2026-120", "Cave des Halles", "612,50 €"), ("F-2026-121", "Bar Le Quai", "958,00 €")]
        for (i, row) in rows.enumerated() {
            let r = CGRect(x: window.minX + 240, y: window.minY + 110 + CGFloat(i) * 40, width: window.width - 260, height: 34)
            fill(r, i == 1 ? NSColor.systemBlue.withAlphaComponent(0.18) : (i % 2 == 0 ? NSColor(white: 0.97, alpha: 1) : .white), radius: 6)
            text(row.0, CGRect(x: r.minX + 12, y: r.minY, width: 120, height: r.height), size: 13)
            text(row.1, CGRect(x: r.minX + 150, y: r.minY, width: 300, height: r.height), size: 13)
            text(row.2, CGRect(x: r.maxX - 140, y: r.minY, width: 120, height: r.height), size: 13, weight: .semibold)
            rects[row.1] = r
        }
        NSGraphicsContext.restoreGraphicsState()

        // Scale to the frame, like the screen streamer does.
        let sx = target.width / screen.width, sy = target.height / screen.height
        self.rects = rects.mapValues { CGRect(x: $0.minX * sx, y: $0.minY * sy, width: $0.width * sx, height: $0.height * sy) }
        guard let full = rep.cgImage,
              let small = CGContext(data: nil, width: Int(target.width), height: Int(target.height), bitsPerComponent: 8,
                                    bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                                    bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return }
        small.interpolationQuality = .high
        small.draw(full, in: CGRect(origin: .zero, size: target))
        guard let scaled = small.makeImage() else { return }
        jpeg = NSBitmapImageRep(cgImage: scaled).representation(using: .jpeg, properties: [.compressionFactor: 0.62]) ?? Data()
    }

    /// `TalariaLive --mock <folder>`: writes the test screens and their buttons' places, for benchmarks.
    static func write(to folder: String) -> Int32 {
        let url = URL(fileURLWithPath: folder, isDirectory: true)
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        var index: [String: Any] = [:]
        for (name, screen) in [("macbook", macbook), ("ultrawide", ultrawide)] {
            let frame = ScreenStreamer.frameSize(display: screen, maxWidth: 1280)
            let mock = MockScreen(screen: screen, frame: frame)
            try? mock.jpeg.write(to: url.appendingPathComponent("\(name).jpg"))
            index[name] = ["width": frame.width, "height": frame.height,
                           "rects": mock.rects.mapValues { [$0.minX, $0.minY, $0.width, $0.height] }]
        }
        if let data = try? JSONSerialization.data(withJSONObject: index, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: url.appendingPathComponent("screens.json"))
        }
        print("Écrit dans \(url.path)")
        return 0
    }
}

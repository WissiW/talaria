import Foundation

/// Simple spoken commands run at once, with no model and no screenshot: the routing the fastest
/// clones use (a scroll starts ~0.3 s after the words). "défile", "ouvre Notes", "clique sur Envoyer",
/// "retour", "copie"… Anything else, or anything compound ("ouvre la Calculette et calcule…"),
/// goes to the brain.
enum FastCommand: Equatable {
    case scroll(String, Int)        // direction, lines
    case open(String)               // app name as said
    case site(String, String)       // a known site: its name, its address
    case settings(String)           // the Mac's settings: "" or one of their pages
    case click(String)              // control name as said
    case keys(String, String)       // shortcut, what it does (for the log)
    case back                       // the page or view before (a Back button, else ⌘← in a browser)
    case forward
    case stop

    /// Whatever is in front, it opens something else.
    var opens: Bool {
        switch self {
        case .open, .site, .settings: true
        default: false
        }
    }
}

enum FastPath {
    /// Polite or filler words around a command.
    private static let fillers = [
        "est ce que tu peux", "est ce que tu pourrais", "tu peux", "tu pourrais", "peux tu", "pourrais tu",
        "s il te plait", "s il vous plait", "stp", "svp", "vas y", "allez", "alors", "bon", "ok", "okay", "d accord",
        "talaria", "merci", "please", "can you", "maintenant", "juste",
        "par exemple", "euh", "heu", "hein", "du coup", "je veux que tu", "je voudrais que tu", "j aimerais que tu",
    ]

    /// How a request begins before saying what it is: "tu pourrais…" alone is never one.
    private static let openers: Set<String> = [
        "est ce que tu peux", "est ce que tu pourrais", "est ce que tu", "est ce que", "tu peux", "tu pourrais", "peux tu", "pourrais tu",
        "je veux que tu", "je voudrais que tu", "j aimerais que tu", "je voudrais", "j aimerais", "je veux", "can you",
    ]

    /// Only the start of a request ("tu pourrais…", "alors, est-ce que tu peux…").
    static func isOpenerOnly(_ utterance: String) -> Bool {
        let text = Snapper.normalize(utterance)
        guard let opener = openers.filter({ text == $0 || text.hasSuffix(" " + $0) }).max(by: { $0.count < $1.count }) else { return false }
        let before = " " + text.dropLast(opener.count).trimmingCharacters(in: .whitespaces) + " "
        // "Super, merci. Est-ce que tu…": a reaction before the opener changes nothing.
        let left = strip(before)
        return left.isEmpty || isAcknowledgement(left)
    }

    private static let acknowledgements: Set<String> = [
        "ouais", "oui", "ok", "okay", "top", "super", "cool", "parfait", "genial", "nickel", "merci", "beaucoup", "bien", "tres",
        "voila", "hmm", "mmh", "ah", "oh", "c", "est", "bon", "bravo", "excellent", "yes", "d", "accord", "impeccable",
        "ca", "marche", "pas", "de", "souci", "probleme", "entendu", "compris", "daccord", "ouf", "trop",
    ]

    /// "Ouais", "top", "ok merci": the user reacting, not asking. Never starts a task nor interrupts one.
    static func isAcknowledgement(_ utterance: String) -> Bool {
        let words = Snapper.normalize(utterance).split(separator: " ").map(String.init)
        // "ça marche pas" is a complaint, not a reaction
        return !words.isEmpty && words.count <= 6 && words.last != "pas" && words.allSatisfy(acknowledgements.contains)
    }

    private static func strip(_ padded: String) -> String {
        var text = padded
        for filler in fillers { text = text.replacingOccurrences(of: " \(filler) ", with: " ") }
        return text.trimmingCharacters(in: .whitespaces)
    }

    private static let keyPhrases: [(phrases: [String], keys: String, what: String)] = [
        (["entree", "appuie sur entree", "appuyer sur entree", "touche entree", "enter"], "return", "Entrée"),
        (["annule la derniere action", "defais", "annule ca", "undo"], "cmd+z", "annuler"),
        (["refais", "retablis", "redo"], "cmd+shift+z", "rétablir"),
        (["copie", "copier", "copy"], "cmd+c", "copier"),
        (["colle", "coller", "paste"], "cmd+v", "coller"),
        (["selectionne tout", "tout selectionner", "select all"], "cmd+a", "tout sélectionner"),
        (["enregistre", "enregistrer", "sauvegarde", "sauvegarder", "save"], "cmd+s", "enregistrer"),
        (["nouvel onglet", "ouvre un nouvel onglet", "ouvre un onglet", "new tab"], "cmd+t", "nouvel onglet"),
        (["ferme la fenetre", "ferme cette fenetre", "close window"], "cmd+w", "fermer la fenêtre"),
        (["ferme l onglet", "ferme cet onglet", "close tab"], "cmd+w", "fermer l'onglet"),
        (["onglet suivant", "next tab"], "ctrl+tab", "onglet suivant"),
        (["onglet precedent", "previous tab"], "ctrl+shift+tab", "onglet précédent"),
        (["actualise", "actualiser", "rafraichis", "rafraichir", "recharge la page", "recharger la page", "recharge",
          "refresh", "reload"], "cmd+r", "actualiser"),
        (["zoom avant", "agrandis", "zoome"], "cmd+=", "zoom avant"),
        (["zoom arriere", "dezoome", "reduis"], "cmd+-", "zoom arrière"),
        (["cherche dans la page", "recherche dans la page", "find"], "cmd+f", "rechercher"),
    ]

    private static let scrollDown = ["defile", "defile vers le bas", "descends", "descend", "fais defiler", "va plus bas",
                                     "plus bas", "scrolle", "scroll", "scroll down", "en bas", "continue a defiler",
                                     "descendre", "defiler", "faire defiler", "descends un peu", "descendre un peu",
                                     "fais defiler vers le bas", "faire defiler vers le bas"]
    private static let scrollUp = ["remonte", "monte", "defile vers le haut", "va plus haut", "plus haut", "scroll up", "en haut",
                                   "remonter", "monter", "remonte un peu", "remonter un peu", "fais defiler vers le haut",
                                   "faire defiler vers le haut"]
    private static let scrollEnd = ["tout en bas", "va tout en bas", "jusqu en bas"]
    private static let scrollTop = ["tout en haut", "va tout en haut", "jusqu en haut", "retourne en haut"]
    private static let stops = ["stop", "arrete", "arrete toi", "stoppe", "annule", "laisse tomber", "pause",
                                "arreter", "t arreter", "stopper", "annuler"]   // « tu peux t'arrêter ? »

    // The five lists below are those of words.js: a test there compares them.
    private static let stopWords: Set<String> = [
        "stop", "arrete", "arretes", "arreter", "stoppe", "stopper", "annule", "annuler", "pause", "halt", "cancel",
        "para", "parar", "cancela", "stopp", "abbrechen"]
    private static let stopFiller: Set<String> = [
        "non", "mais", "bon", "toi", "t", "te", "ca", "tout", "ok", "attends", "attend", "c", "est", "no", "wait",
        "now", "maintenant", "merci", "thanks", "thank", "you", "gracias", "danke", "nein", "talaria"]
    /// Said while something is about to be done, sent, paid, deleted or published: any of these stops it (four languages).
    private static let refusals = stopWords.union([
        "non", "pas", "attends", "attend", "attendez", "laisse", "jamais", "moment", "instant", "seconde", "no",
        "not", "don", "dont", "nope", "wait", "hold", "never", "second", "espera", "esperate", "cancelar", "anula",
        "nunca", "momento", "segundo", "todavia", "nein", "nicht", "nichts", "warte", "warten", "abbruch", "nie",
        "lass", "sekunde"])
    /// They hold one of those words and mean yes.
    private static let notRefusals = [
        "pas de probleme", "pas de souci", "pourquoi pas", "no problem", "no worries", "why not", "no hay problema",
        "sin problema", "por que no", "kein problem", "warum nicht"]
    /// What may stand around a refusal without asking for anything else (« ne l'envoie pas », « don't send it »).
    private static let aroundRefusal = stopFiller.union([
        "ne", "n", "l", "le", "la", "les", "un", "une", "surtout", "encore", "tomber", "du", "envoie", "envoies",
        "envoyer", "paie", "paye", "payer", "supprime", "supprimer", "efface", "effacer", "publie", "publier",
        "fais", "faire", "autorise", "autorises", "autoriser", "allow", "authorize", "permitas", "permitir", "autorices", "autorizar",
        "erlaube", "erlauben", "zulassen", "it", "that", "this", "a", "on", "yet", "mind", "do", "please", "send", "pay", "delete",
        "publish", "post", "lo", "los", "las", "eso", "esto", "envies", "enviar", "pagues", "pagar", "borres",
        "borrar", "publiques", "publicar", "hagas", "por", "favor", "es", "das", "noch", "mal", "bitte", "einen",
        "senden", "sende", "bezahlen", "loschen", "veroffentlichen", "machen", "mach"])

    /// « Non », « ne l'envoie pas », « don't send it », « warte »: during a countdown or a question, it stops it at once.
    static func isRefusal(_ utterance: String) -> Bool {
        var text = " " + Snapper.normalize(utterance) + " "
        for yes in notRefusals { text = text.replacingOccurrences(of: " \(yes) ", with: " ") }
        return text.split(separator: " ").contains { refusals.contains(String($0)) }
    }

    /// A refusal and nothing else: no request in it. « Non, envoie-le à Paul » is one.
    static func isBareRefusal(_ utterance: String) -> Bool {
        isRefusal(utterance) && Snapper.normalize(utterance).split(separator: " ").allSatisfy { refusals.contains(String($0)) || aroundRefusal.contains(String($0)) }
    }

    // MARK: What they answer to a question of what is done behind: said, typed or with the key held, the same words mean the same

    enum Reply: Equatable {
        case yes, no
        case waits      // « attends, je lis »
        case more       // « oui, mais… », and not the rest yet
        case otherwise  // « oui, mais à Paul »: what was asked, changed
        case unclear    // « c'est bon », « hmm »: about the question, and no answer to it
        case other
    }

    /// The words of the question are no part of it: « oui, sans ton agent » repeats some of them, and is not a yes. Nor is what is asked: « laisse-moi lire, ok ? ».
    static func reply(_ utterance: String, kind: String = "") -> Reply {
        let said = answer(Snapper.normalize(utterance), kind)
        return Activity.isQuestion(utterance) && [.yes, .unclear].contains(said) ? .other : said
    }

    private static func answer(_ words: String, _ kind: String) -> Reply {
        if let rest = afterBut(words, kind) {
            if isHum(rest) { return .more }
            let said = answer(rest, kind)
            return [.other, .unclear].contains(said) ? .otherwise : said
        }
        if let rest = afterHold(words, kind) { return onlyThese(rest, leaning, "", "") ? .waits : answer(rest, kind) }
        if agrees(words, kind) { return .yes }
        if declines(words) { return .no }
        let (yes, beside) = verbs(kind)
        return !isRefusal(words) && (isFiller(words) || onlyThese(words, yeses + goes + yes + besideYes + besideGo + hesitations + beside + mumbles, "", Language.code)) ? .unclear : .other
    }

    /// A yes, whole: « oui », « super, vas-y », « oui, confie-le ».
    private static func agrees(_ words: String, _ kind: String) -> Bool {
        let (yes, beside) = verbs(kind)
        guard !isRefusal(words), !speaksOfTheOther(words, kind, Language.code), let rest = without(words, yeses + goes + yes, Language.code) else { return false }
        let near = kind.isEmpty ? besideYes.filter { !named.contains($0) } : besideYes  // « oui, le… »: more is coming
        return onlyThese(rest.trimmingCharacters(in: .whitespaces), near + besideGo + hesitations + beside, "", Language.code)
    }

    private static let named: Set<String> = ["le", "la", "les", "l", "the", "lo", "el", "den", "die", "fichier", "file", "datei", "archivo", "mail", "message"]

    /// A no, whole: « euh, non », « non, plus tard », « oui… non ». « Attends » alone is none, and « non, envoie-le à Paul » asks for something.
    private static func declines(_ words: String) -> Bool {
        let left = without(words, noes, "") ?? words, said = left.split(separator: " ").map(String.init)
        return said.contains { $0 == "|" || refusals.contains($0) && !holds.contains($0) }
            && said.allSatisfy { $0 == "|" || refusals.contains($0) || aroundRefusal.contains($0) || besideNo.contains($0) }
    }

    /// What follows « oui, mais », « vas-y, envoie-le, mais ». Nil: it does not begin so.
    private static func afterBut(_ words: String, _ kind: String) -> String? {
        let said = words.split(separator: " ").map(String.init)
        guard let but = said.indices.first(where: { buts.contains(said[$0]) && agrees(said[..<$0].joined(separator: " "), kind) }) else { return nil }
        return said[(but + 1)...].joined(separator: " ")
    }

    private static func afterYesBut(_ utterance: String, to question: String, kind: String, naming who: String, language: String) -> String? {
        let words = Snapper.normalize(utterance).split(separator: " ").map(String.init)
        guard let but = words.firstIndex(where: buts.contains), isYes(words[..<but].joined(separator: " "), to: question, kind: kind, naming: who, language: language) else { return nil }
        return words[(but + 1)...].joined(separator: " ")
    }
    private static let buts: Set<String> = ["mais", "but", "pero", "aber"]

    /// « Mais seulement ceux de juin », « vas-y, mais seulement… », just after a yes. « Mais oui » is one more yes.
    static func corrects(_ utterance: String) -> Bool {
        let words = Snapper.normalize(utterance), said = words.split(separator: " ").map(String.init)
        guard let but = said.firstIndex(where: buts.contains), let rest = afterBut(words, "") ?? (isHum(said[..<but].joined(separator: " ")) ? said[(but + 1)...].joined(separator: " ") : nil) else { return false }
        return !isHum(rest) && !agrees(rest, "")
    }

    /// « Tu peux… »: a yes, or the beginning of « tu peux me dire ce que c'est ? ». Heard alone, nobody knows yet.
    static func hangs(_ utterance: String) -> Bool {
        let words = Snapper.normalize(utterance)
        return ["tu peux", "you can", "puedes", "du kannst"].contains { words == $0 || words.hasSuffix(" " + $0) && !agrees(String(words.dropLast($0.count + 1)), "") }
    }

    /// What follows « attends », « ok, attends », « une petite seconde », « je lis ». Nil: it does not begin so.
    private static func afterHold(_ words: String, _ kind: String) -> String? {
        var text = " \(words) ".replacingOccurrences(of: " d abord ", with: " ")
        for reading in readings { text = text.replacingOccurrences(of: " \(reading) ", with: " attends ") }
        let said = text.split(separator: " ").map(String.init)
        guard let at = said.firstIndex(where: holds.contains) else { return nil }
        let lead = said[..<at].filter { !beforeHold.contains($0) }.joined(separator: " ")
        guard lead.isEmpty || agrees(lead, kind) else { return nil }
        return said[at...].drop { holds.contains($0) || afterHolds.contains($0) }.joined(separator: " ")
    }
    /// It has the word itself, « oui » or « non »: said near an open microphone, « d'accord » or « vas-y » is for anybody. « Si » is no Spanish yes.
    static func plain(_ words: String) -> Bool {
        words.lowercased().split { !$0.isLetter }.contains { ["oui", "ouais", "non", "yes", "yeah", "yep", "no", "nope", "sí", "ja", "nein"].contains($0) }
    }

    private static let readings: [String] = ["que je", "je", "laisse moi"].flatMap { who in
        (who == "laisse moi" ? ["lire", "relire", "voir", "regarder", "verifier", "reflechir"] : ["lis", "lise", "relis", "relise", "regarde", "verifie", "reflechis", "reflechisse"]).map { "\(who) \($0)" }
    } + ["je vais lire", "je vais regarder", "je vais voir", "je finis de lire", "je suis en train de lire", "il faut", "faut", "je le lis", "je la lis", "je les lis", "je le relis", "je la relis",
         "je vois pas", "je vois rien", "laisse moi le temps de lire", "laisse moi le temps", "laisse moi le lire", "laisse moi un", "laisse moi une", "laisse moi deux", "donne moi un", "donne moi une", "donne moi deux",
         "j ai pas lu", "je n ai pas lu", "j ai pas fini de lire", "je n ai pas fini de lire", "j ai pas fini", "je n ai pas fini",
         "hang on", "give me a", "i m thinking", "let me have a look", "let me read", "let me see", "let me check", "let me look", "let me think", "i m reading", "i m still reading", "dame un", "dejame leer", "dejame ver", "dejame pensar", "que lo lea", "estoy leyendo",
         "lass mich lesen", "lass mich sehen", "lass mich kurz lesen", "lass mich mal sehen", "ich lese", "augenblick", "gib mir eine"]
    private static let holds: Set<String> = [
        "attends", "attend", "attendez", "moment", "instant", "seconde", "secondes", "minute", "minutes", "wait", "hold", "second", "seconds", "espera", "esperate", "momento", "segundo",
        "warte", "warten", "sekunde"]
    private static let beforeHold: Set<String> = [
        "un", "une", "deux", "petite", "petit", "juste", "bon", "non", "mais", "alors", "euh", "heu", "hum", "hmm", "mmh", "ben", "bah", "ah", "oh", "hop", "oula", "hey", "talaria", "just", "one", "a", "no", "well", "um", "uh", "ay",
        "ein", "eine", "einen", "nein", "na", "ach", "bitte", "please", "pues"]
    private static let afterHolds = beforeHold.subtracting(["non", "no", "nein"]).union([
        "peu", "voir", "encore", "la", "hein", "merci", "s", "il", "te", "plait", "stp", "ca", "le", "les", "l", "ecran", "texte", "question", "message", "avant", "truc", "bien", "on", "it", "this", "the", "text", "first",
        "eso", "por", "favor", "mal", "kurz", "das", "es", "noch", "gerade"])
    /// Said after « attends », they ask to wait, and agree to nothing.
    private static let leaning = ["ok", "okay", "d accord", "daccord", "c est ca", "hein", "all right", "alright", "right", "sure", "vale", "si puedes", "de acuerdo", "ja", "exactement", "exactly", "genau", "pas tout de suite", "pas encore"]
    /// What says yes to something done behind, besides the plain ones.
    private static let goes = ["confie le", "confie la", "confie les", "confie lui", "confie ca", "tu peux le faire", "fais ca", "lance", "lance le", "lance la", "lance ca", "ca marche", "pas de probleme",
        "pas de souci", "pourquoi pas", "je suis d accord", "c est d accord", "on y va", "allons y", "carrement", "volontiers", "avec plaisir", "ouaip", "affirmatif", "evidemment", "je t en prie", "je te confirme", "tu as mon accord", "tu peux le lancer", "tu peux lui confier", "tu peux confier ca", "demande a mon agent",
        "demande a ton agent", "demande lui", "bien sur que oui", "eh oui", "et oui", "enfin oui", "definitely", "that works", "works for me", "i agree", "i do", "you can do that", "you can do it", "let s do it", "let s go", "hand it over",
        "no problem", "no worries", "why not", "venga", "puedes hacerlo", "no hay problema", "sin problema", "por que no", "pasaselo", "kein problem", "warum nicht", "alles klar", "leg los", "auf jeden fall", "ja sicher", "ja los", "los geht s", "tu das", "mach mal"]
    private static let besideGo = ["super", "tres bien", "nickel", "cool", "genial", "top", "voila", "hein", "c est ok", "c est bon pour moi", "s il vous plait", "a ton agent", "a mon agent", "a l agent", "great", "good", "to your agent", "to my agent", "to the agent",
        "bien", "a tu agente", "a mi agente", "gut", "prima", "deinem agenten", "meinem agenten"]
    private static let noes = ["pas la peine", "pas besoin", "plus tard", "une autre fois", "pas pour l instant", "pas pour le moment", "je veux pas", "je ne veux pas", "oublie", "forget it", "never mind", "not right now", "maybe later", "nevermind", "leave it", "i m good", "it s fine", "that s okay", "not today", "not really", "i d rather not", "of course not", "absolutely not", "no way",
        "not now", "later", "dejalo", "olvidalo", "cancelalo", "ahora mismo no", "no hace falta", "claro que no", "por supuesto que no", "que no", "ahora no", "mas tarde", "luego", "nicht jetzt", "jetzt nicht", "nicht notig", "brauchst du nicht", "naturlich nicht", "auf keinen fall", "nee", "spater", "vergiss es",
        "ca ira", "bien sur que non", "surement pas", "certainement pas", "pas du tout", "pas question", "hors de question", "pas aujourd hui", "pas tout de suite", "pas d accord", "laisse", "tant pis",
        "fais rien", "ne fais rien", "je refuse", "je m en occupe", "on verra", "j ai change d avis", "negatif", "rien"]
    private static let besideNo: Set<String> = [
        "euh", "heu", "hum", "hmm", "mmh", "ben", "bah", "ah", "oh", "alors", "finalement", "pour", "ira", "va", "aller", "oui", "ouais", "talaria", "s", "il", "plait", "stp", "je", "prefere", "vraiment",
        "um", "uh", "well", "actually", "yes", "yeah", "sorry", "i", "rather", "ay", "na", "hell", "want", "enfin", "eh", "suis", "desole", "pardon", "d", "accord", "pues", "bueno", "si", "mejor", "quiero", "ach", "ja", "doch", "lieber", "ich", "will", "danke"]

    // MARK: A yes to a payment, a deletion, an access or a send, and what stops the agent (these lists are those of words.js)

    /// What is only withdrawn, never everything that runs: during a countdown these are a no.
    private static let undo: Set<String> = ["annule", "annuler", "cancel", "cancela", "abbrechen"]
    private static let agentWords: Set<String> = [
        "l", "mon", "ton", "agent", "the", "my", "your", "el", "mi", "agente", "den", "dem", "meinen", "agenten"]
    /// What says yes to a payment, a deletion, an access or a send, and lets a command go on.
    private static let yeses = [
        "oui", "ouais", "mais oui", "ok", "okay", "d accord", "daccord", "vas y", "allez y", "go", "confirme", "je confirme", "valide",
        "je valide", "bien sur", "mais bien sur", "absolument", "exactement", "exact", "tout a fait", "fais le", "tu peux",
        "tu peux y aller", "c est ca", "je veux bien", "yes", "yeah", "yep", "yup", "exactly", "sure", "of course", "absolutely",
        "all right", "alright", "go ahead", "go for it", "do it", "confirm", "i confirm", "confirmed", "you can", "please do", "i m sure",
        "si", "vale", "claro", "claro que si", "por supuesto", "desde luego", "exacto", "dale", "adelante", "de acuerdo", "confirmo",
        "confirma", "hazlo", "puedes", "ja", "aber ja", "jawohl", "klar", "aber klar", "genau", "naturlich", "einverstanden", "bestatige",
        "ich bestatige", "bestatigen", "mach", "mach das", "mach es", "mach ruhig", "du kannst", "gerne"]
    /// A hum before a yes. « Oui mais… » is not one: more is coming.
    private static let hesitations = [
        "euh", "heu", "hum", "hmm", "mmh", "ben", "bah", "ah", "oh", "allez", "du coup", "um", "uh", "pues", "bueno", "na", "ach"]
    /// What may stand beside a yes, and is none by itself.
    private static let besideYes = [
        "merci", "s il te plait", "stp", "please", "thanks", "thank you", "por favor", "gracias", "bitte", "danke", "talaria", "bon",
        "alors", "c est bon", "c est parfait", "parfait", "ca me va", "maintenant", "tout de suite", "perfect", "looks good", "sounds good",
        "that s fine", "that s right", "now", "perfecto", "esta bien", "ahora", "ya", "perfekt", "passt", "in ordnung", "jetzt", "le", "la",
        "les", "l", "y", "it", "that", "the", "lo", "el", "es", "das", "den", "die", "fichier", "file", "datei", "archivo", "mail",
        "message"]
    /// « Supprime-le » is a yes to a deletion only, « paie-le » to a payment, « autorise-le » to an access, « envoie-le » to a send. The bare verb is in the
    /// question itself: heard alone, it may be the voice's.
    private static let deleteYes = [
        "supprime le", "supprime la", "supprime les", "efface le", "efface la", "efface les", "delete it", "delete them", "borralo",
        "borrala", "eliminalo", "eliminala", "losch es", "losche es"]
    private static let besideDelete = [
        "supprime", "supprimer", "efface", "effacer", "delete", "erase", "remove", "borra", "borrar", "borrarlo", "elimina", "eliminar",
        "eliminarlo", "losch", "losche", "loschen"]
    private static let payYes = [
        "paie le", "paie la", "paye le", "paye la", "pay it", "pagalo", "bezahl es", "bezahle es"]
    private static let besidePay = [
        "paie", "paye", "payer", "achete", "acheter", "pay", "buy", "paga", "pagar", "pagarlo", "compra", "comprar", "bezahl", "bezahle",
        "bezahlen", "kauf", "kaufe", "kaufen"]
    private static let allowYes = [
        "autorise le", "autorise la", "autorise les", "allow it", "allow them", "permitelo", "permitela", "autorizalo", "autorizala",
        "erlaub es", "erlaube es"]
    private static let besideAllow = [
        "autorise", "autoriser", "allow", "authorize", "permite", "permitir", "permitirlo", "autoriza", "autorizar", "autorizarlo", "erlaub",
        "erlaube", "erlauben", "zulassen"]
    private static let sendYes = [
        "envoie le", "envoie la", "envoie les", "envoie lui", "envoie leur", "envoie ca", "publie le", "publie la", "publie les",
        "publie ca", "poste le", "poste la", "send it", "send them", "send that", "post it", "post that", "publish it", "envialo",
        "enviala", "enviaselo", "mandalo", "mandaselo", "publicalo", "publicala", "schick es", "schick es ab", "schicke es",
        "schicke es ab", "schick ab", "schicke ab", "ab damit", "sende es"]
    private static let besideSend = [
        "envoie", "envoyer", "lui", "leur", "publie", "publier", "send", "to him", "to her", "to them", "post", "publish", "envia", "enviar",
        "enviarlo", "manda", "mandar", "publica", "publicar", "publicarlo", "schick", "schicke", "schicken", "abschicken", "ihm", "ihr",
        "ihnen", "sende", "senden", "veroffentlichen"]
    /// The verbs of each kind of question.
    private static let kinds: [String: (yes: [String], beside: [String])] = [
        "delete": (deleteYes, besideDelete), "pay": (payYes, besidePay), "allow": (allowYes, besideAllow), "send": (sendYes, besideSend)]
    private static func verbs(_ kind: String) -> (yes: [String], beside: [String]) { kinds[kind] ?? ([], []) }

    /// The words without these phrases, the longest first; nil when none was there. « Si » is a yes in Spanish only.
    private static func without(_ text: String, _ phrases: [String], _ language: String) -> String? {
        var left = " \(text) ", found = false
        for phrase in phrases.sorted(by: { $0.count > $1.count }) where phrase != "si" || language == "es" {
            while let place = left.range(of: " \(phrase) ") { left.replaceSubrange(place, with: " | "); found = true }
        }
        return found ? left : nil
    }

    /// Nothing in these words but those phrases and the question's own words.
    private static func onlyThese(_ text: String, _ phrases: [String], _ question: String, _ language: String) -> Bool {
        let about = Set(Snapper.normalize(question).split(separator: " "))
        return (without(text, phrases, language) ?? text).split(separator: " ").allSatisfy { $0 == "|" || about.contains($0) }
    }

    /// They speak of paying when the question is about deleting, or of any other kind than its own. Not of sending: a transfer is sent too.
    private static func speaksOfTheOther(_ words: String, _ kind: String, _ language: String) -> Bool {
        kinds[kind] != nil && without(Snapper.normalize(words), kinds.filter { $0.key != kind && $0.key != "send" }.flatMap { $0.value.yes + $0.value.beside }, language) != nil
    }

    /// A real yes to `question`, about a payment (`kind` "pay"), a deletion ("delete"), an access ("allow") or a send ("send"): short and whole, nothing else in it but a
    /// politeness, a hum, the question's own words or, to a send, who the question said gets it (`who`).
    static func isYes(_ words: String, to question: String = "", kind: String = "", naming who: String = "", language: String = Language.code) -> Bool {
        let (yes, beside) = verbs(kind)
        // « Oui, mais… » is not said to the end, even when the question has a « mais » of its own.
        guard afterYesBut(words, to: question, kind: kind, naming: who, language: language) == nil, !isRefusal(words), !Activity.isQuestion(words), !speaksOfTheOther(words, kind, language),
              let rest = without(Snapper.normalize(words), yeses + yes, language) else { return false }
        return onlyThese(rest.trimmingCharacters(in: .whitespaces), besideYes + hesitations + beside + naming(who), question, language)
    }

    /// « À Paul », « to Paul Martin »: a yes may say again who gets it, by that name.
    private static func naming(_ who: String) -> [String] {
        let name = Snapper.normalize(who)
        return name.isEmpty ? [] : ([name] + name.split(separator: " ").map(String.init)).flatMap { [$0, "a \($0)", "to \($0)", "an \($0)"] }
    }

    /// « Euh », « du coup »: not even a word about it.
    static func isHum(_ words: String) -> Bool { onlyThese(Snapper.normalize(words), hesitations + mumbles + ["bon", "alors", "so", "well"], "", "") }

    /// One of those is somewhere in the sentence: said by the voice, the microphone could take it for the user's.
    static func holdsYes(_ text: String, language: String = Language.code) -> Bool { without(Snapper.normalize(text), yeses + kinds.values.flatMap(\.yes), language) != nil }

    /// « Oui, et envoie-le à Paul »: a yes with something else behind it. Not one, and not a no either.
    static func opensWithYes(_ words: String, language: String = Language.code) -> Bool {
        let text = Snapper.normalize(words) + " "
        return !isRefusal(words) && yeses.contains { ($0 != "si" || language == "es") && text.hasPrefix($0 + " ") }
    }

    /// Neither a yes nor anything else to do: a question on screen stays there. Its own verb alone (« supprime ») is one of those. Over a
    /// send, « Oui, mardi » is not: it corrects what leaves.
    static func leavesQuestion(_ words: String, to question: String = "", kind: String = "", naming who: String = "", language: String = Language.code) -> Bool {
        if isRefusal(words) || speaksOfTheOther(words, kind, language) { return false }
        let (yes, beside) = verbs(kind)
        return isFiller(words) || kind != "send" && opensWithYes(words, language: language)
            || onlyThese(Snapper.normalize(words), yeses + yes + besideYes + hesitations + beside + naming(who) + mumbles, question, language)
    }

    /// « Stop », « arrête l'agent »: what runs in the background too. « Annule » and « non » are not one.
    static func stopsAgent(_ words: String) -> Bool {
        let left = Snapper.normalize(words).split(separator: " ").map(String.init).filter { !agentWords.contains($0) }
        return parse(left.joined(separator: " ")) == .stop && left.contains { stopWords.contains($0) && !undo.contains($0) }
    }

    /// "Non, stop, arrête", "bon stop", "stop stop": a few words that are all a stop or filler, one of them a stop.
    /// Four words at most and never "pas", so "n'arrête pas de défiler" still goes to the brain.
    static func isShortStop(_ text: String) -> Bool {
        let words = text.split(separator: " ").map(String.init)
        guard !words.isEmpty, words.count <= 4 else { return false }
        return words.contains(where: stopWords.contains) && words.allSatisfy { stopWords.contains($0) || stopFiller.contains($0) }
    }

    /// The command in an utterance, or nil when the brain is needed.
    static func parse(_ utterance: String) -> FastCommand? {
        var text = " " + Snapper.normalize(utterance) + " "
        // "Clique sur Talaria": here the name is the target, not the one being spoken to.
        text = text.replacingOccurrences(of: " sur talaria ", with: " sur \(ownName) ")
        for filler in fillers { text = text.replacingOccurrences(of: " \(filler) ", with: " ") }
        text = text.replacingOccurrences(of: ownName, with: "talaria").trimmingCharacters(in: .whitespaces)
        guard !text.isEmpty else { return nil }
        // Two requests in one breath are for the brain.
        for joiner in [" et ", " puis ", " ensuite ", " apres ", " and then ", " then "] where text.contains(joiner) {
            return nil
        }
        if stops.contains(text) || isShortStop(text) { return .stop }
        if ["retour", "reviens en arriere", "retourne en arriere", "page precedente", "precedent", "go back", "back"]
            .contains(text) { return .back }
        if ["page suivante", "avance", "go forward"].contains(text) { return .forward }
        if scrollEnd.contains(text) { return .scroll("down", 100) }
        if scrollTop.contains(text) { return .scroll("up", 100) }
        if scrollDown.contains(text) { return .scroll("down", 10) }
        if scrollUp.contains(text) { return .scroll("up", 10) }
        for entry in keyPhrases where entry.phrases.contains(text) { return .keys(entry.keys, entry.what) }
        if text.range(of: toldNotTo, options: .regularExpression) != nil { return nil }
        if let name = rest(of: text, after: ["ouvre l application", "ouvre l appli", "ouvre l app", "ouvre", "lance",
                                             "demarre", "ouvrir l application", "ouvrir l appli", "ouvrir", "lancer",
                                             "open", "launch"]), name.split(separator: " ").count <= 5 {
            return .open(name)
        }
        if let name = rest(of: text, after: ["clique sur", "clique", "appuie sur", "cliquer sur", "cliquer", "appuyer sur",
                                             "click on", "click", "press"]) {
            return control(name).map { .click($0) }
        }
        return nil
    }

    /// « Plus bas », « en haut », « retour »: commands with no verb. Just after a question of Talaria's, they may be the answer.
    static func mayAnswer(_ utterance: String) -> Bool { bare.contains(strip(" " + Snapper.normalize(utterance) + " ")) }
    private static let bare: Set<String> = ["plus bas", "plus haut", "en bas", "en haut", "tout en bas", "tout en haut", "jusqu en bas", "jusqu en haut", "retour", "precedent", "page precedente", "page suivante",
                                            "back", "entree", "enter", "copie", "copy", "onglet suivant", "onglet precedent", "next tab", "previous tab", "nouvel onglet", "new tab"]

    /// « Lance la musique », « ouvre le mail »: a thing, more than the name of an app.
    static func saysArticle(before name: String, in utterance: String) -> Bool {
        " \(Snapper.normalize(utterance)) ".range(of: " (le|la|les|l|the) \(NSRegularExpression.escapedPattern(for: name)) ", options: .regularExpression) != nil
    }

    /// « Écris à Paul », « dis-lui », « traduis »: what comes next is their text, maybe, whatever it seems to ask (« baisse le son »).
    static func takesText(_ utterance: String) -> Bool {
        let words = strip(" " + Snapper.normalize(utterance) + " ").split(separator: " ").map(String.init)
        return words.first { !["et", "puis", "and", "then", "y", "und", "dann"].contains($0) }.map(givesText.contains) ?? false
    }
    private static let givesText: Set<String> = [
        "ecris", "ecrire", "ecrivez", "dis", "dire", "dites", "reponds", "repondre", "envoie", "envoyer", "note", "noter", "tape", "taper", "ajoute", "ajouter", "traduis", "traduire", "cherche", "chercher", "dicte", "demande", "demander",
        "write", "tell", "say", "reply", "answer", "send", "type", "add", "translate", "search", "ask", "text",
        "escribe", "escribir", "escribele", "di", "dile", "decir", "responde", "responder", "envia", "enviar", "manda", "mandale", "anota", "traduce", "busca", "pregunta", "preguntale",
        "schreib", "schreibe", "schreiben", "sag", "sage", "sagen", "antworte", "antworten", "schick", "schicke", "schicken", "sende", "notiere", "tippe", "ubersetze", "such", "suche", "frag", "frage"]

    /// « Clique pas sur Envoyer », « ouvre plus Safari »: told not to. « Clique sur Ne pas enregistrer » names a button.
    private static let toldNotTo = "^(ouvre|lance|demarre|clique|appuie) (surtout|pas|jamais|plus|rien)( |$)"
    /// Said after the name, the user is changing their mind: « Ouvre Notes, non, plutôt Safari ».
    /// « Messages non lus » and « Mot de passe oublié » are names.
    private static let secondThoughts = " (non(?! lue?s?\\b)|no|nein|never|plutot|instead|lieber|mejor|attends|attend|attendez|wait"
        + "|warte|espera|pardon|sorry|enfin|finalement|actually|laisse|annule|arrete|stop|cancel|oups|oops|attention|oublie ca"
        + "|en fait|je veux dire|un instant|i mean|or rather|hold on|forget it)\\b"

    private static let ownName = "\u{1}"

    /// The control's name without where it is ("reglages dans cette fenetre la" → "reglages"); nil when only a
    /// place or a "that one" is left: the brain has to look.
    private static func control(_ said: String) -> String? {
        let place = "(^| )(((dans|sur) (cette|cet|ce|la|le|l|ma|mon) ?(page|fenetre|ecran|application|appli|app)( (la|ci))?)"
            + "|(on|in) (this|the) (page|window|screen|app)|ici|la bas|here)$"
        var name = said
        while let found = name.range(of: place, options: .regularExpression) {
            name = String(name[..<found.lowerBound]).trimmingCharacters(in: .whitespaces)
        }
        if said.range(of: "^(cette|cet|ce|la|le|l|ma|mon) ?(page|fenetre|ecran|application|appli|app)( (la|ci))?$", options: .regularExpression) != nil { return nil }
        let vague: Set<String> = ["", "la", "ca", "cela", "celui", "celle", "celui la", "celle la", "celui ci", "celle ci",
                                  "dessus", "this", "that", "it"]
        return vague.contains(name) || name.split(separator: " ").count > 5 ? nil : name
    }

    private static let imperatives: Set<String> = [
        "ouvre", "ferme", "quitte", "clique", "double", "appuie", "tape", "ecris", "saisis", "entre", "va", "vas",
        "cherche", "recherche", "trouve", "mets", "met", "selectionne", "coche", "decoche", "lance", "demarre",
        "affiche", "montre", "cree", "ajoute", "supprime", "efface", "envoie", "reponds", "transfere", "copie",
        "colle", "defile", "descends", "remonte", "monte", "calcule", "remplis", "change", "passe", "active",
        "desactive", "joue", "agrandis", "reduis", "deplace", "glisse", "renomme", "telecharge", "enregistre",
        "imprime", "lis", "traduis", "resume", "programme", "planifie", "valide", "zoome", "retourne",
        "ouvrir", "fermer", "quitter", "cliquer", "appuyer", "taper", "ecrire", "saisir", "aller", "chercher",
        "rechercher", "trouver", "mettre", "selectionner", "cocher", "lancer", "afficher", "montrer", "creer",
        "ajouter", "supprimer", "effacer", "envoyer", "repondre", "copier", "coller", "defiler", "descendre",
        "remonter", "calculer", "remplir", "changer", "activer", "desactiver", "jouer", "enregistrer", "imprimer",
        "valider", "zoomer", "renommer", "telecharger", "deplacer", "agrandir", "reduire",
        "reviens", "redemarre", "eteins", "allume", "baisse", "augmente", "coupe", "remets", "partage",
        "open", "close", "click", "type", "write", "go", "search", "find", "show", "create", "add", "delete", "send",
        "scroll", "select", "press", "play", "save", "print",
        "regarde", "regarder", "note", "noter", "trie", "look", "check", "read",
    ]

    /// True when the utterance reads as an order to act on the Mac ("ouvre…", "clique…", "et calcule…"):
    /// such a request may start before the voice confirms it; anything else waits for the voice.
    /// After « tu peux / est-ce que tu pourrais… » the verb comes in the infinitive: « …aller sur Aside ».
    private static let infinitives: Set<String> = [
        "aller", "ouvrir", "fermer", "quitter", "cliquer", "appuyer", "taper", "ecrire", "saisir", "entrer", "chercher",
        "rechercher", "trouver", "mettre", "selectionner", "cocher", "decocher", "lancer", "demarrer", "afficher", "montrer",
        "creer", "ajouter", "supprimer", "effacer", "envoyer", "repondre", "transferer", "copier", "coller", "descendre",
        "remonter", "defiler", "revenir", "retourner", "passer", "activer", "desactiver", "agrandir", "reduire", "zoomer",
        "regarder", "lire", "calculer", "traduire", "resumer", "programmer", "planifier", "noter", "trier", "arreter",
        "jouer", "enregistrer", "imprimer", "valider", "renommer", "telecharger", "deplacer", "remplir", "changer",
    ]
    private static let modals = ["est ce que tu peux", "est ce que tu pourrais", "tu peux", "tu pourrais", "peux tu",
                                 "pourrais tu", "can you", "could you"]

    static func isImperative(_ utterance: String) -> Bool {
        var text = " " + Snapper.normalize(utterance) + " "
        let polite = modals.contains { text.contains(" \($0) ") }
        for filler in fillers { text = text.replacingOccurrences(of: " \(filler) ", with: " ") }
        var words = text.split(separator: " ").map(String.init)
        while let first = words.first, ["et", "puis", "ensuite", "alors", "maintenant", "and", "then"].contains(first) {
            words.removeFirst()
        }
        guard let first = words.first else { return false }
        return imperatives.contains(first) || (polite && infinitives.contains(first)) || parse(utterance) != nil
    }

    private static let corrections = ["non", "no", "pas ca", "plutot", "laisse tomber", "annule", "arrete", "attends",
                                      "c est pas ca", "pas celui", "pas celle", "cancel", "instead", "wait"]

    /// Words said while a task runs that change it: a stop, a correction (« non, plutôt… »), an order, anything new.
    /// A filler, a question about the task (« t'en es où ? ») or a sentence left hanging leaves it running.
    /// A question is answered once the task is done: the brain hears it as a note. An order said as a question
    /// (« tu peux ouvrir Notes ? », « tu peux arrêter ? ») is an order.
    static func redirects(_ utterance: String) -> Bool {
        if parse(utterance) == .stop { return true }
        if isAboutTask(utterance) { return false }   // « tu peux me dire où t'en es ? »
        if isImperative(utterance) { return true }
        let text = strip(" " + Snapper.normalize(utterance) + " ")
        if corrections.contains(where: { text == $0 || text.hasPrefix($0 + " ") }) { return true }
        return !(isFiller(utterance) || isQuestion(utterance) || looksUnfinished(utterance))
    }

    /// « T'en es où ? », « ça avance ? », « c'est long »: how the running task goes, whatever words surround it.
    static func isAboutTask(_ utterance: String) -> Bool {
        let text = " " + Snapper.normalize(utterance) + " "
        return [" t en es ", " tu en es ", " ca avance ", " c est long ", " t attends ", " tu attends ", " how long ",
                " are you done ", " what are you doing "].contains { text.contains($0) }
    }

    /// A question (« quelle heure est-il ? », « pourquoi tu fais ça ? »), orders aside: it leaves the task running.
    static func isQuestion(_ utterance: String) -> Bool {
        if utterance.trimmingCharacters(in: .whitespacesAndNewlines).hasSuffix("?") || isAboutTask(utterance) { return true }
        let text = " " + Snapper.normalize(utterance) + " "
        return [" quoi ", " pourquoi ", " what are you "].contains { text.contains($0) }
    }

    private static let mumbles = ["ben", "bah", "bref", "enfin", "voila"]

    /// Nothing but fillers or a reaction (« du coup », « euh », « bon ben »).
    static func isFiller(_ utterance: String) -> Bool {
        let text = strip(" " + Snapper.normalize(utterance) + " ")
        return text.isEmpty || isAcknowledgement(text) || mumbles.contains(text)
    }

    /// A sentence the user has not finished ("ouvre la…", "clique sur…", "et puis"): worth waiting a bit more.
    static func looksUnfinished(_ utterance: String) -> Bool {
        let words = Snapper.normalize(utterance).split(separator: " ").map(String.init)
        guard let last = words.last else { return false }
        if isOpenerOnly(utterance) { return true }
        let hanging: Set<String> = ["la", "le", "les", "l", "un", "une", "de", "du", "des", "sur", "a", "au", "aux", "mon",
                                    "ma", "mes", "ce", "cet", "cette", "et", "puis", "dans", "avec", "pour", "que", "qui",
                                    "en", "vers", "the", "and", "to", "on", "in",
                                    "tu", "je", "vous", "peux", "pourrais", "veux", "voudrais"]  // "Est-ce que tu…"
        if hanging.contains(last) { return true }
        // "Est-ce que tu peux aller…": a verb and nothing after it, polite words aside.
        let asked = strip(" " + words.joined(separator: " ") + " ").split(separator: " ").map(String.init)
        return asked.count == 1 && imperatives.contains(asked[0]) && !["valide", "valider"].contains(asked[0]) && parse(utterance) == nil
    }

    /// The words without what the transcription says of noises ("[lip smack] Ouvre Notes"), even cut in the middle.
    static func cleaned(_ utterance: String) -> String {
        utterance.replacingOccurrences(of: "\\[[^\\]]*(\\]|$)", with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// What follows one of the verbs, without articles; nil when no verb starts the text.
    private static func rest(of text: String, after verbs: [String]) -> String? {
        for verb in verbs where text.hasPrefix(verb + " ") {
            var name = String(text.dropFirst(verb.count + 1))
            for article in ["le bouton ", "le lien ", "l onglet ", "le menu ", "l application ", "l appli ", "l app ",
                            "la ", "le ", "les ", "l ", "un ", "une ", "the "] where name.hasPrefix(article) {
                name = String(name.dropFirst(article.count))
                break
            }
            name = name.trimmingCharacters(in: .whitespaces)
            // A sentence cut short ("ouvre la…") is not a name.
            let unfinished: Set<String> = ["la", "le", "les", "l", "un", "une", "de", "du", "des", "sur", "a", "au", "aux",
                                           "mon", "ma", "mes", "ton", "ta", "tes", "ce", "cet", "cette", "the"]
            if unfinished.contains(name) || name.count < 2 { return nil }
            if name.range(of: secondThoughts, options: .regularExpression) != nil { return nil }
            return name.split(separator: " ").count > 8 ? nil : name
        }
        return nil
    }
}

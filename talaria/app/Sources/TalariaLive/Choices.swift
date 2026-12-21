import AppKit

/// Several things fit a request (two places with that name, apps that can do it): the brain asks which, and they
/// are shown numbered under its question. The user answers « le deuxième », by name, or with a click.
struct Choice: Identifiable, Equatable {
    let id: Int          // its number, from 1
    let title: String
    let detail: String
    let icon: CGImage?

    static func == (a: Choice, b: Choice) -> Bool { a.id == b.id && a.title == b.title && a.detail == b.detail }
}

enum Choices {
    /// The brain's choices, with the icon of each app it names (when that app is installed).
    static func make(_ raw: [[String: Any]]) -> [Choice] {
        var out: [Choice] = []
        for item in raw.prefix(6) {
            let title = (item["title"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard !title.isEmpty else { continue }
            let detail = (item["detail"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            var icon: CGImage?
            if let app = item["app"] as? String, !app.isEmpty, let found = AppFinder.find(app).0 {
                icon = bitmap(NSWorkspace.shared.icon(forFile: found.url.path))
            } else if let found = installedApp(named: title) {  // the brain often leaves `app` out: « Freeform » is the app
                icon = bitmap(NSWorkspace.shared.icon(forFile: found.path))
            }
            out.append(Choice(id: out.count + 1, title: title, detail: detail, icon: icon))
        }
        return out.count >= 2 ? out : []
    }

    /// An installed app whose name is exactly this title, nothing looser: « Le Mont-Saint-Michel » is no app.
    private static func installedApp(named title: String) -> URL? {
        let wanted = Snapper.normalize(title)
        guard !wanted.isEmpty else { return nil }
        return AppFinder.installed().first { Snapper.normalize($0.0) == wanted }?.1
    }

    /// The app's icon as one plain picture (the system's has many sizes, which a captured image of the capsule draws faded).
    private static func bitmap(_ image: NSImage) -> CGImage? {
        var rect = NSRect(x: 0, y: 0, width: 96, height: 96)
        return image.cgImage(forProposedRect: &rect, context: nil, hints: nil)
    }

    /// A few short choices read best as cards above the capsule; more, or longer, as a list inside it.
    static func cards(_ choices: [Choice]) -> Bool {
        choices.count <= 3 && choices.allSatisfy { $0.title.count <= 30 && $0.detail.count <= (choices.count == 3 ? 56 : 80) }
    }

    // MARK: Answering out loud

    private static func words(_ text: String) -> [String] {
        let folded = text.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: nil).lowercased()
        return folded.replacingOccurrences(of: "[^a-z0-9]+", with: " ", options: .regularExpression)
            .split(separator: " ").map(String.init)
    }

    /// « deuxième », « second », « segunda », « zweite »… : the place it names (0 for « le dernier »).
    private static let ordinals: [String: Int] = {
        var table: [String: Int] = [:]
        let rows: [(Int, [String])] = [
            (1, ["premier", "premiere", "1er", "1ere", "first", "primero", "primera", "primer", "erste", "ersten", "erster", "erstes"]),
            (2, ["deuxieme", "second", "seconde", "2e", "2eme", "segundo", "segunda", "zweite", "zweiten", "zweiter", "zweites"]),
            (3, ["troisieme", "3e", "3eme", "third", "tercero", "tercera", "tercer", "dritte", "dritten", "dritter", "drittes"]),
            (4, ["quatrieme", "4e", "4eme", "fourth", "cuarto", "cuarta", "vierte", "vierten", "vierter"]),
            (5, ["cinquieme", "5e", "5eme", "fifth", "quinto", "quinta", "funfte", "funften", "funfter"]),
            (6, ["sixieme", "6e", "6eme", "sixth", "sexto", "sexta", "sechste", "sechsten", "sechster"]),
            (0, ["dernier", "derniere", "last", "ultimo", "ultima", "letzte", "letzten", "letzter"]),
        ]
        for (n, names) in rows { names.forEach { table[$0] = n } }
        return table
    }()

    /// « deux », « 2 », « number two »: a number said alone, weaker than an ordinal. Never « un » or « one », which
    /// are articles far more often (« prends-en un », « the second one »).
    private static let numbers: [String: Int] = {
        var table: [String: Int] = [:]
        let rows: [(Int, [String])] = [
            (1, ["1", "eins"]), (2, ["2", "deux", "two", "dos", "zwei"]), (3, ["3", "trois", "three", "tres", "drei"]),
            (4, ["4", "quatre", "four", "cuatro", "vier"]), (5, ["5", "cinq", "five", "cinco", "funf"]), (6, ["6", "six", "seis", "sechs"]),
        ]
        for (n, names) in rows { names.forEach { table[$0] = n } }
        return table
    }()

    /// Words that say nothing of which one: « le », « celui », « numéro », « s'il te plaît »…
    private static let filler: Set<String> = [
        "le", "la", "l", "du", "de", "d", "celui", "celle", "ci", "numero", "choix", "option", "plutot", "alors", "euh", "ok",
        "oui", "prends", "choisis", "ouvre", "mets", "va", "pour", "stp", "svp", "s", "il", "te", "vous", "plait", "merci", "en",
        "the", "one", "number", "take", "pick", "open", "please", "ok", "yes", "that",
        "el", "lo", "opcion", "toma", "elige", "abre", "por", "favor", "si",
        "der", "die", "das", "den", "dem", "nummer", "nimm", "offne", "bitte", "ja",
    ]
    /// « second » is also a moment (« une seconde », « wait a second »): a place only after « le », « la », « the ».
    private static let articles: Set<String> = ["le", "la", "l", "the", "el", "der", "die", "das", "den", "dem"]
    /// Never a pick: a « not » (« pas Freeform »), more than one (« les deux », « both »), a hesitation between two
    /// (« le Mont ou Brasparts ? »).
    private static let never: Set<String> = [
        "pas", "non", "ni", "not", "no", "nicht", "kein", "keine", "ninguno", "nunca", "jamais", "never", "sauf", "except",
        "les", "los", "las", "both", "beide", "beiden", "ambos", "ambas", "tous", "toutes", "all", "alle", "todos", "todas",
        "ou", "or", "oder", "o",
    ]

    /// The choice the user's words pick, from 1; nil unless they clearly name one and say nothing else: an action
    /// starts on it at once, so « ferme la dernière fenêtre » or « une seconde » must never count.
    static func pick(_ said: String, among choices: [Choice]) -> Int? {
        guard !choices.isEmpty else { return nil }
        let heard = words(said)
        guard !heard.isEmpty, heard.count <= 7, heard.allSatisfy({ !never.contains($0) }) else { return nil }
        let place: (Int) -> Int? = { n in
            let index = n == 0 ? choices.count : n
            return (1...choices.count).contains(index) ? index : nil
        }
        let own = { (choice: Choice) in Set(words(choice.title + " " + choice.detail)) }
        // What is left once the words that say nothing are gone; it must all belong to the one picked.
        func fits(_ index: Int, besides used: [String]) -> Bool {
            let rest = heard.filter { !filler.contains($0) && !used.contains($0) }
            return rest.allSatisfy(own(choices[index - 1]).contains)
        }
        // « la deuxième », « ouvre la troisième s'il te plaît », « the second one », « le deuxième Mont-Saint-Michel »
        var places: [(Int, String)] = []
        for (i, word) in heard.enumerated() {
            guard let n = ordinals[word] else { continue }
            if word.hasPrefix("second"), i == 0 || !articles.contains(heard[i - 1]) { continue }
            places.append((n, word))
        }
        if !places.isEmpty {
            guard Set(places.map(\.0)).count == 1, let index = place(places[0].0), fits(index, besides: places.map(\.1)) else { return nil }
            return index
        }
        // « deux », « numéro 2 », « number two »
        let rest = heard.filter { !filler.contains($0) }
        if rest.count == 1, let n = numbers[rest[0]] { return place(n) }
        // « Freeform », « ouvre Blender », « celui du Finistère », « Brasparts »: words of one choice only
        guard !rest.isEmpty else { return nil }
        let exact = choices.filter { words($0.title).filter { !filler.contains($0) } == rest }  // its whole title
        if exact.count == 1 { return exact[0].id }
        let matching = choices.filter { choice in rest.allSatisfy(own(choice).contains) }
        return matching.count == 1 ? matching[0].id : nil
    }

    /// « Aucun », « aucun des deux », « laisse tomber », « none of them »: the user wants none of the choices.
    /// The whole sentence, not a part of it: « aucune idée » or « aucun autre que le deuxième » are not that.
    static func isNone(_ said: String) -> Bool {
        let around: Set<String> = ["des", "deux", "de", "ceux", "celles", "ci", "la", "non", "merci", "alors", "bon", "euh", "ok",
                                   "of", "them", "no", "thanks", "los", "las", "dos", "davon", "nein", "danke", "gracias"]
        let core = words(said).filter { !around.contains($0) }.joined(separator: " ")
        return ["aucun", "aucune", "ni l un ni l autre", "laisse tomber", "none", "neither", "never mind", "nevermind",
                "forget it", "ninguno", "ninguna", "dejalo", "da igual", "keins", "keiner", "keine", "vergiss es"].contains(core)
    }
}

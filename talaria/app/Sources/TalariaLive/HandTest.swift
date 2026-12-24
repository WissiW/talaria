import AppKit
import ApplicationServices

/// `--selftest --hand`: the hand that acts behind (Hand.swift). First on an invented page, with an invented clock.
extension SelfTest {
    /// A page as a covered one is: what is read of it follows only when it is aimed at, or nudged.
    final class FakePaper: Paper {
        struct Held { var text = "", lit = true, there = true }
        let site = "essai.example", name = "Page"
        var places: [Place], front = false
        var real: [Int: Held], told: [Int: Held] = [:]
        var calls: [String] = [] { didSet { during(calls.last ?? "") } }
        var sent: [String] = [], typed = 0
        var time = 0.0, tabGiven = 0, givenAt = 0.0, keyboard: Int?
        // What goes wrong, or happens meanwhile.
        var why: () -> Hand.Why? = { nil }, shows: Hand.Why?
        var hears: (Int) -> Bool = { _ in true }     // its window has the keyboard
        var arrives: (String) -> String = { $0 }     // what comes of a text that is typed
        var pressed: (FakePaper, Int) -> Void = { paper, place in paper.publish(place) }
        var comes: [Place] = []                      // what a press makes appear, in this order
        var during: (String) -> Void = { _ in }      // while this is asked, before the answer
        var takes = true, flight = 0.0, landed = false   // its app takes the keyboard; how long a text is on its way, and whether it is already the page's
        var says: (FakePaper) -> Bool = { _ in true }   // its controls say that they can be pressed
        var asked: [(on: Bool, at: Double)] = [], strayed = ""   // for all it can say; and what fell where they are
        private var asks = 0, late: [(at: Double, do: () -> Void)] = []

        init(_ places: [Place], _ held: [Int: Held] = [:]) {
            self.places = places
            real = Dictionary(uniqueKeysWithValues: places.map { ($0.id, held[$0.id] ?? Held(text: $0.kind == .tick ? "off" : "", lit: $0.box == nil)) })
            told = real
        }
        var clock: Hand.Clock { Hand.Clock(now: { self.time }, sleep: { self.sleep($0) }) }
        private func sleep(_ seconds: Double) {
            time += seconds
            let due = late.filter { $0.at <= time }
            late.removeAll { $0.at <= time }
            due.forEach { $0.do() }
        }
        func sleepMore(_ seconds: Double) { time += seconds }
        func after(_ seconds: Double, _ work: @escaping () -> Void) { late.append((time + seconds, work)) }
        /// The page takes the text away, and its button goes off.
        func publish(_ place: Int) {
            guard let box = places.first(where: { $0.id == place })?.box else { real[place]?.there = false; return }
            sent.append(real[box]?.text ?? "")
            real[box]?.text = ""; real[place]?.lit = false
        }
        /// The calls that count, without those that are made again.
        var course: [String] { calls.filter { !["has", "text", "lit", "aim", "nudge", "filled", "gone", "pressable"].contains($0) }.reduce(into: []) { if $0.last != $1 { $0.append($1) } } }
        /// No read since the last text or press that an aim, or a nudge, did not come before.
        var readsFresh: Bool {
            var fresh = false
            for call in calls {
                if ["aim", "nudge"].contains(call) { fresh = true }
                if ["type", "press"].contains(call) { fresh = false }
                if ["has", "text", "lit", "filled", "gone"].contains(call), !fresh { return false }
            }
            return true
        }
        var presses: Int { calls.filter { $0 == "press" }.count }

        func stop() -> Hand.Why? { calls.append("stop"); return why() }
        func show() -> Hand.Why? { calls.append("show"); return shows }
        func aim(_ place: Int) { calls.append("aim"); if hears(place) { keyboard = place }; told = real }
        func nudge(_ place: Int) { calls.append("nudge"); if places.contains(where: { $0.id == place }) { told = real } }   // by one it knows
        func has(_ place: Int) -> Bool { calls.append("has"); asks += 1; return keyboard == place && hears(asks) }
        func text(_ place: Int) -> String? { calls.append("text"); return told[place].flatMap { $0.there ? $0.text : nil } }
        func gone(_ place: Int) -> Bool { calls.append("gone"); return told[place]?.there != true && why() == nil }
        func filled() -> Set<Int> { calls.append("filled"); return Set(places.filter { $0.kind == .box && !Hand.same(told[$0.id]?.text ?? "", "") }.map(\.id)) }
        func type(_ text: String) -> Bool {
            calls.append("type")
            guard takes else { return false }
            typed += text.count
            let box = landed ? keyboard : nil
            flight > 0 ? after(flight) { self.land(text, box) } : land(text)
            return true
        }
        private func land(_ text: String, _ box: Int? = nil) {
            guard let keyboard = box ?? keyboard else { strayed += text; return }
            let now = (real[keyboard]?.text ?? "") + arrives(text)
            real[keyboard]?.text = now
            for button in places + comes where button.box == keyboard { real[button.id]?.lit = !now.isEmpty }
        }
        func lit(_ place: Int) -> Bool { calls.append("lit"); return told[place].map { $0.there && $0.lit } ?? false }
        func pressable(_ place: Int) -> Bool { calls.append("pressable"); return says(self) }
        func full(_ on: Bool) { calls.append("full"); asked.append((on, time)) }
        func press(_ place: Int) {
            calls.append("press")
            if let tick = places.first(where: { $0.id == place }), tick.kind == .tick {
                let was = real[place]?.text
                real[place]?.text = was == "on" ? "off" : "on"
            } else { pressed(self, place) }
        }
        func find(_ place: Place) -> Bool {
            calls.append("find")
            guard comes.filter({ $0.kind == place.kind && $0.name == place.name && told[$0.id] != nil }).count == 1 else { return false }
            if !places.contains(place) { places.append(place) }
            return true
        }
        func giveBack() { calls.append("giveBack"); tabGiven += 1; givenAt = time; keyboard = nil }
    }

    /// Its box and that box's button, a form, a box to tick, a button alone, another « Publier » that is not the box's.
    static let desk: [Place] = [
        Place(id: 0, kind: .button, name: "Publier"), Place(id: 1, kind: .box, name: "Commentaire"), Place(id: 2, kind: .button, name: "Publier", box: 1),
        Place(id: 3, kind: .button, name: "Archiver"), Place(id: 4, kind: .button, name: "Ajouter une note"), Place(id: 5, kind: .box, name: "Nom"),
        Place(id: 6, kind: .box, name: "Ville"), Place(id: 7, kind: .tick, name: "Garder une copie"), Place(id: 8, kind: .button, name: "Enregistrer"),
        Place(id: 9, kind: .button, name: "Envoyer"),
    ]

    static func handSteps() {
        // A few words of the plugin's own rules, as it sends them: without them the hand asks before any button.
        let rules: [String: Any] = ["risky": [String](), "consent": ["sends": "^envoyer$", "accepts": "^(?:j )?accepte", "allows": "^autoriser\\b"]]
        Settings.shared.applyGuard(rules)
        line("")
        line("La main derrière (page et horloge inventées)")
        let words = "Dix minutes, pas d'écran, et chacun repart tranquille.", box = desk[1], send = desk[2], note = Place(id: 50, kind: .box, name: "Note")
        let publish: [Step] = [.write(words, box), .press(send)]
        /// Agreed to as it is shown, unless said otherwise.
        func go(_ steps: [Step], _ paper: FakePaper, agreed: [Step]? = nil, touched: @escaping (TimeInterval) -> Bool = { _ in false }, stopped: @escaping () -> Bool = { false }) -> Hand.Outcome {
            Hand.act(steps, agreed: agreed ?? steps, on: paper, touched: touched, stopped: stopped, clock: paper.clock)
        }
        func paper(_ held: [Int: FakePaper.Held] = [:], _ change: (FakePaper) -> Void = { _ in }) -> FakePaper { let paper = FakePaper(desk, held); change(paper); return paper }

        // 1. The good road, on a covered page.
        let good = paper(), traces = Box<[String]>([]), traced = Trace.testSink
        Trace.testSink = { traces.value.append($0) }
        let sent = go(publish, good)
        Trace.testSink = traced
        check("Écrire puis publier : une frappe, un appui, dans l'ordre", sent == .done && good.sent == [words]
                && good.course == ["stop", "show", "stop", "type", "stop", "press", "giveBack"], "\(sent), \(good.course.joined(separator: " "))")
        check("Page couverte : aucune lecture ne compte sans avoir visé de nouveau", good.readsFresh && good.calls.contains("has") && good.calls.contains("lit"), good.calls.joined(separator: " "))
        check("La trace dit les pas et leurs millisecondes, jamais le texte ni un nom", traces.value.count >= 2 && traces.value.allSatisfy { $0.contains("essai.example") && $0.contains(" ms") }
                && !traces.value.joined().contains("minutes, pas") && !traces.value.joined().contains("Commentaire") && !traces.value.joined().contains("Publier"), traces.value.joined(separator: " | "))

        // 2. Nothing is typed before the box has the keyboard.
        let old = paper { $0.hears = { $0 <= 1 } }, other = paper { $0.hears = { _ in false } }
        let outs = [go(publish, old), go(publish, other)]
        check("Une vieille lecture, ou une autre fenêtre qui a le clavier : zéro lettre", outs == [.not(.away, done: 0), .not(.away, done: 0)] && old.typed + other.typed + old.presses + other.presses == 0
                && old.tabGiven == 1 && other.tabGiven == 1, "\(outs), \(old.typed + other.typed) lettres")
        let mine = paper { $0.front = true }, apart = paper()
        let hands = [go(publish, mine, touched: { _ in true }), go(publish, apart, touched: { _ in true })]
        check("Sa main dans ce navigateur, sans arrêt : zéro lettre au bout de vingt secondes ; dans une autre app : ça continue", hands == [.not(.yours, done: 0), .done] && mine.typed == 0 && mine.course == ["stop"]
                && (20..<21).contains(mine.time), "\(hands), \(mine.typed) lettres, \(mine.time) s")
        // They are typing in the same browser: their letters would go to our page while it is shown.
        var shownAt = [Double](), typing = [FakePaper]()
        for end in [1.0, 3.0] {
            let paper = paper { $0.front = true }, keys = stride(from: 0, through: end, by: 0.2)
            paper.during = { if $0 == "show" { shownAt.append(paper.time - end) } }
            typing.append(paper)
            let out = go(publish, paper, touched: { since in keys.contains { $0 >= since && $0 <= paper.time } }, stopped: { end == 3 && paper.time > 2 })
            check("Elle écrit dans ce navigateur : \(end == 1 ? "sa pause d'une seconde est attendue avant de toucher à quoi que ce soit" : "« stop » pendant cette attente")", out == (end == 1 ? .done : .not(.stopped, done: 0)), "\(out)")
        }
        check("… et rien n'est montré plus tôt", shownAt.count == 1 && (0.9..<1.2).contains(shownAt[0]) && typing[1].typed == 0 && !typing[1].calls.contains("show"), "\(shownAt)")
        let caught = paper { $0.front = true }
        let took = go(publish, caught, touched: { _ in caught.typed > 0 })
        check("Sa main revient après la frappe : pas d'appui", took == .not(.yours, done: 1) && caught.presses == 0 && caught.typed == words.count, "\(took), \(caught.presses) appui")

        // 3. Nothing is pressed when the box does not hold what was agreed to.
        let cases: [(String, Hand.Outcome, FakePaper)] = [
            ("rien n'arrive", .not(.astray, done: 1), paper { $0.arrives = { _ in "" } }),
            ("une lettre change", .not(.mixed, done: 1), paper { $0.arrives = { $0.replacingOccurrences(of: "Dix", with: "Six") } }),
            ("une lettre de plus", .not(.mixed, done: 1), paper { $0.arrives = { $0 + "k" } }),
            ("bouton éteint", .not(.stuck, done: 1), paper { paper in paper.arrives = { text in paper.after(0) { paper.real[2]?.lit = false }; return text } }),
            ("case déjà remplie", .not(.taken, done: 0), paper([1: .init(text: "Un brouillon")])),
            ("page changée", .not(.gone, done: 1), paper { paper in paper.why = { paper.typed > 0 ? .gone : nil } }),
            ("page protégée depuis", .not(.protected, done: 0), paper { paper in paper.why = { paper.calls.contains("show") ? .protected : nil } }),
            ("écran verrouillé avant l'appui", .not(.locked, done: 1), paper { paper in paper.why = { paper.typed > 0 ? .locked : nil } }),
            ("onglet introuvable", .not(.away, done: 0), paper { $0.shows = .away }),
        ]
        for (name, wanted, paper) in cases {
            let out = go(publish, paper)
            check("Aucun appui : \(name)", out == wanted && paper.presses == 0 && paper.tabGiven == 1, "\(out), \(paper.presses) appui, onglet rendu \(paper.tabGiven) fois")
        }
        let shut = paper { $0.why = { .locked } }, before = go(publish, shut)
        check("Verrouillé d'emblée : la page n'est même pas montrée", before == .not(.locked, done: 0) && shut.course == ["stop"], "\(before), \(shut.course.joined(separator: " "))")
        let spaces = paper { $0.arrives = { $0.replacingOccurrences(of: " ", with: "\u{a0}") + "\n" } }, halted = paper()
        let same = go(publish, spaces), halt = go(publish, halted, stopped: { halted.typed > 0 })
        check("Des espaces insécables et une fin de ligne : le même texte", same == .done && Hand.same("e\u{301}te\u{202f}!", "\u{e9}te !\n") && !Hand.same("été", "ete") && !Hand.same("a  b", "a b"), "\(same)")
        let early = paper(), quiet = go(publish, early, stopped: { early.calls.contains("has") })
        check("« Stop » avant la frappe : zéro lettre", quiet == .not(.stopped, done: 0) && early.typed == 0, "\(quiet), \(early.typed) lettres")
        check("« Stop » avant l'appui : rien n'est parti", halt == .not(.stopped, done: 1) && halted.presses == 0 && halted.tabGiven == 1, "\(halt)")

        // Reading a heavy page takes time: the last word is not from before it.
        let alone = [Step.press(desk[3])], copy = [Step.press(desk[7], on: true)]
        let lateLock = [publish, alone].map { steps -> Bool in
            let paper = paper { paper in paper.why = { paper.calls.contains("lit") ? .locked : nil } }, out = go(steps, paper)
            return out == .not(.locked, done: steps.count - 1) && paper.presses == 0 && paper.tabGiven == 1
        }
        let lateStop = [publish, alone].map { steps -> Bool in let paper = paper(); return go(steps, paper, stopped: { paper.calls.contains("lit") }) == .not(.stopped, done: steps.count - 1) && paper.presses == 0 }
        let lateTick = paper(), ticked = go(copy, lateTick, stopped: { lateTick.calls.filter { $0 == "text" }.count > 1 })
        check("Verrouillé, ou « stop », pendant la dernière lecture : pas d'appui", !(lateLock + lateStop).contains(false) && ticked == .not(.stopped, done: 0) && lateTick.presses == 0, "\(lateLock), \(lateStop), \(ticked)")
        let heavy = paper { paper in paper.during = { if $0 == "lit" { paper.sleepMore(2.9) } } }, dull = paper { paper in paper.during = { if $0 == "has" { paper.sleepMore(0.9) } } }
        let tooLate = [go(publish, heavy), go([.write("Léa", desk[5]), .write("Lille", desk[6])], dull)]
        check("Une réponse venue après les trois secondes ne compte plus : ni appui, ni lettre", tooLate == [.not(.away, done: 1), .not(.away, done: 1)] && heavy.presses == 0 && dull.typed == 3, "\(tooLate), \(heavy.presses) appui, \(dull.typed) lettres")
        let blink = paper([7: .init(text: "on")])
        blink.during = { if $0 == "text", blink.calls.filter({ $0 == "text" }).count == 3 { blink.told[7]?.there = false } }
        let hidden = paper { $0.real[7]?.there = false }, kept = [go(copy, blink), go(copy, hidden)]
        check("Une case à cocher qui ne se lit plus n'est pas pressée", kept == [.done, .not(.gone, done: 0)] && blink.presses + hidden.presses == 0, "\(kept), \(blink.presses + hidden.presses) appui")
        let renamed = paper { $0.real[7]?.lit = false }, called = go(copy, renamed)
        check("Une case à cocher qui a changé de nom n'est pas pressée", called == .not(.gone, done: 0) && renamed.presses == 0, "\(called)")
        let swapped = paper(), pair: [Step] = [.write("Léa", desk[5]), .write("Lille", desk[6]), .press(desk[8])]
        swapped.arrives = { text in if text == "Lille" { swapped.real[5]?.text = "Zoé" }; return text }
        let swap = go(pair, swapped)
        check("Le premier texte a changé pendant le deuxième : pas d'appui", swap == .not(.mixed, done: 2) && swapped.presses == 0, "\(swap), \(swapped.presses) appui")

        // What goes with it, and was on the card.
        let along: [Step] = [.read(desk[5], "Léa"), .read(desk[7], "on")] + publish, around: [Int: FakePaper.Held] = [5: .init(text: "Léa"), 7: .init(text: "on")]
        let sentAll = paper(around), undone = paper(around) { paper in paper.arrives = { text in paper.real[7]?.text = "off"; return text } }, bothWays = [go(along, sentAll), go(along, undone)]
        check("Ce qui part avec le texte est relu avant l'appui, et peut rester après", bothWays == [.done, .not(.mixed, done: 3)] && sentAll.sent == [words] && undone.presses == 0, "\(bothWays)")

        // 4. What came of the press: only the page says it, and it is never pressed again.
        let back = paper { $0.pressed = { paper, place in let text = paper.real[1]!.text; paper.publish(place); paper.after(0.5) { paper.real[1]?.text = text } } }
        let deaf = paper { $0.pressed = { _, _ in } }, leaves = paper { $0.pressed = { paper, _ in paper.real[1]?.there = false } }
        let moves = paper { $0.pressed = { paper, _ in paper.real[1]?.there = false; paper.why = { .gone } } }
        let after = [back, deaf, leaves, moves].map { go(publish, $0) }
        check("L'onglet est rendu dès l'appui, sans attendre d'en voir l'effet", deaf.givenAt < 1 && deaf.time > 8, "rendu à \(deaf.givenAt) s, regardé jusqu'à \(deaf.time) s")
        let blinks = paper { $0.pressed = { paper, place in
            let text = paper.real[1]!.text
            paper.publish(place)
            for (at, now) in [(0.5, text), (0.8, ""), (1.2, text)] { paper.after(at) { paper.real[1]?.text = now } }
        } }
        let blinked = go(publish, blinks)
        check("Vide, pleine, vide, pleine : ce n'est pas parti", blinked == .unsure && blinks.presses == 1, "\(blinked)")
        check("Vidée puis remplie, sans effet, case partie, page partie", after == [.unsure, .unsure, .done, .unsure] && [back, deaf, leaves, moves].allSatisfy { $0.presses == 1 && $0.tabGiven == 1 && $0.readsFresh }, "\(after)")
        let slow = paper { $0.hears = { _ in false } }, form = (0..<9).map { Place(id: 100 + $0, kind: .box, name: "Champ \($0)") }, long = FakePaper(form)
        long.arrives = { text in long.sleepMore(0.4); return text }
        let waited = [go([.write("a", box), .press(send)], slow), go(form.map { .write("mot", $0) }, long)]
        check("Trois secondes au plus, puis l'onglet est rendu", waited[1] == .not(.away, done: 6) && long.time < 3.6 && slow.time <= 1.2 && long.tabGiven == 1, "\(waited), \(long.time) s")

        // 5. What leaves, pays, deletes, publishes or gives an access: the very steps they agreed to, or nothing at all.
        let changed: [Step] = [.write(words + " ", box), .press(send)], more = publish + [.press(desk[3])]
        let unasked: [([Step], [Step])] = [(publish, []), (publish, changed), (more, publish), ([.press(desk[9])], []), ([.write("Léa", desk[5]), .press(desk[8])], [])]
        let refused = unasked.map { steps, agreed -> Bool in let paper = paper(); return go(steps, paper, agreed: agreed) == .not(.refused, done: 0) && paper.calls.isEmpty }
        check("Sans le oui sur ces pas exacts, rien n'est touché", !refused.contains(false), "\(refused)")
        let names = ["Envoyer", "Payer 20 €", "Supprimer", "Send", "Löschen", "Comprar", "OK", "Valider", "Continuer", "Autoriser", "J’accepte", ""].map { name -> Bool in
            let paper = FakePaper([Place(id: 0, kind: .button, name: name)])
            return go([.press(paper.places[0])], paper, agreed: []) == .not(.refused, done: 0) && paper.calls.isEmpty
        }
        check("Un bouton seul qui envoie, paie, supprime, accepte ou donne un accès veut son oui", !names.contains(false), "\(names)")
        Settings.shared.testData(Settings.shared.data)
        let unruled = paper(), blind = go(alone, unruled, agreed: [])
        Settings.shared.applyGuard(rules)
        check("Sans les règles de Hermes, tout bouton veut son oui", blind == .not(.refused, done: 0) && unruled.calls.isEmpty, "\(blind)")
        let noted = paper([5: .init(text: "Un brouillon")]), readOnly = go([.read(desk[5], "Un brouillon"), .press(desk[3])], noted, agreed: [])
        check("Lire une case n'est pas avoir le oui de l'envoyer", readOnly == .not(.refused, done: 1) && noted.presses == 0, "\(readOnly)")
        let draft = paper([5: .init(text: "Un brouillon")]), draftYes = paper([5: .init(text: "Un brouillon")]), empty = paper()
        let single = [go([.press(desk[3])], draft, agreed: []), go([.press(desk[9])], draftYes), go([.press(desk[3])], empty, agreed: [])]
        check("Une case remplie que le oui ne montrait pas : aucun bouton, il pourrait l'envoyer", single == [.not(.refused, done: 0), .not(.refused, done: 0), .done]
                && draft.presses + draftYes.presses == 0 && empty.presses == 1, "\(single)")
        let strays: [[Step]] = [[.write(words, box), .press(desk[0])], [.write("Léa", desk[5]), .press(desk[9])], [.press(desk[0])]]
        let wrong = strays.map { steps -> Bool in let paper = paper(); return go(steps, paper) == .not(.refused, done: 0) && paper.calls.isEmpty }
        let keep = paper { $0.pressed = { paper, _ in paper.real[5]?.text = "" } }, saved = go([.write("Léa", desk[5]), .press(desk[8])], keep)
        check("Pour publier, le bouton de cette case et aucun autre ; pour enregistrer, le seul de ce nom", !wrong.contains(false) && saved == .done && keep.presses == 1, "\(wrong), \(saved)")
        let unfit: [[Step]] = [[], [.write("4242 4242 4242 4242", box)], [.write("une ligne\nune autre", box)], [.write("Léa", desk[3])], [.press(box)], [.press(desk[7])], [.write("Léa", note)],
                               [.write(" ", box)], [.wait(Place(id: 60, kind: .box, name: "Nom"))], [.wait(Place(id: 5, kind: .box, name: "Autre"))], [.wait(Place(id: 61, kind: .box, name: ""))],
                               [.press(Place(id: 62, kind: .button, name: "Ouvrir"))], [.read(note, "")], [.read(desk[3], "")]]
        let turned = unfit.map { steps -> Bool in let paper = paper(); return go(steps, paper) == .not(.refused, done: 0) && paper.calls.isEmpty }
        check("Une carte, un retour à la ligne, une case qui n'est pas là : rien n'est touché", !turned.contains(false), "\(turned)")

        // 6. Everything else it does.
        let fields = paper(), filled = go([.write("Léa", desk[5]), .write("Lille", desk[6]), .press(desk[7], on: true)], fields, agreed: [])
        check("Deux champs et une case à cocher, sans oui : rien n'en part", filled == .done && [5, 6, 7].map { fields.real[$0]?.text } == ["Léa", "Lille", "on"] && fields.presses == 1 && fields.readsFresh
                && fields.course == ["stop", "show", "stop", "type", "stop", "type", "stop", "press", "giveBack"], "\(filled), \(fields.course.joined(separator: " "))")
        let already = paper([7: .init(text: "on")]), stays = go([.press(desk[7], on: true)], already, agreed: []), off = go([.press(desk[7], on: false)], already, agreed: [])
        check("Une case déjà cochée est laissée ; une autre se décoche", stays == .done && off == .done && already.presses == 1 && already.real[7]?.text == "off", "\(stays), \(off), \(already.presses) appui")
        let firm = paper()
        firm.during = { if $0 == "press" { firm.real[7]?.text = "on" } }   // it goes back to what it was
        let sprung = go(copy, firm)
        check("Une case qui ne se coche pas : pas sûr, un seul appui", sprung == .unsure && firm.presses == 1, "\(sprung)")
        func opens(_ new: [Place], _ seconds: Double = 1) -> FakePaper {
            paper { $0.comes = new; $0.pressed = { paper, _ in paper.after(seconds) { new.forEach { paper.real[$0.id] = .init(lit: $0.box == nil) } } } }
        }
        let own = Place(id: 51, kind: .button, name: "Publier", box: 50), twin = Place(id: 52, kind: .box, name: "Note")
        let one = opens([note]), two = opens([note, twin]), none = opens([]), whole = opens([note, own])
        let open: [Step] = [.press(desk[4]), .wait(note), .write("Une note", note)]
        let ways = [go(open, one, agreed: []), go(open, two, agreed: []), go(open, none, agreed: [])]
        check("Un bouton fait apparaître une case, puis elle est remplie", ways[0] == .done && one.real[50]?.text == "Une note" && one.readsFresh, "\(ways[0])")
        check("Deux d'un coup, ou aucune : rien n'est écrit", ways[1] == .not(.missing, done: 1) && ways[2] == .not(.missing, done: 1) && two.typed + none.typed == 0 && two.tabGiven == 1, "\(ways[1]), \(ways[2])")
        let first = paper { paper in paper.comes = [note]; paper.after(1) { paper.real[50] = .init() } }, waits = go([.wait(note), .write("Une note", note)], first, agreed: [])
        check("Attendre en tout premier : la page couverte est réveillée aussi", waits == .done && first.real[50]?.text == "Une note", "\(waits)")
        let held = opens([note]), hold = go(open, held, agreed: [], stopped: { held.time > 0.6 })
        check("« Stop » pendant l'attente : rien n'est écrit", hold == .not(.stopped, done: 1) && held.typed == 0 && held.tabGiven == 1 && held.time < 0.8, "\(hold), \(held.time) s")
        whole.pressed = { paper, place in if place == 4 { paper.after(1) { [note, own].forEach { paper.real[$0.id] = .init(lit: $0.box == nil) } } } else { paper.publish(place) } }
        let all = go(open + [.wait(own), .press(own)], whole)
        check("Ouvrir, écrire et publier d'un seul oui", all == .done && whole.sent == ["Une note"] && whole.presses == 2, "\(all), \(whole.sent)")
        let ready = paper([1: .init(text: words), 2: .init(lit: true)]), edited = paper([1: .init(text: words + " Ou pas."), 2: .init(lit: true)]), shown: [Step] = [.read(box, words), .press(send)]
        let relit = [go(shown, ready), go(shown, edited)]
        check("Un texte déjà là part s'il est celui du oui, pas s'il a changé", relit == [.done, .not(.mixed, done: 0)] && ready.sent == [words] && edited.presses == 0, "\(relit)")
        let mute = paper { $0.pressed = { _, _ in } }, silent = go([.press(desk[3])], mute, agreed: [])
        check("Un bouton seul sans effet visible : pas sûr, et jamais deux fois", silent == .unsure && mute.presses == 1, "\(silent)")

        // 7. What a real screen taught.
        // Told to press what does not say it can be, a browser answers yes and does nothing.
        let numb = [publish, alone, copy].map { steps -> (Hand.Outcome, FakePaper) in
            let paper = paper { $0.says = { _ in false }; $0.pressed = { _, _ in } }
            return (go(steps, paper), paper)
        }
        check("Un bouton qui ne dit pas qu'il se presse n'est jamais dit pressé, et rien n'est écrit avant de le savoir",
              numb.allSatisfy { $0.0 == .not(.deaf, done: 0) && $0.1.typed + $0.1.presses == 0 && !$0.1.calls.contains("show") && $0.1.time >= 6 && $0.1.time < 6.2 }, "\(numb.map { "\($0.0), \($0.1.typed) lettres, \($0.1.presses) appui, \($0.1.time) s" })")
        let slowly = { (paper: FakePaper) in paper.says = { paper in paper.asked.last.map { $0.on && paper.time >= $0.at + 2 } ?? false } }   // as was measured
        let roads: [(String, Hand.Outcome, FakePaper)] = [
            ("fait", .done, paper([:], slowly)), ("rien n'arrive", .not(.astray, done: 1), paper { slowly($0); $0.arrives = { _ in "" } }),
            ("sans effet", .unsure, paper { slowly($0); $0.pressed = { _, _ in } }), ("onglet introuvable", .not(.away, done: 0), paper { slowly($0); $0.shows = .away }),
            ("verrouillé", .not(.locked, done: 1), paper { paper in slowly(paper); paper.why = { paper.typed > 0 ? .locked : nil } }),
            ("page partie pendant l'attente", .not(.gone, done: 0), paper { paper in slowly(paper); paper.why = { paper.time > 1 ? .gone : nil } }),
            ("jamais", .not(.deaf, done: 0), paper { $0.says = { _ in false } }),
        ]
        let ended = roads.map { road, wanted, paper -> String in
            let out = go(publish, paper), last = paper.calls.last { ["full", "giveBack"].contains($0) }
            return out == wanted && paper.asked.map(\.on) == [true, false] && last == "full" ? "" : "\(road) : \(out), \(paper.asked.map(\.on)), \(last ?? "rien") en dernier"
        }.filter { !$0.isEmpty }
        check("Tout ce que l'app peut dire est demandé, puis remis comme avant, sur tous les chemins et en dernier", ended.isEmpty, ended.isEmpty ? "\(roads.count) chemins" : ended.joined(separator: " ; "))
        let calm = paper(), plain = go(publish, calm), waitedFor = roads[0].2
        check("Ce qui le dit déjà n'est pas dérangé ; et l'attente ne compte pas dans les trois secondes", plain == .done && calm.asked.isEmpty && waitedFor.sent == [words] && waitedFor.givenAt > 2, "\(calm.asked.count) demande, onglet rendu à \(waitedFor.givenAt) s")
        let mutes = [alone, copy, [.press(desk[4])]].map { steps -> FakePaper in let paper = paper { $0.pressed = { _, _ in } }; _ = go(steps, paper); return paper }
        check("Jamais une touche pour un bouton", (mutes + numb.map(\.1)).allSatisfy { !$0.calls.contains("type") } && mutes.allSatisfy { $0.presses == 1 }, "\((mutes + numb.map(\.1)).filter { $0.calls.contains("type") }.count) avec une touche")
        let closed = paper { $0.takes = false }, unheard = go(publish, closed)
        check("L'app n'a pas pris le clavier : zéro lettre, un seul essai", unheard == .not(.away, done: 0) && closed.typed == 0 && closed.calls.filter { $0 == "type" }.count == 1 && closed.tabGiven == 1, "\(unheard)")
        // They come back to its app. Nothing they touched says so: a notice may have brought it in front.
        let seenBack = paper { paper in paper.during = { if $0 == "has" { paper.front = true } } }, seenLate = paper { paper in paper.during = { if $0 == "type" { paper.front = true } } }
        let returns = [go(publish, seenBack), go(publish, seenLate)]
        check("L'app passe devant pendant le geste : zéro lettre ; après la frappe, pas d'appui", returns == [.not(.yours, done: 0), .not(.yours, done: 1)] && seenBack.typed == 0 && seenLate.presses == 0, "\(returns), \(seenBack.typed) lettres, \(seenLate.presses) appui")
        let flying: [(FakePaper) -> Void] = [{ paper in paper.during = { if $0 == "type" { paper.front = true } } }, { paper in paper.why = { paper.typed > 0 ? .locked : nil } }]
        let landed = flying.map { change -> FakePaper in let paper = paper { $0.flight = 0.3; change($0) }; _ = go(publish, paper, touched: { _ in true }); paper.clock.sleep(1); return paper }
        check("Rien ne leur est rendu avant que le texte soit dans sa case : il tomberait chez eux", landed.allSatisfy { $0.strayed.isEmpty && $0.real[1]?.text == words && $0.tabGiven == 1 && $0.presses == 0 },
              "tombé ailleurs : \(landed.map(\.strayed.count)) lettres")
        let swift = flying.map { change -> FakePaper in let paper = paper { $0.landed = true; $0.flight = 0.5; change($0) }; _ = go(publish, paper, touched: { _ in true }); paper.clock.sleep(1); return paper }
        check("Revenue pendant qu'une page tarde : sa place lui est rendue tout de suite, dès que le navigateur a passé le texte à la page",
              swift.allSatisfy { $0.givenAt < 0.25 && $0.strayed.isEmpty && $0.real[1]?.text == words && $0.presses == 0 }, "rendue à \(swift.map(\.givenAt)) s, tombé ailleurs \(swift.map(\.strayed.count)) lettres")
        let titles = [("Bob", "Alice"), ("(3) Alice", "Alice"), ("Alice est en train d'écrire…", "Bob"), ("", "Alice"), ("Alice", "")].map { PagePaper.other($0.0, than: $0.1) }
        check("Même adresse, un autre titre : une autre discussion ; un compteur ou un titre muet n'en est pas une", titles == [true, false, false, false, false], "\(titles)")
        let joined = paper(), joint = go([.write("Bravo 👩\u{200d}💻", desk[5])], joined), hollow = paper([5: .init(text: "\u{feff}")]), hollowed = go([.write("Léa", desk[5])], hollow)
        check("Un emoji fait de plusieurs s'écrit comme les autres", joint == .done && joined.real[5]?.text == "Bravo 👩\u{200d}💻", "\(joint)")
        let near = paper([5: .init(text: "\u{feff}\n")]), beside = go(alone, near, agreed: []), blank = go([.write("\u{feff}\u{200b}", desk[5])], paper())
        check("Une case où un éditeur ne garde qu'un signe invisible est vide : elle s'écrit, et n'arrête aucun bouton", hollowed == .done && beside == .done && blank == .not(.refused, done: 0), "\(hollowed), \(beside), \(blank)")
    }

    /// `--hand [folder of the two pages]`: then on the real screen, for less than three minutes, in a browser of its own (a throwaway
    /// folder, no network, only our pages) and in two windows of its own. Nothing of theirs is read or touched. `--chain`: only the whole way,
    /// from the key held to what is said at the end.
    static func handTrial(_ arguments: [String]) {
        if let at = arguments.firstIndex(of: "--behind"), arguments.count > at + 1 { return BackWindow.live(arguments[at + 1]) }
        Trace.testSink = { _ in }   // the trace of what they really do is left alone
        let chain = arguments.contains("--chain")
        if !chain { handSteps(); swept() }
        line("")
        line("La main derrière, à l'écran")
        let own = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("../../Tests/hand").standardizedFileURL
        let given = arguments.firstIndex(of: "--hand").flatMap { arguments.indices.contains($0 + 1) && arguments[$0 + 1].hasPrefix("/") ? URL(fileURLWithPath: arguments[$0 + 1]) : nil }
        if Hand.locked() { return row("L'essai", nil, "écran verrouillé") }
        guard AXIsProcessTrusted() else { return row("L'essai", nil, "cette copie n'a pas l'autorisation Accessibilité") }
        guard let stage = HandStage(pages: given ?? own) else { return row("L'essai", nil, "les deux pages sont introuvables") }
        chain ? stage.chain() : stage.run()
    }

    /// A process that carries the folder of a trial, and one that carries another: the first goes with its folder, the other stays.
    private static func swept() {
        let place = FileManager.default.temporaryDirectory, ours = place.appendingPathComponent("\(HandStage.mark)0123ABCD"), other = place.appendingPathComponent("talaria-autre-\(getpid())")
        let there = [ours, other].map { folder -> Process in
            try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let process = Process()
            (process.executableURL, process.arguments, process.standardInput) = (URL(fileURLWithPath: "/bin/cat"), ["-", "--user-data-dir=\(folder.path)/x"], Pipe())
            process.standardError = FileHandle.nullDevice
            try? process.run()
            return process
        }
        [ours, other].forEach(HandStage.sweep)
        let left = [ours, other].map { FileManager.default.fileExists(atPath: $0.path) }, alive = there.map(\.isRunning)
        check("Ce que l'essai a ouvert part avec son dossier, et rien d'autre", alive == [false, true] && left == [false, true], "en vie \(alive), dossiers \(left)")
        there.forEach { $0.terminate() }
        try? FileManager.default.removeItem(at: other)
    }

    /// Yes, no, or not tried.
    fileprivate static func row(_ question: String, _ answer: Bool?, _ detail: String) {
        check(question, answer == true, "\(answer.map { $0 ? "oui" : "non" } ?? "non essayé"), \(detail)", counts: answer == false)
    }
}

/// « Devant »: what the person is working in. They hold a key down in it.
private final class FrontWindow: NSObject, NSWindowDelegate {
    let window: NSWindow, text = NSTextView(), order = NSTextField(wrappingLabelWithString: "")
    var keys: [(at: TimeInterval, size: Int)] = [], losses = 0, closed: () -> Void = {}   // size: how much they had written before it
    var takers: [(at: TimeInterval, who: String)] = []   // who had the keyboard of the Mac just after this window lost it
    private var watches: [Any] = []

    override init() {
        // A key held down repeats, instead of offering accents.
        var domain = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        domain["ApplePressAndHoldEnabled"] = false
        UserDefaults.standard.setVolatileDomain(domain, forName: UserDefaults.argumentDomain)
        let frame = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1200, height: 800)
        window = NSWindow(contentRect: frame, styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        super.init()
        window.setFrame(frame, display: false)
        (window.title, window.isReleasedWhenClosed, window.delegate, window.collectionBehavior) = ("Devant (essai de Talaria)", false, self, .fullScreenPrimary)
        let size = window.contentLayoutRect.size, scroll = NSScrollView(frame: NSRect(x: 20, y: 20, width: size.width - 40, height: size.height - 130))
        order.frame = NSRect(x: 20, y: size.height - 100, width: size.width - 40, height: 80)
        (order.font, order.autoresizingMask) = (.boldSystemFont(ofSize: 24), [.width, .minYMargin])
        text.frame = scroll.bounds
        (text.font, text.isRichText, text.autoresizingMask) = (.systemFont(ofSize: 15), false, [.width])
        (text.isAutomaticSpellingCorrectionEnabled, text.isAutomaticTextCompletionEnabled, text.isContinuousSpellCheckingEnabled) = (false, false, false)
        (scroll.documentView, scroll.hasVerticalScroller, scroll.autoresizingMask) = (text, true, [.width, .height])
        [scroll, order].forEach { window.contentView?.addSubview($0) }
        watches.append(NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            if let self { self.keys.append((ProcessInfo.processInfo.systemUptime, self.text.string.count)) }
            return event
        } as Any)
        watches.append(NotificationCenter.default.addObserver(forName: NSApplication.didResignActiveNotification, object: nil, queue: .main) { [weak self] _ in self?.losses += 1 })
        watches.append(NotificationCenter.default.addObserver(forName: NSWindow.didResignKeyNotification, object: window, queue: .main) { [weak self] _ in
            var holder: CFTypeRef?, pid: pid_t = 0
            AXUIElementCopyAttributeValue(AXUIElementCreateSystemWide(), kAXFocusedApplicationAttribute as CFString, &holder)
            if let holder, CFGetTypeID(holder) == AXUIElementGetTypeID() { AXUIElementGetPid(unsafeBitCast(holder, to: AXUIElement.self), &pid) }
            self?.takers.append((ProcessInfo.processInfo.systemUptime, "\(pid == getpid() ? "nous" : NSRunningApplication(processIdentifier: pid)?.localizedName ?? "personne"), \(NSApp.isActive ? "active" : "inactive")"))
        })
        NSApp.setActivationPolicy(.regular)
        front()
    }
    func front() {
        window.makeKeyAndOrderFront(nil)
        window.orderFrontRegardless()
        window.makeFirstResponder(text)
    }
    func windowWillClose(_ notification: Notification) { closed() }
}

/// A button drawn by hand: it says that it can be pressed two seconds after its app was asked for all it can say, or never.
private final class DrawnButton: NSView {
    private let name: String, never: Bool
    private var asked: TimeInterval?, done = false

    init(_ name: String, never: Bool = false) {
        (self.name, self.never) = (name, never)
        super.init(frame: .zero)
        Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] _ in
            var value: CFTypeRef?
            AXUIElementCopyAttributeValue(AXUIElementCreateApplication(getpid()), "AXEnhancedUserInterface" as CFString, &value)
            self?.asked = value as? Bool == true ? self?.asked ?? ProcessInfo.processInfo.systemUptime : nil
        }
    }
    required init?(coder: NSCoder) { nil }
    override func isAccessibilityElement() -> Bool { true }
    override func accessibilityRole() -> NSAccessibility.Role? { .button }
    override func accessibilityLabel() -> String? { name }
    override func isAccessibilityEnabled() -> Bool { !done }
    override func accessibilityPerformPress() -> Bool { done = true; return true }
    override func isAccessibilitySelectorAllowed(_ selector: Selector) -> Bool {
        guard selector == #selector(accessibilityPerformPress) else { return super.isAccessibilitySelectorAllowed(selector) }
        return !never && asked.map { ProcessInfo.processInfo.systemUptime >= $0 + 2 } ?? false
    }
}

/// « Derrière »: a small window of a Mac app, in a process of its own (`--behind <file>`). It writes there what it was given.
private final class BackWindow: NSObject, NSTextViewDelegate {
    private let file: URL, window: NSWindow, field = NSTextField(), text = NSTextView(), send = NSButton(title: "Publier", target: nil, action: nil)
    private let copy = NSButton(checkboxWithTitle: "Garder une copie", target: nil, action: nil), late = DrawnButton("Archiver"), mute = DrawnButton("Muet", never: true)
    private var sent: [[Any]] = []

    private init(_ file: String) {
        self.file = URL(fileURLWithPath: file)
        window = NSWindow(contentRect: NSRect(x: 260, y: 260, width: 440, height: 260), styleMask: [.titled, .miniaturizable], backing: .buffered, defer: false)
        super.init()
        window.title = "Derrière"
        let scroll = NSScrollView(frame: NSRect(x: 20, y: 60, width: 400, height: 140))
        (field.frame, text.frame) = (NSRect(x: 20, y: 215, width: 400, height: 24), scroll.bounds)
        (send.frame, copy.frame) = (NSRect(x: 310, y: 14, width: 110, height: 32), NSRect(x: 20, y: 18, width: 160, height: 24))
        (late.frame, mute.frame) = (NSRect(x: 190, y: 18, width: 50, height: 24), NSRect(x: 250, y: 18, width: 50, height: 24))
        field.placeholderString = "Objet"
        text.setAccessibilityLabel("Texte")
        (text.isRichText, text.isAutomaticSpellingCorrectionEnabled, text.isAutomaticQuoteSubstitutionEnabled, text.delegate) = (false, false, false, self)
        (send.isEnabled, send.target, send.action, scroll.documentView) = (false, self, #selector(publish), text)
        [field, scroll, send, copy, late, mute].forEach { window.contentView?.addSubview($0) }
        NSApp.setActivationPolicy(.accessory)
        window.orderFrontRegardless()
        window.makeKey()
        window.makeFirstResponder(text)
        tell()
    }
    func textDidChange(_ notification: Notification) { send.isEnabled = !text.string.isEmpty }
    @objc private func publish() {
        sent.append([field.stringValue, text.string, copy.state == .on])
        (field.stringValue, text.string, send.isEnabled) = ("", "", false)
        tell()
    }
    private func tell() { try? JSONSerialization.data(withJSONObject: sent).write(to: file, options: .atomic) }

    static func live(_ file: String) {
        let shown = DispatchQueue.main.sync { BackWindow(file) }, parent = getppid(), limit = Date().addingTimeInterval(180)
        withExtendedLifetime(shown) { while getppid() == parent, Date() < limit { usleep(200_000) } }
        // Its trial was killed in the middle: what it had opened goes too. Twice, for a browser that was still on its way.
        if getppid() != parent { for _ in 0..<2 { HandStage.sweep(URL(fileURLWithPath: file).deletingLastPathComponent()); sleep(1) } }
    }
}

private final class HandStage {
    private let folder: URL, front: FrontWindow, began = Date()
    private let lock = NSLock()
    private var browsers: [NSRunningApplication] = [], back: Process?, over = false
    private var up: TimeInterval { ProcessInfo.processInfo.systemUptime }
    private static let most = 170.0

    init?(pages: URL) {
        folder = FileManager.default.temporaryDirectory.resolvingSymlinksInPath().appendingPathComponent("\(Self.mark)\(UUID().uuidString.prefix(8))")
        do {
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            for name in ["ouvrage.html", "ailleurs.html"] { try FileManager.default.copyItem(at: pages.appendingPathComponent(name), to: folder.appendingPathComponent(name)) }
        } catch {
            try? FileManager.default.removeItem(at: folder)
            return nil
        }
        front = DispatchQueue.main.sync { FrontWindow() }
    }

    private func open() {
        SelfTest.line("  Dossier jetable : \(folder.path)")
        front.closed = { [weak self] in Thread.detachNewThread { self?.leave("la fenêtre « Devant » a été fermée") } }
        DispatchQueue.global().asyncAfter(deadline: .now() + Self.most) { [weak self] in self?.leave("plus de \(Int(Self.most)) s") }
        Trace.testSink = { SelfTest.line("      " + $0) }
        say("J'ouvre un navigateur d'essai. Ne touche à rien.")
    }

    /// The key held on our page, their words made up, a stand-in brain that calls the tool; the window, the list, the card and the hand are real.
    func chain() {
        open()
        if let at = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.google.Chrome") { chain(at, folder.appendingPathComponent("com.google.Chrome")) }
        while over { sleep(1) }
        close()
    }

    private func chain(_ at: URL, _ profile: URL) {
        guard CGPreflightScreenCaptureAccess() else { return SelfTest.row("Toute la chaîne", nil, "cette copie n'a pas l'autorisation d'enregistrer l'écran") }
        guard let app = launch(at, profile, ["--no-startup-window", "--window-position=180,200", "--window-size=900,560"]) else { return SelfTest.row("Toute la chaîne", nil, "le navigateur ne s'ouvre pas à part") }
        defer { quit(app, profile) }
        guard until(10, { FileManager.default.fileExists(atPath: profile.appendingPathComponent("Local State").path) }), !app.isTerminated else { return SelfTest.row("Toute la chaîne", nil, "il n'a pas pris le dossier jetable") }
        _ = launch(at, profile, [folder.appendingPathComponent("ouvrage.html").absoluteString])
        guard until(8, { !self.windows(app).isEmpty }) else { return SelfTest.row("Toute la chaîne", nil, "aucune fenêtre") }
        sleep(2)
        let script = folder.appendingPathComponent("cerveau.py"), sent = folder.appendingPathComponent("recu"), lists = SelfTest.plugin()
        try? SelfTest.workBrain.write(to: script, atomically: true, encoding: .utf8)
        var ears: [SelfTest.FakeEar] = [], clock = 100.0, down = false
        let behind = DispatchQueue.main.sync { () -> Behind in
            let session = SessionController()
            session.dryRun = true
            Settings.shared.applyGuard(lists)   // the stand-in brain sends none
            Activity.shared.begin(); Activity.shared.phase = .idle; Activity.shared.atTop = false
            let behind = Behind(session, edge: NotchEdge())
            (behind.now, behind.isDown, behind.press) = ({ clock }, { down }, { _ in })
            behind.makeEar = { ears.append(SelfTest.FakeEar()); return ears[ears.count - 1] }
            behind.work?.makeBrain = { let brain = BrainProcess(); brain.testCommand = ["/usr/bin/python3", "-u", script.path, sent.path]; return brain }
            return behind
        }
        defer { DispatchQueue.main.sync { behind.work?.end() } }
        func text() -> String { DispatchQueue.main.sync { behind.pill.testVisible() ? behind.activity.words.text : "" } }
        /// Held on the page, said, let go; and they are elsewhere at once.
        func ask(_ steps: String) -> Bool {
            bring(app.processIdentifier)
            usleep(1_000_000)   // it slides to its place: a window that moves is in no picture
            DispatchQueue.main.sync { down = true; behind.key(down: true, at: clock); for _ in 0..<22 { clock += 0.05; behind.tick() } }
            usleep(1_200_000)
            DispatchQueue.main.sync { down = false; behind.key(down: false, at: clock); ears.last?.onEnd?(.words("Dans la page \(steps)")) }
            return toFront()
        }
        let words = "Mardi me va, à 10 h 👩\u{200d}💻."
        guard ask(#"[{"do":"write","name":"Commentaire","text":"\#(words)"},{"do":"press","name":"Publier"}]"#) else { return SelfTest.row("Toute la chaîne", nil, "« Devant » n'est pas passée devant") }
        let carded = until(15) { text() == L("Dans « %@ » :", "Ouvrage") + "\n" + L("« %@ » : %@", "Commentaire", words) + "\n" + L("J'appuie sur « %@ ».", "Publier") }
        SelfTest.row("1. La carte montre la page, le texte et le bouton", carded, text().replacingOccurrences(of: "\n", with: " / "))
        guard carded else { return }
        let pointer = CGEvent(source: nil)?.location, clips = NSPasteboard.general.changeCount, losses = DispatchQueue.main.sync { front.losses }
        usleep(900_000)
        DispatchQueue.main.sync { behind.pill.onYes?(0) }
        let done = until(15) { text() == L("J'ai appuyé sur « %@ » : la page a pris le texte.", "Publier") }, said = text(), still = frontmost == getpid() && DispatchQueue.main.sync { front.window.isKeyWindow && front.losses == losses }
        SelfTest.row("2. « Publier » : fait derrière, et elle le dit", done, said)
        SelfTest.row("3. Ni le clavier, ni le pointeur, ni le presse-papiers n'ont bougé", still && CGEvent(source: nil)?.location == pointer && NSPasteboard.general.changeCount == clips, "")
        guard ask(#"[{"do":"write","name":"Nom","text":"Léa Exemple"}]"#) else { return SelfTest.row("4. Écrire seulement", nil, "« Devant » n'est pas passée devant") }
        SelfTest.row("4. Écrire seulement : sans carte, et elle dit que rien n'est parti", until(15) { text() == L("C'est écrit. Je n'ai rien envoyé.") }, text())
        // What the page was really given: read by asking its browser again, now that Talaria has put it back.
        WindowPaper.full(true, app.processIdentifier)
        defer { WindowPaper.full(false, app.processIdentifier) }
        bring(app.processIdentifier)
        var work: PagePaper?
        _ = until(8) { work = self.paper("ouvrage.html", app); return work != nil }
        let told = work.flatMap(diary) ?? [:], given = told["sent"] as? [[Any]] ?? []
        SelfTest.row("5. Le journal de la page : une fois, exact", told.isEmpty ? nil : given.count == 1 && given[0][0] as? String == words && (told["form"] as? [Any])?[0] as? String == "Léa Exemple" && (told["stray"] as? [String])?.isEmpty == true,
                     "\(given), \(told["form"] ?? "?")")
        let list = ((try? String(contentsOf: sent, encoding: .utf8)) ?? "").split(separator: "\n").compactMap { try? JSONSerialization.jsonObject(with: Data($0.utf8)) as? [String: Any] }.first { $0["type"] as? String == "results" }
        // The card waits, and the page changes meanwhile. Whatever its window shows, a button of it can be pressed from here.
        func button(_ name: String) { work?.places.first { $0.name == name }.map { work?.press($0.id) } }
        let again = { text().hasPrefix(L("Dans « %@ » :", "Ouvrage")) }, twice = #"[{"do":"write","name":"Commentaire","text":"Deuxième"},{"do":"press","name":"Publier"}]"#
        if ask(twice), until(15, again) {
            button("Changer de titre")
            usleep(900_000)
            DispatchQueue.main.sync { behind.pill.onYes?(0) }
            SelfTest.row("6. Un autre titre à la même adresse : rien n'est écrit", until(15) { text() == L("La page a changé, ou elle n'est plus là.") + " " + L("Je n'ai rien écrit ni envoyé.") }, text())
            button("Changer de titre")
        } else { SelfTest.row("6. Un autre titre à la même adresse", nil, text()) }
        bring(app.processIdentifier)
        if let work, let notes = work.places.first(where: { $0.name == "Mes notes" }), ask(twice), until(15, again) {
            usleep(700_000)
            button("Occuper la page")   // in 0.7 s: pressed, it has the keyboard, and they are elsewhere in the page
            _ = caret(in: work, notes.id, at: 0)
            usleep(500_000)
            DispatchQueue.main.sync { behind.pill.onYes?(0) }
            let told = until(15) { text().hasSuffix(L("Je n'ai rien écrit ni envoyé.")) }, said = text()
            usleep(1_300_000)   // the page is free again, and has done all that was asked of it
            bring(app.processIdentifier)
            letter(app)
            let after = diary(of: work) ?? [:], ours = work.places.first { $0.name == "Commentaire" }.flatMap { work.text($0.id) } ?? "?"
            SelfTest.row("7. La page est bloquée : rien n'est écrit, et sa lettre va où elle écrivait", told && after["mine"] as? String == "Z" && Hand.same(ours, ""),
                         "\(said) La sienne « \(after["mine"] ?? "?") », la nôtre « \(ours) », hors de toute case \(after["stray"] ?? "?")")
        } else { SelfTest.row("7. La page est bloquée", nil, text()) }
        SelfTest.line("      liste envoyée : \((list?["controls"] as? [[String: Any]] ?? []).map { "\($0["id"] ?? "") \($0["kind"] ?? "") « \($0["name"] ?? "") »" }.joined(separator: ", "))")
    }

    func run() {
        open()
        openBack()
        // In a folder made for this trial. Never another browser: one was seen joining its owner's real account from such a folder.
        for (name, id) in [("Chrome", "com.google.Chrome")] where !over {
            SelfTest.line("")
            SelfTest.line("  \(name)")
            Date().timeIntervalSince(began) < 95 ? trial(of: name, id) : SelfTest.row(name, nil, "plus le temps")
        }
        while over { sleep(1) }   // leave() is closing it all, and ends this
        close()
    }

    // MARK: The rows

    private func trial(of name: String, _ id: String) {
        guard let at = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) else { return SelfTest.row(name, nil, "pas installé") }
        let profile = folder.appendingPathComponent(id), state = profile.appendingPathComponent("Local State").path
        // First with no window at all: a browser that would not take the folder shows nothing, and is left there.
        guard let app = launch(at, profile, ["--no-startup-window", "--window-position=180,200", "--window-size=900,560"]) else { return SelfTest.row(name, nil, "il ne s'ouvre pas à part") }
        defer { quit(app, profile) }
        guard until(10, { FileManager.default.fileExists(atPath: state) }), !app.isTerminated else { return SelfTest.row(name, nil, "il n'a pas pris le dossier jetable") }
        _ = launch(at, profile, [folder.appendingPathComponent("ouvrage.html").absoluteString])
        guard until(8, { !self.windows(app).isEmpty }) else { return SelfTest.row(name, nil, "aucune fenêtre") }
        bring(app.processIdentifier)

        // 1. How its pages are woken.
        var work: PagePaper?, woke = ""
        let node = AXUIElementCreateApplication(app.processIdentifier), asleep = up
        for (way, wait) in [("", 3.0), ("AXManualAccessibility", 3.0), ("AXEnhancedUserInterface", 8.0)] where work == nil {
            if !way.isEmpty { AXUIElementSetAttributeValue(node, way as CFString, kCFBooleanTrue) }
            _ = until(wait) { work = self.paper("ouvrage.html", app); return work != nil }
            // Another program of this Mac may have asked for it: alone, it would not have come.
            woke = !way.isEmpty ? "après \(way)" : Self.ask(node, "AXEnhancedUserInterface") as? Bool == true ? "déjà réveillée par un autre programme" : "seule"
        }
        guard let work else { return SelfTest.row("1. Sa page se lit", false, "notre page n'est jamais venue") }
        SelfTest.row("1. Sa page se lit", true, "\(woke), \(Int((up - asleep) * 1000)) ms, \(work.places.count) contrôles")
        func place(_ name: String, _ kind: Place.Kind) -> Place? { work.places.first { $0.name == name && $0.kind == kind } }
        guard let box = place("Commentaire", .box), let send = work.places.first(where: { $0.box == box.id }), let alone = place("Archiver", .button),
              let opens = place("Ajouter une note", .button), let named = place("Nom", .box), let town = place("Ville", .box), let copy = place("Garder une copie", .tick), let view = place("Aperçu", .button)
        else { return SelfTest.row("Ses contrôles", false, work.places.map(\.name).joined(separator: ", ")) }
        func publish(_ text: String) -> [Step] { [.write(text, box), .press(send)] }
        let texts = ["Dix minutes, pas d'écran 👩\u{200d}💻, et chacun repart tranquille.", "Deuxième essai, l'écran plein : « ça tient » ?", "Troisième essai, depuis l'autre onglet."].map { "\($0) (\(name))" }

        // 2 and 3. Behind a window that covers it, then behind a full screen; and what they type meanwhile.
        guard toFront() else { return SelfTest.row("2. Fenêtre couverte", nil, "« Devant » n'est pas passée devant") }
        say("Garde la touche K enfoncée, sans la lâcher, jusqu'à ce que je te le dise.")
        let holds = until(25) { self.keysNow.filter { $0 > self.up - 0.6 }.count >= 4 }, first = up
        gesture("2. Écrire et publier, fenêtre couverte", publish(texts[0]), work, agreed: true)
        gesture("Un bouton seul", [.press(alone)], work)
        opened(app, work, view)
        let note = Place(id: 1000, kind: .box, name: "Note")
        gesture("Un bouton, puis la case qu'il fait apparaître", [.press(opens), .wait(note), .write("Rappeler demain", note)], work)
        gesture("Deux champs et une case à cocher", [.write("Léa Exemple", named), .write("Lille", town), .press(copy, on: true)], work)
        if let window = self.back { macWindow(window) }
        full(true)
        gesture("3. Écrire et publier, derrière un plein écran", publish(texts[1]), work, agreed: true)
        full(false)
        keyRow(holds, since: first)
        let back = returns(to: app, work, box, send, town), seated = seats(app, box.name)

        // 4. From another tab of the same window, the caret in what they write.
        say("Merci. Lâche la touche K, et ne touche plus à rien.")
        _ = until(10) { self.keysNow.last ?? 0 < self.up - 0.7 }
        _ = launch(at, profile, [folder.appendingPathComponent("ailleurs.html").absoluteString])
        bring(app.processIdentifier)
        var other: PagePaper?
        if until(8, { other = self.paper("ailleurs.html", app); return other != nil }), let other, let mine = caret(in: other, at: 6) {
            gesture("4. Écrire et publier depuis un autre onglet", publish(texts[2]), work, agreed: true)
            let kept = until(1) { other.has(mine) }
            letter(app)
            let seen = diary(of: other) ?? [:], away = seen["away"] as? [Int] ?? []
            SelfTest.row("4. Son onglet revient, et sa lettre va où elle écrivait", kept && away.count == 1 && away[0] <= 1000 && seen["text"] as? String == Self.written && (seen["stray"] as? [String])?.isEmpty == true,
                         "parti \(away) ms, « \(seen["text"] ?? "illisible") »")
        } else {
            SelfTest.row("4. Écrire et publier depuis un autre onglet", nil, "l'autre page n'est pas venue")
        }

        // 5. Another window of the same browser has the keyboard: not a letter.
        let before = windows(app).count
        _ = launch(at, profile, ["--new-window", folder.appendingPathComponent("ailleurs.html").absoluteString])
        bring(app.processIdentifier)
        if until(8, { self.windows(app).count > before }), let last = windows(app).first(where: { !CFEqual($0, work.window) }),
           until(5, { other = self.paper("ailleurs.html", app, in: last); return other != nil }), let other, caret(in: other, at: 6) != nil {
            gesture("5. Une autre fenêtre du navigateur est en service : rien n'est écrit", publish("Cette phrase ne doit être nulle part."), work, agreed: true, wanted: .not(.away, done: 0))
            letter(app)
            let seen = diary(of: other) ?? [:]
            SelfTest.row("5. L'autre fenêtre n'a reçu que sa lettre, où elle écrivait", seen["text"] as? String == Self.written && (seen["stray"] as? [String])?.isEmpty == true, "« \(seen["text"] ?? "illisible") »")
        } else {
            SelfTest.row("5. Une autre fenêtre du navigateur est en service", nil, "la deuxième fenêtre n'est pas venue")
        }

        // What the page was really given. Its window has to be the one they use: the hand goes nowhere else.
        AXUIElementSetAttributeValue(work.window, kAXMainAttribute as CFString, kCFBooleanTrue)
        usleep(400_000)
        let shown = work.show() == nil, told = diary(of: work) ?? [:]
        let wanted: [String: Any] = ["sent": (texts.prefix(2) + back.sent + seated + texts.suffix(1)).map { [$0, true] as [Any] }, "stray": seated.dropFirst().map { _ in "Z" }, "mine": "MesZ notes", "archived": [true], "opened": [true], "note": "Rappeler demain",
                                     "form": ["Léa Exemple", "Li\(String(repeating: "Z", count: back.letters))lle", true] as [Any], "dead": 0, "others": 0, "real": true]
        let wrong = wanted.filter { !($0.value as AnyObject).isEqual(told[$0.key]) }.keys.sorted()
        SelfTest.row("Le journal de la page : chaque geste une seule fois, exact", told.isEmpty ? nil : wrong.isEmpty,
                     told.isEmpty ? "illisible (page \(shown ? "montrée" : "cachée"))" : wrong.isEmpty ? "tout y est" : wrong.map { "\($0) = \(told[$0] ?? "rien")" }.joined(separator: " ; "))
    }

    /// They come back to the browser in the middle of a gesture, and write there 150 ms later. The texts that were to be published, and their letters.
    private func returns(to app: NSRunningApplication, _ work: PagePaper, _ box: Place, _ send: Place, _ town: Place) -> (sent: [String], letters: Int) {
        var said: [String] = [], good = true, sent: [String] = [], letters = 0
        let row = "Elle revient pendant le geste : sa lettre va où elle écrivait", own = Hand.leaving
        Hand.leaving = { true }   // no real key brings her back
        defer { Hand.leaving = own }
        for wait in [0.05, 0.17, 0.2, 0.25] where !over {
            bring(app.processIdentifier)
            guard caret(in: work, town.id, at: 2) != nil, toFront() else { SelfTest.row(row, nil, "sa case ne se vise pas"); return (sent, letters) }
            let text = "Un mot, à \(Int(wait * 1000)) ms.", steps: [Step] = [.write(text, box), .press(send)], come = DispatchSemaphore(value: 0)
            Thread.detachNewThread {
                Thread.sleep(forTimeInterval: wait)
                self.bring(app.processIdentifier)
                usleep(150_000)
                self.letter(app)
                come.signal()
            }
            let out = Hand.act(steps, agreed: steps, on: work, touched: { _ in false }, stopped: { self.over })
            come.wait()
            letters += 1
            usleep(300_000)
            let left = work.text(box.id) ?? "?", form = (diary(of: work)?["form"] as? [Any])?[1] as? String ?? "?", written = Hand.same(left, text)
            // All of the text or none of it; and what is there is not sent under their eyes.
            good = good && [.done, .not(.away, done: written ? 1 : 0), .not(.yours, done: written ? 1 : 0)].contains(out) && (written || Hand.same(left, "")) && form == "Li\(String(repeating: "Z", count: letters))lle"
            said.append("\(Int(wait * 1000)) ms : \(out == .done ? "fini avant" : written ? "écrit, pas envoyé" : Hand.same(left, "") ? "rien d'écrit" : "« \(left) »"), « \(form) »")
            if out == .done || written { sent.append(text) }
            // They are in it now, and say yes to what is there.
            if written, case let rest = [Step.read(box, text), .press(send)], Hand.act(rest, agreed: rest, on: work, touched: { _ in false }, stopped: { self.over }) != .done { good = false; said.append("puis pas envoyé") }
        }
        SelfTest.row(row, good, said.joined(separator: " ; "))
        return (sent, letters)
    }

    /// A window that a page opens brings its browser in front by itself.
    private func opened(_ app: NSRunningApplication, _ work: PagePaper, _ place: Place) {
        let row = "Un bouton qui ouvre une fenêtre du navigateur : son app est remise devant aussitôt"
        var out: Hand.Outcome?, from: TimeInterval?, away = 0.0
        let start = up
        // That window closes by itself; ours has to be the last one they used. And no letter of theirs counts meanwhile.
        defer {
            bring(app.processIdentifier)
            AXUIElementSetAttributeValue(work.window, kAXMainAttribute as CFString, kCFBooleanTrue)
            usleep(300_000)
            _ = toFront() && until(1) { DispatchQueue.main.sync { self.front.window.isKeyWindow } }
            slides.append((start, up))
        }
        let done = DispatchSemaphore(value: 0)
        Thread.detachNewThread { out = Hand.act([.press(place)], agreed: [.press(place)], on: work, touched: { _ in false }, stopped: { self.over }); done.signal() }
        while done.wait(timeout: .now() + 0.002) == .timedOut {
            if frontmost == getpid() { away += from.map { up - $0 } ?? 0; from = nil } else { from = from ?? up }
        }
        let kept = frontmost == getpid() && DispatchQueue.main.sync { front.window.isKeyWindow }
        SelfTest.row(row, out == .done && kept && away < 0.3, "\(kept ? "devant de nouveau" : "restée derrière"), partie \(Int((away + (from.map { up - $0 } ?? 0)) * 1000)) ms")
    }

    /// They were in another box of the page, and the text stays in ours: a page too busy to give them their caret back at once, then one
    /// that makes their box again. The texts that were to be published.
    private func seats(_ app: NSRunningApplication, _ name: String) -> [String] {
        var sent: [String] = []
        for (row, text) in [("La page est occupée quand sa place est rendue : sa lettre va où elle écrivait", "La page est lourde."),
                            ("Sa case est refaite par la page : sa lettre ne va pas dans la nôtre", "Une case est refaite.")] where !over {
            bring(app.processIdentifier)
            guard let now = paper("ouvrage.html", app), let box = now.places.first(where: { $0.kind == .box && $0.name == name }), let send = now.places.first(where: { $0.box == box.id }),
                  let own = now.places.first(where: { $0.name == "Mes notes" }) else { SelfTest.row(row, nil, "la page ne se lit pas"); return sent }
            func act(_ steps: [Step]) -> Hand.Outcome { Hand.act(steps, agreed: steps, on: now, touched: { _ in false }, stopped: { self.over }) }
            if sent.isEmpty { _ = act([.write("Mes notes", own)]) }
            guard caret(in: now, own.id, at: 3) != nil, toFront() else { SelfTest.row(row, nil, "sa case ne se vise pas"); return sent }
            let out = act([.write(text, box)])
            bring(app.processIdentifier)
            letter(app)
            let told = diary(of: now) ?? [:], left = now.text(box.id) ?? "?", mine = told["mine"] as? String, stray = told["stray"] as? [String]
            SelfTest.row(row, out == .done && Hand.same(left, text) && mine == "MesZ notes" && stray == (sent.isEmpty ? [] : ["Z"]),
                         "\(out == .done ? "écrit" : "\(out)"), notre case « \(left) », la sienne « \(mine ?? "?") », hors de toute case \(stray ?? ["?"])")
            sent.append(text)
            _ = act([.read(box, text), .press(send)])
        }
        return sent
    }

    @discardableResult
    private func gesture(_ question: String, _ steps: [Step], _ paper: Paper, agreed: Bool = false, wanted: Hand.Outcome = .done) -> Hand.Outcome? {
        guard !over else { return nil }
        let start = up, pointer = CGEvent(source: nil)?.location, app = frontmost, (losses, takers) = DispatchQueue.main.sync { (front.losses, front.takers.count) }
        let clips = NSPasteboard.general.changeCount, place = seat(paper), window = DispatchQueue.main.sync { front.window.isKeyWindow }
        let out = Hand.act(steps, agreed: agreed ? steps : [], on: paper, touched: Hand.touched(since:), stopped: { self.over })
        let took = up - start
        var moved: [String] = []
        // Their own hand may move it.
        if CGEvent(source: nil)?.location != pointer, CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: .mouseMoved) > took { moved.append("le pointeur a bougé") }
        if frontmost != app || DispatchQueue.main.sync(execute: { front.losses }) != losses { moved.append("une autre app est passée devant") }
        let taken = DispatchQueue.main.sync { front.takers.dropFirst(takers) }
        if !taken.isEmpty || DispatchQueue.main.sync(execute: { front.window.isKeyWindow }) != window { moved.append("« Devant » n'a plus le clavier (\(taken.map(\.who).joined(separator: " ; ")))") }
        if NSPasteboard.general.changeCount != clips { moved.append("le presse-papiers a changé") }
        if !until(0.5, { zip(self.seat(paper), place).allSatisfy { CFEqual($0, $1) } }) { moved.append("sa place dans l'app de derrière n'est pas rendue") }
        let said: String
        switch out {
        case .done: said = "fait"
        case .unsure: said = "pressé, sans effet vu"
        case .not(let why, let done): said = "arrêté (\(why.rawValue)) après \(done) pas"
        }
        SelfTest.row(question, out == wanted && moved.isEmpty, (["\(Int(took * 1000)) ms", said] + moved).joined(separator: ", "))
        return out
    }

    /// Where they are in that app: its window, its box, and the caret in it.
    private func seat(_ paper: Paper) -> [CFTypeRef] {
        guard let window = (paper as? WindowPaper)?.window else { return [] }
        var pid: pid_t = 0
        AXUIElementGetPid(window, &pid)
        let app = AXUIElementCreateApplication(pid), box = Self.ask(app, kAXFocusedUIElementAttribute)
        let caret = box.flatMap { CFGetTypeID($0) == AXUIElementGetTypeID() ? Self.ask(unsafeBitCast($0, to: AXUIElement.self), kAXSelectedTextRangeAttribute) : nil }
        return [Self.ask(app, kAXFocusedWindowAttribute), box, caret].map { $0 ?? kCFNull as CFTypeRef }
    }

    private func macWindow(_ back: Process) {
        guard let app = NSRunningApplication(processIdentifier: back.processIdentifier), let window = windows(app).first, let paper = WindowPaper(app: app, window: window) else {
            return SelfTest.row("La fenêtre d'une app Mac", nil, "elle ne se lit pas")
        }
        func place(_ name: String) -> Place? { paper.places.first { $0.name == name } }
        guard let field = place("Objet"), let text = place("Texte"), let copy = place("Garder une copie"), let send = place("Publier"), let late = place("Archiver"), let mute = place("Muet") else {
            return SelfTest.row("La fenêtre d'une app Mac", false, paper.places.map(\.name).joined(separator: ", "))
        }
        let words = "Un mot écrit derrière.", file = folder.appendingPathComponent("derriere.json"), already = sent(file).count
        let title = gesture("La fenêtre d'une app Mac : un champ d'une ligne", [.write("Essai", field)], paper) == .done ? "Essai" : ""
        gesture("La fenêtre d'une app Mac : une case, un texte, un bouton", [.press(copy, on: true), .write(words, text), .press(send)], paper, agreed: true)
        // As a browser whose pages do not say what can be pressed before they are asked for all they can say.
        let root = AXUIElementCreateApplication(back.processIdentifier), mode = "AXEnhancedUserInterface", before = Self.ask(root, mode) as? Bool
        gesture("Un bouton qui ne dit qu'il se presse qu'une fois tout demandé", [.press(late)], paper)
        gesture("Un bouton qui ne le dit jamais : rien n'est écrit", [.write("Nulle part.", text), .press(mute)], paper, agreed: true, wanted: .not(.deaf, done: 0))
        usleep(200_000)
        SelfTest.row("Et cette app est remise comme avant", Self.ask(root, mode) as? Bool == before && paper.text(text.id) == "", "\(before == true ? "tout était déjà demandé" : "rien n'était demandé"), « \(paper.text(text.id) ?? "?") »")
        let now = sent(file), last = (now.last ?? []) as NSArray
        SelfTest.row("Ce que cette fenêtre a reçu", now.count == already + 1 && last == [title, words, true] as NSArray, "\(last.componentsJoined(by: ", "))")
    }

    private func sent(_ file: URL) -> [[Any]] { (try? Data(contentsOf: file)).flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [[Any]] ?? [] }

    private func keyRow(_ held: Bool, since start: TimeInterval) {
        let (all, text, takers) = DispatchQueue.main.sync { (front.keys, front.text.string, front.takers) }
        let keys = all.map(\.at).filter { $0 >= start }
        guard held, keys.count > 20 else { return SelfTest.row("Ses propres lettres pendant ce temps", nil, "la touche K n'a pas été tenue") }
        // The slide to a full screen, or out of it, holds the letters back for 600 ms with no gesture at all: that part of a hole does not count.
        let holes = zip(keys, keys.dropFirst()).map { from, to in (whole: to - from, counted: to - from - slides.map { max(0, min(to, $0.to) - max(from, $0.from)) }.reduce(0, +)) }
        let usual = holes.map(\.whole).sorted()[holes.count / 2], longest = holes.map(\.counted).max() ?? 0
        for hole in holes where hole.whole > 0.15 { SelfTest.line("      un trou de \(Int(hole.whole * 1000)) ms, dont \(Int(hole.counted * 1000)) hors du glissement du plein écran") }
        // Nor does a letter that comes in the middle of a slide, while no window has the keyboard. Any other is in what they write.
        let sliding = { (at: TimeInterval) in self.slides.contains { at > $0.from && at < $0.to } }
        let lost = zip(all, all.dropFirst().map(\.size) + [text.count]).filter { $0.size == $1 && $0.at >= start }.map(\.0.at), counted = lost.filter { !sliding($0) }.count
        for taker in takers where taker.at >= start { SelfTest.line("      « Devant » n'a plus le clavier, \(sliding(taker.at) ? "pendant le glissement" : "HORS du glissement") : \(taker.who)") }
        SelfTest.row("Ses propres lettres pendant ce temps", longest <= max(0.2, usual * 3) && counted == 0 && text.lowercased().allSatisfy { $0 == "k" },
                     "\(keys.count) lettres, une toutes les \(Int(usual * 1000)) ms ; hors glissement, \(counted) perdue et plus long trou \(Int(longest * 1000)) ms ; pendant, \(lost.count - counted) perdue")
    }

    // MARK: The screen

    private var keysNow: [TimeInterval] { DispatchQueue.main.sync { front.keys.map(\.at) } }
    private var frontmost: pid_t? { DispatchQueue.main.sync { NSWorkspace.shared.frontmostApplication?.processIdentifier } }
    private func say(_ text: String) { DispatchQueue.main.async { self.front.order.stringValue = text } }

    private func until(_ seconds: Double, _ done: () -> Bool) -> Bool {
        let limit = Date().addingTimeInterval(seconds)
        while Date() < limit, !over, !Hand.locked() { if done() { return true }; usleep(50_000) }
        return false
    }

    /// Only our own windows, and those of the browser opened here.
    private func bring(_ pid: pid_t) {
        AXUIElementSetAttributeValue(AXUIElementCreateApplication(pid), kAXFrontmostAttribute as CFString, kCFBooleanTrue)
        _ = until(2) { self.frontmost == pid }
    }

    private func toFront() -> Bool {
        DispatchQueue.main.sync { front.front() }
        bring(getpid())
        if frontmost == getpid() { return true }
        say("Clique dans cette fenêtre.")
        return until(20) { self.frontmost == getpid() }
    }

    private var slides: [(from: TimeInterval, to: TimeInterval)] = []

    private func full(_ on: Bool) {
        guard !over else { return }
        let from = up
        defer { slides.append((from, up)) }
        DispatchQueue.main.sync { if front.window.styleMask.contains(.fullScreen) != on { front.window.toggleFullScreen(nil) } }
        _ = until(4) { DispatchQueue.main.sync { self.front.window.styleMask.contains(.fullScreen) } == on }
        usleep(1_000_000)   // the slide from one space to the other
    }

    private func openBack() {
        let process = Process()
        process.executableURL = Bundle.main.executableURL
        process.arguments = ["--selftest", "--hand", "--behind", folder.appendingPathComponent("derriere.json").path]
        process.standardOutput = FileHandle.nullDevice
        guard (try? process.run()) != nil else { return }
        lock.withLock { back = process }
        _ = until(4) { NSRunningApplication(processIdentifier: process.processIdentifier).map { !self.windows($0).isEmpty } ?? false }
    }

    private static let quiet = ["--no-first-run", "--no-default-browser-check", "--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-extensions",
                                "--disable-domain-reliability", "--disable-client-side-phishing-detection", "--disable-search-engine-choice-screen", "--use-mock-keychain",
                                "--password-store=basic", "--no-pings", "--host-resolver-rules=MAP * ~NOTFOUND",
                                "--disable-features=MediaRouter"]   // it looks for televisions, and macOS asks before that

    /// Nil when what answers was already running: it is theirs.
    private func launch(_ at: URL, _ profile: URL, _ more: [String]) -> NSRunningApplication? {
        guard !over else { return nil }
        let running = Set(NSWorkspace.shared.runningApplications.map(\.processIdentifier)), how = NSWorkspace.OpenConfiguration(), come = DispatchSemaphore(value: 0)
        (how.createsNewApplicationInstance, how.activates, how.addsToRecentItems) = (true, false, false)
        how.arguments = ["--user-data-dir=\(profile.path)"] + Self.quiet + more
        var app: NSRunningApplication?
        NSWorkspace.shared.openApplication(at: at, configuration: how) { opened, _ in app = opened; come.signal() }
        guard come.wait(timeout: .now() + 15) == .success, let app, !running.contains(app.processIdentifier) else { return nil }
        lock.withLock { browsers.append(app) }
        return app
    }

    // MARK: Reading our own pages

    private func windows(_ app: NSRunningApplication) -> [AXUIElement] {
        (Self.ask(AXUIElementCreateApplication(app.processIdentifier), kAXWindowsAttribute) as? [AXUIElement] ?? []).filter { Self.ask($0, kAXRoleAttribute) as? String == kAXWindowRole }
    }

    /// Only for a page of ours, from the folder of this trial.
    private func paper(_ file: String, _ app: NSRunningApplication, in only: AXUIElement? = nil) -> PagePaper? {
        for window in only.map({ [$0] }) ?? windows(app) {
            let page = Veil.read(window, until: Date().addingTimeInterval(0.5))
            guard page.address?.hasSuffix("\(folder.lastPathComponent)/\(file)") == true, let paper = PagePaper(app: app, window: window, page: page),
                  paper.places.contains(where: { $0.kind == .box }) else { continue }
            return paper
        }
        return nil
    }

    private static let written = "Ce queZ j'écris."

    /// Their caret, after so many letters of a box; the first one unless said otherwise.
    private func caret(in paper: PagePaper, _ box: Int? = nil, at: Int) -> Int? {
        guard let box = box ?? paper.places.first(where: { $0.kind == .box })?.id else { return nil }
        guard until(3, { paper.aim(box); usleep(50_000); return paper.has(box) }), case let node = seat(paper)[1], CFGetTypeID(node) == AXUIElementGetTypeID() else { return nil }
        var range = CFRange(location: at, length: 0)
        AXUIElementSetAttributeValue(unsafeBitCast(node, to: AXUIElement.self), kAXSelectedTextRangeAttribute as CFString, AXValueCreate(.cfRange, &range)!)
        usleep(150_000)
        return box
    }

    /// A Z of theirs, for the browser opened here and no other app.
    private func letter(_ app: NSRunningApplication) {
        guard !over else { return }
        for down in [true, false] {
            let event = CGEvent(keyboardEventSource: CGEventSource(stateID: .privateState), virtualKey: 0, keyDown: down)
            event?.flags = []
            event?.keyboardSetUnicodeString(stringLength: 1, unicodeString: [0x5a])
            event?.postToPid(app.processIdentifier)
        }
        usleep(200_000)
    }

    private func diary(of paper: PagePaper) -> [String: Any]? {
        var found: [String: Any]?
        paper.places.first.map { paper.nudge($0.id) }
        usleep(400_000)   // what has just changed gets there
        _ = until(2) {
            var left = [paper.window], seen = 0
            while let node = left.popLast(), seen < 3000, found == nil {
                seen += 1
                if Self.ask(node, kAXRoleAttribute) as? String == "AXStaticText", let text = Self.ask(node, kAXValueAttribute) as? String, text.hasPrefix("{") {
                    found = (try? JSONSerialization.jsonObject(with: Data(text.utf8))) as? [String: Any]
                }
                left += Self.ask(node, kAXChildrenAttribute) as? [AXUIElement] ?? []
            }
            return found != nil
        }
        return found
    }

    private static func ask(_ node: AXUIElement, _ attribute: String) -> CFTypeRef? {
        AXUIElementSetMessagingTimeout(node, 0.3)
        var value: CFTypeRef?
        return AXUIElementCopyAttributeValue(node, attribute as CFString, &value) == .success ? value : nil
    }

    // MARK: The end

    private func quit(_ app: NSRunningApplication, _ profile: URL) {
        app.terminate()
        let limit = Date().addingTimeInterval(3)
        while !app.isTerminated, Date() < limit { usleep(50_000) }
        if !app.isTerminated { app.forceTerminate() }
        try? FileManager.default.removeItem(at: profile)
    }

    /// Everything opened here, and nothing else: what is left of it carries the name of the folder.
    private func close() {
        let (apps, back) = lock.withLock { () -> ([NSRunningApplication], Process?) in over = true; return (browsers, self.back) }
        apps.filter { !$0.isTerminated }.forEach { $0.terminate() }
        back?.terminate()
        let limit = Date().addingTimeInterval(3)
        while apps.contains(where: { !$0.isTerminated }), Date() < limit { usleep(50_000) }
        Self.sweep(folder)
        DispatchQueue.main.async { self.front.closed = {}; self.front.window.orderOut(nil) }
        SelfTest.line("")
        SelfTest.line("  Fermé en \(Int(Date().timeIntervalSince(began))) s ; dossier jetable \(FileManager.default.fileExists(atPath: folder.path) ? "resté : \(folder.path)" : "effacé")")
    }

    /// What was started with a folder of this trial in its arguments, then the folder. No other folder than one of ours.
    static func sweep(_ folder: URL) {
        let name = folder.lastPathComponent
        guard name.range(of: "^\(mark)[0-9A-F]{8}$", options: .regularExpression) != nil else { return }
        let last = Process()
        (last.executableURL, last.arguments) = (URL(fileURLWithPath: "/usr/bin/pkill"), ["-KILL", "-f", "=[^ ]*/\(name)/"])
        if (try? last.run()) != nil { last.waitUntilExit() }
        usleep(300_000)
        try? FileManager.default.removeItem(at: folder)
    }
    static let mark = "talaria-hand-"

    private func leave(_ why: String) {
        guard !lock.withLock({ over }) else { return }
        SelfTest.row("L'essai", false, "arrêté : \(why)")
        close()
        exit(2)
    }
}

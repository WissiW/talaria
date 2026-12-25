import Foundation

/// `--selftest --agenda`: the user's calendar (Agenda.swift), with the plugin's real brain and a stand-in model
/// (Tests/agenda_brain.py). The calendar is a stand-in too: the real one is never opened, nor the access to it asked for.
extension SelfTest {
    private final class Diary {
        private let lock = NSLock()
        private var state: (allowed: Bool?, events: [Agenda.Event], asked: Int, reads: Int, waiting: [(Bool) -> Void]) = (true, [], 0, 0, [])
        var answers: Bool? = true   // what the user answers to macOS; nil: nothing yet, `click` will

        init(_ allowed: Bool?, _ events: [Agenda.Event] = []) { (state.allowed, state.events) = (allowed, events) }
        func now(_ allowed: Bool?, _ events: [Agenda.Event]) { lock.withLock { (state.allowed, state.events) = (allowed, events) } }
        var asked: Int { lock.withLock { state.asked } }
        var reads: Int { lock.withLock { state.reads } }
        func click(_ yes: Bool) {
            let waiting = lock.withLock { () -> [(Bool) -> Void] in defer { state.waiting = [] }; state.allowed = yes; return state.waiting }
            waiting.forEach { $0(yes) }
        }
        var store: Agenda.Store {
            Agenda.Store(access: { [self] in lock.withLock { state.allowed } },
                         ask: { [self] done in
                             lock.withLock { state.asked += 1; state.waiting.append(done) }
                             if let answers { click(answers) }
                         },
                         events: { [self] from, to in lock.withLock { state.reads += 1; return state.events.filter { $0.start < to && $0.end > from } } })
        }
    }

    static func agendaTrial() {
        line("")
        line("L'agenda (cerveau réel, modèle et agenda factices)")
        let days = Calendar(identifier: .gregorian), today = days.startOfDay(for: Date())
        func at(_ day: Int, _ hour: Int, _ minute: Int = 0) -> Date {
            days.date(bySettingHour: hour, minute: minute, second: 0, of: days.date(byAdding: .day, value: day, to: today)!)!
        }
        func meeting(_ title: String, _ day: Int, _ hour: Int) -> Agenda.Event { Agenda.Event(title: title, start: at(day, hour), end: at(day, hour, 45)) }
        /// All day, from that day to that one, as macOS gives it: up to one second before midnight.
        func whole(_ title: String, _ first: Int, _ last: Int, own: Bool = true) -> Agenda.Event {
            Agenda.Event(title: title, start: at(first, 0), end: at(last + 1, 0) - 1, allDay: true, own: own)
        }
        let iso = ISO8601DateFormatter(), written = DateFormatter()
        (written.locale, written.dateFormat) = (Locale(identifier: "en_US_POSIX"), "yyyy-MM-dd")
        func name(_ day: Int) -> String { written.string(from: at(day, 12)) }

        // 1. What the brain is answered.
        func told(_ diary: Diary, _ from: String? = nil, wanted: Bool = true) -> [String: Any] {
            let box = Box<[String: Any]>([:]), come = DispatchSemaphore(value: 0)
            Agenda(diary.store).answer(["type": "agenda", "id": "t1", "from": from ?? iso.string(from: at(1, 0)), "to": iso.string(from: at(2, 0))], wanted: { wanted }) {
                box.value = $0; come.signal()
            }
            guard come.wait(timeout: .now() + 2) == .success, box.value["type"] as? String == "agenda", box.value["id"] as? String == "t1" else { return ["why": "rien"] }
            return box.value
        }
        func events(_ answer: [String: Any]) -> [[String: Any]] { answer["events"] as? [[String: Any]] ?? [["title": answer["why"] ?? "rien"]] }
        let dentist = events(told(Diary(true, [meeting("Dentiste", 1, 14)])))[0]
        let when = ["start", "end"].map { dentist[$0] as? String ?? "" }
        check("Un rendez-vous part avec son titre, ses heures et leur décalage", dentist["title"] as? String == "Dentiste" && dentist["all_day"] as? Bool == false
                && when.map { iso.date(from: $0) } == [at(1, 14), at(1, 14, 45)] && when.allSatisfy { $0.range(of: "[+-]\\d\\d:\\d\\d$", options: .regularExpression) != nil }, "\(dentist)")
        let off = events(told(Diary(true, [whole("Congés", 0, 2), whole("Férié", 1, 1)])))
        check("Une journée entière part en dates, jusqu'au lendemain du dernier jour", off.map { "\($0["start"] ?? "") \($0["end"] ?? "") \($0["all_day"] ?? "")" }
                == ["\(name(0)) \(name(3)) true", "\(name(1)) \(name(2)) true"], "\(off)")
        let first = Diary(nil, [meeting("Dentiste", 1, 14)]), no = Diary(nil, [meeting("Dentiste", 1, 14)]), shut = Diary(false, [meeting("Dentiste", 1, 14)])
        no.answers = false
        let agreed = events(told(first)), again = events(told(first)), refused = [told(no), told(shut)].map { $0["why"] as? String }
        check("macOS demande l'accès une fois, à la première question", agreed[0]["title"] as? String == "Dentiste" && again.count == 1 && first.asked == 1, "\(agreed), \(first.asked) fois")
        check("Refusé, maintenant ou avant : dit au cerveau, et rien n'est lu", refused == ["refused", "refused"] && no.reads + shut.reads == 0 && shut.asked == 0, "\(refused)")
        let late = Diary(nil, [meeting("Dentiste", 1, 14)])
        check("Une demande déjà arrêtée ne fait rien demander à macOS", told(late, wanted: false)["why"] as? String == "failed" && late.asked + late.reads == 0, "")
        let empty = [Diary(true), Diary(true, [whole("Noël", 1, 1, own: false), whole("Anniversaire de Léa", 40, 40, own: false)])].map { told($0)["why"] as? String }
        check("Des fêtes et des anniversaires ne sont pas un agenda", empty == ["none", "none"], "\(empty)")
        let free = told(Diary(true, [meeting("Dentiste", 9, 14)])), feast = events(told(Diary(true, [whole("Noël", 1, 1, own: false), meeting("Dentiste", -9, 14)])))
        check("Rien ce jour-là dans un agenda qui sert : rien de prévu, ou la fête seule", (free["events"] as? [Any])?.isEmpty == true && feast.map { $0["title"] as? String } == ["Noël"], "\(free), \(feast)")
        check("Des heures illisibles : dit au cerveau", told(Diary(true), "demain")["why"] as? String == "failed", "")
        let why = "NSCalendarsFullAccessUsageDescription"
        let reasons = ["fr", "es", "de"].map { code in
            Bundle.main.path(forResource: "InfoPlist", ofType: "strings", inDirectory: nil, forLocalization: code).flatMap { NSDictionary(contentsOfFile: $0)?[why] as? String } ?? ""
        } + [Bundle.main.infoDictionary?[why] as? String ?? ""]
        check("macOS dit pourquoi, dans les 4 langues", Set(reasons).count == 4 && !reasons.contains(""), reasons.joined(separator: " / "))

        // 2. In a session.
        var session: SessionController!
        DispatchQueue.main.sync { session = SessionController() }
        session.locked = { false }  // this test also runs on a Mac left locked
        session.dryRun = true
        let traced = Trace.enabled, lock = NSLock(), traces = Box<[String]>([]), spoken = Box<[(text: String, to: String?)]>([])
        Trace.enabled = false
        Trace.testSink = { text in lock.withLock { traces.value.append(text) } }
        session.testSpoken = { text, to in lock.withLock { spoken.value.append((text, to)) } }
        defer { (Trace.enabled, Trace.testSink) = (traced, nil) }
        let brain = trial("../../Tests/agenda_brain.py").path
        let diary = Diary(nil, [meeting("Dentiste", 1, 14), meeting("Appel avec Léa", 1, 16)])
        diary.answers = nil
        session.agenda = Agenda(diary.store)
        func main<T>(_ work: @escaping () -> T) -> T { DispatchQueue.main.sync(execute: work) }
        func opens() -> Bool {
            let ready = session.testGoLive(brain: ["/usr/bin/python3", "-B", brain])
            main { Activity.shared.begin() }
            return ready
        }
        func until(_ seconds: Double, _ done: () -> Bool) -> Bool {
            let limit = Date().addingTimeInterval(seconds)
            while Date() < limit { if done() { return true }; usleep(20_000) }
            return done()
        }
        func reply() -> String { main { Activity.shared.shown.reply } }
        /// Types it; what the capsule answers.
        func ask(_ words: String, _ seconds: Double = 3) -> String {
            session.testPicture(0)   // this one: the screen is not photographed
            main { session.testType(words) }
            _ = until(seconds) { main { Activity.shared.shown.you } == Activity.tidy(words) && !reply().isEmpty }
            return reply()
        }
        func kept() -> [String] { main { Activity.shared.record.map { "\($0["kind"] ?? "") : \($0["text"] ?? "")" } } }
        func said(_ to: String) -> [String] { lock.withLock { spoken.value.filter { $0.to == to }.map(\.text) } }
        let titles = ["Dentiste", "Appel avec Léa"], hidden = "(réponse sur l'agenda)"
        func shows(_ text: String) -> Bool { titles.allSatisfy(text.contains) }
        func leaks(_ lines: [String]) -> [String] { lines.filter { line in titles.contains(where: line.contains) } }

        guard opens() else { check("Cerveau prêt", false, "ne démarre pas (\(brain))"); return }
        let other = ask("Combien font un et un ?")
        check("Au lancement et pour une autre demande, l'agenda n'est ni demandé ni lu", other == "Titres vus : 0." && diary.asked + diary.reads == 0, "« \(other) », \(diary.asked)")
        session.testPicture(0)
        main { session.testType("J'ai quoi demain ?") }
        let opened = until(3) { diary.asked == 1 }
        let meanwhile = ask("Combien font deux et deux ?")
        check("Pendant que macOS demande, Talaria répond encore à autre chose", opened && meanwhile == "Titres vus : 0." && diary.reads == 0, "demandé : \(opened), « \(meanwhile) »")
        diary.click(true)
        let tomorrow = ask("J'ai quoi demain ?")
        check("« J'ai quoi demain ? » : la capsule montre les rendez-vous", shows(tomorrow) && tomorrow.hasPrefix("Demain") && diary.asked == 1, "« \(tomorrow) », \(diary.asked) fois")
        let model = ask("Je suis libre demain ?"), sentence = kept().last ?? ""
        check("Une question moins simple passe par le modèle, qui ne voit pas les titres", shows(model) && model.hasPrefix("Voilà : "), "« \(model) »")
        check("Sa phrase est gardée, sans les titres", sentence == "talaria : Voilà : \(hidden).", "« \(sentence) »")
        let after = ask("Tu sais quoi de moi ?")
        check("Ni ensuite", after == "Titres vus : 0.", "« \(after) »")

        // Spoken: the voice hands over before the answer is there, then after, then once more for the same words.
        func hear(_ words: String, _ to: String, after wait: Double, fresh: Bool = true) -> String {
            if fresh { main { Activity.shared.begin() } }
            session.testPicture(0)
            session.testHear(words)
            usleep(useconds_t(wait * 1_000_000))
            session.testDelegate(to)
            _ = until(10) { said(to).contains { $0.contains("Titres vus") || shows($0) } }
            usleep(200_000)   // no voice speaks at the very moment it gets the answer
            return said(to).joined(separator: " | ")
        }
        /// The voice says it with words of its own, and they are written as they are heard.
        func voice(_ words: String) -> [String] { session.testVoice(words); return kept() }
        let early = hear("J'ai quoi demain ?", "a1", after: 0.75), heardEarly = voice("Demain, tu as Dentiste à 14 heures.")
        usleep(2_500_000)
        let held = hear("J'ai quoi demain ?", "a2", after: 2), heardLate = voice("Demain, tu as Appel avec Léa à 16 heures.")
        session.testDelegate("a3")
        _ = until(3) { !said("a3").isEmpty }
        let repeated = said("a3").joined(), heardAgain = voice(" Et Dentiste à 14 heures.")
        check("À voix haute aussi, que la voix passe la main avant ou après la réponse", shows(early) && shows(held) && shows(repeated), "« \(early) » / « \(held) » / « \(repeated) »")
        check("Ce que la voix en dit n'est pas écrit dans la conversation", [heardEarly, heardLate, heardAgain].allSatisfy { $0 == ["you : J'ai quoi demain ?", "talaria : " + hidden] },
              "\(heardEarly) / \(heardLate) / \(heardAgain)")

        // The user says a word meanwhile, and the voice goes on; it comes back to it by itself; it is still at it when another answer is ready.
        _ = hear("J'ai quoi demain ?", "b1", after: 0.75)
        _ = voice("Demain, tu as Dentiste à 14 heures,")
        usleep(2_000_000)
        session.testHear("Ah oui")
        usleep(1_000_000)
        let resumed = voice("et Appel avec Léa à 16 heures.")
        usleep(2_500_000)
        session.testHear("Et après ?")
        usleep(1_000_000)
        let alone = voice("Après, Appel avec Léa à 16 heures.")
        let asked = ["you : J'ai quoi demain ?", "talaria : " + hidden, "you : Ah oui", "talaria : " + hidden]
        check("Un mot dit pendant la réponse, puis « Et après ? » : aucun titre n'est écrit", resumed == asked && alone == asked + ["you : Et après ?", "talaria : " + hidden], "\(resumed) / \(alone)")
        _ = hear("J'ai quoi demain ?", "b2", after: 0.75)
        usleep(1_200_000)
        _ = voice("Demain, tu as Dentiste à 14 heures,")
        _ = hear("Combien font un et un ?", "b3", after: 0.75, fresh: false)
        let across = voice(" et un coup de fil à Léa à 16 heures.")
        usleep(2_500_000)
        _ = hear("Combien font deux et deux ?", "b4", after: 0.75, fresh: false)
        let added = voice("Quatre. Et n'oublie pas ton appel avec Léa.")
        usleep(2_500_000)
        _ = hear("Combien font trois et trois ?", "b5", after: 0.75, fresh: false)
        let six = voice("Six.")
        check("Ni quand la voix en parle encore à la réponse d'après", across.last == "talaria : " + hidden && across.contains("you : Combien font un et un ?")
                && added.last == "talaria : " + hidden && added.contains("you : Combien font deux et deux ?"), "\(across) / \(added)")
        check("Une réponse sur autre chose reste écrite", six.last == "talaria : Six.", "\(six), \(said("b5"))")

        // The voice hands over a request whose answer is already there, however slow this Mac is. None of these words is a title.
        func marks(_ mark: String) -> Int { lock.withLock { traces.value.filter { $0.contains(mark) }.count } }
        func overdue(_ words: String, _ to: String, meanwhile: () -> Void = {}) -> Bool {
            let before = marks("FIN spec-")
            session.testPicture(0)
            session.testHear(words)
            let ready = until(6) { marks("FIN spec-") > before }
            usleep(200_000)
            meanwhile()
            session.testDelegate(to)
            return until(3) { !said(to).isEmpty } && ready && marks("FIN \(to) ") == 0   // else its answer was not kept until then
        }
        let doctor = "Demain, tu vois le médecin à 14 heures."
        func secret(_ lines: [String]) -> Bool { lines.contains("talaria : " + hidden) && !lines.contains { $0.contains("médecin") || $0.contains("coup de fil") } }
        _ = hear("J'ai quoi demain ?", "c1", after: 0.75)
        _ = voice(doctor)
        usleep(2_500_000)
        let sums = overdue("Combien font trois et trois ?", "c2"), counted = voice("Six.")
        check("Même quand la voix passe la main après cette réponse", sums && counted == ["you : J'ai quoi demain ?", "talaria : " + hidden, "you : Combien font trois et trois ?", "talaria : Six."],
              "\(sums), \(counted)")
        main { Activity.shared.begin() }
        let plain = overdue("J'ai quoi demain ?", "c3"), straight = voice(doctor)
        main { Activity.shared.begin() }
        let cut = overdue("J'ai quoi demain ?", "c4") {
            _ = voice("Voyons.")
            usleep(1_000_000)
            let before = marks("simple réaction")
            session.testHear("Ah oui")   // another exchange
            _ = until(2) { marks("simple réaction") > before }
        }
        let between = voice(doctor)
        check("Celle de l'agenda reste cachée alors, un mot dit entre-temps ou non", plain && secret(straight) && cut && secret(between) && between.last == "you : Ah oui", "\(plain), \(straight) / \(cut), \(between)")
        // The voice was cut while it said it; or has not begun to.
        _ = hear("J'ai quoi demain ?", "c5", after: 0.75)
        _ = voice("Demain, tu vois le médecin à 14 heures,")
        usleep(2_500_000)
        let next = overdue("Combien font un et un ?", "c6"), resumes = voice(" et un coup de fil à Léa à 16 heures.")
        main { Activity.shared.begin() }
        session.testPicture(0)
        session.testHear("J'ai quoi demain ?")
        session.testVoice("Je regarde.")
        usleep(750_000)
        session.testDelegate("c7")
        _ = until(6) { !said("c7").isEmpty }
        usleep(1_200_000)
        let waits = overdue("Combien font deux et deux ?", "c8"), begins = voice(doctor)
        check("Et quand la voix a encore à en parler", next && secret(resumes) && waits && secret(begins) && begins.contains("you : Combien font deux et deux ?"), "\(next), \(resumes) / \(waits), \(begins)")

        // What stays: the trace, and the conversation that is kept and copied into Hermes.
        main { Activity.shared.begin() }
        _ = ask("J'ai quoi demain ?")
        let list = kept(), page = main { (Activity.shared.snapshot()["items"] as? [[String: Any]] ?? []).compactMap { $0["text"] as? String } }
        check("La conversation gardée dit qu'il a répondu, sans les titres ; la page de Hermes aussi, qui peut être à l'écran", list == ["you : J'ai quoi demain ?", "talaria : " + hidden] && page == ["J'ai quoi demain ?", hidden], "\(list), \(page)")
        let lines = lock.withLock { traces.value }
        let ends = lines.filter { $0.hasPrefix("FIN ") }, bare = ends.allSatisfy { $0.range(of: "^FIN \\S+ : <\\d+ car\\.>$", options: .regularExpression) != nil }
        check("La trace non plus n'a aucun titre", leaks(lines).isEmpty && !ends.isEmpty && bare && lines.contains { $0.hasPrefix("AGENDA ") }, "\(leaks(lines)), \(lines.suffix(6))")

        // A stage of the plan reads the calendar; and macOS's own question, answered by hand in the middle of a request.
        main { Activity.shared.begin() }
        let prepared = ask("Prépare mon message à Léa"), ticks = main { Activity.shared.stages.map(\.state.rawValue).joined(separator: " ") }
        check("L'étape du plan qui lit l'agenda est cochée comme les autres", shows(prepared) && ticks == "done done done", "« \(prepared) », \(ticks)")
        main { Activity.shared.begin() }
        let gate = session.testWaiting("late")
        session.testBrainSays(["type": "plan", "id": "late", "items": ["Regarder ton agenda", "Ouvrir Mail", "Écrire à Léa"]])
        session.testBrainSays(["type": "stage", "id": "late", "part": 1])
        gate.open()
        session.testBrainSays(["type": "result", "id": "late", "part": 1, "ok": true])
        session.testBrainSays(["type": "stage", "id": "late", "part": 2])
        usleep(700_000)
        let ordered = main { Activity.shared.stages.map(\.state.rawValue).joined(separator: " ") }
        check("Même quand la voix confirme la demande pendant la lecture", ordered == "done doing todo", ordered)
        // Its last stage ends and the request with it, while the main thread is busy.
        main { Activity.shared.begin() }
        session.testWaiting("typed-last").open()
        session.testBrainSays(["type": "plan", "id": "typed-last", "items": ["Ouvrir Mail", "Écrire à Léa", "Regarder ton agenda"]])
        for part in 1...3 {
            session.testBrainSays(["type": "stage", "id": "typed-last", "part": part])
            if part < 3 { session.testBrainSays(["type": "result", "id": "typed-last", "part": part, "ok": true]) }
        }
        main {}
        DispatchQueue.main.async { usleep(300_000) }
        session.testBrainSays(["type": "result", "id": "typed-last", "part": 3, "ok": true])
        session.testBrainSays(["type": "done", "id": "typed-last", "text": "C'est fait."])
        let ticked = main { Activity.shared.stages.map(\.state.rawValue).joined(separator: " ") }
        check("La dernière étape est cochée même si la demande finit aussitôt", ticked == "done done done", ticked)
        _ = session.testWaiting(nil)
        let ran = session.testActions.count, count = diary.asked
        diary.now(nil, [meeting("Dentiste", 1, 14), meeting("Appel avec Léa", 1, 16)])
        main { session.testCloseField(); Activity.shared.begin() }
        session.testPicture(0)
        main { session.testType("Regarde demain, ensuite clique sur A") }
        let asks = until(3) { diary.asked == count + 1 }
        main { session.testCloseField() }
        let patient = !session.testForgotten(after: 200), forgotten = session.testForgotten(after: 301)
        session.testTakeover()
        diary.click(true)
        _ = until(4) { !reply().isEmpty }
        check("Répondre à macOS n'est pas reprendre la main : la suite se fait", asks && Array(session.testActions.dropFirst(ran)) == ["click «A»"] && shows(reply()), "\(session.testActions.dropFirst(ran)), « \(reply()) »")
        check("Cinq minutes sans répondre à macOS ferment la séance, pas avant", asks && patient && forgotten, "200 s : \(!patient), 301 s : \(forgotten)")

        // Refused, then a yes to the offer: the screen, as today.
        diary.now(false, [])
        let closed = ask("J'ai quoi demain ?"), screen = ask("Oui")
        check("Accès refusé : c'est dit, avec l'écran proposé", closed.contains("Je n'ai pas accès à ton agenda") && closed.hasSuffix("Je regarde à l'écran ?") && screen == "Titres vus : 0.", "« \(closed) » → « \(screen) »")
        session.testEnd()
        usleep(300_000)
        diary.now(true, [])
        session.agenda = Agenda(diary.store)   // a Mac where nothing was ever found
        _ = opens()
        let nothing = ask("J'ai quoi demain ?")
        check("Pas d'agenda sur ce Mac : c'est dit aussi", nothing == "Je ne trouve pas d'agenda ici. Je regarde à l'écran ?", "« \(nothing) »")
        let more = ask("J'ai quoi aujourd'hui ?")
        check("Une seule fois : ensuite, l'écran", more == "Titres vus : 0.", "« \(more) »")
        session.testEnd()
    }
}

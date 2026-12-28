import AppKit

/// What is asked with the key held down, done by a brain of its own that has no hands: a question, a page to find, a job for
/// the agent. What needs the screen is asked for, and starts in front on a click; only something to open, or to show, needs no question. Main thread.
final class Work {
    /// In the id of all that comes from here: the way to the Mac is closed to it (SessionController.run).
    static let mark = "behind-"

    struct Request {
        let id: String
        let words: String
        let spot: Spot?
        var began: Date
        var others: [String] = []      // the other ways to write the words
        var more: [String: Any] = [:]  // sent with the words
        var guessed = false            // « Tu veux dire Hermes ? » was a no
        var number: Int { Int(id.dropFirst(Work.mark.count)) ?? 0 }
    }
    /// What the agent was handed, and the brain that started it.
    private struct Job { let brain: BrainProcess; let words: String; let began: Date; var id = ""; var behind = true }

    // The app and the Mac; the self-test puts its own.
    var hands: (_ name: String, _ args: [String: Any], _ id: String) -> [String: Any] = { _, _, _ in [:] }
    /// Starts it in front, with the question of its own these words answer, if any; what is said when it cannot.
    var front: (_ words: String, _ before: [String: Any]) -> String? = { _, _ in nil }
    /// What the brain read as only something to open: what that is on this Mac. Then opens it, in front.
    var opening: (_ gesture: [String: Any]) -> FastCommand? = { _ in nil }
    /// The app they named, when none is called what was written down, and whether it can be no other.
    var hearing: (_ name: String, _ words: String, _ others: [String]) -> (name: String, sure: Bool)? = { _, _, _ in nil }
    var open: (_ words: String, _ command: FastCommand) -> String? = { _, _ in nil }
    /// It may be needed in front in a moment: its brain starts while they read the question.
    var ahead: () -> Void = {}
    /// Stops what the capsule in front does, or is about to do. False: it was doing nothing.
    var stopFront: () -> Bool = { false }
    /// It shows what it is about to do, or asks for a yes; whether these words are that yes.
    var asksInFront: () -> Bool = { Activity.shared.countdown != nil }
    var agreesInFront: (String) -> Bool = { _ in false }
    /// The conversation asks for a yes to what is done here, and these words give it.
    var agreeInFront: () -> Bool = { false }
    /// « Non » to what it asks, or is about to do: the rest goes on.
    var refuseInFront: () -> Void = {}
    var agentInFront: () -> Bool = { Activity.shared.agent }
    /// Nobody is there: nothing is read, nothing is drawn.
    var locked: () -> Bool = Hand.locked
    var makeBrain: () -> BrainProcess = { BrainProcess() }
    var look: () -> Spot = { MacSpot() }
    /// A request is about their window: macOS may have to allow it first.
    var looks: () -> Void = {}
    var clock: () -> Date = { Date() }
    var idle = 600.0  // seconds without a request before its brain is let go
    var readyWithin = 60.0  // how long a request waits for a brain that says nothing

    private unowned let top: Behind
    private var brain: BrainProcess?
    private var made: [String] = []        // what that brain was started with
    private var ready = false
    /// It has said what is protected, since something to open was last found: a site or an app added in Hermes meanwhile is among them. Any thread.
    @Locked private(set) var guardKnown = false
    private var outbox: [[String: Any]] = []
    private var count = 0
    private var latest = ""  // what their last words asked for, or said yes to: the square beside them stops it
    private var given = ""   // the last one that went on in front
    private var showing = "" // the one that only shows where something is: it opens nothing, and acts nowhere
    /// What it shows, drawn over their window.
    let marks = Marks()
    private var opener = 0   // the last one to open something
    private var now: Request? { didSet { tell() } }
    private var next: Request? { didSet { tell() } }
    private var starting: [String: Request] = [:] { didSet { tell() } }  // their yes for the agent is on its way
    private var acting: [(request: Request, stop: Locked<Bool>)] = [] { didSet { tell() } }  // in the page they had, or about to
    private let hand = DispatchQueue(label: "talaria.page", qos: .userInitiated)  // one at a time
    private var jobs: [Job] = [] { didSet { tell() } }
    private var loose = Date.distantPast  // an agent stopped, or lost, may still be at it until then
    private var asked: (what: [String: Any], at: Date)?  // the last answer, when it was a question
    private var sounds = false            // its brain sets the sound without the model, beside what runs
    private var sounded = Date.distantPast   // when it last did, if nothing else was asked since: « encore », « annule » speak of it
    /// Words that may be the sound: its brain says so at once. `otherwise`, they are what they always were; gives what is said then.
    private var beside: [String: (request: Request, otherwise: () -> String?)] = [:]
    private var slept = Date.distantPast
    private var uses = 0

    init(_ top: Behind) {
        self.top = top
        top.held = { [weak self] in self?.held() }  // the window, and the brain gets ready
        top.cancel = { [weak self] in if let self { self.cancel(self.latest) } }
        top.answers = { [weak self] in self?.latest == $0 }
        top.status = { [weak self] in self?.status }
        top.takenBack = { [weak self] id in if let self, self.cancel(id) { self.top.note(L("C'est arrêté.")) } }
        top.amended = { [weak self] card, words in self?.count += 1; self?.amend(card, words) }
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.willSleepNotification, object: nil, queue: .main) { [weak self] _ in
            if let self { self.slept = self.clock() }
        }
        top.take = { [weak self] words in self?.take(words) }  // the second door is open
    }

    // MARK: A request

    private func held() -> Spot {
        if made.first == "" { made = wanted }  // the page had not been told of it yet
        // Another model was chosen on the page: with nothing under way, it starts again with that one.
        if let brain, made != wanted, now == nil, starting.isEmpty, !jobs.contains(where: { $0.brain === brain }) {
            self.brain = nil
            brain.stop()
        }
        if ready { brain?.send(["type": "warm"]) }  // while they speak: the connection may have closed since the last time
        warm()
        rest()
        DispatchQueue.global(qos: .userInitiated).async { _ = AppFinder.installed() }  // the first look is the slow one
        return look()
    }

    private func take(_ words: String) -> String? {
        count += 1
        let after = sounds && clock().timeIntervalSince(sounded) < 10 && (asked?.at ?? .distantPast) <= sounded   // nor has it asked anything since
        sounded = .distantPast
        if picks(words) { return nil }
        let halt = FastPath.stopsAgent(words), stops = FastPath.parse(words) == .stop, no = FastPath.isBareRefusal(words)
        if !halt, let open = top.handed, let said = answers(open, words) { return said.isEmpty ? nil : said }
        if agreesInFront(words) { return L("Réponds devant : clique, ou écris-le.") }
        if halt {
            if stops || asksInFront() && no { _ = stopFront(); return stopAll() ?? L("C'est arrêté.") }
            if let said = stopAgents() { return said }
        } else {  // « non », « annule »: the question, not all that runs
            if asksInFront(), no { refuseInFront(); return L("C'est arrêté.") }
            if let card = top.card, card.read || !stops, let taken = answers(card.slip, card.read, words) { return taken ? nil : L("C'est arrêté.") }
            if stops { return stopLast(after ? words : nil) }
        }
        begin((top.handed ?? top.card?.slip).flatMap { instead($0, words) } ?? words, spot: top.spot, after: after)
        return nil
    }

    /// The question that the open conversation asks: what is written at the top, if anything. Nil: they ask for something else.
    private func answers(_ open: Behind.Slip, _ words: String) -> String? {
        let said = open.said(words)
        // Another text was at the top, or one of its own answers was a question: « oui » may be for that.
        let unsure = top.covered || asked.map { clock().timeIntervalSince($0.at) < 120 } ?? false
        switch said {
        case .yes where !unsure && agreeInFront(): latest = open.id; return ""
        case .yes: return L("Réponds devant : clique, ou écris-le.")
        case .waits, .more, .unclear: return ""
        case .no: refuseInFront(); return L("C'est arrêté.")
        case .otherwise where !unsure: amend(open, words); return ""
        default: return nil
        }
    }

    /// The question that was at the top when the key went down: a yes, or a no (false), said with it held. Nil: they ask for something else.
    private func answers(_ card: Behind.Slip, _ read: Bool, _ words: String) -> Bool? {
        switch card.said(words) {
        case .yes:
            latest = card.id
            Trace.log("DERRIÈRE \(card.id) : oui, touche tenue\(read ? "" : ", mais elle n'était pas lisible : redemandée")")
            if read { top.answer(card.id, .yes) } else { top.bring(card.id) }
            return true
        case .waits, .more, .unclear: top.bring(card.id); return true
        case .otherwise where read: amend(card, words); return true
        case .no:
            Trace.log("DERRIÈRE \(card.id) : non, touche tenue")
            if card.app.isEmpty { top.answer(card.id, .no) }   // a no to the name alone would go on with the request
            drop(card.id)
            return false
        default: return nil
        }
    }

    /// « Non, Obsidian », « non, ouvre Obsidian », to « Tu veux dire Hermes ? »: that one, in the words they asked with. The question goes.
    private func instead(_ card: Behind.Slip, _ words: String) -> String? {
        guard !card.app.isEmpty else { return nil }
        let rest = words.replacingOccurrences(of: "(?i)^(?:(?:non|nan|no|nope|nein|mais|but|pero|aber|plut[oô]t)\\b\\W*)+", with: "", options: .regularExpression), name = Snapper.normalize(rest)
        let named = AppFinder.exact([name]) != nil || hearing(name, rest, [])?.sure == true
        guard named || rest != words else { return nil }
        drop(card.id)
        let first = " \(Snapper.normalize(card.about)) ", now = first.replacingOccurrences(of: " \(card.heard) ", with: " \(rest) ")
        return named && now != first ? now.trimmingCharacters(in: .whitespaces) : rest
    }

    /// « Oui, mais à Paul »: what it asked is asked again, as they want it now.
    private func amend(_ card: Behind.Slip, _ words: String) {
        Trace.log("DERRIÈRE \(card.id) : oui, mais autrement")
        top.withdraw(card.id)
        begin(words, spot: card.spot ?? top.spot, answering: ["said": card.about, "asked": card.line.text, "personal": false])
    }

    /// `after`: the sound was the last thing asked, and it was just now.
    private func begin(_ words: String, spot: Spot?, answering before: [String: Any]? = nil, after: Bool = false) {
        var request = Request(id: "\(Work.mark)\(count)", words: words, spot: spot, began: clock(), others: top.others)
        latest = request.id
        if Work.givesScreen(words) { return start(request) }
        let pending = asked.map { clock().timeIntervalSince($0.at) < 120 } ?? false
        let command = (before != nil || pending) && FastPath.mayAnswer(words) ? nil : FastPath.parse(words)   // « en haut »: where it asked to put it
        if after, case .keys("cmd+z", _)? = command {   // « undo »: the sound, before what they were writing
            return ask(request, after: true) { [weak self] in self?.begin(words, spot: spot); return nil }
        }
        if case .open = command {
            replace(request)
            // The very name, right after the verb. « L'onglet Notes », « un mail », « les photos »: its brain reads those, without the model, and knows the sites,
            // the settings and other names.
            if let name = Work.named(words) {
                if let app = AppFinder.exact([name]) { if opens(request, .open(app.name)) { return } } else if !Work.known(name), hears(request, name) { return }
            }
            request.more["opens"] = true
        } else if let command, let hand = SessionController.hand(for: command) {
            // A simple command skips the brain, not the gate.
            _ = hands(hand.name, hand.args, request.id)
            return askScreen(request)
        } else {
            if let before = before ?? (pending ? asked?.what : nil) { request.more["before"] = before }
            asked = nil
        }
        enter(request, after: after)
    }

    private func enter(_ request: Request, after: Bool = false) {
        if now == nil { return send(request, after: after) }
        guard sounds, request.more["opens"] == nil else { return wait(request) }
        ask(request, after: after) { [weak self] in self?.wait(request); return nil }
    }

    /// The sound waits for no turn, and « annule » just after it is for it: its brain tells whether these words are that.
    private func ask(_ request: Request, after: Bool, otherwise: @escaping () -> String?) {
        beside[request.id] = (request, otherwise)
        post(request, ["beside": true, "after": after])
    }

    private func wait(_ request: Request) {
        if now == nil { return send(request) }   // the one before ended meanwhile
        guard next == nil else { return top.show(notice(request, L("J'en ai déjà deux. Redemande-moi dans un instant."))) }
        next = request
        top.show(doing(request, L("Je finis la demande d'avant, puis je m'occupe de celle-ci.")))
    }

    /// The name in « ouvre X », « ouvre-moi X », right after the verb.
    private static func named(_ words: String) -> String? {
        guard case .open(let name)? = FastPath.parse(words) else { return nil }
        let said = " \(Snapper.normalize(words)) "
        return ["ouvre", "ouvrir", "open"].contains { said.contains(" \($0) \(name) ") } ? name.replacingOccurrences(of: "^(?:moi|vite|up) ", with: "", options: .regularExpression) : nil
    }

    /// The names a brain knows, of a site or of an app elsewhere: kept, as they are needed before one has started.
    static func keep(_ names: Any?) { if let names = names as? [String] { Kept["names"] = names.joined(separator: "|") } }
    /// That name is one of those: its brain reads it.
    private static func known(_ name: String) -> Bool { (Kept["names"] ?? "").split(separator: "|").contains { " \(name) ".contains(" \($0) ") } }

    /// Of two things they asked to open, only the last one is still wanted: the other, if it waits, gives way, and its question does not come back.
    /// False: this is the other.
    @discardableResult private func replace(_ request: Request) -> Bool {
        if request.number < opener { cancel(request.id); return false }
        if request.number > opener { drop("\(Work.mark)\(opener)") }
        opener = request.number
        return true
    }

    /// What is still to come of a request: its turn, its answer or its question. What has begun goes on.
    private func drop(_ id: String) { if now?.id == id || next?.id == id { cancel(id) } else { top.withdraw(id) } }

    /// No app is called what was written down. The one that sounds like it opens when it can be no other; else it is asked for by its name, at once,
    /// with neither the brain nor the model. False: there is none.
    private func hears(_ request: Request, _ name: String) -> Bool {
        guard !request.guessed, let app = hearing(name, request.words, request.others.compactMap(Work.named)) else { return false }
        Trace.log("DERRIÈRE \(request.id) : nom entendu de travers, \(app.sure ? "une seule app possible" : "demandé"), \(request.others.count) autres écritures")
        if app.sure, opens(request, .open(app.name)) { return true }
        top.show(.init(id: request.id, line: .init(mode: .confirm, text: L("Tu veux dire %@ ?", app.name), button: .answers(L("Oui"), L("Non"))), about: request.words, spot: request.spot, app: app.name, heard: name, answer: { [weak self] reply in
            guard let self else { return true }
            var request = request
            if reply == .yes { request.began = self.clock(); return self.opens(request, .open(app.name)) }
            request.guessed = true   // it may be a site, or a folder: its brain, as for any other name
            request.more["opens"] = true
            self.enter(request)
            return true
        }), atOnce: true)
        return true
    }

    /// Only something to open, and it was found: at once, in front, without a question. False: a yes is needed, or something is under way there.
    private func opens(_ request: Request, _ command: FastCommand?) -> Bool {
        guard let command, !top.front().busy || top.handed != nil, !late(request.began) else { return false }
        given = request.id
        guardKnown = false
        if ready { brain?.send(["type": "guard"]) }   // a plugin from before says nothing: the brain in front is waited for
        Trace.log("DERRIÈRE \(request.id) : une ouverture, sans question")
        request.spot?.letGo()
        if let why = open(request.words, command) { top.show(notice(request, why)) }
        return true
    }

    /// Where it is, with its square.
    private func doing(_ request: Request, _ text: String) -> Behind.Slip {
        .init(id: request.id, line: .init(mode: .behind, text: text, button: .stop), stops: { [weak self] in self?.cancel(request.id); return L("C'est arrêté.") })
    }

    private func send(_ request: Request, after: Bool = false) {
        now = request
        post(request, after ? ["after": true] : [:])
        top.works()
    }

    private func post(_ request: Request, _ about: [String: Any] = [:]) {
        var task: [String: Any] = ["type": "task", "id": request.id, "text": request.words, "behind": true, "acts": true, "opens": false, "shows": true]
        if !jobs.isEmpty || agentInFront() { task["agent_busy"] = true }
        task.merge(request.more.merging(about) { $1 }) { $1 }
        outbox.append(task)
        warm()
        flush()
        guard !ready else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + readyWithin) { [weak self, weak brain] in
            guard let self, let brain, brain === self.brain, !self.ready, !self.outbox.isEmpty else { return }
            brain.stop()
            self.died(brain, L("Le cerveau de Talaria ne répond pas. Réessaie dans un instant."))
        }
    }

    private func flush() {
        guard ready, let brain else { return }
        outbox.forEach(brain.send)
        outbox = []
    }

    /// The request under way is over: the one that waits begins.
    private func over() {
        now = nil
        if let request = next { next = nil; top.withdraw(request.id); send(request) }
        top.works()
        rest()
    }

    /// False: nothing of it was left to stop.
    @discardableResult private func cancel(_ id: String) -> Bool {
        marks.clear()
        beside[id] = nil
        let found = id == given || next?.id == id || now?.id == id || starting[id] != nil || acting.contains { $0.request.id == id } || jobs.contains { $0.id == id }
        if id == given { given = ""; _ = stopFront() }
        if next?.id == id { next = nil }
        if let job = jobs.first(where: { $0.id == id }) { _ = stop(job) }
        acting.first { $0.request.id == id }?.stop.withLock { $0 = true }
        if now?.id == id { now?.spot?.letGo() }
        if starting.removeValue(forKey: id) != nil || now?.id == id { outbox.removeAll { $0["id"] as? String == id }; brain?.send(["type": "cancel", "id": id]) }
        if now?.id == id { over() }
        top.withdraw(id)
        return found
    }

    /// « Stop », said with the key held: all of it. What is said, when an agent was at work.
    private func stopAll() -> String? {
        marks.clear()
        given = ""
        beside = [:]
        top.forget()  // put off, a question would only come back
        asked = nil
        ([next, now].compactMap { $0 } + acting.map(\.request)).forEach { cancel($0.id) }  // first the one that would begin
        return stopAgents()
    }

    /// « Annule », « laisse tomber »: the last thing asked, or what waits for a yes. The agent only when there is nothing else.
    /// `after`: these words came right after the sound, which is then that last thing. Nil: its brain puts it back.
    private func stopLast(_ after: String? = nil) -> String? {
        marks.clear()
        let front = stopFront(), request = next ?? now ?? inPage
        acting.forEach { $0.stop.withLock { $0 = true } }  // what is being written or pressed stops too, whatever else is asked
        if let request { cancel(request.id); return L("C'est arrêté.") }
        if let after, !front {
            let request = Request(id: "\(Work.mark)\(count)", words: after, spot: nil, began: clock())
            latest = request.id
            ask(request, after: true) { [weak self] in self?.stopLast() }
            return nil
        }
        let agent = starting[latest] != nil || jobs.contains { $0.id == latest }  // the last thing they said yes to
        if !agent && top.forget() || front { return L("C'est arrêté.") }
        asked = nil
        return stopAgents() ?? L("C'est arrêté.")
    }

    /// The agents, at work or about to be. Nil: there was none.
    private func stopAgents() -> String? {
        guard !starting.isEmpty || !jobs.isEmpty else { return nil }
        starting.keys.forEach { cancel($0) }
        jobs.forEach { _ = stop($0) }
        return L("J'ai arrêté ton agent.")
    }

    private func stop(_ job: Job) -> String {
        jobs.removeAll { $0.brain === job.brain }
        if job.behind { loose = clock().addingTimeInterval(30) }
        job.brain.send(["type": "stop_agent"])
        // It ends the agent, by force if it must, before it goes.
        if job.brain !== brain { DispatchQueue.main.asyncAfter(deadline: .now() + 12) { job.brain.stop() } }
        top.works()
        return L("J'ai arrêté ton agent.")
    }

    /// The page, and an update, know that something is under way.
    private func tell() {
        let busy = now != nil || next != nil || !starting.isEmpty || !acting.isEmpty || !jobs.isEmpty
        if Activity.shared.behind != busy { Activity.shared.behind = busy }
    }

    /// The agent called from here has the errand of any Hermes agent: the app takes none while it is at work.
    var agentAtWork: Bool { !starting.isEmpty || jobs.contains(where: \.behind) || clock() < loose }

    /// Where the work stands.
    private var status: (text: String, stop: () -> String)? {
        if let request = now ?? inPage { return (L("Je m'en occupe : « %@ »", Self.short(request.words)), { [weak self] in self?.cancel(request.id); return L("C'est arrêté.") }) }
        guard let job = jobs.last else { return nil }
        let minutes = Int(clock().timeIntervalSince(job.began) / 60), about = Self.short(job.words)
        return (minutes > 0 ? L("Ton agent travaille depuis %@ min : « %@ »", String(minutes), about) : L("Ton agent travaille : « %@ »", about),
                { [weak self] in self?.stop(job) ?? "" })
    }

    private static func short(_ words: String) -> String { words.count <= 60 ? words : words.prefix(58).trimmingCharacters(in: .whitespaces) + "…" }

    // MARK: Its brain

    private var wanted: [String] { ["model", "provider", "effort"].map { Activity.shared.brain[$0] as? String ?? "" } + [Language.code] }

    /// Started by the first hold and kept: closing the capsule, or a request in front, never touches it.
    private func warm() {
        guard brain == nil else { return }
        let brain = makeBrain()
        self.brain = brain
        made = wanted
        (ready, sounds, sounded, beside) = (false, false, .distantPast, [:])
        listen(to: brain)
        DispatchQueue.global(qos: .userInitiated).async {  // the microphone is opening: finding Hermes may take a moment
            if let error = brain.start() { DispatchQueue.main.async { self.died(brain, error.localizedDescription) } }
        }
    }

    private func listen(to brain: BrainProcess) {
        brain.onMessage = { [weak self, weak brain] message in DispatchQueue.main.async { if let self, let brain { self.said(message, by: brain) } } }
        brain.onExit = { [weak self, weak brain] why in DispatchQueue.main.async { if let self, let brain { self.died(brain, why) } } }
    }

    /// Unused for a while, it goes: the next hold starts another.
    private func rest() {
        uses += 1
        let mine = uses
        DispatchQueue.main.asyncAfter(deadline: .now() + idle) { [weak self] in
            guard let self, self.uses == mine, self.now == nil, self.starting.isEmpty, let brain = self.brain, !self.jobs.contains(where: { $0.brain === brain }) else { return }
            self.brain = nil
            brain.stop()
        }
    }

    /// The capsule closes while the agent it called is at work: its brain stays here until the agent has answered.
    func adopt(_ brain: BrainProcess, _ words: String) {
        DispatchQueue.main.async {  // before anything it says from now on
            self.jobs.append(Job(brain: brain, words: words, began: self.clock(), behind: false))
            self.top.works()
        }
        listen(to: brain)
    }

    /// The app quits.
    func end() {
        ([brain] + jobs.map(\.brain)).forEach { $0?.stop() }
        acting.forEach { $0.stop.withLock { $0 = true } }
        WindowPaper.rest()
    }

    private func said(_ message: [String: Any], by brain: BrainProcess) {
        let kind = message["type"] as? String ?? "", id = message["id"] as? String ?? ""
        if kind == "announce" { return announced(message, by: brain) }
        guard brain === self.brain else { return }
        switch kind {
        case "ready":
            // A plugin from before the held key would take the request for one of the capsule's.
            guard message["behind"] as? Bool == true else { brain.stop(); return died(brain, L("mets le plugin Talaria à jour")) }
            Settings.shared.applyGuard(message["guard"] as? [String: Any])  // before it can ask for a window
            (ready, guardKnown, sounds) = (true, true, (message["gestures"] as? [String])?.contains("sound") == true)
            Work.keep(message["names"])
            Trace.log(String(format: "PRÊT : cerveau de l'arrière-plan, %.2f s", Date().timeIntervalSince(brain.asked)))
            if outbox.isEmpty { brain.send(["type": "warm"]) }  // the connection to its model opens before they have asked
            flush()
        case "timing":
            Trace.model(message)
        case "guard":
            Settings.shared.applyGuard(message["guard"] as? [String: Any])
            guardKnown = true
        case "fatal":
            brain.stop()
            died(brain, message["error"] as? String ?? L("erreur"))
        case "look":
            guard let request = now, request.id == id else { return }
            top.show(doing(request, L("Je regarde ta fenêtre…")))
            looks()
            DispatchQueue.global(qos: .userInitiated).async {
                brain.send((request.spot?.seen() ?? ["hidden": true, "why": "missed"]).merging(["type": "results", "id": id]) { $1 })
            }
        case "wait":  // no network on this computer: written once, for as long as it lasts
            guard let request = now, request.id == id, message["say"] == nil else { return }
            guard let text = message["text"] as? String, !text.isEmpty else { top.withdraw(id); return top.works() }
            top.show(doing(request, text))
        case "action", "actions":  // it has no hands, and here is why it does not matter: the same gate
            guard let request = now, request.id == id else { return }
            for call in message["calls"] as? [[String: Any]] ?? [message["call"] as? [String: Any] ?? [:]] {
                _ = hands(call["name"] as? String ?? "", call["args"] as? [String: Any] ?? [:], id)
            }
            cancel(id)
            askScreen(request)
        case "open":
            guard let request = now, request.id == id else { return }
            guard id != showing else { return brain.send(["type": "results", "id": id, "opened": false]) }
            guard replace(request) else { return }
            let gesture = message["gesture"] as? [String: Any] ?? [:], names = gesture["names"] as? [String] ?? []
            let alone = names.count == 1 && gesture["article"] as? Bool != true && (gesture["url"] as? String ?? "").isEmpty   // a name of nothing it knows
            let command = opening(gesture)
            brain.send(["type": "results", "id": id, "opened": opens(request, command) || command == nil && alone && hears(request, names[0])])
        case "show":
            guard let request = now, request.id == id else { return }
            showing = id
            show(request, message["ids"].map { $0 as? [Int] ?? [] }, for: brain)
        case "done", "error":
            if let detail = message["detail"] as? String { Trace.log("ERREUR MODÈLE \(id) : \(Trace.covered(detail).prefix(300))") }
            if let request = starting.removeValue(forKey: id) { return ended(request, message) }
            if let (request, otherwise) = beside.removeValue(forKey: id) {
                guard message["needs"] as? String == "turn" else { return ended(request, message) }
                return otherwise().map(top.note) ?? ()
            }
            guard let request = now, request.id == id else { return }
            now = nil
            ended(request, message)
            over()
        default: break
        }
    }

    /// Where something is, for a room to see: what their window holds is told, then these numbers of it are drawn around. Nothing is touched.
    private func show(_ request: Request, _ ids: [Int]?, for brain: BrainProcess) {
        let id = request.id, spot = request.spot
        func answer(_ what: [String: Any]) { brain.send(what.merging(["type": "results", "id": id]) { $1 }) }
        if locked() { cancel(id); return }
        guard let spot, !late(request.began) else { return answer(["why": "away"]) }
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let found = ids.map { spot.places(Array($0.prefix(8))) }, there = found == nil ? spot.there() : [:]
            DispatchQueue.main.async {
                guard let self, self.now?.id == id else { return }
                if self.locked() { self.cancel(id); return }
                guard let found else { return answer(there) }
                if let why = found.why { return answer(["why": why]) }
                let count = self.marks.show(found.places, still: found.still)
                Trace.log(String(format: "DERRIÈRE \(id) : \(count) endroit(s) montré(s), %.1f s", self.clock().timeIntervalSince(request.began)))
                answer(["shown": count])
            }
        }
    }

    /// It stopped by itself: nobody is left to do what is being said.
    private func died(_ brain: BrainProcess, _ why: String) {
        if brain === self.brain {
            self.brain = nil
            outbox = []
            var lost: [Request] = Array(starting.values)   // one step at a time: Xcode 16 cannot type the whole sum
            if let now { lost.insert(now, at: 0) }
            lost += beside.values.map(\.request)
            if lost.isEmpty, top.isHeld { lost = [Request(id: "\(Work.mark)held", words: "", spot: nil, began: clock())] }  // they were speaking
            top.drop()
            (starting, beside) = ([:], [:])
            if now != nil { over() }
            lost.forEach { top.show(.init(id: $0.id, line: .init(mode: .error, text: SessionController.refusal(why), button: .close), late: late($0.began))) }
        }
        if let job = jobs.first(where: { $0.brain === brain }) {
            if job.behind { loose = clock().addingTimeInterval(900) }  // nobody is left to end it (AGENT_TIMEOUT_S in brain.py)
            announced(["failed": true, "text": L("Ton agent n'a pas pu finir. Redemande-le-moi et je le relance.")], by: brain)
        }
    }

    // MARK: What comes back

    private func late(_ began: Date) -> Bool { clock().timeIntervalSince(began) > 30 }

    private func notice(_ request: Request, _ text: String) -> Behind.Slip {
        .init(id: request.id, line: .init(mode: .muted, text: text, button: .close))
    }

    private func ended(_ request: Request, _ message: [String: Any]) {
        if let steps = message["act"] as? [[String: Any]] { return act(request, steps, ask: message["ask"] as? Bool == true) }
        if message["choices"] == nil { request.spot?.letGo() }  // the one they pick still speaks of that window
        if message["quiet"] as? Bool == true { return }  // it is open
        if message["needs"] as? String == "screen" { return askScreen(request, reach: message["reach"] as? String ?? "") }
        if message["needs"] as? String == "agent" { return askAgent(request, message["order"] as? String ?? request.words) }
        switch message["agent"] as? String {
        case "started":
            if let brain { jobs.append(Job(brain: brain, words: request.words, began: clock(), id: request.id)) }
            top.withdraw(request.id)
            top.works()
            return top.tellBegun()
        case "busy": return top.show(notice(request, L("Ton agent travaille encore. Redemande-moi quand il a fini.")))
        default: break
        }
        let heard = ["done", "same"].contains(message["gesture"] as? String)
        if heard {
            sounded = clock()
            // A question of its own still waits: the sound was no answer to it.
            if asked == nil, let before = request.more["before"] as? [String: Any] { asked = (before, request.began) }
        }
        let failed = message["type"] as? String == "error", personal = message["personal"] as? Bool == true
        let text = failed ? SessionController.refusal(message["error"] as? String ?? L("erreur")) : Activity.clean(message["text"] as? String ?? "")
        let choices = failed ? [] : Choices.make(message["choices"] as? [[String: Any]] ?? [])
        let before: [String: Any] = ["said": request.words, "asked": ([text] + choices.map { "\($0.id). \($0.title)" }).joined(separator: "\n"), "personal": personal]
        if !failed, Activity.isQuestion(text) || !choices.isEmpty { asked = (before, clock()) }
        Trace.log(String(format: "DERRIÈRE \(request.id) : \(failed ? "échec" : personal ? "réponse prête, à ouvrir d'un clic" : "réponse montrée"), \(text.count) signes, %.1f s", clock().timeIntervalSince(request.began)))
        var slip = Behind.Slip(id: request.id, line: .init(mode: failed ? .error : .muted, text: text, button: choices.isEmpty ? .close : .stop), choices: choices, personal: personal, plain: !failed && !personal && choices.isEmpty, late: late(request.began))
        slip.passing = heard
        if !choices.isEmpty {
            slip.answer = { [weak self] reply in
                if let self, case .pick(let number) = reply, let choice = choices.first(where: { $0.id == number }) {
                    self.count += 1
                    self.begin("\(number). \(choice.title)", spot: request.spot, answering: before)
                }
                return true
            }
        }
        top.show(slip)
    }

    /// Their words are a number or a name of the list, or say that it is none of them.
    private func picks(_ words: String) -> Bool {
        guard let slip = top.asking else { return false }
        let number = Choices.pick(words, among: slip.choices)
        guard number != nil || Choices.isNone(words) else { return false }
        top.withdraw(slip.id)
        asked = nil
        if let number { _ = slip.answer?(.pick(number)) }
        return true
    }

    /// To do in the page they had, behind: at once when it only writes what holds no secret; else after their yes on the card that shows these very steps. What is
    /// not for behind takes the screen, as anything else does.
    private func act(_ request: Request, _ asked: [[String: Any]], ask: Bool) {
        guard request.id != showing, let spot = request.spot, let board = spot.board, let steps = board.steps(asked, ask: ask) else {
            request.spot?.letGo()
            return askScreen(request)
        }
        guard ask || Board.asks(steps) else { return act(request, steps, agreed: false) }
        let shown = clock()
        top.show(.init(id: request.id, line: .init(mode: .confirm, text: board.card(steps), button: .answers(Board.yes(steps), L("Annuler"))), late: late(request.began), about: request.words, kind: Board.kind(steps), spot: spot) { [weak self] reply in
            guard let self, reply == .yes else { spot.letGo(); return true }
            // Ten minutes later, the same names may stand for something else.
            if self.clock().timeIntervalSince(shown) < 600 { self.act(request, steps, agreed: true) } else { spot.letGo(); self.askScreen(request, here: true) }
            return true
        })
    }

    private func act(_ request: Request, _ steps: [Step], agreed: Bool) {
        let stop = Locked(false)
        acting.append((request, stop))
        top.works()
        hand.async { [weak self] in
            let outcome = request.spot?.act(steps, agreed: agreed, stopped: { stop.withLock { $0 } }) ?? .not(.away, done: 0)
            DispatchQueue.main.async { self?.acted(request, steps, outcome, agreed: agreed) }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [weak self] in  // it lasts: its square is there without being asked for
            guard let self, self.inPage?.id == request.id else { return }
            self.top.show(self.doing(request, L("Je m'en occupe : « %@ »", Self.short(request.words))))
        }
    }

    private var inPage: Request? { acting.first { !$0.stop.withLock { $0 } }?.request }

    /// Said once, from what the hand saw. It is never done again by itself.
    private func acted(_ request: Request, _ steps: [Step], _ outcome: Hand.Outcome, agreed: Bool) {
        acting.removeAll { $0.request.id == request.id }
        Trace.log(String(format: "DERRIÈRE \(request.id) : dans la page, \(steps.count) pas, \(outcome), %.1f s", clock().timeIntervalSince(request.began)))
        top.works()
        switch outcome {
        case .not(.refused, done: 0), .not(.deaf, done: 0): askScreen(request, here: agreed)  // they have just clicked: they are looking
        case .not(.stopped, done: 0): top.withdraw(request.id)  // they know: nothing was begun
        default:
            var slip = notice(request, Board.said(outcome, steps))
            slip.plain = true
            slip.late = !agreed && late(request.began)
            top.show(slip)
        }
    }

    private func askScreen(_ request: Request, reach: String = "", here: Bool = false) {
        let text: String
        switch reach {
        case "mail": text = L("D'ici, je n'ai pas accès à tes mails. Je regarde à l'écran ?")
        case "messages": text = L("D'ici, je n'ai pas accès à tes messages. Je regarde à l'écran ?")
        case "calendar": text = L("Ton agenda, je ne le lis que devant toi. Je le fais ?")
        case "files": text = L("D'ici, je n'ai pas accès à tes fichiers. Je regarde à l'écran ?")
        default: text = L("J'ai besoin de l'écran quelques secondes.")
        }
        Trace.log("DERRIÈRE \(request.id) : demande un oui pour l'écran")
        ahead()
        top.show(.init(id: request.id, line: .init(mode: .confirm, text: text, button: .answers(L("Vas-y"), L("Plus tard"))), late: !here && late(request.began), about: request.words, spot: request.spot) { [weak self] reply in
            guard reply == .yes else { return false }
            self?.start(request, anywhere: reach == "calendar", without: ["mail", "messages", "files"].contains(reach))
            return true
        })
    }

    /// What it is to be handed is shown whole, and waits for a yes, also when they asked for their agent.
    private func askAgent(_ request: Request, _ order: String) {
        let text = L("Je confie ça à ton agent ? Il peut se servir de tes comptes sans te redemander.") + "\n" + Judge.shown(order, marks: true)
        Trace.log("DERRIÈRE \(request.id) : demande un oui pour l'agent")
        top.show(.init(id: request.id, line: .init(mode: .confirm, text: text, button: .answers(L("Oui"), L("Non"))), late: late(request.began), about: request.words, spot: request.spot) { [weak self] reply in
            guard reply == .yes, let self else { return true }
            var request = request
            request.more["agent"] = order
            self.latest = request.id
            self.starting[request.id] = request
            self.top.show(self.doing(request, L("Je préviens ton agent…")))  // until it has begun, or cannot
            self.post(request)
            return true
        })
    }

    /// In front, as their own words: first the window they had when they asked. Without it, nothing is done; `anywhere`: it is
    /// not about a window; `without`: it goes on even if that one is gone, as what opens something does.
    private func start(_ request: Request, anywhere: Bool = false, without: Bool = false) {
        given = request.id
        let command = FastPath.parse(request.words), opens = command?.opens == true
        let go = { [weak self] (there: Bool) in
            guard let self, self.given == request.id else { return }  // stopped meanwhile
            if let why = there || without || opens ? self.front(request.words, request.more["before"] as? [String: Any] ?? [:]) : L("Je ne retrouve plus la fenêtre dont tu parlais.") { self.top.show(self.notice(request, why)) }
        }
        // A command is done at once on what is there: nothing would see that the page is another one.
        if let spot = request.spot, !anywhere { spot.comeBack(page: command != nil && !opens, go) } else { go(true) }
    }

    /// « Prends l'écran et… »: they gave it themselves.
    static func givesScreen(_ words: String) -> Bool {
        Snapper.normalize(words).range(of: "^(?:(?:talaria|ok|alors|allez|vas y|please|bitte|por favor) )*(?:prends (?:l ecran|la main|la souris)|(?:take|use) (?:over )?(?:the|my) screen"
                                       + "|take over\\b|(?:toma|coge|usa) la pantalla|(?:nimm|benutze|ubernimm) (?:dir )?den bildschirm)\\b", options: .regularExpression) != nil
    }

    private func announced(_ message: [String: Any], by brain: BrainProcess) {
        guard let at = jobs.firstIndex(where: { $0.brain === brain }) else { return }  // stopped, and said so
        let job = jobs.remove(at: at)
        if brain !== self.brain { brain.stop() }
        top.works()
        rest()
        let failed = message["failed"] as? Bool == true, asleep = failed && slept > job.began
        var text = asleep ? L("Ton agent s'est arrêté pendant la veille. Regarde ce qu'il a déjà fait.") : Activity.clean(Work.unmarked(message["text"] as? String ?? ""))
        guard !text.isEmpty else { return }
        if message["missing"] != nil {
            text = text.prefix(upTo: text.lastIndex(where: \.isWhitespace) ?? text.endIndex).trimmingCharacters(in: .whitespacesAndNewlines) + "…\n" + L("La suite est dans Hermes.")
        }
        Trace.log(String(format: "DERRIÈRE agent : \(failed ? "échec" : "réponse prête"), \(text.count) signes, %.1f s", clock().timeIntervalSince(job.began)))
        top.show(.init(id: "agent \(job.began)", line: .init(mode: failed ? .error : .muted, text: text, button: .close), personal: !failed, late: late(job.began),
                       teaser: L("Ton agent a fini. Clique pour lire sa réponse.")))
    }

    /// The words of an agent without their Markdown, which nothing draws here.
    static func unmarked(_ text: String) -> String {
        var text = text
        for (mark, plain) in [("(?m)^[ \\t]*(?:```.*|(?:[-*_] ?){3,}|\\|?[ :|-]*--[ :|-]*)$\\n?", ""), ("(?m)^[ \\t]*(?:#{1,6}|>)[ \\t]+", ""), ("(?m)^([ \\t]*)[-*+][ \\t]+", "$1• ")] {
            text = text.replacingOccurrences(of: mark, with: plain, options: .regularExpression)
        }
        text = text.components(separatedBy: "\n").map { line in  // a row of a table
            guard line.hasPrefix("|") else { return line }
            return line.split(separator: "|").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }.joined(separator: " · ")
        }.joined(separator: "\n")
        if let read = try? AttributedString(markdown: text, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)) { text = String(read.characters) }
        return text.replacingOccurrences(of: "**", with: "")  // one whose end was cut
    }
}

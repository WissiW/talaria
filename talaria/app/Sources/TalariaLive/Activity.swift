import AppKit
import Combine

/// What Talaria is doing right now, in one place: the capsule on screen and the Talaria page in Hermes both
/// draw from it. Changed and read on the main thread. Kept in memory only, never written to disk.
final class Activity: ObservableObject {
    static let shared = Activity()

    /// `behind`: at work with the microphone closed.
    enum Mode: String { case idle, connecting, listening, speaking, acting, behind, paused, muted, confirm, error }

    /// What the glass of the second door shows, told to it whole: nothing there comes from a conversation.
    struct Line: Equatable {
        /// `answers`: two of them, the yes first.
        enum Button: Equatable { case none, stop, close, answers(String, String) }
        var mode = Mode.muted
        var text = ""
        var yours = false  // the person's own words
        var button = Button.none
        var field = false  // to be answered in writing
        var half = false   // without a notch, at work: the sphere alone, half under the menu bar
        var hears: Bool? = false  // a yes or a no can be said to it, without the key; nil: in a moment
        var asks: Bool { if case .answers = button { return true } else { return false } }
    }
    /// The capsule itself has none.
    @Published var line: Line?
    /// The capsule is kept at the top of the screen instead of where it was put down.
    @Published var atTop = Activity.startsAtTop(Kept["capsuleAtTop"], notch: NSScreen.screens.contains { $0.safeAreaInsets.top > 0 }) {
        didSet { Kept["capsuleAtTop"] = atTop ? "yes" : "no" }
    }
    /// On a Mac with a notch it comes out from there, until it is put down somewhere else.
    static func startsAtTop(_ kept: String?, notch: Bool) -> Bool { kept.map { $0 == "yes" } ?? notch }
    /// Nobody chose yet, and the lid may have been opened or closed since.
    func follow(notch: Bool) {
        guard Kept["capsuleAtTop"] == nil, atTop != notch else { return }
        atTop = notch
        Kept["capsuleAtTop"] = nil
    }

    struct Item: Identifiable {
        let id: Int
        let kind: String      // "you", "talaria", "action", "error"
        var text: String
        var ok = true
        let at = Date()
        var open = true       // words still being added to it
        var turn = 0          // the request it belongs to
        var hidden = false    // words that may hold titles of the user's calendar: shown, not kept (`record`)
    }

    @Published var phase = SessionController.Phase.idle
    @Published var status = ""
    @Published var you = ""
    @Published var said = ""
    @Published var note = ""
    @Published var action = ""
    /// While the model thinks and nothing is done yet: a line that moves on (« Je regarde Notes… », « Je prépare… »),
    /// so the wait reads as attention rather than silence.
    @Published var thinking = ""
    @Published var micOn = true
    @Published var guided = false
    @Published var shortcutTaken = false  // its keys cannot call Talaria: another program, or macOS, holds it
    @Published var paused = false
    @Published var failed = false
    /// An error said during the session (the brain refused, Hermes quota): shown until the next request.
    @Published var problem = ""
    /// The voice dropped and is coming back: said as long as it lasts, whatever ends meanwhile.
    @Published var dropped = false
    /// The computer has no network and the brain waits for it: what to show of the request under way meanwhile.
    @Published private(set) var waiting = ""
    @Published var countdown: (text: String, left: Int, total: Int)? { didSet { if countdown == nil, asking != nil { asking = nil } } }
    /// The countdown waits for a yes, and silence is a no: its number, and the control's own name beside the question.
    @Published var asking: (number: Int, control: String)?
    /// Opened for what was asked with the key held down: at work with its microphone closed, its sphere is grey.
    @Published var given = false
    /// The Hermes agent works in the background on what it was handed.
    @Published var agent = false
    /// One turn after another: an answer is being said, that the stop button cuts first.
    @Published var speaks = false
    /// Something asked with the key held down is under way (Work.swift): the app is not closed for an update.
    @Published var behind = false
    @Published private(set) var items: [Item] = []
    @Published private(set) var speaking = false
    private(set) var startedAt: Date?
    /// The last thing Talaria said or did: words heard are not one.
    var actedAt = Date()
    private(set) var sessionID = 0
    /// The exchange the capsule shows; 0 when it has been read and the capsule is small again.
    @Published private(set) var shownTurn = 0
    private var currentTurn = 0
    private(set) var lastHeard = Date.distantPast
    private var lastSaid = Date.distantPast
    private var silence = 0
    /// The request being worked on (its steps and its answer are its own, whatever is said meanwhile); 0 when none.
    @Published private(set) var workTurn = 0
    private var workID = ""
    private var workAt = Date.distantPast
    /// A result was just handed to the voice: the next words it says answer that request.
    private var answerTurn = 0
    private var answerUntil = Date.distantPast
    private var early = (id: "", turn: 0)   // the last request that ended before the voice confirmed it
    private var sayingTurn = 0
    /// What drives the Mac, as Hermes's brain announced it, and a choice being applied (the Hermes page).
    /// Kept from one launch to the next: at start-up there is no brain yet to say it. Not Hermes's approvals, a safety
    /// setting that may have changed since: the page shows none until they are known. Nor what another profile of Hermes had.
    var brain: [String: Any] = kept() {
        willSet { objectWillChange.send() }
        didSet {
            Kept["brain"] = (try? JSONSerialization.data(withJSONObject: brain.merging(["profile": Origin.now.key]) { $1 })).flatMap { String(data: $0, encoding: .utf8) }
            if brain["color"] as? String != oldValue["color"] as? String { onColor?() }
        }
    }
    static func kept() -> [String: Any] {
        guard let said = HermesBridge.lastJSON(Kept["brain"] ?? ""), Origin.now.owns(said["profile"]) else { return [:] }
        return said.filter { !["approvals", "profile"].contains($0.key) }
    }
    /// Another colour: what is already drawn on the screen takes it.
    var onColor: (() -> Void)?
    @Published var choosing = false
    @Published var choiceError = ""
    @Published var colorError = ""  // apart: a colour is picked at any time, even while another choice is being kept
    @Published var choice = ""  // the last one asked: its error goes beside it
    /// The stages of the request under way, when it takes three or more; still there a moment once it is done.
    @Published private(set) var plan = Plan()
    /// The user did something on screen themselves meanwhile (more than move the mouse): the list folds while they are at it.
    @Published var takenBack = false
    /// What the capsule shows of it: not above a question. It stays while the mouse only moves, the task goes on after.
    var stages: [Plan.Stage] { choices.isEmpty && !failed && countdown == nil && !takenBack && phase == .live ? plan.stages : [] }

    /// The brain asked which one: its question, and the choices shown numbered under it until the user answers.
    @Published private(set) var choices: [Choice] = []
    @Published private(set) var question = ""
    @Published private(set) var picked = 0
    var choiceHint: String { micOn ? L("Dis son numéro ou son nom, ou clique.") : L("Clique, ou rouvre le micro pour répondre.") }
    /// The plugin's version when it is newer than this app, which then has to be built again.
    @Published var update = ""
    /// Whether Talaria opens with the Mac, as macOS has it; nil for a copy that cannot (LoginItem).
    @Published var opensWithMac: LoginItem.State?
    /// The voice model of the latest session, for the Hermes page.
    var model = Kept["model"] ?? "" { didSet { Kept["model"] = model } }

    // Read at each animation frame by the orb; not published, to avoid redrawing everything ten times a second.
    private(set) var micLevel = 0.0
    private(set) var voiceLevel = 0.0
    private var speakingUntil = Date.distantPast
    private var counter = 0
    private var turn = 0
    private var noteTurn = 0

    /// Told after every change (at most once per turn of the main loop): the link to Hermes.
    var onChange: (() -> Void)?
    private var notifying = false
    private var watch: AnyCancellable?

    init() {
        watch = objectWillChange.sink { [weak self] in
            guard let self, !self.notifying else { return }
            self.notifying = true
            DispatchQueue.main.async { self.notifying = false; self.onChange?() }
        }
    }

    var mode: Mode {
        if let line { return line.mode }
        if failed { return .error }
        switch phase {
        case .idle: return .idle
        case .connecting: return .connecting
        case .live: break
        }
        if countdown != nil { return .confirm }
        if paused { return .paused }
        if !action.isEmpty { return given ? .behind : .acting }
        if speaking { return .speaking }
        if workTurn != 0 { return given ? .behind : .acting }
        return micOn ? .listening : .muted
    }

    /// A request is being worked on: the stop button stops it, not the session.
    var busy: Bool { workTurn != 0 || !action.isEmpty }

    /// The session listens and there is nothing to read: the capsule is the sphere alone.
    var restsAsSphere: Bool {
        if let line { return line.half || line.text.isEmpty && line.button == .none }
        return phase == .live && words.text.isEmpty && choices.isEmpty && stages.isEmpty && countdown == nil && !failed
    }

    static func main(_ work: @escaping (Activity) -> Void) {
        if Thread.isMainThread { work(shared) } else { DispatchQueue.main.async { work(shared) } }
    }

    // MARK: Session

    func begin() {
        turn += 1
        you = ""; said = ""; note = ""; action = ""
        countdown = nil; failed = false; paused = false; speaking = false; problem = ""; dropped = false; waiting = ""; given = false
        items = []; dates = [:]; titles = []; datedAt = .distantFuture; hush = false
        plan = Plan()
        dropChoices()
        workTurn = 0; workID = ""; answerTurn = 0; answerUntil = .distantPast; early = ("", 0); sayingTurn = 0; agent = false
        currentTurn = 0; shownTurn = 0; lastHeard = .distantPast; lastSaid = .distantPast
        let now = Date()
        startedAt = now
        actedAt = now
        sessionID = Int(now.timeIntervalSince1970 * 1000)
    }

    func ended() {
        action = ""; countdown = nil; paused = false; speaking = false; workTurn = 0; workID = ""; dropped = false; waiting = ""; agent = false
        micLevel = 0; voiceLevel = 0
        plan = Plan()
        dropChoices()
        if startedAt != nil { closeTurn() }
        startedAt = nil
    }

    /// The session shown last was erased on the page.
    func erased(_ which: String) {
        guard which == "all" || which == String(sessionID) else { return }
        items = []
        you = ""; said = ""; note = ""; problem = ""
    }

    /// What is kept of the conversation, on this Mac and in Hermes: in the place of an answer that holds titles of the user's
    /// calendar, what the brain gave for it. The voice says that answer with its own words, and knows it until the session ends:
    /// from then on, only its answers to other requests are kept (`hush`), and none of them with such a title in it.
    var record: [[String: Any]] {
        func secret(_ item: Item) -> Bool {
            item.hidden || dates[item.turn] != nil || item.at > datedAt && titles.contains { item.text.localizedStandardContains($0) }
        }
        let said = items.filter { $0.kind == "talaria" }
        var told = Set(said.filter { !secret($0) }.map(\.turn))   // a turn with an answer to keep needs nothing in the place of the rest
        return items.compactMap { item in
            guard item.kind == "talaria", secret(item) else { return Self.plain(item) }
            return told.insert(item.turn).inserted ? Self.plain(item).merging(["text": dates[item.turn] ?? L("(réponse sur l'agenda)")]) { $1 } : nil
        }
    }
    private var dates: [Int: String] = [:]   // by turn
    private var titles = Set<String>()       // those the brain was given
    private var datedAt = Date.distantFuture // the first such answer of the session
    private var hush = false                 // the voice may be speaking of the calendar

    /// The answer about to be said to this request holds such titles.
    func dated(_ id: String, _ kept: String) {
        let turn = id == workID && workTurn != 0 ? workTurn : currentTurn
        dates[turn] = kept
        datedAt = min(datedAt, Date())
        (answerTurn, answerUntil) = (turn, Date().addingTimeInterval(8))
    }

    /// What the brain is told of the calendar.
    func read(_ answer: [String: Any]) {
        titles.formUnion((answer["events"] as? [[String: Any]] ?? []).compactMap { $0["title"] as? String }.filter { $0.count > 2 })
    }

    private func keep() {
        guard startedAt != nil else { return }
        let brainName = (brain["engine"] as? String) == "gemini" ? "" : brain["model"] as? String ?? ""
        History.save(id: sessionID, ended: Date(), voice: model, brain: brainName, items: record)
    }

    private static func plain(_ item: Item) -> [String: Any] {
        ["id": item.id, "turn": item.turn, "kind": item.kind, "ok": item.ok, "at": Int(item.at.timeIntervalSince1970 * 1000),
         "text": item.kind == "you" ? tidy(item.text) : item.kind == "talaria" ? clean(item.text) : item.text.trimmingCharacters(in: .whitespacesAndNewlines)]
    }

    /// What was heard, as one would write it: no "euh", no missing or stray space, a capital.
    static func tidy(_ heard: String) -> String {
        var text = heard.replacingOccurrences(of: "(?i)(?<![\\p{L}’'-])(euh+|heu+|hum+)(?![\\p{L}’'-])[ ,…]*", with: "", options: .regularExpression)
        text = text.replacingOccurrences(of: "»(?=\\p{L})", with: "» ", options: .regularExpression)
        text = text.replacingOccurrences(of: "[ \\t]+(?=[.,…])", with: "", options: .regularExpression)  // "Super . Fin"
        text = text.replacingOccurrences(of: "[ \\t\\n]{2,}", with: " ", options: .regularExpression)
        text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        return text.prefix(1).uppercased() + text.dropFirst()
    }

    /// What the voice said, as it reads: no sign left at the start ("— Ah", ". J'y vais"), no blank run. The minus of a
    /// number stays ("-12 °C", "–12 °C", "-€45"), and the point of ".5".
    static func clean(_ said: String) -> String {
        var text = said.replacingOccurrences(of: "[ \\t]*\\n\\s*", with: "\n", options: .regularExpression)
        text = text.replacingOccurrences(of: "[ \\t]{2,}", with: " ", options: .regularExpression)
        text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        return text.replacingOccurrences(of: "^(?:[,;:—\\s]|[–-](?!\\p{Sc}?\\s?[.,]?\\d)|[–-](?=\\s)|\\.(?!\\d))+", with: "", options: .regularExpression)
    }

    /// "merci !" + "Salut Otsoa" → "merci ! Salut Otsoa": two sentences given back to back keep their space.
    static func spaced(after previous: String, _ text: String) -> String {
        guard let last = previous.last, ".!?…".contains(last), let first = text.first, first.isLetter else { return text }
        return " " + text
    }

    /// "Je rem" then "onte un peu.": the rest of a word, never a new paragraph.
    static func continues(_ previous: String, with text: String) -> Bool {
        guard let last = previous.last, last.isLetter, let first = text.first else { return false }
        return first.isLetter && first.isLowercase
    }

    // MARK: The request being worked on

    func working(_ id: String) {
        thinking = ""
        if id != plan.request { plan = Plan() }
        if id != workID { problem = ""; waiting = "" }  // an error of the request before, told while this one was being said
        if !choices.isEmpty { dropChoices(after: 0.35) }  // the picked one lights up first
        if id != workID || workTurn == 0 { workTurn = currentTurn }
        workID = id
        workAt = Date()
        if workTurn != 0 { shownTurn = workTurn }
        whenQuiet()
    }

    /// It ended; `answering` when the voice is about to say its result.
    func worked(_ id: String, answering: Bool = true) {
        guard id == workID else { if answering { early = (id, currentTurn) }; return }   // the exchange `dated` has just told it by
        if answering, workTurn != 0 { answerTurn = workTurn; answerUntil = Date().addingTimeInterval(8) }
        workTurn = 0; workID = ""; waiting = ""
    }

    /// It ended before the voice confirmed it, which is given its answer only now: the next words are that answer. Not when they may still
    /// be about the calendar, its own answer yet to be said, however long ago it was given, or cut in the middle of a sentence.
    func handed(_ id: String) {
        guard id == early.id, answerUntil == .distantPast || dates[answerTurn] == nil, !(hush && midSentence) else { return }
        (answerTurn, answerUntil) = (early.turn, Date().addingTimeInterval(8))
    }

    /// The voice's last words do not end a sentence: « tu vois le Dr. » does not either.
    private var midSentence: Bool {
        let last = items.last { $0.kind == "talaria" }?.text.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        return !".!?…".contains(last.last ?? ".") || last.range(of: "(?<![\\p{L}.])(Dr|Pr|Prof|M|Mr|Mrs|Ms|Mme|Mlle|St|Ste)\\.$", options: .regularExpression) != nil
    }

    func waits(_ id: String, _ text: String) { if id == workID { waiting = text } }

    // MARK: The plan

    func planned(_ id: String, _ items: [String], why: String) { plan.update(id, items, why: why) }
    func stageBegins(_ part: Int, of id: String) { if plan.request == id { plan.begins(part) } }
    func stageEnded(_ ok: Bool?, went: Bool = false, of id: String) { if plan.request == id { plan.ended(ok, went: went) } }
    func dropPlan() { plan = Plan() }

    /// The request is done: the ticks stay in view a moment, then the list folds.
    func finishPlan(_ id: String) {
        guard plan.request == id, !plan.stages.isEmpty else { return }
        plan.finish()
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            if self?.plan.request == id, self?.workID != id { self?.plan = Plan() }
        }
    }

    // MARK: Choices

    func offer(_ text: String, _ list: [Choice]) {
        question = Self.clean(text)
        picked = 0
        plan = Plan()
        choices = list
    }

    /// The one picked lights up for a moment before the choices go.
    func pick(_ number: Int) { picked = number }

    func dropChoices() {
        guard !choices.isEmpty || !question.isEmpty else { return }
        choices = []; question = ""; picked = 0
    }

    /// After the picked one has lit up; not if other choices came meanwhile.
    func dropChoices(after seconds: Double) {
        let shown = choices
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { [weak self] in
            if self?.choices == shown { self?.dropChoices() }
        }
    }

    // MARK: Words and actions

    /// The voice gives words with no sign of where a request ends. A new one starts when the previous was answered
    /// or acted on and the user speaks again after a pause: trailing words of the same sentence still join it.
    func heard(_ text: String) {
        let now = Date()
        let answered = items.last.map { $0.kind != "you" } ?? false  // answered or acted since, whichever request it was for
        let pause = now.timeIntervalSince(lastHeard)
        if currentTurn == 0 || (answered && pause > 1.8) || pause > 8 { newRequest() }
        lastHeard = now
        if you.isEmpty { said = ""; note = "" }
        you = String((you + text).suffix(400))
        append("you", text, currentTurn)
        // A word dropped while Talaria works does not take the place of what it is doing.
        if workTurn == 0 && answerUntil < now { shownTurn = currentTurn }
        whenQuiet()
    }

    /// A request typed by the user: always one of its own.
    func asked(_ text: String) {
        newRequest()
        heard(text)
        lastHeard = .distantPast
    }

    private func newRequest() {
        for index in items.indices { items[index].open = false }
        counter += 1
        currentTurn = counter
        turn += 1
        pendingClear = false
        you = ""; said = ""; problem = ""
    }

    func says(_ text: String) {
        let now = Date()
        actedAt = now
        if currentTurn == 0 { newRequest() }
        // The rest of a word cut between two pieces ("Je rem" + "onte un peu.") goes where the word began, even when
        // a step was shown in between.
        if now.timeIntervalSince(lastSaid) < 2.5, let index = items.lastIndex(where: { $0.kind == "talaria" }),
           Self.continues(items[index].text, with: text) {
            items[index].text = String((items[index].text + text).suffix(1_200))
            said = String((said + text).suffix(600))
            lastSaid = now
            whenQuiet()
            return
        }
        // Two answers (before and after the action, or after a silence) are two paragraphs, not one run-on line.
        let due = answerUntil > now
        if due || sayingTurn == 0 || now.timeIntervalSince(lastSaid) > 2.5 || items.last?.kind == "action" {
            let goesOn = hush && now.timeIntervalSince(lastSaid) < 2.5 && midSentence   // the same sentence, another answer ready meanwhile
            for index in items.indices where items[index].kind == "talaria" { items[index].open = false }
            said = ""
            sayingTurn = due ? answerTurn : currentTurn
            hush = !dates.isEmpty && (!due || dates[sayingTurn] != nil || goesOn)
            answerUntil = .distantPast
        }
        lastSaid = now
        let open = items.last { $0.kind == "talaria" && $0.turn == sayingTurn && $0.open }?.text ?? ""
        let piece = Self.spaced(after: open, text)
        said = String((said + piece).suffix(600))
        append("talaria", piece, sayingTurn)
        if workTurn == 0 || sayingTurn == workTurn { shownTurn = sayingTurn }
        whenQuiet()
    }

    var patience = 45.0
    /// Told by the session: this request is the one it is on.
    var underWay: (String) -> Bool = { _ in false }

    /// GPT-Live never says that a turn is over: it is, once nothing has been said or done for a moment.
    private func whenQuiet() {
        silence += 1
        let mine = silence
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            guard let self, self.silence == mine, self.startedAt != nil else { return }
            if self.countdown != nil { self.workAt = Date() }  // a question waits for the user, not the request
            // A request whose end was never told is forgotten; not one that searches the web or waits for a slow model.
            if self.workTurn != 0, Date().timeIntervalSince(self.workAt) > self.patience, !self.underWay(self.workID) { self.workTurn = 0; self.workID = "" }
            if self.workTurn != 0 || self.speaking || !self.action.isEmpty || self.countdown != nil { self.whenQuiet() } else { self.closeTurn() }
        }
    }

    /// The turn is over: its words stay readable for a while, then the capsule goes back to its small size.
    func closeTurn() {
        for index in items.indices { items[index].open = false }
        turn += 1
        let closed = turn, shown = (you, said)
        let reading = min(12, max(4, Double(said.count) / 14))
        pendingClear = true
        keep()
        guard !Activity.isQuestion(self.shown.reply) else { return }  // a question waits for its answer: the next request replaces it
        DispatchQueue.main.asyncAfter(deadline: .now() + reading) { [weak self] in
            guard let self, self.turn == closed, self.you == shown.0, self.said == shown.1 else { return }
            self.you = ""; self.said = ""; self.pendingClear = false; self.shownTurn = 0
        }
    }
    private var pendingClear = false

    /// Talaria asked something, with or without choices: the capsule stays open for the answer.
    static func isQuestion(_ text: String) -> Bool {
        let end = text.trimmingCharacters(in: .whitespacesAndNewlines.union(CharacterSet(charactersIn: "»\"”'’)]")))
        return end.hasSuffix("?") || end.hasSuffix("？")
    }

    /// First words of a new turn replace the previous turn's.
    func openTurnIfNeeded() {
        guard pendingClear else { return }
        pendingClear = false
        turn += 1
        you = ""; said = ""
    }

    /// What the capsule shows: the request, the latest steps, then the answer. "I'm on it" gives way to the first
    /// step, and a step that had to be done again to the one that worked.
    var shown: (you: String, steps: [Item], hidden: Int, reply: String) {
        guard shownTurn != 0 else { return ("", [], 0, "") }
        let mine = items.filter { $0.turn == shownTurn }
        let worked = mine.lastIndex { $0.kind == "action" && $0.ok } ?? -1
        let steps = mine.enumerated().filter { $1.kind == "action" && ($1.ok || $0 > worked) }.map(\.element)
        let acted = mine.lastIndex { $0.kind == "action" } ?? -1
        let reply = !action.isEmpty ? "" : mine.enumerated().filter { $1.kind == "talaria" && $0 > acted }
            .map { Self.clean($1.text) }.filter { !$0.isEmpty }.joined(separator: "\n")
        return (Self.tidy(mine.last { $0.kind == "you" }?.text ?? ""), Array(steps.suffix(3)), max(0, steps.count - 3), reply)
    }

    /// The one thing the capsule gives to read: a question or a problem first, then what is being done, then the
    /// answer, then your own words while you speak. Nothing while it listens.
    var words: (text: String, yours: Bool, reply: Bool) {
        if let line { return (line.text, line.yours, line.button == .close) }
        if let countdown { return (countdown.text + (asking.map { $0.control.isEmpty ? "" : " — " + $0.control } ?? ""), false, false) }
        if failed || paused { return (status, false, false) }
        if dropped { return (L("Reconnexion…"), false, false) }  // the voice dropped: say so, never a mute sphere
        if phase != .live { return (status, false, false) }
        if !waiting.isEmpty { return (waiting, false, false) }
        if !problem.isEmpty { return (problem, false, false) }
        if !note.isEmpty { return (note, false, false) }
        if !action.isEmpty { return (action, false, false) }
        if !choices.isEmpty { return (question, false, false) }
        let now = shown
        if !now.reply.isEmpty { return (now.reply, false, true) }
        // Between two steps the last one stays: one steady line.
        if workTurn != 0 { return (now.steps.last.flatMap { $0.ok ? $0.text : nil } ?? (thinking.isEmpty ? L("Je m'en occupe…") : thinking), false, false) }
        if !now.you.isEmpty { return (now.you, true, false) }
        return (micOn ? "" : L("Micro coupé"), false, false)
    }

    func show(note text: String, seconds: Double) {
        noteTurn += 1
        let mine = noteTurn
        note = text
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { [weak self] in
            if self?.noteTurn == mine { self?.note = "" }
        }
    }

    func add(_ kind: String, _ text: String, ok: Bool = true) {
        actedAt = Date()
        counter += 1
        var item = Item(id: counter, kind: kind, text: text)
        item.ok = ok
        item.open = false
        item.turn = workTurn != 0 ? workTurn : currentTurn
        items.append(item)
        trim()
        if kind == "action" { workAt = Date(); shownTurn = item.turn; whenQuiet() }
        if kind == "error" { keep() }
    }

    private func trim() { if items.count > 600 { items.removeFirst(items.count - 600) } }

    private func append(_ kind: String, _ text: String, _ turn: Int) {
        let joins: (Item) -> Bool = { $0.kind == kind && $0.turn == turn && ($0.open || kind == "you") }
        if let index = items.lastIndex(where: joins) {
            items[index].text = String((items[index].text + text).suffix(1_200))
        } else if !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            counter += 1
            var item = Item(id: counter, kind: kind, text: text)
            item.turn = turn
            item.hidden = kind == "talaria" && hush
            items.append(item)
            trim()
        }
    }

    // MARK: Sound

    func mic(_ level: Double) { micLevel = max(level, micLevel * 0.82) }

    func voice(_ level: Double, seconds: Double) {
        voiceLevel = level
        speakingUntil = Date().addingTimeInterval(seconds + 0.25)
        if !speaking { speaking = true }
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds + 0.3) { [weak self] in
            guard let self, self.speaking, Date() >= self.speakingUntil else { return }
            self.speaking = false; self.voiceLevel = 0
        }
    }

    func voiceCut() { speaking = false; voiceLevel = 0; speakingUntil = .distantPast }

    // MARK: For Hermes

    /// `permissions`: just asked, else macOS is asked here.
    func snapshot(permissions: [String: Bool]? = nil) -> [String: Any] {
        var out: [String: Any] = [
            "running": true, "mode": (mode == .behind ? .acting : mode).rawValue, "phase": "\(phase)", "status": dropped && !failed ? L("Reconnexion…") : waiting.isEmpty ? status : waiting, "mic": micOn, "guided": guided,
            "you": you.trimmingCharacters(in: .whitespaces), "said": said.trimmingCharacters(in: .whitespaces),
            "note": note, "action": action, "model": model, "turn": shownTurn,
            "confirm_seconds": Int(Settings.shared.data.confirmSeconds.rounded()),
            "version": Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "",
            "update": update, "permissions": permissions ?? Permissions.state(),
            "items": Array(record.suffix(120)),   // the page may be in the next picture of the screen
            "brain": brain, "choosing": choosing, "choice": choice, "choice_error": choiceError, "color_error": colorError,
            "plan": plan.stages.map { ["text": $0.text, "state": $0.state.rawValue] }, "why": plan.why,
            "place": atTop ? "top" : "free",
            "choices": choices.map { ["title": $0.title, "detail": $0.detail] }, "question": question,
            "hello": Settings.shared.data.hello, "keys": HotKey.id, "shortcuts": HotKey.offered.map(\.id),
        ]
        if shortcutTaken { out["shortcut"] = NSNull() }
        if let opensWithMac { out["autostart"] = opensWithMac.rawValue }
        if let startedAt { out["started_at"] = Int(startedAt.timeIntervalSince1970 * 1000) }
        if let countdown {
            var shown: [String: Any] = ["text": countdown.text, "left": countdown.left, "total": countdown.total]
            if let asking { shown["ask"] = asking.number; shown["control"] = asking.control }
            out["countdown"] = shown
        }
        if agent { out["agent"] = true }
        if behind { out["behind"] = true }
        return out
    }

    /// "cmd+shift+t" as on the keyboard: ⌘⇧T.
    static func keys(_ combo: String) -> String {
        let signs = ["cmd": "⌘", "command": "⌘", "meta": "⌘", "shift": "⇧", "alt": "⌥", "option": "⌥", "opt": "⌥", "ctrl": "⌃", "control": "⌃",
                     "return": "↩", "enter": "↩", "tab": "⇥", "escape": "⎋", "esc": "⎋", "delete": "⌫", "backspace": "⌫",
                     "up": "↑", "down": "↓", "left": "←", "right": "→"]
        return combo.lowercased().split(separator: "+").map { key in
            let key = key.trimmingCharacters(in: .whitespaces)
            return signs[key] ?? (key.count == 1 ? key.uppercased() : key)
        }.joined()
    }

    /// An action as Talaria would say it. What is typed is never repeated.
    /// The words of a search address (q=, query=, search_query=, p=), for the capsule: nil for any other page.
    static func searched(_ url: URL) -> String? {
        let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
        guard let value = items.first(where: { ["q", "query", "search_query", "p"].contains($0.name) })?.value else { return nil }
        let words = value.replacingOccurrences(of: "+", with: " ").trimmingCharacters(in: .whitespaces)
        return words.isEmpty ? nil : String(words.prefix(60))
    }

    static func describe(_ name: String, _ args: [String: Any], _ result: [String: Any] = [:]) -> String {
        func text(_ key: String) -> String? {
            let value = (args[key] as? String)?.trimmingCharacters(in: .whitespaces) ?? ""
            return value.isEmpty ? nil : String(value.prefix(60))
        }
        let target = (result["clicked"] as? String) ?? text("label")
        func on(_ known: String, _ unknown: String) -> String { target.map { L(known, $0) } ?? L(unknown) }
        switch name {
        case "click": return on("Je clique sur « %@ »", "Je clique")
        case "double_click": return on("Je double-clique sur « %@ »", "Je double-clique")
        case "right_click": return on("Je fais un clic droit sur « %@ »", "Je fais un clic droit")
        case "open_app" where text("name") == "com.apple.systempreferences": return L("J'ouvre les réglages")
        case "open_app": return L("J'ouvre %@", text("name") ?? L("l'app"))
        case "open_url":
            let address = URL(string: text("url") ?? "")
            if address?.scheme == "x-apple.systempreferences" { return L("J'ouvre les réglages") }
            if let words = address.flatMap(Self.searched) { return L("Je cherche « %@ »", words) }  // not « J'ouvre www.google.com »
            return L("J'ouvre %@", address?.host ?? L("la page"))
        case "type_text": return L("J'écris")
        case "press_keys": return L("J'appuie sur %@", text("keys").map(Self.keys) ?? L("une touche"))
        case "scroll": return L(["up": "Je remonte", "down": "Je descends"][text("direction") ?? ""] ?? "Je fais défiler")
        case "drag": return on("Je fais glisser « %@ »", "Je fais glisser")
        case "point", "draw": return on("Je te montre « %@ »", "Je te montre à l'écran")
        case "show_text": return L("J'affiche un message")
        case "ask_agent": return L("Je confie ça à ton agent")
        default: return name.replacingOccurrences(of: "_", with: " ")
        }
    }
}

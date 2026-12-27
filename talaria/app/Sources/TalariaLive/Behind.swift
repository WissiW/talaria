import AppKit
import Carbon
import Combine

/// The second door: the key held down. The sphere comes down at the top of the screen, listens as long as the key is down,
/// shows the words it understood and hands them over. Nothing here touches the person's window.
final class Behind {
    /// Does what was asked, behind, and gives what there is to say at once. Without it this door is closed: the key is the
    /// short press alone, at once.
    var take: ((String) -> String?)?
    /// Whether this is about their last words.
    var answers: (_ id: String) -> Bool = { _ in true }
    /// The square beside their words was pressed: what was just handed over is not to be done.
    var cancel: () -> Void = {}
    /// The key has become a hold: gives the window they have in front, the one they speak of.
    var held: () -> Spot? = { nil }
    /// What is being done behind, in words, and what stops it: nil when nothing is.
    var status: () -> (text: String, stop: () -> String)? = { nil }

    // What the capsule in front does meanwhile.
    /// `pressed`: when the key went down.
    var press: (_ pressed: Date) -> Void = { _ in }
    /// The open conversation hears nothing of what is said to the top; `shown`: its capsule says so.
    var hush: (_ on: Bool, _ shown: Bool) -> Void = { _, _ in }
    /// They are speaking to the top, or their words are being written: they may be « stop ».
    var listens: (Bool) -> Void = { _ in }
    /// Kept at the top, it leaves its place.
    var aside: (Bool) -> Void = { _ in }
    /// It is open, and it is doing something: acting, or asking.
    var front: () -> (open: Bool, busy: Bool) = {
        let shared = Activity.shared
        return (shared.phase != .idle, shared.busy || shared.countdown != nil || !shared.choices.isEmpty)
    }

    // The Mac; the self-test puts its own.
    var makeEar: () -> Ear = { MacEar() }
    /// Why a yes cannot be said without the key here. Nil: it can.
    lazy var deaf: () -> String? = { [weak self] in
        if self?.micOff() == true { return "micro coupé" }  // they do not want to be heard
        let ours = (CGSessionCopyCurrentDictionary() as? [String: Any])?[kCGSessionOnConsoleKey as String] as? Bool ?? true
        if !ours || Hand.locked() || CGDisplayIsAsleep(CGMainDisplayID()) != 0 { return "personne devant l'écran" }
        guard #available(macOS 14.2, *) else { return "ce macOS ne dit pas qui joue du son" }
        return MacEar.ready ? nil : "pas de reconnaissance vocale ici"
    }
    /// They cut the microphone of the conversation: their choice, not what its capsule shows during a silent errand.
    var micOff: () -> Bool = { false }
    /// A page, a film or a call could say « oui »: what is heard while the Mac plays sound is nobody's.
    var noisy: () -> Bool = { OtherSound.plays }
    var now: () -> TimeInterval = { GetCurrentEventTime() }  // the clock of the key's own events
    var isDown: () -> Bool = { CGEventSource.keyState(.combinedSessionState, key: CGKeyCode(Settings.shared.data.hotKeyCode)) }
    /// The person has just let go of the key and waits for the field: it takes the keyboard.
    lazy var openField: () -> Void = { [weak self] in self?.pill.write(takeKeys: true) }
    /// Seconds since the last key or click, wherever it went.
    var touched: () -> TimeInterval = {
        min(CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .keyDown),
            CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .leftMouseDown))
    }
    /// Seconds since the last key, wherever it went.
    var keyed: () -> TimeInterval = { CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .keyDown) }
    /// The same, when it came after the shortcut was let go, or after what they wrote here: they are typing elsewhere.
    private var typed: TimeInterval? { let ago = keyed(); return ago < now() - max(key.began + key.lasted, sentAt) - 0.05 ? ago : nil }
    private var sentAt: TimeInterval = 0
    /// An app has the whole screen.
    var fullScreen: () -> Bool = { NSApp.currentSystemPresentationOptions.contains(.fullScreen) }
    /// How long what is written stays: 1 as it is, less in the self-test.
    var pace = 1.0

    let activity = Activity()
    let pill: Pill
    private let key = HeldKey()
    private var timer: Timer?
    private var ears: [Int: Ear] = [:] {  // until their words have come
        didSet { if ears.isEmpty != oldValue.isEmpty { listens(!ears.isEmpty) } }
    }
    private var spots: [Int: Spot] = [:]  // the window each hold spoke of
    private(set) var spot: Spot?          // the one of the words handed over
    private(set) var others: [String] = []  // the other ways to write them
    private var listening: Ear?           // the one whose microphone is open: only while the key is down
    private var soundAt: TimeInterval = 0
    private var loudest = 0.0             // what it heard at most
    /// Louder than this, it may be a word. Low on purpose, a third of what counts as a voice in a conversation: a noise taken for a
    /// word costs a second at most, a « stop » taken for silence would be lost.
    private static let voice = 0.005
    /// The last hold was let go so soon that it is a short press, unless a word comes of what was heard.
    private var brief = false
    private var before = (own: false, open: false)  // what a short press would have found, had it not been held
    private var holds: [Int: Double] = [:]  // those whose end is not in the trace yet: how long, 0 while the key is down
    private var early: String?            // it was over before the key came up
    private var turn = 0                  // the last hold: what an older one still says is not shown
    private var shown = 0                 // what is written now; a wait for older words does nothing
    private var stops: (() -> String)?    // what the square beside it stops, and what is said then
    private let edge: NotchEdge

    init(edge: NotchEdge = .shared) {
        self.edge = edge
        pill = Pill(activity: activity, second: true, edge: edge)
        key.tell = { [weak self] step in self?.follow(step) }
        pill.onStop = { [weak self] in self?.stop() }
        pill.onClose = { [weak self] in self?.tuck(); self?.pill.releaseKeys() }  // a sphere that waits may take its place
        pill.onOpen = { [weak self] in self?.opened() }
        pill.onYes = { [weak self] _ in self?.clicked(.yes, "d'un clic") }
        pill.onCancel = { [weak self] in self?.reply(.no, "d'un clic") }
        pill.onChoose = { [weak self] number in self?.clicked(.pick(number)) }
        pill.onSubmit = { [weak self] text, _ in if let self { self.sentAt = self.now(); self.understood(text, of: self.turn) } }
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in
            self?.pill.hangsOn = nil  // the screen it was on may be gone
            self?.pill.comeBack()
        }
        pill.onFieldLeft = { [weak self] in if self?.activity.line?.field == true { self?.tuck() } }
    }

    convenience init(_ session: SessionController, edge: NotchEdge = .shared) {
        self.init(edge: edge)
        press = { [weak session] in session?.toggle(pressed: $0) }
        hush = { [weak session] on, shown in session?.hush(on, shown: shown) }
        listens = { [weak session] on in session?.behindListens = on }
        aside = { [weak session] on in session?.stepAside(on) }
        session.onThrough { [weak self] on in self?.pill.letThrough(on) }
        session.onNobody = { [weak self] in self?.nobody() }
        micOff = { [weak session] in session?.micWanted == false }
        canAsk = { [weak session] in session?.canAsk() }
        ask = { [weak session] slip, tell in session?.askBehind(slip.line.text, kind: slip.kind, tell) }
        unask = { [weak session] in session?.leaveBehind() }
        DispatchQueue.global(qos: .utility).async { _ = (OtherSound.plays, AppFinder.installed()) }  // the first time is slow
        let work = Work(self)
        work.hands = { [weak session] name, args, id in session?.fromBehind(name, args, for: id) ?? [:] }
        work.front = { [weak session] words, before in session?.inFront(words, before) }
        work.opening = { [weak session] gesture in session?.opens(gesture) }
        work.hearing = { [weak session] name, words, others in session?.heard(name, in: words, or: others) }
        work.open = { [weak self, weak session] words, command in session?.inFront(words, opening: command, typed: self?.typed) }
        work.ahead = { [weak session] in if session?.phase == .idle, Activity.shared.brain["engine"] as? String != "gemini" { session?.prewarm() } }
        work.stopFront = { [weak session] in session?.stopWork() ?? false }
        work.agreesInFront = { [weak session] words in session?.agrees(words) ?? false }
        work.agreeInFront = { [weak session] in session?.agreeBehind() ?? false }
        work.refuseInFront = { [weak session] in session?.refuse() }
        session.agentBehind = { [weak work] in work?.agentAtWork ?? false }
        session.guardKnown = { [weak work] in work?.guardKnown ?? false }
        session.onLeaving = { [weak work] brain, words in work?.adopt(brain, words) }
        self.work = work
        phase = Activity.shared.$phase.removeDuplicates().receive(on: DispatchQueue.main).sink { [weak self] now in
            if now != .idle { self?.work?.marks.clear() }
            self?.works()
        }
    }

    /// Who does what was asked (Work.swift).
    private(set) var work: Work?
    private var phase: AnyCancellable?

    // MARK: The key

    /// Main thread, for the shortcut.
    func key(down: Bool, at: TimeInterval) {
        guard take != nil else { if down { press(Date(timeIntervalSinceNow: at - now())) }; return }
        if down { key.down(at) } else { key.up(at) }
        guard key.active, timer == nil else { return }
        let timer = Timer(timeInterval: 0.05, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(timer, forMode: .common)
        self.timer = timer
    }

    func tick() {
        key.tick(now(), isDown: isDown())
        // No sound comes any more: the colour would not be true.
        if listening != nil, activity.line?.mode == .listening, now() - soundAt > 0.5 { activity.line?.mode = .idle }
        if !key.active { timer?.invalidate(); timer = nil }
    }

    /// Nobody is there (screen locked, Mac asleep), or nothing is left to do what would be asked: the microphone closes and
    /// the sound is thrown away.
    func drop() { key.drop(now()) }
    var isHeld: Bool { key.holding }

    /// Nobody is there: a yes that was not given is a no.
    private func nobody() {
        work?.marks.clear()
        drop()
        if brief {
            brief = false
            ears[turn]?.drop()
            ears[turn] = nil
            ended(turn, "abandonné")
            tuck()
        }
        waiting.removeAll(where: \.consent)
        handed = nil
        if out?.slip.consent == true { tuck() }
    }

    private func follow(_ step: HeldKey.Step) {
        if ![.pressed, .hold].contains(step), holds[turn] == 0 { holds[turn] = key.lasted }
        switch step {
        case .pressed:
            work?.marks.clear()
            deafenAnswer()  // one microphone at a time: this key's, or the conversation's
            if brief { brief = false; turn += 1 }  // pressed again without waiting: one press, not two
            pill.hangsOn = pill.mainScreen()  // the screen of the window in use when the key goes down
            hush(true, false)
        case .short: shortPress(clears: own || Activity.shared.atTop)
        case .hold: listen()
        case .released:
            let ear = listening, soon = key.lasted < HeldKey.brief
            listening = nil
            activity.mic(0)
            if let ear, !soon || loudest >= Self.voice || !ear.words.isEmpty {
                brief = soon && ear.words.isEmpty
                say(.init(mode: .behind, button: .stop))
                later(1) { [weak self, weak ear] in
                    guard let self, !self.brief || ear?.words.isEmpty == false else { return }  // no word yet: nothing is being written
                    self.say(.init(mode: .behind, text: L("J'écris ce que tu as dit…"), button: .stop))
                }
                ear.finish(brief: brief)
            } else if soon, ear != nil || ears[turn] == nil {
                ear?.drop()
                ears[turn] = nil
                return wasShort()
            } else {
                ended(turn, early ?? "rien entendu")
                if activity.line?.field == true { openField() }
            }
            if !Activity.shared.atTop { hush(false, true) }
        case .stuck:
            ended(turn, early ?? "abandonné, une minute")
            deafen()
            note(L("La touche est restée enfoncée. Je n'ai rien gardé."))
            if !Activity.shared.atTop { hush(false, true) }
        case .dropped:
            ended(turn, early ?? "abandonné")
            deafen()
            tuck()
            hush(false, true)
        }
    }

    /// The short press opens or closes the conversation, whatever is done behind. `clears`: something of ours is where it comes.
    private func shortPress(clears: Bool) {
        if clears {
            // A question stays whole: the conversation that opens asks it.
            if let slip = out?.slip, slip.consent, !slip.folded { out = nil; waiting.append(slip) } else { putBack() }
            putAway()
        }
        press(Date(timeIntervalSinceNow: key.began - now()))
        poll()
        hush(false, true)
    }

    private func wasShort() {
        ended(turn, "compté comme un appui court (son \(String(format: "%.4f", loudest)))")
        own = before.own
        if let faced, faced.read { bring(faced.id) }  // it was there when the key went down
        // The capsule opened or closed meanwhile: what they wanted is done, and a press would undo it.
        if front().open == before.open { shortPress(clears: true) } else { tuck() }
    }

    /// One line for each hold, once the key is up: how long, how it ended and how many letters came of it, never which.
    private func ended(_ hold: Int, _ how: String) {
        if holds[hold] == 0 { early = how; return }
        guard let seconds = holds.removeValue(forKey: hold) else { return }
        Trace.log("DERRIÈRE touche tenue \(String(format: "%.2f", seconds)) s : \(how)")
    }

    private func deafen() {
        listening?.drop()
        listening = nil
        ears[turn] = nil
    }

    // MARK: Listening

    private func listen() {
        turn += 1
        let mine = turn, ear = makeEar()
        ears[mine] = ear
        listening = ear
        holds[mine] = 0
        (loudest, early, before) = (0, nil, (own || out != nil, front().open))
        // « Je n'ai rien entendu », or « attends »: the question from before is still the one they answer.
        let still = own && out == nil ? faced.flatMap { old in waiting.contains { $0.id == old.id && !$0.folded } ? old : nil } : nil
        covered = out?.open == true
        faced = still ?? out.flatMap { $0.slip.consent ? ($0.slip.id, $0.open && Date().timeIntervalSince(since) > 0.5) : nil }
        hush(true, true)
        say(.init(mode: .idle, text: L("Relâche quand tu as fini.")))  // grey until the microphone really hears
        ear.onSound = { [weak self, weak ear] level in
            guard let self, let ear, self.listening === ear else { return }
            self.soundAt = self.now()
            self.loudest = max(self.loudest, level)
            self.activity.mic(level)
            if self.activity.line?.mode != .listening { self.activity.line?.mode = .listening }
        }
        ear.onEnd = { [weak self] heard in self?.came(heard, of: mine) }
        ear.open()
        spots = spots.filter { ears[$0.key] != nil }
        spots[mine] = held()
    }

    private func came(_ heard: Heard, of hold: Int) {
        guard let ear = ears[hold] else { return }  // stopped, or dropped
        if listening === ear { listening = nil }  // it said why before the key came up
        if heard != .asks { ears[hold] = nil }
        let current = hold == turn && listening == nil
        var words = ""
        if case .words(let raw) = heard { words = Activity.tidy(raw) }
        if brief, current {
            brief = false
            if words.isEmpty { return wasShort() }
        }
        ended(hold, Self.outcome(heard, words))
        if words.isEmpty, current, let faced, faced.read { bring(faced.id) }
        switch heard {
        case .words:
            if !words.isEmpty { understood(words, or: ear.others.map(Activity.tidy), of: hold, shows: current) }
            else if current { note(L("Je n'ai rien entendu. Tiens %@ pendant que tu parles.", HotKey.words ?? L("le raccourci"))) }
        case .asks: if current { tuck() }  // macOS's own question is on the screen
        case .cannot:
            guard current else { return }
            say(.init(mode: .muted, text: L("Je ne peux pas encore t'écouter comme ça. Écris-moi ta demande."), button: .close, field: true))
            if !key.holding { openField() }
        case .needs(let what):
            guard current else { return }
            say(.init(mode: .muted, text: what, button: .close, field: true))
            if !key.holding { openField() }
        case .noMicrophone(let why):
            guard current else { return }
            say(.init(mode: .error, text: why, button: .close, field: true))
            if !key.holding { openField() }
        }
    }

    private static func outcome(_ heard: Heard, _ words: String) -> String {
        switch heard {
        case .words: return words.isEmpty ? "rien entendu" : "demande partie, \(Trace.size(words))"
        case .asks: return "macOS demande l'accès"
        case .cannot: return "pas de reconnaissance vocale ici"
        case .needs: return "reconnaissance vocale éteinte ou refusée"
        case .noMicrophone: return "micro refusé ou absent"
        }
    }

    /// The person reads their own words for three seconds, or one when the answer is there; what was asked begins at once.
    private func understood(_ words: String, or others: [String] = [], of hold: Int, shows: Bool = true) {
        if shows {
            say(.init(mode: .behind, text: words, yours: true, button: .stop), stops: { [weak self] in self?.cancel(); return L("C'est arrêté.") })
            later(3) { [weak self] in self?.tuck() }
            (theirs, readBy) = (shown, Date().addingTimeInterval(pace))
        }
        (spot, self.others) = (spots[hold], others)
        if let said = take?(words), shows { note(said) }  // never over the sphere that listens again
    }

    // MARK: What is written at the top

    private var own = false               // it is about what they are asking, not something that comes back
    private var theirs = -1, readBy = Date()   // their own words: which writing they are, and until when nothing takes their place

    /// `stops`: what the square beside it stops, and what is said then.
    func say(_ line: Activity.Line, stops: (() -> String)? = nil) {
        putBack()
        own = true
        write(line, stops: stops)
    }

    private func write(_ line: Activity.Line, _ choices: [Choice] = [], stops: (() -> String)? = nil) {
        deafenAnswer()
        shown += 1
        self.stops = stops
        aside(true)
        if choices.isEmpty { activity.dropChoices() } else { activity.offer(line.text, choices) }
        pill.say(line)
    }

    /// A sentence to read, with its cross: it goes once it can have been read, not under the mouse.
    func note(_ text: String) {
        say(.init(mode: .muted, text: text, button: .close))
        later(Self.reading(text), leave)
    }

    /// No voice says it here: all the time it takes. In front, twelve seconds at most, unless it is longer than its glass.
    static func reading(_ text: String, front: Bool = false) -> Double {
        let needed = max(4, Double(text.count) / 14)
        return front && Words.height(Words.tied(text)) <= Words.limit ? min(12, needed) : needed
    }

    private func leave() {
        if pill.isUnderMouse { later(1, leave) } else { tuck() }
    }

    /// Back up under the notch, unless something waits to be shown. The capsule that is kept there comes again.
    func tuck() {
        out = nil
        own = false
        if !key.holding { hush(false, true) }
        if !next() { putAway() }
    }

    private func putAway() {
        deafenAnswer()
        shown += 1
        own = false
        activity.dropChoices()
        aside(false)
        edge.working = status() != nil && hasNotch
        pill.say(half ? .init(mode: .behind, half: true) : nil)
    }

    /// Without a notch the half sphere says that work goes on, but not where the open capsule is, nor over a whole screen.
    private var half: Bool { status() != nil && !hasNotch && !capsuleAtTop && !fullScreen() }

    /// Some work has begun or is over, or the capsule in front has come or gone.
    func works() {
        if front().open { deafenAnswer() }
        giveWay()
        if own || out != nil { edge.working = status() != nil && hasNotch } else if !next() { putAway() }
    }

    private var hasNotch: Bool { (pill.hangsOn ?? pill.mainScreen())?.notch != nil }
    private var capsuleAtTop: Bool { Activity.shared.atTop && front().open }

    /// The square: stops what is written beside it.
    private func stop() {
        ears.keys.sorted().forEach { ended($0, "arrêté") }
        ears.values.forEach { $0.drop() }
        ears = [:]
        brief = false
        out = nil
        note(stops?() ?? L("C'est arrêté."))
        pill.releaseKeys()
    }

    private func later(_ seconds: Double, _ work: @escaping () -> Void) {
        let mine = shown
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds * pace) { [weak self] in if self?.shown == mine { work() } }
    }

    // MARK: What comes back

    enum Reply: Equatable { case yes, no, pick(Int) }

    /// An answer, or a question. One at a time: the person's voice first, then what is shown, then what waits.
    struct Slip {
        let id: String
        let line: Activity.Line
        var choices: [Choice] = []
        /// Not for whoever passes: a neutral line first, its text after a click.
        var personal = false
        /// An answer shown as it is, that asks nothing: only the last one waits for a click.
        var plain = false
        /// What it says was heard too (« Son : 38 % »): the next one takes its place, and nothing of it waits for a click.
        var passing = false
        var shown = false  // its text has been at the top
        /// It has been a while since they asked: it does not come over a whole screen, where others may be watching.
        var late = false
        /// It has had its time at the top, or it was put off: its sphere alone, until a click.
        var folded = false
        var again = false  // the open conversation has asked it, and they spoke of something else
        /// What is written before the click, when it is personal.
        var teaser = L("J'ai ta réponse. Clique pour la lire.")
        /// What they had asked, when it is a question about that.
        var about = ""
        /// What a yes may repeat: « Envoie-le » answers a send only.
        var kind = ""
        /// The window it is about, for « oui, mais… ».
        var spot: Spot?
        /// The app it names, and what was written down for it: « Tu veux dire Hermes ? », to « ouvre Metz ».
        var app = "", heard = ""
        var stops: (() -> String)?
        /// It is a question. False: it is put off, not over.
        var answer: ((Reply) -> Bool)?
        /// It asks for a yes: silence is a no.
        var consent: Bool { line.asks }
        /// What these words say to it. The name it asks about is a yes too: « Hermès », « oui, ouvre Hermès », and « oui, Metz », that was heard so. « Metz »
        /// alone, or their first words again, are none. « Non, pas Hermès » is a no.
        func said(_ words: String) -> FastPath.Reply {
            let said = FastPath.reply(words, kind: kind)
            guard said == .other, !app.isEmpty else { return said }
            let beside = "\(line.text) \(FastPath.plain(words) ? heard : "") ouvre le, ouvrir, c'est, open it, it's, ábrelo, abrir, es, öffne, öffnen"
            if isName(words) || FastPath.isYes(words, to: beside) { return .yes }
            return FastPath.reply(" \(Snapper.normalize(words)) ".replacingOccurrences(of: " \(Snapper.normalize(app)) ", with: " ")) == .no ? .no : said
        }
        func isName(_ words: String) -> Bool { !app.isEmpty && Snapper.normalize(words) == Snapper.normalize(app) }
    }
    private var waiting: [Slip] = []
    private var out: (slip: Slip, open: Bool)? {
        didSet {
            guard let old = oldValue, old.open, out?.slip.id != old.slip.id else { return }
            Trace.log(String(format: "DERRIÈRE \(old.slip.id) : quitte l'écran, %.1f s après", Date().timeIntervalSince(since)))
        }
    }
    /// An open conversation asks for the yes itself: one voice, one question, one place to answer. Nil: none is open. False: not now.
    var canAsk: () -> Bool? = { nil }
    var ask: (Slip, @escaping (SessionController.Told) -> Void) -> Void = { _, _ in }
    var unask: () -> Void = {}
    private(set) var handed: Slip?  // the one it asks
    /// Something could be read at the top when the key went down: a « oui » may be for that, not for what the conversation asks.
    private(set) var covered = false
    /// « Oui, mais… », said to the one it asked.
    var amended: (Slip, String) -> Void = { _, _ in }
    /// They took back the yes they had just given to this one.
    var takenBack: (_ id: String) -> Void = { _ in }
    /// The one that was at the top when the key went down, and whether it could be read.
    private var faced: (id: String, read: Bool)?
    private var resting: Bool { out.map { $0.slip.folded && !$0.open } ?? false }

    /// In the place of what its request said before. `atOnce`: before what waits, and without the time to read their own words.
    func show(_ slip: Slip, atOnce: Bool = false) {
        if slip.passing { waiting.removeAll(where: \.passing) }
        withdraw(slip.id, for: slip, first: atOnce)
        if atOnce, own, !key.active, ears.isEmpty {
            tuck()
        } else if own, theirs == shown, slip.stops == nil, answers(slip.id), may(slip) {   // the answer they wait for: not another one, nor a word on work that goes on
            later(max(0, readBy.timeIntervalSinceNow) / pace) { [weak self] in self?.tuck() }
        }
    }

    func withdraw(_ id: String, for new: Slip? = nil, first: Bool = false) {
        waiting.removeAll { $0.id == id }
        if handed?.id == id { handed = nil; unask() }
        if let new { waiting.insert(new, at: first ? 0 : waiting.count) }
        if out?.slip.id == id { tuck() } else { next() }
    }

    /// « Stop »: put off, a question would only come back.
    @discardableResult func forget() -> Bool {
        let some = handed != nil || waiting.contains { $0.answer != nil }
        waiting.removeAll { $0.answer != nil }
        if handed != nil { handed = nil; unask() }
        return some
    }

    /// The question their next words may answer.
    var asking: Slip? { ([out?.slip].compactMap { $0 } + waiting.reversed()).first { !$0.choices.isEmpty } }

    /// The one the words said with the key held may answer.
    var card: (slip: Slip, read: Bool)? { faced.flatMap { faced in waiting.first { $0.id == faced.id }.map { ($0, faced.read) } } }

    /// Their answer, said and not clicked. One they could not read yet comes back to be read.
    func answer(_ id: String, _ reply: Reply) {
        if out?.slip.id == id { return self.reply(reply) }
        guard let at = waiting.firstIndex(where: { $0.id == id }), let answer = waiting[at].answer else { return }
        var slip = waiting.remove(at: at)
        if reply == .yes && front().busy || !answer(reply) { slip.folded = true; waiting.append(slip) }
    }

    /// Asked again, whole.
    func bring(_ id: String) { waiting.firstIndex { $0.id == id }.map { waiting[$0].folded = false } }

    /// Whether it may come out by itself now.
    private func may(_ slip: Slip) -> Bool {
        if slip.consent, !slip.folded, let free = canAsk() { return free && handed == nil }
        if front().busy, slip.consent || capsuleAtTop { return false }
        return slip.folded ? !capsuleAtTop && !fullScreen() : !slip.late || !fullScreen()
    }

    /// The capsule in front asks, or acts: a yes would be for the one they look at, and a card here could hide the other. It
    /// comes back by itself. A sphere that waits goes too where it may not be.
    @discardableResult private func giveWay() -> Bool {
        guard let slip = out?.slip, resting ? !may(slip) : slip.consent && (front().busy || canAsk() != nil) else { return false }
        out = nil
        waiting.append(slip)
        return true
    }

    /// What waits comes out: first what shows itself, even in the place of a sphere that waits for a click.
    @discardableResult private func next() -> Bool {
        defer { poll() }
        guard !key.active, ears.isEmpty, !own, out == nil || resting,
              let at = waiting.firstIndex(where: { !$0.folded && may($0) }) ?? (out == nil ? waiting.lastIndex(where: may) : nil) else { return false }
        if waiting[at].consent, !waiting[at].folded, canAsk() != nil {
            let slip = waiting.remove(at: at)
            handed = slip
            ask(slip) { [weak self] in self?.told($0, slip.id) }
            return false  // nothing of it is up here
        }
        come(at)
        return true
    }

    /// What they said to the question that the conversation asked.
    private func told(_ told: SessionController.Told, _ id: String) {
        if told == .takenBack { return takenBack(id) }
        guard var slip = handed, slip.id == id else { return }  // it is over
        handed = nil
        switch told {
        case .closed: waiting.append(slip)
        case .left where !slip.again: slip.again = true; waiting.append(slip)  // asked once more, after that
        case .left, .silence: slip.folded = true; waiting.append(slip)
        case .amended(let words): amended(slip, words)
        default: if slip.answer?(told == .yes ? .yes : .no) == false { slip.folded = true; waiting.append(slip) }
        }
        works()
    }

    private func come(_ at: Int) {
        let slip = waiting.remove(at: at)
        if let old = out?.slip { waiting.append(old) }
        out = (slip, false)
        present(open: !slip.folded && !slip.personal)
    }

    /// Nothing tells when the capsule in front is done, nor when an app takes or leaves the whole screen.
    private func poll() {
        guard !polling, !waiting.isEmpty || out != nil || status() != nil && !hasNotch else { return }
        polling = true
        DispatchQueue.main.asyncAfter(deadline: .now() + pace) { [weak self] in
            guard let self else { return }
            self.polling = false
            if self.giveWay() { self.tuck() } else if !self.next(), self.out == nil, !self.own, !self.key.active, self.half != (self.pill.isOut && self.activity.line?.half == true) { self.putAway() }
        }
    }
    private var polling = false

    private func present(open: Bool) {
        guard let slip = out?.slip else { return }
        out?.open = open
        presented = Date()
        since = presented
        if open {
            out?.slip.shown = true
            out?.slip.folded = false
            write(slip.line, slip.choices, stops: slip.stops)
            later(slip.answer != nil ? 30 : Self.reading(slip.line.text), expire)
        } else if slip.folded {
            write(.init(mode: slip.line.mode))
        } else {
            write(.init(mode: .muted, text: slip.teaser, button: .close))
            later(12, expire)  // they are doing something else: time to look up
        }
        Trace.log("DERRIÈRE \(slip.id) : \(!open ? slip.folded ? "sa sphère seule" : "annoncée, à ouvrir d'un clic" : slip.consent ? "sa question à l'écran" : "à l'écran")")
        if open, slip.consent { hearAnswer(slip, until: Date().addingTimeInterval(8.5)) }
    }
    private var presented = Date()
    private var since = Date()  // when this one took the place of what was there

    /// It has been there long enough. A question, a line nobody clicked, or a text that was not read: its sphere stays.
    private func expire() {
        if pill.isUnderMouse { return later(1, expire) }
        guard let (slip, open) = out else { return }
        // Nobody touched the Mac: nobody was there. Still typing or clicking elsewhere, they may not have seen it either.
        let idle = touched(), read = presented == .distantPast || idle >= 2 * pace && idle < Date().timeIntervalSince(presented)
        if slip.stops != nil || open && slip.answer == nil && read { tuck() } else { putOff(slip); tuck() }
    }

    private func putOff(_ slip: Slip) {
        var slip = slip
        slip.folded = true
        out = nil
        if slip.passing { return }
        if slip.plain, slip.shown { waiting.removeAll { $0.plain && $0.shown } }
        waiting.append(slip)
    }

    /// Something else takes its place: a text they had in front of them is over, unless it is an answer that has just come. The
    /// rest waits.
    private func putBack() {
        guard let (slip, open) = out else { return }
        let unread = slip.plain && Date().timeIntervalSince(presented) < Self.reading(slip.line.text) * pace
        if open, slip.answer == nil, !unread { out = nil } else { putOff(slip) }
    }

    /// A click on the glass, not on its buttons.
    private func opened() {
        if let out {
            if !out.open {
                if out.slip.consent, canAsk() != nil {
                    self.out?.slip.folded = false
                    if giveWay() { tuck() }
                } else {
                    present(open: true)
                }
            }
            presented = .distantPast  // they are here: it will have been read
        } else if activity.line?.half == true { tellStatus() }
        if activity.line?.field != true { pill.releaseKeys() }  // they go on typing where they were
    }

    // MARK: A yes said without the key

    /// While their question is there, ten seconds at most: a « oui » or a « non » by itself, written down on this Mac. Whatever else is said is
    /// thrown away, and never asks for anything. The line under the question says when it hears.
    private final class Answer {
        let ear: Ear
        var words = "", changed = Date()      // as they were written down, hesitations included
        var loudest = 0.0, loud = Date.distantPast  // somebody still speaks, whatever is written down of it
        var early = false                     // begun before they can have read the question: meant for the one before, or for somebody else
        init(_ ear: Ear) { self.ear = ear }
    }
    private var answering: Answer?

    private func hearAnswer(_ slip: Slip, until end: Date) {
        let mine = shown
        guard !front().open, !key.active, ears.isEmpty, Date() < end else { return }  // the conversation or the key has the microphone
        if let why = deaf() { return Trace.log("DERRIÈRE \(slip.id) : n'écoute pas sans la touche, \(why)") }
        guard !noisy() else {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
                if let self, self.shown == mine, self.answering == nil, self.out?.slip.id == slip.id { self.hearAnswer(slip, until: end) }
            }
            return
        }
        let answer = Answer(makeEar())
        answering = answer
        answer.ear.onSound = { [weak self, weak answer] level in
            guard let self, let answer, self.answering === answer else { return }
            answer.loudest = max(answer.loudest, level)
            if level > answer.loudest * 0.4 { answer.loud = Date() }
        }
        answer.ear.onEnd = { [weak self, weak answer] _ in if let self, let answer, self.answering === answer { self.deafenAnswer() } }
        answer.ear.open()
        if activity.line?.hears == false { activity.line?.hears = nil }
        judgeAnswer(slip, answer, until: end)
    }

    private func deafenAnswer() {
        answering?.ear.drop()
        answering = nil
        if activity.line?.hears != false { activity.line?.hears = false }
    }

    /// What comes next is heard by itself.
    private func hearAgain(_ slip: Slip, until end: Date) {
        answering?.ear.drop()
        answering = nil
        if activity.line?.hears == true { activity.line?.hears = nil }   // the microphone opens anew: said again once it gives something
        hearAnswer(slip, until: end)
        if answering == nil { deafenAnswer() }
    }

    /// Its words, once they and the voice have stopped: 0.6 s for an answer, as in the conversation, and longer for what is none.
    private func judgeAnswer(_ slip: Slip, _ answer: Answer, until end: Date) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self, weak answer] in
            guard let self, let answer, self.answering === answer else { return }
            guard !self.front().open else { return self.deafenAnswer() }
            guard !self.noisy() else {  // it may have said what was heard
                Trace.log("DERRIÈRE \(slip.id) : n'écoute plus, le Mac joue du son")
                return self.hearAgain(slip, until: end)
            }
            let now = Date(), there = now.timeIntervalSince(self.since), raw = answer.ear.words
            if raw != answer.words {
                if answer.words.isEmpty, there < 1.3 {  // written down a third of a second after it is said
                    answer.early = true
                    if self.activity.line?.hears == true { self.activity.line?.hears = nil }
                }
                (answer.words, answer.changed) = (raw, now)
            }
            let words = Activity.tidy(raw), still = now.timeIntervalSince(answer.changed)
            // Said once it is true; a microphone that gives nothing is not waited for.
            if !answer.early, there >= 1 {
                if answer.loudest > 0, self.activity.line?.hears != true { self.activity.line?.hears = true }
                if answer.loudest == 0, still >= 2.5, self.activity.line?.hears != false { self.activity.line?.hears = false }
            } else if answer.early, there >= 2, self.activity.line?.hears != false {
                self.activity.line?.hears = false   // somebody talks without a pause: no yes would be heard, and the line says what to do
            }
            if !words.isEmpty, still >= 0.6 {
                let said = slip.said(words)
                if !answer.early, said == .yes && !FastPath.hangs(words) || said == .no, FastPath.plain(raw) || slip.isName(words) {
                    // Behind a steady noise the voice never seems to stop: then the words alone count, once they have for longer.
                    if still >= 1.5 || now.timeIntervalSince(answer.loud) >= 0.6 { return self.reply(said == .yes ? .yes : .no, "dit sans la touche") }
                } else if answer.early || still >= 1.5 && ![.waits, .more].contains(said) {
                    return self.hearAgain(slip, until: end)
                }
            }
            // A second and a half more, for who is answering just then.
            if now >= end, words.isEmpty || still >= 1.5 || now.timeIntervalSince(end) >= 1.5 { return self.deafenAnswer() }
            self.judgeAnswer(slip, answer, until: end)
        }
    }

    private func clicked(_ choice: Reply, _ how: String = "") {
        if Date().timeIntervalSince(since) >= Pill.settled { reply(choice, how) } else { pill.releaseKeys() }   // the click took the keys, for nothing
    }

    private func reply(_ reply: Reply, _ how: String = "") {
        guard let (slip, open) = out, open, let answer = slip.answer else { return }
        if reply == .yes, Date().timeIntervalSince(since) < 0.5 { return }  // meant for what was there before
        deafenAnswer()
        if !how.isEmpty { Trace.log("DERRIÈRE \(slip.id) : \(reply == .yes ? "oui" : "non"), \(how)") }
        out = nil  // answered once
        pill.releaseKeys()
        own = true
        shown += 1
        var picked = 0.0
        if case .pick(let number) = reply { activity.pick(number); picked = 0.35 }
        later(picked) { [weak self] in self?.tuck() }
        // Talaria is already acting in front: it is asked again after that.
        if slip.consent && reply == .yes && front().busy || !answer(reply) {
            putOff(slip)
            if reply == .no { waiting.insert(waiting.removeLast(), at: 0) }  // « Plus tard »: what waits under it is seen first
        }
    }

    /// Where the work stands, with its square.
    func tellStatus() {
        guard let status = status() else { return }
        say(.init(mode: .behind, text: status.text, button: .stop), stops: status.stop)
        later(Self.reading(status.text), leave)
    }

    /// It has just begun: said, unless they are speaking or something else is there to be read.
    func tellBegun() { if !key.active, ears.isEmpty, out == nil, activity.line?.field != true { tellStatus() } }
}

import AppKit
import Carbon
import Combine

/// The second door: the key held down. The sphere comes down at the top of the screen, listens as long as the key is down,
/// shows the words it understood and hands them over. Nothing here touches the person's window.
final class Behind {
    /// Does what was asked, behind, and gives what there is to say at once. Without it this door is closed: the key is the
    /// short press alone, at once.
    var take: ((String) -> String?)?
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
    var now: () -> TimeInterval = { GetCurrentEventTime() }  // the clock of the key's own events
    var isDown: () -> Bool = { CGEventSource.keyState(.combinedSessionState, key: CGKeyCode(Settings.shared.data.hotKeyCode)) }
    /// The person has just let go of the key and waits for the field: it takes the keyboard.
    lazy var openField: () -> Void = { [weak self] in self?.pill.write(takeKeys: true) }
    /// Seconds since the last key or click, wherever it went.
    var touched: () -> TimeInterval = {
        min(CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .keyDown),
            CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .leftMouseDown))
    }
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
    private var listening: Ear?           // the one whose microphone is open: only while the key is down
    private var soundAt: TimeInterval = 0
    private var loudest = 0.0             // what it heard at most
    /// Louder than this, it may be a word. Low on purpose, a third of what counts as a voice in a conversation: a noise taken for a
    /// word costs a second at most, a « stop » taken for silence would be lost.
    private static let voice = 0.005
    /// The last hold was let go so soon that it is a short press, unless a word comes of what was heard.
    private var brief = false
    private var before = (told: false, own: false, open: false)  // what a short press would have found, had it not been held
    private var holds: [Int: Double] = [:]  // those whose end is not in the trace yet: how long, 0 while the key is down
    private var early: String?            // it was over before the key came up
    private var turn = 0                  // the last hold: what an older one still says is not shown
    private var shown = 0                 // what is written now; a wait for older words does nothing
    private var stops: (() -> String)?    // what the square beside it stops, and what is said then
    private let edge: NotchEdge

    init(edge: NotchEdge = .shared) {
        self.edge = edge
        activity.phase = .live
        pill = Pill(activity: activity, second: true, edge: edge)
        key.tell = { [weak self] step in self?.follow(step) }
        pill.onStop = { [weak self] in self?.stop() }
        pill.onClose = { [weak self] in self?.tuck(); self?.pill.releaseKeys() }  // a sphere that waits may take its place
        pill.onOpen = { [weak self] in self?.opened() }
        pill.onYes = { [weak self] _ in self?.reply(.yes) }
        pill.onCancel = { [weak self] in self?.reply(.no) }
        pill.onChoose = { [weak self] number in self?.reply(.pick(number)) }
        pill.onSubmit = { [weak self] text, _ in if let self { self.understood(text, of: self.turn) } }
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
        session.onNobody = { [weak self] in self?.nobody() }
        let work = Work(self)
        work.hands = { [weak session] name, args, id in session?.fromBehind(name, args, for: id) ?? [:] }
        work.front = { [weak session] words in session?.inFront(words) }
        work.stopFront = { [weak session] in session?.stopWork() ?? false }
        work.agreesInFront = { [weak session] words in session?.agrees(words) ?? false }
        session.agentBehind = { [weak work] in work?.agentAtWork ?? false }
        session.onLeaving = { [weak work] brain, words in work?.adopt(brain, words) }
        self.work = work
        phase = Activity.shared.$phase.removeDuplicates().receive(on: DispatchQueue.main).sink { [weak self] _ in self?.works() }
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
        drop()
        if brief {
            brief = false
            ears[turn]?.drop()
            ears[turn] = nil
            ended(turn, "abandonné")
            tuck()
        }
        waiting.removeAll(where: \.consent)
        if out?.slip.consent == true { tuck() }
    }

    private func follow(_ step: HeldKey.Step) {
        if ![.pressed, .hold].contains(step), holds[turn] == 0 { holds[turn] = key.lasted }
        switch step {
        case .pressed:
            if brief { brief = false; turn += 1; toldStatus = before.told }  // pressed again without waiting: one press, not two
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

    /// The short press. `clears`: something of ours is where the capsule comes.
    private func shortPress(clears: Bool) {
        if !glance() {
            if clears { putBack(); putAway() }
            press(Date(timeIntervalSinceNow: key.began - now()))
            poll()
        }
        hush(false, true)
    }

    private func wasShort() {
        ended(turn, "compté comme un appui court (son \(String(format: "%.4f", loudest)))")
        (toldStatus, own) = (before.told, before.own)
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
        (loudest, early, before) = (0, nil, (toldStatus, own || out != nil, front().open))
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
        switch heard {
        case .words:
            if !words.isEmpty { understood(words, of: hold, shows: current) }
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

    /// The person reads their own words for three seconds; what was asked begins at once.
    private func understood(_ words: String, of hold: Int, shows: Bool = true) {
        if shows {
            say(.init(mode: .behind, text: words, yours: true, button: .stop), stops: { [weak self] in self?.cancel(); return L("C'est arrêté.") })
            later(3) { [weak self] in self?.tuck() }
        }
        spot = spots[hold]
        if let said = take?(words), shows { note(said) }  // never over the sphere that listens again
    }

    // MARK: What is written at the top

    private var own = false               // it is about what they are asking, not something that comes back
    private var toldStatus = false        // it is where the work stands

    /// `stops`: what the square beside it stops, and what is said then.
    func say(_ line: Activity.Line, stops: (() -> String)? = nil) {
        putBack()
        own = true
        write(line, stops: stops)
    }

    private func write(_ line: Activity.Line, _ choices: [Choice] = [], stops: (() -> String)? = nil) {
        shown += 1
        self.stops = stops
        toldStatus = false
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
        shown += 1
        own = false
        toldStatus = false
        activity.dropChoices()
        aside(false)
        edge.working = status() != nil && hasNotch
        pill.say(half ? .init(mode: .behind, half: true) : nil)
    }

    /// Without a notch the half sphere says that work goes on, but not where the open capsule is, nor over a whole screen.
    private var half: Bool { status() != nil && !hasNotch && !capsuleAtTop && !fullScreen() }

    /// Some work has begun or is over, or the capsule in front has come or gone.
    func works() {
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
        var shown = false  // its text has been at the top
        /// It took too long to show itself, or it was put off: its sphere alone, until a click.
        var folded = false
        var stops: (() -> String)?
        /// It is a question. False: it is put off, not over.
        var answer: ((Reply) -> Bool)?
        /// It asks for a yes: silence is a no.
        var consent: Bool { line.asks }
    }
    private var waiting: [Slip] = []
    private var out: (slip: Slip, open: Bool)?
    private var resting: Bool { out.map { $0.slip.folded && !$0.open } ?? false }

    /// In the place of what its request said before.
    func show(_ slip: Slip) {
        withdraw(slip.id, for: slip)
    }

    func withdraw(_ id: String, for new: Slip? = nil) {
        waiting.removeAll { $0.id == id }
        if let new { waiting.append(new) }
        if out?.slip.id == id { tuck() } else { next() }
    }

    /// « Stop »: put off, a question would only come back.
    func forget() { waiting.removeAll { $0.answer != nil } }

    /// The question their next words may answer.
    var asking: Slip? { ([out?.slip].compactMap { $0 } + waiting.reversed()).first { !$0.choices.isEmpty } }

    /// Whether it may come out by itself now.
    private func may(_ slip: Slip) -> Bool {
        if front().busy, slip.consent || capsuleAtTop { return false }
        return !slip.folded || !capsuleAtTop && !fullScreen()
    }

    /// The capsule in front asks, or acts: a yes would be for the one they look at, and a card here could hide the other. It
    /// comes back by itself. A sphere that waits goes too where it may not be.
    @discardableResult private func giveWay() -> Bool {
        guard let slip = out?.slip, resting ? !may(slip) : slip.consent && front().busy else { return false }
        out = nil
        waiting.append(slip)
        return true
    }

    /// What waits comes out: first what shows itself, even in the place of a sphere that waits for a click.
    @discardableResult private func next() -> Bool {
        defer { poll() }
        guard !key.active, ears.isEmpty, !own, out == nil || resting,
              let at = waiting.firstIndex(where: { !$0.folded && may($0) }) ?? (out == nil ? waiting.lastIndex(where: may) : nil) else { return false }
        come(at)
        return true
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
            write(slip.line, slip.choices, stops: slip.stops)
            later(slip.answer != nil ? 30 : Self.reading(slip.line.text), expire)
        } else if slip.folded {
            write(.init(mode: slip.line.mode))
        } else {
            let text = L("J'ai ta réponse. Clique pour la lire.")
            write(.init(mode: .muted, text: text, button: .close))
            later(Self.reading(text), expire)
        }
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
            if !out.open { present(open: true) }
            presented = .distantPast  // they are here: it will have been read
        } else if activity.line?.half == true { tellStatus() }
        if activity.line?.field != true { pill.releaseKeys() }  // they go on typing where they were
    }

    private func reply(_ reply: Reply) {
        guard let (slip, open) = out, open, let answer = slip.answer else { return }
        if reply == .yes, Date().timeIntervalSince(since) < 0.5 { return }  // meant for what was there before
        out = nil  // answered once
        pill.releaseKeys()
        own = true
        shown += 1
        var picked = 0.0
        if case .pick(let number) = reply { activity.pick(number); picked = 0.35 }
        later(picked) { [weak self] in self?.tuck() }
        // Talaria is already acting in front: it is asked again after that.
        if slip.consent && reply == .yes && front().busy || !answer(reply) { putOff(slip) }
    }

    /// A short press while something is done behind says where it stands; the next one opens the capsule. In a full screen, it
    /// brings out what waits.
    private func glance() -> Bool {
        guard !front().open, !toldStatus else { return false }
        if out == nil, !own, fullScreen(), !waiting.isEmpty {
            waiting[waiting.count - 1].folded = false
            come(waiting.count - 1)
            if out?.open == true { presented = .distantPast }  // they asked for it: it will have been read
            return true
        }
        return tellStatus()
    }

    @discardableResult private func tellStatus() -> Bool {
        guard let status = status() else { return false }
        say(.init(mode: .behind, text: status.text, button: .stop), stops: status.stop)
        later(Self.reading(status.text), leave)
        toldStatus = true
        return true
    }
}

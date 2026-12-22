import AppKit
import Carbon

/// The second door: the key held down. The sphere comes down at the top of the screen, listens as long as the key is down,
/// shows the words it understood and hands them over. Nothing here touches the person's window.
final class Behind {
    /// Does what was asked, behind. Without it this door is closed: the key is the short press alone, at once.
    var take: ((String) -> Void)?
    /// The square was pressed: what was just handed over is not to be done.
    var cancel: () -> Void = {}

    // What the capsule in front does meanwhile.
    var press: () -> Void = {}
    /// The open conversation hears nothing of what is said to the top; `shown`: its capsule says so.
    var hush: (_ on: Bool, _ shown: Bool) -> Void = { _, _ in }
    /// Kept at the top, it leaves its place.
    var aside: (Bool) -> Void = { _ in }

    // The Mac; the self-test puts its own.
    var makeEar: () -> Ear = { MacEar() }
    var now: () -> TimeInterval = { GetCurrentEventTime() }  // the clock of the key's own events
    var isDown: () -> Bool = { CGEventSource.keyState(.combinedSessionState, key: CGKeyCode(Settings.shared.data.hotKeyCode)) }
    /// The person has just let go of the key and waits for the field: it takes the keyboard.
    lazy var openField: () -> Void = { [weak self] in self?.pill.write(takeKeys: true) }
    /// How long what is written stays: 1 as it is, less in the self-test.
    var pace = 1.0

    let activity = Activity()
    let pill: Pill
    private let key = HeldKey()
    private var timer: Timer?
    private var ears: [Int: Ear] = [:]    // until their words have come
    private var listening: Ear?           // the one whose microphone is open: only while the key is down
    private var soundAt: TimeInterval = 0
    private var turn = 0                  // the last hold: what an older one still says is not shown
    private var shown = 0                 // what is written now; a wait for older words does nothing

    init(edge: NotchEdge = .shared) {
        activity.phase = .live
        pill = Pill(activity: activity, second: true, edge: edge)
        key.tell = { [weak self] step in self?.follow(step) }
        pill.onStop = { [weak self] in self?.stop() }
        pill.onClose = { [weak self] in self?.tuck() }
        pill.onSubmit = { [weak self] text, _ in self?.understood(text) }
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in
            self?.pill.hangsOn = nil  // the screen it was on may be gone
            self?.pill.comeBack()
        }
        pill.onFieldLeft = { [weak self] in if self?.activity.line?.field == true { self?.tuck() } }
    }

    convenience init(_ session: SessionController) {
        self.init()
        press = { [weak session] in session?.toggle() }
        hush = { [weak session] on, shown in session?.hush(on, shown: shown) }
        aside = { [weak session] on in session?.stepAside(on) }
        session.onNobody = { [weak self] in self?.drop() }
    }

    // MARK: The key

    /// Main thread, for the shortcut.
    func key(down: Bool, at: TimeInterval) {
        guard take != nil else { if down { press() }; return }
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
    func drop() { key.drop() }

    private func follow(_ step: HeldKey.Step) {
        switch step {
        case .pressed:
            pill.hangsOn = pill.mainScreen()  // the screen of the window in use when the key goes down
            hush(true, false)
        case .short:
            putAway()
            press()
            hush(false, true)
        case .hold: listen()
        case .released:
            if let ear = listening {
                listening = nil
                activity.mic(0)
                say(.init(mode: .behind, button: .stop))
                later(1) { [weak self] in self?.say(.init(mode: .behind, text: L("J'écris ce que tu as dit…"), button: .stop)) }
                ear.finish()
            } else if activity.line?.field == true {
                openField()
            }
            if !Activity.shared.atTop { hush(false, true) }
        case .stuck:
            deafen()
            note(L("La touche est restée enfoncée. Je n'ai rien gardé."))
            if !Activity.shared.atTop { hush(false, true) }
        case .dropped:
            deafen()
            tuck()
            hush(false, true)
        }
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
        hush(true, true)
        say(.init(mode: .idle, text: L("Relâche quand tu as fini.")))  // grey until the microphone really hears
        ear.onSound = { [weak self, weak ear] level in
            guard let self, let ear, self.listening === ear else { return }
            self.soundAt = self.now()
            self.activity.mic(level)
            if self.activity.line?.mode != .listening { self.activity.line?.mode = .listening }
        }
        ear.onEnd = { [weak self] heard in self?.came(heard, of: mine) }
        ear.open()
    }

    private func came(_ heard: Heard, of hold: Int) {
        guard let ear = ears[hold] else { return }  // stopped, or dropped
        if listening === ear { listening = nil }  // it said why before the key came up
        if heard != .asks { ears[hold] = nil }
        let current = hold == turn && listening == nil
        switch heard {
        case .words(let raw):
            let words = Activity.tidy(raw)
            if !words.isEmpty { understood(words, shows: current) }
            else if current { note(L("Je n'ai rien entendu. Tiens ⌃ Espace pendant que tu parles.")) }
        case .asks: if current { tuck() }  // macOS's own question is on the screen
        case .cannot:
            guard current else { return }
            say(.init(mode: .muted, text: L("Je ne peux pas encore t'écouter comme ça. Écris-moi ta demande."), button: .close, field: true))
            if !key.holding { openField() }
        case .noMicrophone(let why): if current { say(.init(mode: .error, text: why, button: .close)) }
        }
    }

    /// The person reads their own words for three seconds; what was asked begins at once.
    private func understood(_ words: String, shows: Bool = true) {
        if shows {
            say(.init(mode: .behind, text: words, yours: true, button: .stop))
            later(3) { [weak self] in self?.tuck() }
        }
        take?(words)
    }

    // MARK: What is written at the top

    func say(_ line: Activity.Line) {
        shown += 1
        aside(true)
        pill.say(line)
    }

    /// A sentence to read, with its cross: it goes once it can have been read, not under the mouse.
    func note(_ text: String) {
        say(.init(mode: .muted, text: text, button: .close))
        later(min(12, max(4, Double(text.count) / 14)), leave)
    }

    private func leave() {
        if pill.isUnderMouse { later(1, leave) } else { tuck() }
    }

    /// Back up under the notch. The capsule that is kept there comes again.
    func tuck() {
        putAway()
        if !key.holding { hush(false, true) }
    }

    private func putAway() {
        shown += 1
        pill.say(nil)
        aside(false)
    }

    /// The square: stops what is written beside it.
    private func stop() {
        ears.values.forEach { $0.drop() }
        ears = [:]
        if activity.line?.yours == true { cancel() }
        note(L("C'est arrêté."))
    }

    private func later(_ seconds: Double, _ work: @escaping () -> Void) {
        let mine = shown
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds * pace) { [weak self] in if self?.shown == mine { work() } }
    }
}

import AppKit
import AVFoundation
import ScreenCaptureKit  // SCStreamError

/// One Talaria Live session: Gemini Live hears you and watches the screen, and its tool calls drive the
/// Mac through the Actuator, behind the SafetyGuard.
final class SessionController {
    enum Phase: Equatable { case idle, connecting, live }

    var onPhaseChange: ((Phase) -> Void)?
    private(set) var phase: Phase = .idle {
        didSet {
            guard oldValue != phase else { return }
            let now = phase
            DispatchQueue.main.async {
                Activity.shared.phase = now
                if now == .idle { Activity.shared.ended() }
                self.onPhaseChange?(now)
            }
        }
    }

    private let live = GeminiLive()
    // With any other voice, Hermes's brain process does the work: GPT-Live (on the Hermes subscription), or one turn after another.
    private let gpt = GPTLive(), turns = Turns()
    private var voice: Voice { engine == "turns" ? turns : gpt }
    /// Asked from every queue, and another one takes its place when it is left to the agent it called (endGPT).
    private var brain: BrainProcess {
        get { brainLock.lock(); defer { brainLock.unlock() }; return currentBrain }
        set { brainLock.lock(); currentBrain = newValue; brainLock.unlock() }
    }
    private let brainLock = NSLock()
    private var currentBrain = BrainProcess()
    var agenda = Agenda()   // the self-test gives it a stand-in calendar
    @Locked private var engine = "gemini"   // asked on every thread
    private var called = false   // the brain has a voice session open, or is opening it
    private var tokens = 0       // times it was asked which voice it is now
    private let talk = NSLock()
    private var utterance = "" { didSet { if !utterance.hasPrefix(oldValue) { (judged, ownFrom) = (0, 0) } } }
    // Small talk while a task runs stays there for the voice, but is not the beginning of what comes next: how much of it was judged
    // so, and where the words said since begin.
    private var judged = 0, ownFrom = 0
    private var ownWords: String { FastPath.cleaned(String(utterance.dropFirst(ownFrom))) }
    /// The voice hands over what was just said: longer after, it is about words still on their way.
    private var staleTalk: Bool { judged > 0 && Date().timeIntervalSince(lastUserWords) > 2.5 }
    private var utteranceBegan = Date.distantPast
    private var lastUserWords = Date.distantPast
    // Words transcribed after the request went to the brain (the transcript trails the voice): they
    // finish that request, so they go to the brain as a note instead of starting the next request.
    private var lateWords = ""
    private var lateUntil = Date.distantPast
    private var lateFlush = 0
    private var lastLate = (text: "", at: Date.distantPast)
    private var activeTask: String?
    private var offline: String?   // the request that waits for this computer's network (under talk)
    private var typedCount = 0
    // A request starts on the user's words, not on GPT-Live's decision (~0.4 s earlier), and simple
    // commands run with no model at all. GPT-Live's delegation, when it comes, is matched to the request
    // already running, so the voice still says its result.
    private var claims: [String] = []                  // requests started that the voice has not delegated yet
    private var claimStarted: [String: Date] = [:]
    private var voiceFor: [String: String] = [:]       // request → the delegation whose voice says its result
    private var heldResult: [String: String] = [:]     // a result ready before the voice delegated its request
    private var offered: [Choice] = []                 // the brain asked which one: the choices shown, until answered
    private var offeredBy = ""                         // the request that offered them
    private var gates: [String: Gate] = [:]            // requests that act only once the voice confirms them
    private var fastLate: [String: String] = [:]       // words that came while a simple command ran
    private var utteranceOwner: String?                // a delegation already waiting for these words
    private var endpointTicket = 0
    private var localCount = 0
    private var takeoverAt = Date.distantPast          // the user last took the mouse or keyboard mid-request
    private var lastOutcome: (text: String, kept: String?, at: Date) = ("", nil, .distantPast)
    private var specWords: [String: String] = [:]      // what a request started on the words was started with
    private var acknowledgedAt = Date.distantPast      // the user last just said "ok", "ouais"…
    private var meaning: Meaning?                      // of the latest words, for the sound
    private var meanings = 0
    private var gesture: Gesture?                      // the last one done: what the words just after speak of
    private var latestFrame: Data?
    private var latestFrameAt = Date.distantPast       // when it was taken, not when its reading ended
    private var latestFrameCovered = false             // something in it is under a grey box
    private var lastPrefetch = Date.distantPast
    private let prefetchQueue = DispatchQueue(label: "talaria.prefetch")
    private var brainInfo: [String: Any]?   // the brain's "ready": engine, rails, model
    private var freshAsked = 0              // sessions whose brain was asked to go on with a new mind
    private var freshWaits = false          // it has not answered yet
    private var pendingOffer: String?
    private var useGPT: Bool { engine != "gemini" }   // the brain does the work, whoever speaks
    private let audio = AudioIO()
    private let screen = ScreenStreamer()
    private let actuator = Actuator()
    private let elements = ElementMap()
    private var readBaseline: [String]?   // what the window showed before the plan, when an app was opened in it
    // Actions queue only: the last words typed for this request and not sent yet, and where: what a send sends. `leaves`: typed to be sent.
    private struct Wrote { var app = "", text = "", field = "", window = "", leaves = false }
    private var wrote = Wrote()
    /// What Talaria typed in the window in front, and has not sent.
    private var draft: Wrote? { wrote.text.isEmpty || wrote.app != Inspector.frontApp()?.localizedName ?? "" || wrote.window != windowName ? nil : wrote }
    private var windowName: String { safety.frontIsMail ? "mail" : Consent.talk(safety.title) }   // a mail's title follows its subject
    private var typedThisPlan: [String] = []  // what the plan typed: its echo on screen is not a result to read
    // Actions queue only: the last text of this turn, until the plan leaves its field; and whether one was never seen in its own.
    private var typed: (text: String, before: String?, seen: Bool)?
    private var lost = false
    private var lines = Lines()
    private var launching = false    // a shortcut opened what launches apps and addresses: what is typed goes there
    private var geminiField = ""     // what the Gemini voice typed so far in the same field
    private var pictured = false     // the model was told not to click the picture of an app, in this request
    private var openedHere = false   // Talaria opened an app in this request: a paste they spoke of may have been for elsewhere
    private var begun = ""
    private var errandRuns = false   // the request under way comes from Hermes
    private var touchedAt = Date.distantPast   // the last time somebody was at this Mac, as far as is known; not Talaria's own gestures
    private static let absent: TimeInterval = 120
    /// Seconds since anything reached the Mac, Talaria's own gestures too; nil when it cannot be told.
    var idle: () -> TimeInterval? = {
        let seconds = CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: CGEventType(rawValue: ~0)!)
        return seconds.isFinite && seconds >= 0 ? seconds : nil
    }
    // The brain's current turn, filled as its actions stream in (touched on the actions queue only).
    private var turnResults: [[String: Any]] = []
    private var turnActed = false
    private var turnSlow = false
    private var turnGeneration = 0
    private var turnStops = 0
    private var turnID = ""
    private var turnInterrupted = false
    private var requestedAt = Date.distantPast {       // when the brain was last asked (actions queue only)
        didSet { seenPID = frontPID() }
    }
    private var seenPID: pid_t?                        // the app in front then
    var frontPID: () -> pid_t? = { Inspector.frontApp()?.processIdentifier }
    private let safety = SafetyGuard()
    // Gemini Live: the numbered controls go with the frames, when nobody is talking and nothing runs.
    @Locked private var controlsTold = ""
    private var toolsRunning = false
    private var agentUntil = Date.distantPast   // the Hermes agent works on what it was handed, until then at most (under talk)
    private var heardAt = Date.distantPast
    private var heardText = ""
    private var saidToGemini = ""   // heard or typed since its last turn (under talk)
    private var geminiRequests = 0   // (under talk)
    private var saidText = ""
    /// Self-test: a recorded request instead of the microphone (and no voice out loud).
    var testFeed = false
    private let monitor = InputMonitor()
    private let overlay = Overlay()
    private let marks = Marks()   // the frames of `point`
    private let pill = Pill()
    private let actions = DispatchQueue(label: "talaria.actions")
    // Cancellation: Esc, or Gemini cancelling calls because the user spoke over it. A batch of calls
    // stops at the first one done after the generation moved; calls Gemini cancelled are skipped.
    private let lock = NSLock()
    private var generation = 0
    private var stops = 0             // of those, the ones that are not just the user taking the mouse
    private var cancelledIDs = Set<String>()
    private var stopRequested = false
    private var userTookOver = false
    private var countingDown = false               // the few seconds before a form or a shortcut run (under lock)
    private var countsHands = true                  // the mouse or the keyboard stops it (under lock)
    private var countsMoves = true                  // so does the mouse when it only moves (under lock)
    private var countdownWords = ""                 // said since it began (under talk)
    private var countdownHeld = Date.distantPast    // last words, not a yes, said during it: it waits for them (under talk)
    private var countdownText = ""                  // what it is about (under talk)
    private var refusedAt = Date.distantPast        // words stopped what was about to be done (under talk)
    private var refusedSend = false                 // a send, whose text is still there (under talk)
    /// A send, a payment, a deletion or an access waits for the user's yes.
    private struct Question {
        let number: Int
        let text: String
        let about: String                  // what a yes may repeat of it
        let kind: String                   // "pay", "delete", "allow", "send" or "": « Supprime-le » says yes to one only
        let to: String                     // of a send, who it says gets it: a yes may too
        let kept: Bool                     // turned down, a text stays where it was typed
        let behind: Bool                   // of what is done behind: no task of this conversation waits for it
        var opensAt = Date()               // of what is done behind: a yes said before then is for something else
        let since = Date()
        var answer: Bool?                  // none yet; a refusal, or anything else to do, is a no
        var hand = Consent.Hand.away       // what they did with it meanwhile
        var reads = ""                     // what the voice was given to read
        var asked = Date()                 // when it was
        var readAt: Date?                  // when it began to
        var voiced = ""                    // what it said since
        var early: Date?                   // first words that came before anyone could have heard it, and what they said
        var tooEarly = ""
        var words = "" { didSet { if words.isEmpty { waited = 0 } } }  // the user's, not judged yet
        var waited = 0                     // how many of those only said « attends »
        var wordsAt = Date.distantPast     // the last of them
        var mark = 0
    }
    private var question: Question?                 // under talk
    private var questionCount = 0
    private var agreedWords: String?                // said since a yes, while its step is not done (under talk)
    private var lastCorrection = ""                 // the same, kept until it is judged
    private var agreedAt = Date.distantPast         // the last yes, and its question (under talk)
    private var agreedNumber = 0
    private var agreedKind = "", agreedTo = ""
    private var voiceUntil = Date.distantPast       // the voice was heard until then (under talk)
    private var agentRuns = false                   // the Hermes agent works on what it was handed (under talk)
    private var agentWords = ""                     // and the request it came from (the same)
    private var reconnecting = false
    /// What the capsule shows is what both voices obey, in this session and in the next ones.
    private var micOn = true {
        didSet { heeds() }
    }
    var micWanted: Bool { micOn }
    /// What is said while the key is held is for the top of the screen: this conversation does not hear it.
    private var hushed = false { didSet { if hushed != oldValue { heeds() } } }
    private func heeds() {
        audio.muted = !micOn || hushed
        for voice in [gpt, turns] as [Voice] { voice.setMuted(!micOn || hushed) }
        // Nor is it heard: the key's microphone would take its words for theirs.
        audio.silent = hushed
        for voice in [gpt, turns] as [Voice] { voice.setSilent(hushed) }
    }
    /// They speak to the top, or what they said there is being written. Main thread; read by what counts the seconds.
    var behindListens = false { didSet { if behindListens { talk.lock(); movedOn = Date(); talk.unlock() } } }
    private var movedOn = Date.distantPast          // they went on to something else than what was asked (under talk)
    private var voiceAsked = Date.distantPast       // the voice said a question, its own maybe (under talk)
    private var saidAt = Date.distantPast           // it was given something to say, which is heard a moment later (under talk)
    private var amended: String?                    // « oui, mais… », said to a question of what is done behind (under talk)
    /// `shown`: its capsule says « Micro coupé » meanwhile; a short press goes by without a word. Main thread.
    func hush(_ on: Bool, shown: Bool) {
        guard on || hushed else { return }
        if on { marks.clear() }
        hushed = on
        if shown, phase == .live, !written, !quiet { pill.setMic(on: micOn && !on && !rests); rest() }
    }
    private var speaking = false
    private var mediaRunning = false
    private var startedAt = Date.distantPast
    /// Seconds since the last key or click, wherever it went.
    private var lastTouch: () -> TimeInterval = {
        min(CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .keyDown),
            CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .leftMouseDown))
    }

    init() {
        wire()
        // Asleep, dark, locked, or another user's turn: nobody is there. The voice is paid by the second, and what is sent or
        // clicked would leave behind the lock. The lock is told to the whole Mac, at once even to an app that is not in front.
        for name in [NSWorkspace.willSleepNotification, NSWorkspace.screensDidSleepNotification, NSWorkspace.sessionDidResignActiveNotification] {
            NSWorkspace.shared.notificationCenter.addObserver(self, selector: #selector(nobodyThere), name: name, object: nil)
        }
        DistributedNotificationCenter.default().addObserver(self, selector: #selector(nobodyThere), name: .init("com.apple.screenIsLocked"),
                                                            object: nil, suspensionBehavior: .deliverImmediately)
        Activity.shared.onColor = { [weak self] in self?.overlay.redraw() }
        knownScreens = screens()
        NotificationCenter.default.addObserver(self, selector: #selector(screensChanged), name: NSApplication.didChangeScreenParametersNotification, object: nil)
    }

    /// The screens there are, and where; the self-test puts its own.
    var screens: () -> [String] = { NSScreen.screens.map { "\($0.frame) \($0.deviceDescription[.init("NSScreenNumber")] ?? "")" } }
    private var knownScreens: [String] = []

    /// A screen plugged in, removed or resized: what is planned aims at the old ones. macOS also says it for a change of
    /// brightness, and several times in a row.
    @objc private func screensChanged() {
        DispatchQueue.main.async {
            let now = self.screens()
            guard now != self.knownScreens else { return }
            self.knownScreens = now
            guard self.phase != .idle else { return }
            if self.useGPT { self.takeover(changed: true) } else { self.cancelAll(byTakeover: true) }
            // The plan made again waits for the new screens to be read: its picture and its positions are theirs.
            if self.mediaRunning { self.screen.willStart() }
            self.talk.lock(); self.latestFrame = nil; self.talk.unlock()
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                guard self.knownScreens == now, self.phase != .idle else { return }
                Trace.log("ÉCRANS : \(now.joined(separator: " | "))")
                self.overlay.fit()
                self.pill.comeBack()
                if self.mediaRunning { self.watchScreen() }
            }
        }
    }

    /// Told too to the key held down.
    var onNobody: () -> Void = {}

    /// Self-test: false, and the sleep or the lock of this Mac do not end a trial. Those a trial plays name no sender, and do.
    static var heedsMac = true

    @objc private func nobodyThere(_ told: Notification) {
        guard Self.heedsMac || told.object == nil && told.name.rawValue != "com.apple.screenIsLocked" else { return }
        DispatchQueue.main.async { self.onNobody(); if self.phase != .idle { self.stop(reason: L("Mac en veille")) } }
    }

    /// Behind the lock the rails see the login window, not the app that would be clicked: nothing starts there.
    var locked: () -> Bool = { (CGSessionCopyCurrentDictionary() as? [String: Any])?["CGSSessionScreenIsLocked"] as? Bool ?? false }
    private static var asleep: String { L("Ton écran est en veille ou verrouillé : réveille-le, puis relance Talaria.") }

    func toggle(pressed: Date = Date()) {
        switch phase {
        case .idle: start(pressed: pressed)
        case .connecting, .live: stop(reason: L("Arrêté."))
        }
    }

    func testMute() { micOn = false }
    func testMicOn() -> Bool { micOn }
    func testVoiceMuted() -> Bool { voice.muted }
    func testVoiceSilent() -> Bool { voice.silent && audio.silent }
    func testConnecting() { written = false; phase = .connecting; voiceTrying = true }
    func testNoRoute() { voice.onError?(GPTLive.noRoute) }
    func testVoiceFails(_ reason: String, quota: Bool = false, provider: String? = nil) {
        if let provider { testProvider(provider) }
        voiceFailed(reason, quota: quota)
    }
    func testProvider(_ name: String) { talk.lock(); brainInfo?["provider"] = name; talk.unlock() }
    func testApprovals() -> String { approvals }
    func testTicket(_ answer: String) { if case .success(let ticket) = HermesBridge.read(answer) { apply(ticket) } }
    func testKept(_ answer: [String: Any]) { kept(answer) }
    var testCall: GPTLive { gpt }
    var testTurns: Turns { turns }
    var testRules: Bool { !voice.instructions.isEmpty }
    var testReady: Bool { talk.lock(); defer { talk.unlock() }; return brainInfo != nil }
    func testVoiceBack() { voiceTrying = true; voice.onReady?() }
    func testFieldOpen() -> Bool { pill.testLayout().typing }
    func testTyping() -> Bool { pill.testTyping() }
    func testTakeKeys() -> Bool { pill.testTakeKeys() }
    func testCloseField() { pill.testLayout().typing = false }
    func testOpenField() { pill.testLayout().typing = true }
    /// So long after Talaria's last word or act: is the session taken for a forgotten one?
    func testForgotten(after seconds: TimeInterval) -> Bool {
        DispatchQueue.main.sync {
            defer { Activity.shared.actedAt = Date() }
            Activity.shared.actedAt = Date(timeIntervalSinceNow: -seconds)
            return forgotten()
        }
    }
    func testOpened(_ seconds: TimeInterval, touched: TimeInterval) { startedAt = Date(timeIntervalSinceNow: -seconds); lastTouch = { touched } }
    func testGreet() { helloDue = true; greet(); greet() }
    func testTellOpening() { tellOpening() }
    func testBrain(_ command: [String]) { brain.testCommand = command }
    var testBrainRuns: Bool { brain.isRunning }
    func testStopBrain() { brain.stop() }
    /// Opened by a press so many seconds ago, and not heard yet.
    func testOpening(_ seconds: TimeInterval, gemini: Bool = false) {
        wireGPT()
        (engine, phase, stopRequested) = (gemini ? "gemini" : "gpt-live", .connecting, false)
        (written, voiceTrying, helloDue, startedAt) = (false, true, true, Date(timeIntervalSinceNow: -seconds))
    }
    func testGeminiBack() { live.onReady?() }

    /// A session you open plays its sound once it really listens: a word said before that is lost. Then it says hello, unless you are
    /// already talking. Not one that comes back, nor an errand from Hermes.
    private var helloDue = false  // main thread
    var chime = Chime.play  // the self-test counts instead
    private func welcome() {
        voiceNote = ""
        helloDue = !testFeed && Settings.shared.data.hello
    }
    func testWelcome() { engine = "gpt-live"; stopRequested = false; welcome() }
    func testGreets() { let was = phase; phase = .live; greet(); phase = was }
    /// The voice chosen gave way to another: said with the hello, written when there is none.
    private var voiceNote = ""  // main thread
    private func greet() {
        guard phase == .live else { return }
        let note = voiceNote
        voiceNote = ""
        guard helloDue else {
            if !note.isEmpty { pill.appendTalaria(note) }
            return
        }
        helloDue = false
        if listens {
            Trace.log("CONNEXION : à l'écoute \(Int(Date().timeIntervalSince(startedAt) * 1000)) ms après l'appui")
            chime()
        }
        // In turns, that sound is enough: they speak first.
        talk.lock(); let talking = engine == "turns" || Date().timeIntervalSince(micLoudAt) < 1; talk.unlock()
        if talking {
            if !note.isEmpty { pill.appendTalaria(note) }
            return
        }
        if useGPT { say([L("Bonjour !"), note].filter { !$0.isEmpty }.joined(separator: " "), delegation: nil) }
        else { live.sendText("(Talaria, not the user) Say only: \(L("Bonjour !"))") }
    }

    // MARK: In writing

    /// The voice cannot be there: requests are typed and answers read. The microphone button tries the voice again.
    private var written = false      // main thread
    private var voiceTrying = false  // main thread; from the call until the voice is there, or given up
    private var rests = false        // main thread; one turn after another, and nobody spoke: the microphone waits for its button
    /// Someone listens: the microphone is on, in a session that has a voice.
    private var listens: Bool { micOn && !hushed && !written && !quiet && !rests }
    private func rest() { pill.setState(listens ? L("À l'écoute") : L("Micro coupé")) }

    /// A network that lets no call through, no microphone, the voice's quota used up: the session goes on in writing
    /// when the brain is there, else it ends on that error. `invites`: the reason already says to write.
    private func voiceFailed(_ reason: String, quota: Bool = false, invites: Bool = false) {
        DispatchQueue.main.async {
            guard !self.stopRequested, self.phase != .idle, !self.written || self.voiceTrying else { return }
            let again = self.written  // the microphone button tried once more
            self.voiceTrying = false
            self.talk.lock(); let info = self.brainInfo; self.talk.unlock()
            // The voice and the brain on the same Hermes quota: neither answers.
            guard self.useGPT, let info, !(quota && (info["provider"] as? String) == "nous") else { self.fail(reason); return }
            Trace.log("À L'ÉCRIT : \(reason)")
            self.written = true
            self.helloDue = false
            self.voice.close()
            self.pill.unhost()
            // Only the brain, which opened its session, can close it: billed by the second until then.
            if self.called { self.called = false; self.brain.send(["type": "rtc_close"]) }
            Activity.main { $0.dropped = false }
            // Nothing touched since the key or click that opened Talaria (half a second for it): the field takes the keyboard.
            let waiting = self.phase == .connecting && self.lastTouch() > Date().timeIntervalSince(self.startedAt) - 0.5
            if self.phase == .connecting { self.goLive() }
            self.pill.setMic(on: false)
            self.rest()
            self.pill.appendTalaria(reason + (again || invites ? "" : " " + L("En attendant, écris-moi ta demande.")) + " ")
            self.pill.write(takeKeys: waiting)
        }
    }

    /// The voice's call: at the start of a session, and again with the microphone button.
    private func callVoice() {
        attempt += 1
        voiceTrying = true
        if dryRun { testCalls += 1; return }
        // 25 s: past that nobody is still waiting; the trace says which step never came.
        giveUpVoice(after: 25)
        voice.withMicrophone = true
        voice.load()
        if let view = voice.view { pill.host(view) }
    }

    /// Whatever happens on the way, a session never hangs in "connecting". Only this attempt: not a later one.
    private func giveUpVoice(after seconds: Double) {
        let mine = attempt
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) {
            guard mine == self.attempt, self.voiceTrying, !self.stopRequested else { return }
            self.talk.lock(); let ready = self.brainInfo != nil; self.talk.unlock()
            Trace.log("CONNEXION : rien après \(Int(seconds)) s (cerveau \(ready ? "prêt" : "pas prêt"))")
            if ready { self.voiceFailed(L("La voix ne passe pas sur ce réseau.")) }
            else { self.fail(L("La voix ne répond pas. Vérifie ta connexion, puis réessaie.")) }
        }
    }

    /// The call goes out to Hermes: a voice that can come is there within 2 or 3 s.
    private func offer(_ sdp: String) {
        if engine == "turns" {   // nothing to open: only whether it is still this voice
            tokens += 1
            brain.send(["type": "token", "id": "token-\(tokens)"])
        } else {
            called = true
            brain.send(["type": "rtc", "sdp": sdp, "rules": true])   // `instructions` and `rtc_close`: without them it opens nothing on Nous
        }
        DispatchQueue.main.async { self.giveUpVoice(after: 10) }
    }

    // MARK: Lifecycle

    /// What Hermes gives for a session; the self-test puts its own.
    var ticket: (String?) -> Result<LiveTicket, Error> = HermesBridge.ticket(resume:)

    func start(resume: String? = nil, pressed: Date = Date()) {
        guard phase == .idle || resume != nil else { return }
        if resume == nil, !testFeed, locked() {
            pill.show()
            fail(Self.asleep)
            return
        }
        phase = .connecting
        stopRequested = false
        attempt += 1  // a connection timer left by an earlier session must not end this one
        let mine = attempt
        // A session you open is always written into Hermes, even if an errand before it ended without stop()
        // (screen sharing refused, for one) and left the journal switched off.
        if resume == nil && !testFeed { quiet = false; Journal.skip = false }
        if resume == nil {
            startedAt = pressed
            live.forget()
            safety.forgetPieces()
            pill.show()
            overlay.show()
            pill.setState(L("Connexion…"))
            (written, rests) = (false, false)
            pill.setMic(on: micOn)
            welcome()
        }
        DispatchQueue.global(qos: .userInitiated).async {
            // A brain already warmed up knows the engine and the rails: no Hermes start-up to wait for.
            self.talk.lock(); let info = self.brainInfo; self.talk.unlock()
            if resume == nil, let info, let known = info["engine"] as? String, known != "gemini", self.brain.isRunning {
                Settings.shared.applyGuard(info["guard"] as? [String: Any])
                self.engine = known
                Activity.main { $0.model = known }
                self.startGPT()
                return
            }
            if resume == nil, info == nil { self.prewarm() }  // the first call since the app opened: ready with the ticket, not after
            let ticket = self.ticket(resume)
            guard mine == self.attempt, !self.stopRequested else { return }  // stopped, and perhaps called again, meanwhile
            switch ticket {
            case .failure(let error):
                self.fail(error.localizedDescription)
            case .success(let ticket):
                self.apply(ticket)
                self.engine = ticket.engine
                let model = ticket.model
                Activity.main { $0.model = model }
                if ticket.engine != "gemini" {
                    self.startGPT()
                } else {
                    self.live.connect(ticket: ticket)
                    // Echo cancellation takes 3 to 4 s to open: do it while the connection is being made.
                    // goLive() then finds the mic open, or waits for it.
                    if resume == nil && !self.testFeed && !self.stopRequested {
                        try? self.audio.start()
                        if self.stopRequested { self.audio.stop() }
                    }
                }
            }
        }
    }

    /// What Hermes says with each session's ticket: the rails' lists and its approval mode. With the Gemini voice the
    /// brain stopped as soon as the app was open: what it said of them then may have changed.
    private func apply(_ ticket: LiveTicket) {
        Settings.shared.applyGuard(ticket.guardLists)
        if let mode = ticket.approvals { follow(approvals: mode) }
    }

    func stop(reason: String, waitForRelease: Bool = false) {
        if quiet && !testFeed { DispatchQueue.main.asyncAfter(deadline: .now() + 1) { Journal.skip = false } }  // after its last save
        quiet = false
        endErrands(L("Arrêté avant la fin."))
        stopRequested = true
        attempt += 1
        cancelAll()
        reconnecting = false
        live.close()
        endGPT(waitForRelease: waitForRelease)
        teardownMedia()
        wipe()
        overlay.hide()
        pill.setState(reason)
        pill.hide(after: 1.2)
        phase = .idle
    }

    /// What the brain could not do, as a sentence.
    static func refusal(_ error: String) -> String {
        L("Je n'y arrive pas : %@.", error.hasSuffix(".") ? String(error.dropLast()) : error)  // some already end with one
    }

    private func fail(_ message: String) {
        Trace.log("ERREUR \(message)")
        if quiet && !testFeed { quiet = false; DispatchQueue.main.asyncAfter(deadline: .now() + 1) { Journal.skip = false } }
        Activity.main { $0.failed = true; $0.add("error", message, ok: false) }
        endErrands(message)
        stopRequested = true
        reconnecting = false
        pill.setState(message)
        live.close()
        endGPT(waitForRelease: false)
        teardownMedia()
        wipe()
        overlay.hide()
        phase = .idle  // the capsule stays, with its cross: an error is never gone before it is read
    }

    /// Mic, screen frames and input watching; event monitors live on the main thread.
    private func teardownMedia() {
        let wasRunning = mediaRunning
        mediaRunning = false
        DispatchQueue.global(qos: .userInitiated).async { if self.stopRequested { self.audio.stop() } }
        guard wasRunning else { return }
        screen.stop()
        DispatchQueue.main.async { self.monitor.stop() }
    }

    private func watchScreen() {
        let data = Settings.shared.data
        // GPT-Live's brain gets a screenshot with each request and after each action: no idle stream.
        let interval = useGPT ? 3600 : data.frameInterval
        screen.willStart()
        Task {
            do {
                try await self.screen.start(interval: interval, maxWidth: data.maxFrameWidth)
            } catch {
                self.fail(Self.unshared(error, allowed: CGPreflightScreenCaptureAccess()))
            }
        }
    }

    /// Why the screen cannot be seen: the permission only when it is the permission. A screen that sleeps, or none, says so.
    static func unshared(_ error: Error, allowed: Bool) -> String {
        if allowed, (error as? SCStreamError)?.code != .userDeclined { return error.localizedDescription }
        return L("Partage d'écran refusé. Autorise Talaria Live dans Réglages Système → Confidentialité et sécurité → Enregistrement de l'écran.")
    }

    /// Runs on the main thread. A resumed session keeps the mic and frames it already has.
    private func goLive() {
        if !mediaRunning && (!dryRun || ScreenStreamer.testStart != nil) {
            controlsTold = ""
            if !useGPT && !testFeed {  // GPT-Live hears and speaks through its own WebRTC call
                do {
                    try audio.start()
                } catch {
                    fail(L("Micro indisponible : %@", error.localizedDescription))
                    return
                }
            }
            monitor.takeoverDistance = CGFloat(Settings.shared.data.takeoverDistance)
            if !dryRun { monitor.start() }
            mediaRunning = true
            watchScreen()
        }
        phase = .live
        rest()
        DispatchQueue.main.async { self.tellUpdate(); self.tellOpening() }  // once the capsule has begun: beginning clears its note
        guard forgottenCheck == nil else { return }
        forgottenCheck = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] timer in
            guard let self, self.phase != .idle else { timer.invalidate(); self?.forgottenCheck = nil; return }
            guard self.phase == .live, self.forgotten() else { return }
            Trace.log("OUBLIÉE : plus rien dit ni fait, la séance se ferme")
            self.stop(reason: L("Terminé."))
        }
    }
    private var forgottenCheck: Timer?
    private static var unheard: String { L("Je n'ai pas bien entendu, tu peux répéter ?") }

    /// A session left open ends by itself, as if you had closed it: two minutes in which Talaria has said and done
    /// nothing. Words heard do not count, or a television would keep it open for ever; but it waits for a pause in them,
    /// five minutes in all at most, so as never to cut you off. Choices on screen, a question that ended the last request, or
    /// macOS's own for the calendar, also have five minutes to be answered. Main thread.
    private func forgotten() -> Bool {
        let activity = Activity.shared, now = Date(), waits = agenda.asking   // for the user, who may be away
        talk.lock(); let busy = activeTask != nil && !waits || toolsRunning || agentUntil > now, outcome = lastOutcome; talk.unlock()
        if busy || activity.busy && !waits || activity.speaking || activity.countdown != nil || written || pill.writing {
            activity.actedAt = now  // the two minutes start once that is over
            return false
        }
        // Not a question the voice asks by itself (« Autre chose ? »), nor the one after a noise.
        let asks = Activity.isQuestion(outcome.text) && outcome.text != Self.unheard && outcome.at > max(activity.lastHeard, startedAt)
        let silence = now.timeIntervalSince(activity.actedAt)
        return silence >= 300 || (silence >= 120 && !asks && !waits && activity.choices.isEmpty && now.timeIntervalSince(activity.lastHeard) >= 5)
    }

    /// A plugin updated without its app (« hermes plugins update »): the two may no longer understand each other. Said
    /// in a session, while the capsule is there to be read. Main thread.
    private func tellUpdate() {
        let plugin = Activity.shared.update
        guard !plugin.isEmpty, phase == .live, updateTold != Activity.shared.sessionID else { return }
        updateTold = Activity.shared.sessionID  // once a session, not each time the voice comes back
        pill.note(L("Talaria a été mis à jour : lance « hermes talaria app » pour mettre l'app à jour (%@ → %@).", Self.version, plugin), seconds: 10)
    }
    private var updateTold = 0

    /// Talaria came on by itself among what opens with the Mac: said once, in the first session after that, and again in the
    /// next one if it was gone before it could be read. Main thread.
    private func tellOpening() {
        guard LoginItem.untold, !quiet, !written, Activity.shared.note.isEmpty else { return }
        let line = L("Je m'ouvre maintenant avec ton Mac.") + " " + L("Tu peux l'enlever sur ma page dans Hermes.")
        let session = Activity.shared.sessionID
        pill.note(line, seconds: 8)
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
            if self.phase == .live, Activity.shared.sessionID == session, Activity.shared.note == line { LoginItem.untold = false }
        }
    }
    private static let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""

    // MARK: Wiring

    private func wire() {
        live.onReady = { [weak self] in
            DispatchQueue.main.async {
                guard let self, !self.stopRequested else { return }
                self.reconnecting = false
                Activity.main { $0.dropped = false }
                self.goLive()
                self.greet()
            }
        }
        live.onAudio = { [weak self] pcm in
            guard let self else { return }
            self.speaking = true
            self.talk.lock(); self.voiceUntil = max(self.voiceUntil, Date()).addingTimeInterval(Double(pcm.count) / 48_000); self.talk.unlock()
            if !self.testFeed { self.audio.play(pcm) }
        }
        live.onInterrupted = { [weak self] in
            guard let self else { return }
            self.audio.interruptPlayback()
            self.speaking = false
            self.talk.lock(); self.voiceUntil = min(self.voiceUntil, Date()); self.talk.unlock()
        }
        live.onUserText = { [weak self] text in
            guard let self else { return }
            self.talk.lock(); self.heardAt = Date(); self.heardText += text; self.saidToGemini += text; self.talk.unlock()
            self.actions.async { self.wrote = Wrote() }
            self.pill.appendYou(text)
            if FastPath.parse(text) == .stop { self.cancelAll(); self.wipe() }  // at once, without waiting for the model
            self.saidOverCountdown(text)
        }
        live.onModelText = { [weak self] text in
            guard let self else { return }
            self.talk.lock(); self.saidText += text; self.talk.unlock()
            self.voiceSaid(text)
        }
        live.onTurnComplete = { [weak self] in
            guard let self else { return }
            self.speaking = false
            self.talk.lock()
            let heard = self.heardText, said = self.saidText
            self.heardText = ""; self.saidText = ""
            self.saidToGemini = ""; self.geminiRequests += 1
            self.talk.unlock()
            if !heard.isEmpty || !said.isEmpty { Trace.log("GEMINI entendu \(Trace.size(heard)) → dit \(Trace.size(said))") }
            self.pill.newTurn()
            if self.phase == .live { self.rest() }
        }
        live.onToolCalls = { [weak self] calls in self?.runToolCalls(calls) }
        live.onToolCancel = { [weak self] ids in self?.cancel(ids: ids) }
        live.onGoAway = { [weak self] in self?.reconnect() }
        live.onClosed = { [weak self] message in
            guard let self, !self.stopRequested else { return }
            if let message, message.lowercased().contains("quota") {
                self.fail(L("Le quota de ta clé Gemini est atteint. Attends qu'il se renouvelle, ou vérifie la facturation sur aistudio.google.com."))
            } else if self.live.resumeHandle != nil && !self.reconnecting {
                self.reconnect()
            } else {
                self.fail(L("Connexion perdue") + (message.map { " : \($0)" } ?? "."))
            }
        }

        audio.onLevel = { [weak self] in self?.hears($0) }
        audio.onMicChunk = { [weak self] pcm in
            guard let self, self.micOn, !self.hushed else { return }
            self.live.sendAudio(pcm)
        }
        screen.onFrame = { [weak self] jpeg, at, covered in
            guard let self else { return }
            if self.useGPT {
                self.talk.lock(); self.latestFrame = jpeg; self.latestFrameAt = at; self.latestFrameCovered = covered; self.talk.unlock()
            } else {
                self.live.sendFrame(jpeg)
                self.tellControls()
            }
        }
        screen.mayShow = { [weak self] in self?.safety.frontIsProtected() == nil }
        screen.onHidden = { [weak self] in
            guard let self else { return }
            self.talk.lock(); self.latestFrame = nil; self.talk.unlock()
            self.noteToModel("[Talaria] The screen is hidden: a protected app or site (password, bank, taxes) is in "
                             + "front. Do nothing on it; tell the user it is theirs to handle.")
            self.pill.note(L("Talaria ne regarde pas cette fenêtre (protégée)."), seconds: 4)
        }

        screen.onUnread = { [weak self] first in
            guard let self else { return }
            if first, !self.screen.reader.ready { self.pill.note(L("Je prépare la lecture de l'écran. En attendant, je travaille sans image."), seconds: 6) }
            guard !self.useGPT else { return }   // the brain is told with the request, or with the results
            self.talk.lock(); let running = self.toolsRunning; self.talk.unlock()
            if first, !running { self.live.sendNote("[Talaria] " + Self.unreadForGemini) }   // else with what the tool answers
            self.tellControls()
        }

        Activity.shared.underWay = { [weak self] id in self?.isActive(id) ?? false }
        actuator.onCursor = { [weak self] point in self?.overlay.cursor(point) }

        monitor.onDoubleEscape = { [weak self] in self?.stop(reason: L("Arrêté (Échap).")) }
        monitor.onEscape = { [weak self] in
            guard let self else { return }
            // Pressed in an app for the app's own sake, it leaves the agent in the background to its work, and a question of what is done there.
            self.talk.lock(); let behind = self.question?.behind ?? false; self.talk.unlock()
            if behind { if self.pill.hasKeys { self.refuse() }; return }
            let mine = Activity.shared.busy || Activity.shared.countdown != nil || self.pill.hasKeys
            self.cancelCurrent()
            if mine { self.stopAgent() }
        }
        monitor.onUserActivity = { [weak self] in
            guard let self, self.phase == .live else { return }
            self.overlay.cursor(nil)
        }
        monitor.onTakeover = { [weak self] changed, scrolled in self?.takeover(changed: changed, scrolled: scrolled) }
        monitor.onKey = { [weak self] keys in self?.actions.async { self?.theirKey(keys) } }

        pill.onSubmit = { [weak self] text, asked in self?.submitted(text, asked) }
        pill.onYes = { [weak self] number in self?.clickedYes(number) }
        pill.onStop = { [weak self] in self?.pressStop() }
        pill.onToggleMic = { [weak self] in self?.toggleMic() }
        pill.onCancel = { [weak self] in self?.refuse() }
        pill.onChoose = { [weak self] number in self?.choose(number) }
    }

    /// The capsule's stop button: a running task first, as Esc does, and the agent in the background, or, in turns, the voice alone;
    /// the session once nothing runs, as ⌃Espace does.
    func pressStop() {
        let now = Activity.shared
        if now.speaks, !now.busy, now.countdown == nil { return voice.cut() }
        if !stopWork() { stop(reason: L("Arrêté.")) }
    }

    /// What runs, or is about to; the session goes on. False: there was nothing.
    func stopWork() -> Bool {
        guard Activity.shared.busy || Activity.shared.countdown != nil || agentWorks else { return false }
        cancelCurrent()
        stopAgent()
        return true
    }

    private var agentWorks: Bool { talk.lock(); defer { talk.unlock() }; return agentRuns }

    /// The agent works in the background, or no longer does.
    private func agent(_ runs: Bool) {
        talk.lock(); agentRuns = runs; agentUntil = runs ? Date().addingTimeInterval(900) : .distantPast; talk.unlock()  // AGENT_TIMEOUT_S in brain.py
        Activity.main { $0.agent = runs }
    }

    /// Told even when none is known here: the task just stopped may have been starting one.
    private func stopAgent() {
        if agentWorks { Trace.log("AGENT : arrêté à ta demande") }
        agent(false)
        brain.send(["type": "stop_agent"])  // its end is announced, and said
    }

    /// Where the capsule is: put down anywhere, or kept at the top of the screen. Main thread.
    func setPlace(_ place: String) {
        guard ["free", "top"].contains(place) else { return }
        Activity.shared.atTop = place == "top"
        pill.changePlace()
    }
    func stepAside(_ on: Bool) { pill.stepAside(on) }
    func onThrough(_ told: @escaping (Bool) -> Void) { pill.onThrough = told }

    func toggleMic() {
        if quiet { return }  // opened by Hermes for an errand: no voice, nothing to listen with
        if written {
            guard !voiceTrying else { return }
            micOn = true
            pill.setState(L("Connexion…"))
            callVoice()
            return
        }
        voice.cut()
        if rests { rests = false } else { micOn.toggle() }
        pill.setMic(on: micOn)
        if phase == .live { rest() }
        if micOn { voice.listen() }
    }

    /// A request typed on the Talaria page in Hermes: as if typed in the capsule.
    func ask(_ text: String) {
        if answers(text) { return }  // it never says yes to a question: only the user's own words do
        leaveBehind()
        pill.typed(text)
        request(text)
    }

    private func request(_ text: String) {
        if useGPT { typed(text); return }
        lock.lock(); let counting = countingDown; lock.unlock()
        if asking || counting { cancelAll() }
        talk.lock(); saidToGemini += " " + text; talk.unlock()
        actions.async { self.wrote = Wrote() }
        live.sendText(text)
    }

    /// Words typed in the capsule; `asked`: the question on screen when they were begun, the only one they can say yes to.
    private func submitted(_ text: String, _ asked: Int) {
        monitor.sent()
        let open = asking
        if answers(text, asked) { return }
        leaveBehind()
        if open { pill.typed(text) }
        request(text)
    }

    /// Typed words that stop what runs, or say all they have to say to the question on screen: no request of their own.
    private func answers(_ text: String, _ asked: Int = 0) -> Bool {
        talk.lock(); let open = question?.answer == nil ? question : nil, agent = agentRuns, runs = activeTask != nil || open != nil; talk.unlock()
        let stop = FastPath.parse(text) == .stop
        if stop { wipe() }
        if FastPath.stopsAgent(text), agent || stop && runs {
            if open != nil || stop { refuse() }
            stopAgent()
            return true
        }
        if let open, open.behind {
            switch FastPath.reply(text, kind: open.kind) {
            case .yes: if asked == open.number { agree(open.number) }
            case .waits, .more, .unclear: break
            case .no: refuse()
            case .otherwise where asked == open.number: amend(open.number, text)
            default:
                guard stop else { return false }
                refuse()
            }
            return true
        }
        guard let open else {
            lock.lock(); let counting = countingDown; lock.unlock()
            talk.lock(); let about = countdownText; talk.unlock()
            // « Oui, mardi » is not that yes: it corrects what is about to be done.
            return counting && (FastPath.isYes(text, to: about)
                || FastPath.leavesQuestion(text, to: about) && (FastPath.isFiller(text) || !FastPath.opensWithYes(text)))
        }
        if FastPath.isYes(text, to: open.about, kind: open.kind, naming: open.to) {
            if asked == open.number { agree(open.number) }
            return true
        }
        if FastPath.leavesQuestion(text, to: open.about, kind: open.kind, naming: open.to) { return true }
        guard FastPath.isBareRefusal(text) || stop else { return false }
        refuse()
        return true
    }

    /// « Non », with its button, in writing or with the key held.
    func refuse() {
        talk.lock(); if question?.behind == true { refusedAt = Date() }; talk.unlock()
        cancelCurrent()
    }

    /// Cancels what is running or about to run; the session goes on.
    func cancelCurrent() {
        voice.cut()
        talk.lock(); gesture?.cut = false; let kept = question?.kept ?? false; talk.unlock()
        cancelAll()
        dropChoices()
        wipe()
        if useGPT { cancelTask(say: kept ? Self.nothingLeft : L("D'accord, j'arrête.")) }
    }

    /// What it showed on the screen goes.
    private func wipe() {
        DispatchQueue.main.async { self.marks.clear() }
        overlay.clearDrawings()
    }

    // MARK: Errands from a Hermes conversation

    // The agent of a Hermes conversation hands Talaria an on-screen errand (the plugin's talaria_do tool). The brain
    // does it with the same hands as a spoken request and the capsule shows it; the answer goes back in writing, not
    // aloud. With no session open, a quiet one opens for it (no voice, no microphone) and closes once it is done.
    // `ended`: it needed the user's yes, and did not get it.
    private var errands: [String: (done: Bool, text: String, steps: [String], failed: Bool, ended: Bool)] = [:]  // under `talk`
    private var errandCount = 0
    var readyWithin: TimeInterval = 30   // how long the first one waits for the brain
    private var quiet = false
    private var fromBehind: [String: Any]?  // under talk: the question these words answered there, on their way to `sendTask`
    private var given = false  // opened for what they asked behind: the quiet session answers them, not the agent

    /// The agent called with the key held down is at work: the screen was not given to it.
    var agentBehind: () -> Bool = { false }
    /// The brain of what is asked behind has said what the user protects now: the lists are there before the one here is ready.
    var guardKnown: () -> Bool = { false }

    /// Main thread.
    func errand(_ text: String) -> [String: Any] {
        if agentBehind() { return ["ok": false, "error": "behind"] }  // nothing tells whose errand it is
        // A Gemini session has no brain to do it: the agent is told at once, and uses its own computer tools.
        if phase == .connecting || (phase == .live && !useGPT) { return ["ok": false, "error": "busy"] }
        if locked() { return ["ok": false, "error": Self.asleep] }
        leaveBehind()  // one question at a time: this one may have its own
        errandCount += 1
        let id = "hermes-\(errandCount)"
        if phase == .idle {
            Journal.skip = true
            if let error = openQuiet() { return ["ok": false, "error": error] }
        }
        talk.lock()
        errands[id] = (false, "", [], false, false)
        let previous = activeTask
        activeTask = id
        lateWords = ""
        talk.unlock()
        if let previous { withdraw(previous) }
        pill.typed(text)
        actions.async { if self.guarded(id) { self.sendTask(id: id, text: text) } }
        return ["ok": true, "id": id]
    }

    /// A session with no voice and no microphone, for one request; why it could not open.
    private func openQuiet() -> String? {
        quiet = true
        given = false
        stopRequested = false
        engine = "gpt-live"  // the brain does the work, with no voice call
        wireGPT()
        if !brain.isRunning {
            talk.lock(); brainInfo = nil; talk.unlock()
            if let error = brain.start() {
                quiet = false
                return error.localizedDescription
            }
        }
        pill.show()
        if !dryRun { overlay.show() }
        goLive()
        pill.setMic(on: false)  // nothing listens in a quiet session
        return nil
    }

    /// Asked with the key held down, then given the screen: it starts in front as their own words. Why it could not, if so.
    /// `before`: the question they answered there. They never answer one that waits here. `opening`: all they asked for, and it was found: nothing
    /// else is done of it, which needs no yes. `typed`: how long ago they pressed a key, since the shortcut.
    func inFront(_ words: String, _ before: [String: Any] = [:], opening: FastCommand? = nil, typed: TimeInterval? = nil) -> String? {
        func start() {
            if let opening {
                if let typed { monitor.typed(typed) }
                leaveBehind()
                pill.typed(words)
                return runFast(opening, words: words, id: typedID(), alone: true)
            }
            talk.lock(); fromBehind = before; talk.unlock()
            ask(words)
            talk.lock(); fromBehind = nil; talk.unlock()
        }
        if locked() { return Self.asleep }
        if phase == .connecting { return L("La conversation est en train de s'ouvrir. Redemande-moi dans un instant.") }
        if phase == .live {
            actions.async {  // a picture of before may be there, or on its way: it shows what they had just left
                self.screen.captureNowAndWait()
                self.talk.lock(); self.latestFrame = nil; self.talk.unlock()
            }
            start()
            return nil
        }
        if let error = openQuiet() { return Self.refusal(error) }
        given = true
        DispatchQueue.main.async {  // once the capsule is there, which forgets what came before it
            Activity.shared.given = true
            start()
        }
        return nil
    }

    /// The sites and apps the user protects come with the brain's "ready": until then, nothing of the screen is read or sent. The
    /// session ends when it does not come, and nothing else of it starts. On the actions queue. `alone`: only something to open, which
    /// looks at nothing: the lists are enough, whichever brain says them first.
    private func guarded(_ id: String, alone: Bool = false) -> Bool {
        func ready() -> Bool { talk.lock(); defer { talk.unlock() }; return brainInfo != nil }
        guard !ready() else { return true }
        let limit = Date().addingTimeInterval(readyWithin)
        while !ready() {
            guard isActive(id), !stopRequested else { return false }
            if alone, guardKnown() { return true }
            guard Date() < limit else {
                talk.lock(); activeTask = nil; talk.unlock()
                DispatchQueue.main.async { self.fail(L("Le cerveau de Talaria ne répond pas. Réessaie dans un instant.")) }
                return false
            }
            usleep(20_000)
        }
        screen.captureNowAndWait()   // one may be under way, begun before it was known what to leave out
        talk.lock(); latestFrame = nil; talk.unlock()
        return true
    }

    func errandResult(_ id: String) -> [String: Any] {
        talk.lock(); defer { talk.unlock() }
        guard let errand = errands[id] else { return ["ok": false, "error": "unknown_errand"] }
        var out: [String: Any] = ["ok": true, "done": errand.done, "steps": errand.steps]
        if !errand.done, activeTask == id, question != nil || offline == id { out["asking"] = true }
        if errand.done {
            out["text"] = errand.text
            if errand.failed { out["failed"] = true }
            if errand.ended { out["ended"] = true }
            errands[id] = nil
        }
        return out
    }

    /// The session is over: its unfinished errands are too, else their conversation would wait three minutes for nothing.
    private func endErrands(_ why: String) {
        talk.lock(); defer { talk.unlock() }
        for (id, errand) in errands where !errand.done { errands[id] = (true, why, errand.steps, true, errand.ended) }
    }

    /// Stopped by the user: its conversation is told, and a quiet session closes.
    private func dropErrand(_ id: String) {
        talk.lock()
        let mine = errands[id].map { !$0.done } ?? false
        if mine { errands[id]!.done = true; errands[id]!.text = question?.kept == true ? Self.nothingLeft : L("Arrêté."); errands[id]!.ended = question != nil }
        talk.unlock()
        if mine || given { closeQuietSoon() }
    }

    /// The conversation's Stop button.
    func cancelErrand(_ id: String) {
        guard isActive(id) else { return }
        withdraw(id)
        finish(id, text: L("Arrêté."))
    }

    private func noteStep(_ id: String, _ name: String, _ args: [String: Any], _ result: [String: Any]) {
        let failed = (result["ok"] as? Bool) == false
        let result = elements.covered(result) as? [String: Any] ?? [:]   // read by the agent's model
        let step = Activity.describe(name, args, result) + (failed ? " (\(result["error"] as? String ?? "failed"))" : "")
        talk.lock()
        if errands[id] != nil { errands[id]!.steps.append(step) }
        talk.unlock()
    }

    private var progressToldAt = Date.distantPast

    /// What Talaria is doing, as quiet context for the voice (never said aloud): asked « t'en es où ? » during a long
    /// task, it knows. At most every 2 s.
    private func tellVoiceProgress(_ id: String, _ name: String, _ args: [String: Any], _ result: [String: Any]) {
        guard useGPT, Date().timeIntervalSince(progressToldAt) >= 2 else { return }
        talk.lock(); let delegation = voiceFor[id]; talk.unlock()
        guard let delegation else { return }
        progressToldAt = Date()
        let done = (result["ok"] as? Bool) == false ? "a échoué" : "fait"
        voice.note("Talaria travaille encore sur la demande. Dernière étape (\(done)) : \(Activity.describe(name, args, elements.covered(result) as? [String: Any] ?? [:])).",
                   delegation: delegation)
    }

    /// In place of a picture that could not be read, so what it shows could not be covered. The same words as on Windows and Linux.
    private static let unread = "L'écran n'a pas pu être vérifié, il n'est donc pas joint. Sers-toi de la liste et n'invente rien."
    private static let unreadForGemini = "The screen could not be checked, so no picture of it is sent. Use the list of controls and make nothing up."

    private func noteToModel(_ text: String) {
        if useGPT { brain.send(["type": "note", "text": text]) } else { live.sendNote(text) }
    }

    // MARK: Gemini Live engine

    /// Sends the numbered controls when they changed. Not while someone talks or a tool runs: text sent then would
    /// cut the model off (tool results carry the list themselves).
    private func tellControls() {
        talk.lock()
        let quiet = !speaking && !toolsRunning && Date().timeIntervalSince(heardAt) > 1.5
        talk.unlock()
        guard quiet, phase == .live else { return }
        actions.async {
            guard self.safety.frontIsProtected() == nil else { return }
            self.elements.capture()
            let list = self.controlList()
            guard !list.isEmpty, list != self.controlsTold, !self.speaking, !self.toolsRunning else { return }
            self.controlsTold = list
            self.live.sendNote(list)
        }
    }

    func testFeedAudio(_ pcm: Data) { live.sendAudio(pcm) }
    var testBusy: Bool { speaking || toolsRunning }

    // MARK: GPT-Live engine

    /// Starts the brain ahead of time (after an install, at the first call, and after each session), so a session starts
    /// without waiting for Hermes.
    func prewarm() {
        wireGPT()
        guard !brain.isRunning else { return }
        talk.lock(); brainInfo = nil; talk.unlock()
        if let error = brain.start() { NSLog("Talaria Live: brain warm-up failed: \(error.localizedDescription)") }
    }

    /// A session written into Hermes by the brain, when it runs (Journal).
    func journal(_ id: String) -> [String: Any]? { brain.journal(id) }

    /// Another process takes its place, for a session already open too.
    private func replaceBrain() {
        brain.stop()
        if let error = brain.start() { NSLog("Talaria Live: brain replacement failed: \(error.localizedDescription)") }
    }

    private func startGPT() {
        wireGPT()
        if !brain.isRunning, let error = brain.start() {
            fail(L("Le cerveau de Talaria n'a pas démarré : %@", error.localizedDescription))
            return
        }
        brain.send(["type": "warm"])  // its model connection opens while the voice connects
        DispatchQueue.main.async { if !self.stopRequested { self.callVoice() } }
    }

    /// The Hermes page chose another voice or another model: Hermes keeps the choice (the plugin's own settings),
    /// and the brain starts again with it. A session under way ends with what it started with.
    /// Nil once asked: the state says what became of it. Else why nothing was asked.
    @discardableResult func choose(_ which: String, _ value: String) -> String? {
        let parts = value.split(separator: " ", maxSplits: 1).map(String.init)
        let arguments: [String]
        switch which {
        case "voice" where ["turns", "gpt-live", "gemini"].contains(value): arguments = ["--voice", value]
        case "brain" where parts.count == 2 && !parts[0].hasPrefix("-"): arguments = ["--provider=" + parts[0], "--model=" + parts[1]]
        case "effort" where ["default", "none", "minimal", "low", "medium", "high", "xhigh"].contains(value): arguments = ["--effort", value]
        case "journal" where ["on", "one", "off"].contains(value): arguments = ["--journal", value]
        case "color" where value == "theme" || value.range(of: "^#[0-9a-fA-F]{6}$", options: .regularExpression) != nil:
            arguments = ["--color", value]
        case "heard", "rules", "protect", "unprotect": arguments = Self.typed
        default: return "unknown_choice"
        }
        // A protection is added at any time, and nothing that holds during a session is taken away in the middle of it.
        if phase != .idle, ["unprotect", "rules"].contains(which) { return "in_session" }
        if which == "color" { pickColor(value); return nil }
        guard !Activity.shared.choosing else { return "busy" }
        Activity.shared.choice = which
        Activity.shared.choiceError = ""
        Activity.shared.choosing = true
        var fields: [String: String] = which == "brain" ? ["provider": parts[0], "model": parts[1]] : [which: value]
        if which == "protect" { fields["app"] = AppFinder.called(value) }
        saveChoice(fields, arguments) { answer in
            let activity = Activity.shared
            activity.choosing = false
            guard (answer?["ok"] as? Bool) == true, let answer else {
                activity.choiceError = (answer?["error"] as? String) ?? L("Hermes n'a pas gardé ce choix. Réessaie.")
                return
            }
            self.kept(answer)
            Trace.log("CHOIX \(which)")
            // The running brain takes a new model or effort itself, from the next request on. Only the voice needs
            // a fresh brain: two seconds, for the previous one to be gone before the next one starts.
            if self.phase == .idle, which == "voice" {
                self.talk.lock(); self.brainInfo = nil; self.talk.unlock()
                self.brain.stop()
                DispatchQueue.main.asyncAfter(deadline: .now() + 2) { if self.phase == .idle { self.prewarm() } }
            }
        }
        return nil
    }

    /// A setting was kept: what the page shows of the brain, and what the app knows of it.
    private func kept(_ answer: [String: Any]) {
        let about = answer.filter { $0.key != "ok" && !(colorSaving && $0.key == "color") }  // the colour just picked is not in it yet
        Activity.shared.brain.merge(about.filter { $0.key != "guard" }) { $1 }
        // The running brain already works with it: what the app knows of it follows. A protection counts at once.
        talk.lock(); brainInfo?.merge(about) { $1 }; talk.unlock()
        Settings.shared.applyGuard(about["guard"] as? [String: Any])
    }

    /// Keeps a setting: through the brain already running (Hermes loaded: about 10 ms), else, or if it does not
    /// answer within 5 s (a brain from before this version), through `hermes talaria choose` (about 1.5 s), which reads what
    /// a person typed on its input: its arguments can be read by every program of the Mac.
    /// `done` runs on the main thread.
    var hermesKeeps: ([String], String?) -> [String: Any]? = { arguments, input in  // the self-test's own is never Hermes
        HermesBridge.answer(["talaria", "choose"] + arguments, timeout: 40, input: input)
    }
    private static let typed = ["--stdin"]
    private var chooseRef = 0
    private var chooseWaiters: [Int: ([String: Any]?) -> Void] = [:]  // main thread
    private func saveChoice(_ fields: [String: String], _ arguments: [String], _ done: @escaping ([String: Any]?) -> Void) {
        let viaHermes = {
            DispatchQueue.global(qos: .userInitiated).async {
                let input = arguments == Self.typed ? (try? JSONSerialization.data(withJSONObject: fields)).flatMap { String(data: $0, encoding: .utf8) } : nil
                let answer = self.hermesKeeps(arguments, input)
                DispatchQueue.main.async { done(answer) }
            }
        }
        talk.lock(); let ready = brainInfo != nil; talk.unlock()
        guard ready, brain.isRunning else { viaHermes(); return }
        chooseRef += 1
        let ref = chooseRef
        chooseWaiters[ref] = done
        var message: [String: Any] = ["type": "choose", "ref": ref]
        fields.forEach { message[$0.key] = $0.value }
        brain.send(message)
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) {
            if self.chooseWaiters.removeValue(forKey: ref) != nil { viaHermes() }
        }
    }

    /// A colour shows at once, in the capsule and on the page; Hermes keeps it in the background, the last one
    /// picked winning when several come quickly. Main thread.
    private var colorWanted: String?
    private var colorSaving = false
    private var colorKept: Any?
    private func pickColor(_ value: String) {
        if !colorSaving { colorKept = Activity.shared.brain["color"] }
        Activity.shared.colorError = ""
        Activity.shared.brain["color"] = value == "theme" ? "" : value
        colorWanted = value
        saveColor()
    }
    private func saveColor() {
        guard !colorSaving, let value = colorWanted else { return }
        colorWanted = nil
        colorSaving = true
        saveChoice(["color": value], ["--color", value]) { answer in
            self.colorSaving = false
            if (answer?["ok"] as? Bool) == true {
                self.colorKept = value == "theme" ? "" : value
                Trace.log("CHOIX color")
            } else if self.colorWanted == nil {
                Activity.shared.colorError = (answer?["error"] as? String) ?? L("Hermes n'a pas gardé ce choix. Réessaie.")
                Activity.shared.brain["color"] = self.colorKept
            }
            self.saveColor()
        }
    }

    /// How loud the microphone is now.
    private func hears(_ mic: Double) {
        talk.lock(); defer { talk.unlock() }
        // The room's level is learned fast over the first measures (a few seconds), then slowly.
        micSamples += 1
        let rate = micSamples < 40 ? 0.1 : 0.01
        micFloor = mic < micFloor ? mic : micFloor + (mic - micFloor) * rate
        if mic > max(0.015, micFloor * 4) { micLoudAt = Date() }
    }

    private var gptWired = false
    private var attempt = 0
    private var micFloor = 0.01                 // the microphone's quiet level, learned as it goes
    private var micSamples = 0
    private var micLoudAt = Date.distantPast    // last time it heard more than that: the user speaking
    private var taskWords = "", taskID = ""   // the request the brain is on

    private func wireGPT() {
        guard !gptWired else { return }
        gptWired = true
        wire(gpt)
        wire(turns)
        turns.send = { [weak self] in self?.brain.send($0) }
        turns.yours = { [weak self] in self?.yours() }
        turns.onTurn = { [weak self] now in
            guard let self else { return }
            self.rests = now == .rests
            Activity.main { $0.speaks = now == .says }
            if now == .listens { Activity.main { $0.actedAt = Date() } }
            guard self.phase == .live, !self.stopRequested, !self.written, !self.quiet, !self.hushed else { return }
            self.pill.setMic(on: self.micOn && !self.rests)
            self.talk.lock(); let idle = self.activeTask == nil; self.talk.unlock()
            if idle { self.rest() }
        }
        wireBrain()
    }

    /// One turn after another: is it for them to speak, and about which question? 0: about anything.
    private func yours() -> Int? {
        guard phase == .live, micOn, !hushed, !written, !quiet else { return nil }
        lock.lock(); let counting = countingDown; lock.unlock()
        talk.lock(); defer { talk.unlock() }
        if let open = question, open.answer == nil { return open.number }
        return activeTask == nil && utteranceOwner == nil && !counting && !toolsRunning ? 0 : nil
    }

    private func wire(_ voice: Voice) {
        voice.onOffer = { [weak self] sdp in
            guard let self, !self.stopRequested else { return }
            self.talk.lock()
            let ready = self.brainInfo != nil
            if !ready { self.pendingOffer = sdp }
            self.talk.unlock()
            if ready { self.offer(sdp) }  // else sent once the brain is ready
        }
        voice.onReady = { [weak self] in
            DispatchQueue.main.async {
                guard let self, !self.stopRequested else { return }
                self.voiceTrying = false
                if self.written {  // back, with the microphone button
                    self.written = false
                    self.pill.setMic(on: self.micOn)
                }
                self.goLive()
                self.greet()
            }
        }
        voice.onUserText = { [weak self] delta in
            guard let self else { return }
            self.talk.lock()
            let now = Date()
            // "Stop" is never the end of the previous sentence: it is a request of its own, at once.
            let stop = FastPath.parse(delta) == .stop
            // Words that follow small talk not yet taken as a request ("Bonjour… ouvre Notes") start afresh.
            let unconfirmed = self.activeTask.flatMap { self.gates[$0]?.isWaiting } ?? false
            // Only a spoken request goes on with later words: a typed one or one from Hermes never had them.
            let spoken = self.activeTask.map { !$0.hasPrefix("typed-") && !$0.hasPrefix("hermes-") } ?? false
            let continuesRequest = spoken && now < self.lateUntil && self.question == nil
                && now.timeIntervalSince(self.lastUserWords) < 2.5 && !stop && !unconfirmed
            if continuesRequest {
                let more = !self.lateWords.isEmpty
                self.lateWords += delta
                self.wonder(FastPath.cleaned(self.lateWords), more: more)
                self.lateUntil = now.addingTimeInterval(1.5)
                self.lateFlush += 1
                let ticket = self.lateFlush
                DispatchQueue.global().asyncAfter(deadline: .now() + 0.4) { self.flushLateWords(ticket) }
            } else {
                if self.staleTalk { self.utterance = "" }
                self.ownFrom = self.judged
                let more = self.utterance.count > self.ownFrom
                if !more { self.utteranceBegan = now }
                self.utterance += delta
                let sound = self.wonder(self.ownWords, more: more)
                self.endpointTicket += 1
                let ticket = self.endpointTicket
                let settle = stop ? 0.2 : Settings.shared.data.speculativeSettle  // "stop" never waits
                DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + settle) { self.endpoint(ticket) }
                if sound, !stop { DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + Self.gestureSettle) { self.endpoint(ticket, early: true) } }
            }
            self.lastUserWords = now
            // While the user speaks, take the screenshot the request will need: ready when it is understood.
            let prefetch = Date().timeIntervalSince(self.lastPrefetch) > 1.0
            if prefetch { self.lastPrefetch = Date() }
            self.talk.unlock()
            self.saidOverCountdown(delta)
            if prefetch, self.phase == .live {
                self.prefetchQueue.async { self.screen.captureNowAndWait() }
                DispatchQueue.global(qos: .userInitiated).async { self.elements.capture() }
            }
            self.pill.appendYou(delta)
        }
        voice.onVoiceText = { [weak self] delta in self?.voiceSaid(delta) }
        voice.onReconnecting = { [weak self] dropped in
            guard let self, self.phase == .live else { return }
            Trace.log(dropped ? "VOIX : connexion coupée, j'attends qu'elle revienne" : "VOIX : connexion revenue")
            Activity.main { $0.dropped = dropped }
        }
        voice.onLevels = { [weak self] mic, out in  // the sphere moves with both voices; a pause in the words is told
            guard let self else { return }           // from a pause in the voice
            Activity.main { activity in
                activity.mic(mic)
                if out > 0.01 { activity.voice(out, seconds: 0.15) }
            }
            self.hears(mic)
            if out > 0.01 { self.talk.lock(); self.voiceUntil = Date(); self.talk.unlock() }
        }
        voice.onDelegation = { [weak self] id in self?.delegated(id) }
        voice.onClosed = { [weak self] message in
            guard let self, !self.stopRequested else { return }
            self.voiceFailed(message ?? L("La session GPT-Live s'est terminée."), invites: self.engine == "turns" && self.turns.invites)
        }
        voice.onError = { [weak self] message in
            NSLog("Talaria Live: GPT-Live: \(message)")
            guard let self, self.voiceTrying else { return }
            // Just woken, its network is not back yet: called again each second, 8 s after the opening at most.
            if message == GPTLive.noRoute, self.phase == .connecting, Date().timeIntervalSince(self.startedAt) < 8 {
                let mine = self.attempt
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                    if mine == self.attempt, self.voiceTrying, !self.stopRequested { self.callVoice() }
                }
                return
            }
            self.voiceFailed(message == "no-mic" ? L("Je n'ai pas accès au micro : autorise-le dans Réglages Système → Confidentialité et sécurité → Microphone.")
                             : message.hasSuffix(".") ? message : "GPT-Live : \(message)")
        }
    }

    private func wireBrain() {
        brain.onMessage = { [weak self] message in self?.brainSaid(message) }
        brain.onExit = { [weak self] message in
            guard let self else { return }
            self.talk.lock(); self.brainInfo = nil; self.talk.unlock()
            self.agent(false)
            guard !self.stopRequested, self.phase != .idle, self.useGPT else { return }  // a Gemini session does without
            self.fail(message)
        }
    }

    /// The capsule closes while the agent works on what it was handed there: its brain goes on until it has answered.
    var onLeaving: ((BrainProcess, _ words: String) -> Void)?

    private func endGPT(waitForRelease: Bool) {
        guard useGPT else { return }
        voice.cut()   // while its brain is still ours
        let leaves = agentWorks && !waitForRelease && onLeaving != nil
        // Nothing under way: the same process serves the next session, with a new mind (« fresh »). It says "ready" again, with what is
        // protected by then: until it has, as at its start, nothing is read nor sent.
        talk.lock()
        let keeps = !waitForRelease && !agentRuns && activeTask == nil && brainInfo?["fresh"] as? Bool == true
        if keeps { freshAsked += 1; freshWaits = true }
        let asked = freshAsked
        talk.unlock()
        Trace.log("SÉANCE : finie, cerveau \(keeps ? "gardé" : "rendu")")
        if leaves, let onLeaving {
            talk.lock(); let words = agentWords; talk.unlock()
            let old = brain, fresh = BrainProcess()
            fresh.testCommand = old.testCommand
            brain = fresh
            wireBrain()
            agent(false)
            if called { old.send(["type": "rtc_close"]) }   // it stays for the agent, the voice does not
            DispatchQueue.main.async { onLeaving(old, words) }
        } else if keeps {
            if called { brain.send(["type": "rtc_close"]) }
        } else {
            brain.stop(waiting: waitForRelease && called ? 25 : 0)   // it closes the voice before it ends
        }
        called = false
        tokens += 1   // what it still says of the voice is for this session
        talk.lock(); brainInfo = nil; pendingOffer = nil; talk.unlock()
        if keeps { brain.goOn() }   // after the line above, which would forget its answer
        voice.close()
        pill.unhost()
        talk.lock()
        activeTask = nil
        agentUntil = .distantPast
        utterance = ""
        latestFrame = nil
        specWords = [:]; claims = []; claimStarted = [:]; voiceFor = [:]; heldResult = [:]; fastLate = [:]; utteranceOwner = nil
        offered = []; offeredBy = ""
        (meaning, gesture) = (nil, nil)   // « encore », in the next one, is not for the sound of this one
        let open = Array(gates.values)
        gates = [:]
        talk.unlock()
        open.forEach { $0.close() }
        // A fresh brain for next time (not when the app is quitting).
        if !waitForRelease {
            DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                self.talk.lock(); let stuck = keeps && self.freshAsked == asked && self.brainInfo == nil; if stuck { self.freshWaits = false }; self.talk.unlock()
                if stuck {   // still busy with something it could not leave: another one takes its place, for a session already open too
                    Trace.log("CERVEAU : occupé, remplacé")
                    self.replaceBrain()
                } else if self.phase == .idle {
                    self.prewarm()
                }
            }
        }
    }

    /// A key was put in Hermes since the brain said which voice, or an account left it: the session begins again, on the one of now.
    private func beginAgain() {
        stop(reason: L("Connexion…"))
        start()
    }

    /// The brain said which voice it is now: with no answer to that, the one of the opening.
    private func turnsOpened(_ message: [String: Any]) {
        DispatchQueue.main.async {
            guard !self.stopRequested, self.voiceTrying, self.engine == "turns", message["id"] as? String == "token-\(self.tokens)" else { return }
            let ticket = message["ticket"] as? [String: Any] ?? [:]
            if let now = ticket["engine"] as? String, now != "turns" { return self.beginAgain() }
            if let accent = ticket["accent"] { Activity.shared.brain["accent"] = accent }   // the voice of Hermes is in another language, or no longer
            self.voiceNote = ticket["note"] as? String ?? ""
            self.voice.answer("")
        }
    }

    /// Hermes opened (or refused) the GPT-Live session for our offer.
    private func voiceOpened(_ message: [String: Any]) {
        talk.lock(); let ours = brainInfo != nil; talk.unlock()
        guard ours else { return }   // for the session before: no voice is asked for until the brain is ready for this one, and it closes that one itself
        if message["release_id"] == nil { called = false }   // refused, or nothing to close
        if (message["ok"] as? Bool) != true, let now = message["engine"] as? String, now != "gpt-live" {
            return DispatchQueue.main.async { if !self.stopRequested, self.voiceTrying { self.beginAgain() } }
        }
        guard (message["ok"] as? Bool) == true, let sdp = message["sdp"] as? String else {
            if let detail = message["detail"] as? String { Trace.log("ERREUR VOIX : \(Trace.covered(detail).prefix(300))") }
            voiceFailed((message["error"] as? String) ?? L("GPT-Live a refusé la session."), quota: (message["quota"] as? Bool) == true)
            return
        }
        if stopRequested || phase == .idle || !voiceTrying { return }  // given up meanwhile: the brain was told
        let note = message["note"] as? String ?? "", rules = message["instructions"] as? [String] ?? []
        DispatchQueue.main.async { self.voiceNote = note; self.voice.instructions = rules }
        NSLog("Talaria Live: GPT-Live via \(message["via"] as? String ?? "?"), \(message["model"] as? String ?? "?")")
        voice.answer(sdp)
    }

    /// GPT-Live decided the user asked for something. The words trail the voice a little: wait for them
    /// to settle, then hand the request and a fresh screenshot to the brain.
    private func delegated(_ id: String, since opened: Date = Date()) {
        talk.lock()
        claims.removeAll { Date().timeIntervalSince(claimStarted[$0] ?? .distantPast) > 6 }
        // The request already started on the user's words: this is its voice (unless newer words are waiting,
        // which this delegation is more likely about).
        if let task = claims.first,
           utterance.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            || utteranceBegan < (claimStarted[task] ?? .distantPast) {
            claims.removeFirst()
            voiceFor[task] = id
            let gate = gates[task]
            let held = heldResult.removeValue(forKey: task)
            if held != nil { voiceFor[task] = nil }
            let running = activeTask == task, done = gesture?.id == task
            if done { voiceFor[task] = nil; gates[task] = nil }
            talk.unlock()
            NSLog("Talaria Live: delegation matched to \(task)")
            gate?.open()
            if done { handedOver(id); return }
            if let held {
                Activity.main { $0.handed(task) }
                say(held, delegation: id)
            } else if running {
                working(task)
                pill.setState(L("Je m'en occupe…"))
            }
            return
        }
        let previous = activeTask
        if let open = question, open.answer == nil, previous != nil || open.behind {
            // Talaria itself waits for a yes, and judges the words: the voice hands over nothing with them.
            let words = FastPath.cleaned(utterance)
            let judged = open.behind && Date().timeIntervalSince(open.wordsAt) > 1  // « attends » stays in its words
            if !open.words.isEmpty && !judged || words.isEmpty && Date().timeIntervalSince(opened) < 1.5 {
                talk.unlock()
                DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.1) {
                    if !self.stopRequested { self.delegated(id, since: opened) }
                }
                return
            }
            if words.isEmpty && previous == nil || FastPath.leavesQuestion(words, to: open.about, kind: open.kind, naming: open.to) || FastPath.isYes(words, to: open.about, kind: open.kind, naming: open.to) {
                utterance = ""
                if let previous {
                    voiceFor[previous] = id
                    claims.removeAll { $0 == previous }
                }
                talk.unlock()
                if previous == nil { voice.note("[Talaria] That was about the question on the screen. Say nothing.", delegation: id) }
                return
            }
            if open.behind { question!.answer = false; cancelAll() }  // they ask for something else
        }
        if let previous {
            // A task is running. Only new words can replace it: the voice also delegates when the user just reacts
            // ("ouais"), or twice for one request. Its words may trail: give them a moment.
            let words = FastPath.cleaned(utterance)
            let reaction = !words.isEmpty && (FastPath.isAcknowledgement(words) || agreedAlready(words))
            let settled = Date().timeIntervalSince(opened) > 1.5 || Date().timeIntervalSince(acknowledgedAt) < 3
            if (words.isEmpty || staleTalk) && !settled {
                talk.unlock()
                DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.1) {
                    if !self.stopRequested { self.delegated(id, since: opened) }
                }
                return
            }
            if words.isEmpty || reaction {
                if reaction { utterance = ""; acknowledgedAt = Date() }
                voiceFor[previous] = id
                claims.removeAll { $0 == previous }
                let gate = gates[previous]
                talk.unlock()
                gate?.open()
                working(previous)  // the stop button now stops it, not the session
                Trace.log("VOIX : rien de nouveau demandé, \(previous) continue")
                return
            }
            // Words still coming: judge the whole sentence, not its first word.
            if Date().timeIntervalSince(lastUserWords) < Settings.shared.data.delegationSettle,
               Date().timeIntervalSince(opened) < 2.5 {
                talk.unlock()
                DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.1) {
                    if !self.stopRequested { self.delegated(id, since: opened) }
                }
                return
            }
            // The sound: done beside the task, which goes on.
            let own = ownWords, step = everyday(own, delegation: id)
            if case .done(let after)? = step {
                utterance = ""
                talk.unlock()
                after()
                return
            }
            // « Arrête l'agent »: the one in the background, not the task.
            if agentRuns, FastPath.stopsAgent(own), FastPath.parse(own) != .stop {
                utterance = ""
                acknowledgedAt = Date()
                voiceFor[previous] = id
                talk.unlock()
                stopAgent()
                return
            }
            // « Du coup », « t'en es où ? », a remark: the task goes on. Only a stop, a correction or a new order
            // replaces it; anything but a filler reaches the brain as a note, read at its next step.
            if case .whole(let all)? = step {
                putBack()
                utterance = all
            } else if simple(own)?.n == nil, !FastPath.redirects(words) {
                utterance = ""
                voiceFor[previous] = id
                claims.removeAll { $0 == previous }
                let gate = gates[previous]
                talk.unlock()
                gate?.open()
                working(previous)
                if !FastPath.isFiller(words) {
                    brain.send(["type": "note", "text": "[L'utilisateur a dit pendant la tâche : « \(words) »]"])
                }
                Trace.log("VOIX : \(Trace.size(words)) pendant \(previous) : la tâche continue")
                return
            }
        }
        utteranceOwner = id
        // First half of this very sentence, started on the words and not confirmed yet.
        let firstHalf = previous.flatMap { gates[$0]?.isWaiting == true ? specWords[$0] : nil }
        activeTask = id
        let previousGate = previous.flatMap { gates.removeValue(forKey: $0) }
        talk.unlock()
        previousGate?.close()
        if let previous { withdraw(previous) }  // a new request while one runs: the user redirected Talaria
        let settle = Settings.shared.data.delegationSettle
        actions.async {
            // The words trail the voice: wait until some have come and they pause (or 1.5 s without any).
            while !self.stopRequested && Date().timeIntervalSince(opened) < 4 {
                self.talk.lock()
                let quiet = Date().timeIntervalSince(self.lastUserWords)
                let heard = !self.utterance.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !self.staleTalk
                self.talk.unlock()
                self.talk.lock(); let only = FastPath.isOpenerOnly(self.utterance); self.talk.unlock()
                if !only, quiet >= settle && (heard || Date().timeIntervalSince(opened) > 1.5) { break }
                usleep(50_000)
            }
            self.talk.lock()
            let current = self.activeTask
            var words = FastPath.cleaned(self.utterance)
            let own = self.ownWords
            self.utterance = ""
            let step = current == id && !self.stopRequested ? self.everyday(own, delegation: id) : nil
            if case .done(let after)? = step {   // nothing to start
                self.activeTask = nil
                if self.utteranceOwner == id { self.utteranceOwner = nil }
                self.talk.unlock()
                if let previous { Activity.main { $0.worked(previous, answering: false) } }
                after()
                return
            }
            if case .whole(let all)? = step { self.putBack(); words = all } else if own != words, self.simple(own) != nil { words = own }
            // A correction said right after a request went to that request as a note: it is this one too.
            if words.isEmpty, Date().timeIntervalSince(self.lastLate.at) < 4 { words = self.lastLate.text }
            if self.utteranceOwner == id { self.utteranceOwner = nil }
            let outcome = self.lastOutcome
            let reacted = Date().timeIntervalSince(self.acknowledgedAt) < 5
            let agreed = self.agreedAlready(words)
            self.talk.unlock()
            guard current == id, !self.stopRequested else { return }
            if let previous { Activity.main { $0.worked(previous, answering: false) } }  // these words may only be a stop
            let asked = outcome.text.hasSuffix("?") && Date().timeIntervalSince(outcome.at) < 30
            if words.isEmpty ? reacted : (agreed || FastPath.isAcknowledgement(words)) && !asked {
                self.finish(id, text: L("D'accord."))
                return
            }
            if let firstHalf, !words.isEmpty, !FastPath.isImperative(words) || FastPath.looksUnfinished(firstHalf) {
                words = firstHalf + " " + words
            }
            if words.isEmpty {  // nothing left to do: the words were already handled (or not heard)
                let recent = Date().timeIntervalSince(outcome.at) < 8
                self.finish(id, text: recent ? outcome.text : Self.unheard, kept: recent ? outcome.kept : nil)
                return
            }
            if FastPath.stopsAgent(words), self.agentWorks || FastPath.parse(words) == .stop {
                self.stopAgent()
                self.finish(id, text: L("D'accord."))
                return
            }
            self.talk.lock(); let refused = self.engine == "turns" && Date().timeIntervalSince(self.refusedAt) < 6 && FastPath.isBareRefusal(words), unsent = self.refusedSend; self.talk.unlock()
            if refused {   // what it stopped is all it meant, handed over before `endpoint` saw it
                self.finish(id, text: unsent ? Self.nothingLeft : L("D'accord."))
                return
            }
            let (request, picked) = self.answering(words)  // the voice handed over the answer to choices on screen
            self.talk.lock(); let start = self.simple(words, beside: id); self.talk.unlock()
            if !picked, Settings.shared.data.fastPath, let start {
                if start.command == .stop {
                    self.finish(id, text: L("D'accord."))
                } else {
                    self.runFast(start.command, words: words, id: id, n: start.n)
                }
                return
            }
            self.sendTask(id: id, text: request)
        }
    }

    // MARK: The sound, done without a request

    // The brain understands the words and moves the volume itself (gestures.py, sound.py): asked at each piece of text, its answer
    // is there before they settle. No model, and a task that runs goes on.

    /// What the brain makes of the latest words.
    private struct Meaning {
        let n: Int
        let text: String
        let over: Bool                    // said while a countdown or a question was up: they are for it
        var then: String?                 // what they do to the gesture before them; nil until the brain has answered
        var gesture: [String: Any]?
        var bare = false                  // no word of them names the sound (« moins fort », « turn it down »)
        var opening: Opening?
    }
    /// What the words open on this Mac: an app of that very name, a known site, the settings.
    private struct Opening {
        let command: FastCommand
        var called: [String] = []         // the names of the app: what the window shows, perhaps (« Photos »)
        var near: [String] = []           // the same, for any control that has the word (« Suivez-nous sur Instagram », « Appels (3) »)
        var before = false                // the brain did not find it, and the app opened it already without the brain

        /// What they said may be this control.
        func means(_ label: String) -> Bool {
            let name = Snapper.normalize(label)
            return called.contains(name) || near.contains { " \(name) ".contains(" \($0) ") }
        }
    }
    private struct Gesture {
        let id: String, n: Int
        let words: String                 // the whole sentence, with what corrected it since
        let order: String                 // for the trace, as the next line
        let heardAt: Date, voiceEnd: Date, voice: Bool, typed: Bool
        let at = Date()
        var delegation: String?           // the voice that handed it over, until it is told
        var answered = false
        var say = ""                      // what the voice says of it: nothing when it worked
        var cut = false                   // a raise that stopped on its way, until the voice hands over its sentence
        var endsAt: Date?                 // when it was sent to its end
    }
    private enum Everyday {
        case done(() -> Void)             // the rest of it, once `talk` is let go
        case whole(String)                // they change what the gesture before them meant: putBack(), and this is for the model
    }
    private static let gestureSettle = 0.35   // seconds of silence: the next words can still put it back

    /// Something on screen waits for the user's words (under talk).
    private var waitsForWords: Bool {
        lock.lock(); let counting = countingDown; lock.unlock()
        return counting || agreedWords != nil || question.map { $0.answer == nil } ?? false
    }

    /// Asks the brain about the words said so far; `more`: they go on. Under talk, as each order is: it gets them in the order they
    /// were said. An older brain is not asked.
    @discardableResult private func wonder(_ words: String, more: Bool = false) -> Bool {
        let over = waitsForWords || more && meaning?.over == true
        meaning = nil
        guard Settings.shared.data.fastPath, offers("sound") || offers("open") else { return false }
        meanings += 1
        meaning = Meaning(n: meanings, text: words, over: over)
        brain.send(["type": "gesture", "n": meanings, "text": words])
        return true
    }

    /// What the brain understands without the model. Under talk.
    private func offers(_ kind: String) -> Bool { kind == "open" ? brainInfo?["opens"] as? Bool == true : (brainInfo?["gestures"] as? [String])?.contains(kind) == true }

    /// The brain gives the names; what has one of them here? Nil: the model looks for it. `words`: said in a conversation. There, what the app
    /// opened before the brain understood these still opens (« ouvre Spotify, par exemple », a name heard wrong), but no more by a loose match.
    private func opening(_ message: [String: Any], in words: String? = nil) -> Opening? {
        let gesture = message["gesture"] as? [String: Any] ?? [:], names = gesture["names"] as? [String] ?? [], article = gesture["article"] as? Bool == true
        var direct: String?   // what the app understood by itself
        if let words, case .open(let name)? = FastPath.parse(words) { direct = name }
        lazy var apps = AppFinder.openable()
        if let page = gesture["settings"] as? String {
            // « Va dans les réglages »: those of the app in front, perhaps. « Les réglages système » are the Mac's.
            if page.isEmpty, direct == nil, let words, Snapper.normalize(words).range(of: "s[iy]stem", options: .regularExpression) == nil { return nil }
            return Opening(command: .settings(page), near: ["reglages", "parametres", "preferences", "settings", "ajustes", "configuracion", "einstellungen"])
        }
        if let found = AppFinder.exact(names, among: apps) {
            if article, AppFinder.same(Inspector.frontApp(), found.url) { return nil }   // « les photos » of the app in front
            return Opening(command: .open(found.name), called: names)
        }
        // « Lance la musique » is to play it, « ouvre le mail » the one in front: the brain has read those.
        if let direct, let words, !FastPath.saysArticle(before: direct, in: words), let found = AppFinder.exact([direct], among: apps) { return Opening(command: .open(found.name), called: [direct], before: true) }
        guard let said = names.first else { return nil }
        if let address = gesture["url"] as? String, !address.isEmpty {
            let title = ["youtube": "YouTube", "linkedin": "LinkedIn", "github": "GitHub", "chatgpt": "ChatGPT", "whatsapp": "WhatsApp"][said] ?? said.capitalized
            return Opening(command: .site(title, address), near: [said])
        }
        guard names.count == 1, !article else { return nil }   // a name of the table is known, and « la porte » is a thing
        guard let words else { return AppFinder.near(said, open: openApps(), among: apps).map { Opening(command: .open($0.name)) } }
        guard direct != nil, let found = heard(said, in: words, or: []), found.sure else { return nil }
        return Opening(command: .open(found.name), near: [said], before: true)
    }

    /// What this gesture opens on this Mac, if anything.
    func opens(_ gesture: [String: Any]) -> FastCommand? { opening(["gesture": gesture])?.command }

    /// The app they named, when none is called what was written down, and whether it can be no other. Never one that is protected.
    func heard(_ name: String, in words: String, or others: [String]) -> (name: String, sure: Bool)? {
        let apps = AppFinder.openable()
        guard let found = AppFinder.near(name, open: openApps(), among: apps).map({ ($0, true) }) ?? AppFinder.heard(name, in: words, or: others, among: apps),
              !safety.protects([found.0.name, Bundle(url: found.0.url)?.bundleIdentifier ?? ""], running: true) else { return nil }
        return (found.0.name, found.1)
    }

    /// The simple command in these words, with the number of the gesture when it is an opening the brain understood. A brain that offers
    /// them is the only one to: a loose match of the name would open what the exact one refused. Under talk. `typed`: the window was not read
    /// while they spoke; `unseen` is then for runFast, that reads it first.
    private func simple(_ words: String, typed: Bool = false, beside delegation: String? = nil) -> (command: FastCommand, n: Int?, unseen: Opening?)? {
        let asked = offers("open")
        if asked, let heard = meaning, heard.text == words, !heard.over, !waitsForWords, let opening = heard.opening,
           typed || !elements.controls.contains(where: { opening.means($0.label) }) { return (opening.command, opening.before ? nil : heard.n, typed ? opening : nil) }
        guard let command = FastPath.parse(words), !FastPath.mayAnswer(words) || !justAsked(beside: delegation) else { return nil }
        if asked, case .open = command { return nil }
        return (command, nil, nil)
    }

    /// Does what these words ask of the sound. Nil: they are for the usual path. Under talk. `delegation`: the voice has handed them
    /// over already; so, or `typed`, a raise goes as far as asked.
    private func everyday(_ words: String, delegation: String? = nil, typed: Bool = false) -> Everyday? {
        // Its full stop, that comes after it, or the voice handing it over once more.
        if let last = gesture, !words.contains(where: { $0.isLetter || $0.isNumber }),
           Date().timeIntervalSince(last.at) < 2.5 || words.isEmpty && Date().timeIntervalSince(last.at) < 8 && last.at > max(lastOutcome.at, lastLate.at) {
            return .done { self.handedOver(delegation) }
        }
        guard let heard = meaning, heard.text == words, let then = heard.then, !heard.over, !waitsForWords,
              offered.isEmpty || Choices.pick(words, among: offered) == nil && !Choices.isNone(words) else { return nil }
        if then == "nothing" {
            acknowledgedAt = Date()
            return .done { self.handedOver(delegation) }
        }
        if then == "rest" {
            // An order, a question, a reaction or an answer of its own leaves the sound where it is.
            guard let last = gesture, !justAsked(beside: delegation), !FastPath.isImperative(words), !FastPath.isQuestion(words), !FastPath.isFiller(words) else { return nil }
            return .whole(last.words + " " + words)
        }
        // Their answer, maybe, to what Talaria has asked since the last gesture: « turn it down » is for the invitation.
        if heard.bare, justAsked(beside: delegation), lastOutcome.at > gesture?.at ?? .distantPast { return nil }
        let undo = then == "undo"
        guard undo || heard.opening != nil || heard.gesture?["do"] as? String == "sound" else { return nil }
        if locked() { return .done {} }
        if heard.opening != nil { return nil }   // a request of its own, which runs at once (runFast)
        // As for any request: what was said before and never handed over was small talk.
        let chat = typed ? [] : claims.filter { gates[$0]?.isWaiting == true }
        let stops = undo && activeTask.map { $0 != delegation && !chat.contains($0) } ?? false
        if stops, gesture.map({ Date().timeIntervalSince($0.at) > 2.5 }) ?? true { return nil }   // « annule », by then, is for what runs
        let sentence = ["again", "change"].contains(then) ? (gesture.map { $0.words + " " } ?? "") + words : words
        carryOut(heard, undo ? nil : heard.gesture, words: sentence, delegation: delegation, typed: typed)
        if stops { gesture!.say = L("D'accord, j'arrête.") }
        if delegation == nil, !typed {
            claims.append(gesture!.id)
            claimStarted[gesture!.id] = Date()
        }
        return .done {
            chat.forEach(self.discard)
            if stops {
                self.cancelAll()
                self.cancelTask(say: nil)
            }
        }
    }

    /// Talaria asked something and nothing runs since: these words may answer it. Under talk.
    private func justAsked(beside delegation: String? = nil) -> Bool {
        (activeTask == nil || activeTask == delegation) && lastOutcome.text.hasSuffix("?") && Date().timeIntervalSince(lastOutcome.at) < 30
    }

    /// The words that followed changed its meaning: the sound as it was. Under talk.
    private func putBack() {
        if let heard = meaning { carryOut(heard, nil, words: "", delegation: nil, typed: false) }
    }

    /// Sends it to the brain; nil: undo the last one. Under talk.
    private func carryOut(_ heard: Meaning, _ asked: [String: Any]?, words: String, delegation: String?, typed: Bool) {
        meaning = nil
        claims.removeAll { $0 == gesture?.id }   // what corrects a gesture is handed over with it
        let what = asked.map { "sound " + $0.filter { $0.key != "do" && $0.key != "exact" }.map { "\($0.key)=\($0.value)" }.joined(separator: " ") }
        gesture = Gesture(id: "gest-\(heard.n)", n: heard.n, words: words, order: what ?? "undo", heardAt: lastUserWords, voiceEnd: micLoudAt,
                          voice: Date().timeIntervalSince(voiceUntil) < 1.5, typed: typed, delegation: delegation)
        brain.send(["type": "gesture_do", "n": heard.n].merging(asked == nil ? ["undo": true] : ["free": delegation != nil || typed]) { $1 })
    }

    /// The volume was read again: shown, and said only when it could not be done.
    private func gestureSaid(_ message: [String: Any]) {
        let show = message["show"] as? String ?? "", say = message["say"] as? String ?? "", cut = message["cut"] as? Bool == true
        var line = [message["from"], message["to"]].compactMap { ($0 as? NSNumber)?.stringValue }.joined(separator: "->")
        line += (line.isEmpty ? "" : " ") + (message["kind"] as? String ?? "") + (cut ? ", coupé" : "")
        var written = false
        talk.lock()
        if let mine = gesture, mine.n == (message["n"] as? NSNumber)?.intValue, !mine.answered {
            line = "\(mine.order)\(mine.endsAt == nil ? "" : ", fin") \(line)" + Self.times(mine)
            gesture!.answered = true
            gesture!.cut = cut
            if !say.isEmpty { gesture!.say = say }
            written = mine.typed && !gesture!.say.isEmpty
        }
        let words = gesture?.say ?? ""
        talk.unlock()
        Trace.log("GESTE \(line)")
        pill.note(show, seconds: 3)
        Activity.main { $0.actedAt = Date() }
        if written { pill.appendTalaria(words + " ") }
        if given { closeQuietSoon(after: show) }   // as after any request there
        told()
    }

    /// The end of a gesture's line in the trace.
    private static func times(_ mine: Gesture) -> String {
        func ms(_ from: Date, _ to: Date) -> String {   // "?": the microphone heard nothing, or music too
            let seconds = to.timeIntervalSince(from)
            return (0..<60).contains(seconds) ? "\(Int(seconds * 1000)) ms" : "?"
        }
        return " | " + (mine.endsAt != nil ? "" : mine.typed ? "écrit, " : "voix->texte \(ms(mine.voiceEnd, mine.heardAt)), texte->geste \(ms(mine.heardAt, mine.at)), ")
            + "geste->relu \(ms(mine.endsAt ?? mine.at, Date())) | voix=\(mine.voice ? 1 : 0)"
    }

    /// The voice handed over the last gesture, or words that change nothing to it.
    private func handedOver(_ delegation: String?) {
        guard let delegation else { return }
        talk.lock()
        if gesture == nil {   // an opening: a request, which has its own answer
            talk.unlock()
            delegated(delegation)
            return
        }
        gesture?.delegation = delegation
        claims.removeAll { $0 == gesture?.id }
        talk.unlock()
        told()
    }

    /// Once it is done and handed over: a raise that was cut goes to its end, the brain making sure that nothing else was said
    /// since; and the voice is told to keep quiet, or what went wrong.
    private func told() {
        talk.lock()
        guard let mine = gesture, let delegation = mine.delegation, mine.answered else { talk.unlock(); return }
        let goesOn = mine.cut && mine.endsAt == nil && Date().timeIntervalSince(mine.at) < 6 && !locked()
        gesture!.cut = false
        if goesOn {
            gesture!.answered = false
            gesture!.endsAt = Date()
            brain.send(["type": "gesture_do", "n": mine.n, "free": true])
        } else {
            gesture!.delegation = nil
        }
        talk.unlock()
        if goesOn { return }
        if mine.say.isEmpty {
            Trace.log("VOIX : déjà fait, rien à dire")
            voice.note("[Talaria] Already done, and shown on the screen. Say nothing.", delegation: delegation)
        } else {
            say(mine.say, delegation: delegation)
        }
    }

    // MARK: Choices

    /// Words said or typed while choices are on screen. One they clearly pick lights up and is named for the brain
    /// (« le deuxième » → « le deuxième (2. Brasparts) »); « aucun » puts them away; other words leave them, until
    /// Talaria starts on something else.
    private func answering(_ text: String) -> (text: String, picked: Bool) {
        talk.lock()
        let list = offered
        let number = list.isEmpty ? nil : Choices.pick(text, among: list)
        let none = !list.isEmpty && number == nil && Choices.isNone(text)
        if number != nil || none { offered = []; offeredBy = "" }
        talk.unlock()
        if none { Activity.main { $0.dropChoices() } }
        guard let number else { return (text, false) }
        Trace.log("CHOIX : \(number)")
        Activity.main { $0.pick(number); $0.dropChoices(after: 0.35) }
        return ("\(text) (\(number). \(list[number - 1].title))", true)
    }

    /// Talaria starts on a request: choices still on screen were for something else, they go.
    private func working(_ id: String) {
        talk.lock(); offered = []; offeredBy = ""; talk.unlock()
        Activity.main { $0.working(id) }
    }

    /// A choice clicked in the capsule: sent as the request « 2. Mont Saint-Michel de Brasparts ».
    func choose(_ number: Int) {
        talk.lock(); let list = offered; talk.unlock()
        guard let choice = list.first(where: { $0.id == number }) else { return }
        Trace.log("CHOIX cliqué : \(number)")
        Activity.main { $0.pick(number) }
        dropChoices(after: 0.35)
        pill.typed(choice.title)
        pill.onSubmit?("\(number). \(choice.title)", 0)
    }

    private func dropChoices(after seconds: Double = 0) {
        talk.lock(); offered = []; offeredBy = ""; talk.unlock()
        Activity.main { seconds > 0 ? $0.dropChoices(after: seconds) : $0.dropChoices() }
    }

    private func typed(_ said: String) {
        voice.cut()
        talk.lock(); let sound = wonder(said), before = fromBehind; talk.unlock()
        let limit = Date().addingTimeInterval(0.15)
        func understood() -> Bool { talk.lock(); defer { talk.unlock() }; return meaning?.then != nil }
        while sound, !understood(), Date() < limit { usleep(2_000) }
        talk.lock()
        let step = everyday(said, typed: true)
        if case .whole = step { putBack() }
        talk.unlock()
        var (text, picked) = (said, false)
        switch step {
        case .done(let after): after(); return
        case .whole(let all): text = all
        case nil: if before == nil { (text, picked) = answering(said) }
        }
        let id = typedID()
        talk.lock(); let start = simple(text, typed: true); talk.unlock()
        if !picked, Settings.shared.data.fastPath, let start, start.command != .stop {
            runFast(start.command, words: text, id: id, n: start.n, unseen: start.unseen)
            return
        }
        actions.async { if !self.given || self.guarded(id) { self.sendTask(id: id, text: text, before: before) } }
    }

    /// Its request is the one under way, in the place of the one before.
    private func typedID() -> String {
        typedCount += 1
        let id = "typed-\(typedCount)"
        talk.lock()
        let previous = activeTask
        activeTask = id
        lateWords = ""   // the end of the one before
        talk.unlock()
        if let previous {
            dropErrand(previous)
            withdraw(previous)
        }
        return id
    }

    // MARK: Self-test hooks: a session's routing, with no voice call, mic, screen or real action

    var testSpoken: ((String, String?) -> Void)?
    var dryRun = false
    // Written on the actions queue, read by the test meanwhile.
    private var done: (actions: [String], times: [Date], front: Front) = ([], [], Front())
    var testActions: [String] { talk.lock(); defer { talk.unlock() }; return done.actions }
    var testActionTimes: [Date] { talk.lock(); defer { talk.unlock() }; return done.times }
    /// What a question finds on screen, and after the yes.
    var testFront: Front {
        get { talk.lock(); defer { talk.unlock() }; return done.front }
        set { talk.lock(); done.front = newValue; talk.unlock() }
    }
    var testCalls = 0  // times the voice was called

    private func say(_ text: String, delegation: String?) {
        if !written, !quiet { talk.lock(); saidAt = Date(); talk.unlock() }
        if written || quiet { pill.appendTalaria(text + " ") } else if let testSpoken { testSpoken(text, delegation) } else { voice.speak(text, delegation: delegation) }
    }

    /// Starts the brain (a stand-in script) and pretends the voice call is up.
    func testGoLive(brain command: [String]) -> Bool {
        engine = "gpt-live"
        wireGPT()
        brain.testCommand = command
        talk.lock(); brainInfo = nil; talk.unlock()
        if brain.start() != nil { return false }
        let limit = Date().addingTimeInterval(5)
        while Date() < limit {
            talk.lock(); let ready = brainInfo != nil; talk.unlock()
            if ready { break }
            usleep(20_000)
        }
        stopRequested = false
        phase = .live
        talk.lock(); defer { talk.unlock() }
        return brainInfo != nil
    }

    func testHands(_ board: NSPasteboard, _ post: @escaping (CGEvent) -> Void) { actuator.board = board; actuator.testPost = post; actuator.onCursor = nil }
    /// One gesture of a plan, by those hands.
    func testRun(_ name: String, _ args: [String: Any]) -> [String: Any] { run(name, args, for: "test", generation: currentGeneration) }
    /// A new request; `kept`: what waits in a terminal is still there.
    func testRequest(errand: Bool = false, kept: Bool = false) {
        if !kept { (lines, touchedAt, wrote) = (Lines(), .distantPast, Wrote()) }
        forgetTyped()
        begin(UUID().uuidString, errand: errand)
    }
    /// The brain is sent the list of what is in front, and a first step of its plan is done.
    func testSeen() { elements.capture(); _ = controlList(); turnActed = true }
    /// What is shown before a step (a question or not), answered at once.
    var testShown: ((_ asks: Bool, _ text: String, _ kind: String) -> Bool)?
    /// The app or the address that would be opened.
    var testOpens: ((String) -> Void)?
    /// Stands for macOS when something opens: what it answers, the app in front and whether it has a window, the page there.
    struct Mac {
        var open: (URL) -> Error? = { _ in nil }
        var front: () -> (app: URL, window: Bool)? = { nil }
        var page: () -> String? = { nil }
    }
    var testMac: Mac?
    /// What an opening comes to in a dry run.
    var testOpened: [String: Any] = [:]
    /// A key typed in the capsule; and whether an opening waits for the end of the typing.
    func testOwnKey() { monitor.own(0) }
    var testHolds: Bool { monitor.holds(needsMouse: false) }
    func testHere(_ here: SafetyGuard.Here?, chat: Bool? = nil) { safety.testHere = here; safety.testChat = chat }
    func testGoesLive() { goLive() }
    func testPill() -> Pill { pill }
    func testScreen(_ screen: TopScreen) { pill.mainScreen = { screen }; pill.allScreens = { [screen] } }
    func testGemini() { engine = "gemini"; phase = .live }
    func testBrainSays(_ message: [String: Any]) { brainSaid(message) }
    /// A request that waits for the voice to confirm it, with the hands busy for a moment; nil: it is over.
    func testWaiting(_ id: String?) -> Gate {
        let gate = Gate()
        talk.lock(); activeTask = id; gates = id.map { [$0: gate] } ?? [:]; talk.unlock()
        if id != nil { actions.async { usleep(300_000) } }
        return gate
    }
    /// The voice says this; it was heard until now.
    func testVoice(_ words: String) { talk.lock(); voiceUntil = Date(); talk.unlock(); voiceSaid(words) }
    var testAsking: (number: Int, text: String)? { talk.lock(); defer { talk.unlock() }; return question.flatMap { $0.answer == nil ? ($0.number, $0.text) : nil } }
    func testYes(_ number: Int) { pill.onYes?(number) }
    func testNo() { pill.onCancel?() }
    func testEscape() { monitor.onEscape?() }
    func testType(_ words: String, asked: Int = 0) { pill.testSubmit(words, asked: asked) }
    /// The Gemini voice, with no connection: what it is sent goes to `sent`.
    func testGemini(sent: (([String: Any]) -> Void)?) {
        engine = sent == nil ? "gpt-live" : "gemini"
        live.testSent = sent
    }
    func testGeminiHears(_ words: String) { live.onUserText?(words) }
    func testGeminiTurn() { live.onTurnComplete?() }
    func testToolCalls(_ calls: [[String: Any]]) { live.onToolCalls?(calls) }
    func testWithdraw(_ ids: [String]) { live.onToolCancel?(ids) }
    func testHear(_ words: String) { voice.onUserText?(words) }
    /// Words were heard, and nothing was made of them yet.
    var testHanging: Bool { talk.lock(); defer { talk.unlock() }; return !utterance.isEmpty || !lateWords.isEmpty }
    /// The screen of the self-test, looked at with this reader.
    func testWatch(_ reader: ScreenReader) { screen.reader = reader; watchScreen() }
    func testUnwatch() { screen.stop() }
    func testLook() { screen.captureNowAndWait() }
    func testWatched() -> Bool { safety.frontIsProtected() == nil }
    /// A request as the brain gets it, and what it is sent.
    func testTask(_ id: String, _ text: String, sent: @escaping ([String: Any]) -> Void) {
        brain.testSent = sent
        talk.lock(); activeTask = id; talk.unlock()
        actions.async { self.sendTask(id: id, text: text, announce: false) }
    }
    func testPicture(_ age: TimeInterval) { talk.lock(); latestFrame = Data([1]); latestFrameAt = Date(timeIntervalSinceNow: -age); talk.unlock() }
    func testDelegate(_ id: String) { delegated(id) }
    func testCounting() -> Bool { lock.lock(); defer { lock.unlock() }; return countingDown }
    func testSound(_ level: Double) { voice.onLevels?(level, 0) }
    func testHeard(_ level: Double) { audio.onLevel?(level) }
    func testTakeover(changed: Bool = true, scrolled: Bool = false) { takeover(changed: changed, scrolled: scrolled) }
    func testInput() { monitor.testInput() }
    func testWaitForUser() { _ = waitForUser(needsMouse: true) }
    func testPressStop() { pressStop() }
    /// The user's hand moves the mouse, then comes an action that needs it.
    func testHandOnMouse(aiming: Bool = false) { monitor.testMoved(); aims = aiming; _ = waitForUser(needsMouse: true); aims = false }
    /// The user presses a key in the app in front.
    func testPersonKey(_ event: NSEvent) { monitor.testPressed(event); actions.sync {} }
    func testShowCapsule() { pill.show() }
    func testOverlay() -> Overlay { overlay }
    var testMarks: Marks { marks }
    func testFail(_ message: String) { fail(message) }
    func testCapsuleVisible() -> Bool { pill.testVisible() }
    func testCloseCapsule() { pill.hide() }
    func testMoveCapsule(to point: NSPoint) { pill.testMove(to: point) }
    func testCapsulePlace() -> NSPoint { pill.testPoint(inGlass: true) }
    func testQuiet() -> String? { openQuiet() }
    func testEnd() {
        stopRequested = true
        brain.stop()
        phase = .idle
    }

    // MARK: Starting on the words (no waiting for a turn to be "decided")

    /// The user paused: start the request now. A simple command runs at once; anything else goes to the brain,
    /// which acts at once on an order ("ouvre…", "clique…") and, for other words, only once GPT-Live delegates
    /// them (small talk never moves the mouse).
    /// `early`: for the sound alone. What opens would come over the end of a sentence: it waits as any request does.
    private func endpoint(_ ticket: Int, force: Bool = false, early: Bool = false) {
        guard useGPT, phase == .live, !stopRequested else { return }
        let data = Settings.shared.data
        talk.lock()
        let quiet = Date().timeIntervalSince(lastUserWords)
        var words = FastPath.cleaned(utterance)
        let own = ownWords
        guard ticket == endpointTicket, utteranceOwner == nil, !words.isEmpty, question?.answer != nil || question == nil,
              early || force || quiet >= (FastPath.parse(own) == .stop ? 0.15 : data.speculativeSettle * 0.9) else {
            talk.unlock(); return
        }
        // Nobody is there: only a stop is heard.
        if locked(), FastPath.parse(own) != .stop, !FastPath.stopsAgent(own) { utterance = ""; talk.unlock(); return }
        // Whatever the microphone still hears, music maybe: the next words can put it back.
        let step = everyday(own)
        if case .done(let after)? = step {
            utterance = ""
            talk.unlock()
            after()
            return
        }
        if own != words, simple(own) != nil || FastPath.stopsAgent(own) { words = own }
        if early { talk.unlock(); return }
        let opens = simple(words)?.n != nil
        // The words paused but the microphone still hears the user (a long word, a breath): a little more.
        if !force, Date().timeIntervalSince(micLoudAt) < 0.3, quiet < 1.2 {
            talk.unlock()
            DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.15) { self.endpoint(ticket) }
            return
        }
        // "Ouvre la…": the user is still looking for the word; give them up to 2 s before starting.
        if !force, quiet < 2.0, FastPath.looksUnfinished(words) {
            talk.unlock()
            DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.3) { self.endpoint(ticket) }
            return
        }
        // "Tu pourrais…" and nothing yet: keep it, the rest is coming.
        if FastPath.isOpenerOnly(words) { talk.unlock(); return }
        var whole = false
        if case .whole(let all)? = step {
            // A remark, maybe, and a task runs: the voice decides, as for any other.
            if let task = activeTask, gates[task]?.isWaiting != true { judged = utterance.count; talk.unlock(); return }
            putBack()
            (words, whole) = (all, true)
        }
        // Choices on screen: words that clearly pick one go to the brain at once, named; anything else, as usual.
        var picked: (number: Int, title: String)?
        if !offered.isEmpty, let number = Choices.pick(words, among: offered) {
            picked = (number, offered[number - 1].title)
            offered = []; offeredBy = ""
        } else if !offered.isEmpty, Choices.isNone(words) {  // « aucun »: they go; the voice answers it
            offered = []; offeredBy = ""
            Activity.main { $0.dropChoices() }
        }
        // « Arrête l'agent »: the one in the background, not what runs here; « stop »: both.
        let agentToo = FastPath.stopsAgent(words) && (agentRuns || FastPath.parse(words) == .stop)
        if agentToo, FastPath.parse(words) != .stop {
            utterance = ""
            acknowledgedAt = Date()
            talk.unlock()
            stopAgent()
            return
        }
        defer { if agentToo { stopAgent() } }
        let answer = picked != nil
        let previous = activeTask
        // "Ouais", "top": not a request, and no reason to drop the one running. (Unless Talaria just asked something.)
        let asked = justAsked()
        if (FastPath.isAcknowledgement(words) || agreedAlready(words)) && !asked {
            utterance = ""
            acknowledgedAt = Date()
            talk.unlock()
            Trace.log("ENTENDU \(Trace.size(words)) : simple réaction, rien à faire")
            return
        }
        // The second half of a sentence said with a pause, its first half still unconfirmed: one request.
        if let previous, gates[previous]?.isWaiting == true, let start = specWords[previous],
           !opens && !FastPath.isImperative(words) || FastPath.looksUnfinished(start) {
            words = start + " " + words
        }
        let start = data.fastPath && !answer ? simple(words) : nil
        var command = start?.command
        let refused = Date().timeIntervalSince(refusedAt) < 6 && FastPath.isBareRefusal(words)
        if refused { command = .stop }  // what it stopped is all it meant
        let order = command != nil || FastPath.isImperative(words) || answer || whole
        if let previous, !order, gates[previous]?.isWaiting != true { judged = utterance.count; talk.unlock(); return }  // small talk while working: the voice decides
        utterance = ""
        lateWords = ""
        lateUntil = Date().addingTimeInterval(2.5)
        localCount += 1
        let id = (command != nil ? "fast-" : "spec-") + "\(localCount)"
        let stale = claims  // started earlier and never delegated: small talk, or already said
        claims = [id]
        claimStarted[id] = Date()
        specWords = [id: words]
        var staleHeld: [String] = []
        var staleGates: [Gate] = []
        for old in stale {
            if let text = heldResult.removeValue(forKey: old) { staleHeld.append(text) }
            if let gate = gates[old], gate.isWaiting { staleGates.append(gate) }
        }
        if command == .stop {
            activeTask = nil
            heldResult[id] = refused && refusedSend ? Self.nothingLeft : previous != nil ? L("D'accord, j'arrête.") : L("D'accord.")
        } else {
            activeTask = id
        }
        let gate = Gate()
        if command == nil {
            if order { gate.open() }
            gates[id] = gate
        }
        talk.unlock()
        staleGates.forEach { $0.close() }
        staleHeld.forEach { pill.appendTalaria($0 + " ") }
        if let picked {
            Trace.log("CHOIX : \(Trace.size(words)) → \(picked.number)")
            Activity.main { $0.pick(picked.number); $0.dropChoices(after: 0.35) }
        }
        let request = picked.map { "\(words) (\($0.number). \($0.title))" } ?? words
        NSLog("Talaria Live: \(id) on the words (\(order ? "order" : "waits for the voice")): \(words.count) characters")
        expire(id)
        if let previous { withdraw(previous) }
        if let command {
            if command == .stop {
                wipe()
                if let previous { Activity.main { $0.worked(previous, answering: false) } }
                rest()
            } else {
                runFast(command, words: words, id: id, n: start?.n)
            }
            return
        }
        actions.async { self.sendTask(id: id, text: request, announce: order) }
    }

    /// A request the voice never delegated: small talk is dropped, an order's result goes to the pill.
    private func expire(_ id: String) {
        DispatchQueue.global().asyncAfter(deadline: .now() + 4) {
            self.talk.lock()
            guard self.claims.contains(id) else { self.talk.unlock(); return }
            self.claims.removeAll { $0 == id }
            let waiting = self.gates[id]?.isWaiting ?? false
            let held = self.heldResult.removeValue(forKey: id)
            self.talk.unlock()
            if waiting {
                self.discard(id)
            } else if let held {
                self.pill.appendTalaria(held + " ")
            }
        }
    }

    /// Drops a request that turned out not to be one (the voice did not delegate it).
    private func discard(_ id: String) {
        talk.lock()
        let wasActive = activeTask == id
        if wasActive { activeTask = nil }
        claims.removeAll { $0 == id }
        let gate = gates.removeValue(forKey: id)
        heldResult[id] = nil
        let offeredHere = offeredBy == id
        talk.unlock()
        gate?.close()
        if offeredHere { dropChoices() }
        if wasActive {
            Trace.log("ÉCARTÉ \(id) : la voix ne l'a pas pris pour une demande")
            Activity.main { $0.worked(id, answering: false) }
            brain.send(["type": "cancel", "id": id])
            NSLog("Talaria Live: \(id) dropped (the voice did not take it as a request)")
        }
    }

    /// Who says a request's result: its delegation, or nobody yet (still waiting for one).
    private func voiceTarget(_ id: String) -> String? {
        talk.lock(); defer { talk.unlock() }
        if let delegation = voiceFor[id] { return delegation }
        if id.hasPrefix("typed-") || id.hasPrefix("spec-") || id.hasPrefix("fast-") || id.hasPrefix("hermes-") { return nil }
        return id  // started by the delegation itself
    }

    /// A request ended: the voice says the result, or keeps it until the voice delegates that request. `kept`: what is written
    /// in its place, when it holds titles of the user's calendar.
    /// `silent`: the model set the sound and nothing else was asked. It is shown, a question that waits still waits, and
    /// « non » or « encore » just after speak of it as of a gesture.
    private func finish(_ id: String, text: String, kept: String? = nil, choices raw: [[String: Any]] = [], silent: Bool = false) {
        Trace.log("FIN \(id) : \(Trace.size(text))")
        Activity.main { if let kept { $0.dated(id, kept) }; $0.worked(id, answering: !silent); $0.finishPlan(id) }
        let choices = Choices.make(raw)
        let listed = choices.map { "\($0.id). \($0.title)" + ($0.detail.isEmpty ? "" : " — \($0.detail)") }.joined(separator: "\n")
        if !choices.isEmpty {
            Trace.log("CHOIX \(id) : \(choices.count) proposés")
            talk.lock(); offered = choices; offeredBy = id; talk.unlock()
            Activity.main { $0.offer(text, choices) }
        }
        talk.lock()
        let errand = errands[id] != nil && errands[id]!.done == false
        if errand { errands[id]!.done = true; errands[id]!.text = listed.isEmpty ? text : text + "\n" + listed }
        talk.unlock()
        if silent {
            let target = voiceTarget(id)
            talk.lock()
            if activeTask == id { activeTask = nil }
            gesture = Gesture(id: id, n: 0, words: taskWords, order: "", heardAt: lastUserWords, voiceEnd: micLoudAt, voice: false, typed: false,
                              delegation: voiceFor.removeValue(forKey: id) ?? target, answered: true)
            if !claims.contains(id) { gates[id] = nil }   // else the voice has yet to hand it over
            talk.unlock()
            if errand || given { closeQuietSoon(after: text) }
            pill.note(text, seconds: 3)
            rest()
            told()
            return
        }
        talk.lock()
        if activeTask == id { activeTask = nil }
        lastOutcome = (text, kept, Date())
        let waitsForVoice = claims.contains(id) && voiceFor[id] == nil
        if waitsForVoice { heldResult[id] = text } else { gates[id] = nil }  // still unconfirmed: small talk, maybe
        talk.unlock()
        if errand || given { closeQuietSoon(after: text) }
        defer { rest() }
        if waitsForVoice { return }
        if let target = voiceTarget(id) {
            // The voice reads only the question; the list is for it to know what « le deuxième » means.
            if !choices.isEmpty { voice.note("Choices shown on screen, not said:\n\(listed)\nThe user's answer is a request.", delegation: target) }
            say(text, delegation: target)
            talk.lock(); voiceFor[id] = nil; talk.unlock()
        } else {
            pill.appendTalaria(text + " ")
        }
    }

    /// A quiet session closes a few seconds after its last request, so the answer can be read. A question is waited for when it
    /// is the person who has to answer it.
    private func closeQuietSoon(after text: String = "") {
        talk.lock(); closings += 1; let mine = closings; talk.unlock()
        DispatchQueue.main.asyncAfter(deadline: .now() + max(6, Behind.reading(text, front: true))) { [weak self] in
            guard let self, self.quiet, self.phase == .live else { return }
            self.talk.lock(); let busy = self.activeTask != nil || self.closings != mine, asks = Activity.isQuestion(self.lastOutcome.0); self.talk.unlock()
            if busy { return }
            if self.given, asks || !Activity.shared.choices.isEmpty || self.pill.isUnderMouse { self.closeQuietSoon() } else { self.stop(reason: L("Terminé.")) }
        }
    }
    private var closings = 0  // under `talk`: only the last one closes, not that of an answer or a session before

    /// A page of the Mac's settings: its link, the titles its window has there, and what is said of it.
    private static func settingsPage(_ key: String) -> (link: String, titles: [String], said: String)? {
        switch key {
        case "sound": return ("com.apple.Sound-Settings.extension", ["son", "sound", "sonido", "ton"], L("Voilà les réglages du son."))
        case "wifi": return ("com.apple.wifi-settings-extension", ["wi fi", "wlan"], L("Voilà les réglages du Wi-Fi."))
        case "bluetooth": return ("com.apple.BluetoothSettings", ["bluetooth"], L("Voilà les réglages du Bluetooth."))
        case "display": return ("com.apple.Displays-Settings.extension", ["moniteurs", "displays", "pantallas"], L("Voilà les réglages de l'écran."))
        default: return nil
        }
    }

    /// The window in front gets one of these titles, within a second.
    private func titled(_ titles: [String]) -> Bool {
        let limit = Date().addingTimeInterval(1)
        while !titles.contains(Snapper.normalize(Inspector.frontWindowTitle())) {
            if Date() > limit || stopRequested { return false }
            usleep(50_000)
        }
        return true
    }

    /// Runs a simple command on the actions queue; if it is not that simple after all, the brain takes it. `n`: the gesture it is, when
    /// the brain understood the opening: it is told what becomes of it, as the words that follow may speak of it. `alone`: only something to
    /// open, asked behind (main thread). It needs no brain, only what is protected: just after a session, the one here takes seconds to start.
    private func runFast(_ command: FastCommand, words: String, id: String, n: Int? = nil, unseen: Opening? = nil, alone: Bool = false) {
        func told(_ kind: String, _ show: String = "") {
            if let n { brain.send(["type": "gesture_done", "n": n, "kind": kind, "show": show]) }
        }
        talk.lock()
        lateWords = ""; lateUntil = Date().addingTimeInterval(2.5)
        let mine = Gesture(id: id, n: n ?? 0, words: "", order: "", heardAt: lastUserWords, voiceEnd: micLoudAt,
                           voice: Date().timeIntervalSince(voiceUntil) < 1.5, typed: id.hasPrefix("typed-"))
        if n != nil {
            if meaning?.n == n { meaning = nil }
            gesture = nil   // the sound set before it is no longer what the next words speak of
            told("begun")
        }
        talk.unlock()
        let started = Date()
        Trace.request("DIRECT", id, words, " → " + "\(command)".prefix { $0 != "(" })   // what it opens or writes is their words too
        working(id)
        actions.async {
            let generation = self.currentGeneration
            self.forgetTyped()
            self.begin(id)
            let front = self.given ? self.frontPID() : nil
            guard self.isActive(id), !self.stopRequested, !self.given || self.guarded(id, alone: alone) else { return told("failed") }
            if self.given, !command.opens, self.frontPID() != front {   // its brain took a moment to start, and they went on to another app
                told("failed")
                self.finish(id, text: L("Je ne retrouve plus la fenêtre dont tu parlais."))
                return
            }
            if self.safety.frontIsProtected() != nil {
                told("failed")
                self.finish(id, text: L("C'est une fenêtre protégée : je n'y touche pas."))
                return
            }
            if let unseen, self.elements.capture().contains(where: { unseen.means($0.label) }) {   // a button there has that very name: the model looks
                told("failed")
                self.talk.lock(); let more = self.fastLate.removeValue(forKey: id).map { " " + $0 } ?? ""; self.talk.unlock()
                return self.sendTask(id: id, text: words + more)
            }
            var result: [String: Any] = ["ok": false]
            var said = L("C'est fait.")
            var seen: Bool { result["seen"] as? Bool != false }
            switch command {
            case .scroll(let direction, let lines):
                let point = self.scrollPoint()
                for _ in 0..<(lines >= 100 ? 6 : 1) {
                    result = self.run("scroll", ["direction": direction, "amount": min(lines, 50), "_at": point], for: id, generation: generation)
                    if (result["ok"] as? Bool) != true { break }
                    usleep(40_000)
                }
                said = L("Voilà.")
            case .open(let name):
                result = self.run("open_app", ["name": name, "_try": true, "_typed": true], for: id, generation: generation)
                said = L(seen ? "%@ est ouvert." : "%@ s'ouvre.", (result["opened"] as? String) ?? (name == name.lowercased() && n == nil && !alone ? name.capitalized : name))
            case .site(let name, let address):
                result = self.run("open_url", ["url": address, "_try": true, "_typed": true], for: id, generation: generation)
                said = L(seen ? "%@ est ouvert." : "%@ s'ouvre.", name)
            case .settings(let key):
                let page = Self.settingsPage(key), hand = Self.hand(for: command)!
                result = self.run(hand.name, hand.args, for: id, generation: generation)
                let there = seen && result["ok"] as? Bool == true
                said = there && page.map { self.titled($0.titles) } == true ? page!.said : L(there ? "Les réglages sont ouverts." : "Les réglages s'ouvrent.")
            case .click(let label):
                // Already on screen or not: the brain, which sees the screen, should not wait for a name nobody has.
                result = self.run("click", ["label": label, "_wait": 0.5, "_try": true, "_typed": true, "_mark": ["asked": true]], for: id, generation: generation)
            case .keys(let keys, _):
                result = self.run("press_keys", ["keys": keys, "_mark": ["asked": true]], for: id, generation: generation)  // their own words
            case .back, .forward:
                let names = command == .back ? ["Précédent", "Retour", "Back", "Reculer", "Go back"]
                    : ["Suivant", "Avancer", "Forward", "Go forward"]
                let buttons = self.elements.capture().filter { $0.role == "AXButton" }
                if let control = names.lazy.compactMap({ ElementMap.best($0, in: buttons) }).first {
                    result = self.run("click", ["element": control.id, "label": control.label], for: id, generation: generation)
                } else if Inspector.frontIsBrowser() {
                    result = self.run("press_keys", ["keys": command == .back ? "cmd+left" : "cmd+right"], for: id, generation: generation)
                } else {
                    result = ["ok": false, "error": "No Back or Forward button in this window."]
                }
            case .stop:
                return
            }
            if n != nil {
                let thing = switch command { case .settings(let page): page.isEmpty ? "réglages" : "réglages \(page)"; case .site: "site"; default: "app" }
                Trace.log("GESTE ouvrir \(thing) \((result["ok"] as? Bool) != true ? "échec" : seen ? "vu" : "pas vu")" + Self.times(mine))
            }
            guard self.isActive(id), !self.stopRequested else { return told("failed") }
            NSLog("Talaria Live: \(id) ran directly in \(Int(Date().timeIntervalSince(started) * 1000)) ms: \((result["ok"] as? Bool) == true ? "done" : "failed")")
            self.talk.lock(); let more = self.fastLate.removeValue(forKey: id) ?? ""; self.talk.unlock()
            if (result["ok"] as? Bool) == true {
                if n == nil { self.brain.send(["type": "remember", "text": words, "outcome": said]) } else { told("done", said) }
                if more.isEmpty {
                    self.finish(id, text: said)
                } else {  // the user went on ("…et tape bonjour"): the brain does the rest
                    self.sendTask(id: id, text: "\(words) \(more)", note: "[Déjà fait par le Mac : « \(words) » → \(said)]")
                }
                return
            }
            told("failed")
            if let ended = result["ended"] as? String {  // it needed a yes and did not get it
                self.brain.send(["type": "remember", "text": words, "outcome": ended])   // « oui » comes next
                self.finish(id, text: ended)
                return
            }
            if ((result["cancelled"] as? Bool) == true && (result["took_over"] as? Bool) != true) || (result["blocked"] as? Bool) == true {
                self.finish(id, text: (result["blocked"] as? Bool) == true ? ((result["error"] as? String).flatMap { $0.isEmpty ? nil : $0 } ?? L("Je ne peux pas faire ça ici.")) : L("D'accord, j'annule."))
                return
            }
            if alone {   // nobody said yes to more than that
                if case .open(let name) = command, result["refused"] as? Bool == true { return self.finish(id, text: L("« %@ » est protégé : Talaria ne l'ouvre pas.", name)) }
                return self.finish(id, text: L("Je ne peux pas faire ça ici."))
            }
            // Not that simple (no such app or button): the brain looks at the screen.
            let error = (result["error"] as? String) ?? "échec"
            self.sendTask(id: id, text: more.isEmpty ? words : "\(words) \(more)",
                          note: "[Essai direct de « \(words) » sans succès : \(error)]")
        }
    }

    /// The gesture a simple command makes.
    static func hand(for command: FastCommand) -> (name: String, args: [String: Any])? {
        switch command {
        case .scroll(let direction, let lines): return ("scroll", ["direction": direction, "amount": min(lines, 50)])
        case .open(let name): return ("open_app", ["name": name, "_try": true])
        case .site(_, let address): return ("open_url", ["url": address, "_try": true])
        case .settings(let key):
            return settingsPage(key).map { ("open_url", ["url": "x-apple.systempreferences:" + $0.link, "_try": true]) } ?? ("open_app", ["name": "com.apple.systempreferences", "_try": true])
        case .click(let label): return ("click", ["label": label, "_wait": 0.5, "_try": true])
        case .keys(let keys, _): return ("press_keys", ["keys": keys])
        case .back: return ("press_keys", ["keys": "cmd+left"])
        case .forward: return ("press_keys", ["keys": "cmd+right"])
        case .stop: return nil
        }
    }

    /// What was asked behind and wants the Mac: it takes the way every gesture takes, and is stopped there.
    func fromBehind(_ name: String, _ args: [String: Any], for id: String) -> [String: Any] { run(name, args, for: id, generation: currentGeneration) }

    /// Where "défile" scrolls: under the mouse if it is over the front window, else the middle of that window.
    private func scrollPoint() -> CGPoint {
        let mouse = actuator.position()
        guard let frame = Inspector.frontWindowFrame() else { return mouse }
        return frame.contains(mouse) ? mouse : CGPoint(x: frame.midX, y: frame.midY)
    }

    /// Whether what the user just did stops what is running.
    static func yields(changed: Bool, counting: Bool, already: Bool) -> Bool {
        counting || (changed && !already)  // a countdown always gives way
    }

    /// The user took the mouse or keyboard (a click, a key, a real move) while Talaria acts: what
    /// was still planned is dropped, and the brain replans from the screen once they let go.
    private func takeover(changed: Bool, scrolled: Bool = false) {
        guard phase == .live, !agenda.asking else { return }   // that hand answers macOS
        // A question waits for words, not for the hand: they may scroll to see what it is about. What was planned after
        // it was planned on the screen as it was.
        talk.lock()
        let open = question != nil
        if open, changed {
            if question!.hand != .used { question!.hand = scrolled ? .scrolled : .used }
            takeoverAt = Date()
        }
        talk.unlock()
        guard useGPT, !open else { return }
        // A move alone leaves the screen as it was: the plan stands, each action waits for the user to stop
        // (waitForUser). Only a countdown before a form or a shortcut is cancelled by it, as before.
        lock.lock(); let counting = countingDown && (changed ? countsHands : countsMoves); lock.unlock()
        guard changed || counting else { return }
        talk.lock()
        let busy = activeTask != nil
        let already = Date().timeIntervalSince(takeoverAt) < 1
        if busy { takeoverAt = Date() }
        talk.unlock()
        // An action was waiting for the mouse, and now the screen has changed: it will not run.
        if busy, changed, userTookOver { Activity.main { $0.takenBack = true } }
        guard busy, Self.yields(changed: changed, counting: counting, already: already) else { return }
        Trace.log("REPRISE : tu as pris la souris ou le clavier, le plan en cours est abandonné")
        cancelAll(byTakeover: true)  // a countdown or a wait for a control stops too
    }

    /// The request names an app that is open behind the one in front: the names of its window's controls, so the
    /// brain can plan open_app and the clicks after it in one reply, with names that exist (one trip to the model
    /// instead of two). Nil when no open app is named, or it is already in front.
    private func backgroundControls(named text: String) -> String? {
        let words = " " + fold(text).components(separatedBy: CharacterSet.alphanumerics.inverted).joined(separator: " ") + " "
        let front = Inspector.frontApp()?.processIdentifier
        let named = NSWorkspace.shared.runningApplications.filter { app in
            guard app.activationPolicy == .regular, app.processIdentifier != front,
                  app.processIdentifier != ProcessInfo.processInfo.processIdentifier, let name = app.localizedName else { return false }
            let folded = fold(name).components(separatedBy: CharacterSet.alphanumerics.inverted).joined(separator: " ")
            return folded.count >= 3 && words.contains(" \(folded) ")
        }
        guard let app = named.max(by: { ($0.localizedName ?? "").count < ($1.localizedName ?? "").count }),
              let name = app.localizedName else { return nil }
        let names = ElementMap.names(of: app)
        guard !names.isEmpty else { return nil }
        Trace.log("ARRIÈRE-PLAN : \(names.count) contrôles de \(name) lus d'avance")
        return "[\(name) est déjà ouvert derrière : les contrôles de sa fenêtre, à cibler par label juste après "
            + "open_app, dans la même réponse : " + names.map { "«\($0)»" }.joined(separator: " ") + "]"
    }

    /// A request begins (actions queue).
    private func begin(_ id: String, errand: Bool = false) {
        guard id != begun else { return }   // the brain goes on with one the Mac began
        begun = id
        errandRuns = errand
        (openedHere, launching, pictured, geminiField) = (false, false, false, "")
        lines.begin()
        look()
    }

    /// They typed where a line of Talaria's waits for its Return (actions queue): it may not be that line any more.
    private func theirKey(_ keys: String) {
        let waiting = lines.waiting
        guard !waiting.isEmpty else { return }   // most keys: nothing is read for them
        let app = safety.here.app
        if waiting.contains(app) { lines.theirs(keys, in: app) }
    }

    /// When somebody last touched the Mac.
    private func look() {
        touchedAt = max(touchedAt, monitor.lastUserInput)
        if let idle = idle() {
            let at = Date().addingTimeInterval(-idle)
            if abs(at.timeIntervalSince(actuator.postedAt)) > 1 { touchedAt = max(touchedAt, at) }
        }
    }

    /// An errand, and nobody at the Mac for two minutes: silence is not an agreement.
    private var alone: Bool {
        guard errandRuns else { return false }
        look()
        return Date().timeIntervalSince(touchedAt) >= Self.absent
    }

    /// Runs on the actions queue.
    private func sendTask(id: String, text: String, announce: Bool = true, note: String? = nil, before: [String: Any]? = nil) {
        let asked = Date()
        talk.lock(); let errand = errands[id] != nil; (taskWords, taskID) = (text, id); talk.unlock()
        begin(id, errand: errand)
        if locked() { finish(id, text: Self.asleep); return }   // the picture would be of the locked screen
        // The instant answer first (the ripple, « Je regarde… »): the screenshot and the reads come after it.
        if announce {
            working(id)
            pill.setState(L("Je m'en occupe…"))
        }
        attend(id)
        let reading = readControls()
        let behindBox = Box<String?>(nil)
        let behindRead = DispatchSemaphore(value: 0)
        DispatchQueue.global(qos: .userInitiated).async {  // the named app's controls, read while the screen is taken
            behindBox.value = self.backgroundControls(named: text)
            behindRead.signal()
        }
        // The one taken while the user spoke will do, unless the Mac has tried something itself since (`note`).
        let frame = picture(since: note == nil ? asked.addingTimeInterval(-1.5) : asked)
        _ = reading.wait(timeout: .now() + 0.6)
        let behind = behindRead.wait(timeout: .now() + 0.6) == .success ? behindBox.value : nil   // late, it may be writing it now
        // "marks": these hands show what the brain marks, and start no order for the agent before it is agreed to.
        // "agenda": the user's calendar can be read here, but not for an errand, whose answer goes back to a model.
        var task: [String: Any] = ["type": "task", "id": id, "text": text, "context": contextLine(), "marks": true, "agenda": !errand]
        if errand {
            task["errand"] = true
            if touchedAt != .distantPast { task["idle"] = Date().timeIntervalSince(touchedAt) }
        }
        if let behind { task["background"] = behind }
        if let before { task["before"] = before }
        let open = openApps().map(\.0)
        if !open.isEmpty { task["apps"] = open }
        if let frame {
            task["image"] = frame.jpeg.base64EncodedString()
            if frame.covered { task["covered"] = true }
        } else if safety.frontIsProtected() == nil {  // hidden on purpose: the context says so
            task["note"] = screen.unreadAt >= asked ? "[\(Self.unread)]" : "[L'écran n'a pas pu être photographié : tu ne connais que l'app au premier plan et ses contrôles. "
                + "N'invente rien de ce qu'il montre.]"
        }
        let list = controlList()
        if !list.isEmpty { task["elements"] = list }
        talk.lock(); lateUntil = Date().addingTimeInterval(2.5); talk.unlock()
        readBaseline = nil
        typedThisPlan = []
        wrote = Wrote()  // sent, changed or dropped by the user since
        guard isActive(id), !stopRequested else { return }
        if locked() { finish(id, text: Self.asleep); return }
        if let note { brain.send(["type": "note", "text": note]) }
        requestedAt = Date()
        brain.send(task)
        Trace.request("DEMANDE", id, text, " (\(list.isEmpty ? 0 : list.split(separator: "\n").count - 1) contrôles, \(Inspector.frontApp()?.localizedName ?? "?"))")
    }

    /// The screen as it is since then, or nothing: a capture that fails leaves the one before, which shows another moment.
    private func picture(since: Date) -> (jpeg: Data, covered: Bool)? {
        func fresh() -> (jpeg: Data, covered: Bool)? { talk.lock(); defer { talk.unlock() }; return latestFrameAt >= since ? latestFrame.map { ($0, latestFrameCovered) } : nil }
        if let frame = fresh() { return frame }
        screen.waitUntilIdle()   // the one taken while the user spoke may still be read
        if let frame = fresh() { return frame }
        screen.captureNowAndWait()
        return fresh()
    }

    /// The instant answer to a request, before the model has said a word: a Talaria ripple under the pointer, then a
    /// line that moves on while it thinks. Stops by itself as soon as an action or an answer takes the line.
    private func attend(_ id: String) {
        if let pointer = CGEvent(source: nil)?.location { overlay.click(pointer) }
        let lines: [(Double, String)] = [
            (0, L("Je regarde…")),
            (1.4, L("Je prépare…")),
        ]
        for (delay, line) in lines {
            DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
                guard let self, self.isActive(id), !self.stopRequested else { return }
                Activity.shared.thinking = line
            }
        }
    }

    /// Reads the front window's controls in the background (alongside the screenshot); wait on the group.
    private func readControls() -> DispatchGroup {
        let group = DispatchGroup()
        group.enter()
        DispatchQueue.global(qos: .userInitiated).async {
            if self.safety.frontIsProtected() == nil { self.elements.capture() } else { self.elements.clear() }
            group.leave()
        }
        return group
    }

    private func controlList() -> String {
        elements.describe { self.screen.normalized($0) }
    }

    private func flushLateWords(_ ticket: Int) {
        talk.lock()
        guard ticket == lateFlush, !lateWords.isEmpty else { talk.unlock(); return }
        var words = FastPath.cleaned(lateWords)
        lateWords = ""
        let unfinished = activeTask.map { FastPath.looksUnfinished(specWords[$0] ?? taskWords) } ?? false   // « Écris à Paul de… baisser le son »
        let step = unfinished ? nil : everyday(words)
        if case .done(let after)? = step { talk.unlock(); after(); return }
        if case .whole(let all)? = step { putBack(); words = all }
        lastLate = (words, Date())
        let current = activeTask ?? ""
        // Handed to the brain, it is a request like any other.
        let fast = current.hasPrefix("fast-") && current != taskID, opens = fast && simple(words)?.n != nil   // « ouvre les réglages… du son »
        if fast, !opens, !words.isEmpty { fastLate[current, default: ""] += (fastLate[current] == nil ? "" : " ") + words }
        if current.isEmpty || opens, !words.isEmpty, useGPT {
            if opens { lastLate = ("", .distantPast) }   // not the end of the one before
            // The request ended before these words arrived: they are a request of their own ("…et calcule").
            if utterance.isEmpty { utteranceBegan = Date() }
            utterance = words + (utterance.isEmpty ? "" : " " + utterance)
            endpointTicket += 1
            let ticket = endpointTicket
            talk.unlock()
            endpoint(ticket, force: true)
            return
        }
        talk.unlock()
        if words.isEmpty || fast { return }
        let stop = FastPath.parse(words) == .stop
        let agentToo = FastPath.stopsAgent(words) && (stop || agentWorks)
        if agentToo { stopAgent() }
        if stop {
            cancelAll()
            cancelTask(say: L("D'accord, j'arrête."))
        }
        if stop || agentToo { return }
        // The brain starts over with the whole sentence if it has not acted yet, else corrects its course.
        Trace.request("SUITE", current, words)
        brain.send(["type": "more", "id": current, "text": words])
    }

    /// What is in front, so the brain need not read it off the screenshot (left out when protected).
    private func contextLine() -> String {
        let app = Inspector.frontApp()?.localizedName, title = Mask.cover(Inspector.frontWindowTitle())   // read first: then what is checked is as recent
        if safety.frontIsProtected() != nil { return "Une app ou un site protégé est au premier plan (écran masqué)." }
        var parts: [String] = []
        if let app { parts.append("App au premier plan : \(app)") }
        // A page signs at the end of its title: a long one is cut before.
        if !title.isEmpty { parts.append("fenêtre « \(title.count > 80 ? title.prefix(50) + "…" + title.suffix(29) : title) »") }
        return parts.joined(separator: ", ")
    }

    /// The apps that are open, the one in front first. Not the protected ones, nor Talaria.
    private func openApps() -> [(String, URL)] {
        let front = Inspector.frontApp()?.bundleURL
        let apps = AppFinder.running().filter {
            $0.policy == .regular && !$0.name.isEmpty && $0.url != Bundle.main.bundleURL && !safety.protects([$0.name, $0.id ?? ""], running: true)
        }
        let first = apps.filter { app in front.map { AppFinder.same(app.url, app.id, $0) } ?? false }
        var named = Set<String>()
        return (first + apps).map { ($0.name, $0.url) }.filter { named.insert($0.0).inserted }
    }

    /// The request that ran gives way to what the user just said or typed: its plan folds at once.
    private func withdraw(_ id: String) {
        brain.send(["type": "cancel", "id": id])
        cancelAll()
        Activity.main { $0.dropPlan() }
    }

    private func cancelTask(say: String?) {
        talk.lock()
        let current = activeTask
        activeTask = nil
        talk.unlock()
        guard let current else { return }
        Trace.log("ANNULÉ \(current)")
        dropErrand(current)
        Activity.main { $0.worked(current, answering: say != nil); $0.dropPlan() }
        brain.send(["type": "cancel", "id": current])
        if let say {
            if let target = voiceTarget(current) { self.say(say, delegation: target) } else { pill.appendTalaria(say + " ") }
            talk.lock(); lastOutcome = (L("D'accord."), nil, Date()); talk.unlock()  // a later bare delegation of the stop
        }
        talk.lock(); claims.removeAll { $0 == current }; let gate = gates.removeValue(forKey: current); talk.unlock()
        gate?.close()
        rest()
    }

    private func isActive(_ id: String) -> Bool {
        talk.lock(); defer { talk.unlock() }
        return activeTask == id
    }

    private func brainSaid(_ message: [String: Any]) {
        let kind = message["type"] as? String ?? ""
        let id = message["id"] as? String ?? ""
        switch kind {
        case "ready":
            talk.lock()
            let past = freshWaits && message["fresh"] as? Bool != true
            freshWaits = false
            if past { freshAsked += 1 }
            talk.unlock()
            // It cannot go on: the plugin was updated, it has run for half a day, or an agent that was stopped has not ended.
            if past {
                Trace.log("CERVEAU : plus à jour, remplacé")
                return DispatchQueue.main.async { self.replaceBrain() }
            }
            NSLog("Talaria Live: brain ready (\(message["model"] as? String ?? "?"))")
            Trace.log(String(format: "PRÊT : cerveau, %.2f s", Date().timeIntervalSince(brain.asked)))
            agent(false)  // a new brain knows nothing of an agent left at work
            talk.lock()
            (meaning, gesture) = (nil, nil)
            brainInfo = message
            Settings.shared.applyGuard(message["guard"] as? [String: Any])   // an errand opens no voice, which would bring them
            Work.keep(message["names"])
            let about = message.filter { ["model", "provider", "engine", "gemini_key", "effort", "journal", "journal_one", "color", "approvals", "heard", "heard_start", "voices", "accent", "rules", "protected"].contains($0.key) }
            Activity.main { $0.brain = about }
            if offers("open") { DispatchQueue.global().async { _ = AppFinder.installed() } }   // the first look is the slow one
            let offer = pendingOffer
            pendingOffer = nil
            talk.unlock()
            let plugin = message["version"] as? String ?? ""
            let behind = !plugin.isEmpty && !Self.version.isEmpty && Self.older(Self.version, than: plugin)
            if behind { Trace.log("VERSION : plugin \(plugin), app \(Self.version)") }
            Activity.main { $0.update = behind ? plugin : ""; self.tellUpdate() }
            if let offer {
                self.offer(offer)
            } else if message["engine"] as? String == "gemini" && (phase == .idle || !useGPT) {
                brain.stop()  // Gemini is the engine: no brain needed, except by an errand
            }
        case "gesture":  // what the words asked about mean
            guard let n = (message["n"] as? NSNumber)?.intValue else { return }
            talk.lock(); let words = meaning?.n == n && offers("open") ? meaning?.text : nil; talk.unlock()
            let opens = words.flatMap { opening(message, in: $0) }   // it looks at the disk: not under talk
            talk.lock()
            if meaning?.n == n {
                meaning!.gesture = message["gesture"] as? [String: Any]
                meaning!.then = message["then"] as? String ?? ""
                meaning!.bare = message["bare"] as? Bool == true
                meaning!.opening = opens
            }
            talk.unlock()
        case "gesture_said":
            gestureSaid(message)
        case "approvals":  // changed in Hermes since the brain started
            follow(approvals: message["mode"] as? String ?? "manual")
        case "rtc":
            voiceOpened(message)
        case "token":
            turnsOpened(message)
        case "sound", "said":
            turns.brainSaid(message)
        case "chosen":  // a setting kept by the brain (saveChoice)
            DispatchQueue.main.async {
                guard let ref = (message["ref"] as? NSNumber)?.intValue, let done = self.chooseWaiters.removeValue(forKey: ref) else { return }
                done(message.filter { $0.key != "type" && $0.key != "ref" })
            }
        case "timing":  // how long one model turn took (first word, whole reply)
            Trace.model(message)
        case "tool":  // a Hermes tool the brain ran itself (web_search…): in the trace, to see what an answer rests on
            if message["name"] as? String == "ask_agent" {
                talk.lock(); agentWords = taskWords; talk.unlock()
                agent(true)
            }
            let about = message["about"] as? String ?? ""
            Trace.log("OUTIL \(message["id"] as? String ?? "") : \(message["name"] as? String ?? "") \(about.hasPrefix("http") && !about.contains(" ") ? about : Trace.size(about)) → \(message["chars"] as? Int ?? 0) car.")
        case "wait":  // this computer has no network: the question to the model is asked again until it passes
            guard isActive(id) else { return }
            let text = message["text"] as? String ?? "", target = written || quiet ? nil : voiceTarget(id)
            talk.lock()
            let began = offline != id && !text.isEmpty
            let still = Date().timeIntervalSince(max(lastUserWords, voiceUntil)) > 1.5
            offline = text.isEmpty ? nil : id
            talk.unlock()
            Activity.main { $0.waits(id, text) }
            if began || text.isEmpty { Trace.log("RÉSEAU \(id) : \(began ? "coupé, la demande attend" : "l'attente est finie")") }
            guard let target else { return }
            if began { voice.note("[Talaria] The computer's network dropped: this request waits and is tried again. The screen says so. Say nothing about it unless asked.", delegation: target) }
            if let words = message["say"] as? String, still { say(words, delegation: target) }
        case "agenda":  // what is in the user's calendar between two times
            agenda.answer(message, wanted: { self.isActive(id) }) { found in Activity.main { $0.read(found) }; self.brain.send(found) }
        case "announce":  // the Hermes agent finished a request handed to it (ask_agent)
            let text = message["text"] as? String ?? ""
            let failed = (message["failed"] as? Bool) == true
            agent(false)
            Trace.log("AGENT \(Trace.size(message["task"] as? String ?? "")) → \(Trace.size(message["detail"] as? String ?? text))")
            guard !text.isEmpty else { return }
            DispatchQueue.main.async {
                guard self.phase == .live, !self.stopRequested else { return }  // its own Hermes conversation keeps it
                if !failed { Activity.main { $0.add("action", L("Ton agent a fini")) } }
                self.say(text, delegation: nil)
            }
        case "fatal":
            if phase != .idle, useGPT { fail(L("Le cerveau de Talaria : %@", message["error"] as? String ?? L("erreur"))) }
        case "plan":  // the stages of the request, before the actions they cover
            guard isActive(id), let items = message["items"] as? [String], items.isEmpty || items.count >= 3 else { return }
            if items.isEmpty { Activity.main { $0.dropPlan() }; return }  // the request changed and needs none
            let why = message["why"] as? String ?? ""
            Trace.log("PLAN \(id) : \(items.count) étapes")
            follows(id) { if self.isActive(id) { $0.planned(id, items, why: why) } }   // a stop may have come first
        case "stage":   // of the plan, that the brain does itself: the calendar
            if isActive(id), let part = (message["part"] as? NSNumber)?.intValue { follows(id) { $0.stageBegins(part, of: id) } }
        case "result":
            if isActive(id), message["part"] != nil { let ok = message["ok"] as? Bool; follows(id) { $0.stageEnded(ok, of: id) } }
        case "action":  // one action, as soon as the brain has written it
            guard isActive(id), let call = message["call"] as? [String: Any] else { return }
            let args = (call["args"] as? [String: Any]) ?? [:]
            Trace.log("CERVEAU \(id) : \(call["name"] as? String ?? "?") \(Trace.describe(args, typed: namesTyped(args)))")
            queueBrainAction(id: id, call: call)
        case "actions_end":
            guard isActive(id) else { return }
            finishBrainTurn(id: id, quick: (message["quick"] as? Bool) == true)
        case "actions":  // a whole turn at once
            guard isActive(id), let calls = message["calls"] as? [[String: Any]] else { return }
            calls.forEach { queueBrainAction(id: id, call: $0) }
            finishBrainTurn(id: id, quick: (message["quick"] as? Bool) == true)
        case "done", "error":
            guard isActive(id) else { return }
            if let detail = message["detail"] as? String { Trace.log("ERREUR MODÈLE \(id) : \(Trace.covered(detail).prefix(300))") }
            let text = kind == "done" ? (message["text"] as? String ?? L("C'est fait."))
                : SessionController.refusal(message["error"] as? String ?? L("erreur"))
            if kind == "error" { Activity.main { $0.problem = text } }  // stays in view until the next request
            if message["ended"] as? Bool == true { talk.lock(); errands[id]?.ended = true; talk.unlock() }
            finish(id, text: text, kept: message["kept"] as? String, choices: kind == "done" ? message["choices"] as? [[String: Any]] ?? [] : [], silent: message["quiet"] as? Bool == true)
        default:
            break
        }
    }

    /// The plan of this request changes, once it is confirmed as one. A stage is ticked even when the request ended meanwhile.
    /// One that waits is never passed by the next, which may come once the request is confirmed.
    private func follows(_ id: String, _ change: @escaping (Activity) -> Void) {
        let show = { Activity.main(change) }
        talk.lock()
        let waiting = gates[id]?.isWaiting == true || following[id] != nil
        if waiting { following[id, default: 0] += 1 }
        talk.unlock()
        guard waiting else { return show() }
        actions.async {
            if self.confirmed(id) { show() }
            self.talk.lock(); self.following[id] = self.following[id].flatMap { $0 > 1 ? $0 - 1 : nil }; self.talk.unlock()
        }
    }
    private var following: [String: Int] = [:]   // under `talk`: the changes of its plan that wait on the actions queue

    /// Hermes's approval mode, as it was last given.
    private var approvals: String { talk.lock(); defer { talk.unlock() }; return brainInfo?["approvals"] as? String ?? "manual" }

    private func follow(approvals mode: String) {
        talk.lock(); brainInfo?["approvals"] = mode; talk.unlock()
        Activity.main { $0.brain["approvals"] = mode }
    }

    /// Actions that need neither the pointer nor the screen as it was.
    private static func opens(_ name: String) -> Bool { name == "open_app" || name == "open_url" }

    /// A request started on the words, not yet confirmed as one by the voice: waits for it to be. On the actions queue.
    private func confirmed(_ id: String) -> Bool {
        talk.lock()
        let gate = gates[id]
        let deadline = (claimStarted[id] ?? Date()).addingTimeInterval(4)
        talk.unlock()
        guard let gate, !gate.isOpen else { return true }  // once confirmed, a request runs to its end however long it takes
        while Date() < deadline {
            if gate.wait(until: min(deadline, Date().addingTimeInterval(0.1))) { return true }
            if !gate.isWaiting || !isActive(id) || stopRequested { break }
        }
        return false
    }

    /// Runs one of the brain's actions on the actions queue, in order; the turn's results pile up until
    /// `finishBrainTurn` sends them back with a fresh screenshot and list of controls.
    private func queueBrainAction(id: String, call: [String: Any]) {
        let generation = currentGeneration, stops = currentStops
        actions.async {
            guard self.confirmed(id) else { return self.discard(id) }
            if self.turnID != id {  // first action of a new turn
                self.turnID = id
                self.turnResults = []
                self.turnActed = false
                self.turnSlow = false
                self.turnGeneration = generation
                self.turnStops = stops
                self.forgetTyped()
            }
            let callID = (call["call_id"] as? String) ?? ""
            let name = (call["name"] as? String) ?? ""
            let args = (call["args"] as? [String: Any]) ?? [:]
            if self.stopRequested || !self.isActive(id) { return }
            self.talk.lock(); var tookOver = self.takeoverAt > self.requestedAt; self.talk.unlock()
            // Opening an app or a page needs neither the mouse nor the screen the user has changed: it goes on, and
            // what follows was planned for what it opens.
            if tookOver, Self.opens(name), self.currentStops == self.turnStops,
               !self.turnResults.contains(where: { (($0["result"] as? [String: Any])?["ok"] as? Bool) == false }) {
                self.requestedAt = Date()
                self.turnGeneration = self.currentGeneration
                tookOver = false
            }
            if tookOver {  // planned on a screen the user has since changed
                self.turnInterrupted = true
                self.turnResults.append(["call_id": callID, "result":
                    ["ok": false, "cancelled": true, "error": "Not run: the user took over the mouse or keyboard."]])
                return
            }
            if self.currentGeneration != self.turnGeneration {
                self.turnResults.append(["call_id": callID, "result":
                    ["ok": false, "cancelled": true, "error": "Cancelled before it ran (the user pressed Esc or spoke)."]])
                return
            }
            // After an action fails, the rest of the turn is skipped: it was planned on what did not happen.
            if self.turnResults.contains(where: { (($0["result"] as? [String: Any])?["ok"] as? Bool) == false }) {
                self.turnResults.append(["call_id": callID, "result":
                    ["ok": false, "skipped": true, "error": "Not run: an earlier action of this turn failed."]])
                return
            }
            let part = (call["part"] as? NSNumber)?.intValue
            if let part { Activity.main { $0.stageBegins(part, of: id) } }
            if name == "click", let refusal = self.repeated(args, id: id) {
                if part != nil { Activity.main { $0.stageEnded(false, of: id) } }
                Trace.log("REFUSÉ \(id) : déjà cliqué \(Trace.describe(args, typed: self.namesTyped(args)))")
                self.turnResults.append(["call_id": callID, "result": ["ok": false, "error": refusal]])
                return
            }
            // With no target, it goes to the app in front: not to one that came there by itself since the brain was asked.
            if ["type_text", "press_keys"].contains(name), !self.turnActed, args["element"] == nil, args["label"] == nil, args["x"] == nil,
               self.frontPID() != self.seenPID {
                if part != nil { Activity.main { $0.stageEnded(false, of: id) } }
                self.turnResults.append(["call_id": callID, "result": ["ok": false, "error": "Nothing typed: another app came to the front. Look at the new screenshot."]])
                return
            }
            let result = self.run(name, args, for: id, generation: self.turnGeneration)
            if (result["took_over"] as? Bool) == true {
                self.turnInterrupted = true  // replanned once they let go
                if name == "click" { self.uncount(args) }
            }
            if part != nil {
                let outcome = Self.stageOutcome(result, args)
                Activity.main { $0.stageEnded(outcome, went: (result["ok"] as? Bool) == true, of: id) }
            }
            self.noteStep(id, name, args, result)
            self.tellVoiceProgress(id, name, args, result)
            if SessionController.acting.contains(name), (result["ok"] as? Bool) == true || result["skipped"] != nil {
                self.turnActed = true
                // open_app already waits for its window to stand still (waitInFront): only a page load needs longer.
                if name == "open_url" { self.turnSlow = true }
            }
            self.turnResults.append(["call_id": callID, "result": result])
        }
    }

    /// What an action says of its stage: done, failed, or neither (nil).
    static func stageOutcome(_ result: [String: Any], _ args: [String: Any]) -> Bool? {
        guard (result["ok"] as? Bool) == true else {
            // Stopped by the user, no yes from them, not sent yet, or a shortcut the brain does another way right after.
            return (result["took_over"] as? Bool) == true || (result["cancelled"] as? Bool) == true || result["ended"] != nil
                || result["skipped"] != nil || args["_try"] != nil ? nil : false
        }
        // A switch that did not change, something else than the control it named, nothing found to read, or an app asked for and not
        // there yet: not proven, so no tick yet.
        let missed = result["under_cursor"] != nil && !((args["label"] as? String) ?? "").isEmpty
        return result["unchanged"] != nil || missed || (result["found"] as? Bool) == false || (result["seen"] as? Bool) == false ? nil : true
    }

    /// A model that is lost clicks the same thing again and again. A switch is clicked once per request, anything
    /// else three times (unless the user said "trois fois").
    private var clicked: (task: String, counts: [String: Int]) = ("", [:])

    private func clickKey(_ args: [String: Any]) -> String? {
        let label = (elements.uncovered(args)["label"] as? String) ?? number(args["element"]).flatMap { elements.control(Int($0)) }?.label ?? ""
        guard !label.isEmpty else { return nil }
        return Snapper.normalize(label).isEmpty ? label : Snapper.normalize(label)
    }

    /// A click the user's hand stopped did not happen: it may be asked again.
    private func uncount(_ args: [String: Any]) {
        guard let key = clickKey(args), let count = clicked.counts[key] else { return }
        clicked.counts[key] = max(0, count - 1)
    }

    private func repeated(_ args: [String: Any], id: String) -> String? {
        if clicked.task != id { clicked = (id, [:]) }
        let control = number(args["element"]).flatMap { elements.control(Int($0)) }
        let label = (args["label"] as? String) ?? control?.label ?? ""
        guard let key = clickKey(args) else { return nil }
        let count = (clicked.counts[key] ?? 0) + 1
        clicked.counts[key] = count
        guard count > (control?.role == "AXCheckBox" ? 1 : 3) else { return nil }
        talk.lock(); let words = taskWords; talk.unlock()
        if Snapper.normalize(words).split(separator: " ").contains("fois") { return nil }
        return "Not run: you already clicked «\(label)» for this request. Do not click it again. Stop, and ask the user one short question."
    }

    /// Every result plainly ok: with `quick` (the brain already has its closing sentence), no screenshot is needed.
    static func allOK(_ results: [[String: Any]]) -> Bool {
        // Typed text not found back in a field is shown to have arrived only by a number read after it (keys typed
        // into a calculator), never by any text that changed by chance (a title, a message).
        var proven = false
        for entry in results.reversed() {
            guard let r = entry["result"] as? [String: Any] else { return false }
            if let value = r["value"], looksLikeResult("\(value)") { proven = true }
            guard (r["ok"] as? Bool) == true, r["under_cursor"] == nil, r["skipped"] == nil, r["refused"] == nil,
                  r["unchanged"] == nil, (r["found"] as? Bool) != false, (r["seen"] as? Bool) != false, (r["landed"] as? Bool) != false || proven
            else { return false }
        }
        return !results.isEmpty
    }

    /// « 0.14.1 » before « 0.14.10 »: the app is behind its plugin (an app ahead of it is a build in progress).
    static func older(_ version: String, than other: String) -> Bool {
        let a = version.split(separator: ".").map { Int($0.prefix { $0.isNumber }) ?? 0 }
        let b = other.split(separator: ".").map { Int($0.prefix { $0.isNumber }) ?? 0 }
        for i in 0..<max(a.count, b.count) where (i < a.count ? a[i] : 0) != (i < b.count ? b[i] : 0) {
            return (i < a.count ? a[i] : 0) < (i < b.count ? b[i] : 0)
        }
        return false
    }

    /// « 105 », « 1 234,56 € », « 37,8 °C »: what typed keys make appear (as in brain.py's `_looks_like_result`).
    static func looksLikeResult(_ value: String) -> Bool {
        value.contains { $0.isNumber } && value.filter { $0.isLetter }.count <= 4
    }

    private func finishBrainTurn(id: String, quick: Bool = false) {
        actions.async {
            guard self.turnID == id else { return }
            self.turnID = ""
            let results = self.turnResults.map { one in one.merging(one["result"].map { ["result": self.elements.covered($0)] } ?? [:]) { $1 } }
            let interrupted = self.turnInterrupted
            self.turnInterrupted = false
            if results.contains(where: { ($0["result"] as? [String: Any])?["ended"] != nil }) {  // said as it is: nobody looks at the screen
                self.brain.send(["type": "results", "id": id, "results": results])
                return
            }
            if interrupted {  // the plan is dropped; replan once the user lets go
                Activity.main { $0.takenBack = true }
                self.pill.setState(L("Tu as la main. Je reprends quand tu t'arrêtes."), paused: true)
                let limit = Date().addingTimeInterval(20)
                while self.monitor.idleSeconds < 1.2 && Date() < limit && !self.stopRequested && self.isActive(id) {
                    usleep(100_000)
                }
                Activity.main { $0.takenBack = false }
                guard !self.stopRequested, self.isActive(id) else { return }
                self.pill.setState(L("Je reprends…"))
            }
            if quick && !interrupted && Self.allOK(results) {
                guard !self.stopRequested, self.isActive(id) else { return }
                self.seenPID = self.frontPID()  // the one this turn opened, if it did
                self.brain.send(["type": "results", "id": id, "results": results])
                return
            }
            Activity.main { $0.thinking = L("Je vérifie…") }
            // The controls of the screen the picture shows: read once it has settled.
            let early = self.turnActed ? nil : self.readControls()
            let looked = Date()
            if self.turnActed {
                let settled = self.screen.captureSettled(maxWait: Settings.shared.data.settleSeconds * (self.turnSlow ? 2 : 1))
                Trace.log("ÉCRAN \(id) : stable en \(Int(settled * 1000)) ms, lu en \(Int(self.screen.reading * 1000)) ms")
            } else {
                self.screen.captureNowAndWait()
            }
            _ = (early ?? self.readControls()).wait(timeout: .now() + 0.6)
            guard !self.stopRequested, self.isActive(id) else { return }
            let unread = self.screen.unreadAt >= looked   // tried: another would take as long
            let frame = unread ? nil : self.picture(since: looked)
            var reply: [String: Any] = ["type": "results", "id": id, "results": results, "context": self.contextLine()]
            if interrupted {
                reply["note"] = "[L'utilisateur a pris la main pendant tes actions : celles marquées non faites ne l'ont "
                    + "pas été. Repars de cet écran, sans refaire ce qui est fait.]"
            }
            if unread { reply["note"] = [reply["note"] as? String, "[\(Self.unread)]"].compactMap { $0 }.joined(separator: " ") }
            if let frame {
                reply["image"] = frame.jpeg.base64EncodedString()
                if frame.covered { reply["covered"] = true }
            }
            let list = self.controlList()
            if !list.isEmpty {
                reply["elements"] = list
                self.readBaseline = nil   // from now on, new is what is not in this list
            }
            self.requestedAt = Date()
            self.brain.send(reply)
        }
    }

    /// Gemini asked to move (goAway) or the line dropped: continue in a new connection, same session.
    private func reconnect() {
        guard !reconnecting, !stopRequested else { return }
        reconnecting = true
        let handle = live.resumeHandle
        Activity.main { $0.dropped = true }
        live.close()
        start(resume: handle ?? "")
    }

    // MARK: Tools

    private func cancelAll(byTakeover: Bool = false) {
        lock.lock(); generation += 1; if !byTakeover { stops += 1 }; lock.unlock()
    }

    private var currentStops: Int {
        lock.lock(); defer { lock.unlock() }
        return stops
    }

    /// Gemini withdraws its calls as soon as the user speaks: over a question, what they say decides, not that they spoke.
    private func cancel(ids: [String]) {
        talk.lock(); let answering = question != nil || agreedWords != nil; talk.unlock()
        lock.lock(); cancelledIDs.formUnion(ids); if !answering { generation += 1; stops += 1 }; lock.unlock()
    }

    private var currentGeneration: Int {
        lock.lock(); defer { lock.unlock() }
        return generation
    }

    private func wasCancelled(_ id: String) -> Bool {
        lock.lock(); defer { lock.unlock() }
        return cancelledIDs.contains(id)
    }

    private static let acting: Set<String> = ["click", "type_text", "press_keys", "scroll", "drag", "open_app", "open_url"]

    private func runToolCalls(_ calls: [[String: Any]], since arrived: Date = Date(), over asked: Int? = nil) {
        // Asked for while a question is up, or its step under way: the words that came beside the call say what it is worth.
        talk.lock()
        let open = question.map { $0.answer == nil } ?? false, asked = open ? question!.number : asked
        let answered = open || agreedWords != nil || asked != nil && asked == agreedNumber
        let judging = open && (!question!.words.isEmpty || Date().timeIntervalSince(arrived) < 1.5)
        talk.unlock()
        if judging {
            DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.1) { if !self.stopRequested { self.runToolCalls(calls, since: arrived, over: asked) } }
            return
        }
        if answered {
            live.sendToolResponses(calls.map { ["id": $0["id"] ?? "", "name": $0["name"] ?? "", "response": ["ok": false,
                "error": "Not run: the step before it still waits for the user's yes, or just got it. Do not ask for it again. Say nothing."]] })
            return
        }
        let startGeneration = currentGeneration
        talk.lock(); toolsRunning = true; let said = saidToGemini, request = "gemini-\(geminiRequests)"; talk.unlock()
        actions.async {
            defer { self.talk.lock(); self.toolsRunning = false; self.talk.unlock() }
            self.turnActed = false
            self.forgetTyped()
            self.begin(request)
            var failed = false
            var responses: [[String: Any]] = []
            var acted = false
            var slow = false
            for call in calls {
                let id = (call["id"] as? String) ?? ""
                let name = (call["name"] as? String) ?? ""
                let args = Judge.marked(name, (call["args"] as? [String: Any]) ?? [:], said: said, field: &self.geminiField)
                if self.stopRequested { break }
                if self.wasCancelled(id) { continue }  // Gemini withdrew it: no answer expected
                if self.currentGeneration != startGeneration {
                    responses.append(["id": id, "name": name, "response":
                        ["ok": false, "cancelled": true, "error": "Cancelled before it ran (the user pressed Esc or spoke)."]])
                    continue
                }
                if failed {  // planned on what did not happen
                    responses.append(["id": id, "name": name, "response":
                        ["ok": false, "skipped": true, "error": "Not run: an earlier action of this turn failed."]])
                    continue
                }
                var response = self.run(name, args, for: id, generation: startGeneration)
                failed = (response["ok"] as? Bool) != true
                let ended = response["ended"] as? String
                if self.wasCancelled(id) {  // withdrawn while the question was up: no answer expected, but the outcome is told
                    self.live.sendNote("[Talaria] The call you withdrew (\(Activity.describe(name, args))) was "
                                       + (failed ? "not done. Do not do it unless the user asks again." : "done, after the user's yes. Do not do it again."))
                    if let ended { self.live.sendText(Self.exactly(ended)) }
                    acted = acted || !failed
                    continue
                }
                if let ended { response["next"] = "Say exactly this to the user, then stop: \(ended)" }
                if SessionController.acting.contains(name), !failed || response["skipped"] != nil {
                    acted = true
                    self.turnActed = true
                    if name == "open_app" || name == "open_url" { slow = true }
                }
                responses.append(["id": id, "name": name, "response": self.elements.covered(response)])
            }
            if self.stopRequested { return }
            if acted {
                // The model's next step must see the result: wait for the screen to settle, send that frame.
                let limit = Settings.shared.data.settleSeconds * (slow ? 2 : 1)
                let looked = Date()
                self.screen.captureSettled(maxWait: limit)
                if self.screen.unreadAt >= looked, !responses.isEmpty {
                    var response = responses[responses.count - 1]["response"] as? [String: Any] ?? [:]
                    response["screen"] = Self.unreadForGemini
                    responses[responses.count - 1]["response"] = response
                }
            }
            if !responses.isEmpty, self.safety.frontIsProtected() == nil {
                self.elements.capture()
                let list = self.controlList()
                if !list.isEmpty, var response = responses[responses.count - 1]["response"] as? [String: Any] {
                    self.controlsTold = list
                    response["controls"] = list
                    responses[responses.count - 1]["response"] = response
                }
            }
            self.live.sendToolResponses(responses)
        }
    }

    private func number(_ value: Any?) -> Double? {
        if let n = value as? NSNumber { return n.doubleValue }
        if let s = value as? String { return Double(s) }
        return nil
    }

    /// What the step names is the text of a field, for want of a title: for the brain and the screen, not for the trace nor the history.
    private func namesTyped(_ args: [String: Any]) -> Bool {
        [number(args["element"]).flatMap { elements.control(Int($0)) }, elements.sentNamed((args["label"] as? String) ?? "")].contains { $0?.typed == true }
    }
    private var aimsAtTyped = false   // the same, for the step under way
    private var aims = false   // the step under way goes through the capsule

    /// The one way to the Mac, whoever asks. What was asked with the key held down stops here, whatever it is: its place is in
    /// front, once the person has given their screen.
    private func run(_ name: String, _ args: [String: Any], for id: String, generation started: Int) -> [String: Any] {
        if id.hasPrefix(Work.mark) { return ["ok": false, "refused": true, "error": "Asked behind: nothing is done on the screen before the user gives it."] }
        let began = Date(), args = elements.uncovered(args)
        aimsAtTyped = namesTyped(args)
        if !dryRun { Activity.main { $0.action = Activity.describe(name, args) } }
        let aiming = !dryRun && ["click", "double_click", "right_click", "drag", "scroll"].contains(name)
        aims = aiming
        if aiming { pill.letThrough(true) }  // what it aims at may be under the capsule
        let result = perform(name, args, generation: started)
        if (args["_baseline"] as? Bool) == true, (result["ok"] as? Bool) == true {
            readBaseline = elements.texts()   // the plan may read a result later: what the app just opened shows before
        }
        talk.lock(); agreedWords = nil; talk.unlock()  // one yes, one step
        if aiming { pill.letThrough(false) }
        aims = false
        if !dryRun {
            let ok = (result["ok"] as? Bool) == true, typed = aimsAtTyped
            Activity.main {
                $0.action = ""
                // A shortcut that did not work is not a step: the brain does it right after. Nor is a send that waits.
                if name != "wait", ok || (args["_try"] == nil && result["skipped"] == nil) {
                    $0.add("action", typed ? Activity.describe(name, args.filter { $0.key != "label" }) : Activity.describe(name, args, result), ok: ok)
                }
            }
            let hides = typed || !ok && args["_typed"] as? Bool == true
            Trace.log("\(ok ? "OK   " : "ÉCHEC") \(name) \(Trace.describe(args, typed: hides)) → \(Trace.describe(result, typed: hides)) "
                      + "[\(Inspector.frontApp()?.localizedName ?? "?"), \(Int(Date().timeIntervalSince(began) * 1000)) ms]")
        }
        return result
    }

    /// Whether `text` is in the field that has the keyboard, waiting up to `seconds`: a slow app shows it a little late.
    private func landed(_ text: String, before: String?, within seconds: Double) -> Bool {
        let limit = Date().addingTimeInterval(seconds)
        while true {
            let field = Inspector.focusedText()
            if Inspector.landed(text, in: field, before: before) { return true }
            if field == nil || Date() >= limit || stopRequested { return false }
            usleep(60_000)
        }
    }

    private func forgetTyped() { typed = nil; lost = false }

    /// The plan goes elsewhere: a text not seen in its field yet (an app that shows it late) is looked for one last time.
    private func leaveField() {
        // Nothing to wait for where no field has the keyboard (a calculator): its text is never read back.
        if let typed, !typed.seen, !lost, !landed(typed.text, before: typed.before, within: Inspector.textHasFocus() ? 0.6 : 0) { lost = true }
        typed = nil
    }

    /// Whether this gesture leaves the field that has the keyboard. Shift+Return and the other shortcuts stay in it.
    private static func leaves(_ name: String, _ args: [String: Any]) -> Bool {
        guard name == "press_keys" else { return ["click", "type_text", "drag", "open_app", "open_url"].contains(name) }
        let parts = ((args["keys"] as? String) ?? "").split(separator: "+"), key = Actuator.keyName(parts.last.map(String.init) ?? "")
        return key == "tab" || (parts.count == 1 && ["return", "enter"].contains(key))
    }

    /// Whether the window may show something else after this gesture: not after a text, an arrow or a letter.
    private static func changes(_ name: String, _ args: [String: Any]) -> Bool {
        guard name == "press_keys" else { return name != "read" && (name != "type_text" || args["submit"] as? Bool == true) }
        let keys = SafetyGuard.normalizedCombo((args["keys"] as? String) ?? "")
        return keys.contains("+") || ["return", "space", "escape"].contains(keys)
    }

    /// A gesture that sends, in the very plan that typed: not on trust. What was typed is looked for in the field that has the
    /// keyboard now, even if it was seen before (a reply window that opened late took its place); not there, nothing is sent
    /// and the brain looks at the screen.
    private func unsent() -> [String: Any]? {
        if let last = typed, !lost {
            typed?.seen = landed(last.text, before: last.before, within: 0.6)
            lost = typed?.seen == false
        }
        guard lost else { return nil }
        return ["ok": false, "skipped": true, "error": "Not sent: the text typed was not found back in its field. Look at the "
                                                     + "new screenshot: if it is there, send it now; if not, type it again first."]
    }

    /// The message about to leave, as the field that has the keyboard shows it; nil when nothing tells. What a form or a mail holds on
    /// one line is not it.
    private func message() -> String? {
        let focus = Inspector.focus(), name = focus?.name ?? "", role = focus?.roles.first ?? ""
        guard !SafetyGuard.aside(role, name), safety.frontIsMessaging() || ["AXTextArea", "AXWebArea"].contains(role), Inspector.writes(),
              let text = Inspector.focusedText(), text.contains(where: { !$0.isWhitespace }), text != name else { return nil }
        return SafetyGuard.shown(text, in: name, at: nil)
    }

    /// Self-test: one real action, through the same path as the brain's.
    func testPerform(_ name: String, _ args: [String: Any]) -> [String: Any] { run(name, args, for: "", generation: currentGeneration) }
    /// The same, planned before the user took over (or said stop).
    func testPerformLate(_ name: String, _ args: [String: Any], stopped: Bool) -> [String: Any] {
        let planned = currentGeneration
        cancelAll(byTakeover: !stopped)
        return run(name, args, for: "", generation: planned)
    }

    /// Nothing but the desktop under this point, while some app is in front.
    private func onDesktop(_ point: CGPoint) -> Bool {
        if ElementMap.testWindow != nil { return false }
        let system = ["com.apple.finder", "com.apple.WindowManager", "com.apple.dock"]
        guard let front = Inspector.frontApp(), !system.contains(front.bundleIdentifier ?? "") else { return false }
        if Inspector.owns(front.processIdentifier, at: point) && Inspector.pidUnder(point).map({ $0 == front.processIdentifier
            || system.contains(NSRunningApplication(processIdentifier: $0)?.bundleIdentifier ?? "") }) ?? true {
            return false  // its own window is there, maybe in a level above the normal ones (a banner, a panel)
        }
        guard let pid = Inspector.pidUnder(point) else { return true }
        return pid != front.processIdentifier
            && system.contains(NSRunningApplication(processIdentifier: pid)?.bundleIdentifier ?? "")
    }

    /// What the plugin's rules show of a gesture, beside the rails (safety.check).
    private struct Shown {
        var verdict = Verdict.allow
        var judged = false          // on what it does: the rails do not count its sending once more
        var whole = false           // the line itself is shown, or was agreed to: its sending is not asked once more
        var copied: String?         // what a paste was judged on
        var app: [String] = []      // the one it was judged for
        var lines: Lines?           // what the lines under way become, once the gesture leaves
    }

    /// `aimed`: the control it aims at, when it is known by name; else what is read under `point`, or the control that has the keyboard. The
    /// model's own word for a point can only add a reason to wait. `end`: where something is let go.
    private func shown(_ name: String, _ args: [String: Any], at point: CGPoint?, to end: CGPoint?, aimed: (role: String, name: String)?, stopped: () -> Bool) -> Shown {
        var out = Shown()
        guard ["click", "type_text", "press_keys", "drag", "open_url"].contains(name) else { return out }
        let mark = Mark(args), free = approvals == "off", here = safety.here, app = here.app
        out.app = app
        if name == "open_url" {
            out.verdict = Judge.site(mark, inFront: here.url, alone: alone, free: free)
            return out
        }
        let called = ((args["label"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let under = aimed == nil ? point.map(Inspector.names(at:)) : nil, names = aimed.map { [$0.name] } ?? (under?.names.map(\.name) ?? []) + [called]
        lazy var focus = Inspector.focus()
        func role(_ roles: [String]) -> String { roles.prefix(2).contains("AXSearchField") ? "AXSearchField" : roles.first ?? "" }
        lazy var field: (role: String, name: String) = aimed ?? under.map { (role($0.roles), $0.names.first { $0.kind == "champ" }?.name ?? "") }
            ?? focus.map { (role($0.roles), $0.name) } ?? ("", "")
        lazy var fields = elements.known().controls.filter { ElementMap.kind($0.role) == "champ" }.map(\.label)
        let combo = name == "press_keys" ? SafetyGuard.normalizedCombo((args["keys"] as? String) ?? "") : ""
        let left = name == "click" && (args["button"] as? String) != "right", kind = aimed.map { ElementMap.kind($0.role) } ?? under?.names.first?.kind ?? ""
        var place = Judge.place(app, page: here.web)
        if place != .none, ["type_text", "press_keys"].contains(name) { place = Judge.place(app, page: here.web, field: field) }
        if place == .editor, safety.frontIsMessaging() { place = .none }
        if name == "type_text", !mark.to.isEmpty {
            for into in [field.name] + (under == nil ? [] : [called]) {
                out.verdict = out.verdict.over(Judge.person(mark.to, typing: (args["text"] as? String) ?? "", into: into, fields: fields, free: free))
            }
        }
        if name == "type_text", !mark.show.isEmpty {
            // In what opens any address, in the browser's own bar, or where nothing tells what field it is.
            let roles = point.map { (under ?? Inspector.names(at: $0)).roles } ?? focus?.roles ?? []
            if launching || Judge.launches(app) || here.web && (roles.contains("AXWindow") ? !roles.contains("AXWebArea") : field.name.isEmpty || Judge.looksFor(field.name)) {
                out.verdict = out.verdict.over(Judge.site(mark, inFront: here.url, alone: alone, free: free))
            }
        }
        if Judge.scripts(app), ["cmd+r", "alt+cmd+r"].contains(combo) || left && names.contains(where: Judge.runsScript) {
            out.verdict = Judge.script(focus?.roles.first == "AXTextArea" ? Inspector.focusedText() : nil, alone: alone, free: free)
            return out
        }
        // Any word but "none" is a reason to wait.
        let word = ((args["intent"] as? String) ?? "").trimmingCharacters(in: .whitespaces).lowercased()
        let far = app.contains(where: Consent.isScreen)   // nobody can tell what is in front there: a chat, maybe
        let leaves = SafetyGuard.goes(SafetyGuard.intent(args)) || far
        let declared = !far && ["", "none"].contains(word) ? [] : [Judge.Piece("", .danger)]
        var next = lines
        func judge(_ line: [Judge.Piece]) {
            guard !lines.isAgreed(app, line) else { out.whole = true; return }
            defer { if case .ask = out.verdict { out.whole = true } }
            if place == .agent {
                out.verdict = Judge.order(line).over(out.verdict)
                return
            }
            out.verdict = Judge.line(line, in: place, alone: alone, free: free && !leaves, programAsks: {
                var seen = self.elements.known()
                seen.title = here.title
                return !Consent.dialogAsks(seen).kind.isEmpty
            }).over(out.verdict)
        }
        /// The line under way: in the agent's window, what its field shows when it was not typed here.
        func line() -> [Judge.Piece] {
            let line = lines[app]
            return place == .agent && Lines.blank(line) ? message().map { [Judge.Piece($0, .shown)] } ?? line : line
        }
        func paste(selection: Bool) {
            if place == .terminal, selection {   // nobody can read it from here
                out.verdict = !free ? .ask(L("Je colle dans le terminal ce qui est sélectionné ?"), control: "", kind: "") : mark.asked ? .allow : .end(L("Je n'ai rien collé dans le terminal. Dis-moi « colle » si tu le veux."))
                return next.lose("…", in: app)
            }
            let into = focus.map { $0.name == ElementMap.unnamed ? "" : $0.name } ?? ""
            guard place != .none || !free && !mark.asked && (into.isEmpty ? fields.contains(where: Judge.receives) : Judge.receives(into)) else { return }
            actuator.settleClipboard(stopped: stopped)
            let text = actuator.board.string(forType: .string) ?? ""
            if place == .none {
                let mails = Judge.mails(in: String(text.prefix(5000))).joined(separator: ", ")
                (out.verdict, out.copied) = (Judge.person(String(mails.prefix(200)), typing: text, into: into, fields: fields, free: free), text)
                return
            }
            let line = Lines.text(lines[app]) + text
            let (verdict, after) = Judge.paste(text, on: lines[app], in: place, code: Judge.isCode(app), asked: mark.asked, opened: openedHere, alone: alone, free: free)
            (out.verdict, out.copied) = (verdict, text)
            next.put(app, after, agreed: verdict.shows ? line : nil)
        }
        switch name {
        case "type_text" where place != .none:
            let text = (args["text"] as? String) ?? "", submit = (args["submit"] as? Bool) == true, rows = Judge.rows(text)
            guard !text.isEmpty || submit else { break }
            let code = Judge.isCode(app) && rows.dropFirst().contains { !$0.allSatisfy(\.isWhitespace) }   // a file that is written
            let whose = text.isEmpty || place == .editor && Judge.looksFor(field.name) ? .model : mark.from, runs = submit || rows.count > 1 && !code && place != .agent
            let piece = [Judge.Piece(code ? rows[rows.count - 1] : text, whose)] + declared
            var before = code ? [] : lines[app], first = false
            if place == .terminal, lines.afterEscape(app), let letter = text.first {   // ⎋ then a letter is ⌥ and that letter
                first = Judge.mayRun("alt+\(letter)")
                if !first, !":/ ".contains(letter) { before.append(.init("", .unread)) }
            }
            out.judged = true
            if runs { judge(before + piece) } else if first { judge(before) }
            if first { next.end(app) }
            next.put(app, (first ? [] : before) + piece)
            if submit || rows.count > 1 && place != .agent { next.end(app, submit ? "" : rows[rows.count - 1]) }
        case "press_keys":
            let keys = (args["keys"] as? String) ?? "", ends = Judge.endsLine(combo) && !(place == .agent && combo.contains("shift"))
            if Actuator.pastes(keys) {
                paste(selection: combo == "cmd+shift+v")
            } else if place == .none {
                break
            } else if ends || place == .terminal && (Judge.mayRun(combo) || combo.count == 1 && lines.afterEscape(app) && Judge.mayRun("alt+" + combo)) {
                let line = line() + declared
                if !Lines.blank(line) { out.judged = true; judge(line) }
                next.end(app)
                if !ends { next.press(keys, in: app, place) }   // ⌃O brings the next command, ⌥A keeps this one
            } else if place == .agent, ["space", "shift+space"].contains(combo), ElementMap.kind(field.role) == "bouton", Consent.handsOver(field.name), !Lines.blank(lines[app]) {
                judge(line())
                next.end(app)
            } else {
                next.press(keys, in: app, place)
            }
        case "click":
            let waits = left && !Lines.blank(line())
            // An icon with no name of its own may be the one that hands it over.
            let own = !Lines.blank(lines[app])
            let unnamed = aimed.map { $0.name == ElementMap.unnamed } ?? under?.names.allSatisfy { $0.name.isEmpty } ?? false && ["", "bouton", "lien", "image", "contrôle"].contains(kind)
            if left, names.contains(where: Judge.pastes) {
                paste(selection: names.contains(where: Judge.pastesSelection))
            } else if place == .editor {
                next.end(app)
            } else if waits, place == .terminal && names.contains(where: Judge.runs) || place == .agent && (unnamed || (own ? ["bouton", "image", "contrôle", ""].contains(kind) && !names.contains { !Consent.handsOver($0) }
                                                                                                                     : safety.confirmWord(in: names.joined(separator: " ")) != nil || names.contains { !$0.isEmpty && Consent.nameless($0) })) {
                judge(line() + declared)   // the button does what Return does
                next.end(app)
            } else if place == .terminal, left, kind == "onglet" || ["", "menu", "bouton"].contains(kind) && names.contains(where: Judge.changesTab) {
                next.elsewhere(app)
            }
        case "drag":   // something let go in a terminal is typed on its line, whatever is in front
            let into = end.flatMap(Inspector.appUnder) ?? app
            if Judge.place(into) == .terminal { next.lose("drag", in: into) }
        default: break
        }
        out.lines = next
        return out
    }

    /// The whole of it in a frame, where it is now, until their window changes. False: it is not there any more. Not on the main thread.
    private func show(_ control: ScreenControl, _ label: String) -> Bool {
        let now = elements.relocate(control)
        guard now != nil || Self.heedsMac && Marks.stands(control) else { return false }
        let frame = (now ?? control).frame, own = control.told == ElementMap.unnamed ? "" : elements.covered(control.told) as? String ?? ""
        let place = Marks.Place(frame: frame, name: label.isEmpty ? own : label)
        var still = { true }   // a trial never depends on what this Mac shows
        if Self.heedsMac, let app = Inspector.frontApp(), let window = Inspector.frontWindow(of: app) { still = Marks.watch([place], in: window, of: app) }
        DispatchQueue.main.async { if !self.stopRequested { self.marks.show([place], adding: true, still: still) } }
        return true
    }

    /// What counts a few seconds, as a question when nobody is there to see them; or keys that delete, in a text or a page.
    private func asks(_ name: String, _ args: [String: Any], _ called: String) -> Verdict {
        if name == "click" || name == "type_text" && args["submit"] as? Bool != true { return .ask(L("Je clique sur « %@ » ?", called.isEmpty ? "?" : Consent.short(called)), control: "", kind: "") }
        let combo = name == "press_keys" ? SafetyGuard.normalizedCombo((args["keys"] as? String) ?? "") : "return"
        return combo.hasSuffix("delete") ? .ask(L("J'appuie sur %@ pour supprimer ?", Activity.keys(combo)), control: "", kind: "delete")
            : .ask(L("J'appuie sur %@ pour envoyer ?", Activity.keys(combo)), control: "", kind: "")
    }

    private func perform(_ name: String, _ args: [String: Any], generation started: Int) -> [String: Any] {
        if stopRequested { return ["ok": false, "error": "Stopped by the user."] }
        if locked() { return ["ok": false, "error": Self.asleep] }
        var args = args
        if name == "open_url", let raw = args["url"] as? String, !Judge.matches(raw, "^\\s*(?!https?:)[a-z][a-z0-9+.-]*:(?!\\d)") { args["url"] = Judge.address(raw) }   // what is judged is what opens
        let data = Settings.shared.data
        actuator.cursorSeconds = data.guided ? data.guidedCursorSeconds : data.cursorSeconds
        var point: CGPoint?
        if let x = number(args["x"]), let y = number(args["y"]) { point = screen.point(x: x, y: y) }
        if let at = args["_at"] as? CGPoint { point = at }  // the Mac's own simple commands

        switch name {
        case "point":
            let label = elements.covered(args["label"] as? String ?? "") as? String ?? ""   // for a room to read: its number stays covered
            if let id = number(args["element"]).map({ Int($0) }), let control = elements.control(id) {
                return show(control, label) ? ["ok": true] : ["ok": false, "error": "This control is not on the screen any more."]
            }
            guard let point else { return ["ok": false, "error": "element, or x and y, are required."] }
            overlay.ring(point, label: label.isEmpty ? nil : label, seconds: 6)
            return ["ok": true]
        case "draw":
            guard let point else { return ["ok": false, "error": "x and y are required."] }
            var to: CGPoint?
            if let tx = number(args["to_x"]) {
                to = screen.point(x: tx, y: number(args["to_y"]) ?? number(args["y"]) ?? 0)
            }
            overlay.draw(shape: (args["shape"] as? String) ?? "circle", from: point, to: to, label: args["label"] as? String)
            return ["ok": true]
        case "clear_drawings":
            overlay.clearDrawings()
            return ["ok": true]
        case "show_text":
            pill.note((args["text"] as? String) ?? "", seconds: 8)
            return ["ok": true]
        case "wait":
            let seconds = min(5, max(0.2, number(args["seconds"]) ?? 1))
            // Over as soon as the screen has changed and settled: a fixed wait is lost time once the page is there.
            let waited = screen.waitForChange(maxWait: seconds) { self.currentGeneration != started || self.stopRequested }
            return ["ok": true, "waited": (waited * 10).rounded() / 10]
        default:
            break
        }

        // Shown here, or agreed to; the brain starts it.
        if name == "ask_agent", useGPT {
            if let domain = safety.blockedDomain(in: (args["task"] as? String) ?? "") {   // the brain would refuse it too, after the question
                return ["ok": false, "refused": true, "error": "Talaria: \(domain) is a site the user protected, or a bank, payment, tax or password site: the agent does not go there either. The user handles it themselves."]
            }
            if case .ask(let text, let control, let kind) = Judge.order((args["task"] as? String) ?? ""),
               let no = consent(text, control: control, kind: kind, needsMouse: false, same: { _ in true }) { return no }
            return ["ok": true]
        }
        // Everything below acts on the Mac.
        if dryRun, name != "read" {  // self-test: what would run, nothing done
            let shown = args["label"] as? String ?? "", intent = Consent.declared(args["intent"] as? String ?? ""), under = [(kind: "bouton", name: shown)]
            let needs = Consent.needs(under, waits: !intent.isEmpty || safety.confirmWord(in: shown) != nil, intent: intent)
            if !needs.isEmpty {
                let before = testFront, target = before.controls.first { $0.label == shown }
                let about = args["about"] as? String ?? "", (text, control) = Consent.question(needs, under: under, about: about)
                if let no = consent(text, control: control, kind: needs, needsMouse: false,
                                    same: { Consent.same(target, before: before, now: self.testFront, hand: $0, about: about, kind: needs).yes }) { return no }
            }
            if shown == "Valider", !countdown(shown, generation: started) { return ["ok": false, "cancelled": true] }
            if shown == "Envoyer", let no = consent(L("Je clique sur « %@ » ?", shown), about: L("J'envoie le message"), control: "", kind: "send", kept: true, needsMouse: false, same: { _ in true }) { return no }
            let what = name + ((args["label"] as? String).map { " «\($0)»" } ?? "") + ((args["url"] as? String).map { " \($0)" } ?? "")
                + ((args["name"] as? String).map { " \($0)" } ?? "") + ((args["keys"] as? String).map { " \($0)" } ?? "")
            talk.lock(); done.times.append(Date()); done.actions.append(what); talk.unlock()
            if (args["label"] as? String)?.lowercased() == "introuvable" {
                return ["ok": false, "error": "No control named «introuvable» appeared."]
            }
            let out: [String: Any] = name == "open_app" ? ["ok": true, "opened": ((args["name"] as? String) ?? "").capitalized] : ["ok": true]
            return Self.opens(name) ? out.merging(testOpened) { $1 } : out
        }
        // A plain click on a control known by name may be pressed by its app, the pointer left to the user. Guided mode
        // shows the pointer going there, on purpose.
        let plain = name == "click" && !data.guided && args["_mouse"] == nil && (args["button"] as? String ?? "left") != "right"
            && Int(number(args["clicks"]) ?? 1) == 1 && ((args["modifiers"] as? String) ?? "").isEmpty
        let stops = currentStops
        /// Planned before a stop, or on a screen the user has changed since: not done. An opening only minds a stop.
        func late() -> [String: Any]? {
            if stopRequested { return ["ok": false, "error": "Stopped by the user."] }
            if locked() { return ["ok": false, "error": Self.asleep] }   // since the question, or while it waited for the user
            if currentStops != stops { return ["ok": false, "cancelled": true, "error": "Cancelled before it ran (the user pressed Esc or spoke)."] }
            guard !Self.opens(name), currentGeneration != started else { return nil }
            return ["ok": false, "cancelled": true, "took_over": true, "error": "Not run: the user took over the mouse or keyboard."]
        }
        if let busy = waitForUser(needsMouse: !plain && !Self.opens(name)) ?? late() { return busy }

        // The target: a listed control by number (exact), a control by name (waited for), or x,y.
        var snapped: Snapper.Hit?
        var target: ScreenControl?
        var aim = args["_at"] == nil ? point : nil   // the place the brain chose on the screen it saw
        let label = (args["label"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "", hidden = elements.isHidden(label)
        if ["click", "type_text", "scroll"].contains(name) {
            if hidden, args["element"] != nil {   // covered, and still nothing says which it is: never the one beside
                return ["ok": false, "error": "Not done: no single control is «\(label)». Look at the new list, and give its element number."]
            }
            if let id = number(args["element"]).map({ Int($0) }) {
                guard let control = elements.control(id) else {
                    return ["ok": false, "error": "No control number \(id) in the latest list. Use the new list."]
                }
                guard let meant = ElementMap.meant(control, label, named: elements.sentNamed(label)) else {
                    return ["ok": false, "error": "Not done: number \(id) is «\(control.label)», the opposite of «\(label)», which is not in the list. "
                                                   + "Look at the new screenshot and list of controls."]
                }
                if meant.id != id { Trace.log("NUMÉRO \(id) = « \(control.told) » mais nom « \(meant.told) » : je suis le nom") }
                aim = meant.center
                // Earlier actions of this turn may have moved things: aim where the control is now.
                target = turnActed ? elements.relocate(meant) ?? (elements.covered(meant.label) as? String == meant.label ? meant : nil) : meant
                if target == nil {   // the model cannot tell one account from another: never the one that took its place
                    return ["ok": false, "error": "Not done: number \(id) is not there any more. Look at the new list of controls."]
                }
            } else if point == nil || hidden, !label.isEmpty {
                let patience = min((args["_wait"] as? Double) ?? data.labelWaitSeconds, data.labelWaitSeconds)
                target = elements.wait(for: label, timeout: patience) {
                    self.currentGeneration != started || self.stopRequested
                }
                if target == nil {
                    if let gone = late() { return gone }  // the search was cut short: the name may well be there
                    return ["ok": false, "error": "No control named «\(label)» appeared within \(patience) s. "
                                                   + "Look at the new screenshot and list of controls."]
                }
            }
        }
        if var aimed = target, !["AXMenuItem", "AXMenuBarItem"].contains(aimed.role), name != "scroll" {
            // A window still sliding in (Stage Manager, an app just opened): a click there would hit the desktop and
            // send the app away. Wait for the control to be really under the point.
            let limit = Date().addingTimeInterval(1.5)
            while onDesktop(aimed.center), Date() < limit, currentGeneration == started, !stopRequested {
                usleep(120_000)
                aimed = elements.relocate(aimed) ?? aimed
            }
            if onDesktop(aimed.center) {
                return ["ok": false, "error": "Not clicked: «\(aimed.label)» is not visible where it should be (its window is hidden or moving). Look at the new screenshot."]
            }
            target = aimed
        }
        if let target { point = target.center }
        if name == "scroll", point == nil { point = scrollPoint() }  // "scroll down", nowhere in particular
        // Aim at the control the model named, not just near it.
        if name == "click", target == nil, let aim = point, !label.isEmpty, data.snapRadius > 0 {
            snapped = Snapper.snap(aim, label: label, radius: CGFloat(data.snapRadius * screen.pointsPerFramePixel))
            if let snapped { point = snapped.point }
        }
        // Where a protected window is, and the pictures do not show it: neither read nor touched. Once it is known where the click goes.
        let end = name == "drag" ? number(args["to_x"]).flatMap { x in number(args["to_y"]).map { screen.point(x: x, y: $0) } } : nil
        func blocked(_ reason: String) -> [String: Any] {
            pill.note(reason, seconds: 5)
            return ["ok": false, "blocked": true, "error": reason]
        }
        func offLimits() -> [String: Any]? {
            [point, end].compactMap { $0 }.compactMap(Veil.owner(at:)).first.map { blocked(L("« %@ » est protégé : Talaria n'y touche pas. L'utilisateur le fait lui-même.", $0)) }
        }
        if let no = offLimits() { return no }
        // What only brings an app forward has a surer way: its name. Said once a request, for a second click there is meant.
        if name == "click", target == nil, !pictured, args["button"] as? String != "right", let point, let app = Shelf.app(at: point) {
            pictured = true
            let which = app.isEmpty || safety.protects([app], running: true) ? "an app" : "«\(app)»"
            return ["ok": false, "error": "Not clicked: that is only a picture of \(which), that the Mac keeps at the edge of the screen. Bring the app they want to the "
                + "front with open_app and its exact name. Open now: \(openApps().map(\.0).joined(separator: ", ")). Click there again only for one window among several of the same app."]
        }
        if target?.typed == true { aimsAtTyped = true }
        if name == "click", target == nil, let point {   // in a field, only its title is known not to be what it holds
            let there = Inspector.names(at: point)
            if there.roles.contains(where: { ElementMap.kind($0) == "champ" }), !there.names.contains(where: { $0.name == snapped?.label ?? label }) { aimsAtTyped = true }
        }
        if name == "click", target == nil, snapped == nil, let aim = point, !label.isEmpty {
            let there = Inspector.label(at: aim)
            if Snapper.opposed(label, there) {
                return ["ok": false, "error": "Not clicked: «\(Mask.cover(there).prefix(80))» is there, the opposite of «\(label)». "
                                               + "Look at the new screenshot and list of controls."]
            }
        }

        func pressable() -> AXUIElement? {
            plain && (target != nil || snapped != nil) ? point.flatMap { Inspector.pressable(at: $0) }.flatMap { Inspector.inFront($0) ? $0 : nil } : nil
        }
        var button = pressable()
        /// The mouse is needed after all: once it is free, aim and check again.
        func withMouse() -> [String: Any] { perform(name, args.merging(["_mouse": true]) { $1 }, generation: started) }
        if plain, button == nil, monitor.holds(needsMouse: true) { return withMouse() }

        var sends = false
        let field = target.map { $0.label == ElementMap.unnamed ? "" : $0.label } ?? ""   // where words are typed, by its name
        let written = name == "type_text" ? SafetyGuard.shown((args["text"] as? String) ?? "", in: "\(field) \(label)", at: point) : ""
        let aimed = target.map { ($0.role, $0.label) } ?? snapped.map { ($0.role, $0.label) }
        /// Where a message is written: the field these words go in, else the one that has the keyboard.
        func box() -> (name: String, roles: [String]) {
            if name == "type_text", let target { return (field, [target.role]) }
            if name == "type_text", let point { let under = Inspector.names(at: point); return (under.names.first { $0.kind == "champ" }?.name ?? "", under.roles) }
            return Inspector.focus() ?? ("", [])
        }
        var card: (text: String?, to: [String], addresses: Bool)?   // what the question of a send was read from
        /// The message or who gets it is no longer what was shown.
        func changed() -> Bool {
            guard let card else { return false }
            func other() -> Bool { card.text != nil && message() != card.text || !card.to.isEmpty && elements.addressed() != card.to }
            guard other() else { return false }
            usleep(200_000)   // a window slow to answer may have been read halfway
            return other()
        }
        // For a question to the user: what is in front when it is asked, and whether that is still there after the yes.
        var before: Front?
        func front() -> Front {
            var front = elements.front(at: point)
            front.under = point.map { Inspector.names(at: $0).names } ?? []
            return front
        }
        var known: ScreenControl?  // the target, its name whole
        var named = ""   // who the question of a send says gets it
        var agreed = false, agreedTo = "", answered = Set<String>(), handMeanwhile = Consent.Hand.away
        /// The app in front, its window and what has the keyboard, as far as they can be read. A terminal's title is written by its programs.
        func place() -> (app: [String], title: String, focus: (name: String, roles: [String])?) {
            let here = safety.here
            return (here.app, Judge.place(here.app) == .terminal ? "" : Consent.talk(here.title), Inspector.focus())
        }
        var was = (app: [String](), title: "", focus: Optional<(name: String, roles: [String])>.none), under: [Consent.Named] = []
        /// They are those of `was`.
        func stands() -> Bool {
            let now = place()
            guard now.app == was.app, was.title.isEmpty || now.title.isEmpty || now.title == was.title else { return false }
            guard let then = was.focus, let focus = now.focus else { return true }
            return Consent.still(focus.name) == Consent.still(then.name) && focus.roles.first == then.roles.first
        }
        /// A send: the same message, for the same people, from the same place. A hand that used the Mac meanwhile changes nothing to
        /// that, unless nobody could read the message.
        func stays(_ hand: Consent.Hand) -> Bool {
            guard stands(), card?.text != nil ? !changed() : hand != .used && !changed() && unsent() == nil else { return false }
            guard let at = point else { return true }
            guard let aimed = target else { return Inspector.names(at: at).names.elementsEqual(under, by: ==) }
            guard let there = elements.relocate(aimed) else { return false }
            (target, point) = (there, there.center)
            return true
        }
        func same(_ hand: Consent.Hand) -> Bool {
            handMeanwhile = hand
            if agreedTo == "send" { return stays(hand) }
            guard let before, safety.frontIsProtected() == nil else { return false }
            let now = front()
            var hand = hand, about = (args["about"] as? String) ?? ""
            if name == "drag" {
                let taken = before.taken(from: point)
                guard taken == now.taken(from: point) else { return false }
                about = taken.name   // what they say yes to, whatever the model calls it
            } else if known == nil, let point {   // a bare point: what was scrolled, or sorted again, is not under it any more
                if hand == .scrolled { hand = .used }
                if Consent.shifted(before.controls, now.controls, at: point.y) { return false }
            }
            let (yes, control) = Consent.same(known, before: before, now: now, hand: hand, about: about, kind: agreedTo)
            if yes, let control { target = control; point = control.center }
            return yes
        }

        /// The text typed is not found in what has the keyboard: a window may have come meanwhile, that Return would answer.
        func meets() -> [String: Any]? {
            elements.outdate()
            (before, known, point, was) = (nil, nil, nil, place())
            switch safety.check(tool: "press_keys", args: ["keys": "return"], at: nil, front: { before = before ?? front(); return before! }, page: { self.elements.known(within: 1) }) {
            case .block(let reason): return blocked(reason)
            case .ask(let text, let control, let kind) where !answered.contains(kind):
                agreedTo = kind
                return consent(text, control: control, kind: kind, needsMouse: false, same: same) ?? late()
            default: return nil
            }
        }

        defer { if Self.changes(name, args) { elements.outdate() } }
        if name == "press_keys", SafetyGuard.normalizedCombo((args["keys"] as? String) ?? "") == "delete", safety.here.app.contains("Finder"), !Inspector.writes() {
            return ["ok": false, "error": "Not pressed: Delete alone does nothing in the Finder. cmd+delete puts what is selected in the bin."]
        }
        if name == "type_text", args["paste"] as? Bool != true, safety.pressesAfterTab((args["text"] as? String) ?? "", submit: args["submit"] as? Bool == true) {
            return ["ok": false, "error": "Nothing was typed: after Tab the keyboard may be on a button, that a blank or Return presses. Give the field by its number, or press that button by itself."]
        }
        let own = shown(name, args, at: point, to: end, aimed: aimed) { late() != nil }
        var rails = safety.check(tool: name, args: own.judged ? args.merging(["intent": "none"]) { $1 } : args, at: point, aimed: aimed, target: target, to: end,
                                 front: { before = before ?? front(); return before! }, page: { self.elements.known(within: 1) },
                                 glance: { point.flatMap(Inspector.windowOver) == nil ? self.elements.known() : front() }, typed: {
            self.draft.map { .init(field: $0.field, leaves: $0.leaves) } ?? self.message().map { _ in .init(field: Inspector.focus()?.name ?? "", theirs: true) }
        })
        if own.whole, case .ask(_, _, "send") = rails { rails = .allow }
        switch rails { case .confirm, .ask: sends = true; default: break }
        if case .ask = own.verdict { before = before ?? front() }   // what they say yes to
        if name == "type_text", args["submit"] as? Bool == true, case .ask(_, _, "send") = rails {
            // The words first: their question comes when they are there to be read, at the Return that sends them.
            let put = perform(name, args.merging(["submit": false, "intent": "none", "_sends": true]) { $1 }, generation: started)
            guard (put["ok"] as? Bool) == true else { return put }
            if let gone = late() { return gone }
            let intent = SafetyGuard.intent(args), rest = args.filter { ["to", "about", "_mark"].contains($0.key) }
            return put.merging(perform("press_keys", rest.merging(["keys": "return", "intent": SafetyGuard.goes(intent) ? intent : "send"]) { $1 }, generation: started)) { $1 }
        }
        var verdict = own.verdict.over(rails)
        switch verdict {
        case .confirm, .ask: if sends, name != "type_text", let wait = unsent() { return wait }   // the text it goes with is not there
        default: break
        }
        var leaves = false, about: String?, textStays = false
        if case .ask(let said, _, "send") = rails {
            leaves = true
            (was, under) = (place(), point.map { Inspector.names(at: $0).names } ?? [])
            // Return and space press the button that has the keyboard; ⌘↩ does not.
            let pushed = name == "press_keys" && ["return", "space", "shift+space"].contains(SafetyGuard.normalizedCombo((args["keys"] as? String) ?? ""))
                ? was.focus.map { [(ElementMap.kind($0.roles.first ?? ""), $0.name)] }?.filter { ["bouton", "lien", "menu", "case", "onglet"].contains($0.0) } ?? [] : []
            let pressed: [Consent.Named] = under + (target.map { [(ElementMap.kind($0.role), $0.label)] } ?? []) + pushed
            let buttons = pressed.filter { !$0.name.isEmpty && $0.name != ElementMap.unnamed && $0.kind != "champ" }, intent = SafetyGuard.intent(args)
            if Consent.amounts(said).isEmpty {   // a sum stays in sight
                let app = Inspector.frontApp()?.localizedName ?? "", words = draft ?? Wrote()   // what was typed earlier speaks only for the window it was typed in
                let keyboard = was.focus ?? ("", []), role = keyboard.roles.first ?? "", writing = ElementMap.kind(role) == "champ" && !SafetyGuard.aside(role, keyboard.name)
                let place = safety.conversation(in: writing && !keyboard.name.isEmpty ? keyboard : words.field.isEmpty ? ("", keyboard.roles) : (words.field, ["AXTextArea"]))
                // The field shows all of it, not only the words typed last.
                let now = message(), to = place.addresses ? elements.addressed() : [], text = words.text == "••••" ? words.text : now ?? words.text
                let publish = intent == "publish" || intent == "none" && Consent.goes(buttons) == "publish"
                let plain = buttons.isEmpty || buttons.contains { ["envoyer", "send", "enviar", "senden"].contains(fold($0.name).prefix { $0.isLetter }) }
                (card, textStays) = ((now, to, place.addresses), !text.isEmpty)
                let question = SafetyGuard.card(text, to: (args["to"] as? String) ?? "", title: place.title, app: app, field: place.field, addressed: to, publish: publish,
                                                otherwise: publish || !plain ? said : nil)
                (rails, named) = (.ask(question.question, control: question.control, kind: "send"), question.to)
            }
            // A yes repeats neither the message nor who gets it: « Oui, mardi » corrects them.
            about = "\(said) \(L("J'envoie le message"))"
            verdict = own.verdict.over(rails)
        }
        if sends, alone, approvals != "off", case .confirm = verdict {   // nobody would see those seconds go by
            before = before ?? front()
            verdict = asks(name, args, target?.label ?? snapped?.label ?? label)
        }
        switch verdict {
        case .block(let reason):
            return blocked(reason)
        case .confirm(let said):
            // Hermes's own approval mode decides: "off" (yolo) asks nothing, as Hermes would not. The refusals above
            // (password apps, bank and tax sites, card numbers) hold whatever the mode.
            if approvals == "off" {
                Trace.log("SANS CONFIRMATION (validations Hermes coupées) : \(Trace.size(said))")
            } else if plain, monitor.holds(needsMouse: true) {
                return withMouse()  // moving the mouse cancels a countdown: it starts once the user is still, and can see it
            } else {
                was = place()
                guard countdown(said, generation: started, hands: !Self.opens(name), moves: sends) else {
                    if currentStops == stops, let gone = late() { return gone }   // their hand, not a no
                    return ["ok": false, "cancelled": true, "error": "The user cancelled this action (Esc). Do not retry it unless they ask."]
                }
                if sends, name != "type_text", let wait = unsent() { return wait }  // another field took the keyboard during those seconds
                if !Self.opens(name), !stands() { return ["ok": false, "error": "Not done: what is in front changed during the countdown. Look at the new screenshot."] }
            }
        case .ask:
            // A command, and the window in front that it would answer: a yes to one says nothing of the other.
            var questions = [verdict]
            if case .ask = own.verdict, case .ask = rails { questions.append(rails) }
            let names = questions.contains { if case .ask(_, _, let kind) = $0 { return !["", "send"].contains(kind) } else { return false } }
            if name == "click", names, let before {
                let (yes, control) = Consent.meant(target, from: aim, in: elements.asSent, now: before, about: (args["about"] as? String) ?? "")
                guard yes else {
                    return ["ok": false, "error": "Not done: things have moved since you looked, or several are called «\(target?.label ?? label)». "
                                                   + "Give its number, or its place, from the new list."]
                }
                if let control { target = control; point = control.center }
            }
            known = target.flatMap { aimed in
                before?.controls.first { $0.role == aimed.role && $0.label.hasPrefix(aimed.label) && hypot($0.center.x - aimed.center.x, $0.center.y - aimed.center.y) < 8 }
            }
            for case .ask(let text, let control, let kind) in questions {
                agreedTo = kind
                answered.insert(kind)
                // An address opens whatever is in front.
                if let no = consent(text, about: kind == "send" ? about : nil, to: kind == "send" ? named : "", control: control, kind: kind, kept: kind == "send" && textStays, needsMouse: !plain && !Self.opens(name), same: { Self.opens(name) || same($0) }) { return no }
            }
            if name == "drag", safety.bin(from: point, to: end, in: elements.known()) == nil { return Self.moved() }  // the yes was for the bin
            agreed = true
            button = pressable()
            if name == "click" { pill.letThrough(true) }
        case .hold(let button):
            let returns = name == "type_text" ? args["submit"] as? Bool == true : Judge.endsLine((args["keys"] as? String) ?? "")
            let why = "\(returns ? "Return" : "Space") was not pressed: on this page it could be \(button.isEmpty ? "the button that pays" : "“\(Consent.short(button))”, which pays"). "
                + "\(returns ? "Nothing was sent; what was typed is there" : "Nothing was typed"). Look at the page and click the button you mean."
            guard name == "type_text", returns else { return ["ok": false, "error": why] }
            let out = perform(name, args.merging(["submit": false, "intent": "none"].merging(SafetyGuard.goes(SafetyGuard.intent(args)) ? ["_sends": true] : [:]) { $1 }) { $1 }, generation: started)
            return (out["ok"] as? Bool) == true ? out.merging(["ok": false, "error": why]) { $1 } : out
        case .end(let text):
            return ["ok": false, "ended": text, "error": "Not done. Do not retry it."]
        case .allow:
            break
        }
        if let gone = late() { return gone }
        if verdict.shows, let no = offLimits() ?? safety.refuses(name, args).map(blocked) { return no }   // it may have come up, or been protected, meanwhile
        if let copied = own.copied, own.verdict.shows, actuator.board.string(forType: .string) ?? "" != copied { return Self.moved() }
        if leaves, name != "type_text" { wrote = Wrote() }
        if sends || Self.leaves(name, args) { leaveField() }
        let kept = lines
        if let after = own.lines { lines = after }
        if name == "press_keys" {
            let combo = SafetyGuard.normalizedCombo((args["keys"] as? String) ?? "")
            launching = ["cmd+space", "alt+space"].contains(combo) || launching && !["return", "escape"].contains(combo)
        } else if ["click", "drag", "open_app", "open_url"].contains(name) || name == "type_text" && args["submit"] as? Bool == true {
            launching = false
        }

        switch name {
        case "click":
            guard let point else { return ["ok": false, "error": "x and y are required."] }
            if target == nil, snapped == nil { settleIfJustOpened() }  // x,y: nothing to wait for by name
            let count = Int(number(args["clicks"]) ?? 1)
            overlay.click(point, after: button == nil ? actuator.glide(to: point) : 0)
            let (held, heldError) = Actuator.clickFlags((args["modifiers"] as? String) ?? "")
            if let heldError { return ["ok": false, "error": heldError] }
            let right = (args["button"] as? String) == "right"
            // A box, a switch or a choice: its state is read before and after, so "done" rests on what changed.
            let before = right || count != 1 || !held.isEmpty ? nil : Inspector.toggle(at: point)
            let press = button.map { Inspector.press($0) } ?? .refused
            if button != nil, press == .refused {  // it may have gone: never a blind click where it was
                guard agreed else { lines = kept; return withMouse() }
                if let gone = waitForUser(needsMouse: true) ?? late() { return gone }  // the yes was for this step: not asked again
                if !same(handMeanwhile) { return Self.moved() }
            }
            if press != .refused {
                Trace.log("SANS SOURIS : « \(aimsAtTyped ? ElementMap.unnamed : target?.label ?? snapped?.label ?? "?") »" + (press == .unsure ? " (sans réponse sûre)" : ""))
            } else if !actuator.click(at: point, right: right, count: count, flags: held,
                                      proceed: { late() == nil }) {
                return late() ?? ["ok": false, "error": "Stopped by the user."]  // stopped while the pointer was on its way
            }
            // Not sure it was pressed: the brain looks at the screen before saying it was.
            var state: [String: Any] = press == .unsure
                ? ["unchanged": true, "note": "Pressed, but its app did not confirm it: check on the screen before pressing it again."] : [:]
            if let before {
                var after = Inspector.toggle(at: point)
                let limit = Date().addingTimeInterval(0.5)
                while after?.on == before.on, Date() < limit, !stopRequested {
                    usleep(50_000)
                    after = Inspector.toggle(at: point)
                }
                if let after, after.on != before.on {
                    state = ["state": after.on ? "on" : "off"]
                } else if before.role == "AXRadioButton", before.on {
                    state = ["state": "on", "already": true]  // the choice was already the one asked for
                } else if after == nil {
                    // Gone with the click (a menu or a popover that closes): nothing to read, nothing claimed.
                    state = ["note": "The control is gone after the click: its state could not be read."]
                } else {
                    state = ["unchanged": true, "note": "Clicked, but its state did not change."]
                    Trace.log("INCHANGÉ : « \(aimsAtTyped ? ElementMap.unnamed : target?.label ?? snapped?.label ?? "?") » (\(before.role)) n'a pas changé d'état")
                }
            }
            if press == .unsure, state["state"] == nil { state["unchanged"] = true }  // nothing seen that proves it
            if let target {
                return ["ok": true, "clicked": target.label].merging(state) { $1 }
            }
            if let snapped {
                return ["ok": true, "clicked": snapped.label].merging(state) { $1 }
            }
            // Not found by name: say what was really under the cursor so the model can correct itself.
            let under = Inspector.label(at: point)
            return under.isEmpty ? ["ok": true] : ["ok": true, "under_cursor": String(Mask.cover(under).prefix(80))]
        case "type_text":
            let text = (args["text"] as? String) ?? ""
            typedThisPlan.append(text)
            let into = box()
            let message = !SafetyGuard.aside(into.roles.first ?? "", into.name)
            if message {   // to be sent: the model says so, or the field does
                let leaves = args["_sends"] != nil || SafetyGuard.goes(SafetyGuard.intent(args)) || !Consent.goes([("bouton", into.name)]).isEmpty || draft?.leaves == true
                wrote = Wrote(app: Inspector.frontApp()?.localizedName ?? "", text: written, field: into.name, leaves: leaves)
            }
            if point == nil { settleIfJustOpened() }
            let app = Inspector.frontApp()
            // A field given by number or name: click into it first.
            if let field = point {
                overlay.click(field, after: actuator.glide(to: field))
                guard actuator.click(at: field, proceed: { agreed ? late() == nil : !self.stopRequested }) else {
                    return late() ?? ["ok": false, "error": "Stopped by the user."]
                }
                usleep(120_000)
                if let app, let now = Inspector.frontApp(), now.processIdentifier != app.processIdentifier,
                   ["com.apple.finder", "com.apple.WindowManager", "com.apple.dock"].contains(now.bundleIdentifier ?? "") {
                    return ["ok": false, "error": "Nothing typed: the click left \(app.localizedName ?? "the app"). Open it again first."]
                }
                if safety.here.app != own.app {   // that window was behind another app's: judged again, for what has the keyboard now
                    lines = kept
                    return perform(name, args.filter { !["x", "y", "_at", "element", "label"].contains($0.key) }, generation: started)
                }
            }
            if message { wrote.window = windowName }   // before the words: another conversation may come in front meanwhile
            let prior = Inspector.focusedText()
            if let error = actuator.enter(text, keys: text.count <= 80 && !Inspector.textHasFocus(),
                                          pasted: (args["paste"] as? Bool) == true) {  // a table lands in its cells at once
                return ["ok": false, "error": error]
            }
            safety.typed(text)
            // Read back from the field: the text is there, so no new look is needed to check it landed.
            usleep(80_000)
            // A paste shows a little later than keys.
            let seen = landed(text, before: prior, within: text.contains(where: \.isNewline) ? 0.6 : 0)
            if text.contains(where: { !$0.isWhitespace }) { typed = (text, prior, seen) }
            if (args["submit"] as? Bool) == true {
                if agreed, let gone = late() { return gone }
                if sends, let wait = unsent() { return wait }
                if !seen, let no = meets() { return no }
                _ = actuator.press("return")
                typed = nil  // validated in its field: nothing left to send
                wrote = Wrote()
            }
            return ["ok": true, "landed": seen]
        case "press_keys":
            settleIfJustOpened()
            let keys = (args["keys"] as? String) ?? ""
            if Actuator.pastes(keys) {
                actuator.settleClipboard { late() != nil }
                if let gone = late() { return gone }
                let into = Inspector.focus() ?? ("", [])
                if !SafetyGuard.aside(into.roles.first ?? "", into.name) {
                    wrote = Wrote(app: Inspector.frontApp()?.localizedName ?? "", text: SafetyGuard.shown(actuator.board.string(forType: .string) ?? "", in: into.name, at: nil),
                                  field: into.name, window: windowName, leaves: draft?.leaves == true)
                }
            }
            if ["return", "enter"].contains(keys.lowercased()) { wrote = Wrote() }
            if let error = actuator.press(keys) { return ["ok": false, "error": error] }
            return ["ok": true]
        case "scroll":
            guard let point else { return ["ok": false, "error": "x and y are required."] }
            actuator.scroll(at: point, direction: (args["direction"] as? String) ?? "down", amount: Int(number(args["amount"]) ?? 5))
            return ["ok": true]
        case "drag":
            guard let point, let end else {
                return ["ok": false, "error": "x, y, to_x and to_y are required."]
            }
            actuator.drag(from: point, to: end)
            return ["ok": true]
        case "open_app":
            let out = openApp((args["name"] as? String) ?? "", direct: args["_try"] != nil)
            openedHere = openedHere || (out["ok"] as? Bool) == true
            return out
        case "read":
            // What the plan made appear: a control by name, or everything new since the request (or since the
            // app was opened). The brain says the value itself, with no new look at the screen.
            usleep(150_000)   // a display updates a moment after the key that changes it
            if let label = (args["label"] as? String), !label.isEmpty {
                guard let found = elements.wait(for: label, timeout: 1.5, cancelled: { self.stopRequested }) else {
                    return ["ok": false, "error": "No control named «\(label)» to read."]
                }
                let text = ElementMap.text(of: found)
                return ["ok": true, "value": text]
            }
            let (changed, value) = ElementMap.appeared(before: readBaseline ?? elements.sentTexts(), after: elements.texts(),
                                                       typed: typedThisPlan)
            var out: [String: Any] = ["ok": true, "changed": Array(changed.prefix(8))]
            if let value { out["value"] = value } else { out["found"] = false }  // the closing sentence waits for a look
            return out
        case "open_url":
            guard let raw = args["url"] as? String else { return ["ok": false, "error": "url is required."] }
            // A system settings link opens its pane in one move (x-apple.systempreferences:com.apple.Appearance-Settings.extension).
            let settingsLink = raw.lowercased().hasPrefix("x-apple.systempreferences:")
            guard let url = URL(string: raw), settingsLink || ["http", "https"].contains(url.scheme?.lowercased() ?? "") else {
                return ["ok": false, "error": "Only web addresses (http or https) and system settings links (x-apple.systempreferences:) can be opened."]
            }
            if let testOpens { testOpens(raw); return ["ok": true] }
            if settingsLink {
                let settingsApp = NSWorkspace.shared.urlForApplication(toOpen: url)
                launch(url)
                guard let settingsApp else { return ["ok": true, "opened": raw] }
                return opened(["ok": true, "opened": raw], seen: waitInFront(settingsApp, seconds: 3, still: false) && windowFrame != nil)  // its controls are then waited for by label
            }
            // In the browser the user named (« dans Safari »), else the default one; the result says which app took it.
            let before = Inspector.frontApp(), limit = Date().addingTimeInterval(3)
            var browser = NSWorkspace.shared.urlForApplication(toOpen: url)
            if let wanted = (args["app"] as? String)?.trimmingCharacters(in: .whitespaces), !wanted.isEmpty {
                guard let found = AppFinder.find(wanted).0 else {
                    return ["ok": false, "error": "No app named \(wanted) was found to open this address."]
                }
                if safety.protects([wanted, found.name, Bundle(url: found.url)?.bundleIdentifier ?? ""]) {
                    return ["ok": false, "refused": true, "error": L("« %@ » est protégé : Talaria ne l'ouvre pas.", found.name)]
                }
                browser = found.url
                let how = NSWorkspace.OpenConfiguration()
                how.activates = true
                DispatchQueue.main.sync { NSWorkspace.shared.open([url], withApplicationAt: found.url, configuration: how) }
            } else {
                launch(url)
            }
            let seen = waitOpened(browser, before: before, seconds: 3)
            if args["_try"] != nil {   // a known site, without the model: open once the page there is its own, 3 s at most in all
                let stops = currentStops
                func there() -> Bool { Self.sameSite(testMac.map { $0.page() } ?? Inspector.frontApp().flatMap { Inspector.page(of: $0).address }, url) }
                var shown = there()
                while !shown, Date() < limit, !stopRequested, currentStops == stops { usleep(100_000); shown = there() }
                return opened(["ok": true], seen: seen && shown)
            }
            // The page loads after the browser is in front: wait for it to change and settle, so the next look (or
            // the next step) sees the page, not a blank one; a screen that does not move at all is ready already.
            let started = currentGeneration
            _ = screen.waitForChange(maxWait: 3, quietAfter: 1.0) { self.currentGeneration != started || self.stopRequested }
            let name = Inspector.frontApp()?.localizedName
                ?? browser.map { FileManager.default.displayName(atPath: $0.path).replacingOccurrences(of: ".app", with: "") }
            return opened(name.map { ["ok": true, "in": $0] } ?? ["ok": true], seen: seen)
        default:
            return ["ok": false, "error": "Unknown tool \(name)."]
        }
    }

    /// The user is using the mouse or keyboard: wait for them to pause (they keep control).
    private func waitForUser(needsMouse: Bool) -> [String: Any]? {
        guard monitor.holds(needsMouse: needsMouse) else { return nil }
        if aims { pill.letThrough(false) }   // the hand is theirs: what they click here is for the capsule
        defer { if aims { pill.letThrough(true) } }
        if !userTookOver {
            userTookOver = true
            // Not to the brain: it has nothing to do about it, and would take one more look, without a picture.
            if !useGPT { live.sendNote("[Talaria] The user took control of the mouse or keyboard. Wait; you can go on once they stop.") }
            pill.setState(L("Tu as la main. Je reprends quand tu t'arrêtes."), paused: true)
        }
        let deadline = Date().addingTimeInterval(15)
        while monitor.holds(needsMouse: needsMouse) && Date() < deadline && !stopRequested { usleep(100_000) }
        userTookOver = false
        Activity.main { $0.takenBack = false }
        if monitor.holds(needsMouse: needsMouse) {
            return ["ok": false, "error": "The user is still using the computer. Ask them before going on."]
        }
        pill.setState(L("À l'écoute"))
        return nil
    }

    /// Words said while something is about to be done, waits for a yes, or just got it. A refusal stops it at once, before the
    /// voice makes anything of it. Over a countdown, any others but a yes hold it: they may correct what is about to be done.
    private func saidOverCountdown(_ delta: String) {
        lock.lock(); let counting = countingDown; lock.unlock()
        talk.lock()
        let open = question.map { $0.answer == nil } ?? false
        guard counting || open || agreedWords != nil else { talk.unlock(); return }
        let now = Date()
        if open, question!.behind, !counting { saidToBehind(delta, at: now); return talk.unlock() }
        countdownWords += delta
        if !counting, !open { agreedWords! += delta; lastCorrection = agreedWords! }
        let words = counting || open ? countdownWords : agreedWords!
        let refused = FastPath.isRefusal(words)
        if !refused, !counting, !open, FastPath.corrects(words) {  // « oui… mais seulement ceux de juin »: too late to change it, not to stop it
            DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.6) { self.corrected(words) }
        }
        if refused {
            refusedAt = now
            refusedSend = question?.kept ?? false
            question?.answer = false
        } else if open {
            countdownHeld = now
            heard(delta, at: now)
        } else if counting, FastPath.isYes(words, to: countdownText) {  // it goes on, and those words are no request
            countdownHeld = .distantPast
            utterance = ""; lateWords = ""
            acknowledgedAt = now; agreedAt = now; (agreedKind, agreedTo) = ("", "")
        } else if !FastPath.isAcknowledgement(words) {
            countdownHeld = now
        }
        talk.unlock()
        guard refused else { return }
        Trace.log("REFUSÉ : \(Trace.size(words))")
        cancelAll()
        cancelTask(say: nil)
    }

    /// Nothing came after those words, that change what they have just said yes to: it stops.
    private func corrected(_ words: String) {
        talk.lock()
        let last = lastCorrection == words
        if last { refusedAt = Date(); lastCorrection = "" }
        talk.unlock()
        guard last else { return }
        Trace.log("CORRIGÉ juste après un oui : \(Trace.size(words))")
        cancelAll()
        cancelTask(say: nil)
    }

    // MARK: A send, a payment, a deletion or an access waits for a yes

    /// These words are the yes that the question on screen waits for.
    func agrees(_ words: String) -> Bool {
        talk.lock(); defer { talk.unlock() }
        return question.map { $0.answer == nil && FastPath.isYes(words, to: $0.about, kind: $0.kind, naming: $0.to) } ?? false
    }

    private var asking: Bool { talk.lock(); defer { talk.unlock() }; return question.map { $0.answer == nil } ?? false }

    /// Self-test: seconds a question waits.
    var testAskSeconds = 60

    private static func moved() -> [String: Any] {
        ["ok": false, "ended": L("Quelque chose a changé entre-temps, alors je n'ai rien fait. Je recommence ?"),
         "error": "Not done: the screen changed before the user's yes. Do not retry it."]
    }

    /// A send was turned down.
    private static var nothingLeft: String { L("Ce message n'est pas parti : ton texte est toujours là.") }

    /// What Gemini has to say word for word, on Talaria's behalf.
    static func exactly(_ text: String) -> String { "(Talaria, not the user) Say exactly this, nothing else: \(Mask.cover(text))" }

    /// Asks for one step, then makes sure that what the user said yes to is still there (`same`, told what their hand did
    /// meanwhile). Nil when the step may be done, else why it is not. `kept`: with no yes, a text stays where it was typed.
    private func consent(_ text: String, about: String? = nil, to: String = "", control: String, kind: String, kept: Bool = false, needsMouse: Bool, same: (Consent.Hand) -> Bool) -> [String: Any]? {
        let stops = currentStops
        func stopped() -> Bool { currentStops != stops || stopRequested }
        let cancelled: [String: Any] = ["ok": false, "cancelled": true, "error": "The user cancelled this action. Do not retry it unless they ask."]
        let (yes, hand) = testShown.map { ($0(true, text + (control.isEmpty ? "" : " — " + control), kind), .away) } ?? put(text, about: about ?? text, to: to, control: control, kind: kind, kept: kept, stopped: stopped)
        if stopped() {
            pill.note(kept ? Self.nothingLeft : L("Annulé"), seconds: kept ? 4 : 2)
            return cancelled
        }
        guard yes else {
            Trace.log("SANS RÉPONSE : \(Trace.size(text))")
            return ["ok": false, "ended": kept ? L("Sans réponse de ta part, ce message n'est pas parti : ton texte est toujours là.") : L("Je n'ai pas eu ton accord, alors je ne l'ai pas fait. Tu veux toujours que je le fasse ?"),
                    "error": "Not done: it needed the user's yes. Do not retry it."]
        }
        Trace.log("ACCORD : \(Trace.size(text))")
        if !dryRun {
            pill.releaseKeys()
            // The hand that said it leaves the mouse or the keys first.
            let limit = Date().addingTimeInterval(15)
            while monitor.holds(needsMouse: needsMouse), Date() < limit, !stopped() { usleep(100_000) }
        }
        let limit = Date().addingTimeInterval(1.5)  // a window may need a moment to be itself again
        repeat {
            usleep(100_000)
            if stopped() { return cancelled }
            if same(hand) { return nil }
            usleep(200_000)
        } while Date() < limit
        Trace.log("CHANGÉ depuis la question : rien n'est fait")
        return Self.moved()
    }

    /// What came of a question of what is done behind. `silence`: no answer; `left`: they went on to something else; `closed`: with
    /// the conversation; `amended`: « oui, mais… »; `takenBack`: a no just after the yes.
    enum Told: Equatable { case yes, no, silence, left, closed, amended(String), takenBack }

    /// Whether this conversation can ask for a yes to what is done behind. Nil: none is open, or its voice is Gemini, which hears by
    /// itself and cannot be asked to wait. False: not now, something runs, is being said, or waits for their answer. Main thread.
    func canAsk() -> Bool? {
        guard phase != .idle, !quiet, useGPT else { return nil }
        if engine == "turns", turns.begun { return false }   // the question would throw away what they are saying
        lock.lock(); let counting = countingDown; lock.unlock()
        let now = Date(), shared = Activity.shared
        talk.lock(); defer { talk.unlock() }
        guard phase == .live, !helloDue || written || now.timeIntervalSince(startedAt) > 6, !counting, question == nil, activeTask == nil, !toolsRunning, !shared.busy, shared.countdown == nil, shared.choices.isEmpty,
              now.timeIntervalSince(voiceUntil) > 1.5, now.timeIntervalSince(lastUserWords) > 1.5 else { return false }
        // What answers them is heard a moment after it is ready, or read: a « d'accord » would be for that.
        let due = max(saidAt, lastUserWords, lastOutcome.at)
        if due > voiceUntil, now.timeIntervalSince(due) < 5 { return false }
        let own = voiceAsked > max(lastUserWords, movedOn) && now.timeIntervalSince(voiceAsked) < 20
        return !own && !(justAsked() && lastOutcome.at > movedOn && lastOutcome.text != Self.unheard)
    }

    /// It asks for it itself, as one of its own questions: one at a time, so that a yes is never for another one. Read aloud without
    /// saying what it is about: somebody may be there.
    func askBehind(_ text: String, kind: String, _ tell: @escaping (Told) -> Void) {
        let began = Date(), stops = currentStops
        DispatchQueue.global(qos: .userInitiated).async {
            func closed() -> Bool { self.stopRequested || self.phase != .live }
            func stopped() -> Bool { self.currentStops != stops || closed() }
            self.talk.lock(); self.amended = nil; let free = self.question == nil && self.activeTask == nil; self.talk.unlock()
            let yes = free && self.put(text, about: "", to: "", control: "", kind: kind, kept: false, behind: true, stopped: stopped).yes
            self.talk.lock()
            self.movedOn = Date()  // what the voice read was this question, not one of its own
            let refused = self.refusedAt >= began, number = self.agreedNumber, otherwise = self.amended
            self.talk.unlock()
            if yes || refused && !self.pill.writing { self.pill.releaseKeys() }  // a click on its button gave the capsule the keyboard
            let told: Told = yes ? .yes : otherwise.map { .amended($0) } ?? (refused ? .no : closed() ? .closed : stopped() || !free ? .left : .silence)
            Trace.log("DERRIÈRE la conversation demande : \(otherwise == nil ? "\(told)" : "oui, mais autrement")")
            DispatchQueue.main.async { tell(told) }
            guard yes else { return }
            // « Oui… non, attends »: for a moment still, or until something else is asked, which a no is for.
            let limit = Date().addingTimeInterval(3)
            var back = false, other = false
            while !back, !other, Date() < limit, !closed() {
                usleep(100_000)
                self.talk.lock(); (back, other) = (self.agreedNumber == number && self.refusedAt > self.agreedAt, self.questionCount != number); self.talk.unlock()
            }
            self.talk.lock(); if self.agreedNumber == number { self.agreedWords = nil }; self.talk.unlock()
            if back, !other { DispatchQueue.main.async { tell(.takenBack) } }
        }
    }

    /// « Oui, mais seulement ceux de juin »: it is asked again, that way.
    private func amend(_ number: Int, _ words: String) {
        talk.lock()
        let mine = question.map { $0.number == number && $0.behind && $0.answer == nil } ?? false
        if mine { question!.answer = false; amended = Activity.tidy(words); utterance = ""; acknowledgedAt = Date() }
        talk.unlock()
        if mine { cancelAll() }
    }

    /// Something else is asked for, or what it was about is over: it goes.
    func leaveBehind() {
        talk.lock()
        let mine = question.map { $0.behind && $0.answer == nil } ?? false
        if mine { question!.answer = false }
        talk.unlock()
        if mine { cancelAll() }
    }

    /// A yes said with the key held, to a question of what is done behind that waits here.
    func agreeBehind() -> Bool {
        talk.lock(); let open = question; talk.unlock()
        guard let open, open.behind, open.answer == nil, Date().timeIntervalSince(open.since) > 0.5 else { return false }
        agree(open.number)
        return true
    }

    /// Words said over it (under talk). Nothing runs before a yes, so they are judged whole, once settled: « oui… mais pas ceux de mai ».
    private func saidToBehind(_ delta: String, at now: Date) {
        countdownHeld = now  // its minute waits for them
        let since = now.timeIntervalSince(question!.wordsAt)
        if since > 4, since > 8 || FastPath.reply(question!.words, kind: question!.kind) != .more { question!.words = "" }  // « attends » was long ago
        if since > 1 { question!.early = now < question!.opensAt || pill.unseen ? now : nil }
        question!.words += (since > 0.6 ? " " : "") + delta  // after a pause, another word
        question!.wordsAt = now
        question!.mark += 1
        let number = question!.number, mark = question!.mark
        DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.6) { self.judgeBehind(number, mark) }
    }

    private func judgeBehind(_ number: Int, _ mark: Int) {
        talk.lock()
        guard phase == .live, let open = question, open.number == number, open.mark == mark, open.answer == nil else { return talk.unlock() }
        let heard = FastPath.reply(open.words, kind: open.kind)
        let said = heard == .yes && FastPath.hangs(open.words) ? .unclear : heard  // « tu peux… me dire ce que c'est ? »
        let known = Set(Snapper.normalize(open.reads + " " + open.voiced).split(separator: " "))
        let own = Date() < voiceUntil.addingTimeInterval(1.5) && Snapper.normalize(open.words).split(separator: " ").allSatisfy(known.contains)  // the voice, heard by the microphone
        // « Oui, sans ton agent »: neither. A send corrected so is another request.
        let unclear = !own && (said == .unclear || said == .other && open.kind != "send" && !Activity.isQuestion(open.words) && FastPath.opensWithYes(open.words))
        if said == .no || said == .other && !own && !unclear {
            if said == .no { refusedAt = Date() }
            question!.answer = false
            endpointTicket += 1
            let ticket = endpointTicket
            talk.unlock()
            Trace.log("\(said == .no ? "REFUSÉ" : "AUTRE CHOSE pendant la question") : \(Trace.size(open.words))")
            cancelAll()
            cancelTask(say: nil)
            DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.15) { self.endpoint(ticket) }
            return
        }
        if said == .waits { question!.waited = open.words.count } else if said != .more { question!.words = "" }  // those two go on with what comes next
        (utterance, acknowledgedAt) = ("", Date())
        talk.unlock()
        if said == .otherwise {  // without the « attends » said before
            let last = String(open.words.dropFirst(open.waited))
            return amend(number, FastPath.reply(last, kind: open.kind) == .otherwise ? last : open.words)
        }
        if said == .yes, open.early == nil, !FastPath.holdsYes(open.voiced) { return agree(number) }
        // A yes that came too early, that the voice may have said itself, or that is not a clear one: it is asked again, for them to know.
        if said == .yes || unclear && !FastPath.isHum(open.words) { askAgain(number, mark) }
    }

    /// Unless the voice has just asked, or they speak.
    private func askAgain(_ number: Int, _ mark: Int) {
        let asked = Date()
        func ask() {
            DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.3) {
                self.talk.lock(); let open = self.question, speaking = Date() < self.voiceUntil; self.talk.unlock()
                guard let open, open.number == number, open.mark == mark, open.answer == nil, open.readAt.map({ $0 < asked }) ?? true else { return }
                if speaking || Date().timeIntervalSince(asked) < 1.5 { ask() } else { self.read(number) }
            }
        }
        ask()
    }

    /// The question in the capsule, with its two buttons, and read aloud. A minute without an answer is a no.
    private func put(_ text: String, about: String, to: String, control: String, kind: String, kept: Bool, behind: Bool = false, stopped: () -> Bool) -> (yes: Bool, hand: Consent.Hand) {
        talk.lock()
        questionCount += 1
        let number = questionCount
        question = Question(number: number, text: text, about: about, kind: kind, to: to, kept: kept, behind: behind)
        question!.opensAt = Date().addingTimeInterval(written ? 1 : 6)
        countdownWords = ""; countdownHeld = .distantPast
        talk.unlock()
        defer {
            talk.lock(); let mine = question?.number == number; if mine { question = nil }; talk.unlock()
            if mine { pill.countdown(nil) }
        }
        Trace.log("QUESTION : \(Trace.size(text))" + (control.isEmpty ? "" : " (\(Trace.size(control)))"))
        var tenths = 0
        pill.countdown(text, left: testAskSeconds, total: testAskSeconds, asking: (number, control))
        read(number)
        var hidden = false
        while tenths < testAskSeconds * 10 {
            usleep(100_000)
            talk.lock()
            let mine = question?.number == number, answer = question?.answer, hand = question?.hand ?? .used
            // One turn after another, they cannot answer while it is read.
            let held = Date().timeIntervalSince(countdownHeld) < 1.5 || engine == "turns" && Date().timeIntervalSince(voiceUntil) < 0.3
            talk.unlock()
            if stopped() || !mine { break }  // another one took its place: its yes is not for this one
            if answer == true { return (true, hand) }
            if hidden, !pill.unseen { again(number) }
            hidden = pill.unseen
            if held || answer == false || pill.unseen { continue }  // turned down: its stop is on its way
            tenths += 1
            if tenths % 10 == 0 { pill.countdown(text, left: testAskSeconds - tenths / 10, total: testAskSeconds, asking: (number, control)) }
        }
        return (false, .away)
    }

    /// Hidden for a while, it is there again: it is read again, and only what is said from now on answers it.
    private func again(_ number: Int) {
        talk.lock()
        if question?.number == number, question?.answer == nil { 
            (question!.asked, question!.words, question!.tooEarly, question!.early, question!.readAt) = (Date(), "", "", nil, nil)
            question!.opensAt = Date().addingTimeInterval(written ? 1 : 6)
        }
        talk.unlock()
        read(number)
    }

    /// The voice reads the question; a neutral one when its own words, or the thing's name, could pass for the user's yes.
    private func read(_ number: Int) {
        guard !quiet, !written else { return }
        talk.lock()
        guard var open = question, open.number == number else { talk.unlock(); return }
        open.reads = open.behind || !open.reads.isEmpty || FastPath.holdsYes(open.text) ? L("Regarde l'écran : je le fais ?") : Mask.cover(open.text)
        open.asked = Date(); open.readAt = nil; open.voiced = ""; open.early = nil; open.tooEarly = ""
        question = open
        talk.unlock()
        let note = "[Talaria] Talaria itself just asked the user a yes/no question and reads the answer. Do not answer it, do not delegate it."
        if useGPT {
            say(open.reads, delegation: nil)
            voice.note(note, delegation: nil)
        } else {
            live.sendNote(note)
            live.sendText(Self.exactly(open.reads))
        }
    }

    /// What the voice says, its own words told apart from the user's.
    private func voiceSaid(_ delta: String) {
        talk.lock()
        if delta.contains("?") { voiceAsked = Date() }
        if var open = question {
            open.voiced += delta
            // It may still be on its last sentence: the reading begins with a word of the question.
            let reads = Set(Snapper.normalize(open.reads).split(separator: " "))
            if open.readAt == nil, !hushed, Snapper.normalize(open.voiced).split(separator: " ").contains(where: { $0.count > 3 && reads.contains($0) }) {
                open.readAt = Date()
                open.opensAt = min(open.opensAt, Date().addingTimeInterval(1))
            }
            question = open
        }
        talk.unlock()
        pill.appendTalaria(delta)
    }

    /// Words said while a question is up (under talk). Those from before it could be heard, or read, answer nothing, nor does the
    /// end of their breath.
    private func heard(_ delta: String, at now: Date) {
        if pill.unseen { return }  // a yes to what they do not see is for something else
        let opens = question!.readAt?.addingTimeInterval(1) ?? question!.asked.addingTimeInterval(quiet || written ? 1 : 1.5)
        if now < opens || question!.early.map({ now.timeIntervalSince($0) < 1 }) ?? false {
            question!.tooEarly += delta
            if question!.early == nil { question!.early = now; askAgain(question!.number, early: now, after: 2.5) }
            return
        }
        question!.tooEarly = ""
        question!.words += delta
        question!.mark += 1
        let number = question!.number, mark = question!.mark
        DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.6) { self.judge(number, mark) }
    }

    /// A whole yes that came too early, and nothing after it: the voice asks again, for the user to know.
    private func askAgain(_ number: Int, early: Date, after delay: Double) {
        DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + delay) {
            self.talk.lock()
            let open = self.question, speaking = Date() < self.voiceUntil
            self.talk.unlock()
            guard let open, open.number == number, open.answer == nil, open.early == early, FastPath.isYes(open.tooEarly, to: open.about, kind: open.kind, naming: open.to) else { return }
            if speaking { self.askAgain(number, early: early, after: 0.3) } else { self.read(number) }
        }
    }

    /// What those words, now settled, say to the question.
    private func judge(_ number: Int, _ mark: Int) {
        talk.lock()
        guard phase == .live, let open = question, open.number == number, open.mark == mark, open.answer == nil else { talk.unlock(); return }
        let words = open.words
        question!.words = ""
        let known = Set(Snapper.normalize(open.reads + " " + open.voiced).split(separator: " "))
        let yes = FastPath.isYes(words, to: open.about, kind: open.kind, naming: open.to)   // « Fais-le » is made of the voice's words
        let own = !yes && Date() < voiceUntil.addingTimeInterval(1.5) && Snapper.normalize(words).split(separator: " ").allSatisfy(known.contains)
        if own || yes || FastPath.leavesQuestion(words, to: open.about, kind: open.kind, naming: open.to) {  // the voice's own words, a yes, or neither a yes nor anything to do
            utterance = ""
            acknowledgedAt = Date()
            talk.unlock()
            if yes {
                if FastPath.holdsYes(open.voiced) { read(number) } else { agree(number) }  // the voice said one itself: whose was it?
                return
            }
            if !own, open.kind == "send", !FastPath.isHum(words) { read(number) }   // « parfait » is not a yes: they may think it left
            if !own, useGPT, !FastPath.isFiller(words) {
                brain.send(["type": "note", "text": "[L'utilisateur a dit pendant la tâche : « \(words.trimmingCharacters(in: .whitespaces)) »]"])
            }
            return
        }
        question!.answer = false
        endpointTicket += 1
        let ticket = endpointTicket
        talk.unlock()
        Trace.log("AUTRE CHOSE pendant la question : \(Trace.size(words))")
        cancelAll()
        guard useGPT else { return }  // Gemini heard them itself
        cancelTask(say: nil)
        DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + 0.15) { self.endpoint(ticket) }
    }

    /// The button: not just after it appeared, meant for what was there before.
    private func clickedYes(_ number: Int) {
        talk.lock(); let early = question.map { Date().timeIntervalSince($0.since) < Pill.settled } ?? true; talk.unlock()
        if !early, !pill.justBack { agree(number) } else { pill.releaseKeys() }   // the click took the keys, for nothing
    }

    private func agree(_ number: Int) {
        talk.lock(); defer { talk.unlock() }
        guard question?.number == number, question?.answer == nil else { return }
        question!.answer = true
        agreedNumber = number
        (agreedKind, agreedTo) = (question!.kind, question!.to)
        agreedWords = ""
        utterance = ""
        acknowledgedAt = Date(); agreedAt = Date()
    }

    /// « Oui… vas-y »: the second half of a yes already taken, no request of its own (under talk).
    private func agreedAlready(_ words: String) -> Bool { Date().timeIntervalSince(agreedAt) < 6 && FastPath.isYes(words, kind: agreedKind, naming: agreedTo) }

    /// A pause before a form, a shortcut or a command, for them to see it: while the capsule is hidden, or they say something with the key
    /// held (it may be « stop »), it does not run, and it starts again after. Esc or a refusal cancels; returns true when the action may
    /// run. `hands`: so does the user taking the mouse or the keyboard, and with `moves` a mouse that only moves.
    private func countdown(_ what: String, generation started: Int, hands: Bool = true, moves: Bool = true) -> Bool {
        if let testShown { return testShown(false, what, "") }
        talk.lock(); countdownWords = ""; countdownText = what; countdownHeld = .distantPast; talk.unlock()
        lock.lock(); (countingDown, countsHands, countsMoves) = (true, hands, hands && moves); lock.unlock()
        defer { lock.lock(); countingDown = false; lock.unlock() }
        let stops = currentStops
        let seconds = Int(Settings.shared.data.confirmSeconds.rounded())
        var left = seconds, tenths = 0
        pill.countdown(what, left: left, total: seconds)
        while left > 0 {
            usleep(100_000)
            if (hands ? currentGeneration != started : currentStops != stops) || stopRequested {
                pill.countdown(nil)
                pill.note(L("Annulé"), seconds: 2)
                return false
            }
            talk.lock(); let held = Date().timeIntervalSince(countdownHeld) < 1.5; talk.unlock()  // HOLD in driver.py
            let before = left
            if pill.unseen || hushed || behindListens { (left, tenths) = (seconds, 0) } else if !held { tenths += 1 }
            if tenths == 10 { (left, tenths) = (left - 1, 0) }
            if left != before, left > 0 { pill.countdown(what, left: left, total: seconds) }
        }
        pill.countdown(nil)
        return true
    }

    private func launch(_ url: URL) {
        if let testMac { _ = testMac.open(url); return }
        DispatchQueue.main.sync { _ = NSWorkspace.shared.open(url) }
    }

    /// The app at `url` is in front; the frame of the window in front, nil when there is none.
    private func inFront(_ url: URL) -> Bool { testMac.map { $0.front()?.app == url } ?? AppFinder.same(Inspector.frontApp(), url) }
    private var windowFrame: CGRect? {
        guard let testMac else { return Inspector.frontWindowFrame() }
        return testMac.front()?.window == true ? .zero : nil
    }

    /// What an opening says: with "seen", whether it came in front with a window; without it when that cannot be known.
    private func opened(_ result: [String: Any], seen: Bool) -> [String: Any] {
        testMac != nil || AXIsProcessTrusted() ? result.merging(["seen": seen]) { $1 } : result
    }

    /// Whether the page in front is one of that site's (« fr.wikipedia.org »).
    static func sameSite(_ page: String?, _ site: URL) -> Bool {
        func host(_ url: URL?) -> String {
            let host = url?.host?.lowercased() ?? ""
            return host.hasPrefix("www.") ? String(host.dropFirst(4)) : host
        }
        let here = host(page.flatMap { URL(string: $0) }), wanted = host(site)
        return !wanted.isEmpty && (here == wanted || here.hasSuffix("." + wanted))
    }

    /// After a link is opened: waits for the app that takes it. The browser once it is in front; or, at once, any
    /// other app that came forward instead (a link a native app handles): waiting for the browser then only costs
    /// seconds, and pushing it forward would hide the app that has the link. The browser is pushed only while
    /// nothing at all has come forward. True when one is there with a window.
    private func waitOpened(_ expected: URL?, before: NSRunningApplication?, seconds: TimeInterval) -> Bool {
        let deadline = Date().addingTimeInterval(seconds), stops = currentStops
        let started = Date()
        let me = ProcessInfo.processInfo.processIdentifier
        var nextPush = Date().addingTimeInterval(1.0)
        while Date() < deadline && !stopRequested && currentStops == stops {
            if let expected, inFront(expected) {
                return waitInFront(expected, seconds: max(0.2, deadline.timeIntervalSinceNow)) && windowFrame != nil
            }
            if testMac == nil, let app = Inspector.frontApp() {
                // Another app took it (a map link opens Maps). A system prompt (« Open with? ») is not an app: wait on.
                if app.processIdentifier != before?.processIdentifier, app.processIdentifier != me,
                   app.activationPolicy == .regular,
                   Inspector.frontWindowFrame() != nil || Date().timeIntervalSince(started) > 1.5 { return Inspector.frontWindowFrame() != nil }
            }
            if testMac == nil, let expected, Date() >= nextPush, Inspector.frontApp()?.processIdentifier == before?.processIdentifier {
                nextPush = Date().addingTimeInterval(0.7)
                for app in NSWorkspace.shared.runningApplications where AppFinder.same(app, expected) && !app.isTerminated {
                    AXUIElementSetAttributeValue(AXUIElementCreateApplication(app.processIdentifier),
                                                 kAXFrontmostAttribute as CFString, kCFBooleanTrue)
                }
            }
            usleep(50_000)
        }
        return false
    }

    private var openedAt = Date.distantPast   // the last open_app: its window may still be settling

    /// Keys typed with no target right after an app opened: macOS says "in front" a little before the window takes
    /// them (12 × 7 typed as 2 × 7). Wait for its window to stand still a moment, 1.2 s at most.
    private func settleIfJustOpened() {
        guard Date().timeIntervalSince(openedAt) < 2.5 else { return }
        openedAt = .distantPast
        var last = Inspector.frontWindowFrame()
        var since = Date()
        let limit = Date().addingTimeInterval(1.2)
        while Date() < limit, !stopRequested {
            usleep(50_000)
            let now = Inspector.frontWindowFrame()
            if now != last {
                last = now
                since = Date()
            } else if now != nil, Date().timeIntervalSince(since) >= 0.35 {
                return
            }
        }
    }

    /// Waits until the app at `url` is in front with a window (or 1.5 s in front without one: some have none).
    /// With `still`, the window must also stand still a moment. A stop ends it, as does `over`.
    private func waitInFront(_ url: URL, seconds: TimeInterval, still: Bool = true, over: () -> Bool = { false }) -> Bool {
        let stops = currentStops
        let wanted = url
        let deadline = Date().addingTimeInterval(seconds)
        // Already in front with a window: nothing to wait for.
        if inFront(wanted), windowFrame != nil { return true }
        var frontSince: Date?
        var ready: (frame: CGRect, since: Date)?
        var nextPush = Date().addingTimeInterval(0.35)
        while Date() < deadline && !stopRequested && currentStops == stops && !over() {
            if inFront(wanted) {
                // macOS says "in front" a little before the window takes clicks: the first one was lost (12 × 7 typed
                // as 2 × 7). Wait for the window to be there, and still, for a moment; but an app that has been in
                // front 1.5 s is ready enough, even if a window still moves (Safari restoring its tabs): failing it
                // there cost a whole trip to the model.
                if frontSince == nil { frontSince = Date() }
                if Date().timeIntervalSince(frontSince!) > 1.5 { return true }
                if let frame = windowFrame {
                    if !still { return true }
                    if ready?.frame != frame { ready = (frame, Date()) }
                    if Date().timeIntervalSince(ready!.since) >= 0.35 { return true }
                }
            } else {
                frontSince = nil
                ready = nil
                // Should macOS not bring it forward (it may decline a background app's request), ask the app itself,
                // through accessibility.
                if testMac == nil, Date() >= nextPush {
                    nextPush = Date().addingTimeInterval(0.7)
                    for app in NSWorkspace.shared.runningApplications
                    where AppFinder.same(app, wanted) && !app.isTerminated {
                        AXUIElementSetAttributeValue(AXUIElementCreateApplication(app.processIdentifier),
                                                     kAXFrontmostAttribute as CFString, kCFBooleanTrue)
                    }
                }
            }
            usleep(50_000)
        }
        return !stopRequested && inFront(wanted)  // in front at the end
    }

    /// `direct`: a simple command, 3 s at most; an app still not there is on its way, not a failure.
    private func openApp(_ name: String, direct: Bool = false) -> [String: Any] {
        let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return ["ok": false, "error": "name is required."] }
        if let testOpens { testOpens(trimmed); return ["ok": true] }
        // A running app by its name or bundle ID, else the installed app whose name fits best
        // ("Calculatrice" opens Calculette).
        // An open app may bear another name than its file's. « Obsidienne » is Obsidian, not OBS.
        let heard = AppFinder.exact([trimmed]) ?? AppFinder.heard(trimmed, in: "").flatMap { $0.sure ? $0.app : nil }
        let (found, suggestions) = heard.map { ($0, []) } ?? AppFinder.find(trimmed)
        // The app a loose name resolves to is checked again: "1Pass" must not open 1Password.
        if let found, safety.protects([found.name, Bundle(url: found.url)?.bundleIdentifier ?? ""], running: true) {
            return ["ok": false, "refused": true, "error": "« \(found.name) » est protégé : Talaria ne l'ouvre pas. L'utilisateur le fait lui-même."]
        }
        var opened: String?
        var location: URL?
        var wasInFront = false
        let refused = Locked<Error?>(nil), stops = currentStops
        DispatchQueue.main.sync {
            let workspace = NSWorkspace.shared
            let apps = AppFinder.running()
            if let running = apps.first(where: { app in found.map { AppFinder.same(app.url, app.id, $0.url) } ?? false })
                ?? apps.first(where: { fold($0.name) == fold(trimmed) || $0.id == trimmed }) {
                // Opened again rather than activated: macOS may ignore a background app's activate(), and an
                // app left without a window gets one back.
                location = running.url
                opened = running.name.isEmpty ? trimmed : running.name
            } else if let url = workspace.urlForApplication(withBundleIdentifier: trimmed) {
                location = url
                opened = trimmed
            } else if let found {
                location = found.url
                opened = found.name
            }
            if let location {
                wasInFront = inFront(location) && windowFrame != nil
                let told: (Error?) -> Void = { error in
                    refused.withLock { $0 = error }
                    if let error { Trace.log("OUVERTURE refusée par macOS : \(error.localizedDescription) (\((error as NSError).code))") }
                }
                if let testMac { return told(testMac.open(location)) }
                let how = NSWorkspace.OpenConfiguration()
                how.activates = true
                workspace.openApplication(at: location, configuration: how) { _, error in told(error) }
            }
        }
        guard let opened else {
            let hint = suggestions.isEmpty ? "" : " Close names: \(suggestions.joined(separator: ", ")): one of them only if it is plainly that name, written otherwise."
            return ["ok": false, "error": "No app named \(trimmed) was found.\(hint) If it is plainly a site or a folder, open that. Else it was misheard: never open an app they did not name, say the name you heard and ask which one they mean. Prefer open_app over clicking Dock icons."]
        }
        // The rest of the plan is for this app: never let it land in the one that was in front before.
        // In front with a window is enough: a click by name waits for its control, and keys typed blind wait for the
        // window to stand still (settleIfJustOpened).
        let limit = Date().addingTimeInterval(direct ? 3 : 6)
        func over() -> Bool { refused.withLock { $0 != nil } }
        let there = location.map { waitInFront($0, seconds: direct ? 3 : 6, still: false, over: over) } ?? true
        if !there, let error = refused.withLock({ $0 }) {
            return ["ok": false, "error": "macOS did not open \(opened): \(error.localizedDescription)"]
        }
        if !there, !direct { return ["ok": false, "error": "\(opened) was asked to open but is not in front yet. Look at the new screenshot."] }
        while direct, there, windowFrame == nil, Date() < limit, !stopRequested, currentStops == stops { usleep(50_000) }
        if !wasInFront { openedAt = Date() }   // already in front with its window: nothing is settling
        return self.opened(opened == trimmed ? ["ok": true] : ["ok": true, "opened": opened], seen: there && windowFrame != nil)
    }
}

/// A value set on another thread and read once that thread has signalled.
final class Box<T> {
    var value: T
    init(_ value: T) { self.value = value }
}

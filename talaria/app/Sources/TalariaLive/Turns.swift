import AVFoundation
import WebKit

/// What a session asks of its voice: a call with GPT-Live (GPTLive.swift), or one turn after another (below).
protocol Voice: AnyObject {
    var onOffer: ((String) -> Void)? { get set }
    var onReady: (() -> Void)? { get set }
    var onUserText: ((String) -> Void)? { get set }
    var onVoiceText: ((String) -> Void)? { get set }
    var onDelegation: ((String) -> Void)? { get set }
    var onClosed: ((String?) -> Void)? { get set }
    var onError: ((String) -> Void)? { get set }
    var onLevels: ((Double, Double) -> Void)? { get set }
    var onReconnecting: ((Bool) -> Void)? { get set }
    var withMicrophone: Bool { get set }
    var instructions: [String] { get set }
    var view: WKWebView? { get }
    var muted: Bool { get }
    var silent: Bool { get }
    func load()
    func answer(_ sdp: String)
    func close()
    func setMuted(_ muted: Bool)
    func setSilent(_ silent: Bool)
    func speak(_ text: String, delegation: String?)
    func note(_ text: String, delegation: String?)
    /// Whatever is being said or listened to stops at once.
    func cut()
    /// They want to speak now.
    func listen()
}

/// « Chacun son tour », for who has no live voice: the Mac writes down what they say (MacEar), and the voice set in Hermes says the answers,
/// which the brain asks it for. Nothing here judges who is spoken to: the microphone only opens when it is their turn, and closes by itself.
/// All of it on the main thread, where it goes by itself when called from another one. companion/lib/turns.js does the same.
final class Turns: Voice {
    /// `listens`: the microphone is open; `hears`: their words are being written; `rests`: nobody spoke; `waits`: all the rest.
    enum State { case listens, hears, says, rests, waits }

    var onOffer: ((String) -> Void)?
    var onReady: (() -> Void)?
    var onUserText: ((String) -> Void)?
    var onVoiceText: ((String) -> Void)?
    var onDelegation: ((String) -> Void)?
    var onClosed: ((String?) -> Void)?
    var onError: ((String) -> Void)?
    var onLevels: ((Double, Double) -> Void)?
    var onReconnecting: ((Bool) -> Void)?
    var onTurn: ((State) -> Void)?
    var withMicrophone = true, instructions: [String] = []   // for a call only
    let view: WKWebView? = nil
    private(set) var muted = false, silent = false

    /// Is it for them to speak, and about what? Nil: no. 0: yes, about anything. Else the question that waits for their answer.
    var yours: () -> Int? = { nil }
    var send: ([String: Any]) -> Void = { _ in }   // to the brain
    var makeEar: () -> Ear = { MacEar() }
    var player: Player = Speaker()
    var clock: () -> Date = { Date() }             // the self-test has its own, and gives the beats itself
    var beats = true
    /// They began to speak, and it is not handed over yet.
    private(set) var begun = false
    /// Why it closed already says to write.
    private(set) var invites = false

    private var isOpen = false, timer: Timer?
    private var state = State.waits
    private var owed = false                       // they are to be listened to, as soon as it is their turn
    private var soon: Date?                        // … then, with no second of waiting
    private var since: Date?                       // it has been their turn since
    private var handedAt = Date.distantPast
    // The microphone is open, or their words are being written.
    private var ear: Ear?, asked = 0               // … about that question
    private var openedAt = Date.distantPast, heardAt = Date.distantPast, words = ""
    private var finishing = false
    private var allowing = false, retried = false  // macOS asks them whether Talaria may listen
    private var mic = 0.0, levels: [(at: Date, level: Double)] = [], theirs = 0.0
    // What is said.
    private var queue: [String] = [], count = 0, saying: String?
    private var soundAt = Date.distantPast, endsAt = Date.distantPast, said = false
    private var told = false                       // that nothing can be heard
    private var patience = 90.0                    // for a sound; the first of a session is longer to come: Hermes may be downloading what speaks

    private func main(_ work: @escaping () -> Void) { if Thread.isMainThread { work() } else { DispatchQueue.main.async(execute: work) } }

    // MARK: The session

    func load() {
        dispatchPrecondition(condition: .onQueue(.main))
        close()
        onOffer?("")
    }

    /// The session may begin. The microphone opens once the sound of the opening is over.
    func answer(_ sdp: String) {
        main {
            (self.isOpen, self.invites, self.told, self.retried, self.patience) = (true, false, false, false, 90)
            (self.owed, self.soon, self.since, self.handedAt) = (true, self.clock().addingTimeInterval(0.6), nil, .distantPast)
            self.timer?.invalidate()
            if self.beats {
                let timer = Timer(timeInterval: 0.1, repeats: true) { [weak self] _ in self?.beat() }
                RunLoop.main.add(timer, forMode: .common)
                self.timer = timer
            }
            self.onReady?()
        }
    }

    func close() {
        main {
            self.cut()
            self.isOpen = false
            self.timer?.invalidate()
            self.timer = nil
        }
    }

    func setMuted(_ muted: Bool) {
        main {
            guard muted != self.muted else { return }
            self.muted = muted
            if muted { self.cut() }
        }
    }

    func setSilent(_ silent: Bool) {
        main {
            guard silent != self.silent else { return }
            self.silent = silent
            if silent { self.cut() }
        }
    }

    func speak(_ text: String, delegation: String?) {
        let clean = Mask.cover(text).trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { return }
        main {
            guard self.isOpen else { return }
            self.onVoiceText?(clean + " ")
            if self.silent { self.owed = true; return }
            self.queue.append(clean)
            if !self.begun { self.shut() }   // else their words first
            if self.ear == nil { self.next() }
        }
    }

    func note(_ text: String, delegation: String?) {}

    func cut() {
        main {
            guard self.isOpen else { return }
            self.player.stop()
            let spoke = self.saying != nil || !self.queue.isEmpty, listened = self.ear != nil
            if self.saying != nil { self.send(["type": "hush"]) }
            (self.saying, self.queue, self.soon) = (nil, [], nil)
            self.shut()
            if spoke { self.owed = true }
            if spoke || listened { self.turn(.waits) }
        }
    }

    func listen() {
        main {
            guard self.isOpen, self.ear == nil, self.saying == nil else { return }
            self.opensSoon()
        }
    }

    // MARK: One turn

    private func turn(_ state: State) {
        if state != self.state { Trace.log("TOUR : \(state)") }
        self.state = state
        onTurn?(state)
    }

    /// Not at once: the end of its own voice, or a click, would be heard.
    private func opensSoon() {
        owed = true
        turn(.waits)
        soon = yours() == nil ? nil : clock().addingTimeInterval(0.3)
    }

    /// Ten times a second.
    func beat() {
        guard isOpen else { return }
        let now = clock(), whose = yours(), level = mic
        mic = 0
        onLevels?(level, state == .says ? max(0.02, player.level) : 0)
        since = whose == nil ? nil : since ?? now
        if ear != nil {
            follow(whose, level, now)
        } else if saying != nil {
            if said { if !player.busy || now >= endsAt.addingTimeInterval(2) { over() } } else if now.timeIntervalSince(soundAt) >= patience { failed() }
        } else if owed, !muted, let whose, let since {
            if soon.map({ now >= $0 }) ?? (now.timeIntervalSince(since) >= 1 && now.timeIntervalSince(handedAt) >= 1) { open(whose) }
        } else if let due = soon, now >= due {
            soon = nil
        }
    }

    private func open(_ whose: Int) {
        let ear = makeEar()
        ear.onSound = { [weak self, weak ear] level in if let self, self.ear === ear { self.mic = max(self.mic, level) } }
        ear.onEnd = { [weak self, weak ear] heard in if let self, let ear, self.ear === ear { self.ended(heard) } }
        (self.ear, asked, openedAt, soon, levels, theirs) = (ear, whose, clock(), nil, [], 0)
        turn(.listens)
        ear.open()
    }

    private func follow(_ whose: Int?, _ level: Double, _ now: Date) {
        guard let ear else { return }
        // A « oui » begun before a question is not its answer.
        guard whose == asked else { return thrown() }
        guard !allowing, !finishing else { return }
        if ear.words != words { (begun, words, heardAt) = (true, ear.words, now) }
        if isLoud(level, now) { heardAt = now }
        if !begun {
            guard now.timeIntervalSince(openedAt) >= 10 else { return }
            shut()
            nobody()
        } else if now.timeIntervalSince(heardAt) >= 1.2 || now.timeIntervalSince(openedAt) >= 60 {
            finishing = true
            turn(.hears)
            ear.finish(brief: false)
        }
    }

    /// Far above the quietest of the last three seconds: the noise of the room is not a voice. Nor far below theirs: somebody else, further away.
    private func isLoud(_ level: Double, _ now: Date) -> Bool {
        guard level > 0 else { return false }
        if let before = levels.last { theirs = max(theirs, min(level, before.level)) }   // twice in a row: not a knock
        levels = levels.filter { now.timeIntervalSince($0.at) < 3 } + [(now, level)]
        return level > max(0.015, 3 * levels.reduce(1) { min($0, $1.level) }, theirs / 4)
    }

    private func ended(_ heard: Heard) {
        switch heard {
        case .asks: allowing = true
        case .cannot: giveUp(L("Je ne peux pas encore t'écouter comme ça. Écris-moi ta demande."), invites: true)
        case .needs(let why): giveUp(why, invites: true)
        case .noMicrophone(let why): giveUp(why, invites: false)
        case .words(let written):
            guard yours() == asked else { return thrown() }
            let text = written.trimmingCharacters(in: .whitespacesAndNewlines), allowed = allowing && !retried
            shut()
            if allowed {   // nothing was heard while macOS asked
                (retried, soon) = (true, clock())
                return
            }
            guard !text.isEmpty else { return nobody() }
            count += 1
            (owed, handedAt) = (true, clock())
            turn(.waits)
            let id = "turn-\(count)"
            onUserText?(text)
            if isOpen { onDelegation?(id) }
            next()
        }
    }

    private func thrown() {
        shut()
        owed = true
        turn(.waits)
        next()
    }

    private func nobody() {
        owed = false
        turn(.rests)
        next()
    }

    /// The microphone closes, and what it heard is thrown away.
    private func shut() {
        ear?.drop()
        (ear, begun, finishing, allowing, words, mic) = (nil, false, false, false, "", 0)
    }

    private func giveUp(_ why: String, invites: Bool) {
        close()
        self.invites = invites
        onClosed?(why)
    }

    // MARK: What is said

    /// The next answer, unless one is being said.
    private func next() {
        guard isOpen, let text = queue.first else { return }
        turn(.says)
        guard saying == nil else { return }
        queue.removeFirst()
        count += 1
        let id = "say-\(count)"
        (saying, said, soundAt, endsAt) = (id, false, clock(), clock())
        send(["type": "say", "id": id, "text": text])
    }

    /// `sound` and `said`, from the brain.
    func brainSaid(_ message: [String: Any]) {
        DispatchQueue.main.async {
            guard let id = message["id"] as? String, id == self.saying else { return }   // cut meanwhile
            if message["type"] as? String == "said" {
                if let detail = message["detail"] as? String { Trace.log("ERREUR VOIX : \(Trace.covered(detail).prefix(300))") }
                self.said = true
                if message["ok"] as? Bool != true { self.failed() }
                return
            }
            var lasts: Double?
            if let file = (message["file"] as? String).flatMap({ Data(base64Encoded: $0) }) {
                lasts = self.player.play(file)
            } else if let pcm = (message["pcm"] as? String).flatMap({ Data(base64Encoded: $0) }), let rate = (message["rate"] as? NSNumber)?.doubleValue {
                lasts = self.player.play(pcm, rate: rate)
            }
            guard let lasts else { return self.failed() }
            (self.soundAt, self.patience) = (self.clock(), 20)
            self.endsAt = max(self.endsAt, self.soundAt).addingTimeInterval(lasts)
        }
    }

    /// The answer is on the screen all the same: said once, not at each answer.
    private func failed() {
        send(["type": "hush"])
        patience = 20
        if !told {
            told = true
            onVoiceText?(L("Je n'ai pas pu parler. Vérifie ta connexion et la voix dans Hermes, ou redémarre l'ordinateur. Mes réponses restent à l'écran.") + " ")
        }
        over()
    }

    private func over() {
        player.stop()
        saying = nil
        if queue.isEmpty { opensSoon() } else { next() }
    }
}

/// What the voice comes out of.
protocol Player: AnyObject {
    /// Something it was given is not heard to its end yet.
    var busy: Bool { get }
    var level: Double { get }
    /// After what it has already. How long it lasts; nil: it cannot be played.
    func play(_ pcm: Data, rate: Double) -> Double?
    func play(_ file: Data) -> Double?
    func stop()
}

/// The Mac's own sound, and no microphone: AudioIO always opens one.
final class Speaker: NSObject, Player, AVAudioPlayerDelegate {
    private var engine: AVAudioEngine?, node: AVAudioPlayerNode?, rate = 0.0
    private var left = 0                       // pieces not heard to their end
    private var files: [AVAudioPlayer] = []
    private let loud = Locked(0.0)             // measured on a thread of its own
    var busy: Bool { left > 0 || !files.isEmpty }
    var level: Double {
        guard let file = files.first else { return loud.wrappedValue }
        file.updateMeters()
        return pow(10, Double(file.averagePower(forChannel: 0)) / 20)
    }

    func play(_ pcm: Data, rate: Double) -> Double? {
        let frames = pcm.count / 2
        guard frames > 0 else { return 0 }
        guard (8_000...192_000).contains(rate), let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: rate, channels: 1, interleaved: false),
              let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(frames)), let samples = buffer.floatChannelData?[0] else { return nil }
        if engine == nil || rate != self.rate { open(format) }
        guard let node else { return nil }
        buffer.frameLength = AVAudioFrameCount(frames)
        pcm.withUnsafeBytes { raw in
            for index in 0..<frames { samples[index] = Float(Int16(littleEndian: raw.loadUnaligned(fromByteOffset: index * 2, as: Int16.self))) / 32_768 }
        }
        left += 1
        node.scheduleBuffer(buffer, completionCallbackType: .dataPlayedBack) { [weak self] _ in
            DispatchQueue.main.async { if let self, self.node === node { self.left -= 1 } }
        }
        return Double(frames) / rate
    }

    private func open(_ format: AVAudioFormat) {
        stop()
        let engine = AVAudioEngine(), node = AVAudioPlayerNode()
        guard engine.outputNode.outputFormat(forBus: 0).sampleRate > 0 else { return }   // no sound on this Mac
        engine.attach(node)
        engine.connect(node, to: engine.mainMixerNode, format: format)
        node.installTap(onBus: 0, bufferSize: 2_048, format: format) { [loud] sound, _ in
            guard let samples = sound.floatChannelData?[0], sound.frameLength > 0 else { return }
            let sum = (0..<Int(sound.frameLength)).reduce(Float(0)) { $0 + samples[$1] * samples[$1] }
            loud.wrappedValue = Double((sum / Float(sound.frameLength)).squareRoot())
        }
        do { try engine.start() } catch { return Trace.log("ERREUR VOIX : \(error.localizedDescription)") }
        node.play()
        (self.engine, self.node, rate, left) = (engine, node, format.sampleRate, 0)
    }

    func play(_ file: Data) -> Double? {
        guard let one = try? AVAudioPlayer(data: file) else { return nil }
        one.delegate = self
        one.isMeteringEnabled = true
        files.append(one)
        if files.count == 1, !one.play() { files = []; return nil }
        return one.duration
    }

    func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        guard player === files.first else { return }
        files.removeFirst()
        files.first?.play()
    }

    func stop() {
        files.forEach { $0.stop() }
        node?.stop()
        engine?.stop()
        (files, node, engine, left, loud.wrappedValue) = ([], nil, nil, 0, 0)
    }
}

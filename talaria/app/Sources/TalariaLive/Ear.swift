import AVFoundation
import Speech

/// What listens while the key is held. All of it on the main thread.
protocol Ear: AnyObject {
    /// The microphone really hears: how loud.
    var onSound: ((Double) -> Void)? { get set }
    /// What came of it; before the end of the hold when it cannot listen.
    var onEnd: ((Heard) -> Void)? { get set }
    func open()
    /// The words that came so far.
    var words: String { get }
    /// The other ways they could be written, the likeliest first.
    var others: [String] { get }
    /// The key is let go: the microphone closes, then the words come. `brief`: so soon that the first of them comes within a second, or never.
    func finish(brief: Bool)
    /// The microphone closes, the sound is thrown away, and nothing is told.
    func drop()
}

extension Ear { var others: [String] { [] } }

enum Heard: Equatable {
    case words(String)
    /// macOS is asking the person whether Talaria may recognise their voice; the answer comes after.
    case asks
    /// Not in this language on this Mac: the request can still be typed.
    case cannot
    /// Something the person can turn on, and where; the request can be typed meanwhile.
    case needs(String)
    case noMicrophone(String)
}

/// The Mac's own recognition, on this Mac only: the sound stays in memory, is never written to a file and never leaves.
/// Nothing is downloaded either: a language the Mac does not have yet is typed.
final class MacEar: Ear {
    var onSound: ((Double) -> Void)?
    var onEnd: ((Heard) -> Void)?

    // Opening and closing the microphone takes a moment: away from the main thread, one at a time.
    private static let queue = DispatchQueue(label: "talaria.ear", qos: .userInitiated)
    private var engine = AVAudioEngine(), tapped = false             // on that queue: a new one each time it opens
    private var observer: NSObjectProtocol?
    private let lock = NSLock()
    private var wanted = true                                        // under lock: the key is down
    private var request = SFSpeechAudioBufferRecognitionRequest()    // under lock: the sound goes to it
    // Main thread.
    private let names = AppFinder.names()                            // for all of the hold, whatever silence is in it
    private var recognizer: SFSpeechRecognizer?
    private var task: SFSpeechRecognitionTask?
    private var said = Said()
    private var over = false
    var words: String { said.text }
    var others: [String] { said.others }

    func open() {
        guard let recognizer = Self.recognizer() else { return end(.cannot) }
        self.recognizer = recognizer
        if let missing = Self.missing {
            if [.microphone, .speech].contains(missing) { onEnd?(.asks) }
            return ask()
        }
        recognize()
        let began = Date()
        Self.queue.async {
            guard self.isWanted else { return }
            do { try self.listen() } catch {
                self.close()
                return DispatchQueue.main.async { self.end(.noMicrophone(L("Micro indisponible : %@", error.localizedDescription))) }
            }
            // Let go while it was opening.
            if !self.isWanted { self.close() }
            Trace.log(String(format: "DERRIÈRE micro ouvert en %.2f s", Date().timeIntervalSince(began)))
        }
    }

    /// It can listen at once: nothing to ask macOS for, and this Mac knows the language.
    static var ready: Bool { missing == nil && recognizer() != nil }

    enum Missing { case microphone, speech, refusedMicrophone, refusedSpeech }
    private static var missing: Missing? { missing(AVCaptureDevice.authorizationStatus(for: .audio), SFSpeechRecognizer.authorizationStatus()) }

    /// What macOS has not allowed: never asked for, or refused.
    static func missing(_ microphone: AVAuthorizationStatus, _ speech: SFSpeechRecognizerAuthorizationStatus) -> Missing? {
        if microphone != .authorized { return microphone == .notDetermined ? .microphone : .refusedMicrophone }
        if speech != .authorized { return speech == .notDetermined ? .speech : .refusedSpeech }
        return nil
    }

    /// macOS asks for one, then for the other. Both allowed: the key is no longer held, and nothing was heard. The next hold is.
    private func ask() {
        guard !over else { return }
        switch Self.missing {
        case .microphone: AVCaptureDevice.requestAccess(for: .audio) { _ in DispatchQueue.main.async { self.ask() } }
        case .speech: SFSpeechRecognizer.requestAuthorization { _ in DispatchQueue.main.async { self.ask() } }
        case .refusedMicrophone: end(.noMicrophone(L("Je n'ai pas accès au micro : autorise-le dans Réglages Système → Confidentialité et sécurité → Microphone.")))
        case .refusedSpeech: end(.needs(L("Autorise-moi dans Réglages Système → Confidentialité et sécurité → Reconnaissance vocale, ou écris ta demande.")))
        case nil: end(.words(""))
        }
    }

    func finish(brief: Bool) {
        shut()
        Self.queue.async {
            self.close()
            self.lock.withLock { self.request }.endAudio()
        }
        if brief { DispatchQueue.main.asyncAfter(deadline: .now() + 1) { if self.words.isEmpty { self.end(.words("")) } } }
        // The words that came so far, if the last ones never do.
        DispatchQueue.main.asyncAfter(deadline: .now() + 6) { self.end(.words(self.words)) }
    }

    func drop() {
        over = true
        shut()
        task?.cancel()
        Self.queue.async { self.close() }
    }

    private var isWanted: Bool { lock.withLock { wanted } }
    private func shut() { lock.withLock { wanted = false } }

    private func end(_ heard: Heard) {
        guard !over else { return }
        drop()
        onEnd?(heard)
    }

    // MARK: The microphone

    private func listen() throws {
        if let testOpens { return try testOpens() }
        let engine = AVAudioEngine()
        self.engine = engine
        let format = engine.inputNode.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0,
              let mono = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: format.sampleRate, channels: 1, interleaved: false) else {
            throw TalariaError(L("aucun micro trouvé"))
        }
        engine.inputNode.installTap(onBus: 0, bufferSize: 1_024, format: format) { [weak self] sound, _ in self?.heard(sound, mono) }
        tapped = true
        engine.prepare()
        try engine.start()
        observer = NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: .main) { [weak self] _ in self?.moved() }
    }

    /// Another microphone: chosen, plugged in, or headphones that leave the phone for this Mac as soon as it listens. The engine stops by itself
    /// and hears nothing more: opened again on the one there is now, which may take it a moment. What was said is kept.
    func moved(_ left: Int = 5) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
            guard !self.over, self.isWanted else { return }
            Self.queue.async {
                guard self.isWanted, !self.engine.isRunning else { return }
                self.close()
                DispatchQueue.main.async { self.again(left) }
            }
        }
    }

    private func again(_ left: Int) {
        guard !over, isWanted else { return }
        said.pause()
        task?.cancel()
        recognize()   // its sound may not have the same shape
        Self.queue.async {
            guard self.isWanted, !self.tapped else { return }
            do {
                try self.listen()
                Trace.log("DERRIÈRE micro changé : rouvert")
            } catch {
                self.close()
                return DispatchQueue.main.async {
                    if left > 0 { self.moved(left - 1) } else { self.end(.noMicrophone(L("Micro indisponible : %@", error.localizedDescription))) }
                }
            }
            if !self.isWanted { self.close() }
        }
    }

    private func close() {
        if let observer { NotificationCenter.default.removeObserver(observer) }
        observer = nil
        guard tapped else { return }
        tapped = false
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
    }

    private func heard(_ sound: AVAudioPCMBuffer, _ mono: AVAudioFormat) {
        guard let voice = sound.floatChannelData?[0], sound.frameLength > 0,
              let copy = AVAudioPCMBuffer(pcmFormat: mono, frameCapacity: sound.frameLength), let samples = copy.floatChannelData?[0] else { return }
        copy.frameLength = sound.frameLength
        let step = sound.format.isInterleaved ? Int(sound.format.channelCount) : 1
        var sum: Float = 0
        for index in 0..<Int(sound.frameLength) { samples[index] = voice[index * step]; sum += samples[index] * samples[index] }
        let kept = lock.withLock { () -> Bool in
            if wanted { request.append(copy) }
            return wanted
        }
        guard kept, sum > 0 else { return }  // all zeros: open, but it hears nothing yet
        let level = Double((sum / Float(sound.frameLength)).squareRoot())
        DispatchQueue.main.async { if self.isWanted { self.onSound?(level) } }
    }

    // MARK: The words

    private func recognize() {
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.requiresOnDeviceRecognition = true
        request.contextualStrings = names   // it may not know them, and they are what is asked for most
        request.shouldReportPartialResults = true
        request.addsPunctuation = true
        request.taskHint = .dictation
        lock.withLock { self.request = request }
        task = recognizer?.recognitionTask(with: request) { [weak self] result, error in
            DispatchQueue.main.async { self?.told(result, error, by: request) }
        }
    }

    /// Self-test: what opens in the place of the microphone, and words without a voice.
    var testOpens: (() throws -> Void)?
    var testRequest: AnyObject { lock.withLock { request } }
    func testHears(_ words: String) { said.hear(words, ends: false) }

    /// Self-test: what it asks for, with no recogniser there to hear it.
    func testAsks() -> SFSpeechAudioBufferRecognitionRequest { recognize(); return lock.withLock { request } }

    private func told(_ result: SFSpeechRecognitionResult?, _ error: Error?, by request: SFSpeechAudioBufferRecognitionRequest) {
        guard !over, request === lock.withLock({ self.request }) else { return }
        if let result { said.hear(result.bestTranscription.formattedString, or: result.transcriptions.dropFirst().map(\.formattedString), ends: result.isFinal || result.speechRecognitionMetadata != nil) }
        let silence = (error as NSError?).map { [203, 1110].contains($0.code) } ?? false  // it heard no word
        if let error, !silence, said.text.isEmpty {
            Trace.log("DERRIÈRE reconnaissance : \((error as NSError).domain) \((error as NSError).code)")
            return end(Self.cause(error as NSError))
        }
        guard error != nil || result?.isFinal == true else { return }
        guard isWanted else { return end(.words(said.text)) }
        said.pause()  // it stopped at a silence, and the key is still down
        recognize()
    }

    /// macOS recognises nothing, for any app, while Dictation is off (201, « Siri and Dictation are disabled »): with the access allowed,
    /// nothing else says it.
    static func cause(_ error: NSError) -> Heard {
        error.domain == "kLSRErrorDomain" && error.code == 201 ? .needs(L("La Dictée est éteinte sur ton Mac. Allume-la dans Réglages Système → Clavier, ou écris ta demande.")) : .cannot
    }

    /// In the language Talaria speaks, and only if this Mac can do it alone.
    private static func recognizer() -> SFSpeechRecognizer? {
        let wanted = Kept["language"] ?? Locale.preferredLanguages.first ?? "en"
        guard let name = language(wanted, among: SFSpeechRecognizer.supportedLocales().map(\.identifier)),
              let found = SFSpeechRecognizer(locale: Locale(identifier: name)), found.supportsOnDeviceRecognition else { return nil }
        return found
    }

    /// « fr » is « fr-FR » for the recogniser, « de-AT » stays Austrian when it has it.
    static func language(_ wanted: String, among known: [String]) -> String? {
        let tidy: (String) -> String = { $0.replacingOccurrences(of: "_", with: "-").lowercased() }
        let short = tidy(wanted).prefix { $0 != "-" }
        return [tidy(wanted), short == "en" ? "en-us" : "\(short)-\(short)"].lazy.compactMap { name in known.first { tidy($0) == name } }.first
            ?? known.sorted().first { tidy($0).hasPrefix("\(short)-") }
    }
}

/// The recogniser may start again from nothing after a silence, or go on from the beginning: either way, all that was said
/// is there once.
struct Said {
    private var before = "", now = "", ended = false, or: [String] = []

    var text: String { with(now) }
    /// The same, with the last words as they could also be written.
    var others: [String] { or.map(with) }
    private func with(_ now: String) -> String { [before, now].filter { !$0.isEmpty }.joined(separator: " ") }

    mutating func hear(_ words: String, or others: [String] = [], ends: Bool) {
        let letters: (String) -> String = { fold($0).filter { $0.isLetter || $0.isNumber } }
        let known = letters(now)
        if ended, !words.isEmpty, !letters(words).hasPrefix(known.prefix(known.count * 4 / 5)) { before = text; now = "" }
        if !words.isEmpty { (now, or) = (words, others) }
        ended = ends
    }

    mutating func pause() { ended = true }
}

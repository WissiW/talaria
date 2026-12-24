import AVFoundation

/// Microphone in (16 kHz mono PCM for Gemini) and voice out (24 kHz mono PCM from Gemini), with the
/// system's echo cancellation so Talaria does not hear itself and you can talk over it.
final class AudioIO {
    var onMicChunk: ((Data) -> Void)?
    var onLevel: ((Double) -> Void)?   // how loud the microphone is (RMS, 0-1)
    var muted = false
    /// The voice is not heard for now, though it goes on.
    var silent = false { didSet { player.volume = silent ? 0 : 1 } }

    // Rebuilt at each start: an engine that failed to start keeps its tap, and a second tap crashes the app.
    private var engine = AVAudioEngine()
    private var player = AVAudioPlayerNode()
    private let lock = NSRecursiveLock()
    private var configObserver: NSObjectProtocol?
    private var voiceUntil = Date.distantPast
    /// False when macOS refuses echo cancellation: the mic is then silenced while Talaria speaks.
    private(set) var echoCancelled = false
    private var converter: AVAudioConverter?
    private let micFormat = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16_000, channels: 1, interleaved: true)!
    private let voiceFormat = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 24_000, channels: 1, interleaved: false)!
    private var pending = Data()
    private let chunkBytes = 3_200  // 100 ms at 16 kHz, 16-bit
    private(set) var running = false

    func start(allowEchoCancellation: Bool = true) throws {
        lock.lock(); defer { lock.unlock() }
        guard !running else { return }
        if allowEchoCancellation {
            do { try open(echoCancellation: true); return } catch {
                Trace.log("MICRO annulation d'écho refusée (\(error.localizedDescription)) : démarrage sans elle")
            }
        }
        do { try open(echoCancellation: false) } catch {
            Trace.log("MICRO indisponible : \(error.localizedDescription)")
            throw error
        }
    }

    private func open(echoCancellation: Bool) throws {
        let engine = AVAudioEngine(), player = AVAudioPlayerNode()
        self.engine = engine
        self.player = player
        player.volume = silent ? 0 : 1
        var tapped = false
        do {
            if echoCancellation {
                try engine.inputNode.setVoiceProcessingEnabled(true)
                engine.inputNode.voiceProcessingOtherAudioDuckingConfiguration =
                    .init(enableAdvancedDucking: false, duckingLevel: .min)
            }
            let inputFormat = engine.inputNode.outputFormat(forBus: 0)
            guard inputFormat.sampleRate > 0, inputFormat.channelCount > 0 else {
                throw NSError(domain: "Talaria", code: 1, userInfo: [NSLocalizedDescriptionKey: L("aucun micro trouvé")])
            }
            engine.attach(player)
            engine.connect(player, to: engine.mainMixerNode, format: voiceFormat)
            if echoCancellation {
                // Speakers at 44.1 kHz with a mic at 48 kHz: echo cancellation wants one rate on both sides,
                // or it refuses to start (-10875).
                let out = AVAudioFormat(standardFormatWithSampleRate: inputFormat.sampleRate, channels: 2)
                engine.connect(engine.mainMixerNode, to: engine.outputNode, format: out)
            }
            // Echo cancellation adds reference channels after the voice: only the first one is the user.
            let mono = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: inputFormat.sampleRate, channels: 1, interleaved: false)!
            converter = AVAudioConverter(from: mono, to: micFormat)
            engine.inputNode.installTap(onBus: 0, bufferSize: 2_048, format: inputFormat) { [weak self] buffer, _ in
                self?.convert(buffer, mono: mono)
            }
            tapped = true
            engine.prepare()
            try engine.start()
        } catch {
            if tapped { engine.inputNode.removeTap(onBus: 0) }
            engine.stop()
            throw error
        }
        player.play()
        echoCancelled = echoCancellation
        running = true
        Trace.log("MICRO ouvert, \(Int(engine.inputNode.outputFormat(forBus: 0).sampleRate)) Hz, annulation d'écho : \(echoCancellation ? "oui" : "non")")
        // Headphones plugged in, another mic chosen: the engine stops by itself, so open it again.
        configObserver = NotificationCenter.default.addObserver(forName: .AVAudioEngineConfigurationChange, object: engine, queue: .main) { [weak self] _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                guard let self, self.running, self.engine === engine, !engine.isRunning else { return }
                Trace.log("MICRO appareil audio changé : réouverture")
                self.stop()
                try? self.start(allowEchoCancellation: true)
            }
        }
    }

    func stop() {
        lock.lock(); defer { lock.unlock() }
        guard running else { return }
        running = false
        if let configObserver { NotificationCenter.default.removeObserver(configObserver) }
        configObserver = nil
        engine.inputNode.removeTap(onBus: 0)
        player.stop()
        engine.stop()
        pending.removeAll()
        voiceUntil = .distantPast
    }

    /// Gemini's voice: 16-bit little-endian PCM at 24 kHz.
    func play(_ pcm: Data) {
        lock.lock(); defer { lock.unlock() }
        let frames = pcm.count / 2
        guard running, frames > 0,
              let buffer = AVAudioPCMBuffer(pcmFormat: voiceFormat, frameCapacity: AVAudioFrameCount(frames)),
              let channel = buffer.floatChannelData?[0] else { return }
        buffer.frameLength = AVAudioFrameCount(frames)
        pcm.withUnsafeBytes { raw in
            for index in 0..<frames {
                let sample = Int16(littleEndian: raw.loadUnaligned(fromByteOffset: index * 2, as: Int16.self))
                channel[index] = Float(sample) / 32_768
            }
        }
        let begins = max(voiceUntil, Date()), lasts = Double(frames) / voiceFormat.sampleRate
        voiceUntil = begins.addingTimeInterval(lasts)
        var sum: Float = 0
        for index in stride(from: 0, to: frames, by: 4) { sum += channel[index] * channel[index] }
        let level = Double((sum / Float(max(1, frames / 4))).squareRoot())
        DispatchQueue.main.asyncAfter(deadline: .now() + max(0, begins.timeIntervalSinceNow)) { [weak self] in
            if self?.isSpeaking == true { Activity.shared.voice(level, seconds: lasts) }
        }
        player.scheduleBuffer(buffer, completionHandler: nil)
        if !player.isPlaying { player.play() }
    }

    private var isSpeaking: Bool { lock.lock(); defer { lock.unlock() }; return Date() < voiceUntil }

    /// The user talked over Talaria: cut its voice at once.
    func interruptPlayback() {
        lock.lock(); defer { lock.unlock() }
        voiceUntil = .distantPast
        Activity.main { $0.voiceCut() }
        guard running else { return }
        player.stop()
        player.play()
    }

    private func convert(_ source: AVAudioPCMBuffer, mono: AVAudioFormat) {
        guard !muted, let converter, let voice = source.floatChannelData?[0],
              let buffer = AVAudioPCMBuffer(pcmFormat: mono, frameCapacity: source.frameLength),
              let copy = buffer.floatChannelData?[0] else { return }
        buffer.frameLength = source.frameLength
        let silent = !echoCancelled && Date() < voiceUntil.addingTimeInterval(0.3)
        let step = source.format.isInterleaved ? Int(source.format.channelCount) : 1
        for index in 0..<Int(source.frameLength) { copy[index] = silent ? 0 : voice[index * step] }
        let ratio = micFormat.sampleRate / buffer.format.sampleRate
        let capacity = AVAudioFrameCount(Double(buffer.frameLength) * ratio) + 64
        guard let output = AVAudioPCMBuffer(pcmFormat: micFormat, frameCapacity: capacity) else { return }
        var delivered = false
        var error: NSError?
        _ = converter.convert(to: output, error: &error) { _, status in
            if delivered {
                status.pointee = .noDataNow
                return nil
            }
            delivered = true
            status.pointee = .haveData
            return buffer
        }
        guard error == nil, output.frameLength > 0, let samples = output.int16ChannelData?[0] else { return }
        pending.append(Data(bytes: samples, count: Int(output.frameLength) * 2))
        while pending.count >= chunkBytes {
            let chunk = pending.prefix(chunkBytes)
            pending.removeFirst(chunkBytes)
            let level = Data(chunk).withUnsafeBytes { raw -> Double in
                let values = raw.bindMemory(to: Int16.self)
                var sum = 0.0
                for value in values { let part = Double(value) / 32_768; sum += part * part }
                return (sum / Double(max(1, values.count))).squareRoot()
            }
            Activity.main { $0.mic(level) }
            onLevel?(level)
            onMicChunk?(Data(chunk))
        }
    }
}

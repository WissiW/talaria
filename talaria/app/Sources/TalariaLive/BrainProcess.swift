import Foundation

/// `hermes talaria brain`, kept running for a GPT-Live session: the vision model that looks at the screen
/// and decides the actions, on the user's own model access in Hermes (the Hermes subscription by default).
/// JSON lines in and out; the model's credential never leaves Hermes.
final class BrainProcess {
    // It is asked, told, stopped and handed over on several threads, while two more listen to it.
    @Locked var onMessage: (([String: Any]) -> Void)? = nil
    @Locked var onExit: ((String) -> Void)? = nil

    /// When it was started, or told to go on for another session: its "ready" is due since then.
    @Locked private(set) var asked = Date()
    @Locked private var process: Process? = nil
    @Locked private var input: FileHandle? = nil
    private let writes = DispatchQueue(label: "talaria.brain.write")
    private let lock = NSLock()
    private var pending = Data()
    private var errorTail = ""
    @Locked private var journals = false                  // as it said when it started: one from before cannot
    @Locked private var journaled: [String: Any]? = nil   // the last session it wrote into Hermes, or could not
    @Locked private var journalRef = 0

    var isRunning: Bool { process?.isRunning ?? false }

    /// The self-test runs a stand-in brain (a script) instead of Hermes: no model, no cost.
    var testCommand: [String]?

    /// Another session, with a new mind: it says "ready" again (talaria/brain.py).
    func goOn() {
        asked = Date()
        send(["type": "fresh"])
    }

    func start() -> Error? {
        asked = Date()
        journals = false
        let process = Process()
        if let command = testCommand, let first = command.first {
            process.executableURL = URL(fileURLWithPath: first)
            process.arguments = Array(command.dropFirst())
        } else {
            guard let hermes = HermesBridge.hermesPath() else {
                return TalariaError(L("Hermes introuvable. Indique son chemin dans les réglages de Talaria (hermesPath)."))
            }
            process.executableURL = URL(fileURLWithPath: hermes)
            process.arguments = ["talaria", "brain"]
        }
        let stdin = Pipe(), stdout = Pipe(), stderr = Pipe()
        process.standardInput = stdin
        process.standardOutput = stdout
        process.standardError = stderr
        stdout.fileHandleForReading.readabilityHandler = { [weak self, weak process] handle in
            let data = handle.availableData
            if data.isEmpty {
                handle.readabilityHandler = nil
            } else if let self, let process, self.process === process {   // one stopped may still talk while the next one starts
                self.consume(data)
            }
        }
        stderr.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard let self, !data.isEmpty else {
                handle.readabilityHandler = nil
                return
            }
            self.lock.lock()
            self.errorTail = String((self.errorTail + (String(data: data, encoding: .utf8) ?? "")).suffix(1200))
            self.lock.unlock()
        }
        process.terminationHandler = { [weak self] finished in
            guard let self, self.process === finished else { return }   // not one stopped
            self.lock.lock()
            let tail = self.errorTail.split(separator: "\n").last.map(String.init) ?? ""
            self.lock.unlock()
            self.onExit?(L("Le cerveau de Talaria s'est arrêté (code %@)", String(finished.terminationStatus))
                         + (tail.isEmpty ? "." : ": \(tail)"))
        }
        lock.lock(); pending = Data(); lock.unlock()
        self.process = process
        do {
            try process.run()
        } catch {
            self.process = nil
            return error
        }
        input = stdin.fileHandleForWriting
        return nil
    }

    /// Self-test: what would be sent, with no brain.
    var testSent: (([String: Any]) -> Void)?

    func send(_ message: [String: Any]) {
        if let testSent { testSent(message); return }
        guard let data = try? JSONSerialization.data(withJSONObject: message) else { return }
        writes.async { [weak self] in
            guard let self, let input = self.input, self.process?.isRunning == true else { return }
            do {
                try input.write(contentsOf: data + Data("\n".utf8))
            } catch {
                NSLog("Talaria Live: brain write failed: \(error.localizedDescription)")
            }
        }
    }

    /// A session written into Hermes, which this process has all loaded: what became of it. Nil when it cannot, when it leaves before it
    /// says, or when it takes too long. It waits, never on the main thread.
    func journal(_ id: String, within seconds: TimeInterval = 20) -> [String: Any]? {
        guard journals, let process, process.isRunning else { return nil }
        journalRef += 1
        let ref = journalRef, limit = Date().addingTimeInterval(seconds)
        send(["type": "journal", "ref": ref, "session": id])
        while self.process === process, process.isRunning, Date() < limit {
            if let journaled, (journaled["ref"] as? NSNumber)?.intValue == ref { return journaled }
            usleep(10_000)
        }
        return nil
    }

    /// It may first have a voice to close, billed until then: Hermes gives up on that by itself. `waiting`: here, that long at most.
    func stop(waiting seconds: TimeInterval = 0) {
        guard let process, let input else { return }
        (self.process, self.input) = (nil, nil)
        writes.async {
            if process.isRunning { try? input.write(contentsOf: Data("{\"type\": \"quit\"}\n".utf8)) }
            try? input.close()
        }
        DispatchQueue.global().asyncAfter(deadline: .now() + 45) { if process.isRunning { process.terminate() } }
        let limit = Date().addingTimeInterval(seconds)
        while process.isRunning, Date() < limit { usleep(50_000) }
    }

    /// Hermes may print notices: only JSON lines count.
    private func consume(_ data: Data) {
        lock.lock()
        pending.append(data)
        var lines: [Data] = []
        while let newline = pending.firstIndex(of: 0x0A) {
            lines.append(pending.subdata(in: pending.startIndex..<newline))
            pending.removeSubrange(pending.startIndex...newline)
        }
        lock.unlock()
        for line in lines {
            guard line.first == UInt8(ascii: "{"),
                  let message = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any] else { continue }
            if message["type"] as? String == "journal" { journaled = message; continue }
            if message["type"] as? String == "ready" { journals = message["journals"] as? Bool == true }
            onMessage?(message)
        }
    }
}

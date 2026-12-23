import Foundation

/// `hermes talaria brain`, kept running for a GPT-Live session: the vision model that looks at the screen
/// and decides the actions, on the user's own model access in Hermes (the Hermes subscription by default).
/// JSON lines in and out; the model's credential never leaves Hermes.
final class BrainProcess {
    var onMessage: (([String: Any]) -> Void)?
    var onExit: ((String) -> Void)?

    private var process: Process?
    private var input: FileHandle?
    private let writes = DispatchQueue(label: "talaria.brain.write")
    private let lock = NSLock()
    private var pending = Data()
    private var errorTail = ""
    private var stopping = false

    var isRunning: Bool { process?.isRunning ?? false }

    /// The self-test runs a stand-in brain (a script) instead of Hermes: no model, no cost.
    var testCommand: [String]?

    func start() -> Error? {
        stopping = false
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
        stdout.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty {
                handle.readabilityHandler = nil
            } else {
                self?.consume(data)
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
            guard let self, !self.stopping else { return }
            self.lock.lock()
            let tail = self.errorTail.split(separator: "\n").last.map(String.init) ?? ""
            self.lock.unlock()
            self.onExit?(L("Le cerveau de Talaria s'est arrêté (code %@)", String(finished.terminationStatus))
                         + (tail.isEmpty ? "." : ": \(tail)"))
        }
        do {
            try process.run()
        } catch {
            return error
        }
        self.process = process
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

    func stop() {
        stopping = true
        send(["type": "quit"])
        let process = self.process
        DispatchQueue.global().asyncAfter(deadline: .now() + 1.5) {
            if process?.isRunning == true { process?.terminate() }
        }
        writes.async { [weak self] in
            try? self?.input?.close()
            self?.input = nil
        }
        self.process = nil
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
            onMessage?(message)
        }
    }
}

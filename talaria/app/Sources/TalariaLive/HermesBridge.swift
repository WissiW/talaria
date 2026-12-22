import Foundation

/// Asks Hermes for a single-use Gemini Live token (`hermes talaria token`). The Gemini key stays in
/// Hermes; the app only ever sees the short-lived token, with the session's tools locked inside it.
struct LiveTicket {
    let engine: String        // "gpt-live" (Hermes subscription) or "gemini"
    let token: String         // Gemini only
    let wsURL: String         // Gemini only
    let model: String
    let guardLists: [String: Any]?
    let approvals: String?    // Hermes's approval mode, as it is now
}

/// A GPT-Live session Hermes opened for the app's WebRTC offer.
struct RTCAnswer {
    let sdp: String
    let releaseID: String?    // a session on Nous credits, billed until closed
    let via: String
    let model: String
}

enum HermesBridge {
    static func hermesPath() -> String? {
        let configured = Settings.shared.data.hermesPath
        if !configured.isEmpty, FileManager.default.isExecutableFile(atPath: configured) { return configured }
        let home = NSHomeDirectory()
        let candidates = [
            "\(home)/.local/bin/hermes", "\(home)/.hermes/bin/hermes", "/opt/homebrew/bin/hermes",
            "/usr/local/bin/hermes", "/Applications/Hermes.app/Contents/Resources/bin/hermes",
        ]
        if let found = candidates.first(where: { FileManager.default.isExecutableFile(atPath: $0) }) { return found }
        // Last resort: the user's login shell knows their PATH.
        let output = run("/bin/zsh", ["-lc", "command -v hermes"], timeout: 10)
        let path = output.trimmingCharacters(in: .whitespacesAndNewlines)
        return path.isEmpty ? nil : path
    }

    static func ticket(resume: String?) -> Result<LiveTicket, Error> {
        guard let hermes = hermesPath() else {
            return .failure(TalariaError(L("Hermes introuvable. Indique son chemin dans les réglages de Talaria (hermesPath).")))
        }
        var arguments = ["talaria", "token"]
        if let resume, !resume.isEmpty { arguments += ["--resume", resume] }
        return read(run(hermes, arguments, timeout: 40))
    }

    static func read(_ output: String) -> Result<LiveTicket, Error> {
        // Hermes may print notices first: the answer is the last JSON line.
        let line = output.split(separator: "\n").reversed().first { $0.trimmingCharacters(in: .whitespaces).hasPrefix("{") }
        guard let line, let data = String(line).data(using: .utf8),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return .failure(TalariaError(L("Hermes n'a pas répondu à « hermes talaria token ». Le plugin Talaria est-il activé ?")))
        }
        guard (json["ok"] as? Bool) == true else {
            return .failure(TalariaError((json["error"] as? String) ?? L("Hermes a refusé de démarrer Talaria Live.")))
        }
        let engine = (json["engine"] as? String) ?? "gemini"
        if engine == "gpt-live" {
            return .success(LiveTicket(engine: engine, token: "", wsURL: "", model: "gpt-live",
                                       guardLists: json["guard"] as? [String: Any], approvals: json["approvals"] as? String))
        }
        guard let token = json["token"] as? String, let ws = json["ws_url"] as? String else {
            return .failure(TalariaError((json["error"] as? String) ?? L("Jeton Gemini Live refusé.")))
        }
        return .success(LiveTicket(engine: engine, token: token, wsURL: ws,
                                   model: (json["model"] as? String) ?? "gemini-3.8-live",
                                   guardLists: json["guard"] as? [String: Any], approvals: json["approvals"] as? String))
    }

    /// Hermes opens the GPT-Live session for our WebRTC offer and answers with its SDP.
    static func rtc(offer: String) -> Result<RTCAnswer, Error> {
        guard let hermes = hermesPath() else { return .failure(TalariaError(L("Hermes introuvable."))) }
        let output = run(hermes, ["talaria", "rtc"], timeout: 45, input: offer)
        guard let json = lastJSON(output) else {
            return .failure(TalariaError(L("Hermes n'a pas répondu à « hermes talaria rtc ».")))
        }
        guard (json["ok"] as? Bool) == true, let sdp = json["sdp"] as? String else {
            return .failure(TalariaError((json["error"] as? String) ?? L("GPT-Live a refusé la session.")))
        }
        return .success(RTCAnswer(sdp: sdp, releaseID: json["release_id"] as? String, via: (json["via"] as? String) ?? "",
                                  model: (json["model"] as? String) ?? ""))
    }

    /// Ends a session opened on Nous credits (best effort; the gateway also sweeps forgotten ones).
    static func rtcClose(_ releaseID: String, wait: Bool = false) {
        guard let hermes = hermesPath() else { return }
        let work = { _ = run(hermes, ["talaria", "rtc-close", releaseID], timeout: 25) }
        if wait { work() } else { DispatchQueue.global(qos: .utility).async(execute: work) }
    }

    static func lastJSON(_ output: String) -> [String: Any]? {
        let line = output.split(separator: "\n").reversed().first { $0.trimmingCharacters(in: .whitespaces).hasPrefix("{") }
        guard let line, let data = String(line).data(using: .utf8) else { return nil }
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    }

    @discardableResult
    static func run(_ executable: String, _ arguments: [String], timeout: TimeInterval, input: String? = nil) -> String {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: executable)
        process.arguments = arguments
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        let feed = input.map { _ in Pipe() }
        if let feed { process.standardInput = feed }
        do { try process.run() } catch { return "" }
        if let feed, let input {
            try? feed.fileHandleForWriting.write(contentsOf: Data(input.utf8))
            try? feed.fileHandleForWriting.close()
        }
        let deadline = Date().addingTimeInterval(timeout)
        var collected = Data()
        let reader = pipe.fileHandleForReading
        let group = DispatchGroup()
        group.enter()
        DispatchQueue.global().async {
            collected = reader.readDataToEndOfFile()
            group.leave()
        }
        while process.isRunning && Date() < deadline { Thread.sleep(forTimeInterval: 0.05) }
        if process.isRunning { process.terminate() }
        _ = group.wait(timeout: .now() + 2)
        return String(data: collected, encoding: .utf8) ?? ""
    }
}

struct TalariaError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

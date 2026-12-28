import Foundation

/// Asks Hermes for a single-use Gemini Live token (`hermes talaria token`). The Gemini key stays in
/// Hermes; the app only ever sees the short-lived token, with the session's tools locked inside it.
struct LiveTicket {
    let engine: String        // "gpt-live" (Hermes subscription), "turns" or "gemini"
    let token: String         // Gemini only
    let wsURL: String         // Gemini only
    let model: String
    let guardLists: [String: Any]?
    let approvals: String?    // Hermes's approval mode, as it is now
}

/// The profile of Hermes this app belongs to, noted by the install beside its settings (talaria/link.py). Read once, as it starts: it
/// stays with the profile of its brain. Empty: nobody noted one, and it is everyone's.
struct Origin {
    let home: String, key: String, name: String, first: String
    static var now = Origin(Settings.shared.folder)

    init(_ folder: URL?) {
        let file = folder.flatMap { try? Data(contentsOf: $0.appendingPathComponent("origin.json")) }
        let noted = file.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: String] } ?? [:]
        (home, key, name, first) = (noted["home"] ?? "", noted["key"] ?? "", noted["name"] ?? "", noted["first"] ?? "")
    }

    /// What was kept under this profile's key. None: from before anything said whose it is, the first profile's.
    func owns(_ profile: Any?) -> Bool { key.isEmpty || (profile as? String ?? (first.isEmpty ? key : first)) == key }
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
        let shell = Process()
        shell.executableURL = URL(fileURLWithPath: "/bin/zsh")
        shell.arguments = ["-lc", "command -v hermes"]
        let output = run(shell, timeout: 10)
        let path = output.trimmingCharacters(in: .whitespacesAndNewlines)
        return path.isEmpty ? nil : path
    }

    /// Every `hermes` this app starts: that of its own profile, by its name: without one, Hermes follows the profile last chosen with
    /// `hermes profile use`.
    static func hermes(_ arguments: [String]) throws -> Process {
        guard let path = hermesPath() else {
            throw TalariaError(L("Hermes introuvable. Indique son chemin dans les réglages de Talaria (hermesPath)."))
        }
        let origin = Origin.now, process = Process()
        let named = origin.name.range(of: #"^[a-z0-9][a-z0-9_-]{0,63}\z"#, options: .regularExpression) != nil
        process.executableURL = URL(fileURLWithPath: path)
        process.arguments = (named ? ["-p", origin.name] : []) + arguments
        if !origin.home.isEmpty {
            guard FileManager.default.fileExists(atPath: origin.home) else {
                throw TalariaError(L("Le profil « %@ » de Hermes n'existe plus : rattache Talaria à un autre depuis sa page dans Hermes.", origin.name.isEmpty ? origin.home : origin.name))
            }
            process.environment = ProcessInfo.processInfo.environment.merging(["HERMES_HOME": origin.home]) { $1 }
        }
        return process
    }

    /// `hermes <arguments>`: its last JSON line, if it came.
    static func answer(_ arguments: [String], timeout: TimeInterval, input: String? = nil) -> [String: Any]? {
        (try? hermes(arguments)).flatMap { lastJSON(run($0, timeout: timeout, input: input)) }
    }

    static func ticket(resume: String?) -> Result<LiveTicket, Error> {
        var arguments = ["talaria", "token"]
        if let resume, !resume.isEmpty { arguments += ["--resume", resume] }
        do { return read(run(try hermes(arguments), timeout: 40)) } catch { return .failure(error) }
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
        if ["gpt-live", "turns"].contains(engine) {
            return .success(LiveTicket(engine: engine, token: "", wsURL: "", model: engine,
                                       guardLists: json["guard"] as? [String: Any], approvals: json["approvals"] as? String))
        }
        guard let token = json["token"] as? String, let ws = json["ws_url"] as? String else {
            return .failure(TalariaError((json["error"] as? String) ?? L("Jeton Gemini Live refusé.")))
        }
        return .success(LiveTicket(engine: engine, token: token, wsURL: ws,
                                   model: (json["model"] as? String) ?? "gemini-3.8-live",
                                   guardLists: json["guard"] as? [String: Any], approvals: json["approvals"] as? String))
    }

    static func lastJSON(_ output: String) -> [String: Any]? {
        let line = output.split(separator: "\n").reversed().first { $0.trimmingCharacters(in: .whitespaces).hasPrefix("{") }
        guard let line, let data = String(line).data(using: .utf8) else { return nil }
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    }

    private static func run(_ process: Process, timeout: TimeInterval, input: String? = nil) -> String {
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
        guard group.wait(timeout: .now() + 2) == .success else { return "" }   // `collected` is the reader's until then
        return String(data: collected, encoding: .utf8) ?? ""
    }

    /// Started, then on its own: nobody waits for it nor hears it, and it goes on when the app has quit.
    static func leave(_ arguments: [String]) {
        guard let process = try? hermes(arguments) else { return }
        (process.standardInput, process.standardOutput, process.standardError) = (FileHandle.nullDevice, FileHandle.nullDevice, FileHandle.nullDevice)
        try? process.run()
    }
}

struct TalariaError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

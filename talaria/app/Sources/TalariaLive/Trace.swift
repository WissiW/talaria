import Foundation

/// What Talaria heard, decided and did, in ~/Library/Application Support/Talaria/trace.log: macOS masks app
/// messages in its own log, so a failed try left nothing to look at. Stays on this Mac, readable by its user
/// only. What is typed, said or answered is there by its length only: a message can be dictated. The words of a session
/// are in its history. One previous file is kept.
enum Trace {
    private static let queue = DispatchQueue(label: "talaria.trace")
    private static let maxBytes: UInt64 = 1_000_000
    private static let clock: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm:ss.SSS"
        return f
    }()
    static var enabled = true
    static var testSink: ((String) -> Void)?   // self-test: the lines come here, none is written
    static var testAsked: ((_ kind: String, _ text: String) -> Void)?   // self-test: the words of a request, which no line holds
    /// Self-test: what was asked is written.
    static func flush() { queue.sync {} }

    static func log(_ words: String) {
        let text = covered(plain(words))
        if let testSink { testSink(text); return }
        guard enabled else { return }
        let now = Date()
        queue.async {
            let file = Settings.shared.folder.appendingPathComponent("trace.log")
            let manager = FileManager.default
            if let size = (try? manager.attributesOfItem(atPath: file.path))?[.size] as? UInt64, size > maxBytes {
                let old = file.appendingPathExtension("1")
                try? manager.removeItem(at: old)
                try? manager.moveItem(at: file, to: old)
            }
            if !manager.fileExists(atPath: file.path) {
                try? manager.createDirectory(at: Settings.shared.folder, withIntermediateDirectories: true)
                manager.createFile(atPath: file.path, contents: nil, attributes: [.posixPermissions: 0o600])
            }
            guard let handle = try? FileHandle(forWritingTo: file) else { return }
            defer { try? handle.close() }
            _ = try? handle.seekToEnd()
            let line = clock.string(from: now) + " " + text.replacingOccurrences(of: "\n", with: " ") + "\n"
            try? handle.write(contentsOf: Data(line.utf8))
        }
    }

    static func erase() {
        queue.sync {
            for name in ["trace.log", "trace.log.1"] { try? FileManager.default.removeItem(at: Settings.shared.folder.appendingPathComponent(name)) }
        }
    }

    /// An address by its site: an error may hold the rest of it.
    private static func plain(_ text: String) -> String {
        text.replacingOccurrences(of: #"\b(https?|wss?)://(?:[^\s/?#@"'»]*@)?([^\s/?#"'»]+)[^\s"'»]*"#, with: "$1://$2", options: [.regularExpression, .caseInsensitive])
    }

    /// How the keys of the usual services begin.
    static let keys = #"\bBearer\s+\S+|\b(?:sk-[\w-]{12,}|[sr]k_(?:live|test)_\w{10,}|gh[a-z]_\w{20,}|github_pat_\w{20,}|A[KS]IA[A-Z0-9]{12,}|xox[a-z]-[\w-]{10,}|AIza[\w-]{16,}|AQ\.[\w.-]{16,}|eyJ[\w.-]{20,})"#

    /// No card, IBAN, key or password: before any cut, which would leave half a number that no rule knows. In a log a cover too many
    /// costs nothing: any long run of figures goes, and whatever begins as an IBAN or a key.
    static func covered(_ text: String) -> String {
        let text = Mask.cover(text)
        return blunt.stringByReplacingMatches(in: text, range: NSRange(location: 0, length: text.utf16.count), withTemplate: Mask.mark)
    }
    private static let blunt = try! NSRegularExpression(pattern: "(?<![A-Za-z0-9])(?:[A-Z]{2}\\d{2}(?:[\\s.\\u2010-\\u2013-]{0,3}[A-Z0-9]){8,}|\\d(?:[\\s.\\u2010-\\u2013-]{0,3}\\d){13,}"
        + "|(?:sk[-_]|rk_|gh[a-z]_|github_pat_|glpat-|xox|AKIA|ASIA|AIza|ya29|eyJ|hf_|npm_|pypi-|gsk_|GOCSPX|shpat_|whsec_)(?=\\S*\\d)\\S{8,})"
        + "|" + keys)

    /// How long one turn of the model took, as the brain says it.
    static func model(_ message: [String: Any]) {
        let tokens = (message["tokens_in"] as? Int).map { sent in
            ", \(sent) jetons envoyés" + ((message["tokens_cached"] as? Int).map { " dont \($0) en cache" } ?? "")
                + ((message["tokens_out"] as? Int).map { ", \($0) écrits" } ?? "")
        } ?? ""
        log("MODÈLE \(message["id"] as? String ?? "") : 1er mot \(message["first_ms"] as? Int ?? 0) ms, fin \(message["total_ms"] as? Int ?? 0) ms\(tokens)\((message["stop"] as? String).map { ", arrêté (\($0))" } ?? "")")
    }

    /// What is typed, said, answered, asked before a step or handed to the agent: how long it is, never what it says.
    static func size(_ text: String) -> String { "<\(text.count) car.>" }

    /// A request that goes to the model, or to the Mac's own commands.
    static func request(_ kind: String, _ id: String, _ text: String, _ rest: String = "") {
        testAsked?(kind, text)
        log("\(kind) \(id) : \(size(text))\(rest)")
    }

    /// An action's arguments or its result, without what it types, reads or hands to the agent, who it writes to, where it browses in full, nor what
    /// the brain adds for itself (_…). `typed`: what it names is typed text itself. What is under the cursor may always be.
    static func describe(_ args: [String: Any], typed: Bool = false) -> String {
        args.filter { !$0.key.hasPrefix("_") }.sorted { $0.key < $1.key }.map { key, value in
            if typed, ["label", "clicked", "name", "error"].contains(key) { return "\(key)=" + size("\(value)") }
            switch key {
            case "text", "task", "about", "to", "value", "under_cursor": return "\(key)=" + size((value as? String) ?? "\(value)")
            case "changed": return "changed=<\((value as? [Any])?.count ?? 0)>"
            case "url": return "url=\(URL(string: (value as? String) ?? "")?.host ?? "?")"
            default: return "\(key)=\(value)"
            }
        }.joined(separator: " ")
    }
}

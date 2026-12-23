import Foundation

/// What Talaria heard, decided and did, in ~/Library/Application Support/Talaria/trace.log: macOS masks app
/// messages in its own log, so a failed try left nothing to look at. Stays on this Mac, readable by its user
/// only; typed text is never written (its length only). One previous file is kept.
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

    static func log(_ text: String) {
        let text = covered(text)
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

    /// No card, IBAN, key or password: before any cut, which would leave half a number that no rule knows. In a log a cover too many
    /// costs nothing: any long run of figures goes, and whatever begins as an IBAN or a key.
    static func covered(_ text: String) -> String {
        let text = Mask.cover(text)
        return blunt.stringByReplacingMatches(in: text, range: NSRange(location: 0, length: text.utf16.count), withTemplate: Mask.mark)
    }
    private static let blunt = try! NSRegularExpression(pattern: "(?<![A-Za-z0-9])(?:[A-Z]{2}\\d{2}(?:[\\s.\\u2010-\\u2013-]{0,3}[A-Z0-9]){8,}|\\d(?:[\\s.\\u2010-\\u2013-]{0,3}\\d){13,}"
        + "|(?:sk[-_]|rk_|gh[a-z]_|github_pat_|glpat-|xox|AKIA|ASIA|AIza|ya29|eyJ|hf_|npm_|pypi-|gsk_|GOCSPX|shpat_|whsec_)(?=\\S*\\d)\\S{8,})")

    /// What is typed, asked before a step or handed to the agent: how long it is, never what it says.
    static func size(_ text: String) -> String { "<\(text.count) car.>" }

    /// An action's arguments, without what it types or hands to the agent, where it browses in full, nor what the brain adds for itself (_…).
    static func describe(_ args: [String: Any]) -> String {
        args.filter { !$0.key.hasPrefix("_") }.sorted { $0.key < $1.key }.map { key, value in
            switch key {
            case "text", "task": return "\(key)=" + size((value as? String) ?? "")
            case "url": return "url=\(URL(string: (value as? String) ?? "")?.host ?? "?")"
            default: return "\(key)=\(value)"
            }
        }.joined(separator: " ")
    }
}

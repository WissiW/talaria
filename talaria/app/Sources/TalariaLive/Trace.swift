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
    /// Self-test: what was asked is written.
    static func flush() { queue.sync {} }

    static func log(_ text: String) {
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

    /// What is typed, asked before a step or handed to the agent: how long it is, never what it says.
    static func size(_ text: String) -> String { "<\(text.count) car.>" }

    /// An action's arguments, without what it types or hands to the agent, who it writes to, where it browses in full, nor what the brain adds for itself (_…).
    static func describe(_ args: [String: Any]) -> String {
        args.filter { !$0.key.hasPrefix("_") }.sorted { $0.key < $1.key }.map { key, value in
            switch key {
            case "text", "task", "to": return "\(key)=" + size((value as? String) ?? "")
            case "url": return "url=\(URL(string: (value as? String) ?? "")?.host ?? "?")"
            default: return "\(key)=\(value)"
            }
        }.joined(separator: " ")
    }
}

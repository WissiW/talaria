import Foundation

/// Past conversations, one small file each in ~/Library/Application Support/Talaria/history: what was said and what
/// was done. On this computer only, readable by its user only. What Talaria types is never in it (its length only).
/// Used on the main thread.
enum History {
    /// Self-tests leave no conversation behind.
    static var enabled = true
    static let kept = 200

    private static var folder: URL { Settings.shared.folder.appendingPathComponent("history", isDirectory: true) }
    private static func file(_ id: String) -> URL? {
        guard !id.isEmpty, id.count <= 20, id.allSatisfy({ $0.isASCII && $0.isNumber }) else { return nil }
        return folder.appendingPathComponent(id + ".json")
    }

    static func save(id: Int, ended: Date, voice: String, brain: String, items: [[String: Any]]) {
        guard enabled, items.contains(where: { $0["kind"] as? String == "you" }), let file = file(String(id)) else { return }
        let session: [String: Any] = ["id": String(id), "at": id, "ended_at": Int(ended.timeIntervalSince1970 * 1000),
                                      "voice": voice, "brain": brain, "items": items]
        guard let data = try? JSONSerialization.data(withJSONObject: session) else { return }
        let manager = FileManager.default
        try? manager.createDirectory(at: folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        guard (try? data.write(to: file, options: .atomic)) != nil else { return }
        try? manager.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
        for old in ids().dropFirst(kept) { forget(old) }
        Journal.write(String(id))
    }

    /// Newest first.
    private static func ids() -> [String] {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? []
        return names.filter { $0.hasSuffix(".json") }.map { String($0.dropLast(5)) }.filter { file($0) != nil }
            .sorted { (Int($0) ?? 0) > (Int($1) ?? 0) }
    }

    static func read(_ id: String) -> [String: Any]? {
        guard let file = file(id), let data = try? Data(contentsOf: file) else { return nil }
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    }

    /// Each conversation in a line: its first request, when, how long, how many requests and actions.
    static func list() -> [[String: Any]] {
        ids().compactMap { id in
            guard let session = read(id), let items = session["items"] as? [[String: Any]] else { return nil }
            func count(_ kind: String) -> Int { items.filter { $0["kind"] as? String == kind }.count }
            let first = items.first { $0["kind"] as? String == "you" }?["text"] as? String ?? ""
            return ["id": id, "at": session["at"] ?? 0, "ended_at": session["ended_at"] ?? 0,
                    "title": String(first.prefix(120)), "asks": count("you"), "actions": count("action")]
        }
    }

    static func forget(_ id: String) {
        if let file = file(id) { try? FileManager.default.removeItem(at: file) }
    }

    /// What the page erases: a session, or "all", and the trace, which holds what was asked in every one.
    static func erase(_ which: String) {
        guard which == "all" || file(which) != nil else { return }
        for name in (try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? []
        where which == "all" ? name.first?.isNumber == true : name.hasPrefix(which + ".") {
            try? FileManager.default.removeItem(at: folder.appendingPathComponent(name))
        }
        Trace.erase()
    }
}


/// Writes each session into a conversation of the Hermes profile (`hermes talaria journal`), in the background, one
/// run at a time; a session saved again while a run is going is written once that run ends.
enum Journal {
    private static let queue = DispatchQueue(label: "talaria.journal")
    private static var pending = Set<String>()  // touched on `queue` only
    /// A session opened by a Hermes conversation (talaria_do) is already written there.
    static var skip = false  // also set for good by the self-tests

    static func write(_ id: String) {
        guard !skip else { return }
        queue.async {
            guard pending.insert(id).inserted else { return }
            queue.asyncAfter(deadline: .now() + 0.5) {
                pending.remove(id)
                guard let hermes = HermesBridge.hermesPath() else { return }
                let answer = HermesBridge.lastJSON(HermesBridge.run(hermes, ["talaria", "journal", id], timeout: 30))
                if (answer?["ok"] as? Bool) != true {
                    Trace.log("JOURNAL \(id) : \(answer?["error"] as? String ?? "pas de réponse")")
                }
            }
        }
    }
}

import Foundation

/// Past conversations, one small file each in ~/Library/Application Support/Talaria/history: what was said and what
/// was done. On this computer only, readable by its user only. What Talaria types is never in it (its length only).
/// Each says whose profile of Hermes it is: another profile's is neither shown nor erased.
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
                                      "voice": voice, "brain": brain, "items": items].merging(Origin.now.key.isEmpty ? [:] : ["profile": Origin.now.key]) { $1 }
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

    static func read(_ id: String) -> [String: Any]? { session(id).flatMap { Origin.now.owns($0["profile"]) ? $0 : nil } }
    private static func session(_ id: String) -> [String: Any]? {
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

    /// What the page erases: a session, or "all", and the trace, which tells of every one.
    static func erase(_ which: String) {
        guard which == "all" || file(which) != nil else { return }
        for name in (try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? []
        where (which == "all" ? name.first?.isNumber == true : name.hasPrefix(which + "."))
            && session(String(name.prefix { $0.isNumber })).map({ Origin.now.owns($0["profile"]) }) != false {
            try? FileManager.default.removeItem(at: folder.appendingPathComponent(name))
        }
        Trace.erase()
    }
}


/// Writes each session into a conversation of the Hermes profile, in the background, one at a time: by the brain already running, else
/// by a Hermes started for it (`hermes talaria journal`), which finds what is written already. A session saved again meanwhile is
/// written once that is done.
enum Journal {
    private static let queue = DispatchQueue(label: "talaria.journal")
    @Locked private static var pending = Set<String>()   // saved, not begun
    @Locked private static var begun = Set<String>()     // the one being written
    /// A session opened by a Hermes conversation (talaria_do) is already written there.
    static var skip = false  // also set for good by the self-tests

    /// What the brain made of it, nil without one that can; the same from a Hermes of its own; and one that goes on when the app has
    /// quit. The self-test puts its own.
    static var brain: (String) -> [String: Any]? = { _ in nil }
    static var hermes: (String) -> [String: Any]? = { HermesBridge.answer(["talaria", "journal", $0], timeout: 30) }
    static var leave: (String) -> Void = { HermesBridge.leave(["talaria", "journal", $0]) }

    static func write(_ id: String) {
        guard !skip, $pending.withLock({ $0.insert(id).inserted }) else { return }
        queue.asyncAfter(deadline: .now() + 0.5) {
            begun = [id]
            pending.remove(id)
            let start = Date(), quick = brain(id), done = quick?["ok"] as? Bool == true, answer = done ? quick : hermes(id)
            begun = []
            if answer?["ok"] as? Bool == true {
                Trace.log("JOURNAL \(id) : \(answer?["written"] as? Int ?? 0) demande(s) en \(Int(Date().timeIntervalSince(start) * 1000)) ms, \(done ? "par le cerveau" : "par un Hermes lancé pour ça")")
            } else {
                Trace.log("JOURNAL \(id) : \(answer?["error"] as? String ?? "pas de réponse")")
            }
        }
    }

    /// The app quits: what is not written yet is left to a Hermes that goes on without it.
    static func quit() { begun.union(pending).forEach(leave) }
}

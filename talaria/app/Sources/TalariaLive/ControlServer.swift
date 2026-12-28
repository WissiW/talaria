import Foundation

/// The link with the Talaria page in Hermes: a local socket only this Mac user can open (mode 0600, inside a 0700
/// folder), never the network. One JSON object per line. `{"cmd":"watch"}` then receives the state at each change;
/// the other commands get one answer.
final class ControlServer {
    private let path: String
    private let handle: (String, [String: Any]) -> [String: Any]
    private let queue = DispatchQueue(label: "talaria.control")
    private var listener: DispatchSourceRead?
    /// The pages that listen, and the state each was told last.
    private var watchers: [Int32: (source: DispatchSourceRead, told: Data)] = [:]
    private let changed: DispatchSourceUserDataAdd  // however many changes meanwhile, they are told once
    /// What a page is told; the self-test puts its own. The main thread draws the capsule: macOS, which takes a frame or two to say
    /// its permissions, is asked away from it.
    var state: () -> [String: Any] = {
        let permissions = Permissions.state()
        return DispatchQueue.main.sync { Activity.shared.snapshot(permissions: permissions) }
    }

    init(handle: @escaping (String, [String: Any]) -> [String: Any]) {
        self.handle = handle
        path = Settings.shared.folder.appendingPathComponent("link/control.sock").path
        changed = DispatchSource.makeUserDataAddSource(queue: queue)
        changed.setEventHandler { [weak self] in self?.tell() }
        changed.resume()
    }

    private func address() -> sockaddr_un? {
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        let bytes = Array(path.utf8)
        guard bytes.count < MemoryLayout.size(ofValue: address.sun_path) else { return nil }
        withUnsafeMutableBytes(of: &address.sun_path) { $0.copyBytes(from: bytes) }
        return address
    }

    func start() {
        signal(SIGPIPE, SIG_IGN)
        let folder = (path as NSString).deletingLastPathComponent
        try? FileManager.default.createDirectory(atPath: folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        chmod(folder, 0o700)
        guard var address = address() else { Trace.log("PONT chemin trop long"); return }
        unlink(path)
        let server = socket(AF_UNIX, SOCK_STREAM, 0)
        let bound = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(server, $0, socklen_t(MemoryLayout<sockaddr_un>.size)) }
        }
        guard server >= 0, bound == 0, chmod(path, 0o600) == 0, listen(server, 8) == 0 else {
            Trace.log("PONT indisponible : \(String(cString: strerror(errno)))")
            if server >= 0 { close(server) }
            return
        }
        let source = DispatchSource.makeReadSource(fileDescriptor: server, queue: queue)
        source.setEventHandler { [weak self] in
            let client = accept(server, nil, nil)
            if client >= 0 { self?.serve(client) }
        }
        source.setCancelHandler { close(server) }
        source.resume()
        listener = source
    }

    func stop() {
        listener?.cancel()
        unlink(path)
    }

    private func serve(_ client: Int32) {
        var noDelay = timeval(tv_sec: 1, tv_usec: 0)  // a stuck reader never blocks the others
        setsockopt(client, SOL_SOCKET, SO_SNDTIMEO, &noDelay, socklen_t(MemoryLayout<timeval>.size))
        _ = fcntl(client, F_SETFL, fcntl(client, F_GETFL) | O_NONBLOCK)
        var buffer = Data()
        let source = DispatchSource.makeReadSource(fileDescriptor: client, queue: queue)
        source.setEventHandler { [weak self] in
            var chunk = [UInt8](repeating: 0, count: 4_096)
            let count = read(client, &chunk, chunk.count)
            if count < 0 && (errno == EAGAIN || errno == EINTR) { return }
            guard let self, count > 0, buffer.count < 65_536 else { source.cancel(); return }
            buffer.append(contentsOf: chunk[0..<count])
            while let end = buffer.firstIndex(of: 10) {
                let line = buffer.subdata(in: buffer.startIndex..<end)
                buffer.removeSubrange(buffer.startIndex...end)
                guard let request = (try? JSONSerialization.jsonObject(with: line)) as? [String: Any],
                      let command = request["cmd"] as? String else { source.cancel(); return }
                let mine = Origin.now.key
                if !mine.isEmpty, request["profile"] as? String != mine, command != "quit" {
                    // Another profile of Hermes: it may only know whether the app is in use, and close it, to attach it to itself.
                    let now = command == "watch" ? [:] : self.state()
                    let busy = now["phase"] as? String != "idle" || now["behind"] != nil
                    if now.isEmpty || !self.send(Self.encode(["ok": false, "error": "other_profile", "busy": busy]), to: client) { source.cancel(); return }
                } else if command == "watch" {
                    self.watchers[client] = (source, Data())
                    self.tell()
                    if source.isCancelled { return }
                } else {
                    let answer = DispatchQueue.main.sync { Self.encode(self.handle(command, request)) }
                    if !self.send(answer, to: client) { source.cancel(); return }
                }
            }
        }
        source.setCancelHandler { [weak self] in
            self?.watchers[client] = nil
            close(client)
        }
        source.resume()
    }

    /// The state changed.
    func publish() { changed.add(data: 1) }

    /// The state of now, to each page that was told another. With no page, nothing is worked out: one that comes is told it all.
    private func tell() {
        guard !watchers.isEmpty else { return }
        let state = Self.encode(state())
        for (client, page) in watchers where page.told != state {
            watchers[client]?.told = state
            if !send(state, to: client) { page.source.cancel() }
        }
    }

    private static func encode(_ object: [String: Any]) -> Data {
        ((try? JSONSerialization.data(withJSONObject: object, options: [.sortedKeys])) ?? Data("{}".utf8)) + Data([10])
    }

    private func send(_ data: Data, to client: Int32) -> Bool {
        data.withUnsafeBytes { raw in
            var sent = 0, waits = 0
            while sent < raw.count {
                let count = write(client, raw.baseAddress! + sent, raw.count - sent)
                if count > 0 { sent += count; continue }
                if errno == EINTR { continue }
                guard errno == EAGAIN, waits < 50 else { return false }
                waits += 1
                usleep(5_000)
            }
            return true
        }
    }
}

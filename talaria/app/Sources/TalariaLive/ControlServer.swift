import Foundation

/// The link with the Talaria page in Hermes: a local socket only this Mac user can open (mode 0600, inside a 0700
/// folder), never the network. One JSON object per line. `{"cmd":"watch"}` then receives the state at each change;
/// the other commands get one answer.
final class ControlServer {
    private let path: String
    private let handle: (String, [String: Any]) -> [String: Any]
    private let queue = DispatchQueue(label: "talaria.control")
    private var listener: DispatchSourceRead?
    private var watchers: [Int32: DispatchSourceRead] = [:]
    private var last = Data()

    init(handle: @escaping (String, [String: Any]) -> [String: Any]) {
        self.handle = handle
        path = Settings.shared.folder.appendingPathComponent("link/control.sock").path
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
                if command == "watch" {
                    self.watchers[client] = source
                    let state = DispatchQueue.main.sync { Self.encode(Activity.shared.snapshot()) }
                    if !self.send(state, to: client) { source.cancel(); return }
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

    /// Main thread: the state changed.
    func publish() {
        let state = Self.encode(Activity.shared.snapshot())
        queue.async {
            guard state != self.last else { return }
            self.last = state
            for (client, source) in self.watchers where !self.send(state, to: client) { source.cancel() }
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

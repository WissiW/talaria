import Foundation

/// Gemini Live over a WebSocket: mic audio and screen frames in, voice and tool calls out.
/// Same wire format as Hermes's own Gemini Live client (ephemeral token, constrained endpoint).
final class GeminiLive: NSObject {
    var onReady: (() -> Void)?
    var onAudio: ((Data) -> Void)?
    var onInterrupted: (() -> Void)?
    var onUserText: ((String) -> Void)?
    var onModelText: ((String) -> Void)?
    var onTurnComplete: (() -> Void)?
    var onToolCalls: (([[String: Any]]) -> Void)?
    var onToolCancel: (([String]) -> Void)?
    var onGoAway: (() -> Void)?
    var onClosed: ((String?) -> Void)?

    // Closed by the user on one thread, by Google on another.
    @Locked private(set) var resumeHandle: String? = nil
    private(set) var isReady = false
    @Locked private var task: URLSessionWebSocketTask? = nil
    private lazy var session = URLSession(configuration: .default)
    private let sendQueue = DispatchQueue(label: "talaria.live.send")
    private var closedOnPurpose = false

    func connect(ticket: LiveTicket) {
        closedOnPurpose = false
        isReady = false
        var allowed = CharacterSet.urlQueryAllowed
        allowed.remove(charactersIn: "+/=&")
        let token = ticket.token.addingPercentEncoding(withAllowedCharacters: allowed) ?? ticket.token
        guard let url = URL(string: "\(ticket.wsURL)?access_token=\(token)") else {
            onClosed?(L("Adresse Gemini Live invalide."))
            return
        }
        let task = session.webSocketTask(with: url)
        task.maximumMessageSize = 32 * 1024 * 1024
        self.task = task
        task.resume()
        let model = ticket.model.hasPrefix("models/") ? ticket.model : "models/\(ticket.model)"
        send(["setup": ["model": model]])
        receive()
    }

    /// A new session never picks up the previous one.
    func forget() { resumeHandle = nil }

    func close() {
        closedOnPurpose = true
        isReady = false
        task?.cancel(with: .normalClosure, reason: nil)
        task = nil
    }

    // MARK: Sending

    func sendAudio(_ pcm16k: Data) {
        guard isReady else { return }
        send(["realtimeInput": ["audio": ["data": pcm16k.base64EncodedString(), "mimeType": "audio/pcm;rate=16000"]]])
    }

    func sendFrame(_ jpeg: Data) {
        guard isReady else { return }
        send(["realtimeInput": ["video": ["data": jpeg.base64EncodedString(), "mimeType": "image/jpeg"]]])
    }

    /// A typed request: answered like speech.
    func sendText(_ text: String) {
        guard isReady else { return }
        send(["realtimeInput": ["text": text]])
    }

    /// Background context the model reads without answering right away.
    func sendNote(_ text: String) {
        guard isReady else { return }
        send(["clientContent": ["turnComplete": false, "turns": [["role": "user", "parts": [["text": Mask.cover(text)]]]]]])
    }

    func sendToolResponses(_ responses: [[String: Any]]) {
        guard isReady, !responses.isEmpty else { return }
        send(["toolResponse": ["functionResponses": responses.map { one in one.merging(one["response"].map { ["response": Mask.covered($0)] } ?? [:]) { $1 } }]])
    }

    /// Self-test: what would be sent, with no connection.
    var testSent: (([String: Any]) -> Void)? { didSet { isReady = testSent != nil } }

    private func send(_ object: [String: Any]) {
        if let testSent { testSent(object); return }
        guard let data = try? JSONSerialization.data(withJSONObject: object),
              let text = String(data: data, encoding: .utf8) else { return }
        sendQueue.async { [weak self] in
            self?.task?.send(.string(text)) { error in
                if let error { NSLog("Talaria Live: send failed: \(error.localizedDescription)") }
            }
        }
    }

    // MARK: Receiving

    private func receive() {
        guard let task else { return }
        task.receive { [weak self] result in
            guard let self, self.task === task else { return }  // a connection already replaced says nothing more
            switch result {
            case .success(let message):
                switch message {
                case .data(let data): self.handle(data)
                case .string(let text): self.handle(Data(text.utf8))
                @unknown default: break
                }
                self.receive()
            case .failure(let error):
                let wasOpen = !self.closedOnPurpose
                self.isReady = false
                if wasOpen {
                    // Google says why in its closing words; the socket error alone never does.
                    let reason = task.closeReason.flatMap { String(data: $0, encoding: .utf8) } ?? ""
                    Trace.log("GEMINI connexion fermée, code \(task.closeCode.rawValue) : \(reason.isEmpty ? error.localizedDescription : reason)")
                    self.onClosed?(reason.isEmpty ? error.localizedDescription : reason)
                }
            }
        }
    }

    private func handle(_ data: Data) {
        guard let frame = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return }
        if frame["setupComplete"] != nil, !isReady {
            isReady = true
            onReady?()
        }
        if let update = frame["sessionResumptionUpdate"] as? [String: Any],
           (update["resumable"] as? Bool) == true, let handle = update["newHandle"] as? String, !handle.isEmpty {
            resumeHandle = handle
        }
        if frame["goAway"] != nil { onGoAway?() }
        if let call = frame["toolCall"] as? [String: Any], let calls = call["functionCalls"] as? [[String: Any]] {
            onToolCalls?(calls)
        }
        if let cancel = frame["toolCallCancellation"] as? [String: Any], let ids = cancel["ids"] as? [String] {
            onToolCancel?(ids)
        }
        guard let content = frame["serverContent"] as? [String: Any] else { return }
        if (content["interrupted"] as? Bool) == true { onInterrupted?() }
        if let input = content["inputTranscription"] as? [String: Any], let text = input["text"] as? String, !text.isEmpty {
            onUserText?(text)
        }
        if let turn = content["modelTurn"] as? [String: Any], let parts = turn["parts"] as? [[String: Any]] {
            for part in parts {
                guard let inline = part["inlineData"] as? [String: Any],
                      let mime = inline["mimeType"] as? String, mime.hasPrefix("audio/pcm"),
                      let b64 = inline["data"] as? String, let audio = Data(base64Encoded: b64) else { continue }
                onAudio?(audio)
            }
        }
        if let output = content["outputTranscription"] as? [String: Any], let text = output["text"] as? String, !text.isEmpty {
            onModelText?(text)
        }
        if (content["turnComplete"] as? Bool) == true { onTurnComplete?() }
    }
}

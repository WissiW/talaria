import AppKit
import WebKit

/// GPT-Live, the voice of a Talaria session, over WebRTC. macOS has WebRTC only inside WebKit, so the
/// call runs in a tiny page hosted in the pill (the same way Hermes's desktop app runs GPT-Live):
/// microphone in and speech out with WebKit's echo cancellation, and the `oai-events` data channel for
/// the session's events. Hermes opens the session on the user's account (the brain asks for it, on the
/// Hermes subscription by default); the app only ever holds the WebRTC answer.
///
/// GPT-Live runs in client delegation: it decides when the user asked for something and announces a
/// delegation; Talaria's brain does the work and hands back the sentence the voice says.
final class GPTLive: NSObject, Voice, WKScriptMessageHandler, WKUIDelegate, WKNavigationDelegate {
    var onOffer: ((String) -> Void)?
    var onReady: (() -> Void)?
    var onUserText: ((String) -> Void)?
    var onVoiceText: ((String) -> Void)?
    var onDelegation: ((String) -> Void)?
    var onClosed: ((String?) -> Void)?
    var onError: ((String) -> Void)?
    var onState: ((String) -> Void)?   // WebRTC connection states, for diagnostics
    var onLevels: ((Double, Double) -> Void)?   // microphone and voice loudness, ten times a second (RMS, 0-1)
    var onReconnecting: ((Bool) -> Void)?       // the connection dropped and may come back (true), or came back
    private var dropped = 0                      // which drop the grace timer is about

    /// Without the microphone (self-test): the call still connects, with a receive-only audio line.
    var withMicrophone = true
    /// Off only for the self-test that speaks to the mic through the Mac's own speakers.
    var echoCancellation = true
    /// Talaria's own, for a session Hermes opened with its own: sent before anything else is said.
    var instructions: [String] = []
    private(set) var view: WKWebView?
    private var eventCount = 0
    private var closing = false
    private var ready = false

    // MARK: Lifecycle (main thread)

    func load() {
        dispatchPrecondition(condition: .onQueue(.main))
        if view != nil { tearDown() }  // the call before, still closing
        closing = false
        ready = false
        instructions = []
        let configuration = WKWebViewConfiguration()
        configuration.mediaTypesRequiringUserActionForPlayback = []
        configuration.userContentController.add(WeakScriptHandler(self), name: "talaria")
        let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 2, height: 2), configuration: configuration)
        web.navigationDelegate = self
        web.uiDelegate = self
        view = web
        // An https origin makes the page a secure context, which the microphone requires. Nothing is fetched.
        web.loadHTMLString(GPTLive.page, baseURL: URL(string: "https://talaria.invalid/"))
    }

    /// Our WebRTC answer from Hermes.
    func answer(_ sdp: String) {
        call("answerCall(\(GPTLive.literal(sdp)))")
    }

    func close() {
        DispatchQueue.main.async {
            guard self.view != nil, !self.closing else { return }
            self.closing = true
            self.send(["type": "session.close"])
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { if self.closing { self.tearDown() } }
        }
    }

    private func tearDown() {
        call("endCall()")
        view?.configuration.userContentController.removeScriptMessageHandler(forName: "talaria")
        view?.removeFromSuperview()
        view = nil
    }

    /// Kept from one call to the next: each call is a new page, with a new microphone.
    private(set) var muted = false
    func setMuted(_ muted: Bool) {
        self.muted = muted
        call("setMuted(\(muted))")
    }

    /// The voice is not heard for now, though it goes on.
    private(set) var silent = false
    func setSilent(_ silent: Bool) {
        self.silent = silent
        call("setSilent(\(silent))")
    }

    // MARK: Talking to GPT-Live

    /// Words the voice says next, for a delegation (or for the conversation when `delegation` is nil).
    func speak(_ text: String, delegation: String?) {
        let clean = Mask.cover(text).trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { return }
        for chunk in GPTLive.chunks(clean, limit: 900) {
            send(["type": "session.commentary.append", "content": chunk,
                  "delegation_id": delegation ?? NSNull(), "event_id": nextEventID("say")])
        }
    }

    /// Quiet context for the voice (not said aloud): what Talaria is doing.
    func note(_ text: String, delegation: String?) {
        send(["type": "session.thinking.append", "content": String(Mask.cover(text).prefix(900)),
              "delegation_id": delegation ?? NSNull(), "event_id": nextEventID("think")])
    }

    // It hears all along, and is cut by whoever talks over it.
    func cut() {}
    func listen() {}

    private func nextEventID(_ kind: String) -> String {
        eventCount += 1
        return "talaria_\(kind)_\(eventCount)"
    }

    /// Self-test: what is sent.
    var testSends: (([String: Any]) -> Void)?
    func testEvent(_ raw: String) { handle(raw) }

    private func send(_ event: [String: Any]) {
        testSends?(event)
        guard let data = try? JSONSerialization.data(withJSONObject: event),
              let json = String(data: data, encoding: .utf8) else { return }
        call("sendEvent(\(GPTLive.literal(json)))")
    }

    private func call(_ script: String) {
        DispatchQueue.main.async {
            self.view?.evaluateJavaScript(script + "; true", completionHandler: nil)
        }
    }

    /// No connection, or macOS keeps the app off the network: the page cannot tell which.
    static var noRoute: String {
        L("La voix n'a pas de réseau. Vérifie ta connexion Internet. Si elle marche, autorise Talaria Live pour le Micro et le Réseau local (Réglages Système → Confidentialité et sécurité), puis relance.")
    }

    // MARK: WebKit

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        call("setMuted(\(muted)); setSilent(\(silent)); startCall(\(withMicrophone), \(echoCancellation))")
    }

    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(type == .microphone ? .grant : .deny)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        if !closing { onClosed?(L("Le moteur audio s'est arrêté.")) }
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any], let kind = body["type"] as? String else { return }
        switch kind {
        case "offer":
            guard let sdp = body["sdp"] as? String else { return }
            // No route at all: say so at once, instead of hanging.
            if !sdp.contains("a=candidate:") {
                onError?(GPTLive.noRoute)
                return
            }
            onOffer?(sdp)
        case "event":
            if let raw = body["data"] as? String { handle(raw) }
        case "state":
            let state = body["state"] as? String ?? ""
            onState?(state)
            if state == "failed", !closing { onClosed?(L("Connexion GPT-Live perdue.")) }
            // A brief drop (Wi-Fi changing, a sleep of the network) often comes back by itself: give it 5 s.
            if state == "disconnected", !closing {
                dropped += 1
                let mine = dropped
                onReconnecting?(true)
                DispatchQueue.main.asyncAfter(deadline: .now() + 5) {
                    guard mine == self.dropped, !self.closing, self.view != nil else { return }
                    self.onClosed?(L("Connexion GPT-Live perdue."))
                }
            }
            if state == "connected", dropped > 0 {
                dropped += 1  // the drop is over: its timer does nothing
                onReconnecting?(false)
            }
        case "closed":
            if !closing { onClosed?(L("Connexion GPT-Live fermée.")) }
        case "levels":
            onLevels?((body["mic"] as? Double) ?? 0, (body["voice"] as? Double) ?? 0)
        case "error":
            let text = body["message"] as? String ?? "erreur"
            if !closing { onError?(text) }
        default:
            break
        }
    }

    private func handle(_ raw: String) {
        guard let event = (try? JSONSerialization.jsonObject(with: Data(raw.utf8))) as? [String: Any],
              let type = event["type"] as? String else { return }
        switch type {
        case "session.started":
            if !ready {
                ready = true
                for part in instructions {
                    send(["type": "session.instructions.append", "content": part, "delegation_id": NSNull(), "event_id": nextEventID("rules")])
                }
                onReady?()
            }
        case "session.input_transcript.delta":
            if let delta = event["delta"] as? String, !delta.isEmpty { onUserText?(delta) }
        case "session.output_transcript.delta":
            if let delta = event["delta"] as? String, !delta.isEmpty { onVoiceText?(delta) }
        case "session.delegation.created":
            if let delegation = event["delegation"] as? [String: Any], let id = delegation["id"] as? String {
                onDelegation?(id)
            }
        case "session.closed":
            let reason = event["reason"] as? String
            if !closing { onClosed?(reason.map { L("Session GPT-Live terminée (%@).", $0) }) }
            let page = view
            DispatchQueue.main.async { if self.view === page { self.tearDown() } }   // the next call may have its own by then
        case "error":
            let error = event["error"] as? [String: Any]
            let code = error?["code"] as? String ?? ""
            if code == "context_injection_incomplete" { return }
            onError?((error?["message"] as? String) ?? L("Erreur GPT-Live"))
        default:
            break
        }
    }

    // MARK: Helpers

    /// A JavaScript string literal (JSON-escaped).
    static func literal(_ text: String) -> String {
        guard let data = try? JSONSerialization.data(withJSONObject: [text]),
              let array = String(data: data, encoding: .utf8) else { return "\"\"" }
        return String(array.dropFirst().dropLast())
    }

    static func chunks(_ text: String, limit: Int) -> [String] {
        guard text.count > limit else { return [text] }
        var pieces: [String] = []
        var current = ""
        for sentence in text.split(separator: " ", omittingEmptySubsequences: false) {
            if current.count + sentence.count + 1 > limit, !current.isEmpty {
                pieces.append(current)
                current = ""
            }
            current += (current.isEmpty ? "" : " ") + sentence
        }
        if !current.isEmpty { pieces.append(current) }
        return pieces
    }

    static let page = """
    <!doctype html><html><head><meta charset="utf-8"></head><body><audio id="a" autoplay></audio><script>
    const post = m => window.webkit.messageHandlers.talaria.postMessage(m);
    let pc = null, dc = null, mic = null, muted = false;
    window.onerror = (msg) => post({type: 'error', message: String(msg)});
    let ctx = null, micMeter = null, voiceMeter = null;
    function meter(stream) {
      try {
        if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
        if (ctx.state !== 'running') ctx.resume().catch(() => {});
        const a = ctx.createAnalyser(); a.fftSize = 512;
        ctx.createMediaStreamSource(stream).connect(a);
        return a;
      } catch (e) { return null; }
    }
    function rms(a) {
      if (!a) return 0;
      const d = new Float32Array(a.fftSize); a.getFloatTimeDomainData(d);
      let s = 0; for (let i = 0; i < d.length; i += 2) s += d[i] * d[i];
      return Math.sqrt(s / (d.length / 2));
    }
    // How loud the user and the voice are: the sphere moves with them, and a pause in the words is told from a pause
    // in the voice.
    setInterval(() => {
      if (!pc) return;
      const m = rms(micMeter), v = rms(voiceMeter);
      if (m > 0.002 || v > 0.002) post({type: 'levels', mic: m, voice: v});
    }, 100);
    async function startCall(withMic, aec) {
      try {
        pc = new RTCPeerConnection();
        const audio = document.getElementById('a');
        pc.ontrack = e => {
          const stream = new MediaStream([e.track]);
          audio.srcObject = stream; audio.play().catch(() => {});
          voiceMeter = meter(stream);
        };
        pc.onconnectionstatechange = () => post({type: 'state', state: pc.connectionState});
        if (withMic) {
          mic = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: aec !== false, noiseSuppression: aec !== false, autoGainControl: true}});
          mic.getAudioTracks().forEach(t => { t.enabled = !muted; pc.addTrack(t, mic); });
          micMeter = meter(mic);
        } else {
          pc.addTransceiver('audio', {direction: 'sendrecv'});
        }
        dc = pc.createDataChannel('oai-events');
        dc.onmessage = e => post({type: 'event', data: String(e.data)});
        dc.onopen = () => post({type: 'open'});
        dc.onclose = () => post({type: 'closed'});
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        await new Promise(resolve => {
          if (pc.iceGatheringState === 'complete') return resolve();
          const t = setTimeout(resolve, 3000);
          pc.addEventListener('icegatheringstatechange', () => {
            if (pc.iceGatheringState === 'complete') { clearTimeout(t); resolve(); }
          });
        });
        post({type: 'offer', sdp: pc.localDescription.sdp});
      } catch (e) { post({type: 'error', message: /^Not(Allowed|Found|Readable)Error$/.test((e && e.name) || '') ? 'no-mic' : String((e && e.message) || e)}); }
    }
    async function answerCall(sdp) {
      try { await pc.setRemoteDescription({type: 'answer', sdp: sdp}); }
      catch (e) { post({type: 'error', message: String((e && e.message) || e)}); }
    }
    function sendEvent(json) { if (dc && dc.readyState === 'open') { dc.send(json); return true; } return false; }
    function setMuted(m) { muted = m; if (mic) mic.getAudioTracks().forEach(t => { t.enabled = !m; }); }
    function setSilent(s) { document.getElementById('a').muted = s; }
    function endCall() {
      try { if (mic) mic.getTracks().forEach(t => t.stop()); if (pc) pc.close(); if (ctx) ctx.close(); } catch (e) {}
      pc = null; dc = null; mic = null; ctx = null; micMeter = null; voiceMeter = null;
    }
    </script></body></html>
    """
}

/// WKUserContentController keeps its handlers strongly: this breaks the cycle.
private final class WeakScriptHandler: NSObject, WKScriptMessageHandler {
    weak var target: WKScriptMessageHandler?
    init(_ target: WKScriptMessageHandler) { self.target = target }
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        target?.userContentController(controller, didReceive: message)
    }
}

import Foundation

/// Holds a request's first action until the voice confirms the request (or lets it go): Talaria starts
/// thinking on the user's words, but only acts on small talk once GPT-Live has decided it was a request.
final class Gate {
    private let condition = NSCondition()
    private var state = 0  // 0 waiting, 1 open, -1 closed

    func open() {
        condition.lock()
        if state == 0 { state = 1 }
        condition.broadcast()
        condition.unlock()
    }

    func close() {
        condition.lock()
        if state == 0 { state = -1 }
        condition.broadcast()
        condition.unlock()
    }

    var isWaiting: Bool {
        condition.lock(); defer { condition.unlock() }
        return state == 0
    }

    var isOpen: Bool {
        condition.lock(); defer { condition.unlock() }
        return state == 1
    }

    /// True when the gate opened before the deadline.
    func wait(until deadline: Date) -> Bool {
        condition.lock()
        defer { condition.unlock() }
        while state == 0 {
            if !condition.wait(until: deadline) { break }
        }
        return state == 1
    }
}

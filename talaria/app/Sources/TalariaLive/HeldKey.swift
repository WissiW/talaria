import Foundation

/// One key, two doors: let go at once it is the short press; kept down, Talaria listens until it is let go. The time is
/// given to it, so that every case can be tried.
final class HeldKey {
    enum Step: Equatable {
        case pressed
        /// Then one of these: a short press, or a hold and its end.
        case short, hold, released
        /// Down for a minute, so nobody is holding it; or the person is no longer there.
        case stuck, dropped
    }

    static let short = 0.4, longest = 60.0
    /// Let go before this and not a word: a short press, held a little long. The microphone opens at 0.4 s and hears a tenth or two
    /// later, and a word takes a third of a second: who has something to say is still holding it.
    static let brief = 1.0
    var tell: (Step) -> Void = { _ in }

    private var since: TimeInterval?
    /// When it last went down.
    private(set) var began: TimeInterval = 0
    private(set) var holding = false
    /// How long the last press was, once it is over.
    private(set) var lasted: TimeInterval = 0
    private var seen = false                // read down at least once: what is read of it can be trusted
    private var upSince: TimeInterval?      // read up, and nobody said it was let go
    private var spent = false               // over, and still down: it starts nothing until it comes up

    /// It has to be looked at.
    var active: Bool { since != nil || spent && seen }

    func down(_ now: TimeInterval) {
        if since != nil || spent {
            if seen { return }  // the same press, said again
            if since != nil { end(.dropped, now) }  // it came up without a word: what was heard since is nobody's
        }
        (since, began) = (now, now)
        (holding, seen, upSince, spent) = (false, false, nil, false)
        tell(.pressed)
    }

    func up(_ now: TimeInterval) {
        spent = false
        guard let since else { return }
        if now - since < HeldKey.short { return end(.short, now) }
        if !holding { holding = true; tell(.hold) }
        end(.released, now)
    }

    /// Several times a second while `active`. `isDown`: the key itself, read on the keyboard: its release can go untold.
    func tick(_ now: TimeInterval, isDown: Bool) {
        if isDown { seen = true; upSince = nil } else if seen {
            let first = upSince ?? now
            upSince = first
            if now - first >= 0.1 { return up(first) }
        }
        guard let since else { return }
        if holding, now - since >= HeldKey.longest { spent = true; return end(.stuck, now) }
        if !holding, upSince == nil, now - since >= HeldKey.short { holding = true; tell(.hold) }
    }

    /// The screen is locked, the Mac sleeps, or nobody is left to do what would be asked.
    func drop(_ now: TimeInterval) {
        guard since != nil else { return }
        spent = true
        end(.dropped, now)
    }

    private func end(_ step: Step, _ now: TimeInterval) {
        lasted = now - (since ?? now)
        since = nil
        holding = false
        upSince = nil
        tell(step)
    }
}

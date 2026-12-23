import EventKit
import Foundation

/// The Mac's Calendar, for « j'ai quoi cet après-midi ? ». Read only when the brain asks, never written. macOS asks the user for the
/// access at that first question. The titles go to the brain, for its sentence, and nowhere else from here.
final class Agenda {
    struct Event {
        var title: String, start: Date, end: Date, allDay = false
        var own = true   // false: a public holiday or a birthday, that macOS puts in everybody's calendar
    }

    /// The Mac's Calendar, or a stand-in for the self-test.
    struct Store {
        var access: () -> Bool?   // nil: the user has not been asked yet
        var ask: (@escaping (Bool) -> Void) -> Void
        var events: (Date, Date) -> [Event]
    }

    private let store: Store
    private let queue = DispatchQueue(label: "talaria.agenda", qos: .userInitiated)
    private var used = false   // something of theirs was found there once (on the queue)
    private let lock = NSLock()
    private var askedUntil = Date.distantPast
    /// macOS is asking the user for the access, or was a moment ago: the click that answered may be told late.
    var asking: Bool { lock.withLock { Date() < askedUntil } }

    init(_ store: Store = .mac) { self.store = store }

    /// The brain's `agenda` message (brain.py), always answered: it waits for that. Off the path of its other messages, for macOS may
    /// be asking the user meanwhile. `wanted`: false once the request was stopped, and macOS asks nothing for it.
    func answer(_ message: [String: Any], wanted: @escaping () -> Bool, _ send: @escaping ([String: Any]) -> Void) {
        queue.async {
            let id = message["id"] as? String ?? "", began = Date(), found = self.look(message, wanted)
            let ms = Int(Date().timeIntervalSince(began) * 1000)
            Trace.log("AGENDA \(id) : \(found["why"] as? String ?? "\((found["events"] as? [Any])?.count ?? 0) événements") en \(ms) ms")
            send(found.merging(["type": "agenda", "id": id]) { $1 })
        }
    }

    private func look(_ message: [String: Any], _ wanted: () -> Bool) -> [String: Any] {
        let iso = ISO8601DateFormatter()
        guard let from = iso.date(from: message["from"] as? String ?? ""), let to = iso.date(from: message["to"] as? String ?? ""), wanted() else { return ["why": "failed"] }
        guard store.access() ?? asked() else { return ["why": "refused"] }
        let found = store.events(from, to), season = 180 * 86_400.0
        // Nothing of theirs for months: they keep it elsewhere (on the web, on their phone), and « rien de prévu » would be false.
        used = used || found.contains(where: \.own) || store.events(from - season, to + season).contains(where: \.own)
        guard used else { return ["why": "none"] }
        return ["events": found.map(Self.told)]
    }

    private func asked() -> Bool {
        let answered = DispatchSemaphore(value: 0), yes = Box(false)
        lock.withLock { askedUntil = .distantFuture }
        store.ask { yes.value = $0; answered.signal() }
        answered.wait()
        lock.withLock { askedUntil = Date() + 0.5 }
        return yes.value
    }

    /// As agenda.py reads it: times with their offset; a whole day as a date, up to the day after its last.
    private static func told(_ event: Event) -> [String: Any] {
        let days = Calendar(identifier: .gregorian), form = DateFormatter()
        form.locale = Locale(identifier: "en_US_POSIX")
        form.dateFormat = event.allDay ? "yyyy-MM-dd" : "yyyy-MM-dd'T'HH:mm:ssxxx"
        var end = event.end
        if event.allDay {   // macOS ends it one second before midnight
            let last = days.startOfDay(for: max(event.start, event.end - 1))
            end = days.date(byAdding: .day, value: 1, to: last) ?? event.end
        }
        return ["title": event.title, "start": form.string(from: event.start), "end": form.string(from: end), "all_day": event.allDay]
    }
}

extension Agenda.Store {
    /// The only code that touches the user's calendar. No self-test comes here.
    static let mac = Agenda.Store(
        access: {
            switch EKEventStore.authorizationStatus(for: .event) {
            case .fullAccess: return true
            case .notDetermined, .writeOnly: return nil
            default: return false
            }
        },
        ask: { done in
            let calendar = EKEventStore()
            calendar.requestFullAccessToEvents { granted, _ in withExtendedLifetime(calendar) { done(granted) } }
        },
        events: { from, to in
            let calendar = EKEventStore()   // a new one: one opened before the access was given stays empty
            return calendar.events(matching: calendar.predicateForEvents(withStart: from, end: to, calendars: nil)).filter { event in
                event.status != .canceled && event.attendees?.first(where: \.isCurrentUser)?.participantStatus != .declined
            }.map { event in
                let shared = event.calendar.map { $0.type == .birthday || $0.type == .subscription || $0.isSubscribed } ?? false
                return Agenda.Event(title: event.title ?? "", start: event.startDate, end: event.endDate, allDay: event.isAllDay, own: !(shared && event.isAllDay))
            }
        })
}

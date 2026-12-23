import Foundation

/// The plan of the request under way, as the user reads it: its stages and where each one stands. The same rules as
/// the companion (lib/plan.js). A stage is ticked only when its latest actions worked; `unsure` when the request went on
/// with nothing to prove it.
struct Plan: Equatable {
    enum State: String { case todo, doing, done, skipped, unsure, failed }
    struct Stage: Identifiable, Equatable {
        let id: Int
        let text: String
        var state = State.todo
        var tried = false  // an action ran for it
        var settled: Bool { state == .done || state == .skipped || state == .unsure }
    }

    private static let kept = 8  // stages shown at most, the oldest go first

    private(set) var request = ""
    private(set) var stages: [Stage] = []
    private(set) var why = ""         // under the stage it came with, gone when the next one starts
    private var reason = ""           // the same, before an action has started that stage
    private var numbered: [Int] = []  // the stage behind each number the brain uses
    private var current: Int?
    private var worked: Bool?         // the latest action of the current stage; nil when none ended or nothing proves it
    private var went = false          // it ended, with nothing to prove it
    private var fresh = true          // no action yet since the plan came
    private var count = 0

    private static func plain(_ text: String) -> String { text.split(whereSeparator: \.isWhitespace).joined(separator: " ") }
    private static func key(_ text: String) -> String { plain(text).lowercased() }
    private func at(_ id: Int?) -> Int? { stages.firstIndex { $0.id == id } }

    /// The plan as the brain now sees it. Stages already done stay, even reworded or left out.
    mutating func update(_ request: String, _ items: [String], why: String = "") {
        if request != self.request { self = Plan(); self.request = request }
        let wanted = items.map(Self.key)
        if let now = at(current), stages[now].state == .doing, !wanted.contains(Self.key(stages[now].text)) { settle() }
        var taken = Set<Int>()
        var next: [Stage] = []
        for (i, text) in items.enumerated() {
            var stage = stages.first { !taken.contains($0.id) && Self.key($0.text) == wanted[i] }
            // Reworded, not left out: only when the plan is at least as long as the one before.
            if stage == nil, items.count >= numbered.count, i < numbered.count, let before = at(numbered[i]).map({ stages[$0] }),
               before.settled, !taken.contains(before.id), !wanted.contains(Self.key(before.text)) { stage = before }
            if stage == nil { count += 1 }
            let kept = stage ?? Stage(id: count, text: Self.plain(text))
            taken.insert(kept.id)
            next.append(kept)
        }
        stages = Array((stages.filter { $0.settled && !taken.contains($0.id) } + next).suffix(Self.kept))
        numbered = next.map(\.id)
        self.why = ""
        reason = why
        fresh = true
    }

    /// An action for this stage (numbered from 1) starts.
    mutating func begins(_ part: Int) {
        guard numbered.indices.contains(part - 1), at(numbered[part - 1]) != nil else { return }
        let id = numbered[part - 1]
        if fresh { skip(before: id); why = reason } else if current != id { why = "" }
        fresh = false
        if current != id { settle() }
        current = id
        worked = nil
        went = false
        if let now = at(id) { stages[now].state = .doing; stages[now].tried = true }
    }

    /// It ended; nil when the user stopped it; nil and `went` when it ran and nothing proves it: the brain looks at the
    /// screen, the stage is still under way.
    mutating func ended(_ ok: Bool?, went: Bool = false) {
        guard let now = at(current), stages[now].state == .doing else { return }
        worked = ok
        if ok == false { stages[now].state = .failed }
        if ok == nil { self.went = went; if !went { stages[now].state = .todo } }
    }

    mutating func finish() {
        settle()
        if let current { skip(before: current) }
        why = ""
    }

    private mutating func settle() {
        guard let now = at(current), stages[now].state == .doing else { return }
        stages[now].state = worked == true ? .done : went ? .unsure : .todo
    }

    private mutating func skip(before id: Int) {
        for index in stages.indices {
            if stages[index].id == id { break }
            if stages[index].state == .todo { stages[index].state = stages[index].tried ? .unsure : .skipped }
        }
    }
}

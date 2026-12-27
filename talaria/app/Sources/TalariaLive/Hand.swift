import AppKit
import ApplicationServices

/// A control of the page, or of the window, they spoke of: as it was then, or one that a step is to make appear.
struct Place: Equatable {
    enum Kind { case box, button, tick }
    let id: Int, kind: Kind, name: String
    /// A button that was off right after this box, which was empty: it is that box's own.
    var box: Int? = nil
}

/// One thing the hand does there.
enum Step: Equatable {
    case write(String, Place)            // a text, in an empty box
    case press(Place)                    // a button
    case wait(Place)                     // until it is there: nothing was called so before, and it goes by this id from there on
    case read(Place, String)             // the box holds this; one to tick is "on"
}

/// The page or the window acted on, kept since they spoke of it. Never on the main thread.
protocol Paper: AnyObject {
    var site: String { get }     // the page's host, or the app: all that is traced of it
    var name: String { get }     // its title then
    var places: [Place] { get }  // what was there then
    /// Its app is in front: what they do with their own hands now goes there.
    var front: Bool { get }
    /// Why nothing more may be done, read now: locked, protected, no longer the same page, or no longer shown once it was.
    func stop() -> Hand.Why?
    /// Nil: it is the page its window shows.
    func show() -> Hand.Why?
    /// Gives it the keyboard inside its window. A covered page then tells the truth again.
    func aim(_ place: Int)
    /// The same truth, and the keyboard stays where it is.
    func nudge(_ place: Int)
    /// The app itself says that the keys go to this box.
    func has(_ place: Int) -> Bool
    /// What a box holds, "on" or "off" for one to tick; nil when it cannot be read.
    func text(_ place: Int) -> String?
    /// It has left the page, which is still theirs.
    func gone(_ place: Int) -> Bool
    /// The boxes that hold a text, where nothing is searched: -1 for one that is not among the places.
    func filled() -> Set<Int>
    /// In one piece. False: its app did not take the keyboard for this box, and not a letter left.
    func type(_ text: String) -> Bool
    /// That text has left its app for the page: it gets there before anything asked of them after it.
    var landed: Bool { get }
    /// The button is there by the same name, and can be pressed.
    func lit(_ place: Int) -> Bool
    /// It says itself that it can be pressed. One that is off, or not there yet, may say nothing: another button then speaks for its app.
    func pressable(_ place: Int) -> Bool
    func press(_ place: Int)
    /// Asks its app for all it can say, then puts that back as it was.
    func full(_ on: Bool)
    /// One control, and one alone, is called so now: it is kept under this id.
    func find(_ place: Place) -> Bool
    /// The tab they had is shown again, and the keyboard is back where they left it, unless they chose another place meanwhile.
    func giveBack()
}

/// Acts in a page or a window behind: writes, presses, waits, reads back. No model takes part, no app comes in front, the pointer
/// and the clipboard are left alone.
enum Hand {
    /// Why it stopped.
    enum Why: String {
        case away        // out of reach now: another window of its app has the keyboard, its tab did not come
        case yours       // they are in its app with their own hands: they came back to it, or they never stop typing there
        case gone        // the page, or the box, is no longer there, or no longer the same
        case taken       // the box already held a text
        case astray      // the text was typed, and the box is still empty
        case mixed       // the box holds something else
        case stuck       // the button stays off
        case deaf        // it never says that it can be pressed: asked to press it, its app would answer yes and do nothing
        case missing     // what was to appear did not, or not alone
        case refused     // nothing this hand may do: no yes on these very steps, a card number, a line break, a box that was not shown
        case stopped, locked, protected
    }
    enum Outcome: Equatable {
        case done                  // all of it, and what came of it was seen
        case unsure                // the last button was pressed and nothing shows what came of it: it is never pressed again
        case not(Why, done: Int)   // how many steps were begun, this one too if its text was typed or its button pressed
    }

    /// The self-test puts its own.
    struct Clock {
        var now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }
        var sleep: (TimeInterval) -> Void = { Thread.sleep(forTimeInterval: $0) }
    }

    /// Their tab is away for no longer than this.
    static let most = 3.0

    /// `agreed`: the steps as they were shown to the person, who said yes; none when nothing was asked. `touched`: they typed or
    /// clicked since then; `stopped`: they said stop; `still`: what this button would say yes to has not changed. Not on the main thread.
    static func act(_ steps: [Step], agreed: [Step] = [], on paper: Paper, touched: @escaping (TimeInterval) -> Bool, stopped: @escaping () -> Bool,
                    still: @escaping (Place) -> Bool = { _ in true }, clock: Clock = Clock()) -> Outcome {
        guard fit(steps, paper.places), agreed == steps || !asks(steps) else {
            Trace.log("MAIN \(paper.site) : \(Why.refused.rawValue), 0 ms")
            return .not(.refused, done: 0)
        }
        return Gesture(paper, touched, stopped, still, clock).run(steps)
    }

    /// The same text for whoever reads it: accents in one piece or two, no-break spaces, blanks at both ends, and there the signs that
    /// show nothing, one of which some editors keep in an empty box. Nothing else.
    static func same(_ a: String, _ b: String) -> Bool {
        let plain = { (text: String) in
            text.replacingOccurrences(of: "[\u{a0}\u{202f}]", with: " ", options: .regularExpression)
                .trimmingCharacters(in: .whitespacesAndNewlines.union(CharacterSet(charactersIn: "\u{feff}\u{200b}\u{2060}"))).precomposedStringWithCanonicalMapping
        }
        return plain(a) == plain(b)
    }

    // MARK: What needs their yes

    /// A press may send, publish or turn something on, whatever the name of its button. Only a text in an empty box goes without their yes.
    static func asks(_ steps: [Step]) -> Bool { steps.contains { if case .press = $0 { return true } else { return false } } }

    private static func leaves(_ name: String) -> Bool {
        // The rules read a name without its punctuation: « J'accepte » is « j accepte ».
        let plain = fold(name).replacingOccurrences(of: "[^a-z0-9]+", with: " ", options: .regularExpression).trimmingCharacters(in: .whitespaces)
        return SafetyGuard().confirmWord(in: name) != nil || ["sends", "accepts", "allows"].contains { Settings.shared.rules.consent[$0]?.found(in: plain) ?? false }
    }

    /// Steps this hand can do on these controls: the ones that are there, or that a step waits for.
    static func fit(_ steps: [Step], _ places: [Place]) -> Bool {
        var there = places, held: Set<Int> = [], written = false
        return !steps.isEmpty && steps.allSatisfy { step in
            switch step {
            case .write(let text, let box):
                (held, written) = (held.union([box.id]), true)
                // A line break or a tab may press a button by itself. What joins the parts of an emoji is no such thing.
                let keys = CharacterSet.controlCharacters.union(.newlines).subtracting(CharacterSet(charactersIn: "\u{200c}\u{200d}"))
                return box.kind == .box && there.contains(box) && !same(text, "") && text.rangeOfCharacter(from: keys) == nil
                    && SafetyGuard.paymentSecret(in: text) == nil
            case .press(let place):
                guard there.contains(place), place.kind == .button else { return false }
                if let box = place.box, held.contains(box) { return true }
                // A yes is on a name: one button alone has it. And what publishes is the box's own button, that its text turned on.
                return there.filter { $0.kind == .button && $0.name == place.name }.count == 1 && (!written || !leaves(place.name))
            case .wait(let place):
                // One that was already called so could be taken for it; not the button of a box that comes with it.
                let own = place.box.map { box in there.contains { $0.id == box } } ?? false
                guard !place.name.isEmpty, !there.contains(where: { $0.id == place.id || !own && $0.kind == place.kind && $0.name == place.name }) else { return false }
                there.append(place)
                return true
            case .read(let place, _):
                held.insert(place.id)
                return place.kind != .button && there.contains(place)
            }
        }
    }

    // MARK: The gesture

    private enum End: Error { case why(Why), unsure }

    private final class Gesture {
        private let paper: Paper, touched: (TimeInterval) -> Bool, stopped: () -> Bool, still: (Place) -> Bool, clock: Clock
        private var since: TimeInterval?, inFront = false     // when the page was first moved, and whether they were in its app then
        private var limit: TimeInterval
        private var held: [(box: Place, text: String, typed: Bool)] = []   // read in its box, since the last button
        private var shown: Set<Int> = []                      // every box whose text they agreed to
        private var begun = 0, pressed: Int?, given = false, asked = false

        init(_ paper: Paper, _ touched: @escaping (TimeInterval) -> Bool, _ stopped: @escaping () -> Bool, _ still: @escaping (Place) -> Bool, _ clock: Clock) {
            (self.paper, self.touched, self.stopped, self.still, self.clock) = (paper, touched, stopped, still, clock)
            limit = clock.now() + Hand.most
        }

        func run(_ steps: [Step]) -> Outcome {
            var began = clock.now()
            func trace(_ what: String) {
                Trace.log("MAIN \(paper.site) : \(what), \(Int((clock.now() - began) * 1000)) ms")
                began = clock.now()
            }
            do {
                try clear()
                defer { if asked { paper.full(false) } }   // last: a browser may then forget the controls that were kept
                try ready(for: steps)
                if asked { trace("tout demandé") }
                if try pause() { trace("sa pause") }
                limit = clock.now() + Hand.most   // nothing of theirs has moved until now
                defer { giveBack() }
                if let why = paper.show() { throw End.why(why) }
                trace("montrée")
                for (index, step) in steps.enumerated() {
                    try clear()
                    begun = index
                    let next = index + 1 < steps.count ? steps[index + 1] : nil
                    switch step {
                    case .write(let text, let box): try write(text, box); trace("écrit")
                    case .press(let place): try press(place, before: next); trace("pressé")
                    case .wait(let place): try wait(for: place); trace("apparu")
                    case .read(let box, let text): try read(text, box); trace("lu")
                    }
                }
                return .done
            } catch End.why(let why) {
                trace(why.rawValue)
                return .not(why, done: begun)
            } catch {
                trace("pas vu")
                return .unsure
            }
        }

        private func giveBack() {
            if !given { paper.giveBack() }
            given = true
        }

        /// Before each step, and again just before a text leaves or a button is pressed.
        private func clear() throws {
            if let why = paper.stop() { throw End.why(why) }
            if stopped() { throw End.why(.stopped) }
            if let since, paper.front, !inFront || touched(since) { throw End.why(.yours) }
        }

        /// In the app they are typing in, their next letters would go to our page: it waits for a second without a key or a click.
        private func pause() throws -> Bool {
            let end = clock.now() + 20
            var waited = false
            while paper.front, touched(clock.now() - 1) {
                guard clock.now() < end else { throw End.why(.yours) }
                waited = true
                clock.sleep(0.05)
                try clear()
            }
            (since, inFront) = (clock.now(), paper.front)
            return waited
        }

        /// Known before a letter is written: what does not say that it can be pressed answers yes, and does nothing. Some browsers say it
        /// only once asked for all they can say, two seconds later.
        private func ready(for steps: [Step]) throws {
            let presses = steps.compactMap { step -> Int? in if case .press(let place) = step { return place.id } else { return nil } }
            guard !presses.allSatisfy(paper.pressable) else { return }
            asked = true
            paper.full(true)
            let end = clock.now() + 6
            while clock.now() < end {
                clock.sleep(0.05)
                try clear()
                if presses.allSatisfy(paper.pressable) { return }
            }
            throw End.why(.deaf)
        }

        /// Asked again every 50 ms until there is nothing against it, for a second. Each time after an aim: until then a covered page
        /// repeats its old answers. `aims`: 2 when an old answer could be the good one. `typed`: a text is on its way to it. Whatever they
        /// do, nothing is given back before it has landed, or for a second: it goes where the keyboard is.
        private func look(at place: Place, aims: Int = 1, typed: Bool = false, _ against: () -> Why?) throws {
            let second = clock.now() + 1, end = min(second, limit)
            var why = Why.away, aimed = 0, flying = typed
            while clock.now() < (flying ? second : end) {
                paper.aim(place.id)
                aimed += 1
                clock.sleep(0.05)
                if flying, same(paper.text(place.id) ?? "", "") {
                    if paper.landed { try clear() }   // their next letter is not to wait for the page
                    why = against() ?? .astray
                    continue
                }
                flying = false
                try clear()
                let now = against() ?? (clock.now() < limit ? nil : .away)   // an answer that comes too late is none
                guard aimed >= aims else { continue }
                guard let now else { return }
                why = now
            }
            throw End.why(why)
        }

        private func against(_ box: Place, _ text: String) -> Why? {
            guard let now = paper.text(box.id) else { return .gone }
            return same(now, text) ? nil : same(now, "") ? .astray : .mixed
        }

        private func write(_ text: String, _ box: Place) throws {
            try look(at: box, aims: 2) {
                guard let now = paper.text(box.id) else { return .gone }
                // Last: from here to the first letter there is nothing else.
                return !same(now, "") ? .taken : paper.has(box.id) ? nil : .away
            }
            guard paper.type(text) else { throw End.why(.away) }   // once: a second time, it could be there twice
            begun += 1
            try look(at: box, typed: true) { against(box, text) }
            held.append((box, text, true))
        }

        private func read(_ text: String, _ box: Place) throws {
            try look(at: box, aims: 2) { against(box, text).map { $0 == .astray ? .mixed : $0 } }
            held.append((box, text, false))
        }

        private func press(_ place: Place, before next: Step?) throws {
            shown.formUnion(held.map(\.box.id))
            let own = place.box.map(shown.contains) ?? false, typed = held.filter(\.typed).map(\.box), sent = typed.isEmpty ? held.map(\.box).filter { $0.kind == .box } : typed
            // What it could send, read last: the texts are still the ones agreed to, and there is no other.
            try look(at: sent.last ?? place, aims: sent.isEmpty ? 2 : 1) {
                for (box, text, _) in held { if let why = against(box, text) { return why } }
                if !own, !paper.filled().isSubset(of: shown) { return .refused }
                return !paper.lit(place.id) ? .stuck : !paper.pressable(place.id) ? .deaf : still(place) ? nil : .refused
            }
            try push(place)
            held = []
            if case .wait? = next { return }   // what it makes appear is looked for next
            if next == nil { giveBack() }
            // The boxes it sent are empty and stay so, or have left the page; with none, the button is not what it was.
            try see(sent.last ?? place, for: next == nil ? 8 : limit - clock.now()) {
                guard !sent.isEmpty else { return paper.gone(place.id) || paper.text(place.id) != nil && !paper.lit(place.id) }
                return sent.allSatisfy { box in paper.text(box.id).map { same($0, "") } ?? paper.gone(box.id) }
            }
        }

        /// Reading may have taken time: the very last question is whether it is still theirs to do.
        private func push(_ place: Place) throws {
            try clear()
            begun += 1
            paper.press(place.id)   // once, and its answer says nothing: a browser may answer no and have pressed
            pressed = place.id
        }

        /// What came of a press, for a second in a row. Never aimed at: they may be writing in that very page.
        private func see(_ place: Place, for seconds: Double, _ there: () -> Bool) throws {
            let end = clock.now() + seconds
            var since: TimeInterval?
            while clock.now() < end {
                paper.nudge(place.id)
                clock.sleep(0.05)
                guard there() else { since = nil; continue }
                since = since ?? clock.now()
                if clock.now() - since! >= 1 { return }
            }
            throw End.unsure
        }

        private func wait(for place: Place) throws {
            while clock.now() < limit {
                // Not aimed at: a box that has just opened may close when it loses the keyboard. By one already known: this one is not there.
                paper.nudge(pressed ?? held.last?.box.id ?? paper.places.first?.id ?? place.id)
                clock.sleep(0.05)
                try clear()
                if paper.find(place) { return }
            }
            throw End.why(.missing)
        }
    }
}

// MARK: - What the Mac says of them now

extension Hand {
    static func locked() -> Bool { (CGSessionCopyCurrentDictionary() as? [String: Any])?["CGSSessionScreenIsLocked"] as? Bool ?? false }

    /// A real key or a real click since then (ProcessInfo's systemUptime); what an app posts to another is not counted.
    static func touched(since start: TimeInterval) -> Bool {
        let ago = ProcessInfo.processInfo.systemUptime - start
        return came([.keyDown] + clicks, ago)
    }
    private static let clicks = [CGEventType.leftMouseDown, .rightMouseDown, .otherMouseDown]
    private static func came(_ kinds: [CGEventType], _ ago: TimeInterval) -> Bool {
        kinds.contains { CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: $0) < ago }
    }

    /// Their hand is on what takes them to another app: a click just now, ⌘ or ⌃ held. The self-test puts its own.
    static var leaving = { came(clicks, 0.1) || !CGEventSource.flagsState(.hidSystemState).isDisjoint(with: [.maskCommand, .maskControl]) }
}

/// A window of a Mac app, through Accessibility: no private call, no key for all, no pointer, nothing that brings it in front.
class WindowPaper: Paper {
    /// One control, as it is now.
    struct Control {
        let node: AXUIElement, kind: Place.Kind, name: String, lit: Bool
        let text: String?     // Paper.text
        var secret = false    // a password
        var searches = false
        var unread = false    // no control: here are rows that were not read, and may hold anything
    }

    let site: String, name: String
    private(set) var places: [Place] = []
    let window: AXUIElement
    /// A Mac app made of a web page: a text typed in it was never seen to arrive.
    private(set) var isPage = false
    fileprivate let app: NSRunningApplication, root: AXUIElement
    private var kept: [Int: AXUIElement] = [:]
    /// Only while its board is made: what was just read of it is not read again. Never when something is done.
    private var first: (list: [Control], whole: Bool)?

    /// Nil: a protected app, or a browser, whose pages each have their own paper.
    convenience init?(app: NSRunningApplication, window: AXUIElement, reading: Snapper.Reading? = nil) {
        guard !Veil.protects(app), !Veil.browses(app) else { return nil }
        self.init(app, window, site: app.localizedName ?? "", name: Self.text(window, kAXTitleAttribute) ?? "", reading: reading)
    }

    /// The paper of a window, or of its `page`, and what can be done in it. A window is read once for both; whatever is asked of its paper later is read then.
    static func read(_ window: AXUIElement, of app: NSRunningApplication, page: Veil.Page? = nil, asks: Bool = false) -> (paper: WindowPaper, board: Board)? {
        let reading = Snapper.Reading(), paper: WindowPaper?
        if let page { paper = PagePaper(app: app, window: window, page: page, asks: asks) } else { paper = WindowPaper(app: app, window: window, reading: reading) }
        guard let paper, !paper.isPage else { return nil }
        defer { paper.first = nil }
        return (paper, Board(paper, front: ElementMap.front(window, of: app, title: paper.name, reading: reading), web: page != nil))
    }

    fileprivate init(_ app: NSRunningApplication, _ window: AXUIElement, site: String, name: String, asks: Bool = false, reading: Snapper.Reading? = nil) {
        (self.app, self.window, self.site, self.name, self.asks) = (app, window, site, name, asks)
        root = AXUIElementCreateApplication(app.processIdentifier)
        let all = controls(reading: reading), there = all.list.filter { !$0.secret }
        if reading != nil { first = all }
        for (id, control) in there.enumerated() where !control.unread {
            kept[id] = control.node
            var box: Int?
            // Only the first button that is off after an empty box, and before the next one. Never past rows that were not read.
            if control.kind == .button, !control.lit, !there[..<id].contains(where: \.unread),
               let last = there[..<id].lastIndex(where: { $0.kind == .box }), Hand.same(there[last].text ?? "?", ""),
               !there[(last + 1)..<id].contains(where: { $0.kind == .button && !$0.lit }) { box = last }
            places.append(Place(id: id, kind: control.kind, name: control.name, box: box))
        }
    }

    // MARK: Is it still theirs

    /// Asked of the system: an app that was told it is active believes it for a moment.
    var front: Bool { holds || NSWorkspace.shared.frontmostApplication?.processIdentifier == app.processIdentifier }

    /// It has the keyboard of the Mac.
    fileprivate var holds: Bool {
        guard let holder = Self.element(AXUIElementCreateSystemWide(), kAXFocusedApplicationAttribute) else { return false }
        var pid: pid_t = 0
        return AXUIElementGetPid(holder, &pid) == .success && pid == app.processIdentifier
    }

    /// They have it before them.
    fileprivate var looked: Bool { front }

    func stop() -> Hand.Why? { still() }

    fileprivate func still() -> Hand.Why? {
        if Hand.locked() { return .locked }
        if app.isTerminated { return .gone }
        if Veil.protects(app) { return .protected }
        let small = Self.ask(window, kAXMinimizedAttribute)
        if small.error == .invalidUIElement { return .gone }
        return small.error == .cannotComplete || small.value as? Bool == true || app.isHidden ? .away : same()
    }

    /// In a chat, another title is somebody else.
    fileprivate func same() -> Hand.Why? {
        let title = Self.ask(window, kAXTitleAttribute)
        if title.error == .cannotComplete { return .away }
        let now = title.value as? String ?? ""
        if Veil.reason(title: now, browser: false, page: Veil.Page()) != nil { return .protected }
        return Consent.still(now) == Consent.still(name) ? nil : .gone
    }

    func show() -> Hand.Why? {
        keep()
        return nil
    }

    func giveBack() { back() }

    // MARK: Their place in its app

    fileprivate var place: (box: AXUIElement, text: String?, caret: CFTypeRef?)?
    fileprivate var named: AXUIElement?   // the box the app last said that the keys go to
    private var behind = false   // they were in another app when it began
    private var late = false     // asked to give the keyboard to a box of ours, and not yet seen to have done it

    fileprivate var focused: AXUIElement? { Self.element(root, kAXFocusedUIElementAttribute) }

    fileprivate func keep() {
        (behind, named, late) = (!front, nil, false)
        before = behind ? NSWorkspace.shared.frontmostApplication : nil
        place = focused.map { ($0, Self.text($0, kAXValueAttribute), Self.control($0)?.kind == .box ? Self.ask($0, kAXSelectedTextRangeAttribute).value : nil) }
    }

    fileprivate func back() {
        behind = false
        guard let place else { return }
        defer { self.place = nil }
        let limit = Date().addingTimeInterval(1)   // a busy page takes it late
        var given: Date?
        while Date() < limit {
            let now = focused, there = now.map { CFEqual($0, place.box) } ?? false
            // A page that is stuck still says theirs, and will take what it was asked in turn: ours, unless theirs is asked for after it.
            if let now, there, given != nil || !late {
                // Given the keyboard again, some boxes put the caret at the start, or take all of their text.
                if given != nil, let caret = place.caret, Self.text(now, kAXValueAttribute) == place.text { AXUIElementSetAttributeValue(now, kAXSelectedTextRangeAttribute as CFString, caret) }
                return
            }
            let ours = now.map { now in kept.values.contains { CFEqual($0, now) } } ?? false
            if front, !ours, !there {
                if now != nil { return }   // they are back, and chose another
                usleep(5000)
                continue
            }
            if given.map({ !front && $0.timeIntervalSinceNow < -0.1 }) ?? true {
                Self.focus(place.box)
                given = Date()
            }
            if Self.ask(place.box, kAXRoleAttribute).error == .invalidUIElement {
                // Made again by its page meanwhile, theirs is no longer there: rather the page than ours, where their next letter would go.
                if ours, let ground { Self.focus(ground) }
                return
            }
            usleep(5000)
        }
    }
    /// What has the keyboard when no box does.
    fileprivate var ground: AXUIElement? { nil }

    // MARK: Read

    func has(_ place: Int) -> Bool {
        // In a chat, the same box by another name writes to somebody else.
        guard let node = kept[place], Self.control(node)?.name == places.first(where: { $0.id == place })?.name,
              let holder = focused, CFEqual(holder, node) else { return false }
        (named, late) = (holder, false)
        return true
    }

    private func now(_ place: Int) -> Control? {
        guard let node = kept[place] else { return nil }
        return first?.list.first { CFEqual($0.node, node) } ?? Self.control(node)
    }

    func text(_ place: Int) -> String? { now(place)?.text }

    func gone(_ place: Int) -> Bool {
        guard let node = kept[place], still() == nil else { return false }
        return ![.success, .cannotComplete].contains(Self.ask(node, kAXRoleAttribute).error)
    }

    func lit(_ place: Int) -> Bool {
        guard let known = places.first(where: { $0.id == place }) else { return false }
        guard let box = known.box.flatMap({ kept[$0] }) else {
            let now = now(place)
            return now?.lit == true && now?.name == known.name
        }
        // Some pages make it again as the text comes.
        guard let own = button(known.name, after: box) else { return false }
        kept[place] = own.node
        return own.lit
    }

    private func button(_ name: String, after box: AXUIElement) -> Control? {
        controls(after: box).list.prefix { $0.kind != .box }.first { $0.kind == .button && $0.name == name }
    }

    func filled() -> Set<Int> {
        let now = first ?? controls(boxes: true)
        let held = now.list.filter { $0.kind == .box && !$0.searches && !Hand.same($0.text ?? "?", "") }
        return Set(held.map { box in kept.first { CFEqual($0.value, box.node) }?.key ?? -1 } + (now.whole ? [] : [-1]))
    }

    func find(_ place: Place) -> Bool {
        var found: Control?
        if let box = place.box {
            found = kept[box].flatMap { button(place.name, after: $0) }
        } else {
            let named = controls().list.filter { $0.kind == place.kind && $0.name == place.name && !$0.secret }
            found = named.count == 1 ? named[0] : nil
        }
        guard let found else { return false }
        kept[place.id] = found.node
        if !places.contains(place) { places.append(place) }
        return true
    }

    // MARK: Do

    func aim(_ place: Int) {
        guard let node = kept[place], !(behind && front) else { return }   // they came back to it: the keyboard is theirs
        if named.map({ !CFEqual($0, node) }) ?? true { late = true }
        Self.focus(node)
    }

    func nudge(_ place: Int) {
        guard let node = kept[place], !looked else { return }   // it is read right, and is not to move under their eyes
        AXUIElementSetMessagingTimeout(node, 0.3)
        AXUIElementPerformAction(node, "AXScrollToVisible" as CFString)
    }

    @discardableResult
    func type(_ text: String) -> Bool {
        let source = CGEventSource(stateID: .privateState), units = Array(text.utf16)
        source?.localEventsSuppressionInterval = 0   // their own keys go on meanwhile
        for down in [true, false] {
            guard let event = CGEvent(keyboardEventSource: source, virtualKey: 0, keyDown: down) else { continue }
            event.flags = []   // none of those they are holding
            event.keyboardSetUnicodeString(stringLength: units.count, unicodeString: units)
            event.setIntegerValueField(.eventSourceUserData, value: talariaEventTag)
            event.postToPid(app.processIdentifier)
        }
        return true
    }

    var landed: Bool { false }

    func pressable(_ place: Int) -> Bool {
        if let node = kept[place] {
            if Self.says(node) { return true }
            if Self.control(node)?.lit == true { return false }   // a page may have made it again since: that one is no longer there
        }
        return places.contains { [.button, .tick].contains($0.kind) && kept[$0.id].map(Self.says) ?? false }
    }

    func press(_ place: Int) {
        guard let node = kept[place] else { return }
        if let before { stay(in: before) }
        Self.press(node)
    }

    private var before: NSRunningApplication?   // the app they were in when it began, when it is another

    /// A message, a new tab or a new window that a press opens brings some browsers in front by themselves, and their next letters with
    /// them: the app they were in is put back, once. Not when they may have gone there themselves.
    private func stay(in before: NSRunningApplication) {
        Thread.detachNewThread { [self] in
            let start = ProcessInfo.processInfo.systemUptime
            var now = start, own = 0.0
            while now < start + 1 {
                if Hand.leaving() { own = now }
                if front {
                    if now - own > 0.4 { AXUIElementSetAttributeValue(AXUIElementCreateApplication(before.processIdentifier), kAXFrontmostAttribute as CFString, kCFBooleanTrue) }
                    return
                }
                usleep(5000)
                now = ProcessInfo.processInfo.systemUptime
            }
        }
    }

    func full(_ on: Bool) {
        guard on != asks else { return }
        asks = on
        Self.full(on, app.processIdentifier)
    }
    private static let mode = "AXEnhancedUserInterface"
    private var asks: Bool

    /// What each app was before it was asked, and how many need it now: the last one puts it back.
    private static let asked = Locked<[pid_t: (was: Bool, count: Int)]>([:])
    static func isAsked(_ app: pid_t) -> Bool { asked.withLock { $0[app] != nil } }

    /// For a browser that lists no page before it is asked: its paper comes after (`asks`).
    static func full(_ on: Bool, _ app: pid_t) {
        let root = AXUIElementCreateApplication(app)
        asked.withLock { asked in
            if on, let now = asked[app] { asked[app] = (now.was, now.count + 1); return }
            if on { asked[app] = (ask(root, mode).value as? Bool ?? false, 1) }
            guard let now = asked[app] else { return }
            if !on, now.count > 1 { asked[app] = (now.was, now.count - 1); return }
            AXUIElementSetMessagingTimeout(root, 0.3)
            AXUIElementSetAttributeValue(root, mode as CFString, (on || now.was) as CFBoolean)   // it answers no, and does it
            if !on { asked[app] = nil }
        }
    }

    /// The app quits: nothing stays asked for.
    static func rest() {
        for (app, now) in asked.withLock({ $0 }) { (0..<now.count).forEach { _ in full(false, app) } }
    }

    // MARK: Accessibility

    /// In their order, and whether that is all of them. `after`: from this box on; `boxes`: the others may be left out. The rows of a long list
    /// that are not on the screen come last, one list after the other: its app makes each for the answer.
    fileprivate func controls(after box: AXUIElement? = nil, boxes: Bool = false, reading: Snapper.Reading? = nil) -> (list: [Control], whole: Bool) {
        var found: [(control: Control, at: [Int])] = []   // at: its place in the tree
        var left = [(node: window, at: [Int]())], later: [[(node: AXUIElement, at: [Int])]] = []   // of each list, the first list last
        var seen = 0, whole = true, rows = 0, since = Date()
        let reading = reading ?? Snapper.Reading(), limit = Date().addingTimeInterval(0.5)
        while seen < 3000, Date() < limit {
            if left.isEmpty, let count = later.last?.count {
                if rows == 0 { since = Date() }
                // After ten, how long the others of its list take is known: not when that is twice the time there is.
                if rows == 10, Date().timeIntervalSince(since) / 10 * Double(count) > 1 { break }
                rows += 1
                left = [later[later.count - 1].removeLast()]
                if count == 1 { later.removeLast(); rows = 0 }
            }
            guard let (node, at) = left.popLast() else { break }
            seen += 1
            AXUIElementSetMessagingTimeout(node, 0.3)
            let (values, late) = reading.ask(node), role = values?[0] as? String ?? "", children = values?[6] as? [AXUIElement] ?? []
            if late { whole = false }
            if role == "AXWebArea" {   // the page such an app is made of
                isPage = true
                let page = Self.search(node, for: Self.keys, most: 500)
                found += page.nodes.compactMap { Self.control($0) }.enumerated().map { ($1, at + [$0]) }
                whole = whole && page.whole
                continue
            }
            if let control = Self.control(node, values.map { [$0[0], $0[7], $0[1], $0[2], $0[8], $0[3], $0[9]] }, late: late) { found.append((control, at)) }
            let away = reading.away(node, role, children), all = children.enumerated().reversed().map { (node: $1, at: at + [$0]) }
            left += all.filter { !away.contains($0.node) }
            let hidden = all.filter { away.contains($0.node) }
            if !hidden.isEmpty { later.insert(hidden, at: 0) }
        }
        if let next = (left + later.joined()).min(by: { $0.at.lexicographicallyPrecedes($1.at) }) {
            whole = false
            found.append((Control(node: next.node, kind: .box, name: "", lit: false, text: nil, unread: true), next.at))
        }
        var list = found.sorted { $0.at.lexicographicallyPrecedes($1.at) }.map(\.control)
        if let box { list = Array(list.drop { !CFEqual($0.node, box) }.dropFirst()) }
        return (list, whole)
    }

    fileprivate static let keys = ["AXTextFieldSearchKey", "AXButtonSearchKey", "AXCheckBoxSearchKey"]

    /// 0.3 s at most for each question: an app that is busy answers late, or never.
    fileprivate static func ask(_ node: AXUIElement, _ attribute: String) -> (value: CFTypeRef?, error: AXError) {
        AXUIElementSetMessagingTimeout(node, 0.3)
        var value: CFTypeRef?
        let error = AXUIElementCopyAttributeValue(node, attribute as CFString, &value)
        return (value, error)
    }

    fileprivate static func element(_ node: AXUIElement, _ attribute: String) -> AXUIElement? {
        ask(node, attribute).value.flatMap { CFGetTypeID($0) == AXUIElementGetTypeID() ? unsafeBitCast($0, to: AXUIElement.self) : nil }
    }

    private static func focus(_ node: AXUIElement) {
        AXUIElementSetMessagingTimeout(node, 0.3)
        AXUIElementSetAttributeValue(node, kAXFocusedAttribute as CFString, kCFBooleanTrue)
    }

    fileprivate static func text(_ node: AXUIElement, _ attribute: String) -> String? {
        let value = ask(node, attribute).value
        return (value as? URL)?.absoluteString ?? value as? String
    }

    /// `late`: it did not answer in time.
    fileprivate static func look(_ node: AXUIElement) -> (role: String, children: [AXUIElement], late: Bool) {
        let role = ask(node, kAXRoleAttribute), children = ask(node, kAXChildrenAttribute)
        return (role.value as? String ?? "", children.value as? [AXUIElement] ?? [], [role.error, children.error].contains(.cannotComplete))
    }

    private static func says(_ node: AXUIElement) -> Bool {
        AXUIElementSetMessagingTimeout(node, 0.3)
        var actions: CFArray?
        return AXUIElementCopyActionNames(node, &actions) == .success && (actions as? [String])?.contains(kAXPressAction) == true
    }

    fileprivate static func press(_ node: AXUIElement) {
        AXUIElementSetMessagingTimeout(node, 0.3)
        AXUIElementPerformAction(node, kAXPressAction as CFString)
    }

    /// The controls of a page in one question, as VoiceOver asks it.
    fileprivate static func search(_ page: AXUIElement, for keys: [String], after start: AXUIElement? = nil, most: Int) -> (nodes: [AXUIElement], whole: Bool) {
        var query: [String: Any] = ["AXSearchKey": keys, "AXDirection": "AXDirectionNext", "AXResultsLimit": most, "AXImmediateDescendantsOnly": false]
        query["AXStartElement"] = start
        AXUIElementSetMessagingTimeout(page, 0.3)
        var found: CFTypeRef?
        let error = AXUIElementCopyParameterizedAttributeValue(page, "AXUIElementsForSearchPredicate" as CFString, query as CFDictionary, &found)
        let nodes = found as? [AXUIElement] ?? []
        return (nodes, error == .success && nodes.count < most)
    }

    /// Nil for anything else than a box, a button or a box to tick. One that did not answer in time may be a box, and hold a text.
    fileprivate static func control(_ node: AXUIElement) -> Control? {
        AXUIElementSetMessagingTimeout(node, 0.3)
        let now = Snapper.ask(node, [kAXRoleAttribute, kAXSubroleAttribute, kAXTitleAttribute, kAXDescriptionAttribute, kAXPlaceholderValueAttribute, kAXValueAttribute, kAXEnabledAttribute])
        return control(node, now.list, late: now.late)
    }

    private static func control(_ node: AXUIElement, _ values: [AnyObject]?, late: Bool) -> Control? {
        if late { return Control(node: node, kind: .box, name: "", lit: false, text: nil) }
        guard let values else { return nil }
        let role = values[0] as? String ?? "", subrole = values[1] as? String ?? "", lit = values[6] as? Bool ?? true
        var names = [values[2], values[3]].compactMap { $0 as? String }
        switch role {
        case "AXTextField", "AXTextArea", "AXComboBox":
            if !names.contains(where: { !$0.isEmpty }), let label = ask(node, kAXTitleUIElementAttribute).value, CFGetTypeID(label) == AXUIElementGetTypeID() {
                names.append(words(in: unsafeBitCast(label, to: AXUIElement.self)))
            }
            let name = clean(names + [values[4] as? String ?? ""])
            return Control(node: node, kind: .box, name: name, lit: lit, text: values[5] as? String, secret: subrole == "AXSecureTextField",
                           searches: subrole == "AXSearchField" || Judge.searches(role, name))
        case "AXButton":
            guard !["AXCloseButton", "AXMinimizeButton", "AXZoomButton", "AXFullScreenButton"].contains(subrole) else { return nil }
            if !names.contains(where: { !$0.isEmpty }) { names.append(words(in: node)) }
            return Control(node: node, kind: .button, name: clean(names), lit: lit, text: "")
        case "AXCheckBox":
            let on = (values[5] as? NSNumber)?.intValue
            return Control(node: node, kind: .tick, name: clean(names), lit: lit, text: on == 1 ? "on" : on == 0 ? "off" : nil)
        default: return nil
        }
    }

    private static func clean(_ names: [String]) -> String {
        names.map { $0.split(whereSeparator: \.isWhitespace).joined(separator: " ") }.first { !$0.isEmpty } ?? ""
    }

    /// What is written in a button, or in a label, that has no name of its own.
    private static func words(in node: AXUIElement, depth: Int = 3) -> String {
        let (role, children, _) = look(node)
        if role == "AXStaticText" { return text(node, kAXValueAttribute) ?? "" }
        let own = clean([text(node, kAXTitleAttribute) ?? "", text(node, kAXDescriptionAttribute) ?? ""])
        return !own.isEmpty || depth == 0 ? own : children.prefix(8).map { words(in: $0, depth: depth - 1) }.filter { !$0.isEmpty }.joined(separator: " ")
    }
}

/// A page of a browser, whose tab may no longer be the one shown.
final class PagePaper: WindowPaper {
    private let page: AXUIElement, address: String
    private var tab: AXUIElement?      // its own, when its window has tabs
    private var theirs: AXUIElement?   // the one they had, while its own is shown
    private var shown = false, begun = false   // begun: something was written or pressed in it

    /// `page`: as it was read when they spoke. Nil when it is protected, could not be read, or is not the one shown. `asks`: its browser was
    /// asked for all it can say, and is to be put back.
    init?(app: NSRunningApplication, window: AXUIElement, page: Veil.Page, asks: Bool = false) {
        let there = Self.shown(in: window)
        guard !Veil.protects(app), !page.late, let address = page.address, Veil.reason(title: "", browser: true, page: page) == nil,
              let node = there.pages.first(where: { Self.text($0, kAXURLAttribute) == address }) else { return nil }
        (self.page, self.address) = (node, address)
        tab = there.tabs.first { $0.on }?.node
        let host = URL(string: address)?.host ?? ""
        super.init(app, window, site: host.isEmpty ? app.localizedName ?? "" : host, name: page.name, asks: asks)
    }

    /// The pages a window shows, and its tabs: what is around the pages, never what is in them.
    private static func shown(in window: AXUIElement) -> (pages: [AXUIElement], tabs: [(node: AXUIElement, on: Bool)]) {
        var pages: [AXUIElement] = [], tabs: [(node: AXUIElement, on: Bool)] = [], level = [window]
        let limit = Date().addingTimeInterval(0.5)
        for _ in 0..<18 {
            var next: [AXUIElement] = []
            for node in level where Date() < limit {
                let (role, children, _) = look(node)
                if role == "AXWebArea" { pages.append(node); continue }
                if role == "AXRadioButton" || text(node, kAXSubroleAttribute) == "AXTabButton" { tabs.append((node, on(node))); continue }
                next += children
            }
            level = next
        }
        return (pages, tabs)
    }

    private static func on(_ tab: AXUIElement) -> Bool {
        ask(tab, kAXSelectedAttribute).value as? Bool == true || (ask(tab, kAXValueAttribute).value as? NSNumber)?.intValue == 1
    }

    fileprivate override var ground: AXUIElement? { page }
    private var isShown: Bool { Self.shown(in: window).pages.contains { CFEqual($0, page) } }

    fileprivate override var looked: Bool { front && isShown }

    override func stop() -> Hand.Why? {
        if let why = still() { return why }
        return (shown ? isShown : free) ? nil : .away   // they chose another tab meanwhile
    }

    /// Before anything moves: its browser would give the keyboard to this window, and says where they were in it. Not when they used another
    /// of its windows last, nor when they were in the address: it could not be given back.
    private var free: Bool {
        guard hasKeys, focused != nil else { return false }
        // Only those of the desktop shown are listed: when ours is not one of them, another that is there would get the keyboard.
        let here = Self.ask(root, kAXWindowsAttribute).value as? [AXUIElement] ?? []
        return here.isEmpty || here.contains { CFEqual($0, window) }
    }

    private var hasKeys: Bool { Self.element(root, kAXFocusedWindowAttribute).map { CFEqual($0, window) } ?? false }

    fileprivate override func same() -> Hand.Why? {
        let now = Self.ask(page, kAXURLAttribute)
        if now.error == .cannotComplete { return .away }
        guard (now.value as? URL)?.absoluteString ?? now.value as? String == address else { return .gone }
        let title = Self.text(page, kAXTitleAttribute) ?? ""
        if Veil.reason(title: "", browser: true, page: Veil.Page(address: address, name: title)) != nil { return .protected }
        return !begun && Self.other(title, than: name) ? .gone : nil   // after that, its title may follow what was done
    }

    /// Two conversations may have the same address: another title is somebody else. One that says nothing is no proof.
    static func other(_ title: String, than before: String) -> Bool {
        let now = Consent.talk(title), then = Consent.talk(before)
        return !now.isEmpty && !then.isEmpty && now != then
    }

    /// A page takes a text only while its browser believes that it is the active app. It is told so, alone, for as long as the text takes.
    override func type(_ text: String) -> Bool {
        let ready = { [self] in named.map { box in hasKeys && focused.map { CFEqual($0, box) } ?? false } ?? false }
        passed = false
        // On its way to the front, or out of it: neither way is sure.
        guard !front else {
            guard holds, ready(), super.type(text) else { return false }
            begun = true
            return true
        }
        let active = { [root] in Self.ask(root, kAXFrontmostAttribute).value as? Bool }
        var left = false, limit = Date().addingTimeInterval(0.2)
        told = true
        tell(.applicationActivated)
        while Date() < limit, !front, !left {
            if active() == true, ready() { left = super.type(text) } else { usleep(2000) }
        }
        begun = begun || left
        tell(.applicationDeactivated)
        if front { tell(.applicationActivated) }   // they came back meanwhile
        // It takes these in turn: once it says that it is no longer active, it has passed the text to the page.
        limit = Date().addingTimeInterval(0.1)
        while left, !passed, !front, Date() < limit {
            passed = active() == false
            if !passed { usleep(2000) }
        }
        return left
    }

    override func press(_ place: Int) {
        begun = true
        super.press(place)
    }

    override var landed: Bool { passed }
    private var passed = false, told = false

    /// The window number has to be 0.
    private func tell(_ what: NSEvent.EventSubtype) {
        NSEvent.otherEvent(with: .appKitDefined, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: 0,
                           context: nil, subtype: what.rawValue, data1: 0, data2: 0)?.cgEvent?.postToPid(app.processIdentifier)
    }

    override func show() -> Hand.Why? {
        guard free else { return .away }
        keep()
        let there = Self.shown(in: window)
        if there.pages.contains(where: { CFEqual($0, page) }) { shown = true; return nil }
        let seen = there.pages.map { Veil.Page(address: Self.text($0, kAXURLAttribute), name: Self.text($0, kAXTitleAttribute) ?? "") }
        if seen.contains(where: { Veil.reason(title: "", browser: true, page: $0) != nil }) { return .protected }
        // No way back, no trip.
        guard let tab, there.tabs.contains(where: { CFEqual($0.node, tab) }), let now = there.tabs.first(where: { $0.on })?.node else { return .away }
        theirs = now
        Self.press(tab)
        let limit = Date().addingTimeInterval(1.5)
        while Date() < limit {
            if isShown { shown = true; return nil }
            usleep(20_000)
        }
        return .away
    }

    override func giveBack() {
        defer {
            if told, front { tell(.applicationActivated) }   // the last thing it hears is the truth
            (theirs, shown, told, place) = (nil, false, false, nil)
        }
        if let theirs, let tab {
            // A browser that is stuck says nothing, and would not take it.
            let on = { [window] in Self.shown(in: window).tabs.first { $0.on }?.node }, limit = Date().addingTimeInterval(5)
            var now = on()
            while now == nil, Date() < limit { usleep(50_000); now = on() }
            // Late to come, theirs is still to be sent back; but nothing is when they went to a third one.
            if let now, !CFEqual(now, tab), !CFEqual(now, theirs) { return }
            Self.press(theirs)
        }
        back()
    }

    fileprivate override func controls(after box: AXUIElement? = nil, boxes: Bool = false, reading: Snapper.Reading? = nil) -> (list: [Control], whole: Bool) {
        let found = Self.search(page, for: boxes ? [Self.keys[0]] : Self.keys, after: box, most: box == nil ? 500 : 12)
        // A frame may be another site's: nothing is done in it, but a text it holds counts.
        var frames: [AXUIElement: Bool] = [:], list: [Control] = [], whole = found.whole
        let limit = Date().addingTimeInterval(1)   // their tab may be away meanwhile
        for node in found.nodes {
            guard Date() < limit else { whole = false; break }
            if boxes || !framed(node, &frames), let control = Self.control(node) { list.append(control) }
        }
        return (list, whole)
    }

    private func framed(_ node: AXUIElement, _ known: inout [AXUIElement: Bool]) -> Bool {
        var climbed: [AXUIElement] = [], node = node, framed = true
        for _ in 0..<80 {
            if let answer = known[node] { framed = answer; break }
            if CFEqual(node, page) { framed = false; break }
            climbed.append(node)
            guard Self.text(node, kAXRoleAttribute) != "AXWebArea", let up = Self.ask(node, kAXParentAttribute).value,
                  CFGetTypeID(up) == AXUIElementGetTypeID() else { break }
            node = unsafeBitCast(up, to: AXUIElement.self)
        }
        climbed.forEach { known[$0] = framed }
        return framed
    }
}

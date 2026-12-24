import Foundation

/// What never leaves this Mac: the number of a card, an IBAN, a key, a password. Covered at the exits only (a model, a voice, the trace);
/// in here, names and texts stay whole. The same rules as `cover` in safety.py, held together by tests/secrets.json. Nothing to do with
/// SafetyGuard.paymentSecret, which stops what is typed.
enum Mask {
    static let mark = "[masqué]"

    private static func re(_ pattern: String) -> NSRegularExpression { try! NSRegularExpression(pattern: pattern) }
    /// Between two groups, up to three of them.
    private static let gaps = " \\t\\r\\n.\\-_\\u00A0\\u00B7\\u2000-\\u200B\\u200E\\u202F\\u2060\\u2010-\\u2015\\u2212"
    private static let gapSigns = Set(" \t\r\n.-_".utf16).union(0x2000...0x200B).union(0x2010...0x2015).union([0xA0, 0xB7, 0x200E, 0x202F, 0x2060, 0x2212])
    private static let W = "[A-Za-z0-9_\\-]"
    private static let words = "(?:[A-Z]?[a-z]+(?:[A-Z][a-z]{2,})*|[A-Z]{2,5})"   // « TypeScript », « HTML »
    private static let keys = re("(?<![A-Za-z0-9])(?:" + [
        "sk-(?=\(W)*\\d)\(W){16,}", "(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}", "gh[pousr]_[A-Za-z0-9]{30,}", "github_pat_\\w{30,}", "glpat-\(W){20,}",
        "xox[abeprs]-[A-Za-z0-9\\-]{10,}", "(?:AKIA|ASIA)[A-Z0-9]{16}", "AIza\(W){30,}", "AQ\\.[\\w\\-.]{16,}", "ya29\\.\(W){20,}", "eyJ[\\w\\-]{10,}\\.[\\w\\-.]{10,}",
        "SG\\.\(W){16,}\\.\(W){16,}", "hf_[A-Za-z0-9]{30,}", "npm_[A-Za-z0-9]{30,}", "pypi-\(W){40,}", "xkeysib-[A-Za-z0-9\\-]{40,}", "whsec_[A-Za-z0-9+/=]{20,}",
        "gsk_[A-Za-z0-9]{20,}", "GOCSPX-\(W){16,}", "shp(?:at|ca|ss|pa)_[a-fA-F0-9]{24,}", "\\d{8,10}:AA\(W){30,}"].joined(separator: "|") + ")"
        + "|(?<=[Bb]earer )[\\w\\-.=+/]{16,}|(?<=[Bb]asic )(?!\(words)(?:/\(words))*(?![A-Za-z0-9+/=]))[A-Za-z0-9+/]{12,}={0,2}|(?<=://)[^/\\s:@]+:[^/\\s@]+(?=@)|(?<=hooks\\.slack\\.com/services/)[^\\s\"'«»]{20,}")
    // What is written after a name that says key or password, in a text or in a line of the list (« champ «Mot de passe» = «…» »).
    private static let named = re("(?i)(?:secret|token|api[ _\\-]?key|cl[ée] api|clave api|api-schl[üu]ssel|(?:secret|private|encryption|signing|account|access|master)[ _\\-]?key(?:_id|_base)?)[\"'»]?\\s*[:=]\\s*[\"'«]?([^\\s\"'«»]{16,})")
    private static let says = "(?i)(?:mot de passe|\\bmdp|pass(?:word|wd|phrase|wort)|(?:\\b|_)pass(?=\\s*=)|\\bpwd|contrase[ñn]a|kennwort)"
    private static let password = re(says + "[^:=\\n]{0,20}[:=]\\s*[\"'«]?([^\\s\"'«»]{4,})")
    // The name of a field where one is typed, or the title of one that is shown; not what is said about it.
    private static let asking = re(says + "(?!s\\b)|(?i)(?:cl[ée] (?:wi-?fi|de s[ée]curit[ée])|(?:wi-?fi|network security) key|(?:wlan|wi-?fi|netzwerksicherheits)-?schl[üu]ssel|clave (?:wi-?fi|de red|de seguridad))\\b")
    private static let about = re("(?i)oubli|forgot|olvid|vergess|expir|caduc|l[äa]uft ab|longueur|length|l[äa]nge\\b|longitud|manager|gestor")
    // « Votre mot de passe expire le : 15/01/2027 ». With no such word, a date may be the password.
    private static let date = re("^\\d{1,4}([-/.])\\d{1,2}\\1\\d{1,4}[.,;)]*$")
    private static let dated = re("(?i)expir|chang(?:ed\\b|é)|modifi(?:ed\\b|é|cation)|updated\\b|\\blast\\b|derni[èe]re|jusqu|\\buntil\\b|\\bvalid|caduc|\\bvence|cambiad|[úu]ltim|abl[äa]uf|l[äa]uft|ge[äa]ndert|g[üu]ltig|zuletzt")
    private static let odd = re("\\d|[^\\w\\-'’.,…•●*]")   // else a word: « obligatoire », « contactez-nous », or the dots of a password's field
    private static let tangle = re("(?<![A-Za-z0-9+/=_\\-])[A-Za-z0-9+/=_\\-]{40,}")
    private static let address = re("://|www\\.|\\.[a-z]{2,6}/")
    private static let pem = re("-----BEGIN [A-Z ]*PRIVATE KEY-----[\\s\\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)")
    private static let cardWord = re("(?i)cart[ea]|card|karte|tarjeta|diners|visa|cb\\b")
    private static let edge = re("(?:(?<![A-Za-z0-9])[A-Za-z]{2}[\(gaps)]?\\d{2}(?:[\(gaps)]{0,3}[A-Za-z0-9]){4,}|(?<!\\d)\\d(?:[\(gaps)]{0,3}\\d){5,18}"
        + "|(?<![A-Za-z0-9])(?:sk[-_]|gh[pousr]_|github_pat_|glpat-|xox|AKIA|ASIA|AIza|ya29|eyJ|SG\\.|hf_|npm_|pypi-|gsk_|GOCSPX-|shp)[\\w\\-.]*)(?=\\W{0,3}$)")
    private static let twoOfEight = re("^\\d{8}\\D+\\d{8}$")
    // Read off a picture, where a sign may be taken for another.
    private static let keyRead = re("(?<![A-Za-z0-9])(?:(?:sk[-_ ](?:proj|ant|live|test)|gh[pousr][_ ]|github_pat|glpat|xox[abeprs]-|A[KS][Il1|]A|eyJ|ya29|xkeysib|gsk_|GOCSPX|shpat|hf_|npm_|pypi-|whsec[_ ])(?=\\S*\\d)\\S{10,}"
        + "|A[Il1|]za(?=\\S*[A-Z0-9])\\S{8,}|[SsCcEe][Kk][-_ ](?:proj|ant|live|[Tt][eao][SsCc][Tt])[-_ ](?:\\S+ )?(?=\\S*[A-Z0-9])\\S{8,})")   // « Alza… », « ck test su1z… »
    // An IBAN whose country is misread, or that is cut short by what is over it: « NI 91 ABNA 0417 1643 00 », « FR14 2004 1010 05 ».
    private static let ibanRead = re("(?<![A-Za-z0-9])(?:[A-Z][A-Z1l|] ?\\d{2}(?: [A-Z0-9/]{4}){3,}|([A-Z]{2})\\d{2}(?: [A-Z0-9/]{4}){2})(?: [A-Z0-9/]{1,4}(?![A-Za-z0-9]))*")
    private static let cutCard = re("(?<!\\d)(?<!\\d{4} )\\d{4} \\d{4} \\d{4} \\d{1,3}(?![\\d.,/:])")
    private static let keyStart = re("(?<![A-Za-z0-9])(?:sk[-_ ]|[rp]k_|gh[pousr][_ ]|github_pat|glpat|xox|AKIA|ASIA|AIza|eyJ|ya29|xkeysib|gsk_|GOCSPX|shpat|hf_|npm_|pypi-|whsec_|SG\\.)")
    private static let fourSigns = re("(?<![A-Za-z0-9À-ɏ])[A-Za-z0-9À-ɏ]{4}(?![A-Za-z0-9À-ɏ])")
    private static let blurred = re("(?<![A-Za-z0-9])(?=\\d{10,}[À-ɏ])[2-6][\\dÀ-ɏ]{12,18}(?![A-Za-z0-9])")   // a card whose last figures were taken for « Øîš »
    private static let word = re("^[a-z]?[A-Z]?[a-z]+$")
    private static let bareLabel = re("(?i)^\\W*(?:(?:votre |ton |your |ihr |tu |su )?(?:mot de passe|mdp|password|passphrase|contrase[ñn]a|passwort|kennwort))(?: actuel| \\w{1,12})?\\W*$")
    // What a page says beside it: when it was changed, how long it lasts, a button.
    private static let remark = re("(?i)^(?:(?:last )?(?:changed|updated|modified|created)|modifi[ée]e?|chang[ée]e?|mis à jour|cr[ée][ée]e?|(?:zuletzt )?ge[äa]ndert|cambiad[oa]|modificad[oa]|afficher|masquer|show|hide|anzeigen|mostrar|ocultar|aide|help|hilfe|ayuda)(?!\\S)"
        + "|(?<!\\S)\\d{1,3} (?:jours?|days?|tage?n?|d[íi]as?|heures?|hours?|stunden?|horas?|min|minutes?|minuten?|minutos?|secondes?|seconds?|sekunden?|segundos?|semaines?|weeks?|wochen?|semanas?|mois|months?|monate?n?|mes(?:es)?)\\b|(?<!\\S)[12]-(?:step|factor|faktor|schritt)|\\p{L} \\d{1,2}[/.]\\d{1,2}[/.](?:\\d\\d){1,2}$")
    // Signs that a reader takes for a figure, and figures with their unit: « 100l 200l 300l 500l », also read « 100I 2001 ».
    private static let alike = Set("ZzIiEeSsBbOoDlLtTAGQ".utf16)
    private static let measure = re("^\\d+(?:[a-z]+|(?<=0)[I1])$")
    /// What makes the rules by name worth trying.
    private static let labels = re("(?i)pass|mdp|pwd|kennwort|contrase|secret|token|key|cl[ée]|clave|schl")

    private static let ibanSizes: [String: Int] = {
        let table = Array("AD24AE23AL28AT20AZ28BA20BE16BG22BH22BR29BY28CH21CR22CY28CZ24DE22DK18DO28EE20EG29ES24FI18FO18FR27GB22GE22GI23GL18GR27GT28HR21HU28IE22IL23IQ23IS26IT27JO30KW30KZ20LB28LC32LI21LT20LU20LV21MC27MD24ME22MK19MR27MT31MU30NL18NO15PK24PL28PS29PT25QA29RO24RS22SA24SE24SI19SK24SM27ST25SV28TL23TN24TR26UA29VA22VG24XK20")
        return Dictionary(uniqueKeysWithValues: stride(from: 0, to: table.count, by: 4).map { (String(table[$0...$0 + 1]), Int(String(table[$0 + 2...$0 + 3]))!) })
    }()
    private static let cardGroups: Set<[Int]> = [[4, 4, 4, 4], [4, 6, 5], [4, 6, 4], [4, 4, 4, 3], [4, 4, 4, 4, 3]]

    private static func digit(_ c: UInt16) -> Bool { c >= 48 && c <= 57 }
    private static func letter(_ c: UInt16) -> Bool { (65...90).contains(c) || (97...122).contains(c) }
    private static func accented(_ c: UInt16) -> Bool { (0xC0...0x24F).contains(c) }
    private static func has(_ rule: NSRegularExpression, _ text: String) -> Bool { rule.firstMatch(in: text, range: NSRange(location: 0, length: text.utf16.count)) != nil }

    private static func luhn(_ digits: [Int]) -> Bool {
        digits.reversed().enumerated().reduce(0) { sum, one in
            let doubled = one.offset % 2 == 1 ? one.element * 2 : one.element
            return sum + (doubled > 9 ? doubled - 9 : doubled)
        } % 10 == 0
    }

    /// The first figures of a card, for its length.
    private static func issuer(_ d: [Int]) -> Bool {
        let two = d[0] * 10 + d[1], three = two * 10 + d[2], four = three * 10 + d[3]
        switch d.count {
        case 13, 19: return d[0] == 4 || d.count == 19 && [62, 65].contains(two)
        case 14: return [36, 38].contains(two) || (300...305).contains(three)
        case 15: return [34, 37].contains(two)
        case 16: return d[0] == 4 || (51...55).contains(two) || (2221...2720).contains(four) || [6011, 6304].contains(four) || [62, 65, 67].contains(two)
            || (644...649).contains(three) || (3528...3589).contains(four) || (2200...2204).contains(four)
        default: return false
        }
    }

    /// Letters and figures that change places many times: a key, not a path nor a name.
    private static func tangled(_ word: String) -> Bool {
        let kinds = word.filter { $0.isLetter || $0.isNumber }.map(\.isNumber)
        return word.contains(where: \.isLowercase) && word.contains(where: \.isUppercase) && zip(kinds, kinds.dropFirst()).filter { $0 != $1 }.count >= 6
            && (word.split(separator: "/").map(\.count).max() ?? 0) >= 20
    }

    /// Whole groups of figures only: « 2 4242… » is an amount and something else. `read`: off a picture, where one figure may be wrong: four
    /// groups of four with nothing beside them are then enough. `joined`: made of several lines of it.
    private static func cards(_ u: [UInt16], read: Bool = false, joined: Bool = false) -> [NSRange] {
        var groups: [(from: Int, to: Int)] = [], i = 0
        while i < u.count {
            guard digit(u[i]) else { i += 1; continue }
            let from = i
            while i < u.count, digit(u[i]) { i += 1 }
            groups.append((from, i))
        }
        let linked = groups.indices.map { k in k > 0 && groups[k].from - groups[k - 1].to <= 3 && u[groups[k - 1].to..<groups[k].from].allSatisfy(gapSigns.contains) }
        let four = groups.map { $0.to - $0.from == 4 }
        func broken(_ a: Int, _ b: Int) -> Bool { u[groups[a].from..<groups[b].to].contains { $0 == 10 || $0 == 13 } }   // not on the same line
        func row(_ a: Int, _ b: Int) -> (low: Int, high: Int) {   // the groups of four that stand together around these, on their line if they have one
            var low = a, high = b
            let over = broken(a, b)
            while low > 0, linked[low], four[low - 1], over || !broken(low - 1, low) { low -= 1 }
            while high + 1 < groups.count, linked[high + 1], four[high + 1], over || !broken(high, high + 1) { high += 1 }
            return (low, high)
        }
        var found: [NSRange] = [], table: [(from: Int, to: Int, low: Int, high: Int)] = [], a = 0
        while a < groups.count {
            var digits: [Int] = [], sizes: [Int] = [], end: Int?
            for b in a..<groups.count {
                if b > a, !linked[b] { break }
                digits += u[groups[b].from..<groups[b].to].map { Int($0) - 48 }
                sizes.append(groups[b].to - groups[b].from)
                if digits.count > 19 { break }
                let alone = sizes.count == 1
                let shaped = alone || cardGroups.contains(sizes) || sizes == [8, 8] && !joined && !broken(a, b) || sizes.count > 3 && Set(sizes) == [1]
                let four = read && !joined && sizes == [4, 4, 4, 4] && row(a, b) == (a, b)
                // A 4 whose foot is hidden is read as a 1; an axis (« 1000 1500 2000 2500 ») or a list of measures goes up.
                func value(_ group: Int) -> Int { digits[(group * 4)..<(group * 4 + 4)].reduce(0) { $0 * 10 + $1 } }
                guard digits.count >= 13, shaped, issuer(digits) && (luhn(digits) || four) || four && digits[0] == 1 && !(0..<3).allSatisfy({ value($0) < value($0 + 1) }) else { continue }
                if digits.count == 14, alone {   // a SIRET is made the same way
                    let from = max(0, groups[a].from - 30)
                    guard has(cardWord, String(decoding: u[from..<groups[a].from], as: UTF16.self)) else { continue }
                }
                end = b
                break
            }
            guard let end else { a += 1; continue }
            let (low, high) = row(a, end)
            if Set(sizes) == [4], high - low > 4 { table.append((a, end, low, high)) } else { found.append(NSRange(location: groups[a].from, length: groups[end].to - groups[a].from)) }
            a = end + 1
        }
        // More than five groups of four together: a table's row, where one in ten looks like a card, unless cards make half of it.
        return found + table.filter { one in 8 * table.filter { one.low <= $0.from && $0.to <= one.high }.count > one.high - one.low }
            .map { NSRange(location: groups[$0.from].from, length: groups[$0.to].to - groups[$0.from].from) }
    }

    /// From each place where a country may begin: its length, its check figures. `read`: off a picture, groups of four, or one block of that
    /// length but for one sign, mostly figures, are enough.
    private static func ibans(_ u: [UInt16], read: Bool = false) -> [NSRange] {
        func up(_ c: UInt16) -> UInt16 { (97...122).contains(c) ? c - 32 : c }
        func word(_ signs: ArraySlice<UInt16>) -> String { String(decoding: signs.map(up), as: UTF16.self) }
        var found: [NSRange] = []
        for i in u.indices where i + 14 < u.count && letter(u[i]) && letter(u[i + 1]) {
            if i > 0, letter(u[i - 1]) || digit(u[i - 1]), i < 4 || word(u[i - 4..<i]) != "IBAN" { continue }
            guard let size = ibanSizes[word(u[i...i + 1])] else { continue }
            if read, digit(u[i + 2]), digit(u[i + 3]), up(u[i]) == u[i], up(u[i + 1]) == u[i + 1] {
                let block = u[i...].prefix { letter($0) || digit($0) || accented($0) }
                if abs(block.count - size) < 2, block.filter(digit).count * 10 >= block.count * 6 { found.append(NSRange(location: i, length: block.count)); continue }
            }
            var signs: [UInt16] = [], j = i, last = i, skipped = 0, groups = [0]
            while j < u.count, signs.count < size {
                if letter(u[j]) || digit(u[j]) || read && u[j] == 47 {   // a slash for a 7 or a 1
                    signs.append(up(u[j])); last = j + 1; skipped = 0; groups[groups.count - 1] += 1
                } else if skipped < 3, gapSigns.contains(u[j]) { if skipped == 0 { groups.append(0) }; skipped += 1 } else { break }
                j += 1
            }
            if read, signs.count >= size - 1, up(u[i]) == u[i], up(u[i + 1]) == u[i + 1], groups.count >= 4, groups.dropLast().allSatisfy({ $0 == 4 }), signs.filter(digit).count * 10 >= signs.count * 6 {
                found.append(NSRange(location: i, length: last - i))
                continue
            }
            guard signs.count == size, digit(signs[2]), digit(signs[3]), !signs.contains(47) else { continue }
            let rest = (signs[4...] + signs[..<4]).reduce(0) { digit($1) ? ($0 * 10 + Int($1) - 48) % 97 : ($0 * 100 + Int($1) - 55) % 97 }
            if rest == 1 { found.append(NSRange(location: i, length: last - i)) }
        }
        return found
    }

    /// Where a card, an IBAN, a key or a password is written in this text.
    private static func hidden(_ text: String) -> [NSRange] {
        let u = Array(text.utf16), s = text as NSString, all = NSRange(location: 0, length: u.count)
        // Most texts hold none: what each rule cannot do without is looked for first.
        var figures = 0, word = 0, long = false, named = false, dots: [Int] = []
        for (i, c) in u.enumerated() {
            if digit(c) { figures += 1 }
            word = c == 32 || c == 10 || c == 9 || c == 13 ? 0 : word + 1
            if word >= 12 { long = true }
            if c == 58 || c == 61 { named = true }
            if c == 0x2026 { dots.append(i) }
        }
        var found = (figures >= 13 ? cards(u) : []) + (figures >= 8 ? ibans(u) : [])
        if long {
            found += keys.matches(in: text, range: all).map(\.range)
            for m in tangle.matches(in: text, range: all) where tangled(s.substring(with: m.range)) {
                let space = s.range(of: " ", options: .backwards, range: NSRange(location: 0, length: m.range.location)), from = space.location == NSNotFound ? 0 : space.location + 1
                if !has(address, s.substring(with: NSRange(location: from, length: NSMaxRange(m.range) - from))) { found.append(m.range) }
            }
        }
        if long, text.contains("-----BEGIN") || text.contains("PRIVATE KEY") { found += pem.matches(in: text, range: all).map(\.range) }
        if named, has(labels, text) {
            found += Mask.named.matches(in: text, range: all).map { $0.range(at: 1) }.filter { s.substring(with: $0).contains(where: \.isNumber) }
            found += password.matches(in: text, range: all).filter { one in
                let value = s.substring(with: one.range(at: 1)), from = max(0, one.range.location - 40)
                return has(odd, value) && !(has(date, value) && has(dated, s.substring(with: NSRange(location: from, length: one.range(at: 1).location - from))))
            }.map { $0.range(at: 1) }
        }
        for at in dots {   // a name shortened in a question, or by its own app
            let from = max(0, at - 130)
            found += cutOpen(text, NSRange(location: from, length: at - from))
        }
        return found
    }

    /// Where one is written in a line read off a picture. `joined`: this is several lines put end to end, the first of which begins as a key
    /// when `key`. `cut`: it goes on past the edge of the screen.
    static func read(_ text: String, joined: Bool = false, key: Bool = false, cut: Bool = false) -> [Range<String.Index>] {
        let u = Array(text.utf16), all = NSRange(location: 0, length: u.count)
        var found = joined ? [] : hidden(text)
        if u.lazy.filter(digit).count >= 8 { found += cards(u, read: true, joined: joined) + ibans(u, read: true) }
        if key { found += keys.matches(in: text, range: all).map(\.range) }
        if key || !joined { found += keyRead.matches(in: text, range: all).map(\.range) }
        if !joined { found += (u.count >= 19 ? lettered(text, u) : []) + blurred.matches(in: text, range: all).map(\.range) }
        if !joined, u.count >= 14 {
            let s = text as NSString
            found += ibanRead.matches(in: text, range: all).filter { one in
                let signs = s.substring(with: one.range).filter { $0 != " " }, country = one.range(at: 1)
                return signs.filter(\.isNumber).count * 2 > signs.count && (country.location == NSNotFound || ibanSizes[s.substring(with: country)] != nil)
            }.map(\.range)
            found += cutCard.matches(in: text, range: all).map(\.range).filter { issuer(Array(u[$0.location..<$0.location + 4].map { Int($0) - 48 }) + Array(repeating: 0, count: 12)) }
        }
        if cut { found += cutOpen(text, all) }
        return found.compactMap { Range($0, in: text) }
    }

    /// An IBAN without spaces that the reader cut in two, end to end on a row: where it is in each.
    static func torn(_ left: String, _ right: String) -> (Range<String.Index>, Range<String.Index>)? {
        guard let a = left.range(of: "(?<![A-Za-z0-9])[A-Z]{2}\\d{2}[A-Za-z0-9]*$", options: .regularExpression), let b = right.range(of: "^[A-Za-z0-9]+", options: .regularExpression),
              let size = ibanSizes[String(left[a].prefix(2))] else { return nil }
        let all = left[a] + right[b]
        return (size - 4...size + 1).contains(all.count) && all.filter(\.isNumber).count * 10 >= all.count * 6 ? (a, b) : nil
    }

    /// A card whose figures were taken for letters, « ZIZt ZEZD ZEZt ZIZt »: four groups of four signs with nothing beside them, all but two
    /// of them figures or what is taken for one, no word, no list of measures.
    private static func lettered(_ text: String, _ u: [UInt16]) -> [NSRange] {
        var runs: [[NSRange]] = []
        for m in fourSigns.matches(in: text, range: NSRange(location: 0, length: u.count)) where !has(word, (text as NSString).substring(with: m.range)) {
            if let before = runs.last?.last, m.range.location == NSMaxRange(before) + 1, u[m.range.location - 1] == 32 { runs[runs.count - 1].append(m.range) } else { runs.append([m.range]) }
        }
        return runs.filter { run in
            let groups = run.map { u[$0.location..<NSMaxRange($0)] }, words = groups.filter { $0.allSatisfy { (65...90).contains($0) } }.count
            return run.count == 4 && words < 2 && groups.contains { $0.contains { letter($0) || accented($0) } && !$0.allSatisfy { (65...90).contains($0) } }
                && groups.joined().filter { digit($0) || alike.contains($0) || accented($0) }.count >= 14 && !run.allSatisfy { has(measure, (text as NSString).substring(with: $0)) }
        }.map { NSUnionRange($0[0], $0[3]) }
    }

    /// A line that macOS could hardly read, cut by an edge or very pale: whether it may be a number or a key, mostly figures and capitals, or a long
    /// word that mixes them.
    static func mayHide(_ text: String) -> Bool {
        let signs = text.filter { !$0.isWhitespace }, high = signs.filter { !$0.isLowercase }.count
        return high >= 10 && high * 2 > signs.count || text.split(separator: " ").contains { $0.count >= 16 && $0.dropFirst().contains { !$0.isLowercase } }
    }

    /// The beginning of a key, whose end may be on the line below.
    static func startsKey(_ text: String) -> Bool { has(keyStart, text) }
    /// The name of a field where a password is typed.
    private static func asks(_ name: String) -> Bool { has(asking, name) && !has(about, name) }
    /// « Mot de passe : », « Confirm password », « Mot de passe (8 caractères minimum) »: a title, not a sentence.
    static func isPasswordLabel(_ text: String) -> Bool {
        text.split(separator: " ").count <= 7 && asks(text) && text.range(of: "[:=]\\s*\\S", options: .regularExpression) == nil
    }
    /// What is written under or beside it, and is no word of the form.
    static func maybePassword(_ text: String) -> Bool {
        let words = text.split(separator: " ")
        return words.count <= 3 && text.count >= 4 && words.contains { has(odd, String($0)) } && !has(bareLabel, text) && !has(remark, text)
    }
    /// Whether this stands just under that title, or on its right.
    static func isTitled(_ box: CGRect, by title: CGRect) -> Bool {
        let below = box.minY >= title.maxY - 2 && box.minY - title.maxY < title.height * 2 && abs(box.minX - title.minX) < 40
        return below || abs(title.midY - box.midY) < title.height * 0.6 && box.minX >= title.maxX && box.minX - title.maxX < title.height * 15
    }
    /// All of what a password's field holds, spaces and words included; not the dots that stand for it.
    static func password(_ held: String) -> String { held.contains { !"•●*.… ".contains($0) } ? mark : held }
    static func isFour(_ text: String) -> Bool { let text = text.filter { !$0.isWhitespace }; return text.count == 4 && text.allSatisfy(\.isNumber) }

    /// A text cut short may end inside a number: what could be the beginning of one goes too.
    private static func cutOpen(_ text: String, _ range: NSRange) -> [NSRange] {
        guard let m = edge.firstMatch(in: text, range: range) else { return [] }
        let run = (text as NSString).substring(with: m.range), signs = run.filter { $0.isLetter || $0.isNumber }, start = signs.prefix(2)
        if signs.first?.isNumber == true {   // from one of its groups on, as a card begins: by fours, or eight figures and more in one block
            let u = Array(run.utf16), groups = u.indices.filter { digit(u[$0]) && ($0 == 0 || !digit(u[$0 - 1])) }.map { from in (from: from, size: u[from...].prefix(while: digit).count) }
            for (i, group) in groups.enumerated() {
                let sizes = groups[i...].map(\.size), digits = u[group.from...].filter(digit).map { Int($0) - 48 }, at = m.range.location + group.from
                guard sizes[0] == 4 && digits.count > 5 && (sizes.dropFirst().dropLast().allSatisfy { $0 == 4 } || sizes[1] == 6) || sizes.count == 1 && digits.count > 7 else { continue }
                if at > 0, (text as NSString).character(at: at - 1) == 43 { continue }   // « +33 »: a phone
                if [14, 15, 16].contains(where: { issuer(Array(digits.prefix(4)) + Array(repeating: 0, count: $0 - 4)) }) { return [NSRange(location: at, length: NSMaxRange(m.range) - at)] }
            }
            return []
        }
        if start.allSatisfy(\.isLetter), signs.dropFirst(2).prefix(2).allSatisfy(\.isNumber), signs.count > 3, run.prefix(3) != "sk_", !run.prefix(3).contains("-") {
            // A country, or a few words and an amount.
            return ibanSizes[start.uppercased()] != nil && signs.filter(\.isNumber).count * 2 >= signs.count ? [m.range] : []
        }
        return [m.range]
    }

    private static func places(_ text: String, _ cut: Int) -> [NSRange] {
        hidden(text) + (cut > 0 && text.count >= cut ? cutOpen(text, NSRange(location: 0, length: text.utf16.count)) : [])
    }

    private static func joined(_ places: [NSRange]) -> [NSRange] {
        places.sorted { $0.location < $1.location }.reduce(into: []) { joined, place in
            if let last = joined.last, place.location <= NSMaxRange(last) { joined[joined.count - 1] = NSUnionRange(last, place) } else { joined.append(place) }
        }
    }

    private static func marked(_ text: String, _ places: [NSRange]) -> String {
        guard !places.isEmpty else { return text }
        let out = NSMutableString(string: text)
        for place in joined(places).reversed() { out.replaceCharacters(in: place, with: mark) }
        return out as String
    }

    /// The text with « [masqué] » in place of each card, IBAN, key and password. `cut`: the length at which it may have been cut (0: it
    /// is whole).
    static func cover(_ text: String, cut: Int = 0) -> String { marked(text, places(text, cut)) }

    /// `mark` is in it, as a model writes it back, or as an address does. « (masqué) » is an ordinary word.
    static func isIn(_ text: String) -> Bool { (text.removingPercentEncoding ?? text).range(of: "(?i)\\[\\s*masqu[ée]\\s*\\]", options: .regularExpression) != nil }

    /// What `cover` takes out of it, for the person's own eyes.
    static func numbers(in text: String) -> [String] { joined(hidden(text)).map { (text as NSString).substring(with: $0) } }

    /// An answer with each of its texts covered.
    static func covered(_ value: Any) -> Any {
        if let text = value as? String { return cover(text) }
        if let list = value as? [Any] { return list.map(covered) }
        return (value as? [String: Any])?.mapValues(covered) ?? value
    }

    /// What a field holds: all of it is a password when the field's name says so.
    static func value(_ value: String, of name: String) -> String {
        if asks(name) { return password(value) }
        let start = name + " : ", all = cover(start + value)
        return all.hasPrefix(start) ? String(all.dropFirst(start.count)) : cover(value)
    }

    /// The names of a window's controls, covered together: a card can be written in four boxes, an IBAN over two lines. `box`: where it is,
    /// `cut`: the length at which it may have been cut.
    static func coverAll(_ names: [(text: String, box: CGRect?, cut: Int)]) -> [String] {
        var hits = names.map { places($0.text, $0.cut) }
        // Those that can hold a piece of a number.
        let seen = names.enumerated().compactMap { i, one in one.box.flatMap { $0.width > 0 && one.text.contains(where: \.isNumber) ? (i: i, text: one.text, box: $0) : nil } }
            .sorted { $0.box.minX < $1.box.minX }
        typealias Piece = (i: Int, text: String, box: CGRect)
        func four(_ piece: Piece) -> Bool { isFour(piece.text) }
        func together(_ chain: [Piece]) {
            var text = "", starts: [Int] = []
            for piece in chain {
                if !text.isEmpty { text += " " }
                starts.append(text.utf16.count)
                text += piece.text
            }
            for place in hidden(text) where !has(twoOfEight, (text as NSString).substring(with: place)) {   // two numbers of eight, each in its control
                for (piece, start) in zip(chain, starts) {
                    let own = NSIntersectionRange(place, NSRange(location: start, length: piece.text.utf16.count))
                    if own.length > 0 { hits[piece.i].append(NSRange(location: own.location - start, length: own.length)) }
                }
            }
        }
        /// On the same row, near enough to go on.
        func follows(_ a: CGRect, _ b: CGRect) -> Bool {
            abs(a.midY - b.midY) < min(a.height, b.height) * 0.5 && -a.height <= b.minX - a.maxX && b.minX - a.maxX < 7 * a.height
        }
        func under(_ a: Piece) -> Piece? {
            seen.first { 0 <= $0.box.minY - a.box.maxY + 2 && $0.box.minY - a.box.maxY + 2 < a.box.height * 1.2 && abs($0.box.minX - a.box.minX) < a.box.height * 1.5 }
        }
        var led = Set<Int>()
        for k in seen.indices where !led.contains(k) {
            var chain = [seen[k]], at = k
            while let after = seen.indices[(at + 1)...].first(where: { follows(seen[at].box, seen[$0].box) }) {
                chain.append(seen[after])
                led.insert(after)
                at = after
            }
            if chain.count == 4 || chain.count > 1 && !chain.allSatisfy(four) { together(chain) }   // else a sheet's row
        }
        let goesOn = Set(seen.filter(four).compactMap { under($0)?.i })   // four figures just above it: a column
        for one in seen {
            var chain = [one]
            while chain.count < 5, let below = under(chain[chain.count - 1]) { chain.append(below) }
            for n in 2..<max(3, min(chain.count, 4) + 1) where n <= chain.count {
                let column = chain[..<n].allSatisfy(four)
                if !column || n == 4 && !goesOn.contains(one.i) && !(chain.count > 4 && four(chain[4])) { together(Array(chain[..<n])) }
            }
        }
        return zip(names, hits).map { marked($0.text, $1) }
    }
}

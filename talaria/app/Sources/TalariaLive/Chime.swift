import AppKit

/// The sound of a session opening: two soft notes going up, drawn here (no file). The companion plays the same.
enum Chime {
    static let wav: Data = {
        let rate = 44_100.0, notes = [(659.26, 0.0), (987.77, 0.09)]
        let samples = (0..<Int(rate * 0.6)).map { index -> Int16 in
            let now = Double(index) / rate
            let sum = notes.reduce(0.0) { total, note in
                let age = now - note.1
                guard age > 0 else { return total }
                return total + sin(2 * .pi * note.0 * age) * min(1, age / 0.008) * exp(-age * 13)
            }
            return Int16(sum * 0.13 * 32_767)
        }
        let bytes = samples.count * 2
        var data = Data()
        func text(_ value: String) { data.append(contentsOf: value.utf8) }
        func number<T: FixedWidthInteger>(_ value: T) { withUnsafeBytes(of: value.littleEndian) { data.append(contentsOf: $0) } }
        text("RIFF"); number(UInt32(36 + bytes)); text("WAVEfmt "); number(UInt32(16))
        number(UInt16(1)); number(UInt16(1)); number(UInt32(rate)); number(UInt32(rate) * 2); number(UInt16(2)); number(UInt16(16))
        text("data"); number(UInt32(bytes)); samples.forEach { number($0) }
        return data
    }()

    private static let sound = NSSound(data: wav)

    static var testPlay: (() -> Void)?   // self-test: played, without a sound

    static func play() {
        if let testPlay { return testPlay() }
        sound?.stop(); sound?.play()
    }
}

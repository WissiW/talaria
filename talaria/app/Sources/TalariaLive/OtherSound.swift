import CoreAudio
import Foundation

/// Whether another app plays sound on this Mac: a film, a call, a page. The microphone hears it as it hears the person.
enum OtherSound {
    static var plays: Bool {
        guard #available(macOS 14.2, *) else {
            // Who plays is not told: any sound counts.
            guard let output: AudioObjectID = read(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyDefaultOutputDevice, 0) else { return false }
            return read(output, kAudioDevicePropertyDeviceIsRunningSomewhere, UInt32(0)) != 0
        }
        let own = getpid()
        return processes().contains { read($0, kAudioProcessPropertyIsRunningOutput, UInt32(0)) == 1 && read($0, kAudioProcessPropertyPID, pid_t(0)) != own }
    }

    @available(macOS 14.2, *)
    private static func processes() -> [AudioObjectID] {
        var address = address(kAudioHardwarePropertyProcessObjectList), size = UInt32(0)
        let system = AudioObjectID(kAudioObjectSystemObject)
        guard AudioObjectGetPropertyDataSize(system, &address, 0, nil, &size) == noErr, size > 0 else { return [] }
        var all = [AudioObjectID](repeating: 0, count: Int(size) / MemoryLayout<AudioObjectID>.size)
        guard AudioObjectGetPropertyData(system, &address, 0, nil, &size, &all) == noErr else { return [] }
        return Array(all.prefix(Int(size) / MemoryLayout<AudioObjectID>.size))
    }

    private static func address(_ selector: AudioObjectPropertySelector) -> AudioObjectPropertyAddress {
        AudioObjectPropertyAddress(mSelector: selector, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    }

    private static func read<T>(_ object: AudioObjectID, _ selector: AudioObjectPropertySelector, _ start: T) -> T? {
        var address = address(selector), value = start, size = UInt32(MemoryLayout<T>.size)
        return AudioObjectGetPropertyData(object, &address, 0, nil, &size, &value) == noErr ? value : nil
    }
}

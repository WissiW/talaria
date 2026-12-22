import AppKit

// `TalariaLive --selftest [--live]` checks the app without a person (see SelfTest.swift).
if let flag = CommandLine.arguments.firstIndex(of: "--mock") {
    let folder = CommandLine.arguments.count > flag + 1 ? CommandLine.arguments[flag + 1] : "/tmp/talaria-mock"
    NSApplication.shared.setActivationPolicy(.prohibited)
    exit(MockScreen.write(to: folder))
}
if CommandLine.arguments.contains("--selftest") {
    SelfTest.main(arguments: CommandLine.arguments)
}

// A second copy, moved or built elsewhere, would take the shortcut and the link of the one already open: it leaves.
guard Settings.hold(Settings.shared.folder.appendingPathComponent("app.lock")) != nil else { exit(0) }

// Menu-bar app: no Dock icon, no main window. Control-Space (by default) starts and stops a session.
let application = NSApplication.shared
let appDelegate = AppDelegate()
application.delegate = appDelegate
application.setActivationPolicy(.accessory)
application.run()

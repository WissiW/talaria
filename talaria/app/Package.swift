// swift-tools-version:5.9
// Talaria Live: the voice co-pilot for the Mac. Built by `hermes talaria app` (or ./build.sh).
import PackageDescription

let package = Package(
    name: "TalariaLive",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(
            name: "TalariaLive",
            path: "Sources/TalariaLive",
            linkerSettings: [
                .linkedFramework("AppKit"),
                .linkedFramework("ApplicationServices"),
                .linkedFramework("AVFoundation"),
                .linkedFramework("Carbon"),
                .linkedFramework("ScreenCaptureKit"),
                .linkedFramework("Speech"),
                .linkedFramework("Vision"),
            ]
        ),
    ]
)

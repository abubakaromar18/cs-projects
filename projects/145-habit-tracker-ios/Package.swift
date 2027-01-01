// swift-tools-version:5.9
import PackageDescription

// HabitCore is the UI-free heart of the app: calendar-day math, schedules,
// streak calculation, persistence and the widget snapshot. It only uses
// Foundation, so it builds and tests on macOS *and* Linux.
//
// The SwiftUI app (App/), the WidgetKit extension (Widget/) and the code they
// share (Shared/) are Apple-only and are built by the Xcode project that
// `xcodegen` generates from project.yml. Both link against this package.
let package = Package(
    name: "HabitTracker",
    platforms: [.iOS(.v17), .macOS(.v13)],
    products: [
        .library(name: "HabitCore", targets: ["HabitCore"]),
    ],
    targets: [
        .target(name: "HabitCore"),
        .testTarget(name: "HabitCoreTests", dependencies: ["HabitCore"]),
    ]
)

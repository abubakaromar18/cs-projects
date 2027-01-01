import Foundation
import HabitCore

/// The App Group both the app and the widget extension belong to. Change this
/// (and the entitlements files) to a group under your own team ID.
enum SharedContainer {
    static let appGroupID = "group.com.example.habittracker"

    /// `habits.json` inside the shared container. Falls back to the app's own
    /// Application Support folder when the group is not configured (e.g. in
    /// SwiftUI previews), so the app still runs — the widget just won't see it.
    static var habitsURL: URL {
        let base = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupID)
            ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        return base.appendingPathComponent("habits.json")
    }

    static func makePersistence() -> JSONFilePersistence {
        JSONFilePersistence(url: habitsURL)
    }
}

import Foundation

/// Where habits are loaded from and saved to.
///
/// The app and the widget extension are separate processes. They share data
/// through a JSON file in an App Group container; `JSONFilePersistence` is
/// that file. Tests use `InMemoryPersistence`.
public protocol HabitPersistence: AnyObject {
    func load() throws -> [Habit]
    func save(_ habits: [Habit]) throws
}

/// On-disk envelope. The version field lets a future release migrate old
/// files instead of failing to decode them.
struct HabitFile: Codable {
    static let currentVersion = 1
    var version: Int
    var habits: [Habit]
}

public enum PersistenceError: Error, Equatable {
    case unsupportedVersion(Int)
}

public final class JSONFilePersistence: HabitPersistence {
    public let url: URL

    public init(url: URL) {
        self.url = url
    }

    /// A missing file is not an error: it is a fresh install.
    public func load() throws -> [Habit] {
        guard FileManager.default.fileExists(atPath: url.path) else { return [] }
        let data = try Data(contentsOf: url)
        let file = try JSONDecoder().decode(HabitFile.self, from: data)
        guard file.version <= HabitFile.currentVersion else {
            throw PersistenceError.unsupportedVersion(file.version)
        }
        return file.habits
    }

    /// Writes atomically (to a temp file, then renamed) so the widget never
    /// reads a half-written file while the app is saving.
    public func save(_ habits: [Habit]) throws {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let data = try encoder.encode(HabitFile(version: HabitFile.currentVersion, habits: habits))
        try FileManager.default.createDirectory(
            at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try data.write(to: url, options: .atomic)
    }
}

public final class InMemoryPersistence: HabitPersistence {
    public private(set) var saved: [Habit]
    public private(set) var saveCount = 0
    /// Set to make the next save fail, to test error handling.
    public var failNextSave: Error?

    public init(_ habits: [Habit] = []) {
        saved = habits
    }

    public func load() throws -> [Habit] { saved }

    public func save(_ habits: [Habit]) throws {
        if let error = failNextSave {
            failNextSave = nil
            throw error
        }
        saved = habits
        saveCount += 1
    }
}

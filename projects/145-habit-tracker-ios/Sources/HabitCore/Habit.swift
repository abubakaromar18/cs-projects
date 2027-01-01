import Foundation

/// A time of day for a reminder notification, independent of time zone.
public struct ReminderTime: Hashable, Codable, Sendable {
    public var hour: Int
    public var minute: Int

    public init(hour: Int, minute: Int) {
        precondition((0...23).contains(hour) && (0...59).contains(minute))
        self.hour = hour
        self.minute = minute
    }

    /// "07:05"
    public var label: String {
        (hour < 10 ? "0" : "") + "\(hour):" + (minute < 10 ? "0" : "") + "\(minute)"
    }
}

/// One habit and its full completion history.
///
/// Completions are a set of `Day`s rather than a log of timestamps: a habit is
/// either done on a day or not, and set membership makes "toggle today" and
/// "was it done on X?" O(1).
public struct Habit: Identifiable, Hashable, Codable, Sendable {
    public let id: UUID
    public var name: String
    /// A single emoji shown next to the name and in the widget.
    public var emoji: String
    /// Accent colour as "#RRGGBB"; the app converts it to a SwiftUI `Color`.
    public var colorHex: String
    public var schedule: Schedule
    /// The day the habit was created. Days before it are never "missed".
    public var startDay: Day
    public var completions: Set<Day>
    public var reminder: ReminderTime?
    public var isArchived: Bool

    public init(id: UUID = UUID(),
                name: String,
                emoji: String = "✅",
                colorHex: String = "#34C759",
                schedule: Schedule = .daily,
                startDay: Day,
                completions: Set<Day> = [],
                reminder: ReminderTime? = nil,
                isArchived: Bool = false) {
        self.id = id
        self.name = name
        self.emoji = emoji
        self.colorHex = colorHex
        self.schedule = schedule.normalized
        self.startDay = startDay
        self.completions = completions
        self.reminder = reminder
        self.isArchived = isArchived
    }

    public func isCompleted(on day: Day) -> Bool { completions.contains(day) }

    public func isScheduled(on day: Day) -> Bool { schedule.isScheduled(on: day) }

    /// Marks or unmarks `day`. Future days cannot be checked off; the caller
    /// passes `today` so this stays a pure function of its inputs.
    /// - Returns: the new completion state for `day`.
    @discardableResult
    public mutating func toggle(on day: Day, today: Day) -> Bool {
        guard day <= today else { return isCompleted(on: day) }
        if completions.remove(day) == nil {
            completions.insert(day)
            return true
        }
        return false
    }

    /// The first day that counts for statistics: the start day, or an earlier
    /// completion if history was imported or back-filled.
    public var effectiveStart: Day {
        completions.min().map { Swift.min($0, startDay) } ?? startDay
    }
}

/// Validation for the create/edit form, kept here so it is unit-tested.
public enum HabitValidationError: Error, Equatable, CustomStringConvertible {
    case emptyName
    case nameTooLong(max: Int)
    case noScheduledDays
    case invalidColor(String)

    public var description: String {
        switch self {
        case .emptyName: return "Give the habit a name."
        case .nameTooLong(let max): return "Keep the name under \(max) characters."
        case .noScheduledDays: return "Pick at least one day."
        case .invalidColor(let hex): return "\(hex) is not a colour like #34C759."
        }
    }
}

extension Habit {
    public static let maxNameLength = 40

    /// Returns every problem with the habit, or an empty array if it is valid.
    public func validate() -> [HabitValidationError] {
        var errors: [HabitValidationError] = []
        let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty { errors.append(.emptyName) }
        if trimmed.count > Habit.maxNameLength { errors.append(.nameTooLong(max: Habit.maxNameLength)) }
        if schedule.daysPerWeek == 0 { errors.append(.noScheduledDays) }
        if !Habit.isValidHex(colorHex) { errors.append(.invalidColor(colorHex)) }
        return errors
    }

    static func isValidHex(_ hex: String) -> Bool {
        guard hex.count == 7, hex.first == "#" else { return false }
        return hex.dropFirst().allSatisfy(\.isHexDigit)
    }
}

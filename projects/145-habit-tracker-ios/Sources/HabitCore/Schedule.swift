import Foundation

/// Day of the week, numbered like `Calendar.component(.weekday, ...)`:
/// Sunday = 1 through Saturday = 7.
public enum Weekday: Int, CaseIterable, Codable, Comparable, Sendable {
    case sunday = 1, monday, tuesday, wednesday, thursday, friday, saturday

    public static let weekdays: Set<Weekday> = [.monday, .tuesday, .wednesday, .thursday, .friday]
    public static let weekend: Set<Weekday> = [.saturday, .sunday]

    /// Short English label used by the UI and the widget ("Mon").
    public var shortName: String {
        ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][rawValue - 1]
    }

    /// One-letter label for compact week strips ("M").
    public var initial: String { String(shortName.prefix(1)) }

    /// All seven days starting from `first`, e.g. Monday-first for Europe.
    public static func ordered(startingAt first: Weekday) -> [Weekday] {
        (0..<7).map { Weekday(rawValue: (first.rawValue - 1 + $0) % 7 + 1)! }
    }

    public static func < (lhs: Weekday, rhs: Weekday) -> Bool { lhs.rawValue < rhs.rawValue }
}

/// Which days a habit is expected to be done.
///
/// Days a habit is *not* scheduled on never break a streak: a "weekdays only"
/// habit keeps its streak across the weekend. Doing it anyway on an off day is
/// allowed and recorded, but does not extend the streak.
public enum Schedule: Hashable, Codable, Sendable {
    case daily
    case on(Set<Weekday>)

    public func isScheduled(on day: Day) -> Bool {
        switch self {
        case .daily:
            return true
        case .on(let days):
            return days.contains(day.weekday)
        }
    }

    /// Number of scheduled days per week (0...7).
    public var daysPerWeek: Int {
        switch self {
        case .daily: return 7
        case .on(let days): return days.count
        }
    }

    /// Normalises "every day of the week" to `.daily` so equal schedules
    /// compare equal.
    public var normalized: Schedule {
        if case .on(let days) = self, days.count == 7 { return .daily }
        return self
    }

    /// Human-readable summary: "Every day", "Weekdays", "Mon, Wed, Fri".
    public var summary: String {
        switch normalized {
        case .daily:
            return "Every day"
        case .on(let days):
            if days.isEmpty { return "Never" }
            if days == Weekday.weekdays { return "Weekdays" }
            if days == Weekday.weekend { return "Weekends" }
            // Present Monday-first, which reads naturally in a list.
            return Weekday.ordered(startingAt: .monday)
                .filter(days.contains)
                .map(\.shortName)
                .joined(separator: ", ")
        }
    }
}

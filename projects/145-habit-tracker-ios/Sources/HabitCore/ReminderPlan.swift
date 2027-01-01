import Foundation

/// Turns a habit's reminder into repeating notification triggers.
///
/// `UNCalendarNotificationTrigger(dateMatching:repeats:)` takes
/// `DateComponents`. A daily habit needs one trigger (hour + minute); a habit
/// on specific weekdays needs one per weekday. Computing them here keeps the
/// notification code in the app trivial and testable.
public enum ReminderPlan {
    public struct Trigger: Equatable, Sendable {
        /// Stable identifier so re-scheduling replaces, rather than
        /// duplicates, pending notifications.
        public let identifier: String
        public let components: DateComponents
    }

    public static func triggers(for habit: Habit) -> [Trigger] {
        guard let time = habit.reminder, !habit.isArchived else { return [] }
        switch habit.schedule.normalized {
        case .daily:
            return [Trigger(identifier: "\(habit.id.uuidString)-daily",
                            components: DateComponents(hour: time.hour, minute: time.minute))]
        case .on(let days):
            return days.sorted().map { weekday in
                Trigger(identifier: "\(habit.id.uuidString)-\(weekday.rawValue)",
                        components: DateComponents(hour: time.hour, minute: time.minute,
                                                   weekday: weekday.rawValue))
            }
        }
    }

    /// Identifiers of every trigger a habit could ever have, so the app can
    /// cancel all of them when a habit is edited, archived or deleted.
    public static func allIdentifiers(for id: UUID) -> [String] {
        ["\(id.uuidString)-daily"] + Weekday.allCases.map { "\(id.uuidString)-\($0.rawValue)" }
    }
}

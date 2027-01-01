import Foundation

/// Everything a Home Screen widget needs to draw, precomputed.
///
/// Widgets get a tiny time and memory budget, so the extension's timeline
/// provider builds one of these from the shared habit file and the view code
/// only lays it out. Keeping it in HabitCore means the selection and ordering
/// rules are unit-tested on Linux.
public struct WidgetSnapshot: Equatable, Codable, Sendable {
    public struct Item: Equatable, Codable, Identifiable, Sendable {
        public let id: UUID
        public let name: String
        public let emoji: String
        public let colorHex: String
        public let isDone: Bool
        public let currentStreak: Int
    }

    public let day: Day
    /// Habits due today, not-done first, at most `limit` of them.
    public let items: [Item]
    public let doneCount: Int
    public let dueCount: Int
    /// The best current streak among active habits, for the small widget.
    public let bestStreak: Int
    public let bestStreakEmoji: String?

    public var fractionDone: Double { dueCount == 0 ? 1 : Double(doneCount) / Double(dueCount) }
    public var allDone: Bool { doneCount == dueCount }
    /// How many due habits did not fit in the widget ("+2 more").
    public var hiddenCount: Int { dueCount - items.count }

    public init(habits: [Habit], today: Day, limit: Int) {
        let active = habits.filter { !$0.isArchived }
        let due = active.filter { $0.isScheduled(on: today) }
        let ordered = due.filter { !$0.isCompleted(on: today) } + due.filter { $0.isCompleted(on: today) }

        self.day = today
        self.items = ordered.prefix(max(0, limit)).map { habit in
            Item(id: habit.id,
                 name: habit.name,
                 emoji: habit.emoji,
                 colorHex: habit.colorHex,
                 isDone: habit.isCompleted(on: today),
                 currentStreak: StreakCalculator.currentStreak(for: habit, today: today))
        }
        self.doneCount = due.filter { $0.isCompleted(on: today) }.count
        self.dueCount = due.count

        // Ties go to the habit listed first, so the widget does not flicker
        // between equally long streaks.
        var best: (streak: Int, emoji: String)?
        for habit in active {
            let streak = StreakCalculator.currentStreak(for: habit, today: today)
            if streak > (best?.streak ?? 0) { best = (streak: streak, emoji: habit.emoji) }
        }
        self.bestStreak = best?.streak ?? 0
        self.bestStreakEmoji = best?.emoji
    }

    /// Placeholder shown in the widget gallery before real data loads.
    public static func preview(today: Day) -> WidgetSnapshot {
        let habits = [
            Habit(name: "Read 20 pages", emoji: "📚", colorHex: "#5856D6", startDay: today.adding(days: -9),
                  completions: Set((1...9).map { today.adding(days: -$0) })),
            Habit(name: "Drink water", emoji: "💧", colorHex: "#32ADE6", startDay: today.adding(days: -3),
                  completions: [today, today.previous]),
            Habit(name: "Stretch", emoji: "🧘", colorHex: "#FF9500", startDay: today),
        ]
        return WidgetSnapshot(habits: habits, today: today, limit: 4)
    }
}

/// When the widget should next refresh.
public enum WidgetSchedule {
    /// Streaks and "due today" flip at midnight, so refresh just after the
    /// next local midnight. App changes trigger an immediate reload on top.
    public static func nextRefresh(after now: Date, calendar: Calendar = .current) -> Date {
        let tomorrow = Day(now, calendar: calendar).next
        return tomorrow.startDate(calendar: calendar).addingTimeInterval(60)
    }
}

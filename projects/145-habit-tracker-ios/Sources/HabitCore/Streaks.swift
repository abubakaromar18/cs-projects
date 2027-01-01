import Foundation

/// Summary statistics for one habit as of a given day.
public struct HabitStats: Equatable, Sendable {
    /// Consecutive scheduled days completed, ending today or yesterday.
    public var currentStreak: Int
    /// The longest run of consecutive scheduled days ever completed.
    public var longestStreak: Int
    /// All completions, including those on unscheduled days.
    public var totalCompletions: Int
    /// Completed scheduled days / scheduled days in the window, 0...1.
    public var completionRate: Double
    /// Whether today's check-in is still open (scheduled and not yet done).
    public var isDueToday: Bool
}

/// Streak rules, in one place so the app, widget and tests agree:
///
/// 1. Only **scheduled** days matter. An unscheduled day neither breaks nor
///    extends a streak — it is skipped as if it did not exist.
/// 2. **Today is a grace day.** If today is scheduled but not done yet, the
///    streak is the one that ended yesterday; it only breaks at midnight.
/// 3. Days before the habit's start are not counted as misses.
///
/// Each function walks the days once, so cost is O(days since start), which
/// for a habit tracker is at most a few thousand iterations.
public enum StreakCalculator {

    public static func currentStreak(for habit: Habit, today: Day) -> Int {
        let start = habit.effectiveStart
        var streak = 0
        var day = today
        while day >= start {
            if habit.isScheduled(on: day) {
                if habit.isCompleted(on: day) {
                    streak += 1
                } else if day != today {
                    break            // a missed scheduled day ends the streak
                }
                // not done today: grace, keep looking at yesterday
            }
            day = day.previous
        }
        return streak
    }

    public static func longestStreak(for habit: Habit, today: Day) -> Int {
        var best = 0
        var run = 0
        for day in DayRange(from: habit.effectiveStart, through: today) where habit.isScheduled(on: day) {
            if habit.isCompleted(on: day) {
                run += 1
                best = max(best, run)
            } else if day != today {
                run = 0
            }
        }
        return best
    }

    /// Share of scheduled days completed over the last `days` days (inclusive
    /// of today), clipped to the habit's start. Today only counts once done,
    /// so an unfinished morning does not drag the rate down.
    public static func completionRate(for habit: Habit, today: Day, lastDays days: Int = 30) -> Double {
        precondition(days > 0)
        let windowStart = max(habit.effectiveStart, today.adding(days: -(days - 1)))
        var scheduled = 0
        var done = 0
        for day in DayRange(from: windowStart, through: today) where habit.isScheduled(on: day) {
            let completed = habit.isCompleted(on: day)
            if day == today && !completed { continue }
            scheduled += 1
            if completed { done += 1 }
        }
        return scheduled == 0 ? 0 : Double(done) / Double(scheduled)
    }

    public static func stats(for habit: Habit, today: Day, rateWindow: Int = 30) -> HabitStats {
        HabitStats(
            currentStreak: currentStreak(for: habit, today: today),
            longestStreak: longestStreak(for: habit, today: today),
            totalCompletions: habit.completions.filter { $0 <= today }.count,
            completionRate: completionRate(for: habit, today: today, lastDays: rateWindow),
            isDueToday: habit.isScheduled(on: today) && !habit.isCompleted(on: today)
        )
    }
}

/// Milestones celebrated in the UI when a streak reaches them.
public enum StreakMilestone {
    public static let values = [3, 7, 14, 30, 50, 100, 200, 365, 500, 1000]

    /// The milestone just reached, if `streak` is exactly one of them.
    public static func reached(_ streak: Int) -> Int? {
        values.contains(streak) ? streak : nil
    }

    /// The next milestone above `streak`, for "4 days to go" hints.
    public static func next(after streak: Int) -> Int? {
        values.first { $0 > streak }
    }
}

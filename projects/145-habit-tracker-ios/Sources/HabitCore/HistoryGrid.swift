import Foundation

/// The state of one square in the GitHub-style history heatmap.
public enum DayState: Hashable, Sendable {
    case done           // scheduled and completed
    case bonus          // completed on an unscheduled day
    case missed         // scheduled, in the past, not completed
    case pending        // today, scheduled, not completed yet
    case off            // not scheduled, not completed
    case beforeStart    // before the habit existed
    case future
}

/// A calendar heatmap: columns are weeks (oldest first), rows are weekdays.
///
/// This is pure layout data; `HistoryGridView` in the app and the medium
/// widget just map each `DayState` to a colour.
public struct HistoryGrid: Equatable, Sendable {
    public struct Cell: Equatable, Sendable {
        public let day: Day
        public let state: DayState
    }

    /// `weeks[w][r]` is the cell for week `w`, row `r` (row 0 = first weekday).
    public let weeks: [[Cell]]
    public let firstWeekday: Weekday

    /// Row labels in display order.
    public var rowLabels: [Weekday] { Weekday.ordered(startingAt: firstWeekday) }

    /// Builds `weekCount` full weeks, the last of which contains `today`.
    public init(habit: Habit, today: Day, weekCount: Int, firstWeekday: Weekday = .sunday) {
        precondition(weekCount > 0)
        self.firstWeekday = firstWeekday
        let lastWeekStart = today.startOfWeek(firstWeekday: firstWeekday)
        let firstDay = lastWeekStart.adding(days: -7 * (weekCount - 1))
        let start = habit.effectiveStart

        weeks = (0..<weekCount).map { week in
            (0..<7).map { row in
                let day = firstDay.adding(days: week * 7 + row)
                return Cell(day: day, state: HistoryGrid.state(of: habit, on: day, today: today, start: start))
            }
        }
    }

    static func state(of habit: Habit, on day: Day, today: Day, start: Day) -> DayState {
        if day > today { return .future }
        if day < start { return .beforeStart }
        let scheduled = habit.isScheduled(on: day)
        let done = habit.isCompleted(on: day)
        switch (scheduled, done) {
        case (true, true): return .done
        case (false, true): return .bonus
        case (false, false): return .off
        case (true, false): return day == today ? .pending : .missed
        }
    }

    /// Counts of each state, handy for accessibility summaries and tests.
    public var tally: [DayState: Int] {
        var counts: [DayState: Int] = [:]
        for cell in weeks.joined() { counts[cell.state, default: 0] += 1 }
        return counts
    }
}

/// The Mon–Sun strip shown under each habit in the list.
public struct WeekStrip: Equatable, Sendable {
    public let cells: [HistoryGrid.Cell]

    public init(habit: Habit, today: Day, firstWeekday: Weekday = .monday) {
        let grid = HistoryGrid(habit: habit, today: today, weekCount: 1, firstWeekday: firstWeekday)
        cells = grid.weeks[0]
    }
}

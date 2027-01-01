import XCTest
@testable import HabitCore

/// Schedule, Habit validation, the history grid, the widget snapshot and
/// reminder triggers.
final class ModelTests: XCTestCase {
    let today = Day(year: 2026, month: 12, day: 31)   // a Thursday

    // MARK: Schedule

    func testScheduleMembership() {
        let mwf = Schedule.on([.monday, .wednesday, .friday])
        XCTAssertTrue(mwf.isScheduled(on: today.previous))        // Wed
        XCTAssertFalse(mwf.isScheduled(on: today))                // Thu
        XCTAssertTrue(Schedule.daily.isScheduled(on: today))
        XCTAssertEqual(mwf.daysPerWeek, 3)
    }

    func testScheduleNormalisationAndSummary() {
        XCTAssertEqual(Schedule.on(Set(Weekday.allCases)).normalized, .daily)
        XCTAssertEqual(Schedule.daily.summary, "Every day")
        XCTAssertEqual(Schedule.on(Weekday.weekdays).summary, "Weekdays")
        XCTAssertEqual(Schedule.on(Weekday.weekend).summary, "Weekends")
        XCTAssertEqual(Schedule.on([.sunday, .monday, .friday]).summary, "Mon, Fri, Sun")
        XCTAssertEqual(Schedule.on([]).summary, "Never")
    }

    func testScheduleCodableRoundTrip() throws {
        for schedule in [Schedule.daily, .on([.tuesday, .thursday])] {
            let data = try JSONEncoder().encode(schedule)
            XCTAssertEqual(try JSONDecoder().decode(Schedule.self, from: data), schedule)
        }
    }

    func testWeekdayOrdering() {
        XCTAssertEqual(Weekday.ordered(startingAt: .monday).map(\.initial),
                       ["M", "T", "W", "T", "F", "S", "S"])
        XCTAssertEqual(Weekday.ordered(startingAt: .sunday).first, .sunday)
    }

    // MARK: Habit

    func testHabitInitNormalisesSchedule() {
        let h = Habit(name: "x", schedule: .on(Set(Weekday.allCases)), startDay: today)
        XCTAssertEqual(h.schedule, .daily)
    }

    func testValidation() {
        XCTAssertEqual(Habit(name: "Floss", startDay: today).validate(), [])
        XCTAssertEqual(Habit(name: String(repeating: "a", count: 41), startDay: today).validate(),
                       [.nameTooLong(max: 40)])
        XCTAssertEqual(Habit(name: "x", colorHex: "#12345G", startDay: today).validate(),
                       [.invalidColor("#12345G")])
    }

    func testReminderLabel() {
        XCTAssertEqual(ReminderTime(hour: 7, minute: 5).label, "07:05")
        XCTAssertEqual(ReminderTime(hour: 21, minute: 30).label, "21:30")
    }

    // MARK: History grid

    func testGridShapeAndAlignment() {
        let h = Habit(name: "x", startDay: today.adding(days: -30))
        let grid = HistoryGrid(habit: h, today: today, weekCount: 4)
        XCTAssertEqual(grid.weeks.count, 4)
        XCTAssertTrue(grid.weeks.allSatisfy { $0.count == 7 })
        XCTAssertTrue(grid.weeks.allSatisfy { $0[0].day.weekday == .sunday })
        // Today (Thu) is row 4 of the last column; Fri and Sat are in the future.
        XCTAssertEqual(grid.weeks[3][4].day, today)
        XCTAssertEqual(grid.weeks[3][5].state, .future)
        XCTAssertEqual(grid.weeks[3][6].state, .future)
    }

    func testGridStates() {
        let h = Habit(name: "x", schedule: .on(Weekday.weekdays),
                      startDay: today.adding(days: -3),                     // Mon 28th
                      completions: [today.adding(days: -3),                 // Mon: done
                                    today.adding(days: -4)])                // Sun: bonus, before start
        let week = WeekStrip(habit: h, today: today, firstWeekday: .sunday).cells
        XCTAssertEqual(week.map(\.state), [
            .bonus,      // Sun 27 — backfilled completion moves the effective start
            .done,       // Mon 28
            .missed,     // Tue 29
            .missed,     // Wed 30
            .pending,    // Thu 31 (today)
            .future,     // Fri
            .future,     // Sat
        ])
    }

    func testGridBeforeStartAndOffDays() {
        let h = Habit(name: "x", schedule: .on([.monday]), startDay: today.adding(days: -1))
        let week = WeekStrip(habit: h, today: today, firstWeekday: .monday).cells
        XCTAssertEqual(week.map(\.state), [.beforeStart, .beforeStart, .off, .off, .future, .future, .future])
        XCTAssertEqual(HistoryGrid(habit: h, today: today, weekCount: 2).tally[.future], 2)
    }

    // MARK: Widget snapshot

    func testSnapshotOrderingLimitAndCounts() {
        let habits = [
            Habit(name: "Done", startDay: today, completions: [today]),
            Habit(name: "A", startDay: today),
            Habit(name: "Archived", startDay: today, isArchived: true),
            Habit(name: "OffToday", schedule: .on([.monday]), startDay: today),
            Habit(name: "B", startDay: today),
            Habit(name: "C", startDay: today),
        ]
        let snap = WidgetSnapshot(habits: habits, today: today, limit: 3)
        XCTAssertEqual(snap.items.map(\.name), ["A", "B", "C"])
        XCTAssertEqual(snap.dueCount, 4)
        XCTAssertEqual(snap.doneCount, 1)
        XCTAssertEqual(snap.hiddenCount, 1)
        XCTAssertEqual(snap.fractionDone, 0.25)
        XCTAssertFalse(snap.allDone)
    }

    func testSnapshotBestStreakPrefersFirstOnTie() {
        let habits = [
            Habit(name: "a", emoji: "🅰️", startDay: today, completions: [today.previous, today.adding(days: -2)]),
            Habit(name: "b", emoji: "🅱️", startDay: today, completions: [today, today.previous]),
            Habit(name: "c", emoji: "©️", startDay: today, completions: [today]),
        ]
        let snap = WidgetSnapshot(habits: habits, today: today, limit: 4)
        XCTAssertEqual(snap.bestStreak, 2)
        XCTAssertEqual(snap.bestStreakEmoji, "🅰️")
    }

    func testEmptySnapshotCountsAsAllDone() {
        let snap = WidgetSnapshot(habits: [], today: today, limit: 4)
        XCTAssertTrue(snap.allDone)
        XCTAssertEqual(snap.fractionDone, 1)
        XCTAssertNil(snap.bestStreakEmoji)
        XCTAssertEqual(WidgetSnapshot.preview(today: today).items.count, 3)
    }

    func testNextRefreshIsJustAfterLocalMidnight() {
        var chicago = Calendar(identifier: .gregorian)
        chicago.timeZone = TimeZone(identifier: "America/Chicago")!
        let evening = Day(year: 2026, month: 12, day: 31).startDate(calendar: chicago).addingTimeInterval(20 * 3600)
        let refresh = WidgetSchedule.nextRefresh(after: evening, calendar: chicago)
        XCTAssertEqual(Day(refresh, calendar: chicago), Day(year: 2027, month: 1, day: 1))
        XCTAssertEqual(chicago.component(.hour, from: refresh), 0)
        XCTAssertEqual(chicago.component(.minute, from: refresh), 1)
    }

    // MARK: Reminders

    func testReminderTriggers() {
        let time = ReminderTime(hour: 8, minute: 15)
        let daily = Habit(name: "x", startDay: today, reminder: time)
        XCTAssertEqual(ReminderPlan.triggers(for: daily).map(\.components),
                       [DateComponents(hour: 8, minute: 15)])

        let twice = Habit(name: "x", schedule: .on([.friday, .tuesday]), startDay: today, reminder: time)
        let triggers = ReminderPlan.triggers(for: twice)
        XCTAssertEqual(triggers.map(\.components.weekday), [3, 6])
        XCTAssertTrue(triggers.allSatisfy { ReminderPlan.allIdentifiers(for: twice.id).contains($0.identifier) })

        XCTAssertEqual(ReminderPlan.triggers(for: Habit(name: "x", startDay: today)), [])
        XCTAssertEqual(ReminderPlan.triggers(for: Habit(name: "x", startDay: today, reminder: time, isArchived: true)), [])
    }
}

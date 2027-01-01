import XCTest
@testable import HabitCore

/// Builds habits relative to a fixed "today" so tests read like a calendar.
/// Today is Thursday 2026-12-31.
private let today = Day(year: 2026, month: 12, day: 31)

private func daysAgo(_ n: Int) -> Day { today.adding(days: -n) }

private func habit(_ schedule: Schedule = .daily,
                   startedDaysAgo: Int = 60,
                   doneDaysAgo: [Int]) -> Habit {
    Habit(name: "Test", schedule: schedule, startDay: daysAgo(startedDaysAgo),
          completions: Set(doneDaysAgo.map(daysAgo)))
}

final class StreakTests: XCTestCase {

    func testNoCompletionsMeansNoStreak() {
        let h = habit(doneDaysAgo: [])
        XCTAssertEqual(StreakCalculator.currentStreak(for: h, today: today), 0)
        XCTAssertEqual(StreakCalculator.longestStreak(for: h, today: today), 0)
    }

    func testStreakIncludingToday() {
        let h = habit(doneDaysAgo: [0, 1, 2, 3])
        XCTAssertEqual(StreakCalculator.currentStreak(for: h, today: today), 4)
    }

    func testTodayIsAGraceDay() {
        // Done the last three days but not yet today: the streak is still 3.
        let h = habit(doneDaysAgo: [1, 2, 3])
        XCTAssertEqual(StreakCalculator.currentStreak(for: h, today: today), 3)
    }

    func testMissingYesterdayBreaksTheStreak() {
        let h = habit(doneDaysAgo: [0, 2, 3, 4])
        XCTAssertEqual(StreakCalculator.currentStreak(for: h, today: today), 1)
        XCTAssertEqual(StreakCalculator.longestStreak(for: h, today: today), 3)
    }

    func testUnscheduledDaysAreSkipped() {
        // Weekdays only. Today is Thursday; the previous weekend was
        // Sat 26th (5 days ago) and Sun 27th (4 days ago).
        let h = habit(.on(Weekday.weekdays),
                      doneDaysAgo: [0, 1, 2, 3, /* weekend */ 6, 7])
        XCTAssertEqual(StreakCalculator.currentStreak(for: h, today: today), 6)
    }

    func testBonusCompletionOnOffDayDoesNotExtendStreak() {
        let h = habit(.on(Weekday.weekdays), doneDaysAgo: [0, 1, 2, 3, 4, 5])
        // 4 and 5 days ago were Sun and Sat: done, but they don't count.
        XCTAssertEqual(StreakCalculator.currentStreak(for: h, today: today), 4)
    }

    func testDaysBeforeStartAreNotMisses() {
        let h = habit(startedDaysAgo: 2, doneDaysAgo: [0, 1, 2])
        XCTAssertEqual(StreakCalculator.currentStreak(for: h, today: today), 3)
        XCTAssertEqual(StreakCalculator.longestStreak(for: h, today: today), 3)
    }

    func testBackfilledCompletionBeforeStartCounts() {
        let h = habit(startedDaysAgo: 0, doneDaysAgo: [0, 1, 2, 3, 4])
        XCTAssertEqual(h.effectiveStart, daysAgo(4))
        XCTAssertEqual(StreakCalculator.currentStreak(for: h, today: today), 5)
    }

    func testLongestStreakFindsBestRun() {
        let h = habit(doneDaysAgo: [1, 2, 10, 11, 12, 13, 14, 20])
        XCTAssertEqual(StreakCalculator.longestStreak(for: h, today: today), 5)
        XCTAssertEqual(StreakCalculator.currentStreak(for: h, today: today), 2)
    }

    func testLongestStreakNotBrokenByUnfinishedToday() {
        let h = habit(startedDaysAgo: 3, doneDaysAgo: [1, 2, 3])
        XCTAssertEqual(StreakCalculator.longestStreak(for: h, today: today), 3)
    }

    func testCompletionRateIgnoresUnfinishedToday() {
        // Started 9 days ago → 10 days in window, today not done yet →
        // 9 scheduled days count, 6 of them done.
        let h = habit(startedDaysAgo: 9, doneDaysAgo: [1, 2, 3, 5, 7, 9])
        XCTAssertEqual(StreakCalculator.completionRate(for: h, today: today, lastDays: 30), 6.0 / 9.0, accuracy: 1e-9)
    }

    func testCompletionRateWindow() {
        let h = habit(startedDaysAgo: 100, doneDaysAgo: Array(0..<7))
        XCTAssertEqual(StreakCalculator.completionRate(for: h, today: today, lastDays: 7), 1.0)
        XCTAssertEqual(StreakCalculator.completionRate(for: h, today: today, lastDays: 14), 0.5)
    }

    func testCompletionRateForBrandNewHabitIsZero() {
        let h = habit(startedDaysAgo: 0, doneDaysAgo: [])
        XCTAssertEqual(StreakCalculator.completionRate(for: h, today: today), 0)
    }

    func testStatsBundle() {
        let h = habit(.on([.monday, .wednesday, .friday]), startedDaysAgo: 14,
                      doneDaysAgo: [1, 3, 6, 8, 10])   // Wed 30, Mon 28, Fri 25, Wed 23, Mon 21
        let stats = StreakCalculator.stats(for: h, today: today)
        XCTAssertEqual(stats.currentStreak, 5)
        XCTAssertEqual(stats.longestStreak, 5)
        XCTAssertEqual(stats.totalCompletions, 5)
        XCTAssertFalse(stats.isDueToday, "Thursday is not scheduled")
    }

    func testMilestones() {
        XCTAssertEqual(StreakMilestone.reached(7), 7)
        XCTAssertNil(StreakMilestone.reached(8))
        XCTAssertEqual(StreakMilestone.next(after: 8), 14)
        XCTAssertEqual(StreakMilestone.next(after: 0), 3)
        XCTAssertNil(StreakMilestone.next(after: 5000))
    }
}

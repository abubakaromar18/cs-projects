import XCTest
@testable import HabitCore

final class DayTests: XCTestCase {

    func testEpochIsOrdinalZeroAndThursday() {
        let epoch = Day(year: 1970, month: 1, day: 1)
        XCTAssertEqual(epoch.ordinal, 0)
        XCTAssertEqual(epoch.weekday, .thursday)
    }

    func testKnownWeekdays() {
        XCTAssertEqual(Day(year: 2000, month: 1, day: 1).weekday, .saturday)
        XCTAssertEqual(Day(year: 2024, month: 2, day: 29).weekday, .thursday)
        XCTAssertEqual(Day(year: 2026, month: 12, day: 31).weekday, .thursday)
        XCTAssertEqual(Day(year: 1969, month: 12, day: 31).weekday, .wednesday)
    }

    func testRoundTripAcrossCenturies() {
        // Every day from 1899 to 2101 survives ordinal -> civil -> ordinal.
        let start = Day(year: 1899, month: 1, day: 1).ordinal
        let end = Day(year: 2101, month: 12, day: 31).ordinal
        for ordinal in start...end {
            let day = Day(ordinal: ordinal)
            XCTAssertEqual(Day(year: day.year, month: day.month, day: day.day).ordinal, ordinal)
        }
    }

    func testLeapYearRules() {
        XCTAssertTrue(Day.isLeap(2024))
        XCTAssertTrue(Day.isLeap(2000))
        XCTAssertFalse(Day.isLeap(1900))
        XCTAssertFalse(Day.isLeap(2026))
        XCTAssertEqual(Day(year: 2024, month: 2, day: 28).next, Day(year: 2024, month: 2, day: 29))
        XCTAssertEqual(Day(year: 2026, month: 2, day: 28).next, Day(year: 2026, month: 3, day: 1))
    }

    func testArithmeticAcrossYearBoundary() {
        let newYearsEve = Day(year: 2026, month: 12, day: 31)
        XCTAssertEqual(newYearsEve.next, Day(year: 2027, month: 1, day: 1))
        XCTAssertEqual(newYearsEve.adding(days: -365), Day(year: 2025, month: 12, day: 31))
        XCTAssertEqual(Day(year: 2026, month: 1, day: 1).distance(to: newYearsEve), 364)
    }

    func testStringRoundTripAndRejectsBadInput() {
        let day = Day(year: 2026, month: 3, day: 9)
        XCTAssertEqual(day.description, "2026-03-09")
        XCTAssertEqual(Day("2026-03-09"), day)
        XCTAssertNil(Day("2025-02-29"))
        XCTAssertNil(Day("2026-13-01"))
        XCTAssertNil(Day("2026-3-9"))
        XCTAssertNil(Day("yesterday"))
    }

    func testCodableUsesISOString() throws {
        let data = try JSONEncoder().encode([Day(year: 2026, month: 1, day: 5)])
        XCTAssertEqual(String(data: data, encoding: .utf8), #"["2026-01-05"]"#)
        XCTAssertEqual(try JSONDecoder().decode([Day].self, from: data), [Day(year: 2026, month: 1, day: 5)])
        XCTAssertThrowsError(try JSONDecoder().decode([Day].self, from: Data(#"["2026-02-30"]"#.utf8)))
    }

    func testStartOfWeek() {
        let thursday = Day(year: 2026, month: 12, day: 31)
        XCTAssertEqual(thursday.startOfWeek(firstWeekday: .sunday), Day(year: 2026, month: 12, day: 27))
        XCTAssertEqual(thursday.startOfWeek(firstWeekday: .monday), Day(year: 2026, month: 12, day: 28))
        let sunday = Day(year: 2026, month: 12, day: 27)
        XCTAssertEqual(sunday.startOfWeek(firstWeekday: .sunday), sunday)
        XCTAssertEqual(sunday.startOfWeek(firstWeekday: .monday), Day(year: 2026, month: 12, day: 21))
    }

    func testDateConversionUsesCalendarTimeZone() {
        // 2026-03-08 07:30 UTC is still March 7th in Chicago (UTC-6).
        let instant = Date(timeIntervalSince1970: 1_772_955_000)
        var utc = Calendar(identifier: .gregorian)
        utc.timeZone = TimeZone(identifier: "UTC")!
        var chicago = Calendar(identifier: .gregorian)
        chicago.timeZone = TimeZone(identifier: "America/Chicago")!

        XCTAssertEqual(Day(instant, calendar: utc), Day(year: 2026, month: 3, day: 8))
        XCTAssertEqual(Day(instant, calendar: chicago), Day(year: 2026, month: 3, day: 7))
    }

    func testStartDateAcrossDSTIsMidnight() {
        var chicago = Calendar(identifier: .gregorian)
        chicago.timeZone = TimeZone(identifier: "America/Chicago")!
        // DST starts 2026-03-08 in the US; that day is only 23 hours long.
        let dstDay = Day(year: 2026, month: 3, day: 8)
        let length = dstDay.next.startDate(calendar: chicago)
            .timeIntervalSince(dstDay.startDate(calendar: chicago))
        XCTAssertEqual(length, 23 * 3600)
        XCTAssertEqual(Day(dstDay.startDate(calendar: chicago), calendar: chicago), dstDay)
    }

    func testDayRange() {
        let a = Day(year: 2026, month: 1, day: 30)
        let range = DayRange(from: a, through: a.adding(days: 3))
        XCTAssertEqual(range.count, 4)
        XCTAssertEqual(range.map(\.description), ["2026-01-30", "2026-01-31", "2026-02-01", "2026-02-02"])
        XCTAssertEqual(Array(DayRange(from: a, through: a.previous)), [])
    }
}

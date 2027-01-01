import Foundation

/// A calendar day with no time and no time zone: "2026-12-31".
///
/// Habit tracking is about *days*, not instants. Storing completions as `Date`
/// values invites bugs: a check-in at 23:30 can land on the next day after a
/// flight, and adding 86 400 seconds is wrong across daylight-saving changes.
/// `Day` sidesteps both by storing the civil date and doing all arithmetic on a
/// plain integer ordinal (days since 1970-01-01), using Howard Hinnant's
/// `days_from_civil` / `civil_from_days` algorithms for the proleptic
/// Gregorian calendar.
///
/// A `Date` is turned into a `Day` exactly once, at the edge of the app, using
/// the user's current calendar and time zone.
public struct Day: Hashable, Comparable, Sendable {
    /// Days since 1970-01-01 (which has ordinal 0). Negative before 1970.
    public let ordinal: Int

    public init(ordinal: Int) {
        self.ordinal = ordinal
    }

    /// Creates a day from a civil date. Fields are not range-checked beyond a
    /// precondition, because an invalid day is always a programmer error.
    public init(year: Int, month: Int, day: Int) {
        precondition((1...12).contains(month), "month out of range: \(month)")
        precondition((1...Day.daysIn(month: month, year: year)).contains(day),
                     "day out of range: \(year)-\(month)-\(day)")
        self.ordinal = Day.daysFromCivil(year: year, month: month, day: day)
    }

    /// The day on which `date` falls, as seen in `calendar`'s time zone.
    public init(_ date: Date, calendar: Calendar = .current) {
        let parts = calendar.dateComponents([.year, .month, .day], from: date)
        self.init(year: parts.year!, month: parts.month!, day: parts.day!)
    }

    // MARK: Civil fields

    public var year: Int { Day.civilFromDays(ordinal).year }
    public var month: Int { Day.civilFromDays(ordinal).month }
    public var day: Int { Day.civilFromDays(ordinal).day }

    /// Day of the week. 1970-01-01 was a Thursday.
    public var weekday: Weekday {
        // Calendar-style numbering: Sunday = 1 ... Saturday = 7.
        // Thursday is 5, so ordinal 0 must map to 5.
        let index = ((ordinal + 4) % 7 + 7) % 7   // 0 = Sunday
        return Weekday(rawValue: index + 1)!
    }

    // MARK: Arithmetic

    public func adding(days: Int) -> Day { Day(ordinal: ordinal + days) }
    public var next: Day { adding(days: 1) }
    public var previous: Day { adding(days: -1) }

    /// Number of days from `self` to `other` (positive if `other` is later).
    public func distance(to other: Day) -> Int { other.ordinal - ordinal }

    /// The most recent day on or before `self` that falls on `weekday`.
    public func startOfWeek(firstWeekday: Weekday = .sunday) -> Day {
        let back = (weekday.rawValue - firstWeekday.rawValue + 7) % 7
        return adding(days: -back)
    }

    /// Midnight at the start of this day in `calendar`'s time zone.
    public func startDate(calendar: Calendar = .current) -> Date {
        let civil = Day.civilFromDays(ordinal)
        let components = DateComponents(year: civil.year, month: civil.month, day: civil.day)
        // `date(from:)` only fails for nonsensical components; ours are valid.
        return calendar.date(from: components)!
    }

    public static func today(calendar: Calendar = .current, now: Date = Date()) -> Day {
        Day(now, calendar: calendar)
    }

    public static func < (lhs: Day, rhs: Day) -> Bool { lhs.ordinal < rhs.ordinal }

    // MARK: Calendar algorithms

    static func isLeap(_ year: Int) -> Bool {
        (year % 4 == 0 && year % 100 != 0) || year % 400 == 0
    }

    static func daysIn(month: Int, year: Int) -> Int {
        switch month {
        case 2: return isLeap(year) ? 29 : 28
        case 4, 6, 9, 11: return 30
        default: return 31
        }
    }

    /// Hinnant's days_from_civil. Shifts the year to start in March so the
    /// leap day is the last day of the "year", which makes month lengths a
    /// simple linear formula.
    static func daysFromCivil(year: Int, month: Int, day: Int) -> Int {
        let y = month <= 2 ? year - 1 : year
        let era = (y >= 0 ? y : y - 399) / 400
        let yearOfEra = y - era * 400                                    // [0, 399]
        let shiftedMonth = month > 2 ? month - 3 : month + 9             // March = 0
        let dayOfYear = (153 * shiftedMonth + 2) / 5 + day - 1           // [0, 365]
        let dayOfEra = yearOfEra * 365 + yearOfEra / 4 - yearOfEra / 100 + dayOfYear
        return era * 146_097 + dayOfEra - 719_468
    }

    /// Hinnant's civil_from_days, the inverse of `daysFromCivil`.
    static func civilFromDays(_ ordinal: Int) -> (year: Int, month: Int, day: Int) {
        let z = ordinal + 719_468
        let era = (z >= 0 ? z : z - 146_096) / 146_097
        let dayOfEra = z - era * 146_097                                 // [0, 146096]
        let yearOfEra = (dayOfEra - dayOfEra / 1460 + dayOfEra / 36_524 - dayOfEra / 146_096) / 365
        let dayOfYear = dayOfEra - (365 * yearOfEra + yearOfEra / 4 - yearOfEra / 100)
        let mp = (5 * dayOfYear + 2) / 153                               // March = 0
        let day = dayOfYear - (153 * mp + 2) / 5 + 1
        let month = mp < 10 ? mp + 3 : mp - 9
        let year = yearOfEra + era * 400 + (month <= 2 ? 1 : 0)
        return (year, month, day)
    }
}

// MARK: - Text form

extension Day: CustomStringConvertible, LosslessStringConvertible {
    /// ISO-8601 calendar date, e.g. "2026-03-09".
    public var description: String {
        let c = Day.civilFromDays(ordinal)
        let y = String(repeating: "0", count: max(0, 4 - String(c.year).count)) + String(c.year)
        let m = c.month < 10 ? "0\(c.month)" : "\(c.month)"
        let d = c.day < 10 ? "0\(c.day)" : "\(c.day)"
        return "\(y)-\(m)-\(d)"
    }

    /// Parses "YYYY-MM-DD". Returns nil for anything malformed or impossible
    /// (e.g. "2025-02-29").
    public init?(_ text: String) {
        let parts = text.split(separator: "-", omittingEmptySubsequences: false)
        guard parts.count == 3,
              parts[0].count == 4, parts[1].count == 2, parts[2].count == 2,
              let y = Int(parts[0]), let m = Int(parts[1]), let d = Int(parts[2]),
              (1...12).contains(m), (1...Day.daysIn(month: m, year: y)).contains(d)
        else { return nil }
        self.init(year: y, month: m, day: d)
    }
}

// Encoded as the readable "YYYY-MM-DD" string so the JSON file is easy to
// inspect and stays valid if the ordinal epoch ever changed.
extension Day: Codable {
    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        let text = try container.decode(String.self)
        guard let day = Day(text) else {
            throw DecodingError.dataCorruptedError(
                in: container, debugDescription: "Invalid day: \(text)")
        }
        self = day
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        try container.encode(description)
    }
}

/// An inclusive, iterable range of days: `for day in DayRange(from: a, through: b)`.
public struct DayRange: Sequence, Sendable {
    public let lower: Day
    public let upper: Day

    public init(from lower: Day, through upper: Day) {
        self.lower = lower
        self.upper = upper
    }

    public var count: Int { max(0, lower.distance(to: upper) + 1) }

    public func makeIterator() -> AnyIterator<Day> {
        var current = lower
        return AnyIterator {
            guard current <= upper else { return nil }
            defer { current = current.next }
            return current
        }
    }
}

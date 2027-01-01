# Habit Tracker (iOS)

A SwiftUI habit tracker for iPhone with streaks, a GitHub-style history
heatmap, reminders and interactive Home Screen widgets that check habits off
without opening the app.

The project is split so the interesting logic is testable anywhere:

| Part | Where | Runs on |
|------|-------|---------|
| **HabitCore** — days, schedules, streaks, persistence, widget snapshot, reminder plan | `Sources/HabitCore` (Swift package) | macOS, Linux, iOS |
| **App** — SwiftUI screens and `AppModel` | `App/` | iOS 17+ |
| **Widget** — WidgetKit timeline provider and views | `Widget/` | iOS 17+ |
| **Shared** — App Group file location, `ToggleHabitIntent`, colours | `Shared/` | both iOS targets |

## Features

- Daily habits or habits on chosen weekdays ("Mon, Wed, Fri", "Weekdays")
- Current streak, best streak, 30-day completion rate and total check-ins
- Streak milestones (3, 7, 14, 30, 100… days) with a celebration banner
- 20-week heatmap; tap a past day to fix a forgotten check-in
- Per-habit reminder notifications, rescheduled whenever habits change
- Archive and restore habits, reorder, edit with validation
- Widgets: small (progress ring and best streak), medium and large (a tappable
  checklist), and a Lock Screen ring

## CS concepts

- **Calendar arithmetic without time zones.** Completions are stored as a
  `Day` (a civil date), not a `Date`. Day math runs on an integer ordinal
  using Howard Hinnant's `days_from_civil` / `civil_from_days` algorithms, so
  "yesterday" is always `ordinal - 1`, even on 23-hour DST days. A `Date` becomes
  a `Day` only once, at the UI edge, in the user's time zone.
- **Well-defined streak rules** (`StreakCalculator`). Unscheduled days are
  skipped, today is a grace day until midnight, and days before the start
  never count as misses. The rules are written down once and used by the app,
  the widget and the tests.
- **Set-based state.** A habit's history is a `Set<Day>`, so toggling and
  lookups take O(1); statistics are a single linear walk over days.
- **Transactional store.** `HabitStore` applies each change to a copy, saves
  it, and only then publishes it. A failed write leaves the UI and disk in
  agreement.
- **Inter-process sharing.** The app and the widget extension are separate
  processes. They share one JSON file in an App Group container, written
  atomically (temp file and rename) and versioned for future migrations.
- **Precomputed view models.** Widgets get a tiny time and memory budget, so
  `WidgetSnapshot` does the selection, ordering and streak work ahead of time and
  the widget views only lay it out.
- **Dependency inversion.** `HabitPersistence` is a protocol with file and
  in-memory implementations. `HabitStore` does not depend on Combine or
  SwiftUI, so it builds on Linux. `AppModel` adapts it to `ObservableObject`.

## Layout

```
Package.swift            HabitCore library + tests (SwiftPM)
project.yml              XcodeGen spec for the iOS app + widget extension
Sources/HabitCore/
  Day.swift              civil-date value type, ISO text/JSON form, DayRange
  Schedule.swift         Weekday, Schedule (daily / specific weekdays)
  Habit.swift            Habit model, ReminderTime, validation
  Streaks.swift          StreakCalculator, HabitStats, StreakMilestone
  HistoryGrid.swift      heatmap + week-strip layout (DayState per cell)
  Persistence.swift      HabitPersistence, JSON file + in-memory stores
  HabitStore.swift       transactional CRUD, toggle, reorder, today list
  WidgetSnapshot.swift   precomputed widget data + midnight refresh policy
  ReminderPlan.swift     reminder -> UNCalendarNotificationTrigger components
Tests/HabitCoreTests/    XCTest suites (Day, Streak, HabitStore, Model)
App/                     SwiftUI app: TodayView, HabitDetailView, editor, heatmap
Widget/                  WidgetKit provider, small/medium/large/lock-screen views
Shared/                  App Group container, ToggleHabitIntent, Color(hex:)
```

## Build, run, test

**Core library and tests** (Swift 5.9+, macOS or Linux):

```sh
swift build
swift test          # or: make test
```

**iOS app and widget** (macOS, Xcode 15+, [XcodeGen](https://github.com/yonaskolb/XcodeGen)):

```sh
brew install xcodegen
make xcode          # runs `xcodegen generate` and opens HabitTracker.xcodeproj
```

Select the *HabitTracker* scheme and an iOS 17 simulator, then run. To run it on
a device, set your team in `project.yml` and change `group.com.example.habittracker`
(in `project.yml` and `Shared/SharedContainer.swift`) to an App Group you own.
Otherwise the widget can't read the app's data.

> **Test status.** This project was written in a Linux cloud environment
> with no Swift toolchain: swift.org downloads and Docker Hub were both
> blocked, and SwiftUI/WidgetKit are Apple-only anyway. The XCTest suites
> (about 50 cases) have **not been run**. The calendar algorithm and the test
> fixtures were cross-checked separately: a Python port of `Day`'s
> arithmetic, with Swift's truncating division, matched Python's `datetime`
> for every day from 1800 to 2200, and so did the weekday formula. Run
> `swift test` on a Mac or on a Linux machine with Swift installed to confirm.

## Example

The habit file the app and widget share (`habits.json` in the App Group):

```json
{
  "habits" : [
    {
      "colorHex" : "#5856D6",
      "completions" : [ "2026-12-29", "2026-12-30", "2026-12-31" ],
      "emoji" : "📚",
      "id" : "6B1F0C9E-2C7A-4C55-9B59-0E4E8F3D1A21",
      "isArchived" : false,
      "name" : "Read 20 pages",
      "reminder" : { "hour" : 21, "minute" : 0 },
      "schedule" : { "daily" : { } },
      "startDay" : "2026-12-01"
    }
  ],
  "version" : 1
}
```

Using the core from code:

```swift
import HabitCore

let store = try HabitStore(persistence: JSONFilePersistence(url: fileURL))
let today = Day.today()
try store.add(Habit(name: "Gym", emoji: "🏋️", schedule: .on([.monday, .wednesday, .friday]),
                    startDay: today))
let gym = store.habits.last!
try store.toggle(id: gym.id, on: today, today: today)

let stats = StreakCalculator.stats(for: store.habit(id: gym.id)!, today: today)
print(stats.currentStreak, stats.longestStreak, stats.completionRate)
```

Streak examples (from `StreakTests`; today is Thursday 2026-12-31):

| Schedule | Done on | Current streak |
|----------|---------|----------------|
| daily | today, −1, −2, −3 | 4 |
| daily | −1, −2, −3 (today still open) | 3 |
| daily | today, −2, −3, −4 (missed yesterday) | 1 |
| weekdays | Thu, Wed, Tue, Mon, Fri, Thu (weekend skipped) | 6 |
| Mon/Wed/Fri | last five scheduled days (today is Thu, not scheduled) | 5 |

## Possible extensions

- "N times per week" goals, with streaks counted in weeks
- iCloud sync with CloudKit, resolving conflicts per day
- An App Intents shortcut ("Log my run") and a Siri phrase
- Widget configuration (`AppIntentConfiguration`) to pin one habit
- Charts (Swift Charts) of weekly completion over time
- Export and import as CSV
- Localization, including Monday-first weeks from `Calendar.firstWeekday`

# Expense Tracker (Android) — Kotlin + Jetpack Compose + Room

An offline-first Android app for logging everyday spending. You can sort expenses into
categories, set monthly budgets per category, and see where the money went on a
hand-drawn donut chart and a 6-month bar chart. All data stays on the device in a Room
(SQLite) database. You can back it up to CSV and restore it from CSV.

```
┌──────────── app (Android) ────────────┐      ┌──────────── core (pure Kotlin/JVM) ───────────┐
│ Compose screens ──> ViewModels (MVVM) │ ───> │ ExpenseTracker (use cases / business rules)    │
│   ExpenseList · AddExpense · Charts   │      │   ├─ ExpenseValidator   (form validation)      │
│   Categories                          │      │   ├─ SpendingAnalytics  (pie / bars / budgets) │
│ Room: Entities · DAOs · AppDatabase   │ <─── │   ├─ CsvCodec           (RFC 4180 backup)      │
│   RoomExpenseRepository (adapter)     │impl. │   └─ ExpenseRepository / CategoryRepository    │
└───────────────────────────────────────┘      └────────────────────────────────────────────────┘
```

## Features

- **Expense list**: grouped by day under sticky headers, with a running total, search by
  note or category, category filter chips, delete with **Undo** in a snackbar, and an empty state.
- **Add / edit form**: decimal keypad, category chips, a Material 3 date picker that blocks
  future dates, a note with a character counter, and an error shown under each field.
- **Insights**: a month switcher; stats for expense count, average per day, and change versus
  last month; an animated **Canvas donut chart** with a legend; a **6-month bar chart**; and
  budget progress bars that turn green, amber or red.
- **Categories & budgets**: 8 starter categories, custom categories (name and emoji), and an
  optional monthly budget for each category.
- **Room DB**: indexed `date` and `category_id` columns, a foreign key with `RESTRICT`,
  observable `Flow` queries, seeding on first launch, and an exported schema.
- **CSV export/import** (in `core`): an RFC 4180 round trip. Bad rows are reported by line
  number and the rest still import.

## Key CS concepts

| Concept | Where |
| --- | --- |
| **Layered / clean architecture**: the domain rules live in a module with no Android dependency | `core/` vs `app/` |
| **Repository + Adapter patterns**: Room sits behind an interface, and in-memory fakes are used for tests | `core/repository`, `app/data/RoomRepositories.kt` |
| **MVVM + unidirectional data flow**: DB → `Flow` → `StateFlow<UiState>` → Compose, and user actions go back to the ViewModel | `ui/*/…ViewModel.kt` |
| **Reactive streams**: `combine` and `flatMapLatest` (cancels a stale query when the filter changes), `stateIn(WhileSubscribed)` | `ExpenseListViewModel`, `ChartsViewModel` |
| **Exact money arithmetic**: amounts are `Long` cents in a zero-cost `value class`, with overflow checks | `Money.kt` |
| **Largest-remainder (Hamilton) apportionment**: whole-number pie percentages always add up to exactly 100 | `SpendingAnalytics.largestRemainder` |
| **Hash-based aggregation (group-by)**: O(n) totals by category, day and month, with gaps filled | `SpendingAnalytics` |
| **Finite-state-machine parser**: a CSV parser that handles quotes, escaped quotes and newlines inside fields | `CsvCodec.parse` |
| **Relational modelling**: foreign keys, indices, `BETWEEN` range queries, SQL `GROUP BY`, type converters | `data/local/` |
| **Concurrency-safe state**: immutable snapshots plus compare-and-set (`MutableStateFlow.update`) | `InMemoryRepositories.kt` |
| **Sealed types for results**: the compiler checks that `Valid` / `Invalid` are both handled | `ExpenseValidator.kt` |
| **Immediate-mode drawing**: arcs and bars drawn on `Canvas` with an animated sweep | `ui/charts/Charts.kt` |

## Project layout

```
125-expense-tracker-android/
├── settings.gradle.kts · build.gradle.kts · gradle/libs.versions.toml   (version catalog)
├── core/                       pure Kotlin — runs anywhere with a JDK
│   └── src/main/kotlin/dev/omar/expenses/core/
│       ├── model/        Money, Category, Expense, ExpenseFilter
│       ├── validation/   ExpenseDraft → ValidationResult
│       ├── analytics/    slices, monthly totals, daily cumulative, budgets, MonthSummary
│       ├── export/       CsvCodec
│       ├── repository/   interfaces + in-memory implementations
│       └── ExpenseTracker.kt
├── app/                        Android application
│   └── src/main/kotlin/dev/omar/expenses/
│       ├── data/local/   Room entities, DAOs, AppDatabase, converters
│       ├── data/         Room-backed repositories
│       ├── ui/           expenses · add · charts · budgets · navigation · theme
│       ├── ExpenseApp.kt (manual DI container) · MainActivity.kt
│   ├── src/test/         ViewModel JVM tests (kotlinx-coroutines-test)
│   └── src/androidTest/  Room instrumented tests (real SQLite)
└── scripts/test-core-offline.sh
```

## Build, run, test

Requirements: JDK 17+, plus the Android SDK (API 35) for the app module. Android Studio
Ladybug or newer opens the folder directly.

```bash
./gradlew :core:test                 # domain tests (fast, no emulator)
./gradlew :app:testDebugUnitTest     # ViewModel tests on the JVM
./gradlew :app:connectedAndroidTest  # Room tests on a device/emulator
./gradlew :app:installDebug          # build and install on a connected device
```

**No network, or no Android SDK?** The `core` tests can still run.
`scripts/test-core-offline.sh` (or `make test-offline`) compiles `core` and its tests with
the Kotlin compiler, stdlib, coroutines and JUnit jars that ship inside any Gradle
distribution, then runs them with JUnit:

```
$ make test-offline
==> Compiling core/src/main
==> Compiling core/src/test
==> Running: dev.omar.expenses.core.AnalyticsTest dev.omar.expenses.core.CsvCodecTest dev.omar.expenses.core.ExpenseTrackerTest dev.omar.expenses.core.MoneyTest
JUnit version 4.13.2
...........................
Time: 0.214

OK (27 tests)
```

> **Test status:** the 27 `core` tests were run and pass, using the offline script above.
> The `app` module (Compose UI, Room, the ViewModel tests and the instrumented tests) was
> written but **not compiled or run** in the environment where it was built, because that
> environment had no Android SDK and no access to Google Maven or Maven Central. Build it
> in Android Studio or with `./gradlew` on a machine that has the SDK.

## Example usage

```kotlin
val tracker = ExpenseTracker(InMemoryExpenseRepository(), InMemoryCategoryRepository(DefaultCategories.all))
val food = tracker.observeCategories().first().first { it.name == "Food" }

tracker.setBudget(food.id, Money.ofMajor(300))
tracker.save(ExpenseDraft("12.50", food.id, LocalDate.now(), "Lunch"))
tracker.save(ExpenseDraft("1.999", food.id, LocalDate.now()))
// -> Invalid({AMOUNT=Use a number with up to 2 decimals})

val summary = tracker.observeMonthSummary(YearMonth.now()).first()
summary.slices.map { "${it.category?.name} ${it.percent}%" }   // [Food 100%]
summary.budgets.first().remaining.format()                     // "$287.50"

println(tracker.exportCsv())
// date,amount,category,note
// 2026-12-21,12.50,Food,Lunch
```

## Possible extensions

- Recurring expenses (rent, subscriptions), scheduled with WorkManager.
- Multiple currencies, with exchange rates stored per expense.
- Wire CSV export/import to the Storage Access Framework (`CreateDocument` / `OpenDocument`).
- A home-screen widget (Glance) that shows this month's spending.
- Room migrations plus `MigrationTestHelper` tests once the schema moves to version 2.
- Screenshot tests (Paparazzi/Roborazzi) for the charts.
- A Kotlin Multiplatform `core` shared with a desktop or iOS client.

import XCTest
@testable import HabitCore

final class HabitStoreTests: XCTestCase {
    let today = Day(year: 2026, month: 12, day: 31)

    private struct DiskFull: Error {}

    private func makeStore(_ habits: [Habit] = []) throws -> (HabitStore, InMemoryPersistence) {
        let persistence = InMemoryPersistence(habits)
        return (try HabitStore(persistence: persistence), persistence)
    }

    func testAddTrimsNameAndSaves() throws {
        let (store, disk) = try makeStore()
        try store.add(Habit(name: "  Meditate  ", startDay: today))
        XCTAssertEqual(store.habits.map(\.name), ["Meditate"])
        XCTAssertEqual(disk.saved.map(\.name), ["Meditate"])
        XCTAssertEqual(disk.saveCount, 1)
    }

    func testAddRejectsInvalidHabit() throws {
        let (store, disk) = try makeStore()
        let bad = Habit(name: "   ", colorHex: "green", schedule: .on([]), startDay: today)
        XCTAssertThrowsError(try store.add(bad)) { error in
            XCTAssertEqual(error as? HabitStoreError,
                           .invalid([.emptyName, .noScheduledDays, .invalidColor("green")]))
        }
        XCTAssertTrue(store.habits.isEmpty)
        XCTAssertEqual(disk.saveCount, 0)
    }

    func testToggleRoundTripAndNotifies() throws {
        let h = Habit(name: "Run", startDay: today)
        let (store, _) = try makeStore([h])
        var notifications = 0
        store.onChange = { _ in notifications += 1 }

        XCTAssertTrue(try store.toggle(id: h.id, on: today, today: today))
        XCTAssertTrue(store.habit(id: h.id)!.isCompleted(on: today))
        XCTAssertFalse(try store.toggle(id: h.id, on: today, today: today))
        XCTAssertFalse(store.habit(id: h.id)!.isCompleted(on: today))
        XCTAssertEqual(notifications, 2)
    }

    func testCannotCheckOffTheFuture() throws {
        let h = Habit(name: "Run", startDay: today)
        let (store, _) = try makeStore([h])
        XCTAssertFalse(try store.toggle(id: h.id, on: today.next, today: today))
        XCTAssertTrue(store.habit(id: h.id)!.completions.isEmpty)
    }

    func testFailedSaveLeavesStoreUnchanged() throws {
        let h = Habit(name: "Run", startDay: today)
        let (store, disk) = try makeStore([h])
        disk.failNextSave = DiskFull()
        XCTAssertThrowsError(try store.toggle(id: h.id, on: today, today: today))
        XCTAssertFalse(store.habit(id: h.id)!.isCompleted(on: today))
        // And the next save works again.
        XCTAssertTrue(try store.toggle(id: h.id, on: today, today: today))
    }

    func testUnknownIDThrows() throws {
        let (store, _) = try makeStore()
        let id = UUID()
        XCTAssertThrowsError(try store.delete(id: id)) { error in
            XCTAssertEqual(error as? HabitStoreError, .notFound(id))
        }
    }

    func testArchiveHidesFromTodayAndProgress() throws {
        let a = Habit(name: "A", startDay: today)
        let b = Habit(name: "B", startDay: today)
        let (store, _) = try makeStore([a, b])
        try store.setArchived(true, id: a.id)
        XCTAssertEqual(store.activeHabits.map(\.name), ["B"])
        XCTAssertEqual(store.archivedHabits.map(\.name), ["A"])
        XCTAssertEqual(store.todayList(today: today).map(\.name), ["B"])
        XCTAssertEqual(store.progress(today: today).total, 1)
    }

    func testTodayListPutsUnfinishedFirstAndSkipsOffDays() throws {
        let done = Habit(name: "Done", startDay: today, completions: [today])
        let todo1 = Habit(name: "Todo1", startDay: today)
        let weekendOnly = Habit(name: "Weekend", schedule: .on(Weekday.weekend), startDay: today)
        let todo2 = Habit(name: "Todo2", startDay: today)
        let (store, _) = try makeStore([done, todo1, weekendOnly, todo2])
        XCTAssertEqual(store.todayList(today: today).map(\.name), ["Todo1", "Todo2", "Done"])
        let progress = store.progress(today: today)
        XCTAssertEqual(progress.done, 1)
        XCTAssertEqual(progress.total, 3)
    }

    func testUpdateAndDelete() throws {
        var h = Habit(name: "Old", startDay: today)
        let (store, _) = try makeStore([h])
        h.name = "New"
        h.schedule = .on([.monday])
        try store.update(h)
        XCTAssertEqual(store.habit(id: h.id)?.name, "New")
        XCTAssertEqual(store.habit(id: h.id)?.schedule, .on([.monday]))
        try store.delete(id: h.id)
        XCTAssertNil(store.habit(id: h.id))
    }

    func testMoveMatchesSwiftUISemantics() {
        let items = ["a", "b", "c", "d", "e"]
        // Drag "b" to the end.
        XCTAssertEqual(HabitStore.moving(items, fromOffsets: [1], toOffset: 5), ["a", "c", "d", "e", "b"])
        // Drag "d" to the front.
        XCTAssertEqual(HabitStore.moving(items, fromOffsets: [3], toOffset: 0), ["d", "a", "b", "c", "e"])
        // Drag "a" and "c" to sit before "e".
        XCTAssertEqual(HabitStore.moving(items, fromOffsets: [0, 2], toOffset: 4), ["b", "d", "a", "c", "e"])
        // Dropping an item onto its own slot is a no-op.
        XCTAssertEqual(HabitStore.moving(items, fromOffsets: [2], toOffset: 2), items)
        XCTAssertEqual(HabitStore.moving(items, fromOffsets: [2], toOffset: 3), items)
    }

    func testJSONFilePersistenceRoundTrip() throws {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("habit-tests-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        let url = dir.appendingPathComponent("nested/habits.json")
        let disk = JSONFilePersistence(url: url)

        XCTAssertEqual(try disk.load(), [], "missing file means a fresh install")

        let habits = [
            Habit(name: "Read", emoji: "📚", schedule: .on([.monday, .friday]), startDay: today,
                  completions: [today, today.previous], reminder: ReminderTime(hour: 7, minute: 5)),
            Habit(name: "Walk", startDay: today, isArchived: true),
        ]
        try disk.save(habits)
        XCTAssertEqual(try disk.load(), habits)

        let text = try String(contentsOf: url, encoding: .utf8)
        XCTAssertTrue(text.contains("\"2026-12-31\""), "days are stored as readable dates")
        XCTAssertTrue(text.contains("\"version\""), "file carries a format version")
    }

    func testRejectsFilesFromTheFuture() throws {
        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("habits-v99-\(UUID().uuidString).json")
        defer { try? FileManager.default.removeItem(at: url) }
        try Data(#"{"version": 99, "habits": []}"#.utf8).write(to: url)
        XCTAssertThrowsError(try JSONFilePersistence(url: url).load()) { error in
            XCTAssertEqual(error as? PersistenceError, .unsupportedVersion(99))
        }
    }

    func testReloadPicksUpExternalChanges() throws {
        // Simulates the widget's toggle intent writing the shared file.
        let h = Habit(name: "Run", startDay: today)
        let disk = InMemoryPersistence([h])
        let store = try HabitStore(persistence: disk)
        var changed = h
        changed.toggle(on: today, today: today)
        try disk.save([changed])
        try store.reload()
        XCTAssertTrue(store.habit(id: h.id)!.isCompleted(on: today))
    }
}

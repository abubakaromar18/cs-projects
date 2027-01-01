import Foundation

public enum HabitStoreError: Error, Equatable {
    case notFound(UUID)
    case invalid([HabitValidationError])
}

/// The single source of truth for the habit list.
///
/// Every mutation is transactional: it is applied to a copy, the copy is
/// saved, and only then does it replace `habits`. If saving fails, the store
/// is unchanged and the error propagates, so the UI never shows a state that
/// is not on disk (and therefore not in the widget).
///
/// The store is deliberately not an `ObservableObject`: Combine is not
/// available on Linux, where this package is tested. The app wraps it in
/// `AppModel` and uses `onChange` to publish updates and reload widgets.
public final class HabitStore {
    public private(set) var habits: [Habit]
    private let persistence: HabitPersistence

    /// Called after every successful change, with the new list.
    public var onChange: (([Habit]) -> Void)?

    public init(persistence: HabitPersistence) throws {
        self.persistence = persistence
        self.habits = try persistence.load()
    }

    // MARK: Queries

    public var activeHabits: [Habit] { habits.filter { !$0.isArchived } }
    public var archivedHabits: [Habit] { habits.filter(\.isArchived) }

    public func habit(id: UUID) -> Habit? { habits.first { $0.id == id } }

    /// Active habits scheduled today, not-done first, keeping the user's order
    /// within each group (a stable partition).
    public func todayList(today: Day) -> [Habit] {
        let due = activeHabits.filter { $0.isScheduled(on: today) }
        return due.filter { !$0.isCompleted(on: today) } + due.filter { $0.isCompleted(on: today) }
    }

    /// (done, scheduled) for today's active habits — drives the progress ring.
    public func progress(today: Day) -> (done: Int, total: Int) {
        let due = activeHabits.filter { $0.isScheduled(on: today) }
        return (due.filter { $0.isCompleted(on: today) }.count, due.count)
    }

    // MARK: Mutations

    public func add(_ habit: Habit) throws {
        let problems = habit.validate()
        guard problems.isEmpty else { throw HabitStoreError.invalid(problems) }
        var habit = habit
        habit.name = habit.name.trimmingCharacters(in: .whitespacesAndNewlines)
        try commit(habits + [habit])
    }

    public func update(_ habit: Habit) throws {
        let problems = habit.validate()
        guard problems.isEmpty else { throw HabitStoreError.invalid(problems) }
        let index = try indexOf(habit.id)
        var copy = habits
        copy[index] = habit
        copy[index].name = habit.name.trimmingCharacters(in: .whitespacesAndNewlines)
        try commit(copy)
    }

    public func delete(id: UUID) throws {
        let index = try indexOf(id)
        var copy = habits
        copy.remove(at: index)
        try commit(copy)
    }

    public func setArchived(_ archived: Bool, id: UUID) throws {
        let index = try indexOf(id)
        var copy = habits
        copy[index].isArchived = archived
        try commit(copy)
    }

    /// Checks off or un-checks `day`. Returns the new state.
    @discardableResult
    public func toggle(id: UUID, on day: Day, today: Day) throws -> Bool {
        let index = try indexOf(id)
        var copy = habits
        let state = copy[index].toggle(on: day, today: today)
        try commit(copy)
        return state
    }

    /// Moves the habits at `source` so they sit before `destination`, with the
    /// same semantics as SwiftUI's `onMove` (which is not available here).
    public func move(fromOffsets source: IndexSet, toOffset destination: Int) throws {
        try commit(HabitStore.moving(habits, fromOffsets: source, toOffset: destination))
    }

    /// Reloads from disk, e.g. after the widget's toggle intent changed the file.
    public func reload() throws {
        habits = try persistence.load()
        onChange?(habits)
    }

    // MARK: Helpers

    static func moving<T>(_ items: [T], fromOffsets source: IndexSet, toOffset destination: Int) -> [T] {
        let moved = source.map { items[$0] }
        var remaining: [T] = []
        var insertAt = destination
        for (index, item) in items.enumerated() {
            if source.contains(index) {
                if index < destination { insertAt -= 1 }
            } else {
                remaining.append(item)
            }
        }
        remaining.insert(contentsOf: moved, at: insertAt)
        return remaining
    }

    private func indexOf(_ id: UUID) throws -> Int {
        guard let index = habits.firstIndex(where: { $0.id == id }) else {
            throw HabitStoreError.notFound(id)
        }
        return index
    }

    private func commit(_ newHabits: [Habit]) throws {
        try persistence.save(newHabits)
        habits = newHabits
        onChange?(habits)
    }
}

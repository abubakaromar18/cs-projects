import Foundation
import HabitCore
import SwiftUI
import WidgetKit

/// Bridges the platform-neutral `HabitStore` to SwiftUI.
///
/// Views read `habits` and call intent-style methods; every successful change
/// republishes, refreshes widgets and reschedules reminders. Errors surface as
/// `errorMessage`, which `TodayView` shows in an alert.
@MainActor
final class AppModel: ObservableObject {
    @Published private(set) var habits: [Habit] = []
    @Published private(set) var today: Day = .today()
    @Published var errorMessage: String?
    /// Set when a check-in lands exactly on a milestone, for a celebration.
    @Published var celebration: (emoji: String, days: Int)?

    private let store: HabitStore

    init(store: HabitStore) {
        self.store = store
        self.habits = store.habits
        store.onChange = { [weak self] habits in
            Task { @MainActor in self?.didChange(habits) }
        }
    }

    static func live() -> AppModel {
        do {
            return AppModel(store: try HabitStore(persistence: SharedContainer.makePersistence()))
        } catch {
            // A corrupt file should not brick the app: start empty in memory
            // and tell the user. Their file is left untouched on disk.
            let model = AppModel(store: try! HabitStore(persistence: InMemoryPersistence()))
            model.errorMessage = "Couldn't read your habits: \(error.localizedDescription)"
            return model
        }
    }

    static func preview() -> AppModel {
        let today = Day.today()
        let habits = [
            Habit(name: "Read 20 pages", emoji: "📚", colorHex: "#5856D6", startDay: today.adding(days: -40),
                  completions: Set((1...12).map { today.adding(days: -$0) })),
            Habit(name: "Gym", emoji: "🏋️", colorHex: "#FF3B30", schedule: .on([.monday, .wednesday, .friday]),
                  startDay: today.adding(days: -20)),
            Habit(name: "Drink water", emoji: "💧", colorHex: "#32ADE6", startDay: today, completions: [today]),
        ]
        return AppModel(store: try! HabitStore(persistence: InMemoryPersistence(habits)))
    }

    // MARK: Derived data

    var todayList: [Habit] { store.todayList(today: today) }
    var progress: (done: Int, total: Int) { store.progress(today: today) }
    var otherHabits: [Habit] { store.activeHabits.filter { !$0.isScheduled(on: today) } }
    var archivedHabits: [Habit] { store.archivedHabits }

    func stats(for habit: Habit) -> HabitStats { StreakCalculator.stats(for: habit, today: today) }

    // MARK: Actions

    func toggle(_ habit: Habit, on day: Day? = nil) {
        let day = day ?? today
        perform {
            let done = try store.toggle(id: habit.id, on: day, today: today)
            if done, day == today,
               let updated = store.habit(id: habit.id),
               let milestone = StreakMilestone.reached(StreakCalculator.currentStreak(for: updated, today: today)) {
                celebration = (emoji: updated.emoji, days: milestone)
            }
        }
    }

    func save(_ habit: Habit) {
        perform {
            if store.habit(id: habit.id) == nil { try store.add(habit) } else { try store.update(habit) }
        }
    }

    func delete(_ habit: Habit) { perform { try store.delete(id: habit.id) } }
    func setArchived(_ archived: Bool, _ habit: Habit) { perform { try store.setArchived(archived, id: habit.id) } }
    func move(from source: IndexSet, to destination: Int) { perform { try store.move(fromOffsets: source, toOffset: destination) } }

    func reload() {
        today = .today()
        perform { try store.reload() }
    }

    // MARK: Plumbing

    private func perform(_ action: () throws -> Void) {
        do {
            try action()
        } catch let HabitStoreError.invalid(problems) {
            errorMessage = problems.map(\.description).joined(separator: "\n")
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func didChange(_ habits: [Habit]) {
        self.habits = habits
        WidgetCenter.shared.reloadAllTimelines()
        NotificationScheduler.reschedule(habits)
    }
}

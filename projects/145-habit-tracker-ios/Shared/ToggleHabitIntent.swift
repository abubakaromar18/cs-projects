import AppIntents
import HabitCore
import WidgetKit

/// Checks a habit off (or back on) straight from the widget, without opening
/// the app. Compiled into both targets: the widget's `Button(intent:)` needs
/// the type, and iOS runs `perform()` in the widget extension's process.
struct ToggleHabitIntent: AppIntent {
    static var title: LocalizedStringResource = "Toggle Habit"
    static var description = IntentDescription("Marks a habit as done or not done for today.")

    @Parameter(title: "Habit ID")
    var habitID: String

    init() {}

    init(habitID: UUID) {
        self.habitID = habitID.uuidString
    }

    func perform() async throws -> some IntentResult {
        guard let id = UUID(uuidString: habitID) else { return .result() }
        let store = try HabitStore(persistence: SharedContainer.makePersistence())
        let today = Day.today()
        try store.toggle(id: id, on: today, today: today)
        // The app re-reads the file when it returns to the foreground
        // (`AppModel.reload()`). The system reloads the tapped widget after an
        // intent; reload all kinds so the small and medium widgets agree.
        WidgetCenter.shared.reloadAllTimelines()
        return .result()
    }
}

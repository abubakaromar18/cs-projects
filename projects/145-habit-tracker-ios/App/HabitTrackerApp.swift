import SwiftUI

@main
struct HabitTrackerApp: App {
    @StateObject private var model = AppModel.live()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            TodayView()
                .environmentObject(model)
                .task { await NotificationScheduler.requestAuthorization() }
        }
        .onChange(of: scenePhase) { _, phase in
            // The widget may have toggled habits while we were in the background,
            // and "today" may have changed at midnight.
            if phase == .active { model.reload() }
        }
    }
}

import Foundation
import HabitCore
import UserNotifications

/// Keeps pending local notifications in sync with habit reminders.
enum NotificationScheduler {
    static func requestAuthorization() async {
        _ = try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound, .badge])
    }

    /// Replaces all pending reminders with the current set. The app schedules
    /// nothing else, so clearing everything also drops reminders of habits
    /// that were deleted. Identifiers are stable (see `ReminderPlan`), so
    /// calling this repeatedly is idempotent.
    static func reschedule(_ habits: [Habit]) {
        let center = UNUserNotificationCenter.current()
        center.removeAllPendingNotificationRequests()

        for habit in habits {
            for trigger in ReminderPlan.triggers(for: habit) {
                let content = UNMutableNotificationContent()
                content.title = "\(habit.emoji) \(habit.name)"
                content.body = "Keep your streak going."
                content.sound = .default
                let request = UNNotificationRequest(
                    identifier: trigger.identifier,
                    content: content,
                    trigger: UNCalendarNotificationTrigger(dateMatching: trigger.components, repeats: true))
                center.add(request)
            }
        }
    }
}

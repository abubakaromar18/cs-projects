import HabitCore
import SwiftUI

/// One habit: emoji, name, streak, this week's strip and a big check button.
struct HabitRow: View {
    let habit: Habit
    let today: Day
    let stats: HabitStats
    let onToggle: () -> Void

    private var color: Color { Color(hex: habit.colorHex) }
    private var doneToday: Bool { habit.isCompleted(on: today) }

    var body: some View {
        HStack(spacing: 12) {
            Text(habit.emoji).font(.largeTitle)

            VStack(alignment: .leading, spacing: 6) {
                Text(habit.name).font(.headline)
                HStack(spacing: 4) {
                    Image(systemName: "flame.fill").foregroundStyle(stats.currentStreak > 0 ? .orange : .secondary)
                    Text("\(stats.currentStreak) day\(stats.currentStreak == 1 ? "" : "s")")
                        .font(.subheadline.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
                WeekStripView(strip: WeekStrip(habit: habit, today: today), color: color)
            }

            Spacer()

            Button(action: onToggle) {
                Image(systemName: doneToday ? "checkmark.circle.fill" : "circle")
                    .font(.system(size: 34))
                    .foregroundStyle(doneToday ? color : .secondary)
                    .contentTransition(.symbolEffect(.replace))
            }
            .buttonStyle(.plain)
            .sensoryFeedback(.success, trigger: doneToday) { _, new in new }
            .accessibilityLabel(doneToday ? "Mark \(habit.name) not done" : "Mark \(habit.name) done")
        }
        .padding(.vertical, 4)
    }
}

/// Seven small dots, Monday to Sunday.
struct WeekStripView: View {
    let strip: WeekStrip
    let color: Color

    var body: some View {
        HStack(spacing: 4) {
            ForEach(strip.cells, id: \.day) { cell in
                VStack(spacing: 2) {
                    Text(cell.day.weekday.initial).font(.system(size: 9)).foregroundStyle(.secondary)
                    Circle()
                        .fill(DayStateStyle.fill(cell.state, color: color))
                        .frame(width: 10, height: 10)
                }
            }
        }
        .accessibilityHidden(true)
    }
}

/// One colour mapping for `DayState`, shared by the strip and the heatmap.
enum DayStateStyle {
    static func fill(_ state: DayState, color: Color) -> Color {
        switch state {
        case .done: return color
        case .bonus: return color.opacity(0.55)
        case .missed: return Color.red.opacity(0.35)
        case .pending: return color.opacity(0.2)
        case .off, .beforeStart: return Color.secondary.opacity(0.15)
        case .future: return Color.secondary.opacity(0.05)
        }
    }
}

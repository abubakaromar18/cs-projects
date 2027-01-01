import HabitCore
import SwiftUI

/// Stats and a 20-week heatmap for one habit. Tapping a past day toggles it,
/// so a forgotten check-in can be fixed.
struct HabitDetailView: View {
    @EnvironmentObject private var model: AppModel
    let habitID: UUID
    @State private var editing = false

    private var habit: Habit? { model.habits.first { $0.id == habitID } }

    var body: some View {
        if let habit {
            let stats = model.stats(for: habit)
            ScrollView {
                VStack(alignment: .leading, spacing: 24) {
                    HStack {
                        Text(habit.emoji).font(.system(size: 56))
                        VStack(alignment: .leading) {
                            Text(habit.name).font(.title.bold())
                            Text(habit.schedule.summary).foregroundStyle(.secondary)
                            if let reminder = habit.reminder {
                                Label(reminder.label, systemImage: "bell").font(.caption).foregroundStyle(.secondary)
                            }
                        }
                    }

                    Grid(horizontalSpacing: 12, verticalSpacing: 12) {
                        GridRow {
                            StatTile(title: "Current", value: "\(stats.currentStreak)", unit: "days")
                            StatTile(title: "Best", value: "\(stats.longestStreak)", unit: "days")
                        }
                        GridRow {
                            StatTile(title: "Last 30 days", value: stats.completionRate.formatted(.percent.precision(.fractionLength(0))), unit: "")
                            StatTile(title: "Total", value: "\(stats.totalCompletions)", unit: "check-ins")
                        }
                    }

                    if let next = StreakMilestone.next(after: stats.currentStreak) {
                        Text("\(next - stats.currentStreak) more to reach a \(next)-day streak")
                            .font(.callout).foregroundStyle(.secondary)
                    }

                    VStack(alignment: .leading, spacing: 8) {
                        Text("History").font(.headline)
                        HistoryGridView(grid: HistoryGrid(habit: habit, today: model.today, weekCount: 20),
                                        color: Color(hex: habit.colorHex)) { day in
                            model.toggle(habit, on: day)
                        }
                    }
                }
                .padding()
            }
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { Button("Edit") { editing = true } }
            .sheet(isPresented: $editing) { HabitEditorView(habit: habit) }
        } else {
            ContentUnavailableView("Habit deleted", systemImage: "trash")
        }
    }
}

struct StatTile: View {
    let title: String
    let value: String
    let unit: String

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text(value).font(.title.bold().monospacedDigit())
                Text(unit).font(.caption).foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding()
        .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 12))
        .accessibilityElement(children: .combine)
    }
}

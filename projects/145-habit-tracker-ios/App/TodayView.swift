import HabitCore
import SwiftUI

/// The main screen: a progress ring, today's habits, and everything else.
struct TodayView: View {
    @EnvironmentObject private var model: AppModel
    @State private var editing: Habit?
    @State private var showingNew = false

    var body: some View {
        NavigationStack {
            List {
                Section {
                    ProgressHeader(done: model.progress.done, total: model.progress.total)
                        .listRowBackground(Color.clear)
                }

                Section("Today") {
                    if model.todayList.isEmpty {
                        ContentUnavailableView("Nothing due today", systemImage: "sun.max",
                                               description: Text("Tap + to add a habit."))
                    }
                    ForEach(model.todayList) { habit in
                        NavigationLink(value: habit.id) {
                            HabitRow(habit: habit, today: model.today, stats: model.stats(for: habit)) {
                                model.toggle(habit)
                            }
                        }
                        .swipeActions {
                            Button("Edit") { editing = habit }.tint(.blue)
                            Button("Archive") { model.setArchived(true, habit) }.tint(.gray)
                        }
                    }
                }

                if !model.otherHabits.isEmpty {
                    Section("Not today") {
                        ForEach(model.otherHabits) { habit in
                            NavigationLink(value: habit.id) {
                                HabitRow(habit: habit, today: model.today, stats: model.stats(for: habit)) {
                                    model.toggle(habit)
                                }
                            }
                        }
                    }
                }

                if !model.archivedHabits.isEmpty {
                    Section("Archived") {
                        ForEach(model.archivedHabits) { habit in
                            Label("\(habit.emoji) \(habit.name)", systemImage: "archivebox")
                                .foregroundStyle(.secondary)
                                .swipeActions {
                                    Button("Restore") { model.setArchived(false, habit) }.tint(.green)
                                    Button("Delete", role: .destructive) { model.delete(habit) }
                                }
                        }
                    }
                }
            }
            .navigationTitle("Habits")
            .navigationDestination(for: UUID.self) { id in
                HabitDetailView(habitID: id)
            }
            .toolbar {
                Button { showingNew = true } label: { Image(systemName: "plus") }
                    .accessibilityLabel("New habit")
            }
            .sheet(isPresented: $showingNew) {
                HabitEditorView(habit: Habit(name: "", startDay: model.today))
            }
            .sheet(item: $editing) { habit in
                HabitEditorView(habit: habit)
            }
            .alert("Something went wrong", isPresented: .constant(model.errorMessage != nil)) {
                Button("OK") { model.errorMessage = nil }
            } message: {
                Text(model.errorMessage ?? "")
            }
            .overlay(alignment: .top) { CelebrationBanner() }
        }
    }
}

/// Ring showing how many of today's habits are done.
struct ProgressHeader: View {
    let done: Int
    let total: Int

    private var fraction: Double { total == 0 ? 1 : Double(done) / Double(total) }

    var body: some View {
        HStack(spacing: 20) {
            ZStack {
                Circle().stroke(.quaternary, lineWidth: 10)
                Circle()
                    .trim(from: 0, to: fraction)
                    .stroke(.green, style: StrokeStyle(lineWidth: 10, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                    .animation(.spring, value: fraction)
                Text("\(done)/\(total)").font(.headline.monospacedDigit())
            }
            .frame(width: 72, height: 72)

            VStack(alignment: .leading, spacing: 4) {
                Text(done == total ? "All done 🎉" : "\(total - done) to go")
                    .font(.title2.bold())
                Text(Date.now, format: .dateTime.weekday(.wide).month().day())
                    .foregroundStyle(.secondary)
            }
        }
        .accessibilityElement(children: .combine)
    }
}

/// Briefly announces a streak milestone, then dismisses itself.
struct CelebrationBanner: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        if let celebration = model.celebration {
            Text("\(celebration.emoji) \(celebration.days)-day streak!")
                .font(.headline)
                .padding(.horizontal, 20).padding(.vertical, 12)
                .background(.thinMaterial, in: Capsule())
                .transition(.move(edge: .top).combined(with: .opacity))
                .task {
                    try? await Task.sleep(for: .seconds(2.5))
                    withAnimation { model.celebration = nil }
                }
        }
    }
}

#Preview {
    TodayView().environmentObject(AppModel.preview())
}

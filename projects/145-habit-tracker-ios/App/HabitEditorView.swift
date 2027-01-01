import HabitCore
import SwiftUI

/// Create or edit a habit. Works on a draft copy; nothing is saved until "Save".
struct HabitEditorView: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismiss) private var dismiss

    @State private var draft: Habit
    @State private var selectedDays: Set<Weekday>
    @State private var remind: Bool
    @State private var reminderDate: Date

    private static let emojis = ["✅", "📚", "🏃", "💧", "🧘", "🏋️", "🥗", "😴", "✍️", "🎸", "🧹", "💊"]

    init(habit: Habit) {
        _draft = State(initialValue: habit)
        switch habit.schedule {
        case .daily: _selectedDays = State(initialValue: Set(Weekday.allCases))
        case .on(let days): _selectedDays = State(initialValue: days)
        }
        _remind = State(initialValue: habit.reminder != nil)
        let time = habit.reminder ?? ReminderTime(hour: 9, minute: 0)
        let date = Calendar.current.date(from: DateComponents(hour: time.hour, minute: time.minute)) ?? .now
        _reminderDate = State(initialValue: date)
    }

    /// The draft with the form's schedule and reminder applied.
    private var result: Habit {
        var habit = draft
        habit.schedule = Schedule.on(selectedDays).normalized
        if remind {
            let parts = Calendar.current.dateComponents([.hour, .minute], from: reminderDate)
            habit.reminder = ReminderTime(hour: parts.hour ?? 9, minute: parts.minute ?? 0)
        } else {
            habit.reminder = nil
        }
        return habit
    }

    private var problems: [HabitValidationError] { result.validate() }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Name", text: $draft.name)
                    Picker("Icon", selection: $draft.emoji) {
                        ForEach(Self.emojis, id: \.self) { Text($0).tag($0) }
                    }
                    HStack {
                        ForEach(HabitPalette.colors, id: \.self) { hex in
                            Circle()
                                .fill(Color(hex: hex))
                                .frame(width: 28, height: 28)
                                .overlay { if hex == draft.colorHex { Image(systemName: "checkmark").foregroundStyle(.white) } }
                                .onTapGesture { draft.colorHex = hex }
                                .accessibilityLabel("Colour \(hex)")
                        }
                    }
                }

                Section("Repeat") {
                    HStack {
                        ForEach(Weekday.ordered(startingAt: .monday), id: \.self) { day in
                            let on = selectedDays.contains(day)
                            Text(day.initial)
                                .frame(maxWidth: .infinity, minHeight: 34)
                                .background(on ? Color(hex: draft.colorHex) : Color.secondary.opacity(0.15), in: Circle())
                                .foregroundStyle(on ? .white : .primary)
                                .onTapGesture {
                                    if on { selectedDays.remove(day) } else { selectedDays.insert(day) }
                                }
                                .accessibilityLabel(day.shortName)
                                .accessibilityAddTraits(on ? .isSelected : [])
                        }
                    }
                    Text(Schedule.on(selectedDays).summary).font(.caption).foregroundStyle(.secondary)
                }

                Section("Reminder") {
                    Toggle("Remind me", isOn: $remind)
                    if remind {
                        DatePicker("Time", selection: $reminderDate, displayedComponents: .hourAndMinute)
                    }
                }

                if !problems.isEmpty && !draft.name.isEmpty {
                    Section {
                        ForEach(problems.map(\.description), id: \.self) { Text($0).foregroundStyle(.red) }
                    }
                }
            }
            .navigationTitle(model.habits.contains { $0.id == draft.id } ? "Edit Habit" : "New Habit")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        model.save(result)
                        dismiss()
                    }
                    .disabled(!problems.isEmpty)
                }
            }
        }
    }
}

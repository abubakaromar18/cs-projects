import HabitCore
import SwiftUI
import WidgetKit

// MARK: - Timeline

struct HabitEntry: TimelineEntry {
    let date: Date
    let snapshot: WidgetSnapshot
}

/// Reads the shared habit file and produces one entry, valid until just after
/// midnight (when "today" changes). The app reloads timelines on every change,
/// so there is no need to poll.
struct HabitProvider: TimelineProvider {
    /// How many rows each family can show.
    static func limit(for family: WidgetFamily) -> Int {
        switch family {
        case .systemSmall: return 0       // the small widget shows the ring and best streak
        case .systemMedium: return 4
        case .systemLarge: return 8
        default: return 3
        }
    }

    func placeholder(in context: Context) -> HabitEntry {
        HabitEntry(date: .now, snapshot: .preview(today: .today()))
    }

    func getSnapshot(in context: Context, completion: @escaping (HabitEntry) -> Void) {
        completion(context.isPreview ? placeholder(in: context) : entry(for: context.family, at: .now))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<HabitEntry>) -> Void) {
        let now = Date.now
        let entry = entry(for: context.family, at: now)
        completion(Timeline(entries: [entry], policy: .after(WidgetSchedule.nextRefresh(after: now))))
    }

    private func entry(for family: WidgetFamily, at date: Date) -> HabitEntry {
        // A read failure shows an empty widget rather than a stale or broken one.
        let habits = (try? SharedContainer.makePersistence().load()) ?? []
        let snapshot = WidgetSnapshot(habits: habits, today: Day(date), limit: Self.limit(for: family))
        return HabitEntry(date: date, snapshot: snapshot)
    }
}

// MARK: - Views

struct HabitWidgetView: View {
    @Environment(\.widgetFamily) private var family
    let entry: HabitEntry

    var body: some View {
        switch family {
        case .systemSmall: SmallView(snapshot: entry.snapshot)
        case .accessoryCircular: RingView(snapshot: entry.snapshot, lineWidth: 5)
        default: ListView(snapshot: entry.snapshot)
        }
    }
}

private struct RingView: View {
    let snapshot: WidgetSnapshot
    var lineWidth: CGFloat = 8

    var body: some View {
        ZStack {
            Circle().stroke(.quaternary, lineWidth: lineWidth)
            Circle()
                .trim(from: 0, to: snapshot.fractionDone)
                .stroke(.green, style: StrokeStyle(lineWidth: lineWidth, lineCap: .round))
                .rotationEffect(.degrees(-90))
            Text("\(snapshot.doneCount)/\(snapshot.dueCount)")
                .font(.caption.bold().monospacedDigit())
        }
    }
}

private struct SmallView: View {
    let snapshot: WidgetSnapshot

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            RingView(snapshot: snapshot).frame(width: 64, height: 64)
            Spacer(minLength: 0)
            if snapshot.bestStreak > 0, let emoji = snapshot.bestStreakEmoji {
                Label("\(emoji) \(snapshot.bestStreak)d", systemImage: "flame.fill")
                    .font(.headline)
                    .foregroundStyle(.orange)
            }
            Text(snapshot.allDone ? "All done" : "\(snapshot.dueCount - snapshot.doneCount) to go")
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// Medium / large: a checklist whose buttons toggle habits in place (iOS 17
/// interactive widgets run `ToggleHabitIntent` without opening the app).
private struct ListView: View {
    let snapshot: WidgetSnapshot

    var body: some View {
        HStack(alignment: .top, spacing: 14) {
            VStack {
                RingView(snapshot: snapshot).frame(width: 52, height: 52)
                Spacer()
            }
            VStack(alignment: .leading, spacing: 6) {
                if snapshot.items.isEmpty {
                    Text("Nothing due today").foregroundStyle(.secondary)
                }
                ForEach(snapshot.items) { item in
                    Button(intent: ToggleHabitIntent(habitID: item.id)) {
                        HStack(spacing: 6) {
                            Image(systemName: item.isDone ? "checkmark.circle.fill" : "circle")
                                .foregroundStyle(item.isDone ? Color(hex: item.colorHex) : .secondary)
                            Text("\(item.emoji) \(item.name)")
                                .lineLimit(1)
                                .strikethrough(item.isDone)
                            Spacer(minLength: 0)
                            if item.currentStreak > 0 {
                                Text("🔥\(item.currentStreak)").font(.caption.monospacedDigit())
                            }
                        }
                    }
                    .buttonStyle(.plain)
                    .font(.subheadline)
                }
                if snapshot.hiddenCount > 0 {
                    Text("+\(snapshot.hiddenCount) more").font(.caption2).foregroundStyle(.secondary)
                }
                Spacer(minLength: 0)
            }
        }
    }
}

// MARK: - Widget

struct HabitWidget: Widget {
    let kind = "HabitWidget"

    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: HabitProvider()) { entry in
            HabitWidgetView(entry: entry)
                .containerBackground(.fill.tertiary, for: .widget)
                .widgetURL(URL(string: "habittracker://today"))
        }
        .configurationDisplayName("Today's Habits")
        .description("Check off habits and watch your streaks.")
        .supportedFamilies([.systemSmall, .systemMedium, .systemLarge, .accessoryCircular])
    }
}

@main
struct HabitWidgetBundle: WidgetBundle {
    var body: some Widget {
        HabitWidget()
    }
}

#Preview(as: .systemMedium) {
    HabitWidget()
} timeline: {
    HabitEntry(date: .now, snapshot: .preview(today: .today()))
}

import HabitCore
import SwiftUI

/// GitHub-style heatmap. Columns are weeks, rows are weekdays.
struct HistoryGridView: View {
    let grid: HistoryGrid
    let color: Color
    var onTap: (Day) -> Void = { _ in }

    private let cell: CGFloat = 13
    private let gap: CGFloat = 3

    var body: some View {
        HStack(alignment: .top, spacing: gap) {
            VStack(spacing: gap) {
                ForEach(Array(grid.rowLabels.enumerated()), id: \.offset) { index, weekday in
                    // Label every other row to avoid clutter, like GitHub.
                    Text(index % 2 == 1 ? weekday.shortName : "")
                        .font(.system(size: 9))
                        .foregroundStyle(.secondary)
                        .frame(width: 24, height: cell, alignment: .leading)
                }
            }
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: gap) {
                    ForEach(grid.weeks, id: \.first!.day) { week in
                        VStack(spacing: gap) {
                            ForEach(week, id: \.day) { item in
                                RoundedRectangle(cornerRadius: 3)
                                    .fill(DayStateStyle.fill(item.state, color: color))
                                    .frame(width: cell, height: cell)
                                    .onTapGesture {
                                        if item.state != .future && item.state != .beforeStart { onTap(item.day) }
                                    }
                                    .accessibilityLabel("\(item.day.description): \(String(describing: item.state))")
                            }
                        }
                    }
                }
            }
            .defaultScrollAnchor(.trailing)   // open on the most recent week
        }
    }
}

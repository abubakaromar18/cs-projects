import SwiftUI

extension Color {
    /// Creates a colour from "#RRGGBB". Invalid strings become gray rather
    /// than crashing, since the value comes from a user-editable file.
    init(hex: String) {
        var value: UInt64 = 0
        let digits = hex.hasPrefix("#") ? String(hex.dropFirst()) : hex
        guard digits.count == 6, Scanner(string: digits).scanHexInt64(&value) else {
            self = .gray
            return
        }
        self.init(red: Double((value >> 16) & 0xFF) / 255,
                  green: Double((value >> 8) & 0xFF) / 255,
                  blue: Double(value & 0xFF) / 255)
    }
}

/// The palette offered in the habit editor.
enum HabitPalette {
    static let colors = ["#34C759", "#32ADE6", "#5856D6", "#AF52DE",
                         "#FF2D55", "#FF3B30", "#FF9500", "#FFCC00"]
}

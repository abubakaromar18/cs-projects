import 'dart:math';

/// How to arrange the cards: [columns] × [rows] square cells of side [cell].
typedef GridLayout = ({int columns, int rows, double cell});

/// Picks the column count that gives the biggest square cards in the space
/// available, so the board fits any window without scrolling.
///
/// Full rectangles win over ragged last rows unless the ragged layout makes
/// cards more than 15% larger.
GridLayout bestGridLayout({
  required int cards,
  required double width,
  required double height,
  double gap = 8,
}) {
  if (cards < 1) throw ArgumentError.value(cards, 'cards', 'must be positive');

  GridLayout? best;
  var bestRank = double.negativeInfinity;
  for (var columns = 1; columns <= cards; columns++) {
    final rows = (cards / columns).ceil();
    final cell = min(
      (width - gap * (columns - 1)) / columns,
      (height - gap * (rows - 1)) / rows,
    );
    final rank = cards % columns == 0 ? cell * 1.15 : cell;
    if (rank > bestRank) {
      bestRank = rank;
      best = (columns: columns, rows: rows, cell: max(0, cell));
    }
  }
  return best!;
}

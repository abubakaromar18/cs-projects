import 'dart:math';

import 'package:flutter_test/flutter_test.dart';
import 'package:memory_match/memory_core.dart';

/// Calls [visit] with every distinguishable arrangement of [pairs] pairs.
/// Symbols are numbered by first appearance, which removes mere relabelling.
void forEachBoard(int pairs, void Function(List<int>) visit) {
  final cells = List<int>.filled(pairs * 2, -1);
  void place(int symbol) {
    if (symbol == pairs) return visit(cells);
    final first = cells.indexOf(-1);
    cells[first] = symbol;
    for (var j = first + 1; j < cells.length; j++) {
      if (cells[j] != -1) continue;
      cells[j] = symbol;
      place(symbol + 1);
      cells[j] = -1;
    }
    cells[first] = -1;
  }

  place(0);
}

MemoryGame gameOf(List<int> board) => MemoryGame(
      [for (final n in board) CardTheme.animals.symbols[n]],
      clock: () => Duration.zero,
    );

void main() {
  test('expected moves match the hand-worked small cases', () {
    expect(expectedPerfectMoves(0), closeTo(0, 1e-12));
    expect(expectedPerfectMoves(1), closeTo(1, 1e-12));
    // Two pairs: 1/3 of boards start with a match (2 moves), the rest take 3.
    expect(expectedPerfectMoves(2), closeTo(8 / 3, 1e-12));
  });

  test('expected moves equal the true average over every board up to 6 pairs', () {
    for (var pairs = 1; pairs <= 6; pairs++) {
      var boards = 0;
      var moves = 0;
      forEachBoard(pairs, (board) {
        boards++;
        moves += PerfectPlayer(gameOf(board)).playToEnd();
      });
      // (2n-1)!! boards: 1, 3, 15, 105, 945, 10395
      var doubleFactorial = 1;
      for (var k = 1; k < 2 * pairs; k += 2) {
        doubleFactorial *= k;
      }
      expect(boards, doubleFactorial);
      expect(expectedPerfectMoves(pairs), closeTo(moves / boards, 1e-9));
    }
  });

  test('expected moves approach the published asymptote', () {
    double asymptote(int n) => (3 - 2 * ln2) * n + 7 / 8 - 2 * ln2;
    expect(expectedPerfectMoves(18), closeTo(asymptote(18), 0.02));
    expect(expectedPerfectMoves(300), closeTo(asymptote(300), 0.002));
  });

  test('the perfect player never makes an avoidable miss', () {
    final random = Random(5);
    for (var i = 0; i < 500; i++) {
      final game = MemoryGame(
        dealDeck(pairs: 10, random: random),
        clock: () => Duration.zero,
      );
      final moves = PerfectPlayer(game).playToEnd();
      expect(game.avoidableMisses, 0);
      expect(moves, inInclusiveRange(10, 19)); // best case n, worst case 2n - 1
      expect(ScoreBreakdown.of(game, Difficulty.medium).stars, 3);
    }
  });
}

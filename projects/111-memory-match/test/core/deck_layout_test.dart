import 'dart:math';

import 'package:flutter_test/flutter_test.dart';
import 'package:memory_match/memory_core.dart';

void main() {
  group('dealDeck', () {
    test('every theme covers every difficulty with distinct symbols', () {
      for (final theme in CardTheme.values) {
        expect(theme.symbols.map((s) => s.emoji).toSet(), hasLength(theme.symbols.length));
        expect(theme.symbols.map((s) => s.name).toSet(), hasLength(theme.symbols.length));
        for (final d in Difficulty.values) {
          final deck = dealDeck(pairs: d.pairs, random: Random(3), theme: theme);
          expect(deck, hasLength(d.cards));
          expect(deck.toSet(), hasLength(d.pairs));
        }
      }
    });

    test('the same seed deals the same board', () {
      List<String> deal(int seed) =>
          [for (final s in dealDeck(pairs: 10, random: Random(seed))) s.name];
      expect(deal(42), deal(42));
      expect(deal(42).join() == deal(43).join(), isFalse);
    });

    test('rejects impossible pair counts', () {
      expect(() => dealDeck(pairs: 0, random: Random(1)), throwsArgumentError);
      expect(() => dealDeck(pairs: 19, random: Random(1)), throwsArgumentError);
    });

    test('Fisher-Yates reaches all 24 orders of 4 items about equally', () {
      const trials = 48000;
      final random = Random(2024);
      final counts = <String, int>{};
      for (var i = 0; i < trials; i++) {
        final items = [1, 2, 3, 4];
        fisherYates(items, random);
        counts[items.join()] = (counts[items.join()] ?? 0) + 1;
      }
      expect(counts, hasLength(24));
      const expected = trials / 24;
      final chiSquared =
          counts.values.map((n) => pow(n - expected, 2) / expected).reduce((x, y) => x + y);
      expect(chiSquared, lessThan(49.7)); // 23 degrees of freedom, p = 0.001
    });
  });

  group('bestGridLayout', () {
    test('turns with the window', () {
      final tall = bestGridLayout(cards: 12, width: 300, height: 400, gap: 0);
      expect((tall.columns, tall.rows, tall.cell), (3, 4, 100.0));
      final wide = bestGridLayout(cards: 12, width: 400, height: 300, gap: 0);
      expect((wide.columns, wide.rows, wide.cell), (4, 3, 100.0));
    });

    test('always holds every card and fits the space', () {
      for (final d in Difficulty.values) {
        for (final (w, h) in [(336.0, 560.0), (800.0, 260.0), (1200.0, 700.0), (500.0, 500.0)]) {
          final g = bestGridLayout(cards: d.cards, width: w, height: h);
          expect(g.columns * g.rows, greaterThanOrEqualTo(d.cards));
          expect(g.columns * g.cell + 8 * (g.columns - 1), lessThanOrEqualTo(w + 1e-6));
          expect(g.rows * g.cell + 8 * (g.rows - 1), lessThanOrEqualTo(h + 1e-6));
        }
      }
    });

    test('never returns a negative cell in a tiny window', () {
      expect(bestGridLayout(cards: 36, width: 10, height: 10).cell, greaterThanOrEqualTo(0));
    });
  });

  test('formatElapsed pads seconds and lets minutes grow', () {
    expect(formatElapsed(Duration.zero), '0:00');
    expect(formatElapsed(const Duration(seconds: 65, milliseconds: 999)), '1:05');
    expect(formatElapsed(const Duration(minutes: 75)), '75:00');
  });
}

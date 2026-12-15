import 'package:flutter_test/flutter_test.dart';
import 'package:memory_match/memory_core.dart';

const _result = BestResult(score: 700, moves: 9, time: Duration(seconds: 40));

void main() {
  group('ScoreBreakdown', () {
    /// Wins an easy game laid out 0 0 1 1 2 2 ..., first making [slips]
    /// avoidable misses, and taking [took] in total.
    ScoreBreakdown play({int slips = 0, Duration took = const Duration(seconds: 15)}) {
      var now = Duration.zero;
      final deck = [
        for (final s in CardTheme.food.symbols.take(6)) ...[s, s],
      ];
      final game = MemoryGame(deck, clock: () => now);
      if (slips > 0) {
        game
          ..flip(0)
          ..flip(2); // blind miss: free
        for (var i = 0; i < slips; i++) {
          game
            ..hideMismatch()
            ..flip(0)
            ..flip(2); // the same miss again: forgotten
        }
        game.hideMismatch();
      } else {
        game.flip(0);
      }
      now = took;
      for (var i = 0; i < 12; i++) {
        game.flip(i); // ignored when already up
      }
      expect(game.phase, GamePhase.won);
      return ScoreBreakdown.of(game, Difficulty.easy);
    }

    test('adds up a flawless game', () {
      final s = play();
      expect(s.pairs, 600);
      expect(s.streaks, (0 + 1 + 2 + 3 + 4 + 5) * 25);
      expect(s.time, 30 * 5); // par is 45 s
      expect(s.penalty, 0);
      expect(s.stars, 3);
      expect(s.total, 600 + 375 + 150);
    });

    test('no time bonus after par, and never a negative one', () {
      expect(play(took: const Duration(minutes: 5)).time, 0);
    });

    test('slips cost points and stars', () {
      expect(play(slips: 1).penalty, 30);
      expect([0, 1, 2, 3, 4].map((n) => play(slips: n).stars).toList(), [3, 3, 2, 2, 1]);
    });

    test('the total never goes below zero', () {
      expect(play(slips: 200).total, 0);
    });
  });

  group('BestResults', () {
    test('a first result sets every record', () {
      final best = BestResults();
      expect(best[Difficulty.easy], isNull);
      expect(best.record(Difficulty.easy, _result), (score: true, moves: true, time: true));
      expect(best[Difficulty.easy]!.score, 700);
      expect(best[Difficulty.hard], isNull);
    });

    test('each figure improves on its own and ties are not records', () {
      final best = BestResults({Difficulty.easy: _result});
      const next = BestResult(score: 650, moves: 9, time: Duration(seconds: 35));
      expect(best.record(Difficulty.easy, next), (score: false, moves: false, time: true));
      final merged = best[Difficulty.easy]!;
      expect((merged.score, merged.moves, merged.time.inSeconds), (700, 9, 35));
    });

    test('survives an encode/decode round trip', () {
      final copy = BestResults.decode(BestResults({Difficulty.hard: _result}).encode());
      expect(copy[Difficulty.hard]!.toJson(), _result.toJson());
      expect(copy[Difficulty.easy], isNull);
    });

    test('damaged data is skipped instead of thrown', () {
      for (final bad in [null, '', '{', '[]', '3', '{"easy": 1}', '{"easy": {"score": "x"}}']) {
        expect(BestResults.decode(bad)[Difficulty.easy], isNull);
      }
      final partly = BestResults.decode(
        '{"easy": {"score": -1, "moves": 6, "ms": 5}, "hard": {"score": 5, "moves": 20, "ms": 9}}',
      );
      expect(partly[Difficulty.easy], isNull);
      expect(partly[Difficulty.hard]!.moves, 20);
    });
  });
}

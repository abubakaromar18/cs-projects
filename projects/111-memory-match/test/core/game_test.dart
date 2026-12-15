import 'package:flutter_test/flutter_test.dart';
import 'package:memory_match/memory_core.dart';

const a = CardSymbol('A', 'a');
const b = CardSymbol('B', 'b');
const c = CardSymbol('C', 'c');

void main() {
  late Duration now;
  late MemoryGame game; // a b c a b c

  setUp(() {
    now = const Duration(hours: 5); // an arbitrary origin, as on a real device
    game = MemoryGame([a, b, c, a, b, c], clock: () => now);
  });

  group('deck validation', () {
    test('rejects an empty deck, odd cards and three of a kind', () {
      for (final deck in [
        <CardSymbol>[],
        [a],
        [a, a, b],
        [a, a, a, a],
        [a, a, a, b],
      ]) {
        expect(() => MemoryGame(deck, clock: () => now), throwsArgumentError);
      }
    });
  });

  group('flipping', () {
    test('starts ready with every card down', () {
      expect(game.phase, GamePhase.ready);
      expect(game.pairCount, 3);
      for (var i = 0; i < 6; i++) {
        expect(game.faceAt(i), CardFace.down);
      }
    });

    test('a match keeps both cards up and counts one move', () {
      expect(game.flip(0), FlipOutcome.firstCard);
      expect(game.moves, 0);
      expect(game.flip(3), FlipOutcome.match);
      expect(game.moves, 1);
      expect(game.matchedPairs, 1);
      expect(game.faceAt(0), CardFace.matched);
      expect(game.faceAt(3), CardFace.matched);
    });

    test('a mismatch stays visible until hidden', () {
      game.flip(0);
      expect(game.flip(1), FlipOutcome.mismatch);
      expect(game.hasMismatchShowing, isTrue);
      expect(game.faceAt(0), CardFace.up);
      expect(game.faceAt(1), CardFace.up);
      game.hideMismatch();
      expect(game.hasMismatchShowing, isFalse);
      expect(game.faceAt(0), CardFace.down);
      expect(game.faceAt(1), CardFace.down);
    });

    test('flipping a third card hides the mismatch and starts a new move', () {
      game
        ..flip(0)
        ..flip(1);
      expect(game.flip(2), FlipOutcome.firstCard);
      expect(game.faceAt(0), CardFace.down);
      expect(game.faceAt(1), CardFace.down);
      expect(game.faceAt(2), CardFace.up);
      expect(game.moves, 1);
    });

    test('double taps and matched cards are ignored', () {
      game.flip(0);
      expect(game.flip(0), FlipOutcome.ignored);
      expect(game.moves, 0);
      game.flip(3);
      expect(game.flip(0), FlipOutcome.ignored);
      expect(game.moves, 1);
    });

    test('a visible mismatched card cannot be flipped until it is hidden', () {
      game
        ..flip(0)
        ..flip(1);
      expect(game.flip(1), FlipOutcome.ignored);
      expect(game.hasMismatchShowing, isTrue);
      game.hideMismatch();
      expect(game.flip(1), FlipOutcome.firstCard);
    });

    test('an index off the board throws', () {
      expect(() => game.flip(6), throwsRangeError);
      expect(() => game.flip(-1), throwsRangeError);
    });

    test('hideMismatch leaves a single face-up card alone', () {
      game
        ..flip(0)
        ..hideMismatch();
      expect(game.faceAt(0), CardFace.up);
    });
  });

  group('winning', () {
    test('the last pair ends the game and stops the clock', () {
      game
        ..flip(0)
        ..flip(3)
        ..flip(1)
        ..flip(4)
        ..flip(2);
      now += const Duration(seconds: 9);
      expect(game.flip(5), FlipOutcome.won);
      expect(game.phase, GamePhase.won);
      now += const Duration(seconds: 100);
      expect(game.elapsed, const Duration(seconds: 9));
      expect(game.flip(0), FlipOutcome.ignored);
      game.pause(); // no effect any more
      expect(game.phase, GamePhase.won);
    });
  });

  group('clock', () {
    test('does not run before the first flip', () {
      now += const Duration(seconds: 30);
      expect(game.elapsed, Duration.zero);
      game.flip(0);
      now += const Duration(seconds: 4);
      expect(game.elapsed, const Duration(seconds: 4));
    });

    test('excludes paused time and blocks flips while paused', () {
      game.flip(0);
      now += const Duration(seconds: 4);
      game.pause();
      now += const Duration(minutes: 10);
      expect(game.phase, GamePhase.paused);
      expect(game.flip(1), FlipOutcome.ignored);
      expect(game.elapsed, const Duration(seconds: 4));
      game.resume();
      now += const Duration(seconds: 2);
      expect(game.elapsed, const Duration(seconds: 6));
      expect(game.flip(3), FlipOutcome.match); // the first card is remembered
    });

    test('pause and resume do nothing in the wrong phase', () {
      game.pause();
      expect(game.phase, GamePhase.ready);
      game.resume();
      expect(game.phase, GamePhase.ready);
    });
  });

  group('streaks and avoidable misses', () {
    test('streak bonus units grow 0 + 1 + 2 and reset on a miss', () {
      game
        ..flip(0)
        ..flip(3)
        ..flip(1)
        ..flip(4);
      expect(game.streak, 2);
      expect(game.streakBonusUnits, 1);
      game
        ..flip(2)
        ..flip(5);
      expect(game.streakBonusUnits, 3);

      final other = MemoryGame([a, b, a, b], clock: () => now)
        ..flip(0)
        ..flip(2);
      expect(other.streak, 1);
      final missed = MemoryGame([a, b, a, b], clock: () => now)
        ..flip(0)
        ..flip(1);
      expect(missed.streak, 0);
    });

    test('a blind miss costs nothing', () {
      game
        ..flip(0)
        ..flip(1);
      expect(game.avoidableMisses, 0);
    });

    test('missing a partner that was already seen is avoidable', () {
      game
        ..flip(0) // a
        ..flip(1) // b: blind
        ..flip(3) // a, whose partner at 0 is known
        ..flip(2); // c: should have been 0
      expect(game.avoidableMisses, 1);
    });

    test('choosing a second card known to be different is avoidable', () {
      game
        ..flip(0) // a
        ..flip(1) // b: blind
        ..flip(2) // c: partner unknown
        ..flip(1); // b again, known not to be c
      expect(game.avoidableMisses, 1);
    });

    test('re-flipping a known first card is not a miss in itself', () {
      game
        ..flip(0)
        ..flip(1)
        ..flip(0) // known, but its partner is not
        ..flip(2); // blind
      expect(game.avoidableMisses, 0);
    });
  });
}

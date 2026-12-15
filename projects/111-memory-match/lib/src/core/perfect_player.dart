import 'dart:math' as math;

import 'deck.dart';
import 'game.dart';

/// Plays with perfect recall but no peeking: it only uses symbols of cards it
/// has turned up. Each move it
///
/// 1. takes a pair it already knows, else
/// 2. turns an unseen card, then its partner if known, else another unseen card.
///
/// On a shuffled board all unseen cards are alike, so it just goes left to
/// right.
class PerfectPlayer {
  PerfectPlayer(this.game);

  final MemoryGame game;
  final Map<CardSymbol, int> _knownSingles = {}; // seen once, partner unseen
  final List<(int, int)> _knownPairs = []; // both seen, not yet collected
  int _nextUnseen = 0;

  /// Plays to the end and returns the number of moves.
  int playToEnd() {
    while (game.phase != GamePhase.won) {
      _playMove();
    }
    return game.moves;
  }

  void _playMove() {
    if (_knownPairs.isNotEmpty) {
      final (a, b) = _knownPairs.removeLast();
      game
        ..flip(a)
        ..flip(b);
      return;
    }

    final first = _nextUnseen++;
    game.flip(first);
    final symbol = game.symbolAt(first);
    final partner = _knownSingles.remove(symbol);
    if (partner != null) {
      game.flip(partner);
      return;
    }

    final second = _nextUnseen++;
    if (game.flip(second) != FlipOutcome.mismatch) return; // lucky match
    _knownSingles[symbol] = first;
    final other = game.symbolAt(second);
    final known = _knownSingles.remove(other);
    if (known == null) {
      _knownSingles[other] = second;
    } else {
      _knownPairs.add((known, second));
    }
  }
}

/// The exact expected number of moves [PerfectPlayer] needs for [pairs] pairs,
/// by dynamic programming. Used as the "par" shown during play.
///
/// Let `e[k]` for a given `u` be the expected moves left when `u` cards are
/// unseen and `k` of those have a partner we have already seen. Turning an
/// unseen card gives
///
/// * chance k/u: its partner is known, so collect it         → 1 + E(k-1, u-1)
/// * otherwise turn another of the u-1 unseen cards:
///   - chance 1/(u-1): lucky match                           → 1 + E(k,   u-2)
///   - chance k/(u-1): completes a known single, costing one
///     move now and one to collect that pair                 → 2 + E(k,   u-2)
///   - otherwise: two new singles                            → 1 + E(k+2, u-2)
///
/// O(pairs²) time, and only two previous rows are kept, so O(pairs) space.
/// For large n it approaches (3 - 2 ln 2)n + 7/8 - 2 ln 2 ≈ 1.61n (Velleman &
/// Warrington, "What to Expect in a Game of Memory", 2013).
double expectedPerfectMoves(int pairs) {
  RangeError.checkNotNegative(pairs, 'pairs');
  final size = 2 * pairs + 3;
  var twoBack = List<double>.filled(size, 0); // E(·, u-2)
  var oneBack = List<double>.filled(size, 0); // E(·, u-1)
  for (var u = 1; u <= 2 * pairs; u++) {
    final row = List<double>.filled(size, 0);
    // Unseen cards that are not partners of known ones come in twos, so k has
    // the same parity as u. Total cards bound k by 2·pairs - u as well.
    for (var k = u.isEven ? 0 : 1; k <= math.min(u, 2 * pairs - u); k += 2) {
      var e = 0.0;
      if (k > 0) e += k / u * (1 + oneBack[k - 1]);
      final fresh = u - k; // unseen cards whose partner is unseen too
      if (fresh > 0) {
        var second = (1 + twoBack[k]) + k * (2 + twoBack[k]);
        if (fresh > 2) second += (fresh - 2) * (1 + twoBack[k + 2]);
        e += fresh / u * second / (u - 1);
      }
      row[k] = e;
    }
    twoBack = oneBack;
    oneBack = row;
  }
  return oneBack[0];
}

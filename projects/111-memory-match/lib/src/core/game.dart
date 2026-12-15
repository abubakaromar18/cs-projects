import 'deck.dart';
import 'game_timer.dart';

enum GamePhase {
  /// Dealt, but nothing flipped yet. The timer starts on the first flip.
  ready,
  playing,
  paused,
  won,
}

enum CardFace { down, up, matched }

/// What a call to [MemoryGame.flip] did.
enum FlipOutcome { ignored, firstCard, match, mismatch, won }

/// The rules of the game as a small state machine:
///
/// ```
/// ready --flip--> playing --last pair--> won
///                  |   ^
///              pause   resume
///                  v   |
///                  paused
/// ```
///
/// While playing, zero, one or two cards are face up. Two are only up after a
/// mismatch, until [hideMismatch] is called or the player flips another card.
/// The class holds no timers of its own: delays are the UI's business.
class MemoryGame {
  MemoryGame(List<CardSymbol> deck, {required Clock clock})
      : _deck = List.unmodifiable(deck),
        _faces = List.filled(deck.length, CardFace.down),
        _seen = List.filled(deck.length, false),
        _timer = GameTimer(clock) {
    final counts = <CardSymbol, int>{};
    for (final s in deck) {
      counts[s] = (counts[s] ?? 0) + 1;
    }
    if (deck.isEmpty || counts.values.any((c) => c != 2)) {
      throw ArgumentError.value(deck, 'deck', 'every symbol must appear exactly twice');
    }
  }

  final List<CardSymbol> _deck;
  final List<CardFace> _faces;
  final List<bool> _seen; // has this card ever been turned up?
  final GameTimer _timer;

  GamePhase _phase = GamePhase.ready;
  int? _first; // the single face-up card waiting for a partner
  (int, int)? _mismatch; // two wrong cards still on show
  int _moves = 0;
  int _matchedPairs = 0;
  int _streak = 0;
  int _streakBonusUnits = 0;
  int _avoidableMisses = 0;

  int get cardCount => _deck.length;
  int get pairCount => _deck.length ~/ 2;
  GamePhase get phase => _phase;
  Duration get elapsed => _timer.elapsed;

  /// A move is a pair of flips, whether or not it matched.
  int get moves => _moves;
  int get matchedPairs => _matchedPairs;

  /// Matches in a row, up to now.
  int get streak => _streak;

  /// Sum over all matches of "how many matches came directly before it".
  int get streakBonusUnits => _streakBonusUnits;

  /// Mismatches that a player with perfect recall would not have made.
  int get avoidableMisses => _avoidableMisses;

  bool get hasMismatchShowing => _mismatch != null;

  CardSymbol symbolAt(int index) => _deck[index];
  CardFace faceAt(int index) => _faces[index];

  /// Turns card [index] face up.
  ///
  /// Flips that make no sense (a card already up, a paused or finished game)
  /// return [FlipOutcome.ignored] and change nothing, so double taps are safe.
  FlipOutcome flip(int index) {
    RangeError.checkValidIndex(index, _deck);
    if (_phase == GamePhase.paused || _phase == GamePhase.won) return FlipOutcome.ignored;
    if (_faces[index] != CardFace.down) return FlipOutcome.ignored;

    hideMismatch(); // a fast player need not wait for the cards to turn back
    if (_phase == GamePhase.ready) {
      _phase = GamePhase.playing;
      _timer.start();
    }

    _faces[index] = CardFace.up;
    final first = _first;
    if (first == null) {
      _first = index;
      return FlipOutcome.firstCard;
    }

    _first = null;
    _moves++;
    final outcome =
        _deck[first] == _deck[index] ? _resolveMatch(first, index) : _resolveMismatch(first, index);
    _seen[first] = true;
    _seen[index] = true;
    return outcome;
  }

  FlipOutcome _resolveMatch(int a, int b) {
    _faces[a] = CardFace.matched;
    _faces[b] = CardFace.matched;
    _matchedPairs++;
    _streakBonusUnits += _streak;
    _streak++;
    if (_matchedPairs < pairCount) return FlipOutcome.match;
    _timer.stop();
    _phase = GamePhase.won;
    return FlipOutcome.won;
  }

  FlipOutcome _resolveMismatch(int first, int second) {
    _mismatch = (first, second);
    _streak = 0;
    // `_seen` still describes what was known before this move. The miss was
    // avoidable if the player already knew where first's partner was, or
    // already knew that the second card was something else.
    if (_seen[_partnerOf(first)] || _seen[second]) _avoidableMisses++;
    return FlipOutcome.mismatch;
  }

  int _partnerOf(int index) {
    for (var i = 0; i < _deck.length; i++) {
      if (i != index && _deck[i] == _deck[index]) return i;
    }
    throw StateError('unreachable: decks are validated in the constructor');
  }

  /// Turns the two mismatched cards face down again, if there are any.
  void hideMismatch() {
    final pair = _mismatch;
    if (pair == null) return;
    _faces[pair.$1] = CardFace.down;
    _faces[pair.$2] = CardFace.down;
    _mismatch = null;
  }

  void pause() {
    if (_phase != GamePhase.playing) return;
    _timer.stop();
    _phase = GamePhase.paused;
  }

  void resume() {
    if (_phase != GamePhase.paused) return;
    _timer.start();
    _phase = GamePhase.playing;
  }
}

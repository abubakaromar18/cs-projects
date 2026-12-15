import 'dart:async';
import 'dart:math';

import 'package:flutter/foundation.dart';

import '../core/best_results.dart';
import '../core/deck.dart';
import '../core/difficulty.dart';
import '../core/game.dart';
import '../core/game_timer.dart';
import '../core/perfect_player.dart';
import '../core/scoring.dart';

/// Connects the timer-free [MemoryGame] to the UI: owns the delays, the
/// once-a-second clock refresh and the saved best results.
class GameController extends ChangeNotifier {
  GameController({
    required ResultStore store,
    required Clock clock,
    required Random random,
    this.mismatchDelay = const Duration(milliseconds: 900),
    this.resultsDelay = const Duration(milliseconds: 700),
  })  : _store = store,
        _clock = clock,
        _random = random {
    _deal();
    unawaited(_loadBest());
  }

  final ResultStore _store;
  final Clock _clock;
  final Random _random;

  /// How long two wrong cards stay visible.
  final Duration mismatchDelay;

  /// Lets the last card finish turning before the results cover the board.
  final Duration resultsDelay;

  final ValueNotifier<int> _seconds = ValueNotifier(0);
  BestResults _best = BestResults();
  Timer? _ticker;
  Timer? _hideTimer;
  Timer? _resultsTimer;
  bool _disposed = false;

  late MemoryGame _game;
  Difficulty _difficulty = Difficulty.easy;
  CardTheme _theme = CardTheme.animals;
  int _dealNumber = 0;
  double _par = 0;
  ScoreBreakdown? _score;
  NewRecords? _newRecords;
  bool _showResults = false;

  MemoryGame get game => _game;
  Difficulty get difficulty => _difficulty;
  CardTheme get theme => _theme;

  /// Changes with every deal, so the board can be keyed on it.
  int get dealNumber => _dealNumber;

  /// Whole seconds played. Separate from the controller's own notifications
  /// so that a clock tick rebuilds one text widget instead of the board.
  ValueListenable<int> get seconds => _seconds;

  /// Average moves a perfect-memory player needs on this board.
  double get par => _par;

  /// Set once the game is won.
  ScoreBreakdown? get score => _score;
  NewRecords? get newRecords => _newRecords;
  bool get showResults => _showResults;

  BestResult? bestFor(Difficulty difficulty) => _best[difficulty];

  void newGame({Difficulty? difficulty, CardTheme? theme}) {
    _difficulty = difficulty ?? _difficulty;
    _theme = theme ?? _theme;
    _deal();
    notifyListeners();
  }

  void _deal() {
    _cancelTimers();
    final deck = dealDeck(pairs: _difficulty.pairs, random: _random, theme: _theme);
    _game = MemoryGame(deck, clock: _clock);
    _par = expectedPerfectMoves(_difficulty.pairs);
    _score = null;
    _newRecords = null;
    _showResults = false;
    _seconds.value = 0;
    _dealNumber++;
  }

  void tapCard(int index) {
    final outcome = _game.flip(index);
    if (outcome == FlipOutcome.ignored) return;
    _hideTimer?.cancel(); // flip() already hid any earlier mismatch
    _syncTicker();
    if (outcome == FlipOutcome.mismatch) {
      _hideTimer = Timer(mismatchDelay, () {
        _game.hideMismatch();
        notifyListeners();
      });
    } else if (outcome == FlipOutcome.won) {
      _finish();
    }
    notifyListeners();
  }

  void pause() {
    _game.pause();
    _syncTicker();
    notifyListeners();
  }

  void resume() {
    _game.resume();
    _syncTicker();
    notifyListeners();
  }

  void _finish() {
    final score = ScoreBreakdown.of(_game, _difficulty);
    _score = score;
    _newRecords = _best.record(
      _difficulty,
      BestResult(score: score.total, moves: _game.moves, time: _game.elapsed),
    );
    unawaited(_saveBest());
    _resultsTimer = Timer(resultsDelay, () {
      _showResults = true;
      notifyListeners();
    });
  }

  /// Runs the ticker only while the clock is running. It merely refreshes the
  /// display; elapsed time itself always comes from the game's own timer.
  void _syncTicker() {
    _seconds.value = _game.elapsed.inSeconds;
    if (_game.phase == GamePhase.playing) {
      _ticker ??= Timer.periodic(const Duration(milliseconds: 200), (_) {
        _seconds.value = _game.elapsed.inSeconds; // notifies only on change
      });
    } else {
      _ticker?.cancel();
      _ticker = null;
    }
  }

  Future<void> _loadBest() async {
    try {
      final loaded = BestResults.decode(await _store.read());
      // Keep anything already won while the load was in flight.
      for (final d in Difficulty.values) {
        final early = _best[d];
        if (early != null) loaded.record(d, early);
      }
      _best = loaded;
    } on Exception catch (e) {
      debugPrint('Could not load best results: $e');
    }
    if (!_disposed) notifyListeners();
  }

  Future<void> _saveBest() async {
    try {
      await _store.write(_best.encode());
    } on Exception catch (e) {
      debugPrint('Could not save best results: $e');
    }
  }

  void _cancelTimers() {
    _ticker?.cancel();
    _ticker = null;
    _hideTimer?.cancel();
    _resultsTimer?.cancel();
  }

  @override
  void dispose() {
    _disposed = true;
    _cancelTimers();
    _seconds.dispose();
    super.dispose();
  }
}

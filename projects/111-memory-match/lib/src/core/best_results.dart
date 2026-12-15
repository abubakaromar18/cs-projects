import 'dart:convert';

import 'difficulty.dart';

/// Best figures for one difficulty. They may come from different games.
class BestResult {
  const BestResult({required this.score, required this.moves, required this.time});

  final int score;
  final int moves;
  final Duration time;

  static BestResult? tryParse(Object? json) => switch (json) {
        {'score': final int score, 'moves': final int moves, 'ms': final int ms}
            when score >= 0 && moves > 0 && ms >= 0 =>
          BestResult(score: score, moves: moves, time: Duration(milliseconds: ms)),
        _ => null,
      };

  Map<String, Object> toJson() => {'score': score, 'moves': moves, 'ms': time.inMilliseconds};
}

/// Which records a finished game broke.
typedef NewRecords = ({bool score, bool moves, bool time});

/// Where the encoded records live. The app uses shared_preferences.
abstract interface class ResultStore {
  Future<String?> read();
  Future<void> write(String data);
}

class InMemoryResultStore implements ResultStore {
  InMemoryResultStore([this.data]);

  String? data;

  @override
  Future<String?> read() async => data;

  @override
  Future<void> write(String data) async => this.data = data;
}

class BestResults {
  BestResults([Map<Difficulty, BestResult> initial = const {}]) : _best = {...initial};

  /// Never throws: damaged or unknown entries are skipped, because losing a
  /// high score is better than an app that refuses to start.
  factory BestResults.decode(String? source) {
    if (source == null) return BestResults();
    final Object? json;
    try {
      json = jsonDecode(source);
    } on FormatException {
      return BestResults();
    }
    if (json is! Map<String, Object?>) return BestResults();
    final results = <Difficulty, BestResult>{};
    for (final difficulty in Difficulty.values) {
      final parsed = BestResult.tryParse(json[difficulty.name]);
      if (parsed != null) results[difficulty] = parsed;
    }
    return BestResults(results);
  }

  final Map<Difficulty, BestResult> _best;

  BestResult? operator [](Difficulty difficulty) => _best[difficulty];

  /// Merges a finished game in and reports what it improved. Ties do not
  /// count as new records.
  NewRecords record(Difficulty difficulty, BestResult result) {
    final old = _best[difficulty];
    if (old == null) {
      _best[difficulty] = result;
      return (score: true, moves: true, time: true);
    }
    final broke = (
      score: result.score > old.score,
      moves: result.moves < old.moves,
      time: result.time < old.time,
    );
    _best[difficulty] = BestResult(
      score: broke.score ? result.score : old.score,
      moves: broke.moves ? result.moves : old.moves,
      time: broke.time ? result.time : old.time,
    );
    return broke;
  }

  String encode() => jsonEncode({
        for (final MapEntry(:key, :value) in _best.entries) key.name: value.toJson(),
      });
}

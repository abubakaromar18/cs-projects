import 'dart:math';

import 'difficulty.dart';
import 'game.dart';

/// The final score, itemised so the results screen can explain it.
class ScoreBreakdown {
  const ScoreBreakdown({
    required this.pairs,
    required this.streaks,
    required this.time,
    required this.penalty,
    required this.stars,
  });

  /// Only avoidable misses cost points. Blind flips are luck, not memory.
  factory ScoreBreakdown.of(MemoryGame game, Difficulty difficulty) {
    final secondsLeft = (difficulty.parTime - game.elapsed).inSeconds;
    final misses = game.avoidableMisses;
    return ScoreBreakdown(
      pairs: game.matchedPairs * pointsPerPair,
      streaks: game.streakBonusUnits * pointsPerStreakUnit,
      time: max(0, secondsLeft) * pointsPerSecondLeft,
      penalty: misses * penaltyPerAvoidableMiss,
      // Three stars allow about one memory slip for every six pairs.
      stars: misses <= game.pairCount ~/ 6
          ? 3
          : misses <= game.pairCount ~/ 2
              ? 2
              : 1,
    );
  }

  static const pointsPerPair = 100;
  static const pointsPerStreakUnit = 25;
  static const pointsPerSecondLeft = 5;
  static const penaltyPerAvoidableMiss = 30;

  final int pairs;
  final int streaks;
  final int time;
  final int penalty;
  final int stars;

  int get total => max(0, pairs + streaks + time - penalty);
}

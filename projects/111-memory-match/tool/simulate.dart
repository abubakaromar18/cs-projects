// Compares the exact par with simulated perfect-memory games:
//   dart tool/simulate.dart [games]
import 'dart:math';

import '../lib/memory_core.dart'; // ignore: avoid_relative_lib_imports

void main(List<String> args) {
  final games = args.isEmpty ? 20000 : int.parse(args.first);
  final random = Random(1);
  print('difficulty  pairs  exact par  simulated  asymptote  min..max   ($games games each)');
  for (final d in Difficulty.values) {
    var total = 0;
    var fewest = 1 << 30;
    var most = 0;
    for (var i = 0; i < games; i++) {
      final game = MemoryGame(
        dealDeck(pairs: d.pairs, random: random),
        clock: () => Duration.zero,
      );
      final moves = PerfectPlayer(game).playToEnd();
      total += moves;
      fewest = min(fewest, moves);
      most = max(most, moves);
    }
    final asymptote = (3 - 2 * ln2) * d.pairs + 7 / 8 - 2 * ln2;
    print('${d.label.padRight(10)}  ${'${d.pairs}'.padLeft(5)}  '
        '${expectedPerfectMoves(d.pairs).toStringAsFixed(3).padLeft(9)}  '
        '${(total / games).toStringAsFixed(3).padLeft(9)}  '
        '${asymptote.toStringAsFixed(3).padLeft(9)}  $fewest..$most');
  }
}

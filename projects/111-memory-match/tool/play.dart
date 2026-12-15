// Plays the game in a terminal, using the same core as the Flutter app:
//   dart tool/play.dart [--hard | --medium | --easy] [--seed N]
import 'dart:io';
import 'dart:math';

import '../lib/memory_core.dart'; // ignore: avoid_relative_lib_imports

void main(List<String> args) {
  var difficulty = Difficulty.easy;
  var seed = Random().nextInt(1 << 31);
  for (var i = 0; i < args.length; i++) {
    final named = Difficulty.values.where((d) => args[i] == '--${d.name}');
    final seedArg = args[i] == '--seed' && i + 1 < args.length ? int.tryParse(args[i + 1]) : null;
    if (named.isNotEmpty) {
      difficulty = named.single;
    } else if (seedArg != null) {
      seed = seedArg;
      i++;
    } else {
      stderr.writeln('usage: dart tool/play.dart [--easy|--medium|--hard] [--seed N]');
      exit(64);
    }
  }

  final game = MemoryGame(
    dealDeck(pairs: difficulty.pairs, random: Random(seed)),
    clock: monotonicClock(),
  );
  stdout.writeln('Seed $seed. Type a card number to flip it, or q to quit.');
  while (game.phase != GamePhase.won) {
    stdout.write('${_render(game)}\n> ');
    final line = stdin.readLineSync()?.trim();
    if (line == null || line == 'q') return;
    final card = int.tryParse(line);
    if (card == null || card < 1 || card > game.cardCount) {
      stdout.writeln('Enter a number from 1 to ${game.cardCount}.');
      continue;
    }
    final outcome = game.flip(card - 1);
    stdout.writeln(outcome == FlipOutcome.ignored
        ? 'That card is already face up.'
        : 'Card $card is ${game.symbolAt(card - 1)}: ${outcome.name}');
  }

  final score = ScoreBreakdown.of(game, difficulty);
  stdout.writeln('Won in ${game.moves} moves and ${formatElapsed(game.elapsed)}. '
      '${'*' * score.stars} ${score.total} points '
      '(pairs ${score.pairs}, streaks ${score.streaks}, time ${score.time}, '
      'forgotten -${score.penalty})');
}

String _render(MemoryGame game) {
  final columns = game.pairCount >= 18 ? 6 : 4;
  final out = StringBuffer();
  for (var i = 0; i < game.cardCount; i++) {
    final text = switch (game.faceAt(i)) {
      CardFace.down => '[${i + 1}]',
      CardFace.up => game.symbolAt(i).name,
      CardFace.matched => '.',
    };
    out.write(text.padRight(11));
    if ((i + 1) % columns == 0) out.writeln();
  }
  return out.toString();
}

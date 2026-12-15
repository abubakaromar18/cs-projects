import 'package:flutter/material.dart';

import '../core/game_timer.dart';
import 'game_controller.dart';

/// Shown in place of the board after a win. Explains where the score came from.
class ResultsPanel extends StatelessWidget {
  const ResultsPanel({
    super.key,
    required this.controller,
    required this.onPlayAgain,
    required this.onChangeSetup,
  });

  final GameController controller;
  final VoidCallback onPlayAgain;
  final VoidCallback onChangeSetup;

  @override
  Widget build(BuildContext context) {
    final score = controller.score;
    final records = controller.newRecords;
    if (score == null || records == null) return const SizedBox.shrink();
    final game = controller.game;
    final text = Theme.of(context).textTheme;
    final broken = [
      if (records.score) 'score',
      if (records.moves) 'moves',
      if (records.time) 'time',
    ];

    return Center(
      child: SingleChildScrollView(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 360),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Semantics(
                label: '${score.stars} of 3 stars',
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    for (var i = 0; i < 3; i++)
                      Icon(i < score.stars ? Icons.star : Icons.star_border,
                          size: 48, color: Colors.amber.shade700),
                  ],
                ),
              ),
              Text(
                '${score.total} points',
                key: const Key('totalScore'),
                textAlign: TextAlign.center,
                style: text.headlineMedium,
              ),
              Text(
                '${game.moves} moves in ${formatElapsed(game.elapsed)}',
                textAlign: TextAlign.center,
              ),
              if (broken.isNotEmpty)
                Text(
                  'New best ${broken.join(', ')}!',
                  key: const Key('newRecord'),
                  textAlign: TextAlign.center,
                  style: text.titleMedium,
                ),
              const Divider(height: 32),
              _line('Pairs found', '+${score.pairs}'),
              _line('Streaks', '+${score.streaks}'),
              _line('Time left', '+${score.time}'),
              _line('Forgotten cards (${game.avoidableMisses})', '-${score.penalty}'),
              const SizedBox(height: 24),
              FilledButton(
                key: const Key('playAgain'),
                onPressed: onPlayAgain,
                child: const Text('Play again'),
              ),
              TextButton(onPressed: onChangeSetup, child: const Text('Change difficulty or theme')),
            ],
          ),
        ),
      ),
    );
  }

  Widget _line(String label, String value) => Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [Flexible(child: Text(label)), Text(value)],
      );
}

import 'package:flutter/material.dart';

import '../core/game_timer.dart';
import 'game_controller.dart';

/// Time, moves, pairs and par above the board.
class Hud extends StatelessWidget {
  const Hud({super.key, required this.controller});

  final GameController controller;

  @override
  Widget build(BuildContext context) {
    final game = controller.game;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
      child: Row(
        children: [
          Expanded(
            child: ValueListenableBuilder<int>(
              valueListenable: controller.seconds,
              builder: (context, seconds, _) => _Stat(
                name: 'Time',
                value: formatElapsed(Duration(seconds: seconds)),
              ),
            ),
          ),
          Expanded(child: _Stat(name: 'Moves', value: '${game.moves}')),
          Expanded(child: _Stat(name: 'Pairs', value: '${game.matchedPairs}/${game.pairCount}')),
          Expanded(
            child: Tooltip(
              message: 'Average moves for a player with perfect memory',
              child: _Stat(name: 'Par', value: controller.par.toStringAsFixed(1)),
            ),
          ),
        ],
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat({required this.name, required this.value});

  final String name;
  final String value;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return MergeSemantics(
      child: Column(
        children: [
          Text(name, style: text.labelMedium),
          Text(value, key: Key('stat-$name'), style: text.titleLarge),
        ],
      ),
    );
  }
}

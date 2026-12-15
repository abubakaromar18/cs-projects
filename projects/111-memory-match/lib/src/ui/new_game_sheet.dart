import 'package:flutter/material.dart' hide CardTheme;

import '../core/best_results.dart';
import '../core/deck.dart';
import '../core/difficulty.dart';
import '../core/game_timer.dart';

typedef GameSetup = ({Difficulty difficulty, CardTheme theme});

/// Asks for difficulty and theme. Completes with null if dismissed.
Future<GameSetup?> showNewGameSheet(
  BuildContext context, {
  required Difficulty difficulty,
  required CardTheme theme,
  required BestResult? Function(Difficulty) bestFor,
}) =>
    showModalBottomSheet<GameSetup>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (_) => _NewGameSheet(difficulty: difficulty, theme: theme, bestFor: bestFor),
    );

class _NewGameSheet extends StatefulWidget {
  const _NewGameSheet({required this.difficulty, required this.theme, required this.bestFor});

  final Difficulty difficulty;
  final CardTheme theme;
  final BestResult? Function(Difficulty) bestFor;

  @override
  State<_NewGameSheet> createState() => _NewGameSheetState();
}

class _NewGameSheetState extends State<_NewGameSheet> {
  late Difficulty _difficulty = widget.difficulty;
  late CardTheme _theme = widget.theme;

  String get _bestLine {
    final best = widget.bestFor(_difficulty);
    if (best == null) return 'No best result yet';
    return 'Best: ${best.score} points · ${best.moves} moves · ${formatElapsed(best.time)}';
  }

  @override
  Widget build(BuildContext context) => SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(24, 0, 24, 24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('New game', style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 16),
              SegmentedButton<Difficulty>(
                showSelectedIcon: false,
                segments: [
                  for (final d in Difficulty.values) ButtonSegment(value: d, label: Text(d.label)),
                ],
                selected: {_difficulty},
                onSelectionChanged: (s) => setState(() => _difficulty = s.single),
              ),
              const SizedBox(height: 8),
              Text('${_difficulty.cards} cards. $_bestLine', key: const Key('setupSummary')),
              const SizedBox(height: 16),
              SegmentedButton<CardTheme>(
                showSelectedIcon: false,
                segments: [
                  for (final t in CardTheme.values) ButtonSegment(value: t, label: Text(t.label)),
                ],
                selected: {_theme},
                onSelectionChanged: (s) => setState(() => _theme = s.single),
              ),
              const SizedBox(height: 24),
              FilledButton(
                key: const Key('start'),
                onPressed: () =>
                    Navigator.of(context).pop((difficulty: _difficulty, theme: _theme)),
                child: const Text('Start'),
              ),
            ],
          ),
        ),
      );
}

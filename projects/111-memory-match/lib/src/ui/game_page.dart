import 'dart:async';

import 'package:flutter/material.dart';

import '../core/game.dart';
import 'board.dart';
import 'game_controller.dart';
import 'hud.dart';
import 'new_game_sheet.dart';
import 'results_panel.dart';

class GamePage extends StatefulWidget {
  const GamePage({super.key, required this.controller});

  final GameController controller;

  @override
  State<GamePage> createState() => _GamePageState();
}

class _GamePageState extends State<GamePage> with WidgetsBindingObserver {
  GameController get _controller => widget.controller;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// Stops the clock when the app goes to the background. Coming back does not
  /// resume by itself: the player does that when ready.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed) _controller.pause();
  }

  Future<void> _openNewGameSheet() async {
    final wasPlaying = _controller.game.phase == GamePhase.playing;
    _controller.pause(); // choosing options should not cost time
    final choice = await showNewGameSheet(
      context,
      difficulty: _controller.difficulty,
      theme: _controller.theme,
      bestFor: _controller.bestFor,
    );
    if (!mounted) return;
    if (choice != null) {
      _controller.newGame(difficulty: choice.difficulty, theme: choice.theme);
    } else if (wasPlaying) {
      _controller.resume();
    }
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: _controller,
        builder: (context, _) {
          final phase = _controller.game.phase;
          return Scaffold(
            appBar: AppBar(
              title: const Text('Memory Match'),
              actions: [
                if (phase == GamePhase.playing)
                  IconButton(
                    key: const Key('pause'),
                    tooltip: 'Pause',
                    onPressed: _controller.pause,
                    icon: const Icon(Icons.pause),
                  ),
                IconButton(
                  key: const Key('newGame'),
                  tooltip: 'New game',
                  onPressed: () => unawaited(_openNewGameSheet()),
                  icon: const Icon(Icons.refresh),
                ),
              ],
            ),
            body: SafeArea(
              child: Column(
                children: [
                  Hud(controller: _controller),
                  Expanded(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: _buildBody(phase),
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      );

  Widget _buildBody(GamePhase phase) {
    if (_controller.showResults) {
      return ResultsPanel(
        controller: _controller,
        onPlayAgain: _controller.newGame,
        onChangeSetup: () => unawaited(_openNewGameSheet()),
      );
    }
    if (phase == GamePhase.paused) {
      // The board is removed, not just covered, so pausing cannot be used to
      // study face-up cards with the clock stopped.
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Paused', style: Theme.of(context).textTheme.headlineMedium),
            const SizedBox(height: 16),
            FilledButton.icon(
              key: const Key('resume'),
              onPressed: _controller.resume,
              icon: const Icon(Icons.play_arrow),
              label: const Text('Resume'),
            ),
          ],
        ),
      );
    }
    // A new key per deal builds fresh cards. Otherwise face-up cards would
    // animate closed while already showing the next game's symbols.
    return Board(
      key: ValueKey(_controller.dealNumber),
      game: _controller.game,
      onTap: _controller.tapCard,
    );
  }
}

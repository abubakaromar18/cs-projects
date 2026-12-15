import 'dart:math';

import 'package:flutter/material.dart' hide CardTheme;
import 'package:flutter_test/flutter_test.dart';
import 'package:memory_match/memory_core.dart';
import 'package:memory_match/src/ui/app.dart';
import 'package:memory_match/src/ui/game_controller.dart';

/// Time that moves only when the test says so.
class FakeClock {
  Duration now = Duration.zero;
  Duration call() => now;
}

void main() {
  late FakeClock clock;
  late InMemoryResultStore store;
  late GameController controller;

  setUp(() {
    clock = FakeClock();
    store = InMemoryResultStore();
  });

  Future<void> pumpApp(WidgetTester tester, {Size size = const Size(400, 800)}) async {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      MemoryMatchApp(
        // The app disposes the controller when the tree is torn down.
        createController: () =>
            controller = GameController(store: store, clock: clock.call, random: Random(7)),
      ),
    );
    await tester.pump();
  }

  Finder card(int i) => find.byKey(ValueKey('card-$i'));

  Future<void> advance(WidgetTester tester, Duration d) async {
    clock.now += d;
    await tester.pump(d);
  }

  Future<void> flip(WidgetTester tester, int i) async {
    await tester.tap(card(i));
    await tester.pump();
    await advance(tester, const Duration(milliseconds: 300)); // the turn animation
  }

  int partnerOf(int i) {
    final game = controller.game;
    return List.generate(game.cardCount, (j) => j)
        .firstWhere((j) => j != i && game.symbolAt(j) == game.symbolAt(i));
  }

  int strangerTo(int i) => List.generate(controller.game.cardCount, (j) => j)
      .firstWhere((j) => j != i && j != partnerOf(i));

  String stat(WidgetTester tester, String name) =>
      tester.widget<Text>(find.byKey(Key('stat-$name'))).data!;

  Future<void> win(WidgetTester tester) async {
    for (var i = 0; i < controller.game.cardCount; i++) {
      if (controller.game.faceAt(i) != CardFace.down) continue;
      final partner = partnerOf(i);
      await flip(tester, i);
      await flip(tester, partner);
    }
    await advance(tester, controller.resultsDelay);
  }

  testWidgets('deals a face-down board', (tester) async {
    await pumpApp(tester);
    expect(find.byIcon(Icons.question_mark), findsNWidgets(12));
    expect(stat(tester, 'Time'), '0:00');
    expect(stat(tester, 'Par'), '9.2');
  });

  testWidgets('a wrong pair turns back after the delay', (tester) async {
    await pumpApp(tester);
    final other = strangerTo(0);
    await flip(tester, 0);
    expect(find.text(controller.game.symbolAt(0).emoji), findsOneWidget);
    await flip(tester, other);
    expect(stat(tester, 'Moves'), '1');

    await advance(tester, controller.mismatchDelay);
    await advance(tester, const Duration(milliseconds: 300));
    expect(find.byIcon(Icons.question_mark), findsNWidgets(12));
  });

  testWidgets('the timer runs, pauses and hides the board', (tester) async {
    await pumpApp(tester);
    expect(find.byKey(const Key('pause')), findsNothing); // nothing to pause yet
    await flip(tester, 0);
    await advance(tester, const Duration(seconds: 3));
    expect(stat(tester, 'Time'), '0:03');

    await tester.tap(find.byKey(const Key('pause')));
    await tester.pump();
    expect(card(0), findsNothing);
    await advance(tester, const Duration(minutes: 5));
    expect(stat(tester, 'Time'), '0:03');

    await tester.tap(find.byKey(const Key('resume')));
    await tester.pump();
    expect(card(0), findsOneWidget);
    await advance(tester, const Duration(seconds: 2));
    expect(stat(tester, 'Time'), '0:05');
  });

  testWidgets('leaving the app pauses the game', (tester) async {
    await pumpApp(tester);
    await flip(tester, 0);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    await tester.pump();
    expect(find.text('Paused'), findsOneWidget);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();
    expect(find.text('Paused'), findsOneWidget);
  });

  testWidgets('winning shows the score, saves it and can restart', (tester) async {
    await pumpApp(tester);
    await win(tester);
    expect(find.text('${controller.score!.total} points'), findsOneWidget);
    expect(find.byKey(const Key('newRecord')), findsOneWidget);
    expect(BestResults.decode(store.data)[Difficulty.easy]!.moves, 6);

    await tester.tap(find.byKey(const Key('playAgain')));
    await tester.pump();
    expect(find.byIcon(Icons.question_mark), findsNWidgets(12));
    expect(stat(tester, 'Moves'), '0');
  });

  testWidgets('the sheet changes difficulty and theme', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.byKey(const Key('newGame')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Hard'));
    await tester.tap(find.text('Food'));
    await tester.pump();
    await tester.tap(find.byKey(const Key('start')));
    await tester.pumpAndSettle();
    expect(find.byIcon(Icons.question_mark), findsNWidgets(36));
    expect(CardTheme.food.symbols, contains(controller.game.symbolAt(0)));
  });

  testWidgets('the hard board fits phones and wide windows', (tester) async {
    for (final size in const [Size(320, 568), Size(844, 390), Size(1600, 900)]) {
      await pumpApp(tester, size: size);
      controller.newGame(difficulty: Difficulty.hard);
      await tester.pump();
      expect(tester.takeException(), isNull); // no overflow
      expect(card(35), findsOneWidget);
      await tester.pumpWidget(const SizedBox()); // dispose before the next size
    }
  });

  testWidgets('screen readers hear the state but not the hidden symbol', (tester) async {
    final semantics = tester.ensureSemantics();
    await pumpApp(tester);
    expect(find.bySemanticsLabel('Card 1, face down'), findsOneWidget);
    await flip(tester, 0);
    expect(
      find.bySemanticsLabel('Card 1, ${controller.game.symbolAt(0).name}'),
      findsOneWidget,
    );
    semantics.dispose();
  });
}

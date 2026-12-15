# Memory Match

A card-flipping memory game in **Dart (Flutter)**. Turn two cards at a time, find all the pairs, and
beat the clock. It has three board sizes, three themes, a pausable timer, saved best results, and a
**par**: the average number of moves a player with perfect memory would need on that board.

| Difficulty | Cards | Par (moves) | Par time |
|---|---|---|---|
| Easy | 12 | 9.2 | 0:45 |
| Medium | 20 | 15.6 | 1:30 |
| Hard | 36 | 28.5 | 3:30 |

## How it plays

- The clock starts on the first flip, not when the cards are dealt.
- Two wrong cards turn back after 0.9 s. If you are faster, just tap the next card.
- Pausing (or leaving the app) stops the clock and removes the board, so you can't study it for free.
- The score is 100 per pair, plus growing bonuses for streaks and for time left, minus 30 for each
  **avoidable** miss. A miss is avoidable only if you had already seen the card you needed, or had
  already seen that the second card was something else. Blind bad luck costs nothing.

## CS concepts demonstrated

- **Finite state machine** – `MemoryGame` moves through `ready → playing ⇄ paused → won`. Flips that
  make no sense return `ignored`, so double taps can't corrupt a game.
- **Unbiased shuffling** – Fisher–Yates with an injectable seeded `Random`. A chi-squared test checks
  that all 24 orders of 4 items come up equally often.
- **Dynamic programming on probabilities** – `expectedPerfectMoves` computes par exactly in O(n²) time
  and O(n) space. Its state is (unseen cards, how many of their partners are already known).
- **Simulation and exhaustive checking** – `PerfectPlayer` plays real games. The DP is tested against
  the true average over *every* board of up to 6 pairs (10,395 boards), and against the published
  asymptote (3 − 2 ln 2)n + 7/8 − 2 ln 2 ≈ 1.61n.
- **Time without drift** – `GameTimer` stores when it started on a monotonic clock instead of counting
  ticks. The UI ticker only refreshes the display.
- **Dependency injection** – clock, random source and storage are passed in, so tests never sleep.
- **Layout as optimisation** – `bestGridLayout` tries every column count and keeps the one with the
  largest cards, so any window shape works without scrolling.
- **Accessibility** – cards announce "Card 3, face down" or "Card 3, fox, matched", and the flip
  animation is skipped when the system asks for reduced motion.

## Layout

```
lib/
  main.dart
  memory_core.dart          Exports the pure-Dart core
  src/core/                 No Flutter imports
    game.dart               Rules and state machine
    game_timer.dart         Pausable stopwatch with injectable clock
    deck.dart               Themes, Fisher–Yates, dealing
    scoring.dart            Itemised score and stars
    perfect_player.dart     Perfect-memory player and the exact par
    grid_layout.dart        Grid shape search
    best_results.dart       Records and tolerant JSON decoding
    difficulty.dart
  src/ui/                   Widgets, plus GameController (ChangeNotifier)
test/core/                  Unit tests (38)
test/widget/                Widget tests (8)
tool/
  play.dart                 Play in a terminal
  simulate.dart             Par vs. simulation table
  run_core_tests.sh         Core tests on a bare Dart SDK
  vm_test_shim/             Small flutter_test stand-in used by that script
```

## Build, run, test

You need Flutter 3.22 or newer. The platform folders are generated and git-ignored.

```bash
cd projects/111-memory-match
flutter create . --project-name memory_match --platforms=android,ios,web,macos,windows,linux
rm -f test/widget_test.dart   # the template's counter test, if it was created
flutter pub get

flutter run                   # a phone, an emulator, or e.g. -d chrome
flutter test                  # unit + widget tests
flutter analyze
```

With only the Dart SDK installed:

```bash
./tool/run_core_tests.sh      # strict analysis + core tests
dart tool/play.dart --medium  # play in the terminal
dart tool/simulate.dart       # compare par with simulated games
```

### Test status

- **Core tests (`test/core/`, 38 tests): passing** on Dart 3.14.3 through `tool/run_core_tests.sh`,
  with no issues from `dart analyze` under strict casts, inference and raw types.
- **The Flutter UI and its widget tests (`test/widget/`, 8 tests) have not been compiled or run.**
  The Flutter SDK could not be downloaded in the environment where this was built. Run `flutter test`
  to check them.

## Example

```
$ dart tool/simulate.dart
difficulty  pairs  exact par  simulated  asymptote  min..max   (20000 games each)
Easy            6      9.162      9.164      9.171  6..11
Medium         10     15.622     15.623     15.626  12..18
Hard           18     28.533     28.522     28.535  24..32
```

```
$ dart tool/play.dart --seed 4
Seed 4. Type a card number to flip it, or q to quit.
...
> 1
Card 1 is pig: firstCard
pig        [2]        [3]        [4]
[5]        [6]        [7]        [8]
[9]        [10]       [11]       [12]

> 2
Card 2 is unicorn: mismatch
```

## Ideas for extensions

- Two-player mode, where a match earns another turn.
- A computer opponent with imperfect memory that forgets cards after a few moves.
- A daily board, seeded from the date, with a shareable result.
- Saving an unfinished game so it survives the app being closed.
- Themes made from the player's own photos.

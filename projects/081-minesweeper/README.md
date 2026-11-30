# Minesweeper (Java / Swing)

A complete desktop Minesweeper: a custom-painted Swing board, the three classic
difficulty levels plus custom boards, a mine counter, a timer, a reset face, flags,
chording, and a guaranteed-safe first click. The game model is UI-independent, so the
same engine also drives a console mode and the unit tests.

## Features

- **Beginner** 9×9 / 10 mines, **Intermediate** 16×16 / 40, **Expert** 16×30 / 99, or **Custom**.
- **Flood-fill reveal**: clicking a cell with no neighbouring mines opens the whole empty region and its numbered border.
- **Safe first click**: mines are placed *after* the first click, avoiding that cell and its eight neighbours, so every game opens with an area.
- **Flags & chording**: right-click (or Ctrl+click) to flag; click an open number whose flags match it to reveal all its other neighbours.
- Mine counter, 0–999 s timer, win/loss face, misplaced flags crossed out on a loss.
- `--seed` for reproducible boards and a `--text` console mode (used automatically when there is no display).

## Key CS concepts

| Concept | Where |
|---|---|
| Flood fill as **breadth-first search** with an explicit queue (no recursion, so a 99×99 empty board can't overflow the stack; cells are marked on enqueue so each is visited once) | `Board.floodReveal` |
| **Partial Fisher–Yates shuffle** for uniform random mine placement in O(cells) | `Board.placeMines` |
| **Lazy initialisation** (mines placed on first move) | `Board.reveal` |
| Finite **state machine** for the game lifecycle (`READY → PLAYING → WON/LOST`) | `GameState` |
| **Model–view separation**: one model, two views (Swing and text) | `Board` vs `BoardPanel` / `ConsoleGame` |
| Custom **2D rendering** in `paintComponent` instead of hundreds of `JButton`s | `BoardPanel` |
| Swing **event-dispatch thread** & `javax.swing.Timer` for a non-blocking clock | `MinesweeperFrame` |
| Validated immutable value types with Java `record`s | `Difficulty`, `Main.Options` |

## Project layout

```
src/main/java/dev/csprojects/minesweeper/
  Difficulty.java        presets + validation of custom boards
  GameState.java         READY / PLAYING / WON / LOST
  Cell.java              per-square state
  Board.java             game model: placement, flood fill, flags, chording, win/loss
  TextRenderer.java      board -> text
  ConsoleGame.java       text front-end
  BoardPanel.java        custom-painted Swing grid + mouse handling
  MinesweeperFrame.java  window, menus, mine counter, face button, timer
  Main.java              CLI parsing and launch
src/test/java/...        JUnit 5 tests (model, CLI, console game)
```

## Build, run, test

Requires JDK 17+.

```bash
make test               # mvn test
make build              # target/minesweeper.jar
java -jar target/minesweeper.jar --difficulty expert
make run ARGS="--difficulty intermediate"
make run-text           # console version
```

**No Maven Central access?** The `offline-*` targets use plain `javac` plus the JUnit
console jar from `/usr/share/java` (`apt install junit5` provides it):

```bash
make offline-test
make offline-jar && java -jar target/minesweeper.jar
make offline-run ARGS="--text --seed 42"
```

### Options

```
--difficulty, -d beginner|intermediate|expert
--custom ROWSxCOLSxMINES     e.g. --custom 12x20x40
--seed N                     reproducible mine layout
--text, -t                   console mode
```

### Controls

| Action | Mouse | Console |
|---|---|---|
| Reveal | left-click | `r ROW COL` |
| Flag / unflag | right-click or Ctrl+click | `f ROW COL` |
| Chord | left-click an open number | `c ROW COL` |
| New game | F2 or the face button | — |

## Example (console mode)

```
$ java -jar target/minesweeper.jar --text --seed 42
Beginner (9x9, 10 mines) - commands: r ROW COL | f ROW COL | c ROW COL | q
> r 4 4
     0 1 2 3 4 5 6 7 8
  0  # # # 1 . 1 # # #
  1  # # # 1 . 1 # # #
  2  # # # 1 . 2 # # #
  3  # # # 1 . 1 # # #
  4  # # # 1 . 1 # # #
  5  # # # 1 1 1 # # #
  6  # # # # # # # # #
  7  # # # # # # # # #
  8  # # # # # # # # #
Mines left: 10   State: PLAYING
```

Legend: `#` hidden, `F` flag, `.` empty, `1`–`8` neighbour count, `*` mine, `X` the mine you hit.

## Tests

25 JUnit 5 tests cover adjacency counts, exact flood-fill output, a 99×99 flood fill
(stack-safety), first-click safety across several seeds, exact mine counts, seed
reproducibility, flag rules, chording (including a wrong flag detonating), win/loss
transitions, difficulty validation, CLI parsing and a scripted console game. The
Swing layer was smoke-tested under Xvfb.

## Possible extensions

- Persist best times per difficulty with `java.util.prefs.Preferences`.
- "No-guess" mode: regenerate layouts until a constraint solver can clear them without guessing.
- A hint button backed by a simple solver (single-cell and subset rules).
- Hexagonal or toroidal (wrap-around) boards.
- Keyboard-only play with a movable cursor.

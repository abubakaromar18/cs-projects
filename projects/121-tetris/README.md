# 121 · Tetris

A guideline-style Tetris in C++17 with an SFML 2 frontend. It has the
**Super Rotation System** (SRS) with wall kicks, a **ghost piece**, hold, a
five-piece next queue fed by a 7-bag randomizer, levels with the guideline
speed curve, lock delay with move reset, T-spin detection (full and mini),
back-to-back and combo scoring, and DAS/ARR key handling.

The rules live in a small library (`tetris_core`) with no dependency on SFML.
The game window is a thin layer over it. That split means every rule (kicks,
lock delay, scoring, game over) is covered by fast, deterministic unit tests.

```text
  HOLD      +--------------------+    NEXT
  [L]       |                    |     S
            |                    |     I
  SCORE     |        ::::        |     Z     :: = ghost piece
  212       |        ::::  []    |     T
  LEVEL     |    []  []    [][]  |     J
  1         |  [][][][][]  [][]  |
            +--------------------+
```

`tetris --screenshot out.png` renders a scripted position to a PNG
offscreen, which is how the renderer was checked on a headless machine.

## Key CS concepts

| Concept | Where |
|---|---|
| **Rotation as a coordinate transform**: each piece sits in an N×N box, and rotating 90° clockwise maps `(x, y) → (N−1−y, x)`. All 28 shape states are derived from the 7 spawn shapes, so they are consistent by construction | `src/piece.cpp` |
| **SRS wall kicks**: a rotation tries the in-place state, then up to four table offsets that depend on the piece family and the transition (0→R, R→2, …). The first that fits wins. The I piece has its own table and O never kicks. A test checks that every reverse transition's kicks are the negation of the forward ones | `src/srs.cpp` |
| **Collision as a single predicate**: the board treats anything outside the grid as blocked, so walls, floor, kicks and T-spin corner checks all reduce to `Board::blocked(x, y)` | `include/tetris/board.hpp` |
| **In-place compaction**: clearing lines is one bottom-up pass with read and write cursors, O(width × height), with no temporary grid | `Board::clearFullRows` |
| **7-bag randomizer**: shuffle a bag of all seven pieces (Fisher–Yates via `std::shuffle`) and deal from it. This caps the gap between two I pieces at 12 and is seeded so games can be replayed | `src/randomizer.cpp` |
| **State machine & timers**: Playing/Paused/GameOver states, gravity and lock-delay timers advanced by `update(dt)`. The rules never read a clock, so tests drive time exactly | `src/game.cpp` |
| **Lock delay with move reset**: moving or rotating while grounded restarts the 0.5 s timer, at most 15 times per piece unless it reaches a new lowest row. This stops a piece being spun forever | `Game::afterSuccessfulMove` |
| **T-spin detection (3-corner rule)**: the last move was a rotation, and 3 of the 4 corners of the T's box are filled. It is a full T-spin if both corners on the pointing side are filled, or the rotation needed the last kick; otherwise it is a mini | `Game::detectTSpin` |
| **Fixed-timestep game loop**: the window loop builds up real time and steps the simulation at 120 Hz, separately from the frame rate | `app/main.cpp` |
| **DAS/ARR input model**: a pure class that turns held/released plus elapsed time into a number of moves | `include/tetris/autorepeat.hpp` |
| **Bitmap font rendering**: a built-in 3×5 pixel font drawn with rectangles, so the game ships no font or image files | `src/pixel_font.cpp`, `app/renderer.cpp` |

## Rules implemented

- 10 × 20 visible field, plus 2 hidden rows where pieces spawn.
- SRS rotation (clockwise and counter-clockwise) with the full guideline kick
  tables.
- Ghost piece, hold (once per piece), 5-piece preview.
- Gravity: `(0.8 − (level−1)·0.007)^(level−1)` seconds per row. Level goes up
  every 10 lines, and `--level` sets the starting level.
- Scoring (× level): single 100, double 300, triple 500, Tetris 800; T-spin
  400 / 800 / 1200 / 1600 for 0–3 lines; mini T-spin 100 / 200 / 400.
  Back-to-back Tetrises or line-clearing T-spins get ×1.5. Combos add 50 ×
  combo × level. Soft drop scores 1 per row and hard drop 2 per row.
- Game over on *block out* (a new piece overlaps the stack) or *lock out* (a
  piece locks entirely above the visible field).

## Controls

| Key | Action |
|---|---|
| ← / → | Move (167 ms DAS, 33 ms ARR) |
| ↓ | Soft drop |
| Space | Hard drop |
| ↑ or X | Rotate clockwise |
| Z or Ctrl | Rotate counter-clockwise |
| C or Shift | Hold |
| P or Esc | Pause |
| R | Restart |

## Build, run, test

You need a C++17 compiler, CMake 3.16+ and SFML 2.5 or newer (2.x) for the
game. The core library and tests need only the compiler.

```bash
# Debian/Ubuntu: sudo apt install build-essential cmake libsfml-dev
# macOS:         brew install cmake sfml@2

make test          # configure, build, run the unit tests
make run           # play
./build/tetris --level 5 --seed 42      # start faster, fixed piece order
./build/tetris --screenshot board.png   # offscreen render, then exit
```

Without `make`:

```bash
cmake -S . -B build && cmake --build build -j
cd build && ctest --output-on-failure    # or ./build/tetris_tests [name-filter]
```

If SFML is missing, CMake prints a warning and still builds the library and
tests. Use `-DTETRIS_BUILD_GAME=OFF` to skip the game on purpose.

### Test output

```text
ok   i_piece_kicks_off_the_left_wall
ok   t_piece_kicks_up_off_the_floor
ok   seven_bag_bounds_droughts
ok   lock_resets_are_limited
ok   back_to_back_tetris_with_combo
ok   t_spin_double_is_detected_and_scored
ok   t_spin_mini_when_a_front_corner_is_open
ok   locking_entirely_above_the_field_ends_the_game
...
53/53 tests passed
```

The 53 tests come with a tiny self-registering test harness
(`tests/test_framework.hpp`), so there is nothing extra to download. They also
pass under `-fsanitize=address,undefined`.

## Project layout

```text
include/tetris/   piece, board, srs, randomizer, scoring, game, autorepeat, pixel_font
src/              core library implementation (no SFML)
app/              SFML window, input loop, renderer
tests/            unit tests and the mini test harness
```

## Possible extensions

- Sound effects and music with `sfml-audio`.
- Persist the high score and settings (DAS/ARR, key bindings) to a config file.
- Game modes: 40-line sprint with a timer, 2-minute ultra, or a garbage-rising
  survival mode.
- Replays: record the seed plus timestamped inputs. The rules are
  deterministic, so replaying them reproduces the game exactly.
- A bot: search all placements of the current and held piece and score each
  board by height, holes and bumpiness. The pure `Game` API makes this easy
  to plug in.
- Line-clear animations and "spin" visual effects.

# N-Queens Visualizer

Watch a backtracking search solve the **N-Queens puzzle** in your terminal, one decision at a time.
Place N queens on an N×N chessboard so that no two share a row, column, or diagonal. The program
shows every square it tries, every conflict (and which queen caused it), every placement, and
every backtrack, until it finds a solution or all of them.

Pure Python standard library; `pytest` is the only test dependency.

## Key CS concepts

- **Backtracking / depth-first search**: build a partial solution row by row and undo the last choice as soon as a row has no safe square.
- **Pruning**: an attacked square is rejected right away, so whole subtrees are never explored. For n = 8 the search tries 15,720 squares, while brute force would try 8⁸ ≈ 16.7 million placements.
- **O(1) conflict checks**: three sets track used columns, `/` diagonals (`row + col`) and `\` diagonals (`row - col`).
- **Generators as event streams**: `solve_steps()` yields `Step` events, so the algorithm stays separate from rendering. The CLI animates them, `stats` counts them, and the tests check them.
- **Iterative DFS with an explicit stack** (`next_col[row]`), so there is no recursion limit and the generator can be paused at any step.
- **Bitmask search**: `count_solutions()` uses the classic bit-twiddling solver (`avail & -avail` picks the lowest free square) for fast counting.

## Layout

```
src/nqueens/
  solver.py   backtracking generator, bitmask counter, validity helpers
  render.py   pure functions that turn a Step into a text board
  cli.py      argparse CLI (animate / solutions / count / stats)
tests/        pytest suite (43 tests)
```

## Build, run, test

```bash
make install              # pip install -e '.[test]'  (optional)
make test                 # python3 -m pytest -q

# Without installing:
PYTHONPATH=src python3 -m nqueens animate 6            # animate until the first solution
PYTHONPATH=src python3 -m nqueens animate 5 --all --delay 0.05
PYTHONPATH=src python3 -m nqueens animate 8 --no-clear --delay 0 --max-steps 40
PYTHONPATH=src python3 -m nqueens solutions 6 --limit 2
PYTHONPATH=src python3 -m nqueens count 12
PYTHONPATH=src python3 -m nqueens stats 8
```

After `make install`, the `nqueens` command is on your PATH.

Board legend: `Q` queen · `?` square being tried · `x` attacked square · `!` queen attacking it.
Colors turn on automatically in a terminal (`--color always|never|auto`).

## Example output

```
step 4: conflict row 1, col 0 (attacked by (0,0))
  0 1 2 3
0 ! . . .
1 x . . .
2 . . . .
3 . . . .

step 57: SOLUTION [1, 3, 0, 2]
  0 1 2 3
0 . Q . .
1 . . . Q
2 Q . . .
3 . . Q .
```

```
$ nqueens stats 8
n = 8
  try            15720
  conflict       13664
  place           2056
  backtrack       2056
  solution          92
  squares tried 15720 vs 16777216 brute-force placements
```

## Tests

The suite checks solution counts against OEIS A000170 for n = 1..10, compares the solutions
with a brute-force permutation search for n ≤ 7, checks event-stream invariants (board depth,
equal numbers of places and backtracks, correct attackers for each conflict), and covers
rendering and every CLI subcommand.

## Possible extensions

- Symmetry reduction: count only distinct solutions under the 8 rotations and reflections of the board (n = 8 has 12).
- Heuristics such as min-conflicts local search, compared with backtracking on large n.
- A curses or web (canvas) front end driven by the same `solve_steps()` stream.
- Export the search tree as Graphviz DOT to visualize the pruned branches.
- Generalize to other constraint problems (Sudoku, graph coloring) with the same event model.

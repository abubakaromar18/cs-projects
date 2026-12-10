# Game of Life (Haskell)

Conway's Game of Life on a truly **infinite grid**, written in Haskell. The board is stored as a set of live cells, so patterns never hit an edge: gliders fly forever and memory grows with the population, not with the area covered. The `life` command animates patterns in the terminal, can find a pattern's period and speed, and reads and writes the standard `.rle` and `.cells` pattern formats.

```
$ life gosper-gun --final -n 120 -w 50 -H 24
gen 120  pop 56  rule B3/S23  box (0,0)..(47,34)
  ▀▀        █   ▀ █▀    ▀ █
             ▀▄▄ ▀
                         ▀▄▄
                         ▀▀

                                ▀▄█
                                 ▀

                                        ▄
                                        ▄█▀
```

## Features

- Unbounded sparse board (`Data.Set` of coordinates); no wrap-around, no fixed size
- 13 built-in patterns: glider, blinker, block, beacon, toad, pulsar, pentadecathlon, LWSS, R-pentomino, diehard, acorn, Gosper glider gun, and the HighLife replicator
- Any **life-like rule** in B/S notation (`--rule B36/S23` for HighLife, `B3/S12345` for Maze, …)
- Terminal animation with a camera that stays still for oscillators and follows spaceships when they leave the view
- Half-block rendering (`▀▄█`) packs two cells into each character so cells look square; `--ascii` for plain `#`/`.`
- `--analyze` finds still lifes, oscillator periods, spaceship velocities (e.g. `c/4`) and extinction times
- Load `.rle` / `.cells` files; export any generation as RLE or plaintext

## CS concepts demonstrated

| Concept | Where |
|---|---|
| **Sparse representation**: only live cells are stored, so the "infinite" plane costs O(population) | `Life.Board` |
| **Neighbour counting by scatter**: each live cell votes for its 8 neighbours into a `Map`, making a step O(n log n) in the population instead of O(area) | `Life.stepWith` |
| **Laziness**: `generations` is an infinite list built with `iterate`; the CLI just takes as many as it needs | `Life.generations`, `app/Main.hs` |
| **Cycle detection with canonical forms**: shapes are normalised to their bounding box and kept in a map, so a repeat that has *moved* is recognised as a spaceship | `Life.detectPeriod`, `Life.normalize` |
| **Cellular automata**: life-like B/S rules as data, so the same engine runs HighLife, Seeds, Maze… | `Life.Rule`, `Life.parseRule` |
| **Parsing and serialisation**: hand-written RLE run-length decoder/encoder and plaintext parser with error reporting via `Either` | `Patterns.hs` |
| **Property-based testing**: QuickCheck checks the fast step against a brute-force reference, plus translation/mirror symmetry, the "speed of light" bound and format round trips | `test/Spec.hs` |
| **Pure core, thin IO shell**: all logic is pure; only `Main` touches the terminal | `src/` vs `app/` |

## Project layout

```
game-of-life.cabal   cabal package (library + executable + test suite)
Makefile             build/test with plain ghc, no Hackage index needed
src/Life.hs          board, rules, stepping, period detection
src/Patterns.hs      pattern library, RLE and plaintext formats
src/Render.hs        viewport, camera and text rendering
app/Main.hs          command-line interface
test/Spec.hs         HUnit unit tests + QuickCheck properties
patterns/            sample .rle and .cells files
```

## Build, run and test

Needs GHC (tested with 9.4) and the `containers`, `HUnit` and `QuickCheck` packages. On Debian/Ubuntu: `apt install ghc libghc-hunit-dev libghc-quickcheck2-dev`.

```sh
make            # builds bin/life
make test       # builds and runs bin/life-test
make run ARGS="pulsar -n 60"
```

Or with cabal:

```sh
cabal build
cabal test
cabal run life -- acorn -n 500
```

### Usage

```
usage: life [PATTERN | FILE] [options]

  -n, --gens N      generations to run (default 200)
  -d, --delay MS    milliseconds between frames (default 80)
  -w, --width N     viewport width in cells (default 60)
  -H, --height N    viewport height in cells (default 30)
  -r, --rule B/S    override the rule, e.g. B36/S23
      --ascii       draw with # and . instead of block characters
      --final       print only the generation after N steps
      --analyze     report period / spaceship speed / extinction
      --rle         print the pattern after N steps as RLE
      --cells       print the pattern after N steps as plaintext
  -l, --list        list built-in patterns
```

### Examples

```
$ life glider --analyze -n 20
rule B3/S23, 5 cells, searching 20 generations
spaceship with period 4, moving (1,1) per period (speed c/4)

$ life lwss --analyze -n 20
spaceship with period 4, moving (-2,0) per period (speed c/2)

$ life diehard --analyze
dies out at generation 130

$ life patterns/copperhead.rle --analyze -n 30
spaceship with period 10, moving (0,-1) per period (speed c/10)

$ life patterns/queen-bee.cells --analyze -n 60
oscillator with period 30

$ life glider --final -n 4 --ascii -w 8 -H 6
gen 4  pop 5  rule B3/S23  box (1,1)..(3,3)
........
........
....#...
.....#..
...###..
........

$ life glider -n 8 --rle
x = 3, y = 3, rule = B3/S23
bo$2bo$3o!
```

Animate anything with just `life acorn -n 1000` (Ctrl-C to stop). `life replicator` runs under HighLife automatically.

### Tests

`make test` runs 36 unit tests (periods of known oscillators, glider and LWSS velocities, diehard dying at generation 130, R-pentomino reaching 116 cells at generation 1103, the HighLife replicator doubling, rule/RLE/plaintext parsing, rendering, camera behaviour) and 7 QuickCheck properties with 300 random boards each.

## Possible extensions

- **Hashlife**: memoised quadtrees to jump billions of generations for patterns like the glider gun
- Interactive editing: move a cursor, toggle cells, pause/step with raw terminal input
- Generations / multi-state rules (Brian's Brain, Wireworld) and B0 rules with an alternating background
- Bounded torus mode for comparison with the infinite board
- Pattern census: identify and count the still lifes and oscillators left in the ash after a soup settles
- Export an animation as SVG or GIF frames

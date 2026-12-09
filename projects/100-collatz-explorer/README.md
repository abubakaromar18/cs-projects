# Collatz Explorer

A dependency-free Go command-line tool for exploring the **Collatz (3n + 1) problem**: print and plot trajectories, compute per-number statistics, scan large ranges in parallel, find record holders, and export SVG charts.

```
T(n) = n / 2     if n is even
T(n) = 3n + 1    if n is odd
```

The conjecture says that repeating `T` from any positive integer eventually reaches 1. It has been checked for enormous ranges but never proven.

## Features

| Command | What it does |
|---|---|
| `seq N` | Prints the full trajectory `N → … → 1` |
| `seq -chart [-log] N` | Draws the trajectory as a terminal chart (linear or log10 axis) |
| `stats N` | Total steps, stopping time, peak value and where it occurs, expansion ratio, odd/even step counts |
| `range LO HI` | Scans every start in the range across goroutines: mean steps, longest trajectory, highest peak, top-K list, delay and path records, step-count histogram |
| `svg [-o FILE] [-log] N` | Writes a standalone SVG line chart of the trajectory |

## CS concepts demonstrated

- **Overflow-safe arithmetic.** `Next` uses `math/bits.Mul64` and `Add64` to detect when `3n + 1` would exceed `uint64`, so it returns `ErrOverflow` instead of silently wrapping.
- **Memoization and dynamic programming.** `StepCounter` caches the total stopping time of every value below a limit. A query walks forward until it hits a cached value, then unwinds the recorded path to fill in the cache. On the 1–100,000 scan, most trajectories end after only a few fresh steps.
- **Data-parallel work splitting.** `Scan` divides the range into contiguous chunks, one per goroutine. Each worker owns its own cache and writes to its own part of the results slice, so the hot loop needs no locks or channels. A short sequential pass then computes the records and aggregates.
- **Streaming versus materialized computation.** `Analyze` computes statistics in O(1) memory. `Sequence` builds the full slice only when it is needed for printing or plotting.
- **Downsampling that keeps the extremes.** The terminal chart groups samples into columns and keeps each column's maximum, so the sharp spikes typical of Collatz trajectories are not averaged away.
- **Table-driven and cross-checked tests.** Known values from OEIS (A006577 steps, A025586 peaks, A006877 delay records) are checked, and the memoized and parallel paths are cross-checked against the naive implementation.

## Build, run and test

Requires Go 1.22 or newer. It uses only the standard library.

```sh
make build              # → bin/collatz
make run N=97           # log-scale terminal chart of 97
make test               # go test -race ./...
make bench              # benchmark a 100k-value scan
make cover              # coverage report
```

You can also call `go run` directly:

```sh
go run ./cmd/collatz stats 27
go run ./cmd/collatz range -workers 8 -top 5 1 1_000_000
go run ./cmd/collatz svg -log -o 27.svg 27
```

Numbers can contain `_` separators (`1_000_000`).

## Example output

```
$ collatz stats 27
start           27
total steps     111
stopping time   96
peak            9232 (at step 77, 341.9× start)
odd / even      41 / 70
```

```
$ collatz seq -chart -log -width 60 -height 10 27
Trajectory of 27 (111 steps)
9232 ┤                                    █   ██
     ┤                                  ██│ ██││█
     ┤                   ████   █  █ ███│││█│││││██ ██
     ┤        ██  █ █ ███││││███│██│ ││││││││││││││█││█
     ┤    ████││██│█│█││││││││││││││█││││││││││││││││││ █   █
     ┤ ███│││││││││││││││││││││││││││││││││││││││││││││█│ ██│█
     ┤█││││││││││││││││││││││││││││││││││││││││││││││││││█││││
     ┤││││││││││││││││││││││││││││││││││││││││││││││││││││││││██
     ┤││││││││││││││││││││││││││││││││││││││││││││││││││││││││││█
   2 ┤│││││││││││││││││││││││││││││││││││││││││││││││││││││││││││█
     └────────────────────────────────────────────────────────────
      step 0                                                   111
```

```
$ collatz range -top 3 -hist 8 1 100000
Scanned 100000 starting values in [1, 100000]
mean steps      107.54
most steps      77031 (350 steps)
highest peak    77671 (peak 1570824736)

Top 3 by steps:
  77031        350
  52527        339
  78791        337

Delay records:  1, 2, 3, 6, 7, 9, 18, 25, 27, 54, 73, 97, 129, 171, 231, ... , 52527, 77031
Path records:   1, 2, 3, 7, 15, 27, 255, 447, 639, 703, 1819, 4255, ... , 60975, 77671

Distribution of total steps:
   0-43   │■■■■■■■■■ 7825
  44-87   │■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■ 34467
  88-131  │■■■■■■■■■■■■■■■■■■■■■■■■■■■■ 24216
 132-175  │■■■■■■■■■■■■■■■■■■■■■■■■■■ 22452
 176-219  │■■■■■■■■■■ 8937
 220-263  │■■ 1730
 264-307  │■ 327
 308-351  │■ 46
```

On a 2-core container, the 100,000-value scan takes about 18 ms (`make bench`).

## Project layout

```
cmd/collatz/          CLI: argument parsing and output formatting (+ end-to-end tests)
internal/collatz/     the map, per-trajectory stats, memoized step counter, parallel scan
internal/chart/       terminal line chart, histogram and SVG renderer
```

## Possible extensions

- Use `math/big` so trajectories can go past 2⁶⁴, for exploring very large starts.
- Add the "shortcut" map `T(n) = (3n + 1) / 2` for odd n, and compare step counts.
- Use parity-vector and sieve tricks (for example, skipping n ≡ 2 (mod 4)) to speed up scans.
- Plot an interactive HTML scatter of steps against n with a zoomable canvas.
- Explore generalized maps such as `an + b` and look for non-trivial cycles (for example, 5n + 1).

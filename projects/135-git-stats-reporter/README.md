# Git Stats Reporter

A Go command-line tool that turns `git log` into a readable report: totals,
ranked contributors, file churn hotspots, and when work happens (by weekday,
hour and month). Output as text with ASCII bar charts, Markdown, or JSON.

It uses only the Go standard library and the `git` binary.

## Features

- **Summary**: commits, authors, files touched, lines added/deleted, date
  range, active days, longest daily commit streak, and a *bus factor*.
- **Top authors**: commits, share, lines added/deleted and active days. Commits
  are merged by email (case-insensitive), so a contributor who changed their
  display name is still one person.
- **Churn hotspots**: files ranked by lines added + deleted, with how many
  commits and distinct authors touched them. Renames (`src/{a => b}/x.go`)
  are credited to the new path.
- **Activity histograms**: weekday, hour of day and a monthly timeline (empty
  months filled in), bucketed in any time zone (`-tz`).
- **Filters**: `-since`, `-until`, `-rev`, `-author`, `-n`, path arguments,
  `-exclude` globs (for lockfiles and vendored code), and `-merges`.
- **Offline input**: `-input log.txt` (or `-` for stdin) analyzes saved
  `git log` output, so you can report on a repo you can't run git in.

## Key CS concepts

| Concept | Where |
|---|---|
| Stream parsing with a line scanner and a small state machine (header → numstat lines) | `internal/gitlog` |
| Unambiguous record framing with ASCII control separators (`0x1e`, `0x1f`) | `gitlog.Format` |
| Hash-map aggregation / group-by in one pass, then sorting with stable tie-breaks | `internal/stats` |
| Identity resolution (merging records by a normalized key) | `stats.identity` |
| Sort + linear scan for longest consecutive run (streaks) | `stats.LongestStreak` |
| Greedy prefix sum for the bus factor | `stats.BusFactor` |
| Time-zone-aware bucketing; computing calendar days without DST errors | `stats.Compute`, `daysBetween` |
| Sub-character rendering with Unicode eighth blocks | `report.Bar` |
| Separating I/O from pure logic so most code is testable without git | `run()`, `Parse`, `Compute` |
| Running a subprocess with a cancelable context and streamed stdout | `gitlog.Read` |

**Bus factor** here is the smallest number of top contributors who together
made at least half of the commits. A value of 1 means one person did most of
the work; if they left, much of the project's knowledge would go with them.

## Project layout

```
cmd/gitstats/        CLI: flags, filters, output selection
internal/gitlog/     run `git log --numstat` and parse it into []Commit
internal/stats/      aggregate commits into a Report (pure functions)
internal/report/     render a Report as text, Markdown or JSON
```

## Build, run, test

Requires Go 1.22+ and `git` on your PATH.

```sh
make build              # -> bin/gitstats
make test               # unit + integration tests
make race               # tests with the race detector
make cover              # coverage summary
make run                # report on the enclosing cs-projects repo
```

Or directly:

```sh
go run ./cmd/gitstats -repo /path/to/repo
go run ./cmd/gitstats -since "6 months ago" -tz America/Chicago -top 5
go run ./cmd/gitstats -format markdown -exclude "*.lock,vendor/*" > STATS.md
go run ./cmd/gitstats -format json -author alice | jq .summary
go run ./cmd/gitstats src/ docs/          # only changes under these paths

# Offline: save the log once, analyze it anywhere
git log --numstat --format=%x1e%H%x1f%an%x1f%ae%x1f%at%x1f%s > log.txt
go run ./cmd/gitstats -input log.txt
```

The tests include an integration test that creates a temporary repository
with fixed author dates and reads it back with real `git`. It is skipped if
`git` is not installed. All 26 tests pass, at 81–96% coverage per package.

## Example output

Run against this repository's last week of history:

```
Summary
=======
Commits         11
Authors         1
Files touched   268
Lines           +23676 / -11 (net +23665)
First commit    2026-12-21
Last commit     2026-12-26
Active days     6 of 6 (100%)
Longest streak  6 day(s)
Bus factor      1

Top authors
===========
  #  Author  Commits   Share   Added  Deleted  Days
  1  Claude       11  100.0%  +23676      -11     6

Churn hotspots
==============
  #  Churn  Commits  Authors  Path
  1    402        1        1  projects/134-rate-limiter-service/limiter/limiter_test.go
  2    386        1        1  projects/130-chip-8-emulator/src/cpu.rs
  3    379        1        1  projects/130-chip-8-emulator/src/asm.rs

Commits by weekday
==================
Mon ██████████████████████████████ 2
Tue ██████████████████████████████ 2
Wed ██████████████████████████████ 2
...
```

## Flags

| Flag | Default | Meaning |
|---|---|---|
| `-repo` | `.` | repository to analyze |
| `-since`, `-until` | | date limits, any format git accepts |
| `-rev` | `HEAD` | revision or range, e.g. `v1.0..main` |
| `-author` | | substring match on author name or email |
| `-exclude` | | comma-separated globs, matched on full path and base name |
| `-n` | `0` | only the N most recent commits |
| `-merges` | `false` | include merge commits |
| `-tz` | `Local` | time zone for day and hour buckets |
| `-format` | `text` | `text`, `markdown` or `json` |
| `-top` | `10` | rows in the author and file tables |
| `-width` | `30` | histogram bar width |
| `-input` | | read saved `git log` output (`-` = stdin) instead of running git |

## Possible extensions

- Honor `.mailmap` (or run `git log --use-mailmap`) for identity merging.
- Code ownership per directory with `git blame`, and a blame-based bus factor.
- "Coupled files": pairs that often change in the same commit.
- Churn over time per file, to spot code that keeps getting rewritten.
- An HTML report with a GitHub-style contribution heatmap.
- Concurrent analysis of several repositories, merged into one report.

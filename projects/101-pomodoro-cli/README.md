# Pomodoro CLI

A terminal Pomodoro timer in pure Python (no dependencies). It runs focus blocks with short and long breaks, draws a live progress bar, sends desktop notifications when a phase ends, and keeps a JSON Lines log you can query for stats and daily streaks.

```
$ pomodoro start --tag thesis
Pomodoro: 4 focus block(s). keys: [p]ause/resume  [s]kip  [q]uit
Focus        [#################-------------] 10:42
```

## Features

- Configurable work / short break / long break durations, and how often the long break comes
- Single-key controls while running: `p` pause/resume, `s` skip phase, `q` quit (Ctrl-C works too)
- Notifications through `notify-send` (Linux) or `osascript` (macOS), plus the terminal bell, with a silent fallback
- Every phase, finished or not, goes to an append-only log (`~/.local/share/pomodoro/log.jsonl`)
- `pomodoro log` and `pomodoro stats` show completions, interruptions, focus time, per-day bars, tags and streaks

## CS concepts demonstrated

| Concept | Where |
|---|---|
| **Finite state machines**: the cycle (`work → short → … → long`) and the timer (`idle → running ⇄ paused → finished/cancelled`) with guarded transitions | `schedule.py`, `timer.py` |
| **Generators**: the session plan is a lazy `Iterator[Phase]` | `schedule.plan` |
| **Monotonic vs wall-clock time**: durations use `time.monotonic`, so clock changes can't break a countdown; wall time is only used for log timestamps | `timer.py` |
| **Dependency injection for testability**: clock, sleep, keyboard, output and notifier are all parameters, so tests run a full cycle in milliseconds on a fake clock | `runner.py`, `tests/conftest.py` |
| **Non-blocking terminal I/O**: `termios`/`tty` cbreak mode plus `select` polling, with terminal state restored in a `finally` | `runner.terminal_keys` |
| **Robust persistence**: JSON Lines appends, so a crash loses at most one line and corrupt lines are skipped | `log.py` |
| **Safe subprocess use**: notification commands are argv lists (no shell) and AppleScript strings are escaped | `notify.py` |
| **Aggregation**: per-day/tag counts and longest/current streaks over sorted dates | `log.compute_stats`, `log.day_streaks` |

## Layout

```
src/pomodoro/
  schedule.py   Phase enum, Config, cycle transition + plan generator
  timer.py      Pausable Countdown, MM:SS formatting, progress bar
  runner.py     Drives phases, renders, handles keys, logs, notifies
  log.py        JSONL SessionLog, Entry, stats & streaks
  notify.py     Desktop notification backends
  cli.py        argparse front end (start / log / stats)
tests/          pytest suite (49 tests)
```

## Build, run, test

Requires Python 3.10+.

```bash
make install            # pip install -e '.[test]'  -> provides the `pomodoro` command
make test               # python -m pytest -q
make demo               # a 2-block cycle squeezed into a few seconds
python -m pomodoro ...  # run without installing (PYTHONPATH=src)
```

### Commands

```bash
pomodoro start                         # 4 × 25 min, 5 min breaks, 15 min long break
pomodoro start --work 50 --short 10 --cycles 2 --tag reading
pomodoro start --long-every 2 --no-notify
pomodoro log -n 5                      # most recent entries
pomodoro stats --days 7                # last week's summary
pomodoro --log ./my.jsonl stats        # or set $POMODORO_LOG
```

### Example output

```
$ pomodoro log -n 3
2026-12-09 09:00  work         25:00/25:00  done  #thesis
2026-12-09 09:25  short_break  05:00/05:00  done
2026-12-09 09:30  work         11:04/25:00  stopped  #thesis

$ pomodoro stats --days 7
Pomodoro stats (last 7 day(s))
  completed      9
  interrupted    1
  completion     90%
  focus time     3h 56m
  streak         3 day(s) (best 3)
  per day
    Mon 12-07  *** 3
    Tue 12-08  ** 2
    Wed 12-09  **** 4
  by tag
    thesis         6
    (untagged)     3
```

## Testing notes

The suite covers the state machines, invalid transitions, formatting edge cases, log round-trips and corruption handling, streak arithmetic, notification command building (with stubbed `which`/`subprocess`), and the runner: full cycles, pause, skip, quit and Ctrl-C, all on a fake clock. One end-to-end test runs the real `start` command with sub-second durations.

## Possible extensions

- Persist in-progress state so a crashed session can resume
- Auto-start toggles (ask before each break, or run continuously)
- A `curses` full-screen view with a big-digit clock
- Export stats to CSV, or an hourly heatmap of when you focus best
- Windows toast notifications and `msvcrt` key handling
- A config file (`~/.config/pomodoro/config.toml`) for default durations

# Shell History Analyzer (`histan`)

A dependency-free Python CLI that reads your **bash, zsh or fish** history and tells you
what you actually spend your terminal time on: your most-used programs and subcommands,
when you work (hour-of-day sparkline, weekday histogram, work sessions), and which
**aliases** would save you the most keystrokes.

Everything runs locally on a file you choose. Nothing is sent anywhere, and likely secrets
(`API_TOKEN=…`, `--password=…`, `https://user:pass@…`, bearer tokens) are redacted in the output.

## Features

- **Three history formats, auto-detected:** plain bash, bash with `HISTTIMEFORMAT` timestamps,
  zsh `EXTENDED_HISTORY` (with durations and backslash-continued multi-line commands), and fish's YAML history.
- **Shell-aware command counting:** `sudo -E apt update && FOO=1 make | tee log` counts as
  `apt`, `make` and `tee`. Control operators inside quotes, `2>&1` redirections, comments, env
  assignments and wrappers (`sudo`, `time`, `nice`, `env`, `xargs`…) are handled.
- **Subcommand breakdown** for git, docker, kubectl, npm, cargo, systemctl and many others.
- **Time patterns:** hourly sparkline, weekday bars, peak hour, busiest day, and session
  detection (activity separated by idle gaps).
- **Alias suggestions** ranked by `uses × characters saved`, with collision-free names
  that never shadow real commands or aliases you already have.
- **Workflow entropy:** the Shannon entropy of your program distribution, a single number for
  "specialist vs. generalist".
- Text output with bar charts, or `--json` for scripting.

## Key CS concepts

| Concept | Where |
| --- | --- |
| **Lexical analysis / hand-written scanner**: a quote- and escape-aware state machine splits a line on `|`, `||`, `&&`, `;`, `&` | `commands.split_segments` |
| **Format detection & parsing** of three line-oriented formats, including multi-line continuation records | `parser.py` |
| **Frequency counting with hash maps** (`Counter`) and top-k selection | `stats.py` |
| **Prefix enumeration and greedy optimization**: score every token prefix by savings, then greedily pick non-redundant ones | `aliases.py` |
| **Shannon entropy** `H = −Σ p·log₂p` as a diversity measure | `HistoryStats.entropy` |
| **Time bucketing and gap-based sessionization** (a 1-D clustering) | `stats.sessions` |
| **Regex-based redaction** of credentials | `stats.redact` |

## Project layout

```
106-shell-history-analyzer/
├── src/histan/
│   ├── parser.py     # bash / zsh / fish parsers + format sniffing
│   ├── commands.py   # split lines into simple commands, strip wrappers
│   ├── stats.py      # counters, histograms, entropy, sessions, redaction
│   ├── aliases.py    # prefix counting, scoring, alias naming
│   ├── report.py     # text (bars, sparkline) and JSON rendering
│   └── cli.py        # argparse front end
├── samples/          # demo histories (+ deterministic generator)
├── tests/            # pytest suite
├── Makefile
└── pyproject.toml
```

## Build, run, test

Requires Python 3.10+. No runtime dependencies; tests need `pytest`.

```bash
make test          # run the test suite (python -m pytest -q)
make demo          # full report on samples/dev.zsh_history
make times         # time/session patterns
make aliases       # alias suggestions only
make json          # JSON report
make mine          # analyze YOUR history ($HISTFILE or ~/.zsh_history, ~/.bash_history, fish)

make install       # pip install -e '.[test]'  → adds a `histan` command
```

Direct usage:

```bash
PYTHONPATH=src python3 -m histan                      # report on your own history
PYTHONPATH=src python3 -m histan ~/.bash_history -n 20
PYTHONPATH=src python3 -m histan top ~/.zsh_history
PYTHONPATH=src python3 -m histan times ~/.zsh_history --gap 45
alias | PYTHONPATH=src python3 -m histan aliases --aliases-file /dev/stdin ~/.zsh_history
cat history.txt | PYTHONPATH=src python3 -m histan report - --format bash --json
```

> **Tip:** to get time-of-day stats, enable timestamps: `export HISTTIMEFORMAT='%F %T '` in bash,
> or `setopt EXTENDED_HISTORY` in zsh. fish always records them.

## Example output

`make demo` on the synthetic three-week sample (abridged):

```
Commands: 735   unique: 35   pipelines: 30   distinct programs: 25
Program entropy: 3.39 bits (generalist workflow)
Time span: 2026-11-02 → 2026-11-21 (735 timestamped)

Top programs
   1. git        317   39.2%  ████████████████████
   2. docker      73    9.0%  █████
   3. kubectl     70    8.7%  ████
   ...

Top subcommands
   1. git status         93   11.5%  ████████████████████
   2. git commit         65    8.0%  ██████████████
   3. docker compose     60    7.4%  █████████████
   ...

Activity by hour (00 → 23)
           ▄▆▄ ▄█▆▅▂   ▃▅▁
  Peak hour: 14:00 (afternoon)

Activity by weekday
  Mon    150  ██████████████████████████████
  ...
  Sun     16  ███

Suggested aliases (paste into ~/.bashrc or ~/.zshrc)
  alias dc='docker compose'            # used 60x, saves ~720 keystrokes
  alias gst='git status'               # used 93x, saves ~651 keystrokes
  alias gcm='git commit -m'            # used 65x, saves ~650 keystrokes
  alias kgpn='kubectl get pods -n'     # used 43x, saves ~645 keystrokes
  alias gpom='git push origin main'    # used 39x, saves ~624 keystrokes
```

`make times`:

```
Sessions (gap > 30 min): 36
  avg commands/session: 20.4
  avg session length:   37.9 min
  longest: 45 commands starting 2026-11-02 21:39 (first: 'terraform plan -out tf.plan')
```

## How alias suggestion works

1. Every simple command is tokenized and each **token prefix** (up to 4 tokens) is counted:
   `git commit -m "x"` contributes `git`, `git commit`, `git commit -m`, `git commit -m x`.
   Prefixes stop at tokens that vary between runs (paths, URLs, numbers, `$VARS`).
2. Each prefix is scored by `count × (len(prefix) − len(alias))`.
3. Candidates are picked greedily by score. A candidate is skipped if it is **redundant**
   with one already chosen: one extends the other *and* they are used about equally often
   (≥ 75%). So `docker compose` and `docker compose up -d` collapse when you only ever bring
   the stack up, but `gc` and `gca` both survive when `--amend` is a minority case.
4. Names are token initials (`git commit -m` → `gcm`); single words use first letter +
   first consonant (`kubectl` → `kb`). Names clashing with programs in your history, common
   Unix commands (`gs` is Ghostscript!) or your existing aliases get extra letters or a digit.

## Limitations

- The command splitter is a pragmatic scanner, not a full POSIX shell grammar: subshells,
  `$( … )`, here-docs and `case` blocks are treated as plain text.
- The subcommand heuristic takes the first non-flag argument, so `git -C repo log` reports `repo`.
- zsh's metafied encoding for non-ASCII bytes is decoded leniently (with replacement characters).

## Possible extensions

- Detect **typos** (`gti`, `sl`) with edit distance and suggest corrections.
- Mine frequent **command sequences** (n-grams over consecutive commands) to suggest shell functions or scripts.
- Per-directory stats using zsh/fish directory hooks.
- An HTML report with interactive charts, or a `--since`/`--until` date filter.
- Generate fish `abbr` definitions in addition to aliases.

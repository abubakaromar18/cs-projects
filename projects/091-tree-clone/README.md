# Tree Clone

A from-scratch implementation of the Unix `tree` utility in portable C11 (POSIX). It prints a directory hierarchy as an indented tree. You can limit the depth, filter by glob patterns, show sizes, list directories first, and prune branches that end up empty.

```
$ ./tree -I '*.o|tree|test_unit'
.
├── Makefile
├── src
│   ├── main.c
│   ├── options.c
│   ├── options.h
│   ├── pattern.c
│   ├── pattern.h
│   ├── strbuf.c
│   ├── strbuf.h
│   ├── tree.c
│   └── tree.h
└── tests
    ├── cli_test.sh
    └── test_unit.c

2 directories, 12 files

$ ./tree -H --dirsfirst -P '*.c|*.h' --prune -I tests
.
└── [ 4.0K]  src
    ├── [  708]  main.c
    ├── [ 4.4K]  options.c
    ...
    └── [ 2.1K]  tree.h

1 directory, 9 files

$ ./tree --ascii -d -L 1 ..
..
|-- 001-pomodoro-timer
|-- 002-url-shortener
`-- ...
```

## Options

| Flag | Meaning |
|------|---------|
| `-a` | Show hidden entries (names starting with `.`) |
| `-d` | List directories only |
| `-f` | Print the full path of each entry |
| `-L N` | Descend at most `N` levels (`N` ≥ 1) |
| `-P PAT` | Show only files matching `PAT`; directories are always walked |
| `-I PAT` | Hide files *and* directories matching `PAT` |
| `-s` / `-H` | Show sizes in bytes / human-readable (`4.0K`, `12M`) |
| `--dirsfirst` | Sort directories before files |
| `--prune` | Drop directories that are empty after filtering |
| `--noreport` | Omit the `N directories, M files` line |
| `--ascii` | Draw with `|--` and `` `-- `` instead of box characters |

Patterns are shell globs (`*`, `?`, `[a-z]`, `[!x]`, `\` escape). Join several with `|`, e.g. `-P '*.c|*.h|Makefile'`. Short flags can be clustered (`-adL2`). Exit status is 0 on success, 1 if a directory couldn't be opened, and 2 for usage errors.

## CS concepts demonstrated

- **Recursive depth-first traversal.** The filesystem is a tree (if you don't follow symlinks), and `scan_dir` walks it with plain recursion. Depth is passed down so `-L` cuts off the descent.
- **Three-pass design over an in-memory n-ary tree.** *Scan* (pre-order, applies filters), *prune* (post-order), *render* (pre-order). Pruning has to see a directory's whole subtree before deciding about it. That is a post-order question, and you can't answer it while streaming output in pre-order. Building the tree first separates the concerns.
- **The prefix stack.** Each line's indentation is the concatenation of one glyph per ancestor: `│   ` if that ancestor has more siblings below it, `    ` if it was the last. The renderer keeps this as a growable string. It pushes a glyph before recursing and truncates back afterwards, which is the call stack made visible.
- **Linear-time wildcard matching.** `pattern.c` implements globbing without recursion. It remembers only the most recent `*` and backtracks to it on a mismatch, letting it absorb one more character. Patterns like `*a*a*a*a*b` therefore can't blow up exponentially. Bracket classes support ranges, negation and a literal leading `]`.
- **Cycle avoidance.** Symlinks are read with `lstat` and never followed. A link to a directory is shown (`up -> ..`) and counted as a directory, so a link loop can't cause infinite recursion. The CLI tests include a cycle.
- **Deterministic ordering.** Entries are sorted with `qsort` + `strcmp` (byte order), so output doesn't depend on `readdir` order or the locale.
- **Robust POSIX error handling.** An unreadable directory is reported inline (`[error opening dir: Permission denied]`) and the walk continues. A missing root goes to stderr with exit status 1. Files that vanish between `readdir` and `lstat` are skipped.
- **Re-entrant option parsing.** There is no `getopt` global state, so the unit tests can parse many command lines in one process.

## Layout

```
src/options.[ch]   command-line parsing
src/pattern.[ch]   glob matcher and '|' pattern lists
src/strbuf.[ch]    growable string used for the prefix stack and paths
src/tree.[ch]      scan / prune / render passes, size formatting, summary
src/main.c         glue and exit codes
tests/test_unit.c  62 unit checks: globbing, options, sizes, and full
                   renders of a real temporary directory tree
tests/cli_test.sh  end-to-end checks against the built binary
Makefile
```

## Build, run, test

Needs a C11 compiler and a POSIX system (Linux, macOS, BSD).

```sh
make                 # builds ./tree
./tree --help
./tree -L 2 ~/code
make test            # unit tests + CLI tests
make valgrind        # unit tests under valgrind, if installed
make clean
```

All tests pass (62 unit checks, 14–15 CLI checks). The unreadable-directory test is skipped when run as root, because root ignores permission bits. Valgrind reports no leaks or invalid accesses.

## Possible extensions

- Colour output driven by `LS_COLORS`.
- `-J` / `-X` for JSON or XML output, rendered from the same in-memory tree.
- `--du` to roll up directory sizes in the post-order pass.
- `-l` to follow directory symlinks safely, tracking visited `(st_dev, st_ino)` pairs in a hash set to break cycles.
- Sort by modification time (`-t`) or reverse order (`-r`).
- `--gitignore` support, reusing the glob matcher.

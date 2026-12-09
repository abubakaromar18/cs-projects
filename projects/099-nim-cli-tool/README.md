# 099 · Nim CLI Tool — `nimf`

`nimf` is a fast, dependency-free file utility written in [Nim](https://nim-lang.org).
One small native binary bundles five everyday jobs:

| Command | What it does |
|---|---|
| `nimf count PATH...` | lines, words, bytes and UTF-8 characters per file, plus a total (a recursive `wc`) |
| `nimf find [ROOT]` | list files/directories filtered by glob, type, size, depth |
| `nimf top [ROOT]` | the N largest files under a tree |
| `nimf dupes [ROOT...]` | groups of byte-identical files and how much space they waste |
| `nimf hash FILE...` | 64-bit FNV-1a content hash |

All commands share the same filters (`--name`, `--exclude`, `--depth`,
`--hidden`, `--min-size`, `--max-size`). The only thing used is Nim's
standard library.

## CS concepts demonstrated

| Concept | Where |
|---|---|
| Wildcard matching in O(n·m) time and O(1) space (greedy star with one backtrack point, no exponential blow-up) | `src/nimf/glob.nim` |
| Iterative depth-first traversal with an explicit stack, subtree pruning, deterministic order, symlink-cycle avoidance | `src/nimf/walker.nim` |
| Streaming algorithms: fixed 64 KiB buffers, so memory stays constant whatever the file size | `counter.nim`, `fnv.nim`, `dupes.nim` |
| A finite-state machine for word counting; counting UTF-8 code points by skipping `10xxxxxx` continuation bytes | `src/nimf/counter.nim` |
| Non-cryptographic hashing (FNV-1a) with wrapping `uint64` arithmetic, checked against the published test vectors | `src/nimf/fnv.nim` |
| Top-k selection with a bounded min-heap: O(n log k) time and O(k) memory, compared with O(n log n) for a full sort | `src/nimf/top.nim` |
| A filter funnel (size, then 4 KiB prefix hash, then full hash, then byte compare), so most files are never even opened | `src/nimf/dupes.nim` |
| Writing a command-line tokenizer: bundled short flags, `--k=v`, `-kv`, `--` | `src/nimf/cli.nim` |
| Testable CLI design: `run(args, out, err): int` never touches stdout or calls `quit` | `src/nimf/cli.nim`, `tests/` |

### How `dupes` stays fast

```
all files ──► same size? ──► same hash of first 4 KiB? ──► same full hash? ──► identical bytes?
  (free: from the walk)     (one small read each)        (one full read)     (rules out collisions)
```

Most files have a unique size and drop out at the first stage without any I/O.
The run summary reports how many files reached each stage. Files up to 4 KiB
are already completely hashed at the prefix stage, so they skip the full hash.

### Why the glob matcher can't blow up

A naive recursive matcher tries every way of splitting the text between the
stars, which takes exponential time on `*a*a*a*a*b` against `aaaa…`. The
matcher here only remembers the *last* `*` it passed. When a later character
fails to match, it lets that star swallow one more character and resumes. This
works because an earlier star can never do better than the last one: anything
the earlier star could absorb, the later star could absorb instead. The test
suite runs a 200-character pathological input to prove it.

## Build, run, test

Requires Nim ≥ 1.6 (`apt install nim`, `brew install nim`, or `choosenim`).

```bash
make build            # debug build  -> bin/nimf
make release          # optimised    -> bin/nimf
make test             # build + 39 unit/CLI tests
# or with nimble:
nimble build
nimble test
```

The tests build a throwaway directory tree in the system temp folder. They
cover every module and also drive the CLI end to end through `cli.run`, using
in-memory streams. The exported procs also carry `runnableExamples`, which
`nim doc src/nimf/glob.nim` compiles and runs.

## Example session

```text
$ nimf find -l
      -  docs/
    33B  docs/readme-old.txt
    33B  docs/readme.txt
   117K  docs/report.pdf
      -  photos/
      -  photos/2024/
   293K  photos/2024/img1.jpg
   293K  photos/img1-copy.jpg

$ nimf top -k 3
   293K  photos/2024/img1.jpg
   293K  photos/img1-copy.jpg
   117K  docs/report.pdf
-- top 3 of 5 files: 703K of 703K

$ nimf dupes
[1] 2 x 293K
    photos/2024/img1.jpg
    photos/img1-copy.jpg
[2] 2 x 33B
    docs/readme-old.txt
    docs/readme.txt
-- 2 duplicate groups, 293K reclaimable (scanned 5 files, 4 shared a size, 2 fully hashed)

$ nimf count -n '*.txt' docs
    lines     words       bytes       chars  path
        2         7          33          33  docs/readme-old.txt
        2         7          33          33  docs/readme.txt
        4        14          66          66  total (2 files)

$ nimf hash docs/readme.txt
c8c5883dc13e1b1d  docs/readme.txt
```

More examples:

```bash
nimf find src -n '*.nim' -t f            # Nim sources only
nimf find . -x node_modules -x .git -ai -n 'readme*'
nimf find ~/Downloads --min-size 100M -l # big downloads
nimf top / -d 3 -k 20                    # 20 largest files, 3 levels deep
nimf count -T -n '*.py' .                # total lines of Python in a repo
nimf dupes ~/Pictures ~/Backup/Pictures  # duplicates across two trees
```

Exit codes: `0` success, `1` a file could not be read, `2` usage error.
`count` skips binary files (any file with a NUL byte in its first 8 KiB, the
same test `grep` and `git` use) unless you pass `-b`. Symlinks are never
followed, so a symlink loop can't trap the walk.

## Project layout

```
099-nim-cli-tool/
├── nimf.nimble          package manifest + `nimble test` task
├── Makefile
├── src/
│   ├── nimf.nim         executable entry point (wires stdout/stderr to cli.run)
│   └── nimf/
│       ├── cli.nim      tokenizer, option parsing, command implementations
│       ├── walker.nim   filtered, pruned, iterative directory walk
│       ├── glob.nim     wildcard matcher
│       ├── counter.nim  streaming wc + binary sniffing
│       ├── fnv.nim      FNV-1a hash (one-shot, incremental, streaming)
│       ├── top.nim      bounded-heap top-k
│       ├── dupes.nim    duplicate-detection funnel
│       └── sizes.nim    "1.5M" <-> 1572864
└── tests/test_all.nim   unittest suite (39 tests)
```

## Possible extensions

- Parallelise hashing in `dupes` across threads (`std/typedthreads` or `malebolgia`).
- `--json` output for scripting.
- `.gitignore`-aware walking (parse ignore files into glob lists per directory).
- `dupes --link` to replace duplicates with hard links, with a dry-run mode.
- `**` (match across directories) in `--name` patterns, matched against the relative path.
- A `grep` subcommand that uses Boyer–Moore–Horspool for fast literal search.
- Swap FNV-1a for xxHash3 and benchmark both.

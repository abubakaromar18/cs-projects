# 110 · Static Code Line Counter (`locc`)

A fast, dependency-free command-line tool in Go that walks a source tree and
reports **blank**, **comment** and **code** lines per language — a small,
readable take on [cloc](https://github.com/AlDanial/cloc).

```
$ locc .
--------------------------------------------------
Language    files      blank    comment       code
--------------------------------------------------
Go             11        109        107       1144
Make            1          7          0         15
Python          1          1          2          2
Shell           1          1          2          1
--------------------------------------------------
SUM            14        118        111       1162
--------------------------------------------------
```

## Features

- **40+ languages** (Go, C/C++, Rust, Python, JS/TS, Java, Kotlin, Haskell,
  Lua, SQL, HTML, Shell, …) — run `locc -languages` for the full list.
- Language detection by **file name** (`Makefile`, `Dockerfile`),
  **extension** (case-insensitive) or **shebang** (`#!/usr/bin/env python3`).
- Correct handling of tricky syntax:
  - comment markers inside string literals (`"// not a comment"`);
  - escaped quotes (`"a\" // still a string"`);
  - multi-line strings (Go raw strings, JS template literals);
  - **nested** block comments where the language allows them (Rust, Swift,
    Haskell, OCaml, …) and non-nested ones where it doesn't (C);
  - Python docstrings counted as comments (cloc's convention);
  - CRLF line endings and very long lines.
- **Concurrent** counting with a worker pool; deterministic output.
- **Duplicate files** (identical content) are counted once, via SHA-256.
- Skips **binary** files (NUL-byte sniffing, like git) and, by default,
  `node_modules`, `vendor`, `.git`, `target`, `build`, … and dot-directories.
- Output as an aligned **table**, **JSON**, **CSV** or **Markdown**; per
  language or **per file**; sortable by any column.

## CS concepts demonstrated

| Concept | Where |
|---|---|
| **Finite-state machine / lexical scanning** — states *normal*, *in block comment (with depth)*, *in string literal*; state carried across lines | `internal/counter` |
| **Stack-free nesting via a depth counter** for nested comments | `counter.classify` |
| **Producer → worker pool → collector pipeline** with channels and `sync.WaitGroup` | `internal/walker` |
| **Content hashing (SHA-256)** for duplicate detection | `walker.Walk` |
| **Hash-map indexing** for O(1) extension/filename/interpreter lookup | `internal/lang` |
| **Tree traversal** (`filepath.WalkDir`) with pruning | `walker.Walk` |
| **Group-by aggregation and multi-key stable sorting** | `internal/report` |
| **Heuristics**: binary sniffing, shebang parsing (`env -S`, versioned interpreters like `python3.12`) | `walker`, `lang.FromShebang` |
| **Table-driven tests**, race detector, end-to-end CLI tests, benchmarks | `*_test.go` |

### Classification rules

For each physical line:

1. only whitespace → **blank** (even inside a block comment);
2. any non-whitespace character outside a comment (including string contents) → **code**;
3. otherwise → **comment**.

So `x := 1 // note` is code, and `*/ int x;` is code.

## Project layout

```
cmd/locc/          CLI entry point (flag parsing, output selection)
internal/lang/     language table + detection (name, extension, shebang)
internal/counter/  line-classifying state machine
internal/walker/   concurrent directory walk, binary/dup filtering
internal/report/   aggregation, sorting, table/JSON/CSV/Markdown writers
testdata/sample/   fixture tree used by the end-to-end tests
```

## Build, run, test

Requires Go 1.22+. No third-party dependencies.

```sh
make build          # -> bin/locc
./bin/locc [flags] [path ...]   # defaults to "."
make test           # go test -race ./...
make cover          # coverage summary
go test -bench . ./internal/counter
```

### Flags

| Flag | Meaning |
|---|---|
| `-format table\|json\|csv\|md` | output format (default `table`) |
| `-by-file` | one row per file instead of per language |
| `-sort code\|comment\|blank\|files\|name` | row order (default `code`, descending) |
| `-include-lang Go,Python` | only count these languages |
| `-exclude-dir gen,third_party` | extra directory names to skip |
| `-no-default-excludes` | also count `node_modules`, `vendor`, … |
| `-hidden` | descend into dot-directories |
| `-keep-duplicates` | count identical files more than once |
| `-max-size N` | skip files larger than N bytes (default 10 MiB) |
| `-workers N` | goroutines used for counting (default: CPUs) |
| `-v` | list skipped files and timing on stderr |
| `-languages` | list supported languages and exit |

### More examples

```
$ locc -by-file -sort name -format md internal
| File | files | blank | comment | code |
|:--|--:|--:|--:|--:|
| internal/counter/counter.go | 1 | 17 | 25 | 136 |
| internal/lang/lang.go | 1 | 12 | 29 | 149 |
...

$ locc -v testdata/sample
skipped testdata/sample/notes.unknownext (unknown language)
skipped testdata/sample/src/util_copy.py (duplicate of testdata/sample/src/util.py)
counted 3 files, skipped 2 in 0s

$ locc -format json -include-lang go . | jq '.total.code'
```

## Test results

All packages pass with the race detector; statement coverage is above 90%
in every package (lang 100%, counter ~99%, report ~98%, cli ~92%,
walker ~92%).

## Known limitations

- A line-based scanner can't know context a real parser would: e.g. a Python
  `"""string"""` assigned to a variable is counted as a comment, and Ruby's
  `=begin` is recognised anywhere on a line rather than only at column 0.
- Languages with context-sensitive syntax (Rust raw strings `r#"..."#`, Perl
  heredocs, C++ raw strings) are approximated.

## Possible extensions

- Respect `.gitignore` files (glob matching + directory-scoped rules).
- `--diff A B` mode: compare two trees or two git revisions.
- Embedded-language support (CSS/JS inside HTML, code fences in Markdown).
- Load extra language definitions from a user YAML/JSON file.
- Complexity metrics (e.g. counting branch keywords per function).
- Progress bar and memory-mapped reads for very large monorepos.

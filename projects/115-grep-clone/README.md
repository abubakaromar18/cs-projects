# 115 · grep Clone

`grepr` is a grep clone in Rust with **no dependencies**: the regular expression engine,
glob matcher, directory walker and argument parser are all written from scratch. It
highlights matches, searches directories recursively, prints context lines, and behaves
like GNU grep closely enough to be tested against it.

```
$ grepr -rnC1 'fn (visit|clear)' src
src/regex/vm.rs-34-
src/regex/vm.rs:35:    fn clear(&mut self) {
src/regex/vm.rs-36-        self.threads.clear();
--
src/regex/vm.rs-40-    /// Mark a state as visited; false if it already was.
src/regex/vm.rs:41:    fn visit(&mut self, pc: usize) -> bool {
src/regex/vm.rs-42-        let fresh = self.stamp[pc] != self.generation;

$ grepr 'a(b|c' file
grepr: invalid pattern: unclosed group
  a(b|c
   ^
```

## Build, run, test

Needs Rust 1.82 or later.

```sh
cargo build --release          # binary: target/release/grepr
cargo run -- -rn 'TODO|FIXME' .
cargo test
```

## Usage

| Goal | Command |
|---|---|
| Recursive search in Rust files | `grepr -rn --include='*.rs' 'unwrap\(\)' .` |
| Skip build output and dotfiles | `grepr -r --exclude-dir=target --no-hidden main` |
| Two lines of context | `grepr -C2 panic app.log` |
| Extract only the matches | `grepr -o '[[:alnum:]._-]+@[[:alnum:].-]+' people.txt` |
| Whole words, any case | `grepr -iw error app.log` |
| Literal text | `grepr -F 'a[0].*b' notes` |
| Files without a match | `grepr -rL 'Copyright' src` |
| Filter a live stream | `tail -f app.log \| grepr --line-buffered ERROR` |

`grepr --help` lists every option. The exit status is 0 if a line was selected, 1 if not,
and 2 on errors.

### Pattern syntax

| | |
|---|---|
| Characters | `.` `[a-z]` `[^a-z]` `[[:alpha:]]` `\d` `\w` `\s` `\D` `\W` `\S` |
| Repetition | `*` `+` `?` `{n}` `{n,}` `{,m}` `{n,m}` |
| Structure | `a\|b`, `(...)`, `(?:...)` |
| Positions | `^` `$` `\b` `\B` `\<` `\>` |

## How it works

```
pattern ──parser──▶ AST ──compiler──▶ NFA program ──┐
                     └──▶ required literal          ▼
file ──lines──▶ literal prefilter ──▶ NFA simulation ──▶ selection, context ──▶ printer
```

```
src/
  regex/parser.rs    recursive-descent parser; errors carry a position
  regex/ast.rs       syntax tree, character classes, assertions
  regex/program.rs   Thompson construction: AST to NFA instructions
  regex/vm.rs        lockstep NFA simulation, UTF-8 decoding
  regex/literal.rs   required-literal extraction, Boyer-Moore-Horspool search
  cli.rs  glob.rs  walk.rs  search.rs  printer.rs  app.rs
```

## CS concepts demonstrated

- **Parsing**: recursive descent with operator precedence and a nesting limit.
- **Automata theory**: Thompson's construction turns the pattern into a nondeterministic
  automaton. All live states advance together, so matching takes O(text × pattern) time.
  Patterns that blow up backtracking engines, such as `(a?){100}a{100}`, are harmless.
  This is also why backreferences are rejected: they are not regular.
- **Leftmost-longest matching** (POSIX semantics) from a simple invariant: threads are kept
  ordered by where they started, so the first one to reach a state is the one to keep.
- **Sparse sets with generation stamps**: clearing the visited set is O(1).
- **String searching**: every match of `user[0-9]+ logged in` contains ` logged in`, so
  Boyer-Moore-Horspool rejects most lines before the automaton runs.
- **Streaming with bounded memory**: files are read line by line, and leading context lives
  in a queue that recycles its buffers.
- **Graph traversal**: lazy depth-first directory walk with an explicit stack. It does not
  follow symlinks, so it cannot loop.

## Testing

- The engine is compared with a tiny **reference matcher** derived directly from the
  definition of each operator, on 4,000 random patterns × 8 texts. This found a real bug
  (stale visited marks after skipping ahead), now pinned by a regression case.
- The binary is compared with **GNU grep** on over 1,000 command lines: output, color
  codes, stderr and exit status. This test is skipped if GNU grep is missing, and expects
  version 3.5 or later.
- Unit and end-to-end tests cover parsing, globs, context merging, exit statuses,
  symlink cycles, closed pipes and output redirected into the searched directory.

## Performance

One run each on a 114 MB log-like file (1.5 million lines), counting matching lines:

| Pattern | grepr | GNU grep 3.11 |
|---|---|---|
| `zebra` (absent) | 0.17 s | 0.13 s |
| `user[0-9]+ x=[0-9]+ (warn\|beta)$` | 0.51 s | 0.22 s |
| `[a-f][a-z]+ [a-z]+[0-9]+ [a-f]+$` | 3.6 s | 0.40 s |

The last pattern has only single spaces as required literals, so every line reaches the
NFA. GNU grep's lazily built DFA is what makes the difference there.

## Differences from GNU grep

- Patterns always use the extended syntax (`-E`), plus `\d` and backslash escapes inside
  brackets. Backreferences are not supported.
- A leading `*` is an error instead of a literal.
- Input is binary if its first block contains a NUL byte. NUL bytes do not split lines, and
  invalid UTF-8 is skipped over without making the file binary.
- Recursive results are sorted by name.
- `-v ''` still prints counts, and empty matches under `-w` may differ.

## Possible extensions

- Build a **lazy DFA** by caching the state sets the NFA simulation visits.
- Search files in parallel with a work queue while keeping the output in order.
- Respect `.gitignore` files.
- Add capture groups and a `--replace` option.
- Search whole buffers for the literal instead of going line by line.

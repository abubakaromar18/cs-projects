# Regex Tester

A live regular-expression playground built with **Svelte 5**. Type a pattern and
some text and you instantly get:

- **Match highlighting** in the text itself, with every capture group in its own
  colour (nested groups show the innermost one) and zero-width matches drawn as carets.
- **A match table** listing each match's range and every group's value and offset,
  including named groups and groups that didn't participate (`undefined`).
- **A plain-English explanation** of the pattern as a tree — produced by a
  hand-written recursive-descent parser for JavaScript regex syntax.
- **Syntax errors with a caret** pointing at the exact offending character.
- **A replace preview** supporting `$1`, `$<name>`, `$&`, `` $` `` and `$'`.
- **Backtracking protection**: matching runs in a Web Worker with a 750 ms budget,
  so `/^(a+)+$/` against `aaaa…!` shows a warning instead of freezing the tab.
- **Shareable links**: the pattern, flags, text and replacement live in the URL hash.

```
/(?<year>\d{4})-(?<month>0[1-9]|1[0-2])-(?<day>\d{2})/g

Released [2024]-[03]-[15], patched [2024]-[11]-[02]; not a date: 2024-13-40.
          year  month day           year  month day

Explanation
  (?<year>\d{4})          Named capturing group "year" (#1)
    \d{4}                   Matches a digit (0–9), exactly 4 times
  -                       Matches the character "-"
  (?<month>0[1-9]|1[0-2]) Named capturing group "month" (#2)
    0[1-9]|1[0-2]           Matches one of 2 alternatives (tried left to right)
  …
Replace $<day>/$<month>/$<year> → Released 15/03/2024, patched 02/11/2024; …
```

## Key CS concepts

| Concept | Where |
|---|---|
| **Recursive-descent parsing** of a context-free grammar (alternation → sequence → term → atom), with precedence encoded by the call structure | `src/lib/parser.js` |
| **Abstract syntax trees** with source spans, and a tree-walking **pretty-printer** that turns the AST into English | `parser.js`, `explain.js` |
| **Forward-reference resolution** — back-references like `\1(a)` are resolved in a second pass after all groups are numbered | `parser.js` |
| Spec edge cases: strict **Unicode mode** vs. legacy **Annex B** rules (`a{` is a literal without `u`, an error with it) | `parser.js` |
| **Interval sweep** — merging match and group boundaries into flat, non-overlapping segments and picking the innermost covering interval | `src/lib/highlight.js` |
| **Catastrophic backtracking** in backtracking regex engines, and why the only cure in JS is to kill the thread | `src/lib/runner.js`, `match.worker.js` |
| Concurrency control: newest-job-wins cancellation, timeouts, stale-reply filtering | `runner.js` |
| Zero-length-match iteration (advancing `lastIndex` by a code point) | `src/lib/matcher.js` |
| Unicode-safe serialisation (UTF-8 → base64url) | `src/lib/permalink.js` |

The browser's own `RegExp` engine is always the source of truth for matching;
the parser exists only to *explain*. A test checks that the parser accepts
and rejects the same patterns as the native engine across a corpus of tricky cases.

## Project layout

```
src/
  App.svelte               state, debounced matching, URL sync
  components/
    PatternBar.svelte      /pattern/flags input, flag toggles, error caret
    TestArea.svelte        textarea layered over the highlighted <pre>
    MatchList.svelte       match + capture table
    ReplacePanel.svelte    replacement input and preview
    Explanation.svelte     explanation tree (recursive ExplainNode.svelte)
  lib/
    parser.js              regex → AST
    explain.js             AST → English tree, flag descriptions
    matcher.js             compile, findMatches, replacePreview, runJob
    highlight.js           matches → render segments
    runner.js              worker scheduling with timeout/supersede
    match.worker.js        worker entry point
    permalink.js           state ⇄ URL token
    presets.js             example patterns
test/                      Vitest suites for every lib module
```

## Build, run, test

Requires Node 20+.

```bash
npm install
npm run dev       # http://localhost:5173
npm test          # 79 Vitest tests
npm run build     # production bundle in dist/
npm run preview   # serve the built bundle
```

## Supported syntax

Literals and identity escapes, `.`, `^ $ \b \B`, `\d \w \s` (and negations),
`\n \r \t \f \v \0 \cX \xHH \uHHHH \u{…}`, classes with ranges and negation,
`\p{…}` / `\P{…}` (with `u`/`v`), greedy and lazy `* + ? {n} {n,} {n,m}`,
capturing, named and non-capturing groups, all four lookarounds, and
numbered/named back-references. Flags: `g i m s u v y` (`d` is always used internally).

## Possible extensions

- Highlight the part of the pattern under the cursor in the explanation (and vice versa).
- Step-through debugger that visualises the backtracking engine's choices.
- Compile the AST to an NFA and render it as a state diagram (Thompson's construction).
- Support `v`-flag set operations (`[\p{L}--[a-z]]`) and duplicate named groups in alternatives.
- A unit-test mode: a list of strings that must / must not match.
- Export the pattern as code for Python, Go or PCRE, noting syntax differences.

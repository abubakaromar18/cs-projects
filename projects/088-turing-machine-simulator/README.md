# Turing Machine Simulator

A deterministic single-tape Turing machine simulator in plain JavaScript (ES modules, zero dependencies). It has a **visual browser UI** — an animated tape, a live state × symbol rule table, and step/run/pause controls — plus a **command-line runner** with configuration traces. Both share one simulation core, which is covered by tests.

## Features

- Two-way infinite tape stored sparsely (a `Map` of only non-blank cells)
- A small text format for machines with comments, `start` / `accept` / `reject` / `blank` directives and `*` wildcards
- Helpful parse errors with line numbers (unknown moves, duplicate rules that would make the machine nondeterministic, and so on)
- Implicit reject when no rule matches, plus a step limit for machines that never halt
- Browser UI: the tape is centred on the head and shows cell indices; the cell just written flashes; the rule about to fire is highlighted in the table; edits to the program re-parse as you type
- CLI: run built-in examples or your own `.tm` files and print traces like `10[carry]1`
- Five classic example machines: binary increment, unary addition, palindrome decider, aⁿbⁿ recognizer, 3-state busy beaver

## CS concepts demonstrated

| Concept | Where |
|---|---|
| Formal definition of a TM: δ : Q × Γ → Q × Γ × {L, R, S} | `src/machine.js` |
| Instantaneous descriptions (configurations) | `TuringMachine.configuration()` |
| Deciders vs. machines that compute functions | `palindrome` and `a-n-b-n` accept or reject; `binary-increment` and `unary-addition` compute output |
| Non-regular / non-context-free-style languages | aⁿbⁿ can't be recognised by a finite automaton, but a TM handles it easily |
| The halting problem | `run(maxSteps)` returns `limit`, not "loops forever", because in general we can't decide which it is |
| Busy beaver function | `busy-beaver-3` reaches Σ(3) = 6 ones in S(3) = 14 steps |
| Sparse data structures | `src/tape.js` |
| Lexing/parsing a small DSL | `src/parser.js` |

## Project layout

```
src/
  tape.js       infinite sparse tape
  parser.js     machine description language → spec (and back)
  machine.js    TuringMachine: step / run / reset / configuration
  examples.js   built-in machines
  cli.js        command-line runner
  server.js     tiny localhost static server for the UI
public/
  index.html, app.js, styles.css   visual simulator
test/
  machine.test.js                  node:test suite
```

## Build, run, test

Requires Node.js 18 or newer. There is nothing to install.

```bash
npm start              # visual simulator at http://localhost:8088/  (PORT=... to change)
npm test               # run the test suite

node src/cli.js --list
node src/cli.js binary-increment 1011 --trace
node src/cli.js palindrome abba
node src/cli.js my-machine.tm "input" --max 5000
```

The CLI exits with 0 on accept or normal halt, 1 on reject, 3 when the step limit is hit, and 2 on usage or parse errors.

## Machine description format

```text
# Binary increment: 1011 -> 1100
start: right            # initial state (defaults to the first rule's state)
accept: done            # halting states, space- or comma-separated
reject: no
blank: _                # blank symbol (default "_")

right 0 -> 0 R right    # state  read -> write  move  next
right 1 -> 1 R right
right _ -> _ L carry
carry 1 -> 0 L carry
carry 0 -> 1 S done
carry _ -> 1 S done
```

- Moves: `L`, `R`, or `S`/`N` (stay).
- `*` as the read symbol matches anything that has no specific rule; `*` as the write symbol leaves the cell unchanged.
- If no rule matches, the machine halts and rejects.

## Example output

```
$ node src/cli.js binary-increment 1011 --trace
    0  [right]1011
    1  1[right]011
    2  10[right]11
    3  101[right]1
    4  1011[right]_
    5  101[carry]1
    6  10[carry]10
    7  1[carry]000
    8  1[done]100
status: accepted (entered accept state 'done')
steps:  8
tape:   1100

$ node src/cli.js busy-beaver-3 | tail -3
status: accepted (entered accept state 'H')
steps:  14
tape:   111111
```

## Tests

`npm test` runs 22 tests with Node's built-in runner. They cover:

- tape and parser behaviour, including every parse-error path and a format → parse round-trip
- machine semantics: wildcards, moving left past cell 0, implicit reject, starting in an accept state, step limits, reset
- the example machines checked against reference implementations: increment for 0–64, and the palindrome and aⁿbⁿ deciders on **every** string over {a, b} up to length 8
- the busy beaver's exact step count and score
- CLI trace output and argument parsing
- path-traversal protection in the static server

## Possible extensions

- Multi-tape machines, and a demo showing they are no more powerful than one tape
- Nondeterministic TMs explored breadth-first over configurations
- A universal Turing machine that reads an encoded machine from its own tape
- Cycle detection, to prove that some machines never halt by finding a repeated configuration
- A state-diagram view (graph layout of states and transitions)
- Sharing machines by encoding the program in the URL hash

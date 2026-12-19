# 120 · Lisp Interpreter (schemy)

A Scheme-subset interpreter in pure Python (no dependencies). It reads
S-expressions, evaluates them with lexically-scoped closures, and runs
tail calls in constant stack space, so a million-iteration loop written
as recursion works fine. It also has non-hygienic macros, escape
continuations (`call/cc`), promises and SICP-style lazy streams, a REPL,
and a file runner.

```text
$ python -m schemy
schemy — a small Scheme. Ctrl-D to exit.
> (define (make-counter)
...   (let ((n 0)) (lambda () (set! n (+ n 1)) n)))
> (define c (make-counter))
> (c) (c) (c)
1
2
3
> (let loop ((i 0)) (if (= i 1000000) 'done (loop (+ i 1))))
done
> `(1 ,@(map (lambda (x) (* x x)) '(2 3)) 4)
(1 4 9 4)
```

## Key CS concepts

| Concept | Where |
|---|---|
| **Lexing & recursive-descent parsing**: one regex tokenizer, then a parser that builds cons cells, handles dotted pairs and `'` `` ` `` `,` `,@` | `schemy/reader.py` |
| **Code as data (homoiconicity)**: programs are ordinary `Pair`/`Symbol` structures, so `quote`, `eval` and macros come cheap | `schemy/types.py` |
| **Environments & lexical scope**: a chain of frames, with `define` adding to the current frame and `set!` changing the nearest existing binding | `schemy/environment.py` |
| **Closures**: a `Lambda` keeps the environment it was defined in, and shared frames make captured state mutable (counters, bank accounts) | `schemy/evaluator.py` |
| **Proper tail calls**: `evaluate` is a trampoline. Special forms return a `TailCall(expr, env)` for their tail sub-expression, and the main loop re-binds `expr`/`env` instead of recursing. This covers `if`, `cond`, `case`, `and`, `or`, `when`, `unless`, `begin`, every `let` variant and procedure bodies | `schemy/evaluator.py` |
| **Macros**: `define-macro` turns unevaluated forms into a new form, which is evaluated in place (still in tail position). `gensym` avoids variable capture | `evaluator.py`, prelude |
| **Escape continuations**: `call/cc` is built on exceptions tagged with a unique token, which gives correct unwinding through nested continuations. Trying to re-enter a dead continuation is detected and reported | `schemy/builtins.py` |
| **Lazy evaluation**: memoised `delay`/`force` promises and `cons-stream` infinite streams (prime sieve) | `evaluator.py`, `examples/streams.scm` |
| **Quasiquote** with nesting-depth tracking | `evaluator.py::_quasi` |

## Supported language

* **Special forms:** `quote` `if` `define` `set!` `lambda` (fixed, dotted `(a . rest)` and variadic `args`) `begin` `let` (and named `let`) `let*` `letrec` `letrec*` `cond` (with `else` and `=>`) `case` `and` `or` `when` `unless` `quasiquote`/`unquote`/`unquote-splicing` `delay` `cons-stream` `define-macro`
* **Numbers:** `+ - * /` `= < > <= >=` `quotient remainder modulo` `abs min max expt sqrt floor ceiling round` `exact->inexact` and predicates. Integers are arbitrary-precision, and `/` stays exact when the division is even.
* **Lists:** `cons car cdr cadr cddr caar caddr set-car! set-cdr! list length append reverse list-ref list-tail memq memv member assq assv assoc map for-each filter fold-left fold-right reduce sort apply iota`
* **Other:** `eq? eqv? equal? not` type predicates, strings (`string-append substring string->symbol ...`), `display write newline`, `error`, `eval`, `call/cc`, `force`, `gensym`, `stream-car/cdr/take`, the `swap!` macro

Only `#f` is false. `0` and `'()` count as true, as in Scheme.

## Build, run, test

Requires Python 3.10+. Nothing to install for running the interpreter. Tests need `pytest`.

```bash
make install         # pip install -e '.[dev]'  (optional)
make test            # python -m pytest -q      -> 77 tests
make repl            # python -m schemy
make examples        # runs every file in examples/

python -m schemy examples/basics.scm          # run a file
python -m schemy -e "(apply + (iota 101))"    # evaluate one expression -> 5050
python -m schemy -i lib.scm                   # load a file, then open the REPL
```

From Python:

```python
from schemy import Interpreter
interp = Interpreter()
interp.run("(define (fib n) (if (< n 2) n (+ (fib (- n 1)) (fib (- n 2)))))")
print(interp.run_to_string("(map fib (iota 10))"))   # (0 1 1 2 3 5 8 13 21 34)
```

### Example output

```text
$ make examples
== examples/basics.scm
add5 applied to 1..5: (6 7 8 9 10)
((compose sqrt abs) -49) = 7
balance after deposit 50, withdraw 30: 120
quicksort: (1 1 2 3 3 4 5 5 5 6 9)
== examples/streams.scm
first 15 primes: (2 3 5 7 11 13 17 19 23 29 31 37 41 43 47)
tick 0
tick 1
tick 2
== examples/tail_calls.scm
sum 0..1000000 = 500000500000
(my-even? 1000001) = #f
first negative: -2
```

## Tests

`tests/` holds 77 pytest tests:

* `test_reader.py`: tokenizing, atoms, dotted pairs, quote shorthands, syntax errors, and Python-only number spellings (`inf`, `1_000`) staying symbols
* `test_eval.py`: arithmetic, scope, closures with shared state, every special form, the list library, equality, strings, error reporting and malformed syntax
* `test_tail_calls.py`: 200,000-deep self and mutual recursion, and a tail call in *each* tail-position form, all well beyond Python's recursion limit
* `test_advanced.py`: `call/cc` (early exit, nesting, re-entry rejected), macros (including recursive expansion), memoised promises, the stream prime sieve, and the CLI

## Design notes and limits

* **Non-tail recursion** still uses the Python stack. The limit is raised to 20,000, so `(fact 1000)` works. Runaway recursion gives a clean `SchemeError` and does not crash.
* **Continuations are escape-only** (one-shot, upward). Full re-entrant continuations would need a CPS or explicit-stack evaluator.
* Macros are `defmacro`-style, not hygienic `syntax-rules`.
* There are no rationals, characters or vectors, and strings are immutable.

## Possible extensions

* Rewrite the evaluator in continuation-passing style, or as a register machine, to get full first-class `call/cc` and unbounded non-tail recursion
* Hygienic `syntax-rules` macros
* A compile-to-closures pre-pass (analyse syntax once, as in SICP 4.1.7) for a large speedup
* Vectors, characters, exact rationals (`fractions.Fraction`), `dynamic-wind`, `with-exception-handler`
* Proper source positions in error messages and a stack trace of Scheme frames

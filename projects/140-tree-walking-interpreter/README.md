# 140 · Tree-walking Interpreter (Go)

An interpreter for **Monkey**, a small dynamically typed language with
first-class functions and closures (in the spirit of Thorsten Ball's
*Writing an Interpreter in Go*), extended with `while` loops, reassignment,
`&&`/`||`, `%`, `<=`/`>=`, `null`, `else if`, negative indexing and
line:column error messages. No dependencies beyond the Go standard library.

```monkey
let makeCounter = fn() {
  let n = 0;
  fn() { n = n + 1; n }
};
let c = makeCounter();
c(); c();
puts("counter:", c());   // counter: 3
```

## Pipeline

```
source ──▶ lexer ──▶ tokens ──▶ parser (Pratt) ──▶ AST ──▶ evaluator ──▶ value
                                                     ▲            │
                                                     └─ environments (scope chain)
```

| Package | Role |
|---|---|
| `token` | Token types, keywords, source positions |
| `lexer` | Rune-based scanner: identifiers, integers, escaped strings, two-char operators, `//` comments |
| `ast` | Node types; each prints itself fully parenthesised so tests can assert precedence |
| `parser` | Pratt (top-down operator precedence) parser with error recovery and positions |
| `object` | Runtime values, hash keys, and `Environment` (lexical scope chain) |
| `evaluator` | Tree-walking `Eval`, operators, truthiness, builtins, safety limits |
| `repl` | Interactive loop with multi-line input, plus `Run` for whole files |
| `cmd/monkey` | CLI entry point |

## CS concepts demonstrated

- **Lexical analysis** – a hand-written scanner with one-rune lookahead.
- **Pratt parsing** – each token has prefix/infix parse functions and a
  binding power; `parseExpression(precedence)` loops while the next operator
  binds tighter, giving precedence and left-associativity for free.
- **ASTs** – statements vs. expressions; `if` is an expression with a value.
- **Tree-walking evaluation** – a recursive `Eval` dispatching on node type.
- **Environments & closures** – a function captures the environment where it
  was *defined*; calls create an enclosed scope, so `makeCounter` keeps
  private state.
- **Non-local control flow without exceptions** – `return` and runtime
  errors are wrapper objects that bubble up through blocks until a function
  call or the program root unwraps them.
- **Short-circuit evaluation** – `false && crash()` never evaluates `crash()`.
- **Hashing** – hash keys are `(type, uint64)` pairs (FNV-1a for strings).
- **Resource limits** – maximum call depth and loop iteration caps turn
  runaway programs into ordinary errors.

## Language reference

| Feature | Example |
|---|---|
| Integers, strings, booleans, null | `42`, `"hi\n"`, `true`, `null` |
| Operators | `+ - * / %  == != < > <= >=  ! && ||` |
| Bindings | `let x = 1;` · reassign: `x = x + 1;` |
| Conditionals (expressions) | `if (x > 0) { "pos" } else if (x < 0) { "neg" } else { "zero" }` |
| Loops | `while (i < 10) { i = i + 1; }` |
| Functions / closures | `let add = fn(a, b) { a + b }; add(1, 2)` |
| Arrays | `[1, 2, 3][0]`, `[1, 2, 3][-1]`, `[1] + [2]` |
| Hashes | `{"name": "Ada", 1: true}["name"]` |
| Builtins | `len first last rest push keys type str puts` |

Truthiness: `false`, `null`, `0` and `""` are falsy. Arrays are immutable
values: `push`/`rest` return new arrays.

## Build, run, test

Requires Go 1.22+.

```bash
make build                 # -> bin/monkey
./bin/monkey               # REPL (Ctrl-D to quit)
./bin/monkey examples/fib.mk
./bin/monkey -e 'puts(len("héllo"))'
make test                  # go test ./...
make vet
```

## Example output

```
$ ./bin/monkey examples/fib.mk
fib(20) = 6765
fibIter(50) = 12586269025

$ ./bin/monkey examples/higher_order.mk
squares: [1, 4, 9, 16, 25, 36, 49, 64, 81, 100]
even squares: [4, 16, 36, 64, 100]
sum: 220
counter: 3
Ada knows 2 languages; keys: [1815, "langs", "name"]

$ ./bin/monkey -e 'let = 5; if (x { }'
syntax errors:
  1:5: expected IDENT, got = ("=")
  1:5: unexpected = ("=")
  1:16: expected ), got { ("{")

$ ./bin/monkey -e 'let x = 1; x + "a"'
runtime error: type mismatch: INTEGER + STRING
```

REPL session:

```
>> let sq = fn(n) {
..   n * n
.. };
>> sq(12)
144
```

## Tests

- `lexer` – full token stream, positions, illegal input.
- `parser` – precedence/associativity table, `else if` desugaring,
  functions, collections, `while`/assignment, and error messages.
- `evaluator` – arithmetic, logic & short-circuiting, returns, loops,
  closures and recursion, strings/arrays/hashes, every builtin, `puts`
  output capture, 20+ runtime error cases, and loop/recursion limits.
- `repl` – stateful multi-line REPL session, `Run`, and every program in
  `examples/` running cleanly.

## Possible extensions

- Compile the AST to bytecode and run it on a stack VM, then benchmark
  against this tree-walker.
- Macros (`quote`/`unquote`) operating on the AST.
- `for`/`break`/`continue`, floats, and string interpolation.
- Static resolution pass to resolve variables to (depth, slot) pairs.
- Tail-call optimisation so recursive `iter` helpers run in constant stack.

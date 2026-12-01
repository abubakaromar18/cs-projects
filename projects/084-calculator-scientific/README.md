# 084 · Calculator (Scientific)

A command-line scientific calculator written in Swift. It parses expressions with a hand-written lexer and recursive-descent parser, evaluates them through an AST, and keeps a history of results you can recall by number. The engine (`CalculatorCore`) has no I/O, so the same code could sit behind a SwiftUI or AppKit front end.

## Features

- Operators: `+ - * / % ^ !` with correct precedence. `^` is right-associative, `-2^2 = -4`, and `2^-1` works.
- Implicit multiplication: `2pi`, `3(4+1)`, `2sin(x)`
- Constants: `pi` (or `π`), `e`, `tau`, `phi`. The Unicode operators `× ÷ −` are also accepted.
- Functions: `sin cos tan asin acos atan atan2 sinh cosh tanh sqrt cbrt exp ln log log2 abs floor ceil round hypot min max nCr nPr`
  - `log(x)` uses base 10 and `log(x, b)` uses base *b*.
  - `x!` gives exact factorials for integers and uses Γ(x+1) for non-integers (`0.5! ≈ 0.886`).
- Degree and radian modes for the trig functions
- Variables (`x = 3 * 4`), `ans` for the last result, and `$N` to recall history entry *N*
- Clear error messages with positions, such as `Unexpected ')' at position 5`, `Math error: sqrt of negative number` and `log() expects 1 argument(s), got 3`
- Output formatting hides floating-point noise, so `0.1 + 0.2` shows `0.3` and `sin(pi)` shows `0`.

## CS concepts demonstrated

| Concept | Where |
|---|---|
| Lexical analysis (tokenizing, scientific-notation numbers, lookahead) | `Lexer.swift` |
| Context-free grammar and recursive-descent parsing | `Parser.swift` |
| Operator precedence and associativity encoded in grammar levels | `parseExpr` → `parseTerm` → `parseUnary` → `parsePower` → `parsePostfix` |
| Abstract syntax trees with indirect enums | `Expr` |
| Tree-walking interpretation | `Evaluator.swift` |
| Typed error handling with `throws` and associated values | `CalculatorError` |
| Separating pure logic from a stateful shell | `Evaluator` (pure) vs. `Calculator` (history, variables) |
| Numerical issues: overflow, domain errors, float formatting, the Gamma function | `Evaluator.factorial`, `Calculator.format` |

The grammar, from lowest to highest precedence:

```
statement := IDENT '=' expr | expr
expr      := term (('+' | '-') term)*
term      := unary (('*' | '/' | '%') unary | <implicit *> unary)*
unary     := ('-' | '+') unary | power
power     := postfix ('^' unary)?
postfix   := primary '!'*
primary   := NUMBER | IDENT '(' args? ')' | IDENT | '(' expr ')'
```

## Project layout

```
Package.swift
Sources/
  CalculatorCore/   Token.swift, Lexer.swift, Parser.swift, Evaluator.swift, Calculator.swift
  calc/             main.swift (REPL and one-shot CLI)
Tests/
  CalculatorCoreTests/  lexer, parser and calculator tests (XCTest)
```

## Build, run, test

You need Swift 5.9 or newer (Xcode 15+ on macOS, or a Linux toolchain from swift.org).

```sh
swift build            # or: make build
swift run calc         # interactive REPL
swift run calc "2pi * 3"   # one-shot evaluation
swift test             # or: make test
```

The tests were run on Linux with Swift 6.1.3, and all 17 XCTest cases pass.

## Example session

```
Scientific Calculator (rad mode). Type :help for help.
> 2 + 3 * 4
= 14
> -2^2
= -4
> 5!
= 120
> x = sqrt(2) * 3
x = 4.24264068712
> ans / x
= 1
> 0.1 + 0.2
= 0.3
> :deg
Angle mode: degrees
> sin(30)
= 0.5
> $1 + $3
= 134
> nCr(10, 3)
= 120
> 1/0
Error: Math error: division by zero
> (2 + 3
Error: Unexpected end of expression
> :history
  1  2 + 3 * 4 = 14
  2  -2^2 = -4
  ...
```

REPL commands: `:help`, `:history`, `:vars`, `:deg`, `:rad`, `:clear`, `:quit`. Ctrl-D also exits.

## Possible extensions

- A SwiftUI front end with a keypad and a scrollable history list that reuses `CalculatorCore` unchanged
- User-defined functions, such as `f(x) = x^2 + 1`
- Arbitrary-precision arithmetic with `Decimal` or a big-number library
- Symbolic differentiation over the `Expr` tree
- Complex numbers, so that `sqrt(-1) = i`
- Persisting history and variables between sessions with `Codable`
- A Pratt parser as an alternative to recursive descent, with a comparison of the two

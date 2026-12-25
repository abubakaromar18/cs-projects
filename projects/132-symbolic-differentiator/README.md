# Symbolic Differentiator

A small computer algebra system written from scratch in pure Python, with no dependencies. It parses
math expressions, differentiates them symbolically, simplifies the result to a canonical form, and
prints it back as readable text or LaTeX. On top of that it does higher-order and partial
derivatives, gradients, Jacobians, and Taylor polynomials.

```
$ symdiff "x^2*sin(x)"
x^2*cos(x) + 2*x*sin(x)

$ symdiff "x^x"
x^x*(ln(x) + 1)

$ symdiff "sin(x)" --taylor 7
-x^7/5040 + x^5/120 - x^3/6 + x
```

## Key CS concepts

| Concept | Where |
|---|---|
| **Pratt parsing** (top-down operator precedence): binding powers, right-associative `^`, unary minus, implicit multiplication `2x` | `parser.py` |
| **Abstract syntax trees** as immutable, hashable algebraic data types (frozen dataclasses) | `expr.py` |
| **Structural recursion**: each differentiation rule is one case over the node type | `diff.py` |
| **Term rewriting to a fixed point**: bottom-up rewrite passes repeated until the tree stops changing | `simplify.py` |
| **Canonical forms**: flattening, a total order on expressions, collecting like terms and like bases with hash maps | `simplify.py` |
| **Exact arithmetic** with `fractions.Fraction`, so `0.1 + 0.2` is exactly `3/10` and `8^(1/3)` folds to `2` | `simplify.py` |
| **Precedence-aware pretty printing** that adds only the parentheses it needs and round-trips through the parser | `printer.py` |
| **Property-based / oracle testing**: random expression trees checked against finite differences | `tests/` |

### Design: a minimal node set

The tree has only seven node types: `Num`, `Const`, `Sym`, `Add`, `Mul`, `Pow`, `Func`. Subtraction,
division and negation are encodings, not nodes:

```
a - b  →  Add(a, Mul(-1, b))
a / b  →  Mul(a, Pow(b, -1))
```

This gives the differentiator fewer cases and gives like terms a single shape. Because `Add` and
`Mul` are n-ary, the simplifier can split every term into `coefficient × rest` and every factor into
`base ^ exponent`, then merge equal keys in a dictionary. That one idea handles `2x + 3x = 5x`,
`x·x² = x³`, `x/x = 1` and `sin²x + cos²x − sin²x = cos²x`. The printer turns the encodings back
into `-` and `/`.

### Differentiation rules

| Rule | Form |
|---|---|
| linearity | `d(u + v) = du + dv` |
| product rule (n-ary) | `d(uvw) = du·vw + u·dv·w + uv·dw` |
| power rule | `d(u^c) = c·u^(c−1)·du` |
| exponential | `d(c^v) = c^v·ln(c)·dv` |
| general power | `d(u^v) = u^v·(dv·ln u + v·du/u)` |
| chain rule | `d f(u) = f'(u)·du` for sin, cos, tan, asin, acos, atan, sinh, cosh, tanh, exp, ln, abs |

## Layout

```
src/symdiff/
  expr.py       node types, operator overloading, substitute, evaluate, free_symbols
  parser.py     tokenizer + Pratt parser → raw tree
  diff.py       diff (raw), derivative, gradient, jacobian, taylor
  simplify.py   canonicalising simplifier
  printer.py    to_str and to_latex
  cli.py        command line and REPL
tests/          190 pytest tests
```

## Build, run, test

Requires Python 3.10+.

```bash
make dev            # pip install -e '.[dev]'  (provides the `symdiff` command)
make test           # python -m pytest
make run ARGS='"x^3*exp(x)" --latex'   # run from source without installing
```

Or with no install at all: `PYTHONPATH=src python3 -m symdiff "x^2"`.

## Usage

### Command line

```
symdiff EXPR                       derivative with respect to the only variable
symdiff EXPR -x x -x y             partial derivatives
symdiff EXPR -n 3                  third derivative
symdiff EXPR --at x=2,y=pi/3       also evaluate the result
symdiff EXPR --taylor N [--point A]  Taylor polynomial of degree N about A
symdiff EXPR --simplify            simplify only
symdiff EXPR --latex               LaTeX output
symdiff EXPR --no-simplify         show the raw derivative tree
symdiff                            REPL: one expression per line
```

An expression that starts with `-` looks like an option to the shell argument parser, so put
`--` before it: `symdiff -- "-x^2 + 3x"`.

```
$ symdiff "x^2*y^3 + sin(x*y)" -x x -x y
d/dx: 2*x*y^3 + y*cos(x*y)
d/dy: 3*x^2*y^2 + x*cos(x*y)

$ symdiff "x^5" -n 3 --at x=2
60*x^2    = 240

$ symdiff "ln(x)" --taylor 3 --point 1
(x - 1)^3/3 - (x - 1)^2/2 + x - 1

$ symdiff "sqrt(x)"
1/(2*sqrt(x))

$ symdiff "log(x, 2)"
1/(x*ln(2))

$ symdiff "2x + 3x - x*x/x + 0*y" --simplify
4*x

$ symdiff "x^3*exp(x)" --latex
x^{3} \cdot \exp\left(x\right) + 3 \cdot x^{2} \cdot \exp\left(x\right)
```

### Input syntax

`+ - * /`, `^` or `**` for powers (right-associative), implicit multiplication (`2x`, `3(x+1)`,
`sin(x)cos(x)`), decimals and scientific notation (stored exactly), constants `pi` and `e`,
functions `sin cos tan asin acos atan sinh cosh tanh exp ln abs`, and the shortcuts
`sqrt(u)` = `u^(1/2)`, `log(u)` = `ln(u)`, `log(u, b)` = `ln(u)/ln(b)`. Names with more than one
letter (`rate`, `theta`) are single variables; use a space or `*` to multiply (`x y`).

### Library

```python
from symdiff import parse, derivative, simplify, taylor, gradient, evaluate, to_latex, Sym

f = parse("exp(-x^2/2)")
df = derivative(f, "x")
print(df)                         # -x*exp(-x^2/2)
print(evaluate(df, {"x": 1.0}))   # -0.6065306597126334
print(to_latex(df))

x = Sym("x")                      # Python operators build trees too
print(simplify((x + 1) * (x + 1) - 2 * x / x))   # (x + 1)^2 - 2
print({v: str(d) for v, d in gradient(parse("x*y^2")).items()})  # {'x': 'y^2', 'y': '2*x*y'}
```

## Testing

The suite has 190 tests:

- **Exact output** for a table of textbook derivatives, simplifications and printer cases.
- **Numeric oracle**: for 17 functions at 3 points, the symbolic derivative is compared with a
  central finite difference. An independent method means a wrong rule can't pass just because it
  agrees with itself.
- **Randomized checks**: 300 random expression trees (seeded, so runs repeat) check that
  `derivative` matches finite differences and that `simplify` never changes an expression's value.
- **Round trip**: `simplify(parse(to_str(e))) == e` for 300 random canonical expressions, which
  shows the printer's parentheses are correct.
- Parser error messages and positions, Taylor series, Jacobians, the CLI and the REPL.

## Limitations

- Assumes generic values, like most CAS: `x/x` becomes `1` and `(sqrt(x))^2` becomes `x`.
- Products are not expanded and fractions are not put over a common denominator, so
  `d/dx x/(x+1)` stays as `1/(x + 1) - x/(x + 1)^2` and is not combined into `1/(x + 1)^2`.
- Trigonometric identities (beyond what like-term collection gets for free) are not applied.

## Possible extensions

- `expand()` (distribute products, multinomial powers) and `together()` (common denominators,
  polynomial GCD) to get fully normalized rational functions.
- Reverse-mode automatic differentiation over the same tree, compared against symbolic results.
- Symbolic integration for polynomials, the standard table, and u-substitution.
- Newton's method and a plotter driven by the derivatives.
- Common-subexpression elimination when printing, or code generation to Python/C.
- Pattern-matching rewrite rules loaded from a file, instead of hand-written cases.

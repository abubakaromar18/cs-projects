# Parser Combinators

A Parsec-style parser-combinator library written from scratch in Haskell (only `base`, no parsing packages), plus three things built with it:

- a strict **RFC 8259 JSON parser** with a compact and a pretty printer,
- a small **jq-style path language** for querying JSON (`.books[*].title`),
- an **arithmetic calculator** generated from a precedence table.

The `pc` command-line tool wraps all three and reports errors with line, column and a caret under the problem.

## Key CS concepts

| Concept | Where |
| --- | --- |
| **Parsers as values**: `newtype Parser a = Parser (State -> (Consumed, Reply a))`, with `Functor`, `Applicative`, `Monad`, `Alternative` and `MonadFail` instances | `src/Parser/Core.hs` |
| **Consumed/empty choice** (Leijen & Meijer, *Parsec*, 2001): `p <|> q` only tries `q` if `p` failed *without consuming input*. You get predictive LL(1) parsing by default, and `try` turns backtracking back on where the grammar needs it | `Parser.Core` (`<|>`, `try`) |
| **Error merging**: each reply carries what *else* could have been accepted at the furthest position reached, so messages like `expecting ',' or ']'` fall out of the grammar for free. `label` / `<?>` give rules readable names | `mergeError`, `label` |
| **Combinators are ordinary functions**: `sepBy`, `between`, `chainl1`, `manyTill` and the rest are written against `Alternative`/`Monad` and never touch the parser's internals | `src/Parser/Combinators.hs` |
| **Left recursion as iteration**: `chainl1`/`chainr1` parse left- and right-associative operators without looping | `Parser.Combinators` |
| **Precedence climbing from a table**: `makeExprParser` stacks one layer per precedence level (infix L/R/N, prefix, postfix) | `src/Parser/Expr.hs`, `src/Calc.hs` |
| **Lexeme convention**: every token eats the whitespace after it, so grammar rules never mention spaces | `src/Parser/Lexer.hs` |
| **UTF-16 surrogate pairs**: `\ud83d\ude00` is combined into one code point, and lone surrogates are rejected | `src/Json/Parser.hs` |
| **Property-based testing**: QuickCheck checks the encode→parse and pretty→parse round trips on random documents, that formatting is idempotent, that truncated documents are always rejected, the monad laws, and the calculator against Haskell's own arithmetic | `test/Spec.hs` |

## Project layout

```
parser-combinators.cabal  cabal package (library + `pc` executable + test suite)
Makefile                  build/test with plain ghc, no Hackage index needed
src/Parser.hs             re-exports the whole library
src/Parser/Core.hs        Parser type, instances, primitives, error formatting
src/Parser/Char.hs        char, digit, letter, oneOf, spaces, ...
src/Parser/Combinators.hs option, choice, sepBy, between, chainl1, manyTill, ...
src/Parser/Lexer.hs       lexeme, symbol, parens, natural, float, identifier
src/Parser/Expr.hs        makeExprParser (operator-precedence tables)
src/Json.hs               JSON type, encode, pretty
src/Json/Parser.hs        the JSON grammar
src/Json/Path.hs          path language: parsePath, select
src/Calc.hs               calculator AST, parser and evaluator
app/Main.hs               the `pc` CLI
test/Spec.hs              HUnit unit tests + QuickCheck properties
examples/                 sample valid and invalid JSON
```

## Build, run and test

You need GHC (tested with 9.4.7). The tests also need the `HUnit` and `QuickCheck` packages. On Debian/Ubuntu: `apt install ghc libghc-hunit-dev libghc-quickcheck2-dev`.

```sh
make test                          # build and run bin/pc-test
make build                         # build bin/pc
./bin/pc fmt examples/library.json
```

Or with cabal:

```sh
cabal build
cabal test
cabal run pc -- calc '2^10 - 3!'
```

### Tests

`make test` runs 108 unit tests and 9 QuickCheck properties, 500 cases each. The unit tests cover:

- **Combinators:** atomic `string`, consumed failure blocking `<|>`, `try`, `lookAhead`, `notFollowedBy`, associativity of `chainl1`/`chainr1`, non-associative operators, `many` over 200,000 characters in constant stack, positions across newlines, error merging and labels, and caret rendering.
- **JSON:** every literal form, escapes, `\u` and surrogate pairs, exponent clamping (`1e400`, `1e-999999999`). It also checks that 19 kinds of malformed input are rejected (trailing commas, leading zeros, single quotes, raw tabs, lone surrogates, comments and so on), with exact error positions and expectations, plus the exact output of both printers.
- **Paths:** keys, negative indexes, wildcards, quoted keys, and keys or indexes that don't exist.
- **Calculator:** precedence and associativity, stacked prefix and postfix operators, functions, constants, domain errors and parse errors.

All of them pass.

## Example usage

```console
$ pc get '.books[*].title' examples/library.json
"Structure and Interpretation of Computer Programs"
"Types and Programming Languages"
"Purely Functional Data Structures"

$ pc get '.tags[2]' examples/library.json
"café 📚"

$ pc check examples/broken.json
examples/broken.json: line 3, column 18:
  unexpected ']'
  expecting JSON value
  |
3 |   "items": [1, 2,]
  |                  ^

$ echo '{"a" 1}' | pc check
<stdin>: line 1, column 6:
  unexpected '1'
  expecting ':'
  |
1 | {"a" 1}
  |      ^

$ pc min examples/library.json
{"name":"City Library","open":true,"books":[{"title":"Structure and ...

$ pc calc '2^10 - 3!'
1018
$ pc calc 'sqrt(2) * max(1, 2, 3)'
4.242640687119286
$ pc calc '(1 + 2'
line 1, column 7:
  unexpected end of input
  expecting digit, '.', exponent, "!", "^", "*", "/", "%", "+", "-" or ")"
```

The last error shows error merging at work. Every rule that could have continued at column 7 (more digits, a fraction, an exponent, any operator, or the closing parenthesis) added itself to the message, and the grammar doesn't mention any of this.

Using the library in your own code:

```haskell
import Parser

-- key = value pairs separated by commas
pairs :: Parser [(String, Integer)]
pairs = commaSep ((,) <$> identifier <* symbol "=" <*> natural)

-- >>> parseFull (spaces *> pairs) "a = 1, b = 2"
-- Right [("a",1),("b",2)]
```

## Design notes

- **`string` is atomic.** Parsec's `string` can consume part of its input and then fail. Here it either matches completely or consumes nothing, as in Megaparsec, so `string "let" <|> string "lex"` needs no `try`.
- **Numbers are `Double`s.** Integral values are printed without a fraction, and other values use Haskell's shortest round-trip representation. JSON can't represent NaN or ±Infinity, so they are printed as `null`, as `JSON.stringify` does. Exponents are clamped before conversion, so `1e999999999` can't build a huge `Integer`.
- **Objects keep key order and duplicate keys**, so `pc fmt` never reorders a file.
- **Unary minus binds looser than `^`**, so `-2^2` is `-4`, as in mathematics. As a result, `2^-1` has to be written `2^(-1)`.

## Possible extensions

- Generalise the input type from `String` to a `Stream` class, with instances for `Text` and `ByteString`, for speed.
- Add error recovery, so a parse can report several errors instead of stopping at the first.
- Add a `Scientific`-style exact number type so large integers round-trip without loss.
- Add an applicative-only mode that analyses grammars statically (first sets, nullable rules), as in Swierstra and Duponcheel's parsers.
- Extend the path language with filters (`.books[?(.year > 2000)]`) and parse them with `makeExprParser`.
- Add a streaming JSON parser for documents that don't fit in memory.

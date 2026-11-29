# 080 · Stack Calculator (RPN)

A Reverse Polish Notation calculator in pure Lua 5.4, with variables, user-defined functions, conditionals and recursion. It's a tiny stack-based language in the spirit of Forth and HP calculators. There are no dependencies beyond the Lua interpreter.

```
rpn> 3 4 + 5 2 - *
<1> 21
rpn> : sq dup * ;
<1> 21
rpn> clear 3 sq 4 sq + sqrt
<1> 5
rpn> : fact dup 1 > if dup 1 - fact * else drop 1 then ;
<1> 5
rpn> fact
<1> 120
rpn> 1 0 /
error: division by zero  (stack unchanged)
```

## Key CS concepts

- **Postfix evaluation with a stack.** No precedence rules or parentheses are needed. Operands are pushed, and operators pop their arguments and push the result.
- **A classic pipeline: lexer → parser → tree-walking interpreter.**
  - `rpn/lexer.lua` turns text into number and word tokens and strips `#` and `( … )` comments.
  - `rpn/parser.lua` is a small recursive-descent parser. It builds nodes for `: name … ;` definitions and nested `if … else … then`.
  - `rpn/interpreter.lua` walks the tree and resolves names in this order: user function, then builtin, then variable.
- **Symbol tables.** Variables and functions live in separate environments. User functions can shadow builtins on purpose.
- **Recursion and call-depth limits.** Recursive words like `fact` and `fib` work. Runaway recursion is caught with a clear error instead of crashing the host.
- **Transactional evaluation.** Each line is atomic. The stack, variables and functions are snapshotted first and rolled back on any error, so a typo never leaves you with a half-consumed stack.
- **Error design.** Language errors are tagged tables (`{rpn = true, msg = …}`) caught with `pcall`. Real Lua bugs are re-raised, not swallowed.

## Language reference

| Category | Words |
|---|---|
| Arithmetic | `+ - * / // % ^ neg abs sqrt ln exp sin cos tan floor ceil round min max` |
| Comparison / logic | `< > <= >= == != and or not` (result is 1 or 0; any non-zero value counts as true) |
| Stack | `dup drop swap over rot clear depth sum` |
| Constants | `pi e` |
| Output | `.` (pop and print), `.s` (show the stack) |
| Variables | `5 =x` stores the top of the stack in `x`; `x` pushes it back |
| Functions | `: name body ;` |
| Conditionals | `cond if A else B then` (the `else` part is optional) |
| Comments | `# to end of line`, `( inline )` |

Words are case-insensitive. Numbers can be negative, decimal or use exponents (`-3`, `.5`, `1e-3`).

REPL commands: `:help`, `:words` (builtins with stack-effect docs, plus your functions), `:vars`, `:quit`.

## Build, run, test

You need Lua 5.4 (`apt install lua5.4`, `brew install lua`). There is nothing to compile.

```bash
make run        # interactive REPL              (lua main.lua)
make test       # run the test suite            (lua tests/test_rpn.lua)
make demo       # run examples/demo.rpn
lua main.lua -e "2 10 ^ ."          # one-shot expression -> 1024
lua main.lua examples/demo.rpn      # run a script line by line
```

The test suite is self-contained and needs no framework. It has 25 test groups covering the lexer, the parser's structural errors, arithmetic, stack words, variables, recursion, depth limits, rollback and output formatting.

Example script output (`make demo`):

```
21
5
3628800
6765
1629
```

## Project layout

```
main.lua               CLI: REPL, -e expression, script files
rpn/lexer.lua          tokenizer
rpn/parser.lua         recursive-descent parser -> node tree
rpn/stack.lua          bounds-checked operand stack
rpn/interpreter.lua    builtins, environments, evaluator, rollback
tests/test_rpn.lua     test suite
examples/demo.rpn      sample program
```

## Possible extensions

- Loops (`begin … until`, or `n times … end`) to complement recursion.
- Let a definition span multiple lines in script mode by buffering until `;`.
- Local variables inside functions (a scope stack).
- Compiling the node tree to a flat bytecode array with jump instructions, then comparing its speed with the tree walker.
- Strings, arrays, or arbitrary-precision numbers.
- Line editing and history through `readline` or `linenoise` bindings.

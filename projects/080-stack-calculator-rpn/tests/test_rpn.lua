-- tests/test_rpn.lua — self-contained test suite (no external test framework).
-- Run with:  lua tests/test_rpn.lua   (from the project root)  or  make test

package.path = "./?.lua;" .. package.path

local lexer       = require("rpn.lexer")
local parser      = require("rpn.parser")
local Interpreter = require("rpn.interpreter")

---------------------------------------------------------------------------
-- Minimal harness
---------------------------------------------------------------------------
local passed, failed = 0, 0

local function test(name, fn)
  local ok, err = pcall(fn)
  if ok then
    passed = passed + 1
  else
    failed = failed + 1
    print("FAIL  " .. name .. "\n      " .. tostring(err))
  end
end

local function same(a, b)
  if type(a) ~= type(b) then return false end
  if type(a) ~= "table" then
    if type(a) == "number" then return math.abs(a - b) < 1e-9 end
    return a == b
  end
  if #a ~= #b then return false end
  for i = 1, #a do if not same(a[i], b[i]) then return false end end
  return true
end

local function show(v)
  if type(v) ~= "table" then return tostring(v) end
  local parts = {}
  for i, x in ipairs(v) do parts[i] = show(x) end
  return "{" .. table.concat(parts, ", ") .. "}"
end

local function eq(actual, expected, msg)
  if not same(actual, expected) then
    error((msg and msg .. ": " or "") .. "expected " .. show(expected) .. ", got " .. show(actual), 2)
  end
end

--- Evaluate on a fresh interpreter, return final stack.
local function run(src, interp)
  interp = interp or Interpreter.new({ output = function() end })
  local stack, err = interp:eval(src)
  if not stack then error("unexpected error: " .. err, 2) end
  return stack
end

--- Expect evaluation to fail; returns the error text.
local function fails(src, pattern, interp)
  interp = interp or Interpreter.new({ output = function() end })
  local ok, err = interp:run(src)
  if ok then error("expected an error for: " .. src, 2) end
  if pattern and not err:find(pattern, 1, true) then
    error("error '" .. err .. "' does not mention '" .. pattern .. "'", 2)
  end
  return err
end

---------------------------------------------------------------------------
-- Lexer
---------------------------------------------------------------------------
test("lexer: numbers and words", function()
  local toks = lexer.tokenize("3 -4.5 1e3 .5 + DUP")
  eq(#toks, 6)
  eq(toks[1].value, 3); eq(toks[2].value, -4.5); eq(toks[3].value, 1000); eq(toks[4].value, 0.5)
  eq(toks[5].type, "word"); eq(toks[5].value, "+")
  eq(toks[6].value, "dup", "words are case-insensitive")
end)

test("lexer: lone minus is a word, not a number", function()
  local toks = lexer.tokenize("5 3 -")
  eq(toks[3].type, "word")
end)

test("lexer: comments are stripped", function()
  local toks = lexer.tokenize("1 ( two three ) 4 # 5 6")
  eq(#toks, 2); eq(toks[2].value, 4)
end)

test("lexer: unterminated comment errors", function()
  fails("1 ( oops", "unterminated")
end)

---------------------------------------------------------------------------
-- Parser
---------------------------------------------------------------------------
test("parser: definition and if/else structure", function()
  local prog = parser.parse(lexer.tokenize(": f dup 0 > if 1 else 2 then ;"))
  eq(#prog, 1); eq(prog[1].kind, "def"); eq(prog[1].name, "f")
  local body = prog[1].body
  eq(body[#body].kind, "if")
  eq(#body[#body].yes, 1); eq(#body[#body].no, 1)
end)

test("parser: store vs equality", function()
  local prog = parser.parse(lexer.tokenize("=x =="))
  eq(prog[1].kind, "store"); eq(prog[1].name, "x")
  eq(prog[2].kind, "call"); eq(prog[2].name, "==")
end)

test("parser: structural errors", function()
  fails(": f 1 2", "missing ';'")
  fails("1 if 2", "without matching 'then'")
  fails("then", "unexpected")
  fails(": : f ;", "expected a function name")
  fails(": a : b ; ;", "nested")
  fails("1 =if", "invalid variable name")
end)

---------------------------------------------------------------------------
-- Arithmetic
---------------------------------------------------------------------------
test("basic arithmetic", function()
  eq(run("3 4 +"), { 7 })
  eq(run("10 4 -"), { 6 })
  eq(run("6 7 *"), { 42 })
  eq(run("7 2 /"), { 3.5 })
  eq(run("7 2 //"), { 3 })
  eq(run("7 3 %"), { 1 })
  eq(run("2 10 ^"), { 1024 })
end)

test("classic RPN expression: (3 + 4) * (5 - 2)", function()
  eq(run("3 4 + 5 2 - *"), { 21 })
end)

test("unary math", function()
  eq(run("9 sqrt"), { 3 })
  eq(run("-5 abs 5 neg"), { 5, -5 })
  eq(run("2.7 floor 2.1 ceil 2.5 round"), { 2, 3, 3 })
  eq(run("pi cos"), { -1 })
  eq(run("e ln"), { 1 })
  eq(run("3 8 min 3 8 max"), { 3, 8 })
end)

test("math errors", function()
  fails("1 0 /", "division by zero")
  fails("1 0 %", "modulo by zero")
  fails("-1 sqrt", "negative")
  fails("0 ln", "non-positive")
end)

---------------------------------------------------------------------------
-- Stack words
---------------------------------------------------------------------------
test("stack manipulation", function()
  eq(run("1 dup"), { 1, 1 })
  eq(run("1 2 drop"), { 1 })
  eq(run("1 2 swap"), { 2, 1 })
  eq(run("1 2 over"), { 1, 2, 1 })
  eq(run("1 2 3 rot"), { 2, 3, 1 })
  eq(run("1 2 3 clear"), {})
  eq(run("4 5 6 depth"), { 4, 5, 6, 3 })
  eq(run("1 2 3 4 sum"), { 10 })
end)

test("underflow is reported and stack is left intact", function()
  local i = Interpreter.new({ output = function() end })
  run("5", i)
  local err = fails("+", "underflow", i)
  assert(err:find("needs 2, have 1", 1, true), err)
  eq(i.stack:snapshot(), { 5 })
end)

test("stack overflow limit", function()
  local i = Interpreter.new({ output = function() end, stack_limit = 3 })
  fails("1 2 3 4", "overflow", i)
end)

---------------------------------------------------------------------------
-- Comparison & logic
---------------------------------------------------------------------------
test("comparisons return 1/0", function()
  eq(run("1 2 < 1 2 > 2 2 <= 2 2 >= 2 2 == 2 3 !="), { 1, 0, 1, 1, 1, 1 })
  eq(run("1 0 and 1 0 or 0 not"), { 0, 1, 1 })
end)

---------------------------------------------------------------------------
-- Variables
---------------------------------------------------------------------------
test("variables store and recall", function()
  local i = Interpreter.new({ output = function() end })
  eq(run("5 =x", i), {})
  eq(run("x x *", i), { 25 })
  run("clear 2 =x x", i)
  eq(i.stack:snapshot(), { 2 }, "reassignment")
end)

test("unknown word", function()
  fails("nope", "unknown word 'nope'")
end)

test("store with empty stack fails", function()
  fails("=x", "underflow in '=x'")
end)

---------------------------------------------------------------------------
-- Functions & control flow
---------------------------------------------------------------------------
test("define and call a function", function()
  local i = Interpreter.new({ output = function() end })
  run(": sq dup * ;", i)
  eq(run("7 sq", i), { 49 })
  run(": hyp sq swap sq + sqrt ;", i)
  eq(run("clear 3 4 hyp", i), { 5 })
end)

test("if / else / then", function()
  eq(run("1 if 10 else 20 then"), { 10 })
  eq(run("0 if 10 else 20 then"), { 20 })
  eq(run("0 if 10 then"), {})
  eq(run("5 dup 0 < if neg then"), { 5 })
  eq(run("-5 dup 0 < if neg then"), { 5 })
end)

test("recursion: factorial and fibonacci", function()
  local i = Interpreter.new({ output = function() end })
  run(": fact dup 1 > if dup 1 - fact * else drop 1 then ;", i)
  eq(run("5 fact", i), { 120 })
  eq(run("clear 0 fact", i), { 1 })
  run(": fib dup 2 < if else dup 1 - fib swap 2 - fib + then ;", i)
  eq(run("clear 15 fib", i), { 610 })
end)

test("runaway recursion is caught", function()
  local i = Interpreter.new({ output = function() end })
  run(": loop loop ;", i)
  fails("loop", "call depth exceeded", i)
  eq(i.depth, 0)
end)

test("functions can use variables and shadow builtins", function()
  local i = Interpreter.new({ output = function() end })
  run("0.08 =rate", i)
  run(": tax rate * ;", i)
  eq(run("100 tax", i), { 8 })
  run(": abs 42 ;", i)
  eq(run("clear -3 abs", i), { -3, 42 }, "user function wins over builtin")
end)

---------------------------------------------------------------------------
-- Atomicity & output
---------------------------------------------------------------------------
test("failed line rolls back stack, vars and functions", function()
  local i = Interpreter.new({ output = function() end })
  run("1 2 7 =keep", i)
  fails("3 4 =keep : bad 1 ; 99 0 /", "division", i)
  eq(i.stack:snapshot(), { 1, 2 })
  eq(i.vars.keep, 7)
  eq(i.funcs.bad, nil)
end)

test("print words and formatting", function()
  local out = {}
  local i = Interpreter.new({ output = function(s) out[#out + 1] = s end })
  run("3 4 + . 1 2 / . 1 3 / . 1 2 .s", i)
  eq(out, { "7", "0.5", "0.3333333333", "<2> 1 2" })
  eq(Interpreter.format_number(2.0), "2")
  eq(Interpreter.format_number(1 / 0), "inf")
end)

---------------------------------------------------------------------------
print(string.format("\n%d passed, %d failed", passed, failed))
os.exit(failed == 0 and 0 or 1)

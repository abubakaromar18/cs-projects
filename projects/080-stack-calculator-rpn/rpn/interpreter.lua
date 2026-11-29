-- interpreter.lua
-- Tree-walking evaluator for the RPN language.
--
-- Name resolution order for a bare word (a "call" node):
--   1. user-defined function   (so users can shadow builtins deliberately)
--   2. builtin word
--   3. variable
-- Anything else is an "unknown word" error.
--
-- Each call to `run` is atomic: if any error occurs, the stack, variables and
-- functions are rolled back to their state before the line was evaluated.

local Stack  = require("rpn.stack")
local lexer  = require("rpn.lexer")
local parser = require("rpn.parser")

local Interpreter = {}
Interpreter.__index = Interpreter

local MAX_CALL_DEPTH = 200

local function rpn_error(msg)
  error({ rpn = true, msg = msg }, 0)
end

---------------------------------------------------------------------------
-- Number formatting: show integers without ".0", keep floats readable.
---------------------------------------------------------------------------
local function format_number(v)
  if v ~= v then return "nan" end
  if v == math.huge then return "inf" end
  if v == -math.huge then return "-inf" end
  if math.type(v) == "integer" then return tostring(v) end
  if v == math.floor(v) and math.abs(v) < 1e15 then
    return string.format("%d", v)
  end
  return (string.format("%.10g", v))
end
Interpreter.format_number = format_number

---------------------------------------------------------------------------
-- Builtin words. Each receives the interpreter and its own name.
---------------------------------------------------------------------------
local builtins = {}

-- Helpers that define families of words with uniform arity.
local function binary(name, fn, doc)
  builtins[name] = {
    doc = doc,
    fn = function(self)
      self.stack:need(2, name)
      local b = self.stack:pop(name)
      local a = self.stack:pop(name)
      self.stack:push(fn(a, b))
    end,
  }
end

local function unary(name, fn, doc)
  builtins[name] = {
    doc = doc,
    fn = function(self)
      self.stack:need(1, name)
      self.stack:push(fn(self.stack:pop(name)))
    end,
  }
end

local function bool(b) return b and 1 or 0 end
local function truthy(v) return v ~= 0 end

-- Arithmetic
binary("+", function(a, b) return a + b end, "a b -- a+b")
binary("-", function(a, b) return a - b end, "a b -- a-b")
binary("*", function(a, b) return a * b end, "a b -- a*b")
binary("/", function(a, b)
  if b == 0 then rpn_error("division by zero") end
  return a / b
end, "a b -- a/b")
binary("//", function(a, b)
  if b == 0 then rpn_error("division by zero") end
  return a // b
end, "a b -- floor(a/b)")
binary("%", function(a, b)
  if b == 0 then rpn_error("modulo by zero") end
  return a % b
end, "a b -- a mod b")
binary("^", function(a, b) return a ^ b end, "a b -- a^b")
binary("min", math.min, "a b -- min")
binary("max", math.max, "a b -- max")

unary("neg", function(a) return -a end, "a -- -a")
unary("abs", math.abs, "a -- |a|")
unary("sqrt", function(a)
  if a < 0 then rpn_error("sqrt of negative number") end
  return math.sqrt(a)
end, "a -- sqrt(a)")
unary("ln", function(a)
  if a <= 0 then rpn_error("ln of non-positive number") end
  return math.log(a)
end, "a -- ln(a)")
unary("exp", math.exp, "a -- e^a")
unary("sin", math.sin, "a -- sin(a)")
unary("cos", math.cos, "a -- cos(a)")
unary("tan", math.tan, "a -- tan(a)")
unary("floor", function(a) return math.floor(a) end, "a -- floor(a)")
unary("ceil", function(a) return math.ceil(a) end, "a -- ceil(a)")
unary("round", function(a) return math.floor(a + 0.5) end, "a -- nearest integer")

-- Comparison and logic (1 = true, 0 = false)
binary("<",  function(a, b) return bool(a < b) end,  "a b -- a<b")
binary(">",  function(a, b) return bool(a > b) end,  "a b -- a>b")
binary("<=", function(a, b) return bool(a <= b) end, "a b -- a<=b")
binary(">=", function(a, b) return bool(a >= b) end, "a b -- a>=b")
binary("==", function(a, b) return bool(a == b) end, "a b -- a==b")
binary("!=", function(a, b) return bool(a ~= b) end, "a b -- a!=b")
binary("and", function(a, b) return bool(truthy(a) and truthy(b)) end, "a b -- a and b")
binary("or",  function(a, b) return bool(truthy(a) or truthy(b)) end,  "a b -- a or b")
unary("not", function(a) return bool(not truthy(a)) end, "a -- not a")

-- Constants
builtins["pi"] = { doc = "-- 3.14159…", fn = function(self) self.stack:push(math.pi) end }
builtins["e"]  = { doc = "-- 2.71828…", fn = function(self) self.stack:push(math.exp(1)) end }

-- Stack manipulation
builtins["dup"] = { doc = "a -- a a", fn = function(self)
  self.stack:need(1, "dup"); self.stack:push(self.stack:peek())
end }
builtins["drop"] = { doc = "a --", fn = function(self) self.stack:pop("drop") end }
builtins["swap"] = { doc = "a b -- b a", fn = function(self)
  self.stack:need(2, "swap")
  local b, a = self.stack:pop(), self.stack:pop()
  self.stack:push(b); self.stack:push(a)
end }
builtins["over"] = { doc = "a b -- a b a", fn = function(self)
  self.stack:need(2, "over"); self.stack:push(self.stack:peek(1))
end }
builtins["rot"] = { doc = "a b c -- b c a", fn = function(self)
  self.stack:need(3, "rot")
  local c, b, a = self.stack:pop(), self.stack:pop(), self.stack:pop()
  self.stack:push(b); self.stack:push(c); self.stack:push(a)
end }
builtins["clear"] = { doc = "... --", fn = function(self) self.stack:clear() end }
builtins["depth"] = { doc = "-- n", fn = function(self) self.stack:push(self.stack:size()) end }
builtins["sum"] = { doc = "... -- total (folds whole stack)", fn = function(self)
  local total = 0
  while self.stack:size() > 0 do total = total + self.stack:pop() end
  self.stack:push(total)
end }

-- Output
builtins["."] = { doc = "a -- (prints a)", fn = function(self)
  self:emit(format_number(self.stack:pop(".")))
end }
builtins[".s"] = { doc = "-- (prints the stack)", fn = function(self)
  self:emit(self:stack_string())
end }

Interpreter.builtins = builtins

---------------------------------------------------------------------------
-- Construction and state
---------------------------------------------------------------------------

--- Create an interpreter.
-- @param opts table|nil  { output = function(line) ... end, stack_limit = n }
function Interpreter.new(opts)
  opts = opts or {}
  local self = setmetatable({}, Interpreter)
  self.stack = Stack.new(opts.stack_limit)
  self.vars = {}
  self.funcs = {}
  self.output = opts.output or print
  self.depth = 0
  return self
end

function Interpreter:emit(line) self.output(line) end

function Interpreter:stack_string()
  local parts = {}
  for i, v in ipairs(self.stack:snapshot()) do parts[i] = format_number(v) end
  return "<" .. #parts .. "> " .. table.concat(parts, " ")
end

---------------------------------------------------------------------------
-- Evaluation
---------------------------------------------------------------------------

function Interpreter:exec_block(nodes)
  for _, node in ipairs(nodes) do self:exec(node) end
end

function Interpreter:call(name)
  local fn = self.funcs[name]
  if fn then
    if self.depth >= MAX_CALL_DEPTH then
      rpn_error("call depth exceeded (" .. MAX_CALL_DEPTH .. ") — runaway recursion in '" .. name .. "'?")
    end
    self.depth = self.depth + 1
    self:exec_block(fn)
    self.depth = self.depth - 1
    return
  end
  local b = builtins[name]
  if b then return b.fn(self, name) end
  local v = self.vars[name]
  if v ~= nil then return self.stack:push(v) end
  rpn_error("unknown word '" .. name .. "'")
end

function Interpreter:exec(node)
  local k = node.kind
  if k == "push" then
    self.stack:push(node.value)
  elseif k == "call" then
    self:call(node.name)
  elseif k == "store" then
    self.vars[node.name] = self.stack:pop("=" .. node.name)
  elseif k == "if" then
    local cond = self.stack:pop("if")
    if truthy(cond) then self:exec_block(node.yes) else self:exec_block(node.no) end
  elseif k == "def" then
    self.funcs[node.name] = node.body
  else
    rpn_error("internal: unknown node kind " .. tostring(k))
  end
end

local function copy_table(t)
  local c = {}
  for k, v in pairs(t) do c[k] = v end
  return c
end

--- Evaluate one line of source atomically.
-- @return boolean ok, string|nil error message
function Interpreter:run(source)
  local saved_stack = self.stack:snapshot()
  local saved_vars = copy_table(self.vars)
  local saved_funcs = copy_table(self.funcs)

  local ok, err = pcall(function()
    local program = parser.parse(lexer.tokenize(source))
    self.depth = 0
    self:exec_block(program)
  end)

  if ok then return true end

  -- Roll back so a bad line can't leave the session in a half-applied state.
  self.stack:restore(saved_stack)
  self.vars, self.funcs, self.depth = saved_vars, saved_funcs, 0
  if type(err) == "table" and err.rpn then return false, err.msg end
  -- Genuine Lua errors (bugs) are re-raised rather than hidden.
  error(err, 0)
end

--- Convenience: run source and return the stack contents (bottom first).
function Interpreter:eval(source)
  local ok, err = self:run(source)
  if not ok then return nil, err end
  return self.stack:snapshot()
end

return Interpreter

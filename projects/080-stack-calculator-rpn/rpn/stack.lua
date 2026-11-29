-- stack.lua
-- A bounds-checked operand stack. Underflow and overflow raise RPN errors
-- (tables with rpn = true) so the interpreter can report them cleanly.

local Stack = {}
Stack.__index = Stack

local DEFAULT_LIMIT = 10000

local function stack_error(msg)
  error({ rpn = true, msg = msg }, 0)
end

function Stack.new(limit)
  return setmetatable({ items = {}, n = 0, limit = limit or DEFAULT_LIMIT }, Stack)
end

function Stack:push(v)
  if self.n >= self.limit then stack_error("stack overflow (limit " .. self.limit .. ")") end
  self.n = self.n + 1
  self.items[self.n] = v
end

--- Pop one value; `word` names the operation for a friendlier error message.
function Stack:pop(word)
  if self.n == 0 then
    stack_error("stack underflow" .. (word and (" in '" .. word .. "'") or ""))
  end
  local v = self.items[self.n]
  self.items[self.n] = nil
  self.n = self.n - 1
  return v
end

--- Ensure at least k items exist before an operation starts, so a failing
--- binary operator never leaves the stack half-consumed.
function Stack:need(k, word)
  if self.n < k then
    stack_error(string.format("stack underflow in '%s' (needs %d, have %d)", word, k, self.n))
  end
end

function Stack:peek(depth)
  depth = depth or 0
  return self.items[self.n - depth]
end

function Stack:size() return self.n end

function Stack:clear()
  self.items, self.n = {}, 0
end

--- Shallow copy of the contents, bottom first.
function Stack:snapshot()
  local copy = {}
  for i = 1, self.n do copy[i] = self.items[i] end
  return copy
end

function Stack:restore(items)
  self.items, self.n = {}, #items
  for i = 1, #items do self.items[i] = items[i] end
end

return Stack

-- lexer.lua
-- Turns a line of RPN source text into a flat list of tokens.
--
-- Token shapes:
--   { type = "number", value = 3.5,  pos = 1 }
--   { type = "word",   value = "dup", pos = 5 }
--
-- Comments are stripped here so later stages never see them:
--   # ... end of line        (line comment)
--   ( ... )                  (inline comment, Forth style, must be space-separated)

local M = {}

--- Error helper: lexer errors carry a position so the REPL can point at them.
local function lex_error(msg, pos)
  error({ rpn = true, msg = string.format("%s (at column %d)", msg, pos) }, 0)
end

--- Try to read a token as a number. Accepts ints, decimals, exponents,
--- and an optional leading sign ("-3", "+2.5", "1e-3"). Returns nil otherwise,
--- which is what lets "-" on its own remain the subtraction word.
local function as_number(text)
  if text:match("^[+-]?%d+%.?%d*[eE][+-]?%d+$")
    or text:match("^[+-]?%d*%.?%d+[eE][+-]?%d+$")
    or text:match("^[+-]?%d+%.?%d*$")
    or text:match("^[+-]?%.%d+$") then
    return tonumber(text)
  end
  return nil
end

--- Split `source` into tokens.
-- @param source string
-- @return table list of tokens
function M.tokenize(source)
  local tokens = {}
  local in_comment = false
  local comment_start = 0

  -- %S+ yields maximal runs of non-space characters together with their start index.
  for start, text in source:gmatch("()(%S+)") do
    if in_comment then
      if text == ")" then in_comment = false end
    elseif text == "(" then
      in_comment, comment_start = true, start
    elseif text:sub(1, 1) == "#" then
      break -- rest of line is a comment
    else
      local n = as_number(text)
      if n then
        tokens[#tokens + 1] = { type = "number", value = n, pos = start }
      else
        tokens[#tokens + 1] = { type = "word", value = text:lower(), pos = start }
      end
    end
  end

  if in_comment then lex_error("unterminated ( comment", comment_start) end
  return tokens
end

M.as_number = as_number
return M

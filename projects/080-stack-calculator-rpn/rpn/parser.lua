-- parser.lua
-- Builds a small tree from the token list. RPN needs almost no grammar,
-- but three constructs nest and so need structure:
--
--   : name body ;              -- function definition (top level only)
--   cond if A else B then      -- conditional (else is optional)
--   =name                      -- store into variable (single token, parsed here)
--
-- Node shapes produced:
--   { kind = "push",  value = n }
--   { kind = "call",  name = "dup" }             -- builtin, variable or function
--   { kind = "store", name = "x" }
--   { kind = "if",    yes = {...}, no = {...} }
--   { kind = "def",   name = "sq", body = {...} }

local M = {}

local function parse_error(msg, tok)
  local where = tok and string.format(" (at column %d)", tok.pos) or ""
  error({ rpn = true, msg = msg .. where }, 0)
end

-- Words that are structural and therefore can never be redefined or stored to.
local RESERVED = { [":"] = true, [";"] = true, ["if"] = true, ["else"] = true, ["then"] = true }
M.RESERVED = RESERVED

local function valid_name(name)
  return name:match("^[%a_][%w_%-?]*$") ~= nil and not RESERVED[name]
end

--- Recursive-descent over a token cursor.
-- Parses a sequence until one of `stop` words is hit (and returns that word),
-- or until input ends (returns nil).
local function parse_seq(state, stop, in_def)
  local nodes = {}
  while state.i <= #state.tokens do
    local tok = state.tokens[state.i]
    state.i = state.i + 1

    if tok.type == "number" then
      nodes[#nodes + 1] = { kind = "push", value = tok.value }
    else
      local w = tok.value
      if stop and stop[w] then
        return nodes, w, tok
      elseif w == ":" then
        if in_def then parse_error("nested ':' definitions are not allowed", tok) end
        local name_tok = state.tokens[state.i]
        if not name_tok or name_tok.type ~= "word" or not valid_name(name_tok.value) then
          parse_error("expected a function name after ':'", name_tok or tok)
        end
        state.i = state.i + 1
        local body, ended = parse_seq(state, { [";"] = true }, true)
        if ended ~= ";" then parse_error("definition of '" .. name_tok.value .. "' missing ';'", tok) end
        nodes[#nodes + 1] = { kind = "def", name = name_tok.value, body = body }
      elseif w == "if" then
        local yes, ended = parse_seq(state, { ["else"] = true, ["then"] = true }, in_def)
        local no = {}
        if ended == "else" then
          no, ended = parse_seq(state, { ["then"] = true }, in_def)
        end
        if ended ~= "then" then parse_error("'if' without matching 'then'", tok) end
        nodes[#nodes + 1] = { kind = "if", yes = yes, no = no }
      elseif w == ";" or w == "else" or w == "then" then
        parse_error("unexpected '" .. w .. "'", tok)
      elseif w:match("^=[^=]") then -- "=x" stores; "==" stays the comparison word
        local name = w:sub(2)
        if not valid_name(name) then parse_error("invalid variable name '" .. name .. "'", tok) end
        nodes[#nodes + 1] = { kind = "store", name = name }
      else
        nodes[#nodes + 1] = { kind = "call", name = w, pos = tok.pos }
      end
    end
  end
  return nodes, nil
end

--- Parse a token list into a program (list of nodes).
function M.parse(tokens)
  local state = { tokens = tokens, i = 1 }
  local nodes = parse_seq(state, nil, false)
  return nodes
end

M.valid_name = valid_name
return M

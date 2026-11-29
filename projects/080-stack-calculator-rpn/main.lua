#!/usr/bin/env lua
-- main.lua — command-line front end for the RPN calculator.
--
-- Usage:
--   lua main.lua                 interactive REPL
--   lua main.lua -e "3 4 + ."    evaluate an expression and exit
--   lua main.lua file.rpn        run a script, one line at a time

-- Make `require("rpn.x")` work no matter which directory we're launched from.
local script_dir = (arg and arg[0] or ""):match("^(.*)[/\\]") or "."
package.path = script_dir .. "/?.lua;" .. package.path

local Interpreter = require("rpn.interpreter")

local HELP = [[
RPN calculator — values go on a stack, words operate on it.
  3 4 +            -> 7          numbers push, operators pop and push
  5 =x  x x *      -> 25         =name stores top of stack, name recalls it
  : sq dup * ;     defines sq    then `7 sq` -> 49
  a b > if X else Y then         conditional (0 is false, anything else true)
  .  print/pop top    .s  show stack    # comment   ( inline comment )
REPL commands:  :help  :words  :vars  :quit]]

local function list_words(interp)
  local names = {}
  for name in pairs(Interpreter.builtins) do names[#names + 1] = name end
  table.sort(names)
  local lines = {}
  for _, name in ipairs(names) do
    lines[#lines + 1] = string.format("  %-6s %s", name, Interpreter.builtins[name].doc or "")
  end
  local user = {}
  for name in pairs(interp.funcs) do user[#user + 1] = name end
  table.sort(user)
  if #user > 0 then lines[#lines + 1] = "user functions: " .. table.concat(user, " ") end
  return table.concat(lines, "\n")
end

local function list_vars(interp)
  local names = {}
  for name in pairs(interp.vars) do names[#names + 1] = name end
  table.sort(names)
  if #names == 0 then return "(no variables)" end
  local lines = {}
  for _, n in ipairs(names) do
    lines[#lines + 1] = string.format("  %s = %s", n, Interpreter.format_number(interp.vars[n]))
  end
  return table.concat(lines, "\n")
end

--- Run a sequence of lines; returns exit status (0 ok, 1 on first error).
local function run_lines(interp, lines, label)
  for lineno, line in ipairs(lines) do
    local ok, err = interp:run(line)
    if not ok then
      io.stderr:write(string.format("%s:%d: error: %s\n", label, lineno, err))
      return 1
    end
  end
  return 0
end

local function repl(interp)
  print("RPN calculator (Lua). Type :help for help, :quit to exit.")
  while true do
    io.write("rpn> ")
    io.flush()
    local line = io.read("l")
    if not line then print(); break end
    local cmd = line:match("^%s*(:%a+)%s*$")
    if cmd == ":quit" or cmd == ":q" then
      break
    elseif cmd == ":help" then
      print(HELP)
    elseif cmd == ":words" then
      print(list_words(interp))
    elseif cmd == ":vars" then
      print(list_vars(interp))
    elseif line:match("%S") then
      local ok, err = interp:run(line)
      if ok then
        print(interp:stack_string())
      else
        print("error: " .. err .. "  (stack unchanged)")
      end
    end
  end
end

local function main(argv)
  local interp = Interpreter.new()
  if argv[1] == "-h" or argv[1] == "--help" then
    print(HELP)
    return 0
  elseif argv[1] == "-e" then
    if not argv[2] then io.stderr:write("-e needs an expression\n"); return 2 end
    local status = run_lines(interp, { argv[2] }, "<expr>")
    -- If the expression left values behind and printed nothing, show them.
    if status == 0 and interp.stack:size() > 0 then print(interp:stack_string()) end
    return status
  elseif argv[1] then
    local fh, err = io.open(argv[1], "r")
    if not fh then io.stderr:write(err .. "\n"); return 2 end
    local lines = {}
    for line in fh:lines() do lines[#lines + 1] = line end
    fh:close()
    return run_lines(interp, lines, argv[1])
  else
    repl(interp)
    return 0
  end
end

os.exit(main(arg or {}))

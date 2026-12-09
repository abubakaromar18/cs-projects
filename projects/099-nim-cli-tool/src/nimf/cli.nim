## Command-line front end: argument parsing, dispatch and output formatting.
##
## ``run`` takes the argument list and two output streams and returns an exit
## code instead of touching stdout or calling ``quit``. That keeps every
## command unit-testable: the tests drive ``run`` with string streams.

import std/[streams, strutils, options, os]
import sizes, fnv, counter, walker, top, dupes

const
  version* = "0.1.0"
  usage* = """nimf - a fast file utility

Usage:
  nimf count [options] PATH...     lines, words, bytes, chars (like wc)
  nimf find  [options] [ROOT]      list files/dirs matching filters
  nimf top   [options] [ROOT]      largest files under ROOT
  nimf dupes [options] [ROOT...]   groups of byte-identical files
  nimf hash  FILE...               64-bit FNV-1a content hash

Filter options (count, find, top, dupes):
  -n, --name GLOB      match base name: * ? [abc] [a-z] [!x]
  -i, --ignore-case    case-insensitive --name / --exclude
  -x, --exclude GLOB   skip entries (and whole directories) named GLOB; repeatable
  -d, --depth N        descend at most N levels below ROOT
  -a, --hidden         include dotfiles and dot-directories
      --min-size SIZE  e.g. 10K, 1.5M, 2G
      --max-size SIZE

Command options:
  find:  -t, --type f|d     only files or only directories
         -l, --long         show sizes
  top:   -k, --count N      how many files (default 10)
  count: -b, --binary       also count binary files (skipped by default)
         -T, --total-only   print only the grand total
  dupes: -e, --empty        treat empty files as duplicates too

  -h, --help     show this help
  -v, --version  show version
"""

type
  Command = enum cmdNone, cmdCount, cmdFind, cmdTop, cmdDupes, cmdHash

  Config = object
    cmd: Command
    paths: seq[string]
    walk: WalkOptions
    long, binary, totalOnly, includeEmpty: bool
    topN: int

  UsageError = object of ValueError

proc fail(msg: string) {.noreturn.} =
  raise newException(UsageError, msg)

proc parseCommand(s: string): Command =
  case s
  of "count", "wc": cmdCount
  of "find", "ls": cmdFind
  of "top": cmdTop
  of "dupes", "dup": cmdDupes
  of "hash": cmdHash
  else: fail("unknown command '" & s & "' (try --help)")

proc parseIntArg(name, val: string): int =
  try: result = parseInt(val)
  except ValueError: fail("--" & name & " expects a number, got '" & val & "'")
  if result < 0: fail("--" & name & " must not be negative")

const
  flagOptions = ["i", "ignore-case", "a", "hidden", "l", "long", "b", "binary",
                 "T", "total-only", "e", "empty", "h", "help", "v", "version"]
  valueOptions = ["n", "name", "x", "exclude", "d", "depth", "min-size",
                  "max-size", "t", "type", "k", "count"]

type Token = tuple[isOpt: bool, key, val: string]

proc tokenize(args: seq[string]): seq[Token] =
  ## Splits argv into options and positionals. Accepted spellings:
  ##   --name GLOB   --name=GLOB   -n GLOB   -nGLOB   -n=GLOB
  ##   bundled flags: -ai  ==  -a -i      "--" ends option parsing
  ## Whether an option consumes the next argument is decided by the tables
  ## above, which is what makes "-k 5" work without ambiguity.
  var i = 0
  var onlyPositional = false
  while i < args.len:
    let a = args[i]
    inc i
    if onlyPositional or a.len < 2 or a[0] != '-':
      result.add (false, a, "")
    elif a == "--":
      onlyPositional = true
    elif a.startsWith("--"):
      var key = a[2 .. ^1]
      var val = ""
      let eq = key.find('=')
      if eq >= 0:
        val = key[eq + 1 .. ^1]
        key = key[0 ..< eq]
        if key notin valueOptions:
          fail("option '--" & key & "' does not take a value")
      elif key in valueOptions:
        if i >= args.len: fail("option '--" & key & "' needs a value")
        val = args[i]
        inc i
      result.add (true, key, val)
    else:
      # short option(s): walk the bundle until one of them takes a value
      var j = 1
      while j < a.len:
        let key = $a[j]
        inc j
        if key in valueOptions:
          var val = a[j .. ^1]
          if val.len > 0 and val[0] in {'=', ':'}: val = val[1 .. ^1]
          if val.len == 0:
            if i >= args.len: fail("option '-" & key & "' needs a value")
            val = args[i]
            inc i
          result.add (true, key, val)
          break
        result.add (true, key, "")

proc parseArgs(args: seq[string]): Config =
  result.walk = defaultWalkOptions()
  result.topN = 10
  for (isOpt, key, val) in tokenize(args):
    if not isOpt:
      if result.cmd == cmdNone: result.cmd = parseCommand(key)
      else: result.paths.add key
      continue
    if key notin flagOptions and key notin valueOptions:
      fail("unknown option '" & (if key.len == 1: "-" else: "--") & key &
           "' (try --help)")
    case key
    of "h", "help": result.cmd = cmdNone; result.paths = @["--help"]; return
    of "v", "version": result.cmd = cmdNone; result.paths = @["--version"]; return
    of "n", "name": result.walk.namePattern = val
    of "i", "ignore-case": result.walk.ignoreCase = true
    of "x", "exclude": result.walk.exclude.add val
    of "d", "depth": result.walk.maxDepth = parseIntArg("depth", val)
    of "a", "hidden": result.walk.hidden = true
    of "min-size", "max-size":
      var size: int64
      try: size = parseSize(val)
      except ValueError as e: fail(e.msg)
      if key == "min-size": result.walk.minSize = some(size)
      else: result.walk.maxSize = some(size)
    of "t", "type":
      case val
      of "f", "file": result.walk.kind = kfFiles
      of "d", "dir": result.walk.kind = kfDirs
      else: fail("--type expects 'f' or 'd', got '" & val & "'")
    of "l", "long": result.long = true
    of "k", "count": result.topN = parseIntArg("count", val)
    of "b", "binary": result.binary = true
    of "T", "total-only": result.totalOnly = true
    of "e", "empty": result.includeEmpty = true
    else: discard

# ---------------------------------------------------------------- commands

proc row(c: Counts, label: string): string =
  align($c.lines, 9) & align($c.words, 10) & align($c.bytes, 12) &
    align($c.chars, 12) & "  " & label

proc runCount(cfg: Config, o, err: Stream): int =
  if cfg.paths.len == 0: fail("count needs at least one PATH")
  var total: Counts
  var files = 0
  if not cfg.totalOnly:
    o.writeLine align("lines", 9) & align("words", 10) & align("bytes", 12) &
      align("chars", 12) & "  path"
  for root in cfg.paths:
    for e in collectFiles(@[root], cfg.walk):
      try:
        if not cfg.binary and looksBinary(e.path): continue
        let c = countFile(e.path)
        total += c
        inc files
        if not cfg.totalOnly: o.writeLine row(c, e.path)
      except IOError, OSError:
        err.writeLine "nimf: cannot read " & e.path
        result = 1
  if cfg.totalOnly:
    o.writeLine row(total, "total (" & $files & " files)")
  elif files != 1:
    o.writeLine row(total, "total (" & $files & " files)")

proc runFind(cfg: Config, o, err: Stream): int =
  let roots = if cfg.paths.len == 0: @["."] else: cfg.paths
  for root in roots:
    for e in walk(root, cfg.walk):
      let shown = if e.kind == ekDir: e.path & DirSep else: e.path
      if cfg.long:
        let size = if e.kind == ekDir: "-" else: humanSize(e.size)
        o.writeLine align(size, 7) & "  " & shown
      else:
        o.writeLine shown

proc runTop(cfg: Config, o, err: Stream): int =
  let roots = if cfg.paths.len == 0: @["."] else: cfg.paths
  let files = collectFiles(roots, cfg.walk)
  var shownTotal = 0'i64
  for e in topK(files, cfg.topN):
    shownTotal += e.size
    o.writeLine align(humanSize(e.size), 7) & "  " & e.path
  var all = 0'i64
  for f in files: all += f.size
  o.writeLine "-- top " & $min(cfg.topN, files.len) & " of " & $files.len &
    " files: " & humanSize(shownTotal) & " of " & humanSize(all)

proc runDupes(cfg: Config, o, err: Stream): int =
  let roots = if cfg.paths.len == 0: @["."] else: cfg.paths
  let files = collectFiles(roots, cfg.walk)
  var st: DupeStats
  let groups = findDupes(files, cfg.includeEmpty, st.addr)
  for i, g in groups:
    o.writeLine "[" & $(i + 1) & "] " & $g.paths.len & " x " & humanSize(g.size)
    for p in g.paths: o.writeLine "    " & p
  o.writeLine "-- " & $groups.len & " duplicate groups, " &
    humanSize(wasted(groups)) & " reclaimable (scanned " & $st.scanned &
    " files, " & $st.sizeCandidates & " shared a size, " & $st.hashed &
    " fully hashed)"

proc runHash(cfg: Config, o, err: Stream): int =
  if cfg.paths.len == 0: fail("hash needs at least one FILE")
  for path in cfg.paths:
    try:
      o.writeLine toHex(fnv1aFile(path)) & "  " & path
    except IOError, OSError:
      err.writeLine "nimf: cannot read " & path
      result = 1

proc run*(args: seq[string], o, err: Stream): int =
  ## Entry point. Returns 0 on success, 1 on runtime errors, 2 on usage errors.
  try:
    let cfg = parseArgs(args)
    case cfg.cmd
    of cmdNone:
      if cfg.paths == @["--version"]: o.writeLine "nimf " & version
      else:
        o.write usage
        if cfg.paths != @["--help"]: return 2
    of cmdCount: result = runCount(cfg, o, err)
    of cmdFind: result = runFind(cfg, o, err)
    of cmdTop: result = runTop(cfg, o, err)
    of cmdDupes: result = runDupes(cfg, o, err)
    of cmdHash: result = runHash(cfg, o, err)
  except UsageError as e:
    err.writeLine "nimf: " & e.msg
    result = 2
  except IOError, OSError:
    err.writeLine "nimf: " & getCurrentExceptionMsg()
    result = 1

## nimf - a fast, dependency-free file utility.
##
## This file is only the executable's entry point; all logic lives in the
## ``nimf/`` modules so it can be imported and tested as a library.

import std/[os, streams]
import nimf/cli

when isMainModule:
  let o = newFileStream(stdout)
  let err = newFileStream(stderr)
  let code = run(commandLineParams(), o, err)
  o.flush()
  err.flush()
  quit(code)

# Package
version       = "0.1.0"
author        = "cs-projects"
description   = "nimf - a fast, dependency-free file utility (count, find, top, dupes, hash)"
license       = "MIT"
srcDir        = "src"
bin           = @["nimf"]

# Dependencies
requires "nim >= 1.6.0"

task test, "Run the unit and CLI tests":
  exec "nim c -r --hints:off tests/test_all.nim"

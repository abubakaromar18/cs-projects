## Unit tests for every module plus end-to-end tests of the CLI through
## ``cli.run`` (no subprocesses needed). Run with ``nimble test`` or
## ``make test``.

import std/[unittest, os, streams, strutils, options, sequtils, times, algorithm]
import ../src/nimf/[glob, sizes, fnv, counter, walker, top, dupes, cli]

# ------------------------------------------------------------ fixture tree

let root = getTempDir() / ("nimf_test_" & $epochTime().int & "_" & $getCurrentProcessId())

proc mk(rel, content: string) =
  let p = root / rel
  createDir(p.parentDir)
  writeFile(p, content)

proc setupTree() =
  removeDir(root)
  createDir(root)
  let big = repeat("0123456789", 1000)          # 10_000 bytes
  mk("a.txt", "hello world\nsecond line\n")
  mk("b.txt", "hello world\nsecond line\n")      # dupe of a.txt
  mk("notes.md", "# Title\n\nsome *notes* here\n")
  mk("data/big1.bin", big)
  mk("data/big2.bin", big)                       # dupe of big1
  mk("data/big3.bin", big[0 ..< 9999] & "X")     # same size + same prefix, differs at end
  mk("data/deep/inner/z.txt", "z\n")
  mk("data/empty1", "")
  mk("data/empty2", "")
  mk(".hidden/secret.txt", "hello world\nsecond line\n")
  mk("bin/raw.dat", "abc\0def")
  mk("unicode.txt", "héllo wörld\n")             # 12 chars, 14 bytes

proc runCli(args: varargs[string]): tuple[code: int, output, errors: string] =
  let o = newStringStream()
  let e = newStringStream()
  result.code = run(@args, o, e)
  result.output = o.data
  result.errors = e.data

proc rel(paths: seq[string]): seq[string] =
  paths.mapIt(it.relativePath(root).replace('\\', '/'))

setupTree()

# ------------------------------------------------------------------- glob

suite "glob":
  test "literals, star and question mark":
    check globMatch("abc", "abc")
    check not globMatch("abc", "abd")
    check globMatch("*.nim", "cli.nim")
    check not globMatch("*.nim", "cli.nims")
    check globMatch("a?c", "abc")
    check not globMatch("a?c", "ac")
    check globMatch("*", "")
    check globMatch("**", "anything")
    check not globMatch("?", "")

  test "star backtracking":
    check globMatch("*ab*cd*", "xxabyycdzz")
    check globMatch("a*b*c", "abbbbc")
    check not globMatch("a*b*c", "abbbbcd")
    check globMatch("*a*a*a*b", "aaaaaaaaab")
    check not globMatch("*a*a*a*a*a*a*b", repeat('a', 200))  # stays linear

  test "character classes":
    check globMatch("[abc]x", "bx")
    check not globMatch("[abc]x", "dx")
    check globMatch("file[0-9].txt", "file7.txt")
    check not globMatch("file[0-9].txt", "fileA.txt")
    check globMatch("[!.]*", "visible")
    check not globMatch("[!.]*", ".hidden")
    check globMatch("[^a]", "b")
    check globMatch("[]]", "]")            # ']' first in a class is literal

  test "escapes and case":
    check globMatch("\\*.txt", "*.txt")
    check not globMatch("\\*.txt", "a.txt")
    check globMatch("*.TXT", "readme.txt", ignoreCase = true)
    check not globMatch("*.TXT", "readme.txt")
    check globMatch("[A-Z]*", "readme", ignoreCase = true)

  test "unterminated class is an error":
    expect ValueError:
      discard globMatch("[abc", "a")

# ------------------------------------------------------------------ sizes

suite "sizes":
  test "parse":
    check parseSize("0") == 0
    check parseSize("512") == 512
    check parseSize("1K") == 1024
    check parseSize("1kb") == 1024
    check parseSize("2KiB") == 2048
    check parseSize("1.5M") == 1_572_864
    check parseSize(" 3G ") == 3'i64 * 1024 * 1024 * 1024
    check parseSize("10B") == 10

  test "parse errors":
    for bad in ["", "K", "12Q", "1.2.3", "-5"]:
      expect ValueError:
        discard parseSize(bad)

  test "human":
    check humanSize(0) == "0B"
    check humanSize(1023) == "1023B"
    check humanSize(1024) == "1K"
    check humanSize(1536) == "1.5K"
    check humanSize(10_000) == "9.8K"
    check humanSize(50 * 1024 * 1024) == "50M"
    check humanSize(parseSize("2.5G")) == "2.5G"

# -------------------------------------------------------------------- fnv

suite "fnv1a":
  test "known vectors":
    # reference values from the FNV specification test suite
    check fnv1a("") == 0xcbf29ce484222325'u64
    check fnv1a("a") == 0xaf63dc4c8601ec8c'u64
    check fnv1a("foobar") == 0x85944171f73967e8'u64

  test "streaming equals one-shot, across chunk boundaries":
    let text = repeat("The quick brown fox. ", 10_000)   # > one 64 KiB chunk
    check fnv1aStream(newStringStream(text)) == fnv1a(text)
    check fnv1aStream(newStringStream(text), 10) == fnv1a(text[0 ..< 10])

  test "file hashing and hex":
    check fnv1aFile(root / "a.txt") == fnv1aFile(root / "b.txt")
    check fnv1aFile(root / "a.txt") != fnv1aFile(root / "notes.md")
    check toHex(0x00ff'u64) == "00000000000000ff"
    check toHex(fnv1a("")) == "cbf29ce484222325"

# ---------------------------------------------------------------- counter

suite "counter":
  test "basic counts":
    let c = countString("hello world\nsecond line\n")
    check c.lines == 2
    check c.words == 4
    check c.bytes == 24
    check c.chars == 24
    check c.maxLineLen == 11

  test "edge cases":
    check countString("").words == 0
    check countString("no newline").lines == 0
    check countString("no newline").words == 2
    check countString("  \t lots   of\n\n space ").words == 3
    check countString("a\r\nb\r\n").lines == 2

  test "utf-8 characters vs bytes":
    let c = countFile(root / "unicode.txt")
    check c.bytes == 14
    check c.chars == 12
    check c.words == 2

  test "binary detection":
    check looksBinary(root / "bin/raw.dat")
    check not looksBinary(root / "a.txt")

  test "large file across chunk boundary":
    let s = repeat("word ", 30_000) & "\n"          # 150 001 bytes
    let c = countString(s)
    check c.words == 30_000
    check c.lines == 1

# ----------------------------------------------------------------- walker

suite "walker":
  test "default walk skips hidden, sorted pre-order":
    let paths = rel(toSeq(walk(root)).mapIt(it.path))
    check ".hidden" notin paths
    check ".hidden/secret.txt" notin paths
    check paths[0] == "a.txt"
    check paths.find("data") < paths.find("data/big1.bin")
    check paths.find("data/deep") < paths.find("data/deep/inner/z.txt")

  test "hidden option":
    var o = defaultWalkOptions()
    o.hidden = true
    check ".hidden/secret.txt" in rel(toSeq(walk(root, o)).mapIt(it.path))

  test "name glob and kind":
    var o = defaultWalkOptions()
    o.namePattern = "*.txt"
    o.kind = kfFiles
    check rel(toSeq(walk(root, o)).mapIt(it.path)) ==
      @["a.txt", "b.txt", "data/deep/inner/z.txt", "unicode.txt"]
    o.namePattern = ""
    o.kind = kfDirs
    check rel(toSeq(walk(root, o)).mapIt(it.path)) ==
      @["bin", "data", "data/deep", "data/deep/inner"]

  test "depth limit":
    var o = defaultWalkOptions()
    o.maxDepth = 0
    let paths = rel(toSeq(walk(root, o)).mapIt(it.path))
    check "data" in paths
    check "data/big1.bin" notin paths

  test "exclude prunes whole subtree":
    var o = defaultWalkOptions()
    o.exclude = @["deep"]
    let paths = rel(toSeq(walk(root, o)).mapIt(it.path))
    check "data/big1.bin" in paths
    check paths.allIt(not it.contains("deep"))

  test "size filters":
    var o = defaultWalkOptions()
    o.minSize = some(5000'i64)
    check rel(toSeq(walk(root, o)).mapIt(it.path)) ==
      @["data/big1.bin", "data/big2.bin", "data/big3.bin"]
    o.minSize = none(int64)
    o.maxSize = some(0'i64)
    check rel(toSeq(walk(root, o)).mapIt(it.path)) == @["data/empty1", "data/empty2"]

  test "single file root and missing root":
    check toSeq(walk(root / "a.txt")).len == 1
    expect IOError:
      for e in walk(root / "does-not-exist"): discard

# -------------------------------------------------------------------- top

suite "top-k":
  proc e(path: string, size: int64): Entry = Entry(path: path, kind: ekFile, size: size)

  test "returns k largest, biggest first":
    let es = @[e("a", 5), e("b", 50), e("c", 1), e("d", 20), e("e", 30)]
    check topK(es, 3).mapIt(it.path) == @["b", "e", "d"]

  test "k larger than input, zero and ties":
    let es = @[e("x", 1), e("y", 2)]
    check topK(es, 10).mapIt(it.path) == @["y", "x"]
    check topK(es, 0).len == 0
    let ties = @[e("b", 7), e("a", 7), e("c", 7)]
    check topK(ties, 2).mapIt(it.path) == @["a", "b"]   # ties by path

  test "agrees with full sort on many items":
    var es: seq[Entry]
    for i in 0 ..< 500: es.add e($i, int64((i * 7919) mod 1000))
    let expected = es.sortedByIt(-it.size)[0 ..< 25].mapIt(it.size)
    check topK(es, 25).mapIt(it.size) == expected

# ------------------------------------------------------------------ dupes

suite "dupes":
  test "finds identical files and rejects same-size look-alikes":
    var st: DupeStats
    let groups = findDupes(collectFiles(@[root], defaultWalkOptions()), stats = st.addr)
    check groups.len == 2
    check rel(groups[0].paths) == @["data/big1.bin", "data/big2.bin"]  # most waste first
    check rel(groups[1].paths) == @["a.txt", "b.txt"]
    check wasted(groups) == 10_000 + 24
    check st.hashed == 3          # only the three 10 KB files needed a full hash

  test "empty files only when asked":
    let files = collectFiles(@[root], defaultWalkOptions())
    let groups = findDupes(files, includeEmpty = true)
    check groups.anyIt(rel(it.paths) == @["data/empty1", "data/empty2"])

  test "hidden duplicates are found with hidden option":
    var o = defaultWalkOptions()
    o.hidden = true
    let groups = findDupes(collectFiles(@[root], o))
    check groups.anyIt(it.paths.len == 3)

  test "byte-for-byte comparison":
    check sameContent(root / "a.txt", root / "b.txt")
    check not sameContent(root / "data/big1.bin", root / "data/big3.bin")
    check not sameContent(root / "a.txt", root / "notes.md")

# -------------------------------------------------------------------- cli

suite "cli":
  test "help and version":
    let h = runCli("--help")
    check h.code == 0
    check "Usage:" in h.output
    check runCli("-v").output.strip == "nimf " & version
    check runCli().code == 2

  test "usage errors exit 2 with a message":
    check runCli("frobnicate").code == 2
    let r = runCli("find", root, "--bogus")
    check r.code == 2
    check "unknown option" in r.errors
    check runCli("find", root, "-n").errors.contains("needs a value")
    check runCli("find", root, "--min-size", "12Q").code == 2
    check runCli("find", root, "--type", "x").code == 2
    check runCli("top", root, "-k", "many").code == 2
    check runCli("count").code == 2

  test "find with spaced, attached and bundled options":
    let a = runCli("find", root, "-n", "*.txt", "-t", "f")
    let b = runCli("find", root, "--name=*.txt", "-tf")
    check a.code == 0
    check a.output == b.output
    check a.output.splitLines.filterIt(it.len > 0).len == 4
    let hidden = runCli("find", root, "-ai", "-n", "SECRET*")   # bundle: -a -i
    check "secret.txt" in hidden.output

  test "find --long shows sizes and marks directories":
    let r = runCli("find", root, "-l", "-d", "0")
    check "24B  " in r.output
    check ("data" & DirSep) in r.output

  test "count":
    let r = runCli("count", root / "a.txt")
    check r.code == 0
    check r.output.splitLines[1].splitWhitespace[0 .. 3] == @["2", "4", "24", "24"]
    let t = runCli("count", "-T", "-n", "*.txt", root)
    check t.output.splitWhitespace[0 .. 3] == @["6", "11", "64", "62"]
    check "4 files" in t.output

  test "count skips binaries unless -b":
    check "raw.dat" notin runCli("count", root / "bin").output
    check "raw.dat" in runCli("count", "-b", root / "bin").output

  test "top":
    let r = runCli("top", root, "-k", "2")
    let lines = r.output.splitLines
    check "9.8K" in lines[0]
    check "big1.bin" in lines[0]
    check "big2.bin" in lines[1]
    check lines[2].startsWith("-- top 2 of")

  test "dupes":
    let r = runCli("dupes", root)
    check r.code == 0
    check "[1] 2 x 9.8K" in r.output
    check "-- 2 duplicate groups" in r.output
    check "big3.bin" notin r.output

  test "hash":
    let r = runCli("hash", root / "a.txt", root / "b.txt")
    let lines = r.output.splitLines
    check lines[0].split("  ")[0] == lines[1].split("  ")[0]
    check lines[0].split("  ")[0].len == 16
    let missing = runCli("hash", root / "nope")
    check missing.code == 1
    check "cannot read" in missing.errors

removeDir(root)

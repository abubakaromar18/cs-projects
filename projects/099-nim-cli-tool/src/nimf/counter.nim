## Line / word / byte / character counting - a streaming ``wc``.
##
## The counter is a tiny state machine over the byte stream: it only has to
## remember whether the previous byte was inside a word. That makes it
## O(n) time, O(1) memory, and lets it process files larger than RAM.

import std/streams

type
  Counts* = object
    lines*, words*, bytes*, chars*: int64
    maxLineLen*: int64   ## longest line in characters, excluding the newline

proc `+=`*(a: var Counts, b: Counts) =
  a.lines += b.lines
  a.words += b.words
  a.bytes += b.bytes
  a.chars += b.chars
  a.maxLineLen = max(a.maxLineLen, b.maxLineLen)

proc isUtf8Continuation(c: char): bool {.inline.} =
  # bytes 10xxxxxx continue a multi-byte UTF-8 sequence; every other byte
  # starts a new code point, so counting non-continuation bytes counts chars
  (ord(c) and 0xC0) == 0x80

proc countStream*(s: Stream): Counts =
  const chunk = 64 * 1024
  var buf = newString(chunk)
  var inWord = false
  var lineLen = 0'i64
  while true:
    let n = s.readData(buf[0].addr, chunk)
    if n <= 0: break
    result.bytes += n
    for i in 0 ..< n:
      let c = buf[i]
      if not isUtf8Continuation(c):
        inc result.chars
        if c != '\n': inc lineLen
      if c == '\n':
        inc result.lines
        result.maxLineLen = max(result.maxLineLen, lineLen)
        lineLen = 0
      if c in {' ', '\t', '\n', '\r', '\v', '\f'}:
        inWord = false
      elif not inWord:
        inWord = true
        inc result.words
  result.maxLineLen = max(result.maxLineLen, lineLen)

proc countString*(text: string): Counts =
  runnableExamples:
    let c = countString("hello world\nnim\n")
    assert c.lines == 2 and c.words == 3 and c.bytes == 16
  let s = newStringStream(text)
  defer: s.close()
  countStream(s)

proc countFile*(path: string): Counts =
  let s = openFileStream(path, fmRead)
  defer: s.close()
  countStream(s)

proc looksBinary*(path: string, probe = 8192): bool =
  ## Heuristic used by grep/git: a NUL byte in the first few KiB means binary.
  let s = openFileStream(path, fmRead)
  defer: s.close()
  var buf = newString(probe)
  let n = s.readData(buf[0].addr, probe)
  for i in 0 ..< max(n, 0):
    if buf[i] == '\0': return true
  false

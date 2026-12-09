## Shell-style wildcard matching.
##
## Supports:
##   *        any run of characters (including the empty run)
##   ?        exactly one character
##   [abc]    one character from the set
##   [a-z]    one character from the range
##   [!abc]   one character NOT in the set (``[^abc]`` also works)
##   \x       a literal ``x``
##
## The algorithm is the classic linear "greedy star with single backtrack
## point": when we meet a ``*`` we remember where it was and where the text
## was; on a later mismatch we retry with the star swallowing one more char.
## Because only the *most recent* star needs to be remembered, the worst case
## is O(len(pattern) * len(text)) with O(1) extra memory - no recursion and
## no exponential blow-up on patterns like ``*a*a*a*a*b``.

import std/strutils

proc matchClass(pattern: string, p: var int, c: char, ignoreCase: bool): bool =
  ## Matches ``c`` against the bracket expression starting at ``pattern[p]``
  ## (which is ``'['``). On return ``p`` points just past the closing ``]``.
  ## Raises ``ValueError`` if the class is never closed.
  var i = p + 1
  var negate = false
  if i < pattern.len and pattern[i] in {'!', '^'}:
    negate = true
    inc i
  let cc = if ignoreCase: c.toLowerAscii else: c
  var matched = false
  var first = true
  while i < pattern.len and (pattern[i] != ']' or first):
    first = false
    var lo = pattern[i]
    if lo == '\\' and i + 1 < pattern.len:
      inc i
      lo = pattern[i]
    var hi = lo
    if i + 2 < pattern.len and pattern[i + 1] == '-' and pattern[i + 2] != ']':
      hi = pattern[i + 2]
      i += 2
    if ignoreCase:
      lo = lo.toLowerAscii
      hi = hi.toLowerAscii
    if cc >= lo and cc <= hi:
      matched = true
    inc i
  if i >= pattern.len:
    raise newException(ValueError, "unterminated '[' in glob: " & pattern)
  p = i + 1
  result = matched xor negate

proc globMatch*(pattern, text: string, ignoreCase = false): bool =
  ## Returns true if the whole of ``text`` matches ``pattern``.
  runnableExamples:
    assert globMatch("*.nim", "glob.nim")
    assert not globMatch("*.nim", "glob.nims")
    assert globMatch("data_??.csv", "data_07.csv")
    assert globMatch("[!.]*", "visible")
  var p, t = 0
  var starP = -1          # index in pattern just after the last '*'
  var starT = 0           # text index that star is currently aligned to
  while t < text.len:
    var advanced = false
    if p < pattern.len:
      case pattern[p]
      of '*':
        # collapse consecutive stars, remember backtrack point
        while p < pattern.len and pattern[p] == '*': inc p
        if p == pattern.len: return true   # trailing star eats the rest
        starP = p
        starT = t
        continue
      of '?':
        inc p; inc t; advanced = true
      of '[':
        var q = p
        if matchClass(pattern, q, text[t], ignoreCase):
          p = q; inc t; advanced = true
      of '\\':
        if p + 1 < pattern.len and pattern[p + 1] == text[t]:
          p += 2; inc t; advanced = true
      else:
        let a = if ignoreCase: pattern[p].toLowerAscii else: pattern[p]
        let b = if ignoreCase: text[t].toLowerAscii else: text[t]
        if a == b:
          inc p; inc t; advanced = true
    if not advanced:
      if starP < 0: return false
      # backtrack: let the last star absorb one more character
      inc starT
      t = starT
      p = starP
  # text exhausted: remaining pattern must be all stars
  while p < pattern.len and pattern[p] == '*': inc p
  result = p == pattern.len

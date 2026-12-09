## Parsing and pretty-printing byte sizes ("10K", "1.5MiB" <-> 1536 KiB).
##
## Units are binary (powers of 1024), matching what `ls -h` and `du -h` print.

import std/[strutils, math]

const units = ["B", "K", "M", "G", "T", "P"]

proc parseSize*(s: string): int64 =
  ## Parses a size such as ``512``, ``4k``, ``1.5M``, ``2GiB`` or ``10KB``.
  ## Raises ``ValueError`` on malformed input or negative values.
  runnableExamples:
    assert parseSize("512") == 512
    assert parseSize("4k") == 4096
    assert parseSize("1.5M") == 1_572_864
  let raw = s.strip
  if raw.len == 0:
    raise newException(ValueError, "empty size")
  var i = 0
  while i < raw.len and raw[i] in {'0'..'9', '.'}: inc i
  let numPart = raw[0 ..< i]
  var unitPart = raw[i .. ^1].strip.toUpperAscii
  if numPart.len == 0:
    raise newException(ValueError, "size has no number: " & s)
  # accept K, KB, KIB (and the same for the other units)
  for suffix in ["IB", "B"]:
    if unitPart.len > 1 and unitPart.endsWith(suffix):
      unitPart = unitPart[0 ..< unitPart.len - suffix.len]
      break
  if unitPart.len == 0: unitPart = "B"
  let idx = units.find(unitPart)
  if idx < 0:
    raise newException(ValueError, "unknown size unit '" & unitPart & "' in " & s)
  let value = parseFloat(numPart) * pow(1024.0, idx.float)
  if value > float(high(int64)):
    raise newException(ValueError, "size too large: " & s)
  result = int64(round(value))

proc humanSize*(bytes: int64): string =
  ## Formats a byte count with at most one decimal: ``1536`` -> ``"1.5K"``.
  runnableExamples:
    assert humanSize(0) == "0B"
    assert humanSize(1536) == "1.5K"
    assert humanSize(10 * 1024 * 1024) == "10M"
  var v = bytes.float
  var i = 0
  while abs(v) >= 1024.0 and i < units.high:
    v /= 1024.0
    inc i
  if i == 0:
    return $bytes & "B"
  # one decimal below 10, whole numbers above (like `ls -h`)
  let text = if v < 10.0: formatFloat(v, ffDecimal, 1) else: $int(round(v))
  result = (if text.endsWith(".0"): text[0 ..< text.len - 2] else: text) & units[i]

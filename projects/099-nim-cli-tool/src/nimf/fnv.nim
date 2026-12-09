## FNV-1a, a tiny non-cryptographic 64-bit hash.
##
## FNV-1a is "xor the byte in, then multiply by a prime". It is not
## collision-resistant against an attacker, but it is fast, streamable and
## spreads typical file contents well - perfect for a first-pass duplicate
## detector, which then confirms candidates byte-by-byte anyway.

import std/streams

const
  fnvOffset* = 0xcbf29ce484222325'u64
  fnvPrime*  = 0x100000001b3'u64
  chunkSize = 64 * 1024

type Fnv1a* = object
  ## Incremental hasher: feed it chunks, read ``state`` at any time.
  state*: uint64

proc initFnv1a*(): Fnv1a = Fnv1a(state: fnvOffset)

proc update*(h: var Fnv1a, data: openArray[char]) =
  ## Mixes ``data`` into the hash. uint64 arithmetic wraps, as FNV requires.
  var s = h.state
  for c in data:
    s = (s xor uint64(ord(c))) * fnvPrime
  h.state = s

proc fnv1a*(data: string): uint64 =
  runnableExamples:
    assert fnv1a("") == 0xcbf29ce484222325'u64
    assert fnv1a("a") == 0xaf63dc4c8601ec8c'u64
  var h = initFnv1a()
  h.update(data)
  h.state

proc fnv1aStream*(s: Stream, limit = -1): uint64 =
  ## Hashes a stream in fixed-size chunks so memory use is constant no matter
  ## how large the file is. ``limit >= 0`` hashes only the first ``limit`` bytes.
  var h = initFnv1a()
  var buf = newString(chunkSize)
  var remaining = limit
  while remaining != 0:
    let want = if remaining < 0: chunkSize else: min(chunkSize, remaining)
    let n = s.readData(buf[0].addr, want)
    if n <= 0: break
    h.update(buf.toOpenArray(0, n - 1))
    if remaining > 0: remaining -= n
  h.state

proc fnv1aFile*(path: string, limit = -1): uint64 =
  let s = openFileStream(path, fmRead)
  defer: s.close()
  fnv1aStream(s, limit)

proc toHex*(h: uint64): string =
  const digits = "0123456789abcdef"
  result = newString(16)
  var v = h
  for i in countdown(15, 0):
    result[i] = digits[int(v and 0xf)]
    v = v shr 4

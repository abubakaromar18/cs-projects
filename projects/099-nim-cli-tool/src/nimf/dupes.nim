## Duplicate-file detection as a funnel of increasingly expensive filters.
##
##   1. group by size           - free: we already have it from the walk
##   2. group by hash of first 4 KiB  - one small read per candidate
##   3. group by hash of whole file   - one full read per remaining candidate
##   4. confirm byte-for-byte         - rules out the (tiny) hash-collision risk
##
## Each stage only sees files that survived the previous one, and most files
## have a unique size, so the vast majority are never opened at all.

import std/[tables, algorithm, streams]
import walker, fnv

const prefixBytes = 4096

type
  DupeGroup* = object
    size*: int64
    paths*: seq[string]   ## sorted; the first one is the "original"

  DupeStats* = object
    scanned*, sizeCandidates*, hashed*: int

proc sameContent*(a, b: string): bool =
  ## Byte-by-byte comparison in chunks; stops at the first difference.
  let sa = openFileStream(a, fmRead)
  defer: sa.close()
  let sb = openFileStream(b, fmRead)
  defer: sb.close()
  const chunk = 64 * 1024
  var ba = newString(chunk)
  var bb = newString(chunk)
  while true:
    let na = sa.readData(ba[0].addr, chunk)
    let nb = sb.readData(bb[0].addr, chunk)
    if na != nb: return false
    if na <= 0: return true
    if not equalMem(ba[0].addr, bb[0].addr, na): return false

proc splitBy(group: seq[Entry], key: proc (e: Entry): uint64): seq[seq[Entry]] =
  ## Partitions ``group`` by ``key`` and keeps only buckets with >= 2 members.
  var buckets = initOrderedTable[uint64, seq[Entry]]()
  for e in group:
    var k: uint64
    try: k = key(e)
    except IOError, OSError: continue   # unreadable: can't be a known dupe
    buckets.mgetOrPut(k, @[]).add e
  for _, b in buckets:
    if b.len > 1: result.add b

proc confirm(group: seq[Entry]): seq[seq[Entry]] =
  ## Splits a same-hash group into true equivalence classes of identical
  ## content. Almost always returns ``@[group]`` unchanged.
  var remaining = group
  while remaining.len > 1:
    let head = remaining[0]
    var same = @[head]
    var rest: seq[Entry]
    for e in remaining[1 .. ^1]:
      if sameContent(head.path, e.path): same.add e else: rest.add e
    if same.len > 1: result.add same
    remaining = rest

proc findDupes*(files: seq[Entry], includeEmpty = false,
                stats: ptr DupeStats = nil): seq[DupeGroup] =
  ## Groups byte-identical files. Groups are ordered by wasted space
  ## (size * (count - 1)), largest first.
  var bySize = initOrderedTable[int64, seq[Entry]]()
  for f in files:
    if f.kind != ekFile: continue
    if f.size == 0 and not includeEmpty: continue
    bySize.mgetOrPut(f.size, @[]).add f
  var st = DupeStats(scanned: files.len)
  for size, group in bySize:
    if group.len < 2: continue
    st.sizeCandidates += group.len
    for g1 in splitBy(group, proc (e: Entry): uint64 = fnv1aFile(e.path, prefixBytes)):
      # files no bigger than the prefix are already fully hashed
      let g2s = if size <= prefixBytes: @[g1]
                else:
                  st.hashed += g1.len
                  splitBy(g1, proc (e: Entry): uint64 = fnv1aFile(e.path))
      for g2 in g2s:
        for g3 in confirm(g2):
          var paths: seq[string]
          for e in g3: paths.add e.path
          paths.sort()
          result.add DupeGroup(size: size, paths: paths)
  result.sort(proc (a, b: DupeGroup): int =
    let wa = a.size * int64(a.paths.len - 1)
    let wb = b.size * int64(b.paths.len - 1)
    if wa != wb: cmp(wb, wa) else: cmp(a.paths[0], b.paths[0]))
  if stats != nil: stats[] = st

proc wasted*(groups: seq[DupeGroup]): int64 =
  ## Bytes that could be reclaimed by keeping one copy per group.
  for g in groups: result += g.size * int64(g.paths.len - 1)

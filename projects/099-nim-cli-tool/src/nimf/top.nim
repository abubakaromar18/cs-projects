## "Largest N files" using a bounded min-heap.
##
## Sorting every file would cost O(n log n) time and O(n) memory. Instead we
## keep a min-heap of at most k entries: each new file is compared against the
## smallest of the current top-k (the heap's root) and replaces it only if it
## is bigger. That is O(n log k) time and O(k) memory - streaming-friendly.

import std/[heapqueue, algorithm]
import walker

type Ranked = object
  e: Entry

proc `<`(a, b: Ranked): bool =
  # ties broken by path so results are deterministic; the "smaller" entry
  # is the one that gets evicted first
  if a.e.size != b.e.size: a.e.size < b.e.size
  else: a.e.path > b.e.path

proc topK*(entries: openArray[Entry], k: int): seq[Entry] =
  ## Returns the ``k`` largest entries, biggest first.
  if k <= 0: return @[]
  var heap = initHeapQueue[Ranked]()
  for e in entries:
    let r = Ranked(e: e)
    if heap.len < k:
      heap.push r
    elif heap[0] < r:
      discard heap.replace(r)       # pop smallest + push, in one sift
  while heap.len > 0:
    result.add heap.pop().e
  result.reverse()

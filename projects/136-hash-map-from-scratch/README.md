# Hash Map From Scratch (C)

A hash map in plain C11 that uses open addressing. It supports three collision strategies (linear probing, quadratic probing and Robin Hood hashing). The table resizes itself both up and down, and a benchmark harness compares the strategies at different load factors.

Keys are arbitrary byte strings, and the map keeps its own copy of each one. Values are opaque `void *` pointers. Entries sit in one flat array of slots, with no linked buckets and no allocation per node beyond the key copy.

## Key CS concepts

| Concept | Where |
|---|---|
| **Open addressing**: every entry lives in the table itself, and collisions are resolved by probing | `find_index`, `place_new` in `src/hashmap.c` |
| **Linear probing**: `h, h+1, h+2, …`, which is cache-friendly but suffers *primary clustering* | `probe_at` |
| **Quadratic probing** with triangular numbers `h + i(i+1)/2`. With a power-of-two table this visits every slot exactly once | `probe_at` |
| **Robin Hood hashing**: on insert, a "poor" entry (far from home) displaces a "rich" one (near home). Probe lengths get a much smaller variance, and lookups can stop early | `place_new`, `find_index` |
| **Tombstones vs. backward-shift deletion**: linear and quadratic probing must leave markers when a key is removed. Robin Hood slides the following entries back instead and never needs a marker | `hm_remove` |
| **Load factor and amortised resizing**: the table doubles at `max_load` and halves when it falls below a quarter of that. A same-size rehash clears tombstones when they are what filled the table | `ensure_room`, `maybe_shrink`, `resize` |
| **Power-of-two masking**: `hash & (cap-1)` instead of `%` | `struct hashmap.mask` |
| **Hash quality**: seeded FNV-1a followed by a SplitMix64 avalanche finaliser, so the low bits used for indexing are well mixed. The seed provides hash-flooding resistance | `hm_hash_bytes` |
| **Cached hashes**: each slot stores the full 64-bit hash. Resizing never re-hashes a key, and a mismatch is usually rejected by comparing one integer | `slot.hash` |
| **Invariant checking and differential testing** | `hm_check_invariants`, `tests/` |

## Layout

```
include/hashmap.h     public API
src/hashmap.c         implementation
tests/test_hashmap.c  unit + property + differential tests (all 3 strategies)
bench/bench.c         benchmark: insert / hit / miss / delete / churn
examples/wordfreq.c   word-frequency counter built on the map
Makefile
```

## Build, test, run

Requirements: a C11 compiler (gcc or clang) and `make`. Valgrind is optional.

```sh
make            # library, tests, benchmark, example
make test       # run the test suite
make sanitize   # tests under AddressSanitizer + UBSan
make valgrind   # tests under valgrind leak checking
make bench      # 1M keys; `make bench N=200000` for a quicker run
make demo       # word frequencies of this README
```

## API at a glance

```c
#include "hashmap.h"

hm_options opts = { .probe = HM_PROBE_ROBIN_HOOD, .max_load = 0.9, .seed = 1234 };
hashmap *m = hm_new(&opts);            /* or hm_new(NULL) for defaults */

hm_put_str(m, "apple", &apple, NULL);  /* HM_INSERTED */
void *old;
hm_put_str(m, "apple", &other, &old);  /* HM_UPDATED, old == &apple */

void *v;
if (hm_get_str(m, "apple", &v)) { /* ... */ }
hm_remove_str(m, "apple", NULL);

uint32_t id = 7;                       /* any bytes can be a key */
hm_put(m, &id, sizeof id, ptr, NULL);

hm_iter it = HM_ITER_INIT;
const void *key; size_t klen; void *val;
while (hm_next(m, &it, &key, &klen, &val)) { /* ... */ }

hm_stats st = hm_get_stats(m);         /* load, avg/max probe, tombstones */
hm_free(m);
```

The defaults are linear probing with `max_load` 0.75, or 0.9 for Robin Hood, and an initial capacity of 8.

## Example output

Test suite:

```
[linear]
  empty                        ok
  put/get/update               ok
  ...
  differential vs reference    ok
[quadratic]
  ...
[robin-hood]
  ...
[general]
  hash function                ok
  options                      ok
  robin hood variance          ok

820 checks, 0 failures
```

Benchmark (`./build/bench 200000 int`, run on a shared cloud VM, so treat the timings as noisy):

```
strategy    load   insert      hit     miss   delete    churn  avgprb maxprb     tombs
linear      0.50    221.8     90.1     56.2    271.8    289.7    1.31     21     29101
quadratic   0.50    132.6     89.2     69.6    236.4    286.3    1.29     15     29858
robin-hood  0.50    136.3     71.1     45.8    164.4    147.0    1.31      8         0
linear      0.90    106.2     65.3     68.9    161.5    181.0    2.60    131     33508
quadratic   0.90    108.4     72.7     66.0    161.8    193.6    2.05     52     40605
robin-hood  0.90    156.6     71.8     44.8    151.3    150.8    2.60     21         0
```

Things to notice:

- **Average probe lengths are identical** for linear and Robin Hood. Both are linear probing, and Robin Hood only changes *who* waits. The **maximum** is what drops, from 131 to 21 at a load factor of 0.9. The test suite checks this property.
- Quadratic probing breaks up primary clusters, so at high load it has a lower average and a lower maximum than linear probing.
- Robin Hood misses are the cheapest, because a lookup can stop as soon as it reaches an entry that is closer to its home slot.
- Linear and quadratic probing build up tombstones under churn, and Robin Hood never has any.

Word counter (`cat README.md PROJECTS.md | ./build/wordfreq 5`):

```
8995 words, 2516 distinct
    281  projects
    269  intermediate
    227  starter
    156  python
    154  and
table: capacity 4096, load 0.61, avg probe 1.80, max probe 8
```

## Design notes

- **Keys are copied, values are not.** The map frees its key copies in `hm_free`, `hm_remove` and `hm_clear`. Values belong to the caller.
- **NULL is a valid value.** `hm_get` returns a `bool`, so a NULL value is never confused with a missing key.
- **Failure safety.** `hm_put` returns `HM_ERR_NOMEM` without changing any entries. A failed shrink is silently ignored.
- **Termination.** The resize limit is always kept below the capacity, so at least one EMPTY slot exists and every probe loop ends.
- **Not thread-safe.** Callers must add their own locking.

## Possible extensions

- SIMD group probing in the style of SwissTable/`absl::flat_hash_map`, with metadata bytes and 16-wide matching
- Separate chaining or cuckoo hashing for comparison in the benchmark
- Typed, macro-generated maps (`HM_DEFINE(int, double)`) to avoid `void *` and byte-string keys
- Incremental resizing, which spreads a rehash across many operations to bound worst-case latency
- SipHash or wyhash as a pluggable hash function, plus a hash-flooding attack demo against an unseeded hash
- Memory-usage reporting and a load-factor sweep plotted as a chart

/*
 * hashmap.h - an open-addressing hash map written from scratch in C11.
 *
 * Keys are arbitrary byte strings (copied and owned by the map). Values are
 * opaque `void *` pointers that the map stores but never dereferences or
 * frees. Three collision-resolution strategies are available so that their
 * behaviour can be compared side by side:
 *
 *   HM_PROBE_LINEAR     - linear probing, tombstone deletion
 *   HM_PROBE_QUADRATIC  - triangular-number quadratic probing, tombstones
 *   HM_PROBE_ROBIN_HOOD - Robin Hood linear probing, backward-shift deletion
 *
 * The table capacity is always a power of two so that `hash & mask` replaces
 * the much slower `hash % capacity`. The table grows (doubles) when the load
 * factor would exceed `max_load`, and shrinks (halves) when it becomes very
 * sparse.
 *
 * Not thread-safe: callers must synchronise concurrent access themselves.
 */
#ifndef HASHMAP_H
#define HASHMAP_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct hashmap hashmap;

typedef enum {
    HM_PROBE_LINEAR = 0,
    HM_PROBE_QUADRATIC,
    HM_PROBE_ROBIN_HOOD
} hm_probe;

/* Result of hm_put. Negative values are errors. */
typedef enum {
    HM_ERR_NOMEM = -1,
    HM_UPDATED = 0, /* key existed; value replaced */
    HM_INSERTED = 1 /* key was new */
} hm_status;

typedef struct {
    hm_probe probe;          /* collision strategy (default linear)        */
    double max_load;         /* 0 < max_load < 1; 0 means pick a default   */
    size_t initial_capacity; /* rounded up to a power of two; 0 = default  */
    uint64_t seed;           /* hash seed; vary it to resist hash flooding */
} hm_options;

/* Cursor for hm_next. Initialise with HM_ITER_INIT. */
typedef struct {
    size_t index;
} hm_iter;
#define HM_ITER_INIT {0}

/* Diagnostic numbers describing the current table layout. */
typedef struct {
    size_t count;          /* live entries                                 */
    size_t capacity;       /* total slots                                  */
    size_t tombstones;     /* deleted-marker slots (0 for Robin Hood)      */
    double load_factor;    /* count / capacity                             */
    double avg_probe;      /* mean slots inspected by a successful lookup  */
    size_t max_probe;      /* worst-case slots inspected by a hit          */
} hm_stats;

/* Create a map. `opts` may be NULL for defaults. Returns NULL on OOM. */
hashmap *hm_new(const hm_options *opts);

/* Free the map and all copied keys. Values are not touched. */
void hm_free(hashmap *m);

/*
 * Insert or replace. If the key already exists and `old_value` is non-NULL,
 * the previous value is written there. On HM_ERR_NOMEM the map is unchanged.
 */
hm_status hm_put(hashmap *m, const void *key, size_t klen, void *value,
                 void **old_value);

/* Look up a key. Returns true and writes *value (if non-NULL) on a hit. */
bool hm_get(const hashmap *m, const void *key, size_t klen, void **value);

/* True if the key is present. */
bool hm_contains(const hashmap *m, const void *key, size_t klen);

/* Remove a key. Returns true and writes the removed value if found. */
bool hm_remove(hashmap *m, const void *key, size_t klen, void **value);

/* Ensure at least `n` entries fit without a resize. False on OOM. */
bool hm_reserve(hashmap *m, size_t n);

/* Remove every entry (keeps the current capacity). */
void hm_clear(hashmap *m);

size_t hm_size(const hashmap *m);
size_t hm_capacity(const hashmap *m);
hm_probe hm_probe_kind(const hashmap *m);

/*
 * Iterate over entries in table order. Any output pointer may be NULL.
 * The returned key pointer is owned by the map. Do not insert or remove
 * while iterating (except via hm_clear after you are done).
 */
bool hm_next(const hashmap *m, hm_iter *it, const void **key, size_t *klen,
             void **value);

/* Compute layout statistics (O(capacity)). */
hm_stats hm_get_stats(const hashmap *m);

/*
 * Exhaustive self-check of internal invariants (every entry reachable from
 * its home slot, counters consistent, Robin Hood distances correct).
 * Intended for tests; O(n * probe length).
 */
bool hm_check_invariants(const hashmap *m);

/* The seeded 64-bit hash the map uses (FNV-1a + a SplitMix64 finaliser). */
uint64_t hm_hash_bytes(const void *data, size_t len, uint64_t seed);

const char *hm_probe_name(hm_probe p);

/* Convenience wrappers for NUL-terminated string keys. */
#include <string.h>
static inline hm_status hm_put_str(hashmap *m, const char *k, void *v,
                                   void **old) {
    return hm_put(m, k, strlen(k), v, old);
}
static inline bool hm_get_str(const hashmap *m, const char *k, void **v) {
    return hm_get(m, k, strlen(k), v);
}
static inline bool hm_remove_str(hashmap *m, const char *k, void **v) {
    return hm_remove(m, k, strlen(k), v);
}

#ifdef __cplusplus
}
#endif

#endif /* HASHMAP_H */

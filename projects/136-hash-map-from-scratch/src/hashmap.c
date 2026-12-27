/*
 * hashmap.c - open-addressing hash map implementation.
 *
 * Layout: a single flat array of `slot` structs (no per-entry allocation
 * besides the copied key bytes). Each slot caches the full 64-bit hash so
 * that resizing never rehashes keys and most mismatches are rejected by a
 * single integer comparison before touching key memory.
 *
 * See hashmap.h for the public contract.
 */
#include "hashmap.h"

#include <stdlib.h>
#include <string.h>

/* ------------------------------------------------------------------------ */
/* Internal types                                                           */
/* ------------------------------------------------------------------------ */

enum { SLOT_EMPTY = 0, SLOT_FULL = 1, SLOT_TOMB = 2 };

typedef struct {
    uint64_t hash;      /* cached full hash of the key                      */
    unsigned char *key; /* owned copy of the key bytes                      */
    size_t klen;
    void *value;
    uint32_t psl;       /* Robin Hood: distance from home slot ("probe
                           sequence length"); unused by other strategies   */
    uint8_t state;      /* SLOT_EMPTY / SLOT_FULL / SLOT_TOMB               */
} slot;

struct hashmap {
    slot *slots;
    size_t cap;      /* always a power of two                               */
    size_t mask;     /* cap - 1                                             */
    size_t count;    /* live entries                                        */
    size_t tombs;    /* tombstones (linear / quadratic only)                */
    size_t limit;    /* max occupied slots (count + tombs) before resizing  */
    size_t min_cap;  /* never shrink below this                             */
    double max_load;
    uint64_t seed;
    hm_probe probe;
};

#define HM_MIN_CAPACITY 8u
#define NOT_FOUND ((size_t)-1)

/* ------------------------------------------------------------------------ */
/* Hashing                                                                  */
/* ------------------------------------------------------------------------ */

/*
 * FNV-1a is tiny and handles arbitrary lengths, but its low bits mix poorly,
 * and we index with `hash & mask` (i.e. the low bits). A SplitMix64
 * finaliser fixes that by avalanching every input bit into every output bit.
 */
static uint64_t mix64(uint64_t z) {
    z = (z ^ (z >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94d049bb133111eb);
    return z ^ (z >> 31);
}

uint64_t hm_hash_bytes(const void *data, size_t len, uint64_t seed) {
    const unsigned char *p = data;
    uint64_t h = UINT64_C(0xcbf29ce484222325) ^ mix64(seed);
    for (size_t i = 0; i < len; i++) {
        h ^= p[i];
        h *= UINT64_C(0x100000001b3);
    }
    return mix64(h ^ (uint64_t)len);
}

/* ------------------------------------------------------------------------ */
/* Helpers                                                                  */
/* ------------------------------------------------------------------------ */

static size_t round_up_pow2(size_t n) {
    size_t c = HM_MIN_CAPACITY;
    while (c < n) {
        if (c > SIZE_MAX / 2) return 0; /* overflow */
        c <<= 1;
    }
    return c;
}

static size_t compute_limit(size_t cap, double max_load) {
    size_t lim = (size_t)((double)cap * max_load);
    /* Always keep at least one EMPTY slot so probe loops terminate. */
    if (lim >= cap) lim = cap - 1;
    if (lim == 0) lim = 1;
    return lim;
}

/*
 * i-th slot of the probe sequence for hash h.
 * Quadratic probing uses triangular numbers h + i(i+1)/2, which for a
 * power-of-two table is guaranteed to visit every slot exactly once.
 */
static inline size_t probe_at(const hashmap *m, uint64_t h, size_t i) {
    if (m->probe == HM_PROBE_QUADRATIC)
        return (size_t)(h + (uint64_t)i * (i + 1) / 2) & m->mask;
    return (size_t)(h + i) & m->mask;
}

static inline bool key_eq(const slot *s, uint64_t h, const void *key,
                          size_t klen) {
    return s->hash == h && s->klen == klen &&
           (klen == 0 || memcmp(s->key, key, klen) == 0);
}

/* Return the slot index holding `key`, or NOT_FOUND. */
static size_t find_index(const hashmap *m, uint64_t h, const void *key,
                         size_t klen) {
    if (m->probe == HM_PROBE_ROBIN_HOOD) {
        /*
         * Robin Hood keeps entries ordered by distance from home, so we can
         * stop as soon as we meet a slot whose occupant is closer to its home
         * than we would be: our key cannot be any further along.
         */
        size_t idx = (size_t)h & m->mask;
        for (uint32_t dist = 0;; dist++) {
            const slot *s = &m->slots[idx];
            if (s->state == SLOT_EMPTY || s->psl < dist) return NOT_FOUND;
            if (key_eq(s, h, key, klen)) return idx;
            idx = (idx + 1) & m->mask;
        }
    }
    for (size_t i = 0; i < m->cap; i++) {
        size_t idx = probe_at(m, h, i);
        const slot *s = &m->slots[idx];
        if (s->state == SLOT_EMPTY) return NOT_FOUND;
        if (s->state == SLOT_FULL && key_eq(s, h, key, klen)) return idx;
        /* tombstone: keep probing */
    }
    return NOT_FOUND;
}

/*
 * Place an entry known NOT to be present. Used by both hm_put and resize.
 * The caller guarantees there is room (occupied < limit < cap).
 */
static void place_new(hashmap *m, slot entry) {
    entry.state = SLOT_FULL;
    if (m->probe == HM_PROBE_ROBIN_HOOD) {
        /*
         * "Take from the rich, give to the poor": walk forward; whenever the
         * resident is closer to home than the entry we carry, swap them and
         * keep going with the displaced resident. This bounds the variance
         * of probe lengths.
         */
        entry.psl = 0;
        size_t idx = (size_t)entry.hash & m->mask;
        for (;;) {
            slot *s = &m->slots[idx];
            if (s->state == SLOT_EMPTY) {
                *s = entry;
                return;
            }
            if (s->psl < entry.psl) {
                slot tmp = *s;
                *s = entry;
                entry = tmp;
            }
            idx = (idx + 1) & m->mask;
            entry.psl++;
        }
    }
    /* Linear / quadratic: first EMPTY or TOMB slot along the sequence. */
    for (size_t i = 0;; i++) {
        size_t idx = probe_at(m, entry.hash, i);
        slot *s = &m->slots[idx];
        if (s->state != SLOT_FULL) {
            if (s->state == SLOT_TOMB) m->tombs--;
            entry.psl = 0;
            *s = entry;
            return;
        }
    }
}

/* Rebuild the table at `new_cap` (power of two). Drops all tombstones. */
static bool resize(hashmap *m, size_t new_cap) {
    slot *fresh = calloc(new_cap, sizeof *fresh);
    if (!fresh) return false;

    slot *old = m->slots;
    size_t old_cap = m->cap;

    m->slots = fresh;
    m->cap = new_cap;
    m->mask = new_cap - 1;
    m->tombs = 0;
    m->limit = compute_limit(new_cap, m->max_load);

    for (size_t i = 0; i < old_cap; i++)
        if (old[i].state == SLOT_FULL) place_new(m, old[i]);

    free(old);
    return true;
}

/* Make room for one more entry, growing or purging tombstones as needed. */
static bool ensure_room(hashmap *m) {
    if (m->count + m->tombs + 1 <= m->limit) return true;
    /*
     * If tombstones are what filled the table, a same-size rehash reclaims
     * them without wasting memory; otherwise double.
     */
    if (m->count + 1 <= m->limit / 2) return resize(m, m->cap);
    if (m->cap > SIZE_MAX / 2 / sizeof(slot)) return false;
    return resize(m, m->cap * 2);
}

static void maybe_shrink(hashmap *m) {
    /* Halve when less than a quarter of the allowed load is in use. */
    if (m->cap > m->min_cap && m->count < m->limit / 4)
        (void)resize(m, m->cap / 2); /* failure to shrink is harmless */
}

/* ------------------------------------------------------------------------ */
/* Public API                                                               */
/* ------------------------------------------------------------------------ */

const char *hm_probe_name(hm_probe p) {
    switch (p) {
    case HM_PROBE_LINEAR: return "linear";
    case HM_PROBE_QUADRATIC: return "quadratic";
    case HM_PROBE_ROBIN_HOOD: return "robin-hood";
    }
    return "unknown";
}

hashmap *hm_new(const hm_options *opts) {
    hm_options o = {0};
    if (opts) o = *opts;
    if (o.probe != HM_PROBE_LINEAR && o.probe != HM_PROBE_QUADRATIC &&
        o.probe != HM_PROBE_ROBIN_HOOD)
        return NULL;

    if (o.max_load <= 0.0)
        o.max_load = (o.probe == HM_PROBE_ROBIN_HOOD) ? 0.9 : 0.75;
    if (o.max_load < 0.1) o.max_load = 0.1;
    if (o.max_load > 0.95) o.max_load = 0.95;

    size_t cap = round_up_pow2(o.initial_capacity);
    if (cap == 0) return NULL;

    hashmap *m = calloc(1, sizeof *m);
    if (!m) return NULL;
    m->slots = calloc(cap, sizeof *m->slots);
    if (!m->slots) {
        free(m);
        return NULL;
    }
    m->cap = cap;
    m->mask = cap - 1;
    m->min_cap = cap;
    m->max_load = o.max_load;
    m->limit = compute_limit(cap, o.max_load);
    m->seed = o.seed;
    m->probe = o.probe;
    return m;
}

void hm_free(hashmap *m) {
    if (!m) return;
    for (size_t i = 0; i < m->cap; i++)
        if (m->slots[i].state == SLOT_FULL) free(m->slots[i].key);
    free(m->slots);
    free(m);
}

hm_status hm_put(hashmap *m, const void *key, size_t klen, void *value,
                 void **old_value) {
    uint64_t h = hm_hash_bytes(key, klen, m->seed);

    size_t idx = find_index(m, h, key, klen);
    if (idx != NOT_FOUND) {
        if (old_value) *old_value = m->slots[idx].value;
        m->slots[idx].value = value;
        return HM_UPDATED;
    }

    if (!ensure_room(m)) return HM_ERR_NOMEM;

    unsigned char *copy = malloc(klen ? klen : 1);
    if (!copy) return HM_ERR_NOMEM;
    if (klen) memcpy(copy, key, klen);

    slot e = {.hash = h, .key = copy, .klen = klen, .value = value};
    place_new(m, e);
    m->count++;
    return HM_INSERTED;
}

bool hm_get(const hashmap *m, const void *key, size_t klen, void **value) {
    uint64_t h = hm_hash_bytes(key, klen, m->seed);
    size_t idx = find_index(m, h, key, klen);
    if (idx == NOT_FOUND) return false;
    if (value) *value = m->slots[idx].value;
    return true;
}

bool hm_contains(const hashmap *m, const void *key, size_t klen) {
    return hm_get(m, key, klen, NULL);
}

bool hm_remove(hashmap *m, const void *key, size_t klen, void **value) {
    uint64_t h = hm_hash_bytes(key, klen, m->seed);
    size_t idx = find_index(m, h, key, klen);
    if (idx == NOT_FOUND) return false;

    slot *s = &m->slots[idx];
    if (value) *value = s->value;
    free(s->key);

    if (m->probe == HM_PROBE_ROBIN_HOOD) {
        /*
         * Backward-shift deletion: pull following entries one step closer
         * to home until we hit an empty slot or an entry already at home.
         * This keeps the Robin Hood ordering intact with no tombstones.
         */
        size_t next = (idx + 1) & m->mask;
        while (m->slots[next].state == SLOT_FULL && m->slots[next].psl > 0) {
            m->slots[idx] = m->slots[next];
            m->slots[idx].psl--;
            idx = next;
            next = (next + 1) & m->mask;
        }
        memset(&m->slots[idx], 0, sizeof(slot));
    } else {
        /*
         * We cannot simply empty the slot: keys further along the probe
         * sequence would become unreachable. Leave a tombstone instead.
         */
        memset(s, 0, sizeof *s);
        s->state = SLOT_TOMB;
        m->tombs++;
    }
    m->count--;
    maybe_shrink(m);
    return true;
}

bool hm_reserve(hashmap *m, size_t n) {
    /* Enough free (non-tombstone) headroom already? */
    if (n <= m->limit - m->tombs) return true;
    size_t cap = m->cap;
    while (compute_limit(cap, m->max_load) < n) {
        if (cap > SIZE_MAX / 2 / sizeof(slot)) return false;
        cap <<= 1;
    }
    if (cap > m->min_cap) m->min_cap = cap; /* don't shrink below reserve */
    return resize(m, cap);
}

void hm_clear(hashmap *m) {
    for (size_t i = 0; i < m->cap; i++)
        if (m->slots[i].state == SLOT_FULL) free(m->slots[i].key);
    memset(m->slots, 0, m->cap * sizeof *m->slots);
    m->count = 0;
    m->tombs = 0;
}

size_t hm_size(const hashmap *m) { return m->count; }
size_t hm_capacity(const hashmap *m) { return m->cap; }
hm_probe hm_probe_kind(const hashmap *m) { return m->probe; }

bool hm_next(const hashmap *m, hm_iter *it, const void **key, size_t *klen,
             void **value) {
    while (it->index < m->cap) {
        const slot *s = &m->slots[it->index++];
        if (s->state == SLOT_FULL) {
            if (key) *key = s->key;
            if (klen) *klen = s->klen;
            if (value) *value = s->value;
            return true;
        }
    }
    return false;
}

/* Number of slots a successful lookup inspects to reach slot `idx`. */
static size_t probe_length(const hashmap *m, size_t idx) {
    const slot *s = &m->slots[idx];
    if (m->probe == HM_PROBE_ROBIN_HOOD) return (size_t)s->psl + 1;
    if (m->probe == HM_PROBE_LINEAR)
        return ((idx - (size_t)s->hash) & m->mask) + 1;
    for (size_t i = 0; i < m->cap; i++)
        if (probe_at(m, s->hash, i) == idx) return i + 1;
    return m->cap; /* unreachable for a consistent table */
}

hm_stats hm_get_stats(const hashmap *m) {
    hm_stats st = {0};
    st.count = m->count;
    st.capacity = m->cap;
    st.tombstones = m->tombs;
    st.load_factor = (double)m->count / (double)m->cap;
    size_t total = 0;
    for (size_t i = 0; i < m->cap; i++) {
        if (m->slots[i].state != SLOT_FULL) continue;
        size_t p = probe_length(m, i);
        total += p;
        if (p > st.max_probe) st.max_probe = p;
    }
    st.avg_probe = m->count ? (double)total / (double)m->count : 0.0;
    return st;
}

bool hm_check_invariants(const hashmap *m) {
    if (m->cap < HM_MIN_CAPACITY || (m->cap & m->mask) != 0) return false;
    if (m->limit >= m->cap) return false;

    size_t full = 0, tombs = 0;
    for (size_t i = 0; i < m->cap; i++) {
        const slot *s = &m->slots[i];
        if (s->state == SLOT_TOMB) {
            tombs++;
            continue;
        }
        if (s->state != SLOT_FULL) continue;
        full++;
        if (s->hash != hm_hash_bytes(s->key, s->klen, m->seed)) return false;
        if (find_index(m, s->hash, s->key, s->klen) != i) return false;
        if (m->probe == HM_PROBE_ROBIN_HOOD) {
            size_t dist = (i - (size_t)s->hash) & m->mask;
            if (s->psl != dist) return false;
            /* Ordering: the predecessor is at most one step "richer". */
            const slot *prev = &m->slots[(i - 1) & m->mask];
            if (s->psl > 0 &&
                (prev->state != SLOT_FULL || prev->psl + 1 < s->psl))
                return false;
        }
    }
    if (m->probe == HM_PROBE_ROBIN_HOOD && tombs != 0) return false;
    return full == m->count && tombs == m->tombs &&
           full + tombs <= m->limit;
}

/*
 * test_hashmap.c - unit, property and differential tests for hashmap.c.
 *
 * Every behavioural test runs once per probing strategy. The differential
 * test drives the map with a long random sequence of operations and checks
 * it against a trivially correct reference (a direct-indexed array).
 */
#include "hashmap.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int g_failures = 0;
static int g_checks = 0;

#define CHECK(cond)                                                          \
    do {                                                                     \
        g_checks++;                                                          \
        if (!(cond)) {                                                       \
            g_failures++;                                                    \
            fprintf(stderr, "  FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                    \
    } while (0)

static const hm_probe ALL_PROBES[] = {HM_PROBE_LINEAR, HM_PROBE_QUADRATIC,
                                      HM_PROBE_ROBIN_HOOD};
#define NPROBES (sizeof ALL_PROBES / sizeof ALL_PROBES[0])

static hashmap *make(hm_probe p) {
    hm_options o = {.probe = p, .seed = 42};
    hashmap *m = hm_new(&o);
    if (!m) {
        fprintf(stderr, "out of memory\n");
        exit(2);
    }
    return m;
}

/* Small deterministic PRNG so failures are reproducible. */
static uint64_t rng_state = 0x9e3779b97f4a7c15u;
static uint64_t rng(void) {
    uint64_t x = rng_state;
    x ^= x << 13;
    x ^= x >> 7;
    x ^= x << 17;
    return rng_state = x;
}

/* Integer keys are stored as their raw bytes. */
static hm_status put_int(hashmap *m, uint32_t k, uintptr_t v) {
    return hm_put(m, &k, sizeof k, (void *)v, NULL);
}
static bool get_int(hashmap *m, uint32_t k, uintptr_t *out) {
    void *v;
    bool ok = hm_get(m, &k, sizeof k, &v);
    if (ok && out) *out = (uintptr_t)v;
    return ok;
}
static bool del_int(hashmap *m, uint32_t k) {
    return hm_remove(m, &k, sizeof k, NULL);
}

/* ---------------------------------------------------------------------- */

static void test_empty(hm_probe p) {
    hashmap *m = make(p);
    CHECK(hm_size(m) == 0);
    CHECK(!hm_get_str(m, "missing", NULL));
    CHECK(!hm_remove_str(m, "missing", NULL));
    hm_iter it = HM_ITER_INIT;
    CHECK(!hm_next(m, &it, NULL, NULL, NULL));
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

static void test_put_get_update(hm_probe p) {
    hashmap *m = make(p);
    int a = 1, b = 2;
    void *old = NULL, *v = NULL;

    CHECK(hm_put_str(m, "alpha", &a, &old) == HM_INSERTED);
    CHECK(hm_get_str(m, "alpha", &v) && v == &a);
    CHECK(hm_size(m) == 1);

    CHECK(hm_put_str(m, "alpha", &b, &old) == HM_UPDATED);
    CHECK(old == &a);
    CHECK(hm_get_str(m, "alpha", &v) && v == &b);
    CHECK(hm_size(m) == 1);

    /* NULL values are legal and distinct from "missing". */
    CHECK(hm_put_str(m, "nil", NULL, NULL) == HM_INSERTED);
    v = &a;
    CHECK(hm_get_str(m, "nil", &v) && v == NULL);
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

static void test_key_is_copied(hm_probe p) {
    hashmap *m = make(p);
    char buf[16];
    strcpy(buf, "transient");
    CHECK(hm_put_str(m, buf, (void *)7, NULL) == HM_INSERTED);
    memset(buf, 'x', sizeof buf - 1); /* clobber the caller's buffer */
    void *v;
    CHECK(hm_get_str(m, "transient", &v) && (uintptr_t)v == 7);
    hm_free(m);
}

static void test_binary_and_empty_keys(hm_probe p) {
    hashmap *m = make(p);
    const unsigned char k1[] = {0, 1, 0, 2};
    const unsigned char k2[] = {0, 1, 0, 3};
    CHECK(hm_put(m, k1, sizeof k1, (void *)1, NULL) == HM_INSERTED);
    CHECK(hm_put(m, k2, sizeof k2, (void *)2, NULL) == HM_INSERTED);
    CHECK(hm_put(m, "", 0, (void *)3, NULL) == HM_INSERTED);
    /* Prefix of k1 is a different key. */
    CHECK(!hm_contains(m, k1, 3));
    void *v;
    CHECK(hm_get(m, k1, sizeof k1, &v) && (uintptr_t)v == 1);
    CHECK(hm_get(m, k2, sizeof k2, &v) && (uintptr_t)v == 2);
    CHECK(hm_get(m, "", 0, &v) && (uintptr_t)v == 3);
    CHECK(hm_remove(m, "", 0, &v) && (uintptr_t)v == 3);
    CHECK(!hm_contains(m, "", 0));
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

static void test_remove(hm_probe p) {
    hashmap *m = make(p);
    for (uint32_t i = 0; i < 100; i++) put_int(m, i, i * 10);
    for (uint32_t i = 0; i < 100; i += 2) CHECK(del_int(m, i));
    CHECK(hm_size(m) == 50);
    for (uint32_t i = 0; i < 100; i++) {
        uintptr_t v;
        bool found = get_int(m, i, &v);
        CHECK(found == (i % 2 == 1));
        if (found) CHECK(v == i * 10);
    }
    CHECK(!del_int(m, 0)); /* double remove */
    CHECK(put_int(m, 0, 99) == HM_INSERTED);
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

static void test_growth(hm_probe p) {
    hashmap *m = make(p);
    const uint32_t N = 20000;
    size_t last_cap = hm_capacity(m);
    bool ok = true;
    for (uint32_t i = 0; i < N; i++) {
        if (put_int(m, i, i + 1) != HM_INSERTED) ok = false;
        size_t cap = hm_capacity(m);
        if ((cap & (cap - 1)) != 0) ok = false; /* power of two */
        if (cap < last_cap) ok = false;          /* never shrinks on insert */
        last_cap = cap;
    }
    CHECK(ok);
    CHECK(hm_size(m) == N);
    hm_stats st = hm_get_stats(m);
    CHECK(st.load_factor <= 0.95);
    CHECK(st.load_factor > 0.2);
    CHECK(st.avg_probe >= 1.0);
    for (uint32_t i = 0; i < N; i++) {
        uintptr_t v = 0;
        if (!get_int(m, i, &v) || v != i + 1) ok = false;
    }
    CHECK(ok);
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

static void test_shrink(hm_probe p) {
    hashmap *m = make(p);
    for (uint32_t i = 0; i < 10000; i++) put_int(m, i, i);
    size_t big = hm_capacity(m);
    for (uint32_t i = 0; i < 9990; i++) del_int(m, i);
    CHECK(hm_capacity(m) < big / 8);
    CHECK(hm_size(m) == 10);
    for (uint32_t i = 9990; i < 10000; i++) CHECK(get_int(m, i, NULL));
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

/* Insert/delete churn must not let tombstones grow the table forever. */
static void test_tombstone_churn(hm_probe p) {
    hashmap *m = make(p);
    for (uint32_t i = 0; i < 50; i++) put_int(m, i, i);
    size_t cap = hm_capacity(m);
    for (uint32_t round = 0; round < 2000; round++) {
        uint32_t k = 1000 + round;
        put_int(m, k, k);
        del_int(m, k);
    }
    CHECK(hm_capacity(m) <= cap * 2);
    CHECK(hm_size(m) == 50);
    hm_stats st = hm_get_stats(m);
    if (p == HM_PROBE_ROBIN_HOOD) CHECK(st.tombstones == 0);
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

static void test_iteration(hm_probe p) {
    hashmap *m = make(p);
    const uint32_t N = 1000;
    for (uint32_t i = 0; i < N; i++) put_int(m, i, i);
    unsigned char *seen = calloc(N, 1);
    size_t visits = 0;
    hm_iter it = HM_ITER_INIT;
    const void *key;
    size_t klen;
    void *val;
    bool ok = true;
    while (hm_next(m, &it, &key, &klen, &val)) {
        uint32_t k;
        if (klen != sizeof k) { ok = false; continue; }
        memcpy(&k, key, sizeof k);
        if (k >= N || seen[k] || (uintptr_t)val != k) ok = false;
        else seen[k] = 1;
        visits++;
    }
    CHECK(ok);
    CHECK(visits == N);
    free(seen);
    hm_free(m);
}

static void test_clear_and_reserve(hm_probe p) {
    hashmap *m = make(p);
    CHECK(hm_reserve(m, 5000));
    size_t cap = hm_capacity(m);
    for (uint32_t i = 0; i < 5000; i++) put_int(m, i, i);
    CHECK(hm_capacity(m) == cap); /* no resize after reserve */
    hm_clear(m);
    CHECK(hm_size(m) == 0);
    CHECK(!get_int(m, 1, NULL));
    CHECK(put_int(m, 1, 1) == HM_INSERTED);
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

/* Differential test against a direct-indexed reference array. */
static void test_differential(hm_probe p) {
    enum { KEYSPACE = 4096, OPS = 200000 };
    hashmap *m = make(p);
    uintptr_t ref[KEYSPACE]; /* 0 = absent, else value */
    memset(ref, 0, sizeof ref);
    size_t ref_count = 0;
    bool ok = true;

    for (int op = 0; op < OPS && ok; op++) {
        uint32_t k = (uint32_t)(rng() % KEYSPACE);
        unsigned r = (unsigned)(rng() % 10);
        if (r < 5) { /* put */
            uintptr_t v = (uintptr_t)(rng() | 1);
            hm_status s = put_int(m, k, v);
            if (s != (ref[k] ? HM_UPDATED : HM_INSERTED)) ok = false;
            if (!ref[k]) ref_count++;
            ref[k] = v;
        } else if (r < 8) { /* remove */
            bool removed = del_int(m, k);
            if (removed != (ref[k] != 0)) ok = false;
            if (ref[k]) ref_count--;
            ref[k] = 0;
        } else { /* get */
            uintptr_t v = 0;
            bool found = get_int(m, k, &v);
            if (found != (ref[k] != 0)) ok = false;
            if (found && v != ref[k]) ok = false;
        }
        if (hm_size(m) != ref_count) ok = false;
        if (op % 20000 == 0 && !hm_check_invariants(m)) ok = false;
    }
    CHECK(ok);
    for (uint32_t k = 0; k < KEYSPACE; k++) {
        uintptr_t v = 0;
        bool found = get_int(m, k, &v);
        if (found != (ref[k] != 0) || (found && v != ref[k])) ok = false;
    }
    CHECK(ok);
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

/* Many string keys of varying lengths. */
static void test_string_keys(hm_probe p) {
    hashmap *m = make(p);
    char buf[64];
    bool ok = true;
    for (int i = 0; i < 5000; i++) {
        snprintf(buf, sizeof buf, "user:%d:%.*s", i, i % 20, "abcdefghijklmnopqrst");
        if (hm_put_str(m, buf, (void *)(uintptr_t)(i + 1), NULL) != HM_INSERTED)
            ok = false;
    }
    for (int i = 0; i < 5000; i++) {
        snprintf(buf, sizeof buf, "user:%d:%.*s", i, i % 20, "abcdefghijklmnopqrst");
        void *v;
        if (!hm_get_str(m, buf, &v) || (uintptr_t)v != (uintptr_t)(i + 1))
            ok = false;
    }
    CHECK(ok);
    CHECK(!hm_get_str(m, "user:1:", NULL)); /* i=1 has suffix "a" */
    CHECK(hm_check_invariants(m));
    hm_free(m);
}

/* ---------------------------------------------------------------------- */
/* Strategy-independent tests                                             */
/* ---------------------------------------------------------------------- */

static void test_hash_function(void) {
    CHECK(hm_hash_bytes("abc", 3, 1) == hm_hash_bytes("abc", 3, 1));
    CHECK(hm_hash_bytes("abc", 3, 1) != hm_hash_bytes("abc", 3, 2));
    CHECK(hm_hash_bytes("abc", 3, 1) != hm_hash_bytes("abd", 3, 1));
    CHECK(hm_hash_bytes("", 0, 0) != hm_hash_bytes("\0", 1, 0));

    /* Low bits should be well distributed: bucket 64k sequential ints. */
    enum { BUCKETS = 64, N = 65536 };
    unsigned counts[BUCKETS] = {0};
    for (uint32_t i = 0; i < N; i++)
        counts[hm_hash_bytes(&i, sizeof i, 0) & (BUCKETS - 1)]++;
    unsigned lo = N, hi = 0;
    for (int b = 0; b < BUCKETS; b++) {
        if (counts[b] < lo) lo = counts[b];
        if (counts[b] > hi) hi = counts[b];
    }
    /* Expected 1024 per bucket; allow generous +-20% slack. */
    CHECK(lo > 820 && hi < 1230);
}

static void test_options(void) {
    hm_options bad = {.probe = (hm_probe)99};
    CHECK(hm_new(&bad) == NULL);

    hashmap *d = hm_new(NULL);
    CHECK(d && hm_probe_kind(d) == HM_PROBE_LINEAR);
    CHECK(hm_capacity(d) == 8);
    hm_free(d);

    hm_options o = {.probe = HM_PROBE_QUADRATIC, .initial_capacity = 100};
    hashmap *q = hm_new(&o);
    CHECK(q && hm_capacity(q) == 128);
    hm_free(q);

    /* Extreme load factor is clamped; table must still terminate probes. */
    hm_options hi = {.probe = HM_PROBE_LINEAR, .max_load = 5.0};
    hashmap *h = hm_new(&hi);
    for (uint32_t i = 0; i < 1000; i++) put_int(h, i, i);
    CHECK(hm_get_stats(h).load_factor <= 0.95);
    CHECK(!get_int(h, 5000, NULL));
    hm_free(h);

    CHECK(strcmp(hm_probe_name(HM_PROBE_ROBIN_HOOD), "robin-hood") == 0);
}

/* Robin Hood should tame worst-case probe length vs plain linear probing. */
static void test_robin_hood_variance(void) {
    hm_options lo = {.probe = HM_PROBE_LINEAR, .max_load = 0.9};
    hm_options ro = {.probe = HM_PROBE_ROBIN_HOOD, .max_load = 0.9};
    hashmap *l = hm_new(&lo), *r = hm_new(&ro);
    hm_reserve(l, 50000);
    hm_reserve(r, 50000);
    for (uint32_t i = 0; i < 50000; i++) {
        put_int(l, i, i);
        put_int(r, i, i);
    }
    hm_stats sl = hm_get_stats(l), sr = hm_get_stats(r);
    /* Same entries, same capacity => identical mean, smaller max. */
    CHECK(sl.capacity == sr.capacity);
    CHECK(sr.max_probe < sl.max_probe);
    double diff = sl.avg_probe - sr.avg_probe;
    CHECK(diff < 1e-9 && diff > -1e-9);
    hm_free(l);
    hm_free(r);
}

int main(void) {
    struct {
        const char *name;
        void (*fn)(hm_probe);
    } per_probe[] = {
        {"empty", test_empty},
        {"put/get/update", test_put_get_update},
        {"key is copied", test_key_is_copied},
        {"binary & empty keys", test_binary_and_empty_keys},
        {"remove", test_remove},
        {"growth", test_growth},
        {"shrink", test_shrink},
        {"tombstone churn", test_tombstone_churn},
        {"iteration", test_iteration},
        {"clear & reserve", test_clear_and_reserve},
        {"string keys", test_string_keys},
        {"differential vs reference", test_differential},
    };

    for (size_t p = 0; p < NPROBES; p++) {
        printf("[%s]\n", hm_probe_name(ALL_PROBES[p]));
        for (size_t t = 0; t < sizeof per_probe / sizeof per_probe[0]; t++) {
            int before = g_failures;
            per_probe[t].fn(ALL_PROBES[p]);
            printf("  %-28s %s\n", per_probe[t].name,
                   g_failures == before ? "ok" : "FAILED");
        }
    }

    printf("[general]\n");
    int before = g_failures;
    test_hash_function();
    printf("  %-28s %s\n", "hash function", g_failures == before ? "ok" : "FAILED");
    before = g_failures;
    test_options();
    printf("  %-28s %s\n", "options", g_failures == before ? "ok" : "FAILED");
    before = g_failures;
    test_robin_hood_variance();
    printf("  %-28s %s\n", "robin hood variance", g_failures == before ? "ok" : "FAILED");

    printf("\n%d checks, %d failures\n", g_checks, g_failures);
    return g_failures ? 1 : 0;
}

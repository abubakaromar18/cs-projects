/*
 * bench.c - micro-benchmarks comparing the three probing strategies.
 *
 * For each strategy and each max load factor it measures, in ns/op:
 *   insert   - N fresh keys into an empty map (includes resizes)
 *   hit      - lookups of keys that are present (shuffled order)
 *   miss     - lookups of keys that are absent
 *   delete   - removing every key
 *   churn    - alternating insert/delete at steady state (tombstone stress)
 * plus the average and maximum probe length after all inserts.
 *
 * Usage: ./build/bench [N] [string|int]
 */
#define _POSIX_C_SOURCE 199309L
#include "hashmap.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef struct {
    char bytes[24];
    size_t len;
} bench_key;

static double now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e9 + (double)ts.tv_nsec;
}

static uint64_t rng_state = 88172645463325252u;
static uint64_t rng(void) {
    rng_state ^= rng_state << 13;
    rng_state ^= rng_state >> 7;
    rng_state ^= rng_state << 17;
    return rng_state;
}

static void make_key(bench_key *k, uint64_t i, int string_keys) {
    if (string_keys) {
        k->len = (size_t)snprintf(k->bytes, sizeof k->bytes, "key:%llu",
                                  (unsigned long long)i);
    } else {
        memcpy(k->bytes, &i, sizeof i);
        k->len = sizeof i;
    }
}

static void shuffle(bench_key *a, size_t n) {
    for (size_t i = n - 1; i > 0; i--) {
        size_t j = (size_t)(rng() % (i + 1));
        bench_key t = a[i];
        a[i] = a[j];
        a[j] = t;
    }
}

/* Volatile sink so the compiler cannot discard lookup results. */
static volatile uintptr_t sink;

static void run(hm_probe probe, double load, const bench_key *keys,
                const bench_key *lookup, const bench_key *misses, size_t n) {
    hm_options o = {.probe = probe, .max_load = load, .seed = 0xC0FFEE};
    hashmap *m = hm_new(&o);
    if (!m) {
        fprintf(stderr, "out of memory\n");
        exit(1);
    }

    double t0 = now_ns();
    for (size_t i = 0; i < n; i++)
        hm_put(m, keys[i].bytes, keys[i].len, (void *)(uintptr_t)(i + 1), NULL);
    double t_ins = (now_ns() - t0) / (double)n;

    hm_stats st = hm_get_stats(m);

    t0 = now_ns();
    for (size_t i = 0; i < n; i++) {
        void *v;
        if (hm_get(m, lookup[i].bytes, lookup[i].len, &v)) sink += (uintptr_t)v;
    }
    double t_hit = (now_ns() - t0) / (double)n;

    t0 = now_ns();
    for (size_t i = 0; i < n; i++)
        sink += hm_contains(m, misses[i].bytes, misses[i].len);
    double t_miss = (now_ns() - t0) / (double)n;

    /* Churn: delete one existing key, insert one new key, n/2 times. */
    size_t churn = n / 2;
    t0 = now_ns();
    for (size_t i = 0; i < churn; i++) {
        hm_remove(m, lookup[i].bytes, lookup[i].len, NULL);
        hm_put(m, misses[i].bytes, misses[i].len, NULL, NULL);
    }
    double t_churn = (now_ns() - t0) / (double)(churn * 2);
    hm_stats after = hm_get_stats(m);

    t0 = now_ns();
    for (size_t i = churn; i < n; i++)
        hm_remove(m, lookup[i].bytes, lookup[i].len, NULL);
    for (size_t i = 0; i < churn; i++)
        hm_remove(m, misses[i].bytes, misses[i].len, NULL);
    double t_del = (now_ns() - t0) / (double)n;

    printf("%-11s %4.2f %8.1f %8.1f %8.1f %8.1f %8.1f %7.2f %6zu %9zu\n",
           hm_probe_name(probe), load, t_ins, t_hit, t_miss, t_del, t_churn,
           st.avg_probe, st.max_probe, after.tombstones);
    hm_free(m);
}

int main(int argc, char **argv) {
    size_t n = argc > 1 ? (size_t)strtoull(argv[1], NULL, 10) : 1000000;
    int string_keys = argc > 2 && strcmp(argv[2], "string") == 0;
    if (n < 2) n = 2;

    bench_key *keys = malloc(n * sizeof *keys);
    bench_key *lookup = malloc(n * sizeof *lookup);
    bench_key *misses = malloc(n * sizeof *misses);
    if (!keys || !lookup || !misses) {
        fprintf(stderr, "out of memory\n");
        return 1;
    }
    for (size_t i = 0; i < n; i++) {
        make_key(&keys[i], (uint64_t)i * 2, string_keys);       /* evens */
        make_key(&misses[i], (uint64_t)i * 2 + 1, string_keys); /* odds  */
    }
    shuffle(keys, n);
    memcpy(lookup, keys, n * sizeof *keys);
    shuffle(lookup, n);
    shuffle(misses, n);

    printf("N = %zu, %s keys, times in ns/op\n\n", n,
           string_keys ? "string" : "8-byte integer");
    printf("%-11s %4s %8s %8s %8s %8s %8s %7s %6s %9s\n", "strategy", "load",
           "insert", "hit", "miss", "delete", "churn", "avgprb", "maxprb",
           "tombs");

    const double loads[] = {0.5, 0.75, 0.9};
    const hm_probe probes[] = {HM_PROBE_LINEAR, HM_PROBE_QUADRATIC,
                               HM_PROBE_ROBIN_HOOD};
    for (size_t l = 0; l < 3; l++)
        for (size_t p = 0; p < 3; p++)
            run(probes[p], loads[l], keys, lookup, misses, n);

    free(keys);
    free(lookup);
    free(misses);
    return 0;
}

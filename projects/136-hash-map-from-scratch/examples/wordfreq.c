/*
 * wordfreq.c - count word frequencies from stdin using the hash map.
 *
 * Words are maximal runs of letters/digits/apostrophes, lower-cased.
 * The count is stored directly in the value pointer (as uintptr_t), so no
 * per-entry allocation is needed beyond the key copy the map makes.
 *
 * Usage: ./build/wordfreq [top-k] < file.txt
 */
#include "hashmap.h"

#include <ctype.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    const char *word;
    size_t len;
    uintptr_t count;
} entry;

static int by_count_desc(const void *a, const void *b) {
    const entry *x = a, *y = b;
    if (x->count != y->count) return x->count < y->count ? 1 : -1;
    size_t n = x->len < y->len ? x->len : y->len;
    int c = memcmp(x->word, y->word, n);
    return c ? c : (x->len > y->len) - (x->len < y->len);
}

static void bump(hashmap *m, const char *w, size_t len) {
    void *v = NULL;
    uintptr_t c = hm_get(m, w, len, &v) ? (uintptr_t)v : 0;
    if (hm_put(m, w, len, (void *)(c + 1), NULL) == HM_ERR_NOMEM) {
        fprintf(stderr, "out of memory\n");
        exit(1);
    }
}

int main(int argc, char **argv) {
    size_t top = argc > 1 ? (size_t)strtoul(argv[1], NULL, 10) : 10;
    hm_options o = {.probe = HM_PROBE_ROBIN_HOOD};
    hashmap *m = hm_new(&o);
    if (!m) return 1;

    char word[256];
    size_t len = 0, total = 0;
    int ch;
    while ((ch = getchar()) != EOF) {
        if (isalnum(ch) || ch == '\'') {
            if (len < sizeof word) word[len++] = (char)tolower(ch);
        } else if (len) {
            bump(m, word, len);
            total++;
            len = 0;
        }
    }
    if (len) {
        bump(m, word, len);
        total++;
    }

    size_t n = hm_size(m);
    entry *all = malloc((n ? n : 1) * sizeof *all);
    if (!all) return 1;
    hm_iter it = HM_ITER_INIT;
    const void *k;
    size_t kl;
    void *v;
    size_t i = 0;
    while (hm_next(m, &it, &k, &kl, &v))
        all[i++] = (entry){k, kl, (uintptr_t)v};
    qsort(all, n, sizeof *all, by_count_desc);

    printf("%zu words, %zu distinct\n", total, n);
    for (i = 0; i < n && i < top; i++)
        printf("%7zu  %.*s\n", (size_t)all[i].count, (int)all[i].len,
               all[i].word);

    hm_stats st = hm_get_stats(m);
    printf("table: capacity %zu, load %.2f, avg probe %.2f, max probe %zu\n",
           st.capacity, st.load_factor, st.avg_probe, st.max_probe);

    free(all);
    hm_free(m);
    return 0;
}

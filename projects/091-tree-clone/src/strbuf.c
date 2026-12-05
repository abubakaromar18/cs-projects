/*
 * strbuf.c - growable string with amortised O(1) append (capacity doubles).
 */
#include "strbuf.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void strbuf_init(strbuf *sb) {
    sb->cap = 64;
    sb->len = 0;
    sb->data = malloc(sb->cap);
    if (!sb->data) {
        perror("tree: malloc");
        exit(2);
    }
    sb->data[0] = '\0';
}

void strbuf_free(strbuf *sb) {
    free(sb->data);
    sb->data = NULL;
    sb->len = sb->cap = 0;
}

void strbuf_append(strbuf *sb, const char *s) {
    size_t n = strlen(s);
    if (sb->len + n + 1 > sb->cap) {
        size_t cap = sb->cap;
        while (sb->len + n + 1 > cap)
            cap *= 2;
        char *p = realloc(sb->data, cap);
        if (!p) {
            perror("tree: realloc");
            exit(2);
        }
        sb->data = p;
        sb->cap = cap;
    }
    memcpy(sb->data + sb->len, s, n + 1);
    sb->len += n;
}

void strbuf_truncate(strbuf *sb, size_t len) {
    if (len <= sb->len) {
        sb->len = len;
        sb->data[len] = '\0';
    }
}

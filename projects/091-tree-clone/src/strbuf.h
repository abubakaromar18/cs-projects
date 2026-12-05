/*
 * strbuf.h - a minimal growable string, used for the indentation prefix
 * and for joining path components during the walk.
 *
 * The prefix is used like a stack: before descending into a directory we
 * push "│   " or "    ", and on the way back we truncate to the saved
 * length. That keeps the recursion allocation-free in the common case.
 */
#ifndef TREE_STRBUF_H
#define TREE_STRBUF_H

#include <stddef.h>

typedef struct {
    char  *data;   /* always NUL-terminated once initialised */
    size_t len;
    size_t cap;
} strbuf;

void strbuf_init(strbuf *sb);
void strbuf_free(strbuf *sb);
/* Append a C string. Aborts the program on out-of-memory. */
void strbuf_append(strbuf *sb, const char *s);
/* Shrink back to a previously recorded length (len must be <= sb->len). */
void strbuf_truncate(strbuf *sb, size_t len);

#endif

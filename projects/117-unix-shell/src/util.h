/*
 * util.h - allocation helpers and a growable string buffer.
 *
 * The x* allocators abort on out-of-memory so the rest of the shell never has
 * to check for NULL after allocating. A shell that cannot allocate a few bytes
 * for a command line has no meaningful way to recover anyway.
 */
#ifndef MSH_UTIL_H
#define MSH_UTIL_H

#include <stddef.h>

void *xmalloc(size_t n);
void *xcalloc(size_t count, size_t size);
void *xrealloc(void *p, size_t n);
char *xstrdup(const char *s);
char *xstrndup(const char *s, size_t n);

/* A NUL-terminated string that grows as characters are appended. */
typedef struct {
    char *data;
    size_t len;
    size_t cap;
} StrBuf;

void sb_init(StrBuf *sb);
void sb_putc(StrBuf *sb, char c);
void sb_putn(StrBuf *sb, const char *s, size_t n);
void sb_puts(StrBuf *sb, const char *s);
/* Hands ownership of the buffer to the caller; sb must be re-initialised to reuse. */
char *sb_finish(StrBuf *sb);
void sb_free(StrBuf *sb);

/* True if s is a valid variable name: [A-Za-z_][A-Za-z0-9_]* */
int is_valid_name(const char *s, size_t len);

#endif

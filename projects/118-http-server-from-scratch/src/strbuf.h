/* strbuf.h — a tiny growable byte buffer with HTML/URL escaping helpers. */
#ifndef STRBUF_H
#define STRBUF_H

#include <stddef.h>

typedef struct {
    char  *data;   /* always NUL-terminated once anything was appended */
    size_t len;
    size_t cap;
    int    oom;    /* sticky allocation-failure flag */
} strbuf;

void sb_init(strbuf *sb);
void sb_free(strbuf *sb);
void sb_append(strbuf *sb, const char *s, size_t n);
void sb_puts(strbuf *sb, const char *s);
void sb_printf(strbuf *sb, const char *fmt, ...)
#if defined(__GNUC__)
    __attribute__((format(printf, 2, 3)))
#endif
    ;
/* Append s with & < > " ' replaced by HTML entities. */
void sb_html_escape(strbuf *sb, const char *s);
/* Append s percent-encoded, keeping only RFC 3986 unreserved characters. */
void sb_url_encode(strbuf *sb, const char *s);

#endif

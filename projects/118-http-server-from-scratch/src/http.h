/*
 * http.h — HTTP/1.x request parsing and response-head formatting.
 *
 * Everything in this module is pure: it works on byte buffers and never
 * touches sockets or the filesystem, which makes it easy to unit test.
 */
#ifndef HTTP_H
#define HTTP_H

#include <stddef.h>
#include <time.h>

#define HTTP_SERVER_NAME   "tinyhttpd/1.0"
#define HTTP_MAX_HEAD      8192   /* request line + headers, bytes        */
#define HTTP_MAX_BODY      8192   /* largest request body we will skip    */
#define HTTP_MAX_HEADERS   64
#define HTTP_MAX_TARGET    2048

/* Return values of http_parse_request() other than an HTTP status code. */
#define HTTP_PARSE_OK          0
#define HTTP_PARSE_INCOMPLETE (-1)

typedef struct {
    char name[64];
    char value[1024];
} http_header;

typedef struct {
    char        method[16];
    char        target[HTTP_MAX_TARGET];   /* raw request-target, still %-encoded */
    int         version_minor;             /* 0 for HTTP/1.0, 1 for HTTP/1.1      */
    http_header headers[HTTP_MAX_HEADERS];
    size_t      nheaders;
    size_t      content_length;            /* body bytes that follow the head     */
} http_request;

/*
 * Parse one request from the start of buf[0..len).
 *
 * Returns HTTP_PARSE_OK and sets *consumed to the number of bytes the request
 * occupies (head + body), so pipelined requests can be parsed back to back.
 * Returns HTTP_PARSE_INCOMPLETE when more bytes are needed. Any other value is
 * the HTTP status code the server should answer with (400, 413, 414, 431,
 * 501, 505) before closing the connection.
 */
int http_parse_request(const char *buf, size_t len, http_request *req, size_t *consumed);

/* Case-insensitive header lookup; NULL when absent. */
const char *http_get_header(const http_request *req, const char *name);

/* True when `value` (a comma-separated list) contains `token`, ignoring case. */
int http_header_has_token(const char *value, const char *token);

/* Persistent-connection semantics of RFC 9112 §9.3. */
int http_wants_keep_alive(const http_request *req);

/* Reason phrase for a status code ("Not Found"), or "Unknown". */
const char *http_status_text(int status);

/* IMF-fixdate, e.g. "Sun, 06 Nov 1994 08:49:37 GMT". Returns bytes written or 0. */
size_t http_format_date(time_t t, char *out, size_t outsz);

/* Parse an IMF-fixdate. Returns 0 on success, -1 on malformed input. */
int http_parse_date(const char *s, time_t *out);

/*
 * Build a response status line and headers (ending with the blank line).
 *   content_type    NULL to omit
 *   content_length  negative to omit
 *   extra           NULL, or extra header lines each terminated by "\r\n"
 * Returns the length written, or -1 if `out` was too small.
 */
int http_format_head(char *out, size_t outsz, int status, const char *content_type,
                     long long content_length, int keep_alive, const char *extra,
                     time_t now);

#endif

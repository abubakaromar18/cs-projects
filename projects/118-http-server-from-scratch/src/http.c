/*
 * http.c — a strict, allocation-free HTTP/1.x request parser.
 *
 * The parser follows RFC 9112: a request line, header fields terminated by
 * CRLF, then an empty line. It is deliberately strict (CRLF only, no obsolete
 * line folding, no whitespace before the colon) because lenient parsing is a
 * classic source of request-smuggling bugs.
 */
#include "http.h"

#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>

/* "token" characters from RFC 9110 §5.6.2. */
static int is_tchar(unsigned char c)
{
    if (isalnum(c))
        return 1;
    return c != '\0' && strchr("!#$%&'*+-.^_`|~", c) != NULL;
}

/* Locate the CRLFCRLF that ends the head, searching at most HTTP_MAX_HEAD bytes. */
static const char *find_head_end(const char *buf, size_t len)
{
    if (len > HTTP_MAX_HEAD)
        len = HTTP_MAX_HEAD;
    for (size_t i = 0; i + 3 < len; i++)
        if (buf[i] == '\r' && buf[i + 1] == '\n' && buf[i + 2] == '\r' && buf[i + 3] == '\n')
            return buf + i;
    return NULL;
}

/* Find the next CRLF in [p, end); returns a pointer to the '\r' or NULL. */
static const char *find_crlf(const char *p, const char *end)
{
    for (; p + 1 < end; p++)
        if (p[0] == '\r' && p[1] == '\n')
            return p;
    return NULL;
}

static int parse_request_line(const char *p, const char *eol, http_request *req)
{
    const char *sp1 = memchr(p, ' ', (size_t)(eol - p));
    if (!sp1 || sp1 == p)
        return 400;
    size_t mlen = (size_t)(sp1 - p);
    if (mlen >= sizeof req->method)
        return 501;                       /* no method we implement is that long */
    for (size_t i = 0; i < mlen; i++)
        if (!is_tchar((unsigned char)p[i]))
            return 400;
    memcpy(req->method, p, mlen);
    req->method[mlen] = '\0';

    const char *t = sp1 + 1;
    const char *sp2 = memchr(t, ' ', (size_t)(eol - t));
    if (!sp2 || sp2 == t)
        return 400;
    size_t tlen = (size_t)(sp2 - t);
    if (tlen >= sizeof req->target)
        return 414;
    for (size_t i = 0; i < tlen; i++) {
        unsigned char c = (unsigned char)t[i];
        if (c <= 0x20 || c == 0x7f)
            return 400;
    }
    memcpy(req->target, t, tlen);
    req->target[tlen] = '\0';

    const char *v = sp2 + 1;
    size_t vlen = (size_t)(eol - v);
    if (vlen == 8 && memcmp(v, "HTTP/1.", 7) == 0 && (v[7] == '0' || v[7] == '1')) {
        req->version_minor = v[7] - '0';
        return HTTP_PARSE_OK;
    }
    if (vlen >= 5 && memcmp(v, "HTTP/", 5) == 0)
        return 505;
    return 400;
}

static int parse_header_line(const char *p, const char *eol, http_request *req)
{
    if (*p == ' ' || *p == '\t')
        return 400;                       /* obsolete line folding */
    const char *colon = memchr(p, ':', (size_t)(eol - p));
    if (!colon || colon == p)
        return 400;
    size_t nlen = (size_t)(colon - p);
    for (size_t i = 0; i < nlen; i++)
        if (!is_tchar((unsigned char)p[i]))
            return 400;                   /* also rejects "Host : x" */

    const char *v = colon + 1, *vend = eol;
    while (v < vend && (*v == ' ' || *v == '\t'))
        v++;
    while (vend > v && (vend[-1] == ' ' || vend[-1] == '\t'))
        vend--;
    size_t vlen = (size_t)(vend - v);
    for (size_t i = 0; i < vlen; i++) {
        unsigned char c = (unsigned char)v[i];
        if ((c < 0x20 && c != '\t') || c == 0x7f)
            return 400;
    }

    if (req->nheaders == HTTP_MAX_HEADERS)
        return 431;
    http_header *h = &req->headers[req->nheaders];
    if (nlen >= sizeof h->name || vlen >= sizeof h->value)
        return 431;
    memcpy(h->name, p, nlen);
    h->name[nlen] = '\0';
    memcpy(h->value, v, vlen);
    h->value[vlen] = '\0';
    req->nheaders++;
    return HTTP_PARSE_OK;
}

static size_t count_headers(const http_request *req, const char *name)
{
    size_t n = 0;
    for (size_t i = 0; i < req->nheaders; i++)
        if (strcasecmp(req->headers[i].name, name) == 0)
            n++;
    return n;
}

int http_parse_request(const char *buf, size_t len, http_request *req, size_t *consumed)
{
    memset(req, 0, sizeof *req);

    const char *head_end = find_head_end(buf, len);
    if (!head_end)
        return len >= HTTP_MAX_HEAD ? 431 : HTTP_PARSE_INCOMPLETE;
    size_t head_len = (size_t)(head_end - buf) + 4;
    const char *lines_end = head_end + 2;          /* includes the last header's CRLF */

    const char *eol = find_crlf(buf, lines_end);
    int rc = parse_request_line(buf, eol, req);
    if (rc != HTTP_PARSE_OK)
        return rc;

    for (const char *p = eol + 2; p < lines_end; p = eol + 2) {
        eol = find_crlf(p, lines_end);
        rc = parse_header_line(p, eol, req);
        if (rc != HTTP_PARSE_OK)
            return rc;
    }

    /* Semantic checks. */
    size_t hosts = count_headers(req, "Host");
    if (hosts > 1 || (req->version_minor == 1 && hosts == 0))
        return 400;
    if (http_get_header(req, "Transfer-Encoding"))
        return 501;                       /* chunked request bodies not supported */

    size_t ncl = count_headers(req, "Content-Length");
    if (ncl > 1)
        return 400;
    if (ncl == 1) {
        const char *cl = http_get_header(req, "Content-Length");
        size_t n = 0, digits = strlen(cl);
        if (digits == 0 || digits > 18)
            return digits ? 413 : 400;
        for (const char *c = cl; *c; c++) {
            if (!isdigit((unsigned char)*c))
                return 400;
            n = n * 10 + (size_t)(*c - '0');
        }
        if (n > HTTP_MAX_BODY)
            return 413;
        req->content_length = n;
    }

    if (len < head_len + req->content_length)
        return HTTP_PARSE_INCOMPLETE;
    *consumed = head_len + req->content_length;
    return HTTP_PARSE_OK;
}

const char *http_get_header(const http_request *req, const char *name)
{
    for (size_t i = 0; i < req->nheaders; i++)
        if (strcasecmp(req->headers[i].name, name) == 0)
            return req->headers[i].value;
    return NULL;
}

int http_header_has_token(const char *value, const char *token)
{
    size_t tlen = strlen(token);
    const char *p = value;
    while (*p) {
        while (*p == ' ' || *p == '\t' || *p == ',')
            p++;
        const char *start = p;
        while (*p && *p != ',')
            p++;
        const char *end = p;
        while (end > start && (end[-1] == ' ' || end[-1] == '\t'))
            end--;
        if ((size_t)(end - start) == tlen && strncasecmp(start, token, tlen) == 0)
            return 1;
    }
    return 0;
}

int http_wants_keep_alive(const http_request *req)
{
    const char *conn = http_get_header(req, "Connection");
    if (req->version_minor >= 1)
        return !(conn && http_header_has_token(conn, "close"));
    return conn && http_header_has_token(conn, "keep-alive");
}

const char *http_status_text(int status)
{
    switch (status) {
    case 200: return "OK";
    case 301: return "Moved Permanently";
    case 304: return "Not Modified";
    case 400: return "Bad Request";
    case 403: return "Forbidden";
    case 404: return "Not Found";
    case 405: return "Method Not Allowed";
    case 408: return "Request Timeout";
    case 413: return "Content Too Large";
    case 414: return "URI Too Long";
    case 431: return "Request Header Fields Too Large";
    case 500: return "Internal Server Error";
    case 501: return "Not Implemented";
    case 503: return "Service Unavailable";
    case 505: return "HTTP Version Not Supported";
    default:  return "Unknown";
    }
}

size_t http_format_date(time_t t, char *out, size_t outsz)
{
    struct tm tm;
    if (!gmtime_r(&t, &tm))
        return 0;
    /* strftime's %a/%b are locale dependent; we never call setlocale(), so the
     * "C" locale's English names are used, as HTTP requires. */
    return strftime(out, outsz, "%a, %d %b %Y %H:%M:%S GMT", &tm);
}

int http_parse_date(const char *s, time_t *out)
{
    struct tm tm;
    memset(&tm, 0, sizeof tm);
    const char *end = strptime(s, "%a, %d %b %Y %H:%M:%S GMT", &tm);
    if (!end || *end != '\0')
        return -1;
    *out = timegm(&tm);
    return 0;
}

/* snprintf that appends at *pos and tracks overflow. */
static int appendf(char *out, size_t outsz, size_t *pos, const char *fmt, ...)
{
    if (*pos >= outsz)
        return -1;
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(out + *pos, outsz - *pos, fmt, ap);
    va_end(ap);
    if (n < 0 || (size_t)n >= outsz - *pos)
        return -1;
    *pos += (size_t)n;
    return 0;
}

int http_format_head(char *out, size_t outsz, int status, const char *content_type,
                     long long content_length, int keep_alive, const char *extra,
                     time_t now)
{
    char date[64];
    http_format_date(now, date, sizeof date);
    size_t pos = 0;
    if (appendf(out, outsz, &pos, "HTTP/1.1 %d %s\r\nDate: %s\r\nServer: %s\r\n",
                status, http_status_text(status), date, HTTP_SERVER_NAME) < 0)
        return -1;
    if (content_type && appendf(out, outsz, &pos, "Content-Type: %s\r\n", content_type) < 0)
        return -1;
    if (content_length >= 0 &&
        appendf(out, outsz, &pos, "Content-Length: %lld\r\n", content_length) < 0)
        return -1;
    if (appendf(out, outsz, &pos, "Connection: %s\r\n", keep_alive ? "keep-alive" : "close") < 0)
        return -1;
    if (extra && appendf(out, outsz, &pos, "%s", extra) < 0)
        return -1;
    if (appendf(out, outsz, &pos, "\r\n") < 0)
        return -1;
    return (int)pos;
}

/* path.c — URL decoding and path traversal protection. */
#include "path.h"
#include "http.h"

#include <stdio.h>
#include <string.h>

static int hexval(int c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

int url_decode(const char *in, size_t len, char *out, size_t outsz)
{
    size_t o = 0;
    if (outsz == 0)
        return -1;
    for (size_t i = 0; i < len; i++) {
        int c = (unsigned char)in[i];
        if (c == '%') {
            if (i + 2 >= len)
                return -1;              /* truncated escape like "%4" */
            int hi = hexval((unsigned char)in[i + 1]);
            int lo = hexval((unsigned char)in[i + 2]);
            if (hi < 0 || lo < 0)
                return -1;
            c = hi * 16 + lo;
            if (c == 0)
                return -1;              /* %00 would truncate C strings */
            i += 2;
        }
        if (o + 1 >= outsz)
            return -1;
        out[o++] = (char)c;
    }
    out[o] = '\0';
    return (int)o;
}

int http_resolve_path(const char *root, const char *target, char *out, size_t outsz,
                      char *url_path, size_t url_path_sz)
{
    if (target[0] != '/')
        return PATH_BAD;                /* only origin-form targets are served */

    size_t plen = strcspn(target, "?#");
    char decoded[HTTP_MAX_TARGET];
    if (url_decode(target, plen, decoded, sizeof decoded) < 0)
        return PATH_BAD;
    if (url_path) {
        if (strlen(decoded) >= url_path_sz)
            return PATH_BAD;
        strcpy(url_path, decoded);
    }

    /* Normalise segment by segment into `norm`, which always looks like
     * "" or "/a/b". Popping a segment truncates back to the previous '/'. */
    char norm[HTTP_MAX_TARGET];
    size_t n = 0;
    norm[0] = '\0';
    char *save = NULL;
    for (char *seg = strtok_r(decoded, "/", &save); seg; seg = strtok_r(NULL, "/", &save)) {
        if (strcmp(seg, ".") == 0)
            continue;
        if (strcmp(seg, "..") == 0) {
            if (n == 0)
                return PATH_FORBIDDEN;  /* would climb above the document root */
            while (n > 0 && norm[n - 1] != '/')
                n--;
            n--;                        /* drop the separator itself */
            norm[n] = '\0';
            continue;
        }
        if (seg[0] == '.')
            return PATH_FORBIDDEN;      /* hidden files: .git, .env, .htpasswd ... */
        size_t slen = strlen(seg);
        if (n + 1 + slen + 1 > sizeof norm)
            return PATH_BAD;
        norm[n++] = '/';
        memcpy(norm + n, seg, slen);
        n += slen;
        norm[n] = '\0';
    }

    int w = snprintf(out, outsz, "%s%s", root, n ? norm : "");
    if (w < 0 || (size_t)w >= outsz)
        return PATH_BAD;
    if (w == 0) {                       /* root "" (unlikely) → current dir */
        if (outsz < 2)
            return PATH_BAD;
        strcpy(out, ".");
    }
    return PATH_OK;
}

int path_within_root(const char *root, const char *p)
{
    size_t len = strlen(root);
    if (len == 1 && root[0] == '/')
        return p[0] == '/';
    return strncmp(p, root, len) == 0 && (p[len] == '/' || p[len] == '\0');
}

/*
 * path.h — turn a request-target into a safe filesystem path.
 *
 * This is the security boundary of a static file server: every byte of the
 * URL is attacker controlled, so decoding and normalisation happen here,
 * before anything touches the filesystem.
 */
#ifndef PATH_H
#define PATH_H

#include <stddef.h>

#define PATH_OK         0
#define PATH_BAD       (-1)   /* malformed: answer 400 */
#define PATH_FORBIDDEN (-2)   /* escapes the root or names a dotfile: answer 403 */

/* Percent-decode in[0..len) into out. Rejects truncated or non-hex escapes
 * and encoded NUL bytes. '+' is left alone (it only means space in queries).
 * Returns the decoded length, or -1. */
int url_decode(const char *in, size_t len, char *out, size_t outsz);

/*
 * Resolve `target` (e.g. "/docs/a%20b.txt?x=1") under `root`.
 * Strips the query and fragment, decodes, collapses "." and empty segments,
 * applies ".." and refuses to climb above the root, and refuses any segment
 * starting with '.' so files like .git/ and .env are never served.
 * On success writes root + normalised path to out (no trailing slash) and,
 * if url_path is non-NULL, the decoded path as sent (for display/redirects).
 */
int http_resolve_path(const char *root, const char *target, char *out, size_t outsz,
                      char *url_path, size_t url_path_sz);

/* True when the canonical path `p` is `root` itself or lies beneath it. */
int path_within_root(const char *root, const char *p);

#endif

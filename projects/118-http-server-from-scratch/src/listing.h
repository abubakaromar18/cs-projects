/* listing.h — HTML directory index generation. */
#ifndef LISTING_H
#define LISTING_H

#include "strbuf.h"

/*
 * Write an HTML index of directory `fs_dir` into `out`.
 * `url_path` is the decoded URL of the directory (ending in '/'), used for
 * the title and to decide whether a "../" link makes sense. Entries are
 * sorted, dotfiles are hidden, directories get a trailing '/', and every name
 * is URL-encoded in hrefs and HTML-escaped in text.
 * Returns 0, or -1 if the directory could not be read.
 */
int build_dir_listing(const char *fs_dir, const char *url_path, strbuf *out);

#endif

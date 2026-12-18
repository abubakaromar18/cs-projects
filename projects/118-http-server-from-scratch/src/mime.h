/* mime.h — map file names to Content-Type values. */
#ifndef MIME_H
#define MIME_H

/* Content-Type for `path` based on its extension (case-insensitive).
 * Text types carry "; charset=utf-8". Unknown types are
 * "application/octet-stream". The returned string is static. */
const char *mime_type_for(const char *path);

#endif

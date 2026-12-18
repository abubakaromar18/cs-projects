/* listing.c — auto-generated directory indexes. */
#include "listing.h"

#include <dirent.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

typedef struct {
    char *name;
    int   is_dir;
    long long size;
} entry;

static int cmp_entry(const void *a, const void *b)
{
    const entry *x = a, *y = b;
    if (x->is_dir != y->is_dir)
        return y->is_dir - x->is_dir;          /* directories first */
    return strcmp(x->name, y->name);
}

int build_dir_listing(const char *fs_dir, const char *url_path, strbuf *out)
{
    DIR *d = opendir(fs_dir);
    if (!d)
        return -1;

    entry *items = NULL;
    size_t n = 0, cap = 0;
    struct dirent *de;
    while ((de = readdir(d)) != NULL) {
        if (de->d_name[0] == '.')
            continue;                           /* hides ".", ".." and dotfiles */
        char full[PATH_MAX];
        struct stat st;
        if (snprintf(full, sizeof full, "%s/%s", fs_dir, de->d_name) >= (int)sizeof full ||
            stat(full, &st) != 0)
            continue;
        if (n == cap) {
            cap = cap ? cap * 2 : 32;
            entry *grown = realloc(items, cap * sizeof *items);
            if (!grown)
                break;
            items = grown;
        }
        items[n].name = strdup(de->d_name);
        if (!items[n].name)
            break;
        items[n].is_dir = S_ISDIR(st.st_mode);
        items[n].size = (long long)st.st_size;
        n++;
    }
    closedir(d);
    qsort(items, n, sizeof *items, cmp_entry);

    sb_puts(out, "<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\"><title>Index of ");
    sb_html_escape(out, url_path);
    sb_puts(out, "</title></head>\n<body>\n<h1>Index of ");
    sb_html_escape(out, url_path);
    sb_puts(out, "</h1>\n<ul>\n");
    if (strcmp(url_path, "/") != 0)
        sb_puts(out, "<li><a href=\"../\">../</a></li>\n");
    for (size_t i = 0; i < n; i++) {
        sb_puts(out, "<li><a href=\"");
        sb_url_encode(out, items[i].name);
        if (items[i].is_dir)
            sb_puts(out, "/");
        sb_puts(out, "\">");
        sb_html_escape(out, items[i].name);
        if (items[i].is_dir)
            sb_puts(out, "/</a></li>\n");
        else
            sb_printf(out, "</a> (%lld bytes)</li>\n", items[i].size);
        free(items[i].name);
    }
    free(items);
    sb_puts(out, "</ul>\n</body></html>\n");
    return out->oom ? -1 : 0;
}

/*
 * tree.c - directory scanning, pruning and rendering.
 */
#include "tree.h"

#include <dirent.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "pattern.h"
#include "strbuf.h"

/* ---------- small helpers ---------- */

static void *xmalloc(size_t n) {
    void *p = malloc(n);
    if (!p) {
        perror("tree: malloc");
        exit(2);
    }
    return p;
}

static char *xstrdup(const char *s) {
    size_t n = strlen(s) + 1;
    return memcpy(xmalloc(n), s, n);
}

static char *join_path(const char *dir, const char *name) {
    size_t a = strlen(dir), b = strlen(name);
    int need_slash = a > 0 && dir[a - 1] != '/';
    char *p = xmalloc(a + (size_t)need_slash + b + 1);
    memcpy(p, dir, a);
    if (need_slash)
        p[a] = '/';
    memcpy(p + a + (size_t)need_slash, name, b + 1);
    return p;
}

/* Read a symlink's target into a freshly allocated string. The buffer
 * grows until readlink() no longer fills it, since st_size can be 0 for
 * links on some filesystems (e.g. /proc). */
static char *read_link(const char *path) {
    size_t cap = 128;
    for (;;) {
        char *buf = xmalloc(cap);
        ssize_t n = readlink(path, buf, cap);
        if (n < 0) {
            free(buf);
            return xstrdup("?");
        }
        if ((size_t)n < cap) {
            buf[n] = '\0';
            return buf;
        }
        free(buf);
        cap *= 2;
    }
}

static tree_node *node_new(const char *name) {
    tree_node *n = xmalloc(sizeof *n);
    memset(n, 0, sizeof *n);
    n->name = xstrdup(name);
    return n;
}

void tree_free(tree_node *n) {
    if (!n)
        return;
    for (size_t i = 0; i < n->nkids; i++)
        tree_free(n->kids[i]);
    free(n->kids);
    free(n->name);
    free(n->link_target);
    free(n);
}

/* ---------- pass 1: scan ---------- */

/* qsort comparators get no context argument in ISO C, so the one setting
 * that affects ordering is passed through a file-scope variable. It is only
 * written immediately before each qsort call. */
static int sort_dirs_first;

static int cmp_nodes(const void *pa, const void *pb) {
    const tree_node *a = *(tree_node *const *)pa;
    const tree_node *b = *(tree_node *const *)pb;
    if (sort_dirs_first && a->is_dir != b->is_dir)
        return a->is_dir ? -1 : 1;
    /* Byte-wise order: deterministic regardless of locale. */
    return strcmp(a->name, b->name);
}

/* Decide whether an entry passes the user's filters. */
static int wanted(const char *name, int is_dir, const tree_options *o) {
    if (name[0] == '.' && !o->show_hidden)
        return 0;
    if (o->exclude && pattern_list_match(o->exclude, name))
        return 0;
    if (!is_dir) {
        if (o->dirs_only)
            return 0;
        if (o->include && !pattern_list_match(o->include, name))
            return 0;
    }
    return 1;
}

static void push_kid(tree_node *parent, tree_node *kid, size_t *cap) {
    if (parent->nkids == *cap) {
        *cap = *cap ? *cap * 2 : 8;
        tree_node **k = realloc(parent->kids, *cap * sizeof *k);
        if (!k) {
            perror("tree: realloc");
            exit(2);
        }
        parent->kids = k;
    }
    parent->kids[parent->nkids++] = kid;
}

/*
 * Fill dir->kids with the filtered, sorted contents of path. depth is the
 * depth of dir itself (root = 0); its children are at depth + 1.
 */
static void scan_dir(tree_node *dir, const char *path, int depth, const tree_options *o) {
    DIR *d = opendir(path);
    if (!d) {
        dir->open_error = errno ? errno : EIO;
        return;
    }

    size_t cap = 0;
    struct dirent *ent;
    while ((ent = readdir(d)) != NULL) {
        const char *name = ent->d_name;
        if (!strcmp(name, ".") || !strcmp(name, ".."))
            continue;

        char *child_path = join_path(path, name);
        struct stat st;
        if (lstat(child_path, &st) != 0) {
            free(child_path);       /* vanished between readdir and lstat */
            continue;
        }

        int is_link = S_ISLNK(st.st_mode);
        int is_dir = S_ISDIR(st.st_mode);
        if (is_link) {
            /* A link to a directory is shown and counted as a directory,
             * but never followed: that is how we avoid symlink cycles. */
            struct stat target;
            if (stat(child_path, &target) == 0 && S_ISDIR(target.st_mode))
                is_dir = 1;
        }

        if (!wanted(name, is_dir, o)) {
            free(child_path);
            continue;
        }

        tree_node *kid = node_new(name);
        kid->is_dir = is_dir;
        kid->is_link = is_link;
        kid->size = st.st_size;
        if (is_link)
            kid->link_target = read_link(child_path);

        int child_depth = depth + 1;
        if (is_dir && !is_link && (o->max_depth < 0 || child_depth < o->max_depth))
            scan_dir(kid, child_path, child_depth, o);

        push_kid(dir, kid, &cap);
        free(child_path);
    }
    closedir(d);

    sort_dirs_first = o->dirs_first;
    if (dir->nkids > 1)
        qsort(dir->kids, dir->nkids, sizeof *dir->kids, cmp_nodes);
}

tree_node *tree_scan(const char *root, const tree_options *o, int *err) {
    struct stat st;
    if (stat(root, &st) != 0) {
        *err = errno;
        return NULL;
    }
    if (!S_ISDIR(st.st_mode)) {
        *err = ENOTDIR;
        return NULL;
    }
    tree_node *n = node_new(root);
    n->is_dir = 1;
    n->size = st.st_size;
    scan_dir(n, root, 0, o);
    return n;
}

/* ---------- pass 2: prune ---------- */

/* Post-order: children are pruned before we decide about their parent, so
 * a chain like a/b/c with nothing inside collapses entirely. */
void tree_prune(tree_node *root) {
    size_t keep = 0;
    for (size_t i = 0; i < root->nkids; i++) {
        tree_node *k = root->kids[i];
        if (k->is_dir && !k->is_link) {
            tree_prune(k);
            if (k->nkids == 0 && !k->open_error) {
                tree_free(k);
                continue;
            }
        }
        root->kids[keep++] = k;
    }
    root->nkids = keep;
}

/* ---------- pass 3: render ---------- */

void format_human_size(off_t bytes, char *buf, size_t bufsz) {
    static const char units[] = "KMGTPE";
    if (bytes < 1024) {
        snprintf(buf, bufsz, "%lld", (long long)bytes);
        return;
    }
    double v = (double)bytes;
    int u = -1;
    while (v >= 1024.0 && u < 5) {
        v /= 1024.0;
        u++;
    }
    /* One decimal below 10 (e.g. 4.0K), whole numbers above (e.g. 12M).
     * Rounding 9.96 up to "10.0" would be wider, so print it as "10". */
    if (v < 9.95)
        snprintf(buf, bufsz, "%.1f%c", v, units[u]);
    else
        snprintf(buf, bufsz, "%.0f%c", v, units[u]);
}

typedef struct {
    const char *branch;   /* "├── " */
    const char *last;     /* "└── " */
    const char *pipe;     /* "│   " */
    const char *blank;    /* "    " */
} glyphs;

static const glyphs UTF8_GLYPHS  = { "├── ", "└── ", "│   ", "    " };
static const glyphs ASCII_GLYPHS = { "|-- ", "`-- ", "|   ", "    " };

static void print_entry(const tree_node *n, const char *display_name,
                        const tree_options *o, FILE *out) {
    if (o->sizes == SIZE_BYTES) {
        fprintf(out, "[%11lld]  ", (long long)n->size);
    } else if (o->sizes == SIZE_HUMAN) {
        char hb[32];
        format_human_size(n->size, hb, sizeof hb);
        fprintf(out, "[%5s]  ", hb);
    }
    fputs(display_name, out);
    if (n->link_target)
        fprintf(out, " -> %s", n->link_target);
    if (n->open_error)
        fprintf(out, "  [error opening dir: %s]", strerror(n->open_error));
    fputc('\n', out);
}

static void render_kids(const tree_node *dir, strbuf *prefix, strbuf *path,
                        const tree_options *o, const glyphs *g,
                        tree_stats *stats, FILE *out) {
    for (size_t i = 0; i < dir->nkids; i++) {
        const tree_node *k = dir->kids[i];
        int last = (i + 1 == dir->nkids);

        size_t path_mark = path->len;
        if (o->full_path) {
            if (path->len && path->data[path->len - 1] != '/')
                strbuf_append(path, "/");
            strbuf_append(path, k->name);
        }

        fputs(prefix->data, out);
        fputs(last ? g->last : g->branch, out);
        print_entry(k, o->full_path ? path->data : k->name, o, out);

        if (k->is_dir)
            stats->dirs++;
        else
            stats->files++;

        if (k->nkids) {
            /* Push this level's continuation glyph, recurse, then pop. */
            size_t mark = prefix->len;
            strbuf_append(prefix, last ? g->blank : g->pipe);
            render_kids(k, prefix, path, o, g, stats, out);
            strbuf_truncate(prefix, mark);
        }
        strbuf_truncate(path, path_mark);
    }
}

void tree_render(const tree_node *root, const tree_options *o,
                 tree_stats *stats, FILE *out) {
    const glyphs *g = o->ascii ? &ASCII_GLYPHS : &UTF8_GLYPHS;
    /* The root line is just the path as given, never decorated with a
     * size, so output for the same tree is stable across filesystems. */
    fputs(root->name, out);
    fputc('\n', out);

    strbuf prefix, path;
    strbuf_init(&prefix);
    strbuf_init(&path);
    strbuf_append(&path, root->name);
    render_kids(root, &prefix, &path, o, g, stats, out);
    strbuf_free(&prefix);
    strbuf_free(&path);
}

void tree_report(const tree_stats *s, const tree_options *o, FILE *out) {
    fprintf(out, "\n%lu director%s", s->dirs, s->dirs == 1 ? "y" : "ies");
    if (!o->dirs_only)
        fprintf(out, ", %lu file%s", s->files, s->files == 1 ? "" : "s");
    fputc('\n', out);
}

int tree_run(const tree_options *o, FILE *out, FILE *err) {
    tree_stats stats = {0, 0};
    int status = 0;
    for (int i = 0; i < o->nroots; i++) {
        int e = 0;
        tree_node *root = tree_scan(o->roots[i], o, &e);
        if (!root) {
            fprintf(out, "%s  [error opening dir]\n", o->roots[i]);
            fprintf(err, "tree: %s: %s\n", o->roots[i], strerror(e));
            status = 1;
            continue;
        }
        if (o->prune)
            tree_prune(root);
        tree_render(root, o, &stats, out);
        tree_free(root);
    }
    if (!o->no_report)
        tree_report(&stats, o, out);
    return status;
}

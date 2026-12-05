/*
 * tree.h - scan a directory hierarchy into memory, prune it, and render it.
 *
 * The work is split into three passes over an in-memory n-ary tree:
 *   1. scan   - depth-first walk of the filesystem, applying filters
 *   2. prune  - post-order pass that drops directories left empty (--prune)
 *   3. render - pre-order pass that draws the branches and counts entries
 * Keeping the passes separate means pruning can look at a directory's
 * whole subtree before anything about that directory is printed.
 */
#ifndef TREE_TREE_H
#define TREE_TREE_H

#include <stdio.h>
#include <sys/types.h>

#include "options.h"

typedef struct tree_node {
    char  *name;            /* entry name (or the root path as given) */
    char  *link_target;     /* symlink contents, or NULL              */
    off_t  size;            /* st_size from lstat                      */
    int    is_dir;          /* directory, or symlink to a directory    */
    int    is_link;
    int    open_error;      /* errno if the directory couldn't be read */
    struct tree_node **kids;
    size_t nkids;
} tree_node;

typedef struct {
    unsigned long dirs;
    unsigned long files;
} tree_stats;

/* Build the in-memory tree for one root. Returns NULL only if the root
 * itself can't be stat'ed or isn't a directory; *err receives errno. */
tree_node *tree_scan(const char *root, const tree_options *o, int *err);

/* Remove directories that have no children (never removes the root). */
void tree_prune(tree_node *root);

/* Draw the tree to out and add what was drawn to *stats. */
void tree_render(const tree_node *root, const tree_options *o,
                 tree_stats *stats, FILE *out);

void tree_free(tree_node *n);

/* Format a byte count the way `tree -h` does: 512, 4.0K, 12M ... */
void format_human_size(off_t bytes, char *buf, size_t bufsz);

/* Print the summary line, e.g. "3 directories, 1 file". */
void tree_report(const tree_stats *s, const tree_options *o, FILE *out);

/* Convenience: scan + prune + render + report for every root in o.
 * Returns 0 on success, 1 if any root couldn't be opened. */
int tree_run(const tree_options *o, FILE *out, FILE *err);

#endif

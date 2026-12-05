/*
 * options.c - a small, re-entrant argument parser (no getopt globals, so
 * the unit tests can call it many times in one process).
 */
#include "options.h"

#include <errno.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>

static char default_root[] = ".";

void options_usage(FILE *out) {
    fputs(
        "Usage: tree [OPTIONS] [DIRECTORY...]\n"
        "List the contents of directories in a tree-like format.\n"
        "\n"
        "  -a            show hidden files (names starting with '.')\n"
        "  -d            list directories only\n"
        "  -f            print the full path prefix for each entry\n"
        "  -L LEVEL      descend at most LEVEL directories deep\n"
        "  -P PATTERN    list only files matching PATTERN (globs joined by '|')\n"
        "  -I PATTERN    do not list entries matching PATTERN\n"
        "  -s            print the size of each file in bytes\n"
        "  -H            print sizes in human-readable form (K, M, G)\n"
        "      --dirsfirst  list directories before files\n"
        "      --prune      omit directories that end up empty (useful with -P)\n"
        "      --noreport   omit the 'N directories, M files' summary\n"
        "      --ascii      draw with plain ASCII instead of box characters\n"
        "      --help       show this help\n",
        out);
}

/* Parse a non-negative depth; returns -1 on error. */
static int parse_level(const char *s) {
    char *end;
    errno = 0;
    long v = strtol(s, &end, 10);
    if (errno || end == s || *end || v < 1 || v > INT_MAX)
        return -1;
    return (int)v;
}

parse_result options_parse(int argc, char **argv, tree_options *o, FILE *err) {
    memset(o, 0, sizeof *o);
    o->max_depth = -1;
    o->roots = calloc((size_t)(argc > 0 ? argc : 1), sizeof *o->roots);
    if (!o->roots) {
        fputs("tree: out of memory\n", err);
        return PARSE_ERROR;
    }

    int only_operands = 0;
    for (int i = 1; i < argc; i++) {
        char *a = argv[i];

        if (only_operands || a[0] != '-' || a[1] == '\0') {
            o->roots[o->nroots++] = a;
            continue;
        }
        if (strcmp(a, "--") == 0) {
            only_operands = 1;
            continue;
        }
        if (a[1] == '-') {
            const char *name = a + 2;
            if      (!strcmp(name, "help"))      return PARSE_HELP;
            else if (!strcmp(name, "dirsfirst")) o->dirs_first = 1;
            else if (!strcmp(name, "noreport"))  o->no_report = 1;
            else if (!strcmp(name, "ascii"))     o->ascii = 1;
            else if (!strcmp(name, "prune"))     o->prune = 1;
            else {
                fprintf(err, "tree: unknown option '%s'\n", a);
                return PARSE_ERROR;
            }
            continue;
        }

        /* Cluster of short flags, e.g. -adL2 */
        for (char *p = a + 1; *p; p++) {
            char c = *p;
            switch (c) {
            case 'a': o->show_hidden = 1; break;
            case 'd': o->dirs_only = 1; break;
            case 'f': o->full_path = 1; break;
            case 's': o->sizes = SIZE_BYTES; break;
            case 'H': o->sizes = SIZE_HUMAN; break;
            case 'L': case 'P': case 'I': {
                /* Argument is the rest of this word, or the next word. */
                const char *arg = p[1] ? p + 1 : (i + 1 < argc ? argv[++i] : NULL);
                if (!arg) {
                    fprintf(err, "tree: option -%c requires an argument\n", c);
                    return PARSE_ERROR;
                }
                if (c == 'L') {
                    o->max_depth = parse_level(arg);
                    if (o->max_depth < 0) {
                        fprintf(err, "tree: invalid level '%s' (must be > 0)\n", arg);
                        return PARSE_ERROR;
                    }
                } else if (c == 'P') {
                    o->include = arg;
                } else {
                    o->exclude = arg;
                }
                p += strlen(p) - 1;   /* consumed the rest of the cluster */
                break;
            }
            default:
                fprintf(err, "tree: unknown option '-%c'\n", c);
                return PARSE_ERROR;
            }
        }
    }

    if (o->nroots == 0)
        o->roots[o->nroots++] = default_root;
    return PARSE_OK;
}

void options_free(tree_options *o) {
    free(o->roots);
    o->roots = NULL;
    o->nroots = 0;
}

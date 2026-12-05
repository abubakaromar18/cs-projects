/*
 * options.h - command-line options for tree.
 */
#ifndef TREE_OPTIONS_H
#define TREE_OPTIONS_H

#include <stdio.h>

typedef enum { SIZE_NONE, SIZE_BYTES, SIZE_HUMAN } size_mode;

typedef struct {
    int         show_hidden;  /* -a          include dotfiles            */
    int         dirs_only;    /* -d          list directories only       */
    int         full_path;    /* -f          print full path per entry   */
    int         dirs_first;   /* --dirsfirst directories before files    */
    int         no_report;    /* --noreport  omit the summary line       */
    int         ascii;        /* --ascii     use |-- `-- instead of UTF-8 */
    int         prune;        /* --prune     hide dirs left empty by -P  */
    int         max_depth;    /* -L N        -1 means unlimited          */
    size_mode   sizes;        /* -s / -H                                 */
    const char *include;      /* -P PATTERN  files must match            */
    const char *exclude;      /* -I PATTERN  entries matching are hidden */
    char      **roots;        /* directories to list (points into argv)  */
    int         nroots;
} tree_options;

typedef enum { PARSE_OK, PARSE_HELP, PARSE_ERROR } parse_result;

/*
 * Parse argv into *o. Error messages go to err. Supports clustered short
 * flags (-ad), attached or separate arguments (-L2, -L 2), long options,
 * and "--" to end option processing. With no directory given, roots is
 * set to {"."}. The roots array must be released with options_free().
 */
parse_result options_parse(int argc, char **argv, tree_options *o, FILE *err);
void options_free(tree_options *o);
void options_usage(FILE *out);

#endif

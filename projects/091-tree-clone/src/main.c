/*
 * main.c - entry point: parse options, run, map results to exit codes.
 *   0  success
 *   1  a directory could not be opened (output still produced for others)
 *   2  usage error
 */
#include <stdio.h>

#include "options.h"
#include "tree.h"

int main(int argc, char **argv) {
    tree_options o;
    parse_result r = options_parse(argc, argv, &o, stderr);
    if (r == PARSE_HELP) {
        options_usage(stdout);
        options_free(&o);
        return 0;
    }
    if (r == PARSE_ERROR) {
        fputs("Try 'tree --help' for more information.\n", stderr);
        options_free(&o);
        return 2;
    }
    int status = tree_run(&o, stdout, stderr);
    options_free(&o);
    return status;
}

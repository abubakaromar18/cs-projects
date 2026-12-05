/*
 * pattern.h - wildcard matching for -P / -I.
 *
 * A pattern list is one or more shell globs separated by '|', e.g.
 * "*.c|*.h|Makefile". A name matches the list if it matches any glob.
 */
#ifndef TREE_PATTERN_H
#define TREE_PATTERN_H

/* Match a single glob: '*' any run, '?' one char, '[...]' a class
 * (with ranges and leading '!' or '^' for negation), '\' escapes. */
int glob_match(const char *pat, const char *name);

/* Match against a '|'-separated list of globs. NULL list never matches. */
int pattern_list_match(const char *list, const char *name);

#endif

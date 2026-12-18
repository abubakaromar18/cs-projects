/*
 * builtins.h - commands implemented inside the shell.
 *
 * Some of these (cd, exit, export, fg) *must* be builtins: a child process
 * cannot change its parent's working directory, environment or job table.
 */
#ifndef MSH_BUILTINS_H
#define MSH_BUILTINS_H

typedef int (*BuiltinFn)(int argc, char **argv);

/* Returns the implementation of name, or NULL if it is not a builtin. */
BuiltinFn builtin_lookup(const char *name);

#endif

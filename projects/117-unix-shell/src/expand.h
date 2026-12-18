/*
 * expand.h - word expansion: tilde, variables, quote removal.
 *
 * Supported forms:
 *   ~ and ~/path         -> $HOME
 *   $NAME, ${NAME}       -> environment variable (empty if unset)
 *   $?                   -> exit status of the previous command
 *   $$                   -> pid of the shell
 *   'single quotes'      -> everything literal
 *   "double quotes"      -> literal except $ expansion and \$ \" \\ \`
 *   \c                   -> literal c
 *
 * Unlike POSIX sh, unquoted expansions are not split on whitespace: one raw
 * word always produces at most one argument (zsh behaves the same way).
 */
#ifndef MSH_EXPAND_H
#define MSH_EXPAND_H

#include <stddef.h>

/*
 * Expands raw into a newly allocated string stored in *out.
 * Returns 1 if a word was produced, 0 if the word expanded to nothing and was
 * not quoted (so it should be dropped, as `echo $UNSET x` gives one argument),
 * or -1 on error with a message in err.
 */
int expand_word(const char *raw, int last_status, char **out, char *err, size_t errlen);

#endif

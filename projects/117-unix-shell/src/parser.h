/*
 * parser.h - turns tokens into a list of pipelines.
 *
 * Grammar (simplified POSIX):
 *
 *   list      := pipeline ( sep pipeline )* [ ';' | '&' ]
 *   sep       := ';' | '&' | '&&' | '||' | newline
 *   pipeline  := command ( '|' command )*
 *   command   := ( WORD | redirect )+
 *   redirect  := [n]'<' WORD | [n]'>' WORD | [n]'>>' WORD | [n]'>&' DIGITS
 *
 * && and || have equal precedence and associate left, as in sh: each
 * pipeline records whether it runs always, only after success, or only after
 * failure of whatever ran before it.
 */
#ifndef MSH_PARSER_H
#define MSH_PARSER_H

#include <stddef.h>

#include "lexer.h"

typedef enum { REDIR_IN, REDIR_OUT, REDIR_APPEND, REDIR_DUP } RedirKind;

typedef struct {
    RedirKind kind;
    int fd;       /* descriptor being redirected */
    char *target; /* raw word: a file name, or a descriptor number for REDIR_DUP */
} Redirect;

typedef struct {
    char **argv; /* raw words, NULL-terminated (argv itself is NULL if argc == 0) */
    size_t argc;
    Redirect *redirs;
    size_t nredirs;
} Command;

typedef enum { RUN_ALWAYS, RUN_IF_SUCCESS, RUN_IF_FAILURE } RunCondition;

typedef struct {
    Command *cmds;
    size_t ncmds;
    int background;    /* ended with & */
    RunCondition cond; /* how it is chained to the previous pipeline */
} Pipeline;

typedef struct {
    Pipeline *items;
    size_t len;
} CommandList;

/* Returns 0 on success or -1 on a syntax error, with a message in err. */
int parse_tokens(const TokenList *toks, CommandList *out, char *err, size_t errlen);
void command_list_free(CommandList *list);

/* Reconstructs readable source text for a pipeline (used by `jobs`). Caller frees. */
char *pipeline_to_string(const Pipeline *p);

#endif

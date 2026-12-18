/*
 * lexer.h - splits a command line into tokens.
 *
 * Words are kept *raw*: quotes, backslashes and $variables are left in the
 * text and only interpreted later by expand_word(), right before a command
 * runs. Deferring expansion is what makes `cd /tmp; echo $PWD` and
 * `false; echo $?` see the values produced by the earlier command on the
 * same line.
 */
#ifndef MSH_LEXER_H
#define MSH_LEXER_H

#include <stddef.h>

typedef enum {
    TOK_WORD,
    TOK_PIPE,         /* |  */
    TOK_AMP,          /* &  */
    TOK_SEMI,         /* ;  */
    TOK_NEWLINE,      /* \n */
    TOK_AND,          /* && */
    TOK_OR,           /* || */
    TOK_REDIR_IN,     /* [n]<  */
    TOK_REDIR_OUT,    /* [n]>  */
    TOK_REDIR_APPEND, /* [n]>> */
    TOK_REDIR_DUP,    /* [n]>& */
} TokenType;

typedef struct {
    TokenType type;
    char *text; /* raw text for TOK_WORD, NULL otherwise */
    int fd;     /* file descriptor a redirection applies to, -1 otherwise */
} Token;

typedef struct {
    Token *items;
    size_t len;
    size_t cap;
} TokenList;

/* Returns 0 on success or -1 on a syntax error, with a message in err. */
int lex_line(const char *line, TokenList *out, char *err, size_t errlen);
void tokens_free(TokenList *list);
const char *token_type_name(TokenType t);
int token_is_redirect(TokenType t);

#endif

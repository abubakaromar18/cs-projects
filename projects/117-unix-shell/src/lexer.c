#include "lexer.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "util.h"

static void push(TokenList *l, TokenType type, char *text, int fd) {
    if (l->len == l->cap) {
        l->cap = l->cap ? l->cap * 2 : 8;
        l->items = xrealloc(l->items, l->cap * sizeof *l->items);
    }
    l->items[l->len++] = (Token){type, text, fd};
}

/* Characters that end a word unless quoted or escaped. */
static int is_meta(char c) {
    return c == '|' || c == '&' || c == ';' || c == '<' || c == '>' || c == '\n';
}

static int is_blank(char c) {
    return c == ' ' || c == '\t' || c == '\r';
}

/*
 * Scan one word starting at s[*pi]. Quoted sections may contain blanks and
 * metacharacters, so we walk the quoting structure but copy the text verbatim.
 */
static int scan_word(const char *s, size_t *pi, TokenList *out, char *err, size_t errlen) {
    size_t i = *pi, start = i;
    while (s[i] && !is_blank(s[i]) && !is_meta(s[i])) {
        char c = s[i];
        if (c == '\\') {
            i += s[i + 1] ? 2 : 1;
        } else if (c == '\'') {
            const char *end = strchr(s + i + 1, '\'');
            if (!end) {
                snprintf(err, errlen, "syntax error: unterminated single quote");
                return -1;
            }
            i = (size_t)(end - s) + 1;
        } else if (c == '"') {
            i++;
            while (s[i] && s[i] != '"') {
                if (s[i] == '\\' && s[i + 1]) i++;
                i++;
            }
            if (!s[i]) {
                snprintf(err, errlen, "syntax error: unterminated double quote");
                return -1;
            }
            i++;
        } else {
            i++;
        }
    }
    push(out, TOK_WORD, xstrndup(s + start, i - start), -1);
    *pi = i;
    return 0;
}

/* s[*pi] is '<' or '>'; fd is an explicit prefix like the 2 in 2>, or -1. */
static void scan_redirect(const char *s, size_t *pi, int fd, TokenList *out) {
    size_t i = *pi;
    if (s[i] == '<') {
        push(out, TOK_REDIR_IN, NULL, fd < 0 ? 0 : fd);
        i++;
    } else if (s[i + 1] == '>') {
        push(out, TOK_REDIR_APPEND, NULL, fd < 0 ? 1 : fd);
        i += 2;
    } else if (s[i + 1] == '&') {
        push(out, TOK_REDIR_DUP, NULL, fd < 0 ? 1 : fd);
        i += 2;
    } else {
        push(out, TOK_REDIR_OUT, NULL, fd < 0 ? 1 : fd);
        i++;
    }
    *pi = i;
}

int lex_line(const char *s, TokenList *out, char *err, size_t errlen) {
    out->items = NULL;
    out->len = out->cap = 0;
    size_t i = 0;

    while (s[i]) {
        char c = s[i];
        if (is_blank(c)) {
            i++;
            continue;
        }
        if (c == '#') { /* comment: only recognised at the start of a token */
            while (s[i] && s[i] != '\n') i++;
            continue;
        }
        if (c == '\n') {
            push(out, TOK_NEWLINE, NULL, -1);
            i++;
            continue;
        }
        /* A run of digits directly followed by < or > names a file descriptor. */
        if (isdigit((unsigned char)c)) {
            size_t j = i;
            while (isdigit((unsigned char)s[j])) j++;
            if (s[j] == '<' || s[j] == '>') {
                long fd = strtol(s + i, NULL, 10);
                if (j - i > 4 || fd > 1023) {
                    snprintf(err, errlen, "syntax error: file descriptor out of range");
                    goto fail;
                }
                i = j;
                scan_redirect(s, &i, (int)fd, out);
                continue;
            }
        }
        if (c == '<' || c == '>') {
            scan_redirect(s, &i, -1, out);
            continue;
        }
        if (c == '|') {
            int dbl = s[i + 1] == '|';
            push(out, dbl ? TOK_OR : TOK_PIPE, NULL, -1);
            i += dbl ? 2 : 1;
            continue;
        }
        if (c == '&') {
            int dbl = s[i + 1] == '&';
            push(out, dbl ? TOK_AND : TOK_AMP, NULL, -1);
            i += dbl ? 2 : 1;
            continue;
        }
        if (c == ';') {
            push(out, TOK_SEMI, NULL, -1);
            i++;
            continue;
        }
        if (scan_word(s, &i, out, err, errlen) < 0) goto fail;
    }
    return 0;

fail:
    tokens_free(out);
    return -1;
}

void tokens_free(TokenList *list) {
    for (size_t i = 0; i < list->len; i++) free(list->items[i].text);
    free(list->items);
    list->items = NULL;
    list->len = list->cap = 0;
}

const char *token_type_name(TokenType t) {
    switch (t) {
    case TOK_WORD: return "word";
    case TOK_PIPE: return "|";
    case TOK_AMP: return "&";
    case TOK_SEMI: return ";";
    case TOK_NEWLINE: return "newline";
    case TOK_AND: return "&&";
    case TOK_OR: return "||";
    case TOK_REDIR_IN: return "<";
    case TOK_REDIR_OUT: return ">";
    case TOK_REDIR_APPEND: return ">>";
    case TOK_REDIR_DUP: return ">&";
    }
    return "?";
}

int token_is_redirect(TokenType t) {
    return t == TOK_REDIR_IN || t == TOK_REDIR_OUT || t == TOK_REDIR_APPEND ||
           t == TOK_REDIR_DUP;
}

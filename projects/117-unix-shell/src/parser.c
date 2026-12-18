#include "parser.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "util.h"

typedef struct {
    const TokenList *toks;
    size_t pos;
    char *err;
    size_t errlen;
} Parser;

static const Token *peek(const Parser *p) {
    return p->pos < p->toks->len ? &p->toks->items[p->pos] : NULL;
}

static int unexpected(Parser *p) {
    const Token *t = peek(p);
    if (!t)
        snprintf(p->err, p->errlen, "syntax error: unexpected end of input");
    else
        snprintf(p->err, p->errlen, "syntax error near unexpected token `%s'",
                 t->type == TOK_WORD ? t->text : token_type_name(t->type));
    return -1;
}

static void skip_newlines(Parser *p) {
    const Token *t;
    while ((t = peek(p)) && t->type == TOK_NEWLINE) p->pos++;
}

static void push_arg(Command *c, const char *word) {
    c->argv = xrealloc(c->argv, (c->argc + 2) * sizeof *c->argv);
    c->argv[c->argc++] = xstrdup(word);
    c->argv[c->argc] = NULL;
}

static RedirKind redir_kind(TokenType t) {
    switch (t) {
    case TOK_REDIR_IN: return REDIR_IN;
    case TOK_REDIR_APPEND: return REDIR_APPEND;
    case TOK_REDIR_DUP: return REDIR_DUP;
    default: return REDIR_OUT;
    }
}

static int all_digits(const char *s) {
    if (!*s) return 0;
    for (; *s; s++)
        if (!isdigit((unsigned char)*s)) return 0;
    return 1;
}

static int parse_command(Parser *p, Command *c) {
    memset(c, 0, sizeof *c);
    const Token *t;
    while ((t = peek(p))) {
        if (t->type == TOK_WORD) {
            push_arg(c, t->text);
            p->pos++;
        } else if (token_is_redirect(t->type)) {
            p->pos++;
            const Token *target = peek(p);
            if (!target || target->type != TOK_WORD) return unexpected(p);
            if (t->type == TOK_REDIR_DUP && !all_digits(target->text)) {
                snprintf(p->err, p->errlen, "syntax error: `>&' needs a file descriptor, got `%s'",
                         target->text);
                return -1;
            }
            c->redirs = xrealloc(c->redirs, (c->nredirs + 1) * sizeof *c->redirs);
            c->redirs[c->nredirs++] =
                (Redirect){redir_kind(t->type), t->fd, xstrdup(target->text)};
            p->pos++;
        } else {
            break;
        }
    }
    if (c->argc == 0 && c->nredirs == 0) return unexpected(p);
    return 0;
}

static int parse_pipeline(Parser *p, Pipeline *pl) {
    for (;;) {
        pl->cmds = xrealloc(pl->cmds, (pl->ncmds + 1) * sizeof *pl->cmds);
        Command *c = &pl->cmds[pl->ncmds++];
        if (parse_command(p, c) < 0) return -1;
        const Token *t = peek(p);
        if (!t || t->type != TOK_PIPE) return 0;
        p->pos++;
        skip_newlines(p); /* `a |` newline `b` is allowed, as in sh */
    }
}

int parse_tokens(const TokenList *toks, CommandList *out, char *err, size_t errlen) {
    Parser p = {toks, 0, err, errlen};
    RunCondition cond = RUN_ALWAYS;
    out->items = NULL;
    out->len = 0;

    for (;;) {
        skip_newlines(&p);
        if (!peek(&p)) break;

        out->items = xrealloc(out->items, (out->len + 1) * sizeof *out->items);
        Pipeline *pl = &out->items[out->len++];
        memset(pl, 0, sizeof *pl);
        pl->cond = cond;
        if (parse_pipeline(&p, pl) < 0) goto fail;

        const Token *t = peek(&p);
        if (!t) break;
        switch (t->type) {
        case TOK_SEMI:
        case TOK_NEWLINE: cond = RUN_ALWAYS; break;
        case TOK_AMP:
            pl->background = 1;
            cond = RUN_ALWAYS;
            break;
        case TOK_AND: cond = RUN_IF_SUCCESS; break;
        case TOK_OR: cond = RUN_IF_FAILURE; break;
        default: unexpected(&p); goto fail;
        }
        p.pos++;
        if (cond != RUN_ALWAYS) {
            skip_newlines(&p);
            if (!peek(&p)) {
                unexpected(&p);
                goto fail;
            }
        }
    }
    return 0;

fail:
    command_list_free(out);
    return -1;
}

void command_list_free(CommandList *list) {
    for (size_t i = 0; i < list->len; i++) {
        Pipeline *pl = &list->items[i];
        for (size_t j = 0; j < pl->ncmds; j++) {
            Command *c = &pl->cmds[j];
            for (size_t k = 0; k < c->argc; k++) free(c->argv[k]);
            free(c->argv);
            for (size_t k = 0; k < c->nredirs; k++) free(c->redirs[k].target);
            free(c->redirs);
        }
        free(pl->cmds);
    }
    free(list->items);
    list->items = NULL;
    list->len = 0;
}

static const char *redir_op(RedirKind k) {
    switch (k) {
    case REDIR_IN: return "<";
    case REDIR_OUT: return ">";
    case REDIR_APPEND: return ">>";
    case REDIR_DUP: return ">&";
    }
    return "?";
}

char *pipeline_to_string(const Pipeline *p) {
    StrBuf sb;
    sb_init(&sb);
    for (size_t i = 0; i < p->ncmds; i++) {
        const Command *c = &p->cmds[i];
        if (i) sb_puts(&sb, " | ");
        for (size_t j = 0; j < c->argc; j++) {
            if (j) sb_putc(&sb, ' ');
            sb_puts(&sb, c->argv[j]);
        }
        for (size_t j = 0; j < c->nredirs; j++) {
            const Redirect *r = &c->redirs[j];
            int default_fd = r->kind == REDIR_IN ? 0 : 1;
            if (sb.len && sb.data[sb.len - 1] != ' ') sb_putc(&sb, ' ');
            if (r->fd != default_fd) {
                char num[16];
                snprintf(num, sizeof num, "%d", r->fd);
                sb_puts(&sb, num);
            }
            sb_puts(&sb, redir_op(r->kind));
            sb_puts(&sb, r->target);
        }
    }
    if (p->background) sb_puts(&sb, " &");
    return sb_finish(&sb);
}

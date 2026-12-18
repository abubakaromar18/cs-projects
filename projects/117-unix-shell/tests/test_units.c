/*
 * Unit tests for the lexer, word expansion and parser.
 * No framework: each CHECK records a failure and the run exits non-zero.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "expand.h"
#include "lexer.h"
#include "parser.h"

static int failures, checks;

#define CHECK(cond)                                                          \
    do {                                                                     \
        checks++;                                                            \
        if (!(cond)) {                                                       \
            failures++;                                                      \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                    \
    } while (0)

#define CHECK_STR(a, b)                                                      \
    do {                                                                     \
        checks++;                                                            \
        const char *a_ = (a), *b_ = (b);                                     \
        if (!a_ || !b_ || strcmp(a_, b_)) {                                  \
            failures++;                                                      \
            fprintf(stderr, "%s:%d: expected \"%s\", got \"%s\"\n", __FILE__, __LINE__, \
                    b_ ? b_ : "(null)", a_ ? a_ : "(null)");                 \
        }                                                                    \
    } while (0)

/* ---- lexer ------------------------------------------------------------- */

static void test_lex_words_and_operators(void) {
    char err[128];
    TokenList t;
    CHECK(lex_line("ls -l | wc -l && echo ok || echo no; sleep 1 &", &t, err, sizeof err) == 0);
    TokenType want[] = {TOK_WORD, TOK_WORD, TOK_PIPE, TOK_WORD, TOK_WORD, TOK_AND, TOK_WORD,
                        TOK_WORD, TOK_OR,   TOK_WORD, TOK_WORD, TOK_SEMI, TOK_WORD, TOK_WORD,
                        TOK_AMP};
    CHECK(t.len == sizeof want / sizeof *want);
    for (size_t i = 0; i < t.len && i < sizeof want / sizeof *want; i++) CHECK(t.items[i].type == want[i]);
    CHECK_STR(t.items[0].text, "ls");
    CHECK_STR(t.items[4].text, "-l");
    tokens_free(&t);
}

static void test_lex_operators_need_no_spaces(void) {
    char err[128];
    TokenList t;
    CHECK(lex_line("a|b>c", &t, err, sizeof err) == 0);
    CHECK(t.len == 5);
    CHECK(t.items[1].type == TOK_PIPE);
    CHECK(t.items[3].type == TOK_REDIR_OUT);
    CHECK_STR(t.items[4].text, "c");
    tokens_free(&t);
}

static void test_lex_redirections(void) {
    char err[128];
    TokenList t;
    CHECK(lex_line("cmd <in >out 2>>log 2>&1 10>x", &t, err, sizeof err) == 0);
    CHECK(t.len == 11);
    CHECK(t.items[1].type == TOK_REDIR_IN && t.items[1].fd == 0);
    CHECK(t.items[3].type == TOK_REDIR_OUT && t.items[3].fd == 1);
    CHECK(t.items[5].type == TOK_REDIR_APPEND && t.items[5].fd == 2);
    CHECK(t.items[7].type == TOK_REDIR_DUP && t.items[7].fd == 2);
    CHECK_STR(t.items[8].text, "1");
    CHECK(t.items[9].type == TOK_REDIR_OUT && t.items[9].fd == 10);
    tokens_free(&t);

    /* A number that is not directly followed by < or > is an ordinary word. */
    CHECK(lex_line("echo 2 > f", &t, err, sizeof err) == 0);
    CHECK(t.len == 4);
    CHECK_STR(t.items[1].text, "2");
    CHECK(t.items[2].type == TOK_REDIR_OUT && t.items[2].fd == 1);
    tokens_free(&t);
}

static void test_lex_quotes_keep_raw_text(void) {
    char err[128];
    TokenList t;
    CHECK(lex_line("echo 'a | b' \"c ; $d\" e\\ f", &t, err, sizeof err) == 0);
    CHECK(t.len == 4);
    CHECK_STR(t.items[1].text, "'a | b'");
    CHECK_STR(t.items[2].text, "\"c ; $d\"");
    CHECK_STR(t.items[3].text, "e\\ f");
    tokens_free(&t);
}

static void test_lex_comments_and_newlines(void) {
    char err[128];
    TokenList t;
    CHECK(lex_line("echo a#b # comment | x\necho c", &t, err, sizeof err) == 0);
    CHECK(t.len == 5);
    CHECK_STR(t.items[1].text, "a#b");
    CHECK(t.items[2].type == TOK_NEWLINE);
    tokens_free(&t);
}

static void test_lex_errors(void) {
    char err[128];
    TokenList t;
    CHECK(lex_line("echo 'oops", &t, err, sizeof err) < 0);
    CHECK(strstr(err, "single quote") != NULL);
    CHECK(lex_line("echo \"oops", &t, err, sizeof err) < 0);
    CHECK(strstr(err, "double quote") != NULL);
}

/* ---- expansion --------------------------------------------------------- */

static char *expand(const char *raw, int status) {
    char err[128];
    char *out = NULL;
    int r = expand_word(raw, status, &out, err, sizeof err);
    if (r < 0) return strdup("<error>");
    if (r == 0) return strdup("<none>");
    return out;
}

static void check_expand(const char *raw, int status, const char *want, int line) {
    char *got = expand(raw, status);
    checks++;
    if (strcmp(got, want)) {
        failures++;
        fprintf(stderr, "%s:%d: expand(%s) = \"%s\", want \"%s\"\n", __FILE__, line, raw, got, want);
    }
    free(got);
}
#define EXPECT_EXPAND(raw, status, want) check_expand(raw, status, want, __LINE__)

static void test_expand(void) {
    setenv("HOME", "/home/test", 1);
    setenv("NAME", "world", 1);
    setenv("SPACED", "a  b", 1);
    unsetenv("UNSET_VAR");

    EXPECT_EXPAND("plain", 0, "plain");
    EXPECT_EXPAND("$NAME", 0, "world");
    EXPECT_EXPAND("hi-$NAME!", 0, "hi-world!");
    EXPECT_EXPAND("${NAME}s", 0, "worlds");
    EXPECT_EXPAND("$NAMEs", 0, "<none>"); /* variable NAMEs is unset */
    EXPECT_EXPAND("$?", 42, "42");
    EXPECT_EXPAND("${?}", 7, "7");
    EXPECT_EXPAND("'$NAME'", 0, "$NAME");
    EXPECT_EXPAND("\"$NAME\"", 0, "world");
    EXPECT_EXPAND("\"$SPACED\"", 0, "a  b");
    EXPECT_EXPAND("\"a\\\"b\\$c\\n\"", 0, "a\"b$c\\n");
    EXPECT_EXPAND("a\\ b", 0, "a b");
    EXPECT_EXPAND("~", 0, "/home/test");
    EXPECT_EXPAND("~/src", 0, "/home/test/src");
    EXPECT_EXPAND("a~", 0, "a~");
    EXPECT_EXPAND("'~'", 0, "~");
    EXPECT_EXPAND("$", 0, "$");
    EXPECT_EXPAND("cost$5", 0, "cost$5");
    EXPECT_EXPAND("$UNSET_VAR", 0, "<none>"); /* vanishes entirely */
    EXPECT_EXPAND("\"$UNSET_VAR\"", 0, "");   /* quoted: empty argument */
    EXPECT_EXPAND("''", 0, "");
    EXPECT_EXPAND("${NAME", 0, "<error>");
    EXPECT_EXPAND("${1bad}", 0, "<error>");

    char *pid = expand("$$", 0);
    CHECK(atoi(pid) > 0);
    free(pid);
}

/* ---- parser ------------------------------------------------------------ */

static int parse(const char *src, CommandList *out, char *err, size_t errlen) {
    TokenList t;
    if (lex_line(src, &t, err, errlen) < 0) return -1;
    int r = parse_tokens(&t, out, err, errlen);
    tokens_free(&t);
    return r;
}

static void test_parse_pipeline(void) {
    char err[128];
    CommandList cl;
    CHECK(parse("cat < in | sort -r | uniq -c > out", &cl, err, sizeof err) == 0);
    CHECK(cl.len == 1);
    Pipeline *p = &cl.items[0];
    CHECK(p->ncmds == 3);
    CHECK(p->cmds[0].argc == 1 && p->cmds[0].nredirs == 1);
    CHECK(p->cmds[0].redirs[0].kind == REDIR_IN);
    CHECK_STR(p->cmds[0].redirs[0].target, "in");
    CHECK(p->cmds[1].argc == 2);
    CHECK_STR(p->cmds[1].argv[1], "-r");
    CHECK(p->cmds[1].argv[2] == NULL);
    CHECK(p->cmds[2].redirs[0].kind == REDIR_OUT);
    CHECK(!p->background);

    char *s = pipeline_to_string(p);
    CHECK_STR(s, "cat <in | sort -r | uniq -c >out");
    free(s);
    command_list_free(&cl);
}

static void test_parse_list_conditions(void) {
    char err[128];
    CommandList cl;
    CHECK(parse("a && b || c; d & e", &cl, err, sizeof err) == 0);
    CHECK(cl.len == 5);
    CHECK(cl.items[0].cond == RUN_ALWAYS);
    CHECK(cl.items[1].cond == RUN_IF_SUCCESS);
    CHECK(cl.items[2].cond == RUN_IF_FAILURE);
    CHECK(cl.items[3].cond == RUN_ALWAYS);
    CHECK(cl.items[3].background);
    CHECK(cl.items[4].cond == RUN_ALWAYS && !cl.items[4].background);
    command_list_free(&cl);
}

static void test_parse_newlines_and_trailing_separators(void) {
    char err[128];
    CommandList cl;
    CHECK(parse("\n\necho a;\necho b &&\n echo c |\n wc\n", &cl, err, sizeof err) == 0);
    CHECK(cl.len == 3);
    CHECK(cl.items[2].cond == RUN_IF_SUCCESS && cl.items[2].ncmds == 2);
    command_list_free(&cl);

    CHECK(parse("", &cl, err, sizeof err) == 0 && cl.len == 0);
    command_list_free(&cl);
    CHECK(parse("   # only a comment", &cl, err, sizeof err) == 0 && cl.len == 0);
    command_list_free(&cl);
}

static void test_parse_redirect_only_command(void) {
    char err[128];
    CommandList cl;
    CHECK(parse("> empty.txt", &cl, err, sizeof err) == 0);
    CHECK(cl.len == 1 && cl.items[0].cmds[0].argc == 0 && cl.items[0].cmds[0].nredirs == 1);
    command_list_free(&cl);
}

static void expect_syntax_error(const char *src, const char *fragment, int line) {
    char err[128] = "";
    CommandList cl;
    checks++;
    if (parse(src, &cl, err, sizeof err) == 0) {
        failures++;
        fprintf(stderr, "%s:%d: expected syntax error for \"%s\"\n", __FILE__, line, src);
        command_list_free(&cl);
    } else if (!strstr(err, fragment)) {
        failures++;
        fprintf(stderr, "%s:%d: error \"%s\" lacks \"%s\"\n", __FILE__, line, err, fragment);
    }
}
#define EXPECT_SYNTAX_ERROR(src, frag) expect_syntax_error(src, frag, __LINE__)

static void test_parse_errors(void) {
    EXPECT_SYNTAX_ERROR("| ls", "`|'");
    EXPECT_SYNTAX_ERROR("ls |", "end of input");
    EXPECT_SYNTAX_ERROR("ls && ", "end of input");
    EXPECT_SYNTAX_ERROR("ls ;; ls", "`;'");
    EXPECT_SYNTAX_ERROR("ls >", "end of input");
    EXPECT_SYNTAX_ERROR("ls > | wc", "`|'");
    EXPECT_SYNTAX_ERROR("ls 2>&x", "file descriptor");
    EXPECT_SYNTAX_ERROR("a & & b", "`&'");
}

int main(void) {
    test_lex_words_and_operators();
    test_lex_operators_need_no_spaces();
    test_lex_redirections();
    test_lex_quotes_keep_raw_text();
    test_lex_comments_and_newlines();
    test_lex_errors();
    test_expand();
    test_parse_pipeline();
    test_parse_list_conditions();
    test_parse_newlines_and_trailing_separators();
    test_parse_redirect_only_command();
    test_parse_errors();

    printf("unit tests: %d checks, %d failed\n", checks, failures);
    return failures ? 1 : 0;
}

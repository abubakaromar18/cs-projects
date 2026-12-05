/*
 * test_unit.c - unit tests for the glob matcher, option parser, size
 * formatter, and the scan/prune/render pipeline on a real temporary tree.
 *
 * Each CHECK records a failure and continues, so one run reports every
 * broken case.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "options.h"
#include "pattern.h"
#include "tree.h"

static int checks, failures;

#define CHECK(cond) do {                                                   \
        checks++;                                                          \
        if (!(cond)) {                                                     \
            failures++;                                                    \
            fprintf(stderr, "%s:%d: FAIL: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                  \
    } while (0)

#define CHECK_STR(got, want) do {                                          \
        const char *g_ = (got), *w_ = (want);                              \
        checks++;                                                          \
        if (strcmp(g_, w_) != 0) {                                         \
            failures++;                                                    \
            fprintf(stderr, "%s:%d: FAIL: %s\n--- want ---\n%s--- got ---\n%s\n", \
                    __FILE__, __LINE__, #got, w_, g_);                     \
        }                                                                  \
    } while (0)

/* ---------- glob matcher ---------- */

static void test_glob(void) {
    CHECK(glob_match("*.c", "main.c"));
    CHECK(!glob_match("*.c", "main.h"));
    CHECK(glob_match("*", ""));
    CHECK(glob_match("a*b*c", "aXXbYYc"));
    CHECK(glob_match("a*b*c", "abc"));
    CHECK(!glob_match("a*b*c", "acb"));
    CHECK(glob_match("?at", "cat"));
    CHECK(!glob_match("?at", "at"));
    CHECK(glob_match("[ch]at", "hat"));
    CHECK(!glob_match("[ch]at", "bat"));
    CHECK(glob_match("[a-c]*", "beta"));
    CHECK(!glob_match("[!a-c]*", "beta"));
    CHECK(glob_match("[^a-c]*", "delta"));
    CHECK(glob_match("[]]", "]"));
    CHECK(glob_match("\\*", "*"));
    CHECK(!glob_match("\\*", "x"));
    CHECK(glob_match("[abc", "[abc"));          /* unterminated class is literal */
    CHECK(glob_match("**.md", "README.md"));
    /* Backtracking case: the first '*' must not be greedy. */
    CHECK(glob_match("*aab", "aaaab"));
    CHECK(glob_match("*a*a*a*a*b", "aaaaaaaaaaaaaaaaaaaab"));
    CHECK(!glob_match("*a*a*a*a*b", "aaaaaaaaaaaaaaaaaaaaa"));

    CHECK(pattern_list_match("*.c|*.h", "x.h"));
    CHECK(pattern_list_match("*.c|*.h|Makefile", "Makefile"));
    CHECK(!pattern_list_match("*.c|*.h", "x.o"));
    CHECK(!pattern_list_match(NULL, "x"));
    CHECK(!pattern_list_match("||", "x"));     /* empty alternatives never match */
}

/* ---------- option parsing ---------- */

static parse_result parse(tree_options *o, int argc, char **argv) {
    FILE *devnull = fopen("/dev/null", "w");
    parse_result r = options_parse(argc, argv, o, devnull ? devnull : stderr);
    if (devnull)
        fclose(devnull);
    return r;
}

static void test_options(void) {
    tree_options o;

    char *a1[] = {"tree"};
    CHECK(parse(&o, 1, a1) == PARSE_OK);
    CHECK(o.nroots == 1 && strcmp(o.roots[0], ".") == 0);
    CHECK(o.max_depth == -1 && !o.show_hidden && o.sizes == SIZE_NONE);
    options_free(&o);

    char *a2[] = {"tree", "-adL2", "-P", "*.c", "-I*.o", "src", "lib"};
    CHECK(parse(&o, 7, a2) == PARSE_OK);
    CHECK(o.show_hidden && o.dirs_only && o.max_depth == 2);
    CHECK(o.include && strcmp(o.include, "*.c") == 0);
    CHECK(o.exclude && strcmp(o.exclude, "*.o") == 0);
    CHECK(o.nroots == 2 && strcmp(o.roots[1], "lib") == 0);
    options_free(&o);

    char *a3[] = {"tree", "--dirsfirst", "--noreport", "--ascii", "--prune", "-H", "--", "-weird"};
    CHECK(parse(&o, 8, a3) == PARSE_OK);
    CHECK(o.dirs_first && o.no_report && o.ascii && o.prune && o.sizes == SIZE_HUMAN);
    CHECK(o.nroots == 1 && strcmp(o.roots[0], "-weird") == 0);
    options_free(&o);

    char *a4[] = {"tree", "-L", "0"};
    CHECK(parse(&o, 3, a4) == PARSE_ERROR);
    options_free(&o);

    char *a5[] = {"tree", "-L"};
    CHECK(parse(&o, 2, a5) == PARSE_ERROR);
    options_free(&o);

    char *a6[] = {"tree", "-z"};
    CHECK(parse(&o, 2, a6) == PARSE_ERROR);
    options_free(&o);

    char *a7[] = {"tree", "--help"};
    CHECK(parse(&o, 2, a7) == PARSE_HELP);
    options_free(&o);

    char *a8[] = {"tree", "-L", "3x"};
    CHECK(parse(&o, 3, a8) == PARSE_ERROR);
    options_free(&o);
}

/* ---------- size formatting ---------- */

static void test_human_size(void) {
    char b[32];
    format_human_size(0, b, sizeof b);            CHECK_STR(b, "0");
    format_human_size(1023, b, sizeof b);         CHECK_STR(b, "1023");
    format_human_size(1024, b, sizeof b);         CHECK_STR(b, "1.0K");
    format_human_size(4096, b, sizeof b);         CHECK_STR(b, "4.0K");
    format_human_size(1536, b, sizeof b);         CHECK_STR(b, "1.5K");
    format_human_size(12 * 1024, b, sizeof b);    CHECK_STR(b, "12K");
    format_human_size(5L * 1024 * 1024, b, sizeof b); CHECK_STR(b, "5.0M");
    format_human_size((off_t)3 << 30, b, sizeof b);   CHECK_STR(b, "3.0G");
}

/* ---------- end-to-end on a temporary directory ---------- */

static char root[256];

static void mk(const char *rel) {
    char p[512];
    snprintf(p, sizeof p, "%s/%s", root, rel);
    size_t n = strlen(p);
    if (p[n - 1] == '/') {
        p[n - 1] = '\0';
        mkdir(p, 0755);
    } else {
        FILE *f = fopen(p, "w");
        if (f) {
            fputs("hello\n", f);   /* 6 bytes */
            fclose(f);
        }
    }
}

/* Build:
 *   root/
 *     .hidden
 *     README.md
 *     build/            (empty)
 *     docs/guide.md
 *     src/main.c  src/util.c  src/util.h  src/lib/inner.c
 *     link -> src       (symlink to a directory: shown, not followed)
 */
static void build_fixture(void) {
    snprintf(root, sizeof root, "%s/tree-test-XXXXXX", getenv("TMPDIR") ? getenv("TMPDIR") : "/tmp");
    if (!mkdtemp(root)) {
        perror("mkdtemp");
        exit(2);
    }
    mk(".hidden");
    mk("README.md");
    mk("build/");
    mk("docs/");
    mk("docs/guide.md");
    mk("src/");
    mk("src/main.c");
    mk("src/util.c");
    mk("src/util.h");
    mk("src/lib/");
    mk("src/lib/inner.c");
    char lp[512];
    snprintf(lp, sizeof lp, "%s/link", root);
    if (symlink("src", lp) != 0)
        perror("symlink");
}

static void cleanup_fixture(void) {
    char cmd[600];
    snprintf(cmd, sizeof cmd, "rm -rf '%s'", root);
    if (system(cmd) != 0)
        fprintf(stderr, "warning: could not remove %s\n", root);
}

/* Run the whole pipeline with argv-style flags and return the output with
 * the root path replaced by "ROOT" so expectations are stable. */
static char *run(int nflags, char **flags) {
    char *argv[16];
    int argc = 0;
    argv[argc++] = "tree";
    for (int i = 0; i < nflags; i++)
        argv[argc++] = flags[i];
    argv[argc++] = root;

    tree_options o;
    if (parse(&o, argc, argv) != PARSE_OK)
        return strdup("PARSE ERROR");

    char *buf = NULL;
    size_t len = 0;
    FILE *out = open_memstream(&buf, &len);
    FILE *devnull = fopen("/dev/null", "w");
    tree_run(&o, out, devnull);
    fclose(devnull);
    fclose(out);
    options_free(&o);

    /* Replace every occurrence of the temp path with ROOT. */
    size_t rl = strlen(root);
    char *res = malloc(len + 1);
    size_t w = 0;
    for (size_t i = 0; i < len;) {
        if (strncmp(buf + i, root, rl) == 0) {
            memcpy(res + w, "ROOT", 4);
            w += 4;
            i += rl;
        } else {
            res[w++] = buf[i++];
        }
    }
    res[w] = '\0';
    free(buf);
    return res;
}

#define RUN_CHECK(want, ...) do {                                          \
        char *flags_[] = {__VA_ARGS__};                                    \
        char *got_ = run((int)(sizeof flags_ / sizeof *flags_) - 1, flags_); \
        CHECK_STR(got_, want);                                             \
        free(got_);                                                        \
    } while (0)

static void test_render(void) {
    /* Default: sorted bytewise, hidden files skipped, symlink not followed. */
    RUN_CHECK(
        "ROOT\n"
        "|-- README.md\n"
        "|-- build\n"
        "|-- docs\n"
        "|   `-- guide.md\n"
        "|-- link -> src\n"
        "`-- src\n"
        "    |-- lib\n"
        "    |   `-- inner.c\n"
        "    |-- main.c\n"
        "    |-- util.c\n"
        "    `-- util.h\n"
        "\n5 directories, 6 files\n",
        "--ascii", NULL);

    /* UTF-8 box drawing. */
    RUN_CHECK(
        "ROOT\n"
        "├── README.md\n"
        "├── build\n"
        "├── docs\n"
        "├── link -> src\n"
        "└── src\n"
        "\n4 directories, 1 file\n",
        "-L", "1", NULL);

    /* -a shows dotfiles; -L2 stops above src/lib/inner.c. */
    RUN_CHECK(
        "ROOT\n"
        "|-- .hidden\n"
        "|-- README.md\n"
        "|-- build\n"
        "|-- docs\n"
        "|   `-- guide.md\n"
        "|-- link -> src\n"
        "`-- src\n"
        "    |-- lib\n"
        "    |-- main.c\n"
        "    |-- util.c\n"
        "    `-- util.h\n"
        "\n5 directories, 6 files\n",
        "--ascii", "-a", "-L2", NULL);

    /* -d: directories only, summary has no file count. */
    RUN_CHECK(
        "ROOT\n"
        "|-- build\n"
        "|-- docs\n"
        "|-- link -> src\n"
        "`-- src\n"
        "    `-- lib\n"
        "\n5 directories\n",
        "--ascii", "-d", NULL);

    /* --dirsfirst */
    RUN_CHECK(
        "ROOT\n"
        "|-- build\n"
        "|-- docs\n"
        "|-- link -> src\n"
        "|-- src\n"
        "`-- README.md\n",
        "--ascii", "--dirsfirst", "-L1", "--noreport", NULL);

    /* -P filters files only; --prune then removes now-empty dirs. */
    RUN_CHECK(
        "ROOT\n"
        "|-- build\n"
        "|-- docs\n"
        "|-- link -> src\n"
        "`-- src\n"
        "    |-- lib\n"
        "    |   `-- inner.c\n"
        "    `-- main.c\n"
        "\n5 directories, 2 files\n",
        "--ascii", "-P", "*.c|*.txt", "-I", "util*", NULL);
    RUN_CHECK(
        "ROOT\n"
        "|-- link -> src\n"
        "`-- src\n"
        "    |-- lib\n"
        "    |   `-- inner.c\n"
        "    `-- main.c\n"
        "\n3 directories, 2 files\n",
        "--ascii", "--prune", "-P", "*.c", "-I", "util*", NULL);

    /* -I applies to directories too. */
    RUN_CHECK(
        "ROOT\n"
        "|-- README.md\n"
        "|-- build\n"
        "`-- link -> src\n"
        "\n2 directories, 1 file\n",
        "--ascii", "-I", "src|docs", NULL);

    /* -f full paths and -s sizes. */
    RUN_CHECK(
        "ROOT\n"
        "`-- ROOT/docs\n"
        "    `-- ROOT/docs/guide.md\n",
        "--ascii", "-f", "-I", "src|build|link|README*", "--noreport", NULL);
    RUN_CHECK(
        "ROOT\n"
        "`-- [          6]  README.md\n",
        "--ascii", "-s", "-P", "README*", "-I", "src|build|docs|link", "--noreport", NULL);
}

static void test_missing_root(void) {
    tree_options o;
    char *argv[] = {"tree", "/definitely/not/here"};
    parse(&o, 2, argv);
    char *buf = NULL;
    size_t len = 0;
    FILE *out = open_memstream(&buf, &len);
    FILE *devnull = fopen("/dev/null", "w");
    int status = tree_run(&o, out, devnull);
    fclose(devnull);
    fclose(out);
    CHECK(status == 1);
    CHECK_STR(buf, "/definitely/not/here  [error opening dir]\n\n0 directories, 0 files\n");
    free(buf);
    options_free(&o);
}

int main(void) {
    test_glob();
    test_options();
    test_human_size();
    build_fixture();
    test_render();
    test_missing_root();
    cleanup_fixture();

    printf("%d checks, %d failures\n", checks, failures);
    return failures ? 1 : 0;
}

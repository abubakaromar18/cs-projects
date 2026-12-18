/* test_units.c — unit tests for the pure modules (parser, paths, MIME, ...). */
#include "http.h"
#include "listing.h"
#include "mime.h"
#include "path.h"
#include "strbuf.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int g_run = 0, g_failed = 0;

#define CHECK(cond)                                                            \
    do {                                                                       \
        g_run++;                                                               \
        if (!(cond)) {                                                         \
            g_failed++;                                                        \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                      \
    } while (0)
#define CHECK_INT(a, b) CHECK((long long)(a) == (long long)(b))
#define CHECK_STR(a, b) CHECK((a) != NULL && strcmp((a), (b)) == 0)

static int parse(const char *raw, http_request *req, size_t *consumed)
{
    *consumed = 0;
    return http_parse_request(raw, strlen(raw), req, consumed);
}

/* ------------------------------------------------------------- parser -- */

static void test_parse_simple(void)
{
    http_request r;
    size_t used;
    const char *raw = "GET /index.html?x=1 HTTP/1.1\r\nHost: localhost\r\n"
                      "User-Agent:   test/1.0  \r\n\r\n";
    CHECK_INT(parse(raw, &r, &used), HTTP_PARSE_OK);
    CHECK_INT(used, strlen(raw));
    CHECK_STR(r.method, "GET");
    CHECK_STR(r.target, "/index.html?x=1");
    CHECK_INT(r.version_minor, 1);
    CHECK_INT(r.nheaders, 2);
    CHECK_STR(http_get_header(&r, "host"), "localhost");
    CHECK_STR(http_get_header(&r, "USER-AGENT"), "test/1.0");   /* OWS trimmed */
    CHECK(http_get_header(&r, "Accept") == NULL);
}

static void test_parse_incomplete(void)
{
    http_request r;
    size_t used;
    CHECK_INT(parse("", &r, &used), HTTP_PARSE_INCOMPLETE);
    CHECK_INT(parse("GET / HTTP/1.1\r\nHost: a\r\n", &r, &used), HTTP_PARSE_INCOMPLETE);
    CHECK_INT(parse("GET / HTTP/1.1\r\nHost: a\r\n\r", &r, &used), HTTP_PARSE_INCOMPLETE);
}

static void test_parse_pipelined(void)
{
    http_request r;
    size_t used;
    const char *one = "GET /a HTTP/1.1\r\nHost: x\r\n\r\n";
    const char *raw = "GET /a HTTP/1.1\r\nHost: x\r\n\r\nGET /b HTTP/1.1\r\nHost: x\r\n\r\n";
    CHECK_INT(parse(raw, &r, &used), HTTP_PARSE_OK);
    CHECK_INT(used, strlen(one));
    CHECK_STR(r.target, "/a");
    CHECK_INT(http_parse_request(raw + used, strlen(raw) - used, &r, &used), HTTP_PARSE_OK);
    CHECK_STR(r.target, "/b");
}

static void test_parse_body(void)
{
    http_request r;
    size_t used;
    const char *raw = "POST /f HTTP/1.1\r\nHost: x\r\nContent-Length: 5\r\n\r\nhello";
    CHECK_INT(parse(raw, &r, &used), HTTP_PARSE_OK);
    CHECK_INT(r.content_length, 5);
    CHECK_INT(used, strlen(raw));
    CHECK_INT(parse("POST /f HTTP/1.1\r\nHost: x\r\nContent-Length: 5\r\n\r\nhel", &r, &used),
              HTTP_PARSE_INCOMPLETE);
    CHECK_INT(parse("POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 1x\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse("POST / HTTP/1.1\r\nHost: x\r\nContent-Length: -1\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse("POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 99999\r\n\r\n", &r, &used),
              413);
    CHECK_INT(parse("POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 1\r\n"
                    "Content-Length: 2\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse("POST / HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n", &r, &used),
              501);
}

static void test_parse_errors(void)
{
    http_request r;
    size_t used;
    CHECK_INT(parse("GET / HTTP/1.1\r\n\r\n", &r, &used), 400);                   /* no Host */
    CHECK_INT(parse("GET / HTTP/1.0\r\n\r\n", &r, &used), HTTP_PARSE_OK);         /* 1.0 ok  */
    CHECK_INT(parse("GET / HTTP/1.1\r\nHost: a\r\nHost: b\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse("GET / HTTP/2.0\r\nHost: a\r\n\r\n", &r, &used), 505);
    CHECK_INT(parse("GET / FTP/1.0\r\nHost: a\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse("GET /\r\nHost: a\r\n\r\n", &r, &used), 400);                  /* HTTP/0.9 */
    CHECK_INT(parse("G(T / HTTP/1.1\r\nHost: a\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse(" GET / HTTP/1.1\r\nHost: a\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse("GET  / HTTP/1.1\r\nHost: a\r\n\r\n", &r, &used), 400);       /* empty target */
    CHECK_INT(parse("GET / HTTP/1.1\r\nHost : a\r\n\r\n", &r, &used), 400);       /* smuggling */
    CHECK_INT(parse("GET / HTTP/1.1\r\nHost: a\r\n folded\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse("GET / HTTP/1.1\r\nHost: a\r\nNoColon\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse("GET / HTTP/1.1\r\nHost: a\r\nX: a\x01b\r\n\r\n", &r, &used), 400);
    CHECK_INT(parse("VERYLONGMETHODNAME / HTTP/1.1\r\nHost: a\r\n\r\n", &r, &used), 501);
}

static void test_parse_limits(void)
{
    http_request r;
    size_t used;

    /* Head that never terminates within HTTP_MAX_HEAD bytes. */
    char *big = malloc(HTTP_MAX_HEAD + 1);
    memset(big, 'a', HTTP_MAX_HEAD);
    big[HTTP_MAX_HEAD] = '\0';
    CHECK_INT(http_parse_request(big, HTTP_MAX_HEAD, &r, &used), 431);
    free(big);

    /* Too many header fields. */
    strbuf sb;
    sb_init(&sb);
    sb_puts(&sb, "GET / HTTP/1.1\r\nHost: a\r\n");
    for (int i = 0; i < HTTP_MAX_HEADERS; i++)
        sb_printf(&sb, "X-%d: v\r\n", i);
    sb_puts(&sb, "\r\n");
    CHECK_INT(parse(sb.data, &r, &used), 431);
    sb_free(&sb);

    /* Overlong target. */
    sb_init(&sb);
    sb_puts(&sb, "GET /");
    for (int i = 0; i < HTTP_MAX_TARGET; i++)
        sb_puts(&sb, "x");
    sb_puts(&sb, " HTTP/1.1\r\nHost: a\r\n\r\n");
    CHECK_INT(parse(sb.data, &r, &used), 414);
    sb_free(&sb);
}

static void test_keep_alive(void)
{
    http_request r;
    size_t used;
    parse("GET / HTTP/1.1\r\nHost: a\r\n\r\n", &r, &used);
    CHECK(http_wants_keep_alive(&r));
    parse("GET / HTTP/1.1\r\nHost: a\r\nConnection: Upgrade, CLOSE\r\n\r\n", &r, &used);
    CHECK(!http_wants_keep_alive(&r));
    parse("GET / HTTP/1.0\r\n\r\n", &r, &used);
    CHECK(!http_wants_keep_alive(&r));
    parse("GET / HTTP/1.0\r\nConnection: keep-alive\r\n\r\n", &r, &used);
    CHECK(http_wants_keep_alive(&r));
    CHECK(http_header_has_token(" a , b ,c", "b"));
    CHECK(!http_header_has_token("closed", "close"));
}

/* ------------------------------------------------------ dates & heads -- */

static void test_dates(void)
{
    char buf[64];
    CHECK(http_format_date(784111777, buf, sizeof buf) > 0);
    CHECK_STR(buf, "Sun, 06 Nov 1994 08:49:37 GMT");
    time_t t = 0;
    CHECK_INT(http_parse_date("Sun, 06 Nov 1994 08:49:37 GMT", &t), 0);
    CHECK_INT(t, 784111777);
    CHECK_INT(http_parse_date("yesterday", &t), -1);
    CHECK_INT(http_parse_date("Sun, 06 Nov 1994 08:49:37 GMT trailing", &t), -1);
}

static void test_format_head(void)
{
    char out[512];
    int n = http_format_head(out, sizeof out, 404, "text/plain", 12, 1,
                             "X-Test: yes\r\n", 784111777);
    CHECK(n > 0);
    CHECK_STR(out, "HTTP/1.1 404 Not Found\r\n"
                   "Date: Sun, 06 Nov 1994 08:49:37 GMT\r\n"
                   "Server: " HTTP_SERVER_NAME "\r\n"
                   "Content-Type: text/plain\r\n"
                   "Content-Length: 12\r\n"
                   "Connection: keep-alive\r\n"
                   "X-Test: yes\r\n\r\n");
    n = http_format_head(out, sizeof out, 304, NULL, -1, 0, NULL, 0);
    CHECK(n > 0 && strstr(out, "Content-Length") == NULL && strstr(out, "Connection: close"));
    CHECK_INT(http_format_head(out, 20, 200, NULL, 0, 1, NULL, 0), -1);
    CHECK_STR(http_status_text(505), "HTTP Version Not Supported");
}

/* --------------------------------------------------------------- MIME -- */

static void test_mime(void)
{
    CHECK_STR(mime_type_for("/a/index.html"), "text/html; charset=utf-8");
    CHECK_STR(mime_type_for("PHOTO.JPG"), "image/jpeg");
    CHECK_STR(mime_type_for("app.min.js"), "text/javascript; charset=utf-8");
    CHECK_STR(mime_type_for("x.wasm"), "application/wasm");
    CHECK_STR(mime_type_for("Makefile"), "application/octet-stream");
    CHECK_STR(mime_type_for(".bashrc"), "application/octet-stream");
    CHECK_STR(mime_type_for("dir.d/file"), "application/octet-stream");
    CHECK_STR(mime_type_for("trailing."), "application/octet-stream");
}

/* -------------------------------------------------------------- paths -- */

static void test_url_decode(void)
{
    char out[64];
    CHECK_INT(url_decode("a%20b%2Fc", 9, out, sizeof out), 5);
    CHECK_STR(out, "a b/c");
    CHECK_INT(url_decode("a+b", 3, out, sizeof out), 3);
    CHECK_STR(out, "a+b");
    CHECK_INT(url_decode("%4", 2, out, sizeof out), -1);
    CHECK_INT(url_decode("%zz", 3, out, sizeof out), -1);
    CHECK_INT(url_decode("%00", 3, out, sizeof out), -1);
    CHECK_INT(url_decode("abcdef", 6, out, 4), -1);
}

static void test_resolve(void)
{
    char out[256], url[256];
    CHECK_INT(http_resolve_path("/srv", "/", out, sizeof out, url, sizeof url), PATH_OK);
    CHECK_STR(out, "/srv");
    CHECK_STR(url, "/");
    CHECK_INT(http_resolve_path("/srv", "/docs/a%20b.txt?q=1#frag", out, sizeof out, url,
                                sizeof url), PATH_OK);
    CHECK_STR(out, "/srv/docs/a b.txt");
    CHECK_STR(url, "/docs/a b.txt");
    CHECK_INT(http_resolve_path("/srv", "/a/./b//c/../d/", out, sizeof out, url, sizeof url),
              PATH_OK);
    CHECK_STR(out, "/srv/a/b/d");
    CHECK_STR(url, "/a/./b//c/../d/");
    CHECK_INT(http_resolve_path("/srv", "/a/..", out, sizeof out, NULL, 0), PATH_OK);
    CHECK_STR(out, "/srv");

    /* Traversal, plain and encoded. */
    CHECK_INT(http_resolve_path("/srv", "/../etc/passwd", out, sizeof out, NULL, 0),
              PATH_FORBIDDEN);
    CHECK_INT(http_resolve_path("/srv", "/a/../../etc", out, sizeof out, NULL, 0),
              PATH_FORBIDDEN);
    CHECK_INT(http_resolve_path("/srv", "/%2e%2e/%2e%2e/etc/passwd", out, sizeof out, NULL, 0),
              PATH_FORBIDDEN);
    CHECK_INT(http_resolve_path("/srv", "/..%2fetc", out, sizeof out, NULL, 0), PATH_FORBIDDEN);
    /* Dotfiles. */
    CHECK_INT(http_resolve_path("/srv", "/.git/config", out, sizeof out, NULL, 0),
              PATH_FORBIDDEN);
    CHECK_INT(http_resolve_path("/srv", "/app/.env", out, sizeof out, NULL, 0), PATH_FORBIDDEN);
    /* Malformed. */
    CHECK_INT(http_resolve_path("/srv", "*", out, sizeof out, NULL, 0), PATH_BAD);
    CHECK_INT(http_resolve_path("/srv", "http://evil/", out, sizeof out, NULL, 0), PATH_BAD);
    CHECK_INT(http_resolve_path("/srv", "/a%00.html", out, sizeof out, NULL, 0), PATH_BAD);
    CHECK_INT(http_resolve_path("/srv", "/abc", out, 6, NULL, 0), PATH_BAD);

    CHECK(path_within_root("/srv/www", "/srv/www"));
    CHECK(path_within_root("/srv/www", "/srv/www/a"));
    CHECK(!path_within_root("/srv/www", "/srv/www2/a"));
    CHECK(!path_within_root("/srv/www", "/etc"));
    CHECK(path_within_root("/", "/anything"));
}

/* ------------------------------------------------- strbuf and listing -- */

static void test_strbuf(void)
{
    strbuf sb;
    sb_init(&sb);
    sb_html_escape(&sb, "<a href=\"x\">&'</a>");
    CHECK_STR(sb.data, "&lt;a href=&quot;x&quot;&gt;&amp;&#39;&lt;/a&gt;");
    sb_free(&sb);
    sb_url_encode(&sb, "a b/ü?~");
    CHECK_STR(sb.data, "a%20b%2F%C3%BC%3F~");
    sb_free(&sb);
    for (int i = 0; i < 1000; i++)
        sb_printf(&sb, "%d,", i);
    CHECK(sb.len > 3000 && strncmp(sb.data, "0,1,2,", 6) == 0);
    sb_free(&sb);
}

static void test_listing(void)
{
    char dir[] = "/tmp/tinyhttpd-test-XXXXXX";
    CHECK(mkdtemp(dir) != NULL);
    char p[256];
    snprintf(p, sizeof p, "%s/b <x>.txt", dir);
    FILE *f = fopen(p, "w");
    fputs("hello", f);
    fclose(f);
    snprintf(p, sizeof p, "%s/.secret", dir);
    fclose(fopen(p, "w"));
    snprintf(p, sizeof p, "%s/zsub", dir);
    mkdir(p, 0755);

    strbuf sb;
    sb_init(&sb);
    CHECK_INT(build_dir_listing(dir, "/files/", &sb), 0);
    CHECK(strstr(sb.data, "Index of /files/") != NULL);
    CHECK(strstr(sb.data, "href=\"../\"") != NULL);
    CHECK(strstr(sb.data, "href=\"b%20%3Cx%3E.txt\">b &lt;x&gt;.txt</a> (5 bytes)") != NULL);
    CHECK(strstr(sb.data, "href=\"zsub/\">zsub/</a>") != NULL);
    CHECK(strstr(sb.data, "secret") == NULL);
    /* Directories sort before files. */
    CHECK(strstr(sb.data, "zsub/") < strstr(sb.data, "b%20"));
    sb_free(&sb);
    CHECK_INT(build_dir_listing("/nonexistent-dir-xyz", "/", &sb), -1);

    snprintf(p, sizeof p, "rm -rf '%s'", dir);
    CHECK_INT(system(p), 0);
}

int main(void)
{
    test_parse_simple();
    test_parse_incomplete();
    test_parse_pipelined();
    test_parse_body();
    test_parse_errors();
    test_parse_limits();
    test_keep_alive();
    test_dates();
    test_format_head();
    test_mime();
    test_url_decode();
    test_resolve();
    test_strbuf();
    test_listing();
    printf("%d checks, %d failed\n", g_run, g_failed);
    return g_failed ? 1 : 0;
}

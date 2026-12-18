/*
 * server.c — the networking half of the server.
 *
 * Model: one blocking accept loop, one detached POSIX thread per connection.
 * Each connection thread runs a read → parse → respond loop so a single TCP
 * connection can carry many requests (HTTP/1.1 keep-alive), including
 * pipelined ones that arrive in the same read. An idle connection is closed
 * when SO_RCVTIMEO expires.
 */
#include "server.h"
#include "http.h"
#include "listing.h"
#include "mime.h"
#include "path.h"
#include "strbuf.h"

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0         /* macOS: SIGPIPE is ignored process-wide instead */
#endif

#define RECV_BUF (HTTP_MAX_HEAD + HTTP_MAX_BODY)

static volatile sig_atomic_t g_stop = 0;
static atomic_int g_active = 0;
static pthread_mutex_t g_log_lock = PTHREAD_MUTEX_INITIALIZER;

typedef struct {
    int                  fd;
    const server_config *cfg;
    char                 peer[INET_ADDRSTRLEN];
} conn;

/* ------------------------------------------------------------------ I/O -- */

static int send_all(int fd, const void *buf, size_t len)
{
    const char *p = buf;
    while (len > 0) {
        ssize_t n = send(fd, p, len, MSG_NOSIGNAL);
        if (n < 0) {
            if (errno == EINTR)
                continue;
            return -1;
        }
        p += n;
        len -= (size_t)n;
    }
    return 0;
}

static void access_log(const conn *c, const http_request *req, int status, long long bytes)
{
    if (c->cfg->quiet)
        return;
    char when[64];
    time_t now = time(NULL);
    struct tm tm;
    localtime_r(&now, &tm);
    strftime(when, sizeof when, "%d/%b/%Y:%H:%M:%S %z", &tm);
    pthread_mutex_lock(&g_log_lock);
    if (req)
        printf("%s - - [%s] \"%s %s HTTP/1.%d\" %d %lld\n", c->peer, when, req->method,
               req->target, req->version_minor, status, bytes);
    else
        printf("%s - - [%s] \"-\" %d %lld\n", c->peer, when, status, bytes);
    fflush(stdout);
    pthread_mutex_unlock(&g_log_lock);
}

/* Send a head plus an optional small body in a single write. */
static int send_response(const conn *c, int status, const char *ctype, const char *body,
                         size_t body_len, int keep, const char *extra, int head_only)
{
    char head[2048 + HTTP_MAX_TARGET];
    int hl = http_format_head(head, sizeof head, status, ctype, (long long)body_len, keep,
                              extra, time(NULL));
    if (hl < 0)
        return -1;
    strbuf sb;
    sb_init(&sb);
    sb_append(&sb, head, (size_t)hl);
    if (!head_only && body)
        sb_append(&sb, body, body_len);
    int rc = sb.oom ? -1 : send_all(c->fd, sb.data, sb.len);
    sb_free(&sb);
    return rc;
}

static int send_error(const conn *c, const http_request *req, int status, int keep,
                      const char *extra, int head_only)
{
    char body[256];
    int n = snprintf(body, sizeof body,
                     "<!DOCTYPE html>\n<html><head><title>%d %s</title></head>"
                     "<body><h1>%d %s</h1></body></html>\n",
                     status, http_status_text(status), status, http_status_text(status));
    access_log(c, req, status, head_only ? 0 : n);
    return send_response(c, status, "text/html; charset=utf-8", body, (size_t)n, keep, extra,
                         head_only);
}

/* ------------------------------------------------------------ handlers -- */

static void keep_alive_header(const conn *c, int keep, char *out, size_t sz)
{
    if (keep)
        snprintf(out, sz, "Keep-Alive: timeout=%d, max=%d\r\n", c->cfg->timeout_sec,
                 c->cfg->max_requests);
    else
        out[0] = '\0';
}

static int serve_file(const conn *c, const http_request *req, const char *fspath,
                      const struct stat *st, int keep, int head_only)
{
    char lastmod[64], ka[128], extra[256];
    http_format_date(st->st_mtime, lastmod, sizeof lastmod);
    keep_alive_header(c, keep, ka, sizeof ka);
    snprintf(extra, sizeof extra, "Last-Modified: %s\r\n%s", lastmod, ka);

    /* Conditional GET: the client's copy is still fresh. */
    const char *ims = http_get_header(req, "If-Modified-Since");
    time_t since;
    if (ims && http_parse_date(ims, &since) == 0 && st->st_mtime <= since) {
        char head[512];
        int hl = http_format_head(head, sizeof head, 304, NULL, -1, keep, extra, time(NULL));
        access_log(c, req, 304, 0);
        return hl < 0 ? -1 : send_all(c->fd, head, (size_t)hl);
    }

    int fd = open(fspath, O_RDONLY);
    if (fd < 0)
        return send_error(c, req, errno == ENOENT ? 404 : 403, keep, ka, head_only);

    char head[1024];
    int hl = http_format_head(head, sizeof head, 200, mime_type_for(fspath),
                              (long long)st->st_size, keep, extra, time(NULL));
    if (hl < 0 || send_all(c->fd, head, (size_t)hl) < 0) {
        close(fd);
        return -1;
    }
    access_log(c, req, 200, head_only ? 0 : (long long)st->st_size);
    if (head_only) {
        close(fd);
        return 0;
    }

    /* Stream the file in chunks; never hold the whole thing in memory. */
    char buf[32768];
    long long remaining = (long long)st->st_size;
    while (remaining > 0) {
        ssize_t n = read(fd, buf, sizeof buf);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0 || send_all(c->fd, buf, (size_t)n) < 0) {
            close(fd);
            return -1;   /* file shrank or peer vanished: Content-Length is now a lie */
        }
        remaining -= n;
    }
    close(fd);
    return 0;
}

static int serve_directory(const conn *c, const http_request *req, const char *fspath,
                           const char *url_path, int keep, int head_only)
{
    char ka[128];
    keep_alive_header(c, keep, ka, sizeof ka);

    /* "/docs" → "/docs/" so relative links inside the page resolve correctly. */
    size_t ulen = strlen(url_path);
    if (ulen == 0 || url_path[ulen - 1] != '/') {
        size_t plen = strcspn(req->target, "?#");
        const char *query = req->target + plen;
        if (*query == '#')
            query = "";
        char extra[HTTP_MAX_TARGET + 256];
        snprintf(extra, sizeof extra, "Location: %.*s/%s\r\n%s", (int)plen, req->target,
                 query, ka);
        return send_error(c, req, 301, keep, extra, head_only);
    }

    char index[PATH_MAX];
    struct stat ist;
    if (snprintf(index, sizeof index, "%s/index.html", fspath) < (int)sizeof index &&
        stat(index, &ist) == 0 && S_ISREG(ist.st_mode))
        return serve_file(c, req, index, &ist, keep, head_only);

    strbuf page;
    sb_init(&page);
    if (build_dir_listing(fspath, url_path, &page) < 0) {
        sb_free(&page);
        return send_error(c, req, 403, keep, ka, head_only);
    }
    access_log(c, req, 200, head_only ? 0 : (long long)page.len);
    int rc = send_response(c, 200, "text/html; charset=utf-8", page.data, page.len, keep, ka,
                           head_only);
    sb_free(&page);
    return rc;
}

/* Returns 0 to keep going, -1 if the connection must be closed. */
static int handle_request(const conn *c, const http_request *req, int keep)
{
    int head_only = strcmp(req->method, "HEAD") == 0;
    char ka[128];
    keep_alive_header(c, keep, ka, sizeof ka);

    if (!head_only && strcmp(req->method, "GET") != 0) {
        char extra[192];
        snprintf(extra, sizeof extra, "Allow: GET, HEAD\r\n%s", ka);
        return send_error(c, req, 405, keep, extra, 0);
    }

    char fspath[PATH_MAX], url_path[HTTP_MAX_TARGET];
    int rc = http_resolve_path(c->cfg->root, req->target, fspath, sizeof fspath, url_path,
                               sizeof url_path);
    if (rc == PATH_BAD)
        return send_error(c, req, 400, keep, ka, head_only);
    if (rc == PATH_FORBIDDEN)
        return send_error(c, req, 403, keep, ka, head_only);

    struct stat st;
    if (stat(fspath, &st) != 0)
        return send_error(c, req, errno == EACCES ? 403 : 404, keep, ka, head_only);

    /* Lexical checks can't see symlinks: canonicalise and re-check the root. */
    char real[PATH_MAX];
    if (!realpath(fspath, real) || !path_within_root(c->cfg->root, real))
        return send_error(c, req, 403, keep, ka, head_only);

    if (S_ISDIR(st.st_mode))
        return serve_directory(c, req, fspath, url_path, keep, head_only);
    if (!S_ISREG(st.st_mode))
        return send_error(c, req, 403, keep, ka, head_only);   /* FIFOs, devices ... */
    return serve_file(c, req, fspath, &st, keep, head_only);
}

/* ---------------------------------------------------------- connection -- */

static void *connection_main(void *arg)
{
    conn *c = arg;
    char *buf = malloc(RECV_BUF);
    size_t have = 0;
    int served = 0;

    while (buf) {
        http_request req;
        size_t consumed = 0;
        int rc = http_parse_request(buf, have, &req, &consumed);

        if (rc == HTTP_PARSE_INCOMPLETE) {
            if (have == RECV_BUF) {
                send_error(c, NULL, 431, 0, NULL, 0);
                break;
            }
            ssize_t n = recv(c->fd, buf + have, RECV_BUF - have, 0);
            if (n < 0 && errno == EINTR)
                continue;
            if (n <= 0) {
                /* EOF, or the idle timeout fired. Only a half-sent request
                 * deserves a 408; an idle keep-alive connection just closes. */
                if (n < 0 && have > 0 && (errno == EAGAIN || errno == EWOULDBLOCK))
                    send_error(c, NULL, 408, 0, NULL, 0);
                break;
            }
            have += (size_t)n;
            continue;
        }
        if (rc != HTTP_PARSE_OK) {
            send_error(c, NULL, rc, 0, NULL, 0);   /* malformed: answer, then close */
            break;
        }

        served++;
        int keep = http_wants_keep_alive(&req) && served < c->cfg->max_requests && !g_stop;
        if (handle_request(c, &req, keep) < 0 || !keep)
            break;
        memmove(buf, buf + consumed, have - consumed);   /* keep pipelined bytes */
        have -= consumed;
    }

    free(buf);
    close(c->fd);
    free(c);
    atomic_fetch_sub(&g_active, 1);
    return NULL;
}

/* -------------------------------------------------------------- listen -- */

static void on_signal(int sig)
{
    (void)sig;
    g_stop = 1;
}

int server_listen(const char *addr, int port, int *bound_port)
{
    struct sockaddr_in sa;
    memset(&sa, 0, sizeof sa);
    sa.sin_family = AF_INET;
    sa.sin_port = htons((unsigned short)port);
    if (inet_pton(AF_INET, addr, &sa.sin_addr) != 1) {
        errno = EINVAL;
        return -1;
    }
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0)
        return -1;
    int one = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (bind(fd, (struct sockaddr *)&sa, sizeof sa) < 0 || listen(fd, 128) < 0) {
        int saved = errno;
        close(fd);
        errno = saved;
        return -1;
    }
    socklen_t sl = sizeof sa;
    getsockname(fd, (struct sockaddr *)&sa, &sl);
    *bound_port = ntohs(sa.sin_port);
    return fd;
}

int server_run(int listen_fd, const server_config *cfg)
{
    /* No SA_RESTART: a signal must interrupt accept() so we can exit. */
    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_signal;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);
    signal(SIGPIPE, SIG_IGN);

    sigset_t block;
    sigemptyset(&block);
    sigaddset(&block, SIGINT);
    sigaddset(&block, SIGTERM);

    while (!g_stop) {
        struct sockaddr_in peer;
        socklen_t pl = sizeof peer;
        int fd = accept(listen_fd, (struct sockaddr *)&peer, &pl);
        if (fd < 0) {
            if (errno == EINTR || errno == ECONNABORTED)
                continue;
            if (errno == EMFILE || errno == ENFILE) {
                usleep(50 * 1000);          /* out of fds: back off briefly */
                continue;
            }
            perror("accept");
            continue;
        }

        struct timeval tv = {.tv_sec = cfg->timeout_sec, .tv_usec = 0};
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
        int one = 1;
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);

        conn *c = calloc(1, sizeof *c);
        if (!c) {
            close(fd);
            continue;
        }
        c->fd = fd;
        c->cfg = cfg;
        inet_ntop(AF_INET, &peer.sin_addr, c->peer, sizeof c->peer);

        if (atomic_fetch_add(&g_active, 1) >= cfg->max_conns) {
            send_error(c, NULL, 503, 0, "Retry-After: 1\r\n", 0);
            close(fd);
            free(c);
            atomic_fetch_sub(&g_active, 1);
            continue;
        }

        /* Worker threads inherit the mask, so signals always reach this thread. */
        sigset_t old;
        pthread_sigmask(SIG_BLOCK, &block, &old);
        pthread_t tid;
        pthread_attr_t attr;
        pthread_attr_init(&attr);
        pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
        int err = pthread_create(&tid, &attr, connection_main, c);
        pthread_attr_destroy(&attr);
        pthread_sigmask(SIG_SETMASK, &old, NULL);
        if (err != 0) {
            close(fd);
            free(c);
            atomic_fetch_sub(&g_active, 1);
        }
    }

    close(listen_fd);
    if (!cfg->quiet)
        fprintf(stderr, "shutting down\n");
    return 0;
}

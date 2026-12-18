/* main.c — command-line front end for tinyhttpd. */
#include "server.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static void usage(const char *prog)
{
    fprintf(stderr,
            "usage: %s [-r root] [-p port] [-b addr] [-t timeout] [-n max-requests]\n"
            "          [-c max-conns] [-q]\n"
            "  -r root          directory to serve (default: .)\n"
            "  -p port          TCP port, 0 picks a free one (default: 8080)\n"
            "  -b addr          IPv4 address to bind (default: 127.0.0.1)\n"
            "  -t seconds       keep-alive idle timeout (default: 5)\n"
            "  -n count         max requests per connection (default: 100)\n"
            "  -c count         max concurrent connections (default: 256)\n"
            "  -q               quiet: no access log\n",
            prog);
}

static int parse_int(const char *s, int lo, int hi, int *out)
{
    char *end;
    errno = 0;
    long v = strtol(s, &end, 10);
    if (errno || *end || end == s || v < lo || v > hi)
        return -1;
    *out = (int)v;
    return 0;
}

int main(int argc, char **argv)
{
    const char *root = ".", *addr = "127.0.0.1";
    int port = 8080;
    server_config cfg = {.timeout_sec = 5, .max_requests = 100, .max_conns = 256, .quiet = 0};

    int opt;
    while ((opt = getopt(argc, argv, "r:p:b:t:n:c:qh")) != -1) {
        int bad = 0;
        switch (opt) {
        case 'r': root = optarg; break;
        case 'b': addr = optarg; break;
        case 'p': bad = parse_int(optarg, 0, 65535, &port); break;
        case 't': bad = parse_int(optarg, 1, 3600, &cfg.timeout_sec); break;
        case 'n': bad = parse_int(optarg, 1, 1000000, &cfg.max_requests); break;
        case 'c': bad = parse_int(optarg, 1, 100000, &cfg.max_conns); break;
        case 'q': cfg.quiet = 1; break;
        case 'h': usage(argv[0]); return 0;
        default:  usage(argv[0]); return 2;
        }
        if (bad) {
            fprintf(stderr, "%s: invalid value for -%c: %s\n", argv[0], opt, optarg);
            return 2;
        }
    }

    struct stat st;
    if (!realpath(root, cfg.root) || stat(cfg.root, &st) != 0 || !S_ISDIR(st.st_mode)) {
        fprintf(stderr, "%s: %s: not a readable directory\n", argv[0], root);
        return 1;
    }

    int bound = 0;
    int fd = server_listen(addr, port, &bound);
    if (fd < 0) {
        fprintf(stderr, "%s: cannot listen on %s:%d: %s\n", argv[0], addr, port,
                strerror(errno));
        return 1;
    }
    printf("Serving %s on http://%s:%d/\n", cfg.root, addr, bound);
    fflush(stdout);
    return server_run(fd, &cfg);
}

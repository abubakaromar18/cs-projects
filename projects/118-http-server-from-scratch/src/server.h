/* server.h — socket setup, connection threads and request dispatch. */
#ifndef SERVER_H
#define SERVER_H

#include <limits.h>

#ifndef PATH_MAX
#define PATH_MAX 4096
#endif

typedef struct {
    char root[PATH_MAX];   /* canonical (realpath) document root   */
    int  timeout_sec;      /* keep-alive idle / socket I/O timeout  */
    int  max_requests;     /* requests served per connection        */
    int  max_conns;        /* concurrent connections before 503     */
    int  quiet;            /* suppress the access log               */
} server_config;

/* Create a listening IPv4 TCP socket. Port 0 picks a free port; the actual
 * port is stored in *bound_port. Returns the fd or -1 (errno set). */
int server_listen(const char *addr, int port, int *bound_port);

/* Accept connections on `listen_fd` until SIGINT/SIGTERM. Returns 0. */
int server_run(int listen_fd, const server_config *cfg);

#endif

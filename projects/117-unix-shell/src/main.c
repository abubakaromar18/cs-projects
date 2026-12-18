/*
 * msh - a small Unix shell.
 *
 *   msh                 interactive (job control on) or read commands from stdin
 *   msh script.sh       run a script, one line at a time
 *   msh -c 'commands'   run a command string
 */
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "jobs.h"
#include "shell.h"

#ifndef PATH_MAX
#define PATH_MAX 4096
#endif

static void print_prompt(void) {
    char cwd[PATH_MAX];
    const char *dir = "?";
    if (getcwd(cwd, sizeof cwd)) {
        const char *home = getenv("HOME");
        const char *slash = strrchr(cwd, '/');
        if (home && !strcmp(cwd, home))
            dir = "~";
        else if (slash && slash[1])
            dir = slash + 1;
        else
            dir = cwd;
    }
    fprintf(stderr, "msh:%s$ ", dir);
    fflush(stderr);
}

static int usage(FILE *out, int code) {
    fputs("usage: msh [-c command | script]\n", out);
    return code;
}

int main(int argc, char **argv) {
    if (argc >= 2 && (!strcmp(argv[1], "-h") || !strcmp(argv[1], "--help")))
        return usage(stdout, 0);

    if (argc >= 2 && !strcmp(argv[1], "-c")) {
        if (argc < 3) return usage(stderr, 2);
        shell_init(0);
        shell_run_line(argv[2]);
        jobs_free_all();
        return g_shell.should_exit ? g_shell.exit_code : g_shell.last_status;
    }

    FILE *in = stdin;
    if (argc >= 2) {
        in = fopen(argv[1], "r");
        if (!in) {
            fprintf(stderr, "msh: %s: %s\n", argv[1], strerror(errno));
            return 127;
        }
    }
    int interactive = in == stdin && isatty(STDIN_FILENO);
    shell_init(interactive);

    char *line = NULL;
    size_t cap = 0;
    while (!g_shell.should_exit) {
        /* Report background jobs that finished or stopped since the last prompt. */
        jobs_reap_nonblocking();
        jobs_notify(stderr, interactive);

        if (interactive) print_prompt();
        errno = 0;
        if (getline(&line, &cap, in) < 0) {
            if (interactive && errno == EINTR) {
                clearerr(in);
                continue;
            }
            if (interactive) fputs("exit\n", stderr);
            break;
        }
        shell_run_line(line);
    }

    free(line);
    if (in != stdin) fclose(in);
    jobs_free_all();
    return g_shell.should_exit ? g_shell.exit_code : g_shell.last_status;
}

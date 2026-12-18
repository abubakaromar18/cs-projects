#include "shell.h"

#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "exec.h"
#include "lexer.h"
#include "parser.h"

Shell g_shell;

void shell_init(int interactive) {
    memset(&g_shell, 0, sizeof g_shell);
    g_shell.terminal = STDIN_FILENO;
    g_shell.interactive = interactive;
    if (!interactive) return;

    /* If we were started in the background, wait until we are brought forward. */
    while (tcgetpgrp(g_shell.terminal) != (g_shell.pgid = getpgrp()))
        kill(-g_shell.pgid, SIGTTIN);

    /*
     * The shell itself must survive Ctrl-C / Ctrl-Z; only the foreground job
     * should receive them. SIGTTOU is ignored so the shell can call tcsetpgrp
     * while it is (briefly) not the foreground process group.
     */
    signal(SIGINT, SIG_IGN);
    signal(SIGQUIT, SIG_IGN);
    signal(SIGTSTP, SIG_IGN);
    signal(SIGTTIN, SIG_IGN);
    signal(SIGTTOU, SIG_IGN);

    /* Become a process group leader (fails harmlessly if we lead a session). */
    g_shell.pgid = getpid();
    if (setpgid(g_shell.pgid, g_shell.pgid) < 0 && errno != EPERM) perror("msh: setpgid");
    tcsetpgrp(g_shell.terminal, g_shell.pgid);
    tcgetattr(g_shell.terminal, &g_shell.tmodes);
}

int shell_run_line(const char *line) {
    char err[256];
    TokenList toks;
    CommandList list;

    if (lex_line(line, &toks, err, sizeof err) < 0) {
        fprintf(stderr, "msh: %s\n", err);
        return g_shell.last_status = 2;
    }
    int rc = parse_tokens(&toks, &list, err, sizeof err);
    tokens_free(&toks);
    if (rc < 0) {
        fprintf(stderr, "msh: %s\n", err);
        return g_shell.last_status = 2;
    }
    int status = execute_list(&list);
    command_list_free(&list);
    return status;
}

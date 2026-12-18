/*
 * shell.h - global shell state and the top-level "run one line" entry point.
 */
#ifndef MSH_SHELL_H
#define MSH_SHELL_H

#include <sys/types.h>
#include <termios.h>

typedef struct {
    int interactive;        /* reading commands from a terminal: job control on */
    int terminal;           /* fd of the controlling terminal */
    pid_t pgid;             /* the shell's own process group */
    struct termios tmodes;  /* terminal modes to restore after a foreground job */
    int last_status;        /* $? */
    int should_exit;        /* set by the exit builtin */
    int exit_code;
} Shell;

extern Shell g_shell;

/* Sets up signals and terminal ownership when interactive is non-zero. */
void shell_init(int interactive);

/* Lexes, parses and executes one chunk of input. Returns its exit status. */
int shell_run_line(const char *line);

#endif

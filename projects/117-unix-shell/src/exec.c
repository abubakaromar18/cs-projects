#include "exec.h"

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>

#include "builtins.h"
#include "expand.h"
#include "shell.h"
#include "util.h"

/* A command after expansion: real argument strings and redirection targets. */
typedef struct {
    char **argv;
    size_t argc;
    Redirect *redirs;
    size_t nredirs;
} ExpCmd;

static void expcmd_free(ExpCmd *e) {
    for (size_t i = 0; i < e->argc; i++) free(e->argv[i]);
    free(e->argv);
    for (size_t i = 0; i < e->nredirs; i++) free(e->redirs[i].target);
    free(e->redirs);
    memset(e, 0, sizeof *e);
}

static int expand_command(const Command *c, ExpCmd *e) {
    char err[256];
    memset(e, 0, sizeof *e);
    e->argv = xcalloc(c->argc + 1, sizeof *e->argv);
    e->redirs = xcalloc(c->nredirs, sizeof *e->redirs);

    for (size_t i = 0; i < c->argc; i++) {
        char *word;
        int r = expand_word(c->argv[i], g_shell.last_status, &word, err, sizeof err);
        if (r < 0) {
            fprintf(stderr, "msh: %s\n", err);
            return -1;
        }
        if (r > 0) e->argv[e->argc++] = word; /* empty unquoted words vanish */
    }
    for (size_t i = 0; i < c->nredirs; i++) {
        char *word;
        int r = expand_word(c->redirs[i].target, g_shell.last_status, &word, err, sizeof err);
        if (r < 0) {
            fprintf(stderr, "msh: %s\n", err);
            return -1;
        }
        if (r == 0) {
            fprintf(stderr, "msh: %s: ambiguous redirect\n", c->redirs[i].target);
            return -1;
        }
        e->redirs[e->nredirs++] = (Redirect){c->redirs[i].kind, c->redirs[i].fd, word};
    }
    return 0;
}

/* Number of leading NAME=value words (they become environment assignments). */
static size_t count_assignments(const ExpCmd *c) {
    size_t k = 0;
    while (k < c->argc) {
        const char *eq = strchr(c->argv[k], '=');
        if (!eq || !is_valid_name(c->argv[k], (size_t)(eq - c->argv[k]))) break;
        k++;
    }
    return k;
}

static void apply_assignments(const ExpCmd *c, size_t k) {
    for (size_t i = 0; i < k; i++) {
        char *eq = strchr(c->argv[i], '=');
        char *name = xstrndup(c->argv[i], (size_t)(eq - c->argv[i]));
        setenv(name, eq + 1, 1);
        free(name);
    }
}

/* Performs one redirection in the current process. */
static int apply_redirect(const Redirect *r) {
    int fd;
    switch (r->kind) {
    case REDIR_IN: fd = open(r->target, O_RDONLY); break;
    case REDIR_OUT: fd = open(r->target, O_WRONLY | O_CREAT | O_TRUNC, 0644); break;
    case REDIR_APPEND: fd = open(r->target, O_WRONLY | O_CREAT | O_APPEND, 0644); break;
    case REDIR_DUP: {
        int src = atoi(r->target);
        if (fcntl(src, F_GETFD) < 0) {
            fprintf(stderr, "msh: %s: bad file descriptor\n", r->target);
            return -1;
        }
        if (src != r->fd && dup2(src, r->fd) < 0) {
            fprintf(stderr, "msh: dup2: %s\n", strerror(errno));
            return -1;
        }
        return 0;
    }
    default: return -1;
    }
    if (fd < 0) {
        fprintf(stderr, "msh: %s: %s\n", r->target, strerror(errno));
        return -1;
    }
    if (fd != r->fd) {
        if (dup2(fd, r->fd) < 0) {
            fprintf(stderr, "msh: dup2: %s\n", strerror(errno));
            close(fd);
            return -1;
        }
        close(fd);
    }
    return 0;
}

static int apply_redirects(const Redirect *r, size_t n) {
    for (size_t i = 0; i < n; i++)
        if (apply_redirect(&r[i]) < 0) return -1;
    return 0;
}

/*
 * Builtins such as `cd` must run inside the shell process, but may still be
 * redirected (`jobs > file`). We save the affected descriptors, apply the
 * redirections, run the builtin, then put the originals back.
 */
typedef struct {
    int fd;
    int saved; /* copy of the original, or -1 if fd was closed */
} SavedFd;

static void restore_fds(SavedFd *saved, size_t n) {
    fflush(stdout);
    fflush(stderr);
    while (n-- > 0) {
        if (saved[n].saved >= 0) {
            dup2(saved[n].saved, saved[n].fd);
            close(saved[n].saved);
        } else {
            close(saved[n].fd);
        }
    }
}

static int run_in_shell(const ExpCmd *c) {
    SavedFd *saved = xcalloc(c->nredirs, sizeof *saved);
    size_t nsaved = 0;
    int status = 0;

    fflush(stdout);
    fflush(stderr);
    for (size_t i = 0; i < c->nredirs; i++) {
        saved[nsaved].fd = c->redirs[i].fd;
        saved[nsaved].saved = fcntl(c->redirs[i].fd, F_DUPFD_CLOEXEC, 10);
        nsaved++;
        if (apply_redirect(&c->redirs[i]) < 0) {
            status = 1;
            goto done;
        }
    }

    size_t k = count_assignments(c);
    if (k == c->argc) {
        apply_assignments(c, k); /* `NAME=value` on its own sets a variable */
    } else {
        BuiltinFn fn = builtin_lookup(c->argv[k]);
        status = fn((int)(c->argc - k), c->argv + k);
    }

done:
    restore_fds(saved, nsaved);
    free(saved);
    return status;
}

/* Runs in the forked child; never returns. */
static void child_exec(const ExpCmd *c, int in_fd, const int pfd[2], pid_t pgid, int background,
                       Job *self) {
    if (g_shell.interactive) {
        /* Join the job's process group and, for foreground jobs, take the terminal. */
        pid_t me = getpid();
        if (pgid == 0) pgid = me;
        setpgid(me, pgid);
        if (!background) tcsetpgrp(g_shell.terminal, pgid);
        /* Restore default dispositions the shell had ignored. */
        signal(SIGINT, SIG_DFL);
        signal(SIGQUIT, SIG_DFL);
        signal(SIGTSTP, SIG_DFL);
        signal(SIGTTIN, SIG_DFL);
        signal(SIGTTOU, SIG_DFL);
    }

    /* Wire up the pipeline: read from the previous pipe, write to the next. */
    if (in_fd >= 0) {
        dup2(in_fd, STDIN_FILENO);
        close(in_fd);
    }
    if (pfd[1] >= 0) {
        dup2(pfd[1], STDOUT_FILENO);
        close(pfd[1]);
    }
    if (pfd[0] >= 0) close(pfd[0]);

    /* Explicit redirections are applied after the pipe, so `a 2>&1 | b` works. */
    if (apply_redirects(c->redirs, c->nredirs) < 0) _exit(1);

    size_t k = count_assignments(c);
    apply_assignments(c, k); /* `FOO=bar cmd`: only this child sees FOO */
    if (k == c->argc) _exit(0);

    BuiltinFn fn = builtin_lookup(c->argv[k]);
    if (fn) {
        /* The child inherited a copy of the job table that includes its own
         * pipeline; drop it so `jobs | wc -l` counts only real jobs. */
        job_remove(self);
        int st = fn((int)(c->argc - k), c->argv + k);
        fflush(stdout);
        fflush(stderr);
        _exit(st & 0xff);
    }

    execvp(c->argv[k], c->argv + k);
    int e = errno;
    fprintf(stderr, "msh: %s: %s\n", c->argv[k], e == ENOENT ? "command not found" : strerror(e));
    _exit(e == ENOENT ? 127 : 126);
}

int exec_wait_foreground(Job *j, int cont) {
    if (g_shell.interactive) tcsetpgrp(g_shell.terminal, j->pgid);
    if (cont) {
        job_mark_running(j);
        job_signal(j, SIGCONT, g_shell.interactive);
    }
    j->background = 0;
    job_wait(j);

    if (g_shell.interactive) {
        /* Take the terminal back and undo any mode changes the job made. */
        tcsetpgrp(g_shell.terminal, g_shell.pgid);
        tcsetattr(g_shell.terminal, TCSADRAIN, &g_shell.tmodes);
    }

    if (job_is_stopped(j)) {
        j->background = 1;
        j->notified = 1;
        fputc('\n', stderr);
        job_print(stderr, j);
        return 128 + SIGTSTP;
    }
    int status = job_exit_status(j);
    if (g_shell.interactive && status == 128 + SIGINT) fputc('\n', stderr);
    job_remove(j);
    return status;
}

void exec_continue_background(Job *j) {
    job_mark_running(j);
    j->background = 1;
    job_signal(j, SIGCONT, g_shell.interactive);
}

/* Forks one process per command, connects them with pipes, then waits or not. */
static int launch_job(const Pipeline *p, const ExpCmd *cmds) {
    char *text = pipeline_to_string(p);
    Job *job = job_create(text, p->background);
    free(text);

    int in_fd = -1;
    pid_t pgid = 0;
    fflush(stdout); /* otherwise buffered output would be duplicated in children */
    fflush(stderr);

    for (size_t i = 0; i < p->ncmds; i++) {
        int pfd[2] = {-1, -1};
        if (i + 1 < p->ncmds && pipe(pfd) < 0) {
            perror("msh: pipe");
            break;
        }
        pid_t pid = fork();
        if (pid < 0) {
            perror("msh: fork");
            if (pfd[0] >= 0) close(pfd[0]);
            if (pfd[1] >= 0) close(pfd[1]);
            break;
        }
        if (pid == 0) child_exec(&cmds[i], in_fd, pfd, pgid, p->background, job);

        /* Parent: set the group here too, so there is no race with the child. */
        if (pgid == 0) pgid = pid;
        if (g_shell.interactive) setpgid(pid, pgid);
        job_add_process(job, pid);

        if (in_fd >= 0) close(in_fd);
        if (pfd[1] >= 0) close(pfd[1]);
        in_fd = pfd[0];
    }
    if (in_fd >= 0) close(in_fd);
    job->pgid = pgid;

    if (job->nprocs == 0) {
        job_remove(job);
        return 1;
    }
    if (p->background) {
        if (g_shell.interactive) fprintf(stderr, "[%d] %ld\n", job->id, (long)pgid);
        return 0;
    }
    return exec_wait_foreground(job, 0);
}

static int run_pipeline(const Pipeline *p) {
    ExpCmd *cmds = xcalloc(p->ncmds, sizeof *cmds);
    int status;

    for (size_t i = 0; i < p->ncmds; i++) {
        if (expand_command(&p->cmds[i], &cmds[i]) < 0) {
            status = 1;
            goto out;
        }
    }

    /*
     * A lone foreground builtin or assignment runs in the shell itself so it
     * can change shell state (cwd, variables, the job table). Inside a pipeline
     * builtins run in a child like any other command, exactly as in sh.
     */
    if (p->ncmds == 1 && !p->background) {
        const ExpCmd *c = &cmds[0];
        size_t k = count_assignments(c);
        if (k == c->argc || builtin_lookup(c->argv[k])) {
            status = run_in_shell(c);
            goto out;
        }
    }
    status = launch_job(p, cmds);

out:
    for (size_t i = 0; i < p->ncmds; i++) expcmd_free(&cmds[i]);
    free(cmds);
    return status;
}

int execute_list(const CommandList *list) {
    int status = g_shell.last_status;
    for (size_t i = 0; i < list->len && !g_shell.should_exit; i++) {
        const Pipeline *p = &list->items[i];
        /* A skipped pipeline leaves $? untouched, which gives sh's left-to-right
         * && / || semantics: `false && a || b` runs b. */
        if (p->cond == RUN_IF_SUCCESS && status != 0) continue;
        if (p->cond == RUN_IF_FAILURE && status == 0) continue;
        status = run_pipeline(p);
        g_shell.last_status = status;
    }
    return status;
}

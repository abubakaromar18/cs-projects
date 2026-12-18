#include "builtins.h"

#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "exec.h"
#include "jobs.h"
#include "shell.h"
#include "util.h"

#ifndef PATH_MAX
#define PATH_MAX 4096
#endif

extern char **environ;

static int bi_cd(int argc, char **argv) {
    const char *dir;
    int print = 0;

    if (argc > 2) {
        fputs("msh: cd: too many arguments\n", stderr);
        return 1;
    }
    if (argc < 2) {
        dir = getenv("HOME");
        if (!dir) {
            fputs("msh: cd: HOME not set\n", stderr);
            return 1;
        }
    } else if (!strcmp(argv[1], "-")) {
        dir = getenv("OLDPWD");
        if (!dir) {
            fputs("msh: cd: OLDPWD not set\n", stderr);
            return 1;
        }
        print = 1;
    } else {
        dir = argv[1];
    }

    char old[PATH_MAX];
    int have_old = getcwd(old, sizeof old) != NULL;
    if (chdir(dir) < 0) {
        fprintf(stderr, "msh: cd: %s: %s\n", dir, strerror(errno));
        return 1;
    }
    if (have_old) setenv("OLDPWD", old, 1);
    char cwd[PATH_MAX];
    if (getcwd(cwd, sizeof cwd)) {
        setenv("PWD", cwd, 1);
        if (print) puts(cwd);
    }
    return 0;
}

static int bi_pwd(int argc, char **argv) {
    (void)argc;
    (void)argv;
    char cwd[PATH_MAX];
    if (!getcwd(cwd, sizeof cwd)) {
        fprintf(stderr, "msh: pwd: %s\n", strerror(errno));
        return 1;
    }
    puts(cwd);
    return 0;
}

static int bi_exit(int argc, char **argv) {
    int code = g_shell.last_status;
    if (argc > 2) {
        fputs("msh: exit: too many arguments\n", stderr);
        return 1;
    }
    if (argc == 2) {
        char *end;
        long v = strtol(argv[1], &end, 10);
        if (!*argv[1] || *end) {
            fprintf(stderr, "msh: exit: %s: numeric argument required\n", argv[1]);
            v = 2;
        }
        code = (int)(v & 0xff);
    }
    g_shell.should_exit = 1;
    g_shell.exit_code = code;
    return code;
}

static int bi_export(int argc, char **argv) {
    int status = 0;
    if (argc == 1) {
        for (char **e = environ; *e; e++) printf("export %s\n", *e);
        return 0;
    }
    for (int i = 1; i < argc; i++) {
        const char *eq = strchr(argv[i], '=');
        size_t len = eq ? (size_t)(eq - argv[i]) : strlen(argv[i]);
        if (!is_valid_name(argv[i], len)) {
            fprintf(stderr, "msh: export: `%s': not a valid identifier\n", argv[i]);
            status = 1;
            continue;
        }
        char *name = xstrndup(argv[i], len);
        /* Every msh variable lives in the environment, so `export NAME` only
         * needs to create it when it does not exist yet. */
        if (eq)
            setenv(name, eq + 1, 1);
        else if (!getenv(name))
            setenv(name, "", 1);
        free(name);
    }
    return status;
}

static int bi_unset(int argc, char **argv) {
    int status = 0;
    for (int i = 1; i < argc; i++) {
        if (!is_valid_name(argv[i], strlen(argv[i]))) {
            fprintf(stderr, "msh: unset: `%s': not a valid identifier\n", argv[i]);
            status = 1;
            continue;
        }
        unsetenv(argv[i]);
    }
    return status;
}

static int bi_jobs(int argc, char **argv) {
    (void)argc;
    (void)argv;
    jobs_reap_nonblocking();
    for (Job *j = jobs_head(); j; j = j->next) {
        job_print(stdout, j);
        if (job_is_stopped(j)) j->notified = 1;
    }
    /* Finished jobs are reported once by `jobs` and then forgotten. */
    Job *j = jobs_head();
    while (j) {
        Job *next = j->next;
        if (job_is_completed(j)) job_remove(j);
        j = next;
    }
    return 0;
}

static Job *find_or_complain(const char *who, const char *spec) {
    jobs_reap_nonblocking();
    Job *j = job_find(spec);
    if (!j) fprintf(stderr, "msh: %s: %s: no such job\n", who, spec ? spec : "current");
    return j;
}

static int bi_fg(int argc, char **argv) {
    Job *j = find_or_complain("fg", argc > 1 ? argv[1] : NULL);
    if (!j) return 1;
    puts(j->cmdline);
    fflush(stdout);
    return exec_wait_foreground(j, 1);
}

static int bi_bg(int argc, char **argv) {
    int status = 0;
    int i = 1;
    do {
        Job *j = find_or_complain("bg", argc > 1 ? argv[i] : NULL);
        if (!j) {
            status = 1;
            continue;
        }
        if (!job_is_stopped(j)) {
            fprintf(stderr, "msh: bg: job %d already in background\n", j->id);
            continue;
        }
        exec_continue_background(j);
        printf("[%d]+ %s &\n", j->id, j->cmdline);
    } while (++i < argc);
    return status;
}

/* wait [jobspec...]: block until the given (or all) background jobs finish. */
static int bi_wait(int argc, char **argv) {
    int status = 0;
    if (argc == 1) {
        Job *j = jobs_head();
        while (j) {
            Job *next = j->next;
            if (!job_is_stopped(j)) {
                job_wait(j);
                if (job_is_completed(j)) {
                    status = job_exit_status(j);
                    job_remove(j);
                }
            }
            j = next;
        }
        return status;
    }
    for (int i = 1; i < argc; i++) {
        Job *j = find_or_complain("wait", argv[i]);
        if (!j) {
            status = 127;
            continue;
        }
        job_wait(j);
        status = job_exit_status(j);
        if (job_is_completed(j)) job_remove(j);
    }
    return status;
}

static int bi_help(int argc, char **argv);

typedef struct {
    const char *name;
    BuiltinFn fn;
    const char *usage;
} Builtin;

static const Builtin BUILTINS[] = {
    {"cd", bi_cd, "cd [dir|-]          change directory (default $HOME)"},
    {"pwd", bi_pwd, "pwd                 print working directory"},
    {"exit", bi_exit, "exit [n]            leave the shell"},
    {"export", bi_export, "export [NAME[=val]] set or list environment variables"},
    {"unset", bi_unset, "unset NAME...       remove variables"},
    {"jobs", bi_jobs, "jobs                list jobs"},
    {"fg", bi_fg, "fg [%job]           resume a job in the foreground"},
    {"bg", bi_bg, "bg [%job...]        resume stopped jobs in the background"},
    {"wait", bi_wait, "wait [%job...]      wait for background jobs"},
    {"help", bi_help, "help                show this list"},
};

static int bi_help(int argc, char **argv) {
    (void)argc;
    (void)argv;
    puts("msh builtins:");
    for (size_t i = 0; i < sizeof BUILTINS / sizeof *BUILTINS; i++)
        printf("  %s\n", BUILTINS[i].usage);
    puts("Operators: |  <  >  >>  n>  n>&m  &  ;  &&  ||   Quotes: '...' \"...\" \\c");
    return 0;
}

BuiltinFn builtin_lookup(const char *name) {
    for (size_t i = 0; i < sizeof BUILTINS / sizeof *BUILTINS; i++)
        if (!strcmp(BUILTINS[i].name, name)) return BUILTINS[i].fn;
    return NULL;
}

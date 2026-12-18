/*
 * jobs.h - the job table.
 *
 * A job is one pipeline: a set of processes sharing a process group, so the
 * terminal can hand the whole pipeline to the foreground and the kernel can
 * deliver Ctrl-C / Ctrl-Z to every member at once.
 *
 * Children are reaped synchronously (waitpid with WNOHANG before each
 * prompt, and blocking waits for the foreground job) rather than from a
 * SIGCHLD handler. That keeps every job-table mutation on the main thread,
 * so no signal-safety tricks are needed.
 */
#ifndef MSH_JOBS_H
#define MSH_JOBS_H

#include <stdio.h>
#include <sys/types.h>

typedef struct {
    pid_t pid;
    int status;    /* raw waitpid status once completed */
    int completed; /* exited or killed */
    int stopped;   /* suspended by SIGTSTP/SIGSTOP/SIGTTIN/SIGTTOU */
} Process;

typedef struct Job {
    int id;        /* the N in %N */
    pid_t pgid;    /* process group (only meaningful in interactive mode) */
    Process *procs;
    size_t nprocs;
    char *cmdline;
    int background;
    int notified; /* a "Stopped" message has been printed for the current stop */
    struct Job *next;
} Job;

Job *job_create(const char *cmdline, int background);
void job_add_process(Job *j, pid_t pid);
void job_remove(Job *j);
Job *jobs_head(void);
void jobs_free_all(void);

int job_is_completed(const Job *j);
int job_is_stopped(const Job *j);
/* Shell-style exit status of the last process: code, or 128+signal. */
int job_exit_status(const Job *j);

/* Records a waitpid() result. Returns 0 if pid belonged to a known job. */
int jobs_mark_status(pid_t pid, int status);
/* Collects every child state change that is ready without blocking. */
void jobs_reap_nonblocking(void);
/* Blocks until j has completed or stopped. */
void job_wait(Job *j);

void job_mark_running(Job *j);
/* Sends sig to every process in the job (to the process group if there is one). */
void job_signal(Job *j, int sig, int use_group);

/*
 * Resolves a job spec: NULL, "%%", "%+" (current job), "%-" (previous),
 * "%N" or "N" (job number), "%prefix" (command starts with prefix).
 */
Job *job_find(const char *spec);

/* Prints "[N]+  State   command" for one job. */
void job_print(FILE *out, const Job *j);
/* Prints finished/stopped background jobs, removing finished ones. */
void jobs_notify(FILE *out, int verbose);

#endif

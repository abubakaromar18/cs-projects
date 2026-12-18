#include "jobs.h"

#include <errno.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>

#include "util.h"

static Job *head; /* jobs in creation order, so the tail is the current job */

Job *jobs_head(void) {
    return head;
}

Job *job_create(const char *cmdline, int background) {
    Job *j = xcalloc(1, sizeof *j);
    int max = 0;
    Job **tail = &head;
    for (Job *it = head; it; it = it->next) {
        if (it->id > max) max = it->id;
        tail = &it->next;
    }
    j->id = max + 1;
    j->cmdline = xstrdup(cmdline);
    j->background = background;
    *tail = j;
    return j;
}

void job_add_process(Job *j, pid_t pid) {
    j->procs = xrealloc(j->procs, (j->nprocs + 1) * sizeof *j->procs);
    j->procs[j->nprocs++] = (Process){pid, 0, 0, 0};
}

void job_remove(Job *j) {
    for (Job **pp = &head; *pp; pp = &(*pp)->next) {
        if (*pp == j) {
            *pp = j->next;
            free(j->procs);
            free(j->cmdline);
            free(j);
            return;
        }
    }
}

void jobs_free_all(void) {
    while (head) job_remove(head);
}

int job_is_completed(const Job *j) {
    for (size_t i = 0; i < j->nprocs; i++)
        if (!j->procs[i].completed) return 0;
    return 1;
}

int job_is_stopped(const Job *j) {
    int any_stopped = 0;
    for (size_t i = 0; i < j->nprocs; i++) {
        if (!j->procs[i].completed && !j->procs[i].stopped) return 0;
        if (j->procs[i].stopped) any_stopped = 1;
    }
    return any_stopped;
}

int job_exit_status(const Job *j) {
    if (j->nprocs == 0) return 0;
    int st = j->procs[j->nprocs - 1].status;
    if (WIFEXITED(st)) return WEXITSTATUS(st);
    if (WIFSIGNALED(st)) return 128 + WTERMSIG(st);
    return 0;
}

int jobs_mark_status(pid_t pid, int status) {
    for (Job *j = head; j; j = j->next) {
        for (size_t i = 0; i < j->nprocs; i++) {
            Process *p = &j->procs[i];
            if (p->pid != pid) continue;
            if (WIFSTOPPED(status)) {
                p->stopped = 1;
                j->notified = 0;
            } else if (WIFCONTINUED(status)) {
                p->stopped = 0;
            } else {
                p->completed = 1;
                p->stopped = 0;
                p->status = status;
            }
            return 0;
        }
    }
    return -1;
}

void jobs_reap_nonblocking(void) {
    int status;
    pid_t pid;
    while ((pid = waitpid(-1, &status, WNOHANG | WUNTRACED | WCONTINUED)) > 0)
        jobs_mark_status(pid, status);
}

void job_wait(Job *j) {
    while (!job_is_completed(j) && !job_is_stopped(j)) {
        int status;
        pid_t pid = waitpid(-1, &status, WUNTRACED);
        if (pid < 0) {
            if (errno == EINTR) continue;
            /* ECHILD: nothing left to wait for; treat stragglers as finished. */
            for (size_t i = 0; i < j->nprocs; i++) j->procs[i].completed = 1;
            break;
        }
        jobs_mark_status(pid, status);
    }
}

void job_mark_running(Job *j) {
    for (size_t i = 0; i < j->nprocs; i++) j->procs[i].stopped = 0;
    j->notified = 0;
}

void job_signal(Job *j, int sig, int use_group) {
    if (use_group && j->pgid > 0) {
        kill(-j->pgid, sig);
        return;
    }
    for (size_t i = 0; i < j->nprocs; i++)
        if (!j->procs[i].completed) kill(j->procs[i].pid, sig);
}

static Job *last_job(int skip) {
    Job *found[2] = {NULL, NULL}; /* [0] = last, [1] = second to last */
    for (Job *j = head; j; j = j->next) {
        found[1] = found[0];
        found[0] = j;
    }
    return found[skip];
}

Job *job_find(const char *spec) {
    if (!spec || !strcmp(spec, "%%") || !strcmp(spec, "%+") || !strcmp(spec, "%"))
        return last_job(0);
    if (!strcmp(spec, "%-")) return last_job(1);
    const char *s = spec[0] == '%' ? spec + 1 : spec;
    char *end;
    long id = strtol(s, &end, 10);
    if (*s && *end == '\0') {
        for (Job *j = head; j; j = j->next)
            if (j->id == id) return j;
        return NULL;
    }
    if (spec[0] != '%') return NULL;
    Job *match = NULL;
    for (Job *j = head; j; j = j->next)
        if (!strncmp(j->cmdline, s, strlen(s))) match = j;
    return match;
}

static const char *job_state(const Job *j, char *buf, size_t len) {
    if (job_is_completed(j)) {
        int code = job_exit_status(j);
        if (code == 0) return "Done";
        if (code > 128)
            snprintf(buf, len, "Killed(%d)", code - 128);
        else
            snprintf(buf, len, "Exit %d", code);
        return buf;
    }
    return job_is_stopped(j) ? "Stopped" : "Running";
}

void job_print(FILE *out, const Job *j) {
    char buf[32];
    char mark = j == last_job(0) ? '+' : j == last_job(1) ? '-' : ' ';
    fprintf(out, "[%d]%c  %-22s %s\n", j->id, mark, job_state(j, buf, sizeof buf), j->cmdline);
}

void jobs_notify(FILE *out, int verbose) {
    Job *j = head;
    while (j) {
        Job *next = j->next;
        if (job_is_completed(j)) {
            if (verbose && j->background) job_print(out, j);
            job_remove(j);
        } else if (job_is_stopped(j) && !j->notified) {
            if (verbose) job_print(out, j);
            j->notified = 1;
        }
        j = next;
    }
}

/*
 * exec.h - running parsed command lists: fork/exec, pipes, redirection and
 * foreground/background job handling.
 */
#ifndef MSH_EXEC_H
#define MSH_EXEC_H

#include "jobs.h"
#include "parser.h"

/* Runs every pipeline in order, honouring && / || / &. Returns the final $?. */
int execute_list(const CommandList *list);

/*
 * Gives the terminal to j and waits until it finishes or stops. If cont is
 * set the job is sent SIGCONT first (used by `fg`). Returns its exit status.
 */
int exec_wait_foreground(Job *j, int cont);

/* Resumes a stopped job without giving it the terminal (used by `bg`). */
void exec_continue_background(Job *j);

#endif

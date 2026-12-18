# 117 · Unix Shell

`msh` is a small but real Unix shell written in C11 against POSIX, with no dependencies.
It runs pipelines, handles file redirection, chains commands with `&&`, `||`, `;` and `&`,
expands variables and quotes, and has full **job control**: Ctrl-Z suspends the foreground
job, and `jobs`, `fg` and `bg` move it between foreground and background.

```
msh:~$ echo "hello, $USER" | tr a-z A-Z
HELLO, OMAR
msh:~$ ls /nope 2>&1 | wc -l
1
msh:~$ false && echo no || echo "fallback ($?)"
fallback (1)
msh:~$ sleep 30
^Z
[1]+  Stopped                sleep 30
msh:~$ sleep 5 &
[2] 48211
msh:~$ jobs
[1]-  Stopped                sleep 30
[2]+  Running                sleep 5 &
msh:~$ fg %1
sleep 30
^C
msh:~$ echo $?
130
```

## Build, run, test

Needs a C11 compiler, `make` and a POSIX system (Linux or macOS). The job-control tests
need Python 3.

```sh
make                 # builds ./msh
./msh                # interactive shell
./msh script.msh     # run a script, one line at a time
./msh -c 'ls | wc -l'

make test            # unit + integration + job-control tests
make sanitize        # the same suite under AddressSanitizer and UBSan
make valgrind        # a leak check of a sample command line
```

The suite has three layers:

| Suite | File | What it covers |
|---|---|---|
| Unit (108 checks) | `tests/test_units.c` | Lexer tokens, word expansion rules, parser structure and syntax errors |
| Integration (64 cases) | `tests/integration.sh` | Runs `msh -c` and compares stdout and exit codes: quoting, variables, `&&`/`||`, pipes, every redirection, builtins, background jobs, script and stdin modes |
| Job control (6 scenarios) | `tests/test_job_control.py` | Starts msh in a pseudo-terminal and sends real Ctrl-Z and Ctrl-C keystrokes to test `fg`, `bg`, `jobs`, and how pipelines are stopped and resumed as one job |

## Features

| Feature | Syntax |
|---|---|
| Pipelines | `a \| b \| c` (the exit status is the last command's) |
| Redirection | `< in`, `> out`, `>> log`, `2> err`, `2>&1`, `n>file` for any descriptor |
| Lists | `a ; b`, `a && b`, `a \|\| b`, `a & b` |
| Quoting | `'literal'`, `"with $vars"`, `\c` |
| Expansion | `$NAME`, `${NAME}`, `$?`, `$$`, `~`, `~/path` |
| Assignments | `X=1` (shell), `X=1 cmd` (only that command's environment) |
| Comments | `# ...` at the start of a word |
| Builtins | `cd [dir\|-]`, `pwd`, `exit [n]`, `export`, `unset`, `jobs`, `fg`, `bg`, `wait`, `help` |
| Job specs | `%1`, `%%`/`%+` (current), `%-` (previous), `%sle` (command prefix) |

## How it works

```
line ──► lexer ──► parser ──► executor ─┬─► builtin (in the shell process)
        tokens    pipelines    expand    └─► fork + exec per command ──► job table
```

| File | Role |
|---|---|
| `src/lexer.c` | Splits input into words and operators (`\|`, `&&`, `2>>`, `>&`…). Words stay *raw*, with their quotes still in them. |
| `src/expand.c` | Quote removal plus tilde and `$` expansion, applied to each word just before its command runs |
| `src/parser.c` | Recursive descent into `CommandList → Pipeline → Command`, with redirections attached to each command |
| `src/exec.c` | Pipes, `fork`/`execvp`, redirections, process groups, foreground handoff |
| `src/jobs.c` | Job table, `waitpid` bookkeeping, job specs and status reports |
| `src/builtins.c` | Builtins that must change the shell's own state |
| `src/shell.c`, `src/main.c` | Terminal setup, the read–eval loop, and the `-c` and script modes |

## Key CS concepts

- **Process creation.** Each command is `fork()`ed, rewires its file descriptors with
  `dup2()`, then replaces itself with `execvp()`. A failed exec gives 127 (not found) or
  126 (not executable), as in POSIX shells.
- **Pipes and descriptor hygiene.** An *n*-stage pipeline needs *n−1* `pipe()`s. The
  parent closes each write end once the child that uses it has been forked. If it kept one
  open, the reader would never see EOF and the pipeline would hang. Output is flushed before
  `fork()` so stdio buffers are not duplicated.
- **Redirection order.** Redirections run left to right after the pipe is wired, so
  `ls /nope 2>&1 | wc -l` counts the error but `2>&1 > file` does not. The integration tests
  check this.
- **Builtins must run in-process.** A child cannot change its parent's working directory or
  environment, so a lone `cd` runs inside the shell. Its redirections are applied around
  it with saved descriptors (`F_DUPFD_CLOEXEC`) and then restored. Inside a pipeline a
  builtin runs in a child like any other command, so `cd / | true` leaves the shell where
  it was, matching `sh`.
- **Job control: process groups, sessions and the terminal.** Every pipeline becomes its
  own process group (`setpgid` is called in both the parent and the child to avoid a
  race). The terminal's foreground group is set with `tcsetpgrp`, so the kernel delivers
  Ctrl-C and Ctrl-Z to the job and not to the shell. The shell ignores `SIGINT`, `SIGTSTP`,
  `SIGTTOU` and `SIGTTIN`, and children reset them to the defaults before `exec`. `fg`
  hands the terminal back to a job and sends it `SIGCONT`. The shell also saves and
  restores the terminal settings (`termios`) around foreground jobs.
- **Reaping without signal handlers.** `waitpid(-1, …, WUNTRACED | WCONTINUED | WNOHANG)`
  runs before each prompt, and the shell blocks in `waitpid` while a foreground job runs.
  All job-table changes therefore happen on the main path, so there are no async-signal-safety
  problems and no lost `SIGCHLD`s.
- **Lexing vs. expansion.** Expansion happens when a command runs, not when its line is
  read. So `cd /tmp; echo $PWD` and `false; echo $?` see what the earlier command did.
- **Left-associative `&&`/`||`.** When a pipeline is skipped, `$?` keeps its value. That
  makes `false && a || b` run `b`, as in POSIX.

## Limitations (by design)

msh is a teaching shell, not a POSIX `sh` replacement. It does not support control flow
(`if`, `while`, functions), subshells `( … )`, command substitution `$( … )`, globbing
(`*.c` is passed through literally) or here-docs. Unquoted variables are **not**
word-split: `$X` always gives one argument, as in zsh. Scripts are run one line at a time,
so a single command cannot span lines except after `|`, `&&` or `||` on the same `-c` string.

## Possible extensions

- Glob expansion (`*`, `?`, `[a-z]`) with `glob(3)` or a hand-written matcher
- Command substitution `$(…)` by running a sub-parse in a child and reading the pipe
- Subshells and `{ …; }` groups: add a `Group` node to the parser's AST
- Line editing and history via a raw-mode `termios` editor (arrow keys, Ctrl-R)
- `if`/`while`/`for`, turning the pipeline list into a full AST interpreter
- `SIGCHLD`-driven notifications with a self-pipe, so "Done" appears without waiting for
  the next prompt

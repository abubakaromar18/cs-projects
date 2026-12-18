#!/usr/bin/env python3
"""Interactive job-control tests.

Job control only switches on when msh reads from a terminal, so this test
runs the shell inside a pseudo-terminal (the same mechanism `ssh` and
terminal emulators use) and types at it: Ctrl-Z, Ctrl-C, fg, bg, jobs.

Usage: python3 tests/test_job_control.py ./msh
"""
import os
import pty
import re
import select
import signal
import sys
import time

PROMPT = re.compile(rb"msh:[^\r\n]*\$ $")


class Session:
    def __init__(self, shell):
        env = dict(os.environ, HOME="/tmp", TERM="dumb")
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execve(shell, [shell], env)
        self.buf = b""

    def read_until(self, pattern, timeout=5.0):
        """Read output until the regex matches the buffer; return everything read."""
        regex = re.compile(pattern) if isinstance(pattern, bytes) else pattern
        deadline = time.time() + timeout
        while True:
            m = regex.search(self.buf)
            if m:
                out, self.buf = self.buf[: m.end()], self.buf[m.end():]
                return out
            remaining = deadline - time.time()
            if remaining <= 0:
                raise AssertionError(f"timed out waiting for {regex.pattern!r}; got {self.buf!r}")
            ready, _, _ = select.select([self.fd], [], [], remaining)
            if ready:
                try:
                    chunk = os.read(self.fd, 4096)
                except OSError:
                    chunk = b""
                if not chunk:
                    raise AssertionError(f"shell exited; output so far {self.buf!r}")
                self.buf += chunk

    def prompt(self):
        return self.read_until(PROMPT)

    def send(self, data):
        os.write(self.fd, data if isinstance(data, bytes) else data.encode())

    def run(self, line):
        """Type a command and return its output up to the next prompt."""
        self.send(line + "\n")
        return self.prompt()

    def close(self):
        try:
            self.send("exit\n")
            _, status = os.waitpid(self.pid, 0)
            return os.waitstatus_to_exitcode(status)
        finally:
            os.close(self.fd)


TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


@test
def ctrl_z_stops_and_fg_resumes(sh):
    sh.send("sleep 30\n")
    time.sleep(0.3)
    sh.send(b"\x1a")  # Ctrl-Z
    out = sh.prompt()
    assert b"Stopped" in out and b"sleep 30" in out, out
    out = sh.run("jobs")
    assert re.search(rb"\[1\]\+\s+Stopped\s+sleep 30", out), out
    # The shell must still be usable while the job is stopped.
    assert b"still here" in sh.run("echo still here")
    sh.send("fg\n")
    sh.read_until(rb"sleep 30")
    time.sleep(0.3)
    sh.send(b"\x03")  # Ctrl-C kills the resumed foreground job, not the shell
    sh.prompt()
    out = sh.run("echo $?")
    assert b"130" in out, out
    assert b"Stopped" not in sh.run("jobs")


@test
def bg_continues_stopped_job(sh):
    sh.send("sh -c 'sleep 0.5; echo bg-finished'\n")
    time.sleep(0.2)
    sh.send(b"\x1a")
    sh.prompt()
    out = sh.run("bg")
    assert b"[1]+" in out and b"&" in out, out
    out = sh.run("jobs")
    assert b"Running" in out, out
    time.sleep(0.8)
    out = sh.run("echo tick")
    assert b"bg-finished" in out, out
    assert re.search(rb"\[1\]\+\s+Done", out), out


@test
def background_job_notification(sh):
    out = sh.run("sleep 0.2 &")
    assert re.search(rb"\[1\] \d+", out), out
    time.sleep(0.5)
    out = sh.run("echo next")
    assert re.search(rb"\[1\]\+\s+Done\s+sleep 0.2 &", out), out


@test
def ctrl_c_at_prompt_does_not_kill_shell(sh):
    sh.send(b"\x03")
    time.sleep(0.2)
    out = sh.run("echo alive")
    assert b"alive" in out, out


@test
def pipeline_is_one_job(sh):
    sh.send("sleep 30 | cat\n")
    time.sleep(0.3)
    sh.send(b"\x1a")
    out = sh.prompt()
    assert b"Stopped" in out and b"sleep 30 | cat" in out, out
    sh.send("fg %1\n")
    sh.read_until(rb"sleep 30 \| cat")
    time.sleep(0.2)
    sh.send(b"\x03")
    sh.prompt()
    assert b"[" not in sh.run("jobs")


@test
def several_stopped_jobs(sh):
    for n in ("31", "32"):
        sh.send(f"sleep {n}\n")
        time.sleep(0.3)
        sh.send(b"\x1a")
        sh.prompt()
    out = sh.run("jobs")
    assert re.search(rb"\[1\]-\s+Stopped\s+sleep 31", out), out
    assert re.search(rb"\[2\]\+\s+Stopped\s+sleep 32", out), out
    for spec in ("%1", "%+"):
        sh.send(f"fg {spec}\n")
        sh.read_until(rb"sleep 3[12]")
        time.sleep(0.2)
        sh.send(b"\x03")
        sh.prompt()
    assert b"Stopped" not in sh.run("jobs")


def main():
    shell = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "./msh")
    failed = 0
    for fn in TESTS:
        sh = Session(shell)
        try:
            sh.prompt()
            fn(sh)
            code = sh.close()
            assert code == 0, f"shell exit status {code}"
            print(f"ok   {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {fn.__name__}: {e}")
            try:
                os.kill(sh.pid, signal.SIGKILL)
                os.waitpid(sh.pid, 0)
            except OSError:
                pass
    print(f"job control tests: {len(TESTS) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

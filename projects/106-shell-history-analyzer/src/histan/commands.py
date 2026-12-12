"""Lexical analysis of a command line.

A history line like ``sudo -E apt update && FOO=1 make -j8 | tee log`` really
contains three *simple commands* (``apt``, ``make``, ``tee``).  To count what
the user actually runs we:

1. split the line into segments on unquoted control operators
   (``|``, ``||``, ``&&``, ``;``, ``&``) with a small quote-aware scanner;
2. tokenize each segment with :mod:`shlex` (falling back to whitespace
   splitting when quotes are unbalanced, which happens in real histories);
3. strip "wrapper" prefixes – ``VAR=value`` assignments and launchers such as
   ``sudo``, ``time``, ``nohup`` – to find the real program name.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass

#: Commands that just run another command; we look past them.
WRAPPERS = {"sudo", "doas", "time", "nohup", "nice", "exec", "command", "builtin", "env", "xargs", "watch"}

#: Programs whose first non-flag argument is a meaningful subcommand.
SUBCOMMAND_TOOLS = {
    "git", "docker", "kubectl", "npm", "pnpm", "yarn", "cargo", "go", "pip", "pip3",
    "systemctl", "brew", "apt", "apt-get", "dnf", "terraform", "helm", "gh", "poetry",
    "conda", "make", "uv", "podman", "aws", "gcloud", "dotnet", "rustup",
}

ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
OPERATORS = ("&&", "||", "|", ";", "&")


@dataclass(frozen=True)
class SimpleCommand:
    program: str
    args: tuple[str, ...]

    @property
    def subcommand(self) -> str | None:
        """``git commit -m x`` -> ``commit``; None if not applicable."""
        if self.program not in SUBCOMMAND_TOOLS:
            return None
        for arg in self.args:
            if not arg.startswith("-"):
                return arg
        return None

    @property
    def label(self) -> str:
        """Program plus subcommand when it has one, e.g. ``git push``."""
        sub = self.subcommand
        return f"{self.program} {sub}" if sub else self.program


def split_segments(line: str) -> tuple[list[str], list[str]]:
    """Split ``line`` on unquoted control operators.

    Returns ``(segments, operators)`` where ``operators[i]`` joins
    ``segments[i]`` and ``segments[i + 1]``.  Quotes and backslash escapes are
    respected so ``echo "a | b"`` stays a single segment.
    """
    segments: list[str] = []
    operators: list[str] = []
    current: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            current.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(line):
                current.append(line[i + 1])
                i += 1
            elif ch == quote:
                quote = None
        elif ch == "\\" and i + 1 < len(line):
            current.append(line[i : i + 2])
            i += 1
        elif ch in "'\"":
            quote = ch
            current.append(ch)
        elif ch == "#" and (i == 0 or line[i - 1].isspace()):
            break  # rest of the line is a comment
        else:
            op = next((o for o in OPERATORS if line.startswith(o, i)), None)
            # "2>&1" / ">&" are redirections, not the background operator.
            if op == "&" and i > 0 and line[i - 1] in "<>":
                op = None
            if op:
                segments.append("".join(current).strip())
                operators.append(op)
                current = []
                i += len(op)
                continue
            current.append(ch)
        i += 1
    segments.append("".join(current).strip())
    # Drop empty segments (e.g. trailing "&") along with their operator.
    cleaned, ops = [], []
    for idx, seg in enumerate(segments):
        if seg:
            if cleaned and idx - 1 < len(operators):
                ops.append(operators[idx - 1])
            cleaned.append(seg)
    return cleaned, ops


def tokenize(segment: str) -> list[str]:
    """shlex-split ``segment``, degrading gracefully on malformed quoting."""
    try:
        return shlex.split(segment, comments=False, posix=True)
    except ValueError:
        return segment.split()


def strip_wrappers(tokens: list[str]) -> list[str]:
    """Remove env assignments and launcher commands from the front."""
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if ASSIGNMENT.match(tok):
            i += 1
        elif tok.rsplit("/", 1)[-1] in WRAPPERS:  # also /usr/bin/env
            i += 1
            # Skip the wrapper's own flags (sudo -E -u root, nice -n 10 ...).
            while i < len(tokens) and tokens[i].startswith("-"):
                flag = tokens[i]
                i += 1
                if flag in {"-u", "-n", "-g", "-C"} and i < len(tokens):
                    i += 1  # flag takes a value
        else:
            break
    return tokens[i:]


def parse_simple_commands(line: str) -> list[SimpleCommand]:
    """All simple commands in a history line, in order."""
    result: list[SimpleCommand] = []
    for seg in split_segments(line)[0]:
        tokens = strip_wrappers(tokenize(seg))
        if not tokens:
            continue
        program = tokens[0].rsplit("/", 1)[-1]  # /usr/bin/ls -> ls
        if program in {"(", "{", "}", ")"} or not program:
            continue
        result.append(SimpleCommand(program, tuple(tokens[1:])))
    return result


def is_pipeline(line: str) -> bool:
    return "|" in split_segments(line)[1]

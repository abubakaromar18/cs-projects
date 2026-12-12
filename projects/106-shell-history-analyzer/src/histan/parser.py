"""Parsers for the history formats written by bash, zsh and fish.

Each shell stores history differently:

* **bash** – one command per line.  When ``HISTTIMEFORMAT`` is set, each
  command is preceded by a comment line holding a Unix timestamp::

      #1700000000
      git status

* **zsh** (``EXTENDED_HISTORY``) – ``: <start>:<duration>;<command>``.
  Multi-line commands are continued with a trailing backslash.  Plain zsh
  history (no extended option) looks just like plain bash history.

* **fish** – a tiny YAML subset::

      - cmd: git status
        when: 1700000000

The public entry point is :func:`parse_history`, which sniffs the format when
it isn't given explicitly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Optional

ZSH_EXTENDED = re.compile(r"^: (\d+):(\d+);(.*)$")
BASH_TIMESTAMP = re.compile(r"^#(\d{9,11})$")
FISH_CMD = re.compile(r"^- cmd: (.*)$")
FISH_WHEN = re.compile(r"^\s+when: (\d+)$")

FORMATS = ("bash", "zsh", "fish")


@dataclass(frozen=True)
class HistoryEntry:
    """A single command the user typed, with an optional time it ran."""

    command: str
    timestamp: Optional[datetime] = None
    duration: Optional[int] = None  # seconds; only zsh records this


def detect_format(lines: list[str]) -> str:
    """Guess the history format by looking at the first meaningful lines."""
    for line in lines[:200]:
        if ZSH_EXTENDED.match(line):
            return "zsh"
        if FISH_CMD.match(line):
            return "fish"
        if BASH_TIMESTAMP.match(line):
            return "bash"
    return "bash"  # plain one-command-per-line is the common denominator


def _ts(value: str) -> Optional[datetime]:
    """Convert a Unix-epoch string to a local datetime, ignoring garbage."""
    try:
        return datetime.fromtimestamp(int(value))
    except (ValueError, OverflowError, OSError):
        return None


def parse_bash(lines: Iterable[str]) -> list[HistoryEntry]:
    entries: list[HistoryEntry] = []
    pending_ts: Optional[datetime] = None
    for raw in lines:
        line = raw.rstrip("\n")
        m = BASH_TIMESTAMP.match(line)
        if m:
            pending_ts = _ts(m.group(1))
            continue
        if line.strip():
            entries.append(HistoryEntry(line.strip(), pending_ts))
        pending_ts = None  # a timestamp applies to exactly one command
    return entries


def parse_zsh(lines: Iterable[str]) -> list[HistoryEntry]:
    entries: list[HistoryEntry] = []
    buffer: list[str] = []
    meta: tuple[Optional[datetime], Optional[int]] = (None, None)

    def flush() -> None:
        if buffer:
            cmd = "\n".join(buffer).strip()
            if cmd:
                entries.append(HistoryEntry(cmd, meta[0], meta[1]))
            buffer.clear()

    continuing = False
    for raw in lines:
        line = raw.rstrip("\n")
        if not continuing:
            flush()
            m = ZSH_EXTENDED.match(line)
            if m:
                meta = (_ts(m.group(1)), int(m.group(2)))
                line = m.group(3)
            else:
                meta = (None, None)
        # A trailing backslash means the command continues on the next line.
        continuing = line.endswith("\\")
        buffer.append(line[:-1] if continuing else line)
    flush()
    return entries


def parse_fish(lines: Iterable[str]) -> list[HistoryEntry]:
    entries: list[HistoryEntry] = []
    cmd: Optional[str] = None
    when: Optional[datetime] = None

    def flush() -> None:
        if cmd and cmd.strip():
            entries.append(HistoryEntry(_unescape_fish(cmd).strip(), when))

    for raw in lines:
        line = raw.rstrip("\n")
        m = FISH_CMD.match(line)
        if m:
            flush()
            cmd, when = m.group(1), None
            continue
        m = FISH_WHEN.match(line)
        if m and cmd is not None:
            when = _ts(m.group(1))
    flush()
    return entries


def _unescape_fish(cmd: str) -> str:
    # fish escapes newlines and backslashes inside the cmd field.
    return cmd.replace("\\n", "\n").replace("\\\\", "\\")


_PARSERS = {"bash": parse_bash, "zsh": parse_zsh, "fish": parse_fish}


def parse_history(text: str, fmt: Optional[str] = None) -> list[HistoryEntry]:
    """Parse history ``text``; ``fmt`` is one of ``FORMATS`` or None to sniff."""
    lines = text.splitlines()
    fmt = fmt or detect_format(lines)
    if fmt not in _PARSERS:
        raise ValueError(f"unknown history format {fmt!r}; expected one of {FORMATS}")
    return _PARSERS[fmt](lines)

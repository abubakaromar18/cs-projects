"""Aggregate statistics over parsed history entries."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Sequence

from .commands import is_pipeline, parse_simple_commands
from .parser import HistoryEntry

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# Things that look like credentials typed on the command line.  We never want
# to echo these back in a report that might be pasted somewhere.
_SECRET_PATTERNS = [
    re.compile(r"(?i)\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|ACCESS_KEY)[A-Z0-9_]*)=(\S+)"),
    re.compile(r"(?i)(--?(?:password|token|secret|api-key|apikey)(?:=|\s+))(\S+)"),
    re.compile(r"(https?://[^:/\s]+:)([^@\s]+)(@)"),
    re.compile(r"(?i)(authorization:\s*bearer\s+)(\S+)"),
]


def redact(command: str) -> str:
    """Replace likely secrets in ``command`` with ``***``."""
    out = _SECRET_PATTERNS[0].sub(lambda m: f"{m.group(1)}=***", command)
    out = _SECRET_PATTERNS[1].sub(lambda m: f"{m.group(1)}***", out)
    out = _SECRET_PATTERNS[2].sub(lambda m: f"{m.group(1)}***{m.group(3)}", out)
    out = _SECRET_PATTERNS[3].sub(lambda m: f"{m.group(1)}***", out)
    return out


@dataclass
class HistoryStats:
    total: int = 0
    unique: int = 0
    timestamped: int = 0
    pipelines: int = 0
    lines: Counter = field(default_factory=Counter)      # full command lines
    programs: Counter = field(default_factory=Counter)   # e.g. "git"
    labels: Counter = field(default_factory=Counter)     # e.g. "git commit"
    hours: list[int] = field(default_factory=lambda: [0] * 24)
    weekdays: list[int] = field(default_factory=lambda: [0] * 7)
    days: Counter = field(default_factory=Counter)       # date -> count
    first: date | None = None
    last: date | None = None

    @property
    def entropy(self) -> float:
        """Shannon entropy (bits) of the program distribution.

        Low entropy means a few tools dominate; high entropy means the user
        spreads their time across many programs.
        """
        n = sum(self.programs.values())
        if not n:
            return 0.0
        return -sum((c / n) * math.log2(c / n) for c in self.programs.values())

    @property
    def peak_hour(self) -> int | None:
        return max(range(24), key=self.hours.__getitem__) if any(self.hours) else None

    @property
    def busiest_day(self) -> tuple[date, int] | None:
        return self.days.most_common(1)[0] if self.days else None


def compute_stats(entries: Sequence[HistoryEntry]) -> HistoryStats:
    s = HistoryStats(total=len(entries))
    for e in entries:
        s.lines[e.command] += 1
        if is_pipeline(e.command):
            s.pipelines += 1
        for cmd in parse_simple_commands(e.command):
            s.programs[cmd.program] += 1
            s.labels[cmd.label] += 1
        if e.timestamp is not None:
            ts = e.timestamp
            s.timestamped += 1
            s.hours[ts.hour] += 1
            s.weekdays[ts.weekday()] += 1
            d = ts.date()
            s.days[d] += 1
            s.first = d if s.first is None else min(s.first, d)
            s.last = d if s.last is None else max(s.last, d)
    s.unique = len(s.lines)
    return s


def time_of_day_bucket(hour: int) -> str:
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "night"


def sessions(entries: Sequence[HistoryEntry], gap_minutes: int = 30) -> list[list[HistoryEntry]]:
    """Group timestamped entries into work sessions separated by idle gaps."""
    timed = sorted((e for e in entries if e.timestamp), key=lambda e: e.timestamp)
    groups: list[list[HistoryEntry]] = []
    for e in timed:
        if groups and (e.timestamp - groups[-1][-1].timestamp).total_seconds() <= gap_minutes * 60:
            groups[-1].append(e)
        else:
            groups.append([e])
    return groups

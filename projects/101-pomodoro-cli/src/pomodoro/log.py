"""Append-only session log stored as JSON Lines, plus statistics over it.

JSON Lines (one JSON object per line) suits a log well: appending is a single
write, a crash can at worst truncate the final line, and a corrupt line can be
skipped without losing the rest of the file.
"""

from __future__ import annotations

import json
import os
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, Iterator


def default_log_path() -> Path:
    """Respect $POMODORO_LOG, then XDG_DATA_HOME, then ~/.local/share."""
    if env := os.environ.get("POMODORO_LOG"):
        return Path(env).expanduser()
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "pomodoro" / "log.jsonl"


@dataclass(frozen=True)
class Entry:
    started: datetime
    phase: str  # Phase value: "work", "short_break", "long_break"
    planned_seconds: float
    actual_seconds: float
    completed: bool
    tag: str = ""

    def to_json(self) -> str:
        data = asdict(self)
        data["started"] = self.started.isoformat(timespec="seconds")
        data["planned_seconds"] = round(self.planned_seconds, 1)
        data["actual_seconds"] = round(self.actual_seconds, 1)
        return json.dumps(data, sort_keys=True)

    @classmethod
    def from_json(cls, line: str) -> "Entry":
        data = json.loads(line)
        return cls(
            started=datetime.fromisoformat(data["started"]),
            phase=str(data["phase"]),
            planned_seconds=float(data["planned_seconds"]),
            actual_seconds=float(data["actual_seconds"]),
            completed=bool(data["completed"]),
            tag=str(data.get("tag", "")),
        )


class SessionLog:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def append(self, entry: Entry) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(entry.to_json() + "\n")

    def entries(self) -> Iterator[Entry]:
        """Yield every well-formed entry; malformed lines are skipped."""
        if not self.path.exists():
            return
        with self.path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield Entry.from_json(line)
                except (ValueError, KeyError, TypeError):
                    continue


@dataclass(frozen=True)
class Stats:
    pomodoros: int
    focus_minutes: float
    interrupted: int
    by_day: dict[date, int]
    by_tag: dict[str, int]
    current_streak: int
    longest_streak: int

    @property
    def completion_rate(self) -> float:
        attempts = self.pomodoros + self.interrupted
        return self.pomodoros / attempts if attempts else 0.0


def day_streaks(days: Iterable[date], today: date) -> tuple[int, int]:
    """Return (current, longest) runs of consecutive days with activity.

    The current streak still counts if today has no session yet but yesterday
    did, so it does not reset to zero first thing in the morning.
    """
    unique = sorted(set(days))
    if not unique:
        return 0, 0
    longest = run = 1
    for prev, cur in zip(unique, unique[1:]):
        run = run + 1 if cur - prev == timedelta(days=1) else 1
        longest = max(longest, run)

    present = set(unique)
    anchor = today if today in present else today - timedelta(days=1)
    current = 0
    while anchor in present:
        current += 1
        anchor -= timedelta(days=1)
    return current, longest


def compute_stats(entries: Iterable[Entry], today: date | None = None, since: date | None = None) -> Stats:
    today = today or date.today()
    work = [e for e in entries if e.phase == "work" and (since is None or e.started.date() >= since)]
    done = [e for e in work if e.completed]
    by_day: dict[date, int] = defaultdict(int)
    for e in done:
        by_day[e.started.date()] += 1
    current, longest = day_streaks(by_day.keys(), today)
    return Stats(
        pomodoros=len(done),
        focus_minutes=sum(e.actual_seconds for e in work) / 60.0,
        interrupted=len(work) - len(done),
        by_day=dict(sorted(by_day.items())),
        by_tag=dict(Counter(e.tag or "(untagged)" for e in done).most_common()),
        current_streak=current,
        longest_streak=longest,
    )

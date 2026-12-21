"""Schedules: turn a DAG's `schedule` into a sequence of logical run dates.

Like Airflow, each run is identified by a *logical date* (a.k.a. execution
date): the start of the data interval it processes. A daily DAG's run for
2024-01-01 covers [2024-01-01, 2024-01-02).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Iterator

PRESETS = {
    "@hourly": timedelta(hours=1),
    "@daily": timedelta(days=1),
    "@weekly": timedelta(weeks=1),
}


def as_datetime(d: date | datetime) -> datetime:
    """Normalise dates to midnight datetimes so arithmetic is uniform."""
    if isinstance(d, datetime):
        return d
    return datetime(d.year, d.month, d.day)


@dataclass(frozen=True)
class Schedule:
    """A fixed-interval schedule (or None for manually-triggered DAGs)."""

    interval: timedelta | None
    monthly: bool = False

    @classmethod
    def parse(cls, spec: str | timedelta | None) -> "Schedule":
        if spec is None or spec == "@once" or spec == "None":
            return cls(None)
        if isinstance(spec, timedelta):
            if spec <= timedelta(0):
                raise ValueError("schedule interval must be positive")
            return cls(spec)
        if spec == "@monthly":
            return cls(None, monthly=True)
        if spec in PRESETS:
            return cls(PRESETS[spec])
        raise ValueError(f"unsupported schedule {spec!r}; use @hourly/@daily/@weekly/@monthly or a timedelta")

    @property
    def is_manual(self) -> bool:
        return self.interval is None and not self.monthly

    def following(self, logical: datetime) -> datetime:
        """The next logical date after `logical` (= end of its data interval)."""
        if self.monthly:
            y, m = (logical.year + 1, 1) if logical.month == 12 else (logical.year, logical.month + 1)
            return logical.replace(year=y, month=m, day=1)
        if self.interval is None:
            raise ValueError("manual DAGs have no next interval")
        return logical + self.interval

    def data_interval(self, logical: datetime) -> tuple[datetime, datetime]:
        return logical, self.following(logical)

    def _first(self, start: date | datetime) -> datetime:
        cur = as_datetime(start)
        if self.monthly:
            cur = cur.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return cur

    def run_dates(self, start: date | datetime, end: date | datetime) -> Iterator[datetime]:
        """Every logical date in [start, end] (inclusive) -- what a backfill covers."""
        if self.is_manual:
            return
        cur, stop = self._first(start), as_datetime(end)
        while cur <= stop:
            yield cur
            cur = self.following(cur)

    def due_runs(self, start: date | datetime, now: datetime) -> Iterator[datetime]:
        """Logical dates whose data interval has fully *closed* by `now`.

        A scheduler only triggers a run once its interval is over, because
        only then is all the data for that interval available.
        """
        if self.is_manual:
            return
        cur = self._first(start)
        while self.following(cur) <= now:
            yield cur
            cur = self.following(cur)

"""A countdown timer that can be paused, resumed and cancelled.

Time is read from an injectable *monotonic* clock rather than the wall clock,
so the timer is immune to NTP adjustments and daylight-saving jumps, and tests
can drive it with a fake clock that advances instantly.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

Clock = Callable[[], float]


class TimerState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"
    CANCELLED = "cancelled"


class TimerError(RuntimeError):
    """Raised on an invalid state transition (e.g. pausing a paused timer)."""


@dataclass
class Countdown:
    duration: float
    clock: Clock = field(default=time.monotonic)
    state: TimerState = TimerState.IDLE
    _started_at: float = 0.0
    _accumulated: float = 0.0  # running time banked before the latest pause

    def __post_init__(self) -> None:
        if self.duration <= 0:
            raise ValueError("duration must be positive")

    # --- transitions -------------------------------------------------------
    def start(self) -> None:
        self._require(TimerState.IDLE)
        self._started_at = self.clock()
        self.state = TimerState.RUNNING

    def pause(self) -> None:
        self._require(TimerState.RUNNING)
        self._accumulated += self.clock() - self._started_at
        self.state = TimerState.PAUSED

    def resume(self) -> None:
        self._require(TimerState.PAUSED)
        self._started_at = self.clock()
        self.state = TimerState.RUNNING

    def toggle(self) -> None:
        if self.state is TimerState.RUNNING:
            self.pause()
        elif self.state is TimerState.PAUSED:
            self.resume()
        else:
            raise TimerError(f"cannot toggle a {self.state.value} timer")

    def cancel(self) -> None:
        if self.state in (TimerState.FINISHED, TimerState.CANCELLED):
            raise TimerError(f"timer already {self.state.value}")
        if self.state is TimerState.RUNNING:
            self._accumulated += self.clock() - self._started_at
        self.state = TimerState.CANCELLED

    # --- queries -----------------------------------------------------------
    @property
    def elapsed(self) -> float:
        extra = self.clock() - self._started_at if self.state is TimerState.RUNNING else 0.0
        return min(self.duration, self._accumulated + extra)

    @property
    def remaining(self) -> float:
        return self.duration - self.elapsed

    @property
    def progress(self) -> float:
        return self.elapsed / self.duration

    def poll(self) -> TimerState:
        """Update and return the state; flips RUNNING to FINISHED when time is up."""
        if self.state is TimerState.RUNNING and self.remaining <= 0:
            self._accumulated = self.duration
            self.state = TimerState.FINISHED
        return self.state

    def _require(self, expected: TimerState) -> None:
        if self.state is not expected:
            raise TimerError(f"expected {expected.value} timer, got {self.state.value}")


def format_clock(seconds: float) -> str:
    """Render seconds as MM:SS (or H:MM:SS past an hour), rounding up.

    Rounding up means the display reads 00:01 until the final second is gone,
    and 00:00 only once the timer has truly finished.
    """
    total = max(0, int(-(-seconds // 1)))  # ceil without importing math
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def progress_bar(fraction: float, width: int = 30) -> str:
    fraction = min(1.0, max(0.0, fraction))
    filled = int(round(fraction * width))
    return "[" + "#" * filled + "-" * (width - filled) + "]"

"""The Pomodoro cycle as a small, pure state machine.

The classic technique alternates focused work with breaks:

    work -> short -> work -> short -> work -> short -> work -> LONG -> ...

Every ``long_every``-th completed work block is followed by a long break
instead of a short one. Keeping this logic free of clocks and I/O means it
can be tested exhaustively and reused by any front end.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterator


class Phase(str, Enum):
    WORK = "work"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"

    @property
    def label(self) -> str:
        return {"work": "Focus", "short_break": "Short break", "long_break": "Long break"}[self.value]

    @property
    def is_break(self) -> bool:
        return self is not Phase.WORK


@dataclass(frozen=True)
class Config:
    """Durations in minutes (floats allowed, handy for demos and tests)."""

    work: float = 25
    short_break: float = 5
    long_break: float = 15
    long_every: int = 4

    def __post_init__(self) -> None:
        for name in ("work", "short_break", "long_break"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.long_every < 1:
            raise ValueError("long_every must be at least 1")

    def seconds(self, phase: Phase) -> float:
        minutes = {
            Phase.WORK: self.work,
            Phase.SHORT_BREAK: self.short_break,
            Phase.LONG_BREAK: self.long_break,
        }[phase]
        return minutes * 60.0


def next_phase(current: Phase, completed_work: int, config: Config) -> Phase:
    """Transition function.

    ``completed_work`` is the number of work blocks finished *including* the
    current one if ``current`` is WORK.
    """
    if current is Phase.WORK:
        if completed_work % config.long_every == 0:
            return Phase.LONG_BREAK
        return Phase.SHORT_BREAK
    return Phase.WORK


def plan(config: Config, work_blocks: int, skip_final_break: bool = True) -> Iterator[Phase]:
    """Yield the sequence of phases for ``work_blocks`` focus sessions.

    By default the break after the final work block is skipped, since you are
    done for now.
    """
    if work_blocks < 1:
        return
    phase = Phase.WORK
    done = 0
    while True:
        yield phase
        if phase is Phase.WORK:
            done += 1
            if done == work_blocks and skip_final_break:
                return
        elif done == work_blocks:
            return
        phase = next_phase(phase, done, config)

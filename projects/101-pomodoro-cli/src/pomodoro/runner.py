"""Drive a series of phases: tick the countdown, render it, react to keys.

All side effects (clock, sleep, keyboard, output, notifications, wall-clock
"now") are injected, which is what lets the test suite run a full four-block
Pomodoro cycle in milliseconds.
"""

from __future__ import annotations

import os
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterator, Protocol, TextIO

from .log import Entry, SessionLog
from .notify import Notifier
from .schedule import Config, Phase, plan
from .timer import Countdown, TimerState, format_clock, progress_bar

HELP_LINE = "keys: [p]ause/resume  [s]kip  [q]uit"


class KeySource(Protocol):
    def read(self) -> str | None:
        """Return a pending key press, or None without blocking."""


class NoKeys:
    """Used when stdin is not a terminal (pipes, CI)."""

    def read(self) -> str | None:
        return None


class ScriptedKeys:
    """Replays keys at given elapsed-time marks; used by tests and demos."""

    def __init__(self, clock: Callable[[], float], script: list[tuple[float, str]]) -> None:
        self.clock = clock
        self.start = clock()
        self.script = sorted(script)

    def read(self) -> str | None:
        if self.script and self.clock() - self.start >= self.script[0][0]:
            return self.script.pop(0)[1]
        return None


@contextmanager
def terminal_keys() -> Iterator[KeySource]:
    """Put a POSIX tty into cbreak mode so single key presses arrive unbuffered.

    The original terminal settings are always restored, even on Ctrl-C.
    """
    if os.name != "posix" or not sys.stdin.isatty():
        yield NoKeys()
        return
    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)

    class _TtyKeys:
        def read(self) -> str | None:
            ready, _, _ = select.select([fd], [], [], 0)
            return os.read(fd, 1).decode(errors="ignore") if ready else None

    try:
        tty.setcbreak(fd)
        yield _TtyKeys()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


class Quit(Exception):
    """Raised internally when the user asks to stop the whole session."""


@dataclass
class Runner:
    config: Config
    log: SessionLog
    notifier: Notifier
    out: TextIO = field(default_factory=lambda: sys.stdout)
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    now: Callable[[], datetime] = datetime.now
    tick: float = 0.25
    tag: str = ""
    interactive_render: bool = True  # redraw in place with \r

    def run(self, work_blocks: int, keys: KeySource | None = None) -> list[Entry]:
        keys = keys or NoKeys()
        entries: list[Entry] = []
        phases = list(plan(self.config, work_blocks))
        self.out.write(f"Pomodoro: {work_blocks} focus block(s). {HELP_LINE}\n")
        try:
            for index, phase in enumerate(phases):
                entries.append(self._run_phase(phase, keys))
                upcoming = phases[index + 1] if index + 1 < len(phases) else None
                self._announce(phase, entries[-1], upcoming)
        except (Quit, KeyboardInterrupt):
            self.out.write("\nSession stopped.\n")
        finished = sum(1 for e in entries if e.phase == Phase.WORK.value and e.completed)
        self.out.write(f"Done: {finished}/{work_blocks} pomodoro(s) completed.\n")
        return entries

    def _run_phase(self, phase: Phase, keys: KeySource) -> Entry:
        timer = Countdown(self.config.seconds(phase), clock=self.clock)
        started = self.now()
        timer.start()
        quitting = False
        try:
            while timer.poll() not in (TimerState.FINISHED, TimerState.CANCELLED):
                key = (keys.read() or "").lower()
                if key == "p":
                    timer.toggle()
                elif key == "s":
                    timer.cancel()
                    break
                elif key == "q":
                    timer.cancel()
                    quitting = True
                    break
                self._render(phase, timer)
                self.sleep(self.tick)
        except KeyboardInterrupt:
            if timer.state in (TimerState.RUNNING, TimerState.PAUSED):
                timer.cancel()
            quitting = True
        self._render(phase, timer, final=True)

        entry = Entry(
            started=started,
            phase=phase.value,
            planned_seconds=timer.duration,
            actual_seconds=timer.elapsed,
            completed=timer.state is TimerState.FINISHED,
            tag=self.tag if phase is Phase.WORK else "",
        )
        self.log.append(entry)  # log even interrupted phases: they are data too
        if quitting:
            raise Quit
        return entry

    def _render(self, phase: Phase, timer: Countdown, final: bool = False) -> None:
        status = {TimerState.PAUSED: " (paused)", TimerState.CANCELLED: " (skipped)"}.get(timer.state, "")
        line = f"{phase.label:<12} {progress_bar(timer.progress)} {format_clock(timer.remaining)}{status}"
        if self.interactive_render:
            self.out.write("\r\033[K" + line + ("\n" if final else ""))
        elif final:
            self.out.write(line + "\n")
        self.out.flush()

    def _announce(self, phase: Phase, entry: Entry, upcoming: Phase | None) -> None:
        if not entry.completed:
            return
        if upcoming is None:
            self.notifier("Pomodoro complete", "All focus blocks done. Nice work!")
        elif phase is Phase.WORK:
            self.notifier("Time for a break", f"{upcoming.label}: {format_clock(self.config.seconds(upcoming))}")
        else:
            self.notifier("Back to work", f"Focus for {format_clock(self.config.seconds(Phase.WORK))}")

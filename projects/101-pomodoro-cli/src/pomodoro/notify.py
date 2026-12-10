"""Best-effort desktop notifications.

Each platform has its own mechanism, so we probe for a backend and fall back
to the terminal bell. Notification failures must never crash the timer.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from typing import Callable, Protocol, TextIO


class Notifier(Protocol):
    def __call__(self, title: str, message: str) -> None: ...


def _applescript_quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def build_command(title: str, message: str, platform: str, which: Callable[[str], str | None]) -> list[str] | None:
    """Return the argv for a native notification, or None if none is available.

    Arguments are passed as a list (never through a shell), so titles and
    messages cannot inject commands.
    """
    if platform == "darwin" and which("osascript"):
        script = f"display notification {_applescript_quote(message)} with title {_applescript_quote(title)}"
        return ["osascript", "-e", script]
    if platform.startswith("linux") and which("notify-send"):
        return ["notify-send", "--app-name=pomodoro", title, message]
    return None


class DesktopNotifier:
    def __init__(self, stream: TextIO | None = None, bell: bool = True,
                 platform: str = sys.platform, which: Callable[[str], str | None] = shutil.which,
                 runner: Callable[..., object] = subprocess.run) -> None:
        self.stream = stream or sys.stdout
        self.bell = bell
        self.platform = platform
        self.which = which
        self.runner = runner

    def __call__(self, title: str, message: str) -> None:
        if self.bell:
            self.stream.write("\a")
            self.stream.flush()
        cmd = build_command(title, message, self.platform, self.which)
        if cmd is None:
            return
        try:
            self.runner(cmd, check=False, timeout=5,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass


def silent(title: str, message: str) -> None:
    """A notifier that does nothing (for --no-notify and tests)."""

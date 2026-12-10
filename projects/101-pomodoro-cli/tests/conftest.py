from datetime import datetime, timedelta

import pytest


class FakeClock:
    """Monotonic clock whose time only moves when sleep() is called."""

    def __init__(self) -> None:
        self.t = 1000.0
        self.wall = datetime(2026, 12, 1, 9, 0, 0)

    def __call__(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.t += seconds

    def now(self) -> datetime:
        return self.wall + timedelta(seconds=self.t - 1000.0)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()

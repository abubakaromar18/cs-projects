import os
import time
from pathlib import Path

import pytest

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


@pytest.fixture(autouse=True)
def utc(monkeypatch):
    """Timestamps are rendered in local time; pin it so tests are portable."""
    monkeypatch.setenv("TZ", "UTC")
    if hasattr(time, "tzset"):
        time.tzset()
    yield


@pytest.fixture
def samples():
    return SAMPLES

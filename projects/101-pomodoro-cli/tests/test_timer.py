import pytest

from pomodoro.timer import Countdown, TimerError, TimerState, format_clock, progress_bar


def test_counts_down_and_finishes(clock):
    t = Countdown(60, clock=clock)
    t.start()
    clock.sleep(20)
    assert t.remaining == pytest.approx(40)
    assert t.poll() is TimerState.RUNNING
    clock.sleep(45)
    assert t.poll() is TimerState.FINISHED
    assert t.remaining == 0
    assert t.progress == 1


def test_pause_freezes_time(clock):
    t = Countdown(60, clock=clock)
    t.start()
    clock.sleep(10)
    t.pause()
    clock.sleep(1000)
    assert t.elapsed == pytest.approx(10)
    assert t.poll() is TimerState.PAUSED
    t.resume()
    clock.sleep(5)
    assert t.elapsed == pytest.approx(15)


def test_toggle(clock):
    t = Countdown(10, clock=clock)
    t.start()
    t.toggle()
    assert t.state is TimerState.PAUSED
    t.toggle()
    assert t.state is TimerState.RUNNING


def test_cancel_keeps_elapsed(clock):
    t = Countdown(60, clock=clock)
    t.start()
    clock.sleep(7)
    t.cancel()
    clock.sleep(100)
    assert t.state is TimerState.CANCELLED
    assert t.elapsed == pytest.approx(7)


@pytest.mark.parametrize("action", ["pause", "resume", "toggle"])
def test_invalid_transitions_from_idle(clock, action):
    with pytest.raises(TimerError):
        getattr(Countdown(10, clock=clock), action)()


def test_cannot_start_twice_or_cancel_twice(clock):
    t = Countdown(10, clock=clock)
    t.start()
    with pytest.raises(TimerError):
        t.start()
    t.cancel()
    with pytest.raises(TimerError):
        t.cancel()


def test_rejects_non_positive_duration():
    with pytest.raises(ValueError):
        Countdown(0)


@pytest.mark.parametrize("seconds,expected", [
    (0, "00:00"), (-3, "00:00"), (0.2, "00:01"), (59.5, "01:00"),
    (61, "01:01"), (1500, "25:00"), (3661, "1:01:01"),
])
def test_format_clock(seconds, expected):
    assert format_clock(seconds) == expected


def test_progress_bar():
    assert progress_bar(0, 4) == "[----]"
    assert progress_bar(0.5, 4) == "[##--]"
    assert progress_bar(2, 4) == "[####]"

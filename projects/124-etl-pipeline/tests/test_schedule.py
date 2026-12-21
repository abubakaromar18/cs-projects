from datetime import date, datetime, timedelta

import pytest

from minflow import Schedule


def test_daily_run_dates_inclusive():
    s = Schedule.parse("@daily")
    got = list(s.run_dates(date(2024, 1, 30), date(2024, 2, 2)))
    assert got == [datetime(2024, 1, d) for d in (30, 31)] + [datetime(2024, 2, d) for d in (1, 2)]


def test_due_runs_only_closed_intervals():
    s = Schedule.parse("@daily")
    now = datetime(2024, 1, 3, 12, 0)
    # The 2024-01-03 interval closes at 2024-01-04 00:00, so it is not due yet.
    assert list(s.due_runs(date(2024, 1, 1), now)) == [datetime(2024, 1, 1), datetime(2024, 1, 2)]


def test_hourly_and_custom_interval():
    assert Schedule.parse("@hourly").following(datetime(2024, 1, 1, 23)) == datetime(2024, 1, 2, 0)
    s = Schedule.parse(timedelta(hours=6))
    assert len(list(s.run_dates(datetime(2024, 1, 1), datetime(2024, 1, 2)))) == 5


def test_monthly_handles_year_rollover():
    s = Schedule.parse("@monthly")
    got = list(s.run_dates(date(2023, 11, 15), date(2024, 2, 1)))
    assert got == [datetime(2023, 11, 1), datetime(2023, 12, 1), datetime(2024, 1, 1), datetime(2024, 2, 1)]
    assert s.data_interval(datetime(2023, 12, 1)) == (datetime(2023, 12, 1), datetime(2024, 1, 1))


def test_manual_and_invalid():
    assert Schedule.parse(None).is_manual
    assert list(Schedule.parse(None).run_dates(date(2024, 1, 1), date(2024, 2, 1))) == []
    with pytest.raises(ValueError):
        Schedule.parse("*/5 * * * *")
    with pytest.raises(ValueError):
        Schedule.parse(timedelta(0))

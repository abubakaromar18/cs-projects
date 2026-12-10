from datetime import date, datetime

from pomodoro.log import Entry, SessionLog, compute_stats, day_streaks, default_log_path


def make(day: int, phase="work", completed=True, seconds=1500.0, tag=""):
    return Entry(datetime(2026, 12, day, 10, 0), phase, 1500.0, seconds, completed, tag)


def test_round_trip(tmp_path):
    log = SessionLog(tmp_path / "nested" / "log.jsonl")
    e = make(3, tag="thesis")
    log.append(e)
    log.append(make(4, phase="short_break", seconds=300))
    got = list(log.entries())
    assert got[0] == e
    assert got[1].phase == "short_break"


def test_missing_file_is_empty(tmp_path):
    assert list(SessionLog(tmp_path / "none.jsonl").entries()) == []


def test_corrupt_lines_are_skipped(tmp_path):
    path = tmp_path / "log.jsonl"
    path.write_text(make(1).to_json() + "\n{not json\n\n" + '{"phase": "work"}\n' + make(2).to_json() + "\n")
    assert [e.started.day for e in SessionLog(path).entries()] == [1, 2]


def test_default_log_path_env(monkeypatch, tmp_path):
    monkeypatch.setenv("POMODORO_LOG", str(tmp_path / "x.jsonl"))
    assert default_log_path() == tmp_path / "x.jsonl"
    monkeypatch.delenv("POMODORO_LOG")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert default_log_path() == tmp_path / "pomodoro" / "log.jsonl"


def test_streaks():
    d = lambda n: date(2026, 12, n)
    assert day_streaks([], d(10)) == (0, 0)
    # 1-3 is a run of 3; 8-9 is a run of 2 ending yesterday relative to the 10th
    days = [d(1), d(2), d(3), d(8), d(9)]
    assert day_streaks(days, d(10)) == (2, 3)
    assert day_streaks(days, d(9)) == (2, 3)
    assert day_streaks(days, d(12)) == (0, 3)
    assert day_streaks(days + [d(10)], d(10)) == (3, 3)


def test_compute_stats():
    entries = [
        make(1, tag="code"), make(1, tag="code"), make(2, tag="read"),
        make(2, completed=False, seconds=600),
        make(2, phase="short_break", seconds=300),
    ]
    s = compute_stats(entries, today=date(2026, 12, 2))
    assert s.pomodoros == 3
    assert s.interrupted == 1
    assert s.focus_minutes == (3 * 1500 + 600) / 60
    assert s.by_day == {date(2026, 12, 1): 2, date(2026, 12, 2): 1}
    assert s.by_tag == {"code": 2, "read": 1}
    assert s.current_streak == 2
    assert s.completion_rate == 0.75


def test_compute_stats_since():
    s = compute_stats([make(1), make(5)], today=date(2026, 12, 5), since=date(2026, 12, 4))
    assert s.pomodoros == 1


def test_empty_stats_completion_rate():
    assert compute_stats([], today=date(2026, 12, 1)).completion_rate == 0.0

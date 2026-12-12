from datetime import datetime

from histan.parser import HistoryEntry, parse_history
from histan.stats import compute_stats, redact, sessions, time_of_day_bucket


def E(cmd, h=None, day=1, minute=0):
    ts = datetime(2026, 6, day, h, minute) if h is not None else None
    return HistoryEntry(cmd, ts)


def test_counts_and_histograms():
    entries = [E("git status", 9), E("git status", 9), E("ls | wc -l", 22, day=7), E("vim x")]
    s = compute_stats(entries)
    assert s.total == 4 and s.unique == 3 and s.pipelines == 1
    assert s.programs["git"] == 2 and s.programs["wc"] == 1
    assert s.labels["git status"] == 2
    assert s.hours[9] == 2 and s.hours[22] == 1
    assert s.weekdays[0] == 2  # 2026-06-01 is a Monday
    assert s.weekdays[6] == 1  # 2026-06-07 is a Sunday
    assert s.timestamped == 3
    assert s.peak_hour == 9
    assert s.busiest_day[1] == 2
    assert str(s.first) == "2026-06-01" and str(s.last) == "2026-06-07"


def test_entropy_bounds():
    assert compute_stats([]).entropy == 0
    assert compute_stats([E("ls")] * 5).entropy == 0
    four = compute_stats([E(c) for c in ("a", "b", "c", "d")])
    assert abs(four.entropy - 2.0) < 1e-9


def test_no_timestamps():
    s = compute_stats(parse_history("ls\npwd\n"))
    assert s.peak_hour is None and s.busiest_day is None and s.first is None


def test_redact():
    assert redact("export API_TOKEN=abc123") == "export API_TOKEN=***"
    assert redact("mysql --password=hunter2 db") == "mysql --password=*** db"
    assert redact("login --token xyz") == "login --token ***"
    assert redact("git clone https://me:pat123@github.com/x") == "git clone https://me:***@github.com/x"
    assert redact('curl -H "Authorization: Bearer abc.def"') == 'curl -H "Authorization: Bearer ***'
    assert redact("git status") == "git status"


def test_time_buckets():
    assert [time_of_day_bucket(h) for h in (3, 8, 13, 19, 23)] == \
        ["night", "morning", "afternoon", "evening", "night"]


def test_sessions_split_on_gap():
    entries = [E("a", 9, minute=0), E("b", 9, minute=10), E("c", 11, minute=0), E("d")]
    groups = sessions(entries, gap_minutes=30)
    assert [[e.command for e in g] for g in groups] == [["a", "b"], ["c"]]

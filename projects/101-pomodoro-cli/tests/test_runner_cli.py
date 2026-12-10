import io
from datetime import date

import pytest

from pomodoro import cli
from pomodoro.log import SessionLog
from pomodoro.runner import NoKeys, Runner, ScriptedKeys
from pomodoro.schedule import Config

MIN = 60.0


def make_runner(clock, tmp_path, notes, **kw):
    return Runner(
        config=Config(work=1, short_break=0.5, long_break=2, long_every=2),
        log=SessionLog(tmp_path / "log.jsonl"),
        notifier=lambda title, msg: notes.append(title),
        out=io.StringIO(),
        clock=clock, sleep=clock.sleep, now=clock.now,
        tick=1.0, interactive_render=False, **kw,
    )


def test_full_session_logs_every_phase(clock, tmp_path):
    notes = []
    r = make_runner(clock, tmp_path, notes, tag="thesis")
    entries = r.run(3, NoKeys())
    assert [e.phase for e in entries] == ["work", "short_break", "work", "long_break", "work"]
    assert all(e.completed for e in entries)
    assert entries[0].tag == "thesis" and entries[1].tag == ""
    # 3 * 60 + 30 + 120 seconds of fake time
    assert clock.t - 1000 == pytest.approx(3 * MIN + 0.5 * MIN + 2 * MIN, abs=3)
    assert notes == ["Time for a break", "Back to work", "Time for a break", "Back to work", "Pomodoro complete"]
    assert len(list(r.log.entries())) == 5
    assert "Done: 3/3" in r.out.getvalue()


def test_pause_extends_wall_time_not_elapsed(clock, tmp_path):
    notes = []
    r = make_runner(clock, tmp_path, notes)
    keys = ScriptedKeys(clock, [(10, "p"), (40, "p")])  # paused for 30s
    [entry] = r.run(1, keys)
    assert entry.completed
    assert entry.actual_seconds == pytest.approx(60)
    assert clock.t - 1000 == pytest.approx(90, abs=2)
    assert "(paused)" not in r.out.getvalue().splitlines()[-2]


def test_skip_moves_to_next_phase(clock, tmp_path):
    notes = []
    r = make_runner(clock, tmp_path, notes)
    entries = r.run(2, ScriptedKeys(clock, [(5, "s")]))
    assert [e.completed for e in entries] == [False, True, True]
    assert entries[0].actual_seconds == pytest.approx(5)
    assert "(skipped)" in r.out.getvalue()


def test_quit_stops_and_still_logs(clock, tmp_path):
    notes = []
    r = make_runner(clock, tmp_path, notes)
    entries = r.run(4, ScriptedKeys(clock, [(20, "q")]))
    assert entries == []
    logged = list(r.log.entries())
    assert len(logged) == 1 and not logged[0].completed
    assert "Session stopped" in r.out.getvalue()
    assert notes == []


def test_keyboard_interrupt_is_graceful(clock, tmp_path):
    def sleeper(seconds):
        clock.sleep(seconds)
        if clock.t - 1000 > 15:
            raise KeyboardInterrupt

    notes = []
    r = make_runner(clock, tmp_path, notes)
    r.sleep = sleeper
    r.run(2)
    [entry] = r.log.entries()
    assert not entry.completed


def test_cli_log_and_stats(clock, tmp_path):
    log_path = tmp_path / "log.jsonl"
    r = make_runner(clock, tmp_path, [], tag="code")
    r.run(2)

    out = io.StringIO()
    assert cli.main(["--log", str(log_path), "log", "-n", "2"], out=out) == 0
    lines = out.getvalue().splitlines()
    assert len(lines) == 2 and "#code" in lines[-1] and "done" in lines[-1]

    out = io.StringIO()
    args = cli.build_parser().parse_args(["--log", str(log_path), "stats"])
    cli.cmd_stats(args, SessionLog(log_path), out, today=date(2026, 12, 1))
    text = out.getvalue()
    assert "completed      2" in text
    assert "streak         1 day(s)" in text
    assert "code" in text


def test_cli_empty_log(tmp_path):
    out = io.StringIO()
    cli.main(["--log", str(tmp_path / "x.jsonl"), "log"], out=out)
    assert "No sessions" in out.getvalue()


def test_cli_rejects_bad_durations(capsys):
    with pytest.raises(SystemExit):
        cli.main(["start", "--work", "0"])
    assert "must be positive" in capsys.readouterr().err


def test_cli_start_end_to_end(tmp_path):
    """Real clock, tiny durations: the actual command path works."""
    log_path = tmp_path / "log.jsonl"
    out = io.StringIO()
    rc = cli.main(["--log", str(log_path), "start", "--work", "0.005", "--short", "0.003",
                   "--cycles", "2", "--no-notify"], out=out)
    assert rc == 0
    assert [e.phase for e in SessionLog(log_path).entries()] == ["work", "short_break", "work"]

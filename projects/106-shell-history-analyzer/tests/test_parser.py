from datetime import datetime, timezone

import pytest

from histan.parser import detect_format, parse_history


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)


def test_plain_bash_one_command_per_line():
    entries = parse_history("ls\n\ngit status\n  cd ..  \n")
    assert [e.command for e in entries] == ["ls", "git status", "cd .."]
    assert all(e.timestamp is None for e in entries)


def test_bash_timestamps_apply_to_next_command_only():
    text = "#1700000000\nls\npwd\n#1700000060\ngit status\n"
    entries = parse_history(text)
    assert detect_format(text.splitlines()) == "bash"
    assert [e.command for e in entries] == ["ls", "pwd", "git status"]
    assert entries[0].timestamp == utc(1700000000)
    assert entries[1].timestamp is None
    assert entries[2].timestamp == utc(1700000060)


def test_bash_comment_that_is_not_a_timestamp_is_a_command():
    entries = parse_history("#not a timestamp\nls\n", "bash")
    assert entries[0].command == "#not a timestamp"


def test_zsh_extended_with_duration_and_multiline():
    text = (": 1700000000:3;make test\n"
            ": 1700000100:0;for f in *.py; do\\\n  echo $f\\\ndone\n"
            ": 1700000200:0;ls\n")
    entries = parse_history(text)
    assert [e.command for e in entries] == ["make test", "for f in *.py; do\n  echo $f\ndone", "ls"]
    assert entries[0].duration == 3
    assert entries[1].timestamp == utc(1700000100)


def test_fish_yaml_subset():
    text = ("- cmd: git status\n  when: 1700000000\n"
            "- cmd: echo a\\nb\n  when: 1700000005\n  paths:\n    - a\n")
    entries = parse_history(text)
    assert detect_format(text.splitlines()) == "fish"
    assert [e.command for e in entries] == ["git status", "echo a\nb"]
    assert entries[1].timestamp == utc(1700000005)


def test_unknown_format_rejected():
    with pytest.raises(ValueError):
        parse_history("ls", "powershell")


def test_sample_files_parse(samples):
    assert len(parse_history((samples / "dev.zsh_history").read_text())) == 735
    assert len(parse_history((samples / "plain.bash_history").read_text())) == 9
    assert len(parse_history((samples / "sample.fish_history").read_text())) == 5

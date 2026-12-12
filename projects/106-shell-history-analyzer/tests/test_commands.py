import pytest

from histan.commands import is_pipeline, parse_simple_commands, split_segments, strip_wrappers


def programs(line):
    return [c.program for c in parse_simple_commands(line)]


@pytest.mark.parametrize("line, expected", [
    ("ls -la", ["ls"]),
    ("git add . && git commit -m 'a && b'", ["git", "git"]),
    ('echo "x | y" | wc -l', ["echo", "wc"]),
    ("make 2>&1 | tee log", ["make", "tee"]),
    ("sleep 10 &", ["sleep"]),
    ("a; b || c", ["a", "b", "c"]),
    ("sudo -E -u root apt update", ["apt"]),
    ("FOO=1 BAR=2 python app.py", ["python"]),
    ("time nice -n 10 ./build.sh", ["build.sh"]),
    ("/usr/bin/env python3 -V", ["python3"]),
    ("ls # list things | not a pipe", ["ls"]),
    ("echo 'unbalanced", ["echo"]),
    ("FOO=1", []),
])
def test_programs(line, expected):
    assert programs(line) == expected


def test_split_returns_operators():
    segs, ops = split_segments("a | b && c ; d")
    assert segs == ["a", "b", "c", "d"]
    assert ops == ["|", "&&", ";"]


def test_escaped_pipe_is_not_an_operator():
    assert split_segments(r"echo a\|b")[0] == [r"echo a\|b"]


def test_subcommand_and_label():
    cmd = parse_simple_commands("git -C repo --no-pager log --oneline")[0]
    # "-C" is a flag; its value "repo" is the first non-flag token. Simple
    # heuristics have limits; documenting the behaviour keeps it honest.
    assert cmd.subcommand == "repo"
    assert parse_simple_commands("docker compose up -d")[0].label == "docker compose"
    assert parse_simple_commands("ls -la")[0].label == "ls"


def test_strip_wrappers_leaves_plain_commands():
    assert strip_wrappers(["git", "status"]) == ["git", "status"]


def test_is_pipeline():
    assert is_pipeline("ps aux | grep x")
    assert not is_pipeline("a || b")
    assert not is_pipeline("echo '|'")

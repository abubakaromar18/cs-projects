"""CLI parsing/output and the widget fallback."""

import argparse

import pytest

from ntx import __main__ as cli
from ntx import interactive


def test_parse_int_expressions():
    assert cli.parse_int("2**67-1") == 2**67 - 1
    assert cli.parse_int("2^10") == 1024
    assert cli.parse_int("1_000_003") == 1000003
    assert cli.parse_int("-7") == -7
    with pytest.raises(argparse.ArgumentTypeError):
        cli.parse_int("__import__('os')")
    with pytest.raises(argparse.ArgumentTypeError):
        cli.parse_int("2**100000")


def test_cli_commands(capsys):
    cli.main(["factor", "600851475143", "1"])
    cli.main(["prime", "2**61-1"])
    cli.main(["profile", "28"])
    cli.main(["pell", "61"])
    cli.main(["collatz", "6"])
    out = capsys.readouterr().out
    assert "600851475143 = 71 * 839 * 1471 * 6857" in out
    assert "1 = 1" in out
    assert "is prime" in out
    assert "(perfect)" in out
    assert "x = 1766319049" in out
    assert "6 -> 3 -> 10 -> 5 -> 16 -> 8 -> 4 -> 2 -> 1" in out


def test_explore_falls_back_to_defaults(monkeypatch):
    monkeypatch.setenv("NTX_NO_WIDGETS", "1")
    assert not interactive.widgets_available()
    seen = {}

    def f(n, k, mode):
        seen.update(n=n, k=k, mode=mode)
        return n + k

    assert interactive.explore(f, n={"range": (1, 9), "value": 5}, k=(2, 10), mode=["a", "b"]) == 7
    assert seen == {"n": 5, "k": 2, "mode": "a"}

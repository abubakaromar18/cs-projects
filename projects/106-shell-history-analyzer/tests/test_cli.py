import json

import pytest

from histan.cli import main


def run(capsys, *argv):
    code = main(list(argv))
    return code, capsys.readouterr().out


def test_default_report(capsys, samples):
    code, out = run(capsys, str(samples / "dev.zsh_history"))
    assert code == 0
    assert "Top programs" in out and "git" in out
    assert "Peak hour: 14:00" in out
    assert "alias dc='docker compose'" in out
    assert "sk-demo-not-real" not in out  # secrets are redacted


def test_json_report(capsys, samples):
    code, out = run(capsys, "report", str(samples / "dev.zsh_history"), "--json", "-n", "3")
    data = json.loads(out)
    assert data["total"] == 735
    assert data["top_programs"][0][0] == "git"
    assert len(data["top_programs"]) == 3
    assert sum(data["hours"]) == 735


def test_top_and_aliases(capsys, samples):
    _, out = run(capsys, "top", str(samples / "plain.bash_history"), "-n", "3")
    assert out.splitlines()[0].split()[:3] == ["3", "git", "status"]
    _, out = run(capsys, "aliases", str(samples / "sample.fish_history"), "--min-count", "2")
    assert "alias gst='git status'" in out


def test_times(capsys, samples):
    code, out = run(capsys, "times", str(samples / "dev.zsh_history"))
    assert code == 0 and "Sessions" in out


def test_times_without_timestamps(capsys, tmp_path):
    f = tmp_path / "h"
    f.write_text("ls\npwd\n")
    code, out = run(capsys, "times", str(f))
    assert code == 1 and "No timestamps" in out


def test_existing_aliases_file(capsys, samples, tmp_path):
    a = tmp_path / "aliases"
    a.write_text("alias dc='docker compose'\n")
    _, out = run(capsys, "aliases", str(samples / "dev.zsh_history"), "--aliases-file", str(a))
    assert "'docker compose'" not in out


def test_empty_history(tmp_path):
    f = tmp_path / "empty"
    f.write_text("")
    assert main([str(f)]) == 1


def test_histfile_env(monkeypatch, capsys, samples):
    monkeypatch.setenv("HISTFILE", str(samples / "plain.bash_history"))
    code, out = run(capsys, "top")
    assert code == 0 and "git status" in out


def test_missing_history(monkeypatch, tmp_path):
    monkeypatch.setenv("HISTFILE", "")
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(SystemExit):
        main([])

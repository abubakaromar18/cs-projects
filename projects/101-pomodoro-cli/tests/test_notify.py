import io
import subprocess

from pomodoro.notify import DesktopNotifier, build_command

have = lambda name: f"/usr/bin/{name}"
none = lambda name: None


def test_linux_uses_notify_send():
    assert build_command("T", "M", "linux", have) == ["notify-send", "--app-name=pomodoro", "T", "M"]


def test_macos_quotes_applescript():
    cmd = build_command('Say "hi"', "a\\b", "darwin", have)
    assert cmd[0] == "osascript"
    assert cmd[2] == 'display notification "a\\\\b" with title "Say \\"hi\\""'


def test_no_backend():
    assert build_command("T", "M", "linux", none) is None
    assert build_command("T", "M", "win32", have) is None


def test_notifier_rings_bell_and_runs_command():
    calls = []
    out = io.StringIO()
    DesktopNotifier(stream=out, platform="linux", which=have, runner=lambda cmd, **kw: calls.append(cmd))("T", "M")
    assert out.getvalue() == "\a"
    assert calls == [["notify-send", "--app-name=pomodoro", "T", "M"]]


def test_notifier_swallows_failures():
    def boom(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 5)

    DesktopNotifier(stream=io.StringIO(), bell=False, platform="linux", which=have, runner=boom)("T", "M")

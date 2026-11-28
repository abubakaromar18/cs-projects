import pytest

from wol import cli
from wol.hosts import HostBook


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def fake_send(mac, **kw):
        calls.append((mac, kw))
        from wol.sender import SendResult
        return SendResult(mac=mac.lower(), address=kw["address"], port=kw["port"], bytes_sent=102 * kw["count"], count=kw["count"])

    monkeypatch.setattr(cli, "send_magic_packet", fake_send)
    return calls


@pytest.fixture
def hosts_file(tmp_path):
    return str(tmp_path / "hosts.json")


def run(*argv):
    return cli.main(list(argv))


def test_send_mac_defaults(sent, hosts_file, capsys):
    assert run("--hosts-file", hosts_file, "send", "aa:bb:cc:dd:ee:ff") == 0
    mac, kw = sent[0]
    assert (kw["address"], kw["port"], kw["count"]) == ("255.255.255.255", 9, 3)
    assert "sent 3 magic packet(s)" in capsys.readouterr().out


def test_send_network_flag(sent, hosts_file):
    run("--hosts-file", hosts_file, "send", "aa:bb:cc:dd:ee:ff", "-n", "192.168.5.17/24", "-p", "7", "-c", "1")
    assert sent[0][1]["address"] == "192.168.5.255"
    assert sent[0][1]["port"] == 7


def test_send_saved_host_and_override(sent, hosts_file, capsys):
    run("--hosts-file", hosts_file, "hosts", "add", "nas", "11-22-33-44-55-66", "-a", "10.0.0.255", "-p", "7")
    run("--hosts-file", hosts_file, "send", "nas")
    assert sent[-1][0] == "11:22:33:44:55:66"
    assert sent[-1][1]["address"] == "10.0.0.255" and sent[-1][1]["port"] == 7
    run("--hosts-file", hosts_file, "send", "nas", "-a", "10.0.0.9")
    assert sent[-1][1]["address"] == "10.0.0.9" and sent[-1][1]["port"] == 7
    assert "(nas)" in capsys.readouterr().out


def test_send_unknown_target_sends_nothing(sent, hosts_file, capsys):
    assert run("--hosts-file", hosts_file, "send", "aa:bb:cc:dd:ee:ff", "nope") == 2
    assert sent == []
    assert "neither a MAC" in capsys.readouterr().err


def test_bad_password_is_reported(hosts_file, capsys):
    assert run("--hosts-file", hosts_file, "packet", "aa:bb:cc:dd:ee:ff", "--password", "zz") == 2
    assert "SecureOn" in capsys.readouterr().err


def test_packet_hexdump(capsys):
    assert run("packet", "aabbccddeeff") == 0
    out = capsys.readouterr().out
    assert "102 bytes" in out
    assert out.splitlines()[1].startswith("0000  ff ff ff ff ff ff aa bb cc dd ee ff")
    assert len(out.splitlines()) == 1 + 7  # 102 bytes / 16 per line


def test_hosts_ls_rm(hosts_file, capsys):
    run("--hosts-file", hosts_file, "hosts", "ls")
    assert "no saved hosts" in capsys.readouterr().out
    run("--hosts-file", hosts_file, "hosts", "add", "pc", "aa:bb:cc:dd:ee:ff")
    run("--hosts-file", hosts_file, "hosts", "ls")
    assert "pc" in capsys.readouterr().out
    assert run("--hosts-file", hosts_file, "hosts", "rm", "pc") == 0
    assert len(HostBook(__import__("pathlib").Path(hosts_file))) == 0
    assert run("--hosts-file", hosts_file, "hosts", "rm", "pc") == 1


def test_listen_end_to_end(capsys):
    import threading, time
    from wol.listener import open_socket

    probe = open_socket("127.0.0.1", 0)
    port = probe.getsockname()[1]
    probe.close()

    t = threading.Thread(target=run, args=("listen", "-p", str(port), "-c", "1", "--timeout", "3"))
    t.start()
    time.sleep(0.2)
    from wol.sender import send_magic_packet
    send_magic_packet("aa:bb:cc:dd:ee:ff", address="127.0.0.1", port=port)
    t.join(5)
    assert "magic packet for aa:bb:cc:dd:ee:ff" in capsys.readouterr().out

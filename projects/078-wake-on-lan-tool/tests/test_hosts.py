import json

import pytest

from wol.hosts import HostBook, default_path


def test_add_save_reload(tmp_path):
    path = tmp_path / "sub" / "hosts.json"
    book = HostBook(path)
    book.add("nas", "AA-BB-CC-DD-EE-FF", "192.168.1.255", 7)
    book.add("pc", "112233445566")
    book.save()

    data = json.loads(path.read_text())
    assert data["nas"] == {"mac": "aa:bb:cc:dd:ee:ff", "address": "192.168.1.255", "port": 7}
    assert data["pc"] == {"mac": "11:22:33:44:55:66"}  # None fields omitted

    again = HostBook(path)
    assert len(again) == 2 and "nas" in again
    assert again.get("nas").port == 7
    assert [n for n, _ in again.items()] == ["nas", "pc"]
    assert not list(path.parent.glob(".hosts-*"))  # no temp files left behind


def test_remove(tmp_path):
    book = HostBook(tmp_path / "h.json")
    book.add("x", "aa:bb:cc:dd:ee:ff")
    book.remove("x")
    assert book.get("x") is None
    with pytest.raises(KeyError):
        book.remove("x")


@pytest.mark.parametrize("name", ["", "has space", "-leading", "a/b"])
def test_rejects_bad_names(tmp_path, name):
    with pytest.raises(ValueError):
        HostBook(tmp_path / "h.json").add(name, "aa:bb:cc:dd:ee:ff")


def test_rejects_bad_file(tmp_path):
    p = tmp_path / "h.json"
    p.write_text("[]")
    with pytest.raises(ValueError):
        HostBook(p)


def test_default_path_honours_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert default_path() == tmp_path / "wol" / "hosts.json"

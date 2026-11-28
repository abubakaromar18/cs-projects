import socket

import pytest

from wol.listener import classify, listen, open_socket
from wol.packet import build_magic_packet
from wol.sender import directed_broadcast, send_magic_packet

MAC = "aa:bb:cc:dd:ee:ff"


class FakeSocket:
    def __init__(self, family):
        self.family = family
        self.options = {}
        self.sent = []
        self.bound = None
        self.closed = False

    def setsockopt(self, level, opt, value):
        self.options[(level, opt)] = value

    def bind(self, addr):
        self.bound = addr

    def sendto(self, data, addr):
        self.sent.append((data, addr))
        return len(data)

    def close(self):
        self.closed = True


@pytest.fixture
def fake():
    holder = {}

    def factory(family):
        holder["sock"] = FakeSocket(family)
        return holder["sock"]

    return holder, factory


def test_broadcast_send(fake):
    holder, factory = fake
    sleeps = []
    result = send_magic_packet("AA-BB-CC-DD-EE-FF", count=3, socket_factory=factory, sleep=sleeps.append)
    sock = holder["sock"]
    assert sock.options[(socket.SOL_SOCKET, socket.SO_BROADCAST)] == 1
    assert [addr for _, addr in sock.sent] == [("255.255.255.255", 9)] * 3
    assert all(data == build_magic_packet(MAC) for data, _ in sock.sent)
    assert sleeps == [0.1, 0.1]  # between sends, not after the last
    assert sock.closed
    assert result.mac == MAC and result.bytes_sent == 306


def test_custom_destination_and_bind(fake):
    holder, factory = fake
    send_magic_packet(MAC, address="10.0.0.255", port=7, interface_ip="10.0.0.5", socket_factory=factory)
    assert holder["sock"].sent[0][1] == ("10.0.0.255", 7)
    assert holder["sock"].bound == ("10.0.0.5", 0)


def test_ipv6_skips_broadcast_option(fake):
    holder, factory = fake
    send_magic_packet(MAC, address="ff02::1", socket_factory=factory)
    assert holder["sock"].family == socket.AF_INET6
    assert holder["sock"].options == {}


def test_socket_closed_on_error(fake):
    holder, _ = fake

    class Boom(FakeSocket):
        def sendto(self, data, addr):
            raise OSError("network unreachable")

    def factory(family):
        holder["sock"] = Boom(family)
        return holder["sock"]

    with pytest.raises(OSError):
        send_magic_packet(MAC, socket_factory=factory)
    assert holder["sock"].closed


@pytest.mark.parametrize("kwargs", [{"port": 0}, {"port": 70000}, {"count": 0}])
def test_validation(kwargs, fake):
    with pytest.raises(ValueError):
        send_magic_packet(MAC, socket_factory=fake[1], **kwargs)


@pytest.mark.parametrize(
    "net,expected",
    [("192.168.1.0/24", "192.168.1.255"), ("192.168.1.42/24", "192.168.1.255"),
     ("10.0.0.0/8", "10.255.255.255"), ("172.16.4.0/22", "172.16.7.255")],
)
def test_directed_broadcast(net, expected):
    assert directed_broadcast(net) == expected


def test_directed_broadcast_rejects_ipv6():
    with pytest.raises(ValueError):
        directed_broadcast("fe80::/64")


def test_real_loopback_roundtrip():
    """Send through the real kernel UDP stack to a listener on localhost."""
    sock = open_socket("127.0.0.1", 0, timeout=2)
    port = sock.getsockname()[1]
    try:
        send_magic_packet(MAC, address="127.0.0.1", port=port, count=2, interval=0, password="1.2.3.4")
        got = list(listen(sock, limit=2))
    finally:
        sock.close()
    assert len(got) == 2
    assert all(r.strict and r.packet.mac_str == MAC for r in got)
    assert got[0].packet.password == bytes([1, 2, 3, 4])


def test_listen_stops_on_timeout():
    sock = open_socket("127.0.0.1", 0, timeout=0.05)
    try:
        assert list(listen(sock)) == []
    finally:
        sock.close()


def test_classify():
    sender = ("127.0.0.1", 1234)
    assert classify(build_magic_packet(MAC), sender).strict
    embedded = classify(b"hdr" + build_magic_packet(MAC), sender)
    assert not embedded.strict and embedded.packet.mac_str == MAC
    assert classify(b"hello", sender).packet is None

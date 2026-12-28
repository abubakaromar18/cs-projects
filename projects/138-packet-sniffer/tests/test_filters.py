import pytest
from scapy.layers.inet import ICMP, IP, TCP, UDP
from scapy.layers.inet6 import IPv6
from scapy.layers.l2 import ARP, Ether
from scapy.packet import Raw

from pktsniff import decode
from pktsniff.filters import FilterError, compile_filter, tokenize

WEB = decode(bytes(Ether() / IP(src="10.0.0.1", dst="10.0.0.2") / TCP(sport=40000, dport=80, flags="S")))
DNS = decode(bytes(Ether() / IP(src="10.0.0.1", dst="8.8.4.4") / UDP(sport=5555, dport=53) / Raw(b"q" * 40)))
PING = decode(bytes(Ether() / IP(src="192.168.0.5", dst="10.0.0.1") / ICMP()))
ARPP = decode(bytes(Ether() / ARP(psrc="10.0.0.1", pdst="10.0.0.254")))
V6 = decode(bytes(Ether() / IPv6(src="fd00::1", dst="fd00::2") / TCP(dport=22, flags="SA")))
ALL = [WEB, DNS, PING, ARPP, V6]


def matching(expr):
    f = compile_filter(expr)
    return [p for p in ALL if f(p)]


def test_tokenize_synonyms_and_operators():
    assert tokenize("tcp && !(port 80) || len>=60") == \
        ["tcp", "and", "not", "(", "port", "80", ")", "or", "len", ">=", "60"]


def test_empty_filter_matches_everything():
    assert matching("") == ALL
    assert matching(None) == ALL


@pytest.mark.parametrize("expr, expected", [
    ("tcp", [WEB, V6]),
    ("udp", [DNS]),
    ("icmp", [PING]),
    ("arp", [ARPP]),
    ("ip6", [V6]),
    ("ip and not tcp", [DNS, PING]),
    ("port 53", [DNS]),
    ("tcp port 80", [WEB]),
    ("udp port 80", []),
    ("dst port 80", [WEB]),
    ("src port 80", []),
    ("host 10.0.0.1", [WEB, DNS, PING, ARPP]),
    ("src host 10.0.0.1", [WEB, DNS, ARPP]),
    ("dst host 10.0.0.1", [PING]),
    ("host fd00:0::2", [V6]),
    ("net 192.168.0.0/16", [PING]),
    ("dst net 10.0.0.0/24", [WEB, PING, ARPP]),
    ("flags syn", [WEB, V6]),
    ("flags syn,ack", [V6]),
    ("tcp and (port 22 or port 80)", [WEB, V6]),
    ("not (tcp or udp)", [PING, ARPP]),
    ("udp or icmp and host 192.168.0.5", [DNS, PING]),   # and binds tighter
    ("len > 60", [DNS, V6]),
    ("len == 42", [ARPP, PING]),
])
def test_filter_semantics(expr, expected):
    # Compare by identity: Packet is a plain dataclass, so == compares fields.
    assert [id(p) for p in matching(expr)] == [id(p) for p in ALL if any(p is e for e in expected)]


@pytest.mark.parametrize("bad", [
    "tcp and", "(tcp", "port", "port abc", "port 70000", "host not.an.ip",
    "net 10.0.0/33x", "flags bogus", "src tcp", "tcp )", "len ~ 5", "#",
])
def test_syntax_errors(bad):
    with pytest.raises(FilterError):
        compile_filter(bad)

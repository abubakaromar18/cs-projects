"""Decoder tests. scapy builds the packets and acts as the reference oracle."""

import struct

import pytest
from scapy.layers.inet import ICMP as SICMP
from scapy.layers.inet import IP, TCP as STCP, UDP as SUDP, fragment
from scapy.layers.inet6 import ICMPv6EchoRequest, IPv6 as SIPv6
from scapy.layers.l2 import ARP as SARP, Dot1Q, Ether
from scapy.packet import Raw

from pktsniff import ARP, ICMP, TCP, UDP, Ethernet, IPv4, IPv6, decode
from pktsniff.checksum import internet_checksum, ones_complement_sum, verify
from pktsniff.decoder import LINKTYPE_RAW, DecodeError


# -- checksum -----------------------------------------------------------------

def test_rfc1071_example():
    # Worked example from RFC 1071 §3: words 0001 f203 f4f5 f6f7.
    data = bytes.fromhex("0001f203f4f5f6f7")
    assert ones_complement_sum(data) == 0xDDF2
    assert internet_checksum(data) == 0x220D


def test_checksum_odd_length_and_verify():
    data = b"\x45\x00\x01"
    c = internet_checksum(data)
    # Appending the checksum to a padded message makes it verify.
    assert verify(data + b"\x00" + struct.pack("!H", c))


def test_ipv4_checksum_matches_scapy():
    raw = bytes(IP(src="10.1.2.3", dst="10.3.2.1", ttl=17, id=999) / Raw(b"x"))
    hdr = bytearray(raw[:20])
    expected = struct.unpack("!H", hdr[10:12])[0]
    hdr[10:12] = b"\x00\x00"
    assert internet_checksum(bytes(hdr)) == expected


# -- layer by layer -------------------------------------------------------------

def test_ethernet_ipv4_tcp_fields_match_scapy():
    spkt = (Ether(src="02:aa:bb:cc:dd:ee", dst="02:11:22:33:44:55")
            / IP(src="192.168.1.2", dst="192.168.1.3", ttl=33, id=4321, tos=0xB9, flags="DF")
            / STCP(sport=1234, dport=443, seq=0xDEADBEEF, ack=42, flags="PA", window=1024,
                   urgptr=0, options=[("MSS", 1400), ("NOP", None), ("WScale", 3)])
            / Raw(b"hello world"))
    ref = Ether(bytes(spkt))  # dissect so checksums/lengths are filled in
    pkt = decode(bytes(spkt))

    assert pkt.error is None
    assert [layer.name for layer in pkt.layers] == ["Ethernet", "IPv4", "TCP"]

    eth = pkt.get(Ethernet)
    assert (eth.src, eth.dst, eth.ethertype) == (ref.src, ref.dst, 0x0800)

    ip = pkt.get(IPv4)
    assert (ip.src, ip.dst, ip.ttl, ip.ident) == (ref[IP].src, ref[IP].dst, 33, 4321)
    assert ip.dscp == 0xB9 >> 2 and ip.ecn == 0xB9 & 3
    assert ip.dont_fragment and not ip.more_fragments
    assert ip.total_length == ref[IP].len
    assert ip.checksum == ref[IP].chksum and ip.checksum_ok

    tcp = pkt.get(TCP)
    assert (tcp.sport, tcp.dport, tcp.seq, tcp.ack) == (1234, 443, 0xDEADBEEF, 42)
    assert tcp.flag_names == ["ACK", "PSH"]
    assert tcp.flag_str == "P."
    assert tcp.window == 1024
    assert tcp.checksum == ref[STCP].chksum and tcp.checksum_ok
    assert dict((n, v) for n, v in tcp.options if n != "NOP") == {"MSS": 1400, "WScale": 3}
    assert pkt.payload == b"hello world"


def test_tcp_timestamp_and_sack_options():
    spkt = Ether() / IP() / STCP(options=[("Timestamp", (111, 222)), ("SAck", (10, 20, 30, 40))])
    tcp = decode(bytes(spkt)).get(TCP)
    opts = dict(tcp.options)
    assert opts["Timestamp"] == (111, 222)
    assert opts["SAck"] == [(10, 20), (30, 40)]


def test_udp_and_checksum():
    spkt = Ether() / IP(src="10.0.0.1", dst="10.0.0.2") / SUDP(sport=5353, dport=5353) / Raw(b"abc")
    pkt = decode(bytes(spkt))
    udp = pkt.get(UDP)
    assert (udp.sport, udp.dport, udp.length) == (5353, 5353, 11)
    assert udp.checksum_ok is True
    assert pkt.payload == b"abc"


def test_udp_zero_checksum_over_ipv4_is_unchecked():
    spkt = Ether() / IP() / SUDP(chksum=0) / Raw(b"q")
    assert decode(bytes(spkt)).get(UDP).checksum_ok is None


def test_icmp_echo():
    spkt = Ether() / IP() / SICMP(type=8, id=7, seq=9) / Raw(b"data")
    icmp = decode(bytes(spkt)).get(ICMP)
    assert icmp.type_name == "echo-request"
    assert icmp.echo_id_seq == (7, 9)
    assert icmp.checksum_ok


def test_arp():
    spkt = Ether() / SARP(op=1, hwsrc="02:00:00:00:00:01", psrc="10.0.0.1", pdst="10.0.0.9")
    arp = decode(bytes(spkt)).get(ARP)
    assert (arp.op_name, arp.sender_mac, arp.sender_ip, arp.target_ip) == \
        ("request", "02:00:00:00:00:01", "10.0.0.1", "10.0.0.9")


def test_vlan_tag():
    spkt = Ether() / Dot1Q(vlan=42) / IP(dst="10.9.9.9") / SUDP()
    pkt = decode(bytes(spkt))
    assert pkt.get(Ethernet).vlan == 42
    assert pkt.get(IPv4).dst == "10.9.9.9"
    assert UDP in pkt


def test_ipv6_udp_and_icmpv6():
    spkt = Ether() / SIPv6(src="fd00::1", dst="fd00::2", hlim=5, fl=0xABCDE) / SUDP(dport=9) / Raw(b"z")
    pkt = decode(bytes(spkt))
    ip6 = pkt.get(IPv6)
    assert (ip6.src, ip6.dst, ip6.hop_limit, ip6.flow_label) == ("fd00::1", "fd00::2", 5, 0xABCDE)
    assert pkt.get(UDP).checksum_ok is True

    spkt = Ether() / SIPv6(src="fd00::1", dst="fd00::2") / ICMPv6EchoRequest(id=3, seq=4)
    icmp = decode(bytes(spkt)).get(ICMP)
    assert icmp.v6 and icmp.type_name == "echo-request"
    assert icmp.echo_id_seq == (3, 4)
    assert icmp.checksum_ok


def test_raw_ip_linktype():
    pkt = decode(bytes(IP(dst="10.0.0.5") / STCP(dport=80)), linktype=LINKTYPE_RAW)
    assert [layer.name for layer in pkt.layers] == ["IPv4", "TCP"]


# -- robustness -------------------------------------------------------------------

def test_ethernet_padding_is_not_payload():
    # A bare TCP SYN is 54 bytes; on the wire Ethernet pads it to 60.
    raw = bytes(Ether() / IP() / STCP()) + b"\x00" * 6
    pkt = decode(raw)
    assert pkt.payload == b""
    assert pkt.get(TCP).checksum_ok  # padding must be excluded from the sum


def test_bad_checksums_are_flagged():
    raw = bytearray(bytes(Ether() / IP() / STCP() / Raw(b"abc")))
    raw[-1] ^= 0xFF  # flip payload bits; TCP checksum now wrong
    pkt = decode(bytes(raw))
    assert pkt.get(IPv4).checksum_ok
    assert pkt.get(TCP).checksum_ok is False

    raw = bytearray(bytes(Ether() / IP() / STCP()))
    raw[14 + 8] ^= 0x01  # change TTL; IP header checksum now wrong
    assert decode(bytes(raw)).get(IPv4).checksum_ok is False


@pytest.mark.parametrize("cut", [0, 5, 13, 20, 33, 40])
def test_truncated_frames_never_raise(cut):
    raw = bytes(Ether() / IP() / STCP() / Raw(b"payload"))[:cut]
    pkt = decode(raw)
    assert pkt.error is not None
    assert "truncated" in pkt.error


def test_layer_parsers_raise_decode_error():
    with pytest.raises(DecodeError):
        IPv4.parse(bytes(IP())[:-1])
    with pytest.raises(DecodeError):
        IPv4.parse(bytes(SIPv6()))  # wrong version nibble


def test_non_first_fragment_has_no_transport():
    big = IP(dst="10.0.0.2") / SUDP() / Raw(b"A" * 3000)
    frags = fragment(big, fragsize=1000)
    first, second = (decode(bytes(Ether() / f)) for f in frags[:2])
    assert UDP in first and first.get(IPv4).more_fragments
    assert UDP not in second and second.get(IPv4).frag_offset > 0
    assert len(second.payload) == second.get(IPv4).total_length - 20


def test_unknown_ethertype_keeps_payload():
    pkt = decode(bytes(Ether(type=0x88B5)) + b"opaque")
    assert [layer.name for layer in pkt.layers] == ["Ethernet"]
    assert pkt.payload == b"opaque"

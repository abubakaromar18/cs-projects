"""Packet sources and sinks, all backed by scapy.

scapy gives us three things here:

* ``sniff`` — opens a raw (AF_PACKET) socket on Linux, or uses libpcap
  elsewhere, and hands us each frame. This needs root / CAP_NET_RAW.
* ``PcapReader`` / ``wrpcap`` — read and write the classic pcap file format.
* Packet crafting — used by :func:`demo_packets` to synthesise traffic so the
  tool can be explored without any privileges or network access.

Everything coming out of this module is converted to ``(bytes, timestamp,
linktype)`` and decoded by :mod:`pktsniff.decoder`; scapy's own dissection
is never consulted for output.

Only capture traffic on interfaces and networks you own or are authorised to
monitor. This tool is purely passive: it never transmits anything.
"""

from __future__ import annotations

import logging
from typing import Callable, Iterator, Optional

from .decoder import LINKTYPE_ETHERNET, Packet, decode

# Keep scapy quiet on import (it warns about missing optional deps).
logging.getLogger("scapy.runtime").setLevel(logging.ERROR)


def read_pcap(path: str) -> Iterator[Packet]:
    """Yield decoded packets from a pcap / pcapng file, streaming."""
    from scapy.utils import PcapReader, PcapNgReader  # lazy: scapy is slow to import

    try:
        reader = PcapReader(path)
    except Exception:  # scapy raises Scapy_Exception for pcapng magic
        reader = PcapNgReader(path)
    with reader:
        linktype = getattr(reader, "linktype", LINKTYPE_ETHERNET)
        for spkt in reader:
            yield decode(bytes(spkt), float(spkt.time), linktype)


def write_pcap(path: str, packets: list[Packet], linktype: int = LINKTYPE_ETHERNET) -> None:
    """Write decoded packets' raw bytes back out as a pcap file."""
    from scapy.packet import Raw
    from scapy.utils import PcapWriter

    with PcapWriter(path, linktype=linktype, sync=True) as w:
        for p in packets:
            r = Raw(p.raw)
            r.time = p.timestamp
            w.write(r)


def live(iface: Optional[str], on_packet: Callable[[Packet], None],
         count: int = 0, timeout: Optional[float] = None) -> int:
    """Capture from a network interface until ``count`` packets or ``timeout``.

    Returns the number of packets delivered. Raises :class:`PermissionError`
    with a helpful message when the process lacks capture privileges.
    """
    from scapy.sendrecv import sniff

    seen = 0

    def handle(spkt) -> None:
        nonlocal seen
        seen += 1
        # On Linux AF_PACKET sockets every interface (loopback included)
        # presents an Ethernet header.
        on_packet(decode(bytes(spkt), float(spkt.time), LINKTYPE_ETHERNET))

    try:
        sniff(iface=iface, prn=handle, store=False, count=count, timeout=timeout)
    except PermissionError as exc:
        raise PermissionError(
            "live capture needs root or CAP_NET_RAW "
            "(e.g. `sudo setcap cap_net_raw+ep $(readlink -f $(which python3))`)"
        ) from exc
    return seen


# --------------------------------------------------------------------------
# Synthetic traffic
# --------------------------------------------------------------------------

def demo_packets(start: float = 1_700_000_000.0) -> list:
    """Craft a small, realistic conversation between private addresses.

    Contains: ARP request/reply, an ICMP echo, a DNS query/response over UDP,
    a full TCP session (handshake, HTTP request/response, FIN teardown), a
    refused TCP connection (SYN → RST), an IPv6 UDP datagram, and one frame
    with a deliberately corrupted TCP checksum. Returns scapy packets with
    timestamps set, ready for ``wrpcap``.
    """
    from scapy.layers.dns import DNS, DNSQR, DNSRR
    from scapy.layers.inet import ICMP, IP, TCP, UDP
    from scapy.layers.inet6 import IPv6
    from scapy.layers.l2 import ARP, Ether
    from scapy.packet import Raw

    cli_mac, srv_mac = "02:00:00:00:00:01", "02:00:00:00:00:02"
    cli, srv, dns = "192.168.56.10", "192.168.56.20", "192.168.56.1"

    def e(src=cli_mac, dst=srv_mac):
        return Ether(src=src, dst=dst)

    c2s = lambda **kw: e() / IP(src=cli, dst=srv, id=kw.pop("id", 1), flags="DF")  # noqa: E731
    s2c = lambda **kw: e(srv_mac, cli_mac) / IP(src=srv, dst=cli, id=kw.pop("id", 1), flags="DF")  # noqa: E731

    cseq, sseq = 1000, 5000
    req = b"GET /index.html HTTP/1.1\r\nHost: lab.internal\r\n\r\n"
    resp = b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello"
    syn_opts = [("MSS", 1460), ("SAckOK", b""), ("Timestamp", (1, 0)), ("NOP", None), ("WScale", 7)]

    frames = [
        Ether(src=cli_mac, dst="ff:ff:ff:ff:ff:ff") / ARP(op=1, hwsrc=cli_mac, psrc=cli, pdst=srv),
        e(srv_mac, cli_mac) / ARP(op=2, hwsrc=srv_mac, psrc=srv, hwdst=cli_mac, pdst=cli),
        c2s(id=10) / ICMP(type=8, id=0x1234, seq=1) / Raw(b"ping-payload"),
        s2c(id=11) / ICMP(type=0, id=0x1234, seq=1) / Raw(b"ping-payload"),
        e() / IP(src=cli, dst=dns) / UDP(sport=53000, dport=53) /
            DNS(id=7, rd=1, qd=DNSQR(qname="lab.internal")),
        e(srv_mac, cli_mac) / IP(src=dns, dst=cli) / UDP(sport=53, dport=53000) /
            DNS(id=7, qr=1, ra=1, qd=DNSQR(qname="lab.internal"),
                an=DNSRR(rrname="lab.internal", rdata=srv)),
        # TCP session
        c2s(id=20) / TCP(sport=40000, dport=80, flags="S", seq=cseq, window=64240, options=syn_opts),
        s2c(id=21) / TCP(sport=80, dport=40000, flags="SA", seq=sseq, ack=cseq + 1, window=65160,
                         options=syn_opts),
        c2s(id=22) / TCP(sport=40000, dport=80, flags="A", seq=cseq + 1, ack=sseq + 1, window=502),
        c2s(id=23) / TCP(sport=40000, dport=80, flags="PA", seq=cseq + 1, ack=sseq + 1, window=502) / Raw(req),
        s2c(id=24) / TCP(sport=80, dport=40000, flags="A", seq=sseq + 1, ack=cseq + 1 + len(req), window=509),
        s2c(id=25) / TCP(sport=80, dport=40000, flags="PA", seq=sseq + 1, ack=cseq + 1 + len(req),
                         window=509) / Raw(resp),
        c2s(id=26) / TCP(sport=40000, dport=80, flags="FA", seq=cseq + 1 + len(req),
                         ack=sseq + 1 + len(resp), window=502),
        s2c(id=27) / TCP(sport=80, dport=40000, flags="FA", seq=sseq + 1 + len(resp),
                         ack=cseq + 2 + len(req), window=509),
        c2s(id=28) / TCP(sport=40000, dport=80, flags="A", seq=cseq + 2 + len(req),
                         ack=sseq + 2 + len(resp), window=502),
        # Refused connection to a closed port.
        c2s(id=30) / TCP(sport=40001, dport=8443, flags="S", seq=77),
        s2c(id=31) / TCP(sport=8443, dport=40001, flags="RA", seq=0, ack=78),
        # IPv6 (documentation prefix) UDP datagram.
        e() / IPv6(src="fd00::10", dst="fd00::20") / UDP(sport=5000, dport=5001) / Raw(b"v6 hello"),
        # Corrupted checksum: what a broken NIC or a tampered frame looks like.
        c2s(id=40) / TCP(sport=40002, dport=22, flags="S", seq=1, chksum=0xDEAD),
    ]
    for i, f in enumerate(frames):
        f.time = start + i * 0.0125
    return frames

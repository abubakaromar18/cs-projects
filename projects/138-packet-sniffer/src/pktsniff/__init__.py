"""pktsniff — an educational packet sniffer.

Capture (live or from a pcap file) is delegated to scapy, but every header is
decoded *by hand* from raw bytes with :mod:`struct`, so the layout of each
protocol is visible in the source. scapy's own dissectors are used only as an
oracle in the test-suite.
"""

from .decoder import (
    ARP,
    ICMP,
    TCP,
    UDP,
    DecodeError,
    Ethernet,
    IPv4,
    IPv6,
    Packet,
    decode,
)

__all__ = [
    "ARP",
    "ICMP",
    "TCP",
    "UDP",
    "DecodeError",
    "Ethernet",
    "IPv4",
    "IPv6",
    "Packet",
    "decode",
]

__version__ = "1.0.0"

"""Hand-written protocol decoders.

Each decoder takes a ``bytes`` buffer, validates its length, unpacks the fixed
header with :mod:`struct` (network byte order, ``!``) and returns a frozen
dataclass plus the remaining payload. :func:`decode` chains them together,
dispatching on EtherType / IP protocol number, the same way a kernel network
stack demultiplexes a frame on its way up.

Layout references:
  Ethernet II ........ IEEE 802.3, 802.1Q for VLAN tags
  ARP ................ RFC 826
  IPv4 ............... RFC 791
  IPv6 ............... RFC 8200
  TCP ................ RFC 9293 (options: RFC 7323, RFC 2018)
  UDP ................ RFC 768
  ICMP / ICMPv6 ...... RFC 792 / RFC 4443
"""

from __future__ import annotations

import ipaddress
import struct
from dataclasses import dataclass, field
from typing import Optional, Union

from . import checksum

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------

# pcap link-layer header types (https://www.tcpdump.org/linktypes.html)
LINKTYPE_ETHERNET = 1
LINKTYPE_RAW = 101          # raw IPv4/IPv6, no link header
LINKTYPE_IPV4 = 228
LINKTYPE_IPV6 = 229

ETH_P_IPV4 = 0x0800
ETH_P_ARP = 0x0806
ETH_P_VLAN = 0x8100
ETH_P_IPV6 = 0x86DD

IPPROTO_ICMP = 1
IPPROTO_TCP = 6
IPPROTO_UDP = 17
IPPROTO_ICMPV6 = 58

IP_PROTO_NAMES = {IPPROTO_ICMP: "ICMP", IPPROTO_TCP: "TCP", IPPROTO_UDP: "UDP",
                  IPPROTO_ICMPV6: "ICMPv6", 2: "IGMP", 47: "GRE", 50: "ESP"}

# Order follows the bit positions in the TCP flags byte, MSB first.
TCP_FLAG_BITS = [("CWR", 0x80), ("ECE", 0x40), ("URG", 0x20), ("ACK", 0x10),
                 ("PSH", 0x08), ("RST", 0x04), ("SYN", 0x02), ("FIN", 0x01)]

ICMP_TYPES = {0: "echo-reply", 3: "dest-unreachable", 5: "redirect",
              8: "echo-request", 11: "time-exceeded", 12: "param-problem",
              13: "timestamp", 14: "timestamp-reply"}
ICMPV6_TYPES = {1: "dest-unreachable", 2: "packet-too-big", 3: "time-exceeded",
                4: "param-problem", 128: "echo-request", 129: "echo-reply",
                133: "router-solicit", 134: "router-advert",
                135: "neighbor-solicit", 136: "neighbor-advert"}


class DecodeError(ValueError):
    """Raised when a buffer is too short or structurally invalid."""


def mac_str(raw: bytes) -> str:
    """Format 6 bytes as ``aa:bb:cc:dd:ee:ff``."""
    return ":".join(f"{b:02x}" for b in raw)


def _need(buf: bytes, n: int, what: str) -> None:
    if len(buf) < n:
        raise DecodeError(f"truncated {what}: need {n} bytes, have {len(buf)}")


# --------------------------------------------------------------------------
# Layer 2
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Ethernet:
    dst: str
    src: str
    ethertype: int
    vlan: Optional[int] = None   # 802.1Q VLAN id, if tagged

    HEADER_LEN = 14

    @classmethod
    def parse(cls, buf: bytes) -> tuple["Ethernet", bytes]:
        _need(buf, 14, "Ethernet header")
        dst, src, etype = struct.unpack("!6s6sH", buf[:14])
        rest, vlan = buf[14:], None
        if etype == ETH_P_VLAN:
            # 802.1Q inserts a 4-byte tag: TCI (PCP:3 DEI:1 VID:12) + real type.
            _need(rest, 4, "802.1Q tag")
            tci, etype = struct.unpack("!HH", rest[:4])
            vlan, rest = tci & 0x0FFF, rest[4:]
        return cls(mac_str(dst), mac_str(src), etype, vlan), rest

    @property
    def name(self) -> str:
        return "Ethernet"


@dataclass(frozen=True)
class ARP:
    htype: int
    ptype: int
    op: int
    sender_mac: str
    sender_ip: str
    target_mac: str
    target_ip: str

    @classmethod
    def parse(cls, buf: bytes) -> tuple["ARP", bytes]:
        _need(buf, 8, "ARP header")
        htype, ptype, hlen, plen, op = struct.unpack("!HHBBH", buf[:8])
        if (hlen, plen) != (6, 4):
            raise DecodeError(f"unsupported ARP address sizes hlen={hlen} plen={plen}")
        _need(buf, 28, "ARP body")
        sha, spa, tha, tpa = struct.unpack("!6s4s6s4s", buf[8:28])
        return cls(htype, ptype, op, mac_str(sha), str(ipaddress.IPv4Address(spa)),
                   mac_str(tha), str(ipaddress.IPv4Address(tpa))), buf[28:]

    @property
    def name(self) -> str:
        return "ARP"

    @property
    def op_name(self) -> str:
        return {1: "request", 2: "reply"}.get(self.op, f"op{self.op}")


# --------------------------------------------------------------------------
# Layer 3
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class IPv4:
    version: int
    ihl: int                 # header length in 32-bit words
    dscp: int
    ecn: int
    total_length: int
    ident: int
    dont_fragment: bool
    more_fragments: bool
    frag_offset: int         # in bytes (the wire value is in 8-byte units)
    ttl: int
    proto: int
    checksum: int
    src: str
    dst: str
    options: bytes
    checksum_ok: bool
    raw_src: bytes = field(repr=False, default=b"")
    raw_dst: bytes = field(repr=False, default=b"")

    @classmethod
    def parse(cls, buf: bytes) -> tuple["IPv4", bytes]:
        _need(buf, 20, "IPv4 header")
        (ver_ihl, tos, total_len, ident, flags_frag, ttl, proto, csum,
         src, dst) = struct.unpack("!BBHHHBBH4s4s", buf[:20])
        version, ihl = ver_ihl >> 4, ver_ihl & 0x0F
        if version != 4:
            raise DecodeError(f"not IPv4 (version={version})")
        hdr_len = ihl * 4
        if hdr_len < 20:
            raise DecodeError(f"bad IPv4 IHL {ihl}")
        _need(buf, hdr_len, "IPv4 options")
        if total_len < hdr_len:
            raise DecodeError(f"IPv4 total length {total_len} < header {hdr_len}")
        header = buf[:hdr_len]
        # total_length bounds the datagram: anything after it is link-layer
        # padding (Ethernet pads frames to 60 bytes) and must be discarded.
        payload = buf[hdr_len:total_len]
        pkt = cls(
            version=version, ihl=ihl, dscp=tos >> 2, ecn=tos & 0x3,
            total_length=total_len, ident=ident,
            dont_fragment=bool(flags_frag & 0x4000),
            more_fragments=bool(flags_frag & 0x2000),
            frag_offset=(flags_frag & 0x1FFF) * 8,
            ttl=ttl, proto=proto, checksum=csum,
            src=str(ipaddress.IPv4Address(src)), dst=str(ipaddress.IPv4Address(dst)),
            options=header[20:], checksum_ok=checksum.verify(header),
            raw_src=src, raw_dst=dst,
        )
        return pkt, payload

    @property
    def name(self) -> str:
        return "IPv4"

    @property
    def is_fragment(self) -> bool:
        return self.more_fragments or self.frag_offset > 0

    def pseudo_header(self, length: int) -> bytes:
        return checksum.ipv4_pseudo_header(self.raw_src, self.raw_dst, self.proto, length)


@dataclass(frozen=True)
class IPv6:
    version: int
    traffic_class: int
    flow_label: int
    payload_length: int
    next_header: int
    hop_limit: int
    src: str
    dst: str
    raw_src: bytes = field(repr=False, default=b"")
    raw_dst: bytes = field(repr=False, default=b"")

    @classmethod
    def parse(cls, buf: bytes) -> tuple["IPv6", bytes]:
        _need(buf, 40, "IPv6 header")
        vtf, plen, nh, hlim, src, dst = struct.unpack("!IHBB16s16s", buf[:40])
        version = vtf >> 28
        if version != 6:
            raise DecodeError(f"not IPv6 (version={version})")
        pkt = cls(version, (vtf >> 20) & 0xFF, vtf & 0xFFFFF, plen, nh, hlim,
                  str(ipaddress.IPv6Address(src)), str(ipaddress.IPv6Address(dst)),
                  src, dst)
        return pkt, buf[40:40 + plen]

    @property
    def name(self) -> str:
        return "IPv6"

    @property
    def proto(self) -> int:
        # Extension headers are not walked; next_header is the upper protocol
        # for the common case of no extensions.
        return self.next_header

    @property
    def is_fragment(self) -> bool:
        return self.next_header == 44

    def pseudo_header(self, length: int) -> bytes:
        return checksum.ipv6_pseudo_header(self.raw_src, self.raw_dst, self.next_header, length)


IPLayer = Union[IPv4, IPv6]


# --------------------------------------------------------------------------
# Layer 4
# --------------------------------------------------------------------------

def _parse_tcp_options(opts: bytes) -> list[tuple[str, object]]:
    """Decode TCP options as a list of ``(name, value)`` pairs.

    Options are TLV encoded, except kinds 0 (EOL) and 1 (NOP) which are a
    single byte. A malformed length stops parsing rather than raising, which
    is how real stacks treat garbage options.
    """
    out: list[tuple[str, object]] = []
    i = 0
    while i < len(opts):
        kind = opts[i]
        if kind == 0:
            out.append(("EOL", None))
            break
        if kind == 1:
            out.append(("NOP", None))
            i += 1
            continue
        if i + 1 >= len(opts):
            break
        length = opts[i + 1]
        if length < 2 or i + length > len(opts):
            break
        data = opts[i + 2:i + length]
        if kind == 2 and len(data) == 2:
            out.append(("MSS", struct.unpack("!H", data)[0]))
        elif kind == 3 and len(data) == 1:
            out.append(("WScale", data[0]))
        elif kind == 4:
            out.append(("SAckOK", None))
        elif kind == 5 and len(data) % 8 == 0:
            blocks = [struct.unpack("!II", data[j:j + 8]) for j in range(0, len(data), 8)]
            out.append(("SAck", blocks))
        elif kind == 8 and len(data) == 8:
            out.append(("Timestamp", struct.unpack("!II", data)))
        else:
            out.append((f"opt{kind}", data))
        i += length
    return out


@dataclass(frozen=True)
class TCP:
    sport: int
    dport: int
    seq: int
    ack: int
    data_offset: int         # header length in 32-bit words
    flags: int               # raw 8-bit flags field
    window: int
    checksum: int
    urgent: int
    options: tuple
    payload: bytes
    checksum_ok: Optional[bool] = None

    @classmethod
    def parse(cls, buf: bytes, ip: Optional[IPLayer] = None) -> tuple["TCP", bytes]:
        _need(buf, 20, "TCP header")
        sport, dport, seq, ack, off_res, flags, win, csum, urg = \
            struct.unpack("!HHIIBBHHH", buf[:20])
        data_offset = off_res >> 4
        hdr_len = data_offset * 4
        if hdr_len < 20:
            raise DecodeError(f"bad TCP data offset {data_offset}")
        _need(buf, hdr_len, "TCP options")
        ok = None
        if ip is not None:
            ok = checksum.verify(ip.pseudo_header(len(buf)) + buf)
        payload = buf[hdr_len:]
        return cls(sport, dport, seq, ack, data_offset, flags, win, csum, urg,
                   tuple(_parse_tcp_options(buf[20:hdr_len])), payload, ok), payload

    @property
    def name(self) -> str:
        return "TCP"

    @property
    def flag_names(self) -> list[str]:
        return [n for n, bit in TCP_FLAG_BITS if self.flags & bit]

    def has(self, flag: str) -> bool:
        return flag.upper() in self.flag_names

    @property
    def flag_str(self) -> str:
        """tcpdump-style flag letters, e.g. ``S.`` for SYN+ACK."""
        letters = {"SYN": "S", "FIN": "F", "RST": "R", "PSH": "P",
                   "URG": "U", "ECE": "E", "CWR": "W"}
        s = "".join(letters[n] for n in ("SYN", "FIN", "RST", "PSH", "URG", "ECE", "CWR")
                    if self.has(n))
        return s + ("." if self.has("ACK") else "") or "none"


@dataclass(frozen=True)
class UDP:
    sport: int
    dport: int
    length: int
    checksum: int
    payload: bytes
    checksum_ok: Optional[bool] = None   # None: not checked or not present

    @classmethod
    def parse(cls, buf: bytes, ip: Optional[IPLayer] = None) -> tuple["UDP", bytes]:
        _need(buf, 8, "UDP header")
        sport, dport, length, csum = struct.unpack("!HHHH", buf[:8])
        if length < 8:
            raise DecodeError(f"bad UDP length {length}")
        datagram = buf[:length]
        ok = None
        # Over IPv4 a zero checksum means "sender did not compute one".
        if ip is not None and not (isinstance(ip, IPv4) and csum == 0):
            ok = checksum.verify(ip.pseudo_header(length) + datagram)
        payload = datagram[8:]
        return cls(sport, dport, length, csum, payload, ok), payload

    @property
    def name(self) -> str:
        return "UDP"


@dataclass(frozen=True)
class ICMP:
    type: int
    code: int
    checksum: int
    rest: bytes              # 4 "rest of header" bytes (id/seq for echo)
    payload: bytes
    v6: bool = False
    checksum_ok: Optional[bool] = None

    @classmethod
    def parse(cls, buf: bytes, ip: Optional[IPLayer] = None, v6: bool = False) -> tuple["ICMP", bytes]:
        _need(buf, 8, "ICMP header")
        typ, code, csum = struct.unpack("!BBH", buf[:4])
        if v6:
            # ICMPv6 covers a pseudo-header; ICMPv4 covers only itself.
            ok = checksum.verify(ip.pseudo_header(len(buf)) + buf) if ip is not None else None
        else:
            ok = checksum.verify(buf)
        payload = buf[8:]
        return cls(typ, code, csum, buf[4:8], payload, v6, ok), payload

    @property
    def name(self) -> str:
        return "ICMPv6" if self.v6 else "ICMP"

    @property
    def type_name(self) -> str:
        table = ICMPV6_TYPES if self.v6 else ICMP_TYPES
        return table.get(self.type, f"type{self.type}")

    @property
    def echo_id_seq(self) -> Optional[tuple[int, int]]:
        echo = (128, 129) if self.v6 else (0, 8)
        if self.type in echo:
            return struct.unpack("!HH", self.rest)
        return None


Layer = Union[Ethernet, ARP, IPv4, IPv6, TCP, UDP, ICMP]


# --------------------------------------------------------------------------
# Packet + dispatcher
# --------------------------------------------------------------------------

@dataclass
class Packet:
    """A decoded frame: the stack of layers that parsed, plus leftovers."""

    raw: bytes
    timestamp: float = 0.0
    layers: list = field(default_factory=list)
    payload: bytes = b""             # application bytes (or undecoded remainder)
    error: Optional[str] = None      # set when decoding stopped early

    def get(self, kind: type) -> Optional[Layer]:
        """Return the first layer of the given class, or ``None``."""
        for layer in self.layers:
            if isinstance(layer, kind):
                return layer
        return None

    def __contains__(self, kind: type) -> bool:
        return self.get(kind) is not None

    @property
    def ip(self) -> Optional[IPLayer]:
        return self.get(IPv4) or self.get(IPv6)

    @property
    def transport(self) -> Optional[Union[TCP, UDP, ICMP]]:
        return self.get(TCP) or self.get(UDP) or self.get(ICMP)

    @property
    def length(self) -> int:
        return len(self.raw)

    @property
    def top(self) -> str:
        """Name of the highest decoded layer."""
        return self.layers[-1].name if self.layers else "?"


def _decode_ip(pkt: Packet, buf: bytes, cls: type) -> None:
    ip, buf = cls.parse(buf)
    pkt.layers.append(ip)
    if isinstance(ip, IPv4) and ip.frag_offset > 0:
        # Non-first fragments have no transport header; reassembly is out of
        # scope, so keep the bytes as an opaque payload. (A first fragment is
        # decoded, but its transport checksum cannot verify on its own.)
        pkt.payload = buf
        return
    if ip.proto == IPPROTO_TCP:
        layer, buf = TCP.parse(buf, ip)
    elif ip.proto == IPPROTO_UDP:
        layer, buf = UDP.parse(buf, ip)
    elif ip.proto == IPPROTO_ICMP and isinstance(ip, IPv4):
        layer, buf = ICMP.parse(buf, ip)
    elif ip.proto == IPPROTO_ICMPV6 and isinstance(ip, IPv6):
        layer, buf = ICMP.parse(buf, ip, v6=True)
    else:
        pkt.payload = buf
        return
    pkt.layers.append(layer)
    pkt.payload = buf


def decode(raw: bytes, timestamp: float = 0.0, linktype: int = LINKTYPE_ETHERNET) -> Packet:
    """Decode a captured frame into a :class:`Packet`.

    Decoding never raises: if a layer is truncated or malformed the layers
    decoded so far are kept and :attr:`Packet.error` explains what went wrong,
    so one bad frame cannot kill a capture loop.
    """
    pkt = Packet(raw=bytes(raw), timestamp=timestamp)
    buf = pkt.raw
    try:
        if linktype == LINKTYPE_ETHERNET:
            eth, buf = Ethernet.parse(buf)
            pkt.layers.append(eth)
            etype = eth.ethertype
        elif linktype in (LINKTYPE_RAW, LINKTYPE_IPV4, LINKTYPE_IPV6):
            _need(buf, 1, "IP version nibble")
            etype = ETH_P_IPV6 if buf[0] >> 4 == 6 else ETH_P_IPV4
        else:
            raise DecodeError(f"unsupported linktype {linktype}")

        if etype == ETH_P_IPV4:
            _decode_ip(pkt, buf, IPv4)
        elif etype == ETH_P_IPV6:
            _decode_ip(pkt, buf, IPv6)
        elif etype == ETH_P_ARP:
            arp, buf = ARP.parse(buf)
            pkt.layers.append(arp)
        else:
            pkt.payload = buf
    except DecodeError as exc:
        pkt.error = str(exc)
        pkt.payload = buf
    return pkt

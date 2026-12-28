"""Flow tracking and capture statistics.

A *flow* is identified by the 5-tuple (protocol, address A, port A, address
B, port B). To merge both directions of a conversation into one entry the key
is canonicalised by ordering the two endpoints, so ``A→B`` and ``B→A`` land
in the same hash-table bucket.

For TCP a small state machine follows the handshake and teardown from the
flags it observes. It is a passive observer's view, much coarser than the
RFC 9293 state machine an endpoint runs, but enough to tell a completed
handshake from a refused connection or a half-closed one.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable, Optional

from .decoder import ICMP, TCP, UDP, Packet

Endpoint = tuple[str, int]


@dataclass(frozen=True, order=True)
class FlowKey:
    proto: str
    a: Endpoint
    b: Endpoint

    @classmethod
    def from_packet(cls, pkt: Packet) -> Optional[tuple["FlowKey", bool]]:
        """Return ``(key, forward)``; ``forward`` is True when src is endpoint a."""
        ip = pkt.ip
        if ip is None:
            return None
        t = pkt.transport
        if isinstance(t, (TCP, UDP)):
            src, dst = (ip.src, t.sport), (ip.dst, t.dport)
        elif isinstance(t, ICMP):
            # Use the echo identifier as a pseudo-port so pings pair up.
            ident = (t.echo_id_seq or (0, 0))[0]
            src, dst = (ip.src, ident), (ip.dst, ident)
        else:
            src, dst = (ip.src, 0), (ip.dst, 0)
        proto = t.name if t is not None else f"ip-proto-{ip.proto}"
        if src <= dst:
            return cls(proto, src, dst), True
        return cls(proto, dst, src), False

    def __str__(self) -> str:
        def ep(e: Endpoint) -> str:
            host = f"[{e[0]}]" if ":" in e[0] else e[0]
            return f"{host}:{e[1]}"
        return f"{self.proto} {ep(self.a)} <-> {ep(self.b)}"


# Passive TCP states, in roughly the order a healthy connection visits them.
SYN_SENT, SYN_RCVD, ESTABLISHED, FIN_WAIT, CLOSED, RESET, MIDSTREAM = (
    "SYN_SENT", "SYN_RCVD", "ESTABLISHED", "FIN_WAIT", "CLOSED", "RESET", "MIDSTREAM")


@dataclass
class Flow:
    key: FlowKey
    first_seen: float
    last_seen: float
    packets: int = 0
    bytes: int = 0
    packets_ab: int = 0
    packets_ba: int = 0
    payload_bytes: int = 0
    state: Optional[str] = None          # TCP only
    fins: set = field(default_factory=set)  # directions that sent FIN

    @property
    def duration(self) -> float:
        return self.last_seen - self.first_seen

    def update(self, pkt: Packet, forward: bool) -> None:
        self.packets += 1
        self.bytes += pkt.length
        self.payload_bytes += len(pkt.payload)
        self.last_seen = max(self.last_seen, pkt.timestamp)
        if forward:
            self.packets_ab += 1
        else:
            self.packets_ba += 1
        tcp = pkt.get(TCP)
        if tcp is not None:
            self._tcp_transition(tcp, forward)

    def _tcp_transition(self, tcp: TCP, forward: bool) -> None:
        s = self.state
        if tcp.has("RST"):
            self.state = RESET
            return
        if tcp.has("SYN") and not tcp.has("ACK"):
            if s in (None, SYN_SENT, CLOSED, RESET):
                self.state = SYN_SENT
            return
        if tcp.has("SYN") and tcp.has("ACK"):
            if s in (None, SYN_SENT):
                self.state = SYN_RCVD
            return
        if tcp.has("FIN"):
            self.fins.add(forward)
            self.state = CLOSED if len(self.fins) == 2 else FIN_WAIT
            return
        if tcp.has("ACK"):
            if s == SYN_RCVD:
                self.state = ESTABLISHED
            elif s is None:
                # We joined a connection that was already open.
                self.state = MIDSTREAM


class FlowTable:
    """Hash table of flows plus per-protocol counters."""

    def __init__(self) -> None:
        self.flows: dict[FlowKey, Flow] = {}
        self.protocols: Counter[str] = Counter()
        self.total_packets = 0
        self.total_bytes = 0
        self.bad_checksums = 0
        self.decode_errors = 0

    def add(self, pkt: Packet) -> Optional[Flow]:
        self.total_packets += 1
        self.total_bytes += pkt.length
        for layer in pkt.layers:
            self.protocols[layer.name] += 1
        if pkt.error:
            self.decode_errors += 1
        if any(getattr(layer, "checksum_ok", None) is False for layer in pkt.layers):
            self.bad_checksums += 1

        found = FlowKey.from_packet(pkt)
        if found is None:
            return None
        key, forward = found
        flow = self.flows.get(key)
        if flow is None:
            flow = self.flows[key] = Flow(key, pkt.timestamp, pkt.timestamp)
        flow.update(pkt, forward)
        return flow

    def extend(self, pkts: Iterable[Packet]) -> "FlowTable":
        for p in pkts:
            self.add(p)
        return self

    def top(self, n: int = 10, by: str = "bytes") -> list[Flow]:
        return sorted(self.flows.values(), key=lambda f: (-getattr(f, by), f.key))[:n]

    def report(self, n: int = 10) -> str:
        lines = [
            f"{self.total_packets} packets, {self.total_bytes} bytes, "
            f"{len(self.flows)} flows",
        ]
        if self.decode_errors or self.bad_checksums:
            lines.append(f"decode errors: {self.decode_errors}, "
                         f"bad checksums: {self.bad_checksums}")
        lines.append("protocols: " + ", ".join(
            f"{name}={count}" for name, count in self.protocols.most_common()))
        if self.flows:
            lines.append("")
            lines.append(f"{'flow':<52} {'pkts':>5} {'bytes':>7} {'dur(s)':>7}  state")
            for f in self.top(n):
                lines.append(f"{str(f.key):<52} {f.packets:>5} {f.bytes:>7} "
                             f"{f.duration:>7.3f}  {f.state or '-'}")
        return "\n".join(lines)

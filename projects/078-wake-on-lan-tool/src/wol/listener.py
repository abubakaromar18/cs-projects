"""A UDP listener that recognises magic packets.

Useful for checking your setup: run ``wol listen`` on one machine and
``wol send`` from another, and you'll see exactly what arrives (and from
where). It binds to localhost by default; pass ``--host 0.0.0.0`` to hear
broadcasts on your own LAN.
"""

from __future__ import annotations

import socket
from dataclasses import dataclass
from typing import Callable, Iterator

from .packet import InvalidPacketError, MagicPacket, decode_magic_packet, find_magic_packet


@dataclass
class Received:
    sender: tuple[str, int]
    packet: MagicPacket | None
    strict: bool  # True if the datagram was *exactly* a magic packet
    size: int


def classify(data: bytes, sender: tuple[str, int]) -> Received:
    try:
        return Received(sender, decode_magic_packet(data), True, len(data))
    except InvalidPacketError:
        return Received(sender, find_magic_packet(data), False, len(data))


def open_socket(host: str = "127.0.0.1", port: int = 9, timeout: float | None = None) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.settimeout(timeout)
    return sock


def listen(
    sock: socket.socket,
    *,
    limit: int | None = None,
    on_packet: Callable[[Received], None] | None = None,
) -> Iterator[Received]:
    """Yield each datagram received on ``sock`` (stop after ``limit`` if given)."""
    seen = 0
    while limit is None or seen < limit:
        try:
            data, sender = sock.recvfrom(2048)
        except socket.timeout:
            return
        rec = classify(data, sender)
        if on_packet:
            on_packet(rec)
        seen += 1
        yield rec

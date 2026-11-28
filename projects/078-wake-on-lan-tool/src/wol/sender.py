"""Sending magic packets over UDP.

A sleeping machine has no IP address that the network knows how to route
to (its ARP entry may have expired), so the packet is sent as a *broadcast*:

* ``255.255.255.255`` - the limited broadcast, delivered to every host on
  the local link and never forwarded by routers.
* A *directed* broadcast such as ``192.168.1.255`` - the all-ones host
  address of a specific subnet. Routers can be configured to forward these,
  which is how WoL crosses subnets (it is usually disabled for security).

Sockets need ``SO_BROADCAST`` before the kernel will let them send to a
broadcast address. The socket factory is injectable so tests can capture
traffic without touching the network.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from dataclasses import dataclass
from typing import Callable, Protocol

from .mac import normalize_mac
from .packet import build_magic_packet

DEFAULT_BROADCAST = "255.255.255.255"
DEFAULT_PORT = 9  # "discard"; 7 ("echo") is the other common choice


class _Sock(Protocol):
    def setsockopt(self, level: int, opt: int, value: int) -> None: ...
    def bind(self, addr: tuple[str, int]) -> None: ...
    def sendto(self, data: bytes, addr: tuple[str, int]) -> int: ...
    def close(self) -> None: ...


SocketFactory = Callable[[int], _Sock]


def _default_factory(family: int) -> _Sock:
    return socket.socket(family, socket.SOCK_DGRAM, socket.IPPROTO_UDP)


def directed_broadcast(network: str) -> str:
    """Return the broadcast address of a CIDR network, e.g. ``10.0.0.0/24`` -> ``10.0.0.255``.

    Host bits may be set in the input (``192.168.1.42/24`` is accepted) since
    users usually know their own address and prefix, not the network address.
    """
    net = ipaddress.ip_network(network, strict=False)
    if net.version != 4:
        raise ValueError("IPv6 has no broadcast; use a multicast address instead")
    return str(net.broadcast_address)


@dataclass
class SendResult:
    mac: str
    address: str
    port: int
    bytes_sent: int
    count: int


def send_magic_packet(
    mac: str,
    *,
    address: str = DEFAULT_BROADCAST,
    port: int = DEFAULT_PORT,
    password: str | None = None,
    count: int = 1,
    interval: float = 0.1,
    interface_ip: str | None = None,
    socket_factory: SocketFactory = _default_factory,
    sleep: Callable[[float], None] = time.sleep,
) -> SendResult:
    """Send ``count`` copies of the magic packet for ``mac``.

    UDP is unreliable and there is no acknowledgement from a sleeping host,
    so sending a few copies is a cheap way to improve the odds.

    ``interface_ip`` binds the socket to a local address, which picks the
    outgoing interface on multi-homed machines.
    """
    if not 0 < port < 65536:
        raise ValueError(f"port out of range: {port}")
    if count < 1:
        raise ValueError("count must be at least 1")

    payload = build_magic_packet(mac, password)
    family = socket.AF_INET6 if ":" in address else socket.AF_INET

    sock = socket_factory(family)
    try:
        if family == socket.AF_INET:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        if interface_ip is not None:
            sock.bind((interface_ip, 0))
        total = 0
        for i in range(count):
            total += sock.sendto(payload, (address, port))
            if i + 1 < count and interval > 0:
                sleep(interval)
    finally:
        sock.close()

    return SendResult(
        mac=normalize_mac(mac), address=address, port=port, bytes_sent=total, count=count
    )

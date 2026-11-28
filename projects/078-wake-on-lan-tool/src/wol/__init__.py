"""Wake-on-LAN: build, send and inspect magic packets."""

from .mac import normalize_mac, parse_mac
from .packet import build_magic_packet, decode_magic_packet, find_magic_packet
from .sender import directed_broadcast, send_magic_packet

__version__ = "1.0.0"

__all__ = [
    "build_magic_packet",
    "decode_magic_packet",
    "directed_broadcast",
    "find_magic_packet",
    "normalize_mac",
    "parse_mac",
    "send_magic_packet",
]

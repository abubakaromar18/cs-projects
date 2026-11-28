"""Magic packet construction and decoding.

The AMD "Magic Packet" format is deliberately simple so that a sleeping
NIC, with almost no logic powered on, can recognise it by pattern matching
anywhere in a frame's payload:

    +----------------+-----------------------------------+--------------+
    | 6 x 0xFF       | target MAC repeated 16 times      | optional     |
    | (sync stream)  | (16 * 6 = 96 bytes)               | SecureOn pw  |
    +----------------+-----------------------------------+--------------+
           6                        96                      0, 4 or 6

Total: 102 bytes, or 106/108 with a SecureOn password. Because the NIC
scans for the pattern rather than parsing a protocol, the payload can ride
inside any UDP datagram (port 9 "discard" or 7 "echo" by convention) or
even a raw Ethernet frame with EtherType 0x0842.
"""

from __future__ import annotations

from dataclasses import dataclass

from .mac import InvalidMacError, format_mac, parse_mac

SYNC = b"\xff" * 6
REPEATS = 16
BASE_LENGTH = len(SYNC) + 6 * REPEATS  # 102


class InvalidPacketError(ValueError):
    """Raised when bytes do not form a valid magic packet."""


def parse_password(text: str) -> bytes:
    """Parse a SecureOn password.

    It is either 6 bytes written like a MAC (``01:02:03:04:05:06``) or
    4 bytes written as an IPv4 dotted quad (``192.168.1.1``), which some
    BIOSes use.
    """
    text = text.strip()
    parts = text.split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        nums = [int(p) for p in parts]
        if all(0 <= n <= 255 for n in nums):
            return bytes(nums)
    try:
        return parse_mac(text)
    except InvalidMacError:
        raise InvalidPacketError(
            f"SecureOn password must be 6 hex bytes or a 4-byte dotted quad: {text!r}"
        ) from None


def build_magic_packet(mac: str | bytes, password: str | bytes | None = None) -> bytes:
    """Return the payload that wakes the device with the given MAC."""
    raw = parse_mac(mac) if isinstance(mac, str) else bytes(mac)
    if len(raw) != 6:
        raise InvalidMacError(f"MAC must be 6 bytes, got {len(raw)}")

    payload = SYNC + raw * REPEATS
    if password is not None:
        pw = parse_password(password) if isinstance(password, str) else bytes(password)
        if len(pw) not in (4, 6):
            raise InvalidPacketError("SecureOn password must be 4 or 6 bytes")
        payload += pw
    return payload


@dataclass(frozen=True)
class MagicPacket:
    mac: bytes
    password: bytes | None = None

    @property
    def mac_str(self) -> str:
        return format_mac(self.mac)

    def to_bytes(self) -> bytes:
        return build_magic_packet(self.mac, self.password)


def decode_magic_packet(data: bytes) -> MagicPacket:
    """Strictly decode a payload that *is* a magic packet (no surrounding bytes)."""
    if len(data) not in (BASE_LENGTH, BASE_LENGTH + 4, BASE_LENGTH + 6):
        raise InvalidPacketError(f"unexpected length {len(data)}")
    if not data.startswith(SYNC):
        raise InvalidPacketError("missing 6 x 0xFF sync stream")
    mac = data[6:12]
    body = data[6:BASE_LENGTH]
    if body != mac * REPEATS:
        raise InvalidPacketError("MAC is not repeated 16 times consistently")
    password = data[BASE_LENGTH:] or None
    return MagicPacket(mac=mac, password=password)


def find_magic_packet(data: bytes) -> MagicPacket | None:
    """Scan arbitrary bytes the way a NIC does, returning the first match.

    The real hardware pattern-matches the frame; any surrounding data is
    ignored. We mimic that: look for a sync stream followed by 16 copies of
    the same 6 bytes. Password bytes can't be distinguished from trailing
    junk in this mode, so they are not returned.
    """
    start = data.find(SYNC)
    while start != -1:
        # A run of more than six 0xFF bytes is still a valid sync: slide to
        # the last six so the MAC begins right after them.
        end_of_run = start
        while end_of_run < len(data) and data[end_of_run] == 0xFF:
            end_of_run += 1
        for sync_at in range(start, end_of_run - 5):
            mac_at = sync_at + 6
            mac = data[mac_at : mac_at + 6]
            if len(mac) == 6 and data[mac_at : mac_at + 96] == mac * REPEATS:
                return MagicPacket(mac=mac)
        start = data.find(SYNC, end_of_run)
    return None

"""MAC address parsing and formatting.

A MAC (EUI-48) address is 6 bytes. Humans write it many ways:

    AA:BB:CC:DD:EE:FF   (Linux / macOS)
    AA-BB-CC-DD-EE-FF   (Windows)
    AABB.CCDD.EEFF      (Cisco)
    AABBCCDDEEFF        (bare hex)

We accept all of them, normalise to raw bytes, and reject anything that
isn't exactly 12 hex digits once separators are removed.
"""

from __future__ import annotations

import re

_HEX12 = re.compile(r"^[0-9a-fA-F]{12}$")

# Each pattern is a full-string match for one accepted notation. Mixing
# separators ("aa:bb-cc...") is rejected because it is almost always a typo.
_PATTERNS = (
    re.compile(r"^([0-9a-fA-F]{2})(?::[0-9a-fA-F]{2}){5}$"),
    re.compile(r"^([0-9a-fA-F]{2})(?:-[0-9a-fA-F]{2}){5}$"),
    re.compile(r"^[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}$"),
    _HEX12,
)


class InvalidMacError(ValueError):
    """Raised when a string cannot be interpreted as a MAC address."""


def parse_mac(text: str) -> bytes:
    """Parse a MAC address in any common notation into 6 raw bytes."""
    candidate = text.strip()
    if not any(p.match(candidate) for p in _PATTERNS):
        raise InvalidMacError(f"not a valid MAC address: {text!r}")
    digits = re.sub(r"[:.\-]", "", candidate)
    return bytes.fromhex(digits)


def is_valid_mac(text: str) -> bool:
    try:
        parse_mac(text)
    except InvalidMacError:
        return False
    return True


def format_mac(raw: bytes, sep: str = ":") -> str:
    """Render 6 raw bytes as canonical lower-case colon-separated text."""
    if len(raw) != 6:
        raise InvalidMacError(f"MAC must be 6 bytes, got {len(raw)}")
    return sep.join(f"{b:02x}" for b in raw)


def normalize_mac(text: str) -> str:
    """Convenience: parse any notation and return canonical ``aa:bb:..`` form."""
    return format_mac(parse_mac(text))


def is_broadcast(raw: bytes) -> bool:
    return raw == b"\xff" * 6


def is_multicast(raw: bytes) -> bool:
    """The least-significant bit of the first octet marks group addresses."""
    return bool(raw[0] & 0x01)


def is_locally_administered(raw: bytes) -> bool:
    """Second-least-significant bit of the first octet: set = not vendor-assigned."""
    return bool(raw[0] & 0x02)

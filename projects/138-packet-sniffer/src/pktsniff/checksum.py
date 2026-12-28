"""The Internet checksum (RFC 1071) and the TCP/UDP pseudo-headers.

The Internet checksum is the 16-bit one's-complement of the one's-complement
sum of all 16-bit words in the data. A nice property used by receivers: if
you sum a header *including* its checksum field, a valid header sums to
0xFFFF, so its complement is 0.
"""

from __future__ import annotations

import struct


def ones_complement_sum(data: bytes) -> int:
    """Return the 16-bit one's-complement sum of ``data``.

    Odd-length input is padded with a trailing zero byte, as RFC 1071 says.
    Carries out of bit 15 are folded back into the low bits ("end-around
    carry"), which is what makes the arithmetic one's-complement.
    """
    if len(data) % 2:
        data += b"\x00"
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    # Fold 32-bit accumulator into 16 bits; at most two folds are needed.
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total


def internet_checksum(data: bytes) -> int:
    """Compute the checksum to *store* in a header whose field is zeroed."""
    return ~ones_complement_sum(data) & 0xFFFF


def verify(data: bytes) -> bool:
    """True when ``data`` (checksum field included) has a valid checksum."""
    return ones_complement_sum(data) == 0xFFFF


def ipv4_pseudo_header(src: bytes, dst: bytes, proto: int, length: int) -> bytes:
    """12-byte pseudo-header prepended for TCP/UDP checksums over IPv4."""
    return src + dst + struct.pack("!BBH", 0, proto, length)


def ipv6_pseudo_header(src: bytes, dst: bytes, next_header: int, length: int) -> bytes:
    """40-byte pseudo-header for upper-layer checksums over IPv6 (RFC 8200 §8.1)."""
    return src + dst + struct.pack("!I3xB", length, next_header)

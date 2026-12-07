"""Helpers for moving between bytes and fixed-width groups of bits.

Steganography works at the bit level, but messages are bytes. These helpers
split a byte string into ``width``-bit chunks (MSB first) and reassemble them,
so the codec can drop exactly ``width`` bits into each colour channel.
"""

from __future__ import annotations

from typing import Iterable, Iterator


def to_chunks(data: bytes, width: int) -> Iterator[int]:
    """Yield ``data`` as a stream of ``width``-bit integers, MSB first.

    If the total bit count is not a multiple of ``width`` the final chunk is
    zero-padded on the right.
    """
    if not 1 <= width <= 8:
        raise ValueError("width must be between 1 and 8")
    acc = 0      # bit accumulator
    nbits = 0    # number of valid bits in acc
    mask = (1 << width) - 1
    for byte in data:
        acc = (acc << 8) | byte
        nbits += 8
        while nbits >= width:
            nbits -= width
            yield (acc >> nbits) & mask
        acc &= (1 << nbits) - 1  # keep only the leftover bits
    if nbits:
        yield (acc << (width - nbits)) & mask


def from_chunks(chunks: Iterable[int], width: int, nbytes: int) -> bytes:
    """Inverse of :func:`to_chunks`: rebuild exactly ``nbytes`` bytes."""
    if not 1 <= width <= 8:
        raise ValueError("width must be between 1 and 8")
    out = bytearray()
    acc = 0
    nbits = 0
    mask = (1 << width) - 1
    for chunk in chunks:
        acc = (acc << width) | (chunk & mask)
        nbits += width
        while nbits >= 8 and len(out) < nbytes:
            nbits -= 8
            out.append((acc >> nbits) & 0xFF)
            acc &= (1 << nbits) - 1
        if len(out) == nbytes:
            return bytes(out)
    if len(out) < nbytes:
        raise ValueError(f"ran out of bits: needed {nbytes} bytes, got {len(out)}")
    return bytes(out)


def chunks_needed(nbytes: int, width: int) -> int:
    """How many ``width``-bit slots are required to store ``nbytes`` bytes."""
    return -(-nbytes * 8 // width)  # ceiling division

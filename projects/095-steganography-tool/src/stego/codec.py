"""Core LSB embedding and extraction on a flat buffer of colour channels.

The codec knows nothing about image files: it takes a ``bytearray`` where each
element is one 8-bit colour sample (R, G, B, R, G, B, ...) and rewrites the low
bits of those samples. Keeping file I/O out of here makes it easy to test.

Layout written into the channel buffer::

    +------------------- header (always 1 bit per channel) ------------------+
    | MAGIC "STG1" (4B) | flags (1B) | length (4B, BE) | CRC32 (4B, BE) | salt?|
    +-------------------------------------------------------------------------+
    | payload: ``length`` bytes at ``bits`` bits per channel                  |
    +-------------------------------------------------------------------------+

flags: bits 0-2 = bits-per-channel minus 1, bit 3 = payload is password-scrambled.
The header always uses 1 bit/channel so the decoder can read the flags before it
knows how densely the payload was packed. The CRC32 is computed over the
*plaintext*, which lets extraction detect both corruption and a wrong password.
"""

from __future__ import annotations

import os
import struct
import zlib
from dataclasses import dataclass

from . import bits as bitutil
from .keystream import xor_bytes

MAGIC = b"STG1"
MAX_BITS = 4              # beyond 4 LSBs the distortion becomes clearly visible
SALT_LEN = 16
_HEADER_FMT = ">4sBII"    # magic, flags, length, crc32
HEADER_LEN = struct.calcsize(_HEADER_FMT)  # 13 bytes
FLAG_ENCRYPTED = 0b1000


class StegoError(Exception):
    """Raised when a message cannot be hidden or recovered."""


@dataclass(frozen=True)
class Header:
    bits: int
    encrypted: bool
    length: int
    crc: int
    salt: bytes = b""

    def pack(self) -> bytes:
        flags = (self.bits - 1) | (FLAG_ENCRYPTED if self.encrypted else 0)
        raw = struct.pack(_HEADER_FMT, MAGIC, flags, self.length, self.crc)
        return raw + (self.salt if self.encrypted else b"")

    @property
    def size(self) -> int:
        """Header size in bytes; it occupies ``size * 8`` channels at 1 bit each."""
        return HEADER_LEN + (SALT_LEN if self.encrypted else 0)


def _header_channels(encrypted: bool) -> int:
    return (HEADER_LEN + (SALT_LEN if encrypted else 0)) * 8


def capacity(num_channels: int, bits: int = 1, encrypted: bool = False) -> int:
    """Maximum message size in bytes that fits in ``num_channels`` samples."""
    _check_bits(bits)
    free = num_channels - _header_channels(encrypted)
    return max(0, free * bits // 8)


def _check_bits(bits: int) -> None:
    if not 1 <= bits <= MAX_BITS:
        raise StegoError(f"bits per channel must be 1..{MAX_BITS}, got {bits}")


def _write(channels: bytearray, start: int, data: bytes, bits: int) -> int:
    """Write ``data`` into ``channels`` from index ``start``; return next index."""
    clear = 0xFF ^ ((1 << bits) - 1)  # e.g. bits=1 -> 0b11111110
    i = start
    for chunk in bitutil.to_chunks(data, bits):
        channels[i] = (channels[i] & clear) | chunk
        i += 1
    return i


def _read(channels: bytes, start: int, nbytes: int, bits: int) -> tuple[bytes, int]:
    """Read ``nbytes`` bytes stored at ``bits`` per channel from ``start``."""
    n = bitutil.chunks_needed(nbytes, bits)
    if start + n > len(channels):
        raise StegoError("image is too small to contain the declared message")
    mask = (1 << bits) - 1
    chunks = (channels[j] & mask for j in range(start, start + n))
    return bitutil.from_chunks(chunks, bits, nbytes), start + n


def embed(
    channels: bytearray,
    message: bytes,
    *,
    bits: int = 1,
    password: str | None = None,
    salt: bytes | None = None,
) -> None:
    """Hide ``message`` in ``channels`` in place.

    ``salt`` is only for deterministic tests; normally a random salt is drawn.
    """
    _check_bits(bits)
    encrypted = bool(password)
    cap = capacity(len(channels), bits, encrypted)
    if len(message) > cap:
        raise StegoError(
            f"message is {len(message)} bytes but this image holds at most {cap} "
            f"bytes at {bits} bit(s) per channel"
        )
    crc = zlib.crc32(message) & 0xFFFFFFFF
    salt = (salt or os.urandom(SALT_LEN)) if encrypted else b""
    header = Header(bits, encrypted, len(message), crc, salt)
    payload = xor_bytes(message, password, salt) if encrypted else message

    pos = _write(channels, 0, header.pack(), 1)
    _write(channels, pos, payload, bits)


def read_header(channels: bytes) -> Header:
    """Parse the header, raising :class:`StegoError` if none is present."""
    raw, pos = _read(channels, 0, HEADER_LEN, 1)
    magic, flags, length, crc = struct.unpack(_HEADER_FMT, raw)
    if magic != MAGIC:
        raise StegoError("no hidden message found (magic bytes missing)")
    bits = (flags & 0b111) + 1
    encrypted = bool(flags & FLAG_ENCRYPTED)
    if bits > MAX_BITS or flags & ~0b1111:
        raise StegoError("corrupt header: unsupported flags")
    salt = b""
    if encrypted:
        salt, pos = _read(channels, pos, SALT_LEN, 1)
    if length > capacity(len(channels), bits, encrypted):
        raise StegoError("corrupt header: declared length exceeds image capacity")
    return Header(bits, encrypted, length, crc, salt)


def extract(channels: bytes, *, password: str | None = None) -> bytes:
    """Recover the hidden message from ``channels``."""
    header = read_header(channels)
    if header.encrypted and not password:
        raise StegoError("message is password-protected; supply --password")
    payload, _ = _read(channels, header.size * 8, header.length, header.bits)
    message = xor_bytes(payload, password, header.salt) if header.encrypted else payload
    if zlib.crc32(message) & 0xFFFFFFFF != header.crc:
        if header.encrypted:
            raise StegoError("checksum mismatch: wrong password or corrupted image")
        raise StegoError("checksum mismatch: image data was modified")
    return message

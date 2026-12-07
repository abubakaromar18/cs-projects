"""Optional password-based scrambling of the payload.

EDUCATIONAL ONLY. This XORs the message with a SHA-256 counter-mode keystream
derived from the password via PBKDF2. It keeps casual readers from seeing the
plaintext after extraction, but it provides no authentication and has not been
reviewed as real cryptography. Use a vetted library (e.g. ``cryptography``'s
AES-GCM) before trusting it with anything that matters.
"""

from __future__ import annotations

import hashlib

PBKDF2_ITERATIONS = 100_000


def derive_key(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)


def keystream(key: bytes, length: int) -> bytes:
    """Produce ``length`` pseudo-random bytes: SHA256(key || counter) blocks."""
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(key + counter.to_bytes(8, "big")).digest()
        counter += 1
    return bytes(out[:length])


def xor_bytes(data: bytes, password: str, salt: bytes) -> bytes:
    """XOR ``data`` with the keystream. Applying it twice restores the input."""
    ks = keystream(derive_key(password, salt), len(data))
    return bytes(a ^ b for a, b in zip(data, ks))

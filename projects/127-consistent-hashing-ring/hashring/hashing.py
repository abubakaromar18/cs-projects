"""Hash functions that map arbitrary strings onto a fixed-size integer ring.

A consistent hashing ring needs a hash that is:

* deterministic across processes and machines (so Python's built-in ``hash``,
  which is salted per process, is unsuitable);
* uniformly distributed over the output space, so points land evenly.

We expose a small registry of hash functions, all producing integers in
``[0, 2**bits)``. MD5 and SHA-1 are used here purely for their distribution
properties, not for any security guarantee.
"""

from __future__ import annotations

import hashlib
from typing import Callable

HashFn = Callable[[str], int]

#: Size of the hash space used by default (a 64-bit ring).
RING_BITS = 64
RING_SIZE = 1 << RING_BITS


def _digest_to_int(digest: bytes, bits: int = RING_BITS) -> int:
    """Take the leading ``bits`` of a digest as a big-endian integer."""
    nbytes = bits // 8
    return int.from_bytes(digest[:nbytes], "big")


def md5_hash(key: str) -> int:
    return _digest_to_int(hashlib.md5(key.encode("utf-8")).digest())


def sha1_hash(key: str) -> int:
    return _digest_to_int(hashlib.sha1(key.encode("utf-8")).digest())


def blake2b_hash(key: str) -> int:
    return _digest_to_int(hashlib.blake2b(key.encode("utf-8"), digest_size=8).digest())


def fnv1a_64(key: str) -> int:
    """Fowler–Noll–Vo 1a, a fast non-cryptographic hash.

    Its raw output is poorly mixed for short, similar inputs ("node-1#0",
    "node-1#1", ...), so we finish with a splitmix64-style avalanche step.
    """
    h = 0xCBF29CE484222325
    for byte in key.encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    # splitmix64 finalizer for better bit dispersion
    h ^= h >> 30
    h = (h * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    h ^= h >> 27
    h = (h * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    h ^= h >> 31
    return h


HASH_FUNCTIONS: dict[str, HashFn] = {
    "md5": md5_hash,
    "sha1": sha1_hash,
    "blake2b": blake2b_hash,
    "fnv1a": fnv1a_64,
}


def get_hash(name: str) -> HashFn:
    try:
        return HASH_FUNCTIONS[name]
    except KeyError:
        raise ValueError(
            f"unknown hash function {name!r}; choose from {sorted(HASH_FUNCTIONS)}"
        ) from None

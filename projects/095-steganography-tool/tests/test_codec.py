import random

import pytest

from stego import codec
from stego.codec import StegoError


def cover(n=4000, seed=1):
    rng = random.Random(seed)
    return bytearray(rng.randrange(256) for _ in range(n))


@pytest.mark.parametrize("bits", [1, 2, 3, 4])
def test_roundtrip(bits):
    ch = cover()
    msg = "héllo, wörld — steganography ✓".encode()
    codec.embed(ch, msg, bits=bits)
    assert codec.extract(bytes(ch)) == msg


def test_only_low_bits_change():
    original = cover()
    ch = bytearray(original)
    codec.embed(ch, b"x" * 50, bits=2)
    for a, b in zip(original, ch):
        assert a >> 2 == b >> 2  # high 6 bits untouched


def test_empty_message():
    ch = cover()
    codec.embed(ch, b"")
    assert codec.extract(bytes(ch)) == b""


def test_capacity_exact_fit_and_overflow():
    ch = cover(1000)
    cap = codec.capacity(len(ch), 1)
    assert cap == (1000 - 13 * 8) // 8
    codec.embed(ch, b"a" * cap)
    assert codec.extract(bytes(ch)) == b"a" * cap
    with pytest.raises(StegoError, match="holds at most"):
        codec.embed(cover(1000), b"a" * (cap + 1))


def test_capacity_tiny_image_is_zero():
    assert codec.capacity(10) == 0


def test_no_message_detected():
    with pytest.raises(StegoError, match="no hidden message"):
        codec.extract(bytes(cover()))


def test_password_roundtrip_and_ciphertext_differs():
    plain = cover()
    enc = cover()
    msg = b"attack at dawn" * 3
    codec.embed(plain, msg)
    codec.embed(enc, msg, password="s3cret", salt=b"\x00" * 16)
    assert codec.extract(bytes(enc), password="s3cret") == msg
    # The stored payload bits should not equal the plaintext bits.
    assert plain[200:400] != enc[200 + 128:400 + 128]


def test_wrong_or_missing_password():
    ch = cover()
    codec.embed(ch, b"top secret", password="right")
    with pytest.raises(StegoError, match="wrong password"):
        codec.extract(bytes(ch), password="wrong")
    with pytest.raises(StegoError, match="password-protected"):
        codec.extract(bytes(ch))


def test_tampering_detected():
    ch = cover()
    codec.embed(ch, b"integrity matters")
    payload_start = codec.HEADER_LEN * 8
    ch[payload_start] ^= 1  # flip one hidden bit
    with pytest.raises(StegoError, match="checksum"):
        codec.extract(bytes(ch))


def test_corrupt_length_rejected():
    ch = cover(800)
    codec.embed(ch, b"hi")
    # overwrite length field (bytes 5..8 of header) with 0xFFFFFFFF
    for i in range(5 * 8, 9 * 8):
        ch[i] |= 1
    with pytest.raises(StegoError, match="exceeds image capacity"):
        codec.extract(bytes(ch))


def test_invalid_bits():
    with pytest.raises(StegoError):
        codec.embed(cover(), b"x", bits=5)

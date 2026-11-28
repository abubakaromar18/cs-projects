import pytest

from wol.packet import (
    BASE_LENGTH,
    InvalidPacketError,
    MagicPacket,
    build_magic_packet,
    decode_magic_packet,
    find_magic_packet,
    parse_password,
)

MAC = "01:23:45:67:89:ab"
RAW = bytes.fromhex("0123456789ab")


def test_layout():
    pkt = build_magic_packet(MAC)
    assert len(pkt) == BASE_LENGTH == 102
    assert pkt[:6] == b"\xff" * 6
    for i in range(16):
        assert pkt[6 + 6 * i : 12 + 6 * i] == RAW


def test_accepts_raw_bytes():
    assert build_magic_packet(RAW) == build_magic_packet(MAC)


def test_password_variants():
    assert build_magic_packet(MAC, "11:22:33:44:55:66")[-6:] == bytes.fromhex("112233445566")
    assert build_magic_packet(MAC, "192.168.1.1")[-4:] == bytes([192, 168, 1, 1])
    assert len(build_magic_packet(MAC, b"\x01\x02\x03\x04")) == 106
    with pytest.raises(InvalidPacketError):
        build_magic_packet(MAC, b"\x01\x02")
    with pytest.raises(InvalidPacketError):
        parse_password("not-a-password")
    with pytest.raises(InvalidPacketError):
        parse_password("300.1.1.1")


def test_roundtrip():
    assert decode_magic_packet(build_magic_packet(MAC)) == MagicPacket(RAW)
    pw = bytes.fromhex("a1b2c3d4e5f6")
    decoded = decode_magic_packet(build_magic_packet(MAC, pw))
    assert decoded.password == pw and decoded.mac_str == MAC
    assert MagicPacket(RAW, pw).to_bytes() == build_magic_packet(MAC, pw)


def test_decode_rejects_corruption():
    pkt = bytearray(build_magic_packet(MAC))
    with pytest.raises(InvalidPacketError):
        decode_magic_packet(bytes(pkt[:-1]))
    bad_sync = bytearray(pkt); bad_sync[0] = 0
    with pytest.raises(InvalidPacketError, match="sync"):
        decode_magic_packet(bytes(bad_sync))
    bad_body = bytearray(pkt); bad_body[50] ^= 0xFF
    with pytest.raises(InvalidPacketError, match="repeated"):
        decode_magic_packet(bytes(bad_body))


def test_find_embedded_like_a_nic():
    pkt = build_magic_packet(MAC)
    assert find_magic_packet(b"junk header" + pkt + b"trailer").mac == RAW
    # Extra leading 0xFF bytes still sync correctly.
    assert find_magic_packet(b"\xff\xff\xff" + pkt).mac == RAW
    # A false start before the real one is skipped.
    assert find_magic_packet(b"\xff" * 6 + b"nope" + pkt).mac == RAW
    assert find_magic_packet(b"\xff" * 6 + RAW * 15) is None
    assert find_magic_packet(b"") is None


def test_find_broadcast_mac_edge_case():
    # All-FF MAC makes the sync stream indistinguishable from the body.
    pkt = build_magic_packet("ff:ff:ff:ff:ff:ff")
    assert find_magic_packet(pkt).mac == b"\xff" * 6

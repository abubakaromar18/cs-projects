import pytest

from wol.mac import (
    InvalidMacError,
    format_mac,
    is_broadcast,
    is_locally_administered,
    is_multicast,
    is_valid_mac,
    normalize_mac,
    parse_mac,
)

RAW = bytes.fromhex("aabbccddeeff")


@pytest.mark.parametrize(
    "text",
    ["AA:BB:CC:DD:EE:FF", "aa-bb-cc-dd-ee-ff", "aabb.ccdd.eeff", "AABBCCDDEEFF", "  aa:bb:cc:dd:ee:ff\n"],
)
def test_accepts_common_notations(text):
    assert parse_mac(text) == RAW


@pytest.mark.parametrize(
    "text",
    ["", "aa:bb:cc:dd:ee", "aa:bb:cc:dd:ee:ff:00", "aa:bb-cc:dd:ee:ff", "gg:bb:cc:dd:ee:ff", "aabbccddeef", "a:b:c:d:e:f"],
)
def test_rejects_bad_input(text):
    with pytest.raises(InvalidMacError):
        parse_mac(text)
    assert not is_valid_mac(text)


def test_format_and_normalize():
    assert format_mac(RAW) == "aa:bb:cc:dd:ee:ff"
    assert format_mac(RAW, "-") == "aa-bb-cc-dd-ee-ff"
    assert normalize_mac("AABB.CCDD.EEFF") == "aa:bb:cc:dd:ee:ff"
    with pytest.raises(InvalidMacError):
        format_mac(b"\x00" * 5)


def test_address_bits():
    assert is_broadcast(b"\xff" * 6)
    assert is_multicast(bytes.fromhex("01005e000001"))
    assert not is_multicast(bytes.fromhex("001122334455"))
    assert is_locally_administered(bytes.fromhex("020000000001"))
    assert not is_locally_administered(bytes.fromhex("001122334455"))

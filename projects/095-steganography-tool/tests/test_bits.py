import pytest

from stego import bits


@pytest.mark.parametrize("width", range(1, 9))
def test_roundtrip_all_widths(width):
    data = bytes(range(256))
    chunks = list(bits.to_chunks(data, width))
    assert len(chunks) == bits.chunks_needed(len(data), width)
    assert all(0 <= c < (1 << width) for c in chunks)
    assert bits.from_chunks(chunks, width, len(data)) == data


def test_msb_first_order():
    assert list(bits.to_chunks(b"\xa5", 1)) == [1, 0, 1, 0, 0, 1, 0, 1]
    assert list(bits.to_chunks(b"\xa5", 4)) == [0xA, 0x5]


def test_padding_on_last_chunk():
    # 8 bits at width 3 -> 3 chunks, last one padded: 101|001|01(0)
    assert list(bits.to_chunks(b"\xa5", 3)) == [0b101, 0b001, 0b010]


def test_from_chunks_too_short():
    with pytest.raises(ValueError):
        bits.from_chunks([1, 0, 1], 1, 1)


def test_invalid_width():
    with pytest.raises(ValueError):
        list(bits.to_chunks(b"x", 0))

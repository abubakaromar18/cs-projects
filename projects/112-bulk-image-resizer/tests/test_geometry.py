import random

import pytest

from imgbatch.geometry import SizeSpec, compute_layout, parse_size


@pytest.mark.parametrize("text, expected", [
    ("800x600", SizeSpec(800, 600)),
    (" 800X600 ", SizeSpec(800, 600)),
    ("800x", SizeSpec(width=800)),
    ("x600", SizeSpec(height=600)),
    ("1600", SizeSpec(1600, 1600)),
    ("12.5%", SizeSpec(percent=12.5)),
])
def test_parse_size(text, expected):
    assert parse_size(text) == expected


@pytest.mark.parametrize("text", ["", "x", "0x10", "-5x5", "10x10x10", "0%", "2000%", "99999x1", "big"])
def test_parse_size_rejects(text):
    with pytest.raises(ValueError):
        parse_size(text)


@pytest.mark.parametrize("spec, mode, size, canvas", [
    ("100x100", "fit", (100, 50), (100, 50)),
    ("100x100", "fill", (100, 100), (100, 100)),
    ("100x100", "pad", (100, 50), (100, 100)),
    ("100x100", "stretch", (100, 100), (100, 100)),
    ("100x", "fill", (100, 50), (100, 50)),
    ("x100", "fit", (200, 100), (200, 100)),
    ("25%", "fit", (100, 50), (100, 50)),
])
def test_modes(spec, mode, size, canvas):
    layout = compute_layout((400, 200), parse_size(spec), mode)
    assert (layout.size, layout.canvas) == (size, canvas)


def test_fill_crops_the_centre():
    assert compute_layout((400, 200), SizeSpec(100, 100), "fill").box == (100, 0, 300, 200)
    assert compute_layout((200, 400), SizeSpec(100, 100), "fill").box == (0, 100, 200, 300)


def test_pad_offset_centres():
    assert compute_layout((400, 200), SizeSpec(100, 100), "pad").offset == (0, 25)


def test_small_images_are_not_enlarged_by_default():
    assert compute_layout((40, 20), SizeSpec(100, 100), "fit").size == (40, 20)
    assert compute_layout((40, 20), SizeSpec(100, 100), "fill").size == (20, 20)
    assert compute_layout((40, 20), SizeSpec(100, 100), "stretch").size == (40, 20)
    assert compute_layout((40, 20), SizeSpec(percent=200)).size == (40, 20)
    padded = compute_layout((40, 20), SizeSpec(100, 100), "pad")
    assert (padded.size, padded.canvas, padded.offset) == ((40, 20), (100, 100), (30, 40))


def test_upscale():
    assert compute_layout((40, 20), SizeSpec(100, 100), "fit", upscale=True).size == (100, 50)
    assert compute_layout((40, 20), SizeSpec(100, 100), "fill", upscale=True).size == (100, 100)


def test_extreme_aspect_ratio_keeps_one_pixel():
    assert compute_layout((10_000, 2), SizeSpec(100, 100)).size == (100, 1)


def test_unknown_mode():
    with pytest.raises(ValueError):
        compute_layout((1, 1), SizeSpec(1, 1), "squash")


def test_invariants_hold_for_random_sizes():
    rng = random.Random(112)
    for _ in range(3000):
        source = rng.randint(1, 5000), rng.randint(1, 5000)
        spec = SizeSpec(rng.randint(1, 3000), rng.randint(1, 3000))
        for mode in ("fit", "fill", "pad", "stretch"):
            for upscale in (True, False):
                layout = compute_layout(source, spec, mode, upscale)
                left, top, right, bottom = layout.box
                assert 0 <= left < right <= source[0] + 1e-6
                assert 0 <= top < bottom <= source[1] + 1e-6
                assert 1 <= layout.size[0] <= layout.canvas[0] <= spec.width
                assert 1 <= layout.size[1] <= layout.canvas[1] <= spec.height
                assert min(layout.offset) >= 0
                if not upscale:
                    assert layout.size[0] <= source[0] and layout.size[1] <= source[1]

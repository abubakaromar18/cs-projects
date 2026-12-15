import io
import os

import pytest
from PIL import Image, ImageCms

from imgbatch.presets import Preset
from imgbatch.processor import GPS_IFD, normalise, render, write_atomic


def decode(encoded):
    image = Image.open(io.BytesIO(encoded.data))
    image.load()
    return image


def close(actual, expected, tolerance=6):
    return all(abs(a - b) <= tolerance for a, b in zip(actual, expected, strict=True))


def noise(size=(600, 400)):
    return Image.effect_noise(size, 80).convert("RGB")


@pytest.mark.parametrize("fmt", ["jpeg", "png", "webp", "gif", "tiff", "bmp"])
@pytest.mark.parametrize("mode", ["RGB", "RGBA", "L", "LA", "P", "1", "CMYK", "I;16"])
def test_every_mode_to_every_format(tmp_path, mode, fmt):
    image = Image.new("L", (80, 40), 255).convert("L")
    image = Image.new("I;16", (80, 40), 65535) if mode == "I;16" else image.convert(mode)
    path = tmp_path / "a.tiff"
    image.save(path)
    out = decode(render(path, Preset("p", "40x40"), fmt))
    assert out.size == (40, 20)
    assert close(out.convert("RGB").getpixel((20, 10)), (255, 255, 255))


def test_exif_orientation_is_applied_before_sizing(tmp_path):
    # Stored 400x200 with the left half red. Orientation 6 displays it as
    # 200x400, rotated clockwise, so red ends up on top.
    image = Image.new("RGB", (400, 200), "blue")
    image.paste("red", (0, 0, 200, 200))
    exif = Image.Exif()
    exif[0x0112] = 6
    path = tmp_path / "a.jpg"
    image.save(path, exif=exif, quality=95)
    encoded = render(path, Preset("p", "50x", metadata="keep"), "png")
    out = decode(encoded)
    assert encoded.source_size == (200, 400) and out.size == (50, 100)
    assert close(out.getpixel((25, 20)), (255, 0, 0))
    assert close(out.getpixel((25, 80)), (0, 0, 255))
    assert 0x0112 not in out.getexif()


def test_fill_keeps_the_centre_even_with_reduced_decoding(tmp_path):
    # Large enough that the JPEG is decoded at a fraction of its size.
    image = Image.new("RGB", (3000, 1000), "red")
    image.paste("lime", (1000, 0, 2000, 1000))
    path = tmp_path / "a.jpg"
    image.save(path, quality=95)
    out = decode(render(path, Preset("p", "100x100", mode="fill"), "png"))
    assert out.size == (100, 100)
    for x in (2, 50, 97):
        assert close(out.getpixel((x, 50)), (0, 255, 0), 12)


def test_transparency_kept_for_png_and_flattened_for_jpeg(make):
    path = make("a.png", (40, 40), (0, 0, 0, 0), "RGBA")
    preset = Preset("p", "20", background="#00ff00")
    assert decode(render(path, preset, "png")).getpixel((5, 5))[3] == 0
    assert close(decode(render(path, preset, "jpeg")).getpixel((5, 5)), (0, 255, 0))


def test_no_dark_fringe_when_resizing_alpha(tmp_path):
    # White next to fully transparent black: premultiplied filtering keeps
    # every visible pixel white.
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    image.paste((255, 255, 255, 255), (0, 0, 31, 64))
    image.save(tmp_path / "a.png")
    out = decode(render(tmp_path / "a.png", Preset("p", "16"), "png"))
    row = [out.getpixel((x, 8)) for x in range(16)]
    visible = [pixel for pixel in row if pixel[3] > 20]
    assert any(pixel[3] < 255 for pixel in visible)  # the edge really is blended
    assert all(min(pixel[:3]) > 240 for pixel in visible)


def test_transparent_palette_colour_survives(tmp_path):
    image = Image.new("P", (40, 40), 0)
    image.putpalette([255, 0, 0, 0, 0, 255])
    image.paste(1, (20, 0, 40, 40))
    image.save(tmp_path / "a.gif", transparency=0)
    out = decode(render(tmp_path / "a.gif", Preset("p", "20"), "png")).convert("RGBA")
    assert out.getpixel((3, 10))[3] == 0
    assert close(out.getpixel((16, 10)), (0, 0, 255, 255))


def test_pad_colours(make):
    preset = Preset("p", "100x100", mode="pad", background="blue")
    out = decode(render(make("a.png"), preset, "png"))
    assert out.size == (100, 100)
    assert out.getpixel((50, 5)) == (0, 0, 255)
    assert out.getpixel((50, 50)) == (255, 0, 0)
    clear = decode(render(make("b.png", mode="RGBA"), preset, "png"))
    assert clear.getpixel((50, 5))[3] == 0


def _photo_with_metadata(path):
    exif = Image.Exif()
    exif[0x8298] = "Omar"  # Copyright
    exif.get_ifd(0x8769).update({0xA002: 600, 0xA003: 400})
    exif.get_ifd(GPS_IFD).update({1: "N", 2: (41.0, 52.0, 0.0)})
    noise().save(path, exif=exif, comment=b"private note")
    with Image.open(path) as check:  # guard against a vacuous test
        assert check.getexif().get_ifd(GPS_IFD)


def test_metadata_policies(tmp_path):
    path = tmp_path / "a.jpg"
    _photo_with_metadata(path)

    stripped = render(path, Preset("p", "100"), "jpeg")
    assert not decode(stripped).getexif()
    assert b"private note" not in stripped.data

    private = decode(render(path, Preset("p", "100", metadata="no-gps"), "jpeg")).getexif()
    assert private[0x8298] == "Omar"
    assert GPS_IFD not in private and not private.get_ifd(GPS_IFD)

    kept = decode(render(path, Preset("p", "100", metadata="keep"), "jpeg")).getexif()
    assert kept.get_ifd(GPS_IFD)[1] == "N"
    assert kept.get_ifd(0x8769)[0xA002] == 100  # dimensions updated


def test_icc_profile_kept_only_when_it_matches(tmp_path):
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    noise().save(tmp_path / "rgb.png", icc_profile=srgb)
    noise().convert("L").save(tmp_path / "grey.png", icc_profile=srgb)
    assert decode(render(tmp_path / "rgb.png", Preset("p", "50"), "jpeg")).info["icc_profile"] == srgb
    assert "icc_profile" not in decode(render(tmp_path / "grey.png", Preset("p", "50"), "jpeg")).info


def test_16_bit_is_scaled_not_clipped():
    assert normalise(Image.new("I;16", (2, 2), 0x8000)).getpixel((0, 0)) == 128


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_size_limit_finds_the_best_quality(tmp_path, fmt):
    path = tmp_path / "a.png"
    noise().save(path)
    unlimited = render(path, Preset("p", "100%", quality=90), fmt)
    limit = len(unlimited.data) * 6 // 10 // 1024
    limited = render(path, Preset("p", "100%", quality=90, max_kb=limit), fmt)
    assert len(limited.data) <= limit * 1024 and not limited.notes
    better = render(path, Preset("p", "100%", quality=limited.quality + 1), fmt)
    assert len(better.data) > limit * 1024


def test_impossible_size_limit_is_reported(tmp_path):
    noise().save(tmp_path / "a.png")
    out = render(tmp_path / "a.png", Preset("p", "100%", max_kb=1), "jpeg")
    assert out.quality == 20 and "still over 1 KB" in out.notes[0]


def test_animation_note(tmp_path):
    frames = [Image.new("RGB", (20, 20), c) for c in ("red", "blue")]
    frames[0].save(tmp_path / "a.gif", save_all=True, append_images=frames[1:])
    out = render(tmp_path / "a.gif", Preset("p", "10"), "png")
    assert out.notes == ("only the first frame was used",)
    assert close(decode(out).convert("RGB").getpixel((5, 5)), (255, 0, 0))


def test_atomic_write_cleans_up_on_failure(tmp_path, monkeypatch):
    target = tmp_path / "new" / "a.bin"
    write_atomic(target, b"one")
    assert target.read_bytes() == b"one"

    def boom(*_):
        raise OSError("disk on fire")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        write_atomic(target, b"two")
    assert target.read_bytes() == b"one"
    assert os.listdir(target.parent) == ["a.bin"]

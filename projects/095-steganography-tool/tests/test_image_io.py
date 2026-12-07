import pytest
from PIL import Image

from stego import image_io
from stego.cli import main
from stego.codec import StegoError


@pytest.fixture
def cover_png(tmp_path):
    img = Image.new("RGB", (64, 48))
    img.putdata([(x * 4, y * 5, (x + y) % 256) for y in range(48) for x in range(64)])
    path = tmp_path / "cover.png"
    img.save(path)
    return path


def test_file_roundtrip(cover_png, tmp_path):
    out = tmp_path / "stego.png"
    image_io.hide_in_file(cover_png, out, "hidden in plain sight")
    assert image_io.reveal_from_file(out) == b"hidden in plain sight"
    with Image.open(out) as im:
        assert im.size == (64, 48)


def test_alpha_preserved(tmp_path):
    img = Image.new("RGBA", (40, 40), (10, 200, 30, 255))
    img.putpixel((0, 0), (1, 2, 3, 0))
    src = tmp_path / "a.png"
    img.save(src)
    out = tmp_path / "b.png"
    image_io.hide_in_file(src, out, "alpha", password="pw")
    with Image.open(out) as res:
        assert res.mode == "RGBA"
        assert res.getchannel("A").tobytes() == img.getchannel("A").tobytes()
    assert image_io.reveal_from_file(out, password="pw") == b"alpha"


def test_rejects_lossy_output(cover_png, tmp_path):
    with pytest.raises(StegoError, match="lossless"):
        image_io.hide_in_file(cover_png, tmp_path / "out.jpg", "x")


def test_jpeg_recompression_destroys_message(cover_png, tmp_path):
    out = tmp_path / "stego.png"
    image_io.hide_in_file(cover_png, out, "fragile")
    jpg = tmp_path / "re.jpg"
    with Image.open(out) as im:
        im.save(jpg, quality=95)
    with pytest.raises(StegoError):
        image_io.reveal_from_file(jpg)


def test_lsb_plane_and_stats(cover_png, tmp_path):
    out = tmp_path / "stego.png"
    image_io.hide_in_file(cover_png, out, "z" * 500)
    plane = tmp_path / "plane.png"
    image_io.lsb_plane(out, plane)
    with Image.open(plane) as im:
        assert set(im.tobytes()) <= {0, 255}
    stats = image_io.lsb_stats(out, sample=100)
    assert stats["channels"] == 100
    assert 0.0 <= stats["ones_ratio"] <= 1.0


def test_cli_hide_reveal(cover_png, tmp_path, capsys):
    out = tmp_path / "s.png"
    assert main(["hide", str(cover_png), str(out), "-m", "cli works", "-b", "2", "-p", "k"]) == 0
    assert "hid 9 bytes" in capsys.readouterr().out
    assert main(["reveal", str(out), "-p", "k"]) == 0
    assert capsys.readouterr().out == "cli works\n"
    assert main(["reveal", str(out), "-p", "nope"]) == 1
    assert "wrong password" in capsys.readouterr().err


def test_cli_capacity_and_demo(cover_png, capsys):
    assert main(["capacity", str(cover_png)]) == 0
    assert "1 bit(s)/channel" in capsys.readouterr().out
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "revealed    : 'Meet at the library" in out
    assert "wrong pass" in out

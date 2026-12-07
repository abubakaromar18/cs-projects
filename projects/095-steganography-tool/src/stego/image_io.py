"""Bridge between image files (via Pillow) and the channel-buffer codec.

Only the R, G and B channels carry data. Alpha is preserved untouched, because
hiding bits in fully transparent pixels is both fragile and easy to spot.
Output is always written as PNG: a lossy format such as JPEG would re-quantise
the pixels and destroy the low bits that hold the message.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from . import codec

LOSSLESS_SUFFIXES = {".png", ".bmp", ".tif", ".tiff"}


def load_rgb(path: str | Path) -> tuple[bytearray, Image.Image, Image.Image | None]:
    """Open an image and return (channel buffer, RGB image, alpha band or None)."""
    alpha = None
    with Image.open(path) as img:
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            img = img.convert("RGBA")
            alpha = img.getchannel("A")
        rgb = img.convert("RGB")
    return bytearray(rgb.tobytes()), rgb, alpha


def rebuild(channels: bytes, size: tuple[int, int], alpha: Image.Image | None) -> Image.Image:
    out = Image.frombytes("RGB", size, bytes(channels))
    if alpha is not None:
        out.putalpha(alpha)
    return out


def _check_output(path: Path) -> None:
    if path.suffix.lower() not in LOSSLESS_SUFFIXES:
        raise codec.StegoError(
            f"output must be a lossless format ({', '.join(sorted(LOSSLESS_SUFFIXES))}); "
            f"'{path.suffix or '(none)'}' would destroy the hidden bits"
        )


def image_capacity(path: str | Path, bits: int = 1, encrypted: bool = False) -> int:
    channels, _, _ = load_rgb(path)
    return codec.capacity(len(channels), bits, encrypted)


def hide_in_file(
    cover: str | Path,
    output: str | Path,
    message: str | bytes,
    *,
    bits: int = 1,
    password: str | None = None,
) -> int:
    """Hide ``message`` in ``cover`` and save the stego image to ``output``.

    Returns the number of payload bytes written.
    """
    output = Path(output)
    _check_output(output)
    data = message.encode("utf-8") if isinstance(message, str) else message
    channels, rgb, alpha = load_rgb(cover)
    codec.embed(channels, data, bits=bits, password=password)
    rebuild(channels, rgb.size, alpha).save(output)
    return len(data)


def reveal_from_file(path: str | Path, *, password: str | None = None) -> bytes:
    channels, _, _ = load_rgb(path)
    return codec.extract(bytes(channels), password=password)


def lsb_plane(path: str | Path, output: str | Path, bit: int = 0) -> None:
    """Write a black/white image of one bit-plane (a classic 'visual attack').

    Natural photos have a noisy-but-structured LSB plane; a region overwritten
    with message bits looks like uniform static, so this view often reveals
    where (and whether) data was hidden.
    """
    channels, rgb, _ = load_rgb(path)
    plane = bytes(255 if (c >> bit) & 1 else 0 for c in channels)
    Image.frombytes("RGB", rgb.size, plane).save(output)


def lsb_stats(path: str | Path, sample: int | None = None) -> dict[str, float]:
    """Fraction of 1s in the LSBs of the first ``sample`` channels.

    Embedding random-looking data pushes this toward exactly 0.5. On its own
    it is a weak signal (see README), but it illustrates steganalysis.
    """
    channels, _, _ = load_rgb(path)
    view = channels if sample is None else channels[:sample]
    ones = sum(c & 1 for c in view)
    return {"channels": len(view), "ones_ratio": ones / len(view) if view else 0.0}

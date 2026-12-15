"""Turn one source image into one encoded output.

Pipeline: open -> (JPEG) reduced decode -> orient -> normalise mode -> resample
-> pad -> flatten -> encode -> atomic write.
"""

from __future__ import annotations

import io
import os
import tempfile
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageCms, ImageColor, ImageOps

from .geometry import Layout, compute_layout, parse_size
from .presets import LOSSY, Preset

ORIENTATION, EXIF_IFD, GPS_IFD = 0x0112, 0x8769, 0x8825
EXIF_WIDTH, EXIF_HEIGHT = 0xA002, 0xA003
MIN_QUALITY = 20  # the size search will not go below this; artefacts get ugly


@dataclass(frozen=True)
class Encoded:
    data: bytes
    source_size: tuple[int, int]  # as displayed, i.e. after EXIF rotation
    size: tuple[int, int]
    quality: int | None  # None for lossless formats
    notes: tuple[str, ...] = ()


def normalise(image: Image.Image) -> Image.Image:
    """Convert any Pillow mode to L, LA, RGB or RGBA, which all resample well.

    Palette images in particular must be expanded: averaging palette *indices*
    would produce meaningless colours.
    """
    if image.mode in ("L", "RGB", "LA", "RGBA") and not image.has_transparency_data:
        return image
    if image.has_transparency_data:  # alpha channel or a "transparent colour" entry
        return image if image.mode in ("LA", "RGBA") else image.convert("RGBA")
    if image.mode == "1":
        return image.convert("L")
    if image.mode.startswith("I"):
        # 16-bit greyscale. Plain convert("L") would clip everything above 255.
        return image.convert("I").point(lambda v: v * (1 / 256)).convert("L")
    if image.mode == "CMYK" and (profile := image.info.get("icc_profile")):
        try:
            converted = ImageCms.profileToProfile(
                image, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                ImageCms.createProfile("sRGB"), outputMode="RGB",
            )
            if converted is not None:
                return converted
        except (ImageCms.PyCMSError, OSError):
            pass  # broken profile: fall back to the naive conversion
    return image.convert("RGB")


def resample(image: Image.Image, layout: Layout, original: tuple[int, int]) -> Image.Image:
    """Crop and scale in one step.

    ``layout`` is in the coordinates of the original image, while ``image`` may
    have been decoded at 1/2, 1/4 or 1/8 size, so the crop box is rescaled.
    Pillow premultiplies alpha while resampling, which avoids dark fringes.
    """
    fx, fy = image.width / original[0], image.height / original[1]
    left, top, right, bottom = layout.box
    box = (left * fx, top * fy, min(right * fx, image.width), min(bottom * fy, image.height))
    if layout.size == image.size and box == (0, 0, *image.size):
        return image.copy()
    return image.resize(layout.size, Image.Resampling.LANCZOS, box=box)


def pad(image: Image.Image, layout: Layout, background: tuple[int, ...]) -> Image.Image:
    """Centre the image on a background-coloured canvas."""
    if layout.canvas == layout.size:
        return image
    if image.mode in ("LA", "RGBA"):
        # Transparent images get transparent borders; flatten() colours them
        # later if the output format has no alpha channel.
        canvas = Image.new("RGBA", layout.canvas, (*background[:3], 0))
        canvas.paste(image.convert("RGBA"), layout.offset)
    else:
        canvas = Image.new("RGB", layout.canvas, background[:3])
        canvas.paste(image.convert("RGB"), layout.offset)
    return canvas


def flatten(image: Image.Image, background: tuple[int, ...]) -> Image.Image:
    """Composite a transparent image onto a solid background."""
    if image.mode not in ("LA", "RGBA"):
        return image
    image = image.convert("RGBA")
    base = Image.new("RGBA", image.size, (*background[:3], 255))
    return Image.alpha_composite(base, image).convert("RGB")


def _exif_bytes(exif: Image.Exif, policy: str, size: tuple[int, int]) -> bytes | None:
    """EXIF to embed, with the orientation already applied and dimensions fixed."""
    if policy == "strip" or not exif:
        return None
    exif.pop(ORIENTATION, None)
    details = exif.get_ifd(EXIF_IFD)
    if EXIF_WIDTH in details:
        details[EXIF_WIDTH], details[EXIF_HEIGHT] = size
    if policy == "no-gps":
        # get_ifd() caches sub-directories, so clear the cached copy as well.
        exif.get_ifd(GPS_IFD).clear()
        exif.pop(GPS_IFD, None)
    return exif.tobytes()


def _matching_profile(profile: bytes | None, mode: str) -> bytes | None:
    """Keep an ICC profile only if it describes the colour space we write."""
    wanted = b"GRAY" if mode in ("L", "LA") else b"RGB "
    return profile if profile and profile[16:20] == wanted else None


def _encode(image: Image.Image, fmt: str, quality: int, extras: dict) -> bytes:
    options: dict = dict(extras)
    if fmt == "jpeg":
        options.update(quality=quality, optimize=True, progressive=True)
    elif fmt == "webp":
        options.update(quality=quality, method=4)
    elif fmt == "png":
        options.update(optimize=True)
    elif fmt == "tiff":
        options.update(compression="tiff_deflate")
    buffer = io.BytesIO()
    image.save(buffer, fmt.upper(), **options)
    return buffer.getvalue()


def encode_within(
    image: Image.Image, fmt: str, quality: int, max_bytes: int, extras: dict
) -> tuple[bytes, int, bool]:
    """Find the highest quality (up to ``quality``) that fits in ``max_bytes``.

    File size grows with quality, so binary search needs about 7 encodes rather
    than up to 80. Returns (data, quality, whether the limit was met).
    """
    data = _encode(image, fmt, quality, extras)
    if len(data) <= max_bytes:
        return data, quality, True
    low, high = min(MIN_QUALITY, quality), quality - 1
    best: tuple[bytes, int] | None = None
    smallest = (data, quality)
    while low <= high:
        middle = (low + high) // 2
        data = _encode(image, fmt, middle, extras)
        if len(data) <= max_bytes:
            best, low = (data, middle), middle + 1
        else:
            if len(data) < len(smallest[0]):
                smallest = (data, middle)
            high = middle - 1
    return (*best, True) if best else (*smallest, False)


def render(source: Path, preset: Preset, fmt: str) -> Encoded:
    """Apply ``preset`` to ``source`` and return the encoded bytes."""
    notes: list[str] = []
    background = ImageColor.getrgb(preset.background)

    with warnings.catch_warnings():
        # Large-but-plausible images (90-179 MP) only warn; beyond that Pillow
        # raises DecompressionBombError, which is reported as a failure.
        warnings.simplefilter("ignore", Image.DecompressionBombWarning)
        with Image.open(source) as opened:
            if getattr(opened, "n_frames", 1) > 1 and opened.format != "MPO":
                notes.append("only the first frame was used")

            sideways = opened.getexif().get(ORIENTATION, 1) in (5, 6, 7, 8)
            original = opened.size[::-1] if sideways else opened.size
            layout = compute_layout(original, parse_size(preset.size), preset.mode, preset.upscale)

            if opened.format in ("JPEG", "MPO"):
                # Let libjpeg drop high frequencies while decoding. Asking for
                # twice the final scale leaves enough detail for Lanczos.
                scale = 2 * layout.size[0] / (layout.box[2] - layout.box[0])
                scale = max(scale, 2 * layout.size[1] / (layout.box[3] - layout.box[1]))
                if scale < 1:
                    opened.draft(None, (max(1, int(opened.width * scale)), max(1, int(opened.height * scale))))

            image = ImageOps.exif_transpose(opened)  # always returns a loaded copy

    exif, profile = image.getexif(), image.info.get("icc_profile")
    image = normalise(image)
    image = pad(resample(image, layout, original), layout, background)
    if fmt in ("jpeg", "bmp"):
        image = flatten(image, background)

    # Savers silently copy leftovers (comments, DPI, transparency) from ``info``.
    image.info = {}
    extras: dict = {}
    if fmt in ("jpeg", "png", "webp", "tiff"):
        if exif_data := _exif_bytes(exif, preset.metadata, image.size):
            extras["exif"] = exif_data
        if icc := _matching_profile(profile, image.mode):
            extras["icc_profile"] = icc  # colour data, not private: always kept

    quality = preset.quality if fmt in LOSSY else None
    if quality is None:
        data = _encode(image, fmt, 0, extras)
        if preset.max_kb is not None and len(data) > preset.max_kb * 1024:
            notes.append(f"{fmt} is lossless, so it could not be squeezed to {preset.max_kb} KB")
    elif preset.max_kb is None:
        data = _encode(image, fmt, quality, extras)
    else:
        data, quality, met = encode_within(image, fmt, quality, preset.max_kb * 1024, extras)
        if not met:
            notes.append(f"still over {preset.max_kb} KB at quality {quality}")
    return Encoded(data, original, image.size, quality, tuple(notes))


def write_atomic(path: Path, data: bytes) -> None:
    """Write via a temporary sibling and rename, so no reader (or Ctrl-C) ever
    sees a half-written image."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".imgbatch-", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        umask = os.umask(0)  # mkstemp creates 0600; restore normal permissions
        os.umask(umask)
        os.chmod(temporary, 0o666 & ~umask)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise

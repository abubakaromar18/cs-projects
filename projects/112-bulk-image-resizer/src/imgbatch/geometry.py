"""Pure resize arithmetic. Nothing here touches pixels, so it is easy to test.

Every mode is reduced to the same ``Layout``: take ``box`` from the source,
scale it to ``size``, then optionally centre the result on ``canvas``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MODES = ("fit", "fill", "pad", "stretch")
MAX_DIMENSION = 30_000  # sanity limit, protects against typos such as 80000x600


@dataclass(frozen=True)
class SizeSpec:
    """A parsed target size: a percentage, or a width and/or a height."""

    width: int | None = None
    height: int | None = None
    percent: float | None = None


@dataclass(frozen=True)
class Layout:
    box: tuple[float, float, float, float]  # region of the source to use
    size: tuple[int, int]  # what that region is scaled to
    canvas: tuple[int, int]  # final image size (larger than ``size`` when padded)

    @property
    def offset(self) -> tuple[int, int]:
        """Top-left corner that centres the scaled image on the canvas."""
        return (self.canvas[0] - self.size[0]) // 2, (self.canvas[1] - self.size[1]) // 2


def parse_size(text: str) -> SizeSpec:
    """Parse ``800x600``, ``800x``, ``x600``, ``1600`` (a square box) or ``50%``."""
    value = text.strip().lower()
    if match := re.fullmatch(r"(\d+(?:\.\d+)?)%", value):
        percent = float(match[1])
        if not 0 < percent <= 1000:
            raise ValueError(f"percentage must be above 0 and at most 1000: {text!r}")
        return SizeSpec(percent=percent)

    if re.fullmatch(r"\d+", value):
        value = f"{value}x{value}"
    match = re.fullmatch(r"(\d*)x(\d*)", value)
    if not match or not (match[1] or match[2]):
        raise ValueError(f"invalid size {text!r}; use 800x600, 800x, x600, 1600 or 50%")
    width, height = (int(part) if part else None for part in match.groups())
    for side in (width, height):
        if side is not None and not 1 <= side <= MAX_DIMENSION:
            raise ValueError(f"dimensions must be between 1 and {MAX_DIMENSION}: {text!r}")
    return SizeSpec(width, height)


def _scaled(size: tuple[float, float], factor: float) -> tuple[int, int]:
    """Scale a size, rounding to whole pixels but never down to zero."""
    return max(1, round(size[0] * factor)), max(1, round(size[1] * factor))


def compute_layout(
    source: tuple[int, int], spec: SizeSpec, mode: str = "fit", upscale: bool = False
) -> Layout:
    """Work out how ``source`` should be cropped, scaled and padded.

    fit      scale to fit inside the box, keeping the aspect ratio
    fill     scale to cover the box, cropping the overflow equally on both sides
    pad      like fit, then add borders so the output is exactly the box
    stretch  ignore the aspect ratio

    Without ``upscale`` pixels are never enlarged: ``fill`` then returns a
    smaller image of the requested shape rather than a blurry one.
    """
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}; choose from {', '.join(MODES)}")
    sw, sh = source
    full = (0.0, 0.0, float(sw), float(sh))

    # A percentage or a single dimension fixes one scale factor, so the
    # aspect ratio is preserved and the mode has nothing left to decide.
    if spec.percent is not None or spec.width is None or spec.height is None:
        if spec.percent is not None:
            factor = spec.percent / 100
        elif spec.width is not None:
            factor = spec.width / sw
        else:
            assert spec.height is not None
            factor = spec.height / sh
        size = _scaled(source, factor if upscale else min(factor, 1.0))
        return Layout(full, size, size)

    tw, th = spec.width, spec.height

    if mode == "stretch":
        size = (tw, th) if upscale else (min(tw, sw), min(th, sh))
        return Layout(full, size, size)

    if mode == "fill":
        factor = max(tw / sw, th / sh)
        # Source region with the target's shape; one of its sides spans the source.
        crop_w, crop_h = min(sw, tw / factor), min(sh, th / factor)
        left, top = (sw - crop_w) / 2, (sh - crop_h) / 2
        size = (tw, th)
        if factor > 1 and not upscale:
            size = _scaled(size, 1 / factor)
        return Layout((left, top, left + crop_w, top + crop_h), size, size)

    factor = min(tw / sw, th / sh)
    size = _scaled(source, factor if upscale else min(factor, 1.0))
    # Rounding can never exceed the box, but clamp so ``offset`` is always >= 0.
    size = (min(size[0], tw), min(size[1], th))
    return Layout(full, size, (tw, th) if mode == "pad" else size)

"""Presets: named, validated bundles of resize settings."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

from PIL import ImageColor

from .geometry import MODES, parse_size

# Output format -> file extension. "keep" means "same as the source".
FORMATS = {
    "jpeg": "jpg",
    "png": "png",
    "webp": "webp",
    "gif": "gif",
    "tiff": "tiff",
    "bmp": "bmp",
}
LOSSY = {"jpeg", "webp"}  # formats with a quality setting
METADATA = ("strip", "no-gps", "keep")


class PresetError(ValueError):
    """A preset or option is invalid. The message is meant for the user."""


@dataclass(frozen=True)
class Preset:
    name: str
    size: str
    mode: str = "fit"
    format: str = "keep"
    quality: int = 85
    background: str = "white"
    upscale: bool = False
    max_kb: int | None = None
    metadata: str = "strip"
    description: str = ""

    def __post_init__(self) -> None:
        """Validate eagerly, so a typo fails before any image is processed."""
        # bool is a subclass of int, hence the explicit exclusion.
        for key in ("name", "size", "mode", "format", "background", "metadata", "description"):
            if not isinstance(getattr(self, key), str):
                self._fail(f"{key} must be a string")
        for key in ("quality", "max_kb"):
            value = getattr(self, key)
            if key == "max_kb" and value is None:
                continue
            if not isinstance(value, int) or isinstance(value, bool):
                self._fail(f"{key} must be a whole number")
        if not isinstance(self.upscale, bool):
            self._fail("upscale must be true or false")

        if not self.name or self.name in {".", ".."} or set(self.name) & set('/\\'):
            self._fail("a preset name cannot be empty or contain path separators")
        try:
            parse_size(self.size)
            ImageColor.getrgb(self.background)
        except ValueError as error:
            self._fail(str(error))
        if self.mode not in MODES:
            self._fail(f"mode must be one of {', '.join(MODES)}")
        if self.format != "keep" and self.format not in FORMATS:
            self._fail(f"format must be keep or one of {', '.join(FORMATS)}")
        if self.metadata not in METADATA:
            self._fail(f"metadata must be one of {', '.join(METADATA)}")
        if not 1 <= self.quality <= 100:
            self._fail("quality must be between 1 and 100")
        if self.max_kb is not None:
            if self.max_kb < 1:
                self._fail("max_kb must be at least 1")
            if self.format != "keep" and self.format not in LOSSY:
                self._fail("max_kb needs a lossy format (jpeg or webp)")

    def _fail(self, message: str) -> None:
        raise PresetError(f"preset {self.name!r}: {message}")

    def override(self, **changes: Any) -> Preset:
        """Copy with the given settings replaced; ``None`` means "leave alone"."""
        return replace(self, **{k: v for k, v in changes.items() if v is not None})


BUILTIN = {
    preset.name: preset
    for preset in (
        Preset("thumbnail", "200x200", mode="fill", format="jpeg", quality=80,
               description="Square cropped thumbnail"),
        Preset("avatar", "256x256", mode="fill", format="png",
               description="Square profile picture, transparency kept"),
        Preset("web", "1600", format="webp", quality=82,
               description="Longest edge 1600, modern format"),
        Preset("email", "1024", format="jpeg", quality=80, max_kb=300,
               description="Longest edge 1024, under 300 KB"),
        Preset("social", "1200x630", mode="fill", format="jpeg", quality=88,
               description="Link preview card"),
        Preset("hd", "1920x1080", quality=90,
               description="Fits a Full HD screen, same format"),
    )
}


def load_presets(path: Path | None = None) -> dict[str, Preset]:
    """Built-in presets, plus those in a TOML file's ``[presets.NAME]`` tables."""
    presets = dict(BUILTIN)
    if path is None:
        return presets
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except OSError as error:
        raise PresetError(f"cannot read {path}: {error.strerror}") from error
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise PresetError(f"{path} is not valid TOML: {error}") from error

    tables = data.get("presets")
    if not isinstance(tables, dict):
        raise PresetError(f"{path} has no [presets.NAME] tables")
    allowed = {field.name for field in fields(Preset)} - {"name"}
    for name, table in tables.items():
        if not isinstance(table, dict):
            raise PresetError(f"preset {name!r}: expected a table")
        if unknown := set(table) - allowed:
            raise PresetError(f"preset {name!r}: unknown setting {', '.join(sorted(unknown))}")
        if "size" not in table:
            raise PresetError(f"preset {name!r}: size is required")
        presets[name] = Preset(name=name, **table)
    return presets

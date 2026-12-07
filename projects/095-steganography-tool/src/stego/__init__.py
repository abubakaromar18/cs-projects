"""LSB steganography: hide text inside the low bits of image pixels."""

from .codec import (
    StegoError,
    capacity,
    embed,
    extract,
)
from .image_io import hide_in_file, reveal_from_file

__all__ = [
    "StegoError",
    "capacity",
    "embed",
    "extract",
    "hide_in_file",
    "reveal_from_file",
]
__version__ = "1.0.0"

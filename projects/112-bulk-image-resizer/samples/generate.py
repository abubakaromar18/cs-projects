"""Create a few synthetic images so the demo needs no binary files in git.

Usage: python samples/generate.py OUTPUT_DIR
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw


def landscape(width: int, height: int) -> Image.Image:
    """A sky gradient with a sun and two hills."""
    sky = Image.linear_gradient("L").resize((width, height))
    image = Image.merge(
        "RGB",
        (sky.point(lambda v: 60 + v // 2), sky.point(lambda v: 110 + v // 3), sky.point(lambda v: 220 - v // 4)),
    )
    draw = ImageDraw.Draw(image)
    r = height // 10
    draw.ellipse((width * 0.7 - r, height * 0.25 - r, width * 0.7 + r, height * 0.25 + r), fill="#ffe08a")
    draw.ellipse((-width * 0.2, height * 0.65, width * 0.7, height * 1.6), fill="#2f6b4f")
    draw.ellipse((width * 0.4, height * 0.75, width * 1.3, height * 1.7), fill="#1f4d3a")
    return image


def main(out: Path) -> None:
    (out / "trip").mkdir(parents=True, exist_ok=True)
    landscape(2400, 1600).save(out / "hills.jpg", quality=95)
    landscape(1200, 1800).save(out / "trip" / "portrait.png")

    # Stored sideways with EXIF orientation 6, as phones do.
    exif = Image.Exif()
    exif[0x0112] = 6
    landscape(1200, 1800).transpose(Image.Transpose.ROTATE_90).save(
        out / "trip" / "phone.jpg", quality=92, exif=exif
    )

    logo = Image.new("RGBA", (500, 300), (0, 0, 0, 0))
    ImageDraw.Draw(logo).rounded_rectangle((40, 40, 460, 260), 60, fill=(220, 70, 60, 200))
    logo.save(out / "logo.png")
    print(f"wrote 4 images to {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))

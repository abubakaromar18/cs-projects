# Bulk Image Resizer (`imgbatch`)

A Python + [Pillow](https://python-pillow.org) command-line tool that resizes, crops, pads and
converts whole folders of images in parallel, using reusable **presets**.

```console
$ imgbatch photos/ -r -o out/ -p thumbnail -p web
```

## Features

- **Six built-in presets** (`thumbnail`, `avatar`, `web`, `email`, `social`, `hd`), plus your own in a TOML file.
  Any setting can be overridden with a flag, and several presets can run in one go.
- **Four resize modes:** `fit`, `fill` (centre crop), `pad` (borders) and `stretch`. Sizes can be
  `800x600`, `800x`, `x600`, `1600` (longest edge) or `50%`. Small images are never enlarged unless you pass `--upscale`.
- **Reads and writes** JPEG, PNG, WebP, GIF, TIFF and BMP.
- **File-size limit:** `--max-kb 300` finds the best JPEG/WebP quality that fits.
- **Correct pixels:** honours EXIF rotation, avoids dark fringes around transparency, expands palettes, scales
  16-bit greyscale, and converts CMYK using its colour profile.
- **Private by default:** EXIF (including GPS location) and comments are removed. Use `--metadata no-gps` or `keep` to retain them.
- **Safe batches:** originals are never overwritten, writes are atomic, name clashes are numbered, one corrupt
  file does not stop the rest, and `--dry-run` shows the exact plan.

## Key CS concepts

| Concept | Where |
| --- | --- |
| **Aspect-ratio geometry** as pure functions: every mode reduces to one `Layout` (source box → size → canvas) | `geometry.py` |
| **Resampling / anti-aliasing:** Lanczos filtering, with premultiplied alpha | `processor.resample` |
| **Frequency-domain shortcut:** JPEG's DCT blocks let the decoder produce a 1/2, 1/4 or 1/8 scale image directly | `processor.render` |
| **Binary search on the answer:** highest quality under a byte limit in about 7 encodes | `processor.encode_within` |
| **Data parallelism** with a process pool and per-job error isolation | `batch.run` |
| **Plan / execute separation:** clashes are resolved up front, so workers need no locks | `batch.plan` |
| **Atomic file replacement:** temporary file + rename | `processor.write_atomic` |
| **Property-based style testing:** geometry invariants checked over 3,000 random sizes | `tests/test_geometry.py` |

## Project layout

```
src/imgbatch/
  geometry.py    size parsing and resize arithmetic (no image code)
  presets.py     Preset dataclass, validation, built-ins, TOML loading
  processor.py   one image: decode, orient, resample, pad, encode, write
  batch.py       discovery, naming, planning, parallel execution
  cli.py         arguments and reporting
samples/         demo image generator and example presets.toml
tests/           pytest suite
```

## Install, run, test

Requires Python 3.11+ (for `tomllib`) and Pillow 10.1+.

```bash
python3 -m venv .venv && . .venv/bin/activate
make install     # pip install -e ".[test]"
make test        # run the test suite
make demo        # generate sample images and process them into samples/out/
```

Without installing the package (Pillow is still needed): `PYTHONPATH=src python3 -m imgbatch --help`.

## Usage

```bash
imgbatch --list-presets
imgbatch photos/ -o small/ -s 50%                          # no preset needed
imgbatch photos/ -o webp/ -f webp                          # convert only
imgbatch photos/ -o cards/ -p social --background navy     # preset + override
imgbatch photos/ -r -o out/ --config samples/presets.toml -p forum
imgbatch photos/ -r -o out/ -p web --existing update       # only changed sources
imgbatch photos/ -o out/ -p web --name "{index:03}-{stem}.{ext}" --dry-run
```

Output from `make demo` (excerpt):

```
ok    samples/photos/hills.jpg -> samples/out/thumbnail/hills.jpg  2400x1600 -> 200x200 q80  137.6 KB -> 2.6 KB
ok    samples/photos/hills.jpg -> samples/out/web/hills.webp  2400x1600 -> 1600x1067 q82  137.6 KB -> 12.0 KB
ok    samples/photos/trip/phone.jpg -> samples/out/trip/web/phone.webp  1200x1800 -> 1067x1600 q82  66.9 KB -> 12.2 KB
...
12 written, 0 skipped, 0 failed, 663.8 KB -> 92.6 KB (-86%)
```

### Custom presets

```toml
[presets.polaroid]
size = "640x640"         # required; everything else is optional
mode = "pad"             # fit | fill | pad | stretch
format = "jpeg"          # keep | jpeg | png | webp | gif | tiff | bmp
quality = 88
background = "#fdfaf3"   # padding, and transparency when the format has none
upscale = false
max_kb = 200
metadata = "strip"       # strip | no-gps | keep
```

### Good to know

- Sub-folders are mirrored in the output, and `--name` is applied inside each one.
- Existing outputs are **skipped** by default. After changing a preset, use `--existing overwrite`.
- Animated and multi-page files are reduced to their first frame, with a note in the output.
- Output is 8 bits per channel.
- Exit status: `0` success, `1` some images failed, `2` invalid usage.

## Possible extensions

- Resize in linear light instead of gamma-encoded sRGB
- Content-aware cropping (entropy or saliency) for `fill`
- Keep animation frames for GIF and WebP
- Text or logo watermarks
- A content-hash cache so a changed preset invalidates old outputs automatically
- AVIF output and `<img srcset>` generation

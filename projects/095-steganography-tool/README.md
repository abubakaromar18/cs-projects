# 095 · Steganography Tool

A small command-line tool that hides text (or any bytes) inside the
**least-significant bits (LSBs)** of a lossless image, and gets it back out.
The changed pixels differ from the original by at most 1 (at the default
setting), which is invisible to the eye. The tool also includes two basic
**steganalysis** helpers, so you can see how hidden data gets detected.

> Educational project. The optional password feature is a simple XOR
> keystream for learning purposes, not vetted encryption. For real secrets,
> encrypt with a proper library first and hide the ciphertext.

## Features

- `hide` / `reveal` text or files in PNG, BMP or TIFF images
- 1–4 bits per colour channel (a capacity vs. visibility trade-off)
- A self-describing header with magic bytes, length and **CRC32** so it can
  detect a missing message, a modified image or a wrong password
- Optional password scrambling (PBKDF2 key + SHA-256 counter-mode keystream,
  random per-message salt)
- Leaves the alpha channel untouched and refuses lossy output formats
- `plane` exports a bit-plane image (the "visual attack")
- `stats` reports the LSB ones-ratio, a simple statistical signal

## CS concepts demonstrated

| Concept | Where |
|---|---|
| Bit manipulation: masks, shifts, packing bytes into *n*-bit chunks | `bits.py`, `codec._write/_read` |
| Binary file formats and headers (`struct`, big-endian, magic numbers, flags bit-field) | `codec.py` |
| Error detection with checksums (CRC32) | `codec.embed/extract` |
| Key derivation and stream ciphers (PBKDF2, counter-mode keystream, XOR) | `keystream.py` |
| Lossless vs. lossy compression (why JPEG breaks LSB steganography) | `image_io.py`, tests |
| Steganalysis: bit-plane visualisation and bias statistics | `image_io.lsb_plane/lsb_stats` |
| Separation of concerns: the pure codec works on a byte buffer; file I/O is a thin layer | package layout |

## Data layout

```
channel samples:  R G B R G B R G B ...   (alpha is never used)

header, 1 bit per channel:
  "STG1" (4B) | flags (1B) | length (4B) | CRC32 of plaintext (4B) | salt (16B, if password)
payload, `bits` bits per channel:
  message bytes (XOR-scrambled if a password was given)
```

The header always uses 1 bit per channel, so the decoder can read the flags
(which record the payload's bits-per-channel) before reading the payload.

Capacity at *b* bits per channel ≈ `(width × height × 3 − 104) × b / 8` bytes.
A 1920×1080 image holds about 777 KB at 1 bit per channel.

## Project layout

```
src/stego/
  bits.py       bytes <-> n-bit chunks
  codec.py      header format, embed/extract on a channel buffer
  keystream.py  optional password scrambling (educational)
  image_io.py   Pillow bridge, bit-plane and stats helpers
  cli.py        argparse command-line interface
tests/          pytest suite (33 tests)
```

## Build, run, test

Requires Python 3.10+ and Pillow.

```bash
make install            # pip install -e '.[test]'
make test               # python3 -m pytest -q
make demo               # self-contained walkthrough

# or without installing:
PYTHONPATH=src python3 -m stego --help
```

## Usage

```bash
stego capacity photo.png
stego hide photo.png secret.png -m "the eagle has landed"
stego reveal secret.png
stego hide photo.png secret.png -f notes.txt -b 2 -P   # prompt for a password
stego reveal secret.png -P -o notes-recovered.txt
stego plane secret.png plane.png      # look at bit-plane 0
stego stats secret.png --sample 2000
```

Example `make demo` output:

```
cover image : 160x120 gradient, capacity 7,187 bytes at 1 bit/channel
hidden      : 'Meet at the library at 7. Bring the blue notebook.' (password-scrambled)
distortion  : 285 of 57,600 channel values changed, max difference 1
revealed    : 'Meet at the library at 7. Bring the blue notebook.'
wrong pass  : checksum mismatch: wrong password or corrupted image
```

About half of the embedded bits already match the cover's LSB, which is why
only about 285 of the roughly 630 channels used actually change.

## Limitations

- Sequential LSB embedding is easy to detect: the plane view shows a band of
  static at the top of the image, and chi-square / RS analysis find it reliably.
- Any lossy re-encoding, resizing or screenshot destroys the message. There is
  a test that shows a quality-95 JPEG re-save breaks it.
- The CRC detects accidental changes, not deliberate forgery.

## Possible extensions

- Scatter bits over pseudo-random pixel positions seeded by the password
- Replace the XOR keystream with AES-GCM from `cryptography`
- Use LSB *matching* (±1) instead of replacement to defeat the pairs-of-values chi-square test
- Implement chi-square and RS steganalysis and score images automatically
- Hide data in the DCT coefficients of JPEGs (JSteg/F5 style), or in WAV audio samples

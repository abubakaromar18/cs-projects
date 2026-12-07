"""Command-line interface: ``stego hide|reveal|capacity|plane|stats|demo``."""

from __future__ import annotations

import argparse
import getpass
import sys
import tempfile
from pathlib import Path

from . import image_io
from .codec import StegoError


def _read_message(args: argparse.Namespace) -> bytes:
    if args.message is not None:
        return args.message.encode("utf-8")
    if args.file is not None:
        return Path(args.file).read_bytes()
    return sys.stdin.buffer.read()


def _password(args: argparse.Namespace) -> str | None:
    if getattr(args, "ask_password", False):
        return getpass.getpass("Password: ")
    return getattr(args, "password", None)


def cmd_hide(args: argparse.Namespace) -> int:
    data = _read_message(args)
    password = _password(args)  # read once so -P prompts only once
    n = image_io.hide_in_file(args.cover, args.output, data, bits=args.bits, password=password)
    cap = image_io.image_capacity(args.cover, args.bits, bool(password))
    print(f"hid {n} bytes in {args.output} ({n / cap:.1%} of capacity)")
    return 0


def cmd_reveal(args: argparse.Namespace) -> int:
    data = image_io.reveal_from_file(args.image, password=_password(args))
    if args.output:
        Path(args.output).write_bytes(data)
        print(f"wrote {len(data)} bytes to {args.output}")
    else:
        sys.stdout.write(data.decode("utf-8", errors="replace"))
        if not data.endswith(b"\n"):
            sys.stdout.write("\n")
    return 0


def cmd_capacity(args: argparse.Namespace) -> int:
    for b in range(1, 5):
        print(f"{b} bit(s)/channel: {image_io.image_capacity(args.image, b):>10,} bytes")
    return 0


def cmd_plane(args: argparse.Namespace) -> int:
    image_io.lsb_plane(args.image, args.output, args.bit)
    print(f"wrote bit-plane {args.bit} of {args.image} to {args.output}")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    s = image_io.lsb_stats(args.image, args.sample)
    print(f"channels sampled: {s['channels']:,}")
    print(f"LSB ones ratio:   {s['ones_ratio']:.4f}  (random data -> ~0.5000)")
    return 0


def cmd_demo(_args: argparse.Namespace) -> int:
    """Self-contained walkthrough using a generated gradient cover image."""
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        cover = Path(tmp, "cover.png")
        stego = Path(tmp, "stego.png")
        w, h = 160, 120
        img = Image.new("RGB", (w, h))
        img.putdata([(x * 255 // w, y * 255 // h, 128) for y in range(h) for x in range(w)])
        img.save(cover)

        secret = "Meet at the library at 7. Bring the blue notebook."
        print(f"cover image : {w}x{h} gradient, capacity "
              f"{image_io.image_capacity(cover):,} bytes at 1 bit/channel")
        image_io.hide_in_file(cover, stego, secret, password="hunter2")
        print(f"hidden      : {secret!r} (password-scrambled)")

        a, _, _ = image_io.load_rgb(cover)
        b, _, _ = image_io.load_rgb(stego)
        changed = sum(x != y for x, y in zip(a, b))
        max_diff = max(abs(x - y) for x, y in zip(a, b))
        print(f"distortion  : {changed} of {len(a):,} channel values changed, "
              f"max difference {max_diff}")
        print(f"revealed    : {image_io.reveal_from_file(stego, password='hunter2').decode()!r}")
        try:
            image_io.reveal_from_file(stego, password="wrong")
        except StegoError as exc:
            print(f"wrong pass  : {exc}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="stego", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    def add_password(sp: argparse.ArgumentParser) -> None:
        g = sp.add_mutually_exclusive_group()
        g.add_argument("-p", "--password", help="scramble/unscramble with this password")
        g.add_argument("-P", "--ask-password", action="store_true",
                       help="prompt for the password instead of passing it on the command line")

    h = sub.add_parser("hide", help="hide a message in a cover image")
    h.add_argument("cover")
    h.add_argument("output", help="output image (.png/.bmp/.tif)")
    src = h.add_mutually_exclusive_group()
    src.add_argument("-m", "--message", help="text to hide (default: read stdin)")
    src.add_argument("-f", "--file", help="hide the contents of this file")
    h.add_argument("-b", "--bits", type=int, default=1, choices=range(1, 5),
                   help="LSBs used per colour channel (default 1)")
    add_password(h)
    h.set_defaults(func=cmd_hide)

    r = sub.add_parser("reveal", help="extract a hidden message")
    r.add_argument("image")
    r.add_argument("-o", "--output", help="write raw bytes to this file instead of stdout")
    add_password(r)
    r.set_defaults(func=cmd_reveal)

    c = sub.add_parser("capacity", help="show how many bytes an image can hold")
    c.add_argument("image")
    c.set_defaults(func=cmd_capacity)

    pl = sub.add_parser("plane", help="export a bit-plane image for visual analysis")
    pl.add_argument("image")
    pl.add_argument("output")
    pl.add_argument("--bit", type=int, default=0, choices=range(8))
    pl.set_defaults(func=cmd_plane)

    s = sub.add_parser("stats", help="LSB ones-ratio (simple steganalysis signal)")
    s.add_argument("image")
    s.add_argument("--sample", type=int, help="only look at the first N channels")
    s.set_defaults(func=cmd_stats)

    d = sub.add_parser("demo", help="run a self-contained demonstration")
    d.set_defaults(func=cmd_demo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (StegoError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

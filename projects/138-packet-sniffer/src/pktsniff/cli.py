"""Command-line interface.

    pktsniff live  -i lo -c 20 -f "tcp port 8000"     # needs root/CAP_NET_RAW
    pktsniff read  capture.pcap -v --stats
    pktsniff demo  --out demo.pcap                     # synthetic traffic
"""

from __future__ import annotations

import argparse
import sys
from typing import Iterable

from . import capture, formatter
from .filters import FilterError, compile_filter
from .flows import FlowTable


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("-f", "--filter", default="", help='display filter, e.g. "tcp and port 80"')
    p.add_argument("-v", "--verbose", action="store_true", help="show every header field")
    p.add_argument("-x", "--hex", action="store_true", help="include a hex dump (implies -v)")
    p.add_argument("--stats", action="store_true", help="print flow/protocol statistics at the end")
    p.add_argument("-w", "--write", metavar="PCAP", help="also save matching packets to a pcap file")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="pktsniff", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    lv = sub.add_parser("live", help="capture from a local interface")
    lv.add_argument("-i", "--iface", default=None, help="interface (default: scapy's choice)")
    lv.add_argument("-c", "--count", type=int, default=0, help="stop after N packets (0 = forever)")
    lv.add_argument("-t", "--timeout", type=float, default=None, help="stop after T seconds")
    _common(lv)

    rd = sub.add_parser("read", help="decode a pcap file")
    rd.add_argument("pcap")
    _common(rd)

    dm = sub.add_parser("demo", help="generate synthetic traffic, decode it")
    dm.add_argument("--out", metavar="PCAP", help="save the generated traffic")
    _common(dm)
    return ap


class _Printer:
    """Callback that filters, prints and accounts for each packet."""

    def __init__(self, args: argparse.Namespace, out=sys.stdout):
        self.match = compile_filter(args.filter)
        self.verbose = args.verbose or args.hex
        self.hex = args.hex
        self.table = FlowTable()
        self.kept = []
        self.save = bool(args.write)
        self.out = out

    def __call__(self, pkt) -> None:
        if not self.match(pkt):
            return
        self.table.add(pkt)
        if self.save:
            self.kept.append(pkt)
        text = formatter.detail(pkt, self.hex) if self.verbose else formatter.summary(pkt)
        print(text, file=self.out)
        if self.verbose:
            print(file=self.out)

    def feed(self, pkts: Iterable) -> None:
        for p in pkts:
            self(p)


def main(argv: list[str] | None = None, out=sys.stdout) -> int:
    args = build_parser().parse_args(argv)
    try:
        printer = _Printer(args, out)
    except FilterError as exc:
        print(f"pktsniff: bad filter: {exc}", file=sys.stderr)
        return 2

    try:
        if args.cmd == "read":
            printer.feed(capture.read_pcap(args.pcap))
        elif args.cmd == "demo":
            from scapy.utils import wrpcap

            frames = capture.demo_packets()
            if args.out:
                wrpcap(args.out, frames)
                print(f"wrote {len(frames)} packets to {args.out}", file=sys.stderr)
            from .decoder import decode
            printer.feed(decode(bytes(f), float(f.time)) for f in frames)
        else:
            capture.live(args.iface, printer, count=args.count, timeout=args.timeout)
    except PermissionError as exc:
        print(f"pktsniff: {exc}", file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"pktsniff: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    except BrokenPipeError:
        # Output piped into `head` etc. was closed early; that's not an error.
        sys.stderr.close()
        return 0

    if args.write:
        capture.write_pcap(args.write, printer.kept)
    if args.stats:
        print("\n" + printer.table.report(), file=out)
    return 0

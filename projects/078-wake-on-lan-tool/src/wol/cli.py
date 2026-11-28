"""Command-line interface.

    wol send <mac-or-name> [--address A | --network CIDR] [--port P] [--count N] [--password PW]
    wol packet <mac> [--password PW]          # hex dump the payload, send nothing
    wol hosts add <name> <mac> [--address A] [--port P]
    wol hosts rm <name>
    wol hosts ls
    wol listen [--host H] [--port P] [--count N] [--timeout S]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .hosts import HostBook
from .listener import listen, open_socket
from .mac import InvalidMacError, is_valid_mac, normalize_mac
from .packet import InvalidPacketError, build_magic_packet
from .sender import DEFAULT_BROADCAST, DEFAULT_PORT, directed_broadcast, send_magic_packet


def hexdump(data: bytes, width: int = 16) -> str:
    lines = []
    for off in range(0, len(data), width):
        chunk = data[off : off + width]
        hexpart = " ".join(f"{b:02x}" for b in chunk)
        lines.append(f"{off:04x}  {hexpart}")
    return "\n".join(lines)


def _book(args: argparse.Namespace) -> HostBook:
    return HostBook(Path(args.hosts_file) if args.hosts_file else None)


def cmd_send(args: argparse.Namespace) -> int:
    book = _book(args)
    targets = []
    for target in args.targets:
        host = book.get(target)
        if host is None and not is_valid_mac(target):
            print(f"error: {target!r} is neither a MAC address nor a saved host", file=sys.stderr)
            return 2
        mac = host.mac if host else target
        # Precedence: CLI flag > saved per-host setting > default.
        if args.network:
            address = directed_broadcast(args.network)
        else:
            address = args.address or (host.address if host else None) or DEFAULT_BROADCAST
        port = args.port or (host.port if host else None) or DEFAULT_PORT
        targets.append((target, mac, address, port))

    for label, mac, address, port in targets:
        result = send_magic_packet(
            mac,
            address=address,
            port=port,
            password=args.password,
            count=args.count,
        )
        name = f" ({label})" if label != mac else ""
        print(
            f"sent {result.count} magic packet(s) to {result.mac}{name} "
            f"via {result.address}:{result.port} [{result.bytes_sent} bytes]"
        )
    return 0


def cmd_packet(args: argparse.Namespace) -> int:
    payload = build_magic_packet(args.mac, args.password)
    print(f"magic packet for {normalize_mac(args.mac)} ({len(payload)} bytes)")
    print(hexdump(payload))
    return 0


def cmd_hosts(args: argparse.Namespace) -> int:
    book = _book(args)
    if args.hosts_cmd == "add":
        host = book.add(args.name, args.mac, args.address, args.port)
        book.save()
        print(f"saved {args.name} -> {host.mac}")
    elif args.hosts_cmd == "rm":
        try:
            book.remove(args.name)
        except KeyError:
            print(f"error: no saved host named {args.name!r}", file=sys.stderr)
            return 1
        book.save()
        print(f"removed {args.name}")
    else:
        if not len(book):
            print("no saved hosts (add one with: wol hosts add <name> <mac>)")
        for name, host in book.items():
            extra = ""
            if host.address or host.port:
                extra = f"  via {host.address or DEFAULT_BROADCAST}:{host.port or DEFAULT_PORT}"
            print(f"{name:<16} {host.mac}{extra}")
    return 0


def cmd_listen(args: argparse.Namespace) -> int:
    sock = open_socket(args.host, args.port, args.timeout)
    print(f"listening on {args.host}:{sock.getsockname()[1]} (Ctrl+C to stop)", flush=True)
    try:
        for rec in listen(sock, limit=args.count):
            who = f"{rec.sender[0]}:{rec.sender[1]}"
            if rec.packet is None:
                print(f"{who}: {rec.size} bytes, not a magic packet", flush=True)
                continue
            kind = "magic packet" if rec.strict else "embedded magic packet"
            pw = f", SecureOn {rec.packet.password.hex(':')}" if rec.packet.password else ""
            print(f"{who}: {kind} for {rec.packet.mac_str}{pw}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="wol", description="Wake-on-LAN magic packet tool")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--hosts-file", help="path to the saved-hosts JSON file")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("send", help="send a magic packet")
    s.add_argument("targets", nargs="+", metavar="MAC_OR_NAME")
    dest = s.add_mutually_exclusive_group()
    dest.add_argument("-a", "--address", help=f"broadcast/unicast IP (default {DEFAULT_BROADCAST})")
    dest.add_argument("-n", "--network", help="CIDR whose directed broadcast to use, e.g. 192.168.1.0/24")
    s.add_argument("-p", "--port", type=int, help=f"UDP port (default {DEFAULT_PORT})")
    s.add_argument("-c", "--count", type=int, default=3, help="copies to send (default 3)")
    s.add_argument("--password", help="SecureOn password (6 hex bytes or dotted quad)")
    s.set_defaults(func=cmd_send)

    k = sub.add_parser("packet", help="print the packet bytes without sending")
    k.add_argument("mac")
    k.add_argument("--password")
    k.set_defaults(func=cmd_packet)

    h = sub.add_parser("hosts", help="manage saved hosts")
    hs = h.add_subparsers(dest="hosts_cmd", required=True)
    ha = hs.add_parser("add")
    ha.add_argument("name")
    ha.add_argument("mac")
    ha.add_argument("-a", "--address")
    ha.add_argument("-p", "--port", type=int)
    hr = hs.add_parser("rm")
    hr.add_argument("name")
    hs.add_parser("ls")
    h.set_defaults(func=cmd_hosts)

    l = sub.add_parser("listen", help="print magic packets received on a UDP port")
    l.add_argument("--host", default="127.0.0.1")
    l.add_argument("-p", "--port", type=int, default=DEFAULT_PORT)
    l.add_argument("-c", "--count", type=int, help="stop after N datagrams")
    l.add_argument("--timeout", type=float, help="stop after S idle seconds")
    l.set_defaults(func=cmd_listen)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (InvalidMacError, InvalidPacketError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except PermissionError as exc:
        print(f"error: {exc} (ports below 1024 may need elevated privileges to listen)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Command-line interface: ``histan [report|top|times|aliases] [FILE]``."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .aliases import parse_existing_aliases, suggest_aliases
from .parser import FORMATS, parse_history
from .report import bar, render_aliases, render_json, render_text, sparkline
from .stats import WEEKDAYS, compute_stats, redact, sessions

DEFAULT_FILES = ("~/.zsh_history", "~/.bash_history", "~/.local/share/fish/fish_history")


def find_history_file() -> Path | None:
    """$HISTFILE first, then the usual per-shell locations."""
    candidates = [os.environ.get("HISTFILE", "")] + list(DEFAULT_FILES)
    for c in candidates:
        if c:
            p = Path(c).expanduser()
            if p.is_file():
                return p
    return None


def read_text(path: str | None) -> str:
    if path == "-":
        return sys.stdin.read()
    p = Path(path) if path else find_history_file()
    if p is None:
        raise SystemExit("histan: no history file found; pass one explicitly (or '-' for stdin)")
    # zsh "metafies" non-ASCII bytes, so decode leniently rather than crash.
    return p.read_bytes().decode("utf-8", errors="replace")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("file", nargs="?", help="history file ('-' = stdin; default: $HISTFILE or ~/.*_history)")
    common.add_argument("--format", choices=FORMATS, help="history format (auto-detected by default)")
    common.add_argument("-n", "--top", type=int, default=10, help="how many rows to show (default 10)")

    parser = argparse.ArgumentParser(prog="histan", description="Analyze your shell history.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    rep = sub.add_parser("report", parents=[common], help="full report (default)")
    rep.add_argument("--json", action="store_true", help="emit JSON instead of text")
    rep.add_argument("--aliases-file", help="existing aliases (output of `alias`) to avoid duplicating")

    sub.add_parser("top", parents=[common], help="most-used programs and subcommands")

    times = sub.add_parser("times", parents=[common], help="time-of-day / weekday / session patterns")
    times.add_argument("--gap", type=int, default=30, help="idle minutes that end a session (default 30)")

    al = sub.add_parser("aliases", parents=[common], help="suggest aliases for repeated commands")
    al.add_argument("--min-count", type=int, default=3, help="minimum uses to consider (default 3)")
    al.add_argument("--aliases-file", help="existing aliases (output of `alias`) to avoid duplicating")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # `histan FILE` and `histan` alone are shorthand for `histan report ...`.
    if not argv or argv[0] not in {"report", "top", "times", "aliases", "-h", "--help", "--version"}:
        argv.insert(0, "report")
    args = build_parser().parse_args(argv)

    entries = parse_history(read_text(args.file), args.format)
    if not entries:
        print("histan: history is empty", file=sys.stderr)
        return 1
    stats = compute_stats(entries)

    def load_aliases():
        existing = {}
        if getattr(args, "aliases_file", None):
            existing = parse_existing_aliases(Path(args.aliases_file).read_text())
        return suggest_aliases(entries, limit=args.top, min_count=getattr(args, "min_count", 3),
                               existing=existing, known_programs=stats.programs)

    if args.command == "report":
        render = render_json if args.json else render_text
        print(render(stats, load_aliases(), args.top))
    elif args.command == "top":
        width = max((len(k) for k, _ in stats.labels.most_common(args.top)), default=0)
        top = stats.labels.most_common(1)[0][1]
        for label, count in stats.labels.most_common(args.top):
            print(f"{count:>6}  {label:<{width}}  {bar(count, top, 25)}")
    elif args.command == "times":
        if not stats.timestamped:
            print("No timestamps in this history.")
            return 1
        print("hour  " + sparkline(stats.hours))
        wmax = max(stats.weekdays)
        for name, count in zip(WEEKDAYS, stats.weekdays):
            print(f"{name}   {count:>5}  {bar(count, wmax)}")
        groups = sessions(entries, args.gap)
        lengths = [len(g) for g in groups]
        minutes = [(g[-1].timestamp - g[0].timestamp).total_seconds() / 60 for g in groups]
        print(f"\nSessions (gap > {args.gap} min): {len(groups)}")
        print(f"  avg commands/session: {sum(lengths) / len(groups):.1f}")
        print(f"  avg session length:   {sum(minutes) / len(groups):.1f} min")
        longest = max(groups, key=len)
        print(f"  longest: {len(longest)} commands starting {longest[0].timestamp:%Y-%m-%d %H:%M}"
              f" (first: {redact(longest[0].command)!r})")
    elif args.command == "aliases":
        print("\n".join(render_aliases(load_aliases())))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

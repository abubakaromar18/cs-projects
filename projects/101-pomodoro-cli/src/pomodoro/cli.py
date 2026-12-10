"""Command-line interface: ``pomodoro start | log | stats``."""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Sequence, TextIO

from . import __version__
from .log import SessionLog, compute_stats, default_log_path
from .notify import DesktopNotifier, silent
from .runner import Runner, terminal_keys
from .schedule import Config
from .timer import format_clock


def positive_float(text: str) -> float:
    value = float(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return value


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pomodoro", description="Terminal Pomodoro timer.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--log", type=Path, default=None,
                        help="log file (default: $POMODORO_LOG or ~/.local/share/pomodoro/log.jsonl)")
    sub = parser.add_subparsers(dest="command", required=True)

    start = sub.add_parser("start", help="run focus blocks with breaks in between")
    start.add_argument("--work", type=positive_float, default=25, help="focus minutes (default 25)")
    start.add_argument("--short", type=positive_float, default=5, help="short break minutes (default 5)")
    start.add_argument("--long", type=positive_float, default=15, help="long break minutes (default 15)")
    start.add_argument("--long-every", type=positive_int, default=4, help="long break after every N blocks")
    start.add_argument("--cycles", type=positive_int, default=4, help="number of focus blocks (default 4)")
    start.add_argument("--tag", default="", help="label the work, e.g. 'thesis'")
    start.add_argument("--no-notify", action="store_true", help="disable desktop notifications and bell")

    log = sub.add_parser("log", help="show recent log entries")
    log.add_argument("-n", type=positive_int, default=10, help="number of entries (default 10)")

    stats = sub.add_parser("stats", help="summarise completed pomodoros")
    stats.add_argument("--days", type=positive_int, default=None, help="only the last N days")
    return parser


def cmd_start(args: argparse.Namespace, log: SessionLog, out: TextIO) -> int:
    config = Config(work=args.work, short_break=args.short, long_break=args.long, long_every=args.long_every)
    notifier = silent if args.no_notify else DesktopNotifier(stream=out)
    runner = Runner(config=config, log=log, notifier=notifier, out=out, tag=args.tag,
                    interactive_render=out.isatty())
    with terminal_keys() as keys:
        runner.run(args.cycles, keys)
    return 0


def cmd_log(args: argparse.Namespace, log: SessionLog, out: TextIO) -> int:
    entries = list(log.entries())[-args.n:]
    if not entries:
        out.write("No sessions logged yet.\n")
        return 0
    for e in entries:
        mark = "done" if e.completed else "stopped"
        tag = f"  #{e.tag}" if e.tag else ""
        out.write(f"{e.started:%Y-%m-%d %H:%M}  {e.phase:<11}  "
                  f"{format_clock(e.actual_seconds)}/{format_clock(e.planned_seconds)}  {mark}{tag}\n")
    return 0


def cmd_stats(args: argparse.Namespace, log: SessionLog, out: TextIO, today: date | None = None) -> int:
    today = today or date.today()
    since = today - timedelta(days=args.days - 1) if args.days else None
    s = compute_stats(log.entries(), today=today, since=since)
    window = f"last {args.days} day(s)" if args.days else "all time"
    out.write(f"Pomodoro stats ({window})\n")
    out.write(f"  completed      {s.pomodoros}\n")
    out.write(f"  interrupted    {s.interrupted}\n")
    out.write(f"  completion     {s.completion_rate:.0%}\n")
    hours, minutes = divmod(round(s.focus_minutes), 60)
    out.write(f"  focus time     {hours}h {minutes:02d}m\n")
    out.write(f"  streak         {s.current_streak} day(s) (best {s.longest_streak})\n")
    if s.by_day:
        out.write("  per day\n")
        for day, count in list(s.by_day.items())[-7:]:
            out.write(f"    {day:%a %m-%d}  {'*' * count} {count}\n")
    if s.by_tag:
        out.write("  by tag\n")
        for tag, count in s.by_tag.items():
            out.write(f"    {tag:<14} {count}\n")
    return 0


def main(argv: Sequence[str] | None = None, out: TextIO | None = None) -> int:
    out = out or sys.stdout
    args = build_parser().parse_args(argv)
    log = SessionLog(args.log or default_log_path())
    handlers = {"start": cmd_start, "log": cmd_log, "stats": cmd_stats}
    return handlers[args.command](args, log, out)

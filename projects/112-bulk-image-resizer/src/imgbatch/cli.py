"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .batch import EXISTING, Job, PlanError, Result, discover, plan, run
from .geometry import MODES
from .presets import FORMATS, METADATA, Preset, PresetError, load_presets


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="imgbatch", description="Batch resize and convert images with presets.",
        epilog="Exit status: 0 success, 1 some images failed, 2 invalid usage.",
    )
    parser.add_argument("inputs", nargs="*", type=Path, help="image files or directories")
    parser.add_argument("-o", "--output", type=Path, help="output directory")
    parser.add_argument("-r", "--recursive", action="store_true", help="descend into sub-directories")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    look = parser.add_argument_group("settings (these override the preset)")
    look.add_argument("-p", "--preset", action="append", default=[], metavar="NAME",
                      help="preset to apply; repeat for several outputs per image")
    look.add_argument("--config", type=Path, metavar="FILE", help="TOML file with extra presets")
    look.add_argument("--list-presets", action="store_true", help="show available presets and exit")
    look.add_argument("-s", "--size", help="800x600, 800x, x600, 1600 (longest edge) or 50%%")
    look.add_argument("-m", "--mode", choices=MODES)
    look.add_argument("-f", "--format", choices=("keep", *FORMATS))
    look.add_argument("-q", "--quality", type=int, metavar="1-100")
    look.add_argument("--max-kb", type=int, metavar="KB", help="lower the quality until files fit")
    look.add_argument("--background", metavar="COLOR", help="padding / flattening colour")
    look.add_argument("--upscale", action=argparse.BooleanOptionalAction, default=None,
                      help="allow enlarging small images")
    look.add_argument("--metadata", choices=METADATA, help="EXIF handling (default: strip)")

    how = parser.add_argument_group("execution")
    how.add_argument("--name", metavar="TEMPLATE",
                     help="output name using {stem} {ext} {preset} {index}")
    how.add_argument("--existing", choices=EXISTING, default="skip",
                     help="when the output exists (default: skip); update = only if the source is newer")
    how.add_argument("-j", "--workers", type=_positive, default=os.cpu_count() or 1)
    how.add_argument("-n", "--dry-run", action="store_true", help="show the plan, write nothing")
    how.add_argument("--json", action="store_true", help="print a JSON report")
    how.add_argument("--quiet", action="store_true", help="print only failures and the summary")
    return parser


def select_presets(args: argparse.Namespace) -> list[Preset]:
    """Resolve preset names and apply command-line overrides to each."""
    available = load_presets(args.config)
    overrides = {
        key: getattr(args, key)
        for key in ("size", "mode", "format", "quality", "background", "upscale", "max_kb", "metadata")
    }
    if not args.preset:
        if args.size is None:
            # Converting without resizing is a legitimate request.
            if args.format is None:
                raise PresetError("nothing to do: give a --preset, --size or --format")
            overrides["size"] = "100%"
        return [Preset("custom", overrides.pop("size")).override(**overrides)]
    chosen = []
    for name in dict.fromkeys(args.preset):  # drop repeats, keep order
        if name not in available:
            raise PresetError(f"unknown preset {name!r}; available: {', '.join(sorted(available))}")
        chosen.append(available[name].override(**overrides))
    return chosen


def human(size: int) -> str:
    """Format a byte count, e.g. 1.5 MB."""
    value = float(size)
    for unit in ("B", "KB", "MB"):
        if value < 1024:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def format_presets(presets: dict[str, Preset]) -> str:
    rows = [("NAME", "SIZE", "MODE", "FORMAT", "QUALITY", "DESCRIPTION")]
    rows += [(p.name, p.size, p.mode, p.format, str(p.quality), p.description)
             for _, p in sorted(presets.items())]
    widths = [max(map(len, column)) for column in zip(*rows)]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in rows)


def describe(result: Result) -> str:
    job = result.job
    if result.status == "failed":
        return f"FAIL  {job.source}: {result.error}"
    if result.status == "skipped":
        return f"skip  {job.target} (exists)"
    assert result.source_size and result.size
    quality = f" q{result.quality}" if result.quality is not None else ""
    line = (
        f"ok    {job.source} -> {job.target}  "
        f"{result.source_size[0]}x{result.source_size[1]} -> {result.size[0]}x{result.size[1]}{quality}  "
        f"{human(result.bytes_in)} -> {human(result.bytes_out)}"
    )
    return line + "".join(f"\n      note: {note}" for note in result.notes)


def to_dict(result: Result) -> dict:
    return {
        "source": str(result.job.source), "target": str(result.job.target),
        "preset": result.job.preset.name, "format": result.job.format,
        "status": result.status, "source_size": result.source_size, "size": result.size,
        "bytes_in": result.bytes_in, "bytes_out": result.bytes_out,
        "quality": result.quality, "notes": result.notes, "error": result.error,
    }


def _report_plan(jobs: Sequence[Job], as_json: bool) -> None:
    if as_json:
        print(json.dumps([
            {"source": str(j.source), "target": str(j.target), "preset": j.preset.name,
             "format": j.format, "skip": j.skip} for j in jobs
        ], indent=2))
        return
    for job in jobs:
        print(f"{'skip ' if job.skip else 'would'} {job.source} -> {job.target}  [{job.preset.name}]")
    print(f"{sum(not j.skip for j in jobs)} to write, {sum(j.skip for j in jobs)} to skip (dry run)")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.list_presets:
            print(format_presets(load_presets(args.config)))
            return 0
        if not args.inputs or args.output is None:
            parser.error("INPUT and --output are required")
        if args.output.exists() and not args.output.is_dir():
            raise PlanError(f"{args.output} is not a directory")
        presets = select_presets(args)
        sources = discover(args.inputs, args.recursive, args.output)
        if not sources:
            raise PlanError("no images found" + ("" if args.recursive else " (try --recursive)"))
        jobs = plan(sources, presets, args.output, args.name, args.existing)
    except (PresetError, PlanError) as error:
        print(f"imgbatch: error: {error}", file=sys.stderr)
        return 2

    if args.dry_run:
        _report_plan(jobs, args.json)
        return 0

    results: list[Result] = []
    try:
        for result in run(jobs, args.workers):
            results.append(result)
            failed = result.status == "failed"
            if failed or not (args.quiet or args.json):
                print(describe(result), file=sys.stderr if failed else sys.stdout, flush=True)
    except KeyboardInterrupt:
        print(f"interrupted after {len(results)} of {len(jobs)} jobs", file=sys.stderr)
        return 130

    counts = {s: sum(r.status == s for r in results) for s in ("done", "skipped", "failed")}
    if args.json:
        results.sort(key=lambda r: str(r.job.target))  # completion order is random
        print(json.dumps({"summary": counts, "results": [to_dict(r) for r in results]}, indent=2))
    else:
        # A source used by several presets is counted once per output.
        before, after = sum(r.bytes_in for r in results), sum(r.bytes_out for r in results)
        change = f", {human(before)} -> {human(after)} ({(after - before) / before:+.0%})" if before else ""
        print(f"{counts['done']} written, {counts['skipped']} skipped, {counts['failed']} failed{change}")
    return 1 if counts["failed"] else 0

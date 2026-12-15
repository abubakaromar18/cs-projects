"""Find sources, plan output names, and run the jobs in parallel.

Planning is finished before any work starts. That makes ``--dry-run`` exact and
lets name clashes be resolved without coordination between workers.
"""

from __future__ import annotations

import os
import string
from collections.abc import Iterable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .presets import FORMATS, Preset
from .processor import render, write_atomic

# Recognised input extension -> output format used for "keep".
INPUT_EXTENSIONS = {
    ".jpg": "jpeg", ".jpeg": "jpeg", ".jpe": "jpeg", ".png": "png", ".webp": "webp",
    ".gif": "gif", ".tif": "tiff", ".tiff": "tiff", ".bmp": "bmp",
}
EXISTING = ("skip", "overwrite", "update")
TEMPLATE_FIELDS = ("stem", "ext", "preset", "index")


class PlanError(ValueError):
    """The batch cannot be planned as requested."""


@dataclass(frozen=True)
class Source:
    path: Path
    folder: Path  # sub-folder relative to the input directory, mirrored in the output


@dataclass(frozen=True)
class Job:
    source: Path
    target: Path
    preset: Preset
    format: str
    skip: bool = False  # the target already exists and should be left alone


@dataclass(frozen=True)
class Result:
    job: Job
    status: str  # "done", "skipped" or "failed"
    source_size: tuple[int, int] | None = None
    size: tuple[int, int] | None = None
    bytes_in: int = 0
    bytes_out: int = 0
    quality: int | None = None
    notes: tuple[str, ...] = ()
    error: str = ""


def discover(inputs: Iterable[Path], recursive: bool, output: Path) -> list[Source]:
    """Expand files and directories into a sorted, de-duplicated source list.

    Hidden entries are ignored, and so is the output directory, so that a
    second run never resizes the results of the first.
    """
    output = output.resolve()
    found: dict[Path, Source] = {}  # keyed by real path; dicts keep insertion order

    def add(path: Path, folder: Path) -> None:
        found.setdefault(path.resolve(), Source(path, folder))

    for item in inputs:
        if item.is_dir():
            for root, folders, names in os.walk(item):
                here = Path(root)
                # Editing ``folders`` in place tells os.walk what to descend into.
                folders[:] = sorted(
                    f for f in folders
                    if recursive and not f.startswith(".") and (here / f).resolve() != output
                )
                for name in sorted(names):
                    if not name.startswith(".") and Path(name).suffix.lower() in INPUT_EXTENSIONS:
                        add(here / name, here.relative_to(item))
        elif item.exists():
            add(item, Path())  # named explicitly, so try it whatever its extension
        else:
            raise PlanError(f"no such file or directory: {item}")
    return list(found.values())


def check_template(template: str) -> None:
    """Reject unknown placeholders and names that could leave the output folder."""
    try:
        parsed = list(string.Formatter().parse(template))
    except ValueError as error:
        raise PlanError(f"invalid name template {template!r}: {error}") from error
    used = {field for _, field, _, _ in parsed if field is not None}
    if unknown := used - set(TEMPLATE_FIELDS):
        raise PlanError(
            f"unknown placeholder {{{sorted(unknown)[0]}}} in name template; "
            f"available: {', '.join('{%s}' % f for f in TEMPLATE_FIELDS)}"
        )
    path = PurePosixPath(template.replace("\\", "/"))
    if (
        not path.parts
        or path.is_absolute()
        or ".." in path.parts
        or ":" in path.parts[0]  # Windows drive letter
    ):
        raise PlanError("the name template must be a relative path inside the output folder")


def _render_name(template: str, **values: object) -> str:
    try:
        return template.format(**values)
    except (ValueError, KeyError, IndexError) as error:
        raise PlanError(f"invalid name template {template!r}: {error}") from error


def _key(path: Path) -> str:
    """Comparison key; case-folded because macOS and Windows ignore case."""
    return str(path.resolve()).casefold()


def plan(
    sources: Sequence[Source],
    presets: Sequence[Preset],
    output: Path,
    template: str | None = None,
    existing: str = "skip",
) -> list[Job]:
    """Create one job per (source, preset) pair with a unique target path."""
    if existing not in EXISTING:
        raise PlanError(f"existing must be one of {', '.join(EXISTING)}")
    if template is None:
        template = "{stem}.{ext}" if len(presets) == 1 else "{stem}-{preset}.{ext}"
    check_template(template)

    originals = {_key(source.path) for source in sources}
    taken: set[str] = set()
    jobs: list[Job] = []
    for index, source in enumerate(sources, start=1):
        for preset in presets:
            fmt = preset.format
            if fmt == "keep":
                fmt = INPUT_EXTENSIONS.get(source.path.suffix.lower(), "png")
            name = _render_name(
                template, stem=source.path.stem, ext=FORMATS[fmt], preset=preset.name, index=index
            )
            wanted = target = output / source.folder / name
            # a.png and a.jpg both become a.webp: number the later one.
            counter = 2
            while _key(target) in taken:
                target = wanted.with_name(f"{wanted.stem}-{counter}{wanted.suffix}")
                counter += 1
            key = _key(target)
            if key in originals:
                raise PlanError(
                    f"{target} is one of the source images; choose another output folder or --name"
                )
            taken.add(key)
            jobs.append(Job(source.path, target, preset, fmt, _should_skip(source.path, target, existing)))
    return jobs


def _should_skip(source: Path, target: Path, existing: str) -> bool:
    if existing == "overwrite" or not target.exists():
        return False
    if existing == "skip":
        return True
    return target.stat().st_mtime >= source.stat().st_mtime  # "update", like make


def run_job(job: Job) -> Result:
    """Execute one job. Never raises for a bad image, so one corrupt file
    cannot abort the batch. Runs inside a worker process."""
    if job.skip:
        return Result(job, "skipped")
    try:
        bytes_in = job.source.stat().st_size
        encoded = render(job.source, job.preset, job.format)
        write_atomic(job.target, encoded.data)
    except Exception as error:  # Pillow plugins raise many different types
        return Result(job, "failed", error=f"{type(error).__name__}: {error}")
    return Result(
        job, "done", encoded.source_size, encoded.size, bytes_in, len(encoded.data),
        encoded.quality, encoded.notes,
    )


def run(jobs: Sequence[Job], workers: int) -> Iterator[Result]:
    """Yield results as they finish.

    Processes rather than threads: part of the pipeline holds the GIL, and a
    codec crash then costs a worker instead of the whole program.
    """
    pending = [job for job in jobs if not job.skip]
    yield from (run_job(job) for job in jobs if job.skip)
    if workers <= 1 or len(pending) <= 1:
        yield from map(run_job, pending)
        return
    with ProcessPoolExecutor(min(workers, len(pending))) as pool:
        futures = {pool.submit(run_job, job): job for job in pending}
        try:
            for future in as_completed(futures):
                try:
                    yield future.result()
                except Exception as error:  # e.g. BrokenProcessPool
                    yield Result(futures[future], "failed", error=f"worker crashed: {error}")
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            raise

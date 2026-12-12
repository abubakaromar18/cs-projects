"""Render statistics as terminal text (with bar charts) or JSON."""

from __future__ import annotations

import json
from typing import Sequence

from .aliases import AliasSuggestion
from .stats import WEEKDAYS, HistoryStats, redact, time_of_day_bucket


def bar(value: int, maximum: int, width: int = 30, char: str = "█") -> str:
    """A proportional horizontal bar; any non-zero value gets at least one cell."""
    if maximum <= 0 or value <= 0:
        return ""
    return char * max(1, round(width * value / maximum))


def sparkline(values: Sequence[int]) -> str:
    """Compact one-line chart, e.g. for the 24 hours of the day."""
    ticks = "▁▂▃▄▅▆▇█"
    top = max(values, default=0)
    if top == 0:
        return " " * len(values)
    return "".join(ticks[round(v / top * (len(ticks) - 1))] if v else " " for v in values)


def _ranked(title: str, items: list[tuple[str, int]], total: int) -> list[str]:
    if not items:
        return []
    out = [title]
    top = items[0][1]
    width = min(max(len(k) for k, _ in items), 48)
    for i, (key, count) in enumerate(items, 1):
        key = key.replace("\n", "⏎ ")
        if len(key) > width:
            key = key[: width - 1] + "…"
        pct = 100 * count / total if total else 0
        out.append(f"  {i:>2}. {key:<{width}}  {count:>5}  {pct:5.1f}%  {bar(count, top, 20)}")
    return out + [""]


def render_text(stats: HistoryStats, aliases: Sequence[AliasSuggestion], top: int = 10) -> str:
    lines = ["Shell history report", "=" * 20, ""]
    lines.append(f"Commands: {stats.total}   unique: {stats.unique}   "
                 f"pipelines: {stats.pipelines}   distinct programs: {len(stats.programs)}")
    lines.append(f"Program entropy: {stats.entropy:.2f} bits "
                 f"({'specialist' if stats.entropy < 3 else 'generalist'} workflow)")
    if stats.first and stats.last:
        lines.append(f"Time span: {stats.first} → {stats.last} ({stats.timestamped} timestamped)")
    lines.append("")

    n_progs = sum(stats.programs.values())
    lines += _ranked("Top programs", stats.programs.most_common(top), n_progs)
    sub = [(k, c) for k, c in stats.labels.most_common() if " " in k][:top]
    lines += _ranked("Top subcommands", sub, n_progs)
    lines += _ranked("Top command lines",
                     [(redact(k), c) for k, c in stats.lines.most_common(top)], stats.total)

    if stats.timestamped:
        lines.append("Activity by hour (00 → 23)")
        lines.append("  " + sparkline(stats.hours))
        lines.append("  " + "".join(str(h // 10) if h % 6 == 0 else " " for h in range(24)))
        lines.append("  " + "".join(str(h % 10) if h % 6 == 0 else " " for h in range(24)))
        peak = stats.peak_hour
        lines.append(f"  Peak hour: {peak:02d}:00 ({time_of_day_bucket(peak)})")
        lines.append("")
        lines.append("Activity by weekday")
        wmax = max(stats.weekdays)
        for name, count in zip(WEEKDAYS, stats.weekdays):
            lines.append(f"  {name}  {count:>5}  {bar(count, wmax)}")
        day, count = stats.busiest_day
        lines.append(f"  Busiest day: {day} ({count} commands)")
        lines.append("")
    else:
        lines.append("No timestamps found: enable HISTTIMEFORMAT (bash) or "
                     "EXTENDED_HISTORY (zsh) for time-of-day patterns.")
        lines.append("")

    lines += render_aliases(aliases)
    return "\n".join(lines).rstrip() + "\n"


def render_aliases(aliases: Sequence[AliasSuggestion]) -> list[str]:
    if not aliases:
        return ["No alias suggestions: nothing long is typed often enough."]
    out = ["Suggested aliases (paste into ~/.bashrc or ~/.zshrc)"]
    width = max(len(a.as_shell()) for a in aliases)
    for a in aliases:
        out.append(f"  {a.as_shell():<{width}}  # used {a.count}x, saves ~{a.keystrokes_saved} keystrokes")
    return out


def render_json(stats: HistoryStats, aliases: Sequence[AliasSuggestion], top: int = 10) -> str:
    data = {
        "total": stats.total,
        "unique": stats.unique,
        "pipelines": stats.pipelines,
        "timestamped": stats.timestamped,
        "entropy_bits": round(stats.entropy, 3),
        "first_day": stats.first.isoformat() if stats.first else None,
        "last_day": stats.last.isoformat() if stats.last else None,
        "top_programs": stats.programs.most_common(top),
        "top_subcommands": [(k, c) for k, c in stats.labels.most_common() if " " in k][:top],
        "top_lines": [(redact(k), c) for k, c in stats.lines.most_common(top)],
        "hours": stats.hours,
        "weekdays": dict(zip(WEEKDAYS, stats.weekdays)),
        "peak_hour": stats.peak_hour,
        "aliases": [
            {"name": a.name, "expansion": a.expansion, "count": a.count,
             "keystrokes_saved": a.keystrokes_saved}
            for a in aliases
        ],
    }
    return json.dumps(data, indent=2)

"""histan — a shell history analyzer for bash, zsh and fish."""

__version__ = "1.0.0"

from .aliases import AliasSuggestion, suggest_aliases
from .parser import HistoryEntry, parse_history
from .stats import HistoryStats, compute_stats

__all__ = [
    "AliasSuggestion", "HistoryEntry", "HistoryStats",
    "compute_stats", "parse_history", "suggest_aliases",
]

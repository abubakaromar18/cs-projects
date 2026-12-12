"""Suggest shell aliases for frequently typed command prefixes.

The idea: an alias is worth having when ``frequency x keystrokes saved`` is
large.  For every simple command we enumerate its token *prefixes* (``git``,
``git commit``, ``git commit -m``…), count how often each prefix is typed,
and score it by::

    savings = count * (len(prefix_text) - len(alias_name))

We then pick candidates greedily by savings, skipping a candidate that is
*redundant* with one already chosen: it extends (or is extended by) that
prefix and is typed about as often, so a second alias would add nothing.  Alias names are
built from token initials and are checked against programs the user already
runs, common Unix commands and existing aliases so a suggestion never shadows
something real.
"""

from __future__ import annotations

import re
import shlex
from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Sequence

from .commands import ASSIGNMENT, split_segments, tokenize
from .parser import HistoryEntry

#: Short names that are already real commands on most systems.
RESERVED = {
    "ar", "as", "at", "bc", "cc", "cd", "cp", "dd", "df", "du", "ed", "gs", "id",
    "ip", "jq", "ld", "ln", "ls", "mv", "nl", "nm", "od", "pr", "ps", "rm", "sh",
    "su", "tr", "vi", "wc", "w", "l", "ll", "la", "gcc", "git", "gpg", "man", "top",
    "tee", "cat", "pwd", "zsh", "fd", "rg", "go", "vim", "ssh", "scp", "tar", "awk",
    "sed", "tmux", "make", "kill", "less", "more", "nc", "dig", "ftp", "mc", "yes",
}

ALIAS_LINE = re.compile(r"""^\s*alias\s+(?:--\s+)?([\w.-]+)=(['"]?)(.*)\2\s*$""")
MAX_PREFIX_TOKENS = 4
REDUNDANCY_RATIO = 0.75


@dataclass(frozen=True)
class AliasSuggestion:
    name: str
    expansion: str
    count: int

    @property
    def keystrokes_saved(self) -> int:
        return self.count * (len(self.expansion) - len(self.name))

    def as_shell(self) -> str:
        return f"alias {self.name}={shlex.quote(self.expansion)}"


def parse_existing_aliases(text: str) -> dict[str, str]:
    """Parse ``alias name='value'`` lines (as printed by the ``alias`` builtin)."""
    aliases: dict[str, str] = {}
    for line in text.splitlines():
        m = ALIAS_LINE.match(line)
        if m:
            aliases[m.group(1)] = m.group(3)
    return aliases


def _is_aliasable(token: str) -> bool:
    """Tokens that vary per invocation (paths, URLs, numbers, quoted text)
    make poor alias material, so prefixes stop before them."""
    if not token or len(token) > 40:
        return False
    if any(c in token for c in "/~$*?:@=\"'` "):
        return False
    return not token.isdigit()


def count_prefixes(entries: Iterable[HistoryEntry]) -> Counter:
    """Count token-prefix tuples over every simple command in ``entries``."""
    counts: Counter = Counter()
    for e in entries:
        for seg in split_segments(e.command)[0]:
            tokens = tokenize(seg)
            if not tokens or ASSIGNMENT.match(tokens[0]):
                continue
            prefix: list[str] = []
            for tok in tokens[:MAX_PREFIX_TOKENS]:
                if not _is_aliasable(tok):
                    break
                prefix.append(tok)
                counts[tuple(prefix)] += 1
    return counts


def make_name(tokens: Sequence[str], taken: set[str]) -> str:
    """Derive a short, unused alias name from ``tokens``.

    ``git commit -m`` -> ``gcm``; ``kubectl`` -> ``kb``.  On collision we
    append more letters from the last token, then a digit.
    """
    words = [t.lstrip("-") for t in tokens if t.lstrip("-")]
    if len(words) == 1:
        word = words[0].lower()
        consonant = next((c for c in word[1:] if c.isalpha() and c not in "aeiou"), word[1:2])
        base = word[0] + consonant
    else:
        base = "".join(w[0] for w in words).lower()
    base = re.sub(r"[^a-z0-9]", "", base) or "a"

    candidate = base
    extra = re.sub(r"[^a-z0-9]", "", words[-1].lower())[1:]
    i = 0
    while candidate in taken or candidate in RESERVED:
        if i < len(extra):
            candidate += extra[i]
            i += 1
        else:
            n = 2
            while f"{base}{n}" in taken or f"{base}{n}" in RESERVED:
                n += 1
            candidate = f"{base}{n}"
            break
    return candidate


def _redundant(a: tuple[str, ...], ca: int, b: tuple[str, ...], cb: int) -> bool:
    """True when one prefix extends the other *and* they're typed about equally
    often, i.e. ``git commit`` is nearly always ``git commit -m``.  When the
    counts differ a lot, both aliases earn their keep (``gc`` and ``gcm``)."""
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if longer[: len(shorter)] != shorter:
        return False
    return min(ca, cb) / max(ca, cb) >= REDUNDANCY_RATIO


def suggest_aliases(
    entries: Sequence[HistoryEntry],
    limit: int = 10,
    min_count: int = 3,
    min_length: int = 6,
    existing: dict[str, str] | None = None,
    known_programs: Iterable[str] = (),
) -> list[AliasSuggestion]:
    """Return up to ``limit`` alias suggestions, best first."""
    existing = existing or {}
    already_aliased = {v.strip() for v in existing.values()}
    taken = set(existing) | set(known_programs)

    scored = []
    for prefix, count in count_prefixes(entries).items():
        text = " ".join(prefix)
        if count < min_count or len(text) < min_length or text in already_aliased:
            continue
        # Approximate savings with a 2–3 char alias for ranking purposes.
        approx_name_len = 2 if len(prefix) == 1 else min(len(prefix), 4)
        scored.append((count * (len(text) - approx_name_len), count, prefix))
    # Highest savings first; ties broken by shorter, then alphabetical, prefix.
    scored.sort(key=lambda x: (-x[0], len(x[2]), x[2]))

    chosen: list[tuple[tuple[str, ...], int]] = []
    for _, count, prefix in scored:
        if any(_redundant(prefix, count, p, c) for p, c in chosen):
            continue
        chosen.append((prefix, count))
        if len(chosen) >= limit:
            break

    suggestions = []
    for prefix, count in chosen:
        name = make_name(prefix, taken)
        taken.add(name)
        suggestions.append(AliasSuggestion(name, " ".join(prefix), count))
    # Re-rank by the real savings now that the actual names are known.
    suggestions.sort(key=lambda s: (-s.keystrokes_saved, s.name))
    return [s for s in suggestions if s.keystrokes_saved > 0]

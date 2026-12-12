"""An order-n Markov chain over arbitrary string tokens.

The chain stores, for every *state* (a tuple of the previous ``order``
tokens), a frequency table of the tokens that followed it in the training
data. Generation is a random walk: look at the current state, sample the next
token in proportion to its observed count, slide the window, repeat.

Sequences are padded with ``order`` copies of a BEGIN sentinel and terminated
with an END sentinel, so the model also learns *how texts start and stop*.
"""

from __future__ import annotations

import bisect
import itertools
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable, Iterator, Sequence

BEGIN = "\x02"  # start-of-text control char; never appears in real tokens
END = "\x03"  # end-of-text control char

State = tuple[str, ...]

FORMAT_VERSION = 1


class MarkovChain:
    """A trainable, serialisable n-gram Markov model."""

    def __init__(self, order: int = 2, mode: str = "word") -> None:
        if order < 1:
            raise ValueError("order must be >= 1")
        self.order = order
        self.mode = mode
        self._counts: dict[State, Counter[str]] = defaultdict(Counter)
        # Cumulative-weight tables built lazily for O(log k) sampling.
        self._cdf_cache: dict[State, tuple[list[str], list[int]]] = {}

    # ------------------------------------------------------------------ train
    def train(self, sequences: Iterable[Sequence[str]]) -> "MarkovChain":
        """Add every (state → next token) transition in ``sequences``."""
        for seq in sequences:
            if not seq:
                continue
            padded = [BEGIN] * self.order + list(seq) + [END]
            for i in range(len(padded) - self.order):
                state = tuple(padded[i : i + self.order])
                self._counts[state][padded[i + self.order]] += 1
        self._cdf_cache.clear()  # counts changed; cached tables are stale
        return self

    # ---------------------------------------------------------------- inspect
    @property
    def num_states(self) -> int:
        return len(self._counts)

    @property
    def num_transitions(self) -> int:
        """Total number of observed transitions (sum of all counts)."""
        return sum(sum(c.values()) for c in self._counts.values())

    def vocabulary(self) -> set[str]:
        vocab = {t for c in self._counts.values() for t in c}
        vocab.update(t for s in self._counts for t in s)
        vocab.discard(BEGIN)
        vocab.discard(END)
        return vocab

    def transitions(self, state: Sequence[str]) -> dict[str, float]:
        """Return the next-token probability distribution for ``state``."""
        counter = self._counts.get(tuple(state))
        if not counter:
            return {}
        total = sum(counter.values())
        return {tok: n / total for tok, n in counter.items()}

    def entropy(self, state: Sequence[str]) -> float:
        """Shannon entropy (bits) of the next-token distribution at ``state``."""
        return -sum(p * math.log2(p) for p in self.transitions(state).values())

    def average_entropy(self) -> float:
        """Entropy averaged over states, weighted by how often each occurs.

        Low values mean the model mostly copies its training text; high values
        mean it has many choices at each step.
        """
        total = self.num_transitions
        if not total:
            return 0.0
        return sum(
            sum(c.values()) / total * self.entropy(s) for s, c in self._counts.items()
        )

    # --------------------------------------------------------------- generate
    def _cdf(self, state: State) -> tuple[list[str], list[int]]:
        table = self._cdf_cache.get(state)
        if table is None:
            counter = self._counts[state]
            tokens = sorted(counter)  # sorted → deterministic for a given seed
            cumulative = list(itertools.accumulate(counter[t] for t in tokens))
            table = self._cdf_cache[state] = (tokens, cumulative)
        return table

    def sample_next(self, state: Sequence[str], rng: random.Random) -> str:
        """Draw the next token from ``state`` using weighted random choice."""
        state = tuple(state)
        if state not in self._counts:
            raise KeyError(f"unseen state: {state!r}")
        tokens, cumulative = self._cdf(state)
        r = rng.randrange(cumulative[-1])
        return tokens[bisect.bisect_right(cumulative, r)]

    def walk(
        self,
        rng: random.Random | None = None,
        seed_tokens: Sequence[str] = (),
        max_tokens: int = 100,
    ) -> Iterator[str]:
        """Yield tokens from a random walk until END or ``max_tokens``.

        ``seed_tokens`` optionally fixes the opening of the text; the last
        ``order`` of them must form a state seen during training (with BEGIN
        padding if fewer than ``order`` are given).
        """
        if not self._counts:
            raise ValueError("model is untrained")
        rng = rng or random.Random()
        state = ([BEGIN] * self.order + list(seed_tokens))[-self.order :]
        if tuple(state) not in self._counts:
            raise KeyError(f"seed {list(seed_tokens)!r} never seen in training data")
        yield from seed_tokens
        for _ in range(max_tokens - len(seed_tokens)):
            tok = self.sample_next(state, rng)
            if tok == END:
                return
            yield tok
            state = state[1:] + [tok]

    def generate(
        self,
        rng: random.Random | None = None,
        seed_tokens: Sequence[str] = (),
        max_tokens: int = 100,
    ) -> list[str]:
        return list(self.walk(rng, seed_tokens, max_tokens))

    # -------------------------------------------------------------- serialise
    def to_dict(self) -> dict:
        # JSON keys must be strings, so states are stored as lists in a list.
        return {
            "version": FORMAT_VERSION,
            "order": self.order,
            "mode": self.mode,
            "transitions": [
                [list(state), dict(counter)] for state, counter in self._counts.items()
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MarkovChain":
        if data.get("version") != FORMAT_VERSION:
            raise ValueError(f"unsupported model version {data.get('version')!r}")
        chain = cls(order=data["order"], mode=data["mode"])
        for state, counts in data["transitions"]:
            if len(state) != chain.order:
                raise ValueError("state length does not match model order")
            chain._counts[tuple(state)] = Counter(counts)
        return chain

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False), "utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "MarkovChain":
        return cls.from_dict(json.loads(Path(path).read_text("utf-8")))

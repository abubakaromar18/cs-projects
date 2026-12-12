"""High-level text generation on top of :class:`MarkovChain`.

Adds the things a raw random walk lacks: building from text, retrying until
output is long enough, and an optional *novelty* filter that rejects output
which simply reproduces a long run of the training text.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .model import MarkovChain
from .tokenize import detokenize, tokenize


@dataclass
class TextGenerator:
    chain: MarkovChain
    # Token n-grams of the training text, used by the novelty check.
    _source_ngrams: set[tuple[str, ...]] = field(default_factory=set, repr=False)
    # Whole training sequences, so short verbatim copies are caught too.
    _source_seqs: set[tuple[str, ...]] = field(default_factory=set, repr=False)
    overlap_n: int = 0

    @classmethod
    def from_text(
        cls, text: str, order: int = 2, mode: str = "word", overlap_n: int | None = None
    ) -> "TextGenerator":
        """Train a chain on ``text``.

        ``overlap_n`` (default ``order + 3``) is the length of copied n-gram
        that counts as plagiarism for :meth:`sentence` with ``novel=True``.
        """
        sequences = tokenize(text, mode)
        chain = MarkovChain(order, mode).train(sequences)
        gen = cls(chain)
        gen.overlap_n = overlap_n if overlap_n is not None else order + 3
        gen._source_ngrams = {
            tuple(seq[i : i + gen.overlap_n])
            for seq in sequences
            for i in range(len(seq) - gen.overlap_n + 1)
        }
        gen._source_seqs = {tuple(seq) for seq in sequences}
        return gen

    def is_novel(self, tokens: list[str]) -> bool:
        """True unless ``tokens`` copies training text.

        Copying means: equal to a whole training sequence, or containing any
        ``overlap_n``-token run that appears in training.
        """
        if tuple(tokens) in self._source_seqs:
            return False
        n = self.overlap_n
        return not any(
            tuple(tokens[i : i + n]) in self._source_ngrams
            for i in range(len(tokens) - n + 1)
        )

    def sentence(
        self,
        rng: random.Random | None = None,
        start: str = "",
        min_tokens: int = 1,
        max_tokens: int = 60,
        novel: bool = False,
        tries: int = 200,
    ) -> str | None:
        """Generate one piece of text, or ``None`` if constraints can't be met.

        ``start`` seeds the output (tokenised with the chain's mode).
        """
        rng = rng or random.Random()
        mode = self.chain.mode
        seed = tokenize(start, mode)[0] if start.strip() else []
        for _ in range(tries):
            tokens = self.chain.generate(rng, seed, max_tokens)
            if len(tokens) < min_tokens:
                continue
            if novel and not self.is_novel(tokens):
                continue
            return detokenize(tokens, mode)
        return None

    def paragraph(self, n: int, rng: random.Random | None = None, **kwargs) -> str:
        """Join ``n`` generated sentences into a paragraph."""
        rng = rng or random.Random()
        parts = [s for _ in range(n) if (s := self.sentence(rng, **kwargs))]
        joiner = " " if self.chain.mode == "word" else "\n"
        return joiner.join(parts)

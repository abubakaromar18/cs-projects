"""Turning raw text into token sequences, and token sequences back into text.

Two tokenisation modes are supported:

* ``word`` — words and punctuation become separate tokens, and the text is
  split into sentences so the model learns where sentences start and end.
* ``char`` — every character is a token; the whole text is one sequence.
  Character models need a higher order (4–8) to produce readable output.
"""

from __future__ import annotations

import re

# A word (letters, digits, apostrophes, inner hyphens) or one punctuation mark.
_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*|[^\sA-Za-z0-9]")

# Sentence boundary: terminal punctuation (optionally followed by a closing
# quote/bracket) and then whitespace.
_SENTENCE_RE = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+")

# Punctuation that attaches to the previous word when detokenising.
_NO_SPACE_BEFORE = set(".,!?;:%)]}”’")
# Punctuation that attaches to the following word.
_NO_SPACE_AFTER = set("([{“‘$")

MODES = ("word", "char")


def split_sentences(text: str) -> list[str]:
    """Split ``text`` into sentences on ., ! or ? followed by whitespace."""
    text = " ".join(text.split())  # normalise all whitespace to single spaces
    if not text:
        return []
    return [s.strip() for s in _SENTENCE_RE.split(text) if s.strip()]


def word_tokens(sentence: str) -> list[str]:
    """Tokenise one sentence into words and punctuation marks."""
    return _TOKEN_RE.findall(sentence)


def tokenize(text: str, mode: str = "word") -> list[list[str]]:
    """Return a list of token sequences for ``text``.

    In word mode each sentence is its own sequence; in char mode the whole
    (whitespace-normalised) text is a single sequence of characters.
    """
    if mode == "word":
        return [toks for s in split_sentences(text) if (toks := word_tokens(s))]
    if mode == "char":
        normalised = " ".join(text.split())
        return [list(normalised)] if normalised else []
    raise ValueError(f"unknown mode {mode!r}; expected one of {MODES}")


def detokenize(tokens: list[str], mode: str = "word") -> str:
    """Join tokens back into readable text (inverse of :func:`tokenize`)."""
    if mode == "char":
        return "".join(tokens)
    out: list[str] = []
    for tok in tokens:
        if out and tok not in _NO_SPACE_BEFORE and out[-1] not in _NO_SPACE_AFTER:
            out.append(" ")
        out.append(tok)
    return "".join(out)

"""Markov chain text generation with n-gram models."""

from .generator import TextGenerator
from .model import BEGIN, END, MarkovChain
from .tokenize import detokenize, split_sentences, tokenize

__all__ = [
    "BEGIN",
    "END",
    "MarkovChain",
    "TextGenerator",
    "detokenize",
    "split_sentences",
    "tokenize",
]
__version__ = "1.0.0"

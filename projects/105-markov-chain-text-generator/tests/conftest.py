from pathlib import Path

import pytest

CORPUS = Path(__file__).resolve().parent.parent / "corpora" / "lighthouse.txt"


@pytest.fixture
def corpus_path() -> Path:
    return CORPUS


@pytest.fixture
def corpus_text() -> str:
    return CORPUS.read_text("utf-8")

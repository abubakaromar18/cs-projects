import random

import pytest

from markov.cli import main
from markov.generator import TextGenerator
from markov.tokenize import split_sentences


def test_generated_sentences_end_with_punctuation(corpus_text):
    gen = TextGenerator.from_text(corpus_text, order=2)
    rng = random.Random(3)
    for _ in range(20):
        s = gen.sentence(rng)
        assert s and s[-1] in ".!?"


def test_start_prefix_is_respected(corpus_text):
    gen = TextGenerator.from_text(corpus_text, order=2)
    s = gen.sentence(random.Random(0), start="The keeper")
    assert s.startswith("The keeper")


def test_min_tokens_filter(corpus_text):
    gen = TextGenerator.from_text(corpus_text, order=1)
    s = gen.sentence(random.Random(0), min_tokens=12)
    assert len(s.split()) >= 10  # punctuation tokens attach to words


def test_novel_output_does_not_copy_long_runs(corpus_text):
    gen = TextGenerator.from_text(corpus_text, order=1, overlap_n=5)
    rng = random.Random(11)
    sources = split_sentences(corpus_text)
    for _ in range(10):
        s = gen.sentence(rng, novel=True, min_tokens=6)
        assert s is not None
        assert s not in sources
        assert gen.is_novel(s.replace(".", " .").split())


def test_impossible_constraints_return_none():
    gen = TextGenerator.from_text("One two three.", order=2)
    # Only one possible sentence, and it is never novel.
    assert gen.sentence(random.Random(0), novel=True, tries=20) is None


def test_char_mode_generates_text(corpus_text):
    gen = TextGenerator.from_text(corpus_text, order=5, mode="char")
    s = gen.sentence(random.Random(2), max_tokens=200)
    assert s and len(s) <= 200


def test_paragraph_joins_sentences(corpus_text):
    gen = TextGenerator.from_text(corpus_text, order=2)
    para = gen.paragraph(4, random.Random(9))
    assert len(split_sentences(para)) >= 4


# ---------------------------------------------------------------------- CLI
def test_cli_generate_is_reproducible(corpus_path, capsys):
    argv = ["generate", "--corpus", str(corpus_path), "-n", "3", "--seed", "4"]
    assert main(argv) == 0
    first = capsys.readouterr().out
    assert main(argv) == 0
    assert capsys.readouterr().out == first
    assert len(first.strip().splitlines()) == 3


def test_cli_train_then_generate_from_model(corpus_path, tmp_path, capsys):
    model = tmp_path / "model.json"
    assert main(["train", str(corpus_path), "--out", str(model), "-o", "3"]) == 0
    assert "order-3" in capsys.readouterr().out
    assert main(["generate", "--model", str(model), "-n", "2", "--seed", "1"]) == 0
    assert len(capsys.readouterr().out.strip().splitlines()) == 2


def test_cli_stats(corpus_path, capsys):
    assert main(["stats", str(corpus_path)]) == 0
    out = capsys.readouterr().out
    assert "vocabulary:" in out and "avg entropy:" in out and "'The'" in out


def test_cli_unknown_start_reports_error(corpus_path, capsys):
    rc = main(["generate", "--corpus", str(corpus_path), "--start", "Zebras dance"])
    assert rc == 2
    assert "never seen" in capsys.readouterr().err


def test_cli_requires_a_source():
    with pytest.raises(SystemExit):
        main(["generate"])

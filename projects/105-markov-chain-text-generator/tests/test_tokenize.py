import pytest

from markov.tokenize import detokenize, split_sentences, tokenize, word_tokens


def test_split_sentences_handles_terminators_and_whitespace():
    text = "Hello there.  How are you?\nI'm fine!   Good."
    assert split_sentences(text) == ["Hello there.", "How are you?", "I'm fine!", "Good."]


def test_split_sentences_empty():
    assert split_sentences("   \n ") == []


def test_word_tokens_keeps_contractions_and_hyphens_together():
    assert word_tokens("It's a well-known fact, isn't it?") == [
        "It's", "a", "well-known", "fact", ",", "isn't", "it", "?",
    ]


def test_tokenize_word_mode_one_sequence_per_sentence():
    seqs = tokenize("A b. C d!")
    assert seqs == [["A", "b", "."], ["C", "d", "!"]]


def test_tokenize_char_mode_normalises_whitespace():
    assert tokenize("ab\n  c", mode="char") == [["a", "b", " ", "c"]]


def test_tokenize_rejects_unknown_mode():
    with pytest.raises(ValueError):
        tokenize("x", mode="syllable")


@pytest.mark.parametrize(
    "sentence",
    ["The lamp turned slowly, and the beam swept on.", "Is it (really) true?"],
)
def test_detokenize_round_trips_word_mode(sentence):
    assert detokenize(word_tokens(sentence)) == sentence


def test_detokenize_char_mode():
    assert detokenize(list("hi there"), mode="char") == "hi there"

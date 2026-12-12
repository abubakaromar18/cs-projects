import math
import random
from collections import Counter

import pytest

from markov.model import BEGIN, END, MarkovChain


def test_rejects_bad_order():
    with pytest.raises(ValueError):
        MarkovChain(order=0)


def test_counts_transitions_with_padding():
    chain = MarkovChain(order=2).train([["a", "b", "a", "b"]])
    assert chain.transitions((BEGIN, BEGIN)) == {"a": 1.0}
    assert chain.transitions((BEGIN, "a")) == {"b": 1.0}
    assert chain.transitions(("a", "b")) == {"a": 0.5, END: 0.5}
    assert chain.num_transitions == 5  # len(seq) + 1 (the END transition)


def test_unseen_state_has_empty_distribution():
    chain = MarkovChain(order=1).train([["x"]])
    assert chain.transitions(("nope",)) == {}
    assert chain.entropy(("nope",)) == 0


def test_entropy_of_fair_coin_is_one_bit():
    chain = MarkovChain(order=1).train([["h"], ["t"]])
    assert chain.entropy((BEGIN,)) == pytest.approx(1.0)


def test_average_entropy_zero_for_deterministic_text():
    chain = MarkovChain(order=1).train([list("abcdef")])
    assert chain.average_entropy() == 0


def test_vocabulary_excludes_sentinels():
    chain = MarkovChain(order=1).train([["a", "b"], ["c"]])
    assert chain.vocabulary() == {"a", "b", "c"}


def test_deterministic_chain_reproduces_training_sequence():
    seq = "the quick brown fox jumps".split()
    chain = MarkovChain(order=1).train([seq])
    assert chain.generate(random.Random(0)) == seq


def test_same_seed_same_output():
    chain = MarkovChain(order=1).train([list("abracadabra"), list("banana")])
    a = chain.generate(random.Random(42), max_tokens=50)
    b = chain.generate(random.Random(42), max_tokens=50)
    assert a == b


def test_sampling_matches_observed_frequencies():
    # From BEGIN: "x" seen 3 times, "y" once → P(x) = 0.75.
    chain = MarkovChain(order=1).train([["x"], ["x"], ["x"], ["y"]])
    rng = random.Random(1)
    draws = Counter(chain.sample_next((BEGIN,), rng) for _ in range(20_000))
    assert draws["x"] / 20_000 == pytest.approx(0.75, abs=0.02)


def test_every_generated_transition_was_observed():
    seqs = [list("mississippi"), list("missouri"), list("minnesota")]
    chain = MarkovChain(order=2).train(seqs)
    rng = random.Random(7)
    for _ in range(50):
        out = chain.generate(rng)
        padded = [BEGIN, BEGIN] + out
        for i in range(len(out)):
            assert padded[i + 2] in chain.transitions(padded[i : i + 2])


def test_max_tokens_caps_length():
    chain = MarkovChain(order=1).train([["a", "a"]])  # a → a loop possible
    assert len(chain.generate(random.Random(0), max_tokens=10)) <= 10


def test_seed_tokens_prefix_output():
    chain = MarkovChain(order=1).train([["red", "fish"], ["blue", "fish"]])
    assert chain.generate(random.Random(0), seed_tokens=["blue"]) == ["blue", "fish"]


def test_unknown_seed_raises():
    chain = MarkovChain(order=1).train([["a"]])
    with pytest.raises(KeyError):
        chain.generate(seed_tokens=["zzz"])


def test_untrained_model_raises():
    with pytest.raises(ValueError):
        MarkovChain().generate()


def test_save_and_load_round_trip(tmp_path):
    chain = MarkovChain(order=3, mode="char").train([list("hello world"), list("help")])
    path = tmp_path / "m.json"
    chain.save(path)
    loaded = MarkovChain.load(path)
    assert (loaded.order, loaded.mode) == (3, "char")
    assert loaded.to_dict() == chain.to_dict()
    assert loaded.generate(random.Random(5)) == chain.generate(random.Random(5))


def test_load_rejects_wrong_version():
    with pytest.raises(ValueError):
        MarkovChain.from_dict({"version": 99, "order": 1, "mode": "word", "transitions": []})


def test_training_twice_accumulates_and_invalidates_cache():
    chain = MarkovChain(order=1).train([["a"]])
    assert chain.generate(random.Random(0)) == ["a"]  # populates the CDF cache
    chain.train([["b"]] * 1000)
    outs = {tuple(chain.generate(random.Random(s))) for s in range(20)}
    assert ("b",) in outs
    assert math.isclose(chain.transitions((BEGIN,))["b"], 1000 / 1001)

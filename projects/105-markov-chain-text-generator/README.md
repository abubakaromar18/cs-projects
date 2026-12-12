# Markov Chain Text Generator

A small, dependency-free Python library and CLI that learns an **order-n
Markov chain** from any text and generates new text that sounds like it. It
works over **words** (sentence-aware, with punctuation) or **characters**,
can save trained models as JSON, reports model statistics such as entropy,
and has an optional **novelty filter** that rejects output that just copies
the training text.

## Key CS concepts

| Concept | Where |
| --- | --- |
| Markov property / discrete-time Markov chains — the next token depends only on the previous *n* | `model.py` |
| N-gram language models built from frequency tables (`Counter` per state) | `MarkovChain.train` |
| Start/end sentinels so the model learns how sequences begin and stop | `BEGIN` / `END` padding |
| Weighted random sampling via cumulative sums + binary search (`bisect`), O(log k) per draw, with lazily built and invalidated caches | `MarkovChain.sample_next` |
| Shannon entropy as a measure of how "creative" vs. "memorised" a model is | `entropy`, `average_entropy` |
| Reproducible randomness by threading a seeded `random.Random` | everywhere |
| Rejection sampling (retry until constraints such as length or novelty hold) | `TextGenerator.sentence` |
| Tokenisation and detokenisation with regular expressions | `tokenize.py` |
| Serialising a model with non-string keys to JSON | `to_dict` / `from_dict` |

## Layout

```
src/markov/
  tokenize.py    sentence splitting, word/char tokenisation, detokenisation
  model.py       MarkovChain: train, sample, walk, entropy, save/load
  generator.py   TextGenerator: from_text, sentence, paragraph, novelty filter
  cli.py         `markov train | generate | stats`
corpora/lighthouse.txt   a short original sample corpus
tests/           pytest suite (38 tests)
```

## Build, run, test

Requires Python 3.10+. No runtime dependencies; pytest for the tests.

```bash
make test                 # python3 -m pytest -q
make demo                 # 5 novel word-level sentences, seed 7
make char                 # character-level output, order 6
make stats                # model statistics for the sample corpus

# or install the `markov` command
pip install -e '.[test]'
markov generate --corpus corpora/lighthouse.txt -n 3 --seed 1
markov train mybook.txt -o 3 --out book.json
markov generate --model book.json --start "It was" -n 5
cat notes.txt | markov stats - -o 2
```

Main `generate` options: `-o/--order`, `-m/--mode word|char`, `-n/--count`,
`--seed`, `--start "opening words"`, `--min`/`--max` token limits, `--novel`.

## Example output

```
$ make demo
Every night the lamp brighter.
They said the lamp brighter.
They said the lamp.
Years later the lamp.
He climbed the stairs.

$ make char
The light the keeper climbed the boat was safe in the table beside him, and turned brighter. ...

$ make stats
order:            2 (word tokens)
vocabulary:       144
states:           281
transitions:      388
avg entropy:      0.606 bits/token
common openings:
   32.0%  'The'
   12.0%  'She'
    8.0%  'Every'
```

Average entropy falls quickly as the order rises on this small corpus
(order 1: 1.64 bits, order 2: 0.61, order 3: 0.36). That is the classic
trade-off: higher orders read more fluently but copy more of the source, and
the `--novel` filter then has fewer original paths to choose from (which is
why the novel sentences above are short). Bigger corpora fix this.

## Using it as a library

```python
import random
from markov import TextGenerator

gen = TextGenerator.from_text(open("book.txt").read(), order=2)
print(gen.sentence(random.Random(42), start="The", min_tokens=8, novel=True))
print(gen.paragraph(5))
```

## Possible extensions

- Back-off / interpolation: fall back to a lower order when a state is rare
  (Katz back-off, or a simple "stupid back-off").
- A temperature parameter that sharpens or flattens each distribution.
- Perplexity of a held-out text under the model, to pick the best order.
- Train on several authors and mix their chains with weights.
- Store counts in SQLite for corpora too large for memory.
- Generate backwards from an ending word (train on reversed sequences) for
  rhyming lines.

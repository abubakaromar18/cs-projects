"""Command-line interface: ``markov train | generate | stats``."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from .generator import TextGenerator
from .model import BEGIN, MarkovChain
from .tokenize import MODES, detokenize


def _read_corpus(paths: list[str]) -> str:
    texts = []
    for p in paths:
        texts.append(sys.stdin.read() if p == "-" else Path(p).read_text("utf-8"))
    return "\n".join(texts)


def _add_model_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("-o", "--order", type=int, default=2, help="n-gram order (default 2)")
    p.add_argument("-m", "--mode", choices=MODES, default="word", help="token type")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="markov", description="N-gram Markov chain text generator."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    t = sub.add_parser("train", help="train a model and save it as JSON")
    t.add_argument("corpus", nargs="+", help="text file(s), or - for stdin")
    t.add_argument("--out", required=True, help="where to write the model JSON")
    _add_model_args(t)

    g = sub.add_parser("generate", help="generate text")
    src = g.add_mutually_exclusive_group(required=True)
    src.add_argument("--model", help="a model JSON written by 'train'")
    src.add_argument("--corpus", nargs="+", help="train on the fly from text file(s)")
    _add_model_args(g)
    g.add_argument("-n", "--count", type=int, default=5, help="number of outputs")
    g.add_argument("--seed", type=int, help="random seed for reproducible output")
    g.add_argument("--start", default="", help="text the output must begin with")
    g.add_argument("--min", dest="min_tokens", type=int, default=5)
    g.add_argument("--max", dest="max_tokens", type=int, default=60)
    g.add_argument(
        "--novel", action="store_true", help="reject output that copies long runs"
    )

    s = sub.add_parser("stats", help="describe a corpus's model")
    s.add_argument("corpus", nargs="+")
    _add_model_args(s)
    s.add_argument("--top", type=int, default=5, help="show N most common openings")
    return parser


def cmd_train(args: argparse.Namespace) -> int:
    gen = TextGenerator.from_text(_read_corpus(args.corpus), args.order, args.mode)
    gen.chain.save(args.out)
    print(
        f"trained order-{args.order} {args.mode} model: "
        f"{gen.chain.num_states} states, {gen.chain.num_transitions} transitions "
        f"→ {args.out}"
    )
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    if args.model:
        chain = MarkovChain.load(args.model)
        gen = TextGenerator(chain)  # no source text → novelty check is a no-op
        if args.novel:
            print("note: --novel needs --corpus; ignoring", file=sys.stderr)
    else:
        gen = TextGenerator.from_text(_read_corpus(args.corpus), args.order, args.mode)
    rng = random.Random(args.seed)
    produced = 0
    for _ in range(args.count):
        try:
            text = gen.sentence(
                rng,
                start=args.start,
                min_tokens=args.min_tokens,
                max_tokens=args.max_tokens,
                novel=args.novel,
            )
        except KeyError as exc:
            print(f"error: {exc.args[0]}", file=sys.stderr)
            return 2
        if text is not None:
            print(text)
            produced += 1
    if not produced:
        print("error: could not satisfy constraints; try a lower order", file=sys.stderr)
        return 1
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    chain = TextGenerator.from_text(_read_corpus(args.corpus), args.order, args.mode).chain
    print(f"order:            {chain.order} ({chain.mode} tokens)")
    print(f"vocabulary:       {len(chain.vocabulary())}")
    print(f"states:           {chain.num_states}")
    print(f"transitions:      {chain.num_transitions}")
    print(f"avg entropy:      {chain.average_entropy():.3f} bits/token")
    start = (BEGIN,) * chain.order
    openings = sorted(chain.transitions(start).items(), key=lambda kv: -kv[1])
    if openings:
        print("common openings:")
        for tok, p in openings[: args.top]:
            print(f"  {p:6.1%}  {detokenize([tok], chain.mode)!r}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    handler = {"train": cmd_train, "generate": cmd_generate, "stats": cmd_stats}
    return handler[args.command](args)

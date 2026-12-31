"""Command-line interface.

    movierec evaluate  [--model als] [--factors 10] ...
    movierec recommend --user 7 [-n 10]
    movierec similar   --movie "Neon Tide"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .data import load_csv, train_test_split
from .metrics import evaluate
from .models import MODELS, make_model
from .recommend import recommend, similar_items

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _load(args):
    ratings = Path(args.ratings)
    movies = Path(args.movies) if args.movies else None
    if movies is not None and not movies.exists():
        movies = None
    return load_csv(ratings, movies)


def _model(args):
    kwargs = {"n_factors": args.factors, "seed": args.seed}
    if args.epochs is not None:
        kwargs["n_epochs"] = args.epochs
    if args.reg is not None:
        kwargs["reg"] = args.reg
    if args.model == "bias":
        kwargs = {"reg": args.reg if args.reg is not None else 5.0}
    return make_model(args.model, **kwargs)


def cmd_evaluate(args) -> int:
    data = _load(args)
    train, test = train_test_split(data, args.test_fraction, args.seed)
    print(
        f"{data.n_users} users, {data.n_items} items, {len(data)} ratings "
        f"(density {data.density:.1%}); train={len(train)} test={len(test)}"
    )
    names = list(MODELS) if args.model == "all" else [args.model]
    header = f"{'model':<6} {'RMSE':>7} {'MAE':>7} {'P@'+str(args.k):>7} {'R@'+str(args.k):>7} {'NDCG':>7}"
    print(header)
    print("-" * len(header))
    for name in names:
        args.model = name
        m = _model(args).fit(train)
        r = evaluate(m, train, test, args.k)
        k = args.k
        print(
            f"{name:<6} {r['rmse']:7.4f} {r['mae']:7.4f} {r[f'precision@{k}']:7.4f} "
            f"{r[f'recall@{k}']:7.4f} {r[f'ndcg@{k}']:7.4f}"
        )
    return 0


def cmd_recommend(args) -> int:
    data = _load(args)
    if args.user not in data.user_index:
        print(f"unknown user {args.user!r}", file=sys.stderr)
        return 2
    u = data.user_index[args.user]
    model = _model(args).fit(data)
    print(f"User {args.user} rated highest:")
    rated = sorted(
        ((data.values[j], data.items[j]) for j in range((len(data))) if data.users[j] == u),
        reverse=True,
    )[:5]
    for r, i in rated:
        print(f"  {r:3.1f}  {data.title(int(i))}")
    print(f"Top {args.n} recommendations ({args.model}):")
    for i, score in recommend(model, data, u, args.n):
        print(f"  {score:4.2f}  {data.title(i)}")
    return 0


def cmd_similar(args) -> int:
    data = _load(args)
    matches = [i for i in range(data.n_items) if data.title(i).lower() == args.movie.lower()]
    if not matches and args.movie in data.item_index:
        matches = [data.item_index[args.movie]]
    if not matches:
        print(f"unknown movie {args.movie!r}", file=sys.stderr)
        return 2
    if args.model in ("mean", "bias"):
        args.model = "als"
    model = _model(args).fit(data)
    print(f"Films most similar to {data.title(matches[0])} (cosine of latent factors):")
    for i, sim in similar_items(model, matches[0], args.n):
        print(f"  {sim:+.3f}  {data.title(i)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="movierec", description="Matrix-factorisation movie recommender")
    p.add_argument("--ratings", default=str(DATA_DIR / "ratings.csv"))
    p.add_argument("--movies", default=str(DATA_DIR / "movies.csv"))
    p.add_argument("--model", default="als", choices=[*MODELS, "all"])
    p.add_argument("--factors", type=int, default=8)
    p.add_argument("--epochs", type=int, default=None, help="default: per-model")
    p.add_argument("--reg", type=float, default=None)
    p.add_argument("--seed", type=int, default=0)
    sub = p.add_subparsers(dest="command", required=True)

    e = sub.add_parser("evaluate", help="hold out ratings and report RMSE / ranking metrics")
    e.add_argument("--test-fraction", type=float, default=0.2)
    e.add_argument("-k", type=int, default=5)
    e.set_defaults(func=cmd_evaluate)

    r = sub.add_parser("recommend", help="top-N unseen films for a user")
    r.add_argument("--user", required=True)
    r.add_argument("-n", type=int, default=10)
    r.set_defaults(func=cmd_recommend)

    s = sub.add_parser("similar", help="films closest in latent space")
    s.add_argument("--movie", required=True, help="title or movieId")
    s.add_argument("-n", type=int, default=5)
    s.set_defaults(func=cmd_similar)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command != "evaluate" and args.model == "all":
        args.model = "als"
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

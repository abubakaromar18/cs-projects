"""Command-line demos for the consistent hashing ring.

Subcommands
-----------
``vnodes``     How the number of virtual nodes affects load balance.
``remap``      Keys moved on scale-out: consistent hashing vs. modulo.
``rebalance``  Walk a replicated cluster through joins, leaves and weights.
``lookup``     Show which nodes own a given key.
"""

from __future__ import annotations

import argparse
import sys

from .cluster import Cluster
from .hashing import HASH_FUNCTIONS
from .ring import ConsistentHashRing
from .stats import compare_remap, distribute, load_stats


def _bar(value: float, scale: float, width: int = 40) -> str:
    return "#" * max(0, round(width * value / scale)) if scale else ""


def cmd_vnodes(args: argparse.Namespace) -> None:
    names = [f"node-{i}" for i in range(args.nodes)]
    keys = [f"key-{i}" for i in range(args.keys)]
    print(f"{args.nodes} nodes, {args.keys} keys, hash={args.hash}\n")
    print(f"{'vnodes':>7} {'stddev':>9} {'CoV':>7} {'min':>7} {'max':>7} {'peak/mean':>10}")
    for v in args.vnode_counts:
        ring = ConsistentHashRing(names, vnodes=v, hash_fn=args.hash)
        s = load_stats(distribute(ring, keys))
        print(
            f"{v:>7} {s.stddev:>9.1f} {s.coefficient_of_variation:>7.3f} "
            f"{s.min:>7} {s.max:>7} {s.peak_to_mean:>10.2f}"
        )


def cmd_remap(args: argparse.Namespace) -> None:
    print(f"Adding 1 node to N nodes, {args.keys} keys\n")
    print(f"{'N':>4} {'ideal':>8} {'consistent':>11} {'modulo':>8}")
    for n in args.sizes:
        r = compare_remap(n, args.keys, vnodes=args.vnodes, hash_fn=args.hash)
        print(
            f"{n:>4} {r.ideal_fraction:>8.1%} {r.consistent_fraction:>11.1%} "
            f"{r.modulo_fraction:>8.1%}"
        )


def _print_load(cluster: Cluster) -> None:
    load = cluster.load()
    peak = max(load.values())
    for name, count in load.items():
        print(f"    {name:>10} {count:>6} {_bar(count, peak)}")


def cmd_rebalance(args: argparse.Namespace) -> None:
    cluster = Cluster(
        [f"node-{i}" for i in range(args.nodes)],
        replication=args.replication,
        vnodes=args.vnodes,
        hash_fn=args.hash,
    )
    for i in range(args.keys):
        cluster.put(f"user:{i}", {"id": i})
    print(f"Initial cluster (replication={args.replication}):")
    _print_load(cluster)

    steps = [
        ("add", f"node-{args.nodes}", 1.0),
        ("add", "big-node", 2.0),
        ("remove", "node-0", None),
    ]
    for action, name, weight in steps:
        print()
        report = cluster.add_node(name, weight) if action == "add" else cluster.remove_node(name)
        print(report.summary() if args.verbose else report.summary().splitlines()[0])
        _print_load(cluster)
        problems = cluster.verify()
        print(f"    invariants: {'OK' if not problems else f'{len(problems)} violations'}")


def cmd_lookup(args: argparse.Namespace) -> None:
    ring = ConsistentHashRing(
        [f"node-{i}" for i in range(args.nodes)], vnodes=args.vnodes, hash_fn=args.hash
    )
    for key in args.keys:
        print(f"{key!r:>20} -> {', '.join(ring.get_nodes(key, args.replicas))}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hashring", description=__doc__.splitlines()[0])
    p.add_argument("--hash", choices=sorted(HASH_FUNCTIONS), default="md5")
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("vnodes", help="load balance vs. virtual node count")
    v.add_argument("--nodes", type=int, default=10)
    v.add_argument("--keys", type=int, default=100_000)
    v.add_argument("--vnode-counts", type=int, nargs="+", default=[1, 10, 50, 100, 200, 500])
    v.set_defaults(func=cmd_vnodes)

    r = sub.add_parser("remap", help="keys moved on scale-out")
    r.add_argument("--keys", type=int, default=50_000)
    r.add_argument("--vnodes", type=int, default=100)
    r.add_argument("--sizes", type=int, nargs="+", default=[2, 4, 8, 16, 32])
    r.set_defaults(func=cmd_remap)

    b = sub.add_parser("rebalance", help="simulate cluster membership changes")
    b.add_argument("--nodes", type=int, default=4)
    b.add_argument("--keys", type=int, default=20_000)
    b.add_argument("--vnodes", type=int, default=150)
    b.add_argument("--replication", type=int, default=2)
    b.add_argument("-v", "--verbose", action="store_true", help="show per-node data flows")
    b.set_defaults(func=cmd_rebalance)

    l = sub.add_parser("lookup", help="find owners of keys")
    l.add_argument("keys", nargs="+")
    l.add_argument("--nodes", type=int, default=5)
    l.add_argument("--vnodes", type=int, default=100)
    l.add_argument("--replicas", type=int, default=3)
    l.set_defaults(func=cmd_lookup)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())

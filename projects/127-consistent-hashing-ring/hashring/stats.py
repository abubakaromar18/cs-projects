"""Load-distribution statistics and the modulo-hashing baseline.

These helpers quantify *why* consistent hashing and virtual nodes matter:

* :func:`load_stats` summarises how evenly keys spread across nodes.
* :func:`compare_remap` contrasts how many keys move when a node is added
  under consistent hashing versus naive ``hash(key) % N`` placement.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from .hashing import md5_hash
from .ring import ConsistentHashRing


@dataclass(frozen=True)
class LoadStats:
    nodes: int
    keys: int
    mean: float
    stddev: float
    min: int
    max: int

    @property
    def coefficient_of_variation(self) -> float:
        """stddev / mean — scale-free imbalance measure (0 is perfect)."""
        return self.stddev / self.mean if self.mean else 0.0

    @property
    def peak_to_mean(self) -> float:
        """How overloaded the hottest node is relative to an even split."""
        return self.max / self.mean if self.mean else 0.0


def load_stats(counts: dict[str, int]) -> LoadStats:
    values = list(counts.values())
    if not values:
        raise ValueError("no nodes")
    n = len(values)
    total = sum(values)
    mean = total / n
    var = sum((v - mean) ** 2 for v in values) / n
    return LoadStats(n, total, mean, math.sqrt(var), min(values), max(values))


def distribute(ring: ConsistentHashRing, keys: Iterable[str]) -> dict[str, int]:
    counts = {name: 0 for name in ring.nodes}
    for key in keys:
        counts[ring.get_node(key)] += 1
    return counts


def modulo_owner(key: str, nodes: list[str]) -> str:
    """Naive placement: ``hash(key) mod N``."""
    return nodes[md5_hash(key) % len(nodes)]


@dataclass(frozen=True)
class RemapComparison:
    keys: int
    consistent_moved: int
    modulo_moved: int
    ideal_fraction: float

    @property
    def consistent_fraction(self) -> float:
        return self.consistent_moved / self.keys

    @property
    def modulo_fraction(self) -> float:
        return self.modulo_moved / self.keys


def compare_remap(
    num_nodes: int, num_keys: int, *, vnodes: int = 100, hash_fn: str = "md5"
) -> RemapComparison:
    """Add one node to an ``num_nodes`` cluster and count relocated keys."""
    names = [f"node-{i}" for i in range(num_nodes)]
    keys = [f"key-{i}" for i in range(num_keys)]

    ring = ConsistentHashRing(names, vnodes=vnodes, hash_fn=hash_fn)
    before = {k: ring.get_node(k) for k in keys}
    ring.add_node(f"node-{num_nodes}")
    consistent_moved = sum(1 for k in keys if ring.get_node(k) != before[k])

    grown = names + [f"node-{num_nodes}"]
    modulo_moved = sum(1 for k in keys if modulo_owner(k, names) != modulo_owner(k, grown))

    return RemapComparison(num_keys, consistent_moved, modulo_moved, 1 / (num_nodes + 1))

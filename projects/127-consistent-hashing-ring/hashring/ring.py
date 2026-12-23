"""Consistent hashing ring with virtual nodes and weights.

Core idea
---------
Both nodes and keys are hashed onto the same circular space ``[0, 2**64)``.
A key is owned by the first node point found walking *clockwise* from the
key's position (wrapping around at the end). Adding or removing a node only
moves the keys in the arcs adjacent to that node's points — on average
``K / N`` keys — instead of rehashing nearly everything as ``hash(k) % N``
would.

Virtual nodes
-------------
With a single point per node the arcs are wildly uneven. Giving each node
``V`` points ("virtual nodes", named ``"<node>#<i>"``) smooths the load: the
standard deviation of load shrinks roughly as ``1/sqrt(V)``. Weights scale the
number of virtual nodes, so a node with weight 2 receives ~2x the keys.

Lookup is ``O(log(N·V))`` via binary search over the sorted point list.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from typing import Iterable, Iterator

from .hashing import HashFn, get_hash


@dataclass(frozen=True)
class Node:
    """A physical node participating in the ring."""

    name: str
    weight: float = 1.0


class ConsistentHashRing:
    """A consistent hash ring mapping string keys to node names.

    Parameters
    ----------
    vnodes:
        Virtual nodes per unit of weight.
    hash_fn:
        Either a callable ``str -> int`` or the name of a registered hash.
    """

    def __init__(
        self,
        nodes: Iterable[str | Node] = (),
        *,
        vnodes: int = 100,
        hash_fn: HashFn | str = "md5",
    ) -> None:
        if vnodes < 1:
            raise ValueError("vnodes must be >= 1")
        self.vnodes = vnodes
        self._hash: HashFn = get_hash(hash_fn) if isinstance(hash_fn, str) else hash_fn
        # Parallel sorted arrays: ring positions and the node owning each one.
        self._points: list[int] = []
        self._owners: list[str] = []
        self._nodes: dict[str, Node] = {}
        for n in nodes:
            self.add_node(n)

    # ------------------------------------------------------------------ #
    # Membership
    # ------------------------------------------------------------------ #
    def _vnode_count(self, node: Node) -> int:
        return max(1, round(self.vnodes * node.weight))

    def _vnode_points(self, node: Node) -> Iterator[int]:
        for i in range(self._vnode_count(node)):
            yield self._hash(f"{node.name}#{i}")

    def add_node(self, node: str | Node, weight: float = 1.0) -> None:
        """Insert a node's virtual points into the ring."""
        if isinstance(node, str):
            node = Node(node, weight)
        if node.weight <= 0:
            raise ValueError("weight must be positive")
        if node.name in self._nodes:
            raise ValueError(f"node {node.name!r} already in ring")
        self._nodes[node.name] = node
        for point in self._vnode_points(node):
            idx = bisect.bisect_left(self._points, point)
            # Hash collisions between vnodes are astronomically unlikely in a
            # 64-bit space; if one happens, resolve deterministically by name
            # so every process builds an identical ring.
            while idx < len(self._points) and self._points[idx] == point:
                if self._owners[idx] > node.name:
                    break
                idx += 1
            self._points.insert(idx, point)
            self._owners.insert(idx, node.name)

    def remove_node(self, name: str) -> None:
        """Remove all virtual points belonging to ``name``."""
        if name not in self._nodes:
            raise KeyError(name)
        del self._nodes[name]
        keep = [(p, o) for p, o in zip(self._points, self._owners) if o != name]
        self._points = [p for p, _ in keep]
        self._owners = [o for _, o in keep]

    @property
    def nodes(self) -> list[str]:
        return sorted(self._nodes)

    def weight(self, name: str) -> float:
        return self._nodes[name].weight

    def __len__(self) -> int:
        return len(self._nodes)

    def __contains__(self, name: object) -> bool:
        return name in self._nodes

    # ------------------------------------------------------------------ #
    # Lookup
    # ------------------------------------------------------------------ #
    def _index_for(self, key: str) -> int:
        if not self._points:
            raise LookupError("ring is empty")
        h = self._hash(key)
        # Owner is the first point >= hash (bisect_left); a hash beyond the
        # last point wraps around to index 0.
        idx = bisect.bisect_left(self._points, h)
        return idx % len(self._points)

    def get_node(self, key: str) -> str:
        """Return the node responsible for ``key``."""
        return self._owners[self._index_for(key)]

    def get_nodes(self, key: str, n: int) -> list[str]:
        """Return the *preference list*: ``n`` distinct nodes for replication.

        Walks clockwise from the key, skipping virtual points whose physical
        node was already chosen (as in Amazon Dynamo).
        """
        if n < 1:
            raise ValueError("n must be >= 1")
        n = min(n, len(self._nodes))
        start = self._index_for(key)
        chosen: list[str] = []
        seen: set[str] = set()
        total = len(self._points)
        for step in range(total):
            owner = self._owners[(start + step) % total]
            if owner not in seen:
                seen.add(owner)
                chosen.append(owner)
                if len(chosen) == n:
                    break
        return chosen

    # ------------------------------------------------------------------ #
    # Introspection
    # ------------------------------------------------------------------ #
    def points(self) -> list[tuple[int, str]]:
        """All (position, node) pairs in ring order."""
        return list(zip(self._points, self._owners))

    def ownership(self) -> dict[str, float]:
        """Fraction of the hash space each node owns (sums to 1.0).

        The point at ``points[i]`` owns the arc ``(points[i-1], points[i]]``;
        the first point also owns the wrap-around arc.
        """
        from .hashing import RING_SIZE

        share = {name: 0 for name in self._nodes}
        if not self._points:
            return {}
        prev = self._points[-1] - RING_SIZE  # wrap-around predecessor
        for point, owner in zip(self._points, self._owners):
            share[owner] += point - prev
            prev = point
        return {name: arc / RING_SIZE for name, arc in share.items()}

    def __repr__(self) -> str:
        return (
            f"ConsistentHashRing(nodes={len(self._nodes)}, "
            f"points={len(self._points)}, vnodes={self.vnodes})"
        )

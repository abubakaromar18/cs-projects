"""A simulated replicated key-value cluster built on the ring.

This turns the abstract ring into something observable: each node holds a
real ``dict`` of data, and membership changes trigger an explicit
*rebalancing* step that migrates exactly the keys whose preference list
changed. The returned :class:`RebalanceReport` makes the "only ~K/N keys
move" property of consistent hashing measurable.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .ring import ConsistentHashRing, Node


@dataclass
class RebalanceReport:
    """What happened during one membership change."""

    event: str
    total_keys: int
    #: keys whose *primary* owner changed
    primaries_moved: int = 0
    #: individual replica copies transferred between nodes
    copies_transferred: int = 0
    #: replica copies deleted from nodes that no longer own them
    copies_dropped: int = 0
    #: (src, dst) -> number of copies
    flows: dict[tuple[str, str], int] = field(default_factory=dict)

    @property
    def moved_fraction(self) -> float:
        return self.primaries_moved / self.total_keys if self.total_keys else 0.0

    def summary(self) -> str:
        lines = [
            f"{self.event}: {self.primaries_moved}/{self.total_keys} primaries moved "
            f"({self.moved_fraction:.1%}), {self.copies_transferred} copies sent, "
            f"{self.copies_dropped} dropped"
        ]
        for (src, dst), count in sorted(self.flows.items()):
            lines.append(f"    {src:>10} -> {dst:<10} {count}")
        return "\n".join(lines)


class Cluster:
    """A toy distributed store with ``replication`` copies of every key."""

    def __init__(
        self,
        nodes: list[str] | None = None,
        *,
        replication: int = 1,
        vnodes: int = 100,
        hash_fn: str = "md5",
    ) -> None:
        if replication < 1:
            raise ValueError("replication must be >= 1")
        self.replication = replication
        self.ring = ConsistentHashRing(vnodes=vnodes, hash_fn=hash_fn)
        self.storage: dict[str, dict[str, object]] = {}
        for name in nodes or []:
            self.ring.add_node(name)
            self.storage[name] = {}

    # ------------------------------------------------------------------ #
    # Data path
    # ------------------------------------------------------------------ #
    def replicas_for(self, key: str) -> list[str]:
        return self.ring.get_nodes(key, self.replication)

    def put(self, key: str, value: object) -> list[str]:
        """Write ``key`` to every node in its preference list."""
        targets = self.replicas_for(key)
        for name in targets:
            self.storage[name][key] = value
        return targets

    def get(self, key: str) -> object:
        """Read from the first replica that has the key."""
        for name in self.replicas_for(key):
            if key in self.storage[name]:
                return self.storage[name][key]
        raise KeyError(key)

    def all_keys(self) -> set[str]:
        keys: set[str] = set()
        for data in self.storage.values():
            keys.update(data)
        return keys

    def load(self) -> dict[str, int]:
        """Number of keys stored on each node (replicas included)."""
        return {name: len(data) for name, data in sorted(self.storage.items())}

    # ------------------------------------------------------------------ #
    # Membership + rebalancing
    # ------------------------------------------------------------------ #
    def _snapshot_placement(self, keys: set[str]) -> dict[str, list[str]]:
        return {k: self.replicas_for(k) for k in keys}

    def add_node(self, name: str, weight: float = 1.0) -> RebalanceReport:
        keys = self.all_keys()
        before = self._snapshot_placement(keys)
        self.ring.add_node(Node(name, weight))
        self.storage[name] = {}
        return self._rebalance(f"add {name}", keys, before)

    def remove_node(self, name: str) -> RebalanceReport:
        """Gracefully decommission ``name``, handing its data off first."""
        keys = self.all_keys()
        before = self._snapshot_placement(keys)
        self.ring.remove_node(name)
        report = self._rebalance(f"remove {name}", keys, before, leaving=name)
        del self.storage[name]
        return report

    def _rebalance(
        self,
        event: str,
        keys: set[str],
        before: dict[str, list[str]],
        leaving: str | None = None,
    ) -> RebalanceReport:
        report = RebalanceReport(event=event, total_keys=len(keys))
        for key in keys:
            old, new = before[key], self.replicas_for(key)
            if old[0] != new[0]:
                report.primaries_moved += 1
            old_set, new_set = set(old), set(new)
            # Pick a source that actually has the data (prefer the old primary).
            source = next(n for n in old if key in self.storage.get(n, {}))
            value = self.storage[source][key]
            for dst in new_set - old_set:
                self.storage[dst][key] = value
                report.copies_transferred += 1
                report.flows[(source, dst)] = report.flows.get((source, dst), 0) + 1
            for gone in old_set - new_set:
                if gone in self.storage and gone != leaving:
                    self.storage[gone].pop(key, None)
                    report.copies_dropped += 1
        return report

    def verify(self) -> list[str]:
        """Return a list of invariant violations (empty means healthy)."""
        problems = []
        for key in self.all_keys():
            expected = set(self.replicas_for(key))
            actual = {n for n, data in self.storage.items() if key in data}
            if expected != actual:
                problems.append(f"{key}: expected {sorted(expected)}, found {sorted(actual)}")
        return problems

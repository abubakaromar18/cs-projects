"""Shard a cache across servers and watch what happens when one fails.

Run from the project root:  python examples/cache_sharding.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hashring import ConsistentHashRing  # noqa: E402

servers = ["cache-a:11211", "cache-b:11211", "cache-c:11211", "cache-d:11211"]
ring = ConsistentHashRing(servers, vnodes=160)

sessions = [f"session:{i}" for i in range(10_000)]
placement = {s: ring.get_node(s) for s in sessions}

print("Ownership of the hash space:")
for name, share in sorted(ring.ownership().items()):
    print(f"  {name:<15} {share:6.1%}")

failed = "cache-c:11211"
ring.remove_node(failed)
misses = sum(1 for s in sessions if ring.get_node(s) != placement[s])
lost = sum(1 for s in sessions if placement[s] == failed)

print(f"\n{failed} went down.")
print(f"  cache misses caused: {misses} ({misses / len(sessions):.1%})")
print(f"  keys that lived on the failed node: {lost}")
print("  -> only the failed node's keys miss; everyone else keeps their cache hits.")

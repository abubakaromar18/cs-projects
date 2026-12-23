# Consistent Hashing Ring

A dependency-free Python implementation of **consistent hashing** with virtual
nodes, weighted nodes, Dynamo-style replica preference lists, and a simulated
key-value cluster that **rebalances** data on membership changes and reports
exactly how much moved.

## What it does

- `ConsistentHashRing` maps string keys to nodes on a 64-bit hash ring, with
  `O(log n)` lookups via binary search over sorted virtual-node points.
- Each node gets `vnodes × weight` virtual points, so load is even and
  bigger machines can take proportionally more keys.
- `get_nodes(key, n)` returns `n` **distinct** physical nodes clockwise from
  the key, which is the replica placement used by Dynamo, Cassandra and Riak.
- `Cluster` stores real data on each node, migrates only the affected keys
  when a node joins or leaves, and checks that every key sits on exactly the
  right replicas afterwards.
- The `stats` module measures load imbalance and compares consistent hashing
  with naive `hash(key) % N` placement.
- A CLI runs each demo.

## Key CS concepts

| Concept | Where |
|---|---|
| Hash space as a circle, clockwise successor lookup, wrap-around | `ring.py` `_index_for` |
| Minimal disruption: only ~K/N keys move on join or leave | `tests/test_ring.py::test_add_node_only_moves_keys_to_new_node` |
| Virtual nodes reduce variance (~1/√V) | `hashring vnodes` |
| Weighted capacity | `Node(weight=...)`, `test_weights_scale_load` |
| Replication / preference lists that skip duplicate physical nodes | `get_nodes` |
| Data migration and invariant checking | `cluster.py` `_rebalance`, `verify` |
| Deterministic hashing (why Python's salted `hash()` is unusable here) | `hashing.py` |
| Hash finalizers / avalanche (splitmix64 on top of FNV-1a) | `fnv1a_64` |
| Modulo hashing's ~N/(N+1) remap cost | `stats.compare_remap` |

## Layout

```
hashring/
  hashing.py   deterministic 64-bit hashes (md5, sha1, blake2b, fnv1a)
  ring.py      ConsistentHashRing + Node
  cluster.py   replicated KV cluster with rebalancing reports
  stats.py     load statistics, modulo baseline
  cli.py       demos (python -m hashring ...)
examples/cache_sharding.py
tests/         pytest suite (32 tests)
```

## Build, run, test

Requires Python 3.10+. There are no runtime dependencies.

```bash
pip install -e ".[dev]"      # or: make install
make test                    # python -m pytest -q
make demo                    # run all CLI demos
python -m hashring --help
python examples/cache_sharding.py
```

## Example output

Load balance vs. virtual nodes (10 nodes, 100k keys):

```
 vnodes    stddev     CoV     min     max  peak/mean
      1    9240.9   0.924     323   27902       2.79
     10    2701.6   0.270    7341   16217       1.62
    100     554.0   0.055    9052   10988       1.10
    500     415.6   0.042    9390   10850       1.08
```

Keys relocated when adding one node:

```
   N    ideal  consistent   modulo
   4    20.0%       18.6%    80.4%
   8    11.1%       10.7%    88.8%
  32     3.0%        2.7%    97.1%
```

Cluster rebalancing (`python -m hashring rebalance --keys 10000`, replication 2):

```
add node-4: 2045/10000 primaries moved (20.4%), 4097 copies sent, 4097 dropped
        node-0   3840 ####################################
        node-1   3882 #####################################
        node-2   3956 #####################################
        node-3   4225 ########################################
        node-4   4097 #######################################
    invariants: OK

add big-node: 2575/10000 primaries moved (25.8%), 5278 copies sent, 5278 dropped
      big-node   5278 ########################################   <- weight 2.0
        ...
```

Library use:

```python
from hashring import ConsistentHashRing

ring = ConsistentHashRing(["a", "b", "c"], vnodes=128)
ring.get_node("user:42")        # 'b'
ring.get_nodes("user:42", 2)    # ['b', 'a']  (primary + replica)
ring.add_node("d", weight=2.0)  # d now owns ~36% of the space
ring.ownership()                # {'a': 0.19, 'b': 0.22, 'c': 0.23, 'd': 0.36}
```

## Possible extensions

- **Jump consistent hash** and **rendezvous (HRW) hashing** as alternatives,
  benchmarked against the ring.
- **Bounded-load consistent hashing** (Mirrokni et al.) to cap the hottest node.
- Hinted handoff and read repair for temporarily unavailable replicas.
- Zone- and rack-aware preference lists.
- Running the cluster over real sockets with `asyncio`, one process per node.
- A visualizer that draws the ring and its arcs with matplotlib.

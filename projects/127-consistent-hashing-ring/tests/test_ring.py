import pytest

from hashring import HASH_FUNCTIONS, ConsistentHashRing, Node, distribute, get_hash, load_stats
from hashring.hashing import RING_SIZE

KEYS = [f"key-{i}" for i in range(20_000)]


@pytest.mark.parametrize("name", sorted(HASH_FUNCTIONS))
def test_hashes_are_deterministic_and_in_range(name):
    fn = get_hash(name)
    for key in ["", "a", "node-1#0", "ünïcödé"]:
        assert fn(key) == fn(key)
        assert 0 <= fn(key) < RING_SIZE


def test_unknown_hash_rejected():
    with pytest.raises(ValueError):
        get_hash("crc-nope")


def test_empty_ring_lookup_fails():
    with pytest.raises(LookupError):
        ConsistentHashRing().get_node("x")


def test_single_node_owns_everything():
    ring = ConsistentHashRing(["only"], vnodes=10)
    assert {ring.get_node(k) for k in KEYS[:500]} == {"only"}
    assert ring.ownership() == {"only": pytest.approx(1.0)}


def test_lookup_is_stable_across_instances():
    a = ConsistentHashRing(["a", "b", "c"])
    b = ConsistentHashRing(["c", "a", "b"])  # insertion order must not matter
    assert all(a.get_node(k) == b.get_node(k) for k in KEYS[:2000])
    assert a.points() == b.points()


def test_points_sorted_and_counted():
    ring = ConsistentHashRing(["a", "b"], vnodes=50)
    pts = [p for p, _ in ring.points()]
    assert pts == sorted(pts)
    assert len(pts) == 100


def test_duplicate_and_bad_nodes_rejected():
    ring = ConsistentHashRing(["a"])
    with pytest.raises(ValueError):
        ring.add_node("a")
    with pytest.raises(ValueError):
        ring.add_node("z", weight=0)
    with pytest.raises(KeyError):
        ring.remove_node("missing")
    with pytest.raises(ValueError):
        ConsistentHashRing(vnodes=0)


def test_ownership_sums_to_one():
    ring = ConsistentHashRing([f"n{i}" for i in range(7)], vnodes=64)
    assert sum(ring.ownership().values()) == pytest.approx(1.0)


def test_add_node_only_moves_keys_to_new_node():
    """The defining property: on join, keys move only *to* the newcomer."""
    ring = ConsistentHashRing([f"n{i}" for i in range(5)], vnodes=100)
    before = {k: ring.get_node(k) for k in KEYS}
    ring.add_node("n5")
    moved = [k for k in KEYS if ring.get_node(k) != before[k]]
    assert all(ring.get_node(k) == "n5" for k in moved)
    # ~1/6 of keys should move; allow generous tolerance
    assert 0.10 < len(moved) / len(KEYS) < 0.24


def test_remove_node_only_moves_its_keys():
    ring = ConsistentHashRing([f"n{i}" for i in range(5)], vnodes=100)
    before = {k: ring.get_node(k) for k in KEYS}
    ring.remove_node("n2")
    for k in KEYS:
        if before[k] != "n2":
            assert ring.get_node(k) == before[k]
        else:
            assert ring.get_node(k) != "n2"


def test_add_then_remove_restores_mapping():
    ring = ConsistentHashRing(["a", "b", "c"])
    before = {k: ring.get_node(k) for k in KEYS[:3000]}
    ring.add_node("d")
    ring.remove_node("d")
    assert {k: ring.get_node(k) for k in KEYS[:3000]} == before


def test_more_vnodes_improves_balance():
    names = [f"n{i}" for i in range(10)]
    cov = {}
    for v in (1, 200):
        cov[v] = load_stats(distribute(ConsistentHashRing(names, vnodes=v), KEYS)).coefficient_of_variation
    assert cov[200] < cov[1] / 3
    assert cov[200] < 0.15


def test_weights_scale_load():
    ring = ConsistentHashRing(vnodes=200)
    ring.add_node(Node("small", 1.0))
    ring.add_node("large", weight=3.0)
    counts = distribute(ring, KEYS)
    ratio = counts["large"] / counts["small"]
    assert 2.4 < ratio < 3.7
    assert ring.weight("large") == 3.0


def test_preference_list_distinct_and_starts_with_primary():
    ring = ConsistentHashRing([f"n{i}" for i in range(6)], vnodes=50)
    for k in KEYS[:500]:
        prefs = ring.get_nodes(k, 3)
        assert len(prefs) == len(set(prefs)) == 3
        assert prefs[0] == ring.get_node(k)


def test_preference_list_capped_by_cluster_size():
    ring = ConsistentHashRing(["a", "b"])
    assert sorted(ring.get_nodes("k", 5)) == ["a", "b"]
    with pytest.raises(ValueError):
        ring.get_nodes("k", 0)


def test_custom_hash_callable_and_wraparound():
    # Hash = int value of key, so we control positions exactly.
    ring = ConsistentHashRing(vnodes=1, hash_fn=lambda s: int(s.split("#")[0]) if "#" in s else int(s))
    ring.add_node("100")
    ring.add_node("200")
    assert ring.get_node("50") == "100"
    assert ring.get_node("100") == "100"   # exactly on a point -> that point
    assert ring.get_node("150") == "200"
    assert ring.get_node("250") == "100"   # wraps around


def test_membership_helpers():
    ring = ConsistentHashRing(["b", "a"])
    assert ring.nodes == ["a", "b"]
    assert len(ring) == 2 and "a" in ring and "z" not in ring
    assert "nodes=2" in repr(ring)

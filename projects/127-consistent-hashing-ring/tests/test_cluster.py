import pytest

from hashring import Cluster, compare_remap, load_stats
from hashring.cli import main


def make_cluster(n=4, keys=3000, replication=2):
    c = Cluster([f"n{i}" for i in range(n)], replication=replication, vnodes=100)
    for i in range(keys):
        c.put(f"k{i}", i)
    return c


def test_put_get_and_replica_count():
    c = make_cluster(replication=3)
    assert c.get("k42") == 42
    assert sum(c.load().values()) == 3000 * 3
    assert c.verify() == []
    with pytest.raises(KeyError):
        c.get("missing")


def test_add_node_rebalances_and_preserves_data():
    c = make_cluster()
    report = c.add_node("n4")
    assert c.verify() == []
    assert all(c.get(f"k{i}") == i for i in range(3000))
    assert c.load()["n4"] > 0
    assert 0.1 < report.moved_fraction < 0.32
    # every flow ends at the new node or replaces a displaced replica
    assert report.copies_transferred == sum(report.flows.values())
    assert report.copies_transferred > 0 and report.copies_dropped > 0


def test_remove_node_hands_off_data():
    c = make_cluster()
    report = c.remove_node("n1")
    assert "n1" not in c.storage
    assert c.verify() == []
    assert all(c.get(f"k{i}") == i for i in range(3000))
    assert report.primaries_moved > 0
    assert "remove n1" in report.summary()


def test_weighted_node_gets_more_data():
    c = make_cluster(n=3, keys=6000, replication=1)
    c.add_node("big", weight=3.0)
    load = c.load()
    others = [v for k, v in load.items() if k != "big"]
    assert load["big"] > 2 * (sum(others) / len(others))


def test_replication_one_has_no_duplicates():
    c = make_cluster(replication=1)
    assert sum(c.load().values()) == 3000


def test_invalid_replication():
    with pytest.raises(ValueError):
        Cluster(["a"], replication=0)


def test_consistent_beats_modulo():
    r = compare_remap(8, 20_000)
    assert r.consistent_fraction < 0.2      # ideal ~= 11%
    assert r.modulo_fraction > 0.8          # modulo moves ~N/(N+1)
    assert r.ideal_fraction == pytest.approx(1 / 9)


def test_load_stats_math():
    s = load_stats({"a": 10, "b": 20, "c": 30})
    assert s.mean == 20 and s.min == 10 and s.max == 30
    assert s.peak_to_mean == 1.5
    assert s.coefficient_of_variation == pytest.approx(8.1649658 / 20)
    with pytest.raises(ValueError):
        load_stats({})


@pytest.mark.parametrize(
    "argv",
    [
        ["vnodes", "--keys", "2000", "--vnode-counts", "1", "50"],
        ["remap", "--keys", "2000", "--sizes", "2", "4"],
        ["rebalance", "--keys", "1000", "-v"],
        ["--hash", "fnv1a", "lookup", "alice", "bob"],
    ],
)
def test_cli_runs(argv, capsys):
    assert main(argv) == 0
    out = capsys.readouterr().out
    assert out.strip()
    if argv[0] == "rebalance":
        assert "violations" not in out and "invariants: OK" in out

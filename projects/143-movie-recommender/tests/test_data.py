import numpy as np
import pytest

from movierec.data import Ratings, load_csv, synthetic, train_test_split


def small():
    return Ratings.from_triples(
        [("a", "x", 5), ("a", "y", 3), ("b", "x", 4), ("b", "z", 1), ("c", "y", 2)],
        {"x": "Film X"},
    )


def test_from_triples_assigns_dense_indices():
    d = small()
    assert d.n_users == 3 and d.n_items == 3 and len(d) == 5
    assert d.user_index == {"a": 0, "b": 1, "c": 2}
    assert d.title(d.item_index["x"]) == "Film X"
    assert d.title(d.item_index["z"]) == "z"  # falls back to raw id
    assert d.density == pytest.approx(5 / 9)


def test_to_dense_and_items_rated_by():
    d = small()
    m = d.to_dense()
    assert m[0, 0] == 5 and np.isnan(m[2, 0])
    assert d.items_rated_by(1) == {d.item_index["x"], d.item_index["z"]}


def test_mismatched_lengths_rejected():
    with pytest.raises(ValueError):
        Ratings(np.zeros(2, int), np.zeros(3, int), np.zeros(2), ["u"], ["i"])


def test_load_csv(tmp_path):
    (tmp_path / "r.csv").write_text("userId,movieId,rating,timestamp\n1,10,4.5,0\n2,10,3,0\n")
    (tmp_path / "m.csv").write_text("movieId,title\n10,Ten\n")
    d = load_csv(tmp_path / "r.csv", tmp_path / "m.csv")
    assert len(d) == 2 and d.title(0) == "Ten"
    assert d.values.tolist() == [4.5, 3.0]


def test_load_csv_empty(tmp_path):
    (tmp_path / "r.csv").write_text("userId,movieId,rating\n")
    with pytest.raises(ValueError):
        load_csv(tmp_path / "r.csv")


def test_split_is_disjoint_and_keeps_every_user_in_train():
    d, _ = synthetic(n_users=50, n_items=40, seed=3)
    train, test = train_test_split(d, 0.25, seed=1)
    assert len(train) + len(test) == len(d)
    pairs_train = set(zip(train.users.tolist(), train.items.tolist()))
    pairs_test = set(zip(test.users.tolist(), test.items.tolist()))
    assert not pairs_train & pairs_test
    assert set(test.users.tolist()) <= set(train.users.tolist())
    assert 0.2 < len(test) / len(d) < 0.3


def test_split_deterministic_and_validates():
    d, _ = synthetic(n_users=20, n_items=20, seed=0)
    a = train_test_split(d, 0.2, seed=5)[1]
    b = train_test_split(d, 0.2, seed=5)[1]
    assert np.array_equal(a.users, b.users) and np.array_equal(a.items, b.items)
    with pytest.raises(ValueError):
        train_test_split(d, 1.5)


def test_synthetic_shapes_and_range():
    d, truth = synthetic(n_users=30, n_items=25, seed=2)
    assert truth.shape == (30, 25)
    assert d.values.min() >= 1 and d.values.max() <= 5
    assert np.bincount(d.users, minlength=30).min() >= 2
    assert np.bincount(d.items, minlength=25).min() >= 2

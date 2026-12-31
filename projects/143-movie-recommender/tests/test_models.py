import numpy as np
import pytest

from movierec.data import Ratings, synthetic, train_test_split
from movierec.metrics import rmse
from movierec.models import ALS, BiasBaseline, FunkSVD, GlobalMean, make_model


@pytest.fixture(scope="module")
def split():
    data, truth = synthetic(n_users=200, n_items=150, rank=4, density=0.15, noise=0.25, seed=7)
    train, test = train_test_split(data, 0.2, seed=7)
    return train, test, truth


def test_unfitted_model_raises():
    with pytest.raises(RuntimeError):
        ALS().predict([0], [0])


def test_global_mean():
    d = Ratings.from_triples([("a", "x", 2), ("b", "x", 4)])
    m = GlobalMean().fit(d)
    assert m.predict([0, 1], [0, 0]).tolist() == [3.0, 3.0]


def test_bias_baseline_learns_user_and_item_offsets():
    # User "hi" rates everything 5, user "lo" rates everything 1 on many items.
    triples = [("hi", f"i{k}", 5) for k in range(20)] + [("lo", f"i{k}", 1) for k in range(20)]
    d = Ratings.from_triples(triples)
    m = BiasBaseline(reg=0.1).fit(d)
    assert m.bu[0] > 1.5 and m.bu[1] < -1.5


def test_predictions_are_clipped(split):
    train, _, _ = split
    m = ALS(n_factors=4, n_epochs=3).fit(train)
    p = m.score_all(0)
    assert p.shape == (train.n_items,)
    assert p.min() >= 1.0 and p.max() <= 5.0


@pytest.mark.parametrize(
    "model",
    [ALS(n_factors=4, reg=0.05, n_epochs=12), FunkSVD(n_factors=4, lr=0.02, reg=0.05, n_epochs=30)],
    ids=["als", "sgd"],
)
def test_factorization_beats_baselines(split, model):
    train, test, _ = split
    base = rmse(test.values, BiasBaseline().fit(train).predict(test.users, test.items))
    mean = rmse(test.values, GlobalMean().fit(train).predict(test.users, test.items))
    mf = rmse(test.values, model.fit(train).predict(test.users, test.items))
    assert base < mean
    assert mf < 0.9 * base, (mf, base)


def test_als_recovers_hidden_matrix(split):
    """Predictions on *unobserved* cells should track the noiseless truth."""
    train, _, truth = split
    m = ALS(n_factors=4, reg=0.05, n_epochs=15).fit(train)
    observed = np.zeros(truth.shape, bool)
    observed[train.users, train.items] = True
    uu, ii = np.nonzero(~observed)
    pred = m.predict(uu, ii)
    corr = np.corrcoef(pred, truth[uu, ii])[0, 1]
    assert corr > 0.85, corr


def test_als_training_error_decreases_monotonically(split):
    train, _, _ = split
    m = ALS(n_factors=4, n_epochs=8).fit(train)
    h = m.history
    assert len(h) == 8
    assert all(b <= a + 1e-9 for a, b in zip(h, h[1:]))


def test_sgd_training_error_trends_down(split):
    train, _, _ = split
    m = FunkSVD(n_factors=4, n_epochs=10, lr=0.02).fit(train)
    assert m.history[-1] < m.history[0]


def test_seed_makes_training_reproducible(split):
    train, _, _ = split
    a = FunkSVD(n_factors=3, n_epochs=3, seed=11).fit(train)
    b = FunkSVD(n_factors=3, n_epochs=3, seed=11).fit(train)
    assert np.allclose(a.P, b.P) and np.allclose(a.Q, b.Q)


def test_loss_is_finite(split):
    train, _, _ = split
    m = ALS(n_factors=3, n_epochs=2).fit(train)
    assert np.isfinite(m.loss(train))


def test_make_model():
    assert isinstance(make_model("mean"), GlobalMean)
    assert make_model("als", n_factors=3).n_factors == 3
    with pytest.raises(ValueError):
        make_model("knn")

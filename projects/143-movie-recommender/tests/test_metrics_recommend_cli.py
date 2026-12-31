import math

import pytest

from movierec.cli import DATA_DIR, main
from movierec.data import load_csv, synthetic, train_test_split
from movierec.metrics import evaluate, mae, ndcg_at_k, precision_recall_at_k, rmse
from movierec.models import ALS, GlobalMean
from movierec.recommend import recommend, similar_items


def test_rmse_mae():
    assert rmse([1, 2, 3], [1, 2, 3]) == 0
    assert rmse([0, 0], [3, 4]) == pytest.approx(math.sqrt(12.5))
    assert mae([0, 0], [3, -4]) == 3.5


def test_precision_recall():
    p, r = precision_recall_at_k([1, 2, 3, 4], {2, 4, 9}, k=4)
    assert p == 0.5 and r == pytest.approx(2 / 3)


def test_ndcg():
    assert ndcg_at_k([1, 2, 3], {1}, 3) == 1.0
    assert ndcg_at_k([5, 1], {1}, 2) == pytest.approx(1 / math.log2(3))
    assert ndcg_at_k([5, 6], set(), 2) == 0.0


def test_recommend_excludes_seen_and_is_sorted():
    data, _ = synthetic(n_users=40, n_items=30, seed=1)
    m = ALS(n_factors=3, n_epochs=5).fit(data)
    recs = recommend(m, data, 0, n=8)
    seen = data.items_rated_by(0)
    assert len(recs) == 8
    assert not {i for i, _ in recs} & seen
    scores = [s for _, s in recs]
    assert scores == sorted(scores, reverse=True)


def test_recommend_when_everything_seen():
    data, _ = synthetic(n_users=5, n_items=5, density=1.0, seed=0)
    assert recommend(GlobalMean().fit(data), data, 0) == []


def test_similar_items():
    data, _ = synthetic(n_users=40, n_items=30, seed=1)
    m = ALS(n_factors=3, n_epochs=5).fit(data)
    sims = similar_items(m, 0, n=5)
    assert len(sims) == 5 and 0 not in [i for i, _ in sims]
    assert all(-1 - 1e-9 <= s <= 1 + 1e-9 for _, s in sims)
    with pytest.raises(TypeError):
        similar_items(GlobalMean().fit(data), 0)


def test_sample_data_genres_cluster():
    """On the bundled sample, a film's nearest neighbours share its genre."""
    import csv

    data = load_csv(DATA_DIR / "ratings.csv", DATA_DIR / "movies.csv")
    with open(DATA_DIR / "movies.csv", encoding="utf-8") as fh:
        genre = {r["movieId"]: r["genres"] for r in csv.DictReader(fh)}
    m = ALS(n_factors=6, n_epochs=20).fit(data)
    agree = total = 0
    for i in range(data.n_items):
        for j, _ in similar_items(m, i, n=3):
            agree += genre[data.item_ids[i]] == genre[data.item_ids[j]]
            total += 1
    assert agree / total > 0.7, agree / total


def test_evaluate_on_sample_als_beats_mean():
    data = load_csv(DATA_DIR / "ratings.csv")
    train, test = train_test_split(data, 0.2, seed=0)
    als = evaluate(ALS(n_factors=8).fit(train), train, test, k=5)
    mean = evaluate(GlobalMean().fit(train), train, test, k=5)
    assert als["rmse"] < mean["rmse"]
    assert als["ndcg@5"] > mean["ndcg@5"]


def test_cli_commands(capsys):
    assert main(["--model", "all", "--epochs", "5", "evaluate"]) == 0
    out = capsys.readouterr().out
    assert "als" in out and "RMSE" in out
    assert main(["recommend", "--user", "7", "-n", "3"]) == 0
    assert "Top 3 recommendations" in capsys.readouterr().out
    assert main(["similar", "--movie", "neon tide"]) == 0
    assert "Neon Tide" in capsys.readouterr().out
    assert main(["recommend", "--user", "nobody"]) == 2
    assert main(["similar", "--movie", "Not A Film"]) == 2

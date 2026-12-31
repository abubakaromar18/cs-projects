"""Evaluation metrics: rating accuracy and top-N ranking quality."""

from __future__ import annotations

import numpy as np

from .data import Ratings


def rmse(y_true, y_pred) -> float:
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def mae(y_true, y_pred) -> float:
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)
    return float(np.mean(np.abs(y_true - y_pred)))


def precision_recall_at_k(recommended: list[int], relevant: set[int], k: int) -> tuple[float, float]:
    top = recommended[:k]
    hits = sum(1 for x in top if x in relevant)
    precision = hits / k if k else 0.0
    recall = hits / len(relevant) if relevant else 0.0
    return precision, recall


def ndcg_at_k(recommended: list[int], relevant: set[int], k: int) -> float:
    """Normalised discounted cumulative gain with binary relevance."""
    dcg = sum(1.0 / np.log2(rank + 2) for rank, x in enumerate(recommended[:k]) if x in relevant)
    ideal = sum(1.0 / np.log2(rank + 2) for rank in range(min(k, len(relevant))))
    return dcg / ideal if ideal else 0.0


def ranking_report(model, train: Ratings, test: Ratings, k: int = 10, threshold: float = 4.0) -> dict:
    """Average precision@k, recall@k and NDCG@k over users with a liked test item.

    An item counts as relevant when the user rated it >= ``threshold`` in the
    test set.  Items the user already rated in train are excluded from the
    candidate list, as they would be in a real recommender.
    """
    from .recommend import recommend  # local import avoids a cycle

    ps, rs, ns = [], [], []
    for u in np.unique(test.users):
        mask = test.users == u
        relevant = set(test.items[mask][test.values[mask] >= threshold].tolist())
        if not relevant:
            continue
        recs = [i for i, _ in recommend(model, train, int(u), n=k)]
        p, r = precision_recall_at_k(recs, relevant, k)
        ps.append(p)
        rs.append(r)
        ns.append(ndcg_at_k(recs, relevant, k))
    if not ps:
        return {"precision": 0.0, "recall": 0.0, "ndcg": 0.0, "users": 0}
    return {
        "precision": float(np.mean(ps)),
        "recall": float(np.mean(rs)),
        "ndcg": float(np.mean(ns)),
        "users": len(ps),
    }


def evaluate(model, train: Ratings, test: Ratings, k: int = 10) -> dict:
    pred = model.predict(test.users, test.items)
    out = {"rmse": rmse(test.values, pred), "mae": mae(test.values, pred)}
    out.update({f"{name}@{k}": v for name, v in ranking_report(model, train, test, k).items() if name != "users"})
    return out

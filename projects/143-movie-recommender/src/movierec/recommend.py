"""Turning a fitted model into recommendations."""

from __future__ import annotations

import numpy as np

from .data import Ratings


def recommend(model, train: Ratings, user: int, n: int = 10) -> list[tuple[int, float]]:
    """Top-``n`` unseen items for ``user`` as (item_index, predicted_rating).

    Uses ``argpartition`` to find the top n in O(items) and then sorts only
    those n, instead of sorting every item.
    """
    scores = model.score_all(user).astype(float)
    seen = list(train.items_rated_by(user))
    scores[seen] = -np.inf
    n = min(n, int(np.isfinite(scores).sum()))
    if n <= 0:
        return []
    top = np.argpartition(-scores, n - 1)[:n]
    top = top[np.argsort(-scores[top], kind="stable")]
    return [(int(i), float(scores[i])) for i in top]


def similar_items(model, item: int, n: int = 10) -> list[tuple[int, float]]:
    """Items whose latent vectors have the highest cosine similarity to ``item``.

    Only meaningful for factorisation models; similar films end up close
    together in the learned "taste space" even though we never told the model
    anything about genres.
    """
    Q = getattr(model, "Q", None)
    if Q is None:
        raise TypeError(f"{type(model).__name__} has no item factors")
    norms = np.linalg.norm(Q, axis=1)
    norms[norms == 0] = 1.0
    unit = Q / norms[:, None]
    sims = unit @ unit[item]
    sims[item] = -np.inf
    n = min(n, len(sims) - 1)
    top = np.argsort(-sims, kind="stable")[:n]
    return [(int(i), float(sims[i])) for i in top]

"""Rating data: loading, ID indexing, splitting and synthetic generation.

Ratings are stored as three parallel NumPy arrays (user index, item index,
rating).  This "coordinate" (COO) layout is the natural shape for a sparse
ratings matrix: we never materialise the dense users x items matrix, which
for real datasets would be >99% empty.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class Ratings:
    """A sparse set of explicit ratings with bidirectional ID maps."""

    users: np.ndarray  # int32 user indices, 0..n_users-1
    items: np.ndarray  # int32 item indices, 0..n_items-1
    values: np.ndarray  # float64 ratings
    user_ids: list[str] = field(default_factory=list)  # index -> raw id
    item_ids: list[str] = field(default_factory=list)
    item_titles: dict[str, str] = field(default_factory=dict)  # raw id -> title

    def __post_init__(self) -> None:
        if not (len(self.users) == len(self.items) == len(self.values)):
            raise ValueError("users, items and values must have equal length")
        self.user_index = {u: i for i, u in enumerate(self.user_ids)}
        self.item_index = {m: i for i, m in enumerate(self.item_ids)}

    # -- basic properties -------------------------------------------------
    @property
    def n_users(self) -> int:
        return len(self.user_ids)

    @property
    def n_items(self) -> int:
        return len(self.item_ids)

    def __len__(self) -> int:
        return len(self.values)

    @property
    def density(self) -> float:
        """Fraction of the users x items matrix that is observed."""
        cells = self.n_users * self.n_items
        return len(self) / cells if cells else 0.0

    def title(self, item_idx: int) -> str:
        raw = self.item_ids[item_idx]
        return self.item_titles.get(raw, raw)

    def subset(self, mask: np.ndarray) -> "Ratings":
        """Rows selected by a boolean mask; ID maps are shared so indices stay valid."""
        return Ratings(
            self.users[mask],
            self.items[mask],
            self.values[mask],
            self.user_ids,
            self.item_ids,
            self.item_titles,
        )

    def items_rated_by(self, user_idx: int) -> set[int]:
        return set(self.items[self.users == user_idx].tolist())

    def to_dense(self) -> np.ndarray:
        """Dense matrix with NaN for missing entries (only for small data / debugging)."""
        m = np.full((self.n_users, self.n_items), np.nan)
        m[self.users, self.items] = self.values
        return m

    # -- construction -----------------------------------------------------
    @classmethod
    def from_triples(
        cls,
        triples: list[tuple[str, str, float]],
        item_titles: dict[str, str] | None = None,
    ) -> "Ratings":
        """Build from (user_id, item_id, rating) triples, assigning dense indices."""
        user_ids: list[str] = []
        item_ids: list[str] = []
        u_map: dict[str, int] = {}
        i_map: dict[str, int] = {}
        us, its, vs = [], [], []
        for u, m, r in triples:
            if u not in u_map:
                u_map[u] = len(user_ids)
                user_ids.append(u)
            if m not in i_map:
                i_map[m] = len(item_ids)
                item_ids.append(m)
            us.append(u_map[u])
            its.append(i_map[m])
            vs.append(float(r))
        return cls(
            np.asarray(us, dtype=np.int32),
            np.asarray(its, dtype=np.int32),
            np.asarray(vs, dtype=np.float64),
            user_ids,
            item_ids,
            dict(item_titles or {}),
        )


def load_csv(ratings_path: str | Path, movies_path: str | Path | None = None) -> Ratings:
    """Load MovieLens-style CSVs.

    ratings: header ``userId,movieId,rating[,timestamp]``
    movies (optional): header ``movieId,title[,...]``
    """
    titles: dict[str, str] = {}
    if movies_path is not None:
        with open(movies_path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                titles[row["movieId"]] = row["title"]
    triples = []
    with open(ratings_path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            triples.append((row["userId"], row["movieId"], float(row["rating"])))
    if not triples:
        raise ValueError(f"no ratings found in {ratings_path}")
    return Ratings.from_triples(triples, titles)


def train_test_split(
    data: Ratings, test_fraction: float = 0.2, seed: int = 0
) -> tuple[Ratings, Ratings]:
    """Per-user holdout split.

    For each user with at least two ratings we hold out ``test_fraction`` of
    their ratings (at least one, always leaving one in train).  Splitting per
    user, rather than globally, guarantees every test user is known at train
    time, so we measure rating prediction rather than the cold-start problem.
    """
    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be in (0, 1)")
    rng = np.random.default_rng(seed)
    test_mask = np.zeros(len(data), dtype=bool)
    order = np.argsort(data.users, kind="stable")
    boundaries = np.flatnonzero(np.diff(data.users[order])) + 1
    for rows in np.split(order, boundaries):
        if len(rows) < 2:
            continue
        k = min(len(rows) - 1, max(1, int(round(len(rows) * test_fraction))))
        test_mask[rng.choice(rows, size=k, replace=False)] = True
    return data.subset(~test_mask), data.subset(test_mask)


def synthetic(
    n_users: int = 300,
    n_items: int = 200,
    rank: int = 4,
    density: float = 0.1,
    noise: float = 0.3,
    seed: int = 0,
) -> tuple[Ratings, np.ndarray]:
    """Generate ratings from a known low-rank model, clipped to the 1..5 scale.

    Returns the observed ratings and the full noiseless "true" matrix, which
    lets tests check that factorisation actually recovers hidden structure.
    """
    rng = np.random.default_rng(seed)
    p = rng.normal(0, 1, (n_users, rank))
    q = rng.normal(0, 1, (n_items, rank))
    user_bias = rng.normal(0, 0.3, n_users)
    item_bias = rng.normal(0, 0.5, n_items)
    truth = 3.5 + user_bias[:, None] + item_bias[None, :] + (p @ q.T) / np.sqrt(rank)
    truth = np.clip(truth, 1.0, 5.0)

    observed = rng.random((n_users, n_items)) < density
    # Make sure every user and item has at least two ratings.
    for u in range(n_users):
        observed[u, rng.choice(n_items, 2, replace=False)] = True
    for i in range(n_items):
        observed[rng.choice(n_users, 2, replace=False), i] = True
    uu, ii = np.nonzero(observed)
    vals = np.clip(truth[uu, ii] + rng.normal(0, noise, len(uu)), 1.0, 5.0)

    data = Ratings(
        uu.astype(np.int32),
        ii.astype(np.int32),
        vals,
        [f"u{u}" for u in range(n_users)],
        [f"m{i}" for i in range(n_items)],
    )
    return data, truth

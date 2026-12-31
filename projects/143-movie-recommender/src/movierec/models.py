"""Rating-prediction models.

All models share a tiny interface::

    model.fit(train)            -> self
    model.predict(users, items) -> np.ndarray of predicted ratings
    model.score_all(user)       -> predicted rating for every item

Models
------
GlobalMean
    Predicts the training mean. The floor any real model must beat.
BiasBaseline
    r_ui = mu + b_u + b_i, with regularised biases fit by alternating
    closed-form updates. Captures "this user rates high", "this film is loved".
FunkSVD
    Biased matrix factorisation r_ui = mu + b_u + b_i + p_u . q_i trained with
    stochastic gradient descent (Simon Funk, Netflix Prize, 2006).
ALS
    The same model trained by Alternating Least Squares: fixing Q, each p_u is
    the solution of a small ridge regression, and vice versa. Each step is
    exact, so the loss decreases monotonically and it parallelises well.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .data import Ratings

RATING_MIN, RATING_MAX = 1.0, 5.0


def _clip(x: np.ndarray) -> np.ndarray:
    return np.clip(x, RATING_MIN, RATING_MAX)


class Model:
    """Base class: subclasses implement fit() and _raw()."""

    fitted: bool = False

    def fit(self, train: Ratings) -> "Model":  # pragma: no cover - abstract
        raise NotImplementedError

    def _raw(self, users: np.ndarray, items: np.ndarray) -> np.ndarray:  # pragma: no cover
        raise NotImplementedError

    def _check(self) -> None:
        if not self.fitted:
            raise RuntimeError(f"{type(self).__name__} must be fit() before predicting")

    def predict(self, users, items) -> np.ndarray:
        self._check()
        users = np.asarray(users, dtype=np.int64)
        items = np.asarray(items, dtype=np.int64)
        return _clip(self._raw(users, items))

    def score_all(self, user: int) -> np.ndarray:
        """Predicted rating of every item for one user."""
        self._check()
        items = np.arange(self.n_items)
        return self.predict(np.full(self.n_items, user), items)


class GlobalMean(Model):
    def fit(self, train: Ratings) -> "GlobalMean":
        self.mu = float(train.values.mean())
        self.n_items = train.n_items
        self.fitted = True
        return self

    def _raw(self, users, items):
        return np.full(len(users), self.mu)


@dataclass
class BiasBaseline(Model):
    reg: float = 5.0
    n_iter: int = 10

    def fit(self, train: Ratings) -> "BiasBaseline":
        self.mu = float(train.values.mean())
        self.n_items = train.n_items
        bu = np.zeros(train.n_users)
        bi = np.zeros(train.n_items)
        u, i, r = train.users, train.items, train.values
        u_cnt = np.bincount(u, minlength=train.n_users)
        i_cnt = np.bincount(i, minlength=train.n_items)
        for _ in range(self.n_iter):
            # Each update is the ridge-regularised mean of the residuals.
            bi = np.bincount(i, r - self.mu - bu[u], train.n_items) / (i_cnt + self.reg)
            bu = np.bincount(u, r - self.mu - bi[i], train.n_users) / (u_cnt + self.reg)
        self.bu, self.bi = bu, bi
        self.fitted = True
        return self

    def _raw(self, users, items):
        return self.mu + self.bu[users] + self.bi[items]


@dataclass
class _Factorization(Model):
    """Shared state and prediction for the biased latent-factor model."""

    n_factors: int = 10
    reg: float = 0.05
    n_epochs: int = 20
    seed: int = 0
    history: list[float] = field(default_factory=list, repr=False)

    def _init(self, train: Ratings) -> None:
        rng = np.random.default_rng(self.seed)
        self.n_items = train.n_items
        self.mu = float(train.values.mean())
        scale = 0.1
        self.P = rng.normal(0, scale, (train.n_users, self.n_factors))
        self.Q = rng.normal(0, scale, (train.n_items, self.n_factors))
        self.bu = np.zeros(train.n_users)
        self.bi = np.zeros(train.n_items)
        self.history = []

    def _raw(self, users, items):
        dot = np.einsum("ij,ij->i", self.P[users], self.Q[items])
        return self.mu + self.bu[users] + self.bi[items] + dot

    def loss(self, data: Ratings) -> float:
        """Regularised squared error objective (the thing training minimises)."""
        err = data.values - self._raw(data.users, data.items)
        penalty = self.reg * (
            (self.P**2).sum() + (self.Q**2).sum() + (self.bu**2).sum() + (self.bi**2).sum()
        )
        return float((err**2).sum() + penalty)

    def train_rmse(self, data: Ratings) -> float:
        err = data.values - self._raw(data.users, data.items)
        return float(np.sqrt(np.mean(err**2)))


@dataclass
class FunkSVD(_Factorization):
    lr: float = 0.01
    n_epochs: int = 40

    def fit(self, train: Ratings) -> "FunkSVD":
        self._init(train)
        rng = np.random.default_rng(self.seed + 1)
        u_all, i_all, r_all = train.users, train.items, train.values
        lr, reg = self.lr, self.reg
        P, Q, bu, bi, mu = self.P, self.Q, self.bu, self.bi, self.mu
        for _ in range(self.n_epochs):
            # Visit ratings in a fresh random order every epoch.
            for idx in rng.permutation(len(r_all)):
                u, i = u_all[idx], i_all[idx]
                pu, qi = P[u], Q[i]
                err = r_all[idx] - (mu + bu[u] + bi[i] + pu @ qi)
                # Gradient step on 0.5*err^2 + 0.5*reg*(||.||^2)
                bu[u] += lr * (err - reg * bu[u])
                bi[i] += lr * (err - reg * bi[i])
                P[u] = pu + lr * (err * qi - reg * pu)
                Q[i] = qi + lr * (err * pu - reg * qi)
            self.history.append(self.train_rmse(train))
        self.fitted = True
        return self


@dataclass
class ALS(_Factorization):
    reg: float = 0.1
    n_epochs: int = 15

    def fit(self, train: Ratings) -> "ALS":
        self._init(train)
        # Pre-group rating rows by user and by item for the per-row solves.
        by_user = _group(train.users, train.n_users)
        by_item = _group(train.items, train.n_items)
        k = self.n_factors
        # Augment factors with a constant 1 column so each solve also fits the bias.
        eye = np.eye(k + 1)
        for _ in range(self.n_epochs):
            # --- fix items, solve each user's [p_u, b_u] -------------------
            Qa = np.hstack([self.Q, np.ones((train.n_items, 1))])
            for u, rows in enumerate(by_user):
                if len(rows) == 0:
                    continue
                X = Qa[train.items[rows]]
                y = train.values[rows] - self.mu - self.bi[train.items[rows]]
                w = np.linalg.solve(X.T @ X + self.reg * len(rows) * eye, X.T @ y)
                self.P[u], self.bu[u] = w[:k], w[k]
            # --- fix users, solve each item's [q_i, b_i] -------------------
            Pa = np.hstack([self.P, np.ones((train.n_users, 1))])
            for i, rows in enumerate(by_item):
                if len(rows) == 0:
                    continue
                X = Pa[train.users[rows]]
                y = train.values[rows] - self.mu - self.bu[train.users[rows]]
                w = np.linalg.solve(X.T @ X + self.reg * len(rows) * eye, X.T @ y)
                self.Q[i], self.bi[i] = w[:k], w[k]
            self.history.append(self.train_rmse(train))
        self.fitted = True
        return self


def _group(keys: np.ndarray, n: int) -> list[np.ndarray]:
    """Row indices for each key value 0..n-1 (like a CSR row pointer)."""
    order = np.argsort(keys, kind="stable")
    counts = np.bincount(keys, minlength=n)
    return np.split(order, np.cumsum(counts)[:-1])


MODELS = {
    "mean": GlobalMean,
    "bias": BiasBaseline,
    "sgd": FunkSVD,
    "als": ALS,
}


def make_model(name: str, **kwargs) -> Model:
    try:
        cls = MODELS[name]
    except KeyError:
        raise ValueError(f"unknown model {name!r}; choose from {sorted(MODELS)}") from None
    if cls is GlobalMean:
        return cls()
    return cls(**kwargs)

"""Layers: the building blocks of a feed-forward network.

Every layer implements two methods:

* ``forward(x, training)`` computes the layer output and caches whatever the
  backward pass will need.
* ``backward(grad_out)`` receives dL/d(output) and returns dL/d(input). Layers
  with parameters also store dL/d(param) in ``self.grads`` so an optimizer can
  update ``self.params``.

Arrays are always shaped ``(batch, features)``.
"""

from __future__ import annotations

import numpy as np


class Layer:
    """Base class. Parameter-free layers simply leave ``params`` empty."""

    def __init__(self) -> None:
        self.params: dict[str, np.ndarray] = {}
        self.grads: dict[str, np.ndarray] = {}

    def forward(self, x: np.ndarray, training: bool = True) -> np.ndarray:
        raise NotImplementedError

    def backward(self, grad_out: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"


class Dense(Layer):
    """Fully connected layer: ``y = x @ W + b``.

    Weights use He initialisation (good for ReLU) by default, or Xavier/Glorot
    for tanh/sigmoid networks. Good initialisation keeps activation variance
    roughly constant across layers so gradients neither vanish nor explode.
    """

    def __init__(self, n_in: int, n_out: int, init: str = "he",
                 rng: np.random.Generator | None = None) -> None:
        super().__init__()
        rng = rng if rng is not None else np.random.default_rng()
        if init == "he":
            scale = np.sqrt(2.0 / n_in)
        elif init == "xavier":
            scale = np.sqrt(2.0 / (n_in + n_out))
        else:
            raise ValueError(f"unknown init {init!r}")
        self.n_in, self.n_out = n_in, n_out
        self.params["W"] = rng.standard_normal((n_in, n_out)) * scale
        self.params["b"] = np.zeros(n_out)
        self._x: np.ndarray | None = None

    def forward(self, x: np.ndarray, training: bool = True) -> np.ndarray:
        self._x = x
        return x @ self.params["W"] + self.params["b"]

    def backward(self, grad_out: np.ndarray) -> np.ndarray:
        assert self._x is not None, "backward called before forward"
        # Chain rule for a matrix product; sums over the batch dimension.
        self.grads["W"] = self._x.T @ grad_out
        self.grads["b"] = grad_out.sum(axis=0)
        return grad_out @ self.params["W"].T

    def __repr__(self) -> str:
        return f"Dense({self.n_in}, {self.n_out})"


class ReLU(Layer):
    def forward(self, x, training=True):
        self._mask = x > 0
        return x * self._mask

    def backward(self, grad_out):
        return grad_out * self._mask


class LeakyReLU(Layer):
    def __init__(self, alpha: float = 0.01) -> None:
        super().__init__()
        self.alpha = alpha

    def forward(self, x, training=True):
        self._x = x
        return np.where(x > 0, x, self.alpha * x)

    def backward(self, grad_out):
        return grad_out * np.where(self._x > 0, 1.0, self.alpha)


class Sigmoid(Layer):
    def forward(self, x, training=True):
        # Numerically stable: avoid exp overflow for large |x|.
        out = np.empty_like(x, dtype=float)
        pos = x >= 0
        out[pos] = 1.0 / (1.0 + np.exp(-x[pos]))
        ex = np.exp(x[~pos])
        out[~pos] = ex / (1.0 + ex)
        self._out = out
        return out

    def backward(self, grad_out):
        return grad_out * self._out * (1.0 - self._out)


class Tanh(Layer):
    def forward(self, x, training=True):
        self._out = np.tanh(x)
        return self._out

    def backward(self, grad_out):
        return grad_out * (1.0 - self._out ** 2)


class Dropout(Layer):
    """Inverted dropout: zero units with probability ``p`` during training and
    rescale survivors by 1/(1-p), so inference needs no change at all."""

    def __init__(self, p: float = 0.5, rng: np.random.Generator | None = None) -> None:
        super().__init__()
        if not 0.0 <= p < 1.0:
            raise ValueError("dropout probability must be in [0, 1)")
        self.p = p
        self.rng = rng if rng is not None else np.random.default_rng()
        self._mask: np.ndarray | None = None

    def forward(self, x, training=True):
        if not training or self.p == 0.0:
            self._mask = None
            return x
        self._mask = (self.rng.random(x.shape) >= self.p) / (1.0 - self.p)
        return x * self._mask

    def backward(self, grad_out):
        return grad_out if self._mask is None else grad_out * self._mask

    def __repr__(self) -> str:
        return f"Dropout(p={self.p})"

"""Gradient-based optimizers. Each updates layer parameters in place.

Optimizer state (velocity, moment estimates) is keyed by ``(layer index,
param name)`` so one optimizer instance serves a whole model.
"""

from __future__ import annotations

import numpy as np

from .layers import Layer


class Optimizer:
    def __init__(self, lr: float, weight_decay: float = 0.0) -> None:
        self.lr = lr
        self.weight_decay = weight_decay  # L2 penalty coefficient

    def step(self, layers: list[Layer]) -> None:
        for i, layer in enumerate(layers):
            for name, param in layer.params.items():
                grad = layer.grads[name]
                if self.weight_decay and name == "W":  # don't decay biases
                    grad = grad + self.weight_decay * param
                self._update((i, name), param, grad)

    def _update(self, key, param: np.ndarray, grad: np.ndarray) -> None:
        raise NotImplementedError


class SGD(Optimizer):
    """Stochastic gradient descent with optional (classical) momentum."""

    def __init__(self, lr: float = 0.1, momentum: float = 0.0,
                 weight_decay: float = 0.0) -> None:
        super().__init__(lr, weight_decay)
        self.momentum = momentum
        self._v: dict = {}

    def _update(self, key, param, grad):
        if self.momentum:
            v = self._v.get(key)
            v = grad if v is None else self.momentum * v + grad
            self._v[key] = v
            grad = v
        param -= self.lr * grad


class Adam(Optimizer):
    """Adam (Kingma & Ba, 2014): per-parameter step sizes from bias-corrected
    running estimates of the gradient mean (m) and uncentred variance (v)."""

    def __init__(self, lr: float = 1e-3, beta1: float = 0.9, beta2: float = 0.999,
                 eps: float = 1e-8, weight_decay: float = 0.0) -> None:
        super().__init__(lr, weight_decay)
        self.b1, self.b2, self.eps = beta1, beta2, eps
        self._m: dict = {}
        self._v: dict = {}
        self.t = 0

    def step(self, layers):
        self.t += 1  # one timestep per optimizer step, shared by all params
        super().step(layers)

    def _update(self, key, param, grad):
        m = self._m.get(key, np.zeros_like(param))
        v = self._v.get(key, np.zeros_like(param))
        m = self.b1 * m + (1 - self.b1) * grad
        v = self.b2 * v + (1 - self.b2) * grad ** 2
        self._m[key], self._v[key] = m, v
        m_hat = m / (1 - self.b1 ** self.t)
        v_hat = v / (1 - self.b2 ** self.t)
        param -= self.lr * m_hat / (np.sqrt(v_hat) + self.eps)

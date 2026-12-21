"""Numerical gradient checking: the standard way to verify a hand-written
backward pass. Compare analytic gradients against central differences
``(f(θ+ε) - f(θ-ε)) / 2ε`` using the relative error."""

from __future__ import annotations

import numpy as np


def relative_error(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.max(np.abs(a - b) / np.maximum(1e-8, np.abs(a) + np.abs(b))))


def check_model_gradients(model, x, y, eps: float = 1e-5) -> dict[str, float]:
    """Return the max relative error for every parameter in the model.

    Runs in ``training=False`` mode so stochastic layers (dropout) are off.
    """
    def loss_fn() -> float:
        return model.loss.forward(model.forward(x, training=False), y)

    loss_fn()
    model.backward(model.loss.backward())
    analytic = {(i, k): l.grads[k].copy() for i, l in enumerate(model.layers)
                for k in l.params}

    errors = {}
    for i, layer in enumerate(model.layers):
        for name, param in layer.params.items():
            numeric = np.zeros_like(param)
            it = np.nditer(param, flags=["multi_index"])
            for _ in it:
                ix = it.multi_index
                orig = param[ix]
                param[ix] = orig + eps
                up = loss_fn()
                param[ix] = orig - eps
                down = loss_fn()
                param[ix] = orig
                numeric[ix] = (up - down) / (2 * eps)
            errors[f"layer{i}.{name}"] = relative_error(analytic[(i, name)], numeric)
    return errors


def check_input_gradient(layer, x: np.ndarray, eps: float = 1e-5) -> float:
    """Check dL/dx for a single layer using L = sum(out * R) for random R."""
    rng = np.random.default_rng(0)
    out = layer.forward(x, training=False)
    r = rng.standard_normal(out.shape)
    analytic = layer.backward(r)
    numeric = np.zeros_like(x)
    it = np.nditer(x, flags=["multi_index"])
    for _ in it:
        ix = it.multi_index
        orig = x[ix]
        x[ix] = orig + eps
        up = (layer.forward(x, training=False) * r).sum()
        x[ix] = orig - eps
        down = (layer.forward(x, training=False) * r).sum()
        x[ix] = orig
        numeric[ix] = (up - down) / (2 * eps)
    return relative_error(analytic, numeric)

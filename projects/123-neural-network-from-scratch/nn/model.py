"""A Sequential model: a list of layers trained with mini-batch gradient descent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from .data import batches
from .layers import Dense, Layer
from .losses import SoftmaxCrossEntropy, softmax


@dataclass
class History:
    loss: list[float] = field(default_factory=list)
    train_acc: list[float] = field(default_factory=list)
    val_acc: list[float] = field(default_factory=list)


class Sequential:
    def __init__(self, layers: list[Layer], loss=None) -> None:
        self.layers = layers
        self.loss = loss if loss is not None else SoftmaxCrossEntropy()

    # -- forward / backward ------------------------------------------------
    def forward(self, x: np.ndarray, training: bool = False) -> np.ndarray:
        for layer in self.layers:
            x = layer.forward(x, training)
        return x

    def backward(self, grad: np.ndarray) -> None:
        # Backpropagation is just the chain rule applied layer by layer in
        # reverse order; each layer turns dL/d(out) into dL/d(in).
        for layer in reversed(self.layers):
            grad = layer.backward(grad)

    def train_step(self, x: np.ndarray, y: np.ndarray, optimizer) -> float:
        logits = self.forward(x, training=True)
        loss = self.loss.forward(logits, y)
        self.backward(self.loss.backward())
        optimizer.step(self.layers)
        return loss

    # -- high-level API ----------------------------------------------------
    def fit(self, x, y, optimizer, epochs: int = 10, batch_size: int = 64,
            validation: tuple[np.ndarray, np.ndarray] | None = None,
            rng: np.random.Generator | None = None,
            on_epoch: Callable[[int, History], None] | None = None) -> History:
        rng = rng if rng is not None else np.random.default_rng()
        hist = History()
        for epoch in range(epochs):
            total, count = 0.0, 0
            for xb, yb in batches(x, y, batch_size, rng=rng):
                total += self.train_step(xb, yb, optimizer) * len(xb)
                count += len(xb)
            hist.loss.append(total / count)
            if isinstance(self.loss, SoftmaxCrossEntropy):
                hist.train_acc.append(self.accuracy(x, y))
                if validation is not None:
                    hist.val_acc.append(self.accuracy(*validation))
            if on_epoch:
                on_epoch(epoch, hist)
        return hist

    def predict_proba(self, x: np.ndarray, batch_size: int = 1024) -> np.ndarray:
        return np.vstack([softmax(self.forward(x[i:i + batch_size]))
                          for i in range(0, len(x), batch_size)])

    def predict(self, x: np.ndarray) -> np.ndarray:
        return self.predict_proba(x).argmax(axis=1)

    def accuracy(self, x: np.ndarray, y: np.ndarray) -> float:
        labels = y.argmax(axis=1) if y.ndim == 2 else y
        return float((self.predict(x) == labels).mean())

    # -- persistence -------------------------------------------------------
    def save(self, path: str) -> None:
        """Save all parameters to a .npz file (architecture is not stored)."""
        arrays = {f"{i}_{k}": v for i, l in enumerate(self.layers)
                  for k, v in l.params.items()}
        np.savez(path, **arrays)

    def load(self, path: str) -> None:
        with np.load(path) as data:
            for i, layer in enumerate(self.layers):
                for k in layer.params:
                    arr = data[f"{i}_{k}"]
                    if arr.shape != layer.params[k].shape:
                        raise ValueError(f"shape mismatch for layer {i} param {k}")
                    layer.params[k][...] = arr

    def num_params(self) -> int:
        return sum(p.size for l in self.layers for p in l.params.values())

    def summary(self) -> str:
        lines = [repr(l) for l in self.layers]
        lines.append(f"Total parameters: {self.num_params():,}")
        return "\n".join(lines)


def mlp(sizes: list[int], activation: type[Layer], dropout: float = 0.0,
        rng: np.random.Generator | None = None) -> Sequential:
    """Build an MLP, e.g. ``mlp([784, 128, 10], ReLU)``. No activation on the
    final layer: it outputs logits for the softmax-cross-entropy loss."""
    from .layers import Dropout, ReLU, LeakyReLU
    rng = rng if rng is not None else np.random.default_rng()
    init = "he" if activation in (ReLU, LeakyReLU) else "xavier"
    layers: list[Layer] = []
    for i, (a, b) in enumerate(zip(sizes, sizes[1:])):
        layers.append(Dense(a, b, init=init, rng=rng))
        if i < len(sizes) - 2:
            layers.append(activation())
            if dropout:
                layers.append(Dropout(dropout, rng=rng))
    return Sequential(layers)

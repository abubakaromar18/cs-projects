"""Loss functions. Each returns a scalar loss (mean over the batch) from
``forward`` and dL/d(logits or predictions) from ``backward``."""

from __future__ import annotations

import numpy as np


def softmax(z: np.ndarray) -> np.ndarray:
    """Row-wise softmax, shifted by the row max for numerical stability."""
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


class SoftmaxCrossEntropy:
    """Softmax followed by cross-entropy, fused.

    Fusing the two gives the famously simple gradient ``(p - y) / N`` and
    avoids computing ``log(softmax)`` naively (which can produce ``log(0)``).
    Targets may be integer class labels or one-hot rows.
    """

    def forward(self, logits: np.ndarray, y: np.ndarray) -> float:
        n, k = logits.shape
        y_onehot = y if y.ndim == 2 else np.eye(k)[y]
        shifted = logits - logits.max(axis=1, keepdims=True)
        log_probs = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
        self._probs = np.exp(log_probs)
        self._y = y_onehot
        return float(-(y_onehot * log_probs).sum() / n)

    def backward(self) -> np.ndarray:
        return (self._probs - self._y) / self._y.shape[0]


class MSE:
    """Mean squared error, ``mean((pred - y)^2)`` over all elements."""

    def forward(self, pred: np.ndarray, y: np.ndarray) -> float:
        y = y.reshape(pred.shape)
        self._diff = pred - y
        return float(np.mean(self._diff ** 2))

    def backward(self) -> np.ndarray:
        return 2.0 * self._diff / self._diff.size
